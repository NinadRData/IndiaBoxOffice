import datetime as dt
import functools
import html
import json
import math
import re
import subprocess
import time
import urllib.request
import threading
from collections import defaultdict
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

from historical_daily import parse as parse_sacnilk_days

import opening_lab


ROOT = Path(__file__).resolve().parent
LEDGER = ROOT / "data" / "forecast_log.json"
ACTUALS = ROOT / "data" / "forecast_actuals.json"
REPORT = ROOT / "forecast-record.html"
OUTCOME_SOURCES = ROOT / "data" / "opening-outcome-sources.json"

CAPTURE = r"""
async () => {
  await Promise.all([
    window.autoFilmPagesReady,
    window.filmCatalogReady,
    window.liveForecastReady,
    window.upcomingReceptionReady,
    window.upcomingDiscoveryReady
  ]);

  if (
    !window.FilmCatalog?.current ||
    typeof window.getLiveForecastRecords !== 'function' ||
    typeof window.getUpcomingAutoPrediction !== 'function' ||
    !Array.isArray(window.UPCOMING)
  ) {
    throw new Error('Forecast scripts did not initialize');
  }

  const today = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  }).format(new Date());

  const oneDay = 86400000;

  function validDate(value) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value || '')) {
      return null;
    }

    const date = new Date(
      value + 'T00:00:00Z'
    );

    if (
      isNaN(date.getTime()) ||
      date.toISOString().slice(0, 10) !== value
    ) {
      return null;
    }

    return date;
  }

  function stringList(value) {
    if (!Array.isArray(value)) {
      return null;
    }

    const list = value
      .filter(function (item) {
        return (
          typeof item === 'string' &&
          item.trim()
        );
      })
      .map(function (item) {
        return item.trim();
      });

    return list.length ? list : null;
  }

  // A missing holiday calendar should not stop forecast capture.
  let calendar = null;

  try {
    const response = await fetch(
      'data/forecast_holidays.json',
      {cache: 'no-cache'}
    );

    if (response.ok) {
      calendar = await response.json();
    }
  } catch (error) {
    console.warn(
      'Forecast holiday metadata unavailable:',
      error
    );
  }

  function releaseInfo(film, details, release) {
    const day = release.getUTCDay();

    // Monday–Thursday releases group with the coming Friday.
    // Saturday and Sunday releases group with the prior Friday.
    const offset = day === 0
      ? -2
      : day === 6
        ? -1
        : 5 - day;

    const friday = new Date(
      release.getTime() + offset * oneDay
    );

    const monday = new Date(
      friday.getTime() - 4 * oneDay
    );

    const sunday = new Date(
      friday.getTime() + 2 * oneDay
    );

    const seen = new Set();
    const otherReleases = [];

    window.UPCOMING.forEach(function (other) {
      if (
        !other ||
        other === film ||
        !other.n ||
        !other.l
      ) {
        return;
      }

      const otherDate = validDate(
        String(other.date || '')
      );

      if (
        !otherDate ||
        otherDate < monday ||
        otherDate > sunday
      ) {
        return;
      }

      const otherTitle = schedulePredictionKey(
        other.n
      );

      const key = [
        otherTitle,
        String(other.l).toLowerCase(),
        other.date
      ].join('|');

      if (
        otherTitle === schedulePredictionKey(film.n) ||
        seen.has(key)
      ) {
        return;
      }

      seen.add(key);

      otherReleases.push({
        title: other.n,
        language: other.l,
        date: other.date
      });
    });

    const language = String(film.l || '')
      .trim()
      .toLowerCase();

    const events =
      calendar &&
      calendar.languages &&
      calendar.languages[language];

    const years = calendar && calendar.years;

    let holidays = null;

    const first = release < friday
      ? release
      : friday;

    const period = [];

    for (
      let ms = first.getTime();
      ms <= sunday.getTime();
      ms += oneDay
    ) {
      period.push(new Date(ms));
    }

    if (
      events &&
      Array.isArray(years) &&
      period.every(function (date) {
        return years.includes(date.getUTCFullYear());
      })
    ) {
      const names = new Set();

      period.forEach(function (date) {
        const dateKey = date
          .toISOString()
          .slice(0, 10);

        const found = events[dateKey];

        if (!Array.isArray(found)) return;

        found.forEach(function (name) {
          if (
            typeof name === 'string' &&
            name.trim()
          ) {
            names.add(name.trim());
          }
        });
      });

      holidays = [...names];
    }

    const weekdayNames = [
      'Sunday',
      'Monday',
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday'
    ];

    return {
      releaseWeekday: weekdayNames[day],

      actorField:
        film.leadActor ||
        details.leadActor ||
        film.actor ||
        details.actor ||
        null,

      explicitLeads:
        stringList(film.leadActors) ||
        stringList(details.leadActors),

      castListed: stringList(film.actors),

      director:
        film.director ||
        details.director ||
        null,

      sequelOf:
        film.sequelOf ||
        details.sequelOf ||
        null,

      sequelFlag:
        typeof film.sequel === 'boolean'
          ? film.sequel
          : null,

      collectionId: film.collectionId || null,

      genreNames: stringList(film.genres),

      otherReleasesSameWeek: otherReleases,

      otherReleasesNote:
        'Only releases present in the schedule at capture; ' +
        'not a complete clash list.',

      holidayNames: holidays,

      holidayNote:
        'Null means the language/year calendar was unavailable; ' +
        'an empty array means none were listed for the ' +
        'release-to-Sunday period.'
    };
  }

  const upcoming = window.UPCOMING.flatMap(function (film) {
    if (
      !film ||
      typeof film.n !== 'string' ||
      typeof film.l !== 'string'
    ) {
      return [];
    }

    const date = String(film.date || '');
    const release = validDate(date);

    if (
      !release ||
      date <= today ||
      !film.n ||
      !film.l
    ) {
      return [];
    }

    const titleKey = schedulePredictionKey(
      film.n
    );

    const duplicate = window.UPCOMING.filter(
      function (other) {
        return (
          other &&
          schedulePredictionKey(other.n) === titleKey &&
          other.l === film.l &&
          other.date === date
        );
      }
    ).length !== 1;

    if (duplicate) return [];

    const prediction =
      window.getUpcomingAutoPrediction(film);

    if (!prediction?.ow) return [];

    const matchingMetadata = (
      typeof PREDS !== 'undefined' &&
      Array.isArray(PREDS)
        ? PREDS
        : []
    ).filter(function (entry) {
      return (
        entry &&
        schedulePredictionKey(entry.title) === titleKey &&
        (
          !entry.lang ||
          entry.lang.toLowerCase() === film.l.toLowerCase()
        )
      );
    });

    const details = matchingMetadata.length === 1
      ? matchingMetadata[0]
      : {};

    return [{
      kind: 'upcoming',

      director:
        film.director ||
        details.director ||
        '',

      collectionId: film.collectionId || null,

      filmKey: [
        titleKey,
        film.l.toLowerCase(),
        date
      ].join('|'),

      title: film.n,
      language: film.l,
      stage: 'Pre-release',
      releaseDate: date,

      low: prediction.ow.low,
      mid: prediction.ow.mid,
      high: prediction.ow.high,

      comparisons:
        prediction.autoComparableFilms || [],

      inputMetadata:
        releaseInfo(film, details, release)
    }];
  });

  return upcoming.concat(
    window.getLiveForecastRecords()
  );
}
"""
async () => {
  await Promise.all([
    window.autoFilmPagesReady,
    window.filmCatalogReady,
    window.liveForecastReady,
    window.upcomingReceptionReady,
    window.upcomingDiscoveryReady
  ]);

  if (!window.FilmCatalog?.current ||
      typeof window.getLiveForecastRecords !== 'function' ||
      typeof window.getUpcomingAutoPrediction !== 'function' ||
      !Array.isArray(window.UPCOMING)) {
    throw new Error('Forecast scripts did not initialize');
  }


  const today = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  }).format(new Date());

  const upcoming = window.UPCOMING.flatMap(film => {
    const date = String(film.date || '');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date <= today ||
        !film.n || !film.l) return [];

    const titleKey = schedulePredictionKey(film.n);
    const duplicate = window.UPCOMING.filter(other =>
      schedulePredictionKey(other.n) === titleKey &&
      other.l === film.l && other.date === date
    ).length !== 1;
    if (duplicate) return [];

    const prediction = window.getUpcomingAutoPrediction(film);
    if (!prediction?.ow) return [];

    const matchingMetadata = (typeof PREDS !== 'undefined' ? PREDS : [])
      .filter(entry =>
        schedulePredictionKey(entry.title) === titleKey &&
        (!entry.lang || entry.lang.toLowerCase() === film.l.toLowerCase())
      );
    const details = matchingMetadata.length === 1 ? matchingMetadata[0] : {};

    return [{
      kind: 'upcoming',
      director: film.director || details.director || '',
      collectionId: film.collectionId || null,
      filmKey: [titleKey, film.l.toLowerCase(), date].join('|'),
      title: film.n,
      language: film.l,
      stage: 'Pre-release',
      releaseDate: date,
      low: prediction.ow.low,
      mid: prediction.ow.mid,
      high: prediction.ow.high,
      comparisons: prediction.autoComparableFilms || []
    }];
  });

  return upcoming.concat(window.getLiveForecastRecords());
}
"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def capture():
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page()
                try:
                    page.goto(
                        f"http://127.0.0.1:{server.server_port}/index.html",
                        wait_until="domcontentloaded",
                        timeout=60_000,
                    )
                    return page.evaluate(CAPTURE)
                finally:
                    browser.close()
        finally:
            server.shutdown()
            thread.join()


