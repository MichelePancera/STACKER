"""
Step 4 of the XML<->fields interface: the BRIDGE between the new XML-is-source-
of-truth layer and the legacy "fields text" contract the agents already speak.

WHY A BRIDGE, NOT A REWRITE OF THE AGENTS:
The Author already reads a flat fields-text and produces edits against it
(agents/author_fields.py, agents/edit_apply.py) — their prompts, the diff
mechanism, everything, work in that format. Rather than change all of that, this
module renders the SAME fields-text from the XML on read, and maps an edited
fields-text back to the XML on write. So the agent-facing contract is unchanged;
only the seams around it move (see the 2026-07-26 PROJECT_LOG entry and step 4
of that plan).

  render_fields_view(model)          XML model -> the fields-text agents read
  apply_fields_to_xml(xml, fields)   an edited fields-text -> new XML

STRUCTURAL CHANGES ARE GRAFTS NOW, NOT REGENERATIONS (2026-07-28):
The write half used to be 1:1 only for edits that changed a value already in
the document. Anything structural — a flat field appearing/disappearing, an
input or PRT added or removed, an input option added or removed, a scattered
qtest layout — fell back to rebuilding the whole document from the lean fields,
and that fallback could reset the PRT plumbing of PRTs nobody had touched. Since
agents/question_writer.py learned to INSERT and REMOVE elements (its step 3c),
each of those cases is applied as a surgical graft instead, so the byte-for-byte
guarantee now covers adding an input — the most common authoring operation
there is. _regenerate_preserving_options() below survives as the last resort
only.

ANSWERTEST (a fields-only signal, carried via metadata — Michele's call,
2026-07-26): each input's `ANSWERTEST:` is a validation signal, not a grading one; it is
NOT an XML element and deliberately isn't embodied in the trivial PRT. When
rendering a view during authoring, the pipeline passes the value it recorded in
the metadata log via `answertests`. Absent that, we derive it from the input's
own PRT (`prt_<input>`) when one exists, and otherwise fall back to "AlgEquiv" —
a benign placeholder, since for an EXISTING question being edited the real
grading already lives in the PRT, and is read there, not from this line.

FAITHFUL-PRT ASSUMPTION (guardrail): a PRT that can't be represented as an
editable lean spec (agents/question_views.py's faithfulness check) is offered
READ-ONLY by design — but rendering it into an editable fields-text and letting
an agent diff it would risk exactly the silent corruption the guardrail exists
to prevent. Every real question in this project is faithful, so for now this
raises a clear ValueError rather than emit a view that can't safely round-trip;
the read-only-in-place handling is designed against a concrete case if one ever
appears (same "don't build for a hypothetical" stance as the rest of this work).
"""

import html
import re
from dataclasses import replace
from typing import Optional
from xml.etree import ElementTree

from agents.answer_tests import FLOAT_ANSWER_TESTS
from agents.author_fields import AuthorFields, InputSpec, format_author_fields, parse_author_fields
from agents.prt_qtest_format import (
    NEW_QUESTION_PENALTY, effective_question_penalty, expand_prt_qtest_spec, inputs_graded_by,
)
from agents.question_assembler import assemble_xml, ensure_cdata_wrapped
from agents.question_model import _STRUCTURAL_QUESTION_CHILDREN, QuestionModel, parse_question_xml
from agents.question_settings import apply_settings, settings_text
from agents.question_views import (
    prt_spec_is_faithful,
    render_prt_spec,
    render_qtest_spec,
)
from agents.question_writer import (
    insert_flat_field,
    insert_input,
    insert_input_option,
    insert_prt,
    remove_flat_field,
    remove_input,
    remove_input_option,
    remove_prt,
    keep_untouched_qtests,
    set_flat_field,
    set_input_field,
    set_prt_from_spec,
    set_qtest_blocks,
    set_question_penalty,
)
from agents.text_sections import iter_top_level_blocks


def _content(named) -> str:
    """The de-escaped content of an optional rich-text field, or "" if the field is absent."""
    return named.content if named is not None else ""


