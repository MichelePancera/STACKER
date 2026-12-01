"""
Solved examples as documentation (Michele, 2026-11-04: "avere all'interno della documentazione anche
degli esempi ... descritti o taggati ... ben esplorabili da un agente").

A catalog, made once before any build (tools/build_examples_catalog.py), holds one entry per example
question: what it is called, how far it can be trusted, the STACK features it uses, a line on what it
asks, and its fields as the agents read them (agents/question_fields_bridge.py's fields view). The
features are read by code from the question itself, so they are free and never wrong:
- its answer boxes (`input:radio`), the answer tests of its PRTs (`test:FacForm`);
- the CASText blocks it uses (`block:reveal`, `block:if`, `block:jsxgraph`), a plot (`plot`), languages (`lang`);
- how it draws (`rand:rand_with_prohib`, `rand:random_permutation`);
- how many boxes it has (`boxes:3`).

The reference desk (agents/docs_reader.py) reads it like the documentation: the docs finder names
examples from the index (one row each, never their fields), and a docs reader per part of an example's
fields copies out the pieces a step needs, checked by code to be in the example.

Sources (2026-11-05): STACK's whole library, about 2,500 questions, minus its documentation examples;
minus HELM since 2026-11-06 (non-commercial, issue #52), about 1,250.
The first catalog (2026-11-04) held only the documentation's examples and the feature examples, 92
questions; the big collections (HELM, the two refreshers, Introductory mathematics, Topics) have tests on
nearly every question and fixed variants on 80-91%, against 62% and 41% for the documentation examples.
Each entry now also says what it is about (`topic`, from the library's folders: the concept map comes
free), under which licence and from which file (for attribution), and which Maxima it computes
(`fingerprint`, agents/examples_search.py): Michele, 2026-11-05, similar Maxima matters more than
looks, and the nearest example is the nearest by concept. With 2,500 entries the finder no longer
reads them all: code shortlists them first (agents/examples_search.py).

An example's fields are compact: an answer box's settings show only where its author chose something
other than STACK's default, so an example shows what was decided. fields_as_steps() rewrites the
variables the way the Small-steps Maxima author writes them, one row each.
"""

import json
import os
import re
from dataclasses import asdict, dataclass, field, fields as dataclass_fields
from typing import Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Built locally from the sources below: their content, not this project's (like golden_steps.json).
CATALOG_PATH = os.path.join(PROJECT_ROOT, "reference", "examples", "examples_catalog.json")
# STACK's library inside a clone of STACK's source (STACK_SOURCE_DIR in .env): each folder taken, how far
# it can be trusted as an example, and its licence (STACK's doc/en/About/License.md: HELM is
# CC BY-NC 4.0, the rest of samplequestions CC BY-SA 4.0). A question adapted from one inherits its
# licence and owes it attribution, hence `source` on every entry.
LIBRARY_FOLDER = os.path.join("samplequestions", "stacklibrary")
BY_SA = "CC BY-SA 4.0"
BY_NC = "CC BY-NC 4.0"
LIBRARY_SOURCES = (
    # STACK's docs (doc/en/STACK_question_admin/Library/index.md): "intended as exemplar questions".
    ("Features", "STACK's feature example", BY_SA),
    # "templates for question authors to use. They should require a small amount of editing".
    ("Templates", "STACK's template (needs small edits)", BY_SA),
    # The collections written for real courses, tested and with fixed variants on most questions.
    ("Topics", "STACK library collection", BY_SA),
    ("Algebra-Refresher", "STACK library collection", BY_SA),
    ("Calculus-Refresher", "STACK library collection", BY_SA),
    ("Introductory-Mathematics", "STACK library collection", BY_SA),
    ("HELM", "STACK library collection", BY_NC),
)
# Read by no assistant: non-commercial, and the app may one day be paid for (Michele, 2026-11-05, issue #52).
# HELM stays listed above, so its licence is on record and an opt-in for non-commercial use stays one line away;
# a catalog built before this (2026-11-06) still holds it, and load_catalog leaves it out.
EXCLUDED_LICENCES = (BY_NC,)
# The collections the desk always shows the finder, whatever the request's words (agents/docs_reader.py):
# they illustrate STACK's features, and a request rarely names the feature it needs.
ALWAYS_SHOWN = ("Features", "Templates")
# Left out on purpose:
# - Doc-Examples: STACK's docs say "These are not intended as exemplar questions! (They may be
#   incomplete, and illustrate a starting point for an exercise for question authors to complete.)";
#   62% of them have tests and 41% fixed variants, and they were most of what a small model was shown
#   as examples before 2026-11-05.
# - Syntax_practice: drills that teach students how to type an answer; no mathematics to learn from.
_QUESTION = re.compile(r'<question type="stack">.*?</question>', re.S)
_NAME = re.compile(r"<name>\s*<text>(.*?)</text>", re.S)
_CATEGORY_INFO = re.compile(r"<info[^>]*>\s*<text>(.*?)</text>", re.S)
# The blocks an author writes in CASText, as STACK's source names them (stack/cas/castext2/blocks/); `comment`,
# `todo` and `lang` (tagged on its own) say nothing of what the question does. A name must be followed by a
# space, `]` or `/`: a Maxima list of lists, `[[diff(p,x),true],...]`, is no block (the catalog of
# 2026-11-04 tagged the Radio example `block:diff`).
STACK_BLOCKS = {"adapt", "adaptauto", "adaptbutton", "cors", "define", "escape", "foreach", "geogebra", "hint",
                "if", "iframe", "include", "javascript", "jsstring", "jsxgraph", "parsons", "reveal", "script",
                "style", "template", "textdownload"}
