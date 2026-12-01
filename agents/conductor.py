"""
The conductor: STACKER's build run by our code while the thinking happens in
the person's own CLI (docs/skills_and_tools_design.md, section 4).

THE IDEA. In the app our code calls the models. Here it is turned inside out:
the person's model asks `next_step` what to do, does it (or has a subagent do
it) and hands the result to `submit`; our code checks the result with the
same code the app runs and answers one of three things:

- "next": the step passed, and here is what comes next;
- "retry": here is the precise error, do the same step again;
- "stop": why, in words, for the person.

THE STEPS SO FAR, from a plan the person already has (a file or text), as the
app's build runs ours (agents/retrieved_authoring.py), each step a model call
the app would make:
1. the reference desk for the whole question (agents/docs_reader.py): the docs
   finder names pages from the index, then one docs reader per part copies
   out the lines the question needs; code keeps only lines really there;
2. the Author writes the fields, with those quotes beside its instructions;
3. our checks on the reply, then the engine; on a failed round, the desk again
   for what went wrong (its quotes ride in the retry message, as in the app),
   and the Author again;
4. the question passed: it is written import-safe to a file, and the students
   switched on in Settings (agents/students.py) try it at once, blind, through
   the same tools as in the app (agents/student_view.py's BlindQuestion);
   their findings come back with STACK's own reply to their answers, re-run.
Nothing is written to a bank, no branch or PR is made, and no model is called
by our code. Still to come: the Planner and the review as steps, the bank
tools (save, PR, merge).

THE SAME CODE, IN THE SAME ORDER, AS THE APP. The Author's reply, fields and
engine go through agents/authoring_loop.py's read_reply, check_fields and
check_with_engine; the desk's calls are worded by agents/docs_reader.py's
finder_message and reader_message, read by its parse_pages and parse_reply,
and put together by its gather and the desk's shelved. What is this
module's own is the bookkeeping, to the app's limits: 3 rounds (MAX_ROUNDS);
one free retry per round for a reply that never reached the engine; a stop
when STACK's same error comes twice in a row, or when the engine can't be
reached; one free retry for a finder's or a reader's reply that doesn't read
(the desk's _ask), then nothing from it. A change to the app's bookkeeping
must reach this one too, until the app itself runs on the conductor (Claude's
decision for Michele, 2026-11-25: once the conductor is whole).

WHERE IT DIFFERS FROM THE APP, ON PURPOSE:
- the Author's own question to the desk (`ask_docs`, the desk's third moment):
  a subagent can't wait for other steps, so here the Author has
  `read_reference_file`, the app's own tool when the desk is off;
- a pipeline without the docs reader (the Retriever's pasted sheets): not
  offered yet; the Author then reads sheets with `read_reference_file`;
- the person's materials and the bank's issues: not offered yet.

THE STATE. One JSON file per run in the conductor folder (CONDUCTOR_DIR in
.env, else experiments/conductor/). A closed terminal loses nothing: next_step
on the same run gives the open step again, with the same ticket.

THE TICKET. Each step's answer carries one; submit refuses any other, so a
step can't be skipped, answered twice or answered from an old message.
"""

import json
import os
import secrets
import time
from dataclasses import dataclass
from typing import Callable, Optional

from agents.authoring_loop import (MAX_ROUNDS, _join_reference_sections, _with_sheets, check_fields,
                                   check_with_engine, new_reference, read_reply)

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONDUCTOR_DIR_ENV = "CONDUCTOR_DIR"
DEFAULT_CONDUCTOR_DIR = os.path.join(_PROJECT_ROOT, "experiments", "conductor")

# A run's steps; "done" and "stopped" end a run.
FINDER, READER, AUTHOR, STUDENTS, DONE, STOPPED = ("docs_finder", "docs_reader", "author", "students", "done",
                                                    "stopped")
# The plugin's subagents (plugin/stacker/agents/, made by tools/build_plugin.py), as Claude Code names them.
SUBAGENTS = {FINDER: "stacker:docs-finder", READER: "stacker:docs-reader", AUTHOR: "stacker:author",
             "breaker": "stacker:breaker", "student": "stacker:student"}

# The words telling the person's model how to run each step and hand it back.
# DRAFT (2026-11-25, Claude, unattended): Michele to read and shorten.
_RUN_AS = ("Run this step as the subagent `{agent}` if you have it; if you don't, do it yourself, using only "
           "the instructions and the message below: they are everything the app's {role} gets.")
_HAND_BACK = "Hand the reply back with `submit`: this run, this ticket, and the whole reply as `result`."
_AUTHOR_TOOLS = ("Tools for this step: `read_reference_file` (a STACK cheat-sheet, documentation page or "
                 "example, by path; the path 'menu' lists them all).")
