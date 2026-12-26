"""Allocate approved public questions to a time-bounded interview."""

import re
from collections import defaultdict
from collections.abc import Callable
from fractions import Fraction
from math import ceil
from unicodedata import normalize

from pydantic import Field, PositiveInt

from mocktrics.knowledge.schemas import (
    DIFFICULTIES,
    Difficulty,
    Level,
    Question,
    Record,
    Role,
    Text,
)
from mocktrics.profiling.models import CompetencyProfile
from mocktrics.retrieval.search import Search


class Focus(Record):
    competency_id: Text
    weight: float = Field(gt=0, le=1)


class ManualRequest(Record):
    role: Role
    target_level: Level
    duration_min: PositiveInt
    required_competencies: list[Focus] | None = Field(default=None, min_length=1)


class Target(ManualRequest):
    required_competencies: list[Focus] = Field(min_length=1)


class ProfileRequest(Record):
    profile: CompetencyProfile
    duration_min: PositiveInt
    selected_competencies: list[Text] | None = Field(default=None, min_length=1)


class PlannedQuestion(Question):
    source: Text


class Section(Focus):
    gap_to_probe: bool
    time_budget_min: PositiveInt
    questions: list[PlannedQuestion] = Field(min_length=1)


class InterviewPlan(Record):
    role: Role
    level: Level
    duration_min: PositiveInt
    coding_budget_min: int = Field(default=0, ge=0)
    coding_difficulty: Difficulty | None = None
    sections: list[Section]
    uncovered_competencies: list[str]
    warnings: list[str]


class InvalidTarget(ValueError):
    pass


def resolve_target(
    request: ManualRequest | ProfileRequest, names: dict[str, str]
) -> Target:
    if isinstance(request, ProfileRequest):
        profile = request.profile
        if profile.injection_detected:
            raise InvalidTarget("Hồ sơ có dấu hiệu chèn chỉ dẫn.")
        by_id = {
            item.competency_id: item.weight for item in profile.required_competencies
        }
        if request.selected_competencies is not None:
            focuses = [
                Focus(competency_id=key, weight=by_id.get(key, 0.5))
                for key in request.selected_competencies
            ]
        else:
            focuses = [
                Focus(competency_id=item.competency_id, weight=item.weight)
                for item in profile.required_competencies
            ]
        request = ManualRequest(
            role=profile.role,
            target_level=profile.target_level,
            duration_min=request.duration_min,
            required_competencies=focuses,
        )
    allowed = [key for key in names if key.startswith(request.role + ".")]
    focuses = request.required_competencies or [
        Focus(competency_id=key, weight=1) for key in allowed
    ]
    ids = {item.competency_id for item in focuses}
    if len(ids) != len(focuses) or not ids.issubset(allowed):
        raise InvalidTarget("Năng lực bị trùng hoặc không thuộc vị trí đã chọn.")
    return Target(
        role=request.role,
        target_level=request.target_level,
        duration_min=request.duration_min,
        required_competencies=focuses,
    )


def plan_interview(
    request: ManualRequest | ProfileRequest,
    names: dict[str, str],
    questions: list[Question],
    retrieve: Callable[[Search], list[str]],
    *,
    weak_competencies: list[str] | None = None,
    allowed_types: set[str] | None = None,
    allowed_difficulties: set[Difficulty] | None = None,
    difficulty_order: list[Difficulty] | None = None,
) -> InterviewPlan:
    target = resolve_target(request, names)
    gaps = (
        set(request.profile.gaps_to_probe)
        if isinstance(request, ProfileRequest)
        else set()
    )
    pools = {}
    for focus in target.required_competencies:
        key = focus.competency_id
        approved = {
            q.question_id: q
            for q in questions
            if q.competency_id == key
            and q.role == target.role
            and (allowed_types is None or q.type in allowed_types)
            and (allowed_difficulties is None or q.difficulty in allowed_difficulties)
        }
        pools[key] = []
        if not approved:
            continue
        query = Search(
            query=names[key],
            role=target.role,
            competency=key,
            limit=len(approved),
        )
        pools[key] = [
            approved[i] for i in dict.fromkeys(retrieve(query)) if i in approved
        ]
    return _build_plan(
        target,
        gaps,
        pools,
        weak_competencies=weak_competencies,
        difficulty_order=difficulty_order,
    )


