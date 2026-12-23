"""Read local records without following links or exposing input in errors."""

from collections.abc import Iterator
from pathlib import Path

import yaml
from pydantic import TypeAdapter, ValidationError

from .schemas import LEVELS, ROLES, Case, Record


def children(directory: Path) -> dict[str, Path]:
    try:
        entries = {p.name: p for p in directory.iterdir()}
    except OSError as exc:
        raise ValueError(f"Cannot read directory {directory.name}") from exc
    if any(p.is_symlink() or p.is_junction() for p in entries.values()):
        raise ValueError(f"Links are forbidden in {directory.name}")
    return entries


def section(root: Path, name: str) -> Path:
    directory = root / name
    if directory.is_symlink() or directory.is_junction():
        raise ValueError(f"Invalid {name} directory")
    return directory


def require_entries(directory: Path, names: set[str]) -> None:
    if children(directory).keys() != names:
        raise ValueError(f"Missing or unexpected entries in {directory.name}")


def read_text(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeError:
        raise ValueError(f"Invalid UTF-8 in {path.name}") from None
    except OSError as exc:
        raise ValueError(f"Cannot read {path.name}") from exc
    if not text.strip():
        raise ValueError(f"Empty file {path.name}")
    return text


def read_yaml[T: Record](path: Path, model: type[T]) -> T:
    try:
        return model.model_validate(yaml.safe_load(read_text(path)))
    except ValidationError as exc:
        field = next(iter(exc.errors()[0]["loc"]), "")
        label = field if field in model.model_fields else model.__name__
        raise ValueError(f"Invalid {label} in {path.name}") from None
    except yaml.YAMLError:
        raise ValueError(f"Invalid {model.__name__} in {path.name}") from None


def records[T: Record](directory: Path, model: type[T]) -> Iterator[tuple[str, str, T]]:
    roles = children(directory)
    if roles.keys() != set(ROLES):
        raise ValueError(f"Invalid roles in {directory.name}")
    allowed = {f"{level}.jsonl" for level in LEVELS}
    for role, folder in roles.items():
        files = children(folder)
        if files.keys() != allowed:
            raise ValueError(f"Invalid levels in {directory.name}/{role}")
        for path in files.values():
            for line, value in enumerate(read_text(path).splitlines(), 1):
                if not value.strip():
                    continue
                try:
                    record = model.model_validate_json(value)
                except ValidationError:
                    raise ValueError(
                        f"Invalid {model.__name__} in {role}/{path.name}:{line}"
                    ) from None
                yield role, path.stem, record


def read_cases[T: Case](path: Path, model: type[T]) -> list[T]:
    try:
        cases = TypeAdapter(list[model]).validate_json(read_text(path))
    except ValidationError:
        raise ValueError(f"Invalid cases in {path.name}") from None
    if not cases or len({case.id for case in cases}) != len(cases):
        raise ValueError(f"Missing or duplicate test IDs in {path.name}")
    return cases