def _derive_answertest(model: QuestionModel, input_name: str) -> str:
    """
    The answer test to show for `input_name` when the pipeline didn't supply one
    — taken from the input's own PRT (`prt_<input>`) if that convention is in
    use, else "" (the caller defaults it). See module docstring for why this is
    only ever a best-effort placeholder for an existing question.
    """
    prt_name = f"prt_{input_name}"
    for prt in model.prts:
        if prt.name == prt_name and prt.nodes:
            return prt.nodes[0].answer_test or ""
    return ""


def render_fields_view(model: QuestionModel, answertests: Optional[dict] = None) -> str:
    """
    Render `model` as the flat fields-text agents read and diff against — the
    same format agents/author_fields.py's parse_author_fields() reads, so
    nothing downstream needs to change. `answertests` optionally maps an input
    name to the answer test to show for it (see module docstring); anything not
    given is derived or defaulted.

    Raises ValueError if any PRT/qtest can't be represented as an editable spec
    (see the FAITHFUL-PRT ASSUMPTION in the module docstring) — fail loud rather
    than emit a view that can't safely round-trip back to the XML.
    """
    answertests = answertests or {}

    inputs = []
    for inp in model.inputs:
        answertest = answertests.get(inp.name) or _derive_answertest(model, inp.name) or "AlgEquiv"
        options = {opt.tag: opt.content for opt in inp.options}
        inputs.append(InputSpec(name=inp.name, type=inp.type, tans=inp.tans, answertest=answertest, options=options))

    prt_parts = []
    for prt in model.prts:
        if not prt_spec_is_faithful(prt):
            raise ValueError(
                f"This question can't be changed here: something in its tree {prt.name} would be lost. "
                f"Change it in Moodle, then bring it in again."
            )
        prt_parts.append(render_prt_spec(prt))

    # A qtest shows PENALTY= only where it differs from this question's own
    # penalty — the same default apply_fields_to_xml() writes it back with.
    question_penalty = effective_question_penalty(model.option("penalty"))
    qtest_parts = []
    for i, qtest in enumerate(model.qtests, start=1):
        spec = render_qtest_spec(i, qtest, model.prts, question_penalty=question_penalty)
        if spec is None:
            raise ValueError(
                f"This question can't be changed here: its test {i} expects an answer note of several lines, "
                f"which would be lost. Change it in Moodle, then bring it in again."
            )
        qtest_parts.append(spec)

    fields = AuthorFields(
        question_text=_content(model.question_text),
        question_variables=_content(model.question_variables),
        general_feedback=_content(model.general_feedback),
        question_note=_content(model.question_note),
        inputs=inputs,
        prt_spec="\n\n".join(prt_parts),
        qtest_spec="\n\n".join(qtest_parts),
        penalty=model.option("penalty") or "",
        settings=settings_text(model.option),
    )
    return format_author_fields(fields)


# --- apply_fields_to_xml: the reverse map (edited fields-text -> new XML) --

_FLAT_FIELDS = ("question_text", "question_variables", "general_feedback", "question_note")


def _split_prts(prt_spec: str) -> dict:
    """Split a concatenated PRT-spec text into {prt_name: body}, one per 'PRT <name>:' header."""
    return {label[len("PRT "):]: body for label, body in iter_top_level_blocks(prt_spec, {"PRT"})}


def _set_qtests(xml: str, qtest_spec: str, prt_spec: str, question_penalty: str, question_variables: str = "",
                was: Optional[tuple] = None) -> str:
    """
    Replace the question's qtest cases with the ones in `qtest_spec`. `was`: the (qtest spec, PRT spec, penalty) before
    the edit, so what it didn't change stays as the file has it (keep_untouched_qtests, 2026-12-29). Expands the lean spec into real XML, then hands the surgery itself to
    agents/question_writer.py's set_qtest_blocks(), which knows where to put the
    cases whether the question had none, one contiguous run, or (since
    2026-07-28) scattered ones with another element in between — the layout that
    used to force a full-document regenerate. `question_penalty` is the
    question's own (an edit never changes it), which a wrong answer's
    expected penalty defaults to.
    """
    # `prt_spec` supplies only each node's custom answer note (2026-09-29 — a
    # qtest of a Moodle-made PRT expects e.g. "prt1-pass"), never scores.
    # `question_variables` says which recipes are sent as written (a number
    # shown with its zeros, agents/prt_qtest_format.py's display_variables).
    # The trees' own faults aren't this step's to refuse: set_prt_from_spec and insert_prt already looked at them.
    def written(tests: str, trees: str, penalty: str) -> str:
        _, made = expand_prt_qtest_spec(trees, tests, notes_only=True, question_penalty=penalty,
                                        question_variables=question_variables, check_build_rules=False)
        return ensure_cdata_wrapped(made)
    qtest_xml = written(qtest_spec, prt_spec, question_penalty)
    if was is not None and was[0].strip():
        qtest_xml = keep_untouched_qtests(xml, written(*was), qtest_xml)
    return set_qtest_blocks(xml, qtest_xml)


