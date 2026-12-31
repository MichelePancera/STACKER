"""
Which questions STACK has checked, and what it made of them: the ticks in a bank's list.

Michele, 2026-12-31: "a 'checked with STACK', a green tick that little by little covers the whole bank, all the banks".
Until then a check was known only on the page that ran it. Every check now leaves its mark here: an analysis, Add to bank,
a build, and the checks the app runs by itself while nobody uses it (agents/idle_checks.py).

A MARK IS OF ONE EXACT QUESTION, by the fingerprint its review has (agents/question_review.py) with its name left out: change
anything a student sees, or a test, and the mark is gone by itself; rename it or tag it, and it stays (T38, 2026-12-31). The same question in two banks has one mark.

WHAT IT SAYS. "some": STACK took it on a few of its variants; "all": on all of them, with the usual answers tried;
"found": something is wrong, and what. It says the question works in STACK, never that it is a good question.
`deep`: the usual answers were tried on it, not only its own tests. A check that is only its own tests (Add to bank's)
never replaces what a deeper one found, and is "some" by itself, unless the same question, its tests aside, had a deep one
(a build tries everything, then its own tests are taken out of the file).

NOT IN THE BANK: a file of this computer's. A mark in the bank would be a commit for every check, and a colleague's STACK
may be another one. When the file can't be read or written there is no tick, and nothing else changes.
"""

import json
import os
import re
import sqlite3
import threading
import time
from typing import Iterable, Optional

from agents.moodle_import_defaults import make_import_safe
from agents.question_review import fingerprint

FILE_ENV = "CHECKED_MARKS_FILE"   # another place for it; "off": none
FOUND, SOME, ALL = "found", "some", "all"
_QTEST = re.compile(r"\s*<qtest>.*?</qtest>", re.S)
_NAME = re.compile(r"<name>\s*<text>.*?</text>\s*</name>", re.S)   # the question's; an input's has no <text>
_lock = threading.Lock()


def _file() -> str:
    chosen = (os.environ.get(FILE_ENV) or "").strip()
    return "" if chosen.lower() == "off" else chosen or os.path.join(os.path.expanduser("~"), ".stacker", "checked.sqlite")


def _open(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS marks (question TEXT PRIMARY KEY, core TEXT, at REAL, deep INTEGER, whole INTEGER, "
               "tried INTEGER, variants INTEGER, wrong TEXT)")
    return db


def key(xml: str) -> Optional[str]:
    """The exact question's fingerprint, as a bank stores it; None when it can't be read."""
    return fingerprint(_NAME.sub("<name><text/></name>", make_import_safe(xml)))


def variants_in(xml: str) -> int:
    """How many variants a whole check of this question tries: its deployed ones, or as many as STACK's own check makes up."""
    from agents.seed_choice import variants_of
    from agents.stack_api_client import CHECK_SEEDS
    found = variants_of(xml)
    return 1 if found is None else found or CHECK_SEEDS


def keep(xml: str, wrong: Iterable[str] = (), tried: int = 0, deep: bool = True) -> None:
    """
    One check's outcome, for this exact question. `wrong`: what STACK found, in its words; none: it passed. `tried`: on how
    many variants; 0: on all of them.
    """
    path, question = _file(), None
    if path:
        question = key(xml)
    if not question:
        return
    variants = variants_in(xml)
    tried = min(tried or variants, variants)
    core, wrong = key(_QTEST.sub("", xml)), [str(w)[:400] for w in wrong][:5]
    try:
        with _lock:
            db = _open(path)
            try:
                with db:
                    if not deep:
                        if db.execute("SELECT 1 FROM marks WHERE question = ? AND deep = 1", (question,)).fetchone():
                            return
                        last = db.execute("SELECT whole, wrong FROM marks WHERE core = ? AND deep = 1 ORDER BY at DESC LIMIT 1", (core,)).fetchone()
                        deep = last == (1, "[]")
                    elif not wrong and tried < variants:
                        # Two variants again, of a question tried on all of them before: nothing less is known of it now.
                        if db.execute("SELECT 1 FROM marks WHERE question = ? AND deep = 1 AND whole = 1 AND wrong = '[]'", (question,)).fetchone():
                            return
                    db.execute("INSERT OR REPLACE INTO marks VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                               (question, core, time.time(), int(deep), int(tried >= variants), tried, variants, json.dumps(wrong, ensure_ascii=False)))
            finally:
                db.close()
    except (sqlite3.Error, OSError):
        pass


def of(keys: Iterable[str]) -> dict:
    """{fingerprint: {"state", "tried", "variants", "at", "wrong"}} for those with a mark."""
    path, wanted = _file(), {k for k in keys if k}
    if not path or not wanted or not os.path.isfile(path):
        return {}
    try:
        with _lock:
            db = _open(path)
            try:
                rows = []
                some = sorted(wanted)
                for i in range(0, len(some), 500):
                    part = some[i:i + 500]
                    rows += db.execute(f"SELECT question, at, deep, whole, tried, variants, wrong FROM marks WHERE question IN ({','.join('?' * len(part))})", part).fetchall()
            finally:
                db.close()
        return {q: {"state": FOUND if wrong != "[]" else ALL if deep and whole else SOME, "tried": tried, "variants": variants,
                    "at": at, "wrong": json.loads(wrong)} for q, at, deep, whole, tried, variants, wrong in rows}
    except (sqlite3.Error, OSError, ValueError):
        return {}


def from_analysis(xml: str, record: dict, tried: int = 0) -> None:
    """An analysis's record of a question (agents/bank_analysis.py's check_sorted), as a mark. Its remarks (level 1) aren't faults."""
    if record.get("level", -1) < 0:
        return   # STACK didn't answer: nothing is known
    keep(xml, record["failed"] or ["It doesn't work."] if record["level"] >= 2 else (), tried)
