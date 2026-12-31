"""
Tidy the CASText a model wrote (the question text, the feedback, the worked
solution), before STACK reads it (2026-11-02; docs/small_steps_pipeline.md
§6). A code tool: it belongs to no pipeline; a pipeline turns it on in its
file ("tools", agents/code_tools.py).

WHY. On the Small steps bench (2026-11-02, Haiku) two slips of the text
author cost free retries or whole rounds:
- the question text without `[[feedback:prt_ans1]]` (or without the
  validation tag): the format check sends the whole text back to mend a tag;
- a sign written twice: `x - {@a@}`, with an `a` that can be negative, prints
  `x - -5`. Only the display check saw it (agents/display_check.py), after
  STACK had rendered the variants, so it cost a round.
Where a missing tag goes has one reading, so code places it. Which variables
can be negative can be read from the question variables without running
them, so the second slip is named before STACK renders anything, and the
author's retry is about one spot.

WHAT IT MENDS: tidy_tags() adds, for each answer box whose `[[input:ansN]]`
is in the text, a missing `[[validation:ansN]]` right after it and a missing
`[[feedback:prt_ansN]]` right after the validation tag. It never adds a tag
that is there, and never places an input tag: where the box goes is the
author's to say.

signs_inline() writes `x - {@a@}` as `{@show_x_minus_a@}` and defines
`show_x_minus_a: x-a`, when the term before the sign is one letter that isn't
a question variable (or a whole number, then only when `a` can be negative,
or the sum would print): STACK then prints `x+7` for a = -7. That reading is the
only one, and the round the author spent asking for a variable to show it
was lost more often than not (GLM-5.3 Flash, 2026-11-03, B14: the variable
came back with its sign flipped, three rounds running). Not with
`simp: false`, where STACK would print `x-(-7)`.

WHAT IT REPORTS: sign_problems() names each `{@a@}` written right after
`+`, `-`, `\\pm` or `\\mp` (inside or outside the maths) when `a` can be
negative, with the fix in this pipeline's terms: one variable holding the
whole expression, asked for with a NEED line. A spot inside
`[[if test="..."]]...[[/if]]` is left alone: that is how an author shows a
sign case by case.

Which names can be negative, names_that_can_be_negative(), read statically:
- numbers are followed as ranges: `rand(n)` is 0..n-1, `rand([...])` spans
  its list, `rand_with_prohib(lo, hi, ...)` and `rand_with_step(lo, hi, ...)`
  span lo..hi; sums, differences, products, quotients, powers, abs, min,
  max, mod, sqrt and roundings carry the range on. So `rand(10)+1`, `n-1`
  with n from 2, `a^2` and `2*k-1` with k from 1 are never negative; and
  since each draw is followed by name, not just by its range, neither is
  `b - a` with `b: a + 1 + rand(3)`. `[a, b]: [[-1, -2], [-3, 1]][rand(2)+1]`
  gives a and b each the range of its own column.
- what it can't follow as a number (an `if`, a function it doesn't know, a
  symbol such as `x`, a list built by code) counts as negative when its
  definition has a minus sign or uses a name that can be negative; unless
  it builds text (a string, `string(...)`, `sconcat(...)`): that is how an
  author prints a sign their own way, so it is shown as written.
What it misses (false negatives, accepted: the display check still reads
every render): a negative made without a minus sign in sight, such as
`cos(%pi*k)` or a root from `solve`; a value set inside `block` or a loop;
text built to start with a minus sign.
What it may flag wrongly (rare): a value whose definition has a minus sign
it can't follow but is never negative (`if a > 0 then a else -a`); a
product of a draw with itself written `a*a`; a draw whose prohibited values
remove every negative one.
A product sign before a negative (`3 \\cdot {@a@}`, printing `3·-2`) is
not read here; the display check still catches it after the render.
"""

import math
import re

_NAME = r"[A-Za-z][A-Za-z0-9_]*"


# --- The three tags of an answer box ---------------------------------------------------------------

def _tag(kind: str, name: str) -> re.Pattern:
    """`[[kind:name]]`, also with the spaces a model may put inside it."""
    return re.compile(rf"\[\[\s*{kind}\s*:\s*{re.escape(name)}\s*\]\]")


def tidy_tags(text: str, answers) -> tuple:
    """
    (text, fixes): `text` with each answer box's three tags together. For each box whose
    `[[input:ansN]]` is in the text, a missing `[[validation:ansN]]` goes right after it and a
    missing `[[feedback:prt_ansN]]` right after the validation tag. `answers` holds the boxes
    (objects with a `.name`, or the names themselves). One fix per tag added.
    """
    text = text or ""
    fixes = []
    for answer in answers or []:
        name = getattr(answer, "name", answer)
        if not _tag("input", name).search(text):
            continue   # where the box goes is the author's to say
        steps = (
            (_tag("validation", name), f"[[validation:{name}]]", _tag("input", name), f"[[input:{name}]]"),
            (_tag("feedback", f"prt_{name}"), f"[[feedback:prt_{name}]]",
             _tag("validation", name), f"[[validation:{name}]]"),
        )
        for already, tag, anchor, anchor_tag in steps:
            if already.search(text):
                continue
            end = anchor.search(text).end()
            text = f"{text[:end]} {tag}{text[end:]}"
            fixes.append(f"`{tag}` added after `{anchor_tag}` in the question text")
    return text, fixes


def validation_tags_put_in(xml: str) -> tuple:
    """
    (question XML, the boxes' names): a `[[validation:n]]` missing from the question text put right after its box. A file lacking
    only that went to the AI, which rewrote its numbers, its marking and its solution (T04, 2026-12-31).
    """
    text = re.search(r"<questiontext\b.*?</questiontext>", xml or "", re.S)
    if not text:
        return xml, []
    body, added = text[0], []
    for name in dict.fromkeys(re.findall(rf"\[\[\s*input\s*:\s*({_NAME})\s*\]\]", body)):
        box = list(_tag("input", name).finditer(body))
        if len(box) == 1 and not _tag("validation", name).search(body):
            body = f"{body[:box[0].end()]} [[validation:{name}]]{body[box[0].end():]}"
            added.append(name)
    return xml[:text.start()] + body + xml[text.end():], added


