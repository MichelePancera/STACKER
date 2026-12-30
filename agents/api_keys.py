"""
"Is this model's API key set?" — asked in one place, answered in one voice.

WHY THIS FILE EXISTS:
The model dropdown offers every model the project knows (Michele,
2026-09-30: the open models should always be in the list, whether or not a
key is set up), so it's now normal to pick a model whose key nobody has
added. Without a check, that surfaced only as the OpenAI SDK's own terse
error on the first call, deep inside a run. This file writes ONE plain
message naming the missing .env variable and where to get a key, and three
places show it: the UI under the dropdown (ui/app.py), the terminal's
/model command (agents/settings_command.py), and the backend when a call is
actually attempted (agents/openai_backend.py). Selecting a keyless model is
still allowed — the message is a heads-up, not a block.
"""

import os
from typing import Optional

from dotenv import load_dotenv

from agents import model_registry
from agents.session import current_session

# Anthropic models get their key differently from the others: the session's
# own key if the UI set one, else this variable (see agents/backend.py).
ANTHROPIC_KEY_ENV = "ANTHROPIC_API_KEY"
ANTHROPIC_KEY_URL = "https://console.anthropic.com"

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def missing_key_message(model: str) -> Optional[str]:
    """
    A plain-language message if `model` can't run because its API key isn't
    set, or None when it's fine (key present, or a model that needs none —
    the self-hosted Qwen).
    """
    # Doesn't override anything already in the environment — just makes sure
    # a key that lives only in .env counts as set, whoever asks first.
    load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))
    spec = model_registry.spec(model)

    if spec.provider == model_registry.ANTHROPIC:
        if current_session().api_key or os.environ.get(ANTHROPIC_KEY_ENV):
            return None
        key_env, key_url = ANTHROPIC_KEY_ENV, ANTHROPIC_KEY_URL
    else:
        if spec.api_key_optional or not spec.api_key_env:
            return None
        if os.environ.get(spec.api_key_env):
            return None
        key_env, key_url = spec.api_key_env, spec.api_key_url

    where = f" Get one at {key_url}," if key_url else ""
    return (
        f"{spec.display_name} needs an API key, and {key_env} isn't set.{where} "
        f"then add it in Settings > AI keys (in a developer's copy: {key_env}=... in the .env file, then restart). Until then, "
        f"any agent on this model will stop with this message when it runs."
    )
