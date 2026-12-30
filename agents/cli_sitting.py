"""
STACKER whole, in the person's own CLI: one sitting of the app's agents,
kept by the web app's own run host (webapp/server/run_host.py's
InProcessRunHost), with every model call done by the person's CLI
(agents/client_models.py). The MCP server's sitting tools
(agents/mcp_server.py) call this module; the plugin's `stacker` skill says
how to use them (definitions/skills/stacker/).

THE SAME CODE AS THE WEB APP. A sitting starts on one of the web app's roads
(agents/new_question.py: a new question, Change with the AI, carrying on a
draft) or on the Guide's (agents/planned_authoring.py's whole sitting, as
the dev UI runs it), and every command the person gives is a run-host
command: reply, Build it, Continue, a mark, a finding's verdict, a review
button, a note, Stop. So the checks are the app's too: Add to bank only with
every mark confirmed, every finding judged and the question's own tests
passing, and only the person's own `decide` adds a question
(agents/interface_decision.py's buttons_decide, on every road here).

WHAT THE PERSON'S MODEL READS. After every command, what comes next, in
words (next_text): a call to do as the Planner or the Guide, subagents to
start, the person's turn (with the review laid out when one is open), or
the end; and before it, the lines the app wrote meanwhile (the plan saved,
the PR, the merge). While the agents work it waits up to WAIT_SECONDS, then
says what they are doing; `wait` asks again.

ONE SITTING AT A TIME, in the server's process: a person works on one
question at a time in a terminal. The sitting lives while the server does:
closing the CLI ends it, as stopping the web app's server does; its draft
stays on its branch, to carry on later (road "draft").

The words the person's model reads here are Claude's, DRAFT for Michele
(2026-11-25).
"""

import threading
import time
import uuid
from typing import Optional

from agents import client_models

# How long one tool call waits for news before saying the agents are still at work.
WAIT_SECONDS = 45.0
ROADS = ("new", "change", "draft", "guide")

# The app's own lines the person's model is told about, by event (the rest of the transcript is the
# agents' own words, which it wrote itself, or detail the web app's pages draw).
_TOLD = {
    "new_question", "change_question", "draft_question", "path_renamed", "plan_saved", "review_ready",
    "pr_updated", "pr_merged", "decision_refused", "approve_with_the_button", "review_decision",
    "qtest_expectations_adopted", "rounds_alone_held", "version_put_back", "review_mark_skipped", "tidy_up_left", "paused",
    "abandoned", "question_session_ended", "stopped", "crashed",
}

# What a question's session ending means, in the person's words (agents/planned_authoring.py's stopped_reason).
_OUTCOMES = {
    "approved": "it went into the bank",
    "paused": "it stays a draft, on its branch, to carry on later",
    "abandoned_after_review": "the draft was discarded",
    "abandoned_during_planning": "the planning was abandoned",
    "left_for_navigation": "the session was left; its draft stays on its branch",
}


class SittingError(ValueError):
    """A request the sitting can't act on, in words for the person's model."""


# In the CLI a batch runs fewer questions' Planners at once than the app's 6 (agents/batch.py's
# max_runs): each is the person's subscription working, beside its AI author and students. The CLI's own
# setting, CLI_BATCH_MAX_RUNS in .env, says otherwise; the app's BATCH_MAX_RUNS is for the app (this is a
# process of its own, so setting it here changes nothing there). Ben's kit runs one agent at a time (log
# 2026-11-25, late night 2).
CLI_MAX_RUNS = "2"
CLI_MAX_RUNS_ENV = "CLI_BATCH_MAX_RUNS"

_lock = threading.Lock()
_host = None
_browser = None
_sitting_id: Optional[str] = None   # the person's own conversation: a question's Planner, the Guide or the Coordinator
_batch_id: Optional[str] = None     # the batch the person works with, if any
_hub: Optional[client_models.ClientHub] = None  # one for every sitting of this process
_told = 0             # how many of the own sitting's records the person's model has been told about
_batch_told = None    # the batch's needs as last told, so news is told once
_shown_versions = {}  # position -> plan version, as the batch was last shown (approve() holds to it, A13)
_shown_plan = 0       # the batch plan's version as last shown: approve_plan approves that one


def set_host(host) -> None:
    """The run host sittings run on (a test's); the web app's InProcessRunHost otherwise."""
    global _host, _sitting_id, _batch_id, _hub, _told, _batch_told, _shown_versions, _shown_plan
    with _lock:
        _host, _sitting_id, _batch_id, _hub, _told, _batch_told, _shown_versions = host, None, None, None, 0, None, {}
        _shown_plan = 0


