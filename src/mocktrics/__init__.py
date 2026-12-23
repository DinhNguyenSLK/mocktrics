"""Command-line entry point for Mocktrics."""

import argparse
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mocktrics")
    commands = parser.add_subparsers(dest="command")
    validate = commands.add_parser(
        "validate-knowledge", help="Check public and private knowledge offline."
    )
    validate.add_argument("root", type=Path, nargs="?", default=Path("data/knowledge"))
    args = parser.parse_args(argv)
    if args.command is None:
        print("Hello from mocktrics!")
        return 0

    from .knowledge import validate_knowledge

    try:
        counts = validate_knowledge(args.root)
    except (ValueError, OSError) as error:
        print(f"Knowledge validation failed: {error}", file=sys.stderr)
        return 1

    print(" ".join(f"{key}={count}" for key, count in counts.items()))
    return 0
