"""
agents/backend.py's `_build_system_param()` and
`_apply_cache_control_to_last_message()` — the pure, deterministic parts of
request construction (no API call involved), pulled out specifically so
these caching shapes can be tested directly. Most of
AnthropicBackend.generate() stays live-test territory, same as every other
real-model-call path in this project — with one deliberate exception: the
empty-final-reply handling (2026-08-13, see EmptyFinalReplyError), which
exists BECAUSE a live failure shape needed deterministic protection, so it
is replayed here against a fake client rather than waiting for the API to
misbehave again on cue.

Also covers backoff_delay_seconds()/retry_with_backoff() (added 2026-07-23
for running several live tests in parallel against one shared Anthropic/
DeepSeek account — see PROJECT_LOG.md): both are pure/mockable enough to
test without a real API call — a fake exception stands in for a real
RateLimitError/APIConnectionError/InternalServerError, and time.sleep (called
through agents/run_control.py's sleep_unless_stopped) is monkeypatched so
these tests don't actually wait out a real backoff delay.
"""

import json
from types import SimpleNamespace

import anthropic
import pytest

import agents.run_control as run_control_module
from agents.live_thinking import read_live_thinking
from agents.session import current_session
from agents.backend import (
    AnthropicBackend,
    EmptyFinalReplyError,
    ResponseCutOffError,
    _apply_cache_control_to_last_message,
    _build_system_param,
    _finalize_response_text,
    backoff_delay_seconds,
    retry_with_backoff,
)


class _FakeRetryableError(Exception):
    """Stands in for anthropic.RateLimitError/APIConnectionError/InternalServerError — a transient error retry_with_backoff should retry."""


class _FakeOtherError(Exception):
    """Stands in for any non-retryable error (a real bad request, a refusal) — retry_with_backoff must never retry this."""


def test_no_tail_produces_the_original_single_cached_block():
    """Omitting system_prompt_tail must reproduce the exact previous single-block shape, unchanged."""
    cache_control = {"type": "ephemeral"}
    param = _build_system_param("shared text", None, cache_control)
    assert param == [{"type": "text", "text": "shared text", "cache_control": cache_control}]


def test_a_tail_becomes_its_own_second_block_with_its_own_cache_control():
    """The whole point: a tail is a SEPARATE block, not concatenated into one string — each independently cached."""
    cache_control = {"type": "ephemeral", "ttl": "1h"}
    param = _build_system_param("shared text", "role-specific tail", cache_control)
    assert param == [
        {"type": "text", "text": "shared text", "cache_control": cache_control},
        {"type": "text", "text": "role-specific tail", "cache_control": cache_control},
    ]


def test_the_shared_block_is_byte_identical_regardless_of_the_tail():
    """
    The actual property this whole feature exists for: two calls with the
    SAME shared prefix but DIFFERENT tails (e.g. Author's vs Reviewer's own
    role-specific text) must produce an identical first block — that's what
    lets Anthropic's cache match on it regardless of which role is calling.
    """
    cache_control = {"type": "ephemeral"}
    author_param = _build_system_param("shared text", "author-only tail", cache_control)
    reviewer_param = _build_system_param("shared text", "reviewer-only tail", cache_control)
    assert author_param[0] == reviewer_param[0]
    assert author_param[1] != reviewer_param[1]


def test_empty_string_tail_is_treated_the_same_as_no_tail():
    """An empty-string tail is falsy — same as None, no second block, not a block containing an empty string."""
    cache_control = {"type": "ephemeral"}
    param = _build_system_param("shared text", "", cache_control)
    assert len(param) == 1


def test_string_content_becomes_a_cached_text_block():
    """
    The common case: a plain user-message string (what generate() always
    appends for conversation_history — see backend.py) gets turned into a
    single cache-controlled text block, not left as a string the API can't
    attach cache_control to.
    """
    cache_control = {"type": "ephemeral"}
    messages = [{"role": "user", "content": "hello"}]
    _apply_cache_control_to_last_message(messages, cache_control)
    assert messages == [{
        "role": "user",
        "content": [{"type": "text", "text": "hello", "cache_control": cache_control}],
    }]


def test_only_the_last_message_is_touched():
    """Earlier turns in the history must come out byte-identical — only the newest tail becomes the breakpoint."""
    cache_control = {"type": "ephemeral"}
    messages = [
        {"role": "user", "content": "first turn"},
        {"role": "assistant", "content": "first reply"},
        {"role": "user", "content": "second turn"},
    ]
    _apply_cache_control_to_last_message(messages, cache_control)
    assert messages[0] == {"role": "user", "content": "first turn"}
    assert messages[1] == {"role": "assistant", "content": "first reply"}
    assert messages[2]["content"][0]["cache_control"] == cache_control