def load(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, content):
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def valid_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def add_forecasts(ledger, records, version):
    now = dt.datetime.now(dt.timezone.utc)
    stamp = now.isoformat(timespec="seconds")

    today_india = now.astimezone(
        ZoneInfo("Asia/Kolkata")
    ).date().isoformat()

    known = {
        entry["id"]
        for entry in ledger
    }

    recorded_live_days = {
        (
            row["actualKey"],
            row.get("lastReportedDay")
        )
        for row in ledger
        if row.get("kind") == "live"
    }

    # Include both old and new ledger entries when checking
    # whether today's upcoming snapshot already exists.
    recorded_upcoming_days = set()

    for entry in ledger:
        if entry.get("kind") != "upcoming":
            continue

        try:
            saved_at = dt.datetime.fromisoformat(
                entry["recordedAt"]
            )

            if saved_at.tzinfo is None:
                continue

            saved_day = saved_at.astimezone(
                ZoneInfo("Asia/Kolkata")
            ).date().isoformat()

        except (KeyError, ValueError, TypeError):
            continue

        recorded_upcoming_days.add(
            (
                entry.get("actualKey"),
                entry.get("stage"),
                saved_day
            )
        )

    added = 0

    for row in records:
        if not all(
            valid_number(row.get(key))
            for key in ("low", "mid", "high")
        ):
            continue

        if not 0 < row["low"] <= row["mid"] <= row["high"]:
            continue

        if not row.get("comparisons"):
            continue

        if (
            row["kind"] == "upcoming"
            and row["releaseDate"] <= today_india
        ):
            continue

        actual_key = (
            row["kind"] + "|" + row["filmKey"]
        )

        forecast_id = (
            actual_key + "|" + row["stage"]
        )

        if row["kind"] == "upcoming":
            day_key = (
                actual_key,
                row["stage"],
                today_india
            )

            if day_key in recorded_upcoming_days:
                continue

            forecast_id += (
                "|snapshot:" + today_india
            )

            recorded_upcoming_days.add(day_key)

        if row["kind"] == "live":
            day = row.get("lastReportedDay")

            if (
                type(day) is not int
                or day < 1
                or (actual_key, day) in recorded_live_days
            ):
                continue

            forecast_id = (
                actual_key + "|day " + str(day)
            )

            recorded_live_days.add(
                (actual_key, day)
            )

        if forecast_id in known:
            continue

        ledger.append({
            **row,
            "id": forecast_id,
            "actualKey": actual_key,
            "recordedAt": stamp,
            "modelCommit": version,
        })

        known.add(forecast_id)
        added += 1

    return added

