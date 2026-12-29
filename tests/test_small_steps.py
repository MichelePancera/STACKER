"""
The Small steps build (agents/small_steps.py, agents/small_steps_format.py, 2026-11-02) and the
pipelines that choose it (agents/pipelines.py, agents/build_blocks.py).

What is pinned here is the wiring and the contracts between the steps, not the quality of what a
model writes (that is the bench's and the live tests' job): the core is the Maxima author's and
the text author's together until the checks and the reading agree; the text author shows
variables and computes nothing; what it asks for the Maxima author adds; code writes the PRT in
one shape and the test cases; a failure goes back to the step that owns it; and ours, the
standard pipeline, is never touched.
"""

import json
import re

import pytest

from agents import build_blocks, pipelines
from agents.agent_settings import live_settings
from agents.author_fields import FIELDS_FORMAT_EXAMPLE, parse_author_fields
from agents.question_fields_bridge import apply_fields_to_xml
from agents.small_steps import AGENTS, ASK_OFFER, _owner, build_small_steps
from agents.small_steps_format import (
    ReplyError, castext_problems, fields, input_tag_problems, parse_additions, parse_core, parse_grading,
    parse_text, prt_block, qtest_blocks, question_note,
)
from agents.stack_api_client import QtestObservation, StackApiCheckResult
from tests.conftest import FakeResponse

SETTINGS = {"core_rounds": 3, "check_rounds": 3, "input_types": ["algebraic", "numerical", "matrix"],
            "otherwise": "author"}

CORE = """QUESTIONVARIABLES:
a: rand_with_prohib(-5, 5, [0]);
b: rand(10)+1;
fx: a*x^2+b*x;
ta1: 2*a*x+b;
m1_1: a*x+b;
ANSWERS:
ans1 | algebraic | ta1 | the derivative of fx
MISTAKES:
m1_1 | ans1 | 0 | forgot to bring the exponent down"""

TEXT = """QUESTIONTEXT:
<p>Differentiate \\(f(x) = {@fx@}\\) with respect to \\(x\\).</p>
[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]"""

GRADING = "CHECK: AlgEquiv\nALSO RIGHT:\nb+2*a*x\nFORBID: diff"
FEEDBACK = ("FEEDBACK m1_1: <p>The power rule brings the exponent down as a coefficient.</p>\n"
            "FEEDBACK wrong: <p>Differentiate each term separately.</p>")
SOLUTION = "GENERALFEEDBACK:\n<p>By the power rule, \\(f'(x) = {@ta1@}\\).</p>"


class Steps:
    """
    Plays every Small steps agent (and the AI author, for the fallback), by agent and by what the
    message asks. A queue per (agent, ask) overrides the default reply, one call at a time.
    """

    DEFAULTS = {
        ("maxima", "core"): CORE, ("maxima", "grading"): GRADING, ("maxima", "add"): "ADD:\n",
        ("maxima", "sheet"): None,
        ("writer", "text"): TEXT, ("writer", "read"): "OK:", ("writer", "feedback"): FEEDBACK,
        ("writer", "solution"): SOLUTION, ("solver", "solve"): "",
        ("diagnostician", "diagnose"): "OWNER: writer\nSTEP: solution\nFIX: show each step.",
        ("variants", "lines"): None,
        ("variant_mode", "choose"): "MODE: MAXIMA\nWHY: simple draws.", ("variant_writer", "write"): "",
        ("author", "write"): FIELDS_FORMAT_EXAMPLE, ("retriever", "pick"): "",
        ("docs_finder", "find"): "PAGES:", ("docs_finder", "find_ask"): "PAGES:", ("docs_reader", "quote"): "NOTHING",
    }

    def __init__(self, **queued):
        self.queued = {tuple(key.split("__")): list(replies) for key, replies in queued.items()}
        self.calls = []

    @staticmethod
    def ask(label: str, message: str) -> str:
        if label == "maxima":
            for start, ask in (("How is", "grading"), ("Add", "add"), ("Write the question's sheet", "sheet")):
                if message.startswith(start):
                    return ask
            return "core"
        if label == "writer":
            for start, ask in (("Read", "read"), ("Write the feedback", "feedback"), ("Fix the feedback", "feedback"),
                               ("Write the worked solution", "solution")):
                if message.startswith(start):
                    return ask
            return "feedback" if message.startswith("Write the feedback") else "text"
        if label == "docs_finder":
            return "find_ask" if "THE REQUEST:\nTHE QUESTION:" in message else "find"
        return {"solver": "solve", "diagnostician": "diagnose", "author": "write", "retriever": "pick", "variants": "lines",
                "variant_mode": "choose", "variant_writer": "write",
                "docs_reader": "quote"}.get(label, "?")

    def generate(self, **kwargs):
        label = kwargs.get("agent_label", "?")
        message = kwargs.get("user_message", "")
        key = (label, self.ask(label, message))
        self.calls.append((key, kwargs))
        queue = self.queued.get(key)
        text = queue.pop(0) if queue else self.DEFAULTS.get(key, "")
        if text is None:   # the sheet's and the variants designer's: their defaults are below the class
            text = VARIANTS if label == "variants" else SHEET
        return FakeResponse(text=text, agent_label=label)

    def asked(self, label: str, ask: str = None) -> list:
        return [kwargs for key, kwargs in self.calls if key[0] == label and (ask is None or key[1] == ask)]


class FakeStack:
    """
    The engine as far as these tests need it: render shows the question text with each {@name@}
    as NAME, check_question answers from a queue (passing by default), and /test answers only the
    blind solver's grading case, from `solver_scores`.
    """

    def __init__(self, checks=(), solver_scores=None, alike=False):
        self.checks = list(checks)
        self.solver_scores = solver_scores
        self.checked = []
        self.alike = alike   # every variant the same question (draws that repeat); else each shows its seed

    def render(self, xml):
        match = re.search(r"<questiontext[^>]*>\s*<text>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</text>", xml, re.S)
        text = re.sub(r"\{@(\w+)@\}", lambda m: m.group(1).upper(), match.group(1) if match else "")
        seed = re.search(r"<deployedseed>(\d+)</deployedseed>", xml)
        if seed and not self.alike:
            text += f"\n<p>(drawn with seed {seed.group(1)})</p>"
        return {"questionrender": text, "questionsamplesolutiontext": ""}, None

    def test(self, xml):
        if self.solver_scores is not None and "<testcase>9201</testcase>" in xml:
            outcomes = {prt: {"score": score} for prt, score in self.solver_scores.items()}
            return {"results": {"1": {"outcomes": {"9201": {"outcomes": outcomes}}}}}, None
        return None, "no engine in the tests"

    def check_question(self, xml):
        self.checked.append(xml)
        return self.checks.pop(0) if self.checks else StackApiCheckResult(passed=True, messages=["All checks passed."])


def _build(steps, stack=None, settings=SETTINGS, **kwargs):
    result, why = build_small_steps("GOAL: differentiate a quadratic.\nSTRUCTURE: one part.", question_title="Q",
                                    settings=settings, stack_api_client=stack or FakeStack(),
                                    backends={agent: steps for agent in AGENTS}, **kwargs)
    return result, why


# --- The whole build ---------------------------------------------------------------------------

def test_a_new_question_is_built_in_small_steps():
    steps = Steps()
    result, why = _build(steps)

    assert why is None and result.succeeded and result.stopped_reason == "passed"
    assert result.round_failures == []
    order = [key for key, _ in steps.calls]
    assert order[:3] == [("maxima", "core"), ("writer", "text"), ("writer", "read")], order
    assert ("maxima", "grading") in order and ("writer", "feedback") in order and ("writer", "solution") in order
    assert not steps.asked("author") and not steps.asked("retriever"), "ours stays out of a Small steps build"

    parsed = parse_author_fields(result.final_fields)
    assert "{@ta1@}" in parsed.general_feedback
    assert parsed.question_note == "\\(a = {@a@}\\), \\(b = {@b@}\\)", "the note is code's: the drawn values"
    assert parsed.inputs[0].type == "algebraic" and parsed.inputs[0].tans == "ta1"
    prt = result.final_fields.split("PRT prt_ans1:", 1)[1].split("QTEST 1:", 1)[0]
    assert "NODE 1:" in prt and "TANS: m1_1" in prt and "TRUEFEEDBACK: <p>The power rule" in prt
    assert "FALSEFEEDBACK: <p>Differentiate each term separately.</p>" in prt
    # The test cases code wrote: the model answers, the other correct form, and the mistake on its node.
    assert "EXPECT prt_ans1: NODE0-T" in result.final_fields
    assert "INPUT ans1: b+2*a*x" in result.final_fields
    assert "INPUT ans1: m1_1\nEXPECT prt_ans1: NODE1-T" in result.final_fields
    assert "<forbidwords>diff</forbidwords>" in result.final_xml


def test_each_agent_reads_only_its_own_instructions_and_sheets():
    steps = Steps()
    _build(steps)
    maxima = steps.asked("maxima", "core")[0]
    writer = steps.asked("writer", "text")[0]
    assert "You write all of one STACK question's Maxima" in maxima["system_prompt"]
    assert "algebraic, numerical, matrix" in maxima["system_prompt"], "the pipeline's input types are filled in"
    assert "Grading_recipes" in maxima["system_prompt_tail"]
    assert "You write what the student reads" in writer["system_prompt"]
    assert "CASText" in writer["system_prompt_tail"] and "Grading_recipes" not in writer["system_prompt_tail"]
    assert "THE QUESTION VARIABLES" in writer["user_message"] and "fx: a*x^2+b*x;" in writer["user_message"]


def test_the_text_author_computes_nothing_and_is_asked_again_for_free():
    steps = Steps(writer__text=[TEXT.replace("{@fx@}", "{@a*x^2+b*x@}"), TEXT])
    result, _ = _build(steps)

    assert result.succeeded
    retry = steps.asked("writer", "text")[1]["user_message"]
    assert "YOUR LAST REPLY DIDN'T READ" in retry and "computes: show one variable" in retry
    assert result.round_failures == [], "a reply that didn't read spends no round"


def test_what_the_text_asks_for_the_maxima_author_adds():
    asking = TEXT.replace("{@fx@}", "{@fshown@}") + "\nNEED:\nfshown | f with its terms in order"
    steps = Steps(writer__text=[asking],
                  maxima__add=["ADD:\nfx: 1;", "ADD:\nfshown: a*x^2+b*x;"])
    result, _ = _build(steps)

    assert result.succeeded
    adds = steps.asked("maxima", "add")
    assert "fshown | f with its terms in order" in adds[0]["user_message"]
    assert "ADD may only add: fx is already defined" in adds[1]["user_message"], "the core is never redefined"
    assert "fshown: a*x^2+b*x;" in parse_author_fields(result.final_fields).question_variables


def test_the_reading_of_the_variants_goes_back_to_the_text_author():
    steps = Steps(writer__read=["FIX:\n- variant 2: the question shows 1x", "OK:"])
    result, _ = _build(steps)

    assert result.succeeded
    second_text = steps.asked("writer", "text")[1]["user_message"]
    assert "variant 2: the question shows 1x" in second_text
    assert "Variant 1:" in steps.asked("writer", "read")[0]["user_message"], "it reads what STACK shows"
    assert any("[writer text]" in f.text for f in result.round_failures)


def test_a_blind_student_who_disagrees_is_put_to_the_maxima_author():
    steps = Steps(solver__solve=["ans1: 2*x+1"], maxima__core=[CORE, "KEEP"])
    result, _ = _build(steps, FakeStack(solver_scores={"prt_ans1": 0}))

    assert result.succeeded
    asked = steps.asked("maxima", "core")[1]["user_message"]
    assert "A student solved 3 variant(s)" in asked and "`2*x+1`" in asked and "KEEP" in asked
    assert len(steps.asked("solver")) == 3, "three variants with different drawn values (2026-11-04)"
    assert "A blind student answered the first variant differently" in result.deviations
    assert "[[input:ans1]]" in steps.asked("solver")[0]["user_message"]
    assert "ta1" not in steps.asked("solver")[0]["user_message"], "the solver sees what a student sees"


def test_the_solver_can_be_switched_off():
    live_settings().set_enabled("solver", False)
    steps = Steps()
    result, _ = _build(steps, FakeStack(solver_scores={"prt_ans1": 0}))
    assert result.succeeded and not steps.asked("solver")


def test_a_failure_goes_back_to_the_step_that_owns_it():
    failed = StackApiCheckResult(passed=False, messages=[
        "Seed 1: 1 test case(s) failed — ", "  Test case 2, PRT 'prt_ans1': got score 0 (expected 1)"])
    # The core's check passes; the whole question's first check fails on prt_ans1's grading.
    stack = FakeStack(checks=[StackApiCheckResult(passed=True, messages=["ok"]), failed])
    steps = Steps()
    result, _ = _build(steps, stack)

    assert result.succeeded
    gradings = steps.asked("maxima", "grading")
    assert len(gradings) == 2
    assert "Test case 2, PRT 'prt_ans1': got score 0" in gradings[1]["user_message"]
    assert "YOUR GRADING SO FAR:\nCHECK: AlgEquiv" in gradings[1]["user_message"]
    assert not steps.asked("diagnostician")


def test_a_failure_the_code_cant_place_goes_to_the_diagnostician():
    unplaced = StackApiCheckResult(passed=False, messages=["Seed 3: 1 test case(s) failed — something odd"])
    stack = FakeStack(checks=[StackApiCheckResult(passed=True, messages=["ok"]), unplaced])
    steps = Steps()
    result, _ = _build(steps, stack)

    assert result.succeeded
    diagnosis = steps.asked("diagnostician")[0]["user_message"]
    assert "something odd" in diagnosis and "maxima: grading ans1" in diagnosis and "PRT prt_ans1:" in diagnosis
    assert "show each step." in steps.asked("writer", "solution")[1]["user_message"]


def test_the_same_failure_twice_stops_and_says_so():
    same = StackApiCheckResult(passed=False, messages=["  Test case 2, PRT 'prt_ans1': got score 0 (expected 1)"])
    stack = FakeStack(checks=[StackApiCheckResult(passed=True, messages=["ok"]), same, same])
    result, _ = _build(Steps(), stack)

    assert not result.succeeded and result.stopped_reason == "stuck_error"
    assert "a person should look" in result.round_failures[-1].text


def test_a_core_that_never_comes_together_stops_after_its_rounds():
    bad = StackApiCheckResult(passed=False, messages=['Render failed: The field "Question variables" generated an error'])
    stack = FakeStack(checks=[bad, bad, bad])
    steps = Steps()
    result, _ = _build(steps, stack)

    assert not result.succeeded and result.stopped_reason == "author_failed"
    assert len(steps.asked("maxima", "core")) == 3, "each round the Maxima author fixes what the engine named"
    assert not steps.asked("maxima", "grading"), "the rest waits for the core"
    assert "Question variables" in steps.asked("maxima", "core")[1]["user_message"]


def test_a_named_mistake_that_misses_its_node_goes_back_to_the_grading():
    missed = QtestObservation(testcase="3", prt_name="prt_ans1", entered="ans1='m1_1'", expected_score="0",
                              expected_penalty="0", expected_note="prt_ans1-2-T", observed_score="1",
                              observed_penalty="0", observed_note="prt_ans1-1-T")
    stack = FakeStack(checks=[StackApiCheckResult(passed=True, messages=["ok"]),
                              StackApiCheckResult(passed=True, messages=["ok"], observations=[missed])])
    steps = Steps()
    result, _ = _build(steps, stack)

    assert result.succeeded
    assert "doesn't end on its own node" in steps.asked("maxima", "grading")[1]["user_message"]


def test_a_plan_it_cant_build_goes_to_the_ai_author(monkeypatch):
    steps = Steps(maxima__core=["UNSUPPORTED: a multiple-choice box"])
    monkeypatch.setattr("agents.retrieved_authoring.StackApiClient", lambda: FakeStack())
    result = build_blocks.build("small_steps", steps, "a plan", settings=SETTINGS, question_title="Q",
                                step_backends={agent: steps for agent in ("maxima", "writer", "solver", "diagnostician")},
                                retriever_backend=steps, stack_api_client=FakeStack())
    assert result.succeeded
    assert steps.asked("author"), "the AI author builds what Small steps can't"
    assert result.deviations.startswith("Small steps can't build this question yet (a multiple-choice box)")


def test_with_the_ai_author_switched_off_no_agent_builds():
    live_settings().set_enabled("author", False)
    steps = Steps()
    result = build_blocks.build("small_steps", steps, "a plan", settings=SETTINGS, question_title="Q",
                                step_backends={agent: steps for agent in ("maxima", "writer", "solver", "diagnostician")},
                                stack_api_client=FakeStack())
    assert result.stopped_reason == "author_disabled" and steps.calls == []


def test_a_revision_round_starts_from_the_draft_and_the_review():
    steps = Steps()
    first, _ = _build(steps)
    steps = Steps()
    _build(steps, existing_fields=first.final_fields, instruction="Use b+1 instead of b.")
    core = steps.asked("maxima", "core")[0]["user_message"]
    assert "THE REVIEW ASKS FOR THIS ROUND:\nUse b+1 instead of b." in core
    assert "THE DRAFT SO FAR" in core and "fx: a*x^2+b*x;" in core


# --- The formats and the parts code writes -------------------------------------------------------

def test_the_core_reply_is_read_and_checked():
    core = parse_core(CORE, ["algebraic"])
    assert [a.name for a in core.answers] == ["ans1"] and core.mistakes[0].score == "0"
    assert parse_core("UNSUPPORTED: units", ["algebraic"]) is None
    with pytest.raises(ReplyError, match="isn't defined in QUESTIONVARIABLES"):
        parse_core(CORE.replace("ans1 | algebraic | ta1", "ans1 | algebraic | ta9"), ["algebraic"])
    with pytest.raises(ReplyError, match="type is one of"):
        parse_core(CORE.replace("| algebraic |", "| radio |"), ["algebraic"])
    with pytest.raises(ReplyError, match="below 1"):
        parse_core(CORE.replace("| ans1 | 0 |", "| ans1 | 1 |"), ["algebraic"])
    with pytest.raises(ReplyError, match="ANSWERS"):
        parse_core("QUESTIONVARIABLES:\na: 1;", ["algebraic"])


