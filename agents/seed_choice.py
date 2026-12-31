"""
Choosing the variants a randomised question deploys.

WHAT THIS IS (2026-11-05, the Small-steps pipeline, written for any pipeline):
In STACK, a question with deployed seeds shows students only those variants.
So instead of checking seeds 1..10 and failing the build when one of them
breaks (agents/stack_api_client.py, with_check_seeds), code tries many draws
and deploys only the good ones:

- every test case passes on the seed (each named mistake ends on its own
  node, the right answer gets full marks), and
- its question note differs from the notes of the seeds already kept.

STACK's own guidance for AI authors asks for exactly this on every deployed
seed (maths/moodle-qtype_stack issue 1925, agents/stack_essentials.md at
6dae2a2): each wrong answer stays wrong, every diagnostic stays reachable,
and each seed's question note differs from the others'.

WHY: on the bench (571 Small-steps builds on GLM-5.3 Flash, 2026-11-04),
29% of the Maxima author's failures were the grading tests failing on some
variant (a named mistake equal to the answer, or to another mistake, on one
draw), 20% degenerate draws the text author found by reading (two variants
alike), 11% a mistake equal to the answer. The author often couldn't see
why. A bad draw dropped here costs nothing; a question with too few good
draws comes back with exact counts, per test case, of how many candidates
it fails on and why.

What dropping a draw can't fix (found by the review of 2026-11-05, on the bench's own questions):
- the right answer marked wrong on many draws is the question's bug, not a bad draw: B5 (L8-choice) gave
  full marks only when `case = 1`, so deploying the 14 draws where it worked would have stored a question
  that never asks its other two cases. More than RIGHT_ANSWER_SHARE of the draws, and nothing is deployed;
- a test case failing on every draw tried is the grading's or the test's, not the draws' (B69: a
  checkbox mistake on all 40): nothing is said about the draws then (`draw_problems` stays empty);
- a question whose draws give only a handful of different questions (`rand([2,3,4])`), every one of them
  good, deploys them all: fewer than the minimum is all there is (as _mistake_collisions in
  agents/small_steps.py lets a sheet of 12 combinations or fewer repeat, B24, loop 13).

choose_seeds() takes the question's XML and a STACK-API client (anything
with .test(xml) and .render(xml), as agents/stack_api_client.py's
StackApiClient). It never changes anything but the deployed seeds.
"""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

from agents.moodle_import_defaults import explicit_specificfeedback
from agents.question_model import parse_question_xml
from agents.stack_api_client import (
    CHECK_SEEDS, NULL_NOTE, TEST_CALLS_AT_ONCE, _DEPLOYED_SEED, _QUESTION_VARIABLES, _as_dict, _as_float,
    _observed_notes, _prt_mismatched, _xml_with_one_test, answer_note_matches, qtest_descriptions,
)


# How many draws are tried, and how few good ones are still enough to deploy (2026-11-05: the check's 10
# kept, at least 5). Fewer than MIN_GOOD good draws means the question's randomisation itself is the
# problem, which is the Maxima author's to fix. 40 were tried at first; the first bench run with it showed
# the local Maxima using 15 of the machine's 20 threads with eight builds at once, and Michele: "non vedo
# nulla di male a fare 20 seed" (the first measure, M1, still ran with 40).
CANDIDATE_SEEDS = 20
MIN_GOOD = 5

# The first round of tries: the seeds to keep and a few spare. A question whose draws mostly pass needs no
# more, and testing 40 seeds where 15 do is most of the time (B58, 14 test cases: 24 s for 40 seeds on the
# local STACK-API, 2026-11-05). The result is the same either way: a seed's verdict depends only on itself
# and on the notes of the seeds before it.
SPARE_SEEDS = 5

# The right answer may be marked wrong on a few draws, which are dropped (a zero drawn in -3..3 is 1 in 7);
# on more than a quarter of the draws tried, it is the answer's or the grading's bug and nothing is deployed
# (the review of 2026-11-05: B5's on 26 of 40, B51's on 14 of 40, both kept their lucky draws).
RIGHT_ANSWER_SHARE = 0.25
# Said after the counts of such a test case. DRAFT for Michele: a model reads it (the grading's fix).
RIGHT_ANSWER_TOO_OFTEN = ("On that many variants it isn't a bad draw: the model answer or the grading is wrong "
                          "for those values, and leaving them out would hide it.")

