"""
The answer tests a plan names, with their reference-sheet entries, next to
the Author's task (2026-10-21; PROJECT_LOG.md of that day).

WHY. On 2026-10-20 the Author had the Calculus sheet, whose Int entry says
the student's answer needs a constant of integration, and still wrote the
model answer without one. The trap was a line in some 20,000 characters of
pasted sheets, far from the line of the plan that asks for Int. Michele's
call (2026-10-21): put a trap next to the point where it is used.

WHAT IT DOES. When the plan's ANSWER TESTS section names a STACK answer test
(the Planner names one only when it matters), that test's entry from the
answer-test sheets (Authoring/Answer_Tests/*.md, one entry per test) goes in
the task, right after the instruction to write from the plan; and it comes
out of the pasted sheets, so it isn't sent twice. agents/retrieved_authoring.py
does both (answer_test_notes, without_entries).
"""

import re

from agents.answer_tests import ANSWER_TEST_TABLE
from agents.retriever import load_sheets

_ANSWER_TEST_SHEETS = "Authoring/Answer_Tests/"
# A plan section header: "ANSWER TESTS (negotiable):", "FEEDBACK:", "PRT/QTEST SUGGESTIONS:".
_SECTION_HEADER = re.compile(r"^[A-Z][A-Z/ ]{2,}(?:\s*\([^)]*\))?:")
_WORD = re.compile(r"(?<![A-Za-z0-9_])([A-Z][A-Za-z]+)(?![A-Za-z0-9_])")
_NOTES_HEADER = (
    "The answer tests the plan names, from the reference sheets. Each is the check its node "
    "does: read its traps before you write that node, its model answer and its qtests."
)


def named_tests(plan: str) -> list:
    """The STACK answer tests named in the plan's ANSWER TESTS section, in the order it names them."""
    lines = (plan or "").splitlines()
    section, inside = [], False
    for line in lines:
        if _SECTION_HEADER.match(line):
            inside = line.startswith("ANSWER TESTS")
        if inside:
            section.append(line)
    names = []
    for match in _WORD.finditer("\n".join(section)):
        if match.group(1) in ANSWER_TEST_TABLE and match.group(1) not in names:
            names.append(match.group(1))
    return names


def _entry_span(text: str, name: str):
    """(start, end) of the test's entry: its "- **Name**" line and the indented lines under it; None if absent."""
    match = re.search(rf"^- \*\*{re.escape(name)}\*\*.*$", text, re.M)
    if not match:
        return None
    end = match.end()
    # The entry goes on while the next line is indented (Int's "  - Constant: ...").
    while True:
        continuation = re.match(r"\n[ \t]+\S[^\n]*", text[end:])
        if not continuation:
            break
        end += continuation.end()
    return match.start(), end


def answer_test_notes(plan: str, sheets: dict = None) -> tuple:
    """(the notes block for the task, the tests it covers): each named test's sheet entry, verbatim."""
    sheets = load_sheets() if sheets is None else sheets
    entries, covered = [], []
    for name in named_tests(plan):
        for path, text in sheets.items():
            if path.startswith(_ANSWER_TEST_SHEETS):
                span = _entry_span(text, name)
                if span:
                    entries.append(text[span[0]:span[1]].strip())
                    covered.append(name)
                    break
    if not entries:
        return "", []
    return _NOTES_HEADER + "\n" + "\n".join(entries), covered


def without_entries(reference_text: str, names: list) -> str:
    """The pasted sheets with these tests' entries replaced by a pointer to the task, where they now are."""
    for name in names:
        span = _entry_span(reference_text, name)
        if span:
            reference_text = (reference_text[:span[0]] + f"- **{name}**: its entry is in the task, next to the plan."
                              + reference_text[span[1]:])
    return reference_text
