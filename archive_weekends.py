"""
Save one observation of the latest completed weekend per India day.

Uses existing tracker and discovery files. Makes no network requests.
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


OUTPUT = Path("data/weekend_snapshots.json")

MOVIE_URL = re.compile(
    r"^https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+$"
)

IST = ZoneInfo("Asia/Kolkata")


def parse_timestamp(value):
    try:
        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            return None

        return parsed

    except (TypeError, ValueError):
        return None


def read_feed(path):
    with Path(path).open(encoding="utf-8") as file:
        feed = json.load(file)

    updated = parse_timestamp(feed.get("updatedAt"))

    if not isinstance(feed.get("films"), list) or updated is None:
        raise ValueError(f"Invalid feed: {path}")

    return feed, updated


def load_archive():
    if not OUTPUT.exists():
        return {
            "schemaVersion": 1,
            "snapshots": [],
        }

    with OUTPUT.open(encoding="utf-8") as file:
        archive = json.load(file)

    if (
        not isinstance(archive, dict)
        or archive.get("schemaVersion") != 1
        or not isinstance(archive.get("snapshots"), list)
    ):
        raise ValueError(
            "Invalid existing weekend archive; refusing to replace it"
        )

    return archive


def valid_days(film):
    dates = {}

    for day in film.get("days", []):
        if not isinstance(day, dict):
            continue

        date = day.get("date")
        value = day.get("indiaNet")

        if (
            not isinstance(date, str)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)
        ):
            continue

        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            continue

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 <= value < 1000000
        ):
            continue

        if date in dates:
            # Do not guess when the same date appears twice.
            dates[date] = None
        else:
            dates[date] = value

    return dates


def main():
    override = os.environ.get("ARCHIVE_NOW")

    if override:
        now = parse_timestamp(override)
    else:
        now = datetime.now(timezone.utc)

    if now is None:
        raise ValueError(
            "ARCHIVE_NOW must be an ISO timestamp with a timezone"
        )

    local = now.astimezone(IST)

    if local.hour < 10:
        print("Before 10:00 IST; no snapshot written")
        return

    tracker, tracker_time = read_feed("data/tracker.json")
    discovery, discovery_time = read_feed("data/discovered.json")

    for label, stamp in [
        ("tracker", tracker_time),
        ("discovery", discovery_time),
    ]:
        age = (now - stamp).total_seconds()

        if age < -300 or age > 48 * 3600:
            raise ValueError(
                f"{label} feed is stale or has a future timestamp"
            )

    archive = load_archive()

    today = local.date()

    # Use the latest Sunday that has already ended in India.
    days_since_sunday = (today.weekday() + 1) % 7 or 7

    weekend_end = today - timedelta(days=days_since_sunday)
    weekend_start = weekend_end - timedelta(days=2)

    capture_key = (
        weekend_start.isoformat(),
        today.isoformat(),
    )

    for item in archive["snapshots"]:
        if not isinstance(item, dict):
            continue

        existing_key = (
            item.get("weekendStart"),
            item.get("capturedIndiaDate"),
        )

        if existing_key == capture_key:
            print(
                "Snapshot already saved for this weekend "
                "and India date"
            )
            return

    # Match the two feeds by their source URL. If a feed contains
    # duplicate entries for a URL, leave that film out rather than
    # guessing which entry is correct.
    groups = {}

    for name, feed, feed_time in [
        ("tracker", tracker, tracker_time),
        ("discovery", discovery, discovery_time),
    ]:
        for film in feed["films"]:
            if not isinstance(film, dict):
                continue

            url = film.get("url")
            title = film.get("title")
            year = film.get("year")

            if (
                not isinstance(url, str)
                or not MOVIE_URL.fullmatch(url)
                or not isinstance(title, str)
                or not title.strip()
                or isinstance(year, bool)
                or not isinstance(year, int)
                or not isinstance(film.get("days"), list)
            ):
                continue

            group = groups.setdefault(url, {})

            if name in group:
                group["ambiguous"] = True
                continue

            if film.get("fetchedAt"):
                fetched = parse_timestamp(film.get("fetchedAt"))
            else:
                fetched = feed_time

            if (
                fetched is None
                or (fetched - now).total_seconds() > 300
            ):
                continue

            group[name] = (film, fetched)

    rows = []

    for url, group in groups.items():
        if group.get("ambiguous"):
            continue

        candidates = [
            group[name]
            for name in ("tracker", "discovery")
            if name in group
        ]

        if not candidates:
            continue

        candidate_years = {
            pair[0]["year"]
            for pair in candidates
        }

        if len(candidate_years) != 1:
            continue

        film, stamp = max(
            candidates,
            key=lambda pair: pair[1],
        )

        other = next(
            (
                pair[0]
                for pair in candidates
                if pair[0] is not film
            ),
            {},
        )

        language = (
            film.get("language")
            or other.get("language")
            or None
        )

        if str(language or "").strip().lower() in {
            "english",
            "hollywood",
            "en",
        }:
            continue

        days = valid_days(film)

        current_dates = [
            (
                weekend_start + timedelta(days=index)
            ).isoformat()
            for index in range(3)
        ]

        previous_dates = [
            (
                weekend_start
                - timedelta(days=7 - index)
            ).isoformat()
            for index in range(3)
        ]

        current = [
            (date, days[date])
            for date in current_dates
            if date in days and days[date] is not None
        ]

        if not current:
            continue

        previous = [
            days[date]
            for date in previous_dates
            if date in days and days[date] is not None
        ]

        total = round(
            sum(value for _, value in current),
            2,
        )

        change = None

        if (
            len(current) == 3
            and len(previous) == 3
            and sum(previous) > 0
        ):
            change = round(
                (total / sum(previous) - 1) * 100,
                1,
            )

        rows.append(
            {
                "title": film["title"].strip(),
                "year": film["year"],
                "language": language,
                "sourceUrl": url,
                "sourceUpdatedAt": stamp.isoformat(),
                "indiaNet": total,
                "daysReported": len(current),
                "dayValues": [
                    {
                        "date": date,
                        "indiaNet": value,
                    }
                    for date, value in current
                ],
                "changePercent": change,
            }
        )

    rows.sort(
        key=lambda row: (
            -row["indiaNet"],
            row["title"].casefold(),
        )
    )

    if not rows:
        print(
            "No reported weekend figures; "
            "no snapshot written"
        )
        return

    archive["snapshots"].append(
        {
            "weekendStart": weekend_start.isoformat(),
            "weekendEnd": weekend_end.isoformat(),
            "capturedAt": now.astimezone(
                timezone.utc
            ).isoformat(),
            "capturedIndiaDate": today.isoformat(),
            "trackerUpdatedAt": tracker_time.isoformat(),
            "discoveryUpdatedAt": discovery_time.isoformat(),
            "films": rows,
        }
    )

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary = OUTPUT.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            archive,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )

    os.replace(temporary, OUTPUT)

    print(
        f"Saved {weekend_start}–{weekend_end}: "
        f"{len(rows)} films at {local.isoformat()}"
    )


if __name__ == "__main__":
    main()