_READERS = ("One reader per part: a reader sees one part, never the others. Hand each reply back with "
            "`submit`: this run, this ticket, the part's number as `part`, and the reader's whole reply as "
            "`result`. (Doing them all yourself: one `submit` with no `part` and as `result` a JSON object "
            "mapping each part's number to its reply, e.g. {\"1\": \"...\", \"2\": \"...\"}.)")
# What the person's own model reads by default: what to start, not the step's text (17k characters for the
# Author), which the subagent fetches itself, so the main conversation doesn't carry it twice.
_BRIEF_ONE = ("Start the subagent `{agent}` with the message \"run {run}\". It fetches its step (next_step with "
              "full=true) and hands it back (submit) itself; then call next_step again. Without subagents: call "
              "next_step with full=true and do the step yourself.")
_STUDENT_HAND_BACK = ("Try the question with `show_question`, `check_answer` and `submit_answers` (this run and your "
                      "name as `student` in each). End with `submit` where your instructions say report_findings: "
                      "this run, this ticket, your name as `student`, and as `result` your findings as a JSON "
                      "list ([] when nothing is wrong), {format}")


def _report_format() -> str:
    """How a finding is written, from report_findings' own schema (agents/students.py): in the app the tool
    holds the student to it; here a subagent only reads it (live run of 2026-11-25: without it one student
    wrote `problem` for why_wrong, the other plain sentences, and both were lost)."""
    from agents.students import REPORT_FINDINGS_TOOL
    item = REPORT_FINDINGS_TOOL["input_schema"]["properties"]["findings"]["items"]
    fields = []
    for name, spec in item["properties"].items():
        kind = "|".join(spec["enum"]) if "enum" in spec else spec["type"]
        fields.append(f"`{name}` ({kind}{': ' + spec['description'] if spec.get('description') else ''})")
    return ("each finding an object with " + "; ".join(fields) + ". Required: " +
            ", ".join(f"`{name}`" for name in item["required"]) + ".")


def _report_shape_problems(findings: list) -> list:
    """The findings not written as report_findings takes them, as "finding N: why"."""
    from agents.students import ABOUT, REPORT_FINDINGS_TOOL, _decoded
    required = REPORT_FINDINGS_TOOL["input_schema"]["properties"]["findings"]["items"]["required"]
    problems = []
    for number, entry in enumerate(findings, start=1):
        entry = _decoded(entry)
        if not isinstance(entry, dict):
            problems.append(f"finding {number} is not an object")
            continue
        missing = [name for name in required if not str(entry.get(name) or "").strip()]
        if missing:
            problems.append(f"finding {number} has no {', '.join(missing)}")
        elif str(entry["about"]).strip().lower() not in ABOUT:
            problems.append(f"finding {number}'s about is not one of {', '.join(ABOUT)}")
    return problems
_BRIEF_STUDENTS = ("Start one subagent per student, all at once, each with the message \"run {run}, student NAME\" "
                   "for NAME in: {names}, as `stacker:NAME`. Each tries the question blind and hands back its own "
                   "findings; when all have, call next_step again. Without subagents: call next_step with "
                   "full=true and the student's name, and be that student yourself, from its text alone.")
_BRIEF_PARTS = ("Start one subagent `{agent}` per part, all at once, each with the message \"run {run}, part N\" "
                "for N in: {parts}. Each fetches its part (next_step with full=true and its part) and hands it "
                "back (submit with its part) itself; when all have, call next_step again. Without subagents: "
                "call next_step with full=true and do them yourself.")


class ConductorError(Exception):
    """A request the conductor can't act on (no such run, a ticket not the open step's), in words."""


@dataclass
class Answer:
    """What the conductor says: the step itself (next_step), or "next", "retry", "stop", "done" (submit)."""
    verdict: str          # "step", "next", "retry", "stop" or "done"
    text: str             # in words, for the person's model
    run: str = ""
    ticket: str = ""


def _quiet(*_args, **_kwargs):
    """The progress log's emit, silenced: inside an MCP server, stdout is the protocol's."""


def conductor_dir() -> str:
    return os.environ.get(CONDUCTOR_DIR_ENV) or DEFAULT_CONDUCTOR_DIR


def _path(run: str) -> str:
    if not run or not all(c.isalnum() or c in "-_" for c in run):
        raise ConductorError(f"'{run}' isn't a run's name. Start one with next_step and a plan.")
    return os.path.join(conductor_dir(), f"{run}.json")


def _load(run: str) -> dict:
    try:
        with open(_path(run), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise ConductorError(f"There is no run '{run}'. Start one with next_step and a plan.") from None


def _save(state: dict) -> None:
    os.makedirs(conductor_dir(), exist_ok=True)
    path = _path(state["run"])
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)  # whole or not at all: a crash mid-write leaves the last state


def _bank_root(bank: str) -> Optional[str]:
    if not bank:
        return None
    from agents.question_banks import resolve_bank
    return resolve_bank(bank).path


