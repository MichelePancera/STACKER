"""
The plan editor's routes (issue #6 part B, 2026-10-13; the design and
Michele's answers in PROJECT_LOG.md, "Issue #6 and the plan editor").

THE PLAN IS A FILE OF THE QUESTION: the companion file next to its .xml
(agents/question_bank.py's _description_path_for, through the bank's
layout). On a draft's branch it holds the working plan, which the Planner
writes (save_plan_draft, finalize_plan) and the person edits here; on main
it is the question's description, which the Planner rewrites at merge. Its
boilerplate counts as no plan (agents/question_plan.py's
is_placeholder_plan): the page shows its empty state.

    GET /api/banks/{bank}/plan?path=...&branch=...
        The plan on the draft's branch, or on main (`branch` omitted: the
        question's one open draft when it has exactly one, else main), as
        text and as sections, with `base`: a token of what was read.
    PUT /api/banks/{bank}/plan   {path, branch, base, sections, conversation_id}
        Commits the plan, joined from its sections, on the branch (or, with
        no branch and no draft, on a new draft branch: saving is asking, as
        Save draft in the hand editor). 409 {"detail", "current"} when the
        file changed since `base` (the Planner saved meanwhile): the page
        offers Keep mine / Take the Planner's. Checked again once the
        draft is pulled, so a push from elsewhere is never overwritten.
        A save of the bank's plan while the question has several drafts
        is refused in words (409, no `current`): the person picks the
        draft. A save changing only whitespace commits nothing ("message":
        "Nothing changed.").

WHO HEARS OF A HAND SAVE: the tab's live chat sitting, when it works on the
same branch, gets a "plan_saved" record (agent "user") so its transcript
shows the save. The Planner itself learns of it through its resync before
the person's next message (agents/planning_session.py), never from here.

Nothing here calls a model.
"""

import contextlib
import hashlib
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from agents import question_bank
from agents.human_edit import SaveTarget, open_session_for_save
from agents.plan_library import description_here
from agents.question_banks import resolve_bank
from agents.question_plan import is_placeholder_plan, plan_from_sections, plan_sections
from webapp.server.conversations import current_sitting
from webapp.server.run_host import ENDED_STATES, WAITING_FOR_USER

# What a hand save's commit says (not the hand edit's prefix: the XML doesn't change).
PLAN_COMMIT_MESSAGE = "Plan edited by hand: {path}"
# A save of the bank's plan when the question has several drafts (the page lists them as links).
SEVERAL_DRAFTS = "This question has several drafts: open the plan of the one you mean."
# A save that changed only spaces or blank lines: nothing is committed.
NOTHING_CHANGED = "Nothing changed."


class PlanSection(BaseModel):
    head: str = ""
    body: str = ""


class PlanBody(BaseModel):
    """A hand save of the plan: which question, which draft (None: main, so a new draft), what was read, the sections."""

    path: str
    branch: Optional[str] = None
    base: str = ""
    sections: list[PlanSection]
    # The tab's chat conversation, so its live sitting's transcript shows the save (when it is on this draft).
    conversation_id: Optional[str] = None


def plan_token(text: str) -> str:
    """A version token of a plan's text: the same text gives the same token (surrounding whitespace aside: git drops it)."""
    return hashlib.sha1((text or "").strip().encode("utf-8")).hexdigest()[:16]


def _plan_view(path: str, branch: Optional[str], text: str) -> dict:
    """The plan as the page gets it. Placeholder text is no plan: "" and no sections."""
    text = "" if is_placeholder_plan(text) else text
    return {"path": path, "branch": branch, "plan": text, "sections": plan_sections(text), "base": plan_token(text)}


