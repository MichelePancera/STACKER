"""
agents/moodle_import_defaults.py — writing out, before a Moodle import, every
XML element Moodle's importer would otherwise fill in with a value of its
own (version- or site-dependent) choosing.

Every case here is a real 2026-08-26 import failure or the guard against its
repeat: STACK 4.11.1 turned every missing <falsescore> into 1, and a dropdown
with showvalidation off but no mustverify became a question Moodle's editor
refused to open. See the module docstring and PROJECT_LOG.md.
"""
import re

from agents.moodle_import_defaults import make_import_safe

# A compact bank-style question: nothing at STACK's default is written.
COMPACT = """<quiz>
<question type="stack">
<name><text>Q</text></name>
<input>
<name>ans1</name>
<type>algebraic</type>
<tans>ta1</tans>
<boxsize>16</boxsize>
</input>
<input>
<name>ans_cc</name>
<type>dropdown</type>
<tans>cc_opts</tans>
<showvalidation>0</showvalidation>
</input>
<prt>
  <name>prt_ans1</name>
  <feedbackvariables>
    <text>ok: is(ans1 = ta1);</text>
  </feedbackvariables>
  <node>
    <name>0</name>
    <answertest>AlgEquiv</answertest>
    <sans>ok</sans>
    <tans>true</tans>
    <truescoremode>=</truescoremode>
    <truescore>0.5</truescore>
    <trueanswernote>prt_ans1-1-T</trueanswernote>
    <falseanswernote>prt_ans1-1-F</falseanswernote>
  </node>
</prt>
<prt>
  <name>prt_cc</name>
  <value>0.25</value>
  <node>
    <name>0</name>
    <answertest>AlgEquiv</answertest>
    <sans>ans_cc</sans>
    <tans>cc_ans</tans>
    <trueanswernote>prt_cc-1-T</trueanswernote>
    <falseanswernote>prt_cc-1-F</falseanswernote>
  </node>
</prt>
<qtest>
  <testcase>1</testcase>
  <testinput>
    <name>ans1</name>
    <value>ta1</value>
  </testinput>
  <expected>
    <name>prt_ans1</name>
    <expectedscore>1.0000000</expectedscore>
    <expectedpenalty>0.0000000</expectedpenalty>
    <expectedanswernote>prt_ans1-1-T</expectedanswernote>
  </expected>
</qtest>
</question>
</quiz>
"""


def _node(xml: str, prt_name: str) -> str:
    prt = re.search(rf"<prt>\s*<name>{prt_name}</name>.*?</prt>", xml, re.DOTALL).group(0)
    return re.search(r"<node>.*?</node>", prt, re.DOTALL).group(0)


def _input(xml: str, name: str) -> str:
    return re.search(rf"<input>\s*<name>{name}</name>.*?</input>", xml, re.DOTALL).group(0)


def test_a_missing_falsescore_is_written_as_zero_with_absolute_mode():
    """The 2026-08-26 failure itself: STACK 4.11.1 imports a missing <falsescore> as 1."""
    node = _node(make_import_safe(COMPACT), "prt_ans1")
    assert "<falsescoremode>=</falsescoremode>\n    <falsescore>0</falsescore>" in node


def test_a_missing_truescore_is_written_as_one_with_absolute_mode():
    node = _node(make_import_safe(COMPACT), "prt_cc")
    assert "<truescoremode>=</truescoremode>\n    <truescore>1</truescore>" in node
    assert "<falsescoremode>=</falsescoremode>\n    <falsescore>0</falsescore>" in node


def test_an_explicit_score_keeps_its_value_and_gains_nothing_but_the_missing_pieces():
    node = _node(make_import_safe(COMPACT), "prt_ans1")
    assert node.count("<truescore>") == 1
    assert "<truescore>0.5</truescore>" in node
    assert node.count("<truescoremode>") == 1


def test_next_nodes_and_quiet_are_made_explicit_too():
    node = _node(make_import_safe(COMPACT), "prt_ans1")
    assert "<quiet>0</quiet>" in node
    assert "<truenextnode>-1</truenextnode>" in node
    assert "<falsenextnode>-1</falsenextnode>" in node


def test_an_existing_additive_score_mode_is_never_rewritten():
    """U07.11 grades additively ("+0.5" true / "-0" false) — an explicit mode is the author's choice."""
    additive = COMPACT.replace(
        "<truescoremode>=</truescoremode>\n    <truescore>0.5</truescore>",
        "<truescoremode>+</truescoremode>\n    <truescore>0.5</truescore>\n"
        "    <falsescoremode>-</falsescoremode>\n    <falsescore>0</falsescore>",
    )
    node = _node(make_import_safe(additive), "prt_ans1")
    assert "<truescoremode>+</truescoremode>" in node
    assert "<falsescoremode>-</falsescoremode>" in node
    assert node.count("<falsescore>") == 1


