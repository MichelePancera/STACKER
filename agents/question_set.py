"""
A set of questions made together, on one page (Michele, 2026-12-29: "migliora i batch più che puoi"). A batch used to be
an issue, a list agreed with the Coordinator, and a Planner, a plan and a review for each question: testers met three
assistants, the same plan several times, and no way back. Here the teacher says what they want once; one small call lists
the questions; each is written at once, a few side by side, all in ONE draft (agents/one_draft.py). Then ONE box takes
anything they say, of one question or of all. The batch of an issue (agents/batch.py) stays for work shared with colleagues.

CONTRACT. A run is a folder with run.json and every version of every question.
- begin(bank, wish, category, deep) -> the run's name: the list, then the writing. `deep`: the list waits for the teacher,
  and practice students try each question, whose marking is put right once if they doubt it. begin_with(...): the list is known already.
- say(run, bank, words, about): the box. The `set_editor` agent answers in one call (read_reply); this code does what it says.
- write(run, bank): what is listed or failed. try_them(run, bank, id), mend(run, bank, id): the practice students, and
  what they found put right. stop(run): what is being written is finished, nothing else starts.
- leave_out(run, bank, id, out), order(run, ids), describe(run, id, name, asks), back_to(run, bank, id, n): the teacher's own hands, no AI.
- read_again(run, bank): what was changed by hand in the draft since, for the page when it opens. described(run, bank): the set in words, for the Guide.
- alone(run, bank, id): one question in a draft of its own (its `alone`), to go into the bank by itself; its later changes too.
- added(run, id): its draft went into the bank, or that question's. question(run, bank, id, n) -> its XML. A change made by hand in the editor becomes a version here before anything touches it.
- view(run): what the page draws, at any moment. listing(bank): the sets of a bank, newest first.
"""

import contextlib
import contextvars
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from types import SimpleNamespace
from typing import Callable, Optional

from agents.whole_files import read_whole, replace_whole

AGENT = "set_editor"
FIRST = -1   # "after" of a question that comes before the others
HOME_ENV = "STACKER_SETS_HOME"
AT_ONCE = 4             # as agents/written_list.py: the wait is the AI's, not this computer's
WRITTEN_UNASKED = 12    # a longer list waits for the teacher: nobody wants 40 questions, or their cost, by one sentence
MOST = 60
USUAL_SECONDS = 45      # one question, until this set has times of its own
LISTED, WAITING, WRITING, TRYING, READY, FAILED = "listed", "waiting", "writing", "trying", "ready", "failed"
AT_WORK = (WAITING, WRITING, TRYING)

_lock = threading.RLock()
_works: dict = {}


class SetError(ValueError):
    """What can't be done with this set, in words for the person."""


class DidNotPass(ValueError):
    """A change STACK refused, with what it was, so that one click tries it again."""

    def __init__(self, said: str, words: str, what: str, detail: str = ""):
        super().__init__(said)
        self.again, self.detail = {"words": words, "what": what}, " ".join(detail.split())[:3000]


class Refused(ValueError):
    """`detail`: what STACK or the build said of it, in their own words, shown folded away under ours."""
    def __init__(self, said: str, detail: str):
        super().__init__(said)
        self.detail = " ".join(detail.split())[:3000]


class NotWritten(ValueError):
    """There is no question to do this to: its writing failed, and its card goes on saying why."""


class NothingToChange(ValueError):
    """The question is as it was asked to be already: said on its card, and no failure."""


# --- the run's own folder ----------------------------------------------------------------------------------------

def home() -> str:
    return (os.environ.get(HOME_ENV) or "").strip() or os.path.join(os.path.expanduser("~"), ".stacker", "sets")


def _folder(run: str) -> str:
    folder = os.path.join(home(), run)
    if not re.fullmatch(r"[\w-]+", run) or not os.path.isfile(os.path.join(folder, "run.json")):
        raise SetError("There's no such set of questions.")
    return folder


def _read(run: str) -> dict:
    return json.loads(read_whole(os.path.join(_folder(run), "run.json")))


def _write_file(path: str, text: str) -> None:
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    replace_whole(path + ".new", path)


def _change(run: str, change: Callable[[dict], None]) -> dict:
    with _lock:
        state = _read(run)
        change(state)
        _write_file(os.path.join(_folder(run), "run.json"), json.dumps(state, ensure_ascii=False, indent=1))
        return state


def _of(state: dict, question: str) -> dict:
    found = next((q for q in state["questions"] if q["id"] == question), None)
    if found is None:
        raise SetError("That question isn't in the set any more.")
    return found


def _put(run: str, question: str, **said) -> None:
    _change(run, lambda state: _of(state, question).update(said))


def of_bank(run: str, bank: str) -> bool:
    return _read(run)["bank"] == bank


# --- the versions of a question ----------------------------------------------------------------------------------

def _version_file(run: str, question: str, n: int) -> str:
    return os.path.join(_folder(run), f"{question}.{n}.xml")


def _xml(run: str, q: dict, n: int = 0) -> str:
    if not q["versions"] or not 0 <= n <= len(q["versions"]):
        raise SetError("It isn't written yet.")
    return read_whole(_version_file(run, q["id"], n or q["now"]))


def _text(xml: str) -> str:
    """What a question's card shows of it."""
    return _whole_text(xml)[:1200]


def _whole_text(xml: str) -> str:
    """The question as a student reads it on one variant; "" when STACK can't say."""
    from agents import guide_work
    from agents.review_checks import _as_text
    with contextlib.suppress(Exception):   # only to read the set at a glance
        data, error = guide_work._client().render(xml)
        if error is None:
            return _read_at_a_glance(_as_text((data or {}).get("questionrender", "")))
    return ""


def _read_at_a_glance(text: str) -> str:
    """The rendered text for a card: a blank for each answer box, no tags, no braces STACK put round a whole value."""
    text = re.sub(r"\[\[\s*input:[^\]]*\]\]", "____", text)
    text = re.sub(r"\[\[\s*(?:validation|feedback):[^\]]*\]\]", "", text)
    text = re.sub(r"(?<![\w}^_\\])\{([^{}]*)\}", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\n\s*\n\s*", "\n", text)).strip()


def _others(xml: str, shown: str) -> list:
    """What stands in other variants where the first formula that differs stands in `shown`, up to three: a teacher who sees one variant asks for numbers that change (T08, 2026-12-31)."""
    from agents.stack_api_client import _DEPLOYED_SEED
    from agents.seed_choice import with_deployed_seeds
    seeds = _DEPLOYED_SEED.findall(xml)[1:6]
    mine, found = _FORMULA.findall(shown), []
    if not mine or not seeds:
        return []
    with ThreadPoolExecutor(4) as pool:
        texts = [_FORMULA.findall(text) for text in pool.map(lambda seed: _whole_text(with_deployed_seeds(xml, [seed])), seeds)]
    texts = [formulas for formulas in texts if len(formulas) == len(mine)]
    place = next((i for i in range(len(mine)) if any(formulas[i] != mine[i] for formulas in texts)), None)
    if place is not None:
        found = [one for one in dict.fromkeys(formulas[place] for formulas in texts) if one != mine[place] and len(one) < 200]
    return found[:3]


_FORMULA = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]", re.S)


def _add_version(run: str, question: str, xml: str, what: str, changed: str = "", **said) -> None:
    text = _text(xml)
    others = _others(xml, text)

    def add(state: dict) -> None:
        q = _of(state, question)
        n = len(q["versions"]) + 1
        _write_file(_version_file(run, question, n), xml)
        q["versions"].append({"n": n, "from": q["now"], "what": what, "changed": changed[:8000], "text": text, "others": others, "asks": said.get("asks", q["asks"]),
                              "at": datetime.now().isoformat(timespec="seconds")})
        q.update({"now": n, **said})
    _change(run, add)


def _changed(old: str, new: str) -> str:
    from agents.human_edit import describe_fields_change, fields_text_from_xml
    return describe_fields_change(fields_text_from_xml(old), fields_text_from_xml(new))


def _place(run: str, q: dict, bank, fetch: bool = True):
    """Where the question is written now: this set's draft, else the bank or another draft of it. None: nowhere any more."""
    from agents import guide_work
    from agents.human_edit import SaveTarget, _xml_at_ref
    from agents.question_bank import questions_changed_on_branch
    if not q["file"]:
        return None
    mine = _read(run)["branch"]
    if mine:   # nearly always here: one branch asked for, not every draft of the bank
        with contextlib.suppress(RuntimeError, ValueError, OSError):
            if q["file"] in questions_changed_on_branch(mine, bank_root=bank.path, layout=bank.layout, fetch=fetch):
                return SaveTarget(branch_name=mine, current_xml=_xml_at_ref(f"origin/{mine}", q["file"], bank.path, bank.layout))
    return next((p for p in guide_work._places(q["file"], "", bank) if p.current_xml.strip()), None)


def _by_hand(run: str, question: str, bank, fetch: bool = True) -> dict:
    """The question, once what was changed by hand in its draft is a version like the others."""
    # One at a time: the page asked twice at once, made two versions of one change, and "Undo the last change" undid nothing (T08, 2026-12-31).
    with _work(run).noticing:
        q = _of(_read(run), question)
        place = _place(run, q, bank, fetch) if q["versions"] and not q["out"] else None
        if place:
            old = _xml(run, q)
            if place.current_xml.strip() != old.strip():
                changed = _changed(old, place.current_xml)
                if changed:
                    _add_version(run, question, place.current_xml, "Changed by hand", changed)
                    q = _of(_read(run), question)
        return q


