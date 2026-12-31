"""
Analyze a set of STACK questions (a bank, a part of one, a folder or a Moodle export) and say what could be better,
then help fix it one finding at a time (Michele, 2026-11-30: "given a question bank or a specified set of questions,
analyze it, report on what could be improved"; everything said in the chat, a short line while it runs, then a guided
fix). The `analyze` skill (definitions/skills/analyze/) drives it through the MCP tool of the same name
(agents/mcp_server.py); the app can call the same functions later.

WHAT A RUN DOES, cheapest first (feedback "pipeline priorities": no bugs, then quality, then cheap):
1. `start`: choose the questions (a bank by name, or a path; narrowed by `only` patterns and a limit).
2. `check_next`: the checks every STACKER build gets, on the STACK-API, a few questions a call, so each call is a
   progress line for the chat. Free: no model.
3. `bank_view`: what only the whole set shows (near-duplicates, no randomisation, no worked solution, trees that
   never say anything, the mix of conventions). Code only.
4. `review_batches` / `review_apply`: a model reads each question (the person's own subagents, their subscription)
   with the rubric in definitions/skills/analyze/reviewer.md; every answer it proposes to try is graded on the
   STACK-API before it is reported (`try_answers`), so a model's claim that something is marked wrong becomes a
   checked fact or is dropped.
   If the person wants them, the same reading writes each question's description file (the Planner's eight
   sections, agents/question_description.py): for those without one, or for all.
   If the person says yes, `gaps_brief` / `gaps_apply`: what the set is missing, a subagent's suggestions from an
   overview code writes (and the course's outline, when given), each searched in the plan library for a question
   that already fills it (Michele, 2026-12-01).
5. `summary`: the report for the chat. Real problems (fails + grading problems) are the headline; warnings, house
   rules and teaching suggestions are listed but never counted (Michele, 2026-11-28).
6. The guided fix: `findings`, `working_copy`, `recheck`, `decide`, `finish`. Fixes are made on copies in the run's
   own folder; nothing reaches a bank, a branch or a PR unless the person says so at `finish`.

TWO DOORS, ONE STEP: the MCP tool `analyze` (the plugin) and the command `python -m agents.bank_analysis <action>`
(this repo with no plugin, Michele 2026-11-30: "if not with slash analyze, how do i run the skill? (no plugin)") both
call `step`, with the same arguments.

WHERE A RUN LIVES: ~/.stacker/analyze/<run>/ (STACKER_ANALYZE_HOME to move it), never in the bank: a bank's own
quality/ folder holds an older pass, and reading it would report stale results and never see a fix.
"""

import contextvars
import datetime
import fnmatch
import html
import json
import os
import re
import shutil
import textwrap
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from agents import checked_marks
from agents.whole_files import read_json, write_json, write_text

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The two model parts are app agents (definitions/agents/<name>/, 2026-12-01): their words are on the Agents page, a
# person's own copy of a part wins (agents/definitions.py), and the skill's subagents read the same text.
REVIEWER_AGENT, GAPS_AGENT, JUDGE_AGENT = "analysis_reviewer", "gaps_reader", "marking_judge"


def agent_words(agent: str) -> str:
    """An analysis agent's instructions, as the app builds them (the person's own copy of a part included)."""
    from agents.definitions import agent_prompt
    return agent_prompt(agent)
HOME_ENV = "STACKER_ANALYZE_HOME"


class AnalyzeError(ValueError):
    """Something the person (or the skill) asked that can't be done, said in words."""


def analyze_home(environ: Optional[dict] = None) -> str:
    """Where the runs are kept: STACKER_ANALYZE_HOME, else ~/.stacker/analyze."""
    environ = os.environ if environ is None else environ
    return (environ.get(HOME_ENV) or "").strip() or os.path.join(os.path.expanduser("~"), ".stacker", "analyze")


# --- levels: how bad a question's worst finding is (the same scale as tools/check_open_bank.py) ----------------

LEVELS = {3: "fails STACK's checks", 2: "grading problems", 1: "passes, with warnings", 0: "clean"}
# A grading finding that is only our house rule (a matrix of numbers taking a letter in a cell): kept apart,
# between 2 and 1, and not counted as a real problem (Michele, 2026-11-28).
HOUSE_RULES = 1.5
LEVELS[HOUSE_RULES] = "our house rules only (a matrix cell taking a letter)"
_HOUSE_RULE = re.compile(r"accepts a letter in its cells")
# A plan line where code read a draw as the right answer ("right answer 9+rand(6)").
_ODD_PLAN = re.compile(r"right answer[^\n]*\brand\w*\(", re.I)
_SAYS_NOTHING = re.compile(r"test case\(s\) failed —\s*$")


def real_problem(level) -> bool:
    """What the headline counts: fails STACK's checks, or a grading problem (not a house rule alone)."""
    return level in (2, 3)


# --- finding the questions -------------------------------------------------------------------------------------

def question_folders(bank_dir: str) -> list:
    """
    (its path, the xml file, the plan file) of every question, in a stable order: a folder under questions/, or in a
    bank in gitsync's shape a STACK question's file under top/ (its path without .xml).
    """
    root = os.path.join(bank_dir, "questions")
    if not os.path.isdir(root) and os.path.isdir(os.path.join(bank_dir, "top")):
        return gitsync_questions(bank_dir)
    found = []
    for dirpath, dirs, files in os.walk(root):
        dirs.sort()
        leaf = os.path.basename(dirpath)
        if f"{leaf}.xml" in files:
            relative = os.path.relpath(dirpath, root).replace(os.sep, "/")
            found.append((relative, os.path.join(dirpath, f"{leaf}.xml"),
                          os.path.join(dirpath, f"{leaf}_description.md")))
    return found


def gitsync_questions(bank_dir: str) -> list:
    """Every STACK question of a bank in gitsync's shape: (path under top/ without .xml, its file, its plan)."""
    top, found = os.path.join(bank_dir, "top"), []
    for dirpath, dirs, files in os.walk(top):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(".xml"):
                continue
            path = os.path.join(dirpath, name)
            with open(path, encoding="utf-8", errors="replace") as f:
                if '<question type="stack">' not in f.read():
                    continue
            relative = os.path.relpath(path, top).replace(os.sep, "/")[:-4]
            leaf = relative.rsplit("/", 1)[-1]
            found.append((relative, path, os.path.join(bank_dir, "stacker", *relative.split("/"),
                                                       f"{leaf}_description.md")))
    return found


_STACK_QUESTION = re.compile(r'<question\s+type="stack">.*?</question>', re.S)
_NAME = re.compile(r"<name>\s*<text>(.*?)</text>", re.S)


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", html.unescape(text or "")).strip("-")[:60] or "question"


def loose_questions(path: str, run_dir: str) -> list:
    """
    The STACK questions in a file or a folder that is not a bank: every .xml under it. A file holding several
    questions (a Moodle export) is split into the run's source/ folder, one file each, so each can be checked,
    fixed and rechecked on its own. Other question types are left out.
    """
    files = [path] if os.path.isfile(path) else sorted(
        os.path.join(d, n) for d, _, names in os.walk(path) for n in names if n.lower().endswith(".xml"))
    found = []
    for file in files:
        with open(file, encoding="utf-8", errors="replace") as f:
            text = f.read()
        blocks = _STACK_QUESTION.findall(text)
        base = os.path.dirname(path) if os.path.isfile(path) else path
        relative = os.path.relpath(file, base).replace(os.sep, "/")[:-4]
        if len(blocks) == 1 and text.count("<question ") == 1:
            found.append((relative, file, ""))
            continue
        for number, block in enumerate(blocks, 1):
            name = _NAME.search(block)
            part = f"{relative}/{number:03d}-{_slug(name.group(1) if name else '')}"
            target = os.path.join(run_dir, "source", *part.split("/")) + ".xml"
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="\n") as f:
                f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<quiz>\n{block}\n</quiz>\n')
            found.append((part, target, ""))
    return found


def _matches(path: str, patterns: list) -> bool:
    """A pattern is a glob (`Unit 3/*`) or the start of a path (`Unit 3`), either case."""
    low = path.lower()
    for pattern in patterns:
        p = pattern.strip().strip("/").lower()
        if p and (fnmatch.fnmatch(low, p) or low == p or low.startswith(p + "/")):
            return True
    return False


def resolve_source(bank: str = "", path: str = "") -> dict:
    """
    Where the questions come from: {"name", "dir", "layout", "kind", "version_root"}. A bank by name: a configured
    one (question_banks.json, with its layout), "open bank", or a community bank by its folder's name or the end of
    it ("calculus"). Or a path: a bank's clone, a folder of .xml files, or one file.
    `version_root` is the bank whose settings say which STACK version to check against (configured banks only).
    """
    if path:
        full = os.path.abspath(os.path.expanduser(path))
        if not os.path.exists(full):
            raise AnalyzeError(f"There is nothing at {full}.")
        if os.path.isdir(os.path.join(full, "questions")):
            layout = "native"
        elif os.path.isdir(os.path.join(full, "top")):
            layout = "gitsync"
        else:
            layout = "loose"
        name = os.path.basename(os.path.normpath(full)) or "questions"
        return {"name": name, "dir": full, "layout": layout, "kind": "path", "version_root": ""}
    if not bank.strip():
        raise AnalyzeError("Say which questions: a bank's name (`bank`) or a file or folder (`path`).")
    wanted = bank.strip().lower()
    if wanted in ("open", "open bank", "the open bank", "stacker-open-bank"):
        from agents.open_bank import open_bank_dir
        return {"name": "the open bank", "dir": open_bank_dir(), "layout": "native", "kind": "open",
                "version_root": ""}
    from agents.question_banks import list_known_banks, resolve_bank
    try:
        info = resolve_bank(bank)
        return {"name": info.name, "dir": info.path, "layout": info.layout, "kind": "configured",
                "version_root": info.path}
    except ValueError:
        pass
    from agents.community_banks import bank_dirs
    community = bank_dirs()
    for folder in community:
        if wanted in (os.path.basename(os.path.normpath(folder)).lower(), community_name(folder)):
            return {"name": community_name(folder), "dir": folder, "layout": "gitsync", "kind": "community",
                    "version_root": ""}
    known = [b.name for b in list_known_banks()] + ["open bank"] + [community_name(d) for d in community]
    raise AnalyzeError(f"'{bank}' isn't a bank I know. Known: {', '.join(known)}. Or give a `path`.")


def bank_snapshot(source: dict, run_dir: str) -> list:
    """
    A configured bank's STACK questions as on its main branch, the copy the app reads (agents/question_bank.py reads
    origin/main, never the working tree), written into the run's source/ folder: what is checked and fixed is what
    the bank holds, whatever the clone's working tree has. Fetched first; offline, the last fetch is read.
    """
    from agents.question_bank import list_question_files, read_all_question_files
    try:
        list_question_files(source["dir"], layout=source["layout"], fetch=True)
    except Exception:  # noqa: BLE001 - offline: the local copy of the remote is read as it is
        pass
    found = []
    for relative, xml in sorted(read_all_question_files(source["dir"], layout=source["layout"]).items()):
        if '<question type="stack">' not in xml:
            continue
        path = relative[:-4] if relative.endswith(".xml") else relative
        parts = path.split("/")
        if source["layout"] == "native" and len(parts) > 1 and parts[-1] == parts[-2]:
            path = "/".join(parts[:-1])   # questions/<folder>/<leaf>/<leaf>.xml is the question <folder>/<leaf>
        target = os.path.join(run_dir, "source", *path.split("/")) + ".xml"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(xml)
        found.append((path, target, ""))
    return found


def mark_descriptions(source: dict, questions: list) -> None:
    """
    Each question's `description` (where its description file goes, relative to the source's folder; "" for a
    question split from an export, which has no folder of its own) and `described` (whether one is there). A
    configured bank's are read on its main branch, as its questions are, with agents/question_bank.py's own rule
    for the file's name.
    """
    if source["kind"] == "configured":
        from agents.question_bank import _description_path_for, _layout_for, _run
        root = _layout_for(source["layout"]).root_folder
        try:
            listed = set(_run(["git", "ls-tree", "-r", "--name-only", "origin/main", "--", root],
                              cwd=source["dir"]).splitlines())
        except Exception:  # noqa: BLE001 - no listing: every question is taken as having none
            listed = set()
        for q in questions:
            leaf = q["path"].rsplit("/", 1)[-1]
            xml = f"{q['path']}/{leaf}.xml" if source["layout"] == "native" else f"{q['path']}.xml"
            q["description"] = f"{root}/{_description_path_for(xml)}"
            q["described"] = q["description"] in listed
        return
    base = os.path.abspath(source["dir"] if os.path.isdir(source["dir"]) else os.path.dirname(source["dir"]))
    for q in questions:
        if q["plan"]:
            target = q["plan"]                                  # a bank's: where the bank keeps it
        elif os.path.abspath(q["xml"]).startswith(base + os.sep):
            target = q["xml"][:-4] + "_description.md"          # a loose file's: beside it
        else:
            target = ""                                         # split from an export: no place of its own
        q["description"] = os.path.relpath(target, base).replace(os.sep, "/") if target else ""
        q["described"] = bool(target) and os.path.isfile(target)


def community_name(folder: str) -> str:
    """A community bank's short name: `STACKER-bank-calculus-76e791db` (the app's copy) or `calculus` -> calculus."""
    base = re.sub(r"-[0-9a-f]{8}$", "", os.path.basename(os.path.normpath(folder)).lower())
    return base[len("stacker-bank-"):] if base.startswith("stacker-bank-") else base


def select_questions(source: dict, run_dir: str, only: Optional[list] = None, limit: int = 0) -> list:
    """The questions of a source, narrowed by `only` patterns, at most `limit` (0: all)."""
    if source["kind"] == "configured":
        found = bank_snapshot(source, run_dir)
    elif source["layout"] == "loose":
        found = loose_questions(source["dir"], run_dir)
    else:
        found = question_folders(source["dir"])
    if only:
        found = [q for q in found if _matches(q[0], only)]
    return found[:limit] if limit else found


# --- one question's check: the checks a STACKER build gets ---------------------------------------------------

def check_one(relative: str, xml_path: str, plan_path: str, client, bank_root: Optional[str] = None,
              own_tests_only: bool = False, max_seeds: int = 0) -> dict:
    """
    One question's record: its level, what failed or warned, and how long it took. `own_tests_only`: STACK's own
    check runs the question's own test cases, not again the answers just tried (see _OwnTestsOnly). `max_seeds`:
    at most that many variants (cap_seeds). Both off, it is the build's check exactly (tools/check_open_bank.py).
    """
    from agents.authoring_loop import check_with_engine
    started = time.time()
    with open(xml_path, encoding="utf-8") as f:
        xml = f.read()
    if max_seeds:
        xml = cap_seeds(xml, max_seeds)
    if own_tests_only:
        client = _OwnTestsOnly(client, xml)
    plan = open(plan_path, encoding="utf-8").read() if plan_path and os.path.isfile(plan_path) else ""
    record = {"path": relative, "odd_plan": bool(_ODD_PLAN.search(plan))}
    try:
        engine = check_with_engine(xml, client, bank_root or None, say=lambda *a, **k: None)
    except Exception as error:  # noqa: BLE001 - one question's crash is recorded; the others go on
        record.update(level=3, failed=[f"the check crashed: {type(error).__name__}: {error}"], warnings=[])
    else:
        check = engine.check_result
        if check is not None and check.connection_error:
            record.update(level=-1, failed=[f"unchecked: {check.connection_error}"], warnings=[])
        elif check is not None and not check.passed:
            record.update(level=3, failed=list(check.messages), warnings=list(engine.warnings))
        elif engine.observation.problems:
            record.update(level=2, failed=list(engine.observation.problems), warnings=list(engine.warnings))
        else:
            record.update(level=1 if engine.warnings else 0, failed=[], warnings=list(engine.warnings))
    # A root not listed first: Moodle starts there, the STACK-API at the first node listed (agents/prt_root.py), so
    # the findings above are the API's reading of a tree Moodle reads otherwise. Named as the cause, first.
    from agents.prt_root import misplaced_roots
    misplaced = misplaced_roots(xml)
    if misplaced and record["level"] >= 0:
        record["failed"] = [
            f"{tree}: its root is node {root}, but node {first} is listed first: Moodle starts at {root}, the STACK-API "
            f"at {first}. List node {root} first (nothing else changes in Moodle)." for tree, root, first in misplaced
        ] + record["failed"]
        record["level"] = max(record["level"], 2)
    record["seconds"] = round(time.time() - started, 1)
    return record


