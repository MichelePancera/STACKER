"""
The one form of a simple STACK question: what a small model fills in, and everything code makes of it
(Small steps since 2026-12-29; docs/small_steps_pipeline.md).

WHY. The first Small steps cut a question into many conversations, each with its own format, and what one
step meant was lost on the way to the next: about 20 calls a question, and most failures were on the draws, on
names and on grading trees, none of them the mathematics. Here a small model answers once, on one short form,
only with what a teacher decides: which values may be drawn, the text, each box's right answer, how it is
checked, the usual mistakes with what to say about each, the worked solution. Code writes the rest.

THE FORM (parse_form), each label at the start of a line:

    VALUES:      a | -6..6 not 0, 1        what is drawn: a range, `one of 2, 3, 5`, `matrix 2x2 of -5..5`,
                                           `0.20..2.50 step 0.01`
    ONLY IF:     b # c                     conditions every variant meets, in Maxima
    COMPUTED:    x0 | (c-b)/a              what is computed from the values
    TEXT:        <p>Solve \\({@a*x+b@} = {@c@}\\).</p> <p>\\(x =\\) [[ans1]]</p>
    BOX ans1:    algebraic
    ANSWER:      x0
    CHECK:       value                     a word of CHECKS below
    FOLLOWS:     ans1 | feedback           this answer built on an earlier one: full marks if right from that
    RIGHT:       feedback
    MISTAKE:     (b-c)/a | 0 | feedback    a wrong answer, or a condition on the student's answer
    NEARLY:      0.5 | feedback            right but for its form, its rounding or one tick
    OTHERWISE:   feedback
    OPTION:      text | right when fpp > 0 | feedback      (radio, dropdown, checkbox)
    SOLUTION:    <p>...</p>

WHAT CODE DOES WITH IT:
- sample_rows: values allowed by VALUES, in Python; probe_code/read_probe: one render in which the engine
  computes the whole form on each, so the variants students get are those on which every condition holds,
  everything computes, each choice has its right option and no mistake equals the right answer or another
  mistake. choose_rows takes different answers, and each outcome of a choice about equally often.
- fields: the question in the fields format every build uses (agents/author_fields.py): the variants as a list
  in the question variables (agents/variant_rows.py), the inputs, the trees, the test cases, the note.
- mend_signs: `+ {@b@}`, `\\cdot {@b@}`, `{@b@}^2`, `{@a@}x` shown rightly when b is negative or a is 1.

A problem names the form's label it is about ("BOX ans1, MISTAKE 1: ..."), so what goes back to the model is
that field, never the whole form (merge).
"""

import html
import random
import re
from itertools import combinations
from dataclasses import dataclass, field
from typing import Optional

from agents.castext_tidy import math_comparisons, plain_markup
from agents.small_steps_sheet import _top_level
from agents.variant_rows import INDEX, VariantRows

TYPES = ("algebraic", "numerical", "matrix", "radio", "dropdown", "checkbox")
CHOICES = ("radio", "dropdown", "checkbox")
SAMPLES = 240          # combinations tried for a form's variants
COMPUTED_ROWS = 40     # of those meeting the conditions, how many are computed in full

# CHECK's words -> (STACK's answer test, what the word is followed by). The menu the model picks from.
CHECKS = {
    "value": ("AlgEquiv", ""),
    "close": ("NumRelative", "number"),
    "within": ("NumAbsolute", "number"),
    "figures": ("NumSigFigs", "number"),
    "decimals": ("NumDecPlaces", "number"),
    "factored": ("FacForm", "variable"),
    "expanded": ("Expanded", ""),
    "completed square": ("CompSquare", "variable"),
    "partial fractions": ("PartFrac", "variable"),
    "single fraction": ("SingleFrac", ""),
    "lowest terms": ("LowestTerms", ""),
    "antiderivative": ("Int", "variable"),
    "true when": ("flag", "condition"),
}
FORMS = ("factored", "expanded", "completed square", "partial fractions", "single fraction", "lowest terms")
ROUNDINGS = ("figures", "decimals")
# STACK's tests that look at the form alone: 1/3 is in lowest terms whatever the answer was, so the value is asked first.
FORM_ONLY = ("Expanded", "LowestTerms")
_IRRATIONAL = re.compile(r"\bsqrt\b|%|\^\s*\(?[^)]*/|\b(?:sin|cos|tan|log|ln|exp|asin|acos|atan)\b")

_GREEK = {"α": "alpha", "β": "beta1", "γ": "gamma1", "δ": "delta1", "θ": "theta", "λ": "lam", "μ": "mu", "σ": "sigma",
          "φ": "phi", "ω": "omega"}
_NAME = r"[A-Za-z][A-Za-z0-9_]*"
_WORD = re.compile(r"(?<![\w%])([A-Za-z][A-Za-z0-9_]*)")
_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
_TOP = ("VALUES", "ONLY IF", "COMPUTED", "TEXT", "SOLUTION", "SETTINGS", "UNSUPPORTED")
_BOX_KEYS = ("TYPE", "ANSWER", "CHECK", "FOLLOWS", "RIGHT", "MISTAKE", "NEARLY", "OTHERWISE", "OPTION", "SHUFFLE",
             "FORBID", "DECIMALS")
_LABEL = re.compile(r"^[ \t]*(?:[-*#>]+[ \t]*)?(?:\*\*)?(BOX[ \t]+(?:ans)?\d+|" + "|".join(_TOP + _BOX_KEYS)
                    + r")(?:[ \t]+\d+)?(?:\*\*)?[ \t]*:(?:\*\*)?[ \t]*(.*)$")
_INJECTION = re.compile(r"\{([@#])(.*?)\1\}", re.S)
_MATHS = re.compile(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)
_RANGE = re.compile(r"^(?:integers?\s+)?(-?\d+(?:\.\d+)?)\s*(?:\.\.+|…|to)\s*(-?\d+(?:\.\d+)?)"
                    r"(?:\s*(?:,?\s*(?:in )?steps?(?: of)?|\s)\s*(\d+(?:\.\d+)?))?\s*(?:,?\s*(?:(?:not|except|but not|excluding|without)\s|#|!=|≠)\s*(.+))?$", re.I)
_MATRIX = re.compile(r"^matrix\s+(\d)\s*[x×]\s*(\d)\s+of\s+(.+)$", re.I)
_RESERVED = re.compile(r"^(?:sv_\w*|fw_\w*|fp_\w*|fb_\w*|ans\d+|ta\d+|m\d+_\d+|stack_seed)$")
# Letters and names a student types: shown, never expected to be defined.
_SYMBOLS = {"alpha", "beta", "gamma", "delta", "epsilon", "theta", "lambda", "mu", "sigma", "phi", "omega", "rho", "tau",
            "pi", "inf", "minf", "true", "false", "simp", "and", "or", "not", "if", "then", "else", "elseif", "all",
            "float", "for", "do", "thru", "in", "step", "while", "unless", "numer",
            # Functions named as an argument: freeof(sin, ans1).
            "sin", "cos", "tan", "sec", "csc", "cot", "asin", "acos", "atan", "sinh", "cosh", "tanh", "log", "ln", "exp",
            "sqrt", "abs"}


class FormProblem(ValueError):
    """What the model must change in its reply, each line naming the label it is about."""

    def __init__(self, problems: list):
        super().__init__("\n".join(problems))
        self.problems = list(problems)


@dataclass
class Value:
    name: str
    spec: str
    items: list = field(default_factory=list)    # Maxima values; empty for a matrix
    shape: tuple = ()                            # (rows, columns) of a matrix drawn entry by entry from `items`
    places: int = 0                              # decimal places it prints with


@dataclass
class Mistake:
    expression: str
    score: str
    feedback: str

    def on_answer(self) -> bool:
        """A condition on the student's own answer, not a wrong answer."""
        return bool(re.search(r"\bans\d+\b", self.expression))


@dataclass
class Option:
    text: str
    right: str       # "true", "false" or a Maxima condition
    feedback: str          # said when it is picked wrongly (a checkbox: ticked or missed wrongly)
    when_right: str = ""   # said when it is picked rightly


@dataclass
class Box:
    name: str
    type: str = ""
    answer: str = ""
    check: str = "value"
    detail: str = ""
    follows: str = ""
    follows_feedback: str = ""
    right: str = ""
    mistakes: list = field(default_factory=list)
    nearly: Optional[tuple] = None    # (score, feedback)
    otherwise: str = ""
    options: list = field(default_factory=list)
    shuffle: bool = False
    forbid: str = ""
    decimals: bool = False

    @property
    def number(self) -> str:
        return self.name[3:]

    @property
    def ta(self) -> str:
        return f"ta{self.number}"


@dataclass
class Form:
    values: list = field(default_factory=list)
    conditions: list = field(default_factory=list)
    computed: list = field(default_factory=list)     # [(name, expression)]
    text: str = ""
    boxes: list = field(default_factory=list)
    solution: str = ""
    settings: str = ""
    source: list = field(default_factory=list)       # [(label, body)] as written, for merge and for show
    marks: list = field(default_factory=list)        # what probe_code asked the signs of, in its order


# --- Reading the form -------------------------------------------------------------------------------

def split(reply: str, box: str = "") -> list:
    """
    [(label, body)] of a reply; a box's lines are labelled `BOX ans1, ANSWER`, its repeated ones numbered. `box`: the
    box a line without its own belongs to, when the form has only one.
    """
    found, only, counts = [], box, {}
    # `BOX ans1: CHECK: value` on one line is two lines.
    keys = "|".join(_BOX_KEYS)
    lines = re.sub(rf"(?m)^([ \t]*(?:\*\*)?BOX[ \t]+(?:ans)?\d+(?:\*\*)?)[ \t]*:[ \t]*(?=(?:{keys})[ \t]*:)", r"\1:\n",
                   (reply or "").replace("\r\n", "\n").replace("\u2011", "-").replace("\u2212", "-"))
    for line in lines.split("\n"):
        if re.match(r"^\s*```[\w-]*\s*$", line):
            continue
        match = _LABEL.match(line)
        if not match:
            if found:
                found[-1][1] += "\n" + line
            continue
        label, rest = re.sub(r"\s+", " ", match.group(1)), match.group(2)
        if label.startswith("BOX"):
            box = "BOX ans" + re.search(r"\d+", label).group(0)
            found.append([f"{box}, TYPE", rest])
        elif label in _TOP:
            box = only
            found.append([label, rest])
        elif box:
            full = f"{box}, {label}"
            if label in ("MISTAKE", "OPTION"):
                counts[full] = counts.get(full, 0) + 1
                full += f" {counts[full]}"
            found.append([full, rest])
        elif found:
            found[-1][1] += "\n" + line
    return [(label, body.strip()) for label, body in found if label.endswith("TYPE") is False or body.strip()]


def merge(source: list, reply: str) -> list:
    """The form with the fields a reply gives in place of its own: a box's MISTAKEs or OPTIONs all together."""
    boxes = {label.split(",")[0] for label, _ in source if label.startswith("BOX")}
    new = split(reply, next(iter(boxes)) if len(boxes) == 1 else "")
    family = lambda label: re.sub(r"(MISTAKE|OPTION) \d+$", r"\1", label)   # noqa: E731
    given = {family(label) for label, _ in new}
    kept = [(label, body) for label, body in source if family(label) not in given]
    order = list(dict.fromkeys([family(label) for label, _ in source] + [family(label) for label, _ in new]))
    merged = sorted(kept + new, key=lambda entry: order.index(family(entry[0])))   # stable: a family keeps its order
    return merged


def show(source: list) -> str:
    """The form as text, as the model writes it."""
    lines = []
    for label, body in source:
        box = re.match(r"BOX (ans\d+), (.*)$", label)
        if box and box.group(2) == "TYPE":
            lines.append(f"BOX {box.group(1)}: {body}")
        elif box:
            lines.append(f"{re.sub(r' [0-9]+$', '', box.group(2))}: {body}")
        else:
            lines.append(f"{label}:\n{body}" if body else f"{label}:")
    return "\n".join(lines)


def _lines(body: str) -> list:
    out = []
    for line in body.split("\n"):
        line = re.sub(r"^\s*[-*•]\s+(?=\S)", "", line).strip().strip("`").strip()
        if line.strip(";.") and line.strip("()").lower() not in ("none", "n/a", "-") and not re.match(r"^\(?no\b[^=#<>]*$", line, re.I):
            out.append(line)
    return out


