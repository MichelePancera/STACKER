"""
STACK on the person's own computer, put there by the app: no Docker, no account, nothing to configure.

Michele, 2026-12-31, after a check of 47 minutes on the shared server, and a hundred lecturers in mind: "with the
installation we could give two options: complete, saying how much it weighs, with a local way to do all the
deterministic checks without leaning on external servers; or without a server, leaning on external ones, which have limits".

WHAT IT IS. One small Linux with STACK's own API and Maxima (stack-local/, built by us from STACK's and goemaxima's
images: 135 MB to download, 492 MB on disk), which Windows runs by itself: WSL, part of Windows 10 and 11. Measured that
day against the same STACK in Docker: 28 questions of 28 the same answers, 7.5 s and 6.9 s; from off to a drawn question
1.6 s; brought in, 3.4 s. Nothing of the person's is in it, so taking it away loses nothing.

ONLY WINDOWS for now. On a Mac or Linux the way is "My own STACK server", with STACK's API in Docker.

THE FILE. `FILE_ENV` names one already on this computer (how we try it); else PUBLISHED's address, whose sha256 must
match. Until one is published the app doesn't offer it (`offered()`).

ITS ADDRESS is 127.0.0.1, never "localhost": Windows tries the other localhost first and loses 2 seconds a request.
"""

import hashlib
import os
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable, Optional

import requests

NAME = "stacker-stack"        # the Linux's name in WSL: the only one this file ever starts, stops or removes
ADDRESS = "http://127.0.0.1:3190"
FILE_ENV = "LOCAL_STACK_FILE"
PUBLISHED = {"url": "", "sha256": ""}
DOWNLOAD_MB, DISK_MB = 135, 492
STARTS_WITHIN = 40            # seconds; a cold computer's first start of WSL takes most of them
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_lock = threading.Lock()
_process: Optional[subprocess.Popen] = None
_there: Optional[bool] = None   # whether it is on this computer, once asked


class LocalStackError(RuntimeError):
    """Why it didn't work, in words for the page."""


def _wsl(*args: str, timeout: float = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["wsl.exe", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=_NO_WINDOW, env={**os.environ, "WSL_UTF8": "1"}, stdin=subprocess.DEVNULL)


def offered() -> bool:
    """Whether the app can put it on this computer: Windows, and a file to take."""
    return sys.platform == "win32" and bool((os.environ.get(FILE_ENV) or "").strip() or PUBLISHED["url"])


def windows_ready() -> bool:
    """Whether Windows' Linux is switched on: many computers have it off until somebody asks for it."""
    try:
        return _wsl("--status", timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def installed() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return NAME in _wsl("--list", "--quiet", timeout=20).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return False


def in_use() -> bool:
    """Whether the app's STACK is this one."""
    return (os.environ.get("STACK_API_URL") or "").rstrip("/") == ADDRESS


def answers() -> bool:
    try:
        requests.get(ADDRESS, timeout=3, allow_redirects=False)
        return True
    except requests.RequestException:
        return False


def view() -> dict:
    """What Settings and the first start show. Windows is asked once whether it is there: every page reads the settings."""
    global _there
    if _there is None:
        _there = (offered() or in_use()) and installed()
    return {"offered": offered(), "installed": _there, "download_mb": DOWNLOAD_MB, "disk_mb": DISK_MB}


# --- putting it there ---------------------------------------------------------------------------------------------

def _download(say: Callable[[str, float], None], folder: str) -> str:
    path, digest = os.path.join(folder, "stack.tar.gz"), hashlib.sha256()
    try:
        with requests.get(PUBLISHED["url"], stream=True, timeout=60) as reply, open(path, "wb") as f:
            reply.raise_for_status()
            whole, had = int(reply.headers.get("Content-Length") or DOWNLOAD_MB * 1_000_000), 0
            for piece in reply.iter_content(1 << 20):
                f.write(piece)
                digest.update(piece)
                had += len(piece)
                say(f"Downloading STACK: {had // 1_000_000} of {whole // 1_000_000} MB", min(0.9, 0.9 * had / whole))
    except requests.RequestException as problem:
        raise LocalStackError("The download stopped. Is this computer online? Nothing was installed: try again.") from problem
    if digest.hexdigest() != PUBLISHED["sha256"]:
        raise LocalStackError("The file that arrived isn't the one we published, so it wasn't used. Try again.")
    return path


def switch_windows_on() -> None:
    """Switch WSL on. Windows asks the person for permission itself; most computers must then be restarted once."""
    subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                    "Start-Process wsl.exe -ArgumentList '--install','--no-distribution' -Verb RunAs -Wait -WindowStyle Hidden"],
                   capture_output=True, timeout=1200, creationflags=_NO_WINDOW, stdin=subprocess.DEVNULL)
    if not windows_ready():
        raise LocalStackError("Windows' own Linux is needed, and isn't on yet. If Windows asked for permission and you gave it, "
                              "restart the computer, then press the button again. Until then the app goes on with the shared server.")


def install(home: str, say: Callable[[str, float], None] = lambda words, share: None) -> None:
    """STACK put on this computer, its disk under `home`, and started. `say(words, share done)` as it goes. LocalStackError otherwise."""
    global _there
    if not offered():
        raise LocalStackError("STACK can't be put on this computer by the app yet.")
    if not windows_ready():
        say("Windows asks for your permission", 0.02)
        switch_windows_on()
    if not installed():
        given = (os.environ.get(FILE_ENV) or "").strip()
        with tempfile.TemporaryDirectory(prefix="stacker-stack-") as folder:
            file = given or _download(say, folder)
            say("Setting STACK up", 0.92)
            disk = os.path.join(home, "stack_here")
            os.makedirs(disk, exist_ok=True)
            done = _wsl("--import", NAME, disk, file, "--version", "2", timeout=600)
        if done.returncode != 0:
            raise LocalStackError(f"Windows couldn't set STACK up: {(done.stdout + done.stderr).strip()[:300]}")
    _there = True
    say("Starting STACK", 0.97)
    start()


def remove() -> None:
    """Taken off this computer. There is nothing of the person's in it."""
    global _there
    stop()
    if installed():
        _wsl("--unregister", NAME, timeout=120)
    _there = None


# --- running it ---------------------------------------------------------------------------------------------------

def start() -> None:
    """Running and answering, when this comes back. It lives as long as the app does."""
    global _process
    with _lock:
        if answers():
            return
        if _process is None or _process.poll() is not None:
            _process = subprocess.Popen(["wsl.exe", "-d", NAME, "--", "/usr/local/bin/stack-start"], stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
        until = time.monotonic() + STARTS_WITHIN
        while time.monotonic() < until:
            if answers():
                return
            if _process.poll() is not None:
                break
            time.sleep(0.2)
    raise LocalStackError("STACK on this computer didn't start. Try again, or choose another server in Settings, STACK.")


def start_if_used() -> None:
    """At the app's start, beside everything else: nobody waits for it."""
    if in_use():
        threading.Thread(target=again, name="local-stack", daemon=True).start()


def again() -> bool:
    """It should be answering and isn't (the computer slept, WSL was shut down): started again. Whether it answers now."""
    if not in_use() or not installed():
        return False
    try:
        start()
        return True
    except (LocalStackError, OSError):
        return False


def stop() -> None:
    """When the app closes: only what this app started."""
    global _process
    with _lock:
        ours, _process = _process, None
    if ours is None:
        return
    try:
        _wsl("--terminate", NAME, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if ours.poll() is None:
        ours.terminate()