_RUNTIME_ERROR = re.compile(r"errors at runtime")


def check_sorted(relative: str, xml_path: str, plan_path: str, client, bank_root: Optional[str] = None,
                 max_seeds: int = 0) -> dict:
    """
    check_one, with a grading finding that is only our house rule put at its own level (HOUSE_RULES). Kept apart
    from check_one, which writes 2 as it always has: the community banks' tools read its level from
    quality/results.jsonl (tools/build_community_bank.py, tools/community_duplicates.py).
    """
    record = check_one(relative, xml_path, plan_path, client, bank_root, own_tests_only=True, max_seeds=max_seeds)
    if record["level"] >= 0:
        from agents.unknown_functions import unknown_functions_in
        with open(xml_path, encoding="utf-8") as f:
            unknown = unknown_functions_in(f.read(), client)
        if unknown:   # first: the rest is most often what comes of it
            record.update(level=max(record["level"], 2), failed=unknown + record["failed"])
    if record["level"] == 2 and all(_HOUSE_RULE.search(m) for m in record["failed"]):
        record["level"] = HOUSE_RULES
    elif record["level"] == 2 and any(_RUNTIME_ERROR.search(m) for m in record["failed"]):
        record["level"] = 3   # it doesn't grade wrongly: on some variants it doesn't work at all
    return record


# --- speed (Michele, 2026-12-01: "can we make the skill way faster?") -----------------------------------------------
# Measured on HELM's chapter 12 (25 questions, local STACK-API, 20 CPUs): 99% of the time is STACK's /test runs; 4
# questions at once took 18.6 s a question, 16 at once 8.1 s (the engine's CPU at 85%); STACK's own check re-ran the
# 4 to 15 answers the build had just tried, on every variant (40% of the time on chapter 11).

_QTEST_BLOCK = re.compile(r"<qtest>.*?</qtest>\s*", re.S)


def with_own_tests(xml: str, own_xml: str) -> str:
    """`xml` with its test cases replaced by `own_xml`'s that say what they expect (those STACK can run)."""
    own = [t for t in _QTEST_BLOCK.findall(own_xml) if "<expected>" in t]
    return _QTEST_BLOCK.sub("", xml).replace("</question>", "".join(own) + "</question>", 1)


class _OwnTestsOnly:
    """
    A STACK-API client whose check_question runs the question's own test cases only. The build keeps the answers it
    tried as new test cases and runs them again in STACK's check, to be sure they hold as written in the question; an
    analysis keeps none, and what each answer got on every variant is already known from trying it. Every other call
    goes to the real client.
    """

    def __init__(self, client, own_xml: str):
        self._client, self._own = client, own_xml

    def __getattr__(self, name):
        return getattr(self._client, name)

    def check_question(self, xml: str):
        return self._client.check_question(with_own_tests(xml, self._own))


_SEED = re.compile(r"\s*<deployedseed>\s*\d+\s*</deployedseed>")


def cap_seeds(xml: str, most: int) -> str:
    """At most `most` variants: the first deployed seeds, or seeds 1..most for a randomised question with none."""
    seeds = _SEED.findall(xml)
    if seeds:
        for extra in seeds[most:]:
            xml = xml.replace(extra, "", 1)
        return xml
    variables = re.search(r"<questionvariables>(.*?)</questionvariables>", xml, re.S)
    if not variables or "rand" not in variables.group(1) or "</question>" not in xml:
        return xml
    added = "".join(f"<deployedseed>{seed}</deployedseed>" for seed in range(1, most + 1))
    return xml.replace("</question>", added + "</question>", 1)


# The analysis pipeline's settings (definitions/pipelines/analysis/pipeline.json, agents/pipelines.py's
# ANALYSIS_BLOCKS; Michele, 2026-12-01: the analysis as "a new pipeline in the set of pipelines"), with their defaults
# when its file can't be read.
PIPELINE = "analysis"
_SETTING_DEFAULTS = {"questions_at_once": 0, "variants": 0, "readers_at_once": 10}


def pipeline_settings() -> dict:
    """The analysis pipeline's settings, read fresh (an edit counts at the next step)."""
    from agents import pipelines
    try:
        return {**_SETTING_DEFAULTS, **pipelines.analysis_pipeline(PIPELINE).analysis_settings}
    except pipelines.PipelineProblem:
        return dict(_SETTING_DEFAULTS)


def default_workers(base_url: str = "") -> int:
    """
    Questions checked at once: the pipeline's `questions_at_once`, or up to 16 on a STACK-API on this computer
    (measured best, leaving the machine 4 CPUs); never more than 2 on anyone else's (Edinburgh's demo server is
    under-resourced on purpose; never flood a shared server).
    """
    if not base_url:
        from agents.stack_api_client import StackApiClient
        base_url = StackApiClient().base_url
    chosen = pipeline_settings()["questions_at_once"]
    if is_shared(base_url):
        return min(chosen or 2, 2)
    return chosen or max(2, min(16, (os.cpu_count() or 6) - 4))


def first_finding(record) -> str:
    """
    A record's first finding on one line. When it is a seed's bare header ("Seed 3: 1 test case(s) failed — ", the
    engine giving no message), the first failing tree's line is added: the header alone says nothing (2026-11-27).
    """
    findings = [m.replace("\n", " ") for m in (record["failed"] or record["warnings"] or [""])]
    first = findings[0]
    if _SAYS_NOTHING.search(first):
        tree = next((m.strip() for m in findings[1:] if ", PRT '" in m), "")
        first = first.rstrip() + " " + tree if tree else first
    return first


# The kinds of finding, in plain words, so the chat says "7 questions: the syntax hint is a right answer" once
# instead of 7 lines. Read from the community banks' 1,551 results (2026-11-30). First match wins.
KINDS = [
    (r"^There is no function", "it calls a function STACK doesn't have"),
    # Named before the model answer, which gets no marks only because nothing runs (the planted course, 2026-12-29).
    (r"errors at runtime", "the question stops with an error"),
    (r"Render failed|did not run the test|upgrade/validation error|the check crashed", "doesn't run in STACK"),
    (r"model answers don't get full marks", "the model answer doesn't get full marks"),
    (r"test case\(s\) failed|engine failed this case", "its own test cases fail"),
    (r"syntax hint .* is itself a correct answer", "the syntax hint is itself a right answer"),
    (r"accepts a letter in its cells", "a matrix cell takes a letter (house rule)"),
    (r"times \w+ gets full marks", "an answer times a stray letter gets full marks"),
    (r"its root is node", "a tree's first node isn't its root"),
    (r"no test case reaches", "a route giving marks that no test reaches"),
    (r"Let the engine write the term|inside the braces|sign written twice|coefficient \S+ or|bare negative",
     "a sign or coefficient printed clumsily"),
    (r"maths delimiter", "a maths delimiter left open"),
    (r"Two numbers next to each other|two values side by side", "two numbers side by side, read as one"),
    (r"equals another answer the tree names", "two answers the tree tells apart are the same on some variant"),
    (r"^unchecked:", "not checked (STACK didn't answer)"),
]


def kind_of(message: str) -> str:
    for pattern, label in KINDS:
        if re.search(pattern, message):
            return label
    # In its own words, as far as they say what it is: "Other: ... write the product in one i" was a title (Michele, 2026-12-31).
    said = re.sub(r"\s+", " ", message).strip()
    first = re.split(r"(?<=[^\d]): |\. |; ", said, maxsplit=1)[0]
    said = first if 15 <= len(first) else said
    return textwrap.shorten(said, 90, placeholder="…") if len(said) > 90 else said.rstrip(".")


def kinds_of(record) -> list:
    """The kinds a record shows, its failures first; detail lines (indented) are part of the line above."""
    seen = []
    for message in record.get("failed", []) + record.get("warnings", []):
        if message[:1].isspace() or not message.strip():
            continue
        label = kind_of(message)
        if label not in seen:
            seen.append(label)
    return seen


# --- a run: its folder and files -------------------------------------------------------------------------------

def _run_dir(run: str, home: Optional[str] = None) -> str:
    folder = os.path.join(home or analyze_home(), run)
    if not run or not os.path.isfile(os.path.join(folder, "run.json")):
        raise AnalyzeError(f"There is no analysis called '{run}'. `runs` lists them.")
    return folder


def _load(run: str, home: Optional[str] = None) -> tuple:
    folder = _run_dir(run, home)
    return folder, read_json(os.path.join(folder, "run.json"))


def _jsonl(path: str) -> list:
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        # A last line with no end is still being written by another part of the run: read the next time.
        return [json.loads(line) for line in f if line.strip() and line.endswith("\n")]


def _append(path: str, row: dict) -> None:
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _results(folder: str) -> dict:
    """path -> its latest check record; "STACK didn't answer" never hides what an earlier check found (Michele's run, 2026-12-31)."""
    found = {}
    for r in _jsonl(os.path.join(folder, "results.jsonl")):
        if r["level"] != -1 or r["path"] not in found:
            found[r["path"]] = r
    return found


def _given_questions(given: list, run_dir: str) -> list:
    """Questions handed over as they are, [(path, XML, its file in the bank)], such as those on a draft (agents/improve.py)."""
    found = []
    for path, xml, _file in given:
        target = os.path.join(run_dir, "source", *path.split("/")) + ".xml"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(xml)
        found.append((path, target, ""))
    return found


def start(bank: str = "", path: str = "", only: Optional[list] = None, limit: int = 0, max_seeds: int = 0,
          home: Optional[str] = None, given: Optional[list] = None) -> str:
    """Choose the questions and open a run. Returns what was chosen and the run's name."""
    source = resolve_source(bank, path)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    # A name no other run has (two started in the same second get -2, -3...): a failed start removes its own
    # folder, and must never remove another run's.
    run, number = f"{_slug(source['name']).lower()}-{stamp}", 1
    while os.path.exists(os.path.join(home or analyze_home(), run)):
        number += 1
        run = f"{_slug(source['name']).lower()}-{stamp}-{number}"
    folder = os.path.join(home or analyze_home(), run)
    os.makedirs(folder)
    questions = _given_questions(given, folder) if given else select_questions(source, folder, only, limit)
    if not questions:
        shutil.rmtree(folder, ignore_errors=True)
        narrowed = f" matching {', '.join(only)}" if only else ""
        raise AnalyzeError(f"No STACK question found in {source['name']}{narrowed}.")
    # The variants checked: as asked, else the analysis pipeline's setting (0: all).
    max_seeds = int(max_seeds or 0) or pipeline_settings()["variants"]
    info = {**source, "run": run, "only": only or [], "limit": limit, "max_seeds": max(0, max_seeds),
            "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "questions": [{"path": p, "xml": x, "plan": d} for p, x, d in questions]}
    for question, (_, _, file) in zip(info["questions"], given or []):
        question["file"] = file
    mark_descriptions(source, info["questions"])
    write_json(os.path.join(folder, "run.json"), info)
    folders = Counter(q[0].rsplit("/", 1)[0] if "/" in q[0] else "(top)" for q in questions)
    where = ", ".join(f"{name} ({n})" for name, n in folders.most_common(5))
    more = f", and {len(folders) - 5} more folders" if len(folders) > 5 else ""
    described = sum(1 for q in info["questions"] if q["described"])
    return (f"Run `{run}`: {len(questions)} STACK questions from {source['name']} ({source['layout']} layout): "
            f"{where}{more}. {described} have a description file, {len(questions) - described} don't."
            f"\nNext: `check` until it says done (about {_minutes(len(questions) * SECONDS_A_QUESTION)} on a local "
            f"STACK-API).")


# The check's time a question on a local STACK-API, 16 at once without re-running the tried answers: measured
# 2026-12-01 on HELM (see "speed" above); `check` then says what it measures as it goes.
SECONDS_A_QUESTION = 5


def runs(home: Optional[str] = None) -> str:
    """The runs kept, newest first, with where each stands."""
    root = home or analyze_home()
    if not os.path.isdir(root):
        return "No analysis yet."
    lines = []
    for name in sorted(os.listdir(root), reverse=True):
        if os.path.isfile(os.path.join(root, name, "run.json")):
            lines.append(f"- `{name}`: {where_it_stands(name, root)}")
    return "\n".join(lines) or "No analysis yet."


def where_it_stands(run: str, home: Optional[str] = None) -> str:
    folder, info = _load(run, home)
    total, checked = len(info["questions"]), len(_results(folder))
    reviewed = len(_jsonl(os.path.join(folder, "review.jsonl")))
    decided = len(_jsonl(os.path.join(folder, "decisions.jsonl")))
    return (f"{info['name']}, {total} questions: {checked} checked, {reviewed} read by the model, "
            f"{decided} decisions on fixes.")


def _minutes(seconds: float) -> str:
    return "under a minute" if seconds < 60 else f"{round(seconds / 60)} min"


# --- stage 2: the checks, a few questions a call -----------------------------------------------------------------

def check_next(run: str, client, count: int = 12, workers: int = 4, home: Optional[str] = None) -> str:
    """
    Check the next `count` questions not checked in this run, and say in one short block where it stands: how many
    checked, the real problems so far, and each kind of finding seen for the first time (with an example).
    """
    folder, info = _load(run, home)
    results_path = os.path.join(folder, "results.jsonl")
    before = _results(folder)
    known_kinds = {k for r in before.values() for k in kinds_of(r)}
    todo = [q for q in info["questions"] if q["path"] not in before][:max(1, count)]
    total = len(info["questions"])
    if not todo:
        return f"Done: all {total} checked. " + _tally(before.values())
    lock, new = threading.Lock(), []

    def one(q):
        record = check_sorted(q["path"], q["xml"], q["plan"], client, info.get("version_root") or None,
                              info.get("max_seeds") or 0)
        with lock:
            _append(results_path, record)
            new.append(record)

    started = time.time()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(one, todo))
    spent = time.time() - started
    after = _results(folder)
    lines = [f"{len(after)}/{total} checked. " + _tally(after.values())]
    for record in sorted(new, key=lambda r: r["path"]):
        for label in kinds_of(record):
            if label not in known_kinds:
                known_kinds.add(label)
                lines.append(f"new: {label} (`{record['path']}`)")
    left = total - len(after)
    if left:
        lines.append(f"About {_minutes(spent / len(todo) * left)} left.")
    else:
        lines.append("Done. Next: `bank_view`, then the model's reading if the person wants it.")
    return "\n".join(lines)


# The random variants every question is tried on; the others are tried only when the person asks (Michele, 2026-12-31: "ten
# are a lot. I would do 1 or 2, say what we risk missing, and let the user do the variants too"). Two: with one, a question
# whose marking holds for one set of numbers only would pass. On a shared server all 30 of 28 questions took 41 minutes, and
# found one thing more, on the fifth.
FIRST_LOOK = 2

now_checking: dict = {}   # run -> {a question on STACK at this moment: how much of it is done, 0 to 1}, for the page


def left_to_try(info: dict, results: dict) -> list:
    """The questions that passed on a few variants, whose others were not tried ("some_variants": runs of 2026-12-31, which went on to ten)."""
    def left(r: dict) -> bool:
        return bool(r) and r["level"] < 2 and bool(r.get("first_look") or r.get("some_variants"))
    return [q for q in info["questions"] if left(results.get(q["path"], {}))]


def _one_more(path: str, first_look: int) -> bool:
    """Whether the question has one variant more than the first look tries, or fewer: tried too, sooner than asked about (T24, 2026-12-31: "only 2 of its 3")."""
    with open(path, encoding="utf-8", errors="replace") as f:
        return 0 < f.read().count("<deployedseed>") <= first_look + 1


LOST_IN_A_ROW = 2             # questions STACK didn't answer on, one after the other: it is the server


def is_shared(base_url: str) -> bool:
    from urllib.parse import urlparse
    return (urlparse(base_url).hostname or "") not in ("", "localhost", "127.0.0.1", "::1")


