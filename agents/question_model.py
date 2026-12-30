"""
The read side of the XML<->fields interface: turn a complete STACK question
XML document into a structured, de-escaped "question model" an agent (or a
future UI) can inspect field by field, without ever seeing raw XML.

WHY THIS EXISTS (the whole point of the redesign, 2026-07-26):
Until now a question lived as TWO artifacts — a `_fields.md` source of truth
and a `.xml` regenerated from it by agents/question_assembler.py. That
assembler is deliberately minimal: it only emits the fields it models, so
anything it doesn't model (idnumber, ~20 question-level option elements,
hints, PRT score-modes, ...) was silently DROPPED every time the .xml was
rebuilt. Confirmed data loss on real merged questions (see PROJECT_LOG.md,
"the fields->XML assembler is lossy").

The fix is to make the .xml the single source of truth and make "fields" an
in-memory READ/WRITE interface over it, instead of a parallel file. This
module is the READ half:

  parse_question_xml(xml) -> QuestionModel

The old assembler started from NOTHING and added back only what it modeled,
so unmodeled == dropped. This reader does the opposite: it starts from the
WHOLE real document and exposes it, so unmodeled == carried through. Every
direct child of <question> this reader doesn't structurally model still shows
up verbatim in `.options` (a plain (tag, content) list, repeats and order
preserved) — idnumber, defaultgrade, the STACK display/grading options,
repeated <deployedseed>, <tags>, <hints>, and anything a future STACK version
adds. Nothing has to be enumerated in advance for it to survive: the guardrail
("never silently drop anything") holds by construction, not by a list we keep
up to date.

DE-ESCAPING IS FREE ON READ: Python's XML parser already returns the real,
de-escaped text of every element — whether it was written as `<![CDATA[...]]>`
or with `&lt;`/`&amp;` entities, `.text` comes back as the plain content. So a
model built from the parse tree hands agents clean content directly, with no
XML noise and no un-escaping logic of our own to get wrong. (Re-escaping on the
WRITE side is the separate, deterministic job of the splice writer — see the
build plan; this module only reads.)

WHY WE STILL KEEP THE RAW XML STRING (`.raw_xml`):
The write side (a later step) edits by SPLICING re-escaped content back into
the original text, not by re-serialising this model — so a field nobody touches
stays byte-for-byte identical (a no-op round-trip is the identity function, and
can't reformat CDATA/whitespace/attribute order the way re-serialising a parse
tree would). This model therefore carries the exact source text it was built
from, so the writer always has the real bytes to splice into.

PRTs ARE MODELLED COMPLETELY (see PrtModel/PrtNodeModel):
Every field the Moodle PRT editor exposes — PRT-level value/autosimplify/
feedbackstyle/feedbackvariables, and per node the answer test, SAns, TAns,
test options, quiet flag, and for each of the true/false branches the score
MODE ("mod", almost always "=", but "+"/"-" do occur in real questions — see
reference/examples/on-demand/find_subspaces_prt_example.xml), score, penalty, next
node, answer note, and feedback. Modelling the full, finite PRT shape (rather
than only the subset the compact spec cares about) is what makes an XML->model
round-trip lossless by construction, so no PRT is ever un-representable. The
compact judgment-only spec agents read/write (agents/prt_qtest_format.py)
becomes a lossless COMPRESSION of this complete model in a later step, not a
lossy approximation of the XML.
"""

import re
from dataclasses import dataclass, field
from typing import Optional
from xml.etree import ElementTree


# --- The structured read model -------------------------------------------
#
# Each dataclass below is a plain, de-escaped view of one part of the
# question. None of them holds XML syntax — that only exists in `.raw_xml`
# on QuestionModel and (later) in what the splice writer produces.


@dataclass
class NamedContent:
    """
    One rich-text field: its de-escaped content plus the `format` attribute
    STACK stores alongside it (e.g. "html", "moodle_auto_format"). Used for
    questiontext / generalfeedback / questionnote / a PRT node's feedback —
    every field whose real content lives inside a nested <text> element.
    `format` is "" when the source element carried no format attribute.
    """
    content: str
    format: str = ""


@dataclass
class QuestionOption:
    """
    One direct child of <question> this reader doesn't structurally model —
    carried through verbatim so nothing is ever dropped (see module
    docstring). `tag` is the element name (e.g. "idnumber", "defaultgrade",
    "deployedseed"); `content` is its de-escaped text (concatenated across
    any nested elements, so a `<tags>`/`<hints>` block still yields readable
    text). Repeats and document order are preserved by keeping these in a
    list on QuestionModel, not a dict.
    """
    tag: str
    content: str


