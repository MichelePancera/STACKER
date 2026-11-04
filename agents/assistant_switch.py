"""
An agent switches an assistant on or off when the person asks for it in the
chat (Michele, 2026-10-23: "activate author" got the Concierge asking which
question; "agents should be able to interact with the app just as much as the
user would"). The same switch as an assistant's box on the Pipeline page
(Settings > Assistants until the UI restructure of 2026-10-30).

One tool, switch_assistant, for the agents that talk with the person (the
Concierge, the orchestrator). The Planner keeps its own way, mid-build
(AGENT_SETTINGS_CHANGE, agents/planned_authoring.py).

WHAT IT CHANGES: this sitting's own settings, from its next step
(agents/agent_settings.py's set_enabled, as the terminal's /agent command),
and, where the app keeps the person's choices (the desktop app's
assistants.json), that saved choice too, so Settings shows it and every new
sitting follows it. The web app's server registers how to save it
(use_saver); without one, only this sitting changes, and the answer says so.

The 2026-07-17 rule (enable/disable stays the person's, the Planner only
advising) still holds in spirit: the agent switches only on the person's own
request, a direct command needing no confirmation (as show_page).
"""

from typing import Callable, Optional

from agents import agent_registry
from agents.agent_settings import live_settings

SWITCH_ASSISTANT = "switch_assistant"

# How the app saves the person's choice ({agent: on}), set by the server; None: nowhere to save it.
_saver: Optional[Callable[[str, bool], None]] = None


def use_saver(saver: Optional[Callable[[str, bool], None]]) -> None:
    """Where the person's on/off choices are kept (the desktop app's server sets it when it starts)."""
    global _saver
    _saver = saver


def switch_assistant_tool() -> dict:
    switchable = list(agent_registry.switchable())
    names = "; ".join(f"{a.name}: the {a.title} ({a.off_means or 'skipped'} when off)"
                      for a in agent_registry.AGENTS if a.can_switch_off)
    return {
        "name": SWITCH_ASSISTANT,
        "description": "Switch an assistant on or off, as its box on the Assistants page does: from its next step, and "
                       f"for every new conversation. Only when the person asks. {names}.",
        "input_schema": {
            "type": "object",
            "properties": {"agent": {"type": "string", "enum": switchable}, "on": {"type": "boolean"}},
            "required": ["agent", "on"],
        },
    }


def execute_switch_assistant(tool_input: dict) -> str:
    agent = str(tool_input.get("agent") or "")
    on = tool_input.get("on")
    if agent not in agent_registry.switchable():
        return f"Error: '{agent}' has no on/off switch; these do: {', '.join(agent_registry.switchable())}."
    if not isinstance(on, bool):
        return "Error: say on (true) or off (false)."
    try:
        live_settings().set_enabled(agent, on)
    except (ValueError, RuntimeError) as problem:
        return f"Error: {problem}"
    state = "on" if on else "off"
    if _saver is None:
        return f"The {agent} is {state} for this conversation (this app keeps no saved choice)."
    try:
        _saver(agent, on)
    except OSError as problem:
        return f"The {agent} is {state} for this conversation, but Settings couldn't save it: {problem}"
    return f"The {agent} is {state}, here and on the Assistants page."
