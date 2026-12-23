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
    RUBRIC = "get_rubric"
    HIDDEN_TESTS = "get_hidden_tests"


CONFIDENTIAL = frozenset({Tool.RUBRIC, Tool.HIDDEN_TESTS})
_READ_QUESTIONS = frozenset({Tool.QUESTION, Tool.SEARCH})
_PERMISSIONS = {
    Role.ANALYST: {Tool.REDACT},
    Role.PLANNER: _READ_QUESTIONS,
    Role.INTERVIEWER: _READ_QUESTIONS,
    Role.GRADER: {Tool.REDACT, Tool.QUESTION, *CONFIDENTIAL},
    Role.CODING: CONFIDENTIAL,
}


def permits(role: Role, tool: Tool) -> bool:
    return tool in _PERMISSIONS.get(role, ())
