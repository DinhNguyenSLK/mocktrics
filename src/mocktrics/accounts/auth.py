"""Bound login attempts and revoke opaque sessions on account changes."""

from functools import lru_cache
from hashlib import sha256
from secrets import token_urlsafe

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from .database import Settings

hasher = PasswordHasher()


def digest(value: str) -> bytes:
    return sha256(value.encode()).digest()


@lru_cache
def _dummy_hash() -> str:
    return hasher.hash(token_urlsafe())


def _allowed(db, identity: bytes, config: Settings) -> bool:
    db.execute("DELETE FROM login_attempts WHERE expires_at <= now()")
    result = db.execute(
        """
        INSERT INTO login_attempts VALUES (%s, 1, now()+make_interval(mins=>%s))
        ON CONFLICT(identity) DO UPDATE SET attempts=login_attempts.attempts+1
        RETURNING attempts
    """,
        (identity, config.login_window_minutes),
    ).fetchone()
    return result["attempts"] <= config.login_limit


def login(config: Settings, email: str, password: str) -> str | None:
    identity = digest(email)
    with config.connect() as db:
        # Lock staff before the throttle row, as password resets do.
        user = db.execute(
            "SELECT id,password_hash,active FROM staff WHERE email=%s AND role IN ('admin','candidate') FOR UPDATE",
            (email,),
        ).fetchone()
        if not _allowed(db, identity, config):
            return None
        try:
            hasher.verify(user["password_hash"] if user else _dummy_hash(), password)
        except VerifyMismatchError:
            return None
        if not user or not user["active"]:
            return None
        token = token_urlsafe(32)
        db.execute("DELETE FROM login_attempts WHERE identity=%s", (identity,))
        db.execute("DELETE FROM sessions WHERE expires_at<=now()")
        db.execute("UPDATE staff SET last_login=now() WHERE id=%s", (user["id"],))
        db.execute(
            "INSERT INTO sessions VALUES (%s,%s,now()+make_interval(hours=>%s))",
            (digest(token), user["id"], config.session_hours),
        )
        return token


def current(config: Settings, token: str) -> dict | None:
    with config.connect() as db:
        return db.execute(
            """
            SELECT u.id,u.name,u.role,u.email FROM sessions s JOIN staff u ON u.id=s.staff_id
            WHERE s.token_hash=%s AND s.expires_at>now() AND u.active AND u.role IN ('admin','candidate')
        """,
            (digest(token),),
        ).fetchone()


def logout(config: Settings, token: str) -> None:
    with config.connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash=%s", (digest(token),))
