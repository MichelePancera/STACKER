"""
The one list of agents (session 3 of docs/batch_work_plan.md, 2026-10-22).

An agent is registered once, by its folder: definitions/agents/<agent>/ holds
its instructions in parts AND an `agent.json` saying who it is. Everything
that lists agents reads it from here: Settings > Assistants (model, effort,
the on/off switch), the Agents page, the /model, /effort and /agent commands,
the status line, the chat's names, the reports. Before, the same four names
were written out in seven places that had drifted apart (the log of
2026-10-22, session 3).

agent.json, one per agent folder (the part reader skips it: only `.md` files
are parts):

    title           what the app calls it ("AI author")
    role            one line on what it does, shown under the title
    order           where it comes in every list: pipeline order, who acts first
    default         {"model", "effort"}: what it runs on with an Anthropic key
    xai_only        the same with only an xAI key (agent_settings.recommended_for_keys)
    can_switch_off  whether the person (or the Planner) may turn it off
    on_by_default   whether it starts on (default true)
    off_means       for a switchable agent, what happens when it is off
    placeholders    {name: plain words} the code fills in its parts
    hands_to        [{"to": agent, "what": plain words}]: the arrows of the
                    Pipeline page (2026-10-23), who it passes work to. They
                    describe the wiring, which is still in the code
                    (agents/planned_authoring.py and the handoff tools); an
                    arrow to an agent that isn't registered is an error

Kept apart from agents/agent_settings.py, which owns what a session is set to
now; this module only says what exists and what it starts from.
"""

import json
import os
from dataclasses import dataclass, field

# The same folder agents/definitions.py reads the parts from (that module
# imports this one, so the path is worked out here rather than imported).
AGENTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "definitions", "agents")
AGENT_FILE = "agent.json"


@dataclass(frozen=True)
class AgentInfo:
    name: str                      # the id the code uses: "author"
    title: str                     # what the person reads: "AI author"
    role: str
    order: int
    model: str
    effort: str
    xai_model: str
    xai_effort: str
    can_switch_off: bool = False
    on_by_default: bool = True
    off_means: str = ""
    placeholders: dict = field(default_factory=dict)
    hands_to: tuple = ()           # ((to, what), ...): the Pipeline page's arrows


def _read(name: str, path: str) -> AgentInfo:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    try:
        return AgentInfo(
            name=name, title=data["title"], role=data["role"], order=int(data["order"]),
            model=data["default"]["model"], effort=data["default"]["effort"],
            xai_model=data["xai_only"]["model"], xai_effort=data["xai_only"]["effort"],
            can_switch_off=bool(data.get("can_switch_off", False)),
            on_by_default=bool(data.get("on_by_default", True)),
            off_means=data.get("off_means", ""), placeholders=dict(data.get("placeholders") or {}),
            hands_to=tuple((arrow["to"], arrow.get("what", "")) for arrow in data.get("hands_to") or ()),
        )
    except KeyError as missing:
        raise ValueError(f"{path}: missing {missing}") from None


def load(agents_dir: str = AGENTS_DIR) -> tuple:
    """Every registered agent, in order: each folder of `agents_dir` with an agent.json."""
    agents = []
    for name in os.listdir(agents_dir):
        path = os.path.join(agents_dir, name, AGENT_FILE)
        if os.path.isfile(path):
            agents.append(_read(name, path))
    known = {agent.name for agent in agents}
    for agent in agents:
        for to, _ in agent.hands_to:
            if to not in known:
                raise ValueError(f"{agent.name}/{AGENT_FILE}: hands_to names {to!r}, which isn't an agent")
    return tuple(sorted(agents, key=lambda a: (a.order, a.name)))


# Read once at import: the settings below are built from it, and a new agent
# needs its code too, so a restart is expected anyway.
AGENTS = load()
BY_NAME = {agent.name: agent for agent in AGENTS}


def names() -> tuple:
    return tuple(agent.name for agent in AGENTS)


def title(name: str) -> str:
    """What the person reads for `name`; the id itself for an unknown name."""
    agent = BY_NAME.get(name)
    return agent.title if agent else name


def switchable() -> tuple:
    return tuple(agent.name for agent in AGENTS if agent.can_switch_off)
