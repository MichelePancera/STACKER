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

First source: STACK's own library, the documentation's examples and the feature examples (about a
hundred questions), official and organised by feature: what B6 lacked. A colleague's golden questions and
our banks' reviewed ones come next, each with its level.
"""

import json
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Built locally from the sources below: their content, not this project's (like golden_steps.json).
CATALOG_PATH = os.path.join(PROJECT_ROOT, "reference", "examples", "examples_catalog.json")
# STACK's library inside a clone of STACK's source (STACK_SOURCE_DIR in .env), and how far each part
# of it can be trusted as an example.
LIBRARY_FOLDER = os.path.join("samplequestions", "stacklibrary")
LIBRARY_SOURCES = (
    ("Doc-Examples", "STACK's documentation example"),
    ("Features", "STACK's feature example"),
)
_QUESTION = re.compile(r'<question type="stack">.*?</question>', re.S)
_NAME = re.compile(r"<name>\s*<text>(.*?)</text>", re.S)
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


def examples_from_library(source_dir: str) -> tuple:
    """(examples, unreadable count) from STACK's library in a clone of its source."""
    from agents.question_fields_bridge import render_fields_view
    from agents.question_model import parse_question_xml

    root = os.path.join(source_dir, LIBRARY_FOLDER)
    examples, unreadable = [], 0
    for folder, level in LIBRARY_SOURCES:
        for dirpath, _dirs, files in sorted(os.walk(os.path.join(root, folder))):
            for name in sorted(files):
                if not name.endswith(".xml"):
                    continue
                path = os.path.join(dirpath, name)
                with open(path, encoding="utf-8", errors="replace") as f:
                    questions = _QUESTION.findall(f.read())
                base = os.path.relpath(path, root)[:-4].replace(os.sep, "/")
                for number, xml in enumerate(questions, 1):
                    try:
                        fields_text = render_fields_view(parse_question_xml(f"<quiz>{xml}</quiz>"))
                    except Exception:   # a question our reader can't parse is left out, and counted
                        unreadable += 1
                        continue
                    title = _NAME.search(xml)
                    examples.append(Example(
                        id=base + (f"#{number}" if len(questions) > 1 else ""),
                        title=(_CDATA.sub(r"\1", title.group(1)).strip() if title else name[:-4]),
                        level=level, tags=tags_of(fields_text), description=description_of(fields_text),
                        fields=fields_text))
    return examples, unreadable


def save_catalog(examples: list, path: str = CATALOG_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(e) for e in examples], f, ensure_ascii=False, indent=1)


def load_catalog(path: str = CATALOG_PATH) -> dict:
    """id -> Example; {} when the catalog hasn't been built (tools/build_examples_catalog.py)."""
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {item["id"]: Example(**item) for item in json.load(f)}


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
    rows = ["| Example | Title | Level | Uses | Asks |", "|---|---|---|---|---|"]
    rows += [f"| `{e.id}` | {e.title} | {e.level} | {', '.join(e.tags)} | {e.description} |" for e in examples.values()]
    return "\n".join(rows)


def library_dir(environ: Optional[dict] = None) -> str:
    """STACK_SOURCE_DIR from .env (the clone of STACK's source), or "" when it isn't set."""
    if environ is None:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
        environ = os.environ
    return (environ.get("STACK_SOURCE_DIR") or "").strip()
