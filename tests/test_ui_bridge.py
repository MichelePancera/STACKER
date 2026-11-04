"""
agents/ui_bridge.py: each UI run answers its input() prompts from its own
channel.

The defect on guard (cleanup review D1, 2026-10-02): install_ui_input()
replaced input() for the whole process with a function tied to ONE run's
queue, so a second browser tab that started its agents took over the
first tab's: from then on the first tab's agents waited on the second
tab's queue. Each test here drives real threads, the way ui/app.py does.
"""

import builtins
import queue
import threading

import pytest

import agents.ui_bridge as ui_bridge
from agents.run_control import RunStopped, stoppable
from agents.ui_bridge import ui_input, wake


@pytest.fixture(autouse=True)
def _restore_input(monkeypatch):
    """The dispatcher replaces builtins.input for the whole process: put the real one back after each test."""
    monkeypatch.setattr(builtins, "input", builtins.input)
    monkeypatch.setattr(ui_bridge, "_fallback_input", ui_bridge._fallback_input)


def _run_in_thread(target) -> dict:
    """Start `target` on its own thread, like ui/app.py's pipeline thread; its result or exception lands in the dict."""
    outcome = {}

    def wrapper():
        try:
            outcome["result"] = target()
        except BaseException as exc:  # RunStopped is a BaseException on purpose
            outcome["raised"] = exc

    outcome["thread"] = threading.Thread(target=wrapper, daemon=True)
    outcome["thread"].start()
    return outcome


def _pipeline(input_queue, awaiting, replies_wanted: int, stop_event=None):
    """A stand-in for the pipeline: asks input() a few times, inside its own channel."""

    def run():
        with ui_input(input_queue, awaiting):
            if stop_event is None:
                return [input("You: ") for _ in range(replies_wanted)]
            with stoppable(stop_event):
                return [input("You: ") for _ in range(replies_wanted)]

    return run


def test_a_second_tab_starting_its_agents_does_not_take_over_the_first_tabs():
    first_queue, first_awaiting = queue.Queue(), threading.Event()
    second_queue, second_awaiting = queue.Queue(), threading.Event()

    first = _run_in_thread(_pipeline(first_queue, first_awaiting, replies_wanted=2))
    assert first_awaiting.wait(2), "the first tab's run never reached its prompt"
    # The second tab starts its agents while the first is waiting for a reply:
    # this is the moment the old process-wide install handed the first tab's
    # agents over to the second tab's queue.
    second = _run_in_thread(_pipeline(second_queue, second_awaiting, replies_wanted=1))
    assert second_awaiting.wait(2), "the second tab's run never reached its prompt"

    second_queue.put("hello from tab two")
    first_queue.put("hello from tab one")
    first_queue.put("tab one again")
    first["thread"].join(2)
    second["thread"].join(2)

    assert first.get("result") == ["hello from tab one", "tab one again"]
    assert second.get("result") == ["hello from tab two"]


def test_the_waiting_flag_is_set_exactly_while_a_run_waits_for_a_reply():
    input_queue, awaiting = queue.Queue(), threading.Event()
    run = _run_in_thread(_pipeline(input_queue, awaiting, replies_wanted=1))
    assert awaiting.wait(2)
    input_queue.put("go on")
    run["thread"].join(2)
    assert run.get("result") == ["go on"]
    assert not awaiting.is_set()


def test_a_thread_without_a_channel_keeps_the_input_it_had_before(monkeypatch):
    """Code that isn't a UI run (a terminal run in the same process) must still get its own input()."""
    monkeypatch.setattr(builtins, "input", lambda prompt="": "typed at the terminal")
    input_queue, awaiting = queue.Queue(), threading.Event()
    run = _run_in_thread(_pipeline(input_queue, awaiting, replies_wanted=1))
    assert awaiting.wait(2)

    # This (test) thread has no channel, though a UI run is live on another.
    assert input("You: ") == "typed at the terminal"

    input_queue.put("for the UI run")
    run["thread"].join(2)
    assert run.get("result") == ["for the UI run"]


def test_starting_many_runs_installs_the_dispatcher_once():
    """If a second install saved the dispatcher itself as "the input() from before", a thread without a channel would loop forever."""
    for _ in range(3):
        with ui_input(queue.Queue(), threading.Event()):
            pass
    assert builtins.input is ui_bridge._dispatching_input
    assert ui_bridge._fallback_input is not ui_bridge._dispatching_input


