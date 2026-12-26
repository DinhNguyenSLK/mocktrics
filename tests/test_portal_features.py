"""Acceptance tests for Candidate & Admin portal features, policies, library and ops."""

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from mocktrics.accounts.database import settings
from mocktrics.api import bank as bank_api
from mocktrics.api import practice, questions, quick_practice
from mocktrics.api.accounts import require_user
from mocktrics.api.app import app
from mocktrics.coding.sandbox import CaseOutcome, Results, SandboxUnavailable
from mocktrics.core.trace import Run
from mocktrics.interview.engine import answer_turn, start
from mocktrics.interview.policy import AgentPolicy, AgentPolicyStore, LevelPolicy
from mocktrics.knowledge import load_public
from mocktrics.planning import ManualRequest, plan_interview

ORIGIN = {"origin": settings().web_origin}


@pytest.fixture(scope="module")
def public_knowledge():
    return load_public(Path("data/knowledge"))


@pytest.fixture
def env(tmp_path, monkeypatch, public_knowledge):
    monkeypatch.setenv("MOCKTRICS_RUNTIME_DIR", str(tmp_path))
    comp_names = {k: v.name_vi for k, v in public_knowledge.competencies.items()}
    catalog = questions.Catalog(
        competencies=comp_names,
        questions=list(public_knowledge.questions.values()),
    )
    monkeypatch.setattr(practice, "catalog", lambda: (1, catalog))
    monkeypatch.setattr(questions, "catalog", lambda: catalog)

    user = SimpleNamespace(
        id=uuid4(),
        role="candidate",
        name="Candidate One",
        email="cand1@example.org",
    )
    app.dependency_overrides[require_user] = lambda: user
    try:
        yield TestClient(app), user, tmp_path
    finally:
        app.dependency_overrides.clear()


def test_agent_policy_validation_and_runtime_enforcement(env, public_knowledge):
    client, user, tmp_path = env
    # Candidate denied admin policy access
    assert client.get("/api/admin/agent-policy").status_code == 403

    user.role = "admin"
    initial = client.get("/api/admin/agent-policy")
    assert initial.status_code == 200
    assert initial.json()["intern"]["max_follow_ups"] == 2

    # Invalid difficulty ratio sum != 100 -> 422
    bad = initial.json()
    bad["intern"]["easy_ratio"] = 90
    assert (
        client.put("/api/admin/agent-policy", json=bad, headers=ORIGIN).status_code
        == 422
    )

    updated_payload = {
        "intern": {
            "level": "intern",
            "easy_ratio": 60,
            "medium_ratio": 30,
            "hard_ratio": 10,
            "default_duration_min": 25,
            "max_duration_min": 60,
            "max_follow_ups": 1,
            "hint_threshold": 1,
            "coding_budget_min": 5,
        },
        "junior": {
            "level": "junior",
            "easy_ratio": 10,
            "medium_ratio": 50,
            "hard_ratio": 40,
            "default_duration_min": 45,
            "max_duration_min": 120,
            "max_follow_ups": 3,
            "hint_threshold": 2,
            "coding_budget_min": 10,
        },
    }
    res = client.put(
        "/api/admin/agent-policy", json=updated_payload, headers=ORIGIN
    )
    assert res.status_code == 200
    assert res.json()["intern"]["max_follow_ups"] == 1
    assert AgentPolicyStore(tmp_path).read().junior.max_follow_ups == 3

    # Verify engine respects state.max_follow_ups == 1 and hint_threshold == 1
    names = {k: c.name_vi for k, c in public_knowledge.competencies.items()}
    plan = plan_interview(
        ManualRequest(role="backend", target_level="intern", duration_min=20),
        names,
        list(public_knowledge.questions.values()),
        lambda q: list(public_knowledge.questions),
    )
    state = start(plan, public_knowledge.questions, 1000.0)
    state.max_follow_ups = 1
    state.hint_threshold = 1
    def clock() -> float:
        return 1010.0
    answer_turn(state, "ngắn", None, clock)
    assert state.decision.action == "clarify"
    assert "Gợi ý hướng mở rộng" in state.decision.utterance
    first_qid = state.question.question_id
    answer_turn(state, "vẫn ngắn", None, clock)
    assert state.decision.action in {"next_question", "next_section", "end"}
    if state.decision.action != "end":
        assert state.question.question_id != first_qid


