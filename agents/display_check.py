"""
What the student reads, on every variant the build checks (2026-10-22).

The qtests run on ten variants since 2026-10-13, but nobody read the text of
any variant but one: reviews of 2026-10-09 found "x - -3" and a stray `\\)`
that every check had passed. A variable dropped into a formula is fine on
the variants where it is positive and wrong where it is negative, so one
render is not enough.

So the build renders each variant the tests run on (the question text and
the worked solution) and looks for three things that are never right in
print:
- a sign written twice: `x - -3`, `2 + -1`;
- a product with a negative factor written bare: `3·-2`, `3\\cdot -2`;
- a maths delimiter left open or closed twice: `\\(` without `\\)`.

Since 2026-11-03 (GLM-5.3 Flash's loops: questions that passed every check
and still showed these to the student), four more:
- a value that never printed: `@q@` as typed (an injection without its braces);
- Maxima as typed: `%pi`, `%e`, `%i` (a string holding maths);
- Markdown's `**` as typed;
and, across the two fields, a worked solution in a script the question text
doesn't use (B18's feedback came in Chinese under an English question).

Since 2026-11-04, every answer box on the page in every variant: B6 passed
every check with its second part inside an `[[if]]` that was false on all of
them, so the student never saw two of its three boxes. The render keeps each
box as `[[input:ansN]]`, hidden or not (a `[[reveal]]` hides it in the page).

Each is a plain pattern, so the check is free apart from the renders
(local, four at a time). A parenthesised negative, `x - (-3)`, is fine and
not flagged. Only the question text and the worked solution are rendered by
/render; PRT feedback is not, so it is not read here.
"""
import html
import re
from concurrent.futures import ThreadPoolExecutor

RENDERS_AT_ONCE = 4

# Real tags only: a bare `x<0` in the maths is no tag (STACK leaves it raw).
_TAGS = re.compile(r"<!--.*?-->|</?[A-Za-z][^<>]*>", re.S)
_SPACING = re.compile(r"\\[,;:! ]|\\quad|\\qquad|&nbsp;")
_TIMES = re.compile(r"\\cdot|\\times|[·×]")
_DELIMITERS = re.compile(r"(?<!\\)\\[()\[\]]")  # not the `\\[2pt]` of an array's line break
_DOUBLE_SIGN = re.compile(r"(?<![-+])[-+−] *[-−] *(?=[\w.\\])")
_BARE_NEGATIVE_FACTOR = re.compile(r"· *[-−] *(?=[\w.\\])")
_UNPRINTED = re.compile(r"(?<![\w@])@[A-Za-z_]\w*@(?![\w@])")
# In an expression only (next to an operator or `=`): "to type π, enter %pi" is an instruction (bank sweep, U07.01).
_MAXIMA_TYPED = re.compile(r"[-+*/=(^]\s*%(?:pi|e|i)\b|%(?:pi|e|i)\b\s*[-+*/^)]")
# Maxima shown on purpose, as how to type an answer, outside <code>: "the expression \(e^{ax}\) is entered as
# %e^(a*x) in STACK" (a community bank's three exponential-distribution questions, 2026-11-27, issue #74).
# The hint may be earlier in the same sentence: "type %pi for 180°, 2*%pi for 360°" (2026-11-28, the same pass).
_TYPING_HINT = re.compile(r"\b(?:entered as|enter(?:ed)?|typed?|type it as|input as|write it as|digita)\b", re.I)


def _after_a_typing_hint(readable: str, start: int) -> bool:
    """A typing instruction earlier in the sentence that holds `start` (within 60 characters)."""
    before = readable[max(0, start - 60):start]
    return bool(_TYPING_HINT.search(re.split(r"[.?!]\s", before)[-1]))
