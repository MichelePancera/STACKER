"""
One request to a STACK server, which waits for its turn when the server is full, and wakes up the one on this computer.

WHY (Michele, 2026-12-31: "we want a hundred lecturers to be able to use STACKER together"). A server with every place
taken answers 429 or 503 at once. That came out as "STACK isn't answering", or as a fault of the question being checked;
it is a queue, and the answer comes if one waits. `waiting()` says how many requests are in it, for the page.
"""

import random
import threading
import time

import requests

from agents import local_stack

FULL = (429, 503)
PATIENCE = 60   # seconds in the queue, in all
_lock = threading.Lock()
_waiting = 0


def waiting() -> int:
    return _waiting


def _wait(tried: int, reply, left: float) -> None:
    global _waiting
    try:
        seconds = float(reply.headers.get("Retry-After") or 0)
    except (TypeError, ValueError, AttributeError):
        seconds = 0
    # Not all together again: each comes back at its own moment.
    seconds = min(left, seconds or min(10, 1.5 * 2 ** tried) * random.uniform(0.7, 1.3))
    with _lock:
        _waiting += 1
    try:
        time.sleep(seconds)
    finally:
        with _lock:
            _waiting -= 1


def post(url: str, patience: float = PATIENCE, **request) -> requests.Response:
    """requests.post, its answer or its exceptions; a full server is asked again until `patience` seconds have gone."""
    until, tried = time.monotonic() + patience, 0
    while True:
        try:
            reply = requests.post(url, **request)
        except requests.exceptions.ConnectionError:
            if tried or not url.startswith(local_stack.ADDRESS + "/") or not local_stack.again():
                raise
            tried += 1
            continue
        left = until - time.monotonic()
        if reply.status_code not in FULL or left <= 0:
            return reply
        _wait(tried, reply, left)
        tried += 1
