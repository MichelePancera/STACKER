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

import datetime
import fnmatch
import html
import json
import os
import re
import shutil
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REVIEWER_RUBRIC = os.path.join(PROJECT_ROOT, "definitions", "skills", "analyze", "reviewer.md")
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


def check_sorted(relative: str, xml_path: str, plan_path: str, client, bank_root: Optional[str] = None,
                 max_seeds: int = 0) -> dict:
    """
    check_one, with a grading finding that is only our house rule put at its own level (HOUSE_RULES). Kept apart
    from check_one, which writes 2 as it always has: the community banks' tools read its level from
    quality/results.jsonl (tools/build_community_bank.py, tools/community_duplicates.py).
    """
    record = check_one(relative, xml_path, plan_path, client, bank_root, own_tests_only=True, max_seeds=max_seeds)
    if record["level"] == 2 and all(_HOUSE_RULE.search(m) for m in record["failed"]):
        record["level"] = HOUSE_RULES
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


def default_workers(base_url: str = "") -> int:
    """
    Questions checked at once: up to 16 on a STACK-API on this computer (measured best, leaving the machine 4 CPUs),
    2 on anyone else's (Edinburgh's demo server is under-resourced on purpose; never flood a shared server).
    """
    if not base_url:
        from agents.stack_api_client import StackApiClient
        base_url = StackApiClient().base_url
    from urllib.parse import urlparse
    if (urlparse(base_url).hostname or "") not in ("localhost", "127.0.0.1", "::1"):
        return 2
    return max(2, min(16, (os.cpu_count() or 6) - 4))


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
    (r"^unchecked:", "not checked (STACK didn't answer)"),
]


def kind_of(message: str) -> str:
    for pattern, label in KINDS:
        if re.search(pattern, message):
            return label
    return "other: " + re.sub(r"\s+", " ", message).strip()[:70]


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
    with open(os.path.join(folder, "run.json"), encoding="utf-8") as f:
        return folder, json.load(f)


def _jsonl(path: str) -> list:
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _append(path: str, row: dict) -> None:
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _results(folder: str) -> dict:
    """path -> its latest check record."""
    return {r["path"]: r for r in _jsonl(os.path.join(folder, "results.jsonl"))}


