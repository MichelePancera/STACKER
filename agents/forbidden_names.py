"""
Names STACK forbids in a question's Maxima, caught before the STACK-API
(2026-10-21; PROJECT_LOG.md of that day).

WHY. STACK refuses 486 function names and 307 variable names, every
identifier its security map marks "f" (copied in
agents/stack_forbidden_names.py by tools/stack_forbidden_names.py). Its
documentation lists none of them: "some are forbidden, use other names".
Three of the Author's 38 failed checks between September and 2026-10-20 were
such a name (`concat`, `printf`, `key`): each a round spent on a one-word fix.
Michele's decision (2026-10-21): the code makes the fix wherever it is exact,
and otherwise says what to use instead, without spending a round.

WHAT IT DOES, on the Author's fields text:
- fix_forbidden_names() makes the exact fixes. A variable the question
  sets under a forbidden name (`key: ...`) is renamed wherever the Maxima
  uses it (`key` -> `key_1`), so the question does exactly what it did;
  `random(` becomes `rand(`, STACK's seeded twin, which takes the same
  arguments; and `stack_include_contrib("f.mac")`, which STACK allows but
  the house rule doesn't, becomes `stack_include("contribl://f.mac")`. Each
  fix comes back as a sentence for the review. Since 2026-12-29 a question
  variable whose name every student may type (`mu`, `theta`, `deg`, `sum`:
  STUDENT_READABLE) is renamed the same way: a student who types `mu` is
  given the teacher's value, on every STACK, and from 4.15.0 STACK's API runs
  none of the tests of such a question. Only what the question variables set
  at the top level counts, as in STACK's own check: a loop's `i` or a name
  local to a block stays, or `2+3*i` elsewhere would lose its i.
- forbidden_name_problems() lists every forbidden name left, one line each,
  with the usual alternative when there is one. agents/authoring_loop.py
  adds these lines to its local checks, so the Author is re-asked in the
  same round, before the STACK-API.

ONLY MAXIMA IS READ: the Maxima fields (QUESTIONVARIABLES, FEEDBACKVARIABLES,
a node's SANS/TANS/TESTOPTIONS, an input's TANS, a qtest's INPUT recipes)
and, inside CASText, the {@...@} and {#...#} injections and the attributes of
[[...]] blocks. Prose, strings and comments are left alone: "time (in s)" in
a question text is not the forbidden function `time`.
"""

import re

from agents import check_lists
from agents.author_fields import _INPUT_OPTION_KEYS, _TOP_LEVEL_KEYWORDS
from agents.prt_qtest_format import _NODE_KEYS, _PRT_BODY_KEYWORDS
from agents.stack_forbidden_names import FORBIDDEN_FUNCTIONS, FORBIDDEN_VARIABLES, STUDENT_READABLE

_MAXIMA, _CASTEXT = "maxima", "castext"

# A label line of the fields format: "QUESTIONVARIABLES:", "INPUT ans1:",
# "NODE 0:", "TANS: ta1", "INPUT ans1: ta1+1" (a qtest's recipe).
_LABEL = re.compile(r"^([A-Z][A-Z0-9_]*)(?:[ \t]+([^\s:]+))?:[ \t]?(.*)$")

# What a top-level field holds; the others hold neither Maxima nor CASText.
_TOP_KINDS = {"QUESTIONVARIABLES": _MAXIMA, "QUESTIONTEXT": _CASTEXT,
              "GENERALFEEDBACK": _CASTEXT, "QUESTIONNOTE": _CASTEXT}

