"""
agents/run_control.py: the UI's Stop button (cleanup review D2,
2026-10-02). A run checks its Stop at safe points and unwinds itself by
raising RunStopped, which, like Ctrl+C, the pipeline's own error handling
must not swallow.
"""

import threading
import time

import pytest

from agents.run_control import RunStopped, check_stop, sleep_unless_stopped, stop_requested, stoppable


def test_a_run_without_a_stop_never_stops():
    """Every terminal run: check_stop() is free and never raises."""
    assert not stop_requested()
    check_stop()


def test_a_run_stops_once_its_stop_is_set():
    stop_event = threading.Event()
    with stoppable(stop_event):
        check_stop()
        stop_event.set()
        assert stop_requested()
        with pytest.raises(RunStopped):
            check_stop()
    # Outside the block, the run's Stop no longer applies.
    assert not stop_requested()


def test_a_stop_is_not_caught_by_the_pipelines_except_exception():
    """The pipeline catches Exception on purpose in many places; a Stop must get past all of them to the top of the run."""
    stop_event = threading.Event()
    stop_event.set()
    with stoppable(stop_event):
        with pytest.raises(RunStopped):
            try:
                check_stop()
            except Exception:
                pytest.fail("a Stop was caught as an ordinary error")


def test_each_thread_has_its_own_stop():
    """Two tabs' runs are two threads: pressing Stop in one must not stop the other."""
    stopped_event, other_event = threading.Event(), threading.Event()
    stopped_event.set()
    seen = {}

    def run(name, event):
        with stoppable(event):
            seen[name] = stop_requested()

    threads = [threading.Thread(target=run, args=("stopped", stopped_event)),
               threading.Thread(target=run, args=("other", other_event))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(2)
    assert seen == {"stopped": True, "other": False}


def test_a_stop_cuts_a_retry_wait_short():
    stop_event = threading.Event()
    threading.Timer(0.05, stop_event.set).start()
    started = time.monotonic()
    with stoppable(stop_event):
        with pytest.raises(RunStopped):
            sleep_unless_stopped(30)
    assert time.monotonic() - started < 5


def test_a_wait_without_a_stop_is_an_ordinary_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(time, "sleep", slept.append)
    sleep_unless_stopped(1.5)
    assert slept == [1.5]
