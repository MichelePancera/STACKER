"""
The variants designer's lines, checked by the engine on many draws (Small steps, 2026-11-06).

WHY. In measure 1 of 2026-11-05 (PROJECT_LOG.md, "the core fails on design, not on Maxima") about a
fifth to a quarter of the core's failures on the varied set were draws that make a bad exercise, the
same ones whatever the model: a variant solved at sight (B77, x = (0, 0, -3)), an outcome that never
changes (B10, the points never collinear), a named mistake equal to the answer on some draw (B78).
Michele (2026-11-06): the Maxima code alone must make only acceptable variants; choosing the good
draws is a last resort. So the variants designer (definitions/agents/variants/) says which draws are
fair, as numbered lines; the Maxima author writes draws that meet them and, for each line, a CHECKS
line of Maxima; and code runs those here, on CHECK_DRAWS draws, in one render. A line that fails goes
back to the Maxima author with draws it fails on. Nothing is dropped or chosen: the code is right, or
it is written again.

WHAT IS CHECKED, on each draw:
- an ALWAYS line: `is(<its check>)` is true;
- a VARIES line: its check's value. The same value on every draw is a failure; otherwise the counts
  are kept for the designer, who weighs a reader's "two of the three variants I read agree" against
  them (with two outcomes and three variants read, two always agree);
- the question variables themselves compute. A draw on which they don't is a failure, unless no draw
  computes at all: then the wrapping below failed, not the question, and nothing is said.

HOW. The question variables become the body of one function, `vc_draw() := block([...], ...)`, which
draws once and returns the drawn values and each check's value; `makelist` calls it CHECK_DRAWS times
(rand goes on drawing), every call and every check inside errcatch, as the sheet's check does
(agents/small_steps_sheet.py). The report is one string, read back by read_report.
"""

import html
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from agents.maxima_eval import _statements
from agents.small_steps_format import defined_names, randomised_names

# Draws the lines are checked on: enough that an outcome drawn half the time shows both values (the chance
# of one value on all 50 is 2 in 10^15), few enough for one render of a heavy question.
CHECK_DRAWS = 50
REPORT = "vc_report"
MARKER = "VCREPORT"
_REPORT = re.compile(rf"{MARKER}\[(.*?)\]{MARKER}", re.S)
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
# What separates a draw's fields and the draws in the report: never in a Maxima value's string.
_FIELD = "#;#"
_ROW = "#|#"
_ERROR = "vc_error"
# Failing draws a problem shows, and how much of each.
SHOWN_DRAWS = 2
SHOWN = 120


@dataclass
class VariantCheck:
    """What the engine's report says: the problems for the Maxima author, and each VARIES line's counts."""
    problems: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)   # a VARIES line's number -> Counter of its check's values
    draws: int = 0                               # the draws on which the question variables computed
    ran: bool = False                            # there was a report to read
    broken: list = field(default_factory=list)   # the draws (1, 2, ...) on which they didn't: a row's number with rows
    # Each computed draw on which an ALWAYS line is not true (false, or its check can't be computed there):
    # draw number -> those lines' numbers. With rows, which rows break a stated condition (agents/variant_rows.py).
    failed: dict = field(default_factory=dict)
    found: bool = False                          # a report where every draw broke: no value could be computed


def uses_the_seed(variables: str) -> bool:
    """Variables that read `stack_seed`: every call in one render sees the same seed, so the check can't run."""
    return "stack_seed" in (variables or "")


def check_code(variables: str, checks: dict, lines: list, draws: int = CHECK_DRAWS, rows: int = 0,
               shown: Optional[list] = None) -> str:
    """
    Maxima for the engine: the question variables drawn `draws` times, and on each draw the drawn values
    and every line's check (`checks`: a line's number -> Maxima), as the one string `vc_report`.
    With `rows` (a question whose variants are a list of rows, agents/variant_rows.py), `stack_seed` is the
    draw's number and there are `rows` draws: draw k is row k, every row once. `shown`: the names a draw
    shows (the randomised ones by default; a row's names with rows).
    """
    code = _COMMENT.sub(" ", variables or "")
    if rows:
        code, draws = re.sub(r"\bstack_seed\b", "vc_k", code), rows
    statements = [s for s in _statements(code) if s.strip()]
    names = sorted(defined_names(code))
    shown = list(shown) if shown is not None else randomised_names(code)
    cells = []
    for line in lines:
        check = checks.get(line.number, "false")
        value = f"is({check})" if line.kind == "always" else f"({check})"
        cells.append(f'block([vc_e: errcatch({value})], if vc_e = [] then "{_ERROR}" else string(vc_e[1]))')
    values = ", ".join([f"string([{', '.join(shown)}])"] + cells)   # no lines: the drawn values alone
    draw = f"vc_draw() := block([{', '.join(names)}], {', '.join(statements)}, [{values}]);"
    rows = (f'vc_rows: makelist(block([vc_r: errcatch(vc_draw())], if vc_r = [] then ["{_ERROR}"] else vc_r[1]), '
            f"vc_k, 1, {draws});")
    report = f'{REPORT}: simplode(map(lambda([vc_r], simplode(vc_r, "{_FIELD}")), vc_rows), "{_ROW}");'
    return "\n".join([draw, rows, report])