# The labels inside each kind of top-level block (any of them ends the
# stretch before it), and what the ones that matter hold.
_NESTED_LABELS = {
    "INPUT": {key.upper() for key in _INPUT_OPTION_KEYS} | {"TYPE", "TANS", "ANSWERTEST", "OPTIONS"},
    "PRT": set(_PRT_BODY_KEYWORDS) | set(_NODE_KEYS),
    "QTEST": {"DESCRIPTION", "INPUT", "EXPECT"},
}
_NESTED_KINDS = {
    ("INPUT", "TANS"): _MAXIMA,
    ("PRT", "FEEDBACKVARIABLES"): _MAXIMA, ("PRT", "SANS"): _MAXIMA,
    ("PRT", "TANS"): _MAXIMA, ("PRT", "TESTOPTIONS"): _MAXIMA,
    ("PRT", "TRUEFEEDBACK"): _CASTEXT, ("PRT", "FALSEFEEDBACK"): _CASTEXT,
    ("QTEST", "INPUT"): _MAXIMA,
}

# Inside CASText, the Maxima: {@...@}, {#...#}, and the attribute values of
# a [[...]] block ([[if test="..."]], [[foreach x="..."]]).
_CASTEXT_MAXIMA = re.compile(r"\{@(.*?)@\}|\{#(.*?)#\}", re.S)
_BLOCK_TAG = re.compile(r"\[\[[^\]]*\]\]")
_ATTRIBUTE_VALUE = re.compile(r"=\s*\"([^\"]*)\"|=\s*'([^']*)'")
# Strings and comments, blanked out (same length) before reading names.
_STRING_OR_COMMENT = re.compile(r'"(?:[^"\\]|\\.)*"|/\*.*?\*/', re.S)
_IDENTIFIER = re.compile(r"(?<![A-Za-z0-9_%])([A-Za-z_%][A-Za-z0-9_%]*)")
_CONTRIB_INCLUDE = re.compile(r"stack_include_contrib\s*\(\s*\"([^\"]+)\"\s*\)")

# The usual way round a forbidden function, for the ones an author reaches for: a list anyone can change
# (definitions/checks/forbidden_alternatives.json, agents/check_lists.py; issue #66 part 3).


def _spans(text: str) -> list:
    """(start, end, kind, where) of every Maxima or CASText stretch of the fields text."""
    spans = []
    open_span = None  # (start, kind, where) of the stretch being read
    block, block_label, node_label = None, "", ""
    offset = 0
    for line in text.splitlines(keepends=True):
        line_start, content = offset, line.rstrip("\r\n")
        offset += len(line)
        match = _LABEL.match(content)
        if not match:
            continue
        key, rest = match.group(1), match.group(3)
        top = key in _TOP_LEVEL_KEYWORDS and not rest.strip()
        nested = not top and block is not None and key in _NESTED_LABELS.get(block, ())
        if not (top or nested):
            continue
        if open_span:
            spans.append((open_span[0], line_start, open_span[1], open_span[2]))
            open_span = None
        if top:
            block = key
            block_label, node_label = content.rstrip(":").strip(), ""
            if key in _TOP_KINDS:
                open_span = (offset, _TOP_KINDS[key], block_label)  # the content starts on the next line
            continue
        if key == "NODE":
            node_label = content.rstrip(":").strip()
        kind = _NESTED_KINDS.get((block, key))
        if kind:
            label = f"{key} {match.group(2)}" if match.group(2) else key
            where = " ".join(part for part in (block_label, node_label, label) if part)
            open_span = (line_start + match.start(3), kind, where)
    if open_span:
        spans.append((open_span[0], len(text), open_span[1], open_span[2]))
    return spans


# Ordinary maths first, so that a matrix's own `\\\\` followed by a bracket is never taken for a doubled delimiter.
_MATHS_OR_DOUBLED = re.compile(r"(?<!\\)\\\(.*?(?<!\\)\\\)|(?<!\\)\\\[.*?(?<!\\)\\\]|(?P<doubled>(?<!\\)\\\\(?:\(.*?\\\\\)|\[.*?\\\\\]))", re.S)


