"""
agents/planned_authoring.py — the sitting loop and the checks that guard it.

Control flow, not content: whether the Concierge is genuinely returned to
after a question, whether a bad decision is caught before it reaches git,
and whether every billed call is accounted for. All driven with fakes — see
conftest.py on why nothing here may call a model.
"""

import contextlib
import json
import os
from dataclasses import dataclass, field

import pytest

from agents.agent_settings import live_settings
from agents.concierge import ParsedConciergeDecision, ParsedIssueAction, ParsedIssueEdit
from agents.concierge_session import ConciergeSessionResult
from agents.planned_authoring import (
    PlannedPipelineResult, SessionLoopResult, _apply_agent_settings_change, _confirm_before_build_round,
    _execute_issue_action, _execute_issue_edit, _nest_new_question_path, _parse_issue_number,
    _run_one_question_session, _validate_save_path, describe_session_outcome, run_planned_pipeline,
)
from agents.planner import ParsedPlannerDecision
from agents.question_banks import BankInfo
from agents.retrieved_authoring import BuildResult
from agents.session import current_session
from tests.conftest import FakeResponse


@contextlib.contextmanager
def _path_as_given(relative_path, bank_root=None, layout="native"):
    """Stand-in for question_bank.reserved_new_question_path (real git, tested in
    tests/test_parallel_runs.py): no draft in progress holds the path."""
    yield relative_path


def _fake_bank(path, layout="native"):
    """A BankInfo standing in for a real question_banks.json entry — see resolve_bank()'s docstring."""
    return BankInfo(name="fake bank", path=path, layout=layout)


# --- save-path validation --------------------------------------------------
#
# This exists because a bad path got through once, live, and created real
# junk in the bank (see PROJECT_LOG.md, "First full new-question live run").
# Concierge validates its own path in conversation; this checks it anyway.

@pytest.mark.parametrize("path,why", [
    ("algebra/roots", "no .xml extension"),
    ("algebra/roots.txt", "wrong extension"),
    ("algebra/../etc/passwd.xml", "traversal in a folder name"),
    ("algebra/my question.xml", "space in the filename"),
    ("bad: folder/roots.xml", "a colon in the folder name"),   # spaces are fine since 2026-12-04 (Michele)
    (
        "questions/linear-algebra/roots.xml",
        "redundant leading 'questions/' — live crash, 2026-07-22 (see PROJECT_LOG.md): "
        "every path is already relative to questions/, so this nests one folder too deep "
        "and crashes commit_progress's own open() with a raw FileNotFoundError",
    ),
])
def test_bad_save_paths_are_refused_with_a_reason(path, why):
    error = _validate_save_path(path)
    assert error is not None, f"should have been refused: {why}"
    assert error.strip()  # the reason is shown to a human, so it must say something


@pytest.mark.parametrize("path", [
    "algebra/roots_of_quadratic.xml",
    "linear-algebra/intersection_of_planes_in_r3.xml",
    "calculus/chain_rule/chain_rule.xml",
])
def test_good_save_paths_are_accepted(path):
    assert _validate_save_path(path) is None


def test_a_new_question_is_nested_into_its_own_folder():
    assert (
        _nest_new_question_path("linear-algebra/intersection_of_planes.xml")
        == "linear-algebra/intersection_of_planes/intersection_of_planes.xml"
    )


def test_nesting_an_already_nested_path_is_a_no_op():
    """
    Idempotent by design: Concierge's prompt now describes the nested form,
    so this gets handed both forms and must not double-nest the one that's
    already right.
    """
    already = "linear-algebra/intersection_of_planes/intersection_of_planes.xml"
    assert _nest_new_question_path(already) == already


# --- what the Concierge is told when a question's session ends -------------

def outcome(reason, path="algebra/roots/roots.xml"):
    return describe_session_outcome(PlannedPipelineResult(
        succeeded=True, final_xml=None, final_plan=None,
        stopped_reason=reason, rounds_used=1, relative_path=path,
    ))


@pytest.mark.parametrize("reason", [
    "approved", "stopped_after_stub_creation", "abandoned_during_planning",
    "abandoned_after_review", "paused", "invalid_save_path", "save_path_collision",
    "edit_target_missing", "bank_not_found",
])
def test_every_way_a_session_can_end_has_something_to_tell_the_concierge(reason):
    """
    The Concierge never sees the Planner/Author/Reviewer conversations, so
    this sentence is all it knows about what just happened. A missing case
    means it picks the conversation back up guessing.
    """
    text = outcome(reason)
    assert "algebra/roots/roots.xml" in text
    assert len(text) > 40  # a real sentence, not a bare label


def test_an_unknown_future_outcome_degrades_instead_of_crashing():
    text = outcome("some_reason_invented_later")
    assert "some_reason_invented_later" in text


def test_the_edit_target_missing_message_steers_away_from_the_broken_option():
    """
    This is the recovery for a confirmed live crash: Concierge offered "a
    fresh edit" of a question that only existed on an unmerged branch, and
    the run died. Telling it what happened isn't enough — it has to be told
    not to offer the same thing again.
    """
    text = outcome("edit_target_missing")
    assert "unfinished" in text.lower()
    assert "resum" in text.lower()          # resume the branch
    assert "new" in text.lower()            # or recreate as NEW


# --- resolving a session's bank (2026-07-19) --------------------------------

def test_an_unknown_bank_name_stops_the_session_before_touching_git():
    """
    Regression-shaped test for the exact 'verify before acting on an
    agent's own structured decision' rule this file already follows for a
    bad save path or a missing edit target: a hallucinated or malformed
    BANK value must stop the session cleanly (bank_not_found), not reach
    any real git call. No backends are faked here on purpose — reaching
    one at all would itself be the bug, since resolve_bank() must
    fail before anything else in _run_one_question_session() runs.
    """
    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Nonexistent Bank", relative_path="a/b.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())
    assert result.succeeded is False
    assert result.stopped_reason == "bank_not_found"
    assert result.relative_path == "a/b.xml"


def test_bank_not_found_outcome_tells_the_concierge_to_check_the_real_list():
    """
    Points at the bank list in Concierge's own instructions, not at a
    `list_banks` tool — that tool was removed on 2026-07-31 (it was 17% of
    all tool traffic to fetch a static list), so an error message telling
    the agent to call it would send it after something that no longer
    exists.
    """
    text = describe_session_outcome(PlannedPipelineResult(
        succeeded=False, final_xml=None, final_plan=None,
        stopped_reason="bank_not_found", rounds_used=0, relative_path="a/b.xml",
    ))
    assert "listed in your own instructions" in text
    assert "list_banks" not in text


def test_a_known_bank_name_resolves_and_threads_into_session_creation(monkeypatch):
    """
    Companion to the unknown-bank test above: a name that DOES match a
    configured bank must have its real local path threaded all the way
    into start_editing_session() and question_file_exists() — mocked here
    rather than a real git repo, same reason agents/planned_authoring.py's
    other ISSUE_ACTION tests are (PR creation needs real gh auth, out of
    this suite's scope — see tests/conftest.py's own module docstring).
    """
    import agents.planned_authoring as pa

    captured = {}

    def fake_start_editing_session(relative_path=None, bank_root=None, layout=None):
        captured["bank_root"] = bank_root
        return _FakeSession("question-new/algebra-roots-20260719"), ""

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(pa, "question_file_exists", lambda path, bank_root=None, layout=None: False)
    monkeypatch.setattr(pa, "start_editing_session", fake_start_editing_session)
    monkeypatch.setattr(pa, "reserved_new_question_path", _path_as_given)
    monkeypatch.setattr(pa, "commit_progress", lambda *a, **k: None)

    decision = ParsedConciergeDecision(
        mode="NEW", bank_name="My Test Bank", save_path="algebra/roots.xml", stop_after_creation=True,
    )
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert captured["bank_root"] == "/resolved/my-bank"
    assert result.succeeded is True
    assert result.stopped_reason == "stopped_after_stub_creation"


def test_a_new_question_in_a_gitsync_bank_is_never_nested_into_a_folder(monkeypatch):
    """Same rule as ISSUE_ACTION's NEW branch — a gitsync bank's questions stay flat, never a/b/b.xml."""
    import agents.planned_authoring as pa

    captured = {}

    def fake_question_file_exists(path, bank_root=None, layout=None):
        captured["path"] = path
        return False

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank", layout="gitsync"))
    monkeypatch.setattr(pa, "question_file_exists", fake_question_file_exists)
    monkeypatch.setattr(pa, "reserved_new_question_path", _path_as_given)
    monkeypatch.setattr(
        pa, "start_editing_session",
        lambda relative_path=None, bank_root=None, layout=None: (_FakeSession("question-new/q"), ""),
    )
    monkeypatch.setattr(pa, "commit_progress", lambda *a, **k: None)

    decision = ParsedConciergeDecision(
        mode="NEW", bank_name="Gitsync Bank", save_path="Modelling/q.xml", stop_after_creation=True,
    )
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert captured["path"] == "Modelling/q.xml"  # unchanged — never nested into Modelling/q/q.xml
    assert result.relative_path == "Modelling/q.xml"


# --- resuming a branch trusts the branch, not Concierge's typed path (2026-07-24) ---
#
# Regression for a real crash, live 2026-07-24: Concierge correctly found and
# resumed the right branch for U07.01, but its own RELATIVE_PATH field was a
# hallucinated shorthand ("U07.01.xml") instead of the real, full descriptive
# filename it had just read moments earlier via read_question_file() —
# read_session_files() then raised a bare RuntimeError ("not found at
# revision"), crashing the whole pipeline before Author/Reviewer/Planner ever
# ran. resume_editing_session() already reports every question file that's
# really on the branch, so that's what should be trusted.

def test_resuming_a_branch_corrects_a_mismatched_relative_path(monkeypatch):
    import agents.planned_authoring as pa

    real_path = (
        "questions-STACK TEST -- ALGEBRA LINEARE-Determine a cartesian equation "
        "of a line-20260720-0948-U07.01.xml"
    )

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(
        pa, "resume_editing_session",
        lambda branch, bank_root=None, layout=None: (_FakeSession(branch), [real_path]),
    )

    captured = {}

    def fake_read_session_files(session, relative_path, bank_root=None):
        captured["relative_path"] = relative_path
        return "<quiz/>", "", ""

    monkeypatch.setattr(pa, "read_session_files", fake_read_session_files)
    monkeypatch.setattr(pa, "run_planning_session", lambda *a, **k: (None, [], [], None))
    monkeypatch.setattr(pa, "_handle_abandon", lambda *a, **k: None)

    decision = ParsedConciergeDecision(
        mode="EDIT", bank_name="Linear Algebra STACK TEST", relative_path="U07.01.xml",
        resume_branch="question-edit/u07-01-branch",
    )
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert captured["relative_path"] == real_path, "the branch's real path should win over Concierge's typed one"
    assert result.stopped_reason == "abandoned_during_planning"  # reached Planner — no crash


