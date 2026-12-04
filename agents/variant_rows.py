"""
A question's variants as a list, one row per variant, written into the question (Small steps, the
variant_lists tool; Michele, 2026-12-02 and 2026-12-03).

WHY. In Moodle a randomised STACK question is its deployed variants. So the Maxima need not draw well every
time: the good variants can be made once, at build time, written into the question as a list, and every one
of them checked. Michele: the job is "a list of variants that meet the criteria", made by code that is right
often enough, or by an agent that can write them itself, and checkable; never bad general code with only the
good seeds deployed in secret. When code leaves a variant out, it says so in the question and in the review.

TWO WAYS TO MAKE THE LIST (the variants writer's, definitions/agents/variant_writer/; which one, the variants
chooser's, definitions/agents/variant_mode/):
- by hand: the writer writes the rows itself, as Maxima values (make_list_rows). No sandbox needed: this works
  in installed copies too;
- in Python, with SymPy: code the writer wrote, run in a sandbox (agents/python_sandbox.py; make_rows).
Either way the writer states CONDITIONS, Maxima on the row's names, that every variant meets. Code computes
each on every row (conditions_code, read_conditions); a row failing one is left out (without()), and the
question's comment and the review say which rows and why. A row meeting the conditions on which the question's
own Maxima breaks is the Maxima author's to fix, never left out (agents/small_steps.py, _row_problems).

WHAT THE QUESTION GETS (block(), at the top of its question variables; long XML is no problem, Michele):

    /* STACKER variants: 12 variants, one per row; variant k is row k (agents/variant_rows.py).
    Written by hand by the variants writer.
    Every row meets: the matrix is invertible [determinant(M) # 0].
    Left out by code, as they failed a condition: a = 1, M = matrix([1,2],[2,4]) (the matrix is invertible). */
    sv_rows: [[2, matrix([1,2],[3,4])], ...];
    sv_i: 1 + mod(stack_seed - 1, 12);
    a: sv_rows[sv_i][1];
    M: sv_rows[sv_i][2];

and seeds 1..12 deployed, so variant k is row k and the test cases run on every row. STACK counts a question
reading `stack_seed` as randomised (question.php, random_variants_check), and a seed Moodle draws for an
undeployed variant still lands on a row. Checked on the local engine on 2026-12-02: seeds 1..40 gave rows
1..40, the comment read fine, the check of 40 seeds took 1.4 s.

WHAT THE AGENTS SEE: never the list, only header() (the count, row 1, and the line setting each name), so
fifty rows don't fill every prompt. The core's variables start with the header (attach()); the rows stay
beside the core (Core.rows) and replace the header only where the engine runs the Maxima: in the question's
fields (agents/small_steps_format.py, fields) and in the checks of every row (expand()).
"""

import re
from dataclasses import dataclass, field, replace
from typing import Optional

from agents import python_sandbox, variant_checks
from agents.python_sandbox import SandboxRows
from agents.python_tidy import PythonProblem, tidy
from agents.small_steps_format import VariantLine, defined_names, sections

ROWS = "sv_rows"
INDEX = "sv_i"
MARK = "STACKER variants:"
MAX_ROWS = 50   # the sandbox's harness has the same cap (sandbox/python/harness.py)
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
# Names a row can't set: the block's own, and the ones code writes for the answers and the grading.
_RESERVED = re.compile(r"^(?:sv_\w*|ans\d+|ta\d+|m\d+_\d+|stack_seed)$")
# What a hand-written value or condition can't hold: anything that would end the list or the comment early,
# assign, or draw (a row is one fixed variant).
_CELL_BAD = re.compile(r";|\$|/\*|\*/|:=|\brand\w*\s*\(|\bstack_seed\b")
_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
_DECIMAL = re.compile(r"(?<![\w.])(?:\d+\.\d*|\.\d+)(?![\w])")
_PAIRS = {")": "(", "]": "[", "}": "{"}


class VariantsProblem(ValueError):
    """What the variants writer must change in its reply: its free retry."""


