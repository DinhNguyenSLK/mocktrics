"""Compute agreement before adjudication and grading metrics after adjudication."""

from collections import defaultdict
from statistics import mean, stdev

TRIALS = range(1, 4)


def kappa(labels, power):
    def distance(a, b):
        return abs(a - b) ** power if a != b else 0

    pairs = [(s["grader_1"], s["grader_2"]) for s in labels]
    observed = sum(distance(a, b) for a, b in pairs)
    expected = sum(distance(a, b) for a, _ in pairs for _, b in pairs) / len(pairs)
    return 1 - observed / expected if expected else None


def validate(gold, runs):
    labels = {x["answer_id"]: x["scores"] for x in gold}
    if not labels or len(labels) != len(gold):
        raise ValueError("Expected unique reference IDs")
    expected = {(i, t) for i in labels for t in TRIALS}
    if len(runs) != len(expected) or {(r["id"], r["trial"]) for r in runs} != expected:
        raise ValueError("Expected exactly three distinct trials per answer")
    for s in labels.values():
        for key in ("grader_1", "grader_2", "consensus"):
            if type(s[key]) is not int or not 1 <= s[key] <= 5:
                raise ValueError("Invalid reference score")
    return labels


def evaluate(gold, runs):
    labels = validate(gold, runs)
    scores = defaultdict(list)
    gaps = []
    errors = abstentions = quotes = valid = 0
    for row in runs:
        if row.get("error") and "score" not in row:
            errors += 1
            continue
        value = row["score"]
        if value == "insufficient_evidence":
            abstentions += 1
            continue
        if (
            type(value) is not int
            or not 1 <= value <= 5
            or not 0 <= row["valid"] <= row["quotes"]
        ):
            raise ValueError("Invalid grade or evidence count")
        scores[row["id"]].append(value)
        gaps.append(abs(value - labels[row["id"]]["consensus"]))
        quotes += row["quotes"]
        valid += row["valid"]
    deviations = [
        stdev(values) for values in scores.values() if len(values) == len(TRIALS)
    ]
    return {
        "items": len(labels),
        "trials": len(runs),
        "numeric": len(gaps),
        "errors": errors,
        "abstentions": abstentions,
        "mae": mean(gaps) if gaps else None,
        "exact": gaps.count(0),
        "within_one": sum(d <= 1 for d in gaps),
        "quotes": quotes,
        "valid": valid,
        "complete": len(deviations),
        "stable": sum(d <= 0.5 for d in deviations),
        "max_sd": max(deviations, default=None),
        "agreed": sum(s["grader_1"] == s["grader_2"] for s in labels.values()),
        "kappa": kappa(labels.values(), 0),
        "quadratic_kappa": kappa(labels.values(), 2),
    }