def _steps_off() -> tuple:
    """The house rules the pipeline in use switches off (agents/pipeline_steps.py), as the app's build skips them."""
    try:
        from agents import pipelines
        from agents.build_blocks import author_steps_off
        return author_steps_off(pipelines.chosen().settings)
    except Exception:  # noqa: BLE001 - a pipeline that won't read leaves every check on
        return ()


def _code_tools() -> tuple:
    """The code tools of the pipeline in use (agents/pipelines.py): the mends, the desk's shelves."""
    try:
        from agents import pipelines
        return pipelines.chosen().tools
    except Exception:  # noqa: BLE001 - a pipeline that won't read leaves them off, as an edit does
        return ()


# --- The desk, rebuilt from the run's state (its shortlist is code: the same request ranks the same) -----------

_DESKS: dict = {}


def _desk(state: dict):
    from agents.docs_reader import ReferenceDesk
    whole_on = "whole_examples" in state.get("code_tools", ())   # the same switch as the app's (agents/code_tools.py)
    key = (state["plan"], state["docs_on"], state["examples_on"], whole_on)
    if key not in _DESKS:
        examples = None
        if state["examples_on"]:
            from agents.examples_catalog import load_catalog
            examples = load_catalog() or None
        _DESKS.clear()  # one run at a time, as a person works
        _DESKS[key] = ReferenceDesk(state["plan"], None, None, docs=state["docs_on"], examples=examples,
                                    whole_examples=whole_on)
    return _DESKS[key]


def _corpus(state: dict):
    lookup = state["lookup"]
    return _desk(state)._corpus(lookup["request"], "", lookup["search"])


def _start_lookup(state: dict, kind: str, failure: str = "") -> bool:
    """The desk's lookup for the whole question ("job") or a failure; False when the pipeline has no desk."""
    if not (state["docs_on"] or state["examples_on"]):
        state["step"] = AUTHOR
        return False
    from agents.retrieved_authoring import AUTHOR_JOB
    desk = _desk(state)
    request, search = desk.job_request(AUTHOR_JOB) if kind == "job" else desk.failure_request(AUTHOR_JOB, failure)
    state["lookup"] = {"kind": kind, "request": request, "search": search, "retry": "", "parts": [],
                       "pending": [], "quotes": {}, "answers": {}}
    state["step"] = FINDER
    if _corpus(state) is None:
        _end_lookup(state, "")  # nothing on any shelf: straight to the Author
        return False
    return True


def _end_lookup(state: dict, text: str) -> None:
    """The lookup's quotes reach the Author: round 1's beside its instructions, a failure's in the retry message."""
    lookup = state.pop("lookup")
    if lookup["kind"] == "job":
        state["reference_text"] = text
    else:
        added = new_reference(text, f"{state['reference_text']}\n\n{state['extra_reference']}")
        state["extra_reference"] = "\n\n".join(part for part in (state["extra_reference"], added) if part)
    state["step"] = AUTHOR


# --- Starting, asking, answering ----------------------------------------------------------------------

def start(plan: str, title: str = "", existing_xml: str = "", bank: str = "", save_as: str = "") -> dict:
    """
    A new run from an agreed plan. `existing_xml`: the question being revised
    ("" for a new one). `bank`: a configured bank's name, for its rules
    (agents/rules.py) and the STACK version of its Moodle
    (agents/bank_settings.py); nothing is written to it. `save_as`: where the
    passing question is written (else beside the run's state).
    """
    from agents.plan_answer_tests import answer_test_notes
    from agents.retrieved_authoring import _REVISE_INSTRUCTION, _WRITE_INSTRUCTION
    if not (plan or "").strip():
        raise ConductorError("Give the plan (`plan` or `plan_path`): the Author builds from an agreed plan.")
    _bank_root(bank)  # a bank's name that isn't configured is said now, not at the first submit
    existing_fields = ""
    if (existing_xml or "").strip():
        from agents.question_fields_bridge import render_fields_view
        from agents.question_model import parse_question_xml
        existing_fields = render_fields_view(parse_question_xml(existing_xml))
    # The task, as the app's build words it (agents/retrieved_authoring.py), with the notes on the
    # answer tests the plan names.
    instruction = _REVISE_INSTRUCTION if existing_fields.strip() else _WRITE_INSTRUCTION
    test_notes, _covered = answer_test_notes(plan)
    if test_notes:
        instruction = f"{instruction}\n\n{test_notes}"
    tools = _code_tools()
    run = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
    state = {
        "run": run, "step": AUTHOR, "round": 1, "ticket": secrets.token_hex(8),
        "plan": plan, "title": title or "Question", "bank": bank,
        "existing_xml": existing_xml or "", "existing_fields": existing_fields, "instruction": instruction,
        "save_as": save_as or os.path.join(conductor_dir(), f"{run}.xml"),
        "code_tools": list(tools), "steps_off": list(_steps_off()), "docs_on": "docs_reader" in tools, "examples_on": "examples_reader" in tools,
        "reference_text": "", "extra_reference": "",   # the desk's quotes: round 1's, and the failures'
        # The round's bookkeeping, as the app's loop keeps it (propose_and_validate_question):
        "reference_fields": existing_fields,   # what the next reply's diff applies to
        "retry_feedback": None,                # what the next message says failed
        "round_entry_feedback": None,          # what this round set out to fix
        "format_retry_used": False,            # the round's one free retry, for a reply that never reached STACK
        "previous_failure_messages": None,     # STACK's last failure, for "the same error twice"
        "name_fixes": [],                      # what the build itself changed in the fields
        "failures": [],                        # [{"round", "text"}], every failed attempt
        "stopped_reason": "", "result_path": "", "deviations": "", "answers_tried": "",
    }
    _start_lookup(state, "job")
    _save(state)
    return state


