"""
agents/openai_backend.py — the deterministic translation layer between this
project's Anthropic-shaped calls and the OpenAI ChatCompletions shape DeepSeek
speaks.

WHY THESE AND NOT A LIVE CALL:
The risky, easy-to-get-wrong parts of a second backend are the SHAPE
translations — a tool definition re-wrapped into OpenAI's schema, the system
prompt built into messages, streamed tool-call fragments stitched back
together, and a usage object mapped onto the four token counts the cost log
prices. Each is a pure function on purpose (see the module docstring's "same
split agents/backend.py uses"), so each is checked here directly, with no
billed call and no openai package needed — the actual model quality is what a
live test is for, exactly as tests/conftest.py explains for the Anthropic side.
"""

from types import SimpleNamespace

import pytest

from agents.author import READ_REFERENCE_FILE_TOOL
from agents.live_thinking import read_live_thinking
from agents.session import current_session
from agents.openai_backend import (
    OpenAICompatibleBackend,
    _accumulate_tool_call_deltas,
    _build_messages,
    _map_usage,
    _to_openai_tools,
)


def test_to_openai_tools_rewraps_the_real_tool_without_losing_its_schema():
    """
    The tool's real contract (its input_schema) must survive the re-wrap
    untouched — only the envelope differs. Uses the project's actual Author
    tool so a change to its shape is caught here.
    """
    converted = _to_openai_tools([READ_REFERENCE_FILE_TOOL])
    assert len(converted) == 1
    fn = converted[0]
    assert fn["type"] == "function"
    assert fn["function"]["name"] == READ_REFERENCE_FILE_TOOL["name"]
    assert fn["function"]["description"] == READ_REFERENCE_FILE_TOOL["description"]
    # The JSON schema of the arguments is carried across verbatim.
    assert fn["function"]["parameters"] == READ_REFERENCE_FILE_TOOL["input_schema"]


def test_to_openai_tools_is_none_when_there_are_no_tools():
    """No tools means send no `tools` key at all — same as AnthropicBackend."""
    assert _to_openai_tools(None) is None
    assert _to_openai_tools([]) is None


def test_build_messages_joins_system_and_tail_into_one_system_message():
    messages = _build_messages("SYSTEM", "TAIL", None, "the task")
    assert messages[0]["role"] == "system"
    assert "SYSTEM" in messages[0]["content"] and "TAIL" in messages[0]["content"]
    assert messages[-1] == {"role": "user", "content": "the task"}


def test_build_messages_without_a_tail_is_just_the_system_prompt():
    messages = _build_messages("SYSTEM", None, None, "the task")
    assert messages[0] == {"role": "system", "content": "SYSTEM"}


def test_build_messages_prepends_conversation_history_before_this_turn():
    history = [
        {"role": "user", "content": "earlier question"},
        {"role": "assistant", "content": "earlier answer"},
    ]
    messages = _build_messages("SYS", None, history, "now")
    assert messages[1:3] == history
    assert messages[0]["role"] == "system"
    assert messages[-1] == {"role": "user", "content": "now"}


def test_build_messages_does_not_mutate_the_callers_history():
    """The caller owns and grows conversation_history — this must never append to it."""
    history = [{"role": "user", "content": "earlier"}]
    _build_messages("SYS", None, history, "now")
    assert history == [{"role": "user", "content": "earlier"}]


def test_map_usage_splits_cache_hits_from_misses_deepseek_spelling():
    """
    DeepSeek reports cache hits directly. Cached tokens -> cache_read; the rest
    of the prompt -> input_tokens (the misses); no separate write.
    """
    usage = SimpleNamespace(prompt_tokens=1000, completion_tokens=200, prompt_cache_hit_tokens=800)
    mapped = _map_usage(usage)
    assert mapped == {
        "input_tokens": 200,             # 1000 prompt - 800 cached
        "output_tokens": 200,
        "cache_read_input_tokens": 800,
        "cache_creation_input_tokens": 0,
    }


def test_map_usage_falls_back_to_openai_standard_cached_tokens_spelling():
    """The OpenAI-standard spelling is prompt_tokens_details.cached_tokens — handled too."""
    usage = SimpleNamespace(
        prompt_tokens=500,
        completion_tokens=50,
        prompt_tokens_details=SimpleNamespace(cached_tokens=300),
    )
    mapped = _map_usage(usage)
    assert mapped["cache_read_input_tokens"] == 300
    assert mapped["input_tokens"] == 200


def test_map_usage_tolerates_no_cache_fields_at_all():
    """A usage object with no cache info means everything was a miss — not a crash."""
    usage = SimpleNamespace(prompt_tokens=400, completion_tokens=40)
    mapped = _map_usage(usage)
    assert mapped["input_tokens"] == 400
    assert mapped["cache_read_input_tokens"] == 0


def test_accumulate_tool_call_deltas_stitches_streamed_fragments_by_index():
    """
    OpenAI streams a tool call in pieces — id/name first, then the JSON
    arguments a few characters at a time. They must be reassembled by index
    before the arguments string is complete enough to json.loads.
    """
    streamed = {}
    # id + name arrive
    _accumulate_tool_call_deltas(streamed, [
        SimpleNamespace(index=0, id="call_1", function=SimpleNamespace(name="read_reference_file", arguments='{"pa')),
    ])
    # arguments finish across two more chunks (no id/name repeated)
    _accumulate_tool_call_deltas(streamed, [
        SimpleNamespace(index=0, id=None, function=SimpleNamespace(name=None, arguments='th": "a/')),
    ])
    _accumulate_tool_call_deltas(streamed, [
        SimpleNamespace(index=0, id=None, function=SimpleNamespace(name=None, arguments='b.md"}')),
    ])
    assert streamed[0]["id"] == "call_1"
    assert streamed[0]["name"] == "read_reference_file"
    assert streamed[0]["arguments"] == '{"path": "a/b.md"}'


