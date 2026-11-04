"""
Deterministic, no-LLM checks that Author's OWN response is actually a
usable fields block: no stray full-document XML tags where plain text
belongs, and nothing structurally missing from the question's grading.
Wired into agents/authoring_loop.py's retry loop the same way an
unparseable response or a failed STACK-API check already is — a violation
here is fed back to Author as retry feedback within the SAME bounded round
budget, and crucially, BEFORE spending a real STACK-API call on a response
already known to be incomplete.

WHAT THIS CHECKED BEFORE, AND WHY IT'S THE OPPOSITE NOW (2026-07-31):
From 2026-07-18 until today, the headline rule here was that ANY PRT/QTEST
content in Author's response was a scope violation — Author wrote content
fields only, and real grading logic belonged to the Reviewer. With the
Reviewer retired (see agents/author.py's YOUR SCOPE and PROJECT_LOG.md,
"Retired the Reviewer; the Author owns the whole question"), a missing
PRT/qtest is the failure and writing one is the job, so the check inverted:
every input must have its PRT, and a question must have at least one qtest
case. The stray-XML check is unchanged and still the original one.

WHY CODE, NOT ANOTHER LLM CALL: same "instant and free" philosophy as the
STACK-API content scan (agents/stack_api_client.py's _find_missing_cdata)
— these are structural facts about the response text, not judgment calls.
A missing PRT would eventually surface from the STACK API anyway (the
question text's `[[feedback:prt_ansN]]` tag would resolve to nothing), but
only after a real round-trip, and phrased as a rendering complaint rather
than as the thing Author actually forgot to do.
"""

import re

from agents.author_fields import AuthorFields
from agents.prt_qtest_format import parse_prt_spec
from agents.text_sections import iter_top_level_blocks

# A `[[feedback:NAME]]` tag in the question text — the one place a PRT is
# referred to by name outside the PRT sections themselves.
_FEEDBACK_TAG = re.compile(r"\[\[feedback:\s*([A-Za-z0-9_]+)\s*\]\]")

# Tags that only ever belong in a FULLY ASSEMBLED Moodle/STACK question XML
# document (see agents/question_assembler.py) — never in Author's fields
# text, which uses plain English section labels (QUESTIONTEXT:, etc.) and
# the compact PRT/QTEST spec (agents/prt_qtest_format.py), never XML.
# Deliberately a small, high-precision list of whole-document wrapper tags,
# not ordinary HTML/CASText markup (<p>, <img>, [[input:...]], ...) that
# legitimately belongs inside question_text/general_feedback.
_WHOLE_DOCUMENT_MARKERS = (
    "<?xml", "<quiz", "<question type=", "<questiontext>", "<generalfeedback>",
    "<questionvariables>", "<name><text>",
)

# Author's own plain-text sections — checked for stray XML. Deliberately
# excludes prt_spec/qtest_spec: those are the compact spec format, which
# legitimately contains HTML inside TRUEFEEDBACK/FALSEFEEDBACK.
_TEXT_FIELDS = ("question_text", "question_variables", "general_feedback", "question_note")

# Tags of a real <prt>/<qtest> XML element — the specific way an author
# that knows STACK's XML schema, but forgot it never writes XML here, goes
# wrong. Checked separately from _WHOLE_DOCUMENT_MARKERS because these hit
# the PRT/QTEST sections, which the whole-document scan skips.
_PRT_QTEST_XML_MARKERS = (
    "<prt>", "<qtest>", "<node>", "<answertest>", "<trueanswernote>",
    "<falseanswernote>", "<expectedanswernote>", "<expectedscore>", "<expectedpenalty>",
)


