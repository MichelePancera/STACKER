"""
Claude Code hook: once a month, remind Michele that the local copy of the
STACK documentation may be out of date.

WHY THIS EXISTS (Michele, 2026-10-19):
reference/stack-docs/on-demand/ is a copy of the official STACK docs (the
doc/en/ folder of github.com/maths/moodle-qtype_stack). Nothing updates it,
by itself, so it can drift
from the STACK-API we validate against. Since 2026-12-29 the skill follow-stack
(tools/follow_stack.py) does the check and the sync; this says when it is time.
Michele asked to be reminded periodically.

HOW IT DECIDES:
- "Last sync" is the date of the last commit that touched the on-demand
  folder. `follow_stack.py --sync-docs` changes it, which resets the clock.
- It speaks up when the copy is at least REMIND_AFTER_DAYS old, and then
  stays quiet for REMIND_AFTER_DAYS, so an ignored reminder comes back next
  month instead of at every session start.
- When it last reminded is kept outside the repo, in the user's own
  ~/.claude folder, so nothing here needs ignoring in git.

Wired in as a SessionStart hook in .claude/settings.local.json (personal,
not shared with collaborators). It fails silently: a reminder must never
stop a session from starting.
"""

import datetime
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS_FOLDER = "reference/stack-docs/on-demand"
REMIND_AFTER_DAYS = 30
STATE_FILE = Path.home() / ".claude" / "stack_docs_reminder_last.txt"


def reminder_text(last_sync, last_reminded, today):
    """
    The reminder to show, or None when it's not time. Pure, so the tests can
    pass in any dates: `last_sync` and `last_reminded` are dates (the second
    may be None, never reminded), `today` is a date.
    """
    age = (today - last_sync).days
    if age < REMIND_AFTER_DAYS:
        return None
    if last_reminded is not None and (today - last_reminded).days < REMIND_AFTER_DAYS:
        return None
    return (
        f"Monthly reminder: STACK moves on. Our copy of its docs ({DOCS_FOLDER}) was last "
        f"updated {last_sync.isoformat()}, {age} days ago. The skill "
        f"follow-stack finds what is new in STACK and brings STACKER up to it; "
        f"`python tools/follow_stack.py` prints the list."
    )


def _last_sync_date():
    """Date of the last commit touching the docs folder, or None if git can't say."""
    out = subprocess.run(
        ["git", "-C", str(REPO), "log", "-1", "--format=%cs", "--", DOCS_FOLDER],
        capture_output=True, text=True, timeout=10,
    ).stdout.strip()
    return datetime.date.fromisoformat(out) if out else None


def _last_reminded_date():
    try:
        return datetime.date.fromisoformat(STATE_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def main():
    try:
        last_sync = _last_sync_date()
        if last_sync is None:
            return
        today = datetime.date.today()
        text = reminder_text(last_sync, _last_reminded_date(), today)
        if text is None:
            return
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(today.isoformat(), encoding="utf-8")
        # systemMessage is shown to Michele; additionalContext tells the
        # session, so Claude can offer to do the check.
        print(json.dumps({
            "systemMessage": text,
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": text + " Mention this to Michele once, briefly, at the start of your first reply.",
            },
        }))
    except Exception:
        pass  # never block a session start over a reminder


if __name__ == "__main__":
    main()
    sys.exit(0)
