"""Build a holiday calendar for the experimental forecast."""

import datetime as dt
import json
import os
from pathlib import Path
import tempfile

import holidays

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "data" / "forecast_holidays.json"

REGIONS = {
    "hindi": (None,),
    "tamil": ("TN",),
    "telugu": ("AP", "TS"),
    "malayalam": ("KL",),
    "kannada": ("KA",),
}

NAMES = (
    ("republic day", "republic day"),
    ("independence day", "independence day"),
    ("gandhi jayanti", "gandhi jayanti"),
    ("diwali", "diwali"),
    ("eid al-fitr", "eid al-fitr"),
    ("eid al-adha", "eid al-adha"),
    ("christmas", "christmas"),
    ("pongal", "pongal"),
    ("onam", "onam"),
    ("ugadi", "ugadi"),
    ("dussehra", "dussehra"),
)


def main():
    current_year = dt.datetime.now(dt.timezone.utc).year
    years = list(range(2021, current_year + 2))
    languages = {}

    for language, regions in REGIONS.items():
        events = {}

        for region in regions:
            calendar = holidays.India(
                subdiv=region,
                years=years,
                language="en_US",
            )

            for day, name in calendar.items():
                if day.year not in years:
                    continue

                lowered = str(name).lower()

                tags = {
                    label
                    for needle, label in NAMES
                    if needle in lowered
                }

                if tags:
                    events.setdefault(
                        day.isoformat(),
                        set(),
                    ).update(tags)

        languages[language] = {
            date: sorted(tags)
            for date, tags in sorted(events.items())
        }

    payload = {
        "source": "python-holidays",
        "version": holidays.__version__,
        "years": years,
        "languages": languages,
    }

    if PATH.exists():
        previous = json.loads(
            PATH.read_text(encoding="utf-8")
        )

        if previous == payload:
            print("Forecast holiday calendar unchanged")
            return

    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=PATH.parent,
        delete=False,
    ) as file:
        json.dump(
            payload,
            file,
            ensure_ascii=False,
            indent=2,
        )

        file.write("\n")
        temporary = file.name

    os.replace(temporary, PATH)

    print(
        "Forecast holiday calendar saved:",
        years[0],
        "to",
        years[-1],
    )


if __name__ == "__main__":
    main()
