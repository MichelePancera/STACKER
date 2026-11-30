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


def test_the_request_restated_is_searched_by_what_the_question_is_and_read_with_its_labels():
    """Since 2026-11-28 the Planner restates the request (REQUEST_FIELDS); its level and empty fields aren't searched."""
    from agents.similar_questions import request_fields, request_search_text, request_text
    given = {"topic": "power rule, derivatives", "student": "calculate", "answer": "an expression",
             "level": "school", "also": "none", "missing": ""}
    fields = request_fields(given)
    assert fields == {"topic": "power rule, derivatives", "student": "calculate", "answer": "an expression",
                      "level": "school"}
    assert request_search_text(fields) == "power rule, derivatives. calculate. an expression"
    assert request_text(fields).splitlines()[0] == "Topic: power rule, derivatives"
    similar = _similar()
    assert "Diff of one power" in similar.ask(given)
    assert similar.words == "power rule, derivatives. calculate. an expression"


def test_a_request_that_says_what_it_is_missing_is_asked_about_not_searched():
    from agents import search_choices
    similar = _similar()
    said = similar.ask({"topic": "proof checking", "student": "find the first wrong step", "answer": "a choice",
                        "missing": "which area of mathematics the proof is in."})
    assert said.startswith("Not searched: the request doesn't say which area of mathematics the proof is in. Ask")
    assert similar.searches == [], "nothing searched: the finder and readers would read a guess"
    assert [line["kind"] for line in search_choices.read()] == ["not_searched"]
    # Plain words, the tool before 2026-11-28 and what the benches send, are still searched.
    assert "Diff of one power" in similar.ask({"words": "derivative of a power"})


def test_the_choices_log_says_how_often_a_found_plan_was_taken_and_which_requests_found_nothing():
    from agents import search_choices
    lines = [{"kind": "searched", "question": "a", "request": {"topic": "power rule"}},
             {"kind": "shown", "question": "a"}, {"kind": "chosen", "question": "a", "how": "start_from"},
             {"kind": "searched", "question": "b", "request": {"topic": "Venn diagrams"}},
             {"kind": "shown", "question": "b"}, {"kind": "none", "question": "b"},
             {"kind": "not_searched", "question": "c"}]
    found = search_choices.summary(lines)
    assert found["questions searched"] == 2 and found["started from a found plan"] == 1 and found["taken"] == 0.5
    assert found["gaps"] == [{"topic": "Venn diagrams"}]
    search_choices.record("shown", question="d", ids=["x"])
    assert search_choices.read()[-1]["ids"] == ["x"]


def test_a_described_question_is_found_by_its_description_and_its_words():
    """A full description's start (GOAL, DESCRIPTION) is read with the plan's words, not in their place: on the 30
    requests of 2026-11-28 the description alone found fewer of the asked questions (15 of 30 against 20)."""
    from dataclasses import replace
    from agents.plan_search import search_text
    described = replace(LIBRARY["library:Algebra/quadratic"], plan=(
        "GOAL: Solve a monic quadratic by factoring.\nDESCRIPTION: The student sees x^2 - 5x + 6 = 0 and enters both "
        "roots as a set.\nSTRUCTURE: Single part."))
    text = search_text(described)
    assert "enters both roots as a set" in text and "quadratic roots" in text, "the description and the words"
    index = PlanIndex({**LIBRARY, described.id: described})
    assert index.propose("roots as a set monic", k=1)[0][0].id == described.id


def test_among_good_matches_golden_then_the_better_scored_come_first():
    """Michele, 2026-11-30: "search should prioritize golden, then 5 then 4"; a weaker match never jumps ahead."""
    from dataclasses import replace
    from agents.plan_search import UNSCORED, better_first
    entries = {key: replace(LIBRARY["library:Calculus/power"], id=key) for key in ("a", "b", "c", "d", "e")}
    entries["a"].quality, entries["b"].quality, entries["c"].quality = 2, 5, 4
    entries["d"].golden = True
    entries["e"].quality = 5
    scored = [(1.0, "a"), (0.95, "b"), (0.9, "c"), (0.8, "d"), (0.3, "e")]
    assert [key for _s, key in better_first(scored, entries)] == ["d", "b", "c", "a", "e"]
    entries["c"].quality = 0
    assert UNSCORED == 3
    assert [key for _s, key in better_first(scored, entries)] == ["d", "b", "c", "a", "e"], "unscored counts as 3"


def test_a_plan_s_quality_line_counts_when_its_bank_has_no_score():
    from dataclasses import replace
    from agents.plan_search import quality_of
    entry = replace(LIBRARY["library:Calculus/power"], plan="GOAL: x\nKEYWORDS: y\nQUALITY: 4 works, no hint on a slip")
    assert quality_of(entry) == 4
    entry.quality = 2
    assert quality_of(entry) == 2, "the bank's score first"
    assert quality_of(replace(entry, quality=0, plan="GOAL: x")) == 0