def verified_actual(row, actuals):
    result = actuals.get(row["actualKey"])
    if result is None:
        return None

    value = result.get("indiaNet")
    source = result.get("source")
    verified_on = result.get("verifiedOn")

    if not valid_number(value) or value < 0:
        raise ValueError(f"Invalid India net for {row['actualKey']}")
    if not isinstance(source, str) or not source.startswith("https://www.sacnilk.com/"):
        raise ValueError(f"Sacnilk source required for {row['actualKey']}")

    try:
        verification_date = dt.date.fromisoformat(verified_on)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid verification date for {row['actualKey']}")

    recorded_date = dt.datetime.fromisoformat(row["recordedAt"]).astimezone(
        ZoneInfo("Asia/Kolkata")
    ).date()
    if verification_date <= recorded_date:
        raise ValueError(f"Verify actual after the forecast date for {row['actualKey']}")

    return value



def render_report(ledger, actuals):
    escape = lambda value: html.escape(str(value), quote=True)
    groups = defaultdict(list)
    rows = []
    pending = defaultdict(int)

    # Keep all snapshot detail rows, but use only the latest
    # upcoming snapshot per film and stage in the summary.
    latest_upcoming = {}

    for row in ledger:
        if row.get("kind") != "upcoming":
            continue

        group_key = (
            row["actualKey"],
            row["stage"]
        )

        saved_at = dt.datetime.fromisoformat(
            row["recordedAt"]
        )

        current = latest_upcoming.get(group_key)

        if current is None or saved_at > current[0]:
            latest_upcoming[group_key] = (
                saved_at,
                row["id"]
            )

    for row in reversed(ledger):
        actual = verified_actual(row, actuals)

        error = (
            None
            if actual is None
            else row["mid"] - actual
        )

        group = (
            row["kind"],
            row["stage"]
        )

        include_in_summary = (
            row["kind"] != "upcoming"
            or latest_upcoming[
                (row["actualKey"], row["stage"])
            ][1] == row["id"]
        )

        if include_in_summary:
            groups[group]

        if actual is not None:
            if include_in_summary:
                groups[group].append(
                    (
                        error,
                        row["low"] <= actual <= row["high"]
                    )
                )

            source = actuals[row["actualKey"]]["source"]

            actual_cell = (
                f'<a href="{escape(source)}">'
                f'{actual:,.2f}</a>'
            )

        else:
            if include_in_summary:
                pending[group] += 1

            actual_cell = "Pending"

        error_cell = "—" if error is None else f"{error:+,.2f}"
        range_cell = f'{row["low"]:,.2f}–{row["high"]:,.2f}'
        comparisons = escape(", ".join(row["comparisons"]))
        stage_detail = row.get("releaseDate") or row.get("lastReportedDate") or ""
        rows.append(
            "<tr>"
            f'<td>{escape(row["title"])}<details><summary>Record details</summary>'
            f'<p>Actual key: <code>{escape(row["actualKey"])}</code></p>'
            f'<p>Model commit: <code>{escape(row["modelCommit"])}</code></p>'
            f"<p>Comparisons: {comparisons}</p></details></td>"
            f'<td>{escape(row["kind"])} · {escape(row["stage"])}<br>'
            f'<small>{escape(stage_detail)}</small></td>'
            f'<td>{escape(row["recordedAt"][:10])}</td>'
            f'<td>{range_cell}<br><small>Mid: {row["mid"]:,.2f}</small></td>'
            f"<td>{actual_cell}</td><td>{error_cell}</td></tr>"
        )

    summary = []
    for (kind, stage), outcomes in sorted(groups.items()):
        count = len(outcomes)
        mae = f"{sum(abs(error) for error, _ in outcomes) / count:,.2f}" if count else "—"
        bias = f"{sum(error for error, _ in outcomes) / count:+,.2f}" if count else "—"
        covered = sum(inside for _, inside in outcomes)
        coverage = f"{covered} of {count}" if count else "—"
        summary.append(
            f"<tr><td>{escape(kind)} · {escape(stage)}</td>"
            f"<td>{count}</td><td>{pending[(kind, stage)]}</td>"
            f"<td>{mae}</td><td>{bias}</td><td>{coverage}</td></tr>"
        )

    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Forecast record | India Box Office</title>
