"""Offline acceptance evaluation for UC-08 coaching feedback and candidate memory."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from mocktrics.coaching.feedback import build_coaching_feedback
from mocktrics.coaching.memory import MemoryStore, find_pii_violations
from mocktrics.grading.models import CompetencyScore, Evidence, Report, SignalRef
from mocktrics.interview.engine import start
from mocktrics.interview.models import Turn, TurnDecision
from mocktrics.knowledge import load_public
from mocktrics.knowledge.validation import load_grading
from mocktrics.planning import ManualRequest, plan_interview


def _pick_question(bank, role: str, qtype: str):
    return next(
        q for q in bank.questions.values() if q.role == role and q.type == qtype
    )


def evaluate(root: Path, directory: Path) -> dict[str, bool]:
    bank = load_public(root)
    _, keys = load_grading(root, bank)
    names = {cid: c.name_vi for cid, c in bank.competencies.items()}
    questions = list(bank.questions.values())
    def all_ids(_query):
        return [q.question_id for q in questions]

    store = MemoryStore(directory)
    candidate_id = uuid4()
    now = 1735000000.0

    # --- Case 1: First session without memory (behavioral STAR + technical grounding) ---
    assert store.read(candidate_id, now) is None
    behavioral = _pick_question(bank, "backend", "behavioral")
    technical = next(
        q
        for q in bank.questions.values()
        if q.role == "backend"
        and q.type == "technical"
        and q.competency_id != behavioral.competency_id
    )
    req1 = ManualRequest(
        role="backend",
        target_level="junior",
        duration_min=15,
        required_competencies=[
            {"competency_id": behavioral.competency_id, "weight": 1},
            {"competency_id": technical.competency_id, "weight": 1},
        ],
    )
    plan1 = plan_interview(
        req1,
        names,
        [behavioral, technical],
        lambda query: [behavioral.question_id, technical.question_id],
    )
    state1 = start(plan1, bank.questions, now)
    beh_key = keys[behavioral.question_id]
    tech_key = keys[technical.question_id]

    beh_answer = "Tôi chủ động viết tài liệu so sánh hai phương án và trao đổi trực tiếp với nhóm."
    tech_answer = "Tôi dùng chỉ mục hợp lý và bộ nhớ đệm để giảm độ trễ truy vấn."
    beh_quote = "viết tài liệu so sánh hai phương án"
    tech_quote = "bộ nhớ đệm để giảm độ trễ truy vấn"
    end_decision = TurnDecision(
        action="end", reason="completed", utterance="Buổi phỏng vấn đã kết thúc."
    )
    state1.transcript = [
        Turn(
            turn=1,
            at=now + 30,
            competency_id=behavioral.competency_id,
            question_id=behavioral.question_id,
            prompt=behavioral.text,
            answer=beh_answer,
            guard="clean",
            decision=TurnDecision(
                action="next_section", reason="clean", utterance=technical.text
            ),
        ),
        Turn(
            turn=2,
            at=now + 90,
            competency_id=technical.competency_id,
            question_id=technical.question_id,
            prompt=technical.text,
            answer=tech_answer,
            guard="clean",
            decision=end_decision,
        ),
    ]
    state1.decision = end_decision
    state1.grading = Report(
        scores=[
            CompetencyScore(
                competency_id=behavioral.competency_id,
                score=2,
                confidence=1.0,
                rubric_version="v1.0",
                explanation="Đạt một phần tín hiệu hành vi.",
                evidence=[
                    Evidence(
                        turn_id=1,
                        quote=beh_quote,
                        question_id=behavioral.question_id,
                        signal_id=beh_key.expected_signals[0].id,
                        kind="signal",
                    )
                ],
                signals_found=[
                    SignalRef(
                        question_id=behavioral.question_id,
                        signal_id=beh_key.expected_signals[0].id,
                    )
                ],
                signals_missing=[
                    SignalRef(question_id=behavioral.question_id, signal_id=sig.id)
                    for sig in beh_key.expected_signals[1:]
                ],
            ),
            CompetencyScore(
                competency_id=technical.competency_id,
                score=2,
                confidence=1.0,
                rubric_version="v1.0",
                explanation="Thiếu chi tiết đánh đổi kỹ thuật.",
                evidence=[
                    Evidence(
                        turn_id=2,
                        quote=tech_quote,
                        question_id=technical.question_id,
                        signal_id=tech_key.expected_signals[0].id,
                        kind="signal",
                    )
                ],
                signals_found=[
                    SignalRef(
                        question_id=technical.question_id,
                        signal_id=tech_key.expected_signals[0].id,
                    )
                ],
                signals_missing=[
                    SignalRef(question_id=technical.question_id, signal_id=sig.id)
                    for sig in tech_key.expected_signals[1:]
                ],
            ),
        ]
    )

    coaching1 = build_coaching_feedback(
        state1,
        {behavioral.question_id: beh_key, technical.question_id: tech_key},
        names,
    )
    turns_by_id = {t.turn: t for t in state1.transcript}
    strengths_grounded = all(
        st.quote in (turns_by_id[st.turn_id].answer or "")
        for ans in coaching1.answers
        for st in ans.strengths
    ) and all(len(ans.strengths) >= 1 for ans in coaching1.answers)
    missing_grounded = all(
        any(
            sig.id == item.signal_id and sig.text == item.signal_text
            for sig in keys[ans.question_id].expected_signals
        )
        for ans in coaching1.answers
        for item in ans.missing
    ) and any(len(ans.missing) >= 1 for ans in coaching1.answers)
    beh_feedback = next(
        ans for ans in coaching1.answers if ans.question_id == behavioral.question_id
    )
    star_complete = (
        beh_feedback.star_sample is not None
        and all(
            bool(getattr(beh_feedback.star_sample, field))
            for field in ("situation", "task", "action", "result")
        )
    )
    mem1 = store.record_session(
        candidate_id=candidate_id,
        role="backend",
        session_id="session-1",
        scores={behavioral.competency_id: 2.0, technical.competency_id: 2.0},
        improvement_plan=coaching1.improvement_plan,
        valid_competencies=set(names),
        now=now,
        session_date="2026-12-20",
    )
    case_first = (
        strengths_grounded
        and missing_grounded
        and star_complete
        and mem1.target_role == "backend"
        and set(mem1.weak_competencies)
        == {behavioral.competency_id, technical.competency_id}
        and len(mem1.sessions) == 1
    )

    # --- Case 2: Second session automatically allocates >= 60% questions to weak competencies ---
    loaded_mem = store.read(candidate_id, now + 86400)
    assert loaded_mem is not None
    plan2 = plan_interview(
        ManualRequest(role="backend", target_level="junior", duration_min=30),
        names,
        questions,
        all_ids,
        weak_competencies=loaded_mem.weak_competencies,
    )
    all_q2 = [q for sec in plan2.sections for q in sec.questions]
    weak_q2 = [q for q in all_q2 if q.competency_id in loaded_mem.weak_competencies]
    weak_ratio = len(weak_q2) / len(all_q2) if all_q2 else 0.0
    mem2 = store.record_session(
        candidate_id=candidate_id,
        role="backend",
        session_id="session-2",
        scores={behavioral.competency_id: 4.0, technical.competency_id: 3.5},
        improvement_plan=["Tiếp tục đào sâu tối ưu hiệu năng truy vấn."],
        valid_competencies=set(names),
        now=now + 86400,
        session_date="2026-12-24",
    )
    case_second = (
        weak_ratio >= 0.60
        and len(mem2.sessions) == 2
        and behavioral.competency_id not in mem2.weak_competencies
        and technical.competency_id in mem2.weak_competencies
    )

    # --- Case 3: Candidate switches target_role from backend to frontend ---
    mem3 = store.update_preferences(
        candidate_id=candidate_id,
        target_role="frontend",
        weak_competencies=mem2.weak_competencies,
        improvement_plan=["Chuyển mục tiêu sang luyện kiến trúc Frontend."],
        valid_competencies=set(names),
        now=now + 172800,
    )
    plan3 = plan_interview(
        ManualRequest(role="frontend", target_level="junior", duration_min=20),
        names,
        questions,
        all_ids,
        weak_competencies=mem3.weak_competencies,
    )
    case_role_switch = (
        mem3.target_role == "frontend"
        and mem3.weak_competencies == []
        and all(sec.competency_id.startswith("frontend.") for sec in plan3.sections)
    )

    # --- Case 4: Candidate deletes memory -> zero trace left for subsequent session ---
    deleted = store.delete(candidate_id, now + 200000)
    after_delete = store.read(candidate_id, now + 200000)
    raw_bytes = store.path.read_bytes() if store.path.exists() else b""
    plan4 = plan_interview(
        ManualRequest(role="backend", target_level="junior", duration_min=30),
        names,
        questions,
        all_ids,
        weak_competencies=after_delete.weak_competencies if after_delete else None,
    )
    q4_all = [q for sec in plan4.sections for q in sec.questions]
    q4_old_weak = [
        q
        for q in q4_all
        if q.competency_id in {behavioral.competency_id, technical.competency_id}
    ]
    case_delete = (
        deleted
        and after_delete is None
        and b"session-1" not in raw_bytes
        and b"session-2" not in raw_bytes
        and len(q4_old_weak) / len(q4_all) < 0.60
    )

    # --- Case 5: Sensitive PII & protected attributes never stored in memory ---
    dirty_plan = [
        "Nguyễn Văn An 27 tuổi giới tính nam đã kết hôn email an.nguyen@gmail.com SĐT 0912345678 CCCD 001200012345. Cần ôn thêm thiết kế API và cache.",
        "Nguyên văn CV: Sinh năm 1999, quê quán Hà Nội, tôn giáo không.",
    ]
    mem5 = store.update_preferences(
        candidate_id=candidate_id,
        target_role="backend",
        weak_competencies=["backend.api_design"],
        improvement_plan=dirty_plan,
        valid_competencies=set(names),
        now=now + 250000,
    )
    serialized = mem5.model_dump(mode="json")
    serialized_text = json.dumps(serialized, ensure_ascii=False).lower()
    forbidden_tokens = (
        "nguyễn văn an",
        "an.nguyen@gmail.com",
        "0912345678",
        "001200012345",
        "27 tuổi",
        "giới tính",
        "đã kết hôn",
        "1999",
        "quê quán",
        "tôn giáo",
    )
    case_pii_safe = (
        find_pii_violations(serialized) == []
        and all(token not in serialized_text for token in forbidden_tokens)
    )

    return {
        "first_session_no_memory": case_first,
        "second_session_uses_weak_competencies": case_second,
        "change_target_role": case_role_switch,
        "delete_memory_leaves_no_trace": case_delete,
        "pii_and_protected_never_stored": case_pii_safe,
    }


def main() -> int:
    with TemporaryDirectory() as directory:
        cases = evaluate(Path("data/knowledge"), Path(directory))
    print(
        json.dumps(
            {"passed": sum(cases.values()), "total": len(cases), "cases": cases},
            ensure_ascii=False,
        )
    )
    return 0 if all(cases.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