# A draw in the question variables: rand, rand_with_step, rand_selection, random_permutation..., or the seed
# itself (`angles[1+mod(stack_seed,5)]`, B24); comments taken out first, so `/* nothing random */` is not one.
_DRAWS = re.compile(r"\brand\w*\s*\(|\bstack_seed\b")


def variants_of(xml: str):
    """How many variants a question has deployed, 0 when it draws values and has none; None when it is the same for everybody (the bank's list, T56, 2026-12-31)."""
    variables = re.search(r"<questionvariables>(.*?)</questionvariables>", xml, re.S)
    if not variables or not _DRAWS.search(re.sub(r"/\*.*?\*/", "", variables[1], flags=re.S)):
        return None
    return len(re.findall(r"<deployedseed>", xml))
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_QTEST = re.compile(r"<qtest>(.*?)</qtest>", re.S)


@dataclass
class SeedChoice:
    """
    What choose_seeds found.

    `xml`: the question with exactly the kept seeds deployed; None when fewer than the minimum were good
    (or the variants could not be tested). Unchanged for a question with nothing random (then `kept` is
    empty: there is nothing to choose).
    `kept`: the good seeds in seed order (when `xml` is None, the good ones found, too few to deploy).
    `dropped`: {seed: why it isn't deployed, in plain words}.
    `problems`: empty when `xml` is set; otherwise everything found, with counts.
    `draw_problems`: the part of `problems` other draws can fix (the author's question variables): the counts
    of the test cases that fail on some draws only, and repeated notes. Empty when a test case fails on
    every draw tried, as then no draw can be judged yet, or when the draws aren't what is wrong.
    `grading_problems`: the right answer marked wrong on more than RIGHT_ANSWER_SHARE of the draws, a line
    per test case naming its PRT: the question's bug, to fix whatever is deployed.
    `seconds`: how long the choice took.
    """
    xml: Optional[str]
    kept: list = field(default_factory=list)
    dropped: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)
    draw_problems: list = field(default_factory=list)
    grading_problems: list = field(default_factory=list)
    seconds: float = 0.0


def is_randomised(xml: str) -> bool:
    """
    Does the question draw anything? A call that draws (rand, rand_with_step, random_permutation...) or the
    seed itself (stack_seed), outside comments. Wider than with_check_seeds' "rand" anywhere, on purpose (the
    review of 2026-11-05): a fixed question whose comment says "rand" has nothing to choose, and one that
    varies through stack_seed alone (B24, the 45 degree draw on 8 of 40) has.
    """
    variables = _QUESTION_VARIABLES.search(xml or "")
    return bool(variables and _DRAWS.search(_COMMENT.sub("", variables.group(1))))


def _full_marks_cases(xml: str) -> set:
    """The test cases that expect full marks on every PRT they name: the right answer, also by follow-through."""
    found = set()
    for block in _QTEST.findall(xml or ""):
        number = re.search(r"<testcase>\s*(.*?)\s*</testcase>", block, re.S)
        scores = [_as_float(score) for score in re.findall(r"<expectedscore>\s*(.*?)\s*</expectedscore>", block, re.S)]
        if number and scores and all(score == 1.0 for score in scores):
            found.add(number.group(1).strip())
    return found


def with_deployed_seeds(xml: str, seeds: list) -> str:
    """The question with exactly `seeds` deployed, one per line before </question>; any it had are taken out."""
    base = _DEPLOYED_SEED.sub("", xml)
    lines = "".join(f"\n<deployedseed>{seed}</deployedseed>" for seed in seeds)
    return base.replace("</question>", lines + "\n</question>", 1)


# "Variant 1 with these values", as STACK's own guide to systematic deployment writes one: [p,q]: if stack_seed = 1 then [2,3] else ...
_GIVEN_FIRST = re.compile(r"\bstack_seed\s*=\s*1\b(?!\s*\.\d)")


def _given_first(xml: str) -> bool:
    variables = _QUESTION_VARIABLES.search(xml or "")
    return bool(variables and _GIVEN_FIRST.search(_COMMENT.sub("", variables.group(1))))


