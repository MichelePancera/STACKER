"""
agents/api_keys.py — the one "is this model's key set?" check, whose message
the UI dropdown, the /model command and the backend all show.

Added 2026-09-30 with the open models: Michele wants every model in the
dropdown whether or not its key is set up, and a proper message when one
isn't — so the message's content and the "needs no key" cases are pinned.
"""

import pytest

from agents import api_keys
from agents.session import new_session, use_session


@pytest.fixture(autouse=True)
def no_real_env(monkeypatch):
    """The check reloads the real .env each call; here only what a test sets counts."""
    monkeypatch.setattr(api_keys, "load_dotenv", lambda *a, **k: None)
    for name in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY",
                 "DEEPSEEK_API_KEY", "QWEN_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_a_keyless_openrouter_model_names_the_env_line_and_where_to_get_a_key():
    message = api_keys.missing_key_message("qwen3.8-27b")
    assert "Qwen3.8 27B" in message
    assert "OPENROUTER_API_KEY" in message
    assert "https://openrouter.ai/keys" in message
    assert ".env" in message


def test_no_message_once_the_key_is_set(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    assert api_keys.missing_key_message("qwen3.8-27b") is None


def test_the_self_hosted_qwen_never_needs_a_key():
    assert api_keys.missing_key_message("qwen3-30b-a3b") is None


@pytest.mark.parametrize("model, env", [
    ("grok-4.6", "XAI_API_KEY"),
    ("deepseek-v4-pro", "DEEPSEEK_API_KEY"),
    ("claude-sonnet-5", "ANTHROPIC_API_KEY"),
])
def test_every_vendor_gets_the_same_kind_of_message(model, env):
    assert env in api_keys.missing_key_message(model)


def test_an_anthropic_key_given_to_the_session_counts_as_set():
    """The UI can hand a session its own Anthropic key (agents/session.py) — that must count, not only .env."""
    with use_session(new_session(api_key="session-key")):
        assert api_keys.missing_key_message("claude-sonnet-5") is None