<style>
  body {{
    background: #10171b
      linear-gradient(180deg, rgba(16,23,27,.45), #10171b 28rem)
      top center / 100% 32rem no-repeat;
    background-image:
      linear-gradient(180deg, rgba(16,23,27,.55), #10171b 28rem),
      url('https://image.tmdb.org/t/p/original/jjsoczqMGkSZJANJEqhFUeZFwDX.jpg');
    background-size: 100% 32rem, auto 32rem;
    background-position: top center;
    background-repeat: no-repeat;
    color: #edf1f3; font: 16px system-ui;
    max-width: 1100px; margin: auto; padding: 2rem 1rem;
  }}
  a {{ color: #facc15; }}
  .table {{ overflow-x: auto; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ padding: .75rem; border-bottom: 1px solid #334048;
    text-align: left; vertical-align: top; }}
  code {{ overflow-wrap: anywhere; }}
  small {{ color: #adb9c0; }}
</style>
<main>
<p><a href="./">India Box Office</a></p>
<h1>Forecast record</h1>
<p>All figures are India net in ₹ crore. Upcoming forecasts predict opening
weekend collections. Live forecasts predict lifetime collections.</p>
<p>Upcoming forecasts are saved at most once per India calendar day. The accuracy
summary uses the latest saved upcoming forecast per film and stage; the table lists
all snapshots. Live forecasts are saved once per reported day. A positive midpoint
error means the estimate was high. Range coverage counts scored outcomes between
the saved low and high estimates.</p>
<h2>Accuracy by forecast and stage</h2>
<div class="table"><table>
<thead><tr><th>Forecast</th><th>Scored</th><th>Pending</th><th>Mean absolute error</th>
<th>Mean bias</th><th>Inside range</th></tr></thead>
<tbody>{''.join(summary) or '<tr><td colspan="6">No forecasts recorded yet.</td></tr>'}</tbody>
</table></div>
<h2>Saved forecasts</h2>
<div class="table"><table>
<thead><tr><th>Film</th><th>Forecast</th><th>Saved (UTC)</th>
<th>Range</th><th>Actual</th><th>Midpoint error</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="6">No forecasts recorded yet.</td></tr>'}</tbody>
</table></div>
</main>
"""


SACNILK_MOVIE_URL = re.compile(
    r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+"
)
SACNILK_INDIA_NET = re.compile(
    r'ds-stat__k">India net</div>\s*'
    r'<div class="ds-stat__v">₹\s*([\d,.]+)\s*Cr'
)


def title_key(title):
    return re.sub(r"[^a-z0-9]", "", title.lower().replace("&", "and"))


def fetch_sacnilk_movie(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "BoxOfficeIndiaFeed/1.0 (forecast scoring)"}
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        if response.geturl().rstrip("/") != url:
            raise ValueError("Sacnilk redirected to a different movie URL")
        body = response.read(10_000_001)
    if len(body) > 10_000_000:
        raise ValueError("Sacnilk response was too large")
    return body.decode("utf-8")


def collect_actuals(ledger, actuals):
    today = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    discovery = load(ROOT / "data" / "discovered.json", {})
    discovered_urls = defaultdict(set)

    archive = load(OUTCOME_SOURCES, {})
    for film in discovery.get("films", []):
        url = film.get("url", "")
        title = film.get("title", "")
        language = film.get("language") or ""
        release = film.get("release") or ""
        if title and language and re.fullmatch(r"\d{4}-\d{2}-\d{2}", release) and SACNILK_MOVIE_URL.fullmatch(url):
            archive.setdefault(url, {
                "title": title,
                "language": language,
                "release": release,
            })
    save(OUTCOME_SOURCES, json.dumps(archive, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    for url, film in archive.items():
        identity = (title_key(film["title"]), film["language"].lower(), film["release"])
        discovered_urls[identity].add(url)

    # Use the earliest saved forecast for each outcome. All live stages of
    # the same film share one lifetime actual.
    pending = {}
    for row in sorted(ledger, key=lambda entry: entry["recordedAt"]):
        key = row["actualKey"]
        if key not in actuals:
            pending.setdefault(key, row)

    requests_made = 0
    collected = 0

    for key, row in pending.items():
        recorded = dt.datetime.fromisoformat(row["recordedAt"]).astimezone(
            ZoneInfo("Asia/Kolkata")
        ).date()
        if recorded >= today:
            continue

        if row["kind"] == "upcoming":
            release = dt.date.fromisoformat(row["releaseDate"])
            weekday = release.weekday()
            if weekday not in (2, 3, 4):
                continue

            sunday = release + dt.timedelta(days=6 - weekday)
            if today < sunday + dt.timedelta(days=2):
                continue
            identity = (
                title_key(row["title"]),
                row["language"].lower(),
                release.isoformat(),
            )
            urls = discovered_urls.get(identity, set())
            if len(urls) != 1:
                continue
            url = next(iter(urls))
            year = release.year
        else:
            # The release cannot be later than the last day reported in
            # the forecast. This avoids querying recently released films.
            last_report = dt.date.fromisoformat(row["lastReportedDate"])
            if (today - last_report).days < 50:
                continue
            url, year_text = row["filmKey"].rsplit("|", 1)
            year = int(year_text)
            if not SACNILK_MOVIE_URL.fullmatch(url):
                continue

        if requests_made >= 20:
            print("Reached the Sacnilk lookup limit for this run.")
            break

        if requests_made:
            time.sleep(1)
        requests_made += 1

        try:
            page = fetch_sacnilk_movie(url)
            film = parse_sacnilk_days(page, {
                "url": url,
                "year": year,
                "title": row["title"],
            })
            source_release = dt.date.fromisoformat(film["release"])
            days = film["days"]

            if row["kind"] == "upcoming":
                if source_release != release:
                    continue

                weekend = opening_lab.first_weekend(film)
                if weekend is None:
                    continue
                _, _, amount = weekend
            else:
                if source_release + dt.timedelta(
                    days=row["lastReportedDay"] - 1
                ) != last_report:
                    continue
                latest = dt.date.fromisoformat(days[-1]["date"])
                if (today - source_release).days < 60 or (today - latest).days < 14:
                    continue
                match = SACNILK_INDIA_NET.search(page)
                if not match:
                    continue
                amount = float(match.group(1).replace(",", ""))

            if not valid_number(amount) or amount < 0:
                continue
        except (OSError, ValueError, TypeError) as error:
            print(f"Actual still pending for {row['title']}: {error}")
            continue

        actuals[key] = {
            "indiaNet": round(amount, 2),
            "source": url,
            "verifiedOn": today.isoformat(),
        }
        collected += 1

    return collected


def main():
    version = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    ledger = load(LEDGER, [])
    actuals = load(ACTUALS, {})
    records = capture()
    added = add_forecasts(ledger, records, version)
    collected = collect_actuals(ledger, actuals)
    opening_lab.run(records, actuals, version)
    report = render_report(ledger, actuals)

    save(LEDGER, json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
    save(ACTUALS, json.dumps(actuals, ensure_ascii=False, indent=2) + "\n")
    save(REPORT, report)
    print(
        f"Saved {added} new forecasts and {collected} Sacnilk actuals. "
        f"Ledger contains {len(ledger)} forecasts."
    )


if __name__ == "__main__":
    main()
