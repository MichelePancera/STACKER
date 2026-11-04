"""
ui/session_watch.py: the page's one watcher decides what to redraw from a
small stamp of cheap facts — see that module's docstring (2026-09-30: five
timers redrew the page ~4 times a second while idle). Since 2026-10-02
(cleanup review D5) the stamp reads the session's event stream, in memory,
instead of the log file and the live-thinking file on disk.
"""
from agents.event_stream import WAITING, EventStream
from ui.session_watch import POKE_CSS, POKE_KEYS, panels_to_poke, poke_html, watch_stamp


def _stamp(events, **overrides):
    values = dict(started=True, awaiting=False, finished=False, crashed=False, human_edit_preview=None, enabled=(True,))
    values.update(overrides)
    return watch_stamp(events, **values)


def _stream_with_one_record():
    events = EventStream()
    events.add_record({"event": "message", "agent": "concierge", "message": "hi"})
    return events


def test_a_quiet_tick_redraws_nothing():
    events = _stream_with_one_record()
    first, second = _stamp(events), _stamp(events)
    assert first == second
    assert panels_to_poke(first, second, 1, 1) == []


def test_the_first_look_redraws_nothing():
    """The watcher's first run is part of a full-page run: everything was just drawn."""
    assert panels_to_poke(None, _stamp(EventStream()), None, 0) == []


def test_a_new_record_redraws_the_chat_but_not_the_preview_unless_it_carries_a_question():
    events = _stream_with_one_record()
    before = _stamp(events)
    events.add_record({"event": "message", "agent": "planner", "message": "next"})
    after = _stamp(events)
    assert panels_to_poke(before, after, 1, 1) == ["chat"]
    assert panels_to_poke(before, after, 1, 2) == ["chat", "preview"]


def test_a_run_event_alone_is_not_a_new_record():
    """Waiting/cost/finished events reach the page through the run's own state, not as a transcript line."""
    events = _stream_with_one_record()
    before = _stamp(events)
    events.add(WAITING, waiting=True)
    assert panels_to_poke(before, _stamp(events), 1, 1) == []


def test_the_2026_07_14_race_still_redraws_the_chat():
    """The thread can flag 'waiting for you' a moment before its reply reaches
    the log: each of the two lands as its own change, so each redraws."""
    events = _stream_with_one_record()
    working = _stamp(events)
    flagged = _stamp(events, awaiting=True)
    assert panels_to_poke(working, flagged, 1, 1) == ["chat"]
    events.add_record({"event": "message", "agent": "planner", "message": "reply"})
    assert panels_to_poke(flagged, _stamp(events, awaiting=True), 1, 1) == ["chat"]


def test_live_thinking_redraws_the_chat_each_time_it_changes():
    events = EventStream()
    before = _stamp(events)
    events.set_live_thinking("author", "hmm")
    during = _stamp(events)
    assert panels_to_poke(before, during, 0, 0) == ["chat"]
    events.clear_live_thinking()
    assert panels_to_poke(during, _stamp(events), 0, 0) == ["chat"], "the live bubble must go when the call ends"


def test_an_edit_on_preview_redraws_only_the_preview():
    events = EventStream()
    before = _stamp(events, human_edit_preview={"xml": "<a/>", "based_on": 1})
    after = _stamp(events, human_edit_preview={"xml": "<b/>", "based_on": 1})
    assert panels_to_poke(before, after, 1, 1) == ["preview"]
    same = _stamp(events, human_edit_preview={"xml": "<b/>", "based_on": 1})
    assert panels_to_poke(after, same, 1, 1) == []


def test_before_an_agent_starts_the_chat_is_never_redrawn():
    """It shows the two start buttons, which nothing the watcher sees changes."""
    events = EventStream()
    before = _stamp(events, started=False)
    events.add_record({"event": "question_preview", "agent": "interface", "message": "a pick"})
    assert panels_to_poke(before, _stamp(events, started=False), 0, 0) == []


def test_the_poke_script_clicks_the_hidden_buttons_and_survives_the_sanitiser():
    script = poke_html(["chat", "preview"], nonce=7)
    body = script[len("<script>"):-len("</script>")]
    assert "<" not in body and ">" not in body, "st.html's sanitiser empties a script holding < or >"
    assert f".st-key-{POKE_KEYS['chat']} button" in script and f".st-key-{POKE_KEYS['preview']} button" in script
    assert poke_html(["chat"], nonce=1) != poke_html(["chat"], nonce=2), "the same HTML twice may not run again"
    for key in POKE_KEYS.values():
        assert f".st-key-{key} {{ display: none; }}" in POKE_CSS


def test_the_poke_click_is_stopped_before_it_reaches_the_document():
    """2026-09-30, live (Michele, editing by hand while the Planner thought:
    "if I click on a drop-down like the answer test, it closes automatically
    while I try to look at it"). An open dropdown closes on any click that
    reaches the document, a scripted one included (measured in a real
    browser), and the poke clicked about once a second while an agent
    streamed its thinking. The click must be stopped at #root, where
    Streamlit's own handler still sees it, and the stop removed afterwards
    so the user's own clicks keep working."""
    script = poke_html(["chat"], nonce=3)
    add = script.find("root.addEventListener('click', stop)")
    click = script.find("b.click()")
    remove = script.find("root.removeEventListener('click', stop)")
    assert "e.stopPropagation()" in script
    assert -1 < add < click < remove, "the stop must be on for the poke's click and only for it"
    assert "finally" in script, "a failing click must not leave every later click stopped"
