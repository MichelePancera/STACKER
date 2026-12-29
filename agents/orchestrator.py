"""
The orchestrator: the agent that talks about a batch (batch work plan,
session 5; issue #15). An optional step between the Concierge and the
Planners, for a request with more than one question.

IT TALKS, THE CODE RUNS (log 2026-10-22, near midnight, point 3). Its tools
read and change the batch through agents/batch.py, which does the work:
starting the Planners, the limits, the order, the cap, the status, the
closing. The tools never approve a plan (decision 9: the person approves, on
the batch's page) and never add a question to the bank.

ITS TOOLS:
- read_batch: the batch from the code: each question's stage, since when,
  what its Planner is doing now; what waits for the person. No costs: the
  person doesn't want them in the talk (2026-10-23); the cap's pause still
  shows in what waits.
- set_questions: the list it proposes (from the request's sub-issues, or new
  ones), with what follows what, before the batch starts. Writes nothing on
  GitHub.
- start_batch: on the person's yes to the list, makes the sub-issues still
  missing; the scheduler's thread then makes the drafts and starts the
  Planners, so the turn never waits for GitHub (starting the batch is asking
  for them).
- save_brief: what every question shares, into the request's text, where
  every Planner reads it.
- message_planner, read_planner: steer one Planner, read it summed up.
- suggest_changes (issue #45, 2026-11-01): what the cross-check found in one
  question, kept on the batch for the person to send to its Planner from the
  batch's page (as their own request: it builds again); sent at once only
  when the person asked it to.
- read_reviews: the cross-check's material (agents/batch.py's THE CROSS-CHECK):
  the brief, each locked plan, each final review. The code also gives it
  this material as a turn ([REVIEWS]) once every review is final.
- the four quiz tools of session 4 (agents/quiz.py), on the batch's bank:
  grouping questions into a quiz only when the person asks.
- read_material, search_materials (agents/materials.py) and read_issue
  (agents/issue_context.py), as the Planner has them (Michele, 2026-10-23):
  the person's documents and the bank's other issues, read-only.
- abandon_batch: on the person's yes, the batch abandoned: every Planner
  stops; its drafts deleted and its issues closed, each only if the person
  asked (Michele, 2026-10-23: "abandon this run, delete the branches"; it had
  no tool for it and said so). The GitHub part runs on the scheduler's thread.
- switch_assistant (agents/assistant_switch.py): an assistant on or off, as
  Settings does, when the person asks.
- show_page (agents/show_page_tool.py): the person's screen moved when they
  ask, as the Concierge and the Planner do (Michele, 2026-10-28: asked to go
  back to the batch's page, it had no way and said so). The code still moves
  it once by itself, to the batch's page at the hand-over.
- back_to_concierge: the talk is over; the batch goes on by itself.

WHERE IT RUNS: in the Concierge's sitting after its hand-over
(hand_over(), called by agents/planned_authoring.py's router), or in a
sitting of its own started from the batch's page (orchestrator_pipeline()).
Either way its calls are journalled under the batch's orchestrator run, so
they count against the batch's cap; they are never paused by it (the person
needs it to talk about the pause).

WHAT THE PERSON ATTACHES HERE REACHES THE PLANNERS (2026-10-23): a photo's
text or a material pointer in the person's message becomes a comment on the
request (post_attachments()), where every Planner reads it with its request;
before, it stayed in this conversation. A Planner already working read its
request when it started, so the orchestrator is told to pass on what matters.

ITS INSTRUCTIONS: definitions/agents/orchestrator/ (1_job, 2_how_this_app_works:
decision 10, the app described in its own prompt). DRAFT, 2026-10-22.
"""

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents import batch as batches
from agents.assistant_switch import SWITCH_ASSISTANT, execute_switch_assistant, switch_assistant_tool
from agents.backend import AgentBackend
from agents.definitions import agent_prompt
from agents.issue_context import READ_ISSUE_TOOL, execute_read_issue_tool, readable_text
from agents.materials import MATERIAL_TOOL_NAMES, READ_MATERIAL_TOOL, SEARCH_MATERIALS_TOOL, execute_material_tool, names_line
from agents.modes import picked_pipeline
from agents.navigation_request import NavigationRequest, parse_navigation_request
from agents.progress_log import emit
from agents.rules import with_rules
from agents.run_context import use_run
from agents.session import current_session
from agents.show_page_tool import SHOW_PAGE, execute_show_page, show_page_tool
from agents.app_docs import READ_APP_DOCS, READ_APP_DOCS_TOOL, execute as execute_read_app_docs
from agents import web_access