def test_accumulate_tool_call_deltas_keeps_two_calls_separate_by_index():
    streamed = {}
    _accumulate_tool_call_deltas(streamed, [
        SimpleNamespace(index=0, id="a", function=SimpleNamespace(name="one", arguments="{}")),
        SimpleNamespace(index=1, id="b", function=SimpleNamespace(name="two", arguments="{}")),
    ])
    assert streamed[0]["name"] == "one"
    assert streamed[1]["name"] == "two"


# === regression: generate() must capture real usage regardless of which chunk carries it ===

class _FakeUsage:
    """A minimal stand-in for openai's CompletionUsage — just the fields _map_usage reads."""
    def __init__(self, prompt_tokens, completion_tokens, prompt_cache_hit_tokens):
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.prompt_cache_hit_tokens = prompt_cache_hit_tokens


def _fake_openai_client(chunks):
    """A stand-in for the openai SDK client whose chat.completions.create(**kwargs) yields `chunks`."""
    class FakeCompletions:
        def create(self, **kwargs):
            return iter(chunks)

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        chat = FakeChat()

    return FakeClient()


def test_generate_captures_usage_from_the_documented_empty_choices_chunk(monkeypatch):
    """The documented DeepSeek shape: a trailing chunk with choices=[] carries the real usage."""
    chunks = [
        SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="hi", reasoning_content=None, tool_calls=None),
                finish_reason="stop",
            )],
            usage=None,
        ),
        SimpleNamespace(choices=[], usage=_FakeUsage(100, 50, 20)),
    ]
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: _fake_openai_client(chunks))

    response = backend.generate(system_prompt="SYS", user_message="hello", agent_label="author")

    assert response.input_tokens == 80          # 100 prompt - 20 cached
    assert response.output_tokens == 50
    assert response.cache_read_input_tokens == 20


def test_generate_still_captures_usage_when_it_isnt_confined_to_an_empty_choices_chunk(monkeypatch):
    """
    Regression test for a real bug found in the first live DeepSeek smoke test
    (2026-07-21): usage came back as all zeros on a real call. The original
    code only ever read `chunk.usage` when `chunk.choices` was empty — correct
    per DeepSeek's own docs, but not defensive against a provider (or a proxy
    in front of one) attaching the real usage to a chunk that ALSO carries
    choices/finish_reason, which is exactly the failure mode a known bug in
    another OpenAI-compatible integration (CLIProxyAPI #3076) describes for
    this same class of provider. Usage must be read from ANY chunk that
    carries it, independent of whether that chunk's choices are empty.
    """
    chunks = [
        SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="hi", reasoning_content=None, tool_calls=None),
                finish_reason="stop",
            )],
            usage=_FakeUsage(100, 50, 20),  # usage on the SAME chunk as a real choice
        ),
    ]
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: _fake_openai_client(chunks))

    response = backend.generate(system_prompt="SYS", user_message="hello", agent_label="author")

    assert response.input_tokens == 80
    assert response.output_tokens == 50
    assert response.cache_read_input_tokens == 20


def test_generate_ignores_null_usage_on_non_terminal_chunks(monkeypatch):
    """
    DeepSeek's documented shape: every non-terminal chunk also carries a
    `usage` field, but with a null value. A None usage must never overwrite
    an already-captured real one from an earlier or later chunk.
    """
    chunks = [
        SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="hi", reasoning_content=None, tool_calls=None),
                finish_reason=None,
            )],
            usage=None,
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="", reasoning_content=None, tool_calls=None),
                finish_reason="stop",
            )],
            usage=None,
        ),
        SimpleNamespace(choices=[], usage=_FakeUsage(100, 50, 20)),
    ]
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: _fake_openai_client(chunks))

    response = backend.generate(system_prompt="SYS", user_message="hello", agent_label="author")

    assert response.input_tokens == 80
    assert response.output_tokens == 50


# === The empty-final-reply protection, OpenAI side (2026-08-13) ===============
#
# Mirrors tests/test_backend.py's Anthropic tests: same live failure class
# (a successfully billed call with nothing usable in it), same one free
# re-ask, same EmptyFinalReplyError carrying what was billed. Guarded on
# BOTH backends deliberately — protection only on one provider would quietly
# make it more reliable than the other, the exact asymmetry the project's
# model-agnostic goal forbids.

def _fake_openai_client_sequence(chunk_lists):
    """Like _fake_openai_client, but each create() call consumes the NEXT scripted chunk list — needed to script a retry differently from the first attempt."""
    queue = [list(chunks) for chunks in chunk_lists]
    calls = []

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return iter(queue.pop(0))

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        chat = FakeChat()

    client = FakeClient()
    client.calls = calls
    return client


def _stop_chunk(text):
    return SimpleNamespace(
        choices=[SimpleNamespace(
            delta=SimpleNamespace(content=text, reasoning_content=None, tool_calls=None),
            finish_reason="stop",
        )],
        usage=_FakeUsage(100, 50, 20),
    )