def test_the_text_author_shows_one_name_in_each_injection():
    allowed = {"fx", "ta1", "pos"}
    assert castext_problems("<p>\\({@fx@}\\) and {#ta1#}</p>[[if test=\"pos\"]]yes[[/if]]", allowed, "t") == []
    assert "computes" in castext_problems("{@diff(fx,x)@}", allowed, "t")[0]
    assert "isn't defined" in castext_problems("{@gx@}", allowed, "t")[0]
    assert "true/false variable" in castext_problems('[[if test="a>0"]]x[[/if]]', allowed, "t")[0]
    assert "isn't used here" in castext_problems("[[jsxgraph]][[/jsxgraph]]", allowed, "t")[0]


def test_the_prt_has_one_shape_and_assembles():
    core = parse_core(CORE.replace("ANSWERS:", "ta2: ta1+1;\nANSWERS:").replace(
        "MISTAKES:", "ans2 | numerical | ta2 | one more\nMISTAKES:"), ["algebraic", "numerical"])
    g1 = parse_grading(GRADING, core.answers[0], [])
    g2 = parse_grading("CHECK: flag\nFEEDBACKVARIABLES:\nok: is(abs(ans2-ta2)<0.01);\nft: is(abs(ans2-(ans1+1))<0.01);\n"
                       "FOLLOW: ft", core.answers[1], [core.answers[0]])
    prts = {"ans1": prt_block(core.answers[0], core.mistakes_of("ans1"), g1, {"m1_1": "<p>m</p>", "wrong": "<p>w</p>"}),
            "ans2": prt_block(core.answers[1], [], g2, {"follow": "<p>f</p>", "wrong": "<p>w</p>"})}
    qtests, cases = qtest_blocks(core, {"ans1": g1, "ans2": g2})
    text = TEXT.split(":", 1)[1] + "\n[[input:ans2]] [[validation:ans2]] [[feedback:prt_ans2]]"
    whole = fields(core, text, prts=prts, gradings={"ans1": g1, "ans2": g2}, qtests=qtests)

    assert "SANS: ok\nTANS: true" in prts["ans2"] and "SANS: ft\nTANS: true" in prts["ans2"]
    assert "FORBIDWORDS: inf,minf,infinity,und,ind" in whole, "a number's box refuses inf and its kin (rule 1.6)"
    assert [kind for _n, kind, _i in cases] == ["model", "also", "mistake"]
    xml = apply_fields_to_xml("", whole, "Q")
    assert "<expectedanswernote>prt_ans1-2-T</expectedanswernote>" in xml
    with pytest.raises(ReplyError, match="FOLLOW is for a later answer"):
        parse_grading("CHECK: flag\nFEEDBACKVARIABLES:\nok: true;\nft: true;\nFOLLOW: ft", core.answers[0], [])
    with pytest.raises(ReplyError, match="defining `ok`"):
        parse_grading("CHECK: flag", core.answers[0], [])


def test_the_note_shows_the_drawn_values_only():
    assert question_note("a: rand(5);\nb: a+1;\ncaso: rand_selector([1,2]);") == "\\(a = {@a@}\\), \\(caso = {@caso@}\\)"
    assert question_note("a: 3;") == ""


def test_a_failure_is_placed_by_its_own_words():
    assert _owner("  Test case 2, PRT 'prt_ans3': got score 0 (expected 1)") == ("maxima", "grading ans3")
    assert _owner("PRT prt_ans1: an answer ending node 0 false loses marks and is told nothing. Give a branch "
                  "... (TRUEFEEDBACK/FALSEFEEDBACK)") == ("writer", "feedback ans1")
    assert _owner("Variant 4, worked solution: a sign written twice: `x - -3`.") == ("writer", "solution")
    assert _owner("Variant 4, question text: a sign written twice.") == ("writer", "text")
    assert _owner('Render failed: The field "Question variables" generated an error') == ("maxima", "core")
    assert _owner("Seed 3: something odd") == ("", "")


# --- The pipelines -------------------------------------------------------------------------------

def test_ours_is_the_default_and_both_of_ours_load():
    found = pipelines.load()
    assert {"standard", "small_steps", "small_steps_v1"} <= set(found)
    assert pipelines.chosen().name == "standard" and pipelines.chosen().block == "author"
    small = found["small_steps_v1"]
    assert small.block == "small_steps" and small.setting("otherwise") == "author"
    assert {"maxima", "writer", "solver", "diagnostician"} <= set(small.agents)
    assert ("planner", "maxima") in {arrow[:2] for arrow in pipelines.arrows(small)}
    # Small steps itself is one form since 2026-12-29: its first version stays, whole.
    form = found["small_steps"]
    assert form.block == "one_form" and form.setting("otherwise") == "author" and not {"maxima", "writer"} & set(form.agents)
    assert ("planner", "form_filler") in {arrow[:2] for arrow in pipelines.arrows(form)}
    assert all(a in found["standard"].agents for arrow in pipelines.arrows(found["standard"]) for a in arrow[:2])


def test_the_pipeline_in_use_is_a_setting_and_builds_new_questions_only(monkeypatch):
    monkeypatch.setenv("PIPELINE", "small_steps")
    assert build_blocks.choose(new_question=True) == ("one_form", pipelines.get("small_steps").settings)
    assert build_blocks.choose(new_question=False) == ("author", {}), "a change to a bank question: the AI author"
    monkeypatch.setenv("PIPELINE", "nonesuch")
    assert build_blocks.choose(new_question=True) == ("author", {}), "an unusable pipeline builds with ours, saying so"
    with pytest.raises(pipelines.PipelineProblem, match="no pipeline called 'nonesuch'"):
        pipelines.chosen()


def _write_pipeline(folder, name, data):
    (folder / name).mkdir(parents=True)
    (folder / name / "pipeline.json").write_text(json.dumps(data), encoding="utf-8")


def test_a_person_s_own_pipeline_is_read_and_checked(tmp_path, monkeypatch):
    mine = tmp_path / "mine"
    monkeypatch.setenv("MY_PIPELINES_DIR", str(mine))
    agents = ["concierge", "planner", "maxima", "writer", "solver", "diagnostician", "retriever", "author"]
    _write_pipeline(mine, "fewer_rounds", {"title": "Fewer rounds", "agents": agents,
                                           "build": {"block": "small_steps", "core_rounds": 2}})
    found = pipelines.load()
    assert found["fewer_rounds"].ours is False and found["fewer_rounds"].setting("core_rounds") == 2
    assert found["fewer_rounds"].setting("check_rounds") == 3, "an unset setting keeps the block's default"

    for name, data, problem in (
        ("standard", {"title": "Mine", "agents": agents, "build": {"block": "author"}}, "the name of one of the app's"),
        ("bad_agent", {"title": "x", "agents": ["nobody"], "build": {"block": "author"}}, "no assistant called 'nobody'"),
        ("bad_block", {"title": "x", "agents": agents, "build": {"block": "mine.py"}}, "build.block is one of"),
        ("bad_setting", {"title": "x", "agents": agents, "build": {"block": "small_steps", "core_rounds": 99}},
         "core_rounds is a whole number"),
        ("left_out", {"title": "x", "agents": ["concierge", "planner"], "build": {"block": "author"}}, "needs 'author'"),
    ):
        other = tmp_path / name
        _write_pipeline(other, name, data)
        with pytest.raises(pipelines.PipelineProblem, match=problem):
            pipelines.load(mine_dir=str(other))



def test_another_pipeline_s_broken_file_never_stops_this_one(tmp_path, monkeypatch):
    """2026-11-25: a pipeline file naming assistants not there yet failed every build of a bench run on ours."""
    mine = tmp_path / "mine"
    monkeypatch.setenv("MY_PIPELINES_DIR", str(mine))
    _write_pipeline(mine, "broken", {"title": "x", "agents": ["nobody"], "build": {"block": "author"}})
    assert pipelines.get("standard").name == "standard"
    with pytest.raises(pipelines.PipelineProblem, match="no assistant called 'nobody'"):
        pipelines.get("broken")
    with pytest.raises(pipelines.PipelineProblem, match="There's no pipeline called 'nonesuch'"):
        pipelines.get("nonesuch")

# --- Replies as small models write them, and other kinds of question ----------------------------

def test_replies_with_the_markup_small_models_add_still_read():
    """Fences, markdown headings, bold labels, bullets, backticks and a sentence of prose: read, no retry."""
    core = ("Here is the core.\n\n```\n## QUESTIONVARIABLES\n" + CORE.split("\n", 1)[1].split("ANSWERS:")[0]
            + "p: 2**3;\n```\n**ANSWERS:**\n- `ans1` | algebraic | `ta1` | the derivative of fx\n"
            "**MISTAKES:**\n- m1_1 | ans1 | 0 | forgot to bring the exponent down\n")
    steps = Steps(
        maxima__core=[core],
        maxima__grading=["**CHECK:** `AlgEquiv`\nThis compares by value.\nALSO RIGHT:\n- `b+2*a*x` (terms swapped)\n"
                         "FORBID: `diff` (they differentiate by hand)"],
        writer__read=["Every variant reads well. **OK**"],
        writer__feedback=["FEEDBACK `m1_1`: <p>Bring the exponent down.</p>\nFEEDBACK (wrong): <p>Term by term.</p>"],
        solver__solve=["**ans1:** 2*a*x+b"],
    )
    result, _ = _build(steps, FakeStack(solver_scores={"prt_ans1": 1}))

    assert result.succeeded and result.round_failures == []
    assert not any("YOUR LAST REPLY DIDN'T READ" in kwargs["user_message"] for _key, kwargs in steps.calls)
    fields_text = result.final_fields
    assert "p: 2**3;" in fields_text, "Maxima's ** is kept as written"
    assert "INPUT ans1: b+2*a*x\n" in fields_text and "FORBIDWORDS: diff\n" in fields_text
    assert "TRUEFEEDBACK: <p>Bring the exponent down.</p>" in fields_text


def test_a_matrix_answer_with_a_partial_mistake_and_a_flag_assembles():
    core = """QUESTIONVARIABLES:
a: rand_with_prohib(-3, 3, [0]);
M: matrix([a, 1], [0, 2]);
ta1: transpose(M);
m1_1: M;
m1_2: -transpose(M);
ANSWERS:
ans1 | matrix | ta1 | the transpose of M
MISTAKES:
m1_1 | ans1 | 0 | left the matrix as it was
m1_2 | ans1 | 0.5 | transposed with the wrong sign"""
    text = "QUESTIONTEXT:\n<p>Transpose \\(M = {@M@}\\).</p>\n[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]"
    grading = "CHECK: AlgEquiv\nFEEDBACKVARIABLES:\nis_m1_2: is(ans1 = -ta1);"
    feedback = ("FEEDBACK m1_1: <p>Swap rows and columns.</p>\nFEEDBACK m1_2: <p>Check the signs.</p>\n"
                "FEEDBACK wrong: <p>Row i becomes column i.</p>")
    steps = Steps(maxima__core=[core], writer__text=[text], maxima__grading=[grading], writer__feedback=[feedback])
    result, _ = _build(steps)

    assert result.succeeded and result.round_failures == []
    prt = result.final_fields.split("PRT prt_ans1:", 1)[1].split("QTEST", 1)[0]
    assert "TYPE: matrix" in result.final_fields
    assert "SANS: is_m1_2\nTANS: true\nTRUESCORE: 0.5" in prt, "a mistake's flag, and its partial score"
    assert "TANS: m1_1\nQUIET: 1\nTRUESCORE: 0\n" in prt, "a matrix mistake underlines nothing (2026-11-06)"
    assert "INPUT ans1: m1_2\nEXPECT prt_ans1: NODE2-T" in result.final_fields
    assert "<trueanswernote>prt_ans1-3-T</trueanswernote>" in result.final_xml


def test_a_numerical_answer_compares_its_mistakes_with_the_same_tolerance():
    core = """QUESTIONVARIABLES:
r: rand(5)+2;
ta1: float(%pi*r^2);
m1_1: float(2*%pi*r);
ANSWERS:
ans1 | numerical | ta1 | the area of the circle
MISTAKES:
m1_1 | ans1 | 0 | gave the circumference"""
    text = "QUESTIONTEXT:\n<p>A circle has radius {@r@}. Its area, to 3 significant figures?</p>\n" \
           "[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]"
    feedback = "FEEDBACK m1_1: <p>That is the circumference.</p>\nFEEDBACK wrong: <p>Use \\(\\pi r^2\\).</p>"
    steps = Steps(maxima__core=[core], writer__text=[text], maxima__grading=["CHECK: NumSigFigs 3"],
                  writer__feedback=[feedback])
    result, _ = _build(steps)

    assert result.succeeded and result.round_failures == []
    prt = result.final_fields.split("PRT prt_ans1:", 1)[1].split("QTEST", 1)[0]
    assert prt.count("TEST: NumSigFigs\nTESTOPTIONS: 3") == 2, "the mistake is caught to the same figures"
    assert "FORBIDWORDS: inf,minf,infinity,und,ind" in result.final_fields
    assert "<forbidfloat>0</forbidfloat>" in result.final_xml, "a decimal answer may be typed as one"


# --- Code tools the pipeline turns on (agents/code_tools.py) -----------------------------------

TIDY = {**SETTINGS, "tools": ["tidy_maxima"], "format_retries": 2}


def test_with_tidy_maxima_code_mends_the_core_and_says_so():
    sloppy = (CORE.replace("a: rand_with_prohib(-5, 5, [0]);", "a: rand_with_prohib(−5, 5, [0])")
              .replace("ta1: 2*a*x+b;", "ta1: `2*a*x+b`;"))
    steps = Steps(maxima__core=[sloppy])
    result, _ = _build(steps, settings=TIDY)

    assert result.succeeded and result.round_failures == []
    assert len(steps.asked("maxima", "core")) == 1, "code mended it: no retry"
    assert "a: rand_with_prohib(-5, 5, [0]);\nb:" in result.final_fields and "ta1: 2*a*x+b;" in result.final_fields
    assert "Code tidied the Maxima: QUESTIONVARIABLES: `−` became `-` (line 1)" in result.deviations
    assert "Code tidied the Maxima: QUESTIONVARIABLES: a missing `;` added (line 1)" in result.deviations


def test_with_tidy_maxima_prose_goes_back_free_with_its_line():
    prose = CORE.replace("m1_1: a*x+b;", "m1_1: a*x+b the mistake;")
    steps = Steps(maxima__core=[prose, CORE])
    result, _ = _build(steps, settings=TIDY)

    assert result.succeeded and result.round_failures == [], "a reply that didn't read spends no round"
    retry = steps.asked("maxima", "core")[1]["user_message"]
    assert "QUESTIONVARIABLES, line 5: `m1_1: a*x+b the mistake` reads as prose" in retry


def test_with_tidy_maxima_a_line_of_prose_is_kept_as_a_comment_and_asks_nothing():
    """2026-11-03: a note on its own line has one reading; asking again cost a call, every model."""
    prose = CORE.replace("m1_1: a*x+b;", "m1_1: a*x+b;\nThe mistake forgets the exponent.")
    steps = Steps(maxima__core=[prose])
    result, _ = _build(steps, settings=TIDY)

    assert result.succeeded and len(steps.asked("maxima", "core")) == 1
    assert "/* The mistake forgets the exponent. */" in result.final_fields


def test_with_tidy_maxima_a_loose_check_line_reads_and_a_missing_option_is_asked_free():
    steps = Steps(maxima__grading=["CHECK: algequiv.\nFORBID: diff"])
    result, _ = _build(steps, settings=TIDY)
    assert result.succeeded and "<answertest>AlgEquiv</answertest>" in result.final_xml
    assert "CHECK: `algequiv.` read as the test AlgEquiv" in result.deviations

    steps = Steps(maxima__grading=["CHECK: FacForm", "CHECK: FacForm, x"])
    result, _ = _build(steps, settings=TIDY)
    retry = steps.asked("maxima", "grading")[1]["user_message"]
    assert "CHECK: FacForm needs TESTOPTIONS" in retry
    assert not any("grading" in f.text for f in result.round_failures), "asked again before any round is spent"


def test_without_the_tool_replies_read_as_before():
    steps = Steps(maxima__grading=["CHECK: algequiv.", "CHECK: algequiv."])
    result, _ = _build(steps)
    assert any("didn't read twice running" in f.text for f in result.round_failures)


def test_a_reply_is_sent_back_as_many_times_as_the_block_says():
    bad = TEXT.replace("{@fx@}", "{@a*x^2+b*x@}")
    steps = Steps(writer__text=[bad, bad, TEXT])
    result, _ = _build(steps, settings=TIDY)
    assert result.succeeded and result.round_failures == [] and len(steps.asked("writer", "text")) == 3


def test_code_tools_belong_to_no_pipeline_and_a_pipeline_turns_on_those_its_block_calls(tmp_path):
    found = pipelines.load()
    assert found["small_steps_v1"].tools == ("tidy_maxima", "golden_examples", "tidy_castext", "docs_reader", "examples_reader",
                                          "maxima_eval", "choose_seeds", "mistake_check"), \
        ("the docente on by default, with its examples (Michele, 2026-11-04), EVAL for the Maxima author, the variants "
         "chosen and the mistakes recomputed (2026-11-05); the nearest question off until measured")
    assert found["small_steps_v1"].setting("format_retries") == 2 and found["small_steps_v1"].setting("core_candidates") == 3
    assert found["standard"].tools == ("tidy_maxima", "tidy_castext", "docs_reader", "examples_reader", "whole_examples"), \
        ("ours too: the tidies since 2026-11-03, the desk since the measure of 2026-11-04 (20 of 20 against 17), "
         "and a question proposed whole since the open bank (2026-11-26; off in Small steps, whose steps can't "
         "start from a whole question)")
    agents = ["concierge", "planner", "maxima", "writer", "solver", "diagnostician", "retriever", "author"]
    for name, data, problem in (
        ("unknown_tool", {"title": "x", "agents": agents, "tools": ["magic"], "build": {"block": "small_steps"}},
         "no code tool called 'magic'"),
        ("not_called", {"title": "x", "agents": agents, "tools": ["golden_examples"], "build": {"block": "author"}},
         "doesn't call 'golden_examples' yet"),
    ):
        other = tmp_path / name
        _write_pipeline(other, name, data)
        with pytest.raises(pipelines.PipelineProblem, match=problem):
            pipelines.load(mine_dir=str(other))


# --- The variables as rows: `name | Maxima expression | what it is` (2026-11-02) ------------------

ROWS_CORE = CORE.replace(
    "a: rand_with_prohib(-5, 5, [0]);\nb: rand(10)+1;\nfx: a*x^2+b*x;\nta1: 2*a*x+b;\nm1_1: a*x+b;",
    "a | rand_with_prohib(-5, 5, [0]) | the leading coefficient, never 0\n"
    "b: rand(10)+1;\n"
    "fx | a*x^2+b*x | the function\n"
    "- `ta1` | `2*a*x+b` | its derivative\n"
    "m1_1 | a*x+b | the exponent not brought down")


