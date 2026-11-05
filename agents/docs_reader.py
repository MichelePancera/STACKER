"""
STACK's documentation for one step, in a few quoted lines (Michele, 2026-11-04).

B6 asked for boxes shown by the student's choice; STACK documents the block that
does it (`[[reveal]]`), and no step had read that page: each Small-steps agent
reads sheets fixed by its job. Michele: the agents must get the right parts of
the documentation, and their context must stay small. So two small agents sit
between the documentation and the step, each with one job and a small context:

- The docs finder reads the index (the cheat-sheets' MANIFEST.md: one row per
  page, what it covers, ~3,800 tokens) with the plan and the step, and names at
  most MAX_PAGES pages. It never sees the pages.
- Code cuts each page into parts at its headings, PART_CHARS at most. The
  pages are our cheat-sheets, the summaries with the traps we checked on the
  engine, not STACK's full pages (Michele: the summaries are where to start).
  A docs reader reads each part on its own, all at once: the request and that
  one part, never the index.
  It copies out the lines the request needs, and code checks that every copied
  line is in the part, so nothing reaches the step that the documentation
  doesn't say.
- When no part had anything for the request, the finder is asked once more,
  told which pages were read (DOCS_ROUNDS). Code decides it, not the reader: a
  reader sees one part and can't tell what the whole is missing.

Michele's own design had the reader ask the finder for more; it is that, with
code passing the request. agents/small_steps.py calls `consult` before the
Maxima core and the question text, and for an author's ASK line.
"""

import contextvars
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents.definitions import agent_prompt
from agents.examples_catalog import index_text
from agents.progress_log import emit
from agents.retriever import load_manifest, load_sheets, partition_sheet_paths

# Pages and examples the finder may name for one request (its prompt says so, `{max_pages}`): one lookup
# serves the whole question since 2026-11-04 afternoon, where each job had three of each shelf before.
MAX_PAGES = 5
# A part a reader reads: about 2,500 tokens. Most sheets are one part (median ~640 tokens); the longest
# (~3,200) is two.
PART_CHARS = 10_000
# Parts read at once; any more wait their turn.
READERS_AT_ONCE = 8
# The finder's rounds for an author's question: the first, and one more when nothing was found. A lookup
# for the question or a failed round has one (Michele, 2026-11-04: a few calls a build, not dozens).
DOCS_ROUNDS = 2
_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
_HEADING = re.compile(r"^#{1,4} ", re.M)
# An example's fields view is cut at its own headings: QUESTIONTEXT:, INPUT ans1:, PRT prt1:, QTEST 1:.
_FIELD_HEADING = re.compile(r"^[A-Z][A-Z]+(?: [\w.]+)?:\s*$", re.M)


class DocsReplyError(ValueError):
    """A finder's or reader's reply that doesn't read; the message says what is wrong."""


@dataclass
class Consultation:
    """What one request got: the quoted lines, ready to paste, and the trace."""
    text: str = ""                                  # "" when nothing was found
    pages: list = field(default_factory=list)       # the sheets the finder named, in order
    quotes: int = 0                                 # quoted passages kept
    responses: list = field(default_factory=list)   # every call's response, for the costs
    blocks: list = field(default_factory=list)      # (label, quote) of each passage kept, in order


@dataclass
class Corpus:
    """
    A collection the desk reads (Michele, 2026-11-04: the examples read like the documentation): its
    index for the finder, and each item cut into parts for the readers.
    """
    noun: str                          # what the finder is asked for: "pages", "examples"
    index: str                         # one row per item, never the items themselves
    known: set                         # the items' ids
    parts: Callable[[str], list]       # an id -> [(label, text)]
    resolve: Callable[[list], tuple]   # the finder's lines -> (the ids they name, the lines that name none)


def docs_corpus(sheets: dict) -> Corpus:
    """Our cheat-sheets, by the manifest."""
    return Corpus("pages", load_manifest(), set(sheets), lambda path: parts_of(path, sheets), partition_sheet_paths)


