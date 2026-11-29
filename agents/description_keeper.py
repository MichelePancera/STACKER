"""
The description keeper: after a question changed by hand goes into the bank,
one cheap model call says whether its description should change a little, and
how (Michele, 2026-11-29: "hand edits should also have a quick automated pass
to see if they should slightly change the description or the plan. But only
at the end when a question is merged.").

WHEN IT RUNS. Only at Add to bank, never on a hand save: the editor's Add to
bank (webapp/server/app.py's /edits/add) and a draft's (webapp/server/
requests_routes.py's /drafts/merge). Before the merge, offer_check() decides
whether a check is worth offering: the question was changed by hand (this Add
to bank commits an edit, or the draft's branch carries a hand edit's commit,
HUMAN_EDIT_COMMIT_PREFIX; the web app's saves write no log entry, so the
commit subject is the one mark always there), and it has a description. It
answers {"path", "before"}: the question and main's commit before the merge.
The page then asks for the check in a second request (webapp/server/
description_routes.py), so Add to bank is not slowed by a model call, and the
check needs nothing kept on the server.

WHAT IT COMPARES. What changed in the question (main's XML before the merge
against main's XML now, as a diff of the fields views: agents/human_edit.py's
describe_branch_change) with the question's description on main now. Skipped,
with no call: no description, a question new to the bank (no "before" to
compare), or no change.

WHAT IT PROPOSES. The house's half rule (Michele, 2026-11-28, as the
Planner's save_plan_draft): `edits` (old_string/new_string, all applied or
none, by agents/planner.py's edited_plan) when less than about half changes,
else the whole description. Or nothing to change. The proposal is only SHOWN
(a small before/after, with Apply and Leave it); Apply commits the new
description to the bank's main in one commit (commit_description). Nothing
changes otherwise.

THE MODEL. Its own agent, definitions/agents/description_keeper/ (DRAFT for
Michele, co-authored prompts), built by name through the backend router, so
its model and effort are set as every other agent's and every call is priced
and journalled there (agents/backend_router.py). Haiku 5.5 by default (Grok
4.20 non-reasoning with only an xAI key), as the other small agents.
"""

import difflib
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents import question_bank
from agents.human_edit import HUMAN_EDIT_COMMIT_PREFIX, describe_branch_change

AGENT = "description_keeper"
TOOL = "propose_description_change"

# The longest change the call is shown: a question rewritten from top to bottom is still one cheap call.
CHANGE_CAP = 15_000

# The words the model reads besides its 1_job.md (agent-facing: DRAFT for Michele, 2026-11-29).
PROPOSE_TOOL = {
    "name": TOOL,
    "description": "Your answer: nothing to change, or the changes to the description.",
    "input_schema": {
        "type": "object",
        "properties": {
            "nothing_to_change": {"type": "boolean", "description": "True when the description still fits the question."},
            "edits": {"type": "array", "description": (
                "Changes to the description, applied in order: each replaces old_string, copied exactly and found "
                "once, with new_string. Instead of `description`."),
                "items": {"type": "object", "properties": {"old_string": {"type": "string"},
                                                           "new_string": {"type": "string"}},
                          "required": ["old_string", "new_string"]}},
            "description": {"type": "string", "description": "The whole new description, instead of `edits`."},
            "why": {"type": "string", "description": "One short sentence for the teacher."},
        },
        "required": ["why"],
    },
}
MESSAGE = "THE DESCRIPTION:\n{description}\n\nWHAT THE TEACHER'S EDIT CHANGED IN THE QUESTION:\n{change}"

# A commit main gets on Apply.
COMMIT_MESSAGE = "Description kept in step with a hand edit: {path}"

_COMMIT = re.compile(r"^[0-9a-f]{7,40}$")


class NoKey(Exception):
    """No AI key for the keeper's model: the check is skipped, and the page says so."""


class DescriptionChanged(Exception):
    """The description on main is no longer the one the proposal was made from: nothing applied."""


@dataclass
class Proposal:
    """
    What the check found. `state`: "change" (with the new `description` and
    its `changes`, [{"before", "after"}], the small before/after the page
    shows), "fine" (nothing to change) or "unclear" (the model's answer
    couldn't be used: `problem` says why). `why`: the model's one sentence.
    """
    state: str
    why: str = ""
    description: str = ""
    changes: list = field(default_factory=list)
    problem: str = ""


