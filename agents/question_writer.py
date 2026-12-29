"""
Step 3a of the XML<->fields interface: the WRITE side for flat fields —
apply an edit to one field's clean content and splice it back into the raw
XML, re-escaping deterministically, without disturbing a single other byte.

WHY SPLICE, NOT RE-SERIALISE (Decision 1B, 2026-07-26):
The question's raw XML is the single source of truth. To change one field we
locate just that field's content span in the raw text and replace it — every
other byte (idnumber, options, other fields, PRTs, whitespace, CDATA choices)
stays exactly as it was. Re-serialising a parsed tree instead would reformat
the whole document (Python's XML writer doesn't preserve CDATA or whitespace),
quietly breaking the "nothing I didn't touch changed" guarantee. And because a
field is only spliced when it's actually being changed, a no-op (no edits) is
the identity function on the source text.

RE-ESCAPING IS DETERMINISTIC AND OURS (invariant #4):
Agents hand us CLEAN content (no XML syntax); this module CDATA-wraps it when —
and only when — it contains a literal <, >, or &, reusing the exact same
content-sniffing rule the assembler applies (agents/question_assembler.py's
_cdata_wrap_if_needed). So the CDATA/escaping bug class the assembler was built
to kill stays dead: nothing here is ever hand-written XML.

SCOPE (this module, 3a): the four question-level flat fields (questiontext,
questionvariables, generalfeedback, questionnote) and an input's own scalar
fields/options. The PRT write-back (which must preserve PRT "plumbing" the lean
spec doesn't carry — see agents/question_views.py) is the separate, forkier
step 3b.

STRUCTURAL EDITS — INSERT AND REMOVE, NOT ONLY REPLACE (step 3c, 2026-07-28):
Everything above changes a value that is ALREADY in the document. Authoring's
most common operation isn't that: it's ADDING an input or a PRT (or dropping
one). Until this step those cases fell back to regenerating the whole document
from the lean fields (agents/question_fields_bridge.py's
_regenerate_preserving_options), whose own comment admitted "PRT plumbing may
reset — accepted": adding a second input could silently wipe the score modes,
quiet flags and testoptions of a PRT nobody asked to touch. The second half of
this module closes that gap — see "Structural edits" below — so a structural
change becomes a surgical graft into the original text, with the same
"everything I didn't touch is byte-for-byte identical" guarantee as an in-place
edit. The regenerate fallback stays, but only for shapes these grafts genuinely
refuse to guess at.
"""

import re
from xml.etree import ElementTree

from agents.author_fields import InputSpec
from agents.prt_qtest_format import expand_prt_qtest_spec, parse_prt_spec
from agents.question_assembler import (
    _cdata_wrap_if_needed,
    _input_block,
    _normalize_option_key,
    _normalize_option_value,
    _text_field,
    ensure_cdata_wrapped,
)
from agents.question_model import _parse_prt
from agents.question_views import render_prt_spec_body

# Public field names (matching QuestionModel's attributes) -> their XML tag.
_FLAT_FIELD_TAGS = {
    "question_text": "questiontext",
    "question_variables": "questionvariables",
    "general_feedback": "generalfeedback",
    "question_note": "questionnote",
}

# The `format` attribute each flat field carries when we have to CREATE its
# element from scratch (see insert_flat_field). Deliberately the exact same
# values agents/question_assembler.py's assemble_xml() uses, so a field
# inserted into an existing question is indistinguishable from the same field
# written by the assembler into a brand-new one.
_FLAT_FIELD_FORMATS = {
    "question_text": "html",
    "question_variables": "",
    "general_feedback": "html",
    "question_note": "moodle_auto_format",
}


def _splice(xml: str, start: int, end: int, replacement: str) -> str:
    """Replace the half-open [start, end) span of `xml` with `replacement`, leaving all other bytes untouched."""
    return xml[:start] + replacement + xml[end:]


# A picture put in the text through Moodle travels beside it: <text>...</text><file name="graph.png" ...>...</file>.
# Until 2026-12-29 no writer knew, so one word changed in such a text sent the whole question to the last resort
# (question_fields_bridge), which wrote it again without its pictures: 119 of the 2,599 questions of STACK's library.
_FILES = r"(?:<file\b[^>]*?(?:/>|>.*?</file>)\s*)*"


def _rich_text_match(xml: str, tag: str):
    """
    Locate the one rich-text element `<tag ...><text>INNER</text></tag>` and
    return its regex match (group 0 = the whole element, group 1 = INNER), or
    None if the element isn't present. Raises ValueError if it appears more
    than once (a top-level flat field must be unique, so an ambiguous match
    means the document isn't the shape we think it is — fail loud rather than
    edit the wrong one).
    """
    pattern = re.compile(rf"<{tag}\b[^>]*>\s*<text>(.*?)</text>\s*{_FILES}</{tag}>", re.DOTALL)
    matches = list(pattern.finditer(xml))
    if not matches:
        return None
    if len(matches) > 1:
        raise ValueError(f"Expected exactly one <{tag}> element, found {len(matches)} — refusing to guess which to edit.")
    return matches[0]