def _the_host():
    """The run host, made once, with this process's batches' Planners on it (agents/batch.py's PlannerHost)."""
    global _host
    if _host is None:
        from webapp.server.run_host import InProcessRunHost
        _host = InProcessRunHost()
    _install_planner_host()
    return _host


def _the_hub() -> client_models.ClientHub:
    global _hub
    if _hub is None:
        _hub = client_models.ClientHub()
    return _hub


def _install_planner_host() -> None:
    """
    Where a batch's Planners run: the web app's own PlannerHost
    (webapp/server/batch_routes.py's RunHostPlanners) over this run host, each
    Planner's sitting with its model calls on the person's CLI, done by a
    subagent each turn (it talks with the Coordinator, not with the person).
    """
    import os
    from types import SimpleNamespace
    from agents import batch as batches
    from webapp.server.batch_routes import RunHostPlanners
    current = batches.planner_host()
    if isinstance(current, RunHostPlanners) and getattr(current.state, "cli_host", None) is _host:
        return
    os.environ[batches.MAX_RUNS_ENV] = os.environ.get(CLI_MAX_RUNS_ENV) or CLI_MAX_RUNS

    def batch_question(bank_name: str, path: str, **options):
        from agents.new_question import new_question_pipeline
        inner = new_question_pipeline(bank_name, path, **options)

        def pipeline():
            with client_models.use_hub(_the_hub(), talks_in_main=False):
                return inner()
        return pipeline

    batches.use_planner_host(RunHostPlanners(SimpleNamespace(host=_host, cli_host=_host,
                                                             new_question_pipeline=batch_question)))
    # The Coordinator's own check of the plans, made by the scheduler with no chat open
    # (agents/batch.py's _coordinate): done by the person's CLI too, as a subagent's call.
    batches.use_runner_context(lambda: client_models.use_hub(_the_hub(), talks_in_main=False))


def _account() -> tuple:
    """The web app's one local account and workspace: the batches' code finds the Coordinator's chat by them."""
    from webapp.server import foundations
    return foundations.LOCAL_ACCOUNT_ID, foundations.LOCAL_WORKSPACE_ID


def _the_browser():
    """The banks as the web app reads them (agents/app_service.py's BankBrowser), downloaded once each."""
    global _browser
    if _browser is None:
        from agents.app_service import BankBrowser
        _browser = BankBrowser()
    return _browser


def _current() -> str:
    if _sitting_id is None:
        raise SittingError("No sitting is running: `start_sitting` one.")
    return _sitting_id


def hub() -> client_models.ClientHub:
    return _the_hub()


def _target(question: Optional[int]) -> str:
    """The sitting a command is for: the batch's question at `question` (its position), else the person's own."""
    if not question:
        return _current()
    if _batch_id is None:
        raise SittingError("There's no batch to name a question of: `batch` with action open or create first.")
    from agents import batch as batches
    try:
        sitting = batches.store().load(_batch_id).question(int(question)).sitting
    except (IndexError, ValueError, KeyError):
        raise SittingError(f"The batch has no question {question}.") from None
    if not sitting:
        raise SittingError(f"Question {question}'s Planner hasn't started.")
    return sitting


def _session_of(sitting_id: str) -> str:
    return str(getattr(_the_host().sitting(sitting_id).run.session, "session_id", "") or "")


# --- Starting -------------------------------------------------------------------------------------


def start(road: str, bank: str = "", path: str = "", description: str = "", category: str = "",
          branch: str = "") -> str:
    """
    A sitting on one of ROADS: "new" (a question written with the Planner:
    `description` is the person's first message, `category` where it goes),
    "change" (a question on the bank's main: `path`, and `description` the
    change), "draft" (carry on a draft: `branch` and `path`), "guide" (the
    Guide's whole sitting, any bank). Answers what comes next.
    """
    with _lock:
        _refuse_a_second()
        pipeline, first_message = _road(road, bank, path, description, category, branch)
        _begin(pipeline, first_message)
    return next_text()


def _refuse_a_second() -> None:
    if _sitting_id is not None and not _ended(_the_host().state(_sitting_id)):
        raise SittingError("A sitting is running already: finish it, or `stop_sitting` it, before starting another.")


def _begin(pipeline, first_message: Optional[str]) -> None:
    """Start the person's own sitting on `pipeline`, its model calls on the person's CLI."""
    global _sitting_id, _told

    def run():
        # On the sitting's own thread (agents/app_service.py's AgentRun): every model call made from
        # here on, on this thread and the ones that copy its context, goes to the person's CLI.
        with client_models.use_hub(_the_hub()):
            return pipeline()

    host = _the_host()
    sitting_id = host.create(*_account(), pipeline=run)
    host.start(sitting_id, first_reply=first_message or None)
    _sitting_id, _told = sitting_id, 0


