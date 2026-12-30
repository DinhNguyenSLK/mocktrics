"""30 benchmark solutions (10 catalog tasks x 3 tiers: correct, partial, wrong) plus pure manual ground-truth oracle."""

import json
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from mocktrics.knowledge.schemas import Case, HiddenCase, PublicTask

SolutionKind = Literal["correct", "partial", "wrong"]


@dataclass(frozen=True)
class SolutionSpec:
    task_id: str
    kind: SolutionKind
    description: str
    code: str


@dataclass(frozen=True)
class ExpectedCounts:
    passed: int = 0
    failed: int = 0
    errors: int = 0
    timeout: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "errors": self.errors,
            "timeout": self.timeout,
        }


PARTIAL_SOLUTIONS: dict[str, tuple[str, str]] = {
    "ct-01": (
        "Mutable default list argument bug (passes public, fails repeated independent calls & explicit None)",
        """def add_item(value, items=[]):
    items.append(value)
    return items
""",
    ),
    "ct-02": (
        "Uses LEFT JOIN instead of INNER JOIN (keeps orphan orders with NULL customer)",
        """def order_customers(connection):
    return connection.execute(
        \"\"\"
        SELECT orders.id, customers.name
        FROM orders LEFT JOIN customers ON orders.customer_id = customers.id
        ORDER BY orders.id
        \"\"\"
    ).fetchall()
""",
    ),
    "ct-03": (
        "Uses string interpolation instead of bound SQL parameter (fails bound_parameter & apostrophe/SQLi cases)",
        """def find_user_ids(connection, name):
    rows = connection.execute(f"SELECT id FROM users WHERE name = '{name}' ORDER BY id")
    return [user_id for (user_id,) in rows]
""",
    ),
    "ct-05": (
        "Mutates input array in place with push() instead of returning a fresh copy",
        """function appendItem(items, item) {
  items.push(item);
  return items;
}

module.exports = { appendItem };
""",
    ),
    "ct-06": (
        "Accidentally sums Math.abs(value) (passes non-negative tests, fails negative inputs)",
        """function total(values) {
  return values.reduce((sum, value) => sum + Math.abs(value), 0);
}

module.exports = { total };
""",
    ),
    "ct-07": (
        "Strips leading/trailing spaces before indexing (passes public tests, fails whitespace edge cases)",
        """def first_unique(text):
    text = text.strip()
    counts = {}
    for char in text:
        counts[char] = counts.get(char, 0) + 1
    for index, char in enumerate(text):
        if counts[char] == 1:
            return index
    return -1
""",
    ),
    "ct-08": (
        "Starts checking from index 1, missing cases where index 0 is the balance index",
        """def balance_index(values):
    if not values:
        return -1
    total = sum(values)
    left = values[0]
    for index in range(1, len(values)):
        right = total - left - values[index]
        if left == right:
            return index
        left += values[index]
    return -1
""",
    ),
    "ct-09": (
        "Uses strict < instead of <= when merging intervals (fails touching endpoints)",
        """def merge_intervals(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged
""",
    ),
    "ct-10": (
        "Moves window start backward on stale duplicate characters (missing max(start, ...))",
        """def longest_distinct(text):
    last = {}
    start = best = 0
    for index, char in enumerate(text):
        if char in last:
            start = last[char] + 1
        last[char] = index
        best = max(best, index - start + 1)
    return best
""",
    ),
    "ct-11": (
        "Omits initial {0: 1} prefix frequency (misses segments starting at index 0)",
        """def count_segments(values, target):
    frequencies = {}
    prefix = count = 0
    for value in values:
        prefix += value
        count += frequencies.get(prefix - target, 0)
        frequencies[prefix] = frequencies.get(prefix, 0) + 1
    return count
""",
    ),
}

WRONG_SOLUTIONS: dict[str, tuple[str, str]] = {
    "ct-01": ("Always returns an empty list", "def add_item(value, items=None):\n    return []\n"),
    "ct-02": ("Returns hardcoded dummy row", "def order_customers(connection):\n    return [[-1, 'wrong']]\n"),
    "ct-03": ("Returns hardcoded [-1]", "def find_user_ids(connection, name):\n    return [-1]\n"),
    "ct-05": (
        "Always returns empty array",
        "function appendItem(items, item) {\n  return [];\n}\nmodule.exports = { appendItem };\n",
    ),
    "ct-06": (
        "Returns hardcoded -999999",
        "function total(values) {\n  return -999999;\n}\nmodule.exports = { total };\n",
    ),
    "ct-07": ("Always returns -2", "def first_unique(text):\n    return -2\n"),
    "ct-08": ("Always returns -2", "def balance_index(values):\n    return -2\n"),
    "ct-09": ("Always returns sentinel interval", "def merge_intervals(intervals):\n    return [[-999, -999]]\n"),
    "ct-10": ("Always returns -1", "def longest_distinct(text):\n    return -1\n"),
    "ct-11": ("Always returns -1", "def count_segments(values, target):\n    return -1\n"),
}