def _open_empty_text(xml: str, tag: str) -> str:
    """
    `xml` with its one empty `<tag/>`, `<tag></tag>` or `<tag><text/></tag>` spelled `<tag><text></text></tag>`,
    ready to be filled. STACK's own files use all three; before 2026-12-29 none was recognised, and writing a
    question note added a second <questionnote> beside the empty one (384 questions of STACK's library).
    """
    xml = re.sub(rf"(<{tag}(?:\s[^>]*?)?)\s*/>", lambda m: f"{m.group(1)}>\n<text></text>\n</{tag}>", xml)
    xml = re.sub(rf"(<{tag}(?:\s[^>]*)?>)\s*</{tag}>", lambda m: f"{m.group(1)}\n<text></text>\n</{tag}>", xml)
    return re.sub(rf"(<{tag}(?:\s[^>]*)?>\s*)<text\s*/>", r"\g<1><text></text>", xml)


def _rich_text_inner_span(xml: str, tag: str):
    """The (start, end) offsets of a rich-text element's CONTENT — what a value-only edit replaces. None if absent."""
    match = _rich_text_match(xml, tag)
    return None if match is None else match.span(1)


def set_flat_field(xml: str, field: str, new_content: str) -> str:
    """
    Return `xml` with the flat field `field` (one of _FLAT_FIELD_TAGS) set to
    `new_content` — de-escaped content in, correctly re-escaped content
    spliced back. Everything else is byte-for-byte unchanged.

    Raises ValueError if `field` isn't a known flat field, or if the element
    isn't present in the document (adding a previously-absent optional field —
    e.g. a generalfeedback where there was none — is an insert, not a splice,
    and is intentionally out of scope here so a typo'd field name fails loudly
    instead of silently doing nothing).
    """
    if field not in _FLAT_FIELD_TAGS:
        raise ValueError(f"Unknown flat field '{field}'. Known: {', '.join(sorted(_FLAT_FIELD_TAGS))}.")
    tag = _FLAT_FIELD_TAGS[field]
    span = _rich_text_inner_span(xml, tag)
    if span is None:
        xml = _open_empty_text(xml, tag)
        span = _rich_text_inner_span(xml, tag)
    if span is None:
        raise ValueError(f"This question has no <{tag}> element to edit.")
    return _splice(xml, span[0], span[1], _cdata_wrap_if_needed(new_content))


def _input_block_span(xml: str, input_name: str):
    """
    Locate the `<input>...</input>` block whose `<name>` is `input_name` and
    return its (start, end) offsets. Raises ValueError if there isn't exactly
    one such input (a duplicate name is malformed; a missing one is a typo) —
    same fail-loud contract as the flat-field locator.
    """
    matches = [
        m for m in re.finditer(r"<input\b[^>]*>.*?</input>", xml, re.DOTALL)
        if re.search(rf"<name>\s*{re.escape(input_name)}\s*</name>", m.group(0))
    ]
    if not matches:
        raise ValueError(f"No input named '{input_name}' in this question.")
    if len(matches) > 1:
        raise ValueError(f"More than one input named '{input_name}' — the document is malformed.")
    return matches[0].span()


def set_input_field(xml: str, input_name: str, tag: str, new_value: str) -> str:
    """
    Return `xml` with the `<tag>` element inside input `input_name` set to
    `new_value` (e.g. tag="tans", or an option tag like "forbidfloat"). The
    value is CDATA-wrapped only if it contains XML-special characters — a
    Maxima `<tans>` can (e.g. a comparison), a plain option value won't.

    Only splices an element that already exists on that input; raises
    ValueError otherwise (adding a brand-new option element is an insert, out
    of scope for the splice writer — see set_flat_field's own note).
    """
    block_start, block_end = _input_block_span(xml, input_name)
    block = xml[block_start:block_end]
    pattern = re.compile(rf"(<{tag}\b[^>]*>)(.*?)(</{tag}>)", re.DOTALL)
    matches = list(pattern.finditer(block))
    if not matches:
        raise ValueError(f"Input '{input_name}' has no <{tag}> element to edit.")
    if len(matches) > 1:
        raise ValueError(f"Input '{input_name}' has more than one <{tag}> element — refusing to guess.")
    inner = matches[0].span(2)
    new_block = _splice(block, inner[0], inner[1], _cdata_wrap_if_needed(new_value))
    return _splice(xml, block_start, block_end, new_block)


# --- PRT write-back (step 3b) --------------------------------------------
#
# An agent edits a PRT's LEAN spec (agents/question_views.py) — judgment only,
# no plumbing (score mode, quiet, testoptions, custom answer notes). To push
# that edit into the XML without losing the plumbing, we splice ONLY the
# judgment elements that actually changed into the original <prt> block; every
# plumbing element and every untouched byte stays exactly as it was (Michele's
# option (i), 2026-07-26). A change the pure splice can't express — the node
# COUNT changing, or a judgment element appearing/disappearing (an insert or
# delete rather than a value change) — falls back to regenerating the whole PRT
# from the new spec. That fallback resets plumbing to STACK defaults, which is
# acceptable precisely because it only triggers when the agent has
# structurally rebuilt the PRT (a new question has no plumbing to lose anyway).