def one_index(docs: Optional[Corpus], examples: Optional[Corpus]) -> Optional[Corpus]:
    """
    The shelves as one collection with one index (Michele, 2026-11-04: the examples are part of the
    documentation): the finder reads both tables in one call and names pages and examples together.
    """
    shelves = [corpus for corpus in (docs, examples) if corpus is not None]
    if len(shelves) < 2:
        return shelves[0] if shelves else None

    def resolve(lines: list) -> tuple:
        pages, rest = docs.resolve(lines)
        named, unknown = examples.resolve(rest)
        return pages + named, unknown
    index = (f"STACK'S DOCUMENTATION, one row per page:\n{docs.index}\n\n"
             f"SOLVED EXAMPLES, one row per example question:\n{examples.index}")
    return Corpus("pages and examples", index, docs.known | examples.known,
                  lambda key: docs.parts(key) if key in docs.known else examples.parts(key), resolve)


def examples_corpus(examples: dict) -> Corpus:
    """The examples catalog (agents/examples_catalog.py), each example's fields cut at their headings."""
    def resolve(lines: list) -> tuple:
        # An id written as a file (`Radio.md`, `Radio.xml`) names the same example: one reading (the trial
        # of 2026-11-04 lost a retry to it).
        named = [re.sub(r"\.(md|xml)$", "", line) for line in lines]
        return [n for n in named if n in examples], [n for n in named if n not in examples]
    return Corpus("examples", index_text(examples), set(examples),
                  lambda key: [(key, part) for part in split_page(examples[key].fields, PART_CHARS, _FIELD_HEADING)],
                  resolve)


# --- The pages and their parts (code) ------------------------------------------------------------

def split_page(text: str, limit: int = PART_CHARS, heading=_HEADING) -> list:
    """The page cut at its headings into parts of at most `limit` characters (a longer section at its paragraphs)."""
    starts = [m.start() for m in heading.finditer(text)]
    sections = [text[a:b] for a, b in zip([0] + starts, starts + [len(text)]) if text[a:b].strip()]
    pieces = []
    for section in sections:
        if len(section) <= limit:
            pieces.append(section)
            continue
        current = ""
        for paragraph in re.split(r"(?<=\n)\n", section):
            if current and len(current) + len(paragraph) > limit:
                pieces.append(current)
                current = ""
            current += paragraph
        if current.strip():
            pieces.append(current)
    parts, current = [], ""
    for piece in pieces:
        if current and len(current) + len(piece) > limit:
            parts.append(current.strip())
            current = ""
        current += piece
    if current.strip():
        parts.append(current.strip())
    return parts


def parts_of(sheet_path: str, sheets: dict) -> list:
    """(label, text) for each part a reader reads of one cheat-sheet, its front matter left out."""
    return [(sheet_path, text)
            for text in split_page(_FRONT_MATTER.sub("", sheets.get(sheet_path, ""), count=1), PART_CHARS)]


# --- The replies (code) --------------------------------------------------------------------------

def parse_pages(text: str, corpus, read: tuple = ()) -> list:
    """The finder's pages: items the corpus has (a dict of sheets reads as ours), not read before, at most MAX_PAGES."""
    corpus = docs_corpus(corpus) if isinstance(corpus, dict) else corpus
    body = re.split(r"^\s*PAGES:\s*$", text or "", maxsplit=1, flags=re.M)
    if len(body) < 2:
        raise DocsReplyError("Start the reply with `PAGES:`, then one path per line, as the index writes them.")
    asked = [line.strip().strip("-*` ").strip() for line in body[1].splitlines() if line.strip()]
    found, unknown = corpus.resolve(asked)
    if unknown:
        raise DocsReplyError(f"Not in the index: {', '.join(f'`{u}`' for u in unknown)}. "
                             f"Name {corpus.noun} by their path in the index's first column.")
    return [path for path in dict.fromkeys(found) if path in corpus.known and path not in read][:MAX_PAGES]


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def parse_quotes(text: str, part: str) -> list:
    """
    The reader's quotes, [] for NOTHING: only the lines that are in the part as written. A code fence
    is formatting, and a line of the reader's own (a remark between two quotes) isn't kept; when no
    line of the reply is in the part, it is sent back (the trial of 2026-11-04: the reveal example
    quoted right, fenced in ``` with a sentence of its own, and the whole reply was refused twice).
    """
    if re.match(r"^\s*NOTHING\b", text or ""):
        return []
    blocks = [b.strip("\n") for b in re.split(r"^\s*QUOTE:\s*$", text or "", flags=re.M)[1:]]
    if not blocks:
        raise DocsReplyError("Reply with the lines under `QUOTE:`, or only `NOTHING`.")
    whole = _flat(part)
    kept, first_wrong = [], ""
    for block in blocks:
        lines = [line for line in block.splitlines() if not re.match(r"^\s*```", line)]
        found = [line for line in lines if _flat(line) and _flat(line) in whole]
        first_wrong = first_wrong or next((line for line in lines if _flat(line) and _flat(line) not in whole), "")
        if found:
            kept.append("\n".join(found))
    if not kept:
        raise DocsReplyError(f"`{first_wrong.strip()[:80]}` isn't in the part as written: copy the lines exactly, "
                             "never reword them.")
    return kept


