"""
A document of the teacher's (an exercise sheet, a chapter, notes) made into questions, on a page of its own
(Michele, 2026-12-29: "takes a text containing questions and produces quizzes").

Read first, written after. A small model reads the pages, several at a time, and lists what each gives; the list shows
as it is written. The teacher keeps what they want, corrects a line if the reading slipped, and only then each question
is written, tried on STACK and saved, all in ONE draft (agents/one_draft.py). Reading costs cents; writing, more.

CONTRACT
- begin(bank, material, wish, pages) -> the run's name; more(run, wish, pages): the same document asked again, its
  questions after the ones there. `wish`: "" is every exercise it has; anything else is what the teacher asks of it.
- go(run) carries on what a stop or a restart left; stop(run); alive(run). What was read stays read.
- keep_question(run, id, **changes), settle(run, **changes): the teacher's ticks and corrections, and the two choices for all.
- make(run, bank): writes the ticked ones not yet written; make_stop(run). view(run): what the page draws, at any moment.
"""

import contextvars
import io
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Callable, Optional

from agents import materials, printed_answer
from agents.whole_files import read_whole, replace_whole
from agents.written_list import DONE, FAILED, WrittenList

AGENT = "document_reader"
HOME_ENV = "STACKER_DOCUMENTS_HOME"
PAGES_A_CALL = 3        # few, so that the first questions show in seconds; the calls go side by side
PAGES_FOR_A_WISH = 24   # "ten questions on what it explains" must be read as a whole, or each piece gives ten
READERS_AT_ONCE = 8
MOST_PAGES = 60         # a whole book is asked for by its pages: nobody wants 900 questions, or their cost, by one press
RUNNING, STOPPED, WAITING = "running", "stopped", "waiting"

_lock = threading.Lock()
_threads: dict = {}
_stops: dict = {}
_writing = WrittenList("made.json", "document")


class DocumentError(ValueError):
    """What can't be done with this document, in words for the person."""


class _Stopped(Exception):
    pass


# --- the run's own file ------------------------------------------------------------------------------------------

def home() -> str:
    return (os.environ.get(HOME_ENV) or "").strip() or os.path.join(os.path.expanduser("~"), ".stacker", "documents")


def _folder(run: str) -> str:
    folder = os.path.join(home(), run)
    if not re.fullmatch(r"[\w-]+", run) or not os.path.isfile(os.path.join(folder, "run.json")):
        raise DocumentError("There's no such document being read.")
    return folder


def _read(folder: str) -> dict:
    return json.loads(read_whole(os.path.join(folder, "run.json")))


def _write(folder: str, state: dict) -> None:
    path = os.path.join(folder, "run.json")
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    replace_whole(path + ".new", path)


def _change(folder: str, change: Callable[[dict], None]) -> dict:
    with _lock:
        state = _read(folder)
        change(state)
        _write(folder, state)
        return state


def of_bank(run: str, bank: str) -> bool:
    return _read(_folder(run))["bank"] == bank


# --- starting it -------------------------------------------------------------------------------------------------

def begin(bank, material: str, wish: str = "", pages: str = "") -> str:
    found = materials.find_material(material, bank.path)
    data = {"bank": bank.name, "material": found.name, "created": datetime.now().isoformat(timespec="seconds"), "vary": True,
            "category": _category_from(found.filename), "total_pages": len(materials.pages_of(found, bank.path)), "parts": [], "questions": []}
    data["parts"] = _parts(data, wish, pages, 0)
    stem = re.sub(r"[^a-z0-9]+", "-", materials._folded(_named(found.filename)))[:40].strip("-") or "document"
    run = f"{stem}-{datetime.now():%Y%m%d-%H%M%S}"
    os.makedirs(os.path.join(home(), run))
    _write(os.path.join(home(), run), data)
    go(run, bank)
    return run


