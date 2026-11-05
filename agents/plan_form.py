"""
The plan as a form (Small steps' Planner, Michele, 2026-11-05; docs/small_steps_planner.md).

WHY A FORM. Today's plan is prose the Sonnet Planner writes with the person, and every later step
reads it again (the Small steps authors get it pasted as THE PLAN). A small model can't hold a whole
plan in its head; it can fill or change a few fields, and code can check each one right after. The
form is also what the person reads and edits, and code knows which field the person decided and
which one an assistant proposed, so the plan shows them apart ("a plan that's easy to approve without
reading it is a failed critic", 2026-07-31).

WHAT IT HOLDS. Today's plan sections (GOAL, STRUCTURE, RANDOMIZATION, ANSWER TESTS, FEEDBACK, ...),
cut into fields, plus the items of STACK's own review list that belong to the plan (upstream issue
1925, kept for the Planner on 2026-11-03): what the question asks the student to do, the notions the
course has taught, what counts as a right answer, the marking policy, the source and its licence.

HOW A MODEL WRITES IT. One row per line, `KEY | value`:

    GOAL | Differentiate a product with the product rule
    PARAMETER a | integer -6..6, not 0
    PART 1 ASK | the derivative of x^n*e^(a*x)
    PART 1 BOX | algebraic
    PART 1 ACCEPT | any equivalent form
    PART 1 MISTAKE | n*x^(n-1)*a*e^(a*x) | 0 | the derivative of a product is not the product of the derivatives

A reply holds only the rows it changes; `(none)` empties a field, `PART 2 | (remove)` removes a part.
The MISTAKE rows a reply gives for a part replace that part's list.

WHAT CODE DOES WITH IT. Reads the rows (a line that doesn't read is named, for a free retry), checks the
form (problems()), renders it for the person (render()) and writes today's plan text from it
(to_plan_text()), so the builds after it read a plan as they always have.
"""

import re
from dataclasses import dataclass, field, replace
from typing import Optional

from agents.small_steps_format import ReplyError

# Who decided a field. The person's word wins over every proposal; code fills what has one right value.
PERSON, ASSISTANT, CODE = "person", "assistant", "code"
EXAMPLE = "example:"   # + the id of the plan an idea came from (agents/plan_library.py)

NONE = "(none)"
REMOVE = "(remove)"

# What an answer box can be: STACK's input types, and the interactions a plan may name (built with
# blocks). Small steps builds only some of them (agents/pipelines.py's SMALL_STEPS_TYPES); the rest go
# to the AI author, and the form still says what the teacher wants.
BOX_KINDS = ("algebraic", "numerical", "matrix", "radio", "dropdown", "checkbox", "boolean", "units",
             "equiv", "textarea", "string", "notes", "singlechar", "varmatrix", "parsons", "jsxgraph",
             "geogebra")
CHOICE_BOXES = ("radio", "dropdown", "checkbox", "boolean")

# What counts as a right answer: a menu, so code can read it, compare it with a built question and one
# day write the grading from it (the grading menu, docs/small_steps_pipeline.md §6). `N` and `T` are a
# number; "other: ..." is the way out, in words. Each entry: (category, how it is written, the pattern
# that reads it). A task with many right answers is graded by its defining properties (STACK's review
# list): that is "property".
ACCEPT_MENU = (
    ("equivalent", "any equivalent form", r"any equivalent form|equivalent"),
    ("factored", "factored form", r"factori[sz]ed|factored"),
    ("expanded", "expanded form", r"expanded"),
    ("lowest terms", "a fraction in lowest terms", r"lowest terms"),
    ("partial fractions", "partial fractions", r"partial fractions?"),
    ("completed square", "completed square", r"complet\w* (the )?square"),
    ("sig figs", "rounded to N significant figures", r"(\d+) significant figures?|(\d+) sig\.? ?figs?"),
    ("decimals", "rounded to N decimal places", r"(\d+) decimal places?|(\d+) d\.?p\.?"),
    ("tolerance", "within T of the answer", r"within ([0-9.eE%+-]+)"),
    ("constant", "up to an added constant", r"up to an? (added |additive )?constant"),
    ("multiple", "up to a non-zero multiple", r"up to an? (non-?zero |scalar )?multiple"),
    ("same", "exactly as written, up to order", r"exactly as written|up to order"),
    ("units", "with units", r"\bunits?\b"),
    ("choice", "the right option", r"right options?|correct options?"),
    ("property", "has the property: <in words>", r"has the property:?\s*\S"),
    ("other", "other: <in words>", r"^other:\s*\S"),
)
_ACCEPT_PATTERNS = [(category, re.compile(pattern, re.I)) for category, _written, pattern in ACCEPT_MENU]