# --- The calls --------------------------------------------------------------------------------------

def _ask(backend, agent: str, message: str, parse, responses: list, tail: Optional[str] = None,
         values: Optional[dict] = None):
    """One call read by `parse`; a reply that doesn't read is asked once more, free. None when it fails twice."""
    reply_message = message
    for _attempt in range(2):
        response = backend.generate(system_prompt=agent_prompt(agent, **(values or {})), user_message=reply_message,
                                    agent_label=agent, system_prompt_tail=tail, strip_code_fence=False)
        responses.append(response)
        try:
            return parse(response.text or "")
        except DocsReplyError as problem:
            reply_message = f"{message}\n\nYOUR LAST REPLY DIDN'T READ: {problem}"
    return None


def _find(finder, request: str, corpus: Corpus, suggested: list, read: list, responses: list) -> list:
    parts = [f"THE REQUEST:\n{request}"]
    if suggested:
        parts.append("SUGGESTED BY THE PLANNER OR BY CODE (a hint, not an order):\n" + "\n".join(dict.fromkeys(suggested)))
    if read:
        parts.append("ALREADY READ, WITH NOTHING FOR THE REQUEST (never name them again):\n" + "\n".join(read))
    emit("docs_finder", "finding", f"choosing the {corpus.noun} the step needs...")
    # The index is the same for every request: after the instructions, where the provider caches it (the
    # trial of 2026-11-04 read 4,834 tokens of it a call where it came after the request).
    pages = _ask(finder, "docs_finder", f"Which {corpus.noun} does this need?\n\n" + "\n\n".join(parts),
                 lambda text: parse_pages(text, corpus, tuple(read)), responses,
                 tail=f"THE INDEX ({corpus.noun}):\n{corpus.index}", values={"max_pages": str(MAX_PAGES)})
    return pages or []


def _read_part(reader, request: str, label: str, part: str, responses: list) -> list:
    message = f"THE REQUEST:\n{request}\n\nTHE PART ({label}):\n{part}"
    return _ask(reader, "docs_reader", message, lambda text: parse_quotes(text, part), responses) or []


def consult(request: str, finder, reader, suggested: Optional[list] = None, sheets: Optional[dict] = None,
            corpus: Optional[Corpus] = None, rounds: int = DOCS_ROUNDS) -> Consultation:
    """
    What `request` needs from `corpus` (our cheat-sheets when none is given), quoted: the finder names
    items, a reader reads each part, code keeps the lines that are really there. `suggested` are items
    the Planner or code named.
    """
    if corpus is None:
        corpus = docs_corpus(sheets if sheets is not None else load_sheets())
    suggested = [path for path in (suggested or []) if path in corpus.known]
    result = Consultation()
    read = []
    for _round in range(rounds):
        pages = _find(finder, request, corpus, suggested if not read else [], read, result.responses)
        if not pages:
            break
        result.pages += pages
        jobs = [(page, label, text) for page in pages for label, text in corpus.parts(page)]
        emit("docs_reader", "reading", f"reading {len(jobs)} part(s) of {', '.join(pages)}...")
        with ThreadPoolExecutor(max_workers=max(1, min(READERS_AT_ONCE, len(jobs)))) as pool:
            futures = [pool.submit(contextvars.copy_context().run, _read_part, reader, request, label, text,
                                   result.responses) for _page, label, text in jobs]
            found = [(label, quote) for (_page, label, _text), future in zip(jobs, futures)
                     for quote in future.result()]
        if found:
            # A passage whose every line was quoted already goes (the trial of 2026-11-04: CASText's line on
            # the input tags came twice, from two readers).
            seen, blocks = set(), []
            for label, quote in found:
                lines = {_flat(line) for line in quote.splitlines() if _flat(line)}
                if not lines <= seen:
                    seen |= lines
                    blocks.append(f"=== {label} ===\n{quote}")
                    result.blocks.append((label, quote))
            result.text, result.quotes = "\n\n".join(blocks), len(blocks)
            break
        read += pages
    emit("docs_reader", "done", f"{result.quotes} passage(s) quoted from {len(result.pages)} page(s)")
    return result


