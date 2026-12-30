import pytest

from evals.live import Budget, metrics


def test_capacity_released_after_error(monkeypatch):
    from uuid import uuid4

    from fastapi import HTTPException

    from mocktrics.api.grading import reserve

    monkeypatch.setenv("APP_GRADING_CONCURRENCY", "1")
    first, second = uuid4(), uuid4()
    with pytest.raises(HTTPException) as error, reserve(first), reserve(second):
        pytest.fail("Concurrent grading exceeded configured limit")
    assert error.value.status_code == 503
    with reserve(second):
        pass


def test_limit_includes_retries_and_missing_cost_is_unknown():
    budget = Budget(1)
    budget.reserve()
    with pytest.raises(RuntimeError):
        budget.reserve()
    result = metrics(
        [
            {
                "prompt_tokens": 2,
                "completion_tokens": 3,
                "cost_usd": None,
                "status": "ok",
            }
        ],
        [22],
    )
    assert result["input"] == 2 and result["output"] == 3
    assert result["usd"] is None
    assert result["p95_ms"] == 22
