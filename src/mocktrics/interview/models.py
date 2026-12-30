"""Durable session state, live chat timeline, and public turn records."""

from typing import Literal

from pydantic import Field

from mocktrics.coaching.models import CoachingFeedback
from mocktrics.coding.models import Assessment
from mocktrics.council.models import CouncilReport
from mocktrics.grading.models import Report
from mocktrics.knowledge.schemas import Difficulty, Record, Text
from mocktrics.planning import InterviewPlan, PlannedQuestion

Guard = Literal[
    "clean", "short", "empty", "off_topic", "unknown", "injection", "timeout"
]
Status = Literal["active", "paused", "expired", "ended"]
Phase = Literal["intro", "interview", "coding", "wrap_up_offer", "ended"]
AnswerKind = Literal[
    "answer", "clarification_request", "off_topic", "too_short", "skip", "dont_know"
]
ChatRole = Literal["assistant", "user"]
ChatKind = Literal[
    "greeting",
    "question",
    "follow_up",
    "clarify",
    "answer",
    "blocked",
    "coding_invite",
    "coding_result",
    "coding_explain_prompt",
    "coding_explain_answer",
    "wrap_up_offer",
    "recovery_start",
    "system_notice",
    "end",
]
CodingCardStatus = Literal["pending", "active", "submitted", "completed"]


class ChatMessage(Record):
    id: str
    role: ChatRole
    kind: ChatKind
    text: str
    at: float
    referenced_answer_span: str | None = None
    coding_task_title: str | None = None
    coding_language: str | None = None
    coding_status: CodingCardStatus | None = None


class ProfileEvidenceItem(Record):
    competency_id: Text
    quote: Text
    strength: Literal["weak", "moderate", "strong"]


class ProfileContext(Record):
    cv_text: str = ""
    jd_text: str = ""
    jd_quotes: dict[str, str] = Field(default_factory=dict)
    cv_evidence: list[ProfileEvidenceItem] = Field(default_factory=list)
    gaps_to_probe: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)


class TurnDecision(Record):
    action: Literal[
        "start", "follow_up", "clarify", "next_question", "next_section", "end"
    ]
    reason: Text
    utterance: Text
    referenced_answer_span: Text | None = None
    answer_kind: AnswerKind | None = None
    blocked: bool = False


class Turn(Record):
    turn: int
    at: float
    competency_id: Text
    question_id: Text
    prompt: Text
    answer: str | None
    guard: Guard
    decision: TurnDecision


class SectionProgress(Record):
    question_index: int = 0
    follow_ups: int = 0
    elapsed_seconds: float = 0.0
    completed: bool = False
    timed_out: bool = False
    pending_decision: TurnDecision | None = None