def read_again(run: str, bank) -> None:
    """The set's draft looked at once, so a change made in the editor shows as soon as the page opens (T08, 2026-12-29)."""
    from agents.question_bank import questions_changed_on_branch
    state = _read(run)
    if not state["branch"] or alive(run):   # what works on a question looks at its draft itself
        return
    with contextlib.suppress(RuntimeError, ValueError, OSError):   # no draft any more, or no network: the set as it is known
        held = questions_changed_on_branch(state["branch"], bank_root=bank.path, layout=bank.layout)
        for q in _in_set(state):
            if q["file"] in held:
                _by_hand(run, q["id"], bank, fetch=False)


# --- what goes on in a run ---------------------------------------------------------------------------------------

class _Work:
    """The threads of one run, and what is known only while they work."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(AT_ONCE, thread_name_prefix="set")
        self.talking = ThreadPoolExecutor(1, thread_name_prefix="set-say")   # what the teacher says is heard at once, and in order
        self.busy, self.stopping, self.draft = 0, threading.Event(), None
        self.halting = False        # Stop was pressed, and what was being written is being finished
        self.saving = threading.RLock()
        self.noticing = threading.Lock()   # a change made by hand is noticed once
        self.questions: dict = {}   # id -> its lock: two changes to one question follow each other
        self.doing: dict = {}       # id -> {"said", "look"} while it is written


def _work(run: str) -> _Work:
    with _lock:
        return _works.setdefault(run, _Work())


def alive(run: str) -> bool:
    return run in _works and _works[run].busy > 0


def stop(run: str) -> None:
    work = _work(_folder(run) and run)
    with _lock:
        work.stopping.set()
        work.stopping, work.halting = threading.Event(), work.busy > 0   # the new one: for what is asked after this


def _start(run: str, act: Callable, *args, talking: bool = False) -> None:
    from agents.run_context import use_run
    work = _work(run)
    with _lock:
        if not work.busy:
            work.draft = None   # the last one may be in the bank, or discarded, by now
        work.busy, work.halting = work.busy + 1, False
        stopping = work.stopping

    def go() -> None:
        try:
            with use_run("question set", run_id=run):
                act(run, *args, stopping)
        finally:
            with _lock:
                work.busy -= 1
    (work.talking if talking else work.pool).submit(contextvars.copy_context().run, go)


@contextlib.contextmanager
def _seen_working(run: str, question: str):
    """What goes on in a question while it is written, for its card: a line in plain words, and its text as soon as STACK can draw it."""
    import dataclasses
    from agents.event_stream import EventStream
    from agents.session import current_session, use_session
    from agents.written_list import in_words
    doing = _work(run).doing.setdefault(question, {"said": "", "look": ""})

    class Heard(EventStream):
        def add_record(self, record: dict):
            if in_words(record):
                doing["said"] = in_words(record)
            if record.get("event") == "first_look":
                doing["look"] = _read_at_a_glance(str(record.get("text") or record.get("message") or ""))
            return super().add_record(record)
    try:
        with use_session(dataclasses.replace(current_session(), events=Heard(), log_path=None)):
            yield doing
    finally:
        _work(run).doing.pop(question, None)


def _on(run: str, question: str, bank, act: Callable, stopping: threading.Event) -> None:
    """One job on one question. A problem is said on its card, and a question already written stays as it was."""
    from agents.run_status import reason_in_words
    work = _work(run)
    with _lock:
        turn = work.questions.setdefault(question, threading.Lock())
    with turn:
        def settled(said: str, calm: bool = False, again: Optional[dict] = None, detail: str = "") -> None:
            def put(state: dict) -> None:
                q = _of(state, question)
                q.update(state=READY if q["versions"] else FAILED, said=said, calm=calm, again=again, detail=detail)
            _change(run, put)
        if stopping.is_set():
            settled("" if _of(_read(run), question)["versions"] else "Not started: you pressed Stop.")
            return
        before = _of(_read(run), question)["said"]
        _put(run, question, state=WRITING, said="", calm=False, again=None, detail="")
        started = time.monotonic()
        try:
            with _seen_working(run, question) as doing:
                act(run, question, bank, doing)
            _put(run, question, state=READY, seconds=round(time.monotonic() - started))
        except NotWritten:
            settled(before)
        except NothingToChange as fine:
            settled(str(fine), calm=True)
        except Exception as problem:  # noqa: BLE001 - said on its card; the others go on
            settled(reason_in_words(problem), again=getattr(problem, "again", None), detail=getattr(problem, "detail", ""))


def _queue(run: str, bank, questions: list, act: Callable) -> None:
    def waiting(state: dict) -> None:
        for q in state["questions"]:
            if q["id"] in questions and q["state"] not in AT_WORK:
                q.update(state=WAITING, said="")
    _change(run, waiting)
    for question in questions:
        _start(run, _on, question, bank, act)


# --- writing and changing one question ---------------------------------------------------------------------------

_NOWHERE = SimpleNamespace(branch_name=None, current_xml="")   # a question written in no draft yet


def _saved(run: str, bank, q: dict, xml: str, message: str) -> tuple:
    """The question in the set's one draft: (its file, its XML as the bank keeps it, which is the version's)."""
    from agents.one_draft import OneDraft
    work = _work(run)
    with work.saving:
        state = _read(run)
        if work.draft is None or not work.busy:   # with nothing going on, the last one may be in the bank by now
            work.draft = OneDraft(bank, state["branch"])
        place = _place(run, q, bank)
        if q.get("alone"):   # it went its own way (alone): the others' draft was begun without it
            path = q["file"]
            _put(run, q["id"], alone=OneDraft(bank).change(path, xml, message, place or _NOWHERE))
            kept = _place(run, q, bank, fetch=False)
            return path, kept.current_xml if kept else xml
        if place:
            path, branch = q["file"], work.draft.change(q["file"], xml, message, place)
        else:
            path, branch = work.draft.save(q["name"], state["category"], xml, message)
        _change(run, lambda now: now.update(branch=branch))
        kept = _place(run, {**q, "file": path}, bank, fetch=False)
        return path, kept.current_xml if kept else xml


def _notes(result) -> list:
    """What a teacher should look at in a question that passed: it is said on its card, never hidden."""
    from agents import guide_work
    # An answer note's name that changed, with the right mark, is nothing a teacher can use (T08: "internal marking text").
    return ([f"Look at its marking: {line}" for line in guide_work._failing_tests(result) if "its mark is as expected" not in line]
            + [f"{guide_work._loose_words(one)} gets full marks on some variant" for one in getattr(result, "as_shown", None) or []])


def read_settings(text: str) -> dict:
    """{key: value} of what holds for every question of the set, as the assistant wrote it: what STACK doesn't have is left out."""
    from agents.question_settings import OPTIONS, STANDARD_FEEDBACK, parse_settings
    kept, allowed = {}, {key for key, *_ in OPTIONS + STANDARD_FEEDBACK}
    for line in re.split(r"[\n;]", text or ""):
        with contextlib.suppress(ValueError):
            kept.update({key: value for key, value in parse_settings(line.strip(" -*`")).items() if key in allowed})
    return kept


# A few words between, and none that turns it round: "No decimals, praise the right answers", "Don't forget to praise".
_NO_PRAISE = re.compile(r"""(?:\b(?:no|not|never|without|senza|niente|nessun|non|pas de|sans|ohne|kein|sin)|n['’]t)\b
                        (?:\s+(?!forget|fail|omit|only|but\b|and\b|then\b|dimentic|oubli|vergess|olvid|ma\b|mais\b|aber\b|pero\b)[^\s,.;:]+){0,4}?
                        [\s"'“‘«]+(?:correct\ answer,\s*)?(?:praise|well\ done|compliment|f[ée]licitation|bravo|lob\b|elogi)""", re.I | re.X)
_RIGHT = {"it": "Giusto.", "fr": "Correct.", "de": "Richtig.", "es": "Correcto.", "pt": "Certo."}


def _praise_off(said: str, language: str) -> dict:
    """The setting "no praise" is, said only among the rules: there it reaches the feedback the AI writes and not STACK's
    own "Correct answer, well done.", which the teacher then reads on every question (T08, 2026-12-29)."""
    code = {"italian": "it", "french": "fr", "german": "de", "spanish": "es", "portuguese": "pt"}.get(language.strip().lower(), language.strip().lower()[:2])
    return {"prtcorrect": _RIGHT.get(code, "Correct.")} if _NO_PRAISE.search(said) else {}


def _with_settings(xml: str, settings: dict) -> str:
    from agents.question_settings import apply_settings
    if settings.get("decimals") == ",":   # a comma asked for is a comma accepted, as where a question is first put together (question_assembler.py)
        xml = re.sub(r"<input>.*?</input>", lambda box: _taking_decimals(box[0]), xml, flags=re.S)
    return apply_settings(xml, "\n".join(f"{key.upper()}: {value}" for key, value in settings.items())) if settings else xml


