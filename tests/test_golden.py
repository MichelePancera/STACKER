"""
Golden questions (agents/golden.py; not golden_steps): the mark read from a question's folder, its fields in
both index entries (and old index files without them still loading), the ranking rule in the Planner's and
the Author's searches, and tools/build_open_bank.py keeping and indexing every question folder it didn't
seed, golden or not (a regression: it used to delete them). A fake STACK library and a fake open bank in
tmp_path; no model, no network.
"""

import json
import os
import sys

import pytest

from agents.examples_catalog import Example, load_catalog
from agents.examples_search import ExampleIndex
from agents.golden import GOLDEN_LEAD, golden_entries, golden_file, is_golden, ranking_key, read_golden
from agents.open_bank import CATALOG_RELATIVE, INDEX_RELATIVE
from agents.plan_library import PlanEntry, entries_for, load_library
from agents.plan_search import PlanIndex, proposal_lines, where_text
from tests.test_plan_reader import QUESTION

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build_open_bank  # noqa: E402
from agents.examples_catalog import LIBRARY_FOLDER  # noqa: E402


# --- The mark ---------------------------------------------------------------------------------------------

def test_a_question_is_golden_when_its_folder_holds_its_golden_file(tmp_path):
    folder = tmp_path / "questions" / "calculus" / "tangent"
    folder.mkdir(parents=True)
    assert read_golden(str(folder)) is None and not is_golden(str(folder))
    assert golden_file(str(folder)) == str(folder / "tangent_golden.md"), "named after the question's own folder"

    (folder / "tangent_golden.md").write_text("\n# Why\n\nOne idea, two boxes, follow-through.\n", encoding="utf-8")
    assert read_golden(str(folder)) == "# Why\n\nOne idea, two boxes, follow-through."
    assert is_golden(str(folder)) and is_golden(folder), "a path, as str or Path"

    (folder / "tangent_golden.md").write_text("", encoding="utf-8")
    assert read_golden(str(folder)) == "" and is_golden(str(folder)), "the file is the mark, even empty"

    other = tmp_path / "questions" / "calculus" / "other"
    other.mkdir()
    (other / "tangent_golden.md").write_text("not this folder's", encoding="utf-8")
    assert not is_golden(str(other)), "only the file named after the folder counts"


def test_an_entry_says_it_is_golden_and_golden_entries_keeps_only_those():
    plain, golden = Example("a", "A", "x"), Example("b", "B", "x", golden=True, golden_why="why")
    assert not is_golden(plain) and is_golden(golden)
    assert golden_entries({"a": plain, "b": golden}) == {"b": golden}
    plans = {"library:a": PlanEntry("library:a", "A", "library"), "open:b": PlanEntry("open:b", "B", "open", golden=True)}
    assert list(golden_entries(plans)) == ["open:b"]


# --- Index files: the new fields, and old files still loading ---------------------------------------------

def test_index_files_written_before_the_golden_fields_still_load(tmp_path):
    plans = tmp_path / "plan_library.json"
    plans.write_text(json.dumps([
        {"id": "library:old", "title": "Old", "kind": "library", "rows": "GOAL | x"},
        {"id": "open:new", "title": "New", "kind": "open", "golden": True, "golden_why": "Because."},
    ]), encoding="utf-8")
    library = load_library(str(plans))
    assert (library["library:old"].golden, library["library:old"].golden_why) == (False, "")
    assert (library["open:new"].golden, library["open:new"].golden_why) == (True, "Because.")

    catalog = tmp_path / "examples_catalog.json"
    catalog.write_text(json.dumps([
        {"id": "Topics/old", "title": "Old", "level": "x"},
        {"id": "open:new", "title": "New", "level": "x", "golden": True, "golden_why": "Because."},
    ]), encoding="utf-8")
    examples = load_catalog(str(catalog))
    assert not examples["Topics/old"].golden and examples["open:new"].golden_why == "Because."


def test_the_open_bank_s_other_questions_are_among_the_kinds_searched_by_default():
    library = {key: PlanEntry(key, key, key.split(":")[0]) for key in ("library:a", "open:b", "bank:c")}
    assert [e.id for e in entries_for(library)] == ["library:a", "open:b", "bank:c"]


