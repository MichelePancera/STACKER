"""The plan as a form (agents/plan_form.py): rows read and written, who decided what, the checks, today's plan."""

import pytest

from agents.plan_form import (ASSISTANT, CODE, PERSON, accept_category, apply_rows, chosen, from_rows, problems,
                              read_rows, render, to_plan_text, to_rows, unconfirmed)
from agents.small_steps_format import ReplyError

ROWS = """GOAL | Differentiate a product with the product rule
PARAMETER a | integer -6..6, not 0
PART 1 ASK | the derivative of x^2*e^(a*x)
PART 1 BOX | algebraic
PART 1 ANSWER | 2*x*e^(a*x)+a*x^2*e^(a*x)
PART 1 ACCEPT | any equivalent form
PART 1 MISTAKE | 2*x*a*e^(a*x) | 0 | the derivative of a product is not the product of the derivatives
PART 2 ASK | its value at x=1
PART 2 BOX | numerical
PART 2 ACCEPT | rounded to 3 significant figures
PART 2 FOLLOWS | part 1"""


def test_rows_round_trip_and_a_model_s_bullets_and_backticks_read():
    form = from_rows(ROWS)
    assert from_rows(to_rows(form)).parts == form.parts
    assert read_rows("- `GOAL | x`")[0].key == "GOAL"
    assert read_rows("**PART 1 BOX** | algebraic")[0].key == "PART 1 BOX"


def test_a_line_that_is_not_a_row_is_named_with_its_number():
    with pytest.raises(ReplyError) as error:
        read_rows("GOAL | fine\nthis is prose\nFOO | x")
    assert "line 2" in str(error.value) and "line 3" in str(error.value) and "FOO" in str(error.value)


def test_a_step_may_only_write_its_own_rows():
    with pytest.raises(ReplyError, match="not yours"):
        read_rows("GOAL | changed", allowed={"PART BOX"})
    assert read_rows("PART 2 BOX | matrix", allowed={"PART BOX"})[0].key == "PART 2 BOX"


def test_the_person_s_field_is_never_changed_by_an_assistant():
    form, _changed, _kept = apply_rows(from_rows(ROWS), read_rows("GOAL | the teacher's goal"), PERSON)
    form, changed, kept = apply_rows(form, read_rows("GOAL | another goal\nPART 1 BOX | matrix"), ASSISTANT)
    assert form.get("GOAL") == "the teacher's goal" and kept == ["GOAL"]
    assert form.part(1).box == "matrix" and "PART 1 BOX" in changed


def test_mistake_rows_replace_the_part_s_list_and_scores_are_checked():
    form = from_rows(ROWS)
    form, _c, _k = apply_rows(form, read_rows("PART 1 MISTAKE | x | 0.5 | half\nPART 1 MISTAKE | y | 50% | also"), ASSISTANT)
    assert [(m.expression, m.score) for m in form.part(1).mistakes] == [("x", "0.5"), ("y", "0.5")]
    with pytest.raises(ReplyError, match="score"):
        apply_rows(form, read_rows("PART 1 MISTAKE | x | 1.5 | more than full marks"), ASSISTANT)


def test_a_mistake_whose_expression_has_bars_reads_up_to_its_score():
    # A community bank's question (2026-11-27): a mistake written as a regular expression, `(intercept|cut)s?`,
    # made the plan code wrote unreadable: its second cell wasn't a score.
    form = from_rows(ROWS)
    form, _c, _k = apply_rows(form, read_rows('PART 1 MISTAKE | regex_match("(intercept|cut)s?", ans1) | 0 | which axis'),
                              ASSISTANT)
    assert [(m.expression, m.score, m.hint) for m in form.part(1).mistakes] == [
        ('regex_match("(intercept | cut)s?", ans1)', "0", "which axis")]


def test_removing_a_part_moves_the_later_ones_up_and_their_follow_through():
    form = from_rows(ROWS + "\nPART 3 ASK | its value at x=2\nPART 3 BOX | numerical\nPART 3 ACCEPT | any equivalent form\nPART 3 FOLLOWS | part 2")
    form, _c, _k = apply_rows(form, read_rows("PART 1 | (remove)"), PERSON)
    assert [p.number for p in form.parts] == [1, 2]
    assert form.part(1).follows == "" and form.part(2).follows == "part 1"
    assert form.origin.get("PART 2 FOLLOWS") == CODE


