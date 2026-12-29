"""
Step 2 of the XML<->fields interface: render the compact, judgment-only
PRT/QTEST spec (agents/prt_qtest_format.py) FROM a parsed QuestionModel
(agents/question_model.py) — the reverse of that module's
expand_prt_qtest_spec() — and detect, per the guardrail, when a PRT/qtest can
be offered to an agent as an EDITABLE spec versus preserved read-only.

WHY THIS IS THE "LEAN SPEC" DIRECTION (Michele's call, 2026-07-26, option B):
An imported PRT carries fields the compact spec has no words for — score mode
("mod": +/-/=), quiet, testoptions, autosimplify, feedbackstyle, and sometimes
a non-conventional answer note. Rather than bloat the spec (and the tokens a
model pays to read it) with all that plumbing, the model reads/writes the SAME
judgment-only spec the Author already writes today, and the plumbing is preserved
by the splice writer (a later step) rather than by the spec. So this renderer
deliberately DROPS plumbing — it is not trying to reproduce the whole PRT, only
the judgment an agent actually edits (which comparison, which branch, which
score/penalty/feedback).

SUPERSEDED IN PART (2026-09-29): Moodle's other settings (description, test
options, quiet, score modes, custom answer notes, and the PRT's value /
auto-simplify / feedback style) ARE now in the spec, each written only when
it differs from STACK's default — see agents/prt_qtest_format.py's MOODLE
SETTINGS. Two reasons, both live: a question made in Moodle has to be fully
visible and editable (Michele: every field Moodle's form has), and a PRT
rebuilt from the spec (adding a node) was silently resetting every setting
the spec didn't carry. A pipeline-written PRT's spec reads exactly as before.

THE FAITHFULNESS SELF-CHECK (the guardrail, reclassified — see Decision 5 in
this session's design): because the spec is lean, "does it round-trip?" is
asked only of the JUDGMENT fields, never the plumbing. prt_spec_is_faithful()
renders the spec, expands it back to XML through the real, shared
expand_prt_qtest_spec(), re-reads that, and compares only the judgment fields.
If they match, the spec faithfully carries this PRT's judgment and it's safe to
let an agent edit it. If they don't (or expansion raises — e.g. feedback text
that collides with the spec's own line grammar, or non-sequential nodes), the
PRT is offered READ-ONLY and its raw XML is preserved untouched. That
mismatch is not an expected "too exotic" branch — with a complete model it
should never fire; if it does, it's a signal our rendering has a gap to fix,
and meanwhile nothing is lost.
"""

from typing import Optional
from xml.etree import ElementTree

from agents.prt_qtest_format import (
    _DEFAULT_FALSE_SCORE,
    _DEFAULT_TRUE_SCORE,
    ENGINE_DEFAULT_PENALTY,
    PrtNodeSpec,
    PrtSpec,
    _answer_note,
    _input_name_for_prt,
    expand_prt_qtest_spec,
    expectation_default,
    format_prt_spec_body,
)
from agents.question_assembler import ensure_cdata_wrapped
from agents.question_model import (
    PrtModel,
    QtestModel,
    _parse_prt,
    _parse_qtest,
)


# --- Rendering a PRT model as the lean compact spec ----------------------


def _next_node(value: str):
    """
    A branch's next node for the spec: None for "stop". STACK writes
    <truenextnode>-1</truenextnode> to mean "stop", which the spec shows by
    OMITTING the line, so "-1" and absent are the same thing here.
    """
    if not value or value == "-1":
        return None
    return int(value) if value.isdigit() else value


def _setting(value: str, default: str) -> Optional[str]:
    """A Moodle setting for the spec: None (not shown) when absent or at STACK's default."""
    if not value or _decimals_equal(value, default):
        return None
    return value


