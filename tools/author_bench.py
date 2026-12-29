"""
The Author bench: the build phase alone (Retriever, Author, the checks and
the local STACK-API), on plans that stay the same (2026-10-21; PROJECT_LOG.md
of that day).

WHY. To know whether a change to what the Author reads or to the checks
around it (an instruction, a sheet, qtests written by the code) makes it
right first time more often, a live test is the wrong measure: every run is a
new plan with new mistakes. Here the plans stay the same, so "how many
builds pass at round 1, how many rounds, what failed" before and after a
change is a fair comparison. Michele asked for it with the qtest work, so
each step can be measured instead of guessed.

WHAT A CASE IS (tools/author_bench/cases.json): a plan as the Planner locked
it, read from its bank's "Planner: plan finalized" commit together with the
session's history there, exactly what the build phase gets in a real sitting.

WHAT RUNS: agents/retrieved_authoring.py's build_question, in memory: it
never touches git or the bank. Two differences, on purpose: the check log
(experiments/api_check_log.csv) is not written, so the bench doesn't skew
the record of real builds; and every finished draft is saved next to the
report for a look.

    python tools/author_bench.py --dry-run           # free: a scripted Author, the real checks and engine
    python tools/author_bench.py --label baseline    # billed: the recommended Author on every case
    python tools/author_bench.py --label trial --cases A4

ANOTHER PIPELINE (2026-11-02): --pipeline builds with that pipeline's block
(agents/build_blocks.py), e.g. Small steps, to compare it with ours on the
same plans. There --models sets every step agent's model, one build per
model (the ladder), and --step-models sets one agent's model and keeps the
others' recommended ones, to find one step's floor:

    python tools/author_bench.py --pipeline small_steps --dry-run
    python tools/author_bench.py --pipeline small_steps --label ladder --dear --models claude-sonnet-5-5,claude-haiku-5-5
    python tools/author_bench.py --pipeline small_steps --label writer-floor --dear --step-models writer=qwen3.8-27b

ROUNDS WITH A SIMULATED TEACHER (2026-11-05, Michele's idea): a question
that fails goes back to the Planner and the person, whose indications may
make a second or third round pass. --user-rounds N measures that: after a
build that did not pass, the stuck point (what its last round still failed
on, by kind: tools/failure_kinds.py) goes to a simulated teacher
(tools/author_bench/simulated_user.md, --user-model), who has the plan and
the ORIGINAL question, the case's question in the bank at its final commit,
and answers in at most three sentences of design decisions; the case is
built again with those decisions as the instruction and the last attempt's
fields as the draft, up to N more times. A build records the round it passed
at (0 the first build, None never) and each answer. The record's own fields
(succeeded, failures, rounds, calls, cost, seconds) stay those of the first
build, so a run with rounds compares with one without; every round's spend
is in `with_rounds`, the teacher's calls as "simulated_user". A round that
crashes ends the rounds and is said on its entry. Both pipelines: each takes
the instruction and the draft.

    python tools/author_bench.py --pipeline small_steps --dry-run --user-rounds 2 --cases B6,B10 --cases-file tools/author_bench/bank_cases.json

Billed: each case is one Retriever call and one Author call per attempt
(a free retry inside a round counts too), for each model; in Small steps,
every step agent's calls; with --user-rounds, up to N more builds of a
failed case and one simulated teacher's call before each.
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
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agents.authoring_loop as authoring_loop  # noqa: E402
from agents.agent_settings import RECOMMENDED  # noqa: E402
from tools import only_haiku  # noqa: E402
from agents.author_fields import FIELDS_FORMAT_EXAMPLE  # noqa: E402
from agents.backend import AgentResponse  # noqa: E402
from agents.backend_router import build_backend  # noqa: E402
from agents.build_blocks import _author_tools, build as build_with_block  # noqa: E402
from agents.human_edit import fields_text_from_xml  # noqa: E402
from agents.pipelines import get as get_pipeline  # noqa: E402
from agents.small_steps import AGENTS as FIRST_STEP_AGENTS  # noqa: E402
from agents.pricing import response_cost_usd  # noqa: E402
from agents.question_banks import resolve_bank  # noqa: E402
from agents.question_metadata import _FENCED_BODY, _split_entries, entries_since, latest_entry_body  # noqa: E402
from agents.reference_cache import ReferenceCache  # noqa: E402
from agents.retrieved_authoring import build_question  # noqa: E402
from agents.stack_api_client import StackApiClient  # noqa: E402
from tools.failure_kinds import kind_of  # noqa: E402

# The agents a run may give a model of its own (--step-models): those of Small steps, and of its first version.
STEP_AGENTS = ("form_filler",) + tuple(FIRST_STEP_AGENTS)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_PATH = os.path.join(PROJECT_ROOT, "tools", "author_bench", "cases.json")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "experiments", "author_bench")
USER_PROMPT_PATH = os.path.join(PROJECT_ROOT, "tools", "author_bench", "simulated_user.md")
# The build blocks --dry-run has scripted agents for. Any other block builds its own real backends, whatever
# it is passed: on 2026-12-28 a "free" dry run of ben_demo made Sonnet calls for $0.36.
SCRIPTED_BLOCKS = ("author", "one_form", "small_steps")
USER_LABEL = "simulated_user"   # the simulated teacher's cost, apart from the build's agents
# Characters of the draft the teacher reads (the name is from when it read the bank's original question,
# until Michele's word that a simulated teacher must not see it, 2026-11-05): a longer draft is cut, and the
# prompt says so. The longest bank question in the fields view is 21,140 characters.
ORIGINAL_LIMIT = 24000


def _git_show(bank_root: str, commit: str, path: str) -> str:
    """A file's text at a commit of the bank clone (read-only)."""
    result = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=bank_root, capture_output=True,
                            text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    if result.returncode != 0:
        raise RuntimeError(f"git show {commit}:{path} failed: {result.stderr.strip()}")
    return result.stdout


