"""
agents/moodle_export.py — handing a finished question over for Moodle import.

See that module's docstring for why this hands off rather than pushes
(Moodle has no question-import web service). The consequence worth pinning
down here: it must work with no Moodle configured at all, since that's the
default state for anyone who clones this repo.
"""

import os

import pytest

from agents.moodle_export import MoodleExport, describe_export, export_for_moodle, moodle_import_url


QUESTION = "<quiz><question type='stack'><name><text>T</text></name></question></quiz>"


@pytest.fixture
def export_dir(tmp_path):
    """
    A dedicated dir — tmp_path itself already holds the sandboxes
    conftest's autouse safety fixtures create, so listing it would see
    those too.
    """
    d = tmp_path / "exports"
    d.mkdir()
    return d


def test_exports_the_xml_unchanged_when_nothing_needs_making_explicit(export_dir):
    """No inputs/PRTs in this fixture, so there is nothing for make_import_safe() to add — see the last test."""
    """Whatever Moodle receives must be exactly what was previewed — no transformation."""
    export = export_for_moodle("algebra/roots/roots.xml", QUESTION, export_dir=str(export_dir))
    with open(export.file_path, encoding="utf-8") as f:
        assert f.read() == QUESTION


def test_the_file_is_named_after_the_question_not_a_timestamp(export_dir):
    """
    The user has to recognize this file in a file picker minutes later —
    a timestamp tells them nothing about which question it is.
    """
    export = export_for_moodle("algebra/roots/roots.xml", QUESTION, export_dir=str(export_dir))
    assert os.path.basename(export.file_path) == "roots.xml"


def test_re_exporting_overwrites_rather_than_accumulating(export_dir):
    """
    A hand-off file should be "the newest content under the name you know",
    not roots_1.xml / roots_2.xml / roots_3.xml that nobody can tell apart.
    Nothing is lost — the versioned copy lives in the bank's git history.
    """
    export_for_moodle("algebra/roots/roots.xml", QUESTION, export_dir=str(export_dir))
    export_for_moodle("algebra/roots/roots.xml", "<quiz>NEWER</quiz>", export_dir=str(export_dir))
    assert os.listdir(export_dir) == ["roots.xml"]
    with open(export_dir / "roots.xml", encoding="utf-8") as f:
        assert f.read() == "<quiz>NEWER</quiz>"


def test_two_different_questions_do_not_collide(export_dir):
    """Each question keeps its own file — overwriting is per-question, not global."""
    export_for_moodle("algebra/roots/roots.xml", QUESTION, export_dir=str(export_dir))
    export_for_moodle("calculus/chain/chain.xml", QUESTION, export_dir=str(export_dir))
    assert sorted(os.listdir(export_dir)) == ["chain.xml", "roots.xml"]


def test_an_empty_question_is_refused_with_a_usable_message(export_dir):
    """
    An empty stub would produce a file Moodle rejects confusingly later.
    Failing here, with the path named, is something the user can act on.
    """
    with pytest.raises(ValueError) as excinfo:
        export_for_moodle("algebra/empty/empty.xml", "   ", export_dir=str(export_dir))
    assert "algebra/empty/empty.xml" in str(excinfo.value)


def test_it_works_with_no_moodle_configured(tmp_path, monkeypatch):
    """
    The default state for anyone cloning this repo. Exporting must still
    work; you just don't get a link.
    """
    monkeypatch.delenv("MOODLE_IMPORT_URL", raising=False)
    monkeypatch.setattr("agents.moodle_export.moodle_import_url", lambda: None)
    export = MoodleExport(file_path=str(tmp_path / "roots.xml"), import_url=None)
    text = describe_export(export)
    assert "roots.xml" in text
    assert "Settings › Moodle" in text      # tells them how to get the link next time


def test_a_configured_url_is_handed_straight_to_the_user(tmp_path):
    export = MoodleExport(
        file_path=str(tmp_path / "roots.xml"),
        import_url="https://moodle.example.org/question/bank/importquestions/import.php?courseid=42",
    )
    text = describe_export(export)
    assert "courseid=42" in text
    assert "Moodle XML" in text             # names the format to pick in the importer


def test_the_instructions_never_claim_the_question_is_in_moodle(tmp_path):
    """
    The one thing this must never do. An agent (or a UI) telling the user
    "done, it's in Moodle" when a manual upload is still pending would be a
    worse bug than not having the feature.
    """
    for export in (
        MoodleExport(file_path="x.xml", import_url=None),
        MoodleExport(file_path="x.xml", import_url="https://moodle.example.org/import.php?courseid=1"),
    ):
        text = describe_export(export).lower()
        assert "import it" in text          # an instruction to the user...
        assert "imported" not in text       # ...never a claim it already happened


def test_the_import_url_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("MOODLE_IMPORT_URL", "https://moodle.example.org/import.php?courseid=7")
    assert moodle_import_url() == "https://moodle.example.org/import.php?courseid=7"


def test_a_blank_import_url_reads_as_unset(monkeypatch):
    """.env.example ships this key blank, so "" must mean None, not an empty link."""
    monkeypatch.setenv("MOODLE_IMPORT_URL", "")
    assert moodle_import_url() is None


COMPACT_NODE = (
    "<quiz><question type='stack'><name><text>T</text></name>"
    "<prt><name>prt1</name><node><name>0</name><answertest>AlgEquiv</answertest>"
    "<sans>ans1</sans><tans>ta1</tans><trueanswernote>prt1-1-T</trueanswernote>"
    "<falseanswernote>prt1-1-F</falseanswernote></node></prt></question></quiz>"
)


