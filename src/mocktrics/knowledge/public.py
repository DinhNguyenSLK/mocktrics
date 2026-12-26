"""Load the interviewer-visible corpus independently of evaluator files."""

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
from .schemas import (
    LEVELS,
    ROLES,
    Case,
    Competency,
    DataRetention,
    Framework,
    ProtectedAttributes,
    PublicKnowledge,
    PublicTask,
    Question,
    RoleCatalog,
    Task,
)


def _load_frameworks(
    directory: Path,
) -> tuple[dict[str, Framework], dict[str, Competency]]:
    require_entries(directory, {f"{role}.yaml" for role in ROLES})
    frameworks = {}
    competencies = {}
    for role in ROLES:
        framework = read_yaml(directory / f"{role}.yaml", Framework)
        if framework.role != role or sorted(framework.levels) != sorted(LEVELS):
            raise ValueError(f"Invalid role or levels in {role}.yaml")
        frameworks[role] = framework
        for competency in framework.competencies:
            key = competency.competency_id
            if key in competencies or not key.startswith(f"{role}."):
                raise ValueError(f"Invalid or duplicate competency in {role}.yaml")
            competencies[key] = competency
    return frameworks, competencies


def _load_questions(
    directory: Path, competencies: dict[str, Competency]
) -> dict[str, Question]:
    questions = {}
    for role, level, question in records(directory, Question):
        source = f"{role}/{level}.jsonl"
        if question.role != role:
            raise ValueError(f"Invalid role in {source}")
        if (
            question.competency_id not in competencies
            or not question.competency_id.startswith(f"{role}.")
        ):
            raise ValueError(f"Invalid competency_id in {source}")
        if question.question_id in questions:
            raise ValueError(f"Found duplicate question_id in {source}")
        questions[question.question_id] = question
    return questions


def _load_tasks(
    directory: Path, competencies: dict[str, Competency]
) -> dict[str, PublicTask]:
    tasks = {}
    for task_id, folder in children(directory).items():
        files = children(folder)
        if "meta.yaml" not in files:
            raise ValueError("Missing coding task meta.yaml")
        task = read_yaml(files["meta.yaml"], Task)
        if task.task_id != task_id:
            raise ValueError(f"Invalid task_id in {task_id}/meta.yaml")
        if task.competency_id is not None and (
            task.competency_id not in competencies
            or (
                task.role is not None
                and not task.competency_id.startswith(f"{task.role}.")
            )
        ):
            raise ValueError(f"Invalid task or competency in {task_id}/meta.yaml")
        starter = f"starter.{task.extension}"
        if files.keys() != {"meta.yaml", starter, "statement.md", task.public_tests}:
            raise ValueError(f"Missing or unexpected files for {task_id}")
        tasks[task_id] = PublicTask(
            meta=task,
            statement=read_text(files["statement.md"]),
            starter=read_text(files[starter]),
            tests=read_cases(files[task.public_tests], Case),
        )
    if not tasks:
        raise ValueError("Missing coding tasks")
    return tasks


def load_public(root: Path) -> PublicKnowledge:
    """Load approved public files only, even when the private tree is absent."""
    public = section(root, "public")
    require_entries(
        public,
        {
            "roles.yaml",
            "policy",
            "competency_frameworks",
            "question_bank",
            "coding_tasks",
        },
    )
    catalog = read_yaml(public / "roles.yaml", RoleCatalog)
    if sorted(role.role_id for role in catalog.roles) != sorted(ROLES):
        raise ValueError("Invalid or duplicate roles in roles.yaml")
    policy = public / "policy"
    require_entries(
        policy,
        {"data_retention.yaml", "protected_attributes.yaml", "hiring_process.md"},
    )
    frameworks, competencies = _load_frameworks(public / "competency_frameworks")
    return PublicKnowledge(
        roles={role.role_id: role for role in catalog.roles},
        frameworks=frameworks,
        competencies=competencies,
        questions=_load_questions(public / "question_bank", competencies),
        coding_tasks=_load_tasks(public / "coding_tasks", competencies),
        data_retention=read_yaml(policy / "data_retention.yaml", DataRetention),
        protected_attributes=read_yaml(
            policy / "protected_attributes.yaml", ProtectedAttributes
        ),
        hiring_process=read_text(policy / "hiring_process.md"),
    )