def load_case(case: dict, bank_root: str) -> tuple:
    """(plan, the reference cache the build starts from, question title) of a case."""
    name = case["path"].rsplit("/", 1)[-1]
    metadata = _git_show(bank_root, case["commit"], f"questions/{case['path']}/{name}_logs.md")
    plan = latest_entry_body(metadata, "planner", "plan locked")
    if not plan.strip():
        # Before the "plan locked" label (2026-10): the plan is the last planner entry's body.
        planner_entries = [e for e in _split_entries(metadata) if "— planner (" in e.split("\n", 1)[0]]
        match = _FENCED_BODY.search(planner_entries[-1]) if planner_entries else None
        plan = match.group(2) if match else ""
    if not plan.strip():
        raise RuntimeError(f"{case['id']}: no locked plan in {case['path']} at {case['commit']}")
    # A new question: the whole history is this session's (session_baseline_sequence gives 1).
    cache = ReferenceCache.from_metadata(metadata, session_history=entries_since(metadata, 1))
    return plan, cache, name


def load_original(case: dict, bank_root: str) -> str:
    """
    The question the case's plan became, in the fields view, at its final commit (the case's `final`, or
    the last commit that changed its XML, as tools/bench_cases.py finds it); "" when it was never built.
    What the simulated teacher remembers wanting (--user-rounds).
    """
    name = case["path"].rsplit("/", 1)[-1]
    xml_path = f"questions/{case['path']}/{name}.xml"
    final = case.get("final") or subprocess.run(
        ["git", "log", "--all", "-1", "--format=%h", "--", xml_path], cwd=bank_root, capture_output=True,
        text=True, encoding="utf-8", stdin=subprocess.DEVNULL).stdout.strip()
    if not final:
        return ""
    try:
        xml = _git_show(bank_root, final, xml_path)
    except RuntimeError:
        return ""
    try:
        return fields_text_from_xml(xml)
    except ValueError:
        return xml  # a PRT the fields view can't show: the question as it is


def _told(until_told: bool, message: str) -> bool:
    """
    Whether a scripted agent writes its good version. With --user-rounds a dry run fails its first build
    on purpose, until the scripted teacher's answer reaches the agent, so the rounds themselves are run.
    """
    return not until_told or _ScriptedUser.ANSWER in (message or "")


class _ScriptedAuthor:
    """--dry-run's stand-in for both agents: picks no sheet, writes the worked example. Free."""

    def __init__(self, until_told: bool = False):
        self.until_told = until_told

    def generate(self, **kwargs):
        text = ("" if kwargs.get("agent_label") == "retriever"
                else FIELDS_FORMAT_EXAMPLE if _told(self.until_told, kwargs.get("user_message"))
                else "I can't write this question yet.")
        # A priced model name with no tokens, so the cost accounting runs and adds nothing.
        return AgentResponse(text=text, model="claude-haiku-4-5", input_tokens=0, output_tokens=0)


class _ScriptedSteps:
    """--dry-run's stand-in for the Small steps agents: the worked example's question, step by step. Free."""

    CORE = ("QUESTIONVARIABLES:\na | rand_with_prohib(-5, 5, [0]) | the leading coefficient\nb | rand(10)+1 | the linear one\n"
            "fx | a*x^2+b*x | the function\nta1 | 2*a*x+b | its derivative\nm1_1 | a*x+b | the exponent not brought down\n"
            "ANSWERS:\nans1 | algebraic | ta1 | the derivative of fx\n"
            "MISTAKES:\nm1_1 | ans1 | 0 | forgot to bring the exponent down")
    TEXT = ("QUESTIONTEXT:\n<p>Differentiate \\(f(x) = {@fx@}\\) with respect to \\(x\\).</p>\n"
            "[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]")
    # The sheet (2026-11-03 night: one reply), the same question.
    SHEET = ("PARAMETERS:\na | integer -5..5, not 0 | the leading coefficient\nb | integer 1..10 | the linear one\n"
             "CONDITIONS:\n(none)\nVALUES:\nfx | a*x^2+b*x | the function\n"
             "ANSWERS:\nans1 | algebraic | 2*a*x+b | the derivative of fx\n"
             "MISTAKES:\nm1_1 | ans1 | 0 | a*x+b | forgot to bring the exponent down")
    # Until told (--user-rounds in a dry run): STACK's rand given two arguments, which code refuses before the engine.
    BROKEN_CORE = CORE.replace("rand(10)+1", "rand(1, 10)")

    # Small steps' one form (2026-12-29), the same question again.
    FORM = ("VALUES:\na | -5..5 not 0\nb | 1..10\nCOMPUTED:\nfx | a*x^2+b*x\n"
            "TEXT:\n<p>Differentiate \\(f(x) = {@fx@}\\) with respect to \\(x\\). [[ans1]]</p>\n"
            "BOX ans1: algebraic\nANSWER: diff(fx, x)\nCHECK: equivalent\nRIGHT: <p>Right.</p>\n"
            "MISTAKE: a*x+b | 0 | <p>Bring the exponent down.</p>\nOTHERWISE: <p>Differentiate term by term.</p>\n"
            "SOLUTION:\n<p>\\(f'(x) = {@diff(fx, x)@}\\).</p>")

    def __init__(self, until_told: bool = False):
        self.until_told = until_told

    def generate(self, **kwargs):
        message, label = kwargs.get("user_message", ""), kwargs.get("agent_label")
        if label == "form_filler":
            text = self.FORM if _told(self.until_told, message) else "I can't write this question yet."
        elif label == "maxima":
            text = ("CHECK: AlgEquiv\nALSO RIGHT:\nb+2*a*x" if message.startswith("How is")
                    else self.BROKEN_CORE if not _told(self.until_told, message)
                    else self.SHEET if message.startswith("Write the question's sheet")
                    else self.CORE)
        elif label == "writer":
            if message.startswith("Read"):
                text = "OK:"
            elif message.startswith("Write the feedback"):
                text = ("FEEDBACK m1_1: <p>The power rule brings the exponent down as a coefficient.</p>\n"
                        "FEEDBACK wrong: <p>Differentiate each term separately.</p>")
            elif message.startswith("Write the worked solution"):
                text = "GENERALFEEDBACK:\n<p>By the power rule, \\(f'(x) = {@ta1@}\\).</p>"
            else:
                text = self.TEXT
        else:
            text = ""
        return AgentResponse(text=text, model="claude-haiku-4-5", input_tokens=0, output_tokens=0, agent_label=label)


