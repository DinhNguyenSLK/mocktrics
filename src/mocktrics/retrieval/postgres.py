"""Local PostgreSQL accounts and isolated pgvector tables."""

from enum import StrEnum

import psycopg
from psycopg import sql
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from .encoder import DIMENSION


class Scope(StrEnum):
    PUBLIC = "interview"
    GRADING = "grading"


class Database(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="RAG_",
        extra="ignore",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )
    host: str = "127.0.0.1"
    port: int = Field(55433, ge=1, le=65535)
    owner_password: SecretStr | None = None
    public_password: SecretStr | None = None
    grading_password: SecretStr | None = None

    def password(self, scope: Scope | None) -> str:
        secret = {
            None: self.owner_password,
            Scope.PUBLIC: self.public_password,
            Scope.GRADING: self.grading_password,
        }[scope]
        if not secret:
            raise ValueError("Missing RAG credentials")
        return secret.get_secret_value()

    def connect(self, scope: Scope | None):
        user = "mocktrics_owner" if scope is None else f"mocktrics_{scope}"
        return psycopg.connect(
            host=self.host,
            port=self.port,
            dbname="mocktrics",
            user=user,
            password=self.password(scope),
            connect_timeout=10,
        )


def table(scope: Scope) -> sql.Identifier:
    return sql.Identifier(scope.value, "chunks")


def prepare(db: psycopg.Connection, settings: Database) -> None:
    if len({settings.password(scope) for scope in (None, *Scope)}) != 3:
        raise ValueError("Use distinct RAG credentials")
    db.execute("CREATE EXTENSION IF NOT EXISTS vector")
    for scope in Scope:
        name = f"mocktrics_{scope}"
        reader = sql.Identifier(name)
        schema = sql.Identifier(scope.value)
        if not db.execute(
            "SELECT 1 FROM pg_roles WHERE rolname=%s", (name,)
        ).fetchone():
            db.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    reader, sql.Literal(settings.password(scope))
                )
            )
        db.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(schema))
        db.execute(
            sql.SQL(
                "CREATE TABLE IF NOT EXISTS {} ("
                "kind text, id text, role text NOT NULL, level text, competency text NOT NULL,"
                "body text NOT NULL, payload jsonb NOT NULL, profile text NOT NULL,"
                "embedding vector({}) NOT NULL, PRIMARY KEY(kind,id))"
            ).format(table(scope), sql.Literal(DIMENSION))
        )
        db.execute(sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(schema))
        db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(schema, reader))
        db.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(table(scope), reader))
