"""A finished question read back into a plan's form by code (agents/plan_reader.py), and two forms compared."""

from agents.plan_form import from_rows
from agents.plan_reader import (
    answer_tests_used, assignments, compare, fidelity, form_from_xml, read_back, readable_draw,
)

QUESTION = """<quiz><question type="stack">
<name><text>Tangent</text></name>
<questiontext format="html"><text><![CDATA[<p>Let \\(f(x)={@f@}\\). The slope at \\(x={@x0@}\\): [[input:ans1]] [[validation:ans1]]</p>
<p>The tangent's intercept: [[input:ans2]] [[validation:ans2]]</p>]]></text></questiontext>
<generalfeedback format="html"><text><![CDATA[<p>Differentiate, then substitute.</p>]]></text></generalfeedback>
<questionvariables><text>a: rand_with_prohib(-3,3,[0]); x0: rand(5)+1; f: a*x^2; ta1: 2*a*x0; ta2: -a*x0^2;</text></questionvariables>
<penalty>0.1</penalty>
<input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
<input><name>ans2</name><type>numerical</type><tans>ta2</tans></input>
<prt><name>prt1</name><feedbackvariables><text></text></feedbackvariables>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta1</tans><testoptions></testoptions>
<truescore>1</truescore><falsescore>0</falsescore><falsenextnode>1</falsenextnode></node>
<node><name>1</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>a*x0</tans><testoptions></testoptions>
<truescore>0.5</truescore><truefeedback format="html"><text><![CDATA[<p>The power comes down too.</p>]]></text></truefeedback>
<falsescore>0</falsescore></node>
</prt>
<prt><name>prt2</name><feedbackvariables><text>sa2: ans2 + a*x0^2 - ans1*x0;</text></feedbackvariables>
<node><name>0</name><answertest>NumSigFigs</answertest><sans>ans2</sans><tans>ta2</tans><testoptions>3</testoptions>
<truescore>1</truescore><falsescore>0</falsescore></node>
<node><name>1</name><answertest>AlgEquiv</answertest><sans>sa2</sans><tans>0</tans><testoptions></testoptions>
<truescore>1</truescore><falsescore>0</falsescore></node>
</prt>
</question></quiz>"""


def test_code_reads_the_parts_boxes_answers_and_what_counts_as_right():
    form = form_from_xml(QUESTION, own=True, source="calculus/tangent")
    one, two = form.parts
    assert (one.box, one.answer, one.accept) == ("algebraic", "2*a*x0", "any equivalent form")
    assert (two.box, two.answer, two.accept) == ("numerical", "-a*x0^2", "rounded to 3 significant figures")


def test_a_later_node_with_another_expression_and_less_than_full_marks_is_a_named_mistake():
    one = form_from_xml(QUESTION, own=True).parts[0]
    assert [(m.expression, m.score, m.hint) for m in one.mistakes] == [("a*x0", "0.5", "The power comes down too.")]


def test_follow_through_is_read_through_the_feedback_variables():
    form = form_from_xml(QUESTION, own=True)
    assert form.parts[1].follows == "part 1" and not form.parts[0].follows
    assert "follow-through" in form.get("MARKING") and "partial credit" in form.get("MARKING")


def test_the_values_drawn_read_in_plain_words():
    form = form_from_xml(QUESTION, own=True)
    assert [(p.name, p.draw) for p in form.parameters] == [("a", "integer -3..3, not 0"), ("x0", "integer 1..5")]
    assert readable_draw("rand([2,3,5])") == "one of 2, 3, 5"
    assert readable_draw("rand_with_step(2, 10, 2)") == "integer 2..10 step 2"
    assert readable_draw("a*rand(3)^2") == "a*rand(3)^2"


