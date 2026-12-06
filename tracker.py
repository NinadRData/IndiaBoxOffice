import datetime as dt
import html.parser
import json
import pathlib
import re
import tempfile
import os
import time
import urllib.request
from zoneinfo import ZoneInfo

from sacnilk_amounts import parse_crore_amount

ROOT = pathlib.Path(__file__).resolve().parent
TODAY = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()


class DayParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_panel = False
        self.panel_depth = 0
        self.row = None
        self.cell = None
        self.days = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if (
            not self.in_panel
            and tag == "div"
            and attrs.get("data-ds-dpanel") == "all"
        ):
            self.in_panel = True
            self.panel_depth = 1
            return

        if not self.in_panel:
            return

        if tag == "div":
            self.panel_depth += 1

        if tag == "tr":
            self.row = []

        if tag == "td" and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if not self.in_panel:
            return

        if tag == "td" and self.cell is not None:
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
                 flags=re.IGNORECASE,
             )

                if day and date and amount:
                    month = dt.datetime.strptime(
                        date.group(2), "%b"
                    ).month

                    choices = [
                        dt.date(year, month, int(date.group(1)))
                        for year in (TODAY.year, TODAY.year - 1)
                    ]
                    choices = [date for date in choices if date <= TODAY]

                    if choices:
                        self.days.append({
                            "date": max(choices).isoformat(),
                            "day": int(day.group(1)),
                            "indiaNet": float(
                             amount.group(1).replace(",", "")
                         ) / (100 if amount.group(2).lower() == "l" else 1),
                        })

            self.row = None

        if tag == "div":
            self.panel_depth -= 1
            if self.panel_depth == 0:
                self.in_panel = False


class LanguageDayParser(html.parser.HTMLParser):
    languages = {
        "Hindi", "Telugu", "Tamil", "Malayalam", "Kannada",
        "Marathi", "Punjabi", "Bengali", "Gujarati", "Assamese",
        "Odia", "Bhojpuri", "English", "Urdu",
    }

    def __init__(self):
        super().__init__()
        self.language = None
        self.row = None
        self.cell = None
        self.amounts = {}

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.language = None
        elif tag == "tr":
            self.row = []
        elif tag in ("th", "td") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.read_row(self.row)
            self.row = None
        elif tag == "table":
            self.language = None

    def read_row(self, cells):
        if len(cells) < 2:
            return

        if cells[0].casefold() == "day":
            header = re.fullmatch(r"([a-z]+)\s+net", cells[1], re.I)
            language = header[1].title() if header else None
            self.language = language if language in self.languages else None
            return

        if self.language is None:
            return

        day = re.match(
            r"Day\s+(\d+)\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+"
            r"(\d{1,2})\s+([A-Za-z]{3})\b",
            cells[0],
            re.I,
        )
        amount = re.fullmatch(
            r"₹\s*([\d,]+(?:\.\d+)?)\s*(Cr|L|K)\s*\*?",
            cells[1],
            re.I,
        )

        if not day or not amount:
            return

        raw, unit = amount.groups()
        value = parse_crore_amount(raw, "Cr" if unit.lower() == "k" else unit)
        if value is None:
            return
        if unit.lower() == "k":
            value /= 10_000

        key = int(day[1]), int(day[2]), day[3].title()
        amounts = self.amounts.setdefault(key, {})
        amounts.setdefault(self.language, set()).add(value)


def parse_movie_days(html):
    totals = DayParser()
    totals.feed(html)

    versions = LanguageDayParser()
    versions.feed(html)

    for day in totals.days:
        date = dt.date.fromisoformat(day["date"])
        key = day["day"], date.day, date.strftime("%b")
        split = {
            language: next(iter(values))
            for language, values in versions.amounts.get(key, {}).items()
            if len(values) == 1 and next(iter(values)) <= day["indiaNet"] + 0.005
        }
        if split:
            day["indiaNetByLanguage"] = split

    return totals.days


def main():
    snapshot_path = ROOT / "data" / "sacnilk.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))

    films = []
    failed = []

    for film in snapshot["films"]:
        if (
            film.get("year") != TODAY.year
            or not isinstance(film.get("reportedDay"), int)
            or film["reportedDay"] > 90
        ):
            continue

        url = film.get("url", "")

        if not re.fullmatch(
            r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+",
            url,
        ):
            continue

        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "BoxOfficeIndiaFeed/1.0 (daily snapshot)"
                },
            )

            with urllib.request.urlopen(request, timeout=25) as response:
                if not response.geturl().startswith(
                    "https://www.sacnilk.com/movie/"
                ):
                    raise ValueError("Unexpected redirect")

                page = response.read(10_000_001)

            if len(page) > 10_000_000:
                raise ValueError("Page too large")

            days = sorted(
                parse_movie_days(page.decode("utf-8")),
                key=lambda day: day["date"],
            )

            if not days:
                raise ValueError("No daily rows")

            latest = dt.date.fromisoformat(days[-1]["date"])

            if (TODAY - latest).days <= 14:
                films.append({
                    "title": film["title"],
                    "url": url,
                    "year": film["year"],
                    "indiaNet": film["indiaNet"],
                    "worldwideGross": film.get("worldwideGross"),
                    "days": days,
                })

        except (OSError, ValueError, UnicodeError) as error:
            failed.append(film.get("title", url) + ": " + str(error))

        time.sleep(1)

    if failed:
        raise RuntimeError(
            "Daily data incomplete; prior tracker kept. "
            + "; ".join(failed)
        )

    if not films:
        raise RuntimeError(
            "No current daily rows found; prior tracker kept."
        )

    output = {
        "updatedAt": dt.datetime.now(
            dt.timezone.utc
        ).isoformat(),
        "snapshotUpdatedAt": snapshot["updatedAt"],
        "films": films,
    }

    path = ROOT / "data" / "tracker.json"

    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as file:
        json.dump(output, file, ensure_ascii=False, indent=2)
        file.write("\n")
        temporary_name = file.name

    os.replace(temporary_name, path)
    print("Saved daily data for", len(films), "films")


if __name__ == "__main__":
    main()
