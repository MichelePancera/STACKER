"""
Functions the question calls that neither Maxima nor STACK has, found before
the STACK-API check (2026-10-21; PROJECT_LOG.md of that day).

WHY. Maxima doesn't fail on an unknown function: `setequal(a, b)` simply
stays `setequal(a, b)`, a flag built on it is never true, and the PRT marks
every answer wrong without an error anywhere. On 2026-09-02 that cost 8
failed checks over two sessions (`setequal`, from a recipe in the plan), with
`ATAlgEquiv_SA_not_logic` as STACK's only clue. The Test bank's
parametric_cartesian_line_3d still calls `subtract`; 18 bank questions call
`floatp`, which is Lisp's, not Maxima's (`floatnump` is).

HOW. The names the question's Maxima calls (agents/forbidden_names.py's
maxima_names), minus the ones it defines itself (`f(x) := ...`,
`f: lambda(...)`, a function's own parameters), Maxima's keywords and every
function STACK's security map lists, are put to the engine in one /render
of the draft: `fboundp('name)` for each, in the question text, so the
question variables have already run and a library the question includes
counts. The proof library's constructors (`proof(...)`) are inert by
design, so they count as known too. A name the engine says is no function is a local
problem: the Author is re-asked without spending a round. When the engine
can't answer (the draft doesn't render, a test double with no render), this
says nothing: the STACK-API check that follows reports what is wrong.
"""

import difflib
import re

from agents.forbidden_names import _STRING_OR_COMMENT, _maxima_stretches, maxima_names
from agents.stack_forbidden_names import FORBIDDEN_FUNCTIONS, KNOWN_FUNCTIONS

# Words Maxima writes with a parenthesis after them that are not calls.
_KEYWORDS = {"if", "then", "else", "elseif", "and", "or", "not", "do", "for", "while",
             "unless", "thru", "step", "from", "in", "next"}
# STACK's compile-time constructs: handled before Maxima runs, so no fboundp knows them.
_COMPILE_TIME = {"castext", "stack_include", "stack_include_contrib"}
# STACK's real intervals and sets: containers with a display and no definition, so no fboundp knows them, and the security
# map lists none. `oo(h,inf)`, copied from STACK's own page, cost an author a whole try (T50, 2026-12-30).
_INERT = {"oo", "oc", "co", "cc", "realset"}
# `f(a, b) :=` and `f: lambda(` define f; a definition's parameters (`[sp]`) are names it may call.
_DEFINITION = re.compile(r"(?<![A-Za-z0-9_%])([A-Za-z_%][A-Za-z0-9_%]*)\s*\(([^()]*)\)\s*:=")
_LAMBDA_VARIABLE = re.compile(r"(?<![A-Za-z0-9_%])([A-Za-z_%][A-Za-z0-9_%]*)\s*:\s*lambda\s*\(")
_LAMBDA_PARAMETERS = re.compile(r"lambda\s*\(\s*\[([^\]]*)\]")
_DEFINE = re.compile(r"define\s*\(\s*([A-Za-z_%][A-Za-z0-9_%]*)\s*\(")
_IDENTIFIER = re.compile(r"[A-Za-z_%][A-Za-z0-9_%]*")
_PROBE = re.compile(r"FBPROBE\[(.*?)\]FBPROBE", re.S)


def _defined_here(text: str) -> set:
    """The function names the fields define, and the parameters of their definitions and lambdas."""
    code = "\n".join(_STRING_OR_COMMENT.sub('""', text[start:end]) for start, end, _ in _maxima_stretches(text))
    names = set(_LAMBDA_VARIABLE.findall(code)) | set(_DEFINE.findall(code))
    for name, parameters in _DEFINITION.findall(code):
        names.add(name)
        names |= set(_IDENTIFIER.findall(parameters))
    for parameters in _LAMBDA_PARAMETERS.findall(code):
        names |= set(_IDENTIFIER.findall(parameters))
    return names