def test_the_exported_file_has_moodle_import_defaults_made_explicit(export_dir):
    """
    Regression test, 2026-08-26: a bank question in the compact format (no
    <falsescore>, because it is 0) imported into Michele's Moodle (STACK
    4.11.1) with full marks on every wrong branch — that importer fills a
    missing <falsescore> with 1. So the hand-off file is never the bank's
    XML verbatim: agents/moodle_import_defaults.py writes such elements out.
    """
    export = export_for_moodle("algebra/roots/roots.xml", COMPACT_NODE, export_dir=str(export_dir))
    with open(export.file_path, encoding="utf-8") as f:
        content = f.read()
    assert "<falsescore>0</falsescore>" in content
    assert "<falsescoremode>=</falsescoremode>" in content
    assert "<truescore>1</truescore>" in content



def test_the_download_copy_is_what_the_export_writes(export_dir):
    """The web app sends import_safe_file()'s content as a download; it must be the file export_for_moodle writes."""
    from agents.moodle_export import import_safe_file

    filename, content = import_safe_file("algebra/roots/roots.xml", QUESTION)
    export = export_for_moodle("algebra/roots/roots.xml", QUESTION, export_dir=str(export_dir))
    with open(export.file_path, encoding="utf-8") as f:
        assert (filename, content) == ("roots.xml", f.read())
    with pytest.raises(ValueError, match="no content"):
        import_safe_file("algebra/roots/roots.xml", "  ")


# --- Several questions in one file (Download for Moodle, the UI restructure of 2026-10-30) -----------


def test_several_questions_go_in_one_file_each_after_its_bank_category():
    from agents.moodle_export import bank_export

    xml = bank_export("Algebra & more", {
        "linear/solve/solve.xml": COMPACT_NODE.replace("<text>T</text>", "<text>Solve</text>"),
        "top_level/top_level.xml": QUESTION,
        "linear/graphs/slope/slope.xml": COMPACT_NODE.replace("<text>T</text>", "<text>Slope</text>"),
    })
    lines = [line.strip() for line in xml.splitlines()]
    # A native bank's categories go under one named after the bank, escaped; a question at the top gets the bank's.
    categories = [lines[i + 2] for i, line in enumerate(lines) if line == '<question type="category">']
    assert categories == ["<text>$course$/top/Algebra &amp; more</text>",
                          "<text>$course$/top/Algebra &amp; more/linear</text>",
                          "<text>$course$/top/Algebra &amp; more/linear/graphs</text>"]
    assert xml.index("<text>Solve</text>") < xml.index("linear/graphs</text>") < xml.index("<text>Slope</text>")
    assert xml.count("<falsescore>0</falsescore>") == 2, "every question made import-safe, never compact"


def test_a_gitsync_bank_keeps_the_categories_its_files_name():
    from agents.moodle_export import bank_export, category_text_of

    named = category_text_of('<quiz><question type="category"><category><text>$module$/top/Week 1</text>'
                             '</category></question></quiz>')
    xml = bank_export("Geometry bank", {"Week1/area.xml": QUESTION, "Other/perimeter.xml": QUESTION},
                      layout="gitsync", gitsync_categories={"Week1": named})
    assert "<text>$module$/top/Week 1</text>" in xml, "as the category file says"
    assert "<text>$course$/top/Other</text>" in xml, "a folder without one: its own path"


def test_a_question_not_written_yet_is_refused_and_so_is_nothing():
    from agents.moodle_export import bank_export

    with pytest.raises(ValueError, match="'new/q.xml' has no question in it yet"):
        bank_export("B", {"a/a.xml": QUESTION, "new/q.xml": ""})
    with pytest.raises(ValueError, match="no questions to download"):
        bank_export("B", {})


def test_the_download_is_named_by_what_was_asked():
    from agents.moodle_export import bank_export_file_name

    assert bank_export_file_name("Stand-in bank", ["algebra/q/q.xml"]) == "q.xml"
    assert bank_export_file_name("Stand-in bank", ["a.xml", "b.xml"]) == "Stand-in-bank_2-questions.xml"
    assert bank_export_file_name("Stand-in bank", ["a.xml"], "calculus / derivatives") == \
        "Stand-in-bank_calculus-derivatives.xml"
    assert bank_export_file_name("Banca è", ["a.xml", "b.xml"], "") == "Banca_all-questions.xml"


def test_a_question_goes_to_moodle_with_the_stack_version_it_was_tried_on():
    """STACK 4.15 marks a question that names no version with an error, on its own tests page (a real Moodle, 2026-12-30)."""
    import re
    from pathlib import Path
    from agents.bank_settings import TRIED_ON, stamp_stack_version, stamped_version
    from agents.moodle_export import bank_export, import_safe_file
    from webapp.server.standin import stack_question
    xml = stack_question("n", "t", "a: 2;", "a")
    assert not stamped_version(xml)
    assert stamped_version(import_safe_file("a/a.xml", xml)[1]) == stamped_version(bank_export("B", {"a/a.xml": xml})) == TRIED_ON
    assert stamped_version(bank_export("B", {"a/a.xml": stamp_stack_version(xml, "2025010100")})) == "2025010100"
    compose = (Path(__file__).parent.parent / "stack-api" / "docker-compose.yml").read_text(encoding="utf-8")
    assert re.search(r"stackapi:(\d{10})", compose).group(1) == TRIED_ON