# --- The desk a build asks at (both pipelines, the same three moments) ------------------------------

QUOTED = "STACK'S DOCUMENTATION FOR THIS (quoted from it):"
QUOTED_EXAMPLES = "SOLVED EXAMPLES FOR THIS (pieces quoted from them):"


class ReferenceDesk:
    """
    A library's reference desk for one build: where its authors get STACK's documentation, in
    quoted lines, at the same moments in every pipeline (Michele, 2026-11-04: "perché non uguale
    nelle due pipelines?"), a few calls a build:
    - at the start, once, for the whole question (`for_job`);
    - after a failed round, once, for what went wrong in it (`for_failure`), with the sheets code
      knows the failure calls for as hints;
    - an author's question (`answer`): Small steps' ASK line, ours' ask_docs tool.
    The documentation has shelves, each on its own switch: our cheat-sheets (the docs_reader tool) and
    the solved examples (the examples_reader tool), read as one, from one index (Michele, 2026-11-04:
    "non c'è differenza fra come venga trattato un pezzo e l'altro della documentazione"); the quotes
    come back under each shelf's heading. A pipeline that turns the docs_reader tool on gets nothing
    else of the documentation: no whole sheet, no page. Every call it made is in `responses`, for the
    costs; every sheet or example it read in `pages`.
    """

    def __init__(self, plan: str, finder, reader, suggested: Optional[list] = None, sheets: Optional[dict] = None,
                 docs: bool = True, examples: Optional[dict] = None):
        self.plan = plan
        self.finder, self.reader = finder, reader
        self.suggested = list(suggested or [])
        self.sheets = sheets if sheets is not None else load_sheets()
        self.docs = docs_corpus(self.sheets) if docs else None
        self.examples = examples_corpus(examples) if examples else None
        self.corpus = one_index(self.docs, self.examples)
        self.responses, self.pages = [], []
        self._asked = {}   # request -> its quotes: the same request isn't paid twice in a build
        self._lock = threading.Lock()   # Small steps' core candidates ask at once

    def _read(self, request: str, hints: tuple = (), rounds: int = 1) -> str:
        """`request` looked up once on every shelf, each one's quotes under its heading; "" when none has any."""
        if self.corpus is None:
            return ""
        key = request + "\n" + "\n".join(hints)
        with self._lock:
            if key in self._asked:
                return self._asked[key]
        found = consult(request, self.finder, self.reader, suggested=[*self.suggested, *hints], corpus=self.corpus,
                        rounds=rounds)
        docs = [f"=== {label} ===\n{quote}" for label, quote in found.blocks if self.docs and label in self.docs.known]
        examples = [f"=== {label} ===\n{quote}" for label, quote in found.blocks
                    if not (self.docs and label in self.docs.known)]
        text = "\n\n".join(f"{heading}\n" + "\n\n".join(blocks)
                            for heading, blocks in ((QUOTED, docs), (QUOTED_EXAMPLES, examples)) if blocks)
        with self._lock:
            self.responses += found.responses
            self.pages += [page for page in found.pages if page not in self.pages]
            self._asked[key] = text
        return text

    def for_job(self, job: str) -> str:
        """The quoted lines for `job` (the whole question, or what one author writes), headed; "" when none."""
        return self._read(f"THE PLAN:\n{self.plan}\n\nTHE STEP: {job}")

    def for_failure(self, job: str, failure: str, hints: tuple = ()) -> str:
        """The quoted lines for what went wrong in `job`, headed; "" when there are none."""
        return self._read(f"THE PLAN:\n{self.plan}\n\nTHE STEP: {job}\n\nWHAT WENT WRONG:\n{failure}", tuple(hints))

    def answer(self, question: str) -> str:
        """An author's question answered in quoted lines, or a plain word that the desk has nothing."""
        text = self._read(f"THE QUESTION: {question}\n\nTHE PLAN (what it is for):\n{self.plan}", rounds=DOCS_ROUNDS)
        return text or "(nothing in STACK's documentation or its examples on this)"
