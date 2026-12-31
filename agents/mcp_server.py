"""
STACKER's checks as MCP tools, for a person working in their own CLI (Claude
Code, and any client that speaks MCP): the second way of using STACKER, beside
the app (docs/skills_and_tools_design.md; Michele, 2026-11-23/24).

THIS FIRST PIECE (the design note's build steps 1 and 2, 2026-11-24 night):
the code tools only, every one plain code, no model and no API key, nothing
written to a bank. A teacher in Claude Code can write or edit a question and
have it checked exactly as the app's build checks it:

- `list_banks`: the configured banks (question_banks.json), with their layout.
- `local_checks`: the Author's fields, through every check the build runs before
  the STACK-API (agents/authoring_loop.py's local_checks, the same function).
- `check_question`: STACK's render and tests, one seed per call, the display
  check and the placeholder check (StackApiClient.check_question).
- `observe_qtests`: the answers the build tries (model answers, other forms,
  near misses, named mistakes, a letter in a numeric matrix, follow-through),
  their outcomes on every variant, the problems that would fail a round, and
  the question with the steady outcomes kept as test cases.
- `display_check`: each variant rendered and read for "x - -3", "1x" and the like.
- `unreached_routes`: the routes through each PRT that no test case reaches.
- `preview`: the interactive preview (real inputs, live validation, Submit) as
  an HTML file to open in a browser.

THE CONDUCTOR (build step 4, 2026-11-25): `next_step` and `submit`
(agents/conductor.py) run the app's build from an agreed plan: the reference
desk's finder and readers, then the Author, each a subagent of the plugin
(plugin/stacker/, tools/build_plugin.py) that fetches its own step and hands
it back; our code checks each reply as the app does. `read_reference_file`
is the Author's own tool, so its instructions hold here too.

THE WHOLE APP, A SITTING (2026-11-25, evening; Michele: "make the cli have as
much of our stacker as possible"): `start_sitting` runs one sitting of the
app's own agents, on the web app's own run host, with every model call done
by the person's CLI (agents/cli_sitting.py, agents/client_models.py): the
Guide or the Planner in the main conversation, the AI author, the docs desk
and the students as the plugin's subagents. The person's commands are the
web app's buttons (`say`, `build_it`, `go_on`, `mark`, `judge`, `decide`,
`note`, `stop_sitting`); a call is done with `step`, `use_tool` and `reply`;
`wait` asks what comes next. Branch, plan file, PR, merge, description and
review mark are the app's code, unchanged. In this process no call ever
reaches a provider's API (client_models.set_client_only).

ANALYZE (2026-11-30): `analyze` takes a set of questions (a bank, part of one, a folder, a Moodle export) through
agents/bank_analysis.py a step a call: the checks a few questions at a time (each answer a progress line for
the chat), the whole set's view, the model's reading with its answers graded, the report, the guided fix on
copies. The `analyze` skill drives it.

THE PROTOCOL: JSON-RPC 2.0, one message per line on stdin/stdout, written by
hand as tools/blind_browser_mcp.py does, so no new package. Other option: the
official `mcp` Python package (one more dependency for a protocol this small).
Each tool call is answered on its own thread, so a subagent's call never waits
behind the main conversation's `wait`; one lock keeps the replies' lines whole.

To add it to Claude Code, from this project's folder:

    claude mcp add stacker -- python -m agents.mcp_server

A question is given as a file (`path`, relative to the folder the server was
started in) or as text (`xml`). STACK-API: STACK_API_URL in .env, as for the app.
"""

import json
import os
import sys
import tempfile
import threading
from typing import Callable, Optional

SERVER_NAME = "stacker"
SERVER_VERSION = "0.1"

# A student's own tools, as in the app (agents/student_view.py), on a run's passing question: what a student
# sees, never the XML.
from agents.student_view import STUDENT_TOOLS as _STUDENT_TOOLS  # noqa: E402

_QUESTION = {
    "path": {"type": "string", "description": "A question's Moodle XML file."},
    "xml": {"type": "string", "description": "The question's Moodle XML itself, instead of a path."},
}