_MARKDOWN = re.compile(r"\*\*\S")
# A LaTeX command that lost its backslash in the maths: a string holding LaTeX, shown with {@s@}, prints
# `30^{circ}` (B24, 2026-11-03, on the engine). Only next to a brace, a power or an index, inside \( \).
_LOST_BACKSLASH = re.compile(r"(?<![\\\w])(circ|cdot|frac|sqrt|times|infty|lambda|theta|alpha|beta|pm|neq)(?=\s*[{}^_])")
_MATHS = re.compile(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)
# A coefficient 0, 1 or -1 printed before a letter, inside the maths: "1 v_1", "-1x", "(-1) e_2", "0x"
# (2026-11-24, from Ben Davies's render sweep). Not after a letter, digit, `_`, `.` or `^` (x_1 v, 10x, e^-1 x).
_UNIT_COEFFICIENT = re.compile(r"(?<![\w.^\-−])(?:\(\s*[-−]\s*1\s*\)|[-−]?\s*[01])\s*·?\s*(?=[A-Za-z])")
# `3·2^{3/2}` where the question wrote 3*sqrt(8): Maxima simplifies a root of a number to a power (a judge of
# simplicity asked for (6+3√8)/3 and read 3·2^{3/2}+6, 2026-12-29). Looked for only when the source has a sqrt.
_ROOT_AS_POWER = re.compile(r"\d\s*\}?\s*\^\s*\{?\s*\{?\s*\\frac\s*\{\s*-?\d+\s*\}\s*\{\s*2\s*\}\s*\}?")
# `x^2 + (-4)x + (9)`, a value put in brackets in case it is negative, as no teacher writes it in the question (T08,
# 2026-12-29). In a worked solution the same brackets show a value put in the place of a letter.
_NEEDLESS_BRACKETS = re.compile(r"[-+−]\s*\(\s*\d+(?:\.\d+)?\s*\)(?!\s*[·*/(^\w])|\+\s*\(\s*[-−]\s*\d+(?:\.\d+)?\s*\)\s*(?=[A-Za-z])")
# A drawn value glued to what follows it, so that the page says something else (eight questions judged blind, 2026-12-30):
# `{@a@}^2` with a = -2 prints −2², which is −4, in a line that goes on with 4; `{@k@}{@b@}y` with 3 and 5 prints 35y;
# `x{@a@}` prints x2. Read in the LaTeX, where STACK leaves each value in braces of its own.
_VALUE = r"\{\s*%s(?:\d+(?:\.\d+)?|\\frac\{\d+\}\{\d+\})\s*\}"
_NEGATIVE_POWER = re.compile(r"(?<!_)" + _VALUE % r"-\s*" + r"\s*\^")
_VALUES_TOGETHER = re.compile(r"(?<![\w}\]^_])(?<![_^]\{)(?:" + _VALUE % r"-?\s*" + r"|\d+)\s*" + _VALUE % "")
_LETTER_THEN_NUMBER = re.compile(r"(?<![\\A-Za-z])[A-Za-z]\s*" + _VALUE % "")
# A LaTeX line break straight before an injected value: `\\{@v@}` (Ben Davies's kit: it shows a column
# vector as {-5}\{3}). Read in the source, where the CASText is still as written.
_BREAK_BEFORE_VALUE = re.compile(r"\\\\\{@")
_SCRIPTS = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0400-\u04ff\u0600-\u06ff]")

# What each kind of problem asks the author to do.
_ADVICE = {
    "a sign written twice": "SIGNS", "a bare negative factor": "SIGNS",
    "a value that never printed": "Write each value as `{@name@}`, braces included.",
    "Maxima as typed": "Keep maths out of strings: the text shows a value with {@...@}, and `%pi` prints as pi.",
    "Markdown as typed": "Write bold as <b>...</b>: Markdown isn't read here.",
    "LaTeX that lost its backslash": "Keep LaTeX out of strings: write the symbol in the text, and only the value "
                                     "as {@...@}.",
    "another script than the question": "Write it in the question's language.",
    "an answer box not on the page": "Put every answer box where it shows on every variant: the question text is "
                                     "made from the drawn values, before the student answers.",
    "a coefficient 0 or ±1 printed": "Let the engine write the term: {@a*x@} prints x for a = 1 and -x for a = -1, "
                                     "and a 0 term drops out; draw coefficients that make sense, or show the term "
                                     "only when it is there.",
    "a root shown as a power": "Show it as a root: {@ev(3*sqrt(8), simp=false)@} keeps it as written, and so does "
                               "LaTeX with the number alone injected, \\sqrt{{@n@}}.",
    "the same value twice in a row": "Show the step before the value: {@ev(3*2-4, simp=false)@} keeps it as written; a step "
                                     "that is simplified when shown prints the value twice.",
    "a number in brackets it doesn't need": "Let the engine write the whole expression, {@x^2+b*x+c@}: it prints "
                                            "x^2-4*x+9, with each sign right.",
    "a negative value raised to a power": "Let the engine write the power, {@ev(a^2, simp=false)@}: it prints (-2)^2.",
    "two values side by side": "Two numbers next to each other read as one: write the product in one injection, {@k*b*y@}, or "
                               "put \\cdot between them.",
    "a letter followed by a number": "Let the engine write the whole expression, {@a*x@} or {@x+a@}: a letter followed by a "
                                     "number reads as neither a product nor a sum.",
    "a line break straight before a value": "Put a space between `\\\\` and `{@`.",
}
_INPUT_NAMES = re.compile(r"<input>\s*<name>\s*([^<\s]+)\s*</name>")
# A calculation shown inside the braces, so the engine writes its signs (Michele, 2026-11-03; checked on the
# engine: with a=-5, b=-2, c=3, {@ev(a*b+c, simp=false)@} = {@a*b+c@} prints -5·(-2)+3 = 13).
_SIGNS = ("Write the calculation inside the braces, so the engine writes the signs: {@ev(a*b+c, simp=false)@} "
          "shows the step, {@a*b+c@} its result, and {@x-a@} rather than x - {@a@}.")