def test_an_empty_final_reply_gets_one_free_reask_and_succeeds(monkeypatch):
    from agents.backend import EmptyFinalReplyError  # noqa: F401 — parity import, same class both backends raise

    client = _fake_openai_client_sequence([[_stop_chunk("")], [_stop_chunk("hello")]])
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: client)

    response = backend.generate(system_prompt="SYS", user_message="hi", agent_label="retriever")

    assert response.text == "hello"
    assert len(client.calls) == 2, "exactly one re-ask, not zero, not a loop"
    assert response.output_tokens == 100, "both attempts' billed tokens must be counted"


def test_two_empty_final_replies_raise_with_the_billed_usage_attached(monkeypatch):
    from agents.backend import EmptyFinalReplyError

    client = _fake_openai_client_sequence([[_stop_chunk("")], [_stop_chunk("")]])
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: client)

    with pytest.raises(EmptyFinalReplyError) as error_info:
        backend.generate(system_prompt="SYS", user_message="hi", agent_label="retriever")

    error = error_info.value
    assert error.agent_label == "retriever"
    assert error.billed_model == "deepseek-v4-pro"
    assert error.billed_usage["output_tokens"] == 100, "both attempts' billed tokens must be carried"


def test_a_cut_off_reply_raises_with_the_billed_usage_attached(monkeypatch):
    """
    Mirrors tests/test_backend.py's cut-off test (the 2026-09-01 live crash,
    which happened on the Anthropic side): a finish_reason "length" reply is
    truncated and must fail loudly — as a ResponseCutOffError carrying the
    billed usage so the router can journal it, not the old bare RuntimeError
    that carried nothing. Guarded on BOTH backends for the same
    model-agnostic reason as the empty-reply guard above.
    """
    from agents.backend import ResponseCutOffError

    length_chunk = SimpleNamespace(
        choices=[SimpleNamespace(
            delta=SimpleNamespace(content="<question><name>trunc", reasoning_content=None, tool_calls=None),
            finish_reason="length",
        )],
        usage=_FakeUsage(100, 50, 20),
    )
    client = _fake_openai_client_sequence([[length_chunk]])
    backend = _backend_with_client(monkeypatch, client)

    with pytest.raises(ResponseCutOffError) as error_info:
        backend.generate(system_prompt="SYS", user_message="hi", agent_label="author")

    error = error_info.value
    assert error.agent_label == "author"
    assert error.billed_model == "deepseek-v4-pro"
    assert error.billed_usage["output_tokens"] == 50, "the cut-off attempt was billed and must be carried"
    assert isinstance(error, RuntimeError), "existing `except RuntimeError` sites must keep catching this"


# === Terminal tools, OpenAI side (2026-08-24) =================================
#
# Mirrors tests/test_backend.py's terminal-tool tests: the same contract on
# both backends, for the same model-agnostic reason as the empty-reply guard
# above — a tool-only agent must end at its decision on every provider.

def _tool_call_chunk(name, arguments_json, text=None):
    """One streamed chunk carrying a complete tool call (id + name + arguments) and finish_reason 'tool_calls'."""
    return SimpleNamespace(
        choices=[SimpleNamespace(
            delta=SimpleNamespace(
                content=text, reasoning_content=None,
                tool_calls=[SimpleNamespace(
                    index=0, id="call_1",
                    function=SimpleNamespace(name=name, arguments=arguments_json),
                )],
            ),
            finish_reason="tool_calls",
        )],
        usage=_FakeUsage(100, 50, 20),
    )


def _recording_executor():
    executed = []

    def execute(tool_name, tool_input):
        executed.append((tool_name, tool_input))
        return "Selection recorded."

    return execute, executed


def _backend_with_client(monkeypatch, client):
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: client)
    return backend


def test_a_terminal_tool_call_completes_the_call_in_one_round(monkeypatch):
    client = _fake_openai_client_sequence([[_tool_call_chunk("select_sheets", '{"paths": ["CAS/Random.md"]}')]])
    backend = _backend_with_client(monkeypatch, client)
    execute, executed = _recording_executor()

    response = backend.generate(
        system_prompt="SYS", user_message="the plan", agent_label="retriever",
        tools=[READ_REFERENCE_FILE_TOOL], tool_executor=execute,
        terminal_tools={"select_sheets"},
    )

    assert executed == [("select_sheets", {"paths": ["CAS/Random.md"]})], "the decision must still be recorded"
    assert len(client.calls) == 1, "no closing-reply round"
    assert response.text == ""
    assert response.tool_calls_detail == [{"name": "select_sheets", "input": {"paths": ["CAS/Random.md"]}}]
    assert response.hit_tool_round_limit is False


def test_a_terminal_tool_on_the_last_allowed_round_is_executed_not_declined(monkeypatch):
    client = _fake_openai_client_sequence([[_tool_call_chunk("select_sheets", '{"paths": []}')]])
    backend = _backend_with_client(monkeypatch, client)
    execute, executed = _recording_executor()

    response = backend.generate(
        system_prompt="SYS", user_message="the plan", agent_label="retriever",
        tools=[READ_REFERENCE_FILE_TOOL], tool_executor=execute,
        terminal_tools={"select_sheets"}, max_tool_rounds=1,
    )

    assert executed == [("select_sheets", {"paths": []})]
    assert len(client.calls) == 1
    assert response.hit_tool_round_limit is False