# --- Which question variables can be negative ------------------------------------------------------

_STRING = re.compile(r'"(?:\\.|[^"\\])*"')
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
# `name: ...` or `[a, b]: ...` (several names at once, from a list).
_ASSIGNMENT = re.compile(rf"\s*({_NAME}|\[\s*{_NAME}(?:\s*,\s*{_NAME})*\s*\])\s*:(?!=)(.*)", re.S)
# A value built as text (to print a sign its own way): shown as written, not counted as a number.
_BUILDS_TEXT = re.compile(r'""|\b(?:string|sconcat|simplode)\s*\(')
_TOKEN = re.compile(r"\s*(?:(?P<number>\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?)"
                    r"|(?P<name>%?[A-Za-z_][A-Za-z0-9_]*)"
                    r"|(?P<op>\*\*|[-+*/^()\[\],]))")
_CONSTANTS = {"%pi": math.pi, "%e": math.e}
# Functions that give back their first argument's value (for a number).
_KEEP_VALUE = {"ev", "float", "expand", "ratsimp", "fullratsimp", "factor", "simplify"}
_ROUNDINGS = {"floor", "ceiling", "round", "fix", "truncate"}


_PLOT_IN_MATHS = re.compile(r"\\[(\[]\s*(\{@\s*plot\s*\((?:(?!@\}).)*@\})\s*\\[)\]]", re.S)


def plots_out_of_maths(text: str) -> tuple:
    """(text, fixes). A plot is a picture: between \\( and \\) the student reads "\\({" where it should be (T08 on Haiku, 2026-12-29)."""
    text, found = _PLOT_IN_MATHS.subn(r"\1", text)
    return text, ["took a plot out of the maths signs"] if found else []


_DRAWING = re.compile(r"(\[\[\s*jsxgraph\b[^\]]*\]\])(.*?)(\[\[/\s*jsxgraph\s*\]\])", re.S)


def drawings_that_start(text: str) -> tuple:
    """(text, fixes). STACK names a drawing's place `divid`: with `initBoard(box, ...)`, as elsewhere, the student saw an empty frame, and every
    check passed (T50, 2026-12-30). A size with no unit is refused by STACK, and cost a whole try."""
    fixes = []

    def mend(block: re.Match) -> str:
        head, code, end = block.groups()
        sized = re.sub(r"""\b(width|height)=(["'])(\d+)\2""", r"\1=\2\3px\2", head)
        if sized != head:
            fixes.append("gave a drawing's size its px")

        def place(call: re.Match) -> str:
            name = call.group(2)
            if name in ("divid", "BOARDID") or re.search(rf"\b(?:var|let|const)\s+{re.escape(name)}\b", code):
                return call.group(0)
            fixes.append(f"a drawing starts in `divid`, STACK's name for its place, not `{name}`")
            return call.group(1) + "divid"
        return sized + re.sub(r"(\binitBoard\(\s*)([A-Za-z_$][\w$]*)", place, code) + end
    return _DRAWING.sub(mend, text), fixes


_MATHS = re.compile(r"\\\((?:(?!\\\)).)*\\\)|\\\[(?:(?!\\\]).)*\\\]", re.S)
_FRACTION_OPENS = re.compile(r"\\[dt]?frac\s*(?=\{)")
_ALONE_IN_TEXT = re.compile(r"\\(?:text|mbox|mathrm)\{\s*(\[\[(?:input|validation):\w+\]\])\s*\}")


def _in_braces(text: str) -> tuple:
    """("what is in the braces it opens with", the rest), or (None, text)."""
    depth = 0
    for at, sign in enumerate(text):
        depth += (sign == "{") - (sign == "}")
        if not depth:
            return (text[1:at], text[at + 1:]) if text[:1] == "{" else (None, text)
    return None, text


def _fraction_with_a_box(inside: str):
    """[what stands before, a fraction as the page draws it, what stands after] of maths with a box in one of its fractions; None otherwise."""
    for found in _FRACTION_OPENS.finditer(inside):
        top, rest = _in_braces(inside[found.end():])
        bottom, rest = _in_braces(rest.lstrip()) if top is not None else (None, "")
        if bottom is not None and "[[input:" in top + bottom:
            break
    else:
        return None
    before = inside[:found.start()]
    if "[[" in before + rest or any(part.count("{") != part.count("}") or "\\left" in part or "\\begin" in part for part in (before, rest)):
        return None
    rows = []
    for part in (top, bottom):
        part = re.sub(r"^(?:\s|\\[;,:! ])+|(?:\s|\\[;,:! ])+$", "", _ALONE_IN_TEXT.sub(r"\1", part))
        pieces = _BOX.split(part)
        if any(p.count("{") != p.count("}") for p in pieces):
            return None
        said = [f"\\({p.strip()}\\)" if p.strip() else "" for p in pieces]
        boxes = [box.strip() for box in _BOX.findall(part)] + [""]
        rows.append(" ".join(one for pair in zip(said, boxes) for one in pair if one))
    drawn = ('<span style="display:inline-block;vertical-align:middle;text-align:center">'
             f'<span style="display:block;border-bottom:1px solid;padding:2px 4px">{rows[0]}</span>'
             f'<span style="display:block;padding:2px 4px">{rows[1]}</span></span>')
    return before, drawn, rest


