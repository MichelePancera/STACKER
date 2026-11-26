"""
tools/check_open_bank.py, the open bank's quality pass, first part (issue #74): which question folders it checks, the
level each gets, and the report worst first. No engine: the check itself is agents/authoring_loop.py's, tested there.
"""

import json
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
            {"path": "d", "level": 2, "failed": ["a letter it never uses gets full marks: `checkvars:1`"], "warnings": []}]
    results.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(checker, "RESULTS", str(results))
    monkeypatch.setattr(checker, "REPORT", str(tmp_path / "report.md"))
    text = checker.report()
    assert "- fails STACK's checks: 1" in text and "- clean: 1" in text
    assert text.index("`b`: does not render") < text.index("`d`:") < text.index("`a`: clumsy")
    assert "- grading problems: 0" in text and "- our house rules only" in text, "a house rule alone is kept apart"