# Scalar judgment fields: PrtNodeSpec attribute -> the node's XML tag.
_NODE_SCALAR_SPLICE = [
    ("test", "answertest"),
    ("sans", "sans"),
    ("tans", "tans"),
    ("truenext", "truenextnode"),
    ("falsenext", "falsenextnode"),
    ("truescore", "truescore"),
    ("falsescore", "falsescore"),
    ("truepenalty", "truepenalty"),
    ("falsepenalty", "falsepenalty"),
]
_NODE_FEEDBACK_SPLICE = [("truefeedback", "truefeedback"), ("falsefeedback", "falsefeedback")]


def _prt_block_span(xml: str, prt_name: str):
    """Locate the `<prt>...</prt>` block whose PRT-level <name> is prt_name; raise ValueError if there's no such PRT."""
    for m in re.finditer(r"<prt\b[^>]*>.*?</prt>", xml, re.DOTALL):
        first_name = re.search(r"<name>\s*(.*?)\s*</name>", m.group(0), re.DOTALL)
        if first_name is not None and first_name.group(1) == prt_name:
            return m.start(), m.end()
    raise ValueError(f"No PRT named '{prt_name}' in this question.")


def _node_spans(block: str):
    """The (start, end) span of each `<node>...</node>` in a PRT block, in order (nodes don't nest)."""
    return [m.span() for m in re.finditer(r"<node\b[^>]*>.*?</node>", block, re.DOTALL)]


def _scalar_inner_span(segment: str, tag: str):
    """(start, end) of the inner of `<tag>...</tag>` in `segment`, or None if absent."""
    m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", segment, re.DOTALL)
    return m.span(1) if m is not None else None


def _feedback_inner_span(segment: str, tag: str):
    """(start, end) of the inner of `<tag ...><text>...</text></tag>` in `segment`, or None if absent."""
    m = re.search(rf"<{tag}\b[^>]*>\s*<text>(.*?)</text>\s*{_FILES}</{tag}>", segment, re.DOTALL)
    return m.span(1) if m is not None else None


def _value_edit(old, new):
    """
    Classify a field change: returns "same", "change" (both present, differ —
    splice-able), or "structural" (one side absent — an insert/delete the pure
    splice can't do). Normalises None to "".
    """
    o = "" if old is None else str(old)
    n = "" if new is None else str(new)
    if o == n:
        return "same"
    if o and n:
        return "change"
    return "structural"


def _node_field_edits(segment: str, old_node, new_node):
    """
    The (start, end, replacement) splices needed inside one node segment to
    turn `old_node`'s judgment into `new_node`'s, in segment-local coordinates.
    Returns None if any change is structural (an element to insert or delete)
    or an expected element can't be located — the signal to fall back.
    """
    edits = []
    for attr, tag in _NODE_SCALAR_SPLICE:
        kind = _value_edit(getattr(old_node, attr), getattr(new_node, attr))
        if kind == "same":
            continue
        if kind == "structural":
            return None
        span = _scalar_inner_span(segment, tag)
        if span is None:
            return None
        edits.append((span[0], span[1], _cdata_wrap_if_needed(str(getattr(new_node, attr)))))
    for attr, tag in _NODE_FEEDBACK_SPLICE:
        kind = _value_edit(getattr(old_node, attr).strip(), getattr(new_node, attr).strip())
        if kind == "same":
            continue
        # First feedback on a branch, or the last taken away: the element is there, empty or not (2026-12-29;
        # before, the whole tree was written again for it).
        span = _feedback_inner_span(segment, tag)
        if span is None:
            return None
        edits.append((span[0], span[1], _cdata_wrap_if_needed(getattr(new_node, attr).strip())))
    return edits


def _settings(spec) -> tuple:
    """A PrtSpec's Moodle settings (not its judgment), for spotting a change to one."""
    return (
        spec.value, spec.autosimplify, spec.feedbackstyle,
        [(n.description, n.testoptions, n.quiet, n.truescoremode, n.falsescoremode, n.trueanswernote, n.falseanswernote)
         for n in spec.nodes],
    )


def _splice_prt_judgment(block: str, old_spec, new_spec):
    """
    Splice the changed judgment fields of `new_spec` into the PRT `block`,
    preserving plumbing and untouched bytes. Returns the new block, or None if
    the change isn't splice-able (node count changed, or a field appeared/
    disappeared) — the caller then falls back to regenerating the PRT.
    """
    if len(old_spec.nodes) != len(new_spec.nodes):
        return None
    for _, tag in _NODE_FEEDBACK_SPLICE:
        block = _open_empty_text(block, tag)
    # A change to one of Moodle's settings (see agents/prt_qtest_format.py's
    # MOODLE SETTINGS) is not spliced: the rebuild carries every setting now,
    # so it is lossless, and it keeps this splicer to the judgment fields.
    if _settings(old_spec) != _settings(new_spec):
        return None
    node_spans = _node_spans(block)
    if len(node_spans) != len(new_spec.nodes):
        return None  # the block and the spec disagree on node count — don't guess

    edits = []  # (start, end, replacement) in block coordinates

    if old_spec.feedbackvariables.strip() != new_spec.feedbackvariables.strip():
        if not (old_spec.feedbackvariables.strip() and new_spec.feedbackvariables.strip()):
            return None  # adding/removing the whole feedbackvariables block is structural
        span = _feedback_inner_span(block, "feedbackvariables")
        if span is None:
            return None
        edits.append((span[0], span[1], _cdata_wrap_if_needed(new_spec.feedbackvariables.strip())))

    for (nstart, nend), old_node, new_node in zip(node_spans, old_spec.nodes, new_spec.nodes):
        node_edits = _node_field_edits(block[nstart:nend], old_node, new_node)
        if node_edits is None:
            return None
        for s, e, rep in node_edits:
            edits.append((nstart + s, nstart + e, rep))

    # Apply right-to-left so earlier splices don't shift later offsets.
    for s, e, rep in sorted(edits, key=lambda t: t[0], reverse=True):
        block = _splice(block, s, e, rep)
    return block