def test_a_part_beyond_the_next_one_is_refused():
    with pytest.raises(ReplyError, match="no part 4"):
        apply_rows(from_rows(ROWS), read_rows("PART 4 ASK | too far"), ASSISTANT)


def test_the_accept_menu_reads_its_entries_and_their_numbers():
    assert accept_category("rounded to 3 significant figures") == ("sig figs", "3")
    assert accept_category("within 0.01 of the answer") == ("tolerance", "0.01")
    assert accept_category("factored form")[0] == "factored"
    assert accept_category("other: a vector parallel to v")[0] == "other"
    assert accept_category("whatever the student likes") == ("", "")


def test_problems_name_what_is_missing_and_what_breaks_a_rule():
    form = from_rows("PART 1 ASK | x\nPART 1 BOX | slider\nPART 1 ACCEPT | close enough\nPART 1 MISTAKE | y | 0\n"
                     "PARAMETER simp | integer 1..3\nPARAMETER mu | integer 1..3\nPART 2 ASK | z\nPART 2 BOX | boolean\nPART 2 ACCEPT | the right option\n"
                     "PART 2 FOLLOWS | part 3")
    found = dict(problems(form))
    assert "GOAL" in found
    assert "slider" in found["PART 1 BOX"]
    assert "menu" in found["PART 1 ACCEPT"]
    assert "hint" in found["PART 1 MISTAKES"]
    assert "keeps for itself" in found["PARAMETER simp"]
    assert "`mu1`" in found["PARAMETER mu"], "students may type mu (2026-12-29)"
    assert "earlier part" in found["PART 2 FOLLOWS"]
    assert "equally often" in found["CASES"]
    assert not problems(from_rows(ROWS))


def test_silent_marks_allowed_lets_a_mistake_go_without_a_hint():
    form = from_rows(ROWS.replace(" | the derivative of a product is not the product of the derivatives", "")
                     + "\nMARKING | penalty 0; Silent marks: allowed")
    assert not problems(form)


def test_the_goal_and_the_parts_wait_for_the_person_and_the_rest_shows_as_proposed():
    form = from_rows(ROWS, ASSISTANT)
    assert unconfirmed(form) == ["GOAL", "PART 1 ASK", "PART 2 ASK"]
    assert "PART 1 BOX" in chosen(form)
    shown = render(form)
    assert "* = proposed by the assistant" in shown and "KEYWORDS" not in shown


def test_today_s_plan_is_written_from_the_form_with_every_section():
    text = to_plan_text(from_rows(ROWS + "\nKEYWORDS | zzsearchword"))
    for heading in ("GOAL (non-negotiable):", "STRUCTURE (non-negotiable):", "RANDOMIZATION (negotiable):",
                    "ANSWER TESTS (negotiable):", "FEEDBACK (negotiable):", "PRT/QTEST SUGGESTIONS:",
                    "REFERENCE POINTERS (optional):"):
        assert heading in text
    assert text.splitlines()[-1].startswith("ADDITIONAL LANGUAGES (optional):")
    assert "(2) its value at x=1 (may use the answer of part 1: follow-through)" in text
    assert "rounded to 3 significant figures" in text and "zzsearchword" not in text


def test_the_teacher_s_mistake_rows_change_or_add_one_each_and_remove_one_only_when_told():
    # The bench, 2026-11-05, B2: the listener rewrote only the mistake the teacher named, and the
    # replace rule dropped the others, three times in one conversation.
    form = from_rows("PART 1 ASK | a\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\n"
                     "PART 1 MISTAKE | x | 0 | h1\nPART 1 MISTAKE | y | 0 | h2")
    form, changed, _k = apply_rows(form, read_rows("PART 1 MISTAKE | y | 0.5 | h3\nPART 1 MISTAKE | z | 0 | h4\n"
                                                   "PART 1 MISTAKE | x | (remove)"), PERSON, mistakes="merge")
    assert [(m.expression, m.score, m.hint) for m in form.part(1).mistakes] == [("y", "0.5", "h3"), ("z", "0", "h4")]
    assert "PART 1 MISTAKES" in changed