def _taking_decimals(box: str) -> str:
    if not re.search(r"<type>\s*numerical\s*</type>", box):
        return box
    now, there = re.subn(r"<forbidfloat>.*?</forbidfloat>|<forbidfloat\s*/>", "<forbidfloat>0</forbidfloat>", box)
    return now if there else box.replace("</input>", "<forbidfloat>0</forbidfloat>\n</input>")


def _setter(settings: dict, what: str) -> Callable:
    """The set's settings on a question already written: by code, at once and for nothing. "No praise", asked three times
    of a small model, never reached STACK's own "Correct answer, well done." (T08, 2026-12-29)."""
    def act(run: str, question: str, bank, _doing: dict) -> None:
        if not _of(_read(run), question)["versions"]:
            raise NotWritten
        q = _by_hand(run, question, bank)
        old = _xml(run, q)
        new = _with_settings(old, settings)
        if new == old:
            return
        path, xml = _saved(run, bank, q, new, f"{q['name']}: {what}")
        _add_version(run, question, xml, what, _changed(old, new), file=path)
    return act


KEEP_IT = ("The teacher gave this exercise as it is. Keep its data exactly: these numbers, the same for every student, nothing randomised, "
           "one variant. Only its layout may change, for what STACK can mark:")


def _numbers(text: str) -> dict:
    """{a number as written: the ways to read it, each a set of plain ones}, by size: signs are written in too many ways ("- 3y",
    "+(-3)"). 3,4 is one number or two (a point's, "P(3,4)"), and 1,000 a thousand too."""
    def plain(n: str) -> str:
        whole, _, part = n.partition(".")
        part = part.rstrip("0")
        return (whole.lstrip("0") or "0") + (f".{part}" if part else "")
    found = {}
    for n in re.findall(r"\d+(?:[.,]\d+)*", text.replace("{,}", ",")):
        parts = re.split(r"[.,]", n)
        ways = [{plain(".".join(parts))}] if len(parts) < 3 else []
        if len(parts) > 1 and len(parts[0]) < 4 and all(len(part) == 3 for part in parts[1:]):
            ways.append({plain("".join(parts))})
        if "," in n:
            ways.append({plain(part) for part in n.split(",")})
        found[n] = ways
    return found


def _lost(given: str, shown: str) -> list:
    """The numbers of the teacher's exercise that the question doesn't show. STACK passes a question with other numbers: P(-1, 4)
    on the sheet was P(0, 0) in the question, under "STACK's checks pass" (T15, 2026-12-29). [] when the question can't be read."""
    if not given or not shown:
        return []
    there = {n for ways in _numbers(shown).values() for way in ways for n in way}
    return [n for n, ways in _numbers(given).items() if not any(way <= there for way in ways)]


# What a teacher says to have other numbers than the exercise's: from then on it is where the question starts, not what it must show.
_OTHER_DATA = re.compile(r"\d|\b(?:random\w*|numbers?|values?|variants?|data|casual\w*|numer[oi]|valor[ei]|dati|nombres?|chiffres?|al[ée]atoires?|valeurs?|donn[ée]es|zahl(?:en)?|werte|zuf[äa]llig\w*|n[úu]meros?|valores|aleatori\w*)\b", re.I)


def _said_of_the_data(q: dict, change: str, given: str) -> None:
    """A question not written yet is asked otherwise: the exercise given stays as it is, unless the change is of its data."""
    if given:
        q["given"] = given
    elif q.get("given") and _OTHER_DATA.search(change):
        q["asks"], q["given"] = f"{q['asks']}\nThe exercise it starts from, changed as said here: {q['given']}", ""


def _keep_its_data(result, q: dict, request: str, bank):
    """(the question, the numbers still missing): written again once when it doesn't show the teacher's own data."""
    from agents import guide_work
    lost = _lost(q.get("given", ""), _whole_text(result.final_xml)) if q.get("given") else []
    if not lost:
        return result, []
    again = guide_work._written(f"{request}\n\nThe question is written, but it doesn't show these numbers of the teacher's: {', '.join(lost)}. Put the "
                                "teacher's data back everywhere: text, variables, answers, marking, tests and worked solution.", bank, q["name"], result.final_xml)
    left = _lost(q["given"], _whole_text(again.final_xml)) if again.succeeded else lost
    return (again, left) if len(left) < len(lost) else (result, lost)


def _their_answer(q: dict, xml: str) -> list:
    """
    The teacher's own answer, marked by STACK: a note when the question doesn't take it as right. One of five was wrong,
    the author put the right one in its place and nobody said so, under "kept exactly" (T51, 2026-12-30). [] when it is
    right, there is none, or it can't be told box by box.
    """
    from agents import guide_work
    from agents.bank_analysis import try_answers
    from agents.question_model import parse_question_xml
    boxes = [i.name for i in parse_question_xml(xml).inputs if i.tans.strip() and i.type.strip().lower() != "notes"] if q.get("answer") else []
    theirs = [a.strip() for a in q["answer"].split(";") if a.strip()] if boxes else []
    if not theirs or len(theirs) != len(boxes):
        return []
    try:
        (tried,) = try_answers(xml, [{"answers": list(zip(boxes, theirs)), "expected": "right", "why": "the teacher's answer"}], guide_work._client())
    except Exception:  # noqa: BLE001 - a check that can't be made says nothing of the question, which is written
        return []
    if tried["finding"] != "a right answer is marked wrong":
        return []
    return [f"Your answer, {'; '.join(theirs)}, is not the one this question marks as right: check which of the two is wrong before you add it"]


def _request(state: dict, q: dict) -> str:
    others = "; ".join(f"{o['name']}: {o['asks']}" for o in state["questions"] if o["id"] != q["id"] and not o["out"])
    return "\n\n".join(filter(None, [
        q["asks"], q.get("given") and f"{KEEP_IT}\n{q['given']}",
        q.get("answer") and f"The teacher's answer to it, in Maxima: {q['answer']}\nWork it out yourself: where theirs is wrong, the question goes by the right one.",
        state["shared"] and f"For the whole set: {state['shared']}",
        # Said again at the end: asked for the vertex as a point, the author wrote the next one of the list, a point to drag (T08, 2026-12-30).
        others and f"It is one of a set, and somebody else is writing the others. Never write one of them; use their notation: {others}\n"
                   f"The one to write is “{q['name']}”: {q['asks']}",
        state["language"] and f"Write everything the student reads in {state['language']}, whatever language the examples you are given are in."]))


def _write_one(run: str, question: str, bank, doing: dict) -> None:
    from agents import close_by, guide_work
    from agents.live_thinking import showing_the_question
    state = _read(run)
    q = _of(state, question)
    if q["versions"]:
        return
    old = guide_work._question({"relative_path": q["like"]}, bank)[0] if q["like"] else ""
    request = "\n\n".join(filter(None, [q["asks"], state["shared"]])) if old else _request(state, q)
    doing["said"] = "Reading what is close to it in your banks"
    near = "" if old else close_by.look(q["name"], lambda *_, **__: None)
    with showing_the_question():
        result = guide_work._written("\n\n".join(filter(None, [request, near])), bank, q["name"], old, only_that=bool(old))
    if not result.succeeded:
        if result.stopped_reason == "api_unreachable":
            raise ValueError("STACK isn't answering, so it couldn't be checked. Try again when it does.")
        # The last problem stood here in the build's own words ("ans2", "checkvars:1"), cut mid-word (T08, 2026-12-30).
        raise Refused("Not written: three tries, and none passed STACK's checks. Try again, or ask for something simpler in it.", result.last_feedback or "")
    result, lost = _keep_its_data(result, q, request, bank)
    path, xml = _saved(run, bank, {**q, "file": ""}, _with_settings(result.final_xml, {**(_read(run).get("settings") or {}), **(_of(_read(run), question).get("settings") or {})}), f"{state['name']}: {q['name']}")
    _add_version(run, question, xml, "Written", file=path, findings=[], tried=False,
                 notes=([f"Your exercise has {', '.join(lost)} in it, and this question doesn't: check it is still the one you gave"] if lost else []) + _their_answer(q, xml) + _notes(result))
    if state["deep"] or near:   # started from another question, it can end up being that one
        _make_it_fit(run, question, bank, doing)
    if state["deep"]:
        _try_one(run, question, bank, doing)
        if any(f["about"] == "marking" for f in _of(_read(run), question)["findings"]):
            with contextlib.suppress(ValueError):   # they can be wrong too: it stays as it was, with what they said
                _mend_one(run, question, bank, doing)


def _make_it_fit(run: str, question: str, bank, doing: dict) -> None:
    """
    The set's assistant reads the question beside what was asked, once. Asked for the vertex of a parabola, the Author
    wrote where one crosses the axis, STACK passed it, the practice students liked it, and the teacher met it three
    visits long (T08 on Haiku, 2026-12-29). What still doesn't fit is said on the card.
    """
    from agents.human_edit import fields_text_from_xml
    state = _read(run)
    q = _of(state, question)
    doing["said"] = "Reading it beside what you asked"
    try:
        reply = read_reply(ask("\n".join(filter(None, [
            f"THE SET: {state['name']}", state["shared"] and f"Shared: {state['shared']}", f"1. {q['name']}: {q['asks']} (written)",
            f"Question 1 as it is written, whole:\n{fields_text_from_xml(_xml(run, q))[:9000]}",
            "THE TEACHER SAYS, of question 1:\nIs this the question I asked for? CHANGE it only if it asks for something else, leaves out "
            "something I asked for, or marks against what I said; say what, exactly. If it is what I asked, change nothing."]))))
    except Exception:  # noqa: BLE001 - a second look, never what stops a question
        return
    wrong = "\n".join(rest[1] for kind, *rest in reply["do"] if kind == "change")
    if not wrong:
        return
    doing["said"] = "Bringing it back to what you asked"
    try:
        _changer("It isn't the question that was asked for. " + wrong, "Brought back to what you asked")(run, question, bank, doing)
    except ValueError:
        _change(run, lambda now: _of(now, question)["notes"].append("It may not be all you asked for: " + " ".join((reply["say"] or wrong).split())[:240].rstrip(".")))