def more(run: str, bank, wish: str, pages: str = "") -> None:
    folder = _folder(run)

    def add(state: dict) -> None:
        state["parts"] += _parts(state, wish, pages, 1 + max(p["asked"] for p in state["parts"]))
    _change(folder, add)
    go(run, bank)


def _named(filename: str) -> str:
    return os.path.splitext(filename.rsplit("/", 1)[-1])[0]


def _category_from(filename: str) -> str:
    """The questions' folder in the bank, called as the document: they were one sheet, and are found together."""
    return " ".join(re.sub(r"[^\w]+", " ", _named(filename).replace("_", " ")).split())[:60]


def _parts(state: dict, wish: str, pages: str, asked: int) -> list:
    """The pages to read, a call each: [{id, asked, wish, first, last, state, said}], pages from 1."""
    total, wish = state["total_pages"], " ".join(wish.split())
    try:
        first, last = _range(pages, total)
    except ValueError as problem:
        raise DocumentError(str(problem)) from problem
    if last - first + 1 > MOST_PAGES:
        raise DocumentError(f"That is {last - first + 1} pages. Say which ones you want, up to {MOST_PAGES} at a time, such as {first}-{first + 9}.")
    each = PAGES_FOR_A_WISH if wish else PAGES_A_CALL
    return [{"id": f"{asked}-{n}", "asked": asked, "wish": wish, "first": start, "last": min(last, start + each - 1), "state": WAITING, "said": ""}
            for n, start in enumerate(range(first, last + 1, each))]


def _range(pages: str, total: int) -> tuple:
    said = pages.strip().replace(" ", "").replace("–", "-")
    if not said:
        return 1, max(1, total)
    match = re.fullmatch(r"(\d+)(?:-(\d+))?", said)
    if not match:
        raise ValueError(f"“{pages.strip()}” isn't a page or a range of pages, like 4 or 4-9.")
    first, last = int(match.group(1)), int(match.group(2) or match.group(1))
    if first < 1 or last < first or first > total:
        raise ValueError(f"The document has {total} page{'s' if total != 1 else ''}: pages {said} aren't in it.")
    return first, min(last, total)


# --- reading it --------------------------------------------------------------------------------------------------

def alive(run: str) -> bool:
    thread = _threads.get(run)
    return bool(thread and thread.is_alive())


def stop(run: str) -> None:
    if run in _stops:
        _stops[run].set()


def go(run: str, bank) -> None:
    folder = _folder(run)
    with _lock:
        if alive(run):
            return   # the reading going on takes the pages just added too
        stopping = _stops[run] = threading.Event()
        context = contextvars.copy_context()
        thread = _threads[run] = threading.Thread(target=context.run, args=(_all, run, folder, bank, stopping), daemon=True)
        thread.start()


def _all(run: str, folder: str, bank, stopping: threading.Event) -> None:
    from agents.run_context import use_run
    tried = set()
    with use_run("document", run_id=run), ThreadPoolExecutor(READERS_AT_ONCE, thread_name_prefix="read") as pool:
        while not stopping.is_set():
            left = [p for p in _read(folder)["parts"] if p["state"] != DONE and p["id"] not in tried]
            if not left:
                return
            tried |= {p["id"] for p in left}
            for future in [pool.submit(contextvars.copy_context().run, _part, folder, bank, part, stopping) for part in left]:
                future.result()


