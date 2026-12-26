"""Coding evidence stored in the same checkpoint as the text interview."""

from mocktrics.knowledge.schemas import Record, Text

from .sandbox import Results


class Explanation(Record):
    line: int
    prompt: Text
    answer: str | None = None


class Submission(Record):
    code: str
    submitted_at: float
    public: Results
    hidden: Results
    questions: list[Explanation]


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
        return self.submission is None or self.pending is not None