def test_variables_written_as_rows_become_maxima_line_for_line():
    core = parse_core(ROWS_CORE, ["algebraic"])

    assert core.variables == ("a: rand_with_prohib(-5, 5, [0]);\nb: rand(10)+1;\nfx: a*x^2+b*x;\n"
                              "ta1: 2*a*x+b;\nm1_1: a*x+b;"), "a statement is kept; a row is written as one"
    assert core.meanings == {"a": "the leading coefficient, never 0", "fx": "the function", "ta1": "its derivative",
                             "m1_1": "the exponent not brought down"}
    core = parse_core(CORE.replace("fx: a*x^2+b*x;", 'f(x) | a*x^2+b*x | the function\nt | "a|b" | a label'),
                      ["algebraic"])
    assert "f(x) := a*x^2+b*x;" in core.variables and 't: "a|b";' in core.variables
    with pytest.raises(ReplyError, match="`fx` has no expression"):
        parse_core(ROWS_CORE.replace("fx | a*x^2+b*x |", "fx |  |"), ["algebraic"])


def test_the_text_author_reads_what_each_variable_is():
    steps = Steps(maxima__core=[ROWS_CORE])
    result, _ = _build(steps)

    assert result.succeeded
    message = steps.asked("writer", "text")[0]["user_message"]
    assert "fx: a*x^2+b*x; /* the function */" in message and "b: rand(10)+1;\n" in message
    assert "/*" not in parse_author_fields(result.final_fields).question_variables, "the meanings stay out of the question"


def test_additions_are_rows_too_and_prose_in_a_row_keeps_its_line():
    added = parse_additions("ADD:\nshown | ev(fx, x=1) | f(1), for the text", "fx: a*x^2+b*x;")
    assert added == "shown: ev(fx, x=1);"
    # No `ADD:` line before the definitions (GLM-5.3 Flash, 2026-11-03, B12): they are the addition.
    assert parse_additions("shown | ev(fx, x=1) | f(1)", "fx: a*x^2+b*x;") == "shown: ev(fx, x=1);"
    with pytest.raises(ReplyError, match="There is no ADD section"):
        parse_additions("I would add the value of f at 1.", "fx: a*x^2+b*x;")
    with pytest.raises(ReplyError, match="QUESTIONVARIABLES, line 3: `fx: the function a times x` reads as prose"):
        parse_core(ROWS_CORE.replace("fx | a*x^2+b*x |", "fx | the function a times x |"), ["algebraic"], tidy=True)


def test_lines_as_haiku_wrote_them_on_the_bench_read():
    """Regressions from the bench of 2026-11-02 (Haiku as the Maxima author and the text author)."""
    answer = parse_core(CORE, ["algebraic"]).answers[0]
    fixes = []
    grading = parse_grading("CHECK: PartFrac, TESTOPTIONS: x", answer, [], tidy=True, fixes=fixes)
    assert (grading.test, grading.options) == ("PartFrac", "x"), "the label is not part of the options"
    assert fixes == ["CHECK: `PartFrac, TESTOPTIONS: x` read as the test PartFrac with options `x`"]
    grading = parse_grading("CHECK: CompSquare, TESTOPTIONS: x, TANS: ta2", answer, [], tidy=True)
    assert (grading.test, grading.options) == ("CompSquare", "x"), "code writes the TANS"
    assert parse_grading("CHECK: AlgEquiv\nFOLLOW: (none)", answer, []).follow == "", "(none) is no follow-through"
    _, needs = parse_text("QUESTIONTEXT:\n<p>T</p>\nNEED:\nLshow, Tval | the values as shown")
    assert [(n.name, n.what) for n in needs] == [("Lshow", "the values as shown"), ("Tval", "the values as shown")]


# --- Generate and verify (2026-11-02, plan step 2) ------------------------------------------------

class PickyStack(FakeStack):
    """Refuses a question whose Maxima holds BROKEN, whatever the order the candidates came in."""

    def check_question(self, xml):
        self.checked.append(xml)
        if "BROKEN" in xml:
            return StackApiCheckResult(passed=False, messages=["The model answers don't get full marks."])
        return StackApiCheckResult(passed=True, messages=["All checks passed."])


def test_with_candidates_the_core_the_engine_accepts_is_kept():
    broken = CORE.replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b+BROKEN;")
    steps = Steps(maxima__core=[broken, CORE, broken])
    result, _ = _build(steps, PickyStack(), settings={**SETTINGS, "core_candidates": 3})

    assert result.succeeded and result.round_failures == [], "the broken candidates cost no round"
    assert len(steps.asked("maxima", "core")) == 3
    assert "BROKEN" not in result.final_fields


def test_with_candidates_unsupported_holds_when_most_say_it():
    steps = Steps(maxima__core=["UNSUPPORTED: a point to drag", "UNSUPPORTED: a point to drag", CORE])
    result, why = _build(steps, settings={**SETTINGS, "core_candidates": 3})
    assert result is None and "a point to drag" in why

    steps = Steps(maxima__core=["UNSUPPORTED: a point to drag", CORE, CORE])
    result, why = _build(steps, settings={**SETTINGS, "core_candidates": 3})
    assert result.succeeded, "one candidate in three saying it is not enough"


# --- Solved examples (2026-11-02, plan step 1) ----------------------------------------------------

def test_with_golden_examples_each_step_reads_solved_examples_of_its_own(monkeypatch):
    corpus = [
        {"path": "calculus/derivative_of_a_cubic", "set": "simple", "plan": "GOAL: differentiate a cubic polynomial.",
         "core": ("QUESTIONVARIABLES:\nc | rand(5)+1 | the coefficient\ntac | 3*c*x^2 | the derivative\n"
                  "ANSWERS:\nans1 | algebraic | tac | the derivative\nMISTAKES:\n(none)"),
         "gradings": {"ans1": "CHECK: AlgEquiv\nFORBID: diff"}, "text": "QUESTIONTEXT:\n<p>Differentiate {@c@}x^3.</p>"},
        {"path": "calculus/Q", "set": "simple", "plan": "GOAL: differentiate a quadratic.", "core": CORE,
         "gradings": {"ans1": "CHECK: AlgEquiv"}, "text": "QUESTIONTEXT:\n<p>the question itself</p>"},
    ]
    monkeypatch.setattr("agents.small_steps.load_corpus", lambda: corpus)
    steps = Steps()
    result, _ = _build(steps, settings={**SETTINGS, "tools": ["golden_examples"]})

    assert result.succeeded
    core_message = steps.asked("maxima", "core")[0]["user_message"]
    assert "SOLVED EXAMPLES" in core_message and "tac | 3*c*x^2 | the derivative" in core_message
    text_message = steps.asked("writer", "text")[0]["user_message"]
    assert "Differentiate {@c@}x^3." in text_message
    assert "the question itself" not in text_message, "never the question being built (Q)"
    assert "CHECK: AlgEquiv\nFORBID: diff" in steps.asked("maxima", "grading")[0]["user_message"]

    steps = Steps()
    _build(steps)
    assert "SOLVED EXAMPLES" not in steps.asked("maxima", "core")[0]["user_message"], "off unless the pipeline turns it on"


# --- The text tidied by code (tidy_castext, 2026-11-02) --------------------------------------------

def test_with_tidy_castext_a_missing_tag_is_placed_and_a_doubled_sign_goes_back_free():
    no_feedback = TEXT.replace(" [[feedback:prt_ans1]]", "")
    # `= -{@a@}x` has no one reading code could print; `{@b@} - {@a@}` would have been put in parentheses.
    signed = "GENERALFEEDBACK:\n<p>So \\(f'(x) = -{@a@}x + {@b@}\\).</p>"
    steps = Steps(writer__text=[no_feedback], writer__solution=[signed, SOLUTION])
    result, _ = _build(steps, settings={**SETTINGS, "tools": ["tidy_castext"]})

    assert result.succeeded and result.round_failures == []
    assert len(steps.asked("writer", "text")) == 1, "code placed the tag: no retry"
    assert "Code tidied the text:" in result.deviations
    retry = steps.asked("writer", "solution")[1]["user_message"]
    assert "`a` can be negative" in retry, "a is drawn from -5..5: the sign before it goes back"


def test_with_tidy_castext_a_simple_signed_term_is_shown_by_a_variable_code_defines_with_no_call():
    """GLM-5.3 Flash, 2026-11-03 (B14): the variable asked for came back with its sign flipped, three rounds."""
    signed = TEXT.replace("with respect to \\(x\\)", "at \\(x - {@a@} = 0\\)")
    assert signed != TEXT
    steps = Steps(writer__text=[signed])
    result, _ = _build(steps, settings={**SETTINGS, "tools": ["tidy_castext"]})

    assert result.succeeded and result.round_failures == []
    assert len(steps.asked("writer", "text")) == 1 and not steps.asked("maxima", "add"), "code did it all"
    assert "{@show_x_minus_a@}" in result.final_fields and "show_x_minus_a: x-a;" in result.final_fields
    assert "`x-a` shown by `show_x_minus_a`, which code defined" in result.deviations


def test_the_reading_says_whose_each_fix_is_and_the_values_go_to_the_maxima_author():
    """Bench, 2026-11-02: degenerate draws read as the text author's, who can't change them, cost whole builds."""
    from agents.small_steps_format import parse_reading
    assert parse_reading("FIX:\nvalues: Variant 2: u.v = 0\ntext: Variant 1: 3th\n- Variant 3: a typo") == (
        False, ["Variant 1: 3th", "Variant 3: a typo"], [], ["Variant 2: u.v = 0"])

    steps = Steps(writer__read=["FIX:\nvalues: Variant 2: the two vectors are perpendicular, so (b) is trivial", "OK:"])
    result, _ = _build(steps)
    assert result.succeeded
    assert len(steps.asked("maxima", "core")) == 2 and len(steps.asked("writer", "text")) == 1
    assert "the two vectors are perpendicular" in steps.asked("maxima", "core")[1]["user_message"]
    assert "draw from a list of the good ones" in steps.asked("maxima", "core")[1]["user_message"]


class CollidingStack(FakeStack):
    """
    STACK's ATAlgEquiv on the probe: True for the marked mistake on the first variant only (a collision on
    some draws), or on every variant with `everywhere` (the answer in another form).
    """

    def __init__(self, marker="m1_1: 2*a*x+b;", everywhere=False, identical=False, **kwargs):
        super().__init__(**kwargs)
        self.marker, self.everywhere, self.identical = marker, everywhere, identical

    def render(self, xml):
        data, error = super().render(xml)
        if "PROBE" in xml:
            seed = re.search(r"<deployedseed>(\d+)</deployedseed>", xml)
            verdict = "True" if self.marker in xml and (self.everywhere or self._first_seen(seed)) else "False"
            same = "True" if verdict == "True" and self.identical else "False"   # `is(a=b)`: the very same expression
            data["questionrender"] = f"<p>PROBE [{verdict}, {same}]</p>" + data["questionrender"]
        return data, error

    def _first_seen(self, seed) -> bool:
        """True on the first seed this stack renders a probe for, False on the others."""
        value = seed.group(1) if seed else ""
        if not hasattr(self, "first_seed"):
            self.first_seed = value
        return value == self.first_seed


def test_a_named_mistake_equal_to_the_model_answer_goes_back_before_the_grading():
    """Bench, 2026-11-02: a mistake equal to the answer on some draws failed the grading round after round."""
    colliding = CORE.replace("m1_1: a*x+b;", "m1_1: 2*a*x+b;")
    steps = Steps(maxima__core=[colliding, CORE])
    result, _ = _build(steps, CollidingStack())

    assert result.succeeded
    assert len(steps.asked("maxima", "core")) == 2
    assert "The named mistake m1_1 equals ta1 on variant" in steps.asked("maxima", "core")[1]["user_message"]
    assert not steps.asked("maxima", "grading")[0]["user_message"].count("equals ta1"), "found before the grading"


# --- Choice boxes (2026-11-02, plan step 4) --------------------------------------------------------

CHOICE_SETTINGS = {**SETTINGS, "input_types": ["algebraic", "numerical", "matrix", "radio", "dropdown", "checkbox"]}
RADIO_CORE = """QUESTIONVARIABLES:
a | rand(5)+1 | the root
ta1 | [[1, true, string(a)], [2, false, string(-a)], [3, false, "0"]] | the options
m1_1 | 2 | the opposite sign
ANSWERS:
ans1 | radio | ta1 | the positive root
MISTAKES:
m1_1 | ans1 | 0 | took the negative root"""
RADIO_TEXT = """QUESTIONTEXT:
<p>Which is the positive root of x^2 = {@a@}^2?</p>
[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]"""


def test_a_choice_box_is_built_by_code_from_the_options_the_maxima_author_writes():
    steps = Steps(maxima__core=[RADIO_CORE], writer__text=[RADIO_TEXT],
                  writer__feedback=["FEEDBACK m1_1: <p>That root is negative.</p>\nFEEDBACK wrong: <p>Square it back.</p>"])
    result, _ = _build(steps, settings=CHOICE_SETTINGS)

    assert result.succeeded, result.round_failures
    assert not steps.asked("maxima", "grading"), "a choice box's grading is code's: no model call"
    fields_text = result.final_fields
    assert "TYPE: radio" in fields_text and "SHOWVALIDATION: 0" in fields_text and "MUSTVERIFY: 0" in fields_text
    prt = fields_text.split("PRT prt_ans1:", 1)[1].split("QTEST", 1)[0]
    assert "TANS: first(mcq_correct(ta1))" in prt and "TANS: m1_1" in prt
    assert "INPUT ans1: first(mcq_correct(ta1))" in fields_text, "the test case enters the right option's value"
    # The core's own check too (bench, 2026-11-02: it entered the whole options list, 0 of 20 built).
    core_fields = fields(parse_core(RADIO_CORE, CHOICE_SETTINGS["input_types"]), RADIO_TEXT.split("\n", 1)[1])
    assert "INPUT ans1: first(mcq_correct(ta1))" in core_fields and "INPUT ans1: ta1" not in core_fields


def test_a_checkbox_is_compared_as_a_set():
    core = RADIO_CORE.replace("ans1 | radio | ta1", "ans1 | checkbox | ta1").replace("m1_1 | 2 |", "m1_1 | [2] |")
    steps = Steps(maxima__core=[core], writer__text=[RADIO_TEXT],
                  writer__feedback=["FEEDBACK m1_1: <p>That root is negative.</p>\nFEEDBACK wrong: <p>Square it back.</p>"])
    result, _ = _build(steps, settings=CHOICE_SETTINGS)

    assert result.succeeded, result.round_failures
    prt = result.final_fields.split("PRT prt_ans1:", 1)[1].split("QTEST", 1)[0]
    assert "SANS: setify(ans1)\nTANS: setify(mcq_correct(ta1))" in prt and "TANS: setify(m1_1)" in prt



def test_a_mistake_equal_to_the_answer_on_every_draw_is_a_form_for_the_grading_to_test():
    """Bench, 2026-11-02 (B35, B41): an expanded answer where the factored one is asked, sent back as a collision."""
    form = CORE.replace("m1_1: a*x+b;", "m1_1: 2*a*x+b;")
    steps = Steps(maxima__core=[form], maxima__grading=["CHECK: AlgEquiv", "CHECK: FacForm x"])
    result, _ = _build(steps, CollidingStack(everywhere=True))

    assert len(steps.asked("maxima", "core")) == 1, "not a collision: no core round"
    first = steps.asked("maxima", "grading")[0]["user_message"]
    assert "m1_1 equals the model answer in value on every draw" in first
    assert "AlgEquiv can't tell m1_1 from the model answer" in steps.asked("maxima", "grading")[1]["user_message"]
    assert "TEST: FacForm" in result.final_fields


def test_a_mistake_that_is_the_model_answer_itself_goes_back_to_the_core_not_to_a_form_test():
    """GLM-5.3 Flash, 2026-11-03 (B7): `m1_1: (b-d)/(a-c)` simplified to x0, and the grading was told to test a form."""
    same = CORE.replace("m1_1: a*x+b;", "m1_1: 2*a*x+b;")
    steps = Steps(maxima__core=[same, CORE])
    result, _ = _build(steps, CollidingStack(everywhere=True, identical=True))

    assert len(steps.asked("maxima", "core")) == 2, "the core is asked again"
    again = steps.asked("maxima", "core")[1]["user_message"]
    assert "The named mistake m1_1 is ta1 itself on every variant" in again
    assert "TEST: AlgEquiv" in result.final_fields and "FacForm" not in result.final_fields


def test_a_feedback_reply_missing_a_slot_keeps_what_it_wrote_and_asks_only_the_rest():
    """GLM-5.3 Flash, 2026-11-03 (B17): three whole replies, each missing a slot, ended the round."""
    steps = Steps(writer__feedback=["FEEDBACK m1_1: <p>Bring the exponent down.</p>",
                                    "FEEDBACK wrong: <p>Term by term.</p>"])
    result, _ = _build(steps)

    assert result.succeeded and result.round_failures == []
    assert "Write only that line: the others are kept." in steps.asked("writer", "feedback")[1]["user_message"]
    assert "Bring the exponent down." in result.final_fields and "Term by term." in result.final_fields


def test_a_note_after_the_questions_last_tag_is_not_part_of_the_question():
    """GLM-5.3 Flash, 2026-11-03 (B7): "OK: each variant reads well..." was left in the question students read."""
    noted = TEXT + "\n\nOK: each variant reads well, the input box sits where the answer is asked.\n<p>Exactly.</p>"
    steps = Steps(writer__text=[noted])
    result, _ = _build(steps)

    assert result.succeeded
    assert "each variant reads well" not in result.final_fields and "<p>Exactly.</p>" in result.final_fields


def test_a_word_stack_forbids_that_the_answers_use_is_allowed_by_code_with_no_call():
    """GLM-5.3 Flash, 2026-11-03 (B17): `lam` in the model answer, refused as the student's, three core rounds."""
    refused = StackApiCheckResult(passed=False, messages=[
        "Seed 1: 1 test case(s) failed \u2014 Test case 1, input 'ans1': entered 'lam^2+7*lam+10' (status: Invalid, "
        'errors: Forbidden variable or constant: <span class="stacksyntaxexample">lam</span>.)'])
    steps = Steps()
    result, _ = _build(steps, FakeStack(checks=[refused]))

    assert result.succeeded and len(steps.asked("maxima", "core")) == 1
    assert "ALLOWWORDS: lam" in result.final_fields
    assert "ans1 allows `lam`: its answers are written with it" in result.deviations


