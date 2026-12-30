"""
agents/authoring_loop.py's author-scope gate, and the retriever hook that
feeds it reference material (2026-07-31).

The gate's rule inverted on 2026-07-31: it used to catch Author writing ANY
PRT/QTEST at all, and now catches Author writing NONE (see
agents/author_scope_check.py). Either way what this file covers is the same
deterministic property — a response the gate rejects is retried WITHOUT
ever reaching the STACK API, and a clean one proceeds normally — plus the
`reference_text`/`refresh_references` seam the Retriever plugs into. The
rest of this loop's STACK-API-touching behaviour is deliberately left to
live-test territory (see agents/retrieved_authoring.py's own docstring).
"""

import json

from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.authoring_loop import propose_and_validate_question
from agents.stack_api_client import StackApiCheckResult
from tests.conftest import FakeResponse

# A response with real content and no grading at all — the shape the Author
# was REQUIRED to produce until 2026-07-31, and therefore the most likely
# way for the retired behaviour to resurface.
FIELDS_WITHOUT_GRADING = (
    "QUESTIONTEXT:\n<p>What is \\(1+1\\)?</p> [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]\n\n"
    "QUESTIONVARIABLES:\nta1: 2;\n\n"
    "GENERALFEEDBACK:\n<p>Add the numbers.</p>\n\n"
    "QUESTIONNOTE:\n\\(a=1\\)\n\n"
    "INPUT ans1:\nTYPE: algebraic\nTANS: ta1\nANSWERTEST: AlgEquiv\n"
)


class _RecordingStackApiClient:
    """Records every check_question() call and always passes — used to confirm a rejected round never reaches it."""

    def __init__(self):
        self.calls = 0

    def check_question(self, xml):
        self.calls += 1
        return StackApiCheckResult(passed=True, messages=["ok"])


