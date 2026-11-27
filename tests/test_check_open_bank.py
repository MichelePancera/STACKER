"""
tools/check_open_bank.py, the open bank's quality pass, first part (issue #74): which question folders it checks, the
level each gets, and the report worst first. No engine: the check itself is agents/authoring_loop.py's, tested there.
"""

import json
import os
from types import SimpleNamespace

import tools.check_open_bank as checker


def _question(root, relative, plan=""):
    folder = root / "questions" / relative
    folder.mkdir(parents=True)
    leaf = relative.rsplit("/", 1)[-1]
    (folder / f"{leaf}.xml").write_text("<quiz/>", encoding="utf-8")
    if plan:
        (folder / f"{leaf}_description.md").write_text(plan, encoding="utf-8")


def test_it_finds_every_question_folder_in_order(tmp_path):
    _question(tmp_path, "Topics/B/two")
    _question(tmp_path, "Topics/A/one")
    (tmp_path / "questions" / "Topics" / "A" / "notes").mkdir()
    assert [q[0] for q in checker.question_folders(str(tmp_path))] == ["Topics/A/one", "Topics/B/two"]


def test_each_question_gets_the_level_of_what_went_wrong(tmp_path, monkeypatch):
    _question(tmp_path, "T/q", plan="ANSWER TESTS: right answer 9+rand(6)")
    xml, plan = str(tmp_path / "questions/T/q/q.xml"), str(tmp_path / "questions/T/q/q_description.md")

    def engine(passed=True, problems=(), warnings=(), error=""):
        check = SimpleNamespace(passed=passed, messages=["render failed"], connection_error=error)
        return lambda *a, **k: SimpleNamespace(check_result=check, warnings=list(warnings),
                                               observation=SimpleNamespace(problems=list(problems)))

    for made, level in ((engine(passed=False), 3), (engine(problems=["ans1 not full marks"]), 2),
                        (engine(warnings=["a coefficient 1 printed"]), 1), (engine(), 0), (engine(error="down"), -1)):
        monkeypatch.setattr("agents.authoring_loop.check_with_engine", made)
        record = checker.check_one("T/q", xml, plan, client=None)
        assert record["level"] == level and record["odd_plan"] is True


def test_the_report_counts_and_lists_the_worst_first(tmp_path, monkeypatch):
    results = tmp_path / "results.jsonl"
    rows = [{"path": "a", "level": 1, "failed": [], "warnings": ["clumsy"]},
            {"path": "b", "level": 3, "failed": ["does not render"], "warnings": []},
            {"path": "c", "level": 0, "failed": [], "warnings": []},
            {"path": "d", "level": 2, "failed": ["ans1 accepts a letter in its cells and marks it"], "warnings": []},
            {"path": "e", "level": 2, "failed": ["ans: its model answer times w gets full marks on prt1: `checkvars:1`"],
             "warnings": []}]
    results.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(checker, "RESULTS", str(results))
    monkeypatch.setattr(checker, "REPORT", str(tmp_path / "report.md"))
    text = checker.report()
    assert "- fails STACK's checks: 1" in text and "- clean: 1" in text
    assert text.index("`b`: does not render") < text.index("`e`:") < text.index("`d`:") < text.index("`a`: clumsy")
    assert "- grading problems: 1" in text and "- our house rules only" in text, "a house rule alone is kept apart"
    # A stray letter given full marks stays a grading problem: two such were trees that never compared the value.


def test_a_bank_in_gitsync_shape_lists_its_stack_questions_with_their_plan_beside(tmp_path):
    # The community's banks (2026-11-27): one file a question under top/, the plan in the parallel stacker/ tree;
    # a category marker and another question type are not checked.
    folder = tmp_path / "top" / "Stats" / "Week-1"
    folder.mkdir(parents=True)
    (folder / "gitsync_category.xml").write_text('<quiz><question type="category"></question></quiz>', encoding="utf-8")
    (folder / "Mean.xml").write_text('<quiz><question type="stack"></question></quiz>', encoding="utf-8")
    (folder / "Pick.xml").write_text('<quiz><question type="multichoice"></question></quiz>', encoding="utf-8")
    found = checker.question_folders(str(tmp_path))
    assert [(r, os.path.relpath(p, tmp_path).replace(os.sep, "/")) for r, _, p in found] == [
        ("Stats/Week-1/Mean", "stacker/Stats/Week-1/Mean/Mean_description.md")]


def test_a_root_not_listed_first_is_named_as_the_cause(tmp_path, monkeypatch):
    # Moodle starts a tree at its root, the STACK-API at the first node listed (agents/prt_root.py): the engine's
    # "model answers get 0" is the API's reading of a tree Moodle reads otherwise, so the cause comes first.
    from tests.test_prt_root import PRT
    _question(tmp_path, "T/q")
    xml = tmp_path / "questions/T/q/q.xml"
    xml.write_text(f"<quiz>{PRT}</quiz>", encoding="utf-8")
    check = SimpleNamespace(passed=True, messages=[], connection_error="")
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", lambda *a, **k: SimpleNamespace(
        check_result=check, warnings=[], observation=SimpleNamespace(problems=["The model answers don't get full marks"])))
    record = checker.check_one("T/q", str(xml), "", client=None)
    assert record["level"] == 2 and record["failed"][0].startswith("prt1: its root is node 1, but node 0 is listed first")


def test_a_seed_header_that_says_nothing_is_followed_by_the_first_failing_tree():
    # Nine questions of a bank were reported as "Seed 361267886: 1 test case(s) failed — " and nothing else (2026-11-27).
    record = {"failed": ["Seed 3: 1 test case(s) failed — ",
                         "  Test case 1, input 'ans1': entered '2680' (status: Score)",
                         "  Test case 1, PRT 'prt3': got score 0 (expected 1)"], "warnings": []}
    assert checker.first_finding(record) == "Seed 3: 1 test case(s) failed — Test case 1, PRT 'prt3': got score 0 (expected 1)"
    said = {"failed": ["Seed 3: 1 test case(s) failed — Default test using model answers does not return 1."], "warnings": []}
    assert checker.first_finding(said) == said["failed"][0]
    assert checker.first_finding({"failed": [], "warnings": ["a warning"]}) == "a warning"