def test_a_mistake_row_with_a_fourth_cell_goes_back_naming_marking():
    # The bench, 2026-11-05, B2: `| 0.5 | penalty 0.1 | hint` put the penalty into the hint.
    form = from_rows("PART 1 ASK | a\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form")
    with pytest.raises(ReplyError, match="MARKING"):
        apply_rows(form, read_rows("PART 1 MISTAKE | x | 0.5 | penalty 0.1 | the hint"), PERSON, mistakes="merge")


def test_a_known_field_written_with_a_colon_reads_as_its_row():
    # The bench, 2026-11-05, B2: `GOAL: ...` three times running, and the goal was never drafted.
    rows = read_rows("GOAL: the derivative of a power\nPART 1 ASK: the derivative")
    assert [(r.key, r.cells) for r in rows] == [("GOAL", ["the derivative of a power"]), ("PART 1 ASK", ["the derivative"])]
    with pytest.raises(ReplyError, match="line 1"):
        read_rows("Note: this is prose")


def test_remove_where_a_small_model_puts_it_has_one_reading():
    # The bench, 2026-11-05 (B72, B76, B68): `(remove)` in a mistake's last cell, on a value, on a part's ask.
    form = from_rows(ROWS + "\nCASES | balanced")
    form, _c, _k = apply_rows(form, read_rows("PART 1 MISTAKE | 2*x*a*e^(a*x) | 0 | (remove)\nPARAMETER a | (remove)\n"
                                              "CASES | (remove)"), PERSON, mistakes="merge")
    assert form.part(1).mistakes == [] and form.parameter("a") is None and not form.get("CASES")
    form, _c, _k = apply_rows(form, read_rows("PART 2 ASK | (remove)"), PERSON, mistakes="merge")
    assert [p.number for p in form.parts] == [1]


def test_a_value_that_repeats_its_label_loses_it_and_a_one_value_field_takes_one():
    form, _c, _k = apply_rows(from_rows(ROWS), read_rows("PART 2 FOLLOWS | Uses the answer of: part 1"), PERSON)
    assert form.part(2).follows == "part 1"
    with pytest.raises(ReplyError, match="has one value"):
        apply_rows(from_rows(ROWS), read_rows("PART 2 FOLLOWS | part 1 | 1"), PERSON)


def test_a_hint_with_bars_in_it_stays_whole():
    form, _c, _k = apply_rows(from_rows(ROWS), read_rows("PART 1 MISTAKE | x | 0 | the size |x| is not x"), PERSON,
                              mistakes="merge")
    assert form.part(1).mistakes[-1].hint == "the size | x | is not x"


def test_decimal_values_with_an_exact_answer_are_asked_about():
    # The bench, 2026-11-05, B73: masses of 0.4 kg and "any equivalent form".
    form = from_rows("GOAL | g\nPARAMETER m | one of 0.4, 0.6\nPART 1 ASK | v\nPART 1 BOX | numerical\nPART 1 ACCEPT | any equivalent form")
    assert "PART 1 ROUNDING" in dict(problems(form))
    form = from_rows("GOAL | g\nPARAMETER m | one of 0.4, 0.6\nPART 1 ASK | v\nPART 1 BOX | numerical\nPART 1 ACCEPT | within 1% of the answer")
    assert not problems(form)


def test_rows_code_stored_with_a_bar_inside_a_value_read_back():
    # Round 2 of the bench, 2026-11-05: a library entry's `PART 1 ASK | ... |x| ...` stopped the plan index.
    assert from_rows("PART 1 ASK | find |x| when x = -2").part(1).ask == "find | x | when x = -2"


def test_a_task_that_names_its_form_graded_as_any_equivalent_answer_is_asked_about():
    # The bench, 2026-11-05, B61: "decompose into partial fractions" with any equivalent form, so the question's
    # own expression would score.
    form = from_rows("GOAL | g\nPART 1 ASK | Decompose f into partial fractions\nPART 1 BOX | algebraic\n"
                     "PART 1 ACCEPT | any equivalent form")
    assert "partial fractions" in dict(problems(form))["PART 1 FORM"]
    assert "PART 1 FORM" in dict(problems(from_rows(
        "GOAL | g\nPART 1 ASK | Scomponi in fattori p(x)\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form")))
    assert not problems(from_rows(
        "GOAL | g\nPART 1 ASK | Factor p(x)\nPART 1 BOX | algebraic\nPART 1 ACCEPT | factored form"))


