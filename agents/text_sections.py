"""
Shared parsing for the "LABEL:\\n...content..." flat text format several
agent responses use (Planner's own decision block, and the Author's
structured fields format — see agents/author_fields.py).

iter_labeled_blocks() splits text into (label, body) pairs by a HEADER
PATTERN rather than a fixed name list — for formats with a variable number
of same-shaped headers (e.g. "INPUT ans1:", "INPUT ans2:", "PRT prt1:"),
where no fixed list can be given in advance.

It recognizes a header only at the start of its own line, never
mid-sentence — so a colon inside a section's own body (Maxima code, prose)
is never mistaken for a new section boundary. A header's value may start
right after its colon, on the same line, or on the following line(s) —
both are folded into the same body text (see _block_body()).

THERE USED TO BE A SECOND PRIMITIVE HERE (removed 2026-08-10):
extract_section() matched one of a KNOWN, FIXED list of headers, using
"whichever other known name comes next" as the boundary — the Reviewer's
response shape, exactly five sections known in advance. parse_bullet_list()
turned that section's "- item" lines into a list. Both were written for
parse_review_response(), and both outlived it: the Reviewer was retired
2026-07-31 and nothing else ever adopted the fixed-list shape, because every
other format in this project has a variable number of same-shaped headers,
which is what iter_labeled_blocks() is for. Worth knowing if a fixed-list
format ever appears again — the pattern was `NAME:\\s*(.*?)(?=(?:OTHER|
NAMES):|\\Z)` with re.DOTALL, and its one real subtlety was that a section
missing from the response returns "" rather than raising.
"""

import re


# A header line: an all-caps label, optionally followed by one bare word
# (e.g. "INPUT ans1", "PRT prt1", "QTEST 1"), then a colon — group 2 is
# whatever else is on that same line, if anything. Anchored to the whole
# line (MULTILINE ^...$) so a colon appearing mid-body is never mistaken
# for a header.
#
# Group 2 exists (2026-07-23) purely so a caller CAN opt a specific keyword
# into tolerating same-line content (see `inline_ok` on iter_top_level_blocks()
# below) — every keyword not opted in still requires an exact empty-after-
# colon match to count as a header at all, identical to this regex's
# original, stricter form. That distinction matters: two different nesting
# levels of this project's own formats reuse the exact same "KEY name:
# value" surface shape for genuinely different things — a top-level
# "INPUT ans1:" field header (agents/author_fields.py) vs. a QTEST case's
# own "INPUT ans1: <value>" line (agents/prt_qtest_format.py) — and used to
# stay unambiguous only because the latter always has same-line content,
# which the old regex could never match as a header in the first place.
# Broadening unconditionally briefly broke exactly this (confirmed the hard
# way: "'INPUT ans1' appears more than once" once QTEST's own inline INPUT
# lines started being mistaken for a second top-level field) — hence the
# opt-in design, not a blanket one.
_HEADER_LINE = re.compile(r"^([A-Z][A-Z0-9_]*(?: [A-Za-z0-9_]+)?):[ \t]*(.*)$", re.MULTILINE)


def _block_body(text: str, start: int, end: int, inline: str) -> str:
    """Reassemble one block's body: its header's own same-line content (if any), then everything after it."""
    rest = text[start:end].strip()
    if not inline.strip():
        return rest
    return f"{inline}\n{rest}".strip() if rest else inline.strip()