def plan_routes(guard: Callable, browser_of: Callable) -> APIRouter:
    """`browser_of(request, workspace)`: app.py's _browser, the workspace's bank browser (its lists of questions and drafts)."""
    router = APIRouter()

    def bank_of(bank_name: str):
        try:
            return resolve_bank(bank_name)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(404, f"There is no bank called '{bank_name}'.") from exc

    def drafts_of(browser, bank_name: str, path: str, fresh: bool = False) -> list:
        """The open drafts (branches) changing the question; `fresh`: listed again, not from the browser's memory."""
        try:
            if fresh and hasattr(browser, "forget_open_sessions"):
                browser.forget_open_sessions(bank_name)
            return list(browser.open_session_branches(bank_name).get(path, []))
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the bank's drafts: {exc}") from exc

    def check_question(browser, bank_name: str, path: str) -> list:
        """404 unless `path` is a question of the bank or of one of its open drafts; answers its drafts."""
        drafts = drafts_of(browser, bank_name, path)
        if drafts:
            return drafts
        try:
            known = path in browser.questions(bank_name)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc
        if not known:
            drafts = drafts_of(browser, bank_name, path, fresh=True)  # a draft made since the list was read
            if not drafts:
                raise HTTPException(404, f"There is no question '{path}' in this bank.")
        return drafts

    def check_branch(browser, bank_name: str, path: str, branch: str, drafts: list) -> None:
        """404 unless `branch` is an open draft of this question (looked up again once: it may be new)."""
        if branch not in drafts and branch not in drafts_of(browser, bank_name, path, fresh=True):
            raise HTTPException(404, "That draft isn't open any more. Open the question again to see where it is now.")

    def read_plan(bank, path: str, branch: Optional[str]) -> str:
        """
        The plan file on the branch (or main), "" for none or placeholder: main
        as on GitHub; a branch as this computer has it (its own saves and the
        Planner's are there first), after downloading the bank's other drafts.
        """
        try:
            if branch:
                # A download that crosses another (questions being written into this draft, 2026-12-28) is no
                # reason to show no plan: this computer's copy answers.
                with contextlib.suppress(RuntimeError):
                    question_bank.fetch_bank(bank_root=bank.path)
            return question_bank.read_plan_at(bank.path, bank.layout, path, branch)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the plan: {exc}") from exc

    @router.get("/api/banks/{bank_name}/plan")
    def get_plan(bank_name: str, path: str, request: Request, branch: Optional[str] = None, of_bank: bool = False,
                 allowed=Depends(guard("bank.read", "bank"))):
        """
        The question's plan: on `branch`, or on its one open draft, or on main (`of_bank`: main, drafts or
        not: the question page's description). `drafts`: its open drafts. On main with no description in the
        file, the one this computer holds, if any (agents/plan_library.py's description_here()), with `here`
        saying where it is from; `base` stays the file's, so a save puts it into a draft as any hand save.
        """
        browser = browser_of(request, allowed.workspace)
        drafts = check_question(browser, bank_name, path)
        if branch:
            check_branch(browser, bank_name, path, branch, drafts)
        elif not of_bank:
            branch = drafts[0] if len(drafts) == 1 else None
        bank = bank_of(bank_name)
        view = _plan_view(path, branch, read_plan(bank, path, branch))
        if branch is None and not view["plan"]:
            text, here = description_here(bank_name, path)
            if text:
                return {**_plan_view(path, None, text), "base": view["base"], "here": here, "drafts": drafts}
        return {**view, "here": "", "drafts": drafts}

    @router.put("/api/banks/{bank_name}/plan")
    def put_plan(bank_name: str, body: PlanBody, request: Request, allowed=Depends(guard("bank.write", "bank"))):
        """
        Commit the plan on its draft (or a new draft, from main). 409 with
        the plan as it is now when it changed since `base`, or when an agent
        is working on that draft this very moment (its commits and this one
        would share a folder).
        """
        state = request.app.state
        browser = browser_of(request, allowed.workspace)
        path, branch = body.path, body.branch or None
        plan = plan_from_sections(body.sections)
        if is_placeholder_plan(plan):
            raise HTTPException(422, "The plan is empty: write something in it first.")
        drafts = check_question(browser, bank_name, path)
        if branch:
            check_branch(browser, bank_name, path, branch, drafts)
            _refuse_while_working(state.host, allowed.workspace.id, branch)
        bank = bank_of(bank_name)
        current = read_plan(bank, path, branch)
        if branch is None:
            drafts = drafts_of(browser, bank_name, path, fresh=True)
            if len(drafts) > 1:
                # Which draft's plan to change is the person's call: never a guess (second review of
                # 2026-10-13: every save here used to be refused with the first draft's plan, and
                # Keep mine then wrote over that one).
                raise HTTPException(409, SEVERAL_DRAFTS)
            if drafts:
                # A draft was opened since the page read main's plan: its plan is the one to edit.
                draft = drafts[0]
                return _conflict("This question has a draft now: its plan is the one to edit. "
                                 "Here it is; your changes are still in the boxes.",
                                 _plan_view(path, draft, read_plan(bank, path, draft)))
        if plan_token(current) != body.base:
            return _conflict("The plan changed while you were editing it.", _plan_view(path, branch, current))
        if plan.strip() == current.strip():
            # Only spaces or blank lines changed: nothing to commit. On main this used to make a
            # draft branch with no commit, never pushed, which the page then couldn't open.
            return {**_plan_view(path, branch, current), "planner_sees": False, "message": NOTHING_CHANGED}
        try:
            if branch:
                session = open_session_for_save(SaveTarget(branch_name=branch, current_xml=""), path,
                                                bank_root=bank.path, layout=bank.layout)
                # Checked again now the draft is pulled: the check above may have read a local
                # branch older than a push made from elsewhere, which this save would overwrite.
                pulled = question_bank.read_branch_plan(session, path)
                if plan_token(pulled) != body.base:
                    return _conflict("The plan changed while you were editing it.", _plan_view(path, branch, pulled))
            else:
                main_xml = question_bank.read_question_file_at_commit("origin/main", path, bank_root=bank.path,
                                                                      layout=bank.layout)
                session = open_session_for_save(SaveTarget(branch_name=None, current_xml=main_xml), path,
                                                bank_root=bank.path, layout=bank.layout)
            question_bank.commit_plan(session, path, plan, PLAN_COMMIT_MESSAGE.format(path=path))
        except (RuntimeError, ValueError, OSError) as exc:
            raise HTTPException(502, "The plan couldn't be saved: GitHub didn't take the commit. "
                                     f"Your changes are still in the boxes. ({exc})") from exc
        if branch is None and hasattr(browser, "forget_open_sessions"):
            browser.forget_open_sessions(bank_name)  # a new draft: list the bank's drafts again
        told = _tell_the_chat(state, allowed.workspace.id, body.conversation_id, bank_name, path,
                              session.branch_name, plan)
        return {**_plan_view(path, session.branch_name, plan), "planner_sees": told}

    return router