# Said once more when the teacher's own words changed nothing: the odd remark they asked to drop stayed, and the card said nothing needed changing (T07, 2026-12-30).
STILL_THERE = ("\n\nYou were asked this once already and gave the question back exactly as it was. Look again at every place it can be: the text, the worked "
               "solution, the hints, the variables, the tests. Give it back as it was only if what is asked for is nowhere in it, or is there already.")


_QUOTED = r"[\"“”«»]\s*([^\"“”«»]{4,300}?)\s*[\"“”«»]"
_INSTEAD = re.compile(_QUOTED + r"\s*(?:,\s*)?(?:instead of|in place of|rather than|invece di|al posto di|au lieu de|statt|en lugar de)\s*" + _QUOTED, re.I)
_SAYS = re.compile(r"\b(?:says?|reads?|dice|dit|sagt)\s*:?\s*" + _QUOTED + r".{0,200}?\b(?:say|write|put|should (?:say|read)|scrivi|metti|[ée]cris|schreib)\s*:?\s*" + _QUOTED, re.I | re.S)
_ONLY_THAT = re.compile(r"(?i)\b(?:nothing else|everything else|only that|nient'altro|rien d'autre|sonst nichts|nada m[áa]s)\b")


def _words_put_in(words: str, old: str, new: str) -> str:
    """
    One sentence asked for in place of another, word for word, and the old one still there after the author's change: put in by code, "" when
    there is nothing to put right. Asked for "Enter the factorised form" the author left the sentence and added a hint, under "done" (T08, 2026-12-31).
    On the question as it was when they said nothing else changes: what else the author did wasn't asked for.
    """
    pairs = [(b, a) for a, b in _INSTEAD.findall(words)] + _SAYS.findall(words)
    left = [(b, a) for b, a in pairs if b in old and b in new and b not in a and not re.search(r"[{<@\[\\]", a)]
    if not left:
        return ""
    xml = old if _ONLY_THAT.search(words) and len(left) == len(pairs) else new
    for b, a in left:
        xml = xml.replace(b, a + ("." if b.endswith(".") and a[-1] not in ".:?!" else ""))
    return xml


def _changer(words: str, what: str, asked_by_teacher: bool = False, asks: str = "", twice: str = "") -> Callable:
    """`twice`: asked once more with these words when nothing changed, as is done for the teacher's own. `asks`: what the question asks from now on, when it was said again whole; else the change is added to what it asked."""
    def act(run: str, question: str, bank, doing: dict) -> None:
        from agents import guide_work
        if not _of(_read(run), question)["versions"]:
            # Asked while it was being written, and that failed: written again with it. It said "It isn't written yet", over the reason (T08).
            _change(run, lambda now: _of(now, question).update(asks=f"{_of(now, question)['asks']}\n{words}"))
            _write_one(run, question, bank, doing)
            return
        q = _by_hand(run, question, bank)
        old = _xml(run, q)
        # Without it, putting right what a practice student doubted undid a rule of the teacher's (T08, 2026-12-29).
        shared = _read(run)["shared"]
        asked = (f"\n\nChange only that. What the teacher had asked for before holds only where the words above don't change it: {q['asks']}"
                 + (f"\nFor the whole set, where the words above don't say otherwise: {shared}" if shared else ""))
        result = guide_work._written(words + asked, bank, q["name"], old, only_that=True)
        if not result.succeeded:
            raise DidNotPass("That change didn't pass STACK's checks, so the question is as it was. Try again, say it another way, or edit it by hand.", words, what,
                             result.last_feedback or "")
        put_in = _words_put_in(words, old, result.final_xml)
        changed = _changed(old, put_in or result.final_xml)
        if not changed and (asked_by_teacher or twice):
            again = guide_work._written(words + asked + (twice or STILL_THERE), bank, q["name"], old, only_that=True)
            result, changed = (again, _changed(old, again.final_xml)) if again.succeeded else (result, "")
        if not changed:
            raise NothingToChange("Asked twice, the author found nothing to change for that, so the question is as it was. Say which words, or edit it by hand."
                                  if asked_by_teacher else "Asked twice, the author would leave its marking as it is. If you agree, press It's fine as it is; if not, say what "
                                  "such an answer should get, or edit it by hand." if twice else "Nothing needed changing here. If something should, say it more exactly.")
        path, xml = _saved(run, bank, q, put_in or result.final_xml, f"{q['name']}: {what}")
        # The next change was read beside what was asked at first, which could take this one back (T08, 2026-12-30).
        now = {"asks": asks or f"{q['asks']}\nChanged since: {' '.join(words.split())[:600]}"} if asked_by_teacher else {}
        _add_version(run, question, xml, what, changed, file=path, notes=_notes(result), findings=[], tried=False, **now)
    return act


def _try_one(run: str, question: str, bank, doing: dict) -> None:
    from agents import guide_work, students
    q = _by_hand(run, question, bank)
    _put(run, question, state=TRYING)
    doing["said"] = "Practice students are trying it"
    findings, _, silent = students.run_students(_xml(run, q), guide_work._client(), students.build_backends())
    if silent and not findings:
        raise ValueError("The practice students couldn't finish trying it, so that says nothing about the question.")
    _put(run, question, findings=students.as_records(guide_work._once_each(findings)), tried=True)


# "As a single fraction" went on taking a/n + c/n: the first try gave the question back as it was, and the button did nothing (T41, 2026-12-31).
UNCHANGED = ("\n\nYou were asked this once already and gave the question back exactly as it was. STACK really does mark those answers so: read what the question "
             "asks the student to do or to give (\"as a single fraction\", \"as a fraction\", \"work out\"), and type each answer in your mind. If a teacher would not "
             "give it full marks, the tree must say so. Give it back as it was only if a teacher would.")


def _of_its_marking(note: str) -> bool:
    return note.startswith("Look at its marking:") or "full marks on some variant" in note


def fine(run: str, question: str) -> None:
    """The teacher has looked, and it is fine: what was doubted of its marking goes from the card."""
    q = _of(_read(run), question)
    if q["state"] in AT_WORK and alive(run):
        raise SetError("It is being changed: wait for it first.")
    _put(run, question, notes=[note for note in q["notes"] if not _of_its_marking(note)], findings=[], said="", calm=False)


def _mend_one(run: str, question: str, bank, doing: dict) -> None:
    from agents import guide_work
    findings = _of(_read(run), question)["findings"]
    doubted = [note for note in _of(_read(run), question)["notes"] if _of_its_marking(note)]
    if doubted and not findings:
        # The note was all there was: nothing to press, and at the end the bank refused the five for it (T08, 2026-12-30).
        doing["said"] = "Putting its marking right"
        _changer("STACK's checks of the question say this of its marking. Work out what each of these answers deserves on every variant, and put right what is "
                 "wrong, the marking or the test:\n" + "\n".join(f"- {note}" for note in doubted) + (f"\n{guide_work.CLOSE_IT}" if any("full marks on some" in note for note in doubted) else ""),
                 "Its marking put right", twice=UNCHANGED)(run, question, bank, doing)
        return
    if not findings:
        raise ValueError("The practice students found nothing to put right.")
    doing["said"] = "Putting right what the practice students found"
    _put(run, question, state=WRITING)
    said = "\n".join(f"- {f['what_happened']} {f['why_wrong']}" + (f" Typed: {json.dumps(f['answers'], ensure_ascii=False)}; STACK: {f['engine'][:300]}"
                                                                    if f["answers"] else "") for f in findings)
    _changer("Practice students tried the question and reported this. They can be wrong, and don't know what the teacher asked for: work out what each answer deserves, "
             "put right what is really wrong, and leave the rest as it is.\n" + said, "Put right after the practice students", twice=SAID_AGAIN)(run, question, bank, doing)
    _put(run, question, tried=True)


# "1" for the solutions as a set was told "check the solutions": pressed twice, "Nothing needed changing here" (T08, 2026-12-31).
SAID_AGAIN = ("\n\nYou were asked this once already and gave the question back exactly as it was. Read each report again: where a student with the right mathematics is "
              "told it is wrong, either accept that way of writing it or say in the feedback what form is wanted (\"the value is right; write it as a set\"). "
              "Give it back as it was only if every report is mistaken.")


# --- the one box -------------------------------------------------------------------------------------------------