def test_list_content_gets_cache_control_on_its_last_block_only():
    """
    A tool-result turn's content is already a list of blocks (see
    generate()'s tool_results) — only the LAST block gets cache_control,
    and every earlier block in that same message is left untouched.
    """
    cache_control = {"type": "ephemeral"}
    messages = [{
        "role": "user",
        "content": [
            {"type": "tool_result", "tool_use_id": "a", "content": "first result"},
            {"type": "tool_result", "tool_use_id": "b", "content": "second result"},
        ],
    }]
    _apply_cache_control_to_last_message(messages, cache_control)
    assert messages[0]["content"][0] == {"type": "tool_result", "tool_use_id": "a", "content": "first result"}
    assert messages[0]["content"][1] == {
        "type": "tool_result", "tool_use_id": "b", "content": "second result", "cache_control": cache_control,
    }


def test_empty_messages_list_is_a_no_op():
    """Nothing to mark a breakpoint on — must not raise on an IndexError-prone empty list."""
    messages = []
    _apply_cache_control_to_last_message(messages, {"type": "ephemeral"})
    assert messages == []


# === _finalize_response_text() — the strip_code_fence gate ===
#
# Regression tests for a real bug found live (2026-07-21, DeepSeek V4 Pro):
# a Reviewer response fenced only its embedded SELF_FIX_DIFF JSON in a
# "```json ... ```" block while VERDICT:/SELF_FIXED:/KEY_FACTS: sat outside
# it, unfenced. The unconditional "keep only the last fence" behavior
# discarded everything except that JSON snippet — verdict, self-fixed list,
# and key facts all vanished — and the orchestration layer read the
# resulting empty sections as "nothing to fix," silently approving a draft
# with still-broken placeholder PRTs. See PROJECT_LOG.md.

_EMBEDDED_FENCE_RESPONSE = (
    "VERDICT: NEEDS REVISION\n"
    "SELF_FIXED:\n- fixed the broken PRT\n"
    "SELF_FIX_DIFF:\n```json\n"
    '[{"old_string": "a", "new_string": "b"}]\n'
    "```\n"
    "KEY_FACTS:\n- (none)"
)


def test_strip_code_fence_true_keeps_only_the_embedded_fence_the_old_behavior():
    """
    Pinned deliberately: this is the EXISTING behavior for every call site
    that still wants it (Author, Concierge, Planner, Reviewer's own
    fix_own_revision) — nothing here may change for them.
    """
    result = _finalize_response_text(_EMBEDDED_FENCE_RESPONSE, strip_code_fence=True)
    assert result == '[{"old_string": "a", "new_string": "b"}]'
    assert "VERDICT" not in result
    assert "KEY_FACTS" not in result


def test_strip_code_fence_false_preserves_the_whole_structured_response():
    """
    THE fix: Reviewer's full review_question() call passes
    strip_code_fence=False, so an embedded fence never swallows the
    structured content around it.
    """
    result = _finalize_response_text(_EMBEDDED_FENCE_RESPONSE, strip_code_fence=False)
    assert "VERDICT: NEEDS REVISION" in result
    assert "SELF_FIXED:" in result
    assert "KEY_FACTS:" in result
    assert '[{"old_string": "a", "new_string": "b"}]' in result


def test_strip_code_fence_false_still_strips_surrounding_whitespace():
    assert _finalize_response_text("  hello  \n", strip_code_fence=False) == "hello"


def test_strip_code_fence_true_with_no_fence_at_all_is_unaffected_by_the_flag():
    """A plain, unfenced response is identical either way — the flag only matters when a fence is actually present."""
    plain = "VERDICT: LOOKS GOOD\nSELF_FIXED:\n- (none)"
    assert _finalize_response_text(plain, strip_code_fence=True) == plain
    assert _finalize_response_text(plain, strip_code_fence=False) == plain


def test_backoff_delay_doubles_each_attempt_up_to_the_cap():
    """1s, 2s, 4s, 8s... capped at max_delay_seconds — the schedule retry_with_backoff actually runs on."""
    assert backoff_delay_seconds(1, base_delay_seconds=1.0, max_delay_seconds=100.0) == 1.0
    assert backoff_delay_seconds(2, base_delay_seconds=1.0, max_delay_seconds=100.0) == 2.0
    assert backoff_delay_seconds(3, base_delay_seconds=1.0, max_delay_seconds=100.0) == 4.0
    assert backoff_delay_seconds(4, base_delay_seconds=1.0, max_delay_seconds=100.0) == 8.0


def test_backoff_delay_is_capped_rather_than_growing_unbounded():
    """A late attempt's raw doubled value (1.0 * 2**9 = 512) must be clamped to max_delay_seconds, not returned as-is."""
    assert backoff_delay_seconds(10, base_delay_seconds=1.0, max_delay_seconds=60.0) == 60.0


def test_retry_with_backoff_returns_the_first_successful_result_without_sleeping(monkeypatch):
    sleep_calls = []
    monkeypatch.setattr(run_control_module.time, "sleep", lambda seconds: sleep_calls.append(seconds))

    result = retry_with_backoff(lambda: "ok", (_FakeRetryableError,), agent_label="test")

    assert result == "ok"
    assert sleep_calls == []


