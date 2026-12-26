"""Account operations with optimistic concurrency and session invalidation."""

from uuid import UUID

from argon2.exceptions import VerifyMismatchError

from .auth import hasher
from .database import Settings


def register_candidate(config: Settings, name: str, email: str, password: str) -> None:
    password_hash = hasher.hash(password)
    with config.connect() as db:
        db.execute(
            "INSERT INTO staff(name,email,password_hash,role) VALUES (%s,%s,%s,'candidate')",
            (name, email.lower(), password_hash),
        )


def list_candidates(config: Settings) -> list[dict]:
    with config.connect() as db:
        return db.execute("""
          SELECT id,email,name,active,version,created_at,last_login
          FROM staff WHERE role='candidate' ORDER BY created_at DESC,id
        """).fetchall()


def update_candidate(
    config: Settings,
    account_id: UUID,
    version: int,
    name: str | None,
    active: bool | None,
) -> bool:
    with config.connect() as db:
        changed = db.execute(
            """
           UPDATE staff SET name=coalesce(%s,name),active=coalesce(%s,active),
             version=version+1
           WHERE id=%s AND role='candidate' AND version=%s RETURNING id
        """,
            (name, active, account_id, version),
        ).fetchone()
        if not changed:
            return False
        if active is False:
            db.execute("DELETE FROM sessions WHERE staff_id=%s", (account_id,))
        return True


def change_password(config: Settings, account_id: UUID, current: str, new: str) -> bool:
    with config.connect() as db:
        user = db.execute(
            "SELECT password_hash FROM staff WHERE id=%s AND active FOR UPDATE",
            (account_id,),
        ).fetchone()
        if not user:
            return False
        try:
            hasher.verify(user["password_hash"], current)
        except VerifyMismatchError:
            return False
        db.execute(
            "UPDATE staff SET password_hash=%s,version=version+1 WHERE id=%s",
            (hasher.hash(new), account_id),
        )
        db.execute("DELETE FROM sessions WHERE staff_id=%s", (account_id,))
        return True
