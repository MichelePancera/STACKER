"""
The planner bench (2026-11-05; docs/small_steps_planner.md): how well a Planner plans a question with a
teacher, measured end to end from a question of our banks.

    python tools/planner_bench.py --dry-run --cases B2,B21                     # scripted: free
    python tools/planner_bench.py --planner small --cases-file tools/author_bench/bank_cases.json --set simple
    python tools/planner_bench.py --planner ours --model glm-5.3-flash ...     # today's Planner, on GLM
    python tools/planner_bench.py --planner small --build ...                  # then built by Small steps

Every real run is billed and waits for Michele's go.

A TOPIC CASE (2026-11-28, Michele: "choose the topics randomly without knowing what's in the questions, so we
can see how many times random topics fall in what we have"): a case with `want`, a few lines on the question
a teacher wants, written by someone who never saw the banks, and no question of its own (`bank` is only where
the Planner reads; `path` only names it). The teacher answers from the want; nothing is measured against an
original, only what the search found, what the teacher chose and what was built. The run's searches and
choices are in its folder's similar_choices.jsonl, never in the app's own log.

ONE CASE. A question of our banks (tools/author_bench/bank_cases.json) is what a simulated teacher wants
(tools/planner_bench/teacher.md; a fixed model, --teacher-model, so it doesn't move when the Planner's
does). The teacher writes a short request, as a teacher would, then answers the Planner, turn by turn,
until the plan is ready for Build it, the teacher stops, or --max-turns.

THE ARMS (--planner):
- small: Small steps' Planner (agents/small_planner.py), every step on --model (GLM-5.3 Flash, the
  model of the Small steps loops: Michele, 2026-11-05, "deve essere lo stesso"), the plan library
  searched with the case's own question left out;
- ours: today's Planner (agents/planner.py's plan_turn), on --model, with its similar_questions tool
  (agents/similar_questions.py) searching the same library, or answering "off" with --library off;
- bank: no conversation, the plan the teacher agreed in the bank (the ceiling: today's author bench).

WHAT IS MEASURED, per case: ready or not, how many messages the teacher wrote, how close the plan came
to the question (agents/plan_reader.py's fidelity: per part its box, what counts as right and
follow-through, the number of parts, values drawn or not; for the small arm from the plan's form, for
ours from its prose plan written as the form's rows by the plan listener on --reader-model, and for every
arm from the built question with --build), the original's mistakes found in the plan, the differences in
words, the cost by agent, the time. With --build the plan is built by the pipeline's block (Small steps), as the author bench builds.

OURS END TO END (2026-11-06, Michele: "test the main pipeline ... using Haiku as the largest model"):
--build-pipeline standard builds the plan with ours (the author block, with the code tools its pipeline file
turns on: the docs finder and readers, the tidy steps), on --model, as the app builds a locked plan: the
plan's REFERENCE POINTERS and ADDITIONAL LANGUAGES split off, the pages the Planner read and pointed to in
the reference cache, nothing of the bank's original sitting. --review then runs what the app runs after a
build: the two students on a draft that passed, and the Planner's first review turn (on --model; only the
read-only tools work, as in tools/review_bench.py). --others-model sets the model of every agent the bench
doesn't otherwise set (the Retriever, the docs finder and reader, the students), their recommended ones
when not given. No git, no bank write, no second round: the review's decision is recorded, not acted on.

    python tools/planner_bench.py --planner ours --dry-run --build --build-pipeline standard --review --cases B68
    python tools/planner_bench.py --planner ours --model claude-haiku-5-5 --others-model claude-haiku-5-5 \\
        --build --build-pipeline standard --review --cases B68,B72,B75,B6,B58
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
import traceback

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from agents.backend import AgentResponse  # noqa: E402
from agents.plan_form import PlanForm  # noqa: E402
from agents.plan_reader import compare, fidelity, form_from_xml  # noqa: E402
from agents.pricing import response_cost_usd  # noqa: E402
from tools import only_haiku  # noqa: E402

RESULTS_DIR = os.path.join(PROJECT_ROOT, "experiments", "planner_bench")
TEACHER_PROMPT_PATH = os.path.join(PROJECT_ROOT, "tools", "planner_bench", "teacher.md")
REFERENCE_MODEL = only_haiku.HAIKU          # glm-5.3-flash until 2026-12-29 (tools/only_haiku.py)
TEACHER_MODEL = "claude-haiku-5-5"           # the instrument: fixed, whatever the Planner's model
TEACHER_LABEL = "simulated_teacher"
MAX_TURNS = 8
BUILD_IT = "yes, build it"


# --- The cases ------------------------------------------------------------------------------------------

def load_cases(path: str, wanted: str = "", set_name: str = "") -> list:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    cases = data["cases"] if isinstance(data, dict) else data
    if set_name:
        cases = [c for c in cases if c.get("set") == set_name]
    if wanted:
        ids = [w.strip() for w in wanted.split(",") if w.strip()]
        cases = [c for c in cases if c["id"] in ids]
    return cases


def original_xml(case: dict, bank_root: str) -> str:
    """The case's question as it was finally built (its `final` commit, else the last one to change it); "" if never.
    A case with `open` wants a question of the open bank (2026-11-26): its file in the open bank's clone."""
    if case.get("open"):
        from agents.open_bank import open_bank_dir
        leaf = case["open"].rstrip("/").rsplit("/", 1)[-1]
        path = os.path.join(open_bank_dir(), "questions", *case["open"].split("/"), f"{leaf}.xml")
        if not os.path.isfile(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()
    name = case["path"].rsplit("/", 1)[-1]
    xml_path = f"questions/{case['path']}/{name}.xml"
    final = case.get("final") or subprocess.run(
        ["git", "log", "--all", "-1", "--format=%h", "--", xml_path], cwd=bank_root, capture_output=True,
        text=True, encoding="utf-8", stdin=subprocess.DEVNULL).stdout.strip()
    if not final:
        return ""
    result = subprocess.run(["git", "show", f"{final}:{xml_path}"], cwd=bank_root, capture_output=True, text=True,
                            encoding="utf-8", stdin=subprocess.DEVNULL)
    return result.stdout if result.returncode == 0 else ""


def _fields_view(xml: str) -> str:
    from agents.human_edit import fields_text_from_xml
    try:
        return fields_text_from_xml(xml)
    except ValueError:
        return xml


# --- The simulated teacher ------------------------------------------------------------------------------

def _teacher_prompt() -> str:
    with open(TEACHER_PROMPT_PATH, encoding="utf-8") as f:
        return f.read().split("\n---\n", 1)[-1].strip()


class ScriptedTeacher:
    """--dry-run's teacher: a fixed request, then yes to everything, then "Yes, build it." Free."""

    REQUEST = "A question on differentiating a power of x, with the power drawn at random."

    def __init__(self):
        self.messages = []

    def generate(self, **kwargs):
        message = kwargs.get("user_message", "")
        self.messages.append(message)
        if "Write your first message" in message:
            text = self.REQUEST
        elif "ready" in message.lower().split("the assistant's last message:")[-1][:400] or "build" in message[-600:].lower():
            text = "Yes, build it."
        else:
            text = "Yes."
        return AgentResponse(text=text, model="claude-haiku-4-5", input_tokens=0, output_tokens=0,
                             agent_label=kwargs.get("agent_label", ""))


def teacher_turn(backend, original: str, transcript: list) -> tuple:
    """(the teacher's message, its response): the request when the transcript is empty, else the next answer."""
    from tools.author_bench import teacher_reply
    shown = original.strip()[:20000]
    if not transcript:
        task = "Write your first message: the request."
    else:
        # The last message whole, once: cut at 400 characters it read as a plan cut off, and the teacher spent
        # turns asking for the rest (the bench, 2026-11-05: B71, B80, B10).
        talk = "\n\n".join(f"{'YOU' if t['who'] == 'teacher' else 'THE ASSISTANT'}: {t['text']}" for t in transcript[-9:-1])
        task = (f"THE CONVERSATION SO FAR:\n{talk or '(nothing before)'}\n\nTHE ASSISTANT'S LAST MESSAGE:\n"
                f"{transcript[-1]['text']}\n\nWrite your next message.")
    response = backend.generate(system_prompt=_teacher_prompt(), user_message=f"THE QUESTION YOU WANT:\n{shown}\n\n{task}",
                                agent_label=TEACHER_LABEL, strip_code_fence=False)
    text, _dropped = teacher_reply(response.text or "")
    return text or (response.text or "").strip(), response


# --- The scripted Planners (--dry-run) ----------------------------------------------------------------

class ScriptedSmallSteps:
    """--dry-run's small Planner steps, one backend for all four: valid rows for whatever is asked. Free."""

    DRAFTS = {
        "what": "GOAL | the derivative of a power of x\nASKS | calculate\nCOURSE | the power rule\n"
                "KEYWORDS | derivative power rule\nPART 1 ASK | the derivative of x^n",
        "values": "PARAMETER n | integer 2..9\nCASES | (none)",
        "parts": "PART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\nPART 1 ANSWER | n*x^(n-1)\n"
                 "PART 1 FOLLOWS | (none)",
        "mistakes": "PART 1 MISTAKE | x^(n-1) | 0 | the power comes down in front",
    }

    def generate(self, **kwargs):
        label, message = kwargs.get("agent_label", ""), kwargs.get("user_message", "")
        if label == "plan_router":
            said = message.rsplit("THE TEACHER'S MESSAGE:", 1)[-1].strip().lower()
            text = "stop" if said.startswith("stop") else ("pick 1" if said.startswith("pick") else
                                                           ("yes" if said.startswith("yes") else "plan"))
        elif label == "plan_listener":
            reply = message.rsplit("THE TEACHER'S REPLY:", 1)[-1]
            rows = [line for line in reply.splitlines() if "|" in line]
            text = "\n".join(rows) or "(nothing to change)"
        elif label == "plan_drafter":
            wanted = message.rsplit("WRITE THESE ROWS:", 1)[-1]
            group = ("what" if wanted.strip().startswith("GOAL") else "values" if "PARAMETER row" in wanted
                     else "parts" if "BOX (one of" in wanted else "mistakes")
            text = self.DRAFTS[group]
        else:   # plan_voice: the question asked, as it is
            ask = message.rsplit("ASK:", 1)[-1].strip()
            say = message.split("SAY:", 1)[-1].split("\n\nASK:", 1)[0].strip()
            text = " ".join(x for x in (say, ask) if x and x != "(nothing)") or "Here it is."
        return AgentResponse(text=text, model="claude-haiku-4-5", input_tokens=0, output_tokens=0, agent_label=label)


class ScriptedOurs:
    """--dry-run's Planner for the `ours` arm: saves a fixed plan ready to build on its second turn. Free."""

    PLAN = ("GOAL (non-negotiable): the derivative of a power of x\nSTRUCTURE (non-negotiable): Single part\n"
            "RANDOMIZATION (negotiable): n from 2 to 9\nANSWER TESTS (negotiable): algebraic; any equivalent form\n"
            "FEEDBACK (negotiable): mistake x^(n-1), scores 0\nPRT/QTEST SUGGESTIONS: (none)\n"
            "REFERENCE POINTERS (optional): (none)\nADDITIONAL LANGUAGES (optional): (none)")

    def __init__(self):
        self.turns = 0

    def generate(self, **kwargs):
        self.turns += 1
        if self.turns == 1 and kwargs.get("tool_executor"):
            kwargs["tool_executor"]("similar_questions", {"words": "derivative power rule"})
        if self.turns >= 2 and kwargs.get("tool_executor"):
            kwargs["tool_executor"]("save_plan_draft", {"plan": self.PLAN, "ready_to_build": True})
            text = "The plan is ready: press Build it."
        else:
            text = f"Here is a first plan:\n\n{self.PLAN}\n\nIs this what you want?"
        return AgentResponse(text=text, model="claude-haiku-4-5", input_tokens=0, output_tokens=0, agent_label="planner")


# --- One conversation -------------------------------------------------------------------------------------

def _backend(agent: str, model: str, dry_run: bool, scripted):
    if dry_run:
        return scripted
    from agents.backend_router import build_backend
    return build_backend(agent_name=agent, model=model)


def talk_small(case: dict, bank_name: str, teacher, original: str, model: str, dry_run: bool, max_turns: int,
               index=None, library: str = "on") -> dict:
    """
    The small Planner and the teacher, until ready, stopped or out of turns. `library`: "on", the plan library
    without the case's own question (only its neighbours); "with-own", the case's own question in it too (a
    request for a question almost identical to one the bank holds); "off", no similar questions at all.
    """
    from agents.small_planner import AGENTS, SmallPlanner
    scripted = ScriptedSmallSteps() if dry_run else None
    backends = {agent: _backend(agent, model, dry_run, scripted) for agent in AGENTS}
    exclude = None if library == "with-own" else _own_excluded(case, bank_name)
    # The local engine checks the drafter's Maxima (agents/plan_check.py), as it will in the app; a dry run has
    # none, and the names are checked anyway.
    client = None
    if not dry_run:
        from agents.stack_api_client import StackApiClient
        client = StackApiClient()
    planner = SmallPlanner(backends, index=None if library == "off" else index, exclude=exclude, client=client)
    teacher_responses = []
    request, response = teacher_turn(teacher, original, [])
    teacher_responses.append(response)
    turn = planner.start(request)
    turns = 1
    while not (turn.ready or turn.abandoned) and turns < max_turns:
        message, response = teacher_turn(teacher, original, planner.transcript)
        teacher_responses.append(response)
        turns += 1
        turn = planner.reply(message)
    return {"ready": turn.ready, "abandoned": turn.abandoned, "teacher_messages": turns,
            "transcript": planner.transcript, "plan": planner.plan_text(), "form": planner.form,
            "responses": planner.responses, "teacher_responses": teacher_responses, "notes": planner.notes,
            "calls": planner.calls}


def talk_ours(case: dict, bank_root: str, teacher, original: str, model: str, dry_run: bool, max_turns: int,
              similar=None) -> dict:
    """
    Today's Planner and the teacher: ready when it saves the plan ready to build, or locks it. `similar`: the
    conversation's similar questions (agents/similar_questions.py), shown in the system prompt's tail as the
    planning session shows them.
    """
    from agents.planner import build_planning_signal_executor, plan_turn
    backend = ScriptedOurs() if dry_run else _backend("planner", model, False, None)
    saved = {"plan": "", "ready": False, "origin": None}

    def save_draft(plan: str, ready: bool = False):
        saved["plan"], saved["ready"] = plan, saved["ready"] or ready

    def start_from(entry, plan: str):
        # As the planning session's _start_from: the plan saved, where it came from kept (here in memory).
        from agents.plan_origin import origin_from_entry
        save_draft(plan)
        saved["origin"] = origin_from_entry(entry, plan)

    shown = []   # the cards show_similar put on the page, for the teacher to read as a person sees them

    def show_similar(ids: list) -> str:
        cards = similar.candidates(ids)
        shown[:] = cards
        return ", ".join(f"“{c['title']}”" for c in cards)

    def planner_saves(plan: str, ready: bool = False, name: str = ""):
        # As the planning session's _planner_saves: a draft taken from a plan proposed whole keeps its origin.
        save_draft(plan, ready)
        if saved["origin"] is None and similar is not None:
            entry = similar.close_to(plan)
            if entry is not None:
                from agents.plan_origin import origin_from_entry
                from agents.similar_questions import plan_text_of
                saved["origin"], saved["origin_by_code"] = origin_from_entry(entry, plan_text_of(entry)), True

    executor, outcome = build_planning_signal_executor(save_draft=planner_saves, similar=similar, start_from=start_from,
                                                       saved_plan=lambda: saved["plan"], show_similar=show_similar)
    history, transcript, responses, teacher_responses = [], [], [], []
    turns, choice_made, as_is = 0, "", False
    while turns < max_turns:
        message, response = teacher_turn(teacher, original, transcript)
        teacher_responses.append(response)
        turns += 1
        transcript.append({"who": "teacher", "text": message})
        # A card's button, as the planning session does it (agents/planning_session.py, 2026-11-26).
        from agents.planning_session import CHOSE_NONE, CHOSE_START_FROM
        from agents.similar_questions import parse_choice, where_from
        choice = parse_choice(message) if similar is not None else None
        if choice is not None:
            kind, plan_id = choice
            choice_made = kind
            if kind == "none_of_these":
                message = CHOSE_NONE
            else:
                try:
                    entry, found_plan = similar.start(plan_id)
                except ValueError:
                    entry = None
                if entry is not None:
                    start_from(entry, found_plan)
                    if kind == "build_as_is":
                        saved["ready"], as_is = True, True
                        break
                    message = CHOSE_START_FROM.format(title=entry.title, where=where_from(entry))
        reply = plan_turn(backend, history, message, already_fetched=similar.block() if similar else "",
                          bank_root=bank_root, signal_executor=executor, stop_when=outcome.decided)
        responses.append(reply)
        history += [{"role": "user", "content": message}, {"role": "assistant", "content": reply.text or ""}]
        said = reply.text or ""
        if shown:
            # The cards, as the person sees them on the page, with the buttons the teacher may answer with.
            said += "\n\n[CARDS ON THE PAGE]\n" + "\n\n".join(
                f"ID: {c['id']}\n{c['title']} — from {c['where']}\nWhy: {c['why']}\nDiffers: {c['differs']}\n"
                f"Its plan:\n{c['plan']}" for c in shown)
            shown.clear()
        transcript.append({"who": "planner", "text": said})
        if saved["ready"] or outcome.finalized_plan is not None or outcome.abandoned:
            break
    plan = saved["plan"] if as_is else (outcome.finalized_plan or saved["plan"])
    return {"ready": bool(saved["ready"] or outcome.finalized_plan), "abandoned": outcome.abandoned,
            "teacher_messages": turns, "transcript": transcript, "plan": plan, "form": None,
            "responses": responses, "teacher_responses": teacher_responses, "notes": [], "origin": saved["origin"],
            "choice": choice_made, "origin_by_code": bool(saved.get("origin_by_code"))}


def read_plan(plan: str, model: str, dry_run: bool) -> tuple:
    """
    (the form or None, the responses): a prose plan written as the form's rows by the plan listener, as if a
    teacher had dictated it whole, so ours' plans are measured as the small one's. An instrument, like the
    teacher: one fixed model, whatever the Planner's. The reading loses some (on the bank's plans, 2026-11-05,
    GLM read 63 of 79), the same for every arm.
    """
    from agents.definitions import agent_prompt
    from agents.plan_form import ASSISTANT, apply_rows, read_rows
    from agents.small_planner import menus
    from agents.small_steps_format import ReplyError
    backend = ScriptedSmallSteps() if dry_run else _backend("plan_listener", model, False, None)
    message = (f"THE PLAN:\n(empty)\n\nWHAT THE TEACHER WAS ASKED:\nThe whole plan of the question.\n\n"
               f"THE TEACHER'S REPLY:\n{plan.strip()[:8000]}\n\n{menus()}")
    responses, problem = [], ""
    for attempt in range(3):
        response = backend.generate(system_prompt=agent_prompt("plan_listener"), agent_label="plan_reading",
                                    user_message=message + (f"\n\nYOUR LAST REPLY DIDN'T READ: {problem}" if attempt else ""),
                                    strip_code_fence=False)
        responses.append(response)
        try:
            form, _changed, _kept = apply_rows(PlanForm(), read_rows(response.text or ""), ASSISTANT, mistakes="merge")
            return form, responses
        except ReplyError as error:
            problem = str(error)
    # What of each reply reads, row by row: one the form has no field for (`WORKED SOLUTION`, the trial of
    # 2026-11-05) is dropped, not the whole plan; the reply that reads best is kept (the third try can be the
    # worst: B70). An instrument, not a step: nothing is asked again.
    def leniently(text: str) -> PlanForm:
        form = PlanForm()
        for line in (text or "").splitlines():
            try:
                form, _changed, _kept = apply_rows(form, read_rows(line), ASSISTANT, mistakes="merge")
            except ReplyError:
                continue
        return form

    def size(form: PlanForm) -> tuple:
        filled = sum(1 for p in form.parts if p.ask) + sum(1 for p in form.parts for b in p.boxes
                                                           for value in (b.kind, b.answer, b.accept) if value)
        return (len(form.parts) > 0, filled, bool(form.get("GOAL")))

    best = max((leniently(r.text) for r in responses), key=size)
    return (best if best.parts or best.get("GOAL") else None), responses


def mistakes_kept(planned: PlanForm, original: PlanForm) -> tuple:
    """(how many of the original's mistakes the plan names, how many there are), part by part, written alike."""
    def same(text: str) -> str:
        return re.sub(r"\s+", "", text or "").lower()
    found = total = 0
    for number, part in enumerate(original.parts):
        theirs = {same(m.expression) for m in planned.parts[number].all_mistakes()} if number < len(planned.parts) else set()
        for mistake in part.all_mistakes():
            total += 1
            found += same(mistake.expression) in theirs
    return found, total


def build_plan(case: dict, plan: str, bank_root: str, model: str, dry_run: bool) -> dict:
    """The plan built by Small steps' block, as the author bench builds (its helpers, read only)."""
    import tools.author_bench as author_bench
    from agents.build_blocks import build as build_with_block
    from agents.pipelines import get as get_pipeline
    from agents.stack_api_client import StackApiClient
    pipeline = get_pipeline("small_steps")
    _bank_plan, cache, name = author_bench.load_case(case, bank_root)
    steps = author_bench._step_backends("" if dry_run else model, {}, dry_run)
    if dry_run:
        author = retriever = author_bench._ScriptedAuthor(False)
    else:
        from agents.agent_settings import RECOMMENDED
        from agents.backend_router import build_backend
        author = build_backend(agent_name="author")
        retriever = build_backend(agent_name="retriever", model=RECOMMENDED["retriever"].model)
    result = build_with_block(pipeline.block, author, plan, settings=pipeline.settings, question_title=name,
                              step_backends=steps, retriever_backend=retriever, stack_api_client=StackApiClient(),
                              reference_cache=cache, bank_root=bank_root)
    return {"succeeded": result.succeeded, "stopped_reason": result.stopped_reason, "xml": result.final_xml or "",
            "responses": [r for r in result.responses if r is not None], "result": result, "plan": plan}


def _other_backend(agent: str, others_model: str):
    """An agent the bench doesn't otherwise set: on --others-model, else on its recommended model and effort."""
    from agents.agent_settings import RECOMMENDED
    from agents.backend_router import build_backend
    model = others_model or RECOMMENDED[agent].model
    effort = RECOMMENDED[agent].effort if model == RECOMMENDED[agent].model else None
    return build_backend(agent_name=agent, model=model, effort=effort)


# The three arms of the 2026-11-26 test (--arm): ours as the app ran it until that day (no code tools: the bug;
# no similar questions: no library in the main folder), with its tools but nothing of the open bank, and now.
ARMS = ("before", "tools", "now")


def arm_tools(arm: str) -> tuple:
    """The code tools ours' build gets in `arm`."""
    from agents.build_blocks import _author_tools
    from agents.pipelines import get as get_pipeline
    tools = _author_tools(get_pipeline("standard").settings)
    if arm == "before":
        return ()
    if arm == "tools":
        return tuple(tool for tool in tools if tool != "whole_examples")
    return tools


def build_ours(case: dict, plan: str, bank_root: str, model: str, dry_run: bool, others_model: str = "",
               planner_responses=(), arm: str = "now", origin=None, own_xml: str = "") -> dict:
    """
    The plan built by ours, as the app builds a locked plan (agents/planning_session.py, agents/planned_authoring.py):
    the plan without its REFERENCE POINTERS and ADDITIONAL LANGUAGES, the pointers and the pages the Planner read
    in the reference cache (from this conversation's responses), the author on `model`, the code tools ours'
    pipeline file turns on. The bank's original sitting gives nothing: its cache would hand the author that
    sitting's plan and history.
    """
    import tools.author_bench as author_bench
    from agents.build_blocks import _author_tools
    from agents.pipelines import get as get_pipeline
    from agents.planner import split_additional_languages, split_reference_pointers
    from agents.reference_cache import ReferenceCache
    from agents.retrieved_authoring import build_question
    from agents.stack_api_client import StackApiClient
    from agents.author import extract_fetched_paths
    from agents.planning_session import PLAN_LOCKED_LABEL
    from agents.question_metadata import MetadataEntry, append_entry, entries_since
    tools = arm_tools(arm)
    without_languages, _languages = split_additional_languages(plan)
    clean_plan, recommended = split_reference_pointers(without_languages)
    # The question's log as the planning session leaves it: one "plan locked" entry with the plan, the pages
    # the Planner read and the ones it pointed to. Its session history is where the Planner reads the plan
    # at the review (the summary doesn't carry it), and the author sees it there as a pointer.
    fetched = []
    for response in planner_responses:
        for path in extract_fetched_paths(getattr(response, "tool_calls_detail", None)):
            if path not in fetched:
                fetched.append(path)
    metadata = append_entry("", MetadataEntry(sequence=1, agent="planner", body=clean_plan, fetched_files=fetched,
                                              recommended_files=list(recommended), round_label=PLAN_LOCKED_LABEL))
    cache = ReferenceCache.from_metadata(metadata, session_history=entries_since(metadata, 1))
    if dry_run:
        author = retriever = author_bench._ScriptedAuthor(False)
        desk = author_bench._desk_backends(tools, True)
    else:
        from agents.backend_router import build_backend
        author = build_backend(agent_name="author", model=model)
        retriever = _other_backend("retriever", others_model)
        desk = ({agent: _other_backend(agent, others_model) for agent in ("docs_finder", "docs_reader")}
                if set(tools) & set(author_bench.DESK_TOOLS) else None)
    # Where the plan came from, followed as the app follows it: unchanged, the question as it is; changed, it
    # proposed whole with what changed (agents/plan_origin.py).
    start, path_taken = {}, "fresh"
    if origin is not None and arm == "now":
        from agents.docs_reader import WholeChoice
        from agents.plan_origin import origin_question, unchanged, what_changed
        from agents.question_fields_bridge import render_fields_view
        from agents.question_model import parse_question_xml
        title = case["path"].rsplit("/", 1)[-1].replace("_", " ").capitalize()
        origin_xml = origin_question(origin, title)
        if not origin_xml.strip() and own_xml and origin.id == f"bank:{case['bank']}/{case['path']}":
            # --library with-own on a case whose question lives only in a commit (never on the bank's main): the
            # app finds only questions that are files; the bench hands over the commit's (with_own's entry).
            from agents.plan_origin import as_new_question
            origin_xml = as_new_question(own_xml, title)
        if origin_xml.strip() and unchanged(origin, clean_plan):
            start = {"existing_xml": origin_xml, "existing_fields": render_fields_view(parse_question_xml(origin_xml)),
                     "as_is": origin.where}
            path_taken = "as_is"
        elif origin_xml.strip():
            start = {"start_from": WholeChoice(origin.title, "the plan was started from this question",
                                               what_changed(origin, clean_plan),
                                               render_fields_view(parse_question_xml(origin_xml)), origin.where)}
            path_taken = "start_from"
    result = build_question(author, clean_plan, question_title=case["path"].rsplit("/", 1)[-1],
                            retriever_backend=retriever, stack_api_client=StackApiClient(), reference_cache=cache,
                            bank_root=bank_root, code_tools=tools, docs_backends=desk, **start)
    return {"succeeded": result.succeeded, "stopped_reason": result.stopped_reason, "xml": result.final_xml or "",
            "responses": [r for r in result.responses if r is not None], "result": result, "plan": clean_plan,
            "cache": cache, "path_taken": path_taken}


class ScriptedStudent:
    """--dry-run's student: reports nothing found. Free."""

    def generate(self, **kwargs):
        if kwargs.get("tool_executor"):
            kwargs["tool_executor"]("report_findings", {"findings": []})
        return AgentResponse(text="Nothing to report.", model="claude-haiku-4-5", input_tokens=0, output_tokens=0,
                             agent_label=kwargs.get("agent_label", ""))


class ScriptedReviewer:
    """--dry-run's Planner at the review: a reply to the person, no decision. Free."""

    def generate(self, **kwargs):
        return AgentResponse(text="The draft does what the plan asks. Shall I add it to the bank?",
                             model="claude-haiku-4-5", input_tokens=0, output_tokens=0, agent_label="planner")


def review_built(built: dict, bank_root: str, model: str, dry_run: bool, others_model: str = "") -> dict:
    """
    What the app runs after a build round (agents/planned_authoring.py): the students on a draft that passed,
    then the Planner's first review turn on the summary the app writes (agents/retrieved_authoring.py's
    summarize_build_result, the plan and the students' findings in it), with the build's qtest observations.
    The Planner's tools are the review bench's: only the read-only ones work. Recorded, not acted on.
    """
    from agents.planner import REVIEW_RESULT_INSTRUCTIONS_TEMPLATE
    from agents.retrieved_authoring import summarize_build_result
    from agents.session import new_session, use_session
    from agents.stack_api_client import StackApiClient
    from agents.students import STUDENTS, as_records, findings_text, run_students
    from tools.review_bench import review_once
    result, xml = built["result"], built["xml"]
    with use_session(new_session(write_log_file=False)) as session:
        findings, student_responses, silent = [], [], []
        if result.succeeded and xml:
            backends = {name: ScriptedStudent() if dry_run else _other_backend(name, others_model) for name in STUDENTS}
            findings, student_responses, silent = run_students(xml, StackApiClient(), backends)
        session.findings.open(1, as_records(findings))
        summary = summarize_build_result(result, built["plan"], students=findings_text(findings, [], silent))
        cache = built.get("cache")
        if dry_run:
            planner = ScriptedReviewer()
        else:
            from agents.backend_router import build_backend
            planner = build_backend(agent_name="planner", model=model)
        reviewed = review_once(REVIEW_RESULT_INSTRUCTIONS_TEMPLATE.format(result_summary=summary), xml, bank_root,
                               planner, tail=cache.preamble() if cache is not None else "",
                               observations=result.observations or ())
        verdicts = session.findings.view() if findings else []
    return {"findings": as_records(findings), "silent": silent, "verdicts": verdicts, "review": reviewed,
            "student_responses": student_responses}


def _cost(responses: list) -> dict:
    by_agent = {}
    for response in responses:
        if response is None:
            continue
        label = getattr(response, "agent_label", "") or "?"
        by_agent[label] = round(by_agent.get(label, 0.0) + response_cost_usd(response), 5)
    return by_agent


def _tokens(responses: list) -> dict:
    """Tokens by agent: every input token (cached or not) and every output token, summed."""
    by_agent = {}
    for response in responses:
        if response is None:
            continue
        label = getattr(response, "agent_label", "") or "?"
        used = sum(getattr(response, name, 0) or 0 for name in (
            "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        by_agent[label] = by_agent.get(label, 0) + used
    return by_agent


def with_own(index, case: dict, bank_name: str, xml: str):
    """
    The index with the case's own question in it: the bank's entry when today's bank still holds it, else one
    read from the question as the case's commit has it, so "with-own" always means the question is there.
    """
    from agents.plan_library import PlanEntry
    from agents.plan_form import to_rows
    from agents.plan_search import PlanIndex
    own_id = f"bank:{bank_name}/{case['path']}"
    if own_id in index.library or not xml:
        return index
    form = form_from_xml(xml, own=True, source=f"{bank_name}/{case['path']}")
    if form is None:
        return index
    import tools.author_bench as author_bench
    try:
        plan = author_bench.load_case(case, resolve_bank_path(case["bank"]))[0]
    except Exception:  # noqa: BLE001 - a case without a plan still has its question
        plan = ""
    title = case["path"].rsplit("/", 1)[-1].replace("_", " ").capitalize()
    entry = PlanEntry(id=own_id, title=title, kind="bank", topic=case["path"].rsplit("/", 1)[0], rows=to_rows(form),
                      plan=plan, source=f"{bank_name}/{case['path']}")
    return PlanIndex({**index.library, own_id: entry})


def _own_excluded(case: dict, bank_name: str):
    """The case's own question, by its id or its title: left out unless the arm wants it (with-own)."""
    own_id = f"bank:{bank_name}/{case['path']}"
    own_title = case["path"].rsplit("/", 1)[-1].replace("_", " ").lower()
    return lambda entry: entry.id == own_id or entry.title.replace("_", " ").lower() == own_title


def resolve_bank_path(name: str) -> str:
    from agents.question_banks import resolve_bank
    return resolve_bank(name).path


def run_case(case: dict, args, index=None, teacher=None) -> dict:
    from agents.question_banks import resolve_bank
    bank = resolve_bank(case["bank"])
    # A topic case (2026-11-28, `want`): no question of a bank, only what a teacher wants, written by someone who
    # never saw the banks. Nothing to measure the plan against: no fidelity, only what was found and built.
    xml = "" if case.get("want") else original_xml(case, bank.path)
    original_form = form_from_xml(xml, own=True) if xml else None
    original = case["want"].strip() if case.get("want") else (_fields_view(xml) if xml else "")
    if original.strip() and case.get("change"):
        # Kind 2: the teacher wants that question with one change, said as a teacher says it.
        original += f"\n\nBUT YOU WANT THIS CHANGED: {case['change']}"
    arm = getattr(args, "arm", "now")
    record = {"case": case["id"], "planner": args.planner, "model": args.model, "path": case["path"], "arm": arm,
              "kind": case.get("kind", "")}
    if not original.strip():
        record["error"] = "the case's question isn't in the bank: nothing for the teacher to want"
        return record
    started = time.time()
    if teacher is None:
        if args.dry_run:
            teacher = ScriptedTeacher()
        else:
            # No agent of the app: built on the model alone, as the author bench's simulated teacher is.
            from agents.backend_router import build_backend
            teacher = build_backend(model=args.teacher_model)
    if args.planner == "bank":
        import tools.author_bench as author_bench
        plan = author_bench.load_case(case, bank.path)[0]
        talk = {"ready": True, "abandoned": False, "teacher_messages": 0, "transcript": [], "plan": plan,
                "form": None, "responses": [], "teacher_responses": [], "notes": []}
    elif args.planner == "ours":
        from agents.similar_questions import SimilarQuestions
        if args.library == "with-own" and index is not None:
            index = with_own(index, case, bank.name, xml)
        readers = None
        if arm == "now" and not args.dry_run:
            # The plans read like the documentation, as ours' planning session reads them (its docs_reader tool).
            pair = (_other_backend("docs_finder", getattr(args, "others_model", "")),
                    _other_backend("docs_reader", getattr(args, "others_model", "")))
            readers = lambda: pair  # noqa: E731
        similar = SimilarQuestions(k=0 if args.library == "off" or arm != "now" else 3, index=index, load=None,
                                   exclude=None if args.library == "with-own" else _own_excluded(case, bank.name),
                                   readers=readers)
        talk = talk_ours(case, bank.path, teacher, original, args.model, args.dry_run, args.max_turns, similar)
        record["wholes_proposed"] = list(similar.ever_whole)
        record["origin"] = talk["origin"].id if talk.get("origin") else ""
        record["choice"], record["origin_by_code"] = talk.get("choice", ""), talk.get("origin_by_code", False)
        talk["responses"] = talk["responses"] + similar.responses
        record["library"] = args.library
        record["searches"] = similar.searches
        record["proposed"] = [f"{entry.title} ({entry.id})" for entry, _ in similar.proposals]
        if talk["plan"].strip():
            read, reading = read_plan(talk["plan"], args.reader_model, args.dry_run)
            talk["form"], talk["reading_responses"] = read, reading
    else:
        if args.library == "with-own" and index is not None:
            index = with_own(index, case, bank.name, xml)
        talk = talk_small(case, bank.name, teacher, original, args.model, args.dry_run, args.max_turns, index,
                          library=args.library)
        record["library"] = args.library
        record["proposed"] = [line for t in talk["transcript"] if t["who"] == "planner" and "SIMILAR QUESTIONS" in t["text"]
                              for line in t["text"].split("SIMILAR QUESTIONS", 1)[1].splitlines()[1:]]
    form = talk["form"]
    record.update(ready=talk["ready"], abandoned=talk["abandoned"], teacher_messages=talk["teacher_messages"],
                  plan=talk["plan"], transcript=talk["transcript"], notes=talk["notes"], calls=talk.get("calls", []))
    if isinstance(form, PlanForm):
        from agents.plan_form import to_rows
        record["rows"] = to_rows(form)
    if original_form is not None:
        from agents.plan_form import to_rows
        record["original_rows"] = to_rows(original_form)
    if isinstance(form, PlanForm) and original_form is not None:
        record["fidelity"] = fidelity(form, original_form)
        record["differences"] = compare(form, original_form)
    if isinstance(form, PlanForm) and original_form is not None:
        record["mistakes_kept"] = mistakes_kept(form, original_form)
    costs = _cost(talk["responses"])
    costs.update(_cost(talk["teacher_responses"]))
    costs.update(_cost(talk.get("reading_responses", [])))
    if args.build and talk["ready"] and talk["plan"].strip():
        build_started = time.time()
        if getattr(args, "build_pipeline", "small_steps") == "standard":
            built = build_ours(case, talk["plan"], bank.path, args.model, args.dry_run,
                               getattr(args, "others_model", ""), talk["responses"], arm=arm, origin=talk.get("origin"),
                               own_xml=xml)
            record["path_taken"] = built.get("path_taken", "fresh")
        else:
            built = build_plan(case, talk["plan"], bank.path, args.model, args.dry_run)
        record["build_seconds"] = round(time.time() - build_started, 1)
        record["built"] = built["succeeded"]
        record["stopped_reason"] = built["stopped_reason"]
        result = built["result"]
        record["rounds"] = result.rounds_used
        record["failures"] = [{"round": f.round_number, "text": f.text} for f in result.round_failures]
        record["observations"] = [o.description or f"test case {o.testcase}" for o in (result.observations or [])]
        record["deviations"] = result.deviations
        record["warnings"] = list(getattr(result, "warnings", []) or [])
        record["changed_from_origin"] = getattr(result, "changed_from_origin", None)   # 2026-11-28: the half rule
        record["variant_or_new"] = getattr(result, "variant_or_new", "")
        if built["xml"] and getattr(args, "out_dir", ""):
            record["xml_file"] = f"{case['id']}.xml"   # the draft, next to the report, for a look
            with open(os.path.join(args.out_dir, record["xml_file"]), "w", encoding="utf-8") as f:
                f.write(built["xml"])
        built_form = form_from_xml(built["xml"], own=True) if built["xml"] else None
        if built_form is not None and original_form is not None:
            record["fidelity_built"] = fidelity(built_form, original_form)
            record["differences_built"] = compare(built_form, original_form)
        for agent, cost in _cost(built["responses"]).items():
            costs[agent] = round(costs.get(agent, 0.0) + cost, 5)
        if getattr(args, "review", False):
            reviewed = review_built(built, bank.path, args.model, args.dry_run, getattr(args, "others_model", ""))
            review = reviewed["review"]
            record.update(findings=reviewed["findings"], silent_students=reviewed["silent"],
                          finding_verdicts=reviewed["verdicts"], review_reply=review["reply"],
                          review_decision=review["decision"], review_tools=review["tools"])
            for agent, cost in _cost(reviewed["student_responses"]).items():
                costs[agent] = round(costs.get(agent, 0.0) + cost, 5)
            # The Planner's review apart from its planning, both "planner" by their label.
            costs["planner_review"] = round(review["cost_usd"], 5)
    record["tokens_by_agent"] = _tokens(talk["responses"] + talk["teacher_responses"] +
                                        talk.get("reading_responses", []) + (built["responses"] if "built" in locals() else []))
    record["cost_by_agent"] = costs
    record["cost_usd"] = round(sum(costs.values()), 5)
    record["planning_cost_usd"] = round(sum(_cost(talk["responses"]).values()), 5)
    record["seconds"] = round(time.time() - started, 1)
    return record


# --- The report --------------------------------------------------------------------------------------------

def write_report(records: list, out_dir: str, label: str) -> str:
    ready = [r for r in records if r.get("ready")]
    lines = [f"# Planner bench: {label}", "",
             f"{len(ready)} of {len(records)} plans ready; "
             f"cost ${sum(r.get('cost_usd', 0) for r in records):.4f} "
             f"(planning ${sum(r.get('planning_cost_usd', 0) for r in records):.4f}).", "",
             "| Case | Ready | Teacher's messages | Fidelity | Built | Fidelity built | Planning $ | s |",
             "|---|---|---|---|---|---|---|---|"]
    for r in records:
        lines.append(f"| {r['case']} | {'yes' if r.get('ready') else ('stopped' if r.get('abandoned') else 'no')} | "
                     f"{r.get('teacher_messages', '')} | {r.get('fidelity', '')} | "
                     f"{'' if 'built' not in r else ('yes' if r['built'] else 'no')} | {r.get('fidelity_built', '')} | "
                     f"{r.get('planning_cost_usd', '')} | {r.get('seconds', '')} |")
    reviewed = [r for r in records if "review_reply" in r]
    if reviewed:
        lines += ["", "| Case | Build rounds | Students' findings | Review's decision | Build $ and review $ | Total $ |",
                  "|---|---|---|---|---|---|"]
        for r in reviewed:
            decision = (r.get("review_decision") or {}).get("decision") or "none (asks the person)"
            after_planning = r.get("cost_usd", 0) - r.get("planning_cost_usd", 0) - sum(
                r.get("cost_by_agent", {}).get(k, 0) for k in (TEACHER_LABEL, "plan_reading"))
            lines.append(f"| {r['case']} | {r.get('rounds', '')} | {len(r.get('findings') or [])} | {decision} | "
                         f"{after_planning:.4f} | {r.get('cost_usd', 0):.4f} |")
    for r in records:
        if r.get("error"):
            lines += ["", f"**{r['case']}**: {r['error']}"]
        if r.get("differences"):
            lines += ["", f"**{r['case']}**, the plan against the question: " + "; ".join(r["differences"])]
        if r.get("differences_built"):
            lines += ["", f"**{r['case']}**, the built question against the original: " + "; ".join(r["differences_built"])]
    path = os.path.join(out_dir, "report.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _transcript_md(record: dict) -> str:
    lines = [f"# {record['case']} ({record['planner']}, {record['model']})", ""]
    for t in record.get("transcript", []):
        lines += [f"**{t['who']}**:", "", t["text"], ""]
    lines += ["## The plan", "", "```", record.get("plan", ""), "```"]
    if "built" in record:
        lines += ["", "## The build", "", f"{'Passed' if record['built'] else 'Did not pass'} "
                  f"({record.get('stopped_reason', '')}, {record.get('rounds', '?')} round(s)); the draft: "
                  f"{record.get('xml_file', 'none')}.", ""]
        lines += [f"- Round {f['round']}: {f['text'][:800]}" for f in record.get("failures", [])]
        lines += [f"- Left for review: {o[:300]}" for o in record.get("observations", [])]
        if record.get("deviations"):
            lines += ["", "The author's deviations:", "", record["deviations"]]
    if "review_reply" in record:
        lines += ["", "## The students", ""]
        lines += [f"- {f.get('number', '')} ({f.get('student', '')}, variant {f.get('variant', '')}): "
                  f"{json.dumps(f.get('answers') or {}, ensure_ascii=False)} saw: {f.get('what_happened', '')} "
                  f"says: {f.get('why_wrong', '')}"
                  for f in record.get("findings", [])] or ["(no findings)"]
        lines += [f"- {line}" for line in record.get("silent_students", [])]
        decision = record.get("review_decision") or {}
        lines += ["", "## The Planner's review", "", f"Decision: {decision.get('decision') or 'none'}", ""]
        if decision.get("feedback_to_author"):
            lines += [f"Feedback to the author: {decision['feedback_to_author']}", ""]
        lines += [record.get("review_reply") or "(no text)"]
        if record.get("finding_verdicts"):
            lines += ["", "Verdicts on the findings: " + json.dumps(record["finding_verdicts"], ensure_ascii=False)]
        if record.get("review_tools"):
            lines += ["", "Tools: " + ", ".join(t["tool"] for t in record["review_tools"])]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--planner", choices=("small", "ours", "bank"), default="small")
    parser.add_argument("--model", default=REFERENCE_MODEL, help="the Planner's model (every small step's)")
    parser.add_argument("--teacher-model", default=TEACHER_MODEL)
    parser.add_argument("--cases-file", default=os.path.join(PROJECT_ROOT, "tools", "author_bench", "bank_cases.json"))
    parser.add_argument("--set", default="", help="only the cases of this set (simple, choice, ...)")
    parser.add_argument("--cases", default="", help="case ids, comma separated")
    parser.add_argument("--max-turns", type=int, default=MAX_TURNS)
    parser.add_argument("--library", choices=("on", "with-own", "off"), default="on",
                        help="the plan library without the case's own question (on), with it (with-own), none (off)")
    parser.add_argument("--reader-model", default=TEACHER_MODEL,
                        help="ours: the model that writes its prose plan as the form's rows, to measure it")
    parser.add_argument("--build", action="store_true", help="build each ready plan (with --build-pipeline's block)")
    parser.add_argument("--build-pipeline", choices=("small_steps", "standard"), default="small_steps",
                        help="the pipeline that builds: Small steps' block, or ours (standard), on --model")
    parser.add_argument("--others-model", default="",
                        help="ours: the Retriever's, the docs finder's and reader's and the students' model "
                             "(their recommended ones when not given)")
    parser.add_argument("--review", action="store_true",
                        help="after the build, the students and the Planner's first review turn (on --model)")
    parser.add_argument("--arm", choices=ARMS, default="now",
                        help="ours as the app ran until 2026-11-26 (before), with its tools (tools), or now")
    parser.add_argument("--dry-run", action="store_true", help="scripted Planner and teacher: free")
    parser.add_argument("--label", default="")
    only_haiku.add_option(parser)
    args = parser.parse_args()
    only_haiku.keep(parser, args, [args.model, args.teacher_model, args.reader_model, args.others_model])
    if args.review and not args.build:
        parser.error("--review reviews a build: give --build too")

    cases = load_cases(args.cases_file, args.cases, args.set)
    if not cases:
        sys.exit("No case matches.")
    label = args.label or f"{args.planner}-{args.model}" + (f"-{args.library}" if args.planner != "bank" else "")         + ("-dry" if args.dry_run else "")
    out_dir = os.path.join(RESULTS_DIR, f"{datetime.datetime.now():%Y%m%d_%H%M%S}_{label}")
    os.makedirs(out_dir, exist_ok=True)
    args.out_dir = out_dir
    # The searches and choices of a simulated teacher go beside the run, never into the app's own log of what
    # people chose (agents/search_choices.py): that log is the measure of how often a found question is taken.
    from agents import search_choices
    search_choices.LOG_PATH = os.path.join(out_dir, "similar_choices.jsonl")
    index = None
    if args.planner in ("small", "ours") and args.library != "off":
        from agents.plan_library import load_library
        from agents.plan_search import PlanIndex
        library = load_library()
        if not library:
            print("The plan library isn't built (tools/build_plan_library.py): no similar questions.")
        index = PlanIndex(library) if library else None
    records = []
    for case in cases:
        try:
            record = run_case(case, args, index)
        except Exception as error:  # noqa: BLE001 - one case's crash is recorded; the others run
            record = {"case": case["id"], "planner": args.planner, "model": args.model,
                      "error": f"{type(error).__name__}: {error}", "traceback": traceback.format_exc()}
        records.append(record)
        with open(os.path.join(out_dir, f"{case['id']}.md"), "w", encoding="utf-8") as f:
            f.write(_transcript_md(record))
        print(f"{case['id']}: {'ready' if record.get('ready') else record.get('error') or 'not ready'}, "
              f"fidelity {record.get('fidelity', '-')}, ${record.get('cost_usd', 0):.4f}")
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=1, default=str)
    # The whole path: a path relative to the project doesn't exist when the two are on different drives.
    print(f"Report: {write_report(records, out_dir, label)}")


if __name__ == "__main__":
    main()
