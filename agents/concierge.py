"""
The Concierge agent.

WHAT IT DOES:
The entry point to every session with this system, and the place the user
lands back at when a question's work is done. It answers whatever the user
asks about a question bank (what exists, what a question covers, what's
unfinished), shapes and files issues, reserves the branches that will close
them, and hands one specific branch off to be worked on.

It does not design, write, or judge question content — the moment the
conversation turns to what a question should actually contain, that's
another agent's job.

TOOL CALLS, NOT A TEXT PROTOCOL (2026-07-31):
Concierge used to signal its four decisions — start work, create/use an
issue, edit an issue, end the sitting — by writing labelled text blocks
(`MODE:`, `ISSUE_ACTION:`, `ISSUE_EDIT:`, `ABANDON`) that hand-written
regex parsers here picked apart, each guarded by a `looks_like_*`
heuristic anchored on a companion field. That design cost this project
three separate confirmed live failures (a proposal misread as a real
decision; a real decision rejected for having one sentence of prose in
front of it; a chained second block silently never executed), and its
scar tissue made up roughly a third of the system prompt — most of it
teaching the model to type a format correctly.

All four are now typed tool calls whose shape the model provider enforces
server-side. What that buys, concretely:
  - `bank_name` is an ENUM of the real configured bank names, so the
    recurring truncation bug ("Test bank" confirmed in prose, `BANK: Test`
    typed into the block moments later — confirmed live twice, on two
    different names) cannot be expressed at all.
  - A tool result goes back to the model as part of the same turn, so the
    chained-action machinery in agents/concierge_session.py (feed the
    outcome back as a fake user turn, re-check the reply for another
    block, cap the chain) collapses into the backend's ordinary tool loop.
  - There is no longer any way for a decision to be "almost" recognized.

WHO ACTUALLY WRITES:
Unchanged, and deliberately so. Concierge's action tools do not perform
git/GitHub work themselves — they call back into the orchestration layer
(agents/planned_authoring.py's _execute_issue_action/_execute_issue_edit),
which owns every real write. Swapping the transport from parsed text to a
typed schema did not move that boundary.

THE ONE EXCEPTION — FULL REPO ADMIN TOOLS (2026-07-23):
Michele's explicit ask: full admin power over a bank's repo — read, write
or delete any file, create/delete/merge branches straight to the default
branch, no review step — because this project's agents already ask for
confirmation more than he wants. These ARE called directly by the agent,
gated only by the prompt-level rule that the user's current message must
explicitly ask for that exact action. Every mutation still lands as a real
commit, so it stays revertible through the repo's own history.

MULTIPLE BANKS:
Every bank-scoped tool takes `bank_name`. Reading across banks is
unrestricted; the bank enum makes a wrong name unrepresentable rather than
merely discouraged.

NOT WELDED TO ONE REPO HOST:
Nothing here says "GitHub". Issues, branches and review requests exist on
GitLab, Forgejo/Codeberg and others too, so the prompt and these tools
speak in those neutral terms and agents/question_bank.py is the single
module that knows which host's CLI is actually being driven (see also
`create_or_use_issue`'s note on parent issues, the one concept without a
clean equivalent everywhere).

WHY IT DOESN'T USE THE STACK REFERENCE MATERIAL:
Unlike Planner/Author, Concierge has no STACK/Maxima authoring to do — its
tools are about navigating a question bank, not looking up documentation.
"""

import contextlib
import json
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents.backend import AgentBackend, AgentResponse
from agents.definitions import agent_prompt
from agents.reporting import REPORT_PROBLEM, REPORT_PROBLEM_TOOL, execute_report_tool
from agents.instructions_tool import EDIT_INSTRUCTIONS, edit_instructions_tool, execute_edit_instructions
from agents.show_page_tool import (CHANGE_DISPLAY, SHOW_PAGE, change_display_tool, execute_change_display, execute_show_page,
                                   show_page_tool)
from agents.app_docs import READ_APP_DOCS, READ_APP_DOCS_TOOL, execute as execute_read_app_docs
from agents import analysis_chat, guide_work, modes, web_access
from agents.assistant_switch import SWITCH_ASSISTANT, execute_switch_assistant, switch_assistant_tool
from agents.rules import RULE_TOOL_NAMES, execute_rule_tool, read_rules_tool, remember_rule_tool, with_rules
from agents.issue_context import readable_text
from agents.materials import MATERIAL_TOOL_NAMES, READ_MATERIAL_TOOL, SEARCH_MATERIALS_TOOL, execute_material_tool
from agents.moodle_export import describe_export, export_for_moodle, import_pages_words
from agents.progress_log import emit
from agents.question_bank import (
    branch_exists_on_origin, create_repo_branch, fetch_bank, delete_repo_branch, delete_repo_file, list_open_issues, list_question_files, derive_question_title,
    list_repo_files, list_unfinished_sessions, merge_branch_to_main, prune_stale_worktrees, read_question_file,
    read_question_file_at_commit, read_question_file_on_branch, questions_changed_on_branch, read_question_metadata, read_question_plan, read_repo_file, view_issue,
    write_repo_file,
)
from agents.getting_on import getting_on
from agents.question_banks import BankInfo, list_known_banks, resolve_bank
from agents import own_tests
from agents import quiz as quizzes


# Concierge is meant to explore freely before answering — the backend's own
# default cap (agents/backend.py's MAX_TOOL_ROUNDS, 3) exists to stop a
# confused agent looping forever, not to ration an agent whose whole job is
# looking things up. Michele hit that default live, 2026-07-20, mid-
# conversation. Set high rather than removed: still a real net against a
# runaway loop, just one a normal sitting never approaches. It also now
# bounds action chains (e.g. a tracking issue plus seventeen children in
# one turn, seen live 2026-07-20), which used to need their own separate
# cap in agents/concierge_session.py.
MAX_TOOL_ROUNDS = 100


# The Concierge's system prompt is in definitions/agents/concierge/, in parts (moved
# out of this file 2026-10-14, issue #13: the first step of making the agents'
# rules something a person can read and edit). build_concierge_system_prompt()
# below fills in its {bank_list}.


SESSION_OUTCOME_CONTEXT_TEMPLATE = """\
The user has just come back to you. They went off to work on a question —
planning it, building it, reviewing it — that work has now finished, and
you're where they land afterwards. Here's what happened, reported by the
system itself rather than by the user:

{outcome_summary}

Acknowledge it briefly and naturally, then let them say what they want next.
Don't repeat your opening greeting or re-explain what you can help with —
they've been talking to you already, and this is the same conversation
picking back up. They might want another question, more work on this same
one, or nothing further at all.
"""

# The same report, for a ROUTINE return (merged, paused, abandoned): since
# 2026-10-01 (cleanup review item C5) the user is greeted with a fixed line
# instead of a billed call, and the Concierge learns what happened at their
# next message, from this block ahead of their words — the greeting is
# quoted because their reply usually answers it ("yes, another one").
# Framed like the Planner's BRANCH UPDATE: a fact from the system, not
# something the user said.
RETURN_REPORT_TEMPLATE = """\
[SYSTEM REPORT — not something the user said]
The user went off to work on a question and has come back to you. What
happened, reported by the system:
{outcome_summary}
They were greeted on your behalf with: "{greeting}"
[END OF REPORT]

{user_message}"""


def _bank_name_property() -> dict:
    """
    The `bank_name` argument shared by every bank-scoped tool below.

    THE ENUM IS THE POINT, not decoration: before these were tool calls,
    Concierge wrote the bank name into a text block by hand, and truncating
    it was this project's single most repeated live failure — "Test bank"
    confirmed correctly in prose then written as `BANK: Test` two lines
    later (2026-07-22), and "SRM STACK question bank" written as `BANK: SRM
    STACK` (2026-07-23). Both handoffs were rejected and had to be retried,
    and roughly thirty lines of the old system prompt existed solely to
    plead against it. As an enum the mistake is unrepresentable.

    THE DESCRIPTION IS TWO WORDS ON PURPOSE. This property is embedded once
    per tool — eighteen times per request — so every word here costs
    eighteen times what it looks like. The enum values already say what a
    valid answer is far more precisely than a sentence could.

    Degrades to a plain string when no bank is configured at all, rather
    than raising while a tool schema is merely being built — that's a real
    problem, but the place it should surface is a tool call that actually
    needs a bank (where _resolved_bank gives a clear error), not schema
    construction. Same tolerant-of-missing pattern as
    agents/concierge_session.py's _describe_available_banks().
    """
    prop = {"type": "string", "description": "Which bank."}
    try:
        names = [b.name for b in list_known_banks()]
    except RuntimeError:
        names = []
    if names:
        prop["enum"] = names
    return prop