# The fields of the whole question, in the order they are shown; KEYWORDS (English search words for
# the library, agents/plan_search.py) is code's and the search's, never shown to the person.
QUESTION_FIELDS = ("GOAL", "ASKS", "COURSE", "CASES", "MARKING", "SOLUTION", "SOURCE", "LANGUAGES",
                   "REFERENCES", "EXTRA_TESTS", "KEYWORDS")
PART_FIELDS = ("ASK", "BOX", "ANSWER", "ACCEPT", "FOLLOWS", "FEEDBACK")
LABELS = {
    "GOAL": "What it tests", "ASKS": "Kind of task", "COURSE": "What the course has taught",
    "CASES": "Cases to balance", "MARKING": "Marking", "SOLUTION": "Solution and hints",
    "SOURCE": "Source", "LANGUAGES": "Other languages", "REFERENCES": "Documentation to read",
    "EXTRA_TESTS": "Extra test cases", "ASK": "Asks", "BOX": "Answer box", "ANSWER": "Right answer",
    "ACCEPT": "Counts as right", "FOLLOWS": "Uses the answer of", "FEEDBACK": "A right answer is told",
}
# What the student is asked to do (the Planner's teaching choices): recall ... criticise a fallacy.
ASKS_MENU = ("recall", "calculate", "classify", "interpret", "justify", "extend", "construct an example",
             "criticise a fallacy")

_PART_ROW = re.compile(r"^PART\s+(\d+)(?:\s+([A-Z]+))?$", re.I)
_PARAMETER_ROW = re.compile(r"^PARAMETER\s+([A-Za-z_%][A-Za-z0-9_]*)$", re.I)
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


@dataclass
class Mistake:
    expression: str          # the wrong answer itself, in the question's values: (n-1)^2
    score: str = "0"         # what it scores, from 0 to under 1
    hint: str = ""           # what the student is told


@dataclass
class Part:
    number: int
    ask: str = ""            # what this part asks, in a few words
    box: str = ""            # one of BOX_KINDS
    answer: str = ""         # the right answer, in the question's values (Maxima or words)
    accept: str = ""         # from ACCEPT_MENU
    follows: str = ""        # "part 1" when this answer may use an earlier one (follow-through); "" if not
    feedback: str = ""       # what a right answer is told (optional)
    mistakes: list = field(default_factory=list)   # [Mistake]


@dataclass
class Parameter:
    name: str
    draw: str                # "integer -6..6, not 0", "one of 2, 3, 5", or Maxima: rand_with_step(2, 10, 2)
    why: str = ""


@dataclass
class PlanForm:
    values: dict = field(default_factory=dict)        # QUESTION_FIELDS -> text
    parameters: list = field(default_factory=list)    # [Parameter]
    parts: list = field(default_factory=list)         # [Part], numbered from 1
    # field key ("GOAL", "PART 1 ASK", "PART 1 MISTAKES", "PARAMETER a") -> PERSON / ASSISTANT / CODE /
    # EXAMPLE + id. A field nobody set has no entry.
    origin: dict = field(default_factory=dict)

    def get(self, key: str) -> str:
        return self.values.get(key, "")

    def part(self, number: int) -> Optional[Part]:
        return next((p for p in self.parts if p.number == number), None)

    def parameter(self, name: str) -> Optional[Parameter]:
        return next((p for p in self.parameters if p.name == name), None)

    def copy(self) -> "PlanForm":
        return PlanForm(values=dict(self.values), parameters=[replace(p) for p in self.parameters],
                        parts=[replace(p, mistakes=[replace(m) for m in p.mistakes]) for p in self.parts],
                        origin=dict(self.origin))


# --- Reading rows -------------------------------------------------------------------------------------

@dataclass
class Row:
    key: str                 # "GOAL", "PART 1 ASK", "PART 1 MISTAKE", "PART 2", "PARAMETER a"
    cells: list              # the values after the key, each stripped
    line: int                # its line in the reply, from 1, for the error


