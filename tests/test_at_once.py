"""question_bank.at_once: reads of the local copy, several at a time (35 drafts took 18 s, 2026-12-28)."""

import contextvars
import threading

import pytest

from agents.question_bank import at_once

WHO = contextvars.ContextVar("who", default="nobody")


def test_in_order_together_and_as_the_same_person():
    together = threading.Barrier(3, timeout=10)
    WHO.set("robin")

    def read(n):
        together.wait()     # passes only if three run at the same time
        return n, WHO.get()
    assert at_once(read, [3, 1, 2]) == [(3, "robin"), (1, "robin"), (2, "robin")]
    assert at_once(str, []) == []


def test_a_failure_is_raised_as_before():
    with pytest.raises(ZeroDivisionError):
        at_once(lambda n: 1 / n, [1, 0])
