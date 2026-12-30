"""Command-line entry points. Network and disk writes require explicit commands."""

import argparse
import sqlite3
import sys
from pathlib import Path
from time import time
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from .config import ModelSettings, Runtime
from .core.trace import Run
from .integrations.router import ModelError, Router
from .interview.store import InterviewStore
from .knowledge import validate_knowledge
from .retrieval import cli as retrieval


class HealthReply(BaseModel, extra="forbid"):
    status: Literal["ok"]


def _check_model() -> int:
    try:
        settings = ModelSettings()
        run = Run(settings.mocktrics_runtime_dir)
        with httpx.Client(trust_env=False) as client:
            Router(settings, client).generate(
                run, 'Return a JSON object with status "ok".', HealthReply
            )
    except ValidationError:
        print("Invalid router settings. Check .env.example.", file=sys.stderr)
        return 1
    except ModelError as error:
        print(f"Model check failed: {error}", file=sys.stderr)
        return 1
    except OSError:
        print("Unable to write the local trace.", file=sys.stderr)
        return 1
    print(f"9Router OK (run {run.run_id})")
    return 0


def _validate(root: Path) -> int:
    try:
        counts = validate_knowledge(root)
    except (ValueError, OSError) as error:
        print(f"Knowledge validation failed: {error}", file=sys.stderr)
        return 1
    print(" ".join(f"{key}={count}" for key, count in counts.items()))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mocktrics")
    commands = parser.add_subparsers(dest="command")
    validate = commands.add_parser(
        "validate-knowledge", help="Check public and private knowledge offline."
    )
    validate.add_argument("root", type=Path, nargs="?", default=Path("data/knowledge"))
    commands.add_parser("check-model", help="Send one synthetic request to 9Router.")
    commands.add_parser("purge-interviews", help="Delete interviews past retention.")
    retrieval.add_commands(commands)
    args = parser.parse_args(argv)
    if hasattr(args, "handler"):
        return retrieval.execute(args)
    if args.command == "validate-knowledge":
        return _validate(args.root)
    if args.command == "check-model":
        return _check_model()
    if args.command == "purge-interviews":
        try:
            removed = InterviewStore(Runtime().mocktrics_runtime_dir).purge(time())
        except (OSError, sqlite3.Error, ValidationError):
            print("Unable to purge expired interviews.", file=sys.stderr)
            return 1
        print(f"Expired interviews deleted: {removed}")
        return 0
    print("Hello from mocktrics!")
    return 0