def _clean(line: str) -> str:
    """A row as a model writes it: a bullet, backticks or bold around it taken off."""
    line = line.strip()
    line = re.sub(r"^(?:[-*•]\s+|\d+[.)]\s+)", "", line)
    return line.strip("`").replace("**", "").strip()


def read_rows(text: str, *, allowed: Optional[set] = None) -> list:
    """
    The reply's rows, in order. A line that isn't a row of the form is a ReplyError naming it, so the
    model is asked again for that line only (a format retry, free). Blank lines, and a line `(nothing
    to change)`, are skipped. `allowed`, when given, limits the keys a reply may set (a step that writes
    the parts may not touch the goal): a row outside it is named the same way.
    """
    rows, problems = [], []
    for number, raw in enumerate((text or "").splitlines(), 1):
        line = _clean(raw)
        if not line or line.lower() in ("(nothing to change)", "(no change)", NONE):
            continue
        if "|" not in line:
            # `GOAL: the derivative` has one reading when GOAL is a field: read as its row.
            colon = re.match(r"^([A-Za-z][A-Za-z0-9_ ]*?)\s*:\s*(\S.*)$", line)
            if colon and _key(colon.group(1)) is not None:
                line = f"{colon.group(1)} | {colon.group(2)}"
            else:
                problems.append(f"line {number} is not a row `KEY | value`: {raw.strip()[:120]}")
                continue
        head, *cells = [cell.strip() for cell in line.split("|")]
        key = _key(head)
        if key is None:
            problems.append(f"line {number}: no field called `{head[:60]}` (the fields: {', '.join(QUESTION_FIELDS)}, "
                            f"PARAMETER <name>, PART <n> {'/'.join(PART_FIELDS)}/MISTAKE, PART <n> | {REMOVE})")
            continue
        if allowed is not None and _family(key) not in allowed:
            problems.append(f"line {number}: `{key}` is not yours to set here (yours: {', '.join(sorted(allowed))})")
            continue
        cells = [cell for cell in cells]
        if not any(cells):
            problems.append(f"line {number}: `{key}` has no value; write {NONE} to empty it")
            continue
        rows.append(Row(key, cells, number))
    if problems:
        raise ReplyError("; ".join(problems))
    return rows


def _key(head: str) -> Optional[str]:
    """The row's key in its standard spelling, or None when it names no field."""
    head = re.sub(r"\s+", " ", head.strip()).strip(":")
    upper = head.upper()
    if upper in QUESTION_FIELDS:
        return upper
    match = _PARAMETER_ROW.match(head)
    if match:
        return f"PARAMETER {match.group(1)}"
    match = _PART_ROW.match(head)
    if match:
        sub = (match.group(2) or "").upper()
        if sub in PART_FIELDS + ("MISTAKE", ""):
            return f"PART {int(match.group(1))}" + (f" {sub}" if sub else "")
    return None


def _family(key: str) -> str:
    """The kind of row a key is, for `allowed`: "GOAL", "PARAMETER", "PART ASK", "PART MISTAKE", "PART"."""
    if key.startswith("PARAMETER "):
        return "PARAMETER"
    if key.startswith("PART "):
        bits = key.split()
        return f"PART {bits[2]}" if len(bits) > 2 else "PART"
    return key


# --- Applying rows ------------------------------------------------------------------------------------

