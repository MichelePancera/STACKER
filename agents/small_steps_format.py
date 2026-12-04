"""
The small-steps build's formats and the checks made in code (2026-11-02;
docs/small_steps_pipeline.md). Pure functions, no model and no engine:
what each agent's reply must look like, read back into values, and the
parts of the question code writes itself (the note, the inputs, the PRTs
from one shape, the test cases), as the fields agents/author_fields.py reads.

The agents' replies are sections, each a `LABEL:` line at column 0 with its
content after it (on the same line or the next ones). A reply that doesn't
read is a ReplyError naming what is wrong, sent back to the agent once.

THE ONE RULE THAT SPLITS THE WORK: the text author shows variables, it never
computes. Every `{@...@}`, `{#...#}` and `[[if test="..."]]` in what it
writes holds one name the Maxima author defined (castext_problems), so all
the mathematics is in Maxima, which the engine checks, and has one owner.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

from agents.answer_tests import ANSWER_TEST_TABLE, answer_test_problem
from agents.maxima_tidy import tidy as tidy_maxima
from agents.numcheck_block import with_numcheck

_IDENT = r"[A-Za-z][A-Za-z0-9_]*"
_IDENT_RE = re.compile(rf"^{_IDENT}$")
_INPUT_RE = re.compile(r"^ans\d+$")
_FENCE = re.compile(r"^\s*```[\w-]*\s*$")
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_ASSIGNED = re.compile(rf"(?:^|;)\s*({_IDENT})\s*:(?!=)", re.M)
_FUNCTION = re.compile(rf"(?:^|;)\s*({_IDENT})\s*\([^()]*\)\s*:=", re.M)
_CAS_INJECTION = re.compile(r"\{([@#])(.*?)\1\}", re.S)
_BLOCK = re.compile(r"\[\[\s*(/?)([A-Za-z]+)([^\]]*)\]\]")
_TEST_ATTR = re.compile(r"""test\s*=\s*(["'])(.*?)\1""")
_RANDOM_CALL = re.compile(r"\brand(?:_with_prohib|_with_step|_selector|_selection|om_permutation)?\s*\(")
# Tests whose mistake nodes compare with the same test: a number's tolerance or figures apply to
# the mistaken value too. Any other test (a form, an antiderivative) compares mistakes by value.
_NUMERICAL_TESTS = {"NumRelative", "NumAbsolute", "NumSigFigs", "NumDecPlaces", "NumDecPlacesWrong"}
# Numbers the student types: these words are never a number (AUTHORING_RULES.md 1.6).
_NOT_NUMBERS = "inf,minf,infinity,und,ind"
# `reveal` shows a part once the student picks an option (STACK's Dynamic blocks; B6, 2026-11-04,
# rendered on the local 4.13): the one block a question text has that follows the student's answer.
_ALLOWED_BLOCKS = {"input", "validation", "feedback", "if", "elif", "else", "comment", "reveal"}
_REVEAL_ATTR = re.compile(r"""(input|value)\s*=\s*(["'])(.*?)\2""")


class ReplyError(ValueError):
    """A reply that doesn't read as its format; the message, for the agent, says what is wrong."""


class StudentAnswerUsed(ReplyError):
    """Question variables that read a student's answer; `names` are the variables defined from it."""

    def __init__(self, message: str, names: list):
        super().__init__(message)
        self.names = names


# Choice boxes: the model answer is the list of options `[[value, true|false, "display"], ...]`; what a
# student enters is a value (radio, dropdown) or a list of values (checkbox), STACK's mcq_correct.
CHOICE_TYPES = ("radio", "dropdown", "checkbox")


@dataclass
class Answer:
    name: str      # ans1
    type: str      # algebraic, numerical, matrix
    tans: str      # ta1
    meaning: str   # "the derivative of f", in a few words


@dataclass
class Mistake:
    name: str      # m1_1
    input: str     # ans1
    score: str     # "0", "0.5": below 1
    meaning: str   # "forgot the power rule"


@dataclass
class Core:
    """The Maxima author's core: the question variables and what the answers and mistakes are."""
    variables: str
    answers: list = field(default_factory=list)
    mistakes: list = field(default_factory=list)
    deviations: str = ""
    meanings: dict = field(default_factory=dict)  # variable -> what it is, from `name | expression | what it is`
    floats_ok: set = field(default_factory=set)    # answer boxes code let take decimals (their model answer is one)
    allow_words: dict = field(default_factory=dict)  # answer box -> words STACK forbids that its answers use (lam)
    form_mistakes: set = field(default_factory=set)  # mistakes equal to the model answer in value on every draw
    # With the variants designer on: its line's number -> the Maxima that checks it on one draw (CHECKS).
    checks: dict = field(default_factory=dict)
    # With the variant_lists tool: the variants as a list (agents/variant_rows.py's VariantRows), given to the
    # Maxima author; the list goes before the variables only when the fields are written.
    rows: Optional[object] = None

    def mistakes_of(self, name: str) -> list:
        return [m for m in self.mistakes if m.input == name]


@dataclass
class VariantLine:
    """One line of the variants designer's: a condition every variant meets, or an outcome that varies."""
    number: int
    kind: str      # "always" or "varies"
    text: str      # the condition, or the outcome
    why: str = ""  # an ALWAYS line's reason; a VARIES line's values and how often each


def parse_variants(text: str) -> list:
    """The variants designer's reply: its lines, numbered across both sections (ALWAYS first, then VARIES)."""
    found = sections(text, {"ALWAYS", "VARIES"})
    if "ALWAYS" not in found or "VARIES" not in found:
        raise ReplyError("Reply with the two sections `ALWAYS:` and `VARIES:`, one line each per condition "
                         "or outcome (`(none)` under VARIES if nothing varies).")
    lines = []
    for kind, label in (("always", "ALWAYS"), ("varies", "VARIES")):
        for row in _rows(found[label]):
            lines.append(VariantLine(len(lines) + 1, kind, row[0], " | ".join(row[1:])))
    if not any(line.kind == "always" for line in lines):
        raise ReplyError("ALWAYS has no line: write at least the conditions that keep every variant a fair "
                         "exercise of the plan's method.")
    return lines


def variant_lines_block(lines: list) -> str:
    """The designer's lines as the Maxima author reads them, numbered, and as the designer reads its own back."""
    always = [f"{line.number}. {line.text}" + (f" ({line.why})" if line.why else "") for line in lines if line.kind == "always"]
    varies = [f"{line.number}. {line.text}" + (f": {line.why}" if line.why else "") for line in lines if line.kind == "varies"]
    return ("ALWAYS (true on every draw):\n" + "\n".join(always)
            + "\nVARIES (the outcome's value changes):\n" + ("\n".join(varies) or "(none)"))


def parse_checks(block: str, lines: list) -> dict:
    """The core's CHECKS section: number -> Maxima, one for each of the designer's lines, or a ReplyError."""
    numbers = {line.number for line in lines}
    checks = {}
    for row in _rows(block):
        number = re.sub(r"\D", "", row[0])
        if len(row) < 2 or not number or not row[1]:
            raise ReplyError(f"A CHECKS line has the form `number | Maxima on the question variables`, not `{' | '.join(row)}`.")
        if int(number) in numbers:   # a number the lines no longer have (they changed) is left out
            checks[int(number)] = " | ".join(row[1:]).strip().rstrip(";")
    missing = sorted(numbers - set(checks))
    if missing:
        raise ReplyError(f"CHECKS has no line for {', '.join(map(str, missing))}: one line per numbered line of THE "
                         "VARIANTS, `number | Maxima on the question variables`.")
    return checks


@dataclass
class Grading:
    """How one input is graded: STACK's answer test, or a flag `ok` computed in the feedback variables."""
    input: str
    test: str                   # "AlgEquiv", "NumRelative", ... or "flag"
    options: str = ""           # TESTOPTIONS
    feedback_variables: str = ""
    follow: str = ""            # the flag that holds when the answer follows from the student's earlier one
    also_right: list = field(default_factory=list)  # other correct answers, as recipes in the question's variables
    forbid: list = field(default_factory=list)      # CAS functions the student may not type

    def mistake_flag(self, mistake: str) -> str:
        """The flag the feedback variables define for a mistake (`is_m1_1`), or ''."""
        name = f"is_{mistake}"
        return name if name in defined_names(self.feedback_variables) else ""


@dataclass
class Need:
    name: str
    what: str


@dataclass
class Diagnosis:
    owner: str   # "maxima" or "writer"
    step: str    # "core", "grading ans1", "text", "feedback ans1", "solution"
    fix: str


# --- Reading replies -----------------------------------------------------------------------------

def _without_fences(text: str) -> str:
    return "\n".join(line for line in (text or "").splitlines() if not _FENCE.match(line))


def sections(text: str, labels: set) -> dict:
    """
    The reply's sections: label -> its content (the rest of the label's line and the lines after
    it, up to the next label). A label is one of `labels` at the start of a line, with its colon;
    `FEEDBACK wrong:` is the label "FEEDBACK wrong". Text before the first label is under "".
    A label given twice keeps both contents, one after the other.
    """
    alternatives = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    pattern = re.compile(rf"^({alternatives})(?: ([A-Za-z0-9_]+))?[ \t]*:[ \t]*(.*)$")
    # The same label as a markdown heading, which small models often write ("## ANSWERS").
    heading = re.compile(rf"^#{{1,6}}[ \t]*({alternatives})(?: ([A-Za-z0-9_]+))?[ \t]*:?[ \t]*(.*)$")
    found, current, lines = {}, "", []

    def close() -> None:
        content = "\n".join(lines).strip()
        found[current] = f"{found[current]}\n{content}".strip() if current in found else content

    for line in _without_fences(text).splitlines():
        match = pattern.match(_label_candidate(line))
        if match:
            # What follows the label on its line, as written: the markup is gone only from the label
            # (`**` is Maxima's power too).
            rest = re.sub(r"^\*{1,2}\s*", "", line.split(":", 1)[1].lstrip()) if ":" in line else match.group(3)
        else:
            match = heading.match(line.strip().replace("**", ""))
            rest = match.group(3) if match else ""
        if match:
            close()
            current = match.group(1) + (f" {match.group(2)}" if match.group(2) else "")
            lines = [rest] if rest.strip() else []
        else:
            lines.append(line)
    close()
    return found


def _label_candidate(line: str) -> str:
    """
    A line as a label would read without the markup models add around it: `**ANSWERS:**`,
    `FEEDBACK `wrong`:`, `FEEDBACK (wrong):`, indentation. Used only to recognise a label: a
    line that isn't one is kept exactly as written.
    """
    candidate = line.strip().replace("**", "")
    return re.sub(r"^([A-Z][A-Z -]*?) [`'\"(\[]([A-Za-z0-9_]+)[`'\")\]]\s*:", r"\1 \2:", candidate)


def _recipe(line: str) -> str:
    """One recipe as a model writes it: the code in its first backticks, else the line without a trailing ` — comment`."""
    quoted = re.search(r"`([^`]+)`", line)
    if quoted:
        return quoted.group(1).strip()
    return re.split(r"\s+(?:—|--|#)\s+", line.strip().lstrip("-*•").strip(), maxsplit=1)[0].strip()


def _rows(block: str) -> list:
    """The `a | b | c` rows of a section, each cell stripped; blank lines, bullets and "(none)" skipped."""
    rows = []
    for line in (block or "").splitlines():
        line = line.strip().lstrip("-*•").strip().strip("`")
        if not line or line.lower() in ("(none)", "none"):
            continue
        rows.append([cell.strip().strip("`") for cell in line.split("|")])
    return rows


def defined_names(maxima: str) -> set:
    """The names a block of Maxima assigns (`a: ...`) or defines as functions (`f(x) := ...`)."""
    code = _COMMENT.sub(" ", maxima or "")
    return set(_ASSIGNED.findall(code)) | set(_FUNCTION.findall(code))


def parse_needs(block: str) -> list:
    """`name | what it is` rows: variables the text author asks the Maxima author for."""
    needs = []
    for row in _rows(block):
        # `a, b | what they are`: several names on one line, as small models write them (bench, 2026-11-02).
        names = [part.strip() for part in row[0].split(",")]
        for name in names:
            if not _IDENT_RE.match(name):
                raise ReplyError(f"In NEED, `{name}` isn't a variable name: write `name | what it is`.")
            needs.append(Need(name, row[1] if len(row) > 1 else ""))
    return needs


# An expression where a NEED's name goes: Maxima characters, an operator or a bracket, no two words in a row.
_EXPRESSION_RE = re.compile(r"^[A-Za-z0-9_%+\-*/^().,\[\] ]*[+\-*/^(][A-Za-z0-9_%+\-*/^().,\[\] ]*$")


def _expressions_named(found: dict) -> dict:
    """
    The sections of a writer reply with each NEED for an expression (`k*x^2 | the term`), not a name, given
    one by code: `shown_e1 | k*x^2, the term`, and `{@k*x^2@}` in the reply's text becomes `{@shown_e1@}`
    (Haiku, 2026-11-03, B3 and B7: "isn't a variable name" three replies running, in two builds of ten).
    """
    rows, count = [], 0
    for line in (found.get("NEED") or "").splitlines():
        cells = _cells(line.strip().lstrip("-*•").strip())
        head = cells[0].strip().strip("`")
        names = [part.strip() for part in head.split(",")]
        if (head and not all(_IDENT_RE.match(name) for name in names) and _EXPRESSION_RE.match(head)
                and not re.search(r"[A-Za-z0-9_]\s+[A-Za-z0-9_]", head)):
            count += 1
            new = f"shown_e{count}"
            what = " | ".join(cell for cell in cells[1:] if cell)
            rows.append(f"{new} | {head}" + (f", {what}" if what else ""))
            spaced = r"\s*".join(re.escape(ch) for ch in head.replace(" ", ""))
            for label in found:
                if label != "NEED":
                    found[label] = re.sub(r"\{@\s*" + spaced + r"\s*@\}", "{@" + new + "@}", found[label])
        else:
            rows.append(line)
    if count:
        found["NEED"] = "\n".join(rows)
    return found


# A variable row's first cell: a name, or a function's head `f(x)`, maybe bulleted or in backticks.
# A Maxima statement with a meaning after a `|` (`a: rand(5)+1 | the coefficient`, as Haiku writes it) reads too.
_STATEMENT_HEAD = re.compile(rf"^\s*({_IDENT})\s*:(?!=)")
_ROW_HEAD = re.compile(rf"^\s*[-*•]?\s*`?({_IDENT}(?:\([^()|]*\))?)`?\s*\|")


def _cells(line: str) -> list:
    """A row's cells, split at the `|` outside strings (a string may hold one)."""
    cells, current, in_string = [], [], False
    for i, ch in enumerate(line):
        if ch == '"' and (i == 0 or line[i - 1] != "\\"):
            in_string = not in_string
        if ch == "|" and not in_string:
            cells.append("".join(current))
            current = []
        else:
            current.append(ch)
    return [cell.strip() for cell in cells + ["".join(current)]]


def variable_rows(block: str) -> tuple:
    """
    (Maxima, meanings) from the variables as the Maxima author writes them (2026-11-02): one line
    each, `name | Maxima expression | what it is`, so an explanation has its own place and never
    lands in the code. Code writes `name: expression;` (`f(x) := expression;` for a function), one
    line per line, so a problem's line number is the author's. A line that isn't a row is kept
    as written: a model may still write Maxima statements.
    """
    # Maxima has no `|` outside a string, so the expression is one cell, and whatever follows it is the
    # meaning, `|` and all (`the ratio |b|/|a|`, bench 2026-11-02).
    lines, meanings = [], {}
    for line in (block or "").splitlines():
        head = _ROW_HEAD.match(line)
        statement = _STATEMENT_HEAD.match(line)
        if not head and len(_cells(line)) >= 2 and _cells(line)[0].strip():
            # `name: expression | what`, or a statement with no name written as a row: a draw loop,
            # `for t:1 thru 500 while not ok do (...) |` (GLM-5.3 Flash, held-out measure 3, 2026-11-03:
            # the `|` was kept, became `|;`, and the engine refused it in 4 matrix cores of 10).
            cells = _cells(line)
            lines.append(cells[0].rstrip().rstrip(";") + ";")
            meaning = " | ".join(cell for cell in cells[1:] if cell)
            if meaning and statement:
                meanings[statement.group(1)] = meaning
            continue
        if not head:
            lines.append(line)
            continue
        cells = _cells(line)
        name = head.group(1)
        expression = cells[1].strip().strip("`").rstrip(";").strip()
        if not expression:
            raise ReplyError(f"`{name}` has no expression: write `{name} | Maxima expression | what it is`.")
        lines.append(f"{name} := {expression};" if "(" in name else f"{name}: {expression};")
        meaning = " | ".join(cell for cell in cells[2:] if cell)
        if meaning:
            meanings[name.split("(")[0]] = meaning
    return "\n".join(lines), meanings


def with_meanings(variables: str, meanings: dict) -> str:
    """The variables as an agent reads them: each defined name followed by what it is, as a comment."""
    shown = []
    for line in variables.splitlines():
        head = re.match(rf"^\s*({_IDENT})\s*[:(]", line)
        meaning = meanings.get(head.group(1)) if head else ""
        shown.append(f"{line} /* {meaning} */" if meaning and "/*" not in line else line)
    return "\n".join(shown)


def _fixed_keys(variables: str, tans: str, defined: set) -> None:
    """
    A choice box's option values are fixed keys: a value that is a drawn variable makes STACK's tests
    compare it with another variant's options ("STACK received 4 but this is not listed by the teacher
    as an option", tried on the local STACK, 2026-11-02); fixed keys pass. Sent back free.
    """
    definition = re.search(rf"^\s*{re.escape(tans)}\s*:(?!=)(.*)$", variables, re.M)
    values = re.findall(r"\[\s*([^\[\],]+?)\s*,\s*(?:true|false)\b", definition.group(1)) if definition else []
    drawn = sorted({value for value in values if value in defined})
    if drawn:
        raise ReplyError(f"{tans}'s option values are fixed keys (1, 2, 3), not drawn variables ({', '.join(drawn)}): "
                         "put what varies in the option's display, e.g. `[1, true, string(a)]`.")


def _no_student_answer(code: str, where: str) -> None:
    """
    Question variables are drawn before any student answers: `ans2` there fails STACK's render (bench,
    2026-11-02, B74: "part: argument must be a non-atomic expression; found ans2"). Sent back free.
    A name made on it, `ans1value`, is no variable either: it stays a bare symbol, so
    `is(ans1value=2)` is false on every variant (B6, 2026-11-04: the boxes it showed never appeared).
    """
    bare = re.sub(r'"(?:\\.|[^"\\])*"', '""', _COMMENT.sub(" ", code))
    defined = defined_names(code)
    used = [m.group(0) for m in re.finditer(r"\bans\d+\w*", bare) if m.group(0) not in defined]
    if used:
        names = [m.group(1) for statement in bare.split(";")
                 for m in [re.match(rf"\s*({_IDENT})\s*:(?!=)(.*)", statement, re.S)]
                 if m and re.search(r"\bans\d+\w*", m.group(2))]
        raise StudentAnswerUsed(f"{where} uses `{used[0]}`, a student's answer: it doesn't exist when the variables "
                                "are drawn. Read the answers in the grading (FOLLOW, FEEDBACKVARIABLES), never here.",
                                names)


def _tidied(code: str, where: str, fixes: Optional[list]) -> str:
    """
    The Maxima mended by the tidy_maxima code tool (agents/maxima_tidy.py); what it can't mend goes
    back to the agent, free, statement by statement. What it mended goes in `fixes`, for the review.
    """
    result = tidy_maxima(code, where)
    if result.problems:
        raise ReplyError("Not Maxima yet:\n" + "\n".join(result.problems))
    if fixes is not None:
        fixes.extend(result.fixes)
    return result.code


# The name the grading's own flag takes (`CHECK: flag` defines `ok`), which FEEDBACKVARIABLES can't redefine
# when it is a question variable (held-out measures 2-3, 2026-11-03, B76: a draw loop's `ok`, three grading
# replies refused).
_GRADING_NAMES = ("ok",)


def _grading_names_freed(variables: str, meanings: dict, fixes: Optional[list]) -> tuple:
    """(variables, meanings) with a question variable named as the grading's flag renamed `<name>_draw`, outside strings and comments."""
    from agents.maxima_tidy import _segments
    for name in _GRADING_NAMES:
        if name not in defined_names(variables):
            continue
        new = f"{name}_draw"
        segments, _problems = _segments(variables)
        variables = "".join(re.sub(rf"(?<![\w%]){name}(?!\w)", new, text) if kind == "code" else text
                            for kind, text, _line in segments)
        if name in meanings:
            meanings[new] = meanings.pop(name)
        if fixes is not None:
            fixes.append(f"QUESTIONVARIABLES: `{name}`, the name the grading's flag takes, became `{new}`")
    return variables, meanings


def parse_core(text: str, input_types: list, tidy: bool = False, fixes: Optional[list] = None,
               variant_lines: Optional[list] = None) -> Optional[Core]:
    """
    The Maxima author's core reply; None when it says the plan needs what this pipeline can't build.
    With `tidy` (the pipeline turns the tidy_maxima tool on), QUESTIONVARIABLES is mended first. With
    `variant_lines` (the variants designer's), its CHECKS section has a line for each.
    """
    if re.search(r"^\s*UNSUPPORTED\s*:", text or "", re.M):
        return None
    found = sections(text, {"QUESTIONVARIABLES", "ANSWERS", "MISTAKES", "DEVIATIONS", "CHECKS"})
    variables = found.get("QUESTIONVARIABLES", "")
    if not variables:
        raise ReplyError("There is no QUESTIONVARIABLES section: start the reply with `QUESTIONVARIABLES:`.")
    variables, meanings = variable_rows(variables)
    if tidy:
        variables = _tidied(variables, "QUESTIONVARIABLES", fixes)
        _no_student_answer(variables, "QUESTIONVARIABLES")
        variables, meanings = _grading_names_freed(variables, meanings, fixes)
    if "ANSWERS" not in found:
        raise ReplyError("There is no ANSWERS section: one line per answer box, `ans1 | type | ta1 | what it is`.")
    defined = defined_names(variables)
    answers = []
    for row in _rows(found["ANSWERS"]):
        if len(row) < 3:
            raise ReplyError(f"An ANSWERS line has the form `ans1 | type | ta1 | what it is`, not `{' | '.join(row)}`.")
        name, kind, tans = row[0], row[1].lower(), row[2]
        if not _INPUT_RE.match(name):
            raise ReplyError(f"Answer boxes are named ans1, ans2, ...: not `{name}`.")
        if kind not in input_types:
            raise ReplyError(f"{name}'s type is one of {', '.join(input_types)}, not `{kind}` "
                             "(if the plan needs another kind of answer box, reply only `UNSUPPORTED: <what>`).")
        if tans not in defined and tidy and not _IDENT_RE.match(tans) and _INPUT_RE.match(name):
            # The model answer written as its expression (`a*r^(n-1)`): it becomes ta1, one reading
            # (GLM-5.3 Flash, 2026-11-03, B28: three replies refused, then the round).
            new = "ta" + name[3:]
            if new not in defined:
                variables += f"\n{_tidied(f'{new}: {tans};', 'ANSWERS', fixes)}"
                defined = defined_names(variables)
                if fixes is not None:
                    fixes.append(f"ANSWERS: {name}'s model answer `{tans}` became the variable {new}")
                tans = new
        if tans not in defined:
            raise ReplyError(f"{name}'s model answer `{tans}` isn't defined in QUESTIONVARIABLES.")
        if any(a.name == name for a in answers):
            raise ReplyError(f"{name} is in ANSWERS twice.")
        answers.append(Answer(name, kind, tans, row[3] if len(row) > 3 else ""))
        if tidy and kind in CHOICE_TYPES:
            _fixed_keys(variables, tans, defined)
    if not answers:
        raise ReplyError("ANSWERS lists no answer box.")
    mistakes = []
    for row in _rows(found.get("MISTAKES", "")):
        if len(row) < 3:
            raise ReplyError(f"A MISTAKES line has the form `m1_1 | ans1 | score | what the student did`, not `{' | '.join(row)}`.")
        name, of, score = row[0], row[1], row[2]
        named = re.match(r"^m(\d+)_\d+$", name)
        if (tidy and name not in defined and named and not any(a.name == of for a in answers)
                and f"ans{named.group(1)}" in {a.name for a in answers}):
            # `m1_1 | <its value> | score | what`: the value where the answer's name goes, which the name
            # m1_1 already says is ans1 (Grok 4.20, 2026-11-02: 135 re-asks; GLM-5.3 Flash too).
            variables += f"\n{_tidied(f'{name}: {of};', 'MISTAKES', fixes)}"
            defined = defined_names(variables)
            if fixes is not None:
                fixes.append(f"MISTAKES: {name}'s value `{of}` became its definition, on ans{named.group(1)}")
            of = f"ans{named.group(1)}"
        if name not in defined:
            raise ReplyError(f"The mistake `{name}` isn't defined in QUESTIONVARIABLES.")
        if not any(a.name == of for a in answers):
            raise ReplyError(f"The mistake `{name}` is on `{of}`, which isn't in ANSWERS.")
        try:
            value = float(score)
        except ValueError:
            raise ReplyError(f"The mistake `{name}`'s score is a number below 1, not `{score}`.") from None
        if not 0 <= value < 1:
            raise ReplyError(f"The mistake `{name}`'s score is from 0 to below 1, not {score}.")
        mistakes.append(Mistake(name, of, score, row[3] if len(row) > 3 else ""))
    checks = parse_checks(found.get("CHECKS", ""), variant_lines) if variant_lines else {}
    return Core(variables=variables.strip(), answers=answers, mistakes=mistakes,
                deviations=found.get("DEVIATIONS", "").strip(), meanings=meanings, checks=checks)


def parse_additions(text: str, existing: str, tidy: bool = False, fixes: Optional[list] = None) -> str:
    """The Maxima author's ADD section: new variables only (rows, as in the core), never a name already defined."""
    found = sections(text, {"ADD", "DEVIATIONS"})  # a DEVIATIONS line in an addition is the model's aside: not code
    added = found.get("ADD", "")
    if not added and re.search(r"(?m)^\s*[A-Za-z%_]\w*\s*(?:\||:(?!=))", found.get("", "")):
        # Definitions with no `ADD:` line before them: they are the addition (GLM-5.3 Flash, 2026-11-03, B12:
        # "There is no ADD section" three replies running, twice).
        added = found[""]
    if not added:
        raise ReplyError("There is no ADD section: reply `ADD:` and the new variables, one per line.")
    added, _meanings = variable_rows(added)
    if tidy:
        added = _tidied(added, "ADD", fixes)
        _no_student_answer(added, "ADD")
    clash = sorted(defined_names(added) & defined_names(existing))
    if clash:
        raise ReplyError(f"ADD may only add: {', '.join(clash)} is already defined. Give the new variable another name.")
    return added.strip()


def parse_text(text: str) -> tuple:
    """The text author's question text, and the variables it asks for."""
    found = _expressions_named(sections(text, {"QUESTIONTEXT", "NEED"}))
    question_text = found.get("QUESTIONTEXT", "")
    if not question_text:
        raise ReplyError("There is no QUESTIONTEXT section: start the reply with `QUESTIONTEXT:`.")
    return without_notes(question_text).strip(), parse_needs(found.get("NEED", ""))


_LAST_TAG = re.compile(r".*\[\[(?:input|validation|feedback):[^\]]*\]\][^\n]*", re.S)
_MARKED_UP = re.compile(r"<|\{@|\{#|\[\[|\\\(|\\\[|\$")


def without_notes(question_text: str) -> str:
    """
    The question text without the plain lines after its last answer tag: the author's notes to us
    ("OK: each variant reads well", "The text itself is consistent"), which a student would read
    (GLM-5.3 Flash, 2026-11-03, B7 and B14). The question is HTML; a line there with no markup is a note.
    """
    end = _LAST_TAG.match(question_text or "")
    if not end:
        return question_text
    rest = [line for line in question_text[end.end():].splitlines() if not line.strip() or _MARKED_UP.search(line)]
    return question_text[:end.end()] + ("\n" + "\n".join(rest).strip() if "".join(rest).strip() else "")


# A reading's fix line names whose it is (bench, 2026-11-02: degenerate draws sent to the text author,
# who can't change them, cost whole builds): `values:` the Maxima author's, `text:` (or none) the text's.
_VALUES_FIX = re.compile(r"^\W*values?\W*:\s*", re.I)
_TEXT_FIX = re.compile(r"^\W*text\W*:\s*", re.I)


def parse_reading(text: str) -> tuple:
    """
    (reads well, what the text author fixes, variables needed, what the Maxima author fixes) from the
    text author's reading of the variants.
    """
    found = sections(text, {"OK", "FIX", "NEED"})
    if "OK" in found and "FIX" not in found:
        return True, [], [], []
    if "FIX" not in found:
        if re.search(r"(?<![A-Za-z])OK(?![A-Za-z])", (text or "").replace("**", "")):
            return True, [], [], []
        raise ReplyError("Reply `OK:` if every variant reads well, or `FIX:` with one line per problem.")
    text_fixes, value_fixes = [], []
    for line in found["FIX"].splitlines():
        line = line.strip().lstrip("-*•").strip()
        if not line:
            continue
        if _VALUES_FIX.match(line):
            value_fixes.append(_VALUES_FIX.sub("", line))
        else:
            text_fixes.append(_TEXT_FIX.sub("", line))
    return False, text_fixes, parse_needs(found.get("NEED", "")), value_fixes


# `PartFrac, x`, `PartFrac(x)`, `AlgEquiv.`: one answer test and its options, as small models write them.
_LOOSE_CHECK = re.compile(r"^([A-Za-z]+)\s*(?:[,;:]\s*(.*)|\((.*)\)\s*\.?|\.)$")


def parse_grading(text: str, answer: Answer, other_inputs: list, tidy: bool = False,
                  fixes: Optional[list] = None) -> Grading:
    """
    The Maxima author's grading of one input. With `tidy` (the tidy_maxima tool), a loose CHECK line
    is read as the test it names, a test's missing options and any Maxima that isn't are asked
    again, free, instead of failing when the question is assembled.
    """
    found = sections(text, {"CHECK", "FEEDBACKVARIABLES", "FOLLOW", "FOLLOW-THROUGH", "ALSO RIGHT", "FORBID"})
    check = found.get("CHECK", "").strip().split("\n", 1)[0].strip().strip("`")
    if not check:
        raise ReplyError("There is no CHECK line: `CHECK: <answer test> [options]`, or `CHECK: flag` with FEEDBACKVARIABLES.")
    parts = check.split(None, 1)
    test, options = parts[0], (parts[1].strip() if len(parts) > 1 else "")
    if tidy:
        test, options = _tidy_check(check, test, options, fixes)
    variables = found.get("FEEDBACKVARIABLES", "").strip()
    if tidy and variables:
        variables = _tidied(variables, "FEEDBACKVARIABLES", fixes)
    defined = defined_names(variables)
    if test.lower() == "flag":
        test = "flag"
        if "ok" not in defined:
            raise ReplyError("CHECK: flag needs FEEDBACKVARIABLES defining `ok`, true exactly when the answer is right.")
    elif not re.match(r"^[A-Z][A-Za-z]+$", test):
        raise ReplyError(f"CHECK names one STACK answer test (AlgEquiv, NumRelative, FacForm, ...) or `flag`, not `{test}`.")
    elif tidy and answer_test_problem(test, options):
        raise ReplyError(f"CHECK: {answer_test_problem(test, options)}")
    follow = (found.get("FOLLOW") or found.get("FOLLOW-THROUGH") or "").strip()
    if follow.strip("()`. ").lower() in ("none", "no", "n/a", "-") or re.match(r"[\s(`*]*(?:none|n/a)\b", follow, re.I):
        # `FOLLOW: (none)`: no follow-through, as small models say it (bench, 2026-11-02), also with a reason
        # after it (`none — the plan grades the inputs independently`, GLM-5.3 Flash, 2026-11-03, B15).
        follow = ""
    if follow:
        if follow not in defined:
            raise ReplyError(f"FOLLOW names a flag defined in FEEDBACKVARIABLES; `{follow}` isn't.")
        if not other_inputs:
            raise ReplyError("FOLLOW is for a later answer judged from an earlier one; this question has no earlier answer.")
    also = [_recipe(line) for line in found.get("ALSO RIGHT", "").splitlines()]
    also = [a for a in also if a and a.lower() not in ("(none)", "none", "(none).")]
    # The names only: a model adds why ("diff (they differentiate by hand)").
    forbid_text = re.split(r"\s*[(—#]|\s--\s", found.get("FORBID", "").split("\n", 1)[0].replace("`", ""))[0]
    forbid = [w for w in re.split(r"[,\s]+", forbid_text)
              if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", w) and w.lower() != "none"]
    return Grading(input=answer.name, test=test, options=options, feedback_variables=variables,
                   follow=follow, also_right=also, forbid=forbid)


def _options_only(options: str) -> str:
    """
    The options alone, as Haiku writes them on the CHECK line (bench, 2026-11-02): `TESTOPTIONS: x`
    is `x`, and another field's label ends them (`x, TANS: ta2` is `x`: code writes the TANS).
    """
    label = re.search(r"\bTESTOPTIONS\s*:\s*", options)
    if label:
        options = options[label.end():]
    other = re.search(r",?\s*\b[A-Z][A-Z_]+\s*:", options)
    return (options[:other.start()] if other else options).strip()


def _tidy_check(check: str, test: str, options: str, fixes: Optional[list]) -> tuple:
    """(test, options) from a loose CHECK line, the test's name as STACK spells it; options tidied as Maxima."""
    loose = _LOOSE_CHECK.match(check)
    if loose:
        test, options = loose.group(1), (loose.group(2) or loose.group(3) or "").strip()
    options = _options_only(options)
    spelled = {name.lower(): name for name in ANSWER_TEST_TABLE}.get(test.lower())
    if spelled and spelled != test or check != f"{test} {options}".strip():
        test = spelled or test
        if fixes is not None:
            fixes.append(f"CHECK: `{check}` read as the test {test}" + (f" with options `{options}`" if options else ""))
    if options and test.lower() != "flag":
        options = _tidied(options, "the test's options", fixes)
    return test, options


def feedback_slots(answer: Answer, mistakes: list, grading: Grading) -> dict:
    """slot -> when it shows, for the text author: each mistake, follow-through, and wrong otherwise."""
    slots = {}
    if grading.follow:
        slots["follow"] = ("the answer is wrong against the model answer but right from the student's own "
                           "earlier answer: it scores 1; say the error was counted earlier")
    for mistake in mistakes:
        slots[mistake.name] = f"the student {mistake.meaning or 'made this mistake'} (scores {mistake.score})"
    slots["wrong"] = "the answer is wrong in any other way (scores 0): a hint at the method, never the answer"
    return slots


def parse_feedback(text: str, slots: dict, kept: Optional[dict] = None) -> tuple:
    """(slot -> one line of HTML, variables needed) from the text author's feedback for one input."""
    # `FEEDBACK ans1 wrong:` is the slot `wrong`: the answer's name comes for free (GLM-5.3 Flash, 2026-11-03,
    # B18: three replies read as missing `wrong`).
    text = re.sub(r"(?m)^([ \t*#]*FEEDBACK)[ \t]+ans\d+[ \t]+(\w+)[ \t]*:", r"\1 \2:", text or "")
    found = _expressions_named(sections(text, {"FEEDBACK", "NEED"}))
    feedback = dict(kept or {})
    for label, content in found.items():
        if label.startswith("FEEDBACK "):
            html = " ".join(content.split())
            # The slot's description copied in front ("shown when ..., scores 0: <p>..."): a student would read
            # it (GLM-5.3 Flash, 2026-11-03, B24). Plain text before the first tag that says when it shows goes.
            copied = re.match(r"^([^<]*?\b(?:shown when|scores \d)[^<]*?)\s*(<.*)$", html, re.I)
            feedback[label.split(" ", 1)[1]] = copied.group(2) if copied else html
    missing = [slot for slot in slots if not feedback.get(slot)]
    if missing:
        if kept is not None:
            # What it did write is kept, and only the rest asked for (GLM-5.3 Flash, 2026-11-03, B17: three
            # whole replies, each missing a slot).
            kept.update({slot: html for slot, html in feedback.items() if slot in slots and html})
        raise ReplyError(f"Write one `FEEDBACK <slot>:` line for each slot; missing: {', '.join(missing)}."
                         + (f" Write only {'that line' if len(missing) == 1 else 'those lines'}: the others are kept."
                            if kept else ""))
    unknown = [slot for slot in feedback if slot not in slots]
    if unknown:
        raise ReplyError(f"There is no slot {', '.join(unknown)}; the slots are {', '.join(slots)}.")
    return feedback, parse_needs(found.get("NEED", ""))


def parse_solution(text: str) -> tuple:
    found = _expressions_named(sections(text, {"GENERALFEEDBACK", "NEED"}))
    solution = found.get("GENERALFEEDBACK", "")
    if not solution:
        raise ReplyError("There is no GENERALFEEDBACK section: start the reply with `GENERALFEEDBACK:`.")
    return solution.strip(), parse_needs(found.get("NEED", ""))


def parse_answers(text: str, answers: list) -> dict:
    """The blind solver's `ans1: value` lines, for the boxes it answered."""
    names = {a.name for a in answers}
    given = {}
    for line in _without_fences(text).splitlines():
        match = re.match(r"^\s*[-*•]?\s*`?(ans\d+)`?\s*[:=]\s*(.+?)\s*$", line.replace("**", ""))
        if match and match.group(1) in names:
            given[match.group(1)] = match.group(2).strip().strip("`").rstrip(".")
    return given


def parse_diagnosis(text: str, answers: list) -> Diagnosis:
    found = sections(text, {"OWNER", "STEP", "FIX"})
    owner = found.get("OWNER", "").strip().lower()
    step = found.get("STEP", "").strip().lower()
    fix = found.get("FIX", "").strip()
    if owner not in ("maxima", "writer"):
        raise ReplyError("OWNER is `maxima` or `writer`.")
    steps = {"core"} | {f"grading {a.name}" for a in answers} if owner == "maxima" else \
        {"text", "solution"} | {f"feedback {a.name}" for a in answers}
    if step not in steps:
        raise ReplyError(f"For {owner}, STEP is one of: {', '.join(sorted(steps))}.")
    if not fix:
        raise ReplyError("FIX says what to change, in a sentence or two.")
    return Diagnosis(owner, step, fix)


# --- Checks in code ------------------------------------------------------------------------------

def castext_problems(text: str, allowed: set, where: str, symbols: Optional[set] = None) -> list:
    """
    The text author's one rule, checked: every `{@...@}`, `{#...#}` and `[[if test="..."]]` holds
    one name from `allowed`, and only the blocks a question needs are used. With `symbols` (the
    feedback and the worked solution), a `{@...@}` may also hold a step in Maxima on those names and
    the free `symbols`, `{@ev(a*b+c, simp=false)@} = {@a*b+c@}`: the engine writes the numbers and
    their signs (Michele, 2026-11-03: 26 of 27 rounds the solution lost that night were signs typed
    around a value).
    """
    problems = []
    for match in _CAS_INJECTION.finditer(text or ""):
        inner = match.group(2).strip()
        if symbols is not None and match.group(1) == "@" and not _IDENT_RE.match(inner):
            unknown = sorted(_step_names(inner) - allowed - symbols - _STEP_WORDS)
            if re.search(r'[\\@"]', inner):
                # The varied set, 2026-11-03 night (B89): `{@\sconcat("\\left(", a5, ...)@}`, LaTeX built in a
                # string inside the braces, which the engine refuses ("@ and \ are not allowed in CAS input").
                problems.append(f"In {where}, `{match.group(0)[:60]}` holds LaTeX or a string: a step inside the "
                                "braces is Maxima on the variables only; write the LaTeX around it.")
            elif ":" in inner.replace(":=", ""):
                problems.append(f"In {where}, `{match.group(0)[:60]}` assigns: show a step, never define a variable there.")
            elif unknown:
                problems.append(f"In {where}, `{match.group(0)[:60]}` uses {', '.join(f'`{n}`' for n in unknown)}, "
                                "which isn't defined: use the variables, or ask for one with a NEED line.")
            continue
        if not _IDENT_RE.match(inner):
            problems.append(f"In {where}, `{match.group(0)[:60]}` computes: show one variable, `{{@name@}}`, and ask "
                            "for it with a NEED line (`name | what it is`) if it doesn't exist.")
        elif inner not in allowed:
            problems.append(f"In {where}, `{match.group(0)}` shows `{inner}`, which isn't defined: ask for it with a NEED line.")
    for match in _BLOCK.finditer(text or ""):
        kind = match.group(2).lower()
        if kind not in _ALLOWED_BLOCKS:
            problems.append(f"In {where}, `[[{kind}...]]` isn't used here: only input, validation and feedback tags, "
                            "`[[if test=\"name\"]]...[[else]]...[[/if]]` on a true/false variable, and "
                            "`[[reveal]]`.")
            continue
        if kind in ("if", "elif") and not match.group(1):
            test = _TEST_ATTR.search(match.group(3))
            name = test.group(2).strip() if test else ""
            if not _IDENT_RE.match(name) or name not in allowed:
                # The question text is made with the variant, before any answer (B6, 2026-11-04: an `[[if]]`
                # on the student's choice, then a variable asked for it, which can't exist).
                when = (" The question text is made when the variant is drawn, before the student answers: "
                        "its `[[if]]` can't follow the answer." if where == "the question text" else "")
                problems.append(f"In {where}, `{match.group(0)[:60]}` tests `{name}`: test one true/false variable "
                                f"that exists (ask for it with a NEED line).{when}")
    if "/*" in (text or ""):
        problems.append(f"In {where}, `/* */` isn't a comment in text: remove it.")
    return problems


# The words a step may hold besides the question's names: Maxima's own constants and ev's options.
_STEP_WORDS = {"simp", "false", "true", "%pi", "%e", "%i", "inf", "and", "or", "not", "numer"}


def _step_names(expression: str) -> set:
    """The names a Maxima step uses as values (a function's name, before `(`, isn't one), outside strings."""
    code = re.sub(r'"[^"]*"', '""', expression)
    return set(re.findall(r"(?<![\w%])(%?[A-Za-z_]\w*)\b(?!\s*\()", code))


def free_symbols(variables: str) -> set:
    """The names the question variables use without defining them: the free symbols of the expressions (x, n, t)."""
    code = re.sub(r'"[^"]*"|/\*.*?\*/', " ", variables or "", flags=re.S)
    keywords = {"if", "then", "else", "elseif", "do", "for", "thru", "while", "unless", "step", "from", "in",
                "block", "lambda"}
    return _step_names(code) - defined_names(variables) - keywords


def input_tag_problems(text: str, answers: list) -> list:
    """Each input's three tags together, once, and no tag for an input that doesn't exist."""
    problems = []
    names = {a.name for a in answers}
    for answer in answers:
        for tag in (f"[[input:{answer.name}]]", f"[[validation:{answer.name}]]", f"[[feedback:prt_{answer.name}]]"):
            count = (text or "").count(tag)
            if count != 1:
                problems.append(f"The question text has `{tag}` {count} times; it needs it once, with the other "
                                f"two tags of {answer.name}, where that part is asked.")
    for match in re.finditer(r"\[\[(input|validation):(\w+)\]\]|\[\[feedback:prt_(\w+)\]\]", text or ""):
        name = match.group(2) or match.group(3)
        if name not in names:
            problems.append(f"The question text has a tag for `{name}`, which isn't an answer box (they are {', '.join(sorted(names))}).")
    types = {a.name: getattr(a, "type", "") for a in answers}   # a caller may name the boxes only
    for match in re.finditer(r"\[\[\s*reveal\b([^\]]*)\]\]", text or ""):
        attributes = {m.group(1): m.group(3).strip() for m in _REVEAL_ATTR.finditer(match.group(1))}
        box, value = attributes.get("input", ""), attributes.get("value")
        if box not in names or value is None:
            problems.append(f"The question text's `{match.group(0)[:60]}` needs `input=\"ansN\"`, an answer box, "
                            "and `value=\"...\"`.")
        elif types[box] in CHOICE_TYPES and not re.fullmatch(r"[1-9]\d*", value):
            # On the page a choice box's options are numbered 1, 2, 3 in the list's order (the local 4.13's
            # render, 2026-11-04: B6's options "0", "1", "2" are values 1, 2, 3), so `value="1"` is the first.
            problems.append(f"The question text's `{match.group(0)[:60]}`: on the choice box {box}, the value is "
                            "the option's place in the list, `value=\"1\"` for the first.")
    return problems


def need_problems(needs: list, variables: str) -> list:
    """The variables the text author asked for that the Maxima author still hasn't defined."""
    defined = defined_names(variables)
    return [f"`{need.name}` ({need.what}) was asked for and isn't defined." for need in needs if need.name not in defined]


def randomised_names(variables: str) -> list:
    """The variables whose own definition draws at random, in order: what tells variants apart."""
    code = _COMMENT.sub(" ", variables or "")
    names = []
    for statement in code.split(";"):
        match = re.match(rf"\s*({_IDENT})\s*:(?!=)(.*)", statement, re.S)
        if match and _RANDOM_CALL.search(match.group(2)) and match.group(1) not in names:
            names.append(match.group(1))
    return names


def question_note(variables: str) -> str:
    """The question note, written by code: the drawn values, which make variants with equal notes one."""
    names = randomised_names(variables)
    return ", ".join(f"\\({name} = {{@{name}@}}\\)" for name in names)


# --- The parts code writes -----------------------------------------------------------------------

def _one_line(text: str) -> str:
    return " ".join((text or "").split())


def _short(text: str, limit: int = 70) -> str:
    text = _one_line(text)
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def model_value(answer: Answer) -> str:
    """What a student enters for the model answer: the tans, or for a choice box its right option(s)."""
    if answer.type in ("radio", "dropdown"):
        return f"first(mcq_correct({answer.tans}))"
    if answer.type == "checkbox":
        return f"mcq_correct({answer.tans})"
    return answer.tans


def _compared(answer: Answer, value: str) -> list:
    """The SANS and TANS lines comparing the answer with `value`: a checkbox's lists compared as sets."""
    if answer.type == "checkbox":
        return [f"SANS: setify({answer.name})", f"TANS: setify({value})"]
    return [f"TANS: {value}"]


_REVEAL_BLOCK = re.compile(r"\[\[\s*reveal\b[^\]]*\]\](.*?)\[\[\s*/reveal\s*\]\]", re.S)


def boxes_left_empty(question_text: str, variables: str, answers: list) -> set:
    """
    The boxes a student may rightly leave empty: one inside a `[[reveal]]` (blank on the variants whose
    choice keeps it hidden), or one whose model answer the variables make `EMPTYANSWER`. A blank box's
    PRT is never traversed, so without `allowempty` those variants can't reach full marks (the local
    STACK 4.13, 2026-11-04: B6's hidden root boxes, "got score None"; with it, the PRT runs and
    EMPTYANSWER matches EMPTYANSWER). Code writes the inputs, so code sets the option.
    """
    hidden = {name for block in _REVEAL_BLOCK.findall(question_text or "")
              for name in re.findall(r"\[\[input:(\w+)\]\]", block)}
    empty = {a.name for a in answers
             if re.search(rf"(?:^|;)\s*{re.escape(a.tans)}\s*:[^;]*\bEMPTYANSWER\b", variables or "")}
    return {a.name for a in answers} & (hidden | empty)


def input_block(answer: Answer, grading: Optional[Grading], floats_ok: bool = False, allow: tuple = (),
                allow_empty: bool = False) -> str:
    lines = [f"INPUT {answer.name}:", f"TYPE: {answer.type}", f"TANS: {answer.tans}"]
    if allow_empty:
        lines.append("OPTIONS: allowempty")
    if floats_ok:
        lines.append("FORBIDFLOAT: 0")
    if allow:
        lines.append(f"ALLOWWORDS: {','.join(allow)}")
    if answer.type in CHOICE_TYPES:
        # A click needs no "your answer was interpreted as" line (the multiple-choice sheet's advice).
        lines += ["SHOWVALIDATION: 0", "MUSTVERIFY: 0"]
    forbid = list(grading.forbid) if grading else []
    if answer.type == "numerical":
        forbid += [w for w in _NOT_NUMBERS.split(",") if w not in forbid]
    if forbid:
        lines.append(f"FORBIDWORDS: {','.join(dict.fromkeys(forbid))}")
    return "\n".join(lines)


def core_prt_block(answer: Answer) -> str:
    """The PRT the core is checked with: is the answer the model answer? (The real one comes after.)"""
    lines = [f"PRT prt_{answer.name}:", "NODE 0:", "DESCRIPTION: Is the answer the model answer?"]
    if answer.type == "numerical":
        lines += ["TEST: NumRelative", "TESTOPTIONS: 0.001"]
    lines += _compared(answer, model_value(answer)) + ["TRUESCORE: 1", "FALSESCORE: 0",
                                                       "FALSEFEEDBACK: <p>Not yet.</p>"]
    return "\n".join(lines)


def node_plan(answer: Answer, mistakes: list, grading: Grading) -> list:
    """The PRT's nodes in order: (kind, mistake or None), kind "right", "follow" or "mistake"."""
    nodes = [("right", None)]
    if grading.follow:
        nodes.append(("follow", None))
    nodes += [("mistake", m) for m in mistakes]
    return nodes


def prt_block(answer: Answer, mistakes: list, grading: Grading, feedback: dict) -> str:
    """
    The PRT, in one shape (Michele, 2026-11-02: "the PRT we keep super simple"): node 0 asks
    whether the answer is right (the test, or the flag `ok`); then, if the answer follows from the
    student's earlier one, full marks; then one node per named mistake, each with its score and
    feedback; any other answer scores 0 with the general hint.
    """
    nodes = node_plan(answer, mistakes, grading)
    lines = [f"PRT prt_{answer.name}:"]
    if grading.feedback_variables:
        lines += ["FEEDBACKVARIABLES:", grading.feedback_variables.strip()]
    numerical = grading.test in _NUMERICAL_TESTS
    for index, (kind, mistake) in enumerate(nodes):
        lines.append(f"NODE {index}:")
        if kind == "right":
            lines.append("DESCRIPTION: Is the answer right?")
            if grading.test == "flag":
                lines += ["TEST: AlgEquiv", "SANS: ok", "TANS: true"]
            else:
                lines.append(f"TEST: {grading.test}")
                if grading.options:
                    lines.append(f"TESTOPTIONS: {grading.options}")
                lines += _compared(answer, model_value(answer))
            lines.append("TRUESCORE: 1")
            if feedback.get("right"):
                lines.append(f"TRUEFEEDBACK: {_one_line(feedback['right'])}")
        elif kind == "follow":
            lines += ["DESCRIPTION: Right from the student's own earlier answer?", "TEST: AlgEquiv",
                      f"SANS: {grading.follow}", "TANS: true", "TRUESCORE: 1",
                      f"TRUEFEEDBACK: {_one_line(feedback.get('follow', ''))}"]
        else:
            lines.append(f"DESCRIPTION: The mistake {mistake.name}: {_short(mistake.meaning, 60) or 'as named'}?")
            flag = grading.mistake_flag(mistake.name)
            if flag:
                lines += ["TEST: AlgEquiv", f"SANS: {flag}", "TANS: true"]
            elif numerical:
                lines.append(f"TEST: {grading.test}")
                if grading.options:
                    lines.append(f"TESTOPTIONS: {grading.options}")
                lines.append(f"TANS: {mistake.name}")
            else:
                lines += ["TEST: AlgEquiv"] + _compared(answer, mistake.name)
                if answer.type == "matrix":
                    # AlgEquiv on a matrix underlines the entries that differ from this node's TANS: on a
                    # mistake that is one more block, against the wrong matrix (agents/matrix_feedback.py).
                    lines.append("QUIET: 1")
            lines += [f"TRUESCORE: {mistake.score}", f"TRUEFEEDBACK: {_one_line(feedback.get(mistake.name, ''))}"]
        if index + 1 < len(nodes):
            lines.append(f"FALSENEXT: {index + 1}")
        else:
            lines += ["FALSESCORE: 0", f"FALSEFEEDBACK: {_one_line(feedback.get('wrong', ''))}"]
    return "\n".join(lines)


def _typed(value: str, grading: Grading, model: bool) -> str:
    """
    A value as a test case types it. A test counting the digits typed (NumSigFigs, NumDecPlaces) reads a
    rational model answer as no decimal at all (bench, 2026-11-02: `219/100` failed as NotDecimal, B53):
    the model answer is typed as STACK shows it to that many figures or places, its zeros kept; a mistake
    as a decimal.
    """
    if grading.test not in ("NumSigFigs", "NumDecPlaces", "NumDecPlacesWrong"):
        return value
    digits = re.search(r"\d+", grading.options or "")
    if not model or not digits:
        return f"float({value})"
    shown = "dispsf" if grading.test == "NumSigFigs" else "dispdp"
    return f"{shown}({value}, {digits.group(0)})"


def _expect(index: int, node_count: int) -> str:
    return "T" if node_count == 1 else f"NODE{index}-T"


def qtest_blocks(core: Core, gradings: dict) -> tuple:
    """
    (the test cases code writes, [(number, kind, input)]): the model answers at full marks; each
    other correct answer the Maxima author named at full marks ("also"); each named mistake ending
    on its own node ("mistake"). Every input not being tried is at its model answer, so a PRT that
    reads an earlier answer runs.
    """
    blocks, number, cases = [], 0, []
    model = {a.name: _typed(model_value(a), gradings[a.name], model=True) for a in core.answers}
    node_counts = {a.name: len(node_plan(a, core.mistakes_of(a.name), gradings[a.name])) for a in core.answers}

    def case(description: str, values: dict, expect: dict, kind: str = "model", of: str = "") -> None:
        nonlocal number
        number += 1
        cases.append((number, kind, of))
        lines = [f"QTEST {number}:", f"DESCRIPTION: {_short(description, 90)}"]
        lines += [f"INPUT {name}: {value}" for name, value in values.items()]
        lines += [f"EXPECT prt_{name}: {outcome}" for name, outcome in expect.items()]
        blocks.append("\n".join(lines))

    case("The model answers", model, {a.name: _expect(0, node_counts[a.name]) for a in core.answers})
    for answer in core.answers:
        grading = gradings[answer.name]
        for recipe in grading.also_right:
            case(f"Also right for {answer.name}: {recipe}", {**model, answer.name: recipe},
                 {answer.name: _expect(0, node_counts[answer.name])}, "also", answer.name)
        nodes = node_plan(answer, core.mistakes_of(answer.name), grading)
        for index, (kind, mistake) in enumerate(nodes):
            if kind == "mistake":
                case(f"The mistake {mistake.name}: {mistake.meaning}",
                     {**model, answer.name: _typed(mistake.name, grading, model=False)},
                     {answer.name: f"NODE{index}-T"}, "mistake", answer.name)
    return "\n\n".join(blocks), cases


def fields(core: Core, question_text: str, *, solution: str = "", prts: Optional[dict] = None,
           gradings: Optional[dict] = None, qtests: str = "", added: str = "") -> str:
    """
    The whole question as the fields agents/author_fields.py reads. `prts` maps each input to its
    PRT block (the core check's when None); `added` is the Maxima the later steps asked for, after
    the core's. A finished question (with `prts`) gets the numcheck block when it calls one of its
    functions (with_numcheck).
    """
    variables = core.variables.strip() + (f"\n{added.strip()}" if added.strip() else "")
    shown = with_numcheck(variables, "\n".join((prts or {}).values())) if prts else variables
    rows = getattr(core, "rows", None)
    if rows is not None:
        # The variants as a list (the variant_lists tool): the short header the agents read becomes the list.
        shown = rows.expand(shown)
    parts = [f"QUESTIONTEXT:\n{question_text.strip()}", f"QUESTIONVARIABLES:\n{shown}"]
    if solution.strip():
        parts.append(f"GENERALFEEDBACK:\n{solution.strip()}")
    note = question_note(variables)
    if rows is not None:
        note = ", ".join(part for part in (rows.note(), note) if part)
    if note:
        parts.append(f"QUESTIONNOTE:\n{note}")
    left_empty = boxes_left_empty(question_text, variables, core.answers)
    for answer in core.answers:
        parts.append(input_block(answer, (gradings or {}).get(answer.name), answer.name in core.floats_ok,
                                 tuple(sorted(core.allow_words.get(answer.name, ()))), answer.name in left_empty))
    for answer in core.answers:
        parts.append((prts or {}).get(answer.name) or core_prt_block(answer))
    if not qtests:
        expect = {a.name: "T" for a in core.answers} if prts is None else {}
        qtests = "QTEST 1:\nDESCRIPTION: The model answers\n" + "\n".join(
            f"INPUT {a.name}: {model_value(a)}" for a in core.answers) + "".join(
            f"\nEXPECT prt_{name}: {outcome}" for name, outcome in expect.items())
    parts.append(qtests)
    return "\n\n".join(parts) + "\n"