def _part(folder: str, bank, part: dict, stopping: threading.Event) -> None:
    from agents.live_thinking import hearing_the_answer

    def put(state: str, said: str = "") -> None:
        _change(folder, lambda kept: next(p for p in kept["parts"] if p["id"] == part["id"]).update(state=state, said=said))

    shown = [0.0, 0]   # when the list was last written from this answer, and how many it had

    def heard(answer: str) -> None:
        if stopping.is_set():
            raise _Stopped()
        if time.monotonic() - shown[0] < 0.7:
            return
        so_far = read_reply(answer[:max(0, answer.rfind("=== QUESTION"))])   # the last one is still being written
        shown[0] = time.monotonic()
        if len(so_far) > shown[1]:
            shown[1] = len(so_far)
            _listed(folder, part, so_far)
    if stopping.is_set():
        put(STOPPED)
        return
    put(RUNNING)
    try:
        message, files = _asked(folder, bank, part)
        with hearing_the_answer(heard):
            answer = ask(message, files)
        found = read_reply(answer)
        if not found and "NONE" not in answer:
            raise DocumentError("What the AI answered couldn't be read. Go on tries these pages again.")
        _listed(folder, part, found)
        put(DONE)
    except _Stopped:
        put(STOPPED)
    except Exception as problem:  # noqa: BLE001 - said on the page; the other pages go on
        put(FAILED, str(problem)[:300] or type(problem).__name__)


def ask(message: str, files: list) -> str:
    """One call to the reader. DocumentError, before anything is billed, with no key."""
    from agents.agent_settings import live_settings
    from agents.api_keys import missing_key_message
    from agents.backend_router import build_backend
    from agents.definitions import agent_prompt
    missing = missing_key_message(live_settings().get(AGENT).model)
    if missing:
        raise DocumentError(missing)
    reply = build_backend(agent_name=AGENT).generate(system_prompt=agent_prompt(AGENT), user_message=message, agent_label=AGENT,
                                                     strip_code_fence=False, images=files or None)
    return getattr(reply, "text", "") or ""


def _asked(folder: str, bank, part: dict) -> tuple:
    """The message for these pages, and the pages themselves when the model can look at them."""
    from agents.backend import PDF, ImageInput, reads_pdf
    state = _read(folder)
    found = materials.find_material(state["material"], bank.path)
    first, last, total = part["first"], part["last"], state["total_pages"]
    until = min(last + 1, total)   # an exercise may go on over the page
    same = [p for p in state["parts"] if p["asked"] == part["asked"]]
    lines = [f"The document: {_named(found.filename)}. Its pages {first} to {until}, of {total}. Yours: {first} to {last}."
             + (f" Page {until} is the extra page." if until > last else ""),
             f"What the teacher wants: {part['wish'] or 'every exercise on the pages.'}"]
    if part["wish"] and len(same) > 1:
        lines.append(f"The document is read in {len(same)} parts and this is one: give your share of what is asked.")
    before = [q["name"] for q in state["questions"] if q["part"].split("-")[0] != str(part["asked"])]
    if before:
        lines.append("Already listed, not to be repeated: " + "; ".join(before[:80]))
    if found.filename.lower().endswith(".pdf") and reads_pdf(AGENT):
        return "\n".join(lines), [ImageInput(data=pdf_slice(materials._bytes_of(found, bank.path), first, until), media_type=PDF)]
    pages = materials.pages_of(found, bank.path)[first - 1:until]
    if not any(page.strip() for page in pages):
        raise DocumentError("There is no text on these pages: they are pictures. A Claude model can read them (Settings, AI models).")
    return "\n".join(lines) + "\n\n" + "\n\n".join(f"--- Page {first + n} ---\n{page}" for n, page in enumerate(pages)), []


def pdf_slice(data: bytes, first: int, last: int) -> bytes:
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(data)).pages[first - 1:last]:
        writer.add_page(page)
    writer.compress_identical_objects()   # each page carries the whole book's fonts otherwise
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


_FIELD = re.compile(r"^\**(NAME|PLACE|LANGUAGE|FIT|STUDENT|TEXT|ANSWER)\**:\**[ \t]*", re.M)


