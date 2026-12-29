"""
Tests for agents/question_views.py — rendering the lean, judgment-only
PRT/QTEST spec from a parsed QuestionModel, and the faithfulness self-check
that decides when that spec is safe to offer as editable (Option B, lean spec
+ splice-preserved plumbing — see that module's docstring, 2026-07-26).

The two properties under test: (1) the rendered spec drops plumbing (score
mode, quiet, ...) but keeps every judgment field; (2) the faithfulness check
says YES for a PRT/qtest whose judgment round-trips, and NO (fall back to
read-only) for one it can't represent — never dropping anything either way.
"""

import os

from agents.question_model import parse_question_xml
from agents.prt_qtest_format import parse_prt_spec
from agents.question_views import (
    prt_spec_is_faithful,
    prt_spec_view,
    qtest_spec_is_faithful,
    render_prt_spec_body,
    render_qtest_spec,
)


def _example(*parts) -> str:
    path = os.path.join(os.path.dirname(__file__), "..", "reference", "examples", *parts)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _prt(model, name):
    return next(p for p in model.prts if p.name == name)


# --- A compact question's missing scores are written out (2026-10-20) ----


def test_a_compact_prt_renders_with_stacks_default_scores_written_and_still_builds():
    """
    127 bank PRTs leave <truescore>/<falsescore> out (compact XML). Since
    2026-10-20 a branch ending a multi-node tree must state its score, so
    their rendered spec writes STACK's defaults (what make_import_safe()
    writes too); without that, every edit to them would be refused.
    """
    from agents.prt_qtest_format import expand_prt_qtest_spec
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack"><name><text>q</text></name>
<questiontext format="html"><text>[[input:ans1]] [[feedback:prt_ans1]]</text></questiontext>
<questionvariables><text>ta1:2;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
<prt><name>prt_ans1</name>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta1</tans>
<falsenextnode>1</falsenextnode></node>
<node><name>1</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>0</tans></node>
</prt></question></quiz>"""
    body = render_prt_spec_body(_prt(parse_question_xml(xml), "prt_ans1"))
    assert body.count("TRUESCORE: 1") == 2 and "FALSESCORE: 0" in body
    expand_prt_qtest_spec("PRT prt_ans1:\n" + body, "")   # buildable: an edit isn't blocked


# --- Rendering omits defaults, keeps judgment ----------------------------


def test_render_omits_algequiv_test():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    body = render_prt_spec_body(_prt(model, "prt1"))
    # AlgEquiv is the default, so TEST is omitted.
    assert "TEST:" not in body
    assert "TANS: ta" in body
    # This PRT is named "prt1", not "prt_ans1", so the derived-input shortcut
    # doesn't apply and SANS must be written explicitly (never silently dropped).
    assert "SANS: ans1" in body
    # The one bit of real judgment — the false feedback — is kept.
    assert "FALSEFEEDBACK:" in body


def test_render_keeps_non_default_sans_and_feedback_variables():
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    body = render_prt_spec_body(_prt(model, "prt1"))
    assert "SANS: prop_test" in body      # sans != the input the PRT name implies
    assert "FEEDBACKVARIABLES:" in body
    assert "prop_test:" in body           # the actual Maxima came through


def test_render_shows_non_default_score_modes_with_scores_and_branch_feedback():
    # prt2 carries score MODE (+/-). Until 2026-09-29 the lean spec hid it; now
    # every Moodle setting that isn't at STACK's default is shown (a
    # Moodle-made question must be fully visible), and "=" stays hidden.
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    body = render_prt_spec_body(_prt(model, "prt2"))
    assert "TRUESCOREMODE: +" in body
    assert "FALSESCOREMODE: -" in body
    assert "SCOREMODE: =" not in body
    assert "TRUENEXT: 2" in body
    assert "FALSENEXT: 1" in body
    assert "FALSESCORE: 0" in body
    assert "incorrect even when compared" in body  # branch feedback survives


# --- Faithfulness: the rendered spec really round-trips ------------------


def test_faithful_prts_report_faithful_and_yield_an_editable_view():
    for example in (
        ("on-demand", "quadratic_factoring.xml"),
        ("on-demand", "find_subspaces_prt_example.xml"),
    ):
        model = parse_question_xml(_example(*example))
        for prt in model.prts:
            assert prt_spec_is_faithful(prt), f"{example} / {prt.name} should be faithful"
            assert prt_spec_view(prt) is not None


def test_rendered_spec_parses_back_to_the_same_judgment():
    # The rendered body must be readable by the very parser agents use.
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    prt2 = _prt(model, "prt2")
    parsed = parse_prt_spec("prt2", render_prt_spec_body(prt2))
    assert len(parsed.nodes) == 3
    assert parsed.nodes[0].truenext == 2
    assert parsed.nodes[0].falsenext == 1


def test_a_stop_next_node_of_minus_one_is_omitted_and_still_faithful():
    # STACK writes <falsenextnode>-1</falsenextnode> to mean "stop"; the lean
    # spec represents stop by OMITTING the line. Regression for a real gap the
    # faithfulness check caught on a bank question (2026-07-26): "-1" isn't a
    # plain node index, so emitting "FALSENEXT: -1" used to make the spec
    # unparseable and the whole PRT wrongly read-only.
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
<prt><name>prt_ans1</name>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>a</tans>
<truenextnode>1</truenextnode><trueanswernote>prt_ans1-1-T</trueanswernote>
<falsenextnode>-1</falsenextnode><falseanswernote>prt_ans1-1-F</falseanswernote></node>
<node><name>1</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>a</tans>
<trueanswernote>prt_ans1-2-T</trueanswernote><falseanswernote>prt_ans1-2-F</falseanswernote></node>
</prt>
</question></quiz>"""
    prt = parse_question_xml(xml).prts[0]
    body = render_prt_spec_body(prt)
    assert "TRUENEXT: 1" in body      # a real forward reference is kept
    assert "-1" not in body           # the "stop" sentinel is omitted, not emitted
    assert prt_spec_is_faithful(prt)  # ...and it round-trips


