"""
Community or private: whether a question of a person's bank is shared with the open bank (Michele, 2026-11-29;
PROJECT_LOG.md of that day).

WHAT IT MEANS. A **Community question** goes to the open bank (agents/open_bank.py), its question and its
description, so everyone's search can find it. A **Private question** stays in the person's bank. Every question
is private until someone who works on the bank says otherwise: nothing goes to the open bank unless the person
agrees, and their Community choice is that agreement for that question (CLAUDE.md, the open bank).

WHERE THE CHOICE IS KEPT. In the bank, beside the question, so the colleagues who share the bank see it: a small
file per Community question, `sharing/<the question's path>.json` at the bank's root (the path it has under its
layout's folder, as agents/question_review.py's marks are kept). No file means Private. One file per question,
not a line in its `<name>_logs.md`: the log is appended to on every draft, so a line added on main while a draft
of the question is open would make that draft's Add to bank conflict; and not one file for the whole bank, where
two choices made one after the other would collide too. It moves with its question and goes when it goes
(agents/bank_admin.py). The file is written straight to main, as the person, as a review mark or the bank's
settings are: one commit for one decision.

    {"sharing": "community", "when": "2026-11-29T10:00:00Z"}

WHEN IT IS ASKED. At Add to bank, each time, Private picked, until the bank has a default (bank_settings.json's
`sharing`, agents/bank_settings.py: "ask", "private" or "community"); and later on the question's page, where it
can be changed. The web page asks and then calls set_sharing() once the question is in the bank: the Add to bank
routes are left as they are, and a question whose choice never arrives (the page closed in between) stays
private, the safe side.

WHAT COMMUNITY DOES. The bank's current version of the question is prepared as a contribution to the open bank
(agents/open_bank_contributions.py): import-safe XML, its description, a fresh log; and sent, in the background.
Private takes a waiting contribution out of the queue; one already sent stays in the open bank (said on the page).

NOT EVERY QUESTION CAN BE. One whose log says it was started from a community bank's question (agents/plan_origin.py)
stays private: those state no licence, and the open bank's is CC BY-SA (PROJECT_LOG.md of 2026-11-27 and 12-01).
"""

import json
from datetime import datetime, timezone
from typing import Optional

from agents import bank_settings, open_bank_contributions, plan_origin, question_bank

SHARING_FOLDER = "sharing"
COMMUNITY, PRIVATE = "community", "private"
CHOICES = (PRIVATE, COMMUNITY)
# The bank's default at Add to bank (bank_settings.json's `sharing`): ask each time, or one of CHOICES.
ASK = "ask"
DEFAULTS = (ASK, PRIVATE, COMMUNITY)


def mark_path(question_path: str) -> str:
    """Where a Community question's mark is, from the bank's root: sharing/<its path>.json."""
    return f"{SHARING_FOLDER}/{question_path.strip('/')}.json"


def mark_text(when: Optional[str] = None) -> str:
    when = when or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return json.dumps({"sharing": COMMUNITY, "when": when}, indent=1) + "\n"


def read_mark(text: Optional[str]) -> str:
    """COMMUNITY for a mark that says so, else PRIVATE (no mark, or one that can't be read: never shared by mistake)."""
    try:
        data = json.loads(text or "")
    except ValueError:
        return PRIVATE
    return COMMUNITY if isinstance(data, dict) and data.get("sharing") == COMMUNITY else PRIVATE


def read_sharing(relative_path: str, bank_root: str, fetch: bool = False) -> str:
    """The question's choice as on the bank's main: COMMUNITY or PRIVATE."""
    try:
        return read_mark(question_bank.read_repo_file(mark_path(relative_path), bank_root=bank_root, fetch=fetch))
    except ValueError:
        return PRIVATE   # no mark: private


def bank_default(bank_root: str) -> str:
    """What Add to bank does in this bank: ASK (each time, Private picked), PRIVATE or COMMUNITY."""
    return bank_settings.settings_for(bank_root).get("sharing", ASK)


def view(bank_name: str, relative_path: str, bank_root: str, fetch: bool = False) -> dict:
    """
    What the question's page shows: `sharing` (COMMUNITY or PRIVATE), the bank's `default`, and the
    `contribution` waiting on this computer (agents/open_bank_contributions.py's view), None when there is none.
    """
    sharing = read_sharing(relative_path, bank_root, fetch=fetch)
    waiting = open_bank_contributions.find(bank_name, relative_path)
    return {"sharing": sharing, "default": bank_default(bank_root),
            "contribution": open_bank_contributions.view_of(waiting) if waiting else None}