def _greek(text: str) -> str:
    """A Greek letter used as a name, written as a word (never `lambda`, Maxima's own); one inside maths is left to the page."""
    for letter, word in _GREEK.items():
        text = text.replace(letter, word)
    return text


def _whole_matrix(text: str) -> str:
    """`matrix([[a,b],[c,d]])`, other languages' way, as Maxima's `matrix([a,b],[c,d])`: left alone it is one row of lists."""
    for start in [m.end() for m in re.finditer(r"\bmatrix\(\s*(?=\[\s*\[)", text)][::-1]:
        depth = 0
        for at in range(start, len(text)):
            depth += (text[at] == "[") - (text[at] == "]")
            if not depth:
                if re.match(r"\s*\)", text[at + 1:]):
                    text = text[:start] + text[start + 1:at] + text[at + 1:]
                break
    return text


def _maxima(text: str) -> str:
    """A cell of Maxima as written: ticks, a last `;`, and unicode signs with one reading mended."""
    text = _greek(re.sub(r"/\*.*?\*/|\(\*.*?\*\)", "", text or "", flags=re.S)).strip().strip("`").strip().rstrip(";$").strip()
    for old, new in (("≠", "#"), ("!=", "#"), ("≤", "<="), ("≥", ">="), ("−", "-"), ("–", "-"), ("·", "*"), ("×", "*"),
                     ("π", "%pi"), ("√", "sqrt"), ("&&", " and "), ("||", " or "), ("==", "=")):
        text = text.replace(old, new)
    text = re.sub(r"\b(sum_of_)?AND\b|(?<!&)&(?!&)", "and", text)
    # `a # b # c`, as people write "all different".
    text = re.sub(rf"(?<![\w#=<>(]){_NAME}(?:\s*#\s*{_NAME}){{2,}}(?!\w|\s*[(#=<>*+/^-])", lambda m: " and ".join(
        f"{a} # {b}" for a, b in combinations(re.findall(_NAME, m.group(0)), 2)), text)
    # LaTeX's signs, and other systems' name for float().
    text = re.sub(r"\s*(?:\\,|\\cdot|\\times)\s*(?=[\w(%\\])", "*", text)
    text = re.sub(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))", text)
    text = re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", text)
    text = re.sub(r"\b(?:evalf|floateval|to_float|numeric)\s*\(", "float(", text)
    text = re.sub(r"\b(?:det|matrixdet|matrix_det)\s*\(", "determinant(", text)
    text = re.sub(r"\b(?:inv|inverse|matrix_inverse)\s*\(", "invert(", text)
    # A product written as mathematics writes it: 2c, 3(x+1), (x+1)(x-2), (x+1)y.
    pieces = re.split(r'("(?:[^"\\]|\\.)*")', text)
    for i in range(0, len(pieces), 2):
        piece = re.sub(r"(?<![\w.%])(\d+(?:\.\d+)?)(?=[A-Za-df-zA-DF-Z(]|[eE](?![-+\d]))", r"\1*", pieces[i])
        piece = re.sub(r"\)\s*\(", ")*(", piece)
        pieces[i] = re.sub(r"\)\s*(?=(?!(?:and|or|then|else|elseif|do|thru|step|while|in|for|unless)\b)[A-Za-z])", ")*", piece)
    text = "".join(pieces)
    text = _whole_matrix(text)
    # `a in {1, 2}`, as mathematics writes it.
    text = re.sub(rf"\b({_NAME})\s+in\s+[\[{{]([^\[\]{{}}]*)[\]}}]", r"member(\1, [\2])", text)
    return re.sub(r"\s*\n\s*", " ", text)


def _code_problem(code: str) -> str:
    """Why a cell isn't one Maxima expression; '' when it reads as one."""
    bare = _STRING.sub('""', code)
    if not bare.strip():
        return "it is empty"
    for opened, closed in ("()", "[]", "{}"):
        if bare.count(opened) != bare.count(closed):
            return f"a `{opened}` or `{closed}` is missing"
    if bare.count('"') % 2:
        return "a string isn't closed"
    if "\\" in bare or "@" in bare or "$" in bare:
        return "it holds LaTeX: write Maxima"
    if re.search(r"\brand\w*\s*\(", bare):
        return "it draws at random: only VALUES says what is drawn"
    if ";" in bare or re.search(r":(?!=)", bare):
        return "it is more than one expression"
    keywords = {"and", "or", "not", "if", "then", "else", "elseif", "do", "for", "thru", "while", "step", "from", "in", "unless"}
    for a, b in re.findall(r"(?<![\w%])([A-Za-z]{2,})\s+([A-Za-z]{2,})(?![\w(])", bare):
        if a.lower() not in keywords and b.lower() not in keywords:
            return f"`{a} {b}` reads as words, not Maxima"
    if re.search(r"(?<![\w.%])\d+(?:[a-df-zA-Z]|e(?![-+\d]))\w*", bare) or re.search(r"\)\s*[A-Za-z0-9(]", re.sub(
            r"\)\s*(?:and|or|then|else|elseif|do|thru|step|while|in)\b", ") +", bare)):
        return "a product needs `*`"
    return ""


def _remark(line: str) -> bool:
    """A line of words where only Maxima goes: `# no condition needed here`, `(end of the block)`."""
    bare = re.sub(r"/\*.*?\*/|\(\*.*?\*\)|\\\(.*?\\\)", "", line).strip()
    return not bare or (not re.search(r"[=<>|]|(?<!^)#|!=|≠|≤|≥", bare) and bool(
        re.search(r"(?!and |or |not )\b[A-Za-z]{2,}[ ,]+(?!and |or |not )[A-Za-z]{2,}[ ,]+[A-Za-z]", bare) or re.match(r"#|\[no\b", bare)))


def _cells(line: str, count: int) -> list:
    cells = [cell.strip() for cell in line.split("|", count - 1)]
    return cells + [""] * (count - len(cells))


def _barred(line: str) -> str:
    """`a = 1..5` and `a: 1..5`, as `a | 1..5`."""
    return line if "|" in line else re.sub(rf"^\s*({_NAME})\s*(?::=|=|:)\s*(?=\S)", r"\1 | ", _greek(line))


def _value(line: str) -> Value:
    name, spec = _cells(_greek(line), 2)
    spec = spec.split("|")[0].strip().rstrip(";").replace("−", "-").replace("–", "-")
    # `10..100 integer`, `90..99 %`, `1..9 (in m)`: what kind of number, said after it; 1e-6 as a decimal.
    if re.match(r"(?:one of\s*)?-?\d", spec):
        spec = re.sub(r"\(\s*((?:not|except|but|excluding|without|step)\b[^()]*)\)", r"\1", spec)
        spec = re.sub(r"(?:\s*(?:\([^()]*[A-Za-zµ°][^()]*\)|\bintegers?\b|\bwhole numbers?\b|%))+$", "", spec)
        spec = re.sub(r"\b(\d+(?:\.\d+)?)[eE]-(\d)\b", lambda m: f"{float(m.group(0)):.12f}".rstrip("0"), spec)
    # `non-zero integer -7..7`: what is left out, said in front (B68 on Haiku lost a round to it, 2026-12-30).
    said = re.fullmatch(r"(?:an? |any |random )*(?:(non-?\s?zero|positive|negative)\s+)?(?:integers?\s+|whole numbers?\s+|numbers?\s+)?(?:in |from |between )?\s*"
                        r"(-?[\d.]*\d)\s*(?:\.\.+|to|and)\s*(-?\d[\d.]*)", spec, flags=re.I)
    if said:
        spec = f"{said.group(2)}..{said.group(3)}" + (" not 0" if re.match("non", said.group(1) or "", re.I) else "")
    spec = re.sub(r"^(?:any(?: number)? |integers? )?(?:from|between)\s+(-?[\d.]+)\s+(?:to|and)\s+(-?[\d.]+)", r"\1..\2", spec, flags=re.I)
    if "∪" in spec or re.search(r"\bor\b|\band\b", spec):   # (-5..-1) ∪ (1..5)
        spec = "one of " + re.sub(r"\s*(?:∪|\bor\b|\band\b)\s*", ", ", re.sub(r"[(){}\[\]]", "", spec))
    if not re.fullmatch(_NAME, name) or _RESERVED.match(name):
        raise ValueError(f"`{name}` can't name a value: letters and digits, starting with a letter, not ansN or taN")
    ranged = re.sub(r"^(?:one of|any|integers?(?: in| from)?|random)\s*:?\s*(?=-?\d[\d.]*\s*(?:\.\.|…|to)[^,]*(?:not|except|but|step|excluding|without|#|$))", "",
                    spec, flags=re.I)
    spec = ranged if _RANGE.match(ranged) else spec   # `one of -5..5 not 0`
    matrix = _MATRIX.match(spec)
    if matrix:
        inner = _value(f"{name} | {matrix.group(3)}")
        return Value(name, spec, inner.items, (int(matrix.group(1)), int(matrix.group(2))))
    found = _RANGE.match(spec)
    if found:
        low, high, step, left_out = found.groups()
        places = max(len(part.split(".")[1]) if part and "." in part else 0 for part in (low, high, step))
        scale = 10 ** places
        first, last = round(float(low) * scale), round(float(high) * scale)
        jump = round(float(step) * scale) if step else (1 if places else scale)
        if places == 0 and not step:
            jump = 1
        excluded = {round(float(v) * scale) for v in re.findall(r"-?\d+(?:\.\d+)?", left_out or "")}
        jump = max(jump, 1)
        while not step and (last - first) // jump >= 5000:   # 1000..10000: round numbers of it are plenty
            jump *= 10
        numbers = [n for n in range(first, last + 1, jump) if n not in excluded]
        if not numbers or len(numbers) > 5000:
            raise ValueError(f"`{spec}` keeps no value, or too many")
        return Value(name, spec, [str(n) if not places else f"{n}/{scale}" for n in numbers], places=places)
    listed = re.sub(r"^one of\s*:?\s*", "", spec, flags=re.I).strip()
    if listed.startswith("[") and listed.endswith("]") and len(_top_level(listed)) == 1:
        listed = listed[1:-1]
    if listed.startswith("{") and listed.endswith("}") and len(_top_level(listed)) == 1:
        listed = listed[1:-1]
    items = []
    for item in filter(None, (part.strip() for part in _top_level(listed))):
        run = re.fullmatch(r"(-?\d+)\s*(?:\.\.+|…|to)\s*(-?\d+)", item)   # one of -10..-1, 1..10
        items += [str(n) for n in range(int(run.group(1)), int(run.group(2)) + 1)] if run else [_maxima(item)]
    places = max((len(item.split(".")[1]) for item in items if re.fullmatch(r"-?\d+\.\d+", item)), default=0)
    bad = next((why for why in map(_code_problem, items) if why), "" if items else "it is empty")
    if len(items) > 1 and all(re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+)+|[A-Za-z]{4,}", item) for item in items):
        raise ValueError(f"`{name}` is made of words: VALUES draws numbers only. Leave it out, and say when each word is right "
                         "in the OPTION lines of its box, with the values (`right when 6*a*p+2*b < 0`)")
    if bad or (len(items) == 1 and not re.fullmatch(r"[-\d./*]+|\"[^\"]*\"|\[.*\]|matrix\(.*\)", items[0])):
        raise ValueError(f"`{spec}` isn't a range (`-6..6 not 0`), a list (`one of 2, 3, 5`) or a matrix "
                         "(`matrix 2x2 of -5..5`)")
    exact = [re.sub(r"^(-?)(\d+)\.(\d+)$", lambda m: f"{m.group(1)}{int(m.group(2) + m.group(3))}/{10 ** len(m.group(3))}", i)
             for i in items]
    return Value(name, spec, exact, places=places)


def _score(text: str) -> Optional[str]:
    text = text.strip().rstrip("%").strip()
    try:
        return f"{float(text):g}" if 0 <= float(text) <= 1 else None
    except ValueError:
        return None


def _scored(body: str, first: bool) -> tuple:
    """(expression, score, feedback) of `expression | score | feedback`; the score may be left out (0)."""
    cells = [cell.strip() for cell in body.split("|")]
    expression = cells.pop(0) if first else ""
    score = _score(cells[0]) if cells else None
    if score is not None:
        cells.pop(0)
    return expression, score or "0", " | ".join(cells).strip()


