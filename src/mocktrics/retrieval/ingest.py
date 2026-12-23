"""Refresh both collections in one transaction. Reuse unchanged vectors."""

from itertools import batched
from pathlib import Path

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from mocktrics.knowledge import load_public

from .chunks import Chunk, grading_chunks, public_chunks
from .encoder import REVISION, Jina, vector_literal
from .postgres import Database, Scope, prepare, table


def _refresh(db: Connection, scope: Scope, chunks: list[Chunk], encoder: Jina) -> int:
    target = table(scope)
    rows = db.execute(
        sql.SQL(
            "SELECT kind,id,role,level,competency,body,payload,profile FROM {}"
        ).format(target)
    )
    previous = {
        (kind, key): (role, level, competency, body, payload, profile)
        for kind, key, role, level, competency, body, payload, profile in rows
    }
    pending = []
    for chunk in chunks:
        current = (
            chunk.role,
            chunk.level,
            chunk.competency,
            chunk.body,
            chunk.payload,
            REVISION,
        )
        if previous.pop((chunk.kind, chunk.key), None) != current:
            pending.append(chunk)
    with db.cursor() as cursor:
        cursor.executemany(
            sql.SQL("DELETE FROM {} WHERE kind=%s AND id=%s").format(target),
            list(previous),
        )
        insert = sql.SQL("""
            INSERT INTO {} (kind,id,role,level,competency,body,payload,profile,embedding)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)
            ON CONFLICT (kind,id) DO UPDATE SET
                role=excluded.role,level=excluded.level,competency=excluded.competency,
                body=excluded.body,payload=excluded.payload,profile=excluded.profile,embedding=excluded.embedding
        """).format(target)
        for batch in batched(pending, 16):
            vectors = encoder.encode([c.body for c in batch], "document")
            cursor.executemany(
                insert,
                [
                    (
                        c.kind,
                        c.key,
                        c.role,
                        c.level,
                        c.competency,
                        c.body,
                        Jsonb(c.payload),
                        REVISION,
                        vector_literal(vector),
                    )
                    for c, vector in zip(batch, vectors, strict=True)
                ],
            )
    return len(pending)


def ingest(root: Path, settings: Database, encoder: Jina) -> dict[str, int]:
    catalog = load_public(root)
    public = list(public_chunks(catalog))
    grading = list(grading_chunks(root, catalog))
    with settings.connect(None) as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext('mocktrics.ingest'))")
        prepare(db, settings)
        changed = _refresh(db, Scope.PUBLIC, public, encoder)
        changed += _refresh(db, Scope.GRADING, grading, encoder)
    return {"public": len(public), "grading": len(grading), "embedded": changed}