def iter_labeled_blocks(text: str):
    """
    Split `text` into (label, body) pairs, one per recognized header line —
    see _HEADER_LINE. Unlike extract_section(), this needs no advance list
    of expected names, so it works for a variable-count set of sections
    (however many inputs/PRTs/qtests a question actually has), which a
    fixed enumeration can't express.

    A header must sit alone on its own line (colon, then nothing else) to
    count — same strict rule as always; no known caller of this specific
    function needs a same-line value, so it isn't offered one (see
    iter_top_level_blocks()'s `inline_ok` if a future caller does).

    Yields (label, body) in the order headers appear in `text`. A body runs
    from just after its header line to just before the next header line (or
    the end of the text), stripped of surrounding whitespace. `label` is
    the full header text (e.g. "INPUT ans1") — splitting a compound label
    into a keyword and a name is the caller's job, since only the caller
    knows which labels are compound.
    """
    matches = [m for m in _HEADER_LINE.finditer(text) if not m.group(2).strip()]
    for i, match in enumerate(matches):
        label = match.group(1)
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        yield label, text[start:end].strip()


def iter_top_level_blocks(text: str, keywords: set, inline_ok: set = frozenset()):
    """
    Like iter_labeled_blocks() above, but only a line whose keyword (the
    part before any compound name — e.g. "PRT" in "PRT prt_ans1") is one of
    `keywords` counts as a new block boundary. Everything else
    header-shaped (same '^KEY:$'/'^KEY name:$' line) stays embedded in
    whichever block is currently open.

    `inline_ok` (default empty — no keyword gets special treatment unless a
    caller asks): keywords in this set may ALSO have their value start
    right after the colon on the header's own line (e.g.
    "FEEDBACKVARIABLES: tol: 0.01;"), not just on the following line(s) —
    added 2026-07-23 after a live run confirmed Reviewer naturally writes a
    short FEEDBACKVARIABLES value inline, which the strict rule silently
    swallowed into whichever block was still open (no parse error — the
    line just never matched as a header at all), so the feedback variable
    Reviewer clearly wrote never reached the assembled XML and any PRT node
    referencing it failed with an opaque, undiagnosable STACK-API error
    (see PROJECT_LOG.md). Every keyword NOT in `inline_ok` keeps the
    original strict rule — see _HEADER_LINE's own comment for why that
    matters beyond "some fields happen to always be multi-line": it's what
    keeps a nested format that reuses the same "KEY name: value" shape for
    something unrelated (QTEST's own inline "INPUT ans1: <value>" lines,
    vs. a top-level "INPUT ans1:" field header) from colliding.

    WHY THIS EXISTS, SEPARATE FROM iter_labeled_blocks():
    Needed whenever a format nests one 'LABEL:' block inside another using
    the SAME line shape for both levels — added 2026-07-22 when
    agents/prt_qtest_format.py's compact PRT/QTEST spec (its own 'NODE 0:',
    'FEEDBACKVARIABLES:', etc.) turned out to collide with
    agents/author_fields.py's top-level split: fed through the plain,
    keyword-agnostic iter_labeled_blocks(), a nested 'NODE 0:' line was
    mistaken for a new top-level field, splitting its PRT's own body apart
    mid-way. Filtering candidate boundaries to a known keyword set BEFORE
    deciding where a block starts and ends (rather than splitting first and
    rejecting whatever doesn't belong after) is what keeps a nested header
    line correctly embedded in its own parent block, at any nesting depth
    the caller cares to allow.
    """
    matches = []
    seen = set()
    open_keyword = None
    for m in _HEADER_LINE.finditer(text):
        label = m.group(1)
        keyword = label.split(" ", 1)[0]
        if keyword not in keywords or (m.group(2).strip() and keyword not in inline_ok):
            continue
        # A test's own "INPUT ans1:" line with no value (an empty answer) has a field header's
        # shape. Inside an open QTEST block, an INPUT whose input was already declared is that
        # test's line, not a second declaration, which could only be an error (the walk round of
        # 2026-10-30: "Add a question test" writes an empty "INPUT ans1:", and the question went
        # red with "'INPUT ans1' appears more than once" until it was filled in).
        if open_keyword == "QTEST" and keyword == "INPUT" and label in seen:
            continue
        matches.append(m)
        seen.add(label)
        open_keyword = keyword
    for i, match in enumerate(matches):
        label = match.group(1)
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        yield label, _block_body(text, start, end, match.group(2))