def test_candidate_cv_jd_library_and_owner_isolation(env):
    client, user, _ = env
    cv_res = client.post(
        "/api/profiles/cvs",
        json={
            "title": "CV Backend 2026",
            "format": "text",
            "content_text": "Kinh nghiệm Python FastAPI, PostgreSQL index, REST API design và Redis cache.",
        },
        headers=ORIGIN,
    )
    assert cv_res.status_code == 201
    cv_id = cv_res.json()["cv_id"]

    job_res = client.post(
        "/api/profiles/jobs",
        json={
            "title": "Backend Intern",
            "company": "Acme Tech",
            "role": "backend",
            "target_level": "intern",
            "jd_text": "Thiết kế REST API với FastAPI, tối ưu truy vấn SQL PostgreSQL và viết unit test.",
            "cv_id": cv_id,
        },
        headers=ORIGIN,
    )
    assert job_res.status_code == 201
    job = job_res.json()
    assert job["match"] is not None
    assert 0 <= job["match"]["score"] <= 100

    note_res = client.post(
        "/api/profiles/notes",
        json={
            "title": "Order Service",
            "tech_stack": ["Python", "FastAPI", "PostgreSQL"],
            "summary": "Xây dựng dịch vụ xử lý đơn hàng chịu tải cao.",
            "highlights": ["Giảm p95 latency 40% nhờ composite index"],
        },
        headers=ORIGIN,
    )
    assert note_res.status_code == 201
    note_id = note_res.json()["note_id"]

    lib = client.get("/api/profiles/library").json()
    assert len(lib["cvs"]) == 1
    assert len(lib["jobs"]) == 1
    assert len(lib["project_notes"]) == 1

    # Another candidate sees an empty library and cannot delete user 1's records
    first_owner = user.id
    user.id = uuid4()
    other_lib = client.get("/api/profiles/library").json()
    assert other_lib["cvs"] == []
    assert other_lib["jobs"] == []
    assert client.delete(f"/api/profiles/cvs/{cv_id}", headers=ORIGIN).status_code == 404
    assert client.delete(f"/api/profiles/notes/{note_id}", headers=ORIGIN).status_code == 404

    user.id = first_owner
    assert client.delete(f"/api/profiles/jobs/{job['job_id']}", headers=ORIGIN).status_code == 204
    assert client.delete(f"/api/profiles/cvs/{cv_id}", headers=ORIGIN).status_code == 204
    assert client.delete(f"/api/profiles/notes/{note_id}", headers=ORIGIN).status_code == 204


def test_quick_practice_hides_raw_questions_and_runs_coding_drill(env, monkeypatch):
    client, _, _ = env
    topics_res = client.get("/api/quick-practice/topics")
    assert topics_res.status_code == 200
    topics = topics_res.json()
    assert len(topics) >= 5
    # Verify NO raw question text, rubrics or follow_up_hints leak in topics endpoint
    raw_body = topics_res.text
    assert "follow_up_hints" not in raw_body
    assert "expected_signals" not in raw_body
    assert "question_id" not in raw_body

    comp_id = topics[0]["competency_id"]
    role = topics[0]["role"]
    start_res = client.post(
        "/api/quick-practice/start",
        json={
            "consent": True,
            "role": role,
            "target_level": "intern",
            "competency_ids": [comp_id],
            "difficulty": "all",
            "question_type": "all",
            "duration_min": 10,
        },
        headers=ORIGIN,
    )
    assert start_res.status_code == 201
    session = start_res.json()
    assert session["interview_round"] == "quick_drill"
    assert session["coding_enabled"] is False

    # Coding drill library exposes ONLY public fields
    coding_res = client.get("/api/quick-practice/coding")
    assert coding_res.status_code == 200
    assert "hidden_tests" not in coding_res.text
    assert "reference_solution" not in coding_res.text
    task_id = coding_res.json()["tasks"][0]["meta"]["task_id"]

    # Mock sandbox with 1 failed test case -> should appear in /api/practice/mistakes
    def fake_detailed(task, code, cases, *args, **kwargs):
        trace = kwargs.get("trace")
        if trace:
            trace.record("sandbox", "ok", 0.0)
        return (
            Results(passed=1, failed=1, runtime_ms=42),
            [
                CaseOutcome(case_id=cases[0].id, status="passed"),
                CaseOutcome(case_id="case_fail", status="failed"),
            ],
        )

    monkeypatch.setattr(quick_practice, "run_code_in_sandbox_detailed", fake_detailed)
    run_res = client.post(
        f"/api/quick-practice/coding/{task_id}/run",
        json={"code": "def add_item(v, items=[]):\n    items.append(v)\n    return items"},
        headers=ORIGIN,
    )
    assert run_res.status_code == 200
    assert run_res.json()["results"]["failed"] == 1
    assert run_res.json()["attempt"]["failed_cases"] == ["case_fail"]

    mistakes = client.get("/api/practice/mistakes").json()
    assert len(mistakes["coding_mistakes"]) == 1
    assert mistakes["coding_mistakes"][0]["source"] == "drill"
    assert mistakes["coding_mistakes"][0]["failed_cases"] == ["case_fail"]