@dataclass
class InputModel:
    """
    One `[[input:NAME]]` slot. `type` and `tans` are pulled out because every
    input has them and they're what an agent reasons about; every OTHER child
    element (boxsize, syntaxhint, syntaxattribute, forbidfloat, showvalidation,
    the options block for dropdowns, ...) is carried through verbatim in
    `options`, de-escaped, in document order — same "model the common fields,
    never drop the rest" rule as the question level.
    """
    name: str
    type: str = ""
    tans: str = ""
    options: list = field(default_factory=list)  # list[QuestionOption]


@dataclass
class PrtBranchModel:
    """
    One side (true or false) of a PRT node's outcome — the row the Moodle
    editor labels "Node N when true"/"...when false". Every field is optional
    because STACK omits whatever sits at its own default; a field left as
    None/"" here means the source XML didn't state it.

    `score_mode` is the editor's "Mod" column (STACK tag `<truescoremode>`/
    `<falsescoremode>`): "=", "+", "-", ... — almost always "=", which is why
    the compact spec will omit it in the common case, but it is modelled here
    so the rare "+"/"-" is never lost.
    """
    score_mode: str = ""
    score: str = ""
    penalty: str = ""
    next_node: str = ""
    answer_note: str = ""
    feedback: Optional[NamedContent] = None


@dataclass
class PrtNodeModel:
    """
    One <node> of a PRT, modelled completely. `index` is STACK's own node
    number (its <name>). The comparison itself is answer_test/sans/tans;
    test_options and quiet are the node's remaining STACK-level settings;
    `description` is the optional label. `true_branch`/`false_branch` hold the
    two outcomes (see PrtBranchModel). `other` carries any node child element
    this model doesn't name, verbatim — the same guardrail one level down.
    """
    index: str
    answer_test: str = ""
    sans: str = ""
    tans: str = ""
    test_options: str = ""
    quiet: str = ""
    description: str = ""
    true_branch: PrtBranchModel = field(default_factory=PrtBranchModel)
    false_branch: PrtBranchModel = field(default_factory=PrtBranchModel)
    other: list = field(default_factory=list)  # list[QuestionOption]


@dataclass
class PrtModel:
    """
    One whole <prt>, modelled completely (see module docstring). PRT-level
    settings mirror the Moodle editor's own top row: `value` (Question value),
    `auto_simplify`, `feedback_style`, and `feedback_variables` (its Maxima
    code, de-escaped). `nodes` are the ordered PrtNodeModel. `other` carries
    any unrecognised PRT child verbatim.
    """
    name: str
    value: str = ""
    auto_simplify: str = ""
    feedback_style: str = ""
    feedback_variables: str = ""
    nodes: list = field(default_factory=list)  # list[PrtNodeModel]
    other: list = field(default_factory=list)  # list[QuestionOption]


@dataclass
class QtestExpectedModel:
    """One <expected> row of a qtest case — which PRT, and the score/penalty/answer-note it should resolve to."""
    prt_name: str
    score: str = ""
    penalty: str = ""
    answer_note: str = ""


@dataclass
class QtestModel:
    """One <qtest> case: its number, optional description, the input values it submits, and what it expects."""
    testcase: str
    description: str = ""
    inputs: list = field(default_factory=list)    # list[(input_name, value)]
    expected: list = field(default_factory=list)  # list[QtestExpectedModel]


@dataclass
class QuestionModel:
    """
    The whole question, read from XML. `raw_xml` is the exact source text
    (kept for the splice writer — see module docstring). The four flat fields
    are de-escaped rich text; `inputs`/`prts`/`qtests` are the structured
    parts; `options` is every other question-level element, carried verbatim
    so nothing is dropped.
    """
    raw_xml: str
    title: str = ""
    question_text: Optional[NamedContent] = None
    question_variables: Optional[NamedContent] = None
    general_feedback: Optional[NamedContent] = None
    question_note: Optional[NamedContent] = None
    inputs: list = field(default_factory=list)   # list[InputModel]
    prts: list = field(default_factory=list)     # list[PrtModel]
    qtests: list = field(default_factory=list)   # list[QtestModel]
    options: list = field(default_factory=list)  # list[QuestionOption]

    def option(self, tag: str) -> Optional[str]:
        """
        The de-escaped content of the first question-level option with this
        tag, or None if the question has none. A convenience for the common
        "does this question have an <idnumber>, and what is it?" lookup —
        repeats (e.g. several <deployedseed>) are still all present in
        `.options`; this just returns the first.
        """
        for opt in self.options:
            if opt.tag == tag:
                return opt.content
        return None


