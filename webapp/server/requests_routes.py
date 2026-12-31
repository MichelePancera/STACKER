"""
Requests and drafts, the routes (issue #5, 2026-10-12): the bank's GitHub
issues and open pull requests, read and acted on by hand from the web app.
The work is agents/bank_requests.py's; this file says who may ask, and puts
GitHub's failures in plain words.

Reading costs one GitHub call per list. Every write is a button the person
pressed (standing rule, 2026-09-29: nothing is created unasked).

A Planner starts on a draft in ONE way (start_planner_on_draft below), from
an issue's Start working on this (/requests/{n}/plan, the issue read first)
or from a draft's Carry on with the AI (/drafts/continue, a fixed first
line): the UI restructure, 2026-10-30, docs/ui_restructure.md §8.4.
"""

import sys
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import bank_requests, new_question, own_tests, question_bank, several_now, work
from agents import batch as batches
from agents.question_banks import resolve_bank
from agents.tests_tried import passing
from webapp.server.conversations import check_room_for_new_sitting, joined_by, joining_conversation
from webapp.server.description_routes import description_checks
from webapp.server.run_host import WAITING_FOR_USER, assistants_on

# The first message a Planner hears on Carry on with the AI, when no issue says what's wanted
# (agent-facing words: DRAFT for Michele, the UI restructure of 2026-10-30).
CARRY_ON_LINE = "Carry on with this draft: {name}."
# The states in which a sitting is over (webapp/server/run_host.py's ENDED_STATES).
_ENDED = ("finished", "stopped", "crashed")


class NewRequestBody(BaseModel):
    title: str
    body: str = ""
    parent: Optional[int] = None
    assignees: list = []  # who it is for (issue #39): GitHub logins; none is fine


class CommentBody(BaseModel):
    body: str


class RequestChangeBody(BaseModel):
    """Any of: a new title or text, open or closed (with why), people added or removed ("@me" is you)."""

    title: Optional[str] = None
    body: Optional[str] = None
    state: Optional[str] = None            # "open" or "closed"
    reason: str = "completed"              # when closing: "completed" or "not planned"
    add_assignees: list[str] = []
    remove_assignees: list[str] = []


class StartWorkingBody(BaseModel):
    """Start working on a request: on a new question (its category and name) or on one already in the bank (its path)."""

    mode: str                              # "NEW" or "EDIT"
    path: str = ""                         # EDIT: the question's path
    category: str = ""                     # NEW: where it goes
    name: str = ""                         # NEW: what it's called (the file name comes from it)
    closes: bool = False                   # this draft finishes the request when added to the bank
    # With the AI author: the chat's conversation the sitting will join (/plan), checked HERE,
    # before the draft is made, so a busy chat refuses before anything is written on GitHub.
    conversation_id: Optional[str] = None


class PlanDraftBody(BaseModel):
    """
    Plan a request's draft with the AI author: the draft's branch and the
    question on it. `conversation_id`: the chat panel's conversation the
    sitting joins, when the page names one (issue #6).
    """

    branch: str
    path: str
    conversation_id: Optional[str] = None


class ContinueDraftBody(BaseModel):
    """
    Carry on with the AI on a draft (2026-10-30): the draft's branch, the
    question on it, and the chat panel's conversation the sitting joins, when
    the page names one.
    """

    branch: str
    path: str
    conversation_id: Optional[str] = None


class DraftAssignBody(BaseModel):
    branch: str
    add: list[str] = []
    remove: list[str] = []


class DraftDiscardBody(BaseModel):
    branch: str
    path: str = ""  # one new question of a draft that holds several: only that one is left out (agents/several_now.py)


class DraftMergeBody(BaseModel):
    branch: str
    # Add anyway: added although its own tests were listed as failing (agents/own_tests.py).
    anyway: bool = False


def _github_problem(exc: Exception) -> HTTPException:
    """A failed GitHub call in words: the person can act on it, and nothing half-done is hidden."""
    if isinstance(exc, ValueError):
        return HTTPException(422, str(exc))
    return HTTPException(502, f"GitHub didn't answer or refused, so nothing changed. Check your connection "
                              f"and that you can work on this bank, then try again. ({exc})")


