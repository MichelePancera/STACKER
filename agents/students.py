"""
The two student agents: they try a draft that passed STACK's checks before
the Planner reviews it (session 3 of docs/batch_work_plan.md, 2026-10-22;
designed in the log of 2026-10-22, near midnight).

- The breaker (`breaker`, Sonnet by default): solves the question, then
  tries odd but correct forms, syntax traps and other variants.
- The typical student (`student`, Haiku by default): makes the mistakes
  students usually make, and judges whether the feedback helps.

Both are blind, by code: they work through agents/student_view.py's
BlindQuestion and are given nothing else. Not the XML, the plan, the model
answer or the Planner's conversation. Each ends with report_findings, at
most 5 findings (decision 8 of docs/batch_work_plan.md), which go to the
Planner's review. The Planner gives each a verdict and the person can
overrule it (agents/planner.py, webapp/server/run_host.py).

A finding the student submitted carries the engine's own reply to those
answers, re-run here (free, no model): the Planner judges what STACK did,
not the student's account of it.

Each student is a piece (issue #27): its prompt parts and agent.json under
definitions/agents/<name>/, model, effort and an on/off switch in Settings >
Assistants. Switched off, it doesn't run; with both off, nothing here runs.

READERS OF THE PERSON'S OWN (2026-12-29). A pipeline of theirs can have more
(agents/pipelines.py's `readers`): a name, and what to look for in their own
words ("language too hard for 14-year-olds"). Each runs beside the students,
as blind, on the `own_reader` assistant, and reports the same way.
"""
import contextvars
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from typing import Optional

from agents.agent_settings import live_settings
from agents.backend import EmptyFinalReplyError
from agents.definitions import agent_prompt
from agents.progress_log import emit
from agents.run_control import check_stop
from agents.student_view import (CHECK_ANSWER, MAX_SUBMISSIONS, SUBMIT_ANSWERS, STUDENT_TOOL_NAMES, STUDENT_TOOLS,
                                  BlindQuestion, checked_answers, student_tool_executor, submitted_tries)

STUDENTS = ("breaker", "student")
MAX_FINDINGS = 5
# A student's call: each try is a check and a submit, one tool round each, so
# every allowed submission fits with room to look and report (B3 of the
# review of 2026-10-22: at 30, 14 tries used 29 rounds, and the last call,
# made without tools, could never report). Several tries now go in one round
# (agents/student_view.py's MAX_PER_CALL); this stays the ceiling.
MAX_TOOL_ROUNDS = 2 * MAX_SUBMISSIONS + 10
# How long a student tries before it is asked to report (Michele, 2026-11-02: "students should
# not take so long"). Team run 4: 85 s each (median), up to 2 minutes; the live test, 2 to 4.
# The person waits for them before the review, so the wait is capped, not the tries: those go
# several to a call.
TIME_LIMIT = 60
TIME_UP = "Time's up: call report_findings now with what you found."
# How many variants it has is said up front: in the live batch test (2026-10-22) both
# students stayed on variant 1 almost every time. No minimum of answers or variants
# (Michele, 2026-10-23): a true/false or a choice of three has few to try; the aim is
# in their prompts. Variant 1 comes with it, which saves the first round.
START_MESSAGE = ("Try the question (it has {variants} variant(s); variant 1 is below). Send several tries in one "
                 "call: it's faster. You have about a minute; end with report_findings.\n\n{shown}")
START_LOOK_FIRST = ("Try the question (show_question first; it has {variants} variant(s)). Send several tries in "
                    "one call: it's faster. You have about a minute; end with report_findings.")
ABOUT = ("marking", "feedback", "display")
# Asked once, with only report_findings, of a student that stopped without reporting.
REPORT_NOW = ("You stopped without report_findings. Here is what you did:\n{tries}\n\n"
              "Call report_findings now with what the question gets wrong (an empty list if nothing).")
REPORT_IN_TIME = ("Time's up. Here is what you did:\n{tries}\n\n"
                  "Call report_findings now with what the question gets wrong (an empty list if nothing).")
# The clock TIME_LIMIT is read on (the tests move it).
_clock = time.monotonic
# What the review reads for a student that reported nothing, even when asked again:
# its silence is not a clean pass.
SILENT_LINE = "- {title}: didn't report ({why}); that says nothing about this draft, not that it is fine."

