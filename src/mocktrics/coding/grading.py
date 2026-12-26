"""Load hidden cases only for a catalog-selected exercise through audited access."""

from pathlib import Path

from mocktrics.core.permissions import Role, Tool
from mocktrics.core.tools import ToolRunner
from mocktrics.core.trace import Run
from mocktrics.knowledge.files import children, read_cases, section
from mocktrics.knowledge.schemas import HiddenCase, PublicTask


def hidden_cases(root: Path, task: PublicTask, run: Run) -> list[HiddenCase]:
    def load():
        private = section(root, "private")
        folders = children(section(private, "coding_tasks"))
        folder = folders.get(task.meta.task_id)
        if folder is None or "hidden_tests.json" not in children(folder):
            raise ValueError("Missing assessment cases")
        cases = read_cases(folder / "hidden_tests.json", HiddenCase)
        if {c.id for c in task.tests}.intersection(c.id for c in cases):
            raise ValueError("Overlapping assessment cases")
        return cases

    runner = ToolRunner(run, Role.CODING, {Tool.HIDDEN_TESTS: load})
    return runner.invoke(Tool.HIDDEN_TESTS)