def spec_from_prt_model(prt: PrtModel) -> PrtSpec:
    """
    The PrtSpec a PrtModel reads as. Judgment fields are carried whenever the
    XML states them (a stated default score still shows, as it always has);
    Moodle's other settings only when they differ from STACK's default, so a
    pipeline-written PRT reads exactly as it did before they were added
    (2026-09-29). Each node keeps its own number (its <name>), in whatever
    order the XML has them, as Moodle does; raises ValueError only for a
    node whose <name> isn't a plain number.
    """
    nodes = []
    for node in prt.nodes:
        if not node.index.isdigit():
            raise ValueError(f"PRT {prt.name}: a node's <name> must be a number, found {node.index!r}.")
        name = int(node.index)
        spec_node = PrtNodeSpec(
            test=node.answer_test or "AlgEquiv", sans=node.sans or _input_name_for_prt(prt.name), tans=node.tans,
            description=node.description, testoptions=node.test_options,
            quiet=_setting(node.quiet, "0"), name=name,
        )
        for prefix, branch in (("true", node.true_branch), ("false", node.false_branch)):
            conventional_note = _answer_note(prt.name, name, prefix[0].upper())
            setattr(spec_node, prefix + "next", _next_node(branch.next_node))
            # A score the XML leaves out is STACK's default (true 1, false 0),
            # written out: since 2026-10-20 every branch that decides the score
            # must state it (prt_score_problems), and 127 bank PRTs in compact
            # XML would otherwise be uneditable. make_import_safe() writes the
            # same values when the question is saved.
            setattr(spec_node, prefix + "score", branch.score or (_DEFAULT_TRUE_SCORE if prefix == "true" else _DEFAULT_FALSE_SCORE))
            setattr(spec_node, prefix + "penalty", branch.penalty or None)
            setattr(spec_node, prefix + "feedback", branch.feedback.content.strip() if branch.feedback is not None else "")
            setattr(spec_node, prefix + "scoremode", branch.score_mode if branch.score_mode not in ("", "=") else None)
            setattr(spec_node, prefix + "answernote", branch.answer_note if branch.answer_note not in ("", conventional_note) else None)
        nodes.append(spec_node)
    return PrtSpec(
        name=prt.name, feedbackvariables=prt.feedback_variables, nodes=nodes,
        value=_setting(prt.value, "1"), autosimplify=_setting(prt.auto_simplify, "1"),
        feedbackstyle=_setting(prt.feedback_style, "1"),
    )


def render_prt_spec_body(prt: PrtModel) -> str:
    """
    Render a PrtModel as the compact spec BODY (everything after the
    `PRT <name>:` header) — the reverse of parse_prt_spec(). See
    spec_from_prt_model() for what is shown.
    """
    return format_prt_spec_body(spec_from_prt_model(prt))


def render_prt_spec(prt: PrtModel) -> str:
    """The full `PRT <name>:` section — its header plus render_prt_spec_body()."""
    return f"PRT {prt.name}:\n{render_prt_spec_body(prt)}"


# --- Rendering a qtest model as the lean compact spec --------------------


def _node_ref_from_custom_note(note: str, prt: Optional[PrtModel]) -> Optional[str]:
    """
    `NODE<n>-<T|F>` for a custom answer note that one of `prt`'s own branches
    carries (Moodle lets a node use any note, e.g. "prt1-5-T-case2" or
    "prt1-pass"), or None. When several branches share the note, one that
    ends the tree wins — a qtest can only assert where the tree stops.
    """
    if prt is None:
        return None
    matches = [
        (node.index, letter, branch.next_node in ("", "-1"))
        for node in prt.nodes if node.index.isdigit()
        for letter, branch in (("T", node.true_branch), ("F", node.false_branch))
        if branch.answer_note == note
    ]
    matches.sort(key=lambda m: not m[2])  # branches that stop first
    return f"NODE{matches[0][0]}-{matches[0][1]}" if matches else None


def _expected_node_ref(
    expected, prt: Optional[PrtModel] = None, question_penalty: str = ENGINE_DEFAULT_PENALTY,
    prt_spec: Optional[PrtSpec] = None,
) -> Optional[str]:
    """
    Turn one `<expected>` outcome into the spec's `NODE<index>-<branch>`
    reference, plus SCORE=/PENALTY= only where it differs from what the
    write-back would assume without them: expectation_default() on
    `prt_spec` (the PRT as the edit will hand it back; None when it can't
    be edited as a spec), with `question_penalty` the question's own. The
    note is read either as a branch of `prt` that carries it (a custom
    note, 2026-09-29) or by STACK's own `<prt>-<n>-<T|F>` convention; any
    other is written whole, `NOTE=...`. None only for one of several lines: that
    qtest can't be represented as a lean spec and must be preserved as-is.
    """
    note = expected.answer_note
    # The two outcomes that are not a branch: the input rejected the value,
    # or the tree bailed. Written back exactly as STACK passes them (no
    # score/penalty overrides), so they are editable like any other test.
    if note.strip() == "NULL":
        return "NULL"
    if note.strip() == f"{expected.prt_name}-bail":
        return "BAIL"
    ref = _node_ref_from_custom_note(note, prt)
    if ref is None:
        prefix = f"{expected.prt_name}-"
        middle = note[len(prefix):-2]  # the "<n>" between "<prt>-" and "-T"/"-F"
        if not (note.startswith(prefix) and note.endswith(("-T", "-F")) and middle.isdigit() and int(middle) >= 1):
            if "\n" in note.strip():
                return None
            # A whole route or a note of somebody's own, with its marks (2026-12-29: 28 questions of STACK's library
            # couldn't be edited by hand for one of these).
            marks = [f"{key}={value.strip()}" for key, value in (("SCORE", expected.score), ("PENALTY", expected.penalty))
                     if value and value.strip()]
            return " ".join([f"NOTE={note.strip()}", *marks])
        ref = f"NODE{int(middle) - 1}-{note[-1]}"  # the note is 1-based; the spec's NODE ref is 0-based
    branch = ref[-1]
    node_index = int(ref[len("NODE"):ref.index("-")])

    default_score, _ = expectation_default(prt_spec, node_index, branch, question_penalty)
    overrides = []
    stated_score = None
    if expected.score and not _decimals_equal(expected.score, default_score):
        overrides.append(f"SCORE={expected.score}")
        stated_score = expected.score
    # The write-back's default penalty follows the score in effect, so
    # compare against the one it will actually assume.
    _, default_penalty = expectation_default(prt_spec, node_index, branch, question_penalty, stated_score)
    if expected.penalty and not _decimals_equal(expected.penalty, default_penalty):
        overrides.append(f"PENALTY={expected.penalty}")
    return " ".join([ref, *overrides])