REPORT_FINDINGS = "report_findings"
REPORT_FINDINGS_TOOL = {
    "name": REPORT_FINDINGS,
    "description": f"End your attempt with what the question gets wrong: at most {MAX_FINDINGS}, the most "
                   "serious first; an empty list when nothing is wrong. Something that works is not a finding.",
    "input_schema": {
        "type": "object",
        "properties": {
            "findings": {
                "type": "array",
                "maxItems": MAX_FINDINGS,
                "items": {
                    "type": "object",
                    "properties": {
                        "about": {"type": "string", "enum": list(ABOUT),
                                  "description": "marking: how an answer was read or marked (a refused or "
                                                 "unreadable answer too); feedback: what was said; display: "
                                                 "what the question shows before any answer."},
                        "variant": {"type": "integer"},
                        "answers": {"type": "object", "additionalProperties": {"type": "string"},
                                    "description": "What you submitted, input -> value; needed unless it is about the display."},
                        "what_happened": {"type": "string", "description": "The mark and feedback you got, or what you saw."},
                        "why_wrong": {"type": "string", "description": "Why that is a problem in the question."},
                    },
                    "required": ["about", "what_happened", "why_wrong"],
                },
            },
        },
        "required": ["findings"],
    },
}


@dataclass
class StudentFinding:
    """One finding, numbered for the review ("F1"), with the engine's own reply to its answers."""
    number: str
    student: str
    what_happened: str
    why_wrong: str
    variant: int = 1
    answers: dict = field(default_factory=dict)
    engine: str = ""   # the answers re-submitted by the code, its reply word for word
    about: str = ""    # "marking", "feedback" or "display" (ABOUT), as the student said
    who: str = ""      # a reader of the person's own: the name they gave it; "" for a student

    @property
    def title(self) -> str:
        from agents import agent_registry
        return self.who or agent_registry.title(self.student)

    def describe(self) -> str:
        lines = [f"{self.number} ({self.title}), variant {self.variant}"
                 + (f", about the {self.about}" if self.about else "")]
        if self.answers:
            lines.append(f"  Submitted: {json.dumps(self.answers, ensure_ascii=False)}")
        lines.append(f"  Saw: {self.what_happened}")
        lines.append(f"  Says: {self.why_wrong}")
        if self.engine:
            lines.append("  STACK, re-run on those answers: " + self.engine.replace("\n", "\n    "))
        return "\n".join(lines)


def _decoded(raw):
    """`raw`, a JSON string decoded (Grok and DeepSeek can send one); anything else unchanged."""
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except ValueError:
            return None
    return raw


def _as_list(raw) -> list:
    """
    report_findings' `findings` as a list of entries, whatever shape it came
    in (B2 of the review of 2026-10-22): a JSON string decoded, a single
    finding sent as a dict taken as a list of one; anything else, no findings.
    """
    raw = _decoded(raw)
    if isinstance(raw, dict):
        return [raw]
    return raw if isinstance(raw, list) else []


def _typed(tries: list) -> set:
    """Every (input, answer) a student submitted or checked, without spaces: what its findings may quote."""
    typed = set()
    for name, tool_input, _ in tries:
        if name == SUBMIT_ANSWERS:
            pairs = [pair for one in submitted_tries(tool_input) for pair in one["answers"].items()]
        elif name == CHECK_ANSWER:
            pairs = [(check["input"], check["answer"]) for check in checked_answers(tool_input)]
        else:
            continue
        typed.update((str(k), _spaced(v)) for k, v in pairs)
    return typed


def _spaced(value) -> str:
    """The answer without its spaces: "6 * x" quoted as "6*x" is the same answer."""
    return "".join(str(value).split())


def _answers_typed(answers: dict, typed: set) -> bool:
    """Whether every answer of a finding is one the student really typed (not a note about it)."""
    return all((str(k), _spaced(v)) in typed for k, v in answers.items())


def _an_equation_told_by_stack(answers: dict, what_happened: str) -> bool:
    """
    `x = 9/5` typed where a value is asked: STACK itself tells the student to type only the value, in every question. Reported
    as a fault, it sent a right question back to be rebuilt with an equation node, and the lowest terms were lost (T20, 2026-12-30).
    """
    return bool(answers) and all(re.match(r"\s*[A-Za-z]\w*\s*=(?!=)", a) for a in answers.values()) \
        and "an equation is not expected" in what_happened