def single_backslashes(text: str) -> tuple:
    r"""
    (the fields, how many formulas were mended): in what a student reads, `\\(x\\,y\\)` is written as `\(x\,y\)`. A model that
    escapes its backslashes, as inside a JSON string, leaves a formula no page draws, and STACK's checks pass it (Improve on
    Haiku, 2026-12-29: two feedbacks of three). Maxima is left alone: in its strings a backslash is doubled by right.
    """
    mended = 0

    def one(match) -> str:
        nonlocal mended
        if not match.group("doubled"):
            return match.group(0)
        mended += 1
        return match.group(0).replace("\\\\", "\\")
    for start, end, kind, _ in reversed(_spans(text)):
        if kind == _CASTEXT:
            text = text[:start] + _MATHS_OR_DOUBLED.sub(one, text[start:end]) + text[end:]
    return text, mended


def _maxima_stretches(text: str) -> list:
    """(start, end, where) of the Maxima in the fields text, CASText's injections included."""
    stretches = []
    for start, end, kind, where in _spans(text):
        piece = text[start:end]
        if kind == _MAXIMA:
            if piece.lstrip().startswith("RAW:"):
                continue  # a qtest's literal student input: sent as typed, never evaluated
            if piece.lstrip().startswith("CT:"):
                kind = _CASTEXT  # a qtest input built as CASText
            else:
                stretches.append((start, end, where))
                continue
        for injection in _CASTEXT_MAXIMA.finditer(piece):
            group = 1 if injection.group(1) is not None else 2
            stretches.append((start + injection.start(group), start + injection.end(group), where))
        for tag in _BLOCK_TAG.finditer(piece):
            for value in _ATTRIBUTE_VALUE.finditer(tag.group(0)):
                group = 1 if value.group(1) is not None else 2
                stretches.append((start + tag.start() + value.start(group),
                                  start + tag.start() + value.end(group), where))
    return stretches


def maxima_names(text: str) -> list:
    """Every identifier in the Maxima: (name, is_call, is_assignment, start, where), strings and comments skipped."""
    found = []
    for start, end, where in _maxima_stretches(text):
        code = _STRING_OR_COMMENT.sub(lambda m: " " * len(m.group(0)), text[start:end])
        for match in _IDENTIFIER.finditer(code):
            after = code[match.end():].lstrip()
            is_call = after.startswith("(")
            is_assignment = after.startswith(":") and not after.startswith(("::", ":="))
            found.append((match.group(1), is_call, is_assignment, start + match.start(), where))
    return found


def _input_names(text: str) -> set:
    """The inputs the fields define (`INPUT ans1:` on a line of its own)."""
    return {m.group(1) for m in re.finditer(r"^INPUT[ \t]+(\S+?):[ \t]*$", text, re.M)}


def _set_at_top_level(text: str) -> set:
    """The names QUESTIONVARIABLES sets outside every bracket: not a loop's counter, not a name local to a block."""
    found = set()
    for start, end, where in _maxima_stretches(text):
        if where != "QUESTIONVARIABLES":
            continue
        code = _STRING_OR_COMMENT.sub(lambda m: " " * len(m.group(0)), text[start:end])
        for match in _IDENTIFIER.finditer(code):
            after, before = code[match.end():].lstrip(), code[:match.start()]
            if not after.startswith(":") or after.startswith(("::", ":=")) or re.search(r"\bfor\s+$", before):
                continue
            if sum(before.count(b) for b in "([{") == sum(before.count(b) for b in ")]}"):
                found.add(match.group(1))
    return found


def _settings_as_variables(text: str, names: list) -> dict:
    """
    {Maxima setting the question uses as a variable of its own: [(start, end) of its uses as a setting still, ev(x, numer)]}.
    `numer: p*x+1` turns Maxima's decimals on: 1/5 becomes 0.2, the input refuses a decimal, and every answer of those
    variants is left unmarked (a Quick question on limits, 2026-12-29: three rounds, and nobody could see why).
    """
    from agents.maxima_tidy import SETTINGS, _SETTING_VALUES
    own = {}
    for name, _, is_assignment, start, _ in names:
        value = re.match(r"\s*:\s*([^;$\n]*)", text[start + len(name):])
        if is_assignment and name in SETTINGS and value and value.group(1).strip() not in _SETTING_VALUES:
            own[name] = set()
    for name, _, _, start, _ in names:
        if name in own:
            depth, at = 0, start - 1
            while at >= 0 and (depth or text[at] != "(") and text[at] not in ";\n":
                depth += {")": 1, "(": -1}.get(text[at], 0)
                at -= 1
            if at >= 0 and text[at] == "(" and re.search(r"\bev\s*$", text[:at]):
                own[name].add(start)
    return own


