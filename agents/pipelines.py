"""
The pipelines: which assistants run, and how a question is built
(Michele, 2026-11-02: "from now on we will have several pipelines, some
default ones we provide and some potentially made by the users").

WHERE THEY LIVE. Ours: definitions/pipelines/<name>/pipeline.json, shipped
with the app. A person's own: my_pipelines/<name>/pipeline.json (the
project's, untracked, or MY_PIPELINES_DIR; the desktop app points that at
the person's data folder), read the same way. The one in use is PIPELINE
(.env or settings.env), "standard" when unset. definitions/pipelines/README.md
says what a file holds. A person's own is a whole folder that can be copied, saved
as one file and brought in elsewhere (agents/my_pipelines.py, 2026-12-29):

    pipeline.json                          the wiring, the settings, and `assistants`: each one's model, effort
                                           and switch in this pipeline, over the person's Settings
    instructions/<agent>/<part path>.md    its own text of a part, over the person's copy and the app's
                                           (agents/definitions.py)

WHAT A PIPELINE MAY DO. Wire blocks of code and assistants that exist: a
pipeline file names its assistants (folders of definitions/agents/) and the
block that builds a question from a locked plan, with that block's settings.
A person's own code never runs from one (docs/webapp_plan.md §5.2). The
blocks, each with its contract (a locked plan in, a BuildResult out):

- "author": the Reference picker and the AI author (agents/retrieved_authoring.py).
- "finest": the AI author's build, then an exam written blind and typed by code,
  what the author makes of it, and an exam again (agents/finest.py).
- "small_steps": the Maxima author, the text author, the blind solver and the
  diagnostician, with code between them (agents/small_steps.py).
- "ben": Ben Davies's author, his checks, his reviewer and (switched on) his
  enricher, as his /develop-section runs them (agents/ben_pipeline.py; the
  "Ben system (demonstration)" pipeline, docs/ben_demo_pipeline.md).

AN ANALYSIS PIPELINE (Michele, 2026-12-01: "a new pipeline in the set of
pipelines"; "we want to be able to use it as any other pipeline"): besides
`plan` and `build` (the questions it changes and writes are planned and built
as in any pipeline), an `analyze` block, "analysis", with its settings: a set
of questions (a bank, part of one, a folder, a Moodle export) taken through
agents/bank_analysis.py by the bank organizer, a group reviewer for each of its
groups, the analysis reviewer and the gaps reader; the fixes chosen go to a
batch. It can be the pipeline in use like any other.

Read fresh on every call (a few small files), so an edited file counts at
the next build without a restart, as the agents' parts do.
"""

import json
import os
from dataclasses import dataclass, field
from typing import Optional

from agents import agent_registry
from agents.code_tools import CODE_TOOLS
from agents.modes import picked_pipeline

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPELINES_DIR = os.path.join(_PROJECT_ROOT, "definitions", "pipelines")
PIPELINE_FILE = "pipeline.json"
INSTRUCTIONS = "instructions"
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
    # Small steps since 2026-12-29 (agents/form_build.py): one short form filled in by a small model, the rest code's.
    "one_form": {
        # Rounds in all: the first form, then what is wrong mended, field by field.
        "rounds": ("int", 5),
        # Forms asked at once, the first STACK accepts kept.
        "candidates": ("int", 2),
        # Variants students get, chosen by code; fewer when the values allow fewer.
        "variants": ("int", 10),
        "input_types": ("types", list(SMALL_STEPS_TYPES)),
        "otherwise": ("block", "author"),
    },
    # Finest (agents/finest.py): the AI author's build, then its exam, what the author makes of it, and a last mend.
    "finest": {
        # Variants each exam is written on.
        "exam_variants": ("int", 3),
        # The rounds of STACK's checks each new version may take.
        "better_rounds": ("int", 3),
        # Times a fault the exam still finds goes back.
        "mend_rounds": ("int", 1),
    },
    # Ben Davies's kit (agents/ben_pipeline.py): his author's validation rounds, and his reviewer's REVISE rounds.
    "ben": {
        "author_rounds": ("int", 3),
        "review_rounds": ("int", 2),
    },
}