_BLOCK = re.compile(r"\[\[\s*([a-z_]+)(?=[\s\]/])")
# A PRT node of the fields view; one without a TEST line is graded by AlgEquiv, the format's default
# (agents/prt_qtest_format.py): 63 of the 92 examples had no test tag for it.
_NODE = re.compile(r"^NODE \w+:\s*\n(.*?)(?=^NODE \w+:|^PRT \w+:|^QTEST \w+:|^INPUT \w+:|\Z)", re.S | re.M)
_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)
_RANDOM = ("rand_with_prohib", "rand_with_step", "rand_selection", "random_permutation", "rand")


@dataclass
class Example:
    id: str
    title: str
    level: str
    tags: list = field(default_factory=list)
    description: str = ""
    fields: str = ""
    # Added 2026-11-05 with the whole library; a catalog written before reads them as these defaults.
    topic: str = ""                # where it sits in the library, readable: "Topics › Linear algebra › ..."
    licence: str = ""              # e.g. "CC BY-SA 4.0"
    source: str = ""               # its file inside STACK's library, for attribution
    fingerprint: list = field(default_factory=list)   # the Maxima it computes (examples_search.fingerprint)
    qtests: int = 0                # how many question tests it comes with
    seeds: int = 0                 # how many fixed (deployed) variants
    # Added 2026-11-26: Santiago's golden questions (agents/golden.py; not golden_steps), marked by a
    # `<name>_golden.md` in the open bank's folder, whose text is `golden_why`. Older catalogs: these defaults.
    golden: bool = False
    golden_why: str = ""


def tags_of(fields_text: str) -> list:
    """The STACK features an example uses, read from its fields view, in a fixed order."""
    tags = []
    boxes = re.findall(r"^INPUT (\w+):\s*\nTYPE:\s*(\w+)", fields_text, re.M)
    tags += sorted({f"input:{kind}" for _name, kind in boxes})
    tests = {(re.search(r"^TEST:\s*(\w+)", node, re.M) or [None, "AlgEquiv"])[1] for node in _NODE.findall(fields_text)}
    tags += sorted(f"test:{test}" for test in tests)
    tags += sorted({f"block:{b}" for b in _BLOCK.findall(fields_text) if b in STACK_BLOCKS})
    code = re.sub(r"/\*.*?\*/", " ", fields_text, flags=re.S)
    used = set()
    for name in _RANDOM:   # the longer names first, so `rand_with_prohib` isn't also `rand`
        if re.search(rf"\b{name}\s*\(", code):
            used.add(name)
            code = re.sub(rf"\b{name}\s*\(", " (", code)
    tags += sorted(f"rand:{name}" for name in used)
    if re.search(r"\bplot2?d?\s*\(", fields_text):
        tags.append("plot")
    if "[[lang" in fields_text:
        tags.append("lang")
    if boxes:
        tags.append(f"boxes:{len(boxes)}")
    return tags