def test_a_question_with_no_grading_is_retried_without_ever_calling_the_stack_api():
    """
    The gate's whole point, in its post-2026-07-31 form: an input with no
    PRT is caught BEFORE assembling and checking against the STACK API —
    both to save the call, and because a response like this is already known
    to be incomplete regardless of what the API would say about it.
    """
    stack_api_client = _RecordingStackApiClient()
    backend = type("FakeBackend", (), {
        "calls": [],
        "generate": lambda self, **kwargs: (
            self.calls.append(kwargs) or FakeResponse(text=FIELDS_WITHOUT_GRADING, agent_label="author")
        ),
    })()

    result = propose_and_validate_question(
        backend, "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert stack_api_client.calls == 0, "an incomplete response must never reach the STACK API"
    assert result.succeeded is False
    assert result.stopped_reason == "exhausted_rounds"
    assert "has no PRT" in result.last_feedback


def test_a_clean_response_still_reaches_the_stack_api_and_can_pass():
    """The gate must not block ordinary, complete responses — the canonical worked example must sail through."""
    stack_api_client = _RecordingStackApiClient()

    class FakeBackend:
        def generate(self, **kwargs):
            return FakeResponse(text=FIELDS_FORMAT_EXAMPLE, agent_label="author")

    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert stack_api_client.calls == 1
    assert result.succeeded is True
    assert result.stopped_reason == "passed"


class _FailFirstThenPassStackApiClient:
    """Fails the first check_question() call, passes every one after — forces a second round within one call."""

    def __init__(self):
        self.calls = 0

    def check_question(self, xml):
        self.calls += 1
        if self.calls == 1:
            return StackApiCheckResult(passed=False, messages=["synthetic first-round failure, forcing round 2"])
        return StackApiCheckResult(passed=True, messages=["ok"])


def test_this_loops_own_auto_filled_prt_qtest_is_not_reflagged_on_a_later_round():
    """
    Confirmed live 2026-07-18, on a genuinely brand-new question (no
    existing_fields, so original_parsed_fields starts as None): round 1's
    clean response (no PRT/QTEST) gets the trivial PRT/qtest auto-filled by
    THIS loop itself (see the "Author never writes PRT/QTEST XML" block
    above), then fails its STACK-API check for an unrelated reason, forcing
    round 2. Round 2's diff only touches an unrelated field (FORBIDWORDS)
    and correctly leaves the auto-filled PRT/qtest untouched — but before
    the fix that refreshes original_parsed_fields right after the auto-fill,
    that untouched content was compared against the call's ORIGINAL (still
    None) baseline and wrongly flagged as "Author wrote PRT/QTEST", burning
    a retry round on removing content Author never wrote. Two responses are
    supplied here on purpose — if the bug regresses, the loop diverts round
    2 into a scope-violation retry instead of reaching the STACK API a
    second time, round 3 asks the backend for a third response that was
    never provided, and this test fails loudly (IndexError) rather than
    silently passing.
    """
    stack_api_client = _FailFirstThenPassStackApiClient()
    round_two_diff = json.dumps([{
        "old_string": "FORBIDWORDS: diff",
        "new_string": "FORBIDWORDS: diff,invert",
    }])
    responses = [FIELDS_FORMAT_EXAMPLE, round_two_diff]

    class FakeBackend:
        def __init__(self):
            self.calls = 0

        def generate(self, **kwargs):
            text = responses[self.calls]
            self.calls += 1
            return FakeResponse(text=text, agent_label="author")

    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert stack_api_client.calls == 2, "round 2 must reach the STACK API, not get diverted into a spurious scope-violation retry"
    assert result.succeeded is True
    assert result.rounds_used == 2


class _AlwaysFailsSameWayStackApiClient:
    """Fails every check_question() call with the exact same message — simulates a bug outside Author's own fields (e.g. a gap in the deterministic assembler), which no content rewrite can ever fix."""

    def __init__(self):
        self.calls = 0

    def check_question(self, xml):
        self.calls += 1
        return StackApiCheckResult(passed=False, messages=["same STACK-API error every time"])


def test_identical_stack_api_failure_twice_in_a_row_stops_early():
    """
    The real shape of the dot_product_and_angle bug (PR #40, 2026-07-18, see
    PROJECT_LOG.md): a STACK-API failure caused by something outside
    Author's own fields still got fed back as retry_feedback and retried
    with a genuinely different response every round — burning the whole
    round budget on a failure no content rewrite could ever fix. Round 2's
    response here is a real diff touching an unrelated field (proving this
    stops because the ERROR repeated, not because Author stopped trying),
    but the fake client's error text never changes regardless — confirms
    the loop stops after the 2nd identical failure rather than spending a
    pointless 3rd round (and returns a distinct stopped_reason with an
    explicit note, so whoever reads the session next knows this needs a
    human/code-level look, not another rewrite).
    """
    stack_api_client = _AlwaysFailsSameWayStackApiClient()
    round_two_diff = json.dumps([{
        "old_string": "FORBIDWORDS: diff",
        "new_string": "FORBIDWORDS: diff,invert",
    }])
    responses = [FIELDS_FORMAT_EXAMPLE, round_two_diff]

    class FakeBackend:
        def __init__(self):
            self.calls = 0

        def generate(self, **kwargs):
            text = responses[self.calls]
            self.calls += 1
            return FakeResponse(text=text, agent_label="author")

    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert stack_api_client.calls == 2, "must stop after the 2nd identical failure, never attempting a pointless 3rd round"
    assert result.succeeded is False
    assert result.stopped_reason == "stuck_error"
    assert result.rounds_used == 2

    # The engine's own words for BOTH failed rounds have to leave the loop —
    # this is the stuck_error case from 2026-08-01, where the Planner saw
    # only the stopped_reason and diagnosed by guesswork (see RoundFailure).
    assert [f.round_number for f in result.round_failures] == [1, 2]
    assert all("same STACK-API error every time" in f.text for f in result.round_failures)
    assert "STOPPED EARLY" in result.round_failures[-1].text, \
        "the early-stop note is part of why it failed, not just progress-log decoration"


def test_a_failure_that_never_reached_the_stack_api_still_records_why():
    """
    Not every failed round has a STACK-API message to carry: a scope
    violation, an unparseable response, or a diff that didn't apply all fail
    BEFORE any check runs, and `history` has no check result to read a reason
    off at all for those (which is exactly why round_failures is recorded
    from the loop's own failure text rather than derived from history). All
    three of the still-open live defects around wasted rounds are this shape,
    so a Planner reviewing one must not be told "FAILED" with nothing else.
    """
    stack_api_client = _RecordingStackApiClient()

    class FakeBackend:
        def generate(self, **kwargs):
            return FakeResponse(text=FIELDS_WITHOUT_GRADING, agent_label="author")

    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert stack_api_client.calls == 0
    # Two per round: the free in-round retry (since 2026-10-09 every check
    # before the STACK API gets one), then the failure that spends the round.
    assert [f.round_number for f in result.round_failures] == [1, 1, 2, 2, 3, 3]
    assert all("has no PRT" in f.text for f in result.round_failures)


# A fields block that PARSES fine and passes the scope check — a real PRT
# node is there — but can't be ASSEMBLED into XML: a blank TRUENEXT on a
# terminal node, instead of the key being omitted (as the Author's own
# prompt says to do there). Confirmed live, 2026-10-02: the Author wrote
# exactly this, and the unhandled ValueError from apply_fields_to_xml
# escaped this whole function, through build_question and
# _plan_build_and_review, and was only caught by agents/planned_authoring.py's
# crash boundary — which ended the question's WHOLE session as an
# unexpected failure, not one bad round of an ordinary, anticipated kind of
# Author mistake.
FIELDS_WITH_AN_UNASSEMBLABLE_PRT = FIELDS_FORMAT_EXAMPLE.replace(
    # Not a blank TRUENEXT any more: since 2026-10-13 that reads as "the tree ends here".
    # Anchored on the worked example's scores (written out since 2026-10-20).
    "TANS: ta1\nTRUESCORE: 1\n", "TANS: ta1\nTRUENEXT: two\nTRUESCORE: 1\n",
)
assert "TRUENEXT: two" in FIELDS_WITH_AN_UNASSEMBLABLE_PRT, "the anchor above no longer matches the worked example"


def test_a_fields_block_that_cannot_be_assembled_is_retried_not_crashed():
    """
    Regression for the live crash: a round whose fields parse and pass the
    scope check, but raise ValueError when apply_fields_to_xml tries to
    assemble them into XML, must be treated exactly like the
    parse_author_fields failure just above it in the loop (retry with the
    real error as feedback) — not propagate out of this function at all.
    """
    stack_api_client = _RecordingStackApiClient()
    responses = [FIELDS_WITH_AN_UNASSEMBLABLE_PRT, FIELDS_FORMAT_EXAMPLE]

    class FakeBackend:
        def __init__(self):
            self.calls = 0
            self.seen_feedback = []

        def generate(self, **kwargs):
            self.seen_feedback.append(kwargs.get("user_message", ""))
            text = responses[self.calls]
            self.calls += 1
            return FakeResponse(text=text, agent_label="author")

    backend = FakeBackend()
    result = propose_and_validate_question(
        backend, "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert result.succeeded is True, "the bad round must not crash the whole call — round 2 passes"
    assert stack_api_client.calls == 1, "the unassemblable round never reaches the STACK API at all"
    assert [f.round_number for f in result.round_failures] == [1]
    assert "TRUENEXT" in result.round_failures[0].text
    assert "TRUENEXT" in backend.seen_feedback[1], "the real error must reach the Author as retry feedback"


def test_only_the_rounds_that_actually_failed_are_recorded():
    """
    A build that fails round 1 and passes round 2 must record exactly one
    failure. Over-recording matters as much as under-recording here: the
    summary decides whether to show these by counting them, and a passing
    round logged as a failure would put solved problems in front of the
    critic (see summarize_build_result's "Only on a FAILURE").
    """
    stack_api_client = _FailFirstThenPassStackApiClient()
    round_two_diff = json.dumps([{
        "old_string": "FORBIDWORDS: diff",
        "new_string": "FORBIDWORDS: diff,invert",
    }])
    responses = [FIELDS_FORMAT_EXAMPLE, round_two_diff]

    class FakeBackend:
        def __init__(self):
            self.calls = 0

        def generate(self, **kwargs):
            text = responses[self.calls]
            self.calls += 1
            return FakeResponse(text=text, agent_label="author")

    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert result.succeeded is True
    assert [f.round_number for f in result.round_failures] == [1]
    assert "forcing round 2" in result.round_failures[0].text


class _AlwaysFailsDifferentlyStackApiClient:
    """Fails every call with a DIFFERENT message — a guard against false positives: must exhaust the normal round budget, not trip the identical-failure circuit breaker."""

    def __init__(self):
        self.calls = 0

    def check_question(self, xml):
        self.calls += 1
        return StackApiCheckResult(passed=False, messages=[f"distinct failure #{self.calls}"])


def test_different_stack_api_failures_are_not_treated_as_stuck():
    """Genuinely different failures each round are ordinary retries, not a stuck error — must still use the full round budget."""
    stack_api_client = _AlwaysFailsDifferentlyStackApiClient()
    round_two_diff = json.dumps([{
        "old_string": "FORBIDWORDS: diff",
        "new_string": "FORBIDWORDS: diff,invert",
    }])
    round_three_diff = json.dumps([{
        "old_string": "FORBIDWORDS: diff,invert",
        "new_string": "FORBIDWORDS: diff,invert,other",
    }])
    responses = [FIELDS_FORMAT_EXAMPLE, round_two_diff, round_three_diff]

    class FakeBackend:
        def __init__(self):
            self.calls = 0

        def generate(self, **kwargs):
            text = responses[self.calls]
            self.calls += 1
            return FakeResponse(text=text, agent_label="author")

    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert stack_api_client.calls == 3, "genuinely different failures each round must use the full round budget"
    assert result.succeeded is False
    assert result.stopped_reason == "exhausted_rounds"


# --- the retriever seam (2026-07-31) ----------------------------------------

def test_round_ones_reference_text_reaches_the_author_and_is_labelled():
    """
    The sheets have to arrive introduced, not spliced in raw — a bare paste
    with no header is indistinguishable from the instructions around it.

    Since 2026-08-10 they arrive as the system prompt's TAIL block, not in
    the user message: byte-stable across retry rounds so consecutive rounds
    cache-READ it instead of re-writing ~27k tokens per round (measured
    0.9x read:write on the 08-01 sittings — see agents/question_editor.py's
    "SECOND SYSTEM BLOCK" section). This test pins both the labelling AND
    the placement, because sheets quietly moving back into the per-round
    user message would silently reintroduce the cost without failing
    anything else.
    """
    stack_api_client = _RecordingStackApiClient()

    class FakeBackend:
        def __init__(self):
            self.calls = []

        def generate(self, **kwargs):
            self.calls.append(kwargs)
            return FakeResponse(text=FIELDS_FORMAT_EXAMPLE, agent_label="author")

    backend = FakeBackend()
    propose_and_validate_question(
        backend, "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
        reference_text="===== CAS/Matrix.md =====\nMatrices are fiddly.",
    )

    tail = backend.calls[0]["system_prompt_tail"]
    assert "REFERENCE CHEAT-SHEETS" in tail
    assert "Matrices are fiddly." in tail
    assert "Matrices are fiddly." not in backend.calls[0]["user_message"], \
        "sheets must ride the cached tail block, not the per-round user message"


def test_refresh_references_is_called_only_on_a_retry_and_sees_why_it_failed():
    """
    Round 1's sheets were chosen from the plan by the caller, so re-choosing
    them before the very first attempt would be a wasted call with nothing new
    to go on. From round 2 the callback gets the fields that failed and the
    engine's own complaint — that's what makes the retry change what the
    Author is READING, not just ask it again (Michele, 2026-07-30).
    """
    stack_api_client = _FailFirstThenPassStackApiClient()
    seen = []

    def refresh(failed_fields, why):
        seen.append((failed_fields, why))
        return "===== replacement sheet ====="

    class FakeBackend:
        def __init__(self):
            self.calls = []

        def generate(self, **kwargs):
            self.calls.append(kwargs)
            return FakeResponse(text=FIELDS_FORMAT_EXAMPLE, agent_label="author")

    backend = FakeBackend()
    result = propose_and_validate_question(
        backend, "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
        reference_text="===== original sheet =====", refresh_references=refresh,
    )

    assert result.succeeded is True
    assert len(seen) == 1, "refreshed once, before round 2 — never before round 1"
    failed_fields, why = seen[0]
    assert "QUESTIONTEXT:" in failed_fields
    assert "synthetic first-round failure" in why
    assert "original sheet" in backend.calls[0]["system_prompt_tail"]
    # Since 2026-10-21 round 1's sheets stay in the tail, byte for byte, so
    # the cache keeps reading them; the new one rides in the retry message.
    assert backend.calls[1]["system_prompt_tail"] == backend.calls[0]["system_prompt_tail"]
    assert "replacement sheet" in backend.calls[1]["user_message"]
    assert "replacement sheet" not in backend.calls[1]["system_prompt_tail"]


def test_the_desk_s_quotes_for_a_failure_reach_the_retry():
    """
    With the docs reader on, the retry's reference is the desk's quoted lines
    (agents/docs_reader.py), which have no sheet header: they were dropped with
    the sheets already given, so the Author never saw them (2026-11-25).
    """
    from agents.docs_reader import QUOTED
    stack_api_client = _FailFirstThenPassStackApiClient()
    quotes = f"{QUOTED}\n=== cheat-sheets/Matrix_input.md ===\nUse a validator."

    class FakeBackend:
        def __init__(self):
            self.calls = []

        def generate(self, **kwargs):
            self.calls.append(kwargs)
            return FakeResponse(text=FIELDS_FORMAT_EXAMPLE, agent_label="author")

    backend = FakeBackend()
    propose_and_validate_question(
        backend, "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
        reference_text=f"{QUOTED}\n=== cheat-sheets/CASText.md ===\nTags.", refresh_references=lambda f, w: quotes,
    )
    assert "Use a validator." in backend.calls[1]["user_message"]


def test_new_reference_keeps_new_sheets_and_quotes_and_drops_what_was_given():
    from agents.authoring_loop import new_reference
    from agents.docs_reader import QUOTED, QUOTED_EXAMPLES
    from agents.retriever import paste_reference
    sheets = {"A.md": "a", "B.md": "b"}
    given = paste_reference(["A.md"], sheets)
    quotes = f"{QUOTED}\n=== x.md ===\nline\n\n{QUOTED_EXAMPLES}\n=== ex ===\nNODE 0:"
    fresh = paste_reference(["A.md", "B.md"], sheets) + "\n\n" + quotes
    added = new_reference(fresh, given)
    assert "===== B.md =====" in added and "===== A.md =====" not in added and quotes in added
    assert new_reference(fresh, given + "\n\n" + added) == ""
    assert new_reference(quotes, "") == quotes


def test_an_incoming_retry_feedback_reaches_the_very_first_round():
    """
    A caller running this loop one phase at a time (agents/retrieved_authoring.py
    on a Planner REJECT) needs round 1 to already know what went wrong last
    time; without it the Author starts the round blind and re-derives a
    failure the pipeline already knows about.
    """
    stack_api_client = _RecordingStackApiClient()

    class FakeBackend:
        def __init__(self):
            self.calls = []

        def generate(self, **kwargs):
            self.calls.append(kwargs)
            return FakeResponse(text=FIELDS_FORMAT_EXAMPLE, agent_label="author")

    backend = FakeBackend()
    propose_and_validate_question(
        backend, "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
        retry_feedback="the previous phase ended on: TANS is undefined",
    )

    assert "TANS is undefined" in backend.calls[0]["user_message"]


# === the format stage's free in-round retry (2026-08-10, defects 2 and 3) ====

class _SequencedBackend:
    """Replies in order, recording every call — for scripting format failures then recoveries."""

    def __init__(self, texts):
        self.texts = list(texts)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(text=self.texts.pop(0), agent_label="author")


def test_an_empty_diff_against_a_confirmed_failure_is_retried_without_spending_the_round():
    """
    Defect 2 of the 08-01 sittings, three times live: the Author answered a
    FAILING round with [] — sanctioned by the template's own "if nothing
    needs to change" rule — and the loop burned a full validation round
    re-checking unchanged fields. Now: one immediate re-ask, same round,
    with the original failure AND the format complaint both in front of it.
    """
    stack_api_client = _RecordingStackApiClient()
    backend = _SequencedBackend(["[]", FIELDS_FORMAT_EXAMPLE])

    result = propose_and_validate_question(
        backend, "topic", FIELDS_FORMAT_EXAMPLE, "fix it", "Sample Question",
        stack_api_client=stack_api_client,
        retry_feedback="the previous phase FAILED: TANS is undefined",
    )

    assert result.succeeded is True
    assert result.rounds_used == 1, "the empty diff must not consume a validation round"
    assert len(backend.calls) == 2
    second_ask = backend.calls[1]["user_message"]
    assert "empty diff" in second_ask, "the re-ask must name the format problem"
    assert "TANS is undefined" in second_ask, "the original failure must survive the re-ask"


def test_an_empty_diff_with_no_prior_failure_is_still_a_legal_no_op():
    """
    The other half of the rule, deliberately: [] on a round with no confirmed
    failure means "nothing needs changing" and proceeds to the free check as
    before. Only a FAILING round makes an empty diff senseless.
    """
    stack_api_client = _RecordingStackApiClient()
    backend = _SequencedBackend(["[]"])

    result = propose_and_validate_question(
        backend, "topic", FIELDS_FORMAT_EXAMPLE, "review it", "Sample Question",
        stack_api_client=stack_api_client,
    )

    assert result.succeeded is True
    assert len(backend.calls) == 1


def test_a_failed_diff_is_retried_in_round_with_the_closest_real_text_quoted():
    """
    Defect 3 of the 08-01 sittings: `old_string was not found` burned a whole
    round, and the Author — which had the right diagnosis — lost it to string
    matching and had to re-guess from memory. Now the same round re-asks
    immediately, quoting the closest text actually in the document so it can
    re-anchor (here: the real line differs from the target by one space).
    """
    stack_api_client = _RecordingStackApiClient()
    near_miss_diff = json.dumps([{
        "old_string": "FORBIDWORDS:  diff",  # double space — not in the document
        "new_string": "FORBIDWORDS: diff,invert",
    }])
    good_diff = json.dumps([{
        "old_string": "FORBIDWORDS: diff",
        "new_string": "FORBIDWORDS: diff,invert",
    }])
    backend = _SequencedBackend([near_miss_diff, good_diff])

    result = propose_and_validate_question(
        backend, "topic", FIELDS_FORMAT_EXAMPLE, "fix it", "Sample Question",
        stack_api_client=stack_api_client,
    )

    assert result.succeeded is True
    assert result.rounds_used == 1, "the failed apply must not consume a validation round"
    assert len(backend.calls) == 2
    second_ask = backend.calls[1]["user_message"]
    assert "closest text actually in the document" in second_ask
    assert "FORBIDWORDS: diff" in second_ask, "the near-miss must quote the REAL line to re-anchor on"


def test_the_free_format_retry_is_bounded_at_one_per_round():
    """
    A second format failure consumes the round exactly as before — the free
    retry salvages a round, it must never become a loop. Worst case is
    2 x max_rounds Author calls, then an honest exhausted_rounds.
    """
    stack_api_client = _RecordingStackApiClient()
    backend = _SequencedBackend(["not a diff or fields"] * 6)

    result = propose_and_validate_question(
        backend, "topic", FIELDS_FORMAT_EXAMPLE, "fix it", "Sample Question",
        stack_api_client=stack_api_client,
    )

    assert result.succeeded is False
    assert result.stopped_reason == "exhausted_rounds"
    assert len(backend.calls) == 6, "exactly one free retry per round, never more"
    assert stack_api_client.calls == 0
    # Both attempts' reasons still leave the loop (see RoundFailure), the
    # recovered ones labelled as such.
    assert len(result.round_failures) == 6
    assert sum("Recovered without spending a round" in f.text for f in result.round_failures) == 3


# === Qtest observations ride the result out of the loop (2026-08-13) ==========

class _PassesWithObservationsStackApiClient:
    """Passes, but with a sub-full-marks qtest mismatch recorded as an observation — the severity split's normal case."""

    def __init__(self):
        from agents.stack_api_client import QtestObservation
        self.observation = QtestObservation(
            testcase="2", prt_name="prt_ans1", entered="ans1='x+1'",
            expected_score="0", expected_penalty="0", expected_note="prt_ans1-2-T",
            observed_score="0", observed_penalty="0.1",
            observed_note="prt_ans1-1-F | prt_ans1-2-T",
        )

    def check_question(self, xml):
        return StackApiCheckResult(
            passed=True,
            messages=["All blocking checks passed. 1 qtest observation(s) recorded"],
            observations=[self.observation],
        )


def test_a_passing_rounds_observations_leave_the_loop_on_the_result():
    """
    The severity split's whole point at this layer: a build that passes WITH
    observations must carry them out for the Planner review to resolve —
    dropping them here would silently re-create the old behavior where the
    only way a qtest mismatch reached anyone was by failing the build.
    """
    stack_api_client = _PassesWithObservationsStackApiClient()

    class FakeBackend:
        def generate(self, **kwargs):
            return FakeResponse(text=FIELDS_FORMAT_EXAMPLE, agent_label="author")

    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
    )

    assert result.succeeded is True
    assert len(result.observations) == 1
    assert result.observations[0].testcase == "2"


def test_every_local_problem_is_reported_at_once_and_costs_no_round():
    """
    Live 2026-10-09: an empty TRUENEXT failed one round, missing node
    DESCRIPTIONs the next, each with its own Retriever call. Both are local
    checks: they now arrive together, and the free in-round retry fixes them.
    """
    two_mistakes = FIELDS_WITH_AN_UNASSEMBLABLE_PRT[:FIELDS_WITH_AN_UNASSEMBLABLE_PRT.index("QTEST 1:")]
    responses = [two_mistakes, FIELDS_FORMAT_EXAMPLE]
    stack_api_client = _RecordingStackApiClient()
    refreshed = []

    class FakeBackend:
        def __init__(self):
            self.feedback = []

        def generate(self, **kwargs):
            self.feedback.append(kwargs.get("user_message", ""))
            return FakeResponse(text=responses[len(self.feedback) - 1], agent_label="author")

    backend = FakeBackend()
    result = propose_and_validate_question(
        backend, "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
        refresh_references=lambda fields, why: refreshed.append(why) or "",
    )

    assert result.succeeded is True
    assert "TRUENEXT" in backend.feedback[1] and "no QTEST sections" in backend.feedback[1]
    assert [f.round_number for f in result.round_failures] == [1], "recovered inside round 1"
    assert refreshed == [], "no Retriever call for a mistake the local checks named"


def test_a_round_lost_to_local_problems_does_not_call_the_retriever():
    """Two local failures spend round 1; round 2 re-asks the Author without re-choosing sheets."""
    responses = [FIELDS_WITHOUT_GRADING, FIELDS_WITHOUT_GRADING, FIELDS_FORMAT_EXAMPLE]
    refreshed = []

    class FakeBackend:
        def __init__(self):
            self.calls = 0

        def generate(self, **kwargs):
            self.calls += 1
            return FakeResponse(text=responses[self.calls - 1], agent_label="author")

    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=_RecordingStackApiClient(),
        refresh_references=lambda fields, why: refreshed.append(why) or "",
    )

    assert result.succeeded is True
    assert refreshed == []


