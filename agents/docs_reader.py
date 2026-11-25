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

Since 2026-11-05, for the examples (STACK's whole library, about 2,500 questions):
- code shortlists them first (agents/examples_search.py): the finder sees
  SHORTLIST rows, not one per example (~60,000 tokens);
- a quote from an example is widened by code to the whole unit it sits in
  (a NODE, an INPUT, the question variables, a [[reveal]] block): Michele,
  "quote bigger pieces, whole fields or the meaningful unit of a field".
  `p2: expand(p1)` says nothing without p1, and a small model copies an expert
  idiom without its structure (bench case B77: inpart, fullmap).
"""

import contextvars
import posixpath
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents.definitions import agent_prompt
from agents.examples_catalog import STACK_BLOCKS, index_text
from agents.examples_catalog import ALWAYS_SHOWN
from agents.examples_search import SHORTLIST, ExampleIndex, goal_words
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
# The longest unit a quote from an example is widened to: about 750 tokens, a third of a part. A unit
# past it (a question's fifty lines of helper functions, a long question text) would fill a small
# model's context with what the request didn't ask for, and a lookup quotes from up to MAX_PAGES
# examples: so that quote stays as the reader made it.
UNIT_CHARS = 3_000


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
    # (id, quote, the part it is from) -> the text kept for it; None keeps every quote as the reader made it
    # (the cheat-sheets: their lines are written to be read alone).
    widen: Optional[Callable[[str, str, str], str]] = None
    # The items whose quotes come back as whole units (the examples): `consult` compares such a passage
    # only with the earlier ones of the same item, never with the lines of all the others put together.
    units: set = field(default_factory=set)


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
    def widen(key: str, quote: str, part: str) -> str:
        shelf = docs if key in docs.known else examples
        return shelf.widen(key, quote, part) if shelf.widen else quote
    # The documentation's table comes first: it is the same for every request, so the provider can cache
    # it; the examples' table after it is the request's shortlist (ReferenceDesk), different each time.
    index = (f"STACK'S DOCUMENTATION, one row per page:\n{docs.index}\n\n"
             f"SOLVED EXAMPLES, one row per example question:\n{examples.index}")
    return Corpus("pages and examples", index, docs.known | examples.known,
                  lambda key: docs.parts(key) if key in docs.known else examples.parts(key), resolve,
                  widen if (docs.widen or examples.widen) else None, docs.units | examples.units)


def examples_corpus(examples: dict, view: Optional[Callable[[str], str]] = None) -> Corpus:
    """
    The examples catalog (agents/examples_catalog.py), each example's fields cut at their headings.
    `view` turns an example's fields into the form the step reads before they are cut (Small steps
    passes the fields as its steps; None reads them as the fields view writes them). A quote is widened
    to its whole unit (`widen_quote`).
    """
    def resolve(lines: list) -> tuple:
        # An id written as a file (`Radio.md`, `Radio.xml`) names the same example: one reading (the trial
        # of 2026-11-04 lost a retry to it).
        named = [re.sub(r"\.(md|xml)$", "", line) for line in lines]
        return [n for n in named if n in examples], [n for n in named if n not in examples]

    def parts(key: str) -> list:
        fields = examples[key].fields
        return [(key, part) for part in split_page(view(fields) if view else fields, PART_CHARS, _FIELD_HEADING)]
    return Corpus("examples", index_text(examples), set(examples), parts, resolve,
                  lambda _key, quote, part: widen_quote(quote, part), set(examples))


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


# --- An example's whole units (code) -----------------------------------------------------------------
#
# Michele, 2026-11-05: "quote bigger pieces, whole fields or the meaningful unit of a field". The reader
# still chooses the lines; code widens each quote to the unit it sits in, inside the part read:
# - in the question's or a PRT's variables: the whole section, its heading included;
# - in a PRT: the whole NODE block, headed by its `PRT name:` line when that line is in the part (a quote
#   on the PRT's own lines, before its nodes, gets the whole PRT);
# - in an INPUT or a QTEST: the whole block;
# - in a text field (the question text, the general or specific feedback, the question note): the
#   CASText block around it, [[reveal ...]] ... [[/reveal]], or else its paragraph. A node's feedback
#   line comes with its node, which holds it.
# A unit longer than UNIT_CHARS stays as quoted. Lines before the part's first heading (a long field cut
# in two) can't be told apart, so they widen to their paragraph.

# The fields view's headings that open a unit (agents/author_fields.py's format_author_fields), each
# with the kind of unit it opens. Any other heading-like line (`SYNTAXHINT: `, `OPTIONS: `) is a line of
# the block it is in.
_UNIT_HEADING = re.compile(r"^(?:([A-Z]+)|(INPUT|PRT|NODE|QTEST) ([\w.]+)):[ \t]*$")
_FIELD_KIND = {"QUESTIONTEXT": "text", "GENERALFEEDBACK": "text", "SPECIFICFEEDBACK": "text",
               "QUESTIONNOTE": "text", "QUESTIONVARIABLES": "variables", "FEEDBACKVARIABLES": "variables",
               "PENALTY": "other", "DEVIATIONS": "other"}
# A CASText block's opening or closing tag; `[[input:ans1]]` and a Maxima list (`[[1,2],[3,4]]`) are none.
_CASTEXT_TAG = re.compile(r"\[\[\s*(/?)\s*([a-z_]+)(?=[\s\]/])(.*?)\]\]")
_CASTEXT_NAMES = set(STACK_BLOCKS) | {"lang", "comment", "todo"}


def _unit_headings(lines: list) -> list:
    """(line, kind) of every line of the part that opens a unit, in order."""
    found, in_qtest = [], False
    for number, line in enumerate(lines):
        match = _UNIT_HEADING.match(line)
        if not match:
            continue
        word, named = match.group(1), (match.group(2) or "").lower()
        kind = _FIELD_KIND.get(word) if word else named
        # A QTEST lists its inputs as `INPUT ans1: value`, and an empty one reads like a heading: a real
        # INPUT block starts with its TYPE line.
        if kind == "input" and in_qtest and not (number + 1 < len(lines) and lines[number + 1].startswith("TYPE:")):
            continue
        if kind:
            found.append((number, kind))
            in_qtest = kind == "qtest"
    return found


def _block_end(lines: list, start: int, stop: int) -> int:
    """The last line before `stop` that isn't blank, at `start` at least."""
    end = stop - 1
    while end > start and not lines[end].strip():
        end -= 1
    return end


