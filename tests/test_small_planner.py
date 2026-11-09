"""
Small steps' Planner (agents/small_planner.py) and its search (agents/plan_search.py): code leads the
conversation over the plan's form. No model: each agent replies from a queue, else as the planner bench's
scripted steps do; no plan library on disk: a few entries made here.
"""

from agents.backend import AgentResponse
from agents.pipelines import PipelineProblem, _read, get
from agents.plan_form import EXAMPLE, PERSON, from_rows
from agents.plan_library import PlanEntry
from agents.plan_search import PlanIndex, adopt, example_block, proposal_lines
from agents.small_planner import AGENTS, OFF_PLAN, SmallPlanner
from tools.planner_bench import ScriptedSmallSteps


class Agents:
    """Every small Planner agent: a queue of replies each, else the bench's scripted step. Every call kept."""

    def __init__(self, **queues):
        self.queues = {agent: list(replies) for agent, replies in queues.items()}
        self.calls = []
        self.scripted = ScriptedSmallSteps()

    def generate(self, **kwargs):
        label = kwargs["agent_label"]
        self.calls.append((label, kwargs["user_message"]))
        queue = self.queues.get(label)
        if queue:
            return AgentResponse(text=queue.pop(0), model="claude-haiku-4-5", input_tokens=0, output_tokens=0,
                                 agent_label=label)
        return self.scripted.generate(**kwargs)

    def count(self, agent: str) -> int:
        return sum(1 for label, _ in self.calls if label == agent)

    def last(self, agent: str) -> str:
        return [message for label, message in self.calls if label == agent][-1]


def _entry(key: str, title: str, rows: str, kind: str = "library") -> PlanEntry:
    return PlanEntry(id=f"{kind}:{key}", title=title, kind=kind, topic="Calculus", licence="CC BY-SA 4.0",
                     source=f"{key}.xml", rows=rows, words=True)


LIBRARY = {e.id: e for e in [
    _entry("Calculus/power", "Diff of one power",
           "GOAL | differentiate a power of x\nKEYWORDS | derivative power rule\nPARAMETER k | integer 2..6\n"
           "PART 1 ASK | the derivative\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\n"
           "PART 1 ANSWER | k*x^(k-1)\nPART 1 MISTAKE | x^(k-1) | 0 | the power comes down"),
    _entry("Algebra/quadratic", "Solve a quadratic",
           "GOAL | solve a quadratic equation\nKEYWORDS | quadratic roots\nPART 1 ASK | the roots\nPART 1 BOX | algebraic\n"
           "PART 1 ACCEPT | any equivalent form"),
]}


def _planner(**queues) -> tuple:
    agents = Agents(**queues)
    planner = SmallPlanner({agent: agents for agent in AGENTS}, index=PlanIndex(LIBRARY))
    return planner, agents


def test_the_first_reply_is_a_full_draft_with_similar_questions_and_one_question():
    planner, agents = _planner()
    turn = planner.start("A question on differentiating a power of x.")
    assert agents.count("plan_drafter") == 4, "what, values, parts, mistakes"
    assert "THE PLAN" in turn.text and "SIMILAR QUESTIONS" in turn.text and "Diff of one power" in turn.text
    assert planner.asked.key == "GOAL+STRUCTURE", "what it tests and its parts, confirmed together first"
    assert planner.form.get("MARKING") == "penalty 0" and planner.form.origin["MARKING"] == "code"
    assert "SIMILAR PLANS" in agents.last("plan_drafter"), "the nearest plans, as ideas for the drafter"
    assert not turn.ready


def test_yes_confirms_then_the_whole_plan_is_asked_for_and_a_second_yes_makes_it_ready():
    planner, _agents = _planner()
    planner.start("A question on differentiating a power of x.")
    turn = planner.reply("Yes.")
    assert planner.form.origin["GOAL"] == PERSON and planner.form.origin["PART 1 ASK"] == PERSON
    assert planner.searched_with_form, "once the plan is clear, the search runs again with the form"
    assert planner.asked.key == "APPROVAL" and "THE PLAN" in turn.text
    turn = planner.reply("Yes, build it.")
    assert turn.ready
    text = planner.plan_text()
    assert text.startswith("GOAL (non-negotiable): the derivative of a power of x")
    assert "ADDITIONAL LANGUAGES (optional)" in text.splitlines()[-1]