def test_retry_with_backoff_retries_a_transient_error_then_succeeds(monkeypatch):
    """The real scenario this exists for: a 429/529 on the first attempt or two, then a clean response."""
    sleep_calls = []
    monkeypatch.setattr(run_control_module.time, "sleep", lambda seconds: sleep_calls.append(seconds))

    attempts_made = []

    def flaky_call():
        attempts_made.append(1)
        if len(attempts_made) < 3:
            raise _FakeRetryableError("rate limited")
        return "ok on the third try"

    result = retry_with_backoff(
        flaky_call, (_FakeRetryableError,), agent_label="test",
        base_delay_seconds=0.01, max_delay_seconds=1.0,
    )

    assert result == "ok on the third try"
    assert len(attempts_made) == 3
    assert len(sleep_calls) == 2  # one sleep between each failed attempt and the next


def test_retry_with_backoff_reraises_a_non_retryable_error_immediately(monkeypatch):
    """A real error (not in retryable_errors) must never be retried — it should propagate on the very first attempt."""
    sleep_calls = []
    monkeypatch.setattr(run_control_module.time, "sleep", lambda seconds: sleep_calls.append(seconds))
    attempts_made = []

    def always_fails_differently():
        attempts_made.append(1)
        raise _FakeOtherError("bad request")

    try:
        retry_with_backoff(always_fails_differently, (_FakeRetryableError,), agent_label="test")
        assert False, "expected _FakeOtherError to propagate"
    except _FakeOtherError:
        pass

    assert len(attempts_made) == 1
    assert sleep_calls == []


def test_retry_with_backoff_gives_up_after_max_attempts(monkeypatch):
    """Sustained failure (the account really is rate-limited) must eventually surface, not retry forever."""
    monkeypatch.setattr(run_control_module.time, "sleep", lambda seconds: None)
    attempts_made = []

    def always_retryable():
        attempts_made.append(1)
        raise _FakeRetryableError("still rate limited")

    try:
        retry_with_backoff(
            always_retryable, (_FakeRetryableError,), agent_label="test",
            max_attempts=3, base_delay_seconds=0.01, max_delay_seconds=1.0,
        )
        assert False, "expected _FakeRetryableError to propagate after exhausting retries"
    except _FakeRetryableError:
        pass

    assert len(attempts_made) == 3


# === The empty-final-reply protection (2026-08-13) ============================
#
# Confirmed live, three times in one sitting: the API returned stop_reason
# "end_turn" with NO text block at all, each time crashing a whole build
# session — and because the HTTP call itself succeeded, retry_with_backoff's
# transient-error protection never saw it. These tests replay that exact
# response shape against a fake client: one free re-ask absorbs a one-off
# empty reply; a second empty reply raises EmptyFinalReplyError carrying the
# usage that was billed across BOTH attempts, so the router can journal the
# real cost (see tests/test_backend_router.py for that half).

class _FakeStream:
    """Stands in for the SDK's streaming context manager — no events, just the final message."""

    def __init__(self, message):
        self._message = message

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        return iter(())

    def get_final_message(self):
        return self._message


class _FakeAnthropicClient:
    """Returns one scripted final message per stream() call, in order."""

    def __init__(self, final_messages):
        queue = list(final_messages)
        self.stream_calls = []

        class _Messages:
            def stream(inner_self, **kwargs):
                self.stream_calls.append(kwargs)
                return _FakeStream(queue.pop(0))

        self.messages = _Messages()


def _final_message(blocks):
    return SimpleNamespace(
        stop_reason="end_turn",
        content=blocks,
        usage=SimpleNamespace(
            input_tokens=10, output_tokens=5,
            cache_creation_input_tokens=0, cache_read_input_tokens=0,
        ),
    )


_EMPTY_REPLY = lambda: _final_message([SimpleNamespace(type="thinking", thinking="hmm")])
_GOOD_REPLY = lambda: _final_message([SimpleNamespace(type="text", text="hello")])


def _backend_with_scripted_replies(monkeypatch, replies):
    # conftest's no_api_calls makes anthropic.Anthropic raise on purpose;
    # the constructor just needs to not explode before the fake client is
    # swapped in (same pattern as tests/test_backend_router.py's fixture).
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    backend = AnthropicBackend(model="claude-haiku-4-5")
    backend.client = _FakeAnthropicClient(replies)
    return backend


@pytest.mark.parametrize("model, takes_effort", [
    ("claude-haiku-4-5", False),            # a 400 if it gets either
    ("claude-haiku-4-5-20251001", False),   # not in the registry: the name decides
    ("claude-haiku-5-5", True),             # a Haiku that DOES take both
    ("claude-sonnet-5-5", True),
])
def test_thinking_and_effort_are_sent_by_the_registry_not_the_name(monkeypatch, model, takes_effort):
    """
    Until 2026-10-19 the backend left out thinking and effort for any model
    with "haiku" in its name. Haiku 5.5 takes both, so that check would have
    run it at its own default effort whatever the slider said, silently.
    """
    backend = _backend_with_scripted_replies(monkeypatch, [_GOOD_REPLY()])
    backend.pinned_model, backend.pinned_effort = model, "low"

    backend.generate(system_prompt="sys", user_message="hi", agent_label="retriever")

    sent = backend.client.stream_calls[0]
    if takes_effort:
        assert sent["output_config"] == {"effort": "low"}
        assert sent["thinking"]["type"] == "adaptive"
    else:
        assert "output_config" not in sent and "thinking" not in sent