def deploy_checked_seeds(xml: str, client) -> str:
    """
    The question with the variants its check just tested deployed, for a build that passed (issue #60,
    2026-11-24). STACK shows students only deployed variants; with none, each student gets a draw nobody
    tested. The check (agents/stack_api_client.py, with_check_seeds) has just run every test case on seeds
    1..CHECK_SEEDS, and the right answer failing on any of them already failed the build, so those seeds
    are deployed as they are: none is dropped for failing (that is choose_seeds, Small steps' last resort,
    marked with a [[todo]] block). Only a seed whose question note repeats an earlier one is left out, as
    STACK's own guidance asks (each deployed variant's note differs). Unchanged when the question already
    has deployed seeds or draws nothing, and when STACK can't show the variants (as before this existed).
    """
    if "<deployedseed>" in (xml or "") or not is_randomised(xml):
        # Values given for the first variant, by a change to a question that had its variants: seed 1 leads them.
        seeds = _DEPLOYED_SEED.findall(xml or "")
        return with_deployed_seeds(xml, ["1", *(s for s in seeds if s != "1")]) if seeds and seeds[0] != "1" and _given_first(xml) else xml
    seeds = [str(seed) for seed in range(1, CHECK_SEEDS + 1)]
    try:
        notes = _notes(explicit_specificfeedback(xml), seeds, client)
    except Exception:  # noqa: BLE001 - deploying seeds never fails a build that passed: it stays as it was
        return xml
    kept, seen = [], set()
    for seed in seeds:
        told_apart = notes.get(seed, (None,))[0]
        if told_apart is None or told_apart in seen:
            continue
        seen.add(told_apart)
        kept.append(seed)
    if not kept:
        return xml
    # The page, the preview and the lists show the first one: x^2 - 2 where x^2 + bx + c was asked for read as "not done",
    # three times over (T08, 2026-12-31). So the variant that shows the most terms comes first; the others stay in order.
    # Unless the first one's values were given by the teacher (T36, 2026-12-31: promised x^2+5x+6 first, shown x^2+8x+15).
    fullest = "1" if _given_first(xml) and "1" in kept else max(kept, key=lambda seed: notes[seed][2])
    return with_deployed_seeds(xml, [fullest, *(seed for seed in kept if seed != fullest)])


