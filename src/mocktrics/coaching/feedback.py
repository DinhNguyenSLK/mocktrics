"""Grounded per-answer coaching feedback with STAR behavioral model answers."""

import json
from collections.abc import Callable

from mocktrics.core.privacy import redact_pii
from mocktrics.grading.models import CompetencyScore
from mocktrics.integrations.router import InvalidOutput, ModelError
from mocktrics.interview.models import InterviewState
from mocktrics.knowledge.schemas import QuestionKey, Record, Text
from mocktrics.planning import PlannedQuestion

from .memory import WEAK_SCORE_THRESHOLD, sanitize_plan_item
from .models import (
    AnswerFeedback,
    CoachingFeedback,
    MissingItem,
    StarSample,
    StrengthItem,
)

_QUALITY_NOTES = {
    "application": "Đã nêu ứng dụng hoặc ví dụ thực tế cụ thể.",
    "comparison": "Đã phân tích so sánh và đánh đổi giữa các phương án.",
    "edge_case": "Đã xét tới trường hợp biên quan trọng.",
    "verification": "Đã đề cập cách kiểm chứng hoặc đo lường kết quả.",
    "attempt": "Đã trình bày hướng tiếp cận ban đầu liên quan tới câu hỏi.",
}


class _SampleDraft(Record):
    sample_answer: Text
    situation: Text | None = None
    task: Text | None = None
    action: Text | None = None
    result: Text | None = None


def _collect_votes(state: InterviewState) -> dict[str, list[CompetencyScore]]:
    by_comp: dict[str, list[CompetencyScore]] = {}
    if state.council:
        by_run = {entry.run_id: entry.result for entry in state.council.trace if entry.result}
        for item in state.council.scores:
            by_comp[item.competency_id] = [
                by_run[run_id] for run_id in item.votes if run_id in by_run
            ]
    elif state.grading:
        for item in state.grading.scores:
            by_comp[item.competency_id] = [item]
    return by_comp


def _numeric_scores(state: InterviewState) -> dict[str, float | None]:
    result: dict[str, float | None] = {}
    if state.council:
        for item in state.council.scores:
            result[item.competency_id] = (
                None if isinstance(item.score, str) else float(item.score)
            )
    elif state.grading:
        for item in state.grading.scores:
            result[item.competency_id] = (
                None if isinstance(item.score, str) else float(item.score)
            )
    return result


def _verified_strengths(
    question: PlannedQuestion,
    votes: list[CompetencyScore],
    state: InterviewState,
    signal_texts: dict[str, str],
) -> list[StrengthItem]:
    turns = {turn.turn: turn for turn in state.transcript}
    seen: set[tuple[int, str]] = set()
    strengths: list[StrengthItem] = []

    for vote in votes:
        for ev in vote.evidence:
            if ev.question_id != question.question_id or ev.kind == "mistake":
                continue
            turn = turns.get(ev.turn_id)
            if (
                not turn
                or turn.question_id != question.question_id
                or not turn.answer
                or ev.quote not in turn.answer
            ):
                continue
            pair = (ev.turn_id, ev.quote)
            if pair in seen:
                continue
            seen.add(pair)
            if ev.signal_id and ev.signal_id in signal_texts:
                note = f"Thể hiện đúng tín hiệu cốt lõi: {signal_texts[ev.signal_id]}"
            else:
                note = _QUALITY_NOTES.get(
                    ev.kind, "Đã đưa ra ý chính sát với yêu cầu câu hỏi."
                )
            strengths.append(
                StrengthItem(
                    turn_id=ev.turn_id,
                    quote=ev.quote,
                    signal_id=ev.signal_id,
                    note=note,
                )
            )
    return strengths


def _verified_missing(
    question: PlannedQuestion,
    votes: list[CompetencyScore],
    key: QuestionKey,
) -> list[MissingItem]:
    found = {
        ref.signal_id
        for vote in votes
        for ref in vote.signals_found
        if ref.question_id == question.question_id
    }
    ordered = sorted(
        key.expected_signals, key=lambda sig: 0 if sig.weight == "core" else 1
    )
    return [
        MissingItem(
            signal_id=sig.id,
            signal_text=sig.text,
            weight=sig.weight,
        )
        for sig in ordered
        if sig.id not in found
    ]


def _fallback_star(
    question: PlannedQuestion, missing: list[MissingItem], key: QuestionKey
) -> tuple[str, StarSample]:
    focus = [item.signal_text for item in missing[:3]] or [
        sig.text for sig in key.expected_signals[:3]
    ]
    first = focus[0] if focus else "làm rõ bối cảnh và mục tiêu công việc"
    second = focus[1] if len(focus) > 1 else "trình bày cụ thể hành động bạn trực tiếp thực hiện"
    third = focus[2] if len(focus) > 2 else "nêu kết quả đo lường được và bài học rút ra"

    star = StarSample(
        situation=f"Trình bày ngắn gọn bối cảnh dự án thực tế liên quan đến tình huống: “{question.text}”.",
        task=f"Làm rõ trách nhiệm cá nhân, ràng buộc kỹ thuật/thời gian và mục tiêu cần đạt ({first}).",
        action=f"Mô tả từng bước cụ thể bạn đã chủ động thực hiện, lý do chọn giải pháp và cách phối hợp ({second}).",
        result=f"Chốt bằng kết quả cụ thể có thể kiểm chứng hoặc đo lường cùng bài học áp dụng về sau ({third}).",
    )
    formatted = (
        f"S (Situation): {star.situation}\n"
        f"T (Task): {star.task}\n"
        f"A (Action): {star.action}\n"
        f"R (Result): {star.result}"
    )
    return formatted, star


