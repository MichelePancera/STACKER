"""
An agent changes the person's own copy of an assistant's instructions or of a
reference page, when the person asks for it in the chat (issue #13, step 8 of
the plan of 2026-10-15; Michele: "agents can edit anything").

One tool, edit_instructions, for the Concierge and the Planner (the agents
that talk with the person):
- with an empty `find` it reads the text as the person's agents now read it;
- with `find` and `replace` it changes one span of it, the same tolerant match
  as a report's fix (agents/reporting.py: wrapping doesn't matter, the text
  must be there exactly once), and keeps the result as the person's own copy
  (agents/definitions.py for a part, agents/reference_files.py for a page).

Only what the person asked for in their own words: an assistant's
instructions are never changed from a guess (checked here, not left to the
prompt). Nothing leaves the computer: changing a part for everyone is a pull
request to the project, as the reports do. Each change is an
"instructions_changed" record the chat shows with Undo and a link to it in
Assistants › Instructions (a part) or Assistants › Reference pages (a page).

Since 2026-11-26 (issue #66 part 3) also a list a check knows (agents/check_lists.py: the advice for a forbidden
function, the words of an unfinished text, the form-only answer tests, the other forms of a model answer tried),
read and changed as its JSON text; a change that breaks the list's shape is refused, and Undo works the same way.
And a check's code (agents/my_code.py, part 4), only where the person's code may run (the desktop app): an
assistant's change is a PROPOSAL, which runs only after the person accepts it in the check's panel; Undo drops it.
"""

import re

from agents import check_lists, definitions, my_code, reference_files

# Where the person finds a part or a page in the app (the UI restructure of 2026-10-30: both
# were tabs of the Agents page before). Agent-facing wording: DRAFT for Michele.
PLACE = {"part": "Assistants › Instructions", "page": "Assistants › Reference pages",
         "list": "Assistants, in the panel of the step that uses it",
         "code": "Assistants, in the check's panel"}

EDIT_INSTRUCTIONS = "edit_instructions"
AGENT_TITLES = {"concierge": "Guide", "planner": "Planner", "author": "AI author", "retriever": "Reference picker"}


def edit_instructions_tool() -> dict:
    return {
        "name": EDIT_INSTRUCTIONS,
        "description": "Read or change the person's own copy of an assistant's instructions (a part), of a reference "
                       "page, or of a list a check knows (a list); or propose a change to a check's code (code), "
                       "which runs only once the person accepts it. Changes stay on their computer; empty `find` "
                       "reads the text first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "enum": ["part", "page", "list", "code"]},
                "path": {"type": "string",
                         "description": "part: as in Assistants › Instructions, e.g. planner/3_talk.md or author/5_STACK/4_grading.md. "
                                        "page: below reference/, e.g. stack-docs/cheat-sheets/CAS/Numbers.md. "
                                        "list: its name, one of " + ", ".join(check_lists.LISTS) + " (JSON text). "
                                        "code: the check's step name, e.g. silent_marks (Python)."},
                "find": {"type": "string", "description": "Text now there, to replace. Empty: return the whole text."},
                "replace": {"type": "string", "description": "The new text; empty removes `find`."},
                "asked": {"type": "boolean", "description": "true only if the person asked for this change in their own words."},
            },
            "required": ["target", "path"],
        },
    }


def _spans(text: str, find: str) -> list:
    pattern = re.compile(r"\s+".join(re.escape(word) for word in find.split()))
    return list(pattern.finditer(text))