def test_a_non_terminal_tool_still_loops_for_a_final_reply(monkeypatch):
    client = _fake_openai_client_sequence([
        [_tool_call_chunk("read_reference_file", '{"path": "a.md"}')],
        [_stop_chunk("hello")],
    ])
    backend = _backend_with_client(monkeypatch, client)
    execute, executed = _recording_executor()

    response = backend.generate(
        system_prompt="SYS", user_message="hi", agent_label="author",
        tools=[READ_REFERENCE_FILE_TOOL], tool_executor=execute,
        terminal_tools={"select_sheets"},
    )

    assert executed == [("read_reference_file", {"path": "a.md"})]
    assert len(client.calls) == 2
    assert response.text == "hello"


def test_an_accepted_decision_ends_the_call_without_a_closing_request(monkeypatch):
    """stop_when, mirrored from tests/test_backend.py (2026-10-01) — a decision on Grok must not cost the extra request it no longer costs on Claude."""
    client = _fake_openai_client_sequence([[_tool_call_chunk("finish_session", "{}")]])
    backend = _backend_with_client(monkeypatch, client)
    execute, executed = _recording_executor()

    backend.generate(
        system_prompt="SYS", user_message="basta così", agent_label="concierge",
        tools=[READ_REFERENCE_FILE_TOOL], tool_executor=execute,
        conversation_history=[], stop_when=lambda: bool(executed),
    )

    assert executed == [("finish_session", {})]
    assert len(client.calls) == 1, "no second request for a closing sentence"


def test_a_refused_decision_lets_the_model_go_on(monkeypatch):
    client = _fake_openai_client_sequence([
        [_tool_call_chunk("finish_session", "{}")],
        [_stop_chunk("hello")],
    ])
    backend = _backend_with_client(monkeypatch, client)

    response = backend.generate(
        system_prompt="SYS", user_message="hi", agent_label="concierge",
        tools=[READ_REFERENCE_FILE_TOOL], tool_executor=lambda name, args: "Error: refused.",
        conversation_history=[], stop_when=lambda: False,
    )

    assert len(client.calls) == 2
    assert response.text == "hello"


def test_a_decision_on_the_last_allowed_round_is_recorded_not_declined(monkeypatch):
    """Mirrored from tests/test_backend.py (finding 1 of the live batch test, 2026-10-22): the Planner runs on Grok too."""
    client = _fake_openai_client_sequence([[_tool_call_chunk("finish_session", "{}")]])
    backend = _backend_with_client(monkeypatch, client)
    execute, executed = _recording_executor()
    backend.generate(
        system_prompt="SYS", user_message="approve", agent_label="planner",
        tools=[READ_REFERENCE_FILE_TOOL], tool_executor=execute,
        conversation_history=[], stop_when=lambda: bool(executed), max_tool_rounds=1,
    )
    assert executed == [("finish_session", {})] and len(client.calls) == 1


def test_a_decision_refused_on_the_last_round_gets_one_answer_without_tools(monkeypatch):
    client = _fake_openai_client_sequence([[_tool_call_chunk("finish_session", "{}")], [_stop_chunk("hello")]])
    backend = _backend_with_client(monkeypatch, client)
    response = backend.generate(
        system_prompt="SYS", user_message="approve", agent_label="planner",
        tools=[READ_REFERENCE_FILE_TOOL], tool_executor=lambda name, args: "Error: refused.",
        conversation_history=[], stop_when=lambda: False, max_tool_rounds=1,
    )
    assert len(client.calls) == 2 and response.text == "hello" and response.hit_tool_round_limit


# === The thinking in flight, OpenAI side (2026-09-01; in the session's stream since 2026-10-02) ====================
#
# Mirrors tests/test_backend.py's test of the same date — same reasoning as
# the empty-final-reply pair above: a live view of thinking on only one
# provider would quietly make that provider nicer to watch than the other,
# the exact asymmetry the model-agnostic goal forbids. DeepSeek's
# reasoning_content chunks must feed the same thinking in flight, cleared the same
# way when the call ends.

def test_streamed_reasoning_is_readable_mid_call_and_cleared_after(monkeypatch):
    monkeypatch.setattr("agents.live_thinking._MIN_SECONDS_BETWEEN_WRITES", 0)
    seen_mid_stream = {}

    def _reasoning_chunk(text):
        return SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content=None, reasoning_content=text, tool_calls=None),
                finish_reason=None,
            )],
            usage=None,
        )

    def chunks():
        yield _reasoning_chunk("Let me think")
        yield _reasoning_chunk(" about it")
        # Both reasoning chunks are processed by the time the loop asks for
        # this next one — the mid-call moment the UI's 1s poll would land on.
        seen_mid_stream["live"] = read_live_thinking()
        yield SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="hi", reasoning_content=None, tool_calls=None),
                finish_reason="stop",
            )],
            usage=_FakeUsage(100, 50, 20),
        )

    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: _fake_openai_client(chunks()))

    response = backend.generate(system_prompt="SYS", user_message="hello", agent_label="author")

    assert seen_mid_stream["live"] == ("author", "Let me think about it")
    assert response.text == "hi"
    assert read_live_thinking() is None