def apply_rows(form: PlanForm, rows: list, who: str, mistakes: str = "replace") -> tuple:
    """
    (the new form, the keys it changed): `rows` set by `who`. A field the person decided is not changed
    by anyone else: such a row is dropped and its key returned in the third place, so code can say so
    ("you chose that; I left it") rather than overwrite the person's word. Problems a single row has
    (a part number out of reach, a score not a number) are ReplyErrors, named by line.

    `mistakes`: "replace", a part's MISTAKE rows are its whole list (a draft); "merge", each row changes the
    mistake with the same expression or adds one, and `| (remove)` takes one out (the teacher's message:
    on the bench, 2026-11-05, B2, rewriting only the mistake the teacher named dropped the others, three
    times in one conversation).
    """
    new = form.copy()
    changed, kept, problems = [], [], []
    mistakes_given, removals = {}, {}

    def owned_by_person(key: str) -> bool:
        return who != PERSON and new.origin.get(key) == PERSON

    for row in rows:
        key, cells = row.key, _mended(row)
        value = cells[0]
        one_value = 2 if key.startswith("PARAMETER ") else 1
        if who == CODE and not key.endswith("MISTAKE") and len(cells) > one_value:
            # What code itself stored (a library entry): a bar inside a value, |x|, joined back.
            cells = cells[:one_value - 1] + [" | ".join(cells[one_value - 1:])]
        if not key.endswith("MISTAKE") and len(cells) > one_value:
            # `PART 2 FOLLOWS | part 1 | 1` (the bench, 2026-11-05, B76): one value only, said with the row.
            shape = "`PARAMETER name | draw | why`" if key.startswith("PARAMETER ") else f"`{key} | value`"
            problems.append(f"line {row.line}: {shape} has one value; this row has {len(cells)}")
            continue
        if key in QUESTION_FIELDS:
            if owned_by_person(key):
                kept.append(key)
                continue
            new.values[key] = "" if value == NONE else " | ".join(cells)
            new.origin[key] = who
            changed.append(key)
        elif key.startswith("PARAMETER "):
            name = key.split(" ", 1)[1]
            if owned_by_person(key):
                kept.append(key)
                continue
            new.parameters = [p for p in new.parameters if p.name != name]
            if value != NONE:
                new.parameters.append(Parameter(name, value, cells[1] if len(cells) > 1 else ""))
            new.origin[key] = who
            changed.append(key)
        else:
            bits = key.split()
            number = int(bits[1])
            sub = bits[2] if len(bits) > 2 else ""
            if number < 1 or number > len(new.parts) + 1:
                problems.append(f"line {row.line}: there is no part {number} (parts: 1 to {len(new.parts)}; "
                                f"a new one is part {len(new.parts) + 1})")
                continue
            if sub == "ASK" and value == REMOVE:
                sub = ""   # `PART 2 ASK | (remove)` (B68): the part goes
            if not sub:
                if value != REMOVE:
                    problems.append(f"line {row.line}: `PART {number}` alone only takes {REMOVE}")
                    continue
                if new.origin.get(f"PART {number} ASK") == PERSON and who != PERSON:
                    kept.append(key)
                    continue
                _remove_part(new, number)
                changed.append(key)
                continue
            part = new.part(number) or _add_part(new)
            if sub == "MISTAKE":
                mkey = f"PART {number} MISTAKES"
                if owned_by_person(mkey):
                    kept.append(mkey)
                    continue
                if value == NONE:
                    mistakes_given.setdefault(number, [])
                    continue
                if REMOVE in cells[1:]:
                    # `| (remove)` in any cell after the expression removes it (the bench, 2026-11-05: B72
                    # wrote `expr | 0 | (remove)`); a draft that replaces the list just leaves it out.
                    if mistakes == "merge":
                        removals.setdefault(number, []).append(value)
                    continue
                if len(cells) > 3:
                    if any(cell.lower().startswith("penalty") for cell in cells[2:]):
                        problems.append(f"line {row.line}: a MISTAKE row is `expression | score | hint`; a penalty or "
                                        f"anything else about the marking goes in MARKING")
                        continue
                    cells = cells[:2] + [" | ".join(cells[2:])]   # a hint with bars in it: |x|
                score = cells[1] if len(cells) > 1 else "0"
                if not _is_score(score):
                    problems.append(f"line {row.line}: a mistake's score is a number from 0 to 1 (1 for another right "
                                    f"answer), not `{score}`")
                    continue
                mistakes_given.setdefault(number, []).append(
                    Mistake(value, _score_text(score), cells[2] if len(cells) > 2 else ""))
                continue
            pkey = f"PART {number} {sub}"
            if owned_by_person(pkey):
                kept.append(pkey)
                continue
            setattr(part, sub.lower(), "" if value == NONE else " | ".join(cells))
            new.origin[pkey] = who
            changed.append(pkey)
    for number in sorted(set(mistakes_given) | set(removals)):
        part = new.part(number)
        if part is None:
            continue
        given = mistakes_given.get(number, [])
        if mistakes == "merge":
            gone = {_bare(e) for e in removals.get(number, [])}
            merged = [m for m in part.mistakes if _bare(m.expression) not in gone]
            for mistake in given:
                at = next((i for i, m in enumerate(merged) if _bare(m.expression) == _bare(mistake.expression)), None)
                if at is None:
                    merged.append(mistake)
                else:
                    merged[at] = mistake
            given = merged
        part.mistakes = given
        new.origin[f"PART {number} MISTAKES"] = who
        changed.append(f"PART {number} MISTAKES")
    if problems:
        raise ReplyError("; ".join(problems))
    return new, changed, kept


