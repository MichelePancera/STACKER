"""
The agents' instructions, read from files instead of Python strings.

WHERE THEY LIVE: definitions/agents/<agent>/, one folder per agent, holding
its instructions split into parts, one file per part (issue #13; the split
agreed with Michele 2026-10-15, docs/rule_sorting_draft.md). The Agents page
shows exactly these parts, so the files on disk and the app can't disagree.

HOW A FOLDER BECOMES A PROMPT. Each part is a file named `<n>_<name>.md`:
the number sets the order, the rest is the part's name ("3_teaching_choices.md"
is "Teaching choices"), and the prompt puts that name as the part's heading
("## Teaching choices"). A folder named the same way groups parts under its
name ("5_STACK/1_question_text.md" is "STACK: Question text"). Inside a part,
sub-headings are "###". Nothing here knows which parts exist: the split is
expected to change (Michele, 2026-10-15), and changing it is moving and
renaming files. tools/agent_prompts.py checks such a move lost no line.

YOUR OWN COPY OF A PART (the Agents page, 2026-10-15). Anyone can change any
part for themselves: their copy is kept on their computer (MY_AGENTS_DIR, or
my_agents/ in the project, untracked; in the desktop app, my_agents/ in the
person's data folder), at the same path as the part it replaces, and the
agent reads it instead of the app's. "Back to default" deletes the copy. A
part left blank is switched off: it isn't sent at all. Changing a part for
everyone is a pull request to the project (agents/reporting.py).

A PIPELINE'S OWN TEXT (2026-12-29). A pipeline's folder can hold its own text of
a part, at instructions/<the part's path> (agents/pipelines.py): it is read
instead of the person's copy and the app's while that pipeline is the one at work.

PLACEHOLDERS: a few parts of a prompt are filled in by code when it is built
(the list of banks, the list of cheat-sheets, ...). In the file they are a
name in single braces, e.g. {bank_list}. Only the names the code passes are
filled in; every other brace in the file is left alone. That matters because
STACK's own syntax is full of braces ({@a@}, {#expr#}): the file shows them
exactly as the agent sees them, so nobody editing it has to escape anything.

Read fresh on every call (a few small files), so an edit to a file reaches
the next prompt built without restarting anything.
"""

import os
import re
from dataclasses import dataclass
from typing import Optional

from agents import agent_registry

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFINITIONS_DIR = os.path.join(_PROJECT_ROOT, "definitions")
AGENTS_DIR = agent_registry.AGENTS_DIR
MY_AGENTS_ENV = "MY_AGENTS_DIR"

# What each placeholder is, in plain words, for the person editing a part.
# The code fills these in when it builds the prompt; an edit must keep each one.
# Declared in each agent's agent.json (agents/agent_registry.py).
PLACEHOLDERS = {agent.name: dict(agent.placeholders) for agent in agent_registry.AGENTS}

# A part whose text a program reads too, so an edit is checked before it is kept: (agent, part
# name) -> the check, raising ValueError with what is wrong. By name, not file, so renumbering
# the parts keeps it (tests/test_definitions.py checks each named part exists).
_PART_CHECKS = {
    ("author", "Worked example"): "agents.author_fields:check_worked_example",
}

# "<number>_<name>" for a part's file (with .md) or a folder of parts.
_NUMBERED = re.compile(r"^(\d+)_(.+)$")


@dataclass(frozen=True)
class Part:
    name: str      # as the app shows it and the prompt heads it: "STACK: Question text"
    path: str      # relative to definitions/agents/, with "/": "author/5_STACK/1_question_text.md"
    text: str      # what the agent reads: the person's copy if they have one, else the default
    default: str   # the app's own text
    changed: bool  # the person has their own copy, or the pipeline at work has its own text
    whose: str = "app"  # whose text it is: "app", "yours" or "pipeline"


class PartRefused(ValueError):
    """An edit that can't be kept as it is; the message says why, for the person."""


class PartChanged(Exception):
    """The part changed since the person opened it (an assistant, or another window)."""


def my_agents_dir() -> str:
    """The folder holding this person's own copies of parts (see the module docstring)."""
    return os.environ.get(MY_AGENTS_ENV) or os.path.join(_PROJECT_ROOT, "my_agents")