# === one backend, two vendors: the client and the output budget follow the MODEL (2026-09-03) ===
# The router holds ONE OpenAICompatibleBackend for every OpenAI-compatible
# model, so anything vendor-specific resolved at client-build time must key
# off the model being called — an agent switched from DeepSeek to Grok
# mid-run must not reuse a client pointed at DeepSeek, and vice versa.

class _RecordingOpenAI:
    """Stands in for openai.OpenAI — records how each client was constructed."""
    built = []

    def __init__(self, api_key=None, base_url=None):
        self.api_key = api_key
        self.base_url = base_url
        _RecordingOpenAI.built.append(self)


def _patch_openai_constructor(monkeypatch):
    import openai
    _RecordingOpenAI.built = []
    # Overrides conftest's no_api_calls guard deliberately: nothing here can
    # bill — the recorded "client" has no chat attribute and makes no call.
    monkeypatch.setattr(openai, "OpenAI", _RecordingOpenAI)


def test_get_client_resolves_key_and_endpoint_from_the_models_spec(monkeypatch):
    """Grok resolves XAI_API_KEY + api.x.ai; DeepSeek its own pair — from one backend instance."""
    _patch_openai_constructor(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-key")
    monkeypatch.setenv("XAI_API_KEY", "xai-key")
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    monkeypatch.delenv("XAI_BASE_URL", raising=False)

    backend = OpenAICompatibleBackend(agent_name="author")
    grok_client = backend._get_client("grok-4.6")
    deepseek_client = backend._get_client("deepseek-v4-pro")

    assert grok_client.api_key == "xai-key"
    assert grok_client.base_url == "https://api.x.ai/v1"
    assert deepseek_client.api_key == "ds-key"
    assert deepseek_client.base_url == "https://api.deepseek.com"
    # Two distinct clients — the mid-run-switch safety this design exists for.
    assert grok_client is not deepseek_client


def test_get_client_reuses_the_same_vendors_client_across_calls(monkeypatch):
    """Per-vendor caching still holds: asking twice for the same model builds ONE client."""
    _patch_openai_constructor(monkeypatch)
    monkeypatch.setenv("XAI_API_KEY", "xai-key")
    backend = OpenAICompatibleBackend(agent_name="author")
    first = backend._get_client("grok-4.6")
    second = backend._get_client("grok-4.6")
    assert first is second
    assert len(_RecordingOpenAI.built) == 1


def test_get_client_base_url_env_override_wins_over_the_documented_default(monkeypatch):
    """The per-vendor *_BASE_URL env var (a proxy/self-hosted endpoint) still overrides, per model."""
    _patch_openai_constructor(monkeypatch)
    monkeypatch.setenv("XAI_API_KEY", "xai-key")
    monkeypatch.setenv("XAI_BASE_URL", "http://proxy.local/v1")
    backend = OpenAICompatibleBackend(agent_name="author")
    assert backend._get_client("grok-4.6").base_url == "http://proxy.local/v1"


# === the self-hosted Qwen (2026-09-30): no key, no default endpoint ===
# Run on the user's own vLLM/Ollama server. The one thing that must never
# happen is the OpenAI SDK's silent fallback to api.openai.com when no
# endpoint is set — so a missing QWEN_BASE_URL has to stop the run loudly.

def test_self_hosted_qwen_needs_no_key_but_gets_a_placeholder(monkeypatch):
    """The OpenAI SDK refuses a missing key; vLLM/Ollama ignore it — so a placeholder is sent."""
    _patch_openai_constructor(monkeypatch)
    # Built BEFORE removing the key: the constructor loads the real .env,
    # which would otherwise put a developer's own key straight back.
    backend = OpenAICompatibleBackend(agent_name="author")
    monkeypatch.delenv("QWEN_API_KEY", raising=False)
    monkeypatch.setenv("QWEN_BASE_URL", "http://gpu-box:8000/v1")
    client = backend._get_client("qwen3-30b-a3b")
    assert client.api_key == "not-needed"
    assert client.base_url == "http://gpu-box:8000/v1"


def test_self_hosted_qwen_uses_a_real_key_when_one_is_set(monkeypatch):
    _patch_openai_constructor(monkeypatch)
    monkeypatch.setenv("QWEN_API_KEY", "my-server-key")
    monkeypatch.setenv("QWEN_BASE_URL", "http://gpu-box:8000/v1")
    client = OpenAICompatibleBackend(agent_name="author")._get_client("qwen3-30b-a3b")
    assert client.api_key == "my-server-key"


def test_self_hosted_qwen_without_an_address_stops_instead_of_calling_openai(monkeypatch):
    """No default endpoint on purpose — and no silent fallback to api.openai.com either."""
    _patch_openai_constructor(monkeypatch)
    backend = OpenAICompatibleBackend(agent_name="author")  # before delenv: see above
    monkeypatch.delenv("QWEN_BASE_URL", raising=False)
    with pytest.raises(ValueError, match="QWEN_BASE_URL"):
        backend._get_client("qwen3-30b-a3b")
    assert _RecordingOpenAI.built == []


def test_a_paid_vendor_with_no_key_stops_with_a_plain_message(monkeypatch):
    """
    The placeholder is for self-hosted models only — a missing xAI key stays
    a missing key, and since 2026-09-30 it stops the call with a message
    naming the .env line, not the OpenAI SDK's own terse error.
    """
    _patch_openai_constructor(monkeypatch)
    backend = OpenAICompatibleBackend(agent_name="author")  # before delenv: see above
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setattr("agents.api_keys.load_dotenv", lambda *a, **k: None)
    with pytest.raises(ValueError, match="XAI_API_KEY"):
        backend._get_client("grok-4.6")
    assert _RecordingOpenAI.built == []


def test_openrouter_models_reach_openrouter_with_the_one_shared_key(monkeypatch):
    _patch_openai_constructor(monkeypatch)
    backend = OpenAICompatibleBackend(agent_name="author")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    client = backend._get_client("glm-5.3")
    assert client.api_key == "or-key"
    assert client.base_url == "https://openrouter.ai/api/v1"
    # Same key + endpoint for another OpenRouter model: one client, reused.
    assert backend._get_client("qwen3.8-27b") is client


def _capture_create_kwargs(monkeypatch, backend, chunks):
    """Fake client whose create() records its kwargs before yielding `chunks`."""
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return iter(chunks)

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(backend, "_get_client", lambda model: FakeClient())
    return captured


def _one_plain_reply():
    return [
        SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="ok", reasoning_content=None, tool_calls=None),
                finish_reason="stop",
            )],
            usage=_FakeUsage(10, 5, 0),
        ),
    ]