def _road(road: str, bank: str, path: str, description: str, category: str, branch: str) -> tuple:
    """(the sitting's pipeline, the person's first message) for `road`, checked as the web app checks it."""
    from agents.new_question import file_name_for, new_question_pipeline, save_path_for
    from agents.planned_authoring import _validate_save_path
    from agents.question_banks import resolve_bank
    if road not in ROADS:
        raise SittingError(f"A sitting starts on one of these roads: {', '.join(ROADS)}.")
    if road == "guide":
        return _guide_pipeline, description
    if not bank:
        raise SittingError("Name the bank (`list_banks` gives the names).")
    try:
        resolve_bank(bank)
    except ValueError as problem:
        raise SittingError(str(problem)) from None
    browser = _the_browser()
    if road == "new":
        if not description.strip():
            raise SittingError("Say what the question should do (`description`): it is the Planner's first message.")
        if path:
            problem = _validate_save_path(path)
            if problem:
                raise SittingError(f"That path can't be used: it {problem}")
        else:
            taken = set(browser.questions(bank)) | set(browser.open_session_branches(bank))
            names = {each.replace("\\", "/").rsplit("/", 1)[-1] for each in taken}
            try:
                path = save_path_for(category, file_name_for(description, names, from_description=True))
            except ValueError as problem:
                raise SittingError(str(problem)) from None
        return new_question_pipeline(bank, path), description
    if not path:
        raise SittingError("Name the question (`path`, as `bank_overview` lists it).")
    drafts = browser.open_session_branches(bank).get(path, [])
    if road == "change":
        if path not in browser.questions(bank):
            raise SittingError("That question isn't in the bank, so there's nothing to change. Nothing was started.")
        if drafts:
            raise SittingError(f"This question already has a draft in progress ({', '.join(drafts)}): carry on with "
                               "it (road draft), or add it to the bank first. Nothing was started.")
        if not description.strip():
            raise SittingError("Say what should change (`description`): it is the Planner's first message.")
        return new_question_pipeline(bank, path, change=True), description
    if branch not in drafts:
        raise SittingError(f"There's no open draft '{branch}' of {path}. Its open drafts: "
                           f"{', '.join(drafts) or 'none'}. Nothing was started.")
    return new_question_pipeline(bank, path, resume_branch=branch), description


def _guide_pipeline():
    """The Guide's whole sitting (agents/planned_authoring.py), as the dev UI runs it, with only the person adding."""
    from agents import backend_router
    from agents.interface_decision import buttons_decide
    from agents.planned_authoring import run_planned_pipeline
    with buttons_decide():
        return run_planned_pipeline(*(backend_router.build_backend(agent_name=agent)
                                      for agent in ("author", "retriever", "planner", "concierge")))


def bank_overview(bank: str) -> str:
    """The bank's questions on main and its open drafts, as the web app lists them."""
    browser = _the_browser()
    try:
        questions = browser.questions(bank)
        drafts = browser.open_session_branches(bank)
    except (RuntimeError, ValueError) as problem:
        raise SittingError(f"Couldn't read the bank: {problem}") from None
    lines = [f"{bank}: {len(questions)} question(s) on main."]
    lines += [f"- {path}" for path in sorted(questions)]
    if drafts:
        lines.append("Open drafts (road draft carries one on):")
        lines += [f"- {path}: {', '.join(branches)}" for path, branches in sorted(drafts.items())]
    else:
        lines.append("No open drafts.")
    return "\n".join(lines)


# --- The person's commands, as the web app's buttons and chat send them ------------------------------


def _command(kind: str, payload: dict, question: Optional[int] = None) -> Optional[str]:
    """Apply a run-host command to the sitting `question` names (the person's own when none); None when done, else why not."""
    from webapp.server.run_host import CommandRefused
    try:
        _the_host().command(_target(question), kind, payload, client_id=uuid.uuid4().hex)
    except CommandRefused as refused:
        data = refused.data or {}
        lines = [f"Not done: {refused}"]
        lines += [f"- {problem}" for problem in data.get("problems") or []]
        if data.get("anyway"):
            lines.append("If the person still wants it in, knowing this, they can say so: `decide` add with anyway=true.")
        return "\n".join(lines)
    return None


def say(text: str, question: Optional[int] = None) -> str:
    """The person's words, to the agent waiting for them (a batch question's Planner, with `question`)."""
    return _command("reply", {"text": text}, question) or next_text()


