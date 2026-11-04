"""
The list of question banks Concierge can read from or write to — plural,
distinct from agents/question_bank.py's own singular "one bank's git
operations" module. That module already takes an explicit `bank_root`
everywhere it needs one (see its own `_resolve_bank_root()`) — this file
only adds the "which one, by name" layer on top of it.

WHY THIS EXISTS SEPARATELY FROM .env's QUESTION_BANK_ROOT, NOT INSTEAD OF IT:
QUESTION_BANK_ROOT is `_resolve_bank_root()`'s own safety-net default for
when no bank_root is given at all — tests/conftest.py's `no_real_question_bank`
fixture deliberately points it at an empty sandbox dir specifically so a
test that forgets to pass an explicit bank_root fails harmlessly instead of
touching the real bank (see tests/test_safety_rails.py). That property is
still worth keeping exactly as it is. What changed (2026-07-19, Michele now
has two real banks — test-stack-questions and linear-algebra-stack-test) is
that real orchestration code (agents/concierge.py, agents/planned_authoring.py)
can no longer lean on "the" single bank at all — every real session now has
to resolve an explicit bank_root from a name the user actually chose, never
fall through to an implicit default. This file is what makes that choice
possible; it doesn't touch QUESTION_BANK_ROOT or _resolve_bank_root().

CONFIG FILE, NOT .env: unlike every other environment-specific value in this
project (see CLAUDE.md), a list of (name, path) pairs doesn't fit a single
.env line. question_banks.json, gitignored like .env (every path in it is
local and machine-specific), sits alongside it in the project root instead.

BACKWARD COMPATIBLE WITH A SINGLE-BANK SETUP: if question_banks.json
doesn't exist, list_known_banks() falls back to one bank built from
QUESTION_BANK_ROOT — README's original single-bank setup keeps working
untouched; question_banks.json is only needed once there's more than one.
"""

import json
import os
from dataclasses import dataclass

from dotenv import load_dotenv


# The bank layouts this project knows how to read/write. "native" is the
# original folder-per-question convention (agents/question_bank.py) and
# stays the default so an entry that doesn't mention "layout" at all —
# every bank configured before this field existed — keeps behaving exactly
# as it always has. "gitsync" is a bank whose files are already managed by
# Moodle's qbank_gitsync plugin (a single flat .xml per question under
# top/, plus gitsync's own category-marker and manifest files this project
# must never mistake for question content).
_KNOWN_BANK_LAYOUTS = {"native", "gitsync"}


@dataclass
class BankInfo:
    """One entry from question_banks.json (or the QUESTION_BANK_ROOT fallback) — a human-facing name, its local clone path, and which file layout it uses (see _KNOWN_BANK_LAYOUTS)."""
    name: str
    path: str
    layout: str = "native"


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _config_path() -> str:
    return os.path.join(_project_root(), "question_banks.json")


def list_known_banks() -> list:
    """
    Every question bank Concierge can read from or write to, in the order
    listed in question_banks.json. Raises a clear, actionable RuntimeError
    if nothing is configured at all, rather than returning an empty list
    silently — an empty list here means Concierge has NO bank to offer the
    user, which should fail loud, not quietly do nothing.

    Falls back to a single bank built from QUESTION_BANK_ROOT (its folder
    name as the bank's own name, since none was ever configured for it) if
    question_banks.json doesn't exist at all — see this module's own
    docstring for why that fallback exists.
    """
    config_path = _config_path()
    if not os.path.exists(config_path):
        load_dotenv(os.path.join(_project_root(), ".env"))
        root = os.environ.get("QUESTION_BANK_ROOT")
        if not root:
            raise RuntimeError(
                f"No question_banks.json at '{config_path}', and QUESTION_BANK_ROOT isn't set in "
                f".env either — configure at least one question bank before Concierge can do anything. "
                f"See question_banks.json.example."
            )
        return [BankInfo(name=os.path.basename(os.path.normpath(root)), path=root)]

    with open(config_path, "r", encoding="utf-8") as f:
        try:
            raw = json.load(f)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"'{config_path}' isn't valid JSON: {e}")

    if not isinstance(raw, list) or not raw:
        raise RuntimeError(f"'{config_path}' must be a non-empty JSON list of {{\"name\": ..., \"path\": ...}} entries.")

    banks = []
    for entry in raw:
        if not isinstance(entry, dict) or "name" not in entry or "path" not in entry:
            raise RuntimeError(f"Every entry in '{config_path}' needs \"name\" and \"path\" — got {entry!r}.")
        layout = entry.get("layout", "native")
        if layout not in _KNOWN_BANK_LAYOUTS:
            known = ", ".join(sorted(_KNOWN_BANK_LAYOUTS))
            raise RuntimeError(
                f"'{config_path}' entry {entry['name']!r} has an unknown \"layout\": {layout!r}. "
                f"Known layouts: {known}."
            )
        banks.append(BankInfo(name=entry["name"], path=entry["path"], layout=layout))
    return banks


