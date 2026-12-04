#!/usr/bin/env python3
import json
import math
from pathlib import Path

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
    history = load("historical.json").get("films", [])
    totals = load("historical_totals.json").get("films", [])
    reception = load("reception.json").get("films", [])

    total_map = {}
    for film in totals:
        if film.get("url") and isinstance(film.get("indiaNet"), (int, float)):
            total_map.setdefault(
                f"{film['url']}|{film.get('year')}", []
            ).append(float(film["indiaNet"]))

    ratings = {
        f"{film.get('url')}|{film.get('year')}": film
        for film in reception if film.get("url")
    }
    samples = []

    for film in history:
        if film.get("year", 0) < 2021:
            continue
        rows = {row.get("day"): row for row in film.get("days", [])
                if isinstance(row, dict)}
        if not all(day in rows for day in range(1, 8)):
            continue

        cutoff = str(rows[7].get("date") or "")
        record = ratings.get(f"{film.get('url')}|{film.get('year')}", {})
        eligible = [
            item for item in record.get("observations", [])
            if item.get("score") is not None
            and int(item.get("voteCount") or 0) >= 10
            and str(item.get("collectedAt") or "")[:10] <= cutoff
        ]
        final = total_map.get(f"{film.get('url')}|{film.get('year')}", [])
        if not eligible or len(final) != 1:
            continue

        observation = max(eligible, key=lambda item: item.get("collectedAt", ""))
        first = float(rows[1].get("indiaNet") or 0)
        day7 = float(rows[7].get("indiaNet") or 0)
        stage_total = sum(float(rows[d].get("indiaNet") or 0)
                          for d in range(1, 8))
        if first <= 0 or stage_total <= 0 or final[0] < stage_total:
            continue

        samples.append({
            "hold": math.log(max(day7 / first, 1e-6)),
            "rating": float(observation["score"]),
            "remaining": math.log(max(final[0] / stage_total, 1e-6)),
        })

    return samples


def compare(samples):
    base_errors, augmented_errors = [], []
    for held_index, held in enumerate(samples):
        train = [row for i, row in enumerate(samples) if i != held_index]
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

    if not base_errors:
        return None
    return sum(base_errors) / len(base_errors), \
        sum(augmented_errors) / len(augmented_errors)


def main():
    samples = build_samples()
    print(f"Leakage-safe day-seven samples: {len(samples)}")
    if len(samples) < MIN_SAMPLES:
        print(f"Need {MIN_SAMPLES} samples; reception stays out of production forecasts.")
        return

    result = compare(samples)
    if not result:
        print("Insufficient variation for a stable comparison.")
        return

    print(f"Hold-only LOO MAE, log multiplier: {result[0]:.4f}")
    print(f"Hold + residualized rating LOO MAE: {result[1]:.4f}")
    print("This is a diagnostic only; it does not alter the forecast.")


if __name__ == "__main__":
    main()
