"""Run fresh grading trials without sending reference labels to the extractor."""

import json
from pathlib import Path

import httpx

from mocktrics.api.grading import extract_evidence
from mocktrics.config import ModelSettings
from mocktrics.core.trace import Run
from mocktrics.grading.service import grade
from mocktrics.grading.validation import InvalidEvidence, checked_pair
from mocktrics.integrations.router import ModelError, Router
from mocktrics.interview.models import Turn, TurnDecision
from mocktrics.knowledge.public import load_public
from mocktrics.knowledge.validation import load_grading
from mocktrics.planning import InterviewPlan, PlannedQuestion, Section

from .metrics import TRIALS


def prepare(x, questions, lookup):
    q = x["question_id"]
    rubric, _ = checked_pair(lookup(q), x["role"], x["competency_id"], q)
    if (
        rubric.rubric_version != x["rubric_version"]
        or questions[q].competency_id != x["competency_id"]
    ):
        raise ValueError("Incompatible reference")
    question = PlannedQuestion(**{**questions[q].model_dump(), "source": q})
    section = Section(
        competency_id=x["competency_id"],
        weight=1,
        gap_to_probe=False,
        time_budget_min=question.est_minutes,
        questions=[question],
    )
    plan = InterviewPlan(
        role=x["role"],
        level=x["level"],
        duration_min=question.est_minutes,
        sections=[section],
        uncovered_competencies=[],
        warnings=[],
    )
    turn = Turn(
        turn=1,
        at=1.0,
        question_id=q,
        competency_id=x["competency_id"],
        prompt=question.text,
        answer=x["answer_text"],
        guard="clean",
        decision=TurnDecision(action="end", reason="done", utterance="Bye"),
    )

    return plan, turn


def trial(answer_id, number, case, lookup, router):
    plan, turn = case
    run = Run(Path(".runtime/uc05"))
    result = {"id": answer_id, "trial": number, "run_id": str(run.run_id)}

    def extract(data):
        return extract_evidence(router, run, data, "", None)

    try:
        score = grade(plan, [turn], lookup, extract, trusted_gold=True).scores[0]
    except (InvalidEvidence, ModelError) as error:
        return {**result, "error": type(error).__name__}
    valid = sum(
        e.turn_id == turn.turn and e.quote in turn.answer for e in score.evidence
    )
    return {
        **result,
        "score": score.score,
        "quotes": len(score.evidence),
        "valid": valid,
    }


def collect(gold, path):
    base = Path("data/knowledge")
    public = load_public(base)
    rubrics, keys = load_grading(base, public)

    def lookup(q):
        key = keys[q]
        return {"key": key.model_dump(), "rubric": rubrics[key.rubric_id].model_dump()}

    cases = {x["answer_id"]: prepare(x, public.questions, lookup) for x in gold}
    if not cases or len(cases) != len(gold):
        raise ValueError("Expected unique reference IDs")
    settings = ModelSettings()
    with (
        path.open("x", encoding="utf8") as output,
        httpx.Client(trust_env=False) as client,
    ):
        router = Router(settings, client)
        for number in TRIALS:
            for answer_id, case in cases.items():
                result = trial(answer_id, number, case, lookup, router)
                print(json.dumps(result), file=output, flush=True)
