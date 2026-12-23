import json
import subprocess
import sys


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
