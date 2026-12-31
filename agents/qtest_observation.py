"""
Test cases written from what the engine does, not from what the Author
predicts (2026-10-21; PROJECT_LOG.md of that day).

WHY. A test case used to be the Author's prediction, written before the
question had ever run: "this answer ends on node 2, false". About 4 of the
Author's 10 failed checks since September were wrong predictions or recipes
(simplification off, decimals, an unreached node), not wrong questions, and
a prediction from the same mind as the question shares its blind spots.
Michele (2026-10-21): test cases are a way to interact with the question:
try answers, see what it does, judge, keep what is approved.

WHAT RUNS, between the build's local checks and the STACK-API check
(agents/authoring_loop.py):
- The answers tried. The Author's own QTEST cases that leave EXPECT out, and
  the build's: every input at its model answer (one that is the empty
  string typed as a blank box, as a student leaves it); each algebraic, numerical
  or units input's model answer expanded, factored and simplified, and 0;
  a choice input's wrong options and a Parsons answer with two blocks
  swapped (_NEAR_MISSES); each question variable a PRT node compares that input with (a mistake the
  plan names, written as a variable). An answer an existing test case
  already submits is not tried again, except the model answers, which must
  get full marks whatever the author's own case expects.
- One /test on every variant the check uses (stack_api_client's
  with_check_seeds), each answer with a placeholder expectation, so the
  engine reports what each PRT does with it.
- The model answers must get full marks on every variant: when they don't
  (or an input refuses its own model answer), that is a problem the round
  fails on, as a failed check always did. STACK's own "default test" does
  the same, but only for a question with no test case at all.
- Each answer whose outcome is the same on every variant becomes a test
  case expecting that outcome; the model answers' too, when they end on the
  same node everywhere. An answer whose outcome changes with the variant is
  not kept: the review hears of it, since it often means a draw where the
  mistake equals the right answer. A named mistake that reaches another
  wrong node on some variant fails the round (2026-11-24).
- Probes added from Ben Davies's kit (2026-11-24, PROJECT_LOG): near
  misses, a letter in every cell of a numeric matrix, an algebraic answer
  times a letter the question never uses (no full marks), follow-through
  computed from the tree, a named mistake on its own node.
- What each answer got, as a table for the review (BuildResult.probes).

If the engine can't answer, the draft goes on as it was, minus the Author's
cases with no expectation, which would check nothing.
"""

import html
import re
from dataclasses import dataclass, field
from typing import Optional
from xml.sax.saxutils import escape

from agents import answer_forms, check_lists
from agents.bank_settings import checks_full_routes
from agents.prt_qtest_format import _qtest_input_value, display_variables
from agents.question_model import _unwrap_ct_recipe, parse_question_xml

_FIRST_CASE = 9301
_PROBED_TYPES = {"algebraic", "numerical", "units"}
# The other forms of a model answer tried (its expansion, factorisation, simplification, 0, plus 1): a list anyone
# can change (definitions/checks/answers_tried.json, agents/check_lists.py; issue #66 part 3), read at each try.
# Wrong answers a choice or Parsons input can be given (2026-10-22): the
# build tried only a choice input's right option and the blocks in the model
# order, so a wrong option scoring 1 or a swap going unnoticed passed. Two
# wrong options per choice input, not each: their number is known only when
# the question runs. A Parsons answer with its last two blocks swapped, the
# conclusion out of place; an order that is really free shows as full marks,
# for the review to judge.
_NEAR_MISSES = {
    "radio": (("its first wrong option", "first(mcq_incorrect({tans}))"),
              ("its last wrong option", "last(mcq_incorrect({tans}))")),
    # With one right option, leaving it out is a blank answer, which STACK
    # refuses as a test ("Empty question tests are not permitted!",
    # 2026-11-02): a wrong option in its place instead.
    "checkbox": (("a right option left out (a wrong one instead, when only one is right)",
                  "if length(mcq_correct({tans})) > 1 then rest(mcq_correct({tans})) "
                  "else [first(mcq_incorrect({tans}))]"),
                 ("a wrong option added", "append(mcq_correct({tans}), [first(mcq_incorrect({tans}))])")),
    # No block([...]) with local variables: a CT:{#...#} recipe can't assign.
    "parsons": (("its last two blocks swapped",
                 "parsons_answer(ev(apply(op(first({tans})), append("
                 "firstn(args(first({tans})), length(args(first({tans}))) - 2), "
                 "[last(args(first({tans}))), part(args(first({tans})), length(args(first({tans}))) - 1)])), simp), "
                 "second({tans}))"),),
}
_NEAR_MISSES["dropdown"] = _NEAR_MISSES["radio"]
# A matrix with one entry off (2026-11-24; checked live: matrix([1,2],[3,4]) becomes matrix([2,2],[3,4])).
_NEAR_MISSES["matrix"] = (("its model answer with one entry off",
                           "ev({tans} + ematrix(length({tans}), length(transpose({tans})), 1, 1, 1), simp)"),)
# A LETTER IN EVERY CELL OF A MATRIX (2026-11-24, from Ben Davies's kit; PROJECT_LOG of that day). A matrix
# input accepts symbolic entries, so a student's typo (a letter in a cell) is marked, and costs the try,
# unless a validator refuses it (STACK's AI-author rules: "a matrix of numbers needs a validator"). The
# answer tried is the model answer with a letter added to every cell; checked live on the local STACK-API:
# without a validator it scores 0, with one it is "Invalid", and a test expecting NULL passes.
_LETTER_IN_EVERY_CELL = "ev({tans} + {letter}*({tans}-{tans}+1), simp)"
_PROBE_LETTERS = ("w", "zz")
_MATRIX_VALIDATOR_HINT = (
    "A matrix of numbers needs a validator: add to the question variables "
    # freeof(%i, ...): `i` is the constant %i, which listofvars misses (checked live 2026-11-24: the plain
    # recipe accepted i, 2*i, 1+i in a cell).
    '`validate_numeric(ex) := if listofvars(ex) = [] and freeof(%i, ev(ex, simp)) then "" '
    'else "Enter real numbers only: no letters and no i.";` '
    "and put `validator:validate_numeric` in {name}'s OPTIONS.")
# A STRAY LETTER IN A FORMULA (2026-11-24, from Ben Davies's kit: "a stray variable in a formula"). An
# algebraic input graded by a property (a multiple of a vector, membership of a plane) can give full
# marks to the model answer times a letter the question never uses: a whole family of answers, not one.
# The fix is at the input, never a new PRT node.
# Where the model answer is 0 on a variant (`(k2-k1)/cf1` with k1 = k2), 0 times the letter is the right answer
# itself, so the letter alone is tried there (the open bank's pass, 2026-11-27, issue #74: 22 of 25 findings on
# STACK's library were this). So is it in `[0]*w`, a matrix of zeros and `0.0`: a right question about none, one or two
# solutions failed three times where its one solution was 0 (T08, 2026-12-30). The letter gone from the product says it.
_TIMES_A_LETTER = "ev(if freeof({letter}, ev(({tans})*{letter}, simp)) then {letter} else ({tans})*{letter}, simp)"
_LETTERS_CHECKED = re.compile(r"checkvars\s*:\s*[13]\b")   # what the hint below asks for
_STRAY_LETTER_HINT = (
    "Refuse letters the answer doesn't use at the input: `checkvars:1` in {name}'s OPTIONS (a letter the "
    "model answer lacks makes the answer invalid), or a validator when the allowed letters differ; a "
    "single number goes in a `numerical` input.")
# Where the student names a constant themselves, one more letter beside it (C*w*e^(-x^2)) is a constant still, so it is
# told and never refused: it had failed three builds of four of a right question, each time a minute more for the person
# (T31, 2026-12-30; `checkvars:1` there refused A*e^(-x^2), and a validator had to be written instead).
_OWN_CONSTANT = answer_forms.OWN_CONSTANT
_QTEST = re.compile(r"\s*<qtest>.*?</qtest>", re.S)
_TESTCASE = re.compile(r"<testcase>\s*(\S+?)\s*</testcase>")
_ASSIGNED = re.compile(r"(?m)^\s*([A-Za-z_%][A-Za-z0-9_%]*)\s*:(?![:=])")
BY_THE_BUILD = "(tried by the build)"
OTHER_CONSTANT = "its model answer with another letter for the constant"
AFTER_ITS_LABEL = "what follows the = printed before its box"
UNIT_AFTER_A_SPACE = "its model answer with a space before the unit"
A_NUMBER = "its model answer with a number for the constant"
ONE_MORE = "its model answer with one element more, 97"
SIDES_SWAPPED = "its model equation with the sides swapped"


@dataclass
class Attempt:
    """One set of answers to try: `inputs` [(input, recipe)], named for the table and the test case."""
    label: str
    inputs: list
    # "model", "author" (a QTEST with no EXPECT), "probe", "invalid_probe", "stray_letter", "followthrough", "right_too" (another
    # way to write the right answer, agents/answer_forms.py: full marks or the round fails) or "wrong_too" (must not get them)
    kind: str
    description: str = ""
    keep: bool = True  # False: tried, but a test case already submits it, so it isn't kept twice
    # Where the design says it must end, computed from the tree, not observed (2026-11-24, from Ben
    # Davies's kit: his plan fixes each test's outcome before the build): a named mistake on its own
    # node, (prt, that node's true answer note); a follow-through answer at full marks, the PRT's name.
    own_node: tuple = ()
    full_marks_prt: str = ""
    # The PRTs that read only the input the probe changes: none may give a stray letter full marks.
    reads: tuple = ()


