"""
agents/analysis_handover.py: an analysis's "batch" decisions become a batch's list, and only "Start fixing" files
anything. Every run folder here is written by hand in tmp_path; the issue and the batch are stand-ins (no git, no
GitHub, no bank).
"""

import json
import os
from types import SimpleNamespace

import pytest

from agents import analysis_handover as h
from agents.bank_analysis import AnalyzeError

XML = '<?xml version="1.0"?>\n<quiz><question type="stack"><name><text>{name}</text></name></question></quiz>\n'


@pytest.fixture
def home(tmp_path):
    return str(tmp_path / "runs")


def make_run(home, name="r1", kind="configured", layout="native", source_dir="", findings=None, decisions=None,
             gaps=None, groups=None, paths=("U1/a", "U1/b", "U2/c")):
    """A run folder as bank_analysis leaves it, in the shapes the handover reads."""
    folder = os.path.join(home, name)
    os.makedirs(os.path.join(folder, "source"), exist_ok=True)
    questions = []
    for p in paths:
        xml = os.path.join(folder, "source", *p.split("/")) + ".xml"
        os.makedirs(os.path.dirname(xml), exist_ok=True)
        with open(xml, "w", encoding="utf-8") as f:
            f.write(XML.format(name=f"Question {p.rsplit('/', 1)[-1]}"))
        questions.append({"path": p, "xml": xml, "plan": ""})
    info = {"name": "Algebra bank", "kind": kind, "dir": source_dir or folder, "layout": layout, "run": name,
            "created": "2026-12-01T10:00:00", "questions": questions}
    files = {"run.json": info, "findings.json": findings if findings is not None else FINDINGS}
    if gaps is not None:
        files["gaps.json"] = gaps
    if groups is not None:
        files["groups.json"] = groups
    for file, data in files.items():
        with open(os.path.join(folder, file), "w", encoding="utf-8") as f:
            json.dump(data, f)
    with open(os.path.join(folder, "decisions.jsonl"), "w", encoding="utf-8") as f:
        for row in decisions or []:
            f.write(json.dumps(row) + "\n")
    return name


FINDINGS = [
    {"id": "F1", "kind": "the model answer doesn't get full marks", "track": "check", "real": True,
     "paths": ["U1/a", "U2/c"], "details": {"U1/a": "PRT1 gives 0.5", "U2/c": "PRT2 gives 0"}},
    {"id": "F2", "kind": "teaching: say why", "track": "teaching", "real": False,
     "paths": ["U1/a", "U1/b"], "details": {"U1/a": "add a hint", "U1/b": "explain the sign"}},
]

GAPS = {"gaps": [
    {"id": "M1", "group": "", "what": "inverse of a 3x3 matrix", "why": "the set stops at 2x2",
     "request": {"topic": "inverse matrix", "student": "computes the inverse", "answer": "a matrix", "level": ""},
     "found": [{"id": "x1", "title": "Inverse 3x3", "where": "open bank"}]},
    {"id": "M2", "group": "G1", "what": "determinant by cofactors", "why": "used later",
     "request": {"topic": "determinants", "student": "expands", "answer": "a number", "level": "first year"},
     "found": []},
], "covered": {"": "the basics"}, "searched": True}

GROUPS = [{"id": "G1", "title": "Unit 1", "goal": "matrices", "paths": ["U1/a", "U1/b"]},
          {"id": "G2", "title": "Unit 2", "goal": "systems", "paths": ["U2/c"]}]


def decision(finding, path, choice="batch", note="", kind=None):
    kinds = {f["id"]: f["kind"] for f in FINDINGS}
    return {"finding": finding, "kind": kind if kind is not None else kinds.get(finding, ""), "path": path,
            "choice": choice, "note": note}


# --- fix_items ----------------------------------------------------------------------------------------------------

def test_a_star_decision_counts_for_every_question_of_its_finding(home):
    run = make_run(home, decisions=[decision("F1", "*")])
    items = h.fix_items(run, home)
    assert [(i["kind"], i["path"]) for i in items] == [("change", "U1/a"), ("change", "U2/c")]
    assert items[0]["what"] == ["the model answer doesn't get full marks: PRT1 gives 0.5"]
    assert items[1]["what"] == ["the model answer doesn't get full marks: PRT2 gives 0"]
    assert items[0]["title"] == "Fix: Question a (U1/a)"


