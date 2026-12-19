#!/usr/bin/env python3
"""Collect verdicts explicitly displayed on Sacnilk movie pages."""

import datetime as dt
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
import time
import urllib.request


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = DATA / "verdicts.json"

MOVIE_URL = re.compile(
    r"^https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+$"
)

MAX_FETCHES = 45
MAX_BYTES = 3_000_000


class Stats(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)

        self.depth = 0
        self.field = None
        self.key = ""
        self.value = ""
        self.stats = []

    def handle_starttag(self, tag, attrs):
        classes = dict(attrs).get("class", "").split()

        if tag == "div" and self.depth:
            self.depth += 1

        elif tag == "div" and "ds-stat" in classes:
            self.depth = 1
            self.key = ""
            self.value = ""

        if self.depth and "ds-stat__k" in classes:
            self.field = "key"

        if self.depth and "ds-stat__v" in classes:
            self.field = "value"

    def handle_data(self, data):
        if not self.depth or not self.field:
            return

        if self.field == "key":
            self.key += data
        else:
            self.value += data

    def handle_endtag(self, tag):
        if not self.depth or tag != "div":
            return

        if self.depth == 2:
            self.field = None

        self.depth -= 1

        if self.depth == 0:
            self.stats.append((
                " ".join(self.key.split()),
                " ".join(self.value.split()),
            ))

            self.field = None


def read(path, fallback):
    try:
        return json.loads(
            path.read_text(encoding="utf-8")
        )

    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return fallback


def parse_stats(html):
    parser = Stats()
    parser.feed(html)

    # Do not treat an error page or an unexpected page layout
    # as a valid update that erases a previously saved verdict.
    if not any(
        key.casefold() == "india net"
        for key, _ in parser.stats
    ):
        raise ValueError("Movie statistics not found")

    values = {}

    for key, value in parser.stats:
        key = key.casefold()

        if key in ("verdict", "budget"):
            values.setdefault(key, []).append(value)

    verdict = None
    choices = values.get("verdict", [])

    if len(choices) == 1:
        candidate = choices[0].strip()
        compact = candidate.casefold().replace(" ", "")

        unavailable = {
            "pending",
            "notavailable",
            "notannounced",
            "unknown",
            "n/a",
            "na",
            "tba",
        }

        if (
            re.fullmatch(
                r"[A-Za-z][A-Za-z &/\-]{1,35}",
                candidate,
            )
            and compact not in unavailable
        ):
            verdict = candidate

    budget = None
    choices = values.get("budget", [])

    if len(choices) == 1:
        match = re.fullmatch(
            r"₹\s*([\d,]+(?:\.\d+)?)\s*(?:Cr|Crore)",
            choices[0],
            re.I,
        )

        if match:
            amount = float(
                match.group(1).replace(",", "")
            )

            if 0 < amount < 100000:
                budget = amount

    return verdict, budget


def main():
    now = dt.datetime.now(dt.timezone.utc)
    today = now.date()

    old = read(OUT, {"films": []})

    if not isinstance(old, dict):
        old = {"films": []}

    old_rows = old.get("films", [])

    records = {
        row["url"]: row
        for row in old_rows
        if isinstance(row, dict)
        and MOVIE_URL.fullmatch(
            str(row.get("url") or "")
        )
    }

    attempts = old.get("attempts", {})

    if not isinstance(attempts, dict):
        attempts = {}

    sources = {}

    source_lists = (
        ("historical.json", "films"),
        ("historical-seeds.json", "films"),
        ("historical_totals.json", "annualFilms"),
        ("historical_totals.json", "industryFilms"),
        ("sacnilk.json", "films"),
        ("tracker.json", "films"),
        ("discovered.json", "films"),
    )

    for filename, field in source_lists:
        data = read(DATA / filename, {})

        films = (
            data.get(field, [])
            if isinstance(data, dict)
            else []
        )

        for film in films:
            if not isinstance(film, dict):
                continue

            url = film.get("url")
            title = film.get("title")
            year = film.get("year")

            if not MOVIE_URL.fullmatch(str(url or "")):
                continue

            if not isinstance(title, str) or not title.strip():
                continue

            # Start with post-2020 releases and current releases.
            if (
                type(year) is not int
                or year < 2021
                or year > today.year
            ):
                continue

            row = sources.setdefault(
                url,
                {
                    "url": url,
                    "title": title.strip(),
                    "year": year,
                    "live": False,
                },
            )

            if filename in (
                "tracker.json",
                "discovered.json",
            ):
                row["live"] = True

    def rank(item):
        old_row = records.get(item["url"], {})

        last_attempt = attempts.get(
            item["url"],
            old_row.get("checkedAt", ""),
        )

        return (
            not item["live"],
            last_attempt,
            item["url"],
        )

    live = sorted(
        (row for row in sources.values() if row["live"]),
        key=rank,
    )

    older = sorted(
        (row for row in sources.values() if not row["live"]),
        key=rank,
    )

        # Check up to 15 current films and 30 historical films.
    # Films not checked recently are selected first.
    queue = live[:15] + older[:30]

    # If either group has fewer films, use the remaining
    # capacity for films from the other group.
    if len(queue) < MAX_FETCHES:
        used = {row["url"] for row in queue}

        remaining = [
            row
            for row in live[15:] + older[30:]
            if row["url"] not in used
        ]

        queue += remaining[:MAX_FETCHES - len(queue)]

    if not queue:
        print("No eligible films; no verdict file changed.")
        return

    changed = 0

    for item in queue:
        url = item["url"]
        attempts[url] = now.isoformat()

        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "IndiaBoxOffice/1.0",
                },
            )

            with urllib.request.urlopen(
                request,
                timeout=20,
            ) as response:
                body = response.read(MAX_BYTES + 1)

            if not body or len(body) > MAX_BYTES:
                raise ValueError("Unexpected page size")

            html = body.decode(
                "utf-8",
                errors="replace",
            )

            verdict, budget = parse_stats(html)

            record = dict(records.get(url, {}))

            record.update({
                "url": url,
                "title": item["title"],
                "year": item["year"],
                "checkedAt": now.isoformat(),
                "verdict": verdict,
                "budget": budget,
            })

            records[url] = record
            changed += 1

        except Exception as error:
            print(
                "Could not refresh",
                item["title"],
                type(error).__name__,
                str(error)[:100],
            )

        time.sleep(0.3)

    DATA.mkdir(parents=True, exist_ok=True)

    payload = {
        "source": "Sacnilk movie pages",

        # Preserve the last successful-update time if every
        # request in this run failed.
        "updatedAt": (
            now.isoformat()
            if changed
            else old.get("updatedAt")
        ),

        "attempts": attempts,

        "films": sorted(
            records.values(),
            key=lambda row: (
                -row["year"],
                row["title"].casefold(),
            ),
        ),
    }

    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=DATA,
        delete=False,
    ) as handle:
        json.dump(
            payload,
            handle,
            ensure_ascii=False,
            indent=2,
        )

        handle.write("\n")
        temporary_path = handle.name

    os.replace(temporary_path, OUT)

    print(
        "Saved",
        len(records),
        "records;",
        changed,
        "pages checked",
    )


if __name__ == "__main__":
    main()