def _conflict(message: str, current: dict) -> JSONResponse:
    """409 with the plan as it is now, for Keep mine / Take the Planner's."""
    return JSONResponse(status_code=409, content={"detail": message, "current": current})


def _same_path(a: Optional[str], b: Optional[str]) -> bool:
    return (a or "").replace("\\", "/") == (b or "").replace("\\", "/")


def _refuse_while_working(host, workspace_id: str, branch: str) -> None:
    """409 while a sitting of the workspace is working (not waiting for the person) on this draft's branch."""
    for sitting in host.list(workspace_id):
        question = (sitting.get("conversation") or {}).get("question") or {}
        if question.get("branch_name") == branch and sitting["state"] not in ENDED_STATES \
                and sitting["state"] not in (WAITING_FOR_USER, "created"):
            raise HTTPException(409, "The assistant is working on this draft right now. Save again once it "
                                     "waits for you; your changes are still in the boxes.")


def _tell_the_chat(state, workspace_id: str, conversation_id: Optional[str], bank_name: str, path: str,
                   branch: str, plan: str) -> bool:
    """
    Put the save on every live sitting on this draft (its transcript shows "You saved the plan."): the tab's own
    chat, and the Planner of a batch, whose Coordinator reads the plan from there. It used to be the tab's only:
    the Coordinator then told the Planner to keep "the person's hint" and quoted the one they had just replaced
    (blind tester, 2026-12-28). True when the tab's chat is one of them: the Planner sees the plan with the
    person's next message.
    """
    for sitting in state.host.list(workspace_id):
        question = (sitting.get("conversation") or {}).get("question") or {}
        if sitting["state"] in ENDED_STATES or question.get("branch_name") != branch \
                or not _same_path(question.get("relative_path"), path):
            continue
        state.host.sitting(sitting["id"]).run.log(
            "user", "plan_saved", "You saved the plan.", bank_name=bank_name, relative_path=path,
            branch_name=branch, plan=plan, locked=False,
        )
    if not conversation_id:
        return False
    conversation = state.conversations.find(conversation_id)
    if conversation is None or conversation.get("workspace_id") != workspace_id:
        return False
    sitting_id = current_sitting(state.host, conversation)
    if sitting_id is None:
        return False
    question = state.host.state(sitting_id)["conversation"].get("question") or {}
    return question.get("branch_name") == branch and _same_path(question.get("relative_path"), path)
