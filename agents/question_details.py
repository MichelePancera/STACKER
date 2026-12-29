"""
What a question carries beside its fields, changed by hand in the editor (2026-12-29, Michele: "it must be convenient
for people editing without AI too"): its tags, ID number, description, specific feedback and deployed variants. The
editor showed them and couldn't change them, so a teacher went to Moodle for a tag.

Each travels as a section of the page's form, beside the fields' own (LABELS), and goes straight into the file: the
fields view the assistants read stays as it was, on purpose, since they have nothing to do there. One left as it was
isn't touched, so the file changes only where the person changed it.
"""

import html
import re
from typing import Callable
from xml.etree import ElementTree

from agents.question_assembler import cdata

IDNUMBER, DESCRIPTION, SPECIFIC, TAGS, DEPLOYED = "IDNUMBER", "DESCRIPTION", "SPECIFICFEEDBACK", "TAGS", "DEPLOYED"
LABELS = (IDNUMBER, DESCRIPTION, SPECIFIC, TAGS, DEPLOYED)


def _question(xml: str):
    root = ElementTree.fromstring(xml)
    return root if root.tag == "question" else root.find("question")


def details_of(xml: str) -> dict:
    """{label: its text in the form}: the tags with commas between, the variants with spaces."""
    question = _question(xml)

    def text(tag: str) -> str:
        found = question.find(tag)
        return "" if found is None else (found.findtext("text") if found.find("text") is not None else found.text) or ""
    return {IDNUMBER: text("idnumber").strip(), DESCRIPTION: text("questiondescription"), SPECIFIC: text("specificfeedback"),
            TAGS: ", ".join(filter(None, ((t.findtext("text") or "").strip() for t in question.findall("tags/tag")))),
            DEPLOYED: " ".join((s.text or "").strip() for s in question.findall("deployedseed"))}


def _html(tag: str) -> Callable:
    return lambda value: f'<{tag} format="html">\n<text>' + (cdata(value) if value.strip() else "") + f"</text>\n</{tag}>"


def _tags(value: str) -> str:
    names = dict.fromkeys(name.strip() for name in re.split(r"[,\n]", value) if name.strip())
    return "<tags>\n" + "".join(f"<tag><text>{html.escape(name, quote=False)}</text></tag>\n" for name in names) + "</tags>" if names else ""


_WRITTEN = {
    IDNUMBER: ("idnumber", lambda value: f"<idnumber>{html.escape(value.strip(), quote=False)}</idnumber>"),
    DESCRIPTION: ("questiondescription", _html("questiondescription")),
    SPECIFIC: ("specificfeedback", _html("specificfeedback")),
    TAGS: ("tags", _tags),
}


def _range(part: str) -> list[str]:
    """'1-10' is the first ten; anything else is itself. At most a hundred: a slip of the keyboard isn't ten thousand variants."""
    ends = re.fullmatch(r"(\d{1,10})-(\d{1,10})", part)
    first, last = (int(ends[1]), int(ends[2])) if ends else (0, -1)
    return [str(seed) for seed in range(first, last + 1)] if 0 <= last - first < 100 else [part]


def with_details(xml: str, details: dict) -> str:
    """`xml` with the details that differ from its own; every other byte as it was. ValueError, for the person, on a variant
    that isn't a whole number."""
    now = details_of(xml)
    for label, value in details.items():
        if label not in LABELS or value.strip() == now[label].strip():
            continue
        if label == DEPLOYED:
            from agents.seed_choice import with_deployed_seeds
            seeds = list(dict.fromkeys(seed for part in re.split(r"[\s,;]+", re.sub(r"\s*[-–]\s*", "-", value.strip())) if part for seed in _range(part)))
            wrong = next((seed for seed in seeds if not re.fullmatch(r"\d{1,10}", seed)), None)
            if wrong:
                raise ValueError(f"Deployed variants are whole numbers, as 1, 2, 3 or 1-10: '{wrong}' isn't one.")
            if seeds != now[DEPLOYED].split():
                xml = with_deployed_seeds(xml, seeds)
            continue
        tag, write = _WRITTEN[label]
        element = write(value)
        whole = re.compile(rf"<{tag}\b[^>]*?(?:/>|>.*?</{tag}>)", re.S)
        there = whole.search(xml)
        words = there and tag in ("questiondescription", "specificfeedback") and re.search(r"<text>.*?</text>|<text\s*/>", there[0], re.S)
        if words:   # its words alone: the pictures in it are files beside them, and it keeps its format
            element = there[0].replace(words[0], re.search(r"<text>.*</text>", element, re.S)[0], 1)
        if there:
            xml = xml[:there.start()] + element + xml[there.end():]
        elif element:
            at = re.search(r"[ \t]*<input>", xml) or re.search(r"[ \t]*</question>", xml)
            xml = xml[:at.start()] + element + "\n" + xml[at.start():]
    return xml