def _findings_from(student: str, raw, question: BlindQuestion, typed: Optional[set] = None) -> list:
    """
    The findings a student reported, at most MAX_FINDINGS, each with the
    engine's reply to its answers. Answers it never typed (a note written into
    the field: "3n+2 (checked via check_answer ...)", live batch test
    2026-10-23) are dropped rather than re-run: their re-run was unreadable,
    and a confirmed finding would carry them into every later build.
    """
    found = []
    for entry in _as_list(raw)[:MAX_FINDINGS]:
        entry = _decoded(entry)
        if not isinstance(entry, dict):
            continue
        given = _decoded(entry.get("answers"))
        answers = {str(k): str(v) for k, v in given.items()} if isinstance(given, dict) else {}
        if typed is not None and not _answers_typed(answers, typed):
            answers = {}
        try:
            variant = int(entry.get("variant") or 1)
        except (TypeError, ValueError):
            variant = 1
        about = str(entry.get("about") or "").strip().lower()
        finding = StudentFinding(number="", student=student, variant=variant, answers=answers,
                                 about=about if about in ABOUT else "",
                                 what_happened=str(entry.get("what_happened") or "").strip(),
                                 why_wrong=str(entry.get("why_wrong") or "").strip())
        if _an_equation_told_by_stack(answers, finding.what_happened):
            continue
        if answers:
            finding.engine = question.replay(answers, variant)
        found.append(finding)
    return found


def _report_refusal(raw, question: BlindQuestion, typed: set = frozenset()) -> str:
    """
    Why a report is refused, "" when it is taken: a finding about a mark or
    the feedback with no answers for the code to re-run (the live batch test,
    2026-10-22: Q1's three findings came without them), or with answers the
    student never typed (2026-10-23: a note written into the field). Checked
    on the first report only. How many answers it tried is never a reason
    (Michele, 2026-10-23: no hard minimum).
    """
    problems = []
    for number, entry in enumerate(_as_list(raw), start=1):
        entry = _decoded(entry)
        if not isinstance(entry, dict):
            continue
        answers = _decoded(entry.get("answers"))
        if isinstance(answers, dict) and answers and not _answers_typed(answers, typed):
            problems.append(f"finding {number}'s answers are not exactly what you typed: give each answer "
                            "as you submitted or checked it, with no notes in that field")
            continue
        if str(entry.get("about") or "").strip().lower() == "display":
            continue
        if not answers:
            problems.append(f"finding {number} is about a mark or the feedback but gives no answers: "
                            "give the answers you submitted, or drop it")
    if not problems:
        return ""
    return "Not recorded yet: " + "; ".join(problems) + ". Then call report_findings again."


def _tries_text(tries: list) -> str:
    """What a student did, for the re-ask: each check and submit with STACK's reply, shortened."""
    lines = []
    for name, tool_input, result in tries:
        if name == "show_question":
            continue  # the question itself is long, and the student has read it
        # 500 characters a try: a call can carry several (agents/student_view.py's MAX_PER_CALL).
        limit = 500 * max(1, len(submitted_tries(tool_input)) if name == SUBMIT_ANSWERS
                          else len(checked_answers(tool_input)))
        reply = result if len(result) <= limit else result[:limit] + " ..."
        lines.append(f"- {name} {json.dumps(tool_input, ensure_ascii=False)}: {reply}")
    return "\n".join(lines) or "- (no answer tried)"