def _terms(shown: str) -> int:
    """How many letters and numbers the formulas of a rendered question hold: a coefficient that came out 0 takes its term with it."""
    formulas = re.findall(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", shown, re.S)
    return sum(len(re.findall(r"\d+|(?<![\\A-Za-z])[A-Za-z]", one or two)) for one, two in formulas)


def choose_seeds(xml: str, client, candidates: int = CANDIDATE_SEEDS, keep: int = CHECK_SEEDS,
                 minimum: int = MIN_GOOD) -> SeedChoice:
    """
    Try seeds 1..`candidates`, keep the first `keep` good ones in seed order (see the module docstring for
    "good"), and deploy them when there are at least `minimum`. Never raises: a client that errors or can't
    be reached comes back as a problem with xml None.
    """
    started = time.monotonic()
    if not is_randomised(xml):
        return SeedChoice(xml=xml, seconds=round(time.monotonic() - started, 2))
    try:
        choice = _choose(xml, client, candidates, keep, minimum)
    except Exception as error:  # noqa: BLE001 - a choice that can't run says so; it never stops the caller
        choice = SeedChoice(xml=None, problems=[f"The variants could not be chosen: {error}"])
    choice.seconds = round(time.monotonic() - started, 2)
    return choice


# --- The choice -------------------------------------------------------------------------------------

class _CannotTest(Exception):
    """The engine couldn't say: no verdict on any seed is possible, so nothing is chosen."""


def _choose(xml: str, client, candidates: int, keep: int, minimum: int) -> SeedChoice:
    # What is tested is what check_question tests: with an explicit <specificfeedback>, without which a
    # [[lang]] question's tests are skipped (explicit_specificfeedback, 2026-10-02). What is returned is
    # the question as it came, with only its seeds changed.
    tested = explicit_specificfeedback(_DEPLOYED_SEED.sub("", xml))
    reader = _Reader(tested)
    full_marks = _full_marks_cases(tested)
    seeds = list(range(1, candidates + 1))
    first = keep + SPARE_SEEDS
    batches = [batch for batch in (seeds[:first], seeds[first:]) if batch]

    failures = {}        # seed -> [(test case or "", why)], [] when every test case passes
    notes = {}           # seed -> (what tells variants apart, the note as shown)
    kept, dropped, tried = [], {}, []
    owner = {}           # a kept note -> the seed that holds it
    try:
        for batch in batches:
            failures.update(_test_failures(tested, batch, client, reader))
            tried += batch
            passing = [seed for seed in batch if not failures[seed]]
            notes.update(_notes(tested, passing, client))
            for seed in batch:
                if failures[seed]:
                    dropped[seed] = "; ".join(why for _case, why in failures[seed])
                elif notes[seed][0] is None:
                    dropped[seed] = notes[seed][1]   # STACK couldn't show it
                elif notes[seed][0] in owner:
                    dropped[seed] = f"same question note as seed {owner[notes[seed][0]]}"
                elif len(kept) < keep:
                    kept.append(seed)
                    owner[notes[seed][0]] = seed
                else:
                    dropped[seed] = f"not needed: the first {keep} good variants are kept"
            # Enough kept, stop; unless the right answer was marked wrong somewhere: then every candidate is
            # tried, so its share (RIGHT_ANSWER_SHARE) is counted on all of them, the same way every time.
            right_failed = any(case in full_marks for seed in tried for case, _why in failures[seed])
            if len(kept) >= keep and not right_failed:
                break
    except _CannotTest as error:
        return SeedChoice(xml=None, problems=[str(error)])
    for seed in seeds:
        if seed not in tried:
            dropped[seed] = f"not tried: {keep} good variants came before it"
    dropped = dict(sorted(dropped.items()))

    by_case = {}   # test case -> {why: [seeds]}, in the order first met
    for seed in tried:
        for case, why in failures.get(seed, []):
            by_case.setdefault(case, {}).setdefault(why, []).append(seed)
    failing = {case: len({seed for seeds in reasons.values() for seed in seeds}) for case, reasons in by_case.items()}
    wrong_right = {case for case in by_case if case in full_marks and failing[case] > RIGHT_ANSWER_SHARE * len(tried)}
    # Every draw tried passes every test case and STACK showed each: fewer than the minimum kept means the
    # draws give only that many different questions, all good, and all of them are deployed.
    only_repeats = all(not failures[seed] and notes.get(seed, (None,))[0] is not None for seed in tried)

    if not wrong_right and kept and (len(kept) >= minimum or only_repeats):
        return SeedChoice(xml=with_deployed_seeds(xml, kept), kept=kept, dropped=dropped)
    problems, draw_problems, grading_problems = _explain(
        tested, client, tried, kept, minimum, failures, notes, reader, by_case, failing, wrong_right)
    return SeedChoice(xml=None, kept=kept, dropped=dropped, problems=problems, draw_problems=draw_problems,
                      grading_problems=grading_problems)


def _explain(tested: str, client, tried: list, kept: list, minimum: int, failures: dict, notes: dict,
             reader: "_Reader", by_case: dict, failing: dict, wrong_right: set) -> tuple:
    """
    (problems, draw_problems, grading_problems), see SeedChoice: the exact picture for the author. How many
    of the tried variants each test case fails on, grouped by why, with the drawn values of the first one
    (its question note), so the draws to exclude can be seen.
    """
    header = (f"Only {len(kept)} of the {len(tried)} variants tried can be shown to students (every test "
              f"case passes on them and their question notes differ); at least {minimum} are needed.")
    examples = [seeds[0] for reasons in by_case.values() for seeds in reasons.values()]
    shown = _notes(tested, [seed for seed in dict.fromkeys(examples) if seed not in notes], client)
    shown.update(notes)
    lines = {}   # test case -> its counts
    for case in sorted(by_case, key=_case_order):
        reasons = by_case[case]
        parts = []
        for why, seeds in reasons.items():
            told, note = shown.get(seeds[0], (None, ""))[:2]
            note = note if told is not None else ""
            example = f"seed {seeds[0]}" + (f", {_shown(note)}" if note else "")
            parts.append(f"{why}" + (f", on {len(seeds)}" if len(reasons) > 1 else "") + f" (e.g. {example})")
        what = f"Test case {case} ({reader.descriptions.get(case) or 'no description'})" if case else "The engine"
        lines[case] = f"{what} fails on {failing[case]} of {len(tried)} variants: " + "; ".join(parts) + "."
        if case in wrong_right:
            lines[case] += " " + RIGHT_ANSWER_TOO_OFTEN
    extra = []   # what else keeps draws out: variants STACK couldn't show, notes that repeat
    unseen = [seed for seed in tried if not failures.get(seed) and notes.get(seed, (None,))[0] is None]
    if unseen:
        extra.append(f"STACK couldn't show {len(unseen)} of the variants that pass every test: "
                     + notes[unseen[0]][1] + ".")
    passing = [seed for seed in tried if not failures.get(seed) and notes.get(seed, (None,))[0] is not None]
    distinct = len({notes[seed][0] for seed in passing})
    if distinct < len(passing):
        repeats = len(passing) - distinct
        verb = "repeats" if repeats == 1 else "repeat"
        extra.append(f"{repeats} of the {len(passing)} variants that pass every test {verb} an earlier one's "
                     f"question note: they give only {distinct} different questions. Draw each value from a "
                     "wider range or more values.")

    too_few = len(kept) < minimum
    problems = ([header] if too_few else []) + list(lines.values()) + extra
    grading_problems = [lines[case] for case in lines if case in wrong_right]
    # Other draws help only when some draws pass the test cases that fail: one failing on every draw tried
    # is the grading's or the test's (B69), and the draws can be judged once it passes somewhere.
    everywhere = any(count == len(tried) for count in failing.values())
    by_draw = [lines[case] for case in lines if case not in wrong_right]
    draw_problems = [header] + by_draw + extra if too_few and not everywhere and (by_draw or extra) else []
    return problems, draw_problems, grading_problems


def _case_order(case: str) -> tuple:
    """Test cases in number order; the engine's own complaints (no test case) last."""
    return (0, int(case), "") if case.isdigit() else (1, 0, case)


# --- Running the tests ------------------------------------------------------------------------------

def _test_failures(tested: str, batch: list, client, reader: "_Reader") -> dict:
    """
    {seed: [(test case, why)]} for the seeds in `batch`, [] where every test case passes. A failure that
    goes away when its test case runs alone is the test runner mixing test cases up, not the question
    (check_question's "RE-RUN EACH BLOCKING FAILURE ALONE", U07.10, 2026-09-30), so it doesn't count. Unlike
    check_question, every mismatch counts here, a wrong answer's too: on a deployed seed each named mistake
    must end on its own node. Raises _CannotTest when the engine can't say.
    """
    data, error = client.test(with_deployed_seeds(tested, batch))
    if error is not None:
        raise _CannotTest(f"The variants could not be tested: {error}")
    data = data or {}
    if data.get("isupgradeerror"):
        reason = re.sub(r"<[^>]+>", "", str(data.get("messages", ""))).strip()
        raise _CannotTest("STACK reported an upgrade/validation error and did not run the test cases"
                          + (f": {reason}" if reason else "."))
    results = _as_dict(data.get("results", {}))
    has_tests = "<qtest>" in tested
    if has_tests and not results:
        raise _CannotTest("The question has test cases but STACK returned no results: the tests did not run.")

    failed = {}       # seed -> {test case: its outcome}
    found = {}        # seed -> [(test case, why)]
    for seed in batch:
        result = _as_dict(results.get(str(seed)))
        if has_tests and not result:
            found[seed] = [("", "STACK returned no test result for it")]
            continue
        cases = {str(case): _as_dict(outcome) for case, outcome in _as_dict(result.get("outcomes", {})).items()
                 if not _as_dict(outcome).get("passed", True)}
        if (result.get("fails") or 0) and not cases:
            message = re.sub(r"<[^>]+>", "", str(result.get("messages", "") or "")).strip()
            found[seed] = [("", "STACK says a test case failed but not which"
                            + (f" ({_cut(message)})" if message else ""))]
            continue
        failed[seed] = cases
        found[seed] = []

    alone = _rerun_alone(tested, failed, client)
    for seed, cases in failed.items():
        for case, outcome in cases.items():
            if (seed, case) in alone and alone[(seed, case)] is None:
                continue   # passes alone: the runner's mix-up, not the question
            found[seed] += [(case, why) for why in reader.why_failed(case, alone.get((seed, case)) or outcome)]
    return found


def _rerun_alone(tested: str, failed: dict, client) -> dict:
    """
    {(seed, test case): None when it passes alone, else its outcome alone}, for each failed pair the
    re-run could read; a pair it couldn't read is left out, so its first failure stands (fail closed).
    """
    seeds_by_case = {}
    for seed, cases in failed.items():
        for case in cases:
            seeds_by_case.setdefault(case, []).append(seed)

    def run(item):
        case, seeds = item
        named = [str(seed) for seed in seeds]
        return case, seeds, client.test(_xml_with_one_test(with_deployed_seeds(tested, named), case, named))

    found = {}
    with ThreadPoolExecutor(max_workers=TEST_CALLS_AT_ONCE) as pool:
        for case, seeds, (data, error) in pool.map(run, seeds_by_case.items()):
            if error is not None or not data or data.get("isupgradeerror"):
                continue
            results = _as_dict(data.get("results", {}))
            for seed in seeds:
                outcome = _as_dict(_as_dict(_as_dict(results.get(str(seed))).get("outcomes", {})).get(case))
                if outcome:
                    found[(seed, case)] = None if outcome.get("passed", False) else outcome
    return found


def _notes(tested: str, seeds: list, client) -> dict:
    """
    {seed: (what tells it apart, the question note as a reader sees it, how many terms it shows)} from a render of each seed, four
    at a time. The note says which values were drawn; one left empty falls back on the question as shown,
    so two variants still differ only when what the student reads differs. A seed STACK can't render gets
    (None, why); an unreachable API raises _CannotTest.
    """
    written = re.search(r"<questionnote\b[^>]*>\s*<text>(.*?)</text>", tested, re.S)
    has_note = bool(written and re.sub(r"<!\[CDATA\[|\]\]>", "", written.group(1)).strip())

    def render(seed):
        return seed, client.render(with_deployed_seeds(tested, [seed]))

    found = {}
    with ThreadPoolExecutor(max_workers=TEST_CALLS_AT_ONCE) as pool:
        for seed, (data, error) in pool.map(render, seeds):
            if error is not None or not data:
                if error and "Could not reach" in error:
                    raise _CannotTest(f"The variants could not be shown: {error}")
                found[seed] = (None, f"STACK couldn't show this variant: {_cut(error or 'no reply')}")
                continue
            # An empty note comes back as STACK's own sentence asking for one, the same for every seed.
            note = _plain(data.get("questionnote", "")) if has_note else ""
            found[seed] = (note or "text: " + _plain(data.get("questionrender", "")), note, _terms(data.get("questionrender", "")))
    return found


def variants_shown(xml: str, client, most: int = 12) -> dict:
    """
    The variants a question deploys, as its question note tells them apart, for whoever wrote it by hand (tester T27, 2026-12-29:
    "see all the deployed variants' notes at once, to confirm they differ"). {"variants": [{"seed", "note"}], "alike": [[seeds that
    come out the same]]}, of the first `most`; nothing when it deploys fewer than two, or STACK can't show them.
    """
    seeds = list(dict.fromkeys(int(s) for s in re.findall(r"<deployedseed>\s*(\d+)\s*</deployedseed>", xml)))[:most]
    if len(seeds) < 2:
        return {"variants": [], "alike": []}
    try:
        found = _notes(xml, seeds, client)
    except _CannotTest:
        return {"variants": [], "alike": []}
    same: dict = {}
    for seed in seeds:
        if found[seed][0] is not None:
            same.setdefault(found[seed][0], []).append(seed)
    return {"variants": [{"seed": seed, "note": _shown(found[seed][1])[:200]} for seed in seeds], "alike": [group for group in same.values() if len(group) > 1]}


# --- Saying why, in plain words ---------------------------------------------------------------------

class _Reader:
    """
    Reads the question once, to say why a test case failed: which node of which PRT each answer note
    belongs to, and what each test case tries (its description: "The mistake m1_1: ...", Small steps'
    qtest_blocks).
    """

    def __init__(self, xml: str):
        self.descriptions = qtest_descriptions(xml)
        self.nodes = {}   # (prt, answer note) -> (node, "T" or "F", is the node its PRT's first)
        try:
            model = parse_question_xml(xml)
        except ValueError:
            return
        for prt in model.prts:
            for position, node in enumerate(prt.nodes):
                for branch, label in ((node.true_branch, "T"), (node.false_branch, "F")):
                    if branch.answer_note:
                        self.nodes[(prt.name, branch.answer_note.strip())] = (node, label, position == 0)

    def why_failed(self, case: str, outcome: dict) -> list:
        """One plain line per PRT that went otherwise than the test case expects."""
        mistake = re.match(r"The mistake (\w+)", self.descriptions.get(case, ""))
        inputs = _as_dict(outcome.get("inputs", {}))
        invalid = [f"{name}{': ' + _cut(str(detail.get('errors'))) if _as_dict(detail).get('errors') else ''}"
                   for name, detail in inputs.items()
                   if str(_as_dict(detail).get("inputstatus", "")).strip().lower() == "invalid"]
        lines = []
        for prt, prt_outcome in _as_dict(outcome.get("outcomes", {})).items():
            prt_outcome = _as_dict(prt_outcome)
            if not _prt_mismatched(prt_outcome):
                continue
            expected_score = _as_float(prt_outcome.get("expectedscore"))
            subject = (f"the mistake {mistake.group(1)}" if mistake
                       else "the right answer" if expected_score == 1.0 else f"test case {case}")
            lines.append(self._why(prt, prt_outcome, subject, invalid))
        return lines or [f"test case {case} failed without STACK saying where"]

    def _why(self, prt: str, outcome: dict, subject: str, invalid: list) -> str:
        expected_note = str(outcome.get("expectedanswernote", "") or "").strip()
        notes = outcome.get("prtanswernotes")
        notes = [str(n).strip() for n in notes] if isinstance(notes, list) else _observed_notes(outcome)
        if expected_note == NULL_NOTE:
            return f"{subject} should be refused by its box, and the box took it ({prt} ran)"
        if invalid:
            return f"{subject} is not a valid answer in its box ({'; '.join(invalid)})"
        if not notes:
            return f"{subject} didn't run {prt} (a box left empty or refused)"
        score = _as_float(outcome.get("score"))
        expected_score = _as_float(outcome.get("expectedscore"))
        ended = next((self.nodes[(prt, note)] for note in reversed(notes) if (prt, note) in self.nodes), None)
        if ended is None:
            return f"{subject} ended at {notes[-1]} on {prt}, expected {expected_note or 'another node'}"
        node, branch, first = ended
        where = f"{subject} ends on node {node.index} of {prt}"
        if expected_score == 1.0 and score != 1.0:
            return f"{subject} scored {_number(score)} on {prt}: it ends on node {node.index}, {branch} branch"
        if answer_note_matches(expected_note, notes):   # the right node: the score or the penalty differs
            return (f"{subject} scored {_number(score)} with penalty {_number(_as_float(outcome.get('penalty')))}"
                    f" on {prt}, expected {_number(expected_score)} with penalty "
                    f"{_number(_as_float(outcome.get('expectedpenalty')))}")
        if branch == "T":
            named = re.match(r"The mistake (\w+)", node.description or "")
            if first and _as_float(node.true_branch.score) == 1.0:   # Small steps' node 0: is it right?
                return f"{where}: it equals the answer under {node.answer_test}"
            if named and f"the mistake {named.group(1)}" != subject:
                return f"{where}: it equals the mistake {named.group(1)} under {node.answer_test}"
            if re.search(r"earlier answer|follow", node.description or "", re.I):
                return f"{where}: it counts as right from the student's own earlier answer"
        elif not node.false_branch.next_node.strip() or node.false_branch.next_node.strip() == "-1":
            return (f"{where}, false branch: it matches none of the nodes, so it scores {_number(score)} "
                    "with the general hint")
        return f"{where}, {branch} branch, expected {expected_note or 'another node'}"


def _plain(html) -> str:
    """Text without tags or \\( \\) around the maths, on one line: a question note as a reader sees it."""
    text = html if isinstance(html, str) else str(html or "")
    return " ".join(re.sub(r"<[^>]+>|\\[()]", "", text).split())


def _shown(note: str) -> str:
    """A note for reading: `a = {-3}` as `a = -3` (STACK wraps each drawn value in braces); LaTeX keeps its own."""
    return re.sub(r"(?<![A-Za-z}])\{([^{}\\]*)\}", r"\1", note)


def _number(value: Optional[float]) -> str:
    if value is None:
        return "none"
    return str(int(value)) if value == int(value) else f"{value:g}"


def _cut(text: str, limit: int = 160) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


# --- The last resort: choosing the variants, marked in the question ---------------------------------
# Michele, 2026-11-05: leaving out the variants that don't work "funziona, però significa che non scriviamo un
# buon codice, quindi deve essere proprio un'ultima spiaggia e probabilmente deve essere segnalata nella
# domanda". So the build first sends the failing draws to the Maxima author to fix; only when they fail again,
# or on the check's last round, does code deploy the good variants, and the question says so in a STACK todo
# block: never shown to students, flagged by STACK's bulk tester, listed on its question dashboard
# (doc/en/Authoring/Question_blocks/Static_blocks.md).
TODO_TAG = "variants-chosen-by-code"
# DRAFT for Michele: what the Maxima author is told the first time some draws break the question.
DRAWS_TO_FIX = ("Change the draws so that every draw works: code chooses the variants students see only as a "
                "last resort, and then marks the question for a person.")
# DRAFT for Michele: the todo a person reads in the question text when code had to choose the variants.
TODO_TEXT = ("Code deployed only seeds {kept}: on {failing} of {tried} draws tried a test failed ({why}). Fix the "
             "random draws so that every draw works, then remove this note and the fixed seeds.")


def failing_draws(choice: SeedChoice) -> dict:
    """seed -> why, for the draws where a test fails: not the ones left out as repeats or as not needed."""
    return {seed: why for seed, why in choice.dropped.items()
            if not why.startswith(("not needed", "not tried", "same question note"))}


def _reasons(failing: dict, shown: int = 3) -> str:
    """The failing draws' reasons, the commonest first, each with how many draws it covers."""
    counts = {}
    for why in failing.values():
        counts[why] = counts.get(why, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:shown]
    return "; ".join(f"{why} ({count} draw{'s' if count != 1 else ''})" for why, count in ranked)


def draws_to_fix(choice: SeedChoice) -> list:
    """What the Maxima author is told about the failing draws, before code would choose: the counts and the ask."""
    failing = failing_draws(choice)
    tried = len(choice.kept) + len([why for why in choice.dropped.values() if not why.startswith("not tried")])
    return [f"On {len(failing)} of {tried} draws tried a test case fails: {_reasons(failing)}.", DRAWS_TO_FIX]


def todo_text(choice: SeedChoice) -> str:
    """The todo's words: plain text, nothing CASText would read as a tag or an injection."""
    failing = failing_draws(choice)
    tried = len(choice.kept) + len([why for why in choice.dropped.values() if not why.startswith("not tried")])
    text = TODO_TEXT.format(kept=", ".join(map(str, choice.kept)), failing=len(failing), tried=tried,
                            why=_reasons(failing, shown=2))
    return re.sub(r"[\[\]{}@#<>]", "", text)


def with_todo(xml: str, text: str) -> str:
    """The question with `text` in a todo block at the end of its question text (a CDATA one, or escaped)."""
    block = f'<p>[[todo tags="{TODO_TAG}"]]{text}[[/todo]]</p>'
    cdata = re.compile(r"(<questiontext\b[^>]*>\s*<text>\s*<!\[CDATA\[)(.*?)(\]\]>)", re.S)
    if cdata.search(xml):
        return cdata.sub(lambda m: m.group(1) + m.group(2) + block + m.group(3), xml, count=1)
    plain = re.compile(r"(<questiontext\b[^>]*>\s*<text>)(.*?)(</text>)", re.S)
    escaped = block.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return plain.sub(lambda m: m.group(1) + m.group(2) + escaped + m.group(3), xml, count=1)


def fields_with_todo(fields_text: str, text: str) -> str:
    """The fields view with the same todo at the end of its QUESTIONTEXT section."""
    block = f'<p>[[todo tags="{TODO_TAG}"]]{text}[[/todo]]</p>'
    match = re.search(r"^QUESTIONTEXT:\s*\n(.*?)(?=\n\n[A-Z][A-Z]+(?: [\w.]+)?:\s*\n|\Z)", fields_text or "", re.S | re.M)
    if not match:
        return fields_text
    return fields_text[:match.end(1)] + "\n" + block + fields_text[match.end(1):]
