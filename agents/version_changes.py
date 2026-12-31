"""
What is different between two versions of a question, for a person: part by part, and nothing left unsaid.

WHY. A lecturer with 200 questions of their own (evals T28, 2026-12-29) changed one sentence and wanted to see that nothing
else had moved. The history listed the versions by date and stopped there.

HOW. The parts a person edits come from the fields view, line by line. The whole file is compared too, element by
element, so that what the fields view doesn't show (tags, a picture, the deployed variants) is named and never passed
over: "nothing else is different" is said only when it is so. Both versions are read with STACK's defaults written out
(agents/moodle_import_defaults.py), as the bank writes them at a save: a value left out and the same value written are the same question.
"""

import difflib
import re

from lxml import etree

from agents.moodle_import_defaults import make_import_safe
from agents.human_edit import changed_sections, fields_text_from_xml, friendly_section_name, sections_from_fields_text
from agents.question_settings import KEYS, OPTIONS, STANDARD_FEEDBACK

_LINES_AROUND = 1
# The elements each part of the fields view stands for: a difference there is already told by the part.
_SHOWN_BY = {"questiontext": "QUESTIONTEXT", "questionvariables": "QUESTIONVARIABLES", "generalfeedback": "GENERALFEEDBACK",
             "questionnote": "QUESTIONNOTE", "input": "INPUT", "prt": "PRT", "qtest": "QTEST", "penalty": "PENALTY",
             **{key: "SETTINGS" for key in KEYS}}
_NAMES = {**{key: label.lower() for key, label, *_ in [*OPTIONS, *STANDARD_FEEDBACK]}, "name": "name", "tags": "tags", "deployedseed": "deployed variants", "defaultgrade": "default mark", "idnumber": "ID number",
          "specificfeedback": "specific feedback", "questiondescription": "question description", "hint": "hints", "penalty": "penalty",
          "stackversion": "the STACK version it is marked with (the bank writes it)", "questiontext": "a picture in the question text, or how the text is stored"}


def _lines(before: str, after: str) -> list:
    """[["=" | "-" | "+" | "…", text]]: the lines that changed, with one around them."""
    old, new, out = before.strip().splitlines(), after.strip().splitlines(), []
    for i, group in enumerate(difflib.SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(_LINES_AROUND)):
        if i:
            out.append(["…", ""])
        for what, a, b, c, d in group:
            if what == "equal":
                out += [["=", line] for line in old[a:b]]
            else:
                out += [["-", line] for line in old[a:b]] + [["+", line] for line in new[c:d]]
    return out


# What Moodle writes out at an export and a file may leave out, meaning the same (a real Moodle, 2026-12-30: 93 questions
# went in and came back, and every one "had changed"). A setting's blank is a value (no brackets), so only its default goes.
_STANDARD = {**{key: default for key, _, default, _ in OPTIONS}, "isbroken": "0", "hidden": "0", "defaultgrade": "1",
             **{f"prt{how}": f'[[commonstring key="symbolicprt{how}feedback"/]] [[commonstring key="defaultprt{how}feedback"/]]'
                for how in ("correct", "partiallycorrect", "incorrect")}}
_SETTINGS = {key for key, *_ in OPTIONS}
_NAMED = ("prt", "node", "expected", "testinput", "input")   # their order says nothing: each has its name
_ANY_ORDER = (*_NAMED, "deployedseed")


def _said(element) -> tuple:
    """(name, text, parts): what an element says, whatever the order of its parts, blanks left out and 1.0000000 as 1."""
    text = (element.text or "").strip()
    if re.fullmatch(r"-?\d+\.\d+", text) and element.tag != "text":
        text = f"{float(text):g}"
    # Moodle numbers a question's tests again, from 1.
    parts = [part for part in (_said(child) for child in element if child.tag != "testcase") if part[1] or part[2]]
    parts.sort(key=lambda part: (part[0], next((p[1] for p in part[2] if p[0] == "name"), "") if part[0] in _NAMED else ""))
    form = element.get("format", "html")
    if form not in ("html", "moodle_auto_format") and parts:
        parts.append(("format", form, ()))
    if element.tag == "file":
        parts.append(("name", element.get("name", ""), ()))
    return element.tag, text, tuple(parts)


def _text_of(said: tuple) -> str:
    return said[1] or next((part[1] for part in said[2] if part[0] == "text"), "")


def _elements(xml: str) -> dict:
    """{element name: what each says, in order} of the question in the file, what is standard left out."""
    parser = etree.XMLParser(remove_blank_text=True, remove_comments=True, resolve_entities=False, strip_cdata=True)
    root = etree.fromstring(xml.encode("utf-8"), parser)
    question = next((q for q in root.iter("question") if q.get("type") == "stack"), root)
    found: dict = {}
    for child in question:
        said = _said(child)
        if _text_of(said) == _STANDARD.get(child.tag, "") and not (child.tag not in _SETTINGS and _long(said)):
            continue
        found.setdefault(child.tag, []).append(said)
    for tag in _ANY_ORDER:
        if tag in found:
            found[tag].sort()
    return found


def _long(said: tuple) -> bool:
    """Parts besides its text: an input, a tree, a picture."""
    return any(part[0] not in ("text", "format") for part in said[2])


def _moved(label: str, was: dict, now: dict) -> bool:
    """Whether a part of the fields view says something else, or only the same in another order or in longhand."""
    kind, _, name = label.partition(" ")
    tags = [tag for tag, shown in _SHOWN_BY.items() if shown == kind]

    def said(found: dict, tag: str) -> list:
        one = [e for e in found.get(tag, []) if any(p[0] == "name" and _text_of(p) == name for p in e[2])]
        return one if kind in ("INPUT", "PRT") else found.get(tag, [])
    return not tags or any(said(was, tag) != said(now, tag) for tag in tags)


def changes(before: str, after: str) -> dict:
    """{"parts": [{"name", "how": "changed" | "added" | "removed", "lines"}], "others": [names of what else is different]}."""
    before, after = make_import_safe(before), make_import_safe(after)
    try:
        old_fields, new_fields = fields_text_from_xml(before), fields_text_from_xml(after)
    except ValueError:   # a tree or a test the fields view can't hold: only the names of what is different
        old_fields = new_fields = ""
    old = {s.label: s.body for s in sections_from_fields_text(old_fields)}
    new = {s.label: s.body for s in sections_from_fields_text(new_fields)}
    changed, added, removed = changed_sections(old_fields, new_fields)
    was, now = _elements(before), _elements(after)
    if "stackversion" not in was or "stackversion" not in now:   # a file with no mark says nothing of a version
        was.pop("stackversion", None), now.pop("stackversion", None)
    changed = [label for label in changed if _moved(label, was, now)]
    parts = [{"name": friendly_section_name(label), "how": how, "lines": _lines(old.get(label, ""), new.get(label, ""))}
             for how, labels in (("changed", changed), ("added", added), ("removed", removed)) for label in labels]
    told = {label.split(" ")[0] for label in [*changed, *added, *removed]}
    others = [_NAMES.get(tag, tag) for tag in dict.fromkeys([*was, *now])
              if was.get(tag) != now.get(tag) and _SHOWN_BY.get(tag) not in told]
    return {"parts": parts, "others": others}