@dataclass
class VariantRows:
    names: list
    rows: list                  # each a list of Maxima values, in `names`' order
    code: str = ""              # the Python, tidied, as it ran; "" for rows written by hand
    fixes: list = field(default_factory=list)
    seconds: float = 0.0
    source: str = "python"      # "python" or "list" (by hand)
    conditions: list = field(default_factory=list)   # (Maxima on the names, what it means), every row meets each
    dropped: list = field(default_factory=list)      # the rows code left out, each "a = 1, b = 0 (why)"

    @property
    def count(self) -> int:
        return len(self.rows)

    def bindings(self) -> list:
        return [f"{name}: {ROWS}[{INDEX}][{number}];" for number, name in enumerate(self.names, 1)]

    def shown(self, number: int) -> str:
        """Row `number` (1, 2, ...) as the agents and the person read it: `a = 1, M = matrix(...)`."""
        return ", ".join(f"{name} = {value}" for name, value in zip(self.names, self.rows[number - 1]))

    def header(self) -> str:
        """
        What the core's variables start with, and all the agents read: one comment line (the count and
        row 1) and the line that sets each name from the row. Short whatever the rows, and real Maxima, so
        every check of the names a core defines reads the row's names too.
        """
        return "\n".join([f"/* {MARK} {self.count} variants, one per row, written into the question; "
                          f"row 1: {self.shown(1)} */"] + self.bindings())

    def block(self) -> str:
        """The header as the question gets it: how the list was made, what every row meets, the list, the row of each seed."""
        made = ("Made by the Python below, written by the variants writer." if self.source == "python"
                else "Written by hand by the variants writer.")
        about = [f"/* {MARK} {self.count} variants, one per row; variant k is row k (agents/variant_rows.py).", made]
        if self.conditions:
            about.append("Every row meets: " + "; ".join(f"{meaning or check} [{check}]"
                                                         for check, meaning in self.conditions) + ".")
        if self.dropped:
            about.append("Left out by code, as they failed a condition: " + "; ".join(self.dropped) + ".")
        if self.code:
            about.append(self.code.rstrip())
        comment = "\n".join(about).replace("*/", "* /") + "\n*/"   # nothing written in it can close it early
        rows = ",\n  ".join("[" + ", ".join(row) + "]" for row in self.rows)
        lines = [comment, f"{ROWS}: [\n  {rows}\n];", f"{INDEX}: 1 + mod(stack_seed - 1, {self.count});"]
        return "\n".join(lines + self.bindings())

    def attach(self, variables: str) -> str:
        """The core's variables with the header first; a header or bindings the agent copied back taken out."""
        return self.header() + "\n" + own_lines(variables)

    def expand(self, variables: str) -> str:
        """Variables holding the header, with the list written in: what the engine must run."""
        return variables.replace(self.header(), self.block(), 1)

    def note(self) -> str:
        """The question note's start: which row, so every variant's note differs."""
        return f"row {{@{INDEX}@}}"

    def seeds(self) -> list:
        """The seeds to deploy: seed k is row k."""
        return [str(k) for k in range(1, self.count + 1)]

    def without(self, failed: dict) -> "VariantRows":
        """These rows without the ones in `failed` (row number -> why), each named in `dropped`."""
        kept = [row for number, row in enumerate(self.rows, 1) if number not in failed]
        told = [f"{self.shown(number)} ({why})" for number, why in sorted(failed.items())]
        return replace(self, rows=kept, dropped=self.dropped + told)

    def lines(self) -> tuple:
        """The conditions as variant_checks reads them: (ALWAYS lines, number -> Maxima)."""
        lines = [VariantLine(number, "always", meaning or check) for number, (check, meaning) in enumerate(self.conditions, 1)]
        return lines, {number: check for number, (check, _meaning) in enumerate(self.conditions, 1)}


def _rows(block: str) -> list:
    """
    The `a | b | c` lines of a section, each cell stripped; blank lines and "(none)" skipped. A bullet goes only
    when a space follows it: `-3 | 5` is a row whose first value is -3 (small_steps_format's reader takes any
    leading dash for a bullet, which is right for prose and wrong for values).
    """
    rows = []
    for line in (block or "").splitlines():
        line = re.sub(r"^[-*•]\s+", "", line.strip()).strip().strip("`")
        if not line or line.lower() in ("(none)", "none"):
            continue
        rows.append([cell.strip().strip("`") for cell in line.split("|")])
    return rows


def own_lines(variables: str) -> str:
    """The core's own lines: without the header, or the bindings of a row's names, it copied back."""
    kept = [line for line in (variables or "").splitlines()
            if MARK not in line and not re.match(rf"\s*\w+\s*:\s*{ROWS}\s*\[", line)]
    return "\n".join(kept).strip()


def given_problem(variables: str, rows: VariantRows) -> str:
    """
    What a core given these variants does wrong with them: draws (rand, stack_seed), or sets one of their names
    again; '' when nothing. Code holds the Maxima author to it: both trials of 2026-12-02/03 drew in Maxima
    whatever the message said.
    """
    own = own_lines(variables)
    drawn = sorted(set(re.findall(r"\b(rand\w*|stack_seed)\b", own)))
    if drawn:
        return f"The variants are given: QUESTIONVARIABLES draws nothing. Take out {', '.join(drawn)}."
    again = sorted(set(rows.names) & defined_names(own))
    if again:
        return f"The variants set {', '.join(again)}: don't set them again in QUESTIONVARIABLES."
    return ""