def _mended(row: Row) -> list:
    """
    A row's cells with what has one reading mended: `(remove)` on a field that isn't a part or a mistake
    empties it, as `(none)` does (B76's `PARAMETER c | (remove)` was kept as the draw "(remove)"); a value
    that repeats its own label (`PART 2 FOLLOWS | Uses the answer of: part 1`) loses the label.
    """
    cells = list(row.cells)
    sub = row.key.split()[2] if row.key.startswith("PART ") and len(row.key.split()) > 2 else row.key
    if cells[0] == REMOVE and not row.key.startswith("PART ") and not row.key.endswith("MISTAKE"):
        cells[0] = NONE
    elif cells[0] == REMOVE and row.key.startswith("PART ") and sub not in ("ASK", "MISTAKE") and len(row.key.split()) > 2:
        cells[0] = NONE
    name = LABELS.get(sub, "")
    if name and cells[0].lower().startswith(name.lower() + ":"):
        cells[0] = cells[0][len(name) + 1:].strip() or NONE
    return cells


def _add_part(form: PlanForm) -> Part:
    part = Part(len(form.parts) + 1)
    form.parts.append(part)
    return part


def _remove_part(form: PlanForm, number: int) -> None:
    """Part `number` goes; the later ones move up one, their origins and FOLLOWS with them."""
    form.parts = [p for p in form.parts if p.number != number]
    origin = {}
    for key, who in form.origin.items():
        match = re.match(r"^PART (\d+)( .*)?$", key)
        if not match:
            origin[key] = who
        elif int(match.group(1)) < number:
            origin[key] = who
        elif int(match.group(1)) > number:
            origin[f"PART {int(match.group(1)) - 1}{match.group(2) or ''}"] = who
    form.origin = origin
    for part in form.parts:
        if part.number > number:
            part.number -= 1
        followed = _followed_part(part.follows)
        if followed == number:
            part.follows = ""
        elif followed and followed > number:
            part.follows = f"part {followed - 1}"


def _bare(expression: str) -> str:
    """An expression without its spaces: two rows naming the same mistake, written apart."""
    return re.sub(r"\s+", "", expression or "")


def _is_score(text: str) -> bool:
    try:
        value = float(text.strip().rstrip("%")) / (100 if text.strip().endswith("%") else 1)
    except ValueError:
        return False
    return 0 <= value <= 1   # 1: another right answer, written otherwise ("also right")


def _score_text(text: str) -> str:
    text = text.strip()
    if text.endswith("%"):
        return f"{float(text[:-1]) / 100:g}"
    return f"{float(text):g}"


def _followed_part(follows: str) -> Optional[int]:
    match = re.search(r"(\d+)", follows or "")
    return int(match.group(1)) if match else None


# --- Writing rows -------------------------------------------------------------------------------------

def to_rows(form: PlanForm, *, keywords: bool = True) -> str:
    """The form as rows, the way a model reads and writes it."""
    lines = []
    for key in QUESTION_FIELDS:
        if key == "KEYWORDS" and not keywords:
            continue
        if form.get(key):
            lines.append(f"{key} | {form.get(key)}")
    for parameter in form.parameters:
        lines.append(f"PARAMETER {parameter.name} | {parameter.draw}" + (f" | {parameter.why}" if parameter.why else ""))
    for part in form.parts:
        for sub in PART_FIELDS:
            value = getattr(part, sub.lower())
            if value:
                lines.append(f"PART {part.number} {sub} | {value}")
        for mistake in part.mistakes:
            lines.append(f"PART {part.number} MISTAKE | {mistake.expression} | {mistake.score}"
                         + (f" | {mistake.hint}" if mistake.hint else ""))
    return "\n".join(lines)


def from_rows(text: str, who: str = CODE) -> PlanForm:
    """A form from rows alone (a stored plan, a test); a row that doesn't read raises ReplyError."""
    form, _changed, _kept = apply_rows(PlanForm(), read_rows(text), who)
    return form


# --- Checking -----------------------------------------------------------------------------------------

def accept_category(text: str) -> tuple:
    """(category from ACCEPT_MENU, its number or "") for an ACCEPT value; ("", "") when none reads it."""
    for category, pattern in _ACCEPT_PATTERNS:
        match = pattern.search(text or "")
        if match:
            number = next((g for g in match.groups() if g and re.match(r"[0-9.]", g)), "") if match.groups() else ""
            return category, number
    return "", ""