def find_stray_xml_markers(fields: AuthorFields) -> list:
    """
    Whole-question-document XML tags found anywhere they shouldn't be —
    Author's plain-text fields, or an input's own option values. Empty
    means clean. A hit here means Author wrote (part of) a real XML
    document instead of the fields format — the exact failure mode the
    2026-07-17 role reshape was built to make structurally impossible.
    """
    found = []
    for field_name in _TEXT_FIELDS:
        text = getattr(fields, field_name)
        for marker in _WHOLE_DOCUMENT_MARKERS:
            if marker in text:
                found.append(
                    f"'{marker}' found in {field_name.upper()} — that belongs in a full XML "
                    f"document, never in the fields format."
                )
    for input_spec in fields.inputs:
        for value in input_spec.options.values():
            for marker in _WHOLE_DOCUMENT_MARKERS:
                if marker in value:
                    found.append(
                        f"'{marker}' found in INPUT {input_spec.name}'s options — that belongs "
                        f"in a full XML document, never in the fields format."
                    )
    for section_name, spec_text in (("PRT", fields.prt_spec), ("QTEST", fields.qtest_spec)):
        for marker in _PRT_QTEST_XML_MARKERS:
            if marker in spec_text:
                found.append(
                    f"'{marker}' found in your {section_name} section — write the compact "
                    f"spec format (NODE/TEST/SANS/TANS, INPUT/EXPECT), never the XML it "
                    f"expands into; that expansion is done for you."
                )
                break
    return found


def find_missing_grading(fields: AuthorFields) -> list:
    """
    Grading structure the question needs but doesn't have: an input no PRT
    grades, or no qtest cases at all. Empty means complete.

    An input is graded by its own `prt_<input name>` PRT (the convention,
    see agents/prt_qtest_format.py's _input_name_for_prt()), or by a PRT
    that grades several inputs together and names this one in its body (a
    point's two coordinates, one PRT: STACK allows it, and requiring a PRT
    per input refused a valid plan in the 2026-10-02 UI run). A PRT whose
    name matches no feedback tag is still caught, by
    find_dangling_feedback_tags() and by the tag resolving to nothing.

    Deliberately checks only for PRESENCE, never quality — whether a PRT
    grades correctly, or whether its qtests cover every branch, is exactly
    the judgment this project no longer tries to check with code (or with a
    second model). That is settled by the real STACK/Maxima engine running
    the qtests, and by the user reading the result with Planner.
    """
    missing = []
    prt_bodies = [body for _label, body in iter_top_level_blocks(fields.prt_spec, {"PRT"})]
    for input_spec in fields.inputs:
        expected_header = f"PRT prt_{input_spec.name}:"
        named_in_a_prt = re.compile(rf"\b{re.escape(input_spec.name)}\b")
        if expected_header in fields.prt_spec or any(named_in_a_prt.search(body) for body in prt_bodies):
            continue
        missing.append(
            f"INPUT {input_spec.name} has no PRT — every input needs a PRT that grades it: "
            f"its own '{expected_header}' section (the question text's "
            f"[[feedback:prt_{input_spec.name}]] tag refers to it by exactly that name), "
            f"or a PRT that grades it together with other inputs and uses {input_spec.name} "
            f"in its nodes or feedback variables."
        )
    if fields.inputs and not fields.qtest_spec.strip():
        missing.append(
            "There are no QTEST sections — every question needs at least one test case: "
            "at minimum, the correct answer earning full marks."
        )
    return missing


def find_dangling_feedback_tags(fields: AuthorFields) -> list:
    """
    Every `[[feedback:NAME]]` tag in the question text that names a PRT the
    fields no longer contain. Empty means every tag resolves.

    Added 2026-09-17, for the DELETE direction of PRT authorship: a PRT is
    deleted by leaving its section out of the fields (the bridge grafts the
    removal into the XML — see agents/question_fields_bridge.py), and the
    thing an author forgets first when doing that is the tag in the question
    text still pointing at it. STACK would only surface that as a rendering
    complaint after a real round-trip; here it is reported for free, phrased
    as what to actually do — remove the tag, or put the PRT back. Deliberately
    checks ONLY the question text: a tag inside an element the fields view
    does not show (a `<specificfeedback>` block) is not Author's to fix, and
    is the case TODO.md's "every field representable" item exists for.
    """
    present = {label[len("PRT "):] for label, _ in iter_top_level_blocks(fields.prt_spec, {"PRT"})}
    dangling = []
    for name in _FEEDBACK_TAG.findall(fields.question_text):
        if name not in present and name not in dangling:
            dangling.append(name)
    return [
        f"QUESTIONTEXT still has a [[feedback:{name}]] tag but there is no 'PRT {name}:' "
        f"section — if you deleted that PRT on purpose, remove the tag (and any "
        f"'EXPECT {name}:' line in the QTEST sections) in the same set of edits; "
        f"otherwise add the PRT back."
        for name in dangling
    ]


