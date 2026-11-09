"""tools/failure_kinds.py (2026-11-05): an Author bench run's failures, by step and by kind."""

import json

import tools.failure_kinds as kinds


def test_each_failure_seen_in_the_runs_gets_its_kind():
    """Texts as the V5 runs of 2026-11-04 wrote them, one per kind the keyword sort missed or must keep."""
    seen = {
        "[maxima grading ans1] The named mistake on prt_ans1 doesn't end on its own node: Test case 2, PRT 'prt_ans1'":
            "grading: a named mistake doesn't end on its own node",
        "[maxima grading ans3] Test case 1, PRT 'prt_ans3': got score 0 (expected 1), penalty 0 (expected 0)":
            "grading: the right answer scored 0",
        "[maxima grading ans3] Test case 4, PRT 'prt_ans3': got score None (expected 1), penalty None":
            "grading: the right answer scored 0",
        "[maxima core] The named mistake m2_1 is first(mcq_correct(ta2)) itself on every variant":
            "mistake: equals the answer or another mistake",
        # The keyword sort called these a draw ("drawn") and grading ("prt_ans2" matched PRT).
        "[maxima core] The text author's reading, on the drawn values: variants 1 and 2 both give a dot product of 0":
            "draw: a degenerate or wrong draw, by the text author's reading",
        "[writer text] The text author's reading: all variants, part (c) states the critical value in words":
            "text: the wording, by the text author's reading",
        "[core] The writer reply didn't read 3 times running: The question text has `[[input:ans2]]` 2 times":
            "text: answer boxes, tags and [[if]]",
        # The variants designer's lines, checked by code (2026-11-06): its "zero" is not a degenerate draw's.
        "[maxima core] Line 1 of THE VARIANTS (x has no zero entry) fails on 7 of 50 draws, e.g. [x1, x2] = [0,0].":
            "draw: a variants designer's line fails on some draws (code's check)",
        # And these "other".
        "[maxima core] `ceil(` in QUESTIONVARIABLES: neither Maxima nor STACK has a function ceil":
            "Maxima: a function unknown, forbidden or given wrong arguments",
        "[maxima core] `rand(` in QUESTIONVARIABLES: STACK's rand(ex) takes 1 argument; this call passes 2.":
            "Maxima: a function unknown, forbidden or given wrong arguments",
        "[writer solution] Variant 1, worked solution: a sign written twice: `y - -4 = -1`":
            "display: a sign twice, a delimiter, a value not printed",
        "[maxima core] Of 5 variants only 3 differ (alike: variants 1 and 4): the draws give too few":
            "draw: too few different variants",
        "[maxima core] Render failed: Error rendering input: The teacher did not indicate at least one correct answer.":
            "choice: no option marked right",
        "[maxima core] Render failed: inpart: invalid index 4 of list or matrix.":
            "Maxima: runtime error",
        "[core] The maxima reply didn't read 3 times running: Not Maxima yet: ADD, line 1: `(none)` reads as prose":
            "Maxima: syntax (not Maxima, prose, brackets)",
        "[core] The maxima reply didn't read 3 times running: The mistake `m2_1` isn't defined in QUESTIONVARIABLES.":
            "Maxima: a variable used but never defined",
        "[maxima core] A student solved 3 variant(s), seeing only the question text, and disagrees: - ans2":
            "solver: the blind student disagrees",
        "[core] The writer reply didn't read 3 times running: There is no QUESTIONTEXT section":
            "reply unreadable (format)",
        # Review of 2026-11-05: these format errors counted as grading ("tans", "| score |", "answer test").
        "[maxima additions] The maxima reply didn't read 3 times running: ADD may only add: A, AB, tans, x is "
        "already defined. Give the new variable another name.": "reply unreadable (format)",
        "[core] The maxima reply didn't read 3 times running: A MISTAKES line has the form "
        "`m1_1 | ans1 | score | what the student did`, not `m1_1: 0`.": "reply unreadable (format)",
        "[maxima grading ans1] The maxima reply didn't read twice running: CHECK names one STACK answer test "
        "(AlgEquiv, NumRelative, FacForm, ...) or `flag`, not `Int,`.": "reply unreadable (format)",
        # TANS in capitals is still STACK's field.
        "[maxima grading ans1] The node's TANS is not the model answer": "grading: other (PRT, qtest, answer test)",
        "something nobody has written yet": kinds.OTHER,
    }
    for text, kind in seen.items():
        assert kinds.kind_of(text) == kind, text


def test_the_step_drops_the_answer_box():
    assert kinds.step_of("[maxima grading ans3] Test case 1") == "maxima grading"
    assert kinds.step_of("[writer text] The text author's reading") == "writer text"
    assert kinds.step_of("[core] The writer reply didn't read") == "core"
    assert kinds.step_of("Your response could not be parsed") == "-", "ours names no step"


def _run(tmp_path, name, results):
    folder = tmp_path / name
    folder.mkdir()
    (folder / "results.json").write_text(json.dumps({"label": f"small_steps-{name}", "results": results}),
                                         encoding="utf-8")
    return str(folder)


_RESULTS = [
    {"case": "B1", "run": 1, "succeeded": False, "failures": [
        {"round": 1, "text": "[maxima core] Render failed: gcd: improper argument: 0"},
        {"round": 2, "text": "[maxima core] `ceil(` in QUESTIONVARIABLES: neither Maxima nor STACK has a function ceil"}]},
    {"case": "B2", "run": 1, "succeeded": True, "failures": [
        {"round": 1, "text": "[writer solution] Variant 1, worked solution: a sign written twice: `+ -3`"}]},
    {"case": "B3", "run": 1, "succeeded": True, "failures": []},
]


def test_a_run_is_counted_by_kind_by_step_and_by_where_its_failed_builds_stopped():
    summary = kinds.sort_run(_RESULTS)
    assert summary["builds"] == 3 and summary["passed"] == 2 and summary["failures"] == 3
    assert summary["by_kind"]["Maxima: runtime error"] == 1
    assert summary["by_step"] == {"maxima core": 2, "writer solution": 1}
    # B1 failed, its last round on an unknown function: the kind that stopped it.
    assert summary["failed_by_last_kind"] == {"Maxima: a function unknown, forbidden or given wrong arguments": 1}
    assert summary["failed_by_last_step"] == {"maxima core": 1}


def test_runs_are_put_side_by_side_and_kinds_json_is_written(tmp_path, capsys):
    first = _run(tmp_path, "before", _RESULTS)
    second = _run(tmp_path, "after", _RESULTS[1:])
    (tmp_path / "unfinished").mkdir()
    kinds.main([first, second, str(tmp_path / "unfinished"), "--write"])
    out = capsys.readouterr()
    assert "| Failures by kind | before | after |" in out.out, "the label without small_steps-"
    assert "| Maxima: runtime error | 1 (33%) | 0 |" in out.out
    assert "| passed | 2 (67%) | 2 (100%) |" in out.out
    assert "no results.json" in out.err, "a run that died before its end is skipped, said"
    written = json.loads((tmp_path / "before" / "kinds.json").read_text(encoding="utf-8"))
    assert written["label"] == "before" and written["failures"] == 3 and len(written["each"]) == 3
