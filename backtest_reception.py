#!/usr/bin/env python3
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(__file__).resolve().parent / "data"
MIN_SAMPLES = 20


def load(name):
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def solve(a, b):
    n = len(b)
    rows = [a[i][:] + [b[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-10:
            return None
        rows[col], rows[pivot] = rows[pivot], rows[col]
        scale = rows[col][col]
        rows[col] = [v / scale for v in rows[col]]
        for r in range(n):
            if r == col:
                continue
            factor = rows[r][col]
            rows[r] = [rows[r][c] - factor * rows[col][c]
                       for c in range(n + 1)]
    return [rows[i][-1] for i in range(n)]


def fit(x, y):
    width = len(x[0])
    gram = [[0.0] * width for _ in range(width)]
    rhs = [0.0] * width
    for row, value in zip(x, y):
        for i in range(width):
            rhs[i] += row[i] * value
            for j in range(width):
                gram[i][j] += row[i] * row[j]
    for i in range(1, width):
        gram[i][i] += 1e-8
    return solve(gram, rhs)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def build_samples():
    india = ZoneInfo("Asia/Kolkata")
    actuals = load("forecast_actuals.json")
    ratings = {
        (film["url"], film["year"]): film.get("observations", [])
        for film in load("reception.json").get("films", [])
        if film.get("url") and film.get("year")
    }
    samples = {}

    # Prefer the discovery feed. Fall back to tracker and historical rows
    # when discovery does not have a complete first week.
    for filename in ("discovered.json", "tracker.json", "historical.json"):
        for film in load(filename).get("films", []):
            key = (film.get("url"), film.get("year"))
            if key in samples:
                continue

            actual = actuals.get(f"live|{key[0]}|{key[1]}")
            observations = ratings.get(key)
            if not actual or not observations:
                continue
            if actual.get("source") != key[0]:
                continue

            week = sorted(
                (row for row in film.get("days", []) if row.get("day") in range(1, 8)),
                key=lambda row: row["day"],
            )
            if [row["day"] for row in week] != list(range(1, 8)):
                continue

            try:
                release = date.fromisoformat(week[0]["date"])
                cutoff = release + timedelta(days=6)
                known_on = date.fromisoformat(actual["verifiedOn"])
                amounts = [float(row["indiaNet"]) for row in week]
                final = float(actual["indiaNet"])
            except (KeyError, TypeError, ValueError):
                continue

            expected_dates = [
                (release + timedelta(days=offset)).isoformat()
                for offset in range(7)
            ]
            if [row["date"] for row in week] != expected_dates:
                continue
            if not all(math.isfinite(value) and value >= 0 for value in amounts):
                continue

            stage_total = sum(amounts)
            if (amounts[0] <= 0 or not math.isfinite(final)
                    or final < stage_total or known_on <= cutoff):
                continue

            eligible = []
            for item in observations:
                score = item.get("score")
                votes = item.get("voteCount")
                if type(score) not in (int, float) or not 0 < score <= 10:
                    continue
                if type(votes) is not int or votes < 10:
                    continue

                try:
                    stamp = datetime.fromisoformat(item["collectedAt"])
                    if stamp.tzinfo is None:
                        continue
                except (KeyError, TypeError, ValueError):
                    continue

                if release <= stamp.astimezone(india).date() <= cutoff:
                    eligible.append((stamp, score))

            if not eligible:
                continue

            _, rating = max(eligible)
            samples[key] = {
                "cutoff": cutoff,
                "known_on": known_on,
                "hold": math.log(max(amounts[6] / amounts[0], 1e-6)),
                "rating": rating,
                "remaining": math.log(final / stage_total),
            }

    return sorted(samples.values(), key=lambda row: row["cutoff"])
def compare(samples):
    base_errors, augmented_errors = [], []
    for held in samples:
        train = [row for row in samples if row["known_on"] < held["cutoff"]]
        if len(train) < 12:
            continue

        base_x = [[1.0, row["hold"]] for row in train]
        y = [row["remaining"] for row in train]
        base = fit(base_x, y)
        rating_model = fit(base_x, [row["rating"] for row in train])
        if not base or not rating_model:
            continue

        train_residuals = [
            row["rating"] - dot(rating_model, [1.0, row["hold"]])
            for row in train
        ]
        test_residual = held["rating"] - dot(
            rating_model, [1.0, held["hold"]]
        )
        augmented_x = [
            [1.0, row["hold"], residual]
            for row, residual in zip(train, train_residuals)
        ]
        augmented = fit(augmented_x, y)
        if not augmented:
            continue

        base_errors.append(abs(
            held["remaining"] - dot(base, [1.0, held["hold"]])
        ))
        augmented_errors.append(abs(
            held["remaining"] -
            dot(augmented, [1.0, held["hold"], test_residual])
        ))

    if len(base_errors) < 8:
        return None

    return (
        sum(base_errors) / len(base_errors),
        sum(augmented_errors) / len(augmented_errors),
        len(base_errors),
    )

def main():
    samples = build_samples()
    print(f"Day-seven samples with a timely rating and scored lifetime actual: {len(samples)}")
    if len(samples) < MIN_SAMPLES:
        print(f"Waiting for at least {MIN_SAMPLES} matched samples.")
        return

    result = compare(samples)
    if not result:
        print("Waiting for 8 evaluation films with at least 12 prior verified outcomes each.")
        return

    baseline_mae, reception_mae, count = result
    print(f"Evaluated {count} films in date order.")
    print(f"Hold-only MAE, log multiplier: {baseline_mae:.4f}")
    print(f"Hold + residualized rating MAE: {reception_mae:.4f}")
    print("This is a diagnostic only; it does not alter the forecast.")


if __name__ == "__main__":
    main()
