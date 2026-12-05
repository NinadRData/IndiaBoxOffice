import datetime as dt
import functools
import html
import json
import math
import subprocess
import threading
from collections import defaultdict
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
LEDGER = ROOT / "data" / "forecast_log.json"
ACTUALS = ROOT / "data" / "forecast_actuals.json"
REPORT = ROOT / "forecast-record.html"

CAPTURE = r"""
async () => {
  await Promise.all([
    window.autoFilmPagesReady,
    window.liveForecastReady,
    window.upcomingReceptionReady,
    window.upcomingDiscoveryReady
  ]);

  if (typeof window.getLiveForecastRecords !== 'function' ||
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

    return [{
      kind: 'upcoming',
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
    today_india = now.astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat()
    known = {entry["id"] for entry in ledger}
    added = 0

    for row in records:
        if not all(valid_number(row.get(key)) for key in ("low", "mid", "high")):
            continue
        if not 0 < row["low"] <= row["mid"] <= row["high"]:
            continue
        if not row.get("comparisons"):
            continue
        if row["kind"] == "upcoming" and row["releaseDate"] <= today_india:
            continue

        actual_key = row["kind"] + "|" + row["filmKey"]
        forecast_id = actual_key + "|" + row["stage"]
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

    for row in reversed(ledger):
        actual = verified_actual(row, actuals)
        error = None if actual is None else row["mid"] - actual
        group = (row["kind"], row["stage"])
        groups[group]

        if actual is not None:
            groups[group].append(error)
            source = actuals[row["actualKey"]]["source"]
            actual_cell = f'<a href="{escape(source)}">{actual:,.2f}</a>'
        else:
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
    for (kind, stage), errors in sorted(groups.items()):
        mae = (
            f"{sum(abs(error) for error in errors) / len(errors):,.2f}"
            if errors else "—"
        )
        summary.append(
            f"<tr><td>{escape(kind)} · {escape(stage)}</td>"
            f"<td>{len(errors)}</td><td>{mae}</td></tr>"
        )

    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Forecast record | India Box Office</title>
<style>
  body {{ background: #10171b; color: #edf1f3; font: 16px system-ui;
    max-width: 1100px; margin: auto; padding: 2rem 1rem; }}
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
<p>Each row keeps the first recorded forecast for its release date or live stage.
Pending actuals are excluded from the error summary. A positive error means
the forecast midpoint was too high.</p>
<h2>Accuracy by forecast and stage</h2>
<div class="table"><table>
<thead><tr><th>Forecast</th><th>Scored</th><th>Mean absolute error</th></tr></thead>
<tbody>{''.join(summary) or '<tr><td colspan="3">No forecasts recorded yet.</td></tr>'}</tbody>
</table></div>
<h2>Saved forecasts</h2>
<div class="table"><table>
<thead><tr><th>Film</th><th>Forecast</th><th>Saved (UTC)</th>
<th>Range</th><th>Actual</th><th>Midpoint error</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="6">No forecasts recorded yet.</td></tr>'}</tbody>
</table></div>
</main>
"""


def main():
    version = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    ledger = load(LEDGER, [])
    actuals = load(ACTUALS, {})
    added = add_forecasts(ledger, capture(), version)
    report = render_report(ledger, actuals)

    save(LEDGER, json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
    save(REPORT, report)
    print(f"Saved {added} new forecasts. Ledger contains {len(ledger)} forecasts.")


if __name__ == "__main__":
    main()