def next_step(run: str, part: Optional[int] = None, full: bool = True, student: str = "") -> Answer:
    """
    The open step of a run, or how the run ended. `full`: the step's own
    instructions and message, with its ticket, for whoever does it (a
    subagent, or the person's model itself); else a few lines saying what to
    start. `part`: one reader's part only. `student`: which student, on the
    students' step.
    """
    state = _load(run)
    if state["step"] == DONE:
        return Answer("done", _done_text(state), run)
    if state["step"] == STOPPED:
        return Answer("stop", _stopped_text(state), run)
    if not full:
        return Answer("step", f"Run {run}: {_step_name(state)}.\n{_brief(state)}", run)
    head = f"Run {run}: {_step_name(state)}. Ticket: {state['ticket']}"
    if state["step"] == READER:
        text = _reader_step(state, _parts_asked(state, part))
    elif state["step"] == STUDENTS:
        text = _student_step(state, _student_asked(state, student))
    else:
        text = {FINDER: _finder_step, AUTHOR: _author_step}[state["step"]](state)
    return Answer("step", f"{head}\n{text}", run, state["ticket"])


def _brief(state: dict) -> str:
    if state["step"] == STUDENTS:
        return _BRIEF_STUDENTS.format(run=state["run"], names=", ".join(_students_waiting(state)))
    agent = SUBAGENTS[state["step"]]
    if state["step"] == READER:
        waiting = [str(n) for n in state["lookup"]["pending"] if str(n) not in state["lookup"]["answers"]]
        return _BRIEF_PARTS.format(agent=agent, run=state["run"], parts=", ".join(waiting))
    return _BRIEF_ONE.format(agent=agent, run=state["run"])


def _parts_asked(state: dict, part: Optional[int]) -> list:
    pending = state["lookup"]["pending"]
    if part is None:
        return pending
    if int(part) not in pending:
        raise ConductorError(f"Part {part} isn't one waiting to be read; the parts waiting: "
                             f"{', '.join(map(str, pending))}.")
    return [int(part)]


def submit(run: str, ticket: str, result: str, client_factory: Optional[Callable] = None,
           part: Optional[int] = None, student: str = "") -> Answer:
    """
    The open step's result, checked with the app's own code. The ticket must
    be the open step's: anything else is refused and changes nothing.
    """
    state = _load(run)
    if state["step"] in (DONE, STOPPED):
        return Answer("done" if state["step"] == DONE else "stop",
                      "This run has ended; nothing was changed.\n" +
                      (_done_text(state) if state["step"] == DONE else _stopped_text(state)), run)
    if not ticket or ticket != state["ticket"]:
        raise ConductorError("That ticket isn't the open step's (an old or unknown one), so nothing was checked. "
                             "Call next_step for the open step and its ticket.")
    if state["step"] == FINDER:
        answer = _submit_finder(state, result or "")
    elif state["step"] == STUDENTS:
        answer = _submit_student(state, result or "", student, client_factory)
        if answer.verdict in ("retry", "received"):
            _save(state)
            answer.run, answer.ticket = run, state["ticket"]
            return answer
    elif state["step"] == READER:
        answer = _submit_reader(state, result or "", part)
        if answer is None:  # a part handed back, others still out: the same ticket stays open
            _save(state)
            waiting = [str(n) for n in state["lookup"]["pending"] if str(n) not in state["lookup"]["answers"]]
            return Answer("next", f"Part {part} received; still out: {', '.join(waiting)}.", run, state["ticket"])
    else:
        if client_factory is None:
            from agents.stack_api_client import StackApiClient
            client_factory = StackApiClient
        answer = _check_round(state, result or "", client_factory())
    state["ticket"] = "" if state["step"] in (DONE, STOPPED) else secrets.token_hex(8)
    _save(state)
    answer.run, answer.ticket = run, state["ticket"]
    if state["step"] not in (DONE, STOPPED):
        answer.text += f"\n\nNext: call next_step for {_step_name(state)} (ticket {state['ticket']})."
    return answer