def test_feedback_lines_naming_the_answer_before_the_slot_read():
    """GLM-5.3 Flash, 2026-11-03 (B18): `FEEDBACK ans1 wrong:` read as a missing `wrong`, three replies."""
    steps = Steps(writer__feedback=["FEEDBACK ans1 m1_1: <p>Bring the exponent down.</p>\n"
                                    "FEEDBACK ans1 wrong: <p>Term by term.</p>"])
    result, _ = _build(steps)

    assert result.succeeded and len(steps.asked("writer", "feedback")) == 1
    assert "Term by term." in result.final_fields


def test_follow_none_with_a_reason_after_it_is_no_follow_through():
    """GLM-5.3 Flash, 2026-11-03 (B15): `FOLLOW: none — the plan grades the inputs independently`, refused 3 times."""
    steps = Steps(maxima__grading=[GRADING + "\nFOLLOW: none \u2014 the plan grades the two inputs independently."])
    result, _ = _build(steps)
    assert result.succeeded and len(steps.asked("maxima", "grading")) == 1


def test_a_question_variable_copied_unchanged_into_the_feedback_variables_is_dropped():
    """GLM-5.3 Flash, 2026-11-03 (B7): `m1_1` copied into FEEDBACKVARIABLES, refused three replies running."""
    steps = Steps(maxima__grading=["CHECK: flag\nFEEDBACKVARIABLES:\nm1_1: a*x + b;\nok: algebraic_equivalence(ans1, ta1);"])
    result, _ = _build(steps)

    assert result.succeeded and len(steps.asked("maxima", "grading")) == 1
    prt = result.final_fields.split("PRT prt_ans1:", 1)[1]
    assert "ok: is(is(algebraic_equivalence(ans1, ta1)) = true);" in prt and "m1_1: a*x + b;" not in prt


def test_feedback_in_another_language_than_the_question_goes_back_free():
    """GLM-5.3 Flash, 2026-11-03 (B18): the feedback on part (b) came in Chinese, the question in English."""
    chinese = "FEEDBACK m1_1: <p>\u6307\u6570\u8981\u4e58\u4e0b\u6765\u3002</p>\nFEEDBACK wrong: <p>\u9010\u9879\u6c42\u5bfc\u3002</p>"
    steps = Steps(writer__feedback=[chinese, FEEDBACK])
    result, _ = _build(steps, settings={**SETTINGS, "tools": ["tidy_castext"]})

    assert result.succeeded and result.round_failures == []
    assert "but the question isn't" in steps.asked("writer", "feedback")[1]["user_message"]


def test_the_text_author_reads_variants_that_differ():
    """GLM-5.3 Flash, 2026-11-03 (B14): two alike among three read was called a fault of the draws, 3 rounds."""
    class SomeAlike(FakeStack):
        def render(self, xml):
            data, error = super().render(xml)
            data["questionrender"] = re.sub(r"seed 2\b", "seed 1", data["questionrender"])  # 1 and 2 alike
            return data, error

    steps = Steps()
    result, _ = _build(steps, SomeAlike())
    read = steps.asked("writer", "read")[0]["user_message"]
    assert result.succeeded and "Variant 3:" in read
    assert read.count("(drawn with seed 1)") == 1 and "(drawn with seed 3)" in read and "(drawn with seed 4)" in read


def test_a_model_answer_or_a_mistake_written_as_its_value_is_made_a_variable():
    """GLM-5.3 Flash, 2026-11-03 (B28): `ans1 | algebraic | a*r^(n-1)`; Grok, 2026-11-02: `m1_1 | 2*a | 0 | ...`."""
    core = parse_core("QUESTIONVARIABLES:\na: rand(5)+1;\nr: 2;\nn: 4;\nANSWERS:\nans1 | algebraic | a*r^(n-1) | the term\n"
                      "MISTAKES:\nm1_1 | a*r^n | 0 | one power too many", ["algebraic"], tidy=True, fixes=[])
    assert core.answers[0].tans == "ta1" and "ta1: a*r^(n-1);" in core.variables
    assert core.mistakes[0].input == "ans1" and "m1_1: a*r^n;" in core.variables
    with pytest.raises(ReplyError, match="isn't defined in QUESTIONVARIABLES"):
        parse_core("QUESTIONVARIABLES:\na: 1;\nANSWERS:\nans1 | algebraic | a*2 | t", ["algebraic"])  # tidy off


def test_a_slots_description_copied_into_the_feedback_goes():
    """GLM-5.3 Flash, 2026-11-03 (B24): "shown when the student's answer equals ..., scores 0: <p>..." for students."""
    from agents.small_steps_format import parse_feedback
    feedback, _ = parse_feedback("FEEDBACK m1_1: shown when the answer is the cosine, scores 0: <p>Swapped.</p>\n"
                                 "FEEDBACK wrong: <p>Look again.</p>", {"m1_1": "", "wrong": ""})
    assert feedback == {"m1_1": "<p>Swapped.</p>", "wrong": "<p>Look again.</p>"}


def test_the_reader_is_shown_the_render_without_the_braces_that_only_group():
    """GLM-5.3 Flash loops, 2026-11-03 (B52, B53): STACK's own braces round a value were read as on the page."""
    from agents.small_steps import _for_reader
    assert _for_reader(r"\(A = {\left[ -4 , 1 \right]}\), \(e^{ {3}x}\), \(\frac{-12}{-3}\), \(\{ {3}, {-3} \}\)") == (
        r"\(A = \left[ -4 , 1 \right]\), \(e^{ 3x}\), \(\frac{-12}{-3}\), \(\{ 3, -3 \}\)")


def test_the_display_checks_advice_goes_with_the_step_it_is_about():
    """GLM-5.3 Flash loops, 2026-11-03: a sign in the worked solution sent the text author a step too."""
    from agents.display_check import _SIGNS
    from agents.small_steps import _for_writer, _owner, _with_advice
    problems = ["Variant 2, worked solution: a sign written twice: `3 - -2`.", _SIGNS]
    joined = _with_advice(problems)
    assert len(joined) == 1 and joined[0].endswith(_SIGNS)
    assert _owner(joined[0]) == ("writer", "solution")
    # The worked solution may write the calculation inside the braces; the question text asks for a variable.
    assert _for_writer(joined[0]) == joined[0]
    text = _with_advice(["Variant 2, question text: a sign written twice: `x - -2`.", _SIGNS])[0]
    assert "ask for it with a NEED line" in _for_writer(text) and "simp=false" not in _for_writer(text)
    assert _with_advice(["ans1 fails"]) == ["ans1 fails"]


def test_the_feedback_and_the_solution_may_show_a_step_in_maxima_and_the_text_may_not():
    """Michele, 2026-11-03: the calculations inside {@...@}, so the engine writes the signs (26 of 27 rounds lost)."""
    from agents.small_steps_format import free_symbols
    symbols = free_symbols("a: rand(5)+1;\nb: -2;\nta1: a*x^2+b*x;")
    assert symbols == {"x"}
    step = "<p>\\({@ev(a*b+3, simp=false)@} = {@a*b+3@}\\), so \\({@ev(a*x^2+b*x, simp=false)@}\\).</p>"
    assert castext_problems(step, {"a", "b", "ta1"}, "the worked solution", symbols=symbols) == []
    assert castext_problems(step, {"a", "b", "ta1"}, "the question text")[0].startswith("In the question text, `{@ev(")
    typo = castext_problems("<p>{@a*c@}</p>", {"a", "b"}, "the worked solution", symbols=symbols)
    assert typo == ["In the worked solution, `{@a*c@}` uses `c`, which isn't defined: use the variables, or ask for "
                    "one with a NEED line."]
    assert "assigns" in castext_problems("<p>{@c: a*b@}</p>", {"a", "b"}, "the worked solution", symbols=symbols)[0]


def test_draws_that_repeat_the_same_question_go_back_to_the_core():
    """GLM-5.3 Flash, 2026-11-03 (B14): two of three variants were `|x-7| = 0`, round after round."""
    steps = Steps(maxima__core=[CORE, CORE])
    result, _ = _build(steps, FakeStack(alike=True))

    again = steps.asked("maxima", "core")[1]["user_message"]
    assert "Of 5 variants only 1 differ" in again and "too few different questions" in again


def test_a_candidate_core_before_any_question_text_is_not_refused_for_variants_alike():
    """Found the night of 2026-11-03: shown with its answer boxes alone, every candidate read as repeating."""
    from agents.small_steps import SmallStepsBuild
    build = SmallStepsBuild("GOAL: x", question_title="Q", existing_fields="", instruction=None,
                            client=FakeStack(alike=True), bank_root=None, settings=SETTINGS,
                            backends={a: Steps() for a in ("maxima", "writer", "solver", "diagnostician")})
    core = parse_core(CORE, SETTINGS["input_types"])
    assert not build.text and not any("differ" in p for p in build._core_alone_problems(core))
    build.text = "<p>{@fx@}</p>"
    assert any("only 1 differ" in p for p in build._core_alone_problems(core)), "with a text, the check holds"


def test_a_core_that_keeps_out_draws_with_s_assert_is_shown_how_to_exclude_them():
    """GLM-5.3 Flash, 2026-11-03 (B18): s_assert(cond, "message") failed the render twice, then the build."""
    asserting = CORE.replace("b: rand(10)+1;", 'b: rand(10)+1;\ns_assert(is(b # 3), "b not 3");')
    steps = Steps(maxima__core=[asserting, CORE])
    result, _ = _build(steps)

    assert result.succeeded and result.round_failures == [], "sent back free, before STACK"
    assert "s_assert stops the question" in steps.asked("maxima", "core")[1]["user_message"]


def test_the_feedback_cant_ask_the_additions_for_a_value_of_the_students_answer():
    """GLM-5.3 Flash, 2026-11-03 (B17): `ok` from the student's answer, asked of the additions three times."""
    good = "FEEDBACK m1_1: <p>Bring the exponent down.</p>\nFEEDBACK wrong: <p>Term by term.</p>"
    steps = Steps(writer__feedback=[good + "\nNEED:\nok | true when the student's ans1 is right", good])
    result, _ = _build(steps)

    assert result.succeeded and result.round_failures == []
    retry = steps.asked("writer", "feedback")[1]["user_message"]
    assert "NEED ok: a value from the student's answer isn't a question variable" in retry
    assert not steps.asked("maxima", "add"), "nothing to add"


def test_a_form_mistake_is_not_graded_by_a_flag_of_the_models_own():
    """GLM-5.3 Flash, 2026-11-03 (B15): `ok` by algebraic_equivalence got round the AlgEquiv refusal; two rounds lost."""
    form = CORE.replace("m1_1: a*x+b;", "m1_1: 2*a*x+b;")
    flag = "CHECK: flag\nFEEDBACKVARIABLES:\nok: algebraic_equivalence(ans1, ta1) and is(equal(denom(ans1), 1));"
    steps = Steps(maxima__core=[form], maxima__grading=[flag, "CHECK: EqualComAss"])
    result, _ = _build(steps, CollidingStack(everywhere=True))

    retry = steps.asked("maxima", "grading")[1]["user_message"]
    assert "a flag of your own can't tell m1_1 from the model answer" in retry and "EqualComAss" in retry
    assert "TEST: EqualComAss" in result.final_fields


def test_an_input_refusing_a_decimal_model_answer_is_let_take_decimals_by_code():
    """Bench, 2026-11-02 (B18, B53): "entered '36.6' ... contains floating point numbers" ended builds."""
    refused = StackApiCheckResult(passed=False, messages=[
        "Seed 1: 1 test case(s) failed — Test case 1, input 'ans1': entered '2.5' (status: Invalid, errors: Your "
        "answer contains floating point numbers, that are not allowed here."])
    steps = Steps()
    result, _ = _build(steps, FakeStack(checks=[refused]))

    assert result.succeeded and result.round_failures == [], "mended by code, no round spent"
    assert len(steps.asked("maxima", "core")) == 1
    assert "FORBIDFLOAT: 0" in result.final_fields and "Code tidied the inputs: ans1 take decimals" in result.deviations


def test_a_statement_with_its_meaning_and_an_aside_in_an_addition_read():
    """Haiku on the bench (2026-11-02): `name: expression | meaning`, and DEVIATIONS inside an ADD."""
    from agents.small_steps_format import variable_rows
    maxima, meanings = variable_rows('a: rand(5)+1 | the coefficient\nt: sconcat("|", a, "|") | a label')
    assert maxima == 'a: rand(5)+1;\nt: sconcat("|", a, "|");' and meanings == {"a": "the coefficient", "t": "a label"}
    added = parse_additions("ADD:\nshown | ev(fx, x=1) | f(1)\nDEVIATIONS: none, the values as asked", "fx: x^2;")
    assert added == "shown: ev(fx, x=1);"


def test_a_draw_loop_written_as_a_row_loses_its_empty_cell():
    """Held-out measure 3, 2026-11-03 (B67, B74, B75, B76): `for ... do (...) |` became `|;`, refused by the engine."""
    from agents.small_steps_format import variable_rows
    maxima, meanings = variable_rows("ok | false |\nfor t:1 thru 500 while not ok do (a: rand(9), ok: is(a > 2)) |\nta1 | a |")
    assert maxima == "ok: false;\nfor t:1 thru 500 while not ok do (a: rand(9), ok: is(a > 2));\nta1: a;"
    assert meanings == {}


def test_a_question_variable_named_as_the_grading_flag_is_renamed():
    """Held-out measures 2-3, 2026-11-03 (B76): the core's `ok` made every grading reply that defined its own refused."""
    fixes = []
    core = parse_core('QUESTIONVARIABLES:\nok | false | drawn well\nfor t:1 thru 50 while not ok do (a: rand(9), ok: is(a > 2)) |\n'
                      's | "ok" |\nta1 | a |\nANSWERS:\nans1 | algebraic | ta1 | a', ["algebraic"], tidy=True, fixes=fixes)
    assert core.variables == ('ok_draw: false;\nfor t:1 thru 50 while not ok_draw do (a: rand(9), ok_draw: is(a > 2));\n'
                              's: "ok";\nta1: a;'), "a string keeps its word"
    assert core.meanings["ok_draw"] == "drawn well"
    assert "QUESTIONVARIABLES: `ok`, the name the grading's flag takes, became `ok_draw`" in fixes


def test_a_finished_question_calling_numcheck_gets_its_block_and_the_models_never_see_it():
    """Loop 15, 2026-11-03 (B32, B53): `real_number_p(ans1)` as the sheet says, the block that defines it left out."""
    from agents.numcheck_block import with_numcheck
    core = parse_core("QUESTIONVARIABLES:\na | rand(5)+2 |\nta1 | a/2 |\nANSWERS:\nans1 | numerical | ta1 | half a",
                      ["numerical"])
    prt = "PRT prt_ans1:\nFEEDBACKVARIABLES:\nok: real_number_p(ans1) and equal_p(ans1, ta1);"
    finished = fields(core, "<p>Half of {@a@}? [[input:ans1]] [[validation:ans1]]</p>", prts={"ans1": prt})
    variables = finished.split("QUESTIONVARIABLES:\n", 1)[1]
    assert variables.startswith("/* @forbidwords") and "real_number_p(nc_t) :=" in variables
    assert variables.index("equal_p(nc_x, nc_y) :=") < variables.index("a: rand(5)+2;")
    assert "nc_" not in finished.split("QUESTIONNOTE:\n", 1)[1].split("\n\n")[0], "the note lists the question's own draws"
    assert "real_number_p(nc_t)" not in fields(core, "<p>{@a@}</p>"), "the core's check: no block"
    assert with_numcheck("a: 1;", "ok: is(a = 1);") == "a: 1;"
    own = "real_number_p(t) := numberp(t);"
    assert with_numcheck(own, "ok: real_number_p(ans1);") == own, "a question defining its own keeps it"


def test_a_need_for_an_expression_is_named_by_code_and_the_text_follows():
    """Haiku, 2026-11-03 (B3, B7): `NEED k*x^2 | ...` refused three replies running, in two builds of ten."""
    from agents.small_steps_format import parse_solution
    solution, needs = parse_solution("GENERALFEEDBACK:\n<p>The term is {@ k*x^2 @}, so {@a-c@} and {@b@}.</p>\n"
                                     "NEED:\nk*x^2 | the term\na-c | the difference\nb | the constant")
    assert solution == "<p>The term is {@shown_e1@}, so {@shown_e2@} and {@b@}.</p>"
    assert [(n.name, n.what) for n in needs] == [("shown_e1", "k*x^2, the term"), ("shown_e2", "a-c, the difference"),
                                                 ("b", "the constant")]
    with pytest.raises(ReplyError, match="isn't a variable name"):
        parse_solution("GENERALFEEDBACK:\n<p>x</p>\nNEED:\nthe slope m | what it is")


def test_a_meaning_holding_bars_stays_a_meaning():
    """Bench, 2026-11-02: `tanref: abs(b)/abs(a) | the reference ratio |b|/|a|` read as prose."""
    from agents.small_steps_format import variable_rows
    maxima, meanings = variable_rows("tanref: abs(b)/abs(a) | the ratio |b|/|a|\nm | abs(z) | the modulus |z|")
    assert maxima == "tanref: abs(b)/abs(a);\nm: abs(z);"
    assert meanings == {"tanref": "the ratio | b | / | a", "m": "the modulus | z"}


