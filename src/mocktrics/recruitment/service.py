"""Transactional recruitment operations for authenticated staff."""

from collections.abc import Callable
from datetime import datetime
from secrets import token_urlsafe
from uuid import UUID

from psycopg import Connection

from mocktrics.accounts.auth import digest

from .report import Decision, disagreed

RECRUITMENT_ROLES = frozenset({"admin", "recruiter"})


class Conflict(Exception):
    pass


def audit(db: Connection, actor: UUID | None, target: UUID, event: str) -> None:
    db.execute(
        "INSERT INTO recruitment_events(actor,target,event) VALUES (%s,%s,%s)",
        (actor, target, event),
    )


def create_job(db: Connection, actor: UUID, fields: dict) -> UUID:
    key = db.execute(
        """INSERT INTO jobs(title,description,role,level,duration_min,plan)
        VALUES (%(title)s,%(description)s,%(role)s,%(level)s,%(duration_min)s,%(plan)s) RETURNING id""",
        fields,
    ).fetchone()["id"]
    audit(db, actor, key, "created")
    return key


def toggle_job(db: Connection, actor: UUID, key: UUID, opened: bool) -> None:
    if not db.execute(
        "UPDATE jobs SET is_open=%s WHERE id=%s AND is_open<>%s", (opened, key, opened)
    ).rowcount:
        raise Conflict
    audit(db, actor, key, "opened" if opened else "closed")


def apply(db: Connection, actor: UUID, job: UUID, name: str, email: str) -> UUID:
    row = db.execute(
        """INSERT INTO applications(job_id,name,email)
        SELECT id,%s,%s FROM jobs WHERE id=%s AND is_open FOR SHARE
        ON CONFLICT DO NOTHING RETURNING id""",
        (name, email.lower(), job),
    ).fetchone()
    if not row:
        raise Conflict
    audit(db, actor, row["id"], "applied")
    return row["id"]


def invite(db: Connection, actor: UUID, key: UUID, expires: datetime) -> str:
    token = token_urlsafe(32)
    row = db.execute(
        """UPDATE applications SET invitation=%s, expires_at=%s
        WHERE id=%s AND session_id IS NULL AND %s>clock_timestamp()
        AND job_id IN (SELECT id FROM jobs WHERE is_open FOR SHARE) RETURNING id""",
        (digest(token), expires, key, expires),
    ).fetchone()
    if not row:
        raise Conflict
    audit(db, actor, key, "invited")
    return token


def lookup(db: Connection, token: str) -> dict:
    row = db.execute(
        """SELECT a.id,a.session_id,j.title,j.role,j.level,j.duration_min,j.plan
        FROM applications a JOIN jobs j ON a.job_id=j.id
        WHERE invitation=%s AND (session_id IS NOT NULL OR expires_at>now())
        FOR UPDATE OF a""",
        (digest(token),),
    ).fetchone()
    if not row:
        raise Conflict
    return row


def get_application(db: Connection, key: UUID) -> dict:
    row = db.execute(
        "SELECT * FROM applications WHERE id=%s FOR UPDATE", (key,)
    ).fetchone()
    if not row:
        raise Conflict
    return row


def decide(
    db: Connection,
    token: str,
    key: UUID,
    choice: Decision,
    note: str,
    verify: Callable[[UUID, str], None],
) -> bool:
    # Recheck the live session under lock, including revocation during review.
    actor = db.execute(
        """SELECT u.id,u.role FROM staff u JOIN sessions s ON u.id=s.staff_id
        WHERE s.token_hash=%s AND s.expires_at>now() AND u.active FOR SHARE""",
        (digest(token),),
    ).fetchone()
    if not actor or actor["role"] not in RECRUITMENT_ROLES:
        audit(db, actor["id"] if actor else None, key, "denied")
        return False
    application = get_application(db, key)
    level = application["recommendation"]
    if not level:
        raise Conflict
    verify(application["session_id"], level)
    inserted = db.execute(
        """INSERT INTO recruitment_events(actor,target,event,decision,note,disagreed)
        VALUES (%s,%s,'decided',%s,%s,%s) ON CONFLICT DO NOTHING""",
        (actor["id"], key, choice, note, disagreed(level, choice)),
    )
    if not inserted.rowcount:
        raise Conflict
    return True


def overview(
    db: Connection,
    job_id: UUID | None = None,
    page: int = 1,
    search: str = "",
    size: int | None = None,
) -> dict:
    jobs = db.execute(
        "SELECT id,title,description,role,level,duration_min,is_open FROM jobs ORDER BY created_at DESC,id"
    ).fetchall()
    if not jobs:
        return {
            "jobs": [],
            "applications": [],
            "events": [],
            "more": False,
            "pending": 0,
        }
    selected = job_id or jobs[0]["id"]
    pending = db.execute("""SELECT count(*) AS count FROM applications a WHERE source IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM recruitment_events e WHERE e.target=a.id AND decision IS NOT NULL)""").fetchone()[
        "count"
    ]
    applications = db.execute(
        """SELECT a.id,job_id,name,email,expires_at,e.decision,
            CASE WHEN e.decision IS NOT NULL THEN 'decided'
                 WHEN source IS NOT NULL THEN 'awaiting_human_decision'
                 WHEN completed OR deadline<=now() THEN 'completed'
                 WHEN session_id IS NOT NULL THEN 'active'
                 WHEN expires_at<=now() THEN 'expired'
                 WHEN invitation IS NOT NULL THEN 'invited'
                 ELSE 'new' END AS status
            FROM applications a LEFT JOIN recruitment_events e ON e.target=a.id AND e.decision IS NOT NULL
            WHERE job_id=%s AND (%s='' OR strpos(lower(name || ' ' || email),lower(%s))>0)
            ORDER BY a.created_at DESC,a.id LIMIT %s OFFSET %s""",
        (
            selected,
            search,
            search,
            size + 1 if size else None,
            (page - 1) * (size or 0),
        ),
    ).fetchall()
    visible = applications[:size]
    targets = [selected, *(item["id"] for item in visible)]
    events = db.execute(
        """SELECT target,occurred_at,actor,event,decision,note,disagreed
            FROM recruitment_events WHERE target=ANY(%s) ORDER BY occurred_at DESC""",
        (targets,),
    ).fetchall()
    return {
        "jobs": jobs,
        "applications": visible,
        "events": events,
        "pending": pending,
        "more": len(visible) < len(applications),
    }
