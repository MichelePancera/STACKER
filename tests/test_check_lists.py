"""
The lists the checks know, as files (agents/check_lists.py, issue #66 part 3): ours are the values the code had
until 2026-11-26; a person's copy is used instead on their computer, a broken one never; the checks read the list
when they run; an assistant changes one only when asked, with Undo; the page saves and puts ours back.
No API key, no STACK, no bank: MY_CHECKS_DIR is a temporary folder (tests/conftest.py).
"""

import json
import os

import pytest

from agents import check_lists, progress_log
from agents.answer_tests import form_only_test
from agents.forbidden_names import forbidden_name_problems
from agents.instructions_tool import execute_edit_instructions, undo_edit
from agents.stack_api_client import _find_placeholder_text


# --- Ours are what the code had (pinned from 5dbc3f3's constants) -------------------------------------------

def test_ours_are_the_values_the_checks_had():
    assert check_lists.ours("placeholder_words") == {"words": ["TODO", "TBC", "TBD", "FIXME"],
                                                     "phrases": ["lorem ipsum", "[[todo"]}
    assert set(check_lists.ours("form_only_tests")) == {"LowestTerms", "Expanded", "SigFigsStrict", "SameType",
                                                       "AddConst", "Validator"}
    assert check_lists.answers_tried()[:5] == (
        ("its model answer expanded", "ev(expand({tans}), simp)"),
        ("its model answer factored", "ev(factor({tans}), simp)"),
        ("its model answer simplified", "ev(fullratsimp({tans}), simp)"),
        ("0", "0"),
        # On an equation, plus 1 on one side only: on both it is the same line, and got full marks (2026-12-30).
        ("its model answer plus 1", 'ev(if safe_op({tans}) = "=" then lhs({tans}) = rhs({tans})+1 else {tans}+1, simp)'))
    # Two partly factored forms (2026-11-29), checked on the engine in tests/test_qtest_observation.py's own words.
    assert [label for label, _ in check_lists.answers_tried()[5:]] == [
        "partly factored: its number put back into a bracket",
        "partly factored: its leading number taken out, the rest expanded"]
    alternatives = check_lists.ours("forbidden_alternatives")
    assert len(alternatives) == 14 and alternatives["printf"].startswith("use string(x) or sconcat(...)")


def test_every_list_of_ours_has_its_shape_and_says_what_it_is():
    for name, spec in check_lists.LISTS.items():
        spec.check(check_lists.ours(name))
        assert check_lists.about(name).strip()


# --- A person's copy ----------------------------------------------------------------------------------------

def test_a_persons_copy_is_used_and_back_to_ours_deletes_it():
    check_lists.save_mine("placeholder_words", {"words": ["XXX"], "phrases": ["to be written"]})
    assert check_lists.value("placeholder_words")["words"] == ["XXX"]
    assert check_lists.view("placeholder_words")["mine"] is not None
    check_lists.reset_mine("placeholder_words")
    assert check_lists.value("placeholder_words") == check_lists.ours("placeholder_words")
    assert check_lists.view("placeholder_words")["mine"] is None


def test_a_copy_the_same_as_ours_is_no_copy():
    check_lists.save_mine("form_only_tests", check_lists.ours("form_only_tests"))
    assert not os.path.exists(os.path.join(check_lists.my_checks_dir(), "form_only_tests.json"))


@pytest.mark.parametrize("name, wrong", [
    ("placeholder_words", {"words": ["TODO"]}),
    ("placeholder_words", {"words": ["TODO", ""], "phrases": []}),
    ("form_only_tests", ["LowestTerms", "NoSuchTest"]),
    ("forbidden_alternatives", {"not a name": "advice"}),
    ("forbidden_alternatives", {"printf": ""}),
    ("answers_tried", [{"label": "x", "maxima": "ev({ta}, simp)"}]),
    ("answers_tried", [{"label": "x"}]),
])
def test_a_list_without_its_shape_is_refused_and_nothing_is_written(name, wrong):
    with pytest.raises(check_lists.ListRefused):
        check_lists.save_mine(name, wrong)
    assert not os.path.exists(os.path.join(check_lists.my_checks_dir(), f"{name}.json"))


def test_a_broken_copy_on_disk_is_never_used_and_the_page_says_why():
    os.makedirs(check_lists.my_checks_dir(), exist_ok=True)
    path = os.path.join(check_lists.my_checks_dir(), "form_only_tests.json")
    for broken in ("{not json", json.dumps({"value": ["NoSuchTest"]})):
        with open(path, "w", encoding="utf-8") as f:
            f.write(broken)
        assert check_lists.value("form_only_tests") == check_lists.ours("form_only_tests")
        assert check_lists.problem("form_only_tests").startswith("Your copy isn't used, ours is")