def test_grok_calls_ask_for_their_own_64k_output_budget(monkeypatch):
    """The per-model max_output_tokens from the registry reaches the wire — Grok gets the 64000 that keeps a Grok-vs-Claude A/B budget-fair."""
    backend = OpenAICompatibleBackend(model="grok-4.6", effort="high")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["max_tokens"] == 64000
    assert captured["model"] == "grok-4.6"
    assert captured["reasoning_effort"] == "high"


def test_deepseek_calls_keep_their_conservative_32k_budget(monkeypatch):
    """DeepSeek's ceiling is unverified, so its budget deliberately stays at 32000 (see the registry's comment)."""
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["max_tokens"] == 32000


# === the cache-affinity header reaches the wire, per model (2026-09-03) ===
# xAI's prompt cache is per server; without a stable conversation id in
# x-grok-conv-id a byte-identical prefix can still miss (docs.x.ai, and
# measured by scripts/run_grok_cache_probe.py). The header is a registry fact
# (agents/model_registry.py's cache_affinity_header), so DeepSeek — which
# declares none — must get none, from the very same backend instance.

def test_grok_calls_carry_the_affinity_header_with_a_stable_conversation_id(monkeypatch):
    backend = OpenAICompatibleBackend(model="grok-4.6", effort="high")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["extra_headers"] == {"x-grok-conv-id": backend.conversation_id}
    first_id = captured["extra_headers"]["x-grok-conv-id"]

    # The whole point: the SAME id on the next call, so both land on one server.
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    backend.generate(system_prompt="SYS", user_message="q2", agent_label="author")
    assert captured["extra_headers"] == {"x-grok-conv-id": first_id}


def test_deepseek_calls_carry_no_affinity_header(monkeypatch):
    """DeepSeek declares no routing header, so none is sent — not an empty dict, nothing."""
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert "extra_headers" not in captured


def test_each_backend_instance_gets_its_own_conversation_id_unless_told_otherwise():
    """
    One id per instance = one per agent per session (the router builds one
    per agent): two agents' conversations share no prefix, so they need not
    share a server. An explicit id (one-offs, tests) is honoured verbatim.
    """
    first = OpenAICompatibleBackend(model="grok-4.6", effort="high")
    second = OpenAICompatibleBackend(model="grok-4.6", effort="high")
    assert first.conversation_id and second.conversation_id
    assert first.conversation_id != second.conversation_id
    pinned = OpenAICompatibleBackend(model="grok-4.6", effort="high", conversation_id="conv-42")
    assert pinned.conversation_id == "conv-42"


# === what a self-hosted Qwen call puts on the wire (2026-09-30) ===

def test_qwen_calls_send_no_reasoning_effort(monkeypatch):
    """
    Qwen has no effort levels, and the agent's stored effort is a leftover
    from its previous model ("xhigh" here) — sending it would at best be
    ignored and at worst rejected by the user's server.
    """
    backend = OpenAICompatibleBackend(model="qwen3-30b-a3b", effort="xhigh")
    monkeypatch.delenv("QWEN_MODEL_NAME", raising=False)  # after construction: see above
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert "reasoning_effort" not in captured
    assert "extra_headers" not in captured
    assert captured["model"] == "qwen3-30b-a3b"
    assert captured["max_tokens"] == 32768


def test_qwen_served_model_name_overrides_only_the_name_on_the_wire(monkeypatch):
    """Ollama calls it "qwen3:30b-a3b"; the response (and so the cost log) must still say our own id."""
    backend = OpenAICompatibleBackend(model="qwen3-30b-a3b", effort="high")
    monkeypatch.setenv("QWEN_MODEL_NAME", "qwen3:30b-a3b")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    response = backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["model"] == "qwen3:30b-a3b"
    assert response.model == "qwen3-30b-a3b"


# === a Gemma 4 on the person's own computer (2026-11-10) ===

def test_local_gemma_calls_send_lm_studios_name_and_no_effort(monkeypatch):
    """LM Studio knows it as "google/gemma-4-e2b" (and loads it on that name); the cost log keeps our id."""
    backend = OpenAICompatibleBackend(model="gemma-4-e2b", effort="xhigh")
    monkeypatch.delenv("GEMMA_4_E2B_MODEL_NAME", raising=False)  # after construction: see above
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    response = backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["model"] == "google/gemma-4-e2b"
    assert response.model == "gemma-4-e2b"
    assert "reasoning_effort" not in captured


