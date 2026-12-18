#!/usr/bin/env python3
"""Build a next-month preview from saved pre-release forecasts."""

import calendar
import html
import json
import math

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parent


def build(now=None, root=ROOT):
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(IST).date()

    if today.month == 12:
        year = today.year + 1
        month = 1
    else:
        year = today.year
        month = today.month + 1

    log_path = root / "data/forecast_log.json"

    records = json.loads(
        log_path.read_text(encoding="utf-8")
    )

    if not isinstance(records, list):
        raise ValueError("Forecast log must be a list")

    latest = {}

    for row in records:
        if not isinstance(row, dict):
            continue

        if row.get("kind") != "upcoming":
            continue

        try:
            release = date.fromisoformat(row["releaseDate"])

            recorded = datetime.fromisoformat(
                row["recordedAt"].replace("Z", "+00:00")
            )

            values = [
                float(row["low"]),
                float(row["mid"]),
                float(row["high"]),
            ]

            title = str(row["title"]).strip()
            language = str(row.get("language") or "").strip()

            if recorded.tzinfo is None:
                continue

        except (ValueError, TypeError, KeyError, AttributeError):
            continue

        if not title:
            continue

        if (release.year, release.month) != (year, month):
            continue

        # Ignore forecasts recorded after the current time or after release.
        release_start = datetime.combine(
            release,
            time.min,
            IST
        )

        if recorded > now or recorded >= release_start:
            continue

        if not all(
            math.isfinite(value) and value > 0
            for value in values
        ):
            continue

        if not values[0] <= values[1] <= values[2]:
            continue

        key = (
            title.casefold(),
            language.casefold(),
            release
        )

        if key not in latest or recorded > latest[key][0]:
            latest[key] = (
                recorded,
                row,
                release,
                values
            )

    groups = {}

    for entry in latest.values():
        release = entry[2]

        # Monday–Thursday releases go with the following Friday.
        # Saturday and Sunday releases go with the preceding Friday.
        friday = release + timedelta(
            days=4 - release.weekday()
        )

        groups.setdefault(friday, []).append(entry)

    def esc(value):
        return html.escape(str(value), quote=True)

    sections = []

    for friday, entries in sorted(groups.items()):
        # Show the highest central forecasts first.
        entries.sort(
            key=lambda entry: (
                -entry[3][1],
                entry[1]["title"].casefold()
            )
        )

        cards = []

        # Show up to five films for each weekend.
        for recorded_at, row, release, values in entries[:5]:
            formatted = [
                f"{value:,.1f}".rstrip("0").rstrip(".")
                for value in values
            ]

            low, mid, high = formatted

            language = row.get("language") or "Language unavailable"
                        info = row.get("inputMetadata")
            info = info if isinstance(info, dict) else {}

            details = []

            actor = info.get("actorField")
            director = info.get("director") or row.get("director")
            predecessor = info.get("sequelOf")

            if isinstance(actor, str) and actor.strip():
                details.append("Listed actor: " + actor.strip())

            if isinstance(director, str) and director.strip():
                details.append("Director: " + director.strip())

            if isinstance(predecessor, str) and predecessor.strip():
                details.append("Sequel to: " + predecessor.strip())

            holiday = info.get("holidayNames")
            if isinstance(holiday, list):
                names = [
                    x.strip()
                    for x in holiday
                    if isinstance(x, str) and x.strip()
                ]
                if names:
                    details.append("Calendar: " + ", ".join(names[:3]))

            detail_text = " · ".join(esc(x) for x in details)

            note = (
                f'<p class="film-details">{detail_text}</p>'
                if detail_text else ''
            )

            captured = recorded_at.astimezone(IST).strftime('%d %b %Y')

            cards.append(
                f"""
                <article>
                  <span class="date">
                    {release.strftime('%d %b')} · {esc(language)}
                  </span>

                  <h3>{esc(row['title'])}</h3>
                                    {note}

                  <p>
                    Opening weekend estimate
                    <strong>₹{low}–{high} Cr</strong>
                    <small>Central estimate ₹{mid} Cr · saved {captured}</small>
                    </p>
                </article>
                """
            )

        sunday = friday + timedelta(days=2)

        weekend_label = (
            f"{friday.strftime('%d %b')} – "
            f"{sunday.strftime('%d %b')}"
        )
                lead = entries[0]
        lead_mid = f"{lead[3][1]:,.1f}".rstrip('0').rstrip('.')

        section_intro = (
            f"{esc(lead[1]['title'])} leads the available estimates "
            f"for this weekend at ₹{lead_mid} Cr India net. "
            f"{len(entries)} release"
            f"{'s have' if len(entries) != 1 else ' has'} "
            "a saved forecast in this preview."
        )

        sections.append(
            f"""
            <section>
              <h2>Weekend of {weekend_label}</h2>
                <p class="week-intro">{section_intro}</p>
              <div class="grid">
                {''.join(cards)}
              </div>
            </section>
            """
        )

    if not sections:
        sections.append(
            """
            <section>
              <h2>No forecasts available yet</h2>
              <p>Check back after the next forecast update.</p>
            </section>
            """
        )

    month_label = f"{calendar.month_name[month]} {year}"

    updated = now.astimezone(IST).strftime(
        "%d %b %Y, %H:%M IST"
    )

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">

  <title>{month_label} preview | India Box Office</title>

  <link
    rel="icon"
    href="data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20viewBox='0%200%2064%2064'%3E%3Crect%20width='64'%20height='64'%20rx='14'%20fill='%2310181c'/%3E%3Ctext%20x='32'%20y='43'%20text-anchor='middle'%20font-family='Arial,sans-serif'%20font-weight='900'%20font-size='26'%20fill='%23f5c518'%3EBO%3C/text%3E%3C/svg%3E"
  >

  <style>
    :root {{
      color-scheme: dark;
    }}

    * {{
      box-sizing: border-box;
    }}

    body {{
      margin: 0;
      background: #0c1216;
      color: #f4f6f7;
      font: 16px/1.6 system-ui, sans-serif;
    }}

    main {{
      max-width: 1100px;
      margin: auto;
      padding: 32px 22px 80px;
    }}

    a {{
      color: #ffce47;
    }}

    header {{
      padding: 50px 0 30px;
      border-bottom: 1px solid #34414a;
    }}

    .eyebrow,
    .date {{
      color: #ffc443;
      font-size: .8rem;
      text-transform: uppercase;
      letter-spacing: .12em;
      font-weight: 700;
    }}

    h1 {{
      font-size: clamp(2.4rem, 7vw, 5rem);
      line-height: 1.05;
      margin: .25em 0;
    }}

    h2 {{
      margin-top: 42px;
    }}

    .intro {{
      color: #c0cbd1;
      max-width: 720px;
    }}

    .grid {{
      display: grid;
      grid-template-columns:
        repeat(auto-fit, minmax(220px, 1fr));
      gap: 14px;
    }}

    article {{
      background: #18242a;
      border: 1px solid #34454b;
      border-radius: 14px;
      padding: 20px;
    }}

    article h3 {{
      margin: 8px 0;
      font-size: 1.3rem;
    }}

    article p {{
      color: #becbd0;
    }}
    .week-intro {{
      color: #c8d4d9;
      max-width: 75ch;
    }}

    article .film-details {{
      color: #b6c7ce;
      font-size: .88rem;
    }}

    strong {{
      display: block;
      color: #ffcb43;
      font-size: 1.25rem;
    }}

    small {{
      display: block;
      color: #aab7bc;
    }}

    footer {{
      color: #aab7bc;
      margin-top: 48px;
      border-top: 1px solid #34414a;
      padding-top: 18px;
    }}
  </style>
</head>

<body>
  <main>
    <a href="../#/schedule">← Back to schedule</a>

    <header>
      <div class="eyebrow">Coming to cinemas</div>

      <h1>{month_label}</h1>

      <p class="intro">
        A look at upcoming releases with saved opening-weekend
        forecasts. Estimates are India net in ₹ crore and can
        change as new information arrives.
      </p>
    </header>

    {''.join(sections)}

    <footer>
      Updated {updated}. Up to five films per weekend, ranked
      by the central forecast. Releases without a saved valid
      forecast are not shown. Dates can change.
      Monday–Thursday releases are grouped with the following Friday.
    </footer>
  </main>
</body>
</html>
"""

    output = root / "previews/next-month.html"

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output.write_text(
        page,
        encoding="utf-8"
    )

    print(
        f"Wrote {output}: "
        f"{len(latest)} films for {month_label}"
    )


if __name__ == "__main__":
    build()