TOOLS = [
    {"name": "list_banks",
     "description": "The question banks configured on this computer, each with its name, folder and layout.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "local_checks",
     "description": ("Check a question written as STACKER's fields (the Author's format) with every check the "
                     "app's build runs before STACK itself: the fields read, every input graded, every node "
                     "described, forbidden names, wrong argument counts, a missing +c, a mark lost with no "
                     "hint, full marks for the form alone, answers read too early, functions STACK lacks. "
                     "With no problem and `save_as`, the assembled question is written there as XML."),
     "inputSchema": {"type": "object", "properties": {
         "fields": {"type": "string", "description": "The fields, as text."},
         "fields_path": {"type": "string", "description": "A file holding the fields, instead of `fields`."},
         "existing_path": {"type": "string", "description": "The question's XML before this change, when editing one."},
         "title": {"type": "string", "description": "The question's name."},
         "plan": {"type": "string", "description": "The plan or request, for the checks a plan may allow."},
         "save_as": {"type": "string", "description": "Where to write the assembled XML when every check passes."}}}},
    {"name": "check_question",
     "description": ("STACK's own check of a question: it renders, its test cases pass on each deployed variant "
                     "(one variant per call), every variant reads well, nothing a student sees is placeholder "
                     "text. Says PASSED or FAILED, with STACK's messages."),
     "inputSchema": {"type": "object", "properties": dict(_QUESTION)}},
    {"name": "observe_qtests",
     "description": ("Try the answers the app's build tries on every variant: the model answers (they must get "
                     "full marks), other correct forms, near misses, the mistakes the tree names, a letter in a "
                     "numeric matrix, an answer times a new letter, follow-through. Returns what each got, the "
                     "problems that would fail a build round, and with `save_as` the question with the steady "
                     "outcomes kept as test cases."),
     "inputSchema": {"type": "object", "properties": {**_QUESTION, "save_as": {
         "type": "string", "description": "Where to write the question with the kept test cases."}}}},
    {"name": "display_check",
     "description": ("Render each variant (its deployed seeds, else 1 to 10) and read what a student sees for "
                     "slips: 'x - -3', '1x', '+ -', a line break before a value."),
     "inputSchema": {"type": "object", "properties": dict(_QUESTION)}},
    {"name": "unreached_routes",
     "description": "The routes through each answer tree (PRT) that no test case of the question reaches.",
     "inputSchema": {"type": "object", "properties": dict(_QUESTION)}},
    {"name": "next_step",
     "description": ("STACKER's build, run by its own code while you and its subagents write. Start a run with "
                     "an agreed plan (`plan` or `plan_path`); continue one with `run`. Says the open step and "
                     "which subagent to start; with `full`, the step's own instructions, message and ticket, for "
                     "whoever does it. Today: the reference desk, then the Author, to a question written as an "
                     "import-safe file."),
     "inputSchema": {"type": "object", "properties": {
         "run": {"type": "string", "description": "The run to continue."},
         "full": {"type": "boolean", "description": "The step's text and ticket, for whoever does the step."},
         "part": {"type": "integer", "description": "A docs reader's part, when the step is the readers'."},
         "student": {"type": "string", "description": "Which student, when the step is the students'."},
         "plan": {"type": "string", "description": "To start a run: the agreed plan, as text."},
         "plan_path": {"type": "string", "description": "To start a run: a file holding the plan."},
         "title": {"type": "string", "description": "The question's name."},
         "existing_path": {"type": "string", "description": "The question's XML when revising one."},
         "bank": {"type": "string", "description": "A configured bank's name, for its rules and STACK version; nothing is written to it."},
         "save_as": {"type": "string", "description": "Where to write the question when it passes."}}}},
    {"name": "submit",
     "description": ("Hand back the open step's result with its ticket. Checked as the app's build checks a "
                     "round; the answer is next (passed), retry (the precise error; call next_step) or stop (why)."),
     "inputSchema": {"type": "object", "required": ["run", "ticket", "result"], "properties": {
         "run": {"type": "string"},
         "ticket": {"type": "string", "description": "The ticket next_step gave for this step."},
         "part": {"type": "integer", "description": "A docs reader's part, for that reader's reply."},
         "student": {"type": "string", "description": "Which student, for that student's findings."},
         "result": {"type": "string", "description": "The step's whole reply (the Author's: the fields or a diff)."}}}},
    *[{"name": tool["name"],
       "description": tool["description"] + " (A student of a STACKER run: give the run and your name.)",
       "inputSchema": {**tool["input_schema"], "properties": {
           "run": {"type": "string"}, "student": {"type": "string"}, **tool["input_schema"]["properties"]},
           "required": ["run", "student", *tool["input_schema"].get("required", [])]}}
      for tool in _STUDENT_TOOLS],
    {"name": "read_reference_file",
     "description": ("Read one STACK reference file (a cheat-sheet, a documentation page or an example question) "
                     "by its exact path. The path 'menu' lists every document."),
     "inputSchema": {"type": "object", "required": ["path"], "properties": {
         "path": {"type": "string", "description": "e.g. 'stack-docs/Authoring/Inclusions.md', or 'menu'."}}}},
    {"name": "preview",
     "description": ("The interactive preview of a question as an HTML file: real answer boxes, live validation, "
                     "a Submit button graded by STACK. Returns the file's path, to open in a browser."),
     "inputSchema": {"type": "object", "properties": {**_QUESTION,
         "draft": {"type": "boolean", "description": "The sitting's draft under review, instead of a path or XML."},
         "question": {"type": "integer", "description": "With draft: a batch question's draft, by its number."},
         "seed": {"type": "integer", "description": "One variant, by its seed."},
         "save_as": {"type": "string", "description": "Where to write the HTML; a temporary file when left out."}}}},
    # --- Analyze a set of questions (agents/bank_analysis.py; the `analyze` skill) ---
    {"name": "analyze",
     "description": ("Analyze a bank, part of one, a folder or a Moodle export, and guide the fixes. Actions, in "
                     "order: start (choose the questions: `bank` or `path`, narrowed by `only` and `limit`), check "
                     "(runs on in the background; call again until done; each answer is a progress line), bank_view, "
                     "organize and organize_apply (the bank organizer's groups; groups shows or takes them as text), "
                     "review_batches and review_apply (the model's reading, its answers graded on STACK), judge and judge_apply (a second opinion on the marks disputed), group_review and "
                     "group_review_apply (each group reviewed: a sequence in order, or a set), gaps_brief and gaps_apply, "
                     "study and study_apply (the whole set as teaching, after the group reviews), summary, "
                     "report (the same as a page, report.html), then the guided fix: finding, working_copy, recheck, decide, finish. Also runs and status. "
                     "Nothing reaches a bank: `finish` gives a file of the fixed questions."),
     "inputSchema": {"type": "object", "required": ["action"], "properties": {
         "action": {"type": "string", "enum": ["start", "runs", "status", "check", "stop", "bank_view", "review_batches",
                                               "review_apply", "summary", "report", "finding", "working_copy", "recheck",
                                               "decide", "finish", "gaps_brief", "gaps_apply", "study",
                                               "study_apply", "judge", "judge_apply", "organize",
                                               "organize_apply", "groups", "group_review", "group_review_apply",
                                               "handover_preview", "handover"]},
         "run": {"type": "string", "description": "The run's name, from start (every action but start and runs)."},
         "bank": {"type": "string", "description": "start: a bank's name (configured, 'open bank', or a community one)."},
         "path": {"type": "string", "description": ("start: a bank's clone, a folder of .xml files or one file "
                                                    "(a Moodle export is split). working_copy, recheck, decide: "
                                                    "the question's path in the run ('*' with decide: all of "
                                                    "the finding's questions).")},
         "only": {"type": "array", "items": {"type": "string"},
                  "description": "start: keep the questions whose path matches one of these (a glob or a folder)."},
         "limit": {"type": "integer", "description": "start: at most this many questions."},
         "count": {"type": "integer", "description": "review_apply: replies this call (default 10)."},
         "wait": {"type": "integer", "description": "check: seconds to wait for news (default 60); the check goes on in the background."},
         "workers": {"type": "integer", "description": "check: questions at once (default: up to 16 on a local STACK-API, 2 on another)."},
         "max_seeds": {"type": "integer", "description": "start: at most this many variants a question, `every` included (default: all)."},
         "every": {"type": "boolean", "description": "check: the other random variants too, of the questions that passed on the first two. Only if the person wants it."},
         "size": {"type": "integer", "description": "review_batches: questions a batch (default: split so up to 10 subagents read at once)."},
         "describe": {"type": "string", "enum": ["none", "missing", "all"],
                      "description": ("review_batches: the same reading writes description files: for the questions "
                                      "without one, for all, or none (the default).")},
         "by": {"type": "string", "description": "review_apply: the model that wrote the replies."},
         "finding": {"type": "string", "description": "finding, decide: its id (F1, F2...)."},
         "choice": {"type": "string", "enum": ["batch", "fixed", "skipped", "later", "not_for_this_course"],
                    "description": "decide: batch, fix it in the batch the analysis hands over; or fixed, skipped, later, not_for_this_course."},
         "note": {"type": "string", "description": "decide: the person's words, kept with the decision."},
         "reset": {"type": "boolean", "description": "working_copy: start again from the original."},
         "outline": {"type": "string", "description": "organize, gaps_brief, study: the course's outline, a file's path or the text."},
         "text": {"type": "string", "description": "groups: the person's edited groups, in the format `groups` shows."},
         "how": {"type": "string", "enum": ["list", "export", "copy", "replies", "gaps"],
                 "description": ("finish: export, the fixed questions in one file; copy, over the originals, only "
                                 "for files the person pointed at and only on their own word.")}}}},
    # --- The whole app, a sitting (agents/cli_sitting.py) ---
    {"name": "start_sitting",
     "description": ("Start a sitting of STACKER's own agents, the app's whole road, with you doing their model "
                     "calls: road new (a question written with the Planner, in a bank), change (a question on the "
                     "bank's main), draft (carry on an open draft), guide (the Guide's conversation, any bank). "
                     "Branches, PRs and the merge are the app's own; only the person's `decide` adds a question. "
                     "Answers what comes next."),
     "inputSchema": {"type": "object", "required": ["road"], "properties": {
         "road": {"type": "string", "enum": ["new", "change", "draft", "guide"]},
         "bank": {"type": "string", "description": "A configured bank's name (list_banks); not for guide."},
         "description": {"type": "string", "description": "The person's first message: new, what the question "
                                                          "should do; change, what should change; else optional."},
         "category": {"type": "string", "description": "new: the folders it goes in, e.g. 'algebra/linear'."},
         "path": {"type": "string", "description": "change and draft: the question's path (bank_overview)."},
         "branch": {"type": "string", "description": "draft: the draft's branch (bank_overview)."}}}},
    {"name": "bank_overview",
     "description": "A bank's questions on main and its open drafts (each draft's branch), as the app lists them.",
     "inputSchema": {"type": "object", "required": ["bank"], "properties": {"bank": {"type": "string"}}}},
    {"name": "say",
     "description": "The person's own words, as they wrote them, to the agent waiting for them. Answers what comes next.",
     "inputSchema": {"type": "object", "required": ["text"], "properties": {"question": {"type": "integer", "description": "A batch question's number, for its own conversation; none: yours."}, "text": {"type": "string"}}}},
    {"name": "build_it",
     "description": "The person's Build it, while planning: the plan is locked in and the build starts.",
     "inputSchema": {"type": "object", "properties": {"question": {"type": "integer", "description": "A batch question's number, for its own conversation; none: yours."}}}},
    {"name": "go_on",
     "description": "The person's Continue, at the pause before a build round.",
     "inputSchema": {"type": "object", "properties": {"question": {"type": "integer", "description": "A batch question's number, for its own conversation; none: yours."}}}},
    {"name": "mark",
     "description": ("The person's answer to one mark of the open review: intended (STACK's mark is right) or bug "
                     "(the grading is wrong); \"\" undoes it."),
     "inputSchema": {"type": "object", "required": ["testcase", "prt", "verdict"], "properties": {"question": {"type": "integer", "description": "A batch question's number, for its own conversation; none: yours."}, 
         "testcase": {"type": "string"}, "prt": {"type": "string"},
         "verdict": {"type": "string", "enum": ["intended", "bug", ""]}}}},
    {"name": "judge",
     "description": ("The person's verdict on a student's finding (F1, F2, ...) in the open review: defect or "
                     "not_a_defect; \"\" goes back to the Planner's."),
     "inputSchema": {"type": "object", "required": ["finding", "verdict"], "properties": {"question": {"type": "integer", "description": "A batch question's number, for its own conversation; none: yours."}, 
         "finding": {"type": "string"}, "verdict": {"type": "string", "enum": ["defect", "not_a_defect", ""]}}}},
    {"name": "decide",
     "description": ("The person's own review decision, only when they give it: add (Add to bank: merged into the "
                     "bank's main), keep (stays a draft), discard (the draft is deleted). `anyway`: add although "
                     "some of its own tests fail, after the person was told which."),
     "inputSchema": {"type": "object", "required": ["choice"], "properties": {"question": {"type": "integer", "description": "A batch question's number, for its own conversation; none: yours."}, 
         "choice": {"type": "string", "enum": ["add", "keep", "discard"]}, "anyway": {"type": "boolean"}}}},
    {"name": "note",
     "description": "The person's note to the AI author or the Planner while a build runs, read at its next step.",
     "inputSchema": {"type": "object", "required": ["to", "text"], "properties": {"question": {"type": "integer", "description": "A batch question's number, for its own conversation; none: yours."}, 
         "to": {"type": "string", "enum": ["author", "planner"]}, "text": {"type": "string"}}}},
    {"name": "stop_sitting",
     "description": "The person's Stop: the sitting ends after the step it is in; its draft stays on its branch.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "batch",
     "description": ("A batch (one request, several questions, a Planner each, the Coordinator), with the batch "
                     "page's controls, all the person's own: open or create (by bank and request issue), start, "
                     "view, approve (positions, or every plan ready), release, resume, hand_back, "
                     "send_suggestions, stop_waiting, add_again, abandon, talk (a conversation with the Coordinator); "
                     "the batch plan: plan (show it), save_plan (the person's edit), approve_plan (as last shown); "
                     "sources (the documents it works from); coordination (the Coordinator's own changes on or off)."),
     "inputSchema": {"type": "object", "required": ["action"], "properties": {
         "action": {"type": "string", "enum": ["open", "create", "start", "view", "approve", "release", "resume",
                                               "hand_back", "send_suggestions", "stop_waiting", "add_again",
                                               "abandon", "talk", "plan", "save_plan", "approve_plan", "sources",
                                               "coordination"]},
         "text": {"type": "string", "description": "save_plan: the batch plan as the person edited it."},
         "materials": {"type": "array", "items": {"type": "string"}, "description": "sources: the documents, by name."},
         "on": {"type": "boolean", "description": "coordination: the Coordinator's own changes on or off."},
         "bank": {"type": "string"}, "issue": {"type": "integer", "description": "The request's issue number."},
         "positions": {"type": "array", "items": {"type": "integer"}, "description": "Question numbers."},
         "category": {"type": "string", "description": "start: where its new questions go."},
         "delete_drafts": {"type": "boolean"}, "close_issues": {"type": "boolean"}}}},
    {"name": "add_material",
     "description": ("Make a file the person pointed at one of their materials, so the Coordinator and the Planners "
                     "can read it: private on this computer, or shared in a bank (a commit to its main). Not an image: "
                     "write its text into a .md file and add that."),
     "inputSchema": {"type": "object", "required": ["path"], "properties": {
         "path": {"type": "string"}, "shared": {"type": "boolean"}, "bank": {"type": "string"}}}},
    {"name": "look",
     "description": "One question of the batch as its own conversation shows it: its Planner's last words, its review.",
     "inputSchema": {"type": "object", "required": ["question"], "properties": {"question": {"type": "integer"}}}},
    {"name": "wait",
     "description": ("What comes next: for the main conversation (for='main', the default), or for whoever waits "
                     "on a call's tool (for=that call)."),
     "inputSchema": {"type": "object", "properties": {"for": {"type": "string"}}}},
    {"name": "step",
     "description": ("One model call of the sitting, as its doer reads it: instructions, message, tools. `full`: "
                     "everything, also what the main conversation was given before."),
     "inputSchema": {"type": "object", "required": ["call"], "properties": {
         "call": {"type": "string"}, "full": {"type": "boolean"}}}},
    {"name": "use_tool",
     "description": "Use one of a call's own tools (the step lists them), run by STACKER's code as in the app.",
     "inputSchema": {"type": "object", "required": ["call", "name"], "properties": {
         "call": {"type": "string"}, "name": {"type": "string"},
         "input": {"type": "object", "description": "The tool's input, as its schema in the step says."}}}},
    {"name": "reply",
     "description": "A call's whole reply, which ends it. Answers what comes next for whoever handed it in.",
     "inputSchema": {"type": "object", "required": ["call", "text"], "properties": {
         "call": {"type": "string"}, "text": {"type": "string"}}}},
]