@dataclass
class Observation:
    """
    The draft with the observed test cases in it, the table for the review,
    whether the engine answered, and `problems`: the model answers missing
    full marks on some variant, which fail the round as a failed check does.
    """
    xml: str
    table: str = ""
    observed: bool = False
    kept: list = field(default_factory=list)  # labels of the answers kept as test cases
    problems: list = field(default_factory=list)
    # The answer notes of routes a named mistake reached on some variants only, reported to the review as a
    # line of the table (its own node there, the right answer or another case elsewhere): seen working, so the
    # unseen-marks check doesn't ask for a fixed test case, which no draw-dependent route can have (B80).
    seen: set = field(default_factory=set)
    # The variants left out because a named mistake equals another answer the tree names there (2026-11-26,
    # Michele: "togliere la variante dalle estrazioni in automatico, se sono sufficientemente poche varianti, e
    # indicarlo"): the build hands out the others (agents/authoring_loop.py's check_with_engine), and `warnings`
    # says which and why.
    drop_seeds: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    # (tree, answer test) of each node a model answer ended on when it missed full marks: if the draft that
    # finally passes has dropped that test from that tree, the Planner is told (dropped_test_warnings).
    missed_tests: set = field(default_factory=set)


# At most this share of the variants tried may be left out for a mistake that equals another answer there; more,
# and the draw itself is wrong: the round fails, asking for it to be restricted, as before.
DROPPABLE_SHARE = 0.2


# "Give an example of an odd function": the model answer is one of many, so its double or its product with a letter is
# right too (2026-12-29: two of STACK's own samples were told as wrong, on the first report a newcomer sees).
_ASKS_AN_EXAMPLE = re.compile(r"\b(?:an? example of|un esempio|un exemple|un ejemplo|um exemplo|ein(?:e[ns]?)? Beispiel)\b", re.I)
# A matching or grouping question's own functions (contribl://matchlib.mac): its answer isn't a proof's.
_MATCHES = re.compile(r"\b(?:match|group)_(?:decode|answer|correct)\b|matchlib\.mac")


def _model_recipe(item, matches: bool = False) -> str:
    """What a student types to give the model answer of `item`, per input type (written in any case: `Parsons`)."""
    tans, kind = item.tans.strip(), item.type.strip().lower()
    if kind in ("radio", "dropdown"):
        return f"first(mcq_correct({tans}))"
    if kind == "checkbox":
        return f"mcq_correct({tans})"
    if kind == "parsons" and matches:
        # [answer, items, headers, columns]; the headers are missing where it only groups. Read as a proof, STACK's
        # own sample was told that its model answer gets nothing (2026-12-29).
        return (f"if length({tans}) > 2 then match_answer(first({tans}), second({tans}), third({tans})) "
                f"else match_answer(first({tans}), second({tans}))")
    if kind == "parsons":
        # Its model answer is the list [proof, steps], written out or in a variable.
        return f"parsons_answer(first({tans}), second({tans}))"
    return tans


# A model answer that can be the empty string is typed as a blank box (the planner bench, 2026-11-06, B6
# on Haiku): STACK types a test value of "" as two quote marks, a string no student enters, while a box
# left blank reaches the PRT as EMPTYANSWER (with allowempty; without it the PRT doesn't run). The PRT
# compared with "", the model answers got full marks, and a student giving the right answer got 0.
# EMPTYANSWER typed in a test is a blank box (stack/input/inputbase.class.php), and not an empty test.
_TYPED_BLANK = 'if is(({tans}) = "") then EMPTYANSWER else {tans}'
_BLANK_HINT = (' A box the model answer leaves blank reaches the PRT as EMPTYANSWER, never as "": write that '
               "model answer as EMPTYANSWER, compare the box with EMPTYANSWER, and give the input allowempty.")
# A "tick all" question (live try, 2026-12-28) had a plain list of functions as its TANS: STACK knew no right option,
# and the Author, told only "prt_ans1 did not run", swapped two wrong lists back and forth until its rounds ended.
_CHOICE_HINT = (" {name} is a {type} input: its TANS is a list with one [value, true or false] for each option, "
                "[[x^2,true],[x^3,false]], and not a list of values. mcq_correct(...) of that list gives the right values; "
                "a checkbox answer reaches the PRT as a list of the ticked values, a radio or dropdown answer as one value.")
CHOICE_TYPES = {"checkbox", "radio", "dropdown"}
# An interval typed as text, "(-inf, 6])" (live try, 2026-12-28): the model answer had one bracket too many, matched
# itself, and every right answer scored 0. As a real interval STACK reads it, refuses a malformed one and marks its value.
_INTERVAL_AS_TEXT = re.compile(r'^"?\s*[\[(][^,]+,[^,]+[\])]+\s*"?$')
_INTERVAL_HINT = ("{name} takes an interval as text, {value}: a space or a bracket more marks a right answer wrong. Make it an "
                  "algebraic input whose model answer is a real interval, oo(a,b), oc(a,b), co(a,b) or cc(a,b) (o open, c "
                  "closed, inf and -inf), compared with AlgEquiv, and tell the student to type it so.")


# A model answer written as a calculation (`int(p,v)+c`), not a variable, typed simplified when the question
# simplifies (the open bank's quality pass, 2026-11-26, issue #74): STACK simplifies the teacher's answer then,
# but a test input is evaluated with simplification off, so the build typed `false*%e^(0+4*x)*(1/(4*log(%e)))`
# for e^(4x)/4+c, or a CASText error, and failed 30-odd correct questions of STACK's library (their own tests
# write `ev(int(p,v)+c, simp)`).
_BARE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _simplified(recipe: str, item, simplifies: bool) -> str:
    if not simplifies or _BARE_NAME.fullmatch(recipe) or item.type.strip().lower() in ("radio", "dropdown", "checkbox", "parsons"):
        return recipe
    return f"ev({recipe}, simp)"


_VALIDATOR_NAMED = re.compile(r"(?:validator|feedback)\s*:\s*([A-Za-z_][A-Za-z0-9_]*)")


def _without_validators(question_variables: str, inputs) -> str:
    """
    The question variables without the functions the inputs name as validators: those return "" for "accepted", which
    says nothing of a blank model answer. Every numeric matrix question had its first test written as
    `if is((ta1) = "") then EMPTYANSWER else ta1`, which a teacher reads as noise (Quick on Sonnet, 2026-12-30).
    """
    text = question_variables or ""
    for name in {name for item in inputs for option in item.options for name in _VALIDATOR_NAMED.findall(option.content or "")}:
        text = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(name)}\s*\([^()]*\)\s*:=(?:\"(?:[^\"\\]|\\.)*\"|[^\";])*;?", "", text)
    return text


# A matrix worked out from another, `-3*ta2` or `ta2/3`: a test's answers are typed as they are, unsimplified, and a matrix
# box refuses a product, so the case "a scaled eigenvector" ended in no mark at all and proved nothing (the same runs).
def _matrix_worked_out(value: str) -> str:
    text = value.strip()
    if not text or _BARE_NAME.fullmatch(text) or text.startswith(("ev(", "RAW:", "CT:", '"')) or text == "EMPTYANSWER":
        return value
    if text.startswith("matrix(") and text.endswith(")"):
        depth = 0
        for at, sign in enumerate(text):
            depth += (sign == "(") - (sign == ")")
            if depth == 0 and sign == ")":
                break
        if at == len(text) - 1:
            return value
    return f"ev({text}, simp)"


def _model_answer_typed(item, question_variables: str, simplifies: bool = False, matches: bool = False) -> str:
    """The model answer as the build types it: a blank box where it is the empty string (only possible when `""` is written)."""
    recipe = _simplified(_model_recipe(item, matches), item, simplifies)
    if '""' in (question_variables or "") and item.type.strip().lower() in _PROBED_TYPES:
        return _TYPED_BLANK.format(tans=recipe)
    return recipe


_DISPLAY_CALL_OF = re.compile(r"^\s*(?:dispdp|dispsf)\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,")


def _display_definition(tans: str, variables: str) -> str:
    """`dispdp(ta, 2)` when the model answer is a variable defined so (`ta_shown: dispdp(ta, 2)`), else ""."""
    if not _BARE_NAME.fullmatch(tans):
        return ""
    definition = re.search(rf"(?:^|;|\*/)\s*{re.escape(tans)}\s*:(?![:=])\s*([^;]+);", variables or "", re.M)
    return definition.group(1).strip() if definition and _DISPLAY_CALL_OF.match(definition.group(1)) else ""


def _displayed(tans: str, variables: str) -> str:
    """The variable a model answer only displays (`dispdp(ta, 2)`, or `ta_shown` defined so, gives `ta`), or ""."""
    shown = _DISPLAY_CALL_OF.match(_display_definition(tans, variables) or tans)
    return shown.group(1) if shown else ""


def _full_marks(branch) -> bool:
    """A branch that sets the PRT's score to full marks."""
    return branch.score_mode.strip() in ("", "=") and _as_number(branch.score) >= 1


def _reads(text: str, name: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text or ""))


def _as_number(text) -> float:
    try:
        return float(str(text).strip())
    except ValueError:
        return float("nan")


def _definition(name: str, feedback_variables: str) -> str:
    """The right-hand side `name` is given in a PRT's feedback variables (its first assignment), or ""."""
    match = re.search(rf"(?:^|;)\s*{re.escape(name)}\s*:(?![:=])\s*([^;]+);", feedback_variables or "")
    return match.group(1).strip() if match else ""


_FEEDBACK_ASSIGNED = re.compile(r"(?:^|;)\s*([A-Za-z_][A-Za-z0-9_]*)\s*:(?![:=])")


def _with_feedback_variables(computed: str, feedback_variables: str, inputs) -> str:
    """
    `computed` with the feedback variables it reads written out as their definitions, so a test input can hold it:
    those exist only inside the PRT (the open bank's pass, 2026-11-26, issue #74: `ftm: solve(ans1, v1)` with
    `v1: first(listofvars(ans1))` was typed with v1 unbound, as {}, and a right follow-through failed).
    """
    names = [n for n in _FEEDBACK_ASSIGNED.findall(feedback_variables or "") if n not in inputs]
    for _ in range(5):  # a chain of definitions, a few deep at most
        before = computed
        for name in names:
            definition = _definition(name, feedback_variables)
            if definition and _reads(computed, name):
                computed = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", f"({definition})", computed)
        if computed == before:
            break
    return computed


