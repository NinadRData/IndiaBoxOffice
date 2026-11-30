"""Retrospective live-forecast test for Friday releases."""

import datetime as dt
import json
import math
import statistics
from pathlib import Path

from backtest_history import find_language

ROOT = Path(__file__).resolve().parent


def load(name):
    path = ROOT / "data" / name
    return json.loads(path.read_text(encoding="utf-8"))


history = load("historical.json")
older = load("historical_totals.json")
snapshot = load("sacnilk.json")
html = (ROOT / "index.html").read_text(encoding="utf-8")

totals = {}
labels = {}

# Collect India-net reference totals.
for film in older.get("films", []) + snapshot.get("films", []):
    value = film.get("indiaNet")
    key = (film.get("url"), film.get("year"))

    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    ):
        totals.setdefault(key, []).append(value)

# Collect available industry labels.
for film in older.get("films", []) + older.get("industryFilms", []):
    if film.get("industry") in (
        "Hindi",
        "Tamil",
        "Telugu",
        "Malayalam",
        "Kannada",
    ):
        key = (film.get("url"), film.get("year"))

        labels.setdefault(key, set()).add(
            film["industry"].lower()
        )

films = []

for film in history.get("films", []):
    try:
        year = film["year"]
        key = (film["url"], year)
        release = dt.date.fromisoformat(film["release"])

        languages = set(labels.get(key, set()))

        page_language = find_language(
            film["title"],
            year,
            html,
        )

        if page_language:
            languages.add(page_language)

        reported_language = str(
            film.get("language") or ""
        ).lower()

        if reported_language in (
            "hindi",
            "tamil",
            "telugu",
            "malayalam",
            "kannada",
        ):
            languages.add(reported_language)

        if (
            not isinstance(year, int)
            or year < 2021
            or release.year != year
            or release.weekday() != 4
            or len(totals.get(key, [])) != 1
            or len(languages) != 1
        ):
            continue

        rows = {}

        for row in film["days"]:
            day = row["day"]
            amount = row["indiaNet"]

            if (
                not isinstance(day, int)
                or isinstance(day, bool)
                or day < 1
                or day in rows
                or not isinstance(amount, (int, float))
                or isinstance(amount, bool)
                or not math.isfinite(amount)
                or amount < 0
            ):
                raise ValueError("Invalid daily row")

            expected = release + dt.timedelta(days=day - 1)

            if dt.date.fromisoformat(row["date"]) != expected:
                raise ValueError("Daily date mismatch")

            rows[day] = amount

        # Use the same films at all three stages.
        if not all(day in rows for day in range(1, 11)):
            continue

        last_report = release + dt.timedelta(
            days=max(rows) - 1
        )

        # This is a rough completion safeguard, not proof
        # that the saved total is final.
        today = dt.datetime.now(dt.timezone.utc).date()

        if last_report + dt.timedelta(days=30) > today:
            continue

        total = totals[key][0]
        first_ten = sum(rows[day] for day in range(1, 11))
        opening = sum(rows[day] for day in range(1, 4))

        if (
            first_ten > total
            or rows[1] <= 0
            or opening <= 0
        ):
            continue

        films.append({
            "title": film["title"],
            "key": key,
            "release": release,
            "last_day": max(rows),
            "rows": rows,
            "total": total,
            "language": next(iter(languages)),
        })

    except (KeyError, TypeError, ValueError, OverflowError):
        continue


for stage in (3, 7, 10):
    errors = []
    counts = {}
    details = []

    for target in sorted(
        films,
        key=lambda film: film["release"],
    ):
        cutoff = target["release"] + dt.timedelta(
            days=stage - 1
        )

        current = sum(
            target["rows"][day]
            for day in range(1, stage + 1)
        )

        opening = sum(
            target["rows"][day]
            for day in range(1, 4)
        )

        candidates = []

        for peer in films:
            if (
                peer["key"] == target["key"]
                or peer["language"] != target["language"]
            ):
                continue

            # Require the peer's last reported day plus 30 days
            # to precede the target's forecast date.
            peer_available = peer["release"] + dt.timedelta(
                days=peer["last_day"] - 1 + 30
            )

            if peer_available > cutoff:
                continue

            peer_opening = sum(
                peer["rows"][day]
                for day in range(1, 4)
            )

            peer_current = sum(
                peer["rows"][day]
                for day in range(1, stage + 1)
            )

            if (
                peer_opening <= 0
                or peer_current <= 0
                or peer["total"] < peer_current
            ):
                continue

            # Compare opening size at every stage.
            distance = abs(
                math.log(peer_opening / opening)
            )

            # After week one, also compare day-seven holds.
            if stage >= 7:
                if (
                    target["rows"][7] <= 0
                    or peer["rows"][7] <= 0
                ):
                    continue

                target_hold = (
                    target["rows"][7] / target["rows"][1]
                )

                peer_hold = (
                    peer["rows"][7] / peer["rows"][1]
                )

                distance += abs(
                    math.log(peer_hold / target_hold)
                )

            # After the second weekend, compare weekend holds.
            if stage >= 10:
                target_second = sum(
                    target["rows"][day]
                    for day in range(8, 11)
                )

                peer_second = sum(
                    peer["rows"][day]
                    for day in range(8, 11)
                )

                target_hold = target_second / opening
                peer_hold = peer_second / peer_opening

                if target_hold <= 0 or peer_hold <= 0:
                    continue

                distance += abs(
                    math.log(peer_hold / target_hold)
                )

            estimate = max(
                current,
                current * peer["total"] / peer_current,
            )

            candidates.append((
                distance,
                peer["title"],
                estimate,
            ))

        candidates.sort(key=lambda item: item[0])
        candidates = candidates[:3]

        if len(candidates) < 3:
            continue

        estimate = statistics.median(
            item[2] for item in candidates
        )

        error = (
            abs(estimate - target["total"])
            / target["total"]
            * 100
        )

        errors.append(error)

        language = target["language"]
        counts[language] = counts.get(language, 0) + 1

        details.append((
            target["title"],
            round(estimate, 2),
            target["total"],
            round(error, 1),
        ))

    print(
        "\nDAY", stage,
        "| Films:", len(errors),
        "| Median error:",
        round(statistics.median(errors), 1)
        if errors else "N/A",
        "| Languages:", counts,
    )

    for title, estimate, reference, error in details:
        print(
            f"  {title}: forecast ₹{estimate} Cr; "
            f"reference ₹{reference} Cr; error {error}%"
        )

print(
    "\nRetrospective test: current totals and daily histories "
    "may include later revisions. These are not verified "
    "as-of snapshots or calibrated probabilities."
)
