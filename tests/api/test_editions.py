"""Exercise editorial lifecycle, stale updates, access and practice snapshots."""

from contextlib import nullcontext
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from evals.grading import QUESTION, synthetic_lookup
from mocktrics.accounts.database import settings
from mocktrics.api import bank, practice
from mocktrics.api.accounts import Account, require_user
from mocktrics.api.app import app
from mocktrics.api.questions import Catalog
from mocktrics.knowledge import editions


@pytest.fixture
def editor(monkeypatch, tmp_path):
    monkeypatch.setenv("MOCKTRICS_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("APP_PASSWORD", "test-only")
    monkeypatch.setenv("RAG_EDITOR_PASSWORD", "test-only")
    settings.cache_clear()
    competency = "backend.demo"
    question = QUESTION.model_dump(exclude={"source", "based_on", "original_text"})
    pair = synthetic_lookup("demo")
    example = {
        "candidate_answer": "example",
        "grading_breakdown": {
            "matched_score": 2,
            "signals_found": [],
            "signals_missing": [],
            "common_mistakes_triggered": [],
            "rationale": "Example",
        },
    }
    pair["rubric"]["calibration_examples"] = {
        "reference_question": "demo",
        "expected_signals": pair["key"]["expected_signals"],
        "common_mistakes": ["example"],
        "level_2_example": example,
        "level_4_example": example,
    }
    snapshots = [
        editions.Edition(
            revision=1,
            questions=[question],
            keys={"demo": pair["key"]},
            rubrics={"synthetic": pair["rubric"]},
        )
    ]

    def current():
        return snapshots[-1].model_copy(deep=True)

    def publish(db, edition, actor):
        edition.check_links()
        snapshots.append(
            edition.model_copy(update={"revision": edition.revision + 1}, deep=True)
        )

    def catalog():
        return current().revision, Catalog(
            competencies={competency: "Demo"}, questions=current().questions
        )

    monkeypatch.setattr(editions, "current", current)
    monkeypatch.setattr(editions, "append", publish)
    monkeypatch.setattr(editions.Editor, "writer", lambda self: nullcontext())
    monkeypatch.setattr(bank, "catalog", lambda: catalog()[1])
    monkeypatch.setattr(practice, "catalog", catalog)
    user = Account(id=uuid4(), name="Admin", role="admin", email="test@example.org")
    monkeypatch.setitem(app.dependency_overrides, require_user, lambda: user)
    with TestClient(app, headers={"origin": settings().web_origin}) as client:
        yield client, user, snapshots
    settings.cache_clear()


def test_question_metadata_validation(editor):
    client, _, snapshots = editor
    data = client.get("/api/admin/bank").json()
    question = data["questions"][0]
    assert "level" not in question
    for invalid in (
        {"level": "intern"},
        {"difficulty": 0},
        {"difficulty": 1},
        {"difficulty": "extreme"},
    ):
        body = {
            "revision": data["revision"],
            "question": question | invalid,
            "key": data["keys"]["demo"],
        }
        assert client.put("/api/admin/questions/demo", json=body).status_code == 422
    assert len(snapshots) == 1


def test_publishing_only_affects_future_practice(editor):
    client, user, snapshots = editor
    body = {
        "consent": True,
        "request": {"role": "backend", "target_level": "junior", "duration_min": 5},
    }
    user.role = "candidate"
    old = client.post("/api/practice/start", json=body)
    user.role = "admin"
    assert old.status_code == 201
    data = client.get("/api/admin/bank").json()
    q = data["questions"][0]
    q.update(text="New question", difficulty="medium")
    key = data["keys"]["demo"]
    key["expected_signals"][0]["text"] = "Revised signal"
    edit = {"revision": 1, "question": q, "key": key}
    path = "/api/admin/questions/demo"
    assert client.put(path, json=edit).status_code == 204
    assert client.put(path, json=edit).status_code == 409
    assert snapshots[0].keys["demo"] != snapshots[1].keys["demo"]
    rubric = data["rubrics"]["synthetic"]
    rubric["scale"][0]["label"] = "Revised label"
    assert (
        client.put(
            "/api/admin/rubrics/synthetic", json={"revision": 2, "rubric": rubric}
        ).status_code
        == 204
    )
    assert snapshots[2].rubrics != snapshots[1].rubrics
    user.role = "candidate"
    fresh = client.post("/api/practice/start", json=body)
    assert fresh.status_code == 201
    fresh_url = "/api/interviews/" + fresh.json()["session_id"]
    fresh_q1 = client.post(
        fresh_url + "/answers", json={"turn": 1, "answer": "Em sẵn sàng"}
    )
    assert "New question" in fresh_q1.json()["decision"]["utterance"]
    user.role = "admin"
    assert client.delete(path + "?revision=3").status_code == 204
    user.role = "candidate"
    assert client.post("/api/practice/start", json=body).status_code == 422
    url = "/api/interviews/" + old.json()["session_id"]
    old_q1 = client.post(url + "/answers", json={"turn": 1, "answer": "Em sẵn sàng"})
    assert QUESTION.text in old_q1.json()["decision"]["utterance"]
    assert len(client.get("/api/practice").json()) == 2
    user.id = uuid4()
    user.role = "candidate"
    assert client.get("/api/practice").json() == []
    assert client.get(url).status_code == 404
    assert client.get("/api/admin/bank").status_code == 403
    assert client.put(path, json=edit).status_code == 403
    assert client.delete(path + "?revision=4").status_code == 403


def test_invalid_key_is_not_published(editor):
    client, _, snapshots = editor
    data = client.get("/api/admin/bank").json()
    key = data["keys"]["demo"]
    key["expected_signals"][0]["weight"] = "bonus"
    result = client.put(
        "/api/admin/questions/demo",
        json={"revision": 1, "question": data["questions"][0], "key": key},
    )
    assert result.status_code == 422
    assert len(snapshots) == 1