def _paragraph(lines: list, low: int, high: int, line: int) -> list:
    """The lines between blank lines around `line`, inside low..high."""
    first, last = line, line
    while first > low and lines[first - 1].strip():
        first -= 1
    while last < high and lines[last + 1].strip():
        last += 1
    return list(range(first, last + 1))


def _castext_block(lines: list, low: int, high: int, line: int, quote: str) -> Optional[list]:
    """The lines of the innermost CASText block in low..high that holds the quote on `line`, None when none."""
    blocks, open_tags = [], []   # (first line, last line, the block's text when on one line)
    for number in range(low, high + 1):
        for tag in _CASTEXT_TAG.finditer(lines[number]):
            closing, name, rest = tag.group(1), tag.group(2), tag.group(3)
            if name not in _CASTEXT_NAMES or (not closing and rest.rstrip().endswith("/")):
                continue   # not a block, or one that closes itself (`[[adaptauto .../]]`): it holds nothing
            if not closing:
                open_tags.append((name, number, tag.start()))
                continue
            while open_tags and open_tags[-1][0] != name:   # a block left open inside it
                open_tags.pop()
            if open_tags:
                _name, first, column = open_tags.pop()
                blocks.append((first, number, lines[number][column:tag.end()] if first == number else ""))
    # A block on one line holds the quote only when the quote is inside it, not just on the same line.
    holding = [(first, last) for first, last, text in blocks if first <= line <= last
               and (first < last or _flat(quote) in _flat(text))]
    if not holding:
        return None
    first, last = min(holding, key=lambda span: span[1] - span[0])
    return list(range(first, last + 1))


