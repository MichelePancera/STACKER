"""Small steps' build (agents/form_build.py): the form asked, checked and mended, with a scripted model and engine."""

from types import SimpleNamespace

import pytest

from agents import form_build, pipelines
from agents.backend import AgentResponse
from tests.form_example import FORM, FormEngine

SETTINGS = {name: default for name, (_kind, default) in pipelines.BUILD_BLOCKS["one_form"].items()} | {"candidates": 1}


class Model:
    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    def generate(self, **kwargs):
        self.asked.append(kwargs["user_message"])
        return AgentResponse(text=self.replies.pop(0), model="claude-haiku-5-5", input_tokens=0, output_tokens=0)


@pytest.fixture(autouse=True)
def no_solver(monkeypatch):
    settings = SimpleNamespace(get=lambda agent: SimpleNamespace(enabled=agent != "solver"))
    monkeypatch.setattr(form_build, "live_settings", lambda: settings)


def _build(model, engine=None, **settings):
    return form_build.build_form("A plan.", question_title="Q", settings={**SETTINGS, **settings},
                                 stack_api_client=engine or FormEngine(), backends={"form_filler": model, "solver": None})


def test_one_reply_makes_a_question():
    model = Model(FORM)
    result, why = _build(model)
    assert result.succeeded and why is None and len(model.asked) == 1
    assert result.final_xml.count("<prt>") == 1 and result.final_xml.count("<deployedseed>") == 10


def test_only_what_is_wrong_goes_back():
    model = Model(FORM.replace("[[ans1]]", "[[ans1]] [[ans1]]"), "TEXT:\n" + FORM.split("TEXT:\n")[1].split("\nBOX")[0])
    result, _ = _build(model)
    assert result.succeeded and len(result.round_failures) == 1
    assert "WHAT IS WRONG:\n- TEXT: write [[ans1]] once" in model.asked[1] and "YOUR FORM:" in model.asked[1]


def test_an_answer_box_the_form_lacks_goes_to_the_other_block():
    result, why = _build(Model("UNSUPPORTED: a drawing"))
    assert result is None and why == "a drawing"


def test_a_solution_stack_cannot_show_does_not_pass():
    """Nothing else looks at the worked solution: a build passed with "Rendering of text content failed" in it (2026-12-29)."""
    result, _ = _build(Model(FORM), FormEngine("Rendering of text content failed. apply: found u"), rounds=1)
    assert not result.succeeded and "SOLUTION: STACK can't show it as written" in result.round_failures[0].text


def test_an_engine_that_is_away_is_said_at_once():
    class Away(FormEngine):
        def render(self, xml):
            return None, "Could not reach the STACK API"
    model = Model(FORM)
    result, _ = _build(model, Away())
    assert result.stopped_reason == "api_unreachable" and len(model.asked) == 1
