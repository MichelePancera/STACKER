"""
agents/question_assembler.py — the deterministic fields-to-XML assembler,
and its CDATA auto-fix safety net.

The ensure_cdata_wrapped() tests are the direct regression test for the bug
this whole Author/Reviewer role reshape traces back to (see
PROJECT_LOG.md, 2026-07-16 audit): a missing `<?xml?>`/`<quiz>` wrapper,
and an un-CDATA'd `<`/`>`/`&` inside a Maxima comparison in
`feedbackvariables` or a qtest `<value>`.
"""

from agents.author_fields import AuthorFields, InputSpec
from agents.question_assembler import assemble_xml, check_well_formed, ensure_cdata_wrapped


def _minimal_fields(**overrides) -> AuthorFields:
    defaults = dict(
        question_text="<p>What is \\(1+1\\)?</p> [[input:ans1]] [[validation:ans1]] [[feedback:prt1]]",
        question_variables="ta1: 2;",
        general_feedback="",
        question_note="",
        inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1")],
        prt_spec="PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: ta1",
        qtest_spec="",
    )
    defaults.update(overrides)
    return AuthorFields(**defaults)


def test_assembles_wrapper_and_required_elements():
    """The wrapper is never optional — it isn't LLM-written anymore, so the missing-wrapper bug class is gone by construction."""
    xml = assemble_xml(_minimal_fields(), question_title="what is 1 plus 1")
    assert xml.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert "<quiz>" in xml and "</quiz>" in xml
    assert '<question type="stack">' in xml
    assert "<name>\n<text>what is 1 plus 1</text>\n</name>" in xml
    assert "<questiontext" in xml and "1+1" in xml
    assert "<questionvariables" in xml and "ta1: 2;" in xml
    assert "<input>" in xml and "<name>ans1</name>" in xml and "<type>algebraic</type>" in xml
    assert "<prt>" in xml and "<name>prt1</name>" in xml


def test_omits_empty_optional_sections():
    """Minimal-XML philosophy: no generalfeedback/questionnote tags at all when Author left them empty."""
    xml = assemble_xml(_minimal_fields(), question_title="q")
    assert "<generalfeedback" not in xml
    assert "<questionnote" not in xml


def test_includes_generalfeedback_and_questionnote_when_present():
    xml = assemble_xml(
        _minimal_fields(general_feedback="<p>Nice work.</p>", question_note="note text"),
        question_title="q",
    )
    assert "<generalfeedback" in xml and "Nice work" in xml
    assert "<questionnote" in xml and "note text" in xml


def test_a_new_question_has_no_penalty_and_its_qtests_expect_none():
    """
    House rule (Michele, 2026-09-25): no penalty, ever. Until 2026-10-02 the
    assembler wrote no <penalty>, so STACK charged its default 0.1 on every
    wrong answer and the qtests expected 0.1. Now the question says 0, and
    every outcome below full marks — a wrong answer, a partial-credit true
    branch — expects penalty 0, derived from that same value.
    """
    fields = _minimal_fields(
        prt_spec="PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: ta1\nTRUESCORE: 1\nFALSENEXT: 1\nNODE 1:\nSANS: ans1\nTANS: ta2\nTRUESCORE: 0.5\nFALSESCORE: 0",
        qtest_spec=(
            "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt1: NODE0-T\n\n"
            "QTEST 2:\nINPUT ans1: ta2\nEXPECT prt1: NODE1-T\n\n"
            "QTEST 3:\nINPUT ans1: 0\nEXPECT prt1: NODE1-F"
        ),
    )
    xml = assemble_xml(fields, question_title="q")
    assert xml.count("<penalty>") == 1
    assert "<penalty>0</penalty>" in xml
    assert xml.count("<expectedpenalty>0.0000000</expectedpenalty>") == 3
    assert check_well_formed(xml) is None


def test_assemble_xml_can_leave_the_penalty_out_and_then_expects_stacks_default():
    """penalty=None is how the edit path's last-resort rebuild keeps a question that never had a <penalty>."""
    fields = _minimal_fields(qtest_spec="QTEST 1:\nINPUT ans1: 0\nEXPECT prt1: F")
    xml = assemble_xml(fields, question_title="q", penalty=None)
    assert "<penalty>" not in xml
    assert "<expectedpenalty>0.1000000</expectedpenalty>" in xml


