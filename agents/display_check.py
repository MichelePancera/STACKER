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


def _readable(rendered: str) -> str:
    """The rendered HTML as the reader sees it: no tags, no braces or spacing commands, `·` for any times sign."""
    text = html.unescape(_TAGS.sub(" ", rendered or ""))
    text = _DELIMITERS.sub(" ", text).replace("{", "").replace("}", "")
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


def text_problems(rendered: str) -> list:
    """What is wrong in one rendered field, one short description each ([] when nothing is)."""
    problems = []
    readable = _readable(rendered)
    for pattern, what in ((_DOUBLE_SIGN, "a sign written twice"), (_BARE_NEGATIVE_FACTOR, "a bare negative factor")):
        match = pattern.search(readable)
        if match:
            problems.append(f"{what}: `{_context(readable, match.start(), match.end())}`")
    stray = _unbalanced(rendered)
    if stray:
        problems.append(f"a maths delimiter `{stray}` left open or closed twice")
    return problems


def display_problems(xml: str, client, seeds: list, first_render: dict = None, first_seed: str = "") -> list:
    """
    Retry feedback, one line per field and kind of problem, naming the
    first variant it was seen on ([] when every variant reads well).
    `first_render` is the render the check already has, for `first_seed`,
    so that variant is not rendered again. A variant the engine can't
    render is skipped: /render's own failure is reported elsewhere.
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
    for seed in seeds:
        data = renders.get(seed)
        if not data:
            continue
        for field, label in (("questionrender", "question text"), ("questionsamplesolutiontext", "worked solution")):
            for problem in text_problems(data.get(field, "")):
                kind = problem.split(":")[0]
                found.setdefault((field, kind), f"Variant {seed}, {label}: {problem}.")
    if not found:
        return []
    return list(found.values()) + [
        "Compute such an expression in Maxima so it prints in the right form "
        "(e.g. {@x-a@} rather than x - {@a@}), or put the variable in parentheses."
    ]