def test_a_relative_path_matching_the_branch_is_left_alone(monkeypatch):
    """A correct RELATIVE_PATH shouldn't be second-guessed just because correction exists."""
    import agents.planned_authoring as pa

    real_path = "algebra/roots.xml"

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(
        pa, "resume_editing_session",
        lambda branch, bank_root=None, layout=None: (_FakeSession(branch), [real_path]),
    )

    captured = {}

    def fake_read_session_files(session, relative_path, bank_root=None):
        captured["relative_path"] = relative_path
        return "<quiz/>", "", ""

    monkeypatch.setattr(pa, "read_session_files", fake_read_session_files)
    monkeypatch.setattr(pa, "run_planning_session", lambda *a, **k: (None, [], [], None))
    monkeypatch.setattr(pa, "_handle_abandon", lambda *a, **k: None)

    decision = ParsedConciergeDecision(
        mode="EDIT", bank_name="Test bank", relative_path=real_path,
        resume_branch="question-edit/roots-branch",
    )
    _run_one_question_session(decision, object(), object(), object(), object())

    assert captured["relative_path"] == real_path


def test_resuming_a_branch_with_many_files_does_not_grab_an_unrelated_one(monkeypatch):
    """
    Regression for a real, costly mistake, live 2026-07-24, the SAME day as
    the fix above: a branch forked from main carries every question in the
    whole bank (nothing is ever deleted), so relative_paths is NOT "the one
    file this session is about" the way it was for the single-file test
    above — blindly taking relative_paths[0] picked an entirely unrelated
    question (an alphabetically-earlier one) instead of the one actually
    being resumed, and Planner spent a real, billed round (~$5, one
    outsized cache-write call) analyzing the wrong question before anyone
    noticed. The correction must only ever act on an unambiguous match.
    """
    import agents.planned_authoring as pa

    real_path = (
        "questions-STACK TEST -- ALGEBRA LINEARE-Determine a cartesian equation "
        "of a line-20260720-0948-U07.01/questions-STACK TEST -- ALGEBRA LINEARE-"
        "Determine a cartesian equation of a line-20260720-0948-U07.01.xml"
    )
    unrelated_path = (
        "questions-STACK TEST -- ALGEBRA LINEARE-Ax=0 admits non trivial "
        "solutions-20260720-0940-U3.08/questions-STACK TEST -- ALGEBRA LINEARE-"
        "Ax=0 admits non trivial solutions-20260720-0940-U3.08.xml"
    )
    # unrelated_path sorts first alphabetically ("Ax=0..." < "Determine...") —
    # exactly the ordering that made relative_paths[0] pick the wrong file live.
    whole_bank_listing = [unrelated_path, real_path, "questions-STACK TEST -- ALGEBRA LINEARE-Equations of line and plane-20260720-0951-U07.05.xml"]

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(
        pa, "resume_editing_session",
        lambda branch, bank_root=None, layout=None: (_FakeSession(branch), whole_bank_listing),
    )

    captured = {}

    def fake_read_session_files(session, relative_path, bank_root=None):
        captured["relative_path"] = relative_path
        return "<quiz/>", "", ""

    monkeypatch.setattr(pa, "read_session_files", fake_read_session_files)
    monkeypatch.setattr(pa, "run_planning_session", lambda *a, **k: (None, [], [], None))
    monkeypatch.setattr(pa, "_handle_abandon", lambda *a, **k: None)

    # Concierge's stale/flat guess for U07.01 (the file has since been
    # migrated into a folder), not matching anything in whole_bank_listing
    # exactly — but its stem is a unique suffix match against real_path only.
    decision = ParsedConciergeDecision(
        mode="EDIT", bank_name="Linear Algebra STACK TEST",
        relative_path="questions-STACK TEST -- ALGEBRA LINEARE-Determine a cartesian equation of a line-20260720-0948-U07.01.xml",
        resume_branch="question-edit/u07-01-branch",
    )
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert captured["relative_path"] == real_path, "must resolve to the one matching file, never an unrelated one"


def test_an_unreadable_resume_target_degrades_instead_of_crashing(monkeypatch):
    """
    Belt-and-suspenders alongside the correction above: even the branch's own
    reported path can still fail to read in some edge case (e.g. a resume
    branch with nothing committed at all) — read_session_files()'s
    RuntimeError must degrade to a result, not crash the pipeline.
    """
    import agents.planned_authoring as pa

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(
        pa, "resume_editing_session",
        lambda branch, bank_root=None, layout=None: (_FakeSession(branch), []),
    )

    def fake_read_session_files(session, relative_path, bank_root=None):
        raise RuntimeError(f"Path 'questions/{relative_path}' not found at revision '{session.branch_name}'.")

    monkeypatch.setattr(pa, "read_session_files", fake_read_session_files)

    decision = ParsedConciergeDecision(
        mode="EDIT", bank_name="Test bank", relative_path="ghost.xml",
        resume_branch="question-edit/ghost-branch",
    )
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert result.succeeded is False
    assert result.stopped_reason == "resume_target_unreadable"


# --- the final description sees every round's history, not just the last (2026-07-24) ---
#
# Regression for a real bug, live 2026-07-24: result_summary was reassigned
# fresh each round (summarize_build_result() overwrites it), so a deviation
# Reviewer explained in an EARLIER round — e.g. "this part of the plan is
# infeasible in this pipeline" — was gone by the time describe_final_question()
# ran after a LATER round's approval. Planner then wrote a final description
# claiming the plan's request had been fulfilled and "no deviations", directly
# contradicting its own explanation from two rounds earlier.

def test_describe_final_question_sees_every_rounds_summary_not_just_the_last(monkeypatch):
    import agents.planned_authoring as pa

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(pa, "question_file_exists", lambda path, bank_root=None, layout=None: True)
    monkeypatch.setattr(
        pa, "start_editing_session",
        lambda relative_path, bank_root=None, layout=None: (_FakeSession("question-edit/algebra-roots"), ""),
    )
    monkeypatch.setattr(pa, "read_session_files", lambda session, relative_path, bank_root=None: ("<quiz/>", "", ""))
    monkeypatch.setattr(pa, "commit_progress", lambda *a, **k: None)
    monkeypatch.setattr(pa, "push_and_open_pr", lambda *a, **k: "http://pr-url")
    monkeypatch.setattr(
        pa, "run_planning_session",
        lambda *a, **k: ("PLAN", [], [], ""),
    )

    build_results = [
        BuildResult(
            succeeded=True, final_xml="<quiz>v1</quiz>", final_fields="FIELDS v1",
            stopped_reason="passed",
        ),
        BuildResult(
            succeeded=True, final_xml="<quiz>v2</quiz>", final_fields="FIELDS v2",
            stopped_reason="passed",
        ),
    ]
    monkeypatch.setattr(pa, "build_question", lambda *a, **k: build_results.pop(0))
    monkeypatch.setattr(pa, "read_current_draft", lambda session, relative_path: ("<quiz/>", "", "", None))
    monkeypatch.setattr(pa, "read_branch_plan", lambda session, relative_path: "")  # no hand-edited plan
    monkeypatch.setattr(pa, "commit_build_result", lambda *a, **k: "")

    def fake_summarize(build_result, plan="", notes="", students=""):
        return "ROUND1-INFEASIBLE-NOTE" if build_result.final_xml == "<quiz>v1</quiz>" else "ROUND2-SUMMARY"

    monkeypatch.setattr(pa, "summarize_build_result", fake_summarize)

    review_decisions = [
        ParsedPlannerDecision(decision="REJECT", plan_changed=False, keep_draft=True, revised_plan="", feedback_to_author="fix it"),
        ParsedPlannerDecision(decision="APPROVE", plan_changed=False, keep_draft=True, revised_plan="", feedback_to_author=""),
    ]
    monkeypatch.setattr(
        pa, "run_review_conversation",
        lambda session, relative_path, backend, result_summary, **kwargs: (review_decisions.pop(0), []),
    )

    captured = {}

    def fake_describe_final_question(backend, plan_text, result_summary, bank_root=None):
        captured["result_summary"] = result_summary
        return FakeResponse(text="final description", agent_label="planner")

    monkeypatch.setattr(pa, "describe_final_question", fake_describe_final_question)

    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert result.succeeded is True
    assert "ROUND1-INFEASIBLE-NOTE" in captured["result_summary"], (
        "round 1's summary (containing the infeasibility explanation) must survive "
        "into the final description, not just round 2's"
    )
    assert "ROUND2-SUMMARY" in captured["result_summary"]


# --- qtest verdicts act on the outcome (2026-08-13, the qtest severity split) ---

_QTEST_XML = """<quiz><question type="stack">
<qtest>
  <testcase>2</testcase>
  <expected>
    <name>prt_ans1</name>
    <expectedscore>0.0000000</expectedscore>
    <expectedpenalty>0.0000000</expectedpenalty>
    <expectedanswernote>prt_ans1-2-T</expectedanswernote>
  </expected>
</qtest>
</question></quiz>"""


def _observation():
    from agents.stack_api_client import QtestObservation
    return QtestObservation(
        testcase="2", prt_name="prt_ans1", entered="ans1='x+1'",
        expected_score="0", expected_penalty="0", expected_note="prt_ans1-2-T",
        observed_score="0", observed_penalty="0.1",
        observed_note="prt_ans1-1-F | prt_ans1-2-T",
    )


def _qtest_session_harness(monkeypatch, build_results, review_decisions, committed):
    """The same fakes as the describe test above, shared by the two verdict-wiring tests."""
    import agents.planned_authoring as pa

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(pa, "question_file_exists", lambda path, bank_root=None, layout=None: True)
    monkeypatch.setattr(
        pa, "start_editing_session",
        lambda relative_path, bank_root=None, layout=None: (_FakeSession("question-edit/algebra-roots"), ""),
    )
    monkeypatch.setattr(pa, "read_session_files", lambda session, relative_path, bank_root=None: ("<quiz/>", "", ""))
    monkeypatch.setattr(
        pa, "commit_progress",
        lambda session, relative_path, xml, message, **k: committed.append((message, xml)),
    )
    monkeypatch.setattr(pa, "push_and_open_pr", lambda *a, **k: "http://pr-url")
    monkeypatch.setattr(pa, "run_planning_session", lambda *a, **k: ("PLAN", [], [], ""))
    build_calls = []

    def fake_build_question(*args, **kwargs):
        build_calls.append(kwargs)
        return build_results.pop(0)

    monkeypatch.setattr(pa, "build_question", fake_build_question)
    monkeypatch.setattr(pa, "read_current_draft", lambda session, relative_path: ("<quiz/>", "", "", None))
    # No plan edited by hand on the (fake) branch: each round follows the plan it holds.
    monkeypatch.setattr(pa, "read_branch_plan", lambda session, relative_path: "")
    monkeypatch.setattr(pa, "commit_build_result", lambda *a, **k: "")
    monkeypatch.setattr(
        pa, "run_review_conversation",
        lambda session, relative_path, backend, result_summary, **kwargs: (review_decisions.pop(0), []),
    )
    monkeypatch.setattr(
        pa, "describe_final_question",
        lambda backend, plan_text, result_summary, bank_root=None: FakeResponse(text="d", agent_label="planner"),
    )
    return build_calls