def not_shareable(relative_path: str, bank_root: str, layout: str = "native") -> str:
    """Why this question can't be a community question, in words; "" when it can."""
    log = question_bank.read_question_metadata(relative_path, bank_root=bank_root, layout=layout)
    for record in plan_origin._RECORD.findall(log or ""):
        origin = plan_origin.read_origin(f"```json\n{record}\n```")
        if origin and origin.community:
            return ("This question was started from one in a community bank, whose licence isn't stated, so it "
                    "can't go to the open bank. It stays private. Nothing was sent.")
    return ""


def set_sharing(bank_name: str, relative_path: str, choice: str, bank_root: str, layout: str = "native") -> dict:
    """
    Make the question COMMUNITY or PRIVATE: its mark written to (or taken off) the bank's main, in one commit as
    the person, and its contribution queued (or taken out of the queue). COMMUNITY again on a Community question
    queues its current version afresh (a new version was added). ValueError for an unknown choice or a question
    that isn't on main; RuntimeError when git fails (no connection, no right to write). Returns view().
    """
    if choice not in CHOICES:
        raise ValueError(f"A question is {' or '.join(CHOICES)}.")
    question_bank.fetch_bank(bank_root=bank_root)
    # Read first: a question that isn't in the bank has nothing to share (ValueError says so).
    try:
        xml = question_bank.read_question_file(relative_path, bank_root=bank_root, layout=layout)
    except ValueError:
        raise ValueError("This question isn't in the bank yet, so it can't be shared or made private. "
                         "Nothing was changed.") from None
    current = read_sharing(relative_path, bank_root)
    if choice == COMMUNITY:
        reason = not_shareable(relative_path, bank_root, layout)
        if reason:
            open_bank_contributions.withdraw(bank_name, relative_path)
            raise ValueError(reason)
        if current != COMMUNITY:
            question_bank.write_repo_files_bytes({mark_path(relative_path): mark_text().encode("utf-8")},
                                                 f"Community question: {relative_path}", bank_root=bank_root)
        description = question_bank.read_question_plan(relative_path, bank_root=bank_root, layout=layout)
        open_bank_contributions.prepare(bank_name, relative_path, xml, description, quality=_quality(bank_name, relative_path))
        open_bank_contributions.send_in_background(bank_name, relative_path)
    else:
        if current == COMMUNITY:
            question_bank.delete_repo_paths([mark_path(relative_path)], f"Private question: {relative_path}",
                                            bank_root=bank_root)
        open_bank_contributions.withdraw(bank_name, relative_path)
    return view(bank_name, relative_path, bank_root)


def send_again(bank_name: str, relative_path: str, bank_root: str, layout: str = "native") -> dict:
    """
    Send Again: the bank's main read first, so a question made private since (here, on another computer, by a
    colleague) isn't sent, and its current version prepared afresh; then sent, in the background. ValueError when it
    isn't a community question any more. Returns view().
    """
    question_bank.fetch_bank(bank_root=bank_root)
    if read_sharing(relative_path, bank_root) != COMMUNITY:
        open_bank_contributions.withdraw(bank_name, relative_path)
        raise ValueError("It isn't a community question any more, so it wasn't sent. Nothing was changed.")
    reason = not_shareable(relative_path, bank_root, layout)
    if reason:
        open_bank_contributions.withdraw(bank_name, relative_path)
        raise ValueError(reason)
    xml = question_bank.read_question_file(relative_path, bank_root=bank_root, layout=layout)
    description = question_bank.read_question_plan(relative_path, bank_root=bank_root, layout=layout)
    open_bank_contributions.prepare(bank_name, relative_path, xml, description, quality=_quality(bank_name, relative_path))
    open_bank_contributions.send_in_background(bank_name, relative_path)
    return view(bank_name, relative_path, bank_root)


def _quality(bank_name: str, relative_path: str) -> dict:
    """The question's rough score, as its bank's description gives it ({"score", "reason", "problems"}), {} when it
    has none: a contribution carries it into the open bank (Michele, 2026-11-30: "with a score")."""
    from agents.plan_library import own_question_quality
    try:
        return own_question_quality(bank_name, relative_path)
    except Exception:   # noqa: BLE001 -- a score unread is a score unknown, never a reason not to share
        return {}