AGENT = "orchestrator"
MAX_TOOL_ROUNDS = 12

# What the orchestrator reads when it opens: after the Concierge's hand-over (a
# real call: the person asked for the batch, and the agent proposes the list), or
# with the person's first message in a sitting of its own (no billed opening).
OPENING_TEMPLATE = """\
[BATCH]
The person handed you request #{issue} in the bank '{bank}'.{language}
The request, as it is on GitHub now, with its comments:
{request}
{materials}{plan}
The batch, from the code:
{status}
[END OF BATCH]"""
FIRST_MESSAGE_TEMPLATE = "{opening}\n\n{message}"
# Said to the orchestrator after the person's message, by the code, when it carried attachments (post_attachments).
ATTACHMENTS_POSTED_NOTE = (
    "(From the system: what the person attached in this message is now a comment on request #{issue}, where "
    "every Planner that starts from now reads it. A Planner already working doesn't: pass on what matters to it "
    "with message_planner.)"
)
ATTACHMENTS_NOT_POSTED_NOTE = (
    "(From the system: what the person attached couldn't be put on issue #{issue} ({problem}); it is only in "
    "this conversation. Pass on what matters with message_planner or save_brief.)"
)
# Shown to the person: the app's own words, the Coordinator and the issue (tester, 2026-12-04).
GREETING = ("I'm the Coordinator of issue #{issue}. Ask me how the batch is going, what is slow or ready, "
            "or what to change. Its questions and plans are listed on this page.")
HANDED_BACK_NOTE = (
    "The person talked with the orchestrator about request #{issue}, run as a batch: one Planner for each "
    "question, each a conversation of its own, followed on the batch's page. This is reported by the system. "
    "Tell them in a line, and let them say what they want next."
)
CRASHED_NOTE = (
    "The talk with the orchestrator about request #{issue} stopped on an unexpected error, NOT on anyone's "
    "decision: {error}. The batch is kept and its page still works. Tell the person honestly, and ask what next."
)


@dataclass
class BatchHandoff:
    """The Concierge's hand-over of a request to the orchestrator (agents/concierge.py's hand_to_orchestrator)."""

    bank_name: str
    issue: int
    user_language: str = ""


@dataclass
class OrchestratorOutcome:
    """What a turn's tools decided: the talk is over (back_to_concierge). `person_asked`: this turn answers the person."""

    back: bool = False
    person_asked: bool = False

    def decided(self) -> bool:
        return self.back


@dataclass
class OrchestratorResult:
    responses: list = field(default_factory=list)
    conversation_history: list = field(default_factory=list)
    navigation: Optional[NavigationRequest] = None


def is_switched_on() -> bool:
    """Whether the orchestrator is on (Settings > Assistants): off, a request is handed over one question at a time."""
    from agents.agent_settings import live_settings
    return live_settings().get(AGENT).enabled


def why_no_batch() -> str:
    """Why a request can't be handed to the orchestrator here, "" when it can."""
    if not is_switched_on():
        return "the orchestrator is switched off in Settings, so hand over one question at a time"
    if batches.planner_host() is None:
        return "batches run only in the web app; here, hand over one question at a time"
    return ""


# --- Its tools ------------------------------------------------------------------------------------


