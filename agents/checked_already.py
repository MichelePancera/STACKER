"""
Questions STACK has just checked and passed, so the same question isn't checked twice.

Michele, 2026-12-31: a question said "STACK accepts it", and Add to bank had STACK check it again: "it looks like a useless
second check". It was one, when nothing had changed since the build's last check. Add to bank now asks here first; a
question that differs by one character, or that this server never saw pass, is checked as before. And the check runs while
the person is still reading the question ("why doesn't it happen before, in the background?"): the pages ask for it, and an
Add to bank pressed meanwhile waits for that one (once) and starts no second.

Kept in memory, for this server's life and at most KEPT_FOR; compared as the bank stores it (import-safe).
"""
import hashlib
import os
import threading
import time
import weakref
from collections import OrderedDict
from typing import Callable

from agents.moodle_import_defaults import make_import_safe

KEPT_FOR = 2 * 3600
_MOST = 200
_lock = threading.Lock()
_passed: "OrderedDict[str, tuple]" = OrderedDict()


class _Turn:
    """One question being checked now: the next who asks for the same one waits here."""

    def __init__(self):
        self.lock = threading.Lock()


_turns: "weakref.WeakValueDictionary[str, _Turn]" = weakref.WeakValueDictionary()


def _key(xml: str) -> str:
    text = make_import_safe(xml.replace("\r\n", "\n")).strip()
    return hashlib.sha256(f"{os.environ.get('STACK_API_URL', '')}\n{text}".encode("utf-8")).hexdigest()


def remember(xml: str, result) -> None:
    """A check's result: kept when it passed."""
    if not getattr(result, "passed", False) or getattr(result, "connection_error", None):
        return
    with _lock:
        _passed[_key(xml)] = (time.time(), result)
        while len(_passed) > _MOST:
            _passed.popitem(last=False)


def passed(xml: str):
    """The result this very question passed with, or None."""
    with _lock:
        when, result = _passed.get(_key(xml), (0.0, None))
    return result if result is not None and time.time() - when < KEPT_FOR else None


def once(xml: str, check: Callable):
    """The result this question passed with; else check()'s, run once however many ask for it at the same moment."""
    with _lock:
        turn = _turns.setdefault(_key(xml), _Turn())
    with turn.lock:
        known = passed(xml)
        if known is None:
            known = check()
            remember(xml, known)
        return known


def forget() -> None:
    with _lock:
        _passed.clear()
