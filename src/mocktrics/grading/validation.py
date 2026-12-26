"""Validate private joins and every citation before computing a score."""

import re
from typing import Literal

from mocktrics.knowledge.schemas import (
    GradingPolicy,
    QuestionKey,
    Record,
    Role,
    Score,
    Text,
)

from .models import Assessment, QuestionAssessment


class InvalidEvidence(ValueError):
    pass


class InvalidRubric(ValueError):
    pass


class Criteria(Record):
    rubric_id: Text
    rubric_version: Text
    role: Role
    competency_id: Text
    access_scope: Literal["rubric:read"]
    grading_policy: GradingPolicy
    scale: list[Score]

    @property
    def two_thirds(self) -> bool:
        return any("2/3" in rule for rule in self.grading_policy.rules)


def checked_pair(
    payload: dict, role: Role, competency: str, question_id: str
) -> tuple[Criteria, QuestionKey]:
    try:
        raw = payload["rubric"]
        rubric = Criteria.model_validate({k: raw[k] for k in Criteria.model_fields})
        key = QuestionKey.model_validate(payload["key"])
    except (KeyError, TypeError, ValueError):
        raise InvalidRubric from None
    if (rubric.role, rubric.competency_id, key.question_id) != (
        role,
        competency,
        question_id,
    ):
        raise InvalidRubric
    if (key.rubric_id, key.rubric_version) != (rubric.rubric_id, rubric.rubric_version):
        raise InvalidRubric
    if [item.score for item in rubric.scale] != list(range(1, 6)):
        raise InvalidRubric
    if rubric.grading_policy.common_mistake_cap > 5 or rubric.rubric_version != "v1.0":
        raise InvalidRubric
    # Only the legacy scale uses half coverage at level 2 and full coverage at 3.
    if not rubric.two_thirds and not (
        "50%" in rubric.scale[1].signal_criteria.get("core_coverage", "")
        and "100%" in rubric.scale[2].signal_criteria.get("core_coverage", "")
    ):
        raise InvalidRubric
    if len({s.id for s in key.expected_signals}) != len(key.expected_signals):
        raise InvalidRubric
    if not any(s.weight == "core" for s in key.expected_signals):
        raise InvalidRubric
    return rubric, key


def _unique(values: list, allowed: set) -> None:
    if len(set(values)) != len(values) or not set(values) <= allowed:
        raise InvalidEvidence


def _check_question(
    item: QuestionAssessment,
    key: QuestionKey,
    answers: dict[int, str],
    originals: dict[int, str | None],
) -> None:
    claims = [*item.signals, *item.mistakes, *item.qualities]
    if item.attempt is None:
        if claims:
            raise InvalidEvidence
        return
    _unique([s.signal_id for s in item.signals], {s.id for s in key.expected_signals})
    _unique(
        [m.index for m in item.mistakes], set(range(1, len(key.common_mistakes) + 1))
    )
    if len({q.kind for q in item.qualities}) != len(item.qualities):
        raise InvalidEvidence
    for ref in [item.attempt, *claims]:
        fragments = re.split(r"\[[A-Z_]+\]", answers.get(ref.turn_id, ""))
        if not any(ref.quote in fragment for fragment in fragments):
            raise InvalidEvidence
        if ref.quote not in (originals.get(ref.turn_id) or "") or not re.search(
            r"\w", ref.quote
        ):
            raise InvalidEvidence


def validate(
    assessment: Assessment,
    keys: dict[str, QuestionKey],
    answers: dict[str, dict[int, str]],
    originals: dict[int, str | None],
) -> None:
    ids = [q.question_id for q in assessment.questions]
    if len(ids) != len(keys) or set(ids) != set(keys):
        raise InvalidEvidence
    for item in assessment.questions:
        _check_question(
            item, keys[item.question_id], answers[item.question_id], originals
        )
