"""
Tidy an agent's Python before the sandbox runs it (2026-12-02; Michele: "dovremmo avere qualcosa di simile a
tidy maxima per sympy?").

WHAT IT DOES. Like agents/maxima_tidy.py, it mends what has one reading and names the line of anything else,
so a slip costs a free retry, not a run or a round:
- mends: the markdown fences around the code; tabs mixed with spaces at the start of a line;
- names, with its line: a syntax error; an import outside ALLOWED_MODULES; a name that reads or runs
  something outside the code (open, eval, exec, ...); a `__dunder__` attribute; no `rows` set at the top level.

WHAT IT IS NOT. A guard. Python has too many ways round a check of its text; the container is the guard
(agents/python_sandbox.py). This only spares the agent a run that would fail, and keeps the code to the
libraries the image has. Far less to mend than in Maxima: models rarely get Python's syntax wrong (the Maxima
author's syntax errors were 23 of 55 failed rounds in the GLM loops of 2026-11-03, before tidy_maxima).
"""

import ast
import re
from dataclasses import dataclass, field

# What the image has and the code may use (sandbox/python/Dockerfile): the standard library's maths and SymPy.
ALLOWED_MODULES = ("sympy", "fractions", "itertools", "math", "random", "functools", "collections")
# Names that reach outside the code; none is needed to make a list of rows.
FORBIDDEN_NAMES = ("open", "eval", "exec", "compile", "__import__", "input", "breakpoint", "globals", "locals",
                   "vars", "getattr", "setattr", "delattr", "memoryview")
_FENCE = re.compile(r"^\s*```")


class PythonProblem(ValueError):
    """What is wrong with the code, naming its line: the agent's free retry."""


@dataclass
class Tidied:
    code: str
    fixes: list = field(default_factory=list)   # what was mended, in plain words


def tidy(text: str) -> Tidied:
    """The code mended, or PythonProblem naming what isn't."""
    fixes = []
    lines = (text or "").strip("\n").splitlines()
    if any(_FENCE.match(line) for line in lines):
        lines = [line for line in lines if not _FENCE.match(line)]
        fixes.append("took out the ``` fences")
    if any(line[:len(line) - len(line.lstrip())].count("\t") for line in lines):
        lines = [_spaces(line) for line in lines]
        fixes.append("indented with spaces, not tabs")
    code = "\n".join(lines).strip("\n") + "\n"
    if not code.strip():
        raise PythonProblem("The VARIANTS section has no code.")
    try:
        tree = ast.parse(code, filename="variants.py")
    except SyntaxError as error:
        where = f"line {error.lineno}: {(error.text or '').strip()}" if error.lineno else "the code"
        raise PythonProblem(f"Python can't read {where} ({error.msg}).")
    problems = _problems(tree, code.splitlines())
    if problems:
        raise PythonProblem(" ".join(problems))
    return Tidied(code=code, fixes=fixes)


def _spaces(line: str) -> str:
    stripped = line.lstrip()
    return line[:len(line) - len(stripped)].replace("\t", "    ") + stripped


def _problems(tree: ast.AST, lines: list) -> list:
    problems = []

    def at(node: ast.AST) -> str:
        number = getattr(node, "lineno", 0)
        text = lines[number - 1].strip() if 0 < number <= len(lines) else ""
        return f"line {number} (`{text[:80]}`)"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_MODULES:
                    problems.append(f"{at(node)} imports `{alias.name}`: only {', '.join(ALLOWED_MODULES)}.")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in ALLOWED_MODULES or node.level:
                problems.append(f"{at(node)} imports from `{node.module}`: only {', '.join(ALLOWED_MODULES)}.")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            problems.append(f"{at(node)} uses `{node.id}`: the code only makes the list of rows.")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr.endswith("__"):
            problems.append(f"{at(node)} uses `{node.attr}`: not needed to make the rows.")
    if not _sets_rows(tree):
        problems.append("The code never sets `rows` at the top level: end with `rows = [...]`, a list of dicts "
                        "(name -> value), one per variant.")
    return list(dict.fromkeys(problems))


def _sets_rows(tree: ast.Module) -> bool:
    """`rows` assigned (or built in a loop) by a statement of the module itself, not only inside a function."""
    for statement in tree.body:
        for node in ast.walk(statement):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                break
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
                targets = [node.target]
            if any(isinstance(target, ast.Name) and target.id == "rows" for target in targets):
                return True
    return False
