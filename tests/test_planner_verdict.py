"""agents/planner_verdict.py: the closing words of real reviews (runs of October to December 2026)."""

import pytest

from agents.planner_verdict import FINE, OBJECTS, UNSURE, says


@pytest.mark.parametrize("words", [
    "I would **approve**. Say if you want a change instead.",
    "Nothing that should block merging. If you are happy with it as is, say to approve.",
    "This is ready to merge as it stands. The dummy check is harmless; not worth a rebuild unless you want it stripped.",
    "I would **approve** as is. Worth changing only if you want separate mistake nodes.",
    "The draft matches the plan. If you want it merged as is, say approve; if you want that extra branch, say so and we retry.",
])
def test_a_clear_yes_is_fine(words):
    assert says(words) == FINE


@pytest.mark.parametrize("words", [
    "**Suggested decision:** REJECT and keep the draft. Do you want me to reject it with that feedback, or pause it?",
    "I would not merge this as-is. Say if you want a retry with that, or to approve anyway.",
    "Shall I send that back to the Author?",
    "My recommendation is to drop the b/c note, and rebuild. Do you want that?",
    "Want a retry for that, or merge as is? I would send it back to tidy display.",
    "Cannot approve while F1 stands.",
])
def test_a_clear_no_objects_even_when_it_offers_to_approve_anyway(words):
    assert says(words) == OBJECTS


@pytest.mark.parametrize("words", [
    "Treat that as **intended** (keep the draft) or **bug** (exclude it so the four hints stay distinct)?",
    "Approving would merge a second copy. If you still want this draft in the bank, say **approve**; otherwise pause or abandon.",
    "",
])
def test_anything_else_is_the_persons_to_read(words):
    assert says(words) == UNSURE


def test_only_the_closing_words_count():
    assert says("Last round I would reject this. " + "It is all right now. " * 60 + "I would merge this.") == FINE