def test_ours_code_tools_mend_a_new_questions_fields_and_leave_an_edit_alone():
    """2026-11-03 (agents/fields_tidy.py): a note in the Maxima becomes a comment, before the STACK API."""
    noted = FIELDS_FORMAT_EXAMPLE.replace("QUESTIONVARIABLES:\n", "QUESTIONVARIABLES:\nThe values are drawn below.\n", 1)
    assert noted != FIELDS_FORMAT_EXAMPLE

    class FakeBackend:
        def generate(self, **kwargs):
            return FakeResponse(text=noted, agent_label="author")

    stack_api_client = _RecordingStackApiClient()
    result = propose_and_validate_question(
        FakeBackend(), "topic", "", "write it", "Sample Question", stack_api_client=stack_api_client,
        code_tools=("tidy_maxima", "tidy_castext"),
    )
    assert result.succeeded and stack_api_client.calls == 1
    assert "/* The values are drawn below. */" in result.final_fields

    from agents.fields_tidy import tidy_fields
    import agents.authoring_loop as loop
    seen = []
    original = loop.tidy_fields
    loop.tidy_fields = lambda fields, tools: (seen.append(tuple(tools)), original(fields, tools))[1]
    try:
        propose_and_validate_question(
            FakeBackend(), "topic", FIELDS_FORMAT_EXAMPLE, "change it", "Sample Question",
            stack_api_client=_RecordingStackApiClient(), code_tools=("tidy_maxima",),
        )
    finally:
        loop.tidy_fields = original
    assert seen and all(tools == () for tools in seen), "an edit keeps what nobody asked to change"
    assert tidy_fields is original


