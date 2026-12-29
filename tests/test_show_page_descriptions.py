"""
The assistants' words for the app's places (the UI restructure, 2026-10-30,
docs/ui_restructure.md §8.4 and its "Turned down" note): each show_page
description (agents/show_page_tool.py) names the place its page sits under in
the top bar, so an assistant says "Assistants › Rules" where the person
reads it. The descriptions stay written text (the packaged server ships no
web sources to read them from); this test is what ties them to the bar.

Kept apart from tests/test_show_page_tool.py, which checks the tool's
behaviour and its addresses.
"""

import json
from pathlib import Path

import pytest

from agents.show_page_tool import PAGES, _described

PAGES_JSON = Path(__file__).resolve().parent.parent / "webapp" / "web" / "src" / "shell" / "pages.json"

# The place in the top bar each page an assistant can open sits under (docs/ui_restructure.md §2.4).
PLACE_OF = {
    "overview": "Overview",
    "questions": "Questions", "question": "Questions", "editor": "Questions", "plan": "Questions",
    "new_question": "Questions", "blank_question": "Questions", "conversation": "Questions", "materials": "Questions", "analysis": "Questions", "document": "Questions", "set": "Questions",
    "requests": "Issues", "request": "Issues", "batch": "Issues", "drafts": "In progress",
    "quizzes": "Questions", "quiz": "Questions", "quiz_editor": "Questions",
    "rules": "Assistants", "agents": "Assistants", "pipeline": "Assistants", "documentation": "Assistants",
    "settings": "Settings",
}
# Pages with no place: a developers' page, and the two moves.
NO_PLACE = {"design", "back", "forward"}


def test_every_page_an_assistant_can_open_has_a_place():
    assert set(PAGES) == set(PLACE_OF) | NO_PLACE, "a page added to show_page needs its place here and in pages.json"


@pytest.mark.parametrize("page", sorted(PLACE_OF))
def test_each_description_names_its_pages_place(page):
    assert PLACE_OF[page] in PAGES[page], f"{page}: {PAGES[page]!r} should say it is under {PLACE_OF[page]}"


def test_the_places_and_tabs_have_the_bars_names():
    assert PAGES["drafts"].startswith("a bank's In progress page")
    assert PAGES["requests"].startswith("a bank's Issues page")
    assert PAGES["agents"].startswith("Assistants › Instructions")
    assert PAGES["documentation"].startswith("Assistants › Reference pages")
    assert PAGES["quizzes"].startswith("a bank's quizzes, under Questions")
    assert "Download for Moodle" in PAGES["questions"], "the Moodle tab's download is on Questions since 2026-11-09"
    assert PAGES["pipeline"].endswith("the one place to change them")
    assert "costs" not in PAGES["batch"], "a batch's page shows no costs since 2026-10-23"


def test_what_the_assistant_hears_names_the_place_too():
    assert _described("drafts", {"bank_name": "B"}) == "the In progress page of the bank 'B'"
    assert _described("requests", {"bank_name": "B"}) == "the Issues page of the bank 'B'"
    assert _described("quizzes", {"bank_name": "B"}) == "the Quizzes page of the bank 'B'"
    assert _described("agents", {"agent": "planner", "part": "planner/3_talk.md"}) == \
        "Assistants › Instructions, planner (planner/3_talk.md)"
    assert _described("agents", {}) == "Assistants › Instructions"
    assert _described("rules", {"bank_name": "B"}) == "Assistants › Rules of the bank 'B'"
    # Pages that show one thing keep their own words.
    assert _described("question", {"bank_name": "B", "relative_path": "a/q.xml"}) == "the question “q” of the bank 'B'"


def _entries(value) -> list:
    """A list of entries, whether pages.json keeps them as a list or as {id: entry}."""
    if isinstance(value, dict):
        return [dict(entry, id=entry.get("id", key)) for key, entry in value.items() if isinstance(entry, dict)]
    return [entry for entry in value or [] if isinstance(entry, dict)]


@pytest.mark.skipif(not PAGES_JSON.exists(), reason="shell/pages.json is the shell slice's (S0); checked once both land")
def test_the_places_here_are_the_page_lists():
    """The page list (webapp/web/src/shell/pages.json) is where a place is renamed or a page moved: this follows it."""
    listed = json.loads(PAGES_JSON.read_text(encoding="utf-8"))
    places = {p.get("id"): p.get("label", p.get("id")) for p in _entries(listed.get("places"))}
    checked = 0
    for page in _entries(listed.get("pages")):
        agent = page.get("agent")
        if agent not in PLACE_OF or not page.get("place"):
            continue
        label = places.get(page["place"], page["place"])
        assert str(label).casefold() == PLACE_OF[agent].casefold(), \
            f"pages.json puts {agent} under {label!r}: say so in its show_page description and in PLACE_OF here"
        checked += 1
    assert checked >= 10, "pages.json names the assistants' pages by their `agent` names"