def test_admin_coding_verify_and_operations_monitoring(env, monkeypatch):
    client, user, tmp_path = env

    # Start a mock interview with HR/Behavioral round and report an issue as candidate
    start_res = client.post(
        "/api/practice/start",
        json={
            "consent": True,
            "interview_round": "hr_behavioral",
            "request": {
                "role": "backend",
                "target_level": "intern",
                "duration_min": 15,
            },
            "coding": {"enabled": False, "difficulty": "easy"},
        },
        headers=ORIGIN,
    )
    assert start_res.status_code == 201
    sid = start_res.json()["session_id"]
    assert start_res.json()["interview_round"] == "hr_behavioral"

    detail = client.get(f"/api/practice/{sid}/detail")
    assert detail.status_code == 200
    assert detail.json()["interview_round"] == "hr_behavioral"

    report_res = client.post(
        "/api/practice/reports",
        json={
            "target_type": "question",
            "target_id": start_res.json()["question_id"],
            "category": "unclear_prompt",
            "description": "Đề câu hỏi thiếu ngữ cảnh về giới hạn hệ thống.",
        },
        headers=ORIGIN,
    )
    assert report_res.status_code == 201
    report_id = report_res.json()["report_id"]

    # Record a synthetic model trace so ops metrics reflect tokens/cost
    run = Run(tmp_path)
    run.record(
        "model",
        "ok",
        0.0,
        prompt_tokens=300,
        completion_tokens=120,
        cost_usd=0.0025,
    )

    # Switch to Admin for Coding Verify & Operations
    user.role = "admin"
    tasks_res = client.get("/api/admin/coding-tasks")
    assert tasks_res.status_code == 200
    first_task = tasks_res.json()[0]
    assert first_task["reference_solution"]
    assert len(first_task["hidden_tests"]) >= 1

    # Create a custom coding task and verify it with mocked sandbox
    create_res = client.post(
        "/api/admin/coding-tasks",
        json={
            "task_id": "ct-custom-sum",
            "title": "Tổng hai số",
            "language": "python",
            "entrypoint": "two_sum_val",
            "difficulty": "easy",
            "est_minutes": 5,
            "statement": "Trả về tổng a + b.",
            "starter_code": "def two_sum_val(a, b):\n    return 0\n",
            "public_tests": [{"id": "s1", "input": [1, 2], "expected": 3}],
            "hidden_tests": [
                {"id": "h1", "category": "edge", "input": [-5, 5], "expected": 0}
            ],
            "reference_solution": "def two_sum_val(a, b):\n    return a + b\n",
            "published": False,
        },
        headers=ORIGIN,
    )
    assert create_res.status_code == 201

    def ok_verify(task, code, cases, *args, **kwargs):
        trace = kwargs.get("trace")
        if trace:
            trace.record("sandbox", "ok", 0.0)
        return (
            Results(passed=len(cases), runtime_ms=18),
            [CaseOutcome(case_id=c.id, status="passed") for c in cases],
        )

    monkeypatch.setattr(bank_api, "run_code_in_sandbox_detailed", ok_verify)
    verify_res = client.post(
        "/api/admin/coding-tasks/ct-custom-sum/verify",
        json={},
        headers=ORIGIN,
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["verified"] is True
    assert verify_res.json()["verified_at"] is not None

    # Sandbox unavailable returns clean 503
    def broken_verify(*args, **kwargs):
        raise SandboxUnavailable

    monkeypatch.setattr(bank_api, "run_code_in_sandbox_detailed", broken_verify)
    assert (
        client.post(
            "/api/admin/coding-tasks/ct-custom-sum/verify", json={}, headers=ORIGIN
        ).status_code
        == 503
    )

    # Operations overview aggregates session quality, LLM cost, sandbox runs & reports
    ops = client.get("/api/admin/operations")
    assert ops.status_code == 200
    data = ops.json()
    assert data["total_sessions"] >= 1
    assert data["prompt_tokens"] == 300
    assert data["completion_tokens"] == 120
    assert data["sandbox_runs"] >= 2
    assert data["open_reports"] == 1

    # Admin resolves the report
    patch_res = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"status": "resolved", "admin_note": "Đã bổ sung ngữ cảnh câu hỏi."},
        headers=ORIGIN,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "resolved"
    assert client.get("/api/admin/operations").json()["open_reports"] == 0


def test_level_policy_model_constraints():
    with pytest.raises(ValueError):
        AgentPolicy(
            intern=LevelPolicy(
                level="intern",
                easy_ratio=50,
                medium_ratio=30,
                hard_ratio=10,
                default_duration_min=30,
                max_duration_min=60,
                max_follow_ups=2,
                hint_threshold=1,
                coding_budget_min=5,
            ),
            junior=LevelPolicy(
                level="junior",
                easy_ratio=20,
                medium_ratio=50,
                hard_ratio=30,
                default_duration_min=45,
                max_duration_min=90,
                max_follow_ups=2,
                hint_threshold=1,
                coding_budget_min=10,
            ),
        )
