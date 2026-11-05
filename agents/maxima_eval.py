"""
Maxima tried on the engine while the Maxima author writes (the maxima_eval code tool, 2026-11-05).

WHY. On the bench, 23% of the Small steps Maxima author's failures (733 across 571 builds) were Maxima
errors found only when the whole question rendered: `inpart` past the end of a list, `fullmap` on the
wrong structure, a CAS timeout, a choice box with no correct option. Michele asked for a link to Maxima
"to see whether things run as expected". The local STACK-API already runs Maxima (goemaxima): what was
missing is a way for the author to try an expression before it replies.

HOW. The Maxima author may reply with lines `EVAL: <statements>` instead of its answer, as it may with
`ASK:` lines for the documentation (agents/small_steps.py's _ask). Code puts each line in a minimal
STACK question, after the question variables the build has so far, renders it on a few variants, and
sends back the value of the last statement on each, or the engine's error, then asks again. Nothing here
calls a model, and nothing raises: an engine that can't be reached gives one plain line, and the author
replies without it.
"""

import html
import re

from agents.stack_forbidden_names import KNOWN_FUNCTIONS

# At most this many EVAL lines are run from one reply, each on at most this many variants: enough to try
# a few expressions on different draws, few enough that the reply stays short for a small model.
MAX_EVAL_LINES = 5
EVAL_VARIANTS = 3
# The deployed seeds the variants are drawn with: the same first seeds the build's own checks use
# (agents/stack_api_client.py's with_check_seeds deploys 1..10), so "variant 2" here is variant 2 there.
EVAL_SEEDS = tuple(range(1, EVAL_VARIANTS + 1))
# The name the last statement's value is kept in, and the markers it is read between in the render.
VALUE_NAME = "stackeval_value"
_VALUE = re.compile(r"EVALVALUE\[(.*?)\]EVALVALUE", re.S)
# How much of a value or an error goes back: an error's first lines say what went wrong.
SHOWN = 300
# One EVAL line: `EVAL: a: rand(5)+2; factor(x^2-a^2)`, backticks around the code allowed.
EVAL_LINE = re.compile(r"^\s*EVAL:\s*(.+?)\s*$", re.M)
_CALL = re.compile(r"^([A-Za-z_%][A-Za-z0-9_%]*)\s*\(.*\)$", re.S)
_FIELD_ERROR = re.compile(r'^The field "[^"]*" generated the following error:\s*(.*)$')
_UNREACHABLE = "Could not reach"
_THEN = "Now reply in the format asked."


def parse_evals(reply: str) -> list:
    """The snippets of a reply's `EVAL:` lines, in order (backticks around one taken off)."""
    snippets = []
    for line in EVAL_LINE.findall(reply or ""):
        snippet = line.strip().strip("`").strip()
        if snippet:
            snippets.append(snippet)
    return snippets


def strip_evals(reply: str) -> str:
    """The reply without its EVAL lines: what is left is read as the step's format."""
    return EVAL_LINE.sub("", reply or "")


def _statements(snippet: str) -> list:
    """The snippet's statements, split at a `;` or `$` outside strings and brackets, empty ones left out."""
    statements, current, depth, in_string, escaped = [], [], 0, False, False
    for char in snippet:
        if in_string:
            current.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(depth - 1, 0)
        elif char in ";$" and depth == 0:
            statements.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    statements.append("".join(current).strip())
    return [s for s in statements if s]


def _code(code_before: str, snippet: str) -> str:
    """The question variables: the build's so far, then the snippet with its last value kept in VALUE_NAME."""
    statements = _statements(snippet)
    if not statements:
        statements = ["false"]
    *first, last = statements
    lines = [code_before.strip()] if (code_before or "").strip() else []
    lines += [f"{statement};" for statement in first]
    lines.append(f"{VALUE_NAME}: ({last});")
    return "\n".join(lines)


def eval_xml(code_before: str, snippet: str, seeds=EVAL_SEEDS) -> str:
    """
    A minimal STACK question that runs `code_before` then `snippet` as its question variables and shows
    the last statement's value between markers, with `seeds` deployed (the same frame as
    agents/small_steps_sheet.py's check_xml).
    """
    cdata = _code(code_before, snippet).replace("]]>", "]]]]><![CDATA[>")
    deployed = "".join(f"<deployedseed>{seed}</deployedseed>" for seed in seeds)
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<quiz><question type=\"stack\"><name><text>maxima eval</text></name>"
            f"<questiontext format=\"html\"><text><![CDATA[<p>EVALVALUE[{{#{VALUE_NAME}#}}]EVALVALUE</p>]]></text>"
            "</questiontext><generalfeedback format=\"html\"><text></text></generalfeedback><defaultgrade>1</defaultgrade>"
            "<penalty>0</penalty><hidden>0</hidden><idnumber></idnumber><stackversion><text></text></stackversion>"
            f"<questionvariables><text><![CDATA[{cdata}]]></text></questionvariables>"
            "<specificfeedback format=\"html\"><text></text></specificfeedback>"
            f"<questionnote format=\"html\"><text></text></questionnote>{deployed}</question></quiz>")