def test_what_haiku_left_unfixed_on_the_bench_is_mended_or_asked_free():
    """Bench, 2026-11-02, round 4: B53's rational model answer under NumSigFigs, B2's +c, B74's ans2."""
    from agents.small_steps import _constant_of_integration
    from agents.small_steps_format import Grading, _typed
    sigfigs = Grading(input="ans1", test="NumSigFigs", options="3")
    assert _typed("ta1", sigfigs, model=True) == "dispsf(ta1, 3)" and _typed("m1_1", sigfigs, model=False) == "float(m1_1)"
    assert _typed("ta1", Grading(input="ans1", test="AlgEquiv"), model=True) == "ta1"
    assert _constant_of_integration("ta1: %e^(3*x)/3 + c;", "ta1") == "+c"
    assert _constant_of_integration("c: rand(5);\nta1: a*x + c;", "ta1") == "", "a drawn c is no constant of integration"

    # One free letter: code grades it by Int itself (GLM-5.3 Flash, 2026-11-03, B2: refused three times running).
    antiderivative = CORE.replace("ta1: 2*a*x+b;", "ta1: a*x^3/3 + b*x^2/2 + c;")
    steps = Steps(maxima__core=[antiderivative], maxima__grading=["CHECK: AlgEquiv"])
    result, _ = _build(steps, settings=TIDY)
    assert "holds a constant of integration (`+c`)" in steps.asked("maxima", "grading")[0]["user_message"]
    assert len(steps.asked("maxima", "grading")) == 1 and "TEST: Int\nTESTOPTIONS: x" in result.final_fields
    # Two free letters: which one is the variable is the author's to say.
    two = CORE.replace("ta1: 2*a*x+b;", "ta1: x*t + c;")
    steps = Steps(maxima__core=[two], maxima__grading=["CHECK: AlgEquiv", "CHECK: Int x"])
    _build(steps, settings=TIDY)
    assert "grade it with `Int`" in steps.asked("maxima", "grading")[1]["user_message"]

    reads_answer = CORE.replace("m1_1: a*x+b;", "m1_1: a*x+b;\nseen: part(ans1, 1);")
    steps = Steps(maxima__core=[reads_answer, CORE])
    result, _ = _build(steps, settings=TIDY)
    assert result.succeeded and result.round_failures == []
    assert "`ans1`, a student's answer" in steps.asked("maxima", "core")[1]["user_message"]



def test_a_choice_box_s_option_values_are_fixed_keys():
    """Tried on the local STACK, 2026-11-02: drawn option values fail its tests, fixed keys pass."""
    drawn = RADIO_CORE.replace("[[1, true, string(a)], [2, false,", "[[a, true, string(a)], [2, false,")
    with pytest.raises(ReplyError, match="fixed keys"):
        parse_core(drawn, CHOICE_SETTINGS["input_types"], tidy=True)
    assert parse_core(RADIO_CORE, CHOICE_SETTINGS["input_types"], tidy=True).answers[0].type == "radio"


def test_a_reply_that_ran_out_of_room_is_asked_again_not_the_end_of_the_build():
    """GLM-5.3 Flash, 2026-11-03 (B73): 64,000 tokens of thinking ended the whole build with a crash."""
    from agents.backend import ResponseCutOffError

    class CutOnce(Steps):
        cut = False

        def generate(self, **kwargs):
            if kwargs.get("agent_label") == "maxima" and not CutOnce.cut:
                CutOnce.cut = True
                raise ResponseCutOffError("The model's response was cut off (hit the max_tokens limit).")
            return super().generate(**kwargs)

    steps = CutOnce()
    result, _ = _build(steps)
    assert result.succeeded
    assert "ran out of room" in steps.asked("maxima", "core")[0]["user_message"]



def test_a_flag_a_node_tests_is_made_true_or_false_on_every_answer():
    """GLM-5.3 Flash loops, 2026-11-03 (B15, B26, B34): is(equal(...)) gave unknown and the node errored."""
    from agents.small_steps import _flags_true_or_false
    code = "ok: is(equal(ratsimp(ans1), ta1)) and is(equal(denom(ans1), 1));\nis_m1_1: algebraic_equivalence(ans1, m1_1);\nd: denom(ans1);"
    assert _flags_true_or_false(code, {"ok", "is_m1_1"}) == (
        "ok: is(is(is(equal(ratsimp(ans1), ta1)) and is(equal(denom(ans1), 1))) = true);\n"
        "is_m1_1: is(is(algebraic_equivalence(ans1, m1_1)) = true);\nd: denom(ans1);")
    assert _flags_true_or_false("ok: is(is(x) = true);", {"ok"}) == "ok: is(is(x) = true);", "once only"
    # The first form, is((E) = true), was false for every comparison (`is((3 > 0) = true)` on the engine) and
    # cut a two-line definition in half (B51, loops 11-12): the inner is() evaluates, whole statements only.
    assert _flags_true_or_false("ok: setify(ans1) = setify(ta1);", {"ok"}) == "ok: is(is(setify(ans1) = setify(ta1)) = true);"
    two_lines = "/* a; b */\nok: if none_p then true\n   else is(ans2 = ta2);\nz: 1;"
    assert _flags_true_or_false(two_lines, {"ok"}) == (
        "/* a; b */\nok: is(is(if none_p then true\n   else is(ans2 = ta2)) = true);\nz: 1;")


# --- Going up a model when a step is stuck (Michele, 2026-11-03: "modelli dinamici") -------------------

class _Ladder:
    """build_backend for the ladder's rungs, in a test: each model's backend is a Steps of its own."""

    def __init__(self, **by_model):
        self.by_model, self.built = by_model, []

    def __call__(self, agent_name=None, model=None, **_kwargs):
        self.built.append((agent_name, model))
        return self.by_model[model]


def test_a_reply_that_never_reads_goes_up_a_model_and_back_down(monkeypatch):
    import agents.backend_router as router
    higher = Steps()
    ladder = _Ladder(**{"claude-haiku-5-5": higher})
    monkeypatch.setattr(router, "build_backend", ladder)
    steps = Steps(maxima__core=["nonsense"] * 3)
    result, _ = _build(steps, settings={**SETTINGS, "format_retries": 2, "escalate": ["claude-haiku-5-5"]})

    assert result.succeeded
    assert ladder.built == [("maxima", "claude-haiku-5-5")] and len(higher.asked("maxima", "core")) == 1
    assert "A REPLY BEFORE YOURS DIDN'T READ" in higher.asked("maxima", "core")[0]["user_message"]
    assert steps.asked("maxima", "grading"), "back down: the next step is the small model's again"
    assert "The maxima went up to claude-haiku-5-5 once" in result.deviations


def test_the_same_failure_twice_goes_up_a_model_before_it_stops(monkeypatch):
    import agents.backend_router as router
    higher = Steps()
    monkeypatch.setattr(router, "build_backend", _Ladder(**{"claude-haiku-5-5": higher}))
    same = StackApiCheckResult(passed=False, messages=["  Test case 2, PRT 'prt_ans1': got score 0 (expected 1)"])
    stack = FakeStack(checks=[StackApiCheckResult(passed=True, messages=["ok"]), same, same])
    result, _ = _build(Steps(), stack, settings={**SETTINGS, "check_rounds": 4, "escalate": ["claude-haiku-5-5"]})

    assert result.succeeded, "the higher model's grading passed the third check"
    assert higher.asked("maxima", "grading"), "the stuck step was asked of the higher model"



# --- The sheet: the core as one reply, checked on every draw, written as Maxima by code (2026-11-03 night) ---

SHEET = """PARAMETERS:
a | integer -5..5, not 0 | the leading coefficient, never 0
b | integer 1..10 | the linear coefficient
CONDITIONS:
(none)
VALUES:
fx | a*x^2+b*x | the function
ANSWERS:
ans1 | algebraic | 2*a*x+b | the derivative of fx
MISTAKES:
m1_1 | ans1 | 0 | a*x+b | forgot to bring the exponent down"""
SHEET_SETTINGS = {**SETTINGS, "sheet": True}


class SheetStack(FakeStack):
    """The engine with the sheet's check: each check render answers the next report (`good#different#bad#shown`)."""

    def __init__(self, reports=(), **kwargs):
        super().__init__(**kwargs)
        self.reports = list(reports)
        self.check_renders = 0

    def render(self, xml):
        if "SHEETREPORT" in xml:
            self.check_renders += 1
            report = self.reports.pop(0) if self.reports else "100#100#0#"
            return {"questionrender": f'<p>SHEETREPORT["{report}"]SHEETREPORT</p>', "questionsamplesolutiontext": ""}, None
        return super().render(xml)


def test_with_the_sheet_the_core_is_one_reply_checked_on_every_draw_and_code_writes_the_maxima():
    steps = Steps()
    stack = SheetStack()
    result, _ = _build(steps, stack, settings=SHEET_SETTINGS)

    assert result.succeeded, result.round_failures
    assert not steps.asked("maxima", "core") and len(steps.asked("maxima", "sheet")) == 1, "one reply, no core"
    assert stack.check_renders == 1, "the engine computed the sheet on its draws"
    assert "a: rand([-5,-4,-3,-2,-1,1,2,3,4,5]);" in result.final_fields
    assert "fx: a*x^2+b*x;" in result.final_fields and "ta1: 2*a*x+b;" in result.final_fields
    assert "m1_1: a*x+b;" in result.final_fields
    assert "THE SHEET (what the question is meant to be" in steps.asked("writer", "read")[0]["user_message"]


def test_a_draw_where_the_sheet_goes_wrong_comes_back_at_once_naming_its_values():
    """The engine's check (agents/small_steps_sheet.py): a free re-ask, not a round."""
    steps = Steps(maxima__sheet=[SHEET.replace("a*x+b | forgot", "2*a*x+b | forgot"), SHEET])
    stack = SheetStack(reports=["100#100#100#[1,2] -> m1_1 equals ta1;; [2,3] -> m1_1 equals ta1", "100#100#0#"])
    result, _ = _build(steps, stack, settings=SHEET_SETTINGS)

    assert result.succeeded and result.round_failures == []
    second = steps.asked("maxima", "sheet")[1]["user_message"]
    assert "On 100 of 100 good draws the sheet goes wrong, e.g. a = 1, b = 2: m1_1 equals ta1; a = 2, b = 3" in second
    assert "Keep those draws out with a CONDITION" in second


def test_a_value_the_reader_finds_wrong_asks_the_sheet_again_with_a_condition_to_add():
    with_condition = SHEET.replace("CONDITIONS:\n(none)", "CONDITIONS:\nb # 2 | no double root")
    steps = Steps(writer__read=["FIX:\nvalues: Variant 2: b = 2 gives a double root", "OK:"],
                  maxima__sheet=[SHEET, with_condition])
    result, _ = _build(steps, SheetStack(), settings=SHEET_SETTINGS)

    assert result.succeeded, result.round_failures
    again = steps.asked("maxima", "sheet")[1]["user_message"]
    assert "YOUR SHEET SO FAR:\nPARAMETERS:" in again and "b = 2 gives a double root" in again
    assert "Keep those draws out with a CONDITION in the sheet" in again and "cartesian_product(setify(L1)" not in again
    assert "sheet_good: sublist(listify(cartesian_product(setify([1,2,3,4,5,6,7,8,9,10])))" in result.final_fields
    assert "is(b # 2)" in result.final_fields


def test_of_several_sheets_the_one_with_the_most_different_answers_is_kept():
    """Michele, 2026-11-03 night: the first that passes isn't the best."""
    narrow = SHEET.replace("b | integer 1..10 |", "b | one of [1, 2] |")
    steps = Steps(maxima__sheet=[narrow, SHEET])
    result, _ = _build(steps, SheetStack(reports=["20#20#0#", "100#100#0#"]),
                       settings={**SHEET_SETTINGS, "core_candidates": 2})

    assert result.succeeded
    assert "b: rand([1,2,3,4,5,6,7,8,9,10]);" in result.final_fields, "the sheet with 100 different answers"


def test_a_sheet_that_reads_wrong_goes_back_with_the_line_to_write():
    from agents.small_steps_sheet import MAX_COMBINATIONS, draw_code, parse_sheet
    with pytest.raises(ReplyError, match="write its values as `integer LO..HI`"):
        parse_sheet("PARAMETERS:\na | some numbers | x\nANSWERS:\nans1 | algebraic | a | y", ["algebraic"])
    with pytest.raises(ReplyError, match="Maxima expression of the model answer"):
        parse_sheet("PARAMETERS:\na | integer 1..5 | x\nANSWERS:\nans1 | algebraic | the answer", ["algebraic"])
    with pytest.raises(ReplyError, match="a box's type: write the answer itself"):
        parse_sheet("PARAMETERS:\na | integer 1..5 | x\nANSWERS:\nans1 | algebraic | algebraic | y", ["algebraic"])
    with pytest.raises(ReplyError, match="the wrong answer as a Maxima expression"):
        parse_sheet("PARAMETERS:\na | integer 1..5 | x\nANSWERS:\nans1 | algebraic | a | y\n"
                    "MISTAKES:\nm1_1 | ans1 | 0 | forgot it", ["algebraic"])
    wide = parse_sheet("PARAMETERS:\na | integer 1..100 | x\nb | integer 1..100 | y\nCONDITIONS:\na # b | z\n"
                       "ANSWERS:\nans1 | algebraic | a+b | w", ["algebraic"])
    assert MAX_COMBINATIONS < 10000 and draw_code(wide).startswith("sheet_met: false;\nfor sheet_k: 1 thru 500"), \
        "too many combinations to list: drawn again until the conditions hold (B42, 2026-11-03 night)"
    with pytest.raises(ReplyError, match="after `not`, list only the values to leave out"):
        parse_sheet("PARAMETERS:\nu1 | integer -5..5, not all of u1,u2,u3 zero | x\nANSWERS:\nans1 | algebraic | u1 | y",
                    ["algebraic"])
    assert parse_sheet("UNSUPPORTED: a drawing", ["algebraic"]) is None


def test_a_parameter_drawn_by_maxima_is_drawn_again_in_order_until_the_conditions_hold():
    """The engine's check of the night of 2026-11-03: `A` drawn with `n` before `n` was."""
    from agents.small_steps_sheet import check_code, draw_code, parse_sheet, variables
    sheet = parse_sheet("PARAMETERS:\nn | one of [2, 3] | size\nA | drawn genmatrix(lambda([i,j], rand(19)-9), n, n) | A\n"
                        "B | drawn genmatrix(lambda([i,j], rand(19)-9), n, n) | B\nCONDITIONS:\nA # B | different\n"
                        "ANSWERS:\nans1 | matrix | A-B | the difference\nMISTAKES:\nm1_1 | ans1 | 0 | B-A | reversed",
                        ["matrix"])
    assert draw_code(sheet) == ("sheet_met: false;\nfor sheet_k: 1 thru 500 while not sheet_met do (n: rand([2, 3]), "
                                "A: genmatrix(lambda([i,j], rand(19)-9), n, n), B: genmatrix(lambda([i,j], rand(19)-9), "
                                "n, n), sheet_met: is(A # B));")
    assert variables(sheet).endswith("ta1 | A-B | the model answer to ans1: the difference\n"
                                     "m1_1 | B-A | the mistake on ans1: reversed")
    code = check_code(sheet, [("ta1", "A-B"), ("m1_1", "B-A")])
    assert "sheet_all: makelist(sheet_draw(), sheet_k, 1, 200);" in code
    assert 'if algebraic_equivalence(r[2], r[1]) then f: endcons("m1_1 equals ta1", f)' in code


def test_the_engines_report_on_the_draws_reads_as_problems_naming_them():
    from agents.small_steps_sheet import parse_sheet, read_check
    sheet = parse_sheet(SHEET, ["algebraic"])
    assert read_check('<p>SHEETREPORT["100#100#0#"]SHEETREPORT</p>', sheet) == [] and sheet.different == 100
    assert read_check('<p>SHEETREPORT["0#0#0#"]SHEETREPORT</p>', sheet) == [
        "No draw meets every condition: loosen one of them, or widen a parameter's values."]
    problems = read_check('<p>SHEETREPORT["30#1#2#[-3,0] -> an error;; [1,1] -> m1_1 equals ta1"]SHEETREPORT</p>', sheet)
    assert problems[0].startswith("On 2 of 30 good draws the sheet goes wrong, e.g. a = -3, b = 0: an error; "
                                  "a = 1, b = 1: m1_1 equals ta1.")
    assert problems[1] == "All 30 good draws give the same model answers: make the answers depend on the parameters."
    assert read_check("<p>no report</p>", sheet) == [], "nothing to read: the core's own checks say the rest"


def test_several_gradings_at_once_and_the_engine_keeps_the_one_that_fails_least():
    """Change 4 (2026-11-03): generate and verify for the grading, as for the core."""
    class FailsNumRelative(FakeStack):
        def check_question(self, xml):
            if "<answertest>NumRelative</answertest>" in xml:
                return StackApiCheckResult(passed=False, messages=["  Test case 1, PRT 'prt_ans1': got score 0 (expected 1)"])
            return super().check_question(xml)

    steps = Steps(maxima__grading=["CHECK: NumRelative 0.1", GRADING])
    result, _ = _build(steps, FailsNumRelative(), settings={**SETTINGS, "grading_candidates": 2})

    assert result.succeeded and result.round_failures == []
    assert len(steps.asked("maxima", "grading")) == 2, "two at once, no round on the wrong one"
    assert "TEST: AlgEquiv" in result.final_fields and "NumRelative" not in result.final_fields


def test_with_the_sheet_variants_only_alike_are_a_note_not_a_new_sheet():
    """The sheet's first trial, 2026-11-03 (B18): "variants alike" became a condition that kept out every draw."""
    from agents.small_steps_sheet import conditions_from
    assert conditions_from("if caso = 1 then x > 0 | when caso is 1") == [("if caso = 1 then x > 0 else true", "when caso is 1")]

    steps = Steps(writer__read=["FIX:\nvalues: Variants 1 and 3 are alike: the same angle"])
    result, _ = _build(steps, SheetStack(), settings=SHEET_SETTINGS)
    assert result.succeeded and len(steps.asked("maxima", "sheet")) == 1
    assert "The text author found variants alike" in result.deviations


def test_a_sheets_mistake_read_from_the_students_answer_goes_back():
    """The second sheet trial, 2026-11-03 (B18): a mistake read from the student's own answer."""
    reads_answer = SHEET.replace("a*x+b | forgot", "ans1+1 | forgot")
    steps = Steps(maxima__sheet=[reads_answer, SHEET])
    result, _ = _build(steps, SheetStack(), settings={**TIDY, "sheet": True, "format_retries": 2})

    assert result.succeeded, result.round_failures
    assert len(steps.asked("maxima", "sheet")) == 2 and "ans1" in steps.asked("maxima", "sheet")[1]["user_message"]


def test_the_sheets_loop_13_slips_go_back():
    """Loop 13, 2026-11-03: prose in a condition (B26)."""
    from agents.small_steps_sheet import conditions_from
    with pytest.raises(ReplyError, match="A condition is a Maxima comparison"):
        conditions_from("gcd(a, b) = 1 for any integer pair | coprime")


