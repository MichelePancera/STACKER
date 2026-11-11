"""
STACK's 41 answer tests, as facts the code can check: the name a PRT node
writes, the label Moodle's form shows, and whether the test needs options
and what goes in them.

WHY ONE TABLE (issue #24, 2026-10-19):
Until today these facts lived as two hand-kept lists in agents/prt_form.py,
for the hand editor only, and the "needs options" one had drifted: it missed
PartFrac, CompSquare, NumAbsolute, NumRelative, Levenshtein and Validator,
all of which Moodle refuses to save without options. Now that the agents may
use any answer test, the same facts also guard what they write, so they are
kept once, here, and the editor's lists are derived from this table.

THE SOURCE: STACK's own registry, stack/answertest/controller.class.php
($pops, its first flag: true = required, 'optional', false = none), and
Moodle's save check in questiontype.php (a required test with empty options
is refused, "Test options are required for this test", and options are at
most 255 characters). tools/answer_test_brief.py --check-table compares this
table with a STACK clone, for when STACK adds or changes a test.
"""

import re
from dataclasses import dataclass

REQUIRED = "required"
OPTIONAL = "optional"
NONE = "none"

# Moodle's own limit on a node's test options.
MAX_OPTIONS_LENGTH = 255


@dataclass(frozen=True)
class AnswerTest:
    label: str           # what Moodle's form shows (often the name itself)
    options: str         # REQUIRED, OPTIONAL or NONE
    what: str = ""       # what goes in the options, for messages and the editor
    # The test compares a decimal the student types (a tolerance, decimal
    # places, significant figures, units), so the input it grades must accept
    # floats: agents/question_assembler.py sets forbidfloat 0 on it.
    float_answer: bool = False
    # The test looks only at the form or type of the student's answer, never at
    # whether it equals the teacher's (STACK's docs: "the second argument ... is
    # ignored"), so its true branch alone must not earn full marks
    # (agents/form_only_marks.py, issue #29).
    form_only: bool = False


_VARIABLE = "the variable, e.g. x"
_SIG_FIGS = "the number of significant figures, e.g. 3"
_DEC_PLACES = "the number of decimal places, e.g. 2"
_ABSOLUTE = "the absolute tolerance, e.g. 0.01"
_RELATIVE = "the relative tolerance, e.g. 0.05"

ANSWER_TEST_TABLE = {
    "AlgEquiv": AnswerTest("AlgEquiv", NONE),
    "AlgEquivNouns": AnswerTest("AlgEquivNouns", NONE),
    "EqualComAss": AnswerTest("EqualComAss", NONE),
    "EqualComAssRules": AnswerTest("EqualComAssRules", REQUIRED, "the list of rules, e.g. [ID_TRANS]"),
    "CasEqual": AnswerTest("CasEqual", NONE),
    "SameType": AnswerTest("SameType", NONE, form_only=True),
    "SubstEquiv": AnswerTest("SubstEquiv", OPTIONAL, "the variables to keep fixed, e.g. [x]"),
    "SysEquiv": AnswerTest("SysEquiv", NONE),
    "Sets": AnswerTest("Sets", NONE),
    "Expanded": AnswerTest("Expanded", NONE, form_only=True),
    "FacForm": AnswerTest("FacForm", REQUIRED, _VARIABLE),
    "SingleFrac": AnswerTest("SingleFrac", NONE),
    "PartFrac": AnswerTest("PartFrac", REQUIRED, _VARIABLE),
    "CompSquare": AnswerTest("CompletedSquare", REQUIRED, _VARIABLE),
    "PropLogic": AnswerTest("PropositionalLogic", NONE),
    "Equiv": AnswerTest("EquivReasoning", OPTIONAL, "assumptions, e.g. [assumepos]"),
    "EquivFirst": AnswerTest("EquivFirst", OPTIONAL, "assumptions, e.g. [assumepos]"),
    "GT": AnswerTest("Num-GT", NONE),
    "GTE": AnswerTest("Num-GTE", NONE),
    "SigFigsStrict": AnswerTest("SigFigsStrict", REQUIRED, _SIG_FIGS, float_answer=True, form_only=True),
    "NumAbsolute": AnswerTest("NumAbsolute", REQUIRED, _ABSOLUTE, float_answer=True),
    "NumRelative": AnswerTest("NumRelative", REQUIRED, _RELATIVE, float_answer=True),
    "NumSigFigs": AnswerTest("NumSigFigs", REQUIRED, _SIG_FIGS, float_answer=True),
    "NumDecPlaces": AnswerTest("NumDecPlaces", REQUIRED, _DEC_PLACES, float_answer=True),
    "NumDecPlacesWrong": AnswerTest("NumDecPlacesWrong", REQUIRED, _DEC_PLACES, float_answer=True),
    "Units": AnswerTest("UnitsSigFigs", REQUIRED, _SIG_FIGS, float_answer=True),
    "UnitsStrict": AnswerTest("UnitsStrictSigFigs", REQUIRED, _SIG_FIGS, float_answer=True),
    "UnitsAbsolute": AnswerTest("UnitsAbsolute", REQUIRED, _ABSOLUTE, float_answer=True),
    "UnitsStrictAbsolute": AnswerTest("UnitsStrictAbsolute", REQUIRED, _ABSOLUTE, float_answer=True),
    "UnitsRelative": AnswerTest("UnitsRelative", REQUIRED, _RELATIVE, float_answer=True),
    "UnitsStrictRelative": AnswerTest("UnitsStrictRelative", REQUIRED, _RELATIVE, float_answer=True),
    "LowestTerms": AnswerTest("LowestTerms", NONE, form_only=True),
    "Diff": AnswerTest("Diff", REQUIRED, _VARIABLE),
    "Int": AnswerTest("Int", REQUIRED, _VARIABLE),
    "Antidiff": AnswerTest("Antidiff", REQUIRED, _VARIABLE),
    "AddConst": AnswerTest("AddConst", REQUIRED, _VARIABLE, form_only=True),
    "String": AnswerTest("String", NONE),
    "StringSloppy": AnswerTest("StringSloppy", NONE),
    "Levenshtein": AnswerTest("Levenshtein", REQUIRED, "the similarity needed, e.g. 0.9"),
    "SRegExp": AnswerTest("SRegExp", NONE),
    "Validator": AnswerTest("Validator", REQUIRED, "a validator function, e.g. validate_nofunctions", form_only=True),
}