def _short(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= SHOWN else text[:SHOWN].rstrip() + " ..."


def _error(error: str, snippet: str = "") -> str:
    """
    The engine's error as the author can act on it: its lines said once (STACK repeats the message after
    naming the field), STACK's HTML taken off, and the `stackeval_value: (...)` wrapper code put around
    the last statement given back as the author wrote it. Review of 2026-11-05: for `[a, a+1` the raw
    error said "You are closing ( before its contents are complete, in ... stackeval_value: ([a, a+1);",
    a `(` the author never wrote, so a small model was pointed at the wrong fix.
    """
    error = html.unescape(re.sub(r"<[^>]+>", "", error or ""))
    wrapper_named = VALUE_NAME in error
    statements = _statements(snippet)
    if statements:
        error = error.replace(f"{VALUE_NAME}: ({statements[-1]});", f"{statements[-1]};")
    lines = []
    for line in error.splitlines():
        line = line.strip()
        repeated = _FIELD_ERROR.match(line)
        if not line or line in lines or (repeated and repeated.group(1).strip() in lines):
            continue
        lines.append(line)
    shown = _short(" ".join(lines))
    if wrapper_named:
        # Said after the trim, so it is never cut off: the engine's line and character count include the
        # wrapper, and a `(` it names may be the wrapper's. DRAFT for Michele
        shown += (f" (to show its value, code ran your last statement as {VALUE_NAME}: (...); a `(` or a "
                  "position the engine names may come from that)")
    return shown


def _timed_out(error: str) -> bool:
    return bool(re.search(r"timed? ?out", error or "", re.I))


def _unreachable(error: str) -> bool:
    """
    Nothing answered: the client couldn't connect. A read timeout also says "Could not reach" (requests
    gives up waiting for an answer that is being computed), but there the engine was reached and the
    computation is slow. A connect timeout ("ConnectTimeoutError ... timed out") is a host that is down:
    review of 2026-11-05, which found it reported as a slow computation, the author told its `1+1` was
    too slow, and every line and variant waiting out the client's 30 s.
    """
    return _UNREACHABLE in (error or "") and "Read timed out" not in error


def _unevaluated(snippet: str, value: str) -> bool:
    """
    The value is the call as written (`to_string(x)` gives `to_string(x)`): Maxima keeps a call to a
    function it doesn't know, with no error (agents/unknown_functions.py). A function STACK knows, such
    as `sin(x)`, may rightly stay as it is, so it is not flagged.
    """
    statements = _statements(snippet)
    last = statements[-1] if statements else ""
    called = _CALL.match(last)
    if not called or called.group(1) in KNOWN_FUNCTIONS:
        return False
    return re.sub(r"\s+", "", last) == re.sub(r"\s+", "", value)


def _one(client, code_before: str, snippet: str, seed) -> tuple:
    """(what to show for one variant, how it went: "ok", "timeout" or "unreachable")."""
    try:
        data, error = client.render(eval_xml(code_before, snippet, seeds=(seed,)))
    except Exception:  # noqa: BLE001 - no engine, or a client without render: EVAL is just unavailable
        return "", "unreachable"
    if error:
        if _unreachable(error):
            return "", "unreachable"
        if _timed_out(error):
            return ("the engine timed out: the computation took too long (try a simpler expression, or "
                    "smaller values)"), "timeout"
        return f"error: {_error(error, snippet)}", "ok"
    found = _VALUE.search((data or {}).get("questionrender", "") or "")
    if not found:
        return "the engine showed no value", "ok"
    value = html.unescape(re.sub(r"<[^>]+>", "", found.group(1))).strip()
    if _unevaluated(snippet, value):
        return f"{_short(value)} (Maxima returned it unevaluated: is the function name right?)", "ok"
    return _short(value), "ok"


def run_evals(client, snippets: list, code_before: str = "") -> str:
    """
    The engine's answers to the EVAL lines, as the message the author reads next. At most
    MAX_EVAL_LINES lines, each on EVAL_VARIANTS variants (one when nothing in it is random). Never raises.
    """
    unavailable = ("EVAL RESULTS: the local STACK engine can't be reached now, so EVAL is unavailable. "
                   f"{_THEN}")
    if client is None:
        return unavailable
    lines = [f"EVAL RESULTS (the local STACK engine, on {EVAL_VARIANTS} variants):"]
    for snippet in snippets[:MAX_EVAL_LINES]:
        lines.append(f"EVAL: {snippet}")
        random = "rand" in f"{code_before}\n{snippet}"
        shown, timed_out = [], False
        for seed in (EVAL_SEEDS if random else EVAL_SEEDS[:1]):
            result, status = _one(client, code_before, snippet, seed)
            if status == "unreachable":
                return unavailable
            shown.append(result)
            if status == "timeout":
                # The other draws would most likely time out too, each costing the engine's ~10 s (review of
                # 2026-11-05: three variants of one endless loop took 30 s): the line stops at the first.
                timed_out = True
                break
        if not random:
            lines.append(f"  every variant (nothing random): {shown[0]}")
        elif timed_out:
            lines += [f"  variant {number}: {result}" for number, result in enumerate(shown, 1)]
            if len(shown) < EVAL_VARIANTS:
                lines.append("  (the other variants were not run)")  # DRAFT for Michele
        elif len(set(shown)) == 1:
            # The same on every draw (sin(x) after a random draw it doesn't use): said once, the reply short.
            lines.append(f"  all {len(shown)} variants: {shown[0]}")
        else:
            lines += [f"  variant {number}: {result}" for number, result in enumerate(shown, 1)]
    if len(snippets) > MAX_EVAL_LINES:
        lines.append(f"(only the first {MAX_EVAL_LINES} EVAL lines were run)")
    lines.append(_THEN)
    return "\n".join(lines)