def test_an_empty_final_reply_gets_one_free_reask_and_succeeds(monkeypatch):
    """The live failure shape, absorbed: first reply has no text block, the re-ask does — the call succeeds, and BOTH attempts' tokens are on the response."""
    backend = _backend_with_scripted_replies(monkeypatch, [_EMPTY_REPLY(), _GOOD_REPLY()])

    response = backend.generate(system_prompt="sys", user_message="hi", agent_label="retriever")

    assert response.text == "hello"
    assert len(backend.client.stream_calls) == 2, "exactly one re-ask, not zero, not a loop"
    assert response.input_tokens == 20, "the empty attempt's tokens were billed too and must be counted"
    assert response.output_tokens == 10


def test_two_empty_final_replies_raise_with_the_billed_usage_attached(monkeypatch):
    """Bounded at ONE free re-ask: a backend returning empty replies systematically must fail loudly — carrying what both attempts cost, for the router to journal."""
    backend = _backend_with_scripted_replies(monkeypatch, [_EMPTY_REPLY(), _EMPTY_REPLY()])

    with pytest.raises(EmptyFinalReplyError) as error_info:
        backend.generate(system_prompt="sys", user_message="hi", agent_label="retriever")

    error = error_info.value
    assert error.agent_label == "retriever"
    assert error.billed_model == "claude-haiku-4-5"
    assert error.billed_usage["input_tokens"] == 20, "both attempts' billed tokens must be carried"
    assert error.billed_usage["output_tokens"] == 10


def test_a_normal_reply_is_untouched_by_the_protection(monkeypatch):
    """The guard must not add calls to the ordinary path — one good reply, one API call."""
    backend = _backend_with_scripted_replies(monkeypatch, [_GOOD_REPLY()])

    response = backend.generate(system_prompt="sys", user_message="hi", agent_label="author")

    assert response.text == "hello"
    assert len(backend.client.stream_calls) == 1


def test_a_final_reply_split_across_text_blocks_keeps_every_block(monkeypatch):
    """
    With interleaved thinking a final reply legally arrives as SEVERAL text
    blocks with thinking between them. CONFIRMED LIVE (2026-09-02): a
    Planner review reply opened with a one-line code quote as its first
    text block, and extract_text_or_raise returned only that block — the
    question the Planner was actually asking the user was silently dropped,
    twice in one sitting, and each time the sitting stalled on a question
    nobody could see. Every text block must land on AgentResponse.text.
    """
    backend = _backend_with_scripted_replies(monkeypatch, [_final_message([
        SimpleNamespace(type="text", text="flag1: is(setequal(setify(ans1), X));"),
        SimpleNamespace(type="thinking", thinking="checking Maxima's set functions"),
        SimpleNamespace(type="text", text="\n\nsetequal is not a Maxima function. Reject with that feedback?"),
    ])])

    response = backend.generate(system_prompt="sys", user_message="hi", agent_label="planner")

    assert response.text == (
        "flag1: is(setequal(setify(ans1), X));"
        "\n\nsetequal is not a Maxima function. Reject with that feedback?"
    ), "every text block must survive, in order — not just the first"


# A reply the max_tokens ceiling cut off mid-answer — stop_reason "max_tokens",
# with whatever partial text existed when the room ran out. The Author hit this
# live on 2026-09-01 (a six-scenario Venn question that outgrew the 32K budget).
_CUT_OFF_REPLY = lambda: SimpleNamespace(
    stop_reason="max_tokens",
    content=[SimpleNamespace(type="text", text="<question><name>truncated mid-")],
    usage=SimpleNamespace(
        input_tokens=10, output_tokens=32000,
        cache_creation_input_tokens=0, cache_read_input_tokens=0,
    ),
)


def test_a_cut_off_reply_raises_with_the_billed_usage_attached(monkeypatch):
    """
    Regression for the 2026-09-01 live crash: a reply cut off at the
    max_tokens ceiling must fail loudly (the partial text is unusable), but
    as a ResponseCutOffError CARRYING the billed usage — the old bare
    RuntimeError carried nothing, so the sitting's single most expensive
    call (five minutes, a full 32K-token output budget) was the one call no
    cost record ever saw. The router's journaling half is
    tests/test_backend_router.py's cut-off test.
    """
    backend = _backend_with_scripted_replies(monkeypatch, [_CUT_OFF_REPLY()])

    with pytest.raises(ResponseCutOffError) as error_info:
        backend.generate(system_prompt="sys", user_message="hi", agent_label="author")

    error = error_info.value
    assert error.agent_label == "author"
    assert error.billed_model == "claude-haiku-4-5"
    assert error.billed_usage["output_tokens"] == 32000, "the cut-off attempt was billed in full and must be carried"
    assert isinstance(error, RuntimeError), "existing `except RuntimeError` sites must keep catching this"