def set_prt_from_spec(xml: str, prt_name: str, new_spec_body: str) -> str:
    """
    Return `xml` with PRT `prt_name` updated to the judgment in
    `new_spec_body` (the body of a lean spec — everything after the
    `PRT <name>:` header, as agents/question_views.py renders it).

    Splices only the judgment elements that changed, leaving every other byte
    alone. Falls back to regenerating the whole PRT from the new spec when the
    change is structural (a node added/removed, a field appearing) or touches
    one of Moodle's settings — lossless since 2026-09-29, because the spec
    now carries those settings too (see agents/prt_qtest_format.py's MOODLE
    SETTINGS); before that, the regenerate reset them. Raises ValueError if the PRT isn't
    present, or if `new_spec_body` isn't a parseable spec (same fail-loud
    contract as the rest of the pipeline, so the message can become retry
    feedback).
    """
    start, end = _prt_block_span(xml, prt_name)
    block = xml[start:end]

    new_spec = parse_prt_spec(prt_name, new_spec_body)  # raises ValueError on a malformed edit

    spliced = None
    original_prt = None
    try:
        original_prt = _parse_prt(ElementTree.fromstring(ensure_cdata_wrapped(block)))
        old_spec = parse_prt_spec(prt_name, render_prt_spec_body(original_prt))
        spliced = _splice_prt_judgment(block, old_spec, new_spec)
    except (ValueError, ElementTree.ParseError):
        spliced = None  # can't read the original cleanly -> regenerate below

    if spliced is not None:
        return _splice(xml, start, end, spliced)

    # The rebuild below writes only what the spec carries — which since
    # 2026-09-29 is every PRT/node setting STACK has. An element nobody
    # models (a future STACK field, kept in the model's `other`) would be
    # dropped, so refuse rather than lose it silently.
    if original_prt is not None:
        unknown = [o.tag for o in original_prt.other] + [o.tag for n in original_prt.nodes for o in n.other]
        if unknown:
            raise ValueError(
                f"PRT {prt_name} holds element(s) this editor doesn't know ({', '.join(sorted(set(unknown)))}); "
                f"this change would rebuild the PRT and lose them, so it isn't made. Make it in Moodle instead."
            )

    # Fallback: rebuild the whole PRT from the new spec, settings included.
    # What the tree already had wrong (a test without its options, no way to full marks: 9 questions of STACK's
    # library) never blocks a change to something else in it: only a fault this edit brings is refused.
    was_wrong = original_prt is not None and _build_rule_broken(prt_name, render_prt_spec_body(original_prt))
    prt_xml, _ = expand_prt_qtest_spec(f"PRT {prt_name}:\n{new_spec_body}", "", check_build_rules=not was_wrong)
    return _splice(xml, start, end, _with_feedback_files(ensure_cdata_wrapped(prt_xml), block))


def _build_rule_broken(prt_name: str, spec_body: str) -> bool:
    try:
        expand_prt_qtest_spec(f"PRT {prt_name}:\n{spec_body}", "")
    except ValueError:
        return True
    return False


def _with_feedback_files(new_block: str, old_block: str) -> str:
    """The rebuilt PRT with the pictures of the old one's feedback, on the nodes still there: the spec has no place for them."""
    def name_of(node: str) -> str:
        found = re.search(r"<name>\s*(.*?)\s*</name>", node, re.DOTALL)
        return found.group(1) if found else ""
    old_nodes = {name_of(old_block[s:e]): old_block[s:e] for s, e in _node_spans(old_block)}
    for start, end in reversed(_node_spans(new_block)):
        node, before = new_block[start:end], old_nodes.get(name_of(new_block[start:end]), "")
        for _, tag in _NODE_FEEDBACK_SPLICE:
            element = re.search(rf"<{tag}\b[^>]*>\s*<text>.*?</text>\s*({_FILES})</{tag}>", before, re.DOTALL)
            if element and element.group(1).strip():
                node = node.replace(f"</{tag}>", element.group(1).rstrip() + f"\n</{tag}>", 1)
        new_block = _splice(new_block, start, end, node)
    return new_block