def sets_with_braces(text: str) -> tuple:
    """(text, fixes). In LaTeX bare braces only group: "as a set, for example \\({1, 2}\\)" showed "1, 2", and the empty set nothing at all (T08, 2026-12-31)."""
    def drawn(span: re.Match) -> str:
        whole = span.group(0)
        inside = whole[2:-2].strip()
        held, rest = _in_braces(inside)
        if held is None or rest.strip() or held[:1] in ("@", "#") or held.strip() and "," not in held and not re.fullmatch(r"\s*\{[@#].*[@#]\}\s*", held, re.S):
            return whole
        return f"{whole[:2]}\\{{{held}\\}}{whole[-2:]}"
    mended = _MATHS.sub(drawn, text)
    return mended, ["wrote a set's braces so that the student sees them"] if mended != text else []


def box_left_in_maths(text: str) -> list:
    """What to say to the author of an answer box still between \\( and \\): the student would read the LaTeX, and no check saw it (T41, 2026-12-31)."""
    held = [box for span in _MATHS.findall(text) for box in re.findall(r"\[\[input:\w+\]\]", span)]
    return [f"{held[0]} stands inside maths signs, where the student sees raw LaTeX around the box: close the maths before it and open it again after."] if held else []


_BOX = re.compile(r"\s*\[\[(?:input|validation|feedback):\w+\]\]\s*")


def boxes_out_of_maths(text: str) -> tuple:
    """(text, fixes). An answer box is no LaTeX: `\\(V = [[input:ans1]]\\)` showed the student the signs themselves (T08, 2026-12-30)."""
    def apart(span: re.Match) -> str:
        whole = span.group(0)
        inside, first, last = whole[2:-2], whole[:2], whole[-2:]
        pieces = _BOX.split(inside)
        if (fraction := _fraction_with_a_box(inside)):
            before, drawn, after = fraction
            return " ".join(filter(None, [before.strip() and f"{first}{before.strip()}{last}", drawn, after.strip() and f"{first}{after.strip()}{last}"]))
        if len(pieces) < 2 or any(p.count("{") != p.count("}") or "\\left" in p or "\\begin" in p for p in pieces):
            return whole   # none, or one inside a bracket or a matrix: not ours to take apart
        boxes = [box.strip() for box in _BOX.findall(inside)]
        said = [f"{first}{p.strip()}{last}" if p.strip() else "" for p in pieces]
        return " ".join(filter(None, [said[0], *(one for pair in zip(boxes, said[1:]) for one in pair)]))
    mended = _MATHS.sub(apart, text)
    return mended, ["took an answer box out of the maths signs"] if mended != text else []


_SAYS_CORRECT = re.compile(r"^((?:\s*<p>)?\s*)(?:(?:that(?:'|’)s |this is |yes, |answer )?correct(?: answer)?|well done|corretto|giusto|risposta corretta|correcte?|bonne réponse|"
                           r"richtig|correcto|respuesta correcta)\s*[.!]+\s*(?=(</p>)?)", re.I)


def correct_said_once(feedback: str) -> tuple:
    """(feedback, fixes) of a full-marks branch: STACK says its own "Correct answer" above it, so "Correct. The vertex is..." said it twice (T08, 2026-12-30)."""
    kept = _SAYS_CORRECT.sub(r"\1", feedback, count=1)
    if kept == feedback:
        return feedback, []
    return "" if kept.strip() in ("", "<p></p>") else kept, ["took out a \"Correct.\" that STACK says already"]


_ALL_IS_CORRECT = re.compile(r"^\s*(?:<p>)?\s*(?:the|your|both|all)\b[^.<{\\]{0,50}\b(?:is|are) (?:correct|right)\s*[.!]\s*(?:</p>)?\s*$", re.I)


def nothing_but_correct(feedback: str) -> tuple:
    """(feedback, fixes) of the branch that ends a tree on full marks: "Both coordinates are correct." under STACK's "Correct." says it again (T08, 2026-12-31)."""
    return ("", ["took out a sentence that only says again it is correct"]) if _ALL_IS_CORRECT.match(feedback) else (feedback, [])


_VALUE = r"\{[@#].*?[@#]\}"
_IN_MATHS = re.compile(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)
def percent_signs(maths: str) -> str:
    """LaTeX with its percent signs written `\\%`: a bare % starts a comment, so `{@p@}% of` lost the sign and all that followed."""
    # After a number or a value: a percentage. After a bracket or alone it is a comment somebody meant (15,354 questions read,
    # 2026-12-30: 21 with a percentage hidden, 2 with a comment). A value is a match of its own, as it may hold %pi.
    return re.sub(rf"({_VALUE})([ \t]*%)?|(?<=\d)([ \t]*)(?<!\\)%", lambda m:
                  m.group(1) + (m.group(2) or "").replace("%", "\\%") if m.group(1) else m.group(3) + "\\%", maths, flags=re.S)


def percents_in_maths(text: str) -> tuple:
    """(text, fixes). 2026-12-30, a blind tester: "Work out {p}% of {a}." read "Work out 30 of 160."."""
    mended = _IN_MATHS.sub(lambda m: percent_signs(m.group(0)), text)
    return mended, ["wrote \\% for a % inside the maths, where it hides what follows"] if mended != text else []


_SPAN = r'<span\b(?=[^>]*\bmultilang\b)[^>]*?\blang\s*=\s*["\']([\w-]+)["\'][^>]*>((?:(?!</?span\b).)*)</span>'
_SPANS = re.compile(rf"{_SPAN}(?:\s*{_SPAN})+", re.S)
_ONE_SPAN = re.compile(_SPAN, re.S)


def language_blocks(text: str) -> tuple:
    """
    (text, fixes): Moodle's `<span lang="fr" class="multilang">` side by side, written as STACK's own `[[lang code='fr']]`. The spans need a
    filter a Moodle may not have on, and the preview showed one language only (T47, 2026-12-30). The first one is also
    what a reader of any other language sees, as with the filter.
    """
    def blocks(match) -> str:
        spans = _ONE_SPAN.findall(match.group(0))
        return "".join(f"[[lang code='{code}{'' if n else ',other'}']]{words}[[/lang]]" for n, (code, words) in enumerate(spans))
    mended = _SPANS.sub(blocks, text or "")
    return mended, ["wrote the languages as STACK's [[lang]] blocks, which need no filter in Moodle"] if mended != text else []


