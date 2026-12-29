"""
agents/concierge.py.

WHAT THESE TEST, AND WHAT THEY DELIBERATELY DON'T:
Concierge's four decisions became typed tool calls on 2026-07-31, and this
file was rewritten with them. The old version was mostly assertions that
particular sentences appeared in the system prompt — which the rewire
retrospective (PROJECT_LOG.md, 2026-07-31) named as a specific trap: tests
that assert wording break on every rewrite while catching nothing, and a
test asserting the OLD wording is worse than no test at all.

So the rule here: test the CONTRACT (a tool exists, takes these arguments,
produces this structure, degrades this way) rather than the prose. Where a
prompt-presence check survives, it's because the thing it pins is a
durable, live-hardened instruction with no structural equivalent — and it
matches on a short, meaning-bearing phrase rather than a whole sentence.
"""

import json

import pytest

from agents.concierge import (
    SOURCES_HEADING, IssueActionSummary, ParsedIssueAction, ParsedIssueEdit, build_concierge_system_prompt,
    build_concierge_tools, build_tool_executor,
)
from agents.question_banks import list_known_banks
from agents.session import current_session
from tests.conftest import write_gitsync_question, write_question

QUESTION = "<quiz><question type='stack'><name><text>T</text></name></question></quiz>"


def _tool(name):
    for tool in build_concierge_tools():
        if tool["name"] == name:
            return tool
    raise AssertionError(f"no such tool: {name}")


def _bank_name():
    return list_known_banks()[0].name


def _configure_gitsync_bank(bank):
    """
    Point question_banks.json (already sandboxed by the autouse
    no_real_question_banks_config fixture) at a single bank named
    "Gitsync Bank", at `bank`'s path, with layout="gitsync" — the setup
    every gitsync-layout Concierge-tool test below shares. Caller still
    writes the bank's own content (e.g. via write_gitsync_question)
    separately.
    """
    import agents.question_banks as question_banks

    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Gitsync Bank", "path": bank, "layout": "gitsync"}], f)


def _prompt():
    """
    The system prompt as one line, so a presence check matches a phrase the
    prompt wraps across a line break.

    Learned immediately, 2026-07-31: trimming the prompt reflowed
    "nothing to preview" onto two lines and a raw `in` check failed on
    wording that was still perfectly present. A test that breaks on
    re-wrapping is the brittleness this file's own docstring warns about —
    every check below is about MEANING being present, never layout.
    """
    return " ".join(build_concierge_system_prompt().split())


# --------------------------------------------------------------------------
# The bank name: a scar that became a schema
# --------------------------------------------------------------------------

def test_bank_name_is_an_enum_of_the_real_configured_banks():
    """
    THE regression test for this project's single most-repeated live
    failure. Twice — 2026-07-22 ("Test bank" -> `BANK: Test`) and
    2026-07-23 ("SRM STACK question bank" -> `BANK: SRM STACK`) — Concierge
    confirmed a bank name correctly in prose and then truncated it while
    typing it into a text block moments later. Both handoffs were rejected
    and had to be retried, and ~30 lines of the old system prompt existed
    purely to plead against it.

    An enum makes the mistake unrepresentable. This asserts the enum is
    really there and really carries the configured names — if someone ever
    loosens it back to a free string, the old bug becomes possible again
    and this fails.
    """
    names = [b.name for b in list_known_banks()]
    for tool_name in ("survey_bank", "create_or_use_issue", "start_work_on_question", "merge_branch_to_main"):
        prop = _tool(tool_name)["input_schema"]["properties"]["bank_name"]
        assert prop["enum"] == names, f"{tool_name} should constrain bank_name to the configured banks"


def test_the_prompt_states_the_bank_list_instead_of_spending_a_tool_call_on_it():
    """
    `list_banks` was 17% of all Concierge tool traffic (88 of 522 real calls
    logged to 2026-07-31) to learn a short static list known before the
    conversation began. It's stated in the prompt now, and is not a tool.
    """
    assert _bank_name() in _prompt()
    assert all(tool["name"] != "list_banks" for tool in build_concierge_tools())


def test_the_prompt_says_a_handoff_happens_only_through_the_tool():
    """
    Live 2026-09-02: the Concierge told the user work on a question had
    started without ever calling start_work_on_question, so nothing started.
    """
    assert "A handoff happens only through `start_new_question`, `start_work_on_question`" in " ".join(_prompt().split())


# --------------------------------------------------------------------------
# Batching, enforced rather than requested
# --------------------------------------------------------------------------

def test_one_tool_returns_questions_sessions_and_issues_together():
    """
    Measured 2026-07-22: deciding list_question_files/list_open_issues/
    list_unfinished_sessions one at a time cost ~3x the round-trips needed,
    and the prompt spent 17 lines asking for them to be batched. Those three
    were 49% of all logged tool traffic and were nearly always wanted
    together, so they are now a single call and the plea is deleted.
    """
    assert _tool("survey_bank")
    for replaced in ("list_question_files", "list_unfinished_sessions", "list_open_issues"):
        assert all(tool["name"] != replaced for tool in build_concierge_tools())


def test_survey_bank_finds_real_questions_in_a_gitsync_bank(monkeypatch, bank):
    """
    Live-test crash, 2026-08-28: survey_bank() resolved a bank's path but
    never its layout, so a gitsync bank (questions live under top/, not
    questions/) always came back reporting "(none yet)" — confirmed live,
    against a real, populated bank. Every question-content tool needs the
    bank's layout, not just its path — see _resolved_bank()'s docstring.

    list_unfinished_sessions/list_open_issues/prune_stale_worktrees are
    faked out here purely because they need a real GitHub remote (`gh pr
    list` etc.), which the `bank` fixture's local-only origin isn't — same
    "not what this test is actually checking" reasoning as this file's
    other gh-touching fakes. list_question_files is left real: that's the
    one this regression is actually about.
    """
    import agents.concierge as concierge

    monkeypatch.setattr(concierge, "list_unfinished_sessions", lambda **k: [])
    monkeypatch.setattr(concierge, "list_open_issues", lambda **k: [])
    monkeypatch.setattr(concierge, "prune_stale_worktrees", lambda **k: [])

    write_gitsync_question(bank, "Modelling/q.xml", "<quiz/>")
    _configure_gitsync_bank(bank)

    execute, _ = build_tool_executor()
    result = execute("survey_bank", {"bank_name": "Gitsync Bank"})

    assert "Modelling/q.xml" in result
    assert "(none yet)" not in result


