"""
The pipelines: which assistants run, and how a question is built
(Michele, 2026-11-02: "from now on we will have several pipelines, some
default ones we provide and some potentially made by the users").

WHERE THEY LIVE. Ours: definitions/pipelines/<name>/pipeline.json, shipped
with the app. A person's own: my_pipelines/<name>/pipeline.json (the
project's, untracked, or MY_PIPELINES_DIR; the desktop app points that at
the person's data folder), read the same way. The one in use is PIPELINE
(.env or settings.env), "standard" when unset. definitions/pipelines/README.md
says what a file holds.

WHAT A PIPELINE MAY DO. Wire blocks of code and assistants that exist: a
pipeline file names its assistants (folders of definitions/agents/) and the
block that builds a question from a locked plan, with that block's settings.
A person's own code never runs from one (docs/webapp_plan.md §5.2). The
blocks, each with its contract (a locked plan in, a BuildResult out):

- "author": the Reference picker and the AI author (agents/retrieved_authoring.py).
- "small_steps": the Maxima author, the text author, the blind solver and the
  diagnostician, with code between them (agents/small_steps.py).

Read fresh on every call (a few small files), so an edited file counts at
the next build without a restart, as the agents' parts do.
"""

import json
import os
from dataclasses import dataclass, field
from typing import Optional

from agents import agent_registry
from agents.code_tools import CODE_TOOLS

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPELINES_DIR = os.path.join(_PROJECT_ROOT, "definitions", "pipelines")
PIPELINE_FILE = "pipeline.json"
MY_PIPELINES_ENV = "MY_PIPELINES_DIR"
CHOSEN_ENV = "PIPELINE"
DEFAULT = "standard"

# The blocks a pipeline can build with, and each one's settings: name -> (kind, default).
# "int" is a whole number from 1 to 10; "types" a list of answer box types from SMALL_STEPS_TYPES;
# "block" another block's name (the one that builds what this one can't).
# Choice boxes since 2026-11-02 (plan step 4): their grading is code's, the options the Maxima author's.
SMALL_STEPS_TYPES = ("algebraic", "numerical", "matrix", "radio", "dropdown", "checkbox")
BUILD_BLOCKS = {
    "author": {},
    "small_steps": {
        "core_rounds": ("int", 3),
        "check_rounds": ("int", 3),
        "input_types": ("types", list(SMALL_STEPS_TYPES)),
        "otherwise": ("block", "author"),
        # A reply that doesn't read is sent back this many times, free, before the step fails.
        "format_retries": ("int", 1),
        # Cores asked at once, the first the engine accepts kept (generate and verify, 2026-11-02).
        "core_candidates": ("int", 1),
        # The models a stuck step goes up to, one at a time, before it fails: then back down (2026-11-03).
        "escalate": ("models", []),
        # The sheet first: parameters and conditions, the draws written by code, then the model answers
        # and the mistakes as steps of their own (agents/small_steps_sheet.py, 2026-11-03).
        "sheet": ("flag", False),
        # The variants designer first (definitions/agents/variants/, 2026-11-06): which draws make a fair exercise,
        # as lines the Maxima author's draws must meet and code checks on many draws. Not with the sheet.
        "variants": ("flag", False),
        # Gradings asked at once for each answer box, the one with the fewest failing tests kept (2026-11-03).
        "grading_candidates": ("int", 1),
        # The bench's Maxima measure (2026-11-05, tools/author_bench.py --core-only): the build ends once the
        # core (the Maxima author's variables, answers and mistakes, with the text author's question text) is
        # accepted, so models are compared on the Maxima author's step alone, at a fraction of a build's cost.
        "stop_after_core": ("flag", False),
    },
}


# The blocks that plan a question with the person, before it is built (2026-11-05): ours, the Planner as one
# assistant; and Small steps' Planner, code leading the conversation over the plan's form with small calls
# (agents/small_planner.py, docs/small_steps_planner.md). Same kinds of settings as the build blocks.
PLAN_BLOCKS = {
    "planner": {
        # Similar questions the Planner can ask for, from the plan library (agents/similar_questions.py); 0: none.
        "similar_questions": ("int", 3),
    },
    "small_planner": {
        # A reply that doesn't read is sent back this many times, free.
        "format_retries": ("int", 2),
        # Similar questions offered to the person, at the start and once the plan is clear.
        "proposals": ("int", 3),
        # Similar plans each drafting call is shown, as ideas.
        "examples": ("int", 2),
    },
}


class PipelineProblem(ValueError):
    """A pipeline file that can't be used as it is; the message says which file and why."""


