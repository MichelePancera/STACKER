"""
Similar questions for ours' Planner (Michele, 2026-11-05: select them "at the start of the plan, to have
proposals", and again "when the plan starts to become clear"; docs/small_steps_for_ours.md, step 1).

The same plan library and the same search as the small Planner's (agents/plan_library.py,
agents/plan_search.py), at the same two moments:

- AT THE START, the Planner asks, with `similar_questions`: it writes the search words, in English
  because the library is, whatever language the person writes in. A code search on the person's own
  words would miss an Italian request.
- ONCE THE PLAN IS CLEAR, code searches again: when the Planner saves its first draft, with the draft
  and the words it searched with, and what turned up new comes back with "Saved".

What was found stays in the Planner's system prompt's tail for the turns after (agents/planning_session.py),
so "start from the second one" still finds it. Ideas only: a STACK library question is shown as its plan
in our words, never its text (issue #52), with its source and licence.

The library is the open bank's index (OPEN_BANK_DIR, a clone of the shared repo) and the private index of
the person's own banks (agents/plan_library.py's load_library()). Where the open bank isn't there, the tool
says so, naming what is missing and how to fix it, with whatever the person's banks gave; the Planner
carries on. (Until 2026-11-26 it said only "not built", and nobody saw the library was missing.)
"""

import re
import threading
import time
from typing import Callable, Optional

from agents.search_choices import record

SIMILAR_QUESTIONS = "similar_questions"

# The request restated, not loose search words (Michele, 2026-11-28: "we don't quickly write an imagined plan, but
# we write a proper request for a question"): the same few lines every plan in the library begins with, so it
# meets their words, short enough for a person to read, and a "missing" line that says when to ask before
# searching. Measured on 30 loose teachers' requests (log 2026-11-28): found in code's first 12 for 18 of 30,
# against 12 of 30 in the first 6 with the Planner's loose words; the 10 it marked missing were found 2 times
# in 10, the 20 clear ones 10 in 20. Agent-facing wording: DRAFT for Michele, 2026-11-28.
REQUEST_FIELDS = {
    "topic": "The topic's standard names in English, most specific first (\"total differential, partial derivatives\").",
    "student": "What the student does (\"calculate\", \"classify\", \"judge a proof and find the first wrong step\").",
    "answer": "What they enter (\"a number\", \"an exact fraction\", \"an interval\", \"a choice from options\").",
    "level": "School, first-year university, or advanced university.",
    "also": "Anything particular the request names (a table of values, a graph, a setting); empty if none.",
    "missing": ("What a search would need that the request doesn't say (\"which area of mathematics the proof is "
                "in\"); empty if it is clear enough."),
}
# The fields searched: the level adds words every plan shares; what is missing isn't the question's.
SEARCHED_FIELDS = ("topic", "student", "answer", "also")
_EMPTY = {"", "none", "n/a", "-", "nothing"}

SIMILAR_QUESTIONS_TOOL = {
    "name": SIMILAR_QUESTIONS,
    "description": ("Find questions similar to the one asked for, in the person's banks and the shared banks, as "
                    "ideas for the plan. Give the request restated in these fields, from everything the person "
                    "said, in English."),
    "input_schema": {
        "type": "object",
        "properties": {name: {"type": "string", "description": text} for name, text in REQUEST_FIELDS.items()},
        "required": ["topic", "student", "answer"],
    },
}

# A request that misses what the search needs: nothing searched, the person asked first (DRAFT, 2026-11-28).
ASK_FIRST = ("Not searched: the request doesn't say {missing}. Ask the person that, in one short question, then "
             "call similar_questions again with their answer and `missing` empty.")


def request_fields(tool_input: dict) -> dict:
    """The request's fields as given, each stripped, an empty or "none" one left out."""
    fields = {}
    for name in REQUEST_FIELDS:
        value = re.sub(r"\s+", " ", str((tool_input or {}).get(name, "") or "")).strip()
        if value.lower().rstrip(".") not in _EMPTY:
            fields[name] = value
    return fields


