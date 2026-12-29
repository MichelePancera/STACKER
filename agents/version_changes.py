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


def _elements(xml: str) -> dict:
    """{element name: its canonical texts, in order} of the question in the file."""
    parser = etree.XMLParser(remove_blank_text=True, remove_comments=True, resolve_entities=False, strip_cdata=True)
    root = etree.fromstring(xml.encode("utf-8"), parser)
    question = next((q for q in root.iter("question") if q.get("type") == "stack"), root)
    found: dict = {}
    for child in question:
        found.setdefault(child.tag, []).append(etree.tostring(child, method="c14n"))
    return found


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
    parts = [{"name": friendly_section_name(label), "how": how, "lines": _lines(old.get(label, ""), new.get(label, ""))}
             for how, labels in (("changed", changed), ("added", added), ("removed", removed)) for label in labels]
    told = {label.split(" ")[0] for label in [*changed, *added, *removed]}
    was, now = _elements(before), _elements(after)
    others = [_NAMES.get(tag, tag) for tag in dict.fromkeys([*was, *now])
              if was.get(tag) != now.get(tag) and _SHOWN_BY.get(tag) not in told]
    return {"parts": parts, "others": others}
