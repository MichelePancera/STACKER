"""
Tests for agents/reference_rules.py — the deterministic construct -> doc-page
table (2026-07-29).

What matters most here is not "does rule X fire", it's the two ways a lookup
table silently rots:

1. A rule points at a page that doesn't exist. It looks like coverage in a
   review, and at runtime it sends an agent to fetch nothing.
2. A rule fires on a question that has nothing to do with it. A table that
   suggests everything has perfect recall and zero value — the whole reason
   to prefer a table over a similarity score is that it's supposed to be
   exact.

So there are tests for both, plus one per rule family to catch a broken
regular expression.
"""

import os

import pytest

from agents.reference_rules import (
    all_rules,
    missing_pages,
    suggest_from_plan_text,
    suggest_reference_pages,
)


def _example(*parts) -> str:
    path = os.path.join(os.path.dirname(__file__), "..", "reference", "examples", *parts)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _paths(suggestions) -> set:
    return {s.path for s in suggestions}


def _question(question_variables: str = "", inputs: str = "", prts: str = "", text: str = "") -> str:
    """A minimal question skeleton, so each test states only what it's testing."""
    return f"""<quiz><question type="stack">
  <name><text>test</text></name>
  <questiontext format="html"><text><![CDATA[{text}]]></text></questiontext>
  <questionvariables><text>{question_variables}</text></questionvariables>
  {inputs}
  {prts}
</question></quiz>"""


def _input(input_type: str, options: str = "") -> str:
    return f"<input><name>ans1</name><type>{input_type}</type><options>{options}</options></input>"


def _prt(answer_test: str) -> str:
    return (
        "<prt><name>prt1</name><feedbackvariables><text></text></feedbackvariables>"
        f"<node><name>0</name><answertest>{answer_test}</answertest>"
        "<sans>ans1</sans><tans>ta1</tans></node></prt>"
    )


# ----------------------------------------------------------- table integrity

def test_no_rule_points_at_a_page_that_does_not_exist():
    """
    A dead target is worse than a missing rule: it looks like coverage, and at
    runtime the agent is told the file isn't there.
    """
    assert missing_pages() == []


def test_every_rule_has_a_human_readable_reason():
    """
    The reason is what a person reads when a rule misfires. A blank one makes
    the table unauditable.
    """
    for rule in all_rules():
        assert rule.why.strip(), f"rule {rule.name} has no reason"
        assert rule.pages, f"rule {rule.name} suggests nothing"


def test_rule_names_are_unique():
    names = [rule.name for rule in all_rules()]
    assert len(names) == len(set(names))


# --------------------------------------------------------------- exactness

def test_a_plain_algebraic_question_gets_few_or_no_suggestions():
    """
    The value of a table is that it stays quiet when nothing special is going
    on. A minimal algebraic question uses no construct with its own page.
    """
    suggestions = suggest_reference_pages(_question(inputs=_input("algebraic")))
    assert suggestions == []


def test_matrix_question_does_not_pull_in_multiple_choice_or_parsons():
    """Guards against over-firing: unrelated families must stay out."""
    paths = _paths(suggest_reference_pages(
        _question(question_variables="M:matrix([1,2],[3,4])", inputs=_input("matrix"))
    ))
    assert "stack-docs/Authoring/Inputs/Matrix_input.md" in paths
    assert not any("Multiple_choice" in p or "Drag_and_drop" in p for p in paths)


def test_maxima_rules_do_not_fire_on_prose_in_the_question_text():
    """
    "solve" and "matrix" are ordinary English words. Searching for them in the
    whole document would fire on nearly every question — the Maxima rules are
    scoped to the variables blocks precisely to prevent that.
    """
    prose = "Solve the system below. Write your answer as a matrix."
    assert suggest_reference_pages(_question(text=prose, inputs=_input("algebraic"))) == []


def test_the_table_stays_small_on_a_real_rich_question():
    """
    A real multi-PRT question should produce a handful of pages, not a reading
    list. If this number climbs, the table has started guessing.
    """
    suggestions = suggest_reference_pages(_example("on-demand", "find_subspaces_prt_example.xml"))
    assert len(suggestions) <= 8


# ------------------------------------------------------------ rule families

def test_input_type_maps_to_its_page():
    paths = _paths(suggest_reference_pages(_question(inputs=_input("checkbox"))))
    assert "stack-docs/Authoring/Inputs/Multiple_choice_input.md" in paths


def test_numerical_input_maps_to_its_page():
    paths = _paths(suggest_reference_pages(_question(inputs=_input("numerical"))))
    assert "stack-docs/Authoring/Inputs/Numerical_input.md" in paths


