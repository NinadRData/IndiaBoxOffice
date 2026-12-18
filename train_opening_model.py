"""Research-only opening model. Does not change public forecasts."""

import contextlib
import datetime as dt
import io
import json
import math
from pathlib import Path
from statistics import median

import numpy as np
from sklearn.linear_model import Ridge

import opening_lab


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

SUPPORTED = {
    "hindi",
    "tamil",
    "telugu",
    "malayalam",
    "kannada",
}

GENRES = (
    "action",
    "adventure",
    "comedy",
    "crime",
    "drama",
    "family",
    "fantasy",
    "history",
    "horror",
    "romance",
    "thriller",
)

HOLIDAYS = (
    "diwali",
    "eid al-fitr",
    "eid al-adha",
    "christmas",
    "pongal",
    "onam",
    "ugadi",
    "dussehra",
    "independence day",
    "republic day",
)


def load(name, default):
    path = DATA / name

    if not path.exists():
        return default

    return json.loads(path.read_text(encoding="utf-8"))


def offline_history(today):
    """
    Read the history already saved by the main forecast workflow.

    This research process must not fetch or rewrite the source files.
    """

    def no_network(url):
        raise OSError("Offline research run")

    opening_lab.fetch = no_network
    opening_lab.save = lambda *args: None
    opening_lab.time.sleep = lambda _: None

    with contextlib.redirect_stdout(io.StringIO()):
        return opening_lab.build_history(today)


def weekend_holidays(row, calendar):
    language = row["language"]
    events = calendar.get("languages", {}).get(language)
    years = calendar.get("years", [])

    friday = row["release"] + dt.timedelta(
        days=4 - row["release"].weekday()
    )

    days = [
        friday + dt.timedelta(days=i)
        for i in range(3)
    ]

    if not isinstance(events, dict):
        return None

    if not all(day.year in years for day in days):
        return None

    return {
        str(name).lower()
        for day in days
        for name in events.get(day.isoformat(), [])
    }


def build_rows(history, genres, calendar):
    entries = []

    history = sorted(
        history,
        key=lambda film: film["release"],
    )

    for film in history:
        release = film["release"]

        if release.year < 2021:
            continue

        if film["language"] not in SUPPORTED:
            continue

        # This matches the current collector's definition of the
        # Friday–Sunday opening comparison.
        if release.weekday() not in (2, 3, 4):
            continue

        cutoff = release - dt.timedelta(days=7)

        past = [
            previous
            for previous in history
            if previous["release"].year >= 2021
            and previous["weekendEnd"] + dt.timedelta(days=1) < cutoff
        ]

        past.sort(
            key=lambda previous: previous["release"],
            reverse=True,
        )

        lead = film["cast"][0] if film["cast"] else ""

        actor = [
            previous["actual"]
            for previous in past
            if lead
            and previous["cast"]
            and previous["cast"][0] == lead
        ][:4]

        directors = [
            previous["actual"]
            for previous in past
            if film["director"]
            and previous["director"] == film["director"]
            and previous["language"] == film["language"]
        ][:4]

        language = [
            previous["actual"]
            for previous in past
            if previous["language"] == film["language"]
        ][:8]

        if len(actor) < 3 and len(language) < 3:
            continue

        baseline = (
            median(actor)
            if len(actor) >= 3
            else median(language)
        )

        previous_collection_film = next(
            (
                previous
                for previous in past
                if film.get("collection")
                and previous.get("collection") == film["collection"]
            ),
            None,
        )

        tags = genres.get(
            (film["url"], release.year),
            set(),
        )

        holidays = weekend_holidays(film, calendar)

        features = [
            math.log1p(median(actor)) if actor else 0,
            len(actor),

            math.log1p(median(directors)) if directors else 0,
            len(directors),

            math.log1p(median(language)) if language else 0,
            len(language),

            (
                math.log1p(previous_collection_film["actual"])
                if previous_collection_film
                else 0
            ),
            int(bool(previous_collection_film)),

            math.sin(2 * math.pi * (release.month - 1) / 12),
            math.cos(2 * math.pi * (release.month - 1) / 12),
        ]

        features += [
            int(film["language"] == value)
            for value in sorted(SUPPORTED)
        ]

        features += [
            int(release.weekday() == value)
            for value in (2, 3, 4)
        ]

        features += [
            int(value in tags)
            for value in GENRES
        ]

        features.append(int(bool(tags)))

        features += [
            int(holidays is not None and value in holidays)
            for value in HOLIDAYS
        ]

        features.append(int(holidays is not None))

        entries.append({
            "title": film["title"],
            "date": release.isoformat(),
            "end": film["weekendEnd"].isoformat(),
            "language": film["language"],
            "actual": film["actual"],
            "baseline": baseline,
            "features": features,
        })

    return entries