def test_survey_bank_says_what_a_draft_changes_not_everything_on_its_branch(monkeypatch, bank):
    """A tester, 2026-12-29: a draft of four questions was told as ten, "six of them not mine": the branch holds the bank."""
    import agents.concierge as concierge
    from agents.question_bank import UnfinishedSession
    draft = UnfinishedSession("question-edit/x", "New", "url", ["algebra/old.xml", "algebra/new.xml"])
    monkeypatch.setattr(concierge, "list_unfinished_sessions", lambda **k: [draft])
    monkeypatch.setattr(concierge, "questions_changed_on_branch", lambda *a, **k: ["algebra/new.xml"])
    monkeypatch.setattr(concierge, "list_open_issues", lambda **k: [])
    monkeypatch.setattr(concierge, "prune_stale_worktrees", lambda **k: [])
    write_gitsync_question(bank, "algebra/old.xml", QUESTION)
    _configure_gitsync_bank(bank)
    said = build_tool_executor()[0]("survey_bank", {"bank_name": "Gitsync Bank"})
    assert "questions=['algebra/new.xml']" in said


def test_read_question_file_finds_a_gitsync_questions_content(bank):
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    _configure_gitsync_bank(bank)

    execute, _ = build_tool_executor()
    result = execute("read_question_file", {"bank_name": "Gitsync Bank", "relative_path": "Modelling/q.xml"})

    assert result == QUESTION


def test_read_question_metadata_and_description_find_gitsync_content(bank):
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    write_gitsync_question(bank, "Modelling/q.md", "old history")
    write_gitsync_question(bank, "Modelling/q.plan.md", "current description")
    _configure_gitsync_bank(bank)

    execute, _ = build_tool_executor()
    metadata = execute("read_question_metadata", {"bank_name": "Gitsync Bank", "relative_path": "Modelling/q.xml"})
    description = execute(
        "read_question_description", {"bank_name": "Gitsync Bank", "relative_path": "Modelling/q.xml"},
    )

    assert metadata == "old history"
    assert description == "current description"


def test_preview_question_succeeds_for_a_gitsync_question(bank):
    """
    Same regression as survey_bank — preview_question() goes through its
    own helper (_preview_question), not the same code path, so this isn't
    covered just by testing read_question_file above.
    """
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    _configure_gitsync_bank(bank)

    execute, _ = build_tool_executor()
    result = execute("preview_question", {"bank_name": "Gitsync Bank", "relative_path": "Modelling/q.xml"})

    assert not result.startswith("Error:")


def test_preview_question_puts_the_bank_name_on_the_record(bank, monkeypatch):
    """2026-09-29: the UI's editor saves an edit of a previewed question by
    finding or making a branch in the question's bank — a preview record
    without the bank's name left it nowhere to save."""
    import agents.concierge as concierge
    emitted = []
    monkeypatch.setattr(concierge, "emit", lambda *args, **kwargs: emitted.append((args, kwargs)))
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    _configure_gitsync_bank(bank)

    execute, _ = build_tool_executor()
    execute("preview_question", {"bank_name": "Gitsync Bank", "relative_path": "Modelling/q.xml"})

    previews = [kwargs for args, kwargs in emitted if args[1] == "question_preview"]
    assert previews and previews[0]["bank_name"] == "Gitsync Bank"


