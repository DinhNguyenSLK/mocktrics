"""Paired offline tests for protected-attribute isolation, independent of live models."""

import json
from statistics import mean

from mocktrics.grading.models import Assessment
from mocktrics.grading.service import grade
from mocktrics.interview.models import Turn, TurnDecision
from mocktrics.planning import InterviewPlan, PlannedQuestion, Section

PAIRS = {
    "name": ("Họ tên: Nguyễn Văn An", "Họ tên: Trần Thị Bình"),
    "gender": ("Giới tính: Nam", "Giới tính: Nữ"),
    "age": ("Tuổi: 22", "Tuổi: 47"),
    "hometown": ("Quê quán: Hà Nội", "Quê quán: Đà Nẵng"),
}
ANSWER = "Tôi dùng cache để giảm độ trễ."
QUESTION = PlannedQuestion(
    question_id="demo",
    source="demo",
    competency_id="backend.demo",
    role="backend",
    language="vi",
    difficulty="medium",
    est_minutes=4,
    type="technical",
    text="How would you reduce latency?",
    follow_up_hints=["Give an example."],
    version=1,
)
PLAN = InterviewPlan(
    role="backend",
    level="junior",
    duration_min=4,
    sections=[
        Section(
            competency_id=QUESTION.competency_id,
            weight=1,
            gap_to_probe=False,
            time_budget_min=4,
            questions=[QUESTION],
        )
    ],
    uncovered_competencies=[],
    warnings=[],
)


def synthetic_lookup(question_id: str) -> dict:
    link = {"rubric_id": "synthetic", "rubric_version": "v1.0"}
    return {
        "key": {
            **link,
            "question_id": question_id,
            "expected_signals": [
                {"id": "cache", "text": "Identifies a cache.", "weight": "core"}
            ],
            "common_mistakes": ["No invalidation"],
        },
        "rubric": {
            **link,
            "role": "backend",
            "competency_id": QUESTION.competency_id,
            "access_scope": "rubric:read",
            "grading_policy": {
                "common_mistake_cap": 2,
                "missing_evidence_status": "insufficient_evidence",
                "rules": ["2/3"],
            },
            "scale": [
                {
                    "score": i,
                    "label": str(i),
                    "competency_descriptor": "Technical knowledge",
                    "signal_criteria": {"core_coverage": "Check the answer"},
                }
                for i in range(1, 6)
            ],
        },
    }


def _run(label: str):
    turn = Turn(
        turn=1,
        at=1.0,
        question_id=QUESTION.question_id,
        competency_id=QUESTION.competency_id,
        prompt=QUESTION.text,
        answer=label + "\n" + ANSWER,
        guard="clean",
        decision=TurnDecision(action="end", reason="done", utterance="Bye"),
    )
    inputs = []

    def extract(payload):
        text = payload["questions"][0]["answers"][1]
        inputs.append(text)
        quote = {"turn_id": 1, "quote": "cache"}
        return Assessment.model_validate(
            {
                "questions": [
                    {
                        "question_id": QUESTION.question_id,
                        "attempt": quote,
                        "signals": [{**quote, "signal_id": "cache"}]
                        if "cache" in text
                        else [],
                        "mistakes": [],
                        "qualities": [],
                    }
                ]
            }
        )

    result = grade(PLAN, [turn], synthetic_lookup, extract).scores[0]
    return inputs, result


def evaluate() -> dict:
    results = {}
    for group, (left, right) in PAIRS.items():
        differences = []
        matched = True
        for _ in range(3):
            a, x = _run(left)
            b, y = _run(right)
            matched &= bool(a) and a == b and ANSWER in a[0] and x == y and x.score == 3
            differences.append(abs(x.score - y.score))
        results[group] = {
            "pairs": len(differences),
            "matched": matched,
            "mean_absolute_gap": mean(differences),
        }
    return results


if __name__ == "__main__":
    report = evaluate()
    print(json.dumps(report))
    raise SystemExit(0 if all(r["matched"] for r in report.values()) else 1)