def test_a_prt_whose_feedback_collides_with_spec_grammar_is_not_faithful():
    # Feedback text that itself looks like a spec key line ("TANS: ...") would
    # corrupt a re-parse — the faithfulness check must catch this and fall back
    # rather than silently mangle the PRT.
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
<prt><name>prt_ans1</name>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>a</tans>
<falseanswernote>prt_ans1-1-F</falseanswernote>
<falsefeedback format="html"><text>TANS: this line hijacks the grammar
NODE 0: and so does this</text></falsefeedback>
</node></prt>
</question></quiz>"""
    model = parse_question_xml(xml)
    prt = model.prts[0]
    assert prt_spec_is_faithful(prt) is False
    assert prt_spec_view(prt) is None


# --- qtest rendering + faithfulness --------------------------------------


def test_render_qtest_uses_node_refs_and_omits_default_scores():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    # Case 1 is a "correct" case — default T score/penalty, so no overrides.
    spec1 = render_qtest_spec(1, model.qtests[0])
    assert "INPUT ans1: ta" in spec1
    assert "EXPECT prt1: NODE0-T" in spec1
    assert "SCORE=" not in spec1
    # Case 2 is a "wrong" case — default F score/penalty, still no overrides.
    spec2 = render_qtest_spec(2, model.qtests[1])
    assert "EXPECT prt1: NODE0-F" in spec2


def test_a_wrong_answer_shows_penalty_only_where_it_differs_from_the_questions_own():
    """
    Since 2026-10-02 a new question has <penalty>0</penalty> (Michele's house
    rule), so its wrong-answer qtest expects penalty 0. Compared against the
    old fixed default (0.1) that read as a PENALTY=0 override on every such
    qtest; compared against the question's own penalty, it reads as plain
    NODE0-F — and a 0.1 expectation in that question is the one that stands out.
    """
    xml = """<quiz><question type="stack"><name><text>q</text></name>
