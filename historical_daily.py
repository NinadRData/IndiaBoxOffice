"""Build a verified historical India-net data library from Sacnilk."""

import datetime as dt
import html.parser
import json
import os
import pathlib
import re
import tempfile
import time
import urllib.request

from discover import extract_reported_amount
from worldwide_sync import extract_worldwide
ROOT = pathlib.Path(__file__).resolve().parent
HOST = "https://www.sacnilk.com"

# Add more films here after verifying their title, year, and Sacnilk URL.
SOURCES = [
    {
        "title": "Lokah: Chapter 1 – Chandra",
        "year": 2025,
        "url": HOST + "/movie/Lokah_Chapter_1_2025",
    },
    {
        "title": "Vaazha 2: Biopic of a Billion Bros",
        "year": 2026,
        "url": HOST + "/movie/Vaazha_2_Biopic_of_a_Billion_Bros_2026",
    },
        {
        "title": "Jawan",
        "year": 2023,
        "url": HOST + "/movie/Jawan_2023",
    },
    {
        "title": "Pathaan",
        "year": 2023,
        "url": HOST + "/movie/Pathan_2022",
    },
    {
        "title": "RRR",
        "year": 2022,
        "url": HOST + "/movie/RRR_2020",
    },
    {
        "title": "KGF Chapter 2",
        "year": 2022,
        "url": HOST + "/movie/KGF_Chapter_2_2020",
    },
]


