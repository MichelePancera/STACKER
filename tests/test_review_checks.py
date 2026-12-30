"""
agents/review_checks.py: try_answer and show_question, the review's two
ways to ask the engine instead of guessing (2026-10-20, evening). The
engine is faked: these check what is sent and how the reply is read.
"""
from agents.author_fields import parse_author_fields
from agents.planner import PLANNER_TOOLS, build_planning_signal_executor, build_review_signal_executor
from agents.question_assembler import assemble_xml
from agents.review_checks import run_review_check, show_question, try_answer


def _question() -> str:
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: (n+1)^2;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "PRT prt_ans1:\nNODE 0:\nTEST: FacForm\nSANS: ans1\nTANS: ta1\nTESTOPTIONS: n\nTRUESCORE: 1\nFALSENEXT: 1\nFALSESCORE: 0\n"
        "NODE 1:\nSANS: ans1\nTANS: ta1\nTRUESCORE: 0.5\nFALSESCORE: 0\n\n"
        "GENERALFEEDBACK:\n<p>Infatti \\(n^2+2n+1=(n+1)^2\\).</p>\n"
    )
    return assemble_xml(fields, "q")


class _FakeEngine:
    def __init__(self, ran=True):
        self.ran, self.sent, self.sent_render = ran, [], []

    def test(self, xml):
        self.sent.append(xml)
        prt = ({"score": 0, "penalty": 0, "answernote": "ATFacForm_notalgequiv. | prt_ans1-1-F | prt_ans1-2-F"}
               if self.ran else {"score": None})
        return {"results": {"1": {"outcomes": {"9201": {
            "inputs": {"ans1": {"inputentered": "(n+2)^2", "inputstatus": "valid"}},
            "outcomes": {"prt_ans1": prt},
        }}}}}, None

    def render(self, xml):
        self.sent_render.append(xml)
        return {"questionrender": "<p>Scrivi come quadrato.</p>",
                "questionsamplesolutiontext": "<p>Infatti \\(n^2+2n+1=(n+1)^2\\).</p>"}, None


def test_try_answer_sends_the_answer_as_the_only_test_case_and_says_where_it_ended():
    engine = _FakeEngine()
    text = try_answer(_question(), engine, {"ans1": "(n+2)^2"})
    assert engine.sent[0].count("<qtest>") == 1 and "<value>(n+2)^2</value>" in engine.sent[0]
    assert "ans1: entered '(n+2)^2' (valid)" in text
    assert "prt_ans1: score 0, penalty 0, ended on node 1 false" in text
    assert "ATFacForm_notalgequiv." in text


def test_try_answer_names_a_prt_that_did_not_run_and_refuses_an_unknown_input():
    assert "prt_ans1: did not run" in try_answer(_question(), _FakeEngine(ran=False), {"ans1": "x"})
    assert try_answer(_question(), _FakeEngine(), {"ans9": "1"}).startswith("Error: the question has no input ans9")


def test_show_question_gives_the_rendered_text_with_the_latex_left_in():
    text = show_question(_question(), _FakeEngine())
    assert "Question text:\nScrivi come quadrato." in text
    assert "Worked solution:\nInfatti \\(n^2+2n+1=(n+1)^2\\)." in text


def test_a_randomised_question_shows_the_variant_asked_for_and_says_when_there_is_none():
    # Live trial on Grok, 2026-10-31: the build checked seeds 1 to 10, but show_question(seed=2)
    # returned seed 1 without a word, and the review concluded the variants didn't vary.
    random = _question().replace("ta1: (n+1)^2;", "n: rand(5)+2;\nta1: (n+1)^2;")
    assert "rand(5)" in random
    engine = _FakeEngine()
    asked = show_question(random, engine, seed=2)
    assert asked.startswith("Variant (seed) 2.")
    assert "<deployedseed>2</deployedseed>" in engine.sent_render[-1] and "<deployedseed>1</deployedseed>" not in engine.sent_render[-1]
    missing = show_question(random, engine, seed=42)
    assert missing.startswith("Seed 42 isn't one of this question's variants (its seeds: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10); this is seed 1.")
    assert try_answer(random, engine, {"ans1": "(n+2)^2"}, seed=3).startswith("Variant (seed) 3:")


def test_the_checks_run_only_in_a_review_of_a_built_draft():
    assert run_review_check("try_answer", {"answers": {"ans1": "1"}}, None, _FakeEngine()).startswith("Error")
    planning_executor, _ = build_planning_signal_executor()
    assert "nothing has been built yet" in planning_executor("try_answer", {"answers": {}})
    review_executor, outcome = build_review_signal_executor(draft_xml=_question, stack_api_client=_FakeEngine())
    assert "ended on node 1 false" in review_executor("try_answer", {"answers": {"ans1": "(n+2)^2"}})
    assert outcome.review_decision is None  # a check decides nothing


def test_the_planner_is_offered_both_tools_in_every_phase():
    names = {tool["name"] for tool in PLANNER_TOOLS}
    assert {"try_answer", "show_question"} <= names


def test_the_text_views_drop_the_braces_stack_puts_around_inserted_values():
    """Live batch test 2026-10-22, finding 4: A({-6}, {3}) read as stray braces, and cost a round."""
    from agents.review_checks import _as_text
    assert _as_text(r"<p>\(A({-6}, {3})\) and \(B({0},{-9})\)</p>") == r"\(A(-6, 3)\) and \(B(0,-9)\)"
    assert _as_text(r"\[ {-4}\cdot({-6}) \]") == r"\[ -4\cdot(-6) \]"
    kept = r"\(\frac{1}{2} + x^{2} + a_{1} + \sqrt{3}\)"
    assert _as_text(kept) == kept, "braces that do something stay"
    assert _as_text("a set {3} outside the maths") == "a set {3} outside the maths", "text a student reads as is"


def test_the_text_view_keeps_a_less_than_sign_that_starts_no_tag():
    """GLM-5.3 Flash loops, 2026-11-03 (B46): `x<0` was eaten up to the next `>`, so the reader saw a cut formula."""
    from agents.review_checks import _as_text
    assert _as_text(r"<p>\( 1 & x\ge 0 \\ -1 & x<0 \end{cases} \)</p><p>Next.</p>") == (
        "\\( 1 & x\\ge 0 \\\\ -1 & x<0 \\end{cases} \\)\nNext.")
    assert _as_text("<!-- a note --><b>bold</b> text") == "bold text"


def test_an_expression_inserted_in_a_group_reads_as_one_group():
    # "\frac{ 1 }{ {x+1} }" was read as a broken fraction by a small model, which told the teacher so.
    from agents.review_checks import _as_text
    assert _as_text(r"\(\frac{ {1} }{ {x+1} }\)") == r"\(\frac{ 1 }{x+1}\)"
    assert _as_text(r"\({{a}+b}\)") == r"\({a+b}\)"


def test_a_picture_is_said_in_the_text_a_practice_student_reads():
    """"There's no graph to look at", of a question with its graph in it (T50, 2026-12-30)."""
    from agents.review_checks import _as_text
    shown = _as_text("<p>Look.</p><div class='stack_plot'><img src=\"r.svg\" alt='a parabola' width='450' /></div><div style=\"width:3px\" id=\"stack-iframe-holder-1\"></div><p>Its vertex?</p>")
    assert shown.splitlines() == ["Look.", "[a picture is here: a parabola]", "[an interactive drawing is here]", "Its vertex?"]
    assert "[a picture is here]" in _as_text("<img src='a.png'>")
