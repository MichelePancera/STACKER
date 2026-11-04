"""
agents/display_projection.py: what a browser is sent for each event of a
sitting (web-app tech plan section 2.2 item 4). The dev UI decides the
same while drawing (ui/chat_panel.py); a web page must get it decided, and
must never see the server's folders.
"""

from agents.display_projection import (
    LIVE_THINKING_CHARS,
    THINKING_CHARS,
    live_thinking_for_browser,
    project_event,
    project_record,
)
from agents.event_stream import Event


def _record(event, message="", agent="planner", **details):
    return {"timestamp": "2026-10-07T10:00:00", "agent": agent, "event": event, "message": message, **details}


def test_the_servers_folders_never_reach_a_browser_and_the_xml_goes_by_reference():
    """Regression (tech plan section 2.2 item 4): records carry bank_root and worktree_path, folders on the server."""
    record = _record("human_edit", "Human edit committed", agent="user", xml="<quiz/>", relative_path="q.xml",
                     bank_root="C:/banks/b", worktree_path="C:/banks/b/.wt/x", branch_name="edit/q")
    shown = project_record(record)
    assert shown["has_xml"] is True and "xml" not in shown and "xml" not in shown["details"]
    assert shown["details"] == {"relative_path": "q.xml", "branch_name": "edit/q"}
    assert "C:/banks" not in repr(shown)


def test_replies_are_bubbles_and_the_retrievers_or_an_empty_one_are_hidden():
    assert project_record(_record("message", "Hello", agent="concierge"))["show"] == "bubble"
    assert project_record(_record("message", "SELECTED: a.md", agent="retriever")) is None
    assert project_record(_record("message", "   ", agent="planner")) is None


def test_thinking_is_cut_to_the_reading_window_and_the_pause_has_its_own_look():
    thinking = project_record(_record("thinking", "x" * (THINKING_CHARS + 50)))
    assert thinking["show"] == "thinking" and thinking["text"] == "x" * THINKING_CHARS + "… (truncated)"
    assert project_record(_record("build_round_pause", "Continuing with author=on"))["show"] == "pause"
    assert project_record(_record("round_start", "Round 1"))["show"] == "status"


def test_the_approving_call_is_shown_without_its_final_description():
    call = _record("tool_call", "submit_review_decision", tool_name="submit_review_decision",
                   tool_input={"decision": "approve", "final_description": "long text"})
    assert project_record(call)["details"]["tool_input"] == {"decision": "approve"}


def test_run_events_cost_is_never_sent_and_a_crash_is_plain_words_only():
    assert project_event(Event(1, "cost", {"cost_usd": 0.12})) is None
    waiting = project_event(Event(2, "waiting", {"waiting": True, "prompt_kind": "build_pause"}))
    assert waiting == {"seq": 2, "kind": "waiting", "waiting": True, "prompt_kind": "build_pause"}
    crash = project_event(Event(3, "error", {"error": "KeyError: sk-ant-secret", "traceback": "File C:/x.py"}),
                          crash_text="Something went wrong.")
    assert crash == {"seq": 3, "kind": "error", "message": "Something went wrong."}
    assert project_event(Event(4, "finished", {"outcome": "stopped"}))["outcome"] == "stopped"


def test_the_thinking_in_flight_keeps_its_last_20000_characters():
    assert live_thinking_for_browser(None) is None
    shown = live_thinking_for_browser(("author", "a" * 10 + "b" * LIVE_THINKING_CHARS))
    assert shown["agent"] == "author" and shown["text"] == "(…) " + "b" * LIVE_THINKING_CHARS


def test_a_crash_and_a_tidy_up_keep_their_technical_text_on_the_server():
    """The session's log keeps git's own words (finding 2 of the live batch test); the browser never gets them."""
    from agents.display_projection import project_record
    crashed = project_record({"agent": "pipeline", "event": "crashed", "message": "The run stopped on an error.",
                              "error": "RuntimeError: Command failed: git push C:/x", "traceback": "Traceback ..."})
    left = project_record({"agent": "pipeline", "event": "tidy_up_left", "message": "Merged; part of the tidy-up is left.",
                           "tidy_up_errors": ["its working folder (Permission denied: C:/x)"]})
    assert crashed is None, "the run's own error event already tells the browser"
    assert "C:/x" not in str(left) and left["text"] == "Merged; part of the tidy-up is left."
