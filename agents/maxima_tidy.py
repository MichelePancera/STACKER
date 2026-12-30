"""
Tidy the Maxima a model wrote, before STACK reads it (2026-11-02;
docs/small_steps_pipeline.md §6). A code tool: it belongs to no pipeline; a
pipeline turns it on in its file ("tools", agents/code_tools.py).

WHY. In the first Small steps bench (2026-11-02), 5 of the Maxima author's
12 failures were form, not mathematics: prose after the code, `≠`,
backticks, a bracket left open. STACK answers each with a parse error about
"line 23 character 386", the build spends a whole round on it, and the model
rewrites everything to mend one line. Code can mend what has only one
reading, and name the statement for the rest, so the model's retry is about
one line and costs no round.

WHAT IT MENDS (outside strings: a string is the author's own text, kept as written):
- a symbol Maxima writes otherwise: ≠ #, ≤ <=, ≥ >=, − and dashes -, × and · *,
  ÷ /, π %pi (with a * next to a number or a name), ∞ inf, unbreakable spaces;
- backticks (Markdown's: Maxima has none);
- in a comment, characters outside ASCII (written in ASCII, or dropped);
- a `;` missing at the end of a line, when the next line starts a definition;
- `==` and `!=`, which Maxima writes `=` and `#`, and `to_string(`, which is `string(`;
- a line of prose where a statement starts (three words in a row, not a
  definition): a note to the reader, made a comment (2026-11-03).

WHAT IT REPORTS, statement by statement with its line: text that reads as
prose (two words in a row, neither a Maxima keyword), brackets that don't
close, a string or comment left open, outside strings `@`, a backslash
or a character outside ASCII, which STACK refuses, and a variable named after
one of Maxima's own settings (`simp: x+a`; `simp: false` is the setting).
"""

import re
import unicodedata
from dataclasses import dataclass, field

# One Maxima reading each, outside strings. π is handled on its own (it may need a `*`).
SYMBOLS = {
    "≠": "#", "≤": "<=", "≥": ">=", "−": "-", "–": "-", "—": "-", "×": "*", "·": "*", "⋅": "*",
    "÷": "/", "∞": "inf", " ": " ", " ": " ", " ": " ",
}
# Words Maxima reads between two names, so `a then b` isn't prose.
KEYWORDS = {"if", "then", "else", "elseif", "and", "or", "not", "do", "for", "thru", "step", "while",
            "unless", "in", "from", "next"}
_NAME = r"[A-Za-z%_][\w%]*"
_WORD_PAIR = re.compile(rf"(?<![\w%.])({_NAME}|\d+(?:\.\d+)?)[ \t]+({_NAME})")
_STARTS_DEFINITION = re.compile(rf"\s*{_NAME}\s*(?::|\([^()\n]*\)\s*:=)")
# A line ending like this goes on below: no `;` to add after it.
_GOES_ON = re.compile(r"(?:[-+*/^,=(\[{:<>#!.]|\b(?:then|else|elseif|do|and|or|not|thru|step|while|unless|in|from))\s*$")
_OPENS = {"(": ")", "[": "]", "{": "}"}
_CLOSES = {")": "(", "]": "[", "}": "{"}
# Maxima's own settings: a variable named so changes how Maxima works (Grok,
# 2026-11-02: `simp: x+a` turned simplification off and every test entered
# `false`). Set to one of _SETTING_VALUES it is the setting, as `simp: false`.
SETTINGS = {"simp", "numer", "domain", "algebraic", "keepfloat", "logexpand", "radexpand",
            "exponentialize", "demoivre", "listarith", "trigexpand", "halfangles"}