def _followthrough_attempts(model, graded: list, model_answers: list, mistakes_by_input: dict) -> list:
    """
    A FOLLOW-THROUGH TEST, COMPUTED FROM THE TREE (2026-11-24; Ben Davies's plan makes it "the mandatory
    follow-through test"). A PRT whose first node compares an input B with a value computed from another
    input A (directly, or through one feedback variable) marks B against the student's own A. The build
    then types a wrong A (a named mistake of A, else its model answer plus 1) and the B computed from it,
    and that PRT must give full marks: the house default (AUTHORING_RULES 1.2, follow-through is the
    teacher's option; this test exists only when the tree is built for it). On 2026-11-24 B76's
    follow-through failed on every seed with the app's defaults and on Haiku, and nothing caught it.
    """
    names = {item.name: item for item in graded}
    found = []
    for prt in model.prts:
        # The node that gives B full marks for a value computed from A: often not the first (B76 on
        # 2026-11-24 compared with the true answer first, and with `ft` on its second node).
        for node in prt.nodes:
            b = node.sans.strip()
            compared = node.tans.strip()
            computed = _with_feedback_variables(_definition(compared, prt.feedback_variables) or compared,
                                                prt.feedback_variables, names)
            sources = [a for a in names if a != b and _reads(computed, a)]
            if (b in names and len(sources) == 1 and not _reads(computed, b)
                    and _as_number(node.true_branch.score) == 1.0):
                break
        else:
            continue
        a = sources[0]
        # Computed, not typed as "171+1": a box for an explicit integer refuses that (B85, the night's measure).
        wrong = (mistakes_by_input.get(a) or [f"ev(({names[a].tans.strip()})+1, simp)"])[0]
        # The wrong A written into the formula as text, not `ev(formula, A = wrong)`: when STACK evaluates a
        # test's inputs, A already has a value, so ev substituted nothing and B was typed at its model answer
        # (B72 on Haiku, the night of 2026-11-24: a right follow-through failed every round).
        typed_b = f"ev({re.sub(rf'(?<![A-Za-z0-9_]){re.escape(a)}(?![A-Za-z0-9_])', f'({wrong})', computed)}, simp)"
        others = [(name, recipe) for name, recipe in model_answers if name not in (a, b)]
        found.append(Attempt(f"{b} consistent with a wrong {a} ({a} = {wrong})", [(b, typed_b), (a, wrong)] + others,
                             "followthrough", f"{b} consistent with a wrong {a} {BY_THE_BUILD}",
                             full_marks_prt=prt.name))
    return found


def _graded_inputs(prt, graded: list) -> set:
    """The inputs a PRT reads, in its feedback variables or its nodes: a PRT that reads only one grades that one alone."""
    return {item.name for item in graded
            if _reads(prt.feedback_variables, item.name) or any(_reads(n.sans, item.name) for n in prt.nodes)}


def attempts(xml: str) -> list:
    """The answers worth trying on this draft, model answers first."""
    model = parse_question_xml(xml)
    graded = [item for item in model.inputs if item.tans.strip() and item.type.strip().lower() != "notes"]
    variables = model.question_variables.content if model.question_variables else ""
    # STACK's default is to simplify: only an explicit <questionsimplify>0</questionsimplify> turns it off.
    simplifies = not re.search(r"<questionsimplify>\s*0\s*</questionsimplify>", xml or "")
    matches = bool(_MATCHES.search(xml or ""))
    may_be_blank = _without_validators(variables, model.inputs)
    model_answers = [(item.name, _model_answer_typed(item, may_be_blank, simplifies, matches)) for item in graded
                     if _model_recipe(item)]
    if not model_answers or not model.prts:
        return []
    found = [Attempt("the model answers", model_answers, "model", "The model answers")]
    matrices = {item.name for item in graded if item.type.strip().lower() in ("matrix", "varmatrix")}
    for case in model.qtests:
        if not case.expected:
            label = f"your QTEST {case.testcase}" + (f" ({case.description})" if case.description else "")
            found.append(Attempt(label, [(n, _matrix_worked_out(_unwrap_ct_recipe(v)) if n in matrices else _unwrap_ct_recipe(v))
                                         for n, v in case.inputs], "author", case.description))
    question_variables = set(_ASSIGNED.findall(model.question_variables.content if model.question_variables else ""))
    mistakes_by_input = {}
    for item in graded:
        prts = [prt for prt in model.prts
                if _reads(prt.feedback_variables, item.name) or any(_reads(n.sans, item.name) for n in prt.nodes)]
        if not prts:
            continue
        others = [(name, recipe) for name, recipe in model_answers if name != item.name]
        forms = check_lists.answers_tried() if item.type.strip().lower() in _PROBED_TYPES else _NEAR_MISSES.get(item.type.strip().lower(), ())
        if matches and item.type.strip().lower() == "parsons":
            forms = ()  # a proof's near miss swaps its steps: here there are none
        for label, recipe in forms:
            found.append(Attempt(f"{item.name}: {label}", [(item.name, recipe.format(tans=item.tans.strip()))] + others,
                                 "probe", f"{item.name}: {label} {BY_THE_BUILD}"))
        if item.type.strip().lower() == "algebraic" and not _ASKS_AN_EXAMPLE.search(xml or ""):
            letter = next((name for name in _PROBE_LETTERS
                           if not _reads(variables, name) and not _reads(item.tans, name)), _PROBE_LETTERS[-1])
            found.append(Attempt(f"{item.name}: its model answer times {letter}",
                                 [(item.name, _TIMES_A_LETTER.format(tans=item.tans.strip(), letter=letter))] + others,
                                 "stray_letter", f"{item.name}: its model answer times {letter} {BY_THE_BUILD}",
                                 reads=tuple(prt.name for prt in prts if _graded_inputs(prt, graded) == {item.name})))
        if item.type.strip().lower() == "algebraic":
            text = model.question_text.content if model.question_text else ""
            alone = tuple(prt.name for prt in prts if _graded_inputs(prt, graded) == {item.name})
            swapped, moved = answer_forms.equation_forms(item.tans, variables, text)
            for label, recipe, kind in ((OTHER_CONSTANT, answer_forms.own_constant(item.tans, variables, text), "right_too"),
                                        (SIDES_SWAPPED, swapped, "right_too"),
                                        (AFTER_ITS_LABEL, answer_forms.after_its_label(item.tans, variables, text, item.name), "right_too"),
                                        ("its model equation with 1 added to the left side only", moved, "wrong_too"),
                                        (UNIT_AFTER_A_SPACE, answer_forms.unit_after_a_space(item.tans, variables, text), "right_too"),
                                        (A_NUMBER, answer_forms.number_for_constant(item.tans, variables, text), "wrong_too"),
                                        (ONE_MORE, answer_forms.one_more(item.tans, variables, text), "wrong_too")):
                if recipe and alone:
                    found.append(Attempt(f"{item.name}: {label}", [(item.name, recipe)] + others, kind,
                                         f"{item.name}: {label} {BY_THE_BUILD}", reads=alone))
        if item.type.strip().lower() == "matrix":
            letter = next((name for name in _PROBE_LETTERS
                           if not _reads(variables, name) and not _reads(item.tans, name)), _PROBE_LETTERS[-1])
            recipe = _LETTER_IN_EVERY_CELL.format(tans=item.tans.strip(), letter=letter)
            found.append(Attempt(f"{item.name}: a letter in every cell", [(item.name, recipe)] + others,
                                 "invalid_probe", f"{item.name}: a letter in every cell {BY_THE_BUILD}"))
        # Each question variable a node compares this input with: a mistake the plan names. It must end on
        # that node's true branch when the branch ends the tree, or its feedback is never shown.
        mistakes, own = [], {}
        # The number a model answer shows (`ta_1_shown: dispdp(ta_1, 2)`): the right answer too, not a mistake,
        # where a node compares with it (Stats Gold's Pivot-Tables-1, 2026-11-27: ta_1 within 0.01 for half marks
        # when the decimals are wrong).
        shown = _displayed(item.tans.strip(), variables)
        for prt in prts:
            for node in prt.nodes:
                tans = node.tans.strip()
                # A node whose true branch gives full marks compares with the right answer, in another form
                # (the issue #74 pass: `Int(ans1, ta1)` with the model answer `int(p,v)+c` and ta1 the integral
                # without its constant, which the Int test accepts up to one), not with a mistake.
                if (node.sans.strip() == item.name and tans != item.tans.strip() and tans != shown
                        and tans in question_variables and tans not in mistakes
                        and not _full_marks(node.true_branch)):
                    mistakes.append(tans)
                    branch = node.true_branch
                    if branch.answer_note.strip() and branch.next_node.strip() in ("", "-1") \
                            and branch.score_mode.strip() in ("", "="):
                        own[tans] = (prt.name, branch.answer_note.strip())
        mistakes_by_input[item.name] = mistakes
        for mistake in mistakes:
            found.append(Attempt(f"{item.name} = {mistake}", [(item.name, mistake)] + others,
                                 "probe", f"{item.name} = {mistake} {BY_THE_BUILD}", own_node=own.get(mistake, ())))
    found.extend(_followthrough_attempts(model, graded, model_answers, mistakes_by_input))
    # An answer an existing test case (with its expectation) already submits isn't tried again. The model
    # answers always are, for the full marks they must get: a case of the author's own expecting 0 had let
    # a part that never gave them full marks through (the planner bench, 2026-11-06, B58 on Sonnet).
    submitted = {tuple(sorted((n, _unwrap_ct_recipe(v).replace(" ", "")) for n, v in case.inputs))
                 for case in model.qtests if case.expected}
    unique, seen = [], set()
    for attempt in found:
        key = tuple(sorted((n, v.replace(" ", "")) for n, v in attempt.inputs))
        if attempt.kind == "model" and key in submitted:
            attempt.keep = False
        if attempt.kind in ("author", "model") or (key not in submitted and key not in seen):
            unique.append(attempt)
            seen.add(key)
    return unique


