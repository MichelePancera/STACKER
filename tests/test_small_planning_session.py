"""
Small steps' Planner in the app's conversation (agents/small_planning_session.py, 2026-11-09): with Small
steps in use, a new question is planned by it in the chat, with the same ends as ours' Planner; any other
question, or ours in use, still goes to ours. No model: the small agents reply as the planner bench's
scripted steps do (tests/test_small_planner.py's Agents); no engine; a local bank with no GitHub remote.
"""

import pytest

from agents import pipelines, planning_session
from agents.navigation_request import QuestionSwitchRequested, format_navigation_request, NavigationRequest
from agents.plan_search import PlanIndex
from agents.planning_session import PLAN_LOCKED_LABEL, run_planning_session
from agents.question_bank import read_branch_plan, read_session_files
from agents.small_planner import AGENTS
from agents.small_planning_session import (ASK_FIRST, HAND_EDIT_KEPT, run_small_planning_session,
                                           small_planner_applies)
from tests.test_planning_session import _new_question_session
from tests.test_small_planner import LIBRARY, Agents

REQUEST = "A question on differentiating a power of x."


def _inputs(monkeypatch, replies: list) -> list:
    """The person's messages, one per "You:" prompt; what was asked, kept. Running out is a test failure."""
    asked = []

    def answer(prompt=""):
        asked.append(prompt)
        if not replies:
            raise AssertionError("the conversation asked for more messages than the test gave")
        return replies.pop(0)
    monkeypatch.setattr("builtins.input", answer)
    return asked


def _chat(records) -> list:
    """What the chat shows as the Planner's messages: its "planner" message records."""
    return [r["message"] for r in records if r.get("agent") == "planner" and r.get("event") == "message"]


def _run(session, relative_path, request=REQUEST, **queues):
    agents = Agents(**queues)
    result = run_small_planning_session(session, relative_path, pipelines.get("small_steps"), request=request,
                                        backends={agent: agents for agent in AGENTS}, index=PlanIndex(LIBRARY),
                                        client=object())
    return result, agents


@pytest.fixture
def records(monkeypatch):
    """Every emit() of the test, as the chat would read them."""
    seen = []
    monkeypatch.setattr("agents.small_planning_session.emit",
                        lambda agent, event, message, **details: seen.append({"agent": agent, "event": event,
                                                                               "message": message, **details}))
    monkeypatch.setattr("agents.planning_session.emit",
                        lambda agent, event, message, **details: seen.append({"agent": agent, "event": event,
                                                                               "message": message, **details}))
    return seen


def test_two_yeses_lock_the_plan_on_the_branch_and_hand_it_to_the_build(bank, monkeypatch, records):
    session, relative_path = _new_question_session(bank)
    _inputs(monkeypatch, ["Yes.", "Yes, build it."])
    (plan, responses, languages, settings_change), _agents = _run(session, relative_path)
    assert plan.startswith("GOAL (non-negotiable): the derivative of a power of x")
    assert languages == [] and settings_change == ""
    assert responses, "every small call is a response, for the costs"
    # The chat: the first full plan, then the whole plan for a yes, then ready; each as the Planner's.
    said = _chat(records)
    assert "THE PLAN" in said[0] and "SIMILAR QUESTIONS" in said[0]
    assert len(said) == 3
    # Locked as ours locks: the plan file and a "plan locked" entry, in one commit.
    assert read_branch_plan(session, relative_path).strip() == plan.strip()
    _xml, metadata, _ = read_session_files(session, relative_path)
    assert PLAN_LOCKED_LABEL in metadata
    saved = [r for r in records if r["event"] == "plan_saved"]
    assert saved[-1]["locked"] is True
    # While the whole plan was asked for a yes, it was saved ready to build: the page shows Build it.
    assert any(r.get("ready_to_build") for r in saved if not r["locked"])


