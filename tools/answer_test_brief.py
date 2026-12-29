"""
Everything STACK's own source says about ONE answer test, and nothing else.

WHY THIS EXISTS (issue #24, 2026-10-19):
To let the agents use any answer test, each test has to be understood
exactly: what the docs promise, what the Maxima code really does, and how it
behaves on awkward answers. STACK's repo holds all three, but reading it
whole costs ~130k tokens (and the Results/ pages another ~400k of HTML, the
same cases as the fixtures table). This prints one test's slice of each, so
a test can be studied for 1-5k tokens:

  1. the test's registry facts (controller.class.php: needs options? options
     through the CAS? simp on? raw string? answer note testable?);
  2. its section(s) of the answer-test docs;
  3. the body of its Maxima function (AT<Name>), plus the names of the
     helper functions it calls, which --fn prints on request;
  4. its rows of tests/fixtures/answertestfixtures.class.php, one short line
     each. Rows that only check an error is trapped (expected -1) are counted,
     not printed, unless --all-cases.

Usage:
  python tools/answer_test_brief.py --list
  python tools/answer_test_brief.py FacForm
  python tools/answer_test_brief.py AlgEquiv --all-cases
  python tools/answer_test_brief.py --fn ATAlgEquivfun

Where STACK's source is: --stack-dir, else STACK_SOURCE_DIR in .env (a clone
of github.com/maths/moodle-qtype_stack). Nothing is hardcoded to a machine.
"""

import argparse
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

# The five flags controller.class.php keeps per test ($pops), in its order.
POPS_LABELS = (
    "needs options",
    "options evaluated by the CAS",
    "simp in the CAS session",
    "reads the raw student string",
    "answer note testable",
)

# Doc headings that don't spell the test's own name.
DOC_ALIASES = {
    "CompSquare": ["CompletedSquare"],
    "SigFigsStrict": ["StrictSigFigs"],
    "EquivFirst": ["EquivFirstLast"],
    "String": ["ATString"],
    "StringSloppy": ["ATStringSloppy"],
    "SRegExp": ["ATSRegExp"],
}

# The Units tests are documented in the Units topic, not with the others.
UNITS_DOC = "doc/en/Topics/Units.md"
ANSWER_TEST_DOCS = "doc/en/Authoring/Answer_Tests"
CONTROLLER = "stack/answertest/controller.class.php"
FIXTURES = "tests/fixtures/answertestfixtures.class.php"
MAXIMA_DIR = "stack/maxima"

# The fixture's expected result column (see the fixtures file's own header).
EXPECTED = {
    "1": "same",
    "0": "different",
    "-1": "error trapped",
    "-2": "KNOWN WRONG: should be 0",
    "-3": "KNOWN WRONG: should be 1",
}


def stack_dir(cli_value):
    load_dotenv()
    path = cli_value or os.environ.get("STACK_SOURCE_DIR")
    if not path:
        sys.exit("Say where STACK's source is: --stack-dir, or STACK_SOURCE_DIR in .env.")
    root = Path(path)
    if not (root / CONTROLLER).exists():
        sys.exit(f"{root} doesn't look like a moodle-qtype_stack clone (no {CONTROLLER}).")
    return root


# --- 1. The registry --------------------------------------------------------

def registry(root):
    """{test name: (five flags as text)} from controller.class.php's $pops."""
    text = (root / CONTROLLER).read_text(encoding="utf-8")
    pops = text[text.index("$pops"):]
    pops = pops[:pops.index("];")]
    tests = {}
    for name, flags in re.findall(r"'(\w+)'\s*=>\s*\[([^\]]*)\]", pops):
        tests[name] = tuple(flag.strip().strip("'") for flag in flags.split(","))
    return tests


# --- 2. The docs ------------------------------------------------------------

def doc_sections(root, test):
    """The doc sections whose heading names the test, as (file, text)."""
    names = [test] + DOC_ALIASES.get(test, [])
    pattern = re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\b")
    files = sorted((root / ANSWER_TEST_DOCS).glob("*.md"))
    if test.startswith("Units"):
        files = [root / UNITS_DOC]
    found = []
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        starts = [i for i, line in enumerate(lines) if line.startswith("#")]
        for n, start in enumerate(starts):
            heading = lines[start]
            if test.startswith("Units"):
                wanted = heading.strip("# ").startswith("Answer tests")
            else:
                wanted = heading.startswith("###") and pattern.search(heading)
            if not wanted:
                continue
            level = len(heading) - len(heading.lstrip("#"))
            end = next((s for s in starts[n + 1:]
                        if len(lines[s]) - len(lines[s].lstrip("#")) <= level), len(lines))
            body = "\n".join(lines[start:end]).strip()
            found.append((path.relative_to(root).as_posix(), body))
    return found


