"""Start a disposable container per input. No mounts, host shell or image pulls."""

import subprocess
from pathlib import Path
from threading import Event, Thread
from time import monotonic
from uuid import uuid4

from mocktrics.knowledge.schemas import Task

STARTUP_SECONDS = 30
TEARDOWN_SECONDS = 15
OUTPUT_BYTES = 64 * 1024


class SandboxUnavailable(RuntimeError):
    pass


def command(task: Task, name: str) -> list[str]:
    if task.language == "python":
        runtime = ["python:3.12-slim-bookworm", "python", "-I", "-B", "-c"]
        runner = "runner.py"
    else:
        runtime = ["node:22-bookworm-slim", "node", "-e"]
        runner = "runner.cjs"
    memory = f"{task.limits.memory_mb}m"
    return [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        name,
        "--pull=never",
        "--network=none",
        "--ipc=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--log-driver=none",
        "--memory",
        memory,
        "--memory-swap",
        memory,
        "--cpus=1",
        "--pids-limit=64",
        "--ulimit=nofile=64:64",
        "--ulimit=core=0",
        "--ulimit=fsize=1048576:1048576",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16m",
        "--workdir=/tmp",
        "--entrypoint=timeout",
        runtime[0],
        "-k",
        "1",
        str(task.limits.time_s_per_test),
        *runtime[1:],
        Path(__file__).with_name(runner).read_text(encoding="utf-8"),
    ]


def _exchange(process, payload, ready, output, timing):
    try:
        if process.stdout.readline(16).strip() != b"READY":
            return
        timing[0] = monotonic()
        ready.set()
        process.stdin.write(payload)
        process.stdin.close()
        while chunk := process.stdout.read(8192):
            output.extend(chunk[: max(0, OUTPUT_BYTES + 1 - len(output))])
    except (OSError, ValueError):
        return
    finally:
        if timing[0] is not None:
            timing[1] = monotonic()


def _stop(process, name):
    process.kill()
    subprocess.run(
        ["docker", "rm", "-f", name],
        timeout=STARTUP_SECONDS,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def execute(task: Task, payload: str) -> tuple[str, str, bool]:
    name = "mocktrics-" + uuid4().hex
    ready, output = Event(), bytearray()
    timing: list[float | None] = [None, None]
    try:
        with subprocess.Popen(
            command(task, name),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as process:
            worker = Thread(
                target=_exchange,
                args=(process, payload.encode(), ready, output, timing),
                daemon=True,
            )
            worker.start()
            if not ready.wait(timeout=STARTUP_SECONDS):
                _stop(process, name)
                raise SandboxUnavailable
            try:
                code = process.wait(
                    timeout=task.limits.time_s_per_test + TEARDOWN_SECONDS
                )
            except subprocess.TimeoutExpired:
                _stop(process, name)
                return "timeout", "", False
            worker.join(timeout=TEARDOWN_SECONDS)
            if worker.is_alive():
                raise SandboxUnavailable
    except (OSError, subprocess.TimeoutExpired):
        raise SandboxUnavailable from None
    truncated = len(output) > OUTPUT_BYTES
    exec_elapsed = (
        (timing[1] - timing[0])
        if (timing[0] is not None and timing[1] is not None)
        else 0.0
    )
    # GNU timeout exits 124 on SIGTERM at time_s_per_test; exit 137 from `timeout -k 1`
    # only happens ~1s later (time_s_per_test + 1). Earlier exit 137 indicates OOM kill -> error.
    if code == 124 or (
        code == 137 and exec_elapsed >= task.limits.time_s_per_test + 0.5
    ):
        return "timeout", "", truncated
    if code or truncated:
        return "error", "", truncated
    return "ok", output.decode("utf-8", errors="replace"), False
