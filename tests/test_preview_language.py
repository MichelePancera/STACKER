"""
agents/preview_service.py — which language a multilingual question's
preview renders in.

STACK-API rendered [[lang]] blocks as an English-language reader
would see them, with no request parameter to change that (probed
2026-09-24; since 2026-06's it takes `lang`), so the Italian half of every bilingual question in the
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
    assert "[[lang code='it,en']]Trova x." in xml   # an API that takes `lang` reads it, an older one reads en
    assert "[[lang code=\"it,en\"]]Bravo." in xml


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


def test_stack_says_its_own_words_in_the_language_shown():
    """A student who read French met "Your last answer was interpreted as follows" (T47, 2026-12-30)."""
    from webapp.server.preview import _stack_body
    assert _stack_body(BILINGUAL.replace("'stack'", '"stack"'), 1, "it", {})["lang"] == "it"
    italian = BILINGUAL.replace("'stack'", '"stack"')
    italian = italian[:italian.index("<questiontext>")] + "<questiontext><text>Trova la derivata della funzione \\(f\\), con il suo dominio.</text></questiontext></question></quiz>"
    assert _stack_body(italian, 1, None, {})["lang"] == "it"
    assert _stack_body(MONOLINGUAL.replace("'stack'", '"stack"'), 1, None, {})["lang"] == "en"


def test_the_language_a_question_is_written_in():
    from agents.preview_service import written_in
    said = {"fr": "Résoudre l'équation \\(2y=8\\) pour \\(y\\). Donnez une réponse exacte.", "de": "Berechnen Sie die Ableitung der Funktion.",
            "es": "Calcula la derivada de la función.", "en": "Find x. What is the value of y?", "it": "Calcola la derivata della funzione."}
    for code, words in said.items():
        assert written_in(f"<questiontext><text>{words}</text></questiontext>") == code, code
    assert written_in("<questiontext><text>\\(x+1\\)</text></questiontext>") == "en"