# --- The ranking --------------------------------------------------------------------------------------------

def test_the_lead_is_a_multiplier_on_a_match_only():
    assert ranking_key(0.8, True) == pytest.approx(0.8 * (1 + GOLDEN_LEAD))
    assert ranking_key(0.8, False) == 0.8
    assert ranking_key(0.0, True) == 0.0, "a golden question that matches nothing stays at nothing"


def _example(key: str, title: str, description: str, topic: str = "Linear algebra", golden: bool = False) -> Example:
    return Example(key, title, "x", description=description, topic=topic, golden=golden)


def _catalog(golden: bool = True) -> dict:
    examples = [
        _example("a/plain", "Eigenvalues of a matrix", "Find the eigenvalues of the matrix."),
        # The same question, a little wordier: a little lower on the words alone.
        _example("b/close", "Eigenvalues of a matrix", "Find the eigenvalues of the matrix and say what they tell about it.",
                 golden=golden),
        _example("c/weak", "Matrix multiplication", "Multiply the two matrices.", golden=golden),
        _example("d/off", "Integration by parts", "Integrate x times exp of x.", topic="Calculus", golden=golden),
        _example("e/other", "Fractions", "Add two fractions.", topic="Arithmetic"),
    ]
    return {e.id: e for e in examples}


def test_a_golden_example_of_similar_score_goes_first_but_never_ahead_of_a_clearly_better_match():
    request = "eigenvalues of a matrix"
    plain = dict(ExampleIndex(_catalog(golden=False)).ranked(request))
    # What the test stands on: b a little below a, c well below, d not matching at all.
    assert plain["b/close"] < plain["a/plain"] < plain["b/close"] * (1 + GOLDEN_LEAD)
    assert 0 < plain["c/weak"] * (1 + GOLDEN_LEAD) < plain["a/plain"] and plain["d/off"] == 0

    ranked = ExampleIndex(_catalog()).ranked(request)
    order = [key for key, _score in ranked]
    assert order[:3] == ["b/close", "a/plain", "c/weak"], "golden b ahead of a; golden c, a weak match, still behind"
    assert dict(ranked) == plain, "the scores given back are the real ones: only the order changes"
    shortlist = ExampleIndex(_catalog()).shortlist(request)
    assert "d/off" not in shortlist, "a golden example on something else is not shortlisted"


def test_with_nothing_golden_the_examples_order_is_as_before():
    index = ExampleIndex(_catalog(golden=False))
    ranked = index.ranked("eigenvalues of a matrix")
    assert ranked == sorted(ranked, key=lambda pair: (-round(pair[1], 9), pair[0]))


def _plans(golden: bool = True) -> dict:
    entries = [
        PlanEntry("library:plain", "Eigenvalues", "library",
                  rows="GOAL | find the eigenvalues of a 2x2 matrix\nKEYWORDS | eigenvalues; matrix"),
        PlanEntry("open:close", "Eigenvalues", "open", golden=golden,
                  rows="GOAL | find the eigenvalues of a 2x2 matrix and interpret them as stretch factors\n"
                       "KEYWORDS | eigenvalues; matrix; geometry"),
        PlanEntry("open:weak", "Matrix product", "open", golden=golden,
                  rows="GOAL | multiply two matrices\nKEYWORDS | matrix product"),
        PlanEntry("library:off", "By parts", "library", golden=golden,
                  rows="GOAL | integrate by parts\nKEYWORDS | integration"),
        PlanEntry("library:other", "Fractions", "library", rows="GOAL | add fractions\nKEYWORDS | fractions"),
    ]
    return {e.id: e for e in entries}