def test_the_latest_decision_per_finding_and_question_wins(home):
    run = make_run(home, decisions=[decision("F1", "*"), decision("F1", "U2/c", "skipped"),
                                    decision("F2", "U1/b", "later"), decision("F2", "U1/b", "batch", note="keep short")])
    items = h.fix_items(run, home)
    assert [i["path"] for i in items] == ["U1/a", "U1/b"]
    assert items[1]["what"] == ["teaching: say why: explain the sign (the person's note: keep short)"]
    # And a later "*" overrides an earlier single "batch".
    run2 = make_run(home, name="r2", decisions=[decision("F1", "U1/a"), decision("F1", "*", "fixed")])
    assert h.fix_items(run2, home) == []


def test_one_question_gathers_every_finding_chosen_for_it(home):
    run = make_run(home, decisions=[decision("F1", "U1/a"), decision("F2", "U1/a")])
    [item] = h.fix_items(run, home)
    assert item["what"] == ["the model answer doesn't get full marks: PRT1 gives 0.5", "teaching: say why: add a hint"]


def test_a_decision_follows_its_kind_when_the_ids_moved(home):
    # The findings were listed again since: F1 now names the teaching kind. The decision's kind finds its finding.
    moved = [dict(FINDINGS[1], id="F1"), dict(FINDINGS[0], id="F2")]
    run = make_run(home, findings=moved, decisions=[decision("F1", "U2/c", kind=FINDINGS[0]["kind"])])
    [item] = h.fix_items(run, home)
    assert item["path"] == "U2/c" and item["what"][0].startswith("the model answer")


def test_gaps_decided_batch_come_after_the_changes_by_group_then_path(home):
    run = make_run(home, gaps=GAPS, groups=GROUPS,
                   decisions=[decision("F1", "*"), decision("F2", "U1/b"),
                              {"finding": "M1", "kind": "gap", "path": "", "choice": "batch", "note": ""},
                              {"finding": "M2", "kind": "gap", "path": "", "choice": "batch", "note": ""}])
    items = h.fix_items(run, home)
    assert [(i["kind"], i.get("path") or i["id"], i["group"]) for i in items] == [
        ("change", "U1/a", "G1"), ("change", "U1/b", "G1"), ("change", "U2/c", "G2"),
        ("new", "M2", "G1"), ("new", "M1", "")]
    new = items[4]
    assert new["title"] == "New: Inverse of a 3x3 matrix"
    assert "Topic: inverse matrix" in new["request"] and "Level" not in new["request"]
    assert new["why"] == "the set stops at 2x2" and new["similar"] == ["Inverse 3x3"]


def test_a_gap_not_decided_batch_is_left_out(home):
    run = make_run(home, gaps=GAPS, decisions=[{"finding": "M1", "path": "", "choice": "later", "kind": "gap"}])
    assert h.fix_items(run, home) == []


def test_nothing_chosen_means_nothing_to_fix(home):
    run = make_run(home, decisions=[decision("F1", "*", "skipped")])
    assert h.fix_items(run, home) == []
    assert "Nothing is chosen" in h.batch_preview(run, home)


# --- batch_preview ------------------------------------------------------------------------------------------------

def test_the_preview_names_the_analysis_the_groups_and_each_item(home):
    run = make_run(home, gaps=GAPS, groups=GROUPS,
                   decisions=[decision("F1", "U1/a"), {"finding": "M1", "kind": "gap", "path": "", "choice": "batch"}])
    text = h.batch_preview(run, home)
    assert text.startswith("Issue: Fixes from the analysis of Algebra bank: 1 to change, 1 to write")
    assert "`r1`" in text and "3 questions analysed" in text
    assert "**Groups touched**" in text and "- G1 Unit 1: matrices" in text and "G2" not in text
    assert "1. Change `U1/a` [G1]:\n   - the model answer doesn't get full marks: PRT1 gives 0.5" in text
    assert "2. New: Inverse of a 3x3 matrix" in text and "Similar questions already in a bank: Inverse 3x3" in text
    assert 'Say "Start fixing"' in text


def test_the_preview_of_a_folder_says_why_it_cant_be_a_batch(home):
    run = make_run(home, kind="path", layout="native", decisions=[decision("F1", "U1/a")])
    text = h.batch_preview(run, home)
    assert "Start fixing" not in text and "not a bank configured" in text


def test_fix_items_and_the_preview_create_nothing(home, monkeypatch, tmp_path):
    from agents import bank_requests, batch as batches, question_bank

    def forbidden(*args, **kwargs):
        raise AssertionError("nothing may be created before Start fixing")
    monkeypatch.setattr(bank_requests, "create_request", forbidden)
    monkeypatch.setattr(question_bank, "create_issue", forbidden)
    monkeypatch.setattr(batches, "create", forbidden)
    monkeypatch.setattr(batches, "set_questions", forbidden)
    run = make_run(home, gaps=GAPS, decisions=[decision("F1", "*"), {"finding": "M1", "path": "", "choice": "batch"}])
    before = sorted(os.listdir(os.path.join(home, run)))
    h.fix_items(run, home)
    h.batch_preview(run, home)
    assert sorted(os.listdir(os.path.join(home, run))) == before
    assert not os.path.exists(os.environ["BATCHES_DIR"]) or not os.listdir(os.environ["BATCHES_DIR"])