def work(run: str, client, workers: int = 0, home: Optional[str] = None, stopped=lambda: False,
         first_look: int = 0) -> None:
    """
    Check every question of the run not checked yet, `workers` at once, until none is left: the background worker's
    job (`check` starts it), so the engine never waits for the chat. A record is written as each question ends.
    `stopped()`: asked before each question and each variant; true, no other is checked, and a question cut short is left
    for the next time. `first_look`: on that many variants at most, the shortest questions first; called again without it,
    the ones that passed are tried on all their variants, the quickest first. When STACK doesn't answer, what was known of a question stays, and after LOST_IN_A_ROW it says so and ends.
    """
    folder, info = _load(run, home)
    results_path = os.path.join(folder, "results.jsonl")
    done = _results(folder)
    todo = [q for q in info["questions"] if q["path"] not in done]
    if first_look:
        todo.sort(key=lambda q: os.path.getsize(q["xml"]))
    else:
        todo += sorted(left_to_try(info, done), key=lambda q: done[q["path"]].get("seconds") or 0)
    lost = {"row": 0}
    lock, busy = threading.Lock(), now_checking.setdefault(run, {})

    def one(q):
        if stopped() or lost["row"] >= LOST_IN_A_ROW:
            return
        most = info.get("max_seeds") or 0
        from agents.stack_api_client import Following, following

        def tried(done, of):
            # Each variant is asked twice: the answers tried, then the question's own tests. The share never goes back.
            half = 0.5 if passes["ended"] else 0.0
            if done >= of:
                passes["ended"] += 1
            with lock:
                busy[q["path"]] = max(busy.get(q["path"], 0.0), min(0.95, half + 0.5 * done / of))
        passes, watcher = {"ended": 0}, Following(tried, stopped)
        with lock:
            busy[q["path"]] = 0.0
        token = following.set(watcher)
        try:
            variants = min(most or first_look, first_look) if first_look else most
            if first_look and not most and _one_more(q["xml"], first_look):
                variants = 0
            record = check_sorted(q["path"], q["xml"], q["plan"], client, info.get("version_root") or None, variants)
            if first_look and variants != most and record["level"] != -1:
                with open(q["xml"], encoding="utf-8") as f:
                    xml = f.read()
                if cap_seeds(xml, first_look) != xml:
                    record["first_look"] = True
            elif q["path"] in done:
                record["all_variants"] = True
            if not watcher.cut and not watcher.lost:
                with open(q["xml"], encoding="utf-8") as f:
                    checked_marks.from_analysis(f.read(), record, variants)   # the tick in the bank's list
            record["asked"] = len(watcher.asked)   # how much of its time was STACK's: the rest was known already
        finally:
            following.reset(token)
            with lock:
                busy.pop(q["path"], None)
        if watcher.cut:
            return   # stopped half way: it isn't a result
        from agents.stack_api_client import NO_ANSWER_IN_TIME
        # A question that never ends its tests is the question's own fault, where nothing else was known of it.
        unanswered = record["level"] == -1 or bool(watcher.lost) and (q["path"] in done or NO_ANSWER_IN_TIME not in watcher.lost)
        with lock:
            lost["row"] = lost["row"] + 1 if unanswered else 0
            if unanswered:
                if q["path"] in done:
                    return   # what the first look found holds
                record.update(level=-1, failed=record["failed"] if record["level"] == -1 else [f"unchecked: {watcher.lost}"], warnings=[])
            _append(results_path, record)

    with ThreadPoolExecutor(max_workers=max(1, workers or default_workers(getattr(client, "base_url", "")))) as pool:
        list(pool.map(one, todo))
    if lost["row"] >= LOST_IN_A_ROW and not first_look and not stopped():
        raise AnalyzeError("STACK's server stopped answering. What was found so far holds; the other variants can be tried later.")


def _worker_file(folder: str) -> str:
    return os.path.join(folder, "worker.json")


def _worker_alive(folder: str) -> bool:
    # In the app the worker is a thread of the server (agents/analysis_run.py).
    from agents import analysis_run
    if analysis_run.alive(os.path.basename(os.path.normpath(folder))):
        return True
    if not os.path.isfile(_worker_file(folder)):
        return False
    pid = read_json(_worker_file(folder)).get("pid", 0)
    from agents.question_bank import _process_alive
    return bool(pid) and _process_alive(pid)


def _spawn_worker(run: str, home: Optional[str], workers: int, every: bool = False) -> int:
    """`work` in a process of its own, detached from this one: it goes on between the chat's calls. Its pid."""
    import subprocess
    import sys
    folder = _run_dir(run, home)
    env = dict(os.environ)
    if home:
        env[HOME_ENV] = home
    flags = 0
    if os.name == "nt":
        # Never DETACHED_PROCESS: it cancels CREATE_NO_WINDOW, and each command the worker runs opens a terminal.
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    with open(os.path.join(folder, "worker.log"), "a", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-m", "agents.bank_analysis", "work", "--run", run,
                                    "--workers", str(workers), *(["--every"] if every else [])], cwd=PROJECT_ROOT, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=log, creationflags=flags, start_new_session=os.name != "nt")
    return process.pid


def check(run: str, wait: int = 60, workers: int = 0, home: Optional[str] = None, spawn=None, every: bool = False) -> str:
    """
    The check, in the background: starts the worker if none is running (`workers` at once, default_workers()), then
    waits up to `wait` seconds for a dozen more questions, and says what is new since the last call: how many checked,
    the real problems so far, each kind of finding seen for the first time, and the time left. As in the app, on
    FIRST_LOOK random variants of each question; `every`: then the others too, of the questions that passed (all of them at
    once kept a bank of 28 waiting 47 minutes on a shared STACK; Michele, 2026-12-31).
    """
    folder, info = _load(run, home)
    start_count = _done(folder, info, every)
    if start_count < len(info["questions"]) and not _worker_alive(folder):
        workers = workers or default_workers()
        pid = (spawn or _spawn_worker)(run, home, workers, every)
        write_json(_worker_file(folder), {"pid": pid, "workers": workers, "started": time.time(), "checked_then": start_count, "every": every})
    deadline = time.time() + max(0, wait)
    while time.time() < deadline:
        checked = _done(folder, info, every)
        if checked >= len(info["questions"]) or checked - start_count >= 12 or not _worker_alive(folder):
            break
        time.sleep(2)
    return _news(folder, info, every)


def _done(folder: str, info: dict, every: bool) -> int:
    """The questions with nothing left to try: on the first variants, or on `every` one."""
    results = _results(folder)
    return len(results) - (len(left_to_try(info, results)) if every else 0)


def _news(folder: str, info: dict, every: bool = False) -> str:
    """What the check found since the last time this was said (reported.json keeps where that was)."""
    reported_path = os.path.join(folder, "reported.json")
    reported = {"count": 0, "kinds": []}
    if os.path.isfile(reported_path):
        reported = read_json(reported_path)
    rows = _jsonl(os.path.join(folder, "results.jsonl"))
    results = {r["path"]: r for r in rows}
    total, known, names = len(info["questions"]), set(reported["kinds"]), short_names(info)
    done = _done(folder, info, every)
    lines = [f"{done}/{total} checked{' on every variant' if every else ''}. " + _tally(results.values())]
    for record in rows[reported["count"]:]:
        for label in kinds_of(record):
            if label not in known:
                known.add(label)
                lines.append(f"new: {label} (`{names.get(record['path'], record['path'])}`)")
    left = total - done
    if left:
        if os.path.isfile(_worker_file(folder)):
            worker = read_json(_worker_file(folder))
            done_since = done - worker.get("checked_then", 0)
            if done_since > 0:
                each = (time.time() - worker["started"]) / done_since
                lines.append(f"About {_minutes(each * left)} left ({worker.get('workers')} at once).")
            if not _worker_alive(folder):
                lines.append("The check stopped before the end (see worker.log in the run's folder); `check` starts "
                             "it again where it stopped.")
    else:
        others = len(left_to_try(info, results))
        if others:
            lines.append(f"{others} of them have more random variants than the {FIRST_LOOK} tried: a fault that shows only with certain numbers "
                         "(a division by zero, two options alike) can still be there. `check` with `every` tries them all, if the person wants it.")
        lines.append("Done. Next: `bank_view`, then the model's reading if the person wants it.")
    write_json(reported_path, {"count": len(rows), "kinds": sorted(known)})
    return "\n".join(lines)


def stop(run: str, home: Optional[str] = None) -> str:
    """Stop the background check (`check` starts it again where it stopped)."""
    folder, _ = _load(run, home)
    if not _worker_alive(folder):
        return "No check is running for this run."
    import signal
    with open(_worker_file(folder), encoding="utf-8") as f:
        os.kill(json.load(f)["pid"], signal.SIGTERM)
    return "Stopped. `check` starts it again where it stopped."


def _tally(records) -> str:
    records = list(records)
    counts = Counter(r["level"] for r in records)
    unchecked = counts.get(-1, 0)
    said = (f"Real problems: {counts.get(3, 0) + counts.get(2, 0)} (fail STACK's checks {counts.get(3, 0)}, "
            f"grading {counts.get(2, 0)}); warnings only {counts.get(1, 0)}; house rule only "
            f"{counts.get(HOUSE_RULES, 0)}; clean {counts.get(0, 0)}.")
    return said + (f" {unchecked} not checked: STACK didn't answer." if unchecked else "")


# --- stage 3: what only the whole set shows ---------------------------------------------------------------------

def _plain(content) -> str:
    text = getattr(content, "content", "") if content is not None else ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(text or ""))).strip()


def _fingerprint(model) -> str:
    """A question's text and variables with numbers and spaces taken out: two questions alike but for numbers."""
    text = _plain(model.question_text) + "|" + (model.question_variables.content if model.question_variables else "")
    return re.sub(r"[\d\s.,]+", "", text.lower())


def _option(model, tag: str) -> str:
    return next((o.content.strip() for o in model.options if o.tag == tag), "")