def find_undescribed_nodes(fields: AuthorFields) -> list:
    """
    Every PRT node with no DESCRIPTION. Empty means every node says what it
    checks.

    Michele's rule (2026-10-06): a node's description is shown beside it in
    the PRT diagram (ui/prt_editor.py's tree_dot), so every node the Author
    creates or edits gets one. The check reads the whole question after the
    Author's edits, untouched PRTs included, so an older question without
    descriptions gets them all filled in the first time the Author edits it.
    A PRT that doesn't parse is skipped here: the parse error is reported on
    its own.
    """
    found = []
    for label, body in iter_top_level_blocks(fields.prt_spec, {"PRT"}):
        prt_name = label[len("PRT "):]
        try:
            spec = parse_prt_spec(prt_name, body)
        except ValueError:
            continue
        for node in spec.nodes:
            if not node.description.strip():
                found.append(
                    f"PRT {prt_name}, NODE {node.name} has no DESCRIPTION — add a line "
                    f"'DESCRIPTION: ...' saying in a few words what the node checks "
                    f"(it is shown beside the node in the PRT diagram)."
                )
    return found


_HIDDEN_ELEMENT = re.compile(r"<(\w+)\b[^>]*display\s*:\s*none[^>]*>(.*?)</\1>", re.DOTALL | re.IGNORECASE)
_FEEDBACK_TAG = re.compile(r"\[\[feedback:(\w+)\]\]")


def find_hidden_feedback_tags(fields: AuthorFields) -> list:
    """
    Every PRT feedback tag inside a `display:none` element: the student never
    sees that feedback. Live 2026-10-09: a JSXGraph question hid its input
    with its validation and feedback tags, and only the review caught it.
    """
    return [
        f"[[feedback:{name}]] is inside a hidden element (display:none), so the student never "
        f"sees it — keep the input and validation hidden if you must, but move the feedback tag out."
        for hidden in _HIDDEN_ELEMENT.finditer(fields.question_text)
        for name in _FEEDBACK_TAG.findall(hidden.group(2))
    ]


# CASText block names a model reaches for that STACK doesn't have. Neither
# the render nor the qtests catch them: in the 2026-10-12 round
# diagonalisability_2x2 shipped [[elseif test=...]], so its per-column
# feedback never shows. {wrong name: STACK's own}.
_MISSPELT_BLOCKS = {"elseif": "elif", "elsif": "elif", "else if": "elif", "endif": "/if", "end if": "/if"}
_MISSPELT_BLOCK = re.compile(r"\[\[\s*/?\s*(elseif|elsif|else if|endif|end if)\b", re.IGNORECASE)


def find_misspelt_castext_blocks(fields: AuthorFields) -> list:
    """Every [[elseif]]-style block, in any text field or PRT feedback, named with STACK's spelling."""
    found = []
    for text in [getattr(fields, name) for name in _TEXT_FIELDS] + [fields.prt_spec]:
        for match in _MISSPELT_BLOCK.finditer(text or ""):
            wrong = re.sub(r"\s+", " ", match.group(1).lower())
            right = _MISSPELT_BLOCKS[wrong]
            message = f"[[{wrong}]] is not a STACK block, so it never shows: write [[{right}" + (
                ' test="..."]].' if right == "elif" else "]].")
            if message not in found:
                found.append(message)
    return found


def check_author_scope(fields: AuthorFields) -> list:
    """
    Every structural problem found in `fields`, as human-readable messages
    ready to hand back to Author as retry feedback (see
    agents/authoring_loop.py) — empty list means clean.

    The `previous_fields` parameter this used to take is gone (2026-07-31)
    along with the rule it served: it existed so PRT/QTEST content Author
    had merely INHERITED (the Reviewer's own authorship, or the
    deterministic placeholder) wasn't re-flagged as "Author wrote
    PRT/QTEST". Nothing is flagged for existing anymore, so there is
    nothing to exempt.
    """
    return (
        find_stray_xml_markers(fields) + find_missing_grading(fields)
        + find_dangling_feedback_tags(fields) + find_undescribed_nodes(fields)
        + find_hidden_feedback_tags(fields) + find_misspelt_castext_blocks(fields)
    )
