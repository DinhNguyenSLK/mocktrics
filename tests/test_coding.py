import json
import os
import sqlite3
from pathlib import Path

import pytest

from mocktrics.coding.docker import command
from mocktrics.coding.evaluator import evaluate_coding_submission, scan_hidden_leaks
from mocktrics.coding.grading import hidden_cases
from mocktrics.coding.models import Explanation, Submission
from mocktrics.coding.questions import (
    extract_code_lines,
    generate_explanation_question,
)
from mocktrics.coding.sandbox import Results, SandboxUnavailable, run_code_in_sandbox
from mocktrics.coding.skill import load_coding_skill
from mocktrics.core.trace import Run
from mocktrics.knowledge import load_public
from mocktrics.knowledge.schemas import Case, HiddenCase, Limits, PublicTask, Task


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
            'import socket; socket.create_connection(("1.1.1.1", 80), timeout=1); return x',
            "errors",
        ),
        (
            'import socket; return [n for i,n in socket.if_nameindex()]==["lo"]',
            "passed",
        ),
        ('print("x"*70000); return x', "errors"),
    ],
)
def test_docker_python(task, body, outcome):
    task.limits.time_s_per_test = 3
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
def test_docker_python_oom_classified_as_error(task):
    # Use the catalog 10s limit so cgroup OOM kills deterministically before timeout.
    task.limits.time_s_per_test = 10
    result = run_code_in_sandbox(
        task,
        "def solve(x):\n    data = bytearray(300 * 1024 * 1024)\n    return len(data)\n",
        [Case(id="oom", input=[True], expected=True)],
    )
    assert result.errors == 1 and result.timeout == 0 and result.passed == 0


@pytest.mark.skipif(
    os.getenv("MOCKTRICS_TEST_DOCKER") != "1", reason="requires local sandbox images"
)
def test_docker_javascript(task):
    task.language = "javascript"
    task.limits.time_s_per_test = 3
    result = run_code_in_sandbox(
        task,
        "module.exports = {solve: x => x + 1};",
        [
            Case(id="first", input=[1], expected=2),
            Case(id="second", input=[3], expected=3),
        ],
    )
    assert (result.passed, result.failed) == (1, 1)
    syntax = run_code_in_sandbox(
        task,
        "module.exports = {solve: x => (};",
        [Case(id="bad", input=[1], expected=2)],
    )
    assert syntax.errors == 1
    loop = run_code_in_sandbox(
        task,
        "module.exports = {solve: x => { while (true) {} }};",
        [Case(id="inf", input=[1], expected=2)],
    )
    assert loop.timeout == 1


def test_adaptive_questions_skip_boilerplate_and_use_verifier(catalog):
    js_task = catalog["ct-05"]
    js_code = "function appendItem(items, item) {\n  return [...items, item];\n}\n\nmodule.exports = { appendItem };\n"
    lines, syntax_err = extract_code_lines(js_code, "javascript")
    assert syntax_err is None
    assert any(line.number == 2 and not line.is_boilerplate for line in lines)
    assert all(
        line.is_boilerplate
        for line in lines
        if line.text in {"}", "module.exports = { appendItem };"}
    )

    q1 = generate_explanation_question(
        js_task, js_code, Results(passed=2), "complexity"
    )
    assert q1.line == 2
    assert "Dòng 2" in q1.prompt
    assert "module.exports" not in q1.prompt and "`}`" not in q1.prompt

    # Verify LLM output is checked locally and repaired once when invalid (boilerplate or verdict).
    py_task = catalog["ct-07"]
    py_code = (
        "def first_unique(text):\n"
        "    counts = {}\n"
        "    for char in text:\n"
        "        counts[char] = counts.get(char, 0) + 1\n"
        "    return -1\n"
    )
    attempts = []

    def fake_generate(payload, schema, *, task):
        attempts.append(task)
        assert "<candidate_code>" in payload
        assert "hidden_tests" not in payload
        if len(attempts) == 1:
            return schema(
                line=1,
                excerpt="chuỗi không tồn tại",
                question="Bạn làm đúng rồi 10/10?",
            )
        return schema(
            line=3,
            excerpt="for char in text:",
            question="Vòng lặp này ảnh hưởng thế nào đến độ phức tạp thời gian khi chuỗi dài?",
        )

    q_llm = generate_explanation_question(
        py_task,
        py_code,
        Results(passed=3),
        "complexity",
        generate=fake_generate,
    )
    assert len(attempts) == 2
    assert q_llm.line == 3
    assert "Dòng 3 — `for char in text:`." in q_llm.prompt

    # Syntax errors anchor directly to the exact faulty line.
    broken = "def first_unique(text):\n    if text == (\n    return -1\n"
    q_err = generate_explanation_question(
        py_task, broken, Results(errors=1), "complexity"
    )
    assert q_err.line in {2, 3}
    assert "lỗi" in q_err.prompt.lower()