# --- Parsing -------------------------------------------------------------
#
# ElementTree does all the de-escaping for us (see module docstring): every
# `.text` below is already the real content, CDATA or entities resolved.

# Direct children of <question> that this reader models structurally, so they
# are NOT swept into the generic `.options` bucket. Everything else is.
_STRUCTURAL_QUESTION_CHILDREN = {
    "name", "questiontext", "questionvariables", "generalfeedback",
    "questionnote", "input", "prt", "qtest",
}


def _text_child(el: ElementTree.Element) -> Optional[ElementTree.Element]:
    """The element's direct <text> child, if it has one (rich-text fields nest their content in <text>)."""
    return el.find("text")


def _named_content(el: Optional[ElementTree.Element]) -> Optional[NamedContent]:
    """
    Build a NamedContent from a rich-text element (questiontext, a node's
    truefeedback, ...) whose real content lives in a nested <text>. Returns
    None if `el` is absent, so an omitted optional field reads as None rather
    than an empty shell.
    """
    if el is None:
        return None
    text_el = _text_child(el)
    content = (text_el.text if text_el is not None else el.text) or ""
    return NamedContent(content=content, format=el.get("format", ""))


def _flat_text(el: ElementTree.Element) -> str:
    """
    All de-escaped text under `el`, concatenated — for a plain option element
    whose value is either bare (`<idnumber>X</idnumber>`) or spread across
    nested elements (`<tags><tag><text>X</text></tag></tags>`). itertext()
    walks both cases without us having to know the element's inner shape.
    """
    return "".join(el.itertext()).strip()


def _scalar(node: ElementTree.Element, tag: str) -> str:
    """The de-escaped text of `node`'s direct child `tag`, or "" if absent — for bare scalar fields (answertest, sans, score, ...)."""
    child = node.find(tag)
    if child is None or child.text is None:
        return ""
    return child.text.strip()


def _parse_input(el: ElementTree.Element) -> InputModel:
    model = InputModel(name=_scalar(el, "name"), type=_scalar(el, "type"), tans=_scalar(el, "tans"))
    for child in el:
        if child.tag in ("name", "type", "tans"):
            continue
        model.options.append(QuestionOption(tag=child.tag, content=_flat_text(child)))
    return model


# The child tags of a <node> that map onto one of the two branches, split by
# the "true"/"false" prefix STACK uses. Kept as a set so the parser can route
# each child to the right branch (or to `other` if it's none of these).
_BRANCH_SUFFIXES = {
    "scoremode": "score_mode", "score": "score", "penalty": "penalty",
    "nextnode": "next_node", "answernote": "answer_note", "feedback": "feedback",
}
# The node's own (non-branch) fields, tag -> attribute on PrtNodeModel.
_NODE_SCALAR_FIELDS = {
    "answertest": "answer_test", "sans": "sans", "tans": "tans",
    "testoptions": "test_options", "quiet": "quiet", "description": "description",
}


def _parse_node(el: ElementTree.Element) -> PrtNodeModel:
    node = PrtNodeModel(index=_scalar(el, "name"))
    for child in el:
        tag = child.tag
        if tag == "name":
            continue
        if tag in _NODE_SCALAR_FIELDS:
            setattr(node, _NODE_SCALAR_FIELDS[tag], (child.text or "").strip())
            continue
        branch = None
        suffix = None
        if tag.startswith("true"):
            branch, suffix = node.true_branch, tag[len("true"):]
        elif tag.startswith("false"):
            branch, suffix = node.false_branch, tag[len("false"):]
        if branch is not None and suffix in _BRANCH_SUFFIXES:
            attr = _BRANCH_SUFFIXES[suffix]
            if attr == "feedback":
                branch.feedback = _named_content(child)
            else:
                setattr(branch, attr, (child.text or "").strip())
            continue
        # Anything the model doesn't name (a future STACK node field) survives here.
        node.other.append(QuestionOption(tag=tag, content=_flat_text(child)))
    return node


_PRT_SCALAR_FIELDS = {
    "value": "value", "autosimplify": "auto_simplify", "feedbackstyle": "feedback_style",
}


def _parse_prt(el: ElementTree.Element) -> PrtModel:
    prt = PrtModel(name=_scalar(el, "name"))
    for child in el:
        tag = child.tag
        if tag == "name":
            continue
        if tag in _PRT_SCALAR_FIELDS:
            setattr(prt, _PRT_SCALAR_FIELDS[tag], (child.text or "").strip())
        elif tag == "feedbackvariables":
            text_el = _text_child(child)
            prt.feedback_variables = ((text_el.text if text_el is not None else child.text) or "").strip()
        elif tag == "node":
            prt.nodes.append(_parse_node(child))
        else:
            prt.other.append(QuestionOption(tag=tag, content=_flat_text(child)))
    return prt


