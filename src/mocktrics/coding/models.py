"""Coding evidence stored in the same checkpoint as the text interview."""

from typing import Literal

from pydantic import Field

from mocktrics.knowledge.schemas import Record, Text

from .sandbox import Results

Aspect = Literal["complexity", "edge_case", "improvement"]
EXPLANATION_ASPECTS: tuple[Aspect, ...] = ("complexity", "edge_case", "improvement")


class Explanation(Record):
    line: int
    prompt: Text
    aspect: Aspect | None = None
    excerpt: str | None = None
    answer: str | None = None


class ExplanationReview(Record):
    index: int
    line: int
    aspect: Aspect
    verdict: Literal["strong", "partial", "weak", "missing"]
    feedback: Text


class CodingEvaluation(Record):
    status: Literal["graded", "sandbox_unavailable"]
    task_id: Text
    task_title: Text
    language: Literal["python", "javascript"]
    public: Results
    hidden: Results | None = None
    hidden_total: int | None = None
    runtime_ms: int
    code_quality_summary: Text
    code_strengths: list[Text] = Field(default_factory=list)
    code_improvements: list[Text] = Field(default_factory=list)
    complexity_note: Text
    explanations: list[ExplanationReview] = Field(default_factory=list)
    system_error_message: str | None = None
    skill_name: Text = "coding-assessment"
    graded_at: float


class Submission(Record):
    code: str
    submitted_at: float
    public: Results
    hidden: Results | None = None
    questions: list[Explanation]
    explain_blocked_attempts: int = 0
    evaluation: CodingEvaluation | None = None


class Assessment(Record):
    task_id: Text
    started_at: float
    submission: Submission | None = None

    @property
    def pending(self) -> Explanation | None:
        if self.submission is None:
            return None
        return next((q for q in self.submission.questions if q.answer is None), None)

    @property
    def active(self) -> bool:
        if self.submission is None:
            return True
        return (
            self.pending is not None
            or len(self.submission.questions) < len(EXPLANATION_ASPECTS)
        )