def test_build_it_takes_the_plan_as_it_stands_without_asking_the_router(bank, monkeypatch, records):
    session, relative_path = _new_question_session(bank)
    _inputs(monkeypatch, ["start"])           # what the Build it button sends (agents/app_service.py)
    (plan, *_rest), agents = _run(session, relative_path)
    assert plan and plan.startswith("GOAL")
    assert agents.count("plan_router") == 0, "a button is not words to interpret"


def test_stop_in_words_abandons_and_nothing_is_built(bank, monkeypatch, records):
    session, relative_path = _new_question_session(bank)
    _inputs(monkeypatch, ["Let's forget this one."])
    (plan, *_rest), _agents = _run(session, relative_path, plan_router=["stop"])
    assert plan is None
    _xml, metadata, _ = read_session_files(session, relative_path)
    assert "Planning session abandoned" in metadata


def test_with_no_request_it_asks_what_the_question_is_about_first(bank, monkeypatch, records):
    session, relative_path = _new_question_session(bank)
    _inputs(monkeypatch, [REQUEST, "start"])
    (plan, *_rest), _agents = _run(session, relative_path, request="")
    assert _chat(records)[0] == ASK_FIRST
    assert plan.startswith("GOAL")


def test_a_plan_edited_by_hand_is_kept_and_built_as_the_person_wrote_it(bank, monkeypatch, records):
    from agents.question_bank import commit_plan
    session, relative_path = _new_question_session(bank)
    mine = "GOAL (non-negotiable): my own goal, written by hand\n"

    def reply_after_editing(prompt=""):
        replies.pop(0)
        if not replies:
            return "start"
        commit_plan(session, relative_path, mine, "The person's own plan")
        return "Yes."
    replies = [1, 2]
    monkeypatch.setattr("builtins.input", reply_after_editing)
    (plan, *_rest), _agents = _run(session, relative_path)
    assert plan.strip() == mine.strip()
    assert HAND_EDIT_KEPT in _chat(records)
    assert read_branch_plan(session, relative_path).strip() == mine.strip(), "never saved over"


def test_a_switch_from_the_interface_leaves_with_no_further_call(bank, monkeypatch, records):
    session, relative_path = _new_question_session(bank)
    message = format_navigation_request(NavigationRequest(bank_name="Test bank", relative_path="", agent="concierge"))
    _inputs(monkeypatch, [message])
    with pytest.raises(QuestionSwitchRequested):
        _run(session, relative_path)
    _xml, metadata, _ = read_session_files(session, relative_path)
    assert "left" in metadata.lower()


def test_it_plans_only_a_new_question_with_nothing_planned_yet():
    small = pipelines.get("small_steps")
    assert small_planner_applies(small, "", "", "")
    assert not small_planner_applies(small, "<quiz/>", "", ""), "a change to a question: ours"
    assert not small_planner_applies(small, "", "GOAL: x", ""), "a plan saved before: ours resumes it"
    assert not small_planner_applies(small, "", "", "GOAL: x"), "a plan locked before: ours resumes it"
    assert not small_planner_applies(pipelines.get("standard"), "", "", "")


def test_run_planning_session_hands_a_new_question_to_small_steps_planner_only_when_it_is_in_use(bank, monkeypatch):
    session, relative_path = _new_question_session(bank)
    called = []
    monkeypatch.setattr(planning_session, "run_small_planning_session",
                        lambda s, path, pipeline, request="": called.append((path, pipeline.name, request))
                        or ("PLAN", [], [], ""))
    monkeypatch.setenv("PIPELINE", "small_steps")
    assert run_planning_session(session, relative_path, backend=None, request="Derivatives.")[0] == "PLAN"
    assert called == [(relative_path, "small_steps", "Derivatives.")]
    # A pipeline that can't be read plans with ours (the build says why, agents/build_blocks.py).
    monkeypatch.setenv("PIPELINE", "nonesuch")
    assert planning_session._pipeline_planning_small() is None
    monkeypatch.delenv("PIPELINE")
    assert planning_session._pipeline_planning_small() is None