def build_it(question: Optional[int] = None) -> str:
    """The Build it button, while planning: the Planner locks the plan in, and the build starts."""
    return _command("build", {}, question) or next_text()


def go_on(question: Optional[int] = None) -> str:
    """Continue, at the pause before a build round."""
    return _command("continue", {}, question) or next_text()


def mark(testcase: str, prt: str, verdict: str, question: Optional[int] = None) -> str:
    """One mark to confirm, answered: "intended", "bug", or "" to undo."""
    return _command("mark", {"review": _open_review(question)["id"], "testcase": testcase, "prt": prt,
                             "verdict": verdict}, question) or next_text()


def judge(finding: str, verdict: str, question: Optional[int] = None) -> str:
    """The person's verdict on a student's finding: "defect", "not_a_defect", or "" (back to the Planner's)."""
    return _command("mark", {"review": _open_review(question)["id"], "finding": finding, "verdict": verdict},
                    question) or next_text()


def decide(choice: str, anyway: bool = False, question: Optional[int] = None) -> str:
    """A review button: "add" (Add to bank), "keep" (keep as a draft) or "discard"."""
    return _command("decide", {"review": _open_review(question)["id"], "decision": choice,
                               "anyway": bool(anyway)}, question) or next_text()


def note(to: str, text: str, question: Optional[int] = None) -> str:
    """A note to the Author ("author") or the Planner ("planner") while a build runs, read at its next step."""
    return _command("note", {"agent": to, "text": text}, question) or \
        "The note is in; it's read at that agent's next step."


def stop() -> str:
    """The Stop button, for the person's own sitting: it ends after the step it is in; its draft stays on its branch."""
    refused = _command("stop", {})
    if refused:
        return refused
    host, deadline = _the_host(), time.monotonic() + 20
    while time.monotonic() < deadline and not _ended(host.state(_current())):
        time.sleep(0.2)
    return next_text(timeout=1)


def _open_review(question: Optional[int] = None) -> dict:
    review = _the_host().state(_target(question))["conversation"]["review"]
    if review is None:
        raise SittingError("There's no review open right now" + (f" on question {question}." if question else "."))
    return review


def draft_xml(question: Optional[int] = None) -> str:
    """The draft the review is about (the newest the sitting showed), "" when there is none yet."""
    host = _the_host()
    for record in reversed(host.sitting(_target(question)).run.records()):
        if record.get("event") == "draft_ready" and record.get("xml"):
            return record["xml"]
    return ""


# --- Batches, as the batch's page runs them (agents/batch.py; webapp/server/batch_routes.py) ------------

BATCH_ACTIONS = ("open", "create", "start", "view", "approve", "release", "resume", "hand_back",
                 "send_suggestions", "stop_waiting", "add_again", "abandon", "talk",
                 "plan", "save_plan", "approve_plan", "sources", "coordination")