def _current(target: str, path: str) -> tuple:
    """(the text as the person's agents read it, its label for the chat, the agent for a part or "")."""
    if target == "part":
        agent = path.split("/", 1)[0]
        if agent not in definitions.agent_names():
            raise KeyError(f"No assistant '{agent}'. Paths start with one of: {', '.join(definitions.agent_names())}.")
        part = definitions._part(agent, path)
        return part.text, f"{AGENT_TITLES.get(agent, agent)}: {part.name}", agent
    if target == "code":
        if path not in my_code.code_steps():
            raise KeyError(f"No check '{path}' whose code can be changed. These: {', '.join(my_code.code_steps())}.")
        if not my_code.available():
            raise ValueError("a check's code is changed in the desktop app; here it is a pull request to the project.")
        from agents.pipeline_steps import STEPS
        source = my_code.proposed(path) or my_code.mine(path) or my_code.ours(path)
        return source, f"the code of '{STEPS[path].title}'", ""
    if target == "list":
        if path not in check_lists.LISTS:
            raise KeyError(f"No list '{path}'. The lists: {', '.join(check_lists.LISTS)}.")
        return check_lists.text(path), check_lists.LISTS[path].title, ""
    page = reference_files.page(path)
    if page is None:
        raise KeyError(f"No reference page at '{path}'.")
    return page.text, path.rsplit("/", 1)[-1], ""


def _save(target: str, path: str, agent: str, text: str) -> str:
    """Keep `text` as the person's copy; the text as it now reads."""
    if target == "part":
        return definitions.save_my_part(agent, path, text).text
    if target == "list":
        return check_lists.save_text(path, text)
    if target == "code":
        my_code.propose(path, text)   # a proposal: it runs only once the person accepts it
        return text
    return reference_files.save_my_page(path, text).text


def execute_edit_instructions(tool_input: dict, agent_name: str) -> str:
    """Run edit_instructions for `agent_name`; the answer is plain text for the agent."""
    from agents.progress_log import emit
    target, path = tool_input.get("target"), str(tool_input.get("path") or "").strip()
    find, replace = str(tool_input.get("find") or ""), str(tool_input.get("replace") or "")
    if target not in ("part", "page", "list", "code") or not path:
        return "Error: give `target` (part, page, list or code) and its `path`."
    try:
        before, label, agent = _current(target, path)
    except (KeyError, ValueError) as problem:
        return f"Error: {problem.args[0] if problem.args else problem}"
    if not find.strip():
        return before or "(blank: switched off)"
    if tool_input.get("asked") is not True:
        return ("Refused: an assistant's instructions, the reference pages and the checks' lists change only when "
                "the person asked for it in their own words. Ask them first.")
    spans = _spans(before, find)
    if len(spans) != 1:
        return ("Refused: that text isn't there. Read it first with an empty `find`." if not spans
                else "Refused: that text is there more than once: quote more of it.")
    edited = before[:spans[0].start()] + replace.strip("\n") + before[spans[0].end():]
    try:
        after = _save(target, path, agent, edited)
    except (definitions.PartRefused, reference_files.PageRefused, check_lists.ListRefused, my_code.CodeRefused) as refused:
        return f"Refused: {refused}"
    if target == "code":
        emit(agent_name, "instructions_changed", f"Proposed a change to {label}", target=target, path=path,
             instructions_of=agent, label=label, before=before, after=after)
        return (f"Proposed a change to {label}. It doesn't run until the person reads it and presses Accept in "
                f"{PLACE['code']}. Say so in one line.")
    emit(agent_name, "instructions_changed", f"Changed your copy of {label}", target=target, path=path,
         instructions_of=agent, label=label, before=before, after=after)
    return (f"Saved as the person's own copy of {label}, on this computer; it applies from the next step. "
            f"Say so in one line: they can undo it, or put it back in {PLACE[target]}.")


class UndoRefused(Exception):
    """The text changed since the assistant's change: undoing would lose that later edit."""


def undo_edit(target: str, path: str, before: str, after: str) -> None:
    """Put a part or a page back as it was before one edit_instructions (the chat's Undo)."""
    current, _label, agent = _current(target, path)
    if current != after:
        raise UndoRefused(f"It changed since; open it in {PLACE.get(target, PLACE['part'])}.")
    if target == "code":
        my_code.discard(path)   # an assistant's code change was only a proposal: undoing drops it
        return
    _save(target, path, agent, before)