def _unused_name(base: str, text: str) -> str:
    """base_1, base_2, ...: the first that neither appears in the text nor is forbidden."""
    used = set(_IDENTIFIER.findall(text))
    n = 1
    while f"{base}_{n}" in used or f"{base}_{n}" in FORBIDDEN_VARIABLES:
        n += 1
    return f"{base}_{n}"


# `ok: and(is(a=0), is(b=0))`: `and` and `or` stand between their parts in Maxima, never before them, and STACK refuses the
# whole question (three rounds lost on it, 2026-12-30). After a value or a closing bracket, `x and (y)`, it is right.
_BEFORE_ITS_PARTS = re.compile(r"(?:^|(?<=[:=(,;\[$])|(?<=\bthen)|(?<=\belse)|(?<=\bif)|(?<=\bnot)|(?<=\bis)|(?<=\band)|(?<=\bor))(\s*)\b(and|or)\s*\(")


def _between_their_parts(code: str) -> tuple:
    """(code, how many): each `and(a, b, c)` written `(a and b and c)`; the same length is not kept."""
    mended = 0
    hidden = _STRING_OR_COMMENT.sub(lambda m: "_" * len(m.group(0)), code)
    match = _BEFORE_ITS_PARTS.search(hidden)
    while match:
        depth, at, cuts = 1, match.end(), []
        while at < len(hidden) and depth:
            depth += (hidden[at] in "([{") - (hidden[at] in ")]}")
            if hidden[at] == "," and depth == 1:
                cuts.append(at)
            at += 1
        if depth:
            break
        edges = [match.end() - 1, *cuts, at - 1]
        parts = [(code[a + 1:b].strip(), hidden[a + 1:b].strip()) for a, b in zip(edges, edges[1:])]
        code, hidden = (f"{whole[:match.end(1)]}({f' {match.group(2)} '.join(part[i] for part in parts)}){whole[at:]}"
                        for i, whole in enumerate((code, hidden)))
        mended += 1
        match = _BEFORE_ITS_PARTS.search(hidden)
    return code, mended


# The letters a student writes for a constant of their own (agents/answer_forms.py). A question variable under that letter
# puts the teacher's value into the student's answer: in `y = 2+k*e^(-t)` typed by a student, k became 3, and "give the
# general solution" was marked as a particular one (2026-12-30).
def _taken_constants(text: str) -> set:
    from agents.answer_forms import CONSTANT_LETTERS, OWN_CONSTANT
    question_text = " ".join(text[start:end] for start, end, _, where in _spans(text) if where == "QUESTIONTEXT")
    return set(CONSTANT_LETTERS) if OWN_CONSTANT.search(question_text) else set()