class ToolError(Exception):
    """A tool's failure, said in words to the person's model."""


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError as exc:
        raise ToolError(f"Couldn't read {path}: {exc.strerror or exc}") from exc


def _write(path: str, text: str) -> str:
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return os.path.abspath(path)


def _question(args: dict) -> str:
    """The question's XML, from `xml` or `path`."""
    if (args.get("xml") or "").strip():
        return args["xml"]
    if args.get("path"):
        return _read(args["path"])
    raise ToolError("Give the question as `path` (a Moodle XML file) or `xml` (its text).")


def _default_client():
    from agents.stack_api_client import StackApiClient
    return StackApiClient()


# --- the tools ------------------------------------------------------------------------------------

def _list_banks(args: dict, client) -> str:
    from agents.question_banks import list_known_banks
    banks = list_known_banks()
    if not banks:
        return "No bank is configured (question_banks.json, or QUESTION_BANK_ROOT in .env)."
    return "\n".join(f"- {b.name}: {b.path} ({b.layout})" for b in banks)


def _local_checks(args: dict, client) -> str:
    from agents.authoring_loop import local_checks
    fields = args.get("fields") or (_read(args["fields_path"]) if args.get("fields_path") else "")
    if not fields.strip():
        raise ToolError("Give the fields as `fields` (text) or `fields_path` (a file).")
    existing_xml = _read(args["existing_path"]) if args.get("existing_path") else ""
    existing_fields = ""
    if existing_xml:
        from agents.question_fields_bridge import render_fields_view
        from agents.question_model import parse_question_xml
        existing_fields = render_fields_view(parse_question_xml(existing_xml))
    xml, problems = local_checks(fields, existing_fields, args.get("plan", ""), existing_xml,
                                 args.get("title") or "Question", client)
    if problems:
        return "FAILED, before STACK:\n" + "\n".join(f"- {p}" for p in problems)
    said = "PASSED every check before STACK. Next: check_question, then observe_qtests."
    if args.get("save_as") and xml:
        said += f"\nThe question, as XML: {_write(args['save_as'], xml)}"
    return said


