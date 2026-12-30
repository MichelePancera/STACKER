"""
Tests for agents/live_thinking.py — what lets the UI show an agent's
thinking WHILE a call is still streaming (2026-09-01, Michele: the terminal
showed the Author's live thinking during a multi-minute round while the
browser sat on "Working… ⏳"; he wanted the same view in the UI).

Since 2026-10-02 (cleanup review D5) the thinking in flight lives in the
session's event stream (agents/event_stream.py), not in a side file. Every
path here runs against the test's own isolated session (tests/conftest.py),
so these tests also prove the isolation is inherited.
"""

import os

from agents.live_thinking import clear_live_thinking, read_live_thinking, update_live_thinking
from agents.session import current_session, new_session, use_session


def test_update_then_read_round_trips_the_agent_and_the_text():
    """The writer/reader pair as backend.py and ui/app.py actually use it — including multi-line thinking, which is the common case."""
    update_live_thinking("author", "first line\nsecond line")
    assert read_live_thinking() == ("author", "first line\nsecond line")
    assert read_live_thinking(current_session()) == ("author", "first line\nsecond line")


def test_it_lives_in_the_sessions_stream_and_writes_no_side_file():
    """Cleanup review D5: in memory, beside everything else a front end reads; the old *.live-thinking file is gone."""
    update_live_thinking("author", "some thinking")
    assert current_session().events.live_thinking() == ("author", "some thinking")
    log_dir = os.path.dirname(current_session().log_path)
    assert not [name for name in os.listdir(log_dir) if name.endswith(".live-thinking")]


def test_reading_when_nothing_is_in_flight_is_none_not_an_error():
    """The UI looks every second, mostly when no call is streaming — absence is the normal case and must read cleanly."""
    assert read_live_thinking() is None


def test_thinking_with_no_text_yet_reads_as_none():
    """A call that has started thinking but has only whitespace so far must render as 'nothing yet', not an empty bubble."""
    current_session().events.set_live_thinking("author", "  \n")
    assert read_live_thinking() is None


def test_clear_leaves_nothing_in_flight():
    """After a call finishes, the durable log record takes over — leftover thinking would keep a stale 'live' bubble on screen during the NEXT call's silence."""
    update_live_thinking("author", "some thinking")
    clear_live_thinking()
    assert read_live_thinking() is None


def test_updates_are_throttled_but_the_first_always_lands():
    """One hand-over per streamed token would redraw a page that only looks at 1s for nothing — but the FIRST token of a call must show immediately, not wait out a window."""
    update_live_thinking("author", "one")
    update_live_thinking("author", "one two")  # arrives well inside the 0.5s window
    assert read_live_thinking() == ("author", "one"), "the second update should have been skipped by the throttle"


def test_clear_resets_the_throttle_for_the_next_call():
    """Without the reset, the next call's opening tokens (often <0.5s after the previous call's clear) would be invisibly dropped — its first update must land."""
    update_live_thinking("author", "previous call's thinking")
    clear_live_thinking()
    update_live_thinking("planner", "next call's first token")
    assert read_live_thinking() == ("planner", "next call's first token")


def test_two_sessions_have_their_own_thinking_and_their_own_throttle(tmp_path):
    """Two tabs in one process: one tab's agent thinking must not show in the other, nor eat its throttle window."""
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    bob = new_session(log_path=str(tmp_path / "bob.jsonl"))
    with use_session(alice):
        update_live_thinking("author", "alice's thought")
    with use_session(bob):
        update_live_thinking("planner", "bob's thought")  # inside alice's 0.5s window: must still land
    assert read_live_thinking(alice) == ("author", "alice's thought")
    assert read_live_thinking(bob) == ("planner", "bob's thought")


def test_the_question_can_be_read_while_it_is_written():
    """2026-12-28: a blind tester gave up at 35 seconds of "Writing the question…" with nothing to read."""
    from agents.live_thinking import (clear_live_thinking, question_so_far, read_live_thinking, showing_the_question, update_live_answer,
                                      update_live_thinking)
    answer = "QUESTIONTEXT:\n<p>Differentiate \\(f(x) = {@fx@}\\) &amp; simplify.</p>\n[[input:ans1]] [[validation:ans1]]\n\nQUESTIONVARIABLES:\na: 1;"
    update_live_answer(answer)
    assert read_live_thinking() is None   # only while the Guide asked for it
    with showing_the_question():
        update_live_answer("QUESTIONTEXT:\n<p>Differentiate \\(f(x) = {@f")
        assert read_live_thinking() == ("question", "Differentiate")   # half a formula waits
        # A command is for a formula only, and a plot is a graph (T50, 2026-12-30: "\\square" stood where the graph would be).
        assert question_so_far("QUESTIONTEXT:\n<p>{@plot(f,[x,-5,5])@}</p><p>Give {@n@} and \\({@m@}\\).</p>") == "[graph]\nGive □ and \\(\\square \\)."
        assert question_so_far("QUESTIONTEXT:\n<p>Two</p>\n\nQUESTI") == "Two"   # the next label, half written
        update_live_answer(answer)
        whole = ("question", "Differentiate \\(f(x) = \\square \\) & simplify.\n____")
        assert read_live_thinking() == whole
        clear_live_thinking()                       # the call is over: its text goes into the transcript...
        kept = current_session().events.records_from()[-1]
        assert (kept["event"], kept["message"]) == ("question_so_far", whole[1])
        update_live_thinking("author", "hmm")       # ...and a repair's thinking can be read (hidden until 2026-12-29)
        assert read_live_thinking() == ("author", "hmm")
    assert read_live_thinking() is None
