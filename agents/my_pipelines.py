"""
A person's own pipelines: copy one, change it, save it as one file, bring one in (Michele, 2026-12-29: "make the
pipelines as editable as possible (creating new ones) and saveable").

One road: every pipeline of a person's starts as a copy of one that works, so there is never a half-made one to
finish. A copy is a folder (agents/pipelines.py says what is in it), and everything the Assistants page changes ends
up in that folder: the assistants' models and switches, their instructions, the settings of how it plans and builds,
the code tools and the house rules. So the folder can be a repository of its own one day.

THE FILE. Saved, a pipeline is one JSON file, with its instructions inside:

    {"stacker_pipeline": 1, "pipeline": {pipeline.json}, "instructions": {"planner/3_plan.md": "..."}}

It holds words and choices, never code: a pipeline brought in from somebody else can only wire what this app has
(docs/webapp_plan.md §5.2).

Every change is read back as a build would read it (agents/pipelines.py's _read) before it is kept, so what the page
saved always runs.
"""

import json
import os
import re
import shutil
import tempfile

from agents import agent_registry, definitions, pipelines
from agents.pipelines import INSTRUCTIONS, PIPELINE_FILE, PipelineProblem

FILE_KIND = "stacker_pipeline"
FILE_VERSION = 1
MOST_CHARACTERS = 2_000_000   # a brought-in file; all our instructions together are about 200,000
MOST_IN_A_TITLE = 60

# The parts of a pipeline file a change may touch: a block's settings by name, or a whole value.
_BLOCKS = ("plan", "build", "analyze")
_WHOLE = ("tools", "steps_off", "readers")


def _raw(name: str) -> dict:
    with open(os.path.join(pipelines.folder_of(name), PIPELINE_FILE), encoding="utf-8") as file:
        return json.load(file)


def _mine(name: str) -> str:
    """The folder of a pipeline of the person's own; PipelineProblem for one of ours or one that isn't there."""
    folder = pipelines.folder_of(name)
    if not folder:
        raise PipelineProblem(f"There's no pipeline called {name!r}.")
    if os.path.dirname(folder) == pipelines.PIPELINES_DIR:
        raise PipelineProblem("This pipeline is the app's: make a copy of it, and change the copy.")
    return folder


def _titles() -> set:
    return {pipeline.title.casefold() for pipeline in pipelines.load_each()[0].values()}


def _free_title(wanted: str) -> str:
    """`wanted`, or with a number after it when a pipeline is already called that."""
    wanted, taken = " ".join(wanted.split())[:MOST_IN_A_TITLE], _titles()
    title, number = wanted, 2
    while title.casefold() in taken:
        title, number = f"{wanted} {number}", number + 1
    return title


def _free_folder(title: str) -> str:
    """A folder name made from the title that no pipeline has, and that isn't a way of working's (agents/modes.py)."""
    stem = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:40] or "pipeline"
    name, number = stem, 2
    while name == "lightning" or pipelines.folder_of(name) or os.path.exists(os.path.join(pipelines.my_pipelines_dir(), name)):
        name, number = f"{stem}_{number}", number + 1
    return name


def _texts(folder: str) -> dict:
    """A pipeline folder's own instructions, {"planner/3_plan.md": text}."""
    found, root = {}, os.path.join(folder, INSTRUCTIONS)
    for at, _, files in os.walk(root):
        for file in files:
            if file.endswith(".md"):
                path = os.path.join(at, file)
                with open(path, encoding="utf-8") as text:
                    found[os.path.relpath(path, root).replace(os.sep, "/")] = text.read()
    return dict(sorted(found.items()))


def _keep(name: str, data: dict, texts: dict = None) -> "pipelines.Pipeline":
    """
    Write a pipeline of the person's own, whole or not at all: made beside the others, read back as a build reads
    it, then put in place. `texts` None keeps the instructions it has.
    """
    mine = pipelines.my_pipelines_dir()
    os.makedirs(mine, exist_ok=True)
    # Not a pipeline while it is being made: its folder's name starts with a dot and its file has another name.
    making = tempfile.mkdtemp(prefix=".making-", dir=mine)
    try:
        path = os.path.join(making, "new.json")
        with open(path, "w", encoding="utf-8", newline="\n") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
        try:
            pipelines._read(name, path, ours=False)
        except PipelineProblem as problem:
            # The person didn't write the file: they need what is wrong, not the path of a temporary one.
            raise PipelineProblem(str(problem).replace(f"{path}: ", "")) from None
        folder = os.path.join(mine, name)
        if texts is not None:
            for part, text in texts.items():
                target = os.path.join(folder, INSTRUCTIONS, *part.split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "w", encoding="utf-8", newline="\n") as file:
                    file.write(text)
        os.makedirs(folder, exist_ok=True)
        os.replace(path, os.path.join(folder, PIPELINE_FILE))
    finally:
        shutil.rmtree(making, ignore_errors=True)
    return pipelines.get(name)