def _extract_option_elements(xml: str) -> str:
    """
    The raw XML of every question-level element this layer doesn't model
    structurally (idnumber, defaultgrade, the display/grading options, repeated
    deployedseed, tags, hints, ...) — for re-injecting into a regenerated
    document so those elements (the exact ones the old lossy assembler dropped)
    survive a structural change. Re-serialised via ElementTree here (semantic,
    not byte-exact) because this only runs on the rare structural-fallback path.
    `<penalty>` is left out: assemble_xml() writes the question's penalty
    itself (see _regenerate_preserving_options), and a second one would clash.
    """
    root = ElementTree.fromstring(ensure_cdata_wrapped(xml))
    question = root if root.tag == "question" else root.find("question")
    parts = []
    for child in question:
        if child.tag not in _STRUCTURAL_QUESTION_CHILDREN and child.tag != "penalty":
            parts.append(ElementTree.tostring(child, encoding="unicode").strip())
    return "\n".join(parts)


def _regenerate_preserving_options(old_xml: str, new_fields: AuthorFields, question_title: str) -> str:
    """
    THE LAST RESORT: assemble a fresh minimal XML from the new fields, then
    re-inject the old question-level options so idnumber and the ~20 option
    elements survive. PRT plumbing (score mode, quiet, testoptions,
    autosimplify, feedbackstyle) MAY RESET here — that's the whole reason this
    path is now a last resort rather than the normal handling of a structural
    change.

    Until 2026-07-28 this fired on every structural change, including adding an
    input — i.e. on the most ordinary thing an author does. It now fires only
    when an individual graft refuses the document (see
    _graft_fields_into_xml), which on a real question should be never. Kept
    anyway: "we couldn't graft it" must still produce a valid question rather
    than an exception, and a genuinely odd imported document is exactly the case
    nobody can enumerate in advance.

    The question keeps its own penalty here too: the old `<penalty>` value, or
    no element at all if it had none (STACK then charges 0.1) — never the 0 a
    new question gets, since converting existing questions is a separate,
    deliberate job. assemble_xml() derives every qtest's expected penalty from
    that same value.

    And its own name: `question_title` (made from the file's path) only when
    the old question has none. Before 2026-10-30 this path renamed the question
    after its file ("Triple a number" became "Triple number", its file
    triple_number.xml), seen on every blank question the web app added.
    """
    old_model = parse_question_xml(old_xml)
    old_penalty = old_model.option("penalty")  # None when the question has no <penalty>
    # assemble_xml writes the name as given: the old name, read de-escaped, is escaped again.
    name = html.escape(old_model.title, quote=False) if old_model.title.strip() else question_title
    fresh = assemble_xml(replace(new_fields, settings=""), name, penalty=new_fields.penalty or old_penalty)
    options_xml = _extract_option_elements(old_xml)
    if not options_xml:
        return fresh
    idx = fresh.rfind("</question>")
    return fresh[:idx] + options_xml + "\n" + fresh[idx:]


def _accepting_decimals(input_spec: InputSpec, graded_as_float: bool) -> InputSpec:
    """The input with `forbidfloat` 0 when a numerical test grades it and its fields don't say (question_assembler's _input_block rule)."""
    if "forbidfloat" in input_spec.options or not (graded_as_float or input_spec.answertest in FLOAT_ANSWER_TESTS):
        return input_spec
    return replace(input_spec, options={**input_spec.options, "forbidfloat": "0"})