def request_search_text(fields: dict) -> str:
    """What code searches with: the fields that say what the question is."""
    return ". ".join(fields[name] for name in SEARCHED_FIELDS if name in fields)


def request_text(fields: dict) -> str:
    """The request as the finder and the readers read it, and the log keeps it: one labelled line a field."""
    return "\n".join(f"{name.capitalize()}: {fields[name]}" for name in REQUEST_FIELDS if name in fields)


START_FROM = "start_from"
# The Planner starts from a plan the search found (Michele, 2026-11-26): the plan saved as its first draft,
# its question shown, where it came from kept on the branch for the build (agents/planning_session.py).
START_FROM_TOOL = {
    "name": START_FROM,
    "description": ("Start from a plan similar_questions found, once the person agreed: it is saved as your "
                    "first draft, its question is shown to them, and the build can start from that question."),
    "input_schema": {
        "type": "object",
        "properties": {"id": {"type": "string", "description": "The plan's id, as similar_questions wrote it."}},
        "required": ["id"],
    },
}

SHOW_SIMILAR = "show_similar"
# The person chooses (Michele, 2026-11-26: "mostrare le domande prima al planner poi all'utente ... e chiedere
# all'utente se vuole usare una o più di quelle"): the Planner shows the ones it judges fit as cards on the page,
# each with its plan and its question; the person starts from one, builds one as it is, or takes none.
SHOW_SIMILAR_TOOL = {
    "name": SHOW_SIMILAR,
    "description": ("Show the person, as cards they can open, the similar questions that fit (at most three, the best "
                    "first), each with its plan and its question, so they choose: start from one, build one as it "
                    "is, or none."),
    "input_schema": {
        "type": "object",
        "properties": {"ids": {"type": "array", "items": {"type": "string"},
                               "description": "The IDs similar_questions wrote, best first, at most three."}},
        "required": ["ids"],
    },
}
MAX_SHOWN = 3

# The cards' buttons, as the person's chat message (webapp/web/src/pages/ConversationPage.tsx sends them).
_CHOICE = re.compile(r"^\s*\[\[(start_from|build_as_is):(.+?)\]\]\s*$|^\s*\[\[(none_of_these)\]\]\s*$", re.S)


def parse_choice(message: str) -> Optional[tuple]:
    """(kind, id) for a card's button ("start_from", "build_as_is", or "none_of_these" with ""); None otherwise."""
    match = _CHOICE.match(message or "")
    if not match:
        return None
    return (match.group(3), "") if match.group(3) else (match.group(1), match.group(2).strip())


# A first draft this close to a plan proposed whole is taken from it, though the Planner wrote it out by hand
# (the open bank test, 2026-11-26: "adapted from the library question Int_exp_1", saved, no start_from): the
# share of the proposed plan's GOAL and STRUCTURE words the draft's hold too.
CLOSE_ENOUGH = 0.6


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", plan_words(text).lower()) if len(w) > 2}


# How many plans code shortlists for the finder and the readers, when the pipeline reads the plans like the
# documentation (the docs_reader tool): a few more than it shows, the finder choosing among them. 12 since
# 2026-11-28: the request's question was in code's first 12 six times more in 30 than in its first 6, and the
# finder reads one line a plan, so the 6 more cost a few hundred tokens; the readers' calls are the same.
SHORTLIST_PLANS = 12

NONE_FOUND = "No similar question found."
OFF = "Similar questions are off in this pipeline: plan without them."
# A search with no library: what is missing, from agents/open_bank.py's status() (not_built_text() below).
NOT_BUILT_BECAUSE = "There are no similar questions here. {why} Plan without them, and tell the person."
# A search of the person's own banks alone, the open bank missing.
ONLY_OWN_BANKS = "Only the person's own banks were searched. {why} Tell the person."

