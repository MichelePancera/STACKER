"""
The plan's Maxima checked before anything is built (Michele, 2026-11-05: "fai pure i passi che proponi",
after the planner bench's plans, read by hand, showed `rand(-3,3)`, names never drawn, words inside an
expression and a mistake that was the answer itself; PROJECT_LOG.md, that evening).

WHAT IS CHECKED, for what the drafter wrote (the teacher's own rows are theirs and are not sent back):
- *the draws*: each PARAMETER row read into Maxima where it is written in the plan's vocabulary
  ("integer -6..6, not 0", "one of 2, 3, 5", "integer 2..10 step 2", or Maxima itself); one in other words
  ("a 2x2 matrix with small entries") is named, so the drafter writes it checkably;
- *the names*: every name the right answers and the mistakes use is drawn, a function, or a one-letter
  variable of the question (x, n, t); words inside an expression are named;
- *the engine*: on a few draws (agents/maxima_eval.py's frame, the local STACK engine) the draws, each right
  answer and each mistake compute, and no mistake has the right answer's value on every draw.

Each problem is one line with its field's key, as agents/plan_form.py's problems() gives them, so the
drafter's retry names only its own rows. An engine that can't be reached checks nothing and says nothing:
the build's own checks come later anyway.
"""

import re
from typing import Optional

from agents.plan_form import ASSISTANT, CHOICE_BOXES, EXAMPLE, PlanForm, box_key, key_bits

# Draws in the plan's vocabulary -> Maxima. The forms the drafter is told (DRAW_FORMS), and the ones it
# wrote on the bench of 2026-11-05 that have one reading: "not r1" (another value), "multiple of 5 from 10
# to 60", "integer in {-3,-2,2,3}", "3×3 matrix of integers -5..5", "one of 2, 3, 4, not f2".
DRAW_FORMS = ("`integer A..B`", "`integer A..B, not C, D`", "`integer A..B step S`", "`decimal A..B step S`",
              "`one of 2, 3, 5`", "`N×M matrix of integers A..B`", "or Maxima")
_NUMBER = r"(-?\d+(?:\.\d+)?)"
_RANGE = rf"(?:from\s*)?{_NUMBER}\s*(?:\.\.|to|–)\s*{_NUMBER}"
_INTEGER_RANGE = re.compile(rf"^(?:a |an )?(non-?zero )?(?:integer|whole number)s?\s*{_RANGE}"
                            rf"(?:\s*,?\s*step\s*{_NUMBER})?(?:\s*,?\s*not(?: equal(?: to)?)?\s*([-\w.,\s]+?))?\s*$", re.I)
_DECIMAL_RANGE = re.compile(rf"^(?:a )?decimals?\s*{_RANGE}\s*,?\s*step\s*{_NUMBER}$", re.I)
_MULTIPLE = re.compile(rf"^(?:a )?multiples? of\s*{_NUMBER}\s*{_RANGE}$", re.I)
_SET = re.compile(r"^(?:an? )?(?:integer|value|number)s? in\s*\{([^{}]+)\}$", re.I)
_ONE_OF = re.compile(r"^one of\s+(.+?)(?:\s*,?\s*not(?: equal(?: to)?)?\s+([\w.]+))?$", re.I)
_MATRIX = re.compile(rf"^(?:an? )?(\d+)\s*[×x]\s*(\d+)\s*(?:integer )?matri(?:x|ces)\s*(?:of integers|with (?:integer )?entries|,\s*entries(?: integer)?)?\s*{_RANGE}", re.I)
_FIXED = re.compile(rf"^(?:fixed\s*)?{_NUMBER}$", re.I)
_MAXIMA_CHARACTERS = re.compile(r"""^[A-Za-z0-9_%.,;:+\-*/^()\[\]{}=#<>'"!\s]+$""")
# A comment in brackets at the end, "(roof height in m)": after a space and holding words, so `rand(-3,3)` stays.
_PARENTHETICAL = re.compile(r"\s+\([^()]*[A-Za-z]{2,}[^()]*\)\s*$")
_COMMENT = re.compile(r"\s+[—–]\s+.*$|\s*;.*$")
# Names an expression may use without drawing them: Maxima's constants, keywords and the question's variables.
_CONSTANTS = {"%pi", "%e", "%i", "pi", "e", "inf", "minf", "true", "false", "und", "infinity",
              "EMPTYANSWER"}   # STACK's own: a box left blank on purpose
_KEYWORDS = {"if", "then", "else", "elseif", "and", "or", "not", "do", "for", "thru", "while", "unless", "step", "in"}
_IDENTIFIER = re.compile(r"(?<![A-Za-z0-9_%])(%?[A-Za-z][A-Za-z0-9_]*)(\s*\()?")
_WORDS = re.compile(r"\b[A-Za-z]{2,}\s+[A-Za-z]{2,}\b")   # "coprime to m": two-letter words count too
# Engine calls: one render per draw, every expression of the plan in one list.
CHECK_SEEDS = (1, 2, 3)


