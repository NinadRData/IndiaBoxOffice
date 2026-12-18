import json
import math
import re
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import median
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from historical_daily import parse as parse_daily
from sacnilk_amounts import parse_crore_amount

DATA = Path(__file__).resolve().parent / "data"
INDIA = ZoneInfo("Asia/Kolkata")
HOST = "https://www.sacnilk.com"
ADVANCE_URL = HOST + "/advance-booking-live"
METHOD = "opening-v3"
HORIZONS = {7, 3, 1}
RELEASE_WEEKDAYS = {2: "Wednesday", 3: "Thursday", 4: "Friday"}
MIN_BOOKING_HISTORY = 8
MIN_SCORED = 20
MIN_IMPROVEMENT = 0.10

MOVIE_URL = re.compile(r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+")
TRACKER_PATH = re.compile(r"/livetracker/[A-Za-z0-9_-]+_Advance-Booking-Live")
DAYS_TO_RELEASE = re.compile(r"\b(\d+)\s+days?\s+to\s+release\b", re.I)
RELEASE_LABEL = re.compile(
    r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+(\d{1,2})\s+"
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b",
    re.I,
)
WITHOUT_BLOCKS = re.compile(
    r"\[\s*₹\s*([\d,]+(?:\.\d+)?)\s*(Cr|L|K)?\s*\]\s*without block seats",
    re.I,
)

# Add only checked Sacnilk movie URLs here. The year is the release year,
# which can differ from the year embedded in a Sacnilk URL.
SEEDS = [
    {
        "title": "Dunki", "year": 2023, "language": "Hindi",
        "url": HOST + "/movie/Dunki_2023",
        "cast": ["Shah Rukh Khan", "Taapsee Pannu"],
        "director": "Rajkumar Hirani",
    },
    {
        "title": "Radhe Shyam", "year": 2022, "language": "Telugu",
        "url": HOST + "/movie/Radhe_Shyam_2021",
        "cast": ["Prabhas", "Pooja Hegde"],
        "director": "Radha Krishna Kumar",
    },
    {
        "title": "Tu Jhoothi Main Makkar", "year": 2023, "language": "Hindi",
        "url": HOST + "/movie/Tu_Jhoothi_Main_Makkar_2023",
        "cast": ["Ranbir Kapoor", "Shraddha Kapoor"],
        "director": "Luv Ranjan",
    },
    {
        "title": "Devara - Part 1", "year": 2024, "language": "Telugu",
        "url": HOST + "/movie/NTR_30_2022",
        "cast": ["N. T. Rama Rao Jr.", "Janhvi Kapoor"],
        "director": "Koratala Siva",
    },
]

# Additional post-2020 films from the site's ₹100 Cr worldwide list.
#
# These URLs identify the Sacnilk movie pages. The existing backfill
# checks whether complete Friday–Sunday India-net daily data exists
# before saving a film for the historical predictor.
#
# A year inside a Sacnilk URL can differ from the actual release year.

SEEDS.extend([
    {
        "title": "Kesari Chapter 2",
        "year": 2025,
        "language": "Hindi",
        "url": HOST + "/movie/Kesari_Chapter_2_2025",
        "cast": ["Akshay Kumar", "R. Madhavan"],
        "director": "Karan Singh Tyagi",
    },
    {
        "title": "Sam Bahadur",
        "year": 2023,
        "language": "Hindi",
        "url": HOST + "/movie/Sam_Bahadur_2022",
        "cast": ["Vicky Kaushal", "Sanya Malhotra"],
        "director": "Meghna Gulzar",
    },
    {
        "title": "Fukrey 3",
        "year": 2023,
        "language": "Hindi",
        "url": HOST + "/movie/Fukrey_3_2021",
        "cast": ["Pulkit Samrat", "Varun Sharma"],
        "director": "Mrighdeep Singh Lamba",
    },
    {
        "title": "Bholaa",
        "year": 2023,
        "language": "Hindi",
        "url": HOST + "/movie/Bholaa_2023",
        "cast": ["Ajay Devgn", "Tabu"],
        "director": "Ajay Devgn",
    },
    {
        "title": "HIT: The Third Case",
        "year": 2025,
        "language": "Telugu",
        "url": HOST + "/movie/HIT_The_Third_Case_2025",
        "cast": ["Nani", "Srinidhi Shetty"],
        "director": "Sailesh Kolanu",
    },
    {
        "title": "Dasara",
        "year": 2023,
        "language": "Telugu",
        "url": HOST + "/movie/Dasara_2022",
        "cast": ["Nani", "Keerthy Suresh"],
        "director": "Srikanth Odela",
    },
    {
        "title": "Karthikeya 2",
        "year": 2022,
        "language": "Telugu",
        "url": HOST + "/movie/Karthikeya_2_2021",
        "cast": ["Nikhil Siddhartha", "Anupama Parameswaran"],
        "director": "Chandoo Mondeti",
    },
    {
        "title": "Zara Hatke Zara Bachke",
        "year": 2023,
        "language": "Hindi",
        "url": HOST + "/movie/Zara_Hatke_Zara_Bachke_2023",
        "cast": ["Vicky Kaushal", "Sara Ali Khan"],
        "director": "Laxman Utekar",
    },
    {
        "title": "Bad Newz",
        "year": 2024,
        "language": "Hindi",
        "url": HOST + "/movie/Bad_Newz_2024",
        "cast": ["Vicky Kaushal", "Triptii Dimri"],
        "director": "Anand Tiwari",
    },
    {
        "title": "Lucky Baskhar",
        "year": 2024,
        "language": "Telugu",
        "url": HOST + "/movie/Lucky_Baskhar_2024",
        "cast": ["Dulquer Salmaan", "Meenakshi Chaudhary"],
        "director": "Venky Atluri",
    },
    {
        "title": "De De Pyaar De 2",
        "year": 2025,
        "language": "Hindi",
        "url": HOST + "/movie/De_De_Pyaar_De_2_2025",
        "cast": ["Ajay Devgn", "Rakul Preet Singh"],
        "director": "Anshul Sharma",
    },
    {
        "title": "Ek Deewane Ki Deewaniyat",
        "year": 2025,
        "language": "Hindi",
        "url": HOST + "/movie/Ek_Deewane_Ki_Deewaniyat_2025",
        "cast": ["Harshvardhan Rane", "Sonam Bajwa"],
        "director": "Milap Zaveri",
    },
    {
        "title": "Aayante Randam Moshanam (ARM)",
        "year": 2024,
        "language": "Malayalam",
        "url": HOST + "/movie/ARM_2024",
        "cast": ["Tovino Thomas", "Krithi Shetty"],
        "director": "Jithin Laal",
    },
    {
        "title": "Article 370",
        "year": 2024,
        "language": "Hindi",
        "url": HOST + "/movie/Article_370_2024",
        "cast": ["Yami Gautam", "Priyamani"],
        "director": "Aditya Suhas Jambhale",
    },
    {
        "title": "Mark Antony",
        "year": 2023,
        "language": "Tamil",
        "url": HOST + "/movie/Mark_Antony_2022",
        "cast": ["Vishal Krishna", "S. J. Suryah"],
        "director": "Adhik Ravichandran",
    },
    {
        "title": "Marco",
        "year": 2024,
        "language": "Malayalam",
        "url": HOST + "/movie/Marco_2024",
        "cast": ["Unni Mukundan", "Siddique"],
        "director": "Haneef Adeni",
    },
])

def load(name, default):
    path = DATA / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(name, payload):
    path = DATA / name
    content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    temporary = path.with_suffix(".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def key(value):
    name = re.sub(r"[^a-z0-9]", "", str(value or "").lower().replace("&", "and"))
    if name in {"jrntr", "ntrjr", "ntr", "ntramaraojr", "nandamuritarakarama Raojr".lower().replace(" ", "")}:
        return "jrntr"
    return name


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def fetch(url):
    request = Request(url, headers={"User-Agent": "BoxOfficeIndiaFeed/1.0"})
    with urlopen(request, timeout=12) as response:
        if response.geturl().rstrip("/") != url.rstrip("/"):
            raise ValueError("Unexpected Sacnilk redirect")
        body = response.read(10_000_001)
    if len(body) > 10_000_000:
        raise ValueError("Unexpected Sacnilk response size")
    return body.decode("utf-8")


def film_id(row):
    return row.get("url"), row.get("year")


def first_weekend(row):
    try:
        released = date.fromisoformat(row["release"])
        weekday = released.weekday()
        if released.year != row["year"] or weekday not in (2, 3, 4):
            return None

        friday = released + timedelta(days=4 - weekday)
        sunday = friday + timedelta(days=2)
        first_day = (friday - released).days + 1
        expected_days = list(range(first_day, first_day + 3))
        days = sorted(
            (day for day in row["days"] if day["day"] in expected_days),
            key=lambda day: day["day"],
        )
        if [day["day"] for day in days] != expected_days:
            return None

        amounts = []
        for offset, day in enumerate(days):
            if day["date"] != (friday + timedelta(days=offset)).isoformat():
                return None
            amount = day["indiaNet"]
            if type(amount) not in (int, float) or not math.isfinite(amount) or amount < 0:
                return None
            amounts.append(amount)

        total = sum(amounts)
        return (released, sunday, total) if total > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def build_history(today):
    discovered = load("discovered.json", {}).get("films", [])
    historical = load("historical.json", {}).get("films", [])
    reception = load("reception.json", {}).get("films", [])
    metadata = {
        film_id(row): row
        for row in reception
    }

    seeds = {
        film_id(row): row
        for row in SEEDS
    }

    saved = {
        film_id(row): row
        for row in load(
            "opening_history.json",
            {"films": []}
        )["films"]
    }

    # Combine language labels already stored in the site's data.
    # The Sacnilk URL and release year identify the film.
    language_votes = defaultdict(set)

    language_sources = [
        *discovered,
        *historical,
        *saved.values(),
        *SEEDS,
        *load(
            "historical_totals.json",
            {}
        ).get("industryFilms", []),
    ]

    allowed_languages = {
        "hindi",
        "tamil",
        "telugu",
        "malayalam",
        "kannada",
    }

    for item in language_sources:
        if not isinstance(item, dict):
            continue

        url, year = film_id(item)

        if not url or not year:
            continue

        for field in ("language", "industry"):
            language_key = key(item.get(field))

            if language_key in allowed_languages:
                language_votes[(url, year)].add(language_key)

    known = {
        film_id(row)
        for row in [
            *discovered,
            *historical,
            *saved.values()
        ]
        if first_weekend(row)
    }

    # Also add verified movie URLs for films already identified by the
    # reception collector. Limit requests and rotate through missing films.
    extra = [
        row for row in reception
        if row.get("actors") and row.get("release")
        and row["release"] <= (today - timedelta(days=4)).isoformat()
    ]
    candidates = {
        film_id(row): row for row in [*SEEDS, *extra]
        if film_id(row) not in known
        and MOVIE_URL.fullmatch(row.get("url") or "")
    }
    queue = sorted(candidates.values(), key=lambda row: row["url"])
    if queue:
        offset = today.toordinal() % len(queue)
        queue = queue[offset:] + queue[:offset]

    for row in queue[:6]:
        try:
            parsed = parse_daily(fetch(row["url"]), row)
            opening = first_weekend(parsed)
            if opening and opening[1] + timedelta(days=1) < today:
                parsed["days"] = [
                    day for day in parsed["days"]
                    if day["date"] <= opening[1].isoformat()
                ]
                saved[film_id(row)] = parsed
        except (OSError, ValueError, TypeError, KeyError) as error:
            print(f"Opening backfill pending for {row['title']}: {error}")
        time.sleep(0.5)

    save("opening_history.json", {"films": list(saved.values())})

    history = {}
    conflicts = set()
    for row in [*discovered, *historical, *saved.values()]:
        identity = film_id(row)
        if not MOVIE_URL.fullmatch(row.get("url") or ""):
            continue
        opening = first_weekend(row)
        if not opening:
            continue

        released, sunday, actual = opening
        if identity in history:
            if history[identity]["release"] != released:
                conflicts.add(identity)
            continue

        tmdb = metadata.get(identity, {})
        seed = seeds.get(identity, {})
        cast = seed.get("cast") or [
            person.get("name") for person in tmdb.get("actors", []) if person
        ]
                # Use the language only when the available labels agree.
        labels = language_votes.get(identity, set())

        language = (
            next(iter(labels))
            if len(labels) == 1
            else ""
        )
        history[identity] = {
            "title": row["title"], "url": row["url"], "release": released,
            "weekendEnd": sunday,
            "actual": actual, "cast": [key(name) for name in cast[:2] if name],
            "director": key(seed.get("director") or tmdb.get("director")),
            "language": key(language),
            "collection": tmdb.get("collectionId"),
        }

    return sorted(
        (row for identity, row in history.items() if identity not in conflicts),
        key=lambda row: row["release"], reverse=True,
    )


FUTURE_SHOW_GROSS = re.compile(
    r"\+\s*₹\s*([\d,]+(?:\.\d+)?)\s*(Cr|L|K)?"
    r"(?:\s*\[\s*\+\s*₹\s*([\d,]+(?:\.\d+)?)\s*(Cr|L|K)?\s*\])?"
    r"\s+over the next (\d+) days?\b",
    re.I,
)


def booking_crores(raw, unit):
    unit = (unit or "").lower()
    amount = parse_crore_amount(raw, unit if unit in ("cr", "l") else "Cr")
    return None if amount is None else amount / {
        "k": 10_000, "": 10_000_000
    }.get(unit, 1)


def booking_totals(today, released_bookings=None):
    try:
        soup = BeautifulSoup(fetch(ADVANCE_URL), "html.parser")
    except (OSError, ValueError) as error:
        print(f"Advance bookings unavailable: {error}")
        return None

    heading = soup.find("h1")
    if not heading or heading.get_text(" ", strip=True).casefold() != "advance booking live":
        print("Advance bookings unavailable: unrecognized directory page")
        return None

    results = defaultdict(dict)
    for link in soup.select('a[href*="_Advance-Booking-Live"]'):
        source = urljoin(ADVANCE_URL, link.get("href", ""))
        parsed = urlsplit(source)
        title = link.get_text(" ", strip=True)
        if (parsed.scheme != "https" or parsed.netloc != "www.sacnilk.com"
                or not TRACKER_PATH.fullmatch(parsed.path) or not title):
            continue

        for card in link.parents:
            paths = {
                urlsplit(urljoin(ADVANCE_URL, item.get("href", ""))).path
                for item in card.select('a[href*="_Advance-Booking-Live"]')
            }
            if len(paths) > 1:
                break

            content = card.get_text(" ", strip=True)
            countdown = DAYS_TO_RELEASE.search(content)
            opening_today = (
                released_bookings is not None
                and bool(re.search(r"\bReleases today\b", content, re.I))
            )
            label = RELEASE_LABEL.search(content)
            values = WITHOUT_BLOCKS.findall(content)

            if (
                released_bookings is not None and not countdown and label
                and re.search(r"\b(?:Day \d+ in cinemas|Run ended)\b", content, re.I)
            ):
                future = FUTURE_SHOW_GROSS.search(content)
                if not future:
                    continue

                raw, unit, clean_raw, clean_unit, window_days = future.groups()
                gross = booking_crores(
                    clean_raw or raw,
                    clean_unit if clean_raw else unit,
                )
                if positive(gross) and int(window_days) > 0:
                    released_bookings[parsed.path] = {
                        "title": title,
                        "grossCr": gross,
                        "windowDays": int(window_days),
                        "source": HOST + parsed.path,
                        "withoutBlocks": bool(clean_raw),
                    }
                break

            if not (countdown or opening_today) or not label or len(values) != 1:
                continue

            days_until_release = 0 if opening_today else int(countdown.group(1))
            released = today + timedelta(days=days_until_release)
            if released.strftime("%a %d %b").lower() != (
                f"{label[1]} {int(label[2]):02d} {label[3]}".lower()
            ):
                break

            raw, unit = values[0]
            unit = unit.lower()
            amount = parse_crore_amount(raw, unit if unit in ("cr", "l") else "Cr")
            if amount is None:
                continue
            gross = amount / {"k": 10_000, "": 10_000_000}.get(unit, 1)

            if positive(gross) and (released > today or opening_today):
                results[(key(title), released.isoformat())][parsed.path] = {
                    "title": title,
                    "releaseDate": released.isoformat(),
                    "grossCr": gross,
                    "source": HOST + parsed.path,
                    "metric": "india_total_advance_gross_without_blocks",
                }
            break

    return {
        identity: next(iter(matches.values()))
        for identity, matches in results.items() if len(matches) == 1
    }


def booking_detail(film):
    source = film["source"]
    slug = urlsplit(source).path.rsplit("/", 1)[-1].removesuffix("_Advance-Booking-Live")
    report = f"{HOST}/quicknews/{slug}_Overall_Advance_Booking_Report"
    detail = {"days": []}
    reference = datetime.now(INDIA).date()
    if film.get("releaseDate"):
        reference = date.fromisoformat(film["releaseDate"])

    for url in (source, report):
        try:
            soup = BeautifulSoup(fetch(url), "html.parser")
        except (OSError, ValueError) as error:
            print(f"Booking detail pending for {film['title']}: {error}")
            continue

        heading = soup.find("h1")
        if not heading or not key(heading.get_text(" ", strip=True)).startswith(key(film["title"])):
            continue

        for link in soup.find_all("a", href=True):
            movie = urljoin(HOST, link["href"])
            label = link.get_text(" ", strip=True).casefold()
            if MOVIE_URL.fullmatch(movie) and "box office, cast & reviews" in label:
                detail["movieUrl"] = movie
                break

        for table in soup.find_all("table"):
            headers = [key(th.get_text(" ", strip=True)) for th in table.select("thead th")]
            if not headers:
                first = table.find("tr")
                headers = [key(th.get_text(" ", strip=True)) for th in first.find_all("th")] if first else []
            if headers[:4] != ["day", "gross", "ticketsbooked", "shows"] or "status" not in headers:
                continue

            rows = []
            for tr in table.find_all("tr"):
                cells = [td.get_text(" ", strip=True) for td in tr.find_all("td", recursive=False)]
                if len(cells) != len(headers):
                    continue

                day = re.match(r"^(Premiere|Day \d+)\b", cells[0], re.I)
                label = RELEASE_LABEL.search(cells[0])
                if not day or not label:
                    continue

                dates = []
                for year in (reference.year - 1, reference.year, reference.year + 1):
                    try:
                        show_date = datetime.strptime(
                            f"{label[2]} {label[3]} {year}", "%d %b %Y"
                        ).date()
                    except ValueError:
                        continue
                    if show_date.strftime("%a").casefold() == label[1].casefold():
                        dates.append(show_date)
                if not dates:
                    continue

                show_date = min(dates, key=lambda value: abs(value - reference))
                if abs((show_date - reference).days) > 120:
                    continue

                amounts = [
                    booking_crores(raw, "L" if (unit or "").lower() in {"lac", "lakh"} else unit)
                    for raw, unit in re.findall(
                        r"₹\s*([\d,]+(?:\.\d+)?)\s*(Cr|Lac|Lakh|L|K)?",
                        cells[1], re.I,
                    )
                ]
                if not amounts or amounts[0] is None:
                    continue

                rows.append({
                    "date": show_date.isoformat(),
                    "day": day[1].title(),
                    "grossCr": amounts[0],
                    "withoutBlocksCr": amounts[1] if len(amounts) > 1 else None,
                    "tickets": cells[2],
                    "shows": cells[3],
                    "status": cells[headers.index("status")],
                })

            if rows:
                detail["days"] = detail["days"] or rows
                break

        if detail["days"] and detail.get("movieUrl"):
            break

    return detail


def publish_advance_bookings():
    from concurrent.futures import ThreadPoolExecutor

    now = datetime.now(INDIA)
    released_bookings = {}
    results = booking_totals(now.date(), released_bookings)
    if results is None:
        raise RuntimeError("Sacnilk advance bookings could not be refreshed")

    films = sorted(results.values(), key=lambda row: row["grossCr"], reverse=True)
    in_release = sorted(released_bookings.values(), key=lambda row: row["grossCr"], reverse=True)
    old = load("advance_bookings.json", {})
    archive = dict(old.get("archive", {}))

    def booking_id(film):
        return urlsplit(film["source"]).path.rsplit("/", 1)[-1]

    for film in [*old.get("inRelease", []), *old.get("films", [])]:
        archive.setdefault(booking_id(film), film)

    current = {booking_id(film): film for film in [*films, *in_release]}
    with ThreadPoolExecutor(max_workers=4) as pool:
        details = pool.map(booking_detail, current.values())
        for (identity, film), detail in zip(current.items(), details):
            previous = archive.get(identity, {})
            saved = {**previous, **film}

            if detail.get("movieUrl"):
                saved["movieUrl"] = detail["movieUrl"]

            if detail["days"]:
                if not saved.get("releaseDate"):
                    first = next((row for row in detail["days"] if row["day"] == "Day 1"), None)
                    if first:
                        saved["releaseDate"] = first["date"]

                days = {(row["date"], row["day"]): row for row in previous.get("days", [])}
                for row in detail["days"]:
                    day_key = (row["date"], row["day"])
                    earlier = days.get(day_key, {})
                    if earlier.get("status", "").lower().startswith("final") and not row["status"].lower().startswith("final"):
                        continue
                    days[day_key] = row

                saved["days"] = [days[day_key] for day_key in sorted(days)]
                saved["splitUpdatedAt"] = now.isoformat(timespec="seconds")

            archive[identity] = saved

    save("advance_bookings.json", {
        "updatedAt": now.isoformat(timespec="seconds"),
        "films": films,
        "inRelease": in_release,
        "archive": archive,
    })
    print(f"Published {len(current)} active booking pages and {len(archive)} saved pages.")


def mix(values):
    return math.exp(
        sum(weight * math.log(value) for value, weight in values)
        / sum(weight for _, weight in values)
    )


def metadata_estimate(baseline, director, language, collection, history, as_of):
    prior = [
        film for film in history
        if film["release"].year >= 2021
        and film["weekendEnd"] + timedelta(days=1) < as_of
    ]
    director_peers = [
        film for film in prior
        if director and language and film["director"] == director
        and film["language"] == language
    ][:4]
    predecessor = next(
        (film for film in prior if collection and film["collection"] == collection),
        None,
    )

    values = [(baseline, 0.65)]
    evidence = []
    if len(director_peers) >= 2:
        values.append((median(film["actual"] for film in director_peers), 0.20))
        evidence.append("director: " + ", ".join(film["title"] for film in director_peers))
    if predecessor:
        values.append((predecessor["actual"], 0.15))
        evidence.append("franchise: " + predecessor["title"])

    return (mix(values), evidence) if evidence else (None, [])


def retrospective(history, release_weekday=4):
    """
    Compare opening estimates using films released since 2021.

    Wednesday, Thursday and Friday targets are reported separately.
    Comparisons can come from films released on any weekday.
    """

    target_films = [
        film
        for film in history
        if film["release"].year >= 2021
        and film["release"].weekday() == release_weekday
    ]

        # Test films in release order, so each blend can learn
    # only from earlier completed openings.
    target_films.sort(
        key=lambda film: film["release"]
    )

    genre_training = []
    genre_blend_pairs = []

    rows = []
    actor_baselines = 0
    language_baselines = 0

    # Results for films where both the existing baseline and
    # the experimental genre estimate can be calculated.
    genre_pairs = []

    # Match genres using the film's Sacnilk URL and release year.
    genre_index = {}

    for item in load("film_genres.json", {}).get("films", []):
        if not isinstance(item, dict):
            continue

        if not isinstance(item.get("genres"), list):
            continue

        identity = (
            item.get("url"),
            item.get("year")
        )

        tags = {
            tag.strip().lower()
            for tag in item["genres"]
            if isinstance(tag, str) and tag.strip()
        }

        if identity[0] and identity[1] and tags:
            genre_index[identity] = tags

    def genres_for(film):
        identity = (
            film.get("url"),
            film["release"].year
        )

        return genre_index.get(identity, set())

    holiday_pairs = []

    holiday_data = load("forecast_holidays.json", {})

    holiday_languages = holiday_data.get(
        "languages",
        {}
    )

    holiday_years = set(
        holiday_data.get("years", [])
    )

    def weekend_holidays(film):
        language = film.get("language")

        if language not in holiday_languages:
            return set()

        release = film["release"]

        # The experiment measures the first Friday–Sunday weekend.
        friday = release + timedelta(
            days=4 - release.weekday()
        )

        days = [
            friday + timedelta(days=i)
            for i in range(3)
        ]

        # Do not assume a holiday is absent if the calendar
        # doesn't cover one of the weekend's years.
        if any(day.year not in holiday_years for day in days):
            return set()

        events = holiday_languages[language]

        return {
            name
            for day in days
            for name in events.get(day.isoformat(), [])
            if isinstance(name, str) and name
        }

    for film in target_films:
        cutoff = film["release"] - timedelta(days=7)

        prior = sorted(
            [
                peer
                for peer in history
                if peer["release"].year >= 2021
                and peer["weekendEnd"] + timedelta(days=1) < cutoff
            ],
            key=lambda peer: peer["release"],
            reverse=True,
        )

        lead = film["cast"][0] if film["cast"] else None

        peers = [
            peer
            for peer in prior
            if lead
            and peer["cast"]
            and peer["cast"][0] == lead
        ][:4]

        if len(peers) >= 3:
            actor_baselines += 1

        else:
            peers = [
                peer
                for peer in prior
                if film["language"]
                and peer["language"] == film["language"]
            ][:8]

            if len(peers) < 3:
                continue

            language_baselines += 1

        baseline = median(
            peer["actual"]
            for peer in peers
        )

        # Experimental comparison: use earlier films in the same
        # language that share at least one genre with the target.
        tags = genres_for(film)

        if tags and film["language"]:
            genre_peers = [
                peer
                for peer in prior
                if peer["language"] == film["language"]
                and tags.intersection(genres_for(peer))
            ][:8]

            if len(genre_peers) >= 3:
                genre_estimate = median(
                    peer["actual"]
                    for peer in genre_peers
                )

                                # Use only training openings that had completed
                # before this film's forecast cutoff.
                known = [
                    item
                    for item in genre_training
                    if item[0] + timedelta(days=1) < cutoff
                ]

                if len(known) >= 10:
                    weights = (
                        0.0,
                        0.25,
                        0.5,
                        0.75,
                        1.0
                    )

                    def training_error(weight):
                        errors = []

                        for _, actual, base, genre in known:
                            prediction = (
                                base * (1 - weight)
                                + genre * weight
                            )

                            errors.append(
                                abs(actual - prediction)
                            )

                        return sum(errors) / len(errors)

                    # Pick the weight that performed best on
                    # earlier films, then test it on this film.
                    weight = min(
                        weights,
                        key=training_error
                    )

                    blend = (
                        baseline * (1 - weight)
                        + genre_estimate * weight
                    )

                    genre_blend_pairs.append(
                        (
                            film["actual"],
                            baseline,
                            blend
                        )
                    )

                # Save this film for later historical tests.
                genre_training.append(
                    (
                        film["weekendEnd"],
                        film["actual"],
                        baseline,
                        genre_estimate
                    )
                )

                genre_pairs.append(
                    (
                        film["actual"],
                        baseline,
                        genre_estimate
                    )
                )
                # Compare with earlier films in the same language whose
        # opening weekend included at least one of the same holidays.
        holidays = weekend_holidays(film)

        if holidays and film["language"]:
            holiday_peers = [
                peer
                for peer in prior
                if peer["language"] == film["language"]
                and holidays.intersection(
                    weekend_holidays(peer)
                )
            ][:8]

            if len(holiday_peers) >= 3:
                holiday_estimate = median(
                    peer["actual"]
                    for peer in holiday_peers
                )

                holiday_pairs.append(
                    (
                        film["actual"],
                        baseline,
                        holiday_estimate
                    )
                )

        estimate, _ = metadata_estimate(
            baseline,
            film["director"],
            film["language"],
            film["collection"],
            history,
            cutoff,
        )

        rows.append(
            (film["actual"], baseline, estimate)
        )

    matched = [
        row
        for row in rows
        if row[2] is not None
    ]

    def mae(pairs, position):
        if not pairs:
            return None

        return round(
            sum(
                abs(row[0] - row[position])
                for row in pairs
            ) / len(pairs),
            2,
        )

    return {
        "targetFilms": len(target_films),
        "actorBaselineFilms": actor_baselines,
        "languageBaselineFilms": language_baselines,
        "allBaselineMae": mae(rows, 1),
        "matchedFilms": len(matched),
        "baselineMae": mae(matched, 1),
        "candidateMae": mae(matched, 2),
        "historyStartYear": 2021,
        "actorMatching": "first billed only",
        "genreBlendExperiment": {
            "matchedFilms": len(genre_blend_pairs),
            "baselineMae": mae(genre_blend_pairs, 1),
            "blendMae": mae(genre_blend_pairs, 2),
            "note": (
                "Retrospective test; metadata may postdate release. "
                "This is not a live forecast."
                        ),
        },
        "holidayExperiment": {
            "matchedFilms": len(holiday_pairs),
            "baselineMae": mae(holiday_pairs, 1),
            "holidayMae": mae(holiday_pairs, 2),
        },
               "genreExperiment": {
            "matchedFilms": len(genre_pairs),
            "baselineMae": mae(genre_pairs, 1),
            "genreMae": mae(genre_pairs, 2),
            "note": (
                "Retrospective only; genre metadata may have "
                "been collected after release."
            ),
        },
    }


def scored(rows, actuals, horizon, before, weekday):
    for row in rows:
        if row["method"] != METHOD or row["daysToRelease"] != horizon:
            continue
        if date.fromisoformat(row["releaseDate"]).weekday() != weekday:
            continue
        actual = actuals.get("upcoming|" + row["filmKey"], {})
        value = actual.get("indiaNet")
        known = actual.get("verifiedOn")
        if not positive(value) or not known:
            continue
        # The outcome must have existed before a forecast can train on it.
        if row["releaseDate"] < known < before.isoformat():
            yield row, value


def grade(pairs, model):
    matched = [(row, actual) for row, actual in pairs if positive(row.get(model))]
    if not matched:
        return {"n": 0, "approved": False}, []
    # The booking model must beat the metadata estimate and the baseline
    # on the same films wherever both estimates exist.
    baseline_mae = sum(abs(row["baseline"] - actual)
                       for row, actual in matched) / len(matched)
    model_mae = sum(abs(row[model] - actual)
                    for row, actual in matched) / len(matched)
    reference_mae = baseline_mae
    if model == "bookings":
        metadata_mae = sum(
            abs((row.get("metadata") or row["baseline"]) - actual)
            for row, actual in matched
        ) / len(matched)
        reference_mae = min(baseline_mae, metadata_mae)
    approved = (
        len(matched) >= MIN_SCORED and reference_mae > 0
        and model_mae <= reference_mae * (1 - MIN_IMPROVEMENT)
    )
    return {
        "n": len(matched), "baselineMae": round(baseline_mae, 2),
        "referenceMae": round(reference_mae, 2),
        "modelMae": round(model_mae, 2), "approved": approved,
    }, [actual / row[model] for row, actual in matched]


def percentile(values, fraction):
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    lower = math.floor(index)
    upper = math.ceil(index)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def run(records, actuals, commit):
    now = datetime.now(INDIA)
    today = now.date()
    history = build_history(today)
    snapshots = load("opening_snapshots.json", [])
    current = [row for row in records if row.get("kind") == "upcoming"]
    due = []
    for row in current:
        release = date.fromisoformat(row["releaseDate"])
        horizon = (release - today).days
        weekday = release.weekday()
        if weekday in RELEASE_WEEKDAYS and horizon in HORIZONS and positive(row["mid"]):
            due.append((row, horizon, weekday))

    # Keep comparisons close to the daily workflow's 12:45 p.m. IST slot.
    minute = now.hour * 60 + now.minute
    scheduled_window = 12 * 60 + 30 <= minute < 14 * 60 + 30
    seen = {(row["method"], row["filmKey"], row["daysToRelease"]) for row in snapshots}
    pending = [
        (row, horizon, weekday) for row, horizon, weekday in due
        if (METHOD, row["filmKey"], horizon) not in seen
    ]
    booking_feed = (booking_totals(today) or {}) if pending and scheduled_window else {}
    added = 0

    if pending:
        for row, horizon, weekday in pending:
            booking = booking_feed.get((key(row["title"]), row["releaseDate"]))
            metadata, evidence = metadata_estimate(
                row["mid"], key(row.get("director")), key(row["language"]),
                row.get("collectionId"), history, today,
            )

            prior_bookings = [
                actual / old["booking"]["grossCr"]
                for old, actual in scored(snapshots, actuals, horizon, today, weekday)
                if old.get("booking") and positive(old["booking"].get("grossCr"))
            ]
            booking_estimate = None
            if booking and len(prior_bookings) >= MIN_BOOKING_HISTORY:
                implied = booking["grossCr"] * median(prior_bookings)
                booking_estimate = mix([
                    (metadata or row["mid"], 0.40), (implied, 0.60),
                ])

            clashes = [
                other["title"] for other in current
                if other["filmKey"] != row["filmKey"]
                and other["releaseDate"] == row["releaseDate"]
                and key(other["language"]) == key(row["language"])
            ]
            snapshots.append({
                "method": METHOD, "commit": commit,
                "filmKey": row["filmKey"], "title": row["title"],
                "releaseDate": row["releaseDate"], "daysToRelease": horizon,
                "recordedAt": now.isoformat(timespec="seconds"),
                "baseline": row["mid"], "metadata": metadata,
                "bookings": booking_estimate, "booking": booking,
                "evidence": evidence, "sameLanguageClashes": clashes,
            })
            added += 1

    save("opening_snapshots.json", snapshots)

    metrics_by_day = {}
    calibrations = {}
    for weekday, label in RELEASE_WEEKDAYS.items():
        daily_metrics = {}
        for horizon in sorted(HORIZONS, reverse=True):
            pairs = list(scored(snapshots, actuals, horizon, today, weekday))
            daily_metrics[str(horizon)] = {}
            for model in ("metadata", "bookings"):
                metric, errors = grade(pairs, model)
                daily_metrics[str(horizon)][model] = metric
                if metric["approved"]:
                    calibrations[(weekday, horizon, model)] = errors
        metrics_by_day[label] = daily_metrics
    metrics = metrics_by_day["Friday"]

    active = {row["filmKey"] for row in current}
    public = {}
    for row in reversed(snapshots):
        identity = row["filmKey"]
        if row["method"] != METHOD or identity not in active or identity in public:
            continue
        horizon = row["daysToRelease"]
        weekday = date.fromisoformat(row["releaseDate"]).weekday()
        for model in ("bookings", "metadata"):
            errors = calibrations.get((weekday, horizon, model))
            estimate = row.get(model)
            if not errors or not positive(estimate):
                continue

            evidence = list(row["evidence"])
            if model == "bookings":
                evidence.append(
                    f"Sacnilk advance sales: ₹{row['booking']['grossCr']:.2f} Cr "
                    "gross excluding blocked seats"
                )
            public[identity] = {
                "model": model, "mid": round(estimate, 1),
                "low": round(estimate * min(1, percentile(errors, 0.10)), 1),
                "high": round(estimate * max(1, percentile(errors, 0.90)), 1),
                "daysToRelease": horizon,
                "recordedAt": row["recordedAt"],
                "evidence": evidence,
            }
            break

    by_release_day = {
        "Wednesday": retrospective(history, 2),
        "Thursday": retrospective(history, 3),
        "Friday": retrospective(history, 4),
    }
    friday_baseline = by_release_day["Friday"]

    result = {
        "method": METHOD,
        "metric": "Friday–Sunday India net, crore",
        "historicalFilms": len(history),
        "retrospective": {
            "fridayFilms": friday_baseline["targetFilms"],
            **friday_baseline,
        },
        "retrospectiveByReleaseDay": by_release_day,
        "prospective": metrics,
        "prospectiveByReleaseDay": metrics_by_day,
        "forecasts": public,
    }
    save("opening_forecasts.json", result)
    print(
        f"Opening model: {len(history)} historical films, "
        f"{added} new snapshots, {len(public)} approved forecasts."
    )
    print("Historical comparison:", result["retrospective"])
    print("Prospective results by days to release:", metrics)
