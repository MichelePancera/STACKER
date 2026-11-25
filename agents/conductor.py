"""
The conductor: STACKER's build run by our code while the thinking happens in
the person's own CLI (docs/skills_and_tools_design.md, section 4; build step 4).

THE IDEA. In the app our code calls the models. Here it is turned inside out:
the person's model asks `next_step` what to do, does it (or has a subagent do
it) and hands the result to `submit`; our code checks the result with the
same checks the app runs and answers one of three things:

- "next": the step passed, and here is what comes next;
- "retry": here is the precise error, do the same step again;
- "stop": why, in words, for the person.

THIS FIRST PIECE: the Author step only, starting from a plan the person
already has (a file or text). It ends with the question written to a file,
made import-safe; nothing is written to a bank, no branch or PR is made, and
no model is called by our code. Still to come, after Michele's comments on
the design note: the Planner and the review as steps, the students as
subagents, the bank tools (save, PR, merge).

THE SAME CHECKS, IN THE SAME ORDER, AS THE APP. A round reads the Author's
reply, mends and checks the fields, then asks the engine, with the very
functions the app's build round uses (agents/authoring_loop.py's read_reply,
check_fields and check_with_engine). What is this module's own is the round's
bookkeeping, written to the same limits as the app's loop
(propose_and_validate_question): 3 rounds (MAX_ROUNDS); one free retry per
round for a reply that never reached the engine (it doesn't parse, a diff
doesn't apply, the fields aren't a usable question); a stop when STACK's
same error comes twice in a row, or when the engine can't be reached.
A change to the app's round bookkeeping must reach this one too, until the
app itself runs on the conductor (an open question for Michele, section 7).

NOT THE APP'S, ON PURPOSE (each a model call our code would make, which
here is the person's own model's job or not built yet):
- the Retriever's or the reference desk's sheets: the Author reads what it
  needs with the `read_reference_file` tool (the same files, by path);
- the person's materials and the bank's issues (read_issue): not offered yet.

THE STATE. One JSON file per run in the conductor folder (CONDUCTOR_DIR in
.env, else experiments/conductor/): the plan, the round, the open ticket,
the fields so far, what failed. A closed terminal loses nothing: next_step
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

from agents.authoring_loop import MAX_ROUNDS, check_fields, check_with_engine, read_reply

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONDUCTOR_DIR_ENV = "CONDUCTOR_DIR"
DEFAULT_CONDUCTOR_DIR = os.path.join(_PROJECT_ROOT, "experiments", "conductor")

# A run's steps. Only the Author's is built; "done" and "stopped" end a run.
AUTHOR, DONE, STOPPED = "author", "done", "stopped"

# The words the person's model reads with each Author step: how to run it and how to hand it back.
# DRAFT (2026-11-25, Claude, unattended): Michele to read and shorten.
_HOW_TO_RUN = (
    "Run this step as the subagent `stacker-author` if you have it. If you don't, do it yourself, "
    "using only the instructions and the message below: they are everything the app's Author gets.\n"
    "Tools for this step: `read_reference_file` (a STACK cheat-sheet, documentation page or example, by "
    "path; the path 'menu' lists them all).\n"
    "Hand the reply back with `submit`: this run, this ticket, and the whole reply as `result`, in one "
    "of the two forms the instructions' Reply part gives."
)


class ConductorError(Exception):
    """A request the conductor can't act on (no such run, a ticket not the open step's), in words."""


@dataclass
class Answer:
    """What the conductor says: "next", "retry" or "stop" (submit), or the step itself (next_step)."""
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


def start(plan: str, title: str = "", existing_xml: str = "", bank: str = "", save_as: str = "") -> dict:
    """
    A new run of the Author step, from an agreed plan. `existing_xml`: the
    question being revised ("" for a new one). `bank`: a configured bank's
    name, for its rules (agents/rules.py) and the STACK version of its Moodle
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
    run = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
    state = {
        "run": run, "step": AUTHOR, "round": 1, "ticket": secrets.token_hex(8),
        "plan": plan, "title": title or "Question", "bank": bank,
        "existing_xml": existing_xml or "", "existing_fields": existing_fields, "instruction": instruction,
        "save_as": save_as or os.path.join(conductor_dir(), f"{run}.xml"),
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
    _save(state)
    return state


def next_step(run: str) -> Answer:
    """The open step of a run: the Author's instructions and message with the ticket, or how the run ended."""
    state = _load(run)
    if state["step"] == DONE:
        return Answer("done", _done_text(state), run)
    if state["step"] == STOPPED:
        return Answer("stop", _stopped_text(state), run)
    from agents.author import build_author_system_prompt
    from agents.question_editor import author_message
    message = author_message(state["plan"], state["reference_fields"], state["instruction"],
                             state["retry_feedback"])
    head = (f"Run {run}: the Author step, round {state['round']} of {MAX_ROUNDS}. Ticket: {state['ticket']}\n"
            f"{_HOW_TO_RUN}")
    text = (f"{head}\n\n=== THE AUTHOR'S INSTRUCTIONS ===\n{build_author_system_prompt(_bank_root(state['bank']))}"
            f"\n\n=== THE MESSAGE ===\n{message}")
    return Answer("step", text, run, state["ticket"])


def submit(run: str, ticket: str, result: str, client_factory: Optional[Callable] = None) -> Answer:
    """
    The Author's reply for the open step, checked as the app checks a build
    round. The ticket must be the open step's: anything else is refused and
    changes nothing.
    """
    state = _load(run)
    if state["step"] != AUTHOR:
        return Answer("done" if state["step"] == DONE else "stop",
                      "This run has ended; nothing was changed.\n" +
                      (_done_text(state) if state["step"] == DONE else _stopped_text(state)), run)
    if not ticket or ticket != state["ticket"]:
        raise ConductorError("That ticket isn't the open step's (an old or unknown one), so nothing was checked. "
                             "Call next_step for the open step and its ticket.")
    if client_factory is None:
        from agents.stack_api_client import StackApiClient
        client_factory = StackApiClient
    client = client_factory()
    answer = _check_round(state, result or "", client)
    state["ticket"] = secrets.token_hex(8) if state["step"] == AUTHOR else ""
    _save(state)
    answer.run, answer.ticket = run, state["ticket"]
    if answer.verdict == "retry":
        answer.text += f"\n\nCall next_step for round {state['round']}'s message (ticket {state['ticket']})."
    return answer


# --- One round, as the app's loop runs it --------------------------------------------------------------------

def _fixes_note(state: dict) -> str:
    return ("\n\nThe build also changed your fields; keep these changes:\n" + "\n".join(state["name_fixes"])
            if state["name_fixes"] else "")


def _failed(state: dict, text: str) -> None:
    state["failures"].append({"round": state["round"], "text": text})


def _end_round(state: dict) -> Answer:
    """The round is spent: the next one, or a stop after the last."""
    state["round"] += 1
    state["format_retry_used"] = False
    state["round_entry_feedback"] = state["retry_feedback"]
    if state["round"] > MAX_ROUNDS:
        state["round"] = MAX_ROUNDS
        return _stop(state, "exhausted_rounds",
                     f"Stopped after {MAX_ROUNDS} rounds, still not passing; no question was written. "
                     f"The last failure:\n{state['retry_feedback']}")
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
                               state["title"], client, _code_tools(), say=_quiet)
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
        return _end_round(state)

    engine = check_with_engine(checked.xml, client, _bank_root(state["bank"]), say=_quiet)
    if engine.observation.problems:
        problems = engine.observation.problems
        _failed(state, "\n".join(problems))
        state["reference_fields"] = fields
        state["retry_feedback"] = "\n".join(problems) + _fixes_note(state)
        state["previous_failure_messages"] = problems
        return _end_round(state)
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
    return _end_round(state)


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
    return Answer("next", _done_text(state))


def _done_text(state: dict) -> str:
    lines = [f"PASSED in round {state['round']} of {MAX_ROUNDS}. The question, import-safe: {state['result_path']}"]
    if state.get("deviations"):
        lines.append(f"Where the build or the Author departed from the plan (review each):\n{state['deviations']}")
    if state.get("observations"):
        lines.append("Test cases expecting less than full marks whose outcome differed (judge each):\n" +
                     "\n".join(f"- {o}" for o in state["observations"]))
    if state.get("answers_tried"):
        lines.append(state["answers_tried"])
    lines.append("Next, not built in this mode yet: the students' try, the review with the teacher, and the "
                 "save to the bank. Meanwhile: `preview` to try it, and the person imports the file.")
    return "\n\n".join(lines)


def _stopped_text(state: dict) -> str:
    return state.get("stop_text") or f"This run stopped ({state['stopped_reason']})."


def _code_tools() -> tuple:
    """The code tools of the pipeline in use (agents/pipelines.py): the mends that cost nothing."""
    try:
        from agents import pipelines
        return pipelines.chosen().tools
    except Exception:  # noqa: BLE001 - a pipeline that won't read leaves the mends off, as an edit does
        return ()