def test_the_teacher_s_rows_win_and_no_draft_changes_them_after():
    planner, agents = _planner(plan_router=["plan"], plan_listener=["PART 1 ACCEPT | factored form"])
    planner.start("A question on differentiating a power of x.")
    planner.reply("It must be factored.")
    assert planner.form.part(1).accept == "factored form" and planner.form.origin["PART 1 ACCEPT"] == PERSON
    planner._draft("parts")   # the scripted drafter writes `any equivalent form` again
    assert planner.form.part(1).accept == "factored form"


def test_a_changed_goal_redrafts_what_hangs_on_it():
    planner, agents = _planner(plan_router=["plan"], plan_listener=["GOAL | the derivative of a product"])
    planner.start("A question on differentiating a power of x.")
    drafts = agents.count("plan_drafter")
    planner.reply("No, it should be about the product rule.")
    assert planner.form.get("GOAL") == "the derivative of a product"
    assert agents.count("plan_drafter") == drafts + 3, "values, parts and mistakes drafted again"


def test_rows_off_the_menu_are_sent_back_then_kept_as_the_teacher_wrote_them_and_asked_about():
    planner, agents = _planner(plan_router=["plan"], plan_listener=["PART 1 ACCEPT | close enough"] * 3)
    planner.start("A question on differentiating a power of x.")
    planner.reply("Accept anything close enough.")
    assert agents.count("plan_listener") == 3 and "DIDN'T READ" in agents.last("plan_listener")
    assert planner.form.part(1).accept == "close enough"
    assert planner.asked.key == "PART 1 ACCEPT", "the problem is the next question"


def test_starting_from_a_similar_question_takes_its_ideas_and_says_where_from():
    planner, _agents = _planner(plan_router=["pick 1"])
    planner.start("A question on differentiating a power of x.")
    first = planner.proposals[0][0]
    planner.reply("Let's start from the first one.")
    assert planner.form.get("SOURCE").startswith(f"ideas from {first.title}") and first.licence in planner.form.get("SOURCE")
    assert any(who.startswith(EXAMPLE) for who in planner.form.origin.values())


def test_stop_ends_go_ahead_skips_the_questions_and_app_questions_are_turned_back():
    planner, _agents = _planner(plan_router=["stop"])
    planner.start("A question on differentiating a power of x.")
    assert planner.reply("Forget it.").abandoned
    planner, _agents = _planner(plan_router=["go"])
    planner.start("A question on differentiating a power of x.")
    assert planner.reply("Just build it, decide the rest yourself.").ready
    planner, agents = _planner(plan_router=["app"])
    planner.start("A question on differentiating a power of x.")
    turn = planner.reply("How do I change my API key?")
    assert not turn.ready and OFF_PLAN in agents.last("plan_voice")


def test_a_drafter_that_never_reads_leaves_the_fields_open_and_says_so():
    planner, agents = _planner(plan_drafter=["GOAL is a sentence, not a row"] * 3)
    planner.start("A question on differentiating a power of x.")
    assert agents.count("plan_drafter") == 3 + 3, "the first group tried three times, the other three once"
    assert not planner.form.get("GOAL") and any("didn't read 3 times" in note for note in planner.notes)
    assert planner.asked.question == "What should the question test?"


def test_the_voice_s_reply_falls_back_to_code_s_words():
    planner, _agents = _planner(plan_voice=["| a row |"] * 3)
    turn = planner.start("A question on differentiating a power of x.")
    assert turn.text.startswith("Here is a first full plan.")


def test_a_router_reply_that_doesn_t_read_is_asked_again():
    planner, agents = _planner(plan_router=["maybe?", "yes"])
    planner.start("A question on differentiating a power of x.")
    planner.reply("ok")
    assert agents.count("plan_router") == 2 and planner.form.origin["GOAL"] == PERSON


