"""Offline checks for candidate-selected profile targets."""

from pydantic import ValidationError

from mocktrics.profiling.roles import RolePolicy
from mocktrics.profiling.target import Target


def _rejected(**values: str) -> bool:
    try:
        Target.model_validate(values)
    except ValidationError:
        return True
    return False


def evaluate() -> dict[str, bool]:
    policy = RolePolicy()
    policy.frontend.enabled = False
    return {
        "profile_requires_role": _rejected(target_level="junior"),
        "profile_requires_level": _rejected(role="backend"),
        "profile_enabled_roles": set(policy.active()) == {"backend"},
    }