def build_tools(bank_name: str) -> list:
    """The orchestrator's tools; the quiz tools are the Concierge's, on the batch's one bank."""
    from agents.concierge import _save_quiz_tool
    bank = {"type": "string", "description": "Which bank.", "enum": [bank_name]}
    quiz_file = {"type": "string", "description": "The quiz's file name, as list_quizzes gives it."}
    question = {"type": "integer", "description": "The question's number in the batch: 1, 2, ..."}
    return [
        {"name": "read_batch", "description": "The batch now, from the code: each question's stage, since when, "
                                              "what its Planner is doing now; what waits for the person.",
         "input_schema": {"type": "object", "properties": {}}},
        {
            "name": "set_questions",
            "description": "Propose the batch's list of questions, before it starts; replaces the list. Writes nothing.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "questions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "body": {"type": "string", "description": "What its sub-issue says, for a new one."},
                                "issue": {"type": "integer", "description": "Its sub-issue's number, when it already "
                                                                            "has one: copy it from the request, or a "
                                                                            "new one is filed."},
                                "mode": {"type": "string", "enum": ["NEW", "EDIT"]},
                                "path": {"type": "string", "description": "EDIT: the question's path, copied from a tool result."},
                                "follows": {"type": "array", "items": {"type": "integer"},
                                            "description": "Positions in this list (1, 2, ...) of the questions it follows."},
                            },
                            "required": ["title"],
                        },
                    },
                    "category": {"type": "string", "description": "The bank's category folder for new questions."},
                },
                "required": ["questions"],
            },
        },
        {"name": "start_batch", "description": "Make the missing sub-issues and start the Planners. Only after the "
                                               "person said yes to the list.",
         "input_schema": {"type": "object", "properties": {}}},
        {"name": "save_batch_plan", "description": "Save the batch plan: first what every question shares, then one "
                                                   "row per question headed Q1, Q2, ... (its aim, and its source "
                                                   "pages when the batch works from documents). The person sees, "
                                                   "edits and approves it with its button, on the batch's page or "
                                                   "in the chat; every Planner reads it.",
         "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
        {"name": "read_batch_plan", "description": "The batch plan as it is now (the person may have edited it), with "
                                                   "its version and whether the person approved it.",
         "input_schema": {"type": "object", "properties": {}}},
        {"name": "set_sources", "description": "The documents the batch works from, by their names in the materials "
                                               "(read_material's menu). Only those the person pointed at.",
         "input_schema": {"type": "object", "properties": {"materials": {"type": "array", "items": {"type": "string"}}},
                          "required": ["materials"]}},
        {"name": "send_changes", "description": "Send one question's Planner a change to its plan, to keep the batch "
                                                "consistent; the code keeps it for the person instead when it can't go.",
         "input_schema": {"type": "object", "properties": {"question": question, "changes": {"type": "string"}},
                          "required": ["question", "changes"]}},
        {"name": "message_planner", "description": "A message to one question's Planner, marked as yours.",
         "input_schema": {"type": "object", "properties": {"question": question, "text": {"type": "string"}},
                          "required": ["question", "text"]}},
        {"name": "press_build_it", "description": "Press one question's Build it: its plan as it is now is locked "
                                                  "and built, under the batch's rules (the first build alone).",
         "input_schema": {"type": "object", "properties": {"question": question}, "required": ["question"]}},
        {"name": "assign_question", "description": "Put people on one question: its sub-issue and its draft. "
                                                  "Only who the person named.",
         "input_schema": {"type": "object", "properties": {"question": question,
                                                           "people": {"type": "array", "items": {"type": "string"},
                                                                      "description": "GitHub logins."}},
                          "required": ["question", "people"]}},
        {"name": "suggest_changes", "description": "Keep what one question should change, from the cross-check; the "
                                                  "person sends it to its Planner from the batch's page. send: true "
                                                  "only when the person asked you to send it.",
         "input_schema": {"type": "object", "properties": {"question": question, "changes": {"type": "string"},
                                                           "send": {"type": "boolean"}},
                          "required": ["question", "changes"]}},
        {"name": "read_planner", "description": "One question's Planner summed up: its stage, its plan, its last message; "
                                               "whole: true adds its whole conversation.",
         "input_schema": {"type": "object", "properties": {"question": question, "whole": {"type": "boolean"}},
                          "required": ["question"]}},
        {"name": "read_reviews", "description": "The shared brief, then each question's locked plan and final "
                                                "review comments (or why it has none yet).",
         "input_schema": {"type": "object", "properties": {}}},
        {"name": "list_quizzes", "description": "The bank's quizzes, each with its open draft if any. Read-only.",
         "input_schema": {"type": "object", "properties": {"bank_name": bank}, "required": ["bank_name"]}},
        {"name": "read_quiz",
         "description": "A quiz's questions and settings (its open draft's if any), in the shape save_quiz takes.",
         "input_schema": {"type": "object", "properties": {"bank_name": bank, "quiz": quiz_file},
                          "required": ["bank_name", "quiz"]}},
        _save_quiz_tool(bank, quiz_file),
        {"name": "export_quiz",
         "description": "Write a quiz out for Moodle: one importable file of its questions and the steps to build "
                        "the quiz by hand; returns where. The import and the building are the person's to do.",
         "input_schema": {"type": "object", "properties": {"bank_name": bank, "quiz": quiz_file},
                          "required": ["bank_name", "quiz"]}},
        # The person's materials and the bank's issues, as the Planner has them (2026-10-23), on the batch's bank.
        READ_MATERIAL_TOOL, SEARCH_MATERIALS_TOOL, READ_ISSUE_TOOL,
        {"name": "abandon_batch",
         "description": "Abandon the batch: every Planner stops. Only after the person said yes, and each choice "
                        "only as the person asked. A question already in the bank stays. Asked again, it tries "
                        "again what was left.",
         "input_schema": {"type": "object", "properties": {
             "delete_drafts": {"type": "boolean", "description": "Close each draft's pull request and delete its "
                                                                 "branch (not for a question already in the bank)."},
             "close_issues": {"type": "boolean", "description": "Close the sub-issues and the request as not planned."},
         }, "required": ["delete_drafts", "close_issues"]}},
        switch_assistant_tool(),
        show_page_tool(bank_property=bank),  # agents/show_page_tool.py: moves the screen, changes nothing
        READ_APP_DOCS_TOOL,  # agents/app_docs.py: the app's own documentation
        *web_access.TOOLS,  # agents/web_access.py
        {"name": "back_to_concierge", "description": "The talk about the batch is over; it goes on by itself.",
         "input_schema": {"type": "object", "properties": {}}},
    ]


