"""Acceptance tests for coaching feedback, candidate memory, dashboard and evals."""

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from evals.memory import evaluate as evaluate_memory
from mocktrics.accounts.database import settings
from mocktrics.api import grading, interviews, practice
from mocktrics.api.accounts import require_user
from mocktrics.api.app import app
from mocktrics.coaching.memory import MemoryStore, find_pii_violations
from mocktrics.grading.models import CompetencyScore, Evidence, Report, SignalRef
from mocktrics.knowledge import load_public
from mocktrics.knowledge.validation import load_grading
from mocktrics.profiling import privacy


@pytest.fixture(scope="module")
def bank():
    return load_public(Path("data/knowledge"))


@pytest.fixture
def client(monkeypatch, tmp_path, bank):
    catalog = practice.Catalog(
        questions=list(bank.questions.values()),
        competencies={k: c.name_vi for k, c in bank.competencies.items()},
    )
    monkeypatch.setattr(practice, "catalog", lambda: (1, catalog))
    monkeypatch.setattr(practice.questions, "catalog", lambda: catalog)
    monkeypatch.setattr(privacy, "_entities", lambda text: [])
    origin = "http://localhost:3000"
    monkeypatch.setenv("APP_PASSWORD", "test-only")
    monkeypatch.setenv("APP_WEB_ORIGIN", origin)
    monkeypatch.setenv("MOCKTRICS_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    settings.cache_clear()
    now = [1735000000.0]
    monkeypatch.setattr(interviews, "time", lambda: now[0])
    owner = SimpleNamespace(id=uuid4(), role="candidate")
    with TestClient(app, headers={"origin": origin}) as session:
        app.dependency_overrides[require_user] = lambda: owner
        try:
            yield session, owner, now, tmp_path
        finally:
            del app.dependency_overrides[require_user]
            settings.cache_clear()


def test_memory_offline_eval_suite_passes(tmp_path):
    cases = evaluate_memory(Path("data/knowledge"), tmp_path)
    assert len(cases) == 5
    assert all(cases.values()), cases


def test_memory_crud_expiry_and_pii_blocking(client):
    session, owner, now, tmp_path = client

    # Initially empty memory and dashboard.
    assert session.get("/api/practice/memory").json()["memory"] is None
    dash0 = session.get("/api/practice/dashboard").json()
    assert dash0["memory"] is None
    assert dash0["total_sessions"] == 0
    assert len(dash0["weekly_frequency"]) == 8
    assert len(dash0["activity_days"]) == 35

    # Rejects foreign-role weak competencies.
    assert (
        session.put(
            "/api/practice/memory",
            json={
                "target_role": "frontend",
                "weak_competencies": ["backend.api_design"],
                "improvement_plan": ["Ôn lại React state"],
            },
        ).status_code
        == 422
    )

    # Saves valid memory while scrubbing PII and protected traits.
    saved = session.put(
        "/api/practice/memory",
        json={
            "target_role": "backend",
            "weak_competencies": ["backend.api_design", "backend.database"],
            "improvement_plan": [
                "Trần Văn Bình 25 tuổi email binh@test.com SĐT 0987654321. Ôn kỹ idempotency và composite index."
            ],
        },
    )
    assert saved.status_code == 200
    memory = saved.json()["memory"]
    assert memory["target_role"] == "backend"
    assert memory["weak_competencies"] == ["backend.api_design", "backend.database"]
    assert find_pii_violations(memory) == []
    assert "binh@test.com" not in saved.text
    assert "0987654321" not in saved.text
    assert "25 tuổi" not in saved.text

    # Preview automatically applies >= 60% weak competency focus without reminding.
    preview = session.post(
        "/api/practice/preview",
        json={
            "request": {
                "role": "backend",
                "target_level": "junior",
                "duration_min": 30,
            },
            "coding": {"enabled": False},
        },
    ).json()
    assert preview["memory_applied"] is True
    weak_q = sum(
        sec["question_count"]
        for sec in preview["sections"]
        if sec["competency_id"] in {"backend.api_design", "backend.database"}
    )
    assert weak_q / preview["total_questions"] >= 0.60

    # Memory expires automatically past retention_days (section 1.5).
    now[0] += 91 * 86400
    assert session.get("/api/practice/memory").json()["memory"] is None

    # Recreate then explicitly delete via DELETE /api/practice/memory.
    session.put(
        "/api/practice/memory",
        json={
            "target_role": "backend",
            "weak_competencies": ["backend.api_design"],
            "improvement_plan": ["Ôn tập thiết kế API."],
        },
    )
    assert session.delete("/api/practice/memory").status_code == 204
    assert session.get("/api/practice/memory").json()["memory"] is None
    assert MemoryStore(tmp_path).read(owner.id, now[0]) is None


def test_grading_populates_grounded_feedback_and_dashboard_memory(
    client, monkeypatch, bank
):
    session, _, _, _ = client
    _, keys = load_grading(Path("data/knowledge"), bank)

    started = session.post(
        "/api/practice/start",
        json={
            "consent": True,
            "request": {
                "role": "backend",
                "target_level": "intern",
                "duration_min": 10,
                "required_competencies": [
                    {"competency_id": "backend.api_design", "weight": 1}
                ],
            },
            "coding": {"enabled": False},
        },
    ).json()
    sid = started["session_id"]
    qid = started["question_id"]
    key = keys[qid]

    answer_text = "Tôi sử dụng idempotency key và trả mã trạng thái HTTP rõ ràng."
    answered = session.post(
        f"/api/interviews/{sid}/answers",
        json={"turn": 1, "answer": answer_text},
    ).json()
    ended = session.post(
        f"/api/interviews/{sid}/end",
        json={"version": answered["version"]},
    ).json()
    assert ended["status"] == "ended"

    def fake_evaluate(plan, transcript, run, **kwargs):
        return Report(
            scores=[
                CompetencyScore(
                    competency_id="backend.api_design",
                    score=2,
                    confidence=1.0,
                    rubric_version="v1.0",
                    explanation="Thiếu chi tiết xử lý lỗi và retry.",
                    evidence=[
                        Evidence(
                            turn_id=1,
                            quote="idempotency key",
                            question_id=qid,
                            signal_id=key.expected_signals[0].id,
                            kind="signal",
                        )
                    ],
                    signals_found=[
                        SignalRef(
                            question_id=qid, signal_id=key.expected_signals[0].id
                        )
                    ],
                    signals_missing=[
                        SignalRef(question_id=qid, signal_id=sig.id)
                        for sig in key.expected_signals[1:]
                    ],
                )
            ]
        )

    monkeypatch.setattr(grading, "evaluate", fake_evaluate)
    graded = session.post(f"/api/interviews/{sid}/grading", json={})
    assert graded.status_code == 200
    fb = graded.json()
    assert len(fb["answers"]) >= 1
    first_ans = next(a for a in fb["answers"] if a["question_id"] == qid)
    assert all(st["quote"] in answer_text for st in first_ans["strengths"])
    valid_signal_ids = {sig.id for sig in key.expected_signals}
    assert all(item["signal_id"] in valid_signal_ids for item in first_ans["missing"])
    assert first_ans["sample_answer"]
    assert fb["weak_competencies"] == ["backend.api_design"]

    # Dashboard reflects progress and weak competency straight from candidate memory.
    dash = session.get("/api/practice/dashboard").json()
    assert dash["memory"]["target_role"] == "backend"
    assert dash["memory"]["weak_competencies"] == ["backend.api_design"]
    assert dash["average_score"] == 2.0
    assert len(dash["session_trend"]) == 1
    assert dash["competency_radar"][0]["competency_id"] == "backend.api_design"
    assert dash["competency_radar"][0]["is_weak"] is True
