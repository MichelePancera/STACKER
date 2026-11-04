"""
The terminal's answer to the UI's sidebar: type `/effort author high`,
`/model author claude-opus-4-8`, `/agent author off`, or `/cache 1h` at
any "You:" prompt to change how an agent runs, mid-run.

WHY IT HOOKS input() RATHER THAN BEING A MENU OR A KEYPRESS:
Every interactive prompt in this project — Concierge's, Planner's,
planned_authoring.py's delete-branch question — is a plain input() call, and
all three entry points already work by replacing that one function
(agents/turn_bridge.py and agents/ui_bridge.py both do exactly this). So
wrapping input() once here means every command works at every prompt in the
pipeline, with no orchestration file needing to know it exists. A menu would
need a place to live in a conversation that has none; a background
keypress-listener would be platform-specific and would fight with the live
token-by-token streaming for the same terminal.

"BUT I CAN ONLY TYPE WHEN IT'S MY TURN" — THAT'S NOT THE LIMITATION IT LOOKS
LIKE: a change only ever takes effect on an agent's *next* turn/step anyway
(see agents/backend.py's _resolve_for_turn, and agents/retrieved_authoring.py
for enabled), and the moment you're being asked "You:" is precisely the
moment before the next turns run. So the one point where you can type is the
one point where typing changes the most. The only thing this genuinely can't
do is retune an agent that is already mid-stream — and that turn was always
going to finish at the setting it started with.

WHY A COMMAND IS SAFE TO MIX INTO A CHAT PROMPT: a handled command is never
returned to the pipeline as a message — the wrapper below simply asks again
— so the agent never sees it, and the conversation is unchanged. Only text
starting with one of the four command words is treated this way; everything
else, including Planner's own advisory prose about whether to disable an
agent, is passed through untouched — Planner can only *suggest* one of these
commands in conversation, never issue it itself (Michele's call, 2026-07-17:
enable/disable stays manual by the user, advised by Planner).
"""

import builtins
from typing import Optional

from agents import api_keys, model_registry
from agents.agent_settings import (
    AGENT_NAMES,
    AVAILABLE_MODELS,
    CACHE_TTLS,
    DEFAULT_CACHE_TTL,
    RECOMMENDED,
    TOGGLABLE_AGENTS,
    live_settings,
)

EFFORT_COMMAND = "/effort"
MODEL_COMMAND = "/model"
AGENT_COMMAND = "/agent"
CACHE_COMMAND = "/cache"

USAGE = (
    f"Usage: {EFFORT_COMMAND} [<agent> <level>]  — show/change how hard an agent thinks\n"
    f"       {MODEL_COMMAND} [<agent> <model>]   — show/change which model an agent runs on\n"
    f"       {AGENT_COMMAND} <agent> on|off       — turn an agent on/off          \n"
    f"       {CACHE_COMMAND} [5m|1h]              — show/change the whole session's cache freshness\n"
    f"  agents: {', '.join(AGENT_NAMES)}\n"
    f"  levels: depend on the agent's model (cheapest first) — "
    f"Claude: {', '.join(model_registry.CLAUDE_EFFORT_LEVELS)}; "
    f"DeepSeek: {', '.join(model_registry.DEEPSEEK_EFFORT_LEVELS)}; "
    f"Grok: {', '.join(model_registry.GROK_EFFORT_LEVELS)}; "
    f"OpenRouter models: {', '.join(model_registry.OPENROUTER_EFFORT_LEVELS)}; "
    f"Haiku 4.5 and the self-hosted Qwen: none\n"
    f"  models: {', '.join(AVAILABLE_MODELS)}\n"
    f"  togglable: {', '.join(TOGGLABLE_AGENTS)} (the others always run)\n"
    f"  cache TTLs: {', '.join(CACHE_TTLS)} (1h costs more per cache write, but survives longer gaps — "
    f"see agents/pricing.py)"
)


def describe_current() -> str:
    """The whole table: what each agent is set to now, and what's recommended."""
    lines = ["Per-agent settings (a change applies from that agent's next turn/step):"]
    current = live_settings().all()
    for agent_name in AGENT_NAMES:
        setting = current[agent_name]
        recommended = RECOMMENDED[agent_name]
        off_recommendation = [
            f"effort {recommended.effort}" if setting.effort != recommended.effort else "",
            f"model {recommended.model}" if setting.model != recommended.model else "",
        ]
        off_recommendation = [item for item in off_recommendation if item]
        note = f"  (recommended: {', '.join(off_recommendation)})" if off_recommendation else ""
        # A model that takes no effort at all (Haiku) shows its stored effort
        # as inert, so the table doesn't imply a level is doing something.
        effort_shown = setting.effort if model_registry.effort_levels(setting.model) else f"{setting.effort} (ignored)"
        state = "on" if setting.enabled else "OFF"
        lines.append(f"  {agent_name:<10} {state:<3} {effort_shown:<13} {setting.model}{note}")
    cache_ttl = live_settings().cache_ttl()
    cache_note = "" if cache_ttl == DEFAULT_CACHE_TTL else f"  (recommended: {DEFAULT_CACHE_TTL})"
    # The cache dial is Anthropic-only; flag it as inert when no agent is on a
    # model it affects, matching the UI's disabled slider (see ui/app.py).
    current_models = [current[agent_name].model for agent_name in AGENT_NAMES]
    if not model_registry.any_supports_cache_ttl(current_models):
        cache_note = "  (Anthropic-only — inert: no agent is on a Claude model right now)"
    lines.append(f"  cache TTL (whole session, Anthropic-only): {cache_ttl}{cache_note}")
    lines.append(USAGE)
    return "\n".join(lines)