def test_showvalidation_off_gets_mustverify_off():
    """The second 2026-08-26 failure: Moodle's editor refuses mustverify=1 with showvalidation=0."""
    inp = _input(make_import_safe(COMPACT), "ans_cc")
    assert "<mustverify>0</mustverify>" in inp
    assert "<showvalidation>0</showvalidation>" in inp


def test_showvalidation_off_overrides_an_explicit_conflicting_mustverify():
    conflicting = COMPACT.replace(
        "<showvalidation>0</showvalidation>",
        "<mustverify>1</mustverify>\n<showvalidation>0</showvalidation>",
    )
    inp = _input(make_import_safe(conflicting), "ans_cc")
    assert inp.count("<mustverify>") == 1
    assert "<mustverify>0</mustverify>" in inp


def test_an_ordinary_input_gets_every_flag_at_its_stock_value():
    inp = _input(make_import_safe(COMPACT), "ans1")
    for tag, value in [("mustverify", "1"), ("showvalidation", "1"), ("forbidfloat", "1"),
                       ("insertstars", "0"), ("strictsyntax", "1"), ("requirelowestterms", "0"),
                       ("checkanswertype", "0"), ("syntaxattribute", "0")]:
        assert f"<{tag}>{value}</{tag}>" in inp, tag
    assert "<boxsize>16</boxsize>" in inp          # the explicit value survives…
    assert inp.count("<boxsize>") == 1              # …and is not duplicated


def test_prt_headers_get_value_autosimplify_feedbackstyle():
    xml = make_import_safe(COMPACT)
    prt = re.search(r"<prt>\s*<name>prt_ans1</name>.*?</prt>", xml, re.DOTALL).group(0)
    assert "<value>1</value>" in prt
    assert "<autosimplify>1</autosimplify>" in prt
    assert "<feedbackstyle>1</feedbackstyle>" in prt
    cc = re.search(r"<prt>\s*<name>prt_cc</name>.*?</prt>", xml, re.DOTALL).group(0)
    assert "<value>0.25</value>" in cc and cc.count("<value>") == 1


def test_question_tests_are_left_alone():
    """A qtest's <testinput> carries a <value> too — it must not be mistaken for a PRT header."""
    before = re.search(r"<qtest>.*?</qtest>", COMPACT, re.DOTALL).group(0)
    after = re.search(r"<qtest>.*?</qtest>", make_import_safe(COMPACT), re.DOTALL).group(0)
    assert before == after


def test_penalties_are_not_invented():
    """An absent penalty imports as "empty" = the question's default penalty; the tests were written against that."""
    xml = make_import_safe(COMPACT)
    assert "<truepenalty>" not in xml
    assert "<falsepenalty>" not in xml


def test_idempotent():
    once = make_import_safe(COMPACT)
    assert make_import_safe(once) == once


def test_crlf_line_endings_survive():
    crlf = COMPACT.replace("\n", "\r\n")
    out = make_import_safe(crlf)
    assert "\r\n" in out and "\n" not in out.replace("\r\n", "")
    assert "<falsescore>0</falsescore>" in out


def test_an_already_explicit_file_is_returned_unchanged():
    explicit = make_import_safe(COMPACT)
    assert make_import_safe(explicit) == explicit


def test_a_prt_written_on_one_line_still_gets_its_header_settings():
    """
    2026-09-25: a PRT with no line break after its <name> came back WITHOUT
    value/autosimplify/feedbackstyle, silently. The new pre-commit hook
    caught it by refusing a question this function had just expanded.
    """
    one_line = "".join(line.strip() for line in COMPACT.splitlines())
    out = make_import_safe(one_line)
    for prt in re.findall(r"<prt>.*?</prt>", out, re.DOTALL):
        for tag in ("value", "autosimplify", "feedbackstyle"):
            assert f"<{tag}>" in prt, (tag, prt[:80])
    assert make_import_safe(out) == out


# --- <specificfeedback> (2026-10-02) -----------------------------------------

def _with_questiontext(text: str, prt_name: str = "prt_ans1") -> str:
    """COMPACT with a question text and its first PRT renamed, plus a question note to anchor on."""
    xml = COMPACT.replace("<name><text>Q</text></name>",
                          f"<name><text>Q</text></name>\n<questiontext format=\"html\">\n<text><![CDATA[{text}]]></text>\n</questiontext>")
    xml = xml.replace("<qtest>", "<questionnote>\n  <text></text>\n</questionnote>\n<qtest>", 1)
    return xml.replace("<name>prt_ans1</name>", f"<name>{prt_name}</name>")