def test_local_gemma_name_can_be_another_servers(monkeypatch):
    """Ollama names its models its own way: the env var replaces only the name on the wire."""
    backend = OpenAICompatibleBackend(model="gemma-4-12b", effort="high")
    monkeypatch.setenv("GEMMA_4_12B_MODEL_NAME", "gemma4:12b")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    response = backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["model"] == "gemma4:12b"
    assert response.model == "gemma-4-12b"


def test_local_gemma_without_an_address_stops_instead_of_calling_openai(monkeypatch):
    """No address set means no local server is known: stop, naming the .env line."""
    _patch_openai_constructor(monkeypatch)
    backend = OpenAICompatibleBackend(agent_name="author")  # before delenv: the constructor loads .env
    monkeypatch.delenv("LOCAL_MODEL_BASE_URL", raising=False)
    with pytest.raises(ValueError, match="LOCAL_MODEL_BASE_URL"):
        backend._get_client("gemma-4-e2b")
    assert _RecordingOpenAI.built == []


def test_reasoning_in_the_newer_reasoning_field_is_read_too(monkeypatch):
    """Newer vLLM/Ollama stream thinking as delta.reasoning, not delta.reasoning_content."""
    monkeypatch.setattr("agents.live_thinking._MIN_SECONDS_BETWEEN_WRITES", 0)
    seen_mid_stream = {}

    def chunks():
        yield SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content=None, reasoning="Let me think", tool_calls=None),
                finish_reason=None,
            )],
            usage=None,
        )
        seen_mid_stream["live"] = read_live_thinking()
        yield SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="hi", reasoning=None, tool_calls=None),
                finish_reason="stop",
            )],
            usage=_FakeUsage(10, 5, 0),
        )

    backend = OpenAICompatibleBackend(model="qwen3-30b-a3b", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: _fake_openai_client(chunks()))
    response = backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert seen_mid_stream["live"] == ("author", "Let me think")
    assert response.text == "hi"


def test_openrouter_calls_send_the_gateways_model_name(monkeypatch):
    """OpenRouter wants "qwen/qwen3.8-27b"; the response (and so the cost log) keeps our own id."""
    backend = OpenAICompatibleBackend(model="qwen3.8-27b", effort="medium")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    response = backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["model"] == "qwen/qwen3.8-27b"
    assert captured["reasoning_effort"] == "medium"
    assert captured["max_tokens"] == 64000
    assert response.model == "qwen3.8-27b"


def test_a_stop_ends_an_openai_compatible_stream_and_closes_it():
    """
    The UI's Stop button (cleanup review D2, 2026-10-02) on Grok, OpenRouter
    or a self-hosted model: no chunk is read after the Stop, and the stream
    is closed. An abandoned stream would keep its connection, and the model
    would keep generating, until garbage collection.
    """
    import threading

    import pytest

    from agents.openai_backend import _chunks_until_stopped
    from agents.run_control import RunStopped, stoppable

    class _Stream:
        def __init__(self):
            self.closed = False

        def __iter__(self):
            return iter(["first", "second", "third"])

        def close(self):
            self.closed = True

    stream, stop_event, read = _Stream(), threading.Event(), []
    with stoppable(stop_event), pytest.raises(RunStopped):
        for chunk in _chunks_until_stopped(stream):
            read.append(chunk)
            stop_event.set()  # pressed while the first chunk is being handled

    assert read == ["first"]
    assert stream.closed


def test_a_stop_while_the_model_thinks_in_silence_closes_the_stream_at_once():
    """
    Issue #40: a reasoning model sends nothing while it thinks, so a Stop
    checked between chunks waited for the next one (a minute or more). The
    watcher closes the stream at the Stop; the read that fails is the Stop.
    """
    import threading
    import time

    import pytest

    from agents.openai_backend import _chunks_until_stopped
    from agents.run_control import RunStopped, stoppable

    class _SilentStream:
        def __init__(self):
            self.closed = threading.Event()

        def __iter__(self):
            yield "first"
            if not self.closed.wait(30):  # thinking: nothing comes until it is closed
                yield "too late"
            raise ConnectionError("the connection was closed")

        def close(self):
            self.closed.set()

    stream, stop_event = _SilentStream(), threading.Event()
    threading.Timer(0.2, stop_event.set).start()
    started = time.monotonic()
    with stoppable(stop_event), pytest.raises(RunStopped):
        for _ in _chunks_until_stopped(stream):
            pass
    assert time.monotonic() - started < 5
    assert stream.closed.is_set()


def test_a_stream_read_to_the_end_is_closed_too():
    from agents.openai_backend import _chunks_until_stopped

    class _Stream:
        closed = False

        def __iter__(self):
            return iter(["only"])

        def close(self):
            self.closed = True

    stream = _Stream()
    assert list(_chunks_until_stopped(stream)) == ["only"]
    assert stream.closed


# === A stream dropped mid-reply is retried (live 2026-10-09) ==================

