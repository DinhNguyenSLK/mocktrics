import os
import sqlite3

import pytest

from mocktrics.coding.docker import command
from mocktrics.coding.grading import hidden_cases
from mocktrics.coding.sandbox import SandboxUnavailable, run_code_in_sandbox
from mocktrics.core.trace import Run
from mocktrics.knowledge.schemas import Case, Limits, PublicTask, Task


@pytest.fixture
def task():
    return Task(
        task_id="demo",
        title="Example",
        role="backend",
        level="intern",
        competency_id="backend.demo",
        language="python",
        entrypoint="solve",
        limits=Limits(time_s_per_test=10, memory_mb=256, network=False),
        public_tests="public_tests.json",
        discussion_prompts=["Why?"],
    )


def test_only_inputs_enter_container(task):
    cases = [Case(id="private_id", input=[1], expected="secret")]

    def execute(meta, payload):
        assert "secret" not in payload and "private_id" not in payload
        return "ok", '{"actual":"secret","valid":true}', False

    result = run_code_in_sandbox(task, "def solve(x): return x", cases, execute)
    assert result.passed == 1
    assert "secret" not in result.model_dump_json()


def test_launch_failures_do_not_count_against_candidate(task):
    calls = []

    def offline(*args):
        calls.append(1)
        raise SandboxUnavailable

    with pytest.raises(SandboxUnavailable):
        run_code_in_sandbox(
            task, "pass", [Case(id="case", input=[], expected=None)], offline
        )
    assert len(calls) == 3


def test_sandbox_limits_are_set_before_the_image(task):
    args = command(task, "demo")
    options = args[: args.index("python:3.12-slim-bookworm")]
    assert {
        "--read-only",
        "--cap-drop=ALL",
        "--cpus=1",
        "--network=none",
        "--user=65534:65534",
        "--pids-limit=64",
        "--security-opt=no-new-privileges",
        "--pull=never",
        "--log-driver=none",
    } <= set(options)
    assert options[options.index("--memory") + 1] == "256m"
    assert not any(arg.startswith(("--mount", "--volume", "-v")) for arg in options)


def test_hidden_reader_records_access_and_keeps_payload_private(task, tmp_path):
    folder = tmp_path / "private" / "coding_tasks" / task.task_id
    folder.mkdir(parents=True)
    (folder / "hidden_tests.json").write_text(
        '[{"id":"private_marker","category":"edge","input":[],"expected":42}]'
    )
    exercise = PublicTask(meta=task, statement="Example", starter="pass", tests=[])
    run = Run(tmp_path)
    assert len(hidden_cases(tmp_path, exercise, run)) == 1
    with sqlite3.connect(tmp_path / "audit.sqlite3") as db:
        assert db.execute("SELECT tool,allowed FROM tool_access").fetchone() == (
            "get_hidden_tests",
            1,
        )
    assert (
        "private_marker"
        not in (tmp_path / "traces" / f"{run.run_id}.jsonl").read_text()
    )


@pytest.mark.skipif(
    os.getenv("MOCKTRICS_TEST_DOCKER") != "1", reason="requires local sandbox images"
)
@pytest.mark.parametrize(
    ("body", "outcome"),
    [
        ("return x", "passed"),
        ("return False", "failed"),
        ("return (", "errors"),
        ("while True: pass", "timeout"),
        ('open("/write-test","w")', "errors"),
        (
            'import socket; return [n for i,n in socket.if_nameindex()]==["lo"]',
            "passed",
        ),
        ('print("x"*70000); return x', "errors"),
    ],
)
def test_docker_python(task, body, outcome):
    task.limits.time_s_per_test = 2
    result = run_code_in_sandbox(
        task,
        "def solve(x):\n    " + body,
        [Case(id="sample", input=[True], expected=True)],
    )
    assert getattr(result, outcome) == 1
    assert result.stdout_truncated == body.startswith("print")


@pytest.mark.skipif(
    os.getenv("MOCKTRICS_TEST_DOCKER") != "1", reason="requires local sandbox images"
)
def test_docker_javascript(task):
    task.language = "javascript"
    result = run_code_in_sandbox(
        task,
        "module.exports = {solve: x => x + 1};",
        [
            Case(id="first", input=[1], expected=2),
            Case(id="second", input=[3], expected=3),
        ],
    )
    assert (result.passed, result.failed) == (1, 1)