def test_an_approved_intended_verdict_rewrites_the_expectation_before_merge(monkeypatch):
    """
    The wiring, end to end: an APPROVE whose qtest verdicts say 'intended'
    must leave the pipeline with the OBSERVED outcome written into the
    test's <expected> block, committed — an approved question whose own
    qtests fail on every future run is the incoherence the split exists to
    end. Disabling the adopt block in planned_authoring fails exactly this.
    """
    committed = []
    build_results = [BuildResult(
        succeeded=True, final_xml=_QTEST_XML, final_fields="FIELDS",
        stopped_reason="passed", observations=[_observation()],
    )]
    review_decisions = [ParsedPlannerDecision(
        decision="APPROVE", plan_changed=False, keep_draft=True, revised_plan="",
        feedback_to_author="", qtest_verdicts={("2", "prt_ans1"): "intended"},
    )]
    _qtest_session_harness(monkeypatch, build_results, review_decisions, committed)

    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert result.succeeded is True
    assert "<expectedpenalty>0.1000000</expectedpenalty>" in result.final_xml
    assert "<expectedanswernote>prt_ans1-2-T</expectedanswernote>" in result.final_xml
    adopted = [xml for message, xml in committed if "adopted" in message.lower()]
    assert adopted, "the adoption must be its own commit, so the branch (and any multilingual pass reading it) sees it"
    assert "0.1000000" in adopted[0]


def test_a_new_question_in_the_small_steps_pipeline_is_built_by_its_block_every_round(monkeypatch):
    """
    Another pipeline (agents/build_blocks.py, 2026-11-02): the block is chosen once, at the first
    build round, from the pipeline in use and the draft (none yet: a new question), and kept for
    the round the review sends back. Ours, build_question, isn't called at all.
    """
    import agents.planned_authoring as pa
    monkeypatch.setenv("PIPELINE", "small_steps")
    build_results = [
        BuildResult(succeeded=True, final_xml="<quiz>v1</quiz>", final_fields="FIELDS v1", stopped_reason="passed"),
        BuildResult(succeeded=True, final_xml="<quiz>v2</quiz>", final_fields="FIELDS v2", stopped_reason="passed"),
    ]
    review_decisions = [
        ParsedPlannerDecision(decision="REJECT", plan_changed=False, keep_draft=True, revised_plan="",
                              feedback_to_author="Use b+1."),
        ParsedPlannerDecision(decision="APPROVE", plan_changed=False, keep_draft=True, revised_plan="",
                              feedback_to_author=""),
    ]
    ours = _qtest_session_harness(monkeypatch, [], review_decisions, [])
    blocks = []

    def fake_block(block, *args, **kwargs):
        blocks.append((block, kwargs["settings"]["rounds"], kwargs["instruction"]))
        return build_results.pop(0)

    monkeypatch.setattr(pa, "build_with_block", fake_block)
    # The harness's branch has no draft yet (no fields), as a new question's has at its first build.
    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert result.succeeded is True
    assert blocks == [("one_form", 5, None), ("one_form", 5, "Use b+1.")]
    assert ours == [], "ours isn't called"


def test_a_change_to_a_bank_question_goes_to_the_ai_author_in_the_small_steps_pipeline(monkeypatch):
    """Small steps builds new questions only: a draft already there (an edit) is the AI author's, as in ours."""
    import agents.planned_authoring as pa
    monkeypatch.setenv("PIPELINE", "small_steps")
    build_results = [BuildResult(succeeded=True, final_xml="<quiz>v1</quiz>", final_fields="F", stopped_reason="passed")]
    review_decisions = [ParsedPlannerDecision(decision="APPROVE", plan_changed=False, keep_draft=True,
                                              revised_plan="", feedback_to_author="")]
    ours = _qtest_session_harness(monkeypatch, build_results, review_decisions, [])
    monkeypatch.setattr(pa, "read_current_draft", lambda session, relative_path: ("<quiz/>", "", "QUESTIONTEXT:\nx", None))
    monkeypatch.setattr(pa, "build_with_block", lambda *a, **k: pytest.fail("Small steps must not build an edit"))
    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert result.succeeded is True and len(ours) == 1


@pytest.mark.parametrize("draft", ["", "QUESTIONTEXT:\nx"])
def test_finest_builds_new_questions_and_changes_and_its_exam_takes_the_students_place(monkeypatch, draft):
    import agents.planned_authoring as pa
    monkeypatch.setenv("PIPELINE", "finest")
    built = [BuildResult(succeeded=True, final_xml="<quiz>v1</quiz>", final_fields="F", stopped_reason="passed", exam=exam)
             for exam in ("ITS EXAM", "")]
    decisions = [ParsedPlannerDecision(decision=what, plan_changed=False, keep_draft=True, revised_plan="",
                                       feedback_to_author="Smaller numbers." if what == "REJECT" else "") for what in ("REJECT", "APPROVE")]
    ours, tried, blocks = _qtest_session_harness(monkeypatch, [], decisions, []), [], []
    monkeypatch.setattr(pa, "read_current_draft", lambda session, relative_path: ("<quiz/>" if draft else "", "", draft, None))
    monkeypatch.setattr(pa, "build_with_block", lambda block, *a, **k: blocks.append(block) or built.pop(0))
    monkeypatch.setattr(pa, "run_students", lambda *a, only_readers=False: tried.append(only_readers) or ([], [], []))
    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    assert _run_one_question_session(decision, object(), object(), object(), object()).succeeded
    assert blocks == ["finest", "finest"] and ours == []
    assert tried == [True, False], "the build with an exam is read by the person's own readers alone"


def test_a_rejected_bug_verdict_reaches_the_next_build_as_feedback(monkeypatch):
    """
    The other verdict's effect: a REJECT with a 'bug' verdict must hand the
    Author the engine's actual numbers for that case, appended to Planner's
    own feedback deterministically — never only as a paraphrase (same
    principle as carrying round_failures verbatim).
    """
    committed = []
    build_results = [
        BuildResult(
            succeeded=True, final_xml=_QTEST_XML, final_fields="FIELDS",
            stopped_reason="passed", observations=[_observation()],
        ),
        BuildResult(
            succeeded=True, final_xml="<quiz>v2</quiz>", final_fields="FIELDS v2",
            stopped_reason="passed",
        ),
    ]
    review_decisions = [
        ParsedPlannerDecision(
            decision="REJECT", plan_changed=False, keep_draft=True, revised_plan="",
            feedback_to_author="Fix the second node's penalty.",
            qtest_verdicts={("2", "prt_ans1"): "bug"},
        ),
        ParsedPlannerDecision(
            decision="APPROVE", plan_changed=False, keep_draft=True, revised_plan="",
            feedback_to_author="",
        ),
    ]
    build_calls = _qtest_session_harness(monkeypatch, build_results, review_decisions, committed)

    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert result.succeeded is True
    second_instruction = build_calls[1]["instruction"]
    assert "Fix the second node's penalty." in second_instruction
    assert "Confirmed grading bugs" in second_instruction
    assert "penalty 0.1" in second_instruction, "the engine's real numbers, not a paraphrase"
    assert "fix the grading" in second_instruction


def test_the_review_is_told_how_many_retries_ran_alone_in_a_row_and_a_word_from_the_person_resets_it(monkeypatch):
    """Automatic loops are capped (2026-11-01): each review hears the Planner's own retries in a row so far."""
    import agents.planned_authoring as pa

    def retry(alone):
        return ParsedPlannerDecision(decision="REJECT", plan_changed=False, keep_draft=True, revised_plan="",
                                     feedback_to_author="Again.", decided_alone=alone)

    passed = BuildResult(succeeded=True, final_xml="<quiz/>", final_fields="F", stopped_reason="passed")
    done = ParsedPlannerDecision(decision="PAUSE", plan_changed=False, keep_draft=True, revised_plan="",
                                 feedback_to_author="")
    decisions = [retry(True), retry(True), retry(False), done]
    _qtest_session_harness(monkeypatch, [passed] * 4, decisions, [])
    heard = []
    real = pa.run_review_conversation
    monkeypatch.setattr(pa, "run_review_conversation", lambda *a, **k: heard.append(k["rounds_alone"]) or real(*a, **k))

    _run_one_question_session(ParsedConciergeDecision(mode="EDIT", bank_name="Test bank",
                                                      relative_path="algebra/roots.xml"),
                              object(), object(), object(), object())
    assert heard == [0, 1, 2, 0]


# --- the pre-build-round confirmation pause (2026-07-18, redesigned 2026-07-19) ---
#
# Originally an unconditional pause every round (see PROJECT_LOG.md,
# "Fixed the 'no window to act on Planner's suggestion' finding"). Michele's
# call, 2026-07-19: that was real, needless friction for the common case
# where Planner suggested nothing at all — redesigned to fire only when
# there's an actual pending settings change to show (_apply_agent_settings_change
# reused from both agents/planning_session.py's plan-confirmation moment and
# every round's own review conversation).