def agent_names() -> list:
    """Every registered agent (a folder of instructions with its agent.json), by name."""
    return sorted(agent_registry.names())


# A part shown under other words than its file's: "Job" as a tab name puzzled a blind tester (Michele,
# 2026-10-31). The file keeps its name: people's own copies are kept under it.
SHOWN_AS = {"job": "What it does"}


def _readable(raw: str) -> str:
    """'teaching_choices' -> 'Teaching choices'; 'STACK' stays 'STACK'; 'job' -> 'What it does' (SHOWN_AS)."""
    if raw in SHOWN_AS:
        return SHOWN_AS[raw]
    words = raw.replace("_", " ")
    return words[:1].upper() + words[1:]


def _numbered_entries(folder: str) -> list:
    """(number, name, full path, is_folder) for each part file or folder in `folder`, in order."""
    entries = []
    for entry in os.listdir(folder):
        full = os.path.join(folder, entry)
        is_folder = os.path.isdir(full)
        if not is_folder and not entry.endswith(".md"):
            continue  # an editor's stray file, not a part
        stem = entry if is_folder else entry[:-len(".md")]
        match = _NUMBERED.match(stem)
        if not match:
            # Unnumbered, it would have no place in the order: say so rather than drop it.
            raise ValueError(f"{full}: a part's name starts with its number, like 2_teaching_choices.md")
        entries.append((int(match.group(1)), match.group(2), full, is_folder))
    return sorted(entries)


def _read(path: str) -> Optional[str]:
    """A file's text without trailing blank lines, or None when it doesn't exist."""
    # Text mode reads Windows line endings as plain "\n", so a file saved by
    # an editor that writes "\r\n" still gives the same prompt.
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().rstrip()
    except FileNotFoundError:
        return None


def _pipeline_texts(pipeline: Optional[str]) -> str:
    """The folder of a pipeline's own texts; the pipeline at work when `pipeline` is None, "" for none."""
    from agents import pipelines
    folder = pipelines.folder_of(pipelines.at_work() if pipeline is None else pipeline)
    return os.path.join(folder, pipelines.INSTRUCTIONS) if folder else ""


def agent_parts(agent: str, personal: bool = True, pipeline: Optional[str] = None) -> list:
    """
    The parts of `agent`'s instructions, in order (see the module docstring),
    with the person's own copies in place of the defaults, and over them the
    texts of the pipeline at work (or of `pipeline`; "" for none), unless
    `personal` is False.
    """
    root = os.path.join(AGENTS_DIR, agent)
    if not os.path.isdir(root):
        raise FileNotFoundError(f"No instructions for '{agent}': {root} is missing")
    mine = my_agents_dir()
    pipelines_own = _pipeline_texts(pipeline) if personal else ""
    parts = []

    def walk(folder: str, group: str) -> None:
        for _, raw_name, full, is_folder in _numbered_entries(folder):
            name = group + _readable(raw_name)
            if is_folder:
                walk(full, name + ": ")
                continue
            path = os.path.relpath(full, AGENTS_DIR).replace(os.sep, "/")
            default = _read(full) or ""
            own, whose = _read(os.path.join(mine, *path.split("/"))) if personal else None, "yours"
            of_pipeline = _read(os.path.join(pipelines_own, *path.split("/"))) if pipelines_own else None
            if of_pipeline is not None:
                own, whose = of_pipeline, "pipeline"
            parts.append(Part(name, path, default if own is None else own, default, own is not None,
                              "app" if own is None else whose))

    walk(root, "")
    return parts


def assemble(parts: list) -> str:
    """The prompt the parts make: each under its name as a heading, in order; a blank part is left out."""
    return "\n\n".join(f"## {part.name}\n\n{part.text}" for part in parts if part.text.strip()) + "\n"


