#!/usr/bin/env python3
import datetime as dt
import json
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUTPUT = DATA / "reception.json"
API = "https://api.themoviedb.org/3"


def norm(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def read_json(path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return fallback


def get_json(path, params, key):
    params = dict(params, api_key=key)
    request = Request(
        API + path + "?" + urlencode(params),
        headers={"User-Agent": "IndiaBoxOffice/1.0"},
    )
    for attempt in range(4):
        try:
            with urlopen(request, timeout=25) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            if error.code == 429 and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise


def preserve_saved_credits(record, observation):
    """Retain known credits only when they belong to the same TMDB film."""
    old_id = record.get("tmdbId")
    new_id = observation.get("tmdbId")
    if type(old_id) is not int or old_id <= 0 or (new_id and new_id != old_id):
        return observation
    restored = dict(observation)
    candidates = [record] + list(reversed(record.get("observations", [])))
    for old in candidates:
        if not isinstance(old, dict) or old.get("tmdbId") != old_id:
            continue
        if not restored.get("actors") and isinstance(old.get("actors"), list) and old["actors"]:
            restored["actors"] = old["actors"]
        if not restored.get("director") and old.get("director"):
            restored["director"] = old["director"]
            restored["directorId"] = old.get("directorId")
        if not restored.get("collectionId") and old.get("collectionId"):
            restored["collectionId"] = old["collectionId"]
    return restored


def candidates():
    sources = [
        read_json(DATA / "historical.json", {}),
        read_json(DATA / "tracker.json", {}),
        read_json(DATA / "discovered.json", {}),
    ]
    totals = read_json(DATA / "historical_totals.json", {})
    industry = {
        (row.get("url"), row.get("year")): row.get("industry", "")
        for row in totals.get("industryFilms", [])
        if row.get("url") and row.get("year")
    }

    found = {}
    for source in sources:
        for film in source.get("films", []):
            if not isinstance(film, dict):
                continue
            url, year, title = film.get("url"), film.get("year"), film.get("title")
            if not url or not isinstance(year, int) or not title:
                continue
            release = film.get("release")
            if not release and film.get("days"):
                release = film["days"][0].get("date")
            key = (url, year)
            row = found.setdefault(key, {
                "url": url, "year": year, "title": title,
                "release": release or "",
                "language": film.get("language")
                    or industry.get(key, ""),
            })
            row["title"] = title
            row["release"] = release or row["release"]
            row["language"] = film.get("language") or row["language"]

    return list(found.values())


def choose_match(film, results):
    language_codes = {
        "hindi": "hi", "tamil": "ta", "telugu": "te",
        "malayalam": "ml", "kannada": "kn",
    }
    wanted = norm(film["title"])
    year = str(film["year"])
    language = language_codes.get(str(film.get("language", "")).casefold(), "")

    matches = []
    for result in results:
        names = {norm(result.get("title")), norm(result.get("original_title"))}
        if wanted not in names:
            continue
        if str(result.get("release_date", ""))[:4] != year:
            continue
        if language and result.get("original_language") not in ("", language):
            continue
        matches.append(result)

    return matches[0] if len(matches) == 1 else None


def refresh_due(record, film, today):
    if record.get("tmdbId") and ("runtime" not in record or record.get("castVersion") != 3):
        return True

    checked = str(record.get("checkedAt") or "")[:10]
    try:
        last_checked = dt.date.fromisoformat(checked)
    except ValueError:
        return True

    try:
        release = dt.date.fromisoformat(film.get("release") or "")
    except ValueError:
        release = None

    if release and 0 <= (today - release).days <= 45:
        return last_checked < today
    return (today - last_checked).days >= 30


def save_atomic(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temp = handle.name
    os.replace(temp, path)


def collect_filmographies(films, previous, today, key):
    saved = {
        (row["role"], row["id"]): row
        for row in previous
        if isinstance(row, dict) and row.get("role") and type(row.get("id")) is int
    }

    people = {
        ("director", 1879517): "Sandeep Reddy Vanga",
        ("actor", 35070): "Akshay Kumar",
        ("actor", 42803): "Ajay Devgn",
        ("actor", 77235): "Bobby Deol",
        ("actor", 146935): "Ravi Teja",
        ("actor", 1343007): "Shiva Rajkumar",
        ("actor", 1054336): "Upendra",
        ("actor", 124111): "Mammootty",
        ("actor", 1072750): "Fahadh Faasil",
        ("actor", 82732): "Mohanlal",
        ("actor", 91555): "Rajinikanth",
        ("actor", 1293681): "Yash",
        ("actor", 108215): "Allu Arjun",
        ("actor", 147023): "Ram Charan",
        ("actor", 148037): "N. T. Rama Rao Jr.",
        ("actor", 237045): "Prabhas",
        ("actor", 147079): "Chiranjeevi",
        ("actor", 35793): "Abhishek Bachchan",
        ("actor", 84957): "Riteish Deshmukh",
        ("actor", 85889): "Arshad Warsi",
        ("actor", 87328): "Akshaye Khanna",
        ("actor", 85033): "Paresh Rawal",
        ("actor", 97546): "Govinda",
        ("actor", 35747): "Saif Ali Khan",
    }
    for name, imdb_id in (
        ("Kartik Aaryan", "nm4449711"),
        ("Rajkummar Rao", "nm3822770"),
    ):
        existing = next(
            (row for row in saved.values()
             if row["role"] == "actor" and row.get("name") == name),
            None,
        )
        if existing:
            people[("actor", existing["id"])] = name
            continue

        try:
            matches = get_json(
                f"/find/{imdb_id}", {"external_source": "imdb_id"}, key
            ).get("person_results", [])
            ids = {row["id"] for row in matches if type(row.get("id")) is int}
            if len(ids) == 1:
                people[("actor", next(iter(ids)))] = name
        except (OSError, ValueError) as error:
            print(f"Could not resolve {name}: {error}")

    for name, imdb_id in (
        ("Samantha Ruth Prabhu", "nm3606487"),
        ("Puneeth Rajkumar", "nm2500160"),
        ("Dr. Rajkumar", "nm0004660"),
    ):
        existing = next(
            (row for row in saved.values()
             if row["role"] == "actor" and row.get("name") == name),
            None,
        )
        if existing:
            people[("actor", existing["id"])] = name
            continue

        try:
            found = get_json(f"/find/{imdb_id}", {"external_source": "imdb_id"}, key)
            matches = [
                row for row in found.get("person_results", [])
                if type(row.get("id")) is int
            ]
            if len(matches) == 1:
                people[("actor", matches[0]["id"])] = name
        except (OSError, ValueError) as error:
            print(f"Could not resolve {name}: {error}")
        # Discover actors from the TMDB cast of collected films.
    # Each person is identified by their TMDB person ID.
    for film in films:
        if not isinstance(film, dict):
            continue

        cast = film.get("actors")

        if not isinstance(cast, list):
            continue

        for person in cast:
            if not isinstance(person, dict):
                continue

            person_id = person.get("id")
            name = person.get("name")

            if (
                type(person_id) is int
                and person_id > 0
                and isinstance(name, str)
                and name.strip()
            ):
                people.setdefault(
                    ("actor", person_id),
                    name.strip(),
                )
    for film in films:
        person_id = film.get("directorId")
        if type(person_id) is int and film.get("director"):
            people.setdefault(("director", person_id), film["director"])

    mohanlal = next((row for row in saved.values() if row["role"] == "actor"
                     and row.get("name") == "Mohanlal"), None)
    try:
        if mohanlal:
            people[("actor", mohanlal["id"])] = "Mohanlal"
        else:
            found = get_json("/find/nm0482320", {"external_source": "imdb_id"}, key)
            matches = [row for row in found.get("person_results", [])
                       if norm(row.get("name")) == "mohanlal" and type(row.get("id")) is int]
            if len(matches) == 1:
                people[("actor", matches[0]["id"])] = "Mohanlal"
    except (OSError, ValueError) as error:
        print("Could not resolve Mohanlal:", str(error))

    cutoff = (today - dt.timedelta(days=30)).isoformat()
    due = [item for item in people.items()
           if saved.get(item[0], {}).get("checked", "") <= cutoff
           or (item[0][0] == "actor" and "gender" not in saved.get(item[0], {}))]
        # Refresh the seven requested actors before the general queue.
    # Once refreshed, they follow the normal 30-day schedule.
    requested_actor_ids = {
        91555, 1293681, 108215, 147023, 148037, 237045, 147079,
        35793,  # Abhishek Bachchan
        84957,  # Riteish Deshmukh
        85889,  # Arshad Warsi
        87328,  # Akshaye Khanna
        85033,  # Paresh Rawal
        97546,  # Govinda
        35747,  # Saif Ali Khan
    }

    due.sort(key=lambda item: (
        not (
            item[0][0] == "actor"
            and item[0][1] in requested_actor_ids
        ),
        item[1] not in (
            "Akshay Kumar",
            "Ajay Devgn",
            "Bobby Deol",
            "Mohanlal",
            "Sandeep Reddy Vanga",
            "Kartik Aaryan",
            "Rajkummar Rao",
        ),
        saved.get(item[0], {}).get("checked", ""),
        item[1],
    ))

    for (role, person_id), name in due[:8]:
        try:
            response = get_json(
                f"/person/{person_id}", {"append_to_response": "movie_credits"}, key
            )
            credits = response.get("movie_credits", {}).get(
                "crew" if role == "director" else "cast", []
            )
            movies = {}
            for credit in credits:
                if role == "director" and credit.get("job") != "Director":
                    continue
                title = credit.get("title")
                film_id = credit.get("id")
                if not title or type(film_id) is not int or credit.get("video"):
                    continue
                try:
                    release = dt.date.fromisoformat(credit.get("release_date") or "")
                except ValueError:
                    continue
                movies[film_id] = {
                    "tmdbId": film_id,
                    "genreIds": [
                        value
                        for value in (credit.get("genre_ids") or [])
                        if type(value) is int
                    ],
                    "title": title,
                    "year": release.year,
                    "release": release.isoformat(),
                    "language": credit.get("original_language"),
                    "order": credit.get("order"),
                    "character": credit.get("character") or "",
                }
            if movies:
                saved[(role, person_id)] = {
                    "role": role, "id": person_id, "name": name,
                    "checked": today.isoformat(), "films": list(movies.values()),
                    "gender": response.get("gender"),
                }
        except (OSError, ValueError) as error:
            print(f"Could not refresh filmography for {name}: {error}")

    return list(saved.values())


def main():
    key = os.environ.get("TMDB_API_KEY", "").strip()
    if not key:
        print(
            "::warning title=TMDb reception skipped::"
            "Set the TMDB_API_KEY repository Actions secret."
        )
        return

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    stamp = now.isoformat().replace("+00:00", "Z")
    today = now.date()
    old = read_json(OUTPUT, {"films": []})
    old_by_key = {
        (row.get("url"), row.get("year")): row
        for row in old.get("films", [])
        if isinstance(row, dict)
    }

    output = []
    failures = 0

        # Refresh recent releases normally. Rotate through older films
    # in bounded batches so one run doesn't request every old film.
    def is_recent(film):
        try:
            release = dt.date.fromisoformat(
                film.get("release") or ""
            )

            return 0 <= (today - release).days <= 45

        except (TypeError, ValueError):
            return False

    ordered = sorted(
        candidates(),
        key=lambda row: (row["url"], row["year"]),
    )

    current = [
        row for row in ordered
        if is_recent(row)
    ]

    older = [
        row for row in ordered
        if not is_recent(row)
    ]

    if older:
        offset = (today.toordinal() * 12) % len(older)
        older = older[offset:] + older[:offset]

    film_candidates = current + older
    refresh_budget = 12

    for film in film_candidates:
        film_key = (film["url"], film["year"])
        record = dict(old_by_key.get(film_key, {}))
        record.update({
            "url": film["url"],
            "year": film["year"],
            "title": film["title"],
            "release": film.get("release", ""),
            "source": "TMDB",
        })

        recent = is_recent(film)

        if (
            (recent or refresh_budget > 0)
            and refresh_due(record, film, today)
        ):
            if not recent:
                refresh_budget -= 1

            try:
                search = get_json("/search/movie", {
                    "query": film["title"],
                    "year": film["year"],
                    "region": "IN",
                    "include_adult": "false",
                }, key)
                match = choose_match(film, search.get("results", []))
                details = (
                    get_json(f"/movie/{int(match['id'])}",
                             {"append_to_response": "credits"}, key)
                    if match else {}
                )

                runtime = details.get("runtime")
                if type(runtime) is not int or runtime <= 0:
                    runtime = None

                score = details.get("vote_average")
                votes = details.get("vote_count")
                if not isinstance(score, (int, float)) or not isinstance(votes, int) \
                        or score <= 0 or votes < 1:
                    score, votes = None, None

                credits = details.get("credits") or {}
                director = next(
                    (p for p in credits.get("crew", [])
                     if p.get("job") == "Director"),
                    {},
                )
                collection = details.get("belongs_to_collection") or {}
                observation = {
                    "checkedAt": stamp,
                    "collectedAt": stamp if score is not None else None,
                    "score": round(float(score), 3) if score is not None else None,
                    "voteCount": votes,
                    "tmdbId": details.get("id") or None,
                    "collectionId": collection.get("id"),
                    "director": director.get("name", ""),
                    "directorId": director.get("id"),
                    "actors": [
                                                {
                            "name": p["name"], "id": p.get("id"),
                            "gender": p.get("gender"), "order": p.get("order"),
                            "character": p.get("character", ""),
                        }
                        for p in credits.get("cast", [])[:30]
                        if p.get("name")
                    ],
                }

                observations = record.get("observations", [])
                observations = [
                    item for item in observations
                    if str(item.get("checkedAt", ""))[:10] != stamp[:10]
                ]
                observations.append(observation)
                observations.sort(key=lambda item: item.get("checkedAt", ""))

                saved_credits = preserve_saved_credits(record, observation)
                record.update({
                    "observations": observations,
                    "checkedAt": stamp,
                    "collectedAt": observation["collectedAt"],
                    "score": observation["score"],
                    "voteCount": observation["voteCount"],
                    "tmdbId": observation["tmdbId"] or record.get("tmdbId"),
                    "collectionId": saved_credits["collectionId"],
                    "director": saved_credits["director"],
                    "directorId": saved_credits["directorId"],
                    "actors": saved_credits["actors"],
                    "runtime": runtime if details.get("id") else record.get("runtime"),
                    "castVersion": 3 if details.get("id") else record.get("castVersion"),                })
            except Exception as error:
                failures += 1
                print(f"TMDB lookup failed for {film['title']}: {error}")

        output.append(record)

    payload = {
        "source": "TMDB",
        "scale": "0-10",
        "updatedAt": stamp,
        "films": sorted(output, key=lambda row: (row["year"], row["title"].casefold())),
        "filmographies": collect_filmographies(
            output, old.get("filmographies", []), today, key
        ),
    }
    save_atomic(OUTPUT, payload)
    print(f"Saved {len(output)} reception records; {failures} lookup failures.")


if __name__ == "__main__":
    main()
