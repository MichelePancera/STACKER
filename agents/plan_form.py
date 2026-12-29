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

A part with several answer boxes (a point's coordinates, x, y and z of a system: the bench, 2026-11-05,
B81) names each box in its rows, and each box has its own kind, right answer, what counts as right and
mistakes; what the part asks and whether it follows an earlier one stay the part's:

    PART 2 ASK | solve the system at k = k1
    PART 2 BOX x | algebraic
    PART 2 ANSWER x | sol[1]
    PART 2 BOX y | algebraic

A reply holds only the rows it changes; `(none)` empties a field, `PART 2 | (remove)` removes a part,
`PART 2 BOX y | (remove)` (or `(none)`) a box. The MISTAKE rows a reply gives for a box replace that box's list.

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
# The fields each answer box has (a part with several boxes names the box after them: `PART 2 BOX x`).
BOX_FIELDS = ("BOX", "ANSWER", "ACCEPT")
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

# A box's name: a word (x, ans2y) or a number (`PART 1 BOX 1`, the bench, 2026-11-06, B61).
_PART_ROW = re.compile(r"^PART\s+(\d+)(?:\s+([A-Z]+)(?:\s+([A-Za-z0-9][A-Za-z0-9_]*))?)?$", re.I)
_PARAMETER_ROW = re.compile(r"^PARAMETER\s+([A-Za-z_%][A-Za-z0-9_]*)$", re.I)
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


@dataclass
class Mistake:
    expression: str          # the wrong answer itself, in the question's values: (n-1)^2
    score: str = "0"         # what it scores, from 0 to under 1
    hint: str = ""           # what the student is told


@dataclass
class Box:
    name: str = ""           # "" for a part's only box; else its name in the part's rows: x, y, z
    kind: str = ""           # one of BOX_KINDS
    answer: str = ""         # the right answer, in the question's values (Maxima or words)
    accept: str = ""         # from ACCEPT_MENU
    mistakes: list = field(default_factory=list)   # [Mistake]


@dataclass
class Part:
    number: int
    ask: str = ""            # what this part asks, in a few words
    follows: str = ""        # "part 1" when this answer may use an earlier one (follow-through); "" if not
    feedback: str = ""       # what a right answer is told (optional)
    boxes: list = field(default_factory=lambda: [Box()])   # [Box], at least one

    # Most parts have one box: its fields read and written as the part's own.
    @property
    def box(self) -> str:
        return self.boxes[0].kind

    @box.setter
    def box(self, value: str) -> None:
        self.boxes[0].kind = value

    @property
    def answer(self) -> str:
        return self.boxes[0].answer

    @answer.setter
    def answer(self, value: str) -> None:
        self.boxes[0].answer = value

    @property
    def accept(self) -> str:
        return self.boxes[0].accept

    @accept.setter
    def accept(self, value: str) -> None:
        self.boxes[0].accept = value

    @property
    def mistakes(self) -> list:
        return self.boxes[0].mistakes

    @mistakes.setter
    def mistakes(self, value: list) -> None:
        self.boxes[0].mistakes = value

    def named(self, name: str) -> Optional[Box]:
        return next((b for b in self.boxes if b.name == name), None)

    def all_mistakes(self) -> list:
        return [m for b in self.boxes for m in b.mistakes]

    def copy(self) -> "Part":
        return replace(self, boxes=[replace(b, mistakes=[replace(m) for m in b.mistakes]) for b in self.boxes])


def box_key(number: int, sub: str, name: str = "") -> str:
    """A box field's key: `PART 2 BOX`, or `PART 2 BOX x` for box x of a part with several (MISTAKES too)."""
    return f"PART {number} {sub}" + (f" {name}" if name else "")