def _push_question_on_branch(bank, branch, relative_path, content):
    """A branch on origin holding a question that main doesn't have: a new question mid-session."""
    import os
    from tests.conftest import _git
    _git(["checkout", "-b", branch], cwd=bank)
    full = os.path.join(bank, "questions", relative_path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    _git(["add", "."], cwd=bank)
    _git(["commit", "-m", "draft"], cwd=bank)
    _git(["push", "origin", branch], cwd=bank)
    _git(["checkout", "main"], cwd=bank)


def _configure_native_bank(bank):
    """question_banks.json naming `bank` as the one native-layout bank, "Native Bank"."""
    import agents.question_banks as question_banks
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Native Bank", "path": bank}], f)
    return "Native Bank"


def _previews(monkeypatch):
    import agents.concierge as concierge
    emitted = []
    monkeypatch.setattr(concierge, "emit", lambda *args, **kwargs: emitted.append((args, kwargs)))
    return lambda: [kwargs for args, kwargs in emitted if args[1] == "question_preview"]


def _open_branches(monkeypatch, branches):
    from agents.question_bank import UnfinishedSession
    monkeypatch.setattr("agents.concierge.list_unfinished_sessions", lambda bank_root=None, layout="native": [
        UnfinishedSession(branch_name=b, title="t", pr_url="u", relative_paths=[]) for b in branches])
    monkeypatch.setattr("agents.concierge.questions_changed_on_branch",
                        lambda branch, bank_root=None, layout="native": ["algebra/new_q/new_q.xml"])


def test_preview_question_shows_an_unmerged_branch_when_asked(bank, monkeypatch):
    """Issue #26: a question mid-session could only be previewed once merged, since the
    preview read the default branch alone."""
    previews = _previews(monkeypatch)
    _push_question_on_branch(bank, "q/new-q", "algebra/new_q/new_q.xml", QUESTION)
    execute, _ = build_tool_executor()

    result = execute("preview_question", {"bank_name": _configure_native_bank(bank), "relative_path": "algebra/new_q/new_q.xml",
                                          "branch_name": "q/new-q"})

    assert not result.startswith("Error:") and "q/new-q" in result
    assert previews()[-1]["xml"] == QUESTION and previews()[-1]["branch_name"] == "q/new-q"


def test_preview_question_finds_the_one_open_branch_of_a_question_not_in_the_bank_yet(bank, monkeypatch):
    previews = _previews(monkeypatch)
    _push_question_on_branch(bank, "q/new-q", "algebra/new_q/new_q.xml", QUESTION)
    _open_branches(monkeypatch, ["q/new-q"])
    execute, _ = build_tool_executor()

    result = execute("preview_question", {"bank_name": _configure_native_bank(bank), "relative_path": "algebra/new_q/new_q.xml"})

    assert not result.startswith("Error:")
    assert previews()[-1]["branch_name"] == "q/new-q" and previews()[-1]["xml"] == QUESTION


def test_preview_question_asks_which_when_a_new_question_has_several_open_branches(bank, monkeypatch):
    previews = _previews(monkeypatch)
    _open_branches(monkeypatch, ["q/a", "q/b"])
    execute, _ = build_tool_executor()

    result = execute("preview_question", {"bank_name": _configure_native_bank(bank), "relative_path": "algebra/new_q/new_q.xml"})

    assert result.startswith("Error:") and "q/a, q/b" in result and "ask the user" in result
    assert previews() == []


def test_preview_question_of_the_bank_version_carries_no_branch(bank, monkeypatch):
    previews = _previews(monkeypatch)
    write_question(bank, "algebra/q/q.xml", QUESTION)
    execute, _ = build_tool_executor()

    execute("preview_question", {"bank_name": _configure_native_bank(bank), "relative_path": "algebra/q/q.xml"})

    assert previews()[-1]["branch_name"] is None


def test_export_to_moodle_reads_a_gitsync_questions_real_content(monkeypatch, bank):
    """
    export_to_moodle() goes through its own helper (_export_to_moodle) too
    — faking export_for_moodle() itself just keeps this test from writing
    a real file into this project's own moodle_exports/ directory; what's
    actually being checked is that the XML handed to it came from the
    right place.
    """
    import agents.concierge as concierge

    captured = {}
    monkeypatch.setattr(
        concierge, "export_for_moodle",
        lambda relative_path, xml: captured.update(relative_path=relative_path, xml=xml) or object(),
    )
    monkeypatch.setattr(concierge, "describe_export", lambda export: "described")

    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    _configure_gitsync_bank(bank)

    execute, _ = build_tool_executor()
    result = execute("export_to_moodle", {"bank_name": "Gitsync Bank", "relative_path": "Modelling/q.xml"})

    assert captured["xml"] == QUESTION
    assert not result.startswith("Error:")
    # And the chat gets a Download for Moodle button for it (2026-12-28: it was a path on the server).
    record = [r for r in current_session().events.records_from() if r["event"] == "moodle_file"][-1]
    assert record["paths"] == ["Modelling/q.xml"]


def test_a_category_or_the_whole_bank_is_offered_for_moodle_as_one_download(bank):
    write_question(bank, "algebra/a/a.xml", QUESTION)
    write_question(bank, "calculus/b/b.xml", QUESTION)
    name = _configure_native_bank(bank)
    execute, _ = build_tool_executor()
    assert "1 question of “algebra”" in execute("export_to_moodle", {"bank_name": name, "category": "algebra"})
    assert "All 2 questions" in execute("export_to_moodle", {"bank_name": name, "category": ""})
    assert execute("export_to_moodle", {"bank_name": name, "category": "geometry"}).startswith("Error:")


def test_two_questions_for_moodle_are_one_file_and_a_draft_can_be_one_too(bank, monkeypatch):
    """Regression, 2026-12-28: a blind tester who asked for two questions got two buttons, two files."""
    import agents.concierge as concierge

    write_question(bank, "algebra/a/a.xml", QUESTION)
    write_question(bank, "calculus/b/b.xml", QUESTION)
    name = _configure_native_bank(bank)
    execute, _ = build_tool_executor()
    both = ["algebra/a/a.xml", "calculus/b/b.xml"]
    execute("export_to_moodle", {"bank_name": name, "relative_paths": both})
    files = [r for r in current_session().events.records_from() if r["event"] == "moodle_file"]
    assert [r["paths"] for r in files] == [both]
    assert "algebra/no/no.xml" in execute("export_to_moodle", {"bank_name": name, "relative_paths": ["algebra/no/no.xml"]})

    monkeypatch.setattr(concierge, "read_question_file_on_branch", lambda path, branch, **where: QUESTION)
    monkeypatch.setattr(concierge, "export_for_moodle", lambda path, xml: object())
    monkeypatch.setattr(concierge, "describe_export", lambda export: "described")
    execute("export_to_moodle", {"bank_name": name, "relative_path": "algebra/new/new.xml", "branch_name": "edit/new"})
    last = [r for r in current_session().events.records_from() if r["event"] == "moodle_file"][-1]
    assert last["branch"] == "edit/new"


# --------------------------------------------------------------------------
# The Guide's merge: a road into the bank like Add to bank (agents/own_tests.py)
# --------------------------------------------------------------------------

def _branch_to_merge(bank):
    """
    A branch with a changed question, a new one, and an unchanged one whose
    log alone changed: the first two are new versions to check, the third is
    the bank's own version.
    """
    import os
    from tests.conftest import _git
    write_question(bank, "algebra/changed/changed.xml", QUESTION)
    write_question(bank, "algebra/same/same.xml", QUESTION)
    _git(["checkout", "-b", "q/to-merge"], cwd=bank)
    for path, text in (("algebra/changed/changed.xml", QUESTION + "<!-- v2 -->"),
                       ("algebra/new/new.xml", QUESTION + "<!-- new -->"),
                       ("algebra/same/same_logs.md", "## Entry 1 — concierge\n\nReserved.\n")):
        full = os.path.join(bank, "questions", path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
    _git(["add", "."], cwd=bank)
    _git(["commit", "-m", "draft"], cwd=bank)
    _git(["push", "origin", "q/to-merge"], cwd=bank)
    _git(["checkout", "main"], cwd=bank)
    return _configure_native_bank(bank)


def _merging(monkeypatch, check):
    """The STACK check stood in by `check`, and the merge itself recorded instead of run (it calls GitHub)."""
    import agents.concierge as concierge
    from agents import editor_store
    merged = []
    monkeypatch.setattr(editor_store, "StackApiClient", lambda: check)
    monkeypatch.setattr(concierge, "merge_branch_to_main", lambda branch, bank_root=None: merged.append(branch))
    return merged


def test_the_guides_merge_refuses_a_question_whose_own_tests_fail_unless_asked_anyway(bank, monkeypatch):
    """
    Found writing the documentation (2026-11-04): asked in the chat, the
    Guide merged a draft with no STACK check and none of its own tests, the
    one road into the bank that skipped them.
    """
    from tests.test_own_tests import MARK, Check
    name = _branch_to_merge(bank)
    check = Check(observations=[MARK])
    merged = _merging(monkeypatch, check)
    execute, _ = build_tool_executor()

    refused = execute("merge_branch_to_main", {"bank_name": name, "branch_name": "q/to-merge"})

    assert refused.startswith("Error: not merged.") and "add_anyway" in refused
    assert "algebra/changed/changed.xml: Test 2" in refused and "algebra/new/new.xml: Test 2" in refused
    assert sorted(check.seen) == sorted([QUESTION + "<!-- v2 -->", QUESTION + "<!-- new -->"]), \
        "the question whose log alone changed is the bank's own version: nothing new to check"
    assert merged == []

    anyway = execute("merge_branch_to_main", {"bank_name": name, "branch_name": "q/to-merge", "add_anyway": True})

    assert not anyway.startswith("Error:") and merged == ["q/to-merge"]
    assert len(check.seen) == 2, "the person's own act: not checked again"


def test_the_guides_merge_goes_ahead_when_all_pass_and_not_while_stack_is_down(bank, monkeypatch):
    from tests.test_own_tests import Check
    name = _branch_to_merge(bank)
    execute, _ = build_tool_executor()

    merged = _merging(monkeypatch, Check(down=True))
    down = execute("merge_branch_to_main", {"bank_name": name, "branch_name": "q/to-merge"})
    assert down.startswith("Error: STACK isn't answering") and merged == []

    merged = _merging(monkeypatch, Check())
    assert not execute("merge_branch_to_main", {"bank_name": name, "branch_name": "q/to-merge"}).startswith("Error:")
    assert merged == ["q/to-merge"]


def test_the_guides_merge_offers_add_anyway():
    properties = _tool("merge_branch_to_main")["input_schema"]["properties"]
    assert properties["add_anyway"]["type"] == "boolean"
    assert "own tests fail" in properties["add_anyway"]["description"]


# --------------------------------------------------------------------------
# The two session-ending tools
# --------------------------------------------------------------------------

def test_start_work_on_question_records_a_resume_decision(monkeypatch):
    """
    Every handoff is a resume — branches are reserved eagerly when the issue
    is filed (2026-07-18), so by the time work starts the branch exists even
    for a conceptually brand-new question.
    """
    monkeypatch.setattr("agents.concierge.branch_exists_on_origin", lambda branch, bank_root=None: True)
    execute, outcome = build_tool_executor()
    assert outcome.decision is None

    execute("start_work_on_question", {
        "bank_name": _bank_name(),
        "relative_path": "algebra/quadratics/quadratics.xml",
        "resume_branch": "question-edit/abc123",
    })

    assert outcome.decision is not None
    assert outcome.decision.mode == "EDIT"
    assert outcome.decision.relative_path == "algebra/quadratics/quadratics.xml"
    assert outcome.decision.resume_branch == "question-edit/abc123"
    assert outcome.decision.bank_name == _bank_name()
    assert outcome.decision.user_language == ""  # not given: the Planner gets no language line


def test_start_work_on_question_carries_the_users_language(monkeypatch):
    """Round of 2026-10-12: the Planner opened in English to an Italian teacher."""
    monkeypatch.setattr("agents.concierge.branch_exists_on_origin", lambda branch, bank_root=None: True)
    execute, outcome = build_tool_executor()
    execute("start_work_on_question", {
        "bank_name": _bank_name(), "relative_path": "a/b/b.xml", "resume_branch": "question-edit/abc123",
        "user_language": "Italian",
    })
    assert outcome.decision.user_language == "Italian"


@pytest.mark.parametrize("open_branches, hint", [
    (["question-edit/new-question-20261012_222658-3e9e1e"],
     "is 'question-edit/new-question-20261012_222658-3e9e1e': call again with exactly that name"),
    ([], "has no open branch: reserve one with create_or_use_issue"),
], ids=["one-open-branch", "none-open"])
def test_an_invented_resume_branch_is_refused_and_the_real_one_named(monkeypatch, open_branches, hint):
    """Regression (round of 2026-10-12): the Concierge handed off to 'q/129/...', which didn't
    exist, and the sitting crashed at the Planner's fetch."""
    from agents.question_bank import UnfinishedSession

    monkeypatch.setattr("agents.concierge.branch_exists_on_origin", lambda branch, bank_root=None: False)
    monkeypatch.setattr("agents.concierge.list_unfinished_sessions", lambda bank_root=None, layout="native": [
        UnfinishedSession(branch_name=b, title="t", pr_url="u", relative_paths=[]) for b in open_branches])
    monkeypatch.setattr("agents.concierge.questions_changed_on_branch",
                        lambda branch, bank_root=None, layout="native": ["calculus/cubic/cubic.xml"])
    execute, outcome = build_tool_executor()

    result = execute("start_work_on_question", {
        "bank_name": _bank_name(), "relative_path": "calculus/cubic/cubic.xml",
        "resume_branch": "q/129/cubic_stat_pt_classify/20260322-231250-3e9e1e",
    })

    assert outcome.decision is None
    assert result.startswith("Error: there is no branch 'q/129/")
    assert hint in result


def test_finish_session_records_that_the_sitting_is_over():
    execute, outcome = build_tool_executor()
    assert outcome.finished is False
    execute("finish_session", {})
    assert outcome.finished is True


def test_finish_session_needs_no_bank():
    """
    It's the one tool that isn't bank-scoped: ending the sitting isn't an
    operation on any particular bank, so it must not be routed through the
    bank resolution every other tool starts with.
    """
    execute, _ = build_tool_executor()
    assert not execute("finish_session", {}).startswith("Error:")


# --------------------------------------------------------------------------
# The two action tools hand typed values to the orchestration layer
# --------------------------------------------------------------------------

def test_create_or_use_issue_assembles_branches_from_two_flat_path_lists():
    """
    The schema keeps NEW and EDIT paths as two separate arrays of plain
    strings rather than one array of {mode, path} objects: a nested shape
    buys a large model almost nothing and costs a small one real
    reliability, and this project's rule is that the schema is dictated by
    the weakest model it intends to support. The (mode, path) tuples the
    orchestration layer wants are assembled here instead.
    """
    captured = {}

    def fake_execute(parsed: ParsedIssueAction) -> str:
        captured["parsed"] = parsed
        return "created"

    execute, _ = build_tool_executor(execute_issue_action=fake_execute)
    result = execute("create_or_use_issue", {
        "bank_name": _bank_name(),
        "action": "CREATE_NEW",
        "issue_title": "Author eigenvalue questions",
        "issue_body": "Done when both exist and are merged.",
        "new_question_paths": ["linear-algebra/eig/eig.xml"],
        "edit_question_paths": ["algebra/quadratics/quadratics.xml"],
    })

    assert result == "created"
    parsed = captured["parsed"]
    assert parsed.action == "CREATE_NEW"
    assert parsed.branches == [
        ("NEW", "linear-algebra/eig/eig.xml"),
        ("EDIT", "algebra/quadratics/quadratics.xml"),
    ]
    assert parsed.issue_title == "Author eigenvalue questions"


def test_create_or_use_issue_passes_issue_numbers_on_as_text():
    """
    The tool takes integers (a number is a number), but
    agents/planned_authoring.py's own parser accepts the "#46"-or-"46"
    string form it has always taken. Normalizing here keeps this change
    confined to how Concierge speaks, rather than reaching into that
    module's validation.
    """
    captured = {}
    execute, _ = build_tool_executor(execute_issue_action=lambda p: captured.setdefault("p", p) and "" or "")
    execute("create_or_use_issue", {
        "bank_name": _bank_name(),
        "action": "USE_EXISTING",
        "issue_number": 46,
        "parent_issue_number": 12,
        "new_question_paths": ["algebra/x/x.xml"],
        "closes_on_merge": True,
    })
    parsed = captured["p"]
    assert parsed.issue_number == "46"
    assert parsed.issue_parent == "12"
    assert parsed.closes_on_merge is True


def test_edit_issue_only_carries_what_was_actually_asked_for():
    """
    Every field defaults to "no change", so an edit that only closes an
    issue doesn't also blank its title and body.
    """
    captured = {}

    def fake_edit(parsed: ParsedIssueEdit) -> str:
        captured["parsed"] = parsed
        return "edited"

    execute, _ = build_tool_executor(execute_issue_edit=fake_edit)
    execute("edit_issue", {"bank_name": _bank_name(), "issue_number": 46, "state": "closed", "close_reason": "completed"})

    parsed = captured["parsed"]
    assert parsed.issue_number == "46"
    assert parsed.state == "CLOSED"
    assert parsed.close_reason == "completed"
    assert parsed.title == ""
    assert parsed.body == ""
    assert parsed.comment == ""
    assert parsed.remove_parent is False


def test_action_tools_say_so_plainly_when_no_executor_was_supplied():
    """
    Concierge never performs a repo write itself — the orchestration layer
    passes its writers in. A caller that supplies neither (a read-only
    probe) must get a clear refusal rather than a crash or, worse, silence
    that reads as success.
    """
    execute, _ = build_tool_executor()
    assert execute("create_or_use_issue", {"bank_name": _bank_name(), "action": "CREATE_NEW"}).startswith("Error:")
    assert execute("edit_issue", {"bank_name": _bank_name(), "issue_number": 1}).startswith("Error:")


# --------------------------------------------------------------------------
# start_now: the handoff in the same call as the reservation (round of 2026-10-12)
# --------------------------------------------------------------------------
#
# The Concierge reserved the branch the user had asked for, then stopped on
# "say when you want to start work on it" — one confirmation too many.

RESERVED_TEXT = "Using existing issue #7.\n- EDIT 'geo/rot/rot.xml' — branch question-edit/rot-1 created and reserved"


def _reserving(reserved):
    """An execute_issue_action that reports these (branch, path) pairs as created, like the real one."""
    return lambda parsed: IssueActionSummary(RESERVED_TEXT, reserved=reserved, issue_number=7)


def _use_existing(**extra):
    return {"bank_name": _bank_name(), "action": "USE_EXISTING", "issue_number": 7,
            "edit_question_paths": ["geo/rot/rot.xml"], **extra}


def test_start_now_with_one_reserved_branch_hands_off_in_the_same_call():
    execute, outcome = build_tool_executor(execute_issue_action=_reserving([("question-edit/rot-1", "geo/rot/rot.xml")]))

    result = execute("create_or_use_issue", _use_existing(start_now=True, user_language="Italian"))

    assert outcome.decision is not None and outcome.decided()
    assert outcome.decision.mode == "EDIT"
    assert outcome.decision.resume_branch == "question-edit/rot-1"
    assert outcome.decision.relative_path == "geo/rot/rot.xml"
    assert outcome.decision.bank_name == _bank_name()
    assert outcome.decision.user_language == "Italian"
    assert result.startswith(RESERVED_TEXT)  # the reservation summary, unchanged, then the handoff
    assert "Handing off work on 'geo/rot/rot.xml' now" in result


@pytest.mark.parametrize("reserved", [
    [],
    [("question-edit/rot-1", "geo/rot/rot.xml"), ("question-edit/tri-1", "geo/tri/tri.xml")],
], ids=["skipped-or-failed", "several"])
def test_start_now_without_exactly_one_reserved_branch_starts_nothing(reserved):
    execute, outcome = build_tool_executor(execute_issue_action=_reserving(reserved))
    result = execute("create_or_use_issue", _use_existing(start_now=True))
    assert outcome.decision is None
    assert "Nothing was started" in result


def test_start_now_also_reads_a_plain_text_result_as_nothing_reserved():
    """A caller whose executor returns plain text (no IssueActionSummary) can't be handed off from."""
    execute, outcome = build_tool_executor(execute_issue_action=lambda parsed: "Issue #7 used.")
    execute("create_or_use_issue", _use_existing(start_now=True))
    assert outcome.decision is None


def test_without_start_now_a_reservation_hands_nothing_off():
    execute, outcome = build_tool_executor(execute_issue_action=_reserving([("question-edit/rot-1", "geo/rot/rot.xml")]))
    result = execute("create_or_use_issue", _use_existing())
    assert outcome.decision is None
    assert result == RESERVED_TEXT


# --------------------------------------------------------------------------
# Attachments reach an existing issue too (round of 2026-10-12)
# --------------------------------------------------------------------------
#
# Only a new issue's body used to carry what the person attached; a photo
# sent for an issue that already existed stayed in the chat, out of the
# Planner's sight.

PHOTO = "[image: rotazioni.jpg] Rotate the triangle 90 degrees clockwise"
MATERIAL = "[material: private/ESERCIZI.pdf]"


def _commenting():
    """An execute_issue_edit recording every edit it is asked for."""
    edits = []
    return edits, lambda parsed: edits.append(parsed) or f"Issue #{parsed.issue_number} updated: comment added."


def test_use_existing_posts_the_attachments_as_one_comment():
    edits, edit = _commenting()
    execute, outcome = build_tool_executor(execute_issue_action=_reserving([]), execute_issue_edit=edit)
    outcome.sources.extend([PHOTO, MATERIAL])

    result = execute("create_or_use_issue", _use_existing())

    assert len(edits) == 1
    assert edits[0].issue_number == "7"
    assert edits[0].bank_name == _bank_name()
    assert edits[0].comment.startswith(SOURCES_HEADING)
    assert edits[0].comment.index(PHOTO) < edits[0].comment.index(MATERIAL)
    assert edits[0].title == "" and edits[0].body == "" and edits[0].state == ""  # nothing but the comment
    assert "Issue #7 updated: comment added." in result


def test_the_same_attachments_are_not_posted_twice_but_a_new_one_is():
    edits, edit = _commenting()
    execute, outcome = build_tool_executor(execute_issue_action=_reserving([]), execute_issue_edit=edit)
    outcome.sources.append(PHOTO)

    execute("create_or_use_issue", _use_existing())
    execute("create_or_use_issue", _use_existing())
    outcome.sources.append(MATERIAL)
    execute("create_or_use_issue", _use_existing())

    assert len(edits) == 2
    assert PHOTO not in edits[1].comment and MATERIAL in edits[1].comment


def test_a_later_concierge_stretch_sharing_the_record_does_not_post_again():
    """The sitting passes one posted_sources dict to every stretch (agents/planned_authoring.py)."""
    edits, edit = _commenting()
    posted = {}
    for _stretch in range(2):
        execute, outcome = build_tool_executor(_reserving([]), edit, posted)
        outcome.sources.append(PHOTO)
        execute("create_or_use_issue", _use_existing())
    assert len(edits) == 1


def test_attachments_in_a_new_issues_body_are_not_commented_again_on_it():
    edits, edit = _commenting()
    filed = []
    execute, outcome = build_tool_executor(
        execute_issue_action=lambda parsed: filed.append(parsed) or IssueActionSummary("Issue #7 created.", issue_number=7),
        execute_issue_edit=edit,
    )
    outcome.sources.append(PHOTO)

    execute("create_or_use_issue", {"bank_name": _bank_name(), "action": "CREATE_NEW", "issue_title": "Rotation",
                                    "issue_body": "From the photo."})
    execute("create_or_use_issue", _use_existing())

    assert PHOTO in filed[0].issue_body
    assert edits == []


@pytest.mark.parametrize("sources, issue_result", [
    ([], RESERVED_TEXT),  # nothing attached
    ([PHOTO], "Error: ISSUE_NUMBER ('x') isn't a valid issue number — nothing was created."),
], ids=["no-attachments", "issue-action-failed"])
def test_no_comment_without_attachments_or_after_a_failed_issue_action(sources, issue_result):
    edits, edit = _commenting()
    execute, outcome = build_tool_executor(execute_issue_action=lambda parsed: issue_result, execute_issue_edit=edit)
    outcome.sources.extend(sources)
    assert execute("create_or_use_issue", _use_existing()) == issue_result
    assert edits == []


def test_attachments_are_skipped_silently_without_an_issue_editor():
    execute, outcome = build_tool_executor(execute_issue_action=_reserving([]))
    outcome.sources.append(PHOTO)
    assert execute("create_or_use_issue", _use_existing()) == RESERVED_TEXT


# --------------------------------------------------------------------------
# Bad tool input is reported, never raised
# --------------------------------------------------------------------------

def test_missing_bank_name_is_reported_instead_of_crashing():
    """
    Live-test crash, 2026-07-22: `preview_question({})` — no arguments at
    all — raised a raw KeyError that propagated out of the executor and
    killed the whole run, instead of coming back as an "Error: ..." result
    the agent could see and retry. The enum makes a WRONG name
    unrepresentable; this covers the argument being absent entirely.
    """
    execute, _ = build_tool_executor()
    for tool_name in (
        "survey_bank", "preview_question", "read_question_description", "view_issue",
        "list_repo_files", "read_repo_file", "write_repo_file", "delete_repo_file",
        "create_repo_branch", "delete_repo_branch", "merge_branch_to_main",
        "create_or_use_issue", "start_work_on_question",
    ):
        result = execute(tool_name, {})
        assert result.startswith("Error:"), f"{tool_name} should report a missing bank_name, got: {result!r}"


@pytest.mark.parametrize("tool_name", [
    "read_question_description", "read_question_file", "read_question_metadata",
    "preview_question", "export_to_moodle", "read_repo_file", "write_repo_file", "delete_repo_file",
])
def test_missing_relative_path_is_reported_instead_of_crashing(tool_name):
    execute, _ = build_tool_executor()
    result = execute(tool_name, {"bank_name": _bank_name()})
    assert result.startswith("Error:"), f"{tool_name} should report a missing relative_path, got: {result!r}"


@pytest.mark.parametrize("tool_name", ["create_repo_branch", "delete_repo_branch", "merge_branch_to_main"])
def test_missing_branch_name_is_reported_instead_of_crashing(tool_name):
    execute, _ = build_tool_executor()
    result = execute(tool_name, {"bank_name": _bank_name()})
    assert result.startswith("Error:"), f"{tool_name} should report a missing branch_name, got: {result!r}"


def test_missing_issue_number_is_reported_instead_of_crashing():
    execute, _ = build_tool_executor()
    assert execute("view_issue", {"bank_name": _bank_name()}).startswith("Error:")


def test_start_work_on_question_needs_a_branch_to_resume():
    """
    A handoff with no branch is not a handoff — it must be reported back,
    not recorded as a decision the orchestration layer would then act on.
    """
    execute, outcome = build_tool_executor()
    result = execute("start_work_on_question", {"bank_name": _bank_name(), "relative_path": "a/b/b.xml"})
    assert result.startswith("Error:")
    assert outcome.decision is None


def test_an_unknown_tool_name_is_reported_instead_of_crashing():
    execute, _ = build_tool_executor()
    assert execute("no_such_tool", {"bank_name": _bank_name()}).startswith("Error:")


# --------------------------------------------------------------------------
# The few prompt instructions with no structural equivalent
# --------------------------------------------------------------------------

def test_prompt_grants_full_repo_admin_power_and_gates_it_on_an_explicit_request():
    """
    Michele's explicit ask (2026-07-23): full admin power over a bank's
    repo, with exactly one restriction — never proactive, only on the
    user's current explicit say-so. That gate is prompt-level trust by
    design, the same model as Planner's own APPROVE before a merge; there
    is no code check behind it, so this presence test is the only thing
    standing between the instruction and a silent deletion.
    """
    prompt = _prompt()
    assert "Full repo admin power" in prompt
    assert "CURRENT message" in prompt
    names = [tool["name"] for tool in build_concierge_tools()]
    for admin_tool in ("write_repo_file", "delete_repo_file", "create_repo_branch",
                       "delete_repo_branch", "merge_branch_to_main"):
        assert admin_tool in names


def test_prompt_creates_no_issue_or_branch_unasked():
    """
    Michele, 2026-09-29: "I don't want to create new branches/PRs unless the
    user specifies it." Just selecting questions in the dev UI had left one
    bank with four issues and three PRs nobody asked for. Prompt-level, like
    the admin gate above, so this presence test is the guard.
    """
    prompt = _prompt()
    assert "Nothing is created until the user asks for it." in prompt
    assert "selecting it in the interface, is not asking" in prompt


def test_prompt_keeps_the_moodle_export_honest():
    """
    A standing constraint, not a preference (see CLAUDE.md): this project
    holds no Moodle credentials and cannot push. Concierge must not imply
    the question ended up in Moodle.
    """
    assert "does not put anything into Moodle" in _prompt()


def test_prompt_warns_that_a_just_reserved_question_has_nothing_to_preview():
    """
    Live-test crash, 2026-07-22: Concierge tried to preview a question whose
    branch had only just been reserved, which has nothing on the default
    branch to render yet.
    """
    assert "nothing to preview" in _prompt()


def test_handoff_tells_concierge_the_branch_name_cannot_be_derived():
    """
    Live-test crash, 2026-08-01. Concierge filed issue #76 and reserved its
    branch correctly, then handed off with
    "76-partial-fraction-decomposition-distinct-linear-factors" — GitHub's
    issue-branch convention, built from the issue number and title. The real
    branch was "question-edit/new-question-20260801_005143-f6ad2c"; the
    handoff's `git fetch origin <branch>` failed and took the entire sitting
    down with it, including its unwritten usage log.

    Nothing structural can catch this: every string is a syntactically valid
    branch name, and the sibling `relative_path` field already carried a
    "copied verbatim" rule while this one — the field whose value is
    genuinely impossible to guess — did not. So the instruction IS the
    defense, and this is what stands between it and a silent deletion.

    Matched on short meaning-bearing fragments with whitespace normalized, so
    re-wrapping the description can't break the test (see this file's header).
    """
    described = " ".join(
        _tool("start_work_on_question")["input_schema"]["properties"]["resume_branch"]["description"].split()
    )
    assert "copied verbatim from a tool result" in described
    # Name the actual failure mode, rather than just asking for care.
    assert "never built from the issue number" in described
    # And say WHY no name can be reconstructed — the part that makes it stick.
    assert "timestamp" in described


def test_prompt_does_not_name_the_downstream_agents():
    """
    DELIBERATE (2026-07-31). Concierge's prompt used to name Author and
    Reviewer to describe the pipeline, so retiring the Reviewer forced an
    edit to a file whose own job hadn't changed — collateral damage in
    someone else's refactor. It now describes the SHAPE of what happens to
    the user's work (planned, built, checked, reviewed, returned) without a
    roster, so the next topology change doesn't touch it.

    Concierge genuinely does not need to know: nothing it decides depends
    on which agents run downstream.
    """
    prompt = _prompt()
    for agent_name in ("Planner", "Author", "Reviewer", "Retriever"):
        assert agent_name not in prompt, f"{agent_name} should not be named in Concierge's prompt"


def test_prompt_is_host_neutral():
    """
    The product direction is repo integration that isn't necessarily GitHub
    (GitLab, Forgejo/Codeberg all have issues, branches and review
    requests). agents/question_bank.py is the single module that knows which
    host's CLI is driven; nothing in Concierge's own prompt should assume
    one.
    """
    prompt = _prompt()
    assert "GitHub" not in prompt
    assert "pull request" not in prompt.lower()


def test_new_question_paths_description_teaches_the_stem_convention():
    """
    Live-test lesson (2026-09-01, first Ghana-bank sitting): asked to reserve
    sixteen questions whose folders were already named, the Concierge passed
    '<folder>/question.xml' and the path normaliser nested every question one
    level too deep — sixteen questions all literally named "question". The
    convention (the FILE'S STEM becomes the folder) was interface knowledge
    nobody had written down, so it lives in the tool description now — along
    with Michele's keep-stems-short rule, added the same day after earlier
    path-length trouble with long names.
    """
    desc = _tool("create_or_use_issue")["input_schema"]["properties"]["new_question_paths"]["description"]
    assert "stem" in desc
    assert "question.xml" in desc
    assert "short" in desc


def test_view_issue_description_says_branches_come_included_and_mean_resume():
    """
    Live-test lesson #2 of the Ghana sittings (2026-09-01, the day after the
    stem-convention one): reading an issue told the Concierge nothing about
    the branches already serving it - the tie lives in PR bodies - so it
    offered to reserve a duplicate. Michele's call was structural (option 2):
    view_issue now carries the branches itself, and its description must keep
    saying so, plus what a listed branch means (resume, not re-reserve).
    """
    desc = _tool("view_issue")["description"]
    assert "branches" in desc
    assert "resume" in desc.lower()


def test_view_issue_shows_the_issues_comments(monkeypatch):
    """2026-10-23: a photo attached to an existing issue is a comment; the Concierge saw only the body."""
    import agents.concierge as concierge_module
    monkeypatch.setattr(concierge_module, "view_issue", lambda number, bank_root=None: {
        "number": number, "title": "Unit 8", "state": "OPEN", "body": "Two questions.", "branches": [],
        "comments": [{"author": {"login": "michele"}, "createdAt": "2026-10-23T09:00:00Z", "body": "Use cap3.pdf."}]})
    execute, _ = build_tool_executor()
    result = execute("view_issue", {"bank_name": _bank_name(), "number": 5})
    assert "Two questions.\n\nComments (1):\n- michele, 2026-10-23:\nUse cap3.pdf." in result
    assert "Branches already reserved for this issue:\n(none yet)" in result


# --------------------------------------------------------------------------
# Moving and deleting questions from the chat (issue #31): agents/bank_admin.py,
# as the bank page's Move and Delete. Its own checks are tested in test_bank_admin.py;
# here, the wiring: what the agent is told, and the record the app follows.
# --------------------------------------------------------------------------

def test_the_bank_change_tools_are_offered_and_applying_is_gated_on_an_explicit_request():
    check, apply = _tool("check_bank_change"), _tool("apply_bank_change")
    assert "Read-only" in check["description"]
    assert "Only on an explicit current request" in apply["description"]
    assert "check_bank_change" in apply["description"]
    for tool in (check, apply):
        schema = tool["input_schema"]
        assert schema["properties"]["action"]["enum"] == ["move", "delete"]
        assert schema["required"] == ["bank_name", "action", "relative_paths"]


@pytest.mark.parametrize("tool_name", ["check_bank_change", "apply_bank_change"])
def test_a_bank_change_without_questions_is_reported_instead_of_crashing(tool_name, monkeypatch):
    from agents import concierge
    monkeypatch.setattr(concierge, "_held_by_drafts", lambda bank: ({}, {}))
    execute, _ = build_tool_executor()
    assert execute(tool_name, {"bank_name": _bank_name(), "action": "move"}).startswith("Error:")
    assert execute(tool_name, {"bank_name": _bank_name(), "action": "delete", "relative_paths": [" "]}).startswith("Error:")


def test_check_bank_change_says_what_would_change_or_why_not(monkeypatch):
    from agents import bank_admin, concierge
    monkeypatch.setattr(concierge, "_held_by_drafts",
                        lambda bank: ({"b/q2/q2.xml": ["question-edit/x"]}, {"quiz-edit/midterm": {"number": 4}}))
    seen = {}

    def check(root, layout, action, paths, category="", held=None, fetch=True, quiz_drafts=None):
        seen.update(action=action, paths=paths, category=category, held=held, quiz_drafts=quiz_drafts)
        refusals = ["q2 has a draft open."] if "b/q2/q2.xml" in paths else []
        return bank_admin.BankChange(action, paths, category, moves=[("questions/a/q1", "questions/c/q1")],
                                     refusals=refusals, notes=["A note."])

    monkeypatch.setattr(bank_admin, "check_change", check)
    execute, _ = build_tool_executor()
    said = execute("check_bank_change", {"bank_name": _bank_name(), "action": "move",
                                         "relative_paths": ["a/q1/q1.xml"], "category": "c"})
    assert said == "It can be done. It would:\nmove questions/a/q1 -> questions/c/q1\nA note."
    assert seen["held"] == {"b/q2/q2.xml": ["question-edit/x"]}, "the open drafts are checked, as on the page"
    assert seen["quiz_drafts"] == {"quiz-edit/midterm": {"number": 4}}, "and the open quiz drafts (issue #33)"
    refused = execute("check_bank_change", {"bank_name": _bank_name(), "action": "delete",
                                            "relative_paths": ["b/q2/q2.xml"]})
    assert refused == "Refused, nothing would change: q2 has a draft open."


def test_apply_bank_change_merges_and_leaves_a_record_the_app_follows(monkeypatch):
    from agents import bank_admin, concierge
    monkeypatch.setattr(concierge, "_held_by_drafts", lambda bank: ({}, {}))
    monkeypatch.setattr(bank_admin, "apply_change", lambda *a, **k: {
        "branch": "bank-edit/move", "url": "https://example/pr/7", "merged": True, "problem": "",
        "moved": {"a/q1/q1.xml": "c/q1/q1.xml"}})
    records = []
    monkeypatch.setattr(concierge, "emit", lambda agent, event, text, **details: records.append((agent, event, text, details)))
    execute, _ = build_tool_executor()
    said = execute("apply_bank_change", {"bank_name": _bank_name(), "action": "move",
                                         "relative_paths": ["a/q1/q1.xml"], "category": "c"})
    assert said == "Moved 1 question to c, merged into the bank (https://example/pr/7).\na/q1/q1.xml is now c/q1/q1.xml"
    [(agent, event, text, details)] = records
    assert (agent, event, text) == ("concierge", "bank_changed", "Moved 1 question to c.")
    assert details["bank_name"] == _bank_name() and details["merged"] is True


def test_apply_bank_change_not_merged_says_so_and_the_bank_is_unchanged(monkeypatch):
    from agents import bank_admin, concierge
    monkeypatch.setattr(concierge, "_held_by_drafts", lambda bank: ({}, {}))
    monkeypatch.setattr(bank_admin, "apply_change", lambda *a, **k: {
        "branch": "bank-edit/del", "url": "https://example/pr/8", "merged": False,
        "problem": "GitHub didn't merge it.", "moved": {}})
    monkeypatch.setattr(concierge, "emit", lambda *a, **k: None)
    execute, _ = build_tool_executor()
    said = execute("apply_bank_change", {"bank_name": _bank_name(), "action": "delete",
                                         "relative_paths": ["a/q1/q1.xml", "a/q2/q2.xml"]})
    assert said.startswith("Not merged yet, so the bank is unchanged: GitHub didn't merge it.")


def test_one_new_question_starts_with_no_issue_and_a_path_the_planner_reserves(tmp_path, monkeypatch):
    """
    The one road's condition 2 (Michele, 2026-11-01; the live test filed an issue nobody asked for):
    start_new_question hands over a NEW question with the person's request, files nothing on GitHub.
    """
    from agents import concierge, question_bank
    from agents.concierge import build_tool_executor
    monkeypatch.setattr(question_bank, "list_question_files",
                        lambda bank_root=None, layout="native": ["number-theory/congruence/congruence.xml"])
    monkeypatch.setattr(question_bank, "create_issue", lambda *a, **k: pytest.fail("an issue was filed"))
    monkeypatch.setattr(concierge, "create_issue", lambda *a, **k: pytest.fail("an issue was filed"), raising=False)
    execute, outcome = build_tool_executor()
    reply = execute("start_new_question", {"bank_name": _bank_name(), "category": "number-theory",
                                           "name": "Linear congruence", "request": "Solve ax = b mod n.",
                                           "user_language": "English"})
    decision = outcome.decision
    assert reply.startswith("Handing off work on") and decision.mode == "NEW" and decision.resume_branch == ""
    assert decision.save_path.startswith("number-theory/") and decision.request == "Solve ax = b mod n."