def load_benchmark_solutions(
    corpus: Path, catalog: dict[str, PublicTask]
) -> list[SolutionSpec]:
    """Return 30 solutions (10 tasks x 3 kinds: correct, partial, wrong)."""
    specs: list[SolutionSpec] = []
    for task_id in sorted(catalog):
        task = catalog[task_id]
        ref_path = (
            corpus
            / "private"
            / "coding_tasks"
            / task_id
            / f"reference_solution.{task.meta.extension}"
        )
        specs.append(
            SolutionSpec(
                task_id=task_id,
                kind="correct",
                description="Approved reference solution",
                code=ref_path.read_text(encoding="utf-8"),
            )
        )
        p_desc, p_code = PARTIAL_SOLUTIONS[task_id]
        specs.append(
            SolutionSpec(task_id=task_id, kind="partial", description=p_desc, code=p_code)
        )
        w_desc, w_code = WRONG_SOLUTIONS[task_id]
        specs.append(
            SolutionSpec(task_id=task_id, kind="wrong", description=w_desc, code=w_code)
        )
    return specs


def _matches_expected(actual, expected) -> bool:
    return json.dumps(actual, sort_keys=True, allow_nan=False) == json.dumps(
        expected, sort_keys=True
    )


def _eval_case_manual(
    task_id: str, kind: SolutionKind, case: Case
) -> Literal["passed", "failed", "error"]:
    """Pure specification oracle computing manual ground-truth outcome for each static benchmark solution."""
    if kind == "correct":
        return "passed"
    if kind == "wrong":
        return "failed"

    check = case.check if isinstance(case, HiddenCase) else None
    args = deepcopy(case.input)

    if task_id == "ct-01":
        if check == "independent_calls":
            default_list: list = []
            results = []
            for v in args:
                default_list.append(v)
                results.append(list(default_list))
            return "passed" if _matches_expected(results, case.expected) else "failed"
        if len(args) == 1:
            return "passed" if _matches_expected([args[0]], case.expected) else "failed"
        if args[1] is None:
            return "error"
        args[1].append(args[0])
        return "passed" if _matches_expected(args[1], case.expected) else "failed"

    if task_id == "ct-02":
        orders, customers = args
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER)")
            db.execute("CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
            db.executemany("INSERT INTO orders VALUES (?,?)", orders)
            db.executemany("INSERT INTO customers VALUES (?,?)", customers)
            rows = db.execute(
                "SELECT orders.id, customers.name FROM orders "
                "LEFT JOIN customers ON orders.customer_id = customers.id ORDER BY orders.id"
            ).fetchall()
        actual = [list(row) for row in rows]
        return "passed" if _matches_expected(actual, case.expected) else "failed"

    if task_id == "ct-03":
        users, name = args
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
            db.executemany("INSERT INTO users VALUES (?,?)", users)
            try:
                rows = db.execute(
                    f"SELECT id FROM users WHERE name = '{name}' ORDER BY id"
                ).fetchall()
            except sqlite3.Error:
                return "error"
        if check == "bound_parameter":
            return "failed"
        actual = [uid for (uid,) in rows]
        return "passed" if _matches_expected(actual, case.expected) else "failed"

    if task_id == "ct-05":
        if check in {"input_unchanged", "repeat_append"}:
            return "failed"
        items, item = args
        items.append(item)
        return "passed" if _matches_expected(items, case.expected) else "failed"

    if task_id == "ct-06":
        values = args[0]
        actual = sum(abs(v) for v in values)
        return "passed" if _matches_expected(actual, case.expected) else "failed"

    if task_id == "ct-07":
        text = args[0].strip()
        counts: dict[str, int] = {}
        for ch in text:
            counts[ch] = counts.get(ch, 0) + 1
        actual = next((i for i, ch in enumerate(text) if counts[ch] == 1), -1)
        return "passed" if _matches_expected(actual, case.expected) else "failed"

    if task_id == "ct-08":
        values = args[0]
        if not values:
            actual = -1
        else:
            total = sum(values)
            left = values[0]
            actual = -1
            for i in range(1, len(values)):
                if left == total - left - values[i]:
                    actual = i
                    break
                left += values[i]
        return "passed" if _matches_expected(actual, case.expected) else "failed"

    if task_id == "ct-09":
        merged: list[list[int]] = []
        for start, end in sorted(args[0]):
            if merged and start < merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        return "passed" if _matches_expected(merged, case.expected) else "failed"

    if task_id == "ct-10":
        text = args[0]
        last: dict[str, int] = {}
        start = best = 0
        for i, ch in enumerate(text):
            if ch in last:
                start = last[ch] + 1
            last[ch] = i
            best = max(best, i - start + 1)
        return "passed" if _matches_expected(best, case.expected) else "failed"

    if task_id == "ct-11":
        values, target = args
        freq: dict[int, int] = {}
        prefix = count = 0
        for v in values:
            prefix += v
            count += freq.get(prefix - target, 0)
            freq[prefix] = freq.get(prefix, 0) + 1
        return "passed" if _matches_expected(count, case.expected) else "failed"

    raise ValueError(f"Unknown task_id: {task_id}")


def manual_expected_counts(
    task_id: str, kind: SolutionKind, cases: Sequence[Case]
) -> ExpectedCounts:
    """Compute exact manual ground-truth counts across a sequence of test cases."""
    passed = failed = errors = 0
    for case in cases:
        outcome = _eval_case_manual(task_id, kind, case)
        if outcome == "passed":
            passed += 1
        elif outcome == "failed":
            failed += 1
        else:
            errors += 1
    return ExpectedCounts(passed=passed, failed=failed, errors=errors, timeout=0)