def accept_menu_text() -> str:
    """The menu as a model is shown it: one written form per line."""
    return "\n".join(f"- {written}" for _category, written, _pattern in ACCEPT_MENU)


def problems(form: PlanForm, *, silent_marks_allowed: bool = False) -> list:
    """
    What the form still lacks or gets wrong, as (key, what) pairs, in the order the person would fix
    them: the goal, the parts, then the rest. Each is one precise line, for the step that fills it and
    for the person. Code checks what it can read; the mathematics is the build's and the engine's.
    """
    found = []
    if not form.get("GOAL"):
        found.append(("GOAL", "what the question tests is not said yet"))
    if not form.parts:
        found.append(("PART 1 ASK", "the question has no part yet"))
    names = {p.name for p in form.parameters}
    decimals = any(re.search(r"\d\.\d", p.draw) for p in form.parameters)
    silent = silent_marks_allowed or "silent marks: allowed" in form.get("MARKING").lower()
    for part in form.parts:
        n = part.number
        if not part.ask:
            found.append((f"PART {n} ASK", f"part {n} doesn't say what it asks"))
        if not part.box:
            found.append((f"PART {n} BOX", f"part {n} has no answer box"))
        elif part.box.lower() not in BOX_KINDS:
            found.append((f"PART {n} BOX", f"part {n}'s answer box `{part.box}` is none of: {', '.join(BOX_KINDS)}"))
        if not part.accept:
            found.append((f"PART {n} ACCEPT", f"part {n} doesn't say what counts as a right answer"))
        elif not accept_category(part.accept)[0]:
            found.append((f"PART {n} ACCEPT", f"part {n}'s `{part.accept}` is not on the menu of what counts as "
                                              f"right; write it as one of them, or `other: <in words>`"))
        followed = _followed_part(part.follows)
        if part.follows and (followed is None or not 1 <= followed < n):
            found.append((f"PART {n} FOLLOWS", f"part {n} can only use the answer of an earlier part, not `{part.follows}`"))
        for index, mistake in enumerate(part.mistakes, 1):
            if part.answer and _same_text(mistake.expression, part.answer):
                found.append((f"PART {n} MISTAKES", f"part {n}'s mistake {index} is written as the right answer itself"))
            if not mistake.hint and not silent and not _also_right(mistake):
                found.append((f"PART {n} MISTAKES", f"part {n}'s mistake {index} has no hint: every way to lose "
                                                    f"marks gets one, unless MARKING says `Silent marks: allowed`"))
        # Decimal values and an exact comparison: a right answer rounded by the student is marked wrong (the
        # bench, 2026-11-05, B73: masses of 0.4 kg, "any equivalent form"; the question itself used a tolerance).
        if decimals and part.box.lower() in ("numerical", "algebraic") and accept_category(part.accept)[0] in ("equivalent", "same"):
            found.append((f"PART {n} ROUNDING", f"part {n}'s values are decimals but its answer must equal the right one "
                                                f"exactly: say a tolerance or a rounding, or that exact is meant"))
        named = _form_named(f"{part.ask} {form.get('GOAL') if len(form.parts) == 1 else ''}")
        if named and accept_category(part.accept)[0] == "equivalent":
            found.append((f"PART {n} FORM", f"part {n} asks to {named}, but any equivalent answer counts as right, "
                                            f"the question's own expression too: should only that form count?"))
        if part.box.lower() in ("boolean", "radio", "dropdown") and names and not form.get("CASES"):
            found.append(("CASES", f"part {n}'s answer is a choice that changes with the values: say how each "
                                   f"answer comes up about equally often"))
    for parameter in form.parameters:
        if not _NAME.match(parameter.name):
            found.append((f"PARAMETER {parameter.name}", f"`{parameter.name}` is not a name a value can have"))
        if not parameter.draw.strip():
            found.append((f"PARAMETER {parameter.name}", f"`{parameter.name}` doesn't say how it is drawn"))
    # A value named as STACK forbids, or after one of Maxima's settings (`simp`), breaks the build later.
    from agents.maxima_tidy import SETTINGS
    from agents.stack_forbidden_names import FORBIDDEN_FUNCTIONS, FORBIDDEN_VARIABLES
    for parameter in form.parameters:
        if parameter.name in FORBIDDEN_VARIABLES or parameter.name in FORBIDDEN_FUNCTIONS or parameter.name in SETTINGS:
            found.append((f"PARAMETER {parameter.name}", f"`{parameter.name}` is a name STACK or Maxima keeps for "
                                                         f"itself; choose another"))
    # The same key named twice says one thing: the first wording is kept.
    seen, unique = set(), []
    for key, what in found:
        if (key, what) not in seen:
            seen.add((key, what))
            unique.append((key, what))
    return unique


