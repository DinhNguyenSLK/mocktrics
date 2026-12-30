"""Offline checks for profile targets and deterministic JD level inference."""

from pydantic import ValidationError

from mocktrics.profiling.inference import detect_level_from_jd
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
    exp_junior = detect_level_from_jd("Backend Developer - 1-2 năm kinh nghiệm")
    exp_senior = detect_level_from_jd("Backend Developer - 3-5 năm kinh nghiệm")
    explicit_intern = detect_level_from_jd(
        "Backend Intern. Được mentor bởi Senior và báo cáo Tech Lead."
    )
    insufficient = detect_level_from_jd("Backend Developer biết Python và SQL.")
    return {
        "profile_requires_role": _rejected(target_level="junior"),
        "profile_requires_level": _rejected(role="backend"),
        "profile_enabled_roles": set(policy.active()) == {"backend"},
        "jd_level_explicit_intern": bool(
            explicit_intern
            and explicit_intern.level == "intern"
            and explicit_intern.source == "explicit"
            and not explicit_intern.mismatch
        ),
        "jd_level_experience_junior": bool(
            exp_junior
            and exp_junior.level == "junior"
            and exp_junior.source == "experience"
            and not exp_junior.mismatch
        ),
        "jd_level_experience_mismatch": bool(
            exp_senior
            and exp_senior.level is None
            and exp_senior.source == "experience"
            and exp_senior.mismatch
        ),
        "jd_level_insufficient_empty": insufficient is None,
    }