# === Terminal tools (2026-08-24) ==============================================
#
# The fourth identical Retriever crash — the 2026-08-13 re-ask fired and came
# back empty one second later — showed those empty replies were never a blip:
# the Retriever's whole output is its select_sheets call, and the loop was
# sending the tool result back and asking for a closing reply the model had
# no reason to write. A caller can now name the tools that COMPLETE the call:
# the tool is executed (the executor records the decision) and generate()
# returns right there — one API call, no text required.

def _tool_use_message(blocks):
    return SimpleNamespace(
        stop_reason="tool_use",
        content=blocks,
        usage=SimpleNamespace(
            input_tokens=10, output_tokens=5,
            cache_creation_input_tokens=0, cache_read_input_tokens=0,
        ),
    )


def _select_sheets_call(paths, text_alongside=None):
    blocks = []
    if text_alongside is not None:
        blocks.append(SimpleNamespace(type="text", text=text_alongside))
    blocks.append(SimpleNamespace(type="tool_use", id="toolu_1", name="select_sheets", input={"paths": paths}))
    return _tool_use_message(blocks)


def _recording_executor():
    executed = []

    def execute(tool_name, tool_input):
        executed.append((tool_name, tool_input))
        return "Selection recorded."

    return execute, executed


def test_a_terminal_tool_call_completes_the_call_in_one_round(monkeypatch):
    """The live shape, fixed: the tool runs, the call returns — no second API call asking for a reply, so no EmptyFinalReplyError for the reply that never came."""
    backend = _backend_with_scripted_replies(monkeypatch, [_select_sheets_call(["CAS/Random.md"])])
    execute, executed = _recording_executor()

    response = backend.generate(
        system_prompt="sys", user_message="the plan", agent_label="retriever",
        tools=[{"name": "select_sheets"}], tool_executor=execute,
        terminal_tools={"select_sheets"},
    )

    assert executed == [("select_sheets", {"paths": ["CAS/Random.md"]})], "the decision must still be recorded"
    assert len(backend.client.stream_calls) == 1, "no closing-reply round"
    assert response.text == ""
    assert response.tool_calls_detail == [{"name": "select_sheets", "input": {"paths": ["CAS/Random.md"]}}]
    assert response.hit_tool_round_limit is False


def test_text_written_alongside_a_terminal_tool_call_is_the_reply(monkeypatch):
    backend = _backend_with_scripted_replies(
        monkeypatch, [_select_sheets_call(["CAS/Random.md"], text_alongside="Random needed.")]
    )
    execute, _ = _recording_executor()

    response = backend.generate(
        system_prompt="sys", user_message="the plan", agent_label="retriever",
        tools=[{"name": "select_sheets"}], tool_executor=execute,
        terminal_tools={"select_sheets"},
    )

    assert response.text == "Random needed."
    assert len(backend.client.stream_calls) == 1


def test_a_terminal_tool_on_the_last_allowed_round_is_executed_not_declined(monkeypatch):
    """A decision arriving on the final round is still a decision — the round limit's 'no more lookups' decline must not swallow it."""
    backend = _backend_with_scripted_replies(monkeypatch, [_select_sheets_call([])])
    execute, executed = _recording_executor()

    response = backend.generate(
        system_prompt="sys", user_message="the plan", agent_label="retriever",
        tools=[{"name": "select_sheets"}], tool_executor=execute,
        terminal_tools={"select_sheets"}, max_tool_rounds=1,
    )

    assert executed == [("select_sheets", {"paths": []})]
    assert len(backend.client.stream_calls) == 1
    assert response.hit_tool_round_limit is False


def test_a_non_terminal_tool_still_loops_for_a_final_reply(monkeypatch):
    """Only the named tools end the call: an ordinary lookup tool sends its result back and waits for the reply, exactly as before."""
    lookup = _tool_use_message([
        SimpleNamespace(type="tool_use", id="toolu_1", name="read_reference_file", input={"path": "a.md"}),
    ])
    backend = _backend_with_scripted_replies(monkeypatch, [lookup, _GOOD_REPLY()])
    execute, executed = _recording_executor()

    response = backend.generate(
        system_prompt="sys", user_message="hi", agent_label="author",
        tools=[{"name": "read_reference_file"}], tool_executor=execute,
        terminal_tools={"select_sheets"},
    )

    assert executed == [("read_reference_file", {"path": "a.md"})]
    assert len(backend.client.stream_calls) == 2
    assert response.text == "hello"


# === stop_when: a decision ends the turn (2026-10-01, cleanup review C5) ======
#
# A conversational agent's decision tool (the Planner's submit_review_
# decision, the Concierge's finish_session) used to be followed by one more
# request, re-sending the whole conversation just to get a closing sentence
# ("A presto." — 21 s on 1 Oct). Unlike a terminal tool, these executors can
# REFUSE a call, so the stop is conditional: only once the caller's outcome
# says a decision was really recorded.