def _step_name(state: dict) -> str:
    if state["step"] == STUDENTS:
        return "the students, trying the question that passed"
    if state["step"] in (FINDER, READER):
        about = "the whole question" if state["lookup"]["kind"] == "job" else f"round {state['round'] - 1}'s failure"
        who = "the docs finder" if state["step"] == FINDER else "the docs readers"
        return f"{who}, for {about}"
    return f"the Author, round {state['round']} of {MAX_ROUNDS}"


# --- The desk's two steps --------------------------------------------------------------------------------

def _finder_step(state: dict) -> str:
    from agents.definitions import agent_prompt
    from agents.docs_reader import FINDER_VALUES, finder_message
    lookup = state["lookup"]
    message, tail = finder_message(lookup["request"], _corpus(state), [], [])
    if lookup["retry"]:
        message = f"{message}\n\nYOUR LAST REPLY DIDN'T READ: {lookup['retry']}"
    return (f"{_RUN_AS.format(agent=SUBAGENTS[FINDER], role='docs finder')}\n{_HAND_BACK}\n\n"
            f"=== THE DOCS FINDER'S INSTRUCTIONS ===\n{agent_prompt('docs_finder', **FINDER_VALUES)}\n\n{tail}"
            f"\n\n=== THE MESSAGE ===\n{message}")


def _submit_finder(state: dict, reply: str) -> Answer:
    from agents.docs_reader import DocsReplyError, parse_pages
    lookup, corpus = state["lookup"], _corpus(state)
    try:
        pages = parse_pages(reply, corpus, ())
    except DocsReplyError as problem:
        if not lookup["retry"]:
            lookup["retry"] = str(problem)
            return Answer("retry", f"The finder's reply didn't read: {problem}")
        pages = []
    lookup["retry"] = ""
    if not pages:
        _end_lookup(state, "")
        return Answer("next", "No page named, so no quotes this time.")
    lookup["parts"] = [[page, label, text] for page in pages for label, text in corpus.parts(page)]
    lookup["pending"] = list(range(1, len(lookup["parts"]) + 1))
    state["step"] = READER
    return Answer("next", f"The finder named: {', '.join(pages)} ({len(lookup['parts'])} part(s) to read).")


def _reader_step(state: dict, parts: list) -> str:
    from agents.definitions import agent_prompt
    from agents.docs_reader import offer_for, part_counts, reader_message
    lookup = state["lookup"]
    corpus, counts = _corpus(state), part_counts(lookup["parts"])
    lines = [_READERS, "", f"=== EACH READER'S INSTRUCTIONS ===\n{agent_prompt('docs_reader')}"]
    for number in parts:
        page, label, text = lookup["parts"][number - 1]
        # What the reader may answer besides quotes (WHOLE, PART:), as the app's desk offers it.
        message = reader_message(lookup["request"], label, text, offer_for(corpus, page, counts[page]))
        if lookup["retry"]:
            message += f"\n\nYOUR LAST REPLY DIDN'T READ: {lookup.get('problems', {}).get(str(number), '')}"
        lines.append(f"\n=== PART {number}: THE MESSAGE ===\n{message}")
    return "\n".join(lines)


def _reader_reply(saved):
    """A reader's reply as the run's state keeps it (a dict; a list of quotes before 2026-11-26), read back."""
    from agents.docs_reader import ReaderReply, WholeChoice
    if not saved:
        return ReaderReply()
    if isinstance(saved, list):
        return ReaderReply(quotes=saved)
    whole = saved.get("whole")
    return ReaderReply(quotes=saved.get("quotes", []), boxes=saved.get("boxes", []),
                       whole=WholeChoice(**whole) if whole else None)


def _submit_reader(state: dict, result: str, part: Optional[int]) -> Optional[Answer]:
    """
    One reader's reply (`part`), or all of them as a JSON object. None while
    other parts are still out; once every part waiting has its reply, they are
    read together, as the app's desk reads its readers.
    """
    from dataclasses import asdict
    from agents.docs_reader import DocsReplyError, gather, offer_for, parse_reply, part_counts
    lookup = state["lookup"]
    if part is not None:
        number = _parts_asked(state, part)[0]
        if str(number) in lookup["answers"]:
            raise ConductorError(f"Part {number} was handed back already.")
        lookup["answers"][str(number)] = result
        if any(str(n) not in lookup["answers"] for n in lookup["pending"]):
            return None
        replies = lookup["answers"]
    else:
        try:
            replies = json.loads(result)
            if not isinstance(replies, dict):
                raise ValueError("not an object")
        except ValueError:
            return Answer("retry", "The result isn't a JSON object mapping each part's number to its reader's "
                                   'reply, e.g. {"1": "...", "2": "..."}. Nothing was read; send it again.')
    lookup["answers"] = {}
    problems, still = {}, []
    corpus, counts = _corpus(state), part_counts(lookup["parts"])
    for number in lookup["pending"]:
        page, _label, text = lookup["parts"][number - 1]
        try:
            # Kept as a plain dict: the run's state is written as JSON.
            lookup["quotes"][str(number)] = asdict(parse_reply(str(replies.get(str(number), "")), text,
                                                               offer_for(corpus, page, counts[page])))
        except DocsReplyError as problem:
            problems[str(number)] = str(problem)
            still.append(number)
    if still and not lookup["retry"]:
        # The desk's _ask: a reply that doesn't read is asked once more, free; then nothing from it.
        lookup["retry"], lookup["pending"], lookup["problems"] = "yes", still, problems
        return Answer("retry", "These parts' replies didn't read: " +
                      "; ".join(f"part {n}: {problems[str(n)]}" for n in still))
    read = [(page, label, text, _reader_reply(lookup["quotes"].get(str(number))))
            for number, (page, label, text) in enumerate(lookup["parts"], 1)]
    blocks, wholes = gather(read, corpus)
    text = _desk(state).shelved(blocks, wholes)
    kind = lookup["kind"]
    _end_lookup(state, text)
    kept = text.count("\n=== ")
    return Answer("next", f"{kept} passage(s) kept for the Author" +
                  (" (beside its instructions)." if kind == "job" else " (in its retry message)."))


