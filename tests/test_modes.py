"""agents/modes.py: the way of working picked for one request (Quick, Careful, Small steps, Analyze), and where it reaches."""

import pytest

from agents import concierge, modes, pipelines
from agents.session import new_session, use_session


def _in(mode):
    session = new_session(write_log_file=False)
    session.way.mode = mode
    return use_session(session)


def _tools():
    return {tool["name"] for tool in concierge.build_concierge_tools()}


@pytest.fixture(autouse=True)
def _nothing_chosen(monkeypatch, tmp_path):
    monkeypatch.setenv("MY_PIPELINES_DIR", str(tmp_path))
    monkeypatch.delenv("PIPELINE", raising=False)


@pytest.mark.parametrize("mode, pipeline", [("", "standard"), (modes.LIGHTNING, "standard"), ("standard", "standard"),
                                            ("small_steps", "small_steps"), ("finest", "finest"), ("analysis", "analysis")])
def test_a_request_works_with_the_pipeline_picked_for_it(mode, pipeline):
    with _in(mode):
        assert pipelines.chosen_name() == pipeline
    assert pipelines.chosen_name() == "standard", "nobody else's request changes"


def test_the_one_in_use_stays_what_no_pick_works_with(monkeypatch):
    monkeypatch.setenv("PIPELINE", "small_steps")
    with _in(modes.LIGHTNING):
        assert pipelines.chosen_name() == "small_steps" == pipelines.in_use_name()
    with _in("standard"):
        assert pipelines.chosen_name() == "standard" and pipelines.in_use_name() == "small_steps"


def test_only_the_ways_that_plan_first_take_the_guide_its_writing_at_once():
    at_once, sets = {"write_now"}, {"write_several", "change_set"}
    for mode in ("", modes.LIGHTNING, "analysis"):
        with _in(mode):
            assert at_once | sets <= _tools()
    for mode in ("standard", "small_steps", "finest"):
        with _in(mode):
            found = _tools()
            assert (sets <= found) == (mode == "standard"), "Careful lists a set first; another pipeline builds its own way"
            assert not at_once & found and {"start_new_question", "start_work_on_question", "check_question"} <= found


def test_analyze_gives_the_guide_the_analysis_and_only_then():
    with _in("analysis"):
        assert "analyze" in _tools()
    with _in("standard"):
        assert "analyze" not in _tools()


def test_what_the_guide_is_told_and_what_is_no_way_of_working():
    assert modes.note("") == modes.note(modes.LIGHTNING) == modes.note("no such") == ""
    assert "whose list waits" in modes.note("standard") and "Coordinator" in modes.note("small_steps")
    assert "picked Careful" in modes.note("standard") and "`analyze`" in modes.note("analysis")
    assert modes.known("") and modes.known("small_steps") and not modes.known("no such")
