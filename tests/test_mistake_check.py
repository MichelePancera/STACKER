"""
The second computation of the named mistakes (agents/mistake_check.py, 2026-11-05): a model that saw only
each mistake's description recomputes it on a drawn variant, and the engine compares the two values.
No model and no engine here: a fake backend replies from a queue, and a fake engine answers the probe
from a table of the core's values, as STACK would.
"""

import re
from types import SimpleNamespace

from agents.definitions import agent_prompt
from agents.mistake_check import (RECOMPUTE_VARIANTS, Disagreement, disagreement_message, parse_recomputed,
                                  recompute_mistakes)
from agents.small_steps_format import Answer, Core, Mistake

QUESTION = """<question type="stack">
<questiontext format="html">
<text><![CDATA[<p>Differentiate \\(f(x) = {@fx@}\\).</p><p>[[input:ans1]] [[validation:ans1]]</p>]]></text>
</questiontext>
<questionvariables><text>a: rand(5)+2; fx: x^a; ta1: a*x^(a-1); m1_1: x^(a-1); m1_2: a*x^a;</text></questionvariables>
<deployedseed>SEED</deployedseed>
</question>"""


def _variant(seed: str, a: int) -> tuple:
    """(the question with one variant deployed, its render), as the blind solver's _solver_variants gives them."""
    data = {"questionrender": f"<p>Differentiate \\(f(x) = {{x^{a}}}\\).</p><p>[[input:ans1]] [[validation:ans1]]</p>",
            "questionnote": f"\\(a = {{{a}}}\\)"}
    return QUESTION.replace("SEED", seed), data


VARIANTS = [_variant("1", 3), _variant("2", 4)]

CORE = Core(
    variables="a: rand(5)+2; fx: x^a; ta1: a*x^(a-1); m1_1: x^(a-1); m1_2: a*x^a;",
    answers=[Answer("ans1", "algebraic", "ta1", "the derivative of f")],
    mistakes=[Mistake("m1_1", "ans1", "0", "forgot to bring the exponent down"),
              Mistake("m1_2", "ans1", "0", "kept the exponent as it was")],
)

# The core's values of its mistakes on each variant, as Maxima prints them.
VALUES = {"1": {"m1_1": "x^2", "m1_2": "3*x^3"}, "2": {"m1_1": "x^3", "m1_2": "4*x^4"}}


