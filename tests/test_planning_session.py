"""
agents/planning_session.py — the progress-log events run_review_conversation
emits around a build result.

Regression coverage for a real bug found live, 2026-07-23: the "draft_ready"
event fired after every build round never carried relative_path, unlike
every other xml-carrying emit() call in this project (question_preview in
this same module passes it fine). ui/app.py's Export button reads exactly
that field off the panel's latest previewable record — so the moment a
build round finished, "draft_ready" became that latest record, and clicking
Export failed with "This preview doesn't say which question it is, so it
can't be exported," even though the file was right there on the session's
own branch. See PROJECT_LOG.md for the live trace.
"""

import pytest

import json

from agents.planner import SAVED
from agents.planning_session import run_planning_session, run_review_conversation
from agents.question_bank import commit_progress, start_editing_session
from agents.question_metadata import MetadataEntry, append_entry, new_metadata_file
from agents.question_plan import new_plan_file
from agents.session import current_session
from tests.conftest import FakeResponse, write_question

QUESTION = '<quiz><question type="stack"><name><text>Roots</text></name></question></quiz>'


class _ToolCallingBackend:
    """
    A backend that makes real tool calls, because that is how Planner
    decides anything since 2026-08-10 (same pattern as
    tests/test_concierge_session.py's fake, which established it for the
    Concierge's own conversion). `script` is a list of (tool_calls,
    reply_text) pairs, one per turn; each turn invokes the executor the
    session handed in, exactly as a real backend's tool loop would.
    """

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        tool_calls, text = self.script.pop(0) if self.script else ([], "")
        executor = kwargs.get("tool_executor")
        for tool_name, tool_input in tool_calls:
            executor(tool_name, tool_input)
        return FakeResponse(text=text, agent_label="planner")


def test_a_brand_new_question_starts_a_planning_session_without_crashing(bank, monkeypatch):
    """
    Regression test for a real crash found live, 2026-08-10: PLANNER_INTRO_TEXT
    is printed unconditionally at the top of run_planning_session, on every
    question including brand-new ones, but got deleted along with the
    CONFIRMED_MARKER/ABANDON_MARKER constants it sat between during the same
    day's tool-call conversion, while its only use survived — a NameError on
    the very first call, live. No existing test caught it: every
    test_session_loop.py test monkeypatches run_planning_session itself away,
    and this file's own tests only ever exercised run_review_conversation.
    This one calls the real function, on the exact "brand-new question" path
    that crashed.
    """
    # Mirrors agents/question_bank.py's create_new_question_stub() by hand
    # rather than calling it directly: that function's own commit_progress()
    # call is the branch's first, and a first commit on a real branch always
    # tries a real `gh pr create` — needs a real GitHub remote, which this
    # local-only bank fixture doesn't have (same constraint noted on
    # test_draft_ready_carries_relative_path_so_the_ui_can_export_it above).
    # Setting pr_url first keeps commit_progress on its "PR already exists" path.
    relative_path = "algebra/new_question/new_question.xml"
    session, _ = start_editing_session(relative_path=None, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    metadata = append_entry(
        new_metadata_file(relative_path),
        MetadataEntry(sequence=1, agent="concierge", body="Question reserved."),
    )
    commit_progress(
        session, relative_path, "", "Start new question (empty stub)",
        metadata_content=metadata, plan_content=new_plan_file(relative_path),
    )

    def _no_input(prompt=""):
        raise AssertionError("abandon on the opening turn must not wait for typed input")
    monkeypatch.setattr("builtins.input", _no_input)

    backend = _ToolCallingBackend([
        ([("abandon_session", {})], "Understood, stopping here."),
    ])

    plan, responses, additional_languages, agent_settings_change = run_planning_session(
        session, relative_path, backend,
    )

    assert plan is None
    assert additional_languages == []
    assert agent_settings_change == ""
    assert len(responses) == 1


def _new_question_session(bank):
    """A brand-new question's branch, built the way the test above builds it (no GitHub remote needed)."""
    relative_path = "algebra/new_question/new_question.xml"
    session, _ = start_editing_session(relative_path=None, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    commit_progress(
        session, relative_path, "", "Start new question (empty stub)",
        metadata_content=new_metadata_file(relative_path), plan_content=new_plan_file(relative_path),
    )
    return session, relative_path


def test_the_users_language_is_stated_on_the_planners_first_message_only(bank, monkeypatch):
    """Regression (round of 2026-10-12): the Planner opened in English to an Italian teacher,
    because its first input (the issue) was in English."""
    from agents.planning_session import USER_LANGUAGE_NOTE

    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "una domanda sulle rotazioni")
    backend = _ToolCallingBackend([([], "Ciao!"), ([("abandon_session", {})], "Va bene.")])

    run_planning_session(session, relative_path, backend, user_language="Italian")

    line = USER_LANGUAGE_NOTE.format(language="Italian").strip()
    assert "Italian" in line
    assert line in backend.calls[0]["user_message"]
    assert line not in backend.calls[1]["user_message"]


def test_the_users_request_reaches_the_planners_first_message(bank, monkeypatch):
    """Regression (live tests of 2026-11-09): the Concierge collected the person's words in
    start_new_question but nothing passed them on, so the Planner guessed from the file name
    and asked again for the two-part structure the person had already given."""
    from agents.planning_session import USER_REQUEST_NOTE

    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "stop")
    backend = _ToolCallingBackend([([], "Hi!"), ([("abandon_session", {})], "Stopping.")])
    words = "Two parts: first the intersections, then the enclosed area."

    run_planning_session(session, relative_path, backend, request=words)

    assert words in backend.calls[0]["user_message"]
    assert USER_REQUEST_NOTE.split("{request}")[0].strip() in backend.calls[0]["user_message"]


def test_no_language_line_when_the_handoff_named_none(bank, monkeypatch):
    """Older callers and the interface's direct jump to the Planner carry no language."""
    from agents.planning_session import USER_LANGUAGE_NOTE

    session, relative_path = _new_question_session(bank)
    backend = _ToolCallingBackend([([("abandon_session", {})], "Stopping.")])

    run_planning_session(session, relative_path, backend)

    assert USER_LANGUAGE_NOTE.split("{language}")[0].strip() not in backend.calls[0]["user_message"]


