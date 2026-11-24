"""
agents/preview_service.py and ui/interactive_preview.py — which random variant the preview renders.

Regression cover for a bug that hid the single most important property of
a STACK question. The vendored stackapicalls.js picks a seed at random from
those present in the XML; ensure_deployed_seed injects exactly one when a
question deploys none; and 9 of the 10 questions in the bank are randomized
and deploy none. So the "random" pick was always a pick from a list of one,
and every preview of those questions, in every session, showed variant 1 and
nothing else — in a panel whose entire job is checking that randomization
produces sensible questions.
"""

from agents.preview_service import deployed_seeds, with_preview_seed
from ui.interactive_preview import build_interactive_preview_html


RANDOMIZED = (
    "<quiz><question type='stack'>"
    "<name><text>T</text></name>"
    "<questionvariables><text>a: rand(5);</text></questionvariables>"
    "</question></quiz>"
)

WITH_OWN_SEEDS = (
    "<quiz><question type='stack'><name><text>T</text></name>"
    "<deployedseed>649789725</deployedseed>"
    "<deployedseed>621911308</deployedseed>"
    "</question></quiz>"
)


def test_a_question_deploying_no_seeds_reports_none():
    """The normal case here — Author is never asked to choose seeds."""
    assert deployed_seeds(RANDOMIZED) == []


def test_a_questions_own_seeds_are_read_in_order():
    """A question exported from a real Moodle can carry several genuine ones."""
    assert deployed_seeds(WITH_OWN_SEEDS) == [649789725, 621911308]


def test_forcing_a_seed_leaves_exactly_that_one_deployed():
    """
    Exactly one, so the browser's random-pick-from-the-list is
    deterministic and the panel can honestly say which variant is on screen.
    """
    assert deployed_seeds(with_preview_seed(RANDOMIZED, 7)) == [7]


def test_forcing_a_seed_replaces_the_questions_own_seeds():
    assert deployed_seeds(with_preview_seed(WITH_OWN_SEEDS, 3)) == [3]


def test_different_seeds_produce_different_xml():
    """If they didn't, "show another variant" would be a lie."""
    assert with_preview_seed(RANDOMIZED, 1) != with_preview_seed(RANDOMIZED, 2)


def test_nothing_but_the_seed_changes_between_variants():
    """
    The preview must show the question as authored — a seed swap that
    perturbed anything else would make the panel untrustworthy for exactly
    the checking it exists to support.
    """
    one = with_preview_seed(WITH_OWN_SEEDS, 1)
    two = with_preview_seed(WITH_OWN_SEEDS, 2)
    assert one.replace("<deployedseed>1</deployedseed>", "") == two.replace("<deployedseed>2</deployedseed>", "")


def test_the_question_content_survives_a_seed_swap():
    seeded = with_preview_seed(RANDOMIZED, 42)
    assert "rand(5)" in seeded
    assert "<name><text>T</text></name>" in seeded


def test_seeding_is_idempotent_and_does_not_stack_up_tags():
    """Re-seeding an already-seeded question must not leave two seeds behind."""
    once = with_preview_seed(RANDOMIZED, 1)
    twice = with_preview_seed(once, 1)
    assert deployed_seeds(twice) == [1]
    assert twice.count("<deployedseed>") == 1


def test_xml_with_no_question_close_tag_is_returned_rather_than_corrupted():
    """Garbage in shouldn't become differently-shaped garbage out."""
    assert with_preview_seed("not xml at all", 1) == "not xml at all"


def test_identical_calls_reuse_the_cached_html():
    """
    Regression cover for a confirmed live bug (2026-07-23): the preview
    panel used to rebuild this HTML — and with it, tear down and reload
    the embedded MathJax/Bootstrap CDN scripts and re-hit the STACK API
    from the browser — on every ~1s fragment tick, whether or not the
    draft on screen had actually changed. That made the whole UI go slow
    and flash gray/white on a steady cadence. build_interactive_preview_html
    is now lru_cache'd on (xml, seed), so a repeat call with the same
    arguments must hand back the exact same string object rather than
    building a new one.
    """
    build_interactive_preview_html.cache_clear()
    first = build_interactive_preview_html(RANDOMIZED, seed=1)
    second = build_interactive_preview_html(RANDOMIZED, seed=1)
    assert first is second