_STANDARD_WORDS = {"prtcorrect": "Correct answer, well done.", "prtpartiallycorrect": "Your answer is partially correct.",
                   "prtincorrect": "Incorrect answer."}


def standard_words_in_every_language(xml: str) -> tuple:
    """
    (xml, fixes): in a question written in several languages, STACK's own "Incorrect answer." said in the student's
    language too. Left out, Moodle writes it once, in the language of whoever imports the file; STACK's `commonstring`
    block asks its language pack each time (T47, 2026-12-30: half the class read French, and then English). A sentence
    of the teacher's own is left as it is.
    """
    if "[[lang" not in (xml or ""):
        return xml, []
    done = False
    for tag, stock in _STANDARD_WORDS.items():
        element = f'<{tag} format="html">\n      <text>[[commonstring key="default{tag}feedback"/]]</text>\n    </{tag}>'
        there = re.search(rf"<{tag}\b[^>]*>\s*<text>(.*?)</text>\s*</{tag}>", xml, re.S)
        if there:
            words = re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>|&lt;.*?&gt;", "", there.group(1)).strip()
            if words != stock:
                continue
            xml = xml[:there.start()] + element + xml[there.end():]
        elif "</question>" in xml:
            at = xml.rindex("</question>")
            xml = xml[:at] + f"  {element}\n  " + xml[at:]
        else:
            continue
        done = True
    return xml, ["STACK says whether an answer is right in the student's language too"] if done else []


def names_that_can_be_negative(variables: str) -> set:
    """
    The question variables that can be negative on some variant, read from their Maxima without
    running it (what it follows, and what it misses, is in the module's docstring).
    """
    reader = _Reader()
    negative = set()
    for names, expression in _assignments(variables):
        value = reader.read(expression)
        if len(names) > 1:   # `[a, b]: [...]`: each name its own element
            values = value if isinstance(value, list) and len(value) == len(names) else [None] * len(names)
        else:
            values = [value]
        text = bool(_BUILDS_TEXT.search(expression))
        uses_negative = "-" in expression or any(
            re.search(rf"(?<![\w%]){re.escape(other)}(?![\w%])", expression) for other in negative)
        for name, value in zip(names, values):
            reader.values[name] = value
            if isinstance(value, list):
                value = reader.pick(value)
            if isinstance(value, _Number):
                can = reader.span(value)[0] < 0
            else:   # not followed as a number: the plain rule
                can = uses_negative and not text
            if can:
                negative.add(name)
            else:
                negative.discard(name)
    return negative


def _assignments(variables: str) -> list:
    """[(names, expression)] for each `name: ...` or `[a, b]: ...` statement, in order (strings emptied,
    no comments)."""
    code = _COMMENT.sub(" ", _STRING.sub('""', variables or ""))
    found = []
    for statement in re.split(r"[;$]", code):
        match = _ASSIGNMENT.match(statement)
        if match and match.group(2).strip():
            found.append((re.findall(_NAME, match.group(1)), match.group(2).strip()))
    return found


class _Unread(Exception):
    """The expression isn't one the reader can follow."""


class _Number:
    """
    A number as the reader follows it: `constant + Σ coefficient·draw`, each draw with its own range
    (_Reader.spans). Keeping the draws by name is what knows `b - a` is 1..3 when `b: a + 1 + rand(3)`.
    """

    def __init__(self, constant: float = 0.0, draws: dict = None):
        self.constant = constant
        self.draws = draws or {}   # draw number -> coefficient (never 0)


def _numbers(*values) -> bool:
    return all(isinstance(value, _Number) for value in values)


def _times(a: float, b: float) -> float:
    """a·b, where 0 times an unbounded end is 0 (not Python's nan)."""
    return 0.0 if a == 0 or b == 0 else a * b