def _read_log():
    with open(current_session().log_path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_draft_ready_carries_relative_path_so_the_ui_can_export_it(bank, monkeypatch):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    # A PR already recorded against the session keeps commit_progress on its
    # "PR already exists" path — a fresh gh pr create needs a real GitHub
    # remote (see tests/test_question_bank.py's started_session()), which
    # this local-only bank fixture doesn't have.
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"

    backend = _ToolCallingBackend([
        ([], "Looks good to me."),
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})], "Merging it."),
    ])
    monkeypatch.setattr("builtins.input", lambda prompt="": "approve")

    run_review_conversation(
        session, "algebra/roots/roots.xml", backend, result_summary="All checks passed.",
    )

    draft_ready = [r for r in _read_log() if r["event"] == "draft_ready"]
    assert draft_ready, "expected a draft_ready event to be logged"
    assert draft_ready[0]["relative_path"] == "algebra/roots/roots.xml"


# --- the tool-call conversion itself (2026-08-10) ----------------------------

def test_an_abandon_decision_ends_the_review_with_a_parsed_abandon(bank, monkeypatch):
    """ABANDON is an enum value of the one review tool, not a separate marker path — the loop must hand it back exactly like any other decision."""
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"

    backend = _ToolCallingBackend([
        ([], "What would you like to do?"),
        ([("submit_review_decision", {"decision": "ABANDON", "keep_draft": False})], "Stopping."),
    ])
    monkeypatch.setattr("builtins.input", lambda prompt="": "stop")

    decision, responses = run_review_conversation(
        session, "algebra/roots/roots.xml", backend, result_summary="Build FAILED.",
    )

    assert decision.decision == "ABANDON"
    assert len(responses) == 2


def test_a_decision_on_the_opening_turn_ends_the_review_without_user_input(bank, monkeypatch):
    """
    The decision can land on ANY turn, the opening included (the user already
    said everything in the build round's own pause prompt). The old marker
    loop only checked replies to typed messages — a decision in the opening
    reply left the loop waiting on input() forever. The outcome check runs
    after every turn now; this pins that the opening one counts.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"

    def _no_input(prompt=""):
        raise AssertionError("the loop must not wait for input once a decision has landed")
    monkeypatch.setattr("builtins.input", _no_input)

    backend = _ToolCallingBackend([
        ([("submit_review_decision", {"decision": "PAUSE", "keep_draft": True})], "Paused."),
    ])

    decision, _responses = run_review_conversation(
        session, "algebra/roots/roots.xml", backend, result_summary="Build FAILED.",
    )

    assert decision.decision == "PAUSE"
    assert decision.keep_draft is True
    assert decision.decided_alone is True  # before the person said anything: the outer loop counts it


def test_a_second_retry_the_planner_sends_on_its_own_waits_for_the_person(bank, monkeypatch):
    """
    Automatic loops are capped (Michele, 2026-11-01): after MAX_ROUNDS_ALONE
    retries the Planner sent on its own, one more waits for the person; the
    Planner hears why with their next words, and their word sends it. One since 2026-12-30: two more
    rounds nobody had asked for took four minutes and made a right question worse (T20).
    """
    from agents.planning_session import MAX_ROUNDS_ALONE, ROUNDS_ALONE_LINE
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    retry = ("submit_review_decision", {"decision": "REJECT", "keep_draft": True,
                                        "feedback_to_author": "Fix the PRT."})
    backend = _ToolCallingBackend([([retry], "Trying again."), ([retry], "Trying again, as you say.")])
    said = []
    monkeypatch.setattr("builtins.input", lambda prompt="": said.append(1) or "yes, try again")

    decision, _ = run_review_conversation(session, "algebra/roots/roots.xml", backend,
                                          result_summary="Build passed.", build_passed=True, rounds_alone=MAX_ROUNDS_ALONE)

    assert said == [1], "the second retry waited for the person"
    assert MAX_ROUNDS_ALONE == 1
    assert decision.decision == "REJECT" and decision.decided_alone is False
    assert any(r["event"] == "rounds_alone_held" and r["message"] == ROUNDS_ALONE_LINE.format(n=MAX_ROUNDS_ALONE)
               for r in _read_log())
    assert "ran already without the person" in backend.calls[1]["user_message"]


def test_the_decision_is_committed_to_the_metadata_log_in_readable_form(bank, monkeypatch):
    """
    The old loop committed Planner's raw DECISION block as the metadata
    entry; there is no block any more, but the metadata log is session
    history read by later agents and humans — the decision must still be
    recorded there in words, not lost with the format.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"

    backend = _ToolCallingBackend([
        ([("submit_review_decision", {
            "decision": "REJECT", "keep_draft": True, "feedback_to_author": "tighten the tolerance",
        })], "Sending it back."),
    ])

    run_review_conversation(
        session, "algebra/roots/roots.xml", backend, result_summary="All checks passed.",
    )

    from agents.question_bank import read_session_files
    _xml, metadata, _plan = read_session_files(session, "algebra/roots/roots.xml")
    assert "REJECT" in metadata
    assert "tighten the tolerance" in metadata


# --- qtest observation verdicts at the loop level (2026-08-13) ---------------

def _one_observation():
    from agents.stack_api_client import QtestObservation
    return QtestObservation(
        testcase="2", prt_name="prt_ans1", entered="ans1='x+1'",
        expected_score="0", expected_penalty="0", expected_note="prt_ans1-2-T",
        observed_score="0", observed_penalty="0.1",
        observed_note="prt_ans1-1-F | prt_ans1-2-T",
    )


