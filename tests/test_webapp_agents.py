"""
The AI author's road in the web app (phase 1 step 3, 2026-10-07): + New
question straight to the Planner, Build it, the review's marks and its
buttons, checked by the server; and the hand road's blank question.

The host's logic is driven here by a stand-in pipeline that logs the same
records the real one does (agents/planned_authoring.py) and reads its input
the same way, so every refusal and hand-over is checked fast. The real
pipeline, end to end on recorded responses, is tests/test_new_question_pipeline.py.
"""

from dataclasses import asdict

import pytest

from agents.app_service import AgentRun, ReplyRefused
from agents.interface_decision import (
    DECISION_MARKER, InterfaceDecision, check_decision, format_interface_decision, parse_interface_decision,
)
from agents.new_question import BLANK_SECTIONS, file_name_for, save_path_for
from agents.progress_log import emit
from agents.session import new_session
from agents.stack_api_client import QtestObservation
from tests.test_webapp_server import FakeBrowser, _command, _state, _until, _wait_for
from webapp.server.app import create_app
from webapp.server.run_host import InProcessRunHost, conversation_state, working_since

from fastapi.testclient import TestClient

MARK = QtestObservation(testcase="2", prt_name="prt1", entered="x^2+2*x-15", expected_score="0",
                        expected_penalty="0", expected_note="prt1-1-F", observed_score="1",
                        observed_penalty="0", observed_note="prt1-1-T")


# --- The review's buttons, as a line on the input channel ----------------------------------


def test_a_decision_goes_through_the_channel_and_back_unchanged():
    decision = InterfaceDecision("APPROVE", {("2", "prt1"): "intended"})
    parsed = parse_interface_decision(format_interface_decision(decision))
    assert parsed == decision
    planner = parsed.as_planner_decision()
    assert (planner.decision, planner.qtest_verdicts, planner.keep_draft) == ("APPROVE", {("2", "prt1"): "intended"}, True)
    anyway = parse_interface_decision(format_interface_decision(InterfaceDecision("APPROVE", anyway=True)))
    assert anyway.anyway is True and anyway.as_planner_decision().add_anyway is True
    assert planner.add_anyway is False


@pytest.mark.parametrize("line", ["add it to the bank", f"{DECISION_MARKER} not json", f"{DECISION_MARKER} {{}}",
                                  f'{DECISION_MARKER} {{"decision": "MERGE"}}', None])
def test_anything_else_is_not_a_decision(line):
    assert parse_interface_decision(line) is None


def test_add_to_bank_needs_every_mark_confirmed_as_intended():
    assert "1 mark still to confirm" in check_decision(InterfaceDecision("APPROVE"), [MARK])
    assert check_decision(InterfaceDecision("APPROVE", {("2", "prt1"): "bug"}), [MARK])
    assert check_decision(InterfaceDecision("APPROVE", {("2", "prt1"): "intended"}), [MARK]) == ""
    # Keep and Discard are exits: they need no marks.
    assert check_decision(InterfaceDecision("PAUSE"), [MARK]) == ""


def test_a_mark_on_a_test_the_build_did_not_list_is_refused():
    assert "didn't list" in check_decision(InterfaceDecision("PAUSE", {("9", "prt1"): "intended"}), [MARK])


def test_an_invalid_answer_can_never_be_confirmed_as_intended():
    invalid = QtestObservation(**{**asdict(MARK), "invalid": True})
    assert check_decision(InterfaceDecision("APPROVE", {("2", "prt1"): "intended"}), [invalid])


def test_a_typed_reply_that_looks_like_a_button_is_refused(tmp_path):
    run = AgentRun(new_session(log_path=str(tmp_path / "log.jsonl")), pipeline=lambda: None)
    with pytest.raises(ReplyRefused):
        run.reply(f'{DECISION_MARKER} {{"decision": "APPROVE"}}')


# --- Names and paths of a new question --------------------------------------------------------