_TEST_NAMES = [
    (r"num(?:erical)?\s*rel\w*", "close"), (r"num(?:erical)?\s*abs\w*", "within"), (r"num\s*sig\w*|sig\w*(?: figures)?", "figures"),
    (r"num\s*dec\w*|decimal places", "decimals"), (r"fac\s*form", "factored"), (r"comp\s*square", "completed square"),
    (r"part\s*frac\w*", "partial fractions"), (r"single\s*frac\w*", "single fraction"),
    (r"(?:alg|equiv|exact|equal|cas\s*equal|same|any|num|int(?:eger)?\b)\w*[^\n]*$", "value"),
]


def _check(body: str) -> tuple:
    """(word, detail) of a CHECK line."""
    text = body.strip().strip("`").rstrip(".").strip()
    low = text.lower()
    for name, word in _TEST_NAMES:   # STACK's own name for the test
        if re.match(name, low):
            text, low = word + text[re.match(name, low).end():], word
            break
    for word in sorted(CHECKS, key=len, reverse=True):
        if low.startswith(word):
            detail = text[len(word):].strip(" :,(").rstrip(")") if word != "true when" else text[len(word):].strip(" :")
            if CHECKS[word][1] == "number":
                number = re.search(r"\d+(?:\.\d+)?", detail)
                if not number:
                    break
                detail = number.group(0)
            elif CHECKS[word][1] == "variable":
                names = re.findall(rf"\b{_NAME}\b", re.sub(r"\b(?:in|with respect to|variable)\b", " ", detail))
                detail = names[0] if names else "x"
            elif CHECKS[word][1] == "":
                detail = ""
            return word, detail
    raise ValueError(f"`{text}` isn't one of: value; close 0.01; within 0.05; figures 3; decimals 2; factored x; expanded; "
                     "completed square x; partial fractions x; single fraction; lowest terms; antiderivative x; "
                     "true when <Maxima on the answer>")


def _right_when(text: str) -> str:
    text = text.strip().strip("`")
    low = text.lower().rstrip(".")
    if low in ("right", "true", "correct", "yes", "always right"):
        return "true"
    if low in ("wrong", "false", "incorrect", "no", "always wrong"):
        return "false"
    return _maxima(re.sub(r"^(?:right|true|correct)\s+(?:when|if)\s*:?\s*", "", text, flags=re.I))


_TAGS = re.compile(r"\[\[\s*(input|validation|feedback)\s*:\s*(?:prt_)?(ans\d+)\s*\]\]")


def _with_tags(text: str) -> str:
    """The text with each box's three tags where the form says `[[ans1]]`."""
    text = _TAGS.sub(lambda m: f"[[{m.group(2)}]]" if m.group(1) == "input" else "", text)
    text = re.sub(r"(?<!\[)\[(ans\d+)\](?!\])", r"[[\1]]", text)
    # The box written as a web page's own.
    text = re.sub(r"<(select|span|textarea)\b[^>]*\b(?:name|id)=[\"'](ans\d+)[\"'][^>]*>.*?</\1>", r"[[\2]]", text, flags=re.S)
    text = re.sub(r"<input\b[^>]*\b(?:name|id)=[\"'](ans\d+)[\"'][^>]*>", r"[[\1]]", text)
    # A box written inside maths would be printed as maths: the maths ends before it.
    text = re.sub(r"\\\(((?:(?!\\\)).)*?)\[\[(ans\d+)\]\]\s*\\\)", r"\\(\1\\) [[\2]]", text, flags=re.S)
    text = re.sub(r"\\\[((?:(?!\\\]).)*?)\[\[(ans\d+)\]\]\s*\\\]", r"\\(\1\\) [[\2]]", text, flags=re.S)
    return re.sub(r"\[\[(ans\d+)\]\]", r"[[input:\1]] [[validation:\1]] [[feedback:prt_\1]]", text)


# `{@f(x) = x^2@}`: f is no Maxima function; only what it equals is computed.
_NAMED = re.compile(r"\{@\s*((?:[A-Za-z]'{0,2}|det)\(\s*[A-Za-z]\s*\))\s*:?=\s*((?:(?!@\}).)+?)\s*@\}")


def _shown_code(match: re.Match) -> str:
    code = match.group(2).strip()
    if match.group(1) != "@" or "castext" in code:
        return match.group(0)
    if re.fullmatch(r"[A-Za-z]'+|[A-Za-z]'*\(\s*[A-Za-z]\s*\)", code):   # {@u'@}: letters for the eye
        return code
    code = _maxima(code)
    bare = _STRING.sub('""', code)
    if 0 < bare.count("(") - bare.count(")") <= 2:
        code += ")" * (bare.count("(") - bare.count(")"))
    return "{@" + code + "@}"


def _closed(text: str) -> str:
    """Every `\\(` closed before its paragraph, a box or another `\\(`; a `\\)` with nothing open left out."""
    out, opened = [], False
    for piece in re.split(r"(\{[@#].*?[@#]\}|\\\(|\\\)|</?(?:p|br|li|ul|ol|div|h\d|td|tr|table)\b[^>]*>|\[\[)", text, flags=re.S):
        if piece == "\\(":
            out.append("\\) \\(" if opened else piece)
            opened = True
        elif piece == "\\)":
            out.append(piece if opened else "")
            opened = False
        elif opened and re.match(r"<|\[\[(?!if|/if|else|elif)", piece) and (piece[0] == "<" and piece[1:2] != " " or piece == "[["):
            out.append(piece if piece == "[[" else "\\)" + piece)
            opened = opened and piece == "[["
        else:
            out.append(piece)
    return "".join(out) + ("\\)" if opened else "")


def _castext(body: str) -> str:
    # `\\\\(` for `\\(`; `@ev(...)@` with a brace lost; a bracketed note on where the box goes.
    if "\\begin" not in body:
        body = re.sub(r"\\\\(?=[()])", lambda m: "\\", body)
    body = re.sub(r"\{\(@((?:(?!@\}|\{@|\n).)*)@\}\)", r"({@\1@})", body)
    body = re.sub(r"(?<![{\w@])@([A-Za-z]\w*)@(?![}\w@])", r"{@\1@}", re.sub(r"(?<![{\w@])@([A-Za-z]\w*)@(?=[A-Za-z]\b)", r"{@\1@}", body))
    body = re.sub(r"(?<![{\w])@(ev\((?:(?!@|\n).)*\))\s*@(?!\})", r"{@\1@}", body)
    body = re.sub(r"\{@\s*([A-Za-z]\w*)\s*\}@", r"{@\1@}", body)
    body = re.sub(r"\\n(?![A-Za-z])", " ", body)   # a line break written as two characters
    body = re.sub(r"\[(?:insert|type|enter|put)\b[^\[\]\n]*\bbox\b[^\[\]\n]*\](?!\])", "", body, flags=re.I)
    # Dollars for maths, around a value's own maths or alone; `{@if ... "th"}` without its closing @.
    body = re.sub(r"\{@((?:(?!@\}|\{@|\n).)*?\")\}", r"{@\1@}", body)
    body = re.sub(r"\{@((?:(?!@\}|\{@|\\\)|\\\]|\}).)*)\}(?=\s*(?:\\\)|\\\]|</?p>))", r"{@\1@}", body)
    if "$" in body:
        body = re.sub(r"\$\$(.+?)\$\$", r"\\[\1\\]", re.sub(r"\$+\s*(\\\(.*?\\\))\s*\$+", r"\1", body), flags=re.S)
        if body.count("$") % 2 == 0:
            body = re.sub(r"\$(.+?)\$", r"\\(\1\\)", body, flags=re.S)
    # Maxima in the texts, mended as anywhere else, a bracket left open closed.
    body = _INJECTION.sub(_shown_code, body)
    body = _closed(body)
    # A tag inside maths breaks it: `a_{<em>{@n@}}`.
    body = _MATHS.sub(lambda m: re.sub(r"</?(?:em|i|b|strong|span)>", "", m.group(0)), body)
    text = _NAMED.sub(r"\1 = {@\2@}", math_comparisons(plain_markup(body.strip())[0])[0])
    # Words chosen by an `if`, printed as words, not as a product of letters.
    return re.sub(r"\\\(\s*(\{@\s*if\b[^@]*\"[^@]*@\})\s*\\\)", r"\1", text)


def _split_products(form: Form) -> None:
    """`ax` with `a` a value: the product a*x. Left alone, STACK took it for a letter of its own and the answer was wrong."""
    known = {v.name for v in form.values} | {n for n, _ in form.computed} | {b.ta for b in form.boxes}
    held = {n for n in known if len(n) == 1}

    def split(code: str) -> str:
        for name in names_in(code) - known - _SYMBOLS:
            if 1 < len(name) < 4 and name.isalpha() and set(name) & held and set(name) <= held | set("xyztnk"):
                code = re.sub(rf"(?<![\w%]){name}(?![\w(])", "(" + "*".join(name) + ")" if "^" in code else "*".join(name), code)
        return code
    form.computed = [(n, split(e)) for n, e in form.computed]
    form.conditions = [split(c) for c in form.conditions]
    for box in form.boxes:
        box.answer = split(box.answer or "")
        for mistake in box.mistakes:
            mistake.expression = split(mistake.expression)


def _free_letters(form: Form) -> None:
    """
    The unknown's own letter taken for its value (`x | -5..5`, then `{@a*x+b@}`, which would show a number): the value
    is called x0, and x stays a letter wherever the texts work with it.
    """
    said = _INJECTION.sub("\0", form.text)
    taken = {v.name for v in form.values} | {n for n, _ in form.computed}
    for name in sorted(taken & set("xyz")):
        shown = [m.group(2) for t in (form.text, form.solution) for m in _INJECTION.finditer(t)]
        if (f"{name}0" in taken or re.search(rf"(?<![A-Za-z\\]){name}\s*=\s*(?:\0|\{{\0)", said)
                or not re.search(rf"(?<![A-Za-z\\]){name}(?![A-Za-z])", " ".join(m.group(0) for m in _MATHS.finditer(said)))
                or not any(name in names_in(code) and code.strip() != name for code in shown)):
            continue
        new = lambda code, name=name: _WORD.sub(lambda m: f"{name}0" if m.group(1) == name else m.group(1), code)   # noqa: E731
        alone = lambda text, name=name: re.sub(r"\{@\s*" + name + r"\s*@\}", "{@" + name + "0@}", text)   # noqa: E731
        for value in form.values:
            value.name = f"{name}0" if value.name == name else value.name
        form.conditions = [new(c) for c in form.conditions]
        form.computed = [(new(n), new(e)) for n, e in form.computed]
        for box in form.boxes:
            box.answer = new(box.answer)
            for option in box.options:
                option.right = new(option.right)
            for mistake in box.mistakes:
                mistake.expression = new(mistake.expression)
        _each_text(form, alone)


def _own_names(form: Form, body: str) -> str:
    """
    A value's name where the student sees none: `f''(p)` with p never given is `f''({@p@})`; `{@F_q = ev(...)@}` prints
    what F_q is worth twice, so only its right side stays.
    """
    given = [v.name for v in form.values] + [n for n, _ in form.computed]
    said = _INJECTION.sub(lambda m: "\0", form.text)
    for name in given:
        if not re.search(rf"(?<![A-Za-z\\]){name}\s*=|=\s*{name}(?![A-Za-z])", said):
            body = re.sub(rf"((?<![A-Za-z\\])[fghFG]'{{0,3}}\(\s*){name}(\s*\))", rf"\1{{@{name}@}}\2", body)
        body = re.sub(r"\{@\s*" + name + r"\s*=\s*((?:(?!@\}).)+@\})", r"{@\1", body)
    return body


def _formulas(form: Form, body: str) -> str:
    """`{@ad - bc@}`: letters side by side that nothing defines are a formula for the eye, so plain LaTeX."""
    known = {v.name for v in form.values} | {n for n, _ in form.computed} | _SYMBOLS

    def plain(match: re.Match) -> str:
        code = match.group(2)
        pairs = {n for n in names_in(code) if re.fullmatch(r"[a-z]{2}", n)} - known
        return code if pairs and not re.search(r"[*^\[\"]", code) else match.group(0)
    return _INJECTION.sub(plain, body)