_ACTS = "ADD|CHANGE|REMOVE|ORDER|WRITE|BACK"
# Without its "===" too, alone on its line: "REMOVE: 4" stayed in what the teacher read, and nothing was removed (T08, 2026-12-29).
_BLOCK = re.compile(rf"^(?:=+ *|(?=(?:{_ACTS}):?[ \t]*(?:all|[\d, \t]*)$))({_ACTS})\b[ \t:]*(.*?)[ \t=]*$", re.M)
_OWN_SETTINGS = re.compile(r"^\**SETTINGS\**:.*(?:\n(?!NAME|ASKS|GIVEN|AFTER)[A-Z]+:.*)*\n?", re.M)
_FIELD = re.compile(r"^\**(SAY|NAME|SHARED|SETTINGS|LANGUAGE|ASKS|GIVEN|ANSWER|AFTER)\**:\**[ \t]*", re.M)


def _fields(text: str) -> dict:
    marks, said = list(_FIELD.finditer(text)), {}
    for mark, after in zip(marks, marks[1:] + [None]):
        said.setdefault(mark.group(1).lower(), text[mark.end():after.start() if after else len(text)].strip())
    return said


def _plain_name(name: str) -> str:
    """A question's name as a page shows it: no LaTeX, and x² rather than x^2, which looks unfinished to a mathematician."""
    name = re.sub(r"\\[()]|\$", "", name)
    name = re.sub(r"\^\{?([0-9])\}?(?![0-9])", lambda power: "⁰¹²³⁴⁵⁶⁷⁸⁹"[int(power.group(1))], name)
    return " ".join(name.split())[:90].rstrip(" .")


_NUMBERED = re.compile(r"^[ \t]*\**(?:question[ \t]+)?(\d+)\**[.):][ \t]*(?=\**NAME\**:)", re.M | re.I)


def _each_its_own(numbers: list, body: str) -> list:
    """[(numbers, what changes)]. A small model changes several in one block, "=== CHANGE 1, 4" and under it "1. NAME: ..",
    "4. NAME: ..": taken whole, each of them became the first one and ended with the other's name (T08, 2026-12-29)."""
    marks = list(_NUMBERED.finditer(body))
    if not marks:
        return [(numbers, body)]
    said = [([int(mark.group(1))], body[mark.end():after.start() if after else len(body)].strip()) for mark, after in zip(marks, marks[1:] + [None])]
    ahead = body[:marks[0].start()].strip()   # the first one's, with its number only in the heading
    named = {n for one, _ in said for n in one}
    first = [n for n in numbers if n not in named][:1] if "NAME" in ahead else numbers
    return ([(first, ahead)] if ahead and first else []) + said


def read_reply(answer: str) -> dict:
    """{say, name, shared, settings, language, do: [("add", {name, asks, after}) | ("change", which, words) | ("remove", [n]) | ("order", [n]) | ("back", [n]) | ("set", which, {key: value}) | ("write",)],
    lost: a part of it can't be done as it is written}; `which`: [n], or "all"."""
    marks = list(_BLOCK.finditer(answer))
    found = {"say": "", "name": "", "shared": "", "settings": "", "language": "", **_fields(answer[:marks[0].start()] if marks else answer), "do": [], "lost": False}
    if not marks and not found["say"]:
        found["say"] = answer.strip()
    for mark, after in zip(marks, marks[1:] + [None]):
        kind, rest = mark.group(1).lower(), mark.group(2)
        # Its labels on one line, "Write it again. NAME: .. ASKS: ..", were left whole on the card (T08, 2026-12-29).
        body = re.sub(r"(?<=[^\d\s][.;:!?]) +(?=(?:NAME|ASKS|GIVEN|ANSWER|AFTER):)", "\n", answer[mark.end():after.start() if after else len(answer)].strip())
        numbers = [int(n) for n in re.findall(r"\d+", rest)]
        if kind == "add":
            said = _fields(body)
            # An exercise of theirs often comes with its text alone: it says what it asks (two of three were dropped, 2026-12-29).
            said["asks"] = said.get("asks") or said.get("given", "")
            if said.get("name") and said["asks"]:
                near = re.search(r"\d+", said.get("after", "") or rest)
                first = near and not int(near.group()) or re.match(r"(?:the )?(?:first|start|beginning)", said.get("after", ""), re.I)
                found["do"].append(("add", {"name": _plain_name(said["name"]), "asks": said["asks"], "given": said.get("given", ""), "answer": said.get("answer", ""),
                                            "after": FIRST if first else int(near.group()) if near else 0}))
            else:
                found["lost"] = True
        elif kind == "change" and body:
            for one, said in _each_its_own(numbers, body):
                which = "all" if one is numbers and re.search(r"\ball\b", rest, re.I) else one
                own, said = read_settings("\n".join(m.group().split(":", 1)[1] for m in _OWN_SETTINGS.finditer(said))), _OWN_SETTINGS.sub("", said).strip()
                found["do"] += ([("set", which, own)] if own else []) + ([("change", which, said)] if said else [])
        elif kind in ("remove", "order", "back") and numbers:
            found["do"].append((kind, numbers))
        elif kind == "write":
            found["do"].append(("write",))
        else:
            found["lost"] = True
    return found


def ask(message: str) -> str:
    """One call to the set's assistant. SetError, before anything is billed, with no key."""
    from agents.agent_settings import live_settings
    from agents.api_keys import missing_key_message
    from agents.backend_router import build_backend
    from agents.definitions import agent_prompt
    missing = missing_key_message(live_settings().get(AGENT).model)
    if missing:
        raise SetError(missing)
    reply = build_backend(agent_name=AGENT).generate(system_prompt=agent_prompt(AGENT), user_message=message, agent_label=AGENT,
                                                     strip_code_fence=False)
    return getattr(reply, "text", "") or ""


def _in_set(state: dict) -> list:
    """The questions the teacher sees numbered, in their order."""
    return [q for q in state["questions"] if not q["out"]]


_STATE_WORDS = {LISTED: "not written yet", WAITING: "waiting to be written", WRITING: "being written", TRYING: "being tried by practice students",
                READY: "written", FAILED: "not written: it failed"}


def _message(run: str, words: str, about: str, at: int) -> str:
    """The set as it is now, what was said before, and what the teacher says."""
    from agents.first_look import text_and_variables
    from agents.human_edit import fields_text_from_xml
    state, lines = _read(run), []
    questions = _in_set(state)
    if questions:
        lines += [f"THE SET: {state['name']}", state["shared"] and f"Shared: {state['shared']}", state["language"] and f"Language: {state['language']}",
                  state.get("settings") and "Settings: " + "; ".join(f"{k.upper()}: {v}" for k, v in state["settings"].items())]
    else:
        lines.append("THE SET: no questions yet.")
    for n, q in enumerate(questions, start=1):
        lines.append(f"{n}. {q['name']}: {q['asks']}" + f" ({_STATE_WORDS[q['state']]}{', version ' + str(q['now']) + ' of ' + str(len(q['versions'])) if len(q['versions']) > 1 else ''})")
        if not q["versions"]:
            continue
        fields = fields_text_from_xml(_xml(run, q))
        if q["id"] == about:
            lines.append(f"Question {n} as it is written, whole:\n{fields[:9000]}")
        elif not about:
            found = text_and_variables(fields, whole=True)
            lines.append(f"   Its text: {' '.join((found[0] if found else '').split())[:500]}")
            if re.search(r"feedback|hint|tone|correct|praise|solution", words, re.I):   # "I can't see the feedback texts" (T08, 2026-12-31)
                lines.append("   Its feedback: " + " | ".join(re.findall(r"^(?:TRUE|FALSE)FEEDBACK:[ \t]*(\S.*)$", fields, re.M))[:1500])
        now = q["versions"][q["now"] - 1]
        if now.get("others"):
            lines.append(f"   The variant the teacher sees: {' '.join(now['text'].split())[:300]} Other students get instead: {', '.join(now['others'])}")
    # Its number is in their mind still: "question 4 takes too long, replace it" took out the one that had become 4 (T08, 2026-12-31).
    out = [q["name"] + (f" (question {q['was']} until a moment before these words: “question {q['was']}” in them is this one)" if q.get("was") and q.get("out_at") == at else "")
           for q in state["questions"] if q["out"]]
    if out:   # "the one I dropped" was taken for the question that had its number since, and that one went (T08, 2026-12-29)
        lines.append(f"LEFT OUT by the teacher, with no number: {'; '.join(out)}")
    before = [t for t in state["talk"][:at] if t["answer"]][-10:]
    if before:
        lines.append("SAID BEFORE:\n" + "\n".join(f"Teacher: {t['you'][:500]}\nYou: {t['answer'][:500]}" for t in before))
    number = next((n for n, q in enumerate(questions, start=1) if q["id"] == about), 0)
    lines.append(f"THE TEACHER SAYS{f', of question {number}' if number else ''}:\n{words}")
    return "\n".join(line for line in lines if line)


def _new(name: str, asks: str, like: str = "", given: str = "", answer: str = "") -> dict:
    return {"id": "", "answer": answer, "name": name[:1].upper() + name[1:], "asks": asks, "like": like, "given": given, "out": False, "state": LISTED, "said": "", "file": "",
            "now": 0, "in_bank": 0, "versions": [], "notes": [], "findings": [], "tried": False, "seconds": 0}


def _added(state: dict, new: dict, at: Optional[int] = None) -> str:
    if len(state["questions"]) >= MOST:
        raise SetError(f"A set holds up to {MOST} questions. Start another one for the rest.")
    state["made"] += 1
    new["id"] = f"q{state['made']}"
    state["questions"].insert(len(state["questions"]) if at is None else at, new)
    return new["id"]