def copy(name: str, title: str = "") -> "pipelines.Pipeline":
    """A copy of any pipeline, to change: the person's own, with the instructions and choices the first one has."""
    source = pipelines.get(name)
    data = _raw(name)
    data["title"] = _free_title(title or f"My {source.title}")
    # Which of ours it started from, so the app can say so (and one day show what changed since).
    data["based_on"] = data.get("based_on") or name
    return _keep(_free_folder(data["title"]), data, _texts(pipelines.folder_of(name)))


def change(name: str, changes: dict) -> "pipelines.Pipeline":
    """
    Change some of a pipeline of the person's own: title, description, a block's settings ({"build": {"core_rounds":
    4}}), tools, steps_off and readers (the whole list), assistants ({"planner": {"model": ..., "effort": ..., "on": ...}}; a
    None puts that choice back to the person's own). PipelineProblem, nothing written, when it couldn't run.
    """
    _mine(name)
    data = _raw(name)
    unknown = set(changes) - {"title", "description", "assistants", *_BLOCKS, *_WHOLE}
    if unknown:
        raise PipelineProblem(f"This can't be changed here: {', '.join(sorted(unknown))}.")
    if "title" in changes:
        title = " ".join(str(changes["title"]).split())[:MOST_IN_A_TITLE]
        if not title:
            raise PipelineProblem("Give it a name.")
        if title.casefold() != str(data["title"]).casefold() and title.casefold() in _titles():
            raise PipelineProblem(f"There is already a pipeline called {title}.")
        data["title"] = title
    if "description" in changes:
        data["description"] = str(changes["description"]).strip()[:1000]
    for block in _BLOCKS:
        given = dict(changes.get(block) or {})
        if given:
            if "block" in given:
                raise PipelineProblem("To plan or build another way, copy the pipeline that does.")
            data[block] = {**(data.get(block) or {"block": "planner"}), **given}
    for key in _WHOLE:
        if key in changes:
            data[key] = changes[key]
    if "assistants" in changes:
        chosen = {agent: dict(choice) for agent, choice in (data.get("assistants") or {}).items()}
        for agent, choice in dict(changes["assistants"]).items():
            now = {**chosen.get(agent, {}), **dict(choice or {})}
            # Another model may not have the effort chosen for the last one: then its own default.
            if "model" in (choice or {}) and "effort" not in choice:
                now.pop("effort", None)
            chosen[agent] = {key: value for key, value in now.items() if value is not None}
        data["assistants"] = {agent: choice for agent, choice in chosen.items() if choice}
    if "readers" in changes and not changes["readers"]:  # the last one gone: so is its box, and the choices made in it
        (data.get("assistants") or {}).pop(pipelines.OWN_READER, None)
    return _keep(name, data)


def remove(name: str) -> None:
    """Delete a pipeline of the person's own; refused while it is the one in use."""
    folder = _mine(name)
    if pipelines.in_use_name() == name:
        raise PipelineProblem("This pipeline is in use: use another one first.")
    shutil.rmtree(folder)


def to_file(name: str) -> str:
    """A pipeline as one file's text, to keep or give to somebody (the module docstring has its shape)."""
    pipelines.get(name)
    return json.dumps({FILE_KIND: FILE_VERSION, "pipeline": _raw(name), "instructions": _texts(pipelines.folder_of(name))},
                      ensure_ascii=False, indent=2) + "\n"


def bring_in(text: str) -> tuple:
    """
    A pipeline saved as a file, kept as one of the person's own; nothing uses it until they choose it. Answers it and
    what was left out, in words: instructions for a part this version of the app doesn't have.
    """
    if len(text) > MOST_CHARACTERS:
        raise PipelineProblem("This file is too big to be a pipeline.")
    try:
        given = json.loads(text)
    except ValueError:
        given = None
    if not isinstance(given, dict) or not isinstance(given.get("pipeline"), dict) or FILE_KIND not in given:
        raise PipelineProblem("This isn't a pipeline saved from STACKER.")
    if given[FILE_KIND] != FILE_VERSION:
        raise PipelineProblem("This pipeline was saved by a newer version of STACKER: update the app, then bring it in.")
    data, texts = dict(given["pipeline"]), given.get("instructions") or {}
    if not isinstance(texts, dict) or not all(isinstance(one, str) for one in texts.values()):
        raise PipelineProblem("The instructions in this file can't be read.")
    there = {part.path: agent for agent in agent_registry.names() for part in definitions.agent_parts(agent, personal=False)}
    kept = {path: words for path, words in texts.items() if path in there}
    for agent in {there[path] for path in kept}:
        parts = [definitions.Part(p.name, p.path, kept.get(p.path, p.default), p.default, False)
                 for p in definitions.agent_parts(agent, personal=False)]
        problem = definitions.problem_with(agent, parts)
        if problem:
            raise PipelineProblem(f"{agent_registry.title(agent)}'s instructions: {problem}")
    data["title"] = _free_title(str(data.get("title") or "A pipeline"))
    pipeline = _keep(_free_folder(data["title"]), data, kept)
    out = len(texts) - len(kept)
    return pipeline, (f"{out} of its instructions {'are' if out > 1 else 'is'} for a part this version of the app doesn't have, "
                      f"and {'were' if out > 1 else 'was'} left out.") if out else ""
