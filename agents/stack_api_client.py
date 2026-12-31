"""
STACK API client.

WHAT THIS IS:
A thin wrapper around the standalone STACK-API service (a separate Docker
service from Moodle itself — see https://github.com/maths/moodle-qtype_stack,
the `api/` folder, and PROJECT_LOG.md for the full route reference). This is
NOT a full Moodle instance — some people run one of those separately, by
hand, to eyeball how a question imports into a real LMS, but nothing in this
codebase talks to it. The STACK-API is a lighter, standalone service
purpose-built for exactly this kind of programmatic check; run it locally
via stack-api/docker-compose.yml (see README.md, step 4).

WHAT IT CHECKS:
- A deterministic scan of the SOURCE XML for <text> fields with raw HTML
  markup that isn't CDATA-wrapped — confirmed real: a file that passed
  /render cleanly was rejected outright by Moodle's actual import with
  "Invalid XML file - string expected (use CDATA?)". The API is more
  lenient here than Moodle itself, so this can't be caught by asking the
  API at all — checked directly against the source XML, before anything
  is even sent anywhere.
- POST /render: does the question even render without a runtime error?
  This is the "is it malformed / previewable at all" check.
- A deterministic scan of the rendered text for leftover unevaluated
  CASText (e.g. a literal "{@m1@}" showing up in what should be finished
  HTML) — /render succeeding doesn't mean the content is actually clean;
  this catches the specific, confirmed-real failure mode where it isn't.
  Pure pattern matching, no AI involved, effectively free to run.
- POST /test: do the question's own <qtest> cases actually pass when
  really executed? This is the "does the marking logic actually work"
  check — it only means something now that Author writes real <qtest>
  cases (see agents/author.py and PROJECT_LOG.md). A test that fails is
  re-run as the question's only test before it counts: STACK's runner can
  leak one test case's result into another (U07.10, 2026-09-30), and a
  failure that vanishes when the test runs alone counts as passed.

All four together are what agents/authoring_loop.py calls "all the
checks we should run" before treating a draft as finished.
"""

import contextvars
import itertools
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

from dotenv import load_dotenv
import requests

from agents import checked_already, checked_marks, moodle_refuses, stack_answers, stack_turn
from agents.moodle_import_defaults import explicit_specificfeedback
from agents.display_check import display_problems, split_display_problems
from agents.syntax_hint_check import hint_problems, hinted_inputs, latex_hint_problems, xml_submitting_hints


# CASText delimiters that should NEVER survive into already-rendered output —
# their presence means some content was returned as an inert string instead
# of live CASText and never got a second evaluation pass (confirmed real:
# the conditional-blocks bug produced exactly this, with `/render` and
# `/test` both reporting success anyway, since neither actually reads the
# rendered text — see PROJECT_LOG.md, "rendered-output content scan").
_LEFTOVER_CASTEXT_PATTERN = re.compile(r"\{@|\{#")
# Text STACK itself writes into a rendered page that looks like leftover CASText but isn't: the Parsons
# block's script carries `{#stackjson_stringify(steps)#}` in its own error message (STACK 4.13; found
# 2026-11-24 night, when every Parsons question failed the scan: the worked examples U09.07 and U3.08).
_STACK_OWN_TEXT = ("{#stackjson_stringify(steps)#}",)


def _as_dict(value) -> dict:
    """
    STACK-API is a PHP service, and PHP's json_encode has no way to tell an
    empty associative array from an empty list — both serialize as `[]`.
    So a "results"/"outcomes"/"inputs" object that's empty (e.g. a question
    with no deployed seeds tested, or a PRT with no nodes — exactly what
    a placeholder qtest looks like before the Author writes the real
    one) arrives as a JSON list, not `{}`. `dict.get(key, {})` doesn't
    catch this: the key IS present, just holding `[]`, so the default never
    kicks in and a plain `.items()` crashes with "'list' object has no
    attribute 'items'" (confirmed real, 2026-07-20, at the end of a live
    Planner run). Treat any non-dict here as "no entries" instead.
    """
    return value if isinstance(value, dict) else {}


_FIELD_WORDS = {"questionrender": "the question text", "questionsamplesolutiontext": "the worked solution (general feedback)"}


def _find_leftover_castext(rendered_fields: dict) -> list:
    """
    Scan already-rendered text fields for leftover CASText delimiters. This
    is deliberately simple, deterministic, non-AI pattern matching — no
    judgment involved, just "does this string contain something it
    shouldn't" — so it's instant and free to run on every check.
    """
    issues = []
    for field_name, text in rendered_fields.items():
        for own in _STACK_OWN_TEXT:
            text = (text or "").replace(own, "")
        if text and _LEFTOVER_CASTEXT_PATTERN.search(text):
            snippet = text[:200].replace("\n", " ")
            issues.append(f"Leftover unevaluated CASText found in '{field_name}': {snippet}...")
        # STACK prints its error where the text would be and calls the question fine: a worked solution went out
        # as "Rendering of text content failed" with every test passing (2026-12-29).
        failed = re.search(r"Rendering of text content failed.{0,400}", text or "", re.S)
        if failed:
            where = _FIELD_WORDS.get(field_name, field_name)
            issues.append(f"STACK can't show {where}: {' '.join(re.sub(r'<[^>]+>', ' ', failed.group(0)).split())[:300]}")
    return issues


def _iframe_pages(render_data: dict) -> dict:
    """
    The pages of a render's [[jsxgraph]]/[[parsons]]-style blocks, by a
    readable field name. /render sends them apart from `questionrender`, in
    `iframes` as [id, page, holder div, title, scrolling, evil], so a
    `{@...@}` left unevaluated inside a graph's code was never scanned
    (log 2026-08-26, Venn; fixed 2026-10-22).
    """
    pages = {}
    for number, frame in enumerate(render_data.get("iframes") or [], start=1):
        if isinstance(frame, (list, tuple)) and len(frame) > 1 and isinstance(frame[1], str):
            pages[f"block {number} drawn in its own frame (e.g. [[jsxgraph]])"] = frame[1]
    return pages


_TEXT_BLOCK_PATTERN = re.compile(r"<text>(.*?)</text>", re.DOTALL)
_RAW_TAG_PATTERN = re.compile(r"<[a-zA-Z/]")


def _find_missing_cdata(xml: str) -> list:
    """
    Moodle's actual XML import is stricter than the STACK API's /render
    check about this specific thing: any <text> field containing literal
    HTML markup (e.g. <p>, <strong>) must be wrapped in <![CDATA[...]]>, or
    Moodle rejects the WHOLE import outright with "Invalid XML file -
    string expected (use CDATA?)" — confirmed by an actual failed Moodle
    import of a file that had passed /render cleanly. The API is more
    lenient here than Moodle itself, so this can only be caught by checking
    the source XML directly, not by asking the API about it. Runs first,
    before even calling /render — pure text analysis, no network needed.
    """
    issues = []
    for match in _TEXT_BLOCK_PATTERN.finditer(xml):
        content = match.group(1)
        if content.strip().startswith("<![CDATA["):
            continue
        if _RAW_TAG_PATTERN.search(content):
            snippet = content.strip()[:100].replace("\n", " ")
            issues.append(f"<text> field has raw HTML markup without CDATA wrapping: {snippet}...")
    return issues