def _log_records():
    """Every record logged so far this test — [] if nothing has been emit()-ed yet (the file is created lazily, on first write)."""
    log_path = current_session().log_path
    if not os.path.exists(log_path):
        return []
    with open(log_path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def test_confirm_before_build_round_does_nothing_when_nothing_changed(monkeypatch):
    """
    The common case: Planner suggested no settings change for this round.
    No print, no emit, no input() block — the round starts immediately,
    matching the conversation's own natural flow instead of interrupting it.
    """
    def _forbidden_input(prompt=""):
        raise AssertionError("input() should never be called when nothing changed")

    monkeypatch.setattr("builtins.input", _forbidden_input)
    _confirm_before_build_round(1, [])

    assert [r for r in _log_records() if r["event"] == "build_round_pause"] == []


def test_confirm_before_build_round_pauses_and_logs_when_something_changed(monkeypatch):
    """
    Regression for a real, live bug (2026-07-19, from the pause's original
    unconditional form): it used to reach the terminal via a bare print(),
    which ui/app.py has no way to show — it only renders what's been
    emit()-ed to progress_log.jsonl. A run driven through the UI hit the
    resulting input() call (bridged fine — see agents/ui_bridge.py) with
    nothing in the browser saying a reply was expected, indistinguishable
    from the pipeline having silently died right after the planner phase.
    This checks that, when there IS something to show, it still reaches the
    session's log — round number and the actual change included — so a UI
    has something to render.
    """
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    _confirm_before_build_round(3, [("author", False)])

    pause_events = [r for r in _log_records() if r["event"] == "build_round_pause"]
    assert len(pause_events) == 1
    assert pause_events[0]["round"] == 3
    assert "author=off" in pause_events[0]["message"]
    assert "settings" in pause_events[0]["message"].lower()


def test_apply_agent_settings_change_only_reports_real_diffs():
    """
    Planner repeating a suggestion that's already in effect (or the field
    coming back "(not applicable)") must not register as a change — that's
    what _confirm_before_build_round relies on to skip its pause on the
    ordinary path. Only a genuine flip is reported back.
    """
    assert _apply_agent_settings_change("(not applicable)") == []

    live_settings().set_enabled("author", False)
    assert _apply_agent_settings_change("author=off") == []  # already off — no real change
    assert _apply_agent_settings_change("author=on") == [("author", True)]


def test_apply_agent_settings_change_reports_rejection_without_raising(monkeypatch):
    """A malformed/non-togglable agent name must not crash the round — reported, not applied, not raised."""
    changed = _apply_agent_settings_change("planner=off")
    assert changed == []
    rejections = [r for r in _log_records() if r["event"] == "agent_settings_change_rejected"]
    assert len(rejections) == 1


# --- the sitting loop ------------------------------------------------------

def test_the_concierge_is_returned_to_after_each_question(monkeypatch):
    """
    Michele's ask, 2026-07-16: "I want the conversation not to be over with
    the planner." Before this, approving a question ended the program as
    surely as abandoning did.
    """
    import agents.planned_authoring as pa

    visits = []
    decisions = [
        ParsedConciergeDecision(mode="EDIT", relative_path="algebra/a.xml"),
        ParsedConciergeDecision(mode="EDIT", relative_path="algebra/b.xml"),
        None,  # user is finished
    ]

    def fake_concierge(
        backend, conversation_history=None, outcome_note=None, execute_issue_action=None, execute_issue_edit=None,
        greeting=None, posted_sources=None,
    ):
        visits.append({"history_len": len(conversation_history or []), "told": outcome_note, "greeting": greeting})
        return ConciergeSessionResult(
            decision=decisions[len(visits) - 1],
            responses=[FakeResponse(agent_label="concierge")],
            conversation_history=list(conversation_history or []) + [{"role": "user", "content": "..."}],
        )

    worked_on = []

    def fake_question_session(decision, *backends):
        worked_on.append(decision.relative_path)
        return PlannedPipelineResult(
            succeeded=True, final_xml="<quiz/>", final_plan="plan",
            stopped_reason="approved", rounds_used=1,
            all_responses=[FakeResponse(agent_label="author")],
            relative_path=decision.relative_path,
        )

    monkeypatch.setattr(pa, "run_concierge_session", fake_concierge)
    monkeypatch.setattr(pa, "_run_one_question_session", fake_question_session)

    result = run_planned_pipeline(author_backend=object(), stack_api_client=object())

    assert worked_on == ["algebra/a.xml", "algebra/b.xml"], "the loop did not run both questions"
    assert len(result.sessions) == 2
    # It's one continuous conversation, not a fresh amnesiac Concierge each time.
    assert visits[0]["history_len"] < visits[1]["history_len"] < visits[2]["history_len"]
    # It arrives knowing nothing, and is told what happened on every return.
    assert visits[0]["told"] is None
    assert "algebra/a.xml" in visits[1]["told"]
    assert "algebra/b.xml" in visits[2]["told"]
    # A merged question is a routine return (2026-10-01): the user is greeted
    # with a fixed line instead of a billed opening call, and the report
    # still reaches the Concierge (above) with their next message.
    assert visits[0]["greeting"] is None
    assert "algebra/a.xml" in visits[1]["greeting"] and "merged" in visits[1]["greeting"]


def test_every_billed_call_reaches_the_cost_accounting(monkeypatch):
    """
    Regression for a real bug found 2026-07-16: run_concierge_session
    discarded its AgentResponses, so the Concierge's calls never reached the
    cost breakdown or the usage log — 178 logged calls, zero of them
    Concierge's, despite the docstring claiming otherwise. It mattered
    little when it ran once per run; it matters now it's the hub.
    """
    import agents.planned_authoring as pa

    calls = [0]

    def fake_concierge(
        backend, conversation_history=None, outcome_note=None, execute_issue_action=None, execute_issue_edit=None,
        greeting=None, posted_sources=None,
    ):
        calls[0] += 1
        decision = ParsedConciergeDecision(mode="EDIT", relative_path="a/b.xml") if calls[0] == 1 else None
        return ConciergeSessionResult(
            decision=decision,
            responses=[FakeResponse(agent_label="concierge")],
            conversation_history=[],
        )

    def fake_question_session(decision, *backends):
        return PlannedPipelineResult(
            succeeded=True, final_xml="<quiz/>", final_plan="p", stopped_reason="approved",
            rounds_used=1, all_responses=[FakeResponse(agent_label="author")],
            relative_path=decision.relative_path,
        )

    monkeypatch.setattr(pa, "run_concierge_session", fake_concierge)
    monkeypatch.setattr(pa, "_run_one_question_session", fake_question_session)

    result = run_planned_pipeline(author_backend=object(), stack_api_client=object())

    assert len(result.concierge_responses) == 2      # both hub visits
    assert len(result.all_responses) == 3            # + the question's own call
    assert {r.agent_label for r in result.all_responses} == {"concierge", "author"}


def test_leaving_without_working_on_anything_is_a_clean_empty_sitting(monkeypatch):
    import agents.planned_authoring as pa

    monkeypatch.setattr(pa, "run_concierge_session", lambda *a, **k: ConciergeSessionResult(
        decision=None, responses=[FakeResponse(agent_label="concierge")], conversation_history=[],
    ))
    result = run_planned_pipeline(author_backend=object(), stack_api_client=object())
    assert result.sessions == []
    assert len(result.all_responses) == 1


def test_all_responses_spans_the_hub_and_every_question():
    """SessionLoopResult.all_responses is a derived view — it must not miss a source."""
    loop = SessionLoopResult(
        sessions=[
            PlannedPipelineResult(succeeded=True, final_xml=None, final_plan=None,
                                  stopped_reason="approved", rounds_used=1,
                                  all_responses=[FakeResponse(), FakeResponse()]),
            PlannedPipelineResult(succeeded=False, final_xml=None, final_plan=None,
                                  stopped_reason="paused", rounds_used=1,
                                  all_responses=[FakeResponse()]),
        ],
        concierge_responses=[FakeResponse(), FakeResponse()],
    )
    assert len(loop.all_responses) == 5


# --- issue action execution (2026-07-18) ------------------------------------
#
# What Concierge's ISSUE_ACTION block actually does, once executed — see
# agents/concierge.py's own "Declaring and eagerly creating the branches
# that close it" prompt section and PROJECT_LOG.md for the full design.
# Every git/gh call (create_issue, create_new_question_stub,
# reserve_editing_session_for_edit, push_and_open_pr, question_file_exists)
# is faked here, same "control flow, not content" scope as the rest of
# this file — whether the real git/gh calls behave is agents/question_bank.py's
# own, deliberately gh-auth-dependent, live-test-only territory.

@pytest.mark.parametrize("text,expected", [("#46", 46), ("46", 46), ("not a number", None), ("", None)])
def test_parse_issue_number(text, expected):
    assert _parse_issue_number(text) == expected


class _FakeSession:
    def __init__(self, branch_name, bank_root="/resolved/my-bank", pr_url=None):
        self.branch_name = branch_name
        self.bank_root = bank_root
        self.pr_url = pr_url
        self.layout = "native"


def _issue_action(**kw):
    defaults = dict(
        action="CREATE_NEW", bank_name="Test bank", issue_title="A title", issue_body="A body",
        branches=[("NEW", "a/b.xml")],
    )
    defaults.update(kw)
    return ParsedIssueAction(**defaults)


@dataclass
class _FakeCalls:
    """Records what _execute_issue_action() passed to each faked dependency — see _patch_issue_action_deps()."""
    stub: list = field(default_factory=list)
    reserve: list = field(default_factory=list)
    pr: list = field(default_factory=list)


def _patch_issue_action_deps(monkeypatch, existing_paths=(), layout="native"):
    """
    Fakes every git/gh-touching function _execute_issue_action() calls.

    Since 2026-07-19 (see PROJECT_LOG.md), the CLOSES-vs-PART-OF wording
    itself is no longer built by _execute_issue_action() or visible in
    push_and_open_pr()'s body argument — it's derived by push_and_open_pr()
    from `closes_on_merge`, which _execute_issue_action() now only DECIDES
    and passes to create_new_question_stub()/reserve_editing_session_for_edit()
    to be recorded in metadata (see agents/question_bank.py's
    _pr_body_with_closing_line(), tested directly in test_question_bank.py).
    So `calls.stub`/`calls.reserve` are where that correctness property is
    actually visible now, not `calls.pr`.
    """
    import agents.planned_authoring as pa

    calls = _FakeCalls()

    def fake_stub(path, issue_ref, closes_on_merge=False, bank_root=None, layout=None):
        calls.stub.append((path, issue_ref, closes_on_merge))
        return _FakeSession(f"question-edit/{path}")

    def fake_reserve(path, issue_ref, note, closes_on_merge=False, bank_root=None, layout=None):
        calls.reserve.append((path, issue_ref, note, closes_on_merge))
        # Real reserve_editing_session_for_edit() now returns (session,
        # final_relative_path) — see agents/question_bank.py, 2026-07-24 —
        # since it may auto-migrate a flat path. This fake exercises none of
        # that (migration itself is tested directly in test_question_bank.py),
        # so it just echoes `path` back unchanged, same as before this
        # signature change.
        return _FakeSession(f"question-edit/{path}-reserved"), path

    # bank_name resolution itself is agents/question_banks.py's own,
    # separately-tested territory (tests/test_question_banks.py) — bypassed
    # here with a fixed dummy path so these control-flow tests don't need a
    # real configured bank to exercise ISSUE_ACTION's own branch/closing logic.
    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/dummy/bank/root", layout=layout))
    monkeypatch.setattr(pa, "create_issue", lambda title, body, parent=None, bank_root=None: 46)
    monkeypatch.setattr(pa, "create_new_question_stub", fake_stub)
    monkeypatch.setattr(pa, "reserve_editing_session_for_edit", fake_reserve)
    monkeypatch.setattr(pa, "question_file_exists", lambda path, bank_root=None, layout=None: path in existing_paths)
    monkeypatch.setattr(pa, "reserved_new_question_path", _path_as_given)
    monkeypatch.setattr(
        pa, "push_and_open_pr",
        lambda session, relative_path, title, body: calls.pr.append((title, body)),
    )
    return calls


def test_create_new_with_one_branch_closes_on_merge(monkeypatch):
    """A NEW path gets nested into its own folder first (a/b.xml -> a/b/b.xml) — same rule as an ordinary MODE:NEW."""
    calls = _patch_issue_action_deps(monkeypatch)
    summary = _execute_issue_action(_issue_action(branches=[("NEW", "a/b.xml")]))
    assert calls.stub == [("a/b/b.xml", "#46", True)]
    assert calls.pr == [("New question: a/b/b.xml", "")]
    assert "#46" in summary
    assert "a/b/b.xml" in summary


def test_create_new_in_a_gitsync_bank_is_never_nested_into_a_folder(monkeypatch):
    """A gitsync bank's layout doesn't support folder-per-question — a/b.xml stays a/b.xml, not a/b/b.xml."""
    calls = _patch_issue_action_deps(monkeypatch, layout="gitsync")
    summary = _execute_issue_action(_issue_action(branches=[("NEW", "a/b.xml")]))
    assert calls.stub == [("a/b.xml", "#46", True)]
    assert calls.pr == [("New question: a/b.xml", "")]
    assert "a/b.xml" in summary


def test_create_new_with_multiple_branches_never_closes_on_merge(monkeypatch):
    """
    Putting "Closes #N" on more than one PR would auto-close the issue the
    moment the FIRST one merges, while the others are still outstanding —
    see _execute_issue_action's own docstring. This is the correctness
    property that matters most here.
    """
    calls = _patch_issue_action_deps(monkeypatch)
    _execute_issue_action(_issue_action(branches=[("NEW", "a/b.xml"), ("NEW", "a/c.xml")]))
    assert calls.stub == [
        ("a/b/b.xml", "#46", False),
        ("a/c/c.xml", "#46", False),
    ]


def test_use_existing_defaults_to_never_closing_even_with_one_branch(monkeypatch):
    """
    A USE_EXISTING issue may already have other branches from an earlier
    round — this round's branch count alone can't tell us whether this is
    really the last one needed, so it gets "Part of", not "Closes", unless
    Concierge explicitly says CLOSES_ON_MERGE: yes (see the test below and
    _execute_issue_action's own docstring). ParsedIssueAction's own default
    (closes_on_merge=False) covers a Concierge reply that omits the field
    entirely, same as before this field existed.
    """
    calls = _patch_issue_action_deps(monkeypatch, existing_paths=["a/b.xml"])
    _execute_issue_action(_issue_action(
        action="USE_EXISTING", issue_number="#46", issue_title="", issue_body="",
        branches=[("EDIT", "a/b.xml")],
    ))
    assert calls.reserve == [("a/b.xml", "#46", "Reserved as part of issue #46.", False)]


def test_use_existing_closes_when_concierge_explicitly_says_so(monkeypatch):
    """
    Confirmed live 2026-07-23: every USE_EXISTING issue this project has
    made this way stayed open forever after its one (and only) branch
    merged, because closes_on_merge was previously hardcoded False for
    every USE_EXISTING case, with no way for Concierge to say "no, this
    really is the last piece of work this issue needs." CLOSES_ON_MERGE:
    yes is that escape hatch — but only when there's exactly one branch,
    same safety property as the CREATE_NEW case.
    """
    calls = _patch_issue_action_deps(monkeypatch, existing_paths=["a/b.xml"])
    _execute_issue_action(_issue_action(
        action="USE_EXISTING", issue_number="#46", issue_title="", issue_body="",
        branches=[("EDIT", "a/b.xml")], closes_on_merge=True,
    ))
    assert calls.reserve == [("a/b.xml", "#46", "Reserved as part of issue #46.", True)]


def test_use_existing_with_multiple_branches_never_closes_even_if_concierge_says_yes(monkeypatch):
    """
    The same "more than one branch could each merge independently" hazard
    CREATE_NEW already guards against — Concierge saying CLOSES_ON_MERGE:
    yes must not override it just because it said so; only exactly one
    branch is ever eligible.
    """
    calls = _patch_issue_action_deps(monkeypatch, existing_paths=["a/b.xml", "a/c.xml"])
    _execute_issue_action(_issue_action(
        action="USE_EXISTING", issue_number="#46", issue_title="", issue_body="",
        branches=[("EDIT", "a/b.xml"), ("EDIT", "a/c.xml")], closes_on_merge=True,
    ))
    assert calls.reserve == [
        ("a/b.xml", "#46", "Reserved as part of issue #46.", False),
        ("a/c.xml", "#46", "Reserved as part of issue #46.", False),
    ]


def test_edit_branch_reserved_for_an_existing_question(monkeypatch):
    calls = _patch_issue_action_deps(monkeypatch, existing_paths=["a/b.xml"])
    summary = _execute_issue_action(_issue_action(
        action="USE_EXISTING", issue_number="#46", issue_title="", issue_body="",
        branches=[("EDIT", "a/b.xml")],
    ))
    assert calls.reserve == [("a/b.xml", "#46", "Reserved as part of issue #46.", False)]
    assert calls.pr == [("Edit: a/b.xml", "")]
    assert "EDIT" in summary and "a/b.xml" in summary


def test_an_edit_branch_for_a_nonexistent_question_is_skipped(monkeypatch):
    calls = _patch_issue_action_deps(monkeypatch, existing_paths=())  # nothing exists
    summary = _execute_issue_action(_issue_action(
        action="USE_EXISTING", issue_number="#46", issue_title="", issue_body="",
        branches=[("EDIT", "does/not/exist.xml")],
    ))
    assert calls.pr == []  # never reached push_and_open_pr
    assert "SKIPPED" in summary


def test_an_invalid_new_path_is_skipped_not_fatal(monkeypatch):
    calls = _patch_issue_action_deps(monkeypatch)
    summary = _execute_issue_action(_issue_action(branches=[("NEW", "bad path with spaces.xml")]))
    assert calls.pr == []
    assert "SKIPPED" in summary


def test_a_new_path_that_already_exists_is_skipped(monkeypatch):
    calls = _patch_issue_action_deps(monkeypatch, existing_paths=["a/b/b.xml"])
    summary = _execute_issue_action(_issue_action(branches=[("NEW", "a/b.xml")]))
    assert calls.pr == []
    assert "SKIPPED" in summary
    assert "already exists" in summary


def test_one_failed_branch_does_not_stop_the_rest(monkeypatch):
    import agents.planned_authoring as pa

    calls = _patch_issue_action_deps(monkeypatch)

    def flaky_stub(path, issue_ref, closes_on_merge=False, bank_root=None, layout=None):
        if "fails" in path:
            raise RuntimeError("git push failed")
        return _FakeSession(f"question-edit/{path}")

    monkeypatch.setattr(pa, "create_new_question_stub", flaky_stub)
    summary = _execute_issue_action(_issue_action(branches=[("NEW", "a/fails.xml"), ("NEW", "a/works.xml")]))
    assert "FAILED" in summary
    assert calls.pr == [("New question: a/works/works.xml", "")]
    # What the Concierge's start_now reads: only the branch actually created
    # (round of 2026-10-12), with the text for the model left as it was.
    assert summary.reserved == [("question-edit/a/works/works.xml", "a/works/works.xml")]
    assert summary.issue_number == 46
    assert "- NEW 'a/works/works.xml' — branch question-edit/a/works/works.xml created and reserved" in summary


def test_a_filesystem_failure_reports_a_failed_line_not_a_crash(monkeypatch):
    """
    Live crash, 2026-07-22 (see PROJECT_LOG.md): a bad-but-syntactically-
    valid path made it past _validate_save_path and failed as a raw
    FileNotFoundError inside commit_progress's own open() — an OSError,
    not a RuntimeError, so the branch loop's old `except RuntimeError`
    didn't catch it and the whole pipeline process crashed instead of
    reporting one FAILED branch like every other failure here.
    """
    import agents.planned_authoring as pa

    calls = _patch_issue_action_deps(monkeypatch)

    def stub_that_hits_a_filesystem_error(path, issue_ref, closes_on_merge=False, bank_root=None, layout=None):
        raise FileNotFoundError(2, "No such file or directory", path)

    monkeypatch.setattr(pa, "create_new_question_stub", stub_that_hits_a_filesystem_error)
    summary = _execute_issue_action(_issue_action(branches=[("NEW", "a/b.xml")]))
    assert "FAILED" in summary
    assert calls.pr == []


def test_use_existing_with_an_unparseable_issue_number_reports_an_error_not_a_crash(monkeypatch):
    _patch_issue_action_deps(monkeypatch)
    summary = _execute_issue_action(_issue_action(
        action="USE_EXISTING", issue_number="not a real number", issue_title="", issue_body="",
    ))
    assert "Error" in summary


def test_create_new_with_a_blank_title_reports_an_error_not_a_crash(monkeypatch):
    """
    Live crash, 2026-07-22: Concierge retried a CREATE_NEW after only its
    branch failed (issue already created), sending ISSUE_TITLE/ISSUE_BODY
    "(not applicable)" since it thought the issue part was done —
    parse_issue_action() normalizes that to "", and create_issue() was
    called with a blank title, which `gh issue create` rejects. This must
    degrade to an error line like every other failure here, not skip
    straight to a raw `gh` call.
    """
    import agents.planned_authoring as pa

    _patch_issue_action_deps(monkeypatch)
    create_issue_calls = []
    monkeypatch.setattr(
        pa, "create_issue",
        lambda title, body, parent=None, bank_root=None: create_issue_calls.append(title) or 46,
    )
    summary = _execute_issue_action(_issue_action(issue_title="", issue_body=""))
    assert create_issue_calls == []  # never reached the gh call
    assert "Error" in summary


def test_create_issue_failure_reports_an_error_not_a_crash(monkeypatch):
    """
    _execute_issue_action's own docstring promises it never raises — but
    until this fix, a real create_issue() failure (bad title, gh auth,
    rate limit, ...) was unguarded and crashed the whole pipeline process
    instead of degrading to an error line, unlike every branch-level
    failure below it.
    """
    import agents.planned_authoring as pa

    calls = _patch_issue_action_deps(monkeypatch)

    def failing_create_issue(title, body, parent=None, bank_root=None):
        raise RuntimeError("title can't be blank")

    monkeypatch.setattr(pa, "create_issue", failing_create_issue)
    summary = _execute_issue_action(_issue_action())
    assert "Error" in summary
    assert calls.pr == []


def test_a_sub_issue_passes_its_parent_through_to_create_issue(monkeypatch, tmp_path):
    import agents.planned_authoring as pa

    captured = []
    # A real (if empty/non-repo) directory, unlike a bare made-up string —
    # question_file_exists() below isn't faked in this test (only the write
    # path is), so it makes a real git call against whatever this resolves
    # to; a nonexistent path fails at the OS process-launch level rather
    # than git's own "not a repo" handling.
    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank(str(tmp_path)))
    monkeypatch.setattr(pa, "create_issue", lambda title, body, parent=None, bank_root=None: captured.append(parent) or 47)
    monkeypatch.setattr(
        pa, "create_new_question_stub",
        lambda path, issue_ref, closes_on_merge=False, bank_root=None, layout=None: _FakeSession("branch"),
    )
    monkeypatch.setattr(pa, "push_and_open_pr", lambda session, relative_path, title, body: None)
    _execute_issue_action(_issue_action(issue_parent="#40"))
    assert captured == [40]