def start(bank: str = "", path: str = "", only: Optional[list] = None, limit: int = 0, max_seeds: int = 0,
          home: Optional[str] = None) -> str:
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
    questions = select_questions(source, folder, only, limit)
    if not questions:
        shutil.rmtree(folder, ignore_errors=True)
        narrowed = f" matching {', '.join(only)}" if only else ""
        raise AnalyzeError(f"No STACK question found in {source['name']}{narrowed}.")
    info = {**source, "run": run, "only": only or [], "limit": limit, "max_seeds": max(0, int(max_seeds or 0)),
            "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "questions": [{"path": p, "xml": x, "plan": d} for p, x, d in questions]}
    mark_descriptions(source, info["questions"])
    with open(os.path.join(folder, "run.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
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


def work(run: str, client, workers: int = 0, home: Optional[str] = None) -> None:
    """
    Check every question of the run not checked yet, `workers` at once, until none is left: the background worker's
    job (`check` starts it), so the engine never waits for the chat. A record is written as each question ends.
    """
    folder, info = _load(run, home)
    results_path = os.path.join(folder, "results.jsonl")
    done = _results(folder)
    todo = [q for q in info["questions"] if q["path"] not in done]
    lock = threading.Lock()

    def one(q):
        record = check_sorted(q["path"], q["xml"], q["plan"], client, info.get("version_root") or None,
                              info.get("max_seeds") or 0)
        with lock:
            _append(results_path, record)

    with ThreadPoolExecutor(max_workers=max(1, workers or default_workers(getattr(client, "base_url", "")))) as pool:
        list(pool.map(one, todo))


def _worker_file(folder: str) -> str:
    return os.path.join(folder, "worker.json")


def _worker_alive(folder: str) -> bool:
    if not os.path.isfile(_worker_file(folder)):
        return False
    with open(_worker_file(folder), encoding="utf-8") as f:
        pid = json.load(f).get("pid", 0)
    from agents.question_bank import _process_alive
    return bool(pid) and _process_alive(pid)


def _spawn_worker(run: str, home: Optional[str], workers: int) -> int:
    """`work` in a process of its own, detached from this one: it goes on between the chat's calls. Its pid."""
    import subprocess
    import sys
    folder = _run_dir(run, home)
    env = dict(os.environ)
    if home:
        env[HOME_ENV] = home
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    with open(os.path.join(folder, "worker.log"), "a", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-m", "agents.bank_analysis", "work", "--run", run,
                                    "--workers", str(workers)], cwd=PROJECT_ROOT, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=log, creationflags=flags, start_new_session=os.name != "nt")
    return process.pid


def check(run: str, wait: int = 60, workers: int = 0, home: Optional[str] = None, spawn=None) -> str:
    """
    The check, in the background: starts the worker if none is running (`workers` at once, default_workers()), then
    waits up to `wait` seconds for a dozen more questions, and says what is new since the last call: how many checked,
    the real problems so far, each kind of finding seen for the first time, and the time left.
    """
    folder, info = _load(run, home)
    total = len(info["questions"])
    start_count = len(_results(folder))
    if start_count < total and not _worker_alive(folder):
        workers = workers or default_workers()
        pid = (spawn or _spawn_worker)(run, home, workers)
        with open(_worker_file(folder), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"pid": pid, "workers": workers, "started": time.time(), "checked_then": start_count}, f)
    deadline = time.time() + max(0, wait)
    while time.time() < deadline:
        checked = len(_results(folder))
        if checked >= total or checked - start_count >= 12 or not _worker_alive(folder):
            break
        time.sleep(2)
    return _news(folder, info)


def _news(folder: str, info: dict) -> str:
    """What the check found since the last time this was said (reported.json keeps where that was)."""
    reported_path = os.path.join(folder, "reported.json")
    reported = {"count": 0, "kinds": []}
    if os.path.isfile(reported_path):
        with open(reported_path, encoding="utf-8") as f:
            reported = json.load(f)
    rows = _jsonl(os.path.join(folder, "results.jsonl"))
    results = {r["path"]: r for r in rows}
    total, known = len(info["questions"]), set(reported["kinds"])
    lines = [f"{len(results)}/{total} checked. " + _tally(results.values())]
    for record in rows[reported["count"]:]:
        for label in kinds_of(record):
            if label not in known:
                known.add(label)
                lines.append(f"new: {label} (`{record['path']}`)")
    left = total - len(results)
    if left:
        if os.path.isfile(_worker_file(folder)):
            with open(_worker_file(folder), encoding="utf-8") as f:
                worker = json.load(f)
            done_since = len(results) - worker.get("checked_then", 0)
            if done_since > 0:
                each = (time.time() - worker["started"]) / done_since
                lines.append(f"About {_minutes(each * left)} left ({worker.get('workers')} at once).")
            if not _worker_alive(folder):
                lines.append("The check stopped before the end (see worker.log in the run's folder); `check` starts "
                             "it again where it stopped.")
    else:
        lines.append("Done. Next: `bank_view`, then the model's reading if the person wants it.")
    with open(reported_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"count": len(rows), "kinds": sorted(known)}, f)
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

    def listed(label, paths, note=""):
        if paths:
            shown = ", ".join(f"`{p}`" for p in paths[:3]) + (f" and {len(paths) - 3} more" if len(paths) > 3 else "")
            lines.append(f"- {label}: {len(paths)}{note}. E.g. {shown}.")

    if twins:
        lines.append(f"- near-duplicates (the same but for numbers): {len(twins)} groups. E.g. "
                     + "; ".join(" = ".join(f"`{p}`" for p in group[:3]) for group in twins[:2]) + ".")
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
    with open(REVIEWER_RUBRIC, encoding="utf-8") as f:
        rubric = f.read()
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(rubric + (_DESCRIBE_HEAD + DESCRIBE if describe != "none" else ""))
    done = {r["path"] for r in _jsonl(os.path.join(folder, "review.jsonl"))}
    wanted = [q for q in info["questions"] if q["path"] not in done]
    to_describe = sorted(q["path"] for q in wanted
                         if describe == "all" or (describe == "missing" and not q.get("described")))
    info["describe"] = describe
    with open(os.path.join(folder, "run.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "describe.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(to_describe, f, ensure_ascii=False, indent=1)
    keys = {f"A{n:04d}": q["path"] for n, q in enumerate(wanted, 1)}
    # No size given: split so up to READERS_AT_ONCE subagents read at once (8 questions: 8 batches of 1, not one
    # subagent alone; Michele, 2026-12-01: "cant this be parallelized?"). Same tokens, the rubric once a batch more.
    size = size or min(20, max(1, -(-len(keys) // READERS_AT_ONCE)))
    with open(os.path.join(out, "keys.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(keys, f, ensure_ascii=False, indent=1)
    by_path = {q["path"]: q for q in wanted}
    items, batches = list(keys.items()), []
    for number, first in enumerate(range(0, len(items), size), 1):
        name = os.path.join(out, f"batch_{number:02d}.md")
        blocks = []
        for key, path in items[first:first + size]:
            with open(by_path[path]["xml"], encoding="utf-8", errors="replace") as f:
                mark = "DESCRIBE: yes\n" if path in to_describe else ""
                blocks.append(f"=== {key}\n{mark}THE QUESTION ({path}):\n{_as_model_reads(f.read())}")
        with open(name, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(blocks) + "\n")
        batches.append(name)
    if not batches:
        return "Every question has been read already. Next: `review_apply` if replies are waiting, else `summary`."
    return (f"{len(items)} questions in {len(batches)} batches of up to {size}, in {out}"
            + (f"; {len(to_describe)} to describe" if to_describe else "") + ".\n"
            f"Rubric: {os.path.join(out, 'instructions.md')}\n"
            + "\n".join(f"- {b} -> {b.replace('batch_', 'reply_')}" for b in batches))


_BLOCK = re.compile(r"^=== (A\d+)[ \t]*$", re.M)
_LINE = re.compile(r"^(QUALITY|PROBLEMS|TRY|TEACHING|UNDERSTANDING)\s*\|(.*)$", re.M)


def read_reply(text: str) -> dict:
    """One question's reply as data, or ValueError saying what to fix (the reviewer is asked again)."""
    found = {"quality": None, "reason": "", "problems": [], "tries": [], "teaching": [], "understanding": None}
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
            if len(cells) < 2 or cells[1].lower() not in ("right", "wrong"):
                raise ValueError("a TRY line is `TRY | ans1=<answer>; ans2=<answer> | right or wrong | why`")
            answers = []
            for part in cells[0].split(";"):
                if "=" not in part:
                    raise ValueError(f"in a TRY line, `{part.strip()}` isn't `<input>=<answer>`")
                name, value = part.split("=", 1)
                answers.append((name.strip(), value.strip()))
            found["tries"].append({"answers": answers, "expected": cells[1].lower(),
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
    if found["quality"] is None:
        raise ValueError("the line `QUALITY | <1 to 5> | <a short reason>` is missing")
    if found["understanding"] is None:
        raise ValueError("the line `UNDERSTANDING | yes, partly or no | ...` is missing")
    return found


def try_answers(xml: str, tries: list, client) -> list:
    """
    Grade each proposed answer on every variant the check uses, the other boxes at their model answers. Each try
    comes back with `outcome` (what the engine did) and `finding` ("" when it behaves as it should):
    - "a right answer is marked wrong": expected right, short of full marks on some variant;
    - "a right answer is refused as invalid": expected right, the box refuses it;
    - "a wrong answer gets full marks": expected wrong, full marks from every tree that reads it on some variant;
    - "a wrong answer gets no feedback": expected wrong, marked down, and the branch it ends on says nothing.
    Answers are written in the question's own variable names (ans1=2*ta1), so they hold on every variant.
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
    for item in tries:
        given = dict(item["answers"])
        tried.append(Attempt(item.get("why") or "a reviewer's answer",
                             [(n, given.get(n, v)) for n, v in model_answers.items()]
                             + [(n, v) for n, v in given.items() if n not in model_answers], "author"))
    variables = model.question_variables.content if model.question_variables else ""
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
        typed = ", ".join(f"{name} typed as {value}" for name, value, _, _ in per_seed[0][0] if name in names)
        outcome = typed + ": " + ("refused as invalid" if invalid else
                   f"full marks on all {len(per_seed)} variants" if not short_somewhere else
                   f"short of full marks on {sum(1 for s in scores if any(x is None or x < 1.0 for x in s))} "
                   f"of {len(per_seed)} variants, ending at {', '.join(sorted(n for n in notes if n)) or 'no note'}")
        finding = ""
        if item["expected"] == "right":
            finding = ("a right answer is refused as invalid" if invalid else
                       "a right answer is marked wrong" if short_somewhere else "")
        elif not invalid:
            if full_somewhere:
                finding = "a wrong answer gets full marks"
            elif looked_at and not any(feedback for feedback, _, _ in looked_at):
                finding = "a wrong answer gets no feedback"
        graded.append(dict(item, outcome=outcome, finding=finding))
    return graded


def _dismissed_path(info: dict, home: Optional[str]) -> str:
    return os.path.join(home or analyze_home(), "_not_for_this_course", _slug(info["name"]).lower() + ".json")


def _dismissed(info: dict, home: Optional[str]) -> list:
    path = _dismissed_path(info, home)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def review_apply(run: str, client, by: str = "", count: int = 10, home: Optional[str] = None) -> str:
    """
    Read the subagents' replies, grade every answer they proposed (try_answers), and keep each question's reading in
    review.jsonl. A reply that doesn't follow the rubric is listed to ask again; teaching suggestions the person
    said are not for this course are dropped.
    """
    folder, info = _load(run, home)
    out = os.path.join(folder, "review")
    keys_path = os.path.join(out, "keys.json")
    if not os.path.isfile(keys_path):
        raise AnalyzeError("No batches were written for this run: `review_batches` first.")
    with open(keys_path, encoding="utf-8") as f:
        keys = json.load(f)
    replies = {}
    for name in sorted(os.listdir(out)):
        if name.startswith("reply_") and name.endswith(".md"):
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
    for key, reply in waiting:
        if kept >= max(1, count):
            break   # a few a call, as `check`: each call is a progress line in the chat
        path = keys.get(key)
        try:
            reading = read_reply(reply)
        except ValueError as why:
            refused[key] = f"{path}: {why}"
            continue
        with open(by_path[path]["xml"], encoding="utf-8") as f:
            xml = f.read()
        if path in to_describe:
            from agents.question_description import description_in
            try:
                description = description_in(reply, _as_model_reads(xml),
                                             r"^(QUALITY|PROBLEMS|TRY|TEACHING|UNDERSTANDING)\s*\|")
            except ValueError as why:
                refused[key] = f"{path}: its description: {why}"
                continue
            reading["description_file"] = write_description(folder, by_path[path], description, by)
            described += 1
        try:
            reading["tries"] = try_answers(xml, reading["tries"][:4], client)
        except Exception as error:  # noqa: BLE001 - a question the engine can't take keeps its reading, ungraded
            reading["tries"] = [dict(t, outcome=f"not graded: {type(error).__name__}", finding="")
                                for t in reading["tries"]]
        reading["teaching"] = [t for t in reading["teaching"][:3] if t["rule"].lower() not in dismissed]
        checked_findings.update(t["finding"] for t in reading["tries"] if t["finding"])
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


# --- stage 5: the report for the chat ---------------------------------------------------------------------------

def _examples(paths: list, n: int = 3) -> str:
    return ", ".join(f"`{p}`" for p in paths[:n]) + (f" and {len(paths) - n} more" if len(paths) > n else "")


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
                feedback_only = t["finding"] == "a wrong answer gets no feedback"
                add("teaching" if feedback_only else "tried", t["finding"], path,
                    f"{answers} (the reviewer: {t['expected']}{', ' + t['why'] if t.get('why') else ''}): "
                    f"{t['outcome']}", weight=0.5 if feedback_only else 1.2)
        if reading.get("problems") and (reading.get("quality") or 5) <= 3:
            add("model", "faults the model names (not checked)", path,
                f"scored {reading['quality']}: " + "; ".join(reading["problems"]), weight=0.9)
        for t in reading.get("teaching", []):
            add("teaching", "teaching: " + (t["rule"] or "suggestion"), path,
                f"\"{t['quote'][:120]}\": {t['suggestion']}", weight=0.4)
        u = reading.get("understanding") or {}
        if u.get("verdict") in ("no", "partly"):
            add("understanding", f"checks understanding: {u['verdict']}", path, u.get("text", ""),
                weight=0.3 if u["verdict"] == "no" else 0.2)
    order = sorted(groups.values(), key=lambda g: (-g["real"], -g["weight"], -len(g["paths"]), g["kind"]))
    listed = []
    for number, group in enumerate(order, 1):
        listed.append({"id": f"F{number}", "kind": group["kind"], "track": group["track"], "real": group["real"],
                       "paths": group["paths"], "example": group["paths"][0],
                       "detail": group["details"][group["paths"][0]], "details": group["details"]})
    if write:
        with open(os.path.join(folder, "findings.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(listed, f, ensure_ascii=False, indent=1)
    return listed


def summary(run: str, home: Optional[str] = None) -> str:
    """The report for the chat: the headline, then the findings by kind, worst first, one example each."""
    folder, info = _load(run, home)
    results = _results(folder)
    total = len(info["questions"])
    if not results:
        return f"Nothing checked yet in `{run}`: `check` first."
    counts = Counter(r["level"] for r in results.values())
    real = counts.get(3, 0) + counts.get(2, 0)
    lines = [f"**{info['name']}**: {len(results)} of {total} questions checked on STACK.",
             f"**Real problems: {real} of {len(results)}** (fail STACK's checks {counts.get(3, 0)}, grading "
             f"{counts.get(2, 0)}). Not counted: house rule only {counts.get(HOUSE_RULES, 0)}, warnings only "
             f"{counts.get(1, 0)}; clean {counts.get(0, 0)}."]
    if counts.get(-1):
        lines.append(f"{counts[-1]} not checked: STACK didn't answer.")
    listed = findings(run, home)
    sections = [("Fix first (counted)", lambda f: f["real"]),
                ("Found by trying the reviewer's answers (graded on STACK; is the answer really right? you judge; "
                 "not counted)", lambda f: f["track"] == "tried"),
                ("Warnings (not counted)", lambda f: not f["real"] and f["track"] == "check"),
                ("The model's view, not checked (not counted)", lambda f: f["track"] == "model"),
                ("Teaching (not counted)", lambda f: f["track"] == "teaching"),
                ("Checks understanding? (not counted)", lambda f: f["track"] == "understanding")]
    for title, belongs in sections:
        group = [f for f in listed if belongs(f)]
        if not group:
            continue
        lines += ["", f"**{title}**"]
        for f in group[:8]:
            lines.append(f"- {f['id']} {f['kind']}: {len(f['paths'])}. E.g. `{f['example']}`: {f['detail'][:220]}")
        if len(group) > 8:
            lines.append(f"- and {len(group) - 8} more kinds (`findings` lists them all).")
    review = _jsonl(os.path.join(folder, "review.jsonl"))
    if review:
        verdicts = Counter((r.get("understanding") or {}).get("verdict", "?") for r in review)
        lines.append(f"\nRead by the model: {len(review)}. Checks understanding, not only a computed answer: yes "
                     f"{verdicts.get('yes', 0)}, partly {verdicts.get('partly', 0)}, no {verdicts.get('no', 0)}.")
    written = [r for r in review if r.get("description_file")]
    if written:
        lines.append(f"Descriptions written: {len(written)}, in {os.path.join(folder, 'descriptions')} "
                     "(laid out as in the bank; `finish` says where they can go).")
    view = os.path.join(folder, "bank_view.md")
    if os.path.isfile(view):
        with open(view, encoding="utf-8") as f:
            lines += ["", f.read().strip()]
    return "\n".join(lines)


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


CHOICES = ("fixed", "skipped", "later", "not_for_this_course")


def decide(run: str, finding_id: str, path: str, choice: str, note: str = "", home: Optional[str] = None) -> str:
    """
    The person's decision on one finding for one question (path "*" for all its questions). "not_for_this_course"
    on a teaching suggestion is remembered for the bank: later runs drop suggestions under the same rule.
    """
    folder, info = _load(run, home)
    if choice not in CHOICES:
        raise AnalyzeError(f"A decision is one of: {', '.join(CHOICES)}.")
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
            with open(target, "w", encoding="utf-8", newline="\n") as f:
                json.dump(dismissed + [rule], f, ensure_ascii=False, indent=1)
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
    if how not in ("copy", "export"):
        raise AnalyzeError("`finish` takes how = list, export, copy or replies.")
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

ACTIONS = ("start", "runs", "status", "check", "stop", "bank_view", "review_batches", "review_apply", "summary", "finding",
           "working_copy", "recheck", "decide", "finish")


def step(args: dict, client) -> str:
    """One step of an analysis, its arguments by name as the MCP tool `analyze` takes them."""
    action, run = args.get("action", ""), args.get("run", "")
    steps = {
        "start": lambda: start(args.get("bank", ""), args.get("path", ""), args.get("only") or [],
                               int(args.get("limit") or 0), int(args.get("max_seeds") or 0)),
        "runs": lambda: runs(),
        "status": lambda: where_it_stands(run),
        "check": lambda: check(run, int(args.get("wait") or 60), int(args.get("workers") or 0)),
        "stop": lambda: stop(run),
        "bank_view": lambda: bank_view(run),
        "review_batches": lambda: review_batches(run, int(args.get("size") or 0), args.get("describe") or "none"),
        "review_apply": lambda: review_apply(run, client, args.get("by", ""), int(args.get("count") or 10)),
        "summary": lambda: summary(run),
        "finding": lambda: show_finding(run, args.get("finding", "")),
        "working_copy": lambda: working_copy(run, args.get("path", ""), bool(args.get("reset"))),
        "recheck": lambda: recheck(run, args.get("path", ""), client),
        "decide": lambda: decide(run, args.get("finding", ""), args.get("path", ""), args.get("choice", ""),
                                 args.get("note", "")),
        "finish": lambda: finish(run, args.get("how") or "list"),
    }
    if action not in steps:
        raise AnalyzeError(f"analyze's action is one of: {', '.join(ACTIONS)}.")
    return steps[action]()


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
    for name in ("run", "bank", "path", "by", "finding", "note", "how", "describe", "choice"):
        parser.add_argument(f"--{name}", default="")
    for name in ("limit", "count", "size", "wait", "workers", "max_seeds"):
        parser.add_argument(f"--{name}", type=int, default=0)
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--reset", action="store_true")
    args = vars(parser.parse_args(argv))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # the findings quote STACK's words: arrows, ±
    from agents.stack_api_client import StackApiClient
    if args["action"] == "work":   # the background check's own process (`check` starts it)
        work(args["run"], StackApiClient(), args["workers"])
        return 0
    try:
        print(step(args, StackApiClient()))
    except AnalyzeError as problem:
        print(problem)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