def test_a_row_scoring_full_marks_is_another_right_answer():
    # Round 4 of the bench, 2026-11-05, B10: the teacher wanted the expanded line to score 1.
    form, _c, _k = apply_rows(from_rows(ROWS), read_rows("PART 1 MISTAKE | expand(2*x*e^(a*x)+a*x^2*e^(a*x)) | 1"),
                              PERSON, mistakes="merge")
    assert not problems(form), "no hint needed for a right answer"
    assert "(also right)" in render(form) and "also right (full marks)" in to_plan_text(form)


# --- A part with several answer boxes (the bench, 2026-11-05, B81: "Part 2 gives x, y and z as three boxes") ---

SYSTEM = """GOAL | Solve a 3x3 system with a parameter
PART 1 ASK | the value k0 where the rank drops
PART 1 BOX | algebraic
PART 1 ACCEPT | any equivalent form
PART 1 ANSWER | k0
PART 2 ASK | the solution at k = k1
PART 2 BOX x | algebraic
PART 2 ANSWER x | sol[1]
PART 2 ACCEPT x | any equivalent form
PART 2 BOX y | algebraic
PART 2 ANSWER y | sol[2]
PART 2 ACCEPT y | any equivalent form
PART 2 BOX z | algebraic
PART 2 ANSWER z | sol[3]
PART 2 ACCEPT z | any equivalent form
PART 2 FOLLOWS | part 1
PART 2 MISTAKE y | -sol[2] | 0 | check the sign"""


def test_a_part_s_named_boxes_read_as_one_part_and_round_trip():
    form = from_rows(SYSTEM)
    assert len(form.parts) == 2
    two = form.part(2)
    assert [(b.name, b.kind, b.answer) for b in two.boxes] == [("x", "algebraic", "sol[1]"), ("y", "algebraic", "sol[2]"),
                                                               ("z", "algebraic", "sol[3]")]
    assert [m.expression for m in two.named("y").mistakes] == ["-sol[2]"] and not two.named("x").mistakes
    assert to_rows(from_rows(to_rows(form))) == to_rows(form)
    assert form.part(1).box == "algebraic" and form.part(1).boxes[0].name == "", "a part's only box has no name"


def test_the_first_named_row_names_a_part_s_only_box_and_keeps_what_it_held():
    form = from_rows("PART 1 ASK | the point\nPART 1 BOX | numerical\nPART 1 ANSWER | a", who=PERSON)
    form, changed, _kept = apply_rows(form, read_rows("PART 1 BOX x | numerical\nPART 1 BOX y | numerical\n"
                                                      "PART 1 ANSWER y | b"), PERSON)
    boxes = form.part(1).boxes
    assert [(b.name, b.answer) for b in boxes] == [("x", "a"), ("y", "b")]
    assert form.origin.get("PART 1 ANSWER x") == PERSON and "PART 1 ANSWER" not in form.origin
    assert "PART 1 BOX y" in changed


def test_a_row_without_a_box_name_on_a_part_with_several_goes_back_naming_them():
    with pytest.raises(ReplyError, match="part 2 has the boxes x, y, z: name the box"):
        apply_rows(from_rows(SYSTEM), read_rows("PART 2 ANSWER | sol"), ASSISTANT)
    with pytest.raises(ReplyError, match="no field called"):
        read_rows("PART 2 ASK x | what")


def test_a_named_box_removed_or_emptied_goes_and_its_mistakes_with_it():
    form, _c, _k = apply_rows(from_rows(SYSTEM), read_rows("PART 2 BOX y | (remove)"), PERSON)
    assert [b.name for b in form.part(2).boxes] == ["x", "z"] and not form.part(2).all_mistakes()
    form, _c, _k = apply_rows(form, read_rows("PART 2 BOX z | (none)"), PERSON)
    assert [b.name for b in form.part(2).boxes] == ["x"]
    form, _c, _k = apply_rows(form, read_rows("PART 2 BOX | numerical"), PERSON)
    assert form.part(2).boxes[0].kind == "numerical", "one box left: a row without a name is about it"