class _ScriptedUser:
    """--dry-run's simulated teacher: one fixed answer, and what it was shown kept for the tests. Free."""

    ANSWER = "Draw the leading coefficient from -5 to 5 without 0. Accept the derivative in any equivalent form."

    def __init__(self):
        self.messages = []

    def generate(self, **kwargs):
        self.messages.append(kwargs.get("user_message", ""))
        return AgentResponse(text=self.ANSWER, model="claude-haiku-4-5", input_tokens=0, output_tokens=0,
                             agent_label=kwargs.get("agent_label", ""))


def _user_prompt() -> str:
    """The simulated teacher's instructions: the file below its line of dashes (above it, a note for people)."""
    with open(USER_PROMPT_PATH, encoding="utf-8") as f:
        return f.read().split("\n---\n", 1)[-1].strip()


def _user_backend(user_model: str, dry_run: bool):
    """The simulated teacher: scripted in a dry run (free), else `user_model`, the Planner's model by default."""
    if dry_run:
        return _ScriptedUser()
    planner = RECOMMENDED["planner"]
    chosen = user_model or planner.model
    # No agent of the app: built on the model alone, at the Planner's effort when it is the Planner's model.
    return build_backend(model=chosen, effort=planner.effort if chosen == planner.model else None)


def stuck_point(record: dict) -> str:
    """Where a build got stuck, for the simulated teacher: how it stopped, and what its last round still failed on."""
    failures = record.get("failures") or []
    last_round = max((f.get("round") or 0 for f in failures), default=0)
    lines, seen = [f"The build did not pass ({record.get('stopped_reason')}). What its last round still failed on:"], set()
    for failure in failures:
        text = failure["text"].strip()
        if (failure.get("round") or 0) == last_round and text not in seen:
            seen.add(text)
            lines.append(f"- ({kind_of(text)}) {text[:600]}")
    if len(lines) == 1:
        lines.append("- (nothing recorded)")
    return "\n".join(lines)


# A sentence a teacher wouldn't write: code assigned, called or put in CASText. The simulated teacher is told
# never to write Maxima; the code keeps what slips through out of the instruction (the house rule: a rule the
# code can check goes in the code). Case-sensitive on purpose: a Maxima assignment is `ta1: diff(fx, x)` or
# `ta1: 2*a`, lowercase; "Note: ..." is English. Backticks alone don't make code: "Accept `2*x`." is a
# decision; a long quoted stretch is (review of 2026-11-05: the old filter dropped the one, kept the other).
_CODE_LIKE = re.compile(r":=|\{@|\{#|\[\[|`[^`]{40,}`"
                        r"|\b[a-z]\w*:\s*[a-z_]\w*\("           # ta1: diff(...)
                        r"|\b[a-z][a-z_]*\d\w*\s*:"              # ta1: ..., m1_1: ...
                        r"|\b(?:rand\w*|makelist|block|ev|subst|matrix|ratsimp|mcq_correct|sconcat)\(")
# A sentence ends at . ! or ?, but not at "e.g." and the like, which would use up the three.
_SENTENCE_END = re.compile(r"(?<=[.!?])(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bvs\.)(?<!\bcf\.)\s+", re.I)


# A list's numbering ("1. ", "2) ") and markdown emphasis are no sentences and no code: the trial of
# 2026-11-05 (B10) answered "1. ... 2. ...", and "1." and "2." counted as two of the three sentences, so
# the one decision that mattered, the third real sentence, was dropped.
# Only where a list item can start (the text's start, a new line, after a sentence's end), and only the
# numbers 1, 2, 3... in order: "without 0. Accept" and "e.g. 3. Exclude" are sentences with a number in them.
_NUMBERING = re.compile(r"(?:^|(?<=\n)|(?<=[.!?:;] ))(\d{1,2})[.)](?=\s)")
_EMPHASIS = re.compile(r"\*{1,2}([^*\n]+)\*{1,2}")


