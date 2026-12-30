"""Grade the complete masked transcript without loading candidate profiles or code."""

import re
from collections.abc import Callable

from mocktrics.core.privacy import redact_pii
from mocktrics.integrations.router import InvalidOutput
from mocktrics.interview.guard import unsafe
from mocktrics.interview.models import Turn
from mocktrics.planning import InterviewPlan, Section

from .models import Assessment, CompetencyScore, Report
from .scoring import insufficient, score
from .validation import (
    EvidenceMismatch,
    InvalidEvidence,
    InvalidRubric,
    checked_pair,
    validate,
)


def eligible_answers(
    section: Section, transcript: list[Turn], *, trusted_gold: bool = False
) -> dict[str, dict[int, str]]:
    allowed = {q.question_id for q in section.questions}
    answers = {}
    for turn in transcript:
        if (
            turn.competency_id != section.competency_id
            or turn.question_id not in allowed
        ):
            continue
        if (
            turn.guard not in {"clean", "short"}
            or not turn.answer
            or (not trusted_gold and unsafe(turn.answer))
        ):
            continue
        # Keep only original substrings so every citation can be checked verbatim.
        masked = redact_pii(turn.answer).text
        if not re.search(r"\w", re.sub(r"\[[A-Z_]+\]", "", masked)):
            continue
        answers.setdefault(turn.question_id, {})[turn.turn] = masked
    return answers


def _context(plan, section, answers, lookup):
    keys = {}
    rubric = None
    questions = []
    for question in section.questions:
        qid = question.question_id
        if qid not in answers:
            continue
        current, key = checked_pair(lookup(qid), plan.role, section.competency_id, qid)
        if rubric is not None and rubric != current:
            raise InvalidRubric
        rubric = current
        keys[qid] = key
        questions.append(
            {
                "question_id": qid,
                "text": question.text,
                "answers": answers[qid],
                "signals": [s.model_dump() for s in key.expected_signals],
                "mistakes": key.common_mistakes,
            }
        )
    return (
        rubric,
        keys,
        {"questions": questions, "criteria": [s.signal_criteria for s in rubric.scale]},
    )


def _grade_section(
    plan, section, transcript, lookup, extract, *, trusted_gold
) -> CompetencyScore:
    answers = eligible_answers(section, transcript, trusted_gold=trusted_gold)
    if not answers:
        return insufficient(section.competency_id)
    rubric, keys, data = _context(plan, section, answers, lookup)
    originals = {t.turn: t.answer for t in transcript}
    for attempt in range(2):
        try:
            result = extract(data)
            validate(result, keys, answers, originals)
            return score(section, rubric, keys, result)
        except (InvalidOutput, InvalidEvidence) as error:
            if attempt:
                raise InvalidEvidence from error
            data["repair"] = (
                str(error)
                if isinstance(error, EvidenceMismatch)
                else "Return the complete assessment as JSON with all required fields and valid types."
            )


def grade(
    plan: InterviewPlan,
    transcript: list[Turn],
    lookup: Callable[[str], dict],
    extract: Callable[[dict], Assessment],
    *,
    trusted_gold: bool = False,
) -> Report:
    if any(t.turn != i for i, t in enumerate(transcript, 1)):
        raise InvalidEvidence
    scores = [
        _grade_section(plan, s, transcript, lookup, extract, trusted_gold=trusted_gold)
        for s in plan.sections
    ]
    scores.extend(insufficient(key) for key in plan.uncovered_competencies)
    return Report(scores=scores)