def test_a_pure_parent_tracking_issue_with_no_branches_creates_the_issue_and_nothing_else(monkeypatch):
    """
    Companion to the "create a new parent and a new child together" prompt
    fix (see agents/concierge.py, 2026-07-18) — a parent-only ISSUE_ACTION
    (empty BRANCHES) must create the real issue and stop there, never
    calling any of the branch-creation functions.
    """
    calls = _patch_issue_action_deps(monkeypatch)
    summary = _execute_issue_action(_issue_action(branches=[]))
    assert calls.pr == []
    assert "#46" in summary


# --- issue edit execution (2026-07-20) --------------------------------------
#
# What Concierge's ISSUE_EDIT block actually does, once executed — see
# agents/concierge.py's "Editing an existing issue" prompt section.
# agents/question_bank.py's own edit_issue() (the real `gh` calls) is faked
# here, same "control flow, not content" scope as the issue-action tests
# above.

def _issue_edit(**kw):
    defaults = dict(issue_number="46", bank_name="Test bank")
    defaults.update(kw)
    return ParsedIssueEdit(**defaults)


def _patch_issue_edit_deps(monkeypatch):
    import agents.planned_authoring as pa

    calls = []
    monkeypatch.setattr(pa, "resolve_bank_path", lambda name: "/dummy/bank/root")
    monkeypatch.setattr(
        pa, "edit_issue",
        lambda number, bank_root=None, **kw: calls.append((number, kw)),
    )
    return calls


