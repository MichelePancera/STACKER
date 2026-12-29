"""
The hand editor's form for the INPUT and QTEST sections, as plain logic:
one row per `KEY: value` line, the KEY a fixed label, only its value
editable (Michele, 2026-09-30: "le varie parti in maiuscolo che
corrispondono a dei fields ... non fossero editabili, e che fossero
editabili solo i loro valori").

Moved here from ui/keyed_section_editor.py for the web app (2026-10-07,
phase 1 step 2), so the dev UI and the web app's page read a section with
ONE parser; ui/keyed_section_editor.py keeps the Streamlit widgets.

WHAT EACH SECTION ACCEPTS mirrors the parsers the agents use, so the form
never offers a line they would reject:
  INPUT: one `KEY: value` per line (agents/author_fields.py's
         _parse_input_block). TYPE, TANS and ANSWERTEST are required; every
         other key is an input option (agents/moodle_import_defaults.py's
         INPUT_DEFAULTS lists STACK's, with their defaults).
  QTEST: DESCRIPTION, `INPUT <input>` and `EXPECT <prt>` lines, a value
         possibly running over several lines (agents/prt_qtest_format.py's
         parse_qtest_spec).
Text that doesn't read that way (a half-typed line, an unknown key) makes
the form step aside: the caller shows the plain text box so it can be fixed.

REMOVING AND ADDING: emptying an optional value removes its line (for an
input option, that means STACK's default: the import-safe expansion writes
it back on save); a required one stays as an empty line, so the check names
it. "Add" offers the keys the section doesn't have yet.
"""

import re
from typing import Optional

from agents.moodle_import_defaults import INPUT_DEFAULTS
from agents.prt_qtest_format import _iter_kv_blocks
from agents.prt_form import ANSWER_TESTS

# agents/author_fields.py's own line rule for an INPUT block.
_INPUT_LINE = re.compile(r"^([A-Z][A-Z0-9_]*):\s*(.*)$")

INPUT_REQUIRED = ("TYPE", "TANS", "ANSWERTEST")
# Every input option STACK has, in the order its own export writes them.
INPUT_OPTION_KEYS = [name.upper() for name, _ in INPUT_DEFAULTS]
INPUT_DEFAULT_VALUES = {name.upper(): value for name, value in INPUT_DEFAULTS}

# The keys whose value is a choice, shown as a dropdown rather than free
# text (Michele, 2026-09-30) — (value written in the text, label shown).
# Values and labels read from Moodle's own "Editing a STACK question" page
# (saved 2026-09-29, STACK 4.11); the answer tests are the PRT form's list,
# read from the same page. STRICTSYNTAX is no longer on Moodle's form but
# is still a 0/1 element, so it gets the same No/Yes.
_NO_YES = [("0", "No"), ("1", "Yes")]
INPUT_CHOICES = {
    "TYPE": [
        ("algebraic", "Algebraic input"), ("checkbox", "Checkbox"), ("dropdown", "Drop down list"),
        ("equiv", "Equivalence reasoning"), ("freetext", "Free-text"), ("geogebra", "GeoGebra"), ("json", "JSON"),
        ("matrix", "Matrix"),
        ("varmatrix", "Matrix of variable size"), ("notes", "Notes"), ("numerical", "Numerical"),
        ("parsons", "Parsons"), ("radio", "Radio"), ("singlechar", "Single character"), ("string", "String"),
        ("textarea", "Text area"), ("boolean", "True/False"), ("units", "Units"),
    ],
    "ANSWERTEST": ANSWER_TESTS,
    "INSERTSTARS": [
        ("0", "Don't insert stars"),
        ("1", "Insert stars for implied multiplication only"),
        ("2", "Insert stars assuming single-character variable names"),
        ("3", "Insert stars for spaces only"),
        ("4", "Insert stars for implied multiplication and for spaces"),
        ("5", "Insert stars assuming single-character variables, implied and for spaces"),
        ("6", "Insert stars for implied multiplication, spaces, and no user-functions"),
        ("7", "Insert stars for implied multiplication, spaces, no user-functions and assuming single-character var"),
    ],
    "SYNTAXATTRIBUTE": [("0", "Value"), ("1", "Placeholder")],
    "SHOWVALIDATION": [
        ("0", "No"), ("1", "Yes, with variable list"), ("2", "Yes, without variable list"), ("3", "Yes, compact"),
    ],
    "MUSTVERIFY": _NO_YES, "FORBIDFLOAT": _NO_YES, "REQUIRELOWESTTERMS": _NO_YES,
    "CHECKANSWERTYPE": _NO_YES, "STRICTSYNTAX": _NO_YES,
}