# --- Before the merge: is a check worth offering? ------------------------------------------------


def hand_changed(bank_root: str, branch: str, relative_path: Optional[str] = None) -> bool:
    """
    Whether the draft `branch` carries a hand edit (of `relative_path`, when
    given): a commit on it, not on main, whose subject is the hand edit's,
    HUMAN_EDIT_COMMIT_PREFIX and the question's path (agents/human_edit.py's
    commit_human_edit, the web app's saves and the dev UI's alike).
    """
    for ref in (f"origin/{branch}", branch):
        try:
            subjects = question_bank._run(["git", "log", "--format=%s", f"origin/main..{ref}"], cwd=bank_root)
        except RuntimeError:
            continue  # no such ref here: the other one
        marked = [line[len(HUMAN_EDIT_COMMIT_PREFIX):].strip() for line in subjects.splitlines()
                  if line.startswith(HUMAN_EDIT_COMMIT_PREFIX)]
        return any(relative_path is None or path == relative_path for path in marked)
    return False


def main_commit(bank_root: str) -> str:
    """The commit the bank's main is at on GitHub now (fetched first)."""
    question_bank._run(["git", "fetch", "origin", "main"], cwd=bank_root)
    return question_bank._run(["git", "rev-parse", "origin/main"], cwd=bank_root).strip()


def offer_check(bank_root: str, layout: str, relative_path: str, branch: Optional[str], by_hand: bool) -> Optional[dict]:
    """
    {"path", "before"} for the page to ask a check with once this Add to
    bank is done, or None when there is nothing to check: not changed by
    hand (`by_hand`: this Add to bank commits an edit; else the draft
    `branch` is looked at), or no description (the file main will hold once
    the draft is in: the branch's, else main's). Called BEFORE the merge
    (the branch is deleted after it). Never raises: a check that can't be
    offered must never stop Add to bank.
    """
    try:
        if not by_hand and not (branch and hand_changed(bank_root, branch, relative_path)):
            return None
        if not question_bank.read_plan_at(bank_root, layout, relative_path, branch).strip():
            return None
        return {"path": relative_path, "before": main_commit(bank_root)}
    except (RuntimeError, ValueError, OSError):
        return None


# --- After the merge: the check ------------------------------------------------------------------


def question_change(before_xml: str, after_xml: str) -> str:
    """What changed in the question, as the fields views' diff (raw XML when a view can't be drawn); capped."""
    change = describe_branch_change(before_xml, after_xml)
    return change if len(change) <= CHANGE_CAP else change[:CHANGE_CAP] + "\n… (the rest of the change left out)"


def ask_model(description: str, change: str, backend=None) -> Optional[dict]:
    """
    The one call: the keeper's answer (the tool's input: nothing_to_change,
    edits or description, why), or None when it answered in plain words
    instead. NoKey, before anything is billed, when its model has no key.
    """
    from agents.agent_settings import live_settings
    from agents.api_keys import missing_key_message
    from agents.definitions import agent_prompt

    if backend is None:
        missing = missing_key_message(live_settings().get(AGENT).model)
        if missing:
            raise NoKey(missing)
        from agents.backend_router import build_backend
        backend = build_backend(agent_name=AGENT)
    got = {}

    def execute(name: str, tool_input: dict) -> str:
        if name == TOOL:
            got["reply"] = tool_input or {}
            return "Recorded."
        return f"Error: unknown tool '{name}'."

    backend.generate(system_prompt=agent_prompt(AGENT), user_message=MESSAGE.format(description=description, change=change),
                     agent_label=AGENT, tools=[PROPOSE_TOOL], tool_executor=execute, terminal_tools={TOOL},
                     max_tool_rounds=1, strip_code_fence=False)
    return got.get("reply")


def changes_between(before: str, after: str) -> list:
    """The small before/after the page shows: each stretch of lines that differs, [{"before", "after"}]."""
    old, new = before.strip().splitlines(), after.strip().splitlines()
    found = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        before_lines, after_lines = "\n".join(old[i1:i2]).strip(), "\n".join(new[j1:j2]).strip()
        if tag != "equal" and (before_lines or after_lines):  # blank lines alone are no change to show
            found.append({"before": before_lines, "after": after_lines})
    return found