_SETTING_VALUES = {"true", "false", "real", "complex", "all", "super"}
_ASSIGNS = re.compile(rf"^\s*({_NAME})\s*:(?!=)\s*(.*?)\s*$", re.S)
# Other languages' spellings with one Maxima reading (GLM-5.3 Flash, 2026-11-03: B9's `==` and `to_string`).
_SPELLINGS = ((re.compile(r"(?<![<>:=!#])==(?!=)"), "=", "`==` became `=`"),
              (re.compile(r"!="), "#", "`!=` became `#`"),
              (re.compile(r"\s*&&\s*"), " and ", "`&&` became `and`"),                    # B75
              (re.compile(r"\s*\|\|\s*"), " or ", "`||` became `or`"),
              (re.compile(r"\bto_string\s*\("), "string(", "`to_string(` became `string(`"),
              (re.compile(r"\bnum2str\s*\("), "string(", "`num2str(` became `string(`"),
              (re.compile(r"\bdet\s*\("), "determinant(", "`det(` became `determinant(`"),   # B48
              (re.compile(r"\bcolumn\s*\("), "col(", "`column(` became `col(`"),               # B48
              (re.compile(r"\belif\b"), "elseif", "`elif` became `elseif`"),                 # Python's; a round lost, 2026-12-30
              # STACK's name, checked on the engine (held-out measure 3, 2026-11-03, B75). real_number_p and
              # equal_p are not mended here: they are the numcheck block's (small_steps_format.with_numcheck).
              (re.compile(r"\balg_equivalence\s*\("), "algebraic_equivalence(",
               "`alg_equivalence(` became `algebraic_equivalence(`"),
              # `if a then b else c end`: Maxima's if has no end (B9).
              (re.compile(r"(?:(?<=[\w)\]\"'])|^)\s+end\b(?=\s*(?:[;$)\],]|$))"), "", "an `end` after `if` removed"))
# `f(x, t): expr`, a function defined with `:`: Maxima keeps no function, and every call stays as written
# (held-out measure 3, 2026-11-03, B73: `ftest(x, tt): ev(...)`, read as an unknown function three rounds).
_COLON_DEFINITION = re.compile(
    r"(?m)((?:^|[;$])\s*[A-Za-z_]\w*)\s*\(\s*([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*\)\s*:(?![=:])")
# Maxima's constants spelled out inside a string: shown to a student as `%pi` (B9).
_MAXIMA_IN_STRING = re.compile(r'"[^"]*?(%(?:pi|e|i)\b)[^"]*"')
# `e^(a*x)`: Euler's number is `%e`; a bare `e` is a symbol, and a student's exp(3*x) would not match it (B30).
_E_POWER = re.compile(r"(?<![%\w.])e(?=\s*\^)")
# `pi`, Maxima's `%pi`, unless the code names a variable pi (B9: `pi-phi`).
_PI = re.compile(r"(?<![%\w.])pi(?![\w(])")
# Three words in a row, the last not a function call, two of them of three letters or more: prose,
# unless a word is a Maxima keyword ("The value b depends on a": a variable's name may come between).
# Overlapping, so a run is tried from each word.
_PROSE = re.compile(r"(?<![\w%.])(?=([A-Za-z]+)[ \t]+([A-Za-z]+)[ \t]+([A-Za-z]+)(?![\w%(]))")


def _is_prose(words: tuple) -> bool:
    return not {w.lower() for w in words} & KEYWORDS and sum(len(w) >= 3 for w in words) >= 2


@dataclass
class Tidied:
    code: str                                     # the Maxima, mended
    fixes: list = field(default_factory=list)     # what code mended, one line each, for the review
    problems: list = field(default_factory=list)  # what is left for the model, statement by statement