def batch(action: str, bank: str = "", issue: int = 0, positions: Optional[list] = None, category: str = "",
          delete_drafts: bool = False, close_issues: bool = False, text: str = "",
          materials: Optional[list] = None, on: Optional[bool] = None) -> str:
    """
    One of the batch page's controls, through agents/batch.py's own
    functions, on the batch the person works with: "open" (an existing
    batch, by its request: `bank`, `issue`), "create" (run a request as a
    batch: reads GitHub, writes nothing), "start" (its sub-issues, drafts and
    Planners: `category`), "view", "approve" (`positions`, or every plan
    ready: each only as the version last shown), "release", "resume",
    "hand_back", "send_suggestions", "stop_waiting", "add_again" (one
    `positions` each, the first named), "abandon" (`delete_drafts`,
    `close_issues`), "talk" (a conversation with the Coordinator about it,
    as the person's own sitting).
    """
    global _batch_id, _batch_told, _shown_plan
    from agents import batch as batches
    _the_host()  # the Planner host is in place before anything starts a Planner
    if action not in BATCH_ACTIONS:
        raise SittingError(f"A batch's actions: {', '.join(BATCH_ACTIONS)}.")
    try:
        if action in ("open", "create"):
            if not bank or not issue:
                raise SittingError("Name the bank and the request's issue number.")
            found = batches.store().for_issue(bank, int(issue))
            if action == "create" and found is None:
                found = batches.create(bank, int(issue))
            if found is None:
                raise SittingError(f"Issue #{issue} isn't run as a batch: `batch` with action create runs it as one.")
            _batch_id, _batch_told = found.id, None
            return _batch_text()
        batch_id = _the_batch()
        one = int((positions or [0])[0] or 0)
        if action == "plan":
            stored = batches.store().load(batch_id)
            if not stored.plan_version:
                return "No batch plan yet: the Coordinator writes one with the person (`batch` talk), or save_plan."
            state = "approved by the person" if batches.plan_approved_now(stored) else "waits for the person's approval"
            _shown_plan = stored.plan_version
            return (f"THE BATCH PLAN, version {stored.plan_version} ({stored.plan_by or 'Coordinator'}'s), {state}:\n"
                    f"{stored.plan_text}\n\nThe person's controls: save_plan (their edit, as `text`), approve_plan.")
        if action == "save_plan":
            # Onto the version last shown: refused when the Coordinator saved since (agents/batch.py).
            batches.save_batch_plan(batch_id, text, by="person", seen_version=_shown_plan or None)
        elif action == "approve_plan":
            if not _shown_plan:
                raise SittingError("Show the person the batch plan first (`batch` with action plan): they approve what they saw.")
            batches.approve_batch_plan(batch_id, _shown_plan)
        elif action == "sources":
            batches.set_sources(batch_id, [str(m) for m in materials or []])
        elif action == "coordination":
            batches.set_auto_coordinate(batch_id, True if on is None else bool(on))
        elif action == "start":
            batches.start(batch_id, category=category or None)
        elif action == "approve":
            done = batches.approve(batch_id, [int(p) for p in positions] if positions else None,
                                   versions=dict(_shown_versions))
            said = []
            if done["approved"]:
                said.append(f"Approved: {', '.join(map(str, done['approved']))}.")
            if done["not_ready"]:
                said.append(f"Not ready yet: {', '.join(map(str, done['not_ready']))}.")
            if done["changed"]:
                said.append(f"Changed since you last saw them (look again first): {', '.join(map(str, done['changed']))}.")
            batches.tick(batch_id)
            return " ".join(said or ["Nothing approved."]) + "\n\n" + _batch_text()
        elif action == "release":
            batches.release(batch_id)
        elif action == "resume":
            batches.resume(batch_id)
        elif action == "hand_back":
            batches.hand_back(batch_id, one)
        elif action == "stop_waiting":
            batches.stop_waiting(batch_id, one)
        elif action == "add_again":
            batches.add_again(batch_id, one)
        elif action == "send_suggestions":
            stored = batches.store().load(batch_id)
            chosen = [int(p) for p in positions] if positions else [
                p for p, q in enumerate(stored.questions, start=1) if q.suggested and not q.suggestion_sent_at]
            problems = []
            for position in chosen:
                try:
                    batches.send_suggestion(batch_id, position)
                except ValueError as problem:
                    problems.append(str(problem))
            if problems:
                return "Not all sent: " + " ".join(problems) + "\n\n" + _batch_text()
        elif action == "abandon":
            batches.abandon(batch_id, delete_drafts=bool(delete_drafts), close_issues=bool(close_issues))
        elif action == "talk":
            from agents import orchestrator
            with _lock:
                _refuse_a_second()
                _begin(orchestrator.orchestrator_pipeline(batch_id), None)
            return next_text()
        if action != "view":
            batches.tick(batch_id)
        batches.runner().ensure_running()
        return _batch_text()
    except SittingError:
        raise
    except (ValueError, RuntimeError, IndexError) as problem:
        raise SittingError(f"Not done: {problem}") from None


def add_material(path: str, bank: str = "", shared: bool = False) -> str:
    """
    A file the person pointed at, made one of their materials (agents/materials.py), so the Coordinator and
    every Planner (subagents, which can't read the person's files) can read it: private on this computer by
    default; `shared` puts it in `bank`'s materials, a commit to its main, as the app's own Add does. An
    image isn't taken here: reading it into text is a model call the app makes; the person's CLI can write
    the image's text into a .md file and add that.
    """
    import os
    from agents import materials
    from agents.question_banks import resolve_bank
    if not path or not os.path.isfile(path):
        raise SittingError(f"There's no file at {path!r}.")
    root = None
    if shared:
        if not bank:
            raise SittingError("A shared material goes in a bank: name it.")
        try:
            root = resolve_bank(bank).path
        except ValueError as problem:
            raise SittingError(str(problem)) from None
    with open(path, "rb") as f:
        data = f.read()

    def no_images(_data: bytes, name: str) -> str:
        raise materials.MaterialRefused(f"{name} is an image: write what it says into a .md file, and add that.")
    try:
        made = materials.add_material(data, os.path.basename(path), materials.SHARED if shared else materials.PRIVATE,
                                      root, transcribe=no_images)
    except materials.MaterialRefused as problem:
        raise SittingError(str(problem)) from None
    return f"Added: {made.name}. Name it so (`batch` with action sources, or to the Coordinator) for the batch to work from it."