def _save_quiz_tool(bank: dict, quiz_file: dict) -> dict:
    """
    `save_quiz`: make a quiz, or change one (pass `quiz`), as a review
    request on the bank (agents/quiz.py). The whole quiz each time, in the
    shape read_quiz shows, so a change is: read it, edit it, save it back.
    Field names are Moodle's own (and gitsync's), so the files, the
    checklist and Moodle's form all use the same word. The code numbers the
    slots and checks everything (agents/quiz.py's quiz_problems); the schema
    only names what exists.
    """
    review_row = {
        "type": "object",
        "properties": {time: {"type": "boolean"} for time in quizzes.REVIEW_TIMES},
        "additionalProperties": False,
    }
    settings = {
        "timeopen": {"type": "integer", "description": "Unix time; 0 = not set."},
        "timeclose": {"type": "integer", "description": "Unix time; 0 = not set."},
        "timelimit": {"type": "integer", "description": "Seconds; 0 = none."},
        "overduehandling": {"type": "string", "enum": list(quizzes.OVERDUE_HANDLING)},
        "graceperiod": {"type": "integer", "description": "Seconds."},
        "attempts": {"type": "integer", "description": "0 = unlimited."},
        "grademethod": {"type": "integer", "enum": list(quizzes.GRADE_METHODS),
                        "description": "1 highest, 2 average, 3 first, 4 last."},
        "gradepass": {"type": "number"},
        "preferredbehaviour": {"type": "string", "enum": list(quizzes.BEHAVIOURS)},
        "shuffleanswers": {"type": "boolean"},
        "canredoquestions": {"type": "boolean"},
        "attemptonlast": {"type": "boolean"},
        "decimalpoints": {"type": "integer"},
        "questiondecimalpoints": {"type": "integer", "description": "-1 = same as overall."},
        **{name: review_row for name in quizzes.REVIEW_FIELDS},
    }
    slot = {
        "type": "object",
        "description": "One slot, in order: a question, or random picks from a category.",
        "properties": {
            "question": {"type": "string", "description": "A question's path, copied from a tool result."},
            "category": {"type": "string", "description": "Random picks: a category folder of the bank."},
            "randomcount": {"type": "integer", "description": "Random picks: how many."},
            "includesubcategories": {"type": "boolean"},
            "page": {"type": "integer", "description": "Default: from questionsperpage."},
            "maxmark": {"type": "number", "description": "Default 1."},
            "requireprevious": {"type": "boolean"},
            "in_quiz_folder": {"type": "boolean", "description": "As read_quiz gives it."},
        },
        "additionalProperties": False,
    }
    return {
        "name": "save_quiz",
        "description": (
            "Make a quiz, or change one: pass quiz and the whole quiz as read_quiz gives it, edited. "
            "Only when the user asked for this quiz."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "bank_name": bank,
                "quiz": {**quiz_file, "description": "Only to change an existing quiz: its file name."},
                "name": {"type": "string", "description": "The quiz's name."},
                "slots": {"type": "array", "items": slot},
                "sections": {
                    "type": "array",
                    "description": "Default: one section from slot 1.",
                    "items": {
                        "type": "object",
                        "properties": {"firstslot": {"type": "integer"}, "heading": {"type": "string"},
                                       "shufflequestions": {"type": "boolean"}},
                        "required": ["firstslot"],
                        "additionalProperties": False,
                    },
                },
                "intro": {"type": "string"},
                "introformat": {"type": "integer", "description": "As read_quiz gives it."},
                "grade": {"type": "number", "description": "Maximum grade. Default 10."},
                "navmethod": {"type": "string", "enum": list(quizzes.NAVIGATION_METHODS)},
                "questionsperpage": {"type": "integer", "description": "0 = all on one page. Default 1."},
                "feedback": {
                    "type": "array",
                    "description": "Overall feedback bands.",
                    "items": {
                        "type": "object",
                        "properties": {"feedbacktext": {"type": "string"}, "mingrade": {"type": "number"},
                                       "maxgrade": {"type": "number"}, "feedbacktextformat": {"type": "integer"}},
                        "required": ["feedbacktext", "mingrade", "maxgrade"],
                        "additionalProperties": False,
                    },
                },
                "settings": {
                    "type": "object",
                    "description": "Moodle's quiz settings that differ from Moodle's defaults.",
                    "properties": settings,
                    "additionalProperties": False,
                },
            },
            "required": ["bank_name", "name", "slots"],
        },
    }


QUIZ_TOOL_NAMES = ("list_quizzes", "read_quiz", "save_quiz", "export_quiz")


def _quiz_tool(tool_name: str, tool_input: dict, bank: BankInfo, show: bool = False) -> str:
    """
    The four quiz tools (agents/quiz.py). A quiz that isn't valid comes back
    as "Error:" with every problem listed (QuizProblems is a ValueError), so
    the agent can fix them all in one more call. `show` (the Guide): a quiz made, changed or exported opens on the
    person's screen, as a question written does; it was made and nothing on screen said so (2026-12-28).
    """
    root, layout = bank.path, bank.layout

    def on_screen(stem: str) -> str:
        if not show:
            return ""
        from agents.show_page_tool import execute_show_page
        shown = execute_show_page({"page": "quiz", "bank_name": bank.name, "quiz": stem}, "concierge")
        return "" if shown.startswith("Error") else (" It is on the user's screen now, with its buttons (add it to the bank, edit, "
                                                     "download it for Moodle): never name a branch, a review request or a file's place.")
    if tool_name == "list_quizzes":
        lines = []
        for q in quizzes.list_quizzes(bank_root=root, layout=layout):
            where = (["in the bank"] if q.on_main else []) + (
                [f"open draft #{q.draft['number']} {q.draft['url']}"] if q.draft else [])
            lines.append(f"{q.stem}: \"{q.name}\" ({', '.join(where)})")
        return "\n".join(lines) or "(no quizzes in this bank yet)"
    if tool_name == "read_quiz":
        stem = quizzes.resolve_quiz_stem(_required(tool_input, "quiz"), bank_root=root, layout=layout)
        quiz, draft = quizzes.read_quiz(stem, bank_root=root, layout=layout, fetch=False)
        return (quizzes.describe_quiz(quiz, draft) + "\n\nAs save_quiz takes it:\n"
                + json.dumps(quizzes.quiz_as_request(quiz), ensure_ascii=False))
    if tool_name == "save_quiz":
        stem = tool_input.get("quiz") or ""
        if stem:
            stem = quizzes.resolve_quiz_stem(stem, bank_root=root, layout=layout)
        quiz = quizzes.quiz_from_request(
            _required(tool_input, "name"), tool_input.get("slots") or [], sections=tool_input.get("sections"),
            settings=tool_input.get("settings"), intro=tool_input.get("intro", "") or "", grade=tool_input.get("grade"),
            navmethod=tool_input.get("navmethod") or "free", questionsperpage=tool_input.get("questionsperpage"),
            feedback=tool_input.get("feedback"), stem=stem, introformat=tool_input.get("introformat") or 0,
        )
        saved = quizzes.save_quiz_draft(quiz, bank_root=root, layout=layout, is_new=not stem)
        if not saved["changed"]:
            return f"Nothing changed: the quiz '{quiz.name}''s draft already has exactly this. {saved['url']}"
        return (f"The quiz '{quiz.name}' (file name '{quiz.stem}') is {'changed' if stem else 'made'} on the draft "
                f"{saved['branch']}, review request #{saved['number']}: {saved['url']}. "
                "It is in the bank once that is merged."
                + (f" {quizzes.RANDOM_PICKS_NEVER_REPEAT}" if quiz.randomslots else "") + on_screen(quiz.stem))
    if tool_name == "export_quiz":
        fetch_bank(bank_root=root)
        stem = quizzes.resolve_quiz_stem(_required(tool_input, "quiz"), bank_root=root, layout=layout, fetch=False)
        note, ref = "", "origin/main"
        try:
            quiz = quizzes.read_quiz_at(stem, ref, root, layout)
        except quizzes.QuizNotFound:
            quiz, draft = quizzes.read_quiz(stem, bank_root=root, layout=layout, fetch=False)
            ref = f"origin/{draft['branch']}" if draft else ref
            note = " This quiz is only in its open draft, so that is what was exported."
        export = quizzes.export_quiz(quiz, bank_root=root, layout=layout, ref=ref)
        xml_path, steps_path = quizzes.write_quiz_export(export)
        link = import_pages_words()   # every Moodle the person set: which course is theirs to pick
        return (f"Saved {xml_path} (the questions) and {steps_path} (the steps to build the quiz in Moodle by "
                f"hand).{note} " + (f"Import the questions at {link}. " if link else "")
                + "Pass this on: the import and the building are the user's to do; nothing is in Moodle yet." + on_screen(stem))
    return f"Error: unknown tool '{tool_name}'."