def _check_question(args: dict, client) -> str:
    result = client.check_question(_question(args))
    if result.connection_error:
        raise ToolError(f"STACK couldn't be reached: {result.connection_error}")
    lines = [("PASSED" if result.passed else "FAILED") + (":" if result.messages else ".")]
    lines += [f"- {m}" for m in result.messages]
    if result.observations:
        lines.append("Test cases expecting less than full marks whose outcome differed (judge each: the test "
                     "or the grading is wrong):")
        lines += [f"- {o}" for o in result.observations]
    return "\n".join(lines)


def _observe_qtests(args: dict, client) -> str:
    from agents.qtest_observation import observe_qtests
    observation = observe_qtests(_question(args), client)
    if not observation.observed:
        raise ToolError("STACK didn't answer (is the STACK-API running?), or the question has no input with "
                        "a model answer and no answer tree.")
    lines = []
    if observation.problems:
        lines.append("PROBLEMS (each fails a round in the app's build):")
        lines += [f"- {p}" for p in observation.problems]
    else:
        lines.append("No problem.")
    if observation.table:
        lines.append(observation.table)
    if args.get("save_as"):
        lines.append(f"The question with {len(observation.kept)} kept test case(s): "
                     f"{_write(args['save_as'], observation.xml)}")
    return "\n".join(lines)