_CODE = re.compile(r"<(code|pre)\b[^>]*>.*?</\1>", re.S | re.I)


_FRACTION = re.compile(r"\\[dt]?frac\s*(?=\{)")


def _fractions_apart(text: str) -> str:
    r"""
    `\frac{A}{B}` as `(A)/(B)`: with the braces only dropped, `\frac{2x+1}{x}` read `2x+1x`, and a sound question was
    said to print a coefficient 1 (T05, 2026-12-29: a head of department picked that one to have it put right).
    """
    def group(start: int) -> int:
        """The place after the group that opens at `start`, -1 when it doesn't close."""
        depth = 0
        for at in range(start, len(text)):
            depth += {"{": 1, "}": -1}.get(text[at], 0)
            if not depth:
                return at + 1
        return -1
    match = _FRACTION.search(text)
    while match:
        middle = group(match.end())
        below = middle + len(text[middle:]) - len(text[middle:].lstrip()) if middle > 0 else -1
        end = group(below) if 0 < below < len(text) and text[below] == "{" else -1
        if end < 0:   # `\frac12`, or cut off: as it is, on to the next
            match = _FRACTION.search(text, match.end())
            continue
        text = f"{text[:match.start()]}({text[match.end() + 1:middle - 1]})/({text[below + 1:end - 1]}){text[end:]}"
        match = _FRACTION.search(text, match.start())
    return text


def _readable(rendered: str) -> str:
    """The rendered HTML as the reader sees it: no tags, no braces or spacing commands, `·` for any times sign."""
    text = html.unescape(_TAGS.sub(" ", rendered or ""))
    text = _fractions_apart(_DELIMITERS.sub(" ", text)).replace("{", "").replace("}", "")
    text = _TIMES.sub("·", _SPACING.sub(" ", text))
    return re.sub(r"\s+", " ", text)


def _unbalanced(rendered: str) -> str:
    """'' when every `\\(` and `\\[` is closed in order; otherwise the first delimiter out of place."""
    text = _TAGS.sub(" ", rendered or "")
    opened = []
    for match in _DELIMITERS.finditer(text):
        token = match.group(0)
        if token in ("\\(", "\\["):
            if opened:
                return token
            opened.append(token)
        elif not opened or {"\\(": "\\)", "\\[": "\\]"}[opened.pop()] != token:
            return token
    return opened[0] if opened else ""


def _context(text: str, start: int, end: int) -> str:
    return text[max(0, start - 20):end + 12].strip()


def _markdown_fields(xml: str) -> set:
    """The rendered fields whose source is written in Markdown (`format="markdown"`), where `**bold**` is right:
    Moodle turns it into bold, though /render shows it as typed (HELM's questions, 2026-12-01: four of five
    failed as "Markdown as typed"). "feedback" stands for the PRTs' feedback."""
    fields = set()
    if re.search(r'<questiontext\s+format="markdown"', xml or ""):
        fields.add("questionrender")
    if re.search(r'<generalfeedback\s+format="markdown"', xml or ""):
        fields.add("questionsamplesolutiontext")
    if re.search(r'<(?:true|false)feedback\s+format="markdown"', xml or ""):
        fields.add("feedback")
    return fields