def build_concierge_tools() -> list:
    """
    Every tool Concierge can call, built fresh per session.

    A FUNCTION RATHER THAN A MODULE CONSTANT: the bank enum above is
    computed from the configured bank list, which can change between
    sittings without anything being restarted — the same reasoning that
    made agents/concierge_session.py's describe_concierge_intro() a
    function on 2026-07-19.

    HOW SHORT THESE DESCRIPTIONS ARE IS DELIBERATE. A description is not
    what lets the model CALL a tool correctly — the schema does that — it's
    what helps it CHOOSE between tools. So each one says what the tool
    returns and nothing else, except where a specific misuse has actually
    happened or would be expensive:
      - `preview_question` insists it returns nothing useful to the agent,
        because a tool that shows something to the USER is easy to mistake
        for one that reports back.
      - `export_to_moodle` repeats that the upload is the user's to do;
        this project holds no Moodle credentials and must never imply it
        pushed anything (see CLAUDE.md).
      - `start_work_on_question` keeps the "copied verbatim" warning: a
        live run (2026-07-24) passed a unit code, "U07.01.xml", instead of
        the real filename, and the run crashed outright rather than
        recovering. A path can't be an enum, so this is prompt-level or
        nothing.
      - the six mutating admin tools each repeat "only on an explicit
        current request", duplicating the system prompt on purpose: it is
        the one rule here whose failure is expensive and hard to undo.
    Everything else — when to prefer one read tool over another, what a
    good issue looks like, how to read readiness — lives in the system
    prompt, which states the domain model once instead of restating it
    eighteen times.
    """
    bank = _bank_name_property()
    question_path = {"type": "string", "description": "The question's path."}
    repo_path = {"type": "string", "description": "The file's path in the repo."}
    branch = {"type": "string", "description": "The branch."}
    commit_message = {"type": "string", "description": "The commit message."}
    # Rides on both handoffs to the Planner's first message: in the round of
    # 2026-10-12 the Planner greeted an Italian teacher in English, because
    # the first thing it read (the issue) was in English.
    user_language = {"type": "string", "description": "The language the user writes in, e.g. Italian."}
    quiz_file = {"type": "string", "description": "The quiz's file name, as list_quizzes gives it."}

    def bank_only(name, description):
        return {
            "name": name,
            "description": description,
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank},
                "required": ["bank_name"],
            },
        }

    def on_question(name, description):
        return {
            "name": name,
            "description": description,
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank, "relative_path": question_path},
                "required": ["bank_name", "relative_path"],
            },
        }

    def on_branch(name, description, **more):
        return {
            "name": name,
            "description": description,
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank, "branch_name": branch, **more},
                "required": ["bank_name", "branch_name"],
            },
        }

    def bank_change_tool(name, description):
        return {
            "name": name,
            "description": description,
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "action": {"type": "string", "enum": ["move", "delete"]},  # bank_admin.MOVE, DELETE
                    "relative_paths": {"type": "array", "items": question_path, "minItems": 1},
                    "category": {"type": "string",
                                 "description": "For move: where to, as categories are written: 'algebra / linear'."},
                },
                "required": ["bank_name", "action", "relative_paths"],
            },
        }

    return [
        bank_only("survey_bank", "A bank's questions, unfinished sessions and open issues, in one call."),
        on_question("read_question_description", "A question's current description. Empty if none is recorded yet."),
        on_question("read_question_file", "A question's raw STACK XML."),
        on_question("read_question_metadata", "A question's append-only history log."),
        # A way of working that plans first (Careful, Small steps) has no tool that writes at once (agents/modes.py).
        *[tool for tool in guide_work.tools(bank, question_path, user_language)
          if not (tool["name"] in guide_work.AT_ONCE and modes.plans_first() or tool["name"] in guide_work.SETS and not modes.sets_too())],
        {
            "name": "preview_question",
            "description": (
                "Show the USER a question rendered live and interactive. Returns only a confirmation — "
                "it tells YOU nothing about the question."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank, "relative_path": question_path,
                    "branch_name": {"type": "string", "description": (
                        "An open branch, to show its unfinished work instead of the bank's version.")},
                },
                "required": ["bank_name", "relative_path"],
            },
        },
        {
            "name": "export_to_moodle",
            "description": "Give the user a file for Moodle: one question, several, a category or the whole bank, always one file. "
                           "A draft too, with its branch_name. The chat shows a Download for Moodle button. The upload into Moodle is the user's to do.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank, "relative_path": question_path,
                    "relative_paths": {"type": "array", "items": {"type": "string"},
                                       "description": "Instead of relative_path: several questions, in one file."},
                    "branch_name": {"type": "string", "description": "With relative_path: a draft, by its branch."},
                    "category": {"type": "string", "description": "Instead of relative_path: a category as the bank "
                                 "writes it, its subcategories included; \"\" for every question."},
                },
                "required": ["bank_name"],
            },
        },
        {
            "name": "print_sheet",
            "description": "Questions on paper, for a class without computers: the chat shows a Print button, whose sheet prints or saves as "
                           "a PDF, with lines to write on and, if wanted, the answers on a page of their own.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "relative_paths": {"type": "array", "items": {"type": "string"}, "description": "The questions, in order; one not in the bank yet is printed from its draft."},
                    "quiz": {"type": "string", "description": "Instead of relative_paths: a quiz, by its name or file name."},
                    "from_drafts": {"type": "boolean", "description": "True when they want what was just changed or translated: each question is printed from its draft, where it has one."},
                    "title": {"type": "string", "description": "The sheet's title, in the language of its questions."},
                    "language": {"type": "string", "description": "The questions' language as a code (en, fr, it...): the sheet's own words follow it."},
                    "answers": {"type": "boolean", "description": "True when they asked for the answers or solutions too: their page is ticked."},
                },
                "required": ["bank_name"],
            },
        },
        {
            "name": "view_issue",
            "description": (
                "One issue's title, body, comments, state, parent, sub-issues — and the branches already "
                "reserved against it, each marked whether its merge closes the issue. An issue "
                "listing a branch here needs no new reservation: resume that branch."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "number": {"type": "integer", "description": "The issue number."},
                },
                "required": ["bank_name", "number"],
            },
        },
        {
            "name": "create_or_use_issue",
            "description": "File or reuse an issue and create every branch declared here, for real.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "action": {
                        "type": "string",
                        "enum": ["CREATE_NEW", "USE_EXISTING"],
                        "description": "File a new issue, or attach to an existing one.",
                    },
                    "issue_number": {"type": "integer", "description": "USE_EXISTING only."},
                    "issue_title": {"type": "string", "description": "CREATE_NEW only."},
                    "issue_body": {"type": "string", "description": "CREATE_NEW only."},
                    "parent_issue_number": {
                        "type": "integer",
                        "description": (
                            "A tracking issue that already exists. To create both, file the parent first "
                            "with no branches, then call again with the number you get back."
                        ),
                    },
                    "new_question_paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Brand-new questions to reserve, each in its own folder. Shape: "
                            "'<category>/<question_name>.xml' — the file's stem becomes the folder, "
                            "landing at '<category>/<question_name>/<question_name>.xml'. Never a "
                            "generic file name like 'question.xml': the stem IS the question's name. "
                            "Keep stems short — long names have caused real path problems."
                        ),
                    },
                    "edit_question_paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Existing questions to reserve a branch for.",
                    },
                    "closes_on_merge": {
                        "type": "boolean",
                        "description": (
                            "USE_EXISTING with one branch: true if merging it is the last work the issue "
                            "needs. Default false."
                        ),
                    },
                    # Round of 2026-10-12: the user had asked for the work,
                    # the branch was reserved, and the Concierge still
                    # stopped on "say when you want to start". With this,
                    # the executor hands off itself (see build_tool_executor).
                    "start_now": {
                        "type": "boolean",
                        "description": "True if the user already asked to start: hands off the one branch reserved here.",
                    },
                    "user_language": user_language,
                },
                "required": ["bank_name", "action"],
            },
        },
        {
            "name": "edit_issue",
            "description": "Change an existing issue. Pass only what changes.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "issue_number": {"type": "integer", "description": "The issue to edit."},
                    "title": {"type": "string", "description": "New title."},
                    "body": {"type": "string", "description": "New body."},
                    "state": {"type": "string", "enum": ["OPEN", "CLOSED"], "description": "Close or reopen it."},
                    "close_reason": {
                        "type": "string",
                        "enum": ["completed", "not planned", "duplicate"],
                        "description": "Only when closing.",
                    },
                    "parent_issue_number": {"type": "integer", "description": "Set its parent."},
                    "remove_parent": {"type": "boolean", "description": "Detach from its parent."},
                    "comment": {"type": "string", "description": "A comment to post."},
                    "assign": {"type": "array", "items": {"type": "string"},
                               "description": "GitHub logins to put on it, and on its open drafts (\"@me\": the person)."},
                    "unassign": {"type": "array", "items": {"type": "string"}, "description": "Logins to take off."},
                },
                "required": ["bank_name", "issue_number"],
            },
        },
        {
            "name": "start_new_question",
            "description": ("Start one new question with the Planner now, with no issue, as the app's New question "
                            "does; its draft is made by the Planner's first step. Ends your part until the user "
                            "comes back."),
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "category": {"type": "string", "description": "The bank's category folder, e.g. \"algebra/linear\"; \"\" for its top."},
                    "name": {"type": "string", "description": "A short name for the question, from the request."},
                    "request": {"type": "string", "description": "What the person asked for, in their words."},
                    "user_language": user_language,
                },
                "required": ["bank_name", "category", "name", "request"],
            },
        },
        {
            "name": "start_work_on_question",
            "description": "Hand off work on one reserved branch, ending your part until the user comes back.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "relative_path": {
                        "type": "string",
                        "description": (
                            "The question's exact path, copied verbatim from a tool result you saw this "
                            "session — never a shorthand or unit code used in conversation."
                        ),
                    },
                    # The "copied verbatim" rule is spelled out here for the same
                    # reason it is on relative_path above — and it is MORE
                    # load-bearing here, not less. Confirmed live 2026-08-01: the
                    # Concierge filed issue #76, reserved a branch successfully,
                    # then handed off with "76-partial-fraction-decomposition-
                    # distinct-linear-factors" — GitHub's issue-branch convention,
                    # invented from the issue number and title. The real branch was
                    # "question-edit/new-question-20260801_005143-f6ad2c". The
                    # handoff's git fetch failed and took the whole sitting with it.
                    # Saying WHY the name is uncopyable (timestamp + random suffix)
                    # matters as much as saying not to invent it: a name that merely
                    # LOOKS derivable is exactly what invites deriving one.
                    "resume_branch": {
                        "type": "string",
                        "description": (
                            "The reserved branch's name, copied verbatim from a tool result you saw "
                            "this session — never built from the issue number, the title or the path. "
                            "These names carry a timestamp and a random suffix, so any name you "
                            "construct yourself will not exist and the handoff will fail."
                        ),
                    },
                    "user_language": user_language,
                },
                "required": ["bank_name", "relative_path", "resume_branch"],
            },
        },
        {
            # agents/orchestrator.py (session 5, 2026-10-22): an issue with several questions, one Planner each.
            # "issue", not "request", since the UI restructure of 2026-10-30 (DRAFT for Michele).
            "name": "hand_to_orchestrator",
            "description": "Hand an issue with several questions to the orchestrator, which runs them as a batch.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "issue_number": {"type": "integer", "description": "The issue's number."},
                    "user_language": user_language,
                },
                "required": ["bank_name", "issue_number"],
            },
        },
        {
            "name": "finish_session",
            "description": "End the sitting — the user is finished for now, not merely done with one question.",
            "input_schema": {"type": "object", "properties": {}},
        },
        bank_only("list_repo_files", "Every file in a bank's repo. Read-only."),
        {
            "name": "read_repo_file",
            "description": "Any file in a bank's repo. Read-only.",
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank, "relative_path": repo_path},
                "required": ["bank_name", "relative_path"],
            },
        },
        {
            # The user's materials (agents/materials.py): the same tool the Planner has, with the bank.
            "name": READ_MATERIAL_TOOL["name"],
            "description": READ_MATERIAL_TOOL["description"],
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank, **READ_MATERIAL_TOOL["input_schema"]["properties"]},
                "required": ["bank_name", "name"],
            },
        },
        {
            # Search too (2026-10-23): every agent checks the materials for what helps the work.
            "name": SEARCH_MATERIALS_TOOL["name"],
            "description": SEARCH_MATERIALS_TOOL["description"],
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank, **SEARCH_MATERIALS_TOOL["input_schema"]["properties"]},
                "required": ["bank_name", "query"],
            },
        },
        {
            "name": "write_repo_file",
            "description": "Create or overwrite a file, committed to the default branch. Only on an explicit current request.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "bank_name": bank,
                    "relative_path": repo_path,
                    "content": {"type": "string", "description": "The file's full new content."},
                    "message": commit_message,
                },
                "required": ["bank_name", "relative_path", "content", "message"],
            },
        },
        # Moving and deleting questions (issue #31): the same checks and the same one-PR change as the bank page.
        bank_change_tool("check_bank_change",
                         "What moving these questions to a category, or deleting them, would do, and what is refused "
                         "and why. Read-only. Call it first and tell the user the result before apply_bank_change."),
        bank_change_tool("apply_bank_change",
                         "Move the questions to the category (a new one is made), or delete them: one change, merged "
                         "into the bank at once. Only on an explicit current request, after check_bank_change and the "
                         "user's yes to what it said."),
        {
            "name": "delete_repo_file",
            "description": "Delete a file, committed to the default branch. Only on an explicit current request.",
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank, "relative_path": repo_path, "message": commit_message},
                "required": ["bank_name", "relative_path", "message"],
            },
        },
        # The rules (agents/rules.py, issue #13): My rules need no bank, a bank's rules name it.
        remember_rule_tool(bank_property=bank),
        read_rules_tool(bank_property=bank),
        edit_instructions_tool(),  # agents/instructions_tool.py: the person's own copy of a part or a page
        change_display_tool(),
        show_page_tool(bank_property=bank),  # agents/show_page_tool.py: moves the screen, changes nothing
        READ_APP_DOCS_TOOL,  # agents/app_docs.py: the app's own documentation, read when asked about the app
        switch_assistant_tool(),  # agents/assistant_switch.py: Settings > Assistants' on/off, at the person's request
        *web_access.TOOLS,  # agents/web_access.py: a web page, a web search, once the person allows it
        REPORT_PROBLEM_TOOL,  # agents/reporting.py: a problem every user would hit, to the project
        # The Analysis pipeline in the chat (agents/analysis_chat.py, 2026-12-01): only while it is the one in use.
        *([analysis_chat.tool(bank)] if analysis_chat.in_use() else []),
        # Quizzes (agents/quiz.py, session 4): a quiz is two files in the bank, changed through a review request.
        bank_only("list_quizzes", "A bank's quizzes, each with its open draft if any. Read-only."),
        {
            "name": "read_quiz",
            "description": "A quiz's questions and settings (its open draft's if any), in the shape save_quiz takes.",
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank, "quiz": quiz_file},
                "required": ["bank_name", "quiz"],
            },
        },
        _save_quiz_tool(bank, quiz_file),
        {
            "name": "export_quiz",
            "description": (
                "Write a quiz out for Moodle, as on the bank's main (its open draft if never merged): one importable "
                "file of its questions and the steps to build it by hand."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"bank_name": bank, "quiz": quiz_file},
                "required": ["bank_name", "quiz"],
            },
        },
        on_branch("create_repo_branch", "Create a branch off the default branch. Only on an explicit current request."),
        on_branch("delete_repo_branch", "Delete a branch. Only on an explicit current request."),
        on_branch(
            "merge_branch_to_main",
            "Merge a branch into the default branch, bypassing review. Only on an explicit current request.",
            # As the Planner's add_anyway (agents/own_tests.py): the person's own act, once told.
            add_anyway={"type": "boolean",
                        "description": "Only when the user, told which of the question's own tests fail, "
                                       "still asks to merge it."},
        ),
    ]