def test_input_options_become_sibling_elements():
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", options={"forbidwords": "diff"})])
    xml = assemble_xml(fields, question_title="q")
    assert "<forbidwords>diff</forbidwords>" in xml


def test_forbidfloat_yes_is_normalized_to_the_literal_stack_expects():
    """
    Real bug, live-tested twice (2026-07-17): Author wrote "FORBIDFLOAT: yes"
    — a reasonable-looking English value — and the real STACK API rejected
    the resulting <forbidfloat>yes</forbidfloat> outright ("invalid bool
    value"). STACK's own merged questions in this project's bank all use
    "1"/"0" for this field, never "yes"/"no".
    """
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", options={"forbidfloat": "yes"})])
    xml = assemble_xml(fields, question_title="q")
    assert "<forbidfloat>1</forbidfloat>" in xml
    assert "<forbidfloat>yes</forbidfloat>" not in xml


def test_other_known_boolean_options_are_also_normalized():
    fields = _minimal_fields(inputs=[InputSpec(
        name="ans1", type="algebraic", tans="ta1",
        options={"mustverify": "no", "strictsyntax": "true", "showvalidation": "false"},
    )])
    xml = assemble_xml(fields, question_title="q")
    assert "<mustverify>0</mustverify>" in xml
    assert "<strictsyntax>1</strictsyntax>" in xml
    assert "<showvalidation>0</showvalidation>" in xml


def test_boolean_normalization_leaves_already_numeric_values_alone():
    """showvalidation:3 ("compact" mode) is a real, non-binary STACK value — must never be rewritten."""
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", options={"showvalidation": "3"})])
    xml = assemble_xml(fields, question_title="q")
    assert "<showvalidation>3</showvalidation>" in xml


def test_showvalidation_off_forces_mustverify_off():
    """
    Regression test, 2026-07-28: Moodle's own question-editing form rejects
    mustverify=Yes + showvalidation=No outright on import ("You cannot
    choose to require two step validation but not show the results of
    validation..."). STACK's own default for mustverify is Yes, and nothing
    upstream of the assembler ever set it explicitly, so every input where
    showvalidation was turned off (e.g. author.py's own MCQ instruction)
    silently inherited that conflicting default. Confirmed live against
    several recently-generated questions.
    """
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="radio", tans="ta1", options={"showvalidation": "0"})])
    xml = assemble_xml(fields, question_title="q")
    assert "<mustverify>0</mustverify>" in xml


def test_showvalidation_off_overrides_an_explicit_conflicting_mustverify():
    """An input that explicitly asks for the exact combination Moodle rejects still gets the safe pairing."""
    fields = _minimal_fields(inputs=[InputSpec(
        name="ans1", type="radio", tans="ta1",
        options={"showvalidation": "0", "mustverify": "1"},
    )])
    xml = assemble_xml(fields, question_title="q")
    assert "<mustverify>0</mustverify>" in xml
    assert "<mustverify>1</mustverify>" not in xml


def test_showvalidation_on_does_not_touch_mustverify():
    """No showvalidation:0 present at all — nothing here should invent a mustverify option that wasn't asked for."""
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1")])
    xml = assemble_xml(fields, question_title="q")
    assert "<mustverify>" not in xml


def test_showvalidation_compact_mode_does_not_force_mustverify_off():
    """showvalidation:3 ("compact") still shows something back — not the Yes/No-only conflict this guards against."""
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", options={"showvalidation": "3"})])
    xml = assemble_xml(fields, question_title="q")
    assert "<mustverify>" not in xml


def test_boolean_normalization_does_not_touch_unrelated_option_keys():
    """forbidwords isn't a boolean option — a value that happens to say "yes" must pass through untouched."""
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", options={"forbidwords": "yes"})])
    xml = assemble_xml(fields, question_title="q")
    assert "<forbidwords>yes</forbidwords>" in xml