def parse_form(source, input_types=TYPES, person: bool = False) -> Form:
    """The form read (a reply's text, or merge's result). FormProblem lists everything that doesn't read, by label.
    `person`: somebody filled it in themselves (agents/short_form.py), so a small model's slips aren't looked for."""
    source = split(source) if isinstance(source, str) else source
    problems, form, boxes = [], Form(source=source), {}
    seen = {label for label, _ in source}
    later = {_cells(line, 2)[0] for label, body in source if label == "COMPUTED" for line in _lines(body)}

    def read(label: str, body: str, reader) -> None:
        try:
            reader(body)
        except ValueError as problem:
            problems.append(f"{label}: {problem}.")

    def box_of(label: str) -> Box:
        return boxes.setdefault(re.match(r"BOX (ans\d+)", label).group(1), Box(re.match(r"BOX (ans\d+)", label).group(1)))

    def code(text: str) -> str:
        text = _maxima(text)
        why = _code_problem(text)
        if why:
            raise ValueError(f"`{text}`: {why}")
        return text

    for label, body in source:
        if label == "VALUES":
            for line in map(_barred, _lines(body)):
                name, spec = _cells(line, 2)
                if name in later:
                    continue   # COMPUTED says what it is
                if names_in(spec) & {_cells(other, 2)[0] for other in _lines(body)} and not _code_problem(_maxima(spec)):
                    form.computed.append((name, _maxima(spec)))   # worked out from the others, not drawn
                    continue
                read(label, line, lambda text: form.values.append(_value(text)))
        elif label == "ONLY IF":
            for line in _lines(body):
                if _remark(_cells(line, 2)[0]):
                    continue
                read(label, _cells(line, 2)[0], lambda text: form.conditions.append(code(text)))
        elif label == "COMPUTED":
            for line in _lines(body):
                if _remark(line):
                    continue
                cells = _cells(_greek(_barred(line)), 3)

                def computed(_text, cells=cells):
                    if len(cells) < 2 or not re.fullmatch(_NAME, cells[0]) or _RESERVED.match(cells[0]):
                        raise ValueError(f"`{cells[0]}` can't name a computed value")
                    form.computed.append((cells[0], code(cells[1])))
                read(label, line, computed)
        elif label == "TEXT":
            form.text = _castext(_with_tags(body))
        elif label == "SOLUTION":
            form.solution = _castext(body)
        elif label == "SETTINGS":
            form.settings = body
        elif label.startswith("BOX"):
            box, key = box_of(label), re.sub(r" \d+$", "", label.split(", ", 1)[1])
            if key == "TYPE":
                box.type = re.split(r"[\s|,(]", re.sub(r"^type\s*:?\s*", "", body.strip(" *`\n").lower()) + " ")[0].strip("*`")
                box.type = {"numeric": "numerical", "number": "numerical", "integer": "numerical", "algebra": "algebraic",
                            "expression": "algebraic", "select": "dropdown", "checkboxes": "checkbox"}.get(box.type, box.type)
                if box.type not in input_types:
                    problems.append(f"{label}: `{body}` isn't one of {', '.join(input_types)}.")
            elif key == "ANSWER" and boxes[box.name].type in CHOICES:
                continue   # its OPTIONs say what is right
            elif key == "ANSWER":
                read(label, body, lambda text, box=box: setattr(box, "answer", code(text)))
            elif key == "CHECK":
                def check(text, box=box):
                    box.check, box.detail = _check(text)
                    if box.check == "true when":
                        box.detail = code(box.detail)
                        if box.name not in box.detail:
                            raise ValueError(f"`true when` is a condition on the student's answer, {box.name}")
                read(label, body, check)
            elif key == "FOLLOWS":
                first, feedback = _cells(body, 2)
                earlier = re.search(r"ans\d+", first)
                if earlier and earlier.group(0) != box.name:
                    box.follows, box.follows_feedback = earlier.group(0), _castext(feedback)
            elif key == "MISTAKE":
                if body.strip().strip("()").lower() in ("none", ""):
                    continue

                def mistake(text, box=box):
                    expression, score, feedback = _scored(text, first=True)
                    if re.fullmatch(r"\W*(?:any(?:thing| other| wrong)?|other|otherwise|else)\b[^=<>*/^]*", expression, re.I):
                        box.otherwise = box.otherwise or _castext(feedback)   # that is OTHERWISE
                        return
                    own = re.match(rf"^{box.name}\s*=\s*([^=]+)$", _maxima(expression))   # `ans1 = b/a` is the answer b/a
                    if own and not re.search(r"\bans\d|\b(?:and|or)\b", own.group(1)):
                        expression = own.group(1)
                    if score == "1":
                        raise ValueError("a mistake scores less than 1")
                    if not feedback:
                        raise ValueError("a mistake says what to tell the student: `wrong answer | score | feedback`")
                    box.mistakes.append(Mistake(code(expression), score, _castext(feedback)))
                read(label, body, mistake)
            elif key == "NEARLY":
                _none, score, feedback = _scored(body, first=False)
                if feedback:
                    box.nearly = (score, _castext(feedback))
            elif key == "OPTION":
                rows = [line for line in body.split("\n") if line.count("|")]
                if len(rows) > 1 and all(re.match(r"^[^|]*\|\s*(?:right|wrong|true|false|correct|incorrect)\b", r, re.I) for r in rows):
                    body, more = rows[0], rows[1:]   # one OPTION with every option under it
                else:
                    more = []

                def option(text, box=box):
                    cells = [cell.strip() for cell in text.split("|")]
                    if len(cells) < 2:
                        raise ValueError("an option is `text | right, wrong or right when <condition> | feedback`")
                    right = _right_when(cells[1])
                    box.options.append(Option(_castext(cells[0]), right if right in ("true", "false") else code(right),
                                              _castext(" | ".join(cells[2:]))))
                for one in [body, *more]:
                    read(label, one, option)
            elif key == "SHUFFLE":
                box.shuffle = body.strip().lower().startswith(("y", "true", "s"))
            elif key == "DECIMALS":
                box.decimals = body.strip().lower().startswith(("y", "true", "s", "allow"))
            elif key == "FORBID":
                box.forbid = ",".join(w for w in re.findall(_NAME, body) if not w.startswith("float")) if body.strip().strip("()").lower() != "none" else ""
            else:
                setattr(box, {"RIGHT": "right", "OTHERWISE": "otherwise"}[key], _castext(body))
    form.boxes = [boxes[name] for name in sorted(boxes, key=lambda n: int(n[3:]))]
    for box in form.boxes:
        _tidy_box(form, box)
    _split_products(form)
    _free_letters(form)
    if len(form.boxes) == 1 and form.text and "[[input:" not in form.text:
        form.text += "<p>" + _with_tags(f"[[{form.boxes[0].name}]]") + "</p>"
    elif form.text and "[[input:" not in form.text:
        form.text = _placed(form)
    _each_text(form, lambda text: _formulas(form, _own_names(form, text)))
    problems += _incomplete(form, seen, person)
    if problems:
        raise FormProblem(list(dict.fromkeys(problems)))
    return form


def _placed(form: Form) -> str:
    """
    TEXT with no box anywhere: each goes at the end of its own part, (a), (b), when the parts are as many. Else the text goes
    back: boxes put after it all made a question that never asked for its answers (2026-12-29).
    """
    marks = [m.start() for m in re.finditer(r"(?<![\w(])\([a-h]\)", form.text)]
    tags = [_with_tags(f"[[{box.name}]]") for box in form.boxes]
    if len(marks) != len(tags):
        return form.text
    text = form.text
    for start, end, tag in reversed(list(zip(marks, [*marks[1:], len(text)], tags))):
        close = re.search(r"\s*(?:</?(?:p|li|ol|ul|div|br)\b[^>]*>\s*)*$", text[start:end])
        at = start + close.start()
        text = f"{text[:at]} {tag}{text[at:]}"
    return text


def _tidy_box(form: Form, box: Box) -> None:
    """What has one reading, put right: a right answer built on `ans1`, an option listed twice, a box STACK draws itself."""
    earlier = re.compile(r"\bans(\d+)\b")
    built = next((n for text in [box.answer] + [o.right for o in box.options] for n in earlier.findall(text)
                  if f"ans{n}" != box.name), "")
    if built:   # right from the student's own ans1 is what FOLLOWS says
        box.follows = box.follows or f"ans{built}"
        box.answer = earlier.sub(r"ta\1", box.answer)
        for option in box.options:
            option.right = earlier.sub(r"ta\1", option.right)
    first = next((b for b in form.boxes if b.name == box.follows), None)
    if first and first.answer and not _depends(form, box, box.follows):   # the earlier answer under its own name
        same = re.compile(rf"(?<![\w%]){re.escape(first.answer)}(?![\w(])")
        box.answer = same.sub(first.ta, box.answer)
        for option in box.options:
            option.right = same.sub(first.ta, option.right)
    kept = {}
    for option in box.options:   # `minimum | right when ... | why it is` and `minimum | wrong | why not` are one option
        if box.type != "checkbox" and option.right != "false":
            by_case = "[[if" in option.feedback   # it speaks of each case itself, right or wrong
            option.feedback, option.when_right = option.feedback if by_case else "", option.feedback
        other = kept.setdefault(option.text, option)
        if other is not option:
            other.right = option.right if other.right == "false" else other.right
            other.feedback, other.when_right = other.feedback or option.feedback, other.when_right or option.when_right
    box.options = list(kept.values())
    if box.type == "matrix":   # a grid of boxes: nothing to say about typing one
        # (Never a matrix STACK shows, `{@matrix([a,b],[c,d])@}`: dropping that dropped the question, 2026-12-29.)
        held = _INJECTION.sub(lambda m: "\0" + m.group(0).encode().hex() + "\0", form.text)
        held = re.sub(r"<code>\s*(matrix\(.*?\))\s*</code>", r"\1", held)
        held = re.sub(r"\s*[,(:;][^.,<>\0()]*\bmatrix\(\[[^<>\0]*?\]\)\)?", "", held)
        form.text = re.sub("\0([0-9a-f]+)\0", lambda m: bytes.fromhex(m.group(1)).decode(), held)


def _each_text(form: Form, change) -> None:
    """Every text a student reads, changed in place."""
    form.text, form.solution = change(form.text), change(form.solution)
    for box in form.boxes:
        box.right, box.otherwise, box.follows_feedback = change(box.right), change(box.otherwise), change(box.follows_feedback)
        if box.nearly:
            box.nearly = (box.nearly[0], change(box.nearly[1]))
        for mistake in box.mistakes:
            mistake.feedback = change(mistake.feedback)
        for option in box.options:
            option.feedback, option.when_right = change(option.feedback), change(option.when_right)


def _incomplete(form: Form, seen: set, person: bool = False) -> list:
    """What a form that reads still lacks, by label."""
    problems = []
    if not form.text:
        problems.append("TEXT: missing.")
    if not form.solution:
        problems.append("SOLUTION: missing.")
    if not form.boxes:
        problems.append("BOX ans1: missing: one BOX for each answer.")
    names = [v.name for v in form.values] + [n for n, _ in form.computed]
    for twice in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"COMPUTED: `{twice}` is defined twice.")
    for box in form.boxes:
        where = f"BOX {box.name}"
        tags = form.text.count(f"[[input:{box.name}]]")
        if form.text and tags != 1:
            problems.append(f"TEXT: write [[{box.name}]] once, where the student answers (it is there {tags} times).")
        if box.type in CHOICES:
            if len(box.options) < 2:
                problems.append(f"{where}, OPTION: a {box.type} needs at least two OPTION lines.")
            if box.type != "checkbox" and sum(o.right == "true" for o in box.options) > 1:
                problems.append(f"{where}, OPTION: only one option of a {box.type} is right.")
        elif not box.answer and f"{where}, ANSWER" not in seen:
            problems.append(f"{where}, ANSWER: missing.")
        if not box.otherwise and not (box.options and all(o.feedback or o.right == "true" for o in box.options)):
            problems.append(f"{where}, OTHERWISE: missing: what to tell a student whose answer is wrong in another way.")
        if box.nearly and box.type not in ("checkbox",) and box.check not in FORMS + ROUNDINGS:
            box.nearly = None   # nothing to be near: the check has no form and no rounding
    placed = set(re.findall(r"\[\[input:(ans\d+)\]\]", form.text))
    for name in sorted(placed - {b.name for b in form.boxes}):
        problems.append(f"BOX {name}: missing, and TEXT has its box.")
    return problems + _undefined(form) + _follow_problems(form) + ([] if person else _misread(form))