def test_a_library_question_s_text_is_never_copied():
    form = form_from_xml(QUESTION, own=False, source="Topics/x.xml", licence="CC BY-SA 4.0")
    assert all(not p.ask for p in form.parts)
    assert all(not m.hint for p in form.parts for m in p.mistakes)
    assert form.get("SOURCE") == "Topics/x.xml (CC BY-SA 4.0)"


def test_own_questions_keep_the_words_before_each_box():
    form = form_from_xml(QUESTION, own=True)
    assert "slope" in form.parts[0].ask and "intercept" in form.parts[1].ask


def test_the_worked_solution_and_the_penalty_are_read():
    form = form_from_xml(QUESTION, own=True)
    assert form.get("SOLUTION") and "penalty 0.1" in form.get("MARKING")


def test_assignments_follow_statements_over_lines_and_comments():
    found = assignments("a: rand(3); /* the slope */\nb: [1,\n 2];\nc: a+b")
    assert found == {"a": "rand(3)", "b": "[1, 2]", "c": "a+b"}


def test_an_unreadable_question_has_no_form():
    assert form_from_xml("<quiz><question", own=True) is None


def test_compare_and_fidelity_count_what_code_reads():
    original = form_from_xml(QUESTION, own=True)
    same = from_rows("PARAMETER a | integer 1..3\nPART 1 ASK | s\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\n"
                     "PART 1 MISTAKE | a | 0.5 | h\nPART 2 ASK | i\nPART 2 BOX | numerical\n"
                     "PART 2 ACCEPT | rounded to 3 significant figures\nPART 2 FOLLOWS | part 1")
    assert fidelity(same, original) == 1.0 and compare(same, original) == []
    other = from_rows("PART 1 ASK | s\nPART 1 BOX | radio\nPART 1 ACCEPT | the right option")
    assert fidelity(other, original) < 0.3
    lines = compare(other, original)
    assert "parts: 1 planned, 2 built" in lines and any("radio planned, algebraic built" in line for line in lines)


def test_derivatives_compared_read_as_right_up_to_a_constant():
    # B2, 2026-11-05: diff(sa,x) against diff(model,x) through the feedback variables.
    question = QUESTION.replace("<feedbackvariables><text></text></feedbackvariables>",
                                "<feedbackvariables><text>d1: diff(ans1,x); d2: diff(ta1,x);</text></feedbackvariables>", 1)
    question = question.replace("<sans>ans1</sans><tans>ta1</tans>", "<sans>d1</sans><tans>d2</tans>", 1)
    assert form_from_xml(question, own=True).parts[0].accept == "up to an added constant"


def test_a_relative_tolerance_reads_as_a_percentage():
    """NumRelative 0.01 is 1% of the answer: read as "within 0.01" it sounded absolute (2026-11-05)."""
    relative = QUESTION.replace("<answertest>NumSigFigs</answertest><sans>ans2</sans><tans>ta2</tans><testoptions>3",
                                "<answertest>NumRelative</answertest><sans>ans2</sans><tans>ta2</tans><testoptions>0.01")
    assert form_from_xml(relative, own=True).parts[1].accept == "within 1% of the answer"
    default = relative.replace("<testoptions>0.01", "<testoptions>")
    assert form_from_xml(default, own=True).parts[1].accept == "within 5% of the answer"


def test_a_draft_reads_back_as_a_plan_for_the_review():
    read = read_back(QUESTION)
    assert read.splitlines() == [
        "- values drawn: a, x0",
        "- part 1: algebraic box; counts as right: any equivalent form; right answer `2*a*x0`",
        "  - `a*x0` scores 0.5: The power comes down too.",
        "- part 2: numerical box; counts as right: rounded to 3 significant figures; right answer `-a*x0^2`; "
        "may use the answer of part 1",
    ]
    assert read_back("<quiz>not a question</quiz>") == "" and read_back("") == ""


def test_the_tests_a_draft_uses_each_once_in_order():
    assert answer_tests_used(QUESTION) == ["AlgEquiv", "NumSigFigs"]
    assert answer_tests_used("not xml") == []