def test_forbidfloat_defaults_to_0_for_float_tolerant_answertests():
    """
    Real bug, live-tested 2026-07-19 (dot_product_and_angle, PR #40): a
    `numerical` input with no `forbidfloat` set at all still rejected a
    genuine decimal answer ("floating point numbers... not allowed here")
    — STACK's own apparent default forbids floats, which directly fights
    the point of choosing a tolerance-based answer test like NumAbsolute.
    """
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="numerical", tans="1.5", answertest="NumAbsolute")])
    xml = assemble_xml(fields, question_title="q")
    assert "<forbidfloat>0</forbidfloat>" in xml


def test_forbidfloat_default_never_overrides_an_explicit_author_value():
    """If Author explicitly set forbidfloat, that choice always wins over the automatic default."""
    fields = _minimal_fields(inputs=[InputSpec(
        name="ans1", type="numerical", tans="1.5", answertest="NumAbsolute", options={"forbidfloat": "1"},
    )])
    xml = assemble_xml(fields, question_title="q")
    assert "<forbidfloat>1</forbidfloat>" in xml
    assert xml.count("<forbidfloat>") == 1


def test_forbidfloat_default_does_not_apply_to_exact_match_answertests():
    """AlgEquiv (an exact match) has no reason to default forbidfloat at all — leave STACK's own default alone."""
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", answertest="AlgEquiv")])
    xml = assemble_xml(fields, question_title="q")
    assert "<forbidfloat>" not in xml


def test_a_number_box_takes_decimals_when_the_question_wants_the_comma():
    """A question asking for "a comma as the decimal separator" refused 7,5: no float test grades it, so floats stayed forbidden (T23, 2026-12-29)."""
    box = InputSpec(name="ans1", type="numerical", tans="ta1", answertest="AlgEquiv")
    assert "<forbidfloat>0</forbidfloat>" in assemble_xml(_minimal_fields(inputs=[box], settings="DECIMALS: ,"), question_title="q")
    assert "<forbidfloat>" not in assemble_xml(_minimal_fields(inputs=[box]), question_title="q")


def test_allowedwords_key_is_normalized_to_the_literal_stack_expects():
    """
    Real bug, live-tested 2026-07-18: Author wrote "ALLOWEDWORDS: lam" —
    matching this project's own reference doc's prose label ("Allowed
    words") letter for letter — and the assembler passed it straight
    through as <allowedwords>lam</allowedwords>. STACK doesn't recognize
    that tag at all, so it was silently ignored rather than rejected: the
    real "Forbidden variable or constant: lam" error persisted completely
    unchanged even with the (mis-named) allow-list sitting right there in
    the XML. STACK's own merged questions in this project's bank use the
    literal tag <allowwords>.
    """
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", options={"allowedwords": "lam"})])
    xml = assemble_xml(fields, question_title="q")
    assert "<allowwords>lam</allowwords>" in xml
    assert "<allowedwords>" not in xml


