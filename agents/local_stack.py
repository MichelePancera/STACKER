"""
STACK on the person's own computer, put there by the app: no Docker, no account, nothing to configure.

Michele, 2026-12-31, after a check of 47 minutes on the shared server, and a hundred lecturers in mind: "with the
installation we could give two options: complete, saying how much it weighs, with a local way to do all the
deterministic checks without leaning on external servers; or without a server, leaning on external ones, which have limits".

WHAT IT IS ON WINDOWS. One small Linux with STACK's own API and Maxima (stack-local/, built by us from STACK's and goemaxima's
images: 135 MB to download, 492 MB on disk), which Windows runs by itself: WSL, part of Windows 10 and 11. Measured that
day against the same STACK in Docker: 28 questions of 28 the same answers, 7.5 s and 6.9 s; from off to a drawn question
1.6 s; brought in, 3.4 s. Nothing of the person's is in it, so taking it away loses nothing.

ON A MAC with Apple's chip there is no Linux in between: Maxima, PHP and gnuplot built as the Mac's own programs, with
STACK's API, in one folder (HOME) that needs nothing else on the computer (stack-local/mac/). Always that folder, since
Maxima and STACK write their own address in what they save. Other ways looked at that day: a Linux in Apple's Virtualization
framework (slower to start, 1 GB of memory, one more program to keep up to date), Docker (an account and 2 GB). A Mac with
Intel's chip, or Linux: "My own STACK server", with STACK's API in Docker.

The same guarantee on both: the answers of the STACK in Docker, question by question (tools/same_answers.py).

THE FILE. `FILE_ENV` names one already on this computer (how we try it); else PUBLISHED's address, whose sha256 must
match. Until one is published the app doesn't offer it (`offered()`).

ITS ADDRESS is 127.0.0.1, never "localhost": Windows tries the other localhost first and loses 2 seconds a request.
"""

import functools
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from typing import Callable, Optional

import requests

NAME = "stacker-stack"        # the Linux's name in WSL: the only one this file ever starts, stops or removes
ADDRESS = "http://127.0.0.1:3190"
FILE_ENV = "LOCAL_STACK_FILE"
HOME = "/Users/Shared/STACKER/stack"   # on a Mac: `root` in stack-local/mac/build.sh
PUBLISHED = {"win32": {"url": "", "sha256": "", "download_mb": 136, "disk_mb": 492},
             "darwin": {"url": "", "sha256": "", "download_mb": 42, "disk_mb": 140}}
OLDEST_MACOS = 13             # MACOSX_DEPLOYMENT_TARGET in stack-local/mac/build.sh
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


@functools.lru_cache(maxsize=1)
def _apple_chip() -> bool:
    """Asked of macOS, not of Python: the app made for Intel's chip runs on Apple's too, and says "x86_64" there."""
    try:
        return subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.arm64"], capture_output=True, text=True, timeout=5,
                              stdin=subprocess.DEVNULL).stdout.strip() == "1"
    except (OSError, subprocess.TimeoutExpired):
        return False


def _on_a_mac() -> bool:
    return sys.platform == "darwin"


def _ours() -> dict:
    """The file for this computer; {} when there is none for one like it."""
    if _on_a_mac() and not (_apple_chip() and int((platform.mac_ver()[0] or "0").split(".")[0]) >= OLDEST_MACOS):
        return {}
    return PUBLISHED.get(sys.platform, {})


def offered() -> bool:
    """Whether the app can put it on this computer: one of ours, and a file to take."""
    return bool(_ours()) and bool((os.environ.get(FILE_ENV) or "").strip() or _ours()["url"])