def test_the_teacher_s_mistake_rows_for_one_box_leave_the_other_boxes_mistakes():
    form, _c, _k = apply_rows(from_rows(SYSTEM), read_rows("PART 2 MISTAKE x | -sol[1] | 0 | the sign"), PERSON,
                              mistakes="merge")
    two = form.part(2)
    assert [m.expression for m in two.named("x").mistakes] == ["-sol[1]"]
    assert [m.expression for m in two.named("y").mistakes] == ["-sol[2]"]


def test_problems_name_the_box_and_a_box_row_naming_several_kinds_says_how():
    form = from_rows(SYSTEM.replace("PART 2 ACCEPT y | any equivalent form\n", ""))
    found = dict(problems(form))
    assert found["PART 2 ACCEPT y"] == "part 2's box y doesn't say what counts as a right answer"
    form = from_rows("GOAL | g\nPART 1 ASK | a\nPART 1 BOX | algebraic, algebraic, algebraic\nPART 1 ACCEPT | any equivalent form")
    assert "a row for each, named: `PART 1 BOX x | algebraic`" in dict(problems(form))["PART 1 BOX"]


def test_the_person_reads_the_boxes_and_today_s_plan_names_them():
    form = from_rows(SYSTEM)
    shown = render(form)
    assert "  - Box y:\n    - Answer box: algebraic\n    - Right answer: sol[2]" in shown
    plan = to_plan_text(form)
    assert "(2) the solution at k = k1 (answer boxes: x, y, z) (may use the answer of part 1" in plan
    assert "Part 2, box y: algebraic answer box; counts as right: any equivalent form; right answer sol[2]" in plan
    assert "Part 2: box y: mistake `-sol[2]`, scores 0, hint: check the sign" in plan


def test_a_description_is_the_plan_without_tags_with_what_a_student_sees_and_notes_and_gives_the_plan_back():
    # Michele, 2026-11-28: the working plan becomes the description, which holds the plan and something more.
    from agents.plan_form import plan_from_description, to_description_text
    form = from_rows("GOAL | the slope of a tangent\nPART 1 BOX | algebraic\nPART 1 ASK | the slope\n"
                     "PART 2 BOX | numerical\nPART 2 ASK | the intercept\nSOLUTION | shown")
    text = to_description_text(form, "- the draw starts at 1.")
    assert text.startswith("GOAL: the slope of a tangent")
    assert "DESCRIPTION: 2 parts: (1) the slope, one algebraic box; (2) the intercept, one numerical box." in text
    assert "A worked solution is shown after the attempt." in text
    assert text.endswith("IMPLEMENTATION NOTES: - the draw starts at 1.") and "negotiable" not in text
    plan = plan_from_description(text)
    assert "DESCRIPTION:" not in plan and "IMPLEMENTATION NOTES" not in plan
    assert plan.startswith("GOAL: the slope of a tangent") and "STRUCTURE:" in plan and "FEEDBACK:" in plan
    # A plan in today's shape, its tags on, is its own plan.
    assert plan_from_description(to_plan_text(form)) == to_plan_text(form).strip()


def test_a_description_written_by_code_ends_with_its_search_words():
    """2026-11-29: the plan words are part of the plan, as its last section, KEYWORDS."""
    from agents.plan_form import CODE, from_rows, to_description_text
    from agents.plan_search import plan_keywords
    form = from_rows("GOAL | the mean of a list\nCOURSE | first-year statistics\nKEYWORDS | mean, average\n"
                     "PART 1 ASK | the mean\nPART 1 BOX | algebraic", CODE)
    text = to_description_text(form)
    assert text.rstrip().endswith("KEYWORDS: first-year statistics, mean, average")
    assert plan_keywords(text) == "first-year statistics, mean, average"
    assert "KEYWORDS:" not in to_description_text(from_rows("GOAL | x", CODE)), "none when it has none"