def _decision_call(text_alongside=None):
    blocks = []
    if text_alongside is not None:
        blocks.append(SimpleNamespace(type="text", text=text_alongside))
    blocks.append(SimpleNamespace(type="tool_use", id="toolu_1", name="finish_session", input={}))
    return _tool_use_message(blocks)


def test_an_accepted_decision_ends_the_call_without_a_closing_request(monkeypatch):
    backend = _backend_with_scripted_replies(monkeypatch, [_decision_call(text_alongside="Ciao!")])
    recorded = []

    def execute(tool_name, tool_input):
        recorded.append(tool_name)
        return "The sitting is over."

    response = backend.generate(
        system_prompt="sys", user_message="basta così", agent_label="concierge",
        tools=[{"name": "finish_session"}], tool_executor=execute,
        conversation_history=[], stop_when=lambda: bool(recorded),
    )

    assert recorded == ["finish_session"], "the decision must still be executed and recorded"
    assert len(backend.client.stream_calls) == 1, "no second request for a closing sentence"
    assert response.text == "Ciao!", "words written alongside the call are the reply"


def test_a_refused_decision_lets_the_model_see_the_refusal_and_go_on(monkeypatch):
    """The reason this is a callable and not terminal_tools: a refused call recorded nothing, so the turn must continue."""
    backend = _backend_with_scripted_replies(monkeypatch, [_decision_call(), _GOOD_REPLY()])

    response = backend.generate(
        system_prompt="sys", user_message="approve", agent_label="planner",
        tools=[{"name": "finish_session"}], tool_executor=lambda name, args: "Error: missing a verdict.",
        conversation_history=[], stop_when=lambda: False,
    )

    assert len(backend.client.stream_calls) == 2
    assert response.text == "hello"


def test_a_decision_on_the_last_allowed_round_is_recorded_not_declined(monkeypatch):
    """Live batch test 2026-10-22, finding 1: the Planner's approval came on its 3rd round and was refused as a lookup."""
    backend = _backend_with_scripted_replies(monkeypatch, [_decision_call()])
    recorded = []

    def execute(tool_name, tool_input):
        recorded.append(tool_name)
        return "Recorded."

    response = backend.generate(
        system_prompt="sys", user_message="approve", agent_label="planner",
        tools=[{"name": "finish_session"}], tool_executor=execute,
        conversation_history=[], stop_when=lambda: bool(recorded), max_tool_rounds=1,
    )
    assert recorded == ["finish_session"] and len(backend.client.stream_calls) == 1
    assert not response.hit_tool_round_limit


def test_a_decision_refused_on_the_last_round_gets_one_answer_without_tools(monkeypatch):
    backend = _backend_with_scripted_replies(monkeypatch, [_decision_call(), _GOOD_REPLY()])
    response = backend.generate(
        system_prompt="sys", user_message="approve", agent_label="planner",
        tools=[{"name": "finish_session"}], tool_executor=lambda name, args: "Error: missing a verdict.",
        conversation_history=[], stop_when=lambda: False, max_tool_rounds=1,
    )
    assert len(backend.client.stream_calls) == 2 and response.text == "hello" and response.hit_tool_round_limit


# === Where the Claude cache markers go (2026-10-01, cleanup review C3) ========
#
# Two leaks. A one-shot call (the Author, the Retriever: no conversation
# history) marked its own message for caching, paying the write premium — 2x
# input at the 1-hour setting — on 10-20k tokens per Author call for a read
# that never came. And a tool loop kept its only message marker on the user's
# message, so each extra round re-sent every earlier tool result uncached.

def test_the_last_answer_keeps_the_same_tools_and_only_forbids_using_them(monkeypatch):
    """A Planner's review that used all its rounds stopped on a 400 with Sonnet 5.6 (2026-12-30): "Invalid signature in
    thinking block... The tools list differs from the one this block was created with"."""
    tools = [{"name": "look", "input_schema": {"type": "object"}}]
    for ends_on_a_decision in ({}, {"stop_when": lambda: False}):       # the two ways a call reaches its last round
        backend = _backend_with_scripted_replies(monkeypatch, [
            _tool_use_message([SimpleNamespace(type="tool_use", id="1", name="look", input={})]),
            _final_message([SimpleNamespace(type="text", text="done")]),
        ])
        assert backend.generate("system", "user", tools=tools, tool_executor=lambda name, given: "seen",
                                max_tool_rounds=1, **ends_on_a_decision).text == "done"
        first, last = backend.client.stream_calls
        assert first["tools"] == last["tools"] == tools
        assert "tool_choice" not in first and last["tool_choice"] == {"type": "none"}


def test_a_declined_request_is_its_own_error_and_keeps_what_it_cost(monkeypatch):
    from agents.backend import ModelDeclined
    declined = _final_message([])
    declined.stop_reason = "refusal"
    with pytest.raises(ModelDeclined) as caught:
        _backend_with_scripted_replies(monkeypatch, [declined]).generate("system", "user")
    assert caught.value.billed_usage["input_tokens"] > 0


