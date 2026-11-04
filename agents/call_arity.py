"""
A call to one of STACK's own functions with the wrong number of arguments,
caught before the STACK-API (2026-10-21; PROJECT_LOG.md of that day).

WHY. `rand_with_prohib(lower, upper, list)` written with its first two
arguments as one list cost a round twice (2026-10-02 and 2026-10-20), and
`parsons_answer` with a third argument one on 2026-07-04. STACK's message is
clear ("Too few arguments supplied to rand_with_prohib(lower,upper,list)"),
but it comes from the STACK-API, a round later. STACK's own functions are
defined in its Maxima files, so their parameters are known in advance
(agents/stack_forbidden_names.py's STACK_SIGNATURES, written by
tools/stack_forbidden_names.py).

WHAT IT DOES. For each call in the Maxima of the Author's fields
(agents/forbidden_names.py reads them) to a function STACK defines and the
question doesn't redefine, it counts the arguments, and names any call with
too few or too many, with the parameters STACK expects. Maxima's own
built-ins are not covered: their parameters are in Lisp.
"""

from agents.forbidden_names import _STRING_OR_COMMENT, _maxima_stretches, maxima_names
from agents.stack_forbidden_names import STACK_SIGNATURES
from agents.unknown_functions import _defined_here

_OPEN, _CLOSE = "([{", ")]}"


def _masked(text: str) -> str:
    """The fields text with the strings and comments inside its Maxima blanked out (same length)."""
    chars = list(text)
    for start, end, _ in _maxima_stretches(text):
        for match in _STRING_OR_COMMENT.finditer(text, start, end):
            chars[match.start():match.end()] = " " * (match.end() - match.start())
    return "".join(chars)


def _argument_count(code: str, name_start: int):
    """How many arguments the call starting at `name_start` passes, or None if its parentheses don't close."""
    position = code.index("(", name_start)
    depth, commas, content = 0, 0, False
    for char in code[position:]:
        if char in _OPEN:
            depth += 1
            if depth == 1:
                continue
        elif char in _CLOSE:
            depth -= 1
            if depth == 0:
                return commas + 1 if content else 0
        elif char == "," and depth == 1:
            commas += 1
        if depth >= 1 and not char.isspace():
            content = True
    return None


def argument_count_problems(text: str) -> list:
    """One line per call to a STACK function with the wrong number of arguments."""
    code = _masked(text)
    redefined = _defined_here(text)
    problems = []
    for name, is_call, _, start, where in maxima_names(text):
        if not is_call or name not in STACK_SIGNATURES or name in redefined:
            continue
        count, variadic, parameters = STACK_SIGNATURES[name]
        given = _argument_count(code, start)
        least = count - 1 if variadic else count
        if given is None or (given >= least and (variadic or given == count)):
            continue
        expected = f"at least {least}" if variadic else str(count)
        line = (f"`{name}(` in {where}: STACK's {name}({parameters}) takes {expected} "
                f"argument{'s' if expected != '1' else ''}; this call passes {given}.")
        if line not in problems:
            problems.append(line)
    return problems