@dataclass
class ParsedConciergeDecision:
    """
    Concierge's decision to start real work on one branch — what
    `start_work_on_question` produces, and what agents/planned_authoring.py
    acts on.

    `bank_name` is resolved to a real bank (path and layout) there via
    resolve_bank() before anything is created or resumed; a name that
    doesn't match a configured bank is defence-in-depth handled at that point, the same
    "verify before acting on an agent's own decision" pattern used for a
    save path or a resume branch.

    `mode`/`save_path`/`stop_after_creation` survive from the era when
    Concierge could also create a question from scratch at handoff time.
    Since branches became eagerly reserved (2026-07-18) every handoff is a
    resume, so the tool only ever produces mode="EDIT" — the fields stay
    because agents/planned_authoring.py's NEW path still reads them, and
    deleting a working code path was not part of this change.

    `user_language` is the language the user writes in, as the Concierge
    named it ("" when it didn't, or for a handoff the interface made): the
    Planner's first message states it (round of 2026-10-12, see
    agents/planning_session.py's USER_LANGUAGE_NOTE).
    """
    mode: str
    bank_name: str = ""
    save_path: str = ""
    relative_path: str = ""
    resume_branch: str = ""
    stop_after_creation: bool = False
    user_language: str = ""
    # start_new_question: what the person asked for, in their words, for the Planner's first message.
    request: str = ""


@dataclass
class ParsedIssueAction:
    """
    What `create_or_use_issue` asks the orchestration layer to do — file or
    resolve an issue, then eagerly create every declared branch.

    `action` is "CREATE_NEW" or "USE_EXISTING". `branches` is a list of
    (mode, path) tuples, mode being "NEW" or "EDIT" — assembled here from
    the tool's two separate path arrays, which are kept flat and
    single-typed on purpose: a nested array-of-objects buys a large model
    almost nothing and costs a small one real reliability, and this
    project's rule is that the schema is dictated by the weakest model it
    intends to support.

    `closes_on_merge` only actually applies for USE_EXISTING with exactly
    one branch (a new issue with one branch always closes on merge) — see
    agents/planned_authoring.py's _execute_issue_action().
    """
    action: str
    bank_name: str = ""
    issue_number: str = ""
    issue_parent: str = ""
    issue_title: str = ""
    issue_body: str = ""
    branches: list = None
    closes_on_merge: bool = False

    def __post_init__(self):
        if self.branches is None:
            self.branches = []


class IssueActionSummary(str):
    """
    What agents/planned_authoring.py's _execute_issue_action returns: the
    plain-text summary the model reads, plus the facts the executor itself
    needs — `reserved`, the (branch name, path) of each branch actually
    created, and `issue_number`, the issue they belong to.

    A str subclass so the text for the model, and every caller and test
    that treats the result as text, stay exactly as they were; the facts
    ride alongside instead of being fished back out of the prose by regex
    (start_now and the attachments comment both need them, round of
    2026-10-12). A caller returning a plain string simply has neither.
    """

    def __new__(cls, text: str, reserved: Optional[list] = None, issue_number: Optional[int] = None):
        summary = super().__new__(cls, text)
        summary.reserved = list(reserved or [])
        summary.issue_number = issue_number
        return summary


@dataclass
class ParsedIssueEdit:
    """
    What `edit_issue` asks the orchestration layer to change on an issue
    that already exists — title/body, open/closed, parent, or a comment.
    Every field defaults to "no change" (`""`, or `remove_parent=False`),
    so a call only ever carries what the user actually asked to change.
    """
    issue_number: str
    bank_name: str = ""
    title: str = ""
    body: str = ""
    state: str = ""
    close_reason: str = ""
    new_parent: str = ""
    remove_parent: bool = False
    comment: str = ""
    # Who is on it (issue #39): logins added and removed, on the issue and its open drafts.
    assign: list = field(default_factory=list)
    unassign: list = field(default_factory=list)