class _Reader:
    """Reads Maxima expressions as numbers with a known range, lists of them, or None when it can't."""

    def __init__(self):
        self.spans = []    # each draw's (lowest, highest)
        self.values = {}   # name -> _Number, list or None, as defined so far
        self.tokens, self.at = [], 0

    # -- Numbers and their ranges --

    def number(self, lowest: float, highest: float) -> _Number:
        """A new draw between `lowest` and `highest` (a constant when they're equal)."""
        if lowest == highest:
            return _Number(lowest)
        self.spans.append((lowest, highest))
        return _Number(0.0, {len(self.spans) - 1: 1.0})

    def span(self, value: _Number) -> tuple:
        """(lowest, highest) the number can be."""
        lowest = highest = value.constant
        for draw, coefficient in value.draws.items():
            ends = [coefficient * end for end in self.spans[draw]]
            lowest += min(ends)
            highest += max(ends)
        return lowest, highest

    def pick(self, items: list):
        """Any one of `items`: its range covers theirs (None when one isn't a number). From a list of
        pairs (or triples...), a pair whose first element covers the first elements, and so on."""
        if items and all(isinstance(item, list) for item in items) and len({len(item) for item in items}) == 1:
            return [self.pick(list(column)) for column in zip(*items)]
        if not items or not _numbers(*items):
            return None
        spans = [self.span(item) for item in items]
        return self.number(min(s[0] for s in spans), max(s[1] for s in spans))

    def _add(self, x: _Number, y: _Number, sign: float) -> _Number:
        draws = dict(x.draws)
        for draw, coefficient in y.draws.items():
            draws[draw] = draws.get(draw, 0.0) + sign * coefficient
        return _Number(x.constant + sign * y.constant, {d: c for d, c in draws.items() if c})

    def _scale(self, x: _Number, factor: float) -> _Number:
        if not factor:
            return _Number(0.0)
        return _Number(x.constant * factor, {d: c * factor for d, c in x.draws.items()})

    def _multiply(self, x: _Number, y: _Number) -> _Number:
        if not x.draws:
            return self._scale(y, x.constant)
        if not y.draws:
            return self._scale(x, y.constant)
        products = [_times(a, b) for a in self.span(x) for b in self.span(y)]
        return self.number(min(products), max(products))

    def _divide(self, x: _Number, y: _Number):
        lowest, highest = self.span(y)
        if lowest <= 0 <= highest:
            return None
        if not y.draws:
            return self._scale(x, 1 / y.constant)
        quotients = [a / b for a in self.span(x) for b in (lowest, highest)]
        if any(math.isnan(q) for q in quotients):
            return None
        return self.number(min(quotients), max(quotients))

    def _raise(self, base: _Number, exponent: _Number):
        lowest, highest = self.span(base)
        if not exponent.draws and float(exponent.constant).is_integer() and exponent.constant >= 0:
            k = int(exponent.constant)
            if k == 0:
                return _Number(1.0)
            ends = (lowest ** k, highest ** k)
            if k % 2:                       # an odd power keeps the order and the sign
                return self.number(*ends)
            if lowest <= 0 <= highest:      # an even power of a range through 0
                return self.number(0.0, max(ends))
            return self.number(min(ends), max(ends))
        if lowest >= 0:                     # a base never negative stays so, whatever the power
            e_lowest, e_highest = self.span(exponent)
            try:
                powers = [a ** b for a in (lowest, highest) for b in (e_lowest, e_highest)]
            except (ZeroDivisionError, OverflowError):
                return self.number(0.0, math.inf)
            return self.number(min(powers), max(powers))
        return None

    def _call(self, function: str, args: list):
        if function == "rand" and len(args) == 1:
            if isinstance(args[0], list):
                return self.pick(args[0])
            if _numbers(args[0]):
                lowest, highest = self.span(args[0])
                if lowest > 0:   # rand(n) is 0..n-1 (0 up to n for a decimal n)
                    return self.number(0.0, highest - 1 if float(highest).is_integer() else highest)
            return None
        if function in ("rand_with_prohib", "rand_with_step") and len(args) >= 2:
            if not _numbers(args[0], args[1]):
                return None
            ends = self.span(args[0]) + self.span(args[1])
            return self.number(min(ends), max(ends))
        if function in ("rand_selection", "random_permutation") and args and isinstance(args[0], list):
            picked = self.pick(args[0])
            return [picked] if picked is not None else None
        if function in _KEEP_VALUE and args and _numbers(args[0]):
            return args[0]
        if not args or not _numbers(*args):
            return None
        spans = [self.span(arg) for arg in args]
        lowest, highest = spans[0]
        if function == "abs" and len(args) == 1:
            sizes = (abs(lowest), abs(highest))
            return self.number(0.0 if lowest <= 0 <= highest else min(sizes), max(sizes))
        if function in _ROUNDINGS and len(args) == 1:
            return self.number(math.floor(lowest), math.ceil(highest))
        if function == "sqrt" and len(args) == 1 and lowest >= 0:
            return self.number(math.sqrt(lowest), math.sqrt(highest))
        if function == "min":
            return self.number(min(s[0] for s in spans), min(s[1] for s in spans))
        if function == "max":
            return self.number(max(s[0] for s in spans), max(s[1] for s in spans))
        if function == "mod" and len(args) == 2 and spans[1][0] > 0:
            return self.number(0.0, spans[1][1])
        if function in ("factorial", "gcd"):
            return self.number(0.0, math.inf)
        return None

    # -- Reading an expression: sum > product > sign > power > index > atom --

    def read(self, expression: str):
        """One expression's value: a _Number, a list, or None when it can't be followed."""
        try:
            self.tokens, self.at = _tokens(expression), 0
            value = self._sum()
            return value if self.at == len(self.tokens) else None
        except (_Unread, ArithmeticError, ValueError, RecursionError):
            return None

    def _peek(self) -> str:
        return self.tokens[self.at][1] if self.at < len(self.tokens) else ""

    def _take(self) -> tuple:
        if self.at >= len(self.tokens):
            raise _Unread
        self.at += 1
        return self.tokens[self.at - 1]

    def _expect(self, text: str) -> None:
        if self._take()[1] != text:
            raise _Unread

    def _sum(self):
        value = self._product()
        while self._peek() in ("+", "-"):
            sign = 1.0 if self._take()[1] == "+" else -1.0
            other = self._product()
            value = self._add(value, other, sign) if _numbers(value, other) else None
        return value

    def _product(self):
        value = self._signed()
        while self._peek() in ("*", "/"):
            operator = self._take()[1]
            other = self._signed()
            if not _numbers(value, other):
                value = None
            else:
                value = self._multiply(value, other) if operator == "*" else self._divide(value, other)
        return value

    def _signed(self):
        if self._peek() in ("+", "-"):
            sign = self._take()[1]
            value = self._signed()
            if sign == "+":
                return value
            return self._scale(value, -1.0) if _numbers(value) else None
        return self._power()

    def _power(self):
        base = self._indexed()
        if self._peek() in ("^", "**"):
            self._take()
            exponent = self._signed()   # Maxima: a^-1, and a^b^c is a^(b^c)
            return self._raise(base, exponent) if _numbers(base, exponent) else None
        return base

    def _indexed(self):
        value = self._atom()
        while self._peek() == "[":
            self._take()
            self._sum()
            self._expect("]")
            value = self.pick(value) if isinstance(value, list) else None
        return value

    def _atom(self):
        kind, text = self._take()
        if kind == "number":
            return _Number(float(text))
        if kind == "name":
            if self._peek() == "(":
                self._take()
                return self._call(text, self._items(")"))
            if text in _CONSTANTS:
                return _Number(_CONSTANTS[text])
            return self.values.get(text)   # None for a symbol or a name it couldn't follow
        if text == "(":
            value = self._sum()
            self._expect(")")
            return value
        if text == "[":
            return self._items("]")
        raise _Unread

    def _items(self, closing: str) -> list:
        """The comma-separated values up to `closing`: a call's arguments or a list's elements."""
        items = []
        if self._peek() == closing:
            self._take()
            return items
        while True:
            items.append(self._sum())
            if self._peek() == ",":
                self._take()
                continue
            self._expect(closing)
            return items