# PLACEHOLDER TEXT A STUDENT WOULD READ (2026-11-24, from Ben Davies's kit, which refuses it). A draft's
# "TODO" or "lorem ipsum" in the question text or the feedback reaches students. A decision left to the
# teacher goes in a [[todo]] block in the question description, which students never see, so that field is
# not read. Upper-case words only: "todo" is a Spanish and Portuguese word.
_STUDENT_FIELDS = re.compile(
    r"<(questiontext|generalfeedback|specificfeedback|truefeedback|falsefeedback|"
    r"prtcorrect|prtpartiallycorrect|prtincorrect)\b[^>]*>\s*<text>(.*?)</text>", re.DOTALL)
# The words that mean a text isn't finished are a list anyone can change (definitions/checks/placeholder_words.json,
# agents/check_lists.py; issue #66 part 3), read each time the check runs.
_HTML_COMMENT = re.compile(r"<!--.*?-->|&lt;!--.*?--&gt;", re.DOTALL)


def _find_placeholder_text(xml: str) -> list:
    """Placeholder words in the fields a student sees; HTML comments, which students don't see, left out."""
    from agents.check_lists import placeholder_patterns
    placeholder_word, placeholder_any_case = placeholder_patterns()
    issues = []
    for field_name, text in _STUDENT_FIELDS.findall(xml):
        visible = _HTML_COMMENT.sub("", text)
        found = placeholder_word.search(visible) or placeholder_any_case.search(visible)
        if found:
            issues.append(f"Placeholder text in {field_name}, which students see: \"{found.group(0)}\". Write the "
                          "real text; a decision left to the teacher goes in a [[todo]] block in the question "
                          "description.")
    return issues


def _find_swallowed_tags(xml: str) -> list:
    """`\\[[[input:ans1]]\\]`: a tag STACK prints as text, with no error (agents/castext_tidy.py's SWALLOWED_TAG)."""
    from agents.castext_tidy import SWALLOWED_TAG
    issues = []
    for field_name, text in _STUDENT_FIELDS.findall(xml):
        found = SWALLOWED_TAG.search(text)
        if found:
            spot = " ".join(text[max(0, found.start() - 1):found.end() + 25].split())
            issues.append(f"A tag right after a `[` in {field_name}: \"{spot}\". STACK prints it as text instead of "
                          "showing the box or the block; put a space between `[` and `[[`.")
    return issues


def _find_hidden_percents(xml: str) -> list:
    """`\\({@p@}% of 20\\)`: LaTeX reads a bare % as a comment, so the student sees neither it nor what follows, and STACK says nothing."""
    from agents.castext_tidy import percents_in_maths
    return [f"A % inside the maths in {field_name}: LaTeX hides it and what follows on its line. Write \\% there."
            for field_name, text in _STUDENT_FIELDS.findall(xml) if percents_in_maths(text)[1]]


_TAGS_REFUSED = (("generalfeedback", "feedback|validation"), ("questionnote", "feedback|validation"),
                 ("questiondescription", "feedback|validation"), ("specificfeedback", "validation"))


def _find_refused_placeholders(xml: str) -> list:
    """Tags STACK 4.15's form and import refuse in these fields; its API says nothing (no question of our banks has one)."""
    issues = []
    for field_name, tags in _TAGS_REFUSED:
        for text in re.findall(rf"<{field_name}\b[^>]*>(.*?)</{field_name}>", xml, re.S):
            found = re.search(rf"\[\[\s*(?:{tags})\s*:[^\]]*\]\]", text)
            if found:
                issues.append(f"{found.group(0)} in {field_name}: STACK refuses it there. It belongs in the question text; remove it.")
    return issues


# A QUESTION WITHOUT A STACK VERSION (2026-12-29, STACK 4.15.0). From 4.15.0 the /test route runs none of the
# tests of a question whose <stackversion> is missing or isn't a number, and most of ours have none: a bank that
# never said its Moodle's version stamps nothing (agents/bank_settings.py: never guessed), and 29 of 60 questions
# of the open bank carry none. So the COPY sent to /test gets the oldest number 4.15.0 takes without its
# pre-2018 checks; the question itself stays as it is. Older servers read the number only for those same checks.
CHECK_STAMP = "2018073000"
_VALID_STAMP = re.compile(r"<stackversion>\s*<text>\s*(?:<!\[CDATA\[)?\s*\d+\s*(?:\]\]>)?\s*</text>\s*</stackversion>")


def with_check_stamp(xml: str) -> str:
    """The question with a STACK version when it has none STACK 4.15 would take; otherwise unchanged."""
    from agents.bank_settings import stamp_stack_version
    return xml if _VALID_STAMP.search(xml) else stamp_stack_version(xml, CHECK_STAMP)


def ensure_deployed_seed(xml: str) -> str:
    """
    The STACK API refuses to render/test a randomized question that has no
    <deployedseed> at all ("The question XML does not contain deployed
    variants") — confirmed directly against a real instance. Deciding which
    seeds to deploy is an admin/testing decision, not something Author
    should have to think about while authoring (same reasoning as <qtest>
    before the API existed) — so if none is present, add one fixed default
    seed purely so the checks can run at all. Harmless if one already
    exists, or if the question has no randomization.

    Public (not module-private) because ui/interactive_preview.py also
    needs it: the STACK-JS embed makes its own /render call straight from
    the browser, on whatever XML this hands it, so the seed has to already
    be present in the XML by the time it gets there — same requirement as
    check_question() below, just from a different caller.
    """
    if "<deployedseed>" in xml or "</question>" not in xml:
        return xml
    return xml.replace("</question>", "<deployedseed>1</deployedseed></question>", 1)


# TEST A RANDOMISED QUESTION ON SEVERAL VARIANTS (Michele, 2026-10-13). With
# no deployed variant, the check used to add seed 1 only, so a qtest or model
# answer that breaks on other variants passed the build: in the 2026-10-12
# round, simple_pendulum_period's correct answer scored 0.5 on 3 of 20 seeds
# and dot_product_orthogonality's qtest 2 failed on 5 of 10. Ten variants
# cost ~2 s more a check (3.5 s against 1.3 s, measured). The severity split
# applies to all of them: the correct answer failing on any variant blocks,
# a wrong-answer mismatch becomes a mark to confirm. Only for the check; the
# stored question keeps whatever seeds it had (none, usually).
CHECK_SEEDS = 10
DETAILED_FAILING_SEEDS = 3
_QUESTION_VARIABLES = re.compile(r"<questionvariables>(.*?)</questionvariables>", re.S)


def with_check_seeds(xml: str) -> str:
    """The question with seeds 1..CHECK_SEEDS deployed when it has none and is randomised (rand, rand_with_step, random_permutation...); otherwise ensure_deployed_seed's one."""
    if "<deployedseed>" in xml or "</question>" not in xml:
        return xml
    variables = _QUESTION_VARIABLES.search(xml)
    if not variables or "rand" not in variables.group(1):
        return ensure_deployed_seed(xml)
    seeds = "".join(f"<deployedseed>{seed}</deployedseed>" for seed in range(1, CHECK_SEEDS + 1))
    return xml.replace("</question>", seeds + "</question>", 1)


