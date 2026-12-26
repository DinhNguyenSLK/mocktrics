"""Grade observations on the host. Keep expected values out of the container."""

import json
from collections.abc import Callable, Sequence
from time import monotonic

from mocktrics.knowledge.schemas import Case, HiddenCase, Record, Task

from .docker import SandboxUnavailable, execute


class Results(Record):
    passed: int = 0
    failed: int = 0
    errors: int = 0
    timeout: int = 0
    stdout_truncated: bool = False
    runtime_ms: int = 0


def _launch(task, payload, run):
    for attempt in range(3):
        try:
            return run(task, payload)
        except SandboxUnavailable:
            if attempt == 2:
                raise


def _compare(output: str, expected) -> str:
    try:
        value = json.loads(output.strip().splitlines()[-1])
        if not isinstance(value, dict) or "actual" not in value:
            return "error"
        if value.get("valid") is not True:
            return "failed"
        actual = json.dumps(value["actual"], sort_keys=True, allow_nan=False)
        return "passed" if actual == json.dumps(expected, sort_keys=True) else "failed"
    except (IndexError, ValueError, RecursionError):
        return "error"


def run_code_in_sandbox(
    task: Task,
    code: str,
    cases: Sequence[Case],
    run: Callable = execute,
    *,
    before_case: Callable[[], None] | None = None,
) -> Results:
    result = Results()
    started = monotonic()
    for case in cases:
        if before_case:
            before_case()
        payload = json.dumps(
            {
                "code": code,
                "entrypoint": task.entrypoint,
                "input": case.input,
                "check": case.check if isinstance(case, HiddenCase) else None,
            }
        )
        status, output, truncated = _launch(task, payload, run)
        result.stdout_truncated |= truncated
        if status == "ok":
            status = _compare(output, case.expected)
        if status == "passed":
            result.passed += 1
        elif status == "failed":
            result.failed += 1
        elif status == "timeout":
            result.timeout += 1
        else:
            result.errors += 1
    result.runtime_ms = round((monotonic() - started) * 1000)
    return result
