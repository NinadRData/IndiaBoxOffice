"""Collect explicitly reported worldwide cumulative gross, in ₹ crore."""

import datetime as dt
import html.parser
import json
import os
import pathlib
import re
import tempfile
import time
import urllib.request

from zoneinfo import ZoneInfo

from sacnilk_amounts import parse_crore_amount


ROOT = pathlib.Path(__file__).resolve().parent
HOST = "https://www.sacnilk.com"
TODAY = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
MAX_REPORTS = 30


def fetch(url, prefix):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "BoxOfficeIndiaFeed/1.0 (daily snapshot)"
        },
    )

    with urllib.request.urlopen(request, timeout=25) as response:
        final_url = response.geturl()

        if (
            not final_url.startswith(prefix)
            or final_url.split("?", 1)[0].rstrip("/") != url.rstrip("/")
        ):
            raise ValueError("Unexpected redirect")

        data = response.read(10_000_001)

    if len(data) > 10_000_000:
        raise ValueError("Response too large")

    return data.decode("utf-8")


class ReportLinks(html.parser.HTMLParser):
    def __init__(self, slug):
        super().__init__()

        self.pattern = re.compile(
            r"^/quicknews/" + re.escape(slug) +
            r"(?:_Box_Office_Collection_Day_(\d+)|_Day_(\d+)_Box_Office_Collection)$",
            re.I,
        )

        self.links = {}

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return

        path = dict(attrs).get("href", "")
        match = self.pattern.fullmatch(path)

        if match:
            day = int(match.group(1) or match.group(2))

            if 1 <= day <= 180:
                self.links[day] = HOST + path