# A task that names the form of its answer (English and Italian, the banks' languages): (pattern, the form).
_FORM_WORDS = (
    (r"\bfactori[sz]e|\bfactor\b|\bfattorizz|scomponi in fattori", "factor"),
    (r"partial fractions?|fratti semplici|decompos|scomponi", "decompose into partial fractions"),
    (r"complet\w* the square|completa\w* (il )?quadrato|vertex form|forma canonica", "complete the square"),
    (r"\bexpand|\bsviluppa|\bespandi", "expand"),
    (r"\bsimplif|\bsemplific", "simplify"),
    (r"lowest terms|minimi termini|\breduce the fraction|\briduci", "reduce to lowest terms"),
)


def _form_named(text: str) -> str:
    """The form a part's words ask for ("factor", "complete the square"), or ""."""
    for pattern, form in _FORM_WORDS:
        if re.search(pattern, text or "", re.I):
            return form
    return ""


def _also_right(mistake: Mistake) -> bool:
    """A row scoring full marks: another right answer, written otherwise."""
    try:
        return float(mistake.score) >= 1
    except ValueError:
        return False


def _same_text(a: str, b: str) -> bool:
    return re.sub(r"\s+", "", a or "") == re.sub(r"\s+", "", b or "")


# --- The person's view, and today's plan ----------------------------------------------------------------

def must_confirm(form: PlanForm) -> list:
    """
    The fields the person confirms before anything is built: what it tests and what each part asks
    (GOAL and STRUCTURE were the plan's non-negotiable sections). The rest the person may leave as
    proposed, seeing which ones were (chosen()).
    """
    return ["GOAL"] + [f"PART {p.number} ASK" for p in form.parts]


def unconfirmed(form: PlanForm) -> list:
    return [key for key in must_confirm(form) if form.origin.get(key) != PERSON]


def chosen(form: PlanForm) -> list:
    """The fields an assistant or an example filled and the person hasn't touched, in the form's order."""
    order = list(QUESTION_FIELDS) + [f"PARAMETER {p.name}" for p in form.parameters]
    for part in form.parts:
        order += [f"PART {part.number} {sub}" for sub in PART_FIELDS] + [f"PART {part.number} MISTAKES"]
    return [key for key in order if key != "KEYWORDS" and form.origin.get(key, "").startswith((ASSISTANT, EXAMPLE))
            and _has_value(form, key)]


def _has_value(form: PlanForm, key: str) -> bool:
    if key in QUESTION_FIELDS:
        return bool(form.get(key))
    if key.startswith("PARAMETER "):
        return form.parameter(key.split(" ", 1)[1]) is not None
    bits = key.split()
    part = form.part(int(bits[1]))
    if part is None:
        return False
    return bool(part.mistakes) if bits[2] == "MISTAKES" else bool(getattr(part, bits[2].lower(), ""))


def label(key: str) -> str:
    """A field's name for the person: "Part 2, counts as right"."""
    if key.startswith("PARAMETER "):
        return f"the value {key.split(' ', 1)[1]}"
    if key.endswith(" ROUNDING"):
        return f"part {key.split()[1]}, how close counts as right"
    if key.endswith(" FORM"):
        return f"part {key.split()[1]}, the form of the answer"
    bits = key.split()
    if bits[0] == "PART" and len(bits) > 2:
        what = "mistakes" if bits[2] == "MISTAKES" else LABELS.get(bits[2], bits[2]).lower()
        return f"part {bits[1]}, {what}"
    return LABELS.get(key, key).lower()