def tidy(code: str, where: str) -> Tidied:
    """`code` mended where it has one reading, and what is left, each problem naming `where` and its line."""
    segments, open_problems = _segments(code or "")
    fixes = []
    mended = []
    names_pi = re.search(r"(?m)^\s*pi\s*:", code or "")
    names_e = re.search(r"(?m)^\s*e\s*:", code or "")
    functions = set(re.findall(r"(?m)^\s*([A-Za-z_]\w*)\s*\([^()]*\)\s*:", code or ""))   # its own det(...) stays
    for kind, text, line in segments:
        if kind == "code":
            text = _mend_spellings(_mend_code(text, line, fixes), line, fixes, functions)
            for match in _COLON_DEFINITION.finditer(text):
                fixes.append(("a function defined with `:` given `:=`", line + text.count("\n", 0, match.start())))
            text = _COLON_DEFINITION.sub(r"\1(\2) :=", text)
            for match in RANDOM_PLACE.finditer(text):
                fixes.append(("a random place in a list worked out with `ev(..., simp)`", line + text.count("\n", 0, match.start())))
            text = RANDOM_PLACE.sub(r"[ev(\1,simp)]", text)
            if not names_pi:
                for match in _PI.finditer(text):
                    fixes.append(("`pi` became `%pi`", line + text.count("\n", 0, match.start())))
                text = _PI.sub("%pi", text)
            if not names_e:
                for match in _E_POWER.finditer(text):
                    fixes.append(("`e^` became `%e^`", line + text.count("\n", 0, match.start())))
                text = _E_POWER.sub("%e", text)
        elif kind == "comment":
            text = _mend_comment(text, line, fixes)
        elif kind == "string":
            text = _mend_string_maths(text, line, fixes)
        mended.append((kind, text, line))
    text = _add_missing_semicolons(mended, fixes)
    text = _comment_prose(text, fixes)
    problems = [f"{where}, line {line}: {what}" for line, what in open_problems]
    if not open_problems:
        problems += [f"{where}, line {line}: `{_excerpt(statement)}` {what}"
                     for line, statement, what in _statement_problems(text)]
    return Tidied(code=text.strip(), fixes=[f"{where}: {fix}" for fix in _summary(fixes)], problems=problems)


# --- Reading the code as code, strings and comments --------------------------------------------------

def _segments(code: str) -> tuple:
    """([(kind, text, first line)], [(line, problem)]): kind is "code", "string" or "comment"."""
    segments, problems = [], []
    current, kind, start, line, i = [], "code", 1, 1, 0

    def close(next_kind: str, first: list) -> None:
        nonlocal current, kind, start
        if current:
            segments.append((kind, "".join(current), start))
        current, kind, start = first, next_kind, line

    while i < len(code):
        ch = code[i]
        if kind == "code" and ch == '"':
            close("string", [ch])
        elif kind == "code" and code.startswith("/*", i):
            close("comment", ["/*"])
            i += 2
            continue
        elif kind == "string" and ch == "\\" and i + 1 < len(code):
            current.append(code[i:i + 2])
            line += code[i + 1] == "\n"
            i += 2
            continue
        elif kind == "string" and ch == '"':
            current.append(ch)
            close("code", [])
        elif kind == "comment" and code.startswith("*/", i):
            current.append("*/")
            close("code", [])
            i += 2
            continue
        else:
            current.append(ch)
        line += ch == "\n"
        i += 1
    if kind == "string":
        problems.append((start, 'a string (`"`) starts here and is never closed.'))
    elif kind == "comment":
        problems.append((start, "a comment (`/*`) starts here and is never closed."))
    if current:
        segments.append((kind, "".join(current), start))
    return segments, problems


# --- What code mends ---------------------------------------------------------------------------------

def _mend_code(text: str, line: int, fixes: list) -> str:
    out = []
    for j, ch in enumerate(text):
        here = line + text.count("\n", 0, j)
        if ch in SYMBOLS:
            out.append(SYMBOLS[ch])
            if ch.strip():
                fixes.append((f"`{ch}` became `{SYMBOLS[ch]}`", here))
        elif ch == "π":
            before = out[-1][-1:] if out and out[-1] else ""
            after = text[j + 1:j + 2]
            out.append(("*" if before and (before.isalnum() or before in ")]_%") else "") + "%pi"
                       + ("*" if after and (after.isalnum() or after in "(_%") else ""))
            fixes.append(("`π` became `%pi`", here))
        elif ch == "`":
            fixes.append(("backticks removed", here))
        else:
            out.append(ch)
    return "".join(out)


# `[2,3,5][rand(3)+1]` stops the question when it doesn't simplify: "subscript must be an integer; found: 1+1" (T17 on
# Haiku, 2026-12-29, three attempts; tried on the engine). With simp around the place alone it is right either way.
RANDOM_PLACE = re.compile(r"(?<=[\w\])])\[\s*((?:rand\((?:[^()\[\]]|\([^()\[\]]*\))*\)\s*\+\s*\d+|\d+\s*\+\s*rand\((?:[^()\[\]]|\([^()\[\]]*\))*\)))\s*\]")


