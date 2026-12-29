"""
The names STACK forbids in a question's Maxima, copied from STACK's own source
(2026-10-21; PROJECT_LOG.md of that day).

WHY. STACK refuses every identifier its security map
(stack/cas/security-map.json) marks "f": as a function (`concat`, `printf`,
`random`, ...) or as a variable or constant (`key`, `title`, ...). Its
documentation lists none of them ("some are forbidden, use other names"), so
agents/forbidden_names.py checks the Author's fields against a copy of the
map's list, agents/stack_forbidden_names.py, which this script writes. The
same module lists every other function the map knows, for
agents/unknown_functions.py, and the names a student may type
(agents/forbidden_names.py renames a question's variable that takes one).

The copy is a Python module, not a data file: the packaged desktop app ships
the agents/ folder as code only (packaging/build_server.py).

    python tools/stack_forbidden_names.py --write   # refresh the copy from STACK's source
    python tools/stack_forbidden_names.py --check   # does the copy match it? (exit 1 if not)

Where STACK's source is: --stack-dir, else STACK_SOURCE_DIR in .env (a clone
of github.com/maths/moodle-qtype_stack). Nothing is hardcoded to a machine.
Add `--ref v4.15.0` to read a release from the clone whatever it has checked
out (tools/follow_stack.py): the copy should say what a release does, not what
somebody's working branch does. While the STACK-API we run is older than that
release, add `--also v4.13.0` (its version): a function the older one still
refuses stays forbidden (`sqrtdenest`, allowed from 4.15.0), or the Author
would spend a round on it. Drop it when the image moves.
"""

import argparse
import json
import os
import re
import sys
import textwrap
from pathlib import Path

from dotenv import load_dotenv

SECURITY_MAP = Path("stack/cas/security-map.json")
MODULE = Path(__file__).resolve().parent.parent / "agents" / "stack_forbidden_names.py"


def stack_dir(cli_value):
    """The STACK clone to read, from --stack-dir or STACK_SOURCE_DIR."""
    load_dotenv()
    path = cli_value or os.environ.get("STACK_SOURCE_DIR")
    if not path:
        sys.exit("Say where STACK's source is: --stack-dir, or STACK_SOURCE_DIR in .env.")
    root = Path(path)
    if not (root / SECURITY_MAP).exists():
        sys.exit(f"{root} doesn't look like a moodle-qtype_stack clone (no {SECURITY_MAP}).")
    return root


def forbidden_names(root: Path) -> tuple:
    """(functions, variables) the map marks "f", each sorted; a constant counts as a variable."""
    security_map = json.loads((root / SECURITY_MAP).read_text(encoding="utf-8"))
    functions = sorted(name for name, features in security_map.items() if features.get("function") == "f")
    variables = sorted(
        name for name, features in security_map.items()
        if features.get("variable") == "f" or features.get("constant") == "f"
    )
    return functions, variables


def known_functions(root: Path) -> list:
    """
    The functions the map lists and doesn't forbid, sorted: STACK's census of
    what exists, inert ones included (`stackunits(...)`, `equal(a, b)` stay as
    written on purpose), for agents/unknown_functions.py.
    """
    security_map = json.loads((root / SECURITY_MAP).read_text(encoding="utf-8"))
    return sorted(name for name, features in security_map.items()
                  if "function" in features and features["function"] != "f")


# Maxima's own settings among the names a student may type: `logabs: true` in the question variables is how an
# author turns one on, so it is never renamed. The map marks some of them (evflag); the rest are the option
# variables of Maxima's manual, picked by hand from the map's list at STACK 4.15.0.
_SETTINGS = frozenset("""
    besselexpand detout eval expandwrt_denom facsum_combine factlim find_root_abs find_root_error find_root_rel
    float2bf hypergeometric_representation linsolve_params lognumer logsimp matrix_element_add matrix_element_mult
    matrix_element_transpose noeval numer poislim powerdisp radsubstflag ratdenomdivide ratepsilon ratexpand
    ratvars ratweights realonly resultant rombergabs rombergit rombergmin rombergtol rootsconmode rootsepsilon
    scalarmatrixp sinnpiflag solvedecomposes solveexplicit solvefactors solvenullwarn solveradcan solvetrigwarn
    sparse sublis_apply_lambda sumexpand taylor_logexpand taylor_order_coefficients taylor_truncate_polynomials
    taylordepth tlimswitch trigexpandplus trigexpandtimes triginverses trigsign vect_cross zerobern
""".split())


