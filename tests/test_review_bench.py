"""
tools/review_bench.py, the Planner's review turn on drafts with known
defects (2026-10-20, evening). No call is made here: the cases file is well
formed, and the "before" summary really is the one before that evening.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import review_bench as bench  # noqa: E402


def test_every_case_says_what_a_good_review_finds_or_that_it_is_clean():
    with open(bench.CASES_PATH, encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        assert case["path"] and case["commit"]
        assert bool(case.get("clean")) != bool(case.get("must_find")), case["id"]


def test_the_before_summary_has_neither_the_tests_line_nor_the_students_view():
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    from agents.retrieved_authoring import BuildResult, summarize_build_result
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: (n+1)^2;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta1\nSYNTAXHINT: (n+1)^2\n\n"
        "PRT prt_ans1:\nNODE 0:\nTEST: FacForm\nSANS: ans1\nTANS: ta1\nTESTOPTIONS: n\nTRUESCORE: 1\nFALSESCORE: 0\n"
    )
    now = summarize_build_result(BuildResult(succeeded=True, final_xml=assemble_xml(fields, "q"), stopped_reason="passed"))
    before = bench._without_new_facts(now)
    assert "prt_ans1 tests: node 0: FacForm" in now and "What the student sees" in now
    assert "tests: node 0" not in before and "What the student sees" not in before
    assert "prt_ans1: node 0 true" in before  # the score routes stay
    assert "Draft XML:" in before


def test_the_before_summary_can_leave_out_the_read_back_alone():
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    from agents.retrieved_authoring import BuildResult, summarize_build_result
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: 2*x;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "PRT prt_ans1:\nNODE 0:\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\n"
    )
    now = summarize_build_result(BuildResult(succeeded=True, final_xml=assemble_xml(fields, "q"), stopped_reason="passed"),
                                 plan="ANSWER TESTS (negotiable): Diff")
    before = bench._without_read_back(now)
    assert "read back as a plan" in now and "Named by the plan, used by no node: Diff." in now
    assert "read back as a plan" not in before and "- part 1:" not in before and "Named by the plan" not in before
    assert "The plan names these answer tests: Diff." in before and "Draft XML:" in before


def test_the_students_findings_are_read_as_the_three_values_run_students_returns(monkeypatch):
    """students_on_case read two values, run_students returns three (findings, responses, silent): it crashed."""
    from agents.students import StudentFinding
    finding = StudentFinding(number="F1", student="student", what_happened="saw", why_wrong="says")
    monkeypatch.setattr(bench, "case_xml", lambda case, bank_root: "<quiz/>")
    monkeypatch.setattr(bench, "build_backend", lambda **kwargs: None)
    monkeypatch.setattr(bench, "run_students", lambda xml, client, backends: ([finding], [], ["silent line"]))
    result = bench.students_on_case({"id": "C0", "path": "x/y", "commit": "abc"}, "")
    assert [f["number"] for f in result["findings"]] == ["F1"] and result["cost_usd"] == 0