def fix_forbidden_names(text: str) -> tuple:
    """(fixed text, one sentence per fix): the question's own variables under a forbidden name renamed, random( -> rand(."""
    between = 0
    for start, end, _ in sorted(_maxima_stretches(text), reverse=True):
        code, mended = _between_their_parts(text[start:end])
        if mended:
            text, between = text[:start] + code + text[end:], between + mended
    names = maxima_names(text)
    inputs = _input_names(text)
    replacements = []  # (start, old length, new text)
    fixes = ["The build wrote `and(a, b)` as `(a and b)`: Maxima has no other way."] if between else []
    # A variable the question itself sets: renamed wherever the Maxima uses it.
    assigned = {name for name, is_call, is_assignment, _, _ in names
                if is_assignment and name in FORBIDDEN_VARIABLES and name not in inputs}
    for name in sorted(assigned):
        new_name = _unused_name(name, text)
        replacements += [(start, len(name), new_name) for found, is_call, _, start, _ in names
                         if found == name and not is_call]
        fixes.append(f"The build renamed the variable `{name}` to `{new_name}` everywhere: "
                     f"STACK forbids the name {name}.")
    # A question variable students could read by typing its name: the same rename, the values unchanged.
    for name in sorted(_set_at_top_level(text) & STUDENT_READABLE - inputs - assigned):
        new_name = _unused_name(name, text)
        replacements += [(start, len(name), new_name) for found, is_call, _, start, _ in names
                         if found == name and not is_call]
        fixes.append(f"The build renamed the variable `{name}` to `{new_name}` everywhere: STACK lets students type "
                     f"{name}, which would show them its value.")
    for name in sorted((_set_at_top_level(text) & _taken_constants(text)) - inputs - assigned):
        new_name = f"given_{name}"   # not c_1, which a student may write for a constant too (judged blind, 2026-12-30)
        new_name = _unused_name(new_name, text) if re.search(rf"\b{new_name}\b", text) else new_name
        replacements += [(start, len(name), new_name) for found, is_call, _, start, _ in names
                         if found == name and not is_call]
        fixes.append(f"The build renamed the variable `{name}` to `{new_name}` everywhere: students choose the letter of their "
                     f"constant here, and {name} would have become its value.")
    # A variable named as one of Maxima's settings changes how Maxima works for the whole question.
    for name, as_setting in sorted(_settings_as_variables(text, names).items()):
        if name in assigned or name in inputs:
            continue
        new_name = _unused_name(name, text)
        replacements += [(start, len(name), new_name) for found, is_call, _, start, _ in names
                         if found == name and not is_call and start not in as_setting]
        fixes.append(f"The build renamed the variable `{name}` to `{new_name}` everywhere: {name} is one of Maxima's own "
                     "settings, and giving it a value changes how the whole question is worked out.")
    # random(n) is Maxima's; rand(n) is STACK's own, seeded by the variant, with the same arguments.
    calls = [(start, len("random"), "rand") for name, is_call, _, start, _ in names if name == "random" and is_call]
    if calls:
        replacements += calls
        fixes.append("The build changed `random(` to `rand(`: STACK forbids random, and rand is its seeded twin.")
    # The house rule since 2026-07 (log of the √2 Parsons sitting): a contrib
    # library loads from the server's own STACK, not over the network. STACK
    # allows both; the network form failed on the STACK-API.
    includes = [(start + m.start(), len(m.group(0)), f'stack_include("contribl://{m.group(1)}")')
                for start, end, _ in _maxima_stretches(text)
                for m in _CONTRIB_INCLUDE.finditer(text[start:end])]
    if includes:
        replacements += includes
        fixes.append('The build changed `stack_include_contrib("f.mac")` to `stack_include("contribl://f.mac")`: '
                     "the same library, from the server's own STACK.")
    for start, length, new_text in sorted(replacements, reverse=True):
        text = text[:start] + new_text + text[start + length:]
    return text, fixes


def forbidden_name_problems(text: str) -> list:
    """One line per forbidden name the Maxima still uses, naming where, with the usual alternative."""
    problems = []
    seen = set()
    for name, is_call, _, _, where in maxima_names(text):
        if is_call and name in FORBIDDEN_FUNCTIONS:
            key = (name, "function", where)
            alternative = check_lists.alternative(name) or "write it another way"
            line = f"`{name}(` in {where}: STACK forbids this function; {alternative}."
        elif not is_call and name in FORBIDDEN_VARIABLES:
            key = (name, "variable", where)
            line = f"`{name}` in {where}: STACK forbids {name} as a variable name; choose another name."
        else:
            continue
        if key not in seen:
            seen.add(key)
            problems.append(line)
    return problems