def test_the_maxima_author_never_sees_its_flags_wrapped_and_a_setting_asked_for_is_renamed():
    """Held-out measure 2, 2026-11-03: B75 copied the wrapped form back (is(is(is(...)))); B70 asked for `simp`."""
    flag = "CHECK: flag\nFEEDBACKVARIABLES:\nok: algebraic_equivalence(ans1, ta1);"
    failed = StackApiCheckResult(passed=False, messages=["  Test case 2, PRT 'prt_ans1': got score 0 (expected 1)"])
    steps = Steps(maxima__grading=[flag, flag])
    result, _ = _build(steps, FakeStack(checks=[StackApiCheckResult(passed=True, messages=["ok"]), failed]))
    assert result.succeeded
    assert "is(is(" not in steps.asked("maxima", "grading")[1]["user_message"], "its own text, not the wrapped one"
    assert "ok: is(is(algebraic_equivalence(ans1, ta1)) = true);" in result.final_fields

    simp = TEXT.replace("{@fx@}", "{@simp@}") + "\nNEED:\nsimp | f, shown simplified"
    steps = Steps(writer__text=[simp], maxima__add=["ADD:\nsimp_shown: fx;"])
    result, _ = _build(steps)
    assert result.succeeded and "{@simp_shown@}" in result.final_fields
    assert "simp_shown | f, shown simplified" in steps.asked("maxima", "add")[0]["user_message"]


def test_a_finished_build_records_who_checked_what_and_that_no_person_has_yet():
    """STACK's own review list (upstream issue 1925): never present passing tests or an agent's approval as a person's."""
    result, _ = _build(Steps())
    record = [line for line in result.deviations.splitlines() if line.startswith("Checked by code and the engine:")]
    assert len(record) == 1
    assert "the engine ran every test case on 1 variant and" in record[0]
    assert "By AI: the text author read the question on" in record[0] and "a blind student solved" in record[0]
    assert record[0].endswith("By a person: not yet; passing checks are not a person's approval.")


def test_a_step_inside_the_braces_holds_no_latex_or_string():
    r"""The varied set, 2026-11-03 night (B89): `{@\sconcat("\\left(", a5, ...)@}`, refused by the engine."""
    problems = castext_problems(r'<p>\({@\sconcat("\\left(", a5)@}\)</p>', {"a5"}, "the feedback wrong", symbols=set())
    assert problems and "holds LaTeX or a string" in problems[0]


# --- What only the student's answer could give (B6, 2026-11-04) ----------------------------------
# B6 asked for boxes shown by the student's choice: an `[[if]]` on it, a variable asked for it, and a
# Maxima author who read ans1 three replies running; one build passed with the boxes never shown.

DYNAMIC_BLOCKS = "===== Authoring/Question_blocks/Dynamic_blocks.md ====="


def test_a_need_on_the_student_s_answer_goes_back_with_stack_s_pages_on_blocks():
    asking = TEXT + '\n[[if test="picked"]]<p>More.</p>[[/if]]\nNEED:\npicked | true when the student chose 2'
    steps = Steps(writer__text=[asking, TEXT])
    result, _ = _build(steps)

    assert result.succeeded
    retry = steps.asked("writer", "text")[1]["user_message"]
    assert "NEED picked: it depends on the student's answer" in retry
    assert DYNAMIC_BLOCKS in retry and "[[reveal" in retry, "the documentation comes with the fix"
    assert not steps.asked("maxima", "add"), "nothing asked that no question variable can hold"


def test_additions_only_the_student_s_answer_could_give_go_back_to_the_text_author():
    asking = TEXT + '\n[[if test="shown"]]<p>More.</p>[[/if]]\nNEED:\nshown | true for the second part'
    reads = "ADD:\nshown: is(ans1value=2);"
    steps = Steps(writer__text=[asking, TEXT], maxima__add=[reads, reads, reads])
    result, _ = _build(steps, settings=TIDY)

    assert result.succeeded, result.round_failures
    assert len(steps.asked("maxima", "add")) == 3, "the Maxima author's own retries first"
    fix = steps.asked("writer", "text")[1]["user_message"]
    assert "The question text asks for `shown`: it depends on the student's answer" in fix
    assert DYNAMIC_BLOCKS in fix


def test_a_name_made_on_a_student_s_answer_is_refused_in_the_question_variables():
    with pytest.raises(ReplyError, match="`ans1value`, a student's answer"):
        parse_core(CORE.replace("m1_1: a*x+b;", "m1_1: a*x+b;\nshown: is(ans1value=2);"), ["algebraic"], tidy=True)
    defined = CORE.replace("m1_1: a*x+b;", "m1_1: a*x+b;\nans1value: 2;\nshown: is(ans1value=2);")
    assert parse_core(defined, ["algebraic"], tidy=True), "a question variable of that name is no answer"


def test_unsupported_in_any_maxima_reply_goes_to_the_ai_author():
    asking = TEXT.replace("{@fx@}", "{@fshown@}") + "\nNEED:\nfshown | f with its terms in order"
    steps = Steps(writer__text=[asking], maxima__add=["ADD:\nUNSUPPORTED: boxes shown by the student's choice"])
    result, why = _build(steps)
    assert result is None and why == "boxes shown by the student's choice"

    steps = Steps(maxima__grading=["UNSUPPORTED: units"])
    result, why = _build(steps)
    assert result is None and why == "units"


def test_the_question_text_may_reveal_a_part_by_the_student_s_choice():
    core = parse_core(RADIO_CORE, CHOICE_SETTINGS["input_types"], tidy=True)
    text = ("[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]\n"
            '[[reveal input="ans1" value="2"]]<p>Why?</p>[[/reveal]]')
    assert castext_problems(text, {"a"}, "the question text") == []
    assert input_tag_problems(text, core.answers) == []
    # On the page a choice box's options are numbered 1, 2, 3 (the local 4.13's render).
    by_display = input_tag_problems(text.replace('value="2"', 'value="-a"'), core.answers)
    assert by_display and "the option's place in the list" in by_display[0]
    assert "an answer box" in input_tag_problems(text.replace('input="ans1"', 'input="ans9"'), core.answers)[0]


def test_a_box_a_reveal_hides_or_left_empty_by_its_model_answer_gets_allowempty():
    """B6, 2026-11-04: a hidden box is blank, and STACK never traverses a PRT on a blank box without it."""
    import types
    from agents.small_steps_format import Answer, boxes_left_empty, fields
    answers = [Answer("ans1", "radio", "ta1", "how many roots"), Answer("ans2", "algebraic", "ta2", "the root"),
               Answer("ans3", "algebraic", "ta3", "the other root"), Answer("ans4", "algebraic", "ta4", "the sum")]
    text = ("<p>[[input:ans1]] [[validation:ans1]]</p>\n"
            '[[reveal input="ans1" value="2"]]<p>[[input:ans2]] [[validation:ans2]]</p>[[/reveal]]\n'
            "<p>[[input:ans3]] [[validation:ans3]] [[input:ans4]] [[validation:ans4]]</p>")
    variables = "n: rand([0, 2]);\nta2: 3;\nta3: if n = 2 then -3 else EMPTYANSWER;\nta4: 0;"
    assert boxes_left_empty(text, variables, answers) == {"ans2", "ans3"}

    core = types.SimpleNamespace(variables=variables, answers=answers, floats_ok=set(), allow_words={})
    written = fields(core, text)
    blocks = {name: written.split(f"INPUT {name}:", 1)[1].split("\n\n", 1)[0] for name in ("ans1", "ans2", "ans3", "ans4")}
    assert "OPTIONS: allowempty" in blocks["ans2"] and "OPTIONS: allowempty" in blocks["ans3"]
    assert "allowempty" not in blocks["ans1"] + blocks["ans4"], "a box always shown and answered stays as it was"


def test_an_if_in_the_question_text_says_it_comes_before_the_answer():
    in_text = castext_problems('[[if test="picked"]]x[[/if]]', set(), "the question text")[0]
    assert "true/false variable" in in_text and "before the student answers" in in_text
    in_feedback = castext_problems('[[if test="picked"]]x[[/if]]', set(), "the feedback wrong")[0]
    assert "before the student answers" not in in_feedback, "a feedback reads the answer"


# --- The docs reader (agents/docs_reader.py, the block's `docs_reader`, 2026-11-04) ----------------

DOCS = {**SETTINGS, "tools": ["docs_reader"]}
REVEAL_SHEET = "Authoring/Question_blocks/Dynamic_blocks.md"
REVEAL_LINE = ("Shows content on a **single direct string match** of an input's value. No `else` clause. "
               "Best with true/false or MCQ inputs.")


def test_with_the_docs_reader_each_author_starts_with_the_question_s_quoted_documentation():
    steps = Steps(docs_finder__find=[f"PAGES:\n{REVEAL_SHEET}"], docs_reader__quote=[f"QUOTE:\n{REVEAL_LINE}"])
    result, _ = _build(steps, settings=DOCS)

    assert result.succeeded
    for label, ask in (("maxima", "core"), ("writer", "text")):
        call = steps.asked(label, ask)[0]
        assert f"STACK'S DOCUMENTATION FOR THIS (quoted from it):\n=== {REVEAL_SHEET} ===\n{REVEAL_LINE}" in call["user_message"]
        assert call["user_message"].endswith(ASK_OFFER), "the authors may ask"
        # No whole sheet besides the quotes (the same in both pipelines), but STACK's Maxima deltas for the Maxima
        # author (Michele, 2026-11-05: it must know how STACK's Maxima differs from the standard one).
        tail = call["system_prompt_tail"] or ""
        assert ("===== CAS/Maxima_background.md =====" in tail) == (label == "maxima")
        assert tail.count("=====") == (2 if label == "maxima" else 0), "that sheet only"
    assert all(ASK_OFFER not in call["user_message"] for call in steps.asked("solver")), "a blind student reads no docs"
    # Michele, 2026-11-04: the lookup at the start, once, for the whole question (a lookup per job made 28
    # finder calls a build).
    lookups = steps.asked("docs_finder")
    assert len(lookups) == 1 and "THE STEP: Build the whole question, in these steps:" in lookups[0]["user_message"]
    for job in ("Write the question's Maxima", "Write how one answer box is graded", "Write the question text",
                "Write the feedback", "Write the worked solution"):
        assert f"- {job}" in lookups[0]["user_message"], "the request names every step it serves"
    assert REVEAL_SHEET in result.selected_references


def test_an_author_s_ask_is_answered_from_the_documentation_then_asked_again():
    steps = Steps(writer__text=["ASK: how do I show a part only when the student picks an option?", TEXT],
                  docs_finder__find_ask=[f"PAGES:\n{REVEAL_SHEET}"], docs_reader__quote=[f"QUOTE:\n{REVEAL_LINE}"])
    result, _ = _build(steps, settings=DOCS)

    assert result.succeeded and result.round_failures == []
    again = steps.asked("writer", "text")[1]["user_message"]
    assert "THE ANSWERS TO YOUR QUESTIONS, quoted from STACK's documentation:" in again
    assert (f"ASK: how do I show a part only when the student picks an option?\n"
            f"STACK'S DOCUMENTATION FOR THIS (quoted from it):\n=== {REVEAL_SHEET} ===\n{REVEAL_LINE}") in again


def test_without_the_docs_reader_nobody_reads_the_docs_or_is_offered_them():
    steps = Steps()
    _build(steps)
    assert not steps.asked("docs_finder") and not steps.asked("docs_reader")
    assert ASK_OFFER not in steps.asked("writer", "text")[0]["user_message"]


def test_with_the_docs_reader_a_fix_brings_the_lines_quoted_for_what_went_wrong():
    steps = Steps(writer__read=["FIX:\n- variant 2: the question shows 1x", "OK:"])
    result, _ = _build(steps, settings=DOCS)

    assert result.succeeded
    asked = [call["user_message"] for call in steps.asked("docs_finder")]
    assert any("WHAT WENT WRONG:\nvariant 2: the question shows 1x" in m for m in asked), \
        "as ours' Retriever chooses again after a failed round"


def test_with_the_docs_reader_a_round_s_failures_are_looked_up_once():
    """
    The measures of 2026-11-04: a lookup at every fix was 41% of the build's estimated cost, and one per
    step a round still 28 finder calls a build. Michele: one lookup per cycle.
    """
    from agents.small_steps import SmallStepsBuild
    steps = Steps()
    build = SmallStepsBuild("a plan", question_title="Q", existing_fields="", instruction=None, client=FakeStack(),
                            bank_root=None, settings=DOCS, backends={agent: steps for agent in AGENTS})
    build._to_fix("writer feedback", ["the feedback on ans1 restates the question"])
    build._to_fix("writer feedback", ["the feedback on ans2 restates the question"])
    build._to_fix("maxima grading", ["ans1's grading takes a wrong form"])
    lookups = lambda: [c for c in steps.asked("docs_finder") if "WHAT WENT WRONG" in c["user_message"]]
    assert len(lookups()) == 1, "another step's fix in the same round reads the same lines"
    build.round += 1
    build._to_fix("writer feedback", ["the feedback on ans1 is empty"])
    assert len(lookups()) == 2, "a new round looks up again"


# --- Solved examples, quoted (the examples_reader tool, agents/examples_catalog.py, 2026-11-04) ------

EXAMPLE_LINE = '[[reveal input="ans1" value="2"]]<p>[[input:ans2]]</p>[[/reveal]]'


def _catalog():
    from agents.examples_catalog import Example
    fields = (f"QUESTIONTEXT:\n<p>How many? [[input:ans1]]</p>\n{EXAMPLE_LINE}\n\nINPUT ans1:\nTYPE: radio\nTANS: ta1\n\n"
              "INPUT ans2:\nTYPE: algebraic\nTANS: ta2\n")
    return {"Features/Reveal": Example("Features/Reveal", "Reveal", "STACK's feature example",
                                           ["input:algebraic", "input:radio", "block:reveal"], "How many?", fields),
            # Never in Small steps' index: a JSXGraph block it can't write.
            "Features/Graph": Example("Features/Graph", "Graph", "STACK's feature example",
                                      ["input:algebraic", "block:jsxgraph"], "Drag the point.", "QUESTIONTEXT:\nx\n")}


def test_with_the_examples_reader_alone_each_step_gets_pieces_of_examples_and_keeps_its_sheets(monkeypatch):
    monkeypatch.setattr("agents.small_steps.load_catalog", _catalog)
    steps = Steps(docs_finder__find=["PAGES:\nFeatures/Reveal"] * 5, docs_reader__quote=[f"QUOTE:\n{EXAMPLE_LINE}"] * 5)
    result, _ = _build(steps, settings={**SETTINGS, "tools": ["examples_reader"]})

    assert result.succeeded
    text = steps.asked("writer", "text")[0]
    assert f"SOLVED EXAMPLES FOR THIS (pieces quoted from them):\n=== Features/Reveal ===\n{EXAMPLE_LINE}" in text["user_message"]
    assert "CASText" in text["system_prompt_tail"], "without docs_reader the job's sheets stay"
    assert ASK_OFFER not in text["user_message"], "the ASK line is the documentation's"
    assert all("THE INDEX (examples)" in (c["system_prompt_tail"] or "") for c in steps.asked("docs_finder"))
    assert not any("Features/Graph" in (c["system_prompt_tail"] or "") for c in steps.asked("docs_finder")), \
        "only the examples the block could learn from are in its index"


def test_with_the_examples_reader_alone_a_fix_is_looked_up_in_the_examples_too(monkeypatch):
    """Michele, 2026-11-04: the examples are read like the rest of the documentation, at every moment."""
    monkeypatch.setattr("agents.small_steps.load_catalog", _catalog)
    steps = Steps(writer__read=["FIX:\n- variant 2: the question shows 1x", "OK:"])
    result, _ = _build(steps, settings={**SETTINGS, "tools": ["examples_reader"]})

    assert result.succeeded
    lookups = [c for c in steps.asked("docs_finder")
               if "WHAT WENT WRONG:\nvariant 2: the question shows 1x" in c["user_message"]]
    assert lookups and all("THE INDEX (examples)" in c["system_prompt_tail"] for c in lookups)


# --- The blind solver on several variants, choice boxes included (B6, 2026-11-04) ------------------

class _ChoiceStack(FakeStack):
    """Renders ans1 as a radio with three options, numbered as STACK's page numbers them, and a note per seed."""

    def render(self, xml):
        data, error = super().render(xml)
        seed = re.search(r"<deployedseed>(\d+)</deployedseed>", xml)
        data["questioninputs"] = {"ans1": {"samplesolution": {"": "1"}, "configuration": {"type": "radio", "options": {
            "": "(Clear my choice)", "1": "A", "2": "-A", "3": "0"}}}}
        data["questionnote"] = f"a = {seed.group(1) if seed else 1}"
        return data, error


def test_the_blind_solver_sees_a_choice_box_s_options_and_its_choice_is_graded():
    """B6's radio key was wrong on two cases of three and passed: the solver never graded a choice box."""
    steps = Steps(maxima__core=[RADIO_CORE, "KEEP"], writer__text=[RADIO_TEXT], solver__solve=["ans1: 2"],
                  writer__feedback=["FEEDBACK m1_1: <p>That root is negative.</p>\nFEEDBACK wrong: <p>Square it back.</p>"])
    result, _ = _build(steps, _ChoiceStack(solver_scores={"prt_ans1": 0}), settings=CHOICE_SETTINGS)

    assert result.succeeded
    seen = steps.asked("solver")[0]["user_message"]
    assert "[[input:ans1]] (a choice: answer with the number of the option you pick: 1 = A; 2 = -A; 3 = 0)" in seen
    asked = steps.asked("maxima", "core")[1]["user_message"]
    assert ("ans1, on the variant with a = 1: the student chose option 2 (-A); your model answer ta1 is "
            "option 1 (A).") in asked


def test_a_choice_is_compared_by_its_place_on_the_page_with_the_teacher_s():
    """
    On the local 4.13 (2026-11-04) an option's number on the page is its place, not its value: B6's values
    were 0, 1, 2. The render's sample solution gives the teacher's place in the same numbering.
    """
    from agents.small_steps import _solver_view
    from agents.small_steps_format import Answer
    data = {"questionrender": "<p>[[input:ans1]]</p>", "questioninputs": {"ans1": {
        "samplesolution": {"": "2"}, "configuration": {"options": {"": "(Clear my choice)", "1": "0", "2": "1"}}}}}
    radio = [Answer("ans1", "radio", "ta1", "how many roots")]
    view, options, teacher = _solver_view(data, radio)
    assert options == {"ans1": {"1": "0", "2": "1"}} and teacher == {"ans1": "2"}
    assert "answer with the number of the option you pick: 1 = 0; 2 = 1" in view
    no_sample = {"questionrender": "<p>[[input:ans1]]</p>", "questioninputs": {"ans1": {"configuration": {
        "options": {"1": "0", "2": "1"}}}}}
    assert _solver_view(no_sample, radio)[1] == {}, "without the teacher's place the box is left out, as before"