def test_a_file_name_comes_from_the_description_and_is_unique():
    assert file_name_for("Students factorise a monic quadratic with two roots", set()) == "factorise_monic_quadratic_two_roots.xml"
    assert file_name_for("Factorise!", {"factorise.xml"}) == "factorise_2.xml"
    assert file_name_for("È più facile così", set()) == "e_piu_facile_cosi.xml"
    assert file_name_for("???", set()) == "new_question.xml"


def test_a_file_name_leaves_out_the_variables_numbers_and_repeats_of_a_maths_description():
    # Tester D, 2026-12-04, on the installed app: this description named the question
    # "differentiate_x_n_respect_x_n_are_random", shown as its title "Differentiate x n respect x n are random".
    description = ("Differentiate a*x^n with respect to x, where a and n are random integers "
                   "(a from 2 to 9, n from 2 to 6). One answer box for the derivative.")
    assert file_name_for(description, set(), from_description=True) == "differentiate_random_integers_one_answer_box.xml"
    assert file_name_for("x + 2 = 5", set(), from_description=True) == "new_question.xml"
    assert file_name_for("Solve 3x+1=7", set(), from_description=True) == "solve.xml"   # a word with a digit is maths, not a topic
    # A title someone chose (a batch's sub-issue, the Concierge's name) keeps its short words.
    assert file_name_for("Q one", set()) == "q_one.xml"


def test_new_question_and_the_cli_name_the_question_from_its_description():
    # The two roads where the words are a description, not a chosen title.
    import inspect
    from agents import cli_sitting
    from webapp.server import app as server_app
    assert "file_name_for(description, names, from_description=True)" in inspect.getsource(cli_sitting)
    assert "file_name_for(description, names, from_description=True)" in inspect.getsource(server_app)


def test_a_category_becomes_its_folders_and_a_bad_one_is_refused():
    assert save_path_for("algebra / linear", "q.xml") == "algebra/linear/q.xml"
    assert save_path_for("", "q.xml") == "q.xml"
    with pytest.raises(ValueError):
        save_path_for("../secret", "q.xml")


def test_the_blank_form_is_moodles_first_input_and_tree():
    sections = dict(BLANK_SECTIONS)
    assert "[[input:ans1]]" in sections["QUESTIONTEXT"] and "[[feedback:prt1]]" in sections["QUESTIONTEXT"]
    assert sections["INPUT ans1"].startswith("TYPE: algebraic") and "SANS: ans1" in sections["PRT prt1"]


# --- The road through the API, on a stand-in pipeline ------------------------------------------


def _ai_client(tmp_path, heard, findings=None, stack=None):
    """
    The API whose New question sittings run a stand-in of the real road, recording what it is told.
    `findings`: the students' findings the review lists, each judged a defect by the Planner.
    `stack`: the engine the review's own tests run on (agents/own_tests.py), as the review conversation
    opens them; none, and Add to bank has nothing more to check.
    """

    def new_question_pipeline(bank_name, save_path):
        def pipeline():
            emit("pipeline", "new_question", "Starting", bank_name=bank_name, save_path=save_path)
            emit("planner", "question_preview", "Preview", relative_path=save_path, xml="", branch_name="new/q")
            emit("planner", "message", "Hello! What should the question do?")
            heard.append(input("You: "))  # the description, handed over by the server
            heard.append(input("You: "))  # Build it
            emit("planner", "tool_call", "finalize_plan", tool_name="finalize_plan", tool_input={"plan": "GOAL: x"})
            emit("pipeline", "round_start", "=== round 1 ===", round=1)
            emit("pipeline", "round_start", "=== Authoring round 1/3 ===", round=1, max_rounds=3)  # an attempt, not a round
            if findings:
                from agents.session import current_session
                current_session().findings.open(1, findings)
                for finding in findings:
                    current_session().findings.judge(finding["number"], "defect", "the Planner's reason")
            if stack:
                from agents.session import current_session
                current_session().review_tests.open(lambda: "<quiz>draft</quiz>", [MARK], stack)
            emit("pipeline", "review_ready", "passed", round=1, build_passed=True, observations=[asdict(MARK)],
                 findings=findings or [])
            emit("planner", "message", "One mark needs your decision.")
            line = input("You: ")
            heard.append(line)
            if parse_interface_decision(line).decision == "ABANDON":
                heard.append(input("Delete the whole branch instead? (yes/no): "))
            emit("pipeline", "question_session_ended", "ended", stopped_reason="approved")
        return pipeline

    count = iter(range(1000))
    host = InProcessRunHost(pipeline=lambda: input("You: "),
                            new_session=lambda: new_session(log_path=str(tmp_path / f"s{next(count)}.jsonl")))
    # An AI key "set up": + New question refuses without one since 2026-10-30 (tests/test_new_question_pipeline.py).
    app = create_app(host=host, new_browser=FakeBrowser, new_question_pipeline=new_question_pipeline,
                     stream_seconds=0.4, keepalive_seconds=0.1, has_ai_key=lambda: True)
    return TestClient(app)