# The blocks of an analysis pipeline (2026-12-01): how a set of questions is analysed. "count" is a whole number from
# 0 to 50, 0 meaning the default the setting names.
ANALYSIS_BLOCKS = {
    "analysis": {
        # Questions checked at once; 0: up to 16 on a STACK-API on this computer, 2 on another (default_workers).
        "questions_at_once": ("count", 0),
        # Variants checked of each question; 0: every one it deploys (about half the time at 5 on HELM).
        "variants": ("count", 0),
        # Batches the analysis reviewer reads at once (the person's subagents, or the app's calls).
        "readers_at_once": ("int", 10),
    },
}
# How an analysis pipeline starts: the person says what to analyse and which of the model's parts to run.
ANALYSIS_START = "analysis_start"


# The blocks that plan a question with the person, before it is built (2026-11-05): ours, the Planner as one
# assistant; and Small steps' Planner, code leading the conversation over the plan's form with small calls
# (agents/small_planner.py, docs/small_steps_planner.md). Same kinds of settings as the build blocks.
PLAN_BLOCKS = {
    "planner": {
        # Similar questions the Planner can ask for, from the plan library (agents/similar_questions.py); 0: none.
        "similar_questions": ("int", 3),
    },
    # Ben Davies's planner, in the chat (agents/ben_pipeline.py).
    "ben_planner": {},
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
    # The assistants' own `hands_to` this pipeline doesn't use, as (from, to) (2026-11-09): in Small steps
    # the Concierge hands a question to Small steps' Planner, not to ours, so its arrow to ours goes.
    dropped_arrows: tuple = ()
    # How the question is planned: a key of PLAN_BLOCKS ("planner", ours, when the file names none), and
    # that block's settings, defaults filled in.
    plan_block: str = "planner"
    plan_settings: dict = field(default_factory=dict)
    # "build": it plans and builds questions; "analysis": it also analyses a set of them (the module docstring),
    # with its `analyze` block's settings.
    kind: str = "build"
    analysis_settings: dict = field(default_factory=dict)
    # This pipeline's own choice for an assistant, {agent: {"model", "effort", "on"}}, each key optional: what it
    # leaves out stays as the person set it (agents/agent_settings.py's LiveSettings puts it over their settings).
    assistants: dict = field(default_factory=dict)
    # Readers of the person's own (2026-12-29), [{"name", "looks_for"}]: each reads every draft that passes, blind like the
    # practice students and beside them (agents/students.py), and what it finds goes to the review.
    readers: tuple = ()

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
        elif kind == "count":
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 50:
                raise PipelineProblem(f"{path}: {name} is a whole number from 0 to 50, not {value!r}")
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


def _assistants(given, agents: tuple, path: str) -> dict:
    """A pipeline file's `assistants`: its own model, effort and switch for some of its agents, checked."""
    if not isinstance(given, dict):
        raise PipelineProblem(f'{path}: assistants is {{"<agent>": {{"model", "effort", "on"}}}}')
    from agents import model_registry
    chosen = {}
    for agent, choice in given.items():
        if agent not in agents or not isinstance(choice, dict) or set(choice) - {"model", "effort", "on"}:
            raise PipelineProblem(f'{path}: assistants names one of its agents, with "model", "effort" or "on"; not {agent!r}: {choice!r}')
        model, effort, on = choice.get("model"), choice.get("effort"), choice.get("on")
        if model is not None and model not in model_registry.selectable_ids():
            raise PipelineProblem(f"{path}: {agent}: this version of the app has no model called {model!r}")
        if effort is not None:
            levels = model_registry.effort_levels(model) if model else ()
            if not isinstance(effort, str) or (levels and effort not in levels):
                raise PipelineProblem(f"{path}: {agent}: {model or 'its model'} has no thinking effort {effort!r}")
        if on is not None and not isinstance(on, bool):
            raise PipelineProblem(f"{path}: {agent}: on is true or false, not {on!r}")
        if on is False and agent not in agent_registry.switchable():
            raise PipelineProblem(f"{path}: {agent_registry.title(agent)} can't be switched off")
        if choice:
            chosen[agent] = {key: value for key, value in choice.items() if value is not None}
    return chosen


OWN_READER = "own_reader"      # the assistant that runs each of them (definitions/agents/own_reader/)
MOST_READERS = 4               # each is one more AI call for every draft, and more to judge in the review


def _readers(given, path: str) -> tuple:
    """A pipeline file's `readers`, checked: a name each, and what it looks for."""
    if not isinstance(given, list) or not all(isinstance(one, dict) and not set(one) - {"name", "looks_for"} for one in given):
        raise PipelineProblem(f'{path}: readers is a list of {{"name", "looks_for"}}')
    if len(given) > MOST_READERS:
        raise PipelineProblem(f"{path}: at most {MOST_READERS} readers of your own")
    readers = []
    for one in given:
        name, looks_for = (" ".join(str(one.get("name") or "").split()), str(one.get("looks_for") or "").strip())
        if not name or not looks_for:
            raise PipelineProblem(f"{path}: a reader needs a name, and what it looks for")
        if len(name) > 60 or len(looks_for) > 4000:
            raise PipelineProblem(f"{path}: a reader's name has at most 60 characters, and what it looks for 4,000")
        if name.casefold() in {r["name"].casefold() for r in readers}:
            raise PipelineProblem(f"{path}: two readers are called {name}")
        readers.append({"name": name, "looks_for": looks_for})
    return tuple(readers)


def readers_at_work() -> tuple:
    """The readers of the pipeline this session works with; none in Lightning, or for a pipeline that can't be read."""
    try:
        name = at_work()
        return get(name).readers if name else ()
    except PipelineProblem:
        return ()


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
    # The house rules this pipeline switches off (issue #66 part A; agents/pipeline_steps.py's HOUSE_RULES).
    from agents.pipeline_steps import steps_off_problem
    problem = steps_off_problem(block, data.get("steps_off", []))
    if problem:
        raise PipelineProblem(f"{path}: {problem}")
    settings["steps_off"] = list(data.get("steps_off", []))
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
    dropped = []
    for arrow in data.get("arrows_without") or []:
        ends = (arrow.get("from"), arrow.get("to")) if isinstance(arrow, dict) else (None, None)
        if not all(end in agents for end in ends):
            raise PipelineProblem(f"{path}: an arrow left out is {{\"from\", \"to\"}} between two of its agents, not {arrow!r}")
        dropped.append(ends)
    readers = _readers(data.get("readers") or [], path)
    if readers and OWN_READER not in agents:
        # Its box is there because the readers are: a file never has to name it.
        agents = [*agents, OWN_READER]
        if "author" in agents:
            extra.append(("author", OWN_READER, "a draft that passes STACK"))
    analysis = _analysis_block(data, path, tuple(agents)) if "analyze" in data else {}
    return Pipeline(
        name=name, title=str(data["title"]), description=str(data.get("description", "")),
        agents=tuple(dict.fromkeys(agents)), block=block, settings=settings,
        ours=ours, path=path, extra_arrows=tuple(extra), dropped_arrows=tuple(dropped),
        plan_block=plan_block, plan_settings=plan_settings,
        kind="analysis" if "analyze" in data else "build", analysis_settings=analysis,
        assistants=_assistants(data.get("assistants") or {}, tuple(agents), path), readers=readers,
    )


def _agents_and_arrows(data: dict, path: str) -> tuple:
    """A pipeline file's assistants (each one registered) and its own arrows among them."""
    known = set(agent_registry.names())
    agents = data["agents"]
    if not isinstance(agents, list) or not agents:
        raise PipelineProblem(f"{path}: agents is a list of assistants")
    missing = [agent for agent in agents if agent not in known]
    if missing:
        raise PipelineProblem(f"{path}: no assistant called {', '.join(map(repr, missing))} (there are: {', '.join(sorted(known))})")
    extra = []
    for arrow in data.get("arrows") or []:
        ends = (arrow.get("from"), arrow.get("to")) if isinstance(arrow, dict) else (None, None)
        if not all(end in agents for end in ends) or not str(arrow.get("what", "")).strip():
            raise PipelineProblem(f"{path}: an arrow is {{\"from\", \"to\", \"what\"}} between two of its agents, not {arrow!r}")
        extra.append((ends[0], ends[1], str(arrow["what"])))
    return agents, extra


def _analysis_block(data: dict, path: str, agents: tuple) -> dict:
    """A pipeline file's `analyze` block: its settings (ANALYSIS_BLOCKS), its assistants checked in `agents`."""
    analyze = data["analyze"]
    block = analyze.get("block") if isinstance(analyze, dict) else None
    if block not in ANALYSIS_BLOCKS:
        raise PipelineProblem(f"{path}: analyze.block is one of {', '.join(ANALYSIS_BLOCKS)}, not {block!r}")
    settings = _settings(block, {k: v for k, v in analyze.items() if k != "block"}, path, ANALYSIS_BLOCKS)
    left_out = sorted(set(block_agents(block)) - set(agents))
    if left_out:
        raise PipelineProblem(f"{path}: the {block!r} block needs {', '.join(map(repr, left_out))} in agents")
    return settings


def analysis_pipeline(name: str = "analysis") -> Pipeline:
    """The analysis pipeline called `name` (ours: "analysis"); PipelineProblem when it isn't one."""
    pipeline = get(name)
    if pipeline.kind != "analysis":
        raise PipelineProblem(f"{name!r} has no analysis; it isn't an analysis pipeline.")
    return pipeline


def arrows(pipeline: Pipeline) -> list:
    """
    Who passes what to whom in this pipeline, (from, to, what): each of its assistants' own
    `hands_to` to another of its assistants (but those its file leaves out, `arrows_without`),
    then the arrows the pipeline adds.
    """
    dropped = set(pipeline.dropped_arrows)
    found = [(agent.name, to, what) for agent in agent_registry.AGENTS if agent.name in pipeline.agents
             for to, what in agent.hands_to if to in pipeline.agents and (agent.name, to) not in dropped]
    return found + [arrow for arrow in pipeline.extra_arrows if arrow[:2] not in {a[:2] for a in found}]


def block_agents(block: str) -> tuple:
    """The assistants a block calls (the planning and review around it are the pipeline's own)."""
    return {"author": ("retriever", "author"),
            "small_steps": ("maxima", "writer", "solver", "diagnostician"),
            "one_form": ("form_filler", "solver"),
            "finest": ("retriever", "author", "examiner", "marking_judge"),
            "planner": ("planner",),
            "small_planner": ("plan_router", "plan_listener", "plan_drafter", "plan_voice"),
            "ben": ("ben_author", "ben_reviewer", "ben_enricher"),
            "ben_planner": ("ben_planner",),
            "analysis": ("bank_organizer", "analysis_reviewer", "group_reviewer", "gaps_reader")}.get(block, ())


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


def load_each() -> tuple:
    """
    Every pipeline that can be read, name -> Pipeline, and the problems of the person's own that can't, one line
    each: one broken file of theirs doesn't hide the others.
    """
    found, problems = load_ours(), []
    mine = my_pipelines_dir()
    for name in sorted(os.listdir(mine)) if os.path.isdir(mine) else ():
        path = os.path.join(mine, name, PIPELINE_FILE)
        if not os.path.isfile(path):
            continue
        try:
            if name in found:
                raise PipelineProblem(f"{path}: {name!r} is the name of one of the app's pipelines; give yours another")
            found[name] = _read(name, path, ours=False)
        except PipelineProblem as problem:
            problems.append(str(problem))
    return found, problems


def folder_of(name: str) -> str:
    """The folder of the pipeline called `name` (ours first), or "" when there is none."""
    for folder in (PIPELINES_DIR, my_pipelines_dir()):
        if name and os.path.isfile(os.path.join(folder, name, PIPELINE_FILE)):
            return os.path.join(folder, name)
    return ""


def load_ours() -> dict:
    """Ours alone, name -> Pipeline: what the app can always show, whatever is in the person's own folder."""
    return _folder(PIPELINES_DIR, ours=True)


def get(name: str) -> Pipeline:
    """
    The pipeline called `name`, read from its own file alone: ours first, then the person's own. Another
    pipeline's broken file is the Pipeline page's to show (load), never a reason this one can't build
    (2026-11-25: a pipeline file whose assistants didn't exist yet failed every build of the bench's run
    on ours).
    """
    for folder, ours in ((PIPELINES_DIR, True), (my_pipelines_dir(), False)):
        path = os.path.join(folder, name, PIPELINE_FILE)
        if name and os.path.isfile(path):
            return _read(name, path, ours)
    there = sorted({entry for folder in (PIPELINES_DIR, my_pipelines_dir()) if os.path.isdir(folder)
                    for entry in os.listdir(folder) if os.path.isfile(os.path.join(folder, entry, PIPELINE_FILE))})
    raise PipelineProblem(f"There's no pipeline called {name!r} (there are: {', '.join(there)}).")


# The pipeline picked on the Assistants page of an app used in a browser (2026-12-28), beside the person's own ones: such
# an app has no settings.env, and its .env is a developer's. A blind tester sent to find Ben Davies's way of working
# found it, described and with no button to use it. The desktop app keeps the choice in settings.env, as before.
IN_USE_FILE = "in_use.txt"


def chosen_name() -> str:
    """The pipeline this session works with: the one picked for the request (agents/modes.py), else the one in use."""
    return picked_pipeline() or in_use_name()


def at_work(mode: Optional[str] = None) -> str:
    """
    The pipeline whose own models and instructions this session's assistants take; "" for none. Lightning is
    nobody's pipeline: the one in use must not make it slower, or tell its Guide something else.
    """
    from agents.modes import LIGHTNING
    from agents.session import current_session
    mode = current_session().way.mode if mode is None else mode
    return "" if mode == LIGHTNING else mode or in_use_name()


def assistants_of(name: str) -> dict:
    """The pipeline's own models, efforts and switches ({} for none, or for one that can't be read: its builds say why)."""
    try:
        return get(name).assistants if name else {}
    except PipelineProblem:
        return {}


def in_use_name() -> str:
    """The pipeline in use, whatever a request picked for itself."""
    try:
        with open(os.path.join(my_pipelines_dir(), IN_USE_FILE), encoding="utf-8") as file:
            picked = file.read().strip()
    except OSError:
        picked = ""
    return picked or (os.environ.get(CHOSEN_ENV) or "").strip() or DEFAULT


def choose(name: str) -> str:
    """Use this one, in a browser: the pipeline kept as the one in use. PipelineProblem when it can't be used here."""
    pipeline = get(name)
    if pipeline.block == "ben":
        # His kit is a public repository of his own, never copied into ours: fetched at its fixed commit the first time.
        from agents.ben_kit import fetch_kit, kit_problem
        problem = kit_problem() and fetch_kit()
        if problem:
            raise PipelineProblem(problem)
    os.makedirs(my_pipelines_dir(), exist_ok=True)
    with open(os.path.join(my_pipelines_dir(), IN_USE_FILE), "w", encoding="utf-8") as file:
        file.write(pipeline.name + "\n")
    return chosen_name()


def chosen() -> Pipeline:
    """The pipeline in use (PIPELINE). An unknown name is an error that names the ones there are."""
    return get(chosen_name())


def build_for(pipeline: Pipeline, new_question: bool) -> str:
    """
    The block that builds this question: the pipeline's own, or its `otherwise`
    for what it can't build. Small steps builds new questions only (a question
    already in the bank goes to the AI author, which keeps what it doesn't change).
    """
    if pipeline.block in ("small_steps", "one_form") and not new_question:
        return pipeline.setting("otherwise")
    return pipeline.block


# --- What the Pipeline page says about each block (2026-11-09) ------------------------------------------
# Michele: "I want to be able to visualize and use small steps in our app ... and visualize the pipeline".
# The boxes and arrows are the assistants; most of a block's work is the code between them, which no box
# shows. So each block says its steps here, in plain words, in order, with its settings filled in
# ({core_rounds}); a flag's step shows only while the flag is on. The page lists them beside the graph,
# with the code tools the pipeline turns on (agents/code_tools.py). Read from the code each block runs:
# agents/retrieved_authoring.py, agents/small_steps.py, agents/planning_session.py, agents/small_planner.py.
# A test checks every block has its words.
BLOCK_WORDS = {
    ANALYSIS_START: {
        "title": "The bank organizer",
        "steps": [
            (None, "You ask the chat to analyse a bank, part of one, a folder or a Moodle export."),
            (None, "The bank organizer groups the questions with you into groups and subgroups (units, quizzes, a course); each group a sequence (in the order a student meets it) or a set; you approve the groups."),
            (None, "You say yes or no to the parts that use your AI: the reading, description files, what is missing."),
        ],
    },
    "analysis": {
        "title": "The analysis",
        "steps": [
            (None, "The check, free: every question as a build checks one, on STACK, in the background; questions at once: {questions_at_once}."),
            (None, "Variants checked of each question: {variants}."),
            (None, "The whole set, by code: near-duplicates, never randomised, no worked solution, marking that only gives a mark."),
            (None, "The analysis reviewer reads each question ({readers_at_once} batches at once); every answer it proposes is graded on STACK."),
            (None, "A group reviewer for each group: a sequence in order (difficulty, what comes before what), a set as a whole; notation, variety, coverage, its goal. Each passes its group's questions to the analysis reviewer and its group to the gaps reader."),
            (None, "The gaps reader suggests what is missing, in the whole set and in each group; code finds a question that already fills each gap."),
            (None, "A report by group in plain words; the fixes and missing questions you choose go to a batch: the Coordinator, then a Planner and an author for each question, planned and built as below."),
        ],
    },
    "planner": {
        "title": "The Planner",
        "steps": [
            (None, "The Planner talks with you, in your words, until you approve a plan; then it locks it."),
            ("similar_questions", "It can look up {similar_questions} similar questions, in your banks and STACK's library, as ideas."),
        ],
    },
    "small_planner": {
        "title": "Small steps' Planner",
        "steps": [
            (None, "Code leads the talk over the plan's form, one question at a time: what the question tests, then its "
                   "parts, then what is still missing, then the whole plan for your yes."),
            (None, "The plan drafter proposes every field nobody decided, a group at a time; code checks its Maxima on the engine."),
            (None, "The plan router says what kind of message you wrote; the plan listener writes your words as the rows "
                   "they change. Your rows win over any proposal."),
            (None, "The plan voice writes the one question to you, in your language; code adds the plan and the similar questions under it."),
            ("proposals", "Similar questions from the plan library ({proposals}) come up at the start and again once the plan is clear."),
        ],
    },
    "ben_planner": {
        "title": "Ben's planner",
        "steps": [
            (None, "Your words are the source material; Ben's planner, with his instructions as they are, writes the "
                   "plan in his kit's format."),
            (None, "You see the plan and answer it or approve it; Build it, or a yes, locks it."),
        ],
    },
    "ben": {
        "title": "Ben's system",
        "steps": [
            (None, "Ben's author writes the question's XML from the plan, reading his style guide, checklist and "
                   "showcase, and runs his checks (api-check, render-sweep, audit-draft) until they pass."),
            (None, "Code runs the same checks again, as his coordinator does; a failure goes back to his author, "
                   "at most {author_rounds} rounds."),
            (None, "Ben's reviewer goes through his checklist, fixes small things itself, and sends the rest back "
                   "(REVISE, at most {review_rounds} times) or approves it."),
            (None, "With Ben's enricher on, it improves the approved question's feedback; a file it breaks is not kept."),
            (None, "No Moodle here: the approved question goes to your review and your bank, and Moodle's import file."),
        ],
    },
    "author": {
        "title": "The AI author",
        "steps": [
            (None, "The documentation the question needs is found first: the docs finder and readers quote it, or, with "
                   "them off, the Reference picker chooses whole sheets."),
            (None, "The AI author writes the whole question: variables, text, answer boxes, grading, feedback and tests."),
            (None, "Code checks the reply and STACK's engine checks the question; a failure goes back to the AI author "
                   "for another round."),
        ],
    },
    "one_form": {
        "title": "One form",
        "steps": [
            (None, "The form filler answers once, on one short form, with what a teacher decides: the values that may be drawn, "
                   "the text, the right answers and how each is checked, the usual mistakes, the worked solution. Forms "
                   "asked at once: {candidates}; the first STACK accepts is kept."),
            (None, "Code does the rest: it computes the form on hundreds of draws in STACK's Maxima, keeps up to {variants} good "
                   "variants, all different, and writes the answer boxes, the marking and the test cases."),
            (None, "The checks of every build, then STACK's own. What is wrong goes back named by its line of the form, and "
                   "only that line is written again (at most {rounds} rounds)."),
            (None, "The blind solver answers two variants from what a student sees; when it never finds the right answer, the "
                   "form filler looks at its own again."),
            (None, "It makes these answer boxes: {input_types}. A question with any other, and a change to a question "
                   "already in the bank, go to {otherwise}."),
        ],
    },
    "finest": {
        "title": "Finest",
        "steps": [
            (None, "The AI author writes the whole question as in Deep, on a stronger model, told what makes a question excellent; STACK checks it."),
            (None, "The exam: the examiner sees what a student sees, never the marking, and writes on {exam_variants} variants "
                   "what students will type, right and wrong, and what each answer deserves. Code types it all."),
            (None, "Where STACK marks otherwise, the marking judge says who is wrong. Only what it upholds is a fault."),
            (None, "The author reads its question as it came out (each answer, its mark, the feedback it met, the worked "
                   "solutions, every variant's values), mends the faults and improves the teaching."),
            ("mend_rounds", "Another exam on other variants, and the first one typed again. What is still unfair goes back, at most {mend_rounds} time(s); the version with the fewest faults is kept."),
            (None, "The exam takes the place of the practice students; the review reads it."),
        ],
    },
    "small_steps": {
        "title": "Small steps, first version",
        "steps": [
            ("variants", "The variants designer first says which draws make a fair exercise; code checks the Maxima "
                         "author's draws against it on 50 variants."),
            (None, "The core: the Maxima author writes the variables, the right answers and the named mistakes; the text "
                   "author writes the question text, showing only those variables. Code and STACK's engine check the two "
                   "together on every variant, round again until they agree (at most {core_rounds} rounds)."),
            (None, "The blind solver answers a variant from what a student sees; if it disagrees, the Maxima author keeps "
                   "or fixes its answer."),
            (None, "The rest: the Maxima author writes how each answer is graded, the text author the feedback and the "
                   "worked solution. Code writes the answer boxes, the PRTs in one shape and the test cases."),
            (None, "The check, at most {check_rounds} rounds: the build's checks and STACK's. A failure goes to the step "
                   "that owns it; when code can't tell whose it is, the diagnostician says."),
            (None, "It makes these answer boxes: {input_types}. A question with any other, and a change to a question "
                   "already in the bank, go to {otherwise}."),
        ],
    },
}


def _words_value(name: str, value) -> str:
    """A setting's value in the page's words: a block by its title, a list joined, a flag as on/off."""
    if name == "otherwise":   # "The AI author" -> "the AI author", said inside a sentence
        title = BLOCK_WORDS.get(value, {}).get("title", value)
        return "the " + title[4:] if title.startswith("The ") else title
    if name == "questions_at_once" and value == 0:
        return "up to 16 on this computer's STACK-API, 2 on another"
    if name == "variants" and value == 0:
        return "all"
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value) or "none"
    return str(value)