def read_reply(answer: str) -> list:
    """The questions of an answer, [{name, place, page, language, fit, why, student, text, answer}]; one with no text is left out."""
    found = []
    for block in re.split(r"^=+ *QUESTION.*$", answer, flags=re.M)[1:]:
        marks = list(_FIELD.finditer(block))
        said: dict = {}
        for mark, after in zip(marks, marks[1:] + [None]):
            said.setdefault(mark.group(1), block[mark.end():after.start() if after else len(block)].strip())
        if not said.get("TEXT"):
            continue
        fit, _, why = said.get("FIT", "yes").partition("|")
        fit = next((word for word in ("partly", "no", "yes") if fit.strip().lower().startswith(word)), "yes")
        page = re.search(r"\bpage (\d+)", said.get("PLACE", ""), re.I)
        found.append({"name": " ".join(re.sub(r"\\[()]|\$", "", said.get("NAME", "")).split())[:90] or " ".join(said["TEXT"].split())[:60], "place": said.get("PLACE", ""),
                      "page": int(page.group(1)) if page else 0, "fit": fit, "why": why.strip(), "student": said.get("STUDENT", ""),
                      "text": said["TEXT"], "answer": said.get("ANSWER", ""),
                      "language": " ".join(said.get("LANGUAGE", "").split())[:30]})
    return found


def _same(one: dict, other: dict) -> bool:
    """The exercise on the extra page, read by both calls."""
    a, b = (re.sub(r"\W+", "", q["text"]).lower()[:80] for q in (one, other))
    return a == b or bool(a and b and (a.startswith(b) or b.startswith(a)) and one["place"] == other["place"])


def _listed(folder: str, part: dict, found: list) -> None:
    def change(state: dict) -> None:
        mine = {q["id"]: q for q in state["questions"] if q["part"] == part["id"]}
        others = [q for q in state["questions"] if q["part"] != part["id"]]
        for n, question in enumerate(found):
            name = f"{part['id']}-{n}"
            if name in mine or any(_same(question, q) for q in others):
                continue   # what the teacher changed meanwhile stays as they left it
            mine[name] = {"id": name, "part": part["id"], **question, "picked": question["fit"] != "no"}
        order = {p["id"]: n for n, p in enumerate(state["parts"])}
        state["questions"] = sorted(others + list(mine.values()), key=lambda q: (order[q["part"]], int(q["id"].rsplit("-", 1)[-1])))
    _change(folder, change)


# --- what the teacher decides ------------------------------------------------------------------------------------

_THEIRS = {"picked": bool, "name": str, "text": str, "student": str, "answer": str}


def keep_question(run: str, question: str, **changes) -> None:
    """`question` "*": all of them (a tick for all leaves out the ones the reader says can't be marked)."""
    changes = {k: _THEIRS[k](v) for k, v in changes.items() if v is not None}

    def change(state: dict) -> None:
        these = [q for q in state["questions"] if question in ("*", q["id"])]
        if not these:
            raise DocumentError("That question isn't in the list any more.")
        for q in these:
            q.update({**changes, "picked": changes.get("picked", q["picked"]) and not (question == "*" and q["fit"] == "no")})
            q["name"] = " ".join(q["name"].split()) or "Question"
    _change(_folder(run), change)


def settle(run: str, vary: Optional[bool] = None, category: Optional[str] = None) -> None:
    from agents.new_question import save_path_for
    if category is not None:
        save_path_for(category, "a.xml")   # ValueError in words
    _change(_folder(run), lambda state: state.update({k: v for k, v in (("vary", vary), ("category", category)) if v is not None}))


# --- writing them ------------------------------------------------------------------------------------------------

def request_for(question: dict, vary: bool) -> str:
    """What the Author is asked, from one line of the list."""
    lines = ["Make this exercise, from the teacher's document, into a STACK question. Keep its language, what it asks and how hard it is.",
             "Each student gets numbers of their own, of the same kind as the printed ones and as easy to work with." if vary
             else "Keep the printed numbers: no random values."]
    if question.get("language"):   # one came out in Italian from an English sheet: its example was (2026-12-29)
        lines.append(f"Write everything the student reads in {question['language']}, whatever language the examples you are given are in.")
    if question["student"]:
        lines.append(f"What the student enters: {question['student']}")
    if question["fit"] == "partly" and question["why"]:
        lines.append(f"Only a part can be marked by the computer: {question['why']}")
    lines.append(f"The exercise:\n{question['text']}")
    if question["answer"]:
        lines.append(f"The document's own answer, for the printed numbers (work it out yourself too):\n{question['answer']}")
    return "\n".join(lines)