def _as_float(value) -> Optional[float]:
    """
    A score/penalty as the API reports it — int, float, or a string like
    "1.0000000" — parsed defensively. None (an invalid input has no score at
    all) and unparseable junk both come back as None, so callers compare
    numbers or know they couldn't.
    """
    if value is None:
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


# STACK's expected answer note for "no PRT ran": the input rejected the value.
NULL_NOTE = "NULL"
# An expected score or penalty of -1 means "don't check it" (STACK 4.13+).
IGNORED_EXPECTATION = -1.0


def _observed_notes(prt_outcome: dict) -> list:
    """
    The answer notes the PRT produced, in route order. STACK 4.13.1+ sends
    them as a list (`answernotes`); older engines only as one string joined
    with " | " (`answernote`), which is split back here. No PRT run: [].
    """
    notes = prt_outcome.get("answernotes")
    if isinstance(notes, list):
        return [str(note).strip() for note in notes]
    joined = str(prt_outcome.get("answernote", "") or "").strip()
    return [note.strip() for note in joined.split("|")] if joined else []


def answer_note_matches(expected: str, actual: list) -> bool:
    """
    STACK's own rule for an expected answer note (questiontestresult.php,
    test_answer_note(), STACK 4.13), ported line by line so our re-check
    agrees with the engine:

    - "NULL": passes only when no PRT ran (an invalid input).
    - "()": passes for any route.
    - Otherwise a route "a | b | c": each note must appear in that order in
      the actual route (extra notes in between are fine). Brackets fix the
      ends: "[" the first note, "]" or no bracket the last note (the
      default), ")" leaves the end open. So a single note "prt1-2-T" means
      "the tree ended there", which is what our qtests write.

    STACK 4.11/4.12 only know the single-note form, compared with the last
    note (checked live 2026-10-14). The route forms fail there, but the
    engine then names the mismatch in its own `reason`, which
    _prt_mismatched() trusts first.
    """
    expected = expected.strip()
    if expected == "":
        return False
    if expected == "()":
        return True
    if not actual:
        return expected == NULL_NOTE
    if expected == NULL_NOTE:
        return False
    anchor_start = expected.startswith("[")
    if expected[:1] in "[(":
        expected = expected[1:]
    anchor_end = not expected.endswith(")")
    if expected[-1:] in "])":
        expected = expected[:-1]
    expected_notes = [note.strip() for note in expected.split("|")]
    if anchor_start and expected_notes[0] != actual[0]:
        return False
    if anchor_end and expected_notes[-1] != actual[-1]:
        return False
    remaining = list(actual)
    for note in expected_notes:
        if note not in remaining:
            return False
        remaining = remaining[remaining.index(note) + 1:]
    return True


def _scores_differ(expected, observed) -> bool:
    """STACK's score/penalty comparison: both missing is equal; -1 expected means don't check."""
    expected, observed = _as_float(expected), _as_float(observed)
    if expected == IGNORED_EXPECTATION:
        return False
    if expected is None or observed is None:
        return expected is not observed
    return abs(expected - observed) > 1e-6


def _prt_mismatched(prt_outcome: dict) -> bool:
    """
    Did THIS PRT's outcome differ from the test's expectation? A failed test
    case reports an outcome per PRT, and only some of them are the reason it
    failed (a two-PRT case can fail on one while the other matched fine).

    The engine's own per-PRT `reason` field names the mismatching fields
    when present (" (Penalty, Answer note)" — confirmed against the real
    API, step-0 spike) — but real responses have also arrived WITHOUT it,
    so this never trusts its absence: it re-derives the comparison the
    engine makes, with STACK's own rules (answer_note_matches(); the
    penalty is not checked for a NULL or bail expectation, as in STACK).
    The old re-check here took the note as matching when it appeared
    anywhere in the route; STACK actually compares the LAST note (checked
    live on 4.12 and 4.13, 2026-10-14). Same result for the terminal notes
    our qtests write, different for anything else.
    """
    if str(prt_outcome.get("reason", "") or "").strip():
        return True
    if _scores_differ(prt_outcome.get("expectedscore"), prt_outcome.get("score")):
        return True
    expected_note = str(prt_outcome.get("expectedanswernote", "") or "").strip()
    penalty_checked = expected_note != NULL_NOTE and not expected_note.endswith("-bail")
    if penalty_checked and _scores_differ(prt_outcome.get("expectedpenalty"), prt_outcome.get("penalty")):
        return True
    return not answer_note_matches(expected_note, _observed_notes(prt_outcome))


def _is_blocking_mismatch(prt_outcome: dict, testcase: str = "1") -> bool:
    """
    Does this (already mismatched) PRT outcome indict the question? True for
    a full-marks assertion that didn't earn full marks, or an expectation we
    can't even read (fail closed). Everything else is a QtestObservation —
    see "THE QTEST SEVERITY SPLIT" in check_question. An expected NULL (the
    input should reject the value) carries no score by design, and a failed
    one means the box accepted the value: an observation for the user, not
    a broken question.

    The test with no number is STACK's own, made of the model answers when the question has none. It always
    expects full marks, and says NULL when a box refuses its own model answer: taken for a test that expects no
    mark, it let such a question be "Checked, ready to add" with 0 variants of 10 right (T27, 2026-12-31).
    """
    if str(testcase).strip() and str(prt_outcome.get("expectedanswernote", "") or "").strip() == NULL_NOTE:
        return False
    expected_score = _as_float(prt_outcome.get("expectedscore"))
    observed_score = _as_float(prt_outcome.get("score"))
    return expected_score is None or (expected_score == 1.0 and observed_score != 1.0)


_QTEST_BLOCK = re.compile(r"\s*<qtest>.*?</qtest>", re.S)
_TESTCASE_NUMBER = re.compile(r"<testcase>\s*(\S+?)\s*</testcase>")
_DEPLOYED_SEED = re.compile(r"\s*<deployedseed>\s*(\S+?)\s*</deployedseed>")


def _xml_with_one_test(xml: str, testcase: str, seeds: list) -> str:
    """
    The question with only test case `testcase` left, and only the deployed
    seeds in `seeds` — what check_question re-runs to see whether a failure
    was the test runner mixing test cases up (see "RE-RUN EACH BLOCKING
    FAILURE ALONE" there). Nothing else in the question changes.
    """
    def keep_qtest(match):
        number = _TESTCASE_NUMBER.search(match.group(0))
        return match.group(0) if number and number.group(1) == testcase else ""

    def keep_seed(match):
        return match.group(0) if match.group(1) in seeds else ""

    return _DEPLOYED_SEED.sub(keep_seed, _QTEST_BLOCK.sub(keep_qtest, xml))