def _said_again(state: dict, new: list, gone: list) -> dict:
    """
    {the place of an ADD: the id of the question not written yet that it says again}. Asked to correct a list, a small model
    lists it all again as new ones, and the set had every question twice (T08 on Haiku, 2026-12-29).
    """
    from agents.materials import _folded
    def plain(name: str) -> str:
        return " ".join(re.findall(r"\w+", _folded(name)))
    left = [q for q in _in_set(state) if q["state"] == LISTED and q["id"] not in gone]
    waiting, meant = list(left), {}
    for n, one in enumerate(new):
        same = next((q for q in waiting if plain(q["name"]) == plain(one["name"])), None)
        if same:
            meant[n] = same["id"]
            waiting.remove(same)
    if meant and len(new) == len(left) and 2 * len(meant) >= len(new):   # the same list, some with new names: in its order
        meant.update(zip((n for n in range(len(new)) if n not in meant), [q["id"] for q in waiting]))
    return meant


def _hear(run: str, bank, words: str, about: str, at: int, stopping: threading.Event) -> None:
    from agents.live_thinking import hearing_the_answer
    from agents.run_status import reason_in_words
    first = not _read(run)["questions"]
    shown = [0.0]

    def answered(**said) -> None:
        _change(run, lambda state: state["talk"][at].update(said))

    def heard(answer: str) -> None:   # the first list shows as it is written
        if first and time.monotonic() - shown[0] > 0.6:
            shown[0] = time.monotonic()
            _work(run).doing["list"] = [q["name"] for kind, *rest in read_reply(answer[:max(0, answer.rfind("==="))])["do"] if kind == "add" for q in rest]
    try:
        with hearing_the_answer(heard):
            message = _message(run, words, about, at)
            answer = ask(message)
            reply = read_reply(answer)
            if reply["lost"] and not stopping.is_set():   # said as done and not done: asked once to write it again
                again = read_reply(ask(f"{message}\n\nYOU ANSWERED:\n{answer[:4000]}\n\nThat can't be read: an ADD needs its NAME and ASKS, a CHANGE, "
                                       "REMOVE, ORDER or BACK its numbers. Answer again, whole, in the form you were given."))
                reply = again if again["do"] else reply
        if stopping.is_set():
            answered(state="failed", answer="Stopped: nothing was changed.")
            return
        if first and not any(kind == "add" for kind, *_ in reply["do"]):
            raise SetError(reply["say"] or "The AI listed no questions. Say it another way: the topic, how many, the level.")
        was = {q["id"]: q["now"] for q in _read(run)["questions"]}
        number = next((n for n, q in enumerate(_in_set(_read(run)), start=1) if q["id"] == about), 0)
        left = _only_about(reply, number, words) if number else []
        couldnt = _do(run, bank, reply, words, first) + (["Part of that wasn't done: say again what is missing."] if reply["lost"] else [])
        if left:
            couldnt.append(f"Only question {number} is changed: for the others, choose “All the questions” and say it again.")
        answered(state="done", taken_out=reply["taken_out"], on={question: was.get(question, 0) for question in reply["touched"]}, answer=" ".join([reply["say"], *couldnt]).strip())
    except Exception as problem:  # noqa: BLE001 - said under what they asked; the set stays as it was
        answered(state="failed", answer=reason_in_words(problem))
    finally:
        _work(run).doing.pop("list", None)


_HOW_TO_WORK = re.compile(r"[^.\n]*\b(?:(?:careful|deep) mode|(?:show|with) (?:me |the user )?(?:the|a) plan|wait for (?:my|me|the user|the teacher|their|a yes))\b[^.\n]*\.?", re.I)


def _rules_only(shared: str) -> str:
    """What every question follows, without how the work goes: "wait for my yes before writing" kept as a rule had the
    assistant say for five visits that nothing was written (T08, 2026-12-29). The page asks for the yes."""
    return " ".join(_HOW_TO_WORK.sub("", shared).split())


# Words that reach past the question chosen above the box.
_THE_OTHERS = re.compile(r"(?i)\b(?:all (?:of )?(?:the |them|these|five|four|three|others?|questions)|every question|each (?:question|of them)|the others?|the (?:whole|entire) set|"
                         r"the other questions|both questions|tutte|le altre|ogni domanda|toutes|les autres|todas|las otras|alle fragen|die anderen)\b")


def _only_about(reply: dict, number: int, words: str) -> list:
    """
    Said with one question chosen, only that one changes: the changes, removals and settings the assistant wrote for others are taken
    out of `reply`, and their numbers given back. "Make the numbers harder… change nothing else", said of question 2, wrote all five again,
    each as question 2, with the teacher's own sentence lost (T08, 2026-12-30): its sentence named question 2 alone. The instruction
    says it too; this makes it so. Not when their words name others, or all.
    """
    if _THE_OTHERS.search(words) or any(int(n) != number for n in re.findall(r"(?i)\b(?:questions?|domand[ae]|q|n\.?|no\.?)\s*(\d+)\b", words)):
        return []
    others, kept = set(), []
    for kind, *rest in reply["do"]:
        if kind in ("change", "remove", "back", "set"):
            named = [number] if rest[0] == "all" else rest[0]
            others |= set(named) - {number}
            if number not in named:
                continue
            rest = [[number], *rest[1:]]
        kept.append((kind, *rest))
    if (own := read_settings(reply["settings"])):
        kept.append(("set", [number], own))
    reply.update(do=kept, settings="", shared="")
    return sorted(others)


_REPLACED = re.compile(r"(?i)\breplace|\binstead of|\bin its place|\bsostitui|\bal posto|\bremplace|\bersetz|\breempla")