def evaluate(rows):
    """
    Train on releases through 2024.

    Test on releases from 2025 onward. The test results are research,
    not a prospective forecast record.
    """

    train = [
        row
        for row in rows
        if row["end"] < "2025-01-01"
    ]

    test = [
        row
        for row in rows
        if row["date"] >= "2025-01-08"
    ]

    if len(train) < 30 or len(test) < 10:
        return {
            "available": False,
            "trainFilms": len(train),
            "testFilms": len(test),
            "reason": "Insufficient historical rows",
        }

    x_train = np.asarray(
        [row["features"] for row in train],
        dtype=float,
    )

    y_train = np.log1p(
        np.asarray(
            [row["actual"] for row in train],
            dtype=float,
        )
    )

    model = Ridge(alpha=10.0)
    model.fit(x_train, y_train)

    weighted_model = Ridge(alpha=10.0)

    weighted_model.fit(
        x_train,
        y_train,
        sample_weight=np.sqrt(
            np.asarray(
                [row["actual"] for row in train],
                dtype=float,
            )
        ),
    )

    x_test = np.asarray(
        [row["features"] for row in test],
        dtype=float,
    )

    predictions = np.maximum(
        0,
        np.expm1(model.predict(x_test)),
    )

    weighted_predictions = np.maximum(
        0,
        np.expm1(weighted_model.predict(x_test)),
    )

    cases = []

    for row, prediction, weighted_prediction in zip(
        test,
        predictions,
        weighted_predictions,
    ):
        if not math.isfinite(float(prediction)):
            continue

        if not math.isfinite(float(weighted_prediction)):
            continue

        cases.append({
            "title": row["title"],
            "release": row["date"],
            "language": row["language"],
            "actual": round(row["actual"], 2),
            "baseline": round(row["baseline"], 2),
            "model": round(float(prediction), 2),
            "weightedModel": round(float(weighted_prediction), 2),
        })

    def mae(group, field):
        if not group:
            return None

        return round(
            sum(
                abs(case[field] - case["actual"])
                for case in group
            ) / len(group),
            2,
        )

    scale_groups = {}

    groups = (
        ("under20Cr", lambda value: value < 20),
        ("20to75Cr", lambda value: 20 <= value < 75),
        ("75CrPlus", lambda value: value >= 75),
    )

    for label, predicate in groups:
        group = [
            case
            for case in cases
            if predicate(case["actual"])
        ]

        scale_groups[label] = {
            "films": len(group),
            "baselineMaeCr": mae(group, "baseline"),
            "modelMaeCr": mae(group, "model"),
            "weightedModelMaeCr": mae(group, "weightedModel"),
        }

    return {
        "available": bool(cases),
        "trainFilms": len(train),
        "testFilms": len(cases),
        "baselineMaeCr": mae(cases, "baseline"),
        "modelMaeCr": mae(cases, "model"),
        "weightedModelMaeCr": mae(cases, "weightedModel"),
        "scaleGroups": scale_groups,
        "cases": cases,
    }


def main():
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))

    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(ist).date()

    history = [
        film
        for film in offline_history(today)
        if film["weekendEnd"] < today
    ]

    genres = {}

    for row in load("film_genres.json", {}).get("films", []):
        if not isinstance(row, dict):
            continue

        if not isinstance(row.get("genres"), list):
            continue

        genres[(row.get("url"), row.get("year"))] = {
            value.lower()
            for value in row["genres"]
            if isinstance(value, str)
        }

    calendar = load("forecast_holidays.json", {})

    rows = build_rows(
        history,
        genres,
        calendar,
    )

    result = {
        "generatedAt": now.isoformat(),
        "method": "ridge-opening-research-v1",
        "metric": "Friday–Sunday India net, crore",
        "status": "Research only; not used for live forecasts",
        "limitations": [
            (
                "Historical credits, genre and collection metadata "
                "may have been collected after release."
            ),
            (
                "Competing releases, advance bookings, buzz, verified "
                "lead roles and predecessor lifetime totals are not included."
            ),
            (
                "Only films with complete Friday–Sunday data and "
                "sufficient actor or language history are evaluated."
            ),
            (
                "The chronological test is exploratory and "
                "is not a prospective trial."
            ),
        ],
        "result": evaluate(rows),
    }

    output = DATA / "opening_research.json"

    output.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    summary = result["result"]

    print(json.dumps({
        "available": summary.get("available"),
        "trainFilms": summary.get("trainFilms"),
        "testFilms": summary.get("testFilms"),
        "baselineMaeCr": summary.get("baselineMaeCr"),
        "modelMaeCr": summary.get("modelMaeCr"),
        "weightedModelMaeCr": summary.get("weightedModelMaeCr"),
        "scaleGroups": summary.get("scaleGroups"),
    }))


if __name__ == "__main__":
    main()