def _xml_with_seeds(xml: str, seeds: list) -> str:
    """The question with only the deployed seeds in `seeds` left; every test case stays."""
    def keep_seed(match):
        return match.group(0) if match.group(1) in seeds else ""

    return _DEPLOYED_SEED.sub(keep_seed, xml)


# ONE SEED PER CALL, ALWAYS (2026-11-24, found comparing with Ben Davies's kit;
# PROJECT_LOG of that day). A /test request with several deployed seeds
# generates only the FIRST seed's variant and runs every seed's tests on it.
# Checked on the local STACK-API (2026062900): a qtest answering 3 to "type a",
# a = rand(9)+1, passes alone on seeds 22, 25, 26 and 35 of 1-40, and on none
# when the 40 seeds go in one request. Ben's tools/stackapi/api_check.py says
# the same of STACK 4.14.0 and earlier. So every check "over several variants"
# saw one variant. The 2026-11-03 fix (B74: a matrix grid kept from the first
# seed) was the same cause, seen only on matrices.
# The calls still go TEST_CALLS_AT_ONCE at a time, and the replies are merged
# into one (2026-10-08: U4.10's 240 checks in one request took 55 s, past
# IDEMS's 60 s cut-off on a slower server; Michele: "ok, send more requests").
TEST_CALLS_AT_ONCE = 4
TEST_TIMEOUT_SECONDS = 60

# A FAILED TEST RUN (2026-12-09, the complex-roots question of batch #31;
# PROJECT_LOG of that day). An input with a validator (or feedback:) option
# makes STACK run the question variables again, with simplification off,
# every time it validates an answer (inputbase.class.php). A redraw loop
# `while mod(B^2+k^2,4*A)#0 do ...` never ends there, so /test hung: STACK's
# generic "An Error occured while processing the question", or no answer in
# 60 s, which this client reported as "Could not reach" and the build stopped
# as an infrastructure problem. The Author, the Planner and the cross-check
# rewrote the validator four times; its code was never the fault. So: a test
# run that times out right after a render that answered is the question's,
# not the server's, and any failed test run of a question with validators is
# tried once more without them (one seed) to say which side the fault is on.
NO_ANSWER_IN_TIME = "no answer within"
VALIDATOR_HANG_HINT = (
    "The tests ran once the inputs' validator (and feedback:) options were taken out, so the failure comes "
    "with them. With a validator, STACK runs the question variables again, with simplification off, each "
    "time it checks an answer: a redraw loop (while ... do) whose condition needs simplified numbers never "
    "ends there; write its condition as is(ev(..., simp)) or build the values without a loop. With no such "
    "loop, the validator's own code is failing."
)
TEST_TIMEOUT_HINT = (
    "STACK showed the question a moment ago but didn't finish its tests in time, so the cause is most likely "
    "in the question: a loop that never ends, or slow feedback variables. If nothing in it is slow, the STACK "
    "server may be overloaded."
)
_INPUT_BLOCK = re.compile(r"<input>.*?</input>", re.S)
_INPUT_OPTIONS = re.compile(r"(<options>)(.*?)(</options>)", re.S)
_VALIDATOR_OPTION = re.compile(r"^\s*(validator|feedback)\s*:", re.I)


# The commas between options, not those inside a validator's own arguments (`validator:v([x1,x2])`, STACK 4.16).
_BETWEEN_OPTIONS = re.compile(r",(?![^()]*\))")


def without_validators(xml: str) -> str:
    """The question with every input's validator: and feedback: options removed; the other options stay."""
    def strip_options(match):
        kept = [item for item in _BETWEEN_OPTIONS.split(match.group(2)) if not _VALIDATOR_OPTION.match(item)]
        return match.group(1) + ",".join(kept).strip() + match.group(3)

    return _INPUT_BLOCK.sub(lambda block: _INPUT_OPTIONS.sub(strip_options, block.group(0)), xml)


class Following:
    """
    Somebody watching a question's test runs (contextvar `following`): `tried(done, of)` after each variant's answer, and
    `stopped()`, asked before each: true, the others aren't sent and `cut` says so. Thirty variants on a shared server take
    two minutes, in which a page said nothing and Stop waited (Michele, 2026-12-31). `lost`: what was said when the server
    didn't answer: what a check says after that isn't about the question.
    """

    def __init__(self, tried=lambda done, of: None, stopped=lambda: False):
        self.tried, self.stopped, self.cut, self.lost = tried, stopped, False, ""
        self.asked: list = []   # a line for each variant STACK was really asked about (agents/stack_answers.py knows the others)


following: contextvars.ContextVar = contextvars.ContextVar("following", default=None)


def _seed_groups(xml: str) -> list:
    """The deployed seeds, one per group (see ONE SEED PER CALL above); one group when there is at most one seed."""
    seeds = _DEPLOYED_SEED.findall(xml)
    if len(seeds) <= 1:
        return [seeds]
    return [[seed] for seed in seeds]


def _merge_test_replies(replies: list) -> dict:
    """One /test reply from the replies of several groups of seeds: results joined, any upgrade error kept, messages joined."""
    merged = dict(replies[0])
    results = {}
    for reply in replies:
        results.update(_as_dict(reply.get("results", {})))
    merged["results"] = results
    merged["isupgradeerror"] = any(reply.get("isupgradeerror") for reply in replies)
    messages = [str(reply.get("messages") or "") for reply in replies]
    merged["messages"] = "".join(dict.fromkeys(m for m in messages if m))
    return merged


def stack_words(message: str) -> str:
    """STACK's error as a person reads it: `a missing right bracket <span class="stacksyntaxexample">)</span>` named a tag (T25, 2026-12-30)."""
    said = re.sub(r"<span class=.stacksyntaxexample.>(.*?)</span>", r"“\1”", str(message), flags=re.S)
    return re.sub(r"</?(?:span|p|div|br|b|i|em|strong|code|ul|li)\b[^>]*>", "", said).strip()


def unanswered_boxes(xml: str) -> list:
    """The names of the inputs whose model answer is empty."""
    found = []
    for block in _INPUT_BLOCK.findall(xml):
        name, answer = (re.search(rf"<{tag}>(.*?)</{tag}>", block, re.S) for tag in ("name", "tans"))
        if name and not (answer and _CDATA.sub(lambda m: m.group(1), answer.group(1)).strip()):
            found.append(name.group(1).strip())
    return found


_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.DOTALL)


def qtest_descriptions(xml: str) -> dict:
    """Each question test's number and its <description>, as plain text ("" when it has none)."""
    found = {}
    for block in _QTEST_BLOCK.findall(xml or ""):
        number = re.search(r"<testcase>\s*(.*?)\s*</testcase>", block, re.DOTALL)
        text = re.search(r"<description>(.*?)</description>", block, re.DOTALL)
        if not number:
            continue
        words = _CDATA.sub(lambda m: m.group(1), text.group(1)) if text else ""
        words = re.sub(r"<[^>]+>", " ", words)
        found[number.group(1).strip()] = " ".join(words.split())
    return found


