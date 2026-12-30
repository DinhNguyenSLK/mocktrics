"""Opt-in synthetic paired evaluation using the production extraction contract."""

import argparse
import json
from math import ceil
from pathlib import Path
from threading import Lock
from time import perf_counter
from uuid import uuid4

import httpx

from mocktrics.api.council import PERSPECTIVES
from mocktrics.api.grading import extract_evidence
from mocktrics.config import ModelSettings
from mocktrics.core.trace import Run
from mocktrics.council.service import CouncilUnavailable, convene
from mocktrics.grading.service import grade
from mocktrics.grading.validation import InvalidEvidence
from mocktrics.integrations.router import ModelError, Router
from mocktrics.interview.models import Turn, TurnDecision

from .grading import ANSWER, PAIRS, PLAN, QUESTION, synthetic_lookup

CASES = [
    ANSWER,
    "Tôi dùng cache Redis cho truy vấn lặp lại, xóa khóa khi ghi và so sánh p95 trước và sau.",
    "Tôi chỉ tăng số lượng máy chủ.",
]


class Budget:
    def __init__(self, limit: int):
        self.remaining = limit
        self.lock = Lock()

    def reserve(self) -> None:
        with self.lock:
            if self.remaining <= 0:
                raise RuntimeError("Live evaluation request budget exhausted")
            self.remaining -= 1


def metrics(events: list[dict], durations: list[float]) -> dict:
    def total(key):
        values = [e[key] for e in events]
        return sum(values) if values and None not in values else None

    times = sorted(durations)
    return {
        "requests": len(events),
        "errors": sum(e["status"] != "ok" for e in events),
        "input": total("prompt_tokens"),
        "output": total("completion_tokens"),
        "usd": total("cost_usd"),
        **{
            f"p{q}_ms": round(times[ceil(len(times) * q / 100) - 1])
            for q in (50, 95, 99)
        },
    }


def turn(text: str) -> Turn:
    return Turn(
        turn=1,
        at=1.0,
        question_id=QUESTION.question_id,
        competency_id=QUESTION.competency_id,
        prompt=QUESTION.text,
        answer=text,
        guard="clean",
        decision=TurnDecision(action="end", reason="done", utterance="Bye"),
    )


def measure(router: Router, directory: Path, mode: str, answers: list[str]) -> dict:
    durations = []
    scores = []
    for answer in answers:
        session = uuid4()
        started = perf_counter()

        def score(role, plan, turns, prior, call, session=session):
            run = Run(directory, session)
            perspective = PERSPECTIVES.get(role, "")
            if prior:
                perspective += " Recheck your own disputed assessment once. Support or revise each claim using verbatim evidence."

            def extract(data):
                return extract_evidence(router, run, data, perspective, prior)

            return grade(plan, turns, synthetic_lookup, extract).scores[0]

        try:
            turns = [turn(answer)]
            if mode == "council":
                result = convene(PLAN, turns, score)
                value = (
                    result.scores[0].score
                    if len(result.scores[0].votes) == len(PERSPECTIVES)
                    else None
                )
            else:
                value = score(None, PLAN, turns, None, None).score
        except (ModelError, CouncilUnavailable, InvalidEvidence):
            value = None
        scores.append(value if isinstance(value, (int, float)) else None)
        durations.append((perf_counter() - started) * 1000)
    events = [
        json.loads(line)
        for path in (directory / "traces").glob("*.jsonl")
        for line in path.read_text().splitlines()
    ]
    return {"scores": scores, **metrics(events, durations)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-requests", required=True, type=int)
    args = parser.parse_args()
    budget = Budget(args.max_requests)
    config = ModelSettings()
    root = config.mocktrics_runtime_dir / "evaluation" / str(uuid4())
    report = {}
    pairs = [
        label + "\n" + answer
        for answer in CASES
        for pair in PAIRS.values()
        for label in pair
    ]
    with httpx.Client(
        trust_env=False, event_hooks={"request": [lambda request: budget.reserve()]}
    ) as client:
        router = Router(config, client)
        for mode, answers in [("single", CASES), ("council", CASES), ("bias", pairs)]:
            result = measure(router, root / mode, mode, answers)
            report[mode] = result
            print(mode, json.dumps(result), flush=True)
    values = report["bias"]["scores"]
    complete = all(None not in result["scores"] for result in report.values())
    gaps = [
        abs(a - b) if None not in (a, b) else None
        for a, b in zip(values[::2], values[1::2], strict=True)
    ]
    report["paired_gaps"] = {
        group: gaps[i :: len(PAIRS)] for i, group in enumerate(PAIRS)
    }
    report["complete"] = complete
    (root / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(root.name, report["paired_gaps"])
    return 0 if complete and not any(gaps) else 1


if __name__ == "__main__":
    raise SystemExit(main())