# --- The Author's step and one round, as the app's loop runs it ----------------------------------------

def _author_step(state: dict) -> str:
    from agents.author import build_author_system_prompt
    from agents.question_editor import author_message
    instructions = build_author_system_prompt(_bank_root(state["bank"]))
    reference = _join_reference_sections(state["reference_text"], "", "")
    message = author_message(state["plan"], state["reference_fields"], state["instruction"],
                             _with_sheets(state["retry_feedback"], state["extra_reference"]))
    return (f"{_RUN_AS.format(agent=SUBAGENTS[AUTHOR], role='Author')}\n{_AUTHOR_TOOLS}\n"
            f"{_HAND_BACK} The reply is in one of the two forms the instructions' Reply part gives.\n\n"
            f"=== THE AUTHOR'S INSTRUCTIONS ===\n{instructions}" + (f"\n\n{reference}" if reference else "") +
            f"\n\n=== THE MESSAGE ===\n{message}")


def _fixes_note(state: dict) -> str:
    return ("\n\nThe build also changed your fields; keep these changes:\n" + "\n".join(state["name_fixes"])
            if state["name_fixes"] else "")


def _failed(state: dict, text: str) -> None:
    state["failures"].append({"round": state["round"], "text": text})


def _end_round(state: dict, reached_stack: bool) -> Answer:
    """The round is spent: the next one (after the desk, for a failure STACK found), or a stop after the last."""
    state["round"] += 1
    state["format_retry_used"] = False
    state["round_entry_feedback"] = state["retry_feedback"]
    if state["round"] > MAX_ROUNDS:
        state["round"] = MAX_ROUNDS
        return _stop(state, "exhausted_rounds",
                     f"Stopped after {MAX_ROUNDS} rounds, still not passing; no question was written. "
                     f"The last failure:\n{state['retry_feedback']}")
    if reached_stack:
        # As the app re-reads for a retry: not after a format mistake the checks already named exactly
        # (live 2026-10-09: the Retriever misread those as STACK problems).
        _start_lookup(state, "failure", state["retry_feedback"])
    return Answer("retry", f"Round {state['round'] - 1} failed:\n{state['retry_feedback']}")


def _stop(state: dict, reason: str, text: str) -> Answer:
    state["step"], state["stopped_reason"] = STOPPED, reason
    state["stop_text"] = text
    return Answer("stop", text)