def render_qtest_spec(
    number: int, qtest: QtestModel, prts: Optional[list] = None,
    question_penalty: str = ENGINE_DEFAULT_PENALTY,
) -> Optional[str]:
    """
    Render one qtest case as a `QTEST <n>:` spec section, or None if any of
    its expected outcomes can't be represented (see _expected_node_ref).
    `prts` (the question's PrtModels) lets a custom answer note be read as
    the node branch that carries it. `question_penalty` is the question's own
    (agents/prt_qtest_format.py's effective_question_penalty()); left out, it
    is STACK's default for a question with no <penalty>.
    """
    prts_by_name = {prt.name: prt for prt in prts or []}
    # Only a PRT editable as a spec is handed back to the write-back (see
    # qtest_spec_is_faithful and the fields bridge), so only its nodes may
    # supply a default score; any other PRT keeps the per-branch default.
    specs_by_name = {prt.name: spec_from_prt_model(prt) for prt in prts or [] if prt_spec_is_faithful(prt)}
    refs = []
    for expected in qtest.expected:
        ref = _expected_node_ref(
            expected, prts_by_name.get(expected.prt_name), question_penalty, specs_by_name.get(expected.prt_name),
        )
        if ref is None:
            return None
        refs.append((expected.prt_name, ref))

    lines = [f"QTEST {number}:"]
    if qtest.description.strip():
        lines.append(f"DESCRIPTION: {qtest.description.strip()}")
    for name, value in qtest.inputs:
        lines.append(f"INPUT {name}: {value}")
    for prt_name, ref in refs:
        lines.append(f"EXPECT {prt_name}: {ref}")
    return "\n".join(lines)


# --- Faithfulness: is a spec view safe to offer as editable? -------------


def _decimals_equal(a: str, b: str) -> bool:
    """Compare two score/penalty strings by numeric value, so '0' == '0.0000000'."""
    try:
        return float(a) == float(b)
    except ValueError:
        return a.strip() == b.strip()


def _feedback_text(branch) -> str:
    return branch.feedback.content.strip() if branch.feedback is not None else ""


def _norm_next(next_node: str) -> str:
    """"-1" (STACK's "stop / no next node") and "" mean the same thing to the lean spec — normalise both to ""."""
    return "" if next_node in ("", "-1") else next_node


def _settings_of(prt: PrtModel) -> tuple:
    """The Moodle settings the spec carries since 2026-09-29, normalised the way spec_from_prt_model() shows them."""
    spec = spec_from_prt_model(prt)
    node_settings = [
        (n.description, n.testoptions, n.quiet, n.truescoremode, n.falsescoremode, n.trueanswernote, n.falseanswernote)
        for n in spec.nodes
    ]
    return spec.value, spec.autosimplify, spec.feedbackstyle, node_settings