def _snapshotting_backend(monkeypatch, replies):
    """Like _backend_with_scripted_replies, but keeps a deep copy of each request's messages AS SENT — the backend keeps mutating the same list round after round."""
    import copy

    backend = _backend_with_scripted_replies(monkeypatch, replies)
    sent = []
    original_stream = backend.client.messages.stream

    class _Messages:
        def stream(inner_self, **kwargs):
            sent.append({"messages": copy.deepcopy(kwargs["messages"]), "system": copy.deepcopy(kwargs["system"])})
            return original_stream(**kwargs)

    backend.client.messages = _Messages()
    return backend, sent


def _marked(message):
    content = message["content"]
    # Assistant turns carry the SDK's own block objects, never marked.
    return isinstance(content, list) and isinstance(content[-1], dict) and "cache_control" in content[-1]


def _lookup(tool_id):
    return _tool_use_message([
        SimpleNamespace(type="tool_use", id=tool_id, name="read_reference_file", input={"path": "a.md"}),
    ])


def test_a_one_shot_call_puts_no_cache_marker_on_its_message(monkeypatch):
    backend, sent = _snapshotting_backend(monkeypatch, [_GOOD_REPLY()])

    backend.generate(system_prompt="sys", user_message="write the question", agent_label="author")

    assert sent[0]["messages"] == [{"role": "user", "content": "write the question"}]


def test_a_conversation_marks_its_message_even_on_its_first_turn(monkeypatch):
    """An empty history still means 'this message will be sent again next turn' — only None means one-shot."""
    backend, sent = _snapshotting_backend(monkeypatch, [_GOOD_REPLY()])

    backend.generate(system_prompt="sys", user_message="hello", agent_label="planner", conversation_history=[])

    assert _marked(sent[0]["messages"][-1])


