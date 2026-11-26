"""
Similar questions for ours' Planner (agents/similar_questions.py): the plan library searched when the Planner
asks, and again by code on its first saved draft. No model, no library on disk: a few entries made here.
"""

from agents.pipelines import PLAN_BLOCKS, get
from agents.planner import PLANNER_TOOLS, _planner_executor, build_planning_signal_executor, build_review_signal_executor
from agents.plan_library import PlanEntry
from agents.plan_search import PlanIndex
from agents.similar_questions import NONE_FOUND, OFF, SIMILAR_QUESTIONS, SimilarQuestions, not_built_text, plan_words


def _entry(key: str, title: str, rows: str, kind: str = "library") -> PlanEntry:
    return PlanEntry(id=f"{kind}:{key}", title=title, kind=kind, topic="Calculus", licence="CC BY-SA 4.0",
                     source=f"{key}.xml", rows=rows, words=True)


LIBRARY = {e.id: e for e in [
    _entry("Calculus/power", "Diff of one power",
           "GOAL | differentiate a power of x\nKEYWORDS | derivative power rule\nSOURCE | Calculus/power.xml\n"
           "PART 1 ASK | the derivative\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\n"
           "PART 1 ANSWER | k*x^(k-1)"),
    _entry("Algebra/quadratic", "Solve a quadratic",
           "GOAL | solve a quadratic equation by factoring\nKEYWORDS | quadratic roots\nPART 1 ASK | the roots\n"
           "PART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form"),
]}


def _similar(**kwargs) -> SimilarQuestions:
    return SimilarQuestions(k=3, index=PlanIndex(LIBRARY), **kwargs)


def test_the_planner_has_the_tool_and_ours_shows_three():
    assert SIMILAR_QUESTIONS in [tool["name"] for tool in PLANNER_TOOLS]
    assert PLAN_BLOCKS["planner"]["similar_questions"] == ("int", 3)
    assert get("standard").plan_settings["similar_questions"] == 3


def test_a_search_lists_the_plans_in_our_words_with_where_they_are_from():
    found = _similar().search("derivative of a power")
    assert found.splitlines()[0].startswith("SIMILAR QUESTIONS")
    # Since 2026-11-26: where it is from as the person is told it (the open bank, its file and licence), and its
    # id, for start_from.
    assert "1. Diff of one power — Calculus (the open bank (Calculus/power.xml, CC BY-SA 4.0))" in found
    assert "ID: library:Calculus/power" in found
    assert "PART 1 ANSWER | k*x^(k-1)" in found
    # Where it is from is said once, on its title line; never its file as a row to copy.
    assert "SOURCE |" not in found


def test_what_was_found_stays_for_the_turns_after():
    similar = _similar()
    assert similar.block() == ""
    found = similar.search("derivative of a power")
    assert similar.block() == found


def test_nothing_found_off_and_not_built_each_say_so():
    assert _similar().search("zzzz qqqq") == NONE_FOUND
    assert SimilarQuestions(k=0, index=PlanIndex(LIBRARY)).search("derivative") == OFF
    # Nothing to search says why: no open bank here (the tests' OPEN_BANK_DIR is blank), and how to fix it.
    not_built = SimilarQuestions(k=3, load=lambda: None).search("derivative")
    assert not_built.startswith("There are no similar questions here.") and "OPEN_BANK_DIR" in not_built


def test_the_library_is_read_on_the_first_search_not_when_a_plan_starts():
    loads = []
    similar = SimilarQuestions(k=3, load=lambda: loads.append(1) or PlanIndex(LIBRARY))
    assert similar.block() == "" and loads == []
    similar.search("derivative")
    similar.search("quadratic")
    assert loads == [1]


def test_the_plan_searches_again_once_and_only_tells_what_is_new():
    similar = _similar()
    similar.search("derivative of a power")
    # The same questions found: nothing new to say, and the search is spent.
    assert similar.with_plan("GOAL: differentiate a power") == ""
    assert similar.with_plan("GOAL: solve a quadratic equation by factoring") == ""

    other = _similar()
    other.search("derivative of a power")
    again = other.with_plan("GOAL: solve a quadratic equation by factoring, the roots")
    assert again.startswith("SIMILAR QUESTIONS") and again.index("Solve a quadratic") < again.index("Diff of one power")


def test_the_bench_can_leave_the_question_itself_out():
    similar = _similar(exclude=lambda entry: entry.id == "library:Calculus/power")
    assert "Diff of one power" not in similar.search("derivative of a power")


def test_the_planning_conversation_runs_it_and_the_review_refuses_it():
    similar = _similar()
    executor, _ = build_planning_signal_executor(save_draft=lambda plan, ready=False: None, similar=similar)
    route = _planner_executor(None, executor)
    assert "Diff of one power" in route(SIMILAR_QUESTIONS, {"words": "derivative of a power"})
    saved = route("save_plan_draft", {"plan": "GOAL: solve a quadratic equation by factoring, the roots"})
    assert saved.startswith("Saved.") and "Searched again with this draft" in saved
    assert route("save_plan_draft", {"plan": "GOAL: something else"}) == "Saved. The user can now edit it."

    review, _ = build_review_signal_executor()
    assert _planner_executor(None, review)(SIMILAR_QUESTIONS, {"words": "x"}).startswith("Error:")
    assert _planner_executor(None, None)(SIMILAR_QUESTIONS, {"words": "x"}).startswith("Error:")


def test_without_a_library_the_planning_conversation_carries_on():
    executor, _ = build_planning_signal_executor()
    without = executor(SIMILAR_QUESTIONS, {"words": "derivative"})
    assert without == not_built_text() and "OPEN_BANK_DIR" in without, "what is missing, and how to fix it"


def test_the_draft_is_searched_by_what_it_tests_not_by_its_headers():
    """Every plan of ours has the same headers: searched whole, the bank's plans matched on those alone."""
    plan = ("GOAL (non-negotiable): the derivative of a power\nSTRUCTURE (non-negotiable): Single part\n"
            "RANDOMIZATION (negotiable): n from 2 to 9\nFEEDBACK (negotiable): x^(n-1) scores 0\n"
            "REFERENCE POINTERS (optional): Authoring/x.md")
    assert plan_words(plan) == "the derivative of a power Single part"
    assert plan_words("no sections at all") == "no sections at all"
