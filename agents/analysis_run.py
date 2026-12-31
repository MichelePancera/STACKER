"""
An analysis that runs by itself, and what its page shows while it does (Michele, 2026-12-29: "we want to make analysis
pipeline actually useful and very complete").

Before, the Guide led an analysis step by step in the chat (check, organize, run the parts, ask for news, summary), and
the person read a long text at the end. Now one press starts it, the app runs the steps in their order, and the report
fills in on a page of its own (webapp/server/analysis_routes.py, pages/AnalysisPage.tsx). The engine is the same as the
`analyze` skill's (agents/bank_analysis.py): this module only runs it and arranges what it found.

THE CONTRACT
- begin(bank, only, ai, outline) -> the run's name. go(run): start it, or carry it on after a stop or a restart: what
  is done stays done. stop(run): nothing new starts (a call already sent comes back and is kept). alive(run).
- PARTS, in order: the free check on STACK, first on a few variants of each question so that something shows in
  seconds, then on every variant of those that passed; with `ai`, the groups, then side by side the reading of each question, the
  review of each group, and what is missing; then, with the groups reviewed, the whole set studied as teaching. One that fails says why and the others go on.
- view(run) -> what the page draws, at any moment. `fix`: STACK's own checks fail. `doubt`: an answer the reviewer calls
  right loses marks on STACK (or the opposite): what the marking did is certain, who is right is the person's to say.
  `better`: suggestions. The headline counts questions, each once, under the worst it has.
- An IMPROVE run (agents/improve.py) is the same on questions handed over one by one: only the parts one question needs,
  and what they find is ticked as each part ends.
- What the person picks is bank_analysis's decide(), and "Fix them" is analysis_handover's hand_over(), both as before.
"""

import contextlib
import contextvars
import datetime
import os
import re
import threading
import time
from typing import Callable, Optional

from agents import bank_analysis
from agents.whole_files import read_json, write_json

PARTS = ("check", "variants", "groups", "reading", "group_review", "missing", "teaching")
IMPROVE_PARTS = ("check", "variants", "reading")
WAITING, RUNNING, DONE, FAILED, STOPPED = "waiting", "running", "done", "failed", "stopped"
_STATE_FILE = "auto.json"

_lock = threading.Lock()
_threads: dict = {}   # run -> its thread
_named: dict = {}     # a run's folder -> its questions' names
_stops: dict = {}     # run -> the Event that stops it


class Stopped(Exception):
    """The person pressed Stop: no new call is made."""


# --- the run's own state -----------------------------------------------------------------------------------------

def _state(folder: str) -> dict:
    try:
        return read_json(os.path.join(folder, _STATE_FILE))
    except (OSError, ValueError):
        return {"ai": False, "outline": "", "parts": {}}


def _keep(folder: str, change: Callable[[dict], None]) -> dict:
    """The state changed and written whole, one writer at a time (four parts run side by side)."""
    with _lock:
        state = _state(folder)
        change(state)
        write_json(os.path.join(folder, _STATE_FILE), state)
        return state


def alive(run: str) -> bool:
    thread = _threads.get(run)
    return bool(thread and thread.is_alive())


def any_alive() -> bool:
    return any(thread.is_alive() for thread in list(_threads.values()))


# --- running it --------------------------------------------------------------------------------------------------

def begin(bank: str, only: Optional[list] = None, ai: bool = False, outline: str = "", given: Optional[list] = None,
          improve: Optional[dict] = None) -> str:
    """Choose the questions, and start. AnalyzeError in words when there is none. `given`, `improve`: agents/improve.py."""
    said = bank_analysis.start(bank=bank, only=only or [], given=given)
    run = re.search(r"Run `([^`]+)`", said).group(1)
    folder, _ = bank_analysis._load(run)
    _keep(folder, lambda s: s.update(ai=bool(ai), outline=outline.strip(), parts={}, improve=improve))
    go(run)
    return run


