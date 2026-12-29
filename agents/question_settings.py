"""
A question's question-wide settings as text an assistant and a person can edit: the SETTINGS section of the
fields format (agents/author_fields.py), one `KEY: value` a line (issue #85, 2026-12-28: a matrix question
came out with square brackets, and nobody could ask the AI for round ones; the editor showed these read-only).

WHAT IT HOLDS: STACK's options (matrix brackets, multiplication sign, ...), the three standard feedback texts,
the question's name and its default mark.

ONLY WHAT IS WRITTEN CHANGES. The view shows the options whose value isn't STACK's default, so an ordinary
question has no SETTINGS section at all; a setting left out keeps its value, as PENALTY does. To go back to the
default, write the default. So a complete rewrite by the Author can't lose a setting it didn't mention.

The values are the ones STACK accepts (stack/options.class.php), with the labels of Moodle's own form; a value
it doesn't know is refused here, since STACK refuses the whole question for it.
"""

import html
import re
from typing import Callable, Optional

_NO_YES = [("0", "No"), ("1", "Yes")]
NONE = "none"  # how "no brackets" is written: an empty value would read as a line left blank

# (key, Moodle's label, STACK's default, [(value, label)]), in the order of Moodle's form.
OPTIONS = [
    ("questionsimplify", "Question-level simplify", "1", _NO_YES),
    ("assumepositive", "Assume positive", "0", _NO_YES),
    ("assumereal", "Assume real", "0", _NO_YES),
    ("decimals", "Decimal separator", ".", [(".", "Point: 3.14"), (",", "Comma: 3,14")]),
    ("scientificnotation", "Scientific notation", "*10", [("*10", "3.1 × 10^4"), ("E", "3.1E4")]),
    ("multiplicationsign", "Multiplication sign", "dot",
     [("dot", "Dot: 2·x"), ("cross", "Cross: 2×x"), ("onum", "Only between numbers: 2×3, 2x"), ("none", "None: 2x"),
      ("space", "Space: 2 x")]),
    ("sqrtsign", "Surd for square root", "1", _NO_YES),
    ("complexno", "Meaning and display of sqrt(-1)", "i", [("i", "i"), ("j", "j"), ("symi", "symi"), ("symj", "symj")]),
    ("inversetrig", "Inverse trigonometric functions", "cos-1",
     [("cos-1", "cos⁻¹(x)"), ("acos", "acos(x)"), ("arccos", "arccos(x)"), ("arsinh", "arccos(x), arsinh(x)")]),
    ("logicsymbol", "Logic symbols", "lang", [("lang", "Words: and, or"), ("symbol", "Symbols: ∧, ∨")]),
    ("matrixparens", "Default shape of matrix parentheses", "[",
     [("[", "[ ]"), ("(", "( )"), ("{", "{ }"), ("|", "| |"), (NONE, "None")]),
]
STANDARD_FEEDBACK = [
    ("prtcorrect", "Standard feedback for correct"),
    ("prtpartiallycorrect", "Standard feedback for partially correct"),
    ("prtincorrect", "Standard feedback for incorrect"),
]
OTHERS = [("name", "Question name"), ("defaultgrade", "Default mark")]

_DEFAULTS = {key: default for key, _, default, _ in OPTIONS}
_CHOICES = {key: [value for value, _ in choices] for key, _, _, choices in OPTIONS}
_FEEDBACK = [key for key, _ in STANDARD_FEEDBACK]
_WITH_TEXT = _FEEDBACK + ["name"]  # elements whose value is in a <text>
KEYS = [key for key, *_ in OPTIONS] + _FEEDBACK + [key for key, _ in OTHERS]

_LINE = re.compile(r"^\s*([A-Za-z]+)\s*:\s?(.*)$")


