"""
The other direction of the navigation row: from the chat to the Bank and
Question dropdowns.

WHY (Michele, 2026-09-30): "when I talk with the concierge and I select a
question bank, and I also select a question, that selection does not show
in the dropdowns. The dropdowns should be automatically updated to the
choices that we are making in the chat." Until then the row only worked
one way — a pick in a dropdown reached the agent (ui/app.py's
_selection_note and the switch), but a bank or question chosen by chatting
never reached the dropdowns. Live, he chatted his way to U15.B01, the
Concierge handed him to the Planner, and the dropdowns still named another
question — so the row and the chat disagreed about what was being worked on.

WHAT MOVES THE DROPDOWNS, read off the session's log like everything else
the page shows (no agent knows the dropdowns exist):
- the Bank: the latest bank an agent worked in — any agent tool call that
  names one (survey_bank, view_issue, start_work_on_question, ...), or a
  question record that says which bank it is from;
- the Question: the latest question an agent opened or showed — a record
  carrying a question's XML (the Concierge's preview_question, the
  Planner's opening preview, every draft, a branch resync) or a
  start_work_on_question call.
The interface's own records (a dropdown pick) and the user's messages never
count: the dropdowns already say what those say.

This module only works out the move; ui/app.py applies it to the widgets
(before they are drawn — Streamlit's rule for writing a widget's key), and
follows each log record once, so a pick the user makes afterwards is never
snapped back by an older agent step.
"""

import os
from dataclasses import dataclass
from typing import Optional

# Tool calls whose `relative_path` means "this is the question we're on now",
# not merely "I read this one" (a survey reads many; the dropdown shouldn't
# jump through each).
_QUESTION_CHOOSING_TOOLS = ("start_work_on_question",)


@dataclass(frozen=True)
class ChatMove:
    """
    Where the chat took the user in a stretch of the log. `relative_path`
    None means only a bank was named: the Question dropdown keeps its pick
    if it is in that bank already, and is cleared if the bank changed.
    """
    bank_name: str
    relative_path: Optional[str]


def _same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _bank_of(record: dict, banks: list) -> Optional[str]:
    """
    The configured bank name a record is about, or None. Concierge records
    name it (`bank_name`, or in a tool call's input); Planner records carry
    only the bank's folder (`bank_root`), matched against the configured
    banks' paths.
    """
    name = record.get("bank_name") or (record.get("tool_input") or {}).get("bank_name")
    if name:
        return name if any(bank.name == name for bank in banks) else None
    root = record.get("bank_root")
    if root:
        for bank in banks:
            if _same_path(bank.path, root):
                return bank.name
    return None


def _question_of(record: dict) -> Optional[str]:
    if "xml" in record and record.get("relative_path"):
        return record["relative_path"]
    if record.get("event") == "tool_call" and record.get("tool_name") in _QUESTION_CHOOSING_TOOLS:
        return (record.get("tool_input") or {}).get("relative_path") or None
    return None


def chat_move(new_records: list, banks: list) -> Optional[ChatMove]:
    """
    Where the chat took the user in `new_records` — the log records the
    dropdowns haven't followed yet, oldest first — or None when no agent
    named a bank in them. `banks`: the configured banks (list_known_banks()).

    ONLY NEW RECORDS, ON PURPOSE: a record is followed once. Re-reading the
    whole log each time would make every later tool call in the same bank
    (a survey, an issue read) snap the Question dropdown back to the agent's
    last question, undoing a pick the user made since.

    Within the stretch, later records win; a bank-only record keeps the
    question found earlier in the stretch if it is in the same bank, and
    drops it if the bank changed.
    """
    move = None
    for record in new_records:
        if record.get("agent") in ("interface", "user"):
            continue
        bank_name = _bank_of(record, banks)
        if bank_name is None:
            continue
        question = _question_of(record)
        if question is None and move is not None and move.bank_name == bank_name:
            question = move.relative_path
        move = ChatMove(bank_name=bank_name, relative_path=question)
    return move


def apply_move(move: ChatMove, current_bank: Optional[str], current_question: Optional[str]) -> Optional[tuple]:
    """
    The (bank, question) the dropdowns should show after `move`, or None
    when they already agree with it (nothing to write). A bank-only move
    into the bank already selected leaves the Question alone.
    """
    if move.relative_path is None:
        if move.bank_name == current_bank:
            return None
        return (move.bank_name, None)
    if (move.bank_name, move.relative_path) == (current_bank, current_question):
        return None
    return (move.bank_name, move.relative_path)