def _start(client, description="Factorise a monic quadratic"):
    response = client.post("/api/new-question", json={"bank_name": "Bank", "category": "algebra", "description": description})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _to_review(client, heard):
    sitting = _start(client)
    assert _until(lambda: len(heard) == 1)
    _wait_for(client, sitting, "waiting_for_user", "chat")
    assert _command(client, sitting, "build", "b1").status_code == 200
    assert _until(lambda: _state(client, sitting)["conversation"]["phase"] == "review")
    _wait_for(client, sitting, "waiting_for_user", "chat")
    return sitting, _state(client, sitting)["conversation"]["review"]["id"]


def test_new_question_goes_straight_to_the_planner_with_the_description_first(tmp_path):
    heard = []
    client = _ai_client(tmp_path, heard)
    sitting = _start(client, "  Factorise a monic quadratic  ")
    assert _until(lambda: heard == ["Factorise a monic quadratic"])
    state = _state(client, sitting)
    assert state["conversation"]["phase"] == "planning"
    assert state["conversation"]["question"]["relative_path"] == "algebra/factorise_monic_quadratic.xml"
    assert state["first_reply_pending"] is False


def test_an_empty_description_or_unknown_bank_starts_nothing(tmp_path):
    client = _ai_client(tmp_path, [])
    assert client.post("/api/new-question", json={"bank_name": "Bank", "description": "  "}).status_code == 422
    assert client.post("/api/new-question", json={"bank_name": "Nope", "description": "x"}).status_code == 404
    assert client.get("/api/sittings").json()["sittings"] == []


def test_build_it_is_the_planning_loops_own_start(tmp_path):
    heard = []
    client = _ai_client(tmp_path, heard)
    _to_review(client, heard)
    assert heard[1] == "start"


def test_attempts_inside_a_build_are_not_rounds(tmp_path):
    records = [{"event": "round_start", "round": 1}, {"event": "round_start", "round": 2, "max_rounds": 3}]
    assert conversation_state(records)["round"] == 1


def test_add_to_bank_is_refused_until_every_mark_is_confirmed(tmp_path):
    heard = []
    client = _ai_client(tmp_path, heard)
    sitting, review = _to_review(client, heard)
    refused = _command(client, sitting, "decide", "d1", review=review, decision="add")
    assert refused.status_code == 409 and "mark" in refused.json()["detail"]
    assert len(heard) == 2  # nothing reached the pipeline
    assert _command(client, sitting, "mark", "m1", review=review, testcase="2", prt="prt1", verdict="bug").status_code == 200
    assert _command(client, sitting, "decide", "d2", review=review, decision="add").status_code == 409
    assert _command(client, sitting, "mark", "m2", review=review, testcase="2", prt="prt1", verdict="intended").status_code == 200
    shown = _state(client, sitting)["conversation"]["review"]
    assert shown["observations"][0]["verdict"] == "intended"
    assert _command(client, sitting, "decide", "d3", review=review, decision="add").status_code == 200
    assert _until(lambda: len(heard) == 3)
    decision = parse_interface_decision(heard[2])
    assert (decision.decision, decision.qtest_verdicts) == ("APPROVE", {("2", "prt1"): "intended"})


