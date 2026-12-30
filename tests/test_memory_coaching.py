"""Acceptance tests for coaching feedback, candidate memory, dashboard and evals."""

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from evals.memory import evaluate as evaluate_memory
from mocktrics.accounts.database import settings
from mocktrics.api import council, grading, interviews, practice
from mocktrics.api.accounts import require_user
from mocktrics.api.app import app
from mocktrics.coaching.memory import MemoryStore, find_pii_violations
from mocktrics.council.models import Consensus, CouncilReport
from mocktrics.grading.models import CompetencyScore, Evidence, Report, SignalRef
from mocktrics.knowledge import load_public
from mocktrics.knowledge.validation import load_grading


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
    origin = "http://localhost:3000"
    monkeypatch.setenv("APP_PASSWORD", "test-only")
    monkeypatch.setenv("APP_WEB_ORIGIN", origin)
    monkeypatch.setenv("MOCKTRICS_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from mocktrics.config import ModelSettings

    monkeypatch.setattr(
        interviews, "ModelSettings", lambda: ModelSettings(_env_file=None)
    )
    monkeypatch.setattr(
        practice, "ModelSettings", lambda: ModelSettings(_env_file=None)
    )
    monkeypatch.setattr(
        interviews.editions, "public_revision", lambda rev: list(bank.questions.values())
    )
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

    # Only the target can be edited, even for same-role competencies.
    assert (
        session.put(
            "/api/practice/memory",
            json={
                "target_role": "backend",
                "target_level": "junior",
                "weak_competencies": ["backend.api_design"],
            },
        ).status_code
        == 422
    )

    target = {"target_role": "backend", "target_level": "junior"}
    assert (
        session.put("/api/practice/memory", json={"target_role": "backend"}).status_code
        == 422
    )
    assert (
        session.put(
            "/api/practice/memory", json=target | {"improvement_plan": []}
        ).status_code
        == 422
    )
    saved = session.put("/api/practice/memory", json=target)
    assert saved.status_code == 200
    memory = saved.json()["memory"]
    assert memory["target_level"] == "junior"
    assert memory["weak_competencies"] == []
    store = MemoryStore(tmp_path)
    skills = {"backend.api_design", "backend.database", "frontend.component_design"}

    def record(role, scores, plan):
        return store.record_session(
            candidate_id=owner.id,
            role=role,
            session_id=role,
            scores=scores,
            improvement_plan=plan,
            valid_competencies=skills,
            now=now[0],
        )

    record(
        "backend",
        {"backend.api_design": 2, "backend.database": 3},
        ["Review SQL", "email binh@test.com"],
    )
    record("frontend", {"frontend.component_design": 1}, ["Review components"])
    memory = session.get("/api/practice/memory").json()["memory"]
    assert memory["target_role"] == "backend" and memory["target_level"] == "junior"
    assert memory["weak_competencies"] == ["backend.api_design", "backend.database"]
    assert find_pii_violations(memory) == []
    assert "binh@test.com" not in str(memory)
    assert memory["improvement_plans"]["backend"] == ["Review SQL"]
    assert memory["improvement_plans"]["frontend"] == ["Review components"]
    other = session.put(
        "/api/practice/memory",
        json={"target_role": "frontend", "target_level": "intern"},
    ).json()["memory"]
    assert other["weak_competencies"] == ["frontend.component_design"]
    assert other["improvement_plans"] == memory["improvement_plans"]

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

    session.put("/api/practice/memory", json=target)
    assert session.delete("/api/practice/memory").status_code == 204
    assert session.get("/api/practice/memory").json()["memory"] is None
    assert MemoryStore(tmp_path).read(owner.id, now[0]) is None


def test_existing_memory_keeps_scores_and_plan_when_adding_level(client):
    session, owner, now, root = client
    store = MemoryStore(root)
    record = store.record_session(
        candidate_id=owner.id,
        role="backend",
        session_id="old",
        scores={"backend.database": 2},
        improvement_plan=[],
        valid_competencies={"backend.database"},
        now=now[0],
    )
    legacy = record.model_dump(exclude={"target_level", "improvement_plans"})
    legacy["weak_competencies"] = ["backend.api_design"]
    legacy["improvement_plan"] = ["Review SQL"]
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE candidate_memory SET payload=?", (json.dumps(legacy),))
    loaded = session.get("/api/practice/memory").json()["memory"]
    assert loaded["target_level"] is None
    assert loaded["weak_competencies"] == ["backend.database"]
    saved = session.put(
        "/api/practice/memory",
        json={"target_role": "frontend", "target_level": "intern"},
    ).json()["memory"]
    assert saved["sessions"] == legacy["sessions"]
    assert saved["improvement_plans"] == {"backend": ["Review SQL"]}
    assert saved["weak_competencies"] == []


@pytest.mark.parametrize("council_first", [False, True])
def test_grading_populates_grounded_feedback_and_dashboard_memory(
    client, monkeypatch, bank, council_first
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
    assert started["phase"] == "intro"
    assert started["question_id"] is None

    # Confirm readiness to enter Question 1.
    entered = session.post(
        f"/api/interviews/{sid}/answers",
        json={"turn": started["turn"], "answer": "Em sẵn sàng bắt đầu."},
    ).json()
    assert entered["phase"] == "interview"

    answer_text = "Tôi sử dụng idempotency key và trả mã trạng thái HTTP rõ ràng."
    answered = session.post(
        f"/api/interviews/{sid}/answers",
        json={"turn": entered["turn"], "answer": answer_text},
    ).json()
    ended = session.post(
        f"/api/interviews/{sid}/end",
        json={"version": answered["version"]},
    ).json()
    assert ended["status"] == "ended"
    qid = ended["transcript"][0]["question_id"]
    key = keys[qid]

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
                        SignalRef(question_id=qid, signal_id=key.expected_signals[0].id)
                    ],
                    signals_missing=[
                        SignalRef(question_id=qid, signal_id=sig.id)
                        for sig in key.expected_signals[1:]
                    ],
                )
            ]
        )

    monkeypatch.setattr(grading, "evaluate", fake_evaluate)
    council_report = CouncilReport(
        scores=[
            Consensus(
                competency_id="backend.api_design",
                score="insufficient_evidence",
                initial_spread=None,
                final_spread=None,
                votes=[],
                needs_human_review=True,
                reason="insufficient_evidence",
            )
        ],
        trace=[],
        elapsed_ms=1,
        agreement_rate=None,
        initial_agreement_rate=None,
        cost_usd=None,
    )
    monkeypatch.setattr(council, "make_grader", lambda *args: None)
    monkeypatch.setattr(council, "convene", lambda *args: council_report)
    base = f"/api/interviews/{sid}"
    feedback_url = f"/api/practice/{sid}/feedback"
    if council_first:
        assert session.post(base + "/council", json={}).json()["source"] == "council"
        assert session.get(feedback_url + "?source=single").status_code == 404
    graded = session.post(f"/api/interviews/{sid}/grading", json={})
    assert graded.status_code == 200
    fb = graded.json()
    assert fb["source"] == "single"
    assert len(fb["answers"]) >= 1
    first_ans = next(a for a in fb["answers"] if a["question_id"] == qid)
    assert all(st["quote"] in answer_text for st in first_ans["strengths"])
    valid_signal_ids = {sig.id for sig in key.expected_signals}
    assert all(item["signal_id"] in valid_signal_ids for item in first_ans["missing"])
    assert first_ans["sample_answer"]
    assert fb["weak_competencies"] == ["backend.api_design"]

    if not council_first:
        # Dashboard reflects progress and weak competency straight from candidate memory.
        dash = session.get("/api/practice/dashboard").json()
        assert dash["memory"]["target_role"] == "backend"
        assert dash["memory"]["weak_competencies"] == ["backend.api_design"]
        assert dash["average_score"] == 2.0
        assert len(dash["session_trend"]) == 1
        assert dash["competency_radar"][0]["competency_id"] == "backend.api_design"
        assert dash["competency_radar"][0]["is_weak"] is True

        assert session.post(base + "/council", json={}).json()["source"] == "council"

    single = session.get(base + "/grading").json()
    multi = session.get(base + "/council").json()
    assert single["answers"] == fb["answers"]
    assert single["scores"][0]["score"] == 2
    assert multi["scores"][0]["score"] is None
    assert single["available_sources"] == multi["available_sources"] == ["single", "council"]
    assert session.get(feedback_url).json() == multi
    assert session.get(feedback_url + "?source=single").json() == single
    assert session.get(feedback_url + "?source=council").json() == multi
    assert session.get(feedback_url + "?source=unknown").status_code == 422
    assert len(session.get("/api/practice/dashboard").json()["session_trend"]) == 1
