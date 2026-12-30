"""Python test harness. Docker receives this file as an isolated script."""

import json
import runpy
import sqlite3
import sys
from contextlib import closing
from copy import deepcopy
from pathlib import Path


class Lookup:
    def __init__(self, connection):
        self.connection = connection
        self.calls = []

    def execute(self, sql, parameters=()):
        self.calls.append((sql, parameters))
        return self.connection.execute(sql, parameters)

    def bound(self, name):
        if len(self.calls) != 1:
            return False
        sql, params = self.calls[0]
        values = params.values() if isinstance(params, dict) else params
        return sql.lstrip().upper().startswith("SELECT") and name in values


def database_case(db, entrypoint, solve, args, check):
    first, second = args
    if entrypoint == "order_customers":
        db.execute("CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER)")
        db.execute("CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
        db.executemany("INSERT INTO orders VALUES (?,?)", first)
        db.executemany("INSERT INTO customers VALUES (?,?)", second)
        db.execute("PRAGMA query_only = ON")
        return solve(db), True
    db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    db.executemany("INSERT INTO users VALUES (?,?)", first)
    db.execute("PRAGMA query_only = ON")
    lookup = Lookup(db)
    value = solve(lookup, second)
    return value, check != "bound_parameter" or lookup.bound(second)


def invoke(solve, entrypoint, args, check):
    if entrypoint in {"order_customers", "find_user_ids"}:
        with closing(sqlite3.connect(":memory:")) as db:
            return database_case(db, entrypoint, solve, args, check)
    if check == "independent_calls":
        return [solve(value) for value in args], True
    original = deepcopy(args)
    value = solve(*args)
    if check == "same_list":
        return value, value is args[1]
    return value, check != "input_unchanged" or original == args


if __name__ == "__main__" and sys.argv[0] == "-c":
    print("READY", flush=True)
    data = json.load(sys.stdin)
    # The container's only working directory is a per-test tmpfs.
    path = Path("submission.py")
    path.write_text(data["code"], encoding="utf-8")
    namespace = runpy.run_path(str(path), run_name="submission")
    key = data["entrypoint"]
    actual, valid = invoke(namespace[key], key, data["input"], data["check"])
    print(json.dumps({"actual": actual, "valid": valid}, allow_nan=False))
