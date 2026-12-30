"""
Moodle's routes (webapp/server/moodle_routes.py, the UI restructure of
2026-10-30, docs/ui_restructure.md §8.4): the import page the Download for
Moodle dialog links to, and ticked questions, a category or the whole bank
downloaded as ONE import-safe Moodle XML file. On the stand-in server: real
git banks, nothing sent anywhere.
"""

import os
import re
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agents import editor_store, question_bank
from agents.bank_settings import TRIED_ON
from webapp.server.standin import create_standin_app

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bank_tools"))
from check_import_safe import problems as compact_problems  # noqa: E402  (bank_tools/ is a folder of scripts)

ON_THIS_MACHINE = ("127.0.0.1", 50000)
BANK = "/api/banks/Stand-in bank"
SUM = "algebra/sum_of_two_integers/sum_of_two_integers.xml"
EXPAND = "algebra/expand_a_square/expand_a_square.xml"
LINEAR = "algebra/solve_a_linear_equation/solve_a_linear_equation.xml"


@pytest.fixture
def standin(tmp_path, monkeypatch):
    """The stand-in server, with the globals it changes put back after the test."""
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    monkeypatch.setenv("MOODLE_IMPORT_URL", "")
    folder = tmp_path / "standin"
    folder.mkdir()
    return SimpleNamespace(client=TestClient(create_standin_app(str(folder)), client=ON_THIS_MACHINE))


def _stack_questions(xml: str) -> list:
    """The names of the STACK questions in a Moodle XML file, in order."""
    return re.findall(r'<question type="stack">\s*<name><text>(.*?)</text>', xml)


def _categories(xml: str) -> list:
    return re.findall(r'<question type="category">\s*<category>\s*<text>(.*?)</text>', xml)


# --- The import page -------------------------------------------------------------------------------


def test_the_import_page_is_none_until_set_and_only_the_desktop_app_can_set_it(standin):
    client = standin.client
    assert client.get("/api/moodle").json() == {"import_url": None, "moodles": [], "can_set": False}
    # The stand-in's own switch, standing in for the desktop app's Settings › Moodle.
    assert client.put("/api/standin/moodle", json={"import_url": "https://moodle.invalid/import.php"}).status_code == 200
    assert client.get("/api/moodle").json() == {"import_url": "https://moodle.invalid/import.php",
                                                "moodles": [{"name": "moodle.invalid", "import_url": "https://moodle.invalid/import.php"}],
                                                "can_set": False}
    # Several (2026-11-09): every one, the first one's page as the single link.
    several = [{"name": "Trieste", "import_url": "https://a.invalid/i"}, {"name": "Test", "import_url": "https://b.invalid/i"}]
    client.put("/api/standin/moodle", json={"moodles": several})
    assert client.get("/api/moodle").json()["moodles"] == several
    assert client.get("/api/moodle").json()["import_url"] == "https://a.invalid/i"
    client.put("/api/standin/moodle", json={"import_url": ""})
    assert client.get("/api/moodle").json()["import_url"] is None


def test_the_standin_never_shows_this_machines_own_import_page(tmp_path, monkeypatch):
    """The developer's MOODLE_IMPORT_URL must not leak into the stand-in's browser checks."""
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    monkeypatch.setenv("MOODLE_IMPORT_URL", "https://real-moodle.example/import")
    (tmp_path / "s").mkdir()
    client = TestClient(create_standin_app(str(tmp_path / "s")), client=ON_THIS_MACHINE)
    assert client.get("/api/moodle").json()["import_url"] is None


# --- Download for Moodle ----------------------------------------------------------------------------


def test_three_ticked_questions_come_as_one_import_safe_file(standin):
    answer = standin.client.post(f"{BANK}/moodle-export", json={"paths": [SUM, EXPAND, LINEAR]})
    assert answer.status_code == 200, answer.text
    assert answer.headers["content-type"].startswith("application/xml")
    assert answer.headers["content-disposition"] == 'attachment; filename="Stand-in-bank_3-questions.xml"'
    assert answer.headers["x-question-count"] == "3"
    xml = answer.text
    assert sorted(_stack_questions(xml)) == ["Expand a square", "Solve a linear equation", "Sum of two integers"]
    assert _categories(xml) == ["$course$/top/Stand-in bank/algebra"], "the bank's category, kept"
    # The bank's rule: never compact (CLAUDE.md, "The bank holds import-safe XML only").
    assert compact_problems(xml) == []
    assert "<falsescore>0</falsescore>" in xml


def test_one_ticked_question_keeps_its_own_file_name(standin):
    answer = standin.client.post(f"{BANK}/moodle-export", json={"paths": [SUM]})
    beside = standin.client.post(f"{BANK}/moodle-export/compared", json={"paths": [SUM]}).json()
    assert beside == {"same": [], "changed": [], "made_here": 1}, "made here: there is nothing to compare it with"
    assert answer.headers["content-disposition"] == 'attachment; filename="sum_of_two_integers.xml"'
    assert _stack_questions(answer.text) == ["Sum of two integers"]


