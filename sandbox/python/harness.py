"""
Runs an agent's Python inside the sandbox container and prints its rows as Maxima (2026-12-02).

WHAT THIS IS. The program the container runs (sandbox/python/Dockerfile). It reads the agent's script on
stdin, runs it, takes the list it leaves in `rows`, turns every value into Maxima and prints one JSON object
between two markers, which agents/python_sandbox.py reads back. It never runs outside the container: the
container is the guard (no network, read-only, limits), this file only reads what the script made.

THE CONTRACT. `rows` is a list of dicts, all with the same keys; each key is a variable name of the question,
each value one of: an integer, a fraction (fractions.Fraction or a SymPy Rational), True/False, a SymPy
Matrix of those, or a list/tuple of those. Anything else (a float, a string, a symbolic expression) is
refused, naming the row and the key: the question's own Maxima builds expressions from these values.

The random generator is seeded (0) before the script runs, so the same script gives the same rows.
"""

import json
import random
import sys
import traceback
from fractions import Fraction

MARKER = "SANDBOXROWS"
MAX_ROWS = 50

try:  # SymPy is in the image; the converter still works without it, for the app's own tests.
    import sympy
except ImportError:  # pragma: no cover - the image has it
    sympy = None


class Refused(ValueError):
    pass


def _maxima_number(p: int, q: int) -> str:
    if q == 1:
        return str(p)
    return f"{p}/{q}" if p >= 0 else f"-{-p}/{q}"


def to_maxima(value, where: str) -> str:
    """One value as Maxima, or Refused naming where it is and what it is."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Fraction):
        return _maxima_number(value.numerator, value.denominator)
    if sympy is not None:
        if isinstance(value, sympy.MatrixBase):
            if value.rows == 0 or value.cols == 0:
                raise Refused(f"{where} is an empty matrix")
            lines = ["[" + ",".join(to_maxima(value[i, j], where) for j in range(value.cols)) + "]"
                     for i in range(value.rows)]
            return "matrix(" + ",".join(lines) + ")"
        if isinstance(value, sympy.Basic) and value.is_Rational:
            return _maxima_number(int(value.p), int(value.q))
        if value is sympy.true or value is sympy.false:
            return "true" if value is sympy.true else "false"
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(to_maxima(item, where) for item in value) + "]"
    kind = type(value).__name__
    hint = " (use fractions.Fraction or sympy.Rational, not a float)" if isinstance(value, float) else ""
    raise Refused(f"{where} is a {kind}: {value!r:.60}{hint}. A value is an integer, a fraction, true/false, "
                  "a matrix or a list of these")


def read_rows(rows) -> dict:
    """{"names": [...], "rows": [[maxima, ...], ...]} from the script's `rows`, or Refused."""
    if not isinstance(rows, (list, tuple)):
        raise Refused(f"`rows` is a {type(rows).__name__}; it must be a list of dicts")
    if not rows:
        raise Refused("`rows` is empty: no variant met your conditions")
    if len(rows) > MAX_ROWS:
        raise Refused(f"`rows` has {len(rows)} rows; at most {MAX_ROWS} (keep the first ones with rows = rows[:{MAX_ROWS}])")
    names = None
    out, seen = [], {}
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise Refused(f"row {number} is a {type(row).__name__}; each row is a dict, name -> value")
        keys = [str(key) for key in row]
        if names is None:
            names = keys
        elif sorted(keys) != sorted(names):
            raise Refused(f"row {number} has the names {keys}, row 1 has {names}: every row has the same names")
        values = [to_maxima(row[name], f"row {number}, `{name}`") for name in names]
        key = tuple(values)
        if key in seen:
            raise Refused(f"rows {seen[key]} and {number} are the same variant: keep each one once")
        seen[key] = number
        out.append(values)
    return {"names": names, "rows": out}


def script_error(error: BaseException, script: str) -> str:
    """The error as the agent can act on it: the lines of its own code it went through, and the error itself."""
    lines = script.splitlines()
    frames = [frame for frame in traceback.extract_tb(error.__traceback__) if frame.filename == "variants.py"]
    if isinstance(error, SyntaxError) and error.lineno:
        frames = []
    where = [f"line {frame.lineno}: {lines[frame.lineno - 1].strip() if 0 < (frame.lineno or 0) <= len(lines) else ''}"
             for frame in frames[-3:]]
    what = traceback.format_exception_only(type(error), error)[-1].strip()
    return "\n".join(where + [what[:400]])


def main() -> None:
    script = sys.stdin.read()
    random.seed(0)
    space = {"__name__": "__variants__"}
    try:
        exec(compile(script, "variants.py", "exec"), space)
        if "rows" not in space:
            raise Refused("the code never sets `rows`")
        result = read_rows(space["rows"])
    except Refused as refusal:
        result = {"error": str(refusal)}
    except BaseException as error:  # noqa: BLE001 - the script's own error, told back to the agent
        result = {"error": script_error(error, script)}
    sys.stdout.write(f"\n{MARKER}{json.dumps(result)}{MARKER}\n")


if __name__ == "__main__":
    main()