# What a setting is called where a person changes it (the Assistants page); one with no words shows its own name.
SETTING_WORDS = {
    "similar_questions": "Similar questions the Planner may look up",
    "format_retries": "Times a reply that can't be read is asked again",
    "proposals": "Similar questions it proposes",
    "examples": "Similar plans shown to the drafter",
    "core_rounds": "Rounds for the variables and answers",
    "check_rounds": "Rounds of checks and repairs",
    "input_types": "Answer boxes it makes",
    "otherwise": "Who builds the others",
    "core_candidates": "Tries of the variables asked at once",
    "grading_candidates": "Tries of the grading asked at once",
    "escalate": "Bigger models a stuck step goes up to",
    "sheet": "Parameters and conditions first, the draws by code",
    "variants": "The variants designer first",
    "author_rounds": "Rounds of the author's checks",
    "review_rounds": "Rounds of the reviewer",
    "questions_at_once": "Questions checked at once (0: as many as STACK takes)",
    "readers_at_once": "Batches read at once",
    "rounds": "Rounds of mending, the first form included",
    "candidates": "Forms asked at once, the first good one kept",
    "exam_variants": "Variants each exam is written on",
    "better_rounds": "Rounds of STACK's checks for each new version",
    "mend_rounds": "Times a fault the exam still finds goes back",
}
# "variants" means a different thing in each block that has it, so its words go by its kind too.
_VARIANTS_WORDS = {"count": "Variants checked of each question (0: all)", "int": "Variants a student may get"}
# Settings for measuring, not for a person's page.
_NOT_SHOWN = {"stop_after_core"}