# --- Structural edits: insert and remove, not only replace (step 3c) ------
#
# WHERE A NEW ELEMENT GOES — one explicit rule, written down rather than left
# implicit (2026-07-28). The order of <question>'s children matters twice: for
# a human reading the file, and because Moodle's own exporter has a habitual
# order that a diff against a re-exported question should not fight. But the
# order is NOT fixed across real questions either — every question in this
# project carries extra children (idnumber, defaultgrade, repeated
# deployedseed, tags, hints) at positions this layer never models. So the rule
# is RELATIVE to whatever siblings the document actually has, never absolute:
#
#   A new direct child of <question> is placed immediately AFTER the last
#   existing child whose tag sits at the same position or earlier in
#   _QUESTION_CHILD_ORDER below. If there is no such child, it goes
#   immediately BEFORE the first existing child that sits later in that order.
#   If the document has neither, it goes just before </question>.
#
# Read out loud on the two cases that matter: a new <input> lands right after
# the last existing <input> (and before the PRTs); a new <prt> lands right
# after the last existing <prt> (and before the deployedseeds/qtests, which
# this rule leaves exactly where they were). Unranked children — idnumber,
# defaultgrade, deployedseed, anything a future STACK adds — are ignored by
# the scan entirely, so they never move and never push a new element around.
#
# _QUESTION_CHILD_ORDER is Moodle's own export order for the children this
# layer models, confirmed against every example question in reference/examples
# (questiontext, then generalfeedback, then questionvariables, then
# questionnote) — deliberately NOT assemble_xml()'s slightly different order,
# because these grafts land in REAL, previously-exported documents and should
# read like the rest of them.
_QUESTION_CHILD_ORDER = [
    "questiontext", "generalfeedback", "questionvariables", "questionnote",
    "input", "prt", "qtest",
]
# `name` is deliberately absent: it is never inserted (every question has one),
# and unlike the tags above it also occurs NESTED inside <input>/<prt>/<node>/
# <qtest>, so a flat text scan for it would find the wrong element.


def _element_spans(xml: str, tag: str) -> list:
    """
    The (start, end) span of every `<tag>...</tag>` element in `xml`, in
    document order. Safe for the tags in _QUESTION_CHILD_ORDER because none of
    them nests inside another (same flat-text assumption _input_block_span()
    and _prt_block_span() above already rely on).
    """
    return [m.span() for m in re.finditer(rf"<{tag}\b[^>]*>.*?</{tag}>", xml, re.DOTALL)]


def _indent_at(xml: str, offset: int) -> str:
    """The leading whitespace of the line `offset` falls on — so an inserted element lines up with its siblings."""
    line_start = xml.rfind("\n", 0, offset) + 1
    return re.match(r"[ \t]*", xml[line_start:]).group(0)


def _lines_with_layout_flag(block: str):
    """
    Yield (line, is_layout) for each line of `block`.

    A line is LAYOUT when re-indenting it changes only the file's shape — and it
    is NOT layout when it continues the content inside a `<text>` element, since
    whitespace in there is the question's own text (a paragraph, a line of Maxima,
    the inside of a `<pre>`), not indentation. Getting this distinction wrong
    would mean an insert quietly rewrote content nobody asked to change, which
    is the exact failure this whole layer exists to prevent — so it's tracked
    explicitly rather than assumed away.
    """
    depth = 0
    for line in block.splitlines():
        yield line, depth == 0
        depth += line.count("<text>") - line.count("</text>")


def _reindent(block: str, indent: str) -> str:
    """Prefix every layout line of `block` with `indent`, leaving its inner indentation and its `<text>` content alone."""
    return "\n".join(
        indent + line if is_layout and line.strip() else line
        for line, is_layout in _lines_with_layout_flag(block)
    )


def _indent_inner(block: str) -> str:
    """
    Add one indent step to every layout line of `block` EXCEPT its first and
    last — so a block built as flat lines (`<input>` / `<name>` / ... /
    `</input>`, or `<generalfeedback>` / `<text>...` / `</generalfeedback>`)
    reads like the nested blocks around it in a real exported question.

    The step used to be a parameter; removed 2026-08-10, since neither caller
    ever set it and STACK's exported XML uses one width throughout.
    """
    step = "  "
    lines = list(_lines_with_layout_flag(block))
    if len(lines) < 3:
        return block
    middle = [step + line if is_layout and line.strip() else line for line, is_layout in lines[1:-1]]
    return "\n".join([lines[0][0], *middle, lines[-1][0]])


def _insert_question_child(xml: str, tag: str, element_xml: str) -> str:
    """
    Graft `element_xml` into `xml` as a new direct child of <question>, at the
    position the placement rule above dictates, indented to match its
    siblings. Every other byte of the document is untouched.

    Raises ValueError if `tag` isn't one this layer places (a caller bug), or
    if the document has no `</question>` to fall back to.
    """
    if tag not in _QUESTION_CHILD_ORDER:
        raise ValueError(f"Don't know where to place a <{tag}> element. Known: {', '.join(_QUESTION_CHILD_ORDER)}.")
    rank = _QUESTION_CHILD_ORDER.index(tag)

    after_end = None      # end offset of the LAST same-or-earlier-ranked sibling
    before_start = None   # start offset of the FIRST later-ranked sibling
    for other_rank, other_tag in enumerate(_QUESTION_CHILD_ORDER):
        for start, end in _element_spans(xml, other_tag):
            if other_rank <= rank:
                after_end = end if after_end is None else max(after_end, end)
            else:
                before_start = start if before_start is None else min(before_start, start)

    if after_end is not None:
        indent = _indent_at(xml, after_end)
        return xml[:after_end] + "\n" + _reindent(element_xml, indent) + xml[after_end:]

    anchor = before_start
    if anchor is None:
        anchor = xml.rfind("</question>")
        if anchor == -1:
            raise ValueError("No </question> in this document — nowhere to place a new element.")
    indent = _indent_at(xml, anchor)
    line_start = xml.rfind("\n", 0, anchor) + 1
    return xml[:line_start] + _reindent(element_xml, indent) + "\n" + xml[line_start:]