def _tokens(expression: str) -> list:
    """[(kind, text)], kind "number", "name" or "op"; _Unread on anything else (`:`, `=`, `<`, ...)."""
    tokens, at, expression = [], 0, expression.rstrip()
    while at < len(expression):
        match = _TOKEN.match(expression, at)
        if not match:
            raise _Unread
        kind = match.lastgroup
        tokens.append((kind, match.group(kind)))
        at = match.end()
    return tokens


# --- A sign written in front of a variable that can be negative ------------------------------------

# A sign, then the variable, or a fraction whose numerator is the variable (`+ \frac{{@a@}}{x}`, bench B40).
_SIGN_BEFORE = re.compile(rf"(\\pm|\\mp|[-+−])\s*(?:\\[dt]?frac\s*\{{\s*)?\{{@\s*({_NAME})\s*@\}}")
_IF_TAG = re.compile(r"\[\[\s*(/?)if\b[^\]]*\]\]")
_INJECTION = re.compile(rf"\{{@\s*({_NAME})\s*@\}}")


# One letter or a whole number, a sign, the variable: `x - {@a@}`, `3 + {@b@}` (not `2x - {@a@}`, not `\lvert`).
_SIMPLE_SIGNED = re.compile(rf"(?<![\w}}\\])([A-Za-z]|\d+)\s*([-+])\s*\{{@\s*({_NAME})\s*@\}}(?![\w{{^_])")


def signs_inline(text: str, signed: set, variables: str) -> tuple:
    """
    (text, {new name: its Maxima}): each simple `x - {@a@}`, `a` in `signed`, shown by one variable
    code defines, `x - {@a@}` -> `{@show_x_minus_a@}` with `show_x_minus_a: x-a` (see the docstring).
    """
    text = text or ""
    if re.search(r"\bsimp\s*:\s*false\b", variables or ""):
        return text, {}
    defined = {name for names, _ in _assignments(variables) for name in names}
    cases = _case_spans(text)
    made = {}

    def inline(match: re.Match) -> str:
        term, sign, name = match.groups()
        # After a letter, the variable shown either way: `x-5` reads the same, and a negative the reader
        # can't see (B14's solution, 2026-11-03: `x - -6` found only after the render) prints right too.
        # After a number only when it can be negative: `3 + {@a@}` would otherwise print the sum.
        if ((term.isdigit() and name not in signed) or term in defined
                or any(start <= match.start() < end for start, end in cases)):
            return match.group(0)
        new = f"show_{term}_{'minus' if sign == '-' else 'plus'}_{name}"
        made[new] = f"{term}{sign}{name}"
        return f"{{@{new}@}}"

    return _SIMPLE_SIGNED.sub(inline, text), made


# After a times sign, or a sign after a bracket or another value: `m \cdot {@a@}`, `F(3) - {@b@}`.
_AFTER_TIMES = re.compile(rf"(\\cdot|\\times|·|×)\s*\{{@\s*({_NAME})\s*@\}}")
_POWER_OF_VALUE = re.compile(rf"\{{@\s*({_NAME})\s*@\}}\s*\^\s*(?:(\d)(?!\d)|\{{\s*(\d+)\s*\}})")
_AFTER_GROUP = re.compile(rf"([)}}\]])(\s*)([-+])\s*\{{@\s*({_NAME})\s*@\}}")


def parenthesised_negatives(text: str, signed: set) -> tuple:
    r"""
    (text, fixes): a value that can be negative, after a times sign or after a sign that follows a bracket
    or another value, put in parentheses, as a worked solution prints it: `m \cdot (-4)`, `-27 - (-5/3)`
    (GLM-5.3 Flash loops, 2026-11-03: B16, B17, B22, B23, each a round on the display check). With a
    positive draw it prints `m \cdot (4)`, still right. Spots inside `[[if]]...[[/if]]` are left alone.
    """
    text = text or ""
    cases = _case_spans(text)
    count = 0

    def free(match: re.Match) -> bool:
        return not any(start <= match.start() < end for start, end in cases)

    def times(match: re.Match) -> str:
        nonlocal count
        if match.group(2) not in signed or not free(match):
            return match.group(0)
        count += 1
        return f"{match.group(1)} \\left({{@{match.group(2)}@}}\\right)"

    def group(match: re.Match) -> str:
        nonlocal count
        if match.group(4) not in signed or not free(match):
            return match.group(0)
        count += 1
        return f"{match.group(1)}{match.group(2)}{match.group(3)} \\left({{@{match.group(4)}@}}\\right)"

    raised = 0

    def power(match: re.Match) -> str:
        nonlocal raised
        if match.group(1) not in signed or not free(match):
            return match.group(0)
        raised += 1
        return f"{{@ev({match.group(1)}^{match.group(2) or match.group(3)},simp=false)@}}"

    text = _AFTER_GROUP.sub(group, _AFTER_TIMES.sub(times, _POWER_OF_VALUE.sub(power, text)))
    fixes = [f"{count} value{'s' if count > 1 else ''} that can be negative put in parentheses "
             "(`m \\cdot (-4)`)"] if count else []
    # 3^2 stays 3^2, and -2^2, which is -4, becomes (-2)^2 (2026-12-30; tried on the engine).
    return text, fixes + ([f"{raised} power{'s' if raised > 1 else ''} of a value that can be negative left to the engine "
                           "(`(-2)^2`)"] if raised else [])


