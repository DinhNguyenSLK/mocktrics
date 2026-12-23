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


def test_anonymous_and_invalid_requests(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "test-only")
    monkeypatch.setenv("APP_WEB_ORIGIN", ORIGIN)
    client = TestClient(app)
    assert client.get("/api/questions").status_code == 401
    assert client.get("/api/recruiters").status_code == 401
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


def test_staff_lifecycle(workspace):
    origin, credentials = workspace
    admin = TestClient(app, headers={"origin": origin})
    member = TestClient(app, headers={"origin": origin})
    login = admin.post("/api/session", json=credentials)
    assert login.status_code == 204
    assert "HttpOnly" in login.headers["set-cookie"]
    assert login.headers["cache-control"] == "no-store"
    account = {"email": "recruiter@example.org", "password": uuid4().hex}
    new = {"name": "Example Recruiter", **account}
    assert admin.post("/api/recruiters", json=new).status_code == 204
    assert admin.post("/api/recruiters", json=new).status_code == 409
    assert member.post("/api/session", json=account).status_code == 204
    assert member.get("/api/recruiters").status_code == 403
    assert member.post("/api/recruiters", json=new).status_code == 403
    bank = member.get("/api/questions")
    assert len(bank.json()["questions"]) == 203
    assert all(
        word not in bank.text for word in ("expected_signals", "rubric", "hidden_tests")
    )
    users = admin.get("/api/recruiters")
    assert "password" not in users.text
    url = "/api/recruiters/" + users.json()[0]["id"]
    assert admin.patch(url, json={"version": 1, "name": "Updated"}).status_code == 204
    assert admin.patch(url, json={"version": 1, "active": False}).status_code == 409
    assert admin.patch(url, json={"version": 2, "active": False}).status_code == 204
    assert member.get("/api/session").status_code == 401
    assert member.post("/api/session", json=account).status_code == 401
    assert admin.patch(url, json={"version": 3, "active": True}).status_code == 204
    assert member.post("/api/session", json=account).status_code == 204
    next_password = uuid4().hex
    assert (
        admin.patch(url, json={"version": 4, "password": next_password}).status_code
        == 204
    )
    assert member.get("/api/session").status_code == 401
    assert member.post("/api/session", json=account).status_code == 401
    account["password"] = next_password
    assert member.post("/api/session", json=account).status_code == 204
    assert (
        member.post(
            "/api/password", json={"current": next_password, "new": uuid4().hex}
        ).status_code
        == 204
    )
    assert member.get("/api/session").status_code == 401
    assert admin.delete("/api/session").status_code == 204
    assert admin.get("/api/session").status_code == 401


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
