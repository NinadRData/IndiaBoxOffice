import datetime as dt
from html.parser import HTMLParser
import json
import os
import pathlib
import re
import tempfile
import time
import urllib.request
from zoneinfo import ZoneInfo
from tracker import parse_movie_days
from worldwide_sync import extract_worldwide

ROOT = pathlib.Path(__file__).resolve().parent
HOST = "https://www.sacnilk.com"
TODAY = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()

LANGS = {
    "Hindi", "Telugu", "Tamil", "Malayalam", "Kannada",
    "Marathi", "Punjabi", "Bengali", "Gujarati",
    "Assamese", "Odia", "Bhojpuri",
}


class BudgetText(HTMLParser):
    blocks = {
        "article", "br", "dd", "div", "dt", "li", "p", "section",
        "td", "th", "tr",
    }

    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip = tag
        elif not self.skip and tag in self.blocks:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == self.skip:
            self.skip = None
        elif not self.skip and tag in self.blocks:
            self.parts.append("\n")

    def handle_data(self, value):
        if not self.skip and value.strip():
            self.parts.append(" ".join(value.split()) + " ")


def extract_reported_amount(html, field_pattern):
    parser = BudgetText()
    parser.feed(html)
    lines = [
        line.strip() for line in "".join(parser.parts).splitlines()
        if line.strip()
    ]

    label = re.compile(rf"(?:{field_pattern})\s*:?", re.I)
    inline = re.compile(rf"(?:{field_pattern})\s*:?\s*(₹.+)", re.I)
    currency = re.compile(
        r"₹\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(crores?|cr|lakhs?|l)",
        re.I,
    )
    amounts = set()

    for index, line in enumerate(lines):
        match = inline.fullmatch(line)
        if match:
            value_text = match.group(1)
        elif label.fullmatch(line) and index + 1 < len(lines):
            value_text = lines[index + 1]
        else:
            continue

        amount = currency.fullmatch(value_text)
        if not amount:
            continue

        value = float(amount.group(1).replace(",", ""))
        if amount.group(2).lower() in {"l", "lakh", "lakhs"}:
            value /= 100
        if 0 < value < float("inf"):
            amounts.add(value)

    return next(iter(amounts)) if len(amounts) == 1 else None


class Discovery(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside = False
        self.links = []
        self.link = None
        self.name = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()

        if tag == "ul" and "ds-runlist" in classes:
            self.inside = True

        if (
            self.inside
            and tag == "a"
            and "ds-lrow__name" in classes
        ):
            path = attrs.get("href", "")
            if re.fullmatch(r"/movie/[A-Za-z0-9_-]+", path):
                self.link = HOST + path
                self.name = []

    def handle_data(self, data):
        if self.link:
            self.name.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.link:
            title = " ".join("".join(self.name).split())
            self.links.append((self.link, title))
            self.link = None

        if tag == "ul":
            self.inside = False


def fetch(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "BoxOfficeIndiaFeed/1.0 (daily film discovery)"
        },
    )

    with urllib.request.urlopen(request, timeout=25) as response:
        if not response.geturl().startswith(HOST + "/"):
            raise ValueError("Unexpected redirect")

        data = response.read(10_000_001)

    if len(data) > 10_000_000:
        raise ValueError("Page too large")

    return data.decode("utf-8")