def _display_check(args: dict, client) -> str:
    from agents.display_check import display_problems
    from agents.stack_api_client import _DEPLOYED_SEED, CHECK_SEEDS
    xml = _question(args)
    seeds = _DEPLOYED_SEED.findall(xml) or [str(n) for n in range(1, CHECK_SEEDS + 1)]
    problems = display_problems(xml, client, seeds)
    if not problems:
        return f"Every variant reads well ({len(seeds)} rendered)."
    return f"On {len(seeds)} variants:\n" + "\n".join(f"- {p}" for p in problems)


def _unreached_routes(args: dict, client) -> str:
    from agents.answer_probes import unreached_routes
    routes = unreached_routes(_question(args), set())
    return ("No test case reaches:\n" + "\n".join(f"- {r}" for r in routes)) if routes else \
        "Every route has a test case reaching it."


def _preview(args: dict, client) -> str:
    from ui.interactive_preview import build_interactive_preview_html
    if args.get("draft"):
        from agents import cli_sitting
        xml = cli_sitting.draft_xml(args.get("question"))
        if not xml:
            raise ToolError("The sitting has no draft to show yet.")
        args = {**args, "xml": xml}
    html = build_interactive_preview_html(_question(args), seed=args.get("seed"))
    path = args.get("save_as") or os.path.join(tempfile.mkdtemp(prefix="stacker-preview-"), "preview.html")
    return f"The preview: {_write(path, html)} (open it in a browser; STACK grades each Submit)."


