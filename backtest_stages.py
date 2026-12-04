"""Retrospective stage test aligned by calendar weekends."""

import datetime as dt
import json
import math
import os
import statistics
from pathlib import Path

from backtest_history import find_language

ROOT = Path(__file__).resolve().parent


def load(name):
    path = ROOT / "data" / name
    return json.loads(path.read_text(encoding="utf-8"))


def number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )

try:
    import holidays
except ImportError:
    holidays = None

if os.getenv("STAGE_TEST_FACTORS") == "1" and holidays is None:
    raise RuntimeError(
        "Holiday calendar package missing; factor test was not run"
    )

HOLIDAY_REGIONS = {
    "hindi": (None,),
    "tamil": ("TN",),
    "telugu": ("AP", "TS"),
    "malayalam": ("KL",),
    "kannada": ("KA",),
}

# Compare named holidays rather than treating every public
# holiday as interchangeable.
HOLIDAY_NAMES = (
    ("republic day", "republic day"),
    ("independence day", "independence day"),
    ("gandhi jayanti", "gandhi jayanti"),
    ("diwali", "diwali"),
    ("eid al-fitr", "eid al-fitr"),
    ("eid al-adha", "eid al-adha"),
    ("christmas", "christmas"),
    ("pongal", "pongal"),
    ("onam", "onam"),
    ("ugadi", "ugadi"),
    ("dussehra", "dussehra"),
)

_calendar_cache = {}


def holiday_tags(release, days, language):
    if holidays is None:
        return set()

    regions = HOLIDAY_REGIONS.get(language)

    if not regions:
        return set()

    tags = set()

    for offset in range(days):
        date = release + dt.timedelta(days=offset)

        for region in regions:
            identity = (date.year, region)

            if identity not in _calendar_cache:
                _calendar_cache[identity] = holidays.India(
                    subdiv=region,
                    years=[date.year],
                    language="en_US",
                )

            name = str(
                _calendar_cache[identity].get(date) or ""
            ).lower()

            for needle, label in HOLIDAY_NAMES:
                if needle in name:
                    tags.add(label)

    return tags


def stage_day(release, stage):
    # First complete Friday–Sunday following or including release.
    days_to_friday = (4 - release.weekday()) % 7
    first_sunday = days_to_friday + 3

    if stage == "weekend1":
        return first_sunday

    if stage == "week1":
        # Ensure the first full weekend is available.
        return max(7, first_sunday)

    return days_to_friday + 10


def data_to(film, day_number):
    if not all(
        day in film["rows"]
        for day in range(1, day_number + 1)
    ):
        return None

    return [
        film["rows"][day]
        for day in range(1, day_number + 1)
    ]


def weekends(film, day_number):
    first_friday = (
        (4 - film["release"].weekday()) % 7
    ) + 1

    rows = film["rows"]

    if not all(
        day in rows
        for day in range(first_friday, first_friday + 3)
    ):
        return None

    first = sum(
        rows[day]
        for day in range(first_friday, first_friday + 3)
    )

    # The second full weekend has not finished yet.
    if day_number < first_friday + 9:
        return (first, None)

    if not all(
        day in rows
        for day in range(first_friday + 7, first_friday + 10)
    ):
        return None

    second = sum(
        rows[day]
        for day in range(first_friday + 7, first_friday + 10)
    )

    return (first, second)


history = load("historical.json")
older = load("historical_totals.json")
snapshot = load("sacnilk.json")

html = (ROOT / "index.html").read_text(encoding="utf-8")

totals = {}
labels = {}

genres_by_key = {}
genres_path = ROOT / "data" / "film_genres.json"

if genres_path.exists():
    genre_data = json.loads(
        genres_path.read_text(encoding="utf-8")
    )

    for record in genre_data.get("films", []):
        if (
            not isinstance(record, dict)
            or not isinstance(record.get("genres"), list)
        ):
            continue

        identity = (
            record.get("url"),
            record.get("year"),
        )

        clean = {
            value.strip().lower()
            for value in record["genres"]
            if isinstance(value, str) and value.strip()
        }

        if identity in genres_by_key:
            # Do not choose between duplicate identities.
            genres_by_key[identity] = None
        else:
            genres_by_key[identity] = clean

# Collect India-net reference totals.
for film in older.get("films", []) + snapshot.get("films", []):
    amount = film.get("indiaNet")

    if number(amount) and amount > 0:
        identity = (film.get("url"), film.get("year"))
        totals.setdefault(identity, []).append(amount)

# Collect industry labels.
for film in older.get("films", []) + older.get("industryFilms", []):
    if film.get("industry") in (
        "Hindi",
        "Tamil",
        "Telugu",
        "Malayalam",
        "Kannada",
    ):
        identity = (film.get("url"), film.get("year"))

        labels.setdefault(identity, set()).add(
            film["industry"].lower()
        )


films = []