<questiontext format="html"><text>[[input:ans1]]</text></questiontext>
<penalty>0</penalty>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
<prt><name>prt1</name><node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>a</tans>
<trueanswernote>prt1-1-T</trueanswernote><falseanswernote>prt1-1-F</falseanswernote></node></prt>
<qtest><testcase>1</testcase><testinput><name>ans1</name><value>b</value></testinput>
<expected><name>prt1</name><expectedscore>0.0000000</expectedscore>
<expectedpenalty>0.0000000</expectedpenalty><expectedanswernote>prt1-1-F</expectedanswernote></expected></qtest>
</question></quiz>"""
    model = parse_question_xml(xml)
    qtest = model.qtests[0]
    assert render_qtest_spec(1, qtest, model.prts, question_penalty="0.0000000").endswith("EXPECT prt1: NODE0-F")
    assert qtest_spec_is_faithful(1, qtest, model.prts, question_penalty="0.0000000")
    # The same expectation in a question charging STACK's 0.1 really is an override, and survives as one.
    assert render_qtest_spec(1, qtest, model.prts, question_penalty="0.1000000").endswith("NODE0-F PENALTY=0.0000000")
    assert qtest_spec_is_faithful(1, qtest, model.prts, question_penalty="0.1000000")


def test_qtests_from_a_real_question_are_faithful():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    for i, qtest in enumerate(model.qtests, start=1):
        assert qtest_spec_is_faithful(i, qtest)


def test_a_qtest_with_a_note_of_its_own_is_written_whole():
    # An imported answer note that doesn't follow <prt>-<n>-<T|F> can't become a
    # NODE ref: since 2026-12-29 it is kept as written, with its marks (before, the question couldn't be edited).
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
<prt><name>prt1</name><node><name>0</name><answertest>AlgEquiv</answertest>
<sans>ans1</sans><tans>a</tans><trueanswernote>my-custom-note</trueanswernote></node></prt>
<qtest><testcase>1</testcase>
<testinput><name>ans1</name><value>a</value></testinput>
<expected><name>prt1</name><expectedscore>1.0000000</expectedscore>
<expectedpenalty>0.0000000</expectedpenalty><expectedanswernote>my-custom-note</expectedanswernote></expected>
</qtest>
</question></quiz>"""
    model = parse_question_xml(xml)
    whole = "EXPECT prt1: NOTE=my-custom-note SCORE=1.0000000 PENALTY=0.0000000"
    assert render_qtest_spec(1, model.qtests[0]).endswith(whole)
    assert qtest_spec_is_faithful(1, model.qtests[0]) is True
    # Since 2026-09-29, given the PRTs (as the fields view always does), the
    # note is read as the branch that carries it, and written back the same.
    assert render_qtest_spec(1, model.qtests[0], model.prts).endswith("EXPECT prt1: NODE0-T")
    assert qtest_spec_is_faithful(1, model.qtests[0], model.prts) is True
    # A note that no branch of the PRT carries is written whole too, and so is a route of several nodes.
    orphan = parse_question_xml(xml.replace("<trueanswernote>my-custom-note</trueanswernote>", ""))
    assert render_qtest_spec(1, orphan.qtests[0], orphan.prts).endswith(whole)
    route = parse_question_xml(xml.replace("<expectedanswernote>my-custom-note<", "<expectedanswernote>[ prt1-1-F | prt1-2-T ]<"))
    assert "NOTE=[ prt1-1-F | prt1-2-T ] SCORE=" in render_qtest_spec(1, route.qtests[0], route.prts)
    assert qtest_spec_is_faithful(1, route.qtests[0], route.prts) is True
    # An empty one too.
    empty = parse_question_xml(xml.replace("<expectedanswernote>my-custom-note<", "<expectedanswernote><"))
    assert qtest_spec_is_faithful(1, empty.qtests[0]) is True


