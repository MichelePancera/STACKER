"""
agents/event_stream.py — one session's live events, in memory (cleanup
review D5, 2026-10-02): what the page reads instead of re-reading the log
file, and what a web app would push to the browser.
"""

import threading

import pytest

from agents.event_stream import (
    COST,
    FINISHED,
    MESSAGE,
    STATUS,
    THINKING,
    TOOL_CALL,
    WAITING,
    EventStream,
    kind_of_record,
)


def _record(event, agent="planner", message="text", **details):
    return {"timestamp": "2026-10-02T10:00:00", "agent": agent, "event": event, "message": message, **details}


def test_every_log_record_becomes_a_typed_transcript_event():
    stream = EventStream()
    kinds = [stream.add_record(_record(event)).kind for event in ("message", "thinking", "tool_call", "round_start", "draft_ready")]
    assert kinds == [MESSAGE, THINKING, TOOL_CALL, STATUS, STATUS]
    assert kind_of_record({"event": "check_passed"}) == STATUS


def test_records_come_back_in_order_from_any_index():
    """A sitting reads from where it began (its start index), as it used to read from a byte offset in the file."""
    stream = EventStream()
    for number in range(3):
        stream.add_record(_record("message", message=f"m{number}"))
    assert stream.record_count() == 3
    assert [r["message"] for r in stream.records_from(0)] == ["m0", "m1", "m2"]
    assert [r["message"] for r in stream.records_from(2)] == ["m2"]
    assert stream.records_from(3) == []


def test_a_record_reads_back_exactly_as_the_log_file_would_give_it():
    """The page must see what it saw when it parsed the file: a JSON round trip, so tuples are lists and number keys strings."""
    stream = EventStream()
    details = {"pair": (1, 2), "by_number": {1: "one"}}
    stream.add_record(_record("status", **details))
    stored = stream.records_from(0)[0]
    assert stored["pair"] == [1, 2]
    assert stored["by_number"] == {"1": "one"}


def test_a_caller_changing_its_dict_after_emit_cannot_change_the_record():
    stream = EventStream()
    record = _record("tool_call", tool_input={"bank_name": "A"})
    stream.add_record(record)
    record["tool_input"]["bank_name"] = "B"
    record["message"] = "changed"
    stored = stream.records_from(0)[0]
    assert stored["tool_input"] == {"bank_name": "A"} and stored["message"] == "text"


def test_run_events_are_in_the_stream_but_not_in_the_transcript():
    stream = EventStream()
    stream.add_record(_record("message"))
    stream.add(WAITING, waiting=True)
    stream.add(COST, agent="planner", model="m", cost_usd=0.01, seconds=1.0)
    stream.add_record(_record("message", message="second"))
    stream.add(FINISHED, outcome="finished")
    assert [event.kind for event in stream.events_after(0)] == [MESSAGE, WAITING, COST, MESSAGE, FINISHED]
    assert [event.seq for event in stream.events_after(0)] == [1, 2, 3, 4, 5]
    assert [event.kind for event in stream.events_after(3)] == [MESSAGE, FINISHED]
    assert stream.record_count() == 2, "a run event is not a line of the transcript"
    assert stream.last_seq() == 5


def test_a_transcript_line_cannot_bypass_emit_as_a_run_event():
    """Only emit() writes transcript lines, so the log file stays the full record of them."""
    with pytest.raises(ValueError):
        EventStream().add(MESSAGE, message="hi")


def test_the_thinking_in_flight_is_one_slot_with_a_version_that_moves():
    stream = EventStream()
    assert stream.live_thinking() is None and stream.live_version == 0
    stream.set_live_thinking("author", "first")
    stream.set_live_thinking("author", "first and more")
    assert stream.live_thinking() == ("author", "first and more")
    assert stream.live_version == 2
    stream.clear_live_thinking()
    assert stream.live_thinking() is None and stream.live_version == 3
    stream.clear_live_thinking()
    assert stream.live_version == 3, "clearing nothing is not a change the page should redraw for"


def test_waiting_for_news_times_out_quietly_when_nothing_happens():
    stream = EventStream()
    assert stream.wait_for_news(after_seq=0, live_version=0, timeout=0.05) is False


def test_waiting_for_news_wakes_on_an_event_from_another_thread():
    """What a web server's push loop does: sleep until the agents' thread adds something."""
    stream = EventStream()
    woke = {}

    def wait():
        woke["news"] = stream.wait_for_news(after_seq=0, live_version=0, timeout=5)

    waiter = threading.Thread(target=wait)
    waiter.start()
    stream.add_record(_record("message"))
    waiter.join(5)
    assert woke == {"news": True}


def test_waiting_for_news_wakes_when_the_thinking_in_flight_changes():
    stream = EventStream()
    timer = threading.Timer(0.05, lambda: stream.set_live_thinking("planner", "hmm"))
    timer.start()
    assert stream.wait_for_news(after_seq=0, live_version=0, timeout=5) is True
    timer.join()


def test_two_threads_adding_at_once_lose_nothing_and_keep_one_order():
    """The agents' thread and the page's thread (the user's own lines) both add."""
    stream = EventStream()

    def add_many(agent):
        for number in range(300):
            stream.add_record(_record("message", agent=agent, message=str(number)))

    threads = [threading.Thread(target=add_many, args=(agent,)) for agent in ("planner", "user")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    events = stream.events_after(0)
    assert [event.seq for event in events] == list(range(1, 601))
    assert stream.record_count() == 600
    for agent in ("planner", "user"):
        assert [r["message"] for r in stream.records_from(0) if r["agent"] == agent] == [str(n) for n in range(300)]
