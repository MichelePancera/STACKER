"""
The open bank (agents/open_bank.py) and the library read through it: what tools/build_open_bank.py writes
(the question folders, the plan index, the examples catalog), the examples catalog chosen from it, the plan
library joined from its index and the private index of the person's own banks (built again by itself when
a bank changed, never written into the open bank), and what is said when it is missing. A fake STACK
library, a fake open bank and a fake bank (a real git clone) in tmp_path; no model, no network.
"""

import json
import os
import subprocess
import sys

import pytest

from agents import examples_catalog, plan_library
from agents.examples_catalog import LIBRARY_FOLDER, examples_from_library, load_catalog
from agents.open_bank import CATALOG_RELATIVE, INDEX_RELATIVE, status
from agents.plan_library import PlanEntry, load_library, private_index_path
from agents.plan_search import PlanIndex
from agents.similar_questions import SimilarQuestions, default_index
from tests.test_plan_reader import QUESTION

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build_open_bank  # noqa: E402
import build_plan_library  # noqa: E402


def _stack_source(tmp_path) -> str:
    """A clone of STACK's source with two library questions, one of them HELM's (left out, issue #52)."""
    root = tmp_path / "stack" / LIBRARY_FOLDER
    for relative in ("Topics/Calculus/tangent.xml", "HELM/Course_quiz_11/top/q.xml"):
        os.makedirs(root / os.path.dirname(relative), exist_ok=True)
        (root / relative).write_text(QUESTION, encoding="utf-8")
    return str(tmp_path / "stack")


def _git(cwd, *args) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def _bank(tmp_path, name: str = "My bank") -> str:
    """One of the person's own banks: a git clone with one question, listed in question_banks.json."""
    clone = tmp_path / "my-bank"
    folder = clone / "questions" / "calculus" / "tangent"
    os.makedirs(folder)
    (folder / "tangent.xml").write_text(QUESTION, encoding="utf-8")
    _git(clone, "init", "--initial-branch=main")
    _git(clone, "config", "user.email", "test@example.com")
    _git(clone, "config", "user.name", "Test")
    _git(clone, "add", ".")
    _git(clone, "commit", "-m", "one question")
    # conftest points question_banks.py's list at this test's own question_banks.json.
    (tmp_path / "question_banks.json").write_text(json.dumps([{"name": name, "path": str(clone)}]), encoding="utf-8")
    return str(clone)


def _open_bank(tmp_path, monkeypatch, entries=(), catalog=None) -> str:
    """An open bank's clone holding an index (and a catalog when given), named by OPEN_BANK_DIR."""
    clone = tmp_path / "open-bank"
    (clone / "index").mkdir(parents=True)
    (clone / INDEX_RELATIVE).write_text(json.dumps([vars(e) for e in entries]), encoding="utf-8")
    if catalog is not None:
        (clone / CATALOG_RELATIVE).write_text(json.dumps(catalog), encoding="utf-8")
    monkeypatch.setenv("OPEN_BANK_DIR", str(clone))
    return str(clone)


def _library_entry(key: str = "Topics/Calculus/power", title: str = "Diff of one power") -> PlanEntry:
    return PlanEntry(id=f"library:{key}", title=title, kind="library", topic="Calculus", licence="CC BY-SA 4.0",
                     source=f"{key}.xml", rows="GOAL | differentiate a power of x\nKEYWORDS | derivative power",
                     words=True, path=key)


# --- What build_open_bank writes ---------------------------------------------------------------------