def _the_batch() -> str:
    if _batch_id is None:
        raise SittingError("No batch is open: `batch` with action open or create, and its bank and issue.")
    return _batch_id


def _batch_text() -> str:
    """The batch as its page shows it, in words; the plan versions shown are kept for an approval."""
    global _shown_versions, _batch_told, _shown_plan
    from agents import batch as batches
    shown = batches.view(_the_batch())
    _shown_versions = {q["position"]: q["plan_version"] for q in shown["questions"]}
    _batch_told = tuple(shown.get("needs") or [])
    lines = [f"BATCH for request #{shown.get('issue')}: {shown.get('title')} ({shown.get('state')})."]
    plan = shown.get("batch_plan") or {}
    if plan.get("version"):
        _shown_plan = plan["version"]
        lines.append(f"The batch plan: version {plan['version']} ({plan.get('by') or 'Coordinator'}'s), "
                     + ("approved by the person." if plan.get("approved") else "waiting for the person's approval: "
                        "`batch` with action plan shows it.")
                     + (f" Its documents: {', '.join(shown['sources'])}." if shown.get("sources") else ""))
    for q in shown["questions"]:
        doing = f" — {q['doing']}" if q.get("doing") else ""
        lines.append(f"{q['position']}. {q['title']} ({q['path'] or 'no path yet'}): {q['stage_words']}{doing}")
    needs = shown.get("needs") or []
    if needs:
        lines.append("Waiting for the person:")
        lines += [f"- {need}" for need in needs]
    did = shown.get("coordination") or []
    if did:
        lines.append("What the Coordinator did lately: " + " | ".join(note["text"] for note in did[-3:]))
    lines.append("The person's batch controls: `batch` with action plan, save_plan, approve_plan, sources, coordination "
                 "(its own changes on or off), approve (their question plans: positions, or all), release, resume, "
                 "hand_back, send_suggestions, stop_waiting, add_again, abandon, talk (the Coordinator). Each "
                 "question's review is in its own conversation: `look`, then `say`, `mark`, `judge`, `decide` with "
                 "`question` set to its number.")
    return "\n".join(lines)


def _batch_news() -> Optional[str]:
    """The batch, when what waits for the person has changed since it was last told; None otherwise."""
    if _batch_id is None:
        return None
    from agents import batch as batches
    needs = tuple(batches.view(_batch_id).get("needs") or [])
    if needs == _batch_told:
        return None
    return _batch_text() if needs else None


# --- The calls, as the person's model does them (agents/client_models.py) ------------------------------


def step(call_id: str, full: bool = True) -> str:
    return hub().step(call_id, full)


def tool(call_id: str, name: str, tool_input: dict) -> str:
    refused = hub().tool(call_id, name, tool_input or {})
    return refused if refused is not None else _after(call_id)


def reply(call_id: str, text: str) -> str:
    the_hub = hub()
    call = the_hub.call(call_id)
    the_hub.reply(call_id, text)
    if call.served_by == client_models.SUB:
        return "Received. Your work is done: return now, saying only that it's done."
    the_hub.wait_done(call_id, 10)
    if call.served_by == client_models.NESTED:
        return f"Received.\n\n{_after(call.parent)}"
    return f"Received.\n\n{next_text()}"


def wait(for_: str = "main") -> str:
    """What comes next for the main conversation ("main"), or for whoever waits on call `for_`'s tool."""
    return next_text() if for_ in ("", "main") else _after(for_)


def _after(call_id: str) -> str:
    """What the one waiting on `call_id`'s tool does next: nested calls first, else the tool's answer."""
    the_hub = hub()
    taken = the_hub.wait_for(call_id, WAIT_SECONDS)
    if taken is None:
        return f"STILL RUNNING: call {call_id}'s tool hasn't answered yet. Call `wait` with for={call_id}."
    kind, value = taken
    if kind == "nested":
        steps = "\n\n---\n\n".join(the_hub.step(each.id, full=True) for each in value)
        return (f"Before call {call_id}'s tool can answer, do {'these calls' if len(value) > 1 else 'this call'} "
                f"yourself, one after the other, each with `use_tool` and `reply`:\n\n{steps}")
    call = the_hub.call(call_id)
    if not value.ended:
        return value.text
    text = f"{value.text}\n\n[That ended call {call_id}: nothing more goes to it.]"
    if call.served_by == client_models.MAIN:
        return f"{text}\n\n{next_text()}"
    if call.served_by == client_models.NESTED:
        return f"{text}\n\n{_after(call.parent)}"
    return f"{text}\n\nYour work is done: return now, saying only that it's done."