# What a text asks a number to be rounded to, in the languages of the banks.
_FIGURES = re.compile(r"(?:significant (?:figures|digits)|cifre significative|chiffres significatifs|cifras significativas|"
                      r"algarismos significativos|signifikante\w* Stellen)", re.I)
_PLACES = re.compile(r"(?:decimal places|cifre decimali|decimali\b|chiffres apr[eè]s la virgule|d[eé]cimales|casas decimais|"
                     r"Nachkommastellen|Dezimalstellen)", re.I)


def _misread(form: Form) -> list:
    """Slips a small model makes and no engine sees: how to type a matrix that is a grid, a rounding asked and not checked."""
    problems = []
    text = _INJECTION.sub("", form.text)
    given = {v.name for v in form.values}
    used = set().union(*[names_in(m.group(2)) for m in _INJECTION.finditer(form.text)] or [set()])
    for name, expression in reversed(definitions(form)):
        if name in used:
            used |= names_in(expression)
    if given and not used & given and not any(names_in(o.text) for b in form.boxes for o in b.options if "{@" in o.text):
        problems.append("TEXT: the student never sees the values: show them, `{@a*x+b@}`, not letters.")
    needed = set().union(*[names_in(c) for b in form.boxes for c in [_model(b), *(o.text for o in b.options)]] or [set()])
    for name, expression in reversed(definitions(form)):
        if name in needed:
            needed |= names_in(expression)
    if given and not needed & given:
        problems.append("COMPUTED: no ANSWER uses the VALUES: every variant has the same right answers. Write them with the "
                        "names in VALUES, not with numbers of one variant.")
    shown = used.union(*[names_in(m.group(2)) for b in form.boxes for o in b.options for m in _INJECTION.finditer(o.text)] or [set()])
    unseen = [v.name for v in form.values if v.name in needed and v.name not in shown]
    if unseen and used & given:
        problems.append(f"TEXT: the right answers depend on {', '.join(f'`{n}`' for n in unseen)}, and the student is never told: "
                        f"show it, `{{@{unseen[0]}@}}`, or an expression made from it.")
    if any(b.type == "matrix" for b in form.boxes) and re.search(r"\bmatrix\s*\(", text):
        problems.append("TEXT: a matrix box is a grid of boxes: leave out how to type `matrix(...)`.")
    typed = [b for b in form.boxes if b.type in ("algebraic", "numerical")]
    for pattern, word, what in ((_FIGURES, "figures", "significant figures"), (_PLACES, "decimals", "decimal places")):
        if typed and pattern.search(form.text) and all(b.check in ("value", *FORMS) for b in typed):
            problems.append(f"BOX {typed[0].name}, CHECK: TEXT asks for a number of {what}, so check it: `{word} 3` with the "
                            "ANSWER not rounded (`close 0.01` when the rounding doesn't matter). NEARLY then says what the "
                            "right value with another rounding gets.")
    return problems

def names_in(code: str) -> set:
    """The names an expression uses, function calls and strings left out."""
    bare = _STRING.sub('""', code)
    return {m.group(1) for m in _WORD.finditer(bare) if not re.match(r"\s*\(", bare[m.end():])}


def definitions(form: Form) -> list:
    """[(name, expression)] of the computed values and the right answers, each after what it uses."""
    given = list(form.computed) + [(box.ta, _model(box)) for box in form.boxes]
    known, ordered, left = {n for n, _ in given}, [], list(given)
    while left:
        done = {n for n, _ in ordered}
        ready = next((entry for entry in left if not (names_in(entry[1]) & known) - done - {entry[0]}), None)
        if ready is None:
            ordered += left   # a circle: the engine says what fails
            break
        ordered.append(ready)
        left.remove(ready)
    return ordered


def _undefined(form: Form) -> list:
    """Names shown or used that nothing defines: a word of more than one letter that isn't a symbol of the answers."""
    given = {v.name for v in form.values} | {n for n, _ in form.computed} | {b.ta for b in form.boxes}
    symbols = set().union(*[names_in(b.answer) for b in form.boxes if b.answer] or [set()]) - given
    problems = []

    def look(where: str, codes: list, extra: set) -> None:
        missing = sorted({n for code in codes for n in names_in(code)
                          if n not in given | extra | _SYMBOLS and len(n) > 1})
        if missing:
            problems.append(f"{where}: {', '.join(f'`{n}`' for n in missing)} isn't defined: define it in COMPUTED, or "
                            "write the expression itself.")
    shown = lambda text: [m.group(2) for m in _INJECTION.finditer(text)]   # noqa: E731
    def reads(where: str, text: str) -> None:
        for code in shown(text):
            why = "" if "castext" in code else _code_problem(code.replace(":=", "=").lstrip("'"))
            if why:
                problems.append(f"{where}: `{{@{code}@}}`: {why}.")
    reads("TEXT", form.text)
    reads("SOLUTION", form.solution)
    look("TEXT", shown(form.text), symbols)
    look("SOLUTION", shown(form.solution), symbols)
    look("ONLY IF", form.conditions, set())
    look("COMPUTED", [e for _, e in form.computed], symbols)
    for box in form.boxes:
        answers = symbols | {b.name for b in form.boxes}
        for number, mistake in enumerate(box.mistakes, 1):
            look(f"BOX {box.name}, MISTAKE {number}", [mistake.expression], answers)
        look(f"BOX {box.name}, OPTION", [o.right for o in box.options] + [c for o in box.options for c in shown(o.text)], symbols)
        says = [box.right, box.otherwise, box.follows_feedback, *(m.feedback for m in box.mistakes),
                *(o.feedback + o.when_right for o in box.options), box.nearly[1] if box.nearly else ""]
        reads(f"BOX {box.name}, its feedback", " ".join(says))
        look(f"BOX {box.name}, its feedback", [c for text in says for c in shown(text)], answers)
    return problems


def _follow_problems(form: Form) -> list:
    problems = []
    for box in form.boxes:
        if not box.follows:
            continue
        if box.follows not in {b.name for b in form.boxes}:
            problems.append(f"BOX {box.name}, FOLLOWS: there is no {box.follows}.")
        elif not _depends(form, box, box.follows):
            problems.append(f"BOX {box.name}, ANSWER: it follows from {box.follows}, so write it with ta{box.follows[3:]} "
                            f"(the right answer to {box.follows}): code then puts the student's own answer in its place.")
    return problems


def _depends(form: Form, box: Box, earlier: str) -> list:
    """The definitions leading from the earlier box's answer to this one's, in order (this one's last); [] when none do."""
    start, reached, path = f"ta{earlier[3:]}", {f"ta{earlier[3:]}"}, []
    for name, expression in definitions(form):
        if name != start and names_in(expression) & reached:
            reached.add(name)
            path.append((name, expression))
    if box.ta not in reached:
        return []
    needed, kept = {box.ta}, []
    for name, expression in reversed(path):
        if name in needed:
            kept.append((name, expression))
            needed |= names_in(expression)
    return kept[::-1]


def _model(box: Box) -> str:
    """The Maxima of a box's right answer: a choice's is its list of options."""
    if box.type not in CHOICES:
        return box.answer
    rows = []
    for number, option in enumerate(box.options, 1):
        right = option.right if option.right in ("true", "false") else f"is({option.right})"
        shown = option.text.replace("\\", "\\\\").replace('"', "'")
        rows.append(f'[{number}, {right}, ' + (f'castext("{shown}")]' if _INJECTION.search(shown) else f'"{shown}"]'))
    listed = "[" + ", ".join(rows) + "]"
    return f"random_permutation({listed})" if box.shuffle else listed


# --- The variants -----------------------------------------------------------------------------------

def sample_rows(form: Form, count: int = SAMPLES) -> list:
    """Different rows of values VALUES allows, in a fixed order: every one when they are few. [] with nothing drawn."""
    if not form.values:
        return []
    size = 1
    for value in form.values:
        size *= len(value.items) ** ((value.shape[0] * value.shape[1]) if value.shape else 1)
    generator = random.Random(show(form.source)[:80])

    def one(value: Value) -> str:
        if not value.shape:
            return generator.choice(value.items)
        rows = ["[" + ",".join(generator.choice(value.items) for _ in range(value.shape[1])) + "]" for _ in range(value.shape[0])]
        return "matrix(" + ",".join(rows) + ")"
    if size <= count and not any(v.shape for v in form.values):
        rows = [[]]
        for value in form.values:
            rows = [row + [item] for row in rows for item in value.items]
        generator.shuffle(rows)
        return rows
    found, tries = {}, 0
    while len(found) < count and tries < count * 20:
        tries += 1
        row = [one(value) for value in form.values]
        found[tuple(row)] = row
    return list(found.values())


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def shown_after_sign(form: Form) -> list:
    """The expressions the texts show where a negative value, a sum or a 1 would print wrongly (mend_signs)."""
    found = []
    for text in _texts(form):
        for pattern in (_SIGN, _TIMES, _POWER, _COEFFICIENT):
            found += [m.group("e").strip() for m in pattern.finditer(text) if '"' not in m.group("e")]
    return [e for e in dict.fromkeys(found) if not re.search(r"\bans\d+\b", e) and not _code_problem(e)]


_ONE = re.compile(r"^\s*\{@((?:(?!@\}).)+)@\}\s*$", re.S)
_UNDONE = re.compile(r"^\s*(integrate|int|diff|limit)\s*\(")


def _injections(text: str) -> list:
    """The expressions a text shows, those the engine can compute alone."""
    found = [m.group(2).strip() for m in _INJECTION.finditer(text) if m.group(1) == "@"]
    return [e for e in dict.fromkeys(found) if '"' not in e and not re.search(r"\bans\d+\b", e) and not _code_problem(e)]


def _steps(text: str) -> list:
    """Per maths of the text, its `=` steps: [(the maths whole, [step])]."""
    out = []
    for match in _MATHS.finditer(text):
        whole = match.group(1) if match.group(1) is not None else match.group(2)
        held = re.sub(r"\{@.*?@\}", lambda m: m.group(0).replace("=", "\0"), whole, flags=re.S)
        out.append((whole, [step.replace("\0", "=") for step in held.split("=")]))
    return [(whole, steps) for whole, steps in out if len(steps) > 1]


def looks(form: Form) -> list:
    """
    What the engine is asked about the maths shown, one letter a row each (probe_code): (kind, a, b).
    "gives away": TEXT shows a, the right answer b; "reaches": one of the solution's expressions, a, comes to b
    (unreached); "same": two steps of one line print alike; "long": a is a decimal
    with many digits; "word": a name holding words; "one": a step not worked out prints 1 or 0 times something, so choose_rows takes that row last.
    """
    drawn = {v.name for v in form.values}
    asked = [("gives away", e, box.ta) for e in _injections(form.text) for box in form.boxes
             if box.type not in CHOICES and e not in drawn and not re.fullmatch(r"-?[\d./]+", e)]
    steps = [e for e in _injections(form.solution)]
    asked += [("reaches", ", ".join(f"errcatch({e})" for e in steps), box.ta) for box in form.boxes
              if steps and box.type in ("algebraic", "numerical") and box.check in ("value", "equivalent", "close", "within", *ROUNDINGS)]
    for text in _texts(form):
        for _whole, steps in _steps(text):
            alone = [m.group(1).strip() if (m := _ONE.match(step)) else "" for step in steps]
            asked += [("same", a, b) for i, a in enumerate(alone) for b in alone[i + 1:]
                      if a and b and a in _injections(text) and b in _injections(text)]
        asked += [("long", e, "") for e in _injections(text) 
                  if not re.search(r"disp|significantfigures|simp\s*=|^" + _NAME + r"\(.*,", e)]
        asked += [("word", e, "") for e in _injections(text) if re.fullmatch(_NAME, e)]
        asked += [("one", e, "") for e in _injections(text) if re.search(r"simp\s*=\s*false", e)]
    return list(dict.fromkeys(asked))


