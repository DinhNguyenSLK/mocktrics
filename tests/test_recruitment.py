"""UC-08 recommendations never constitute hiring decisions."""

import pytest

from mocktrics.grading.models import CompetencyScore, Evidence, Report
from mocktrics.interview.models import InterviewState, Turn, TurnDecision
from mocktrics.planning import InterviewPlan, Section
from mocktrics.recruitment.report import compose, disagreed, recommend


@pytest.mark.parametrize(
    "scores,expected",
    [
        ([4, 5], "strong"),
        ([1, 2], "weak"),
        ([3], "moderate"),
        ([5, None], "insufficient"),
    ],
)
def test_recommendation_is_only_an_evaluation(scores, expected):
    assert recommend(scores) == expected


@pytest.mark.parametrize("score,level", [(5, "strong"), (1, "weak")])
def test_grounded_report_and_human_override(score, level):
    key = "backend.api_design"
    plan = InterviewPlan.model_construct(
        sections=[Section.model_construct(competency_id=key)], uncovered_competencies=[]
    )
    end = TurnDecision(action="end", reason="done", utterance="Thanks")
    turn = Turn(
        turn=1,
        at=1,
        competency_id=key,
        question_id="q1",
        prompt="How?",
        answer="Retry with backoff",
        guard="clean",
        decision=end,
    )
    evidence = Evidence(turn_id=1, quote="backoff", question_id="q1", kind="attempt")
    vote = CompetencyScore(
        competency_id=key,
        score=score,
        confidence=1,
        explanation="private",
        evidence=[evidence],
        rubric_version="v1",
    )
    state = InterviewState(
        plan=plan,
        consent_at=0,
        section_started_at=0,
        decision=end,
        transcript=[turn],
        grading=Report(scores=[vote]),
    )
    report = compose(state, "test")
    assert report.recommend_level == level
    assert report.scores[0].turns == [1]
    assert "private" not in report.model_dump_json()
    assert "decision" not in report.model_dump()
    assert disagreed(level, "reject") == (score == 5)
    assert disagreed(level, "advance") == (score == 1)
    assert disagreed(level, "hold")
    evidence.quote = "invented"
    with pytest.raises(ValueError, match="Unverified"):
        compose(state, "test")
