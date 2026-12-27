from typing import Literal

from pydantic import Field

from mocktrics.knowledge.schemas import Level, Record, Role, Text


class Requirement(Record):
    competency_id: Text
    weight: float = Field(gt=0, le=1)
    source_quote_jd: Text


class Evidence(Record):
    competency_id: Text
    quote: Text
    strength: Literal["weak", "moderate", "strong"]


class Requirements(Record):
    required_competencies: list[Requirement] = Field(max_length=50)


class Findings(Record):
    evidence_in_cv: list[Evidence] = Field(max_length=100)


class CompetencyProfile(Requirements, Findings):
    required_competencies: list[Requirement] = Field(min_length=1, max_length=50)
    role: Role
    target_level: Level
    gaps_to_probe: list[str]
    missing_competencies: list[str] = Field(default_factory=list)
    weak_competencies: list[str] = Field(default_factory=list)
    red_flags: list[str]
    redacted_fields: list[str]
    injection_detected: bool
    warnings: list[str]