def _as_shown(e: str) -> str:
    """Maxima: an expression as the text prints it; a step not worked out (simp=false) stays so."""
    return f"block([simp:false], string({e}))" if re.search(r"simp\s*=\s*false", e) else f"string({e})"


def _asked(kind: str, a: str, b: str) -> str:
    """Maxima: true when the look finds what it looks for."""
    if kind == "long":   # a decimal, or one still holding pi
        return f'is(ssearch(".", string({a})) # false and floatnump(ev(float({a}), numer)) and slength(string({a})) > 8)'
    if kind == "word":
        return f"stringp({a})"
    if kind == "reaches":
        return (f"is(length(sublist([{a}], lambda([fp_o], fp_o # [] and errcatch(block([fp_t: fp_o[1], simp: true], "
                f'if not atom(fp_t) and op(fp_t) = "=" then fp_t: rhs(fp_t), is(algebraic_equivalence(fp_t, {b}) = true) or '
                f"is(abs(float(fp_t) - float({b})) <= 0.02*abs(float({b})) + 0.005) = true)) = [true]))) > 0)")
    if kind == "one":
        return (f'block([fp_t: sconcat(" ", {_as_shown(a)})], is(length(sublist(makelist(fp_i, fp_i, 2, slength(fp_t) - 1), '
                'lambda([fp_i], member(charat(fp_t, fp_i), ["0", "1"]) and charat(fp_t, fp_i + 1) = "*" and '
                'not member(charat(fp_t, fp_i - 1), ["0","1","2","3","4","5","6","7","8","9","."])))) > 0))')
    if kind == "gives away" and _UNDONE.match(a):
        return f"is(algebraic_equivalence({a}, {b}) = true)"
    return f"is({_as_shown(a)} = {_as_shown(b)})"


def unreached(form: Form, probe) -> list:
    """The right answers the worked solution never comes to, on most variants: a wrong step, or a result left unsaid."""
    lines = []
    for at, look in enumerate(looks(form)):
        seen = [cell[at] for cell in probe.shown.values() if at < len(cell)]
        if look[0] == "reaches" and seen and seen.count("1") * 2 < len(seen):
            lines.append(f"SOLUTION: none of its steps comes to the right answer to ans{look[2][2:]}: mend the step that is "
                         f"wrong, and end with the result, `{{@{look[2]}@}}`.")
    return lines


def mend_shown(form: Form, probe) -> list:
    """
    The texts mended by what the engine says they show (looks): an integral, a limit or a derivative given away is
    printed still to be worked out, a step printed twice is dropped, a long decimal is cut to five figures.
    The problems left for the model.
    """
    found = {}
    for at, look in enumerate(looks(form)):
        seen = [cell[at] for cell in probe.shown.values() if at < len(cell)]
        if look[0] != "reaches" and seen and (all(c == "1" for c in seen) if look[0] != "long" else "1" in seen):
            found[look] = True
    problems, long, same = [], {a for kind, a, _ in found if kind == "long"}, {(a, b) for kind, a, b in found if kind == "same"}
    words = {a for kind, a, _ in found if kind == "word"}
    for kind, shown, answer in found:
        if kind != "gives away":
            continue
        if _UNDONE.match(shown):
            form.text = _INJECTION.sub(lambda m, e=shown: "{@'" + _UNDONE.sub(lambda h: h.group(0).replace("int(", "integrate(")
                                       if h.group(1) == "int" else h.group(0), e).strip() + "@}"
                                       if m.group(2).strip() == e else m.group(0), form.text)
        else:
            problems.append(f"TEXT: `{{@{shown}@}}` shows the student the right answer to ans{answer[2:]}: STACK works it out "
                            "before showing it. Show what is given instead, or `{@ev(..., simp=false)@}`.")

    def text(body: str) -> str:
        for whole, steps in _steps(body):
            kept = list(steps)
            for i in range(len(steps) - 1):
                a = _ONE.match(steps[i])
                for j in range(len(steps) - 1, i, -1):
                    b = _ONE.match(steps[j])
                    if a and b and steps[i] in kept and (i or j == 1) and (a.group(1).strip(), b.group(1).strip()) in same:
                        kept[i] = None
                        break
            if None in kept and len([k for k in kept if k is not None]):
                body = body.replace(whole, "=".join(k for k in kept if k is not None), 1)
        for word in words:   # printed as words, not as a product of letters
            body = re.sub(r"\\\(\s*(\{@\s*" + word + r"\s*@\})\s*\\\)", r"\1", body)
        return _INJECTION.sub(lambda m: "{@significantfigures(ev(float(" + m.group(2).strip() + "), numer), 5)@}"
                              if m.group(1) == "@" and m.group(2).strip() in long else m.group(0), body)
    _each_text(form, text)
    return problems


def probe_code(form: Form, rows: list, computed_rows: int = COMPUTED_ROWS) -> str:
    """
    Maxima leaving in `fp_report` what the form gives on each row: the ones meeting the conditions, and on the
    first of those every definition, mistake and option computed, each error caught and named.
    """
    names = [v.name for v in form.values]
    computed = definitions(form)
    needed = set().union(*[names_in(c) for c in form.conditions] or [set()])
    for name, expression in reversed(computed):   # what the conditions use, and what that uses
        if name in needed:
            needed |= names_in(expression)
    everything = computed + [(f"m{b.number}_{k}", m.expression) for b in form.boxes for k, m in enumerate(b.mistakes, 1)
                             if not m.on_answer()]
    form.marks = shown_after_sign(form)
    marks = [(f"fp_s{k}", e) for k, e in enumerate(form.marks, 1)]
    binds = "".join(f"{n}: fp_r[{i}], " for i, n in enumerate(names, 1))
    local = ", ".join([*names, *(n for n, _ in everything), "fp_f: []", "fp_e"])

    def step(name: str, expression: str) -> str:
        return (f'fp_e: errcatch({expression}), if fp_e = [] then (fp_f: endcons("{name} fails", fp_f), {name}: fp_none) '
                f"else {name}: fp_e[1]")
    first = [step(n, e) for n, e in computed if n in needed]
    tests = [f'fp_e: errcatch(is({c})), if not(fp_e = [true]) then fp_f: endcons("condition {k}", fp_f)'
             for k, c in enumerate(form.conditions, 1)]
    flags, answers = [], []
    for box in form.boxes:
        if box.type in CHOICES:
            count = f"length(sublist({box.ta}, lambda([fp_o], fp_o[2] = true)))"
            flags.append(f'if not listp({box.ta}) or {count} {"= 0" if box.type == "checkbox" else "# 1"} then fp_f: endcons('
                         f'"{box.ta} has not {"a" if box.type == "checkbox" else "one"} right option", fp_f)')
            answers.append(f"simplode(map(string, map(first, sublist(sort({box.ta}), lambda([fp_o], fp_o[2] = true)))), \"+\")")
            continue
        answers.append(f"string({box.ta})")
        compared = [(f"m{box.number}_{k}", m) for k, m in enumerate(box.mistakes, 1) if not m.on_answer()]
        for at, (name, _m) in enumerate(compared):
            for other in [box.ta] + [n for n, _ in compared[:at]]:
                close = _same(box, name, other)
                flags.append(f'fp_e: errcatch({close}), if fp_e = [true] then fp_f: endcons("{name} equals {other}", fp_f)')
    signs = [f'fp_e: errcatch({_as_shown(e)}), fp_g: sconcat(fp_g, if fp_e = [] then "?" else if fp_e[1] = "1" then "1" '
             f'else if fp_e[1] = "-1" then "m" else if charat(fp_e[1], 1) = "-" then "n" else '
             f'if errcatch(not atom({e}) and op({e}) = "+") = [true] then "s" else ".")' for _n, e in marks]
    asks = [f'fp_e: errcatch({_asked(*look)}), fp_h: sconcat(fp_h, if fp_e = [true] then "1" else ".")' for look in looks(form)]
    body2 = [step(n, e) for n, e in everything] + flags + ['fp_g: ""', 'fp_h: ""'] + signs + asks
    report = 'simplode([simplode(fp_f, ", "), simplode([' + ", ".join(answers or ['""']) + '], " & "), fp_g, fp_h], "##")'
    return "\n".join([
        f"fp_rows: [{', '.join('[' + ', '.join(row) + ']' for row in rows) or '[]'}];",
        f"fp_first(fp_r) := block([{local}], {binds}{', '.join(first + tests + ['fp_f'])});",
        f"fp_full(fp_r) := block([{local}, fp_g, fp_h], {binds}{', '.join(body2 + [report])});",
        "fp_why: map(fp_first, fp_rows);",
        "fp_good: sublist(makelist(fp_k, fp_k, 1, length(fp_rows)), lambda([fp_k], fp_why[fp_k] = []));",
        'fp_bad: simplode(map(lambda([fp_w], simplode(fp_w, ", ")), firstn(sublist(fp_why, lambda([fp_w], fp_w # [])), 60)), ";;");',
        f"fp_shown: firstn(fp_good, min({computed_rows}, length(fp_good)));",
        'fp_report: sconcat(length(fp_good), "@@", fp_bad, "@@", simplode(map(lambda([fp_k], sconcat(fp_k, "##", '
        'fp_full(fp_rows[fp_k]))), fp_shown), ";;"));',
    ])


def _same(box: Box, a: str, b: str) -> str:
    """Maxima: two answers to this box that its check couldn't tell apart."""
    if box.check in ("close", "within", "figures", "decimals"):
        gap = {"close": f"{box.detail}*abs(float({b}))", "within": box.detail,
               "figures": f"10^(1-{box.detail})*abs(float({b}))/2", "decimals": f"10^(-{box.detail})/2"}[box.check]
        return f"is(abs(float({a})-float({b})) <= {gap})"
    if box.check == "antiderivative":
        return f"is(algebraic_equivalence(diff({a}, {box.detail}), diff({b}, {box.detail})) = true)"
    return f"is(algebraic_equivalence({a}, {b}) = true)"


@dataclass
class Probe:
    good: int                 # rows meeting the conditions
    rejected: dict            # why -> how many of the rows left out
    rows: list                # [(row number from 1, [what is wrong], answers, signs)]
    shown: dict = field(default_factory=dict)    # row number -> looks()'s letters, on the rows with nothing wrong


def read_probe(rendered: str) -> Optional[Probe]:
    found = re.search(r"FORMREPORT\[(.*?)\]FORMREPORT", rendered or "", re.S)
    if not found:
        return None
    parts = html.unescape(found.group(1)).strip().strip('"').split("@@", 2)
    if len(parts) < 3 or not parts[0].strip().isdigit():
        return None
    rejected = {}
    for why in filter(None, (w.strip() for part in parts[1].split(";;") for w in part.split(","))):
        rejected[why] = rejected.get(why, 0) + 1
    rows, shown = [], {}
    for entry in filter(None, parts[2].split(";;")):
        cells = entry.split("##")
        if len(cells) >= 4 and cells[0].strip().isdigit():
            rows.append((int(cells[0]), [w.strip() for w in cells[1].split(",") if w.strip()], cells[2], cells[3].strip()))
            if len(cells) > 4 and not rows[-1][1]:
                shown[rows[-1][0]] = cells[4].strip()
    return Probe(int(parts[0]), rejected, rows, shown)


_LABELS = re.compile(r"^(ta|m)(\d+)(?:_(\d+))?$")


def _label_of(name: str) -> str:
    found = _LABELS.match(name)
    if not found:
        return "COMPUTED"
    kind, box, number = found.groups()
    return f"BOX ans{box}, " + (f"MISTAKE {number}" if kind == "m" else "ANSWER")