def _do(run: str, bank, reply: dict, words: str, first: bool) -> list:
    """What the assistant said, done; what couldn't be, in words. Its numbers are those of the list it was given."""
    numbered = [q["id"] for q in _in_set(_read(run))]

    def ids(numbers) -> list:
        return numbered if numbers == "all" else [numbered[n - 1] for n in dict.fromkeys(numbers) if 0 < n <= len(numbered)]
    new, changes, asks_now, couldnt = [], {}, {}, []
    settings = read_settings(reply["settings"])
    if "prtcorrect" not in {**settings, **(_read(run).get("settings") or {})}:
        settings.update(_praise_off(f"{reply['shared']}\n{words if first else ''}", reply["language"] or _read(run).get("language") or ""))
    own: dict = {}   # {question: the settings said for it alone}
    before = _in_set(_read(run))
    waits = any(q["state"] == LISTED for q in before)   # a list still waiting for the teacher's yes: nothing in it starts by itself
    to_add = [rest[0] for kind, *rest in reply["do"] if kind == "add"]
    # What they had just left out by hand and speak of by the number it had: it is out, and the one that has its number now stays.
    out_already = {q["was"]: q["name"] for q in _read(run)["questions"] if q["out"] and q.get("was") and q.get("out_at") == len(_read(run)["talk"]) - 1
                   and re.search(rf"(?i)\b(?:questions?|domand[ae]|frage|pregunta|q|n\.?|no\.?)\s*{q['was']}\b", words)}
    for i, (kind, *rest) in enumerate(reply["do"]):
        if kind == "remove" and rest[0] != "all" and set(rest[0]) & set(out_already):
            reply["do"][i] = (kind, [n for n in rest[0] if n not in out_already])
            couldnt += [f"“{out_already[n]}” was out already, so nothing else is taken out." for n in rest[0] if n in out_already]
    gone = [question for kind, *rest in reply["do"] if kind == "remove" for question in ids(rest[0])]

    def came_from(q: dict) -> int:   # the version the one shown was made from; 0: none
        return q["versions"][q["now"] - 1].get("from", 0) if q["versions"] else 0

    def settle(state: dict) -> None:
        if first and reply["name"]:
            state["name"] = " ".join(reply["name"].split())[:80]
        for key in ("shared", "language"):
            if reply[key]:
                state[key] = _rules_only(reply[key])[:1500] if key == "shared" else " ".join(reply[key].split())[:30]
        if settings:
            state["settings"] = {**(state.get("settings") or {}), **settings}
        again, added_now = _said_again(state, to_add, gone), 0
        for kind, *rest in reply["do"]:
            if kind == "add":
                added_now += 1
                if added_now - 1 in again:
                    _of(state, again[added_now - 1]).update(name=rest[0]["name"], asks=rest[0]["asks"], **{k: rest[0][k] for k in ("given", "answer") if rest[0].get(k)})
                    continue
                after = [] if rest[0]["after"] in out_already else ids([rest[0]["after"]])
                at = 0 if rest[0]["after"] == FIRST else next((i + 1 for i, q in enumerate(state["questions"]) if after and q["id"] == after[0]), None)
                if at is None and _REPLACED.search(words) and len(to_add) == 1:   # "replace the one I left out" went to the end (T08, 2026-12-31)
                    left_out = [i for i, q in enumerate(state["questions"]) if q["out"] or q["id"] in gone]
                    at = left_out[-1] + 1 if left_out else None
                new.append(_added(state, _new(rest[0]["name"], rest[0]["asks"], given=rest[0]["given"], answer=rest[0].get("answer", "")), at))
            elif kind == "order":
                _ordered(state, ids(rest[0]))
            elif kind == "set":
                for question in ids(rest[0]):
                    q = _of(state, question)
                    q["settings"] = own[question] = {**(q.get("settings") or {}), **rest[1]}
            elif kind == "change":
                whole, several = _fields(rest[1]), len(ids(rest[0])) > 1
                # One question's whole description, given for several of them, would make them all that one: the teacher's words instead.
                change = words if several and whole.get("asks") else rest[1]
                for question in ids(rest[0]):
                    q = _of(state, question)
                    if whole.get("name") and not several:
                        q["name"] = _plain_name(whole["name"])
                    if q["versions"] or q["state"] in AT_WORK:   # without the labels, which ended up in the question's text
                        said_whole = "" if several else whole.get("asks") or ""
                        # Said again whole, it doesn't say what is different: the author, comparing it with the question it had just written
                        # from the old words, "found nothing to change", twice, and the card said so (T08, 2026-12-30). So the teacher's words go too.
                        one = (f"{said_whole}\n\nWhat the teacher said, where only what is about this question counts: “{' '.join(words.split())[:1500]}”"
                               if said_whole else change)
                        changes[question] = "\n".join(filter(None, [changes.get(question), one]))
                        if said_whole:
                            asks_now[question] = said_whole
                    else:   # not written yet: said again whole, or with what they added
                        q["asks"] = (not several and whole.get("asks")) or f"{q['asks']}\n{change}"
                        _said_of_the_data(q, change, "" if several else whole.get("given", ""))
                        if q["state"] == FAILED:
                            new.append(question)
            elif kind == "back":
                for question in ids(rest[0]):
                    # Or they say how it should be: "go back to it as it was: it should say Find the vertex..." got "there is no version before" (T08).
                    if not came_from(_of(state, question)) and (len(words) > 80 or any((t.get("on") or {}).get(question) == 0 for t in state["talk"])):
                        # What to undo came in while it was being written, so its first version holds it: "undo that" was refused, and
                        # asked for three times (T08, 2026-12-30). Then it is a change like the others, in the teacher's words.
                        changes[question] = "\n".join(filter(None, [changes.get(question), f"What the teacher said, where only what is about this question counts: “{' '.join(words.split())[:1500]}”"]))
    state = _change(run, settle)
    # By name, on the page: asked for another kind of question, the assistant took one out and its sentence named the wrong one (T08, 2026-12-30).
    taken_out = reply["taken_out"] = []
    for kind, *rest in reply["do"]:
        if kind == "remove":
            for question in ids(rest[0]):
                try:
                    leave_out(run, bank, question, True, by_hand=False)
                    taken_out.append(_of(state, question)["name"])
                except (ValueError, RuntimeError, OSError) as problem:
                    couldnt.append(f"“{_of(state, question)['name']}” is still there: {problem}")
        elif kind == "back":
            for question in ids(rest[0]):
                q = _of(_read(run), question)
                try:
                    if came_from(q):
                        back_to(run, bank, question, came_from(q))
                    elif question not in changes:
                        raise SetError("there is no version before this one.")
                except (ValueError, RuntimeError, OSError) as problem:
                    couldnt.append(f"“{q['name']}” is as it was: {problem}")
    # The set as it is after that: one just taken out got the set's settings too, and saving them put it back in the draft, then in the bank (T08, 2026-12-30).
    state = _read(run)
    gone = {q["id"] for q in state["questions"] if q["out"]}
    changes = {question: change for question, change in changes.items() if question not in gone}
    what = " ".join(words.split())
    # What it said was done before it was, and stayed "done" when it failed (T08, T15): the page says what came of it (_came_of).
    reply["touched"] = [q["id"] for q in _in_set(state) if q["id"] in {*changes, *own, *(new if not first else [])} or settings and (q["versions"] or q["state"] in AT_WORK)]
    for q in _in_set(state):   # one not written yet gets them when it is; one being written, right after
        if (settings or q["id"] in own) and (q["versions"] or q["state"] in AT_WORK):
            _queue(run, bank, [q["id"]], _setter({**settings, **own.get(q["id"], {})}, "The set's settings" if q["id"] not in own else "Its settings"))
    for question, change in changes.items():
        _queue(run, bank, [question], _changer(change, what if len(what) <= 90 else what[:88].rsplit(" ", 1)[0] + "…", asked_by_teacher=True,
                                             asks=asks_now.get(question, "")))
    if any(kind == "write" for kind, *_ in reply["do"]) and not first:   # "go on": the list as it is after all this
        new = [q["id"] for q in _in_set(_read(run)) if not q["versions"] and q["state"] not in AT_WORK]
    elif waits or first and (state["deep"] or len(new) > WRITTEN_UNASKED):
        new = []
    if new:
        _queue(run, bank, new, _write_one)
    return couldnt


# --- what the page asks ------------------------------------------------------------------------------------------

def _begun(bank, name: str, category: str, deep: bool, **more) -> str:
    from agents.new_question import save_path_for
    from agents.materials import _folded
    save_path_for(category, "a.xml")   # ValueError in words, before anything is paid
    stem = re.sub(r"[^a-z0-9]+", "-", _folded(name))[:40].strip("-") or "set"
    run = f"{stem}-{datetime.now():%Y%m%d-%H%M%S-%f}"[:-3]
    os.makedirs(os.path.join(home(), run))
    state = {"bank": bank.name, "name": name, "shared": "", "language": "", "category": category, "deep": deep, "branch": "", "made": 0,
             "created": datetime.now().isoformat(timespec="seconds"), "questions": [], "talk": [], **more}
    _write_file(os.path.join(home(), run, "run.json"), json.dumps(state, ensure_ascii=False, indent=1))
    return run


def begin(bank, wish: str, category: str = "", deep: bool = False) -> str:
    wish = wish.strip()
    if not wish:
        raise SetError("Say which questions you want first.")
    first = next((s.strip() for s in re.split(r"[\n:;.!?]", wish) if s.strip()), "Several questions")
    run = _begun(bank, first if len(first) <= 60 else first[:60].rsplit(" ", 1)[0] + "…", category, deep)
    say(run, bank, wish)
    return run


def begin_with(bank, name: str, questions: list, shared: str = "", language: str = "", category: str = "", deep: bool = False,
               quiz: dict = None) -> str:
    """The list is known: `questions` [(name, what it asks, the question it starts from or "", the teacher's own exercise or "")]; `quiz`: the one they are for (several_now._quiz)."""
    run = _begun(bank, name, category, deep, shared=_rules_only(shared), language=language)
    new = []
    _change(run, lambda state: new.extend(_added(state, _new(*one)) for one in questions))
    if quiz:   # by id: a question's name can change
        ids = {name: one for (name, *_), one in zip(questions, new)}
        _change(run, lambda state: state.update(quiz={**quiz, "questions": [ids.get(q, q) for q in quiz["questions"]]}))
    if not deep:
        _queue(run, bank, new, _write_one)
    return run


def say(run: str, bank, words: str, about: str = "") -> None:
    words = words.strip()
    if not words:
        raise SetError("Say what you want first.")
    if about:
        _of(_read(run), about)
    state = _change(run, lambda now: now["talk"].append({"you": words, "about": about, "answer": "", "state": "thinking"}))
    _start(run, _hear, bank, words, about, len(state["talk"]) - 1, talking=True)


def write(run: str, bank) -> None:
    left = [q["id"] for q in _in_set(_read(run)) if not q["versions"] and q["state"] not in (AT_WORK if alive(run) else ())]
    if not left:
        raise SetError("They are all written, or being written.")
    _queue(run, bank, left, _write_one)


def _written_ids(run: str, question: str) -> list:
    found = [q["id"] for q in _in_set(_read(run)) if q["versions"] and question in ("*", q["id"])]
    if not found:
        raise SetError("It isn't written yet.")
    return found


def try_them(run: str, bank, question: str = "*") -> None:
    from agents import students
    if not students.students_on():
        raise SetError("The practice students are switched off (Assistants).")
    _queue(run, bank, [q for q in _written_ids(run, question) if question != "*" or not _of(_read(run), q)["tried"]], _try_one)


def try_again(run: str, bank, question: str) -> None:
    """The change STACK refused, once more, in the same words."""
    again = _of(_read(run), question).get("again")
    if not again:
        raise SetError("There is no change to try again: say below what should be different.")
    _queue(run, bank, [question], _changer(again["words"], again["what"]))


def mend(run: str, bank, question: str) -> None:
    _queue(run, bank, _written_ids(run, question), _mend_one)


def _ordered(state: dict, first: list) -> None:
    place = {question: n for n, question in enumerate(first)}
    state["questions"].sort(key=lambda q: place.get(q["id"], len(place)))


def order(run: str, ids: list) -> None:
    _change(run, lambda state: _ordered(state, ids))


def describe(run: str, question: str, name: Optional[str] = None, asks: Optional[str] = None) -> None:
    """The teacher's own words on a line of the list, before it is written."""
    def change(state: dict) -> None:
        q = _of(state, question)
        if q["versions"] or q["state"] in AT_WORK and alive(run):
            raise SetError("It is written already: say below what to change in it.")
        q.update({k: v.strip() for k, v in (("name", name), ("asks", asks)) if v and v.strip()})
    _change(run, change)