def proposal_from(description: str, reply: Optional[dict]) -> Proposal:
    """The model's answer as a Proposal: its edits applied (all or none), or its whole description; nothing applied here."""
    from agents.planner import edited_plan

    if reply is None:
        return Proposal("unclear", problem="The check answered without a proposal.")
    why = str(reply.get("why") or "").strip()
    edits, whole = reply.get("edits") or [], str(reply.get("description") or "")
    if edits:
        new, why_not = edited_plan(description, edits if isinstance(edits, list) else [])
        if why_not:
            return Proposal("unclear", why=why, problem="Its changes didn't fit the description as it is.")
    elif whole.strip():
        new = whole.strip()
    else:
        return Proposal("fine", why=why)
    if new.strip() == description.strip():
        return Proposal("fine", why=why)
    return Proposal("change", why=why, description=new, changes=changes_between(description, new))


def check(bank_root: str, layout: str, relative_path: str, before: str, ask: Callable) -> dict:
    """
    The check the page asks for after Add to bank: {"state": ...}, one of
    "no_description", "new_question", "no_change" (no call made), or the
    Proposal's state with its fields. `ask(description, change)`: the model
    call (ask_model, or a stand-in); its NoKey and errors reach the caller.
    `description_read`: the text the proposal was made from, for Apply's check.
    """
    if not _COMMIT.match(before or ""):
        raise ValueError("That isn't a commit of the bank.")
    description = question_bank.read_plan_at(bank_root, layout, relative_path, None)  # main, fetched
    if not description.strip():
        return {"state": "no_description"}
    after_xml = question_bank.read_question_file_at_commit("origin/main", relative_path, bank_root=bank_root, layout=layout)
    try:
        before_xml = question_bank.read_question_file_at_commit(before, relative_path, bank_root=bank_root, layout=layout)
    except ValueError:
        before_xml = ""
    if not before_xml.strip():
        return {"state": "new_question"}
    if before_xml.strip() == after_xml.strip():
        return {"state": "no_change"}
    proposal = proposal_from(description, ask(description, question_change(before_xml, after_xml)))
    return {"state": proposal.state, "why": proposal.why, "description": proposal.description,
            "changes": proposal.changes, "problem": proposal.problem, "description_read": description}


# --- Apply: one commit on main ----------------------------------------------------------------------


def commit_description(bank_root: str, layout: str, relative_path: str, text: str, expected: str) -> None:
    """
    Write `text` as the question's description on main, in one commit pushed
    as the person (the hand review mark's way, agents/app_service.py), in a
    scratch clone of the bank. DescriptionChanged, with nothing written, when
    the description there is no longer `expected` (the text the proposal was
    made from). The path is the layout's (native or gitsync).
    """
    root_folder = question_bank._layout_for(layout).root_folder
    repo_path = f"{root_folder}/{question_bank._validate_relative_path(question_bank._description_path_for(relative_path), layout=layout)}"
    scratch = question_bank._scratch_clone(bank_root)
    try:
        question_bank._commit_as_the_person(scratch)
        full_path = question_bank._safe_repo_filesystem_path(repo_path, scratch)
        on_main = ""
        if os.path.isfile(question_bank._long_path(full_path)):
            with open(question_bank._long_path(full_path), encoding="utf-8") as f:
                on_main = f.read()
        if on_main.strip() != expected.strip():
            raise DescriptionChanged("The description changed since it was checked.")
        with open(question_bank._long_path(full_path), "w", encoding="utf-8") as f:
            f.write(text.rstrip() + "\n")
        question_bank._run(["git", "add", "--", repo_path], cwd=scratch)
        question_bank._run(["git", "commit", "-m", COMMIT_MESSAGE.format(path=relative_path)], cwd=scratch)
        question_bank._run(["git", "push", "origin", "main"], cwd=scratch)
    finally:
        question_bank._cleanup_scratch_clone(scratch)
    question_bank._run(["git", "fetch", "origin", "main"], cwd=bank_root)  # so the page reads it at once
