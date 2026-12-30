"""
A question's own tests, run on the version that would go into the bank,
just before it does (Michele, 2026-11-02: "do 2", from the evaluation of
that day: stop Add to bank when a question's own tests fail, unless the
person knowingly overrides it).

WHY: STACK's check stops a build only when a test of a right answer fails.
A test expecting less than full marks that STACK marks otherwise is a mark
for the review to confirm (the qtest severity split, 2026-08-13), and
"keep STACK's mark" writes what one variant gave into the test. On a
question whose answer changes with the variant, that test then fails on
the others, and nothing checked again before the merge: the live test of
2026-11-01 put such a question in the bank. Add to bank from a draft's row,
or from the hand editor, let every such mark through as well.

So each road into the bank asks `failing` about the exact XML going in
(with the marks the review confirmed written in), on every variant the
check runs, and refuses while any test fails. The person can still add it
anyway: the refusal lists the tests, and Add anyway is their own act.
- A draft's Add to bank and the hand editor's (webapp/server/
  requests_routes.py, app.py): `in_words` on the check they already run.
- The review's Add to bank button (webapp/server/run_host.py): through the
  session's `ReviewTests`, which the review conversation opens with its
  draft (agents/planning_session.py), as the findings board is shared.
- The Planner's own approval, where the app's button isn't the road
  (the terminal): its review tool refuses, unless `add_anyway`
  (agents/planner.py).
- The Guide's merge of a branch, asked for in the chat (agents/concierge.py's
  merge_branch_to_main): each question the branch changes, through
  `merge_refusal`, unless `add_anyway` (Michele, 2026-11-04: it was the one
  road left that skipped STACK's check, found writing the documentation).
A batch row's "Add to bank again" redoes an add the person already made,
so it isn't asked again.
"""
import re
import threading
import xml.etree.ElementTree as ElementTree
from typing import Callable, Optional

from agents.qtest_confirm import apply_confirmed_expectations
from agents.stack_api_client import _scores_differ, answer_note_matches

# What the refusal says above the list; the person can fix it or add it anyway.
REFUSAL = ("Its own tests don't all pass, so it wasn't added: each one below disagrees with what the "
           "question does, so one of the two is wrong.")


def _only_the_engine_is_older(observation) -> bool:
    """
    The test holds, but this STACK can't tell: it expects a whole route of answer notes ("[ ATInt_true. | 1-0-T ]",
    STACK 4.13 on), which 4.11 and 4.12 compare with the last note alone. Mark and penalty are as expected and the
    route is the one taken. Most of STACK's own sample questions were told "it expects a mark of 1, STACK gives 1"
    by a 4.12 server when brought in from a file (2026-12-29).
    """
    expected = (getattr(observation, "expected_note", "") or "").strip()
    observed = [note.strip() for note in (getattr(observation, "observed_note", "") or "").split("|") if note.strip()]
    return ("|" in expected or expected[:1] in ("[", "(")) and answer_note_matches(expected, observed) \
        and not _scores_differ(observation.expected_score, observation.observed_score) \
        and not _scores_differ(getattr(observation, "expected_penalty", None), getattr(observation, "observed_penalty", None))


def in_words(result) -> list:
    """
    The tests a STACK check (agents/stack_api_client.py's
    StackApiCheckResult) found failing, one line each in words; [] when
    every one passes. A failed check's own messages come first.
    """
    lines = [] if result.passed else [str(message) for message in getattr(result, "messages", None) or []]
    for observation in getattr(result, "observations", None) or []:
        if not observation.invalid and _only_the_engine_is_older(observation):
            continue
        name = f"Test {observation.testcase}"
        if getattr(observation, "description", ""):
            name += f" (“{observation.description}”)"
        if observation.invalid:
            lines.append(f"{name}: the answer it enters isn't accepted by its box.")
        elif not _scores_differ(observation.expected_score, observation.observed_score):
            # The mark is right: what differs is the way there, or the penalty.
            told = ("a penalty of", observation.expected_penalty, observation.observed_penalty) \
                if answer_note_matches(observation.expected_note, [n.strip() for n in observation.observed_note.split("|")]) \
                else ("the answer note", observation.expected_note or "(none)", observation.observed_note or "(none)")
            lines.append(f"{name}: its mark is as expected, but it expects {told[0]} {told[1]} and STACK gives {told[2]}.")
        else:
            lines.append(f"{name}: it expects a mark of {observation.expected_score}, "
                         f"STACK gives {observation.observed_score}.")
    return lines