# --- can_hand_over --------------------------------------------------------------------------------------------------

def test_only_a_configured_bank_can_be_handed_over(tmp_path):
    export = tmp_path / "unit3.xml"
    export.write_text("<quiz/>")
    assert h.can_hand_over({"kind": "configured", "layout": "native"}) == ""
    assert "open bank" in h.can_hand_over({"kind": "open", "layout": "native"})
    assert "community bank" in h.can_hand_over({"kind": "community", "layout": "gitsync"})
    assert "Moodle export" in h.can_hand_over({"kind": "path", "layout": "loose", "dir": str(export)})
    assert "folder" in h.can_hand_over({"kind": "path", "layout": "loose", "dir": str(tmp_path)})
    assert "folder" in h.can_hand_over({"kind": "path", "layout": "native", "dir": str(tmp_path)})
    for kind in ("open", "community", "path"):
        assert "preview" in h.can_hand_over({"kind": kind, "layout": "native", "dir": str(tmp_path)})


# --- hand_over ------------------------------------------------------------------------------------------------------

class Fakes:
    """Stand-ins for the issue, the bank's file list and the batch, recording each call."""

    def __init__(self, layout="native", files=("U1/a/a.xml", "U1/b.xml", "U2/c/c.xml"), fail_set=0):
        self.bank = SimpleNamespace(name="Algebra bank", path="/nowhere", layout=layout)
        self.files = list(files)
        self.requests, self.batches, self.lists = [], [], []
        self.fail_set = fail_set

    def seams(self):
        return {"resolve_bank": lambda name: self.bank, "list_files": lambda bank: self.files,
                "create_request": self.create_request, "create_batch": self.create_batch,
                "set_questions": self.set_questions}

    def create_request(self, bank, title, body):
        self.requests.append((title, body))
        return 41 + len(self.requests)

    def create_batch(self, bank_name, issue):
        self.batches.append((bank_name, issue))
        return SimpleNamespace(id=f"b{len(self.batches)}")

    def set_questions(self, batch_id, questions):
        if self.fail_set:
            self.fail_set -= 1
            raise ValueError("GitHub is down")
        self.lists.append((batch_id, questions))


def test_hand_over_files_the_request_and_sets_the_batch_once(home):
    run = make_run(home, gaps=GAPS, decisions=[decision("F1", "*"), decision("F2", "U1/b"),
                                               {"finding": "M1", "path": "", "choice": "batch"}])
    fakes = Fakes()
    done = h.hand_over(run, home, **fakes.seams())
    assert done["issue"] == 42 and done["batch"] == "b1"
    [(title, body)] = fakes.requests
    preview = h.batch_preview(run, home)
    assert preview.startswith(f"Issue: {title}\n\n{body}")
    assert fakes.batches == [("Algebra bank", 42)]
    [(batch_id, questions)] = fakes.lists
    assert batch_id == "b1"
    # The run's path becomes the bank's file: in its own folder (U1/a/a.xml) or a lone file (U1/b.xml).
    assert [(q["mode"], q["path"]) for q in questions] == [("EDIT", "U1/a/a.xml"), ("EDIT", "U1/b.xml"),
                                                           ("EDIT", "U2/c/c.xml"), ("NEW", "")]
    assert "`U1/a/a.xml`" in questions[0]["body"] and "PRT1 gives 0.5" in questions[0]["body"]
    assert "Topic: inverse matrix" in questions[3]["body"] and "Inverse 3x3" in questions[3]["body"]
    assert len({q["title"] for q in questions}) == 4
    assert "/banks/Algebra%20bank/requests/42/batch" in done["said"] and "action open" in done["said"]
    assert "Start" in done["said"]
    # A second "Start fixing" files nothing: the recorded handover is answered.
    again = h.hand_over(run, home, **fakes.seams())
    assert (again["issue"], again["batch"]) == (42, "b1") and "Already handed over" in again["said"]
    assert len(fakes.requests) == 1 and len(fakes.batches) == 1 and len(fakes.lists) == 1
    with open(os.path.join(home, run, "handover.json"), encoding="utf-8") as f:
        assert json.load(f)["done"] is True


