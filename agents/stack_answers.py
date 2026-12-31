"""
What STACK answered about one variant of one question, kept on this computer, so that it is never asked twice.

Michele, 2026-12-31, after an analysis of 47 minutes on a shared server: "avoid useless rechecks". An analysis tries three
variants, then ten, then all if asked, and each time began again from the first; analysed again, a bank nobody had touched
cost the same wait. STACK's answer to a question with one variant and its tests is always the same (compared, that day), so
the whole request is the key: one character different, in the question or in a test, and STACK is asked.
A drawn question (/render) is kept too, when its one variant is named in it (else STACK picks) and it has no picture (those live on the server for a while).

NOT KEPT: an answer with a message in it. That is where STACK says a calculation ran out of time, which may go well later.
KEPT FOR a week: a server may move to a new STACK, whose answers can differ. Another server's answers are its own.
A cache and nothing else: when its file can't be read or written, STACK is asked, and nobody is told.
"""

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import zlib
from typing import Optional

FILE_ENV = "STACK_ANSWERS_FILE"   # another place for it; "off": none
KEPT_FOR = 7 * 24 * 3600
MOST = 60_000                     # about 50 MB
_lock = threading.Lock()


def _file() -> str:
    chosen = (os.environ.get(FILE_ENV) or "").strip()
    return "" if chosen.lower() == "off" else chosen or os.path.join(os.path.expanduser("~"), ".stacker", "stack_answers.sqlite")


def _open(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS answers (asked TEXT PRIMARY KEY, at REAL, answer BLOB)")
    return db


def _key(server: str, question: str) -> str:
    return hashlib.sha256(f"{server}\n{question}".encode("utf-8")).hexdigest()


def known(server: str, question: str) -> Optional[dict]:
    """STACK's answer to this very request, or None."""
    path = _file()
    if not path or not os.path.isfile(path):
        return None
    try:
        with _lock:
            db = _open(path)
            try:
                row = db.execute("SELECT answer FROM answers WHERE asked = ? AND at > ?", (_key(server, question), time.time() - KEPT_FOR)).fetchone()
            finally:
                db.close()
        return json.loads(zlib.decompress(row[0])) if row else None
    except (sqlite3.Error, OSError, ValueError, zlib.error):
        return None


def one_variant(question: str) -> bool:
    return question.count("<deployedseed>") == 1


def _drawn_whole(answer: dict) -> bool:
    """A /render worth keeping: drawn, no picture left on the server, and nothing in it that may go better next time."""
    return bool(answer.get("questionrender")) and not answer.get("questionassets") and not re.search(r"error|failed|timed? ?out", json.dumps(answer), re.I)


def _whole(answer: dict) -> bool:
    if "questionrender" in answer:
        return _drawn_whole(answer)
    results = answer.get("results")
    return (isinstance(results, dict) and bool(results) and not answer.get("isupgradeerror") and not answer.get("messages")
            and all(isinstance(r, dict) and r.get("outcomes") and not r.get("messages") for r in results.values()))


def keep(server: str, question: str, answer: Optional[dict]) -> None:
    path = _file()
    if not path or not answer or not _whole(answer):
        return
    try:
        with _lock:
            db = _open(path)
            try:
                with db:
                    db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?)", (_key(server, question), time.time(), zlib.compress(json.dumps(answer).encode("utf-8"))))
                    if db.execute("SELECT COUNT(*) FROM answers").fetchone()[0] > MOST:
                        db.execute("DELETE FROM answers WHERE asked IN (SELECT asked FROM answers ORDER BY at LIMIT ?)", (MOST // 10,))
            finally:
                db.close()
    except (sqlite3.Error, OSError, ValueError):
        pass