def test_a_change_after_the_plan_was_ready_asks_again():
    planner, _agents = _planner(plan_router=["yes", "yes", "plan"], plan_listener=["PARAMETER n | integer 2..5"])
    planner.start("A question on differentiating a power of x.")
    planner.reply("Yes.")
    assert planner.reply("Yes, build it.").ready
    assert not planner.reply("Draw n from 2 to 5 only.").ready


def test_the_search_finds_by_words_then_by_shape_and_never_proposes_an_excluded_entry():
    index = PlanIndex(LIBRARY)
    found = index.propose("derivative of a power")
    assert found[0][0].title == "Diff of one power"
    left = index.propose("derivative of a power", exclude=lambda e: e.title == "Diff of one power")
    assert all(entry.title != "Diff of one power" for entry, _score in left)
    form = from_rows("PART 1 ASK | the roots\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form")
    assert index.propose("roots", form)[0][0].title == "Solve a quadratic"
    assert PlanIndex({}).propose("anything") == []


def test_proposals_and_examples_show_ideas_never_a_source_line():
    found = PlanIndex(LIBRARY).propose("derivative of a power")
    assert proposal_lines(found).startswith("1. Diff of one power — Calculus (STACK's library, CC BY-SA 4.0)")
    assert "SOURCE |" not in example_block(found) and "PART 1 MISTAKE | x^(k-1)" in example_block(found)


def test_adopt_keeps_the_teacher_s_fields_and_their_number_of_parts():
    form = from_rows("GOAL | mine\nPART 1 ASK | mine too", PERSON)
    new, changed = adopt(form, LIBRARY["library:Calculus/power"])
    assert new.get("GOAL") == "mine" and new.part(1).ask == "mine too"
    assert new.part(1).box == "algebraic" and new.parameter("k") is not None
    assert "SOURCE" in changed and new.get("SOURCE") == "ideas from Diff of one power (Calculus/power.xml, CC BY-SA 4.0)"
    assert not new.get("KEYWORDS"), "another question's search words are not this plan's"


def test_the_small_steps_pipeline_plans_with_the_small_planner_and_ours_with_the_planner(tmp_path):
    assert get("small_steps").plan_block == "small_planner"
    assert get("small_steps").plan_settings == {"format_retries": 2, "proposals": 3, "examples": 2}
    assert get("standard").plan_block == "planner"
    path = tmp_path / "pipeline.json"
    path.write_text('{"title": "x", "agents": ["planner", "retriever", "author"], "build": {"block": "author"}, '
                    '"plan": {"block": "small_planner"}}', encoding="utf-8")
    try:
        _read("x", str(path), ours=False)
        raise AssertionError("a plan block without its agents must be refused")
    except PipelineProblem as problem:
        assert "plan_router" in str(problem)
    path.write_text('{"title": "x", "agents": ["planner", "retriever", "author"], "build": {"block": "author"}, '
                    '"plan": {"block": "oracle"}}', encoding="utf-8")
    try:
        _read("x", str(path), ours=False)
        raise AssertionError("an unknown plan block must be refused")
    except PipelineProblem as problem:
        assert "plan.block" in str(problem)


def test_the_review_s_check_by_code_names_what_the_draft_changed_from_the_plan():
    from tests.test_plan_reader import QUESTION
    planner, _agents = _planner()
    planner.form = from_rows("PARAMETER a | integer 1..3\nPART 1 ASK | slope\nPART 1 BOX | algebraic\nPART 1 ACCEPT | factored form\n"
                             "PART 2 ASK | intercept\nPART 2 BOX | numerical\nPART 2 ACCEPT | rounded to 3 significant figures\n"
                             "PART 2 FOLLOWS | part 1\nPART 1 MISTAKE | a*x0 | 0.5 | h")
    assert planner.check_built(QUESTION) == ["part 1, what counts as right: factored planned, equivalent built"]
    assert "couldn't be read back" in planner.check_built("<quiz><question")[0]