class Rows(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.panel = False
        self.depth = 0
        self.row = None
        self.cell = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if (
            not self.panel
            and tag == "div"
            and attrs.get("data-ds-dpanel") == "all"
        ):
            self.panel = True
            self.depth = 1
            return

        if not self.panel:
            return

        if tag == "div":
            self.depth += 1

        if tag == "tr":
            self.row = []

        if tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if not self.panel:
            return

        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell = None

        if tag == "tr" and self.row is not None:
            if len(self.row) >= 2:
                day = re.search(r"\bDay\s+(\d+)\b", self.row[0])

                date = re.search(
                    r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+"
                    r"(\d{1,2})\s+"
                    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b",
                    self.row[0],
                )

                amount = re.fullmatch(
                    r"₹\s*([\d,]+(?:\.\d+)?)\s*(Cr|L)(?:\s*\*)?",
                    self.row[1],
                    re.I,
                )

                if day and date and amount:
                    value = float(amount.group(1).replace(",", ""))

                    if amount.group(2).lower() == "l":
                        value /= 100

                    self.rows.append(
                        (
                            int(day.group(1)),
                            int(date.group(1)),
                            dt.datetime.strptime(date.group(2), "%b").month,
                            value,
                        )
                    )

            self.row = None

        if tag == "div":
            self.depth -= 1
            if self.depth == 0:
                self.panel = False


def parse(html, source):
    config = re.search(
        r'<script[^>]*id="ratingWidgetConfig"[^>]*>(.*?)</script>',
        html,
        re.S,
    )

    if not config:
        raise ValueError("No release date metadata")

    release = (
        json.loads(config.group(1))
        .get("targets", {})
        .get("movie", {})
        .get("open_date")
    )

    start = dt.date.fromisoformat(release)

    if start.year != source["year"]:
        raise ValueError("Release year mismatch")

    parser = Rows()
    parser.feed(html)

    if not parser.rows:
        raise ValueError("No daily rows")

    result = []
    seen = set()

    for day, date, month, amount in parser.rows:
        if day < 1:
            continue

        actual = start + dt.timedelta(days=day - 1)

        if (
            actual.day != date
            or actual.month != month
            or day in seen
            or amount < 0
        ):
            raise ValueError("Unexpected day or duplicate")

        seen.add(day)
        result.append(
            {
                "day": day,
                "date": actual.isoformat(),
                "indiaNet": amount,
            }
        )

    result.sort(key=lambda row: row["day"])

    if not result or result[0]["day"] != 1:
        raise ValueError("Missing day 1")

    budget = extract_reported_amount(html, r"(?:Production\s+)?Budget")
    last_day = result[-1]["day"]
    last_date = dt.date.fromisoformat(result[-1]["date"])
    india_so_far = sum(row["indiaNet"] for row in result)
    completed_india_net = None
    worldwide = None

    if (dt.date.today() - last_date).days >= 60:
        completed_india_net = extract_reported_amount(
            html, r"(?:Total\s+)?India\s+Nett?(?:\s+Collection)?"
        )
        if completed_india_net is not None and completed_india_net + 0.01 < india_so_far:
            completed_india_net = None

        worldwide = extract_worldwide(html, last_day, allow_prose=False)
        if worldwide is not None and worldwide + 0.01 < india_so_far:
            worldwide = None

    return {
        "title": source["title"],
        "year": source["year"],
        "url": source["url"],
        "release": release,
        "language": source.get("language"),
        "days": result,
        "completedIndiaNet": completed_india_net,
        "budget": budget,
        "budgetSource": source["url"] if budget is not None else None,
        "worldwideGross": worldwide,
        "worldwideGrossDay": last_day if worldwide is not None else None,
        "worldwideGrossSource": source["url"] if worldwide is not None else None,
        "worldwideChecked": True,
        "fetchedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
    }




def main():
    path = ROOT / "data" / "historical.json"

    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
    else:
        old = {"films": []}

    if not isinstance(old, dict) or not isinstance(old.get("films"), list):
        raise ValueError("Invalid previous historical data")

    saved = {film["url"]: film for film in old["films"]}
    updated = 0

        # Begin with the manually verified seed films.
    sources = list(SOURCES)
    known_urls = {film["url"] for film in sources}
    seed_path = ROOT / "data" / "historical-seeds.json"
    if seed_path.exists():
        entries = json.loads(seed_path.read_text(encoding="utf-8"))["films"]
        for film in entries:
            if (
                not isinstance(film, dict)
                or type(film.get("year")) is not int
                or not 1888 <= film["year"] <= dt.date.today().year
                or not isinstance(film.get("title"), str)
                or not film["title"].strip()
                or not isinstance(film.get("url"), str)
                or not re.fullmatch(r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+", film["url"])
            ):
                raise ValueError("Invalid verified historical seed")
            if film["url"] not in known_urls:
                known_urls.add(film["url"])
                sources.append(film)

    # Discover 2025 films from the existing box-office snapshot.
    snapshot_path = ROOT / "data" / "sacnilk.json"

    try:
        if snapshot_path.exists():
            snapshot = json.loads(
                snapshot_path.read_text(encoding="utf-8")
            )

            films = snapshot.get("films", [])

            if not isinstance(films, list):
                raise ValueError("Snapshot films must be a list")

            for film in films:
                if not isinstance(film, dict):
                    continue

                title = film.get("title")
                year = film.get("year")
                url = film.get("url")

                if (
                    year != 2025
                    or not isinstance(title, str)
                    or not title.strip()
                    or not isinstance(url, str)
                    or not re.fullmatch(
                        r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+",
                        url,
                    )
                    or url in known_urls
                ):
                    continue

                sources.append({
                    "title": title,
                    "year": year,
                    "url": url,
                })

                known_urls.add(url)

    except (OSError, ValueError, TypeError, AttributeError) as error:
        print("Could not read snapshot candidates:", str(error))
            # Find older films that already have an unambiguous title and year
    # in the site's existing film data.
    totals_path = ROOT / "data" / "historical_totals.json"
    totals_data = {}

    try:
        if totals_path.exists():
            totals_data = json.loads(
                totals_path.read_text(encoding="utf-8")
            )

            candidates = []

            for film in totals_data.get("films", []):
                if not isinstance(film, dict):
                    continue

                title = film.get("title")
                year = film.get("year")
                url = film.get("url")

                if (
                    not isinstance(title, str)
                    or not title.strip()
                    or type(year) is not int
                    or not 2021 <= year < dt.date.today().year
                    or not isinstance(url, str)
                    or not re.fullmatch(
                        r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+",
                        url,
                    )
                    or url in known_urls
                    or url in saved
                ):
                    continue

                candidates.append({
                    "title": title,
                    "year": year,
                    "url": url,
                })

            # Rotate the starting point each day so a failing source
            # does not permanently block later candidates.
            candidates.sort(key=lambda item: item["url"])

            if candidates:
                offset = (
                    dt.datetime.now(dt.timezone.utc).date().toordinal() * 5
                ) % len(candidates)

                candidates = candidates[offset:] + candidates[:offset]

            for film in candidates[:5]:
                if film["url"] not in known_urls:
                    sources.append(film)
                    known_urls.add(film["url"])

            print(
                "Verified reference films queued:",
                min(5, len(candidates)),
            )

    except (OSError, ValueError, TypeError, AttributeError) as error:
        print("Could not select older database matches:", str(error))

    # Queue older Malayalam films from the verified industry list.
    malayalam_candidates = []

    try:
        totals_path = ROOT / "data" / "historical_totals.json"

        if totals_path.exists():
            reference = json.loads(
                totals_path.read_text(encoding="utf-8")
            )
            labels = {}

            for item in reference.get("industryFilms", []):
                if (
                    isinstance(item, dict)
                    and item.get("industry") in ("Malayalam", "Kannada", "Tamil", "Telugu", "Hindi")
                ):
                    key = (item.get("url"), item.get("year"))
                    labels.setdefault(key, set()).add(item["industry"])

            for film in reference.get("films", []):
                if not isinstance(film, dict):
                    continue

                title = film.get("title")
                year = film.get("year")
                url = film.get("url")

                industries = set(labels.get((url, year), set()))

                if film.get("industry") in ("Malayalam", "Kannada", "Tamil", "Telugu", "Hindi"):
                    industries.add(film["industry"])

                if (
                    len(industries) != 1
                    or not isinstance(title, str)
                    or not title.strip()
                    or not isinstance(year, int)
                    or not 2021 <= year < dt.date.today().year
                    or not isinstance(url, str)
                    or not re.fullmatch(
                        r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+",
                        url,
                    )
                    or url in known_urls
                    or url in saved
                ):
                    continue

                malayalam_candidates.append({
                    "title": title,
                    "year": year,
                    "url": url,
                })

            malayalam_candidates.sort(key=lambda film: film["url"])

            if malayalam_candidates:
                offset = (
                    dt.datetime.now(dt.timezone.utc).date().toordinal() * 3
                ) % len(malayalam_candidates)

                malayalam_candidates = (
                    malayalam_candidates[offset:]
                    + malayalam_candidates[:offset]
                )

            for film in malayalam_candidates[:3]:
                if film["url"] not in known_urls:
                    sources.append(film)
                    known_urls.add(film["url"])

            print(
                "Malayalam candidates queued:",
                min(3, len(malayalam_candidates)),
            )

    except (OSError, ValueError, TypeError, AttributeError) as error:
        print("Could not select Malayalam candidates:", str(error))

    reference = totals_data if isinstance(totals_data, dict) else {}
    priority = {}

    for film in reference.get("films", []) + reference.get("annualFilms", []):
        if not isinstance(film, dict):
            continue

        url = film.get("url", "")
        india_net = film.get("indiaNet")

        if (
            not isinstance(url, str)
            or not re.fullmatch(r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+", url)
            or url in known_urls
            or saved.get(url, {}).get("worldwideChecked")
            or not isinstance(india_net, (int, float))
            or india_net < 100
            or not isinstance(film.get("title"), str)
            or not film["title"].strip()
            or type(film.get("year")) is not int
            or not 1888 <= film["year"] <= dt.date.today().year
        ):
            continue

        priority[url] = film

    ranked = sorted(
        priority.values(),
        key=lambda film: (-film["indiaNet"], film["url"]),
    )
    remaining = ranked[5:]
    offset = dt.date.today().toordinal() * 5 % len(remaining) if remaining else 0
    selected = ranked[:5] + (remaining[offset:] + remaining[:offset])[:5]

    for film in selected:
        sources.append(film)
        known_urls.add(film["url"])

    backfill = sorted(
        (film for url, film in saved.items()
         if url not in known_urls and not film.get("worldwideChecked")),
        key=lambda film: film["url"],
    )
    if backfill:
        offset = dt.date.today().toordinal() * 8 % len(backfill)
        sources.extend((backfill[offset:] + backfill[:offset])[:8])

      # Backfill movie URLs already identified by the site's collectors.
    extra = {}
    for filename in ("sacnilk.json", "reception.json", "discovered.json"):
        try:
            feed = json.loads((ROOT / "data" / filename).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue

        for film in feed.get("films", []):
            if not isinstance(film, dict):
                continue

            title = film.get("title")
            year = film.get("year")
            url = film.get("url")
            if (
                not isinstance(title, str) or not title.strip()
                or type(year) is not int or not 1888 <= year <= dt.date.today().year
                or not isinstance(url, str)
                or not re.fullmatch(r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+", url)
                or url in known_urls or url in saved
            ):
                continue

            extra.setdefault(url, {
                "title": title,
                "year": year,
                "url": url,
                "language": film.get("language"),
            })

    batch = sorted(extra.values(), key=lambda film: film["url"])
    if batch:
        offset = dt.date.today().toordinal() * 12 % len(batch)
        batch = (batch[offset:] + batch[:offset])[:12]
        sources.extend(batch)
        print("Additional verified movie URLs queued:", len(batch))

       # Backfill recent films from known source URLs at any collection level.
    languages = {"Hindi", "Tamil", "Telugu", "Malayalam", "Kannada"}
    labels = {}
    for film in reference.get("industryFilms", []):
        if isinstance(film, dict) and film.get("industry") in languages:
            key = (film.get("url"), film.get("year"))
            labels.setdefault(key, set()).add(film["industry"])

    backlog = {}
    current_year = dt.date.today().year
    for film in reference.get("films", []) + reference.get("annualFilms", []):
        if not isinstance(film, dict):
            continue

        url = film.get("url")
        year = film.get("year")
        title = film.get("title")
        if (
            not isinstance(url, str)
            or not re.fullmatch(r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+", url)
            or type(year) is not int
            or not current_year - 3 <= year <= current_year
            or not isinstance(title, str)
            or not title.strip()
        ):
            continue

        choices = labels.get((url, year), set()) | {
            value for value in (film.get("language"), film.get("industry"))
            if value in languages
        }
        if len(choices) == 1:
            backlog[url] = {
                "title": title,
                "year": year,
                "url": url,
                "language": next(iter(choices)),
            }

    queued = {film["url"] for film in sources}
    pending = sorted(
        (film for url, film in backlog.items()
         if url not in queued and url not in saved),
        key=lambda film: (film["language"], film["url"]),
    )
    if pending:
        offset = dt.date.today().toordinal() * 12 % len(pending)
        batch = (pending[offset:] + pending[:offset])[:12]
        sources.extend(batch)
        print("Recent releases queued:", len(batch), "of", len(pending))

    print("Historical candidates:", len(sources))

    for source in sources:
        previous = saved.get(source["url"])

        # The first metadata check bypasses the normal monthly wait.
        if previous and previous.get("worldwideChecked") and "completedIndiaNet" in previous:
            try:
                last = dt.datetime.fromisoformat(
                    previous.get("fetchedAt", "").replace("Z", "+00:00")
                )

                if (
                    last.tzinfo
                    and (
                        dt.datetime.now(dt.timezone.utc) - last
                    ).total_seconds() < 30 * 86400
                ):
                    continue
            except (ValueError, AttributeError):
                pass

        try:
            request = urllib.request.Request(
                source["url"],
                headers={"User-Agent": "BoxOfficeIndiaFeed/1.0 (daily snapshot)"},
            )

            with urllib.request.urlopen(request, timeout=25) as response:
                final_url = response.geturl().split("?", 1)[0].rstrip("/")

                if final_url != source["url"].rstrip("/"):
                    raise ValueError("Unexpected redirect")

                content = response.read(10_000_001)

            if len(content) > 10_000_000:
                raise ValueError("Page too large")

            parsed = parse(content.decode("utf-8"), source)

            # Keep an existing longer history if a new scrape is incomplete.
            if previous and len(parsed["days"]) < len(previous.get("days", [])):
                print("Shorter scrape; retaining previous:", source["title"])
                continue

            saved[source["url"]] = parsed
            updated += 1
            print(source["title"], len(parsed["days"]), "daily rows")

        except (OSError, ValueError, UnicodeError, TypeError, KeyError) as error:
            print("Historical collection failed:", source["title"], str(error))

        time.sleep(0.5)

    if not updated:
        print("No historical changes")
        return

    output = {
        "kind": "historical",
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "films": list(saved.values()),
    }

    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        delete=False,
    ) as file:
        json.dump(output, file, ensure_ascii=False, indent=2)
        file.write("\n")
        temporary = file.name

    os.replace(temporary, path)


if __name__ == "__main__":
    main()
