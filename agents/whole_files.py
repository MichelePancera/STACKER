"""
A file written whole or not at all, on Windows too. os.replace() there fails with "Access is denied" while anybody has
the file open, even to read it, and pages read these files every two seconds: an analysis lost the end of a part that
way (2026-12-29). The reader is done in milliseconds, so the replacing is tried again for a moment.

Inside this program they take turns instead (2026-12-31): two writers and a reader all trying again every 20 ms kept getting in
each other's way, up to half a second a read and once past the 3 s. Trying again is for the other programs that open the file.
"""

import json
import os
import threading
import time

PATIENCE = 3.0   # seconds; past it, something really holds the file, and the error is the caller's


_TURNS = [threading.Lock() for _ in range(64)]   # a file always has the same one; two files may share it


def _turn(path: str) -> threading.Lock:
    return _TURNS[hash(os.path.normcase(os.path.abspath(path))) % len(_TURNS)]


def replace_whole(temporary: str, path: str) -> None:
    until = time.monotonic() + PATIENCE
    while True:
        try:
            with _turn(path):
                os.replace(temporary, path)
            return
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.02)


def read_whole(path: str) -> str:
    """The file's text; tried again for a moment while somebody is replacing it. FileNotFoundError at once."""
    until = time.monotonic() + PATIENCE
    while True:
        try:
            with _turn(path), open(path, encoding="utf-8") as f:
                return f.read()
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.02)


def write_json(path: str, data) -> None:
    """`data` in the file whole or not at all: another part of the same run may be reading it."""
    write_text(path, json.dumps(data, ensure_ascii=False, indent=1))


def write_text(path: str, text: str) -> None:
    """The same for a text. Its own temporary, so two writers never share one."""
    temporary = f"{path}.{os.getpid()}-{threading.get_ident()}.new"
    with open(temporary, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    replace_whole(temporary, path)


def read_json(path: str):
    return json.loads(read_whole(path))
