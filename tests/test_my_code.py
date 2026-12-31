"""
A person's own code for a check (agents/my_code.py, issue #66 part 4): it runs only where MY_CODE_DIR is set (the
desktop app); it is kept only through the gate (it loads, has the function, answers in words on every sample draft
in time) and the person sees where it disagrees with ours; it runs in the build in ours' place, ours runs when it
stops; the Planner is told; an assistant's change is a proposal until accepted.
No API key, no STACK, no bank.
"""

import os

import pytest

from agents import my_code, progress_log
from agents.authoring_loop import local_checks
from agents.instructions_tool import execute_edit_instructions, undo_edit
from agents.retrieved_authoring import BuildResult, summarize_build_result
from tests.test_pipeline_steps import DRAFTS, _Engine

SILENT = DRAFTS["silent marks"]
# A copy of the silent-marks check that never finds anything (a person who wants no hints, say).
QUIET = "def silent_mark_problems(candidate_fields, existing_fields='', plan=''):\n    return []\n"


@pytest.fixture
def mine(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_CODE_DIR", str(tmp_path / "my_code"))
    my_code._cache.clear()
    yield
    my_code._cache.clear()


@pytest.fixture
def records(monkeypatch):
    seen = []
    monkeypatch.setattr(progress_log, "emit", lambda agent, event, message, **details: seen.append(
        {"agent": agent, "event": event, "message": message, **details}))
    return seen


def test_without_my_code_dir_nothing_loads_and_nothing_is_kept(tmp_path, monkeypatch):
    # A file lying in a folder is never loaded where MY_CODE_DIR isn't set (a server).
    (tmp_path / "silent_marks.py").write_text(QUIET, encoding="utf-8")
    assert not my_code.available() and my_code.function("silent_marks") is None
    with pytest.raises(my_code.CodeRefused, match="desktop app"):
        my_code.save_mine("silent_marks", QUIET)
    said = execute_edit_instructions({"target": "code", "path": "silent_marks"}, "concierge")
    assert said.startswith("Error: a check's code is changed in the desktop app")


def test_the_checks_whose_code_can_change_are_those_run_from_the_list():
    assert set(my_code.code_steps()) == {"scope", "forbidden_names", "arity", "integration_constant", "silent_marks",
                                        "form_only", "matrix_feedback", "answers_too_early", "earlier_answer", "promised_values"}
    for step in my_code.code_steps():
        assert my_code.ours(step).strip()


def test_the_desktop_app_ships_the_source_of_every_check_whose_code_can_change():
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "packaging"))
    from runtime_files import RUNTIME_DATA   # as tests/test_packaging.py reads it (`packaging` is also a library)
    for module, _function in my_code.code_steps().values():
        assert module.replace(".", "/") + ".py" in RUNTIME_DATA


def test_a_copy_is_kept_through_the_gate_and_runs_in_ours_place(mine):
    fields, existing, topic = SILENT
    assert local_checks(fields, existing, topic, "", "Q", _Engine())[1]
    differences = my_code.save_mine("silent_marks", QUIET)
    assert any(line.startswith("silent marks:") for line in differences)
    assert local_checks(fields, existing, topic, "", "Q", _Engine())[1] == []
    assert my_code.in_use() == ["silent_marks"]
    said = summarize_build_result(BuildResult(succeeded=True, final_xml=None))
    assert "RUN AS THE PERSON'S OWN CODE" in said and "No silent marks" in said
    my_code.reset_mine("silent_marks")
    assert local_checks(fields, existing, topic, "", "Q", _Engine())[1]
    assert my_code.in_use() == []


def test_a_copy_the_same_as_ours_is_no_copy(mine):
    assert my_code.save_mine("arity", my_code.ours("arity")) == []
    assert my_code.mine("arity") is None


@pytest.mark.parametrize("source, why", [
    ("def silent_mark_problems(:\n", "doesn't load"),
    ("def something_else():\n    return []\n", "no function silent_mark_problems"),
    ("def silent_mark_problems(f, e='', p=''):\n    return 'nothing'\n", "didn't give a list of problems"),
    ("def silent_mark_problems(f, e='', p=''):\n    return [1]\n", "didn't give a list of problems"),
    ("def silent_mark_problems(f, e='', p=''):\n    raise RuntimeError('oops')\n", "stopped with RuntimeError: oops"),
    ("def silent_mark_problems(f, e='', p=''):\n    while True:\n        pass\n", "took longer"),
])
def test_a_copy_that_fails_the_gate_is_not_kept(mine, monkeypatch, source, why):
    monkeypatch.setattr(my_code, "SECONDS_A_DRAFT", 0.3)
    with pytest.raises(my_code.CodeRefused, match=why):
        my_code.save_mine("silent_marks", source)
    assert my_code.mine("silent_marks") is None