def sign_problems(text: str, signed: set, where: str) -> list:
    """
    One problem per spot where `{@name@}`, `name` in `signed` (names_that_can_be_negative), comes
    right after a sign, so a negative value prints `x - -5`; each names `where`, the bit of text and
    the fix. Spots inside `[[if]]...[[/if]]` are left alone (a sign shown case by case).
    """
    text = text or ""
    cases = _case_spans(text)
    problems = []
    for match in _SIGN_BEFORE.finditer(text):
        sign, name = match.group(1), match.group(2)
        if name not in signed or any(start <= match.start() < end for start, end in cases):
            continue
        bit, expression = _bit(text, match)
        problem = (f"In {where}, `{bit}`: `{name}` can be negative, so on some variants this prints a sign "
                   f"twice (`{sign} -5`). Show one variable holding the whole expression in the form it must "
                   f"print: ask for it with a NEED line under a new name (`p | {expression}, shown with its "
                   f"sign right`) and write `{{@p@}}` in its place.")
        if problem not in problems:
            problems.append(problem)
    return problems


def _case_spans(text: str) -> list:
    """[(start, end)] of each outermost `[[if ...]]...[[/if]]` block."""
    spans, depth, start = [], 0, 0
    for match in _IF_TAG.finditer(text):
        if not match.group(1):
            if depth == 0:
                start = match.start()
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                spans.append((start, match.end()))
    if depth:
        spans.append((start, len(text)))
    return spans


def _bit(text: str, match: re.Match) -> tuple:
    """
    (bit, expression) for a spot. The bit: a few characters before the sign (from the start of the
    maths, a tag or a line, at a word's start) to the end of the term after the variable, as written.
    The expression: the same without what an `=` leaves on either side, names for `{@name@}`.
    """
    begin = max(0, match.start() - 12)
    before = text[begin:match.start()]
    cut = False
    for stop in ("\\(", "\\[", "$$", ">", "\n"):
        if stop in before:
            before = before[before.rindex(stop) + len(stop):]
            cut = True
    if not cut and begin > 0 and " " in before:
        before = before[before.index(" ") + 1:]   # not from the middle of a word
    after = re.match(r"[^\s<\\{\[]{0,10}", text[match.end():]).group(0)
    bit = re.sub(r"\s+", " ", before + match.group(0) + after).strip()
    expression = re.sub(r"\s+", " ", before.rsplit("=", 1)[-1] + match.group(0) + after.split("=", 1)[0])
    return bit, _INJECTION.sub(r"\1", expression).strip()


# --- Markup a student would see as written (GLM-5.3 Flash, 2026-11-03: B18, B19) -------------------
# `@q@` with no braces prints `@q@`; Markdown's `**bold**` prints its stars. Each has one reading.

_INJECTIONS = re.compile(r"\{[@#].*?[@#]\}", re.S)
# Outside the real injections (cut out first), so `{\,@q@}`, a LaTeX group round a bare one, counts too.
_BARE_INJECTION = re.compile(r"(?<![\w@])@([A-Za-z_]\w*)@(?![\w@])")
_MARKDOWN_BOLD = re.compile(r"\*\*([^*\n]+?)\*\*")
# `\{@a@}`: a backslash before an injection prints a stray brace (B30, 2026-11-03: `e^{\{3}x}` on the engine).
_ESCAPED_INJECTION = re.compile(r"\\(\{[@#])")
# `{@{ta1@}` and `@{@ta1@}`: a brace or an @ typed twice round the injection (B44, B31, 2026-11-03).
_DOUBLED_OPEN = re.compile(r"\{@\{(\w+)@\}|(?<![\w{])@\{@(\w+)@\}")
# `\frac{@a@ + {@m@}}{6}`: a LaTeX group's brace taken as the injection's, `{@a@` never closed (the varied set,
# 2026-11-03 night, B78: printed as typed). One reading: the group, holding `{@a@}`.
_GROUP_OPEN = re.compile(r"\{@([A-Za-z_]\w*)@(?!\})")


# `\[[[input:ans1]]\]`: STACK reads the first two brackets as its own, so the box is printed as text and gone,
# with no error and the question tests still passing (maths/moodle-qtype_stack #1965; checked on 4.13 and 4.15,
# 2026-12-29). A space is the mend STACK's own guide gives. A CDATA marker's own `[` is not one.
SWALLOWED_TAG = re.compile(r"(?<!CDATA)\[(?=\[\[\s*/?\s*(?:input|validation|feedback|if|elif|else|foreach|define|lang|"
                           r"hint|reveal|comment|todo|facts|jsxgraph|geogebra|parsons|commonstring|adapt\w*)\b)")


_CHOICE_TAG = re.compile(r"\[\[\s*(?:#\s*)?(/\s*if|if|elif|else)\b[^\]]*\]\]")


def closed_choices(text: str) -> tuple:
    """
    (text, fixes): an empty [[else]] for each [[if]] with an [[elif]] and none. STACK prints "false" (or "als", what is
    left once it takes two quotes off) when no branch holds: students read it at the end of a feedback (2026-12-29, STACK
    4.13; with no [[elif]], it prints nothing, as it should).
    """
    out, at, open_ifs, added = [], 0, [], 0
    for tag in _CHOICE_TAG.finditer(text or ""):
        kind = tag.group(1).replace(" ", "")
        if kind == "if":
            open_ifs.append(set())
        elif kind == "/if" and open_ifs:
            if open_ifs.pop() == {"elif"}:
                out += [text[at:tag.start()], "[[else]]"]
                at, added = tag.start(), added + 1
        elif open_ifs:
            open_ifs[-1].add(kind)
    return "".join(out) + (text or "")[at:], (["an empty `[[else]]` after an `[[elif]]` with none (STACK prints \"false\" there)"]
                                              if added else [])