def test_a_gitsync_question_is_its_file_under_top(home):
    run = make_run(home, layout="gitsync", decisions=[decision("F1", "U1/a")])
    fakes = Fakes(layout="gitsync", files=["U1/a.xml"])
    h.hand_over(run, home, **fakes.seams())
    assert fakes.lists[0][1][0]["path"] == "U1/a.xml"


def test_a_failure_after_the_issue_never_files_a_second_one(home):
    run = make_run(home, decisions=[decision("F1", "U1/a")])
    fakes = Fakes(fail_set=1)
    with pytest.raises(ValueError, match="GitHub is down"):
        h.hand_over(run, home, **fakes.seams())
    done = h.hand_over(run, home, **fakes.seams())
    assert done["issue"] == 42 and len(fakes.requests) == 1 and len(fakes.batches) == 1 and len(fakes.lists) == 1


def test_hand_over_refuses_a_source_that_isnt_a_configured_bank(home):
    fakes = Fakes()
    for kind in ("open", "community", "path"):
        run = make_run(home, name=f"r-{kind}", kind=kind, decisions=[decision("F1", "U1/a")])
        with pytest.raises(AnalyzeError):
            h.hand_over(run, home, **fakes.seams())
    assert fakes.requests == [] and fakes.batches == []


def test_hand_over_refuses_when_nothing_is_chosen(home):
    run = make_run(home, decisions=[decision("F1", "*", "later")])
    fakes = Fakes()
    with pytest.raises(AnalyzeError, match="Nothing is chosen"):
        h.hand_over(run, home, **fakes.seams())
    assert fakes.requests == [] and not os.path.exists(os.path.join(home, run, "handover.json"))


def test_hand_over_refuses_before_filing_when_a_question_left_main(home):
    run = make_run(home, decisions=[decision("F1", "*")])
    fakes = Fakes(files=["U1/a/a.xml"])
    with pytest.raises(AnalyzeError, match="U2/c"):
        h.hand_over(run, home, **fakes.seams())
    assert fakes.requests == []


def test_the_entries_go_through_the_real_batch_code_and_the_batch_stays_a_draft(home, monkeypatch):
    # Only GitHub's reads are stand-ins here: agents/batch.py's own create and set_questions check the entries.
    from agents import batch as batches, question_bank
    fakes = Fakes()
    monkeypatch.setattr(batches, "_bank", lambda name: fakes.bank)
    monkeypatch.setattr(batches, "_read_request", lambda bank, number: {"title": "the request", "sub_requests": []})
    monkeypatch.setattr(question_bank, "question_file_exists", lambda path, bank_root=None, layout="native": True)
    run = make_run(home, gaps=GAPS, decisions=[decision("F1", "*"), {"finding": "M1", "path": "", "choice": "batch"}])
    seams = {k: v for k, v in fakes.seams().items() if k not in ("create_batch", "set_questions")}
    done = h.hand_over(run, home, **seams)
    stored = batches.store().load(done["batch"])
    assert stored.state == batches.DRAFT and stored.issue == 42 and stored.bank_name == "Algebra bank"
    assert [(q.mode, q.path, q.issue) for q in stored.questions] == [("EDIT", "U1/a/a.xml", 0), ("EDIT", "U2/c/c.xml", 0),
                                                                     ("NEW", "", 0)]
    assert "PRT2 gives 0" in stored.questions[1].body


def test_a_long_list_is_shown_whole_and_filed_cut_with_every_question_in_the_batch(home):
    paths = [f"U1/q{n:03d}" for n in range(150)]
    long = [{"id": "F1", "kind": "the model answer doesn't get full marks", "track": "check", "real": True,
             "paths": paths, "details": {p: f"{p}: " + "a long reason " * 30 for p in paths}}]
    run = make_run(home, paths=paths, findings=long, decisions=[{"finding": "F1", "kind": long[0]["kind"],
                                                                 "path": "*", "choice": "batch", "note": ""}])
    preview = h.batch_preview(run, home)
    assert "150. Change `U1/q149`" in preview and len(preview) > h.REQUEST_MOST
    fakes = Fakes(files=[f"{p}.xml" for p in paths])
    h.hand_over(run, home, **fakes.seams())
    [(title, body)] = fakes.requests
    assert len(body) <= h.REQUEST_MOST + 200 and "150 questions in all" in body
    assert len(fakes.lists[0][1]) == 150


def test_bank_file_prefers_main_s_own_list():
    assert h.bank_file("U1/q", "native", ["U1/q/q.xml"]) == "U1/q/q.xml"
    assert h.bank_file("U1/q", "native", ["U1/q.xml"]) == "U1/q.xml"
    assert h.bank_file("U1/q", "gitsync", ["U1/q/q.xml"]) == ""
    assert h.bank_file("U1/q", "native", []) == ""
