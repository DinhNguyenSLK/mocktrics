import json
import sqlite3
from contextlib import closing
from unittest.mock import Mock

import pytest

from mocktrics.core.permissions import Role, Tool
from mocktrics.core.tools import ToolRunner
from mocktrics.core.trace import Run


def test_confidential_access_is_audited_and_only_grader_runs(tmp_path):
    handler = Mock(return_value="secret_rubric")
    run = Run(tmp_path)
    handlers = {Tool.RUBRIC: handler}
    interviewer = ToolRunner(run, Role.INTERVIEWER, handlers)
    with pytest.raises(PermissionError):
        interviewer.invoke("get_rubric", key="private_input")
    handler.assert_not_called()
    grader = ToolRunner(run, Role.GRADER, handlers)
    assert grader.invoke("get_rubric", key="private_input") == "secret_rubric"
    handler.assert_called_once()
    with closing(sqlite3.connect(tmp_path / "audit.sqlite3")) as db:
        rows = db.execute(
            "SELECT role, allowed FROM tool_access ORDER BY id"
        ).fetchall()
        assert rows == [("interviewer", 0), ("grader", 1)]
        for sql in ["DELETE FROM tool_access", "UPDATE tool_access SET allowed=1"]:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql)
    raw = (tmp_path / "traces" / f"{run.run_id}.jsonl").read_text()
    assert "secret_rubric" not in raw and "private_input" not in raw
    assert [json.loads(line)["status"] for line in raw.splitlines()] == [
        "denied",
        "allowed",
        "ok",
    ]


def test_unknown_or_unbound_tool_cannot_run(tmp_path):
    run = Run(tmp_path)
    runner = ToolRunner(run, Role.INTERVIEWER, {})
    for name in ["get_question", "record_decision", "private_marker"]:
        with pytest.raises(PermissionError):
            runner.invoke(name)
    trace = (tmp_path / "traces" / f"{run.run_id}.jsonl").read_text()
    assert "private_marker" not in trace


def test_audit_failure_prevents_confidential_execution(tmp_path):
    (tmp_path / "audit.sqlite3").mkdir()
    handler = Mock()
    runner = ToolRunner(Run(tmp_path), Role.GRADER, {Tool.RUBRIC: handler})
    with pytest.raises(sqlite3.Error):
        runner.invoke("get_rubric")
    handler.assert_not_called()