def test_a_golden_plan_of_similar_score_is_proposed_first_but_not_an_off_topic_one():
    plain = {e.id: score for e, score in PlanIndex(_plans(golden=False)).propose("eigenvalues matrix", k=5)}
    assert plain["open:close"] < plain["library:plain"] < plain["open:close"] * (1 + GOLDEN_LEAD)
    assert plain["open:weak"] * (1 + GOLDEN_LEAD) < plain["library:plain"] and "library:off" not in plain

    proposed = PlanIndex(_plans()).propose("eigenvalues matrix", k=5)
    assert [e.id for e, _ in proposed] == ["open:close", "library:plain", "open:weak"]
    assert {e.id: score for e, score in proposed} == plain, "the real scores"
    assert [e.id for e, _ in PlanIndex(_plans(golden=False)).propose("eigenvalues matrix", k=5)] == \
        ["library:plain", "open:close", "open:weak"], "nothing golden: by score, as before"


def test_where_a_plan_comes_from_names_the_open_bank_and_a_golden_question():
    assert where_text(PlanEntry("bank:x", "X", "bank")) == "your bank"
    assert where_text(PlanEntry("library:x", "X", "library", licence="CC BY-SA 4.0")) == "STACK's library, CC BY-SA 4.0"
    assert where_text(PlanEntry("open:x", "X", "open", licence="CC BY 4.0", golden=True)) == \
        "the open bank, CC BY 4.0, a golden question"
    assert "(the open bank)" in proposal_lines([(PlanEntry("open:x", "X", "open", topic="Algebra"), 1.0)])


# --- The build tool: every folder kept and indexed ----------------------------------------------------------

def _stack(tmp_path, *names: str) -> str:
    """A clone of STACK's source with one library question per name, under Topics/Calculus/."""
    root = tmp_path / "stack" / LIBRARY_FOLDER / "Topics" / "Calculus"
    root.mkdir(parents=True, exist_ok=True)
    for name in names:
        (root / f"{name}.xml").write_text(QUESTION, encoding="utf-8")
    return str(tmp_path / "stack")


CONTRIBUTED_LOG = """# Metadata — Contributed/limits/my_limit/my_limit.xml

## Entry 1 — added by hand

- **Source:** written by Santiago for the open bank.
- **Licence:** CC BY-SA 4.0, by Santiago.
"""


def _contribution(out, path: str = "Contributed/limits/my_limit", log: str = CONTRIBUTED_LOG):
    """A question folder the seed never wrote: its XML, its plan and its log."""
    folder = out / "questions" / path
    folder.mkdir(parents=True)
    leaf = path.rsplit("/", 1)[-1]
    (folder / f"{leaf}.xml").write_text(QUESTION.replace("Tangent", "My limit"), encoding="utf-8")
    (folder / f"{leaf}_description.md").write_text("GOAL: the slope of a tangent, as a limit.\n", encoding="utf-8")
    (folder / f"{leaf}_logs.md").write_text(log, encoding="utf-8")
    return folder


def _snapshot(folder) -> dict:
    return {name: (folder / name).read_bytes() for name in sorted(os.listdir(folder))}


def _indexes(out) -> tuple:
    plans = {e["id"]: e for e in json.loads((out / INDEX_RELATIVE).read_text(encoding="utf-8"))}
    examples = {e["id"]: e for e in json.loads((out / CATALOG_RELATIVE).read_text(encoding="utf-8"))}
    return plans, examples


