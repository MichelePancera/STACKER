"""
Which AI accounts are known to be empty, so the app says it beside the box where one asks, and not only after the asking
(blind testers, 2026-12-29: "a message beside the box would have helped"). No provider tells an app the balance of a
pay-as-you-go key, so this is what the calls themselves said: a call refused for credit marks its account, and the next
one that works on it clears it. Kept in memory: after a restart the first refusal says it again.
"""

import threading

_lock = threading.Lock()
_empty: dict = {}   # the variable the account's key is kept in -> the account's name

NAMES = {"ANTHROPIC_API_KEY": "Anthropic (Claude)", "XAI_API_KEY": "xAI (Grok)", "OPENROUTER_API_KEY": "OpenRouter",
         "OPENAI_API_KEY": "OpenAI", "DEEPSEEK_API_KEY": "DeepSeek"}


def _account_of(model: str) -> str:
    from agents import model_registry
    try:
        return model_registry.spec(model).api_key_env or "ANTHROPIC_API_KEY"
    except ValueError:   # a model id of a test, or one since removed
        return ""


def for_credit(error: BaseException) -> bool:
    """Whether a provider refused the call because the account has no credit left."""
    import anthropic
    import openai
    return "credit" in str(error).lower() and isinstance(error, (anthropic.APIStatusError, openai.APIStatusError))


def call_failed(model: str, error: BaseException) -> None:
    account = _account_of(model)
    if account and for_credit(error):
        with _lock:
            _empty[account] = NAMES.get(account, "AI")


def call_worked(model: str) -> None:
    if _empty:
        with _lock:
            _empty.pop(_account_of(model), None)


def empty_accounts() -> list:
    """The names of the accounts whose last call was refused for credit, in the order they ran out."""
    with _lock:
        return list(_empty.values())
