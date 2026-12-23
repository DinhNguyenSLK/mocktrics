import json
from pathlib import Path
from shutil import copytree

import pytest
import yaml

from mocktrics.knowledge import load_public, validate_knowledge

CORPUS = Path(__file__).resolve().parents[2] / "data" / "knowledge"


def test_filtered_corpus_is_consistent() -> None:
    counts = validate_knowledge(CORPUS)

    assert counts["questions"] == counts["question_keys"] == 203
    assert counts["competencies"] == counts["rubrics"] == 19
    assert counts["coding_tasks"] == 5


@pytest.fixture
def public_root(tmp_path: Path) -> Path:
    copytree(CORPUS / "public", tmp_path / "public")
    return tmp_path


def test_public_loader_works_without_private_files(public_root: Path) -> None:
    public = load_public(public_root)

    assert {q.language for q in public.questions.values()} == {"vi"}
    assert {(q.role, q.level) for q in public.questions.values()} == {
        ("backend", "intern"),
        ("backend", "junior"),
        ("frontend", "intern"),
        ("frontend", "junior"),
    }
    assert len(public.coding_tasks) == 5


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("role", "data_analyst"),
        ("level", "senior"),
        ("language", "en"),
        ("competency_id", "backend.unknown"),
        ("expected_signals", ["private_marker"]),
    ],
)
def test_rejects_invalid_public_question(
    public_root: Path, field: str, value: object
) -> None:
    path = public_root / "public/question_bank/backend/intern.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    question = json.loads(lines[0])
    question[field] = value
    lines[0] = json.dumps(question)
    path.write_text("\n".join(lines), encoding="utf-8")

    with pytest.raises(ValueError, match=r"backend/intern\.jsonl") as error:
        load_public(public_root)
    assert "private_marker" not in str(error.value)


def append_record_copy(path: Path, **updates: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    lines.append(json.dumps(json.loads(lines[0]) | updates))
    path.write_text("\n".join(lines), encoding="utf-8")


def test_rejects_duplicate_question(public_root: Path) -> None:
    append_record_copy(public_root / "public/question_bank/backend/intern.jsonl")

    with pytest.raises(ValueError, match="duplicate"):
        load_public(public_root)


@pytest.fixture
def full_root(public_root: Path) -> Path:
    copytree(CORPUS / "private", public_root / "private")
    return public_root


def test_rejects_orphan_key(full_root: Path) -> None:
    path = full_root / "private/question_keys/backend/intern.jsonl"
    append_record_copy(path, question_id="missing-question")

    with pytest.raises(ValueError, match="intern.jsonl"):
        validate_knowledge(full_root)


def test_malformed_key_reports_location_without_content(full_root: Path) -> None:
    path = full_root / "private/question_keys/backend/intern.jsonl"
    path.write_text('{"private_marker":', encoding="utf-8")

    with pytest.raises(ValueError, match=r"backend/intern\.jsonl:1") as error:
        validate_knowledge(full_root)
    assert "private_marker" not in str(error.value)


def test_rejects_public_rubric(full_root: Path) -> None:
    path = next((full_root / "private/rubrics").glob("*.yaml"))
    rubric = yaml.safe_load(path.read_text(encoding="utf-8"))
    rubric["access_scope"] = "public"
    path.write_text(yaml.safe_dump(rubric), encoding="utf-8")

    with pytest.raises(ValueError, match="access_scope"):
        validate_knowledge(full_root)


@pytest.mark.parametrize("score", [2, 4])
def test_rubric_requires_calibration_answers(full_root: Path, score: int) -> None:
    path = next((full_root / "private/rubrics").glob("*.yaml"))
    rubric = yaml.safe_load(path.read_text(encoding="utf-8"))
    rubric["calibration_examples"][f"level_{score}_example"]["candidate_answer"] = " "
    path.write_text(yaml.safe_dump(rubric), encoding="utf-8")

    with pytest.raises(ValueError, match="calibration"):
        validate_knowledge(full_root)


def test_rejects_missing_hidden_tests(full_root: Path) -> None:
    path = next((full_root / "private/coding_tasks").glob("*/hidden_tests.json"))
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="hidden_tests.json"):
        validate_knowledge(full_root)
