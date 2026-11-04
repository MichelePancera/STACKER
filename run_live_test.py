"""
Same full pipeline as run_planned_experiment.py (Concierge -> Planner ->
Retriever/Author/STACK-API build loop -> Planner review -> merge/abandon ->
back to the Concierge), but for when an outside process — e.g. Claude Code,
playing "the user" — is driving the conversation instead of a person at this
terminal.

NOTE FOR WHOEVER IS DRIVING: this does not end on its own once a question is
finished — the user lands back at the Concierge and it waits for input, so a
driver that never says it's done will wait forever. See
.claude/commands/live-test.md's own role script.

WHY THIS IS A SEPARATE SCRIPT, NOT A FLAG ON run_planned_experiment.py:
Michele asked Claude Code to run a real, live pipeline session itself, to
exercise the Concierge/Planner conversations' actual live behavior (not
just their offline-mocked behavior) — see PROJECT_LOG.md, 2026-07-08
live-run entries. He then asked to keep this capability rather than treat
it as a one-off. run_planned_experiment.py stays exactly as it was, for
Michele's own normal use; this script only differs in HOW the "You:"
prompts get answered (see agents/turn_bridge.py) — everything else,
including the backends and the save/report logic, is shared.

HOW TO DRIVE THIS (whether you're Claude Code or a person scripting it):
1. Run this script with its own stdout redirected to a log file (it can
   take several minutes end to end) — e.g.
     python run_live_test.py > live_test_turns/run_output.log 2>&1
2. Read that log file. Whenever the pipeline is waiting for the next
   "You:" message, live_test_turns/awaiting.flag exists.
3. Write the next message, as plain text, to
   live_test_turns/next_input.txt — the run picks it up within a fraction
   of a second and continues.
4. Repeat from step 2 until the log shows "Pipeline finished".

live_test_turns/ (gitignored) holds only this runtime handoff state —
safe to delete between runs.

RUNNING TWO LIVE TESTS AT ONCE:
Two runs launched from this same checkout would otherwise both read/write
live_test_turns/awaiting.flag and next_input.txt, stepping on each other's
turns. Set LIVE_TEST_TURN_DIR to give a second (or third...) run its own
folder instead, e.g.:
    LIVE_TEST_TURN_DIR=live_test_turns_2 python run_live_test.py > live_test_turns_2/run_output.log 2>&1
Nothing else needs to change to run concurrently — the question bank
(agents/question_bank.py) already gives each session its own git worktree,
and STACK-API already queues concurrent checks (see stack-api/docker-
compose.yml's GOEMAXIMA_QUEUE_LEN).
"""

import os

from agents.turn_bridge import install

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
TURN_DIR = os.path.join(PROJECT_ROOT, os.environ.get("LIVE_TEST_TURN_DIR", "live_test_turns"))

# Must happen before agents.planned_authoring (or anything it imports) is
# even imported below — see agents/turn_bridge.py's install() docstring for
# why the order of THIS line relative to the import doesn't actually
# matter (input() is looked up at call time), but doing it first keeps the
# script's own intent obvious to read top-to-bottom.
install(TURN_DIR)

import argparse

from agents.input_capture import inputs_path_for, install_input_recorder
from agents.pipeline_runner import make_pipeline_backends, run_and_report
from agents.settings_command import install_console_commands


def main():
    parser = argparse.ArgumentParser(
        description="Full pipeline driven by an outside process (see this file's docstring). "
                    "Optionally record the whole sitting to a cassette for later free replay.",
    )
    parser.add_argument(
        "--record", metavar="CASSETTE",
        help="Save every model response (to CASSETTE) and every driven input (to a sibling "
             ".inputs.json) as this real, billed sitting runs — the cheapest way to capture a "
             "real cassette, since it piggybacks on a live-test you were doing anyway.",
    )
    args = parser.parse_args()

    # When recording, tee the driven inputs too. Installed AFTER
    # turn_bridge.install() above and BEFORE install_console_commands() below,
    # so the layering is turn_bridge -> recorder -> console commands, and every
    # line the driver writes is captured exactly as a human's typing would be
    # (see agents/input_capture.py on ordering).
    if args.record:
        install_input_recorder(inputs_path_for(args.record))

    # Installed AFTER turn_bridge.install() above (order matters — see
    # install_console_commands' docstring), so whoever is playing the user
    # can also retune an agent with "/effort author max" mid-run, exactly
    # like a person at a real terminal.
    install_console_commands()

    # Model and effort per agent live in agents/agent_settings.py — one place,
    # shared with every other entry point. make_pipeline_backends builds the
    # four (RecordingBackend-wrapped when --record is given).
    run_and_report(**make_pipeline_backends(record=args.record))


if __name__ == "__main__":
    main()