def text_problems(rendered: str, markdown: bool = False) -> list:
    """What is wrong in one rendered field, one short description each ([] when nothing is). `markdown`: the
    field's source is Markdown, so `**` is not looked for."""
    problems = []
    # What a <code> or <pre> shows is typed on purpose: how to enter an answer, `(6/5)*exp(%i*%pi/7)` (the
    # open bank's pass, 2026-11-26, issue #74: STACK's Complex_cube_roots failed for its own typing example).
    rendered = _CODE.sub(" ", rendered or "")
    readable = _readable(rendered)
    for pattern, what in ((_DOUBLE_SIGN, "a sign written twice"), (_BARE_NEGATIVE_FACTOR, "a bare negative factor")):
        match = pattern.search(readable)
        if match:
            problems.append(f"{what}: `{_context(readable, match.start(), match.end())}`")
    typed = [(_UNPRINTED, "a value that never printed"), (_MAXIMA_TYPED, "Maxima as typed")]
    if not markdown:
        typed.append((_MARKDOWN, "Markdown as typed"))
    for pattern, what in typed:
        match = next((m for m in pattern.finditer(readable)
                      if pattern is not _MAXIMA_TYPED or not _after_a_typing_hint(readable, m.start())),
                     None)
        if match:
            problems.append(f"{what}: `{_context(readable, match.start(), match.end())}`")
    for maths in _MATHS.finditer(_TAGS.sub(" ", rendered or "")):
        lost = _LOST_BACKSLASH.search(maths.group(1) or maths.group(2) or "")
        if lost:
            problems.append(f"LaTeX that lost its backslash: `{lost.group(1)}` in `{maths.group(0)[:60]}`")
            break
    for maths in _MATHS.finditer(_TAGS.sub(" ", rendered or "")):
        inner = _readable(maths.group(1) or maths.group(2) or "")
        unit = _UNIT_COEFFICIENT.search(inner)
        if unit:
            problems.append(f"a coefficient 0 or ±1 printed: `{_context(inner, unit.start(), unit.end())}`")
            break
    for pattern, what in ((_NEGATIVE_POWER, "a negative value raised to a power"), (_VALUES_TOGETHER, "two values side by side"),
                          (_LETTER_THEN_NUMBER, "a letter followed by a number")):
        for maths in _MATHS.finditer(_TAGS.sub(" ", rendered or "")):
            inner = maths.group(1) or maths.group(2) or ""
            glued = pattern.search(inner)
            if glued:
                problems.append(f"{what}: `{inner[max(0, glued.start() - 20):glued.end() + 12].strip()}`")
                break
    for maths in _MATHS.finditer(_TAGS.sub(" ", rendered or "")):
        # "f(5) = -6 = -6": a substitution simplified as it is shown (Careful's tangent, 2026-12-30). From the second equals
        # sign on: "0 = 0" alone is a statement.
        parts = [part.strip(" &.,;") for part in re.split(r"(?<![<>!:])=", _readable(maths.group(1) or maths.group(2) or ""))]
        twice = next((a for a, b in zip(parts[1:], parts[2:]) if a and a == b), "")
        if twice:
            problems.append(f"the same value twice in a row: `= {twice[:40]} = {twice[:40]}`")
            break
    stray = _unbalanced(rendered)
    if stray:
        problems.append(f"a maths delimiter `{stray}` left open or closed twice")
    return problems


