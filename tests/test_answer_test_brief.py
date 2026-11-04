"""
tools/answer_test_brief.py — one answer test's slice of STACK's own source
(issue #24, 2026-10-19). Run here against a tiny fake STACK tree, so the
suite needs no clone: the registry, the docs section, the Maxima body, the
cases, the compact on-demand files, and the check of our own table.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import answer_test_brief as brief  # noqa: E402


@pytest.fixture
def stack(tmp_path):
    """A STACK clone reduced to what the tool reads, with one test: FacForm."""
    (tmp_path / "stack/answertest").mkdir(parents=True)
    (tmp_path / "stack/answertest/controller.class.php").write_text(
        "protected static $pops = [\n        'FacForm' => [true, true, false, false, true],\n    ];\n",
        encoding="utf-8",
    )
    (tmp_path / "doc/en/Authoring/Answer_Tests").mkdir(parents=True)
    (tmp_path / "doc/en/Authoring/Answer_Tests/Form.md").write_text(
        "# Algebraic Form\n\n### FacForm: factorisation ###\n\nChecks factored form.\n\n### PartFrac ###\n\nOther.\n",
        encoding="utf-8",
    )
    (tmp_path / "stack/maxima").mkdir()
    (tmp_path / "stack/maxima/stackmaxima.mac").write_text(
        "ATFacForm(SA, SB, SO) := block([r],\n  r: FacFormfun(SA, SB, SO), /* a ; inside a comment */\n  return(r)\n)$\n"
        "FacFormfun(SA, SB, SO) := block([], true)$\n",
        encoding="utf-8",
    )
    (tmp_path / "tests/fixtures").mkdir(parents=True)
    (tmp_path / "tests/fixtures/answertestfixtures.class.php").write_text(
        "        ['FacForm', 'x', '2*(x-1)', '2*x-2', 1, 'ATFacForm_true.', 'Linear'],\n"
        "        ['FacForm', 'x', '2*x-2', '2*x-2', 0, 'ATFacForm_notfactored.', ''],\n"
        "        ['FacForm', 'x', '1/0', '0', -1, 'ATFacForm_STACKERROR_SAns.', ''],\n"
        "        ['FacForm', 'x', 'x^2-1', '(x-1)*(x+1)', -3, '', 'Known bug'],\n",
        encoding="utf-8",
    )
    return tmp_path


def test_the_brief_prints_each_source_and_only_this_tests_slice(stack, capsys):
    brief.brief(stack, "FacForm", all_cases=False)
    out = capsys.readouterr().out
    assert "needs options: true" in out
    assert "Checks factored form." in out and "Other." not in out       # its docs section only
    assert "return(r)\n)$" in out                                       # the whole body: a ; in a comment doesn't end it
    assert "FacFormfun (stackmaxima.mac:5)" in out                      # helpers it calls, by name
    assert "same | 2*(x-1) ~ 2*x-2 | opt: x | ATFacForm_true.  # Linear" in out
    assert "KNOWN WRONG: should be 1" in out
    assert "1/0" not in out                                             # error-trap cases are counted, not shown


def test_the_compact_cases_files_hold_the_cases_without_error_traps(stack, tmp_path):
    out = brief.write_cases(stack, tmp_path / "Cases")
    text = (out / "FacForm.md").read_text(encoding="utf-8")
    assert text.startswith("# FacForm: STACK's own test cases")
    assert "Test options: required." in text
    assert "different | 2*x-2 ~ 2*x-2 | opt: x | ATFacForm_notfactored." in text
    assert "1/0" not in text


def test_the_check_names_every_difference_with_our_table():
    """FacForm agrees; a test STACK has and we don't, and the reverse, are both named."""
    differences = brief.table_differences({
        "FacForm": ("true",), "NewTest": ("false",),
        **{name: ("true" if entry.options == "required" else "optional" if entry.options == "optional" else "false",)
           for name, entry in __import__("agents.answer_tests", fromlist=["x"]).ANSWER_TEST_TABLE.items()
           if name not in ("FacForm", "Levenshtein")},
    })
    assert differences == [
        "NewTest: in STACK, missing from our table",
        "Levenshtein: in our table, not in STACK",
    ]
