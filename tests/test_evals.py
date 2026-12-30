import json
import subprocess
import sys

import pytest

from mocktrics.council.models import GRADERS, Consensus, CouncilReport, Exchange
from mocktrics.grading.models import CompetencyScore


def test_evals_work_offline_without_credentials():
    result = subprocess.run(
        [sys.executable, "-m", "evals.run"],
        capture_output=True,
        text=True,
        check=True,
    )
    report = json.loads(result.stdout)
    assert report["total"] > 0
    assert report["passed"] == report["total"]


@pytest.fixture
def sample():
    key = "backend.demo"
    score = CompetencyScore(
        competency_id=key, score=4, confidence=1, explanation="Synthetic rating"
    )
    votes = [
        Exchange(
            run_id=role,
            grader=role,
            competency_id=key,
            phase="initial",
            result=score,
            elapsed_ms=1,
        )
        for role in GRADERS
    ]
    result = Consensus(
        competency_id=key,
        score=4,
        initial_spread=0,
        final_spread=0,
        votes=list(GRADERS),
        needs_human_review=False,
        reason="agreement",
    )
    report = CouncilReport(
        scores=[result],
        trace=votes,
        elapsed_ms=1,
        agreement_rate=1,
        initial_agreement_rate=1,
        cost_usd=None,
    )
    return {"item_id": "a", "report": report.model_dump(), "gold": {key: 4}}


def council(tmp_path, rows, *args):
    source = tmp_path / "samples.jsonl"
    source.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "evals.council", str(source), *args],
        check=False,
        capture_output=True,
        text=True,
    )


def test_empty_council_cannot_pass(tmp_path, sample):
    sample["report"]["scores"].clear()
    sample["report"]["trace"].clear()
    sample["gold"].clear()
    assert council(tmp_path, [sample]).returncode == 2


@pytest.mark.parametrize("missing", ["label", "vote", "consensus", "score"])
def test_council_cannot_drop_incomplete_rows(tmp_path, sample, missing):
    from copy import deepcopy

    partial = deepcopy(sample)
    partial["item_id"] = "b"
    if missing == "label":
        partial["gold"].clear()
    elif missing == "vote":
        partial["report"]["trace"][0]["result"] = None
    elif missing == "consensus":
        partial["report"]["scores"][0]["score"] = "unavailable"
    else:
        partial["gold"]["backend.other"] = 3
    assert council(tmp_path, [sample, partial]).returncode == 2


def test_unlabeled_agreement_requires_opt_in(tmp_path, sample):
    sample["gold"].clear()
    assert council(tmp_path, [sample]).returncode == 2
    result = council(tmp_path, [sample], "--agreement-only")
    result.check_returncode()
    report = json.loads(result.stdout)
    assert report["complete_items"] == 1
    assert report["matched_labels"] == 0 and not report["mae"]