def test_a_rebuild_keeps_a_folder_it_did_not_seed_and_indexes_it(tmp_path, monkeypatch):
    source, out = _stack(tmp_path, "tangent"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    folder = _contribution(out)
    before = _snapshot(folder)

    counts = build_open_bank.build(str(out), source_dir=source)
    assert _snapshot(folder) == before, "never rewritten, never removed (the old sweep deleted it)"
    assert counts["removed"] == 0 and counts["kept"] == ["Contributed/limits/my_limit"]

    plans, examples = _indexes(out)
    assert list(plans) == ["library:Topics/Calculus/tangent", "open:Contributed/limits/my_limit"]
    entry = plans["open:Contributed/limits/my_limit"]
    assert (entry["kind"], entry["path"], entry["title"]) == ("open", "Contributed/limits/my_limit", "My limit")
    assert entry["plan"] == "GOAL: the slope of a tangent, as a limit.", "its plan is its _description.md"
    assert (entry["licence"], entry["source"]) == ("CC BY-SA 4.0", "written by Santiago for the open bank")
    assert entry["rows"] and entry["question"] == "" and not entry["golden"]
    example = examples["open:Contributed/limits/my_limit"]
    assert example["level"] == build_open_bank.OPEN_LEVEL and "QUESTIONVARIABLES:" in example["fields"]
    assert example["topic"] == "Contributed › Limits", "its topic from its folders"

    # Searched: the Planner's library, its index and the Author's catalog all have it.
    monkeypatch.setenv("OPEN_BANK_DIR", str(out))
    library = load_library()
    assert "open:Contributed/limits/my_limit" in library
    assert "open:Contributed/limits/my_limit" in [e.id for e, _ in PlanIndex(library).propose("tangent slope", k=5)]
    assert "open:Contributed/limits/my_limit" in load_catalog()

    # The plan reader's words written into the clone's index are carried by the next rebuild, with no --words-from.
    plans_file = out / INDEX_RELATIVE
    saved = json.loads(plans_file.read_text(encoding="utf-8"))
    for item in saved:
        if item["id"] == "open:Contributed/limits/my_limit":
            item["rows"], item["words"] = "GOAL | the slope of the tangent as a limit\n" + item["rows"], True
    plans_file.write_text(json.dumps(saved), encoding="utf-8")
    build_open_bank.build(str(out), source_dir=source)
    again = _indexes(out)[0]["open:Contributed/limits/my_limit"]
    assert again["words"] and "the slope of the tangent as a limit" in again["rows"]


def test_a_golden_folder_gets_golden_and_its_description_in_both_index_entries(tmp_path):
    source, out = _stack(tmp_path, "tangent"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    folder = _contribution(out)
    (folder / "my_limit_golden.md").write_text("Golden: one idea, tested twice.\n", encoding="utf-8")
    counts = build_open_bank.build(str(out), source_dir=source)
    assert counts["golden"] == ["open:Contributed/limits/my_limit"]
    plans, examples = _indexes(out)
    for entry in (plans["open:Contributed/limits/my_limit"], examples["open:Contributed/limits/my_limit"]):
        assert (entry["golden"], entry["golden_why"]) == (True, "Golden: one idea, tested twice.")
    assert not plans["library:Topics/Calculus/tangent"]["golden"]
    assert not examples["Topics/Calculus/tangent"]["golden"]


def test_a_golden_seeded_question_is_never_rewritten_or_removed_and_keeps_its_id(tmp_path):
    source, out = _stack(tmp_path, "tangent", "other"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    folder = out / "questions" / "Topics" / "Calculus" / "tangent"
    (folder / "tangent_golden.md").write_text("Why: the model of a two-part question.", encoding="utf-8")
    # A person's own edit of the golden question: a rebuild must not put STACK's version back.
    xml = folder / "tangent.xml"
    xml.write_text(xml.read_text(encoding="utf-8").replace("<text>Tangent</text>", "<text>Tangent, edited</text>")
                   .replace("The slope at", "The gradient at"), encoding="utf-8")
    before = _snapshot(folder)

    build_open_bank.build(str(out), source_dir=source)
    assert _snapshot(folder) == before
    plans, examples = _indexes(out)
    entry = plans["library:Topics/Calculus/tangent"]
    assert entry["golden"] and entry["kind"] == "library" and entry["path"] == "Topics/Calculus/tangent"
    assert entry["licence"] == "CC BY-SA 4.0" and entry["topic"] == "Topics › Calculus"
    assert examples["Topics/Calculus/tangent"]["golden"], "the catalog keeps STACK's id for it"
    fields = examples["Topics/Calculus/tangent"]["fields"]
    assert entry["title"] == "Tangent, edited" and "The gradient at" in fields, "read from its own files, not STACK's"

    # STACK drops it from the library: still kept, still indexed.
    os.remove(os.path.join(source, LIBRARY_FOLDER, "Topics", "Calculus", "tangent.xml"))
    counts = build_open_bank.build(str(out), source_dir=source)
    assert counts["removed"] == 0 and _snapshot(folder) == before
    plans, _ = _indexes(out)
    assert plans["library:Topics/Calculus/tangent"]["golden"]


def test_a_seeded_question_changed_since_is_left_as_it_is(tmp_path):
    source, out = _stack(tmp_path, "tangent"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    folder = out / "questions" / "Topics" / "Calculus" / "tangent"
    with open(folder / "tangent_logs.md", "a", encoding="utf-8") as f:
        f.write("\n## Entry 2 — improved\n\n- **Changed:** a third part added.\n")
    (folder / "tangent_description.md").write_text("GOAL: tangent, then normal.\n", encoding="utf-8")
    before = _snapshot(folder)
    build_open_bank.build(str(out), source_dir=source)
    assert _snapshot(folder) == before
    entry = _indexes(out)[0]["library:Topics/Calculus/tangent"]
    assert entry["plan"] == "GOAL: tangent, then normal.", "a changed plan is searched as written"


def test_a_seeded_question_the_library_dropped_is_still_removed(tmp_path):
    source, out = _stack(tmp_path, "tangent", "other"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    os.remove(os.path.join(source, LIBRARY_FOLDER, "Topics", "Calculus", "other.xml"))
    counts = build_open_bank.build(str(out), source_dir=source)
    assert counts["removed"] == 1 and not (out / "questions" / "Topics" / "Calculus" / "other").exists()
    assert list(_indexes(out)[0]) == ["library:Topics/Calculus/tangent"]


def test_a_seeded_folder_copied_by_a_person_is_theirs_not_a_duplicate_to_remove(tmp_path):
    source, out = _stack(tmp_path, "tangent"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    seeded = out / "questions" / "Topics" / "Calculus" / "tangent"
    copy = out / "questions" / "Topics" / "Calculus" / "tangent2"
    copy.mkdir()
    (copy / "tangent2.xml").write_bytes((seeded / "tangent.xml").read_bytes())
    (copy / "tangent2_logs.md").write_bytes((seeded / "tangent_logs.md").read_bytes())   # names the other folder
    counts = build_open_bank.build(str(out), source_dir=source)
    assert counts["removed"] == 0 and copy.is_dir()
    assert "open:Topics/Calculus/tangent2" in _indexes(out)[0]


def test_a_new_library_question_never_takes_a_folder_a_question_already_has(tmp_path):
    source, out = _stack(tmp_path, "tangent"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    log = CONTRIBUTED_LOG.replace("Contributed/limits/my_limit/my_limit", "Topics/Calculus/newq/newq")
    folder = _contribution(out, "Topics/Calculus/newq", log)
    before = _snapshot(folder)
    _stack(tmp_path, "newq")   # STACK adds a question of that name
    build_open_bank.build(str(out), source_dir=source)
    assert _snapshot(folder) == before
    plans = _indexes(out)[0]
    assert plans["library:Topics/Calculus/newq"]["path"] == "Topics/Calculus/newq_b"
    assert plans["open:Topics/Calculus/newq"]["path"] == "Topics/Calculus/newq"


def test_a_question_under_a_licence_left_out_is_kept_but_not_indexed(tmp_path):
    source, out = _stack(tmp_path, "tangent"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    folder = _contribution(out, log=CONTRIBUTED_LOG.replace("CC BY-SA 4.0", "CC BY-NC 4.0"))
    counts = build_open_bank.build(str(out), source_dir=source)
    assert folder.is_dir() and counts["left out"] == ["open:Contributed/limits/my_limit"]
    plans, examples = _indexes(out)
    assert "open:Contributed/limits/my_limit" not in plans and "open:Contributed/limits/my_limit" not in examples


def test_an_empty_library_removes_nothing(tmp_path):
    source, out = _stack(tmp_path, "tangent"), tmp_path / "open-bank"
    build_open_bank.build(str(out), source_dir=source)
    os.remove(os.path.join(source, LIBRARY_FOLDER, "Topics", "Calculus", "tangent.xml"))
    with pytest.raises(SystemExit):
        build_open_bank.build(str(out), source_dir=source)
    assert (out / "questions" / "Topics" / "Calculus" / "tangent" / "tangent.xml").is_file()
