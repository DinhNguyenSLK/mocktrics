"""Agent identities and tool permissions assigned by trusted application code."""

from enum import StrEnum


class Role(StrEnum):
    ANALYST = "analyst"
    PLANNER = "planner"
    INTERVIEWER = "interviewer"
    GRADER = "grader"
    CODING = "coding-assessment"


class Tool(StrEnum):
    REDACT = "redact_pii"
    SEARCH = "search_questions"
    QUESTION = "get_question"
    SEARCH_CV_JD = "search_cv_jd"
    SUBMIT_DECISION = "submit_decision"
    RUBRIC = "get_rubric"
    HIDDEN_TESTS = "get_hidden_tests"
    SANDBOX = "run_code_in_sandbox"


CONFIDENTIAL = frozenset({Tool.RUBRIC, Tool.HIDDEN_TESTS})
_READ_QUESTIONS = frozenset({Tool.QUESTION, Tool.SEARCH})
_PERMISSIONS = {
    Role.ANALYST: {Tool.REDACT},
    Role.PLANNER: _READ_QUESTIONS,
    Role.INTERVIEWER: {
        *_READ_QUESTIONS,
        Tool.SEARCH_CV_JD,
        Tool.SUBMIT_DECISION,
    },
    Role.GRADER: {Tool.REDACT, Tool.QUESTION, Tool.SANDBOX, *CONFIDENTIAL},
    Role.CODING: {Tool.SANDBOX, *CONFIDENTIAL},
}


def permits(role: Role, tool: Tool) -> bool:
    return tool in _PERMISSIONS.get(role, ())