def display_problems(xml: str, client, seeds: list, first_render: dict = None, first_seed: str = "",
                     feedback: dict = None) -> list:
    """
    Retry feedback, one line per field and kind of problem, naming the
    first variant it was seen on ([] when every variant reads well).
    `first_render` is the render the check already has, for `first_seed`,
    so that variant is not rendered again. A variant the engine can't
    render is skipped: /render's own failure is reported elsewhere.
    `feedback` is {seed: [(label, html)]}, each PRT's feedback after each
    test case as /test showed it (stack_api_client.branch_feedback): read
    the same way, so every branch the tests reach is read too.
    """
    from agents.stack_api_client import _xml_with_seeds

    renders = {}
    if first_render is not None:
        renders[first_seed] = first_render
    to_render = [seed for seed in seeds if seed not in renders]
    if to_render:
        with ThreadPoolExecutor(max_workers=RENDERS_AT_ONCE) as pool:
            replies = pool.map(lambda seed: client.render(_xml_with_seeds(xml, [seed])), to_render)
            for seed, (data, error) in zip(to_render, replies):
                if error is None and data:
                    renders[seed] = data
    found = {}  # (field, problem kind) -> line
    boxes = _INPUT_NAMES.findall(xml or "")
    markdown = _markdown_fields(xml)
    if _BREAK_BEFORE_VALUE.search(xml or ""):
        found[("source", "a line break straight before a value")] = (
            "The source: a line break straight before a value, `\\\\{@`, which shows a column vector wrongly.")
    for seed in seeds:
        data = renders.get(seed)
        if not data:
            continue
        unseen = [box for box in boxes if f"[[input:{box}]]" not in data.get("questionrender", "")]
        if unseen:
            found.setdefault(("questionrender", "an answer box not on the page"),
                             f"Variant {seed}, question text: an answer box not on the page: "
                             f"{', '.join(unseen)}, so the student can't answer it.")
        for field, label in (("questionrender", "question text"), ("questionsamplesolutiontext", "worked solution")):
            for problem in text_problems(data.get(field, ""), markdown=field in markdown):
                kind = problem.split(":")[0]
                found.setdefault((field, kind), f"Variant {seed}, {label}: {problem}.")
            root = _ROOT_AS_POWER.search(data.get(field, "") or "") if "sqrt" in (xml or "") else None
            if root:
                found.setdefault((field, "a root shown as a power"),
                                 f"Variant {seed}, {label}: a root shown as a power: `{root.group(0)}`.")
        for maths in _MATHS.finditer(_TAGS.sub(" ", _CODE.sub(" ", data.get("questionrender", "") or ""))):
            inner = _readable(maths.group(1) or maths.group(2) or "")
            needless = _NEEDLESS_BRACKETS.search(inner)
            if needless:
                found.setdefault(("questionrender", "a number in brackets it doesn't need"),
                                 f"Variant {seed}, question text: a number in brackets it doesn't need: "
                                 f"`{_context(inner, needless.start(), needless.end())}`.")
                break
        solution = _readable(data.get("questionsamplesolutiontext", ""))
        if _SCRIPTS.search(solution) and not _SCRIPTS.search(_readable(data.get("questionrender", ""))):
            found.setdefault(("questionsamplesolutiontext", "another script than the question"),
                             f"Variant {seed}, worked solution: written in another script than the question.")
    for seed in seeds:
        for label, html in (feedback or {}).get(seed, []):
            for problem in text_problems(html, markdown="feedback" in markdown):
                kind = problem.split(":")[0]
                found.setdefault((label, kind), f"Variant {seed}, {label}: {problem}.")
    return _lines(found)


# Problems where the maths is right and only its writing is clumsy (Michele, 2026-11-26: "non penso che dovrebbe
# bloccare la build, dovrebbe risultare come passata, ma con un messaggio allo user"): told, never blocking. The
# others show the student a broken text (a value never printed, Maxima or Markdown as typed, lost LaTeX, an open
# delimiter, a box not on the page) and still fail the round.
COSMETIC_KINDS = ("a sign written twice", "a bare negative factor", "a coefficient 0 or ±1 printed", "a root shown as a power",
                  "a number in brackets it doesn't need", "the same value twice in a row")


def _lines(found: dict) -> list:
    """The problems' lines, then each kind's advice once."""
    if not found:
        return []
    advice = []
    for _field, kind in found:
        line = _ADVICE.get(kind, "SIGNS")
        line = _SIGNS if line == "SIGNS" else line
        if line not in advice and not kind.startswith("a maths delimiter"):
            advice.append(line)
    if any(kind.startswith("a maths delimiter") for _field, kind in found) and _SIGNS not in advice:
        advice.append(_SIGNS)   # as before 2026-11-03: the delimiter problem came with the signs' advice
    return list(found.values()) + advice


def split_display_problems(lines: list) -> tuple:
    """(what blocks, what is only told) from display_problems' lines: a cosmetic kind (COSMETIC_KINDS) and the
    advice that goes with cosmetic kinds alone are told; everything else blocks."""
    def cosmetic(line: str) -> bool:
        return any(f": {kind}:" in line for kind in COSMETIC_KINDS)
    problems = [line for line in lines if line.startswith(("Variant ", "The source:"))]
    advice = [line for line in lines if line not in problems]
    blocking = [line for line in problems if not cosmetic(line)]
    told = [line for line in problems if cosmetic(line)]
    # With a blocking line the round fails anyway: the cosmetic ones and the advice go with it, to fix together.
    return (blocking + told + advice, []) if blocking else ([], told + advice)
