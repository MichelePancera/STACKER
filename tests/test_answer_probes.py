"""
agents/answer_probes.py: other answers graded by the engine, and the routes
nothing reaches, for the review (2026-10-20, evening). The engine is faked:
these check what is asked of it and how its reply is read.
"""
from agents.answer_probes import _probes, _xml_with_probes, answer_probes, unreached_routes, unseen_mark_problems
from agents.author_fields import parse_author_fields
from agents.question_assembler import assemble_xml


def _question(with_mistake_test: bool = False, swapped_score: str = "0") -> str:
    qtests = "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T\n"
    if with_mistake_test:
        qtests += "\nQTEST 2:\nINPUT ans1: swap\nEXPECT prt_ans1: NODE1-T\n"
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: 1/(x+1)+2/(x+2);\nswap: 2/(x+1)+1/(x+2);\n\n"
        "INPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: Right\nTEST: PartFrac\nSANS: ans1\nTANS: ta1\nTESTOPTIONS: x\n"
        "TRUESCORE: 1\nFALSENEXT: 1\nFALSESCORE: 0\n"
        "NODE 1:\nDESCRIPTION: Swapped\nSANS: ans1\nTANS: swap\nTRUESCORE: " + swapped_score
        + "\nFALSESCORE: 0\n\n" + qtests
    )
    return assemble_xml(fields, "q")


def test_each_algebraic_input_is_tried_in_other_forms_and_with_zero():
    cases, others = _probes(_question())
    assert [(name, label) for name, label, _recipe, _prts in cases] == [
        ("ans1", "the model answer expanded"), ("ans1", "the model answer factored"),
        ("ans1", "the model answer simplified"), ("ans1", "0"),
    ]
    assert cases[0][2] == "ev(expand(ta1), simp)"  # computed: qtests run with simp off
    assert others == {"ans1": "ta1"}


def test_the_probes_replace_the_questions_own_tests_on_one_seed():
    xml = _question()
    cases, others = _probes(xml)
    probed = _xml_with_probes(xml, cases, others)
    assert probed.count("<qtest>") == 4 and "<testcase>9101</testcase>" in probed
    assert "CT:{#ev(factor(ta1), simp)#}" in probed
    assert probed.count("<deployedseed>") == 1


def test_a_mistake_route_no_test_reaches_is_listed_and_one_a_test_reaches_is_not():
    assert unreached_routes(_question(), set()) == [
        "  prt_ans1: node 0 false → node 1 true (Swapped)",
        "  prt_ans1: node 0 false → node 1 false (Swapped)",
    ]
    assert unreached_routes(_question(with_mistake_test=True), set()) == [
        "  prt_ans1: node 0 false → node 1 false (Swapped)",
    ]
    # an answer a probe tried counts as reaching its route
    assert unreached_routes(_question(with_mistake_test=True), {"prt_ans1-2-F"}) == []


def test_a_route_that_gives_marks_with_no_test_case_blocks_the_build():
    """Regression (live tests of 2026-11-09): a follow-through route that gave full marks to a
    negative area was reached by no test case, was listed as unreached, and the build passed."""
    problems = unseen_mark_problems(_question(swapped_score="0.5"))
    assert len(problems) == 1
    assert "prt_ans1: node 0 false → node 1 true (Swapped)" in problems[0]
    # the route that gives 0 isn't asked for: only routes that give marks are
    assert "node 1 false" not in problems[0]


def test_a_route_that_gives_marks_is_fine_once_a_test_case_reaches_it():
    assert unseen_mark_problems(_question(with_mistake_test=True, swapped_score="0.5")) == []


def test_routes_that_give_no_marks_never_block():
    assert unseen_mark_problems(_question()) == []


class _FakeClient:
    """The engine's reply for each probe, by case number: (typed, score, note)."""
    def __init__(self, outcomes, error=None):
        self.outcomes, self.error, self.sent = outcomes, error, []

    def test(self, xml):
        self.sent.append(xml)
        if self.error:
            return None, self.error
        return {"results": {"1": {"outcomes": {
            str(case): {"inputs": {"ans1": {"inputentered": typed, "inputstatus": "valid"}},
                        "outcomes": {"prt_ans1": {"score": score, "answernote": note}}}
            for case, (typed, score, note) in self.outcomes.items()
        }}}}, None


def test_the_section_says_what_each_answer_scored_once_per_distinct_answer():
    client = _FakeClient({
        9101: ("1/(x+1)+2/(x+2)", 1, "prt_ans1-1-T"),
        9102: ("(3*x+4)/((x+1)*(x+2))", 0, "prt_ans1-2-F"),
        9103: ("(3*x+4)/((x+1)*(x+2))", 0, "prt_ans1-2-F"),   # same as factored: shown once
        9104: ("0", 0, "prt_ans1-2-F"),
    })
    text = answer_probes(client, _question())
    assert "ans1 = 1/(x+1)+2/(x+2) (the model answer expanded): prt_ans1 1 (prt_ans1-1-T)" in text
    assert text.count("(3*x+4)/((x+1)*(x+2))") == 1
    assert "ans1 = 0 (0): prt_ans1 0 (prt_ans1-2-F)" in text
    # the swapped-numerators route stays unreached: no test, no probe got there
    assert "prt_ans1: node 0 false → node 1 true (Swapped)" in text
    assert "node 1 false" not in text  # reached by the probes (prt_ans1-2-F)


def test_an_engine_error_leaves_the_section_out():
    assert answer_probes(_FakeClient({}, error="Could not reach the STACK API"), _question()) == ""
    assert answer_probes(None, _question()) == ""


def test_a_client_that_raises_never_fails_the_build():
    """Regression: the tests' stand-in engines have no test(); the probes raised through build_question."""
    class _NoTest:
        pass
    assert answer_probes(_NoTest(), _question()) == ""


def test_a_route_the_build_saw_reached_on_some_variants_only_is_not_asked_for():
    """The night of 2026-11-24 (B80 on Haiku): "forgot to divide by d" is the right answer when d = 1, so its
    route is reached on some variants only, shown in the build's table for the review, and no fixed test case
    can reach it on every variant. Asking for one failed every round."""
    assert unseen_mark_problems(_question(swapped_score="0.5"), {"prt_ans1-2-T"}) == []