def test_a_decision_skipping_an_observation_is_refused_and_the_loop_continues(bank, monkeypatch):
    """
    The severity split end to end at this layer: run_review_conversation
    hands the build's observations to the executor, so an APPROVE that
    ignores one is refused BACK TO THE MODEL — the loop keeps going instead
    of half-recording a decision — and the retried submission with the full
    verdict set lands, verdicts included, on what the caller receives.
    Dropping the observations= wiring fails exactly this test.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"

    backend = _ToolCallingBackend([
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})],
         "Approving."),  # refused: the observation has no verdict
        ([("submit_review_decision", {
            "decision": "APPROVE", "keep_draft": True,
            "qtest_verdicts": [{"testcase": "2", "prt": "prt_ans1", "verdict": "intended"}],
        })], "Approving with the verdict recorded."),
    ])
    monkeypatch.setattr("builtins.input", lambda prompt="": "approve")

    decision, responses = run_review_conversation(
        session, "algebra/roots/roots.xml", backend,
        result_summary="Build SUCCEEDED, 1 observation.",
        observations=[_one_observation()],
    )

    assert decision.decision == "APPROVE"
    assert decision.qtest_verdicts == {("2", "prt_ans1"): "intended"}
    assert len(responses) == 2, "the refusal must cost a retry turn, not record half a decision"

    # And the verdict reaches the metadata log in readable words, same as
    # the decision itself.
    from agents.question_bank import read_session_files
    _xml, metadata, _plan = read_session_files(session, "algebra/roots/roots.xml")
    assert "test case 2 / PRT prt_ans1: intended" in metadata


# --- The branch moving under a conversation (2026-08-26) ---------------------
#
# A person can now commit a hand edit to the branch mid-conversation
# (ui/app.py's editor, agents/human_edit.py). Before the per-turn resync,
# both loops re-committed the XML they had read at their START when the
# conversation closed — so a mid-conversation human edit was silently put
# back to the old version by "Planner: review decision reached" / "plan
# finalized", and Planner was never told anything had changed. Both are
# guarded here, on each loop, against a REAL commit on a real branch.

from agents.human_edit import commit_human_edit
from agents.question_bank import read_session_files
from tests.test_session_draft import QUESTION_XML as FULL_QUESTION, RELATIVE_PATH as FULL_PATH

HAND_EDITED_QUESTION = FULL_QUESTION.replace("What is 1+1?", "What is 2+2?")


def _full_question_session(bank):
    write_question(bank, FULL_PATH, FULL_QUESTION)
    session, _ = start_editing_session(FULL_PATH, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"  # keeps commit_progress off `gh pr create`
    return session


def test_a_hand_edit_mid_review_reaches_planner_once_and_survives_the_decision_commit(bank, monkeypatch):
    session = _full_question_session(bank)
    replies = iter(["I fixed the question text by hand — look again", "approve"])

    def edit_by_hand_then_reply(prompt=""):
        reply = next(replies)
        if reply.startswith("I fixed"):
            commit_human_edit(session, FULL_PATH, HAND_EDITED_QUESTION, "Sections changed: QUESTIONTEXT.")
        return reply

    monkeypatch.setattr("builtins.input", edit_by_hand_then_reply)
    backend = _ToolCallingBackend([
        ([], "The build looks fine to me."),
        ([], "Noted — the text now asks 2+2."),
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})], "Merging."),
    ])

    decision, _ = run_review_conversation(session, FULL_PATH, backend, result_summary="All checks passed.")

    assert decision.decision == "APPROVE"
    # Told on the first turn after the change — the update, the diff, AND the user's own words...
    told = backend.calls[1]["user_message"]
    assert "BRANCH UPDATE" in told
    assert "+<p>What is 2+2?</p>" in told
    assert told.endswith("I fixed the question text by hand — look again")
    # ...and only that once: an unchanged branch passes the next reply through verbatim.
    assert backend.calls[2]["user_message"] == "approve"
    # The regression itself: the decision commit carries the edited XML, not the copy read at the start.
    xml, metadata, _ = read_session_files(session, FULL_PATH)
    assert "What is 2+2?" in xml and "What is 1+1?" not in xml
    # And the human's own metadata entry survives alongside the decision's, in order.
    assert metadata.index("Edited by hand in the UI.") < metadata.index("Review decision: APPROVE")
    resync = [r for r in _read_log() if r["event"] == "branch_resync"]
    assert len(resync) == 1 and resync[0]["branch_name"] == session.branch_name


def test_a_hand_edit_mid_planning_reaches_planner_and_survives_the_plan_finalized_commit(bank, monkeypatch):
    session = _full_question_session(bank)

    def edit_by_hand_then_reply(prompt=""):
        commit_human_edit(session, FULL_PATH, HAND_EDITED_QUESTION, "Sections changed: QUESTIONTEXT.")
        return "I changed the text by hand — plan around that. I approve."

    monkeypatch.setattr("builtins.input", edit_by_hand_then_reply)
    backend = _ToolCallingBackend([
        ([], "Here is what I understand so far."),
        ([("finalize_plan", {"plan": "GOAL: ask what 2+2 is"})], "Plan locked in."),
    ])

    plan, _responses, _languages, _settings = run_planning_session(session, FULL_PATH, backend)

    assert plan == "GOAL: ask what 2+2 is"
    told = backend.calls[1]["user_message"]
    assert "BRANCH UPDATE" in told and "+<p>What is 2+2?</p>" in told
    assert told.endswith("I changed the text by hand — plan around that. I approve.")
    xml, metadata, _ = read_session_files(session, FULL_PATH)
    assert "What is 2+2?" in xml and "What is 1+1?" not in xml
    assert metadata.index("Edited by hand in the UI.") < metadata.index("GOAL: ask what 2+2 is")


def test_an_unchanged_branch_passes_the_users_words_through_verbatim(bank, monkeypatch):
    """The resync must cost nothing visible on a normal turn — no update block, no resync event."""
    session = _full_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "approve")
    backend = _ToolCallingBackend([
        ([], "Looks good to me."),
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})], "Merging it."),
    ])

    run_review_conversation(session, FULL_PATH, backend, result_summary="All checks passed.")

    assert backend.calls[1]["user_message"] == "approve"
    assert not [r for r in _read_log() if r["event"] == "branch_resync"]


def test_the_xml_carrying_events_name_the_branch_so_the_editor_can_commit_back_to_it(bank, monkeypatch):
    """
    ui/app.py's editor rebuilds an EditingSession from the record whose XML
    it shows (agents/human_edit.py's editing_session_from_record) — so both
    events that put a question's XML on the log must say which branch,
    clone, worktree and PR it belongs to.
    """
    session = _full_question_session(bank)

    def _never_called(prompt=""):
        raise AssertionError("no user turn expected — both conversations decide on their opening turn")

    monkeypatch.setattr("builtins.input", _never_called)
    run_planning_session(
        session, FULL_PATH, _ToolCallingBackend([([("finalize_plan", {"plan": "GOAL: x"})], "Locked.")]),
    )
    run_review_conversation(
        session, FULL_PATH,
        _ToolCallingBackend([([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})], "Merging.")]),
        result_summary="All checks passed.",
    )

    identity = {
        "branch_name": session.branch_name, "bank_root": session.bank_root,
        "worktree_path": session.worktree_path, "pr_url": session.pr_url,
    }
    for event in ("question_preview", "draft_ready"):
        records = [r for r in _read_log() if r["event"] == event]
        assert records, f"expected a {event} event"
        assert {key: records[-1].get(key) for key in identity} == identity


# --- leaving a session from the interface (2026-09-09) ------------------------
#
# agents/navigation_request.py: a navigation request arriving at either
# Planner prompt ends the conversation deterministically — one metadata
# entry on the branch, nothing reverted, no further Planner call — by
# raising QuestionSwitchRequested with the conversation's billed responses.

def test_a_navigation_request_at_the_planning_prompt_leaves_without_another_planner_call(bank, monkeypatch):
    import pytest
    from agents.navigation_request import NavigationRequest, QuestionSwitchRequested, format_navigation_request
    from agents.question_bank import read_session_files

    session = _full_question_session(bank)
    request = NavigationRequest(bank_name="Test bank", relative_path="algebra/other/other.xml", agent="planner")
    monkeypatch.setattr("builtins.input", lambda prompt="": format_navigation_request(request))
    backend = _ToolCallingBackend([([], "Tell me what you'd like to change.")])

    with pytest.raises(QuestionSwitchRequested) as left:
        run_planning_session(session, FULL_PATH, backend)

    assert left.value.request == request
    assert len(left.value.responses) == 1, "the opening turn's billed call must still be reported"
    assert len(backend.calls) == 1, "no farewell call — the Planner is stateless, the branch is the record"
    _, metadata, _ = read_session_files(session, FULL_PATH)
    assert "Session left through the interface" in metadata
    assert "planning 'algebra/other/other.xml'" in metadata


def test_a_navigation_request_at_the_review_prompt_leaves_the_draft_on_the_branch(bank, monkeypatch):
    import pytest
    from agents.navigation_request import NavigationRequest, QuestionSwitchRequested, format_navigation_request
    from agents.question_bank import read_session_files

    session = _full_question_session(bank)
    xml_before, _, _ = read_session_files(session, FULL_PATH)
    request = NavigationRequest(bank_name="", relative_path="", agent="concierge")
    monkeypatch.setattr("builtins.input", lambda prompt="": format_navigation_request(request))
    backend = _ToolCallingBackend([([], "What do you think of it?")])

    with pytest.raises(QuestionSwitchRequested) as left:
        run_review_conversation(session, FULL_PATH, backend, result_summary="All checks passed.")

    assert left.value.request.agent == "concierge"
    assert len(backend.calls) == 1
    xml_after, metadata, _ = read_session_files(session, FULL_PATH)
    # The closing commit passes the XML through commit_progress's own
    # import-safe expansion (agents/moodle_import_defaults.py) like every
    # other commit — so "untouched" means "the same question, expanded",
    # not byte-identical to the compact fixture.
    from agents.moodle_import_defaults import make_import_safe
    assert xml_after == make_import_safe(xml_before), "leaving must not change the draft — PAUSE's semantics, nothing reverted"
    assert "Session left through the interface" in metadata
    assert "the Guide" in metadata


# === A decision ends the turn; a fixed line stands in for the reply ===========
# (2026-10-01, cleanup review item C5). The turn that records a decision no
# longer asks the model for a closing sentence, so when the model wrote none
# alongside its call, the user is shown a fixed line instead of nothing.

def test_the_review_turn_hands_the_backend_its_stop_condition(bank, monkeypatch):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    backend = _ToolCallingBackend([
        ([("submit_review_decision", {"decision": "PAUSE", "keep_draft": True})], ""),
    ])

    run_review_conversation(session, "algebra/roots/roots.xml", backend, result_summary="All checks passed.")

    stop_when = backend.calls[0]["stop_when"]
    assert stop_when is not None and stop_when() is True, "after the decision, the turn must be over"


def test_a_decision_with_no_words_alongside_shows_a_fixed_line(bank, monkeypatch):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    backend = _ToolCallingBackend([
        ([("submit_review_decision", {"decision": "PAUSE", "keep_draft": True})], ""),
    ])

    run_review_conversation(session, "algebra/roots/roots.xml", backend, result_summary="All checks passed.")

    planner_messages = [r["message"] for r in _read_log() if r["agent"] == "planner" and r["event"] == "message"]
    assert any("Paused" in message for message in planner_messages)


def test_words_written_alongside_a_decision_are_not_doubled_by_the_fixed_line(bank, monkeypatch):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    backend = _ToolCallingBackend([
        ([("submit_review_decision", {"decision": "PAUSE", "keep_draft": True})], "Ok, mi fermo qui."),
    ])

    run_review_conversation(session, "algebra/roots/roots.xml", backend, result_summary="All checks passed.")

    planner_messages = [r["message"] for r in _read_log() if r["agent"] == "planner" and r["event"] == "message"]
    assert not any("Paused" in message for message in planner_messages)


def test_on_the_web_apps_road_a_typed_approval_does_not_add_to_the_bank(bank, monkeypatch):
    # Found by the review of 2026-10-07: "looks good, add it" let the Planner approve with
    # verdicts it filled in itself, past marks the person hadn't confirmed. On the web
    # app's road only the Add to bank button approves; the conversation carries on.
    from agents.interface_decision import InterfaceDecision, buttons_decide, format_interface_decision
    session = _full_question_session(bank)
    replies = iter(["Looks good, add it to the bank.", format_interface_decision(InterfaceDecision("PAUSE"))])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    backend = _ToolCallingBackend([
        ([], "Here is the draft."),
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})], "Merging it."),
    ])
    with buttons_decide():
        decision, _ = run_review_conversation(session, FULL_PATH, backend, result_summary="All checks passed.")
    assert decision.decision == "PAUSE"
    assert any(r["event"] == "approve_with_the_button" for r in _read_log())


def _approve_then_press_add(bank, monkeypatch, between=lambda session: None):
    """The Planner approves with a description (set aside for the button), then the person presses Add to bank."""
    from agents.interface_decision import InterfaceDecision, buttons_decide, format_interface_decision
    session = _full_question_session(bank)
    replies = iter(["Looks good.", format_interface_decision(InterfaceDecision("APPROVE"))])

    def reply(prompt=""):
        text = next(replies)
        if text.startswith("[[interface-decision]]"):
            between(session)
        return text
    monkeypatch.setattr("builtins.input", reply)
    backend = _ToolCallingBackend([
        ([], "Here is the draft."),
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True,
                                      "final_description": "GOAL: the description the Planner wrote"})], "Fine."),
    ])
    with buttons_decide():
        decision, _ = run_review_conversation(session, FULL_PATH, backend, result_summary="All checks passed.")
    return decision, backend


def test_add_to_bank_keeps_the_description_the_planner_wrote_with_its_approval(bank, monkeypatch):
    # Michele's Add to bank of 2026-11-29 took 41 s, 12 of them a second, billed call writing the
    # description again: the button's decision had dropped the one the Planner's APPROVE carried.
    decision, backend = _approve_then_press_add(bank, monkeypatch)
    assert decision.decision == "APPROVE"
    assert decision.final_description == "GOAL: the description the Planner wrote"
    assert len(backend.calls) == 2, "no Planner call after the button"


def test_add_to_bank_keeps_the_description_of_an_approval_in_the_reviews_opening_turn(bank, monkeypatch):
    # The order of Michele's run (PR #230): the Planner approved as the review opened, and the button
    # was the first thing the person sent, an hour later.
    from agents.interface_decision import InterfaceDecision, buttons_decide, format_interface_decision
    session = _full_question_session(bank)
    replies = iter([format_interface_decision(InterfaceDecision("APPROVE"))])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    backend = _ToolCallingBackend([
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True,
                                      "final_description": "GOAL: written as the review opened"})], "Looks right."),
    ])
    with buttons_decide():
        decision, _ = run_review_conversation(session, FULL_PATH, backend, result_summary="All checks passed.")
    assert decision.decision == "APPROVE"
    assert decision.final_description == "GOAL: written as the review opened"
    assert len(backend.calls) == 1, "no Planner call after the button"


def test_add_to_bank_on_a_draft_changed_since_the_planners_approval_gets_a_fresh_description(bank, monkeypatch):
    def edit_by_hand(session):
        commit_human_edit(session, FULL_PATH, HAND_EDITED_QUESTION, "Sections changed: QUESTIONTEXT.")
    decision, _ = _approve_then_press_add(bank, monkeypatch, between=edit_by_hand)
    assert decision.decision == "APPROVE"
    assert decision.final_description == "", "the description was of the draft before the edit"


def test_the_review_opens_its_own_tests_for_the_button_and_add_anyway_is_in_the_log(bank, monkeypatch):
    """Michele, 2026-11-02: Add to bank runs the question's own tests on this review's draft (agents/own_tests.py)."""
    from types import SimpleNamespace

    from agents.interface_decision import InterfaceDecision, buttons_decide, format_interface_decision
    session = _full_question_session(bank)
    checked = []
    stack = SimpleNamespace(check_question=lambda xml: checked.append(xml) or SimpleNamespace(
        connection_error=None, passed=True, messages=[], observations=[]))
    replies = iter([format_interface_decision(InterfaceDecision("APPROVE", anyway=True))])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    reviewed, _, _ = read_session_files(session, FULL_PATH)
    with buttons_decide():
        decision, _ = run_review_conversation(session, FULL_PATH, _ToolCallingBackend([([], "Here is the draft.")]),
                                              result_summary="All checks passed.", stack_api_client=stack)
    assert decision.decision == "APPROVE" and decision.add_anyway is True
    assert current_session().review_tests.failing({}) == [] and checked == [reviewed], "the button checks this draft"
    _, metadata, _ = read_session_files(session, FULL_PATH)
    assert "Added anyway: the person chose to, told that some of its own tests fail." in metadata


def test_outside_the_web_apps_road_the_planners_approval_still_works(bank, monkeypatch):
    session = _full_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "Looks good, add it.")
    backend = _ToolCallingBackend([
        ([], "Here is the draft."),
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})], "Merging it."),
    ])
    decision, _ = run_review_conversation(session, FULL_PATH, backend, result_summary="All checks passed.")
    assert decision.decision == "APPROVE"


def test_a_resumed_session_shows_the_planner_the_plan_already_approved(bank, monkeypatch):
    """
    Live 2026-10-09: four of six parallel runs crashed after the plan was
    approved; on resume the Planner started over and the user had to restate
    every decision. The locked plan was already on the branch, just unshown.
    """
    session = _full_question_session(bank)

    def _no_input(prompt=""):
        raise AssertionError("both conversations end on their opening turn")
    monkeypatch.setattr("builtins.input", _no_input)

    first = _ToolCallingBackend([([("finalize_plan", {"plan": "GOAL: ask what 2+2 is"})], "Plan locked in.")])
    run_planning_session(session, FULL_PATH, first)
    assert "interrupted" not in first.calls[0]["user_message"], "a fresh session has nothing to resume"

    resumed = _ToolCallingBackend([([("abandon_session", {})], "Stopping.")])
    run_planning_session(session, FULL_PATH, resumed)

    opening = resumed.calls[0]["user_message"]
    assert "interrupted after the user approved this plan" in opening
    assert "GOAL: ask what 2+2 is" in opening


# --- A gitsync bank's recorded description (2026-10-13) ----------------------

from tests.conftest import write_gitsync_question

GITSYNC_PATH = "Modelling/q.xml"  # flat, as every gitsync question is: its description is Modelling/q.plan.md


def test_editing_a_gitsync_question_shows_the_planner_its_recorded_description(bank, monkeypatch):
    """
    Found 2026-10-13 by reading the code: the EDIT path read the question's
    description without the session's layout, so on a gitsync bank it
    looked under questions/ instead of top/, never found one, and asked the
    Planner to reconstruct it from the XML (a paid turn) every session.
    """
    write_gitsync_question(bank, GITSYNC_PATH, FULL_QUESTION)
    write_gitsync_question(bank, "Modelling/q.plan.md", "GOAL: the recorded gitsync description")
    session, _ = start_editing_session(GITSYNC_PATH, bank_root=bank, layout="gitsync")
    session.pr_url = "https://github.com/example/repo/pull/1"  # keeps commit_progress off `gh pr create`

    def _no_input(prompt=""):
        raise AssertionError("the conversation ends on its opening turn")
    monkeypatch.setattr("builtins.input", _no_input)

    backend = _ToolCallingBackend([([("abandon_session", {})], "Stopping.")])
    run_planning_session(session, GITSYNC_PATH, backend)

    opening = backend.calls[0]["user_message"]
    assert "GOAL: the recorded gitsync description" in opening
    assert "has no recorded description" not in opening


# --- The plan file: saved drafts, hand edits, the lock, resume (issue #6 part B, 2026-10-13) ---
#
# The plan lives in the question's plan file on the branch, editable by hand
# from the Planner's first draft. The Planner saves drafts with
# save_plan_draft (the conversation carries on), finalize_plan writes it in
# the locking commit, a hand edit between turns reaches the Planner as one
# PLAN UPDATE block, its own saves never do, and a resumed Planner starts
# from the file.

from agents.planning_session import PLAN_UPDATE_TEMPLATE, RESUMED_DRAFT_NOTE, describe_plan_change
from agents.question_bank import commit_plan, read_branch_plan, read_plan_at

DRAFT_PLAN = (
    "GOAL (non-negotiable): find the roots of a quadratic\n"
    "STRUCTURE (non-negotiable): one part\n"
    "FEEDBACK (negotiable): the worked solution"
)
HAND_EDITED_PLAN = DRAFT_PLAN.replace("the worked solution", "the worked solution, and the sign mistake")
PLAN_UPDATE_START = PLAN_UPDATE_TEMPLATE.split("{diff}")[0]
DRAFT_NOTE_START = RESUMED_DRAFT_NOTE.split("{plan}")[0].strip()


def _plan_saved_records():
    return [r for r in _read_log() if r["event"] == "plan_saved"]


def test_save_plan_draft_saves_the_plan_on_the_branch_and_the_conversation_carries_on(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "looks right so far")
    backend = _ToolCallingBackend([
        ([("save_plan_draft", {"plan": DRAFT_PLAN})], "Here is a first draft."),
        ([("abandon_session", {})], "Stopping."),
    ])

    plan, responses, _languages, _settings = run_planning_session(session, relative_path, backend)

    assert plan is None and len(responses) == 2, "a saved draft ends nothing: the user got to answer"
    assert read_branch_plan(session, relative_path) == DRAFT_PLAN
    (record,) = _plan_saved_records()
    assert record["agent"] == "planner" and record["locked"] is False
    assert record["plan"] == DRAFT_PLAN
    assert record["relative_path"] == relative_path and record["branch_name"] == session.branch_name
    assert "bank_name" in record
    # Its reply didn't write the plan out, and the history keeps only the reply (T50, 2026-12-30): it reads the plan again, once.
    assert backend.calls[1]["user_message"].endswith("END OF THE PLAN]\n\nlooks right so far") and DRAFT_PLAN in backend.calls[1]["user_message"]


def test_the_planner_reads_its_saved_plan_again_once_for_each_version(bank, monkeypatch):
    """Regression (T50, 2026-12-30): "the earlier plan text isn't in front of me, only my summary of it", and it wrote another."""
    session, relative_path = _new_question_session(bank)
    said = iter(["wider graph", "why these numbers?", "stop"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(said))
    line = DRAFT_PLAN.splitlines()[0]
    backend = _ToolCallingBackend([
        ([("save_plan_draft", {"plan": DRAFT_PLAN})], "A first draft."),
        ([("save_plan_draft", {"edits": [{"old_string": line, "new_string": line + " On a wide graph."}]})], "Wider now."),
        ([], "They stay small."),
        ([("abandon_session", {})], "Stopping."),
    ])
    run_planning_session(session, relative_path, backend)
    second, third, fourth = (call["user_message"] for call in backend.calls[1:])
    assert DRAFT_PLAN in second and "On a wide graph." in third and "END OF THE PLAN" in third
    assert fourth == "stop", "unchanged since it read it"


@pytest.mark.parametrize("called", [{"ready_to_build": True}, {}], ids=["called ready", "not called ready"])
def test_build_it_on_a_saved_plan_builds_that_plan_and_not_the_planners_retyping_of_it(bank, monkeypatch, called):
    """Regression (testers T31 and T20, 2026-12-30): a missing constant approved at 0 marks was built at 0.5; ranges and hints changed."""
    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "start")
    backend = _ToolCallingBackend([
        ([("save_plan_draft", {"plan": DRAFT_PLAN, **called})], "Here it is."),
        ([("finalize_plan", {"plan": "GOAL: said another way"})], "Locked."),
    ])
    plan, responses, _languages, _settings = run_planning_session(session, relative_path, backend)
    assert plan.strip() == DRAFT_PLAN and len(responses) == 1, "the plan on the page, and no call to say it again"
    assert _plan_saved_records()[-1]["locked"] is True


def test_what_is_said_after_a_ready_plan_leaves_the_locking_to_the_planner(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    said = iter(["make it harder", "start"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(said))
    backend = _ToolCallingBackend([
        ([("save_plan_draft", {"plan": DRAFT_PLAN, "ready_to_build": True})], "Here it is."),
        ([], "Harder how? I'd use larger numbers."),
        ([("finalize_plan", {"plan": "GOAL: harder"})], "Locked."),
    ])
    plan, _responses, _languages, _settings = run_planning_session(session, relative_path, backend)
    assert plan == "GOAL: harder" and "as_saved" in backend.calls[-1]["user_message"]


# A full plan in a reply, as the Planner writes one: its GOAL line, then its last line.
SHOWN_PLAN = DRAFT_PLAN + "\nADDITIONAL LANGUAGES: none"


def test_a_reply_writing_out_a_full_plan_is_told_apart_from_talk_about_one():
    from agents.planning_session import shows_a_plan

    assert shows_a_plan("I've drafted a plan below.\n\n" + SHOWN_PLAN + "\n\nPlease confirm the GOAL.")
    assert shows_a_plan("**GOAL (non-negotiable):** x\n**ADDITIONAL LANGUAGES:** none")
    assert not shows_a_plan("Please confirm the GOAL and STRUCTURE first.")
    assert not shows_a_plan(DRAFT_PLAN), "no last line: not a full plan"


def test_a_plan_shown_without_saving_it_is_saved_after_one_nudge(bank, monkeypatch):
    """Regression (Michele's batch, 2026-12-03): Q2's Planner wrote its plan in the chat and never called
    save_plan_draft, so its batch page said "Planning" and nothing told him the plan was ready."""
    from agents.planning_session import UNSAVED_PLAN_NUDGE

    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "stop")
    backend = _ToolCallingBackend([
        ([], "I've drafted a plan below.\n\n" + SHOWN_PLAN),
        ([("save_plan_draft", {"plan": SHOWN_PLAN})], ""),
        ([("abandon_session", {})], "Stopping."),
    ])

    run_planning_session(session, relative_path, backend)

    assert backend.calls[1]["user_message"] == UNSAVED_PLAN_NUDGE
    assert read_branch_plan(session, relative_path) == SHOWN_PLAN
    assert backend.calls[2]["user_message"] == "stop", "asked once: then the person's turn"


def test_a_plan_shown_and_saved_in_the_same_turn_gets_no_nudge(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "stop")
    backend = _ToolCallingBackend([
        ([("save_plan_draft", {"plan": SHOWN_PLAN})], "Here it is:\n\n" + SHOWN_PLAN),
        ([("abandon_session", {})], "Stopping."),
    ])

    run_planning_session(session, relative_path, backend)

    assert backend.calls[1]["user_message"] == "stop" and len(backend.calls) == 2


def test_save_plan_draft_on_a_gitsync_bank_puts_the_plan_next_to_the_xml(bank, monkeypatch):
    from tests.conftest import _git

    write_gitsync_question(bank, GITSYNC_PATH, FULL_QUESTION)
    session, _ = start_editing_session(GITSYNC_PATH, bank_root=bank, layout="gitsync")
    session.pr_url = "https://github.com/example/repo/pull/1"
    monkeypatch.setattr("builtins.input", lambda prompt="": "ok")
    backend = _ToolCallingBackend([
        ([("save_plan_draft", {"plan": DRAFT_PLAN})], "A first draft."),
        ([("abandon_session", {})], "Stopping."),
    ])

    run_planning_session(session, GITSYNC_PATH, backend)

    assert read_plan_at(bank, "gitsync", GITSYNC_PATH, session.branch_name) == DRAFT_PLAN
    on_branch = _git(["ls-tree", "-r", "--name-only", session.branch_name, "--", "top"], cwd=bank).split()
    assert "top/Modelling/q.plan.md" in on_branch


def test_a_hand_edit_of_the_plan_between_turns_reaches_the_planner_once(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    replies = iter(["I changed the feedback by hand", "fine"])

    def edit_the_plan_then_reply(prompt=""):
        reply = next(replies)
        if reply.startswith("I changed"):
            commit_plan(session, relative_path, HAND_EDITED_PLAN, "Plan edited by hand")
        return reply

    monkeypatch.setattr("builtins.input", edit_the_plan_then_reply)
    backend = _ToolCallingBackend([
        ([("save_plan_draft", {"plan": DRAFT_PLAN})], "A first draft:\n" + DRAFT_PLAN),
        ([], "Noted, the sign mistake gets its own feedback."),
        ([("abandon_session", {})], "Stopping."),
    ])

    run_planning_session(session, relative_path, backend)

    told = backend.calls[1]["user_message"]
    assert told.startswith(PLAN_UPDATE_START)
    assert told.count(PLAN_UPDATE_START) == 1
    assert "the worked solution, and the sign mistake" in told
    assert "GOAL" not in told, "only the changed section, not the whole plan"
    assert told.endswith("I changed the feedback by hand")
    assert backend.calls[2]["user_message"] == "fine", "told once, not on every turn after"


def test_a_question_and_plan_both_edited_by_hand_give_both_blocks_branch_first(bank, monkeypatch):
    session = _full_question_session(bank)

    def edit_both_then_reply(prompt=""):
        commit_human_edit(session, FULL_PATH, HAND_EDITED_QUESTION, "Sections changed: QUESTIONTEXT.")
        commit_plan(session, FULL_PATH, HAND_EDITED_PLAN, "Plan edited by hand")
        return "I edited both"

    monkeypatch.setattr("builtins.input", edit_both_then_reply)
    backend = _ToolCallingBackend([([], "What would you like to change?"), ([("abandon_session", {})], "Stopping.")])

    run_planning_session(session, FULL_PATH, backend)

    told = backend.calls[1]["user_message"]
    assert told.index("BRANCH UPDATE") < told.index(PLAN_UPDATE_START) < told.index("I edited both")


def test_a_hand_edit_of_the_plan_mid_review_reaches_the_planner(bank, monkeypatch):
    session = _full_question_session(bank)
    commit_plan(session, FULL_PATH, DRAFT_PLAN, "Planner: plan finalized")

    def edit_the_plan_then_reply(prompt=""):
        commit_plan(session, FULL_PATH, HAND_EDITED_PLAN, "Plan edited by hand")
        return "see my plan edit"

    monkeypatch.setattr("builtins.input", edit_the_plan_then_reply)
    backend = _ToolCallingBackend([
        ([], "The build looks fine."),
        ([("submit_review_decision", {"decision": "PAUSE", "keep_draft": True})], "Paused."),
    ])

    run_review_conversation(session, FULL_PATH, backend, result_summary="All checks passed.")

    told = backend.calls[1]["user_message"]
    assert told.startswith(PLAN_UPDATE_START) and "the sign mistake" in told


def test_finalize_plan_writes_the_whole_plan_to_the_file(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    whole_plan = DRAFT_PLAN + "\nREFERENCE POINTERS (optional): (none)\nADDITIONAL LANGUAGES (optional): (none)"
    backend = _ToolCallingBackend([([("finalize_plan", {"plan": whole_plan})], "Locked.")])

    plan, _responses, _languages, _settings = run_planning_session(session, relative_path, backend)

    assert "REFERENCE POINTERS" not in plan, "the build still gets the clean plan"
    assert read_branch_plan(session, relative_path) == whole_plan, "the file gets it whole: the user edits that"
    (record,) = _plan_saved_records()
    assert record["locked"] is True and record["plan"] == whole_plan
    _, metadata, _ = read_session_files(session, relative_path)
    assert "plan locked" in metadata, "the locked entry stays: a resume falls back to it"


def test_the_placeholder_counts_as_no_plan_when_a_planner_starts(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    backend = _ToolCallingBackend([([("abandon_session", {})], "Stopping.")])

    run_planning_session(session, relative_path, backend)

    opening = backend.calls[0]["user_message"]
    assert DRAFT_NOTE_START not in opening
    assert "Current plan" not in opening


def test_an_edit_branch_starting_with_mains_description_has_no_saved_draft(bank, monkeypatch):
    """An EDIT branch starts with main's description in the same file: that is no plan of this session's."""
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    write_question(bank, "algebra/roots/roots_description.md", "GOAL: the recorded description")
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    backend = _ToolCallingBackend([([("abandon_session", {})], "Stopping.")])

    run_planning_session(session, "algebra/roots/roots.xml", backend)

    opening = backend.calls[0]["user_message"]
    assert "GOAL: the recorded description" in opening
    assert DRAFT_NOTE_START not in opening


def test_a_resumed_session_prefers_the_plan_file_edited_after_the_lock(bank, monkeypatch):
    session = _full_question_session(bank)
    first = _ToolCallingBackend([([("finalize_plan", {"plan": "GOAL: the plan as locked"})], "Locked.")])
    run_planning_session(session, FULL_PATH, first)
    commit_plan(session, FULL_PATH, "GOAL: the plan as the user edited it", "Plan edited by hand")

    resumed = _ToolCallingBackend([([("abandon_session", {})], "Stopping.")])
    run_planning_session(session, FULL_PATH, resumed)

    opening = resumed.calls[0]["user_message"]
    assert "interrupted after the user approved this plan" in opening
    assert "GOAL: the plan as the user edited it" in opening
    assert "GOAL: the plan as locked" not in opening


def test_a_resumed_session_starts_from_a_saved_draft(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    first = _ToolCallingBackend([([("save_plan_draft", {"plan": DRAFT_PLAN}), ("abandon_session", {})], "Stopping.")])
    run_planning_session(session, relative_path, first)

    resumed = _ToolCallingBackend([([("abandon_session", {})], "Stopping.")])
    run_planning_session(session, relative_path, resumed)

    opening = resumed.calls[0]["user_message"]
    assert RESUMED_DRAFT_NOTE.format(plan=DRAFT_PLAN) in opening
    assert "interrupted after the user approved" not in opening, "a draft was never approved"


def test_the_plan_change_names_changed_and_removed_sections():
    after = DRAFT_PLAN.replace("STRUCTURE (non-negotiable): one part\n", "").replace("roots of a quadratic", "roots")
    change = describe_plan_change(DRAFT_PLAN, after)
    assert "GOAL (non-negotiable): find the roots" in change
    assert "STRUCTURE: (removed)" in change
    assert "FEEDBACK" not in change


def test_a_plan_without_headings_changes_as_a_text_diff():
    change = describe_plan_change("first line\nsecond line", "first line\nsecond line, edited")
    assert "-second line" in change and "+second line, edited" in change


# --- a hand save landing after the turn's resync is not overwritten (second review, 2026-10-13) ---


class _RacingBackend:
    """
    Each turn is a list of steps: ("hand", plan) commits a hand save of the plan (as the web app's
    plan page would, while the Planner is mid-turn), (tool, input) calls the session's executor.
    The executor's answers are kept: they are what the Planner reads.
    """

    def __init__(self, session, relative_path, script):
        self.session, self.relative_path, self.script = session, relative_path, list(script)
        self.calls, self.results = [], []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        for name, value in (self.script.pop(0) if self.script else []):
            if name == "hand":
                commit_plan(self.session, self.relative_path, value, "Plan edited by hand")
            else:
                self.results.append(kwargs["tool_executor"](name, value))
        return FakeResponse(text="ok", agent_label="planner")


MERGED_PLAN = HAND_EDITED_PLAN.replace("one part", "two parts")


def test_a_planner_save_after_a_hand_save_mid_turn_is_refused_and_merged(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "make it two parts")
    backend = _RacingBackend(session, relative_path, [
        [("save_plan_draft", {"plan": DRAFT_PLAN})],
        [("hand", HAND_EDITED_PLAN),
         ("save_plan_draft", {"plan": DRAFT_PLAN.replace("one part", "two parts")}),
         ("save_plan_draft", {"plan": MERGED_PLAN})],
        [("abandon_session", {})],
    ])

    run_planning_session(session, relative_path, backend)

    refused = backend.results[1]
    assert refused.startswith("Not saved. The user changed the plan meanwhile: merge their changes and save again.")
    assert "the sign mistake" in refused, "it reads what the user changed"
    assert backend.results[2] == SAVED
    assert read_branch_plan(session, relative_path) == MERGED_PLAN, "the hand save was never overwritten"
    assert PLAN_UPDATE_START not in backend.calls[2]["user_message"], "told once, in the tool result"


def test_finalize_plan_after_a_hand_save_mid_turn_is_refused_until_merged(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("builtins.input", lambda prompt="": "lock it")
    backend = _RacingBackend(session, relative_path, [
        [("save_plan_draft", {"plan": DRAFT_PLAN})],
        [("hand", HAND_EDITED_PLAN),
         ("finalize_plan", {"plan": DRAFT_PLAN}),
         ("finalize_plan", {"plan": MERGED_PLAN})],
    ])

    plan, _responses, _languages, _settings = run_planning_session(session, relative_path, backend)

    assert backend.results[1].startswith(
        "Not locked. The user changed the plan meanwhile: merge their changes and call finalize_plan again.")
    assert plan == MERGED_PLAN
    assert read_branch_plan(session, relative_path) == MERGED_PLAN


# --- a review reply that says "merged" with no decision (log 2026-10-13) -----

def test_a_merge_claim_is_told_apart_from_talk_about_merging():
    from agents.planning_session import claims_a_merge

    for claim in ("Merging as-is.", "Ok, the question is merged.", "Ho fatto il merge.", "È stata unita al bank."):
        assert claims_a_merge(claim), claim
    for no_claim in ("It is not merged yet.", "Nothing has been merged.", "Shall I merge it?",
                     "Non è stata unita.", "Once you approve, I'll merge it."):
        assert not claims_a_merge(no_claim), no_claim


def test_a_merge_claimed_without_the_tool_call_is_sent_back_once(bank, monkeypatch):
    """The Planner wrote "Merging as-is" with no tool call; nothing was merged. It is told, and submits."""
    from agents.planning_session import MERGE_CLAIM_NUDGE

    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    monkeypatch.setattr("builtins.input", lambda prompt="": "ok, approvala")
    backend = _ToolCallingBackend([
        ([], "All good."),
        ([], "Merging as-is."),
        ([("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})], ""),
    ])

    decision, responses = run_review_conversation(
        session, "algebra/roots/roots.xml", backend, result_summary="All checks passed.",
    )

    assert decision.decision == "APPROVE"
    assert backend.calls[2]["user_message"] == MERGE_CLAIM_NUDGE
    assert len(responses) == 3


def test_a_merge_still_claimed_after_the_nudge_is_corrected_for_the_user(bank, monkeypatch, capsys):
    from agents.planning_session import MERGE_CLAIM_NOTE

    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    replies = iter(["approve", "stop"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    backend = _ToolCallingBackend([
        ([], "All good."),
        ([], "The question is merged."),
        ([], "Yes, it has been merged."),
        ([("submit_review_decision", {"decision": "ABANDON", "keep_draft": False})], "Stopping."),
    ])

    decision, _responses = run_review_conversation(
        session, "algebra/roots/roots.xml", backend, result_summary="All checks passed.",
    )

    assert MERGE_CLAIM_NOTE in capsys.readouterr().out
    assert decision.decision == "ABANDON"