def key_bits(key: str) -> tuple:
    """(part number, field, box name) of a part's key: `PART 2 ANSWER x` -> (2, "ANSWER", "x"); (0, key, "") otherwise."""
    bits = key.split()
    if len(bits) < 2 or bits[0] != "PART" or not bits[1].isdigit():
        return 0, key, ""
    return int(bits[1]), bits[2] if len(bits) > 2 else "", bits[3] if len(bits) > 3 else ""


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
                        parts=[p.copy() for p in self.parts], origin=dict(self.origin))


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
                            f"PARAMETER <name>, PART <n> {'/'.join(PART_FIELDS)}/MISTAKE, PART <n> | {REMOVE}; "
                            f"a box of several in a part: PART <n> {'/'.join(BOX_FIELDS)}/MISTAKE <box name>)")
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
        sub, name = (match.group(2) or "").upper(), match.group(3) or ""
        if name and sub not in BOX_FIELDS + ("MISTAKE",):
            return None
        if sub in PART_FIELDS + ("MISTAKE", ""):
            return f"PART {int(match.group(1))}" + (f" {sub}" if sub else "") + (f" {name}" if name else "")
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
    # Per box (by identity: a box's name may change in the same reply): (part number, box), its mistakes.
    touched, mistakes_given, removals = {}, {}, {}

    def owned_by_person(key: str) -> bool:
        return who != PERSON and new.origin.get(key) == PERSON

    for row in rows:
        key, cells = row.key, _mended(row)
        value = cells[0]
        number, sub, name = key_bits(key)
        is_mistake = sub == "MISTAKE"
        one_value = 2 if key.startswith("PARAMETER ") else 1
        if who == CODE and not is_mistake and len(cells) > one_value:
            # What code itself stored (a library entry): a bar inside a value, |x|, joined back.
            cells = cells[:one_value - 1] + [" | ".join(cells[one_value - 1:])]
        if not is_mistake and len(cells) > one_value:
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
            if sub in PART_FIELDS and sub not in BOX_FIELDS:
                # What the part asks, whether it follows an earlier one, what a right answer is told.
                pkey = f"PART {number} {sub}"
                if owned_by_person(pkey):
                    kept.append(pkey)
                    continue
                setattr(part, sub.lower(), "" if value == NONE else " | ".join(cells))
                new.origin[pkey] = who
                changed.append(pkey)
                continue
            if sub == "BOX" and name and value in (REMOVE, NONE):
                # A named box emptied is a box gone: `(none)` says it as well as `(remove)`.
                if owned_by_person(box_key(number, "BOX", name)):
                    kept.append(key)
                    continue
                _remove_box(new, part, name)
                changed.append(key)
                continue
            box = _box_for(new, part, name)
            if box is None:
                names = ", ".join(b.name for b in part.boxes)
                problems.append(f"line {row.line}: part {number} has the boxes {names}: name the box, "
                                f"`PART {number} {sub} {part.boxes[0].name} | ...`")
                continue
            if is_mistake:
                mkey = box_key(number, "MISTAKES", box.name)
                if owned_by_person(mkey):
                    kept.append(mkey)
                    continue
                touched[id(box)] = (number, box)
                if value == NONE:
                    mistakes_given.setdefault(id(box), [])
                    continue
                # An expression with bars in it (a regular expression's `a|b`): its cells run up to the score. A plan
                # code wrote for a community bank's question (2026-11-27, issue #74) couldn't be read back without it.
                if len(cells) > 2 and not _is_score(cells[1]):
                    at = next((i for i in range(2, len(cells)) if _is_score(cells[i])), 0)
                    if at:
                        cells = [" | ".join(cells[:at])] + cells[at:]
                        value = cells[0]
                if REMOVE in cells[1:]:
                    # `| (remove)` in any cell after the expression removes it (the bench, 2026-11-05: B72
                    # wrote `expr | 0 | (remove)`); a draft that replaces the list just leaves it out.
                    if mistakes == "merge":
                        removals.setdefault(id(box), []).append(value)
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
                mistakes_given.setdefault(id(box), []).append(
                    Mistake(value, _score_text(score), cells[2] if len(cells) > 2 else ""))
                continue
            pkey = box_key(number, sub, box.name)
            if owned_by_person(pkey):
                kept.append(pkey)
                continue
            setattr(box, "kind" if sub == "BOX" else sub.lower(), "" if value == NONE else " | ".join(cells))
            new.origin[pkey] = who
            changed.append(pkey)
    for ident, (number, box) in touched.items():
        part = new.part(number)
        if part is None or all(b is not box for b in part.boxes):
            continue   # removed by a later row of the same reply
        if ident not in mistakes_given and ident not in removals:
            continue
        given = mistakes_given.get(ident, [])
        if mistakes == "merge":
            gone = {_bare(e) for e in removals.get(ident, [])}
            merged = [m for m in box.mistakes if _bare(m.expression) not in gone]
            for mistake in given:
                at = next((i for i, m in enumerate(merged) if _bare(m.expression) == _bare(mistake.expression)), None)
                if at is None:
                    merged.append(mistake)
                else:
                    merged[at] = mistake
            given = merged
        box.mistakes = given
        mkey = box_key(part.number, "MISTAKES", box.name)
        new.origin[mkey] = who
        changed.append(mkey)
    if problems:
        raise ReplyError("; ".join(problems))
    return new, changed, kept


