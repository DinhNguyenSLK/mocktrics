import json

import httpx
import pytest
from pydantic import BaseModel, ValidationError

from mocktrics.config import ModelSettings
from mocktrics.core.trace import Run
from mocktrics.integrations.router import ModelError, Router


class Score(BaseModel, extra="forbid"):
    value: int


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:20128/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    monkeypatch.setenv("FLIGHT_MODEL", "fake")
    monkeypatch.delenv("MODEL_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setenv("MODEL_INPUT_COST_PER_MILLION_USD", "1")
    monkeypatch.setenv("MODEL_OUTPUT_COST_PER_MILLION_USD", "2")
    return ModelSettings(_env_file=None)


def test_secure_config(settings, monkeypatch):
    assert "test-secret" not in repr(settings)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://remote.invalid/v1")
    with pytest.raises(ValidationError):
        ModelSettings(_env_file=None)


def test_trace_and_redaction_before_call(settings, tmp_path):
    def respond(request):
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer test-secret"
        assert b"candidate@example.org" not in request.content
        assert b"[EMAIL]" in request.content
        assert request.extensions["timeout"]["read"] == 45
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"value":2}'}}],
                "usage": {"prompt_tokens": 2, "completion_tokens": 4},
            },
        )

    run = Run(tmp_path)
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        result = Router(settings, client).generate(
            run, "candidate@example.org sample", Score
        )
    assert result.value == 2
    trace = (tmp_path / "traces" / f"{run.run_id}.jsonl").read_text()
    assert all(word not in trace for word in ("test-secret", "candidate", "sample"))
    event = json.loads(trace)
    assert event["cost_usd"] == pytest.approx(0.00001)
    assert event["redacted_fields"] == ["email"]
    assert event["status"] == "ok"


@pytest.mark.parametrize("failure", ["timeout", "http", "empty", "schema"])
def test_safe_failure_without_retry(settings, tmp_path, failure):
    calls = []

    def respond(request):
        calls.append(request)
        if failure == "timeout":
            raise httpx.ReadTimeout("private_marker")
        if failure == "http":
            return httpx.Response(429, text="private_marker")
        if failure == "empty":
            return httpx.Response(200, json={"choices": []})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"value":"private_marker"}'}}]},
        )

    run = Run(tmp_path)
    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
        pytest.raises(ModelError) as error,
    ):
        Router(settings, client).generate(run, "private_marker", Score)
    assert len(calls) == 1
    trace = (tmp_path / "traces" / f"{run.run_id}.jsonl").read_text()
    assert "private_marker" not in trace + str(error.value)
    assert json.loads(trace)["status"] == "error"


def test_missing_prices_are_unknown(settings):
    assert (
        settings.model_copy(update={"model_input_cost_per_million_usd": None}).cost_usd(
            2, 4
        )
        is None
    )


def test_chat_with_tools_redacts_and_parses_tool_calls(settings, tmp_path):
    def respond(request):
        body = json.loads(request.content)
        assert body["tools"][0]["function"]["name"] == "search_cv_jd"
        assert "candidate@example.org" not in json.dumps(body["messages"])
        assert "[EMAIL]" in json.dumps(body["messages"])
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "search_cv_jd",
                                        "arguments": '{"query":"FastAPI"}',
                                    },
                                }
                            ],
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    run = Run(tmp_path)
    tools = [
        {
            "type": "function",
            "function": {"name": "search_cv_jd", "parameters": {"type": "object"}},
        }
    ]
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        reply = Router(settings, client).chat_with_tools(
            run,
            [
                {"role": "system", "content": "Interviewer"},
                {"role": "user", "content": "Contact candidate@example.org about FastAPI"},
            ],
            tools,
        )
    assert len(reply.tool_calls) == 1
    assert reply.tool_calls[0].function.name == "search_cv_jd"
    trace = json.loads((tmp_path / "traces" / f"{run.run_id}.jsonl").read_text())
    assert trace["status"] == "ok"
    assert trace["redacted_fields"] == ["email"]