# The inputs whose answer is a list of lines, sent as written (the open bank's pass, 2026-11-26, issue #74): wrapped
# as CT:{#ta#} a reasoning-by-equivalence model answer reached the input as the text "x = 2 or x = 5", which it
# refuses, so the PRT never ran; written `ta`, as STACK's own test cases have it, it passes.
_AS_WRITTEN_TYPES = ("equiv", "textarea")
_CHOICE_TYPES = ("radio", "dropdown", "checkbox", "parsons")

# A model answer held as a noun form, `ta3: 'sum(ak,k,1,n)+...` (STACK's Proof_gaps_induction_series, the same
# pass): as text it is `'sum(...)`, and the input refuses the apostrophe, which no student types. Sent as written,
# as STACK's own test case has it, the engine keeps the value. Strings and comments are left out of the search,
# so "Euler's" is not a noun quote.
_NOUN_QUOTE = re.compile(r"'\s*[A-Za-z]")
# With no quote at all, a sum the engine can't work out stays a noun and comes back as `'sum(...)`:
# `ta1: sum(a[i]*u[i],i,2,n)` with n a letter (a community linear algebra bank's proofs, 2026-11-28, issue #74).
# A sum that does work out is sent as written too, which only skips checking how it is typed.
# So does `diff(y,x)` after `depends(y,x)` (a community calculus bank's implicit differentiation, the same day).
_MAY_STAY_NOUN = re.compile(r"\b(?:sum|product|integrate|limit|diff)\s*\(")
_STRING_OR_COMMENT = re.compile(r'"(?:[^"\\]|\\.)*"|/\*.*?\*/', re.S)


def _holds_noun_form(tans: str, question_variables: str) -> bool:
    """The model answer, or a question variable it names (directly or through others), written with a noun quote
    ('sum, 'diff, 'int) or with a sum, product, integral or limit that may stay unevaluated."""
    code = _STRING_OR_COMMENT.sub(" ", question_variables or "")
    seen, pending = set(), [_STRING_OR_COMMENT.sub(" ", tans)]
    while pending:
        expression = pending.pop()
        if _NOUN_QUOTE.search(expression) or _MAY_STAY_NOUN.search(expression):
            return True
        for name in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", expression)) - seen:
            seen.add(name)
            # re.M: variables one per line with no `;` (a community applied maths bank, 2026-11-28) are found too.
            definition = re.search(rf"(?:^|;)\s*{re.escape(name)}\s*:(?![:=])([^;]*)", code, re.M)
            if definition:
                pending.append(definition.group(1))
    return False


def _as_written(model) -> frozenset:
    variables = model.question_variables.content if model.question_variables else ""
    return frozenset(
        item.name for item in model.inputs
        if item.type.strip().lower() in _AS_WRITTEN_TYPES
        or (item.type.strip().lower() not in _CHOICE_TYPES and _holds_noun_form(item.tans, variables)))


def _typed(name: str, value: str, display_names: frozenset, as_written: frozenset) -> str:
    """A test input's value as the test case sends it."""
    if name in as_written and not value.strip().startswith(("RAW:", "CT:")):
        return value.strip()
    return _qtest_input_value(value, display_names)


def _observation_xml(xml: str, tried: list, prt_names: list, display_names: frozenset,
                     as_written: frozenset = frozenset()) -> str:
    """The question on the check's variants, its test cases replaced by one per attempt (placeholder expectations)."""
    from agents.stack_api_client import explicit_specificfeedback, with_check_seeds
    question = with_check_seeds(explicit_specificfeedback(_QTEST.sub("", xml)))
    blocks = []
    for number, attempt in enumerate(tried, start=_FIRST_CASE):
        inputs = "".join(
            f"\n  <testinput>\n    <name>{name}</name>\n    <value>{escape(_typed(name, value, display_names, as_written))}</value>\n  </testinput>"
            for name, value in attempt.inputs)
        expected = "".join(
            f"\n  <expected>\n    <name>{prt}</name>\n    <expectedscore>0</expectedscore>"
            f"\n    <expectedpenalty>0</expectedpenalty>\n    <expectedanswernote></expectedanswernote>\n  </expected>"
            for prt in prt_names)
        blocks.append(f"<qtest>\n  <testcase>{number}</testcase>{inputs}{expected}\n</qtest>")
    return question.replace("</question>", "\n".join(blocks) + "\n</question>", 1)


def _outcome(case_outcome: dict) -> tuple:
    """(entered values, {prt: (score, penalty, note) or None if it didn't run}) of one case on one variant."""
    from agents.stack_api_client import _as_dict, _as_float, _observed_notes
    entered = tuple(sorted((name, str((detail or {}).get("inputentered", "") or "").strip(),
                            str((detail or {}).get("inputstatus", "") or "").strip(),
                            re.sub(r"<[^>]+>", "", str((detail or {}).get("errors", "") or "")).strip())
                           for name, detail in _as_dict(case_outcome.get("inputs", {})).items()))
    prts = {}
    for prt, result in _as_dict(case_outcome.get("outcomes", {})).items():
        score = _as_float((result or {}).get("score"))
        notes = _observed_notes(result or {})
        # (score, penalty, the last note, the whole route): the route is written for a Moodle that checks it.
        prts[prt] = None if score is None else (round(score, 3), round(_as_float((result or {}).get("penalty")) or 0.0, 3),
                                                notes[-1] if notes else "", tuple(notes))
    return entered, prts


_SHOWN_VALUE = re.compile(r"\{@\s*([^@]+?)\s*@\}")


# Fractions written in pieces, "\frac{{@a@}}{{@b@}} + \frac{{@c@}}{{@d@}}": a sum of fractions was shown so, and typed back
# it got full marks where lowest terms were asked (live try, 2026-12-28).
_FRACTION = r"\\[dt]?frac\{\s*\{@\s*([^@]+?)\s*@\}\s*\}\s*\{\s*\{@\s*([^@]+?)\s*@\}\s*\}"
_FRACTIONS = re.compile(rf"{_FRACTION}(?:\s*(?:[-+]|\\cdot|\\times|\\div)\s*{_FRACTION})*")
_LOWEST_TERMS = re.compile(r"lowest terms|simplest form|fully simplified|minimi termini|irr[eé]ductible|irreducible|gekürzt", re.I)
UNREDUCED = "a fraction not in lowest terms"
# x*(x+5)+6 for x^2+5x+6: right, and no product. It got full marks under "all marked as expected" (T36, 2026-12-31).
_FACTORISE = re.compile(r"(?i)\b(?:factori[sz]e|factor(?! of)\b|fattorizza|scompon|scomponi|factorisez|factoriza|faktorisiere)")
PARTLY = "an answer factorised only in part"


def asks_lowest_terms(xml: str) -> bool:
    return any(map(_LOWEST_TERMS.search, re.findall(r"<questiontext\b.*?</questiontext>", xml or "", re.S)))


def _fractions_shown(text: str) -> list:
    """Each fraction, or sum, difference, product or quotient of fractions, the text shows in pieces, as Maxima."""
    found = []
    for run in _FRACTIONS.finditer(text):
        pieces = re.sub(_FRACTION, lambda m: f"(({m.group(1)})/({m.group(2)}))", run.group(0))
        found.append(re.sub(r"\s+", "", pieces.replace("\\cdot", "*").replace("\\times", "*").replace("\\div", "/")))
    return found


_ASKS_A_FORM = re.compile(r"(?i)\b(?:expand|simplif|factor|multiply out|svilupp|semplific|scompon|fattorizz|développ|factoris|desarroll|factoriz)")


def shown_expression(xml: str) -> tuple:
    """(box, the expression a question that asks for another form of it shows), or ("", ""): typed back, it is no answer."""
    model = parse_question_xml(xml)
    text = model.question_text.content if model.question_text else ""
    if len(model.inputs) != 1 or model.inputs[0].type.strip().lower() != "algebraic" or not _ASKS_A_FORM.search(text):
        return "", ""
    shown = [e for e in _formulas_shown(text) if e != model.inputs[0].tans.strip()]
    return (model.inputs[0].name, shown[0]) if len(shown) == 1 else ("", "")