def test_skill_grading_handles_sandbox_failure_and_blocks_hidden_leaks(
    catalog, tmp_path
):
    skill_text = load_coding_skill()
    assert "Final check" in skill_text and "run_code_in_sandbox" in skill_text

    task = catalog["ct-01"]
    hidden = [
        HiddenCase(
            id="secret_hidden_case_99",
            category="edge",
            input=["unique_secret_payload_xyz", None],
            expected=["unique_secret_payload_xyz"],
        )
    ]
    submission = Submission(
        code="def add_item(value, items=None):\n    if items is None:\n        items = []\n    items.append(value)\n    return items\n",
        submitted_at=100.0,
        public=Results(passed=2, runtime_ms=400),
        hidden=None,
        questions=[
            Explanation(
                line=2,
                aspect="complexity",
                excerpt="if items is None:",
                prompt="Dòng 2 — `if items is None:`. Độ phức tạp thời gian và bộ nhớ là bao nhiêu?",
                answer="Độ phức tạp thời gian là O(1) cho append và bộ nhớ O(n) theo kích thước danh sách.",
            )
        ],
    )

    # 1. Sandbox unavailable after retries -> system error, never penalizes candidate.
    calls = []

    def offline_sandbox(*args, **kwargs):
        calls.append(1)
        raise SandboxUnavailable

    failed_eval = evaluate_coding_submission(
        task,
        submission,
        knowledge_root=CORPUS,
        run=Run(tmp_path),
        now=150.0,
        sandbox_runner=offline_sandbox,
        hidden_loader=lambda *a: hidden,
    )
    assert failed_eval.status == "sandbox_unavailable"
    assert failed_eval.hidden is None
    assert submission.hidden is None
    assert "không tính là ứng viên làm sai" in (failed_eval.system_error_message or "").lower()

    # 2. LLM trying to leak hidden test ID gets rejected and repaired / falls back cleanly.
    llm_calls = []

    def leaky_then_clean(payload, schema, *, task):
        llm_calls.append(task)
        assert "coding-assessment" in task
        assert "secret_hidden_case_99" not in payload
        assert "unique_secret_payload_xyz" not in payload
        if len(llm_calls) == 1:
            return schema(
                code_quality_summary="Đạt case secret_hidden_case_99 rất tốt.",
                code_strengths=["Tốt"],
                code_improvements=[],
                complexity_note="O(1)",
                explanations=[
                    {
                        "index": 1,
                        "line": 2,
                        "aspect": "complexity",
                        "verdict": "strong",
                        "feedback": "Đúng.",
                    }
                ],
            )
        return schema(
            code_quality_summary="Lời giải tránh lỗi mutable default argument và xử lý chính xác danh sách truyền vào.",
            code_strengths=["Khởi tạo danh sách mới khi items là None."],
            code_improvements=["Có thể thêm type hints cho tham số và giá trị trả về."],
            complexity_note="Thời gian O(1) trung bình cho append, bộ nhớ phụ O(1).",
            explanations=[
                {
                    "index": 1,
                    "line": 2,
                    "aspect": "complexity",
                    "verdict": "strong",
                    "feedback": "Phân tích đúng độ phức tạp thời gian O(1) và bộ nhớ O(n).",
                }
            ],
        )

    graded = evaluate_coding_submission(
        task,
        submission,
        knowledge_root=CORPUS,
        run=Run(tmp_path),
        now=160.0,
        sandbox_runner=lambda *a, **k: Results(passed=1, runtime_ms=600),
        hidden_loader=lambda *a: hidden,
        generate=leaky_then_clean,
    )
    assert len(llm_calls) == 2
    assert graded.status == "graded"
    assert graded.hidden is not None and graded.hidden.passed == 1
    assert graded.hidden_total == 1
    assert graded.runtime_ms == 1000
    assert scan_hidden_leaks(graded.model_dump_json(), hidden, public_tests=task.tests, code=submission.code) == []


CORPUS = Path(__file__).resolve().parents[1] / "data" / "knowledge"


@pytest.fixture(scope="module")
def catalog():
    return load_public(CORPUS).coding_tasks


def test_catalog_case_coverage(catalog, tmp_path):
    run = Run(tmp_path)
    for task_id, task in catalog.items():
        hidden = hidden_cases(CORPUS, task, run)
        hidden_count = len(hidden)
        assert hidden_count == 30, task_id
        cases = [*task.tests, *hidden]
        inputs = {json.dumps(case.input, sort_keys=True) for case in cases}
        unique_count = len(inputs)
        case_count = len(cases)
        assert unique_count == case_count, task_id


@pytest.mark.skipif(
    os.getenv("MOCKTRICS_TEST_DOCKER") != "1", reason="requires local sandbox images"
)
@pytest.mark.parametrize(
    "task_id", sorted(path.name for path in (CORPUS / "public/coding_tasks").iterdir())
)
def test_catalog_reference_in_docker(catalog, task_id, tmp_path):
    task = catalog[task_id]
    folder = CORPUS / "private/coding_tasks" / task_id
    source = folder / f"reference_solution.{task.meta.extension}"
    cases = [*task.tests, *hidden_cases(CORPUS, task, Run(tmp_path))]
    result = run_code_in_sandbox(task.meta, source.read_text(encoding="utf-8"), cases)
    case_count = len(cases)
    assert result.passed == case_count, result