def probe_problems(form: Form, probe: Probe, rows: list, wanted: int) -> list:
    """
    What the engine found wrong that leaving rows out can't mend, by label. Rows are left out silently: a form
    is at fault only when too few are left (fewer than `wanted`, and less than half of those computed).
    """
    names = [v.name for v in form.values]

    def shown(number: int) -> str:
        return ", ".join(f"{n} = {v}" for n, v in zip(names, rows[number - 1])) if names else "the only variant"
    if not probe.good:
        why, count = max(probe.rejected.items(), key=lambda item: item[1], default=("", 0))
        number = re.match(r"condition (\d+)", why)
        if number:
            return [f"ONLY IF: no variant meets every condition; `{form.conditions[int(number.group(1)) - 1]}` fails most "
                    f"({count} tries). Compute one value from the others in COMPUTED instead, or loosen it."]
        name = why.split(" ")[0]
        expression = dict(definitions(form)).get(name, "")
        return [f"{_label_of(name)}: `{name}`, `{expression}`, can't be computed by STACK's Maxima."]
    fine = [r for r in probe.rows if not r[1]]
    if len(fine) >= min(wanted, max(1, len(probe.rows))) or len(fine) * 2 >= len(probe.rows):
        return []
    counts = {}
    for number, whys, _answers, _signs in probe.rows:
        for why in whys[:1]:
            counts.setdefault(why, []).append(number)
    problems = []
    for why, numbers in sorted(counts.items(), key=lambda item: -len(item[1])):
        name, share = why.split(" ")[0], f"on {len(numbers)} of {len(probe.rows)} variants, e.g. {shown(numbers[0])}"
        expression = {**dict(definitions(form)), **{f"m{b.number}_{k}": m.expression for b in form.boxes
                                                  for k, m in enumerate(b.mistakes, 1)}}.get(name, "")
        if "fails" in why:
            problems.append(f"{_label_of(name)}: `{expression}` can't be computed by STACK's Maxima ({share}).")
        elif "equals" in why:
            other = why.split(" ")[-1]
            problems.append(f"{_label_of(name)}: `{expression}` equals " + ("the right answer" if other.startswith("ta") else
                            f"{_label_of(other).split(', ')[1]}") + f" {share}. Write what a student making that mistake "
                            "would really get, or leave the mistake out.")
        else:
            problems.append(f"BOX ans{name[2:]}, OPTION: not exactly one option is right {share}. Mend the `right when` conditions.")
    return problems[:4]


def choose_rows(form: Form, probe: Probe, rows: list, wanted: int) -> list:
    """
    The rows students get, [(row, signs)]: those with nothing wrong, each outcome of a choice (and each value of a
    short list, a case) in turn, different answers before repeated ones.
    """
    ones = [i for i, look in enumerate(looks(form)) if look[0] == "one"]
    clumsy = {number for number, cell in probe.shown.items() if any(cell[i:i + 1] == "1" for i in ones)}
    fine = [(rows[number - 1] if form.values else [], answers, signs)
            for number, whys, answers, signs in sorted(probe.rows, key=lambda row: row[0] in clumsy) if not whys]
    choices = [i for i, b in enumerate(form.boxes) if b.type in CHOICES]
    cases = [i for i, v in enumerate(form.values) if 1 < len(v.items) <= 4 and not v.shape]
    groups = {}
    for row, answers, signs in fine:
        cells = answers.split(" & ")
        key = tuple(cells[i] for i in choices if i < len(cells)) + (() if choices else tuple(row[i] for i in cases))
        groups.setdefault(key, []).append((row, answers, signs))
    for key, members in groups.items():
        first, again, used = [], [], set()
        for member in members:
            (again if member[1] in used else first).append(member)
            used.add(member[1])
        groups[key] = first + again
    chosen = []
    while len(chosen) < wanted and any(groups.values()):
        for members in groups.values():
            if members and len(chosen) < wanted:
                chosen.append(members.pop(0))
    return [(row, signs) for row, _answers, signs in chosen]


# --- Signs shown rightly ----------------------------------------------------------------------------

_E = r"\{@\s*(?P<e>(?:(?!@\}).)+?)\s*@\}"
_SIGN = re.compile(r"(?P<sign>[-+])\s*" + _E)
_TIMES = re.compile(r"(?P<sign>\\cdot|\\times|·|×)\s*" + _E)
_POWER = re.compile(r"(?<!_)(?<!_\{)" + _E + r"(?P<power>\s*\^)")
_COEFFICIENT = re.compile(_E + r"(?P<letter>[xyzuvwtnk](?![A-Za-z])|\\(?:sin|cos|tan|ln|log|sqrt|lambda|theta)\b)")


def _texts(form: Form) -> list:
    return [form.text, form.solution] + [t for b in form.boxes for t in
                                         [b.right, b.otherwise, b.follows_feedback, *(m.feedback for m in b.mistakes)]]


def mend_signs(text: str, signs: dict) -> str:
    """
    The text with a value after a sign, a times or before a power shown rightly on every variant. `signs` maps an
    expression to what the chosen rows give for it: n negative, m minus one, 1, s a sum, `.` anything else.
    """
    def branch(match: re.Match, mended: str, sums: bool = False) -> str:
        e = match.group("e").strip()
        marks = set(signs.get(e, ""))
        if '"' in e or "'" in e or not marks & set("nm" + ("s" if sums else "")):
            return match.group(0)
        if marks <= set("nm") or (sums and "s" in marks):
            return mended
        return f"[[if test='is(charat(string({e}),1)=\"-\")']]{mended}[[else]]{match.group(0)}[[/if]]"

    def sign(match: re.Match) -> str:
        e = match.group("e").strip()
        if re.search(r"simp\s*=\s*false", e):   # a step not worked out: its own signs stay, in brackets
            return branch(match, match.group("sign") + " \\left({@" + e + "@}\\right)", sums=match.group("sign") == "-")
        return (branch(match, "- \\left({@" + e + "@}\\right)", sums=True) if match.group("sign") == "-"
                else branch(match, "- {@-(" + e + ")@}"))

    def times(match: re.Match) -> str:
        return branch(match, match.group("sign") + " \\left({@" + match.group("e").strip() + "@}\\right)", sums=True)

    def power(match: re.Match) -> str:
        return branch(match, "\\left({@" + match.group("e").strip() + "@}\\right)" + match.group("power"), sums=True)

    def coefficient(match: re.Match) -> str:
        e, marks, letter = match.group("e").strip(), set(signs.get(match.group("e").strip(), "")), match.group("letter")
        if not marks & {"1", "m"} or '"' in e:
            return match.group(0)
        return (f'[[if test="is(({e})=1)"]]{letter}[[elif test="is(({e})=-1)"]]-{letter}[[else]]{match.group(0)}[[/if]]')
    # One mend a spot: a coefficient after a sign keeps its sign's mend, which matters more.
    text = _SIGN.sub(sign, text)
    text = _outside_ifs(text, lambda part: _TIMES.sub(times, part))
    text = _outside_ifs(text, lambda part: _POWER.sub(power, part))
    return _outside_ifs(text, lambda part: _COEFFICIENT.sub(coefficient, part))


def _outside_ifs(text: str, mend) -> str:
    parts = re.split(r"(\[\[if\b.*?\[\[/if\]\])", text, flags=re.S)
    return "".join(part if part.startswith("[[if") else mend(part) for part in parts)


# --- The question -----------------------------------------------------------------------------------

def _one_line(text: str) -> str:
    return " ".join((text or "").split())


def _places(form: Form, text: str) -> str:
    """A value drawn in decimals, shown alone, printed with its places: 0.20, not 1/5."""
    for value in form.values:
        if value.places:
            shown = f"dispdp({value.name}, {value.places})"
            text = re.sub(r"\{@\s*" + value.name + r"\s*@\}", "{@" + shown + "@}", text)
            # In a step not worked out too: 1.99/9.81, not (199/100)/9.81.
            text = re.sub(r"\{@(?:(?!@\}).)*simp\s*=\s*false(?:(?!@\}).)*@\}",
                          lambda m: re.sub(rf"(?<![\w%(]){value.name}(?!\w)|(?<=(?<!dispdp)\(){value.name}(?!\w)", shown, m.group(0)), text)
    return text


def _own_values(form: Form, text: str) -> str:
    """`Subtract \\(b\\)` said to a student who sees -5, not b: the value, unless the letter is in the question or in a formula here."""
    maths = " ".join(m.group(1) or m.group(2) or "" for m in _MATHS.finditer(_INJECTION.sub("", form.text)))
    for name in [v.name for v in form.values] + [n for n, _ in form.computed]:
        letter = re.compile(rf"(?<![A-Za-z\\]){name}(?![A-Za-z])")
        alone = re.compile(rf"\\\(\s*{name}\s*\\\)")
        if len(name) != 1 or letter.search(maths) or not alone.search(text):
            continue
        rest = " ".join(m.group(1) or m.group(2) or "" for m in _MATHS.finditer(alone.sub("", _INJECTION.sub("", text))))
        if not letter.search(rest):
            text = alone.sub(r"\\({@" + name + r"@}\\)", text)
    return text


def _rounded(form: Form, text: str) -> str:
    """An answer marked on its digits, shown with them: 2.80, not 14/5."""
    for box in form.boxes:
        if box.check in ROUNDINGS:
            for shown in {box.answer, box.ta}:
                text = re.sub(r"\{@\s*" + re.escape(shown) + r"\s*@\}", lambda m: "{@" + _typed(box, box.ta) + "@}", text)
    return text


_LEAKS = re.compile(r"\{@(?:(?!@\}).)*\b(?:sin|cos|tan|sec|csc|cot|sinh|cosh|tanh|asin|acos|atan|log|ln|exp|sqrt|abs)\s*\("
                    r"(?:(?!@\}).)*simp\s*=\s*false(?:(?!@\}).)*@\}", re.S)


def _simplified(text: str) -> str:
    """
    STACK (4.15, tried 2026-12-29) prints everything after an unsimplified sin, log, sqrt... in the same text
    unsimplified too: `-5+3` for `{@A+B@}`. So what follows one is told to simplify.
    """
    first = _LEAKS.search(text)
    if not first:
        return text
    return text[:first.end()] + _INJECTION.sub(
        lambda m: m.group(0) if m.group(1) != "@" or re.search(r"\bsimp\b|disp|castext", m.group(2))
        else "{@ev(" + m.group(2).strip() + ", simp)@}", text[first.end():])


def _decimal_comma(form: Form) -> bool:
    """The question writes its decimals with a comma: 9{,}81, or says so."""
    return bool(re.search(r"\d\{,\}\d|\bvirgola\b|\bvirgule\b|decimal comma|coma decimal|\bKomma\b|v[ií]rgula", form.text, re.I))


class _Rows(VariantRows):
    """The variants as the question holds them: chosen by code from what the form allows."""

    def block(self) -> str:
        about = [f"/* STACKER variants: {self.count}, one per row; variant k is row k. Chosen by code from the values allowed:"]
        about += [f"   {line}" for line in self.fixes]
        if self.conditions:
            about.append("   Every row meets: " + "; ".join(check for check, _why in self.conditions) + ".")
        comment = "\n".join(about).replace("*/", "* /") + " */"
        listed = ",\n  ".join("[" + ", ".join(row) + "]" for row in self.rows)
        return "\n".join([comment, f"sv_rows: [\n  {listed}\n];", f"{INDEX}: 1 + mod(stack_seed - 1, {self.count});"]
                         + self.bindings())


def variables(form: Form, chosen: list) -> str:
    """The question variables: the variants, what is computed, the right answers, the mistakes."""
    lines = []
    if form.values:
        lines.append(_Rows([v.name for v in form.values], [row for row, _ in chosen],
                           fixes=[f"{v.name}: {v.spec}" for v in form.values],
                           conditions=[(c, "") for c in form.conditions]).block())
    lines += [f"{name}: {expression};" for name, expression in definitions(form)]
    for box in form.boxes:
        lines += [f"m{box.number}_{k}: {m.expression};" for k, m in enumerate(box.mistakes, 1) if not m.on_answer()]
    return "\n".join(lines)


def _follow_code(form: Form, box: Box) -> str:
    """Feedback variables: `fw_ok`, true when the answer is right from the student's own earlier answer."""
    path = _depends(form, box, box.follows)
    renamed = {f"ta{box.follows[3:]}": box.follows, **{name: f"fw_{name}" for name, _ in path}}
    steps = [f"fw_{name}: " + _WORD.sub(lambda m: renamed.get(m.group(1), m.group(1)), expression)
             for name, expression in path if name != box.ta or box.type not in CHOICES]
    if box.type in CHOICES:
        rights = [_WORD.sub(lambda m: renamed.get(m.group(1), m.group(1)), o.right) for o in box.options]
        listed = "[" + ", ".join(r if r in ("true", "false") else f"is({r})" for r in rights) + "]"
        same = (f"is(setify({box.name}) = setify(sublist(makelist(fw_k, fw_k, 1, {len(rights)}), lambda([fw_k], {listed}[fw_k] = true))))"
                if box.type == "checkbox" else f"is({listed}[{box.name}] = true)")
    else:
        same = _same(box, box.name, f"fw_{box.ta}")
    local = ", ".join(["fw_e"] + [f"fw_{name}" for name, _ in path])
    return f"fw_ok: block([{local}], fw_e: errcatch(({', '.join(steps + [same])})), is(fw_e = [true]));"


