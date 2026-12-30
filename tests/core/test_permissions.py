import pytest

from mocktrics.core.permissions import CONFIDENTIAL, Role, Tool, permits


@pytest.mark.parametrize("role", list(Role))
def test_only_grading_and_coding_can_read_confidential_tools(role):
    for tool in CONFIDENTIAL:
        assert permits(role, tool) == (role in {Role.GRADER, Role.CODING})


def test_recruitment_decisions_never_enter_the_agent_toolset():
    with pytest.raises(ValueError):
        Tool("record_decision")
    assert permits(Role.INTERVIEWER, Tool.QUESTION)
    assert not permits(Role.ANALYST, Tool.QUESTION)