def set_question_penalty(xml: str, value: str) -> str:
    """
    Set the question's own `<penalty>`, adding the element (after
    `<defaultgrade>`, where Moodle exports it) when the question has none.
    """
    match = re.search(r"(<penalty>)(.*?)(</penalty>)", xml, re.DOTALL)
    if match:
        return _splice(xml, match.start(2), match.end(2), value)
    anchor = re.search(r"</defaultgrade>", xml)
    at = anchor.end() if anchor else xml.rfind("</question>")
    if at == -1:
        raise ValueError("No </question> in this document — nowhere to place <penalty>.")
    indent = _indent_at(xml, at) if anchor else "  "
    element = f"\n{indent}<penalty>{value}</penalty>" if anchor else f"{indent}<penalty>{value}</penalty>\n"
    return xml[:at] + element + xml[at:]


def _remove_span(xml: str, start: int, end: int) -> str:
    """
    Cut the element occupying [start, end) out of `xml`, together with the
    whitespace that existed only to lay it out — its own indentation, and the
    newline that ended its line — so removing an element leaves no blank line
    behind. Whitespace that isn't purely layout (something else on the same
    line) is left alone.
    """
    line_start = xml.rfind("\n", 0, start) + 1
    if not xml[line_start:start].strip():
        start = line_start
    newline = xml.find("\n", end)
    if newline != -1 and not xml[end:newline].strip():
        end = newline + 1
    return xml[:start] + xml[end:]


# --- Flat fields: create one that wasn't there, drop one that was ---------


def insert_flat_field(xml: str, field: str, new_content: str) -> str:
    """
    Return `xml` with a NEW `<questiontext>`/`<generalfeedback>`/... element
    holding `new_content`, placed per the rule above (e.g. a general feedback
    that didn't exist lands right after the question text). The element is
    built by the same code the assembler uses, so its `format` attribute and
    CDATA-wrapping match what a from-scratch question would have.

    Raises ValueError if `field` isn't a known flat field, or if the element is
    already present — that's a value change, not an insert, so use
    set_flat_field() (fail loud rather than end up with two of them).
    """
    if field not in _FLAT_FIELD_TAGS:
        raise ValueError(f"Unknown flat field '{field}'. Known: {', '.join(sorted(_FLAT_FIELD_TAGS))}.")
    tag = _FLAT_FIELD_TAGS[field]
    if _rich_text_match(xml, tag) is not None:
        raise ValueError(f"This question already has a <{tag}> element — use set_flat_field() to change it.")
    element = _indent_inner(_text_field(tag, new_content, _FLAT_FIELD_FORMATS[field]))
    return _insert_question_child(xml, tag, element)


def remove_flat_field(xml: str, field: str) -> str:
    """
    Return `xml` with the flat field `field`'s whole element deleted (the case
    where an agent empties an optional field — a general feedback or question
    note it no longer wants — rather than changing its text).

    Raises ValueError if `field` isn't a known flat field, or if the element
    isn't present (nothing to remove is a caller bug, not a silent no-op).
    """
    if field not in _FLAT_FIELD_TAGS:
        raise ValueError(f"Unknown flat field '{field}'. Known: {', '.join(sorted(_FLAT_FIELD_TAGS))}.")
    tag = _FLAT_FIELD_TAGS[field]
    match = _rich_text_match(xml, tag)
    if match is None:
        raise ValueError(f"This question has no <{tag}> element to remove.")
    return _remove_span(xml, match.start(), match.end())


# --- Inputs: add one, drop one, add/drop a single option -----------------


def insert_input(xml: str, input_spec: InputSpec) -> str:
    """
    Return `xml` with a new `<input>` block for `input_spec`, placed right
    after the last existing input (see the placement rule above).

    The block itself is built by agents/question_assembler.py's own
    `_input_block()` — the same code path a brand-new question goes through —
    so everything that function makes structurally impossible stays impossible
    here too: an option key spelled the way a model guesses rather than the way
    STACK spells it, a boolean option written as "yes" instead of "1", and the
    `forbidfloat` default a float-comparing answer test needs.

    Raises ValueError if an input with that name already exists.
    """
    try:
        _input_block_span(xml, input_spec.name)
    except ValueError:
        pass  # not present — which is exactly what an insert needs
    else:
        raise ValueError(f"This question already has an input named '{input_spec.name}'.")
    # ensure_cdata_wrapped() is the same safety net assemble_xml() applies over
    # the whole document at the end — a `<tans>` holding a Maxima comparison
    # needs it, and this graft has no whole-document pass to fall back on.
    block = _indent_inner(ensure_cdata_wrapped(_input_block(input_spec)))
    return _insert_question_child(xml, "input", block)


def remove_input(xml: str, input_name: str) -> str:
    """
    Return `xml` with input `input_name`'s whole `<input>` block deleted.
    Raises ValueError if there isn't exactly one such input (same fail-loud
    contract as set_input_field).

    NOTE, on purpose: this removes ONLY the input element. The `[[input:...]]`
    placeholder in the question text, and any PRT that grades it, are separate
    fields with their own edits — this writer never infers one edit from
    another.
    """
    start, end = _input_block_span(xml, input_name)
    return _remove_span(xml, start, end)