def _without_numbering(text: str) -> str:
    """The text with a numbered list's "1.", "2.", ... taken out, and any other number left alone."""
    out, position, expected = [], 0, 1
    for match in _NUMBERING.finditer(text):
        if int(match.group(1)) == expected:
            out += [text[position:match.start()], " "]
            position, expected = match.end(), expected + 1
    return "".join(out) + text[position:]


def teacher_reply(text: str) -> tuple:
    """(the reply as the build gets it, the sentences dropped): at most three sentences, none of them code."""
    text = _EMPHASIS.sub(r"\1", _without_numbering(text or ""))
    sentences = [s.strip() for s in _SENTENCE_END.split(text.strip()) if s.strip()]
    kept = [s for s in sentences if not _CODE_LIKE.search(s)]
    dropped = [s for s in sentences if _CODE_LIKE.search(s)] + kept[3:]
    return " ".join(kept[:3]), dropped


def ask_user(backend, plan: str, draft: str, stuck: str, said: list) -> tuple:
    """
    (the reply, the sentences dropped, the response): one call to the simulated teacher. It sees what a
    real teacher would: the plan, the draft built so far and where it got stuck, never the bank's finished
    question (Michele, 2026-11-05: "L'insegnante non deve vedere la domanda. Deve simulare un vero
    insegnante"; the first measure's 48% -> 88% was with the original in view, an upper bound).
    """
    shown = draft.strip() or "(no question was built yet: the build got stuck before its first draft)"
    if len(shown) > ORIGINAL_LIMIT:
        shown = shown[:ORIGINAL_LIMIT] + f"\n[... cut here: {len(shown) - ORIGINAL_LIMIT} more characters not shown]"
    parts = [f"THE PLAN THE BUILD FOLLOWED (yours):\n{plan.strip()}",
             f"THE DRAFT BUILT SO FAR:\n{shown}"]
    if said:
        parts.append("WHAT YOU SAID IN EARLIER ROUNDS:\n" + "\n".join(f"- {s}" for s in said))
    parts.append(f"WHERE THE BUILD GOT STUCK:\n{stuck}")
    response = backend.generate(system_prompt=_user_prompt(), user_message="\n\n".join(parts), agent_label=USER_LABEL)
    reply, dropped = teacher_reply(response.text if response is not None else "")
    return reply, dropped, response


class _Counting:
    """Passes every call through to `backend`, counting them: the Author's calls, re-asks included."""

    def __init__(self, backend):
        self.backend, self.calls = backend, 0

    def generate(self, **kwargs):
        self.calls += 1
        return self.backend.generate(**kwargs)


def _step_backends(model: str, step_models: dict, dry_run: bool, until_told: bool = False) -> dict:
    """The Small steps agents' backends: `model` for each (the recommended one when it is ""), but where --step-models says."""
    if dry_run:
        scripted = _ScriptedSteps(until_told)
        return {agent: _Counting(scripted) for agent in STEP_AGENTS}
    backends = {}
    for agent in STEP_AGENTS:
        chosen = step_models.get(agent) or model or RECOMMENDED[agent].model
        effort = RECOMMENDED[agent].effort if chosen == RECOMMENDED[agent].model else None
        backends[agent] = _Counting(build_backend(agent_name=agent, model=chosen, effort=effort))
    return backends


def run_case(case: dict, model: str, bank_root: str, effort: str, dry_run: bool, out_dir: str,
             pipeline=None, step_models: Optional[dict] = None, run: int = 0, no_code_tools: bool = False,
             user_rounds: int = 0, user_model: str = "", user_backend=None) -> dict:
    """
    One build of one plan; what came out, why rounds failed, and what it cost. With `user_rounds`, a build
    that did not pass is built again, up to that many times, each time with the simulated teacher's answer
    to where it got stuck (`user_backend`, else built from `user_model`): see the module's docstring.
    """
    build = {"case": case, "model": model, "bank_root": bank_root, "effort": effort, "dry_run": dry_run,
             "out_dir": out_dir, "pipeline": pipeline, "step_models": step_models, "run": run,
             "no_code_tools": no_code_tools, "until_told": user_rounds > 0}
    record, draft = _build_once(**build)
    record["passed_at_round"] = 0 if record["succeeded"] else None
    if user_rounds <= 0 or record["succeeded"]:
        return record
    record.update(user_rounds=[], user_cost_usd=0.0)
    if user_backend is None:
        user_backend = _user_backend(user_model, dry_run)
    plan = load_case(case, bank_root)[0]
    # Every round's spend, the teacher's included, in its own place: the record's own cost, calls and seconds
    # stay the first build's, beside its rounds, so they compare with a run without rounds (review of
    # 2026-11-05: the cost had added the rounds while the calls had not).
    totals = record["with_rounds"] = {key: (dict(record[key]) if isinstance(record[key], dict) else record[key])
                                      for key in ("cost_usd", "cost_by_agent", "calls_by_agent", "author_calls",
                                                  "seconds")}
    said, last = [], record
    for number in range(1, user_rounds + 1):
        if last["stopped_reason"] == "api_unreachable":
            break   # the engine is down: another round would fail the same way
        stuck = stuck_point(last)
        entry = {"round": number, "stuck": stuck, "answer": "", "dropped": []}
        record["user_rounds"].append(entry)
        # A round that crashes (the teacher's provider out of credit, an idle timeout: both seen in past runs)
        # ends the rounds and says so on its entry; the first build's record stays whole. Caught here, not by
        # _run_case_safely, which would swap the whole record for a crash and lose the first build's failures.
        try:
            reply, dropped, response = ask_user(user_backend, plan, draft, stuck, said)
        except Exception as error:  # noqa: BLE001 - recorded on the round; the first build's record stays
            entry["stopped_reason"] = _round_crashed(error, case, model, run, out_dir, number, "teacher")
            break
        user_cost = response_cost_usd(response) if response is not None else 0.0
        record["user_cost_usd"] = round(record["user_cost_usd"] + user_cost, 4)
        _add_costs(totals, {USER_LABEL: user_cost})
        entry.update(answer=reply, dropped=dropped)
        if not reply:
            entry["stopped_reason"] = "no usable answer from the simulated teacher"
            break
        # The teacher's decisions add up, as a person's do over a sitting; the last attempt's fields are the
        # draft the next build starts from (none when its core never came together: the one before stays).
        said.append(reply)
        try:
            last, fields_text = _build_once(**build, instruction="\n".join(said), existing_fields=draft,
                                            user_round=number)
        except Exception as error:  # noqa: BLE001 - as above
            entry["stopped_reason"] = _round_crashed(error, case, model, run, out_dir, number, "build")
            break
        draft = fields_text or draft
        entry.update({key: last[key] for key in ("succeeded", "stopped_reason", "rounds", "failures", "cost_usd",
                                                 "cost_by_agent", "calls_by_agent", "author_calls", "seconds")})
        _add_costs(totals, last["cost_by_agent"])
        for agent, calls in last["calls_by_agent"].items():
            totals["calls_by_agent"][agent] = totals["calls_by_agent"].get(agent, 0) + calls
        totals["author_calls"] += last["author_calls"]
        totals["seconds"] = round(totals["seconds"] + last["seconds"], 1)
        if last["succeeded"]:
            record["passed_at_round"] = number
            break
    return record