def test_key_normalization_does_not_touch_the_correct_spelling():
    """allowwords, spelled correctly, must pass through unchanged."""
    fields = _minimal_fields(inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", options={"allowwords": "lam"})])
    xml = assemble_xml(fields, question_title="q")
    assert "<allowwords>lam</allowwords>" in xml


def test_questionvariables_with_bare_comparison_gets_cdata_wrapped():
    """The historical bug: a literal '<'/'>' in Maxima code is invalid XML unless CDATA-wrapped."""
    fields = _minimal_fields(question_variables="d: if sign_a>0 then 1 else 0;")
    xml = assemble_xml(fields, question_title="q")
    assert "<![CDATA[d: if sign_a>0 then 1 else 0;]]>" in xml


def test_plain_questionvariables_left_bare():
    """Don't add CDATA where nothing requires it — matches the pre-reshape minimal-XML style."""
    xml = assemble_xml(_minimal_fields(question_variables="ta1: 2;"), question_title="q")
    assert "<text>ta1: 2;</text>" in xml


def test_questiontext_with_markup_gets_cdata_wrapped_but_plain_note_does_not():
    """
    Two fields in the same document, only one of which needs CDATA — proves
    the wrapping decision is content-sniffed per field, not blanket-applied.
    """
    xml = assemble_xml(_minimal_fields(question_note="plain note, no markup"), question_title="q")
    assert "<![CDATA[<p>What is" in xml  # questiontext has real HTML markup
    assert "<text>plain note, no markup</text>" in xml  # questionnote has none


def test_ensure_cdata_wrapped_fixes_bare_comparison_in_feedbackvariables():
    """
    The exact real historical failure location (PROJECT_LOG.md, 2026-07-16):
    a bare comparison inside a PRT node's <feedbackvariables>. Kept as a
    direct unit test of ensure_cdata_wrapped() itself (not via assemble_xml)
    — build_prt_xml() (agents/prt_qtest_format.py) doesn't CDATA-wrap
    feedbackvariables/feedback content as it builds it, relying on this
    same pass to do it once, over the whole document, same as every other
    field — so this check must keep working regardless of where the raw
    content came from.
    """
    xml = "<feedbackvariables><text>d: sign_a>0;</text></feedbackvariables>"
    fixed = ensure_cdata_wrapped(xml)
    assert "<text><![CDATA[d: sign_a>0;]]></text>" in fixed


def test_ensure_cdata_wrapped_fixes_bare_comparison_in_qtest_value():
    """The other exact real historical failure location: a qtest <value>."""
    xml = "<testinput><name>ans1</name><value>mod(x,3)>1</value></testinput>"
    fixed = ensure_cdata_wrapped(xml)
    assert "<value><![CDATA[mod(x,3)>1]]></value>" in fixed


def test_ensure_cdata_wrapped_is_idempotent_on_already_wrapped_content():
    xml = "<text><![CDATA[<p>already fine</p>]]></text>"
    assert ensure_cdata_wrapped(xml) == xml


def test_ensure_cdata_wrapped_leaves_plain_content_bare():
    xml = "<text>ta1: 2;</text><value>5</value>"
    assert ensure_cdata_wrapped(xml) == xml


def test_full_assembly_with_a_bare_comparison_in_feedbackvariables_gets_auto_fixed():
    """
    End-to-end: assemble_xml() runs ensure_cdata_wrapped() as its last
    step, so a bare Maxima comparison in Reviewer's own FEEDBACKVARIABLES
    (compact spec, not XML — see agents/prt_qtest_format.py) still comes
    out correctly CDATA-wrapped in the final document.
    """
    fields = _minimal_fields(
        prt_spec="PRT prt1:\nFEEDBACKVARIABLES:\nd: sign_a>0;\nNODE 0:\nSANS: ans1\nTANS: ta1",
    )
    xml = assemble_xml(fields, question_title="q")
    assert "<text><![CDATA[d: sign_a>0;]]></text>" in xml
    assert "does not appear" not in xml  # sanity: no stray artifact of a failed substitution


def test_ensure_cdata_wrapped_fixes_bare_comparison_in_prt_node_sans():
    """
    Confirmed live 2026-07-23: unlike <feedbackvariables>/<truefeedback>/
    <falsefeedback>, which wrap their content in a nested <text> (and so
    were already covered by the text|value alternation), a PRT node's
    <sans>/<tans> (agents/prt_qtest_format.py's _build_node_xml) hold a bare
    Maxima expression with NO <text> wrapper — so a routine PRT comparison
    like `is(abs(ans1-se_true)<=0.01*se_true)` produced invalid, un-CDATA'd
    XML that this safety net didn't catch at all, every single time (not
    intermittently), for any PRT using a comparison operator. Cost a whole
    live build round (3 wasted Reviewer self-fix attempts against the same
    parse error, none of which touched the real cause) before this was
    traced and fixed.
    """
    xml = "<node><sans>is(abs(ans1-se_true)<=0.01*se_true)</sans><tans>true</tans></node>"
    fixed = ensure_cdata_wrapped(xml)
    assert "<sans><![CDATA[is(abs(ans1-se_true)<=0.01*se_true)]]></sans>" in fixed


def test_ensure_cdata_wrapped_fixes_bare_comparison_in_input_level_tans():
    """The other bare-element location: an INPUT's own <tans> (question_assembler.py's _input_block)."""
    xml = "<input><name>ans1</name><tans>mu>12</tans></input>"
    fixed = ensure_cdata_wrapped(xml)
    assert "<tans><![CDATA[mu>12]]></tans>" in fixed


def test_full_assembly_with_a_bare_comparison_in_prt_sans_gets_auto_fixed():
    """
    End-to-end version of the sans/tans gap above: a PRT node whose SANS is
    a real, ordinary comparison (not a hand-crafted XML fragment) must come
    out of assemble_xml() already well-formed, not just fixable by the
    lower-level ensure_cdata_wrapped() unit test.
    """
    fields = _minimal_fields(
        prt_spec="PRT prt1:\nNODE 0:\nSANS: is(abs(ans1-2)<=0.01)\nTANS: true",
    )
    xml = assemble_xml(fields, question_title="q")
    assert "<sans><![CDATA[is(abs(ans1-2)<=0.01)]]></sans>" in xml
    assert check_well_formed(xml) is None


# --- check_well_formed() — catches a malformed hand-written PRT/QTEST fragment before the STACK API has to ---

def test_well_formed_xml_passes():
    xml = assemble_xml(_minimal_fields(), question_title="q")
    assert check_well_formed(xml) is None


def test_a_doubled_cdata_close_is_caught():
    """
    Regression test for a real bug found live (2026-07-21, DeepSeek V4 Pro):
    a Reviewer self-fix closed a PRT's <falsefeedback> CDATA/text block as
    `]]><![CDATA[></text>` instead of `]]></text>` — an extra, spurious
    re-opened CDATA section. This exact bug class is no longer reachable
    through the real pipeline at all (2026-07-22: Reviewer writes the
    compact spec, agents/prt_qtest_format.py builds the actual XML — there
    is no hand-typed closing tag left to get wrong), but check_well_formed()
    itself is kept as defense-in-depth (see agents/question_assembler.py's
    own docstring) and must still correctly flag this shape if it's ever
    handed genuinely malformed XML from anywhere. Tested directly against
    the function rather than through assemble_xml()/fields, since that path
    can no longer produce this string.
    """
    malformed_xml = (
        '<?xml version="1.0"?><quiz><question type="stack">'
        "<prt><name>prt1</name><node><name>0</name>"
        '<falsefeedback format="html">'
        "<text><![CDATA[<p>Not quite.</p>]]><![CDATA[></text>"
        "</falsefeedback></node></prt>"
        "</question></quiz>"
    )
    error = check_well_formed(malformed_xml)
    assert error is not None
    assert "Not well-formed XML" in error


def test_an_unclosed_tag_is_caught():
    """The general case, not just the one CDATA-specific example above — any malformed XML must be caught."""
    assert check_well_formed("<prt><name>prt1</name><node><name>0</name>") is not None


def test_well_formed_xml_with_a_multi_node_prt_still_passes():
    """A REAL, more complex PRT (branching, feedback) must not be flagged — this check must never cry wolf."""
    fields = _minimal_fields(
        prt_spec=(
            "PRT prt1:\n"
            "NODE 0:\nSANS: ans1\nTANS: ta1\nTRUESCORE: 1\nFALSENEXT: 1\n"
            "NODE 1:\nTANS: ta2\nTRUESCORE: 0\nFALSESCORE: 0\nTRUEFEEDBACK: <p>Close, but check again.</p>"
        ),
    )
    xml = assemble_xml(fields, question_title="q")
    assert check_well_formed(xml) is None


# === Any answer test (issue #24, 2026-10-19) ===================================

def test_an_input_a_numerical_node_grades_accepts_decimals_whatever_its_answertest():
    """
    The Author leaves an input's ANSWERTEST at AlgEquiv and puts NumSigFigs on
    the PRT node. Read from the input alone, forbidfloat stayed at STACK's
    default and the input refused the very decimal the node checks; the
    node's test now counts too.
    """
    fields = _minimal_fields(
        inputs=[InputSpec(name="ans1", type="numerical", tans="ta1")],
        prt_spec="PRT prt1:\nNODE 0:\nTEST: NumSigFigs\nTESTOPTIONS: 3\nSANS: ans1\nTANS: ta1",
    )
    xml = assemble_xml(fields, question_title="q")
    assert "<forbidfloat>0</forbidfloat>" in xml
    assert "<answertest>NumSigFigs</answertest>" in xml and "<testoptions>3</testoptions>" in xml


def test_an_input_graded_only_by_a_flag_keeps_stacks_float_default():
    """A flag node grades the flag, not the input: nothing to loosen."""
    fields = _minimal_fields(prt_spec=(
        "PRT prt1:\nFEEDBACKVARIABLES: ok: is(abs(ans1-ta1)<0.1);\nNODE 0:\nSANS: ok\nTANS: true"
    ))
    assert "<forbidfloat>" not in assemble_xml(fields, question_title="q")


def test_a_typed_input_inserts_stars_for_implied_multiplication_unless_the_author_says():
    """Live batch tests 2026-10-22/23: with Moodle's default (0), "3n+2" and "-4x-23" were refused as invalid."""
    from agents.question_assembler import _input_block
    from agents.author_fields import InputSpec
    assert "<insertstars>1</insertstars>" in _input_block(InputSpec(name="ans1", type="algebraic", tans="3*n+2"))
    assert "<insertstars>0</insertstars>" in _input_block(
        InputSpec(name="ans1", type="algebraic", tans="3*n+2", options={"insertstars": "0"})), "the Author's choice wins"
    assert "insertstars" not in _input_block(InputSpec(name="ans1", type="numerical", tans="7.5"))
    for chosen in ({}, {"insertstars": "1"}):   # "24 km/h" and "24km/h", both (T54, 2026-12-30)
        assert "<insertstars>4</insertstars>" in _input_block(InputSpec(name="ans1", type="units", tans="24*km/h", options=chosen))
    assert "insertstars" not in _input_block(InputSpec(name="ans1", type="checkbox", tans="[1]"))


def test_correct_is_said_once_unless_the_question_chose_its_own_words():
    """Blind testers, 2026-12-28: "Correct answer, well done." and, right under it, "Correct."."""
    def told(words, settings="", style=""):
        fields = _minimal_fields(settings=settings, prt_spec=f"PRT prt1:\n{style}NODE 0:\nSANS: ans1\nTANS: ta1\nTRUEFEEDBACK: {words}")
        return assemble_xml(fields, question_title="q")
    for words in ("<p>Correct.</p>", "<p>Correct, well done!</p>", "That's right."):
        assert words not in told(words), words
    assert "Correct: the slope is 3." in told("<p>Correct: the slope is 3.</p>")
    assert "<p>Correct.</p>" in told("<p>Correct.</p>", settings="PRTCORRECT:")
    assert "<p>Correct.</p>" in told("<p>Correct.</p>", style="FEEDBACKSTYLE: 0\n")


def test_a_value_with_its_unit_in_an_algebraic_box_is_typed_as_people_do():
    """"31.6 m/s" was refused for its space, and the text told the student to leave it out (T54, 2026-12-31)."""
    from agents.question_assembler import answers_with_a_unit, _input_block
    text, given = "<p>Give the speed with its unit.</p>", "d: 100*rand(5);\nt: 7;\nta_num: d/t;\nta1: ta_num*m/s;"
    assert answers_with_a_unit("ta1", given, text) and answers_with_a_unit("ta_num*m/s^2", given, text) and answers_with_a_unit("5*(km/h)", "", text)
    assert not answers_with_a_unit("ta1", given, "<p>Simplify.</p>"), "letters, unless the question speaks of units"
    assert not answers_with_a_unit("2*m", "m: rand(5)+1;", text) and not answers_with_a_unit("3*x", "", text)
    third = "d: 900;\nt: 40;\nvd: if d/t<10 then 1 else float(round(10*d/t)/10);\nta1: stackunits(vd, m/s);"
    assert answers_with_a_unit("ta1", third, "<p>Find her speed.</p>") and answers_with_a_unit("stackunits(round(3.2), km/h)", "", "")
    block = _input_block(InputSpec(name="ans1", type="algebraic", tans="ta1", options={"insertstars": "1"}), with_unit=True)
    assert "<insertstars>4</insertstars>" in block and "<forbidfloat>0</forbidfloat>" in block