@dataclass(frozen=True)
class Pipeline:
    name: str                 # its folder: "small_steps"
    title: str                # what the app calls it: "Small steps"
    description: str
    agents: tuple             # the assistants it uses, in the pipeline's own order (the page's, top to bottom)
    block: str                # how it builds a question: a key of BUILD_BLOCKS
    # The block's settings, defaults filled in, and "tools": the code tools the pipeline turns on
    # (agents/code_tools.py), carried with the settings so the block that builds gets them.
    settings: dict = field(default_factory=dict)
    ours: bool = True         # shipped with the app, or the person's own
    path: str = ""
    # Who passes what to whom beyond the assistants' own `hands_to` (agent.json): the wiring
    # this pipeline adds, as (from, to, what). Ours adds none; Small steps adds Planner -> Maxima.
    extra_arrows: tuple = ()
    # How the question is planned: a key of PLAN_BLOCKS ("planner", ours, when the file names none), and
    # that block's settings, defaults filled in.
    plan_block: str = "planner"
    plan_settings: dict = field(default_factory=dict)

    def setting(self, name: str):
        return self.settings[name]

    @property
    def tools(self) -> tuple:
        """The code tools this pipeline turns on, in its file's order."""
        return tuple(self.settings.get("tools", ()))


def my_pipelines_dir() -> str:
    """The folder holding the pipelines this person made (see the module docstring)."""
    return os.environ.get(MY_PIPELINES_ENV) or os.path.join(_PROJECT_ROOT, "my_pipelines")


def _settings(block: str, given: dict, path: str, blocks: Optional[dict] = None) -> dict:
    """The block's settings (a build block's, or a plan block's with `blocks`): each one given, checked, or its default."""
    spec = (BUILD_BLOCKS if blocks is None else blocks)[block]
    unknown = sorted(set(given) - set(spec))
    if unknown:
        known = ", ".join(sorted(spec)) or "none"
        raise PipelineProblem(f"{path}: the {block!r} block has no setting {', '.join(map(repr, unknown))} (its settings: {known})")
    settings = {}
    for name, (kind, default) in spec.items():
        value = given.get(name, default)
        if kind == "int":
            if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 10:
                raise PipelineProblem(f"{path}: {name} is a whole number from 1 to 10, not {value!r}")
        elif kind == "types":
            if not isinstance(value, list) or not value or any(t not in SMALL_STEPS_TYPES for t in value):
                raise PipelineProblem(
                    f"{path}: input_types is a list from {', '.join(SMALL_STEPS_TYPES)}, not {value!r}")
        elif kind == "flag":
            if not isinstance(value, bool):
                raise PipelineProblem(f"{path}: {name} is true or false, not {value!r}")
        elif kind == "models":
            from agents.model_registry import known_ids
            if not isinstance(value, list) or any(m not in known_ids() for m in value):
                raise PipelineProblem(f"{path}: {name} is a list of model ids from the app's list, not {value!r}")
        elif kind == "block":
            if value not in BUILD_BLOCKS or value == block:
                raise PipelineProblem(f"{path}: {name} names another block ({', '.join(b for b in BUILD_BLOCKS if b != block)}), not {value!r}")
        settings[name] = list(value) if isinstance(value, list) else value
    return settings


def _tools(block: str, given, path: str) -> list:
    """The code tools a pipeline turns on: each one known, and called by the pipeline's block."""
    if not isinstance(given, list) or not all(isinstance(tool, str) for tool in given):
        raise PipelineProblem(f"{path}: tools is a list of code tools' names ({', '.join(CODE_TOOLS)})")
    for tool in given:
        if tool not in CODE_TOOLS:
            raise PipelineProblem(f"{path}: no code tool called {tool!r} (there are: {', '.join(CODE_TOOLS)})")
        if block not in CODE_TOOLS[tool].blocks:
            raise PipelineProblem(f"{path}: the {block!r} block doesn't call {tool!r} yet "
                                  f"(called by: {', '.join(CODE_TOOLS[tool].blocks)})")
    return list(dict.fromkeys(given))