def _graft_fields_into_xml(
    old_xml: str, old_fields: AuthorFields, new_fields: AuthorFields, question_penalty: str,
) -> str:
    """
    Walk the difference between `old_fields` and `new_fields` and apply each
    change to `old_xml` with the narrowest writer that can express it — a value
    splice where a value changed, an insert or a remove where an element
    appeared or disappeared (agents/question_writer.py). Everything neither side
    changed keeps its exact bytes, PRT plumbing included — the question's
    `<penalty>` too, which is why rewritten qtests expect `question_penalty`,
    the one `old_xml` already has.

    Raises ValueError if any single edit can't be applied — the document isn't
    the shape a writer expects, or the new spec text is malformed. The caller
    treats that as "fall back to the regenerate path" (see apply_fields_to_xml).
    """
    xml = old_xml

    # 1. The four flat fields. Both sides non-empty is a value change; only the
    #    new side non-empty means the element has to be created; only the old
    #    side means the agent dropped the field entirely.
    for attr in _FLAT_FIELDS:
        old_val, new_val = getattr(old_fields, attr).strip(), getattr(new_fields, attr).strip()
        if old_val == new_val:
            continue
        if old_val and new_val:
            xml = set_flat_field(xml, attr, getattr(new_fields, attr))
        elif new_val:
            # The element may be there already, empty (the web app's blank form has an empty
            # <questionvariables>): fill it. Only a missing one is created. Before 2026-10-30
            # the insert refused an empty one, and the whole edit fell back to the last resort.
            try:
                xml = set_flat_field(xml, attr, getattr(new_fields, attr))
            except ValueError:
                xml = insert_flat_field(xml, attr, getattr(new_fields, attr))
        else:
            xml = remove_flat_field(xml, attr)

    # 2. Inputs. Removals run BEFORE insertions so a new input lands after the
    #    inputs that actually survive, not after one on its way out.
    old_inputs = {i.name: i for i in old_fields.inputs}
    # An input a numerical test grades accepts decimals, as assembling a new
    # question makes it. Without this, fields that leave FORBIDFLOAT out took
    # away the 0 the assembler had written, on every edit (2026-10-21).
    graded_as_float = inputs_graded_by(new_fields.prt_spec, FLOAT_ANSWER_TESTS)
    new_inputs = {i.name: _accepting_decimals(i, i.name in graded_as_float) for i in new_fields.inputs}
    for name in old_inputs:
        if name not in new_inputs:
            xml = remove_input(xml, name)
    for name, new_input in new_inputs.items():
        if name not in old_inputs:
            xml = insert_input(xml, new_input)
            continue
        old_input = old_inputs[name]
        if old_input.type != new_input.type:
            xml = set_input_field(xml, name, "type", new_input.type)
        if old_input.tans != new_input.tans:
            xml = set_input_field(xml, name, "tans", new_input.tans)
        for key in old_input.options:
            if key not in new_input.options:
                xml = remove_input_option(xml, name, key)
        for key, value in new_input.options.items():
            if key not in old_input.options:
                xml = insert_input_option(xml, name, key, value)
            elif old_input.options[key] != value:
                xml = set_input_field(xml, name, key, value)
        # NOTE: ANSWERTEST is intentionally not compared — it's a fields-only
        # signal (carried via metadata), not an XML element to splice.

    # 3. PRTs — same removals-then-insertions order, same reason. A PRT present
    #    on both sides goes through set_prt_from_spec(), which preserves its
    #    plumbing; a PRT nobody edited is never written to at all.
    old_prts = _split_prts(old_fields.prt_spec)
    new_prts = _split_prts(new_fields.prt_spec)
    for name in old_prts:
        if name not in new_prts:
            xml = remove_prt(xml, name)
    for name, body in new_prts.items():
        if name not in old_prts:
            xml = insert_prt(xml, name, body)
        elif old_prts[name].strip() != body.strip():
            xml = set_prt_from_spec(xml, name, body)

    # 4. The penalty, when the author set a new one; every qtest's expected
    #    penalty follows it, so the qtests are rewritten too.
    before = (old_fields.qtest_spec, old_fields.prt_spec, question_penalty)
    penalty_changed = bool(new_fields.penalty) and new_fields.penalty != old_fields.penalty
    if penalty_changed:
        xml = set_question_penalty(xml, new_fields.penalty)
        question_penalty = effective_question_penalty(new_fields.penalty)

    # 5. Qtests, replaced as a whole run when anything about them changed.
    if penalty_changed or old_fields.qtest_spec.strip() != new_fields.qtest_spec.strip():
        xml = _set_qtests(xml, new_fields.qtest_spec, new_fields.prt_spec, question_penalty,
                          new_fields.question_variables, was=before)

    return xml