class FakeBackend:
    """Replies from a queue (a reply that is an Exception is raised), every call kept."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.replies.pop(0) if self.replies else ""
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(text=reply)


class FakeEngine:
    """
    STACK's render as far as the probe needs it: each `(second(ATAlgEquiv(theirs,m1_1)) or ...)` is true
    when `theirs` is the core's value on the deployed variant, written as it is or in a form listed in
    `same` (what the real engine finds equal in value); a value in `unparseable` breaks the whole question
    text, as `2x` does on the real engine; `down` is an engine that doesn't answer.
    """

    def __init__(self, values=VALUES, same=None, unparseable=(), down=False):
        self.values, self.same, self.unparseable, self.down = values, same or {}, set(unparseable), down
        self.rendered = []

    def render(self, xml):
        self.rendered.append(xml)
        if self.down:
            return None, "Could not reach the STACK-API"
        seed = re.search(r"<deployedseed>(\w+)</deployedseed>", xml).group(1)
        probe = re.search(r"MCHECK\{@\[(.*)\]@\}MCHECK(.*?)MCHECK</p>", xml, re.S)
        pairs = re.findall(r"\(second\(ATAlgEquiv\((.*?),(\w+)\)\) or", probe.group(1))
        if any(theirs in self.unparseable for theirs, _ in pairs):
            return None, "Error(s) in question-text: You seem to be missing * characters."
        ours = self.values[seed]
        verdicts = [r"\mathbf{True}" if theirs in (ours.get(name), self.same.get((seed, name))) else r"\mathbf{False}"
                    for theirs, name in pairs]
        shown = "MCHECK".join(ours.get(name, name) for name in re.findall(r"\{#(\w+)#\}", probe.group(2)))
        render = f"<p>MCHECK\\({{\\left[ {' , '.join(verdicts)} \\right]}}\\)MCHECK{shown}MCHECK</p><p>Differentiate.</p>"
        return {"questionrender": render}, None


def _probes(engine) -> list:
    """What each render asked the engine to compare: (theirs, mistake) pairs."""
    return [re.findall(r"\(second\(ATAlgEquiv\((.*?),(\w+)\)\) or", xml) for xml in engine.rendered]


# --- Agreement ------------------------------------------------------------------------------------

def test_mistakes_that_agree_on_both_variants_say_nothing():
    backend = FakeBackend("m1_1 | x^2\nm1_2 | 3*x^3", "m1_1 | x^3\nm1_2 | 4*x^4")
    engine = FakeEngine()
    assert recompute_mistakes(CORE, VARIANTS, backend, engine) == []
    assert len(backend.calls) == 2 and len(engine.rendered) == 2, "one call and one render a variant"
    seen = backend.calls[0]["user_message"]
    assert "x^3" in seen and "[[input:ans1]]" in seen, "the question as a student sees it, drawn values in"
    assert "m1_1, on ans1: forgot to bring the exponent down" in seen
    assert "m1_1 | <what that student would type>" in seen
    assert "x^(a-1)" not in seen and "ta1" not in seen, "never the Maxima author's work"
    assert backend.calls[0]["system_prompt"] == agent_prompt("solver"), "the blind solver's own system prompt"


def test_the_two_values_are_compared_by_the_engine_not_as_strings():
    """`x*x` is x^2 in value: the engine says so (ATAlgEquiv), a string comparison wouldn't."""
    backend = FakeBackend("m1_1 | x*x\nm1_2 | 3*x^3", "m1_1 | x^3\nm1_2 | 4*x^4")
    engine = FakeEngine(same={("1", "m1_1"): "x*x"})
    assert recompute_mistakes(CORE, VARIANTS, backend, engine) == []
    assert ("x*x", "m1_1") in _probes(engine)[0], "the recomputed value goes to the engine as written"


def test_a_line_written_the_solver_s_way_or_dressed_up_still_reads():
    assert parse_recomputed("**m1_1:** `x^2`.\n- m1_2 | 3*x^3\nm9_9 | 1", ["m1_1", "m1_2"]) == \
        {"m1_1": "x^2", "m1_2": "3*x^3"}
    assert parse_recomputed("m1_1 | ?\nm1_2 | 3*x^3", ["m1_1", "m1_2"]) == {"m1_2": "3*x^3"}, "`?` is a line left out"


# --- Disagreement ---------------------------------------------------------------------------------

def test_a_mistake_that_isn_t_what_its_description_gives_is_told_to_the_maxima_author():
    backend = FakeBackend("m1_1 | x^2\nm1_2 | 3*x^3", "m1_1 | x^3\nm1_2 | 4*x^3")
    found = recompute_mistakes(CORE, VARIANTS, backend, FakeEngine())
    assert found == [Disagreement("m1_2", 2, "4*x^3", "4*x^4", "kept the exponent as it was", " (a = 4)")]
    message = disagreement_message(found)
    assert "m1_2 (kept the exponent as it was)" in message
    assert "`4*x^3` on variant 2 (a = 4)" in message and "yours gives `4*x^4`" in message
    assert message.rstrip().endswith("reply only KEEP; otherwise reply the core, fixed.")
    assert disagreement_message([]) == ""


def test_at_most_two_variants_are_recomputed():
    backend = FakeBackend("m1_1 | x^2\nm1_2 | 3*x^3", "m1_1 | x^3\nm1_2 | 4*x^4", "m1_1 | 0\nm1_2 | 0")
    engine = FakeEngine(values={**VALUES, "3": {"m1_1": "x^4", "m1_2": "5*x^5"}})
    assert recompute_mistakes(CORE, VARIANTS + [_variant("3", 5)], backend, engine) == []
    assert len(backend.calls) == RECOMPUTE_VARIANTS == 2


