"""Build a read-only assessment from verified scores and redacted interview turns."""

from statistics import mean
from typing import Literal

from pydantic import BaseModel

from mocktrics.grading.models import CompetencyScore
from mocktrics.interview.models import InterviewState

Level = Literal["strong", "moderate", "weak", "insufficient"]
Decision = Literal["advance", "reject", "hold"]
Source = Literal["single", "council"]


class Score(BaseModel):
    competency: str
    score: float | None
    turns: list[int]
    rubrics: list[str]
    review: bool


class InterviewReport(BaseModel):
    source: Source
    model_version: str
    scores: list[Score]
    recommend_level: Level
    flags: list[str]
    strengths: list[str]
    clarification: list[str]
    next_questions: dict[str, str]


def recommend(scores: list[float | None]) -> Level:
    values = [s for s in scores if s is not None]
    if not values or len(values) != len(scores):
        return "insufficient"
    average = mean(values)
    if average >= 4:
        return "strong"
    return "weak" if average <= 2 else "moderate"


def disagreed(level: Level, choice: Decision) -> bool:
    # Compare only after a human submits a choice. No default decision is exposed.
    aligned = {
        "advance": {"strong"},
        "reject": {"weak"},
        "hold": {"moderate", "insufficient"},
    }
    return level not in aligned[choice]


def _score(
    state: InterviewState,
    key: str,
    value: float | str,
    votes: list[CompetencyScore],
    review: bool,
) -> Score:
    turns = {t.turn: t for t in state.transcript}
    refs = set()
    for vote in votes:
        if vote.competency_id != key or (
            isinstance(vote.score, int) and not vote.evidence
        ):
            raise ValueError("Missing evidence")
        for item in vote.evidence:
            turn = turns.get(item.turn_id)
            if (
                not turn
                or turn.competency_id != key
                or turn.question_id != item.question_id
                or item.quote not in (turn.answer or "")
            ):
                raise ValueError("Unverified evidence")
            refs.add(item.turn_id)
    score = None if isinstance(value, str) else value
    if score is not None and not refs:
        raise ValueError("Unsupported score")
    return Score(
        competency=key,
        score=score,
        turns=sorted(refs),
        rubrics=sorted({v.rubric_version for v in votes if v.rubric_version}),
        review=review or score is None,
    )


def _scores(state: InterviewState) -> list[Score]:
    if state.council:
        results = {e.run_id: e.result for e in state.council.trace if e.result}
        return [
            _score(
                state,
                c.competency_id,
                c.score,
                [results[k] for k in c.votes],
                c.needs_human_review,
            )
            for c in state.council.scores
        ]
    if state.grading:
        return [
            _score(state, s.competency_id, s.score, [s], False)
            for s in state.grading.scores
        ]
    raise ValueError("Missing assessment")


def compose(state: InterviewState, model: str) -> InterviewReport:
    rows = _scores(state)
    expected = [
        s.competency_id for s in state.plan.sections
    ] + state.plan.uncovered_competencies
    if not state.ended or sorted(r.competency for r in rows) != sorted(expected):
        raise ValueError("Incomplete assessment")
    strengths = [r.competency for r in rows if not r.review and (r.score or 0) >= 4]
    gaps = [r.competency for r in rows if r.competency not in strengths]
    flags = []
    if any(r.review for r in rows):
        flags.append("needs_human_review")
    if state.injection_detected or any(
        t.guard == "injection" for t in state.transcript
    ):
        flags.append("injection_attempt")
    return InterviewReport(
        source="council" if state.council else "single",
        model_version=model,
        scores=rows,
        recommend_level=recommend([r.score for r in rows]),
        flags=flags,
        strengths=strengths,
        clarification=gaps,
        next_questions={
            k: f"Bạn đã áp dụng {k} và kiểm tra kết quả như thế nào?" for k in gaps
        },
    )