def student_readable_names(root: Path) -> list:
    """
    The names STACK lets every student type (marked "s" as a variable, a constant
    or a function: `mu`, `theta`, `deg`, `sum`), without Maxima's settings, sorted.
    A question variable with such a name can be read by typing it; from 4.15.0
    STACK warns of it and its API runs none of the question's tests.
    """
    security_map = json.loads((root / SECURITY_MAP).read_text(encoding="utf-8"))
    return sorted(name for name, features in security_map.items()
                  if "s" in (features.get("variable"), features.get("constant"), features.get("function"))
                  and re.fullmatch(r"[A-Za-z_]\w*", name) and "evflag" not in features and name not in _SETTINGS)


_DEFINITION = re.compile(r"^([A-Za-z_%][A-Za-z0-9_%]*)\s*\(([^()]*)\)\s*:=", re.M)


def stack_signatures(root: Path) -> dict:
    """
    {name: (number of parameters, takes more?, the parameters as written)} for
    every function STACK's own Maxima defines at the top of a file
    (stack/maxima/*.mac, contrib included): `rand_with_prohib(lower, upper,
    list)` takes exactly 3; a last `[rest]` parameter takes any number more.
    A name defined twice with different parameters is left out.
    """
    found = {}
    files = sorted((root / "stack" / "maxima").glob("*.mac")) + sorted((root / "stack" / "maxima" / "contrib").glob("*.mac"))
    for path in files:
        for match in _DEFINITION.finditer(path.read_text(encoding="utf-8", errors="replace")):
            parameters = [p.strip() for p in match.group(2).split(",")] if match.group(2).strip() else []
            variadic = bool(parameters) and parameters[-1].startswith("[")
            found.setdefault(match.group(1), set()).add((len(parameters), variadic, ", ".join(parameters)))
    return {name: sorted(shapes)[0] for name, shapes in sorted(found.items())
            if len({shape[:2] for shape in shapes}) == 1}


def stack_release(root: Path) -> str:
    """STACK's version as its version.php states it, e.g. "2026062900 (4.13.0 for Moodle 4.2+)"."""
    text = (root / "version.php").read_text(encoding="utf-8")
    version = re.search(r"\$plugin->version\s*=\s*(\d+)", text)
    release = re.search(r"\$plugin->release\s*=\s*'([^']*)'", text)
    return f"{version.group(1) if version else '?'} ({release.group(1) if release else '?'})"


def _tuple_literal(names: list) -> str:
    """A tuple of quoted names, wrapped at 100 columns."""
    if not names:
        return "()"
    body = textwrap.fill(", ".join(f'"{name}"' for name in names) + ",", width=96,
                         initial_indent="    ", subsequent_indent="    ", break_on_hyphens=False)
    return "(\n" + body + "\n)"


def _dict_literal(signatures: dict) -> str:
    """{name: (count, variadic, "params")}, one entry per line."""
    if not signatures:
        return "{}"
    lines = [f"    {name!r}: ({count}, {variadic}, {params!r}),"
             for name, (count, variadic, params) in signatures.items()]
    return "{\n" + "\n".join(lines) + "\n}"


