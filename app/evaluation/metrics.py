import csv
from collections import Counter

OUTCOMES = (
    "correct",
    "partially_correct",
    "incorrect",
    "correct_refusal",
    "wrong_refusal",
    "missed_refusal",
)


def summary(results_csv_path: str) -> dict:
    """Count outcome values in results.csv. Blank outcomes are counted separately."""
    counts: Counter[str] = Counter()
    total = 0
    with open(results_csv_path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            total += 1
            outcome = (row.get("outcome") or "").strip()
            if outcome:
                counts[outcome] += 1
    labeled = {name: counts.get(name, 0) for name in OUTCOMES}
    other = sum(value for name, value in counts.items() if name not in labeled)
    labeled["blank"] = total - sum(labeled.values())
    labeled["other"] = other
    labeled["total"] = total
    labeled["correct_answers"] = labeled["correct"]
    labeled["correct_refusals"] = labeled["correct_refusal"]
    labeled["failures"] = (
        labeled["partially_correct"]
        + labeled["incorrect"]
        + labeled["wrong_refusal"]
        + labeled["missed_refusal"]
        + labeled["other"]
    )
    return labeled