def test_a_tool_round_marks_its_results_for_the_next_round_at_five_minutes(monkeypatch):
    """At the 1-hour setting a write costs 2x; the next round is seconds away, so the in-turn marker is always the 1.25x tier."""
    backend, sent = _snapshotting_backend(monkeypatch, [_lookup("toolu_1"), _GOOD_REPLY()])

    backend.generate(
        system_prompt="sys", user_message="hi", agent_label="author",
        tools=[{"name": "read_reference_file"}], tool_executor=lambda name, args: "the doc",
    )

    assert sent[0]["system"][0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}, "the session setting still holds for the prompt"
    second_request = sent[1]["messages"]
    assert second_request[-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert not _marked(second_request[0]), "a one-shot call's own message stays unmarked"


def test_the_in_turn_marker_moves_rather_than_piling_up(monkeypatch):
    """Anthropic allows four breakpoints per request; the system prompt, its tail and the conversation marker can hold three."""
    backend, sent = _snapshotting_backend(monkeypatch, [_lookup("toolu_1"), _lookup("toolu_2"), _GOOD_REPLY()])

    backend.generate(
        system_prompt="sys", user_message="hi", agent_label="concierge",
        tools=[{"name": "read_reference_file"}], tool_executor=lambda name, args: "the doc",
        conversation_history=[],
    )

    third_request = sent[2]["messages"]
    marked = [index for index, message in enumerate(third_request) if _marked(message)]
    assert marked == [0, len(third_request) - 1], "the conversation's marker, plus ONE on the newest tool results"


def test_five_minute_cache_writes_are_counted_apart(monkeypatch):
    """A call at the 1-hour setting can write at both prices; agents/pricing.py needs the split."""
    reply = _GOOD_REPLY()
    reply.usage.cache_creation_input_tokens = 300
    reply.usage.cache_creation = SimpleNamespace(ephemeral_5m_input_tokens=100, ephemeral_1h_input_tokens=200)
    backend = _backend_with_scripted_replies(monkeypatch, [reply])

    response = backend.generate(system_prompt="sys", user_message="hi", agent_label="author")

    assert response.cache_creation_input_tokens == 300
    assert response.cache_creation_5m_input_tokens == 100


# === The thinking in flight (2026-09-01; in the session's stream since 2026-10-02) =================================
#
# The terminal streamed an agent's thinking token-by-token while the UI —
# which only learns about thinking from the progress log — sat on
# "Working… ⏳" until the whole call finished, because the complete-thinking
# record only lands in the log after the stream ends. Confirmed live on a
# multi-minute Author round; Michele asked for the same live view in the
# browser. The backend now mirrors thinking-so-far into
# agents/live_thinking.py (the session's stream) WHILE streaming, and clears it just
# before the durable record is emitted. This replays a stream with real
# thinking events (the existing _FakeStream deliberately yields none) and
# checks all three halves of the contract: readable mid-call, gone
# afterward, and still durably logged.

class _EventedFakeStream:
    """Like _FakeStream, but yields real streaming events before the final message — the thinking in flight is only ever set from inside the event loop."""

    def __init__(self, events, message):
        self._events = events
        self._message = message

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        return iter(self._events)

    def get_final_message(self):
        return self._message


def _backend_with_one_evented_reply(monkeypatch, events, final_message):
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    backend = AnthropicBackend(model="claude-haiku-4-5")

    class _Messages:
        def stream(self, **kwargs):
            return _EventedFakeStream(events, final_message)

    backend.client = SimpleNamespace(messages=_Messages())
    return backend


def test_streamed_thinking_is_readable_mid_call_and_cleared_after(monkeypatch):
    """The UI's view of a call in flight: thinking-so-far readable while streaming, replaced by the durable log record the moment the call ends."""
    # The real throttle (0.5s) would make which of two back-to-back deltas
    # lands timing-dependent — zeroed so this test is deterministic.
    monkeypatch.setattr("agents.live_thinking._MIN_SECONDS_BETWEEN_WRITES", 0)
    seen_mid_stream = {}

    def events():
        yield SimpleNamespace(type="content_block_start", content_block=SimpleNamespace(type="thinking"))
        yield SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="thinking_delta", thinking="Let me think"))
        yield SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="thinking_delta", thinking=" about it"))
        # The consuming loop has processed both deltas by the time it asks
        # for this next event — so this line runs at exactly the mid-call
        # moment the UI's own 1s poll would land on.
        seen_mid_stream["live"] = read_live_thinking()
        yield SimpleNamespace(type="content_block_stop")
        yield SimpleNamespace(type="content_block_start", content_block=SimpleNamespace(type="text"))
        yield SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="text_delta", text="hello"))
        yield SimpleNamespace(type="content_block_stop")

    backend = _backend_with_one_evented_reply(monkeypatch, events(), _GOOD_REPLY())

    response = backend.generate(system_prompt="sys", user_message="hi", agent_label="author")

    assert seen_mid_stream["live"] == ("author", "Let me think about it"), (
        "while the call streams, the UI must be able to read the thinking so far"
    )
    assert response.text == "hello"
    assert read_live_thinking() is None, (
        "after the call, nothing may be left in flight — the logged record takes over"
    )
    with open(current_session().log_path, encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    thinking_messages = [r["message"] for r in records if r["event"] == "thinking" and r["agent"] == "author"]
    assert thinking_messages == ["Let me think about it"], (
        "clearing the thinking in flight must not lose the durable thinking record"
    )


# === The UI's Stop button (cleanup review D2, 2026-10-02) =====================
# A Stop is checked before each call and between the pieces of a streamed
# reply (agents/run_control.py): a long Author reply must end within a
# moment, with its stream closed so the rest is never generated or billed.

class _StreamWithEvents(_FakeStream):
    """A stream that hands out thinking pieces and records how far it was read and whether it was closed."""

    def __init__(self, message, pieces, on_piece=None):
        super().__init__(message)
        self.pieces = pieces
        self.on_piece = on_piece
        self.read = 0
        self.closed = False

    def __exit__(self, *args):
        self.closed = True
        return False

    def __iter__(self):
        yield SimpleNamespace(type="content_block_start", content_block=SimpleNamespace(type="thinking"))
        for piece in self.pieces:
            self.read += 1
            if self.on_piece:
                self.on_piece(self.read)
            yield SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="thinking_delta", thinking=piece))


def test_a_stop_pressed_mid_reply_ends_the_stream_at_once(monkeypatch):
    import threading
    from agents.run_control import RunStopped, stoppable

    stop_event = threading.Event()
    # The Stop is pressed while the second piece of thinking arrives.
    stream = _StreamWithEvents(_GOOD_REPLY(), ["one ", "two ", "three ", "four "],
                               on_piece=lambda read: read == 2 and stop_event.set())
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    backend = AnthropicBackend(model="claude-haiku-4-5")
    backend.client = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kwargs: stream))

    with stoppable(stop_event), pytest.raises(RunStopped):
        backend.generate(system_prompt="sys", user_message="hi", agent_label="author")

    assert stream.read == 2, "pieces after the Stop were still read"
    assert stream.closed, "the stream must be closed, or the model keeps generating"


def test_no_call_starts_once_stop_is_pressed(monkeypatch):
    import threading
    from agents.run_control import RunStopped, stoppable

    backend = _backend_with_scripted_replies(monkeypatch, [_GOOD_REPLY()])
    stop_event = threading.Event()
    stop_event.set()

    with stoppable(stop_event), pytest.raises(RunStopped):
        backend.generate(system_prompt="sys", user_message="hi", agent_label="planner")

    assert backend.client.stream_calls == [], "a call was opened after the Stop"


def test_anthropic_retries_a_stream_dropped_mid_reply():
    """Live 2026-10-09: a connection reset during streaming arrives as httpx.ReadError, not anthropic.APIConnectionError."""
    import httpx
    from agents.backend import _ANTHROPIC_RETRYABLE_ERRORS

    assert issubclass(httpx.ReadError, _ANTHROPIC_RETRYABLE_ERRORS)