@dataclass
class ConciergeTurnOutcome:
    """
    What a turn's tool calls decided, read by agents/concierge_session.py
    once the turn is over.

    This exists because a tool executor returns a string to the MODEL, and
    two of these tools also need to tell the SESSION LOOP that this stretch
    of conversation is over. `decision` is set by start_work_on_question,
    `finished` by finish_session; both stay unset on an ordinary turn.
    """
    decision: Optional[ParsedConciergeDecision] = None
    finished: bool = False
    # A request handed to the orchestrator (hand_to_orchestrator): agents/orchestrator.py's BatchHandoff.
    batch: Optional[object] = None
    # The image blocks and material pointers the person sent this sitting
    # (agents/attachments.py's sources_in), added by the session loop.
    sources: list = field(default_factory=list)

    def decided(self) -> bool:
        """True once this stretch of conversation is over — concierge_turn's stop_when."""
        return self.finished or self.decision is not None or self.batch is not None


# What the person attached rides into the issue the Planner reads: in the
# 2026-10-12 round a photo's text and a material's name stayed in the chat,
# and the Planner went looking for them in the materials, blind.
SOURCES_HEADING = "Attached by the person in the chat:"


def _with_sources(issue_body: str, sources: list) -> str:
    """The issue body, then every attached image's text and material line the Concierge didn't already copy in."""
    missing = [source for source in sources if source not in issue_body]
    if not missing:
        return issue_body
    return "\n\n".join([issue_body.rstrip(), SOURCES_HEADING] + missing).lstrip()


def _open_branches_for(relative_path: str, bank_root: str, layout: str) -> list:
    """The open branches (unmerged PRs) that change this question; [] when there are none or git can't say."""
    try:
        return [
            session.branch_name for session in list_unfinished_sessions(bank_root=bank_root, layout=layout)
            if relative_path in questions_changed_on_branch(session.branch_name, bank_root=bank_root, layout=layout)
        ]
    except RuntimeError:
        return []


def _no_such_branch(resume_branch: str, relative_path: str, bank_root: str, layout: str) -> str:
    """The refusal for a resume_branch the repo doesn't have, naming the open branch(es) that change this question."""
    real = _open_branches_for(relative_path, bank_root, layout)
    if len(real) == 1:
        hint = f"The open branch for '{relative_path}' is '{real[0]}': call again with exactly that name."
    elif real:
        hint = f"'{relative_path}' has several open branches ({', '.join(real)}): ask the user which one."
    else:
        hint = (f"'{relative_path}' has no open branch: reserve one with create_or_use_issue, "
                f"then copy its name from that result.")
    return f"Error: there is no branch '{resume_branch}' on the bank's repo, so nothing was started. {hint}"


def _preview_question(relative_path: str, bank_root: str, layout: str, bank_name: str = "",
                      branch_name: str = "") -> str:
    """
    Put a question's current content where a UI can render it, and tell
    Concierge what the user is now looking at.

    WHICH VERSION (issue #26, 2026-10-22): the bank's default branch,
    unless `branch_name` names an open branch, which shows that unfinished
    work instead. A question that isn't on the default branch yet (a new
    one still being authored) falls back to its one open branch by itself;
    with several, the agent is told to ask which. Before this, a question
    mid-session couldn't be previewed at all until its PR was merged.

    WHY THE XML NEVER COMES BACK TO THE AGENT: a whole question's markup is
    a lot of tokens and Concierge has no use for any of it — it doesn't
    design, write or judge question content. The XML's only destination is
    the progress log, for a UI to render.

    WHY AN EMPTY STUB STILL EMITS: a question that exists but is empty has
    nothing to render, but staying silent would leave a UI panel showing
    whatever was previewed BEFORE — answering "show me X" with a picture of
    Y. Emitting the empty content is what lets the panel honestly say "X
    has nothing to show yet".

    `bank_name` travels on the record (2026-09-29) so the UI's "Edit by
    hand" panel can save an edit of a previewed question: with no branch
    on the record, it finds or makes one in this bank at Save time (see
    agents/human_edit.py's save_targets_for_question).
    """
    if not branch_name:
        try:
            xml = read_question_file(relative_path, bank_root=bank_root, layout=layout)
        except ValueError as e:
            open_branches = _open_branches_for(relative_path, bank_root, layout)
            if len(open_branches) > 1:
                return (f"Error: '{relative_path}' isn't in the bank yet; it has several open branches "
                        f"({', '.join(open_branches)}): ask the user which one, then call again with its branch_name.")
            if not open_branches:
                return f"Error: {e}"
            branch_name = open_branches[0]
    if branch_name:
        try:
            xml = read_question_file_on_branch(relative_path, branch_name, bank_root=bank_root, layout=layout)
        except ValueError as e:
            return f"Error: {e}"

    where = (f"on the unmerged branch '{branch_name}' (unfinished work, not in the bank yet)"
             if branch_name else "as it currently stands in the bank")
    if xml.strip():
        message = f"Preview: {relative_path}, {where}."
        reply = (
            f"'{relative_path}', {where}, is now showing in the user's live preview panel, rendered as a "
            f"real question they can type answers into and submit. Let them know it's there."
        )
    else:
        message = f"Preview: {relative_path} is an empty stub — nothing to render."
        reply = (
            f"'{relative_path}' ({where}) exists but is still an empty stub — nothing has been built into "
            f"it yet, so there is nothing to render. Tell the user that's what the preview panel "
            f"is now reporting."
        )
    emit("concierge", "question_preview", message, relative_path=relative_path, xml=xml, bank_name=bank_name,
         branch_name=branch_name or None)
    if bank_name:
        # The web app shows a question's preview on its page: open it there (2026-10-22: the
        # record above alone moved nothing in the web app, only in the old dev UI).
        execute_show_page({"page": "question", "bank_name": bank_name, "relative_path": relative_path}, "concierge")
    return reply


def _category_to_moodle(category: str, bank: BankInfo) -> str:
    """A category's questions (every question for ""), as the chat's Download for Moodle button; the server makes the file."""
    from agents.quiz import in_category
    paths = [p for p in list_question_files(bank_root=bank.path, layout=bank.layout)
             if in_category(p, category, True, bank.layout)]
    if not paths:
        return (f"Error: there is no question in the category '{category}'. survey_bank lists the categories." if category
                else "Error: this bank has no questions yet.")
    number = f"{len(paths)} question{'' if len(paths) == 1 else 's'}"
    what = f"{number} of “{category}”" if category else f"All {number} of the bank" if len(paths) > 1 else "The bank's question"
    emit("concierge", "moodle_file", f"{what}, for Moodle", bank_name=bank.name, category=category)
    return (f"{what}: a Download for Moodle button is in the chat, and says how to import the file. Tell the user in a "
            "line; nothing is in Moodle until they upload it.")


def _several_to_moodle(paths: list, bank: BankInfo) -> str:
    """The questions named, in one file: two were two buttons (a blind tester, 2026-12-28)."""
    there = set(list_question_files(bank_root=bank.path, layout=bank.layout))
    missing = [p for p in paths if p not in there]
    if missing:
        return f"Error: not in the bank: {', '.join(missing)}. survey_bank lists its questions."
    emit("concierge", "moodle_file", f"{len(paths)} question{'s' if len(paths) != 1 else ''}, for Moodle", bank_name=bank.name, paths=paths)
    return ("One Download for Moodle button for all of them is in the chat, and says how to import the file. Tell the user in "
            "a line; nothing is in Moodle until they upload it.")


def _print_sheet(tool_input: dict, bank: BankInfo) -> str:
    """A Print button in the chat (webapp/server/sheet_routes.py draws the sheet when it is pressed)."""
    from agents.question_bank import path_as_the_bank_has_it
    # "*": each question from its own draft (sheet_routes.py). Three translations are three drafts: named by one
    # branch, the French sheet came out two thirds English (T14, 2026-12-29).
    branch, unsaid = "*" if tool_input.get("from_drafts") is True else "", ""
    if tool_input.get("quiz"):
        stem = quizzes.resolve_quiz_stem(str(tool_input["quiz"]), bank_root=bank.path, layout=bank.layout)
        quiz, _ = quizzes.read_quiz(stem, bank_root=bank.path, layout=bank.layout, fetch=False)
        what, details = f"The quiz “{quiz.name}”", {"quiz": stem, "paths": []}
    else:
        paths = [path_as_the_bank_has_it(p, bank.path, bank.layout) for p in tool_input.get("relative_paths") or [] if isinstance(p, str) and p.strip()]
        if not paths:
            return "Error: name the questions (relative_paths) or a quiz."
        in_bank = set(list_question_files(bank_root=bank.path, layout=bank.layout))
        # GitHub is asked once for them all: asked for each, twenty questions took half a minute.
        held = in_bank
        if len(paths) > 1:
            with contextlib.suppress(RuntimeError, ValueError, OSError):
                held = in_bank - set(_held_by_drafts(bank)[0])
        drafted = [p for p in paths if (len(paths) == 1 or p not in held) and guide_work.has_a_draft(p, bank)]
        missing = [p for p in paths if p not in in_bank and p not in drafted]
        if missing:
            return f"Error: not in the bank, nor a draft: {', '.join(missing)}. survey_bank lists its questions."
        what, details = f"{len(paths)} question{'s' if len(paths) != 1 else ''}", {"paths": paths, "branch": branch}
        in_both = [p for p in drafted if p in in_bank]
        if in_both and not branch:
            unsaid = (f"\nPrinted as the bank has them, though a draft changes them: {', '.join(in_both)}. If they want the "
                      "changed versions, call print_sheet again with from_drafts true.")
    emit("concierge", "sheet_ready", f"{what}, on paper", bank_name=bank.name, **details,
         title=str(tool_input.get("title") or "").strip()[:120], language=str(tool_input.get("language") or "").strip().lower()[:2],
         answers=tool_input.get("answers") is True)
    return ("A Print button is in the chat: it opens the sheet, with “Other numbers” for another version, a tick for the answers"
            f"{' (ticked already)' if tool_input.get('answers') is True else ''}, "
            "and printing or saving as a PDF. Say so in a line; don't write the questions out." + unsaid)


