"""Validate evaluator-only records without returning private content."""

from pathlib import Path

from .files import (
    children,
    read_cases,
    read_text,
    read_yaml,
    records,
    require_entries,
    section,
)
from .public import load_public
from .schemas import HiddenCase, PublicKnowledge, QuestionKey, Rubric


def _load_rubrics(directory: Path, public: PublicKnowledge) -> dict[str, Rubric]:
    rubrics = {}
    for name, path in children(directory).items():
        rubric = read_yaml(path, Rubric)
        if name != f"{rubric.rubric_id}.yaml" or not rubric.competency_id.startswith(
            f"{rubric.role}."
        ):
            raise ValueError(f"Invalid rubric_id or role in {name}")
        if [item.score for item in rubric.scale] != [1, 2, 3, 4, 5]:
            raise ValueError(f"Invalid scale in {name}")
        examples = rubric.calibration_examples
        if (
            examples.level_2_example.grading_breakdown.matched_score != 2
            or examples.level_4_example.grading_breakdown.matched_score != 4
        ):
            raise ValueError(f"Invalid calibration_examples scores in {name}")
        rubrics[rubric.rubric_id] = rubric
    if sorted(r.competency_id for r in rubrics.values()) != sorted(public.competencies):
        raise ValueError("Expected one rubric per competency")
    return rubrics


def _load_keys(
    directory: Path, public: PublicKnowledge, rubrics: dict[str, Rubric]
) -> dict[str, QuestionKey]:
    keys = {}
    for role, level, key in records(directory, QuestionKey):
        source = f"{role}/{level}.jsonl"
        question = public.questions.get(key.question_id)
        if not question or (question.role, question.level) != (role, level):
            raise ValueError(f"Unknown or misplaced question_id in {source}")
        rubric = rubrics.get(key.rubric_id)
        if (
            not rubric
            or rubric.competency_id != question.competency_id
            or rubric.rubric_version != key.rubric_version
        ):
            raise ValueError(f"Invalid rubric reference in {source}")
        if key.question_id in keys:
            raise ValueError(f"Found duplicate question key in {source}")
        if len({signal.id for signal in key.expected_signals}) != len(
            key.expected_signals
        ):
            raise ValueError(f"Found duplicate signal IDs in {source}")
        keys[key.question_id] = key
    if keys.keys() != public.questions.keys():
        raise ValueError("Missing question keys")
    return keys


def _validate_tasks(directory: Path, public: PublicKnowledge) -> None:
    require_entries(directory, set(public.coding_tasks))
    for task_id, task in public.coding_tasks.items():
        folder = directory / task_id
        solution = f"reference_solution.{task.meta.extension}"
        require_entries(folder, {"hidden_tests.json", solution})
        read_text(folder / solution)
        hidden = read_cases(folder / "hidden_tests.json", HiddenCase)
        if {case.id for case in hidden} & {case.id for case in task.tests}:
            raise ValueError(
                f"Found duplicate public and hidden test IDs for {task_id}"
            )


def load_grading(
    root: Path, public: PublicKnowledge
) -> tuple[dict[str, Rubric], dict[str, QuestionKey]]:
    """Read linked grading records without opening hidden tests."""
    private = section(root, "private")
    require_entries(private, {"rubrics", "question_keys", "coding_tasks"})
    rubrics = _load_rubrics(private / "rubrics", public)
    keys = _load_keys(private / "question_keys", public, rubrics)
    return rubrics, keys


def validate_knowledge(root: Path) -> dict[str, int]:
    """Check all knowledge files and report aggregate record counts."""
    public = load_public(root)
    rubrics, keys = load_grading(root, public)
    _validate_tasks(root / "private" / "coding_tasks", public)
    return {
        "competencies": len(public.competencies),
        "questions": len(public.questions),
        "coding_tasks": len(public.coding_tasks),
        "rubrics": len(rubrics),
        "question_keys": len(keys),
    }