def _add_costs(totals: dict, costs: dict) -> None:
    """Adds each agent's cost to `totals`' cost_by_agent and to its cost_usd."""
    for agent, cost in costs.items():
        totals["cost_by_agent"][agent] = round(totals["cost_by_agent"].get(agent, 0.0) + cost, 4)
        totals["cost_usd"] = round(totals["cost_usd"] + cost, 4)


def _round_crashed(error: Exception, case: dict, model: str, run: int, out_dir: str, number: int, what: str) -> str:
    """A teacher round's crash: its traceback in <build>_u<round>.error.txt, and the reason its entry records."""
    with open(os.path.join(out_dir, f"{_build_name(case, model, run)}_u{number}.error.txt"), "w", encoding="utf-8") as f:
        f.write(traceback.format_exc())
    return f"crashed ({what}): {type(error).__name__}: {str(error)[:300]}"


def _build_once(case: dict, model: str, bank_root: str, effort: str, dry_run: bool, out_dir: str,
                pipeline=None, step_models: Optional[dict] = None, run: int = 0, no_code_tools: bool = False,
                until_told: bool = False, instruction: Optional[str] = None, existing_fields: str = "",
                user_round: int = 0) -> tuple:
    """(the record of one build, its fields): the build as the bench always ran it, with an instruction and a draft."""
    plan, cache, name = load_case(case, bank_root)
    if dry_run:
        author = retriever = _ScriptedAuthor(until_told)
    else:
        author = build_backend(agent_name="author", model=model if pipeline is None or pipeline.block == "author" else None,
                               effort=effort)
        retriever_setting = RECOMMENDED["retriever"]
        retriever = build_backend(agent_name="retriever", model=retriever_setting.model,
                                  effort=retriever_setting.effort)
    author = _Counting(author)
    started = time.time()
    block = pipeline.block if pipeline is not None else "author"
    steps = {}
    if block == "author":
        # Ours with its code tools, as its file turns them on (--no-code-tools measures it without them).
        tools = () if no_code_tools or pipeline is None else _author_tools(pipeline.settings)
        result = build_question(author, plan, question_title=name, retriever_backend=retriever,
                                stack_api_client=StackApiClient(), reference_cache=cache, bank_root=bank_root,
                                code_tools=tools, docs_backends=_desk_backends(tools, dry_run),
                                existing_fields=existing_fields, instruction=instruction)
    else:
        steps = _step_backends("" if model == "recommended" else model, step_models or {}, dry_run, until_told)
        result = build_with_block(block, author, plan, settings=pipeline.settings, question_title=name,
                                  step_backends=steps, retriever_backend=retriever,
                                  stack_api_client=StackApiClient(), reference_cache=cache, bank_root=bank_root,
                                  existing_fields=existing_fields, instruction=instruction)
    seconds = round(time.time() - started, 1)
    if result.final_xml:
        # A round with the simulated teacher keeps its own draft: <build>_u1.xml.
        suffix = f"_u{user_round}" if user_round else ""
        with open(os.path.join(out_dir, f"{_build_name(case, model, run)}{suffix}.xml"), "w", encoding="utf-8") as f:
            f.write(result.final_xml)
    failures = [{"round": f.round_number, "text": f.text} for f in result.round_failures]
    cost_by_agent = {}
    for response in result.responses:
        if response is not None:
            label = getattr(response, "agent_label", "") or "?"
            cost_by_agent[label] = round(cost_by_agent.get(label, 0.0) + response_cost_usd(response), 4)
    return ({
        "case": case["id"], "model": model, "run": run, "pipeline": pipeline.name if pipeline else "standard",
        "succeeded": result.succeeded,
        "stopped_reason": result.stopped_reason, "rounds": result.rounds_used,
        # Right first time: passed in round 1 with no local re-ask either; in Small steps, with no step failing.
        "first_time": result.succeeded and not failures and (block != "author" or result.rounds_used == 1),
        "local_reasks": sum("Recovered without spending a round" in f["text"] for f in failures),
        "failures": failures,
        "author_calls": author.calls + sum(b.calls for b in steps.values()),
        "calls_by_agent": {"author": author.calls, **{agent: b.calls for agent, b in steps.items()}},
        "cost_usd": round(sum(response_cost_usd(r) for r in result.responses if r is not None), 4),
        "cost_by_agent": cost_by_agent,
        "seconds": seconds,
        "deviations": result.deviations,
        # What the last check left for the review (2026-11-03: a named mistake scoring 0 only by an
        # engine error passed as "passed", and in the bench nobody reviews it).
        "observations": [o.description or f"test case {o.testcase}" for o in (result.observations or [])],
        "left_for_review": sum((o.description or "").startswith("The mistake") for o in (result.observations or [])),
    }, result.final_fields or "")