def _export_to_moodle(relative_path: str, bank: BankInfo, branch: str = "") -> str:
    """
    Prepare a question for Moodle import (see agents/moodle_export.py for
    why this hands off rather than pushes) and tell Concierge what to pass
    on. Shares describe_export() with the UI's "Save locally" button (ui/editor_store.py), so the two
    ways to reach this feature can't drift into telling different stories.
    """
    try:
        xml = (read_question_file_on_branch(relative_path, branch, bank_root=bank.path, layout=bank.layout) if branch
               else read_question_file(relative_path, bank_root=bank.path, layout=bank.layout))
    except ValueError as e:
        return f"Error: {e} For a draft, give its branch_name."
    try:
        export = export_for_moodle(relative_path, xml)
    except ValueError as e:
        return f"Error: {e}"
    emit("concierge", "moodle_file", f"“{derive_question_title(relative_path)}”, for Moodle", bank_name=bank.name,
         paths=[relative_path], branch=branch)
    return (
        f"'{relative_path}' is ready to import: a Download for Moodle button is in the chat, and says how. "
        f"{describe_export(export)} In the app, tell the user in a line to press the button; outside it, pass on the "
        f"path and the link. The upload is theirs to do; the question is NOT in Moodle yet."
    )


def _held_by_drafts(bank: BankInfo) -> tuple:
    """
    What is in progress, as the bank page asks it (bank_admin.in_progress, issue #33): the open
    pull requests' questions (what BankBrowser.open_session_branches gives), drafts just started,
    and the open quiz drafts.
    """
    from agents import bank_admin  # here: bank_admin -> new_question -> this module
    held: dict = {}
    for session in list_unfinished_sessions(bank_root=bank.path, layout=bank.layout):
        for path in questions_changed_on_branch(session.branch_name, bank_root=bank.path, layout=bank.layout,
                                                fetch=False):
            held.setdefault(path, []).append(session.branch_name)
    return bank_admin.in_progress(bank.path, bank.layout, held)


def _bank_change(tool_name: str, tool_input: dict, bank: BankInfo) -> str:
    """
    check_bank_change / apply_bank_change (issue #31): agents/bank_admin.py,
    exactly as the bank page's Move and Delete. Applied, it is written as a
    `bank_changed` record: the chat says it, and the app reads the bank again.
    """
    from agents import bank_admin  # here: bank_admin -> new_question -> this module
    action = _required(tool_input, "action")
    paths = [p for p in (tool_input.get("relative_paths") or []) if isinstance(p, str) and p.strip()]
    if not paths:
        return "Error: relative_paths names no question."
    category = str(tool_input.get("category") or "")
    held, quiz_drafts = _held_by_drafts(bank)
    if tool_name == "check_bank_change":
        change = bank_admin.check_change(bank.path, bank.layout, action, paths, category, held=held,
                                         quiz_drafts=quiz_drafts)
        lines = [f"move {a} -> {b}" for a, b in change.moves] + [f"delete {d}" for d in change.deletes]
        if change.refusals:
            return "Refused, nothing would change: " + " ".join(change.refusals)
        return "\n".join(["It can be done. It would:", *lines, *change.notes])
    done = bank_admin.apply_change(bank.path, bank.layout, action, paths, category, held=held,
                                   quiz_drafts=quiz_drafts)
    count = f"{len(paths)} question{'s' if len(paths) != 1 else ''}"
    what = (f"Moved {count} to {category.strip() or 'the top of the bank'}" if action == bank_admin.MOVE
            else f"Deleted {count} from the bank")
    if not done["merged"]:
        emit("concierge", "bank_changed", f"{what}: waiting In progress, not merged yet.", bank_name=bank.name,
             merged=False, url=done["url"])
        return f"Not merged yet, so the bank is unchanged: {done['problem']} The pull request: {done['url']}"
    emit("concierge", "bank_changed", f"{what}.", bank_name=bank.name, merged=True, moved=done["moved"],
         url=done["url"])
    moved = "".join(f"\n{a} is now {b}" for a, b in done["moved"].items())
    return f"{what}, merged into the bank ({done['url']}).{moved}"


def _questions_to_merge(branch_name: str, bank: BankInfo) -> list:
    """
    (path, XML on the branch) for each question whose own file the branch
    changes from main's, for the check before the Guide's merge. A changed
    log or description alone leaves the question as the bank has it, so
    there is nothing new to check.
    """
    found = []
    for path in questions_changed_on_branch(branch_name, bank_root=bank.path, layout=bank.layout):
        xml = read_question_file_at_commit(f"origin/{branch_name}", path, bank_root=bank.path, layout=bank.layout)
        try:
            on_main = read_question_file_at_commit("origin/main", path, bank_root=bank.path, layout=bank.layout)
        except ValueError:
            on_main = None  # a new question
        if xml != on_main:
            found.append((path, xml))
    return found


def _required(tool_input: dict, key: str):
    """
    Fetch a required argument, raising the same ValueError every other bad
    tool input here raises — so a call that omits one is reported back to
    the agent as an "Error: ..." result it can retry, rather than a raw
    KeyError crashing the run (2026-07-22 live-test: `preview_question({})`
    with neither argument).
    """
    value = tool_input.get(key)
    if value is None or value == "":
        raise ValueError(f"missing required argument '{key}'")
    return value


def _with_the_banks_path(tool_input: dict, bank: BankInfo) -> dict:
    """The tool's input with the question's path as the bank writes it (question_bank.path_as_the_bank_has_it)."""
    from agents.question_bank import path_as_the_bank_has_it
    if not isinstance(tool_input.get("relative_path"), str):
        return tool_input
    return {**tool_input, "relative_path": path_as_the_bank_has_it(tool_input["relative_path"], bank.path, bank.layout)}


def _resolved_bank(tool_input: dict) -> BankInfo:
    """
    Every bank-scoped tool's first step: turn `bank_name` into a real
    local path and its layout, or raise so the call site reports a clear
    error instead of a bad name ever reaching a real git call. The enum on
    the argument itself (see _bank_name_property) makes this
    near-unreachable now; it stays as defence in depth, since a bank can
    be removed from the configuration between a schema being built and a
    call being made.

    Returns the whole BankInfo, not just the path: every question-content
    tool below needs `layout` too (see BankLayout in agents/question_bank.py)
    so it looks in the right folder for a bank that isn't laid out the
    project's own way — e.g. one already managed by Moodle's qbank_gitsync
    plugin.
    """
    return resolve_bank(_required(tool_input, "bank_name"))


def _survey_bank(bank_root: str, layout: str) -> str:
    """
    One bank's whole current state in a single tool result: questions,
    unfinished sessions, open issues.

    WHY THESE THREE TOGETHER: measured over this project's own logs (522
    real Concierge tool calls to 2026-07-31), `list_question_files`,
    `list_unfinished_sessions` and `list_open_issues` were 49% of all
    traffic and were almost always wanted together — the old prompt spent
    seventeen lines pleading with the model to batch them by hand. Making
    them one call is that instruction, enforced instead of requested.

    Prunes stale worktrees on the way past, as the old
    list_unfinished_sessions tool did: Concierge calls this constantly, so
    the sweep runs often rather than only when someone happens to resume
    the exact branch a crashed run left behind.
    """
    prune_stale_worktrees(bank_root=bank_root)

    questions = list_question_files(bank_root=bank_root, layout=layout)
    sessions = list_unfinished_sessions(bank_root=bank_root, layout=layout)
    issues = list_open_issues(bank_root=bank_root)

    def about(session) -> str:
        # What the draft changes. A branch holds the whole bank: the Guide told a person their draft of four
        # questions held ten, six of them "not mine" (a tester, 2026-12-29).
        try:
            changed = questions_changed_on_branch(session.branch_name, bank_root=bank_root, layout=layout, fetch=False)
        except RuntimeError:  # its branch can't be read: the title still says which it is
            changed = []
        return str(changed or "(none committed yet)")

    parts = ["QUESTIONS:", "\n".join(questions) if questions else "(none yet)", "", "UNFINISHED SESSIONS:"]
    parts.append(
        "\n".join(
            f"branch={s.branch_name} title={s.title!r} questions={about(s)}"
            for s in sessions
        )
        if sessions else "(none)"
    )
    parts += ["", "OPEN ISSUES:"]
    parts.append(
        "\n".join(f"#{i['number']}: {i['title']} ({i['url']})" for i in issues) if issues else "(none)"
    )
    return "\n".join(parts)


def _issue_number_text(value) -> str:
    """
    Normalize a tool's integer issue number into the "#46"-or-"46" string
    the orchestration layer's own parser already accepts. Kept as text
    rather than tightening those dataclasses to int, so this change stays
    confined to how Concierge speaks and doesn't reach into
    agents/planned_authoring.py's own validation.
    """
    return "" if value in (None, "") else str(value)


def _handoff_reply(relative_path: str) -> str:
    """What the model is told once a handoff is accepted, by start_work_on_question or start_now alike."""
    return (
        f"Handing off work on '{relative_path}' now. Tell the user briefly that this is "
        f"starting; nothing else happens in this conversation until they come back."
    )


