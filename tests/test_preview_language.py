"""
agents/preview_service.py — which language a multilingual question's
preview renders in.

STACK-API always renders [[lang]] blocks as an English-language reader
would see them, with no request parameter to change that (probed
2026-09-24), so the Italian half of every bilingual question in the
linear-algebra bank could never be looked at in the preview. The switch
works by renaming the language codes in the preview copy only — these
tests pin that it renames exactly the codes it should and nothing else.
"""

from agents.preview_service import question_languages, with_preview_language


BILINGUAL = (
    "<quiz><question type='stack'>"
    "<questiontext><text>"
    "[[lang code='en']]Find x.[[/lang]][[lang code='it']]Trova x.[[/lang]]"
    "</text></questiontext>"
    "<generalfeedback><text>"
    "[[lang code=\"en,other\"]]Well done.[[/lang]][[lang code=\"it\"]]Bravo.[[/lang]]"
    "</text></generalfeedback>"
    "</question></quiz>"
)

MONOLINGUAL = "<quiz><question type='stack'><questiontext><text>Find x.</text></questiontext></question></quiz>"


def test_languages_are_listed_in_order_of_first_appearance():
    assert question_languages(BILINGUAL) == ["en", "it"]


def test_other_is_a_fallback_not_a_language():
    """'other' must never be offered as something to switch to."""
    assert "other" not in question_languages(BILINGUAL)


def test_a_question_without_lang_blocks_has_no_languages():
    assert question_languages(MONOLINGUAL) == []


def test_choosing_italian_makes_its_blocks_the_ones_the_api_shows():
    xml = with_preview_language(BILINGUAL, "it")
    assert "[[lang code='en']]Trova x." in xml
    assert "[[lang code=\"en\"]]Bravo." in xml


def test_choosing_italian_hides_the_english_blocks_but_keeps_the_fallback():
    """The 'other' fallback stays exactly as it was — STACK decides when it shows."""
    xml = with_preview_language(BILINGUAL, "it")
    assert "[[lang code='hidden-en']]Find x." in xml
    assert "[[lang code=\"hidden-en,other\"]]Well done." in xml


def test_choosing_the_apis_own_language_changes_nothing():
    assert with_preview_language(BILINGUAL, "en") == BILINGUAL


def test_only_the_lang_codes_change():
    """The question's text, and everything around it, is left alone."""
    xml = with_preview_language(BILINGUAL, "it")
    for text in ("Find x.", "Trova x.", "Well done.", "Bravo.", "<generalfeedback>"):
        assert text in xml