def _identity(question: Question) -> str:
    return re.sub(r"[\W_]+", " ", normalize("NFC", question.text).casefold()).strip()


def _coverage(
    pools: dict[str, list[Question]],
    weights: dict[str, float],
    gaps: set[str],
    minutes: int,
) -> dict[str, list[Question]]:
    # Process identical prompts together so each can cover at most one competency.
    prompts = defaultdict(list)
    for pool in pools.values():
        for question in pool:
            prompts[_identity(question)].append(question)

    # Keep the cheapest assignment for each subset of the role's competencies.
    choices: dict[frozenset[str], tuple[int, list[Question]]] = {frozenset(): (0, [])}
    for alternatives in prompts.values():
        for covered, (used, selected) in list(choices.items()):
            for question in alternatives:
                key = question.competency_id
                cost = used + question.est_minutes
                if key in covered or cost > minutes:
                    continue
                expanded = covered | {key}
                if expanded not in choices or cost < choices[expanded][0]:
                    choices[expanded] = cost, [*selected, question]

    def priority(keys):
        return (
            len(keys),
            sum(weights[k] for k in weights if k in keys),
            len(keys & gaps),
            -choices[keys][0],
        )

    _, best = choices[max(choices, key=priority)]
    return {q.competency_id: [q] for q in best}


def _minutes(questions: list[Question]) -> int:
    return sum(q.est_minutes for q in questions)


def _next_question(selected, pools, weights, gaps, remaining):
    used = {_identity(q) for questions in selected.values() for q in questions}
    order = sorted(
        selected, key=lambda k: (len(selected[k]) / weights[k], k not in gaps)
    )
    for key in order:
        # A lower-weight section must not outgrow a higher-weight one.
        if any(
            weights[k] > weights[key] and len(selected[k]) <= len(selected[key])
            for k in selected
        ):
            continue
        for question in pools[key]:
            if question.est_minutes <= remaining and _identity(question) not in used:
                return question
    return None


def _expand(selected, pools, weights, gaps, remaining):
    while remaining and (
        question := _next_question(selected, pools, weights, gaps, remaining)
    ):
        selected[question.competency_id].append(question)
        remaining -= question.est_minutes
    return remaining


def _follow_up_minutes(selected, weights, spare):
    # Largest remainders preserve the exact minute budget.
    ratios = {k: Fraction(str(weights[k])) for k in selected}
    total = sum(ratios.values())
    shares = {k: spare * ratios[k] / total for k in selected}
    extra = {k: int(value) for k, value in shares.items()}
    order = sorted(selected, key=lambda k: shares[k] - extra[k], reverse=True)
    for key in order[: spare - sum(extra.values())]:
        extra[key] += 1
    return extra


def _sections(selected, weights, gaps, spare):
    extra = _follow_up_minutes(selected, weights, spare)
    return [
        Section(
            competency_id=key,
            weight=weights[key],
            gap_to_probe=key in gaps,
            time_budget_min=_minutes(selected[key]) + extra[key],
            questions=[
                PlannedQuestion(**q.model_dump(), source=q.question_id)
                for q in sorted(
                    selected[key], key=lambda q: DIFFICULTIES.index(q.difficulty)
                )
            ],
        )
        for key in weights
        if key in selected
    ]