def _has_words(text: str) -> bool:
    """A run of two words that aren't Maxima keywords: prose inside an expression."""
    code = re.sub(r'"(?:\\.|[^"\\])*"', " ", text or "")
    return any(not ({a.lower(), b.lower()} & _KEYWORDS) for a, b in
               (m.group(0).split() for m in _WORDS.finditer(code)))


def draw_code(draw: str) -> Optional[str]:
    """The Maxima for one draw written in the plan's vocabulary, or None when it is in other words."""
    text = _PARENTHETICAL.sub("", draw.strip()).strip().rstrip(".")
    # `Maxima: (m*g)/k` (round 4 on the bench, B73): the label off, the Maxima read.
    text = re.sub(r"^maxima\s*:\s*", "", text, flags=re.I)
    for attempt in (_COMMENT.sub("", text).strip(), text):
        code = _one_draw(attempt)
        if code is not None:
            return code
    # A readable head and its constraints after a comma ("2×2 matrix, entries -5..5, at most one zero"):
    # the head is drawn for the check; the constraints stay the plan's words for the build.
    head = _MATRIX.match(text)
    return _matrix(head) if head else None


def _one_draw(text: str) -> Optional[str]:
    match = _INTEGER_RANGE.match(text)
    if match:
        nonzero, low, high, step, excluded = match.groups()
        banned = [x.strip() for x in (excluded or "").replace(" and ", ",").split(",") if x.strip()]
        if nonzero and "0" not in banned:
            banned.append("0")
        if step:
            return f"rand_with_step({low},{high},{step})"
        if banned:
            return f"rand_with_prohib({low},{high},[{','.join(banned)}])"
        return f"rand_with_step({low},{high},1)"
    match = _DECIMAL_RANGE.match(text)
    if match:
        return f"rand_with_step({match.group(1)},{match.group(2)},{match.group(3)})"
    match = _MULTIPLE.match(text)
    if match:
        step, low, high = match.groups()
        return f"rand_with_step({low},{high},{step})"
    match = _SET.match(text)
    if match:
        return f"rand([{match.group(1).strip()}])"
    match = _MATRIX.match(text)
    if match and match.end() == len(text):
        return _matrix(match)
    match = _ONE_OF.match(text)
    if match:
        options = [o.strip() for o in re.split(r",|\bor\b", match.group(1)) if o.strip()]
        if options and all(re.match(r"^[-\w.%/*^()+]+$", o) for o in options):
            listed = f"[{','.join(options)}]"
            return f"rand(delete({match.group(2)},{listed}))" if match.group(2) else f"rand({listed})"
        return None
    match = _FIXED.match(text)
    if match:
        return match.group(1)
    # Maxima itself: no prose, and nothing but what Maxima reads (a set {a,b}, an if, a bare name: an alias).
    if not _has_words(text) and _MAXIMA_CHARACTERS.match(text):
        return text
    return None


def _matrix(match) -> str:
    rows, columns, low, high = match.group(1), match.group(2), match.group(3), match.group(4)
    return f"apply(matrix, makelist(makelist(rand_with_step({low},{high},1), j, 1, {columns}), i, 1, {rows}))"


def _names(expression: str) -> tuple:
    """(names used as values, names called as functions) in a Maxima expression; strings left out."""
    code = re.sub(r'"(?:\\.|[^"\\])*"', " ", expression or "")
    values, calls = set(), set()
    for name, call in _IDENTIFIER.findall(code):
        (calls if call else values).add(name)
    return values, calls


def _drafted(form: PlanForm, key: str) -> bool:
    """Whether an assistant or an example wrote this field: the teacher's own words are never sent back."""
    return form.origin.get(key, "").startswith((ASSISTANT, EXAMPLE))


def _expressions(form: PlanForm) -> list:
    """[(key, label, expression)] for every drafted right answer and mistake that should be Maxima."""
    found = []
    for part in form.parts:
        for box in part.boxes:
            if box.kind.lower() in CHOICE_BOXES:
                continue   # a choice's answer is an option; its grading is code's
            whose = f"part {part.number}'s" + (f" box {box.name}:" if len(part.boxes) > 1 else "")
            answer_key, mistakes_key = box_key(part.number, "ANSWER", box.name), box_key(part.number, "MISTAKES", box.name)
            if box.answer and _drafted(form, answer_key):
                found.append((answer_key, f"{whose} right answer", box.answer))
            if _drafted(form, mistakes_key):
                for index, mistake in enumerate(box.mistakes, 1):
                    found.append((mistakes_key, f"{whose} mistake {index}", mistake.expression))
    return found