def test_add_to_bank_runs_its_own_tests_on_the_version_that_would_go_in(tmp_path, monkeypatch):
    """
    Michele, 2026-11-02: the live test of 2026-11-01 kept one variant's mark in a test, and the test
    then failed on other variants in the bank. The button checks the version with the marks written
    in; the refusal lists the tests, and Add anyway is the person's own act.
    """
    from types import SimpleNamespace

    from agents import own_tests
    monkeypatch.setattr(own_tests, "apply_confirmed_expectations",
                        lambda xml, marks: xml + "<!-- kept: " + ",".join(m.testcase for m in marks) + " -->")
    elsewhere = QtestObservation(**{**asdict(MARK), "testcase": "3", "description": "0 is never the answer"})
    checked = []
    stack = SimpleNamespace(check_question=lambda xml: checked.append(xml) or SimpleNamespace(
        connection_error=None, passed=True, messages=[], observations=[elsewhere]))
    heard = []
    client = _ai_client(tmp_path, heard, stack=stack)
    sitting, review = _to_review(client, heard)
    assert _command(client, sitting, "mark", "m1", review=review, testcase="2", prt="prt1", verdict="intended").status_code == 200
    refused = _command(client, sitting, "decide", "d1", review=review, decision="add")
    detail = refused.json()["detail"]
    assert refused.status_code == 409 and detail["anyway"] is True and "Nothing was changed" in detail["message"]
    assert detail["problems"] == ["Test 3 (“0 is never the answer”): it expects a mark of 0, STACK gives 1."]
    assert checked == ["<quiz>draft</quiz><!-- kept: 2 -->"], "checked with the mark just confirmed written in"
    assert len(heard) == 2, "nothing reached the pipeline"
    # The same client_id again gets the same refusal, list and all.
    assert _command(client, sitting, "decide", "d1", review=review, decision="add").json()["detail"] == detail
    assert _command(client, sitting, "decide", "d2", review=review, decision="add", anyway=True).status_code == 200
    assert _until(lambda: len(heard) == 3)
    decision = parse_interface_decision(heard[2])
    assert decision.anyway is True and len(checked) == 1, "Add anyway isn't checked again"


def test_add_to_bank_waits_on_the_students_findings_and_the_person_overrules(tmp_path):
    """Session 3: the Planner judged F1 a defect; the person says it isn't, and Add to bank goes through."""
    heard = []
    client = _ai_client(tmp_path, heard, findings=[{"number": "F1", "student": "breaker", "student_title": "Breaker",
                                                     "answers": {"ans1": "6*x"}, "why_wrong": "marked 0"}])
    sitting, review = _to_review(client, heard)
    assert _command(client, sitting, "mark", "m1", review=review, testcase="2", prt="prt1", verdict="intended").status_code == 200
    shown = _state(client, sitting)["conversation"]["review"]["findings"][0]
    assert (shown["planner_verdict"], shown["planner_reason"], shown["verdict"]) == ("defect", "the Planner's reason", "defect")
    refused = _command(client, sitting, "decide", "d1", review=review, decision="add")
    assert refused.status_code == 409 and "F1 is a real problem" in refused.json()["detail"]
    assert _command(client, sitting, "mark", "m2", review=review, finding="F7", verdict="not_a_defect").status_code == 422
    assert _command(client, sitting, "mark", "m3", review=review, finding="F1", verdict="not_a_defect").status_code == 200
    assert _state(client, sitting)["conversation"]["review"]["findings"][0]["verdict"] == "not_a_defect"
    assert _command(client, sitting, "decide", "d2", review=review, decision="add").status_code == 200


def test_a_mark_or_decision_for_another_review_is_refused(tmp_path):
    heard = []
    client = _ai_client(tmp_path, heard)
    sitting, review = _to_review(client, heard)
    assert _command(client, sitting, "mark", "m1", review=review + 1, testcase="2", prt="prt1", verdict="intended").status_code == 409
    assert _command(client, sitting, "mark", "m2", review=review, testcase="7", prt="prt1", verdict="intended").status_code == 422
    assert _command(client, sitting, "decide", "d1", review=review + 1, decision="keep").status_code == 409
    assert _command(client, sitting, "decide", "d2", review=review, decision="merge").status_code == 422