def _select_weak_focused(
    pools: dict[str, list[Question]],
    weak_ids: list[str],
    other_ids: list[str],
    minutes: int,
) -> tuple[dict[str, list[Question]], int]:
    """Allocate >= 60% of questions to weak competencies when memory specifies them."""
    selected: dict[str, list[Question]] = {}
    used_prompts: set[str] = set()
    spent = 0

    def take_next(comp: str, limit_min: int) -> bool:
        nonlocal spent
        for q in pools.get(comp, ()):
            ident = _identity(q)
            if ident in used_prompts or spent + q.est_minutes > limit_min:
                continue
            selected.setdefault(comp, []).append(q)
            used_prompts.add(ident)
            spent += q.est_minutes
            return True
        return False

    # First ensure broad weak coverage, then fill up to ~70% of minutes with weak items.
    weak_budget = min(minutes, max(ceil(minutes * 0.70), 1))
    progressed = True
    while progressed and spent < weak_budget:
        progressed = False
        for comp in weak_ids:
            if take_next(comp, weak_budget):
                progressed = True

    # If the 70% cap was too tight to pick even one question, allow full budget for weak items.
    if not selected:
        for comp in weak_ids:
            if take_next(comp, minutes):
                break

    weak_count = sum(len(qs) for qs in selected.values())
    if weak_count == 0:
        return {}, minutes

    # Cap non-weak count to floor(2 * weak_count / 3) so weak / total >= 0.60 strictly.
    max_other = (2 * weak_count) // 3
    other_count = 0
    for comp in other_ids:
        if other_count >= max_other:
            break
        if take_next(comp, minutes):
            other_count += 1

    # Spend any leftover minutes on additional weak questions first.
    progressed = True
    while progressed and spent < minutes:
        progressed = False
        for comp in weak_ids:
            if take_next(comp, minutes):
                progressed = True

    return selected, minutes - spent


def _build_plan(
    target: Target,
    gaps: set[str],
    pools: dict[str, list[Question]],
    *,
    weak_competencies: list[str] | None = None,
    difficulty_order: list[Difficulty] | None = None,
) -> InterviewPlan:
    weights = {item.competency_id: item.weight for item in target.required_competencies}
    rank = (
        {diff: idx for idx, diff in enumerate(difficulty_order)}
        if difficulty_order
        else {diff: idx for idx, diff in enumerate(DIFFICULTIES)}
    )
    for pool in pools.values():
        pool.sort(key=lambda q: rank.get(q.difficulty, 99))

    weak_ids = [
        key for key in (weak_competencies or []) if key in weights and pools.get(key)
    ]
    if weak_ids:
        other_ids = [key for key in weights if key not in weak_ids and pools.get(key)]
        selected, spare = _select_weak_focused(
            pools, weak_ids, other_ids, target.duration_min
        )
        ordered_weights = {
            **{key: max(weights[key], 1.0) for key in weak_ids if key in selected},
            **{key: weights[key] * 0.5 for key in other_ids if key in selected},
        }
        effective_gaps = gaps | set(weak_ids)
        missing = [key for key in weights if key not in selected]
        warnings = (
            [f"Dành {spare} phút để hỏi thêm và làm rõ."] if spare and selected else []
        )
        return InterviewPlan(
            role=target.role,
            level=target.target_level,
            duration_min=target.duration_min,
            sections=_sections(selected, ordered_weights, effective_gaps, spare),
            uncovered_competencies=missing,
            warnings=warnings,
        )

    selected = _coverage(pools, weights, gaps, target.duration_min)
    remaining = target.duration_min - sum(map(_minutes, selected.values()))
    spare = _expand(selected, pools, weights, gaps, remaining)
    missing = [key for key in weights if key not in selected]
    warnings = [
        f"Không có câu hỏi phù hợp cho {key}."
        if not pools[key]
        else f"Không đủ thời gian hoặc câu hỏi riêng cho {key}."
        for key in missing
    ]
    if spare and selected:
        warnings.append(f"Dành {spare} phút để hỏi thêm và làm rõ.")
    return InterviewPlan(
        role=target.role,
        level=target.target_level,
        duration_min=target.duration_min,
        sections=_sections(selected, weights, gaps, spare),
        uncovered_competencies=missing,
        warnings=warnings,
    )