def branch_feedback(test_data: Optional[dict], xml: str) -> dict:
    """
    {seed: [(label, html)]}: what each PRT showed after each test case, as /test rendered it, so the display
    check reads every feedback branch the tests reach, not only the question and the solution (STACK's own
    review list, maths/moodle-qtype_stack issue 1925: "every reachable feedback branch"; 2026-11-03 night).
    A test of a named mistake is labelled by the mistake (`the feedback m1_1 of prt_ans1`).
    """
    named = qtest_descriptions(xml)
    found = {}
    for seed, result in _as_dict((test_data or {}).get("results", {})).items():
        for case, outcome in _as_dict(_as_dict(result).get("outcomes", {})).items():
            for prt, prt_outcome in _as_dict(_as_dict(outcome).get("outcomes", {})).items():
                html = str(_as_dict(prt_outcome).get("feedback") or "")
                if not html.strip():
                    continue
                mistake = re.match(r"The mistake (\w+)", named.get(str(case), ""))
                label = (f"the feedback {mistake.group(1)} of {prt}" if mistake
                         else f"the feedback of {prt} after test case {case}")
                found.setdefault(str(seed), []).append((label, html))
    return found


@dataclass
class QtestObservation:
    """
    One qtest mismatch that did NOT block the build (the qtest severity
    split, 2026-08-13 — see PROJECT_LOG.md): a test case expecting LESS than
    full marks whose engine outcome differed from what the test asserted.
    These are exactly the failures that cannot indict the question itself —
    the grading of a wrong answer simply differs from what the test
    predicted, and which of the two is right is a judgment call, not an
    engine fact. So they leave the check as data for the Planner review,
    where each one must be resolved as either "intended" (the observed
    outcome becomes the test's expectation — see agents/qtest_confirm.py)
    or "bug" (the grading is wrong; the case goes back to the Author with
    these exact numbers as feedback).

    A full-marks case that fails is deliberately NOT one of these: the
    correct answer failing to earn full marks always indicts the question,
    and stays a build-blocking failure (see check_question below).

    `invalid` — the entered value was rejected by the input itself
    (inputstatus 'Invalid'): score and penalty arrive as None, there is no
    outcome to adopt, so this observation can never be resolved as
    "intended" — the test has to be corrected or removed instead (enforced
    in agents/planner.py's review-decision executor).
    """
    testcase: str
    prt_name: str
    entered: str
    expected_score: Optional[str]
    expected_penalty: Optional[str]
    expected_note: str
    observed_score: Optional[str]
    observed_penalty: Optional[str]
    observed_note: str
    invalid: bool = False
    # The test's own <description> in the question ("The expanded form (right value, not
    # factorised)"), for the person's review card: the plain words come first there, the
    # STACK expression under Details (the walk round of 2026-10-30). Not in describe().
    description: str = ""

    def describe(self) -> str:
        """
        One human-readable line, used verbatim both in the review summary
        (agents/retrieved_authoring.py) and in feedback to the Author on a
        "bug" verdict — so both always quote the engine's real numbers
        instead of paraphrasing them.
        """
        line = (
            f"Test case {self.testcase}, PRT '{self.prt_name}' (entered {self.entered or '?'}): "
            f"the test expected score {self.expected_score}, penalty {self.expected_penalty}, "
            f"note {self.expected_note!r} — the engine actually gave score {self.observed_score}, "
            f"penalty {self.observed_penalty}, note {self.observed_note!r}."
        )
        if self.invalid:
            line += (
                " The entered value was INVALID for its input, so there is no outcome to adopt —"
                " this test can only be corrected or removed, never confirmed as intended."
            )
        return line


@dataclass
class StackApiCheckResult:
    """
    The outcome of checking one draft against the STACK API.

    `connection_error` is set (and everything else left empty) if the API
    itself couldn't be reached at all — this is a different kind of problem
    from the API successfully responding that the question is broken, and
    callers should not confuse the two. `passed` is only meaningful when
    `connection_error` is None.

    `observations` (2026-08-13, the qtest severity split) — qtest
    mismatches that did NOT count against `passed`: cases expecting less
    than full marks whose outcome differed from the assertion. See
    QtestObservation above. `passed` is True whenever nothing structural
    failed and no BLOCKING mismatch (a full-marks case not earning full
    marks) occurred, even if this list is non-empty.
    """
    passed: bool
    messages: list = field(default_factory=list)
    render_response: Optional[dict] = None
    test_response: Optional[dict] = None
    connection_error: Optional[str] = None
    observations: list = field(default_factory=list)  # QtestObservation, in response order
    # What passed but the person should look at (2026-11-26): cosmetic display problems (agents/display_check.py).
    warnings: list = field(default_factory=list)