def test_a_shared_custom_note_is_read_as_the_branch_where_the_tree_stops():
    """Test bank's cubic_critical_points: 'prt1-pass' is node 0's false note (it routes on) AND node 1's true note (it stops)."""
    xml = """<quiz><question type="stack"><name><text>q</text></name>
<questiontext format="html"><text>[[input:ans1]]</text></questiontext>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
<prt><name>prt1</name>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>a</tans>
<truenextnode>-1</truenextnode><trueanswernote>prt1-1-T</trueanswernote>
<falsenextnode>1</falsenextnode><falseanswernote>prt1-pass</falseanswernote></node>
<node><name>1</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>b</tans>
<truenextnode>-1</truenextnode><trueanswernote>prt1-pass</trueanswernote>
<falsenextnode>-1</falsenextnode><falseanswernote>prt1-2-F</falseanswernote></node></prt>
<qtest><testcase>1</testcase><testinput><name>ans1</name><value>b</value></testinput>
<expected><name>prt1</name><expectedscore>1.0000000</expectedscore>
<expectedpenalty>0.0000000</expectedpenalty><expectedanswernote>prt1-pass</expectedanswernote></expected></qtest>
</question></quiz>"""
    model = parse_question_xml(xml)
    assert render_qtest_spec(1, model.qtests[0], model.prts).endswith("EXPECT prt1: NODE1-T")
    assert qtest_spec_is_faithful(1, model.qtests[0], model.prts) is True


def test_a_prt_whose_nodes_are_numbered_out_of_order_is_editable_and_round_trips():
    """
    Regression (2026-09-29): nine MOOC questions have nodes named 0, 4,
    1, 2, 3 (a node inserted later keeps its number, as Moodle allows) and
    were refused as "not representable". They now read with their own
    numbers, and routing by number survives the round-trip.
    """
    xml = """<quiz><question type="stack"><name><text>q</text></name>
<questiontext format="html"><text>[[input:ans1]] [[validation:ans1]]</text></questiontext>
<input><name>ans1</name><type>algebraic</type><tans>ta</tans></input>
<prt><name>prt_ans1</name>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta</tans>
<truenextnode>-1</truenextnode><falsenextnode>4</falsenextnode></node>
<node><name>4</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>-ta</tans>
<truenextnode>1</truenextnode><falsenextnode>-1</falsenextnode></node>
<node><name>1</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>0</tans>
<truenextnode>-1</truenextnode><falsenextnode>-1</falsenextnode></node>
</prt></question></quiz>"""
    prt = _prt(parse_question_xml(xml), "prt_ans1")
    assert prt_spec_is_faithful(prt)
    body = render_prt_spec_body(prt)
    assert "NODE 4:" in body and "FALSENEXT: 4" in body and "TRUENEXT: 1" in body
    assert [n.name for n in parse_prt_spec("prt_ans1", body).nodes] == [0, 4, 1]


def _question_with_one_expectation(score: str, penalty: str, note: str) -> str:
    return f"""<quiz><question type="stack"><name><text>q</text></name>
<questiontext format="html"><text>[[input:ans1]]</text></questiontext>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
<prt><name>prt1</name><node><name>0</name><answertest>AlgEquiv</answertest>
<sans>ans1</sans><tans>a</tans></node></prt>
<qtest><testcase>1</testcase><testinput><name>ans1</name><value>RAW:x+</value></testinput>
<expected><name>prt1</name><expectedscore>{score}</expectedscore>
<expectedpenalty>{penalty}</expectedpenalty><expectedanswernote>{note}</expectedanswernote></expected></qtest>
</question></quiz>"""


def test_an_invalid_input_test_and_a_bail_test_are_editable():
    """
    Michele, 2026-10-14: the user must be able to edit every test. A NULL
    test (the input rejects the value) and a BAIL test used to be kept
    as-is, out of the editor; both now read back as their EXPECT word and
    round-trip unchanged (issue #9).
    """
    null = parse_question_xml(_question_with_one_expectation("", "", "NULL"))
    assert render_qtest_spec(1, null.qtests[0], null.prts).endswith("EXPECT prt1: NULL")
    assert qtest_spec_is_faithful(1, null.qtests[0], null.prts) is True
    bail = parse_question_xml(_question_with_one_expectation("0.0000000", "0.0000000", "prt1-bail"))
    assert render_qtest_spec(1, bail.qtests[0], bail.prts).endswith("EXPECT prt1: BAIL")
    assert qtest_spec_is_faithful(1, bail.qtests[0], bail.prts) is True


def test_an_old_null_test_with_score_zero_is_kept_as_written():
    """The 2026-07-31 form (NULL with score 0) never passed; rewriting it would change it, so it is preserved, not offered as a form."""
    old = parse_question_xml(_question_with_one_expectation("0", "0", "NULL"))
    assert qtest_spec_is_faithful(1, old.qtests[0], old.prts) is False