def build_tool_executor(batch_id: str) -> tuple:
    """(executor, outcome): the executor answers the model in words; a problem is "Error: ..." it can act on."""
    from agents.concierge import QUIZ_TOOL_NAMES, _quiz_tool
    from agents.question_banks import resolve_bank
    outcome = OrchestratorOutcome()

    def execute(tool_name: str, tool_input: dict) -> str:
        try:
            if tool_name == "read_batch":
                return batches.describe(batches.view(batch_id))
            if tool_name == "set_questions":
                batch = batches.set_questions(batch_id, tool_input.get("questions") or [], tool_input.get("category"))
                return "The list is set (nothing is made until start_batch):\n" + batches.describe(batches.view(batch.id))
            if tool_name == "start_batch":
                problem = why_no_batch()
                if problem:
                    return f"Error: {problem}."
                batches.start(batch_id)
                # Its drafts and Planners are made on the scheduler's thread: this turn never waits for GitHub (A5).
                batches.runner().ensure_running()
                return ("The batch started: its drafts and Planners start in a moment, as the limits allow.\n"
                        + batches.describe(batches.view(batch_id)))
            if tool_name == "save_batch_plan":
                saved = batches.save_batch_plan(batch_id, str(tool_input.get("text") or ""), by="coordinator")
                if saved.state == batches.RUNNING and not batches.plan_asks_approval(saved):
                    return (f"The batch plan is saved (version {saved.plan_version}). The batch is already going on by "
                            "itself, so nobody approves it: don't ask. Questions planned before now don't read it: "
                            "send_changes to those that need something from it.")
                return (f"The batch plan is saved (version {saved.plan_version}), in the request too. The person "
                        "approves it with its button, on the batch's page or in the chat, before the batch "
                        "starts; you are told when they do.")
            if tool_name == "read_batch_plan":
                b = batches.store().load(batch_id)
                state = ("approved by the person" if batches.plan_approved_now(b) else
                         "not approved by the person yet" if batches.plan_asks_approval(b) else "needs no approval")
                return (f"Version {b.plan_version}, saved by the {b.plan_by or 'Coordinator'}, {state}:\n{b.plan_text}"
                        if b.plan_version else "No batch plan yet: write one with save_batch_plan.")
            if tool_name == "set_sources":
                saved = batches.set_sources(batch_id, [str(m) for m in tool_input.get("materials") or []])
                return "The batch works from: " + (", ".join(saved.sources) or "no document now") + "."
            if tool_name == "send_changes":
                return batches.send_changes(batch_id, int(tool_input.get("question") or 0),
                                            str(tool_input.get("changes") or ""), asked=outcome.person_asked)
            if tool_name == "message_planner":
                how = batches.message_planner(batch_id, int(tool_input.get("question") or 0), str(tool_input.get("text") or ""))
                return ("Sent: the Planner answers in its own conversation." if how == "message"
                        else "Sent as a note: the Planner is working and reads it at its next step.")
            if tool_name == "press_build_it":
                return batches.press_build_it(batch_id, int(tool_input.get("question") or 0))
            if tool_name == "assign_question":
                return batches.assign_question(batch_id, int(tool_input.get("question") or 0),
                                               [str(p) for p in tool_input.get("people") or [] if str(p).strip()])
            if tool_name == "suggest_changes":
                position = int(tool_input.get("question") or 0)
                batches.suggest_changes(batch_id, position, str(tool_input.get("changes") or ""))
                if tool_input.get("send"):
                    return batches.send_suggestion(batch_id, position)
                return f"Kept for question {position}: the person can send it to its Planner from the batch's page."
            if tool_name == "read_planner":
                return batches.planner_summary(batch_id, int(tool_input.get("question") or 0),
                                               whole=bool(tool_input.get("whole")))
            if tool_name == "read_reviews":
                return batches.read_reviews(batch_id)
            if tool_name in QUIZ_TOOL_NAMES:
                return _quiz_tool(tool_name, tool_input, resolve_bank(batches.store().load(batch_id).bank_name))
            if tool_name in MATERIAL_TOOL_NAMES:
                return execute_material_tool(tool_name, tool_input, _bank_root(batch_id))
            if tool_name == "read_issue":
                return execute_read_issue_tool(tool_input, bank_root=_bank_root(batch_id))
            if tool_name == "abandon_batch":
                batches.abandon(batch_id, delete_drafts=bool(tool_input.get("delete_drafts")),
                                close_issues=bool(tool_input.get("close_issues")))
                # The Planners stop after the step they are in; GitHub follows on the scheduler's thread.
                return ("Abandoned: every Planner is stopping; the rest follows in a moment.\n"
                        + batches.describe(batches.view(batch_id)))
            if tool_name == SWITCH_ASSISTANT:
                return execute_switch_assistant(tool_input)
            if tool_name == SHOW_PAGE:
                return execute_show_page(tool_input, AGENT)
            if tool_name == READ_APP_DOCS:  # agents/app_docs.py
                return execute_read_app_docs(tool_input)
            if tool_name in web_access.TOOL_NAMES:
                return web_access.execute(tool_name, tool_input, AGENT)
            if tool_name == "back_to_concierge":
                outcome.back = True
                return "The talk is over; the batch goes on by itself. Say so in a line."
        except (ValueError, RuntimeError, OSError, KeyError) as problem:
            return f"Error: {problem}"
        return f"Error: unknown tool '{tool_name}'."

    return execute, outcome


