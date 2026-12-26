"""Start a disposable container per input. No mounts, host shell or image pulls."""

import subprocess
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

from mocktrics.knowledge.schemas import Task

STARTUP_SECONDS = 20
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
        "-s",
        "KILL",
        str(task.limits.time_s_per_test),
        *runtime[1:],
        Path(__file__).with_name(runner).read_text(encoding="utf-8"),
    ]


def _exchange(process, payload, ready, output):
    try:
        if process.stdout.readline(16).strip() != b"READY":
            return
        ready.set()
        process.stdin.write(payload)
        process.stdin.close()
        while chunk := process.stdout.read(8192):
            output.extend(chunk[: max(0, OUTPUT_BYTES + 1 - len(output))])
    except (OSError, ValueError):
        return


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
    try:
        with subprocess.Popen(
            command(task, name),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as process:
            worker = Thread(
                target=_exchange,
                args=(process, payload.encode(), ready, output),
                daemon=True,
            )
            worker.start()
            try:
                code = process.wait(
                    timeout=STARTUP_SECONDS + task.limits.time_s_per_test
                )
            except subprocess.TimeoutExpired:
                _stop(process, name)
                if not ready.is_set():
                    raise SandboxUnavailable from None
                return "timeout", "", False
            worker.join(timeout=STARTUP_SECONDS)
            if worker.is_alive() or not ready.is_set():
                raise SandboxUnavailable
    except (OSError, subprocess.TimeoutExpired):
        raise SandboxUnavailable from None
    truncated = len(output) > OUTPUT_BYTES
    if code in {124, 137}:
        return "timeout", "", truncated
    if code or truncated:
        return "error", "", truncated
    return "ok", output.decode("utf-8", errors="replace"), False