# --- What comes next, in words ---------------------------------------------------------------------


def _ended(state: dict) -> bool:
    from webapp.server.run_host import ENDED_STATES
    return state["state"] in ENDED_STATES


def next_text(timeout: float = WAIT_SECONDS) -> str:
    """
    What the main conversation does now: a call of its own, subagents to
    start, the person's turn, or the end; waiting up to `timeout` seconds
    while the agents work. The app's own lines since the last answer go first.
    """
    if _sitting_id is None and _batch_id is None:
        raise SittingError("No sitting is running: `start_sitting` one (or open a batch).")
    the_hub, host = _the_hub(), _the_host()
    told, deadline, batch_checked = [], time.monotonic() + timeout, 0.0
    while True:
        version = the_hub.version
        told += _meanwhile()
        taken = the_hub.take_for_main()
        if taken is not None:
            return _with(told, _work_text(*taken))
        state = host.state(_sitting_id) if _sitting_id is not None else None
        if state is not None and not _ended(state) and _waits_for_person(state, _sitting_id):
            return _with(told, _person_text(state))
        # The batch, every couple of seconds (its view reads every Planner's sitting): news when what
        # waits for the person changed.
        if _batch_id is not None and time.monotonic() - batch_checked >= 2:
            batch_checked = time.monotonic()
            news = _batch_news()
            if news:
                return _with(told, f"BATCH NEWS. Tell the person:\n{news}")
        if not _batch_running() and (state is None or _ended(state)):
            return _with(told, _ended_text(state) if state is not None else _batch_text())
        if time.monotonic() >= deadline:
            return _with(told, _working_text(state))
        the_hub.wait_for_change(version, 0.5)


def _waits_for_person(state: dict, sitting_id: str) -> bool:
    from webapp.server.run_host import WAITING_FOR_USER
    return (state["state"] == WAITING_FOR_USER and not state["first_reply_pending"]
            and not _the_hub().busy(_session_of(sitting_id)))


def _batch_running() -> bool:
    if _batch_id is None:
        return False
    from agents import batch as batches
    return batches.store().load(_batch_id).state == batches.RUNNING


def look(question: int) -> str:
    """One batch question as its own conversation shows it: its Planner's last words, its review, what it waits for."""
    sitting_id = _target(question)
    host = _the_host()
    state = host.state(sitting_id)
    said = next((r.get("message") for r in reversed(host.sitting(sitting_id).run.records())
                 if r.get("event") == "message" and r.get("agent") == "planner" and r.get("message")), "")
    lines = [f"QUESTION {question} of the batch."]
    if said:
        lines.append(f"Its Planner said last:\n{said}")
    if _ended(state):
        lines.append(_ended_text(state).replace("`start_sitting` begins another.", ""))
    elif _waits_for_person(state, sitting_id):
        lines.append(_person_text(state).replace("Show them your reply if you haven't, then wait for their words.",
                                                 f"Show them its Planner's words; their answers name question={question}."))
    else:
        lines.append(_working_text(state))
    return "\n".join(lines)


def _meanwhile() -> list:
    """The app's own lines written since the last time, as "- line"."""
    global _told
    if _sitting_id is None:
        return []
    with _lock:
        records = _the_host().sitting(_current()).run.records()
        new, _told = records[_told:], len(records)
    lines = []
    for record in new:
        event, message = record.get("event"), str(record.get("message") or "").strip()
        if event == "round_start" and record.get("max_rounds") is None and message:
            lines.append(f"- {message.strip('= ')}")
        elif event in _TOLD and message:
            lines.append(f"- {message}")
    return lines


def _with(told: list, text: str) -> str:
    return ("Meanwhile:\n" + "\n".join(told) + "\n\n" + text) if told else text


def _work_text(kind: str, calls: list) -> str:
    if kind == "call":
        return hub().step(calls[0].id, full=False)
    lines = ["START THESE SUBAGENTS, all at once, each with its message:"]
    lines += [f"- `{call.subagent}`, message \"call {call.id}\" (the {call.title})" for call in calls]
    lines.append("Each fetches its call with `step` and hands it in with `reply` itself. When they have all "
                 "returned, call `wait`. (Without subagents: `step` each call, do it yourself, and `reply`.)")
    return "\n".join(lines)


