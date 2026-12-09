"""Publish source timestamps, coverage and data-quality checks for the site."""
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPORT = DATA / "feed-health.json"
MOVIE = re.compile(r"https://www\.sacnilk\.com/movie/[A-Za-z0-9_-]+")
SPECS = (
    ("sacnilk.json", "Box office snapshot", 30),
    ("tracker.json", "Daily tracking", 30),
    ("discovered.json", "Film discovery", 40),
    ("worldwide.json", "Worldwide tracking", 40),
    ("historical.json", "Historical archive", 168),
    ("advance_bookings.json", "Advance bookings", 24),
)

def read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.utcoffset() is not None else None
    except (TypeError, ValueError, AttributeError):
        return None

def count_valid(rows, path):
    if path == "advance_bookings.json":
        return sum(
            isinstance(row, dict) and
            type(row.get("grossCr")) in (float, int) and
            row["grossCr"] > 0
            for row in rows
        ), []
    names = set()
    issues = []
    count = 0
    duplicate_urls = set()
    for row in rows:
        if not isinstance(row, dict) or not MOVIE.fullmatch(str(row.get("url", ""))) or (
            type(row.get("year")) is not int or not row.get("title")
        ):
            continue
        count += 1
        url = row["url"]
        if url in names:
            duplicate_urls.add(url)
        names.add(url)
        if path in {"tracker.json", "discovered.json", "historical.json"}:
            days = row.get("days")
            if not isinstance(days, list) or not any(
                isinstance(day, dict) and type(day.get("indiaNet")) in (int, float)
                and day.get("indiaNet") >= 0 for day in (days or [])
            ):
                issues.append(str(row["title"]))
    warnings = [f"{len(duplicate_urls)} duplicate source URLs"] if duplicate_urls else []
    if issues:
        warnings.append(f"No valid daily rows for {', '.join(issues[:8])}" + (
            f" and {len(issues) - 8} more" if len(issues) > 8 else ""
        ))
    return count, warnings

def run():
    now = datetime.now(timezone.utc)
    previous = read(REPORT) or {}
    previous_counts = {row["file"]: row.get("rows") for row in previous.get("feeds", [])}
    feeds = []
    for path, label, max_age in SPECS:
        data = read(DATA / path)
        rows = data.get("films") if isinstance(data, dict) else None
        updated = timestamp(data.get("updatedAt")) if isinstance(data, dict) else None
        warnings = []
        valid = 0
        if isinstance(rows, list):
            valid, warnings = count_valid(rows, path)
            if valid < len(rows):
                warnings.append(f"{len(rows) - valid} rows failed basic validation")
        else:
            warnings.append("Feed missing or unreadable")
        if not updated:
            warnings.append("No valid update timestamp")
        elif (now - updated).total_seconds() > max_age * 3600:
            warnings.append("Last publication is outside the expected interval")
        if path != "advance_bookings.json" and valid == 0:
            warnings.append("No valid film records")
        old = previous_counts.get(path)
        if path not in {"advance_bookings.json", "tracker.json"} and old and old >= 8 and valid < old / 2:
            warnings.append(f"Record count dropped from {old} to {valid}")
        feeds.append({
            "file": path, "label": label, "rows": valid, "maxAgeHours": max_age,
            "updatedAt": updated.isoformat() if updated else None, "warnings": warnings,
        })

    payload = {"checkedAt": now.isoformat(timespec="seconds"), "feeds": feeds}
    temporary = REPORT.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(REPORT)

    lines = ["## Feed health", "", "| Feed | Films | Checks |", "|---|---:|---|"]
    for feed in feeds:
        message = "; ".join(feed["warnings"]) or "Passed"
        lines.append(f"| {feed['label']} | {feed['rows']} | {message.replace('|', '/')} |")
    summary = "\n".join(lines) + "\n"
    print(summary, end="")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write(summary)

if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        report = read(REPORT)
        if not report or any(feed["warnings"] for feed in report["feeds"]):
            raise SystemExit("Feed health found warnings. See the workflow summary.")
    elif len(sys.argv) == 1:
        run()
    else:
        raise SystemExit("Usage: python feed_health.py [--check]")