def _check_names(names: list) -> None:
    bad = [name for name in names if not _NAME.match(name)]
    if bad:
        raise VariantsProblem(f"A row's names are question variables (letters, digits, _): not {', '.join(map(repr, bad))}.")
    reserved = [name for name in names if _RESERVED.match(name)]
    if reserved:
        raise VariantsProblem(f"A row can't set {', '.join(reserved)}: those names are code's. Use others.")
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise VariantsProblem(f"NAMES has {', '.join(twice)} twice.")


def make_rows(text: str, previous: Optional[VariantRows] = None, runner=None) -> VariantRows:
    """
    The rows the writer's Python makes, or VariantsProblem saying what to change. The same code as
    `previous` gives `previous` itself, so the variants don't move between rounds. SandboxUnavailable when
    there is no sandbox here (the caller makes the list by hand instead).
    """
    try:
        tidied = tidy(text)
    except PythonProblem as problem:
        raise VariantsProblem(str(problem))
    if previous is not None and previous.code == tidied.code:
        return previous
    result: SandboxRows = (runner or python_sandbox.run_rows)(tidied.code)
    if result.error:
        raise VariantsProblem(f"Your PYTHON code failed: {result.error}")
    _check_names(list(result.names))
    return VariantRows(names=list(result.names), rows=[list(row) for row in result.rows], code=tidied.code,
                       fixes=list(tidied.fixes), seconds=result.seconds)


def cell_problem(cell: str) -> str:
    """Why a hand-written value or condition can't go into the question as it is; '' when it can."""
    if not cell:
        return "it is empty"
    if _CELL_BAD.search(cell):
        return "a value is one fixed Maxima expression: no `;`, `$`, comment, assignment, rand or stack_seed"
    bare = _STRING.sub('""', cell)
    if bare.count('"') % 2:
        return "a string isn't closed"
    if re.search(r":(?!=)", bare):
        return "a value is one fixed Maxima expression: no `:` assignment"
    if _DECIMAL.search(bare):
        return "no decimals: write a fraction (5/2); the Maxima author makes decimals from it if the question needs them"
    stack = []
    for char in bare:
        if char in "([{":
            stack.append(char)
        elif char in _PAIRS:
            if not stack or stack.pop() != _PAIRS[char]:
                return "its brackets don't match"
    return "its brackets don't match" if stack else ""


def make_list_rows(names: list, block: str, start: int = 1) -> list:
    """
    The rows written by hand under VARIANTS, one per line `value | value | ...` in `names`' order, each value
    Maxima; VariantsProblem naming the row. `start`: the first row's number, as the writer counts it.
    """
    rows = []
    for number, row in enumerate(_rows(block), start):
        if len(row) != len(names):
            raise VariantsProblem(f"Row {number} (`{' | '.join(row)}`) has {len(row)} values; NAMES has {len(names)} "
                                  f"({' | '.join(names)}): one value per name, in that order, separated by `|`.")
        for name, cell in zip(names, row):
            problem = cell_problem(cell)
            if problem:
                raise VariantsProblem(f"Row {number}'s {name} (`{cell}`): {problem}.")
        rows.append(row)
    return rows


def _no_repeats(rows: list) -> None:
    seen = {}
    for number, row in enumerate(rows, 1):
        key = tuple(re.sub(r"\s+", "", cell) for cell in row)
        if key in seen:
            raise VariantsProblem(f"Rows {seen[key]} and {number} are the same variant: each variant once.")
        seen[key] = number


def parse_conditions(block: str) -> list:
    """The CONDITIONS section: (Maxima on the row's names, what it means) per line; [] for `(none)`."""
    conditions = []
    for row in _rows(block):
        check, meaning = row[0].rstrip(";").strip(), " | ".join(row[1:]).strip()
        problem = cell_problem(check)
        if problem:
            raise VariantsProblem(f"The condition `{check}`: {problem}. A condition is Maxima on the row's names, "
                                  "true on a good variant, then `|` and what it means.")
        conditions.append((check, meaning))
    return conditions


def parse_written(text: str, mode: str, runner=None) -> VariantRows:
    """
    The variants writer's reply, as rows: CONDITIONS, then NAMES and VARIANTS (mode "list") or PYTHON (mode
    "python"). VariantsProblem saying what to change.
    """
    found = sections(text, {"CONDITIONS", "NAMES", "VARIANTS", "PYTHON"})
    if "CONDITIONS" not in found:
        raise VariantsProblem("There is no CONDITIONS section: one line per condition every variant meets, "
                              "`Maxima on the names | what it means`, or `(none)`.")
    conditions = parse_conditions(found["CONDITIONS"])
    if mode == "python":
        if not found.get("PYTHON"):
            raise VariantsProblem("There is no PYTHON section: the code that sets `rows`, after `PYTHON:`.")
        rows = make_rows(found["PYTHON"], runner=runner)
        return replace(rows, conditions=conditions)
    names = [cell for row in _rows(found.get("NAMES", ""))[:1] for cell in row]
    if not names:
        raise VariantsProblem("There is no NAMES section: one line, the names a variant sets, `a | b | M`.")
    _check_names(names)
    rows = make_list_rows(names, found.get("VARIANTS", ""))
    if not rows:
        raise VariantsProblem("VARIANTS has no row: one line per variant, its values in NAMES' order.")
    if len(rows) > MAX_ROWS:
        raise VariantsProblem(f"VARIANTS has {len(rows)} rows; at most {MAX_ROWS}, and most questions need far fewer.")
    _no_repeats(rows)
    return VariantRows(names=names, rows=rows, source="list", conditions=conditions)