# The tests whose student answer is a decimal (see AnswerTest.float_answer).
FLOAT_ANSWER_TESTS = frozenset(code for code, entry in ANSWER_TEST_TABLE.items() if entry.float_answer)

# The tests that never compare with the teacher's answer (see AnswerTest.form_only). Checked against
# STACK's docs (reference/stack-docs/on-demand/Authoring/Answer_Tests, 2026-11-11): LowestTerms and
# Expanded ignore the second argument, SigFigsStrict "looks only at surface features", SameType compares
# types, AddConst finds a constant, Validator runs a function on the answer alone. Not here: FacForm,
# SingleFrac, PartFrac, CompSquare (each also checks equivalence), and SRegExp, whose pattern is the
# teacher's own check of the answer. NumSigFigs with options [n,0] is form-only too (form_only_test).
FORM_ONLY_TESTS = frozenset(code for code, entry in ANSWER_TEST_TABLE.items() if entry.form_only)
_SIG_FIGS_ONLY = re.compile(r"^\[\s*\d+\s*,\s*0\s*\]$")


def form_only_test(test: str, testoptions: str = "") -> bool:
    """True when a node with this test and these options cannot tell a right answer from a wrong one."""
    if test in FORM_ONLY_TESTS:
        return True
    # STACK's docs: "If the options are of the form [n,0] then only the number of significant figures
    # in sa will be checked. This ignores any numerical accuracy."
    return test == "NumSigFigs" and bool(_SIG_FIGS_ONLY.match((testoptions or "").strip()))


def answer_test_problem(test: str, testoptions: str) -> str:
    """
    Why Moodle would refuse a node with this test and these options, or ""
    when it wouldn't. The message names the fix, so it can go straight back
    to the Author as retry feedback.
    """
    if test not in ANSWER_TEST_TABLE:
        return f"'{test}' is not a STACK answer test. The tests are: {', '.join(ANSWER_TEST_TABLE)}."
    entry = ANSWER_TEST_TABLE[test]
    options = (testoptions or "").strip()
    if entry.options == REQUIRED and not options:
        return f"{test} needs TESTOPTIONS: {entry.what}. Moodle refuses to save it without."
    if len(options) > MAX_OPTIONS_LENGTH:
        return f"TESTOPTIONS is {len(options)} characters; Moodle allows at most {MAX_OPTIONS_LENGTH}."
    return ""