def settings_to_edit(block: str, settings: dict, blocks: dict) -> list:
    """A block's settings as the page edits them: each with its words, its kind, its value and what it can be."""
    choices = {"types": list(SMALL_STEPS_TYPES),
               "block": [{"name": b, "title": BLOCK_WORDS[b]["title"]} for b in BUILD_BLOCKS if b != block]}
    return [{"name": name, "kind": kind, "value": settings[name], "choices": choices.get(kind, []),
             "label": _VARIANTS_WORDS[kind] if name == "variants" and kind in _VARIANTS_WORDS
             else SETTING_WORDS.get(name, name.replace("_", " ").capitalize())}
            for name, (kind, _) in blocks[block].items() if name in settings and name not in _NOT_SHOWN]


def block_view(block: str, settings: dict) -> dict:
    """What the page shows of one block: its title, its steps with the settings filled in, and the settings."""
    words = BLOCK_WORDS[block]
    filled = {name: _words_value(name, value) for name, value in settings.items() if name not in ("tools", "steps_off")}
    steps = []
    for flag, text in words["steps"]:
        # A step tied to a setting shows while it is on (a flag true, a count above 0).
        if flag is not None and not settings.get(flag):
            continue
        steps.append(text.format(**filled))
    return {"block": block, "title": words["title"], "steps": steps,
            "settings": [{"name": name, "value": value} for name, value in filled.items()]}


