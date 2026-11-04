"""
Run the full Concierge <-> Planner <-> Retriever <-> Author <-> STACK-API
pipeline (agents/planned_authoring.py), starting with an interactive
Concierge conversation and ending only when the user tells the Concierge
they're finished — one sitting can cover several questions, since finishing
with one lands the user back at the Concierge rather than ending the run.

Deliberately a thin entry point — all the real logic lives in
agents/planned_authoring.py, agents/concierge_session.py,
agents/planning_session.py, agents/planner.py, and (for saving/reporting
the outcome once the pipeline finishes) agents/pipeline_runner.py, which
this shares with run_live_test.py. The two entry points are identical
except for who answers the interactive "You:" prompts: a person, typing
here at a real terminal, or an outside process (e.g. Claude Code) writing
to a file, over there — see run_live_test.py's own docstring.
"""

import argparse

from agents.input_capture import inputs_path_for, install_input_recorder
from agents.pipeline_runner import make_pipeline_backends, run_and_report
from agents.settings_command import install_console_commands


def main():
    parser = argparse.ArgumentParser(
        description="Run the full Concierge/Planner/Retriever/Author pipeline. Optionally record "
                    "the whole sitting to a cassette for later free replay (see agents/replay_backend.py).",
    )
    parser.add_argument(
        "--record", metavar="CASSETTE",
        help="Save every model response (to CASSETTE) and every line you type (to a sibling "
             ".inputs.json) as this real, billed sitting runs — so it can be re-used later "
             "without paying. Adds no new side effects; a recording run is a normal run plus a file.",
    )
    args = parser.parse_args()

    # When recording, tee the user's typed lines too — a sitting is a two-sided
    # conversation, so a faithful recording needs both halves (see
    # agents/input_capture.py). Installed BEFORE install_console_commands() so
    # the /effort etc. commands wrap it and every raw line is captured.
    if args.record:
        install_input_recorder(inputs_path_for(args.record))

    # Lets you retune any agent mid-sitting by typing e.g.
    # "/effort author max" at any "You:" prompt, instead of stopping the
    # run and editing code — the terminal's equivalent of the UI's sliders
    # (see ui/app.py). Bare "/effort" prints what everything is set to.
    install_console_commands()

    # Each agent asks for its own settings BY NAME — which model it runs on and
    # how hard it thinks live in exactly one place, agents/agent_settings.py.
    # make_pipeline_backends builds the four (normal here, or RecordingBackend-
    # wrapped when --record is given), so this file no longer names them one by
    # one. New-vs-edit and which question are decided BY Concierge in its own
    # conversation (agents/concierge_session.py) — no path to fill in here.
    run_and_report(**make_pipeline_backends(record=args.record))


if __name__ == "__main__":
    main()