def _unit_of(lines: list, headings: list, line: int, quote: str) -> list:
    """The lines of the unit `line` sits in (see above), in order."""
    owners = [n for n, (start, _kind) in enumerate(headings) if start <= line]
    if not owners:
        return _paragraph(lines, 0, (headings[0][0] - 1) if headings else len(lines) - 1, line)
    n = owners[-1]
    start, kind = headings[n]
    end = _block_end(lines, start, headings[n + 1][0] if n + 1 < len(headings) else len(lines))
    if kind == "text":
        return _castext_block(lines, start + 1, end, line, quote) or _paragraph(lines, start, end, line)
    if kind == "node":
        # The PRT it belongs to: the nearest PRT heading before it with only its own parts between.
        prt = None
        for earlier, earlier_kind in reversed(headings[:n]):
            if earlier_kind == "prt":
                prt = earlier
            if earlier_kind not in ("node", "variables"):
                break
        return ([prt] if prt is not None else []) + list(range(start, end + 1))
    if kind == "prt":
        # The PRT's own lines (its VALUE): the whole PRT, through its last node.
        after = next((m for m in range(n + 1, len(headings)) if headings[m][1] not in ("node", "variables")),
                     len(headings))
        end = _block_end(lines, start, headings[after][0] if after < len(headings) else len(lines))
    return list(range(start, end + 1))


def _locate(lines: list, quoted: str) -> list:
    """
    Where a quoted line is in the part: (first, last) of each place, a line or a run of wrapped lines.
    The lines that are the quote come first, and only when none is does a line that contains it count
    (review of 2026-11-05: `TANS: ta` was found inside an input's `TANS: ta+c`, before the node's own
    `TANS: ta`, and the step got the input in place of the line the reader quoted).
    """
    wanted = _flat(quoted)
    for matches in (lambda line: _flat(line) == wanted, lambda line: wanted in _flat(line)):
        places = [(n, n) for n, line in enumerate(lines) if matches(line)]
        if places:
            return places
    places = []
    for first in range(len(lines)):   # a line the part wraps, quoted joined
        joined = ""
        for last in range(first, len(lines)):
            joined = _flat(f"{joined} {lines[last]}")
            if wanted in joined:
                places.append((first, last))
                break
            if len(joined) > len(wanted) + len(_flat(lines[first])):
                break
    return places


def widen_quote(quote: str, part: str, limit: Optional[int] = None) -> str:
    """
    A quote from an example's part widened to the whole units its lines sit in, in the part's order;
    each unit longer than `limit` (UNIT_CHARS) leaves its lines as quoted. The quote unchanged when
    none of its lines could be widened.
    """
    limit = UNIT_CHARS if limit is None else limit
    lines, quoted = part.split("\n"), [line for line in quote.split("\n") if _flat(line)]
    headings = _unit_headings(lines)
    located = [_locate(lines, line) for line in quoted]
    if not any(located):
        return quote
    # A line the part has twice (`TRUESCORE: 0`) is taken where it is nearest the quote's surest line.
    anchor = min((places for places in located if places), key=len)[0][0]
    rows, widened = [], False   # (first line, last line, text) of each piece kept
    for text, places in zip(quoted, located):
        if not places:
            rows.append((len(lines), len(lines), text))   # can't be placed (it was checked to be there): last
            continue
        first, last = min(places, key=lambda place: abs(place[0] - anchor))
        unit = sorted({n for line in range(first, last + 1) for n in _unit_of(lines, headings, line, text)})
        if sum(len(lines[n]) + 1 for n in unit) > limit:
            rows.append((first, last, text))
            continue
        widened = True
        rows += [(n, n, lines[n]) for n in unit]
    if not widened:
        return quote
    out, covered, previous = [], set(), None
    for first, last, text in sorted(rows, key=lambda row: row[0]):
        span = set(range(first, last + 1)) if first < len(lines) else set()
        if span and span <= covered:
            continue   # the same line in two units, or a quoted line its unit already holds
        if previous is not None:
            # Lines that follow each other in the part stay together; a gap is a blank line, except after a
            # `PRT name:` heading, whose node follows it as in the fields view.
            joined = first == previous[1] + 1 or _UNIT_HEADING.match(previous[2]) and previous[2].startswith("PRT ")
            out.append("\n" if joined else "\n\n")
        out.append(text)
        covered |= span
        previous = (first, last, text)
    return "".join(out)