def _mended(row: Row) -> list:
    """
    A row's cells with what has one reading mended: `(remove)` on a field that isn't a part, a box or a
    mistake empties it, as `(none)` does (B76's `PARAMETER c | (remove)` was kept as the draw "(remove)");
    a value that repeats its own label (`PART 2 FOLLOWS | Uses the answer of: part 1`) loses the label.
    """
    cells = list(row.cells)
    number, sub, name = key_bits(row.key)
    if not number:
        sub = row.key
    if cells[0] == REMOVE and not number:
        cells[0] = NONE
    elif cells[0] == REMOVE and number and sub not in ("", "ASK", "MISTAKE") and not (sub == "BOX" and name):
        cells[0] = NONE
    label_text = LABELS.get(sub, "")
    if label_text and cells[0].lower().startswith(label_text.lower() + ":"):
        cells[0] = cells[0][len(label_text) + 1:].strip() or NONE
    return cells


def _box_for(form: PlanForm, part: Part, name: str) -> Optional[Box]:
    """
    The box a row is about: by its name; a part's only box, unnamed, takes the first name a row gives it
    (the part had one box, now it has several); a new name adds a box. None for a row without a name on a
    part with several boxes: which one is meant isn't said.
    """
    if not name:
        return part.boxes[0] if len(part.boxes) == 1 else None
    box = part.named(name)
    if box is not None:
        return box
    if len(part.boxes) == 1 and not part.boxes[0].name:
        first = part.boxes[0]
        for sub in BOX_FIELDS + ("MISTAKES",):
            if box_key(part.number, sub) in form.origin:
                form.origin[box_key(part.number, sub, name)] = form.origin.pop(box_key(part.number, sub))
        first.name = name
        return first
    box = Box(name)
    part.boxes.append(box)
    return box