def test_the_open_bank_gets_a_folder_per_question_its_plan_index_and_the_examples_catalog(tmp_path):
    source = _stack_source(tmp_path)
    out = tmp_path / "STACKER-open-bank"
    counts = build_open_bank.build(str(out), source_dir=source)
    assert counts["questions"] == 1 and counts["examples"] == 1 and counts["not examples"] == []

    folder = out / "questions" / "Topics" / "Calculus" / "tangent"
    assert sorted(os.listdir(folder)) == ["tangent.xml", "tangent_description.md", "tangent_logs.md"]
    assert "<falsescore>" in (folder / "tangent.xml").read_text(encoding="utf-8"), "written out import-safe"

    index = json.loads((out / INDEX_RELATIVE).read_text(encoding="utf-8"))
    assert [(e["id"], e["path"], e["question"]) for e in index] == [
        ("library:Topics/Calculus/tangent", "Topics/Calculus/tangent", "")], "HELM left out; the index stays small"

    # The catalog holds what tools/build_examples_catalog.py would build from the same library, record for record.
    catalog = json.loads((out / CATALOG_RELATIVE).read_text(encoding="utf-8"))
    expected, _unreadable = examples_from_library(source)
    assert catalog == [vars(e) for e in expected]
    assert catalog[0]["id"] == "Topics/Calculus/tangent" and catalog[0]["level"] == "STACK library collection"
    assert "QUESTIONVARIABLES:" in catalog[0]["fields"]


# --- The examples catalog: the open bank's when it is there -------------------------------------------

def test_the_catalog_is_the_open_bank_s_when_there_is_one_else_the_local_build(tmp_path, monkeypatch):
    local = tmp_path / "local_catalog.json"
    local.write_text(json.dumps([{"id": "local/q", "title": "Local", "level": "x"}]), encoding="utf-8")
    monkeypatch.setattr(examples_catalog, "CATALOG_PATH", str(local))
    assert list(load_catalog()) == ["local/q"], "no open bank (the tests' OPEN_BANK_DIR is blank): the local build"

    clone = _open_bank(tmp_path, monkeypatch)
    assert list(load_catalog()) == ["local/q"], "an open bank without a catalog: still the local build"

    (tmp_path / "open-bank" / CATALOG_RELATIVE).write_text(
        json.dumps([{"id": "Topics/q", "title": "Shared", "level": "x"}]), encoding="utf-8")
    assert list(load_catalog()) == ["Topics/q"], "the open bank's catalog first"
    assert list(load_catalog(str(local))) == ["local/q"], "a path given is read as it is"
    assert clone


# --- The plan library: the open bank's index and the person's own banks ------------------------------

def test_the_library_joins_the_open_bank_s_index_and_the_person_s_own_banks(tmp_path, monkeypatch):
    clone = _open_bank(tmp_path, monkeypatch, entries=[_library_entry()])
    _bank(tmp_path)
    library = load_library()
    assert sorted(library) == ["bank:My bank/calculus/tangent", "library:Topics/Calculus/power"]
    assert library["bank:My bank/calculus/tangent"].kind == "bank"

    # The private index is this machine's own: never written into the open bank.
    assert os.path.isfile(private_index_path())
    assert sorted(os.listdir(os.path.join(clone, "index"))) == ["plan_library.json"]
    saved = json.loads(open(private_index_path(), encoding="utf-8").read())
    assert [e["id"] for e in saved["entries"]] == ["bank:My bank/calculus/tangent"]
    assert saved["built_from"]["My bank"]["head"], "each bank's commit, to know when it changed"
    # A path given is that file alone, as the tools read it.
    assert list(load_library(os.path.join(clone, INDEX_RELATIVE))) == ["library:Topics/Calculus/power"]


def test_the_open_bank_added_as_a_bank_is_not_indexed_twice(tmp_path, monkeypatch):
    clone = _open_bank(tmp_path, monkeypatch, entries=[_library_entry()])
    folder = os.path.join(clone, "questions", "Topics", "Calculus", "power")
    os.makedirs(folder)
    with open(os.path.join(folder, "power.xml"), "w", encoding="utf-8") as f:
        f.write(QUESTION)
    (tmp_path / "question_banks.json").write_text(json.dumps([{"name": "Open", "path": clone}]), encoding="utf-8")
    assert list(load_library()) == ["library:Topics/Calculus/power"]


