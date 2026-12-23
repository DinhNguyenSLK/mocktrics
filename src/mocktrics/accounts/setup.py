"""Run versioned migrations and bootstrap the initial administrator once."""

from pathlib import Path
from secrets import token_urlsafe

from argon2 import PasswordHasher
from psycopg import sql
from pydantic import Field, SecretStr

from .database import Settings


class SetupSettings(Settings):
    owner_password: SecretStr = Field(min_length=1)
    admin_email: str = "admin@mocktrics.local"


def migrate(db, config: SetupSettings) -> None:
    db.execute("SELECT pg_advisory_xact_lock(hashtext('mocktrics.accounts'))")
    if not db.execute(
        "SELECT 1 FROM pg_roles WHERE rolname='mocktrics_app'"
    ).fetchone():
        db.execute(
            sql.SQL("CREATE ROLE mocktrics_app LOGIN PASSWORD {}").format(
                sql.Literal(config.password.get_secret_value())
            )
        )
    db.execute(
        "CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY, applied_at timestamptz DEFAULT now())"
    )
    installed = {row["name"] for row in db.execute("SELECT name FROM migrations")}
    for script in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
        if script.name not in installed:
            db.execute(script.read_text(encoding="utf-8"))
            db.execute("INSERT INTO migrations (name) VALUES (%s)", (script.name,))


def initialize(config: SetupSettings, directory: Path) -> None:
    with config.connect(owner_password=config.owner_password) as db:
        migrate(db, config)
        if db.execute("SELECT 1 FROM staff WHERE role='admin'").fetchone():
            return
        password = token_urlsafe(24)
        email = config.admin_email.strip().lower()
        db.execute(
            "INSERT INTO staff (email,name,password_hash,role) VALUES (%s,%s,%s,'admin')",
            (email, "Quản trị viên", PasswordHasher().hash(password)),
        )
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / "admin.txt").open("x", encoding="utf-8") as file:
            Path(file.name).chmod(0o600)
            file.write(f"{email}\n{password}\n")


if __name__ == "__main__":
    initialize(SetupSettings(), Path(".runtime"))
    print("Account database ready.")
