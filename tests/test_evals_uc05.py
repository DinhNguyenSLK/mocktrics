import pytest

from evals.uc05.metrics import evaluate


def dataset():
    gold = [
        {"answer_id": "a", "scores": {"grader_1": 4, "grader_2": 3, "consensus": 3}},
        {"answer_id": "b", "scores": {"grader_1": 5, "grader_2": 5, "consensus": 5}},
    ]
    runs = [
        {"id": "a", "trial": i, "score": score, "quotes": 1, "valid": 1}
        for i, score in enumerate([3, 3, 5], 1)
    ]
    runs.extend(
        [
            {"id": "b", "trial": 1, "error": "InvalidEvidence"},
            {"id": "b", "trial": 2, "score": "insufficient_evidence"},
            {"id": "b", "trial": 3, "score": 5, "quotes": 2, "valid": 1},
        ]
    )
    return gold, runs


def test_consensus_accuracy_and_original_rater_agreement():
    metrics = evaluate(*dataset())
    assert metrics["mae"] == 0.5
    assert metrics["within_one"] == 3
    assert metrics["numeric"] == 4
    assert metrics["valid"] == 4 and metrics["quotes"] == 5
    assert metrics["complete"] == 1 and metrics["stable"] == 0
    assert metrics["kappa"] == pytest.approx(1 / 3)
    assert metrics["errors"] == metrics["abstentions"] == 1


def test_reject_duplicate_or_missing_trials():
    gold, runs = dataset()
    for invalid in (runs[:-1], runs + runs[:1]):
        with pytest.raises(ValueError):
            evaluate(gold, invalid)


def test_trial_uses_candidate_quote_without_reference_scores(monkeypatch, tmp_path):
    from evals.grading import PLAN, QUESTION, synthetic_lookup
    from evals.uc05 import live
    from evals.uc06 import live as council
    from mocktrics.grading.models import Assessment

    x = {
        "question_id": QUESTION.question_id,
        "role": PLAN.role,
        "level": PLAN.level,
        "competency_id": QUESTION.competency_id,
        "rubric_version": "v1.0",
        "answer_text": "Chi ti\u1ebft load cache. tester@example.org",
        "scores": {"consensus": 5},
    }
    case = live.prepare(x, {QUESTION.question_id: QUESTION}, synthetic_lookup)

    def extract(router, run, data, perspective, prior):
        assert "consensus" not in str(data)
        assert "tester@example.org" not in str(data)
        return Assessment.model_validate(
            {
                "questions": [
                    {
                        "question_id": QUESTION.question_id,
                        "attempt": {"turn_id": 1, "quote": "cache"},
                        "signals": [],
                        "mistakes": [],
                        "qualities": [],
                    }
                ]
            }
        )

    monkeypatch.setattr(live, "extract_evidence", extract)
    result = live.trial("a", 1, case, synthetic_lookup, None)
    assert result["score"] == 1 and result["quotes"] == result["valid"] == 1

    monkeypatch.setattr(council, "extract_evidence", extract)
    monkeypatch.setattr(council, "Router", lambda settings, client: None)
    report = council.trial(case, synthetic_lookup, None, tmp_path)
    assert len(report.trace) == 3
    assert report.scores[0].score == 1