def test_the_engine_check_tells_what_passed_with_imperfections_and_leaves_out_coinciding_variants(monkeypatch):
    """2026-11-26: a route with marks no test reaches, a clumsy display and variants left out are warnings, never a
    failed round; the variants left out are not deployed."""
    from types import SimpleNamespace
    import agents.authoring_loop as loop
    from agents.qtest_observation import Observation
    xml = '<quiz><question type="stack"><questionvariables><text>a: rand(5);</text></questionvariables></question></quiz>'
    monkeypatch.setattr(loop, "observe_qtests", lambda x, c: Observation(
        xml=x, observed=True, drop_seeds=["7"], warnings=["ans1 = m1 ... variant 7 ... left out"]))
    monkeypatch.setattr(loop, "unseen_mark_problems", lambda x, seen: ["prt1: a route no test case reaches"])
    monkeypatch.setattr(loop, "stamp_stack_version", lambda x, v: x)
    checked = {}

    def check_question(x):
        checked["xml"] = x
        return SimpleNamespace(passed=True, messages=["ok"], observations=[], connection_error="",
                               warnings=["Variant 3, question text: a coefficient 0 or ±1 printed: `1x`."])
    engine = loop.check_with_engine(xml, SimpleNamespace(check_question=check_question), None, say=lambda *a, **k: None)
    assert engine.check_result.passed
    assert engine.warnings == ["ans1 = m1 ... variant 7 ... left out", "prt1: a route no test case reaches",
                               "Variant 3, question text: a coefficient 0 or ±1 printed: `1x`."]
    assert "<deployedseed>7</deployedseed>" not in checked["xml"] and "<deployedseed>6</deployedseed>" in checked["xml"]


