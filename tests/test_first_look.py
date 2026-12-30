"""The question's text and values on show while the rest is being written (agents/first_look.py, 2026-12-29)."""

import time
from types import SimpleNamespace

from agents import first_look
from agents.live_thinking import update_live_answer
from agents.session import current_session

START = "QUESTIONTEXT:\n<p>Simplify \\({@ex@}\\).</p>\n<p>[[input:ans1]] [[validation:ans1]]</p>\n\nQUESTIONVARIABLES:\na: rand(5)+1;\nex: a/2;"


class Stack:
    def __init__(self, error=None):
        self.asked, self.error = [], error

    def render(self, xml):
        self.asked.append(xml)
        return {"questionrender": "<p>Simplify \\({3/2}\\).</p>"}, self.error


def _looks():
    return [r for r in current_session().events.records_from() if r["event"] == "first_look"]


def test_the_text_with_its_values_shows_while_the_boxes_and_the_marking_are_still_being_written():
    stack = Stack()
    update_live_answer(START + "\n\nINPUTS:\n")
    assert not stack.asked, "only while a build runs"
    with first_look.watching(stack):
        update_live_answer(START)  # the variables may not be finished
        assert not stack.asked
        for more in ("\n\nGENERALFEEDBACK:", "\n\nGENERALFEEDBACK:\n<p>Half", "\n\nGENERALFEEDBACK:\n<p>Half of it"):
            update_live_answer(START + more)
        for _ in range(100):
            if _looks():
                break
            time.sleep(0.02)
    assert len(stack.asked) == 1, "asked once for the same text and values"
    xml = stack.asked[0]
    assert "a: rand(5)+1;" in xml and "[[input" not in xml and "[[validation" not in xml and "GENERALFEEDBACK" not in xml
    look, = _looks()
    assert "Simplify" in look["message"] and look["xml"] == xml


def test_a_later_version_gives_a_new_look_and_a_failed_one_says_nothing():
    stack = Stack()
    with first_look.watching(stack):
        first_look.look(START, whole=True, wait=True)
        first_look.look(START, whole=True, wait=True)
        first_look.look(START.replace("rand(5)", "rand(9)"), whole=True, wait=True)
    assert len(_looks()) == 2
    with first_look.watching(Stack(error="no")):
        first_look.look(START.replace("rand(5)", "rand(7)"), whole=True, wait=True)
    with first_look.watching(SimpleNamespace()):  # a client that can't
        first_look.look(START.replace("rand(5)", "rand(8)"), whole=True, wait=True)
    assert len(_looks()) == 2


def test_a_variable_in_capitals_is_not_the_next_section():
    """T50, 2026-12-30: the variables were cut before the graph's, and its name stood in the text for the picture."""
    from agents.first_look import text_and_variables
    fields = "QUESTIONTEXT:\n{@graph@}\nQUESTIONVARIABLES:\nh: 2;\nY: 3;\ngraph: plot(x^2,[x,-1,1]);\n"
    assert text_and_variables(fields) is None   # still being written
    assert "graph: plot" in text_and_variables(fields + "INPUT ans1:\n")[1]
