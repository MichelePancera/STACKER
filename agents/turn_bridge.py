"""
Lets an outside process — e.g. Claude Code, playing the human's role in a
live test — answer this project's interactive "You:" prompts (Concierge,
Planner) turn by turn, without a person typing at a real keyboard.

WHY THIS EXISTS:
Michele asked Claude Code to actually run a full live pipeline session
itself, taking the human's seat in the Concierge/Planner conversations, so
the live behavior (not just offline-mocked behavior) gets exercised end to
end — see PROJECT_LOG.md, 2026-07-08 live-run entries. The interactive
loops (agents/concierge_session.py, agents/planning_session.py) call
Python's plain input(); this file replaces that one function with a
version that exchanges each turn through two small files instead of a
real terminal, so whoever is "playing the user" can watch the run's live
output and decide what to say next, the same way a person would.

HOW A TURN WORKS:
- install(turn_dir) replaces the builtin input() so that, every time the
  pipeline wants the next "You:" message, it writes AWAITING_FLAG (a plain
  marker file — "I'm waiting for you now"), then polls for NEXT_INPUT_FILE
  to exist, reads it, deletes both files, and returns the text exactly as
  if a person had typed it and pressed enter. Some prompts in this
  pipeline (e.g. planned_authoring.py's per-round pause) discard whatever
  input() returns and treat ANY reply — including a blank one, a real
  "just press enter" — as "proceed", so a blank message must be read
  exactly as reliably as a real one.
- Whoever is playing "the user" watches this run's own stdout (redirect it
  to a log file and read that, since the run typically takes minutes) and
  writes the next message as plain text to NEXT_INPUT_FILE.

WHY THE WRITE MUST BE ATOMIC:
A plain `open(NEXT_INPUT_FILE, "w")` followed by a separate write is NOT
safe here: a real run on 2026-07-18 observed the poll loop see the file
the instant it was created — before its content was flushed — read 0
bytes, delete the file, and move on. Because a blank read is legitimate
input at some prompts (see above), the reader has no way to tell "empty on
purpose" from "not finished writing yet", so that half-written file was
silently treated as a real (blank) answer and the actual message was
lost — stranding the run waiting for a turn nobody knew to resend, with no
error. The fix is on the WRITER's side: write the message to a temp file
in the same directory, then atomically rename/replace it into
NEXT_INPUT_FILE. Readers polling for NEXT_INPUT_FILE's mere existence then
never observe a partial write, because the OS only makes the final name
exist once the rename completes — e.g. from a shell:
    printf '%s' "$MESSAGE" > next_input.txt.tmp && mv next_input.txt.tmp next_input.txt
A human typing directly into a text editor and saving is in practice slow
enough, and most editors already save via their own temp-file-then-rename
under the hood, not to hit this — the race only bit because Michele had
Claude Code write turns with a fast, direct shell redirect.

Deliberately NOT wired into run_planned_experiment.py — that script keeps
behaving exactly as before, for Michele's own normal use at a real
terminal. Use run_live_test.py instead when an outside process should
drive the conversation.
"""

import builtins
import os
import sys
import time

AWAITING_FLAG_NAME = "awaiting.flag"
NEXT_INPUT_FILE_NAME = "next_input.txt"


def install(turn_dir: str) -> None:
    """
    Replace the builtin input() for the rest of this process's lifetime.
    Call this ONCE, before importing/running anything that will actually
    call input() (see run_live_test.py) — every later input() call
    anywhere in the process picks up the replacement automatically, since
    Python looks up builtins.input at call time, not at import time.
    """
    os.makedirs(turn_dir, exist_ok=True)
    awaiting_flag = os.path.join(turn_dir, AWAITING_FLAG_NAME)
    next_input_file = os.path.join(turn_dir, NEXT_INPUT_FILE_NAME)

    # Clear any leftover files from a previous, already-finished run in the
    # same turn_dir, so this run doesn't immediately "receive" a stale
    # message that was never meant for it.
    for stale_path in (awaiting_flag, next_input_file):
        if os.path.exists(stale_path):
            os.remove(stale_path)

    def bridged_input(prompt: str = "") -> str:
        sys.stdout.write(prompt)
        sys.stdout.flush()

        with open(awaiting_flag, "w", encoding="utf-8") as f:
            f.write("waiting")

        # Relies on whoever writes next_input_file doing so atomically
        # (write to a temp file, then rename into place) — see this
        # module's own docstring for why a plain existence check is only
        # safe under that contract, and is deliberately NOT guarded by a
        # "wait for non-blank content" check: a real, intentional blank
        # reply must come back exactly as fast as a non-blank one.
        while not os.path.exists(next_input_file):
            time.sleep(0.4)

        with open(next_input_file, "r", encoding="utf-8") as f:
            message = f.read()
        os.remove(next_input_file)
        if os.path.exists(awaiting_flag):
            os.remove(awaiting_flag)

        # Echo the message into this run's own output, exactly like a real
        # terminal would show what was just typed — otherwise the log
        # would show every "You:" prompt with no visible answer.
        print(message)
        sys.stdout.flush()
        return message

    builtins.input = bridged_input
