"""
The steps on the pipeline's arrows (agents/pipeline_steps.py, issue #66): one list the build runs and the
Pipeline page draws. These tests hold the two halves together:

- the checks run from the list give exactly what the hand-written calls gave, in the same order (the
  old calls are copied below as they were on 2026-11-26, at 5dbc3f3);
- no step the build calls is missing from the list, and every listed step exists;
- every step and every moment of the person's lands on a box or an arrow of the pipeline it is drawn in.

What the guard can't catch: a check written inline, as an `if` inside the loop, with no function of its own.
A reviewer catches that; the list's rule is that a step is a function.
"""

import ast
import json
import os

import pytest

from agents import pipeline_steps, pipelines
from agents.answer_forms import earlier_answer_problems
from agents.answers_too_early import answers_too_early_problems
from agents.author_fields import FIELDS_FORMAT_EXAMPLE, parse_author_fields
from agents.author_scope_check import check_author_scope
from agents.authoring_loop import local_checks
from agents.call_arity import argument_count_problems
from agents.forbidden_names import forbidden_name_problems
from agents.form_only_marks import form_only_mark_problems
from agents.integration_constant import integration_constant_problems
from agents.matrix_feedback import repeated_matrix_feedback_problems
from agents.question_fields_bridge import apply_fields_to_xml
from agents.silent_marks import silent_mark_problems
from agents.unknown_functions import unknown_function_problems

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Engine:
    """Renders nothing and says so: the unknown-functions probe then says nothing, as with no engine."""

    def __init__(self):
        self.renders = 0

    def render(self, xml):
        self.renders += 1
        return None, "no engine here"


def _old_local_checks(candidate_fields, existing_fields, topic, existing_xml, question_title, client):
    """authoring_loop.local_checks as it was written by hand before the list (5dbc3f3)."""
    try:
        parsed_fields = parse_author_fields(candidate_fields)
    except ValueError as e:
        return None, [f"Fields could not be parsed: {e}"]
    problems = list(check_author_scope(parsed_fields))
    problems += forbidden_name_problems(candidate_fields)
    problems += argument_count_problems(candidate_fields)
    problems += integration_constant_problems(candidate_fields)
    problems += silent_mark_problems(candidate_fields, existing_fields, topic)
    problems += form_only_mark_problems(candidate_fields, existing_fields, topic)
    problems += repeated_matrix_feedback_problems(candidate_fields, existing_fields)
    problems += answers_too_early_problems(candidate_fields, existing_fields)
    problems += earlier_answer_problems(candidate_fields, existing_fields, topic)
    try:
        xml = apply_fields_to_xml(existing_xml, candidate_fields, question_title)
    except ValueError as e:
        xml = None
        problems.append(f"Fields could not be assembled: {e}")
    if xml is not None and not problems:
        problems += unknown_function_problems(candidate_fields, xml, client)
    return xml, problems


