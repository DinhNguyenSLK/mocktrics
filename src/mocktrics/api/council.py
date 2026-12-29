"""Coordinate private graders only for the owner of an ended interview."""

from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException

from mocktrics.core.trace import Run
from mocktrics.council.models import CouncilReport, Grader
from mocktrics.council.service import CouncilUnavailable, Invocation, convene
from mocktrics.grading.models import CompetencyScore
from mocktrics.integrations.router import ModelError
from mocktrics.interview.engine import expire
from mocktrics.interview.models import Turn
from mocktrics.planning import InterviewPlan

from . import coding, grading, interviews, practice
from .accounts import User

router = APIRouter(prefix="/interviews/{key}/council")
PERSPECTIVES = {
    "technical": "Technical grader. Check correctness and technical depth against each signal.",
    "behavioral": "Behavioral grader. Check concrete actions and outcomes. Ignore tone and style.",
    "critical": "Critical grader. Check unsupported claims and contradictions without presuming mistakes.",
}


@dataclass(frozen=True)
class CouncilRun(Run):
    costs: list[float | None] = field(default_factory=list)

    def record(self, action, status, started, **kwargs):
        if action == "model":
            self.costs.append(kwargs.get("cost_usd"))
        super().record(action, status, started, **kwargs)


def make_grader(key: UUID, directory: Path, revision: int | None = None):
    def evaluate(
        role: Grader,
        plan: InterviewPlan,
        turns: list[Turn],
        prior: CompetencyScore | None,
        call: Invocation,
    ) -> CompetencyScore:
        run = CouncilRun(directory, key, call.run_id, call.costs)
        perspective = PERSPECTIVES[role]
        if prior:
            perspective += " Recheck your own disputed assessment once. Support or revise each claim using verbatim evidence."
        try:
            report = grading.evaluate(
                plan,
                turns,
                run,
                perspective=perspective,
                prior=prior,
                revision=revision,
            )
        except psycopg.Error:
            raise ModelError("Grading data unavailable") from None
        return report.scores[0]

    return evaluate


@router.get("")
def read_council(key: UUID, user: User) -> CouncilReport | practice.Feedback:
    with interviews.interview_store() as store:
        state = store.read(key, user.id, interviews.time())
        if state.council is None:
            raise HTTPException(404, "Chưa có báo cáo hội đồng.")
        return practice.feedback(state) if state.bank_revision else state.council


@router.post("")
def create_council(key: UUID, user: User) -> CouncilReport | practice.Feedback:
    with interviews.interview_store() as store:
        state = store.read(key, user.id, interviews.time())
        needs_coding_eval = bool(
            state.coding
            and state.coding.submission
            and (
                state.coding.submission.evaluation is None
                or state.coding.submission.evaluation.status != "graded"
            )
        )
        if state.council and not needs_coding_eval:
            return practice.feedback(state) if state.bank_revision else state.council
        with grading.reserve(key):
            state = store.read(key, user.id, interviews.time())
            if state.council and not (
                state.coding
                and state.coding.submission
                and (
                    state.coding.submission.evaluation is None
                    or state.coding.submission.evaluation.status != "graded"
                )
            ):
                return (
                    practice.feedback(state) if state.bank_revision else state.council
                )
            if expire(state, interviews.time()):
                store.update(key, user.id, state, interviews.time())
            if not state.ended:
                raise HTTPException(409, "Chỉ chấm hội đồng khi phiên đã kết thúc.")
            if state.council is None:
                try:
                    state.council = convene(
                        state.plan,
                        state.transcript,
                        make_grader(key, store.path.parent, state.bank_revision),
                    )
                except CouncilUnavailable:
                    raise HTTPException(
                        503, "Hội đồng chưa thể chấm. Vui lòng thử lại."
                    ) from None
                if state.bank_revision:
                    practice.finalize_coaching(
                        key, user.id, state, store.path.parent, source="council"
                    )
            if (
                state.coding
                and state.coding.submission
                and (
                    state.coding.submission.evaluation is None
                    or state.coding.submission.evaluation.status != "graded"
                )
            ):
                coding.evaluate_session_coding(key, state, store.path.parent)
            store.update(key, user.id, state, interviews.time())
            return practice.feedback(state) if state.bank_revision else state.council