def description_of(fields_text: str, limit: int = 100) -> str:
    """What the example asks, in its question text's first words: tags and maths delimiters taken out."""
    text = fields_text.split("QUESTIONTEXT:", 1)[-1].split("\nQUESTIONVARIABLES:", 1)[0]
    text = re.sub(r"\[\[.*?\]\]|<[^>]+>|\\[()\[\]]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit].rstrip() + ("…" if len(text) > limit else "")


# --- Compact fields: an answer box's settings only where its author chose them ----------------------

def _input_defaults() -> dict:
    """STACK's stock input settings, as the fields view names them (BOXSIZE: 15, ...)."""
    from agents.moodle_import_defaults import INPUT_DEFAULTS
    return {tag.upper(): value for tag, value in INPUT_DEFAULTS}


_INPUT_HEAD = re.compile(r"^INPUT \w+:\s*$")
_SETTING = re.compile(r"^([A-Z]+):[ \t]*(.*?)\s*$")
# The lines of an INPUT block that say what the box is, never dropped.
_INPUT_CORE = {"TYPE", "TANS", "ANSWERTEST"}


def compact_fields(fields_text: str) -> str:
    """
    The fields view with every answer-box setting at STACK's default, or empty, left out. The view lists
    all thirteen even at their default (it is made to be edited and written back); an example is only
    read, and thirteen lines of BOXSIZE: 15, STRICTSYNTAX: 1, ... per box hide the one its author chose
    (MUSTVERIFY: 0 on a Parsons box). The defaults are the ones the project already writes into every
    bank file (agents/moodle_import_defaults.py), so a setting left out here means exactly that value.
    """
    defaults = _input_defaults()
    kept, in_input = [], False
    for line in fields_text.split("\n"):
        if _INPUT_HEAD.match(line):
            in_input = True
        elif not line.strip():
            in_input = False    # an INPUT block ends at its blank line
        elif in_input:
            setting = _SETTING.match(line)
            if setting and setting.group(1) in defaults and setting.group(1) not in _INPUT_CORE:
                key, value = setting.groups()
                if value == "" or value == defaults[key]:
                    continue
        kept.append(line)
    return "\n".join(kept)


# --- Variables as the Small-steps Maxima author writes them ------------------------------------------

# A heading of the fields view (QUESTIONTEXT:, NODE 0:, INPUT ans1:): where a variables block ends.
_HEADING = re.compile(r"^(?:[A-Z]+:|(?:INPUT|PRT|NODE|QTEST) \w+:)\s*$")
_VARIABLE_BLOCKS = {"QUESTIONVARIABLES:", "FEEDBACKVARIABLES:"}
# A name as variable_rows reads a row's first cell (agents/small_steps_format.py's _IDENT): a letter first.
# A `%name` (HELM 3.3: `%eqn:(x+cc)*(x+bb)*(x+aa);`) made a row variable_rows cannot read, and reading it
# back dropped the expression without a word (review, 2026-11-05), so such a statement stays as written.
_ASSIGNMENT = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)\s*:(?!=)\s*(.*)$", re.S)
_COMMENT = re.compile(r"/\*.*?\*/", re.S)


def _string_end(code: str, i: int) -> int:
    """The index just after the Maxima string that opens at `code[i]` (a `"`), escapes walked over."""
    j = i + 1
    while j < len(code) and code[j] != '"':
        j += 2 if code[j] == "\\" else 1
    return min(j + 1, len(code))


def _statements(block: str) -> list:
    """
    A variables block cut into its pieces, in order: ("statement", text, trailing comment) for each
    Maxima statement up to its `;` or `$` (over as many lines as it takes), ("line", text) for what
    stands between them on its own line (a blank line, a comment alone). Strings and comments are
    walked over, so a `;` inside one ends nothing.
    """
    pieces, current, i, n = [], "", 0, len(block)
    while i < n:
        ch = block[i]
        if block.startswith("/*", i):
            end = block.find("*/", i + 2)
            end = n if end < 0 else end + 2
            current += block[i:end]
            i = end
        elif ch == '"':
            end = _string_end(block, i)
            current += block[i:end]
            i = end
        elif ch in ";$":
            current += ch
            i += 1
            # A comment after the `;`, on the same line, says what the statement is.
            rest = re.match(r"[ \t]*(/\*[^\n]*?\*/)?[ \t]*(?:\n|$)", block[i:])
            trailing = ""
            if rest:
                trailing = rest.group(1) or ""
                i += rest.end()
            pieces.append(("statement", current, trailing))
            current = ""
        elif ch == "\n" and not _COMMENT.sub("", current).strip():
            pieces.append(("line", current))   # nothing but blanks and comments so far: a line of its own
            current = ""
            i += 1
        elif ch == "\n" and _depth(current) == 0 and not _continues(current, block[i + 1:]):
            # STACK also reads a line break as the end of a statement, and 401 of the library's 2,479
            # questions write one variable a line with no `;` (HELM: `p: 0.991 + 0.001*rand(7)` then
            # `n: 5 + rand(4)`): cut only at `;`, their whole block became one row (2026-11-05).
            comment = re.search(r"(/\*[^\n]*?\*/)[ \t]*$", current)
            trailing = comment.group(1) if comment and _COMMENT.sub("", current[:comment.start()]).strip() else ""
            pieces.append(("statement", current[:comment.start()] if trailing else current, trailing))
            current = ""
            i += 1
        else:
            current += ch
            i += 1
    if _COMMENT.sub("", current).strip():
        pieces.append(("statement", current, ""))   # the last statement, without its `;`
    elif current:
        pieces.append(("line", current))
    return pieces