def _follow_test(form: Form, box: Box) -> Optional[tuple]:
    """(a wrong earlier answer, this box's answer worked out from it) in Maxima, for a test case; None for a choice."""
    earlier = next((b for b in form.boxes if b.name == box.follows), None)
    if earlier is None or box.type in CHOICES or earlier.type not in ("algebraic", "numerical") or earlier.check != "value":
        return None
    wrong = f"({earlier.ta}+1)"
    known = {earlier.ta: wrong}
    for name, expression in _depends(form, box, box.follows):
        known[name] = "(" + _WORD.sub(lambda m: known.get(m.group(1), m.group(1)), expression) + ")"
    if len(known[box.ta]) > 1500:
        return None
    # A matrix or a rounded answer keeps the way it is typed; no test where the wrong answer breaks the next (a zero below).
    return wrong, f"ev({_typed(box, known[box.ta])}, simp)" if box.check not in ROUNDINGS else _typed(box, known[box.ta])


def _form_test(form: Form, box: Box, numeric: bool) -> list:
    """The node that looks at the form of an answer already found equal to the right one."""
    if box.check == "lowest terms" and numeric and not _IRRATIONAL.search(
            " ".join([box.answer, *(e for _n, e in form.computed), *(v.spec for v in form.values)])):
        # A plain fraction: LowestTerms lets a sum left undone through, (5-2)/4 for 3/4 (2026-12-29).
        return ["TEST: EqualComAss", f"TANS: {box.ta}"]
    return [f"TEST: {CHECKS[box.check][0]}", f"TANS: {box.ta}"]


def _tree(form: Form, box: Box, numeric: bool = False) -> tuple:
    """(the PRT's lines, {mistake number: node}): right; right from the earlier answer; each mistake; nearly; otherwise."""
    test, _detail = CHECKS[box.check]
    choice = box.type in CHOICES
    before, nodes = [], []
    model = f"mcq_correct({box.ta})" if box.type == "checkbox" else f"first(mcq_correct({box.ta}))" if choice else box.ta

    def compared(value: str) -> list:
        return [f"SANS: setify({box.name})", f"TANS: setify({value})"] if box.type == "checkbox" else [f"TANS: {value}"]
    quiet = ["QUIET: 1"] if box.type == "matrix" else []
    if choice or test == "AlgEquiv" or test in FORM_ONLY:
        right = compared(model)
    elif test == "flag":
        before.append(f"fb_ok: is(errcatch(is({box.detail})) = [true]);")
        right = ["SANS: fb_ok", "TANS: true"]
    else:
        right = [f"TEST: {test}"] + ([f"TESTOPTIONS: {box.detail}"] if box.detail else []) + [f"TANS: {box.ta}"]
    picked = "" if box.type == "checkbox" else _by_option(box, lambda option: option.when_right)
    nodes.append(("Is the answer right?", right, "1", picked or box.right))
    if box.follows:
        before.append(_follow_code(form, box))
        nodes.append((f"Right from the student's own {box.follows}?", ["SANS: fw_ok", "TANS: true"], "1",
                      picked + box.follows_feedback))
    at = {}
    for number, mistake in enumerate(box.mistakes, 1):
        at[number] = len(nodes)
        if mistake.on_answer():
            before.append(f"fb_m{number}: is(errcatch(is({mistake.expression})) = [true]);")
            how = [f"SANS: fb_m{number}", "TANS: true"]
        elif test.startswith("Num"):
            # A mistake is caught by value, whatever its rounding.
            how = [f"TEST: {'NumAbsolute' if test == 'NumAbsolute' else 'NumRelative'}",
                   f"TESTOPTIONS: {box.detail if box.check in ('close', 'within') else 0.005}", f"TANS: m{box.number}_{number}"]
        else:
            how = compared(f"m{box.number}_{number}") + quiet
        nodes.append((f"Mistake {number}", how, mistake.score, mistake.feedback))
    if box.nearly and test not in FORM_ONLY:
        score, feedback = box.nearly
        if box.type == "checkbox":
            before.append(f"fb_off: length(symmdifference(setify({box.name}), setify({model})));")
            how = ["SANS: fb_off", "TANS: 1"]
        elif box.check in ROUNDINGS:
            rounded = (f"significantfigures({box.ta}, fb_k)" if box.check == "figures" else f"round({box.ta}*10^fb_k)/10^fb_k")
            before.append(f"fb_near: is(errcatch(some(lambda([fb_k], is(abs(float({box.name})-float({rounded})) < "
                          f"abs(float({box.ta}))/10^10)), [1,2,3,4,5,6,7,8])) = [true]);")
            how = ["SANS: fb_near", "TANS: true"]
        else:
            how = [f"TANS: {box.ta}"]
        nodes.append(("Right but for its form, its rounding or one tick?", how, score, feedback))
    otherwise = box.otherwise
    if choice:
        otherwise = _options_feedback(box) + otherwise
    lines = [f"PRT prt_{box.name}:"] + (["FEEDBACKVARIABLES:"] + before if before else [])
    for number, (what, how, score, feedback) in enumerate(nodes):
        if number == 0 and test in FORM_ONLY:
            lines += ["NODE 0:", "DESCRIPTION: Is the value right?", *how, "TRUESCORE: 1", f"TRUENEXT: {len(nodes)}"]
            lines += ["FALSENEXT: 1"] if len(nodes) > 1 else ["FALSESCORE: 0", f"FALSEFEEDBACK: {_one_line(otherwise)}"]
            continue
        lines += [f"NODE {number}:", f"DESCRIPTION: {what}", *how, f"TRUESCORE: {score}"]
        if feedback:
            lines.append(f"TRUEFEEDBACK: {_one_line(feedback)}")
        lines += ([f"FALSENEXT: {number + 1}"] if number + 1 < len(nodes)
                  else ["FALSESCORE: 0", f"FALSEFEEDBACK: {_one_line(otherwise)}"])
    if test in FORM_ONLY:
        score, feedback = box.nearly or ("0", otherwise)
        lines += [f"NODE {len(nodes)}:", "DESCRIPTION: Is it written as asked?", *_form_test(form, box, numeric), "TRUESCORE: 1"]
        lines += [f"TRUEFEEDBACK: {_one_line(box.right)}"] if box.right else []
        lines += [f"FALSESCORE: {score}", f"FALSEFEEDBACK: {_one_line(feedback)}"]
    return lines, at


def _by_option(box: Box, says) -> str:
    """One block for each option of a radio or a dropdown with something to say when it is the one picked."""
    return " ".join(f'[[if test="is({box.name}={number})"]]{says(option)}[[/if]]'
                    for number, option in enumerate(box.options, 1) if says(option))


def _options_feedback(box: Box) -> str:
    """What each option picked wrongly (or, in a checkbox, missed) says, one block an option."""
    if box.type != "checkbox":
        said = _by_option(box, lambda option: option.feedback)
    else:
        said = " ".join(f'[[if test="is(member({number},{box.name}) # member({number},mcq_correct({box.ta})))"]]{option.feedback}[[/if]]'
                        for number, option in enumerate(box.options, 1) if option.feedback)
    return said + (" " if said else "")


_NUMBERS_ONLY = ('validate_numeric(ex) := if listofvars(ex) = [] and freeof(%i, ev(ex, simp)) then "" '
                 'else "Enter real numbers only: no letters and no i.";')


def _input(form: Form, box: Box, numeric: bool) -> str:
    lines = [f"INPUT {box.name}:", f"TYPE: {box.type}", f"TANS: {_typed(box, box.ta) if box.check in ROUNDINGS else box.ta}"]
    if box.type in CHOICES:
        return "\n".join(lines + ["SHOWVALIDATION: 0", "MUSTVERIFY: 0"])
    if box.type == "matrix" and numeric:
        lines.append("OPTIONS: validator:validate_numeric")
    if box.decimals or box.check in ("close", "within", "figures", "decimals"):
        lines.append("FORBIDFLOAT: 0")
    if box.type == "algebraic":
        lines.append("BOXSIZE: 20")
    forbid = [w for w in box.forbid.split(",") if w]
    if box.type == "numerical":
        forbid += [w for w in ("inf", "minf", "infinity", "und", "ind") if w not in forbid]
    if forbid:
        lines.append(f"FORBIDWORDS: {','.join(forbid)}")
    return "\n".join(lines)


def _typed(box: Box, value: str) -> str:
    """A value as a test case types it: rounded as the check counts its digits."""
    if box.check in ROUNDINGS:
        shown = "dispsf" if box.check == "figures" else "dispdp"
        return f"{shown}({value}, {box.detail})"
    return f"float({value})" if box.check in ("close", "within") else value


def fields(form: Form, chosen: list, numeric: Optional[set] = None, follow_tests: bool = True) -> str:
    """The question in the fields format (agents/author_fields.py), on the chosen rows ([(row, signs)])."""
    signs = {e: "".join(row_signs[i] for _row, row_signs in chosen if i < len(row_signs)) for i, e in enumerate(form.marks)}

    def text(body: str) -> str:
        return _simplified(_places(form, _rounded(form, mend_signs(_own_values(form, body), signs))))
    numeric = numeric or set()
    code = variables(form, chosen)
    if any(b.type == "matrix" and b.name in numeric for b in form.boxes):
        code += "\n" + _NUMBERS_ONLY
    parts = [f"QUESTIONTEXT:\n{text(form.text)}", f"QUESTIONVARIABLES:\n{code}", f"GENERALFEEDBACK:\n{text(form.solution)}"]
    if form.values:
        parts.append(f"QUESTIONNOTE:\nrow {{@{INDEX}@}}: " + ", ".join(
            _places(form, f"\\({v.name} = {{@{v.name}@}}\\)") for v in form.values))
    settings = form.settings.strip()
    if _decimal_comma(form) and "decimals" not in settings.lower():
        settings = f"{settings}\nDECIMALS: ,".strip()
    if settings:
        parts.append(f"SETTINGS:\n{settings}")
    parts += [_input(form, box, box.name in numeric) for box in form.boxes]
    tests, model = [], {}
    for box in form.boxes:
        right = (f"first(mcq_correct({box.ta}))" if box.type in ("radio", "dropdown") else
                 f"mcq_correct({box.ta})" if box.type == "checkbox" else _typed(box, box.ta))
        model[box.name] = right
    tests.append(["The model answers", model, {}])
    trees = []
    for box in form.boxes:
        lines, at = _tree(form, box, box.name in numeric)
        trees.append("\n".join(text(line) if "FEEDBACK:" in line else line for line in lines))
        last = len([line for line in lines if line.startswith("NODE ")]) - 1
        tests[0][2][f"prt_{box.name}"] = f"NODE{last if CHECKS[box.check][0] in FORM_ONLY else 0}-T" if last else "T"
        for number, mistake in enumerate(box.mistakes, 1):
            if not mistake.on_answer():
                value = f"m{box.number}_{number}"
                typed = f"float({value})" if CHECKS[box.check][0].startswith("Num") else value
                tests.append([f"Mistake {number} on {box.name}: {_one_line(mistake.expression)[:60]}",
                              {**model, box.name: typed}, {f"prt_{box.name}": f"NODE{at[number]}-T"}])
        test = _follow_test(form, box) if follow_tests else None
        if test:
            typed, own = test
            tests.append([f"Right from a wrong {box.follows}", {**model, box.follows: typed, box.name: own},
                          {f"prt_{box.name}": "NODE1-T"}])
    parts += trees
    for number, (what, inputs, expected) in enumerate(tests, 1):
        parts.append("\n".join([f"QTEST {number}:", f"DESCRIPTION: {what}"]
                               + [f"INPUT {name}: {value}" for name, value in inputs.items()]
                               + [f"EXPECT {tree}: {outcome}" for tree, outcome in expected.items()]))
    return "\n\n".join(parts) + "\n"