def module_text(functions: list, variables: list, release: str, known: list = (), signatures: dict = None,
                readable: list = (), older: list = ()) -> str:
    """The text of agents/stack_forbidden_names.py."""
    return (
        '"""\n'
        "The names STACK forbids in a question's Maxima: every identifier its\n"
        'security map (stack/cas/security-map.json) marks "f"; and the other\n'
        "functions the map lists. Written by tools/stack_forbidden_names.py\n"
        "--write from STACK " + release + "; don't edit it by hand.\n"
        "agents/forbidden_names.py and agents/unknown_functions.py read it.\n"
        '"""\n\n'
        f"STACK_RELEASE = \"{release}\"\n\n"
        "# Called as a function: `printf(...)`.\n"
        f"FORBIDDEN_FUNCTIONS = frozenset({_tuple_literal(functions)})\n\n"
        "# Among them, those only an older STACK we still run refuses (--also).\n"
        f"FORBIDDEN_IN_OLDER = frozenset({_tuple_literal(list(older))})\n\n"
        "# Read or set as a variable (constants included): `key: 3`.\n"
        f"FORBIDDEN_VARIABLES = frozenset({_tuple_literal(variables)})\n\n"
        "# Every other function the map lists: it exists, if only as an inert container.\n"
        f"KNOWN_FUNCTIONS = frozenset({_tuple_literal(list(known))})\n\n"
        "# Names every student may type, Maxima's settings left out: a question variable called so can be read by them.\n"
        f"STUDENT_READABLE = frozenset({_tuple_literal(list(readable))})\n\n"
        "# The functions STACK's own Maxima defines: {name: (parameters, a last [rest]?, as written)}.\n"
        f"STACK_SIGNATURES = {_dict_literal(signatures or {})}\n"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true", help="refresh agents/stack_forbidden_names.py")
    action.add_argument("--check", action="store_true", help="compare it with STACK's source (exit 1 if they differ)")
    parser.add_argument("--stack-dir", help="a moodle-qtype_stack clone (default: STACK_SOURCE_DIR)")
    parser.add_argument("--ref", help="read this release or branch of the clone, not the files it has checked out")
    parser.add_argument("--also", help="with --ref: the older release our STACK-API runs; what it refuses stays forbidden")
    args = parser.parse_args(argv)

    if args.ref:
        from tools.follow_stack import files_at
        clone, paths = args.stack_dir or stack_clone(), ["version.php", "stack/cas/security-map.json", "stack/maxima"]
        older = []
        if args.also:
            with files_at(clone, args.also, paths) as root:
                older = forbidden_names(root)[0]
        with files_at(clone, args.ref, paths) as root:
            return write_or_check(root, args.write, older)
    return write_or_check(stack_dir(args.stack_dir), args.write)


def stack_clone() -> str:
    """STACK_SOURCE_DIR, for --ref."""
    load_dotenv()
    return os.environ.get("STACK_SOURCE_DIR") or sys.exit("Say where STACK's source is: --stack-dir, or STACK_SOURCE_DIR in .env.")


def differences(root: Path) -> list:
    """How our copy differs from the STACK under `root`, one line a name; [] when it matches."""
    from agents.stack_forbidden_names import (FORBIDDEN_FUNCTIONS, FORBIDDEN_IN_OLDER, FORBIDDEN_VARIABLES,
                                              KNOWN_FUNCTIONS, STACK_SIGNATURES, STUDENT_READABLE)
    functions, variables = forbidden_names(root)
    signatures = stack_signatures(root)
    found = []
    for kind, ours, theirs in (("forbidden function", FORBIDDEN_FUNCTIONS - FORBIDDEN_IN_OLDER, set(functions)),
                               ("forbidden variable", FORBIDDEN_VARIABLES, set(variables)),
                               ("known function", KNOWN_FUNCTIONS, set(known_functions(root)) - FORBIDDEN_IN_OLDER),
                               ("name students may type", STUDENT_READABLE, set(student_readable_names(root)))):
        found += [f"STACK lists the {kind} {name}; our copy doesn't." for name in sorted(theirs - ours)]
        found += [f"Our copy lists the {kind} {name}; STACK no longer does." for name in sorted(ours - theirs)]
    return found + [f"The signature of {name} differs from STACK's." for name in sorted(set(signatures) | set(STACK_SIGNATURES))
                    if signatures.get(name) != STACK_SIGNATURES.get(name)]


def write_or_check(root: Path, write: bool, older: list = ()):
    """Refresh the copy from `root` (write), or say how it differs and exit 1 when it does."""
    if not write:
        found = differences(root)
        print("\n".join(found) or "agents/stack_forbidden_names.py matches this STACK's security map.")
        sys.exit(1 if found else 0)
    functions, variables = forbidden_names(root)
    older = sorted(set(older) - set(functions))   # what only the older STACK refuses
    functions = sorted(set(functions) | set(older))
    known = [name for name in known_functions(root) if name not in older]
    readable, signatures = student_readable_names(root), stack_signatures(root)
    MODULE.write_text(module_text(functions, variables, stack_release(root), known, signatures, readable, older),
                      encoding="utf-8")
    print(f"Wrote {MODULE.name}: {len(functions)} forbidden functions, {len(variables)} forbidden variables, "
          f"{len(known)} known functions, {len(readable)} names students may type, {len(signatures)} signatures.")


if __name__ == "__main__":
    sys.path.insert(0, str(MODULE.parent.parent))
    main()