def build_tool_executor(
    execute_issue_action: Optional[Callable] = None,
    execute_issue_edit: Optional[Callable] = None,
    posted_sources: Optional[dict] = None,
) -> tuple:
    """
    Build this session's tool executor, plus the ConciergeTurnOutcome the
    session loop reads after each turn.

    `execute_issue_action`/`execute_issue_edit` are the orchestration
    layer's own functions (agents/planned_authoring.py) — a ParsedIssueAction
    or ParsedIssueEdit in, a plain-text outcome summary out. They are
    passed in rather than imported so this module still never performs a
    git/repo write itself, exactly as before the tool conversion. A caller
    that passes neither simply can't reach those two tools; they report
    that plainly rather than pretending to have worked.

    `posted_sources` maps (bank name, issue number) to the attachments that
    issue already carries from this sitting — in a new issue's body, or a
    comment on an existing one. The caller owns it and passes the same dict
    to every Concierge stretch, so returning to an issue after a Planner
    session doesn't post the same photo again; omitted, it lasts one stretch.

    Returns (executor, outcome).
    """
    outcome = ConciergeTurnOutcome()
    if posted_sources is None:
        posted_sources = {}

    def _post_sources_on(bank_name: str, issue_number: str) -> str:
        """
        One comment on an existing issue carrying every attachment it
        doesn't have yet — "" when there is none, or no way to comment.
        Only a new issue's body used to get them (round of 2026-10-12), so
        a photo sent for an issue that already existed stayed in the chat.
        """
        already = posted_sources.setdefault((bank_name, issue_number), [])
        missing = [source for source in outcome.sources if source not in already]
        if not missing or execute_issue_edit is None:
            return ""
        result = str(execute_issue_edit(ParsedIssueEdit(
            issue_number=issue_number, bank_name=bank_name, comment="\n\n".join([SOURCES_HEADING] + missing),
        )))
        if not result.startswith("Error"):
            already.extend(missing)
        return f"\n{result}"

    def _execute(tool_name: str, tool_input: dict) -> str:
        # Bank-scoped tools all start the same way; the two that aren't
        # (finish_session, and any unknown name) fall through below.
        if tool_name == "finish_session":
            outcome.finished = True
            return "The sitting is over. Say a brief goodbye; nothing further will happen after this."

        if tool_name == REPORT_PROBLEM:  # belongs to no bank (agents/reporting.py)
            return execute_report_tool(tool_input, "concierge")

        if tool_name == CHANGE_DISPLAY:
            return execute_change_display(tool_input, "concierge")
        if tool_name == SHOW_PAGE:  # agents/show_page_tool.py: checks its own bank name, if any
            return execute_show_page(tool_input, "concierge")
        if tool_name == READ_APP_DOCS:  # agents/app_docs.py: no bank
            return execute_read_app_docs(tool_input)
        if tool_name == analysis_chat.ANALYZE:  # agents/analysis_chat.py: names its own bank
            return analysis_chat.execute(tool_input)
        if tool_name == SWITCH_ASSISTANT:  # agents/assistant_switch.py: no bank
            return execute_switch_assistant(tool_input)
        if tool_name == EDIT_INSTRUCTIONS:  # agents/instructions_tool.py: the person's own copy, no bank
            return execute_edit_instructions(tool_input, "concierge")

        if tool_name in web_access.TOOL_NAMES:
            return web_access.execute(tool_name, tool_input, "concierge")

        if tool_name in guide_work.TOOL_NAMES:  # agents/guide_work.py: what the Guide does with a question itself
            try:
                bank = _resolved_bank(tool_input)
                return guide_work.execute(tool_name, _with_the_banks_path(tool_input, bank), bank)
            except ValueError as e:
                return f"Error: {e}"

        if tool_name in RULE_TOOL_NAMES:
            # My rules in every bank belong to no bank; a bank's rules and my rules for one bank resolve it.
            if tool_input.get("where") not in ("bank", "mine_bank"):
                return execute_rule_tool(tool_name, tool_input, None, "concierge")
            try:
                rules_bank = _resolved_bank(tool_input)
            except ValueError as e:
                return f"Error: {e}"
            return execute_rule_tool(tool_name, tool_input, rules_bank.path, "concierge", bank_name=rules_bank.name)

        try:
            bank = _resolved_bank(tool_input)
        except ValueError as e:
            return f"Error: {e}"
        bank_root = bank.path
        tool_input = _with_the_banks_path(tool_input, bank)

        try:
            if tool_name == "survey_bank":
                return _survey_bank(bank_root, bank.layout)

            if tool_name == "read_question_description":
                return (
                    read_question_plan(_required(tool_input, "relative_path"), bank_root=bank_root, layout=bank.layout)
                    or "(no description recorded for this question yet)"
                )

            if tool_name == "read_question_file":
                return read_question_file(
                    _required(tool_input, "relative_path"), bank_root=bank_root, layout=bank.layout,
                )

            if tool_name == "read_question_metadata":
                return (
                    read_question_metadata(_required(tool_input, "relative_path"), bank_root=bank_root, layout=bank.layout)
                    or "(no metadata recorded for this question)"
                )

            if tool_name == "view_issue":
                issue = view_issue(int(_required(tool_input, "number")), bank_root=bank_root)
                parent = issue.get("parent") or {}
                branches = issue.get("branches") or []
                branch_lines = "\n".join(
                    f"- {b['branch']} — {b['title']} "
                    f"({'closes this issue on merge' if b['closes_on_merge'] else 'part of this issue'})"
                    for b in branches
                ) or "(none yet)"
                # Its text, then its comments, with images on GitHub read into text (agents/issue_context.py).
                return (
                    f"#{issue['number']}: {issue['title']} ({issue['state']})\n\n{readable_text(issue, bank_root)}\n\n"
                    f"Parent: {'#' + str(parent['number']) if parent.get('number') else '(none)'}\n"
                    f"Sub-issues: {issue.get('subIssues') or '(none)'}\n"
                    f"Branches already reserved for this issue:\n{branch_lines}"
                )

            if tool_name == "preview_question":
                return _preview_question(_required(tool_input, "relative_path"), bank_root, bank.layout, bank.name,
                                         tool_input.get("branch_name") or "")

            if tool_name == "print_sheet":
                return _print_sheet(tool_input, bank)

            if tool_name == "export_to_moodle":
                several = [p for p in (tool_input.get("relative_paths") or []) if isinstance(p, str) and p.strip()]
                if several:
                    return _several_to_moodle(several, bank)
                if tool_input.get("relative_path") or tool_input.get("category") is None:
                    return _export_to_moodle(_required(tool_input, "relative_path"), bank, str(tool_input.get("branch_name") or ""))
                return _category_to_moodle(str(tool_input["category"]), bank)

            if tool_name == "create_or_use_issue":
                if execute_issue_action is None:
                    return "Error: creating issues and branches isn't available in this session."
                branches = [("NEW", p) for p in (tool_input.get("new_question_paths") or [])]
                branches += [("EDIT", p) for p in (tool_input.get("edit_question_paths") or [])]
                # Several questions are a batch (its instructions, 1_job): the orchestrator
                # makes each one's sub-issue and draft when the batch starts, so drafts made
                # here are never used. Live 2026-10-23: three made anyway took 67 s on GitHub,
                # and the batch's own first draft had to be named "_2" beside an unused stub.
                batch_instead = len(branches) > 1 and not tool_input.get("start_now")
                if batch_instead:
                    from agents.orchestrator import why_no_batch
                    batch_instead = not why_no_batch()
                if batch_instead:
                    branches = []
                action = str(_required(tool_input, "action")).upper()
                bank_name = tool_input.get("bank_name", "")
                issue_body = tool_input.get("issue_body", "") or ""
                summary = execute_issue_action(ParsedIssueAction(
                    action=action,
                    bank_name=bank_name,
                    issue_number=_issue_number_text(tool_input.get("issue_number")),
                    issue_parent=_issue_number_text(tool_input.get("parent_issue_number")),
                    issue_title=tool_input.get("issue_title", "") or "",
                    issue_body=_with_sources(issue_body, outcome.sources) if action == "CREATE_NEW" else issue_body,
                    branches=branches,
                    closes_on_merge=bool(tool_input.get("closes_on_merge")),
                ))
                text = str(summary)
                if batch_instead and not text.startswith("Error"):
                    text += ("\nNo drafts were made: several questions run as a batch, and the orchestrator makes "
                             "each one's sub-issue and draft. Call hand_to_orchestrator with this issue next.")
                if action == "CREATE_NEW" and getattr(summary, "issue_number", None) is not None:
                    # Its body already carries them (_with_sources above).
                    already = posted_sources.setdefault((bank_name, str(summary.issue_number)), [])
                    already.extend(source for source in outcome.sources if source not in already)
                elif action == "USE_EXISTING" and not text.startswith("Error"):
                    text += _post_sources_on(bank_name, _issue_number_text(tool_input.get("issue_number")).lstrip("#"))

                if tool_input.get("start_now"):
                    reserved = getattr(summary, "reserved", [])
                    if len(reserved) != 1:
                        # None reserved, or several (which one is the
                        # user's to say, through start_work_on_question):
                        # said plainly, so the model can't claim a start.
                        return text + "\nNothing was started: start_now needs exactly one branch reserved in this call."
                    branch_name, relative_path = reserved[0]
                    # Exactly what start_work_on_question would decide; the
                    # branch was created a moment ago, so no existence check.
                    outcome.decision = ParsedConciergeDecision(
                        mode="EDIT", bank_name=bank_name, relative_path=relative_path, resume_branch=branch_name,
                        user_language=tool_input.get("user_language", "") or "",
                    )
                    return text + "\n" + _handoff_reply(relative_path)
                return text

            if tool_name == "edit_issue":
                if execute_issue_edit is None:
                    return "Error: editing issues isn't available in this session."
                return execute_issue_edit(ParsedIssueEdit(
                    issue_number=_issue_number_text(_required(tool_input, "issue_number")),
                    bank_name=tool_input.get("bank_name", ""),
                    title=tool_input.get("title", "") or "",
                    body=tool_input.get("body", "") or "",
                    state=str(tool_input.get("state", "") or "").upper(),
                    close_reason=tool_input.get("close_reason", "") or "",
                    new_parent=_issue_number_text(tool_input.get("parent_issue_number")),
                    remove_parent=bool(tool_input.get("remove_parent")),
                    comment=tool_input.get("comment", "") or "",
                    assign=[str(x) for x in tool_input.get("assign") or [] if str(x).strip()],
                    unassign=[str(x) for x in tool_input.get("unassign") or [] if str(x).strip()],
                ))

            if tool_name == "start_new_question":
                # One new question with no issue (the one road's condition 2, Michele, 2026-11-01): the
                # path here is a proposal; the Planner's first step reserves it, renamed if it is taken.
                from agents.new_question import file_name_for, save_path_for
                from agents.question_bank import list_question_files
                taken = {p.replace("\\", "/").rsplit("/", 1)[-1]
                         for p in list_question_files(bank_root=bank_root, layout=bank.layout)}
                save_path = save_path_for(str(tool_input.get("category") or ""),
                                          file_name_for(_required(tool_input, "name"), taken))
                outcome.decision = ParsedConciergeDecision(
                    mode="NEW", bank_name=bank.name, save_path=save_path, relative_path=save_path,
                    user_language=tool_input.get("user_language", "") or "",
                    request=str(tool_input.get("request") or "").strip(),
                )
                return _handoff_reply(save_path)

            if tool_name == "start_work_on_question":
                relative_path = _required(tool_input, "relative_path")
                resume_branch = _required(tool_input, "resume_branch")
                # An invented name used to crash the sitting at the Planner's
                # fetch (2026-08-01; again on 2026-10-12, 'q/129/...'), so it
                # is refused here, naming the real branch when there is one.
                if not branch_exists_on_origin(resume_branch, bank_root=bank_root):
                    return _no_such_branch(resume_branch, relative_path, bank_root, bank.layout)
                outcome.decision = ParsedConciergeDecision(
                    mode="EDIT",
                    bank_name=tool_input.get("bank_name", ""),
                    relative_path=relative_path,
                    resume_branch=resume_branch,
                    user_language=tool_input.get("user_language", "") or "",
                )
                return _handoff_reply(relative_path)

            if tool_name in QUIZ_TOOL_NAMES:
                return _quiz_tool(tool_name, tool_input, bank, show=True)

            if tool_name == "hand_to_orchestrator":
                from agents.orchestrator import BatchHandoff, why_no_batch
                problem = why_no_batch()
                if problem:
                    return f"Error: nothing was handed over: {problem}."
                number = int(_required(tool_input, "issue_number"))
                issue = view_issue(number, bank_root=bank_root)  # RuntimeError for a request that doesn't exist
                outcome.batch = BatchHandoff(bank_name=bank.name, issue=number,
                                             user_language=tool_input.get("user_language", "") or "")
                return (f"Handing issue #{number} ({issue['title']}) to the orchestrator now. Tell the user "
                        f"briefly; nothing else happens in this conversation until they come back.")

            if tool_name == "list_repo_files":
                return "\n".join(list_repo_files(bank_root=bank_root)) or "(empty repo)"

            if tool_name == "read_repo_file":
                return read_repo_file(_required(tool_input, "relative_path"), bank_root=bank_root)

            if tool_name in MATERIAL_TOOL_NAMES:
                return execute_material_tool(tool_name, tool_input, bank_root)

            if tool_name == "write_repo_file":
                relative_path = _required(tool_input, "relative_path")
                write_repo_file(
                    relative_path, _required(tool_input, "content"), _required(tool_input, "message"),
                    bank_root=bank_root,
                )
                return f"'{relative_path}' written and pushed."

            if tool_name in ("check_bank_change", "apply_bank_change"):
                return _bank_change(tool_name, tool_input, bank)

            if tool_name == "delete_repo_file":
                relative_path = _required(tool_input, "relative_path")
                delete_repo_file(
                    relative_path, _required(tool_input, "message"), bank_root=bank_root, layout=bank.layout,
                )
                return f"'{relative_path}' deleted and pushed."

            if tool_name == "create_repo_branch":
                branch_name = _required(tool_input, "branch_name")
                create_repo_branch(branch_name, bank_root=bank_root)
                return f"Branch '{branch_name}' created."

            if tool_name == "delete_repo_branch":
                branch_name = _required(tool_input, "branch_name")
                delete_repo_branch(branch_name, bank_root=bank_root)
                return f"Branch '{branch_name}' deleted."

            if tool_name == "merge_branch_to_main":
                branch_name = _required(tool_input, "branch_name")
                if not tool_input.get("add_anyway"):
                    # A road into the bank like Add to bank: each question the branch changes passes
                    # STACK's check and its own tests first (agents/own_tests.py).
                    from agents import editor_store  # the STACK client, where tests and the stand-in put theirs
                    refusal = own_tests.merge_refusal(_questions_to_merge(branch_name, bank),
                                                      editor_store.StackApiClient())
                    if refusal:
                        return refusal
                merged = []
                with contextlib.suppress(ValueError, RuntimeError, OSError):  # only to show it afterwards
                    merged = _questions_to_merge(branch_name, bank)
                merge_branch_to_main(branch_name, bank_root=bank_root)
                # The bank's lists are read again, and the question shows as it now is in the bank.
                emit("concierge", "bank_changed", "Added to your bank.", bank_name=bank.name, merged=True)
                if len(merged) == 1:
                    execute_show_page({"page": "question", "bank_name": bank.name, "relative_path": merged[0][0]}, "concierge")
                # A batch's draft merged here: its batch notices, and closes its request if it was the last.
                from agents.batch import notice_merge_of
                notice_merge_of(bank.name, branch_name)
                return f"Branch '{branch_name}' merged into the default branch."

        except (ValueError, RuntimeError, OSError) as e:
            # Every real failure below a tool call — a bad path, a missing
            # argument, a repo command that failed — comes back to the
            # agent as a retryable result rather than crashing the sitting.
            return f"Error: {e}"

        return f"Error: unknown tool '{tool_name}'."

    return _execute, outcome