def bank_view(run: str, home: Optional[str] = None) -> str:
    """What only the whole set shows, from the questions' XML alone. Code only, no engine."""
    from agents.question_model import parse_question_xml
    folder, info = _load(run, home)
    no_draw, no_solution, silent, unread = [], [], [], []
    groups, penalties, decimals, inputs = {}, Counter(), Counter(), Counter()
    for q in info["questions"]:
        try:
            with open(q["xml"], encoding="utf-8") as f:
                model = parse_question_xml(f.read())
        except (OSError, ValueError):
            unread.append(q["path"])
            continue
        variables = model.question_variables.content if model.question_variables else ""
        if "rand" not in variables:
            no_draw.append(q["path"])
        if not _plain(model.general_feedback):
            no_solution.append(q["path"])
        # A tree whose every branch is silent: the student only ever sees a mark.
        if any(prt.nodes and not any(_plain(b.feedback) for n in prt.nodes for b in (n.true_branch, n.false_branch))
               for prt in model.prts):
            silent.append(q["path"])
        groups.setdefault(_fingerprint(model), []).append(q["path"])
        penalties[_option(model, "penalty") or "(default)"] += 1
        decimals[_option(model, "decimals") or "."] += 1
        for item in model.inputs:
            inputs[item.type or "?"] += 1
    total = len(info["questions"])
    twins = [paths for paths in groups.values() if len(paths) > 1]
    lines = [f"The whole set ({total} questions):"]
    names = short_names(info)

    def listed(label, paths, note=""):
        if paths:
            shown = ", ".join(f"`{names.get(p, p)}`" for p in paths[:3]) + \
                (f" and {len(paths) - 3} more" if len(paths) > 3 else "")
            lines.append(f"- {label}: {len(paths)}{note}, e.g. {shown}.")

    if twins:
        lines.append(f"- near-duplicates (the same but for numbers): {len(twins)} groups, e.g. "
                     + "; ".join(" = ".join(f"`{names.get(p, p)}`" for p in group[:3]) for group in twins[:2]) + ".")
    listed("never randomised (no rand in the variables)", no_draw)
    listed("no worked solution (general feedback empty)", no_solution)
    listed("a tree that never says anything but the mark", silent)
    if len(penalties) > 1:
        lines.append("- penalty differs: " + ", ".join(f"{v} ({n})" for v, n in penalties.most_common()) + ".")
    if len(decimals) > 1:
        lines.append("- decimal separator differs: " + ", ".join(f"'{v}' ({n})" for v, n in decimals.most_common()) + ".")
    lines.append("- answer boxes: " + ", ".join(f"{t} {n}" for t, n in inputs.most_common()) + ".")
    listed("couldn't be read", unread)
    text = "\n".join(lines)
    with open(os.path.join(folder, "bank_view.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    return text


# --- stage 4: the model's reading, its answers graded before they are believed ---------------------------------

def _as_model_reads(xml: str) -> str:
    """The question as a reviewer reads it: STACKER's fields view with its defaults, else its XML."""
    from agents.plan_library import fit_question
    try:
        from agents.examples_catalog import _fields_view
        from agents.question_fields_bridge import render_fields_view
        from agents.question_model import parse_question_xml
        text = _fields_view(parse_question_xml(xml if "<quiz" in xml else f"<quiz>{xml}</quiz>"), render_fields_view)
    except Exception:  # noqa: BLE001 - the fields view refuses a few: those are shown as their XML
        text = xml
    return fit_question(text)


DESCRIBE_CHOICES = ("none", "missing", "all")
# What the reviewers are told when descriptions are wanted, before the describer's own words.
_DESCRIBE_HEAD = ("\n\nDESCRIPTIONS. A block marked `DESCRIBE: yes`: after its `=== Annnn` line, first the eight "
                  "sections below, then the lines above.\n\n")


# Subagents reading at once: Claude Code runs up to about 10 well (its cap is 20); a batch never holds more than 20.
READERS_AT_ONCE = 10


def review_batches(run: str, size: int = 0, describe: str = "none", home: Optional[str] = None) -> str:
    """
    Write the rubric and the questions not read yet, in batches, for the person's subagents: each reads
    `instructions.md` and its `batch_NN.md`, and writes `reply_NN.md` beside it. `describe`: "missing" or "all" has
    the same reading write a description for the questions without one, or for every question (marked
    `DESCRIBE: yes` in its block); "none", none.
    """
    from agents.question_description import DESCRIBE
    if describe not in DESCRIBE_CHOICES:
        raise AnalyzeError(f"`describe` is one of: {', '.join(DESCRIBE_CHOICES)}.")
    folder, info = _load(run, home)
    out = os.path.join(folder, "review")
    os.makedirs(out, exist_ok=True)
    rubric = agent_words(REVIEWER_AGENT)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(rubric + (_DESCRIBE_HEAD + DESCRIBE if describe != "none" else ""))
    done = {r["path"] for r in _jsonl(os.path.join(folder, "review.jsonl"))}
    wanted = [q for q in info["questions"] if q["path"] not in done]
    # Group by group (Michele, 2026-12-01: for each group its reviewer, then the analysis reviewer on its questions):
    # each question once, in its first group's order, with that group's goal in front of the reviewer.
    first_group, rank = {}, {}
    for group in run_groups(folder):
        for place, path in enumerate(group.get("paths", [])):
            if path not in first_group:
                first_group[path], rank[path] = group, (len(first_group), place)
    wanted.sort(key=lambda q: rank.get(q["path"], (len(first_group), 0)))
    to_describe = sorted(q["path"] for q in wanted
                         if describe == "all" or (describe == "missing" and not q.get("described")))
    info["describe"] = describe
    write_json(os.path.join(folder, "run.json"), info)
    write_json(os.path.join(out, "describe.json"), to_describe)
    keys = {f"A{n:04d}": q["path"] for n, q in enumerate(wanted, 1)}
    # No size given: split so up to READERS_AT_ONCE subagents read at once (8 questions: 8 batches of 1, not one
    # subagent alone; Michele, 2026-12-01: "cant this be parallelized?"). Same tokens, the rubric once a batch more.
    size = size or min(20, max(1, -(-len(keys) // (pipeline_settings()["readers_at_once"] or READERS_AT_ONCE))))
    write_json(os.path.join(out, "keys.json"), keys)
    by_path = {q["path"]: q for q in wanted}
    items, batches = list(keys.items()), []
    for number, first in enumerate(range(0, len(items), size), 1):
        name = os.path.join(out, f"batch_{number:02d}.md")
        blocks = []
        for key, path in items[first:first + size]:
            with open(by_path[path]["xml"], encoding="utf-8", errors="replace") as f:
                mark = "DESCRIBE: yes\n" if path in to_describe else ""
                group = first_group.get(path)
                place = (f"IN GROUP: {group['id']} {group.get('title', '')}: {group.get('goal', '')}\n"
                         if group else "")
                blocks.append(f"=== {key}\n{mark}{place}THE QUESTION ({path}):\n{_as_model_reads(f.read())}")
        with open(name, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(blocks) + "\n")
        batches.append(name)
    if not batches:
        return "Every question has been read already. Next: `review_apply` if replies are waiting, else `summary`."
    return (f"{len(items)} questions in {len(batches)} batches of up to {size}, in {out}"
            + (f"; {len(to_describe)} to describe" if to_describe else "") + ".\n"
            f"Rubric: {os.path.join(out, 'instructions.md')}\n"
            + "\n".join(f"- {b} -> {reply_of(b)}" for b in batches))


def reply_of(batch: str) -> str:
    """A batch file's reply beside it: batch_03.md -> reply_03.md, the file's name only (a folder named "..batch_.."
    stays as it is: found by the sequence review's builder, 2026-12-01)."""
    folder, name = os.path.split(batch)
    return os.path.join(folder, name.replace("batch_", "reply_", 1))


_BLOCK = re.compile(r"^=== (A\d+)[ \t]*$", re.M)
_LINE = re.compile(r"^(QUALITY|PROBLEMS|TRY|TEACHING|UNDERSTANDING)\s*\|(.*)$", re.M)


def read_reply(text: str) -> dict:
    """One question's reply as data, or ValueError saying what to fix (the reviewer is asked again)."""
    found = {"quality": None, "reason": "", "problems": [], "tries": [], "teaching": [], "understanding": None}
    unread = 0   # TRY lines that don't read: a question isn't asked again for one of them
    for tag, rest in _LINE.findall(text or ""):
        cells = [c.strip() for c in rest.split("|")]
        if tag == "QUALITY":
            if not cells or not cells[0].isdigit() or not 1 <= int(cells[0]) <= 5:
                raise ValueError("QUALITY's score must be 1 to 5")
            found["quality"], found["reason"] = int(cells[0]), (cells[1] if len(cells) > 1 else "")
        elif tag == "PROBLEMS":
            said = "|".join(cells).strip()
            found["problems"] = [] if said.lower().rstrip(".") in ("", "none") else \
                [p.strip() for p in said.split(";") if p.strip()]
        elif tag == "TRY":
            verdict = re.match(r"(right|wrong)\b(?!.*\b(?:right|wrong)\b)", cells[1].lower()) if len(cells) > 1 else None
            answers = [tuple(p.strip() for p in part.split("=", 1)) for part in cells[0].split(";") if part.strip()]
            boxes = [pair[0] for pair in answers]
            if not verdict or any(len(pair) < 2 for pair in answers) or len(set(boxes)) < len(boxes):
                unread += 1
                continue
            found["tries"].append({"answers": answers, "expected": verdict.group(1),
                                   "why": cells[2] if len(cells) > 2 else ""})
        elif tag == "TEACHING":
            if len(cells) < 2:
                raise ValueError("a TEACHING line is `TEACHING | \"<quote>\" | <suggestion> | <rule>`")
            found["teaching"].append({"quote": cells[0].strip('"'), "suggestion": cells[1],
                                      "rule": cells[2] if len(cells) > 2 else ""})
        elif tag == "UNDERSTANDING":
            verdict = (cells[0] if cells else "").lower()
            if verdict not in ("yes", "partly", "no"):
                raise ValueError("UNDERSTANDING starts with yes, partly or no")
            found["understanding"] = {"verdict": verdict, "text": cells[1] if len(cells) > 1 else ""}
    if unread and not found["tries"]:
        raise ValueError("a TRY line is `TRY | ans1=<answer>; ans2=<answer> | right or wrong | why`, each box once, the "
                         "third part the one word right or wrong")
    if found["quality"] is None:
        raise ValueError("the line `QUALITY | <1 to 5> | <a short reason>` is missing")
    if found["understanding"] is None:
        raise ValueError("the line `UNDERSTANDING | yes, partly or no | ...` is missing")
    return found


def _without_result(answer: str, key: str) -> str:
    """
    A reviewer's try with its own result written after it ("a+(n-1)*d=ta1") is the answer before the sign: typed whole
    it is an equation, which the box rightly doesn't take, and it was reported as a right answer marked wrong
    (2026-12-04, seen 2026-12-29). A question whose key is an equation keeps it whole.
    """
    sign = r"(?<![<>:=#])=(?!=)"
    return answer if re.search(sign, str(key)) else re.split(sign, str(answer), maxsplit=1)[0].strip() or answer


def _names_in(text: str) -> set:
    return set(re.findall(r"[A-Za-z_]\w*", str(text)))


# The variants a reviewer's answer is tried on: enough to tell "always" from "by chance", and a question with 80 of
# them doesn't hold up the others (2026-12-29).
TRIED_ON = 6
_reading_file = threading.Lock()   # review.jsonl, written by several readers' replies side by side


def _with_the_shown(xml: str, tries: list) -> list:
    """
    The tries, and the expression itself where the question asks to change its form: "Expand (x+2)^2" took (x+2)^2 with full
    marks, the reader called that right, and a head of department read "nothing to fix" (T05, 2026-12-30). STACK says, not the reader.
    """
    from agents.qtest_observation import shown_expression
    try:
        box, shown = shown_expression(xml)
    except Exception:  # noqa: BLE001 - one more try, never what stops a reading
        return tries
    return tries + [{"answers": [(box, shown)], "expected": "wrong", "why": "the expression as the question gives it, not changed"}] if box else tries


def try_answers(xml: str, tries: list, client) -> list:
    """
    Grade each proposed answer on every variant the check uses, the other boxes at their model answers. Each try
    comes back with `outcome` (what the engine did) and `finding` ("" when it behaves as it should):
    - "a right answer is marked wrong": expected right, short of full marks on some variant;
    - "a right answer is refused as invalid": expected right, the box refuses it;
    - "a wrong answer gets full marks": expected wrong, full marks from every tree that reads it on every variant;
    - "a usual mistake is right on some variants": the same on a few of them, where the draw makes the mistake right;
    - "a wrong answer gets no feedback": expected wrong, marked down, and the branch it ends on says nothing.
    Answers are written in the question's own variable names (ans1=2*ta1), so they hold on every variant. A plain
    number in a question that draws its numbers holds on one variant at most: right on a few by chance, it was
    reported as a wrong answer with full marks (two of three findings, first run on the page, 2026-12-29), so
    that is not reported from one.
    """
    from agents.qtest_observation import (Attempt, _FIRST_CASE, _as_written, _observation_xml, _outcome, _reads,
                                          attempts)
    from agents.prt_qtest_format import display_variables
    from agents.question_model import parse_question_xml
    from agents.stack_api_client import _as_dict
    if not tries:
        return []
    model = parse_question_xml(xml)
    base = attempts(xml)
    model_answers = dict(base[0].inputs) if base and base[0].kind == "model" else {}
    # The model answers alone go first, as a control: where they fall short too, a try says nothing about the
    # try (a tree that fails everything on some draw), so nothing is reported from it.
    tried = [Attempt("the model answers", list(model_answers.items()), "model")]
    tries = [dict(item, answers=[(n, _without_result(v, model_answers.get(n, ""))) for n, v in item["answers"]])
             for item in tries]
    for item in tries:
        given = dict(item["answers"])
        tried.append(Attempt(item.get("why") or "a reviewer's answer",
                             [(n, given.get(n, v)) for n, v in model_answers.items()]
                             + [(n, v) for n, v in given.items() if n not in model_answers], "author"))
    variables = model.question_variables.content if model.question_variables else ""
    drawn = set(re.findall(r"([A-Za-z_]\w*)\s*:", variables))
    reply, error = client.test(_observation_xml(xml, tried, [p.name for p in model.prts],
                                                display_variables(variables), _as_written(model)))
    if error is not None or not reply:
        return [dict(item, outcome="not graded: STACK didn't answer", finding="") for item in tries]
    seeds = _as_dict(reply.get("results", {}))

    def outcomes_of(number):
        return [_outcome(case) for case in (
            _as_dict((s or {}).get("outcomes", {})).get(str(number)) for s in seeds.values()) if case]

    # An answer note -> (the feedback its branch shows, the PRT, what the node compares): the feedback a wrong
    # answer meets is read along its whole route, on the nodes that look at the boxes it changed.
    branch_of = {}
    for prt in model.prts:
        for node in prt.nodes:
            for branch in (node.true_branch, node.false_branch):
                if branch.answer_note.strip():
                    branch_of[branch.answer_note.strip()] = (_plain(branch.feedback), prt.name, node.sans)
    control = outcomes_of(_FIRST_CASE)
    graded = []
    for number, item in enumerate(tries, start=_FIRST_CASE + 1):
        names = [n for n, _ in item["answers"]]
        readers = [p.name for p in model.prts if any(_reads(p.feedback_variables, n) or
                                                      any(_reads(node.sans, n) for node in p.nodes) for n in names)]
        per_seed = outcomes_of(number)
        if not per_seed:
            graded.append(dict(item, outcome="not graded", finding=""))
            continue
        if any((prts.get(p) or (None,))[0] != 1.0 for _, prts in control for p in readers):
            graded.append(dict(item, outcome="not graded: the model answers themselves fall short here", finding=""))
            continue
        invalid = any(status.lower() == "invalid" for entered, _ in per_seed
                      for name, _, status, _ in entered if name in names)
        scores = [[(prts.get(p) or (None,))[0] for p in readers] for _, prts in per_seed]
        full_somewhere = any(s and all(x == 1.0 for x in s) for s in scores)
        short_somewhere = any(any(x is None or x < 1.0 for x in s) for s in scores)
        notes = {(prts.get(p) or (None, None, ""))[2] for _, prts in per_seed for p in readers}
        route = {note for _, prts in per_seed for p in readers for note in ((prts.get(p) or (0, 0, "", ()))[3])}
        looked_at = [branch_of[n] for n in route if n in branch_of and any(_reads(branch_of[n][2], name)
                                                                           for name in names)]
        if any(re.fullmatch(r"_\w*tmp|.*CT:\{#.*", str(v).strip()) for entered, _ in per_seed for n, v, _, _ in entered if n in names):
            # STACK's own working text in place of the answer: what was written didn't come out, so nothing was
            # tried. It was reported as "a right answer is refused" (three of fifteen, 2026-12-29).
            graded.append(dict(item, outcome="not graded: the answer didn't work out to a value", finding=""))
            continue
        typed = ", ".join(f"{name} typed as {value}" for name, value, _, _ in per_seed[0][0] if name in names)
        outcome = typed + ": " + ("refused as invalid" if invalid else
                   f"full marks on all {len(per_seed)} variants" if not short_somewhere else
                   f"short of full marks on {sum(1 for s in scores if any(x is None or x < 1.0 for x in s))} "
                   f"of {len(per_seed)} variants, ending at {', '.join(sorted(n for n in notes if n)) or 'no note'}")
        finding = ""
        # A plain number in a question that draws its own: where it is right, or not, is chance (see above).
        by_chance = len(per_seed) > 1 and "rand" in variables and not any(_names_in(v) & drawn for _, v in item["answers"])
        # The variables are put in as they are drawn, so a coefficient drawn as 1 or 0 is typed `1*x`, as no student
        # writes it: a right answer that falls short only there says nothing (7-5 of the planted course, 2026-12-29).
        ours = full_somewhere and all(
            any(_UNTIDY.search(str(v)) for n, v, _, _ in entered if n in names)
            for (entered, _), s in zip(per_seed, scores) if any(x is None or x < 1.0 for x in s))
        if item["expected"] == "right" and not ours:
            finding = ("a right answer is refused as invalid" if invalid else
                       "a right answer is marked wrong" if short_somewhere and not by_chance else "")
        elif item["expected"] != "right" and not invalid:
            if not short_somewhere:
                finding = "a wrong answer gets full marks"
            elif full_somewhere:
                finding = "" if by_chance else COINCIDES
            elif looked_at and not any(feedback for feedback, _, _ in looked_at):
                finding = "a wrong answer gets no feedback"
        full = sum(1 for s in scores if all(x == 1.0 for x in s))
        # A mistake that comes out right is shown as it is typed where it does: "8-2" on a variant where it is wrong explained nothing.
        shown = next((i for i, s in enumerate(scores) if s and all(x == 1.0 for x in s)), 0) if finding == COINCIDES else 0
        graded.append(dict(item, outcome=outcome, finding=finding, typed=[v for n, v, _, _ in per_seed[shown][0] if n in names],
                           full=full, variants=len(per_seed), invalid=invalid))
    return graded


_UNTIDY = re.compile(r"(?<![\w.^*/])[01]\)?\*|\^1(?![\d.])|\^0(?![\d.])")

# The draw's doing, not the marking's: said so wherever it is shown ("it is wrong, yet STACK awards full marks" cost trust, T32, 2026-12-30).
COINCIDES = "a usual mistake is right on some variants"

# The findings that say a mark is unfair: a second opinion settles them before the person reads any.
DISPUTED = ("a right answer is marked wrong", "a right answer is refused as invalid", "a wrong answer gets full marks",
            COINCIDES)
_VERDICT = re.compile(r"^\W*(\d+)\s*\|\s*(unfair|fair)\s*\|\s*(.+?)\s*$", re.M | re.I)


def second_opinion(xml: str, tries: list, ask) -> list:
    """
    The disputed answers judged again by another agent, which sees the question and what STACK gave each. The first
    reader, sure of a fault and wrong, is the costliest thing a report can hold: of its fifteen disputes over forty
    questions about half contradicted themselves or the question's own instructions (2026-12-29). One judged fair
    loses its finding and keeps why (`settled`); one that holds gets the judge's sentence. No verdict, no change.
    """
    message = _dispute(xml, tries)
    if not message:
        return tries
    try:
        reply = ask(JUDGE_AGENT, agent_words(JUDGE_AGENT), message)
    except AnalyzeError:
        return tries   # no key for the judge's model: the first reading stands, as before there was one
    return _judged(tries, reply)


def _dispute(xml: str, tries: list) -> str:
    """What the judge reads about one question: its fields and its disputed answers, numbered; "" with none."""
    disputed = [t for t in tries if t.get("finding") in DISPUTED]
    lines = [f"{n} | typed: {', '.join(t.get('typed') or [v for _, v in t['answers']])} (in {', '.join(a for a, _ in t['answers'])})"
             f" | STACK: {t['outcome']} | the reviewer: it is {t['expected']}; {t['why']}" for n, t in enumerate(disputed, 1)]
    return f"THE QUESTION:\n{_as_model_reads(xml)}\n\nTHE ANSWERS:\n" + "\n".join(lines) if lines else ""


def _judged(tries: list, reply: str) -> list:
    """The tries with the judge's verdicts on the disputed ones, in the order _dispute numbered them."""
    disputed = [t for t in tries if t.get("finding") in DISPUTED]
    said = {int(n): (verdict.lower(), why) for n, verdict, why in _VERDICT.findall(reply or "")}
    changed = {}
    for n, t in enumerate(disputed, 1):
        verdict, why = said.get(n, ("", ""))
        if verdict:
            changed[id(t)] = dict(t, why=why) if verdict == "unfair" else dict(t, finding="", settled=why)
    return [changed.get(id(t), t) for t in tries]


def judge_brief(run: str, home: Optional[str] = None) -> str:
    """The disputed answers for ONE judge (the skill's second opinion): instructions, and a block a question."""
    folder, info = _load(run, home)
    out = os.path.join(folder, "judge")
    os.makedirs(out, exist_ok=True)
    by_path, blocks, keys = {q["path"]: q for q in info["questions"]}, [], {}
    for reading in _jsonl(os.path.join(folder, "review.jsonl")):
        question = by_path.get(reading["path"])
        if question is None or reading.get("judged"):
            continue
        with open(question["xml"], encoding="utf-8") as f:
            message = _dispute(f.read(), reading.get("tries", []))
        if message:
            keys[f"J{len(keys) + 1}"] = reading["path"]
            blocks.append(f"=== J{len(keys)}\n{message}")
    reply = os.path.join(out, "reply.md")
    if os.path.isfile(reply):
        os.remove(reply)
    write_json(os.path.join(out, "keys.json"), keys)
    if not blocks:
        return "No disputed answers: nothing to judge."
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(agent_words(JUDGE_AGENT) + "\n\nSeveral questions, each a block `=== J1`: repeat its `=== J1` line, then its "
                "numbers' lines.\n")
    batch = os.path.join(out, "disputes.md")
    with open(batch, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join(blocks) + "\n")
    return (f"{len(blocks)} questions with disputed answers. One subagent: read {os.path.join(out, 'instructions.md')} and "
            f"{batch}; write the answer to {reply}. Then `judge_apply`.")


def judge_apply(run: str, home: Optional[str] = None) -> str:
    """Read the judge's reply into review.jsonl: a mark it finds fair is no longer a finding, and keeps why."""
    folder, _ = _load(run, home)
    out = os.path.join(folder, "judge")
    reply = os.path.join(out, "reply.md")
    if not os.path.isfile(reply):
        raise AnalyzeError("No reply from the judge yet: `judge`, then its subagent.")
    keys = read_json(os.path.join(out, "keys.json"))
    with open(reply, encoding="utf-8") as f:
        text = f.read()
    said = {mark: body for mark, body in re.findall(r"^=== (J\d+)[^\n]*\n(.*?)(?=^=== J|\Z)", text, re.M | re.S)}
    verdicts = {path: said[key] for key, path in keys.items() if key in said and _VERDICT.search(said[key])}
    path = os.path.join(folder, "review.jsonl")
    before = after = 0
    with _reading_file:
        readings = _jsonl(path)
        for reading in readings:
            if reading["path"] in verdicts:
                before += sum(t.get("finding") in DISPUTED for t in reading["tries"])
                reading["tries"] = _judged(reading["tries"], verdicts[reading["path"]])
                reading["judged"] = True
                after += sum(t.get("finding") in DISPUTED for t in reading["tries"])
        write_text(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in readings))
    left = [key for key in keys if keys[key] not in verdicts]
    return (f"{before} disputed answers judged: {after} hold, {before - after} settled as marked fairly."
            + (f" Ask again: {', '.join(left)}." if left else ""))


def _dismissed_path(info: dict, home: Optional[str]) -> str:
    return os.path.join(home or analyze_home(), "_not_for_this_course", _slug(info["name"]).lower() + ".json")


def _dismissed(info: dict, home: Optional[str]) -> list:
    path = _dismissed_path(info, home)
    if not os.path.isfile(path):
        return []
    return read_json(path)


def review_apply(run: str, client, by: str = "", count: int = 10, home: Optional[str] = None, judge=None,
                 reply: str = "") -> str:
    """
    Read the subagents' replies, grade every answer they proposed (try_answers), and keep each question's reading in
    review.jsonl. A reply that doesn't follow the rubric is listed to ask again; teaching suggestions the person
    said are not for this course are dropped. `judge`: ask(agent, system, message) for the second opinion on the
    marks disputed (second_opinion), or None. `reply`: only this reply's file, for the app, which applies each as it
    comes, several side by side.
    """
    folder, info = _load(run, home)
    out = os.path.join(folder, "review")
    keys_path = os.path.join(out, "keys.json")
    if not os.path.isfile(keys_path):
        raise AnalyzeError("No batches were written for this run: `review_batches` first.")
    keys = read_json(keys_path)
    replies = {}
    for name in sorted(os.listdir(out)):
        if name.startswith("reply_") and name.endswith(".md") and (not reply or os.path.basename(reply) == name):
            with open(os.path.join(out, name), encoding="utf-8") as f:
                text = f.read()
            marks = list(_BLOCK.finditer(text))
            for mark, after in zip(marks, marks[1:] + [None]):
                replies[mark.group(1)] = text[mark.end():after.start() if after else len(text)]
    by_path = {q["path"]: q for q in info["questions"]}
    done = {r["path"] for r in _jsonl(os.path.join(folder, "review.jsonl"))}
    dismissed = [d.lower() for d in _dismissed(info, home)]
    describe_path = os.path.join(out, "describe.json")
    to_describe = set(json.load(open(describe_path, encoding="utf-8"))) if os.path.isfile(describe_path) else set()
    kept, refused, checked_findings, described = 0, {}, Counter(), 0
    waiting = [(k, r) for k, r in sorted(replies.items()) if keys.get(k) and keys[k] not in done]
    ready = []
    for key, text in waiting:
        if len(ready) >= max(1, count):
            break   # a few a call, as `check`: each call is a progress line in the chat
        path = keys.get(key)
        try:
            reading = read_reply(text)
        except ValueError as why:
            refused[key] = f"{path}: {why}"
            continue
        with open(by_path[path]["xml"], encoding="utf-8") as f:
            xml = f.read()
        if path in to_describe:
            from agents.question_description import description_in
            try:
                description = description_in(text, _as_model_reads(xml),
                                             r"^(QUALITY|PROBLEMS|TRY|TEACHING|UNDERSTANDING)\s*\|")
            except ValueError as why:
                refused[key] = f"{path}: its description: {why}"
                continue
            reading["description_file"] = write_description(folder, by_path[path], description, by)
            described += 1
        ready.append((path, xml, reading))
    for path, xml, reading in ready:
        try:
            reading["tries"] = try_answers(cap_seeds(xml, TRIED_ON), _with_the_shown(xml, reading["tries"][:4]), client)
            if judge:
                reading["tries"] = second_opinion(xml, reading["tries"], judge)
        except Exception as error:  # noqa: BLE001 - a question the engine can't take keeps its reading, ungraded
            reading["tries"] = [dict(t, outcome=f"not graded: {type(error).__name__}", finding="")
                                for t in reading["tries"]]
        reading["teaching"] = [t for t in reading["teaching"][:3] if t["rule"].lower() not in dismissed]
        checked_findings.update(t["finding"] for t in reading["tries"] if t["finding"])
        with _reading_file:
            _append(os.path.join(folder, "review.jsonl"), {"path": path, "by": by, **reading})
        kept += 1
    with open(os.path.join(out, "retry.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(f"{k}: {why}" for k, why in sorted(refused.items())) + ("\n" if refused else ""))
    left = len(waiting) - kept - len(refused)
    said = [f"{kept} questions' answers graded; {len(refused)} replies to ask again"
            + (f" ({os.path.join(out, 'retry.md')})" if refused else "")
            + (f"; {left} replies left: `review_apply` again." if left > 0 else "; done.")]
    said += [f"- checked: {label}: {n}" for label, n in checked_findings.most_common()]
    if described:
        said.append(f"- descriptions written: {described}")
    return "\n".join(said)


def _description_target(folder: str, q: dict) -> str:
    """Where a question's description waits in the run: descriptions/, laid out as in the bank."""
    relative = q.get("description") or f"{q['path']}_description.md"
    return os.path.join(folder, "descriptions", *relative.split("/"))


def write_description(folder: str, q: dict, description: str, by: str = "") -> str:
    """A question's description, written in the run's descriptions/ folder. Returns the file."""
    target = _description_target(folder, q)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    today = datetime.date.today().isoformat()
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{description}\n\n<!-- written from the question by {by or 'a reviewer'} (analyze), {today}; "
                f"edit it freely -->\n")
    return target


# --- what the set is missing (Michele, 2026-12-01: "check what questions are missing (suggestions on how to have a
# more complete set) asking the user a yes or no question if they want this analysis") -----------------------------

GAPS_MAX = 10
# Up to this many questions, the overview has a line each; above it, each folder's question names only.
OVERVIEW_LINES = 250


def _gist(q: dict, folder: str, model) -> str:
    """One line on what a question asks: its description's GOAL (written in this run, or the bank's own), else its
    text's start."""
    for target in (_description_target(folder, q), q.get("plan") or ""):
        if target and os.path.isfile(target):
            goal = re.search(r"^GOAL:\s*(.+)$", open(target, encoding="utf-8").read(), re.M)
            if goal:
                return goal.group(1).strip()
    return _plain(model.question_text)[:160]


def run_groups(folder: str) -> list:
    """The groups the bank organizer and the person agreed (run/groups.json, agents/review_groups.py), as dicts
    {"id", "title", "goal", "paths"}; [] when none were made."""
    path = os.path.join(folder, "groups.json")
    if not os.path.isfile(path):
        return []
    data = read_json(path)
    return data if isinstance(data, list) else data.get("groups", [])


def overview(run: str, home: Optional[str] = None, group: Optional[dict] = None) -> str:
    """The set as one reader sees it whole: a line a question (its name, what it asks, its boxes), or for a big set
    each folder with its questions' names. With `group`: that group's questions only, in its order, under its title
    and goal."""
    from agents.question_model import parse_question_xml
    folder, info = _load(run, home)
    lines = []
    questions = info["questions"]
    if group is not None:
        by_path = {q["path"]: q for q in questions}
        questions = [by_path[p] for p in group.get("paths", []) if p in by_path]
    big = len(questions) > OVERVIEW_LINES
    by_folder = {}
    for q in questions:
        try:
            with open(q["xml"], encoding="utf-8") as f:
                model = parse_question_xml(f.read())
        except (OSError, ValueError):
            continue
        name = _plain(SimpleText(model.title)) or q["path"].rsplit("/", 1)[-1]
        if big:
            by_folder.setdefault(q["path"].rsplit("/", 1)[0] if "/" in q["path"] else "(top)", []).append(name)
            continue
        boxes = ", ".join(sorted({i.type or "?" for i in model.inputs})) or "no boxes"
        drawn = "randomised" if model.question_variables and "rand" in model.question_variables.content else "fixed"
        lines.append(f"- {q['path']}: {name}. {_gist(q, folder, model)} [{boxes}; {drawn}]")
    if big:
        lines = [f"- {where} ({len(names)}): " + "; ".join(names) for where, names in sorted(by_folder.items())]
    if group is not None:
        return (f"THE GROUP: {group['id']} {group.get('title', '')}, of {info['name']}, {len(questions)} questions, in "
                f"the order a student meets them.\nITS GOAL: {group.get('goal', '')}\n" + "\n".join(lines))
    return f"THE SET: {info['name']}, {len(info['questions'])} questions.\n" + "\n".join(lines)


class SimpleText:
    """A plain string where _plain expects a field with `.content`."""

    def __init__(self, text: str):
        self.content = text or ""


# A group with fewer questions than this has no gap analysis of its own (the whole set's covers it).
GAPS_GROUP_MIN = 3


def _scopes(folder: str) -> list:
    """("whole", None), then (group id, group) for each group with GAPS_GROUP_MIN questions or more: Michele,
    2026-12-01, "gap analysis on the whole and on the subsets"."""
    return [("whole", None)] + [(g["id"], g) for g in run_groups(folder) if len(g.get("paths", [])) >= GAPS_GROUP_MIN]


def gaps_brief(run: str, outline: str = "", home: Optional[str] = None) -> str:
    """
    Write what the gaps reader needs, a scope at a time: its instructions, then the whole set's overview
    (scope_whole.md) and each group's (scope_G1.md...), the course's outline with each when the person gave one (a
    file's path, or the text itself). One subagent a scope, each writing reply_<scope>.md beside it.
    """
    folder, _ = _load(run, home)
    out = os.path.join(folder, "gaps")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(agent_words(GAPS_AGENT))
    given = outline_text(outline)
    lines = []
    for scope, group in _scopes(folder):
        text = overview(run, home, group)
        if given:
            text += "\n\nTHE COURSE'S OUTLINE (from the teacher):\n" + given
        name = os.path.join(out, f"scope_{scope}.md")
        with open(name, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
        lines.append(f"- {name} -> {os.path.join(out, f'reply_{scope}.md')}")
    return (f"One subagent a scope ({len(lines)}): read {os.path.join(out, 'instructions.md')} and its scope; write the "
            "answer to its reply file. Then `gaps_apply`.\n" + "\n".join(lines))


_GAP = re.compile(r"^GAP\s*\|(.*)$", re.M)
_COVERED = re.compile(r"^COVERED\s*\|(.*)$", re.M)


def read_gaps(text: str) -> tuple:
    """([{what, why, request: {topic, student, answer, level}}], what is covered), or ValueError saying what to fix."""
    gaps = []
    for line in _GAP.findall(text or ""):
        # At most three cells: the request may hold a `|` of its own, an absolute value |x f'(x)/f(x)| (HELM,
        # 2026-12-01: one such line lost every gap of its scope).
        cells = [c.strip() for c in line.split("|", 2)]
        if len(cells) < 3:
            raise ValueError("a GAP line is `GAP | <what> | <why> | <topic>; <student>; <answer>; <level>`")
        parts = [p.strip() for p in cells[2].split(";")]
        if len(parts) < 3 or not all(parts[:3]):
            raise ValueError(f"in `{cells[2]}`, the request needs at least topic; what the student does; what they enter")
        gaps.append({"what": cells[0], "why": cells[1],
                     "request": dict(zip(("topic", "student", "answer", "level"), parts + [""] * 4))})
    if not gaps:
        raise ValueError("no GAP line")
    covered = _COVERED.search(text or "")
    return gaps[:GAPS_MAX], (covered.group(1).strip() if covered else "")


def _same_question(info: dict):
    """Leaves out of the search the set's own questions (the open bank holds STACK's library too)."""
    from agents.question_model import parse_question_xml
    names, paths = set(), {q["path"].lower() for q in info["questions"]}
    for q in info["questions"]:
        try:
            with open(q["xml"], encoding="utf-8") as f:
                names.add(re.sub(r"\W+", " ", parse_question_xml(f.read()).title or "").strip().lower())
        except (OSError, ValueError):
            pass

    def same(entry) -> bool:
        source = (getattr(entry, "source", "") or "").replace("\\", "/").lower()
        source = source[:-4] if source.endswith(".xml") else source
        return (re.sub(r"\W+", " ", entry.title or "").strip().lower() in names
                or any(source.endswith(p) for p in paths))
    return same


def gaps_apply(run: str, home: Optional[str] = None, index=None) -> str:
    """
    Read each scope's reply (the whole set, each group) and search each gap's request in the plan library (the open
    bank, the community banks, the person's own): a question that already fills it is named, so the person can start
    from it instead of writing one. Each gap gets an id (M1, M2...: missing) to decide on, and its scope ("" for the
    whole set, else the group's id). Kept in gaps.json for the report and the handover.
    """
    from agents.similar_questions import default_index, request_search_text, where_from
    folder, info = _load(run, home)
    out = os.path.join(folder, "gaps")
    replies = {}
    for scope, _group in _scopes(folder):
        path = os.path.join(out, f"reply_{scope}.md")
        if scope == "whole" and not os.path.isfile(path):
            path = os.path.join(out, "reply.md")   # one scope only, as before groups (2026-12-01)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                replies[scope] = f.read()
    if not replies:
        raise AnalyzeError("No reply from the gaps reader yet: `gaps_brief`, then its subagents.")
    gaps, covered, unread = [], {}, []
    for scope, text in replies.items():
        try:
            found, said = read_gaps(text)
        except ValueError as why:
            unread.append(f"{scope}: {why}")
            continue
        group = "" if scope == "whole" else scope
        covered[group] = said
        gaps += [dict(gap, group=group) for gap in found]
    index = index if index is not None else (default_index() if gaps else None)
    same = _same_question(info)
    for number, gap in enumerate(gaps, 1):
        gap["id"] = f"M{number}"
        found = index.propose(request_search_text(gap["request"]), k=3, exclude=same) if index is not None else []
        gap["found"] = [{"id": e.id, "title": e.title, "where": where_from(e)} for e, _score in found[:2]]
    write_json(os.path.join(folder, "gaps.json"), {"gaps": gaps, "covered": covered, "searched": index is not None})
    filled = sum(1 for g in gaps if g["found"])
    said = (f"{len(gaps)} gaps suggested in {len(replies) - len(unread)} scope(s); for {filled} a similar question "
            "already exists" + ("" if index is not None or not gaps else
                                " (the plan library isn't on this computer: nothing searched)") + ".")
    if unread:
        said += " Ask again: " + "; ".join(unread)
    return said


def _gaps(folder: str) -> dict:
    path = os.path.join(folder, "gaps.json")
    if not os.path.isfile(path):
        return {"gaps": [], "covered": {}}
    data = read_json(path)
    if not isinstance(data.get("covered"), dict):   # a gaps.json from before groups: the whole set's
        data["covered"] = {"": data.get("covered") or ""}
    for number, gap in enumerate(data.get("gaps", []), 1):
        gap.setdefault("id", f"M{number}")
        gap.setdefault("group", "")
    return data


def _ended(text: str) -> str:
    """A reader's sentence with one full stop at its end, whether it wrote it or not."""
    return text.strip().rstrip(".") + ("" if text.strip()[-1:] in "?!" else ".")


def _gap_line(gap: dict) -> str:
    found = ", ".join(f"{f['title']} ({f['where'].split(' (')[0]})" for f in gap.get("found", []))
    return (f"**{gap['what'][0].upper() + gap['what'][1:]}**: {_ended(gap['why'])} "
            + (f"Similar: {found}." if found else "Nothing similar: a new question.") + f" ({gap['id']})")


def _gap_lines(folder: str) -> list:
    """The whole set's gaps, for the report (each group's are under the group, `_group_lines`)."""
    data = _gaps(folder)
    whole = [g for g in data["gaps"] if not g["group"]]
    if not whole and not data["covered"].get(""):
        return []
    lines = ["", "### What's missing", "_Suggestions for a more complete set; \"similar\" is a word search, yours to judge._"]
    if data["covered"].get(""):
        lines.append(f"Covered well: {data['covered']['']}")
    lines += [f"{number}. {_gap_line(gap)}" for number, gap in enumerate(whole, 1)]
    return lines


def _group_review(folder: str) -> dict:
    """What the sequence reviewer found in each group (run/group_review.json, agents/group_review.py); {} when none."""
    path = os.path.join(folder, "group_review.json")
    if not os.path.isfile(path):
        return {}
    return read_json(path)


def _group_lines(folder: str, results: dict, shown: dict, ids: Optional[dict] = None) -> list:
    """The report's By group section: each group with its goal, its questions' state, its sequence and its gaps."""
    groups = run_groups(folder)
    if not groups:
        return []
    reviewed, gaps = _group_review(folder), _gaps(folder)
    study = _study_module().load_study(folder)
    lines = ["", "### By group"]
    for group in groups:
        paths = group.get("paths", [])
        real = sum(1 for p in paths if real_problem((results.get(p) or {}).get("level")))
        depth = group["id"].count(".")
        lines += ["", f"{'#' * min(6, 4 + depth)} {group['id']} {group.get('title', '')}",
                  f"_{group.get('goal', '')}_ " + f"{_questions(len(paths))}, {real} to fix."]
        if len(paths) <= 20:   # the reviewers speak of "question 2"
            lines.append("In order: " + ", ".join(f"{n}. `{shown.get(p, p).rsplit('/', 1)[-1]}`" for n, p in enumerate(paths, 1)))
        lines += _study_module().group_lines(study, group)
        found = reviewed.get(group["id"], {})
        if found.get("ok"):
            lines.append(f"Works: {found['ok']}")
        for issue in found.get("issues", []):
            where = ", ".join(str(n) for n in issue.get("positions", []))
            at = f" (questions {where})" if where else ""
            name = (ids or {}).get(f"{group['id']}: {issue['kind']}", "") if where else ""
            lines.append(f"- {issue['kind'].capitalize()}{at}: {_ended(issue['what'])} To do: {_ended(issue['change'])}"
                         + (f" ({name})" if name else ""))
        if gaps["covered"].get(group["id"]) and not found.get("ok"):
            lines.append(f"Covered well: {gaps['covered'][group['id']]}")
        for gap in [g for g in gaps["gaps"] if g["group"] == group["id"]]:
            lines.append(f"- Missing: {_gap_line(gap)}")
    return lines


def outline_text(outline: str) -> str:
    """The course's outline as the teacher gave it: a file's path (its text is read) or the text itself."""
    given = os.path.expanduser((outline or "").strip())
    if given and os.path.isfile(given):
        with open(given, encoding="utf-8", errors="replace") as f:
            given = f.read()
    return given.strip()


# --- stage 5: the report for the chat ---------------------------------------------------------------------------

def _examples(paths: list, n: int = 3) -> str:
    return ", ".join(f"`{p}`" for p in paths[:n]) + (f" and {len(paths) - n} more" if len(paths) > n else "")


_ids_lock = threading.Lock()   # two parts of a run number findings at once: one after the other, or the same number goes to two


def _finding_ids(folder: str, order: list, write: bool) -> dict:
    with _ids_lock:
        return _number_findings(folder, order, write)


def _number_findings(folder: str, order: list, write: bool) -> dict:
    """
    "track|kind" -> F1, F2...: worst first the first time, and never another finding's afterwards. Findings are read
    while the analysis still runs, and one numbered again by each new result would leave the person's choice on
    whatever took its number.
    """
    path, ids = os.path.join(folder, "finding_ids.json"), {}
    if os.path.isfile(path):
        ids = read_json(path)
    new = [key for key in (f"{g['track']}|{g['kind']}" for g in order) if key not in ids]
    last = max([int(i[1:]) for i in ids.values()], default=0)
    ids.update({key: f"F{number}" for number, key in enumerate(new, last + 1)})
    if new and write:
        write_json(path, ids)
    return ids


# What a remark is about, and the findings of the same question that say it already, with an answer tried or a change to make.
_SAID_ALREADY = ((re.compile(r"(?i)feedback|names? the mistake|common error|usual mistake"), re.compile(r"(?i)general\s?feedback"),
                  ("a wrong answer gets no feedback", "feedback names the mistake")),
                 (re.compile(r"(?i)guess|always an? (?:integer|whole)"), None, ("randomisation changes the outcome",)))


def _not_said_already(reading: dict) -> list:
    """Its remarks, less those another finding makes: the same missing feedback was listed three times (testers T29 and T32, 2026-12-30)."""
    said = " ".join([t.get("finding") or "" for t in reading.get("tries", [])] + [t.get("rule") or "" for t in reading.get("teaching", [])])
    return [p for p in reading.get("problems", []) if not any(
        about.search(p) and not (but and but.search(p)) and any(kind in said for kind in kinds) for about, but, kinds in _SAID_ALREADY)]


def findings(run: str, home: Optional[str] = None, write: bool = True) -> list:
    """
    Every finding, grouped by kind, worst first, each with an id (F1, F2...) the guided fix uses:
    {id, kind, track ("check", "tried", "model", "teaching", "understanding"), real, paths, example, detail}.
    """
    folder, info = _load(run, home)
    results = _results(folder)
    groups = {}

    def add(track, kind, path, detail, real=False, weight=0):
        group = groups.setdefault((track, kind), {"track": track, "kind": kind, "real": real, "weight": weight,
                                                  "paths": [], "details": {}})
        if path not in group["paths"]:
            group["paths"].append(path)
            group["details"][path] = detail
        group["real"] = group["real"] or real
        group["weight"] = max(group["weight"], weight)

    for path, record in sorted(results.items()):
        if record["level"] <= 0:
            continue
        for label in kinds_of(record):
            failing = any(kind_of(m) == label for m in record["failed"] if not m[:1].isspace())
            # The example shows this kind's own message (the question's first finding may be another kind).
            own = next((m for m in record["failed"] + record["warnings"]
                        if not m[:1].isspace() and kind_of(m) == label), "")
            detail = first_finding(record) if own == (record["failed"] or record["warnings"] or [""])[0] else own
            add("check", label, path, re.sub(r"\s+", " ", detail)[:400],
                real=failing and real_problem(record["level"]), weight=record["level"] if failing else 1)
    for reading in _jsonl(os.path.join(folder, "review.jsonl")):
        path = reading["path"]
        for t in reading.get("tries", []):
            if t.get("finding"):
                answers = "; ".join(f"{n}={v}" for n, v in t["answers"])
                # Graded on STACK, so what the marking does is certain; whether the reviewer's answer was really
                # right (or wrong) is still its claim (the calculus trial, 2026-11-30: a "right" answer with 3
                # decimals where the question asks for 2). Listed apart, never counted; the person judges.
                feedback_only = t["finding"] in ("a wrong answer gets no feedback", COINCIDES)
                add("teaching" if feedback_only else "tried", t["finding"], path,
                    f"{answers} (the reviewer: {t['expected']}{', ' + t['why'] if t.get('why') else ''}): "
                    f"{t['outcome']}", weight=0.5 if feedback_only else 1.2)
        problems = _not_said_already(reading)
        if problems and (reading.get("quality") or 5) <= 3:
            add("model", "faults the model names (not checked)", path,
                f"scored {reading['quality']}: " + "; ".join(problems), weight=0.9)
        for t in reading.get("teaching", []):
            add("teaching", "teaching: " + (t["rule"] or "suggestion"), path,
                f"\"{t['quote'][:120]}\": {t['suggestion']}", weight=0.4)
        u = reading.get("understanding") or {}
        if u.get("verdict") in ("no", "partly"):
            add("understanding", f"checks understanding: {u['verdict']}", path, u.get("text", ""),
                weight=0.3 if u["verdict"] == "no" else 0.2)
    for group_id, found in sorted(_group_review(folder).items()):
        for issue in found.get("issues", []):
            for path in issue.get("paths", []):
                add("group", f"{group_id}: {issue['kind']}", path,
                    f"{issue['what']}. Change: {issue['change']}", weight=0.6)
    for advice in _study_module().study_findings(folder):
        for path in advice["paths"]:
            add("study", advice["kind"], path, advice["detail"], weight=0.7)
    order = sorted(groups.values(), key=lambda g: (-g["real"], -g["weight"], -len(g["paths"]), g["kind"]))
    listed, ids = [], _finding_ids(folder, order, write)
    for group in order:
        listed.append({"id": ids[f"{group['track']}|{group['kind']}"], "kind": group["kind"], "track": group["track"], "real": group["real"],
                       "paths": group["paths"], "example": group["paths"][0],
                       "detail": group["details"][group["paths"][0]], "details": group["details"]})
    if write:
        write_json(os.path.join(folder, "findings.json"), listed)
    return listed


def short_names(info: dict) -> dict:
    """
    path -> the name the report shows: the path without the folders every question shares, or its last part when
    that is still long (two parts when two questions end alike). The full path stays what the steps take.
    """
    paths = [q["path"] for q in info["questions"]]
    parts = [p.split("/") for p in paths]
    common = 0
    while parts and all(len(x) > common + 1 and x[common] == parts[0][common] for x in parts):
        common += 1
    shown = {p: "/".join(x[common:]) for p, x in zip(paths, parts)}
    leaves = Counter(x[-1] for x in parts)
    for p, x in zip(paths, parts):
        if len(shown[p]) > 60:
            shown[p] = x[-1] if leaves[x[-1]] == 1 else "/".join(x[-2:])
    return shown


_TEST_FAILED = re.compile(r"Test case (\d*), PRT '([^']+)': got score (\S+) \(expected (\S+)\)")
_STOPS = re.compile(r"(?:On (\d+ of \d+) variants )?[Tt]he engine reported: This question generated the following errors at runtime\. (.*)")
_MODEL_SHORT = re.compile(r"variant (\S+): (\w+) (did not run|[\d.]+)")
_REFUSES = re.compile(r"the input refuses (\w+) \(([^)]*)\)")
# A tried answer's detail, as findings() writes it: "<answers> (the reviewer: right, why): ans1 typed as x: outcome".
_TRIED = re.compile(r"^.+? \(the reviewer: (right|wrong)(?:, (.*?))?\): (\w+) typed as (.*?): (.*)$")


_UNIT_PRINTED = re.compile(r"(?:(\w[\w ]*): )?a coefficient 0 or ±1 printed: (`[^`]*`)")


def plain_words(detail: str) -> str:
    """STACK's message as one plain phrase: what went wrong, in a line a teacher reads at a glance."""
    text = re.sub(r"\s+", " ", detail or "").strip()
    if text.startswith("There is no function"):
        return re.split(r"(?<=[?.]) ", text, maxsplit=1)[0]
    test = _TEST_FAILED.search(text)
    if "test case(s) failed" in text and test:
        number, prt, got, expected = test.groups()
        got = "nothing (it didn't run)" if got == "None" else got
        return f"its test {number or ''} expects {prt} to give {expected}; it gives {got}".replace("test  ", "test ")
    stops = _STOPS.search(text)
    if stops:
        where, what = stops.groups()
        what = re.sub(r"The field .*? generated the following error: .*|Fix the .*$", "", what)
        # STACK's parser speaks to programmers: `Expected ")", "LIST SEP", ... received ";"`.
        lost = re.search(r"Expected .*?received \"(.*?)\"\. \(At about line (\d+)", what)
        if lost:
            what = f"its variables don't read near line {lost.group(2)}: something is missing before `{lost.group(1)}`"
        return f"STACK stops with an error{f' on {where} variants' if where else ''}: {what.strip().rstrip('. ')[:140]}"
    if text.startswith("The model answers don't get full marks"):
        refuses = _REFUSES.search(text)
        if refuses:
            return f"the box {refuses.group(1)} refuses the model answer ({refuses.group(2).rstrip('.')})"
        short = _MODEL_SHORT.search(text)
        if short:
            variant, prt, score = short.groups()
            got = "doesn't run" if score == "did not run" else f"gives {score}"
            return f"for the model answer, {prt} {got} (variant {variant} and maybe others)"
        return "the model answer doesn't get full marks"
    if text.startswith("Render failed:"):
        return "it doesn't render: " + text[len("Render failed:"):].strip()[:110]
    if "did not run the test cases" in text:
        why = text.split("cannot be confirmed:", 1)[-1].strip() if "cannot be confirmed:" in text else ""
        return "STACK won't run its tests" + (f": {why[:110]}" if why else "")
    tried = _TRIED.match(text)
    if tried:
        verdict, why, box, typed, outcome = tried.groups()
        outcome = re.sub(r"short of full marks on (\d+ of \d+) variants.*", r"less than full marks on \1 variants", outcome)
        return f"{box} = `{typed}` (the reviewer: {verdict}{', ' + why.rstrip('.') if why else ''}): {outcome}"
    unseen = re.search(r"no test case reaches them.*?:\s*(\w+: node .+?)(?:\s+Add a test|$)", text)
    if unseen:
        return f"no test reaches a route that gives marks ({unseen.group(1)})"
    text = re.sub(r"^(Seed|Variant) \d+[:,]\s*", "", text)
    unit = _UNIT_PRINTED.search(text)
    if unit:
        return f"the {unit.group(1) or 'question'} prints a coefficient 1 or 0 that should not show: {unit.group(2)}"
    first = re.split(r"(?<=[a-z0-9)`])[.;] ", text, maxsplit=1)[0]
    return first if len(first) <= 150 else first[:147].rstrip() + "..."


def _examples_of(f: dict, shown: dict, n: int = 3) -> list:
    """A finding's first few questions, a line each: its short name and what went wrong, plainly."""
    lines = [f"   - `{shown.get(p, p)}`: {plain_words(f['details'][p])}" for p in f["paths"][:n]]
    if len(f["paths"]) > n:
        lines.append(f"   - and {len(f['paths']) - n} more")
    return lines


def _questions(n: int) -> str:
    return f"{n} question" + ("" if n == 1 else "s")


def summary(run: str, home: Optional[str] = None) -> str:
    """
    The report for the chat, written to be read: one headline, then numbered sections, worst first, each kind once
    with its questions' short names and what went wrong in plain words, and what to do next.
    """
    folder, info = _load(run, home)
    results = _results(folder)
    total = len(info["questions"])
    if not results:
        return f"Nothing checked yet in `{run}`: `check` first."
    shown = short_names(info)
    counts = Counter(r["level"] for r in results.values())
    real = counts.get(3, 0) + counts.get(2, 0)
    checked = f"{len(results)} of {total}" if len(results) < total else str(total)
    lines = [f"## {info['name']}: {checked} questions analysed", ""]
    headline = (f"**{real} need fixing** ({counts.get(3, 0)} fail STACK's checks, {counts.get(2, 0)} grade wrongly), "
                if real else "**None fails STACK's checks.** ")
    doubted = {p for f in findings(run, home, write=False) if f["track"] == "tried" for p in f["paths"]}
    if doubted:
        headline += f"**{len(doubted)} may mark an answer wrongly** (below, for you to judge). "
    some, clean = counts.get(1, 0), counts.get(0, 0)
    headline += f"{some} {'has' if some == 1 else 'have'} warnings only, {clean} {'is' if clean == 1 else 'are'} clean."
    if counts.get(HOUSE_RULES):
        headline += f" {counts[HOUSE_RULES]} break only our house rule."
    if counts.get(-1):
        headline += f" {counts[-1]} couldn't be checked: STACK didn't answer."
    lines.append(headline)
    listed = findings(run, home)
    # The set as teaching comes first: what it is, before what is wrong in single questions (Michele, 2026-12-29).
    lines += _study_module().study_lines(folder, shown, {f["kind"]: f["id"] for f in listed if f["track"] == "study"})

    def numbered(title, note, group):
        if not group:
            return
        lines.extend(["", f"### {title}"] + ([f"_{note}_"] if note else []))
        for number, f in enumerate(group[:8], 1):
            lines.append(f"{number}. **{f['kind'][0].upper() + f['kind'][1:]}**: {_questions(len(f['paths']))} ({f['id']})")
            lines.extend(_examples_of(f, shown))
        if len(group) > 8:
            lines.append(f"{len(group) - 8} more kinds: ask for them.")

    def brief(title, note, group, label=lambda f: f["kind"]):
        if not group:
            return
        lines.extend(["", f"### {title}"] + ([f"_{note}_"] if note else []))
        for f in group[:6]:
            name = label(f)
            lines.append(f"- **{name[0].upper() + name[1:]}**: {_questions(len(f['paths']))}, e.g. "
                         f"`{shown.get(f['example'], f['example'])}`: {plain_words(f['detail'])} ({f['id']})")
        if len(group) > 6:
            lines.append(f"- {len(group) - 6} more kinds: ask for them.")

    numbered("Fix first", "", [f for f in listed if f["real"]])
    numbered("Answers that may be marked wrongly",
             "Graded on STACK; whether the reviewer's answer is really right is yours to judge.",
             [f for f in listed if f["track"] == "tried"])
    named = next((f for f in listed if f["track"] == "model"), None)
    if named:   # each question's own: a wrong worked solution was one line of "10 questions, e.g." (2026-12-29)
        lines += ["", "### Other faults the AI reader names",
                  f"_Read in the question, not run on STACK: check each before you act on it._ ({named['id']})"]
        for path in named["paths"][:12]:
            said = re.sub(r"^scored \d: ", "", re.sub(r"\s+", " ", named["details"][path]))
            lines.append(f"- `{shown.get(path, path)}`: {said if len(said) <= 320 else said[:317].rstrip() + '...'}")
        if len(named["paths"]) > 12:
            lines.append(f"- and {len(named['paths']) - 12} more questions: `finding` {named['id']} lists them.")
    brief("Worth a look", "Not counted: they work, but could be better.",
          [f for f in listed if not f["real"] and f["track"] == "check"])
    brief("Teaching", "Not counted: suggestions.", [f for f in listed if f["track"] == "teaching"],
          label=lambda f: f["kind"].replace("teaching: ", ""))
    review = _jsonl(os.path.join(folder, "review.jsonl"))
    if review and not _study_module().load_study(folder):   # the study says it better, for the set whole
        verdicts = Counter((r.get("understanding") or {}).get("verdict", "?") for r in review)
        lines += ["", "### Does it check understanding?",
                  f"Yes {verdicts.get('yes', 0)} · partly {verdicts.get('partly', 0)} · no {verdicts.get('no', 0)} "
                  f"(of {len(review)} read)."]
        for r in [r for r in review if (r.get("understanding") or {}).get("verdict") in ("no", "partly")][:3]:
            lines.append(f"- `{shown.get(r['path'], r['path'])}`: {r['understanding']['text']}")
    lines += _group_lines(folder, results, shown, {f["kind"]: f["id"] for f in listed if f["track"] == "group"})
    lines += _gap_lines(folder)
    view = os.path.join(folder, "bank_view.md")
    if os.path.isfile(view):
        with open(view, encoding="utf-8") as f:
            whole = [line for line in f.read().strip().splitlines()[1:] if line.strip()]
        if whole:
            lines += ["", "### The whole set"] + whole
    written = [r for r in review if r.get("description_file")]
    if written:
        lines += ["", "### Descriptions", f"{len(written)} written, waiting in {os.path.join(folder, 'descriptions')}; "
                  "at the end you choose where they go."]
    to_fix = sum(len(f["paths"]) for f in listed if f["real"] or f["track"] == "tried")
    lines += ["", "**Next:** " + (f"go through what to fix ({_questions(to_fix)}), one finding at a time?" if to_fix
                                   else "nothing needs fixing; go through the suggestions, or stop here?")]
    return "\n".join(lines)


# --- stage 5b: the report as a page ----------------------------------------------------------------------------
# The analysis ends with a report the person can open, keep and pass on, not only chat text (Michele, 2026-12-01:
# "i want the end of the analysis pipeline to be a report"). It is `summary`'s own text made into a page, so the
# chat and the page never say different things; no Markdown library, only the few forms `summary` writes.

_REPORT_CSS = """
:root { --bg: #fbfaf8; --card: #ffffff; --text: #1f2328; --muted: #5d636b; --line: #e3e1dc; --accent: #9a3412;
        --code: #f1efea; }
@media (prefers-color-scheme: dark) { :root { --bg: #17181a; --card: #1f2023; --text: #e8e6e3; --muted: #a3a7ad;
        --line: #33353a; --accent: #f0936b; --code: #2a2c30; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 16px/1.55 system-ui, -apple-system, "Segoe UI",
       Roboto, sans-serif; }
main { max-width: 860px; margin: 0 auto; padding: 32px 16px 64px; }
header { border-bottom: 1px solid var(--line); margin-bottom: 24px; padding-bottom: 16px; }
h1 { font-size: 1.7rem; margin: 0 0 4px; }
.meta { color: var(--muted); font-size: .9rem; }
.headline { background: var(--card); border: 1px solid var(--line); border-left: 4px solid var(--accent);
            border-radius: 8px; padding: 14px 18px; font-size: 1.05rem; }
h2 { font-size: 1.25rem; margin: 32px 0 8px; padding-top: 8px; border-top: 1px solid var(--line); }
h3, h4, h5, h6 { font-size: 1.05rem; margin: 22px 0 6px; }
.note { color: var(--muted); font-style: italic; margin: 0 0 8px; }
ol, ul { padding-left: 1.4em; }
li { margin: 4px 0; }
li ul { margin: 4px 0; color: var(--muted); }
code { background: var(--code); border-radius: 4px; padding: 1px 5px; font-size: .88em; overflow-wrap: anywhere; }
footer { margin-top: 40px; color: var(--muted); font-size: .85rem; }
"""


def _inline(text: str) -> str:
    """One line's `code`, **bold** and _italic_ as HTML, everything else escaped (code first: paths hold `_`)."""
    import html as _html
    codes = []

    def keep(match):
        codes.append(f"<code>{_html.escape(match.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"
    text = _html.escape(re.sub(r"`([^`]+)`", keep, text), quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w])_(.+?)_(?![\w])", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


def report_page(markdown: str, title: str, meta: str) -> str:
    """`summary`'s Markdown as a whole HTML page (its first `##` line is the page's title)."""
    import html as _html
    body, lists, first = [], [], True   # lists: the open list tags, outermost first

    def close(depth: int = 0):
        while len(lists) > depth:
            body.append(f"</li></{lists.pop()}>")
    for line in markdown.splitlines():
        if not line.strip() or line.startswith("**Next:**"):   # blank, or the chat's question to the person
            continue
        heading = re.match(r"^(#{2,6}) (.*)$", line)
        item = re.match(r"^(\d+)\. (.*)$", line) or re.match(r"^- (.*)$", line)
        sub = re.match(r"^\s{2,}- (.*)$", line)
        if heading:
            close()
            if heading.group(1) == "##":
                continue   # the title, in the header
            level = min(6, len(heading.group(1)))
            body.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
        elif sub and lists:
            if len(lists) < 2:
                lists.append("ul")
                body.append("<ul><li>" + _inline(sub.group(1)))
            else:
                body.append("</li><li>" + _inline(sub.group(1)))
        elif item:
            close(1)
            kind = "ol" if line[0].isdigit() else "ul"
            if lists and lists[0] != kind:
                close()
            if lists:
                body.append("</li><li>" + _inline(item.group(item.lastindex)))
            else:
                lists.append(kind)
                body.append(f"<{kind}><li>" + _inline(item.group(item.lastindex)))
        else:
            close()
            whole_note = re.match(r"^_([^_].*)_$", line.strip())
            css = "headline" if first else ("note" if whole_note else "")
            text = whole_note.group(1) if whole_note and not first else line
            body.append(f"<p class=\"{css}\">{_inline(text)}</p>" if css else f"<p>{_inline(text)}</p>")
            first = False
    close()
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{_html.escape(title)}</title><style>{_REPORT_CSS}</style></head><body><main>"
            f"<header><h1>{_html.escape(title)}</h1><div class=\"meta\">{_html.escape(meta)}</div></header>\n"
            + "\n".join(body) +
            "\n<footer>Made by STACKER's analysis. A finding the model named but STACK didn't confirm is marked "
            "\"not checked\".</footer></main></body></html>\n")


def report(run: str, home: Optional[str] = None) -> str:
    """The analysis's report as a page, report.html in the run's folder: `summary` made readable outside the chat."""
    import datetime
    folder, info = _load(run, home)
    text = summary(run, home)
    if text.startswith("Nothing checked yet"):
        return text
    heading = text.splitlines()[0].lstrip("# ").strip()
    scope = ", ".join(info.get("only") or []) or "all its questions"
    meta = f"Run {run} · {scope} · report of {datetime.datetime.now():%Y-%m-%d %H:%M}"
    path = os.path.join(folder, "report.html")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(report_page(text, heading, meta))
    return f"The report: {path} (file:///{path.replace(os.sep, '/').lstrip('/')})"


# --- stage 6: the guided fix -----------------------------------------------------------------------------------

def _finding(folder: str, finding_id: str) -> dict:
    path = os.path.join(folder, "findings.json")
    if not os.path.isfile(path):
        raise AnalyzeError("No findings yet: `summary` first.")
    with open(path, encoding="utf-8") as f:
        for item in json.load(f):
            if item["id"].lower() == (finding_id or "").strip().lower():
                return item
    raise AnalyzeError(f"There is no finding '{finding_id}' in this run.")


def show_finding(run: str, finding_id: str, home: Optional[str] = None) -> str:
    """One finding whole: every question it touches, with its detail, and the decisions taken on each so far."""
    folder, _ = _load(run, home)
    item = _finding(folder, finding_id)
    decided = {(d["finding"], d["path"]): d["choice"] for d in _jsonl(os.path.join(folder, "decisions.jsonl"))}
    lines = [f"{item['id']} {item['kind']} ({len(item['paths'])} questions):"]
    for path in item["paths"]:
        state = decided.get((item["id"], path), "open")
        lines.append(f"- `{path}` [{state}]: {item['details'][path][:500]}")
    return "\n".join(lines)


def _question(info: dict, path: str) -> dict:
    for q in info["questions"]:
        if q["path"] == path:
            return q
    raise AnalyzeError(f"`{path}` isn't one of this run's questions.")


def working_copy(run: str, path: str, reset: bool = False, home: Optional[str] = None) -> str:
    """
    The copy of a question the fix is made on, in the run's fixed/ folder (made from the original the first time,
    or again with `reset`, which undoes every change). Returns its file: edit that file, then `recheck`.
    """
    folder, info = _load(run, home)
    q = _question(info, path)
    target = os.path.join(folder, "fixed", *path.split("/")) + ".xml"
    if reset or not os.path.isfile(target):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(q["xml"], target)
    return target


def recheck(run: str, path: str, client, home: Optional[str] = None) -> str:
    """
    Check the fixed copy as the question was checked, and try again the answers the model proposed for it: say
    what changed. A copy worse than the original is said so, to undo with `working_copy` and `reset`.
    """
    folder, info = _load(run, home)
    q = _question(info, path)
    target = os.path.join(folder, "fixed", *path.split("/")) + ".xml"
    if not os.path.isfile(target):
        raise AnalyzeError(f"No fix has been started on `{path}`: `working_copy` first.")
    seeds = info.get("max_seeds") or 0
    before = _results(folder).get(path) or check_sorted(path, q["xml"], q["plan"], client, info.get("version_root"),
                                                        seeds)
    after = check_sorted(path, target, q["plan"], client, info.get("version_root") or None, seeds)
    _append(os.path.join(folder, "rechecks.jsonl"), {**after, "at": datetime.datetime.now().isoformat(timespec="seconds"),
                                                     "sha": _sha(target)})
    lines = [f"`{path}`: was {LEVELS.get(before['level'], 'unchecked')}, now {LEVELS.get(after['level'], 'unchecked')}."]
    if after["level"] > before["level"]:
        lines.append("WORSE than the original: undo with `working_copy` and `reset`, or fix again.")
    gone = set(kinds_of(before)) - set(kinds_of(after))
    came = set(kinds_of(after)) - set(kinds_of(before))
    lines += [f"- gone: {k}" for k in sorted(gone)] + [f"- new: {k}" for k in sorted(came)]
    if after["level"] > 0:
        lines.append(f"- still: {first_finding(after)[:300]}")
    reading = next((r for r in _jsonl(os.path.join(folder, "review.jsonl")) if r["path"] == path), None)
    if reading and reading.get("tries"):
        with open(target, encoding="utf-8") as f:
            again = try_answers(f.read(), [{k: t[k] for k in ("answers", "expected", "why")} for t in reading["tries"]],
                                client)
        for old, new in zip(reading["tries"], again):
            if old.get("finding") or new.get("finding"):
                answers = "; ".join(f"{n}={v}" for n, v in new["answers"])
                lines.append(f"- {answers} ({new['expected']}): {new['outcome']}"
                             + (f", still: {new['finding']}" if new["finding"] else ", fixed"))
    return "\n".join(lines)


def _sha(path: str) -> str:
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# "batch": fix it in the batch the analysis hands over (agents/analysis_handover.py; Michele, 2026-12-01).
CHOICES = ("batch", "fixed", "skipped", "later", "not_for_this_course")


def decide(run: str, finding_id: str, path: str, choice: str, note: str = "", home: Optional[str] = None) -> str:
    """
    The person's decision on one finding for one question (path "*" for all its questions). "not_for_this_course"
    on a teaching suggestion is remembered for the bank: later runs drop suggestions under the same rule.
    """
    folder, info = _load(run, home)
    if choice not in CHOICES:
        raise AnalyzeError(f"A decision is one of: {', '.join(CHOICES)}.")
    gap = next((g for g in _gaps(folder)["gaps"] if g["id"].lower() == (finding_id or "").strip().lower()), None)
    if gap is not None:   # a missing question: write it (batch), or not
        _append(os.path.join(folder, "decisions.jsonl"), {"finding": gap["id"], "kind": f"missing: {gap['what']}",
                                                          "path": "", "choice": choice, "note": note})
        return f"{gap['id']}: {choice}."
    item = _finding(folder, finding_id)
    paths = item["paths"] if path.strip() == "*" else [path]
    for p in paths:
        if p not in item["paths"]:
            raise AnalyzeError(f"`{p}` isn't under {item['id']}.")
        _append(os.path.join(folder, "decisions.jsonl"), {"finding": item["id"], "kind": item["kind"], "path": p,
                                                          "choice": choice, "note": note})
    if choice == "not_for_this_course" and item["kind"].startswith("teaching: "):
        rule = item["kind"][len("teaching: "):]
        dismissed = _dismissed(info, home)
        if rule not in dismissed:
            target = _dismissed_path(info, home)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            write_json(target, dismissed + [rule])
    decided = {(d["finding"], d["path"]) for d in _jsonl(os.path.join(folder, "decisions.jsonl"))}
    every = findings(run, home, write=False)
    left = sum(1 for f in every for p in f["paths"] if (f["id"], p) not in decided)
    return f"{item['id']}: {choice} for {len(paths)} question(s). {left} finding-question pairs still open."


def _copy_reaches(info: dict) -> bool:
    """
    Whether writing a fix over the original reaches what the person reads: a file or folder they pointed at, not a
    configured bank (the app reads its main branch, so only a branch and a pull request reach it), not the open bank
    or a community bank (STACKER's own copies under ~/.stacker, pulled in the background).
    """
    if info.get("kind") != "path":
        return False
    from agents.open_bank import copies_home
    inside = os.path.abspath(info["dir"]).lower()
    managed = (os.path.abspath(copies_home()).lower(), os.path.join(os.path.expanduser("~"), ".stacker").lower())
    return not inside.startswith(managed)


def finish(run: str, how: str = "list", home: Optional[str] = None) -> str:
    """
    What became of the fixes. `list`: every fixed copy, its last recheck and the decisions. `export`: every fixed
    copy that is rechecked, not worse than the original and unchanged since, made import-safe, in one file of
    questions to import or to put in the bank. `copy`, only on the person's word and only for files they pointed
    at: the same, each written over its original (uncommitted). `replies`: the material for a reply per question to
    its author. Nothing here makes a commit, a branch, an issue or a pull request.
    """
    from agents.moodle_import_defaults import make_import_safe
    folder, info = _load(run, home)
    fixed_root = os.path.join(folder, "fixed")
    rechecked = {r["path"]: r for r in _jsonl(os.path.join(folder, "rechecks.jsonl"))}
    original = _results(folder)
    decisions = _jsonl(os.path.join(folder, "decisions.jsonl"))

    def fixed_file(q):
        return os.path.join(fixed_root, *q["path"].split("/")) + ".xml"

    fixed = [q for q in info["questions"] if os.path.isfile(fixed_file(q))]
    described = {q["path"]: q for q in info["questions"] if os.path.isfile(_description_target(folder, q))}
    if how == "list":
        if not fixed and not decisions and not described:
            return "Nothing fixed or decided yet."
        lines = []
        for q in fixed:
            after = rechecked.get(q["path"])
            state = LEVELS.get(after["level"], "unchecked") if after else "not rechecked"
            changed = bool(after) and after.get("sha") != _sha(fixed_file(q))
            lines.append(f"- `{q['path']}`: fixed copy, now {state}" + (", changed since its recheck" if changed else ""))
        if decisions:
            lines.append("Decisions: " + ", ".join(f"{c} {n}" for c, n in Counter(d["choice"] for d in decisions).items()))
        if described:
            lines.append(f"Descriptions written: {len(described)}.")
            stale = [q["path"] for q in fixed if q["path"] in described]
            if stale:
                lines.append(f"Described before their fix (read the description again): {_examples(stale, 10)}.")
        return "\n".join(lines)
    if how == "replies":
        lines = []
        for q in info["questions"]:
            mine = [d for d in decisions if d["path"] == q["path"]]
            if not mine:
                continue
            lines.append(f"## `{q['path']}`")
            lines += [f"- {d['kind']}: {d['choice']}" + (f" ({d['note']})" if d["note"] else "") for d in mine]
        return "\n".join(lines) or "No decisions yet."
    if how == "gaps":
        gaps = _gaps(folder)["gaps"]
        if not gaps:
            return "No gaps were suggested in this run."
        from agents.similar_questions import request_text
        return "\n\n".join(f"{n}. {g['what']}\n" + request_text({k: v for k, v in g["request"].items() if v})
                             for n, g in enumerate(gaps, 1))
    if how not in ("copy", "export"):
        raise AnalyzeError("`finish` takes how = list, export, copy, replies or gaps.")
    if how == "copy" and not _copy_reaches(info):
        raise AnalyzeError(f"Writing over the originals wouldn't reach {info['name']}: "
                           + ("the app reads a bank's main branch, so only a branch and a pull request do. "
                              if info.get("kind") == "configured" else "it is STACKER's own copy. ")
                           + "`export` gives the fixed questions as one file; `replies` the words for their author.")
    ready, held = [], []
    if how == "copy" and not fixed and not described:
        return "No fixed copy or description to write."
    for q in fixed:
        after = rechecked.get(q["path"])
        before = original.get(q["path"], {"level": 0})
        if not after or after["level"] > before["level"] or after.get("sha") != _sha(fixed_file(q)):
            held.append(q["path"])
            continue
        with open(fixed_file(q), encoding="utf-8") as f:
            ready.append((q, make_import_safe(f.read())))
    lines = []
    if how == "copy":
        written, in_file = [], []
        for q, xml in ready:
            if os.path.abspath(q["xml"]).startswith(os.path.abspath(folder)):
                in_file.append((q, xml))   # split from an export: no file of its own, it goes in the file below
                continue
            with open(q["xml"], "w", encoding="utf-8", newline="\n") as f:
                f.write(xml)
            written.append(q["path"])
        if written:
            lines.append(f"Written over the originals, import-safe, NOT committed: {_examples(written, 10)}.")
        ready = in_file
    if ready:
        target = os.path.join(folder, "fixed_questions.xml")
        blocks = [m.group(0) for _, xml in ready if (m := re.search(r"<question[ >].*?</question>", xml, re.S))]
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<quiz>\n' + "\n".join(blocks) + "\n</quiz>\n")
        lines.append(f"{len(blocks)} fixed questions, import-safe, in one file: {target}")
    if held:
        lines.append(f"Held back (not rechecked, worse than before, or changed since the recheck): {_examples(held, 10)}.")
    if described and how == "copy":
        # Beside each question, where the source keeps them; one already there only when the person asked for all.
        base = info["dir"] if os.path.isdir(info["dir"]) else os.path.dirname(info["dir"])
        put, kept = [], []
        for q in described.values():
            if not q.get("description") or (q.get("described") and info.get("describe") != "all"):
                kept.append(q["path"])
                continue
            target = os.path.join(base, *q["description"].split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(_description_target(folder, q), target)
            put.append(q["path"])
        if put:
            lines.append(f"Descriptions written beside their questions, NOT committed: {len(put)}.")
        if kept:
            lines.append(f"Descriptions left in {os.path.join(folder, 'descriptions')} (no place of their own, or "
                         f"one already there): {len(kept)}.")
    elif described:
        lines.append(f"{len(described)} descriptions, laid out as in the bank, in {os.path.join(folder, 'descriptions')}.")
    return "\n".join(lines) or "No fixed copy to write."


# --- one step, by name: the MCP tool and the command both call this --------------------------------------------

ACTIONS = ("start", "runs", "status", "check", "stop", "bank_view", "review_batches", "review_apply", "summary", "report",
           "finding", "working_copy", "recheck", "decide", "finish", "gaps_brief", "gaps_apply", "study", "study_apply", "judge", "judge_apply",
           # The bank organizer's groups (agents/review_groups.py), each group's sequence (agents/group_review.py),
           # and the fixes handed to a batch (agents/analysis_handover.py): Michele's design of 2026-12-01.
           "organize", "organize_apply", "groups", "group_review", "group_review_apply", "handover_preview", "handover")


def step(args: dict, client) -> str:
    """One step of an analysis, its arguments by name as the MCP tool `analyze` takes them."""
    action, run = args.get("action", ""), args.get("run", "")
    steps = {
        "start": lambda: start(args.get("bank", ""), args.get("path", ""), args.get("only") or [],
                               int(args.get("limit") or 0), int(args.get("max_seeds") or 0)),
        "runs": lambda: runs(),
        "status": lambda: where_it_stands(run),
        "check": lambda: check(run, int(args.get("wait") or 60), int(args.get("workers") or 0), every=bool(args.get("every"))),
        "stop": lambda: stop(run),
        "bank_view": lambda: bank_view(run),
        "review_batches": lambda: review_batches(run, int(args.get("size") or 0), args.get("describe") or "none"),
        "review_apply": lambda: review_apply(run, client, args.get("by", ""), int(args.get("count") or 10)),
        "summary": lambda: summary(run),
        "report": lambda: report(run),
        "finding": lambda: show_finding(run, args.get("finding", "")),
        "working_copy": lambda: working_copy(run, args.get("path", ""), bool(args.get("reset"))),
        "recheck": lambda: recheck(run, args.get("path", ""), client),
        "decide": lambda: decide(run, args.get("finding", ""), args.get("path", ""), args.get("choice", ""),
                                 args.get("note", "")),
        "finish": lambda: finish(run, args.get("how") or "list"),
        "gaps_brief": lambda: gaps_brief(run, args.get("outline", "")),
        "gaps_apply": lambda: gaps_apply(run),
        "judge": lambda: judge_brief(run),
        "judge_apply": lambda: judge_apply(run),
        "study": lambda: _study_module().study_brief(run, args.get("outline", "")),
        "study_apply": lambda: _study_module().study_apply(run),
        "organize": lambda: _groups_module().organizer_brief(run, args.get("outline", "")),
        "organize_apply": lambda: _groups_module().organizer_apply(run),
        "groups": lambda: _groups_step(run, args.get("text", "")),
        "group_review": lambda: _group_review_module().group_brief(run),
        "group_review_apply": lambda: _group_review_module().group_apply(run),
        "handover_preview": lambda: _handover_preview(run),
        "handover": lambda: _handover(run),
    }
    if action not in steps:
        raise AnalyzeError(f"analyze's action is one of: {', '.join(ACTIONS)}.")
    return steps[action]()


def _groups_module():
    from agents import review_groups
    return review_groups


def _group_review_module():
    from agents import group_review
    return group_review


def _study_module():
    from agents import teaching_study
    return teaching_study


def _groups_step(run: str, text: str) -> str:
    """The groups as text the person can edit; with `text`, their edited groups read and kept."""
    groups = _groups_module()
    if text.strip():
        return groups.set_groups_from_text(run, text)
    found = groups.load_groups(run)
    return groups.groups_text(found) if found else "No groups yet: `organize` first."


def _handover_preview(run: str) -> str:
    """The batch the fixes would become, to read before saying "Start fixing"; or why it can't be made here."""
    from agents import analysis_handover
    _, info = _load(run)
    why_not = analysis_handover.can_hand_over(info)
    preview = analysis_handover.batch_preview(run)
    return preview + (f"\n\nIt can't be handed over here: {why_not}" if why_not else "")


def _handover(run: str) -> str:
    """Only on the person's "Start fixing": the issue and its batch made (agents/analysis_handover.py)."""
    from agents import analysis_handover
    try:
        made = analysis_handover.hand_over(run)
    except ValueError as why:
        raise AnalyzeError(str(why)) from why
    return made.get("said", "") or f"Issue #{made.get('issue')} made, batch {made.get('batch')}."


def main(argv: Optional[list] = None) -> int:
    """
    The same steps as a command, for a Claude Code session in this repo without the plugin:
        python -m agents.bank_analysis start --bank calculus --only "*limits*"
        python -m agents.bank_analysis check --run <run>
    Every MCP argument is an option of the same name (`--only` may be given several times).
    """
    import argparse
    import sys
    parser = argparse.ArgumentParser(prog="python -m agents.bank_analysis",
                                     description="Analyze a set of STACK questions, a step at a time.")
    parser.add_argument("action", choices=ACTIONS + ("work",))
    for name in ("run", "bank", "path", "by", "finding", "note", "how", "describe", "choice", "outline", "text"):
        parser.add_argument(f"--{name}", default="")
    for name in ("limit", "count", "size", "wait", "workers", "max_seeds"):
        parser.add_argument(f"--{name}", type=int, default=0)
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--every", action="store_true")
    args = vars(parser.parse_args(argv))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # the findings quote STACK's words: arrows, ±
    from agents.stack_api_client import StackApiClient
    if args["action"] == "work":   # the background check's own process (`check` starts it)
        client = StackApiClient()
        work(args["run"], client, args["workers"], first_look=FIRST_LOOK)   # whatever was left of the first look, first
        if args["every"]:
            work(args["run"], client, args["workers"])
        return 0
    try:
        print(step(args, StackApiClient()))
    except AnalyzeError as problem:
        print(problem)
        return 1
    return 0


if __name__ == "__main__":
    # Through the module's own name: run as a script this file is `__main__`, and a refusal raised by the other parts
    # (agents.bank_analysis's AnalyzeError) would be another class, shown as a traceback instead of its sentence.
    from agents import bank_analysis as _this
    raise SystemExit(_this.main())


# --- the app's own calls (2026-12-01): the same steps, the model calls made by the app (for the analysis pipeline run
# from the app's chat; the skill hands them to the person's subagents) ---------------------------------------------
# The skill hands each batch to one of the person's subagents; the app makes the call itself, through its backend:
# the person's model choice for each agent (Settings > Assistants), their key, the cost log.

def ask_agent(agent: str, system: str, message: str) -> str:
    """One call to an analysis agent through the app's backend. AnalyzeError, before anything is billed, with no key."""
    from agents.agent_settings import live_settings
    from agents.api_keys import missing_key_message
    missing = missing_key_message(live_settings().get(agent).model)
    if missing:
        raise AnalyzeError(missing)
    from agents.backend_router import build_backend
    reply = build_backend(agent_name=agent).generate(system_prompt=system, user_message=message, agent_label=agent,
                                                     strip_code_fence=False)
    return getattr(reply, "text", "") or ""


def _model_of(agent: str) -> str:
    try:
        from agents.agent_settings import live_settings
        return live_settings().get(agent).model
    except Exception:  # noqa: BLE001 - only a label for the record
        return agent


def has_agent(agent: str) -> bool:
    """Whether the analysis pipeline has the marking judge, or the teaching reader: one without it (a person's older copy) works as before."""
    from agents import pipelines
    try:
        return agent in pipelines.analysis_pipeline(PIPELINE).agents
    except pipelines.PipelineProblem:
        return False


def read_in_app(run: str, client, describe: str = "none", ask=None, at_once: int = 0,
                home: Optional[str] = None) -> str:
    """
    The model's reading made by the app: the batches (review_batches), one call each, `at_once` at a time, each reply
    written where a subagent would write it, then review_apply over them all. A reply that doesn't read is asked
    once more, with what to fix. `at_once` 0: the pipeline's `readers_at_once`. Two questions a call: the waiting is
    the model's, so many short calls end sooner than a few long ones, and the page has something to show sooner
    (ten calls of four, four at once: 264 s for forty questions, 2026-12-29).
    """
    ask = ask or ask_agent
    at_once = at_once or pipeline_settings()["readers_at_once"] or READERS_AT_ONCE
    review_batches(run, size=2, describe=describe, home=home)
    folder, _ = _load(run, home)
    out = os.path.join(folder, "review")
    with open(os.path.join(out, "instructions.md"), encoding="utf-8") as f:
        rubric = f.read()
    batches = sorted(os.path.join(out, n) for n in os.listdir(out) if re.match(r"batch_\d+\.md$", n))

    by = _model_of(REVIEWER_AGENT)
    judge = ask if has_agent(JUDGE_AGENT) else None

    def one(batch: str) -> None:
        reply_path = reply_of(batch)
        if os.path.isfile(reply_path):
            return
        with open(batch, encoding="utf-8") as f:
            text = ask(REVIEWER_AGENT, rubric, f.read())
        with open(reply_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        # Graded as it comes: the page shows each question's findings, not all of them at the end.
        review_apply(run, client, by=by, count=10 ** 6, home=home, judge=judge, reply=reply_path)

    # Each call carries this chat's session, so it uses the person's model for the agent, as docs_reader and
    # students do; a bare pool thread would see the default session and its default model (tester D, 2026-12-04).
    with ThreadPoolExecutor(max_workers=max(1, at_once)) as pool:
        for future in [pool.submit(contextvars.copy_context().run, one, batch) for batch in batches]:
            future.result()
    said = review_apply(run, client, by=by, count=10 ** 6, home=home, judge=judge)
    said = f"{len(_jsonl(os.path.join(folder, 'review.jsonl')))} questions' answers graded in all. " + said
    retry_path = os.path.join(out, "retry.md")
    if os.path.isfile(retry_path) and open(retry_path, encoding="utf-8").read().strip():
        with open(retry_path, encoding="utf-8") as f:
            problems = f.read()
        keys = read_json(os.path.join(out, "keys.json"))
        wanted = {line.split(":", 1)[0].strip() for line in problems.splitlines() if line.strip()}
        blocks = []
        for batch in batches:
            text = open(batch, encoding="utf-8").read()
            for block in re.split(r"(?=^=== A\d+)", text, flags=re.M):
                key = re.match(r"=== (A\d+)", block)
                if key and key.group(1) in wanted and key.group(1) in keys:
                    blocks.append(block.strip())
        if blocks:
            again = ask(REVIEWER_AGENT, rubric, "\n\n".join(blocks) + "\n\nYOUR LAST REPLY TO THESE DIDN'T READ:\n" +
                        problems + "\nReply again, in the format asked.")
            with open(os.path.join(out, "reply_retry.md"), "w", encoding="utf-8", newline="\n") as f:
                f.write(again)
            said = review_apply(run, client, by=by, count=10 ** 6, home=home, judge=judge)
    return said


def gaps_in_app(run: str, outline: str = "", ask=None, home: Optional[str] = None) -> str:
    """What the set is missing, the calls made by the app: gaps_brief, one call a scope (the whole set, each group),
    gaps_apply."""
    ask = ask or ask_agent
    gaps_brief(run, outline, home=home)
    folder, _ = _load(run, home)
    out = os.path.join(folder, "gaps")
    with open(os.path.join(out, "instructions.md"), encoding="utf-8") as f:
        rubric = f.read()

    def one(scope: str) -> None:
        with open(os.path.join(out, f"scope_{scope}.md"), encoding="utf-8") as f:
            text = ask(GAPS_AGENT, rubric, f.read())
        with open(os.path.join(out, f"reply_{scope}.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for future in [pool.submit(contextvars.copy_context().run, one, scope) for scope, _group in _scopes(folder)]:
            future.result()
    return gaps_apply(run, home=home)