_layouts_checked = set()  # (path, layout) pairs already checked in this process


def _check_layout_once(bank: BankInfo) -> None:
    """
    Refuse a bank whose "layout" in question_banks.json is plainly wrong: its
    clone lacks that layout's folder but has another layout's (a gitsync
    bank's `top/` tagged native). Without this, a mislabelled bank only
    showed up late, as an empty list of questions (TODO 2026-09-15).

    Only that clear case: a new bank with no folder yet, or a clone not
    there at all, is left to the code that reads it. Once per bank per
    process, since resolve_bank runs on every bank tool call.
    """
    key = (bank.path, bank.layout)
    if key in _layouts_checked or not os.path.isdir(bank.path):
        return
    from agents.question_bank import verify_bank_layout  # imported here: question_bank is heavy
    try:
        verify_bank_layout(bank.path, bank.layout)
    except ValueError as missing:
        for other in sorted(_KNOWN_BANK_LAYOUTS - {bank.layout}):
            try:
                verify_bank_layout(bank.path, other)
            except ValueError:
                continue
            raise ValueError(f"{missing} It has the folder of a '{other}' bank instead: is its layout '{other}'?")
    _layouts_checked.add(key)


def resolve_bank(name: str) -> BankInfo:
    """
    The full entry for a bank, by name — case-insensitive and trimmed,
    since Concierge (or the user, quoted back by Concierge) won't always
    match a configured name's exact capitalization. Raises ValueError
    naming every real option if `name` doesn't match any known bank,
    rather than guessing or silently picking one — the same "verify
    before acting on an agent's own structured decision" pattern
    agents/planned_authoring.py already follows for a save path or a resume
    branch (see _validate_save_path, question_file_exists) — a malformed or
    hallucinated bank name must never reach a real git operation.

    Returns the whole BankInfo (path AND layout) — see resolve_bank_path()
    below for callers that only ever needed the path, from before a bank
    carried a layout at all.
    """
    banks = list_known_banks()
    normalized = name.strip().lower()
    for bank in banks:
        if bank.name.strip().lower() == normalized:
            _check_layout_once(bank)
            return bank
    known = ", ".join(b.name for b in banks)
    raise ValueError(f"'{name}' isn't a known question bank. Known banks: {known}.")


def resolve_bank_path(name: str) -> str:
    """The local clone path for a bank, by name — see resolve_bank() for the full entry, including its layout."""
    return resolve_bank(name).path


def save_known_banks(banks: list) -> None:
    """
    Write `banks` (BankInfo entries, in order) as question_banks.json: what
    the desktop app's Settings and first run do when a bank is added or
    removed (webapp/server/settings.py). Written to a temporary file first
    and then moved into place, so a crash halfway never leaves a broken list.
    An empty list removes the file (list_known_banks then reports "no bank
    configured", which is what the first run looks for).
    """
    config_path = _config_path()
    if not banks:
        if os.path.exists(config_path):
            os.remove(config_path)
        return
    entries = [{"name": b.name, "path": b.path, **({"layout": b.layout} if b.layout != "native" else {})} for b in banks]
    os.makedirs(os.path.dirname(config_path) or ".", exist_ok=True)
    temporary = config_path + ".new"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)
    os.replace(temporary, config_path)
