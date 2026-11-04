"""
agents/qtest_confirm.py — adopting confirmed qtest observations into a
draft's XML (the write-back half of the 2026-08-13 qtest severity split).

Every rule here exists because the alternative already went wrong live: a
silently-skipped rewrite is the SELF_FIX_DIFF silent-drop class again, a
path-shaped answer note breaks the fields round-trip machinery, and an
adopted expectation with the wrong decimal style would immediately mismatch
the assembler's own output.
"""

import pytest

from agents.qtest_confirm import apply_confirmed_expectations, terminal_note
from agents.stack_api_client import QtestObservation


def _observation(**overrides):
    values = dict(
        testcase="2", prt_name="prt_ans1", entered="ans1='x+1'",
        expected_score="0", expected_penalty="0", expected_note="prt_ans1-2-T",
        observed_score="0", observed_penalty="0.1",
        observed_note="prt_ans1-1-F | prt_ans1-2-T",
        invalid=False,
    )
    values.update(overrides)
    return QtestObservation(**values)


# Two cases, two PRTs in case 2 — mirrors the real multi-PRT artifact shape
# (the ninth live-test's question) that motivated the whole mechanism.
_XML = """<quiz><question type="stack">
<qtest>
  <testcase>1</testcase>
  <testinput><name>ans1</name><value>v</value></testinput>
  <expected>
    <name>prt_ans1</name>
    <expectedscore>1.0000000</expectedscore>
    <expectedpenalty>0.0000000</expectedpenalty>
    <expectedanswernote>prt_ans1-1-T</expectedanswernote>
  </expected>
</qtest>
<qtest>
  <testcase>2</testcase>
  <testinput><name>ans1</name><value>w</value></testinput>
  <expected>
    <name>prt_ans1</name>
    <expectedscore>0.0000000</expectedscore>
    <expectedpenalty>0.0000000</expectedpenalty>
    <expectedanswernote>prt_ans1-2-T</expectedanswernote>
  </expected>
  <expected>
    <name>prt_ans2</name>
    <expectedscore>0.0000000</expectedscore>
    <expectedpenalty>0.0000000</expectedpenalty>
    <expectedanswernote>prt_ans2-1-F</expectedanswernote>
  </expected>
</qtest>
</question></quiz>"""


def test_adopts_observed_values_into_the_right_case_and_prt():
    result = apply_confirmed_expectations(_XML, [_observation()])

    # Case 2 / prt_ans1: observed penalty 0.1 in the assembler's 7-decimal
    # style, and the note is the TERMINAL element of the traversed path.
    assert "<expectedpenalty>0.1000000</expectedpenalty>" in result
    assert "<expectedanswernote>prt_ans1-2-T</expectedanswernote>" in result
    assert "prt_ans1-1-F |" not in result  # never the full path

    # Case 1 and case 2's OTHER PRT are untouched.
    assert "<expectedscore>1.0000000</expectedscore>" in result
    assert "<expectedanswernote>prt_ans2-1-F</expectedanswernote>" in result
    # Exactly one penalty rewritten: the other two are still 0.0000000.
    assert result.count("<expectedpenalty>0.0000000</expectedpenalty>") == 2


def test_unknown_testcase_raises_instead_of_silently_skipping():
    with pytest.raises(ValueError, match="testcase.*9|9.*testcase"):
        apply_confirmed_expectations(_XML, [_observation(testcase="9")])


def test_unknown_prt_raises_instead_of_silently_skipping():
    with pytest.raises(ValueError, match="prt_missing"):
        apply_confirmed_expectations(_XML, [_observation(prt_name="prt_missing")])


def test_invalid_observation_cannot_be_adopted():
    """
    Belt-and-braces with the review executor's own refusal: an invalid
    entered value has no outcome to adopt, and this layer refuses too.
    """
    with pytest.raises(ValueError, match="invalid"):
        apply_confirmed_expectations(
            _XML,
            [_observation(observed_score=None, observed_penalty=None, observed_note="", invalid=True)],
        )


def test_terminal_note_takes_the_last_path_element():
    assert terminal_note("prt1-1-F | prt1-2-T") == "prt1-2-T"
    assert terminal_note("prt1-1-T") == "prt1-1-T"
    assert terminal_note("") == ""