# --- The maxima_eval tool (agents/maxima_eval.py, 2026-11-05) ------------------------------------------

EVAL_SETTINGS = {**SETTINGS, "tools": ["maxima_eval"]}


class _EvalStack(FakeStack):
    """The engine of the tests above, answering the EVAL questions too: each shows `VALUE` and is kept."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.evals = []

    def render(self, xml):
        if "<name><text>maxima eval</text></name>" not in xml:
            return super().render(xml)
        self.evals.append(re.search(r"<questionvariables><text><!\[CDATA\[(.*?)\]\]>", xml, re.S).group(1))
        return {"questionrender": "<p>EVALVALUE[VALUE]EVALVALUE</p>"}, None


def test_with_maxima_eval_the_maxima_author_s_eval_lines_are_run_then_its_reply_read():
    from agents.small_steps import EVAL_OFFER
    steps = Steps(maxima__core=["EVAL: factor(x^2-1)", CORE])
    stack = _EvalStack()
    result, _ = _build(steps, stack, settings=EVAL_SETTINGS)

    assert result.succeeded and result.round_failures == []
    cores = steps.asked("maxima", "core")
    assert len(cores) == 2, "an EVAL round is neither a format retry nor a build round"
    assert cores[0]["user_message"].endswith(EVAL_OFFER)
    again = cores[1]["user_message"]
    assert "EVAL RESULTS (the local STACK engine" in again and "EVAL: factor(x^2-1)\n" in again
    assert "every variant (nothing random): VALUE" in again and "DIDN'T READ" not in again
    assert stack.evals == ["stackeval_value: (factor(x^2-1));"], "the core step's EVAL runs on nothing before it"
    assert all(EVAL_OFFER not in call["user_message"] for call in steps.asked("writer")), "the Maxima author's alone"


def test_a_later_maxima_step_s_eval_runs_after_the_question_variables_so_far():
    steps = Steps(maxima__grading=["EVAL: ta1", GRADING])
    stack = _EvalStack()
    result, _ = _build(steps, stack, settings=EVAL_SETTINGS)

    assert result.succeeded
    assert len(stack.evals) == 3, "the core's variables are random: three variants"
    assert stack.evals[0].startswith("a: rand_with_prohib(-5, 5, [0]);") and stack.evals[0].endswith("stackeval_value: (ta1);")


def test_eval_rounds_stop_at_max_eval_rounds_and_the_reply_is_then_read_without_them():
    from agents.small_steps import MAX_EVAL_ROUNDS
    steps = Steps(maxima__core=[*(f"EVAL: {n}+1" for n in range(MAX_EVAL_ROUNDS + 1)), CORE])
    stack = _EvalStack()
    result, _ = _build(steps, stack, settings=EVAL_SETTINGS)

    assert result.succeeded
    assert len(stack.evals) == MAX_EVAL_ROUNDS
    last = steps.asked("maxima", "core")[MAX_EVAL_ROUNDS + 1]["user_message"]
    assert "YOUR LAST REPLY DIDN'T READ: There is no QUESTIONVARIABLES section" in last, \
        "past the cap the EVAL lines are taken out and what is left is read as the format"


def test_without_maxima_eval_an_eval_line_is_just_a_reply_that_doesn_t_read():
    from agents.small_steps import EVAL_OFFER
    steps = Steps(maxima__core=["EVAL: 1+1", CORE])
    stack = _EvalStack()
    result, _ = _build(steps, stack)

    assert result.succeeded and stack.evals == []
    assert all(EVAL_OFFER not in call["user_message"] and "EVAL RESULTS" not in call["user_message"]
               for call in steps.asked("maxima"))
    assert "YOUR LAST REPLY DIDN'T READ" in steps.asked("maxima", "core")[1]["user_message"]


def test_an_ask_and_an_eval_in_one_reply_are_answered_in_the_same_round():
    steps = Steps(maxima__core=["ASK: how do I draw a nonzero integer?\nEVAL: rand(3)", CORE],
                  docs_finder__find_ask=[f"PAGES:\n{REVEAL_SHEET}"], docs_reader__quote=[f"QUOTE:\n{REVEAL_LINE}"])
    stack = _EvalStack()
    result, _ = _build(steps, stack, settings={**SETTINGS, "tools": ["docs_reader", "maxima_eval"]})

    assert result.succeeded
    cores = steps.asked("maxima", "core")
    assert len(cores) == 2
    again = cores[1]["user_message"]
    assert "THE ANSWERS TO YOUR QUESTIONS" in again and "EVAL RESULTS" in again
    assert again.index("THE ANSWERS TO YOUR QUESTIONS") < again.index("EVAL RESULTS")
    assert again.count("Now reply in the format asked.") == 1, "said once, at the end of both"
    assert len(stack.evals) == 3


# --- Choosing the variants (the choose_seeds tool, agents/seed_choice.py, 2026-11-05) -------------
# The choice itself is pinned in tests/test_seed_choice.py; here, the wiring: when it runs, what the build
# does with what it gives back, and that the question stored keeps exactly the chosen seeds.

SEEDS = {**SETTINGS, "tools": ["choose_seeds"]}
CHOSEN = [2, 3, 5, 7, 11]


def _seeds_of(xml: str) -> list:
    return [int(seed) for seed in re.findall(r"<deployedseed>\s*(\d+)\s*</deployedseed>", xml or "")]


class _Chooser:
    """
    Plays choose_seeds: each call gives the next SeedChoice made from `plans`: "good"; "too few" (the draws'
    fault); "everywhere" (a test case failing on every draw: not the draws'); "grading" (the right answer
    marked wrong on too many draws).
    """

    def __init__(self, *plans):
        self.plans = list(plans)
        self.given = []

    def __call__(self, xml, client):
        from agents.seed_choice import SeedChoice, with_deployed_seeds
        self.given.append(xml)
        plan = self.plans.pop(0) if self.plans else "good"
        if plan == "clean":
            # Only repeats left out: no draw breaks the question, so nothing is hidden by leaving them out.
            return SeedChoice(xml=with_deployed_seeds(xml, CHOSEN), kept=list(CHOSEN), dropped={
                4: "same question note as seed 3", 12: "not needed: the first 10 good variants are kept",
                16: "not tried: 10 good variants came before it"})
        if plan == "good":
            return SeedChoice(xml=with_deployed_seeds(xml, CHOSEN), kept=list(CHOSEN), dropped={
                1: "the mistake m1_1 ends on node 0 of prt_ans1: it equals the answer under AlgEquiv",
                4: "same question note as seed 3", 12: "not needed: the first 10 good variants are kept",
                16: "not tried: 10 good variants came before it"})
        if plan == "everywhere":
            problems = ["Only 0 of the 40 variants tried can be shown to students.",
                        "Test case 2 (The mistake m1_1: forgot) fails on 40 of 40 variants: the mistake m1_1 "
                        "didn't run prt_ans1 (a box left empty or refused) (e.g. seed 1)."]
            return SeedChoice(xml=None, dropped={seed: "the mistake m1_1 didn't run prt_ans1" for seed in range(1, 41)},
                              problems=problems)
        if plan == "grading":
            line = ("Test case 1 (The model answers) fails on 26 of 40 variants: the right answer scored 0 on "
                    "prt_ans1: it ends on node 0, F branch (e.g. seed 1). On that many variants it isn't a bad draw.")
            return SeedChoice(xml=None, kept=list(range(2, 16)), dropped={1: "the right answer scored 0 on prt_ans1"},
                              problems=[line], grading_problems=[line])
        problems = ["Only 1 of the 40 variants tried can be shown to students.",
                    "Test case 2 (The mistake m1_1: forgot) fails on 39 of 40 variants: the mistake "
                    "m1_1 ends on node 0 of prt_ans1: it equals the answer under AlgEquiv (e.g. seed 1)."]
        return SeedChoice(xml=None, kept=[3], dropped={seed: "the mistake m1_1 ends on node 0 of prt_ans1"
                                                       for seed in range(1, 41) if seed != 3},
                          problems=problems, draw_problems=list(problems))


def test_with_choose_seeds_repeats_alone_are_left_out_at_once_and_unmarked(monkeypatch):
    chooser = _Chooser("clean")
    monkeypatch.setattr("agents.small_steps.choose_seeds", chooser)
    stack = FakeStack()
    result, _ = _build(Steps(), stack, settings=SEEDS)

    assert result.succeeded
    assert len(chooser.given) == 1 and "<qtest>" in chooser.given[0], \
        "once, on the finished question with its test cases; never on a core"
    assert _seeds_of(result.final_xml) == CHOSEN
    assert _seeds_of(stack.checked[-1]) == CHOSEN, "the check after it runs on the chosen seeds, not 1..10"
    assert "The variants students see: code tried 7 draws and deployed seeds 2, 3, 5, 7, 11" in result.deviations
    assert "seed 4: same question note" in result.deviations
    assert "not needed" not in result.deviations and "not tried" not in result.deviations
    assert "[[todo" not in result.final_xml, "repeats hide no fault: no todo"


def test_failing_draws_go_to_the_maxima_author_first_and_code_chooses_only_as_a_marked_last_resort(monkeypatch):
    """
    Michele, 2026-11-05: leaving the bad variants out "funziona, però significa che non scriviamo un buon
    codice, quindi deve essere proprio un'ultima spiaggia e probabilmente deve essere segnalata nella domanda".
    """
    from agents.seed_choice import DRAWS_TO_FIX, TODO_TAG
    chooser = _Chooser("good", "good")
    monkeypatch.setattr("agents.small_steps.choose_seeds", chooser)
    steps = Steps()
    result, _ = _build(steps, settings=SEEDS)

    assert result.succeeded and len(chooser.given) == 2
    fix = steps.asked("maxima", "core")[-1]["user_message"]
    assert DRAWS_TO_FIX in fix and "the mistake m1_1 ends on node 0" in fix, "first: the author fixes its draws"
    assert _seeds_of(result.final_xml) == CHOSEN, "then, the draws failing again: code's last resort"
    assert f'[[todo tags="{TODO_TAG}"]]Code deployed only seeds 2, 3, 5, 7, 11' in result.final_xml
    assert f'[[todo tags="{TODO_TAG}"]]' in result.final_fields, "in the fields stored too"
    assert "A last resort: the question says so in a todo for a person." in result.deviations


def test_failing_draws_on_the_last_round_are_left_out_and_marked_at_once(monkeypatch):
    from agents.seed_choice import TODO_TAG
    monkeypatch.setattr("agents.small_steps.choose_seeds", _Chooser("good"))
    result, _ = _build(Steps(), settings={**SEEDS, "check_rounds": 1})
    assert result.succeeded and _seeds_of(result.final_xml) == CHOSEN
    assert f'[[todo tags="{TODO_TAG}"]]' in result.final_xml


def test_with_too_few_good_variants_the_counts_go_to_the_maxima_author(monkeypatch):
    from agents.seed_choice import TODO_TAG
    from agents.small_steps import EXCLUDE_DRAWS
    chooser = _Chooser("too few", "good")
    monkeypatch.setattr("agents.small_steps.choose_seeds", chooser)
    steps = Steps()
    result, _ = _build(steps, settings=SEEDS)

    assert result.succeeded and len(chooser.given) == 2
    fix = steps.asked("maxima", "core")[-1]["user_message"]
    assert "fails on 39 of 40 variants" in fix and EXCLUDE_DRAWS in fix
    assert _seeds_of(result.final_xml) == CHOSEN, "told once already: the next round's choice is code's last resort"
    assert f'[[todo tags="{TODO_TAG}"]]' in result.final_xml
    assert "too few good variants" not in result.deviations


def test_too_few_good_variants_on_the_last_round_is_a_note_and_no_seed_is_deployed(monkeypatch):
    monkeypatch.setattr("agents.small_steps.choose_seeds", _Chooser("too few"))
    steps = Steps()
    result, _ = _build(steps, settings={**SEEDS, "check_rounds": 1})

    assert result.succeeded and _seeds_of(result.final_xml) == []
    assert "Code found too few good variants to deploy, so none are" in result.deviations
    assert "fails on 39 of 40 variants" in result.deviations
    assert "The variants students see" not in result.deviations


def test_the_same_too_few_every_round_is_told_once_and_the_check_decides(monkeypatch):
    # The review of 2026-11-05: the choice is the same every time, so told twice it stopped as stuck_error a
    # build the engine passed in round 1 (small_steps has no rung to climb). Three check rounds, as by default.
    from agents.small_steps import EXCLUDE_DRAWS
    monkeypatch.setattr("agents.small_steps.choose_seeds", _Chooser("too few", "too few", "too few"))
    steps = Steps()
    result, _ = _build(steps, settings=SEEDS)

    assert SEEDS["check_rounds"] == 3
    assert result.succeeded and result.stopped_reason == "passed"
    told = [call for call in steps.asked("maxima", "core") if "fails on 39 of 40 variants" in call["user_message"]]
    rewrites = [call for call in steps.asked("maxima", "core") if EXCLUDE_DRAWS in call["user_message"]]
    assert told and told == rewrites, "the counts go with the rewrite of the core"
    assert len({call["user_message"] for call in told}) == 1, "in one round only (its candidates read the same)"
    assert "Code found too few good variants to deploy, so none are" in result.deviations


def test_a_test_case_failing_on_every_draw_is_not_the_cores_to_fix(monkeypatch):
    # B69 (the review of 2026-11-05): a checkbox mistake failing on all 40 draws is the grading's or the test's;
    # the core was rewritten and told to exclude draws although no draw was at fault.
    from agents.small_steps import EXCLUDE_DRAWS
    monkeypatch.setattr("agents.small_steps.choose_seeds", _Chooser("everywhere", "everywhere", "everywhere"))
    steps = Steps()
    result, _ = _build(steps, settings=SEEDS)

    assert result.succeeded
    assert not [call for call in steps.asked("maxima", "core")
                if "fails on 40 of 40" in call["user_message"] or EXCLUDE_DRAWS in call["user_message"]]
    assert "fails on 40 of 40 variants" in result.deviations, "still told, in the review"


def test_the_right_answer_wrong_on_too_many_draws_goes_to_its_grading_and_never_passes(monkeypatch):
    # B5 (the review of 2026-11-05): the right answer scored 0 on 26 of 40 draws, and deploying the 14 lucky
    # ones hid it. It is a blocking problem for the grading, on the last round too, never the core's draws.
    from agents.small_steps import EXCLUDE_DRAWS
    monkeypatch.setattr("agents.small_steps.choose_seeds", _Chooser("grading", "grading", "grading"))
    steps = Steps()
    result, _ = _build(steps, settings=SEEDS)

    assert not result.succeeded
    assert _seeds_of(result.final_xml) == []
    assert any("fails on 26 of 40 variants" in call["user_message"] for call in steps.asked("maxima", "grading"))
    assert not [call for call in steps.asked("maxima", "core")
                if "fails on 26 of 40" in call["user_message"] or EXCLUDE_DRAWS in call["user_message"]]


def test_small_steps_runs_the_engine_check_every_build_shares_and_hands_on_its_warnings(monkeypatch):
    """2026-11-29 (Michele: "a set of things we apply to every pipeline"): Small steps had its own copy of the
    engine's part, without the STACK version stamp, the warnings or the variants left out."""
    from agents import authoring_loop
    real, calls = authoring_loop.check_with_engine, []

    def shared(xml, client, bank_root, **kwargs):
        calls.append(kwargs.get("missed_before"))
        engine = real(xml, client, bank_root, **kwargs)
        engine.warnings.append("a warning from the shared check")
        return engine
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", shared)
    result, _ = _build(Steps())
    assert result.succeeded and calls and all(isinstance(m, set) for m in calls), "one memory for the whole build"
    assert "a warning from the shared check" in result.warnings


def test_without_choose_seeds_nothing_is_chosen_and_the_checked_variants_are_deployed(monkeypatch):
    """Since 2026-11-29, as in ours (issue #60): without the tool nothing chose the variants, nothing deployed
    them, and Moodle would hand out draws nobody checked; now the ones the check tested go out."""
    def never(*args, **kwargs):
        raise AssertionError("choose_seeds called with the tool off")
    monkeypatch.setattr("agents.small_steps.choose_seeds", never)
    deployed = []
    monkeypatch.setattr("agents.seed_choice.deploy_checked_seeds",
                        lambda xml, client: deployed.append(xml) or xml.replace("</question>", "<deployedseed>3</deployedseed></question>"))
    result, _ = _build(Steps())
    assert result.succeeded and len(deployed) == 1 and _seeds_of(result.final_xml) == [3]


# --- The named mistakes computed twice (the mistake_check tool, agents/mistake_check.py, 2026-11-05) -----

MISTAKES = {**SETTINGS, "tools": ["mistake_check"]}
RECOMPUTE = "The question, as a student sees it"


class _MistakeStack(FakeStack):
    """The engine's verdict on mistake_check's probe, one per variant compared, from `verdicts` ("true" after)."""

    def __init__(self, verdicts=(), **kwargs):
        super().__init__(**kwargs)
        self.verdicts = list(verdicts)
        self.probes = 0

    def render(self, xml):
        if "MCHECK" not in xml:
            return super().render(xml)
        self.probes += 1
        verdict = self.verdicts.pop(0) if self.verdicts else "true"
        return {"questionrender": f"<p>MCHECK[{verdict}]MCHECKa*x+bMCHECK</p>", "questionsamplesolutiontext": ""}, None


def _recomputes(steps) -> list:
    return [call for call in steps.asked("solver") if call["user_message"].startswith(RECOMPUTE)]


def test_with_mistake_check_a_disagreement_reaches_the_maxima_author_who_may_keep():
    steps = Steps(solver__solve=["", "", "", "m1_1 | 2*a*x", "m1_1 | 2*a*x"], maxima__core=[CORE, "KEEP"])
    stack = _MistakeStack(verdicts=["false", "false"])
    result, _ = _build(steps, stack, settings=MISTAKES)

    assert result.succeeded
    assert len(_recomputes(steps)) == 2, "one call per variant, on two of the solver's three"
    assert "forgot to bring the exponent down" in _recomputes(steps)[0]["user_message"]
    assert "ta1" not in _recomputes(steps)[0]["user_message"], "it sees what a student sees"
    asked = steps.asked("maxima", "core")[1]["user_message"]
    assert "A second computation" in asked and "`2*a*x`" in asked and "`a*x+b`" in asked and "KEEP" in asked
    assert "the Maxima author kept them" in result.deviations
    assert "a second model recomputed the named mistakes" in result.deviations
    solver_responses = [r for r in result.responses if r.agent_label == "solver"]
    assert len(solver_responses) == 5, "its calls are counted with the solver's, for the costs"