def _handle_effort(arguments: list) -> str:
    if not arguments:
        return describe_current()
    if len(arguments) != 2:
        return f"Sorry, I didn't understand that.\n{USAGE}"
    agent_name, level = arguments[0].lower(), arguments[1].lower()
    if agent_name not in RECOMMENDED:
        return f"'{agent_name}' isn't one of this project's agents.\n{USAGE}"
    # Valid levels are per-model now (agents/model_registry.py): checked
    # against whatever model THIS agent is currently on, not one global list.
    model = live_settings().get(agent_name).model
    levels = model_registry.effort_levels(model)
    if not levels:
        return f"{agent_name} is on {model}, which takes no effort setting — there's nothing to change."
    if level not in levels:
        return f"'{level}' isn't a valid effort for {model}. Valid levels: {', '.join(levels)}.\n{USAGE}"
    if not live_settings().set_effort(agent_name, level):
        return f"{agent_name} is already at '{level}' — nothing changed."
    return ""


def _handle_model(arguments: list) -> str:
    if not arguments:
        return describe_current()
    if len(arguments) != 2:
        return f"Sorry, I didn't understand that.\n{USAGE}"
    agent_name, model = arguments[0].lower(), arguments[1].lower()
    if agent_name not in RECOMMENDED:
        return f"'{agent_name}' isn't one of this project's agents.\n{USAGE}"
    if model not in AVAILABLE_MODELS:
        return f"'{model}' isn't one of the available models.\n{USAGE}"
    if not live_settings().set_model(agent_name, model):
        return f"{agent_name} is already on '{model}' — nothing changed."
    # The switch itself is announced by agent_settings (hence "" on success),
    # but a model whose key isn't set deserves a heads-up now, not a failure
    # on the agent's next turn — same message the UI shows (agents/api_keys.py).
    return api_keys.missing_key_message(model) or ""


def _handle_agent(arguments: list) -> str:
    if not arguments:
        return describe_current()
    if len(arguments) != 2:
        return f"Sorry, I didn't understand that.\n{USAGE}"
    agent_name, state = arguments[0].lower(), arguments[1].lower()
    if agent_name not in RECOMMENDED:
        return f"'{agent_name}' isn't one of this project's agents.\n{USAGE}"
    if state not in ("on", "off"):
        return f"'{state}' isn't 'on' or 'off'.\n{USAGE}"
    try:
        changed = live_settings().set_enabled(agent_name, state == "on")
    except ValueError as e:
        return str(e)
    if not changed:
        return f"{agent_name} is already {state} — nothing changed."
    return ""


def _handle_cache(arguments: list) -> str:
    if not arguments:
        return describe_current()
    if len(arguments) != 1:
        return f"Sorry, I didn't understand that.\n{USAGE}"
    ttl = arguments[0].lower()
    if ttl not in CACHE_TTLS:
        return f"'{ttl}' isn't a cache TTL.\n{USAGE}"
    if not live_settings().set_cache_ttl(ttl):
        return f"cache TTL is already '{ttl}' — nothing changed."
    return ""


def handle_settings_command(text: str) -> Optional[str]:
    """
    Deal with `text` if it's one of the four settings commands.

    Returns None if this is an ordinary message that should go to the agents
    untouched — that's the common case, and it's what keeps this invisible
    to a normal conversation. Otherwise returns what to print back, which is
    deliberately "" for a successful change: agents/agent_settings.py already
    announces those through emit(), so that the terminal and the UI report a
    change identically and in one place. Printing a second confirmation here
    would just say the same thing twice in the same terminal.
    """
    stripped = text.strip()
    parts = stripped.split()
    if not parts:
        return None
    # "/efforts", "/modeling", "/agentic" — starts with a command's letters
    # but isn't the command. Belongs to the conversation, not to us.
    first_word = parts[0].lower()
    if first_word == EFFORT_COMMAND:
        return _handle_effort(parts[1:])
    if first_word == MODEL_COMMAND:
        return _handle_model(parts[1:])
    if first_word == AGENT_COMMAND:
        return _handle_agent(parts[1:])
    if first_word == CACHE_COMMAND:
        return _handle_cache(parts[1:])
    return None


def install_console_commands() -> None:
    """
    Make every "You:" prompt for the rest of this process understand
    /effort, /model, /agent, /cache, and /reference-mode. Call this ONCE, from
    an entry point, and — importantly — AFTER any other input() replacement
    (agents/turn_bridge.py's), so this wraps that one rather than being
    overwritten by it.
    """
    previous_input = builtins.input

    def input_with_commands(prompt: str = "") -> str:
        while True:
            text = previous_input(prompt)
            reply = handle_settings_command(text)
            if reply is None:
                return text  # an ordinary message — hand it to the pipeline
            if reply:
                print(reply)
            # Handled: ask again rather than returning, so the agents never
            # see the command as a conversation turn.

    builtins.input = input_with_commands