def _cut(text: str, limit: int = SHOWN) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def read_report(rendered: str, lines: list, checks: dict, variables: str, shown: Optional[list] = None) -> VariantCheck:
    """The problems and counts in the engine's render of check_code; ran=False when there is nothing to read."""
    found = _REPORT.search(rendered or "")
    if not found:
        return VariantCheck()
    body = html.unescape(found.group(1)).strip().strip('"')
    rows = [row.split(_FIELD) for row in body.split(_ROW)] if body else []
    # A draw that broke the variables is the one field vc_error, which with no lines has a computed draw's length.
    computed = [row for row in rows if len(row) == len(lines) + 1 and row != [_ERROR]]
    if not computed:
        # No draw computed: the wrapping failed (a statement that only works at the top level), not the question.
        return VariantCheck(found=bool(rows) and all(row == [_ERROR] for row in rows))
    result = VariantCheck(ran=True, draws=len(computed),
                          broken=[number for number, row in enumerate(rows, 1)
                                  if len(row) != len(lines) + 1 or row == [_ERROR]])
    for number, row in enumerate(rows, 1):
        if len(row) == len(lines) + 1 and row != [_ERROR]:
            missed = [line.number for index, line in enumerate(lines, 1)
                      if line.kind == "always" and row[index] != "true"]
            if missed:
                result.failed[number] = missed
    names = "[" + ", ".join(shown if shown is not None else randomised_names(_COMMENT.sub(" ", variables or ""))) + "]"
    broken = len(rows) - len(computed)
    if broken:
        result.problems.append(f"On {broken} of {len(rows)} draws the question variables can't be computed: "
                               "a draw breaks one of them. Build the draws so that every one computes.")
    for index, line in enumerate(lines, start=1):
        values = [row[index] for row in computed]
        label = f"Line {line.number} of THE VARIANTS ({_cut(line.text, 80)})"
        check = checks.get(line.number, "")
        errors = sum(value == _ERROR for value in values)
        if errors == len(values):
            result.problems.append(f"{label}: its check `{_cut(check, 80)}` can't be computed on any draw. Write it "
                                   "in the question variables' names.")
            continue
        if line.kind == "always":
            failing = [row for row in computed if row[index] != "true"]
            if failing:
                shown = "; ".join(f"{names} = {_cut(row[0])}" + ("" if row[index] == "false" else
                                  " (its check can't be computed there)" if row[index] == _ERROR else f" ({row[index]})")
                                  for row in failing[:SHOWN_DRAWS])
                result.problems.append(f"{label} fails on {len(failing)} of {len(computed)} draws, e.g. {shown}. "
                                       "Build the draws so it holds on every one.")
            continue
        counts = Counter(value for value in values if value != _ERROR)
        result.counts[line.number] = counts
        if errors:
            result.problems.append(f"{label}: its check `{_cut(check, 80)}` can't be computed on {errors} of "
                                   f"{len(computed)} draws.")
        elif len(counts) == 1:
            result.problems.append(f"{label} is {_cut(values[0], 60)} on all {len(computed)} draws: it never varies. "
                                   "Draw the outcome first and build the data from it.")
    return result


def counts_text(check: VariantCheck, lines: list) -> str:
    """Each VARIES line's counts, for the variants designer; '' when there are none."""
    said = []
    for line in lines:
        counts = check.counts.get(line.number)
        if line.kind == "varies" and counts:
            values = ", ".join(f"{_cut(value, 40)} on {count}" for value, count in counts.most_common())
            said.append(f"- line {line.number} ({_cut(line.text, 80)}): {values}")
    return (f"CODE'S COUNTS ON {check.draws} DRAWS:\n" + "\n".join(said)) if said else ""


def every_outcome_varies(check, lines: list) -> bool:
    """The counts of the last check show every VARIES line taking more than one value (and there is one)."""
    varies = [line for line in lines if line.kind == "varies"]
    return bool(check is not None and check.ran and varies
                and all(len(check.counts.get(line.number) or ()) > 1 for line in varies))