# The library's index, kept while the library is the same (plan_library.library_signature()).
_index_cache = {}
_build_lock = threading.Lock()   # one build at a time: a search arriving mid-build waits for that one
# How often the server's watcher looks for a changed library (watch_in_background()). Within twice that, a
# search trusts the index the watcher last checked and waits for nothing.
WATCH_SECONDS = 60

# What the plan says the question tests and how it is cut: its GOAL and STRUCTURE. The whole plan searched
# worse: every plan our Planner writes has the same headers and much the same words about feedback and
# tests, and the bank's agreed plans matched on those (a derivative found "Gradient line through two
# points", 2026-11-05).
_ABOUT = re.compile(r"^\W*(?:GOAL|STRUCTURE)\b[^:\n]*:(.*?)(?=^\W*[A-Z][A-Z /]{3,}\b[^:\n]*:|\Z)", re.M | re.S)


def plan_words(plan: str) -> str:
    """A plan's words for the search: its GOAL and STRUCTURE, else its start."""
    about = " ".join(_ABOUT.findall(plan or "")) or (plan or "")[:600]
    return re.sub(r"\s+", " ", about).strip()


def default_index():
    """
    The plan library's index; None where there is nothing to search. Made again only when the library
    changed (the open bank pulled, a bank committed to), so a server running for days still finds a
    question added to a bank this morning. Where the server's watcher keeps it (watch_in_background()), a
    search takes the index as it is, without the check (0.4 to 0.7 s, a git call per bank) or the build
    (about 3 s, 7 s on a cold disk, for 3,375 plans; 2026-11-29); otherwise it checks, and builds if needed.
    """
    trusted = _index_cache.get("trust", 0)
    if "signature" in _index_cache and time.monotonic() - _index_cache.get("checked", 0) < trusted:
        return _index_cache["index"]
    return _refresh_index()


def _refresh_index():
    """Check the library and build its index again if it changed. The new index replaces the old in one
    step, so a search during the build reads the old one."""
    with _build_lock:
        from agents.plan_library import library_signature, load_library
        signature = library_signature()
        if _index_cache.get("signature") != signature:
            from agents.plan_search import PlanIndex
            library = load_library()
            _index_cache.update(signature=signature, index=PlanIndex(library) if library else None)
        _index_cache["checked"] = time.monotonic()
        return _index_cache["index"]


def watch_once(every: float = WATCH_SECONDS) -> None:
    """One look of the watcher: the index checked and built if needed, then trusted for twice `every`."""
    try:
        _refresh_index()
    except Exception:   # noqa: BLE001 -- a bank mid-pull: the search checks for itself until the next look
        return
    _index_cache["trust"] = 2 * every


def _watch(every: float) -> None:
    while True:
        watch_once(every)
        time.sleep(every)


def _start_watch(work: Callable) -> None:
    """The watcher's thread (tests/conftest.py starts none)."""
    threading.Thread(target=work, name="plan-index", daemon=True).start()


_watching = []


def watch_in_background(every: float = WATCH_SECONDS) -> None:
    """
    Build the plan index as the server starts, and keep it up to date from then on, in the background, so
    no search waits for it (Michele, 2026-11-29: "no 7 sec wait"). Once per process.
    """
    if _watching:
        return
    _watching.append(every)
    _start_watch(lambda: _watch(every))


def open_bank_problem() -> str:
    """What is missing for the open bank to be searched, in a sentence; "" when it is there."""
    from agents.open_bank import status
    return status()["problem"]


def not_built_text(missing: Optional[str] = None) -> str:
    """What the Planner reads when there is nothing to search: why, and how to fix it."""
    missing = open_bank_problem() if missing is None else missing
    return NOT_BUILT_BECAUSE.format(why=missing or "The plan library is empty.")


def chosen_count() -> int:
    """How many the pipeline in use shows (its plan block's `similar_questions`); 0 when it plans otherwise."""
    from agents import pipelines
    try:
        pipeline = pipelines.chosen()
    except pipelines.PipelineProblem:
        pipeline = pipelines.get(pipelines.DEFAULT)
    return int(pipeline.plan_settings.get("similar_questions", 0)) if pipeline.plan_block == "planner" else 0