def test_a_missing_specificfeedback_is_written_out_blank():
    """
    The 2026-10-02 UI run: with no <specificfeedback>, Moodle's importer and
    the STACK-API both insert [[feedback:prt1]], which names no PRT here (on
    a [[lang]] question the API then skipped every test). Written out blank,
    just before <questionnote> as Moodle's own export does.
    """
    xml = make_import_safe(_with_questiontext("<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>"))
    assert '<specificfeedback format="html">\n  <text></text>\n</specificfeedback>\n<questionnote>' in xml
    assert "[[feedback:prt1]]" not in xml


def test_a_real_prt1_relying_on_the_default_keeps_it():
    """A legacy prt1 with no tag of its own in the text got its feedback from that default: keep it."""
    xml = make_import_safe(_with_questiontext("<p>[[input:ans1]] [[validation:ans1]]</p>", prt_name="prt1"))
    assert "<text>[[feedback:prt1]]</text>" in xml


def test_a_prt1_already_tagged_in_the_text_gets_a_blank_one():
    """Otherwise the import would show prt1's feedback twice."""
    xml = make_import_safe(_with_questiontext("<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt1]]</p>", prt_name="prt1"))
    assert "<specificfeedback format=\"html\">\n  <text></text>" in xml


def test_an_existing_specificfeedback_is_never_touched():
    source = _with_questiontext("<p>[[input:ans1]]</p>").replace(
        "<questionnote>", "<specificfeedback format=\"html\"><text>[[feedback:prt_cc]]</text></specificfeedback>\n<questionnote>")
    xml = make_import_safe(source)
    assert xml.count("<specificfeedback") == 1
    assert "<text>[[feedback:prt_cc]]</text>" in xml


def test_without_a_question_note_it_goes_last():
    xml = make_import_safe(COMPACT)
    assert xml.count("<specificfeedback") == 1
    assert re.search(r"</qtest>\n  <specificfeedback format=\"html\">\n    <text></text>\n  </specificfeedback>\n</question>", xml)


def test_a_random_question_with_no_note_gets_one():
    """Moodle refused a whole file of 93 questions for a few with an empty note (a real Moodle, 2026-12-30)."""
    from webapp.server.standin import stack_question
    def note(variables, before="<questionnote><text></text></questionnote>"):
        xml = re.sub(r"<questionnote.*?</questionnote>", lambda _: before, stack_question("n", "t", variables, "ta1"), flags=re.DOTALL)
        safe = make_import_safe(xml)
        assert make_import_safe(safe) == safe
        found = re.search(r"<questionnote[^>]*>(.*?)</questionnote>", safe, re.DOTALL)
        return found and found.group(1)
    assert note("a: 2+rand(8); b: 3; ta1: a+b;") == r"<text><![CDATA[\(a = {@a@}\)]]></text>"
    assert note("a: rand(8); ta1: a;", before="") == r"<text><![CDATA[\(a = {@a@}\)]]></text>"   # none at all
    assert note("[p,q]: rand([[1,2],[3,4]]); ta1: p;") == r"<text><![CDATA[\({@ta1@}\)]]></text>"
    assert note("a: 3; ta1: a;") == "<text></text>"                                            # nothing random
    assert note("a: rand(8);", before='<questionnote format="html"><text>mine</text></questionnote>') == "<text>mine</text>"


def test_a_boxs_tree_with_no_tag_gets_it_and_another_tree_is_left():
    """Moodle dropped the first tree of a two-part question, and its marks, without a word (a real Moodle, 2026-12-30)."""
    text = "<p>[[input:ans1]] [[validation:ans1]]</p>"
    safe = make_import_safe(_with_questiontext(text, prt_name="prt_ans1"))
    assert "[[validation:ans1]] [[feedback:prt_ans1]]</p>" in safe and make_import_safe(safe) == safe
    at_the_end = _with_questiontext(text, prt_name="prt_ans1").replace(
        "<questionnote>", "<specificfeedback format=\"html\"><text>[[feedback:prt_ans1]]</text></specificfeedback>\n<questionnote>")
    assert make_import_safe(at_the_end).count("[[feedback:prt_ans1]]") == 1
    assert "[[feedback:Result]]" not in make_import_safe(_with_questiontext(text, prt_name="Result"))


def test_a_question_is_stored_ending_in_one_newline_as_gitsync_writes_it(tmp_path):
    """2026-12-31, the real gitsync plugin: every question saved here came back from Moodle as changed, for a newline at its end."""
    from agents.question_bank import stored_form
    xml = "<quiz><question type=\"stack\"><name><text>A</text></name></question></quiz>"
    assert stored_form(xml, str(tmp_path)).endswith("</quiz>\n") and stored_form(xml + "\n\n", str(tmp_path)) == stored_form(xml, str(tmp_path))
