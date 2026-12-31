"""
What Moodle refuses in a question that STACK's engine takes: said here, before the file gets there.

WHY. On a real Moodle (4.5 with STACK 4.15.0, 2026-12-30) 3 in 60 questions made in this app were "marked as broken", and one of
them is enough for Moodle to import none of the file. Each had passed the STACK-API, which runs a question and never asks what
Moodle's editing form asks: a tree that goes round in a circle, a score of 2, a graph's description made by castext().

HOW. The rules are those of STACK's own form (questiontype.php: validate_fromform, validate_prt, validate_prt_node), the ones that
can be read off the file; what needs Maxima, STACK's check already runs. An empty question note is another of them, and a box's tree with no tag: both are filled
rather than reported (agents/moodle_import_defaults.py, explicit_note and explicit_tags). The lengths are those of Moodle's tables: a text longer
than its column stops the whole import with "Error writing to database", which names neither the question nor the text.

Considered: asking a Moodle. Nobody has a spare one, and this answers at once. `tools/test_moodle.py` makes one, to see
that this list is still the right one after a STACK release.
"""

import re
import xml.etree.ElementTree as ET

from agents.moodle_import_defaults import explicit_specificfeedback, explicit_tags

_LONGEST = 255
_LONGEST_NAME = 18


# Where Moodle keeps a text in a short column: (what holds it, the part, its name for a person, the most characters).
_SHORT = (("input", "forbidwords", "the forbidden words", 255), ("input", "allowwords", "the allowed words", 255),
          ("prt/node", "name", "the node's name", 8), ("prt/node", "description", "the node's description", 255),
          ("prt/node", "testoptions", "the answer test's option", 255), ("prt/node", "trueanswernote", "the answer note when true", 255),
          ("prt/node", "falseanswernote", "the answer note when false", 255),
          ("qtest", "description", "the test's description", 255), ("qtest/testinput", "value", "what the test types", 255),
          ("qtest/expected", "expectedanswernote", "the answer note the test expects", 1023))


def _text(element, path: str) -> str:
    found = element.find(path)
    if found is None:
        return ""
    inner = found.find("text")
    return ((inner if inner is not None else found).text or "")


def _number(text: str):
    try:
        return float(text)
    except ValueError:
        return None


def _expression(text: str, what: str) -> list:
    if not text.strip():
        return [f"{what} is empty."]
    if len(text.encode("utf-8")) > _LONGEST:
        return [f"{what} is longer than {_LONGEST} characters. Give it a name in the question variables, and use the name."]
    return [f"{what} ends with a semicolon: take it off."] if text.strip().endswith(";") else []


def _tree(prt) -> list:
    """What is wrong in one tree."""
    name = _text(prt, "name").strip()
    nodes = {_text(n, "name").strip(): n for n in prt.findall("node")}
    if not nodes:
        return [f"{name} has no nodes."]
    said = [f"The tree's name {name} is longer than {_LONGEST_NAME} characters."] if len(name) > _LONGEST_NAME else []
    value = _number(_text(prt, "value"))
    if value is not None and value < 0:
        said.append(f"{name} is worth less than 0.")
    notes, after = [], {}
    for key, node in nodes.items():
        where = f"{name}, node {key}"
        said += _expression(_text(node, "sans"), f"{where}: what is compared (SANS)")
        said += _expression(_text(node, "tans"), f"{where}: what it is compared with (TANS)")
        after[key] = []
        for side in ("true", "false"):
            for kind in ("score", "penalty"):
                number = _number(_text(node, side + kind))
                if number is not None and not 0 <= number <= 1:
                    said.append(f"{where}: the {kind} when {side} is {number:g}. It is a part of the tree's marks, from 0 to 1.")
            following = _text(node, side + "nextnode").strip() or "-1"
            if following != "-1":
                after[key].append(following)
                if following not in nodes:
                    said.append(f"{where}: when {side} it goes to node {following}, which isn't there.")
            note = _text(node, side + "answernote")
            notes.append(note)
            if not note.strip():
                said.append(f"{where}: the answer note when {side} is empty.")
            elif re.search(r"[|;:]", note):
                said.append(f"{where}: the answer note “{note.strip()}” has a | ; or : in it.")
    twice = sorted({note.strip() for note in notes if note.strip() and notes.count(note) > 1})
    if twice:
        said.append(f"{name}: two branches have the answer note “{twice[0]}”. Each needs its own.")
    if (circle := _goes_round(after)):
        said.append(f"{name}: its nodes go round in a circle: node {' → node '.join(circle)}. Each branch must go to a node further on, or "
                    "stop (-1).")
    else:
        starts = [key for key in nodes if not any(key in others for others in after.values())]
        said += [f"{name}: nothing leads to node {key}. Take it out, or send a branch to it." for key in starts[1:]]
    return said


