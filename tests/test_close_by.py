"""Quick looks in the banks before it writes (agents/close_by.py, 2026-12-29)."""

from types import SimpleNamespace

import pytest

from agents import close_by


@pytest.fixture
def banks(monkeypatch):
    def entry(title, words):
        return SimpleNamespace(title=title, words=words, description=f"It asks about {words}.")
    surds = entry("Simplifying surds, rationalise denominator", "fractions radicals square roots simplify")
    dice = entry("Probability 1.2", "dice causes of an event")
    monkeypatch.setattr("agents.plan_search.search_text", lambda e: e.words)
    monkeypatch.setattr("agents.similar_questions.where_from", lambda e: "the open bank (algebra/x.xml, CC BY-SA)")
    monkeypatch.setattr("agents.similar_questions.default_index", lambda: SimpleNamespace(propose=lambda words, k: [(surds, 1.0), (dice, 0.9)]))
    monkeypatch.setattr(close_by, "fields_of", lambda e: f"QUESTIONTEXT:\n{e.title}")
    return SimpleNamespace(surds=surds, dice=dice)


def test_the_closest_question_goes_to_the_author_and_is_named_in_the_chat(banks):
    said = []
    text = close_by.look("Simplifying fractions with radicals", lambda agent, event, message, **more: said.append((event, more)))
    assert "QUESTIONTEXT:\nSimplifying surds" in text and "Probability" not in text
    assert said == [("close_by", {"console": False, "found": ["Simplifying surds, rationalise denominator (the open bank)"], "used": banks.surds.title,
                                  "cards": [{"title": banks.surds.title, "where": "the open bank", "asks": banks.surds.description}]})]


def test_the_best_of_a_bad_lot_is_not_close(banks):
    """The index's scores are relative: "causes of the French revolution" found a question on probability at 1.0."""
    said = []
    assert close_by.look("Causes of the French revolution", lambda *a, **k: said.append(a)) == "" and not said


def test_without_an_index_or_with_a_broken_one_the_question_is_written_as_before(monkeypatch):
    monkeypatch.setattr("agents.similar_questions.default_index", lambda: None)
    assert close_by.look("Fractions") == ""

    def broken():
        raise OSError("mid-pull")
    monkeypatch.setattr("agents.similar_questions.default_index", broken)
    assert close_by.look("Fractions") == ""


def test_one_word_of_two_is_not_close(banks, monkeypatch):
    """T08 on Haiku, 2026-12-29: for "Vertex of a parabola" the Author got, and wrote, where one crosses the axis."""
    axis = SimpleNamespace(title="Where a parabola crosses the axis", words="graph roots", description="")
    monkeypatch.setattr("agents.similar_questions.default_index", lambda: SimpleNamespace(propose=lambda words, k: [(axis, 1.0)]))
    assert close_by.look("Vertex of a parabola") == ""
    assert "crosses" in close_by.look("Where a parabola crosses")
