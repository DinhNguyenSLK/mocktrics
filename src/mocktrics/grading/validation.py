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


class EvidenceMismatch(InvalidEvidence):
    """Only fixed validation instructions may be returned to the extractor."""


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


def _check_signals(item: QuestionAssessment, key: QuestionKey) -> None:
    allowed = {signal.id for signal in key.expected_signals}
    seen = set()
    for ref in item.signals:
        if ref.signal_id not in allowed:
            raise EvidenceMismatch("Unknown signal ID. Use only the supplied IDs.")
        # Separate excerpts can support one signal. Scoring counts its ID once.
        citation = (ref.signal_id, ref.turn_id, ref.quote)
        if citation in seen:
            raise EvidenceMismatch(
                "Repeated signal ID and quote. Remove duplicate citations."
            )
        seen.add(citation)


def _check_question(
    item: QuestionAssessment,
    key: QuestionKey,
    answers: dict[int, str],
    originals: dict[int, str | None],
) -> None:
    claims = [*item.signals, *item.mistakes, *item.qualities]
    if item.attempt is None:
        if claims:
            raise EvidenceMismatch(
                "Return an attempt for any answer with claims, or clear all claims."
            )
        return
    _check_signals(item, key)
    indices = [m.index for m in item.mistakes]
    if any(i > len(key.common_mistakes) for i in indices):
        raise EvidenceMismatch("Use only one-based indices from the supplied mistakes.")
    if len(set(indices)) != len(indices):
        raise EvidenceMismatch("Use each mistake index at most once per question.")
    if len({q.kind for q in item.qualities}) != len(item.qualities):
        raise EvidenceMismatch("Use each quality kind at most once per question.")
    for ref in [item.attempt, *claims]:
        if ref.turn_id not in answers:
            raise EvidenceMismatch(
                "Use only a turn ID from this question's numbered answers."
            )
        fragments = re.split(r"\[[A-Z_]+\]", answers[ref.turn_id])
        if not any(ref.quote in fragment for fragment in fragments):
            raise EvidenceMismatch(
                "Copy short contiguous excerpts from the specified answer turn. "
                "Preserve case, accents, punctuation and spacing. Do not join excerpts or use ellipses."
            )
        if ref.quote not in (originals.get(ref.turn_id) or "") or not re.search(
            r"\w", ref.quote
        ):
            raise EvidenceMismatch(
                "Use meaningful literal excerpts without redaction markers."
            )


def validate(
    assessment: Assessment,
    keys: dict[str, QuestionKey],
    answers: dict[str, dict[int, str]],
    originals: dict[int, str | None],
) -> None:
    ids = [q.question_id for q in assessment.questions]
    if len(ids) != len(keys) or set(ids) != set(keys):
        raise EvidenceMismatch("Return every supplied question ID exactly once.")
    for item in assessment.questions:
        _check_question(
            item, keys[item.question_id], answers[item.question_id], originals
        )
