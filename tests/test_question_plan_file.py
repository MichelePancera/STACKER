"""
The plan file while a draft exists (issue #6 part B, 2026-10-13).

Michele's decision: the plan and the question's description are ONE file,
the companion file agents/question_bank.py's _description_path_for() names.
While a draft exists it holds the working plan on the draft's branch; the
Planner and the person's hand edits both write it there. These tests pin
the helpers every reader and writer goes through (agents/question_bank.py:
is_placeholder_plan, read_branch_plan, read_plan_at, commit_plan), on a
real throwaway bank, in both layouts: a native bank (a folder per question
under questions/) and a gitsync one (flat .xml files under top/, the plan
file next to the .xml, never a subfolder, never .xml/.yml).
"""

from agents.moodle_import_defaults import make_import_safe
from agents.question_bank import (
    commit_plan, commit_progress, read_branch_plan, read_plan_at, read_question_plan,
    read_session_files, start_editing_session,
)
from agents.question_metadata import new_metadata_file
from agents.question_plan import is_placeholder_plan, new_plan_file
from tests.conftest import _git, write_gitsync_question, write_question

NEW_PATH = "algebra/new_question/new_question.xml"
GITSYNC_PATH = "Modelling/q.xml"
QUESTION = '<quiz><question type="stack"><name><text>Roots</text></name></question></quiz>'
PLAN = "GOAL (non-negotiable): find the roots\nSTRUCTURE (non-negotiable): one part"