def test_a_small_change_is_not_made_to_mend_what_the_question_lacked_before():
    """
    Regression, 2026-12-28: "make the numbers smaller, change nothing else" on a question with no tests and no
    hint came back with feedback, a label and six tests. The Author's one-line edit was right; the checks refused it.
    """
    from agents.author_fields import FIELDS_FORMAT_EXAMPLE
    from agents.authoring_loop import _same_draw, without_the_builds_tests
    from agents.question_fields_bridge import apply_fields_to_xml
    bare = FIELDS_FORMAT_EXAMPLE[:FIELDS_FORMAT_EXAMPLE.index("QTEST 1:")].rstrip() + "\n"
    line = next(l for l in bare.splitlines() if l.startswith("a: "))
    edit = json.dumps([{"old_string": line, "new_string": "a: 2;"}])

    def change(only_that):
        calls = []
        backend = type("FakeBackend", (), {"generate": lambda self, **kwargs: (
            calls.append(1) or FakeResponse(text=edit, agent_label="author"))})()
        result = propose_and_validate_question(
            backend, "smaller numbers", bare, "only that", "Sample", stack_api_client=_RecordingStackApiClient(),
            existing_xml=apply_fields_to_xml("", bare, "Sample"), only_that=only_that, max_rounds=1)
        return result, len(calls)

    result, calls = change(True)
    assert result.succeeded and calls == 1 and "a: 2;" in result.final_xml
    assert not change(False)[0].succeeded   # a build still asks for its tests

    assert _same_draw("<questionvariables><text>a: 1;</text></questionvariables><p/>", "<questionvariables><text>a: 1; </text></questionvariables>")
    assert not _same_draw("<questionvariables><text>a: 1;</text></questionvariables>", result.final_xml) and not _same_draw("", "")

    built = "<q><qtest><description>The model answers</description></qtest><qtest><description>Mine</description></qtest>" \
            "<qtest><description>ans1: 0 (tried by the build)</description></qtest></q>"
    assert without_the_builds_tests(built, "") == "<q><qtest><description>Mine</description></qtest></q>"
    assert without_the_builds_tests(built, built) == built   # those it had before stay