def choice_options(key: str, current: str) -> list:
    """
    The dropdown's (value, label) list for `key`, or [] for a free-text key.
    A current value the list doesn't know (an unusual spelling, a newer
    STACK's option) is kept as the first entry, so drawing the dropdown
    never silently changes it.
    """
    options = INPUT_CHOICES.get(key, [])
    if options and current and current not in [value for value, _ in options]:
        options = [(current, f"{current} (as written)")] + options
    return options


def _qtest_key_ok(key: str) -> bool:
    return key == "DESCRIPTION" or (key.startswith(("INPUT ", "EXPECT ")) and bool(key.split(" ", 1)[1].strip()))


# --- The logic: text in, rows out, and back --------------------------------


def split_rows(kind: str, body: str) -> Optional[list]:
    """
    The section's lines as [(KEY, value), ...] in their order, or None when
    the text doesn't read as this kind of section (the form then steps
    aside for the plain box). `kind` is "INPUT" or "QTEST".
    """
    if kind == "INPUT":
        rows = []
        for line in body.splitlines():
            if not line.strip():
                continue
            match = _INPUT_LINE.match(line.strip())
            if not match:
                return None
            rows.append((match.group(1), match.group(2).strip()))
    else:
        try:
            rows = _iter_kv_blocks(body)
        except ValueError:
            return None
        if not all(_qtest_key_ok(key) for key, _ in rows):
            return None
    keys = [key for key, _ in rows]
    if len(keys) != len(set(keys)):
        return None  # a key twice — only the text box can show which one wins
    return rows


def _required(kind: str) -> tuple:
    return INPUT_REQUIRED if kind == "INPUT" else ()


def join_rows(kind: str, rows: list) -> str:
    """
    The section's text again. An optional row whose value is empty is left
    out (for an input option: back to STACK's default); a required one
    stays, empty, so the check names what's missing.
    """
    lines = []
    for key, value in rows:
        value = value.strip()
        if not value and key not in _required(kind):
            continue
        lines.append(f"{key}: {value}".rstrip())
    return "\n".join(lines)


def set_row(rows: list, position: int, value: str) -> list:
    """`rows` with the value at `position` replaced."""
    new = list(rows)
    new[position] = (new[position][0], value)
    return new


def add_row(kind: str, rows: list, key: str, value: str) -> list:
    """
    `rows` with a new `KEY: value` line. An input option goes where STACK's
    own export puts it (after the options that come before it in
    INPUT_OPTION_KEYS); anything else goes at the end.
    """
    new = list(rows)
    if kind == "INPUT" and key in INPUT_OPTION_KEYS:
        rank = INPUT_OPTION_KEYS.index(key)
        position = len(new)
        for i, (existing, _) in enumerate(new):
            if existing in INPUT_OPTION_KEYS and INPUT_OPTION_KEYS.index(existing) > rank:
                position = i
                break
        new.insert(position, (key, value))
    elif kind == "QTEST" and key.startswith(("INPUT ", "DESCRIPTION")):
        # A test's inputs read before what it expects (the parser doesn't mind the order).
        first_expect = next((i for i, (k, _) in enumerate(new) if k.startswith("EXPECT ")), len(new))
        new.insert(0 if key == "DESCRIPTION" else first_expect, (key, value))
    else:
        new.append((key, value))
    return new


def addable_keys(kind: str, rows: list, input_names: list = (), prt_names: list = ()) -> list:
    """The keys "Add" offers: the section's possible keys it doesn't have yet."""
    present = {key for key, _ in rows}
    if kind == "INPUT":
        candidates = list(INPUT_REQUIRED) + INPUT_OPTION_KEYS
    else:
        candidates = ["DESCRIPTION"] + [f"INPUT {n}" for n in input_names] + [f"EXPECT {n}" for n in prt_names]
    return [key for key in candidates if key not in present]


# --- The whole form, as data (the web app's page draws it) --------------------------

