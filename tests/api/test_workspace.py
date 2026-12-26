"""Exercise the real app boundaries. Database cases use an isolated schema."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from mocktrics.accounts.database import Settings
from mocktrics.accounts.setup import SetupSettings, initialize
from mocktrics.api.app import app

ORIGIN = "http://localhost:3000"


def test_recruitment_endpoints_are_removed(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "test-only")
    monkeypatch.setenv("APP_WEB_ORIGIN", ORIGIN)
    client = TestClient(app, headers={"origin": ORIGIN})
    key = uuid4()
    for path in ("recruiters", "recruitment", f"applications/{key}/report"):
        assert client.get(f"/api/{path}").status_code == 404
    for path in (
        "recruiters",
        "jobs",
        f"jobs/{key}/applications",
        f"applications/{key}/invitation",
        f"applications/{key}/decision",
        f"applications/{key}/report",
        "assessment",
        "assessment/start",
        "assessment/answers",
    ):
        assert client.post(f"/api/{path}", json={}).status_code == 404


@pytest.mark.skipif(
    os.getenv("MOCKTRICS_TEST_BROWSER") != "1",
    reason="requires built Next app on localhost:3000",
)
def test_browser_delivery(workspace, tmp_path, monkeypatch):
    """Run the real HTTP stack with deterministic AI and no provider credentials."""
    import socket
    import subprocess
    import threading
    import time

    import uvicorn

    from evals.grading import synthetic_lookup
    from mocktrics.api import grading, interviews, practice
    from mocktrics.api.questions import Catalog
    from mocktrics.grading.models import Assessment
    from mocktrics.profiling import privacy

    monkeypatch.setenv("MOCKTRICS_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(privacy, "_entities", lambda text: [])
    question = next(
        q for q in interviews.knowledge().questions.values() if q.role == "backend"
    )
    bank = Catalog(questions=[question], competencies={question.competency_id: "Test"})
    monkeypatch.setattr(practice, "catalog", lambda: (1, bank))

    def lookup(qid):
        record = synthetic_lookup(qid)
        record["rubric"]["competency_id"] = question.competency_id
        return record

    def evaluate(plan, turns, run, *, revision=None):
        ref = {"turn_id": 1, "quote": "cache"}
        assessment = Assessment.model_validate(
            {
                "questions": [
                    {
                        "question_id": question.question_id,
                        "attempt": ref,
                        "signals": [{**ref, "signal_id": "cache"}],
                        "mistakes": [],
                        "qualities": [],
                    }
                ]
            }
        )
        return grading.grade(plan, turns, lookup, lambda data: assessment)

    monkeypatch.setattr(grading, "evaluate", evaluate)
    monkeypatch.setattr(
        interviews,
        "process_answer",
        lambda key, state, text: interviews.answer_turn(
            state, text, None, interviews.time
        ),
    )
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 8001))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            env = {
                **os.environ,
                "MOCKTRICS_E2E_ORIGIN": workspace[0],
            }
            subprocess.run(
                [
                    "node",
                    "node_modules/@playwright/test/cli.js",
                    "test",
                    "delivery.spec.ts",
                    "--workers=1",
                ],
                cwd="web",
                env=env,
                check=True,
                timeout=240,
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def test_anonymous_and_invalid_requests(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "test-only")
    monkeypatch.setenv("APP_WEB_ORIGIN", ORIGIN)
    client = TestClient(app)
    assert client.get("/api/questions").status_code == 401
    assert client.get("/api/competencies").status_code == 401
    assert client.post("/api/session", json={}).status_code == 403
    client.headers["origin"] = ORIGIN
    error = client.post("/api/session", json={"password": "private_marker"})
    assert error.status_code == 422
    assert "private_marker" not in error.text


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch):
    if os.getenv("MOCKTRICS_TEST_ACCOUNTS") != "1":
        pytest.skip("requires the local accounts database")
    from mocktrics.accounts.database import settings

    settings.cache_clear()
    config = SetupSettings()
    schema = sql.Identifier("test_" + uuid4().hex)
    connect = Settings.connect

    def isolated(self, **kwargs):
        db = connect(self, **kwargs)
        db.execute(sql.SQL("SET search_path TO {}").format(schema))
        return db

    with connect(config, owner_password=config.owner_password) as owner:
        owner.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        owner.execute(
            sql.SQL("GRANT USAGE ON SCHEMA {} TO mocktrics_app").format(schema)
        )
    monkeypatch.setattr(Settings, "connect", isolated)
    try:
        initialize(config, tmp_path)
        initialize(config, tmp_path)
        email, password = (
            (tmp_path / "admin.txt").read_text(encoding="utf-8").splitlines()
        )
        yield config.web_origin, {"email": email, "password": password}
    finally:
        with connect(config, owner_password=config.owner_password) as owner:
            owner.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
        settings.cache_clear()


def test_admin_can_read_question_bank(workspace, monkeypatch):
    from mocktrics.api import practice, questions

    monkeypatch.setattr(practice, "catalog", lambda: (1, questions.catalog()))
    origin, credentials = workspace
    admin = TestClient(app, headers={"origin": origin})
    login = admin.post("/api/session", json=credentials)
    assert login.status_code == 204
    assert "HttpOnly" in login.headers["set-cookie"]
    assert login.headers["cache-control"] == "no-store"
    bank = admin.get("/api/questions")
    assert bank.status_code == 200
    assert bank.json()["questions"]
    assert all(
        word not in bank.text for word in ("expected_signals", "rubric", "hidden_tests")
    )
    assert admin.delete("/api/session").status_code == 204
    assert admin.get("/api/session").status_code == 401


def test_candidate_registration_and_access(workspace):
    origin, _ = workspace
    member = TestClient(app, headers={"origin": origin})
    credentials = {"email": "candidate@example.org", "password": uuid4().hex}
    registration = {"name": "Example Candidate", **credentials}
    elevated = member.post("/api/register", json={**registration, "role": "admin"})
    assert elevated.status_code == 422
    created = member.post("/api/register", json=registration)
    assert created.status_code == 201
    assert credentials["password"] not in created.text
    assert member.post("/api/register", json=registration).status_code == 409
    assert member.post("/api/session", json=credentials).status_code == 204
    assert member.get("/api/session").json()["role"] == "candidate"
    assert member.get("/api/questions").status_code == 403
    assert member.get("/api/admin/bank").status_code == 403
    assert member.get("/api/recruiters").status_code == 404
    assert member.get("/api/competencies").status_code == 200
    assert member.get("/api/practice").status_code == 200
    next_password = uuid4().hex
    changed = member.post(
        "/api/password", json={"current": credentials["password"], "new": next_password}
    )
    assert changed.status_code == 204
    assert member.get("/api/session").status_code == 401
    assert member.post("/api/session", json=credentials).status_code == 401
    credentials["password"] = next_password
    assert member.post("/api/session", json=credentials).status_code == 204


def test_login_throttle(workspace):
    origin, credentials = workspace
    client = TestClient(app, headers={"origin": origin})
    for _ in range(Settings().login_limit):
        assert (
            client.post(
                "/api/session", json={**credentials, "password": "wrong"}
            ).status_code
            == 401
        )
    assert client.post("/api/session", json=credentials).status_code == 401


def test_admin_candidate_management(workspace):
    origin, credentials = workspace
    admin = TestClient(app, headers={"origin": origin})
    member = TestClient(app, headers={"origin": origin})
    path = "/api/admin/candidates"
    assert admin.get(path).status_code == 401
    assert admin.post("/api/session", json=credentials).status_code == 204
    assert admin.get("/api/practice").status_code == 403
    assert admin.post("/api/practice/start", json={}).status_code == 403
    assert admin.get(f"/api/interviews/{uuid4()}").status_code == 403
    login = {"email": "learner@example.org", "password": uuid4().hex}
    assert (
        member.post("/api/register", json={"name": "Demo", **login}).status_code == 201
    )
    assert member.post("/api/session", json=login).status_code == 204
    assert member.get(path).status_code == 403
    [account] = admin.get(path).json()
    assert set(account) == {
        "id",
        "email",
        "name",
        "active",
        "created_at",
        "last_login",
        "version",
    }
    url = f"{path}/{account['id']}"
    change = {"version": account["version"], "name": "New"}
    assert member.patch(url, json=change).status_code == 403
    assert admin.patch(url, json=change | {"password": "forbidden"}).status_code == 422
    admin_id = admin.get("/api/session").json()["id"]
    assert admin.patch(f"{path}/{admin_id}", json=change).status_code == 409
    assert admin.patch(url, json=change).status_code == 204
    assert admin.patch(url, json=change).status_code == 409
    assert member.get("/api/session").json()["name"] == "New"
    for active in (False, True):
        [row] = admin.get(path).json()
        assert (
            admin.patch(
                url, json={"version": row["version"], "active": active}
            ).status_code
            == 204
        )
        assert member.get("/api/session").status_code == 401
        assert member.post("/api/session", json=login).status_code == (
            204 if active else 401
        )