# --- The checks read the list when they run -------------------------------------------------------------------

def _xml(text: str) -> str:
    return f'<quiz><question type="stack"><questiontext format="html"><text><![CDATA[{text}]]></text></questiontext></question></quiz>'


def test_the_unfinished_text_check_reads_the_persons_words():
    assert _find_placeholder_text(_xml("<p>TODO: the question</p>"))
    assert not _find_placeholder_text(_xml("<p>XXX the question</p>"))
    check_lists.save_mine("placeholder_words", {"words": ["XXX"], "phrases": ["da scrivere"]})
    assert _find_placeholder_text(_xml("<p>XXX the question</p>"))
    assert _find_placeholder_text(_xml("<p>Domanda DA SCRIVERE</p>"))
    assert not _find_placeholder_text(_xml("<p>TODO: the question</p>"))


def test_the_form_only_check_reads_the_persons_tests():
    assert form_only_test("LowestTerms")
    check_lists.save_mine("form_only_tests", ["Expanded"])
    assert not form_only_test("LowestTerms") and form_only_test("Expanded")


def test_the_forbidden_names_check_gives_the_persons_advice():
    fields = "QUESTIONVARIABLES:\na: printf(false, \"~a\", 3);\n"
    assert "use string(x) or sconcat" in " ".join(forbidden_name_problems(fields))
    check_lists.save_mine("forbidden_alternatives", {"printf": "write it with string() instead"})
    assert "write it with string() instead" in " ".join(forbidden_name_problems(fields))


def test_the_answers_tried_are_the_persons_list():
    check_lists.save_mine("answers_tried", [{"label": "its model answer times 2", "maxima": "ev(2*{tans}, simp)"}])
    assert check_lists.answers_tried() == (("its model answer times 2", "ev(2*{tans}, simp)"),)


# --- An assistant changes a list only when asked, with Undo ------------------------------------------------

@pytest.fixture
def records(monkeypatch):
    seen = []
    monkeypatch.setattr(progress_log, "emit", lambda agent, event, message, **details: seen.append(
        {"agent": agent, "event": event, "message": message, **details}))
    return seen


def test_an_assistant_reads_a_list_and_changes_it_only_when_asked(records):
    read = execute_edit_instructions({"target": "list", "path": "placeholder_words"}, "concierge")
    assert json.loads(read) == check_lists.ours("placeholder_words")
    change = {"target": "list", "path": "placeholder_words", "find": '"FIXME"', "replace": '"FIXME",\n    "XXX"'}
    assert execute_edit_instructions(change, "concierge").startswith("Refused: an assistant's instructions")
    answer = execute_edit_instructions({**change, "asked": True}, "concierge")
    assert answer.startswith("Saved as the person's own copy of Words that mean a text isn't finished")
    assert "XXX" in check_lists.value("placeholder_words")["words"]
    [record] = records
    assert record["target"] == "list" and record["path"] == "placeholder_words"
    undo_edit("list", "placeholder_words", record["before"], record["after"])
    assert check_lists.value("placeholder_words") == check_lists.ours("placeholder_words")


def test_an_assistant_s_change_that_breaks_a_list_is_refused():
    answer = execute_edit_instructions({"target": "list", "path": "form_only_tests", "find": '"LowestTerms"',
                                        "replace": '"NoSuchTest"', "asked": True}, "concierge")
    assert answer.startswith("Refused: no answer test called 'NoSuchTest'")
    assert execute_edit_instructions({"target": "list", "path": "no_such_list"}, "concierge").startswith("Error: No list")


# --- The page: each step carries its lists; save and back to ours ------------------------------------------

def test_the_page_saves_a_list_refuses_a_broken_one_and_puts_ours_back(tmp_path, bank):
    from tests.test_webapp_materials import _client
    client = _client(tmp_path, bank)
    steps = {s["name"]: s for p in client.get("/api/agents").json()["pipeline"]["steps"]["places"]
             for g in p["groups"] for s in g["steps"]}
    assert [l["name"] for l in steps["form_only"]["lists"]] == ["form_only_tests"]
    assert [l["name"] for l in steps["engine_check"]["lists"]] == ["placeholder_words"]
    saved = client.put("/api/check-lists/form_only_tests", json={"value": ["Expanded"]})
    assert saved.status_code == 200 and saved.json()["mine"] == ["Expanded"]
    refused = client.put("/api/check-lists/form_only_tests", json={"value": ["NoSuchTest"]})
    assert refused.status_code == 422 and "NoSuchTest" in refused.json()["detail"]
    assert client.delete("/api/check-lists/form_only_tests").json()["mine"] is None
    assert client.put("/api/check-lists/nothing", json={"value": []}).status_code == 404
