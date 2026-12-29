"""
The plan library (agents/plan_library.py): plans read by code from STACK's library (HELM left out, issue
#52) and from the banks, the plan reader's words checked, the library saved and read back. A fake
library and a fake bank in tmp_path; no model, no engine.
"""

import os
from dataclasses import replace

import pytest

from agents.examples_catalog import LIBRARY_FOLDER
from agents.plan_form import from_rows
from agents.plan_library import (PlanEntry, agreed_plan, apply_words, bank_entries, carry_words, copied_run, library_entries,
                                 load_library, save_library, write_words)
from agents.question_metadata import MetadataEntry, append_entry, new_metadata_file
from agents.small_steps_format import ReplyError
from tests.test_plan_reader import QUESTION


def _library(tmp_path) -> str:
    root = tmp_path / LIBRARY_FOLDER
    for relative in ("Topics/Calculus/tangent.xml", "HELM/Course_quiz_11/top/q.xml"):
        os.makedirs(root / os.path.dirname(relative), exist_ok=True)
        (root / relative).write_text(QUESTION, encoding="utf-8")
    return str(tmp_path)


def test_the_library_s_plans_leave_helm_out_and_keep_source_and_licence(tmp_path):
    entries, unreadable = library_entries(_library(tmp_path))
    assert unreadable == []
    assert [e.id for e in entries] == ["library:Topics/Calculus/tangent"], "HELM is CC BY-NC: left out"
    entry = entries[0]
    assert entry.licence == "CC BY-SA 4.0" and entry.source == "Topics/Calculus/tangent.xml"
    form = entry.form()
    assert [p.box for p in form.parts] == ["algebraic", "numerical"]
    assert not any(p.ask for p in form.parts), "no text of a library question is copied"
    assert entry.fingerprint and entry.question, "search features and the question for the plan reader"


def _bank(tmp_path, plan: str = "") -> dict:
    folder = tmp_path / "bank" / "questions" / "calculus" / "tangent"
    os.makedirs(folder)
    (folder / "tangent.xml").write_text(QUESTION, encoding="utf-8")
    if plan:
        log = append_entry(new_metadata_file("calculus/tangent"), MetadataEntry(
            sequence=1, agent="planner", body=plan, fetched_files=[], already_available=[], recommended_files=[],
            key_facts=[], answertests={}, round_label="plan locked"))
        (folder / "tangent_logs.md").write_text(log, encoding="utf-8")
    return {"name": "Test bank", "path": str(tmp_path / "bank")}


def test_a_bank_question_comes_with_the_plan_its_teacher_agreed(tmp_path):
    entries, unreadable = bank_entries([_bank(tmp_path, plan="GOAL (non-negotiable): the tangent's slope")])
    assert unreadable == []
    entry = entries[0]
    assert entry.id == "bank:Test bank/calculus/tangent" and entry.kind == "bank"
    assert "the tangent's slope" in entry.plan
    assert "slope" in entry.form().parts[0].ask, "our own words may be copied"


def test_a_gitsync_bank_has_no_plans_to_read(tmp_path):
    bank = _bank(tmp_path)
    bank["layout"] = "gitsync"
    assert bank_entries([bank]) == ([], [])


def test_agreed_plan_reads_an_older_log_s_fenced_planner_entry():
    log = append_entry(new_metadata_file("x"), MetadataEntry(
        sequence=1, agent="planner", body="GOAL (non-negotiable): old style", fetched_files=[], already_available=[],
        recommended_files=[], key_facts=[], answertests={}))
    assert "old style" in agreed_plan(log)


def _entry(tmp_path) -> PlanEntry:
    return library_entries(_library(tmp_path))[0][0]


WORDS = ("GOAL | The slope of a tangent to a parabola\nASKS | calculate\nCOURSE | derivatives of polynomials\n"
         "CASES | (none)\nKEYWORDS | tangent slope derivative\nPART 1 ASK | the slope\nPART 2 ASK | the intercept\n"
         "PART 1 MISTAKE | a*x0 | 0.5 | the exponent comes down as a factor")


def test_the_plan_reader_s_words_go_in_and_the_entry_says_so(tmp_path):
    entry = apply_words(_entry(tmp_path), WORDS)
    form = entry.form()
    assert entry.words and form.get("GOAL").startswith("The slope")
    assert form.parts[0].mistakes[0].hint == "the exponent comes down as a factor"
    assert form.parts[1].accept == "rounded to 3 significant figures", "code's fields stay"


def test_the_plan_reader_may_not_change_code_s_fields_or_copy_the_question(tmp_path):
    entry = _entry(tmp_path)
    with pytest.raises(ReplyError, match="not yours"):
        apply_words(entry, "PART 1 BOX | matrix")
    with pytest.raises(ReplyError, match="expression is code's"):
        apply_words(entry, "PART 1 MISTAKE | x0 | 0.5 | other")
    with pytest.raises(ReplyError, match="no part 3"):
        apply_words(entry, "PART 3 ASK | extra")
    with pytest.raises(ReplyError, match="copies the question's words"):
        apply_words(entry, "GOAL | Let f(x): the slope at x, the tangent's intercept")
    with pytest.raises(ReplyError, match="what counts as right is code's"):
        apply_words(entry, "PART 1 ACCEPT | factored form")