def agent_prompt(agent: str, personal: bool = True, **values: str) -> str:
    """
    The system prompt of `agent` ("concierge", "planner", "author",
    "retriever"), assembled from its parts (the person's own copies included
    unless `personal` is False), with each placeholder named in `values`
    filled in.

    A placeholder the code passes but no part has is an error, not a silent
    gap: the prompt would otherwise lose the bank list (say) without anyone
    noticing. Saving a copy that drops one is refused (save_my_part), so this
    only fires on a default someone broke.
    """
    text = assemble(agent_parts(agent, personal))
    if not values:
        return text
    missing = [name for name in values if "{" + name + "}" not in text]
    if missing:
        raise ValueError(f"The instructions of '{agent}' have no placeholder for: {', '.join(missing)}")
    # One pass over the text, so a filled-in value that happens to contain
    # "{another_name}" is never filled in a second time.
    pattern = re.compile(r"\{(" + "|".join(re.escape(name) for name in values) + r")\}")
    return pattern.sub(lambda match: values[match.group(1)], text)


def default_part_text(agent: str, name: str) -> str:
    """The app's own text of `agent`'s part called `name` (KeyError when there is none)."""
    for part in agent_parts(agent, personal=False):
        if part.name == name:
            return part.default
    raise KeyError(f"'{agent}' has no part called {name!r}")


def _part(agent: str, path: str, pipeline: str = "") -> Part:
    """`agent`'s part at `path`; only a real part's path reaches the disk, so no path can escape."""
    for part in agent_parts(agent, pipeline=pipeline):
        if part.path == path:
            return part
    raise KeyError(f"'{agent}' has no part {path!r}")


def problem_with(agent: str, parts: list) -> str:
    """Why these parts can't be `agent`'s instructions: something the app fills in is missing ("" when they can)."""
    whole = assemble(parts)
    lost = [name for name in PLACEHOLDERS.get(agent, {}) if "{" + name + "}" not in whole]
    return f"Keep {{{lost[0]}}}: the app puts {PLACEHOLDERS[agent][lost[0]]} there." if lost else ""


def _own_folder(pipeline: str) -> str:
    """Where a changed part is kept: the person's copies, or the texts of a pipeline of their own."""
    if not pipeline:
        return my_agents_dir()
    from agents import pipelines
    if pipelines.get(pipeline).ours:
        raise PartRefused("This pipeline is the app's: make a copy of it, and change the copy.")
    return _pipeline_texts(pipeline)


def save_my_part(agent: str, path: str, text: str, opened_as: Optional[str] = None, pipeline: str = "") -> Part:
    """
    Keep `text` as this person's own copy of `agent`'s part at `path`, or as
    the text of a pipeline of theirs (`pipeline`). The same text as what it
    would read without the copy deletes the copy instead. PartChanged when the
    part no longer reads `opened_as` (changed since the person opened it);
    PartRefused when the edit drops a placeholder the code fills in, or fails
    the part's own check (the worked example must still read as fields).
    """
    folder = _own_folder(pipeline)
    part = _part(agent, path, pipeline)
    if opened_as is not None and part.text != opened_as.rstrip():
        raise PartChanged(f"{part.name} changed since you opened it")
    text = text.replace("\r\n", "\n").rstrip()
    if text == (_part(agent, path).text if pipeline else part.default):
        return reset_my_part(agent, path, pipeline)
    # Every placeholder must survive in the agent's whole prompt: it may move between parts.
    lost = problem_with(agent, [Part(p.name, p.path, text if p.path == path else p.text, p.default, p.changed)
                                for p in agent_parts(agent, pipeline=pipeline)])
    if lost:
        raise PartRefused(lost)
    check = _PART_CHECKS.get((agent, part.name))
    if check and text:
        module, function = check.split(":")
        try:
            getattr(__import__(module, fromlist=[function]), function)(text)
        except ValueError as problem:
            raise PartRefused(f"{part.name} can't be kept as it is: {problem}") from None
    target = os.path.join(folder, *path.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    return _part(agent, path, pipeline)


def reset_my_part(agent: str, path: str, pipeline: str = "") -> Part:
    """Back to the app's own text: delete this person's copy of the part (or their pipeline's text of it), if any."""
    folder = _own_folder(pipeline)
    _part(agent, path)
    try:
        os.remove(os.path.join(folder, *path.split("/")))
    except FileNotFoundError:
        pass
    return _part(agent, path, pipeline)
