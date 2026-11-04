"""
Capture the user's side of an interactive pipeline session, so a recorded
run (see agents/replay_backend.py) has BOTH halves of the conversation saved.

WHY THIS EXISTS, SEPARATELY FROM THE MODEL CASSETTE:
agents/replay_backend.py records what the *model* said. But a pipeline sitting
is a two-sided conversation — what Concierge/Planner say next, and whether a
loop ends, depends on what the *user* typed ("approve", "start fresh", a blank
"press enter" to proceed). So a faithful recording has to capture the user's
lines too, or a later replay could never reproduce the same flow. This module
is that second half: it tees every line the user types into a sibling file
next to the model cassette.

HOW IT HOOKS input(), AND WHY THE ORDER MATTERS:
Like agents/turn_bridge.py, agents/ui_bridge.py, and
agents/settings_command.py, this works by replacing builtins.input — the one
function every "You:" prompt in this project goes through. Install it BEFORE
install_console_commands() (agents/settings_command.py), so that the /effort
etc. command layer wraps THIS, and every raw line — including a typed
"/effort author high" — is captured exactly as it will need to be re-fed on
replay. On run_live_test.py, install it AFTER agents/turn_bridge.py's install()
too, so it tees whatever the outside driver writes, the same as it tees a
human's typing: turn_bridge -> this recorder -> console commands.

Only the RECORD half lives here for now. The replay half (feeding these
captured lines back in place of a keyboard) belongs with a safe full-pipeline
replay harness, which needs the git/GitHub side effects sandboxed first — see
TODO.md's "Cheaper testing" section for why full-pipeline replay isn't a plain
re-run.
"""

import builtins
import json
import os


def inputs_path_for(cassette_path: str) -> str:
    """
    Where a cassette's captured user inputs live: a sibling file next to the
    model cassette, so the two halves of one recording travel together and are
    obviously related (my_run.json <-> my_run.inputs.json).
    """
    root, _ext = os.path.splitext(cassette_path)
    return f"{root}.inputs.json"


def install_input_recorder(inputs_path: str) -> None:
    """
    Tee every line the user types into inputs_path, rewriting the file after
    each line.

    WHY REWRITE PER LINE, not once at the end: a sitting can crash partway
    through (a model hitting max_tokens has genuinely crashed runs here) — so
    the inputs given up to that point should already be on disk, the same
    append-as-you-go reasoning as the model cassette itself (agents/replay_backend.py's
    Cassette.record) and this project's other logs.

    Returns nothing; its effect is the replaced builtins.input for the rest of
    the process. Install it once, from an entry point, BEFORE
    install_console_commands() (see this module's docstring on ordering).
    """
    original_input = builtins.input
    recorded = []
    os.makedirs(os.path.dirname(os.path.abspath(inputs_path)), exist_ok=True)

    def recording_input(prompt: str = "") -> str:
        line = original_input(prompt)
        recorded.append(line)
        with open(inputs_path, "w", encoding="utf-8") as f:
            # ensure_ascii=False keeps any math notation the user typed readable
            # in the file, matching how the model cassette and the other logs
            # are written.
            json.dump({"inputs": recorded}, f, indent=2, ensure_ascii=False)
        return line

    builtins.input = recording_input
