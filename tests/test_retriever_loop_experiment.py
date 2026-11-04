"""
scripts/run_retriever_loop_experiment.py's plan reader. Regression for the
2026-10-13 A/B: since 2026-10-09 the approved plan's log entry is labelled
'planner · plan locked', and the reader took the later plain 'planner' entry,
whose block is one line about the final description, so every run authored
from no plan.
"""

import importlib.util
import os

_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "scripts", "run_retriever_loop_experiment.py")
_spec = importlib.util.spec_from_file_location("run_retriever_loop_experiment", _SCRIPT)
experiment = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(experiment)

ENTRY = "## Entry {n} — {who} (2026-10-12T22:{n:02d}:00)\n\nnotes\n\n```text\n{body}\n```\n\n"


def _logs(tmp_path, *entries):
    path = tmp_path / "q_logs.md"
    path.write_text("# History\n\n" + "".join(ENTRY.format(n=n, who=who, body=body) for n, (who, body) in enumerate(entries, 1)),
                    encoding="utf-8")
    return str(path)


def test_the_first_locked_plan_wins_over_the_later_plain_planner_entry(tmp_path):
    logs = _logs(tmp_path, ("concierge", "issue"), ("planner · plan locked", "GOAL: the real plan"),
                 ("planner · review", "looks fine"), ("planner · plan locked", "GOAL: revised plan"),
                 ("planner", "Wrote the current-state plan description for the approved, merged question."))
    assert experiment.extract_initial_plan(logs) == "GOAL: the real plan"


def test_logs_from_before_the_label_still_read_the_plain_planner_entry(tmp_path):
    logs = _logs(tmp_path, ("planner · review", "no"), ("planner", "GOAL: old-style plan"))
    assert experiment.extract_initial_plan(logs) == "GOAL: old-style plan"


def test_the_reference_picker_call_ends_at_its_tool_like_the_live_one():
    # Without terminal_tools the harness asked Haiku for a closing reply after
    # select_sheets; it sent an empty one and 9 of 10 A/B runs crashed (2026-10-13).
    seen = {}

    class Backend:
        def generate(self, **kwargs):
            seen.update(kwargs)
            return None

    experiment._run_retriever(Backend(), "system", "plan")
    assert seen["terminal_tools"] == {"select_sheets"}