def plan_text_of(entry) -> str:
    """The plan a library entry gives the Planner to start from: a bank question's agreed plan, else the
    plan code writes from its form (the open bank's `_description.md` is the same text)."""
    from agents.plan_form import to_plan_text
    return (entry.plan or "").strip() or to_plan_text(entry.form()).strip()


def where_from(entry) -> str:
    """Where a library entry comes from, as the person is told (Michele, 2026-11-26: "specify where it comes from")."""
    golden = ", a golden question" if getattr(entry, "golden", False) else ""   # agents/golden.py
    if entry.kind == "bank":
        return f"your bank, {entry.source}{golden}"
    community = getattr(entry, "community", "")   # agents/community_banks.py
    if community:
        from agents.community_banks import shown_name
        return f"the community bank {shown_name(community)} ({entry.source}, licence {entry.licence or 'not stated'}){golden}"
    return f"the open bank ({entry.source or entry.topic}, {entry.licence}){golden}".replace(", )", ")")


class SimilarQuestions:
    """One planning conversation's similar questions: what was searched, what was found, what to show."""

    def __init__(self, k: int = 3, index=None, exclude: Optional[Callable] = None,
                 load: Optional[Callable] = default_index, readers: Optional[Callable] = None, question: str = ""):
        self.k = k
        self._index = index
        self.load = load                # the library is read on the first search, not when a plan starts
        self.exclude = exclude          # the bench leaves out the question being planned
        self.words = ""
        self.proposals = []
        self.searched_with_plan = False
        self.searches = []              # the words of each search, the draft's as "(the first draft)"
        self.missing = ""               # what keeps the open bank out of the search, when the library is loaded
        # `readers()` -> (finder, reader) when the pipeline reads the plans like the documentation (the
        # docs_reader tool, 2026-11-26): code shortlists, the finder chooses, a reader per plan proposes it
        # whole or quotes what is worth taking. None: code's list alone, as before.
        self.readers = readers
        self.wholes = []                # the plans the last search proposed whole (docs_reader.WholeChoice)
        self.ever_whole = []            # every plan any search proposed whole, by id (for the bench's record)
        self.wholes_seen = []           # every WholeChoice any search made, for the cards' why and differs
        self.pieces = []                # (label, lines) it quoted
        self.shelf = {}                 # id -> PlanEntry of every plan shown so far: what start_from may name
        self.responses = []             # the finder's and readers' calls, for the costs
        self.question = question        # the question's file, so the choices log pairs a search with its cards

    def _read(self, request: str) -> None:
        """The finder and the readers over the plans just shortlisted: the whole proposals and the pieces."""
        from agents.docs_reader import PlanShelfItem, consult, plans_corpus
        finder, reader = self.readers()
        def shown(entry) -> str:
            # A golden question's plan comes with why it is golden (agents/golden.py).
            why = (getattr(entry, "golden_why", "") or "").strip()
            return f"WHY IT IS A GOLDEN QUESTION:\n{why}\n\n{plan_text_of(entry)}" if why else plan_text_of(entry)
        items = {entry.id: PlanShelfItem(entry.title, entry.topic, self._asks(entry), shown(entry), where_from(entry))
                 for entry, _score in self.proposals}
        found = consult(request, finder, reader, corpus=plans_corpus(items), rounds=1)
        self.responses += found.responses
        self.wholes, self.pieces = found.wholes, found.blocks
        self.ever_whole += [choice.key for choice in found.wholes if choice.key not in self.ever_whole]
        self.wholes_seen += found.wholes

    @staticmethod
    def _asks(entry) -> str:
        form = entry.form()
        return re.sub(r"\s+", " ", form.get("GOAL") or form.get("ASKS") or entry.description or "")[:160]

    @property
    def index(self):
        if self._index is None and self.load is not None:
            self._index, self.load = self.load(), None
            self.missing = open_bank_problem()
        return self._index

    def ask(self, tool_input: dict) -> str:
        """
        `similar_questions` as the Planner calls it: the request restated (REQUEST_FIELDS). One that says what is
        missing is not searched: the Planner asks the person first. Plain `words` (the tool before 2026-11-28,
        still what the benches send) are searched as they are.
        """
        fields = request_fields(tool_input)
        if not fields and (tool_input or {}).get("words"):
            return self.search(str(tool_input["words"]))
        if "missing" in fields and self.k > 0:
            record("not_searched", question=self.question, request=fields)
            return ASK_FIRST.format(missing=fields["missing"].rstrip("."))
        return self.search(request_search_text(fields), request=request_text(fields), fields=fields)

    def search(self, words: str, request: str = "", fields: Optional[dict] = None) -> str:
        """The search itself, with these words; `request`, the request as the finder and readers read it."""
        if self.k <= 0:
            return OFF
        if self.index is None:
            return not_built_text(self.missing)
        self.words = str(words or "").strip()
        self.searches.append(self.words)
        about = (f"THE QUESTION BEING PLANNED (the request, as the Planner restated it):\n{request}" if request
                 else f"THE QUESTION BEING PLANNED (the Planner's search words): {self.words}")
        self._propose(self.words, about)
        record("searched", question=self.question, request=fields or {"words": self.words},
               found=[entry.id for entry, _score in self.proposals],
               proposed=[choice.key for choice in self.wholes])
        found = self.listing() or NONE_FOUND
        # Said on the first search only: once is enough for the person to hear it.
        first = len(self.searches) == 1
        return found + "\n\n" + ONLY_OWN_BANKS.format(why=self.missing) if self.missing and first else found

    def with_plan(self, plan: str) -> str:
        """
        The second search, once, on the first saved draft: the listing when something new turned up, else "".
        """
        if self.searched_with_plan or self.k <= 0 or self.index is None:
            return ""
        self.searched_with_plan = True
        self.searches.append("(the first draft)")
        before = [entry.id for entry, _ in self.proposals]
        words = f"{self.words} {plan_words(plan)}".strip()
        shortlist = self.index.propose(words, k=self._shortlist_size(), exclude=self.exclude)
        if not shortlist or [entry.id for entry, _ in shortlist] == before:
            return ""
        self._propose(words, f"THE PLAN DRAFTED SO FAR:\n{plan.strip()}", shortlist)
        return self.listing()

    def _shortlist_size(self) -> int:
        return max(self.k, SHORTLIST_PLANS) if self.readers is not None else self.k

    def _propose(self, words: str, request: str, shortlist: Optional[list] = None) -> None:
        """Code's shortlist, then, with the readers on, what they propose whole and quote."""
        self.proposals = shortlist if shortlist is not None else self.index.propose(
            words, k=self._shortlist_size(), exclude=self.exclude)
        self.shelf.update({entry.id: entry for entry, _score in self.proposals})
        self.wholes, self.pieces = [], []
        if self.readers is not None and self.proposals:
            self._read(request)

    def close_to(self, plan: str):
        """The plan proposed whole that `plan` was clearly taken from (CLOSE_ENOUGH), or None."""
        mine, best, chosen = _words(plan), 0.0, None
        for plan_id in self.ever_whole:
            entry = self.shelf.get(plan_id)
            theirs = _words(plan_text_of(entry)) if entry else set()
            share = len(mine & theirs) / len(theirs) if theirs else 0.0
            if share > best:
                best, chosen = share, entry
        return chosen if best >= CLOSE_ENOUGH else None

    def candidates(self, ids: list, question_xml=None) -> list:
        """
        The cards for show_similar: each plan shown so far that `ids` names (at most MAX_SHOWN, in that order),
        with where it is from, why it fits and how it differs (a reader's words when it proposed it whole), its
        plan, and its question's XML (`question_xml(entry)`, "" when not on this machine).
        """
        reasons = {choice.key: choice for choice in self.wholes_seen}
        cards = []
        for plan_id in [str(i).strip().strip("`") for i in ids or []][:MAX_SHOWN]:
            entry = self.shelf.get(plan_id)
            if entry is None:
                raise ValueError(f"No plan {plan_id!r} was shown. The ids shown: {', '.join(self.shelf) or 'none yet'}.")
            reason = reasons.get(plan_id)
            cards.append({"id": entry.id, "title": entry.title, "where": where_from(entry),
                          "why": reason.reason if reason else "", "differs": reason.differences if reason else "",
                          "plan": plan_text_of(entry), "xml": question_xml(entry) if question_xml else ""})
        return cards

    def start(self, plan_id: str):
        """(entry, plan text) for start_from: a plan a search showed; ValueError naming the ids when not."""
        entry = self.shelf.get(str(plan_id or "").strip().strip("`"))
        if entry is None:
            shown = ", ".join(self.shelf) or "none yet: call similar_questions first"
            raise ValueError(f"No plan {plan_id!r} was shown. The ids shown: {shown}.")
        return entry, plan_text_of(entry)

    def listing(self) -> str:
        """
        What the Planner reads. With the readers on: the plans proposed whole first (each with its id, where
        it is from, why it fits, how it differs, the plan), then the lines quoted from others, then the rest
        by name. Without: the plans code found, each with its id, where from and its plan as rows.
        Agent-facing wording: DRAFT for Michele, 2026-11-26.
        """
        if self.readers is not None and (self.wholes or self.pieces):
            return self._read_listing()
        from agents.plan_form import to_rows
        blocks = []
        for number, (entry, _score) in enumerate(self.proposals[:self.k], 1):
            rows = to_rows(entry.form(), keywords=False)
            rows = "\n".join(line for line in rows.splitlines() if not line.startswith("SOURCE |"))
            blocks.append(f"{number}. {entry.title} — {entry.topic or entry.source} ({where_from(entry)})\n"
                          f"ID: {entry.id}\n{rows}")
        if not blocks:
            return ""
        return ("SIMILAR QUESTIONS (found by code; ideas for this plan, or start_from one the person wants):\n\n"
                + "\n\n".join(blocks))

    def _read_listing(self) -> str:
        entries = {entry.id: entry for entry, _score in self.proposals}
        parts = []
        if self.wholes:
            parts.append("PROPOSED WHOLE (a docs reader's proposal; offer it to the person, and with their yes "
                         "call start_from with its id):\n\n" + "\n\n".join(
                             f"{entries[c.key].title} — FROM: {c.source}\nID: {c.key}\nWHY: {c.reason}\n"
                             f"DIFFERS: {c.differences}\n\n{c.text.strip()}"
                             for c in self.wholes if c.key in entries))
        def entry_of(label: str) -> Optional[str]:
            # A passage's label is its plan's id, sometimes with a note after it; ids hold spaces (a bank's name).
            return next((key for key in entries if label == key or label.startswith(key + " ")), None)

        if self.pieces:
            parts.append("WORTH TAKING FROM SIMILAR PLANS (quoted):\n\n" + "\n\n".join(
                f"=== {label} (FROM: {where_from(entries[entry_of(label)]) if entry_of(label) else '?'}) ===\n{lines}"
                for label, lines in self.pieces))
        named = {c.key for c in self.wholes} | {entry_of(label) for label, _lines in self.pieces}
        rest = [entry for entry, _score in self.proposals if entry.id not in named]
        if rest:
            parts.append("ALSO CLOSE: " + "; ".join(f"{e.title} (ID: {e.id}, {where_from(e)})" for e in rest))
        return "SIMILAR QUESTIONS:\n\n" + "\n\n".join(parts)

    def block(self) -> str:
        """For the system prompt's tail: what the last search found, "" before any."""
        return self.listing()
