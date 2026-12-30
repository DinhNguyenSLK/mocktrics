"""Bind trusted handlers once and check permissions before every invocation."""

from collections.abc import Callable, Mapping
from time import perf_counter

from .audit import append_access
from .permissions import CONFIDENTIAL, Role, Tool, permits
from .privacy import RedactedText
from .trace import Run


class ToolRunner:
    def __init__(self, run: Run, role: Role, handlers: Mapping[Tool, Callable]):
        self.run = run
        self.role = Role(role)
        self.handlers = dict(handlers)

    def invoke(self, name: str, **arguments):
        started = perf_counter()
        try:
            tool = Tool(name)
        except ValueError:
            self.run.record("unknown_tool", "denied", started, role=self.role)
            raise PermissionError("Tool unavailable") from None

        allowed = permits(self.role, tool) and tool in self.handlers
        if tool in CONFIDENTIAL:
            append_access(
                self.run.directory / "audit.sqlite3",
                self.run.session_id,
                self.run.run_id,
                self.role,
                tool,
                allowed,
            )
        if not allowed:
            self.run.record(tool, "denied", started, role=self.role)
            raise PermissionError("Tool unavailable")

        self.run.record(tool, "allowed", started, role=self.role)
        status = "error"
        fields = ()
        try:
            result = self.handlers[tool](**arguments)
            if isinstance(result, RedactedText):
                fields = result.fields
            status = "ok"
            return result
        finally:
            self.run.record(tool, status, started, role=self.role, fields=fields)
