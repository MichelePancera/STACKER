"""
The person's Moodles (agents/moodle_sites.py, 2026-11-09): a list of a name
and an import page each, the first used first; the older single
MOODLE_IMPORT_URL is the list until one is saved.
"""

import pytest

from agents import moodle_export, moodle_sites


def test_no_moodle_at_all_is_an_empty_list(monkeypatch):
    monkeypatch.delenv("MOODLE_IMPORT_URL", raising=False)
    assert moodle_sites.list_moodles() == [] and moodle_sites.first_import_url() is None


def test_the_older_single_import_page_is_the_list_until_one_is_saved(monkeypatch):
    monkeypatch.setenv("MOODLE_IMPORT_URL", "https://www.moodle.units.it/question/import.php?courseid=4")
    assert moodle_sites.list_moodles() == [{"name": "moodle.units.it",
                                            "import_url": "https://www.moodle.units.it/question/import.php?courseid=4"}]
    moodle_sites.save_moodles([{"name": "Test site", "import_url": "https://t.example/i"}])
    assert moodle_sites.first_import_url() == "https://t.example/i"      # the saved list wins


def test_the_list_keeps_its_order_and_trims_and_skips_blank_rows(monkeypatch):
    monkeypatch.delenv("MOODLE_IMPORT_URL", raising=False)
    saved = moodle_sites.save_moodles([{"name": " Trieste ", "import_url": " https://a.example/i "},
                                       {"name": "", "import_url": ""},
                                       {"name": "Ghana", "import_url": "https://b.example/i"}])
    assert saved == moodle_sites.list_moodles() == [{"name": "Trieste", "import_url": "https://a.example/i"},
                                                    {"name": "Ghana", "import_url": "https://b.example/i"}]


@pytest.mark.parametrize("rows, words", [
    ([{"name": "A", "import_url": "a.example"}], "whole address"),
    ([{"name": "A", "import_url": "https://a.example/i\nX=1"}], "whole address"),   # a line break let through
    ([{"name": "A", "import_url": ""}], "no import page"),
    ([{"name": "A", "import_url": "https://a.example/i"}, {"name": "a", "import_url": "https://b.example/i"}], "Two Moodles"),
])
def test_a_list_that_cant_be_saved_says_why_and_writes_nothing(rows, words):
    moodle_sites.save_moodles([{"name": "Kept", "import_url": "https://k.example/i"}])
    with pytest.raises(moodle_sites.MoodleRefused, match=words):
        moodle_sites.save_moodles(rows)
    assert moodle_sites.list_moodles() == [{"name": "Kept", "import_url": "https://k.example/i"}]


def test_an_assistant_names_every_import_page_when_there_are_several(monkeypatch):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")   # not the developer's .env
    monkeypatch.delenv("MOODLE_IMPORT_URL", raising=False)
    assert moodle_export.import_pages_words() == ""
    moodle_sites.save_moodles([{"name": "Trieste", "import_url": "https://a.example/i"}])
    assert moodle_export.import_pages_words() == "https://a.example/i"
    moodle_sites.save_moodles([{"name": "Trieste", "import_url": "https://a.example/i"},
                               {"name": "Ghana", "import_url": "https://b.example/i"}])
    assert moodle_export.import_pages_words() == "Trieste (https://a.example/i), Ghana (https://b.example/i)"
    assert moodle_export.moodle_import_url() == "https://a.example/i"
