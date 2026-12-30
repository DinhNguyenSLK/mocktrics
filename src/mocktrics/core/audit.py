"""Append-only local audit trail, independent from diagnostic traces."""

import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID


def append_access(
    path: Path, session_id: UUID, run_id: UUID, role: str, tool: str, allowed: bool
) -> None:
    """Record a confidential access check before running its handler."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS tool_access (
                id INTEGER PRIMARY KEY,
                occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                session_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                role TEXT NOT NULL,
                tool TEXT NOT NULL,
                allowed INTEGER NOT NULL CHECK (allowed IN (0, 1))
            );
            CREATE TRIGGER IF NOT EXISTS deny_access_update BEFORE UPDATE ON tool_access
            BEGIN SELECT RAISE(ABORT, 'append only'); END;
            CREATE TRIGGER IF NOT EXISTS deny_access_delete BEFORE DELETE ON tool_access
            BEGIN SELECT RAISE(ABORT, 'append only'); END;
        """)
        db.execute(
            "INSERT INTO tool_access (session_id, run_id, role, tool, allowed) VALUES (?, ?, ?, ?, ?)",
            (str(session_id), str(run_id), role, tool, allowed),
        )