def test_build_it_outside_planning_is_refused(tmp_path):
    heard = []
    client = _ai_client(tmp_path, heard)
    sitting, _ = _to_review(client, heard)
    assert _command(client, sitting, "build", "b2").status_code == 409


def test_discard_answers_the_delete_question_the_page_already_asked(tmp_path):
    heard = []
    client = _ai_client(tmp_path, heard)
    sitting, review = _to_review(client, heard)
    assert _command(client, sitting, "decide", "d1", review=review, decision="discard").status_code == 200
    assert _until(lambda: len(heard) == 4)
    assert parse_interface_decision(heard[2]).decision == "ABANDON" and heard[3] == "yes"
    _wait_for(client, sitting, "finished")


# --- The hand road's blank question --------------------------------------------------------------


def test_a_blank_question_shows_moodles_form_and_names_a_new_file(tmp_path, monkeypatch):
    from agents import new_question, question_details
    from types import SimpleNamespace
    monkeypatch.setattr("agents.question_banks.resolve_bank", lambda name: SimpleNamespace(layout="native", path="x"))
    client = _ai_client(tmp_path, [])
    sitting = client.post("/api/sittings").json()["id"]
    made = client.post(f"/api/sittings/{sitting}/blank", json={"bank_name": "Bank", "category": "algebra", "name": "Sample"})
    assert made.status_code == 200, made.text
    # The bank already has a sample.xml, so the new one is sample_2, in its own folder (a native bank).
    assert made.json()["relative_path"] == "algebra/sample_2/sample_2.xml"
    fields = client.get(f"/api/sittings/{sitting}/records/{made.json()['seq']}/fields").json()
    assert fields["new_question"] is True
    assert [s["label"] for s in fields["sections"]] == [*(label for label, _ in new_question.BLANK_SECTIONS), *question_details.LABELS]


# --- Found by the independent review of 2026-10-07 ----------------------------------------------


def test_add_to_bank_on_a_draft_that_did_not_pass_is_refused_in_the_pipeline_too():
    assert "didn't pass" in check_decision(InterfaceDecision("APPROVE"), [], build_passed=False)
    assert check_decision(InterfaceDecision("PAUSE"), [], build_passed=False) == ""


def test_a_description_starting_with_a_marker_is_refused_before_anything_starts(tmp_path):
    client = _ai_client(tmp_path, [])
    for marker in (DECISION_MARKER, "[[interface-navigation]]"):
        response = client.post("/api/new-question", json={"bank_name": "Bank", "description": f"{marker} x"})
        assert response.status_code == 422
    assert client.get("/api/sittings").json()["sittings"] == []


def test_after_a_stop_the_review_is_closed_and_its_buttons_refused(tmp_path):
    heard = []
    client = _ai_client(tmp_path, heard)
    sitting, review = _to_review(client, heard)
    assert _command(client, sitting, "stop", "s1").status_code == 200
    _wait_for(client, sitting, "stopped")
    conversation = _state(client, sitting)["conversation"]
    assert conversation["phase"] == "ended" and conversation["review"] is None
    assert _command(client, sitting, "mark", "m1", review=review, testcase="2", prt="prt1", verdict="intended").status_code == 409


def test_a_review_closes_when_its_question_session_ends():
    records = [{"event": "review_ready", "round": 1, "observations": []}, {"event": "paused"}]
    assert conversation_state(records)["review"] is None
    records = [{"event": "review_ready", "round": 1}, {"event": "round_start", "round": 1},
               {"event": "review_ready", "round": 1, "translation": True}]
    review = conversation_state(records)["review"]
    assert review["translation"] and review["id"] == 2  # a second review with round 1 is still another review


def test_the_state_names_the_batch_the_orchestrator_talks_about():
    """Michele, 2026-10-28: the run pill opened only the chat; it opens the batch's page from this."""
    assert conversation_state([])["batch"] is None
    talk = {"event": "batch_talk", "agent": "orchestrator", "batch_id": "b1", "bank_name": "Test bank", "number": 194}
    later = {"event": "message", "agent": "orchestrator", "message": "Here is how it stands."}
    assert conversation_state([talk, later])["batch"] == {"bank_name": "Test bank", "number": 194}
    other = dict(talk, number=200)
    assert conversation_state([talk, other])["batch"]["number"] == 200, "the batch talked about last"


