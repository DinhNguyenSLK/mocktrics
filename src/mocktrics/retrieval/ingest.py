"""Refresh both collections in one transaction. Reuse unchanged vectors."""

from itertools import batched
from pathlib import Path

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from mocktrics.knowledge import load_public

from .chunks import Chunk, grading_chunks, public_chunks
from .encoder import REVISION, Jina, vector_literal
from .postgres import Database, Scope, prepare, table


def _refresh(
    db: Connection, scope: Scope, chunks: list[Chunk], encoder: Jina
) -> tuple[int, int]:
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
    pending: list[Chunk] = []
    metadata_only: list[Chunk] = []
    for chunk in chunks:
        current = (
            chunk.role,
            chunk.level,
            chunk.competency,
            chunk.body,
            chunk.payload,
            REVISION,
        )
        old = previous.pop((chunk.kind, chunk.key), None)
        if old == current:
            continue
        # Reuse the stored vector when only non-embedded metadata or payload fields changed.
        if old is not None and (old[3], old[5]) == (chunk.body, REVISION):
            metadata_only.append(chunk)
        else:
            pending.append(chunk)
    with db.cursor() as cursor:
        if previous:
            cursor.executemany(
                sql.SQL("DELETE FROM {} WHERE kind=%s AND id=%s").format(target),
                list(previous),
            )
        if metadata_only:
            cursor.executemany(
                sql.SQL(
                    "UPDATE {} SET role=%s,level=%s,competency=%s,payload=%s "
                    "WHERE kind=%s AND id=%s"
                ).format(target),
                [
                    (
                        c.role,
                        c.level,
                        c.competency,
                        Jsonb(c.payload),
                        c.kind,
                        c.key,
                    )
                    for c in metadata_only
                ],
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
    return len(pending), len(metadata_only)


def ingest(root: Path, settings: Database, encoder: Jina) -> dict[str, int]:
    catalog = load_public(root)
    public = list(public_chunks(catalog))
    grading = list(grading_chunks(root, catalog))
    with settings.connect(None) as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext('mocktrics.ingest'))")
        prepare(db, settings)
        pub_embedded, pub_updated = _refresh(db, Scope.PUBLIC, public, encoder)
        grd_embedded, grd_updated = _refresh(db, Scope.GRADING, grading, encoder)
    return {
        "public": len(public),
        "grading": len(grading),
        "embedded": pub_embedded + grd_embedded,
        "updated_metadata": pub_updated + grd_updated,
    }