def build_system_prompt(bank_name: str) -> str:
    """Its parts, then the rules of the person and of the batch's bank (agents/rules.py)."""
    from agents.question_banks import resolve_bank
    try:
        root = resolve_bank(bank_name).path
    except ValueError:
        root = None
    return with_rules(agent_prompt(AGENT), root)


def orchestrator_turn(backend: AgentBackend, history: list, message: str, bank_name: str,
                      executor: Callable, stop_when: Callable) -> object:
    return backend.generate(
        system_prompt=build_system_prompt(bank_name), user_message=message, tools=build_tools(bank_name),
        tool_executor=executor, conversation_history=history, agent_label=AGENT, max_tool_rounds=MAX_TOOL_ROUNDS,
        stop_when=stop_when, strip_code_fence=False,
    )


def opening(batch_id: str, user_language: str = "") -> str:
    """What the orchestrator is told when it opens: the request as it is now, and the batch from the code."""
    from agents.bank_requests import read_request
    from agents.question_banks import resolve_bank
    batch = batches.store().load(batch_id)
    root = _bank_root(batch_id)
    try:
        request = read_request(resolve_bank(batch.bank_name), batch.issue, [])
        # Its text and comments, images on GitHub read into text (agents/issue_context.py, 2026-10-23).
        readable = readable_text({"number": batch.issue, "body": request.get("body"),
                                  "comments": request.get("comments")}, root)
        text = f"#{batch.issue}: {request.get('title')}\n\n{readable}"
        subs = request.get("sub_requests") or []
        if subs:
            text += "\n\nIts sub-issues: " + "; ".join(f"#{s['number']} {s['title']} ({s['state'].lower()})" for s in subs)
    except (RuntimeError, ValueError) as problem:
        text = f"(It couldn't be read from GitHub just now: {problem})"
    language = f" They write in {user_language}." if user_language.strip() else ""
    materials = names_line(root)
    plan = f"\nThe batch plan now (version {batch.plan_version}):\n{batch.plan_text}\n" if batch.plan_text else ""
    return OPENING_TEMPLATE.format(issue=batch.issue, bank=batch.bank_name, language=language, request=text,
                                   materials=f"\n{materials}\n" if materials else "", plan=plan,
                                   status=batches.describe(batches.view(batch_id)))