def called_names(text: str) -> dict:
    """
    {name: where it is first called} for every call the engine has to vouch
    for: not defined here, not a keyword, and not in STACK's security map
    (which lists the inert containers fboundp can't see, `stackunits`,
    `equal`; a forbidden one is agents/forbidden_names.py's to report).
    """
    defined = _defined_here(text) | _KEYWORDS | _COMPILE_TIME | _INERT | KNOWN_FUNCTIONS | FORBIDDEN_FUNCTIONS
    calls = {}
    for name, is_call, _, _, where in maxima_names(text):
        if is_call and name not in defined:
            calls.setdefault(name, where)
    return calls


def _with_probe(xml: str, names: list) -> str:
    """
    The draft with `FBPROBE[...]FBPROBE` at the start of its question text:
    for each name, is it a function, or one of the proof library's
    constructors (`proof(...)`, inert by design; STACK's `proof_types`)?
    """
    probe = "FBPROBE{#[" + ",".join(
        f"fboundp('{name}) or member('{name}, proof_types)" for name in names) + "]#}FBPROBE"
    return re.sub(r"(<questiontext[^>]*>\s*<text>(?:<!\[CDATA\[)?)", lambda m: m.group(1) + probe, xml, count=1)


# Lisp's own names, and what they are called in Maxima: close spelling would name the wrong one.
_MEANT = {"floatp": "floatnump"}


def meant(name: str) -> str:
    """The function of Maxima's or STACK's that `name` was probably meant to be, "" when none is close: one that `name` only writes longer
    (`rand_with_prohibited_values`, typed by an expert from memory, T27, 2026-12-31), or nearly the same letters."""
    if name in _MEANT:
        return _MEANT[name]
    shorter = [known for known in KNOWN_FUNCTIONS - FORBIDDEN_FUNCTIONS if len(known) > 7 and name.startswith(known)]
    return max(shorter, key=len) if shorter else next(iter(difflib.get_close_matches(name, KNOWN_FUNCTIONS - FORBIDDEN_FUNCTIONS, 1, 0.85)), "")


def unknown_functions(fields_text: str, xml: str, client) -> list:
    """[(name, where it is first called)] for each name the question calls that the engine says is no function; [] when it can't tell."""
    calls = called_names(fields_text)
    if not calls or client is None:
        return []
    from agents.review_checks import _on_seed  # it imports the STACK-API client, which imports a lot
    names = sorted(calls)
    try:
        on_seed, _seed, _note = _on_seed(_with_probe(xml, names), None)
        data, error = client.render(on_seed)
    except Exception:  # noqa: BLE001 - no engine, or a test double without render: the real check says the rest
        return []
    found = _PROBE.search((data or {}).get("questionrender", "")) if error is None else None
    if not found:
        return []
    answers = [answer.strip() for answer in found.group(1).split(",")]
    if len(answers) != len(names):
        return []
    return [(name, calls[name]) for name, answer in zip(names, answers) if answer == "false"]


def unknown_function_problems(fields_text: str, xml: str, client) -> list:
    """One line for each, for an author to put right."""
    return [
        f"`{name}(` in {where}: neither Maxima nor STACK has a function {name}, and Maxima "
        f"doesn't stop on it: the call stays as written and anything built on it is never true. "
        f"{f'Did you mean `{meant(name)}`?' if meant(name) else 'Use the function you meant, or define it in the question.'}"
        for name, where in unknown_functions(fields_text, xml, client)
    ]


def unknown_functions_in(xml: str, client) -> list:
    """The same for a whole question, in words for the person: the hand editor's check and Analyze."""
    from agents.human_edit import fields_text_from_xml
    try:
        found = unknown_functions(fields_text_from_xml(xml), xml, client)
    except ValueError:   # a question the fields can't show: STACK's own check is all there is
        return []
    return [f"There is no function {name} in Maxima or STACK{f': did you mean {meant(name)}?' if meant(name) else '.'} "
            "Maxima doesn't stop on it: it leaves the call as it is written, and what is built on it comes out wrong." for name, _ in found]