def _next_step(args: dict, client) -> str:
    from agents import conductor
    try:
        full = bool(args.get("full"))
        if args.get("run"):
            return conductor.next_step(args["run"], args.get("part"), full=full, student=args.get("student", "")).text
        plan = args.get("plan") or (_read(args["plan_path"]) if args.get("plan_path") else "")
        existing = _read(args["existing_path"]) if args.get("existing_path") else ""
        state = conductor.start(plan, args.get("title", ""), existing, args.get("bank", ""), args.get("save_as", ""))
        return conductor.next_step(state["run"], full=full).text
    except (conductor.ConductorError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


def _submit(args: dict, client) -> str:
    from agents import conductor
    try:
        answer = conductor.submit(args.get("run", ""), args.get("ticket", ""), args.get("result", ""),
                                  client_factory=lambda: client, part=args.get("part"),
                                  student=args.get("student", ""))
    except conductor.ConductorError as exc:
        raise ToolError(str(exc)) from exc
    return f"{answer.verdict.upper()}: {answer.text}"


def _student_tool(name: str):
    def run_it(args: dict, client) -> str:
        from agents import conductor
        given = {key: value for key, value in args.items() if key not in ("run", "student")}
        try:
            return conductor.student_tool(args.get("run", ""), args.get("student", ""), name, given, lambda: client)
        except conductor.ConductorError as exc:
            raise ToolError(str(exc)) from exc
    return run_it


def _analyze(args: dict, client) -> str:
    """One step of an analysis (agents/bank_analysis.py's `step`, shared with its command); refusals in words."""
    from agents import bank_analysis as a
    try:
        return a.step(args, client)
    except a.AnalyzeError as problem:
        raise ToolError(str(problem)) from problem


def _read_reference_file(args: dict, client) -> str:
    from agents.reference_loader import read_on_demand_file
    return read_on_demand_file(args.get("path", ""))


def _sitting(action: Callable) -> Callable:
    """A sitting tool (agents/cli_sitting.py): its refusals go back in words, as every tool's do."""
    def run_it(args: dict, client) -> str:
        from agents import cli_sitting, client_models
        try:
            return action(cli_sitting, args)
        except (cli_sitting.SittingError, client_models.CallError) as problem:
            raise ToolError(str(problem)) from problem
    return run_it


_SITTING_HANDLERS = {
    "start_sitting": lambda s, a: s.start(a.get("road", ""), a.get("bank", ""), a.get("path", ""),
                                          a.get("description", ""), a.get("category", ""), a.get("branch", "")),
    "bank_overview": lambda s, a: s.bank_overview(a.get("bank", "")),
    "say": lambda s, a: s.say(a.get("text", ""), a.get("question")),
    "build_it": lambda s, a: s.build_it(a.get("question")),
    "go_on": lambda s, a: s.go_on(a.get("question")),
    "mark": lambda s, a: s.mark(str(a.get("testcase", "")), str(a.get("prt", "")), a.get("verdict", ""),
                                a.get("question")),
    "judge": lambda s, a: s.judge(str(a.get("finding", "")), a.get("verdict", ""), a.get("question")),
    "decide": lambda s, a: s.decide(a.get("choice", ""), bool(a.get("anyway")), a.get("question")),
    "note": lambda s, a: s.note(a.get("to", ""), a.get("text", ""), a.get("question")),
    "batch": lambda s, a: s.batch(a.get("action", ""), a.get("bank", ""), a.get("issue") or 0, a.get("positions"),
                                  a.get("category", ""), bool(a.get("delete_drafts")), bool(a.get("close_issues")),
                                  a.get("text", ""), a.get("materials"), a.get("on")),
    "look": lambda s, a: s.look(a.get("question") or 0),
    "add_material": lambda s, a: s.add_material(a.get("path", ""), a.get("bank", ""), bool(a.get("shared"))),
    "stop_sitting": lambda s, a: s.stop(),
    "wait": lambda s, a: s.wait(a.get("for", "main")),
    "step": lambda s, a: s.step(a.get("call", ""), bool(a.get("full", True))),
    "use_tool": lambda s, a: s.tool(a.get("call", ""), a.get("name", ""), a.get("input") or {}),
    "reply": lambda s, a: s.reply(a.get("call", ""), a.get("text", "")),
}


HANDLERS: dict = {
    "list_banks": _list_banks,
    "local_checks": _local_checks,
    "check_question": _check_question,
    "observe_qtests": _observe_qtests,
    "display_check": _display_check,
    "unreached_routes": _unreached_routes,
    "preview": _preview,
    "next_step": _next_step,
    "submit": _submit,
    "read_reference_file": _read_reference_file,
    "analyze": _analyze,
    **{tool["name"]: _student_tool(tool["name"]) for tool in _STUDENT_TOOLS},
    **{name: _sitting(action) for name, action in _SITTING_HANDLERS.items()},
}
assert set(HANDLERS) == {tool["name"] for tool in TOOLS}


def call_tool(name: str, arguments: dict, client_factory: Callable = _default_client) -> tuple:
    """(content, failed) for one tool call: any failure goes back in words, never as a crash."""
    handler = HANDLERS.get(name)
    if handler is None:
        return [{"type": "text", "text": f"There is no tool '{name}'. Tools: {', '.join(HANDLERS)}."}], True
    try:
        return [{"type": "text", "text": handler(arguments or {}, client_factory())}], False
    except ToolError as exc:
        return [{"type": "text", "text": str(exc)}], True
    except Exception as exc:  # noqa: BLE001 - the person's model hears what went wrong, the server stays up
        first = (str(exc).splitlines() or [type(exc).__name__])[0][:300]
        return [{"type": "text", "text": f"That didn't work: {type(exc).__name__}: {first}"}], True


def handle(message: dict, client_factory: Callable = _default_client) -> Optional[dict]:
    """The reply to one JSON-RPC message, or None for a notification."""
    method, ident = message.get("method"), message.get("id")
    if method == "initialize":
        version = (message.get("params") or {}).get("protocolVersion", "2025-03-26")
        return {"jsonrpc": "2.0", "id": ident, "result": {
            "protocolVersion": version, "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params") or {}
        content, failed = call_tool(params.get("name", ""), params.get("arguments") or {}, client_factory)
        return {"jsonrpc": "2.0", "id": ident, "result": {"content": content, "isError": failed}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": ident, "result": {}}
    if ident is not None:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"unknown method {method}"}}
    return None  # a notification needs no answer


def main() -> int:
    # The project's .env (STACK_API_URL and the rest), as the app loads it.
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    except ImportError:
        pass
    # No model call in this process ever reaches a provider: the person's CLI does them all
    # (agents/client_models.py), so their API keys are never used from here.
    from agents.client_models import set_client_only
    set_client_only()
    stdout = sys.stdout.buffer
    # Stdout is the protocol's: anything else printed (the progress log's console lines, a library's
    # warning) goes to stderr, where the CLI shows it as the server's log, or one stray line breaks the session.
    sys.stdout = sys.stderr
    write_lock = threading.Lock()

    def answer(message: dict) -> None:
        reply = handle(message)
        if reply is not None:
            with write_lock:  # one reply's line at a time, whole
                stdout.write((json.dumps(reply) + "\n").encode("utf-8"))
                stdout.flush()

    for raw in sys.stdin.buffer:
        if not raw.strip():
            continue
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            message = None
        if message is None:
            with write_lock:
                stdout.write((json.dumps({"jsonrpc": "2.0", "id": None,
                                          "error": {"code": -32700, "message": "not JSON"}}) + "\n").encode("utf-8"))
                stdout.flush()
        elif message.get("method") == "tools/call":
            # On its own thread: a sitting's `wait` may wait a while, and a subagent's call must not queue behind it.
            threading.Thread(target=answer, args=(message,), daemon=True).start()
        else:
            answer(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