def _bank_root(batch_id: str) -> Optional[str]:
    """The folder of the batch's bank, None when it isn't configured here (the tools then say so)."""
    from agents.question_banks import resolve_bank
    try:
        return resolve_bank(batches.store().load(batch_id).bank_name).path
    except ValueError:
        return None


def post_attachments(batch_id: str, message: str) -> str:
    """
    Put what the person attached in `message` (agents/attachments.py's
    sources_in: an image's text, a material pointer) on the request as one
    comment, where every Planner reads it with its request, as the Concierge
    does for an issue that already exists. Only what the request doesn't carry
    yet, so a restart or a repeat posts nothing twice. Returns the note for the
    orchestrator, "" when the message attached nothing new.
    """
    from agents.attachments import sources_in
    from agents.bank_requests import read_request
    from agents.concierge import SOURCES_HEADING
    from agents.question_bank import edit_issue
    from agents.question_banks import resolve_bank
    sources = sources_in(message)
    if not sources:
        return ""
    batch = batches.store().load(batch_id)
    try:
        bank = resolve_bank(batch.bank_name)
        request = read_request(bank, batch.issue, [])
        carried = "\n".join([request.get("body") or ""] + [c.get("body") or "" for c in request.get("comments") or []])
        carried = carried.replace("\r\n", "\n")
        missing = [source for source in sources if source not in carried]
        if not missing:
            return ""
        edit_issue(batch.issue, bank_root=bank.path, comment="\n\n".join([SOURCES_HEADING] + missing))
    except (RuntimeError, ValueError) as problem:
        emit(AGENT, "attachments_not_posted", f"What the person attached couldn't go on #{batch.issue}: {problem}",
             console=False, batch_id=batch_id)
        return ATTACHMENTS_NOT_POSTED_NOTE.format(issue=batch.issue, problem=problem)
    emit(AGENT, "attachments_posted", f"What the person attached is now a comment on #{batch.issue}.",
         console=False, batch_id=batch_id, number=batch.issue)
    return ATTACHMENTS_POSTED_NOTE.format(issue=batch.issue)