def test_a_connection_dropped_mid_stream_is_retried_not_fatal(monkeypatch):
    """Four of six parallel live runs crashed on httpx.ReadError ("WinError 10054") raised while iterating the stream."""
    import httpx
    import agents.backend as backend_module

    def dropping_stream():
        yield SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="par", reasoning_content=None, tool_calls=None),
                finish_reason=None,
            )],
            usage=None,
        )
        raise httpx.ReadError("[WinError 10054] connection reset")

    queue = [dropping_stream(), iter([_stop_chunk("hello")])]

    class FakeCompletions:
        def create(self, **kwargs):
            return queue.pop(0)

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(backend_module, "sleep_unless_stopped", lambda seconds: None)
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: FakeClient())

    response = backend.generate(system_prompt="SYS", user_message="hi", agent_label="planner")

    assert response.text == "hello", "the retry restarts the call; the dropped partial text is discarded"
    assert queue == [], "exactly one retry"


def test_a_reply_the_provider_ends_with_an_error_is_retried_not_fatal(monkeypatch):
    """Live 2026-11-04: OpenRouter's "Upstream error from Relace: The model stopped before completing the response" lost a build."""
    import httpx
    import openai
    import agents.backend as backend_module
    from agents.openai_backend import _sent_mid_reply

    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")

    def stopped_stream():
        yield SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="par", reasoning_content=None, tool_calls=None),
                finish_reason=None,
            )],
            usage=None,
        )
        raise openai.APIError("Upstream error from Relace: The model stopped before completing the response.",
                              request=request, body={"code": 502})

    queue = [stopped_stream(), iter([_stop_chunk("hello")])]

    class FakeCompletions:
        def create(self, **kwargs):
            return queue.pop(0)

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(backend_module, "sleep_unless_stopped", lambda seconds: None)
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: FakeClient())

    response = backend.generate(system_prompt="SYS", user_message="hi", agent_label="docs_finder")

    assert response.text == "hello" and queue == [], "one retry, the partial text discarded"
    refused = openai.BadRequestError("bad", response=httpx.Response(400, request=request), body=None)
    assert not _sent_mid_reply(refused), "an error with an HTTP status keeps failing loudly"


def test_a_full_context_on_a_local_server_stops_at_once_and_says_what_to_do(monkeypatch):
    """
    Live 2026-11-10: Gemma 4 E2B in LM Studio, loaded with 32K, answered "Context size has been
    exceeded." mid-reply. It was retried six times as a provider's passing trouble; the same
    prompt can never fit, so it stops at the first, naming the remedy.
    """
    import httpx
    import openai
    import agents.backend as backend_module
    from agents.openai_backend import ContextFull

    request = httpx.Request("POST", "http://localhost:1234/v1/chat/completions")
    calls = []

    def full_stream():
        raise openai.APIError(
            'Engine protocol predict stream returned an error: {"code":500,"message":"Context size has been exceeded.","type":"server_error"}',
            request=request, body={"code": 500})
        yield  # pragma: no cover - makes this a generator, as a real stream is

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return full_stream()

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(backend_module, "sleep_unless_stopped", lambda seconds: None)
    backend = OpenAICompatibleBackend(model="gemma-4-e2b", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: FakeClient())

    with pytest.raises(ContextFull, match="longer context"):
        backend.generate(system_prompt="SYS", user_message="hi", agent_label="maxima")
    assert len(calls) == 1, "not retried: the same prompt would overflow again"


def test_a_reply_that_finishes_with_error_is_retried_not_fatal(monkeypatch):
    """Live 2026-11-05: a stream OpenRouter ended with finish_reason "error" (MiMo V2.6 Flash) lost a build."""
    import agents.backend as backend_module

    def failed_stream():
        yield SimpleNamespace(
            choices=[SimpleNamespace(
                delta=SimpleNamespace(content="par", reasoning_content=None, tool_calls=None),
                finish_reason="error",
            )],
            usage=None,
        )

    queue = [failed_stream(), iter([_stop_chunk("hello")])]

    class FakeCompletions:
        def create(self, **kwargs):
            return queue.pop(0)

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(backend_module, "sleep_unless_stopped", lambda seconds: None)
    backend = OpenAICompatibleBackend(model="glm-5.3-flash", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: FakeClient())

    response = backend.generate(system_prompt="SYS", user_message="hi", agent_label="maxima")

    assert response.text == "hello" and queue == [], "one retry, the failed reply's text discarded"


def test_openais_own_api_gets_the_budget_as_max_completion_tokens(monkeypatch):
    """
    OpenAI's reasoning models take the output budget as max_completion_tokens (its API reference
    calls max_tokens deprecated and not compatible with them): the registry's output_limit_param
    reaches the wire, and max_tokens is not sent beside it. Every other vendor keeps max_tokens.
    """
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    backend = OpenAICompatibleBackend(model="gpt-6.2-sol", effort="medium")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["max_completion_tokens"] == 64000
    assert "max_tokens" not in captured
    assert captured["reasoning_effort"] == "medium"
    assert captured["model"] == "gpt-6.2-sol"


def test_openais_models_through_openrouter_keep_max_tokens_and_the_openrouter_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    backend = OpenAICompatibleBackend(model="gpt-6.2-sol-openrouter", effort="high")
    captured = _capture_create_kwargs(monkeypatch, backend, _one_plain_reply())
    backend.generate(system_prompt="SYS", user_message="q", agent_label="author")
    assert captured["max_tokens"] == 64000
    assert captured["model"] == "openai/gpt-6.2-sol"