# --- 3. The Maxima code -----------------------------------------------------

_DEFINITION = re.compile(r"^\s*([A-Za-z_%][\w%]*)\s*\(.*?\)\s*:=", re.M)


def maxima_definitions(root):
    """{function name: (file, line number)} for every top-level := in the .mac files."""
    found = {}
    for path in sorted((root / MAXIMA_DIR).glob("*.mac")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in _DEFINITION.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            found.setdefault(match.group(1), (path, line))
    return found


def function_body(path, line):
    """The definition starting at `line`, up to its closing $ or ; outside brackets, strings and comments."""
    text = path.read_text(encoding="utf-8", errors="replace")
    start = sum(len(l) + 1 for l in text.split("\n")[:line - 1])
    depth, i, in_string = 0, start, False
    while i < len(text):
        char = text[i]
        if in_string:
            if char == "\\":
                i += 1
            elif char == '"':
                in_string = False
        elif text.startswith("/*", i):
            i = text.find("*/", i) + 1 or len(text)
        elif char == '"':
            in_string = True
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char in "$;" and depth == 0:
            return text[start:i + 1]
        i += 1
    return text[start:]


def helpers_called(body, definitions, own_name):
    """The functions defined in STACK's .mac files that this body calls, by name."""
    called = set(re.findall(r"([A-Za-z_%][\w%]*)\s*\(", body))
    return sorted(name for name in called if name in definitions and name != own_name)


# --- 4. The fixtures --------------------------------------------------------

_PHP_TOKEN = re.compile(r"""'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)"|(-?\d+)""")


def fixture_rows(root, test):
    """The test's rows: (options, student, teacher, expected, note, comment)."""
    rows = []
    for line in (root / FIXTURES).read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith(f"['{test}',"):
            continue
        values = []
        for single, double, number in _PHP_TOKEN.findall(stripped):
            if number:
                values.append(number)
            else:
                raw = single if single or not double else double
                values.append(raw.replace("\\'", "'").replace("\\\\", "\\"))
        if len(values) >= 6:
            values += [""] * (7 - len(values))
            rows.append(tuple(values[1:7]))
    return rows


CASE_FORMAT = "Format: expected | student ~ teacher | options | answer note  # comment"


def case_lines(rows, all_cases):
    """One short line per case: 'same | 2*(x-1) ~ 2*x-2 | opt: x | ATFacForm_true.'"""
    lines = []
    for options, student, teacher, expected, note, comment in rows:
        if expected == "-1" and not all_cases:
            continue
        line = f"{EXPECTED.get(expected, expected)} | {student} ~ {teacher}"
        if options:
            line += f" | opt: {options}"
        if note:
            line += f" | {note}"
        if comment:
            line += f"  # {comment}"
        lines.append(line)
    return lines


def print_cases(rows, all_cases):
    trapped = [r for r in rows if r[3] == "-1"]
    print(f"{len(rows)} cases; {len(trapped)} only check an error is trapped"
          + ("" if all_cases else " (not shown: --all-cases)") + ".")
    print(CASE_FORMAT + "\n")
    print("\n".join(case_lines(rows, all_cases)))


def write_cases(root, out_dir, version=""):
    """
    One compact Markdown file of STACK's own cases per answer test, for the
    agents' on-demand reference (reference/stack-docs/on-demand/Authoring/
    Answer_Tests/Cases/). They replace STACK's Results/ pages as what the
    agents fetch: the same cases without the HTML, ~6k tokens for AlgEquiv
    instead of ~52k. Regenerate after updating the STACK clone.
    """
    version = version or (root / ".git").exists() and os.popen(f'git -C "{root}" describe --tags').read().strip()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for test, flags in registry(root).items():
        rows = fixture_rows(root, test)
        options = {"true": "required", "optional": "optional", "false": "none"}.get(flags[0], flags[0])
        text = [
            f"# {test}: STACK's own test cases",
            "",
            f"Generated by tools/answer_test_brief.py from moodle-qtype_stack {version or ''} "
            f"({FIXTURES}); do not edit by hand. Test options: {options}. "
            "Each line is what STACK itself returns. KNOWN WRONG marks a case STACK gets wrong today.",
            "",
            CASE_FORMAT,
            "",
            *case_lines(rows, all_cases=False),
            "",
        ]
        (out / f"{test}.md").write_text("\n".join(text), encoding="utf-8")
    return out


# --- Our own table, against STACK's ------------------------------------------

def table_differences(stack_registry):
    """Where agents/answer_tests.py disagrees with STACK's registry: missing or extra tests, or a different options rule."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from agents.answer_tests import ANSWER_TEST_TABLE, NONE, OPTIONAL, REQUIRED

    rule = {"true": REQUIRED, "optional": OPTIONAL, "false": NONE}
    differences = []
    for name, flags in stack_registry.items():
        if name not in ANSWER_TEST_TABLE:
            differences.append(f"{name}: in STACK, missing from our table")
        elif ANSWER_TEST_TABLE[name].options != rule.get(flags[0], flags[0]):
            differences.append(f"{name}: options {ANSWER_TEST_TABLE[name].options} here, {flags[0]} in STACK")
    differences += [f"{name}: in our table, not in STACK" for name in ANSWER_TEST_TABLE if name not in stack_registry]
    return differences


# --- Putting it together -----------------------------------------------------

def brief(root, test, all_cases):
    tests = registry(root)
    if test not in tests:
        sys.exit(f"'{test}' is not one of STACK's answer tests: {', '.join(tests)}")

    print(f"===== {test}: registry (controller.class.php) =====")
    for label, value in zip(POPS_LABELS, tests[test]):
        print(f"  {label}: {value}")

    print(f"\n===== {test}: docs =====")
    sections = doc_sections(root, test)
    for path, body in sections:
        print(f"--- {path}\n{body}\n")
    if not sections:
        print("No section names this test; search the docs for it.\n")

    print(f"===== {test}: Maxima =====")
    definitions = maxima_definitions(root)
    function = f"AT{test}"
    if function in definitions:
        path, line = definitions[function]
        body = function_body(path, line)
        print(f"--- {path.relative_to(root).as_posix()}:{line}\n{body}\n")
        helpers = helpers_called(body, definitions, function)
        if helpers:
            print("Calls (print one with --fn NAME): " + ", ".join(
                f"{h} ({definitions[h][0].name}:{definitions[h][1]})" for h in helpers))
    else:
        print(f"No {function} in {MAXIMA_DIR}: this test is implemented in PHP (stack/answertest/).")

    print(f"\n===== {test}: cases ({FIXTURES}) =====")
    print_cases(fixture_rows(root, test), all_cases)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("test", nargs="?", help="the answer test, e.g. FacForm")
    parser.add_argument("--list", action="store_true", help="list every answer test")
    parser.add_argument("--check-table", action="store_true",
                        help="compare agents/answer_tests.py with this STACK clone's registry")
    parser.add_argument("--fn", help="print one Maxima function's definition")
    parser.add_argument("--write-cases", metavar="DIR",
                        help="write one compact cases file per test into DIR (the agents' on-demand copy)")
    parser.add_argument("--all-cases", action="store_true", help="also print error-trapping cases")
    parser.add_argument("--stack-dir", help="a moodle-qtype_stack clone (default: STACK_SOURCE_DIR)")
    parser.add_argument("--ref", help="with --write-cases or --check-table: read this release of the clone, not the "
                                      "files it has checked out")
    args = parser.parse_args(argv)
    root = stack_dir(args.stack_dir)
    if args.ref:
        from tools.follow_stack import files_at
        with files_at(root, args.ref, [CONTROLLER, FIXTURES]) as at_ref:
            return run(args, at_ref)
    run(args, root)


def run(args, root):
    """What the command line asked for, on the STACK source under `root`."""
    if args.check_table:
        differences = table_differences(registry(root))
        print("\n".join(differences) or "agents/answer_tests.py matches this STACK's registry.")
        sys.exit(1 if differences else 0)
    elif args.write_cases:
        print(f"Wrote {len(registry(root))} files to {write_cases(root, args.write_cases, args.ref)}")
    elif args.list:
        for name, flags in registry(root).items():
            print(f"{name:<22} options: {'yes' if flags[0] == 'true' else flags[0] if flags[0] != 'false' else 'no'}")
    elif args.fn:
        definitions = maxima_definitions(root)
        if args.fn not in definitions:
            sys.exit(f"No Maxima function '{args.fn}' in {MAXIMA_DIR}.")
        path, line = definitions[args.fn]
        print(f"--- {path.relative_to(root).as_posix()}:{line}\n{function_body(path, line)}")
    elif args.test:
        brief(root, args.test, args.all_cases)
    else:
        print(__doc__)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    main()