def requests_routes(guard: Callable, browser_for: Callable, new_question_path: Callable,
                    check_question: Callable) -> APIRouter:
    """
    `browser_for(request, workspace)`: the workspace's BankBrowser (which
    knows each draft's questions); `new_question_path(request, workspace,
    bank, category, name)`: where a new question goes (app.py's);
    `check_question(xml)`: one STACK check, in app.py's _check shape.
    """
    router = APIRouter()
    logins: dict = {}  # bank -> the person's GitHub login, asked once per server

    def me(bank) -> str:
        if bank.name not in logins:
            try:
                logins[bank.name] = bank_requests.who_am_i(bank)
            except RuntimeError:
                return ""  # not known right now: the page just can't say "you"
        return logins[bank.name]

    def drafts_of(request: Request, workspace, bank) -> list:
        by_question = browser_for(request, workspace).open_session_branches(bank.name)
        by_branch: dict = {}
        for path, branches in by_question.items():
            for branch in branches:
                by_branch.setdefault(branch, []).append(path)
        return bank_requests.list_drafts(bank, by_branch)

    def read(fn):
        try:
            return fn()
        except (RuntimeError, ValueError) as exc:
            raise _github_problem(exc) from exc

    # --- reading ---

    @router.get("/api/banks/{bank_name}/requests")
    def list_requests(bank_name: str, request: Request, state: str = "open",
                      allowed=Depends(guard("bank.read", "bank"))):
        """The bank's requests, open or closed, each with who is on it, its sub-requests' progress and its drafts."""
        bank = resolve_bank(bank_name)
        return read(lambda: {"requests": bank_requests.list_requests(bank, drafts_of(request, allowed.workspace, bank),
                                                                      state),
                             "me": me(bank)})

    @router.get("/api/banks/{bank_name}/requests/{number}")
    def one_request(bank_name: str, number: int, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        """One request in full: its text, sub-requests, comments, drafts."""
        bank = resolve_bank(bank_name)
        return read(lambda: {**bank_requests.read_request(bank, number, drafts_of(request, allowed.workspace, bank)),
                             "me": me(bank)})

    @router.get("/api/banks/{bank_name}/drafts")
    def list_drafts(bank_name: str, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        """Every open draft: its questions, who is on it, since when, and the requests it is for."""
        bank = resolve_bank(bank_name)
        return read(lambda: {"drafts": drafts_of(request, allowed.workspace, bank), "me": me(bank)})

    @router.get("/api/banks/{bank_name}/drafts/at-work")
    def draft_at_work(bank_name: str, branch: str, request: Request, but: str = "",
                      allowed=Depends(guard("bank.read", "bank"))):
        """
        The conversation on the draft `branch`, for the editor (issue #63): its sitting (the
        newest; None when there is none) and whether one is working now (a build round, a Planner
        turn, stopping) rather than waiting for you. While one works the editor can't save; while
        one is on it at all, it can't add (run_host.hand_edit_refused, which the save and add
        routes refuse with). `but`: the editor's own sitting. Read from the sittings in memory, no
        git or GitHub call, so the editor asks every few seconds.
        """
        on = assistants_on(request.app.state.host.list(allowed.workspace.id), branch, but)
        return {"sitting": on[0]["id"] if on else None,
                "working": any(s["state"] != WAITING_FOR_USER for s in on)}

    @router.get("/api/banks/{bank_name}/people")
    def people(bank_name: str, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        """Who a request can be assigned to, and which of them is you."""
        bank = resolve_bank(bank_name)
        return read(lambda: {"people": bank_requests.assignable_people(bank), "me": me(bank)})

    @router.get("/api/banks/{bank_name}/question-requests")
    def question_requests(bank_name: str, path: str, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        """The requests a question belongs to, with their titles: what its page links back to."""
        bank = resolve_bank(bank_name)

        def found():
            drafts = drafts_of(request, allowed.workspace, bank)
            numbers = bank_requests.question_requests(bank, path, drafts)
            listed = []
            for number in numbers:
                try:
                    r = bank_requests.read_request(bank, number, drafts)
                except RuntimeError:
                    continue  # deleted, or another repo's: nothing to link to
                listed.append({"number": number, "title": r["title"], "state": r["state"], "url": r["url"]})
            mine = [d for d in drafts if path in d["questions"]]
            return {"requests": listed, "drafts": mine, "me": me(bank)}

        return read(found)

    # --- writing: each one a button the person pressed ---

    @router.post("/api/banks/{bank_name}/requests", status_code=201)
    def new_request(bank_name: str, body: NewRequestBody, request: Request,
                    allowed=Depends(guard("bank.write", "bank"))):
        """New request (a sub-request when `parent` is given): an issue on the bank's GitHub."""
        bank = resolve_bank(bank_name)

        def make() -> dict:
            number = bank_requests.create_request(bank, body.title, body.body, body.parent)
            if body.assignees:
                bank_requests.assign_request(bank, number, add=[str(a) for a in body.assignees])
            return {"number": number}
        return read(make)

    @router.post("/api/banks/{bank_name}/requests/{number}/comments", status_code=201)
    def comment(bank_name: str, number: int, body: CommentBody, request: Request,
                allowed=Depends(guard("bank.write", "bank"))):
        bank = resolve_bank(bank_name)
        read(lambda: bank_requests.comment_on_request(bank, number, body.body))
        return {"commented": True}

    @router.patch("/api/banks/{bank_name}/requests/{number}")
    def change_request(bank_name: str, number: int, body: RequestChangeBody, request: Request,
                       allowed=Depends(guard("bank.write", "bank"))):
        """Change a request: its words, open or closed, who is on it. Each part only when it was sent."""
        bank = resolve_bank(bank_name)
        if body.state not in (None, "open", "closed"):
            raise HTTPException(422, "An issue is open or closed.")

        def change():
            if body.title is not None or body.body is not None:
                bank_requests.edit_request(bank, number, title=body.title, body=body.body)
            if body.add_assignees or body.remove_assignees:
                # The issue's open drafts too, so its rows say who is on them (issue #39).
                bank_requests.assign_work(bank, number, add=body.add_assignees, remove=body.remove_assignees)
            if body.state is not None:
                bank_requests.set_request_state(bank, number, open_it=body.state == "open", reason=body.reason)
            return {"changed": True}

        return read(change)

    @router.delete("/api/banks/{bank_name}/requests/{number}")
    def delete_request(bank_name: str, number: int, request: Request,
                       allowed=Depends(guard("bank.write", "bank"))):
        """
        Delete an issue for good, from the Issues list (Michele, 2026-12-03). Refused, with nothing
        changed, while work hangs on it: a batch for it, drafts made for it, or sub-issues still open
        (deleting it would leave them pointing at nothing). GitHub itself refuses anyone but the
        bank's admins (bank_requests.delete_request says so in words).
        """
        bank = resolve_bank(bank_name)
        going = [b for b in batches.store().all()
                 if b.bank_name == bank.name and not b.single and b.issue == number
                 and b.state not in (batches.DISCARDED, batches.DONE)]
        if going:
            raise HTTPException(409, f"A batch is going for issue #{number}: abandon it from the batch's page first. "
                                     "Nothing was deleted.")
        issue = read(lambda: bank_requests.read_request(bank, number, drafts_of(request, allowed.workspace, bank)))
        if issue["drafts"]:
            raise HTTPException(409, f"Issue #{number} has drafts made for it (In progress): discard them first, or "
                                     "close the issue instead. Nothing was deleted.")
        if issue["sub_total"] > issue["sub_done"]:
            raise HTTPException(409, f"Issue #{number} has sub-issues still open: close or delete them first, or "
                                     "close this one instead. Nothing was deleted.")
        read(lambda: bank_requests.delete_request(bank, number))
        return {"deleted": True}

    @router.post("/api/banks/{bank_name}/requests/{number}/start", status_code=201)
    def start_working(bank_name: str, number: int, body: StartWorkingBody, request: Request,
                      allowed=Depends(guard("bank.write", "bank"))):
        """
        Start working on this: you're assigned, and the draft is made now (a
        branch and a pull request tied to the request), on a new question or
        one already in the bank. Answers the draft's branch and question path.
        """
        bank = resolve_bank(bank_name)
        if body.conversation_id:
            check_room_for_new_sitting(request, allowed.account, body.conversation_id)
        if body.mode == "NEW":
            if not body.name.strip():
                raise HTTPException(422, "Give the new question a name first.")
            path = new_question_path(request, allowed.workspace, bank_name, body.category, body.name)
        elif body.mode == "EDIT":
            path = body.path
        else:
            raise HTTPException(422, "Start on a new question or on one in the bank.")
        # A question a batch holds (a sub-issue of a request run as one) gets no second draft: refused
        # while its Planner works or the batch hasn't started it, else its own draft (issue #44).
        held = work.check(bank.name, issue=number, host=request.app.state.planners)
        if held is not None:
            return held
        made = read(lambda: bank_requests.start_working(bank, number, body.mode, path, body.closes))
        browser_for(request, allowed.workspace).forget_open_sessions(bank_name)
        return made

    def sittings_on_draft(request: Request, workspace, branch: str) -> list:
        """The sittings still going (not ended) whose question is on the draft `branch`."""
        return [state for state in request.app.state.host.list(workspace.id)
                if state["state"] not in _ENDED
                and (state["conversation"].get("question") or {}).get("branch_name") == branch]

    def start_planner_on_draft(request: Request, allowed, bank, branch: str, path: str,
                               conversation_id: Optional[str], number: Optional[int] = None) -> dict:
        """
        A sitting whose Planner works on the open draft `branch`, on its
        question `path` (agents/new_question.py's resume_branch). Its first
        message: the issue `number` itself when there is one, so the Planner
        reads what's needed and asks what is unclear; otherwise CARRY_ON_LINE,
        with the question's name. Answers the sitting's state; the Planner's
        replies are the first thing billed.

        Refused, with nothing started: with no AI key (422); when the draft
        isn't open any more or doesn't hold `path` (422); while an assistant
        in another conversation is still on the draft (409: two Planners
        would commit to one branch). One in the conversation being joined is
        stopped by joining it, as for any new sitting there.
        """
        if not request.app.state.has_ai_key():
            raise HTTPException(422, new_question.NO_AI_KEY)

        def found():
            drafts = drafts_of(request, allowed.workspace, bank)
            draft = next((d for d in drafts if d["branch"] == branch), None)
            if draft is None or path not in draft["questions"]:
                raise ValueError("That draft isn't open in this bank any more. Read the list again.")
            return draft, (bank_requests.read_request(bank, number, drafts) if number is not None else None)

        draft, issue = read(found)
        joined = []
        if conversation_id:
            joined = (request.app.state.conversations.find(conversation_id) or {}).get("sittings") or []
        replacing = joined[-1] if joined else ""
        elsewhere = [state for state in sittings_on_draft(request, allowed.workspace, branch)
                     if state["id"] != replacing]
        if elsewhere:
            raise HTTPException(409, "An assistant is already working on this draft in another conversation. "
                                     "Carry on there, or stop it first. Nothing was started.")
        if issue is not None:
            body_text = issue["body"].strip()
            title_line = f"Issue #{number}: {issue['title']}"
            message = title_line + (f"\n\n{body_text}" if body_text else "")
        else:
            file_name = path.replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".xml")
            title_line = message = CARRY_ON_LINE.format(name=draft.get("titles", {}).get(path) or file_name)
        with joining_conversation(request, allowed.account, conversation_id) as conversation:
            # The one road (agents/work.py, issue #46): in the batch that holds the draft, if one does
            # (its question starts again there), else an item of one.
            started = work.start_question(work.Start(
                bank.name, path, message, branch=branch, issue=number or 0,
                title=draft.get("titles", {}).get(path) or "", owner=(allowed.account.id, allowed.workspace.id),
                replacing=replacing, before_start=joined_by(request, conversation, title_line)),
                host=request.app.state.planners)
        return request.app.state.host.state(started.sitting)

    @router.post("/api/banks/{bank_name}/requests/{number}/plan", status_code=201)
    def plan_draft(bank_name: str, number: int, body: PlanDraftBody, request: Request,
                   allowed=Depends(guard("bank.write", "bank"))):
        """
        Start working on this, with the AI author: a sitting whose Planner
        works on the issue's draft (made by /start), and whose first message
        is the issue itself (start_planner_on_draft). With `conversation_id`,
        the sitting is added to that conversation of the chat panel
        (webapp/server/conversations.py; 409 while its own live sitting is
        working).
        """
        return start_planner_on_draft(request, allowed, resolve_bank(bank_name), body.branch, body.path,
                                      body.conversation_id, number=number)

    @router.post("/api/banks/{bank_name}/drafts/continue", status_code=201)
    def continue_draft(bank_name: str, body: ContinueDraftBody, request: Request,
                       allowed=Depends(guard("bank.write", "bank"))):
        """
        Carry on with the AI (2026-10-30): a Planner sitting on an open draft
        that no assistant is working on (one kept for later, stopped, or with
        only a plan so far), its first message CARRY_ON_LINE. The same start as
        an issue's (start_planner_on_draft). Answers the sitting's state.
        """
        bank = resolve_bank(bank_name)
        started = start_planner_on_draft(request, allowed, bank, body.branch, body.path, body.conversation_id)
        # Carrying a draft on puts you on it, as Start working on this does (issue #39: every draft said
        # whoever's batch had opened it). Best effort: the start already went.
        try:
            bank_requests.assign_draft(bank, body.branch, add=["@me"])
        except RuntimeError:
            pass
        return started

    def draft_texts(bank, branch: str, paths: list) -> dict:
        """{path: XML} of a draft's questions, in one download (it was one for each question)."""
        question_bank._run(["git", "fetch", "origin", branch], cwd=bank.path)
        return {path: question_bank.read_question_file_at_commit(f"origin/{branch}", path, bank_root=bank.path, layout=bank.layout)
                for path in paths}

    @router.post("/api/banks/{bank_name}/drafts/ready")
    def draft_ready(bank_name: str, body: DraftMergeBody, request: Request, allowed=Depends(guard("bank.write", "bank"))):
        """Add to bank's check of a draft's questions, made while the person is still looking at it: nothing is written, and Add to
        bank then finds it done (Michele, 2026-12-31). `failing`: how many wouldn't go in as they are."""
        bank = resolve_bank(bank_name)
        paths = sorted(path for path, branches in browser_for(request, allowed.workspace).open_session_branches(bank.name).items()
                       if body.branch in branches)
        try:
            texts = [xml for xml in draft_texts(bank, body.branch, paths).values() if xml.strip() and new_question.has_question_text(xml)]
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(422, f"The draft couldn't be read: {exc}") from exc
        checks = question_bank.at_once(check_question, texts)
        return {"checked": len(checks), "unreachable": any(c["unreachable"] for c in checks),
                "failing": sum(1 for c in checks if not c["passed"] or c.get("failing_tests")),
                "tests": [sum(one) for one in zip([0, 0], *(passing(c.get("tried"), xml) for c, xml in zip(checks, texts)))]}

    @router.post("/api/banks/{bank_name}/drafts/merge")
    def merge_draft(bank_name: str, body: DraftMergeBody, request: Request,
                    allowed=Depends(guard("bank.write", "bank"))):
        """
        Add to bank, from In progress (Michele, 2026-10-23; "Merge" until the
        UI restructure): the draft becomes the bank's current version. The page
        asks first when it has something to say; the SERVER checks, as the
        editor's Add to bank does: refused while an assistant works on the
        draft (it would go on committing to a merged branch); refused when the
        draft has nothing to add yet (only a plan, or no change); every
        question on it must have its text and pass STACK's check, its own tests
        all passing unless the person adds it anyway (agents/own_tests.py), and a quiz
        on it must pass the quiz's own check (agents/quiz.py: its questions
        are in the bank, its random picks have enough to draw from). Then its
        pull request is merged and the branch deleted
        (question_bank.merge_branch_to_main).
        """
        bank = resolve_bank(bank_name)
        if sittings_on_draft(request, allowed.workspace, body.branch):
            raise HTTPException(409, "An assistant is still working on this draft. Finish or stop that "
                                     "conversation first, then add it. Nothing was changed.")
        browser = browser_for(request, allowed.workspace)
        paths = sorted(path for path, branches in browser.open_session_branches(bank.name).items()
                       if body.branch in branches)
        # On every computer (team run 4: an older version went in while its fix was being built on a
        # colleague's): a colleague's assistant writing it, or a fix asked for and not built yet (issue #28).
        listed = next((d for d in read(lambda: drafts_of(request, allowed.workspace, bank))
                       if d["branch"] == body.branch), None)
        if listed and listed.get("writing") and listed["writing"] != me(bank):
            raise HTTPException(409, f"{listed['writing']}'s assistant is writing this draft (on their computer). "
                                     f"Add it once it stops, or ask {listed['writing']}. Nothing was changed.")
        if bank_requests.draft_stage(bank, body.branch, paths) == "changes_asked":
            raise HTTPException(409, "Changes were asked for on this draft and its new version isn't built yet: "
                                     "adding it now would put the old version in the bank. Carry on with the AI "
                                     "to build it, then add it. Nothing was changed.")
        holds = bank_requests.draft_holds(bank, body.branch, paths)
        if "questions" not in holds and "quiz" not in holds:
            if "plan" in holds:
                raise HTTPException(422, "This draft has only a plan; nothing to add yet. Nothing was changed.")
            if "rules" in holds:
                raise HTTPException(422, "This draft changes the bank's rules: accept the change in Assistants › Rules. "
                                         "Nothing was changed.")
            raise HTTPException(422, "This draft has no question or quiz written yet; nothing to add yet. "
                                     "Nothing was changed.")
        from agents.preview_service import question_title
        try:
            texts = draft_texts(bank, body.branch, paths if "questions" in holds else [])
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(422, f"The draft couldn't be read: {exc} Nothing was changed.") from exc
        # STACK checks them side by side; what it says is read in order below.
        to_check = [xml for xml in texts.values() if xml.strip() and new_question.has_question_text(xml)]
        checked = dict(zip(to_check, question_bank.at_once(check_question, to_check)))
        failing = []  # each question's own tests that fail, in words (agents/own_tests.py)
        adding = {}   # {path: the XML going in}: each gets its review mark (issue #28)
        for path, xml in texts.items():
            if not xml.strip():
                continue  # a question of the draft not written yet (a new one beside the one changed)
            adding[path] = xml
            # Named as the person knows it, not by its file's path (the integration's browser test, 2026-10-30).
            name = question_title(xml)
            if not new_question.has_question_text(xml):
                raise HTTPException(422, f"{f'“{name}”' if name else path} needs its text before it goes in your "
                                         "bank. Nothing was changed.")
            check = checked[xml]
            if check["unreachable"]:
                raise HTTPException(503, "STACK isn't answering, so the draft can't be checked before it goes in "
                                         "your bank. Nothing was changed.")
            if not check["passed"]:
                raise HTTPException(422, f"STACK's check of {path} didn't pass, so the draft wasn't added. Nothing "
                                         "was changed. STACK says: " + " ".join(check["messages"]))
            if not body.anyway:
                failing += [f"{name or path}: {line}" if len(paths) > 1 else line for line in check.get("failing_tests") or []]
        if failing:
            raise HTTPException(409, {"message": f"{own_tests.REFUSAL} Carry on with the AI to fix it, or add it "
                                                 "anyway if you know why. Nothing was changed.",
                                      "problems": failing, "anyway": True})
        if "quiz" in holds:
            problems = _quiz_problems_on(bank, body.branch)
            if problems:
                raise HTTPException(422, {"message": "This quiz can't go in your bank as it is. Nothing was changed.",
                                          "problems": problems})
        # Changed by hand: once it is in, the page asks whether each one's description wants a small change.
        checks = description_checks(bank.name, list(adding), body.branch, by_hand=False)
        try:
            # The person's approval of these exact questions: their review marks go in with them (issue #28).
            question_bank.merge_branch_to_main(
                body.branch, bank_root=bank.path, reviewed=adding,
                closes=[r["number"] for r in listed["requests"] if r["closes"]] if listed else None)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(422, "The draft couldn't be added to your bank (GitHub refused, or it conflicts "
                                     f"with the bank's current version). It is still saved as a draft. ({exc})") from exc
        browser.merged(bank.name, body.branch)
        return {"merged": True, "questions": paths if "questions" in holds else [], "holds": holds, **checks}

    @router.post("/api/banks/{bank_name}/drafts/discard")
    def discard_draft(bank_name: str, body: DraftDiscardBody, request: Request,
                      allowed=Depends(guard("bank.write", "bank"))):
        """
        Discard a draft, from In progress (Michele, 2026-12-03): its pull request closed unmerged and
        its branch deleted; the bank is not touched. Refused, with nothing changed: while an assistant
        works on it, here or on a colleague's computer; when it is a question of a batch (abandoned
        from the batch's page, which knows its other questions). A draft carried on alone (a batch item
        of one) is marked abandoned there too, so it isn't offered again. Answers what was left on
        GitHub, in words ([] when it is all gone).
        """
        bank = resolve_bank(bank_name)
        if sittings_on_draft(request, allowed.workspace, body.branch):
            raise HTTPException(409, "An assistant is still working on this draft. Finish or stop that "
                                     "conversation first. Nothing was discarded.")
        held = work.holder(bank.name, branch=body.branch)
        if held is not None and not held[0].single:
            item, position = held
            raise HTTPException(409, f"This draft is question {position} of the batch for issue #{item.issue}: "
                                     "abandon it from the batch's page. Nothing was discarded.")
        listed = next((d for d in read(lambda: drafts_of(request, allowed.workspace, bank))
                       if d["branch"] == body.branch), None)
        if listed is None:
            raise HTTPException(422, "That draft isn't open in this bank any more. Read the list again.")
        if listed.get("writing") and listed["writing"] != me(bank):
            raise HTTPException(409, f"{listed['writing']}'s assistant is writing this draft (on their computer). "
                                     f"Ask {listed['writing']} first. Nothing was discarded.")
        if held is not None:
            # Its item of one: marked abandoned (nothing left for it to do on GitHub: that is done here, now).
            try:
                batches.abandon(held[0].id, delete_drafts=False, close_issues=False, host=request.app.state.planners)
            except ValueError:
                pass  # already over there: nothing to mark
        if body.path:
            try:
                several_now.take_out(body.branch, body.path, bank)
            except ValueError as exc:
                raise HTTPException(422, f"Nothing was discarded: {exc}") from exc
            browser_for(request, allowed.workspace).forget()
            return {"discarded": True, "left": []}
        left = read(lambda: bank_requests.discard_draft(bank, body.branch))
        browser_for(request, allowed.workspace).forget()
        return {"discarded": True, "left": left}

    @router.post("/api/banks/{bank_name}/drafts/assign")
    def assign_draft(bank_name: str, body: DraftAssignBody, request: Request,
                     allowed=Depends(guard("bank.write", "bank"))):
        """Mark people on a draft, or take them off: "working on it" (a soft flag)."""
        bank = resolve_bank(bank_name)
        read(lambda: bank_requests.assign_draft(bank, body.branch, add=body.add, remove=body.remove))
        return {"changed": True}

    return router


def _quiz_problems_on(bank, branch: str) -> list:
    """
    What keeps the quiz on the draft `branch` from going in the bank, in
    words (agents/quiz.py's check_quiz, against the bank's main); [] when
    nothing does. Every quiz the branch changes is checked.
    """
    from agents import quiz as quizzes

    ref = f"origin/{branch}"
    changed = question_bank._run(["git", "diff", "--name-only", f"origin/main...{ref}"], cwd=bank.path).splitlines()
    folder = quizzes.quizzes_folder(bank.layout) + "/"
    stems = sorted({path[len(folder):].split("/", 1)[0] for path in changed if path.startswith(folder)})
    problems = []
    for stem in stems:
        try:
            quiz = quizzes.read_quiz_at(stem, ref, bank_root=bank.path, layout=bank.layout)
        except ValueError:
            continue  # the draft removes this quiz: nothing of it to check
        problems += quizzes.check_quiz(quiz, bank.path, bank.layout, ref=ref)
    return problems
