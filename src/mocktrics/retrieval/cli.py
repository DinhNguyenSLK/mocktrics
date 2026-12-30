"""Maintainer indexing and read-only public search commands."""

import argparse
import json
import sys
from pathlib import Path

from psycopg import Error as DatabaseError

from mocktrics.knowledge.schemas import DIFFICULTIES, LEVELS, ROLES

from .encoder import Jina
from .ingest import ingest
from .postgres import Database
from .search import Search, search


def add_commands(commands) -> None:
    index = commands.add_parser(
        "index-knowledge", help="Refresh local pgvector collections."
    )
    index.add_argument("root", type=Path, nargs="?", default=Path("data/knowledge"))
    index.set_defaults(handler=_index)
    query = commands.add_parser(
        "search", help="Search public knowledge with local Jina."
    )
    query.add_argument("query")
    query.add_argument("--kind", choices=("question", "competency"), default="question")
    query.add_argument("--role", choices=ROLES, required=True)
    query.add_argument("--level", choices=LEVELS)
    query.add_argument("--competency")
    query.add_argument(
        "--type",
        dest="question_type",
        choices=("technical", "behavioral", "situational"),
    )
    query.add_argument("--difficulty", choices=DIFFICULTIES)
    query.add_argument("--limit", type=int, default=argparse.SUPPRESS)
    query.set_defaults(handler=_search)


def _index(args: argparse.Namespace):
    return ingest(args.root, Database(), Jina())


def _search(args: argparse.Namespace):
    request = Search(
        **{
            key: value
            for key, value in vars(args).items()
            if key in Search.model_fields
        }
    )
    if (args.kind == "competency") != bool(args.level):
        raise ValueError("Level is required only for competency search")
    result = search(Database(), Jina(), request, kind=args.kind, level=args.level)
    return [
        {"id": hit.key, "competency": hit.competency, "text": hit.body}
        for hit in result
    ]


def execute(args: argparse.Namespace) -> int:
    try:
        result = args.handler(args)
    except DatabaseError:
        print(
            "RAG database error. Check Compose, credentials and index.", file=sys.stderr
        )
        return 1
    except (ImportError, OSError, RuntimeError):
        print(
            "Check the local Jina snapshot and install the rag extra.", file=sys.stderr
        )
        return 1
    except ValueError:
        print("Invalid retrieval settings, input or corpus.", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0
