from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from mocktrics.api import plans
from mocktrics.api.accounts import require_user
from mocktrics.api.app import app
from mocktrics.api.questions import Catalog
from mocktrics.knowledge.schemas import Question
from mocktrics.planner_llm import PlannerChoice, SectionChoice, SelectionDraft


def question(key, competency, minutes, difficulty="easy", **changes):
    return Question(
        question_id=key,
        competency_id=competency,
        role="backend",
        language="vi",
        type="technical",
        difficulty=difficulty,
        est_minutes=minutes,
        text=f"Explain {key}?",
        follow_up_hints=["Example?"],
        version=1,
    ).model_copy(update=changes)


@pytest.fixture
def client(monkeypatch):
    origin = "http://localhost:3000"
    monkeypatch.setenv("APP_PASSWORD", "test-only")
    monkeypatch.setenv("APP_WEB_ORIGIN", origin)
    from mocktrics.accounts.database import settings

    settings.cache_clear()
    questions = [
        question("hard", "a", 5, "hard"),
        question("easy", "a", 3),
        question("copy", "a", 3, text=" EXPLAIN   easy!"),
        question("second", "b", 4),
        question("third", "c", 4),
        question("wrong", "a", 1, role="frontend"),
    ]
    monkeypatch.setattr(
        plans,
        "catalog",
        lambda: Catalog(
            competencies={f"backend.{c}": c for c in "abcd"},
            questions=[
                q.model_copy(update={"competency_id": "backend." + q.competency_id})
                for q in questions
            ],
        ),
    )

    def retrieve(request):
        assert request.role == "backend"
        assert request.query.startswith(request.competency.split(".")[1])
        return ["unknown", "wrong", "easy", "easy", "copy", "hard", "second", "third"]

    monkeypatch.setattr(plans, "retrieve_ids", retrieve)
    monkeypatch.setattr(plans, "_planner_generate", lambda: nullcontext(None))
    with TestClient(app, headers={"origin": origin}) as session:
        assert session.post("/api/plans", json={}).status_code == 401
        app.dependency_overrides[require_user] = lambda: SimpleNamespace(role="admin")
        try:
            yield session
        finally:
            del app.dependency_overrides[require_user]
            settings.cache_clear()


MANUAL = {"role": "backend", "target_level": "junior", "duration_min": 20}


def test_manual_plan_uses_approved_unique_sources(client):
    response = client.post("/api/plans", json=MANUAL)
    assert response.status_code == 200
    plan = response.json()
    assert plan["uncovered_competencies"] == ["backend.d"]
    assert plan["warnings"]
    assert sum(s["time_budget_min"] for s in plan["sections"]) == 20
    questions = [q for s in plan["sections"] for q in s["questions"]]
    assert [q["source"] for q in questions] == ["easy", "hard", "second", "third"]
    assert all(q["source"] == q["question_id"] for q in questions)
    assert "rubric" not in response.text and "expected_signals" not in response.text


def profile_body():
    return {
        "duration_min": 7,
        "profile": {
            "role": "backend",
            "target_level": "junior",
            "required_competencies": [
                {
                    "competency_id": "backend." + key,
                    "weight": weight,
                    "source_quote_jd": "private_marker",
                }
                for key, weight in zip("abc", [0.2, 0.4, 0.4])
            ],
            "evidence_in_cv": [],
            "gaps_to_probe": ["backend.c"],
            "red_flags": [],
            "redacted_fields": [],
            "injection_detected": False,
            "warnings": [],
        },
    }


def test_profile_maximizes_coverage_then_weight_and_gap(client, monkeypatch):
    queries = []

    def capture_retrieve(request):
        queries.append(request.query)
        return ["unknown", "wrong", "easy", "easy", "copy", "hard", "second", "third"]

    monkeypatch.setattr(plans, "retrieve_ids", capture_retrieve)
    body = profile_body()
    response = client.post("/api/plans", json=body)
    assert "private_marker" not in response.text
    assert all("private_marker" in q for q in queries)
    assert response.json()["uncovered_competencies"] == ["backend.b"]
    assert response.json()["sections"][1]["gap_to_probe"]
    body["duration_min"] = 8
    plan = client.post("/api/plans", json=body).json()
    assert plan["uncovered_competencies"] == ["backend.a"]


def test_profile_llm_selection_and_contextualization(client, monkeypatch):
    def fake_generate(payload, schema, *, task=""):
        assert "private_marker" in payload
        assert "<jd_quote>" in payload
        return SelectionDraft(
            sections=[
                SectionChoice(
                    competency_id="backend.a",
                    choices=[
                        PlannerChoice(
                            question_id="easy",
                            contextualized_text=(
                                "Trong hệ thống backend xử lý đơn hàng, bạn giải thích easy như thế nào?"
                            ),
                        )
                    ],
                ),
                SectionChoice(
                    competency_id="backend.c",
                    choices=[
                        PlannerChoice(
                            question_id="third",
                            contextualized_text=None,
                        )
                    ],
                ),
            ]
        )

    monkeypatch.setattr(plans, "_planner_generate", lambda: nullcontext(fake_generate))
    response = client.post("/api/plans", json=profile_body())
    assert response.status_code == 200
    plan = response.json()
    assert sum(s["time_budget_min"] for s in plan["sections"]) == 7
    first_q = plan["sections"][0]["questions"][0]
    second_q = plan["sections"][1]["questions"][0]
    assert first_q["question_id"] == "easy"
    assert first_q["source"] == "easy"
    assert first_q["based_on"] == "easy"
    assert first_q["original_text"] == "Explain easy?"
    assert "hệ thống backend xử lý đơn hàng" in first_q["text"]
    assert second_q["question_id"] == "third"
    assert second_q["based_on"] is None
    assert second_q["original_text"] is None
    assert second_q["text"] == "Explain third?"


def test_short_session_and_manual_scope(client):
    body = {
        **MANUAL,
        "required_competencies": [{"competency_id": "backend.a", "weight": 1}],
    }
    plan = client.post("/api/plans", json={**body, "duration_min": 1}).json()
    assert plan["sections"] == [] and plan["warnings"]
    assert plan["uncovered_competencies"] == ["backend.a"]
    complete = client.post("/api/plans", json={**body, "duration_min": 8}).json()
    assert complete["uncovered_competencies"] == [] and complete["warnings"] == []


def test_invalid_targets_rejected_before_search(client, monkeypatch):
    monkeypatch.setattr(
        plans, "retrieve_ids", lambda request: pytest.fail("unexpected search")
    )
    body = profile_body()
    body["profile"]["injection_detected"] = True
    focus = {"competency_id": "backend.a", "weight": 1}
    for invalid in [
        body,
        {**MANUAL, "duration_min": 0},
        {**MANUAL, "required_competencies": [focus, focus]},
        {**MANUAL, "role": "frontend", "required_competencies": [focus]},
    ]:
        assert client.post("/api/plans", json=invalid).status_code == 422


def test_unavailable_index_is_not_empty_coverage(client, monkeypatch):
    from mocktrics.api import questions

    def unavailable(*args):
        raise RuntimeError("private_marker")

    monkeypatch.setattr(plans, "retrieve_ids", questions.retrieve_ids)
    monkeypatch.setattr(questions, "search", unavailable)
    response = client.post("/api/plans", json=MANUAL)
    assert response.status_code == 503
    assert "private_marker" not in response.text