def test_the_private_index_is_built_again_when_a_bank_changed_and_keeps_its_words(tmp_path, monkeypatch):
    clone = _bank(tmp_path)
    builds = []
    real = plan_library.bank_entries
    monkeypatch.setattr(plan_library, "bank_entries", lambda banks: builds.append(1) or real(banks))

    first = load_library()
    assert list(first) == ["bank:My bank/calculus/tangent"] and builds == [1]
    load_library()
    assert builds == [1], "nothing changed: the index is read, not built"

    # Words the plan reader wrote (a billed call) are kept across a rebuild.
    saved = json.loads(open(private_index_path(), encoding="utf-8").read())
    saved["entries"][0]["rows"] = saved["entries"][0]["rows"].replace("GOAL |", "GOAL | the tangent's slope;", 1) \
        if "GOAL |" in saved["entries"][0]["rows"] else "GOAL | the tangent's slope\n" + saved["entries"][0]["rows"]
    saved["entries"][0]["words"] = True
    with open(private_index_path(), "w", encoding="utf-8") as f:
        json.dump(saved, f)

    # A question added and committed: the bank's commit moved, so the index is built again.
    folder = os.path.join(clone, "questions", "calculus", "second")
    os.makedirs(folder)
    with open(os.path.join(folder, "second.xml"), "w", encoding="utf-8") as f:
        f.write(QUESTION)
    _git(clone, "add", ".")
    _git(clone, "commit", "-m", "a second question")
    again = load_library()
    assert builds == [1, 1]
    assert sorted(again) == ["bank:My bank/calculus/second", "bank:My bank/calculus/tangent"]
    kept = again["bank:My bank/calculus/tangent"]
    assert kept.words and "the tangent's slope" in kept.form().get("GOAL")

    # A bank removed from the list: built again, without it.
    os.remove(tmp_path / "question_banks.json")
    assert load_library() == {} and builds == [1, 1, 1]


def test_build_plan_library_writes_the_private_index_and_carries_an_old_build_s_words(tmp_path, monkeypatch):
    _bank(tmp_path)
    old_entries, _ = plan_library.bank_entries(plan_library.private_banks())
    old = old_entries[0]
    old.rows, old.words = "GOAL | the slope of the tangent\n" + old.rows, True
    old_file = tmp_path / "old_plan_library.json"
    plan_library.save_library([old, _library_entry()], str(old_file))

    monkeypatch.setattr(sys, "argv", ["build_plan_library.py", "--words-from", str(old_file)])
    build_plan_library.main()
    saved = json.loads(open(private_index_path(), encoding="utf-8").read())
    assert [e["id"] for e in saved["entries"]] == ["bank:My bank/calculus/tangent"], "the banks only, never STACK's"
    assert saved["entries"][0]["words"] and "the slope of the tangent" in saved["entries"][0]["rows"]
    assert "My bank" in saved["built_from"]
    builds = []
    monkeypatch.setattr(plan_library, "bank_entries", lambda banks: builds.append(1) or ([], []))
    assert list(load_library()) == ["bank:My bank/calculus/tangent"] and builds == [], "the app takes it as it is"

    # STACK's library belongs to the open bank: only into a file named for it, never the private index.
    monkeypatch.setattr(sys, "argv", ["build_plan_library.py", "--library"])
    with pytest.raises(SystemExit):
        build_plan_library.main()
    monkeypatch.setattr(sys, "argv", ["build_plan_library.py", "--library", "--out", private_index_path()])
    with pytest.raises(SystemExit):
        build_plan_library.main()


# --- Saying so when it is missing ---------------------------------------------------------------------

