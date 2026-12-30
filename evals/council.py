"""Offline agreement and matched-label evaluation of saved UC-06 reports."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from pydantic import Field, ValidationError

from mocktrics.council.models import GRADERS, CouncilReport
from mocktrics.knowledge.schemas import Record, Text


class Sample(Record):
    item_id: Text
    report: CouncilReport
    gold: dict[str, int] = Field(default_factory=dict)


def icc(matrix: list[list[int]]) -> float | None:
    """Two-way random, absolute agreement, single measurement ICC(2,1)."""
    n, k = len(matrix), len(GRADERS)
    if n < 2:
        return None
    rows = list(map(mean, matrix))
    cols = list(map(mean, zip(*matrix, strict=True)))
    center = mean(rows)
    between = k * sum((x - center) ** 2 for x in rows) / (n - 1)
    raters = n * sum((x - center) ** 2 for x in cols) / (k - 1)
    residual = sum(
        (x - rows[i] - cols[j] + center) ** 2
        for i, row in enumerate(matrix)
        for j, x in enumerate(row)
    ) / ((n - 1) * (k - 1))
    denominator = between + (k - 1) * residual + k * (raters - residual) / n
    return (between - residual) / denominator if denominator else None


def _total(values):
    return None if not values or None in values else sum(values)


def evaluate(samples: list[Sample], *, agreement_only: bool = False) -> dict:
    if not samples:
        raise ValueError("Empty benchmark")
    matrix = []
    gaps = defaultdict(list)
    errors = defaultdict(list)
    costs = defaultdict(list)
    elapsed = defaultdict(list)
    seen = set()
    for sample in samples:
        report = sample.report
        keys = {s.competency_id for s in report.scores}
        if not keys or keys != {e.competency_id for e in report.trace}:
            raise ValueError("Missing scores or grader exchanges")
        if not agreement_only and keys != sample.gold.keys():
            raise ValueError("Expected one gold label per competency")
        costs["council"].append(report.cost_usd)
        elapsed["council"].append(report.elapsed_ms)
        for result in report.scores:
            key = result.competency_id
            identity = (sample.item_id, key)
            if identity in seen:
                raise ValueError("Duplicate item")
            seen.add(identity)
            events = [
                e
                for e in report.trace
                if e.competency_id == key and e.phase == "initial"
            ]
            by_role = {e.grader: e for e in events}
            if len(events) != len(GRADERS) or set(by_role) != set(GRADERS):
                raise ValueError("Invalid roster")
            for role, event in by_role.items():
                if event.error or not event.result or event.result.competency_id != key:
                    raise ValueError("Invalid initial grade")
                costs[role].append(event.cost_usd)
                elapsed[role].append(event.elapsed_ms)
            row = [
                by_role[g].result.score if by_role[g].result else None for g in GRADERS
            ]
            if not all(isinstance(s, int) for s in row):
                raise ValueError("Missing numeric grade")
            matrix.append(row)
            gaps[key].append(max(row) - min(row))
            if agreement_only:
                continue
            if result.score in {"unavailable", "insufficient_evidence"}:
                raise ValueError("Missing numeric consensus")
            gold = sample.gold[key]
            if not 1 <= gold <= 5:
                raise ValueError("Invalid label")
            for role, value in zip(GRADERS, row, strict=True):
                errors[role].append(abs(value - gold))
            errors["council"].append(abs(result.score - gold))
    return {
        "items": len(seen),
        "complete_items": len(matrix),
        "icc_2_1": icc(matrix),
        "mean_initial_spread": {k: mean(v) for k, v in gaps.items()},
        "matched_labels": len(errors.get("council", [])),
        "mae": {k: mean(v) for k, v in errors.items()},
        "cost_usd": {k: _total(v) for k, v in costs.items()},
        "elapsed_ms": {k: sum(v) for k, v in elapsed.items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "--agreement-only",
        action="store_true",
        help="Compare complete initial grades without evaluating against gold labels",
    )
    args = parser.parse_args()
    try:
        with args.input.open(encoding="utf-8") as source:
            items = [
                Sample.model_validate_json(line) for line in source if line.strip()
            ]
        print(json.dumps(evaluate(items, agreement_only=args.agreement_only)))
    except (ValidationError, ValueError, OSError):
        parser.error("Invalid or unavailable council dataset")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