# --- The conversation ------------------------------------------------------------------------------


def run_orchestrator_session(batch_id: str, backend: AgentBackend, open_with_a_turn: bool = True,
                             user_language: str = "") -> OrchestratorResult:
    """
    Talk with the person about the batch until back_to_concierge, or a
    navigation request from the interface. `open_with_a_turn`: after the
    Concierge's hand-over, the orchestrator opens with a real call (it reads the
    request and proposes the list); in a sitting of its own it greets with a
    fixed line, and the opening rides on the person's first message.
    """
    batch = batches.store().load(batch_id)
    history, responses = [], []
    executor, outcome = build_tool_executor(batch_id)
    emit(AGENT, "batch_talk", f"Talking about the batch for request #{batch.issue}.", console=False,
         batch_id=batch_id, bank_name=batch.bank_name, number=batch.issue)

    def turn(message: str):
        from agents.planning_session import _kept
        response = orchestrator_turn(backend, history, message, batch.bank_name, executor, outcome.decided)
        responses.append(response)
        reply = response.text
        if not reply.strip() and outcome.back:
            reply = "Back to the Guide: the batch goes on by itself."
            emit(AGENT, "message", reply, console=False)
        history.append({"role": "user", "content": _kept(message, response)})
        history.append({"role": "assistant", "content": reply or "(no reply)"})
        return response

    # While the talk is open, the code can give it the cross-check as a turn (agents/batch.py's THE CROSS-CHECK).
    session = current_session()
    batches.talk_opened(batch_id, session)
    _, told = batches.news_for_the_coordinator(batch, ())
    try:
        pending_opening = None
        if open_with_a_turn:
            turn(opening(batch_id, user_language))
            if outcome.back:
                return OrchestratorResult(responses, history)
        else:
            emit(AGENT, "message", GREETING.format(issue=batch.issue), console=False)
            pending_opening = True

        while True:
            message = input("You: ").strip()
            if not message:
                continue
            said = message
            request = parse_navigation_request(message)
            if request is not None:
                return OrchestratorResult(responses, history, navigation=request)
            # What the person attached goes on the request first, so the Planners get it (2026-10-23).
            note = post_attachments(batch_id, message)
            if note:
                message = f"{message}\n\n{note}"
            batch = batches.store().load(batch_id)
            news, told = batches.news_for_the_coordinator(batch, told)
            if news:
                message = f"{news}\n\n{message}"
            if pending_opening:
                message = FIRST_MESSAGE_TEMPLATE.format(opening=opening(batch_id, user_language), message=message)
                pending_opening = None
            # The code's own messages start with a mark ([PLANS], [REVIEWS]): in those turns nobody asked for anything.
            outcome.person_asked = not re.match(r"\[[A-Z ]+\]", said)
            turn(message)
            # What it did itself in this turn (start_batch) it knows from its own tool.
            _, told = batches.news_for_the_coordinator(batches.store().load(batch_id), told)
            if outcome.back:
                return OrchestratorResult(responses, history)
    finally:
        batches.talk_closed(batch_id, session)