F = FIELDS_FORMAT_EXAMPLE
# Drafts that trip different checks, alone and together (fields, existing fields, topic).
DRAFTS = {
    "clean": (F, "", ""),
    "unparsable": ("QUESTIONTEXT:\n<p>hi</p>", "", ""),
    "forbidden name": (F.replace("b: rand(10)+1;", "key: rand(10)+1;\nb: key;"), "", ""),
    "arity": (F.replace("rand_with_prohib(-5, 5, [0])", "rand_with_prohib(-5, 5)"), "", ""),
    "no description": (F.replace("DESCRIPTION: Is the derivative right?\n", ""), "", ""),
    "answer too early": (F.replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b;\nc: ans1+1;"), "", ""),
    "silent marks": (F.replace(F[F.index("FALSEFEEDBACK:"):F.index("QTEST 1:")], "\n"), "", ""),
    "silent marks allowed": (F.replace(F[F.index("FALSEFEEDBACK:"):F.index("QTEST 1:")], "\n"), "",
                             "Silent marks: allowed"),
    "an edit": (F.replace(F[F.index("FALSEFEEDBACK:"):F.index("QTEST 1:")], "\n"), F, ""),
    "bad truenext": (F.replace("TRUESCORE: 1", "TRUESCORE: 1\nTRUENEXT: x"), "", ""),
    "several at once": (F.replace("rand_with_prohib(-5, 5, [0])", "rand_with_prohib(-5, 5)")
                         .replace("DESCRIPTION: Is the derivative right?\n", "")
                         .replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b;\nc: ans1+1;"), "", ""),
}


@pytest.mark.parametrize("name", list(DRAFTS))
def test_local_checks_from_the_list_say_what_the_hand_written_calls_said(name):
    fields, existing, topic = DRAFTS[name]
    old_engine, new_engine = _Engine(), _Engine()
    old = _old_local_checks(fields, existing, topic, "", "Q", old_engine)
    new = local_checks(fields, existing, topic, "", "Q", new_engine)
    assert new == old
    assert new_engine.renders == old_engine.renders  # the engine asked exactly when it was before


def test_the_drafts_really_trip_the_checks_they_are_named_for():
    """Else the test above would compare two empty lists and prove nothing."""
    said = {name: local_checks(*DRAFTS[name], "", "Q", _Engine())[1] for name in DRAFTS}
    assert said["clean"] == [] and said["silent marks allowed"] == []
    for name in DRAFTS:
        if name not in ("clean", "silent marks allowed"):
            assert said[name], name
    assert len(said["several at once"]) >= 3


@pytest.mark.parametrize("name", list(DRAFTS))
def test_small_steps_checks_from_the_list_say_what_its_hand_written_calls_said(name):
    """small_steps.py's two sequences: the final one (with the plan as topic) and the core's three."""
    fields, _existing, plan = DRAFTS[name]
    try:
        parsed = parse_author_fields(fields)
    except ValueError:
        return  # both sequences return before any check on fields that don't parse
    final_old = (list(check_author_scope(parsed)) + forbidden_name_problems(fields) + argument_count_problems(fields)
                 + integration_constant_problems(fields) + silent_mark_problems(fields, "", plan)
                 + form_only_mark_problems(fields, "", plan)
                 + repeated_matrix_feedback_problems(fields) + answers_too_early_problems(fields))
    draft = pipeline_steps.Draft(fields=fields, parsed=parsed, topic=plan)
    final_new = (pipeline_steps.run_checks(pipeline_steps.SMALL_STEPS_ALWAYS, draft)
                 + pipeline_steps.run_checks(pipeline_steps.SMALL_STEPS_FINAL, draft))
    assert final_new == final_old
    core_old = list(check_author_scope(parsed)) + forbidden_name_problems(fields) + argument_count_problems(fields)
    assert pipeline_steps.run_checks(pipeline_steps.SMALL_STEPS_ALWAYS, draft) == core_old


# --- The list and the code agree ------------------------------------------------------------------------------

# Where the build's steps are called: the build loop, the build around it, the engine's check, Small steps.
BUILD_MODULES = ("agents/authoring_loop.py", "agents/retrieved_authoring.py", "agents/stack_api_client.py",
                 "agents/qtest_observation.py", "agents/small_steps.py")
# Names that look like a step but aren't one, each with why.
NOT_STEPS = {
    "check_question": "the engine's check is listed as `engine_check`; this is its method, called through the client",
    "check_fields": "the group of mends and local checks in authoring_loop itself, not a step",
    "check_with_engine": "the group of the engine's steps in authoring_loop itself, not a step",
    "tidy_fields": "runs the code tools tidy_maxima and tidy_castext, listed one by one",
    "check_code": "Small steps' sheet: code the Maxima author wrote, checked inside its own step",
    "check_xml": "Small steps' sheet, inside its own step",
    "read_check": "Small steps' sheet: reads a line, checks nothing",
    "check_tokens": "a tool for a person (tools/check_tokens.py), not run by the build",
    "latex_hint_problems": "part of the step `syntax_hints`",
    "split_display_problems": "part of the step `display`: which of its problems send back, which warn",
    "check_phase": "Small steps' check phase, a stretch of its build, not one step",
}
_LOOKS_LIKE_A_STEP = ("_problems", "check_", "fix_", "tidy_", "observe_", "stamp_", "deploy_")


def _step_like_calls(path: str) -> set:
    """The names this module calls that look like a step: a check, a fix, a tidy, a stamp or a deploy."""
    tree = ast.parse(open(os.path.join(ROOT, path), encoding="utf-8").read())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            target = node.func
            name = target.id if isinstance(target, ast.Name) else target.attr if isinstance(target, ast.Attribute) else ""
            if name.startswith("_"):
                continue  # a module's own helper, inside one step
            if name.endswith("_problems") or name.startswith(_LOOKS_LIKE_A_STEP[1:]):
                names.add(name)
    return names


def test_every_step_the_build_calls_is_in_the_list():
    listed = {step.function for step in pipeline_steps.STEPS.values()}
    for path in BUILD_MODULES:
        missing = sorted(_step_like_calls(path) - listed - set(NOT_STEPS))
        assert not missing, (f"{path} calls {', '.join(missing)}, which look like steps of the build but aren't in "
                             "agents/pipeline_steps.py's STEPS: list them there (or say in this test why not)")


def test_every_listed_step_is_a_function_that_exists():
    import importlib
    for step in pipeline_steps.STEPS.values():
        module = importlib.import_module(step.module)
        assert callable(getattr(module, step.function, None)), f"{step.name}: {step.module}.{step.function}"
        assert step.kind in pipeline_steps.KINDS, step.name
        assert step.group in pipeline_steps.GROUPS, step.name
        assert step.what.strip() and step.title.strip(), step.name


def test_each_block_s_order_names_only_listed_steps_once():
    for block, order in pipeline_steps.ORDER.items():
        assert len(order) == len(set(order)), block
        assert set(order) <= set(pipeline_steps.STEPS), block
    for name in pipeline_steps.OUR_LOCAL_CHECKS + pipeline_steps.SMALL_STEPS_ALWAYS + pipeline_steps.SMALL_STEPS_FINAL:
        assert pipeline_steps.STEPS[name].run is not None, f"{name} is run from the list, so it needs a run"


# --- On the page ------------------------------------------------------------------------------------------

def _boxes_and_arrows(pipeline) -> tuple:
    return set(pipeline.agents), {f"{a}>{b}" for a, b, _ in pipelines.arrows(pipeline)}


@pytest.mark.parametrize("name", ["standard", "small_steps"])
def test_every_step_and_moment_lands_on_a_box_or_an_arrow_of_the_pipeline(name):
    pipeline = pipelines.load_ours()[name]
    boxes, arrows = _boxes_and_arrows(pipeline)
    view = pipeline_steps.view(pipeline)
    assert view["listed"]
    for place in view["places"]:
        assert place["at"] in (boxes | arrows), f"{name}: {place['at']}"
        assert place["steps"] or place["moments"]
    drawn = {step["name"] for place in view["places"] for group in place["groups"] for step in group["steps"]}
    assert drawn == set(pipeline_steps.ORDER[pipeline.block]), "a step of the block that lands nowhere is lost"
    assert {m["name"] for place in view["places"] for m in place["moments"]} == {
        m.name for m in pipeline_steps.MOMENTS if not m.plans or pipeline.plan_block in m.plans}


def test_a_moment_of_one_planner_shows_only_in_the_pipelines_that_plan_with_it():
    """The cards of similar questions are our Planner's; Small steps' Planner offers them its own way."""
    def moments(name):
        view = pipeline_steps.view(pipelines.load_ours()[name])
        return {m["name"] for place in view["places"] for m in place["moments"]}
    assert "similar_choice" in moments("standard")
    assert "similar_choice" not in moments("small_steps")


def test_a_block_whose_steps_aren_t_listed_says_so_instead_of_showing_none():
    pipeline = pipelines.load_ours()["ben_demo"]
    assert pipeline_steps.view(pipeline)["listed"] is False


def test_every_moment_names_a_real_state_of_the_conversation_page_and_its_buttons_are_real():
    states = json.load(open(os.path.join(ROOT, "webapp/web/src/next/conversation.json"), encoding="utf-8"))
    verbs = json.load(open(os.path.join(ROOT, "webapp/web/src/next/actions.json"), encoding="utf-8"))["verbs"]
    for moment in pipeline_steps.MOMENTS:
        assert moment.state in pipeline_steps.MOMENT_STATES, moment.name
        for state in moment.page_states:
            assert state in states, f"{moment.name}: no state {state!r} in next/conversation.json"
        view = pipeline_steps.moment_view(moment)
        for verb in view["buttons"]:
            assert verb in verbs, f"{moment.name}: no verb {verb!r} in next/actions.json"


def test_the_pipeline_view_carries_the_steps_for_the_page():
    pipeline = pipelines.load_ours()["standard"]
    view = pipelines.view(pipeline, "standard")
    assert view["steps"]["listed"] and view["steps"]["places"]


# --- Part A: a pipeline switches house rules off ----------------------------------------------------------

def _pipeline_file(tmp_path, steps_off, block="author"):
    ours = json.load(open(os.path.join(ROOT, "definitions/pipelines/standard/pipeline.json"), encoding="utf-8"))
    if block != "author":
        ours = json.load(open(os.path.join(ROOT, "definitions/pipelines/small_steps/pipeline.json"), encoding="utf-8"))
    ours["steps_off"] = steps_off
    path = tmp_path / "pipeline.json"
    path.write_text(json.dumps(ours), encoding="utf-8")
    return str(path)


def test_a_pipeline_may_switch_off_house_rules_only(tmp_path):
    pipeline = pipelines._read("mine", _pipeline_file(tmp_path, ["silent_marks", "unseen_marks"]), ours=False)
    assert pipeline.settings["steps_off"] == ["silent_marks", "unseen_marks"]
    for wrong in (["engine_check"], ["scope"], ["no_such_step"], "silent_marks"):
        with pytest.raises(pipelines.PipelineProblem, match="steps_off"):
            pipelines._read("mine", _pipeline_file(tmp_path, wrong), ours=False)
    # Small steps runs "routes no test reaches" too since 2026-11-29 (the checks every build runs), so it may
    # be switched off there as well; a step a block doesn't have still can't be.
    small = pipelines._read("mine", _pipeline_file(tmp_path, ["unseen_marks"], block="small_steps"), ours=False)
    assert small.settings["steps_off"] == ["unseen_marks"]


def test_ours_switch_nothing_off_and_the_page_marks_a_step_that_is():
    for name in ("standard", "small_steps"):
        assert pipelines.load_ours()[name].settings["steps_off"] == []
    pipeline = pipelines.load_ours()["standard"]
    pipeline.settings["steps_off"] = ["silent_marks"]
    try:
        steps = {s["name"]: s for place in pipeline_steps.view(pipeline)["places"] for g in place["groups"] for s in g["steps"]}
    finally:
        pipeline.settings["steps_off"] = []
    assert steps["silent_marks"]["switched_off"] and not steps["silent_marks"]["on"]
    assert steps["scope"]["on"] and not steps["scope"]["can_switch_off"]


def test_a_check_switched_off_is_skipped_and_the_rest_still_run():
    fields, existing, topic = DRAFTS["silent marks"]
    assert local_checks(fields, existing, topic, "", "Q", _Engine())[1]
    assert local_checks(fields, existing, topic, "", "Q", _Engine(), steps_off=("silent_marks",))[1] == []
    fields, existing, topic = DRAFTS["several at once"]
    assert local_checks(fields, existing, topic, "", "Q", _Engine(), steps_off=("silent_marks",))[1]


def test_the_planner_is_told_what_was_not_checked():
    from agents.retrieved_authoring import BuildResult, summarize_build_result
    said = summarize_build_result(BuildResult(succeeded=True, final_xml=None, steps_off=["silent_marks", "form_only"]))
    assert "NOT CHECKED" in said and "No silent marks" in said and "Full marks for the answer, not its form" in said
    assert "NOT CHECKED" not in summarize_build_result(BuildResult(succeeded=True, final_xml=None))


def test_only_the_ai_author_s_own_steps_reach_its_build():
    from agents.build_blocks import author_steps_off
    assert author_steps_off({"steps_off": ["silent_marks", "unseen_marks"]}) == ("silent_marks", "unseen_marks")
    assert author_steps_off({}) == ()


def test_every_build_block_runs_the_checks_every_build_runs():
    """Michele, 2026-11-29: "a set of things we apply to every pipeline". A block missing one of them fails here."""
    from agents.pipeline_steps import EVERY_BUILD, ORDER, STEPS
    for block, order in ORDER.items():
        missing = [name for name in EVERY_BUILD if name not in order]
        assert not missing, f"the {block} block doesn't run {missing}"
        assert all(block in STEPS[name].at for name in EVERY_BUILD), f"a step of EVERY_BUILD has no place in {block}"
    assert not any(STEPS[name].tool for name in EVERY_BUILD), "a tool is a pipeline's choice, not a check of every build"
