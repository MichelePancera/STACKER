"""tools/publish_banks.py: what the public copy of a bank leaves out of a description."""

import tools.publish_banks as publish

PLAN = """GOAL: Find a gradient.
IMPLEMENTATION NOTES: The key is 30 where the table gives 3: a fragile spot.
KEYWORDS: gradient
QUALITY: 2 the key looks wrong"""


def test_the_notes_an_ai_wrote_are_left_out_and_a_contributed_question_keeps_its_own():
    # A community bank's questions and the open bank's own were described by an AI reading them (issue #80).
    for name, where in (("STACKER-bank-calculus", "stacker/Week-1/Slope/Slope_description.md"),
                        ("STACKER-open-bank", "questions/Topics/Calculus/tangent/tangent_description.md"),
                        ("STACKER-open-bank", "library:Topics/Calculus/tangent")):
        trimmed = publish.trim_plan(PLAN, publish.notes_out(name, where))
        assert "IMPLEMENTATION NOTES" not in trimmed and "fragile" not in trimmed, where
        assert "KEYWORDS: gradient" in trimmed and trimmed.endswith("QUALITY: 2"), where

    # A contributed one came with the description its teacher approved: only the score's prose goes.
    for where in ("questions/contributed/calculus/slope/slope_description.md",
                  "questions\\contributed\\calculus\\slope\\slope_description.md", "open:contributed/calculus/slope"):
        kept = publish.trim_plan(PLAN, publish.notes_out("STACKER-open-bank", where))
        assert "IMPLEMENTATION NOTES: The key is 30" in kept and kept.endswith("QUALITY: 2"), where


def test_a_held_back_question_leaves_the_examples_catalog_too_where_it_goes_by_its_library_key():
    held = "Week-10/PT-10-8-_Given-enclosed-area_-find-coeff-_quadratic"
    key = "Week-10/PT-10-8-(Given-enclosed-area,-find-coeff-(quadratic))"
    plans = [{"id": "library:" + key, "path": held}, {"id": "library:Week-10/PT-10-9", "path": "Week-10/PT-10-9"}]
    catalog = [{"id": key, "source": key + ".xml"}, {"id": "Week-10/PT-10-9"}]
    assert publish.without_held(plans, held, plans) == plans[1:]
    assert publish.without_held(catalog, held, plans) == catalog[1:], "its folder's name isn't its catalog id"