def make(run: str, bank) -> None:
    from agents import guide_work
    from agents.one_draft import OneDraft
    folder = _folder(run)
    state, before = _read(folder), _writing.read(folder)
    done = {item["key"] for item in before["items"] if item["state"] == DONE}
    chosen = {q["id"]: q for q in state["questions"] if q["picked"] and q["id"] not in done}
    if not chosen:
        raise DocumentError("Nothing is ticked that isn't made already.")
    draft = OneDraft(bank, before["branch"])

    def write(line: dict) -> dict:
        question = chosen[line["key"]]
        result = guide_work._written(request_for(question, state["vary"]), bank, question["name"])
        if not result.succeeded:
            raise ValueError(guide_work.not_written_plainly(result))
        path, branch = draft.save(question["name"], state["category"], result.final_xml, f"From {_named(state['material'])}: {question['name']}")
        _writing.keep(folder, branch=branch)
        # With the numbers kept, the sheet's own answer can be marked too: the teacher may doubt it (T15, 2026-12-30).
        beside = {} if state["vary"] else printed_answer.compared(result.final_xml, question["answer"], guide_work._client())
        return {"file": path, "checked": ["Written, and its own tests pass"] + ([printed_answer.AGREES] if beside.get("agrees") else []),
                "said": beside.get("words", "")}
    try:
        _writing.start(run, folder, [{"key": q["id"], "title": q["name"], "file": "", "new": False} for q in chosen.values()], write)
    except RuntimeError as problem:
        raise DocumentError(str(problem)) from problem


make_stop = _writing.stop


# --- what the page shows -----------------------------------------------------------------------------------------

def view(run: str) -> dict:
    from agents.analysis_run import cost
    folder = _folder(run)
    going = alive(run)   # asked before the file is read: see analysis_run.view
    state = _read(folder)
    for part in state["parts"]:
        if part["state"] in (RUNNING, WAITING) and not going:
            part["state"] = STOPPED
    made = _writing.view(run, folder)
    written = {item["key"] for item in made["items"] if item["state"] == DONE}
    return {**state, "run": run, "name": _named(state["material"]), "running": going, "stopping": going and _stops[run].is_set(),
            "questions": [{**q, "made": q["id"] in written} for q in state["questions"]],
            "pages_read": sum(p["last"] - p["first"] + 1 for p in state["parts"] if p["state"] == DONE and p["asked"] == state["parts"][-1]["asked"]),
            "pages_asked": sum(p["last"] - p["first"] + 1 for p in state["parts"] if p["asked"] == state["parts"][-1]["asked"]),
            "to_make": sum(1 for q in state["questions"] if q["picked"] and q["id"] not in written),
            "making": made, "cost_usd": cost(run)}


def listing(bank: str) -> list:
    """This bank's documents read, newest first."""
    found = []
    for run in os.listdir(home()) if os.path.isdir(home()) else []:
        try:
            state = _read(_folder(run))
        except (DocumentError, OSError, ValueError):
            continue
        if state["bank"] == bank:
            made = _writing.view(run, _folder(run))
            found.append({"run": run, "name": _named(state["material"]), "material": state["material"], "created": state["created"],
                          "questions": len(state["questions"]), "running": alive(run),
                          # What In progress says of it while its questions are made, before their draft is there.
                          "making": made["running"], "written": sum(1 for i in made["items"] if i["state"] == DONE), "to_write": len(made["items"])})
    return sorted(found, key=lambda r: r["created"], reverse=True)