def view(pipeline: Pipeline, in_use: str = "") -> dict:
    """
    One pipeline as the Pipeline page draws it: its assistants in its own order and the arrows among
    them, how it plans and how it builds (block_view), and the code tools it turns on.
    """
    from agents import pipeline_steps
    from agents.code_tools import CODE_TOOLS
    return {
        "name": pipeline.name, "title": pipeline.title, "description": pipeline.description,
        "ours": pipeline.ours, "in_use": pipeline.name == in_use, "agents": list(pipeline.agents), "kind": pipeline.kind,
        "arrows": [{"from": start, "to": end, "what": what} for start, end, what in arrows(pipeline)],
        "plan": block_view(pipeline.plan_block, pipeline.plan_settings),
        # An analysis pipeline's road before the planning: the bank organizer, then the analysis (2026-12-01).
        **({"organize": block_view(ANALYSIS_START, {}), "analyze": block_view("analysis", pipeline.analysis_settings)}
           if pipeline.kind == "analysis" else {}),
        "build": block_view(pipeline.block, pipeline.settings),
        "tools": [{"name": tool, "title": CODE_TOOLS[tool].title, "what": CODE_TOOLS[tool].what} for tool in pipeline.tools],
        "assistants": pipeline.assistants,
        "readers": list(pipeline.readers),
        # What a person can change in one of their own (agents/my_pipelines.py).
        **({} if pipeline.ours else {"edit": {
            "plan": settings_to_edit(pipeline.plan_block, pipeline.plan_settings, PLAN_BLOCKS),
            "build": settings_to_edit(pipeline.block, pipeline.settings, BUILD_BLOCKS),
            "analyze": settings_to_edit("analysis", pipeline.analysis_settings, ANALYSIS_BLOCKS) if pipeline.kind == "analysis" else [],
            "tools": [{"name": tool.name, "title": tool.title, "what": tool.what, "on": tool.name in pipeline.tools}
                      for tool in CODE_TOOLS.values() if pipeline.block in tool.blocks],
            "rules": [{"name": name, "title": pipeline_steps.STEPS[name].title, "what": pipeline_steps.STEPS[name].what,
                       "on": name not in pipeline.settings["steps_off"]} for name in pipeline_steps.switchable(pipeline.block)],
        }, "folder": os.path.dirname(pipeline.path)}),
        # The code on the boxes and arrows, and the person's moments (agents/pipeline_steps.py, issue #66).
        "steps": pipeline_steps.view(pipeline),
    }