def _safe(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", model)


def _build_name(case: dict, model: str, run: int) -> str:
    """A build's file name: the case and the model, and the run when a case runs more than once."""
    return f"{case['id']}_{_safe(model)}" + (f"_r{run}" if run else "")


def _run_case_safely(job: tuple, args, out_dir: str) -> dict:
    """
    run_case, with a crash recorded as that build's result (its traceback in
    <case>_<model>.error.txt) instead of losing every other build's: on
    2026-10-21 one API error in one case left a whole run without a report.
    """
    case, model, run = job
    try:
        bank_root = resolve_bank(case.get("bank") or args.default_bank).path
        return run_case(case, model, bank_root, args.effort, args.dry_run, out_dir,
                        pipeline=getattr(args, "pipeline_spec", None), step_models=getattr(args, "step_models_map", None),
                        no_code_tools=getattr(args, "no_code_tools", False),
                        user_rounds=getattr(args, "user_rounds", 0), user_model=getattr(args, "user_model", ""),
                        run=run)
    except Exception as error:  # noqa: BLE001 - the bench reports it; the other builds go on
        with open(os.path.join(out_dir, f"{_build_name(case, model, run)}.error.txt"), "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        return {"case": case["id"], "model": model, "run": run, "succeeded": False,
                "stopped_reason": f"crashed: {type(error).__name__}", "rounds": 0, "first_time": False,
                "local_reasks": 0, "failures": [{"round": 0, "text": str(error)[:600]}],
                "author_calls": 0, "calls_by_agent": {}, "cost_usd": 0.0, "cost_by_agent": {}, "seconds": 0.0,
                "deviations": "", "observations": [], "left_for_review": 0, "passed_at_round": None}


def _write_report(results: list, cases: dict, path_md: str, label: str, user_rounds: int = 0) -> None:
    """A table per run, then each failure in the engine's or the checks' own words."""
    first = sum(r["first_time"] for r in results)
    passed = sum(r["succeeded"] for r in results)
    clean = sum(r["succeeded"] and not r.get("observations") for r in results)
    review = sum(r["succeeded"] and bool(r.get("left_for_review")) for r in results)
    teacher = sum(r.get("user_cost_usd", 0.0) for r in results)
    lines = [f"# Author bench: {label}", "",
             f"{len(results)} builds: {first} right first time, {passed} passed"
             + (" at the first build" if user_rounds else "") + f" ({clean} with nothing left for "
             f"review, {review} with a named mistake left for review), ${spent(results):.2f}"
             + (f" (${teacher:.2f} of it the simulated teacher)" if user_rounds else "") + ".", ""]
    if user_rounds:
        lines += _pass_after_rounds(results, user_rounds)
        lines += ["Each build's row below is its first build (rounds, calls, cost, time); the cost above counts "
                  "every round.", ""]
    if any(r.get("run") for r in results):
        lines += _summary_by_case(results)
    else:
        lines += ["| Case | Model | Passed | Rounds | Re-asks | Author calls | Cost | Time |", "|---|---|---|---|---|---|---|---|"]
    for r in results:
        run = f" (run {r['run']})" if r.get("run") else ""
        left = len(r.get("observations") or [])
        verdict = (f"yes, {left} for review" if left else "yes") if r["succeeded"] else r["stopped_reason"]
        if r.get("passed_at_round"):
            verdict += f"; passed at teacher round {r['passed_at_round']}"
        lines.append(f"| {r['case']}{run} | {r['model']} | {verdict} | "
                     f"{r['rounds']} | {r['local_reasks']} | {r['author_calls']} | ${r['cost_usd']:.3f} | {r['seconds']}s |")
    for r in results:
        if r["failures"] or r.get("observations") or r.get("user_rounds") or r.get("user_rounds_note"):
            run = f", run {r['run']}" if r.get("run") else ""
            lines += ["", f"## {r['case']} ({cases[r['case']]['covers']}), {r['model']}{run}", ""]
            lines += [f"- Round {f['round']}: {f['text'][:600]}" for f in r["failures"]]
            lines += [f"- Left for review: {o[:300]}" for o in r.get("observations") or []]
            for entry in r.get("user_rounds") or []:
                outcome = "passed" if entry.get("succeeded") else entry.get("stopped_reason", "not built")
                said = f"\"{entry['answer']}\"" if entry.get("answer") else "no answer."
                lines.append(f"- Teacher, round {entry['round']}: {said} Then: {outcome}.")
                lines += [f"  - Kept out of the instruction: {d[:200]}" for d in entry.get("dropped") or []]
                lines += [f"  - Round {f['round']}: {f['text'][:400]}" for f in entry.get("failures") or []]
            if r.get("user_rounds_note"):
                lines.append(f"- {r['user_rounds_note']}")
    with open(path_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def spent(results: list) -> float:
    """What a run cost: every round of every build, the simulated teacher's included."""
    return sum((r.get("with_rounds") or r)["cost_usd"] for r in results)


def _pass_after_rounds(results: list, user_rounds: int) -> list:
    """How many builds had passed by each round: 0 the first build, then each round with the simulated teacher."""
    total = max(1, len(results))
    lines = ["Passed after each round with the simulated teacher (round 0 is the first build, as in a run without):",
             "", "| After round | Passed | Share | Teacher answers in this round |", "|---|---|---|---|"]
    for number in range(user_rounds + 1):
        passed = sum(r.get("passed_at_round") is not None and r["passed_at_round"] <= number for r in results)
        answers = sum(e["round"] == number for r in results for e in r.get("user_rounds") or [])
        lines.append(f"| {number} | {passed} of {len(results)} | {100 * passed / total:.0f}% | "
                     f"{answers if number else '-'} |")
    return lines + [""]


def _summary_by_case(results: list) -> list:
    """With several runs a case: how often each case passed, and the whole run's pass rate, before the builds."""
    by_case = {}
    for r in results:
        by_case.setdefault((r["case"], r["model"]), []).append(r)
    passed = sum(r["succeeded"] for r in results)
    lines = [f"Passed {passed} of {len(results)} builds ({100 * passed / max(1, len(results)):.0f}%); "
             f"cases passing every run: {sum(all(r['succeeded'] for r in rs) for rs in by_case.values())} "
             f"of {len(by_case)}.", "",
             "| Case | Model | Passed | Right first time | Mean cost | Mean time |", "|---|---|---|---|---|---|"]
    for (case, model), rs in by_case.items():
        lines.append(f"| {case} | {model} | {sum(r['succeeded'] for r in rs)}/{len(rs)} | "
                     f"{sum(r['first_time'] for r in rs)}/{len(rs)} | ${sum(r['cost_usd'] for r in rs) / len(rs):.3f} | "
                     f"{sum(r['seconds'] for r in rs) / len(rs):.0f}s |")
    return lines + ["", "Each build:", "", "| Case | Model | Passed | Rounds | Re-asks | Author calls | Cost | Time |",
                    "|---|---|---|---|---|---|---|---|"]


def _settings_given(text: str) -> dict:
    """`sheet=true,core_candidates=3` -> {"sheet": True, "core_candidates": 3}; a value that isn't JSON stays a string."""
    settings = {}
    for pair in text.split(","):
        if "=" not in pair:
            continue
        key, value = (part.strip() for part in pair.split("=", 1))
        try:
            settings[key] = json.loads(value)
        except ValueError:
            settings[key] = value
    return settings


DESK_TOOLS = ("docs_reader", "examples_reader")


def _desk_backends(tools, dry_run: bool) -> Optional[dict]:
    """
    The reference desk's two agents when either of its tools is on: scripted in a dry run (free), else on
    their recommended models, as the Retriever is (agents/docs_reader.py). On 2026-11-04 a dry run with
    examples_reader alone got none and billed about a cent: the desk had built real ones itself.
    """
    if not set(tools) & set(DESK_TOOLS):
        return None
    return {agent: _ScriptedAuthor() if dry_run else build_backend(
                agent_name=agent, model=RECOMMENDED[agent].model, effort=RECOMMENDED[agent].effort)
            for agent in ("docs_finder", "docs_reader")}


def _tools_given(current, text: str) -> list:
    """The pipeline's tools with `text` applied: `docs_reader,-golden_examples` adds one and takes one away."""
    tools = list(current)
    for name in (part.strip() for part in text.split(",")):
        if name.startswith("-"):
            tools = [t for t in tools if t != name[1:]]
        elif name and name not in tools:
            tools.append(name)
    return tools


def _models_asked(given, block: str, dry_run: bool) -> str:
    """
    --models as asked; when not given, the recommended Author, or on another pipeline's block each step
    agent's own recommended model ("recommended"). Asked explicitly, a model stays itself: on 2026-11-03 an
    all-Sonnet Small steps run became the recommended mix, `--models claude-sonnet-5-5` being the default's value.
    """
    if given is not None:
        return given
    return "recommended" if block != "author" and not dry_run else RECOMMENDED["author"].model


def main():
    parser = argparse.ArgumentParser(description="The build phase alone, on plans that stay the same (billed unless --dry-run).")
    parser.add_argument("--label", default="", help="a short name for this run, e.g. baseline")
    parser.add_argument("--models", default=None,
                        help="comma-separated models (default: the recommended Author; on Small steps, each step's own)")
    parser.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
    parser.add_argument("--effort", default=RECOMMENDED["author"].effort)
    parser.add_argument("--dry-run", action="store_true", help="a scripted Author: checks the bench itself, costs nothing")
    parser.add_argument("--pipeline", default="standard", help="the pipeline whose block builds (definitions/pipelines/)")
    parser.add_argument("--cases-file", default=CASES_PATH,
                        help="the cases (default: the ten hand-picked ones; tools/bench_cases.py makes one from the banks)")
    parser.add_argument("--set", default="", help="only the cases of this set in the file (simple, choice, other)")
    parser.add_argument("--runs", type=int, default=1, help="builds per case and model, to see past one run's luck")
    parser.add_argument("--workers", type=int, default=5, help="builds at the same time")
    parser.add_argument("--no-code-tools", action="store_true",
                        help="ours without the code tools its file turns on (a before/after measure)")
    parser.add_argument("--step-models", default="",
                        help="Small steps: agent=model,... for some step agents (the others: --models, or recommended)")
    parser.add_argument("--escalate", default="",
                        help="Small steps: model,... a stuck step goes up to, for this run (off unless given: the "
                             "loops are a lens on where the small model gets stuck)")
    parser.add_argument("--settings", default="",
                        help="the block's settings for this run, key=value,... with JSON values (sheet=true)")
    parser.add_argument("--tools", default="",
                        help="the pipeline's code tools for this run: name,... added, -name taken away (docs_reader)")
    parser.add_argument("--user-rounds", type=int, default=0,
                        help="after a build that did not pass, up to this many more, each with a simulated teacher's "
                             "answer to where it got stuck (tools/author_bench/simulated_user.md)")
    parser.add_argument("--user-model", default="",
                        help="the simulated teacher's model (default: the Planner's recommended one)")
    only_haiku.add_option(parser)
    args = parser.parse_args()
    args.pipeline_spec = get_pipeline(args.pipeline)
    if args.settings:
        from dataclasses import replace
        args.pipeline_spec = replace(args.pipeline_spec, settings={**args.pipeline_spec.settings,
                                                                   **_settings_given(args.settings)})
    if args.tools:
        from dataclasses import replace
        from agents.code_tools import CODE_TOOLS
        tools = _tools_given(args.pipeline_spec.settings.get("tools", ()), args.tools)
        unknown = [t for t in tools if t not in CODE_TOOLS or args.pipeline_spec.block not in CODE_TOOLS[t].blocks]
        if unknown:
            parser.error(f"--tools: {', '.join(unknown)} isn't a tool the {args.pipeline_spec.block} block calls")
        args.pipeline_spec = replace(args.pipeline_spec, settings={**args.pipeline_spec.settings, "tools": tools})
    if args.escalate:
        from dataclasses import replace
        ladder = [m.strip() for m in args.escalate.split(",") if m.strip()]
        args.pipeline_spec = replace(args.pipeline_spec, settings={**args.pipeline_spec.settings, "escalate": ladder})
    args.step_models_map = dict(pair.split("=", 1) for pair in args.step_models.split(",") if "=" in pair)
    unknown = sorted(set(args.step_models_map) - set(STEP_AGENTS))
    if unknown:
        parser.error(f"--step-models: no Small steps agent called {', '.join(unknown)} (they are {', '.join(STEP_AGENTS)})")
    if args.dry_run and args.pipeline_spec.block not in SCRIPTED_BLOCKS:
        parser.error(f"--dry-run has no scripted agents for the {args.pipeline_spec.block} block "
                     f"({args.pipeline}), so its real models would run and be billed: leave --dry-run out to run it for real")
    only_haiku.keep(parser, args, [*(args.models or "").split(","), *args.escalate.split(","), *args.step_models_map.values(), args.user_model])
    args.models = _models_asked(args.models, args.pipeline_spec.block, args.dry_run)

    with open(args.cases_file, encoding="utf-8") as f:
        doc = json.load(f)
    wanted = {c.strip() for c in args.cases.split(",") if c.strip()}
    cases = {case["id"]: case for case in doc["cases"]
             if (not wanted or case["id"] in wanted) and (not args.set or case.get("set") == args.set)}
    args.default_bank = doc.get("bank", "")
    models = ["scripted"] if args.dry_run else [m.strip() for m in args.models.split(",") if m.strip()]
    label = args.label or ("dry-run" if args.dry_run else "run")
    if args.pipeline != "standard":
        label = f"{args.pipeline}-{label}"

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(RESULTS_DIR, f"{stamp}_{label}")
    os.makedirs(out_dir, exist_ok=True)
    # The record of real builds stays the record of real builds.
    authoring_loop.log_check = lambda *args, **kwargs: None
    runs = range(1, args.runs + 1) if args.runs > 1 else [0]
    jobs = [(case, model, run) for run in runs for case in cases.values() for model in models]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda job: _run_case_safely(job, args, out_dir), jobs))

    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"label": label, "dry_run": args.dry_run, "pipeline": args.pipeline,
                   "step_models": args.step_models_map, "user_rounds": args.user_rounds,
                   "user_model": args.user_model if args.user_rounds else "", "results": results},
                  f, ensure_ascii=False, indent=1)
    _write_report(results, cases, os.path.join(out_dir, "report.md"), label, user_rounds=args.user_rounds)
    after = (f", {sum(r.get('passed_at_round') is not None for r in results)} passed within {args.user_rounds} "
             f"teacher round(s)" if args.user_rounds else "")
    print(f"{len(results)} builds, {sum(r['first_time'] for r in results)} right first time{after}, "
          f"${spent(results):.2f}. Report: {os.path.join(out_dir, 'report.md')}")


if __name__ == "__main__":
    main()
