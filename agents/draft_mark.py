"""
The mark that an assistant is writing a draft, where every computer sees it
(team run 3, 2026-11-01; Michele's go the same night).

WHY: each person runs their own app, so each has its own work items
(agents/work.py, agents/batch.py). ana's batch was writing two drafts on her
computer; ben pressed Carry on with the AI on the same drafts on his, his app
found nothing holding them, and two Planners wrote one draft until the second
save stopped (issue #43's words). A work item can't cross computers; the
draft's pull request on GitHub is what every computer reads.

THE CONTRACT. One hidden line in the draft's pull request:
    <!-- assistant at work: <login> until <ISO time> -->
- claim(root, branch): "" when the draft is now this person's (no mark, an
  expired one, or their own), else the words naming who holds it. Writes the
  mark when it claims.
- renew(root, branch): pushes the time on, while the Planner still works
  (agents/batch.py's scheduler, every RENEW_MINUTES).
- release(root, branch): removes this person's mark once the Planner stopped.
- kept_line(root, branch): the line this process holds, for any rewrite of
  the pull request's text (agents/question_bank.py's push_and_open_pr
  overwrites it every build round).
A mark not renewed for LEASE_MINUTES (the app was closed) is no one's.

BEST EFFORT: GitHub unreachable, or a draft with no pull request yet, never
stops a start; a by-hand save on another computer doesn't set a mark. What
slips through is caught when the second save is pushed (issue #43).
"""

import datetime
import os
import re
import threading
from typing import Callable, Optional

LEASE_MINUTES = 20
RENEW_MINUTES = 10
_MARK = re.compile(r"\n*<!-- assistant at work: (\S+) until (\S+) -->")

_held: dict = {}  # (root, branch) -> the line this process wrote, while it holds the draft
_held_lock = threading.Lock()
_logins: dict = {}  # root -> this person's GitHub login, asked once


def _key(root: str, branch: str) -> tuple:
    """The same clone however its path is written (the session's and the bank's can differ in case or slashes)."""
    return os.path.normcase(os.path.abspath(root)), branch


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)


def line_for(login: str, until: datetime.datetime) -> str:
    return f"<!-- assistant at work: {login} until {until.isoformat()} -->"


def holder(body: str, now: Optional[datetime.datetime] = None) -> Optional[tuple]:
    """(login, until) of a mark still in force in a pull request's text; None for none or an expired one."""
    found = _MARK.search(body or "")
    if not found:
        return None
    try:
        until = datetime.datetime.fromisoformat(found.group(2))
    except ValueError:
        return None
    return (found.group(1), until) if until > (now or _now()) else None


def with_line(body: str, line: str) -> str:
    """The text with its mark replaced by `line` ("" removes it)."""
    bare = _MARK.sub("", body or "").rstrip()
    return f"{bare}\n\n{line}" if line else bare


def held_words(login: str, until: datetime.datetime) -> str:
    """What the person is told when someone else's assistant holds the draft."""
    return (f"{login}'s assistant is writing this draft (on their computer, until about "
            f"{until.astimezone().strftime('%H:%M')} unless it carries on). Ask {login}, or carry on when it "
            f"stops. Nothing was started.")


# --- Through GitHub ------------------------------------------------------------------------------------


def _gh(args: list, root: str) -> str:
    from agents.question_bank import _run
    return _run(["gh", *args], cwd=root)


def _me(root: str) -> str:
    if root not in _logins:
        _logins[root] = _gh(["api", "user", "--jq", ".login"], root).strip()
    return _logins[root]


def forget_login(root: str) -> None:
    """The bank answers to another account now (put on GitHub: agents/computer_banks.py)."""
    _logins.pop(root, None)


def _body(root: str, branch: str) -> str:
    import json
    return json.loads(_gh(["pr", "view", branch, "--json", "body"], root)).get("body") or ""


def _write(root: str, branch: str, body: str) -> None:
    _gh(["pr", "edit", branch, "--body", body], root)


def claim(root: str, branch: str, log: Optional[Callable[[str], None]] = None) -> str:
    """
    Take the draft for this person's assistant: "" when it is theirs now, else
    the words naming who holds it. GitHub unreachable or no pull request yet:
    "" (best effort; `log` hears why).
    """
    try:
        me, body = _me(root), _body(root, branch)
    except (RuntimeError, OSError, ValueError) as problem:
        if log:
            log(f"The draft's mark couldn't be read ({problem}); started without it.")
        return ""
    held = holder(body)
    if held and held[0].casefold() != me.casefold():
        return held_words(*held)
    line = line_for(me, _now() + datetime.timedelta(minutes=LEASE_MINUTES))
    try:
        _write(root, branch, with_line(body, line))
    except (RuntimeError, OSError, ValueError) as problem:
        if log:
            log(f"The draft's mark couldn't be written ({problem}); started without it.")
        return ""
    with _held_lock:
        _held[_key(root, branch)] = line
    return ""


def renew(root: str, branch: str) -> None:
    """Push the mark's time on, if this process still holds it; a colleague's mark there now is left alone."""
    with _held_lock:
        if _key(root, branch) not in _held:
            return
    body = _body(root, branch)
    held = holder(body)
    me = _me(root)
    if held and held[0].casefold() != me.casefold():
        release_locally(root, branch)  # taken over meanwhile: theirs now
        return
    line = line_for(me, _now() + datetime.timedelta(minutes=LEASE_MINUTES))
    _write(root, branch, with_line(body, line))
    with _held_lock:
        _held[_key(root, branch)] = line


def release(root: str, branch: str) -> None:
    """Remove this person's mark (the Planner stopped); someone else's is left alone."""
    with _held_lock:
        mine = _held.pop(_key(root, branch), None)
    if mine is None:
        return
    try:
        body = _body(root, branch)
        held = holder(body)
        if held is None or held[0].casefold() == _me(root).casefold():
            _write(root, branch, with_line(body, ""))
    except (RuntimeError, OSError, ValueError):
        pass  # merged or closed meanwhile, or GitHub away: the mark expires by itself


def release_locally(root: str, branch: str) -> None:
    with _held_lock:
        _held.pop(_key(root, branch), None)


def kept_line(root: str, branch: str) -> str:
    """The mark this process holds on the draft ("" for none), for a rewrite of the pull request's text."""
    with _held_lock:
        return _held.get(_key(root, branch), "")