def test_a_yes_never_waives_what_the_build_needs():
    planner, _agents = _planner(plan_drafter=["not a row"] * 3, plan_router=["yes"] * 6)
    planner.start("Something.")
    assert planner.asked.question == "What should the question test?"
    for _ in range(4):
        turn = planner.reply("Yes.")
    assert not turn.ready and "GOAL" not in planner.waived, "a plan with no goal is never ready"


def test_the_voice_writes_in_the_teacher_s_script():
    # The bench, 2026-11-05, B2: a question in Chinese to a teacher writing English.
    planner, agents = _planner(plan_voice=["关于它考查什么的问题还没说。", "Should it test the derivative of x^n?"])
    turn = planner.start("A question on differentiating a power of x.")
    assert turn.text.startswith("Should it test") and "teacher's language" in agents.last("plan_voice")


def test_a_yes_to_a_plan_that_can_t_be_built_says_so():
    # The bench, 2026-11-05, B2: "I'll go ahead and build the question now", with the goal missing.
    planner, agents = _planner(plan_drafter=["not a row"] * 3, plan_router=["yes"])
    planner.start("Something.")
    planner.reply("Yes, build it.")
    assert "can't be built yet" in agents.last("plan_voice")
    assert planner.form.origin.get("GOAL") != PERSON, "an empty goal is nobody's agreement"


def test_the_drafter_s_maxima_goes_back_with_what_is_wrong():
    # The bench, 2026-11-05: names never drawn (x0, PART1) reached the plan; now the drafter's retry names them.
    planner, agents = _planner(plan_drafter=[
        ScriptedSmallSteps.DRAFTS["what"], ScriptedSmallSteps.DRAFTS["values"],
        "PART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\nPART 1 ANSWER | n*x0^(n-1)\nPART 1 FOLLOWS | (none)",
        ScriptedSmallSteps.DRAFTS["parts"]])
    planner.start("A question on differentiating a power of x.")
    retry = [m for label, m in agents.calls if label == "plan_drafter"][3]
    assert "`x0`" in retry and "never draws" in retry
    assert planner.form.part(1).answer == "n*x^(n-1)"


def test_a_part_with_several_boxes_is_drafted_box_by_box_and_asked_about_by_its_boxes():
    from agents.small_planner import WAIVABLE, _parts_said, menus
    form = from_rows("GOAL | g\nPART 1 ASK | the point\nPART 1 BOX x | numerical\nPART 1 ACCEPT x | any equivalent form\n"
                     "PART 1 BOX y | numerical")
    planner, _agents = _planner()
    planner.form = form
    assert planner._open("parts"), "box y has no ACCEPT yet"
    assert _parts_said(form) == "1) the point (boxes x, y)"
    assert WAIVABLE.match("PART 1 MISTAKES y") and not WAIVABLE.match("PART 1 ACCEPT y")
    assert menus().startswith("SEVERAL BOXES IN ONE PART: name each, `PART 2 BOX x | algebraic`")


def test_a_question_the_build_can_do_without_answered_in_words_is_not_asked_again():
    # The bench, 2026-11-06: B81's cases asked three times, the listener writing no CASES row for the answer.
    planner, _agents = _planner(plan_router=["plan"], plan_listener=["(nothing to change)"])
    planner.transcript.append({"who": "teacher", "text": "A system with a parameter."})
    planner.form = from_rows("GOAL | g\nPARAMETER c | integer 0..1\nPART 1 ASK | classify\nPART 1 BOX | radio\n"
                             "PART 1 ACCEPT | the right option\nPART 1 MISTAKE | 1 | 0 | h\nMARKING | penalty 0\n"
                             "SOLUTION | shown")
    for key in ("GOAL", "PART 1 ASK"):
        planner.form.origin[key] = PERSON
    planner._next()
    assert planner.asked.key == "CASES"
    planner.reply("c already balances them: c = 0 has infinitely many solutions, c = 1 none, half the time each.")
    assert planner.asked.key != "CASES" and "CASES" in planner.waived
    assert planner.form.get("CASES").startswith("c already balances them") and planner.form.origin["CASES"] == PERSON