def _remove_box(form: PlanForm, part: Part, name: str) -> None:
    """Box `name` goes, its fields' origins with it; a part left with none keeps one empty box."""
    part.boxes = [b for b in part.boxes if b.name != name]
    for sub in BOX_FIELDS + ("MISTAKES",):
        form.origin.pop(box_key(part.number, sub, name), None)
    if not part.boxes:
        part.boxes = [Box()]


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
        n = part.number
        if part.ask:
            lines.append(f"PART {n} ASK | {part.ask}")
        for box in part.boxes:
            for sub, value in (("BOX", box.kind), ("ANSWER", box.answer), ("ACCEPT", box.accept)):
                if value:
                    lines.append(f"{box_key(n, sub, box.name)} | {value}")
        for sub in ("FOLLOWS", "FEEDBACK"):
            value = getattr(part, sub.lower())
            if value:
                lines.append(f"PART {n} {sub} | {value}")
        for box in part.boxes:
            for mistake in box.mistakes:
                lines.append(f"{box_key(n, 'MISTAKE', box.name)} | {mistake.expression} | {mistake.score}"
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
        several = len(part.boxes) > 1
        for box in part.boxes:
            # Who the line is about: "part 2", or "part 2's box x" when the part has several boxes.
            who, whose = (f"part {n}'s box {box.name}", f"part {n}'s box {box.name}:") if several else (f"part {n}", f"part {n}'s")
            kind, accepts = box.kind.lower(), accept_category(box.accept)[0]
            if not box.kind:
                found.append((box_key(n, "BOX", box.name), f"{who} doesn't say what kind of box it is" if several
                              else f"part {n} has no answer box"))
            elif kind not in BOX_KINDS:
                found.append((box_key(n, "BOX", box.name), f"{whose} answer box `{box.kind}` is none of: "
                                                            f"{', '.join(BOX_KINDS)}" + _several_boxes_hint(n, box.kind)))
            if not box.accept:
                found.append((box_key(n, "ACCEPT", box.name), f"{who} doesn't say what counts as a right answer"))
            elif not accepts:
                found.append((box_key(n, "ACCEPT", box.name), f"{whose} `{box.accept}` is not on the menu of what counts "
                                                               f"as right; write it as one of them, or `other: <in words>`"))
            mistakes_key = box_key(n, "MISTAKES", box.name)
            for index, mistake in enumerate(box.mistakes, 1):
                if box.answer and _same_text(mistake.expression, box.answer):
                    found.append((mistakes_key, f"{whose} mistake {index} is written as the right answer itself"))
                if not mistake.hint and not silent and not _also_right(mistake):
                    found.append((mistakes_key, f"{whose} mistake {index} has no hint: every way to lose "
                                                f"marks gets one, unless MARKING says `Silent marks: allowed`"))
            # Decimal values and an exact comparison: a right answer rounded by the student is marked wrong (the
            # bench, 2026-11-05, B73: masses of 0.4 kg, "any equivalent form"; the question itself used a tolerance).
            if decimals and kind in ("numerical", "algebraic") and accepts in ("equivalent", "same"):
                found.append((box_key(n, "ROUNDING", box.name), f"{whose} values are decimals but its answer must equal "
                                                                 f"the right one exactly: say a tolerance or a rounding, "
                                                                 f"or that exact is meant"))
            named = _form_named(f"{part.ask} {form.get('GOAL') if len(form.parts) == 1 else ''}")
            if named and accepts == "equivalent":
                found.append((box_key(n, "FORM", box.name), f"{who} asks to {named}, but any equivalent answer counts "
                                                             f"as right, the question's own expression too: should only "
                                                             f"that form count?"))
            if kind in ("boolean", "radio", "dropdown") and names and not form.get("CASES"):
                found.append(("CASES", f"part {n}'s answer is a choice that changes with the values: say how each "
                                       f"answer comes up about equally often"))
        followed = _followed_part(part.follows)
        if part.follows and (followed is None or not 1 <= followed < n):
            found.append((f"PART {n} FOLLOWS", f"part {n} can only use the answer of an earlier part, not `{part.follows}`"))
    for parameter in form.parameters:
        if not _NAME.match(parameter.name):
            found.append((f"PARAMETER {parameter.name}", f"`{parameter.name}` is not a name a value can have"))
        if not parameter.draw.strip():
            found.append((f"PARAMETER {parameter.name}", f"`{parameter.name}` doesn't say how it is drawn"))
    # A value named as STACK forbids, or after one of Maxima's settings (`simp`), breaks the build later.
    from agents.maxima_tidy import SETTINGS
    from agents.stack_forbidden_names import FORBIDDEN_FUNCTIONS, FORBIDDEN_VARIABLES, STUDENT_READABLE
    for parameter in form.parameters:
        if parameter.name in FORBIDDEN_VARIABLES or parameter.name in FORBIDDEN_FUNCTIONS or parameter.name in SETTINGS:
            found.append((f"PARAMETER {parameter.name}", f"`{parameter.name}` is a name STACK or Maxima keeps for "
                                                         f"itself; choose another"))
        elif parameter.name in STUDENT_READABLE:
            found.append((f"PARAMETER {parameter.name}", f"students may type `{parameter.name}` in an answer and would "
                                                         f"be given its value; choose another, such as "
                                                         f"`{parameter.name}1`"))
    # The same key named twice says one thing: the first wording is kept.
    seen, unique = set(), []
    for key, what in found:
        if (key, what) not in seen:
            seen.add((key, what))
            unique.append((key, what))
    return unique


def _several_boxes_hint(number: int, kind: str) -> str:
    """How to write several boxes, when a BOX row names more than one (`algebraic, algebraic`, `3 algebraic`)."""
    words = re.findall(r"[a-z]+", kind.lower())
    if sum(word in BOX_KINDS for word in words) < 2 and not re.search(r"\d\s*(?:[x×]\s*)?[a-z]", kind.lower()):
        return ""
    return (f"; for several boxes in one part, a row for each, named: `PART {number} BOX x | algebraic`, "
            f"`PART {number} BOX y | algebraic`")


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
        order.append(f"PART {part.number} ASK")
        order += [box_key(part.number, sub, box.name) for box in part.boxes for sub in BOX_FIELDS]
        order += [f"PART {part.number} FOLLOWS", f"PART {part.number} FEEDBACK"]
        order += [box_key(part.number, "MISTAKES", box.name) for box in part.boxes]
    return [key for key in order if key != "KEYWORDS" and form.origin.get(key, "").startswith((ASSISTANT, EXAMPLE))
            and _has_value(form, key)]


def _has_value(form: PlanForm, key: str) -> bool:
    if key in QUESTION_FIELDS:
        return bool(form.get(key))
    if key.startswith("PARAMETER "):
        return form.parameter(key.split(" ", 1)[1]) is not None
    number, sub, name = key_bits(key)
    part = form.part(number)
    if part is None:
        return False
    if sub not in BOX_FIELDS + ("MISTAKES",):
        return bool(getattr(part, sub.lower(), ""))
    box = part.named(name) if name else (part.boxes[0] if len(part.boxes) == 1 else None)
    if box is None:
        return False
    return bool(box.mistakes) if sub == "MISTAKES" else bool(box.kind if sub == "BOX" else getattr(box, sub.lower()))


def label(key: str) -> str:
    """A field's name for the person: "Part 2, counts as right"."""
    if key.startswith("PARAMETER "):
        return f"the value {key.split(' ', 1)[1]}"
    number, sub, name = key_bits(key)
    if number and sub:
        where = f"part {number}" + (f", box {name}" if name else "")
        if sub == "ROUNDING":
            return f"{where}, how close counts as right"
        if sub == "FORM":
            return f"{where}, the form of the answer"
        what = "mistakes" if sub == "MISTAKES" else LABELS.get(sub, sub).lower()
        return f"{where}, {what}"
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
    def show_box(n: int, box: Box, indent: str) -> None:
        for sub, value in (("BOX", box.kind), ("ANSWER", box.answer), ("ACCEPT", box.accept)):
            if value:
                lines.append(f"{indent}- {LABELS[sub]}: {value}{mark if box_key(n, sub, box.name) in picked else ''}")
        if box.mistakes:
            star = mark if box_key(n, "MISTAKES", box.name) in picked else ""
            lines.append(f"{indent}- Mistakes with their own feedback:{star}")
            for m in box.mistakes:
                scores = "also right" if _also_right(m) else f"scores {m.score}"
                lines.append(f"{indent}  - {m.expression} ({scores})" + (f": {m.hint}" if m.hint else ""))

    for part in form.parts:
        n = part.number
        lines.append(f"- Part {n}:")
        if part.ask:
            lines.append(f"  - {LABELS['ASK']}: {part.ask}{mark if f'PART {n} ASK' in picked else ''}")
        if len(part.boxes) == 1:
            show_box(n, part.boxes[0], "  ")
        else:
            for box in part.boxes:
                lines.append(f"  - Box {box.name}:")
                show_box(n, box, "    ")
        for sub in ("FOLLOWS", "FEEDBACK"):
            value = getattr(part, sub.lower())
            if value:
                lines.append(f"  - {LABELS[sub]}: {value}{mark if f'PART {n} {sub}' in picked else ''}")
    for key in ("MARKING", "SOLUTION", "SOURCE", "LANGUAGES", "REFERENCES", "EXTRA_TESTS"):
        show(key, LABELS[key], form.get(key))
    if picked:
        lines.append(f"\n({mark.strip()} = proposed by the assistant; change anything you like.)")
    return "\n".join(lines)


# --- The description of a finished question --------------------------------------------------------
#
# Michele, 2026-11-28: a question has a working plan, and once it is approved the plan becomes its
# description, which is the final plan with something more: DESCRIPTION (what a student sees) after GOAL,
# and IMPLEMENTATION NOTES at the end, as the Planner writes it at approval (agents/planner.py's
# FINAL_DESCRIPTION_INSTRUCTIONS_TEMPLATE). The plan is a part of the description (plan_from_description()).
# For a question that came built (the open bank, the community banks) code writes it from the plan form.

DESCRIPTION_SECTIONS = ("DESCRIPTION", "IMPLEMENTATION NOTES")
_TAG = re.compile(r"^([A-Z][A-Z/ ]+?) \((?:non-negotiable|negotiable|optional)\):", re.M)
_SECTION = re.compile(r"^([A-Z][A-Z/ ]+?)(?: \([a-z-]+\))?:", re.M)
NOTHING_NOTABLE = "Nothing notable beyond the above."


def what_a_student_sees(form: PlanForm) -> str:
    """DESCRIPTION, by code: the parts, what each asks and its answer boxes, drawn values, a worked solution."""
    def boxes(part: Part) -> str:
        kinds = [b.kind or "answer" for b in part.boxes]
        if len(kinds) == 1:
            return f"one {kinds[0]} box"
        if len(set(kinds)) == 1:
            return f"{len(kinds)} {kinds[0]} boxes"
        return f"{len(kinds)} boxes ({', '.join(kinds)})"

    parts = form.parts
    if not parts:
        said = ["No answer box."]
    elif len(parts) == 1:
        ask = f": {parts[0].ask}" if parts[0].ask else ""
        said = [f"One part{ask}, with {boxes(parts[0])}."]
    else:
        said = [f"{len(parts)} parts: " + "; ".join(
            f"({p.number}) {p.ask + ', ' if p.ask else ''}{boxes(p)}" for p in parts) + "."]
    if form.parameters:
        said.append("Its values are drawn at random, so each student gets their own.")
    if form.get("SOLUTION"):
        said.append("A worked solution is shown after the attempt.")
    return " ".join(said)


def to_description_text(form: PlanForm, notes: str = "") -> str:
    """
    The description of a finished question: the plan's sections as they are now, without the negotiability
    tags (nothing is left to negotiate), the optional ones only when they say something, DESCRIPTION after
    GOAL and IMPLEMENTATION NOTES last (`notes`, or that there is nothing notable).
    """
    plan = _TAG.sub(r"\1:", to_plan_text(form))
    kept, goal_done = [], False
    for block in re.split(r"\n(?=[A-Z][A-Z/ ]+?:)", plan):
        name, _, value = block.partition(":")
        if name in ("PRT/QTEST SUGGESTIONS", "REFERENCE POINTERS", "ADDITIONAL LANGUAGES") and value.strip() == NONE:
            continue
        kept.append(block)
        if name == "GOAL" and not goal_done:
            kept.append(f"DESCRIPTION: {what_a_student_sees(form)}")
            goal_done = True
    kept.append(f"IMPLEMENTATION NOTES: {notes.strip() or NOTHING_NOTABLE}")
    keywords = ", ".join(v for v in (form.get("COURSE"), form.get("KEYWORDS")) if v)
    if keywords:   # the search words, part of the plan (2026-11-29), when the form has them
        kept.append(f"KEYWORDS: {keywords}")
    return "\n\n".join(kept)


def plan_from_description(text: str) -> str:
    """A description's plan: the description without its DESCRIPTION and IMPLEMENTATION NOTES sections."""
    marks = list(_SECTION.finditer(text or ""))
    if not marks:
        return (text or "").strip()
    pieces = [text[:marks[0].start()]]
    for mark, after in zip(marks, marks[1:] + [None]):
        if mark.group(1).strip() not in DESCRIPTION_SECTIONS:
            pieces.append(text[mark.start():after.start() if after else len(text)])
    return "".join(pieces).strip()


def to_plan_text(form: PlanForm) -> str:
    """
    Today's plan (definitions/agents/planner/1_job.md's sections), written by code from the form, so the
    builds after the Planner, ours and Small steps, read a plan exactly as they always have.
    """
    def or_none(text: str) -> str:
        return text if text.strip() else NONE

    def boxes(p: Part) -> str:
        return f" (answer boxes: {', '.join(b.name for b in p.boxes)})" if len(p.boxes) > 1 else ""

    parts = form.parts
    if len(parts) <= 1:
        structure = "Single part" + (f": {parts[0].ask}" if parts and parts[0].ask else "") + (boxes(parts[0]) if parts else "")
    else:
        lines = ["Numbered parts:"]
        for p in parts:
            follows = f" (may use the answer of {p.follows}: follow-through)" if p.follows else ""
            lines.append(f"({p.number}) {p.ask}{boxes(p)}{follows}")
        structure = "\n".join(lines)
    randomization = [f"- {p.name}: {p.draw}" + (f" ({p.why})" if p.why else "") for p in form.parameters]
    if form.get("CASES"):
        randomization.append(f"- Cases: {form.get('CASES')}")
    tests, feedback = [], []
    for p in parts:
        head = f"Part {p.number}: " if len(parts) > 1 else ""
        several = len(p.boxes) > 1
        for b in p.boxes:
            where = (f"Part {p.number}, box {b.name}: " if len(parts) > 1 else f"Box {b.name}: ") if several else head
            answer = f"; right answer {b.answer}" if b.answer else ""
            tests.append(f"{where}{b.kind} answer box; counts as right: {b.accept}{answer}")
        lines = []
        if p.feedback:
            lines.append(f"right: {p.feedback}")
        for b in p.boxes:
            box = f"box {b.name}: " if several else ""
            for m in b.mistakes:
                if _also_right(m):
                    lines.append(f"{box}also right (full marks): `{m.expression}`" + (f", told: {m.hint}" if m.hint else ""))
                    continue
                lines.append(f"{box}mistake `{m.expression}`, scores {m.score}" + (f", hint: {m.hint}" if m.hint else ""))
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