def render(form: PlanForm, *, mark: str = " *") -> str:
    """
    The form as the person reads it: plain lines, each field the assistant chose marked with `mark`
    and a line at the end saying what the mark means. Never the search words.
    """
    picked = set(chosen(form))
    lines = []

    def show(key: str, name: str, value: str):
        if value:
            lines.append(f"- {name}: {value}{mark if key in picked else ''}")

    for key in ("GOAL", "ASKS", "COURSE"):
        show(key, LABELS[key], form.get(key))
    if form.parameters:
        lines.append("- Values drawn:")
        for p in form.parameters:
            star = mark if f"PARAMETER {p.name}" in picked else ""
            lines.append(f"  - {p.name}: {p.draw}" + (f" ({p.why})" if p.why else "") + star)
    show("CASES", LABELS["CASES"], form.get("CASES"))
    for part in form.parts:
        lines.append(f"- Part {part.number}:")
        for sub in PART_FIELDS:
            key = f"PART {part.number} {sub}"
            value = getattr(part, sub.lower())
            if value:
                lines.append(f"  - {LABELS[sub]}: {value}{mark if key in picked else ''}")
        if part.mistakes:
            star = mark if f"PART {part.number} MISTAKES" in picked else ""
            lines.append(f"  - Mistakes with their own feedback:{star}")
            for m in part.mistakes:
                scores = "also right" if _also_right(m) else f"scores {m.score}"
                lines.append(f"    - {m.expression} ({scores})" + (f": {m.hint}" if m.hint else ""))
    for key in ("MARKING", "SOLUTION", "SOURCE", "LANGUAGES", "REFERENCES", "EXTRA_TESTS"):
        show(key, LABELS[key], form.get(key))
    if picked:
        lines.append(f"\n({mark.strip()} = proposed by the assistant; change anything you like.)")
    return "\n".join(lines)


def to_plan_text(form: PlanForm) -> str:
    """
    Today's plan (definitions/agents/planner/1_job.md's sections), written by code from the form, so the
    builds after the Planner, ours and Small steps, read a plan exactly as they always have.
    """
    def or_none(text: str) -> str:
        return text if text.strip() else NONE

    parts = form.parts
    if len(parts) <= 1:
        structure = "Single part" + (f": {parts[0].ask}" if parts and parts[0].ask else "")
    else:
        lines = ["Numbered parts:"]
        for p in parts:
            follows = f" (may use the answer of {p.follows}: follow-through)" if p.follows else ""
            lines.append(f"({p.number}) {p.ask}{follows}")
        structure = "\n".join(lines)
    randomization = [f"- {p.name}: {p.draw}" + (f" ({p.why})" if p.why else "") for p in form.parameters]
    if form.get("CASES"):
        randomization.append(f"- Cases: {form.get('CASES')}")
    tests, feedback = [], []
    for p in parts:
        head = f"Part {p.number}: " if len(parts) > 1 else ""
        answer = f"; right answer {p.answer}" if p.answer else ""
        tests.append(f"{head}{p.box} answer box; counts as right: {p.accept}{answer}")
        lines = []
        if p.feedback:
            lines.append(f"right: {p.feedback}")
        for m in p.mistakes:
            if _also_right(m):
                lines.append(f"also right (full marks): `{m.expression}`" + (f", told: {m.hint}" if m.hint else ""))
                continue
            lines.append(f"mistake `{m.expression}`, scores {m.score}" + (f", hint: {m.hint}" if m.hint else ""))
        if lines:
            feedback.append(f"{head}" + "; ".join(lines))
    for key in ("MARKING", "SOLUTION"):
        if form.get(key):
            feedback.append(f"{LABELS[key]}: {form.get(key)}")
    # What the student does, what the course has taught and where the idea came from belong with the goal.
    goal = [or_none(form.get("GOAL"))] + [f"{LABELS[key]}: {form.get(key)}" for key in ("ASKS", "COURSE", "SOURCE")
                                          if form.get(key)]
    return "\n".join([
        f"GOAL (non-negotiable): {chr(10).join(goal)}",
        f"STRUCTURE (non-negotiable): {structure}",
        f"RANDOMIZATION (negotiable): {chr(10).join(randomization) if randomization else NONE}",
        f"ANSWER TESTS (negotiable): {chr(10).join(tests) if tests else NONE}",
        f"FEEDBACK (negotiable): {chr(10).join(feedback) if feedback else NONE}",
        f"PRT/QTEST SUGGESTIONS: {or_none(form.get('EXTRA_TESTS'))}",
        f"REFERENCE POINTERS (optional): {or_none(form.get('REFERENCES'))}",
        f"ADDITIONAL LANGUAGES (optional): {or_none(form.get('LANGUAGES'))}",
    ])
