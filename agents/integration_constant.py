"""
The model answer of an input graded by Int must carry its constant of
integration (2026-10-21; PROJECT_LOG.md of that day).

WHY. STACK's Int test wants the student's answer with a constant (`+c`), so
the input's model answer, which the qtests submit and "show the correct
answer" prints, needs one too. On 2026-10-20 the Author wrote
`ta3: -(2*x^3)/3+6*x^2-10*x` for an Int node: every qtest of that part failed
with `ATInt_const`, a round later. The Calculus sheet says so; the Author had
it and missed it.

WHAT IT DOES. For each PRT node whose TEST is Int and whose SANS is an input
(unless its TESTOPTIONS say NOCONST), it follows that input's TANS through
the question variables. If nothing is left but numbers, known constants,
function names and the variable of integration, there is no constant, and
that is a local problem: the Author is re-asked in the same round.
"""

import re

from agents.author_fields import parse_author_fields
from agents.forbidden_names import _STRING_OR_COMMENT
from agents.prt_qtest_format import parse_prt_spec
from agents.text_sections import iter_top_level_blocks

_IDENTIFIER = re.compile(r"(?<![A-Za-z0-9_%])([A-Za-z_%][A-Za-z0-9_%]*)(\s*\()?")
# Names that are never a constant of integration.
_NOT_A_CONSTANT = {"%pi", "%e", "%i", "%gamma", "%phi", "pi", "e", "i", "j", "inf", "minf",
                   "true", "false", "and", "or", "not", "if", "then", "else", "elseif"}


def _assignments(question_variables: str) -> dict:
    """{name: expression} for each `name: expression;` of the question variables (the last one wins)."""
    code = _STRING_OR_COMMENT.sub('""', question_variables or "")
    found = {}
    for statement in re.split(r"[;$]", code):
        match = re.match(r"\s*([A-Za-z_%][A-Za-z0-9_%]*)\s*:(?![:=])(.*)", statement, re.S)
        if match:
            found[match.group(1)] = match.group(2)
    return found


def _free_symbols(expression: str, assignments: dict, seen: set) -> set:
    """The symbols an expression leaves free once each question variable in it is replaced by its own definition."""
    free = set()
    for match in _IDENTIFIER.finditer(expression):
        name, is_call = match.group(1), bool(match.group(2))
        if is_call or name in _NOT_A_CONSTANT:
            continue
        if name in assignments:
            if name not in seen:
                seen.add(name)
                free |= _free_symbols(assignments[name], assignments, seen)
        else:
            free.add(name)
    return free


def integration_constant_problems(text: str) -> list:
    """One line per input an Int node grades whose model answer has no constant of integration."""
    try:
        fields = parse_author_fields(text)
    except ValueError:
        return []  # the local checks report fields that don't parse
    tans_by_input = {spec.name: spec.tans for spec in fields.inputs}
    assignments = _assignments(fields.question_variables)
    problems = []
    for label, body in iter_top_level_blocks(fields.prt_spec, {"PRT"}):
        prt_name = label[len("PRT "):].strip()
        try:
            nodes = parse_prt_spec(prt_name, body, require_tans=False).nodes
        except ValueError:
            continue
        for index, node in enumerate(nodes):
            options = [option.strip() for option in node.testoptions.strip().strip("[]").split(",") if option.strip()]
            sans = node.sans.strip()
            if node.test != "Int" or sans not in tans_by_input or "NOCONST" in options:
                continue
            variable = options[0] if options else "x"
            if _free_symbols(tans_by_input[sans], assignments, set()) - {variable}:
                continue
            problems.append(
                f"PRT {prt_name} NODE {index} grades {sans} with Int, which wants the student's answer "
                f"with a constant of integration (+c); {sans}'s model answer ({tans_by_input[sans]}) has none, "
                f"so the qtests and the answer shown to the student fail. Add +c to it."
            )
    return problems