def test_title_and_body_change_reaches_edit_issue(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit(title="New title", body="New body"))
    assert calls == [(46, {"title": "New title", "body": "New body", "parent": None,
                            "remove_parent": False, "state": None, "close_reason": None, "comment": None})]
    assert "New title" in summary


def test_closing_with_a_reason_is_passed_through(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit(state="CLOSED", close_reason="not planned"))
    assert calls[0][1]["state"] == "CLOSED"
    assert calls[0][1]["close_reason"] == "not planned"
    assert "closed" in summary


def test_reopening_is_passed_through(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit(state="OPEN"))
    assert calls[0][1]["state"] == "OPEN"
    assert "reopened" in summary


def test_setting_a_new_parent_resolves_it_to_a_number(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit(new_parent="#40"))
    assert calls[0][1]["parent"] == 40
    assert calls[0][1]["remove_parent"] is False
    assert "#40" in summary


def test_removing_the_parent_is_passed_through(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit(remove_parent=True))
    assert calls[0][1]["parent"] is None
    assert calls[0][1]["remove_parent"] is True
    assert "removed" in summary


def test_a_comment_alone_is_passed_through(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit(comment="Decided to keep this scoped to 2x2 matrices."))
    assert calls[0][1]["comment"] == "Decided to keep this scoped to 2x2 matrices."
    assert "comment" in summary.lower()


def test_a_block_naming_no_actual_change_is_an_error_not_a_no_op_call(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit())
    assert calls == []
    assert "Error" in summary


def test_an_unparseable_issue_number_reports_an_error_not_a_crash(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit(issue_number="not a number", title="New title"))
    assert calls == []
    assert "Error" in summary


def test_an_unparseable_parent_reports_an_error_not_a_crash(monkeypatch):
    calls = _patch_issue_edit_deps(monkeypatch)
    summary = _execute_issue_edit(_issue_edit(new_parent="not a number"))
    assert calls == []
    assert "Error" in summary


def test_a_gh_failure_is_reported_not_raised(monkeypatch):
    import agents.planned_authoring as pa

    monkeypatch.setattr(pa, "resolve_bank_path", lambda name: "/dummy/bank/root")

    def raises(number, bank_root=None, **kw):
        raise RuntimeError("gh: issue not found")

    monkeypatch.setattr(pa, "edit_issue", raises)
    summary = _execute_issue_edit(_issue_edit(title="New title"))
    assert "Error" in summary
    assert "gh: issue not found" in summary


def test_a_crash_inside_one_question_returns_to_the_concierge_instead_of_killing_the_sitting(monkeypatch):
    """
    Crashes 1 and 2 of the 08-01 live sittings: one unguarded failure inside
    one question's session (an invented branch name; a GitHub 503 on push)
    exited the whole process, throwing away a live Concierge conversation
    and a deliberately-resumable branch. A question's crash is not the
    sitting's crash: the loop must land the user back at the Concierge with
    an honest account, and Concierge's next visit must be told what
    happened so it can offer resuming.
    """
    import agents.planned_authoring as pa

    visits = []
    greetings = []

    def fake_concierge(
        backend, conversation_history=None, outcome_note=None, execute_issue_action=None, execute_issue_edit=None,
        greeting=None, posted_sources=None,
    ):
        visits.append(outcome_note)
        greetings.append(greeting)
        decision = (
            ParsedConciergeDecision(mode="EDIT", relative_path="algebra/crashy.xml")
            if len(visits) == 1 else None
        )
        return ConciergeSessionResult(
            decision=decision,
            responses=[FakeResponse(agent_label="concierge")],
            conversation_history=[],
        )

    def crashing_question_session(decision, *backends):
        raise RuntimeError("Command failed: git push -- error: RPC failed; HTTP 503")

    monkeypatch.setattr(pa, "run_concierge_session", fake_concierge)
    monkeypatch.setattr(pa, "_run_one_question_session", crashing_question_session)

    result = run_planned_pipeline(author_backend=object(), stack_api_client=object())

    assert len(visits) == 2, "the sitting must continue to a second Concierge visit, not exit"
    told = visits[1]
    assert "algebra/crashy.xml" in told
    assert "HTTP 503" in told, "the Concierge must be told the real error, not a vague apology"
    assert "resumed" in told, "the resumable branch is the whole point of telling the user honestly"
    # A crash is not a routine return: the Concierge makes its real opening
    # call to explain it, instead of a fixed "what next?" (2026-10-01).
    assert greetings[1] is None
    assert result.sessions == [], "a crashed session produced no result to report as one"


def test_a_crash_boundary_does_not_swallow_ctrl_c(monkeypatch):
    """The boundary catches Exception only — a user's Ctrl+C must still stop the sitting immediately."""
    import agents.planned_authoring as pa

    monkeypatch.setattr(pa, "run_concierge_session", lambda *a, **k: ConciergeSessionResult(
        decision=ParsedConciergeDecision(mode="EDIT", relative_path="a/b.xml"),
        responses=[], conversation_history=[],
    ))

    def interrupted_session(decision, *backends):
        raise KeyboardInterrupt()

    monkeypatch.setattr(pa, "_run_one_question_session", interrupted_session)

    with pytest.raises(KeyboardInterrupt):
        run_planned_pipeline(author_backend=object(), stack_api_client=object())


# --- the interface's navigation requests: routing (2026-09-09) ----------------
#
# See agents/navigation_request.py. run_planned_pipeline is also the ROUTER
# for what the dev UI's controls send: straight to a question session when
# the picked question has exactly one open branch, through the Concierge
# (told why) otherwise; and a session the interface ended lands wherever
# the request pointed. Everything here is the deterministic half — no
# model is involved in any of it.

from types import SimpleNamespace as _NS

from agents.navigation_request import NavigationRequest, QuestionSwitchRequested, format_navigation_request
from agents.planned_authoring import _confirm_before_build_round, resolve_navigation


def _fake_open_sessions(monkeypatch, changed_by_branch, layout="native", layouts_seen=None):
    """
    `layouts_seen` (a list, optional) collects the layout every bank lookup
    was called with — so a test can prove the router passes the bank's own
    layout down rather than letting the helpers default to "native" (the
    drift the gitsync-bank support merge of 2026-09-15 had to close).
    """
    import agents.planned_authoring as pa
    seen = layouts_seen if layouts_seen is not None else []
    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank", layout=layout))

    def _sessions(bank_root=None, layout="native"):
        seen.append(layout)
        return [_NS(branch_name=b, title="t", pr_url="u", relative_paths=[]) for b in changed_by_branch]

    def _changed(branch_name, bank_root=None, layout="native"):
        seen.append(layout)
        return changed_by_branch[branch_name]

    monkeypatch.setattr(pa, "list_unfinished_sessions", _sessions)
    monkeypatch.setattr(pa, "questions_changed_on_branch", _changed)


def _planner_request(path="algebra/a.xml"):
    return NavigationRequest(bank_name="My Test Bank", relative_path=path, agent="planner")


def test_a_question_with_one_open_session_resolves_to_a_resume_decision(monkeypatch):
    _fake_open_sessions(monkeypatch, {"edit-a-123": ["algebra/a.xml"], "edit-b-456": ["algebra/b.xml"]})
    decision, why_not = resolve_navigation(_planner_request())
    assert why_not == ""
    assert decision.mode == "EDIT"
    assert decision.bank_name == "My Test Bank"
    assert decision.relative_path == "algebra/a.xml"
    assert decision.resume_branch == "edit-a-123"