def test_a_copy_that_stops_on_a_draft_in_the_build_leaves_that_draft_to_ours(mine, records):
    picky = ("def silent_mark_problems(f, e='', p=''):\n"
             "    if 'XYZZY' in f:\n        raise ValueError('not this one')\n    return []\n")
    my_code.save_mine("silent_marks", picky)
    fields, existing, topic = SILENT
    odd = fields.replace("Is the derivative right?", "Is the derivative right? XYZZY")
    assert local_checks(odd, existing, topic, "", "Q", _Engine())[1]   # ours ran, and found the silent route
    assert [r["event"] for r in records].count("my_code_failed") == 1
    assert "ours ran instead" in next(r["message"] for r in records if r["event"] == "my_code_failed")


def test_an_assistant_s_change_is_a_proposal_until_the_person_accepts_it(mine, records):
    source = my_code.ours("silent_marks")
    find = "def silent_mark_problems("
    change = {"target": "code", "path": "silent_marks", "find": find,
              "replace": "def _old_silent_mark_problems(", "asked": True}
    assert execute_edit_instructions({**change, "asked": False}, "concierge").startswith("Refused")
    answer = execute_edit_instructions({**change, "replace": QUIET + "\n\ndef _old_silent_mark_problems("}, "concierge")
    assert answer.startswith("Proposed a change to the code of 'No silent marks'") and "Accept" in answer
    assert my_code.proposed("silent_marks") and my_code.function("silent_marks") is None   # not running yet
    [record] = [r for r in records if r["event"] == "instructions_changed"]
    undo_edit("code", "silent_marks", record["before"], record["after"])
    assert my_code.proposed("silent_marks") is None and my_code.mine("silent_marks") is None
    execute_edit_instructions({**change, "replace": QUIET + "\n\ndef _old_silent_mark_problems("}, "concierge")
    my_code.accept("silent_marks")
    assert my_code.proposed("silent_marks") is None and my_code.function("silent_marks") is not None
    assert source == my_code.ours("silent_marks")   # ours never changes


def test_the_page_reads_saves_and_puts_ours_back_only_where_code_may_run(tmp_path, bank, monkeypatch):
    from tests.test_webapp_materials import _client
    client = _client(tmp_path, bank)
    read = client.get("/api/step-code/silent_marks").json()
    assert read["available"] is False and "def silent_mark_problems" in read["source"]
    assert client.put("/api/step-code/silent_marks", json={"source": QUIET}).status_code == 403
    monkeypatch.setenv("MY_CODE_DIR", str(tmp_path / "my_code"))
    my_code._cache.clear()
    saved = client.put("/api/step-code/silent_marks", json={"source": QUIET})
    assert saved.status_code == 200 and saved.json()["mine"] and saved.json()["differences"]
    broken = client.put("/api/step-code/silent_marks", json={"source": "def oops(:"})
    assert broken.status_code == 422 and "doesn't load" in broken.json()["detail"]
    assert client.delete("/api/step-code/silent_marks").json()["mine"] is False
    assert client.get("/api/step-code/no_such").status_code == 404
    steps = {s["name"]: s for p in client.get("/api/agents").json()["pipeline"]["steps"]["places"]
             for g in p["groups"] for s in g["steps"]}
    assert steps["silent_marks"]["code"] and not steps["engine_check"]["code"]
    my_code._cache.clear()
    os.environ.pop("MY_CODE_DIR", None)


def test_a_check_that_never_ends_is_stopped_not_left_running(monkeypatch):
    """2026-12-28: refused after its seconds, its loop went on at full speed until the app was closed."""
    import threading
    import time
    monkeypatch.setattr(my_code, "SECONDS_A_DRAFT", 0.2)
    before = set(threading.enumerate())

    def forever():
        while True:
            pass
    with pytest.raises(my_code.CodeRefused, match="took longer"):
        my_code._within_time(forever)
    deadline = time.time() + 5
    while set(threading.enumerate()) - before and time.time() < deadline:
        time.sleep(0.05)
    assert not set(threading.enumerate()) - before