def test_a_rewrite_of_two_sections_keeps_the_rest_of_the_question():
    """T17, 2026-12-30: a reply with only the changed sections became the question, and no later edit could pass."""
    from agents.author_fields import parse_author_fields, whole_again
    from agents.authoring_loop import read_reply
    before = parse_author_fields(FIELDS_FORMAT_EXAMPLE)
    _, fields, problem = read_reply("QUESTIONVARIABLES:\nzz: 7;\n\nGENERALFEEDBACK:\n<p>New.</p>", FIELDS_FORMAT_EXAMPLE, "failed", say=lambda *a, **k: None)
    now = parse_author_fields(fields)
    assert problem is None and now.question_variables == "zz: 7;" and now.general_feedback == "<p>New.</p>"
    assert (now.question_text, now.inputs, now.prt_spec, now.qtest_spec) == (before.question_text, before.inputs, before.prt_spec, before.qtest_spec)
    whole = "QUESTIONTEXT:\n<p>a</p>\n\nQUESTIONVARIABLES:\nb: 1;"
    assert whole_again(whole, FIELDS_FORMAT_EXAMPLE) == whole, "a real rewrite may leave a tree out: that deletes it"
    assert whole_again("QUESTIONVARIABLES:\nb: 1;", "") == "QUESTIONVARIABLES:\nb: 1;", "a new question has nothing to complete it with"