def plain_markup(text: str) -> tuple:
    """(text, fixes): `@q@` outside an injection -> `{@q@}`, `**bold**` -> `<b>bold</b>` (never inside {@ @})."""
    fixes, parts, at = [], [], 0
    unescaped = _DOUBLED_OPEN.sub(lambda m: "{@" + (m.group(1) or m.group(2)) + "@}",
                                  _ESCAPED_INJECTION.sub(r"\1", text or ""))
    if unescaped != (text or ""):
        fixes.append("a backslash before `{@...@}` removed (it printed a stray brace)")
    grouped = _GROUP_OPEN.sub(r"{{@\1@}", unescaped)
    if grouped != unescaped:
        fixes.append("a LaTeX group's brace taken for the value's: `{@a@ ...` written `{{@a@} ...`")
    text, closed = closed_choices(grouped)
    fixes += closed
    for match in list(_INJECTIONS.finditer(text or "")) + [None]:
        outside = (text or "")[at:match.start() if match else len(text or "")]
        mended = _BARE_INJECTION.sub(r"{@\1@}", outside)
        if mended != outside:
            fixes.append("a value written `@q@` given its braces, `{@q@}`")
        bolded = _MARKDOWN_BOLD.sub(r"<b>\1</b>", mended)
        if bolded != mended:
            fixes.append("Markdown `**bold**` written `<b>bold</b>`")
        spaced = SWALLOWED_TAG.sub("[ ", bolded)
        if spaced != bolded:
            fixes.append("a space put between `[` and `[[`: STACK doesn't see a tag right after a bracket")
        parts.append(spaced)
        if match:
            parts.append(match.group(0))
            at = match.end()
    return "".join(parts), list(dict.fromkeys(fixes))


_SCRIPTS = (("Chinese, Japanese or Korean", re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")),
            ("Cyrillic", re.compile(r"[\u0400-\u04ff]")), ("Arabic", re.compile(r"[\u0600-\u06ff]")),
            ("Greek words", re.compile(r"[\u0370-\u03ff]{3,}")))


def language_problems(text: str, question_text: str, where: str) -> list:
    """A text in a script the question text doesn't use: the feedback must speak the question's language."""
    found = [name for name, script in _SCRIPTS if script.search(_INJECTIONS.sub("", text or ""))
             and not script.search(question_text or "")]
    return [f"{where} is written in {found[0]} script, but the question isn't: write it in the question's "
            "language."] if found else []


# --- Comparisons inside maths (bench, 2026-11-02: B9's `-\pi < \theta` lost as an HTML tag) -------

_MATH_SPAN = re.compile(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)
_COMPARISON = {"<=": r"\le ", ">=": r"\ge ", "<": r"\lt ", ">": r"\gt "}


# `$h(t)=-{@a@}t^2$`: STACK puts a value outside \( \) in maths of its own, so the formula breaks in pieces
# (a Quick set on Haiku, 2026-12-29). Pandoc's rule tells a formula from money: no space inside either
# dollar, no digit after the last one, so `$5 and $7` and `$5-$7` stay as written.
_DOUBLE_DOLLARS = re.compile(r"(?<!\\)\$\$((?:(?!\$|\n\s*\n).)+?)(?<!\\)\$\$", re.S)
_DOLLARS = re.compile(r"(?<![\\$])\$(?![\s$])((?:(?!(?<!\\)\$|</?(?:p|li|td|div|script)\b|\n\s*\n).)+?)(?<![\s\\])\$(?![\d$])", re.S)
_CODE_BLOCK = re.compile(r"(\[\[\s*(jsxgraph|geogebra|parsons|javascript)\b.*?\[\[\s*/\s*\2\s*\]\]|<(script|pre|code)\b.*?</\3>)", re.S | re.I)


def dollar_maths(text: str) -> tuple:
    r"""(text, fixes): `$...$` written \(...\) and `$$...$$` written \[...\], outside code; money is left alone."""
    count = 0

    def written(opening: str, closing: str):
        def one(match: re.Match) -> str:
            nonlocal count
            count += 1
            inside = match.group(1).strip()
            already = re.fullmatch(r"\\[(\[](.*)\\[)\]]", inside, re.S)
            return opening + (already.group(1) if already else inside) + closing
        return one

    out, at = [], 0
    for block in list(_CODE_BLOCK.finditer(text or "")) + [None]:
        outside = (text or "")[at:block.start() if block else len(text or "")]
        if "$" in outside:
            outside = _DOLLARS.sub(written("\\(", "\\)"), _DOUBLE_DOLLARS.sub(written("\\[", "\\]"), outside))
        out.append(outside)
        if block:
            out.append(block.group(0))
            at = block.end()
    return "".join(out), ([r"maths written between dollars put in \( \), which STACK reads"] if count else [])


def math_comparisons(text: str) -> tuple:
    r"""
    (text, fixes): `<`, `>`, `<=` and `>=` inside \( \) or \[ \] written as \lt, \gt, \le and \ge,
    which MathJax reads; and maths between dollars put in \( \) first (dollar_maths). A browser takes a bare `<` for the start of an HTML tag and drops what
    follows, so `-\pi < \theta` shows as `-\pi`; a bare `%` hides the rest of its line in LaTeX (percents_in_maths). Outside maths nothing changes: there `<` is HTML.
    """
    count = 0

    def mend(match: re.Match) -> str:
        nonlocal count
        body = match.group(0)
        mended = re.sub(r"<=|>=|<|>", lambda m: _COMPARISON[m.group(0)], body)
        count += mended != body
        return mended

    text, dollars = dollar_maths(text)
    text = _MATH_SPAN.sub(mend, text)
    text, percents = percents_in_maths(text)
    return text, dollars + percents + ([f"`<` or `>` inside maths written for MathJax ({count} span{'s' if count > 1 else ''})"]
                            if count else [])
