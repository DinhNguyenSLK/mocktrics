"""Public coordination records. No raw provider responses or private criteria."""

from typing import Annotated, Literal, get_args

from pydantic import Field

from mocktrics.grading.models import CompetencyScore
from mocktrics.knowledge.schemas import Record, Text

Grader = Literal["technical", "behavioral", "critical"]
GRADERS = get_args(Grader)


class Exchange(Record):
    run_id: Text
    grader: Grader
    competency_id: Text
    phase: Literal["initial", "justification"]
    previous_run_id: Text | None = None
    result: CompetencyScore | None = None
    error: Literal["invalid_output", "unavailable"] | None = None
    elapsed_ms: int = Field(ge=0)
    model_calls: int = Field(ge=0, default=0)
    cost_usd: float | None = None


class Consensus(Record):
    competency_id: Text
    score: (
        Annotated[float, Field(ge=1, le=5)]
        | Literal["insufficient_evidence", "unavailable"]
    )
    initial_spread: int | None
    final_spread: int | None
    votes: list[Text]
    needs_human_review: bool
    reason: Literal[
        "agreement",
        "resolved",
        "disagreement",
        "partial",
        "insufficient_evidence",
        "unavailable",
        "revision_failed",
    ]


class CouncilReport(Record):
    scores: list[Consensus]
    trace: list[Exchange]
    elapsed_ms: int
    agreement_rate: float | None
    initial_agreement_rate: float | None
    cost_usd: float | None