def test_answer_test_maps_to_family_page_and_its_own_cases_page():
    suggestions = suggest_reference_pages(_question(inputs=_input("algebraic"), prts=_prt("NumSigFigs")))
    paths = _paths(suggestions)
    assert "stack-docs/Authoring/Answer_Tests/Numerical.md" in paths
    assert "stack-docs/Authoring/Answer_Tests/Cases/NumSigFigs.md" in paths


def test_a_page_with_a_cheat_sheet_twin_is_flagged_as_such():
    """
    Equivalence.md has a condensed cheat-sheet twin, so the Author can be given
    it without spending a fetch. The table may still name the full page — a
    condensation can be too thin — but a caller must be able to tell, since
    core-duplicated fetches were the single biggest waste in the frozen
    snapshot.

    Reads the cheat-sheet corpus since 2026-07-31; it used to read
    reference/stack-docs/core/, the always-injected block that has now been
    retired in favour of the Retriever picking sheets per question.
    """
    suggestions = suggest_reference_pages(_question(inputs=_input("algebraic"), prts=_prt("AlgEquiv")))
    by_path = {s.path: s for s in suggestions}
    assert by_path["stack-docs/Authoring/Answer_Tests/Equivalence.md"].has_cheat_sheet is True


def test_a_page_with_no_cheat_sheet_twin_is_not_flagged():
    """
    The per-answer-test Cases/ pages have no condensed twin — nothing in the
    cheat-sheet corpus covers one test's exact results — so fetching one is
    genuinely the only way to get it.
    """
    suggestions = suggest_reference_pages(_question(inputs=_input("algebraic"), prts=_prt("AlgEquiv")))
    by_path = {s.path: s for s in suggestions}
    assert by_path["stack-docs/Authoring/Answer_Tests/Cases/AlgEquiv.md"].has_cheat_sheet is False


@pytest.mark.parametrize("marker,expected", [
    ("[[lang code='it']]ciao[[/lang]]", "stack-docs/Authoring/Languages.md"),
    ("[[parsons]]{...}[[/parsons]]", "stack-docs/Specialist_tools/Drag_and_drop/Question_block.md"),
    ("[[jsxgraph]]//js[[/jsxgraph]]", "stack-docs/Specialist_tools/JSXGraph/Question_block.md"),
    ("[[geogebra]]x[[/geogebra]]", "stack-docs/Specialist_tools/GeoGebra/Question_block.md"),
])
def test_question_blocks_map_to_their_pages(marker, expected):
    paths = _paths(suggest_reference_pages(_question(text=marker, inputs=_input("algebraic"))))
    assert expected in paths


@pytest.mark.parametrize("code,expected", [
    ("a:rand_with_prohib(-5,5,[0])", "stack-docs/CAS/Random.md"),
    ("M:matrix([1,2],[3,4])", "stack-docs/CAS/Matrix.md"),
    ("s:solve(x^2-1=0,x)", "stack-docs/CAS/Equations.md"),
    ("z:rectform(1+%i)", "stack-docs/CAS/Complex_numbers.md"),
    ("simp:false", "stack-docs/CAS/Simplification.md"),
    ("stackfltfmt:\"~,3f\"", "stack-docs/CAS/Numbers.md"),
])
def test_maxima_constructs_map_to_their_pages(code, expected):
    paths = _paths(suggest_reference_pages(_question(question_variables=code, inputs=_input("algebraic"))))
    assert expected in paths


def test_a_rule_records_why_it_fired():
    suggestions = suggest_reference_pages(_question(inputs=_input("matrix")))
    matrix_page = next(s for s in suggestions if s.path.endswith("Matrix_input.md"))
    assert matrix_page.reasons == ["the question has an input of type 'matrix'"]


# --------------------------------------------------------------- plan side

def test_plan_text_maps_a_named_answer_test():
    suggestions = suggest_from_plan_text("Grade with NumDecPlaces so trailing zeros are required.")
    paths = _paths(suggestions)
    assert "stack-docs/Authoring/Answer_Tests/Numerical.md" in paths
    assert "stack-docs/Authoring/Answer_Tests/Cases/NumDecPlaces.md" in paths


def test_plan_text_does_not_match_a_test_name_inside_a_longer_word():
    """
    "Int" is an answer test; "Integer" and "Interval" are ordinary words. A
    substring match here would fire on a large share of all plans.
    """
    paths = _paths(suggest_from_plan_text("The answer must be an Integer in the Interval [0,10]."))
    assert "stack-docs/Authoring/Answer_Tests/Cases/Int.md" not in paths


def test_plan_text_with_no_named_test_suggests_nothing():
    """
    Deliberate: turning a topic description into a page is a retrieval
    problem, and this function must not pretend to solve it.
    """
    assert suggest_from_plan_text("Test whether the student understands eigenvalues.") == []