def _mend_spellings(text: str, line: int, fixes: list, functions: set = frozenset()) -> str:
    for pattern, maxima, what in _SPELLINGS:
        if any(f"`{name}(`" in what for name in functions):
            continue
        for match in pattern.finditer(text):
            fixes.append((what, line + text.count("\n", 0, match.start())))
        text = pattern.sub(maxima, text)
    return text


def _line_starts(code: str) -> list:
    """For each line: does a new statement start there (outside any string, comment or bracket)?"""
    starts, kind, depth, open_statement, i = [True], "code", 0, False, 0
    while i < len(code):
        ch = code[i]
        if kind == "code":
            if code.startswith("/*", i):
                kind, i = "comment", i + 2
                continue
            if ch == '"':
                kind, open_statement = "string", True
            elif ch in _OPENS:
                depth, open_statement = depth + 1, True
            elif ch in _CLOSES:
                depth = max(0, depth - 1)
            elif ch in ";$":
                open_statement, depth = False, 0
            elif ch == "\n":
                starts.append(depth == 0 and not open_statement)
            elif not ch.isspace():
                open_statement = True
        elif kind == "string":
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                kind = "code"
            elif ch == "\n":
                starts.append(False)
        else:
            if code.startswith("*/", i):
                kind, i = "code", i + 2
                continue
            if ch == "\n":
                starts.append(False)
        i += 1
    return starts


def _comment_prose(code: str, fixes: list) -> str:
    """Each line of prose standing where a statement starts, made a comment; every other line as it was."""
    lines = code.split("\n")
    for index, line in enumerate(lines):
        start = _line_starts("\n".join(lines))[index]   # again each line: a note made a comment leaves nothing open
        bare = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
        if (start and bare.strip() and not _STARTS_DEFINITION.match(bare) and ":" not in bare
                and "/*" not in bare and "*/" not in bare
                and any(_is_prose(m.groups()) for m in _PROSE.finditer(bare))):
            note = line.strip().rstrip(";$").replace("\\", "")
            lines[index] = f"/* {_mend_comment(note, index + 1, [])} */"
            fixes.append(("a line of prose made a comment", index + 1))
    return "\n".join(lines)


# Maths inside a string, as Maxima source writes it: "\\( ... \\)" or "\\[ ... \\]".
_STRING_MATHS = re.compile(r"\\\\\((.*?)\\\\\)|\\\\\[(.*?)\\\\\]", re.S)
_STRING_COMPARISON = {"<=": "\\\\le ", ">=": "\\\\ge ", "<": "\\\\lt ", ">": "\\\\gt "}


def _mend_string_maths(text: str, line: int, fixes: list) -> str:
    """
    `<` and `>` inside the maths of a string (a choice's option, shown as HTML) written \\lt, \\gt, \\le, \\ge,
    which MathJax reads: a browser takes `<y ...`, a letter after `<`, for the start of a tag and drops the
    rest. (`x<0` is text to a browser; B46's options, 2026-11-03, looked cut only to our own text view,
    agents/review_checks.py, fixed the same day.) The text's own maths has the same mend in tidy_castext.
    """
    def mend(match: re.Match) -> str:
        return re.sub(r"<=|>=|<|>", lambda m: _STRING_COMPARISON[m.group(0)], match.group(0))

    mended = _STRING_MATHS.sub(mend, text)
    if mended != text:
        fixes.append(("`<` or `>` in a string's maths written for MathJax", line))
    return mended


def _mend_comment(text: str, line: int, fixes: list) -> str:
    if text.isascii():
        return text
    plain = "".join(SYMBOLS.get(ch, "pi" if ch == "π" else ch) for ch in text)
    plain = unicodedata.normalize("NFKD", plain).encode("ascii", "ignore").decode("ascii")
    fixes.append(("a comment written in ASCII", line))
    return plain