def test_a_different_seed_is_not_served_from_the_other_seeds_cache_entry():
    build_interactive_preview_html.cache_clear()
    one = build_interactive_preview_html(RANDOMIZED, seed=1)
    two = build_interactive_preview_html(RANDOMIZED, seed=2)
    assert one != two


def test_the_preview_has_a_fill_in_correct_responses_button_backed_by_the_render_reply():
    """Moodle's own button, rebuilt (2026-09-09): the teacher answers come from the render reply the vendored script now keeps."""
    import os
    build_interactive_preview_html.cache_clear()
    html = build_interactive_preview_html(RANDOMIZED, seed=1)
    assert 'value="Fill in correct responses"' in html
    assert "function fillCorrectResponses(qprefix)" in html
    assert "samplesolution" in html
    vendored = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "preview_assets", "stackapicalls.js",
    )
    assert "window.stackLastRenderInputs[qprefix] = inputs;" in open(vendored, encoding="utf-8").read()


# --- idnumber and tags shown above the preview (2026-09-25) ---------------

from agents.question_model import question_identity


def test_idnumber_and_tags_are_read_from_the_question():
    xml = (
        "<quiz><question type='stack'><name><text>T</text></name>"
        "<idnumber>U4.10</idnumber>"
        "<tags><tag><text>unit4</text></tag><tag><text><![CDATA[linear systems]]></text></tag></tags>"
        "</question></quiz>"
    )
    assert question_identity(xml) == ("U4.10", ["unit4", "linear systems"])


def test_a_question_with_neither_reports_empty():
    assert question_identity(RANDOMIZED) == ("", [])


def test_unparseable_xml_reports_empty_instead_of_raising():
    """A half-written draft must not break the panel — the preview reports the real error."""
    assert question_identity("<quiz><question>") == ("", [])


# --- the live preview: one page that stays, the question in a mailbox (2026-09-29) ---

from agents.preview_service import prepared_preview_xml  # noqa: E402
from ui.interactive_preview import (  # noqa: E402
    PREVIEW_MAILBOX_ID,
    build_live_preview_host_html,
    preview_mailbox_html,
)


def test_the_live_host_page_is_the_same_string_every_time():
    """Streamlit replaces an iframe whose HTML changes — the flash Michele
    asked to remove. The host page must not depend on the question at all."""
    build_live_preview_host_html.cache_clear()
    assert build_live_preview_host_html() is build_live_preview_host_html()
    page = build_live_preview_host_html()
    assert PREVIEW_MAILBOX_ID in page
    assert "EMBEDDED_QUESTION_XML" not in page
    assert 'value="Fill in correct responses"' in page and "function fillCorrectResponses(qprefix)" in page


def test_the_mailbox_carries_any_xml_intact():
    import base64
    import re
    xml = '<quiz><question type="stack"><questiontext><text><![CDATA[<p>é "quoted" </script> & more</p>]]></text></questiontext></question></quiz>'
    html = preview_mailbox_html(xml)
    assert f'id="{PREVIEW_MAILBOX_ID}"' in html and "hidden" in html
    encoded = re.search(r'data-xml="([^"]*)"', html).group(1)
    assert base64.b64decode(encoded).decode("utf-8") == xml


def test_the_live_host_swaps_with_a_crossfade_and_one_submit_listener():
    """The two things the in-place swap must get right: the old question
    stays on screen (a snapshot) until the new one is typeset, and the
    Submit button is replaced so send() doesn't stack a listener per render."""
    page = build_live_preview_host_html()
    assert "snapshotOver(block)" in page and "MathJax.Hub.Queue(finish)" in page
    assert "submit.replaceWith(submit.cloneNode(true))" in page
    assert "setTimeout(finish, 8000)" in page


def test_prepared_preview_xml_applies_the_seed_like_the_old_page_did():
    assert deployed_seeds(prepared_preview_xml(RANDOMIZED, seed=7)) == [7]


def test_fill_in_correct_responses_treats_an_empty_field_name_as_the_input_itself():
    """Found 2026-09-29 on U15.B01: STACK-API gave a numerical input's teacher
    answer as samplesolution {"": "80"}; the button then looked for an
    element named "q1_stackapi_input_" and filled nothing. A matrix cell's
    field is relative too (2026-11-18, tests/test_preview_fill_matrix.py)."""
    for page in (build_live_preview_host_html(), build_interactive_preview_html(RANDOMIZED, seed=1)):
        assert "const key = field === '' ? name : (field.indexOf(name) === 0 ? field : name + field);" in page
        assert "qprefix + inputPrefix + key" in page