def leave_out(run: str, bank, question: str, out: bool, by_hand: bool = True) -> None:
    """Out of the set and of its draft, or back in, as it was."""
    from agents import several_now
    q = _by_hand(run, question, bank)
    if q["state"] in AT_WORK and alive(run):
        raise SetError("It is being written: wait for it, or press Stop first.")
    if q["out"] == out:
        return
    now = _read(run)
    number = next((n for n, one in enumerate(_in_set(now), start=1) if one["id"] == question), 0)
    said: dict = {"out": out, "was": number if out and by_hand else 0, "out_at": len(now["talk"])}
    if q["versions"]:
        with _work(run).saving:
            branch = _read(run)["branch"]
            place = _place(run, q, bank)
            if out and place and place.branch_name == branch:
                held = [o for o in _in_set(_read(run)) if o["file"] and o["id"] != question]
                if held:
                    several_now.take_out(branch, q["file"], bank)
                else:   # the last one: its draft goes with it, and this set keeps what it was
                    from agents.bank_requests import discard_draft
                    discard_draft(bank, branch)
                _work(run).draft = None
            elif out and place and place.branch_name and place.branch_name == q.get("alone"):
                from agents.bank_requests import discard_draft
                discard_draft(bank, place.branch_name)
            elif not out and not place:
                said["alone"] = ""
                said["file"], _ = _saved(run, bank, {**q, "file": "", "alone": ""}, _xml(run, q), f"Back in the set: {q['name']}")
    _put(run, question, **said)


def back_to(run: str, bank, question: str, n: int) -> None:
    q = _by_hand(run, question, bank)
    if q["state"] in AT_WORK and alive(run):
        raise SetError("It is being changed: wait for it first.")
    if n == q["now"]:
        return
    xml = _xml(run, q, n)
    path, _ = _saved(run, bank, q, xml, f"{q['name']}: put back as version {n}")
    then = next((v.get("asks") for v in q["versions"] if v["n"] == n), None)
    _put(run, question, now=n, file=path, findings=[], tried=False, notes=[], said="", **({"asks": then} if then else {}))


def alone(run: str, bank, question: str) -> None:
    """One question moved to a draft of its own, so that it can go into the bank while the others wait: a set was all or nothing (T08, 2026-12-30)."""
    from agents import several_now
    from agents.one_draft import OneDraft
    from agents.question_bank import questions_changed_on_branch
    q = _by_hand(run, question, bank)
    if not q["versions"]:
        raise SetError("It isn't written yet.")
    if q["state"] in AT_WORK and alive(run):
        raise SetError("It is being changed: wait for it first.")
    work = _work(run)
    with work.saving:
        branch, place = _read(run)["branch"], _place(run, q, bank)
        if not place or not place.branch_name:
            raise SetError("It is in your bank already, as it is here." if place else "Its draft is gone: leave it out and put it back, and it gets another.")
        if place.branch_name != branch:   # its own already: an add that was refused, or asked for twice
            _put(run, question, alone=place.branch_name)
            return
        if len(questions_changed_on_branch(branch, bank_root=bank.path, layout=bank.layout)) < 2:
            return   # nothing else in it: the set's draft is its own
        message = f"On its own: {q['name']}"
        # Its own draft first: should taking it out fail, it is in two drafts, never in none.
        own = OneDraft(bank).change(q["file"], place.current_xml, message, _NOWHERE)
        try:
            several_now.take_out(branch, q["file"], bank)
        except Exception:
            from agents.bank_requests import discard_draft
            discard_draft(bank, own)
            raise
        work.draft = None
        _put(run, question, alone=own)


def added(run: str, question: str = "") -> None:
    """The set's draft went into the bank, or one question of it: each there as it is now."""
    def change(state: dict) -> None:
        for q in _in_set(state):
            if q["versions"] and (q["id"] == question if question else not q.get("alone")):
                q["in_bank"] = q["now"]
    _change(run, change)


def question(run: str, bank, name: str, n: int = 0) -> str:
    return _xml(run, _by_hand(run, name, bank), n)


# --- what the page shows -----------------------------------------------------------------------------------------

def _came_of(questions: list, on: dict) -> list:
    """
    [{"what": "working" | "done" | "same" | "failed", "numbers", "changed": the parts that changed, in words}]: what came of the last
    thing said, from the questions themselves. `on`: {id: its version then}. The parts are said because "done" beside an answer that
    promised more was read as a lie: "the assistant says done and it isn't" (T08, 2026-12-31).
    """
    came: dict = {}
    for n, q in enumerate(questions, start=1):
        if q["id"] in on:
            what = ("working" if q["state"] in AT_WORK else "failed" if q["state"] == FAILED or q["said"] and not q.get("calm")
                    else "done" if q["now"] != on[q["id"]] else "same" if q["versions"] else "")
            if what:
                came.setdefault((what, _parts_changed(q["versions"][on[q["id"]]:q["now"]]) if what == "done" and on[q["id"]] else ()), []).append(n)
    return [{"what": what, "numbers": numbers, "changed": list(parts)}
            for (what, parts), numbers in sorted(came.items(), key=lambda one: (("working", "done", "same", "failed").index(one[0][0]), one[1]))]


_PARTS = {"QUESTIONTEXT": "the text", "QUESTIONVARIABLES": "the numbers", "INPUT": "the answer box", "PRT": "the marking or its feedback",
          "GENERALFEEDBACK": "the worked solution", "SETTINGS": "the settings", "HINT": "the hint"}


def _parts_changed(versions: list) -> tuple:
    """The parts these versions changed, in words, from the headline of each one's description (describe_fields_change)."""
    said = " ".join(v.get("changed", "").split("\n", 1)[0] for v in versions)
    return tuple(words for label, words in _PARTS.items() if re.search(rf"\b{label}\b", said))


def _quiz_now(state: dict) -> dict:
    """The quiz the set is for, with each new question by its file ("" while it has none); one left out is out of it. {} for none."""
    quiz, mine = state.get("quiz") or {}, {q["id"]: q for q in state["questions"]}
    if not quiz:
        return {}
    kept = [(mine[one]["file"] if one in mine else one, mark) for one, mark in zip(quiz["questions"], quiz["marks"])
            if not mine.get(one, {}).get("out")]
    return {**quiz, "questions": [one for one, _ in kept], "marks": [mark for _, mark in kept]}


def view(run: str) -> dict:
    from agents.analysis_run import cost
    going = alive(run)   # asked before the file is read: see analysis_run.view
    state, doing = _read(run), dict(_work(run).doing) if going else {}
    shown = []
    for q in state["questions"]:
        if q["state"] in AT_WORK and not going:
            q.update(state=READY if q["versions"] else FAILED, said="It was stopped before it was done.")
        now = doing.get(q["id"]) or {}
        shown.append({**q, "said": now.get("said", "") if q["state"] in AT_WORK else q["said"], "look": now.get("look", "") if q["state"] in AT_WORK else "",
                      "text": q["versions"][q["now"] - 1].get("text", "") if q["versions"] else ""})
    for talk in state["talk"]:
        if talk["state"] == "thinking" and not going:
            talk.update(state="failed", answer="It was stopped before it was done. Say it again.")
    if state["talk"]:
        state["talk"][-1]["came"] = _came_of(_in_set({"questions": shown}), state["talk"][-1].get("on") or {})
    times = [q["seconds"] for q in state["questions"] if q["seconds"]]
    left = sum(q["state"] in AT_WORK for q in shown)
    each = sum(times) / len(times) if times else USUAL_SECONDS * (2 if state["deep"] else 1)
    return {**{k: state[k] for k in ("bank", "name", "shared", "category", "deep", "branch", "created", "talk")}, "run": run, "running": going,
            "stopping": going and _work(run).halting,
            "quiz": _quiz_now(state), "questions": shown, "listing": doing.get("list") or [], "wait_s": round(each * -(-left // AT_ONCE)), "cost_usd": cost(run)}


def described(run: str, bank: str) -> str:
    """The set as its page numbers it, for the Guide: "question 3" means one of these. "" when it isn't there."""
    try:
        shown = view(run)
    except (SetError, OSError, ValueError):
        return ""
    if shown["bank"] != bank:
        return ""
    lines = [f"{n}. {q['name']} ({_STATE_WORDS[q['state']]}{', ' + q['file'] if q['file'] else ''})" for n, q in enumerate(_in_set(shown), start=1)]
    return f"“{shown['name']}” (its id: {run}), numbered on the page: " + "; ".join(lines or ["no questions yet"]) + (
        f". For the quiz “{shown['quiz']['name']}”: once all are in the bank, the page's Make the quiz makes it" if shown["quiz"] else "")


def listing(bank: str) -> list:
    found = []
    for run in os.listdir(home()) if os.path.isdir(home()) else []:
        try:
            state = _read(run)
        except (SetError, OSError, ValueError):
            continue
        if state["bank"] == bank:
            inside = _in_set(state)
            found.append({"run": run, "name": state["name"], "created": state["created"], "branch": state["branch"], "running": alive(run),
                          "questions": len(inside), "ready": sum(bool(q["versions"]) for q in inside),
                          "refused": sum(bool(q.get("again")) for q in inside)})
    return sorted(found, key=lambda r: r["created"], reverse=True)
