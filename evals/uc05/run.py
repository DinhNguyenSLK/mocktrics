"""Generate a report from saved trials. Only --live calls the configured provider."""

import argparse
import json
from pathlib import Path

from .metrics import evaluate

DATA = Path("evals/data/gold_answers")
OUTPUT = Path(__file__).parent


def number(value):
    return "N/A" if value is None else f"{value:.3f}"


def rate(count, total):
    return f"{count}/{total} ({count / total:.1%})" if total else "N/A"


def report(m):
    return f"""# UC-05 single-grader results

{m["items"]} answers, {m["agreed"]} initial agreements and {m["items"] - m["agreed"]} adjudications. Cohen's κ = {number(m["kappa"])}, quadratic weighted κ = {number(m["quadratic_kappa"])} before adjudication.

| Metric | Result | Target |
|---|---:|---:|
| Numeric grades | {rate(m["numeric"], m["trials"])} | — |
| MAE | {number(m["mae"])} | ≤ 0.75 |
| Within one point | {rate(m["within_one"], m["numeric"])} | ≥ 70% |
| Exact agreement | {rate(m["exact"], m["numeric"])} | — |
| Verbatim quotes | {rate(m["valid"], m["quotes"])} | 100% |
| Answers with sample SD ≤ 0.5 | {rate(m["stable"], m["complete"])} | 100% |
| Maximum sample SD | {number(m["max_sd"])} | ≤ 0.5 |

Accuracy uses numeric grades against final consensus. Excluded trials include {m["abstentions"]} abstentions and {m["errors"]} errors. Stability requires three numeric grades per answer.
{"" if m["items"] >= 40 else "The sample falls short of the 40-answer requirement."}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=DATA / "runs.jsonl")
    parser.add_argument(
        "--live", action="store_true", help="Run billable trials into a new --runs file"
    )
    args = parser.parse_args()
    gold = json.loads((DATA / "gold_answers.json").read_text(encoding="utf8"))
    if args.live:
        from .live import collect

        if args.runs.exists():
            parser.error("Choose a new --runs path to preserve previous trials")
        collect(gold, args.runs)
    runs = [
        json.loads(line)
        for line in args.runs.read_text(encoding="utf8").splitlines()
        if line.strip()
    ]
    metrics = evaluate(gold, runs)
    (OUTPUT / "results.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf8"
    )
    (OUTPUT / "report.md").write_text(report(metrics), encoding="utf8")


if __name__ == "__main__":
    main()