def parse_settings(body: str) -> dict:
    """The section's text as {key: value}. ValueError names a key or a value STACK doesn't have."""
    settings: dict = {}
    key = None
    for line in body.splitlines():
        match = _LINE.match(line)
        if match and match.group(1).lower() in KEYS:
            key = match.group(1).lower()
            if key in settings:
                raise ValueError(f"SETTINGS has {key.upper()} twice.")
            settings[key] = match.group(2)
        elif key in _FEEDBACK:
            settings[key] += "\n" + line  # a feedback text may run over several lines
        elif line.strip():
            raise ValueError(f"SETTINGS: '{line.strip()[:60]}' is not a setting. The settings are "
                             f"{', '.join(k.upper() for k in KEYS)}, one 'KEY: value' a line.")
    for key, value in settings.items():
        value = settings[key] = value.strip()
        if key in _CHOICES and value not in _CHOICES[key]:
            raise ValueError(f"SETTINGS: {key.upper()} can be {', '.join(_CHOICES[key])}; not '{value}'.")
        if key == "name" and not value:
            raise ValueError("SETTINGS: a question needs a NAME.")
        if key == "defaultgrade" and not re.fullmatch(r"\d+(\.\d+)?", value):
            raise ValueError(f"SETTINGS: DEFAULTGRADE is a number, not '{value}'.")
    return settings


def _element(xml: str, key: str):
    """The question's own element (never an input's or a tree's `<name>`): its inner text, as a match."""
    head = re.search(r"<question\b[^>]*type=\"stack\"[^>]*>", xml)
    inner = r"(?P<open><{0}\b[^>]*>\s*<text>)(?P<value>.*?)(?P<close></text>\s*</{0}>)" if key in _WITH_TEXT else \
        r"(?P<open><{0}\b[^>]*>)(?P<value>.*?)(?P<close></{0}>)"
    return re.compile(inner.format(key), re.S).search(xml, head.end() if head else 0)


def _read(raw: str) -> str:
    cdata = re.fullmatch(r"\s*<!\[CDATA\[(.*?)\]\]>\s*", raw, re.S)
    return cdata.group(1) if cdata else html.unescape(raw).strip()


def _write(key: str, value: str) -> str:
    if key in _FEEDBACK:
        return f"<![CDATA[{value}]]>" if value else ""
    return "" if key == "matrixparens" and value == NONE else html.escape(value, quote=False)


def read_setting(xml: str, key: str) -> Optional[str]:
    """The value the file gives, None when it leaves the setting out."""
    found = _element(xml, key)
    if found is None:
        return None
    value = _read(found.group("value"))
    return NONE if key == "matrixparens" and not value else value


def settings_text(option: Callable[[str], Optional[str]]) -> str:
    """The section for the fields view: the options set to something else than STACK's default ("" when none is).
    `option`: the question's own element by name (QuestionModel.option), None when the file leaves it out."""
    lines = []
    for key, default in _DEFAULTS.items():
        value = option(key)
        if key == "matrixparens" and value is not None and not value.strip():
            value = NONE
        if value is not None and value != default and value in _CHOICES[key]:
            lines.append(f"{key.upper()}: {value}")
    return "\n".join(lines)


def apply_settings(xml: str, body: str) -> str:
    """`xml` with the settings `body` writes; every other byte as it was."""
    for key, value in parse_settings(body).items():
        found = _element(xml, key)
        if found is None:   # there, but spelled <matrixparens/>: opened, or a second one would be added (2026-12-29)
            closed = re.search(rf"<{key}(\s[^>]*?)?\s*/>", xml)
            if closed:
                if value == (NONE if key == "matrixparens" else ""):
                    continue
                inside = "<text></text>" if key in _WITH_TEXT else ""
                xml = f"{xml[:closed.start()]}<{key}{closed.group(1) or ''}>{inside}</{key}>{xml[closed.end():]}"
                found = _element(xml, key)
        if found is not None:
            if read_setting(xml, key) != value:
                xml = xml[:found.start("value")] + _write(key, value) + xml[found.end("value"):]
            continue
        text = _write(key, value)
        element = (f'<{key} format="html">\n<text>{text}</text>\n</{key}>' if key in _FEEDBACK else
                   f"<{key}>\n<text>{text}</text>\n</{key}>" if key in _WITH_TEXT else f"<{key}>{text}</{key}>")
        # Before the first answer box, where Moodle's own export keeps them; at the end of a question without one.
        at = re.search(r"[ \t]*<input>", xml) or re.search(r"[ \t]*</question>", xml)
        if at is None:
            raise ValueError("No question in this document to set anything on.")
        xml = xml[:at.start()] + element + "\n" + xml[at.start():]
    return xml


def settings_for_the_author() -> str:
    """Every option with the values it takes, the first being STACK's default (the Author's instructions)."""
    def one(key: str, default: str) -> str:
        return f"{key.upper()} ({' '.join([default] + [v for v in _CHOICES[key] if v != default])})"
    return ", ".join(one(key, default) for key, default in _DEFAULTS.items())