# --- The replies (code) --------------------------------------------------------------------------

# A heading line in the finder's reply, like the index's own ("EXAMPLES:", "SOLVED EXAMPLES:"); no path is
# written in capitals with a colon at the end.
_REPLY_HEADING = re.compile(r"^[-*#\s]*[A-Z][A-Z' ]*:[*\s]*$")
_TICKED = re.compile(r"`([^`]+)`")

def parse_pages(text: str, corpus, read: tuple = ()) -> list:
    """The finder's pages: items the corpus has (a dict of sheets reads as ours), not read before, at most MAX_PAGES."""
    corpus = docs_corpus(corpus) if isinstance(corpus, dict) else corpus
    body = re.split(r"^\s*PAGES:\s*$", text or "", maxsplit=1, flags=re.M)
    if len(body) < 2:
        raise DocsReplyError("Start the reply with `PAGES:`, then one path per line, as the index writes them.")
    # The index has two tables, the documentation's and the examples', and the finder may answer the same way
    # (the planner bench of 2026-11-06, Haiku 5.5, on both of B68's lookups): a heading of its own
    # ("EXAMPLES:") is no path, and refused as one it threw away every page named with it, so the author got
    # no documentation at all. A path in backticks with words after it ("- `path`: the closest match") is
    # that path.
    asked = []
    for line in body[1].splitlines():
        line = line.strip()
        if not line or _REPLY_HEADING.match(line):
            continue
        ticked = _TICKED.search(line)
        # A path that climbs out and back (`Authoring/Question_blocks/../Potential_response_trees.md`, the
        # same bench) names the page it lands on.
        asked.append(posixpath.normpath((ticked.group(1) if ticked else line.strip("-*` ")).strip()))
    found, unknown = corpus.resolve(asked)
    # A line that names nothing (a sentence of the finder's own, a page not in the index) is dropped when
    # the reply names something real: refusing the whole reply for it lost the pages it did name (the
    # same bench, 1 lookup in 13 came back empty). Only a reply that names nothing real is sent back.
    if unknown and not found:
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


# The words of each call, shared by the app's desk (below) and the conductor (agents/conductor.py), which
# hands the same finder and reader steps to the person's own CLI.

FINDER_VALUES = {"max_pages": str(MAX_PAGES)}


def finder_message(request: str, corpus: Corpus, suggested: list, read: list) -> tuple:
    """(message, tail) of one finder call. The index is the same for every request: after the instructions,
    where the provider caches it (the trial of 2026-11-04 read 4,834 tokens of it a call where it came
    after the request)."""
    parts = [f"THE REQUEST:\n{request}"]
    if suggested:
        parts.append("SUGGESTED BY THE PLANNER OR BY CODE (a hint, not an order):\n" + "\n".join(dict.fromkeys(suggested)))
    if read:
        parts.append("ALREADY READ, WITH NOTHING FOR THE REQUEST (never name them again):\n" + "\n".join(read))
    return (f"Which {corpus.noun} does this need?\n\n" + "\n\n".join(parts),
            f"THE INDEX ({corpus.noun}):\n{corpus.index}")


def reader_message(request: str, label: str, part: str) -> str:
    """The message of one reader call: the request and that one part, never the index."""
    return f"THE REQUEST:\n{request}\n\nTHE PART ({label}):\n{part}"


def _find(finder, request: str, corpus: Corpus, suggested: list, read: list, responses: list) -> list:
    message, tail = finder_message(request, corpus, suggested, read)
    emit("docs_finder", "finding", f"choosing the {corpus.noun} the step needs...")
    pages = _ask(finder, "docs_finder", message, lambda text: parse_pages(text, corpus, tuple(read)), responses,
                 tail=tail, values=FINDER_VALUES)
    return pages or []


def _read_part(reader, request: str, label: str, part: str, responses: list) -> list:
    return _ask(reader, "docs_reader", reader_message(request, label, part),
                lambda text: parse_quotes(text, part), responses) or []


