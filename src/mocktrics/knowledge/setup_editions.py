"""Initialize immutable question and grading snapshots from the indexed corpus."""

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from mocktrics.retrieval.encoder import REVISION
from mocktrics.retrieval.postgres import Scope

from .editions import Edition, Editor, append
from .schemas import Question, upgrade_question


def seed(config: Editor) -> Edition:
    with config.connect(Scope.PUBLIC) as db:
        questions = [
            row[0]
            for row in db.execute(
                "SELECT payload FROM interview.chunks WHERE kind='question' AND profile=%s ORDER BY id",
                (REVISION,),
            )
        ]
    with config.connect(Scope.GRADING) as db:
        records = {"key": {}, "rubric": {}}
        for kind, key, payload in db.execute(
            "SELECT kind,id,payload FROM grading.chunks WHERE profile=%s", (REVISION,)
        ):
            records[kind][key] = payload
    if not questions:
        raise ValueError("Index the knowledge bank before creating editions")
    return Edition(
        revision=0, questions=questions, keys=records["key"], rubrics=records["rubric"]
    )


def upgrade_metadata(db: Connection) -> None:
    """Update indexed metadata without recomputing unchanged embeddings."""
    rows = db.execute(
        "SELECT id,payload FROM interview.chunks WHERE kind='question' AND (level IS NOT NULL OR payload ? 'level' OR jsonb_typeof(payload->'difficulty')='number')"
    ).fetchall()
    with db.cursor() as cursor:
        cursor.executemany(
            "UPDATE interview.chunks SET level=NULL,payload=%s WHERE kind='question' AND id=%s",
            [
                (Jsonb(Question.model_validate(upgrade_question(q)).model_dump()), key)
                for key, q in rows
            ],
        )
    db.execute(
        "UPDATE grading.chunks SET level=NULL WHERE kind='key' AND level IS NOT NULL"
    )
    latest = db.execute(
        "SELECT revision,questions FROM interview.editions ORDER BY revision DESC LIMIT 1"
    ).fetchone()
    if not latest:
        return
    revision, questions = latest
    upgraded = [upgrade_question(q) for q in questions]
    if upgraded == questions:
        return
    validated = [Question.model_validate(q).model_dump() for q in upgraded]
    db.execute(
        "INSERT INTO interview.editions(revision,questions) VALUES (%s,%s)",
        (revision + 1, Jsonb(validated)),
    )
    copied = db.execute(
        "INSERT INTO grading.editions(revision,keys,rubrics) SELECT %s,keys,rubrics FROM grading.editions WHERE revision=%s",
        (revision + 1, revision),
    )
    if copied.rowcount != 1:
        raise ValueError("Missing grading edition")


def install(config: Editor) -> None:
    with config.connect(None) as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext('mocktrics.editions'))")
        if not db.execute(
            "SELECT 1 FROM pg_roles WHERE rolname='mocktrics_editor'"
        ).fetchone():
            db.execute(
                sql.SQL("CREATE ROLE mocktrics_editor LOGIN PASSWORD {}").format(
                    sql.Literal(config.editor_password.get_secret_value())
                )
            )
        db.execute("""CREATE TABLE IF NOT EXISTS interview.editions(
            revision bigint PRIMARY KEY,questions jsonb NOT NULL,actor uuid,
            published_at timestamptz NOT NULL DEFAULT now())""")
        db.execute("""CREATE TABLE IF NOT EXISTS grading.editions(
            revision bigint PRIMARY KEY REFERENCES interview.editions,keys jsonb NOT NULL,rubrics jsonb NOT NULL)""")
        db.execute("GRANT USAGE ON SCHEMA interview,grading TO mocktrics_editor")
        db.execute(
            "GRANT INSERT ON interview.editions,grading.editions TO mocktrics_editor"
        )
        db.execute(
            "GRANT SELECT(revision,questions) ON interview.editions TO mocktrics_interview"
        )
        db.execute("GRANT SELECT ON grading.editions TO mocktrics_grading")
        upgrade_metadata(db)
        if not db.execute("SELECT 1 FROM interview.editions LIMIT 1").fetchone():
            append(db, seed(config), None)


if __name__ == "__main__":
    install(Editor())
    print("Knowledge editions ready.")