def test_with_mistake_check_a_fixed_core_is_checked_again_and_agreement_ends_it():
    fixed = CORE.replace("m1_1: a*x+b;", "m1_1: 2*a*x;")
    steps = Steps(solver__solve=["", "", "", "m1_1 | 2*a*x", "m1_1 | 2*a*x", "m1_1 | 2*a*x", "m1_1 | 2*a*x"],
                  maxima__core=[CORE, fixed])
    stack = _MistakeStack(verdicts=["false", "false", "true", "true"])
    result, _ = _build(steps, stack, settings=MISTAKES)

    assert result.succeeded and len(_recomputes(steps)) == 4 and len(steps.asked("maxima", "core")) == 2
    assert "m1_1: 2*a*x" in result.final_fields
    assert any("A second computation" in str(failure) for failure in result.round_failures)


def test_a_mistake_disagreement_in_the_core_s_last_round_is_a_note_not_a_fix():
    steps = Steps(solver__solve=["", "", "", "m1_1 | 2*a*x", "m1_1 | 2*a*x"])
    result, _ = _build(steps, _MistakeStack(verdicts=["false", "false"]), settings={**MISTAKES, "core_rounds": 1})
    assert result.succeeded and len(steps.asked("maxima", "core")) == 1
    assert "disagreed in the core's last round" in result.deviations and "`2*a*x`" in result.deviations


def test_without_mistake_check_nothing_is_recomputed():
    steps = Steps()
    stack = _MistakeStack()
    result, _ = _build(steps, stack)
    assert result.succeeded and not _recomputes(steps) and stack.probes == 0


def test_with_the_solver_switched_off_the_mistakes_are_not_recomputed_either():
    live_settings().set_enabled("solver", False)
    steps = Steps()
    result, _ = _build(steps, _MistakeStack(), settings=MISTAKES)
    assert result.succeeded and not steps.asked("solver")


# --- The nearest question (the nearest_question tool, agents/nearest_question.py, 2026-11-05) -----------

def _library():
    from agents.examples_catalog import Example

    def example(key, topic, title, text, variables):
        fields = (f"QUESTIONTEXT:\n<p>{text}</p>\n<p>[[input:ans1]] [[validation:ans1]]</p>\n\n"
                  f"QUESTIONVARIABLES:\n{variables}\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta\n")
        return Example(key, title, "STACK library collection", ["input:algebraic"], fields=fields, topic=topic,
                       licence="CC BY-SA 4.0")
    return {
        "quadratic": example("quadratic", "Calculus › Differentiation", "Differentiate a quadratic",
                             "Differentiate the quadratic a x^2 + b x.", "a: rand(5)+1;\nb: rand(5);\nta: 2*a*x+b;"),
        "sets": example("sets", "HELM › 35.1 Sets", "Union and intersection",
                        "Write the union and the intersection of the two sets A and B.", "A: {1,2,3};\nta: A;"),
        "stats": example("stats", "HELM › 36.1 Describing data", "Mean and median",
                         "Calculate the mean and the median of the data.", "d: [3,5,7,9];\nta: mean(d);"),
    }


NEAREST = {**SETTINGS, "tools": ["nearest_question"]}


def test_with_nearest_question_the_core_s_first_message_starts_from_the_nearest_library_question(monkeypatch):
    from agents.nearest_question import NEAREST_HEADER
    monkeypatch.setattr("agents.small_steps.load_catalog", _library)
    steps = Steps(writer__read=["FIX:\nvalues: Variant 2: the drawn values make the question trivial", "OK:"])
    result, _ = _build(steps, settings=NEAREST)

    assert result.succeeded
    header = NEAREST_HEADER.split("(")[0]
    cores = steps.asked("maxima", "core")
    assert header in cores[0]["user_message"] and "Differentiate the quadratic a x^2 + b x." in cores[0]["user_message"]
    assert "Union and intersection" not in cores[0]["user_message"]
    assert len(cores) > 1 and all(header not in call["user_message"] for call in cores[1:]), "the first message only"
    assert not steps.asked("docs_finder"), "the catalog is read for it alone: examples_reader stays off"
    assert "the library question nearest the plan to adapt: Differentiate a quadratic" in result.deviations


def test_with_nearest_question_and_nothing_close_the_core_message_is_as_before(monkeypatch):
    from agents.nearest_question import NEAREST_HEADER
    monkeypatch.setattr("agents.small_steps.load_catalog",
                        lambda: {key: value for key, value in _library().items() if key != "quadratic"})
    steps = Steps()
    result, _ = _build(steps, settings=NEAREST)
    assert result.succeeded and NEAREST_HEADER.split("(")[0] not in steps.asked("maxima", "core")[0]["user_message"]
    assert "nearest the plan" not in result.deviations


def test_without_nearest_question_the_catalog_isn_t_read(monkeypatch):
    def never():
        raise AssertionError("the catalog was read with no tool that needs it")
    monkeypatch.setattr("agents.small_steps.load_catalog", never)
    steps = Steps()
    result, _ = _build(steps)
    assert result.succeeded and "A SOLVED QUESTION CLOSE" not in steps.asked("maxima", "core")[0]["user_message"]


# --- Review fixes to the mistake_check and nearest_question hooks (2026-11-05) -----------------------------

def test_a_mistake_check_that_compared_nothing_is_not_reported_as_done():
    """The solver's model failing (here: replies that never read) leaves no 'recomputed' line in the review."""
    steps = Steps(solver__solve=["", "", "", "no idea", "no idea", "still no idea", "still no idea"])
    stack = _MistakeStack()
    result, _ = _build(steps, stack, settings=MISTAKES)
    assert result.succeeded and len(_recomputes(steps)) == 4, "asked, and asked once more, on each variant"
    assert stack.probes == 0 and "a second model recomputed the named mistakes" not in result.deviations


def test_the_last_round_s_mistake_note_shows_the_disagreement_without_the_model_s_instruction():
    steps = Steps(solver__solve=["", "", "", "m1_1 | 2*a*x", "m1_1 | 2*a*x"])
    result, _ = _build(steps, _MistakeStack(verdicts=["false", "false"]), settings={**MISTAKES, "core_rounds": 1})
    assert "disagreed in the core's last round" in result.deviations and "`2*a*x`" in result.deviations
    assert "KEEP" not in result.deviations, "'reply only KEEP' is for the Maxima author, not the person"


def test_with_the_sheet_the_nearest_question_isn_t_claimed_in_the_review(monkeypatch):
    """The sheet's first message doesn't carry the nearest question: the review must not say it was given."""
    from agents.nearest_question import NEAREST_HEADER
    monkeypatch.setattr("agents.small_steps.load_catalog", _library)
    steps = Steps()
    result, _ = _build(steps, SheetStack(), settings={**SHEET_SETTINGS, "tools": ["nearest_question"]})
    assert result.succeeded and NEAREST_HEADER.split("(")[0] not in steps.asked("maxima", "sheet")[0]["user_message"]
    assert "nearest the plan" not in result.deviations


def test_stop_after_core_ends_the_build_once_the_core_is_accepted():
    """The bench's Maxima measure (2026-11-05): models compared on the Maxima author's step alone."""
    steps = Steps()
    result, _ = _build(steps, settings={**SETTINGS, "stop_after_core": True})
    assert result.succeeded and result.stopped_reason == "core_passed"
    assert "QUESTIONVARIABLES:" in (result.final_fields or "")
    assert not steps.asked("maxima", "grading") and not steps.asked("writer", "feedback"), "nothing after the core"


# --- The variants designer (the block's `variants` setting, 2026-11-06; agents/variant_checks.py) --------------

VARIANTS = """ALWAYS:
a is not zero | otherwise fx is not a quadratic
VARIES:
the sign of a | positive or negative, half each"""
CORE_CHECKED = CORE + "\nCHECKS:\n1 | a # 0\n2 | signum(a)"
VARIANTS_ON = {**SETTINGS, "variants": True}


def _report(rows) -> str:
    """The engine's render of the variants check: each row the drawn values, then each line's value."""
    return '<p>VCREPORT["' + "#|#".join("#;#".join(row) for row in rows) + '"]VCREPORT</p>'


GOOD_DRAWS = [[f"[{a}]", "true", str(1 if a > 0 else -1)] for a in (3, -2) * 25]


class VariantStack(FakeStack):
    """The engine with the variants check: each render of it answers from `reports`, the last one again."""

    def __init__(self, reports=None, **kwargs):
        super().__init__(**kwargs)
        self.reports = list(reports or [GOOD_DRAWS])
        self.variant_renders = 0

    def render(self, xml):
        if "VCREPORT" in xml:
            self.variant_renders += 1
            rows = self.reports.pop(0) if len(self.reports) > 1 else self.reports[0]
            return {"questionrender": _report(rows), "questionsamplesolutiontext": ""}, None
        return super().render(xml)


def test_the_variants_designer_s_lines_are_numbered_and_the_core_s_checks_read():
    from agents.small_steps_format import parse_checks, parse_variants, variant_lines_block
    lines = parse_variants(VARIANTS)
    assert [(l.number, l.kind, l.text) for l in lines] == [(1, "always", "a is not zero"), (2, "varies", "the sign of a")]
    assert "1. a is not zero (otherwise fx is not a quadratic)" in variant_lines_block(lines)
    assert "2. the sign of a: positive or negative, half each" in variant_lines_block(lines)
    with pytest.raises(ReplyError, match="ALWAYS"):
        parse_variants("VARIES:\n(none)")
    assert parse_checks("1 | a # 0\n2 | `signum(a)`\n3 | b > 0", lines) == {1: "a # 0", 2: "signum(a)"}, \
        "a line the designer no longer has is left out"
    with pytest.raises(ReplyError, match="no line for 2"):
        parse_checks("1 | a # 0", lines)
    core = parse_core(CORE_CHECKED, ["algebraic"], variant_lines=lines)
    assert core.checks == {1: "a # 0", 2: "signum(a)"} and core.mistakes, "CHECKS is its own section"


def test_the_variants_check_reads_the_engine_s_report():
    from agents.small_steps_format import parse_variants
    from agents.variant_checks import check_code, read_report
    lines, variables = parse_variants(VARIANTS), "a: rand_with_prohib(-5, 5, [0]);\nfx: a*x^2;"
    code = check_code(variables, {1: "a # 0", 2: "signum(a)"}, lines)
    assert "vc_draw() := block([a, fx], a: rand_with_prohib(-5, 5, [0]), fx: a*x^2, [string([a])" in code
    assert "is(a # 0)" in code and "makelist" in code and "vc_report:" in code
    good = read_report(_report(GOOD_DRAWS), lines, {}, variables)
    assert good.ran and good.draws == 50 and not good.problems and good.counts[2] == {"1": 25, "-1": 25}
    bad = read_report(_report([["[0]", "false", "0"]] + [["[3]", "true", "1"]] * 49), lines, {}, variables)
    assert bad.problems[0].startswith("Line 1 of THE VARIANTS (a is not zero) fails on 1 of 50 draws, e.g. [a] = [0]")
    assert "never varies" not in " ".join(bad.problems), "1 and 0 are two values"
    same = read_report(_report([["[3]", "true", "1"]] * 50), lines, {}, variables)
    assert same.problems == ["Line 2 of THE VARIANTS (the sign of a) is 1 on all 50 draws: it never varies. "
                             "Draw the outcome first and build the data from it."]
    broken = read_report(_report([["vc_error"]] * 3 + GOOD_DRAWS[:47]), lines, {}, variables)
    assert broken.problems[0].startswith("On 3 of 50 draws the question variables can't be computed")
    assert not read_report(_report([["vc_error"]] * 50), lines, {}, variables).ran, "the wrapping failed, not the question"


def test_with_variants_on_the_designer_writes_first_and_its_lines_reach_the_maxima_author():
    steps = Steps(maxima__core=[CORE_CHECKED])
    stack = VariantStack()
    result, _ = _build(steps, stack, settings=VARIANTS_ON)
    assert result.succeeded and len(steps.asked("variants")) == 1
    asked = steps.asked("variants")[0]["user_message"]
    assert asked.startswith("Write the lines.") and "THE PLAN:" in asked
    core = steps.asked("maxima", "core")[0]["user_message"]
    assert "THE VARIANTS" in core and "1. a is not zero" in core and "CHECKS:" in core
    assert stack.variant_renders >= 1
    assert "variants designer's lines on 50 draws" in result.deviations


def test_with_variants_off_nothing_changes():
    steps = Steps()
    result, _ = _build(steps, VariantStack())
    assert result.succeeded and not steps.asked("variants") and "THE VARIANTS" not in steps.asked("maxima", "core")[0]["user_message"]


def test_a_core_without_its_checks_is_asked_again_free():
    steps = Steps(maxima__core=[CORE, CORE_CHECKED])
    result, _ = _build(steps, VariantStack(), settings=VARIANTS_ON)
    assert result.succeeded and len(steps.asked("maxima", "core")) == 2
    assert "CHECKS has no line for 1, 2" in steps.asked("maxima", "core")[1]["user_message"]


def test_a_line_that_fails_on_some_draws_goes_back_to_the_maxima_author_with_them():
    steps = Steps(maxima__core=[CORE_CHECKED, CORE_CHECKED])
    stack = VariantStack(reports=[[["[0, 4]", "false", "0"]] + GOOD_DRAWS[:49], GOOD_DRAWS])
    result, _ = _build(steps, stack, settings=VARIANTS_ON)
    assert result.succeeded and len(steps.asked("maxima", "core")) == 2
    fix = steps.asked("maxima", "core")[1]["user_message"]
    assert "Line 1 of THE VARIANTS (a is not zero) fails on 1 of 50 draws, e.g. [a, b] = [0, 4]" in fix
    assert any("of THE VARIANTS" in f.text for f in result.round_failures)


def test_the_reader_s_values_go_to_the_designer_who_keeps_its_lines_when_the_counts_answer():
    """Three variants read, two of a yes/no outcome always agree (B42, 2026-11-05): code's counts on 50 decide."""
    steps = Steps(maxima__core=[CORE_CHECKED], writer__read=["FIX:\nvalues: variants 1 and 3 both have a > 0", "OK:"],
                  variants__lines=[VARIANTS, "KEEP: two of three variants read agree by chance"])
    result, _ = _build(steps, VariantStack(), settings=VARIANTS_ON)
    assert result.succeeded and len(steps.asked("variants")) == 2
    again = steps.asked("variants")[1]["user_message"]
    assert again.startswith("Look at your lines again.") and "variants 1 and 3 both have a > 0" in again
    assert "CODE'S COUNTS ON 50 DRAWS:" in again and "1 on 25, -1 on 25" in again
    assert len(steps.asked("maxima", "core")) == 1, "kept: the Maxima author isn't asked to redraw"
    assert "designer kept its lines" in result.deviations


def test_a_keep_the_counts_don_t_back_goes_on_to_the_maxima_author():
    steps = Steps(writer__read=["FIX:\nvalues: variant 2 has a = 1, the coefficient shows", "OK:"],
                  variants__lines=["ALWAYS:\na is not zero | a quadratic\nVARIES:\n(none)", "KEEP: it is fine"],
                  maxima__core=[CORE + "\nCHECKS:\n1 | a # 0"] * 2)
    result, _ = _build(steps, VariantStack(reports=[[["[3]", "true"]] * 50]), settings=VARIANTS_ON)
    assert result.succeeded and len(steps.asked("maxima", "core")) == 2
    assert "variant 2 has a = 1" in steps.asked("maxima", "core")[1]["user_message"]
    assert "no count shows the outcomes vary" in result.deviations


def test_a_changed_line_reaches_the_maxima_author_with_what_the_reader_found():
    changed = "ALWAYS:\na is not zero | a quadratic\na is not 1 | the coefficient would not show\nVARIES:\n(none)"
    steps = Steps(maxima__core=[CORE_CHECKED, CORE + "\nCHECKS:\n1 | a # 0\n2 | a # 1"],
                  writer__read=["FIX:\nvalues: variant 2 has a = 1, the coefficient shows", "OK:"],
                  variants__lines=[VARIANTS, changed])
    stack = VariantStack(reports=[GOOD_DRAWS, [["[3]", "true", "true"]] * 50])
    result, _ = _build(steps, stack, settings=VARIANTS_ON)
    assert result.succeeded
    fix = steps.asked("maxima", "core")[1]["user_message"]
    assert "2. a is not 1" in fix and "variant 2 has a = 1" in fix


def test_every_block_says_its_steps_in_words_with_its_settings_filled_in():
    """The Pipeline page's words for each block (agents/pipelines.py's BLOCK_WORDS, 2026-11-09)."""
    for block, spec in {**pipelines.BUILD_BLOCKS, **pipelines.PLAN_BLOCKS}.items():
        defaults = {name: default for name, (_kind, default) in spec.items()}
        shown = pipelines.block_view(block, defaults)
        assert shown["title"] and shown["steps"], block
        assert not any("{" in step for step in shown["steps"]), block
    # A step tied to a flag shows only while the flag is on.
    defaults = {name: default for name, (_kind, default) in pipelines.BUILD_BLOCKS["small_steps"].items()}
    off = pipelines.block_view("small_steps", {**defaults, "variants": False})["steps"]
    on = pipelines.block_view("small_steps", {**defaults, "variants": True})["steps"]
    assert len(on) == len(off) + 1 and "variants designer" in on[0]
    assert "go to the AI author." in off[-1]


def test_a_pipeline_file_can_leave_out_an_assistant_s_own_arrow(tmp_path):
    path = tmp_path / "pipeline.json"
    path.write_text('{"title": "x", "agents": ["concierge", "planner", "retriever", "author"], "build": {"block": "author"}, '
                    '"arrows_without": [{"from": "concierge", "to": "planner"}]}', encoding="utf-8")
    pipeline = pipelines._read("x", str(path), ours=False)
    assert ("concierge", "planner") not in {arrow[:2] for arrow in pipelines.arrows(pipeline)}
    assert ("planner", "retriever") in {arrow[:2] for arrow in pipelines.arrows(pipeline)}
    path.write_text('{"title": "x", "agents": ["planner", "retriever", "author"], "build": {"block": "author"}, '
                    '"arrows_without": [{"from": "nobody", "to": "planner"}]}', encoding="utf-8")
    with pytest.raises(pipelines.PipelineProblem, match="arrow left out"):
        pipelines._read("x", str(path), ours=False)