def name_problems(form: PlanForm) -> list:
    """(key, what) for each drafted draw in other words, word run inside an expression, or name never drawn."""
    found = []
    drawn = {p.name for p in form.parameters}
    for parameter in form.parameters:
        key = f"PARAMETER {parameter.name}"
        if _drafted(form, key) and draw_code(parameter.draw) is None:
            found.append((key, f"`{parameter.name} | {parameter.draw[:90]}` isn't a draw code can read: write it as "
                               f"{', '.join(DRAW_FORMS)}; a condition between values goes in CASES"))
    from agents.maxima_tidy import SETTINGS
    from agents.stack_forbidden_names import KNOWN_FUNCTIONS
    for key, label, expression in _expressions(form):
        if _has_words(expression):
            found.append((key, f"{label} `{expression[:80]}` has words in it: write the expression alone (words go "
                               f"in the hint)"))
            continue
        values, _calls = _names(expression)
        # Maxima's settings are flags an expression may name (`ev(A.B, simp)`, round 4 on the bench, B67).
        missing = sorted(n for n in values if n not in drawn and len(n.lstrip("%")) > 1 and n not in _CONSTANTS
                         and n not in _KEYWORDS and n not in KNOWN_FUNCTIONS and n not in SETTINGS)
        if missing:
            found.append((key, f"{label} uses {', '.join(f'`{n}`' for n in missing)}, which the plan never draws: "
                               f"add a PARAMETER row for each, or write it from the values drawn"))
    return found


def _variables(form: PlanForm) -> tuple:
    """(the draws as question variables, in the plan's order; the names that couldn't be written)."""
    lines, skipped = [], []
    for parameter in form.parameters:
        code = draw_code(parameter.draw)
        if code is None:
            skipped.append(parameter.name)
        else:
            lines.append(f"{parameter.name}: {code};")
    return "\n".join(lines), skipped


def engine_problems(form: PlanForm, client) -> list:
    """
    (key, what) for what the engine refuses: the draws, a right answer or a mistake that doesn't compute, and
    a mistake equal to its right answer on every draw. Only what uses nothing left unread. Never raises.
    """
    if client is None:
        return []
    from agents.maxima_eval import _one
    code, skipped = _variables(form)
    drawn = {p.name for p in form.parameters}
    checkable = [(key, label, e) for key, label, e in _expressions(form) if not (_names(e)[0] & set(skipped))
                 and not _has_words(e) and _names(e)[0] <= drawn | _CONSTANTS | _KEYWORDS | _one_letter(_names(e)[0])]
    if not code.strip() and not checkable:
        return []
    listed = "[" + ", ".join(f"({e})" for _k, _l, e in checkable) + "]" if checkable else "true"
    values = []
    for seed in CHECK_SEEDS:
        result, status = _one(client, code, listed, seed)
        if status == "unreachable":
            return []
        if status == "timeout":
            return [("PARAMETER " + form.parameters[0].name if form.parameters else checkable[0][0],
                     "the plan's values and answers took the engine too long to compute: use smaller values")]
        if result.startswith("error:"):
            return _locate(form, client, code, checkable, result)
        values.append(result)
    found = []
    by_box = {}
    for position, (key, label, expression) in enumerate(checkable):
        number, _sub, name = key_bits(key)
        by_box.setdefault((number, name), []).append((position, key, label))
    for items in by_box.values():
        answer = next((p for p, k, _l in items if key_bits(k)[1] == "ANSWER"), None)
        if answer is None:
            continue
        for position, key, label in items:
            if position != answer and all(_item(v, position) == _item(v, answer) for v in values):
                found.append((key, f"{label} has the right answer's value on every draw: it is the answer itself, "
                                   f"written another way"))
    return found


def _locate(form: PlanForm, client, code: str, checkable: list, error: str) -> list:
    """Which expression the engine refused, each tried alone on the first draw; the draws themselves first."""
    from agents.maxima_eval import _one
    result, _status = _one(client, code, "true", CHECK_SEEDS[0])
    if result.startswith("error:"):
        key = f"PARAMETER {form.parameters[0].name}" if form.parameters else "GOAL"
        return [(key, f"the values drawn don't compute on the engine: {result[6:].strip()}")]
    for key, label, expression in checkable:
        result, _status = _one(client, code, expression, CHECK_SEEDS[0])
        if result.startswith("error:"):
            return [(key, f"{label} `{expression[:80]}` doesn't compute on the engine: {result[6:].strip()}")]
    return [(checkable[0][0] if checkable else "GOAL", f"the plan's expressions don't compute together: {error[6:].strip()}")]


def _one_letter(names: set) -> set:
    """The one-letter names among `names`: the question's variables (x, n, t), left free on the engine."""
    return {n for n in names if len(n.lstrip("%")) == 1}


def _item(listed: str, position: int) -> str:
    """The `position`th value of a list the engine printed, `[a, b, c]`, split at its top-level commas."""
    text = listed.strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    items, depth, current = [], 0, ""
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            items.append(current.strip())
            current = ""
        else:
            current += ch
    items.append(current.strip())
    return items[position] if position < len(items) else ""


def check(form: PlanForm, client=None) -> list:
    """Every problem above: the names first (free), then the engine's (when one answers)."""
    found = name_problems(form)
    flagged = {key for key, _what in found}
    if client is not None:
        found += [(key, what) for key, what in engine_problems(form, client) if key not in flagged]
    return found