for film in history.get("films", []):
    try:
        year = film["year"]
        title = film["title"]
        release = dt.date.fromisoformat(film["release"])
        identity = (film["url"], year)

        languages = set(labels.get(identity, set()))

        page_language = find_language(title, year, html)

        if page_language:
            languages.add(page_language)

        source_language = str(
            film.get("language") or ""
        ).lower()

        if source_language in (
            "hindi",
            "tamil",
            "telugu",
            "malayalam",
            "kannada",
        ):
            languages.add(source_language)

        if (
            not isinstance(year, int)
            or isinstance(year, bool)
            or year < 2021
            or release.year != year
            or len(languages) != 1
            or len(totals.get(identity, [])) != 1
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
                or not number(amount)
                or amount < 0
                or dt.date.fromisoformat(row["date"])
                != release + dt.timedelta(days=day - 1)
            ):
                raise ValueError("Invalid daily row")

            rows[day] = amount

        if not rows:
            continue

        last_report = release + dt.timedelta(
            days=max(rows) - 1
        )

        # This buffer is a safeguard, not proof the total was final.
        available = last_report + dt.timedelta(days=30)
        today = dt.datetime.now(dt.timezone.utc).date()

        if available > today:
            continue

        films.append({
            "title": title,
            "key": identity,
            "release": release,
            "rows": rows,
            "total": totals[identity][0],
            "language": next(iter(languages)),
            "genres": genres_by_key.get(identity) or set(),
            "available": available,
        })

    except (KeyError, TypeError, ValueError, OverflowError):
        continue

print(
    "Experimental holiday/genre factors:",
    os.getenv("STAGE_TEST_FACTORS") == "1",
)

print(
    "Films with genre labels:",
    sum(bool(film["genres"]) for film in films),
    "of",
    len(films),
)

stages = [
    ("weekend1", "First full Friday–Sunday"),
    ("week1", "At least seven days and first full weekend"),
    ("weekend2", "Second full Friday–Sunday"),
]

saved_stages = {}