def describe_bank_list() -> str:
    """
    The bank list as the system prompt states it, so Concierge starts every
    sitting already knowing what exists instead of spending a tool call to
    find out.

    WHY THIS ISN'T A TOOL ANYMORE: the old `list_banks` was 17% of all
    Concierge tool traffic measured over this project's logs (88 of 522
    calls) — 88 round-trips to learn a short, static list that was known
    before the conversation started. Degrades to a plain sentence if
    nothing is configured, the same way agents/concierge_session.py's own
    intro does.
    """
    try:
        banks = list_known_banks()
    except RuntimeError:
        return "No question bank is configured yet."
    if not banks:
        return "No question bank is configured yet."
    lines = "\n".join(f"- {b.name}" for b in banks)
    return f"You can work in these question banks:\n{lines}"


def build_concierge_system_prompt() -> str:
    """
    The system prompt with this session's real bank list filled in, then the
    person's own rules (agents/rules.py, issue #13). Not a bank's rules: the
    Concierge works across every bank.
    """
    return with_rules(agent_prompt("concierge", bank_list=describe_bank_list()), include_bank=False)


def concierge_turn(
    backend: AgentBackend,
    conversation_history: list,
    user_message: str,
    tool_executor: Optional[Callable] = None,
    stop_when: Optional[Callable[[], bool]] = None,
) -> AgentResponse:
    """
    Send one message to Concierge and return its reply.
    `conversation_history` is a list of {"role", "content"} dicts — the
    caller (agents/concierge_session.py) owns and grows it across turns;
    this function does not mutate it.

    `tool_executor` comes from build_tool_executor(), together with the
    ConciergeTurnOutcome the caller inspects afterwards. It's optional only
    so a caller with nothing to execute (a read-only probe, a test) still
    gets working read tools; such a session simply can never reach a
    decision.

    `stop_when` (normally the outcome's `decided`) ends the turn as soon as
    start_work_on_question or finish_session has been accepted, without the
    extra request that used to ask for a closing sentence — 21 s for the
    "A presto." of 1 Oct 2026. See AgentBackend.generate()'s stop_when; the
    caller supplies a fixed line when the model wrote nothing alongside.
    """
    if tool_executor is None:
        tool_executor, _ = build_tool_executor()
    return backend.generate(
        system_prompt=build_concierge_system_prompt(),
        user_message=user_message,
        tools=build_concierge_tools(),
        tool_executor=getting_on(tool_executor),
        conversation_history=conversation_history,
        agent_label="concierge",
        max_tool_rounds=MAX_TOOL_ROUNDS,
        stop_when=stop_when,
        # Concierge replies are chat the user reads — decisions travel as
        # tool calls, never as a fenced payload — so an embedded code fence
        # must not swallow the prose around it (see _finalize_response_text
        # in agents/backend.py; confirmed live on the Planner 2026-09-02).
        strip_code_fence=False,
    )