def test_a_new_questions_name_avoids_the_bank_and_its_open_drafts(tmp_path, monkeypatch):
    monkeypatch.setattr(FakeBrowser, "open_session_branches",
                        lambda self, bank: {"algebra/factorise_monic_quadratic/factorise_monic_quadratic.xml": ["b"]})
    heard = []
    client = _ai_client(tmp_path, heard)
    sitting = _start(client, "Factorise a monic quadratic")
    # The sitting names its question once its first records are written: wait for them, not a
    # fixed moment (it raced under the parallel run, 2026-10-30).
    assert _until(lambda: _state(client, sitting)["conversation"]["question"].get("relative_path"))
    assert _state(client, sitting)["conversation"]["question"]["relative_path"] == "algebra/factorise_monic_quadratic_2.xml"


def test_the_thinking_clock_counts_from_the_newest_record_or_the_sittings_start():
    # The chat's thinking box counts its time from this, so a model that sends no
    # thinking text (Grok 4.6 sends one sentence, at the end) still shows the wait.
    records = [{"event": "message", "agent": "user", "timestamp": "2026-10-13T13:44:01"},
               {"event": "tool_call", "agent": "concierge", "timestamp": "2026-10-13T13:44:20"},
               {"event": "phase_start"}]  # one without a time doesn't count
    assert working_since(records, "2026-10-13T13:40:00") == "2026-10-13T13:44:20"
    assert working_since([], "2026-10-13T13:40:00") == "2026-10-13T13:40:00"


def test_the_build_it_button_shows_a_plan_the_planner_says_is_ready():
    """Michele, 2026-10-23: the button changes look once the Planner says the plan is agreed and ready."""
    preview = {"event": "question_preview", "agent": "planner", "relative_path": "a/b.xml", "branch_name": "x"}
    ready = {"event": "plan_saved", "agent": "planner", "plan": "GOAL", "locked": False, "ready_to_build": True}
    by_hand = {"event": "plan_saved", "agent": "user", "plan": "GOAL 2", "locked": False}
    assert conversation_state([preview, ready])["ready_to_build"]
    assert not conversation_state([preview, ready, by_hand])["ready_to_build"], "a later save undoes it"
    building = {"event": "round_start", "round": 1}
    assert not conversation_state([preview, ready, building])["ready_to_build"], "only while planning"


def test_a_plan_still_a_found_questions_says_build_it_uses_that_question():
    """Michele, 2026-12-03: "it should be more clear that build it in this case doesn't build anything"."""
    from webapp.server.run_host import conversation_state

    plan = "GOAL (non-negotiable): factor a cubic\nSTRUCTURE (non-negotiable): three parts"
    records = [
        {"event": "new_question", "agent": "pipeline", "bank_name": "B", "save_path": "a/a.xml"},
        {"event": "plan_saved", "agent": "planner", "plan": plan},
        {"event": "plan_origin", "agent": "planner", "plan": plan, "title": "Deg 3 factorization"},
    ]
    assert conversation_state(records)["as_is_from"] == "Deg 3 factorization"
    records.append({"event": "plan_saved", "agent": "planner", "plan": plan + "\nFEEDBACK (negotiable): more"})
    assert conversation_state(records)["as_is_from"] == "", "the plan changed: the Author writes from it"


def test_a_question_planned_on_a_draft_already_made_knows_its_bank():
    """2026-12-04, tester on the installed app: a batch question's Add to bank asked nothing (no Community or
    Private choice, no "it closes #N"), because its conversation never knew its bank."""
    from webapp.server.run_host import conversation_state

    records = [{"event": "draft_question", "agent": "pipeline", "bank_name": "B", "save_path": "a/a.xml",
                "branch_name": "question-edit/x"}]
    state = conversation_state(records)
    assert state["question"]["bank_name"] == "B"
    assert state["question"]["relative_path"] == "a/a.xml" and state["question"]["branch_name"] == "question-edit/x"
    assert state["phase"] == "planning"