def windows_ready() -> bool:
    """Whether Windows' Linux is switched on: many computers have it off until somebody asks for it."""
    try:
        return _wsl("--status", timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def installed() -> bool:
    if _on_a_mac():
        return os.path.isfile(os.path.join(HOME, "bin", "stack-start"))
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
    return {"offered": offered(), "installed": _there, "download_mb": _ours().get("download_mb", 0), "disk_mb": _ours().get("disk_mb", 0)}


# --- putting it there ---------------------------------------------------------------------------------------------

def _download(say: Callable[[str, float], None], folder: str) -> str:
    path, digest = os.path.join(folder, "stack.tar.gz"), hashlib.sha256()
    try:
        with requests.get(_ours()["url"], stream=True, timeout=60) as reply, open(path, "wb") as f:
            reply.raise_for_status()
            whole, had = int(reply.headers.get("Content-Length") or _ours()["download_mb"] * 1_000_000), 0
            for piece in reply.iter_content(1 << 20):
                f.write(piece)
                digest.update(piece)
                had += len(piece)
                say(f"Downloading STACK: {had // 1_000_000} of {whole // 1_000_000} MB", min(0.9, 0.9 * had / whole))
    except requests.RequestException as problem:
        raise LocalStackError("The download stopped. Is this computer online? Nothing was installed: try again.") from problem
    if digest.hexdigest() != _ours()["sha256"]:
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


def _put_on_windows(file: str, home: str) -> None:
    disk = os.path.join(home, "stack_here")
    os.makedirs(disk, exist_ok=True)
    done = _wsl("--import", NAME, disk, file, "--version", "2", timeout=600)
    if done.returncode != 0:
        raise LocalStackError(f"Windows couldn't set STACK up: {(done.stdout + done.stderr).strip()[:300]}")


def _put_on_a_mac(file: str) -> None:
    """Unpacked beside its place, then moved there in one go: a full disk or a closed app leaves no half of it."""
    around = os.path.dirname(HOME)
    try:
        os.makedirs(around, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".new-", dir=around) as folder:
            with tarfile.open(file) as packed:
                packed.extractall(folder, filter="data")
            shutil.rmtree(HOME, ignore_errors=True)
            os.rename(os.path.join(folder, "stack"), HOME)
    except (OSError, tarfile.TarError) as problem:
        raise LocalStackError(f"STACK couldn't be written on this Mac: {str(problem)[:300]}") from problem


def install(home: str, say: Callable[[str, float], None] = lambda words, share: None) -> None:
    """STACK put on this computer, and started; on Windows its disk is under `home`. `say(words, share done)` as it goes. LocalStackError otherwise."""
    global _there
    if not offered():
        raise LocalStackError("STACK can't be put on this computer by the app yet.")
    if not _on_a_mac() and not windows_ready():
        say("Windows asks for your permission", 0.02)
        switch_windows_on()
    if not installed():
        given = (os.environ.get(FILE_ENV) or "").strip()
        with tempfile.TemporaryDirectory(prefix="stacker-stack-") as folder:
            file = given or _download(say, folder)
            say("Setting STACK up", 0.92)
            _put_on_a_mac(file) if _on_a_mac() else _put_on_windows(file, home)
    _there = True
    say("Starting STACK", 0.97)
    start()


def remove() -> None:
    """Taken off this computer. There is nothing of the person's in it."""
    global _there
    stop()
    if installed():
        shutil.rmtree(HOME, ignore_errors=True) if _on_a_mac() else _wsl("--unregister", NAME, timeout=120)
    _there = None


# --- running it ---------------------------------------------------------------------------------------------------

def start() -> None:
    """Running and answering, when this comes back. It lives as long as the app does."""
    global _process
    with _lock:
        if answers():
            return
        if _process is None or _process.poll() is not None:
            command = [os.path.join(HOME, "bin", "stack-start")] if _on_a_mac() else ["wsl.exe", "-d", NAME, "--", "/usr/local/bin/stack-start"]
            _process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=_NO_WINDOW)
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
    if not _on_a_mac():
        try:
            _wsl("--terminate", NAME, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if ours.poll() is None:
        ours.terminate()   # on a Mac stack-start then ends its PHP
        try:
            ours.wait(5)
        except subprocess.TimeoutExpired:
            pass


def main() -> int:
    """
    For who works in this repo with no app and no Docker (Analyze from Claude Code, on a Mac above all):
        python -m agents.local_stack            puts STACK on this computer, and says what to write in .env
        python -m agents.local_stack remove     takes it away
    """
    if sys.argv[1:] == ["remove"]:
        remove()
        print("STACK was taken off this computer.")
        return 0
    said = []

    def say(words: str, _share: float) -> None:
        if words.split(":")[0] not in said:   # not a line for each megabyte
            said.append(words.split(":")[0])
            print(words, flush=True)
    try:
        install(os.path.join(os.path.expanduser("~"), ".stacker"), say)
    except LocalStackError as problem:
        print(problem)
        return 1
    stop()
    print(f"Done. Write this line in .env; STACK then starts by itself when something is checked:\nSTACK_API_URL={ADDRESS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