class WorldwideParagraph(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.current = []
        self.paragraphs = []

    def handle_starttag(self, tag, attrs):
        if (
            not self.depth
            and tag == "p"
            and dict(attrs).get("data-sn-para") == "overseas-standing"
        ):
            self.depth = 1
            self.current = []

    def handle_data(self, data):
        if self.depth:
            self.current.append(data)

    def handle_endtag(self, tag):
        if self.depth and tag == "p":
            self.depth = 0
            self.paragraphs.append(
                " ".join(" ".join(self.current).split())
            )


class ReportText(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip = tag

    def handle_endtag(self, tag):
        if tag == self.skip:
            self.skip = None

    def handle_data(self, data):
        if self.skip is None:
            self.parts.append(data)


def extract_worldwide(html, day, *, allow_prose=True):
    text = ReportText()
    text.feed(html)
    labeled = re.findall(
        r"\bWorldwide\s+gross\s*[·:]\s*"
        r"(?:to\s+date\s*\(Day\s+(\d+)\)|(\d+)\s+days?)\s*"
        r"₹\s*([\d,]+(?:\.\d+)?)\s*(crores?|cr|lakhs?|l)\b",
        " ".join(text.parts),
        re.I,
    )

    if labeled:
        amounts = {
            parse_crore_amount(raw, unit)
            for recap_day, total_days, raw, unit in labeled
            if int(recap_day or total_days) == day
        }
        return next(iter(amounts)) if len(amounts) == 1 else None

       if not allow_prose:
        return None

    if day == 1:
        legacy = re.findall(
            r"\b1\s+Day\s+Worldwide\s+Collection\s*[:·]?\s*"
            r"₹\s*([\d,]+(?:\.\d+)?)\s*(crores?|cr|lakhs?|l)\b",
            " ".join(text.parts),
            re.I,
        )
        amounts = {parse_crore_amount(raw, unit) for raw, unit in legacy}
        if amounts:
            return next(iter(amounts)) if len(amounts) == 1 else None

    parser = WorldwideParagraph()
    parser.feed(html)

    if len(parser.paragraphs) != 1:
        return None

    matches = re.findall(
        r"\bworldwide\s+gross(?:\s+collection)?\s+to\s*"
        r"₹\s*([\d,]+(?:\.\d+)?)\s*(crores?|cr|lakhs?|l)\b",
        parser.paragraphs[0],
        re.I,
    )

    if len(matches) != 1:
        return None

    return parse_crore_amount(*matches[0])


def read_json(path, default):
    if not path.exists():
        return default

    with path.open(encoding="utf-8") as file:
        return json.load(file)

def retry_delayed(record, day, now):
    attempts = record.get("missingReportAttempts", {})

    if not isinstance(attempts, dict):
        return False

    try:
        when = dt.datetime.fromisoformat(
            str(attempts.get(str(day), "")).replace("Z", "+00:00")
        )

        if when.tzinfo is None:
            return False

        elapsed = now - when

        return dt.timedelta(0) <= elapsed < dt.timedelta(days=7)

    except (ValueError, TypeError, OverflowError):
        return False


def record_missing_failure(record, day, when):
    attempts = record.get("missingReportAttempts")

    if not isinstance(attempts, dict):
        attempts = {}
        record["missingReportAttempts"] = attempts

    attempts[str(day)] = when.isoformat()


def write_json(path, data):
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")
        temporary = file.name

    os.replace(temporary, path)


def main():
    output_path = ROOT / "data" / "worldwide.json"

    old = read_json(output_path, {"films": []})

    if not isinstance(old, dict) or not isinstance(old.get("films"), list):
        raise ValueError(
            "Invalid existing worldwide data; refusing to replace it"
        )

    saved = {}

    for film in old["films"]:
        if not isinstance(film, dict) or not isinstance(film.get("url"), str):
            raise ValueError(
                "Invalid existing film; refusing to replace it"
            )

        saved[film["url"]] = film

    sources = [
        read_json(ROOT / "data" / name, {"films": []})
        for name in ("tracker.json", "discovered.json", "historical.json")
    ]

    active = {}

    for source in sources:
        for film in source.get("films", []):
            if (
                not isinstance(film, dict)
                or not isinstance(film.get("days"), list)
            ):
                continue

            url = film.get("url", "")

            if not re.fullmatch(
                r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+",
                url,
            ):
                continue

            dates = [
                day.get("date")
                for day in film["days"]
                if (
                    isinstance(day, dict)
                    and isinstance(day.get("date"), str)
                    and re.fullmatch(
                        r"\d{4}-\d{2}-\d{2}",
                        day["date"],
                    )
                )
            ]

            try:
                latest = max(
                    dt.date.fromisoformat(date)
                    for date in dates
                )
            except (ValueError, TypeError):
                continue

            age = (TODAY - latest).days

            if age < 0 or (age > 90 and source.get("kind") != "historical"):
                continue

            stamp = (
                film.get("fetchedAt")
                or source.get("updatedAt")
                or ""
            )

            try:
                when = dt.datetime.fromisoformat(
                    stamp.replace("Z", "+00:00")
                )

                if when.tzinfo is None:
                    continue

            except (ValueError, AttributeError):
                continue

            if url not in active or when > active[url][0]:
                active[url] = (when, film, age)

    jobs_recent = []
    jobs_missing = []
    now = dt.datetime.now(dt.timezone.utc)

    reference = read_json(
        ROOT / "data" / "historical_totals.json",
        {"films": []},
    )
    opening_candidates = {}

    for film in reference.get("films", []):
        if not isinstance(film, dict):
            continue

        url = film.get("url")
        title = film.get("title")
        year = film.get("year")

        if (
            not isinstance(url, str)
            or not re.fullmatch(r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+", url)
            or url in active
            or not isinstance(title, str)
            or not title.strip()
            or not isinstance(year, int)
            or not 1888 <= year <= TODAY.year        ):
            continue

        record = saved.get(url, {})
        has_opening_report = any(
            isinstance(point, dict)
            and point.get("day") == 1
            and str(point.get("reportUrl") or "").startswith(HOST + "/quicknews/")
            for point in record.get("points", [])
        )

        if has_opening_report or retry_delayed(record, 1, now):
            continue

        opening_candidates[url] = {
            "url": url,
            "title": title,
            "year": year,
            "openingOnly": True,
        }

    opening_urls = sorted(opening_candidates)
    if opening_urls:
        offset = TODAY.toordinal() * 4 % len(opening_urls)
        opening_urls = opening_urls[offset:] + opening_urls[:offset]

        for url in opening_urls[:4]:
            film = opening_candidates[url]
            age = (TODAY - dt.date(film["year"], 12, 31)).days
            active[url] = (now, film, max(age, 15))

    for _, film, age in active.values():
        url = film["url"]

        if (
            not isinstance(film.get("title"), str)
            or not isinstance(film.get("year"), int)
        ):
            continue

        slug = url.rsplit("/", 1)[-1]

        try:
            movie_html = fetch(url, HOST + "/movie/")
            parser = ReportLinks(slug)
            parser.feed(movie_html)

        except (OSError, ValueError, UnicodeError) as error:
            print(
                "Movie report links unavailable:",
                film["title"],
                str(error),
            )
            continue

        existing = saved.get(
            url,
            {
                "url": url,
                "title": film["title"],
                "year": film["year"],
                "points": [],
            },
        )

        if not isinstance(existing.get("points"), list):
            raise ValueError(
                "Invalid existing points; refusing to replace data"
            )

        saved[url] = existing

        existing_days = {
            point.get("day")
            for point in existing["points"]
            if isinstance(point, dict)
            and (
                point.get("day") != 1
                or str(point.get("reportUrl") or "").startswith(HOST + "/quicknews/")
            )
        }

        reported_days = {1} if film.get("openingOnly") else {
            day.get("day")
            for day in film["days"]
            if isinstance(day, dict) and isinstance(day.get("day"), int)
        }

        if age <= 14 and reported_days:
            latest_day = max(reported_days)
            amount = extract_worldwide(
                movie_html, latest_day, allow_prose=False
            )
            current = next(
                (point for point in existing["points"]
                 if point["day"] == latest_day),
                None,
            )
            if (
                amount is not None
                and isinstance(film.get("indiaNet"), (int, float))
                and amount >= film["indiaNet"]
                and (current is None or current.get("reportUrl") == url)
            ):
                point = {
                    "day": latest_day,
                    "worldwideGross": amount,
                    "reportUrl": url,
                    "fetchedAt": now.isoformat(),
                }
                if current is None:
                    existing["points"].append(point)
                    existing["points"].sort(key=lambda point: point["day"])
                else:
                    current.update(point)

                if 1 in reported_days:
            parser.links.setdefault(
                1, HOST + f"/quicknews/{slug}_Day_1_Box_Office_Collection"
            )

        available = sorted(set(parser.links) & reported_days)

        if not available:
            continue

        # Refresh recent reports for active films. For older films,
        # use the request budget to fill missing historical days.
        recent = set(available[-3:]) if age <= 14 else set()

        for day in available:
            job = (
                film,
                day,
                parser.links[day],
                available[-1] - day,
            )

            if day in recent:
                jobs_recent.append(job)
            elif (
                day not in existing_days
                and not retry_delayed(existing, day, now)
            ):
                jobs_missing.append(job)

    # Rotate films so a large release slate does not always
    # prioritize the same titles.
    urls = sorted({
        job[0]["url"]
        for job in jobs_recent + jobs_missing
    })

    if urls:
        shift = TODAY.toordinal() % len(urls)
        urls = urls[shift:] + urls[:shift]

    order = {
        url: index
        for index, url in enumerate(urls)
    }

    jobs_recent.sort(
        key=lambda job: (
            job[3],
            order[job[0]["url"]],
        )
    )

    jobs_missing.sort(
        key=lambda job: (
            job[1],
            order[job[0]["url"]],
        )
    )

    recent_limit = min(20, MAX_REPORTS, len(jobs_recent))

    chosen = (
        jobs_recent[:recent_limit]
        + jobs_missing[:MAX_REPORTS - recent_limit]
    )

    if len(chosen) < MAX_REPORTS:
        chosen += jobs_recent[
            recent_limit:
            recent_limit + MAX_REPORTS - len(chosen)
        ]

    attempted = 0
    updated = 0

    for film, day, report, _ in chosen:
        attempted += 1
        record = saved[film["url"]]

        was_missing = not any(
            isinstance(point, dict) and point.get("day") == day
            for point in record["points"]
        )

        try:
            next_report = re.sub(
                r"_Day_\d+(?=$|_Box_Office_Collection$)",
                f"_Day_{day + 1}", report, flags=re.I            )
            amount = None

            for source_url, allow_prose in ((report, True), (next_report, False)):
                try:
                    text = fetch(source_url, HOST + "/quicknews/")
                    amount = extract_worldwide(
                        text, day, allow_prose=allow_prose
                    )
                except (OSError, ValueError, UnicodeError) as error:
                    print("Worldwide report unavailable:", source_url, str(error))

                if amount is not None:
                    report = source_url
                    break

                if allow_prose:
                    time.sleep(0.25)

            if amount is None:
                if was_missing:
                    record_missing_failure(record, day, now)

                print(
                    "No explicit worldwide cumulative figure:",
                    film["title"],
                    day,
                )
                continue

            record = saved[film["url"]]

            # Keep the previous successful value if a fetch fails.
            record["points"] = [
                point
                for point in record["points"]
                if not (
                    isinstance(point, dict)
                    and point.get("day") == day
                )
            ]

            record["points"].append({
                "day": day,
                "worldwideGross": amount,
                "reportUrl": report,
                "fetchedAt": dt.datetime.now(
                    dt.timezone.utc
                ).isoformat(),
            })

            record["points"].sort(
                key=lambda point: point["day"]
            )

            attempts = record.get("missingReportAttempts")

            if isinstance(attempts, dict):
                attempts.pop(str(day), None)

            updated += 1

        except (OSError, ValueError, UnicodeError) as error:
            if was_missing:
                record_missing_failure(record, day, now)

            print(
                "Worldwide report unavailable:",
                film["title"],
                day,
                str(error),
            )

        finally:
            time.sleep(0.25)

    output = {
        "updatedAt": dt.datetime.now(
            dt.timezone.utc
        ).isoformat(),
        "films": list(saved.values()),
    }

    write_json(output_path, output)

    discovery_path = ROOT / "data" / "discovered.json"
    discovery = read_json(discovery_path, {"films": []})
    changed = False

    for film in discovery["films"]:
        days = film.get("days") or []
        record = saved.get(film.get("url"))
        if not days or not record or record.get("year") != film.get("year"):
            continue

        latest_day = max(day["day"] for day in days)
        point = next(
            (point for point in record["points"] if point["day"] == latest_day),
            None,
        )
        if point is None or point["worldwideGross"] < film["indiaNet"]:
            continue

        fields = {
            "worldwideGross": point["worldwideGross"],
            "worldwideGrossDay": latest_day,
            "worldwideGrossSource": point["reportUrl"],
        }
        if any(film.get(key) != value for key, value in fields.items()):
            film.update(fields)
            changed = True

    if changed:
        write_json(discovery_path, discovery)

    print(
        "Worldwide reports checked:",
        attempted,
        "updated:",
        updated,
    )


if __name__ == "__main__":
    main()