def test_a_stop_pressed_while_a_run_waits_for_a_reply_ends_it_at_once():
    input_queue, awaiting, stop_event = queue.Queue(), threading.Event(), threading.Event()
    run = _run_in_thread(_pipeline(input_queue, awaiting, replies_wanted=1, stop_event=stop_event))
    assert awaiting.wait(2)

    stop_event.set()
    wake(input_queue)  # what ui/app.py's Stop button does
    run["thread"].join(2)

    assert not run["thread"].is_alive(), "the waiting run didn't notice the Stop"
    assert isinstance(run.get("raised"), RunStopped)
    assert not awaiting.is_set()


def test_a_wake_up_without_a_stop_is_not_taken_as_a_reply():
    input_queue, awaiting, stop_event = queue.Queue(), threading.Event(), threading.Event()
    run = _run_in_thread(_pipeline(input_queue, awaiting, replies_wanted=1, stop_event=stop_event))
    assert awaiting.wait(2)

    wake(input_queue)
    input_queue.put("the real reply")
    run["thread"].join(2)

    assert run.get("result") == ["the real reply"]


def test_waiting_is_also_an_event_on_the_runs_own_stream(tmp_path):
    """Cleanup review D5: a front end that is pushed to sees "waiting" at both ends of a wait, in its own session's stream."""
    from agents.event_stream import WAITING
    from agents.session import new_session, use_session

    session = new_session(log_path=str(tmp_path / "tab.jsonl"))
    input_queue, awaiting = queue.Queue(), threading.Event()

    def run():
        with use_session(session):
            return _pipeline(input_queue, awaiting, replies_wanted=1)()

    outcome = _run_in_thread(run)
    assert awaiting.wait(2)
    input_queue.put("go on")
    outcome["thread"].join(2)
    assert outcome.get("result") == ["go on"]
    waits = [event.data for event in session.events.events_after(0) if event.kind == WAITING]
    assert waits == [{"waiting": True, "prompt_kind": "chat"}, {"waiting": False}]
    assert session.events.record_count() == 0, "waiting is not a line of the transcript"


def test_the_waiting_event_says_which_kind_of_prompt_is_open(tmp_path):
    """Web-app tech plan section 2.2 item 6: a front end draws Continue, yes/no or the chat box from this, not from a guess."""
    from agents.event_stream import WAITING
    from agents.session import new_session, use_session

    session = new_session(log_path=str(tmp_path / "tab.jsonl"))
    input_queue, awaiting, open_prompt = queue.Queue(), threading.Event(), {}
    seen = []

    def run():
        with use_session(session), ui_input(input_queue, awaiting, open_prompt):
            input("Press Enter to continue (or change a setting above first): ")
            input("Delete the whole branch instead? (yes/no): ")
            return input("You: ")

    outcome = _run_in_thread(run)
    for _ in range(3):
        assert awaiting.wait(2)
        seen.append(open_prompt["kind"])  # written before the run shows as waiting
        awaiting.clear()
        input_queue.put("x")
    outcome["thread"].join(2)
    assert seen == ["build_pause", "yes_no", "chat"]
    kinds = [e.data["prompt_kind"] for e in session.events.events_after(0) if e.kind == WAITING and e.data["waiting"]]
    assert kinds == seen


def test_every_prompt_in_the_pipeline_has_the_kind_its_answer_needs():
    """
    The kind is read off the prompt's text, so a reworded prompt must not
    silently become a chat turn: this reads the pipeline's own input() calls.
    """
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parent.parent / "agents"
    found = []
    for name in ("concierge_session.py", "planning_session.py", "planned_authoring.py"):
        source = (root / name).read_text(encoding="utf-8")
        # input( followed by one or more string literals (a long prompt is split over lines).
        for match in re.finditer(r'\binput\(\s*((?:"[^"]*"\s*)+)\)', source):
            text = "".join(re.findall(r'"([^"]*)"', match.group(1)))
            found.append((name, text[:20], ui_bridge.prompt_kind_of(text)))
    assert sorted(found) == sorted([
        ("concierge_session.py", "You: ", "chat"),
        ("planning_session.py", "You: ", "chat"),
        ("planning_session.py", "You: ", "chat"),
        ("planned_authoring.py", "Press Enter to conti", "build_pause"),
        ("planned_authoring.py", "\\nThis session's bra", "yes_no"),
    ])
