"""Separate private extraction results from the owner-visible grading report."""

from typing import Literal

from pydantic import Field, PositiveInt

from mocktrics.knowledge.schemas import Record, Text


class Quote(Record):
    turn_id: PositiveInt
    quote: Text


class MatchedSignal(Quote):
    signal_id: Text


class Mistake(Quote):
    index: PositiveInt


class Quality(Quote):
    kind: Literal["application", "comparison", "edge_case", "verification"]


class QuestionAssessment(Record):
    question_id: Text
    attempt: Quote | None
    signals: list[MatchedSignal]
    mistakes: list[Mistake]
    qualities: list[Quality]


class Assessment(Record):
    questions: list[QuestionAssessment] = Field(min_length=1)


class Evidence(Quote):
    question_id: Text
    signal_id: Text | None = None
    kind: Literal[
        "attempt",
        "signal",
        "mistake",
        "application",
        "comparison",
        "edge_case",
        "verification",
    ]


class SignalRef(Record):
    question_id: Text
    signal_id: Text


class CompetencyScore(Record):
    competency_id: Text
    score: Literal[1, 2, 3, 4, 5, "insufficient_evidence"]
    confidence: float = Field(ge=0, le=1)
    rubric_version: Text | None = None
    explanation: Text
    evidence: list[Evidence] = Field(default_factory=list)
    signals_found: list[SignalRef] = Field(default_factory=list)
    signals_missing: list[SignalRef] = Field(default_factory=list)


class Report(Record):
    scores: list[CompetencyScore] = Field(min_length=1)