def test_the_router_passes_a_gitsync_banks_layout_to_every_bank_lookup(monkeypatch):
    """
    Regression (2026-09-15): the navigation row was built before the
    gitsync-bank support merged, and every bank helper defaults `layout`
    to "native" — so a gitsync bank's open sessions were looked up under
    questions/ and the jump always fell back to the Concierge with "no
    open session yet". The router must resolve the bank's layout and hand
    it to both lookups.
    """
    seen = []
    _fake_open_sessions(monkeypatch, {"edit-a-123": ["Modelling/a.xml"]}, layout="gitsync", layouts_seen=seen)
    decision, why_not = resolve_navigation(_planner_request("Modelling/a.xml"))
    assert decision is not None and decision.resume_branch == "edit-a-123"
    assert seen and set(seen) == {"gitsync"}, seen


def test_a_question_with_no_open_session_is_sent_to_the_concierge_with_the_reason(monkeypatch):
    """The issue-less branch-off-main path stays unused on purpose — see resolve_navigation's docstring."""
    _fake_open_sessions(monkeypatch, {"edit-b-456": ["algebra/b.xml"]})
    decision, why_not = resolve_navigation(_planner_request())
    assert decision is None
    assert why_not == "it has no open session yet"


def test_a_question_with_several_open_sessions_names_them_for_the_concierge(monkeypatch):
    _fake_open_sessions(monkeypatch, {"edit-a-1": ["algebra/a.xml"], "edit-a-2": ["algebra/a.xml"]})
    decision, why_not = resolve_navigation(_planner_request())
    assert decision is None
    assert "2 open sessions" in why_not and "edit-a-1" in why_not and "edit-a-2" in why_not


def test_an_unknown_bank_never_reaches_git(monkeypatch):
    import agents.planned_authoring as pa
    monkeypatch.setattr(pa, "list_unfinished_sessions", lambda bank_root=None: pytest.fail("git was reached"))
    decision, why_not = resolve_navigation(_planner_request())
    assert decision is None
    assert "configured banks" in why_not


def _concierge_visits(monkeypatch, results):
    """Script the hub's Concierge visits: each entry is what run_concierge_session returns on that visit."""
    import agents.planned_authoring as pa
    visits = []

    def fake_concierge(
        backend, conversation_history=None, outcome_note=None, execute_issue_action=None, execute_issue_edit=None,
        greeting=None, posted_sources=None,
    ):
        visits.append(outcome_note)
        result = results[len(visits) - 1]
        result.conversation_history = list(conversation_history or [])
        return result

    monkeypatch.setattr(pa, "run_concierge_session", fake_concierge)
    return visits


def _finished():
    return ConciergeSessionResult(decision=None, responses=[FakeResponse(agent_label="concierge")])


def test_a_planner_request_at_the_concierge_skips_the_concierge_entirely(monkeypatch):
    import agents.planned_authoring as pa

    _fake_open_sessions(monkeypatch, {"edit-a-123": ["algebra/a.xml"]})
    visits = _concierge_visits(monkeypatch, [
        ConciergeSessionResult(decision=None, responses=[], navigation=_planner_request()),
        _finished(),
    ])
    resumed = []

    def fake_question_session(decision, *backends):
        resumed.append(decision.resume_branch)
        return PlannedPipelineResult(
            succeeded=True, final_xml="<quiz/>", final_plan="p", stopped_reason="approved",
            rounds_used=1, relative_path=decision.relative_path,
        )

    monkeypatch.setattr(pa, "_run_one_question_session", fake_question_session)

    result = run_planned_pipeline(author_backend=object(), stack_api_client=object())

    assert resumed == ["edit-a-123"]
    assert len(result.sessions) == 1
    # Two visits: the one that handed the request back (unbilled), and the
    # normal return trip after the session — told the ordinary outcome.
    assert len(visits) == 2
    assert visits[0] is None
    assert "approved" in visits[1]


def test_a_session_left_for_the_concierge_lands_there_with_the_branch_still_open(monkeypatch):
    import agents.planned_authoring as pa

    visits = _concierge_visits(monkeypatch, [
        ConciergeSessionResult(decision=ParsedConciergeDecision(mode="EDIT", relative_path="algebra/a.xml"), responses=[]),
        _finished(),
    ])
    monkeypatch.setattr(pa, "_run_one_question_session", lambda decision, *b: PlannedPipelineResult(
        succeeded=False, final_xml=None, final_plan=None, stopped_reason="left_for_navigation", rounds_used=0,
        relative_path="algebra/a.xml", navigation=NavigationRequest(bank_name="", relative_path="", agent="concierge"),
    ))

    run_planned_pipeline(author_backend=object(), stack_api_client=object())

    told = visits[1]
    assert "left the session for 'algebra/a.xml'" in told
    assert "review request open" in told
    assert "chose to talk to you" in told


def test_a_session_left_for_another_question_jumps_straight_to_it(monkeypatch):
    import agents.planned_authoring as pa

    _fake_open_sessions(monkeypatch, {"edit-b-456": ["algebra/b.xml"]})
    visits = _concierge_visits(monkeypatch, [
        ConciergeSessionResult(decision=ParsedConciergeDecision(mode="EDIT", relative_path="algebra/a.xml"), responses=[]),
        _finished(),
    ])
    worked_on = []

    def fake_question_session(decision, *backends):
        worked_on.append((decision.relative_path, decision.resume_branch))
        if decision.relative_path == "algebra/a.xml":
            return PlannedPipelineResult(
                succeeded=False, final_xml=None, final_plan=None, stopped_reason="left_for_navigation",
                rounds_used=0, relative_path="algebra/a.xml", navigation=_planner_request("algebra/b.xml"),
            )
        return PlannedPipelineResult(
            succeeded=True, final_xml="<quiz/>", final_plan="p", stopped_reason="approved", rounds_used=1,
            relative_path=decision.relative_path,
        )

    monkeypatch.setattr(pa, "_run_one_question_session", fake_question_session)

    result = run_planned_pipeline(author_backend=object(), stack_api_client=object())

    assert worked_on == [("algebra/a.xml", ""), ("algebra/b.xml", "edit-b-456")]
    assert [s.stopped_reason for s in result.sessions] == ["left_for_navigation", "approved"]
    assert len(visits) == 2, "no Concierge visit between the two questions"


def test_a_failed_direct_jump_tells_the_concierge_both_the_reason_and_what_was_left(monkeypatch):
    import agents.planned_authoring as pa

    _fake_open_sessions(monkeypatch, {})
    visits = _concierge_visits(monkeypatch, [
        ConciergeSessionResult(decision=ParsedConciergeDecision(mode="EDIT", relative_path="algebra/a.xml"), responses=[]),
        _finished(),
    ])
    sessions_run = []

    def fake_question_session(decision, *backends):
        sessions_run.append(decision.relative_path)
        return PlannedPipelineResult(
            succeeded=False, final_xml=None, final_plan=None, stopped_reason="left_for_navigation",
            rounds_used=0, relative_path="algebra/a.xml", navigation=_planner_request("algebra/b.xml"),
        )

    monkeypatch.setattr(pa, "_run_one_question_session", fake_question_session)

    run_planned_pipeline(author_backend=object(), stack_api_client=object())

    assert sessions_run == ["algebra/a.xml"]
    told = visits[1]
    assert "left the session for 'algebra/a.xml'" in told
    assert "planning 'algebra/b.xml'" in told
    assert "no open session yet" in told
    assert "start_work_on_question" in told


def test_the_build_round_pause_does_not_read_a_navigation_request_as_continue(monkeypatch):
    """This prompt discards whatever is typed — except this, which would otherwise start the round just walked away from."""
    monkeypatch.setattr("builtins.input", lambda prompt="": format_navigation_request(_planner_request()))
    with pytest.raises(QuestionSwitchRequested):
        _confirm_before_build_round(1, [("author", False)])


def test_leaving_mid_session_keeps_the_pr_open_and_the_billed_calls(monkeypatch):
    """The catch site: a switch from any Planner prompt ends the question session as left, never as abandoned."""
    import agents.planned_authoring as pa

    request = _planner_request("algebra/b.xml")
    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(pa, "question_file_exists", lambda path, bank_root=None, layout="native": True)
    monkeypatch.setattr(
        pa, "start_editing_session",
        lambda relative_path=None, bank_root=None, layout="native": (_FakeSession("edit-a", pr_url="https://example/pr/1"), ""),
    )
    monkeypatch.setattr(pa, "read_session_files", lambda session, path: ("<quiz/>", "", ""))
    monkeypatch.setattr(pa, "_handle_abandon", lambda *a, **k: pytest.fail("leaving must not abandon"))
    monkeypatch.setattr(pa, "close_pr", lambda *a, **k: pytest.fail("leaving must not close the PR"))

    def leaving_planner(session, relative_path, backend, **_handoff):  # user_language, request
        raise QuestionSwitchRequested(request, [FakeResponse(agent_label="planner")])

    monkeypatch.setattr(pa, "run_planning_session", leaving_planner)

    decision = ParsedConciergeDecision(mode="EDIT", bank_name="My Test Bank", relative_path="algebra/a.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert result.stopped_reason == "left_for_navigation"
    assert result.navigation == request
    assert result.succeeded is False
    assert [r.agent_label for r in result.all_responses] == ["planner"]


def test_the_handoffs_language_reaches_the_planner(monkeypatch):
    """Regression (round of 2026-10-12): the Planner opened in English to an Italian teacher;
    the language the Concierge heard now travels on the decision to run_planning_session."""
    import agents.planned_authoring as pa

    monkeypatch.setattr(pa, "resolve_bank", lambda name: _fake_bank("/resolved/my-bank"))
    monkeypatch.setattr(pa, "question_file_exists", lambda path, bank_root=None, layout="native": True)
    monkeypatch.setattr(
        pa, "start_editing_session",
        lambda relative_path=None, bank_root=None, layout="native": (_FakeSession("edit-a", pr_url="https://example/pr/1"), ""),
    )
    monkeypatch.setattr(pa, "read_session_files", lambda session, path: ("<quiz/>", "", ""))
    heard = []

    def planner(session, relative_path, backend, user_language="", request=""):
        heard.append((user_language, request))
        raise QuestionSwitchRequested(_planner_request("algebra/b.xml"), [])

    monkeypatch.setattr(pa, "run_planning_session", planner)

    # The person's own words travel the same way (live tests of 2026-11-09: they were dropped,
    # so the Planner guessed the question from its file name).
    decision = ParsedConciergeDecision(
        mode="EDIT", bank_name="My Test Bank", relative_path="algebra/a.xml", user_language="Italian",
        request="due parti: le intersezioni, poi l'area",
    )
    _run_one_question_session(decision, object(), object(), object(), object())

    assert heard == [("Italian", "due parti: le intersezioni, poi l'area")]


def test_every_concierge_stretch_shares_one_record_of_posted_attachments(monkeypatch):
    """A photo already posted to an issue isn't posted again when the user comes back to that
    issue after a Planner session (round of 2026-10-12): the record outlives one stretch."""
    import agents.planned_authoring as pa

    records = []
    results = [
        ConciergeSessionResult(decision=ParsedConciergeDecision(mode="EDIT", relative_path="algebra/a.xml"), responses=[]),
        _finished(),
    ]

    def fake_concierge(backend, conversation_history=None, posted_sources=None, **kwargs):
        records.append(posted_sources)
        return results[len(records) - 1]

    monkeypatch.setattr(pa, "run_concierge_session", fake_concierge)
    monkeypatch.setattr(pa, "_run_one_question_session", lambda decision, *b: PlannedPipelineResult(
        succeeded=True, final_xml="<quiz/>", final_plan="p", stopped_reason="approved",
        rounds_used=1, relative_path="algebra/a.xml",
    ))

    run_planned_pipeline(author_backend=object(), stack_api_client=object())

    assert len(records) == 2
    assert isinstance(records[0], dict) and records[0] is records[1]


def test_a_left_sessions_outcome_names_where_the_user_went():
    text = describe_session_outcome(PlannedPipelineResult(
        succeeded=False, final_xml=None, final_plan=None, stopped_reason="left_for_navigation", rounds_used=0,
        relative_path="algebra/a.xml", navigation=NavigationRequest(bank_name="", relative_path="", agent="concierge"),
    ))
    assert "left the session for 'algebra/a.xml'" in text
    assert "review request open" in text


# --- the final description rides on the APPROVE (2026-10-01, cleanup C5) ------
#
# The separate describe_final_question() call cost the user 15-20 s of
# waiting after "merge it" and re-sent every round's full draft XML. The
# approving call now carries the description itself; the old call is only
# the fallback for an APPROVE that arrives without one (pinned by
# test_describe_final_question_sees_every_rounds_summary_not_just_the_last).

def test_an_approve_carrying_its_description_needs_no_separate_call(monkeypatch):
    import agents.planned_authoring as pa

    committed = []
    build_results = [BuildResult(succeeded=True, final_xml="<quiz>v1</quiz>", final_fields="F", stopped_reason="passed")]
    review_decisions = [ParsedPlannerDecision(
        decision="APPROVE", plan_changed=False, keep_draft=True, revised_plan="", feedback_to_author="",
        final_description="GOAL: written by the approving call",
    )]
    _qtest_session_harness(monkeypatch, build_results, review_decisions, committed)
    plan_files = []
    monkeypatch.setattr(
        pa, "commit_progress",
        lambda session, relative_path, xml, message, **k: plan_files.append(k.get("plan_content")),
    )

    def _no_separate_call(*args, **kwargs):
        raise AssertionError("the description came with the APPROVE — no second Planner call")

    monkeypatch.setattr(pa, "describe_final_question", _no_separate_call)
    monkeypatch.setattr(pa, "merge_pr", lambda session: None)

    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())

    assert result.succeeded is True
    assert "GOAL: written by the approving call" in plan_files