def test_a_mistake_the_question_doesn_t_define_is_not_a_disagreement():
    """Maxima prints an undefined name as itself: there is no value to compare, and the core's checks say so."""
    values = {"1": {"m1_1": "x^2"}, "2": {"m1_1": "x^3"}}
    backend = FakeBackend("m1_1 | x^2\nm1_2 | 3*x^3", "m1_1 | x^3\nm1_2 | 4*x^4")
    assert recompute_mistakes(CORE, VARIANTS, backend, FakeEngine(values=values)) == []


# --- An unreadable reply ---------------------------------------------------------------------------

def test_a_reply_that_doesn_t_read_is_sent_back_once():
    backend = FakeBackend("I think the student would get x squared.", "m1_1 | x^2\nm1_2 | 3*x^3",
                          "m1_1 | x^3\nm1_2 | 4*x^4")
    assert recompute_mistakes(CORE, VARIANTS, backend, FakeEngine()) == []
    assert len(backend.calls) == 3
    assert "YOUR LAST REPLY DIDN'T READ" in backend.calls[1]["user_message"]


def test_a_reply_that_doesn_t_read_twice_is_left_out_quietly():
    backend = FakeBackend("no idea", "still no idea", "m1_1 | x^3\nm1_2 | 4*x^3")
    engine = FakeEngine()
    found = recompute_mistakes(CORE, VARIANTS, backend, engine)
    assert [(d.mistake, d.variant) for d in found] == [("m1_2", 2)], "the other variant is still checked"
    assert len(backend.calls) == 3 and len(engine.rendered) == 1, "nothing rendered for the unread variant"


def test_a_model_that_fails_stops_nothing():
    backend = FakeBackend(RuntimeError("rate limited"), RuntimeError("rate limited"))
    assert recompute_mistakes(CORE, VARIANTS, backend, FakeEngine()) == []


# --- The engine -----------------------------------------------------------------------------------

def test_a_value_the_engine_can_t_read_leaves_the_others_compared():
    """`2x` breaks the whole question text on STACK: each value is then tried alone."""
    backend = FakeBackend("m1_1 | 2x\nm1_2 | 3*x^2", "m1_1 | x^3\nm1_2 | 4*x^4")
    engine = FakeEngine(unparseable={"2x"})
    found = recompute_mistakes(CORE, VARIANTS, backend, engine)
    assert [(d.mistake, d.variant, d.theirs) for d in found] == [("m1_2", 1, "3*x^2")]


def test_an_engine_that_doesn_t_answer_says_nothing():
    backend = FakeBackend("m1_1 | 0\nm1_2 | 0", "m1_1 | 0\nm1_2 | 0")
    assert recompute_mistakes(CORE, VARIANTS, backend, FakeEngine(down=True)) == []


def test_a_value_that_would_run_as_maxima_never_reaches_the_engine():
    backend = FakeBackend("m1_1 | ta1: 0\nm1_2 | 1; kill(all)", "m1_1 | x@y\nm1_2 | 4*x^4")
    engine = FakeEngine()
    assert recompute_mistakes(CORE, VARIANTS, backend, engine) == []
    assert _probes(engine) == [[("4*x^4", "m1_2")]], "the first variant had nothing safe to render"


# --- Nothing to check -----------------------------------------------------------------------------

def test_no_mistakes_no_call():
    backend, engine = FakeBackend(), FakeEngine()
    core = Core(variables=CORE.variables, answers=CORE.answers, mistakes=[])
    assert recompute_mistakes(core, VARIANTS, backend, engine) == []
    assert recompute_mistakes(CORE, [], backend, engine) == []
    assert not backend.calls and not engine.rendered


def test_a_choice_box_s_mistakes_are_left_to_the_blind_solver():
    core = Core(variables="ta1: [[1,true,\"1\"],[2,false,\"2\"]];", answers=[Answer("ans1", "radio", "ta1", "pick")],
                mistakes=[Mistake("m1_1", "ans1", "0", "picked the other one")])
    backend = FakeBackend()
    assert recompute_mistakes(core, VARIANTS, backend, FakeEngine()) == []
    assert not backend.calls