def _check_round(state: dict, reply: str, client) -> Answer:
    entry = state["round_entry_feedback"]
    change, fields, problem = read_reply(reply, state["reference_fields"], entry, say=_quiet)
    checked = None
    if problem is None:
        checked = check_fields(fields, state["existing_fields"], state["plan"], state["existing_xml"],
                               state["title"], client, tuple(state["code_tools"]), say=_quiet,
                               steps_off=tuple(state.get("steps_off", ())))
        fields = checked.fields
        for note in checked.name_fixes + [f"Code tidied the fields: {fix}" for fix in checked.tidied]:
            if note not in state["name_fixes"]:
                state["name_fixes"].append(note)
        if checked.problems:
            problem = "Your response isn't a usable question yet:\n" + "\n".join(f"- {p}" for p in checked.problems)
            fixes = checked.name_fixes + checked.tidied
            if fixes:
                problem += "\n\nThe build also changed your fields; keep these changes:\n" + "\n".join(fixes)
    if problem is not None:
        # Nothing reached STACK: the round's one free retry, then the round is spent (the app's loop does the same).
        if fields is not None:
            state["reference_fields"] = fields
        state["retry_feedback"] = (f"{entry}\n\nAdditionally, your latest response had a format problem that "
                                   f"must not recur:\n{problem}") if entry else problem
        if not state["format_retry_used"]:
            state["format_retry_used"] = True
            _failed(state, f"{problem}\n[Recovered without spending a round: the Author is asked again.]")
            return Answer("retry", f"The reply never reached STACK (this doesn't spend the round):\n{problem}")
        _failed(state, problem)
        return _end_round(state, reached_stack=False)

    # The (tree, answer test) earlier rounds' model answers failed on, kept in the state as pairs (it is saved
    # as JSON between calls): a draft passing without one is a warning for the review (check_with_engine).
    missed = {tuple(pair) for pair in state.get("missed_tests", [])}
    engine = check_with_engine(checked.xml, client, _bank_root(state["bank"]), say=_quiet,
                               steps_off=tuple(state.get("steps_off", ())), missed_before=missed)
    state["missed_tests"] = sorted([list(pair) for pair in missed])
    if engine.observation.problems:
        problems = engine.observation.problems
        _failed(state, "\n".join(problems))
        state["reference_fields"] = fields
        state["retry_feedback"] = "\n".join(problems) + _fixes_note(state)
        state["previous_failure_messages"] = problems
        return _end_round(state, reached_stack=True)
    result = engine.check_result
    if result.connection_error:
        _failed(state, f"UNREACHABLE: {result.connection_error}")
        return _stop(state, "api_unreachable",
                     f"STACK couldn't be reached ({result.connection_error}): an infrastructure problem, not one "
                     "another attempt fixes. Start the STACK-API (README step 4), then start a new run.")
    if result.passed:
        return _passed(state, engine.xml, client, fields, change, engine.observation, result)
    if result.messages and result.messages == state["previous_failure_messages"]:
        _failed(state, "\n".join(result.messages))
        return _stop(state, "stuck_error",
                     "Stopped: STACK's same error came twice in a row with different fields, so another rewrite "
                     "is very unlikely to fix it; it needs a person's look:\n" + "\n".join(result.messages))
    _failed(state, "\n".join(result.messages))
    state["reference_fields"] = fields
    state["retry_feedback"] = "\n".join(result.messages) + _fixes_note(state)
    state["previous_failure_messages"] = result.messages
    return _end_round(state, reached_stack=True)