# --- the Retriever's pick carries over an unchanged plan (2026-10-01, C4) -----

def test_each_round_hands_the_next_its_retriever_pick(monkeypatch):
    """Wiring for agents/retrieved_authoring.py's reuse: round 2's build must receive round 1's PlanningSelection."""
    committed = []
    round_one_pick = object()
    build_results = [
        BuildResult(succeeded=True, final_xml="<quiz>v1</quiz>", final_fields="F", stopped_reason="passed",
                    planning_selection=round_one_pick),
        BuildResult(succeeded=True, final_xml="<quiz>v2</quiz>", final_fields="F", stopped_reason="passed"),
    ]
    review_decisions = [
        ParsedPlannerDecision(decision="REJECT", plan_changed=False, keep_draft=True, revised_plan="", feedback_to_author="fix it"),
        ParsedPlannerDecision(decision="PAUSE", plan_changed=False, keep_draft=True, revised_plan="", feedback_to_author=""),
    ]
    build_calls = _qtest_session_harness(monkeypatch, build_results, review_decisions, committed)

    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    _run_one_question_session(decision, object(), object(), object(), object())

    assert build_calls[0]["previous_selection"] is None
    assert build_calls[1]["previous_selection"] is round_one_pick


def test_only_routine_outcomes_get_a_fixed_greeting():
    """
    A fixed "what next?" fits a merge, a pause, an abandon. An outcome the
    Concierge must explain or fix (a path that already exists, a question
    missing from main) keeps its real opening call — a canned line there
    would hide the problem.
    """
    from agents.planned_authoring import describe_session_greeting

    def outcome(reason):
        return PlannedPipelineResult(
            succeeded=False, final_xml=None, final_plan=None, stopped_reason=reason, rounds_used=0,
            relative_path="algebra/q.xml",
        )

    for reason in ("approved", "paused", "abandoned_during_planning", "abandoned_after_review"):
        assert "algebra/q.xml" in describe_session_greeting(outcome(reason)), reason
    for reason in ("edit_target_missing", "save_path_collision", "left_for_navigation", "something_new"):
        assert describe_session_greeting(outcome(reason)) is None, reason


# --- The one road (issue #46, agents/work.py): in the app, the Guide's hand-over starts the Planner apart ---


@pytest.fixture(autouse=True)
def _no_question_starters(monkeypatch):
    """Each test with its own starters: the process's default session is shared between tests."""
    from agents import work
    monkeypatch.setattr(work, "_starters", {})


def _handing_over(path="algebra/a.xml"):
    from agents.concierge import ParsedConciergeDecision
    decision = ParsedConciergeDecision(mode="EDIT", bank_name="My Test Bank", relative_path=path,
                                       resume_branch="edit-a-123")
    return ConciergeSessionResult(decision=decision, responses=[FakeResponse(agent_label="concierge")])


def test_with_the_app_the_guides_hand_over_starts_the_planner_apart_and_the_guides_sitting_ends(monkeypatch):
    import agents.planned_authoring as pa
    from agents import work
    from agents.session import current_session

    visits = _concierge_visits(monkeypatch, [_handing_over()])
    monkeypatch.setattr(pa, "_run_one_question_session", lambda *a: pytest.fail("ran in the Guide's sitting"))
    handed = []
    work.set_question_starter(current_session(), lambda decision: handed.append(decision.resume_branch) or "s9")

    result = run_planned_pipeline(author_backend=object(), stack_api_client=object())
    assert handed == ["edit-a-123"] and result.sessions == [] and len(visits) == 1


def test_a_hand_over_refused_goes_back_to_the_guide_with_the_reason_in_words(monkeypatch):
    import agents.planned_authoring as pa
    from agents import work
    from agents.session import current_session

    visits = _concierge_visits(monkeypatch, [_handing_over(), _finished()])
    monkeypatch.setattr(pa, "_run_one_question_session", lambda *a: pytest.fail("ran in the Guide's sitting"))

    def refuse(decision):
        raise work.AlreadyWorking("This is question 1 of the batch for issue #10, which starts it.")
    work.set_question_starter(current_session(), refuse)

    run_planned_pipeline(author_backend=object(), stack_api_client=object())
    assert visits[1].startswith(pa.HAND_OVER_REFUSED) and "batch for issue #10" in visits[1]


def test_without_the_app_the_planner_runs_in_the_guides_sitting_as_before(monkeypatch):
    import agents.planned_authoring as pa
    _concierge_visits(monkeypatch, [_handing_over(), _finished()])
    ran = []
    monkeypatch.setattr(pa, "_run_one_question_session", lambda decision, *a: ran.append(decision.resume_branch) or
                        PlannedPipelineResult(succeeded=True, final_xml="<quiz/>", final_plan="p",
                                              stopped_reason="approved", rounds_used=1,
                                              relative_path=decision.relative_path))
    run_planned_pipeline(author_backend=object(), stack_api_client=object())
    assert ran == ["edit-a-123"]


def test_the_guide_assigns_an_issue_and_its_drafts_only_and_says_so(monkeypatch):
    # Issue #39: the Guide said assigning couldn't be done; edit_issue now puts people on it and its drafts.
    import agents.planned_authoring as pa
    from agents import bank_requests, question_banks
    calls = _patch_issue_edit_deps(monkeypatch)
    assigned = []
    monkeypatch.setattr(question_banks, "resolve_bank", lambda name: _fake_bank("/dummy/bank/root"))
    monkeypatch.setattr(bank_requests, "assign_work", lambda bank, number, add=(), remove=(): assigned.append((number, list(add), list(remove))))
    result = pa._execute_issue_edit(_issue_edit(assign=["ben"], unassign=["ana"]))
    assert assigned == [(46, ["ben"], ["ana"])]
    assert calls == [], "nothing else on the issue changed"
    assert "assigned ben" in result and "unassigned ana" in result


def test_a_change_that_does_not_pass_leaves_the_version_that_works(monkeypatch):
    """A failed second round was committed over the first, and Add to bank then refused both (2026-12-30)."""
    import agents.planned_authoring as pa
    from agents.stack_api_client import QtestObservation
    committed, reviews, told = [], [], []
    seen = QtestObservation(testcase="2", prt_name="prt1", entered="", expected_score="", expected_penalty="", expected_note="",
                            observed_score="1", observed_penalty="0", observed_note="prt1-1-T")
    build_results = [
        BuildResult(succeeded=True, final_xml="<quiz>v1</quiz>", final_fields="F1", stopped_reason="passed", observations=[seen]),
        BuildResult(succeeded=False, final_xml="<quiz>broken</quiz>", final_fields="F2", stopped_reason="author_failed"),
    ]
    decisions = [
        ParsedPlannerDecision(decision="REJECT", plan_changed=False, keep_draft=True, revised_plan="", feedback_to_author="Smaller numbers."),
        ParsedPlannerDecision(decision="APPROVE", plan_changed=False, keep_draft=True, revised_plan="", feedback_to_author=""),
    ]
    _qtest_session_harness(monkeypatch, build_results, decisions, committed)
    real = pa.run_review_conversation
    monkeypatch.setattr(pa, "run_review_conversation",
                        lambda *a, **k: reviews.append((k["build_passed"], k["observations"], a[3])) or real(*a, **k))
    monkeypatch.setattr(pa, "emit", lambda agent, event, message="", **k: told.append(event))
    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    result = _run_one_question_session(decision, object(), object(), object(), object())
    assert result.succeeded and "broken" not in result.final_xml
    assert ("The version that works put back: the change didn't pass", "<quiz>v1</quiz>") in committed
    assert [passed for passed, *_ in reviews] == [True, True] and reviews[1][1] == [seen]
    assert reviews[1][2].startswith(pa.WORKING_VERSION_STANDS) and "version_put_back" in told
