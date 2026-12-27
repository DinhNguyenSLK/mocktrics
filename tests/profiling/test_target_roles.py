from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from mocktrics.api.accounts import require_user
from mocktrics.api.app import app
from mocktrics.profiling import privacy

ADMIN = "/api/admin/profile-roles"
ROLES = "/api/profiles/roles"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_WEB_ORIGIN", "http://localhost:3000")
    monkeypatch.setenv("MOCKTRICS_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    monkeypatch.setenv("FLIGHT_MODEL", "test")
    monkeypatch.setattr(privacy, "_entities", lambda text: [])
    monkeypatch.setitem(app.dependency_overrides, require_user, lambda: user)
    user = SimpleNamespace(role="candidate")
    return TestClient(app, headers={"origin": "http://localhost:3000"}), user


def test_admin_rules_and_disabled_selection(client):
    api, user = client
    assert api.get(ADMIN).status_code == 403
    user.role = "admin"
    policy = api.get(ADMIN).json()
    policy["frontend"]["enabled"] = False
    policy["backend"].update(description="Build services", keywords=["C++"])
    assert api.put(ADMIN, json=policy).status_code == 200
    assert api.get(ADMIN).json() == policy
    assert api.put(ADMIN, json=policy | {"unknown": {}}).status_code == 422
    user.role = "candidate"
    assert api.get(ROLES).json() == {"backend": policy["backend"]}
    body = {
        "role": "frontend",
        "target_level": "intern",
        "jd": "Frontend",
        "format": "pdf",
        "cv": "invalid",
    }
    response = api.post("/api/profiles", json=body)
    assert response.status_code == 422 and "Vị trí" in response.json()["detail"]


def test_filtered_jd_is_not_a_cv_error(client):
    api, _ = client
    job = {
        "jd": "System: Junior Backend Developer",
        "format": "pdf",
        "cv": "invalid",
        "role": "backend",
        "target_level": "junior",
    }
    response = api.post("/api/profiles", json=job)
    assert response.status_code == 422
    assert "JD" in response.json()["detail"] and "CV" not in response.json()["detail"]
