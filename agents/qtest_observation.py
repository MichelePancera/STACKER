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
  mistake equals the right answer.
- What each answer got, as a table for the review (BuildResult.probes).

If the engine can't answer, the draft goes on as it was, minus the Author's
cases with no expectation, which would check nothing.
"""

import re
from dataclasses import dataclass, field
from typing import Optional
from xml.sax.saxutils import escape

from agents.prt_qtest_format import _qtest_input_value, display_variables
from agents.question_model import _unwrap_ct_recipe, parse_question_xml

_FIRST_CASE = 9301
_PROBED_TYPES = {"algebraic", "numerical", "units"}
_FORMS = (
    ("its model answer expanded", "ev(expand({tans}), simp)"),
    ("its model answer factored", "ev(factor({tans}), simp)"),
    ("its model answer simplified", "ev(fullratsimp({tans}), simp)"),
    ("0", "0"),
)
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
_QTEST = re.compile(r"\s*<qtest>.*?</qtest>", re.S)
_TESTCASE = re.compile(r"<testcase>\s*(\S+?)\s*</testcase>")
_ASSIGNED = re.compile(r"(?m)^\s*([A-Za-z_%][A-Za-z0-9_%]*)\s*:(?![:=])")
BY_THE_BUILD = "(tried by the build)"


@dataclass
class Attempt:
    """One set of answers to try: `inputs` [(input, recipe)], named for the table and the test case."""
    label: str
    inputs: list
    kind: str  # "model", "author" (a QTEST with no EXPECT) or "probe"
    description: str = ""
    keep: bool = True  # False: tried, but a test case already submits it, so it isn't kept twice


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


def _model_recipe(item) -> str:
    """What a student types to give the model answer of `item`, per input type (written in any case: `Parsons`)."""
    tans, kind = item.tans.strip(), item.type.strip().lower()
    if kind in ("radio", "dropdown"):
        return f"first(mcq_correct({tans}))"
    if kind == "checkbox":
        return f"mcq_correct({tans})"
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


def _model_answer_typed(item, question_variables: str) -> str:
    """The model answer as the build types it: a blank box where it is the empty string (only possible when `""` is written)."""
    recipe = _model_recipe(item)
    if '""' in (question_variables or "") and item.type.strip().lower() in _PROBED_TYPES:
        return _TYPED_BLANK.format(tans=recipe)
    return recipe


def _reads(text: str, name: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text or ""))


def attempts(xml: str) -> list:
    """The answers worth trying on this draft, model answers first."""
    model = parse_question_xml(xml)
    graded = [item for item in model.inputs if item.tans.strip() and item.type.strip().lower() != "notes"]
    variables = model.question_variables.content if model.question_variables else ""
    model_answers = [(item.name, _model_answer_typed(item, variables)) for item in graded if _model_recipe(item)]
    if not model_answers or not model.prts:
        return []
    found = [Attempt("the model answers", model_answers, "model", "The model answers")]
    for case in model.qtests:
        if not case.expected:
            label = f"your QTEST {case.testcase}" + (f" ({case.description})" if case.description else "")
            found.append(Attempt(label, [(n, _unwrap_ct_recipe(v)) for n, v in case.inputs], "author", case.description))
    question_variables = set(_ASSIGNED.findall(model.question_variables.content if model.question_variables else ""))
    for item in graded:
        prts = [prt for prt in model.prts
                if _reads(prt.feedback_variables, item.name) or any(_reads(n.sans, item.name) for n in prt.nodes)]
        if not prts:
            continue
        others = [(name, recipe) for name, recipe in model_answers if name != item.name]
        forms = _FORMS if item.type.strip().lower() in _PROBED_TYPES else _NEAR_MISSES.get(item.type.strip().lower(), ())
        for label, recipe in forms:
            found.append(Attempt(f"{item.name}: {label}", [(item.name, recipe.format(tans=item.tans.strip()))] + others,
                                 "probe", f"{item.name}: {label} {BY_THE_BUILD}"))
        # Each question variable a node compares this input with: a mistake the plan names.
        mistakes = []
        for prt in prts:
            for node in prt.nodes:
                tans = node.tans.strip()
                if (node.sans.strip() == item.name and tans != item.tans.strip()
                        and tans in question_variables and tans not in mistakes):
                    mistakes.append(tans)
        for mistake in mistakes:
            found.append(Attempt(f"{item.name} = {mistake}", [(item.name, mistake)] + others,
                                 "probe", f"{item.name} = {mistake} {BY_THE_BUILD}"))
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


def _observation_xml(xml: str, tried: list, prt_names: list, display_names: frozenset) -> str:
    """The question on the check's variants, its test cases replaced by one per attempt (placeholder expectations)."""
    from agents.stack_api_client import explicit_specificfeedback, with_check_seeds
    question = with_check_seeds(explicit_specificfeedback(_QTEST.sub("", xml)))
    blocks = []
    for number, attempt in enumerate(tried, start=_FIRST_CASE):
        inputs = "".join(
            f"\n  <testinput>\n    <name>{name}</name>\n    <value>{escape(_qtest_input_value(value, display_names))}</value>\n  </testinput>"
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
        prts[prt] = None if score is None else (round(score, 3), round(_as_float((result or {}).get("penalty")) or 0.0, 3),
                                                notes[-1] if notes else "")
    return entered, prts


def _expected_xml(prt: str, outcome) -> str:
    """One <expected> block: the observed outcome, or NULL when the PRT didn't run (the input refused the value)."""
    if outcome is None:
        score, penalty, note = "", "", "NULL"
    else:
        score, penalty, note = f"{outcome[0]:.7f}", f"{outcome[1]:.7f}", outcome[2]
    return (f"  <expected>\n    <name>{prt}</name>\n    <expectedscore>{score}</expectedscore>\n"
            f"    <expectedpenalty>{penalty}</expectedpenalty>\n    <expectedanswernote>{escape(note)}</expectedanswernote>\n"
            f"  </expected>")


def _qtest_xml(number: int, attempt: Attempt, prts: dict, display_names: frozenset) -> str:
    lines = ["<qtest>", f"  <testcase>{number}</testcase>"]
    if attempt.description:
        lines.append(f"  <description>{escape(attempt.description)}</description>")
    for name, value in attempt.inputs:
        lines.append(f"  <testinput>\n    <name>{name}</name>\n    <value>{escape(_qtest_input_value(value, display_names))}</value>\n  </testinput>")
    for prt, outcome in sorted(prts.items()):
        lines.append(_expected_xml(prt, outcome))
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
    names = [item.name for item in model.inputs]
    required = []
    for prt in model.prts:
        texts = [prt.feedback_variables] + [node.sans for node in prt.nodes] + [node.tans for node in prt.nodes]
        read = {name for name in names if any(_reads(text, name) for text in texts)}
        if read <= answered:
            required.append(prt.name)
    return required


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


def _describe(prts: dict) -> str:
    return ", ".join(f"{prt} {'did not run' if o is None else f'{o[0]:g}'}" + (f" ({o[2]})" if o and o[2] else "")
                     for prt, o in sorted(prts.items()))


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
        reply, error = client.test(_observation_xml(xml, tried, prt_names, display_names))
    except Exception:  # noqa: BLE001 - an engine that can't answer leaves the draft as it was
        return Observation(xml=without_unchecked)
    if error is not None or not reply or reply.get("isupgradeerror"):
        return Observation(xml=without_unchecked)
    from agents.stack_api_client import _as_dict
    seeds = _as_dict(reply.get("results", {}))
    lines, new_cases, kept, seen_entered, problems = [], [], [], set(), []
    must_score = _prts_answered_by_model(model)
    parsons_inputs = {item.name for item in model.inputs if item.type.strip().lower() == "parsons"}
    for number, attempt in enumerate(tried, start=_FIRST_CASE):
        per_seed, raw = [], []
        for seed_result in seeds.values():
            case = _as_dict((seed_result or {}).get("outcomes", {})).get(str(number))
            if case:
                per_seed.append(_outcome(case))
                raw.append(str(case))  # every note of the route, not only the last: what a hint reads
        if not per_seed:
            continue
        entered = tuple(e for e, _ in per_seed)
        if attempt.kind == "probe" and entered in seen_entered:
            continue  # the same answer as one already tried (an expanded form that was already expanded)
        seen_entered.add(entered)
        # The values as typed on the first variant: the one input a probe varies, all of them otherwise.
        varied = {attempt.inputs[0][0]} if attempt.kind == "probe" else {n for n, _ in attempt.inputs}
        shown = ", ".join(f"{name} = {_shown(name, value, parsons_inputs, attempt.kind != 'probe')}"
                          for name, value, _, _ in per_seed[0][0]
                          if name in varied)
        invalid = [f"{name} ({errors or 'invalid'})" for name, _, status, errors in per_seed[0][0]
                   if status.lower() == "invalid" and name in varied]
        outcomes = [prts for _, prts in per_seed]
        stable = all(o == outcomes[0] for o in outcomes)
        if attempt.kind == "model":
            # Full marks on every variant from each PRT whose inputs all have a
            # model answer (not one reading a notes box), or the round fails, as
            # it always has. A PRT missing from the outcome did not run: that
            # counts too (2026-10-22: a runtime error left no outcome at all,
            # and an empty outcome had passed as full marks).
            short = [f"variant {seed}: {_describe({p: prts.get(p) for p in must_score})}"
                     for seed, (_, prts) in zip(seeds, per_seed)
                     if any(prts.get(p) is None or prts[p][0] != 1.0 for p in must_score)]
            if invalid or short:
                problem = "The model answers don't get full marks"
                problem += f": the input refuses {', '.join(invalid)}" if invalid else ""
                problem += f"; {'; '.join(short[:3])}" if short else ""
                errors = _runtime_errors(seeds)
                problem += f". The engine reported: {errors}" if errors and not any(prts for _, prts in per_seed) else ""
                problem += ". Fix the model answer or the grading."
                typed_blank = {name for name, recipe in attempt.inputs if "then EMPTYANSWER else" in recipe}
                if any(name in typed_blank and value in ("", "EMPTYANSWER")
                       for seed_entered in entered for name, value, _, _ in seed_entered):
                    problem += _BLANK_HINT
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
        if invalid and attempt.kind == "probe":
            lines.append(f"  {attempt.label}: {shown}: the input refuses it ({'; '.join(invalid)}), not kept")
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
    blocks = [_qtest_xml(start + i, attempt, prts, display_names) for i, (attempt, prts) in enumerate(new_cases)]
    observed_xml = without_unchecked.replace("</question>", "\n".join(blocks) + "\n</question>", 1) if blocks else without_unchecked
    table = ""
    if lines:
        table = (f"Answers tried, graded by STACK's engine on {len(seeds)} variant{'s' if len(seeds) != 1 else ''} "
                 "(each kept as a test case when its outcome is the same on every variant). A correct answer written another way should keep its marks unless the plan "
                 "asks for that form; each mistake the plan names should end where the plan says:\n" + "\n".join(lines))
    return Observation(xml=observed_xml, table=table, observed=True, kept=kept, problems=problems)