# The check of the plans with nobody in the conversation (agents/batch.py's _coordinate): these tools only, so
# a call no one watches can read and send changes to Planners, never start, abandon or approve anything.
AUTOMATIC_TOOLS = ("read_batch", "read_batch_plan", "read_planner", "read_material", "search_materials",
                   "send_changes", "suggest_changes")
AUTOMATIC_NOTE = ("(Nobody is in this conversation: the person reads what you write on the batch's page. Say in a "
                  "line or two what you sent and why, or that the plans fit.)")


def run_plan_check(batch_id: str, backend: Optional[AgentBackend] = None) -> str:
    """
    The Coordinator's check of the plans ready so far, as one call of its own
    (no chat open: Michele, 2026-11-26, "the coordination should be automated
    unless the user intervenes"). Answers what it said, for the batch's page.
    """
    batch = batches.store().load(batch_id)
    executor, _outcome = build_tool_executor(batch_id)

    def only_these(tool_name: str, tool_input: dict) -> str:
        if tool_name not in AUTOMATIC_TOOLS:
            return f"Error: with nobody in the conversation only these tools run: {', '.join(AUTOMATIC_TOOLS)}."
        return executor(tool_name, tool_input)

    message = batches.PLAN_CHECK_TEMPLATE.format(material=batches.plan_check_material(batch_id)) + "\n\n" + AUTOMATIC_NOTE
    tools = [tool for tool in build_tools(batch.bank_name) if tool["name"] in AUTOMATIC_TOOLS]
    with use_run(f"batch #{batch.issue}", run_id=batch.orchestrator_run):
        response = (backend or make_backend()).generate(
            system_prompt=build_system_prompt(batch.bank_name), user_message=message, tools=tools,
            tool_executor=only_these, agent_label=AGENT, max_tool_rounds=MAX_TOOL_ROUNDS, strip_code_fence=False,
            emit_event="plan_check")
    return response.text.strip() or "Checked the plans."


def make_backend() -> AgentBackend:
    """Its backend, reading its model and effort from the session's settings (a test stands one in here)."""
    from agents import backend_router
    return backend_router.build_backend(agent_name=AGENT)


def hand_over(handoff: BatchHandoff) -> tuple:
    """
    The Concierge handed request `handoff.issue` to the orchestrator: the batch
    (made from the request, or the one already going), the person's screen on
    its page, then the talk, journalled under the batch's orchestrator run.
    Answers (the note the Concierge is told on its return, the responses, a
    navigation request that ended the talk or None).
    """
    try:
        batch = batches.create(handoff.bank_name, handoff.issue, pipeline=picked_pipeline())
        execute_show_page({"page": "batch", "bank_name": batch.bank_name, "number": batch.issue}, AGENT)
        with use_run(f"batch #{batch.issue}", run_id=batch.orchestrator_run):
            result = run_orchestrator_session(batch.id, make_backend(), user_language=handoff.user_language)
    except Exception as problem:
        emit("pipeline", "batch_talk_crashed", f"The talk about request #{handoff.issue} crashed: {problem}")
        return CRASHED_NOTE.format(issue=handoff.issue, error=problem), [], None
    return HANDED_BACK_NOTE.format(issue=handoff.issue), result.responses, result.navigation


def orchestrator_pipeline(batch_id: str, backend_factory: Optional[Callable] = None) -> Callable:
    """
    What a sitting started from the batch's page runs: the talk alone, ending the sitting when it ends. A batch
    with no questions yet opens with a turn: the request says what is wanted, and the list is the next thing
    (New question's Several together, 2026-12-28: it greeted, and waited to be told what it had been given).
    """

    def pipeline():
        batch = batches.store().load(batch_id)
        with use_run(f"batch #{batch.issue}", run_id=batch.orchestrator_run):
            return run_orchestrator_session(batch_id, (backend_factory or make_backend)(),
                                            open_with_a_turn=batch.state == batches.DRAFT and not batch.questions)

    return pipeline
