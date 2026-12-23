"""One searchable record per question, competency level, rubric or grading key."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from mocktrics.knowledge.schemas import PublicKnowledge
from mocktrics.knowledge.validation import load_grading


@dataclass(frozen=True)
class Chunk:
    kind: str
    key: str
    role: str
    level: str | None
    competency: str
    body: str
    payload: dict


def public_chunks(catalog: PublicKnowledge) -> Iterator[Chunk]:
    for q in catalog.questions.values():
        yield Chunk(
            "question",
            q.question_id,
            q.role,
            q.level,
            q.competency_id,
            "\n".join([q.text, *q.follow_up_hints]),
            q.model_dump(),
        )
    for framework in catalog.frameworks.values():
        for item in framework.competencies:
            for level, expectation in item.levels.items():
                yield Chunk(
                    "competency",
                    f"{item.competency_id}:{level}",
                    framework.role,
                    level,
                    item.competency_id,
                    "\n".join([item.name_vi, *expectation.behaviors]),
                    expectation.model_dump(),
                )


def grading_chunks(root: Path, catalog: PublicKnowledge) -> Iterator[Chunk]:
    rubrics, keys = load_grading(root, catalog)
    for rubric in rubrics.values():
        yield Chunk(
            "rubric",
            rubric.rubric_id,
            rubric.role,
            None,
            rubric.competency_id,
            "\n".join(score.competency_descriptor for score in rubric.scale),
            rubric.model_dump(),
        )
    for key in keys.values():
        q = catalog.questions[key.question_id]
        yield Chunk(
            "key",
            q.question_id,
            q.role,
            q.level,
            q.competency_id,
            "\n".join(signal.text for signal in key.expected_signals),
            key.model_dump(),
        )
