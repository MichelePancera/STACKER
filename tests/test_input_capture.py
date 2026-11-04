"""
agents/input_capture.py — the user-side half of a recorded sitting (see that
file's docstring and agents/replay_backend.py). Confirms the sibling-path
convention, and that the recorder tees every typed line (including a blank
"press enter") to disk, rewriting the file per line so a crash mid-sitting
still leaves the inputs so far.

These tests replace builtins.input via monkeypatch, whose teardown restores the
real one — so installing a recorder here can't leak into another test.
"""

import builtins
import json

from agents.input_capture import inputs_path_for, install_input_recorder


def test_inputs_path_is_a_sibling_of_the_cassette():
    assert inputs_path_for("experiments/cassettes/run1.json") == "experiments/cassettes/run1.inputs.json"
    assert inputs_path_for("run1.json").endswith("run1.inputs.json")


def test_recorder_tees_each_line_including_blanks_and_flushes_per_line(tmp_path, monkeypatch):
    typed = iter(["make a quadratics question", "", "approve"])
    # The baseline monkeypatch both supplies the "typed" lines AND registers the
    # real builtins.input for restore after the test.
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(typed))

    path = tmp_path / "c.inputs.json"
    install_input_recorder(str(path))

    assert input() == "make a quadratics question"
    # A blank line is a real answer at some prompts (a "press enter to proceed"
    # build-round pause) — it must be captured, not dropped.
    assert input() == ""
    # Already on disk mid-session, not only written at the end.
    assert json.loads(path.read_text(encoding="utf-8"))["inputs"] == ["make a quadratics question", ""]

    assert input() == "approve"
    assert json.loads(path.read_text(encoding="utf-8"))["inputs"] == ["make a quadratics question", "", "approve"]