def main():
    parser = Discovery()
    parser.feed(fetch(HOST + "/latest-boxoffice-collection"))

    if not parser.links:
        raise ValueError(
            "In-cinemas list not found; previous data kept."
        )

    path = ROOT / "data" / "discovered.json"

    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
    else:
        old = {"films": []}

    cache = {
        film["url"]: film
        for film in old.get("films", [])
    }

    # Optional fallback for films missing from the discovery list.
    manual_path = ROOT / "manual-films.json"

    if manual_path.exists():
        manual = json.loads(
            manual_path.read_text(encoding="utf-8")
        )

        if not isinstance(manual, list):
            raise ValueError("manual-films.json must be a list")

        for item in manual:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("title"), str)
                or not re.fullmatch(
                    r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+",
                    item.get("url", ""),
                )
            ):
                raise ValueError(
                    "Invalid manual film: provide a title "
                    "and a Sacnilk movie URL."
                )

            parser.links.append((item["url"], item["title"]))

       booking_seeds = {}
    booking_path = ROOT / "data" / "advance_bookings.json"
    if booking_path.exists():
        try:
            booking_feed = json.loads(booking_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            print("Booking discovery seeds unavailable:", error)
            booking_feed = {}

        for film in booking_feed.get("archive", {}).values():
            url = film.get("movieUrl")
            title = film.get("title")
            try:
                release_date = dt.date.fromisoformat(film.get("releaseDate") or "")
            except ValueError:
                continue

            if (title and 0 <= (TODAY - release_date).days <= 14
                    and re.fullmatch(r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+", url or "")):
                booking_seeds[url] = (title, release_date.isoformat())

    candidates = dict(parser.links)
    for url, (title, _) in booking_seeds.items():
        candidates.setdefault(url, title)

    for url, title in candidates.items():
        try:
            time.sleep(1)
            html = fetch(url)

            # Inspect the movie's tags, not the site navigation.
            section = re.search(
                r'<div class="tag-section\b[\s\S]*?</div>\s*</div>',
                html,
            )
            if not section:
                continue

            tags = re.findall(
                r'href="/tag/([^"/?]+)"',
                section.group(0),
            )

            if "Hollywood" in tags:
                if url not in booking_seeds or "English" not in tags:
                    continue
                language = "English"
            else:
                language = next((tag for tag in tags if tag in LANGS), None)
                if not language:
                    continue

            days = sorted(
                parse_movie_days(html),
                key=lambda day: day["day"],
            )

            if (
                not title
                or len(title) > 150
                or not days
                or any(
                    day["day"] != index + 1
                    for index, day in enumerate(days)
                )
            ):
                continue

            release = days[0]["date"]
            if release > TODAY.isoformat():
                continue

            if url in booking_seeds and release != booking_seeds[url][1]:
                print("Booking release date differs from box office Day 1:", title)
                if "Hollywood" in tags:
                    continue

            year = int(release[:4])
            latest = dt.date.fromisoformat(days[-1]["date"])

            if (TODAY - latest).days > 14:
                continue

            net = re.search(
                r'ds-stat__k">India net</div>\s*'
                r'<div class="ds-stat__v">₹\s*([\d,.]+)\s*Cr',
                html,
            )

            if not net:
                continue

            previous = cache.get(url, {})
            india_net = float(net.group(1).replace(",", ""))
            latest_day = days[-1]["day"]

            worldwide = extract_worldwide(html, latest_day, allow_prose=False)
            worldwide_source = url if worldwide is not None else None

            if worldwide is None and previous.get("worldwideGrossDay") == latest_day:
                worldwide = previous.get("worldwideGross")
                worldwide_source = previous.get("worldwideGrossSource")

            if worldwide is not None and worldwide + 0.01 < india_net:
                print("Worldwide gross below India net:", title, worldwide, india_net)
                worldwide = None
                worldwide_source = None

            budget = extract_reported_amount(html, r"(?:Production\s+)?Budget")
            if budget is None and previous.get("budgetSource") == url:
                budget = previous.get("budget")

            overseas = extract_reported_amount(html, r"Overseas(?:\s+gross)?")
            cache[url] = {
                "title": title,
                "year": year,
                "language": language,
                "url": url,
                "release": release,
                "indiaNet": india_net,
                "worldwideGross": worldwide,
                "worldwideGrossDay": latest_day if worldwide is not None else None,
                "worldwideGrossSource": worldwide_source,
                "budget": budget,
                "budgetSource": url if budget is not None else None,
                "overseasGross": overseas,
                "overseasGrossSource": url if overseas is not None else None,
                "days": days,
                "fetchedAt": dt.datetime.now(
                    dt.timezone.utc
                ).isoformat(),
            }

        except (OSError, ValueError, UnicodeError) as error:
            print("Skipping", url, str(error))

    output = {
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "films": list(cache.values()),
    }

    with tempfile.NamedTemporaryFile(
        "w",
        dir=path.parent,
        encoding="utf-8",
        delete=False,
    ) as file:
        json.dump(output, file, ensure_ascii=False, indent=2)
        file.write("\n")
        temporary_name = file.name

    os.replace(temporary_name, path)
    print("Stored", len(cache), "discovered films")


if __name__ == "__main__":
    main()