def _read(name: str, path: str, ours: bool) -> Pipeline:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as error:
        raise PipelineProblem(f"{path}: can't be read as JSON ({error})") from None
    for key in ("title", "agents", "build"):
        if key not in data:
            raise PipelineProblem(f"{path}: missing {key!r}")
    known = set(agent_registry.names())
    agents = data["agents"]
    if not isinstance(agents, list) or not agents:
        raise PipelineProblem(f"{path}: agents is a list of assistants")
    missing = [agent for agent in agents if agent not in known]
    if missing:
        raise PipelineProblem(f"{path}: no assistant called {', '.join(map(repr, missing))} (there are: {', '.join(sorted(known))})")
    build = data["build"]
    block = build.get("block") if isinstance(build, dict) else None
    if block not in BUILD_BLOCKS:
        raise PipelineProblem(f"{path}: build.block is one of {', '.join(BUILD_BLOCKS)}, not {block!r}")
    settings = _settings(block, {k: v for k, v in build.items() if k != "block"}, path)
    settings["tools"] = _tools(block, data.get("tools", []), path)
    needed = set(block_agents(block)) | set(block_agents(settings.get("otherwise", "")))
    left_out = sorted(needed - set(agents))
    if left_out:
        raise PipelineProblem(f"{path}: the {block!r} block needs {', '.join(map(repr, left_out))} in agents")
    plan = data.get("plan") or {"block": "planner"}
    plan_block = plan.get("block") if isinstance(plan, dict) else None
    if plan_block not in PLAN_BLOCKS:
        raise PipelineProblem(f"{path}: plan.block is one of {', '.join(PLAN_BLOCKS)}, not {plan_block!r}")
    plan_settings = _settings(plan_block, {k: v for k, v in plan.items() if k != "block"}, path, PLAN_BLOCKS)
    left_out = sorted(set(block_agents(plan_block)) - set(agents))
    if left_out:
        raise PipelineProblem(f"{path}: the {plan_block!r} plan block needs {', '.join(map(repr, left_out))} in agents")
    extra = []
    for arrow in data.get("arrows") or []:
        ends = (arrow.get("from"), arrow.get("to")) if isinstance(arrow, dict) else (None, None)
        if not all(end in agents for end in ends) or not str(arrow.get("what", "")).strip():
            raise PipelineProblem(f"{path}: an arrow is {{\"from\", \"to\", \"what\"}} between two of its agents, not {arrow!r}")
        extra.append((ends[0], ends[1], str(arrow["what"])))
    return Pipeline(
        name=name, title=str(data["title"]), description=str(data.get("description", "")),
        agents=tuple(dict.fromkeys(agents)), block=block, settings=settings,
        ours=ours, path=path, extra_arrows=tuple(extra), plan_block=plan_block, plan_settings=plan_settings,
    )


def arrows(pipeline: Pipeline) -> list:
    """
    Who passes what to whom in this pipeline, (from, to, what): each of its assistants' own
    `hands_to` to another of its assistants, then the arrows the pipeline adds.
    """
    found = [(agent.name, to, what) for agent in agent_registry.AGENTS if agent.name in pipeline.agents
             for to, what in agent.hands_to if to in pipeline.agents]
    return found + [arrow for arrow in pipeline.extra_arrows if arrow[:2] not in {a[:2] for a in found}]


def block_agents(block: str) -> tuple:
    """The assistants a block calls (the planning and review around it are the pipeline's own)."""
    return {"author": ("retriever", "author"),
            "small_steps": ("maxima", "writer", "solver", "diagnostician"),
            "planner": ("planner",),
            "small_planner": ("plan_router", "plan_listener", "plan_drafter", "plan_voice")}.get(block, ())


def _folder(folder: str, ours: bool) -> dict:
    found = {}
    if not os.path.isdir(folder):
        return found
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name, PIPELINE_FILE)
        if os.path.isfile(path):
            found[name] = _read(name, path, ours)
    return found


def load(ours_dir: str = PIPELINES_DIR, mine_dir: Optional[str] = None) -> dict:
    """Every pipeline, name -> Pipeline: ours first, then the person's own (never under one of our names)."""
    pipelines = _folder(ours_dir, ours=True)
    for name, pipeline in _folder(mine_dir or my_pipelines_dir(), ours=False).items():
        if name in pipelines:
            raise PipelineProblem(f"{pipeline.path}: {name!r} is the name of one of the app's pipelines; give yours another")
        pipelines[name] = pipeline
    return pipelines


def get(name: str) -> Pipeline:
    pipelines = load()
    if name not in pipelines:
        raise PipelineProblem(f"There's no pipeline called {name!r} (there are: {', '.join(pipelines)}).")
    return pipelines[name]


def chosen_name() -> str:
    return (os.environ.get(CHOSEN_ENV) or "").strip() or DEFAULT


def chosen() -> Pipeline:
    """The pipeline in use (PIPELINE). An unknown name is an error that names the ones there are."""
    return get(chosen_name())


def build_for(pipeline: Pipeline, new_question: bool) -> str:
    """
    The block that builds this question: the pipeline's own, or its `otherwise`
    for what it can't build. Small steps builds new questions only (a question
    already in the bank goes to the AI author, which keeps what it doesn't change).
    """
    if pipeline.block == "small_steps" and not new_question:
        return pipeline.setting("otherwise")
    return pipeline.block