def _parse_edit(text: str, old_model: Optional[QuestionModel], has_inputs: bool) -> AuthorFields:
    """The edited fields. An input element STACK doesn't know is refused only when the edit brings it: one the question
    already had (40 questions of our own banks) blocked every change to it, its words included (2026-12-29)."""
    try:
        return parse_author_fields(text, needs_input=has_inputs)
    except ValueError:
        if old_model is None:
            raise
        fields = parse_author_fields(text, known_keys_only=False, needs_input=has_inputs)
        had = {inp.name: {opt.tag for opt in inp.options} for inp in old_model.inputs}
        known = {inp.name: set(inp.options) - had.get(inp.name, set()) for inp in fields.inputs}
        bare = replace(fields, inputs=[replace(inp, options={k: v for k, v in inp.options.items() if k in known[inp.name]})
                                       for inp in fields.inputs])
        parse_author_fields(format_author_fields(bare), needs_input=has_inputs)   # what is left is the edit's own
        return fields


def _tags_twice(xml: str) -> bool:
    tags = re.findall(r"\[\[\s*feedback:\s*(\w+)\s*\]\]", xml)
    return len(tags) != len(set(tags))


def apply_fields_to_xml(old_xml: str, new_fields_text: str, question_title: str) -> str:
    """
    Map an edited fields-text back to XML — the write half of the bridge.

    - A brand-new question (empty `old_xml`) is assembled from the fields, as
      before (lossless — there's nothing yet to preserve), with no penalty.
    - Editing an existing question grafts only what actually changed into the
      original XML (the step-3 writers), so idnumber, the ~20 options, and every
      untouched PRT's plumbing survive byte-for-byte. Since 2026-07-28 this
      covers STRUCTURAL changes too — a flat field appearing or disappearing, an
      input or a PRT added or removed, an input option added or removed, a
      scattered qtest layout — which is the point: adding an input is the single
      most common authoring operation, and it used to be the one case with no
      byte-for-byte guarantee at all.
    - Only if some individual edit can't be applied (the document isn't the
      shape a writer expects) does this fall back to regenerating from the
      fields while re-injecting the preserved question-level options — see
      _regenerate_preserving_options, which stays as the last resort precisely
      because it can reset PRT plumbing.

    Raises ValueError if `new_fields_text` doesn't parse (same fail-loud
    contract as the rest of the pipeline — the message can become retry
    feedback). A malformed PRT spec inside an otherwise-parseable fields-text
    also still raises: the graft attempt gives up on it, and the regenerate
    fallback then hits the same bad spec and reports it.
    """
    old_model = parse_question_xml(old_xml) if old_xml.strip() else None
    has_inputs = old_model is None or bool(old_model.inputs)
    new_fields = _parse_edit(new_fields_text, old_model, has_inputs)  # validates the edit; raises ValueError
    if old_model is None:
        return assemble_xml(new_fields, question_title, penalty=new_fields.penalty or NEW_QUESTION_PENALTY)

    old_fields = parse_author_fields(render_fields_view(old_model), known_keys_only=False, needs_input=has_inputs)
    # An edit keeps the question's penalty unless the fields set one (a missing
    # <penalty> stays missing: STACK's 0.1); new questions default to 0.
    question_penalty = effective_question_penalty(old_model.option("penalty"))

    try:
        xml = _graft_fields_into_xml(old_xml, old_fields, new_fields, question_penalty)
    except ValueError:
        xml = _regenerate_preserving_options(old_xml, new_fields, question_title)
        lost = len(re.findall(r"<file\b", old_xml)) - len(re.findall(r"<file\b", xml))
        if lost > 0:   # a new question without its pictures is worse than no change (2026-12-29)
            raise ValueError(f"This change can't be written without losing {'a picture' if lost == 1 else f'{lost} pictures'} "
                             "of this question, so it isn't made. Change it in Moodle, then bring it in again.")
    if _tags_twice(xml) and not _tags_twice(old_xml):
        from agents.moodle_import_defaults import one_tag_each
        xml = one_tag_each(xml)
    return apply_settings(xml, new_fields.settings)  # last, on whichever road wrote it; what it leaves out stays