def _add_missing_semicolons(segments: list, fixes: list) -> str:
    """The code joined again, with a `;` where a line ends a statement and the next one starts a definition."""
    out = []
    statement = ""   # the code of the statement so far (strings as "", comments left out)
    depth = 0
    for index, (kind, text, line) in enumerate(segments):
        if kind != "code":
            out.append(text)
            statement += '""' if kind == "string" else ""
            continue
        pieces = []
        for j, ch in enumerate(text):
            if ch == "\n" and depth == 0 and statement.strip() and not _GOES_ON.search(statement):
                rest = text[j + 1:]
                if _STARTS_DEFINITION.match(rest):
                    pieces.append(";")
                    fixes.append(("a missing `;` added", line + text.count("\n", 0, j)))
                    statement = ""
            pieces.append(ch)
            if ch in ";$":
                statement, depth = "", 0
                continue
            if ch in _OPENS:
                depth += 1
            elif ch in _CLOSES:
                depth = max(0, depth - 1)
            if not ch.isspace() or statement:
                statement += ch
        out.append("".join(pieces))
    return "".join(out)


def _summary(fixes: list) -> list:
    """("`≠` became `#`", 4), ("`≠` became `#`", 9) -> "`≠` became `#` (lines 4, 9)"."""
    lines = {}
    for what, line in fixes:
        lines.setdefault(what, [])
        if line not in lines[what]:
            lines[what].append(line)
    return [f"{what} (line{'s' if len(at) > 1 else ''} {', '.join(map(str, at))})" for what, at in lines.items()]


# --- What is left for the model ----------------------------------------------------------------------

def _statement_problems(code: str) -> list:
    """[(line, statement, problem)]: one problem per statement at most, the first found."""
    segments, _ = _segments(code)
    found = []
    shown, bare, line = "", "", None
    for kind, text, start in segments + [("code", ";", 0)]:
        if kind == "comment":
            continue
        if kind == "string":
            shown += text
            bare += '""'
            line = line or start
            continue
        for j, ch in enumerate(text):
            if ch in ";$":
                problem = _problem(bare) if bare.strip() else ""
                typed = _MAXIMA_IN_STRING.search(shown)
                if not problem and typed:
                    # GLM-5.3 Flash, 2026-11-03 (B9): "so theta = %pi - theta0" in a string the solution showed.
                    problem = (f"has `{typed.group(1)}` inside a string, which a student would read as typed: "
                               "keep maths out of strings; the text shows it with {@...@}.")
                if problem:
                    found.append((line, shown, problem))
                shown, bare, line = "", "", None
                continue
            if line is None and not ch.isspace():
                line = start + text.count("\n", 0, j)
            shown += ch
            bare += ch
    return found


def _problem(bare: str) -> str:
    """Why one statement (strings as "", no comments) isn't Maxima, or ""."""
    stack = []
    for ch in bare:
        if ch in _OPENS:
            stack.append(ch)
        elif ch in _CLOSES:
            if not stack:
                return f"has a `{ch}` that closes nothing."
            if stack.pop() != _CLOSES[ch]:
                return f"closes a bracket with `{ch}` that another kind opened."
    if stack:
        return f"leaves `{stack[-1]}` open: close it before the `;`."
    odd = sorted({ch for ch in bare if not ch.isascii()})
    if odd:
        return f"has {', '.join(f'`{ch}`' for ch in odd)}, which Maxima doesn't read: write it in ASCII."
    if "@" in bare or "\\" in bare:
        return "has `@` or `\\` outside a string: LaTeX belongs in a string or in the text."
    assigned = _ASSIGNS.match(bare)
    if assigned and assigned.group(1) in SETTINGS and assigned.group(2) not in _SETTING_VALUES:
        return f"names a variable `{assigned.group(1)}`, one of Maxima's own settings: give it another name."
    for match in _WORD_PAIR.finditer(bare):
        if match.group(1) not in KEYWORDS and match.group(2) not in KEYWORDS:
            return (f"reads as prose (`{match.group(1)} {match.group(2)}`): only Maxima here; "
                    "an explanation goes in a /* comment */ or in DEVIATIONS.")
    return ""


def _excerpt(statement: str, limit: int = 70) -> str:
    one_line = re.sub(r"\s+", " ", statement).strip()
    return one_line if len(one_line) <= limit else one_line[:limit - 1] + "…"