def listed(xml: str, most: int = 15) -> list:
    """The question's own tests as the person would name them: what is typed, and the mark it should get. Read, not run."""
    try:
        tests = ElementTree.fromstring(xml).findall(".//qtest")
    except ElementTree.ParseError:
        return []
    lines = []
    for test in tests[:most]:
        typed = ", ".join(f"{one.findtext('name')} = {one.findtext('value')}" for one in test.findall("testinput"))
        marks = ", ".join(f"{one.findtext('name')} {one.findtext('expectedscore') or 'no mark'}" for one in test.findall("expected"))
        said = (test.findtext("description") or "").strip()
        lines.append(f"Test {test.findtext('testcase')}{f' ({said})' if said else ''}: {typed or 'nothing typed'}; expected {marks}")
    if len(tests) > most:
        lines.append(f"and {len(tests) - most} more tests")
    return lines


# What a recipe leaves that nobody types: (-1)*x, 1*x, 0*x, +(-6), x^1.
_NOBODY_TYPES = re.compile(r"\(-[\d.]+\)|(?<![\w.^])[01]\*|[+]\s*0(?![\d.])|\^1(?![\d.])")
_RECIPE = re.compile(r"(?s)^CT:\{#(.*)#\}$")


def typed_as_a_student(xml: str, observations, client) -> tuple:
    """
    (question, observations): a failing test that types `x^2+b*x+c` types x^2+(-1)*x+(-6) on some variant, which nobody
    does and STACK's form tests read as another expression; its recipe is worked out (`ev(..., simp)`) and it types x^2-x-6.
    Kept only where the test then ends as it says on every variant, so a way round the marking still fails: 1/7+1/5
    worked out is the right answer. The question couldn't be added to the bank for that (T08, 2026-12-30).
    """
    odd = {str(o.testcase) for o in observations or () if not o.invalid and _NOBODY_TYPES.search(o.entered or "")}
    if not odd:
        return xml, observations

    def worked_out(match) -> str:
        test = match[0]
        if (re.search(r"<testcase>\s*(\d+)", test) or ["", ""])[1] not in odd:
            return test

        def value(found) -> str:
            recipe = _RECIPE.match(found[2].strip())
            return f"{found[1]}CT:{{#ev({recipe[1]},simp)#}}{found[3]}" if recipe and "simp" not in recipe[1] else found[0]
        return re.sub(r"(?s)(<value>)(.*?)(</value>)", value, test)
    mended = re.sub(r"(?s)<qtest>.*?</qtest>", worked_out, xml)
    if mended == xml:
        return xml, observations
    result = client.check_question(mended)
    left = list(getattr(result, "observations", None) or [])
    if not result.passed or getattr(result, "connection_error", None) or len(left) >= len(observations):
        return xml, observations
    return mended, left


def failing(xml: str, client, observations=(), verdicts: Optional[dict] = None) -> Optional[list]:
    """
    The tests that fail on `xml` once the review's confirmed marks are
    written into it (`verdicts`: (testcase, prt) -> "intended" | "bug", for
    `observations`), in words; [] when all pass; None when STACK isn't
    answering (the caller says so: nothing is added unchecked).
    """
    intended = [observation for observation in observations or ()
                if (verdicts or {}).get((observation.testcase, observation.prt_name)) == "intended"]
    if intended:
        try:
            xml = apply_confirmed_expectations(xml, intended)
        except ValueError as exc:
            return [f"A confirmed mark couldn't be written into its test: {exc}"]
    result = client.check_question(xml)
    if getattr(result, "connection_error", None):
        return None
    return in_words(result)


def merge_refusal(questions: list, client) -> str:
    """
    Why the Guide's merge of a branch is refused, for it to tell the person;
    "" when it can go in. `questions`: (path, XML) for each question the
    branch changes, each checked as Add to bank checks it.
    """
    problems = []
    for path, xml in questions:
        found = failing(xml, client)
        if found is None:
            return ("Error: STACK isn't answering, so the questions on this branch can't be checked before they "
                    "go in. Nothing was merged. Tell the user; try again in a moment.")
        problems += [f"{path}: {line}" for line in found]
    if not problems:
        return ""
    return ("Error: not merged. " + REFUSAL + "\n- " + "\n- ".join(problems)
            + "\nTell the user: fix them, keep it as a draft, or, if they still want it in, merge again "
              "with add_anyway.")


class ReviewTests:
    """
    The open review's draft, for one question: which of its own tests fail
    if it goes in with these marks? One per session (agents/session.py),
    shared like the findings board: the review conversation's thread opens
    it, the server's asks it when Add to bank is pressed.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._draft: Optional[Callable[[], Optional[str]]] = None
        self._observations: list = []
        self._client = None

    def open(self, draft: Callable[[], Optional[str]], observations: Optional[list], client) -> None:
        """A review opens: `draft` reads its XML as it is now (the conversation re-reads the branch)."""
        with self._lock:
            self._draft, self._observations, self._client = draft, list(observations or []), client

    def failing(self, verdicts: Optional[dict] = None) -> Optional[list]:
        """See `failing`; [] with no draft or no engine to check against (the other checks stand)."""
        with self._lock:
            draft, observations, client = self._draft, self._observations, self._client
        xml = draft() if draft else None
        if not xml or client is None:
            return []
        return failing(xml, client, observations, verdicts)