def _question_line(conversation: dict) -> str:
    question = conversation.get("question") or {}
    if not question.get("relative_path"):
        return ""
    draft = f", draft {question['branch_name']}" if question.get("branch_name") else ""
    return f"The question: {question['relative_path']} in {question.get('bank_name')}{draft}."


def _person_text(state: dict) -> str:
    from webapp.server.run_host import PLANNING, REVIEW
    from agents.ui_bridge import BUILD_PAUSE_PROMPT, YES_NO_PROMPT
    conversation, kind = state["conversation"], state["prompt_kind"]
    head = "THE PERSON'S TURN. Show them your reply if you haven't, then wait for their words."
    question = _question_line(conversation)
    if kind == BUILD_PAUSE_PROMPT:
        body = "A build round waits for their go-ahead (the AI author's settings changed). When they say go on: `go_on`."
    elif kind == YES_NO_PROMPT:
        body = "The app asks them a yes/no question (in the lines above). Their answer goes in `say`."
    elif conversation["phase"] == REVIEW and conversation["review"] is not None:
        body = _review_text(conversation["review"])
    elif conversation["phase"] == PLANNING:
        body = ("The Planner waits for them. Their words go in `say`, as they wrote them. When they agree the plan "
                "and want it built: `build_it` (their Build it button).")
        if conversation.get("ready_to_build"):
            body += " The Planner has said the plan is ready to build."
    else:
        body = f"The {state.get('talking_to') or 'assistant'} waits for them. Their words go in `say`, as they wrote them."
    return "\n".join(part for part in (head, question, body) if part)


def _review_text(review: dict) -> str:
    from agents import agent_registry
    from agents.stack_api_client import QtestObservation
    passed = "passed" if review["build_passed"] else "did not pass"
    lines = [f"THE REVIEW of round {review['round']} is open: the draft {passed} STACK's checks. "
             "To try it as a student: `preview` with draft=true."]
    marks = review.get("observations") or []
    if marks:
        known = set(QtestObservation.__dataclass_fields__)
        lines.append("Marks to confirm (each is the person's call):")
        for mark_ in marks:
            seen = QtestObservation(**{k: v for k, v in mark_.items() if k in known}).describe()
            lines.append(f"- test {mark_.get('testcase')} / {mark_.get('prt_name')}: {seen} "
                         f"[the person: {mark_.get('verdict') or 'not answered yet'}]")
        lines.append("`mark` each with intended (STACK's mark is right: it becomes the test's expectation) or bug "
                     "(the grading is wrong: back to the AI author).")
    findings = review.get("findings") or []
    if findings:
        lines.append("The students' findings:")
        for finding in findings:
            planner = finding.get("planner_verdict") or "not judged yet"
            reason = f" ({finding['planner_reason']})" if finding.get("planner_reason") else ""
            lines.append(f"- {finding.get('number')} ({finding.get('student_title') or agent_registry.title(finding.get('student', ''))}): saw "
                         f"{finding.get('what_happened')}; says {finding.get('why_wrong')}. Planner: {planner}{reason}; "
                         f"the person: {finding.get('person_verdict') or '-'}")
        lines.append("The person can overrule a verdict: `judge` with defect or not_a_defect (\"\" goes back to the "
                     "Planner's).")
    lines.append("Their decision, only in their own words: `decide` add (Add to bank: merged into the bank's main "
                 "branch), keep (it stays a draft, to carry on later) or discard (the draft is deleted). Changes they "
                 "want: their words go in `say`.")
    return "\n".join(lines)


def _working_text(state: Optional[dict]) -> str:
    from webapp.server.run_host import BUILDING
    if state is None:
        return "STILL WORKING: the batch's Planners are at work. Nothing is needed from you now: call `wait`."
    doing = state.get("activity") or "the agents are at work"
    text = f"STILL WORKING: {doing}. Nothing is needed from you now: call `wait` to go on waiting."
    if state["conversation"]["phase"] == BUILDING:
        text += " (Meanwhile the person can send a note to the AI author or the Planner: `note`.)"
    return text


def _ended_text(state: dict) -> str:
    conversation = state["conversation"]
    if state["state"] == "crashed":
        return f"THE SITTING CRASHED: {state.get('crash') or 'an error'}. Tell the person; `start_sitting` begins another."
    outcome = conversation.get("outcome")
    said = _OUTCOMES.get(outcome, outcome or "")
    if conversation.get("added") and outcome != "approved":
        said = f"{said}; it went into the bank" if said else "it went into the bank"
    question = _question_line(conversation)
    return "\n".join(part for part in (
        f"THE SITTING IS OVER ({state['state']}){': ' + said if said else ''}.", question,
        "Tell the person; `start_sitting` begins another.") if part)