def _run_one(student: str, xml: str, client, backend, reader: Optional[dict] = None) -> tuple:
    """
    (findings, responses, silence) of one student on `xml`; never raises.
    `responses`: every call it made (two when it was asked again), for the
    cost. `silence` is "" when it reported, else why it didn't (it failed, or it
    stopped without report_findings even when asked once more): the review
    is told, so a silence is never read as a clean pass (B3, 2026-10-22).
    `reader`: one of the person's own, {"name", "looks_for"}.
    """
    question = BlindQuestion(xml, client)
    tools_executor = student_tool_executor(question)
    reported = {"findings": None, "refused": False, "late": False}
    tries = []
    started = _clock()

    def execute(name: str, tool_input: dict) -> str:
        if name == REPORT_FINDINGS:
            findings = (tool_input or {}).get("findings") or []
            if not reported["refused"]:
                refusal = _report_refusal(findings, question, _typed(tries))
                if refusal:
                    reported["refused"] = True  # once: the next report is taken as it is
                    emit(student, "report_refused", refusal, console=False, title=title)
                    return refusal
            reported["findings"] = findings
            return "Recorded."
        if name in STUDENT_TOOL_NAMES:
            if _clock() - started > TIME_LIMIT:
                reported["late"] = True  # its turn ends after this round; it is asked to report
                return TIME_UP
            result = tools_executor(name, tool_input)
            tries.append((name, tool_input, result))
            return result
        return f"Error: unknown tool '{name}'."

    from agents import agent_registry
    title = reader["name"] if reader else agent_registry.title(student)
    prompt = agent_prompt(student, looks_for=reader["looks_for"]) if reader else agent_prompt(student)
    emit(student, "trying", "Trying the question as a student…", title=title)
    try:
        shown = question.show(1)
    except Exception:  # noqa: BLE001 - an engine that can't show it: the student looks itself, as before
        shown = "Error"
    start = (START_LOOK_FIRST.format(variants=question.variants) if shown.startswith("Error")
             else START_MESSAGE.format(variants=question.variants, shown=shown))
    responses = []
    try:
        try:
            # stop_when, not terminal_tools: a refused report must leave the student its turn.
            responses.append(backend.generate(
                system_prompt=prompt, user_message=start, agent_label=student,
                tools=STUDENT_TOOLS + [REPORT_FINDINGS_TOOL], tool_executor=execute,
                stop_when=lambda: reported["findings"] is not None or reported["late"],
                max_tool_rounds=MAX_TOOL_ROUNDS,
            ))
        except EmptyFinalReplyError:
            pass  # its last reply, at the round limit with no tools, was empty (journalled already): ask it to report
        if reported["findings"] is None:
            # Its minute is up, it ran out of rounds, or it ended in plain text: asked once, with only the report tool.
            if reported["late"]:
                emit(student, "time_up", "Time's up for the student; asking it to report.", title=title)
            else:
                emit(student, "retry", "The student stopped without reporting; asking it to report.", title=title)
            responses.append(backend.generate(
                system_prompt=prompt,
                user_message=(REPORT_IN_TIME if reported["late"] else REPORT_NOW).format(tries=_tries_text(tries)),
                agent_label=student, tools=[REPORT_FINDINGS_TOOL], tool_executor=execute,
                terminal_tools={REPORT_FINDINGS}, max_tool_rounds=1,
            ))
        findings = _findings_from(student, reported["findings"], question, _typed(tries))
        for finding in findings:
            finding.who = title if reader else ""
    except Exception as error:  # noqa: BLE001 - a student is advice: the review goes on without it
        if type(error).__name__ == "RunStopped":
            raise
        emit(student, "failed", f"The student could not finish: {error}", title=title)
        return [], responses, "it could not finish"
    if reported["findings"] is None:
        emit(student, "silent", "The student didn't report.", title=title, submissions=question.submissions)
        return [], responses, "it stopped without report_findings"
    emit(student, "reported", f"{len(findings)} finding(s)", title=title, findings=len(findings),
         submissions=question.submissions)
    return findings, responses, ""


def try_reader(reader: dict, xml: str, client, backend) -> dict:
    """One reader on one question, now, for the person writing it: its findings in words, why it said nothing, its cost."""
    from agents.pricing import response_cost_usd
    from agents.pipelines import OWN_READER
    found, responses, silence = _run_one(OWN_READER, xml, client, backend, reader)
    costs = [response_cost_usd(response) for response in responses]
    return {"findings": [{"saw": f.what_happened, "says": f.why_wrong, "variant": f.variant,
                          "answers": ", ".join(f"{name}: {value}" for name, value in f.answers.items())} for f in found],
            "silent": silence, "cost_usd": round(sum(c for c in costs if c), 4)}


def students_on() -> list:
    """The students switched on in Settings, in order."""
    settings = live_settings()
    return [name for name in STUDENTS if settings.get(name).enabled]


def run_students(xml: str, client, backends: dict, only_readers: bool = False) -> tuple:
    """
    (findings, responses, silent): every student switched on, and every reader of the person's own (alone
    with `only_readers`, where an exam takes the students' place: agents/finest.py), tries `xml`, at
    the same time, each in its own copy of the run's context (Stop, notes and
    the cost journal follow it). Findings are numbered F1, F2, ... across
    both. `silent`: a line (SILENT_LINE) for each student that reported
    nothing, for findings_text. `backends`: {student name: AgentBackend},
    built by the caller.
    """
    from agents.pipelines import OWN_READER, readers_at_work
    runs = [(name, None) for name in ([] if only_readers else students_on()) if name in backends]
    runs += [(OWN_READER, reader) for reader in readers_at_work() if OWN_READER in backends]
    if not runs or not xml:
        return [], [], []
    pool = ThreadPoolExecutor(max_workers=len(runs))
    try:
        futures = [pool.submit(contextvars.copy_context().run, _run_one, name, xml, client, backends[name], reader)
                   for name, reader in runs]
        # Stop ends this step at once (issue #40: it waited minutes for the students' calls in flight).
        # What they reported is already in the log; the ones still trying stop at their next check.
        pending = set(futures)
        while pending:
            _, pending = wait(pending, timeout=0.25)
            check_stop()
        results = [future.result() for future in futures]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    from agents import agent_registry
    findings, responses, silent = [], [], []
    for (name, reader), (found, made, silence) in zip(runs, results):
        findings.extend(found)
        responses.extend(response for response in made if response is not None)
        if silence:
            silent.append(SILENT_LINE.format(title=reader["name"] if reader else agent_registry.title(name), why=silence))
    for index, finding in enumerate(findings, start=1):
        finding.number = f"F{index}"
    return findings, responses, silent