def _depth(code: str) -> int:
    """How many brackets ( [ { are still open in `code`, strings and comments walked over."""
    depth, i, n = 0, 0, len(code)
    while i < n:
        if code.startswith("/*", i):
            end = code.find("*/", i + 2)
            i = n if end < 0 else end + 2
        elif code[i] == '"':
            i = _string_end(code, i)
        else:
            depth += 1 if code[i] in "([{" else -1 if code[i] in ")]}" else 0
            i += 1
    return depth


# A statement goes on past a line break when its line ends with an operator, a comma or the `:` of an
# assignment, or when the next line starts with an operator or a closing bracket.
_ENDS_OPEN = re.compile(r"(?:[-+*/^=,:#<>]|\band|\bor|\bnot)\s*$")
_STARTS_ON = re.compile(r"^\s*(?:[-+*/^=,)\]}#<>]|and\b|or\b)")


def _continues(current: str, rest: str) -> bool:
    """Whether the statement in `current` goes on after the line break, given the text after it."""
    if _ENDS_OPEN.search(_COMMENT.sub(" ", current).rstrip()):
        return True
    following = next((line for line in rest.split("\n") if _COMMENT.sub("", line).strip()), "")
    return bool(_STARTS_ON.match(_COMMENT.sub("", following)))


def _one_line(code: str) -> str:
    """Maxima on one line: every run of blanks outside a string made one space."""
    out, i, n = [], 0, len(code)
    while i < n:
        if code[i] == '"':
            end = _string_end(code, i)
            out.append(code[i:end])
            i = end
        elif code[i].isspace():
            while i < n and code[i].isspace():
                i += 1
            out.append(" ")
        else:
            out.append(code[i])
            i += 1
    return "".join(out).strip()


# What may stand before a `|` that closes a `|x|`: the end of an operand. After anything else (an operator,
# an opening bracket, a comma, the start) a `|` opens one.
_OPERAND_END = re.compile(r"[A-Za-z0-9_)\]}%'!.]")


def _bars_as_abs(code: str) -> Optional[str]:
    """
    The code with STACK's `|x|` written abs(x), strings and comments untouched; None when its bars don't
    pair up. STACK reads `|x|` as abs(x) (HELM 2.7: `cfn1:|var-2|;`, HELM 3.5: `exp5:|var|>0;`), but
    variable_rows splits any line at a `|` outside a string, so a line holding one never read back
    (review, 2026-11-05: 6 of the catalog's blocks lost an expression that way).
    """
    out, depth, i, n = [], 0, 0, len(code)
    while i < n:
        if code.startswith("/*", i):
            end = code.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append(code[i:end])
            i = end
        elif code[i] == '"':
            end = _string_end(code, i)
            out.append(code[i:end])
            i = end
        elif code[i] == "|":
            before = _COMMENT.sub("", "".join(out)).rstrip()
            if depth and before and _OPERAND_END.match(before[-1]):
                out.append(")")
                depth -= 1
            else:
                out.append("abs(")
                depth += 1
            i += 1
        else:
            out.append(code[i])
            i += 1
    return None if depth else "".join(out)


def _code_of(text: str) -> str:
    """A statement's Maxima: its comments out, its `;` or `$` off."""
    return _COMMENT.sub(" ", text).strip().rstrip(";$").strip()


