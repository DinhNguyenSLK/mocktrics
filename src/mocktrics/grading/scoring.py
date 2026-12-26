"""Compute one score from the validated, question-scoped signal ledger."""

from mocktrics.knowledge.schemas import QuestionKey
from mocktrics.planning import Section

from .models import Assessment, CompetencyScore, Evidence, QuestionAssessment, SignalRef
from .validation import Criteria


def insufficient(competency: str, version: str | None = None) -> CompetencyScore:
    return CompetencyScore(
        competency_id=competency,
        score="insufficient_evidence",
        confidence=0.0,
        rubric_version=version,
        explanation="Chưa có câu trả lời phù hợp kèm dẫn chứng để chấm năng lực này.",
    )


def _evidence(item: QuestionAssessment) -> list[Evidence]:
    if not item.attempt:
        return []
    refs = [
        (item.attempt, "attempt"),
        *((s, "signal") for s in item.signals),
        *((m, "mistake") for m in item.mistakes),
        *((q, q.kind) for q in item.qualities),
    ]
    return [
        Evidence(
            question_id=item.question_id,
            turn_id=ref.turn_id,
            quote=ref.quote,
            kind=kind,
            signal_id=getattr(ref, "signal_id", None),
        )
        for ref, kind in refs
    ]


def _level(
    core: int,
    total: int,
    bonus: int,
    extras: int,
    qualities: set[str],
    rubric: Criteria,
) -> int:
    # The original fundamentals rubric requires all core signals for level 3.
    two_thirds = rubric.two_thirds
    if not core or (not two_thirds and 2 * core < total):
        return 1
    if core < total:
        return 3 if two_thirds and 3 * core >= 2 * total else 2
    if extras and not bonus:
        return 3
    if "application" not in qualities:
        return 3
    advanced = (
        {"comparison", "edge_case", "verification"} if two_thirds else {"edge_case"}
    )
    return 5 if bonus == extras and advanced <= qualities else 4


def score(
    section: Section,
    rubric: Criteria,
    keys: dict[str, QuestionKey],
    assessment: Assessment,
) -> CompetencyScore:
    attempted = {
        item.question_id: item for item in assessment.questions if item.attempt
    }
    if not attempted:
        return insufficient(section.competency_id, rubric.rubric_version)
    found, missing, evidence = [], [], []
    qualities = set()
    core = total = mistakes = 0
    for qid, key in keys.items():
        if qid not in attempted:
            continue
        item = attempted[qid]
        evidence.extend(_evidence(item))
        mistakes += len(item.mistakes)
        qualities.update(q.kind for q in item.qualities)
        supported = {s.signal_id for s in item.signals}
        for signal in key.expected_signals:
            present = signal.id in supported
            if signal.weight == "core":
                total += 1
                core += int(present)
            target = found if present else missing
            target.append(SignalRef(question_id=qid, signal_id=signal.id))
    bonus = len(found) - core
    extras = len(found) + len(missing) - total
    level = _level(core, total, bonus, extras, qualities, rubric)
    explanation = (
        f"Có dẫn chứng cho {len(attempted)}/{len(section.questions)} câu chính, "
        f"đạt {core}/{total} tín hiệu cốt lõi."
    )
    if extras:
        explanation += f" Đạt {bonus}/{extras} tín hiệu bổ sung."
    if mistakes:
        cap = rubric.grading_policy.common_mistake_cap
        level = min(level, cap)
        explanation += (
            f" Có {mistakes} lỗi phổ biến có dẫn chứng, điểm tối đa là {cap}."
        )
    elif level == 5:
        explanation += " Có dẫn chứng áp dụng và phân tích trường hợp biên."
        if rubric.two_thirds:
            explanation += " Đã so sánh phương án và nêu cách kiểm chứng."
    elif level == 4:
        explanation += " Có dẫn chứng về cách áp dụng kiến thức."
    elif core == total and "application" not in qualities:
        explanation += " Chưa có dẫn chứng cụ thể về cách áp dụng."
    return CompetencyScore(
        competency_id=section.competency_id,
        score=level,
        confidence=len(attempted) / len(section.questions),
        rubric_version=rubric.rubric_version,
        explanation=explanation,
        evidence=evidence,
        signals_found=found,
        signals_missing=missing,
    )