def test_a_category_comes_with_its_subcategories_and_all_questions_with_every_category(standin):
    client = standin.client
    calculus = client.post(f"{BANK}/moodle-export", json={"category": "calculus"})
    assert calculus.status_code == 200, calculus.text
    assert calculus.headers["x-question-count"] == "3"
    assert _categories(calculus.text) == ["$course$/top/Stand-in bank/calculus",
                                          "$course$/top/Stand-in bank/calculus/derivatives"]
    assert calculus.headers["content-disposition"] == 'attachment; filename="Stand-in-bank_calculus.xml"'
    # As the list names a category ("calculus / derivatives"): only that one.
    derivatives = client.post(f"{BANK}/moodle-export", json={"category": "calculus / derivatives"})
    assert _stack_questions(derivatives.text) == ["Derivative of a polynomial"]
    everything = client.post(f"{BANK}/moodle-export", json={"category": ""})
    assert everything.headers["x-question-count"] == "6" and len(_stack_questions(everything.text)) == 6
    assert everything.headers["content-disposition"] == 'attachment; filename="Stand-in-bank_all-questions.xml"'


def test_a_gitsync_banks_categories_are_its_own_moodle_categories(standin):
    answer = standin.client.post("/api/banks/Stand-in gitsync bank/moodle-export", json={"category": ""})
    assert answer.status_code == 200, answer.text
    assert _categories(answer.text) == ["$course$/top/Geometry", "$course$/top/Geometry/Rectangles"]
    assert "gitsync_category" not in answer.text


@pytest.mark.parametrize("body, status, words", [
    ({}, 422, "Say which questions"),
    ({"paths": [SUM], "category": "algebra"}, 422, "not both"),
    ({"paths": []}, 422, "Tick at least one"),
    ({"paths": [SUM, "algebra/nowhere/nowhere.xml"]}, 422, "isn't in the bank"),
    ({"category": "geometry"}, 422, "no question in the category"),
    ({"paths": [SUM], "branch": "--upload-pack=evil"}, 422, "open any more"),
], ids=["nothing", "both", "none-ticked", "not-in-bank", "empty-category", "not-a-draft"])
def test_a_download_that_cant_be_made_is_refused_in_words(standin, body, status, words):
    answer = standin.client.post(f"{BANK}/moodle-export", json=body)
    assert answer.status_code == status and words in answer.json()["detail"], answer.text


def test_a_bank_with_no_questions_says_so_in_plain_words(tmp_path, monkeypatch):
    """Tester, 2026-12-04: the empty bank's Download for Moodle said "There's no question in the category ''"."""
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    folder = tmp_path / "standin"
    folder.mkdir()
    client = TestClient(create_standin_app(str(folder), fixtures=True), client=ON_THIS_MACHINE)
    answer = client.post("/api/banks/Stand-in empty bank/moodle-export", json={"category": ""})
    assert answer.status_code == 422 and answer.json()["detail"] == \
        "This bank has no questions yet, so nothing was downloaded.", answer.text


def test_a_drafts_questions_download_as_the_draft_has_them(standin):
    client = standin.client
    sitting = client.post("/api/sittings").json()["id"]
    seq = client.post(f"/api/sittings/{sitting}/preview", json={"bank_name": "Stand-in bank", "relative_path": EXPAND}).json()["seq"]
    sections = client.get(f"/api/sittings/{sitting}/records/{seq}/fields").json()["sections"]
    for section in sections:
        if section["label"] == "QUESTIONTEXT":
            section["body"] = section["body"].replace("Expand", "Multiply out")
    saved = client.post(f"/api/sittings/{sitting}/edits/save", json={"seq": seq, "sections": sections}).json()

    on_draft = client.post(f"{BANK}/moodle-export", json={"paths": [EXPAND], "branch": saved["branch_name"]})
    assert on_draft.status_code == 200, on_draft.text
    assert "Multiply out" in on_draft.text and compact_problems(on_draft.text) == []
    assert "Multiply out" not in client.post(f"{BANK}/moodle-export", json={"paths": [EXPAND]}).text, \
        "without the branch: the bank's version"

    # A set with one question in a draft of its own, and one in the bank already: one file all the same (2026-12-30).
    both = client.post(f"{BANK}/moodle-export", json={"paths": [SUM, EXPAND], "drafts": [saved["branch_name"]]})
    assert both.status_code == 200 and both.headers["X-Question-Count"] == "2" and "Multiply out" in both.text, both.text


def test_a_download_carries_the_bank_s_settings(standin):
    """
    The bank's STACK version stamped and its feedback where the bank puts it
    (agents/bank_settings.py; the move itself is tested in test_bank_settings.py:
    the stand-in's questions keep their feedback at the end already).
    """
    client = standin.client
    plain = client.post(f"{BANK}/moodle-export", json={"paths": [SUM]}).text
    assert f"<text>{TRIED_ON}</text>" in plain, "no settings: the version it was tried on (STACK 4.15's tests page fails without one)"
    opened = client.get(f"{BANK}/settings").json()["settings"]
    wanted = {"stack_version": "2026010500", "feedback_placement": "end"}
    assert client.put(f"{BANK}/settings", json={"settings": wanted, "opened_as": opened}).status_code == 200
    xml = client.post(f"{BANK}/moodle-export", json={"paths": [SUM, EXPAND]}).text
    assert len(re.findall(r"<stackversion>\s*<text>2026010500</text>\s*</stackversion>", xml)) == 2
    for question in re.findall(r'<question type="stack">.*?</question>', xml, re.S):
        text, specific = question.split("</questiontext>")[0], question.split("<specificfeedback")[1]
        assert "[[feedback:" not in text and specific.count("[[feedback:prt1]]") == 1
    assert compact_problems(xml) == []