_STRING = re.compile(r'"(?:\\.|[^"\\])*"')


def _bars_outside_strings(code: str) -> bool:
    """Whether the code has a `|` outside its strings (one inside a string is text, and a row's cell keeps it)."""
    return "|" in _STRING.sub('""', code)


def _as_rows(block: str) -> str:
    """
    A variables block as rows `name | Maxima expression | what it is`; anything else kept as written.
    Every row reads back through variable_rows as the same Maxima (tests/test_examples_catalog.py checks
    it). The one statement that can't is one whose `|x|` bars don't pair up: it is kept as written, and
    variable_rows cuts it at the `|` (none in STACK's library, 2026-11-05).
    """
    out = []
    for piece in _statements(block):
        if piece[0] == "line":
            out.append(piece[1])
            continue
        _kind, text, trailing = piece
        if _bars_outside_strings(_code_of(text)):
            text = _bars_as_abs(text) or text
        code = _code_of(text)
        assignment = _ASSIGNMENT.match(code)
        # A row is one line: a string holding a line break (Features' Free-text_input, a model answer over
        # several lines) would spread the row over several, and variable_rows reads one line at a time.
        broken_string = any("\n" in s for s in _STRING.findall(code))
        if not assignment or broken_string or _bars_outside_strings(code):
            # A function definition `f(x) := ...`, a destructuring `[a,b]: ...`, a bare call: as written.
            out.append((text + (" " + trailing if trailing else "")).strip("\n"))
            continue
        comments = [c[2:-2].strip() for c in _COMMENT.findall(text + trailing)]
        meaning = "; ".join(_one_line(c) for c in comments if c)
        out.append(f"{assignment.group(1)} | {_one_line(assignment.group(2))} | {meaning}".rstrip())
    return "\n".join(out)


def fields_as_steps(fields_text: str) -> str:
    """
    The fields with QUESTIONVARIABLES and every FEEDBACKVARIABLES written as the Small-steps Maxima author
    writes variables (agents/small_steps_format.py's variable_rows, definitions/agents/maxima/2_core.md):
    one row per statement, `name | Maxima expression | what it is`, what it is being the statement's own
    /* comment */ when it has one, else empty. A statement that is not `name: expression` (a function
    definition, a bare call, a `%name`, a string over several lines) is kept as written, as variable_rows
    keeps it; STACK's `|x|` is written abs(x), since variable_rows splits a line at a `|`; the rest of the
    text is untouched. For Small steps only (Michele, 2026-11-05: examples in the form the steps write); our
    pipeline writes raw Maxima and is shown the fields as they are.
    """
    lines = fields_text.split("\n")
    out, i = [], 0
    while i < len(lines):
        out.append(lines[i])
        if lines[i].strip() not in _VARIABLE_BLOCKS:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and not _HEADING.match(lines[j]):
            j += 1
        block = lines[i + 1:j]
        end = len(block)
        while end and not block[end - 1].strip():
            end -= 1    # the blank lines before the next heading stay as they are
        if end:
            out.append(_as_rows("\n".join(block[:end])))
        out += block[end:]
        i = j
    return "\n".join(out)


# --- Where an example sits in the library -------------------------------------------------------------

# Folders that are how Moodle or gitsync stores the questions, not what they are about.
_TECHNICAL_FOLDER = re.compile(r"^(?:top|Course|Default\b.*|\d+-\d+-Questions-not-in-quizzes)$")
# A collection's codes for its chapters (Calculus-Refresher/CR_Diff_01): the label is the category's own
# description, which gitsync keeps next to the questions ("Derivatives of basic functions").
_CODE_FOLDER = re.compile(r"^[A-Z]+_[A-Za-z]+_\d+$")
# A folder name no rule reads well.
_FOLDER_NAMES = {"EigenVectVal": "Eigenvalues and eigenvectors"}
TOPIC_SEPARATOR = " › "


def _sentence(name: str) -> str:
    """`Matrix-Calculations` -> "Matrix calculations", `LinearAlgebra` -> "Linear algebra"; ODE stays ODE."""
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    shown = []
    for k, word in enumerate(w for w in re.split(r"[-_\s]+", name) if w):
        if len(word) > 1 and word.isupper():
            shown.append(word)
        elif k == 0:
            shown.append(word[0].upper() + word[1:].lower())
        else:
            shown.append(word.lower())
    return " ".join(shown)