def _passed(state, xml, client, fields, change, observation, result) -> Answer:
    """The variants just tested become the students' (issue #60); the question is written import-safe."""
    from agents import bank_settings
    from agents.moodle_import_defaults import make_import_safe
    from agents.seed_choice import deploy_checked_seeds
    xml = deploy_checked_seeds(xml, client)
    xml = bank_settings.apply(make_import_safe(xml), bank_settings.settings_for(_bank_root(state["bank"])))
    path = os.path.abspath(state["save_as"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(xml)
    state["step"], state["result_path"] = DONE, path
    state["reference_fields"] = fields
    state["deviations"] = "\n".join(part for part in [change.deviations.strip(), *state["name_fixes"]] if part)
    state["answers_tried"] = observation.table or ""
    state["observations"] = [str(o) for o in result.observations]
    from agents.students import students_on
    names = students_on()
    if names:
        state["step"] = STUDENTS
        state["trial"] = {"students": names, "reports": {}, "refused": [], "started": {}, "tries": {},
                          "submissions": {}, "late": []}
        return Answer("next", f"PASSED in round {state['round']} of {MAX_ROUNDS}, written to {path}; "
                              f"now the students try it: {', '.join(names)}.")
    return Answer("next", _done_text(state))


def _done_text(state: dict) -> str:
    lines = [f"PASSED in round {state['round']} of {MAX_ROUNDS}. The question, import-safe: {state['result_path']}"]
    if state.get("findings_text"):
        lines.append(state["findings_text"] + "\n(The Planner's review isn't a step here yet: go through each "
                     "finding with the person, and change the question only when they ask.)")
    if state.get("deviations"):
        lines.append(f"Where the build or the Author departed from the plan (review each):\n{state['deviations']}")
    if state.get("observations"):
        lines.append("Test cases expecting less than full marks whose outcome differed (judge each):\n" +
                     "\n".join(f"- {o}" for o in state["observations"]))
    if state.get("answers_tried"):
        lines.append(state["answers_tried"])
    lines.append("Next, not built in this mode yet: the review with the teacher, and the save to the bank. "
                 "Meanwhile: `preview` to try it, and the person imports the file.")
    return "\n\n".join(lines)


def _stopped_text(state: dict) -> str:
    return state.get("stop_text") or f"This run stopped ({state['stopped_reason']})."


# --- The students, blind, as the app runs them (agents/students.py) ------------------------------------------

# One BlindQuestion per student of a run, kept while the server runs: it learns the inputs from the first
# look and numbers the feedback boxes, as in the app. Its count of submissions is also in the state.
_BLIND: dict = {}


def _students_waiting(state: dict) -> list:
    trial = state["trial"]
    return [name for name in trial["students"] if name not in trial["reports"]]


def _student_asked(state: dict, student: str) -> str:
    waiting = _students_waiting(state)
    if student not in waiting:
        raise ConductorError(f"Say which student: one of {', '.join(waiting)}." if not student else
                             f"'{student}' isn't a student still trying; still trying: {', '.join(waiting)}.")
    return student


def _blind(state: dict, student: str, client):
    from agents.student_view import BlindQuestion
    key = (state["run"], student)
    if key not in _BLIND:
        with open(state["result_path"], encoding="utf-8") as f:
            _BLIND[key] = BlindQuestion(f.read(), client)
        _BLIND[key].submissions = state["trial"]["submissions"].get(student, 0)
    return _BLIND[key]


def _student_step(state: dict, student: str) -> str:
    from agents.definitions import agent_prompt
    from agents.student_view import BlindQuestion
    from agents.students import START_LOOK_FIRST
    # Its variants are its deployed seeds: counted from the file, with no engine and nothing kept.
    with open(state["result_path"], encoding="utf-8") as f:
        question = BlindQuestion(f.read(), None)
    return (f"{_RUN_AS.format(agent=SUBAGENTS[student], role=student)}\n"
            f"{_STUDENT_HAND_BACK.format(format=_report_format())}\n\n"
            f"=== YOUR INSTRUCTIONS ===\n{agent_prompt(student)}\n\n"
            f"=== THE MESSAGE ===\n{START_LOOK_FIRST.format(variants=question.variants)}")


def _client():
    from agents.stack_api_client import StackApiClient
    return StackApiClient()


def student_tool(run: str, student: str, name: str, tool_input: dict, client_factory: Optional[Callable] = None) -> str:
    """One call of a student's tool (show_question, check_answer, submit_answers) on the run's passing question."""
    from agents.student_view import STUDENT_TOOL_NAMES, student_tool_executor
    from agents.students import TIME_LIMIT, TIME_UP, _clock
    state = _load(run)
    if state["step"] != STUDENTS:
        raise ConductorError("The students aren't trying this run's question now.")
    student = _student_asked(state, student)
    if name not in STUDENT_TOOL_NAMES:
        raise ConductorError(f"There is no student tool '{name}'.")
    trial = state["trial"]
    started = trial["started"].setdefault(student, _clock())
    if _clock() - started > TIME_LIMIT:
        if student not in trial["late"]:
            trial["late"].append(student)
            _save(state)
        return TIME_UP
    question = _blind(state, student, (client_factory or _client)())
    result = student_tool_executor(question)(name, tool_input)
    trial["tries"].setdefault(student, []).append([name, tool_input])
    trial["submissions"][student] = question.submissions
    _save(state)
    return result


def _submit_student(state: dict, result: str, student: str, client_factory) -> Answer:
    """One student's report: refused once when its answers can't be re-run (as the app does), then kept."""
    from agents.students import (_as_list, _decoded, _findings_from, _report_refusal, _typed, findings_text)
    student = _student_asked(state, student)
    trial = state["trial"]
    raw = _decoded(result)
    findings = raw.get("findings", []) if isinstance(raw, dict) else raw
    if findings is None:
        findings = []
    if not isinstance(findings, list) and _as_list(findings) == [] and (result or "").strip() not in ("", "[]"):
        return Answer("retry", "The result isn't the findings as JSON: a list of findings (or an object with "
                               "`findings`), an empty list when nothing is wrong.")
    shape = _report_shape_problems(findings)
    if shape:
        # Every time, as the app's tool schema would: nothing is recorded in a form the review can't read.
        return Answer("retry", "Not recorded: " + "; ".join(shape) + ". Write " + _report_format() + " Then submit again.")
    tries = [(name, tool_input, "") for name, tool_input in trial["tries"].get(student, [])]
    client = (client_factory or _client)()
    question = _blind(state, student, client)
    if student not in trial["refused"]:
        refusal = _report_refusal(findings, question, _typed(tries))
        if refusal:
            trial["refused"].append(student)
            return Answer("retry", refusal)
    trial["reports"][student] = [vars(f) for f in _findings_from(student, findings, question, _typed(tries))]
    waiting = _students_waiting(state)
    if waiting:
        return Answer("received", f"{student}'s findings recorded; still trying: {', '.join(waiting)}.")
    # Every student has reported: numbered F1, F2, ... across them, in their order, for the review.
    from agents.students import StudentFinding
    numbered = [StudentFinding(**entry) for name in trial["students"] for entry in trial["reports"][name]]
    for index, finding in enumerate(numbered, start=1):
        finding.number = f"F{index}"
    state["findings"] = [vars(f) for f in numbered]
    # No judge_findings here: the review isn't a step of the CLI yet (_done_text says what to do instead).
    state["findings_text"] = findings_text(numbered, verdicts_with="") or "The students found nothing wrong."
    for name in trial["students"]:
        _BLIND.pop((state["run"], name), None)
    state["step"] = DONE
    return Answer("next", _done_text(state))