def _fallback_technical(
    question: PlannedQuestion, missing: list[MissingItem], key: QuestionKey
) -> str:
    points = [item.signal_text for item in missing[:4]] or [
        sig.text for sig in key.expected_signals[:3]
    ]
    bullets = "\n".join(f"- {point}" for point in points)
    return (
        f"Hướng trả lời mẫu cho câu hỏi “{question.text}”:\n"
        "1. Nêu trực tiếp nguyên lý cốt lõi và cách tiếp cận chính.\n"
        f"2. Bao phủ đầy đủ các ý trọng tâm sau:\n{bullets}\n"
        "3. Kết lại bằng ví dụ thực tế, đánh đổi kỹ thuật và cách kiểm thử/đo lường."
    )


def _model_sample(
    generate: Callable | None,
    question: PlannedQuestion,
    missing: list[MissingItem],
    key: QuestionKey,
) -> tuple[str, StarSample | None] | None:
    if not generate:
        return None
    signals = [item.signal_text for item in missing[:4]] or [
        sig.text for sig in key.expected_signals[:4]
    ]
    payload = json.dumps(
        {
            "question_type": question.type,
            "question": question.text,
            "target_points": signals,
        },
        ensure_ascii=False,
    )
    task = (
        "Write a concise Vietnamese model answer covering target_points clearly. "
        "Do not include any personal data or protected traits. "
    )
    if question.type == "behavioral":
        task += (
            "This is a behavioral question: populate situation, task, action and result "
            "using the STAR framework, and mirror them cleanly in sample_answer."
        )
    else:
        task += (
            "Provide a clear structured technical/situational sample_answer with approach, "
            "trade-offs and verification."
        )
    try:
        draft = generate(payload, _SampleDraft, task=task)
    except (ModelError, InvalidOutput):
        return None

    texts = [
        draft.sample_answer,
        draft.situation or "",
        draft.task or "",
        draft.action or "",
        draft.result or "",
    ]
    if any(redact_pii(item).fields for item in texts if item):
        return None
    if question.type == "behavioral":
        if not all((draft.situation, draft.task, draft.action, draft.result)):
            return None
        star = StarSample(
            situation=draft.situation,
            task=draft.task,
            action=draft.action,
            result=draft.result,
        )
        return draft.sample_answer, star
    return draft.sample_answer, None


def build_coaching_feedback(
    state: InterviewState,
    keys_by_qid: dict[str, QuestionKey],
    competency_names: dict[str, str],
    generate: Callable | None = None,
) -> CoachingFeedback:
    """Build strictly grounded per-answer feedback and an improvement plan."""
    votes_by_comp = _collect_votes(state)
    scores = _numeric_scores(state)
    answers: list[AnswerFeedback] = []

    for section in state.plan.sections:
        comp_votes = votes_by_comp.get(section.competency_id, [])
        for question in section.questions:
            key = keys_by_qid.get(question.question_id)
            if key is None:
                continue
            signal_texts = {sig.id: sig.text for sig in key.expected_signals}
            q_turns = [
                turn.turn
                for turn in state.transcript
                if turn.question_id == question.question_id
            ]
            strengths = _verified_strengths(question, comp_votes, state, signal_texts)
            missing = _verified_missing(question, comp_votes, key)

            model_result = _model_sample(generate, question, missing, key)
            if model_result is not None:
                sample_answer, star_sample = model_result
            elif question.type == "behavioral":
                sample_answer, star_sample = _fallback_star(question, missing, key)
            else:
                sample_answer = _fallback_technical(question, missing, key)
                star_sample = None

            answers.append(
                AnswerFeedback(
                    question_id=question.question_id,
                    competency_id=question.competency_id,
                    question_type=question.type,
                    question_text=question.text,
                    turns=q_turns,
                    strengths=strengths,
                    missing=missing,
                    sample_answer=sample_answer,
                    star_sample=star_sample,
                )
            )

    weak_pairs: list[tuple[float, str]] = []
    for section in state.plan.sections:
        comp_id = section.competency_id
        val = scores.get(comp_id)
        if val is None or val < WEAK_SCORE_THRESHOLD:
            weak_pairs.append((val if val is not None else 0.0, comp_id))
    weak_pairs.sort(key=lambda pair: (pair[0], pair[1]))
    weak_competencies = [comp_id for _, comp_id in weak_pairs]

    plan_items: list[str] = []
    for comp_id in weak_competencies:
        comp_name = competency_names.get(comp_id, comp_id)
        comp_missing = [
            item.signal_text
            for ans in answers
            if ans.competency_id == comp_id
            for item in ans.missing
        ]
        if comp_missing:
            raw_line = f"Ưu tiên ôn {comp_name}: bổ sung trọng tâm “{comp_missing[0]}”."
        else:
            raw_line = f"Ôn tập chuyên sâu {comp_name} và trình bày kèm ví dụ kiểm chứng cụ thể."
        safe_line = sanitize_plan_item(raw_line)
        if safe_line and safe_line not in plan_items:
            plan_items.append(safe_line)

    if not plan_items:
        plan_items.append(
            "Duy trì phong độ bằng cách tăng độ khó câu hỏi và luyện thêm các tình huống đánh đổi kiến trúc."
        )

    return CoachingFeedback(
        answers=answers,
        improvement_plan=plan_items,
        weak_competencies=weak_competencies,
    )
