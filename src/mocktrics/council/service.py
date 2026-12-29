"""Run isolated grading workers, join the whole first round, then reopen disputes once."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from time import perf_counter
from uuid import UUID, uuid4

from pydantic import ValidationError

from mocktrics.grading.models import CompetencyScore
from mocktrics.grading.service import eligible_answers
from mocktrics.grading.validation import InvalidEvidence, InvalidRubric
from mocktrics.integrations.router import ModelError
from mocktrics.interview.models import Turn
from mocktrics.planning import InterviewPlan, Section

from .models import GRADERS, Consensus, CouncilReport, Exchange, Grader
from .moderator import DISAGREEMENT, agreement, contested, numeric, summarize


class CouncilUnavailable(RuntimeError):
    pass


@dataclass
class Invocation:
    run_id: UUID = field(default_factory=uuid4)
    costs: list[float | None] = field(default_factory=list)


Evaluator = Callable[
    [Grader, InterviewPlan, list[Turn], CompetencyScore | None, Invocation],
    CompetencyScore,
]


def _validate(
    result: CompetencyScore, section: Section, turns: list[Turn]
) -> CompetencyScore:
    if not isinstance(result, CompetencyScore):
        raise InvalidEvidence
    result = CompetencyScore.model_validate(result.model_dump())
    if result.competency_id != section.competency_id:
        raise InvalidEvidence
    if result.score == "insufficient_evidence":
        if result.evidence or result.confidence or result.signals_found:
            raise InvalidEvidence
        return result
    if not result.rubric_version or not result.evidence or not result.confidence:
        raise InvalidEvidence
    attempts = {ref.question_id for ref in result.evidence if ref.kind == "attempt"}
    if result.confidence != len(attempts) / len(section.questions):
        raise InvalidEvidence
    questions = {q.question_id for q in section.questions}
    for ref in result.evidence:
        if ref.turn_id > len(turns) or ref.question_id not in questions:
            raise InvalidEvidence
        turn = turns[ref.turn_id - 1]
        if (
            turn.turn != ref.turn_id
            or turn.competency_id != section.competency_id
            or turn.question_id != ref.question_id
            or turn.guard not in {"clean", "short"}
            or ref.quote not in (turn.answer or "")
        ):
            raise InvalidEvidence
    return result


def _ask(role, plan, section, turns, evaluate, previous=None):
    call = Invocation()
    started = perf_counter()
    result = error = None
    try:
        scoped = plan.model_copy(
            update={
                "sections": [section.model_copy(deep=True)],
                "uncovered_competencies": [],
                "warnings": [],
            }
        )
        prior = previous.result.model_copy(deep=True) if previous else None
        raw = evaluate(
            role, scoped, [t.model_copy(deep=True) for t in turns], prior, call
        )
        result = _validate(raw, section, turns)
        if previous and result.rubric_version != previous.result.rubric_version:
            raise InvalidEvidence
    except (InvalidEvidence, ValidationError):
        result, error = None, "invalid_output"
    except (ModelError, InvalidRubric, LookupError, OSError):
        error = "unavailable"
    return Exchange(
        run_id=str(call.run_id),
        grader=role,
        competency_id=section.competency_id,
        phase="justification" if previous else "initial",
        previous_run_id=previous.run_id if previous else None,
        result=result,
        error=error,
        elapsed_ms=round((perf_counter() - started) * 1000),
        model_calls=len(call.costs),
        cost_usd=None if None in call.costs else sum(call.costs),
    )


def _round(pool, plan, turns, evaluate, initial=None, *, trusted_gold=False):
    jobs = {}
    for section in plan.sections:
        key = section.competency_id
        if initial is None:
            if not eligible_answers(section, turns, trusted_gold=trusted_gold):
                continue
            roster = [(role, None) for role in GRADERS]
        elif key in initial and contested(initial[key]):
            roster = [(e.grader, e) for e in numeric(initial[key])]
        else:
            continue
        jobs[key] = [
            pool.submit(_ask, role, plan, section, turns, evaluate, prior)
            for role, prior in roster
        ]
    return {key: [future.result() for future in group] for key, group in jobs.items()}


def _without_evidence(key: str) -> Consensus:
    return Consensus(
        competency_id=key,
        score="insufficient_evidence",
        initial_spread=None,
        final_spread=None,
        votes=[],
        reason="insufficient_evidence",
        needs_human_review=False,
    )


def convene(
    plan: InterviewPlan,
    turns: list[Turn],
    evaluate: Evaluator,
    *,
    trusted_gold: bool = False,
) -> CouncilReport:
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=len(GRADERS)) as pool:
        first = _round(pool, plan, turns, evaluate, trusted_gold=trusted_gold)
        if first and all(e.error for group in first.values() for e in group):
            raise CouncilUnavailable
        second = _round(pool, plan, turns, evaluate, first)
    trace = [e for phase in (first, second) for group in phase.values() for e in group]
    keys = [s.competency_id for s in plan.sections] + plan.uncovered_competencies
    scores = [
        summarize(first[key], second.get(key, []))
        if key in first
        else _without_evidence(key)
        for key in keys
    ]
    complete = [s for s in scores if len(s.votes) == len(GRADERS)]
    costs = [e.cost_usd for e in trace]
    return CouncilReport(
        scores=scores,
        trace=trace,
        initial_agreement_rate=agreement(list(first.values())),
        agreement_rate=sum(s.final_spread < DISAGREEMENT for s in complete)
        / len(complete)
        if complete
        else None,
        cost_usd=None if None in costs else sum(costs),
        elapsed_ms=round((perf_counter() - started) * 1000),
    )