def folder_label(name: str, category_info: str = "") -> str:
    """A library folder as a reader names it, or "" for a folder that says nothing of the topic."""
    if name in _FOLDER_NAMES:
        return _FOLDER_NAMES[name]
    if _TECHNICAL_FOLDER.match(name):
        return ""
    if _CODE_FOLDER.match(name):
        return category_info.strip() or _sentence(name)
    helm_quiz = re.match(r"^Course_quiz_(\d+)[_-](\d+)-(.+)$", name)   # HELM's workbook sections
    if helm_quiz:
        return f"{helm_quiz.group(1)}.{helm_quiz.group(2)} {_sentence(helm_quiz.group(3))}"
    section = re.match(r"^(\d+)-(\d+)-(.+)$", name)                    # HELM's "30-1-Rounding-error-..."
    if section:
        return f"{section.group(1)}.{section.group(2)} {_sentence(section.group(3))}"
    week = re.match(r"^Week-(\d+)-+(.+)$", name)                       # Introductory mathematics
    if week:
        return f"Week {week.group(1)} {_sentence(week.group(2))}"
    numbered = re.match(r"^(\d+)-(.+)$", name)                         # Algebra-Refresher's "15-Quadratic-..."
    if numbered:
        return f"{numbered.group(1)} {_sentence(numbered.group(2))}"
    return _sentence(name)


def topic_of(folders: list, category_info: Optional[dict] = None) -> str:
    """
    The concept path of a question from the folders above it, the collection first:
    ["Topics", "LinearAlgebra", "Matrix-Calculations"] -> "Topics › Linear algebra › Matrix calculations".
    `category_info` maps a folder's path inside the library ("Calculus-Refresher/CR_Diff_01") to its
    gitsync description, used where the folder's name is a code.
    """
    category_info = category_info or {}
    labels = [folder_label(name, category_info.get("/".join(folders[:k + 1]), "")) for k, name in enumerate(folders)]
    return TOPIC_SEPARATOR.join(label for label in labels if label)


def _category_description(folder: str) -> str:
    """The description gitsync keeps for a question folder (its gitsync_category.xml), or ""."""
    path = os.path.join(folder, "gitsync_category.xml")
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        info = _CATEGORY_INFO.search(f.read())
    return re.sub(r"\s+", " ", _CDATA.sub(r"\1", info.group(1))).strip() if info else ""


# --- Building the catalog -------------------------------------------------------------------------------

def _fields_view(model, render_fields_view) -> str:
    """
    The question's fields view; without its question tests when only they can't be shown. The view
    refuses a test whose answer note isn't the conventional `prt1-1-T` (it is made to be edited and
    written back), and that alone kept 12 of the library's questions out on 2026-11-05, three of them
    the eigenvalue questions of Topics. An example is only read, so its variables and PRTs still teach;
    its `qtests` count stays the real one.
    """
    from dataclasses import replace
    try:
        return render_fields_view(model)
    except ValueError:
        if not model.qtests:
            raise
        return render_fields_view(replace(model, qtests=[]))


def example_from(question) -> Optional[Example]:
    """
    One question of STACK's library (agents/plan_library.py's LibraryQuestion: read and parsed once, for
    the plan library, the open bank and this catalog alike) as an example; None when its fields view can't
    be made, since an example is its fields (the plan library keeps such a question, with thinner search
    features).
    """
    from agents.examples_search import fingerprint
    from agents.question_fields_bridge import render_fields_view
    try:
        fields_text = compact_fields(_fields_view(question.model, render_fields_view))
    except Exception:
        return None
    model = question.model
    return Example(
        id=question.key, title=question.title, level=question.level, tags=tags_of(fields_text),
        description=description_of(fields_text), fields=fields_text, topic=question.topic,
        licence=question.licence, source=question.source, fingerprint=sorted(fingerprint(fields_text)),
        qtests=len(model.qtests), seeds=sum(1 for option in model.options if option.tag == "deployedseed"))


def examples_from_library(source_dir: str) -> tuple:
    """(examples, ids of the questions our reader couldn't parse) from STACK's library in a clone of its source."""
    from agents.plan_library import library_questions   # it imports this module: imported here, when used
    examples, unreadable = [], []
    for question in library_questions(source_dir, unreadable):
        example = example_from(question)
        if example is None:   # a question our reader can't show is left out, and counted
            unreadable.append(question.key)
        else:
            examples.append(example)
    return examples, unreadable