def assemble(found: list, corpus: Corpus) -> list:
    """
    The passages kept from the readers' quotes, [(label, quote)], each quote already widened. A passage
    whose every line was quoted already goes (the trial of 2026-11-04: CASText's line on the input tags
    came twice, from two readers). A cheat-sheet's passage is checked against all the lines kept before
    it. An example's whole unit is checked only against each earlier passage of the same example, one at a
    time (review of 2026-11-05): a unit is made of lines every example has (`PRT prt1:`, `NODE 0:`,
    `SANS: ans1`, `TEST: CasEqual`), and checked against all the others together, a node from one example
    went because two nodes of another held its lines between them. Two quotes widened to the same unit
    still come once. `found`: [(page, label, quote)] in the parts' order.
    """
    seen, kept_units, blocks = set(), [], []   # kept_units: (example, its lines) of each unit kept
    for page, label, quote in found:
        lines = {_flat(line) for line in quote.splitlines() if _flat(line)}
        if page in corpus.units:
            if any(page == earlier and lines <= held for earlier, held in kept_units):
                continue
            kept_units.append((page, lines))
        elif lines <= seen:
            continue
        seen |= lines
        blocks.append((label, quote))
    return blocks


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
            # An example's quote is widened to its whole unit here, before the passages are compared.
            found = [(page, label, corpus.widen(page, quote, text) if corpus.widen else quote)
                     for (page, label, text), future in zip(jobs, futures) for quote in future.result()]
        if found:
            result.blocks = assemble(found, corpus)
            result.text = "\n\n".join(f"=== {label} ===\n{quote}" for label, quote in result.blocks)
            result.quotes = len(result.blocks)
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

    The examples shelf is chosen per lookup (2026-11-05): code shortlists SHORTLIST examples by the
    request and the Maxima written so far (`code`, agents/examples_search.py), and the finder sees and
    may name only those. `examples_view` (str -> str) turns each example's fields into the form the
    step reads before they are cut into parts; None reads the fields view as it is.
    """

    def __init__(self, plan: str, finder, reader, suggested: Optional[list] = None, sheets: Optional[dict] = None,
                 docs: bool = True, examples: Optional[dict] = None,
                 examples_view: Optional[Callable[[str], str]] = None):
        self.plan = plan
        self.finder, self.reader = finder, reader
        self.suggested = list(suggested or [])
        self.sheets = sheets if sheets is not None else load_sheets()
        self.docs = docs_corpus(self.sheets) if docs else None
        # Indexed once a build; each lookup ranks it again.
        self.examples = ExampleIndex(examples) if examples else None
        self.examples_view = examples_view
        self.responses, self.pages = [], []
        self._asked = {}   # request (and code) -> its quotes: the same request isn't paid twice in a build
        self._lock = threading.Lock()   # Small steps' core candidates ask at once

    def _corpus(self, request: str, code: str, search: str = "") -> Optional[Corpus]:
        """
        The shelves for one lookup: the cheat-sheets, and the examples code shortlisted for it, by `search`
        (what the question is about) or the whole request when there is none. The finder's index (its
        prompt's tail) now changes with each request in its examples part; the documentation's table stays
        first and the same, so that prefix can still be cached by the provider.
        """
        chosen = self.examples.shortlist(search or request, code, SHORTLIST) if self.examples else {}
        # STACK's own feature examples and templates stay on the shelf whatever the words: a request rarely
        # names the feature it needs ("a box shown by the student's choice" is a reveal block, B6,
        # 2026-11-04), and the finder found it from their tags when it saw every row. The shortlist adds the
        # questions on the same topic or computing alike (2026-11-05).
        if self.examples:
            chosen.update({key: example for key, example in self.examples.examples.items()
                           if key.split("/", 1)[0] in ALWAYS_SHOWN and key not in chosen})
        return one_index(self.docs, examples_corpus(chosen, self.examples_view) if chosen else None)

    def _read(self, request: str, hints: tuple = (), rounds: int = 1, code: str = "", search: str = "") -> str:
        """`request` looked up once on every shelf, each one's quotes under its heading; "" when none has any."""
        if self.docs is None and self.examples is None:
            return ""
        key = request + "\n" + "\n".join(hints) + "\nCODE:\n" + code
        with self._lock:
            if key in self._asked:
                return self._asked[key]
        corpus = self._corpus(request, code, search)
        if corpus is None:
            return ""
        found = consult(request, self.finder, self.reader, suggested=[*self.suggested, *hints], corpus=corpus,
                        rounds=rounds)
        text = self.shelved(found.blocks)
        with self._lock:
            self.responses += found.responses
            self.pages += [page for page in found.pages if page not in self.pages]
            self._asked[key] = text
        return text

    def shelved(self, blocks: list) -> str:
        """The kept passages [(label, quote)] under each shelf's heading; "" when there are none."""
        docs = [f"=== {label} ===\n{quote}" for label, quote in blocks if self.docs and label in self.docs.known]
        examples = [f"=== {label} ===\n{quote}" for label, quote in blocks
                    if not (self.docs and label in self.docs.known)]
        return "\n\n".join(f"{heading}\n" + "\n\n".join(shelf)
                             for heading, shelf in ((QUOTED, docs), (QUOTED_EXAMPLES, examples)) if shelf)

    def job_request(self, job: str) -> tuple:
        """(request, search) of the lookup for `job`, as for_job asks it."""
        return f"THE PLAN:\n{self.plan}\n\nTHE STEP: {job}", self._about()

    def failure_request(self, job: str, failure: str) -> tuple:
        """(request, search) of the lookup for what went wrong in `job`, as for_failure asks it."""
        return (f"THE PLAN:\n{self.plan}\n\nTHE STEP: {job}\n\nWHAT WENT WRONG:\n{failure}",
                f"{self._about()}\n{failure}")

    # `code` in each: the Maxima written so far, which the examples' shortlist also ranks by ("" for none).
    # The shortlist searches by what the question is about (plan_goal), plus what went wrong or what the
    # author asked; never the whole plan, whose words on grading, variants and choices are rare in the
    # library's questions and outweighed the topic (2026-11-05, the varied set: B10's circle ranked
    # differential equations first from the whole plan, the circle questions first from its GOAL).

    def for_job(self, job: str, code: str = "") -> str:
        """The quoted lines for `job` (the whole question, or what one author writes), headed; "" when none."""
        request, search = self.job_request(job)
        return self._read(request, code=code, search=search)

    def for_failure(self, job: str, failure: str, hints: tuple = (), code: str = "") -> str:
        """The quoted lines for what went wrong in `job`, headed; "" when there are none."""
        request, search = self.failure_request(job, failure)
        return self._read(request, tuple(hints), code=code, search=search)

    def answer(self, question: str, code: str = "") -> str:
        """An author's question answered in quoted lines, or a plain word that the desk has nothing."""
        text = self._read(f"THE QUESTION: {question}\n\nTHE PLAN (what it is for):\n{self.plan}", rounds=DOCS_ROUNDS,
                          code=code, search=f"{question}\n{self._about()}")
        return text or "(nothing in STACK's documentation or its examples on this)"

    def _about(self) -> str:
        """
        What the question is about, for the shortlist: the plan's goal, with its way of talking about
        assessing ("Test whether the student can", "correctly") taken out, which weighed as rare words
        in a library whose questions never say them (agents/examples_search.py, goal_words).
        """
        return goal_words(plan_goal(self.plan))


# A plan's goal line, as the Planner writes it ("GOAL (non-negotiable): ...", in either language).
_GOAL_LINE = re.compile(r"^\W*(?:GOAL|OBJECTIVE|OBIETTIVO)[^:\n]*:\s*(.+)$", re.M | re.I)
# Without one, the plan's start says what it is about.
GOAL_FALLBACK_CHARS = 600


def plan_goal(plan: str) -> str:
    """What a plan is about, for the examples' shortlist: its goal line(s), else its first few hundred characters."""
    goals = _GOAL_LINE.findall(plan or "")
    return "\n".join(goals) if goals else (plan or "")[:GOAL_FALLBACK_CHARS]