def test_a_mistake_s_expression_is_code_s_so_only_its_hint_is_checked_for_copying(tmp_path):
    # Since a flag's definition is written into the expression (2026-11-28), it is the question's own Maxima:
    # both models' replies were refused for it, though neither had written it.
    entry = _entry(tmp_path)
    long = "flag = 1, where flag: if member(ans1, all of the summaries of these yields) then 1 else 0"
    entry = replace(entry, rows=entry.rows.replace("a*x0", long),
                    question=entry.question + f"\nflag: if member(ans1, all of the summaries of these yields) then 1 else 0;")
    assert apply_words(entry, f"PART 1 MISTAKE | {long} | 0.5 | gave another summary statistic").words
    with pytest.raises(ReplyError, match="copies the question's words"):
        apply_words(entry, f"PART 1 MISTAKE | {long} | 0.5 | if member ans1 all of the summaries of these yields")


def test_an_open_bank_question_s_words_are_never_copied_either(tmp_path):
    # The open bank's own questions (kind "open", tools/build_open_bank.py) are not the person's: as STACK's.
    entry = replace(_entry(tmp_path), id="open:Contributed/tangent", kind="open")
    with pytest.raises(ReplyError, match="copies the question's words"):
        apply_words(entry, "GOAL | Let f(x): the slope at x, the tangent's intercept")
    assert apply_words(replace(entry, kind="bank"), "GOAL | Let f(x): the slope at x, the tangent's intercept").words, \
        "the person's own question may be quoted"


def test_copied_run_finds_eight_shared_words_and_ignores_fewer():
    source = "Find the equation of the tangent line to the curve at the given point."
    assert copied_run("We ask: find the equation of the tangent line to the curve, then", source)
    assert not copied_run("The tangent line of a curve", source)


def test_write_words_retries_free_and_keeps_code_s_entry_when_it_never_reads(tmp_path):
    entry = _entry(tmp_path)
    replies = iter(["PART 1 BOX | matrix", WORDS])
    asked = []

    def ask(message):
        asked.append(message)
        return next(replies)

    assert write_words(entry, ask).words and "DIDN'T READ" in asked[1]
    assert not write_words(entry, lambda message: "nonsense").words


def test_the_library_saves_and_reads_back(tmp_path):
    entry = _entry(tmp_path)
    path = str(tmp_path / "plans.json")
    save_library([entry], path)
    assert load_library(path)[entry.id].rows == entry.rows
    assert load_library(str(tmp_path / "none.json")) == {}


def test_words_written_before_the_parts_were_grouped_are_carried_onto_today_s_reading():
    # Read one part per box when the words were written; today the text's labels make parts 2 and 3 one part.
    old = ("GOAL | Solve a system\nPART 1 ASK | the value of k\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\n"
           "PART 2 ASK | x at k1\nPART 2 BOX | algebraic\nPART 2 ACCEPT | any equivalent form\n"
           "PART 2 MISTAKE | -a | 0 | the sign\nPART 3 ASK | y at k1\nPART 3 BOX | algebraic\nPART 3 ACCEPT | any equivalent form")
    today = ("PART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\nPART 2 BOX ans2x | algebraic\n"
             "PART 2 ACCEPT ans2x | any equivalent form\nPART 2 MISTAKE ans2x | -a | 0\nPART 2 BOX ans2y | algebraic\n"
             "PART 2 ACCEPT ans2y | any equivalent form")
    form = from_rows(carry_words(today, old))
    assert form.get("GOAL") == "Solve a system" and form.part(1).ask == "the value of k"
    assert form.part(2).ask == "x at k1; y at k1" and form.part(2).named("ans2x").mistakes[0].hint == "the sign"
    # The boxes differ in number: the question changed, its parts' words aren't carried.
    form = from_rows(carry_words(today.replace("\nPART 2 BOX ans2y | algebraic\nPART 2 ACCEPT ans2y | any equivalent form", ""), old))
    assert form.get("GOAL") == "Solve a system" and not form.part(1).ask


def test_a_long_question_is_fitted_section_by_section_so_its_marking_trees_are_shown():
    """Until 2026-11-28 the plan reader saw a question cut at 12,000 characters: a long worked solution or graph
    code before them, 122 of the community banks' 1,551 questions lost their marking trees."""
    from agents.plan_library import QUESTION_LIMIT, fit_question
    text = ("QUESTIONTEXT: " + "a" * 9000 + "\nGENERALFEEDBACK: " + "b" * 9000
            + "\nPRT prt1\nNODE 1\nSANS ans1\nTANS ta1\nNODE 2\nSANS ans1\nTANS 2*ta1")
    fitted = fit_question(text)
    assert len(fitted) <= QUESTION_LIMIT
    assert "PRT prt1\nNODE 1\nSANS ans1\nTANS ta1\nNODE 2\nSANS ans1\nTANS 2*ta1" in fitted
    assert fitted.startswith("QUESTIONTEXT: aaa") and "GENERALFEEDBACK: bbb" in fitted
    assert fitted.count("characters left out") == 2, "the two long sections shortened, the tree kept whole"
    assert fit_question("QUESTIONTEXT: short") == "QUESTIONTEXT: short"


def test_a_golden_question_of_ones_own_bank_is_read_as_golden(tmp_path):
    """Issue #73: the mark was read in the open bank only."""
    from agents.golden import golden_file
    bank = _bank(tmp_path)
    ((entry,), _) = bank_entries([bank])
    assert not entry.golden
    folder = os.path.join(bank["path"], "questions", *entry.source.split("/")[1:])
    with open(golden_file(folder), "w", encoding="utf-8") as f:
        f.write("One idea, follow-through.\n")
    ((entry,), _) = bank_entries([bank])
    assert entry.golden and entry.golden_why == "One idea, follow-through."