_CT_WRAP = re.compile(r"^CT:\{#((?:(?!#\}).)*)#\}$", re.DOTALL)   # one wrapper only: `CT:{#a#}/{#b#}` stays as it is


def _unwrap_ct_recipe(value: str) -> str:
    """
    Strip the `CT:{#...#}` construction the assembler wraps a qtest input recipe
    in (agents/prt_qtest_format.py's _qtest_input_value) back to the bare
    recipe, so the parsed model holds what the author wrote — the wrapping is a
    build-time detail, and parse/build must stay inverse for a round-trip to
    stay faithful (agents/question_views.py's qtest_spec_is_faithful). A value
    with no such wrapper (a plain recipe, or an explicit RAW: string) is
    returned unchanged.
    """
    match = _CT_WRAP.match(value.strip())
    return match.group(1) if match else value


def _parse_qtest(el: ElementTree.Element) -> QtestModel:
    qtest = QtestModel(testcase=_scalar(el, "testcase"), description=_scalar(el, "description"))
    for testinput in el.findall("testinput"):
        qtest.inputs.append((_scalar(testinput, "name"), _unwrap_ct_recipe(_scalar(testinput, "value"))))
    for expected in el.findall("expected"):
        qtest.expected.append(QtestExpectedModel(
            prt_name=_scalar(expected, "name"),
            score=_scalar(expected, "expectedscore"),
            penalty=_scalar(expected, "expectedpenalty"),
            answer_note=_scalar(expected, "expectedanswernote"),
        ))
    return qtest


def parse_question_xml(xml: str) -> QuestionModel:
    """
    Parse a complete STACK question XML document into a QuestionModel.

    Raises ValueError with a specific message if the document isn't
    well-formed XML or has no `<question>` element — the same fail-loud
    contract every other parser in this pipeline uses (see
    agents/author_fields.py), so a caller can surface the message directly.

    The whole document is preserved: the four flat fields, inputs, PRTs and
    qtests are modelled structurally, and every other question-level element
    is carried verbatim in `.options` (see module docstring). `.raw_xml` holds
    the exact source text for the splice writer.
    """
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as e:
        raise ValueError(f"Not well-formed XML: {e}")

    # The <question> element is either the root itself or (the usual Moodle
    # shape) the single <question type="stack"> under a <quiz> wrapper.
    if root.tag == "question":
        question = root
    else:
        question = root.find("question")
    if question is None:
        raise ValueError("No <question> element found — this isn't a STACK question document.")

    model = QuestionModel(raw_xml=xml)

    name_el = question.find("name")
    if name_el is not None:
        model.title = _flat_text(name_el)
    model.question_text = _named_content(question.find("questiontext"))
    model.question_variables = _named_content(question.find("questionvariables"))
    model.general_feedback = _named_content(question.find("generalfeedback"))
    model.question_note = _named_content(question.find("questionnote"))

    for child in question:
        if child.tag == "input":
            model.inputs.append(_parse_input(child))
        elif child.tag == "prt":
            model.prts.append(_parse_prt(child))
        elif child.tag == "qtest":
            model.qtests.append(_parse_qtest(child))
        elif child.tag not in _STRUCTURAL_QUESTION_CHILDREN:
            model.options.append(QuestionOption(tag=child.tag, content=_flat_text(child)))

    return model


def question_identity(xml: str) -> tuple:
    """
    The question's Moodle idnumber and its tags, as (idnumber, [tags]) —
    ("", []) for whichever is absent. Shown small above the preview
    (Michele, 2026-09-25) because both matter on import — the idnumber is
    what a re-import collides on, the tags are how a question is found in
    a Moodle bank — yet neither is visible in the rendered question itself.
    Also beside each path in a front end's question list (agents/app_service.py).

    Read only from the question's own direct children, so a <tags> or
    <idnumber> nested anywhere else can't be mistaken for it. XML that
    doesn't parse (a half-written draft) just shows nothing here — the
    preview below already reports the real problem.
    """
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return "", []
    question = root if root.tag == "question" else root.find("question")
    if question is None:
        return "", []
    idnumber_el = question.find("idnumber")
    idnumber = "".join(idnumber_el.itertext()).strip() if idnumber_el is not None else ""
    tags = []
    for tag_el in question.findall("tags/tag"):
        text = "".join(tag_el.itertext()).strip()
        if text:
            tags.append(text)
    return idnumber, tags