def test_each_response_is_kept_for_the_build_s_cost():
    responses = []
    backend = FakeBackend("m1_1 | x^2\nm1_2 | 3*x^3", "m1_1 | x^3\nm1_2 | 4*x^4")
    recompute_mistakes(CORE, VARIANTS, backend, FakeEngine(), system_prompt="the solver's", responses=responses)
    assert len(responses) == 2 and backend.calls[0]["system_prompt"] == "the solver's"


# --- Review fixes (2026-11-05) --------------------------------------------------------------------

def test_two_exact_values_are_compared_exactly_the_tolerance_only_for_decimals():
    """
    Between exact values the 1% tolerance hid real defects: 1009 against 1000, or a sample size of 384
    against the core's 385, counted as agreeing. Tried on the local engine with the new verdict: 1009 vs
    1000 and 384 vs 385 differ; 0.33 vs 1/3, 1/3 vs 0.3333 and 5*x/2 vs 2.5*x still agree.
    """
    from agents.mistake_check import NUMBER_TOLERANCE, _verdict
    verdict = _verdict("1009", "m1_1")
    exact, tolerant = verdict.split(" or ", 1)
    assert exact == "(second(ATAlgEquiv(1009,m1_1))"
    # The ATNumRelative leg runs only when one of the two holds a decimal (rationalize changes it).
    assert tolerant == ("((not(is(rationalize(1009)=1009)) or not(is(rationalize(m1_1)=m1_1))) and "
                        f"second(ATNumRelative(1009,m1_1,{NUMBER_TOLERANCE}))))")


def test_how_many_values_were_compared_is_said_so_nothing_compared_is_no_agreement():
    agreed = recompute_mistakes(CORE, VARIANTS, FakeBackend("m1_1 | x^2\nm1_2 | 3*x^3", "m1_1 | x^3\nm1_2 | 4*x^4"),
                                FakeEngine())
    assert agreed == [] and agreed.compared == 4, "two mistakes on two variants"
    failed = recompute_mistakes(CORE, VARIANTS, FakeBackend(RuntimeError("rate limited"), RuntimeError("rate limited")),
                                FakeEngine())
    assert failed == [] and failed.compared == 0, "a model that failed compared nothing"
    unread = recompute_mistakes(CORE, VARIANTS, FakeBackend("no idea", "no idea", "still", "nothing"), FakeEngine())
    assert unread.compared == 0
    down = recompute_mistakes(CORE, VARIANTS, FakeBackend("m1_1 | 0\nm1_2 | 0", "m1_1 | 0\nm1_2 | 0"), FakeEngine(down=True))
    assert down.compared == 0, "an engine that refused every value compared nothing"
    undefined = recompute_mistakes(CORE, VARIANTS, FakeBackend("m1_1 | x^2\nm1_2 | 3*x^3", "m1_1 | x^3\nm1_2 | 4*x^4"),
                                   FakeEngine(values={"1": {"m1_1": "x^2"}, "2": {"m1_1": "x^3"}}))
    assert undefined.compared == 2, "a mistake the question doesn't define is not a value compared"
    assert recompute_mistakes(Core(variables="", answers=CORE.answers, mistakes=[]), VARIANTS, FakeBackend(),
                              FakeEngine()).compared == 0


def test_the_lines_for_the_review_carry_no_instruction_to_the_model():
    from agents.mistake_check import DISAGREEMENT_END, disagreement_lines
    found = [Disagreement("m1_2", 2, "4*x^3", "4*x^4", "kept the exponent as it was", " (a = 4)")]
    lines = disagreement_lines(found)
    assert "`4*x^3` on variant 2 (a = 4)" in lines and "KEEP" not in lines
    assert disagreement_message(found) == lines + "\n" + DISAGREEMENT_END
    assert disagreement_lines([]) == ""