def insert_input_option(xml: str, input_name: str, tag: str, new_value: str) -> str:
    """
    Return `xml` with a new option element `<tag>new_value</tag>` added to
    input `input_name`, as its LAST child — so `name`/`type`/`tans` keep their
    place at the top of the block and the options read in the order they were
    added.

    The key and value go through the assembler's own normalisation
    (_normalize_option_key/_normalize_option_value), because this is the code
    path that REPLACES going through the assembler: without it, an agent adding
    "FORBIDFLOAT: yes" to an existing input would produce
    `<forbidfloat>yes</forbidfloat>`, which the real STACK API rejects outright
    — the exact bug that normalisation was written for.

    The tag is also LOWER-CASED first: STACK's option tags are all lowercase and
    XML tag names are case-sensitive, so `<BOXSIZE>` would be an element STACK
    doesn't recognise and silently ignores — the same class of invisible failure
    as the misspelled `allowedwords` key that `_normalize_option_key` exists for.

    Raises ValueError if the input doesn't exist or already has that element.
    """
    real_key = _normalize_option_key(tag.lower())
    block_start, block_end = _input_block_span(xml, input_name)
    block = xml[block_start:block_end]
    if re.search(rf"<{real_key}\b", block):
        raise ValueError(f"Input '{input_name}' already has a <{real_key}> element — use set_input_field() to change it.")

    element = f"<{real_key}>{_cdata_wrap_if_needed(_normalize_option_value(real_key, new_value))}</{real_key}>"
    close = block.rfind("</input>")
    line_start = block.rfind("\n", 0, close) + 1
    if not block[line_start:close].strip():
        # `</input>` sits on its own line: give the new option a line of its
        # own too, indented like the input's existing children.
        name_match = re.search(r"^([ \t]*)<name>", block, re.MULTILINE)
        indent = name_match.group(1) if name_match else _indent_at(block, close)
        new_block = block[:line_start] + f"{indent}{element}\n" + block[line_start:]
    else:
        new_block = block[:close] + element + block[close:]  # a one-line <input> block
    return _splice(xml, block_start, block_end, new_block)


def remove_input_option(xml: str, input_name: str, tag: str) -> str:
    """
    Return `xml` with option element `<tag>` deleted from input `input_name` —
    the case where an agent drops an option it no longer wants. Raises
    ValueError if the input or the element isn't there. `tag` is lower-cased and
    alias-corrected the same way insert_input_option() does it, so the two are
    exact inverses.
    """
    real_key = _normalize_option_key(tag.lower())
    block_start, block_end = _input_block_span(xml, input_name)
    block = xml[block_start:block_end]
    match = re.search(rf"<{real_key}\b[^>]*>.*?</{real_key}>", block, re.DOTALL)
    if match is None:
        raise ValueError(f"Input '{input_name}' has no <{real_key}> element to remove.")
    return _splice(xml, block_start, block_end, _remove_span(block, match.start(), match.end()))


# --- PRTs: add one, drop one ---------------------------------------------


def insert_prt(xml: str, prt_name: str, new_spec_body: str) -> str:
    """
    Return `xml` with a new `<prt>` block built from the lean spec
    `new_spec_body` (everything after the `PRT <name>:` header), placed right
    after the last existing PRT.

    A brand-new PRT has no plumbing to preserve — nothing existed to lose — so
    unlike set_prt_from_spec() this simply builds the block from the spec. The
    point of doing it HERE rather than by regenerating the document is the
    other PRTs: theirs stays byte-for-byte untouched.

    Raises ValueError if a PRT with that name already exists, or if
    `new_spec_body` isn't a parseable spec.
    """
    try:
        _prt_block_span(xml, prt_name)
    except ValueError:
        pass  # not present — which is exactly what an insert needs
    else:
        raise ValueError(f"This question already has a PRT named '{prt_name}'.")
    prt_xml, _ = expand_prt_qtest_spec(f"PRT {prt_name}:\n{new_spec_body}", "")
    return _insert_question_child(xml, "prt", ensure_cdata_wrapped(prt_xml))


def remove_prt(xml: str, prt_name: str) -> str:
    """
    Return `xml` with PRT `prt_name`'s whole `<prt>` block deleted. Raises
    ValueError if there's no such PRT. Like remove_input(), this touches only
    the element itself — the `[[feedback:...]]` placeholder in the question
    text is a separate field with its own edit.
    """
    start, end = _prt_block_span(xml, prt_name)
    return _remove_span(xml, start, end)


# --- Qtests: replace the whole run of cases ------------------------------


def _leaf(block: str, tag: str) -> str:
    """The raw text inside a test's `<tag>`, "" when it is missing or empty."""
    span = _scalar_inner_span(block, tag)
    return block[span[0]:span[1]].strip() if span else ""


def _set_leaf(block: str, tag: str, raw: str) -> str:
    """`block` with `raw` inside its `<tag>`, which is opened, or added at the end, when it has none."""
    block = re.sub(rf"<{tag}\s*/>", f"<{tag}></{tag}>", block, count=1)
    span = _scalar_inner_span(block, tag)
    if span:
        return _splice(block, span[0], span[1], raw)
    close = block.rindex("</")
    return f"{block[:close].rstrip()}\n    <{tag}>{raw}</{tag}>\n  {block[close:]}"


