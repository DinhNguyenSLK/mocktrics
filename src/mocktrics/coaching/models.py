"""Structured models for grounded per-answer coaching and candidate memory."""

from typing import Literal

from pydantic import Field, PositiveInt

from mocktrics.knowledge.schemas import Record, Role, Text


class StrengthItem(Record):
    turn_id: PositiveInt
    quote: Text
    signal_id: Text | None = None
    note: Text


class MissingItem(Record):
    signal_id: Text
    signal_text: Text
    weight: Literal["core", "bonus"]


class StarSample(Record):
    situation: Text
    task: Text
    action: Text
    result: Text


class AnswerFeedback(Record):
    question_id: Text
    competency_id: Text
    question_type: Literal["technical", "behavioral", "situational"]
    question_text: Text
    turns: list[int] = Field(default_factory=list)
    strengths: list[StrengthItem] = Field(default_factory=list)
    missing: list[MissingItem] = Field(default_factory=list)
    sample_answer: Text
    star_sample: StarSample | None = None


class CoachingFeedback(Record):
    answers: list[AnswerFeedback] = Field(default_factory=list)
    improvement_plan: list[Text] = Field(default_factory=list)
    weak_competencies: list[Text] = Field(default_factory=list)


class SessionRecord(Record):
    session_id: Text
    date: Text
    role: Role
    scores: dict[str, float] = Field(default_factory=dict)


class CandidateMemory(Record):
    candidate_id: Text
    target_role: Role
    weak_competencies: list[str] = Field(default_factory=list)
    sessions: list[SessionRecord] = Field(default_factory=list)
    improvement_plan: list[str] = Field(default_factory=list)
    updated_at: float
    retention_until: float