def _new_question_branch(bank):
    """A brand-new question's branch with its three-file stub, as create_new_question_stub() makes it
    (a PR recorded first: a real `gh pr create` needs a GitHub remote this bank doesn't have)."""
    session, _ = start_editing_session(relative_path=None, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    commit_progress(
        session, NEW_PATH, "", "Start new question (empty stub)",
        metadata_content=new_metadata_file(NEW_PATH), plan_content=new_plan_file(NEW_PATH),
    )
    return session


def _gitsync_branch(bank):
    write_gitsync_question(bank, GITSYNC_PATH, QUESTION)
    session, _ = start_editing_session(GITSYNC_PATH, bank_root=bank, layout="gitsync")
    session.pr_url = "https://github.com/example/repo/pull/1"
    return session


def _commit_count(bank, branch):
    return int(_git(["rev-list", "--count", branch], cwd=bank))


# --- the placeholder is "no plan yet" ------------------------------------------

def test_the_boilerplate_a_new_question_starts_with_is_no_plan():
    assert is_placeholder_plan(new_plan_file(NEW_PATH))
    assert is_placeholder_plan("")
    assert is_placeholder_plan("  \n")
    # The title names the path, which can change (a flat question moved into a folder).
    assert is_placeholder_plan(new_plan_file("somewhere/else.xml"))
    assert not is_placeholder_plan(PLAN)
    assert not is_placeholder_plan(new_plan_file(NEW_PATH) + "\nGOAL: something real\n")


def test_a_new_questions_branch_has_no_plan_yet(bank):
    session = _new_question_branch(bank)
    assert read_branch_plan(session, NEW_PATH) == ""
    assert read_plan_at(bank, "native", NEW_PATH, session.branch_name) == ""


def test_a_placeholder_on_main_is_no_description(bank):
    """The Concierge and the Planner read main's description through read_question_plan: the note is not one."""
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    write_question(bank, "algebra/roots/roots_description.md", new_plan_file("algebra/roots/roots.xml"))
    assert read_question_plan("algebra/roots/roots.xml", bank_root=bank) == ""


# --- commit_plan: only the plan file, one commit, pushed -----------------------

def test_commit_plan_writes_only_the_plan_file_on_a_native_branch(bank):
    session = _new_question_branch(bank)
    commits_before = _commit_count(bank, session.branch_name)

    commit_plan(session, NEW_PATH, PLAN, "Planner: plan draft saved")

    assert read_branch_plan(session, NEW_PATH) == PLAN
    assert _commit_count(bank, session.branch_name) == commits_before + 1
    changed = _git(["diff", "--name-only", f"{session.branch_name}~1", session.branch_name], cwd=bank).split()
    assert changed == ["questions/algebra/new_question/new_question_description.md"]
    # Pushed: origin's copy of the branch is the same commit.
    remote = _git(["ls-remote", "origin", session.branch_name], cwd=bank).split()[0]
    assert remote == _git(["rev-parse", session.branch_name], cwd=bank)
    xml, _metadata, _ = read_session_files(session, NEW_PATH)
    assert xml == ""


def test_commit_plan_puts_the_plan_next_to_the_xml_on_a_gitsync_branch(bank):
    session = _gitsync_branch(bank)
    xml_before, _, _ = read_session_files(session, GITSYNC_PATH)

    commit_plan(session, GITSYNC_PATH, PLAN, "Planner: plan draft saved")

    assert read_branch_plan(session, GITSYNC_PATH) == PLAN
    changed = _git(["diff", "--name-only", f"{session.branch_name}~1", session.branch_name], cwd=bank).split()
    # top/, next to the .xml, flat, and not a name gitsync would import.
    assert "top/Modelling/q.plan.md" in changed
    assert not any(path.endswith((".xml", ".yml")) for path in changed if path != "top/Modelling/q.xml")
    xml_after, _, _ = read_session_files(session, GITSYNC_PATH)
    assert xml_after == make_import_safe(xml_before), "the question itself stays as it is (import-safe, as every write)"
    assert read_plan_at(bank, "gitsync", GITSYNC_PATH, session.branch_name) == PLAN


def test_saving_the_same_plan_twice_makes_no_second_commit(bank):
    session = _new_question_branch(bank)
    commit_plan(session, NEW_PATH, PLAN, "first")
    commits = _commit_count(bank, session.branch_name)
    commit_plan(session, NEW_PATH, PLAN + "\n\n", "second")
    assert _commit_count(bank, session.branch_name) == commits


# --- read_plan_at: main or a branch -------------------------------------------

def test_read_plan_at_reads_main_and_a_branch_separately(bank):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    write_question(bank, "algebra/roots/roots_description.md", "GOAL: the description on main")
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    commit_plan(session, "algebra/roots/roots.xml", PLAN, "Planner: plan draft saved")

    assert read_plan_at(bank, "native", "algebra/roots/roots.xml", None) == "GOAL: the description on main"
    assert read_plan_at(bank, "native", "algebra/roots/roots.xml", "main") == "GOAL: the description on main"
    assert read_plan_at(bank, "native", "algebra/roots/roots.xml", session.branch_name) == PLAN
    assert read_plan_at(bank, "native", "algebra/missing/missing.xml", None) == ""


# --- a review's revised plan writes the file (agents/planned_authoring.py) ----

def test_a_revised_plan_is_written_to_the_plan_file_with_a_locked_record(monkeypatch):
    """The REJECT-with-plan_changed path: the revision goes in the plan file, in the commit that
    records it as the locked plan, and the page hears of it (plan_saved, locked)."""
    import json

    import agents.planned_authoring as pa
    from agents.concierge import ParsedConciergeDecision
    from agents.planned_authoring import _run_one_question_session
    from agents.planner import ParsedPlannerDecision
    from agents.retrieved_authoring import BuildResult
    from agents.session import current_session
    from tests.test_session_loop import _qtest_session_harness

    committed = []
    build_results = [
        BuildResult(succeeded=True, final_xml="<quiz>v1</quiz>", final_fields="F", stopped_reason="passed"),
        BuildResult(succeeded=True, final_xml="<quiz>v2</quiz>", final_fields="F", stopped_reason="passed"),
    ]
    review_decisions = [
        ParsedPlannerDecision(decision="REJECT", plan_changed=True, keep_draft=True,
                              revised_plan="GOAL: the revised plan", feedback_to_author="rebuild"),
        ParsedPlannerDecision(decision="PAUSE", plan_changed=False, keep_draft=True,
                              revised_plan="", feedback_to_author=""),
    ]
    _qtest_session_harness(monkeypatch, build_results, review_decisions, committed)
    plan_writes = []
    monkeypatch.setattr(
        pa, "commit_progress",
        lambda session, relative_path, xml, message, **k: plan_writes.append((message, k.get("plan_content"))),
    )

    decision = ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml")
    _run_one_question_session(decision, object(), object(), object(), object())

    assert ("Planner: plan revised", "GOAL: the revised plan\n") in plan_writes
    log_path = current_session().log_path
    with open(log_path, encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    saved = [r for r in records if r["event"] == "plan_saved"]
    assert len(saved) == 1
    assert saved[0]["agent"] == "planner" and saved[0]["locked"] is True
    assert saved[0]["plan"] == "GOAL: the revised plan"
    assert saved[0]["branch_name"] == "question-edit/algebra-roots"
    assert saved[0]["relative_path"] == "algebra/roots.xml"
    assert "bank_name" in saved[0]


def test_the_next_build_round_follows_a_plan_edited_by_hand(bank):
    # Review of 2026-10-13: a hand edit during the review reached the Planner, but the next
    # round built from the copy held in planned_authoring, so the AI author never saw it.
    from agents import planned_authoring

    session = _new_question_branch(bank)
    held = ("GOAL: expand a square", ["Italian"])
    assert planned_authoring._plan_edited_by_hand(session, NEW_PATH, *held) == held, "no file: the held plan"
    commit_plan(session, NEW_PATH, "GOAL: expand a square\n", "Planner: plan finalized")
    assert planned_authoring._plan_edited_by_hand(session, NEW_PATH, *held) == held, "unchanged: the held plan"
    commit_plan(session, NEW_PATH, "GOAL: expand a cube\n\nADDITIONAL LANGUAGES: (none)\n", "Plan edited by hand")
    plan, languages = planned_authoring._plan_edited_by_hand(session, NEW_PATH, *held)
    assert plan == "GOAL: expand a cube" and languages == []


class _RecordingReviewer:
    """A review Planner that pauses on its opening turn and keeps what it was sent."""

    def __init__(self):
        self.calls = []

    def generate(self, **kwargs):
        from tests.conftest import FakeResponse
        self.calls.append(kwargs)
        kwargs["tool_executor"]("submit_review_decision", {"decision": "PAUSE", "keep_draft": True})
        return FakeResponse(text="Paused.", agent_label="planner")


def test_the_review_after_a_hand_edit_judges_against_the_edited_plan(bank, monkeypatch):
    """
    Second review of 2026-10-13: round 2 built from the hand-edited file, but review 2's
    Planner was seeded with the session history, whose last "plan locked" entry was still
    the old plan, and its resync started from the file: it never heard of the edit.
    Adopting the file now records it as the locked plan, on the branch, with the
    reference files the last lock named.
    """
    from agents import planned_authoring
    from agents.planning_session import PLAN_LOCKED_LABEL, run_review_conversation
    from agents.question_metadata import (
        MetadataEntry, append_entry, entries_since, latest_entry_body, latest_entry_recommended_files,
        next_sequence,
    )
    from agents.question_bank import session_baseline_sequence

    monkeypatch.setattr("builtins.input", lambda prompt="": (_ for _ in ()).throw(AssertionError("no input")))
    session = _new_question_branch(bank)
    _, metadata, _ = read_session_files(session, NEW_PATH)
    metadata = append_entry(metadata, MetadataEntry(
        sequence=next_sequence(metadata), agent="planner", round_label=PLAN_LOCKED_LABEL,
        body="GOAL: expand a square", recommended_files=["sheets/expansions.md"],
    ))
    commit_progress(session, NEW_PATH, "", "Planner: plan finalized", metadata_content=metadata,
                    plan_content="GOAL: expand a square\n")
    commit_plan(session, NEW_PATH, "GOAL: expand a cube\n", "Plan edited by hand")

    plan, _languages = planned_authoring._plan_edited_by_hand(session, NEW_PATH, "GOAL: expand a square", [])
    assert plan == "GOAL: expand a cube"

    _, metadata, _ = read_session_files(session, NEW_PATH)
    history = entries_since(metadata, session_baseline_sequence(session, NEW_PATH))
    assert latest_entry_body(history, "planner", PLAN_LOCKED_LABEL) == "GOAL: expand a cube"
    assert latest_entry_recommended_files(metadata, "planner", PLAN_LOCKED_LABEL) == ["sheets/expansions.md"]

    reviewer = _RecordingReviewer()
    run_review_conversation(session, NEW_PATH, reviewer, result_summary="All checks passed.")
    seed = reviewer.calls[0]["system_prompt_tail"]
    assert seed.rindex("GOAL: expand a cube") > seed.rindex("GOAL: expand a square"),         "the review's history ends on the plan as the user edited it"
