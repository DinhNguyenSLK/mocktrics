"""Mocktrics technical interview agent."""


def main(argv: list[str] | None = None) -> int:
    from .cli import main as run_cli

    return run_cli(argv)
