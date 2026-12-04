"""Collect conservatively matched TMDB genres for historical films."""

import datetime as dt
import json
import os
import pathlib
import re
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from backtest_history import find_language

ROOT = pathlib.Path(__file__).resolve().parent
PATH = ROOT / "data" / "film_genres.json"

LANG = {
    "hindi": "hi",
    "tamil": "ta",
    "telugu": "te",
    "malayalam": "ml",
    "kannada": "kn",
}

GENRES = {
    28: "action",
    12: "adventure",
    16: "animation",
    35: "comedy",
    80: "crime",
    99: "documentary",
    18: "drama",
    10751: "family",
    14: "fantasy",
    36: "history",
    27: "horror",
    10402: "music",
    9648: "mystery",
    10749: "romance",
    878: "science fiction",
    10770: "tv movie",
    53: "thriller",
    10752: "war",
    37: "western",
}


def normalized(value):
    text = unicodedata.normalize(
        "NFKD",
        str(value or ""),
    ).lower()

    return "".join(
        character
        for character in text
        if character.isascii() and character.isalnum()
    )


def load(path, default):
    if not path.exists():
        return default

    return json.loads(path.read_text(encoding="utf-8"))


def main():
    html = (ROOT / "index.html").read_text(
        encoding="utf-8"
    )

    # Reuse the TMDB key already used by the website.
    match = re.search(
        r"\b(?:var|let|const)\s+TMDB_KEY\s*=\s*"
        r"(['\"])([0-9a-fA-F]{32})\1",
        html,
    )

    if not match:
        raise ValueError(
            "Could not find the existing site TMDB key"
        )

    api_key = match.group(2)

    history = load(
        ROOT / "data" / "historical.json",
        {},
    )

    reference = load(
        ROOT / "data" / "historical_totals.json",
        {},
    )
        discovered = load(
        ROOT / "data" / "discovered.json",
        {"films": []},
    )


    existing = load(PATH, {"films": []})

    if (
        not isinstance(history.get("films"), list)
        or not isinstance(discovered.get("films"), list)
        or not isinstance(reference.get("films"), list)
        or not isinstance(existing.get("films"), list)
    ):
        raise ValueError(
            "Invalid input; existing genre data retained"
        )

    saved = {}

    for row in existing["films"]:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("url"), str)
            or not isinstance(row.get("year"), int)
        ):
            raise ValueError(
                "Invalid saved genre data; refusing to replace it"
            )

        identity = (row["url"], row["year"])

        if identity in saved:
            raise ValueError("Duplicate saved genre identity")

        saved[identity] = row

    labels = {}

    for row in (
        reference.get("films", [])
        + reference.get("industryFilms", [])
    ):
        if not isinstance(row, dict):
            continue

        industry = str(
            row.get("industry") or ""
        ).lower()

        if industry in LANG:
            identity = (
                row.get("url"),
                row.get("year"),
            )

            labels.setdefault(identity, set()).add(industry)

       # Combine language evidence from both sources.
    # Conflicting identities are skipped.
    for row in discovered["films"] + history["films"]:
        if not isinstance(row, dict):
            continue

        language = str(
            row.get("language") or ""
        ).lower()

        if language in LANG:
            identity = (
                row.get("url"),
                row.get("year"),
            )

            labels.setdefault(identity, set()).add(language)

    now = dt.datetime.now(dt.timezone.utc)
    candidates = []
    seen = set()

    live_keys = {
        (row.get("url"), row.get("year"))
        for row in discovered["films"]
        if isinstance(row, dict)
    }

    for film in discovered["films"] + history["films"]:
        if not isinstance(film, dict):
            continue

        title = film.get("title")
        year = film.get("year")
        url = film.get("url")

        if (
            not isinstance(title, str)
            or not title.strip()
            or not normalized(title)
            or not isinstance(year, int)
            or isinstance(year, bool)
            or not re.fullmatch(
                r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+",
                str(url or ""),
            )
        ):
            continue

        identity = (url, year)

        if identity in seen:
            continue

        known = saved.get(identity)

        # Recheck a successful match after 30 days.
        if known:
            try:
                last = dt.datetime.fromisoformat(
                    str(known.get("fetchedAt", ""))
                    .replace("Z", "+00:00")
                )

                if (
                    last.tzinfo
                    and dt.timedelta(0)
                    <= now - last
                    < dt.timedelta(days=30)
                ):
                    continue
            except (ValueError, TypeError):
                pass

        languages = set(labels.get(identity, set()))

        page_language = find_language(
            title,
            year,
            html,
        )

        if page_language:
            languages.add(page_language)

        reported = str(
            film.get("language") or ""
        ).lower()

        if reported in LANG:
            languages.add(reported)

        # Skip uncertain or conflicting language matches.
        if len(languages) != 1:
            continue

        language = LANG[next(iter(languages))]

        seen.add(identity)

        candidates.append((
            url,
            year,
            title,
            language,
        ))

        def rotated(items):
        items = sorted(items)

        if not items:
            return []

        offset = (
            now.date().toordinal() * 4
        ) % len(items)

        return items[offset:] + items[:offset]

    live = rotated([
        item
        for item in candidates
        if (item[0], item[1]) in live_keys
    ])

    historical = rotated([
        item
        for item in candidates
        if (item[0], item[1]) not in live_keys
    ])

    selected = live[:4] + historical[:4]

    selected += (
        live[4:] + historical[4:]
    )[:8 - len(selected)]

    candidates = selected

    print("Genre candidates queued:", len(candidates))

    changed = 0

    for url, year, title, language in candidates:
        params = urllib.parse.urlencode({
            "api_key": api_key,
            "query": title,
            "year": year,
            "page": 1,
            "include_adult": "false",
        })

        request = urllib.request.Request(
            "https://api.themoviedb.org/3/search/movie?"
            + params,
            headers={"User-Agent": "IndiaBoxOffice/1.0"},
        )

        try:
            with urllib.request.urlopen(
                request,
                timeout=20,
            ) as response:
                body = response.read(1_000_001)

            if len(body) > 1_000_000:
                raise ValueError("Response too large")

            data = json.loads(body.decode("utf-8"))
            target = normalized(title)

            matches = [
                row
                for row in data.get("results", [])
                if (
                    isinstance(row, dict)
                    and row.get("original_language") == language
                    and str(row.get("release_date") or "")[:4]
                    == str(year)
                    and target in (
                        normalized(row.get("title")),
                        normalized(row.get("original_title")),
                    )
                    and isinstance(row.get("id"), int)
                    and isinstance(row.get("genre_ids"), list)
                )
            ]

            if len(matches) != 1:
                print(
                    "Skipped ambiguous or missing match:",
                    title,
                )
                continue

            movie = matches[0]

            genre_names = sorted({
                GENRES[genre_id]
                for genre_id in movie["genre_ids"]
                if (
                    isinstance(genre_id, int)
                    and not isinstance(genre_id, bool)
                    and genre_id in GENRES
                )
            })

            if not genre_names:
                print("No supported genres:", title)
                continue

            saved[(url, year)] = {
                "url": url,
                "year": year,
                "title": title,
                "tmdbId": movie["id"],
                "genres": genre_names,
                "fetchedAt": now.isoformat(),
            }

            changed += 1
            print("Matched genre:", title)

        except urllib.error.HTTPError as error:
            print(
                "TMDB request failed:",
                title,
                "HTTP",
                error.code,
            )

            if error.code == 429:
                break

        except (OSError, ValueError, UnicodeError, TypeError) as error:
            print(
                "TMDB request failed:",
                title,
                type(error).__name__,
            )

        finally:
            time.sleep(0.4)

    if not changed:
        print("No genre updates; existing data retained")
        return

    output = {
        "source": "TMDB",
        "updatedAt": now.isoformat(),
        "films": list(saved.values()),
    }

    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=PATH.parent,
        delete=False,
    ) as file:
        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2,
        )

        file.write("\n")
        temporary = file.name

    os.replace(temporary, PATH)


if __name__ == "__main__":
    main()