def save_catalog(examples: list, path: str = CATALOG_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(e) for e in examples], f, ensure_ascii=False, indent=1)


def default_catalog_path() -> str:
    """
    The catalog to read when no path is given: the open bank's (index/examples_catalog.json in the clone
    OPEN_BANK_DIR names, committed there, so nothing is built on this machine) when it is there, else the
    one built here by tools/build_examples_catalog.py. Before the open bank (2026-11-26) only the local one
    existed, and where it wasn't built the Author's examples shelf was empty without a word.
    """
    from agents.open_bank import catalog_path, open_bank_dir
    folder = open_bank_dir()
    if folder and os.path.isfile(catalog_path(folder)):
        return catalog_path(folder)
    return CATALOG_PATH


def load_catalog(path: Optional[str] = None) -> dict:
    """
    id -> Example; {} when there is no catalog (no open bank, nothing built by tools/build_examples_catalog.py).
    With no path, the community banks' catalogs too (agents/community_banks.py, since 2026-11-28), after the open
    bank's: the Author's examples are shortlisted by code before any model reads them (agents/docs_reader.py), so
    more questions cost nothing per call.
    """
    if path:
        return _read_catalog(path)
    catalog = _read_catalog(default_catalog_path())
    catalog.update(_added_examples())
    from agents.community_banks import catalog_paths
    for extra in catalog_paths():
        try:
            catalog.update({key: e for key, e in _read_catalog(extra).items() if key not in catalog})
        except (OSError, ValueError):   # a clone mid-pull, a broken file: that bank is left out this time
            continue
    return catalog


def _added_examples() -> dict:
    """id -> Example of the open bank's questions sent in since its catalog was built (open_bank.added())."""
    from agents.open_bank import added, open_bank_dir
    folder = open_bank_dir()
    known = {f.name for f in dataclass_fields(Example)}
    examples = {}
    for item in added(folder) if folder else []:
        data = item.get("example")
        if not isinstance(data, dict) or data.get("licence") in EXCLUDED_LICENCES:
            continue
        try:
            example = Example(**{k: v for k, v in data.items() if k in known})
        except TypeError:
            continue
        examples[example.id] = example
    return examples


def _read_catalog(path: str) -> dict:
    if not os.path.isfile(path):
        return {}
    known = {f.name for f in dataclass_fields(Example)}
    with open(path, encoding="utf-8") as f:
        # A key missing (a catalog written before 2026-11-05) takes its default; one this code doesn't know is
        # skipped; an entry under a licence left out (EXCLUDED_LICENCES) is not read.
        return {item["id"]: Example(**{k: v for k, v in item.items() if k in known}) for item in json.load(f)
                if item.get("licence") not in EXCLUDED_LICENCES}


def buildable(examples: dict, input_types, blocks) -> dict:
    """
    The examples a pipeline could learn from: every block they use among `blocks` (one it can't write
    teaches nothing it can use), and, when they have answer boxes, one at least among `input_types` (STACK's
    reveal example has a true/false box Small steps doesn't build, and is still how a reveal is done).
    Small steps writes no JSXGraph or Parsons question, which were half the index (46 of 92).
    """
    def fits(example: Example) -> bool:
        used = {kind: [tag.split(":", 1)[1] for tag in example.tags if tag.startswith(f"{kind}:")]
                for kind in ("input", "block")}
        return all(block in blocks for block in used["block"]) and \
            (not used["input"] or any(box in input_types for box in used["input"]))
    return {key: example for key, example in examples.items() if fits(example)}


def index_text(examples: dict) -> str:
    """The finder's index: one row per example, its id first, never its fields."""
    # The topic (from the library's folders) says what an example is about where its title often doesn't
    # ("12.3.1.2 Classify roots").
    rows = ["| Example | Topic | Title | Level | Uses | Asks |", "|---|---|---|---|---|---|"]
    rows += [f"| `{e.id}` | {e.topic} | {e.title} | {e.level} | {', '.join(e.tags)} | {e.description} |"
             for e in examples.values()]
    return "\n".join(rows)


def library_dir(environ: Optional[dict] = None) -> str:
    """STACK_SOURCE_DIR from .env (the clone of STACK's source), or "" when it isn't set."""
    if environ is None:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
        environ = os.environ
    return (environ.get("STACK_SOURCE_DIR") or "").strip()
