"""
Where an agent's Python runs: a Docker container with Python and SymPy, cut off from everything (2026-12-02).

WHY. Small steps can let the Maxima author write its variants as Python code that makes a list of rows
(agents/variant_rows.py; Michele, 2026-12-02: the job is a list of variants that meet the criteria, not
perfect Maxima, and models write Python far better than Maxima). Code a model wrote is never run in the
app's own process, with any fallback: here, or nowhere. With no Docker, the tool says so and the build goes
on without it (the core writes its draws in Maxima, as before).

THE CONTAINER (sandbox/python/Dockerfile, built here the first time it is needed, about a minute): a fresh
one per script, removed after; no network; a read-only disk with a small /tmp; no Linux capabilities and no
new privileges; an unprivileged user; 512 MB of memory, one CPU, 64 processes; killed after TIMEOUT seconds;
its output read up to OUTPUT_CAP. The script goes in on stdin: nothing of this machine is mounted.

Other ways weighed (2026-12-02): Pyodide (Python in WebAssembly) would also work in installed copies, which
use the hosted STACK-API and have no Docker; it needs a Node process with its own permission limits, and was
left for when the tool is measured and wanted there. Docker first because the STACK-API already needs it on a
developer's machine. A check of the code's text (agents/python_tidy.py) runs before, but it is not the guard.
"""

import hashlib
import json
import os
import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

SANDBOX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox", "python")
IMAGE = "stacker-python-sandbox"
MARKER = "SANDBOXROWS"          # harness.py's, around its JSON
TIMEOUT = 30                    # seconds a script may run, the container's start included
OUTPUT_CAP = 2_000_000          # characters read from the container; more and it is killed
BUILD_TIMEOUT = 900
_REPORT = re.compile(rf"{MARKER}(.*?){MARKER}", re.S)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SandboxUnavailable(RuntimeError):
    """No Docker, or the image couldn't be built: the tool can't run here."""


@dataclass
class SandboxRows:
    names: list = field(default_factory=list)   # the question variables a row sets, in the row's order
    rows: list = field(default_factory=list)    # each row's values, as Maxima
    error: str = ""                             # the script's error, or why its rows were refused
    seconds: float = 0.0


def image_tag() -> str:
    """The image's name with a hash of what it is built from: a change to either file builds it again."""
    digest = hashlib.sha256()
    for name in ("Dockerfile", "harness.py"):
        with open(os.path.join(SANDBOX_DIR, name), "rb") as handle:
            digest.update(handle.read())
    return f"{IMAGE}:{digest.hexdigest()[:12]}"


def _docker(args: list, timeout: int, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, creationflags=_NO_WINDOW, **kwargs)


_ready: dict = {}


def ready() -> tuple:
    """(True, "") when Docker answers and the image is there or was just built; else (False, why). Once per run."""
    if "answer" in _ready:
        return _ready["answer"]
    try:
        info = _docker(["info", "--format", "{{.ServerVersion}}"], timeout=20)
        if info.returncode != 0:
            answer = (False, "Docker isn't running")
        else:
            answer = _ensure_image()
    except (OSError, subprocess.TimeoutExpired):
        answer = (False, "Docker isn't installed or doesn't answer")
    _ready["answer"] = answer
    return answer


def _ensure_image() -> tuple:
    tag = image_tag()
    if _docker(["image", "inspect", tag], timeout=30).returncode == 0:
        return True, ""
    built = _docker(["build", "-t", tag, SANDBOX_DIR], timeout=BUILD_TIMEOUT)
    if built.returncode != 0:
        return False, "the Python sandbox's image couldn't be built: " + (built.stderr or built.stdout)[-300:]
    return True, ""


def command(name: str, tag: str) -> list:
    """The `docker run` of one script: everything a container could reach, taken away."""
    return ["docker", "run", "--rm", "-i", "--name", name,
            "--network", "none", "--read-only", "--tmpfs", "/tmp:size=16m",
            "--memory", "512m", "--memory-swap", "512m", "--cpus", "1", "--pids-limit", "64",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--user", "65534:65534", tag]


def run_rows(script: str, timeout: int = TIMEOUT) -> SandboxRows:
    """The rows `script` makes, run in a fresh container. SandboxUnavailable when there is no sandbox here."""
    ok, why = ready()
    if not ok:
        raise SandboxUnavailable(why)
    name = f"stacker-py-{uuid.uuid4().hex[:12]}"
    started = time.monotonic()
    process = subprocess.Popen(command(name, image_tag()), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                               creationflags=_NO_WINDOW)
    chunks, size = [], [0]

    def read() -> None:
        while True:
            chunk = process.stdout.read(65536)
            if not chunk:
                return
            if size[0] < OUTPUT_CAP:
                chunks.append(chunk)
                size[0] += len(chunk)
                if size[0] >= OUTPUT_CAP:
                    _kill(name)   # once; what still comes is read and dropped

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        process.stdin.write(script)
        process.stdin.close()
    except OSError:
        pass
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(name)
        process.kill()
        return SandboxRows(error=f"the code ran for more than {timeout} seconds and was stopped",
                           seconds=time.monotonic() - started)
    reader.join(timeout=5)
    seconds = time.monotonic() - started
    if size[0] >= OUTPUT_CAP:
        return SandboxRows(error="the code printed too much and was stopped: don't print, set `rows`", seconds=seconds)
    return read_report("".join(chunks), process.stderr.read() if process.stderr else "", seconds)


def _kill(name: str) -> None:
    try:
        _docker(["kill", name], timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        pass


def read_report(stdout: str, stderr: str = "", seconds: float = 0.0) -> SandboxRows:
    """The harness's JSON, or what went wrong (the container killed for memory has none)."""
    found = _REPORT.search(stdout or "")
    if not found:
        tail = (stderr or "").strip()[-300:]
        return SandboxRows(error="the code stopped before giving its rows (too much memory?)" + (f": {tail}" if tail else ""),
                           seconds=seconds)
    try:
        data = json.loads(found.group(1))
    except ValueError:
        return SandboxRows(error="the sandbox's report couldn't be read", seconds=seconds)
    if data.get("error"):
        return SandboxRows(error=str(data["error"]), seconds=seconds)
    return SandboxRows(names=list(data.get("names") or []), rows=[list(r) for r in data.get("rows") or []],
                       seconds=seconds)


def forget() -> None:
    """Ask Docker again on the next run (tests; a person who has just started Docker)."""
    _ready.clear()


def last_reason() -> Optional[str]:
    answer = _ready.get("answer")
    return None if not answer or answer[0] else answer[1]
