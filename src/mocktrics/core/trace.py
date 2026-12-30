"""Metadata-only traces. No prompts, tool arguments or exception messages."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal
from uuid import UUID, uuid4

from .permissions import Role, Tool

_WRITE_LOCK = Lock()


@dataclass(frozen=True)
class Run:
    directory: Path
    session_id: UUID = field(default_factory=uuid4)
    run_id: UUID = field(default_factory=uuid4)

    def record(
        self,
        action: Tool | Literal["model", "unknown_tool", "sandbox"],
        status: Literal["allowed", "denied", "ok", "error"],
        started: float,
        *,
        role: Role | None = None,
        fields: tuple[str, ...] = (),
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        cost_usd: float | None = None,
    ) -> None:
        trace_dir = self.directory / "traces"
        trace_dir.mkdir(parents=True, exist_ok=True)
        event = {
            "timestamp": datetime.now(UTC).isoformat(),
            "session_id": str(self.session_id),
            "run_id": str(self.run_id),
            "action": action,
            "status": status,
            "duration_ms": round((perf_counter() - started) * 1000, 3),
            "role": role,
            "redacted_fields": fields,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "cost_usd": cost_usd,
        }
        with (
            _WRITE_LOCK,
            (trace_dir / f"{self.run_id}.jsonl").open("a", encoding="utf-8") as stream,
        ):
            stream.write(json.dumps(event) + "\n")