class InterviewState(Record):
    bank_revision: int | None = None
    personalized: bool = False
    interview_round: str = "full_loop"
    max_follow_ups: int = 2
    hint_threshold: int = 1
    coding_enabled: bool = True
    coding_difficulty: Difficulty | None = None
    phase: Phase = "interview"
    intro_turns: int = 0
    chat_turn: int | None = None
    blocked_attempts: int = 0
    injection_detected: bool = False
    recovery_offered: bool = False
    recovery_used: bool = False
    profile_context: ProfileContext | None = None
    chat: list[ChatMessage] = Field(default_factory=list)
    council: CouncilReport | None = None
    grading: Report | None = None
    coaching: CoachingFeedback | None = None
    single_coaching: CoachingFeedback | None = None
    coding: Assessment | None = None
    plan: InterviewPlan
    consent_at: float
    section_started_at: float
    section_index: int = 0
    question_index: int = 0
    follow_ups: int = 0
    section_progress: list[SectionProgress] = Field(default_factory=list)
    decision: TurnDecision
    transcript: list[Turn] = Field(default_factory=list)
    version: int = Field(default=0, exclude=True)
    retention_until: float | None = Field(default=None, exclude=True)
    paused_at: float | None = None
    resume_until: float | None = None
    paused_seconds: float = 0

    def ensure_progress(self) -> list[SectionProgress]:
        if len(self.section_progress) == len(self.plan.sections):
            return self.section_progress
        items: list[SectionProgress] = []
        for idx in range(len(self.plan.sections)):
            if self.ended or idx < self.section_index:
                items.append(SectionProgress(completed=True))
            elif idx == self.section_index:
                items.append(
                    SectionProgress(
                        question_index=self.question_index,
                        follow_ups=self.follow_ups,
                    )
                )
            else:
                items.append(SectionProgress())
        self.section_progress = items
        return self.section_progress

    def next_input_turn(self) -> int:
        base = self.chat_turn if self.chat_turn is not None else len(self.transcript)
        return base + 1

    def bump_input_turn(self) -> int:
        current = self.next_input_turn()
        self.chat_turn = current
        return current

    def append_chat(
        self,
        role: ChatRole,
        kind: ChatKind,
        text: str,
        at: float,
        *,
        referenced_answer_span: str | None = None,
        coding_task_title: str | None = None,
        coding_language: str | None = None,
        coding_status: CodingCardStatus | None = None,
    ) -> ChatMessage:
        msg = ChatMessage(
            id=f"msg-{len(self.chat) + 1}",
            role=role,
            kind=kind,
            text=text,
            at=at,
            referenced_answer_span=referenced_answer_span,
            coding_task_title=coding_task_title,
            coding_language=coding_language,
            coding_status=coding_status,
        )
        self.chat.append(msg)
        return msg

    def set_coding_card_status(
        self,
        status: CodingCardStatus,
        *,
        task_title: str | None = None,
        language: str | None = None,
    ) -> None:
        for msg in reversed(self.chat):
            if msg.kind == "coding_invite":
                msg.coding_status = status
                if task_title is not None:
                    msg.coding_task_title = task_title
                if language is not None:
                    msg.coding_language = language
                return

    def status(self, now: float) -> Status:
        if self.ended:
            return "ended"
        if self.resume_until is not None:
            return "expired" if now >= self.resume_until else "paused"
        return "active"

    @property
    def question(self) -> PlannedQuestion:
        return self.plan.sections[self.section_index].questions[self.question_index]

    @property
    def deadline(self) -> float:
        return self.consent_at + self.plan.duration_min * 60 + self.paused_seconds

    @property
    def coding_active(self) -> bool:
        return self.coding is not None and self.coding.active

    @property
    def coding_completed(self) -> bool:
        return self.coding is not None and not self.coding.active

    @property
    def all_oral_completed(self) -> bool:
        return bool(self.section_progress) and all(
            item.completed for item in self.section_progress
        )

    @property
    def coding_pending(self) -> bool:
        return (
            not self.ended
            and self.phase == "coding"
            and self.coding_enabled
            and self.plan.coding_budget_min > 0
            and not self.coding_completed
            and not self.coding_active
        )

    @property
    def section_deadline(self) -> float:
        if (
            self.phase in {"intro", "coding", "wrap_up_offer", "ended"}
            or self.coding_active
            or self.all_oral_completed
            or self.recovery_used
        ):
            return self.deadline
        section = self.plan.sections[self.section_index]
        used = (
            self.section_progress[self.section_index].elapsed_seconds
            if len(self.section_progress) == len(self.plan.sections)
            else 0.0
        )
        remaining_budget = max(0.0, section.time_budget_min * 60 - used)
        return min(self.deadline, self.section_started_at + remaining_budget)

    def section_remaining(self, index: int, now: float) -> float:
        if self.status(now) in {"expired", "ended"}:
            return 0.0
        frozen = self.paused_at if self.paused_at is not None else now
        global_left = max(0.0, self.deadline - frozen)
        section = self.plan.sections[index]
        has_progress = len(self.section_progress) == len(self.plan.sections)
        if has_progress:
            progress = self.section_progress[index]
            if progress.completed:
                return 0.0
            if (
                index == self.section_index
                and self.phase == "interview"
                and not self.coding_active
                and not self.all_oral_completed
            ):
                return max(0.0, self.section_deadline - frozen)
            return min(
                global_left,
                max(0.0, section.time_budget_min * 60 - progress.elapsed_seconds),
            )
        if index < self.section_index:
            return 0.0
        if index == self.section_index and not self.coding_active:
            return max(0.0, self.section_deadline - frozen)
        return min(global_left, float(section.time_budget_min * 60))

    @property
    def ended(self) -> bool:
        return self.phase == "ended" or self.decision.action == "end"