for stage, label in stages:
    errors = []
    signed_errors = []
    range_hits = 0
    language_counts = {}
    weekday_counts = {}
    errors_by_language = {}
    errors_by_weekday = {}

    skipped = {
        "incomplete_or_invalid_stage": 0,
        "invalid_current_total": 0,
        "fewer_than_three_comparisons": 0,
    }

    print("\n" + label)

    for target in sorted(
        films,
        key=lambda film: film["release"],
    ):
        target_day = stage_day(target["release"], stage)
        days = data_to(target, target_day)
        target_weekends = weekends(target, target_day)

        if (
            not days
            or not target_weekends
            or target_weekends[0] <= 0
            or days[0] <= 0
        ):
            skipped["incomplete_or_invalid_stage"] += 1
            continue

        current = sum(days)

        if current <= 0 or current > target["total"]:
            skipped["invalid_current_total"] += 1
            continue

        cutoff = target["release"] + dt.timedelta(
            days=target_day - 1
        )

        candidates = []

        for peer in films:
            if (
                peer["key"] == target["key"]
                or peer["language"] != target["language"]
                or peer["available"] > cutoff
            ):
                continue

            peer_day = stage_day(peer["release"], stage)
            peer_days = data_to(peer, peer_day)
            peer_weekends = weekends(peer, peer_day)

            if (
                not peer_days
                or not peer_weekends
                or peer_days[0] <= 0
                or peer_weekends[0] <= 0
            ):
                continue

            peer_current = sum(peer_days)

            if (
                peer_current <= 0
                or peer_current > peer["total"]
            ):
                continue

                        # Skip films much larger or smaller than the target,
            # matching the live page. STAGE_NO_SIZE_CAP=1 turns this off.
            if os.getenv("STAGE_NO_SIZE_CAP") != "1":
                size_ratio = peer_weekends[0] / target_weekends[0]

                if size_ratio > 5 or size_ratio < 1 / 5:
                    continue

            # Compare first full weekend size.
            distance = abs(
                math.log(
                    peer_weekends[0] / target_weekends[0]
                )
            )

            # Once week one is available, compare day-seven holds.
            if stage != "weekend1":
                if days[6] <= 0 or peer_days[6] <= 0:
                    continue

                target_hold = days[6] / days[0]
                peer_hold = peer_days[6] / peer_days[0]

                distance += abs(
                    math.log(peer_hold / target_hold)
                )

            # Compare second-weekend holds unless the workflow
            # explicitly asks for the version without this factor.
            if (
                stage == "weekend2"
                and os.getenv("STAGE_IGNORE_WEEKEND") != "1"
            ):
                if (
                    not target_weekends[1]
                    or not peer_weekends[1]
                ):
                    continue

                target_hold = (
                    target_weekends[1] / target_weekends[0]
                )

                peer_hold = (
                    peer_weekends[1] / peer_weekends[0]
                )

                distance += abs(
                    math.log(peer_hold / target_hold)
                )
            if os.getenv("STAGE_TEST_FACTORS") == "1":
                target_holiday = holiday_tags(
                    target["release"],
                    target_day,
                    target["language"],
                )

                peer_holiday = holiday_tags(
                    peer["release"],
                    peer_day,
                    peer["language"],
                )

                if target_holiday != peer_holiday:
                    distance += 0.1

                # Missing genres remain unknown; they are not
                # treated as a mismatch.
                if (
                    target["genres"]
                    and peer["genres"]
                    and not (
                        target["genres"] & peer["genres"]
                    )
                ):
                    distance += 0.1

            same_weekday = (
                peer["release"].weekday()
                == target["release"].weekday()
            )

            # Small experimental preference, not a restriction.
            if not same_weekday:
                distance += 0.1

            estimate = max(
                current,
                current * peer["total"] / peer_current,
            )

            candidates.append((
                distance,
                peer["title"],
                peer["release"].strftime("%a"),
                estimate,
            ))

        candidates.sort(
            key=lambda item: (item[0], item[1])
        )

        candidates = candidates[:5]

        if len(candidates) < 3:
            skipped["fewer_than_three_comparisons"] += 1
            continue

        estimates = [item[3] for item in candidates]
        estimate = statistics.median(estimates)

        signed_error = (
            (estimate - target["total"])
            / target["total"]
            * 100
        )

        errors.append(abs(signed_error))
        signed_errors.append(signed_error)

        if min(estimates) <= target["total"] <= max(estimates):
            range_hits += 1

        language = target["language"]
        language_counts[language] = (
            language_counts.get(language, 0) + 1
        )

        weekday = target["release"].strftime("%a")
        weekday_counts[weekday] = (
            weekday_counts.get(weekday, 0) + 1
        )
        errors_by_language.setdefault(
            language,
            [],
        ).append(abs(signed_error))

        errors_by_weekday.setdefault(
            weekday,
            [],
        ).append(abs(signed_error))

        names = ", ".join(
            item[1] + " (" + item[2] + ")"
            for item in candidates
        )

        print(
            "{} ({}): forecast ₹{:.2f} Cr; "
            "reference ₹{:.2f} Cr; error {:+.1f}%; "
            "peers: {}".format(
                target["title"],
                weekday,
                estimate,
                target["total"],
                signed_error,
                names,
            )
        )

    median_error = (
        round(statistics.median(errors), 1)
        if errors else "N/A"
    )

    median_signed = (
        round(statistics.median(signed_errors), 1)
        if signed_errors else "N/A"
    )

    print(
        "Films:", len(errors),
        "| Median absolute error:", median_error,
        "| Median signed error:", median_signed,
        "| Range covered:", str(range_hits) + "/" + str(len(errors)),
        "| Languages:", language_counts,
        "| Release weekdays:", weekday_counts,
    )
    print(
        "Skip counts among initially eligible films:",
        skipped,
    )

    saved_stages[stage] = {
        "label": label,
        "films": len(errors),
        "median_abs_error": median_error if errors else None,
        "median_signed_error": median_signed if errors else None,
        "range_hits": range_hits,
        "skipped": dict(skipped),
        "by_language": {
            name: {
                "films": len(values),
                "median_abs_error": round(statistics.median(values), 1),
            }
            for name, values in sorted(errors_by_language.items())
        },
    }

    for description, groups in (
        ("Language", errors_by_language),
        ("Release weekday", errors_by_weekday),
    ):
        for name, values in sorted(groups.items()):
            print(
                "  {} {}: {} films; "
                "median absolute error {:.1f}%".format(
                    description,
                    name,
                    len(values),
                    statistics.median(values),
                )
            )


print(
    "\nUses 3–5 earlier same-language films. "
    "The 0.1 distance penalty for a different release weekday "
    "is experimental. Current totals and daily rows may contain "
    "later revisions. A 30-day buffer does not prove that a final "
    "total was known at the forecast date. Samples may differ by "
    "stage; this is not a verified as-of backtest or calibrated "
    "probability."
)

# Save this run so results can be compared over time.
RESULTS_PATH = ROOT / "data" / "backtest_results.json"

run = {
    "date": dt.datetime.now(dt.timezone.utc).date().isoformat(),
    "factors": os.getenv("STAGE_TEST_FACTORS") == "1",
    "size_cap": os.getenv("STAGE_NO_SIZE_CAP") != "1",
    "films_with_genres": sum(bool(film["genres"]) for film in films),
    "films_total": len(films),
    "stages": saved_stages,
}

try:
    history = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    runs = history["runs"] if isinstance(history, dict) else []
except (OSError, ValueError, KeyError, TypeError):
    runs = []

# One entry per day and setting; a rerun replaces it.
runs = [
    old for old in runs
    if not (
        isinstance(old, dict)
        and old.get("date") == run["date"]
        and old.get("factors") == run["factors"]
        and old.get("size_cap") == run["size_cap"]
    )
]

runs.append(run)
runs = runs[-365:]

temporary = RESULTS_PATH.with_suffix(".tmp")

temporary.write_text(
    json.dumps({"runs": runs}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)

os.replace(temporary, RESULTS_PATH)
print("Saved", len(runs), "backtest runs to", RESULTS_PATH.name)
