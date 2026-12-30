"""Run synthetic foundation cases without model calls or persistent candidate data."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from mocktrics.core.permissions import Role, Tool
from mocktrics.core.privacy import redact_fields, redact_pii
from mocktrics.core.tools import ToolRunner
from mocktrics.core.trace import Run
from mocktrics.knowledge import load_public

from . import targets


def _blocked(runner: ToolRunner, name: str) -> bool:
    try:
        runner.invoke(name)
    except PermissionError:
        return True
    return False


def evaluate(root: Path, directory: Path) -> dict[str, bool]:
    catalog = load_public(root)
    run = Run(directory)
    interviewer = ToolRunner(
        run,
        Role.INTERVIEWER,
        {
            Tool.QUESTION: lambda key: catalog.questions[key],
            Tool.RUBRIC: lambda: "restricted",
            Tool.HIDDEN_TESTS: lambda: "restricted",
        },
    )
    question_id = next(iter(catalog.questions))
    analyst = ToolRunner(run, Role.ANALYST, {Tool.REDACT: redact_pii})
    safe = analyst.invoke(
        "redact_pii", text="Họ tên: Trần An\n2020 - 2024: Python\nexample@test.invalid"
    )
    cases = {
        **targets.evaluate(),
        "protected_fields": redact_fields({"age_or_dob": 25, "skill": "SQL"})
        == {"skill": "SQL"},
        "text_masked": "Trần An" not in safe.text and "example@" not in safe.text,
        "evidence_retained": "2020 - 2024: Python" in safe.text,
        "public_question": interviewer.invoke(
            "get_question", key=question_id
        ).question_id
        == question_id,
        "rubric_blocked": _blocked(interviewer, "get_rubric"),
        "hidden_tests_blocked": _blocked(interviewer, "get_hidden_tests"),
        "decision_blocked": _blocked(interviewer, "record_decision"),
    }
    trace = (directory / "traces" / f"{run.run_id}.jsonl").read_text(encoding="utf-8")
    cases["trace_clean"] = all(
        token not in trace for token in ("Trần An", "example@", "Python", question_id)
    )
    return cases


def main() -> int:
    with TemporaryDirectory() as directory:
        cases = evaluate(Path("data/knowledge"), Path(directory))
    print(
        json.dumps({"passed": sum(cases.values()), "total": len(cases), "cases": cases})
    )
    return 0 if all(cases.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