def findings_text(findings: list, replays: Optional[list] = None, silent: Optional[list] = None,
                  verdicts_with: str = " with judge_findings") -> str:
    """The review summary's section on the students, "" when there is nothing to say. `verdicts_with`: how a
    verdict is given, "" where judge_findings isn't a tool (the CLI, agents/conductor.py)."""
    lines = []
    if findings:
        lines.append("What the students found (they saw only what a student sees). Give each a verdict"
                     f"{verdicts_with}:")
        lines.extend(finding.describe() for finding in findings)
    if silent:
        if lines:
            lines.append("")
        lines.append("Students with no report on this draft:")
        lines.extend(silent)
    if replays:
        if lines:
            lines.append("")
        lines.append("Findings confirmed in earlier reviews, re-run on this draft (no model):")
        lines.extend(replays)
    return "\n".join(lines)


def as_records(findings: list) -> list:
    """The findings as plain dicts, for the review_ready record and the review screen (with each student's name)."""
    return [{**asdict(finding), "student_title": finding.title} for finding in findings]


def build_backends() -> dict:
    """{student: its backend} for the students switched on, and for the person's own readers when the pipeline has some
    (agents/backend_router.py, live settings like every agent)."""
    from agents.backend_router import build_backend
    from agents.pipelines import OWN_READER, readers_at_work
    return {name: build_backend(agent_name=name) for name in [*students_on(), *([OWN_READER] if readers_at_work() else [])]}


# --- Confirmed findings, kept in the question's log and re-run on later builds -------------
#
# A finding the review confirms as a defect is written to the question's log
# (X_logs.md, committed with the question), one JSON line each. Every later
# build of the question, in this sitting or a later edit, re-submits its
# answers to the new draft (the engine only: free) and shows the Planner what
# STACK now does: a defect once fixed stays fixed.

KEPT_AGENT = "students"
KEPT_LABEL = "confirmed findings"
_KEPT_HEADING = f"— {KEPT_AGENT} · {KEPT_LABEL} ("


def kept_findings(metadata: str) -> list:
    """Every confirmed finding in a question's log, oldest first, as dicts."""
    from agents.question_metadata import _FENCED_BODY, _split_entries
    kept = []
    for entry in _split_entries(metadata or ""):
        if _KEPT_HEADING not in entry.split("\n", 1)[0]:
            continue
        body = _FENCED_BODY.search(entry)
        for line in (body.group(2) if body else "").splitlines():
            if line.startswith("{"):
                try:
                    kept.append(json.loads(line))
                except ValueError:
                    continue
    return kept


def keep_entry(metadata: str, defects: list) -> str:
    """`metadata` with the review's confirmed findings appended as one entry."""
    from agents.question_metadata import MetadataEntry, append_entry, next_sequence
    fields = ("student", "variant", "answers", "what_happened", "why_wrong")
    lines = [json.dumps({key: finding.get(key) for key in fields}, ensure_ascii=False) for finding in defects]
    return append_entry(metadata, MetadataEntry(sequence=next_sequence(metadata), agent=KEPT_AGENT,
                                                round_label=KEPT_LABEL, body="\n".join(lines)))


def replay_kept(xml: str, client, kept: list) -> list:
    """Each kept finding with answers, re-run on `xml`: one text per finding, for the review."""
    if not xml or not kept:
        return []
    question = BlindQuestion(xml, client)
    replays = []
    for finding in kept:
        answers = finding.get("answers") or {}
        if not answers:
            continue
        result = question.replay(answers, finding.get("variant") or 1)
        replays.append(f"- Was: {finding.get('why_wrong', '')}\n  Submitted: "
                       f"{json.dumps(answers, ensure_ascii=False)}\n  Now: " + result.replace("\n", "\n    "))
    return replays