def parse_more(text: str, current: VariantRows, runner=None) -> Optional[VariantRows]:
    """
    The writer's answer to rows left out: None for KEEP (the rows left are enough); otherwise the rows with
    the ones it added (VARIANTS, by hand, after those kept) or made again (PYTHON). Its conditions stay.
    """
    if re.match(r"^\s*KEEP\b", text or ""):
        return None
    found = sections(text, {"VARIANTS", "PYTHON", "NAMES"})
    if found.get("PYTHON"):
        rows = make_rows(found["PYTHON"], previous=None, runner=runner)
        if rows.names != current.names:
            raise VariantsProblem(f"The variants set {', '.join(current.names)}; the new code sets "
                                  f"{', '.join(rows.names)}. Keep the same names.")
        return replace(rows, conditions=current.conditions, dropped=current.dropped)
    if current.source == "python":
        # Rows added by hand to rows the Python made would make the question's comment untrue.
        raise VariantsProblem("Reply `PYTHON:` with the code again, or only `KEEP`.")
    if not found.get("VARIANTS"):
        raise VariantsProblem("Reply `VARIANTS:` with the rows to add, or only `KEEP`.")
    have = {tuple(re.sub(r"\s+", "", cell) for cell in row) for row in current.rows}
    added = [row for row in make_list_rows(current.names, found["VARIANTS"], start=current.count + 1)
             if tuple(re.sub(r"\s+", "", cell) for cell in row) not in have]   # the list written again: only the new
    rows = current.rows + added
    if len(rows) > MAX_ROWS:
        raise VariantsProblem(f"That makes {len(rows)} rows; at most {MAX_ROWS}.")
    _no_repeats(rows)
    return replace(current, rows=rows)


# --- The conditions, computed on every row in one render ------------------------------------------

def conditions_code(rows: VariantRows) -> str:
    """Maxima computing every condition on every row (variant_checks' check of every row): one render."""
    lines, checks = rows.lines()
    return variant_checks.check_code(rows.block(), checks, lines, rows=rows.count, shown=rows.names)


@dataclass
class ConditionsCheck:
    ran: bool = False            # there was a report to read
    failed: dict = field(default_factory=dict)   # row number -> why it is left out
    problem: str = ""            # what the writer must change: a condition no row computes, every row failing


def read_conditions(rendered: str, rows: VariantRows) -> ConditionsCheck:
    """Which rows fail a condition, or don't compute, in the engine's render of conditions_code."""
    lines, checks = rows.lines()
    check = variant_checks.read_report(rendered, lines, checks, rows.block(), shown=rows.names)
    if check.found and not check.ran:
        # The list's own block, nothing else, so no row computing is a value Maxima can't take: one bad value
        # breaks the whole list (`matrix([1,2],[3])`, `1/0`).
        return ConditionsCheck(ran=True, problem="Maxima can't compute the list: a value isn't valid Maxima or can't "
                                                 "be computed (a matrix's rows of different lengths, a division by "
                                                 "zero). Check every value.")
    if not check.ran:
        return ConditionsCheck()
    for line in lines:
        # variant_checks' own words for a check that errs on every computed draw.
        if any(p.startswith(f"Line {line.number} ") and "can't be computed on any draw" in p for p in check.problems):
            return ConditionsCheck(ran=True, problem=f"The condition `{checks[line.number]}` can't be computed on any "
                                                     "variant: write it in Maxima, on the names in NAMES.")
    meanings = {line.number: line.text for line in lines}
    failed = {number: "its values can't be computed" for number in check.broken}
    for number, missed in check.failed.items():
        failed[number] = "; ".join(f"not: {meanings[n]}" for n in missed)
    if len(failed) == rows.count:
        shown = "; ".join(f"{rows.shown(k)} ({failed[k]})" for k in sorted(failed)[:3])
        return ConditionsCheck(ran=True, failed=failed,
                               problem=f"Every variant fails a condition, e.g. {shown}. Write variants that meet them.")
    return ConditionsCheck(ran=True, failed=failed)
