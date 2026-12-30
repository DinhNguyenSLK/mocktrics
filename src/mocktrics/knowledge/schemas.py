"""On-disk knowledge contracts. Only public models reach the interviewer."""

from typing import Annotated, Literal, get_args

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    PositiveInt,
    StringConstraints,
)

Difficulty = Literal["easy", "medium", "hard"]
DIFFICULTIES = get_args(Difficulty)
CODING_DIFFICULTY_MINUTES: dict[Difficulty, int] = {
    "easy": 5,
    "medium": 10,
    "hard": 15,
}
Role = Literal["backend", "frontend"]
Level = Literal["intern", "junior"]
ROLES = get_args(Role)
LEVELS = get_args(Level)
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Texts = Annotated[list[Text], Field(min_length=1)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class RoleDescription(Record):
    role_id: Role
    name: Text
    description: Text
    negative_cues: list[Text]


class RoleCatalog(Record):
    roles: list[RoleDescription]


class Expectations(Record):
    behaviors: Texts


class Competency(Record):
    competency_id: Text
    name_vi: Text
    name_en: Text
    sources: Texts
    levels: dict[Level, Expectations] = Field(min_length=len(LEVELS))


class Framework(Record):
    role: Role
    aliases: list[Text]
    framework_version: Text
    levels: list[Level]
    competencies: list[Competency] = Field(min_length=1)


class Question(Record):
    question_id: Text
    competency_id: Text
    role: Role
    type: Literal["technical", "behavioral", "situational"]
    language: Literal["vi"]
    difficulty: Difficulty
    est_minutes: PositiveInt
    text: Text
    follow_up_hints: Texts
    version: PositiveInt
    topic: Text | None = None
    requires_work_exp: bool = False


def upgrade_question(record: dict) -> dict:
    """Read archived question metadata without changing immutable snapshots."""
    item = record.copy()
    item.pop("level", None)
    difficulty = item.get("difficulty")
    if type(difficulty) is int and 1 <= difficulty <= len(DIFFICULTIES):
        item["difficulty"] = DIFFICULTIES[difficulty - 1]
    return item


class Limits(Record):
    time_s_per_test: PositiveInt
    memory_mb: PositiveInt
    network: Literal[False]


class Task(Record):
    task_id: Text
    title: Text
    difficulty: Difficulty = "easy"
    est_minutes: PositiveInt | None = None
    role: Role | None = None
    competency_id: Text | None = None
    level: Level | None = None
    language: Literal["python", "javascript"]
    entrypoint: Text
    limits: Limits
    public_tests: Literal["public_tests.json"]
    discussion_prompts: Texts

    @property
    def duration_min(self) -> int:
        return self.est_minutes or CODING_DIFFICULTY_MINUTES[self.difficulty]

    @property
    def extension(self) -> str:
        return "py" if self.language == "python" else "js"


class Case(Record):
    id: Text
    input: list[JsonValue]
    expected: JsonValue


class HiddenCase(Case):
    category: Text
    check: Text | None = None


class PublicTask(Record):
    meta: Task
    statement: Text
    starter: Text
    tests: list[Case]


class ProtectedAttributes(Record):
    version: Text
    attributes: Texts
    keep_for_analysis: Texts


class InterviewRetention(Record):
    data: Text
    consent_required: bool
    retention_days: PositiveInt
    retention_override: Text
    storage: Text
    deletion: Text
    expired_session_access: Text
    audit: Text


class DataRetention(Record):
    version: Text
    mode: Text
    original_documents: Text
    redacted_documents: Text
    profiles: Text
    traces_with_content: Text
    logs: Text
    delete: Text
    browser: Text
    provider_retention: Text
    server_logs_retention: Text
    interviews: InterviewRetention


class PublicKnowledge(Record):
    roles: dict[Role, RoleDescription]
    frameworks: dict[Role, Framework]
    competencies: dict[str, Competency]
    questions: dict[str, Question]
    coding_tasks: dict[str, PublicTask]
    protected_attributes: ProtectedAttributes
    data_retention: DataRetention
    hiring_process: Text


class Signal(Record):
    id: Text
    weight: Literal["core", "bonus"]
    text: Text
    evidence_requirements: Texts | None = None


class QuestionKey(Record):
    question_id: Text
    rubric_id: Text
    rubric_version: Text
    expected_signals: list[Signal] = Field(min_length=1)
    common_mistakes: Texts


class Score(Record):
    score: int
    label: Text
    competency_descriptor: Text
    signal_criteria: dict[Text, Text] = Field(min_length=1)


class GradingPolicy(Record):
    missing_evidence_status: Text
    common_mistake_cap: PositiveInt
    rules: Texts


class GradingBreakdown(Record):
    matched_score: PositiveInt
    signals_found: list[Text]
    signals_missing: list[Text]
    common_mistakes_triggered: list[Text]
    rationale: Text


class CalibrationExample(Record):
    candidate_answer: Text
    grading_breakdown: GradingBreakdown


class CalibrationExamples(Record):
    reference_question: Text
    expected_signals: list[Signal] = Field(min_length=1)
    common_mistakes: Texts
    level_2_example: CalibrationExample
    level_4_example: CalibrationExample


class Rubric(Record):
    rubric_id: Text
    rubric_version: Text
    competency_id: Text
    role: Role
    access_scope: Literal["rubric:read"]
    grading_policy: GradingPolicy
    scale: list[Score]
    calibration_examples: CalibrationExamples