_FORMULA = re.compile(r"\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)


def _formulas_shown(text: str) -> list:
    """
    Each formula with a value of the question's in it, whole and as Maxima: "\\((x+{@a@})^2\\)" is (x+(a))^2, not a. One with
    any other LaTeX in it than a sum of fractions can't be told, and is left out.
    """
    found, outside = [], _FORMULA.sub(" ", text)
    for formula in [a or b for a, b in _FORMULA.findall(text)] + re.findall(r"\{@[^@]+@\}", outside):
        if "{@" not in formula:
            continue
        values = [v.split(",")[0].strip() if "simp" in v else v for v in _SHOWN_VALUE.findall(formula)]
        fractions = _fractions_shown(formula)
        plain = _SHOWN_VALUE.sub("@", formula).replace("\\cdot", "*").replace("\\left", "").replace("\\right", "").strip()
        if len(fractions) == 1 and _FRACTIONS.fullmatch(formula.strip()):
            found.append(fractions[0])
        elif plain == "@":
            found.append(values[0])
        elif re.fullmatch(r"[\w\s@+\-*/^().]+", plain):
            # The products LaTeX leaves unsaid: 2x, x(x+1), )(, @x.
            joined = re.sub(r"(?<=[\w@)])\s*(?=[(@])|(?<=[)@])\s*(?=\w)|(?<=\d)\s*(?=[A-Za-z])|(?<=[A-Za-z])\s*(?=[A-Za-z])", "*", plain)
            for value in values:
                joined = joined.replace("@", f"({value})", 1)
            found.append(joined)
    return found


def as_shown_with_full_marks(xml: str, client) -> list:
    """
    ["p"] when the expression the question shows, typed back unchanged, gets full marks on some variant although it
    isn't how the model answer is written; [] otherwise, or when nothing can be tried. An "Expand (x+4)(x-2)" put right
    from a person's file gave full marks to (x+4)(x-2), its own tests all passing (blind test, 2026-12-28).
    UNREDUCED too when it asks for lowest terms and takes the right fraction with top and bottom doubled; PARTLY when it asks to
    factorise and takes x*(x+5)+6.
    Only questions with one box for a formula or a number: elsewhere what is shown for which box can't be told.
    """
    try:
        model = parse_question_xml(xml)
        if len(model.inputs) != 1 or model.inputs[0].type.strip().lower() not in ("algebraic", "numerical") or not model.prts:
            return []
        item, variables = model.inputs[0], model.question_variables.content if model.question_variables else ""
        text = model.question_text.content if model.question_text else ""
        whole = _fractions_shown(text)
        shown = [e for e in dict.fromkeys(whole + _formulas_shown(text) + [m.split(",")[0] if "simp" in m else m for m in _SHOWN_VALUE.findall(text)])
                 if e != item.tans.strip()][:4]
        lowest = bool(_LOWEST_TERMS.search(text)) and bool(item.tans.strip())
        factorise = bool(_FACTORISE.search(re.sub(r"\\\(.*?\\\)|\\\[.*?\\\]|\{@.*?@\}", " ", text))) and bool(item.tans.strip())
        if not shown and not lowest and not factorise:
            return []
        tried = [Attempt("the model answers", [(item.name, _model_answer_typed(item, variables))], "model")]
        tried += [Attempt(e, [(item.name, e)], "probe") for e in shown]
        if lowest:
            # Top and bottom worked out one by one: STACK would reduce the whole.
            top, bottom = (f"({{#ev(2*{part}(ev({item.tans.strip()}, simp)), simp)#}})" for part in ("num", "denom"))
            tried.append(Attempt(UNREDUCED, [(item.name, f"CT:{top}/{bottom}")], "probe"))
        if factorise:
            # Its last term left out of the brackets; nothing (0, which is wrong) where there is none, or it isn't a polynomial of degree 2 or more.
            whole, letter = f"ev(expand({item.tans.strip()}), simp)", f"first(append(listofvars({item.tans.strip()}), [x]))"
            last = f"ev(subst(0, {letter}, {whole}), simp)"
            real = f"polynomialp({whole}, listofvars({whole})) and is(hipow({whole}, {letter}) > 1) and not is({last} = 0)"
            tried.append(Attempt(PARTLY, [(item.name, f"CT:({{#if {real} then ev({letter}*expand(({whole}-{last})/{letter}), simp) else 0#}})"
                                                      f"+({{#if {real} then {last} else 0#}})")], "probe"))
        reply, error = client.test(_observation_xml(xml, tried, [prt.name for prt in model.prts], display_variables(variables),
                                                    _as_written(model)))
        if error is not None or not reply or reply.get("isupgradeerror"):
            return []
        from agents.stack_api_client import _as_dict
        found = {}   # everything wrong at once: told of one, the author mended one (live try, 2026-12-28)
        for seed_result in _as_dict(reply.get("results", {})).values():
            cases = _as_dict((seed_result or {}).get("outcomes", {}))
            right, _ = _outcome(_as_dict(cases.get(str(_FIRST_CASE))))
            for number, attempt in enumerate(tried[1:], start=_FIRST_CASE + 1):
                typed, prts = _outcome(_as_dict(cases.get(str(number))))
                if typed and prts and typed != right and all(got and got[0] >= 1 for got in prts.values()):
                    found.setdefault(attempt.label if attempt.label in (UNREDUCED, PARTLY) else "shown", attempt.label)
        return list(found.values())
    except Exception:  # noqa: BLE001 - one more look, never what stops a question
        return []


# THE WHOLE ROUTE IN EACH OBSERVED TEST (2026-11-24, from Ben Davies's kit; Michele: "fai test su percorso
# completo"). STACK 4.13 and later compare an expected route ("prt1-1-F | prt1-2-T") note by note, so a
# test also sees an answer reach the right end by the wrong road. Only the tree's own node notes are
# written (the engine's route also holds answer-test notes, e.g. "ATMatrix_wrongentries."). STACK 4.11 and
# 4.12 fail a route (issue #9), and Michele's Moodle runs 4.11.1: so the route is written only for a
# question stamped for 4.13 or later (its bank's STACK version, agents/bank_settings.py), and the last note
# alone otherwise, which every version checks (2026-11-24 night; earlier that evening, an on-by-default FULL_ROUTE_TESTS).


# What a test types, at most: longer, and Moodle's import of the whole file stops at its database (a real Moodle, 2026-12-30).
LONGEST_TYPED = 255


def _node_notes(model) -> set:
    """Every answer note the question's PRT nodes give, true and false."""
    return {branch.answer_note.strip() for prt in model.prts for node in prt.nodes
            for branch in (node.true_branch, node.false_branch) if branch.answer_note.strip()}


def _expected_xml(prt: str, outcome, node_notes: frozenset = frozenset(), full_routes: bool = False) -> str:
    """
    One <expected> block: the observed outcome, or NULL when the PRT didn't run (the input refused the
    value). With `full_routes`, the note is the route through the tree's own nodes.
    """
    if outcome is None:
        score, penalty, note = "", "", "NULL"
    else:
        score, penalty, note = f"{outcome[0]:.7f}", f"{outcome[1]:.7f}", outcome[2]
        route = [n for n in (outcome[3] if len(outcome) > 3 else ()) if n in node_notes]
        if full_routes and route and route[-1] == note:
            note = " | ".join(route)
    return (f"  <expected>\n    <name>{prt}</name>\n    <expectedscore>{score}</expectedscore>\n"
            f"    <expectedpenalty>{penalty}</expectedpenalty>\n    <expectedanswernote>{escape(note)}</expectedanswernote>\n"
            f"  </expected>")


def _qtest_xml(number: int, attempt: Attempt, prts: dict, display_names: frozenset,
               node_notes: frozenset = frozenset(), full_routes: bool = False, as_written: frozenset = frozenset()) -> str:
    lines = ["<qtest>", f"  <testcase>{number}</testcase>"]
    if attempt.description:
        lines.append(f"  <description>{escape(attempt.description)}</description>")
    for name, value in attempt.inputs:
        lines.append(f"  <testinput>\n    <name>{name}</name>\n    <value>{escape(_typed(name, value, display_names, as_written))}</value>\n  </testinput>")
    for prt, outcome in sorted(prts.items()):
        lines.append(_expected_xml(prt, outcome, node_notes, full_routes))
    lines.append("</qtest>")
    return "\n".join(lines)


def _prts_answered_by_model(model) -> list:
    """
    The PRTs whose every input has a model answer the build can type: those must give full marks. A PRT that
    reads no input at all is one of them: it can't be grading the student's answer (the planner bench,
    2026-11-06, B58 on Sonnet: part (c)'s only node compared `cflag`, a question variable computed from `ans3`,
    where no answer exists yet; it scored 0 on every variant, was left out here, and its 0 became the model
    answers' expected outcome, so the build passed).
    """
    answered = {item.name for item in model.inputs if item.tans.strip() and item.type.strip().lower() != "notes"}
    return [prt for prt, read in _prt_inputs(model).items() if read <= answered]


def _prt_inputs(model) -> dict:
    """{PRT name: the set of inputs it reads}, in its feedback variables or any node's SANS or TANS."""
    names = [item.name for item in model.inputs]
    reads = {}
    for prt in model.prts:
        texts = [prt.feedback_variables] + [node.sans for node in prt.nodes] + [node.tans for node in prt.nodes]
        reads[prt.name] = {name for name in names if any(_reads(text, name) for text in texts)}
    return reads


def _runtime_errors(seeds: dict) -> str:
    """The first variant's engine messages (a runtime error in the question), shortened."""
    for result in seeds.values():
        message = re.sub(r"\s+", " ", str((result or {}).get("messages", "") or "")).strip()
        message = re.sub(r"^[\d\s]+", "", message)  # STACK prefixes its own reason codes ("1 1 1")
        if message:
            return message[:300]
    return ""


def _shown(name: str, value: str, parsons_inputs: set, model: bool = True) -> str:
    """A typed value as the table shows it: a Parsons answer is encoded JSON, so it is named instead."""
    if name in parsons_inputs and value.startswith("[["):
        return "(blocks in the order of its model answer)" if model else "(blocks, as the label says)"
    return value or "(blank)"


# How much of the engine's feedback goes with a missed model answer: the answer test's reason comes first.
STACK_WORDS_SHOWN = 220


def _node_names(model) -> dict:
    """
    {(prt, answer note): ("NODE 1 false (FacForm)", "FacForm")}: a route's note named as the fields name its node. The
    fields count nodes from 0 and STACK's notes from 1, so "prt_ans2-2-F" is NODE 1 (2026-11-29).
    """
    names = {}
    for prt in model.prts:
        for node in prt.nodes:
            try:
                number = int(node.index)
            except ValueError:
                continue
            for branch, word, letter in ((node.true_branch, "true", "T"), (node.false_branch, "false", "F")):
                note = (branch.answer_note or "").strip() or f"{prt.name}-{number + 1}-{letter}"
                label = f"NODE {number} {word}" + (f" ({node.answer_test})" if node.answer_test else "")
                names[(prt.name, note)] = (label, node.answer_test.strip())
    return names


def _stack_words(case: dict, prt: str) -> str:
    """The feedback STACK gave on this tree, as plain text, cut: the answer test's own reason leads it."""
    from agents.stack_api_client import _as_dict
    feedback = str((_as_dict(_as_dict(case.get("outcomes", {})).get(prt)) or {}).get("feedback", "") or "")
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", feedback))).strip()
    return text if len(text) <= STACK_WORDS_SHOWN else text[:STACK_WORDS_SHOWN].rsplit(" ", 1)[0] + " ..."


def _missed_line(seed, typed, prts: dict, case: dict, must_score: list, prt_inputs: dict, nodes: dict,
                 parsons_inputs: set) -> str:
    """One variant whose model answers miss full marks: each tree that missed, where it ended, why. '' if none."""
    parts = []
    for prt in must_score:
        outcome = prts.get(prt)
        if outcome is not None and outcome[0] == 1.0:
            continue
        if outcome is None:
            # What was typed there and why the input refused it: told only "did not run", the Author changed the marking
            # three times over a model answer that came out as 0.2 (a Quick question on limits, 2026-12-29).
            refused = [f"{name} = {_shown(name, value, parsons_inputs)}" + (f", refused: {errors}" if errors else f", {status.lower()}")
                       for name, value, status, errors in typed
                       if name in prt_inputs.get(prt, set()) and (errors or status.lower() in ("invalid", "blank", ""))]
            parts.append(f"{prt} did not run" + (f" (the model answer typed there: {'; '.join(refused)})" if refused else ""))
            continue
        where = nodes.get((prt, outcome[2]), (outcome[2], ""))[0]
        values = ", ".join(f"{name} = {_shown(name, value, parsons_inputs)}"
                           for name, value, _, _ in typed if name in prt_inputs.get(prt, set()))
        words = _stack_words(case, prt)
        parts.append(f"{prt} {outcome[0]:g}, ending {where}" + (f", on the model answer {values}" if values else "")
                     + (f'; STACK said: "{words}"' if words else ""))
    return f"variant {seed}: " + "; ".join(parts) if parts else ""


def _describe(prts: dict) -> str:
    return ", ".join(f"{prt} {'did not run' if o is None else f'{o[0]:g}'}" + (f" ({o[2]})" if o and o[2] else "")
                     for prt, o in sorted(prts.items()))


_DRAWS = re.compile(r"\b(?:rand|rand_with_prohib|rand_with_step|rand_selection|rand_selection_with_replacement|random_permutation)\s*\(")
_OPTION_LIST = re.compile(r"\[\s*(?:\"(?:[^\"\\]|\\.)*\"|[^\[\],]+)\s*,\s*(true|false)\b")


def always_the_same_option(model) -> list:
    """
    A line for each choice whose right option is written in, `[["big", true], ["small", false]]`, in a question that draws
    its numbers: every variant has the same right answer, and one student tells the next (Quick on Sonnet, 2026-12-30: "too
    big or too small?" was "too big" on all 14 variants). Told, never refused: sometimes the mathematics has it so.
    """
    variables = model.question_variables.content if model.question_variables else ""
    code = re.sub(r"/\*.*?\*/", " ", variables, flags=re.S)
    if not _DRAWS.search(code):
        return []
    said = []
    for item in model.inputs:
        if item.type.strip().lower() not in ("radio", "dropdown", "checkbox"):
            continue
        tans = item.tans.strip()
        definitions = re.findall(rf"(?:^|;)\s*{re.escape(tans)}\s*:(?![:=])((?:\"(?:[^\"\\]|\\.)*\"|[^\";])*)", code) if _BARE_NAME.fullmatch(tans) else [tans]
        if len(definitions) != 1:
            continue
        written = re.sub(r"\s+", " ", definitions[0]).strip()
        # Written out in full, nothing drawn in it: no variable's name outside the options' own texts.
        bare = re.sub(r"\"(?:[^\"\\]|\\.)*\"", "", written)
        names = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", bare)) - {"true", "false"}
        if written.startswith("[") and _OPTION_LIST.search(written) and not any(_reads("\n".join(_ASSIGNED.findall(code)), n) for n in names):
            said.append(f"{item.name}: the right option is the same on every variant. If the question can have another answer "
                        "for other numbers, draw those too.")
    return said


_NEVER_SAID_THE_SAME = {"radio", "dropdown", "checkbox", "notes"}   # a choice has its own line (always_the_same_option)
_ENOUGH_VARIANTS = 4   # fewer can agree by chance


def always_the_same_answer(model, answers: list) -> list:
    """
    A line when the numbers are drawn and the right answer never changes: `answers`, each variant's model answers by input.
    The variants differ on the page, so nobody noticed until a student told the next one (the blind judge, 2026-12-30).
    One part among others that does change is left alone: a check or a degree is often the same by the mathematics.
    """
    variables = model.question_variables.content if model.question_variables else ""
    if len(answers) < _ENOUGH_VARIANTS or not _DRAWS.search(re.sub(r"/\*.*?\*/", " ", variables, flags=re.S)):
        return []
    types = {item.name: item.type.strip().lower() for item in model.inputs}
    values = {name: {one.get(name, "") for one in answers} for name, kind in types.items() if kind != "notes"}
    if not values or any(len(found) != 1 or found == {""} for found in values.values()) or all(types[n] in _NEVER_SAID_THE_SAME for n in values):
        return []
    said = ", ".join(f"{name} = {next(iter(found))}" for name, found in values.items() if types[name] not in _NEVER_SAID_THE_SAME)
    return [f"The numbers change and the right answer doesn't: {said} on all {len(answers)} variants tried. One student can tell the next."]


def observe_qtests(xml: Optional[str], client) -> Observation:
    """The draft with test cases written from the engine's outcomes, and the table of what each answer got."""
    without_unchecked = _QTEST.sub(lambda m: m.group(0) if "<expected>" in m.group(0) else "", xml or "")
    if not xml or client is None:
        return Observation(xml=without_unchecked)
    try:
        model = parse_question_xml(xml)
        tried = attempts(xml)
        if not tried:
            return Observation(xml=without_unchecked)
        display_names = display_variables(model.question_variables.content if model.question_variables else "")
        prt_names = [prt.name for prt in model.prts]
        reply, error = client.test(_observation_xml(xml, tried, prt_names, display_names, _as_written(model)))
    except Exception:  # noqa: BLE001 - an engine that can't answer leaves the draft as it was
        return Observation(xml=without_unchecked)
    if error is not None or not reply or reply.get("isupgradeerror"):
        return Observation(xml=without_unchecked)
    from agents.stack_api_client import _as_dict
    seeds = _as_dict(reply.get("results", {}))
    lines, new_cases, kept, seen_entered, problems, seen_routes = [], [], [], set(), [], set()
    missed_tests = set()
    drop, warnings = [], always_the_same_option(model)   # the variants to leave out and why (DROPPABLE_SHARE)
    numeric = set()  # the inputs whose model answer is numbers only (set when the model answers are read)
    must_score = _prts_answered_by_model(model)
    prt_inputs = _prt_inputs(model)
    nodes = _node_names(model)
    parsons_inputs = {item.name for item in model.inputs if item.type.strip().lower() == "parsons"}
    for number, attempt in enumerate(tried, start=_FIRST_CASE):
        per_seed, raw, cases = [], [], []
        for seed_result in seeds.values():
            case = _as_dict((seed_result or {}).get("outcomes", {})).get(str(number))
            if case:
                per_seed.append(_outcome(case))
                raw.append(str(case))  # every note of the route, not only the last: what a hint reads
                cases.append(case)
        if not per_seed:
            continue
        entered = tuple(e for e, _ in per_seed)
        probe = attempt.kind in ("probe", "invalid_probe", "stray_letter", "right_too", "wrong_too")
        if probe and entered in seen_entered:
            continue  # the same answer as one already tried (an expanded form that was already expanded)
        if attempt.kind == "author" and entered in seen_entered:
            # The Author's own "model answers" beside the build's: the same test twice, in nearly every question (2026-12-30).
            lines.append(f"  {attempt.label}: the same answers as a case above, not kept twice")
            continue
        seen_entered.add(entered)
        if attempt.kind == "model":
            # Which model answers are numbers only (no letter but in a function name, as matrix(...) or
            # sqrt(...)), for the letter-in-every-cell probe: only those must refuse a letter.
            warnings += always_the_same_answer(model, [{name: value for name, value, _, _ in typed} for typed, _ in per_seed])
            numeric = {name for name, value, _, _ in per_seed[0][0]
                       if not re.search(r"[A-Za-z_%]", re.sub(r"[A-Za-z_]+\(", "(", value))}
        # The values as typed on the first variant: the one input a probe varies, all of them otherwise.
        varied = {attempt.inputs[0][0]} if probe else {n for n, _ in attempt.inputs}
        shown = ", ".join(f"{name} = {_shown(name, value, parsons_inputs, attempt.kind != 'probe')}"
                          for name, value, _, _ in per_seed[0][0]
                          if name in varied)
        invalid = [f"{name} ({errors or 'invalid'})" for name, _, status, errors in per_seed[0][0]
                   if status.lower() == "invalid" and name in varied]
        outcomes = [prts for _, prts in per_seed]
        stable = all(o == outcomes[0] for o in outcomes)
        if attempt.kind == "model":
            text_inputs = {item.name for item in model.inputs if item.type.strip().lower() == "string"}
            as_text = {name: value for name, value, _, _ in per_seed[0][0]
                       if name in text_inputs and _INTERVAL_AS_TEXT.match(value)}
            problems += [_INTERVAL_HINT.format(name=name, value=value) for name, value in as_text.items()]
            # Full marks on every variant from each PRT whose inputs all have a
            # model answer (not one reading a notes box), or the round fails, as
            # it always has. A PRT missing from the outcome did not run: that
            # counts too (2026-10-22: a runtime error left no outcome at all,
            # and an empty outcome had passed as full marks).
            # Each variant short of full marks, said so the cause shows (a simple factorising question,
            # 2026-11-29: FacForm refused `(c*x-d)*(c*x+d)` on the 3 variants of 10 where c and d share a
            # factor; the Author, told only "prt_ans2 0 (prt_ans2-2-F)", read the note's 2 as its NODE 2,
            # never saw `(2*x-8)*(2*x+8)`, and swapped FacForm for "is a product"): only the trees that
            # missed, the node as the fields number it, the model answer as the engine typed it, and the
            # answer test's own words ("Your answer is not factored. ... take out a common factor").
            short = [line for seed, (typed, prts), case in zip(seeds, per_seed, cases)
                     if (line := _missed_line(seed, typed, prts, case, must_score, prt_inputs, nodes,
                                              parsons_inputs))]
            if invalid or short:
                for _, prts in per_seed:
                    for prt in must_score:
                        outcome = prts.get(prt)
                        test = nodes.get((prt, outcome[2]), ("", ""))[1] if outcome and outcome[0] != 1.0 else ""
                        if test:
                            missed_tests.add((prt, test))
                problem = "The model answers don't get full marks"
                problem += f": the input refuses {', '.join(invalid)}" if invalid else ""
                problem += f"; {'; '.join(short[:3])}" if short else ""
                # The engine's message whenever a variant ran no tree at all, not only when every variant did:
                # 4 of a question's 30 deployed seeds divided by zero, and the report said only "prt5 did not run"
                # (a community bank, 2026-11-27, issue #74).
                broken = [seed for seed, (_, prts) in zip(seeds, per_seed) if not prts]
                errors = _runtime_errors({seed: seeds[seed] for seed in broken})
                if errors and broken:
                    problem += (f". The engine reported: {errors}" if len(broken) == len(per_seed)
                                else f". On {len(broken)} of {len(per_seed)} variants the engine reported: {errors}")
                # Nothing ran on the variants that missed, and on no other: the marking has nothing to answer for.
                problem += (". Fix the question's variables, which stop with that error."
                            if errors and not invalid and len(short) == len(broken)
                            else ". Fix the model answer or the grading.")
                typed_blank = {name for name, recipe in attempt.inputs if "then EMPTYANSWER else" in recipe}
                if any(name in typed_blank and value in ("", "EMPTYANSWER")
                       for seed_entered in entered for name, value, _, _ in seed_entered):
                    problem += _BLANK_HINT
                silent = set().union(*(prt_inputs.get(prt, set()) for _, prts in per_seed for prt in must_score
                                       if prts.get(prt) is None))
                problem += "".join(_CHOICE_HINT.format(name=item.name, type=item.type.strip().lower())
                                   for item in model.inputs
                                   if item.name in silent and item.type.strip().lower() in CHOICE_TYPES)
                if any(code in "".join(raw) for code in ("ATNumSigFigs_WrongDigits", "ATNumDecPlaces_Wrong_DPs")):
                    # 2026-10-22 bench: significantfigures(x,3) is 2.1 for 2.10, which has 2 figures.
                    problem += (" A model answer that must keep its trailing zeros: give the input a variable "
                                "only for showing it, e.g. `ta1_shown: dispsf(x, 3)` (dispdp for decimal places), "
                                "as its TANS, and keep the number for the PRT and the rest.")
                problems.append(problem)
                lines.append(f"  {attempt.label}: {shown}: NOT full marks ({'; '.join(short[:3]) or 'invalid'})")
                continue
            if not stable:
                lines.append(f"  {attempt.label}: {shown}: full marks on all {len(per_seed)} variants, ending on "
                             "different nodes, so not kept as one test case")
                continue
            if not attempt.keep:
                lines.append(f"  {attempt.label}: {shown}: full marks on all {len(per_seed)} variants "
                             "(already a test case)")
                continue
        if attempt.kind == "invalid_probe":
            name = attempt.inputs[0][0]
            if invalid and stable:
                # Refused, as it should be: kept as a test case, its PRT expecting no mark (NULL) and the
                # other parts at their model answers' outcome, so it stays refused.
                lines.append(f"  {attempt.label}: {shown}: the input refuses it ({'; '.join(invalid)}), "
                             "kept as a test case expecting no mark")
                new_cases.append((attempt, outcomes[0]))
                kept.append(attempt.label)
            elif invalid:
                lines.append(f"  {attempt.label}: {shown}: the input refuses it, the other parts change with "
                             "the variant, not kept")
            elif name in numeric:
                problems.append(f"{name} accepts a letter in its cells and marks it ({_describe(outcomes[0])}), "
                                "so a student's typo costs the try. " + _MATRIX_VALIDATOR_HINT.format(name=name))
                lines.append(f"  {attempt.label}: {shown}: accepted and marked ({_describe(outcomes[0])}): "
                             "should be refused")
            else:
                lines.append(f"  {attempt.label}: {shown}: accepted (the model answer has letters too), not kept")
            continue
        if attempt.kind == "followthrough":
            prt = attempt.full_marks_prt
            # Full marks on its own PRT on every variant is what counts; the earlier part may end on different
            # nodes (a mistake that gives the right answer on some variant), and then it is not kept as a case.
            if not invalid and all(o.get(prt) and o[prt][0] == 1.0 for o in outcomes):
                if stable:
                    lines.append(f"  {attempt.label}: {shown}: {_describe(outcomes[0])} on all {len(per_seed)} variants")
                    new_cases.append((attempt, outcomes[0]))
                    kept.append(attempt.label)
                else:
                    lines.append(f"  {attempt.label}: {shown}: full marks on {prt} on all {len(per_seed)} variants, "
                                 "the other parts changing with the variant, so not kept as one test case")
            elif invalid:
                # An input refused the build's own answer: a limit of the probe, not a fault of the question.
                lines.append(f"  {attempt.label}: {shown}: an input refuses the build's answer ({'; '.join(invalid)}), "
                             "so follow-through wasn't tried")
            else:
                got = "; ".join(sorted({_describe(o) for o in outcomes}))
                problems.append(f"Follow-through: {attempt.label} does not get full marks on {prt} ({got}). "
                                f"{prt} compares {attempt.inputs[0][0]} with a value computed from "
                                f"{attempt.inputs[1][0]}, so an answer consistent with the student's own "
                                f"{attempt.inputs[1][0]} must score 1 there.")
                lines.append(f"  {attempt.label}: {shown}: NOT full marks on {prt} ({got})")
            continue
        if attempt.kind in ("right_too", "wrong_too"):
            # The same answer another way, or another equation (agents/answer_forms.py): never left to the review.
            name, wanted = attempt.inputs[0][0], attempt.kind == "right_too"
            if invalid and not wanted:
                continue
            wrong = [seed for seed, o in zip(seeds, outcomes)
                     if any((bool(o.get(prt)) and o[prt][0] == 1.0) != wanted for prt in attempt.reads)]
            if wrong:
                hint = answer_forms.CONSTANT_HINT if attempt.label.endswith(OTHER_CONSTANT) else answer_forms.LABEL_HINT if attempt.label.endswith(AFTER_ITS_LABEL) \
                    else answer_forms.SPACE_HINT if attempt.label.endswith(UNIT_AFTER_A_SPACE) else answer_forms.NUMBER_HINT if attempt.label.endswith(A_NUMBER) \
                    else answer_forms.LENGTH_HINT.format(name=name, tans=next((i.tans.strip() for i in model.inputs if i.name == name), "ta1")) if attempt.label.endswith(ONE_MORE) \
                    else answer_forms.SIDES_HINT.format(name=name)
                got = "is refused by the input" if invalid else "does not get full marks" if wanted else "gets full marks"
                problems.append(f"{attempt.label} ({shown}) {got} on variant {wrong[0]}" + (f" and {len(wrong) - 1} more" if len(wrong) > 1 else "")
                                + f", and it is {'right too' if wanted else 'another answer'}." + hint)
                lines.append(f"  {attempt.label}: {shown}: {got}: should be {'right' if wanted else 'wrong'}")
                continue
        if attempt.kind == "stray_letter" and not invalid:
            name = attempt.inputs[0][0]
            scored = sorted({prt for o in outcomes for prt in attempt.reads if o.get(prt) and o[prt][0] == 1.0})
            if scored and any(_LETTERS_CHECKED.search(option.content or "") for i in model.inputs if i.name == name for option in i.options):
                # The way out is taken already: said again, it failed a right question round after round (T08, 2026-12-30).
                lines.append(f"  {attempt.label}: {shown}: full marks on {', '.join(scored)}, though {name} refuses extra letters: not a fault")
                continue
            if scored and _OWN_CONSTANT.search(model.question_text.content if model.question_text else ""):
                lines.append(f"  {attempt.label}: {shown}: full marks on {', '.join(scored)}: another letter in a constant the student names: not a fault")
                continue
            if scored:
                problems.append(f"{attempt.label} gets full marks on {', '.join(scored)}: a letter the question "
                                "never uses, so a whole family of answers counts as right. " + _STRAY_LETTER_HINT.format(name=name))
                lines.append(f"  {attempt.label}: {shown}: full marks on {', '.join(scored)}: should be refused")
                continue
        if attempt.own_node and not stable and not invalid:
            # A NAMED MISTAKE MUST BE TOLD APART ON EVERY VARIANT (2026-11-24, from Ben Davies's kit, STACK's
            # own rule). Ending on some variant on the TRUE branch of another node that compares this box with
            # another answer, it equals that answer there (B68 on Haiku: a+n*d is d*n when a = 0) and gets its
            # feedback: the round fails. Any other variety is for the review: full marks, the mistake giving the
            # right answer there (det = ad+bc when b or c is 0; B80: "forgot to divide by d" when d = 1, a
            # variety the plan wanted); a false branch, nothing matched, as in a question whose variants are
            # different cases (B6, the night's measure: two roots, a double root or none, so "the second root
            # in box 3" means something on one case only). Left out silently before.
            prt, note = attempt.own_node
            name = attempt.inputs[0][0]
            matches = {node.true_branch.answer_note.strip() for p in model.prts for node in p.nodes
                       if node.sans.strip() == name and node.true_branch.answer_note.strip()}
            ends = [(seed, o.get(prt)) for seed, o in zip(seeds, outcomes)]
            right = [seed for seed, o in ends if o and o[2] != note and o[0] == 1.0]
            elsewhere = [(seed, o[2] if o else "") for seed, o in ends if not o or (o[2] != note and o[0] != 1.0)]
            own = len(ends) - len(right) - len(elsewhere)
            wrong = [(seed, ended) for seed, ended in elsewhere if ended in matches]
            if elsewhere and not wrong and own:
                lines.append(f"  {attempt.label}: {shown}: its own node on {own} of {len(ends)} variants; on the "
                             f"others it ends elsewhere ({'; '.join(sorted({e or 'no node' for _, e in elsewhere}))}): "
                             "fine if those variants are another case of the question, else restrict the draw")
                seen_routes.add(note)
                continue
            if wrong and own and len(set(drop) | {str(s) for s, _ in wrong}) <= int(len(ends) * DROPPABLE_SHARE):
                # Few variants: left out of those students get, and said (2026-11-26).
                where = "; ".join(sorted({ended or "no node" for _, ended in wrong}))
                gone = [str(s) for s, _ in wrong]
                drop += [s for s in gone if s not in drop]
                warnings.append(f"{attempt.label}, a mistake the tree names, equals another answer the tree names on "
                                f"variant{'s' if len(gone) > 1 else ''} {', '.join(gone)} (it ends on {where} there): "
                                f"{'those variants are' if len(gone) > 1 else 'that variant is'} left out of the ones "
                                "students get. Restrict the draw to keep them.")
                lines.append(f"  {attempt.label}: {shown}: its own node except on variant(s) {', '.join(gone)}, "
                             "left out")
                seen_routes.add(note)
                continue
            if wrong and own:
                where = "; ".join(sorted({ended or "no node" for _, ended in wrong}))
                problems.append(f"{attempt.label}, a mistake the tree names, ends on its own node ({note}) on "
                                f"{own} of {len(ends)} variants only; on variant{'s' if len(wrong) > 1 else ''} "
                                f"{', '.join(str(s) for s, _ in wrong)} it equals another answer the tree names "
                                f"and ends on {where}, so the student gets that answer's feedback there. "
                                "Restrict the draw in the question variables so the mistake differs from the other "
                                "answers the tree names on every variant.")
                lines.append(f"  {attempt.label}: {shown}: its own node on some variants only")
                continue
            if right and own:
                lines.append(f"  {attempt.label}: {shown}: its own node on {own} of {len(ends)} variants; on "
                             f"variant{'s' if len(right) > 1 else ''} {', '.join(str(s) for s in right)} it gets full "
                             "marks, the mistake giving the right answer there: fine if those variants are meant, "
                             "else restrict the draw")
                seen_routes.add(note)
                continue
        if attempt.own_node and stable and not invalid:
            prt, note = attempt.own_node
            ended = (outcomes[0].get(prt) or (None, None, ""))[2]
            if outcomes[0].get(prt) is not None and ended != note:
                problems.append(f"{attempt.label}, a mistake the tree names, ends on {ended or 'no node'} of {prt} "
                                f"on every variant, not on its own node ({note}), so its feedback is never shown: "
                                "an earlier node catches it (reorder the nodes) or the mistake equals another answer.")
                lines.append(f"  {attempt.label}: {shown}: {_describe(outcomes[0])}: NOT its own node ({note})")
                continue
        if invalid and attempt.kind in ("probe", "stray_letter"):
            lines.append(f"  {attempt.label}: {shown}: the input refuses it ({'; '.join(invalid)}), not kept")
            continue
        if any(len(_typed(name, value, display_names, _as_written(model))) > LONGEST_TYPED for name, value in attempt.inputs):
            lines.append(f"  {attempt.label}: {shown}: longer than Moodle keeps ({LONGEST_TYPED} characters), not kept as a test case")
            continue
        if any(all(not value for _, value, _, _ in seed_entered) for seed_entered in entered):
            # Every answer blank on some variant: STACK refuses that test case and
            # the whole check fails (2026-11-02, a checkbox with one right option).
            lines.append(f"  {attempt.label}: {shown}: every answer blank, not kept (STACK refuses an empty test)")
            continue
        if not stable:
            varying = "; ".join(sorted({_describe(o) for o in outcomes}))
            lines.append(f"  {attempt.label}: {shown}: changes with the variant ({varying}), not kept as a test case")
            continue
        lines.append(f"  {attempt.label}: {shown}: {_describe(outcomes[0])}"
                     + (f" on all {len(per_seed)} variants" if len(per_seed) > 1 else ""))
        new_cases.append((attempt, outcomes[0]))
        kept.append(attempt.label)
    numbers = [int(n) for n in _TESTCASE.findall(without_unchecked) if n.isdigit()]
    start = max(numbers, default=0) + 1
    node_notes = frozenset(_node_notes(model))
    full_routes = checks_full_routes(xml)
    blocks = [_qtest_xml(start + i, attempt, prts, display_names, node_notes, full_routes, _as_written(model))
              for i, (attempt, prts) in enumerate(new_cases)]
    observed_xml = without_unchecked.replace("</question>", "\n".join(blocks) + "\n</question>", 1) if blocks else without_unchecked
    table = ""
    if lines:
        table = (f"Answers tried, graded by STACK's engine on {len(seeds)} variant{'s' if len(seeds) != 1 else ''} "
                 "(each kept as a test case when its outcome is the same on every variant). A correct answer written another way should keep its marks unless the plan "
                 "asks for that form; each mistake the plan names should end where the plan says:\n" + "\n".join(lines))
    return Observation(xml=observed_xml, table=table, observed=True, kept=kept, problems=problems, seen=seen_routes,
                       drop_seeds=drop, warnings=warnings, missed_tests=missed_tests)


def with_tests_of(xml: str, answers: list, client) -> tuple:
    """
    (the question with a test for each of `answers`, how many were added). `answers`: [[(input, value)]]. Each test expects
    what STACK gives it now: for answers just put right (agents/analysis_fix.py), so that nobody undoes it unnoticed. Only one whose marking is
    the same on every variant and that no test types already, named for the answer: the reason it was put right told the fault as it was
    before, a paragraph long ("yet STACK gives full marks"), in a test where it no longer is so (T58, 2026-12-31). The model's answers too, when the question has no test at all. An engine
    that can't answer leaves the question as it was.
    """
    from agents.stack_api_client import _as_dict
    try:
        model = parse_question_xml(xml)
        base = next((a for a in attempts(xml) if a.kind == "model"), None)
        if base is None or not answers:
            return xml, 0
        others = dict(base.inputs)
        tried = [base] + [Attempt("an answer put right", [(name, dict(typed).get(name, value)) for name, value in others.items()], "author",
                                  f"Its marking was put right: {', '.join(value for _, value in typed)}"[:120]) for typed in answers]
        display_names = display_variables(model.question_variables.content if model.question_variables else "")
        reply, error = client.test(_observation_xml(xml, tried, [prt.name for prt in model.prts], display_names, _as_written(model)))
        if error is not None or not reply:
            return xml, 0
        seeds = [_as_dict((seed or {}).get("outcomes", {})) for seed in _as_dict(reply.get("results", {})).values()]
        blocks, seen, notes = [], [], frozenset(_node_notes(model))
        first = max((int(n) for n in _TESTCASE.findall(xml) if n.isdigit()), default=0) + 1
        typed_already = {tuple(sorted((name, re.sub(r"\s+", "", value)) for name, value in re.findall(r"<name>([^<]*)</name>\s*<value>([^<]*)</value>", test)))
                         for test in _QTEST.findall(xml)}
        for number, attempt in enumerate(tried, start=_FIRST_CASE):
            per_seed = [_outcome(seed[str(number)]) for seed in seeds if seed.get(str(number))]
            entered, outcomes = [e for e, _ in per_seed], [prts for _, prts in per_seed]
            if (attempt is base and typed_already) or not outcomes or any(o != outcomes[0] for o in outcomes) or entered in seen:
                continue
            if any(status.lower() == "invalid" or not value for one in entered for _, value, status, _ in one):
                continue
            if any(len(_typed(name, value, display_names, _as_written(model))) > LONGEST_TYPED for name, value in attempt.inputs):
                continue
            block = _qtest_xml(first + len(blocks), attempt, outcomes[0], display_names, notes, checks_full_routes(xml), _as_written(model))
            if tuple(sorted((name, re.sub(r"\s+", "", value)) for name, value in re.findall(r"<name>([^<]*)</name>\s*<value>([^<]*)</value>", block))) in typed_already:
                continue
            seen.append(entered)
            blocks.append(block)
    except Exception:  # noqa: BLE001 - a test more is never worth losing the change
        return xml, 0
    return (xml.replace("</question>", "\n".join(blocks) + "\n</question>", 1) if blocks else xml), len(blocks)


def dropped_test_warnings(missed: set, xml: Optional[str]) -> list:
    """
    A warning for the Planner for each (tree, answer test) an earlier round's model answer failed on that the
    draft that passed no longer uses in that tree. Told, never refused (Michele, 2026-11-29: "in that case we
    just notify planner"): on a simple factorising question the model answer was wrong on 3 draws of 10, the
    Author never found why, and passed by swapping FacForm for "the answer is a product", which gave
    x*(2*x+10) full marks; only the students caught it.
    """
    if not missed or not xml:
        return []
    try:
        model = parse_question_xml(xml)
    except Exception:  # noqa: BLE001 - a draft that can't be read has other problems to report
        return []
    used = {prt.name: {node.answer_test.strip() for node in prt.nodes} for prt in model.prts}
    return [f"{prt}: an earlier round's model answers failed its {test} node, and the draft that passed no longer "
            f"uses {test} in {prt}. The fault may have been the model answer, not the test: check that {prt} still "
            "grades what the plan asks." for prt, test in sorted(missed) if prt in used and test not in used[prt]]