def _same_prt_judgment(original: PrtModel, roundtripped: PrtModel) -> bool:
    """
    Compare two PRT models on everything the spec is responsible for: the
    judgment fields and, since 2026-09-29, Moodle's other PRT/node settings
    (description, test options, quiet, score modes, custom answer notes,
    value, auto-simplify, feedback style). Until then those settings were
    ignored here and left to the splice writer — which lost them whenever a
    PRT had to be rebuilt. Now a PRT whose settings don't survive the
    round-trip is offered read-only instead.
    """
    try:
        if _settings_of(original) != _settings_of(roundtripped):
            return False
    except ValueError:
        return False
    if original.feedback_variables.strip() != roundtripped.feedback_variables.strip():
        return False
    if len(original.nodes) != len(roundtripped.nodes):
        return False
    for a, b in zip(original.nodes, roundtripped.nodes):
        if a.index != b.index:  # routing and answer notes go by the node's number
            return False
        a_test = a.answer_test or "AlgEquiv"
        b_test = b.answer_test or "AlgEquiv"
        a_sans = a.sans or _input_name_for_prt(original.name)
        b_sans = b.sans or _input_name_for_prt(roundtripped.name)
        if (a_test, a_sans, a.tans) != (b_test, b_sans, b.tans):
            return False
        for ab, bb, default_score in (
            (a.true_branch, b.true_branch, _DEFAULT_TRUE_SCORE),
            (a.false_branch, b.false_branch, _DEFAULT_FALSE_SCORE),
        ):
            if _norm_next(ab.next_node) != _norm_next(bb.next_node):
                return False
            # An absent score IS the branch's STACK default (true 1, false 0):
            # the lean spec omits it, while the XML the spec expands to has
            # written it out explicitly since 2026-08-26 (Moodle's importer
            # could not be trusted to fill it in - see prt_qtest_format.py).
            # Both spellings must count as the same judgment.
            if not _decimals_equal(ab.score or default_score, bb.score or default_score):
                return False
            if not _decimals_equal(ab.penalty or "", bb.penalty or ""):
                return False
            if _feedback_text(ab) != _feedback_text(bb):
                return False
    return True


def prt_spec_is_faithful(prt: PrtModel) -> bool:
    """
    True if `prt`'s judgment survives a round-trip through the lean spec — so
    it's safe to let an agent edit it as a spec. See module docstring for what
    a False result means (offer read-only, preserve raw). Never raises: an
    expansion error counts as "not faithful".
    """
    try:
        prt_xml, _ = expand_prt_qtest_spec(render_prt_spec(prt), "", check_build_rules=False)
        # expand_prt_qtest_spec() leaves CDATA-wrapping to assemble_xml() (it
        # runs once over the whole document), so wrap here too before parsing —
        # otherwise HTML feedback like <p>...</p> parses as child elements
        # rather than text and the round-trip looks lossy when it isn't.
        roundtripped = _parse_prt(ElementTree.fromstring(ensure_cdata_wrapped(prt_xml)))
    except (ValueError, ElementTree.ParseError):
        return False
    return _same_prt_judgment(prt, roundtripped)


def prt_spec_view(prt: PrtModel) -> Optional[str]:
    """The editable spec for a PRT, or None when it can only be offered read-only (see prt_spec_is_faithful)."""
    return render_prt_spec(prt) if prt_spec_is_faithful(prt) else None


def _same_qtest_judgment(original: QtestModel, roundtripped: QtestModel) -> bool:
    if original.inputs != roundtripped.inputs:
        return False
    if len(original.expected) != len(roundtripped.expected):
        return False
    for a, b in zip(original.expected, roundtripped.expected):
        if a.prt_name != b.prt_name or a.answer_note != b.answer_note:
            return False
        if not _decimals_equal(a.score or "", b.score or ""):
            return False
        if not _decimals_equal(a.penalty or "", b.penalty or ""):
            return False
    return True


def qtest_spec_is_faithful(
    number: int, qtest: QtestModel, prts: Optional[list] = None,
    question_penalty: str = ENGINE_DEFAULT_PENALTY,
) -> bool:
    """
    True if this qtest case round-trips through the lean spec (see
    prt_spec_is_faithful for the analogous PRT case). With `prts`, custom
    answer notes are read and written back through the PRTs, as an edit does;
    `question_penalty` is the question's own, as in render_qtest_spec().
    """
    spec = render_qtest_spec(number, qtest, prts, question_penalty)
    if spec is None:
        return False
    try:
        prt_text = "\n".join(render_prt_spec(prt) for prt in prts or [] if prt_spec_is_faithful(prt))
        _, qtest_xml = expand_prt_qtest_spec(prt_text, spec, notes_only=True, question_penalty=question_penalty)
        # expand numbers cases from 1; re-read the single case it produced
        # (CDATA-wrapped first, same reason as prt_spec_is_faithful()).
        roundtripped = _parse_qtest(ElementTree.fromstring(ensure_cdata_wrapped(qtest_xml)))
    except (ValueError, ElementTree.ParseError):
        return False
    return _same_qtest_judgment(qtest, roundtripped)