def test_status_names_what_is_missing_and_how_to_fix_it(tmp_path):
    # Not copied yet: STACKER copies it by itself (tests/test_open_bank_copy.py), or a copy of one's own.
    not_yet = status({"OPEN_BANK_HOME": str(tmp_path / "copies")})["problem"]
    assert "isn't on this computer yet" in not_yet and "OPEN_BANK_DIR" in not_yet and "STACKER-open-bank" in not_yet
    assert "isn't at" in status({"OPEN_BANK_DIR": str(tmp_path / "nowhere")})["problem"]
    (tmp_path / "clone").mkdir()
    assert "index/plan_library.json" in status({"OPEN_BANK_DIR": str(tmp_path / "clone")})["problem"]
    # The index without the catalog is still a problem: the Author's examples shelf would be empty.
    (tmp_path / "clone" / "index").mkdir()
    (tmp_path / "clone" / "index" / "plan_library.json").write_text("[]", encoding="utf-8")
    only_index = status({"OPEN_BANK_DIR": str(tmp_path / "clone")})["problem"]
    assert "index/examples_catalog.json" in only_index and "plan_library.json" not in only_index
    (tmp_path / "clone" / "index" / "examples_catalog.json").write_text("[]", encoding="utf-8")
    assert status({"OPEN_BANK_DIR": str(tmp_path / "clone")})["problem"] == ""


def test_the_planner_hears_the_open_bank_is_missing_with_or_without_the_person_s_banks(tmp_path):
    nothing = SimilarQuestions(k=3).search("derivative")
    assert nothing.startswith("There are no similar questions here.") and "OPEN_BANK_DIR" in nothing

    _bank(tmp_path)
    similar = SimilarQuestions(k=3)
    first = similar.search("tangent slope")
    # Where it is from as the person is told it, its bank and path (2026-11-26, the Planner's start_from).
    assert "(your bank, " in first, "the person's own banks are still searched"
    assert "Only the person's own banks were searched." in first and "OPEN_BANK_DIR" in first
    assert "OPEN_BANK_DIR" not in similar.search("tangent"), "said once, on the first search"


def test_the_index_kept_between_searches_follows_the_library(tmp_path, monkeypatch):
    _open_bank(tmp_path, monkeypatch, entries=[_library_entry()])
    first = default_index()
    assert isinstance(first, PlanIndex) and default_index() is first, "the same library: the same index"
    _bank(tmp_path)
    assert default_index() is not first, "a bank added: searched again from a new index"


def test_the_server_s_watcher_builds_the_index_so_a_search_waits_for_nothing(tmp_path, monkeypatch):
    """2026-11-29: the index built in the background as the server starts; a search then skips the check."""
    from agents import plan_library, similar_questions
    _open_bank(tmp_path, monkeypatch, entries=[_library_entry()])
    started = []
    monkeypatch.setattr(similar_questions, "_start_watch", started.append)
    similar_questions.watch_in_background()
    similar_questions.watch_in_background()
    assert len(started) == 1, "one watcher a process"
    similar_questions.watch_once()
    built = similar_questions._index_cache["index"]
    assert isinstance(built, PlanIndex)
    checks = []
    real = plan_library.library_signature
    monkeypatch.setattr(plan_library, "library_signature", lambda: checks.append(1) or real())
    assert default_index() is built and checks == [], "trusted: no check, no build"
    similar_questions._index_cache["checked"] -= 3 * similar_questions.WATCH_SECONDS
    assert default_index() is built and checks == [1], "a watcher gone quiet: the search checks for itself"


def test_the_stand_in_keeps_its_index_in_its_own_folder(tmp_path):
    """A browser test run from a checkout left private_index.json there, and the next build of the app refused
    to start because of it (2026-12-29). In a process of its own: _isolate changes the whole process."""
    env = {k: v for k, v in os.environ.items() if k != "PRIVATE_PLAN_INDEX"}
    said = subprocess.run(
        [sys.executable, "-c", "import sys; from webapp.server import standin; standin._isolate(sys.argv[1], []); "
         "from agents.plan_library import private_index_path; print(private_index_path())", str(tmp_path)],
        capture_output=True, text=True, env=env, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert said.returncode == 0, said.stderr
    assert os.path.dirname(said.stdout.strip()) == str(tmp_path)