def go(run: str, ai: Optional[bool] = None, every: bool = False) -> None:
    """Start it, or carry it on; `ai`: the parts that use the person's AI wanted from now on; `every`: the other random variants too, which it tries only when asked."""
    folder, _ = bank_analysis._load(run)
    if ai is not None:
        _keep(folder, lambda s: s.update(ai=ai))
    with _lock:
        if alive(run):
            return
    if every:
        _keep(folder, lambda s: (s.update(every=True), s["parts"].pop("variants", None)))
    with _lock:
        if alive(run):
            return
        state = _state(folder)
        state["started"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")   # the page counts from here
        write_json(os.path.join(folder, _STATE_FILE), state)
        stop_event = _stops[run] = threading.Event()
        context = contextvars.copy_context()
        thread = _threads[run] = threading.Thread(target=context.run, args=(_all, run, folder, stop_event), daemon=True)
        thread.start()


def stop(run: str) -> None:
    bank_analysis._load(run)   # AnalyzeError for a run there isn't
    if run in _stops:
        _stops[run].set()


def _all(run: str, folder: str, stopping: threading.Event) -> None:
    from agents import improve
    from agents.run_context import use_run
    improving, ticking = bool(_state(folder).get("improve")), threading.Lock()

    def ask(agent: str, system: str, message: str) -> str:
        if stopping.is_set():
            raise Stopped()
        return bank_analysis.ask_agent(agent, system, message)

    def part(name: str, work: Callable[[], str]) -> None:
        if (_state(folder)["parts"].get(name) or {}).get("state") == DONE:
            return
        if stopping.is_set():
            _keep(folder, lambda s: s["parts"].update({name: {"state": STOPPED, "said": ""}}))
            return
        _keep(folder, lambda s: s["parts"].update({name: {"state": RUNNING, "said": ""}}))
        try:
            said, how = work() or "", DONE
            if stopping.is_set() and _left(folder, name):
                how = STOPPED
        except Stopped:
            said, how = "", STOPPED
        except bank_analysis.AnalyzeError as problem:
            said, how = str(problem), FAILED
        except Exception as problem:  # noqa: BLE001 - said on the page; the other parts go on
            from agents.run_status import reason_in_words
            said, how = reason_in_words(problem), FAILED
        if improving and name in IMPROVE_PARTS:
            with contextlib.suppress(bank_analysis.AnalyzeError), ticking:
                improve.tick(run)
        _keep(folder, lambda s: s["parts"].update({name: {"state": how, "said": said}}))

    def side_by_side(*parts) -> None:
        threads = [threading.Thread(target=contextvars.copy_context().run, args=(part, *p), daemon=True) for p in parts]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    def check() -> str:
        client = _client()
        bank_analysis.work(run, client, stopped=stopping.is_set, first_look=bank_analysis.FIRST_LOOK)
        return ""

    def every_variant() -> str:
        client = _client()
        bank_analysis.work(run, client, workers=_variants_at_once(client), stopped=stopping.is_set)
        return ""

    def on_stack() -> None:
        part("check", check)
        if _state(folder).get("every") and not _state(folder)["ai"]:
            part("variants", every_variant)

    def with_ai() -> None:
        if improving:
            part("reading", lambda: bank_analysis.read_in_app(run, _client(), ask=ask))
            return
        from agents import group_review, teaching_study
        from agents.analysis_chat import organize_in_app
        outline = _state(folder).get("outline", "")
        part("groups", lambda: organize_in_app(run, outline, ask=ask))
        side_by_side(("reading", lambda: bank_analysis.read_in_app(run, _client(), ask=ask)),
                     ("group_review", lambda: group_review.group_in_app(run, ask=ask)),
                     ("missing", lambda: bank_analysis.gaps_in_app(run, outline, ask=ask)))
        if bank_analysis.has_agent(teaching_study.STUDY_AGENT):
            part("teaching", lambda: teaching_study.study_in_app(run, outline, ask=ask))

    with use_run("analysis", run_id=run):   # every call's cost under this run's name in the journal
        checking = threading.Thread(target=contextvars.copy_context().run, args=(on_stack,), daemon=True)
        checking.start()
        # The AI's parts may be asked for while the check is on its way: they start then, beside it.
        while checking.is_alive() and not _state(folder)["ai"]:
            checking.join(0.3)
        if _state(folder)["ai"]:
            with_ai()
        checking.join()
        # With the AI, its answers are tried before the other variants: they say more, and both wait on STACK.
        if _state(folder).get("every"):
            part("variants", every_variant)


def _variants_at_once(client) -> int:
    """Questions tried on all their variants at once: half as many as usual, since the person goes on using their computer. On a shared server, one: two went no faster."""
    return max(1, bank_analysis.default_workers(getattr(client, "base_url", "")) // 2)


def _client():
    from agents.stack_api_client import StackApiClient
    return StackApiClient()


def _left(folder: str, part: str) -> bool:
    """Whether a stopped part of the check still has something to do."""
    info = read_json(os.path.join(folder, "run.json"))
    results = bank_analysis._results(folder)
    return (part == "check" and len(results) < len(info["questions"])
            or part == "variants" and bool(bank_analysis.left_to_try(info, results)))


# --- what the page shows -----------------------------------------------------------------------------------------

FIX, DOUBT, BETTER = "fix", "doubt", "better"


def _level(finding: dict) -> str:
    # A wrong answer told nothing is a suggestion; a fault the model only names stays one too: nobody checked it.
    return FIX if finding["real"] else DOUBT if finding["track"] == "tried" else BETTER


def _title(finding: dict) -> str:
    kind = re.sub(r"^(teaching|G[\d.]+): ", "", finding["kind"])
    # The reader names the rule that is broken, and a rule by itself reads as praise (T05's report, 2026-12-29).
    kind = "; ".join(_BROKEN.get(rule.strip().lower(), rule.strip()) for rule in kind.split(";"))
    return kind[:1].upper() + kind[1:]


_BROKEN = {"feedback names the mistake": "the feedback doesn't name the mistake", "worked solution follows the variant": "no worked solution that follows the variant",
           "randomisation changes the outcome": "the random numbers change little of what is asked", "one step a part": "one part asks for several steps",
           "clear wording": "the wording could be clearer", bank_analysis.COINCIDES: "a usual mistake gives the right answer on some variants", "faults the model names (not checked)": "other remarks by the AI, not checked"}


def _much_alike(one: str, other: str) -> bool:
    # Their first sentence: what follows is an example, and "Factorise a quadratic. Write x^2..." was listed beside "Factorise a quadratic into...".
    a, b = (set(re.findall(r"\w{4,}", re.split(r"[.:;]\s", text)[0].lower())) for text in (one, other))
    return bool(a and b) and len(a & b) / min(len(a), len(b)) >= 0.6


def _missing(folder: str, decided: dict) -> list:
    """What is missing, once each: a group's gap that says what the whole set's already said isn't said again."""
    kept = []
    for gap in sorted(bank_analysis._gaps(folder)["gaps"], key=lambda g: bool(g["group"])):
        if any(_much_alike(gap["what"], other["what"]) for other in kept):
            continue
        kept.append({"id": gap["id"], "what": gap["what"][:1].upper() + gap["what"][1:], "why": gap["why"], "group": gap["group"],
                     "similar": [f["title"] for f in gap.get("found", [])], "decision": decided.get((gap["id"], ""), "")})
    return kept


def _words(fix: int, doubt: int, better: int, fine: int, checked: int, total: int, fixed: int = 0, read: bool = True) -> str:
    if not checked:
        return "Nothing checked yet."
    parts = [f"{fix} to fix"] if fix else []
    parts += [f"{doubt} where a right answer may lose marks, or a wrong one get them"] if doubt else []
    parts += [f"{better} that could be better"] if better else []
    parts += [f"{fixed} put right in your draft"] if fixed else []
    parts += [f"{fine} good as {'it is' if fine == 1 else 'they are'}" if read else f"{fine} that {'passes' if fine == 1 else 'pass'} STACK's checks"] if fine else []
    lead = f"So far, of {checked} of {total}: " if checked < total else f"Of {total}: "
    return lead + ", ".join(parts) + "."


_ON_SEED = re.compile(r"\b(?:variant|seed) (\d+)\b", re.I)


def _seed_of(detail: str):
    """The variant a finding was seen on, so the question opens there: on another it may look right (blind tester, 2026-12-29)."""
    found = _ON_SEED.search(detail or "")
    return int(found.group(1)) if found else None


# For the saved report (analysis_report.py): what each part would have said.
PART_SAYS = {"check": "STACK's check of every question", "variants": "every random variant", "groups": "the questions by topic",
              "reading": "the answers the AI types into each question", "group_review": "the review of each group", "missing": "what is missing",
              "teaching": "the set as teaching"}


def question_title(info: dict, path: str) -> str:
    """The question's own name, else its file's, in words."""
    from agents.analysis_handover import _question_name
    return _question_name(info, path) or path.rpartition("/")[2].replace("_", " ")


def _titles(folder: str, info: dict) -> dict:
    """Every question's name, read once: a run's copies don't change, and a big bank's page asks every two seconds."""
    if folder not in _named:
        _named[folder] = {q["path"]: question_title(info, q["path"]) for q in info["questions"]}
    return _named[folder]


def question_file(path: str, info: dict) -> str:
    """The question's own .xml in the bank, as the app's pages name it."""
    known = next((q["file"] for q in info["questions"] if q["path"] == path and q.get("file")), "")
    if known:
        return known
    return f"{path}/{path.rsplit('/', 1)[-1]}.xml" if info.get("layout") == "native" else f"{path}.xml"


def _teaching(folder: str, names: dict, known: dict) -> Optional[dict]:
    """The study of the set as teaching for the page, or None while there is none (agents/teaching_study.py)."""
    from agents import teaching_study
    study = teaching_study.load_study(folder)
    if not study:
        return None
    return {"picture": study["picture"], "total": len(study["demand"]),
            "asks": [{"says": teaching_study.DEMAND_WORDS[kind], "n": n} for kind, n in teaching_study.demand_counts(study, every=True)],
            "mistakes": [{"what": m["what"], "answered": m["answered"], "told": m["told"], "where": [names.get(p, p) for p in m["paths"]]}
                         for m in study["mistakes"]],
            "strong": study["strong"], "learns": study["learns"],
            # With an id where it names its questions: the person can have the AI do it. The rest is theirs to do.
            "advice": [{"id": "", "decision": "", **known.get(teaching_study.advice_kind(a), {}), "kind": a["kind"], "what": a["what"],
                        "change": a["change"], "where": [names.get(p, p) for p in a["paths"]]} for a in study["advice"]]}


def cost(run: str) -> float:
    from agents.pipeline_usage_log import journal_totals_since
    return round(journal_totals_since("", run_id=run)[1], 3)


def _minutes_left(run: str, folder: str, left: int) -> Optional[int]:
    """How long the variants still to try take, from the ones already done; None until two are."""
    took = [r["seconds"] for r in bank_analysis._results(folder).values() if r.get("all_variants") and r.get("seconds")]
    if len(took) < 2 or not left:
        return None
    under_way = list(bank_analysis.now_checking.get(run, {}).values())
    minutes = sum(took) / len(took) * max(0.0, left - sum(under_way)) / max(1, len(under_way)) / 60
    return max(1, round(minutes))


def _more(info: dict, results: dict) -> Optional[dict]:
    """The questions tried on a few variants and not on all: {questions, tried, minutes}, for the person to ask for the rest.

    The time is worked out from what these questions took, where STACK was really asked: four variants go at once, so all of
    them take less than so many times two. The 28 of 2026-12-31 took 41 minutes on IDEMS's server; this says 36."""
    left = bank_analysis.left_to_try(info, results)
    if not left or any(q["path"] not in results for q in info["questions"]):
        return None
    client = _client()
    took = [r["seconds"] for r in results.values() if r.get("seconds") and r.get("first_look") and r.get("asked", 1)]
    each = sum(took) / len(took) if took else 20.0 if bank_analysis.is_shared(getattr(client, "base_url", "")) else 1.5
    seconds = 0.0
    for q in left:
        with open(q["xml"], encoding="utf-8", errors="replace") as f:
            seconds += each * max(1.0, (f.read().count("<deployedseed>") - bank_analysis.FIRST_LOOK) / 6)
    return {"questions": len(left), "tried": bank_analysis.FIRST_LOOK, "minutes": round(seconds / _variants_at_once(client) / 60)}


def _all_tried(info: dict, state: dict, results: dict) -> Optional[dict]:
    """
    What trying every variant came to, once it was asked for and done: {questions, variants, wrong}. The offer went away
    when it ended and nothing said how it went (T05, 2026-12-31).
    """
    whole = [q for q in info["questions"] if results.get(q["path"], {}).get("all_variants") and results[q["path"]]["level"] >= 0]
    if not state.get("every") or not whole or bank_analysis.left_to_try(info, results):
        return None
    from agents.stack_api_client import with_check_seeds
    variants = 0
    for q in whole:
        with open(q["xml"], encoding="utf-8", errors="replace") as f:
            # A random question with no variant of its own is tried on ten: "every random variant was tried: 0" (T48, 2026-12-31).
            variants += with_check_seeds(f.read()).count("<deployedseed>")
    return {"questions": len(whole), "variants": variants, "wrong": sum(1 for q in whole if results[q["path"]]["level"] >= 2)}


def _many(results: dict) -> int:
    return sum(1 for r in results.values() if r.get("first_look") or r.get("all_variants") or r.get("some_variants"))


def step(run: str, folder: str, info: dict, state: dict, results: dict) -> str:
    """
    Which step a run at work is at, the same words on its page and in In progress: "28 of 28 checked" over a run with
    a quarter of an hour to go read as finished (Michele, 2026-12-31). Once only the variants are left, the report is
    there to be read, and that is what matters to the person.
    """
    total, checked = len(info["questions"]), len(results)
    if checked < total:
        return f"Checking on STACK: {checked} of {total} so far"
    if state["ai"] and any((state["parts"].get(name) or {}).get("state", WAITING) in (WAITING, RUNNING)
                           for name in (IMPROVE_PARTS if state.get("improve") else PARTS)
                           if name not in ("check", "variants") and (name != "teaching" or bank_analysis.has_agent("teaching_reader"))):
        return "Still working: the AI is reading the questions"
    many = _many(results)
    left = len(bank_analysis.left_to_try(info, results))
    if not left or not state.get("every"):
        return "Finishing the report"
    return f"The report is ready. Trying every random variant: {many - left} of {many} questions done"


def view(run: str) -> dict:
    """The analysis as its page draws it now (the module docstring)."""
    from agents import analysis_fix, analysis_handover, analysis_report
    from agents.improve import changes_the_question
    folder, info = bank_analysis._load(run)
    # Asked before the files are read: a run that ends in between is shown running, and read again two seconds later.
    # The other way round its last part looked stopped, for good: the page asks no more of a run that isn't going.
    going = alive(run)
    state, results = _state(folder), bank_analysis._results(folder)
    names, titles, tried = bank_analysis.short_names(info), _titles(folder, info), {}
    good = set()   # the reader's 4 or 5: "works and teaches its point", or a small flaw
    for reading in bank_analysis._jsonl(os.path.join(folder, "review.jsonl")):
        if (reading.get("quality") or 0) >= 4:
            good.add(reading["path"])
        for t in reading.get("tries", []):
            if t.get("finding") and t.get("typed"):
                held = tried.setdefault((t["finding"], reading["path"]), [])
                if any(one["typed"] == ", ".join(t["typed"]) for one in held):
                    continue   # the same answer typed twice, with two reasons (T32, 2026-12-30)
                held.append(
                    {"typed": ", ".join(t["typed"]), "coincides": t["finding"] == bank_analysis.COINCIDES, "said": t["expected"], "why": t.get("why", ""), "full": t["full"],
                     "variants": t["variants"], "invalid": t["invalid"]})
    decided = {(d["finding"], d["path"]): d["choice"]
               for d in bank_analysis._jsonl(os.path.join(folder, "decisions.jsonl"))}
    listed, worst, settled = [], {}, {}
    rank = {FIX: 3, DOUBT: 2, BETTER: 1}
    advice = {}   # advice on the course is no remark on a question: it has its own place, and counts for none
    for finding in bank_analysis.findings(run):
        if finding["track"] == "study":
            choices = {decided.get((finding["id"], p), "") for p in finding["paths"]}
            advice[finding["kind"]] = {"id": finding["id"], "decision": choices.pop() if len(choices) == 1 else ""}
            continue
        if finding["track"] in ("group", "understanding"):
            continue   # a group's are under its group; "checks understanding: partly" is no finding to act on
        level = _level(finding)
        for path in finding["paths"]:
            choice = decided.get((finding["id"], path), "")
            settled[path] = settled.get(path) or choice == "fixed"
            if choice in ("fixed", "skipped"):
                continue   # put right in a draft, or the person says it is fine: no longer counted
            if finding["track"] == "teaching" and path in good:
                continue   # listed, not counted: a reader asked for ideas has one for every question (24 of 40, none fine)
            if rank[level] > rank.get(worst.get(path), 0):
                worst[path] = level
        listed.append({"id": finding["id"], "title": _title(finding), "level": level, "of_question": changes_the_question(finding), "questions": [
            {"path": p, "file": question_file(p, info), "name": titles[p], "where": p.rpartition("/")[0],
             "tried": tried.get((finding["kind"], p), []), "detail": analysis_report.everyday(bank_analysis.plain_words(finding["details"][p])),
             "seed": _seed_of(finding["details"][p]),
             "decision": decided.get((finding["id"], p), "")} for p in finding["paths"]]})
    counted = {level: sum(1 for w in worst.values() if w == level) for level in rank}
    unchecked = sum(1 for r in results.values() if r["level"] == -1)
    fixed = sum(1 for p, done in settled.items() if done and p not in worst)
    fine = max(0, sum(1 for p, r in results.items() if p not in worst and r["level"] != -1) - fixed)
    reviewed = bank_analysis._group_review(folder)
    # The questions with more variants than the first look tries; none, or not asked for, and that part has no line.
    many = _many(results)
    parts = []
    for name in IMPROVE_PARTS if state.get("improve") else PARTS if state["ai"] else PARTS[:2]:
        # An analysis from before the study, or a pipeline of the person's own without it: no line waiting for ever.
        if name == "teaching" and not state["parts"].get(name) and not (going and bank_analysis.has_agent("teaching_reader")):
            continue
        if name == "variants" and (not state.get("every") or len(results) == len(info["questions"]) and not many):
            continue
        now = state["parts"].get(name) or {"state": WAITING, "said": ""}
        # A part left running by a restart of the app isn't running: it waits for Go on.
        how = STOPPED if now["state"] in (RUNNING, WAITING) and not going else now["state"]
        parts.append({"id": name, "state": how, "said": now["said"] if how == FAILED else ""})
    handed = analysis_handover._read_json(os.path.join(folder, analysis_handover.HANDOVER_FILE), {})
    improving = state.get("improve")
    chosen = {item.get("path") or item["id"] for item in analysis_handover.fix_items(run)} if decided else set()
    shown = {
        "improve": improving and {"plans": [{"path": p, "name": titles.get(p, p), "state": how} for p, how in improving["plans"].items()],
                                  "drafts": improving["drafts"]},
        "run": run, "bank": info["name"], "only": info.get("only") or [], "created": info["created"], "started": state.get("started", ""),
        "total": len(info["questions"]), "checked": len(results), "unchecked": unchecked,
        "read": len(bank_analysis._jsonl(os.path.join(folder, "review.jsonl"))),
        "many_variants": many, "variants_left": len(bank_analysis.left_to_try(info, results)),
        "now": [{"name": titles[p], "share": share} for p, share in list(bank_analysis.now_checking.get(run, {}).items()) if p in titles] if going else [],
        "more": None if going else _more(info, results), "all_tried": None if going else _all_tried(info, state, results),
        "step": step(run, folder, info, state, results) if going else "",
        "minutes_left": _minutes_left(run, folder, len(bank_analysis.left_to_try(info, results))) if going and state.get("every") else None,
        "ai": state["ai"], "running": going, "stopping": going and _stops[run].is_set(), "parts": parts,
        "headline": _words(counted[FIX], counted[DOUBT], counted[BETTER], fine, len(results), len(info["questions"]), fixed,
                           bool(state["ai"]) and (state["parts"].get("reading") or {}).get("state") == DONE),
        "counts": {**counted, "fine": fine, "fixed": fixed}, "level_of": worst,
        "questions": [{"path": q["path"], "file": question_file(q["path"], info), "name": titles[q["path"]],
                       "where": q["path"].rpartition("/")[0], "checked": q["path"] in results} for q in info["questions"]],
        "findings": listed, "missing": _missing(folder, decided), "teaching": _teaching(folder, titles, advice),
        "groups": [{"id": g["id"], "title": g.get("title", ""), "goal": g.get("goal", ""), "kind": g.get("kind", ""),
                    "questions": [names.get(p, p) for p in g.get("paths", [])],
                    "works": (reviewed.get(g["id"]) or {}).get("ok", ""),
                    "issues": [{"what": i["what"], "change": i["change"]} for i in (reviewed.get(g["id"]) or {}).get("issues", [])]}
                   for g in bank_analysis.run_groups(folder)],
        "chosen": len(chosen | {p for p, how in (improving or {"plans": {}})["plans"].items() if how == "write"}),
        "cannot_fix_here": analysis_handover.can_hand_over(info),
        "handed_over": handed.get("issue") if handed.get("done") else None,
        "fixes": analysis_fix.view(run), "cost_usd": cost(run),
    }
    return {**shown, "conclusion": analysis_report.conclusion(shown)}


def listing(bank: str) -> list:
    """This bank's analyses, newest first: {run, created, total, checked, only, running, step, unfinished, improve, fixing}."""
    from agents import analysis_fix
    root, found = bank_analysis.analyze_home(), []
    for name in os.listdir(root) if os.path.isdir(root) else []:
        try:
            folder, info = bank_analysis._load(name)
        except (bank_analysis.AnalyzeError, OSError, ValueError):
            continue
        if info.get("kind") == "configured" and info.get("name") == bank:
            going, state, results = alive(name), _state(folder), bank_analysis._results(folder)
            unfinished = not going and any(p["state"] != DONE for p in state["parts"].values())
            found.append({"run": name, "created": info["created"], "total": len(info["questions"]),
                          "checked": len(results), "only": info.get("only") or [], "running": going,
                          "step": step(name, folder, info, state, results) if going else "", "unfinished": unfinished,
                          "improve": bool(state.get("improve")), "fixing": analysis_fix.alive(name)})
    return sorted(found, key=lambda r: r["created"], reverse=True)
