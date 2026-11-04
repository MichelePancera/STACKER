"""
ui/technical_info.py — the live preview's "Technical information"
(Michele, 2026-09-30, after Moodle's own preview page). The API calls are
not exercised here (no STACK-API in tests); what is: the teacher answers are
collected the way "Fill in correct responses" fills them, and STACK's LaTeX
delimiters become what Streamlit's markdown typesets.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui.technical_info import latex_for_markdown, teacher_answers  # noqa: E402


def test_teacher_answers_use_the_input_name_for_an_empty_field_and_skip_display_entries():
    render = {"questioninputs": {
        "ans1": {"samplesolution": {"": "-4"}},
        "ans2": {"samplesolution": {"ans2_sub_0_0": "1", "ans2_sub_0_1": "2", "ans2_val": "[1,2]"}},
        "ans3": {"samplesolution": None},
    }}
    assert teacher_answers(render) == {"ans1": "-4", "ans2_sub_0_0": "1", "ans2_sub_0_1": "2"}


def test_stack_latex_delimiters_become_markdown_math():
    assert latex_for_markdown(r"\(a_0={-4}\)") == "$a_0={-4}$"
    assert latex_for_markdown(r"x \[ y \] z") == "x $$y$$ z"
    assert latex_for_markdown("plain") == "plain"