def _goes_round(after: dict) -> list:
    """The nodes of a circle, in order, its first one again at the end; [] when there is none."""
    done, road = set(), []

    def walk(key: str) -> list:
        if key in road:
            return road[road.index(key):] + [key]
        if key in done or key not in after:
            return []
        road.append(key)
        circle = next(filter(None, (walk(following) for following in after[key])), [])
        road.pop()
        done.add(key)
        return circle
    return next(filter(None, (walk(key) for key in after)), [])


def _tags(question) -> list:
    """The boxes and the trees against the tags in the texts. A text in several languages has each tag once a language: not looked at."""
    text, feedback = _text(question, "questiontext"), _text(question, "specificfeedback")
    if "[[lang" in text + feedback:
        return []
    said = []
    boxes = [_text(i, "name").strip() for i in question.findall("input")]
    for name in boxes:
        for kind in ("input", "validation"):
            count = text.count(f"[[{kind}:{name}]]")
            if count != 1 and (count or f"[[input:{name}]]" in text):
                said.append(f"[[{kind}:{name}]] is {'missing from' if not count else f'{count} times in'} the question text: it goes there once.")
    for prt in question.findall("prt"):
        name = _text(prt, "name").strip()
        if (count := (text + feedback).count(f"[[feedback:{name}]]")) > 1:
            said.append(f"[[feedback:{name}]] is there {count} times: it goes there once.")
        elif not count and not re.search(rf"\[\[\s*feedback:\s*{re.escape(name)}\s*\]\]", text + feedback):
            said.append(f"No text has [[feedback:{name}]]: Moodle would drop that tree, and its marks. Put the tag in the question text, or take the tree out.")
    if not boxes and question.findall("prt"):
        said.append("There is no answer box, so there can be no tree.")
    return said


def _descriptions(question) -> list:
    """
    A graph whose [alt, …] is made by castext(). Drawn in the question variables, Moodle's form refuses it ("the alt tag
    definition must be a string"). Drawn in a text it goes in, STACK 4.13 shows it, and 4.15 gives the student that error.
    """
    code = _text(question, "questionvariables")
    made = set(re.findall(r"(\w+)\s*:[^;$]*\bcastext(?:_inline)?\s*\(", code))
    used = re.findall(r"\[\s*alt\s*,\s*(\w+)\s*(\(?)", " ".join(question.itertext()))
    return [f"The graph's description [alt, {name}] is made with castext(), which newer versions of STACK refuse. Write it in quotes, or build it with sconcat(...)."
            for name, call in dict.fromkeys(used) if name in made or (name.startswith("castext") and call)]


def _too_long(question) -> list:
    said = [f"The {what} is longer than {most} characters." for path, what, most in (("name", "question's name", 255), ("idnumber", "ID number", 100))
            if len(_text(question, path)) > most]
    for holder, part, what, most in _SHORT:
        outer, _, inner = holder.partition("/")
        for one in question.findall(outer):
            where = f"Question test {_text(one, 'testcase').strip()}" if outer == "qtest" else _text(one, "name").strip()
            for element in one.findall(inner) if inner else [one]:
                if len(text := _text(element, part)) > most:
                    node = f", node {_text(element, 'name').strip()}" if inner == "node" else ""
                    said.append(f"{where}{node}: {what} is longer than {most} characters ({len(text)}).")
    return said


def problems(xml: str) -> list:
    """In words, what Moodle would refuse in the questions of this file; [] when nothing, or when the file can't be read."""
    try:
        root = ET.fromstring(re.sub(r"^\s*<\?xml.*?\?>", "", explicit_tags(explicit_specificfeedback(xml)), flags=re.DOTALL))
    except ET.ParseError:
        return []   # said elsewhere, better
    said = []
    for question in [root] if root.tag == "question" else root.iter("question"):
        if question.get("type") != "stack":
            continue
        for box in question.findall("input"):
            name = _text(box, "name").strip()
            if len(name) > _LONGEST_NAME or not re.fullmatch(r"[A-Za-z]+|[A-Za-z]\w*[0-9A-Za-z]", name, re.ASCII):
                said.append(f"The answer box's name “{name}”: letters first, then letters and digits, {_LONGEST_NAME} at most.")
            said += _expression(_text(box, "tans"), f"{name}: the right answer (TANS)")
            if len(_text(box, "syntaxhint").encode("utf-8")) > _LONGEST:
                said.append(f"{name}: the syntax hint is longer than {_LONGEST} characters.")
        for prt in question.findall("prt"):
            said += _tree(prt)
        penalty = _number(_text(question, "penalty"))
        if penalty is not None and not 0 <= penalty <= 1:
            said.append(f"The penalty is {penalty:g}: it goes from 0 to 1.")
        said += _tags(question) + _descriptions(question) + _too_long(question)
    return [f"Moodle refuses this question. {one}" for one in said]