class StackApiClient:
    """
    Talks to one running STACK-API instance. `base_url` defaults to the
    STACK_API_URL setting in .env, or the API's own documented default
    (http://localhost:3080) if that isn't set.
    """

    def __init__(self, base_url: Optional[str] = None, timeout_seconds: int = 30):
        if base_url is None:
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            load_dotenv(os.path.join(project_root, ".env"))
            # .get()'s default only kicks in if the key is missing entirely —
            # an empty "STACK_API_URL=" line in .env would otherwise silently
            # win over the default, so fall back explicitly on any falsy value.
            base_url = os.environ.get("STACK_API_URL") or "http://localhost:3080"
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def is_reachable(self, timeout_seconds: float = 0.5) -> bool:
        """
        True when anything answers at base_url (any HTTP status: the API
        redirects its root), False when nothing does: Docker or the
        STACK-API isn't running. A quick look, for a screen that would
        otherwise blame the question (see stack_api_reachable).
        """
        try:
            requests.get(self.base_url, timeout=timeout_seconds, allow_redirects=False)
        except requests.exceptions.RequestException:
            return False
        return True

    def _post(self, route: str, body: dict, timeout: Optional[float] = None) -> tuple:
        """
        POST to one route. Returns (json_response, error_message) — exactly
        one of the two will be non-None. A connection failure (API not
        reachable at all) and the API's own {"message": "..."} error format
        are both reported here as an error_message, since callers just need
        to know "this didn't work and here's why", not which layer failed.
        """
        url = f"{self.base_url}/{route}"
        seconds = max(timeout or 0, self.timeout_seconds)
        try:
            response = stack_turn.post(url, json=body, timeout=seconds)
        except requests.exceptions.ReadTimeout as e:
            # Connected, but no answer in time. Still "Could not reach" for every
            # caller that counts it as unreachable; check_question tells it apart
            # by NO_ANSWER_IN_TIME (see _test_run_failed).
            return None, f"Could not reach the STACK API at {url}: {NO_ANSWER_IN_TIME} {seconds} s ({e})"
        except requests.exceptions.RequestException as e:
            return None, f"Could not reach the STACK API at {url}: {e}"

        try:
            data = response.json()
        except ValueError:
            if response.status_code in stack_turn.FULL:
                return None, f"Could not reach the STACK API at {url}: too many people are using it now (status {response.status_code})"
            return None, f"STACK API at {url} returned a non-JSON response (status {response.status_code})."

        if response.status_code in stack_turn.FULL:
            return None, f"Could not reach the STACK API at {url}: too many people are using it now (status {response.status_code})"
        if response.status_code >= 400:
            said = stack_words(data.get("message") or "")
            empty = unanswered_boxes(str(body.get("questionDefinition") or "")) if re.search(r"error occ?urr?ed while processing", said, re.I) else []
            if empty:   # STACK's words name nothing: the box was far down the page (T44, 2026-12-31)
                return None, (f"The box {empty[0]} has" if len(empty) == 1 else f"The boxes {', '.join(empty)} have") + " no model answer yet: STACK can't show the question until it is filled in."
            return None, said or f"STACK API error (status {response.status_code}), no message given."

        return data, None

    def ask(self, route: str, body: dict) -> tuple:
        """POST a body its caller built (/render, /validate, /grade as Moodle's page sends them: agents/student_view.py). Returns (response_dict, error_message)."""
        return self._post(route, body)

    def render(self, xml: str) -> tuple:
        """POST /render. Returns (response_dict, error_message)."""
        if not stack_answers.one_variant(xml):
            return self._post("render", {"questionDefinition": xml})
        asked = "render\n" + xml   # a /test of the same words is another answer
        known = stack_answers.known(self.base_url, asked)
        if known:
            return known, None
        data, error = self._post("render", {"questionDefinition": xml})
        stack_answers.keep(self.base_url, asked, data)
        return data, error

    def test(self, xml: str) -> tuple:
        """
        POST /test, split into several calls when the question has many
        checks (see SPLITTING LONG QUESTION TESTS above). Returns
        (response_dict, error_message): the replies merged into one, or the
        first error any call met.
        """
        xml = with_check_stamp(xml)
        groups = _seed_groups(xml)
        watcher, answered = following.get(), itertools.count(1)   # read here: the pool's threads have a context of their own

        def ask(seeds):
            if watcher and watcher.stopped():
                watcher.cut = True
                return None, "Stopped before every variant was tried."
            question = _xml_with_seeds(xml, seeds) if len(groups) > 1 else xml
            known = stack_answers.known(self.base_url, question)
            answer = (known, None) if known else self._post("test", {"questionDefinition": question}, timeout=TEST_TIMEOUT_SECONDS)
            if not known:
                if watcher:
                    watcher.asked.append(1)
                stack_answers.keep(self.base_url, question, answer[0])
            if watcher and "Could not reach" in (answer[1] or ""):
                watcher.lost = watcher.lost or answer[1]
            if watcher:
                watcher.tried(next(answered), len(groups))
            return answer
        if len(groups) == 1:
            return ask(groups[0])
        with ThreadPoolExecutor(max_workers=TEST_CALLS_AT_ONCE) as pool:
            answers = list(pool.map(ask, groups))
        for _, error in answers:
            if error is not None:
                return None, error
        return _merge_test_replies([data for data, _ in answers]), None

    def _cases_passing_alone(self, xml: str, failed_seeds_by_case: dict) -> set:
        """
        Re-run each failed test case as the question's ONLY test, on only
        the seeds it failed on, and return the (seed, test case) pairs that
        pass that way — failures the test runner caused by mixing test
        cases up, not the question (see check_question). Fails closed: a
        pair counts as passing only if the re-run clearly shows it passing
        (or failing on nothing blocking); an unreachable API, an engine
        error, or a missing result all leave the original failure standing.
        """
        passed = set()
        for testcase, seeds in failed_seeds_by_case.items():
            data, error = self.test(_xml_with_one_test(xml, testcase, seeds))
            if error is not None or data.get("isupgradeerror"):
                continue
            for seed, seed_result in _as_dict(data.get("results", {})).items():
                if str(seed) not in seeds:
                    continue
                outcome = _as_dict(seed_result.get("outcomes", {})).get(testcase)
                if outcome is None:
                    continue
                if outcome.get("passed", False):
                    passed.add((str(seed), testcase))
                    continue
                mismatches = [
                    prt for prt in _as_dict(outcome.get("outcomes", {})).values()
                    if _prt_mismatched(prt)
                ]
                if mismatches and not any(_is_blocking_mismatch(prt, testcase) for prt in mismatches):
                    passed.add((str(seed), testcase))
        return passed

    def _test_run_failed(self, xml: str, test_error: str, render_data: dict) -> StackApiCheckResult:
        """
        The result when /test itself failed (see A FAILED TEST RUN above).
        Unreachable stays a connection error; a timeout, or an error STACK
        answered, is the question's, with what the validator-free re-run shows.
        """
        timed_out = NO_ANSWER_IN_TIME in test_error
        if "Could not reach" in test_error and not timed_out:
            return StackApiCheckResult(passed=False, messages=[f"Test run failed: {test_error}"],
                                       render_response=render_data, connection_error=test_error)
        messages = [f"Test run failed: {test_error}"]
        if self._passes_without_validators(xml):
            messages.append(VALIDATOR_HANG_HINT)
        elif timed_out:
            messages.append(TEST_TIMEOUT_HINT)
        return StackApiCheckResult(passed=False, messages=messages, render_response=render_data)

    def _passes_without_validators(self, xml: str) -> bool:
        """
        True when the question has a validator (or feedback:) option and its
        tests run, on its first seed, once those options are taken out: the
        validators are the side the failure is on. One /test call, made only
        after a failed test run.
        """
        stripped = without_validators(xml)
        if stripped == xml:
            return False
        stripped = with_check_stamp(stripped)
        first_seed = _DEPLOYED_SEED.findall(stripped)[:1]
        if first_seed:
            stripped = _xml_with_seeds(stripped, first_seed)
        _, error = self._post("test", {"questionDefinition": stripped}, timeout=TEST_TIMEOUT_SECONDS)
        return error is None

    def check_question(self, xml: str) -> StackApiCheckResult:
        """_check_question's answer; a question that passes is remembered, so Add to bank needn't check it again."""
        result = self._check_question(xml)
        checked_already.remember(xml, result)
        if result.passed and not result.connection_error:
            checked_marks.keep(xml, deep=False)
        return result

    def _check_question(self, xml: str) -> StackApiCheckResult:
        """
        Run both checks on a draft and summarize the result. Stops after
        /render if that already fails — no point running tests against a
        question that doesn't even render.
        """
        # Check the source XML's own structure before even calling the API —
        # this is a pure text check (see _find_missing_cdata's docstring),
        # and the API's own leniency here would otherwise hide a real
        # Moodle-import-breaking problem.
        cdata_issues = (_find_missing_cdata(xml) + _find_placeholder_text(xml) + _find_swallowed_tags(xml)
                        + _find_refused_placeholders(xml) + _find_hidden_percents(xml) + moodle_refuses.problems(xml))
        if cdata_issues:
            return StackApiCheckResult(passed=False, messages=cdata_issues)

        # Check what the bank will store: make_import_safe() writes an
        # explicit <specificfeedback>, and without one the API inserts a
        # [[feedback:prt1]] that, on a [[lang]] question, makes /test skip
        # every test (see explicit_specificfeedback, 2026-10-02).
        xml = explicit_specificfeedback(xml)
        # The render is of one variant; the tests run on several (with_check_seeds).
        rendered_seed = "" if "<deployedseed>" in xml else "1"  # the seed ensure_deployed_seed adds
        render_data, render_error = self.render(ensure_deployed_seed(xml))
        xml = with_check_seeds(xml)
        if render_error is not None:
            return StackApiCheckResult(
                passed=False,
                messages=[f"Render failed: {render_error}"],
                connection_error=render_error if "Could not reach" in render_error else None,
            )

        # A successful render can still contain leftover unevaluated CASText
        # (see _find_leftover_castext's docstring) — check this before
        # bothering with /test, since a question with visibly broken
        # feedback text isn't "done" regardless of what the test cases say.
        content_issues = _find_leftover_castext({
            "questionrender": render_data.get("questionrender", ""),
            "questionsamplesolutiontext": render_data.get("questionsamplesolutiontext", ""),
            **_iframe_pages(render_data),
        })
        if content_issues:
            return StackApiCheckResult(
                passed=False,
                messages=content_issues,
                render_response=render_data,
            )

        test_data, test_error = self.test(xml)
        if test_error is not None:
            return self._test_run_failed(xml, test_error, render_data)

        # FAIL CLOSED WHEN THE TESTS DID NOT ACTUALLY RUN (added 2026-07-26).
        # The loop below reports success by finding no failures — but "no
        # failures" and "no tests executed at all" were indistinguishable, so
        # a question whose qtests never ran silently reported passed=True.
        # Found on questions with [[lang]] blocks, where this STACK API
        # returned isupgradeerror + an empty `results` array (tests skipped);
        # the whole linear-algebra bank's post-multilingual-pass "all qtests
        # pass" was therefore never actually verified (log 2026-07-26). Any
        # STACK warning does this (validate_for_bulk in TestController.php):
        # a real missing translation, missing alt text, a [[todo]] block.
        # Both conditions below mean "we could not confirm the grading",
        # which must never read as passing.
        if test_data.get("isupgradeerror"):
            reason = re.sub(r"<[^>]+>", "", str(test_data.get("messages", ""))).strip()
            return StackApiCheckResult(
                passed=False,
                messages=[
                    "STACK reported an upgrade/validation error and did not run the "
                    "test cases, so a pass cannot be confirmed"
                    + (f": {reason}" if reason else ".")
                ],
                render_response=render_data,
                test_response=test_data,
            )
        if "<qtest>" in xml and not _as_dict(test_data.get("results", {})):
            return StackApiCheckResult(
                passed=False,
                messages=[
                    "Question declares <qtest> cases but the API returned zero test "
                    "results — the tests did not execute, so a pass cannot be confirmed."
                ],
                render_response=render_data,
                test_response=test_data,
            )

        # THE QTEST SEVERITY SPLIT (2026-08-13 — see PROJECT_LOG.md).
        # A failed test case only BLOCKS the build if its failure indicts the
        # question itself: a case expecting FULL marks (the correct answer,
        # or an explicitly-asserted alternate correct form) that didn't get
        # them. Every other qtest mismatch — a wrong-answer case whose
        # score/penalty/note differed from the assertion — becomes a
        # QtestObservation instead: it does not consume a build round, and is
        # resolved at the Planner review as either "intended" or "bug".
        # Two-thirds of every failed build round this project ever logged
        # (83 of 125 in experiments/api_check_log.csv) was a qtest complaint,
        # and the worst live case (PR #81) lost six rounds to expectations
        # that could never pass while the question itself was fine.
        #
        # The seed-level `fails` count is deliberately IGNORED for the
        # verdict (it counts observation mismatches too — confirmed against
        # the real API, step-0 spike, PROJECT_LOG.md 2026-08-13); this loop
        # computes its own verdict from blocking mismatches only. It fails
        # CLOSED in both places attribution can come up empty: a seed
        # claiming failures with no per-case outcomes at all, and a failed
        # case with no attributable per-PRT mismatch — "we cannot confirm
        # what failed" must never read as passing (same principle as the
        # isupgradeerror guard above).
        messages = []
        observations = []
        seen_observation_keys = set()
        any_blocking = False
        # Blocking failures, per seed in response order, held back until
        # each has been re-run alone (see "RE-RUN EACH BLOCKING FAILURE
        # ALONE" below) — only the ones that still fail become messages.
        seed_reports = []
        for seed, seed_result in _as_dict(test_data.get("results", {})).items():
            failed_cases = {
                testcase: outcome
                for testcase, outcome in _as_dict(seed_result.get("outcomes", {})).items()
                if not outcome.get("passed", True)
            }
            engine_fails = seed_result.get("fails") or 0
            if engine_fails and not failed_cases:
                # Fail closed: the engine says something failed but reported
                # no per-case outcome to attribute it to (PHP empty-array
                # encoding, or a response shape we don't know).
                seed_reports.append({
                    "seed": str(seed),
                    "unattributed": f"Seed {seed}: {engine_fails} test case(s) failed — {seed_result.get('messages', '')}",
                })
                continue

            blocking_cases = {}  # test case number -> its message lines, on this seed
            for testcase, outcome in failed_cases.items():
                inputs = _as_dict(outcome.get("inputs", {}))
                # The top-level "reason" here is frequently just an empty
                # string — confirmed directly against a real response —
                # the actually useful detail (what was entered, and each
                # PRT's real score/answernote vs. what was expected) is
                # nested one level deeper, in outcome["outcomes"]. Without
                # this, Author gets "test case failed" with no way to
                # diagnose why — confirmed as a real cause of Author failing
                # to fix a genuine bug within its round budget.
                input_lines = [
                    f"  Test case {testcase}, input '{input_name}': entered "
                    f"{input_detail.get('inputentered', '?')!r} "
                    f"(status: {input_detail.get('inputstatus', '?')}"
                    f"{', errors: ' + input_detail['errors'] if input_detail.get('errors') else ''})"
                    for input_name, input_detail in inputs.items()
                ]
                entered = ", ".join(
                    f"{name}={detail.get('inputentered', '?')!r}" for name, detail in inputs.items()
                )
                case_invalid = any(
                    str(detail.get("inputstatus", "")).strip().lower() == "invalid"
                    for detail in inputs.values()
                )
                case_blocking_lines = []
                case_observations = []
                for prt_name, prt_outcome in _as_dict(outcome.get("outcomes", {})).items():
                    if not _prt_mismatched(prt_outcome):
                        continue  # this PRT matched; the case failed on another one
                    if _is_blocking_mismatch(prt_outcome, testcase):
                        # Blocking: a full-marks assertion that didn't earn
                        # full marks (or an expectation we can't even read —
                        # fail closed). penalty is surfaced unconditionally,
                        # same as score/answernote, not just when it's the
                        # mismatching field — confirmed real cause of Author
                        # guessing blind at a penalty value across multiple
                        # rounds instead of reading the actual number off
                        # this message (see PROJECT_LOG.md, expectedpenalty
                        # entries).
                        case_blocking_lines.append(
                            f"  Test case {testcase}, PRT '{prt_name}': got score "
                            f"{prt_outcome.get('score')} (expected {prt_outcome.get('expectedscore')}), "
                            f"penalty {prt_outcome.get('penalty')} (expected {prt_outcome.get('expectedpenalty')}), "
                            f"answer note {prt_outcome.get('answernote')!r} "
                            f"(expected {prt_outcome.get('expectedanswernote')!r})"
                            f"{' — ' + prt_outcome['reason'] if prt_outcome.get('reason') else ''}"
                        )
                    else:
                        case_observations.append(QtestObservation(
                            testcase=str(testcase),
                            prt_name=str(prt_name),
                            entered=entered,
                            expected_score=None if prt_outcome.get("expectedscore") is None else str(prt_outcome.get("expectedscore")),
                            expected_penalty=None if prt_outcome.get("expectedpenalty") is None else str(prt_outcome.get("expectedpenalty")),
                            expected_note=str(prt_outcome.get("expectedanswernote", "") or ""),
                            observed_score=None if prt_outcome.get("score") is None else str(prt_outcome.get("score")),
                            observed_penalty=None if prt_outcome.get("penalty") is None else str(prt_outcome.get("penalty")),
                            observed_note=str(prt_outcome.get("answernote", "") or ""),
                            invalid=case_invalid,
                        ))
                if not case_blocking_lines and not case_observations:
                    # Fail closed: the engine failed this case but nothing
                    # attributable explains it.
                    case_blocking_lines.append(
                        f"  Test case {testcase}: the engine failed this case but reported no "
                        f"per-PRT mismatch to attribute it to — treating it as blocking, since "
                        f"a pass cannot be confirmed."
                    )
                if case_blocking_lines:
                    blocking_cases[str(testcase)] = input_lines + case_blocking_lines
                for observation in case_observations:
                    # One observation per (case, PRT) across seeds: multiple
                    # deployed seeds re-report the same mismatch, and a
                    # cross-seed DISAGREEMENT self-corrects — adopting seed
                    # A's outcome leaves seed B mismatching, which surfaces
                    # as a fresh observation on the very next check.
                    key = (observation.testcase, observation.prt_name)
                    if key not in seen_observation_keys:
                        seen_observation_keys.add(key)
                        observations.append(observation)
            if blocking_cases:
                seed_reports.append({
                    "seed": str(seed),
                    "engine_message": seed_result.get("messages", ""),
                    "cases": blocking_cases,
                })

        # RE-RUN EACH BLOCKING FAILURE ALONE (Michele, 2026-09-30). The
        # STACK test runner can leak one test case's result into another:
        # on U07.10 of the linear-algebra bank, test case 1 (the correct
        # value) failed on 8 of 60 seeds, but passed on every seed as soon
        # as it was the only test in the question — and a real /grade of
        # the same answer scored 1 on all 60. A failure that disappears
        # when the test runs alone is not the question's fault, so it
        # counts as passed and says nothing to the user (his rule). A real
        # failure fails alone too, so nothing genuine is hidden. Costs one
        # extra local /test call per failed test case (only on the seeds it
        # failed on — under a second on U07.10), and nothing when all pass.
        failed_seeds_by_case = {}
        for report in seed_reports:
            for testcase in report.get("cases", {}):  # an "unattributed" seed has none
                failed_seeds_by_case.setdefault(testcase, []).append(report["seed"])
        passed_alone = self._cases_passing_alone(xml, failed_seeds_by_case)

        detailed_seeds = 0
        for report in seed_reports:
            if "unattributed" in report:
                any_blocking = True
                messages.append(report["unattributed"])
                continue
            still_failing = {
                testcase: lines for testcase, lines in report["cases"].items()
                if (report["seed"], testcase) not in passed_alone
            }
            if still_failing:
                any_blocking = True
                if detailed_seeds == DETAILED_FAILING_SEEDS:
                    # Ten variants failing the same way would repeat the same
                    # lines ten times to the Author: name the rest briefly.
                    messages.append(
                        f"Seed {report['seed']}: test case(s) {', '.join(still_failing)} failed too "
                        f"(details shown for the first {DETAILED_FAILING_SEEDS} failing seeds)."
                    )
                    continue
                detailed_seeds += 1
                messages.append(
                    f"Seed {report['seed']}: {len(still_failing)} test case(s) failed — {report['engine_message']}"
                )
                for lines in still_failing.values():
                    messages.extend(lines)

        # A SYNTAX HINT THAT IS A CORRECT ANSWER (2026-10-20, afternoon): the
        # student sees it in the box before answering. Checked only once
        # everything else passed, and only when an input has a hint: one more
        # local /test call (agents/syntax_hint_check.py). An engine error here
        # leaves the verdict as it is: this check refuses only on evidence.
        if not any_blocking:
            hinted = hinted_inputs(xml)
            if hinted:
                hint_reply, hint_error = self.test(xml_submitting_hints(xml, hinted))
                problems = latex_hint_problems(hinted)
                problems += hint_problems(hint_reply or {}, hinted) if hint_error is None else []
                if problems:
                    any_blocking = True
                    messages.extend(problems)

        # WHAT THE STUDENT READS, ON EVERY VARIANT (2026-10-22): `x - -3` or a
        # stray `\)` on the variants where a variable is negative. The renders
        # are local and four at a time; the one above is reused.
        warnings = []
        if not any_blocking:
            problems = display_problems(xml, self, _DEPLOYED_SEED.findall(xml) or ["1"],
                                        render_data if rendered_seed else None, rendered_seed,
                                        feedback=branch_feedback(test_data, xml))
            # A clumsy-but-right display (a coefficient 1 printed, `x - -3`) is told, not blocking (2026-11-26).
            problems, warnings = split_display_problems(problems)
            if problems:
                any_blocking = True
                messages.extend(problems)

        named = qtest_descriptions(xml)
        for observation in observations:
            observation.description = named.get(observation.testcase, "")
        if not any_blocking and observations:
            messages.append(
                f"All blocking checks passed. {len(observations)} qtest observation(s) recorded "
                f"— mismatches on cases expecting less than full marks; they did not block this "
                f"build and await resolution at review."
            )
        return StackApiCheckResult(
            passed=not any_blocking,
            messages=messages or ["All checks passed."],
            render_response=render_data,
            test_response=test_data,
            observations=observations,
            warnings=warnings,
        )


# The last look per STACK-API address: (when, answered). See stack_api_reachable.
_REACHABILITY: dict = {}


def stack_api_reachable(client: Optional[StackApiClient] = None, max_age_seconds: float = 5.0) -> bool:
    """
    Whether the STACK-API answers, looked at most once every
    `max_age_seconds` per address: the dev UI's preview asks on every
    one-second tick, and a down API costs each look its timeout.

    WHY (Michele, 2026-10-07): with Docker off, the live preview said
    "STACK couldn't render this variant — the question hit an error...",
    because in the browser a request that reaches no server fails the same
    way as one the API rejects. Asked here, on the server, the two differ.
    """
    client = client or StackApiClient()
    now = time.monotonic()
    seen = _REACHABILITY.get(client.base_url)
    if seen is None or now - seen[0] >= max_age_seconds:
        seen = (now, client.is_reachable())
        _REACHABILITY[client.base_url] = seen
    return seen[1]