# Moodle's own labels for an input's settings, read from its "Editing a STACK
# question" page (STACK 4.11, saved 2026-09-29), in that page's order.
INPUT_LABELS = {
    "TYPE": "Input type", "TANS": "Model answer", "BOXSIZE": "Input box size", "STRICTSYNTAX": "Strict syntax",
    "INSERTSTARS": "Insert stars", "SYNTAXHINT": "Syntax hint", "SYNTAXATTRIBUTE": "Hint attribute",
    "FORBIDWORDS": "Forbidden words", "ALLOWWORDS": "Allowed words", "FORBIDFLOAT": "Forbid float",
    "REQUIRELOWESTTERMS": "Require lowest terms", "CHECKANSWERTYPE": "Check the type of the response",
    "MUSTVERIFY": "Student must verify", "SHOWVALIDATION": "Show the validation", "OPTIONS": "Extra options",
}
_MOODLE_ORDER = list(INPUT_LABELS)

# ANSWERTEST is the pipeline's own signal about an input (which test its tree
# uses), not one of Moodle's input settings, so the web form doesn't show it;
# its line stays in the text untouched.
INPUT_HIDDEN = ("ANSWERTEST",)


def _qtest_label(key: str) -> str:
    if key == "DESCRIPTION":
        return "Description"
    kind, _, name = key.partition(" ")
    return f"What {name} gets" if kind == "INPUT" else f"Tree {name} should end at"


def _label(kind: str, key: str) -> str:
    return INPUT_LABELS.get(key, key) if kind == "INPUT" else _qtest_label(key)


def keyed_form(kind: str, body: str, change: Optional[dict] = None,
               input_names: list = (), prt_names: list = ()) -> dict:
    """
    The form for one INPUT or QTEST section (`kind`), whose text is `body`;
    `change`, if given, is applied first:
      {"kind": "set", "position": i, "value": "..."}   (i: the row's place in the text)
      {"kind": "add", "key": "BOXSIZE", "value": "20"}
    Returns {"body", "rows", "addable"}: each row with its key, Moodle's
    label, value, place in the text, its choices (a dropdown) or none, STACK's
    default, whether it's required, and whether the web form hides it. INPUT
    rows come in the order Moodle's form shows them. ValueError when the
    text doesn't read as this kind of section (the page shows the plain box).
    """
    if kind not in ("INPUT", "QTEST"):
        raise ValueError(f"No form for a {kind!r} section.")
    rows = split_rows(kind, body)
    if rows is None:
        raise ValueError(f"This {kind} section doesn't read as one KEY: value per line, so it can't be shown as a form.")
    if change:
        if change.get("kind") == "set":
            position = int(change["position"])
            if not 0 <= position < len(rows):
                raise ValueError(f"There is no line {position} in this section.")
            rows = set_row(rows, position, str(change.get("value") or ""))
        elif change.get("kind") == "add":
            key = str(change.get("key") or "")
            if key not in addable_keys(kind, rows, input_names, prt_names):
                raise ValueError(f"{key!r} can't be added to this section.")
            rows = add_row(kind, rows, key, str(change.get("value") or "").strip())
        else:
            raise ValueError(f"Unknown change to a section: {change.get('kind')!r}.")
        body = join_rows(kind, rows)
        rows = split_rows(kind, body) or []
    shown = []
    for position, (key, value) in enumerate(rows):
        shown.append({
            "key": key,
            "label": _label(kind, key),
            "value": value,
            "position": position,
            "choices": choice_options(key, value) if kind == "INPUT" else [],
            "default": INPUT_DEFAULT_VALUES.get(key) if kind == "INPUT" else None,
            "required": key in _required(kind),
            "hidden": kind == "INPUT" and key in INPUT_HIDDEN,
        })
    if kind == "INPUT":
        rank = {key: i for i, key in enumerate(_MOODLE_ORDER)}
        shown.sort(key=lambda row: rank.get(row["key"], len(rank)))
    addable = [key for key in addable_keys(kind, rows, input_names, prt_names)
               if not (kind == "INPUT" and key in INPUT_HIDDEN)]
    return {
        "body": body,
        "rows": shown,
        "addable": [{"key": key, "label": _label(kind, key),
                     "choices": choice_options(key, "") if kind == "INPUT" else [],
                     "default": INPUT_DEFAULT_VALUES.get(key) if kind == "INPUT" else None}
                    for key in addable],
    }
