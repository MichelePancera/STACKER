"""agents/fraction_nodes.py: "one fraction in lowest terms" by STACK's two tests, put in by code (live tries, 2026-12-28)."""

from types import SimpleNamespace

from agents import guide_work
from agents.fraction_nodes import one_reduced_fraction


def _node(name, test, true, false, tans="ta1", hint=""):
    return (f"<node><name>{name}</name><description>d</description><answertest>{test}</answertest><sans>ans1</sans><tans>{tans}</tans>"
            f"<truescore>1</truescore><truenextnode>{true}</truenextnode><trueanswernote>p-{name + 1}-T</trueanswernote>"
            f"<truefeedback format=\"html\"><text>Bravo</text></truefeedback><falsescore>0.5</falsescore><falsenextnode>{false}</falsenextnode>"
            f"<falseanswernote>p-{name + 1}-F</falseanswernote><falsefeedback format=\"html\"><text><![CDATA[{hint}]]></text></falsefeedback></node>\n")


def _question(*nodes):
    return "<question><questiontext><text>In simplest form.</text></questiontext><prt><name>p</name>" + "".join(nodes) + "</prt></question>"


TWICE = _question(_node(0, "AlgEquiv", 1, 2), _node(1, "AlgEquiv", -1, -1, hint="Riduci"), _node(2, "AlgEquiv", -1, -1, tans="w"))


def test_a_node_that_asks_the_same_again_becomes_the_two_tests():
    mended = one_reduced_fraction(TWICE)
    first, old, single, wrong = mended.split("<node>")[1:]
    assert "<truenextnode>3<" in first
    assert "<answertest>LowestTerms<" in old and "p-2-T" in old and "Riduci" in old, "its notes and its hint stay"
    assert "<answertest>SingleFrac<" in single and "<truenextnode>1<" in single and "p-4-F" in single
    assert "Riduci" in single and "Bravo" not in single and "<falsescore>0.5<" in single
    assert wrong in TWICE
    assert one_reduced_fraction(mended) == mended, "once is enough"


def test_lowest_terms_alone_gets_its_single_fraction_and_the_rest_is_left():
    alone = _question(_node(0, "AlgEquiv", 1, -1), _node(1, "LowestTerms", -1, -1, tans="0"))
    assert "SingleFrac" in one_reduced_fraction(alone)
    for other in (_question(_node(0, "AlgEquiv", -1, -1)),
                  _question(_node(0, "AlgEquiv", 1, -1), _node(1, "EqualComAss", -1, -1)),
                  _question(_node(0, "AlgEquiv", 1, 1), _node(1, "LowestTerms", -1, -1)), "", "<question/>"):
        assert one_reduced_fraction(other) == other


def test_it_is_kept_only_when_it_marks_no_worse_and_its_tests_pass(monkeypatch):
    monkeypatch.setattr(guide_work, "_client", lambda: None)
    failing, left = [[]], [[]]
    monkeypatch.setattr("agents.own_tests.failing", lambda xml, client: failing[0])
    monkeypatch.setattr("agents.qtest_observation.as_shown_with_full_marks", lambda xml, client: left[0])
    def tried():
        result = SimpleNamespace(final_xml=TWICE, as_shown=["1/7+1/5"], observations=["o"])
        guide_work._reduced_by_code(result)
        return result.final_xml != TWICE
    assert tried()
    failing[0] = ["Test 1"]
    assert not tried()
    failing[0] = None    # STACK isn't answering
    assert not tried()
    failing[0], left[0] = [], ["1/7+1/5", "another"]
    assert not tried()
