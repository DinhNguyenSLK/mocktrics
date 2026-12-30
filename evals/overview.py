"""Compare full and paged responses in one disposable PostgreSQL transaction."""

import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from psycopg import Connection, sql

from mocktrics.accounts.setup import SetupSettings
from mocktrics.api.recruitment import Overview
from mocktrics.recruitment.service import overview


def prepare(db: Connection) -> None:
    name = sql.Identifier("test_" + uuid4().hex)
    db.execute(sql.SQL("CREATE SCHEMA {}").format(name))
    db.execute(sql.SQL("SET LOCAL search_path TO {}").format(name))
    for migration in sorted(Path("src/mocktrics/accounts/migrations").glob("*.sql")):
        db.execute(migration.read_text(encoding="utf8"))
    db.execute("""INSERT INTO jobs(title,description,role,level,duration_min,plan)
        VALUES ('QA','QA','backend','junior',30,'{}')""")


def populate(db: Connection, start: int, end: int) -> None:
    db.execute(
        """WITH a AS (
       INSERT INTO applications(job_id,name,email)
       SELECT jobs.id,'QA','test'||i||'@example.org'
       FROM jobs CROSS JOIN generate_series(%s::int,%s::int) i RETURNING id)
       INSERT INTO recruitment_events(target,event) SELECT id,'applied' FROM a""",
        (start, end),
    )


def measure(db: Connection, size: int | None) -> dict:
    times = []
    for _ in range(6):
        start = perf_counter()
        out = Overview(**overview(db, size=size)).model_dump_json()
        times.append(round((perf_counter() - start) * 1000, 2))
    return {"bytes": len(out.encode()), "median_ms": median(times[1:])}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--page-size", type=int, required=True)
    args = parser.parse_args()
    if args.page_size < 1:
        parser.error("Expected a positive page size")
    config = SetupSettings()
    with config.connect(owner_password=config.owner_password) as db:
        try:
            prepare(db)
            previous = 0
            for count in (100, 1000, 5000):
                populate(db, previous + 1, count)
                print(
                    json.dumps(
                        {
                            "applications": count,
                            "full": measure(db, None),
                            "paged": measure(db, args.page_size),
                        }
                    ),
                    flush=True,
                )
                previous = count
        finally:
            db.rollback()


if __name__ == "__main__":
    main()