_CASE_PARTS = {"testinput": ("value",), "expected": ("expectedscore", "expectedpenalty", "expectedanswernote")}


def _case_part(case: str, tag: str, name: str):
    """The case's `<testinput>` or `<expected>` called `name`: (start, end), or None."""
    return next(((s, e) for s, e in _element_spans(case, tag) if _leaf(case[s:e], "name") == name), None)


def _kept_case(original: str, was: str, now: str) -> str:
    """The test as its file has it (`original`), with only what differs between `was` and `now` changed."""
    names = {tag: [_leaf(now[s:e], "name") for s, e in _element_spans(now, tag)] for tag in _CASE_PARTS}
    same_shape = all(names[tag] == [_leaf(case[s:e], "name") for s, e in _element_spans(case, tag)]
                     for tag in _CASE_PARTS for case in (was, original))
    result = original if same_shape else now   # an input or a tree more or fewer: the new shape, with the old parts
    for tag, leaves in _CASE_PARTS.items():
        for name in names[tag]:
            old, before, new = _case_part(original, tag, name), _case_part(was, tag, name), _case_part(now, tag, name)
            if not (old and before):
                continue
            part = original[old[0]:old[1]]
            for leaf in leaves:
                written = _leaf(now[new[0]:new[1]], leaf)
                if written != _leaf(was[before[0]:before[1]], leaf):
                    part = _set_leaf(part, leaf, written)
            at = _case_part(result, tag, name)
            result = _splice(result, at[0], at[1], part)
    if _leaf(was, "description") != _leaf(now, "description") and same_shape:
        if "<description" in result:
            result = _set_leaf(result, "description", _leaf(now, "description"))
        else:
            result = result.replace("</testcase>", f"</testcase>\n  <description>{_leaf(now, 'description')}</description>", 1)
    return _set_leaf(result, "testcase", _leaf(original, "testcase"))


def keep_untouched_qtests(xml: str, was_xml: str, now_xml: str) -> str:
    """
    The tests of `now_xml` (made from the edited spec), each written as the question's own file has it but for what the
    edit changed. `was_xml` is the same made from the spec before the edit, so a difference between the two is the
    edit's, never our way of writing a test. Before 2026-12-29 one word in one test's description wrote every test of
    the question again: `ev(ta1,simp)` became `CT:{#ev(ta1,simp)#}`, and an empty expected penalty a 0.1.
    """
    def cases(text: str) -> list:
        return [text[s:e] for s, e in _element_spans(text, "qtest")]

    def content(case: str) -> str:
        return re.sub(r"<testcase>.*?</testcase>", "", case, count=1, flags=re.DOTALL)

    originals, was, now = cases(xml), cases(was_xml), cases(now_xml)
    if len(originals) != len(was):
        return now_xml
    # Which old test each one comes from: the one it equals (another was removed above it), else the one in its place.
    origin = {}
    for i, case in enumerate(now):
        same = [j for j, old in enumerate(was) if j not in origin.values() and content(old) == content(case)]
        if same:
            origin[i] = i if i in same else same[0]
    for i in range(len(now)):
        if i not in origin and i < len(was) and i not in origin.values():
            origin[i] = i
    taken = {_leaf(originals[j], "testcase") for j in origin.values()}
    written = []
    for i, case in enumerate(now):
        if i in origin:
            written.append(_kept_case(originals[origin[i]], was[origin[i]], case))
            continue
        number = i + 1
        while str(number) in taken:
            number += 1
        taken.add(str(number))
        written.append(_set_leaf(case, "testcase", str(number)))
    return "\n".join(written)


def set_qtest_blocks(xml: str, qtest_xml: str) -> str:
    """
    Return `xml` with its `<qtest>` cases replaced by `qtest_xml` (already-built
    qtest XML — one or more `<qtest>...</qtest>` blocks). Qtests are pure
    judgment with no plumbing to preserve, so they're always replaced wholesale
    rather than spliced field by field.

    Three layouts, all handled here so no caller has to think about them:

    - No qtests yet: the new run is placed per the rule above (after the PRTs).
    - The usual case, one contiguous run: it is replaced in place, so every
      byte before and after it is untouched.
    - Scattered cases with something else in between (a deployedseed, a tag
      block): the new run takes the FIRST old case's place and the remaining
      old cases are removed. The intervening element keeps its own position in
      the document, which — since the cases around it collapse into one run at
      the first one's place — means it ends up AFTER the run. It is never
      rewritten or dropped, and that is the point: this layout used to be
      refused outright and sent to the regenerate fallback purely because we
      wouldn't guess what to do with that element.

    Raises ValueError only if the document has nowhere to put them.
    """
    spans = _element_spans(xml, "qtest")
    if not spans:
        return _insert_question_child(xml, "qtest", qtest_xml)

    # Delete the trailing old cases first (right to left, so the offsets of
    # the earlier ones — including the first — stay valid).
    for start, end in reversed(spans[1:]):
        xml = _remove_span(xml, start, end)

    first_start, first_end = spans[0]
    indent = _indent_at(xml, first_start)
    replacement = _reindent(qtest_xml, indent)[len(indent):]  # the indent is already in the text before first_start
    return _splice(xml, first_start, first_end, replacement)
