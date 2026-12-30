"""
A whole new-question sitting with no model (2026-10-07, web app phase 1
step 3): the REAL pipeline (agents/new_question.py, through
agents/planned_authoring.py: branch, plan, build, review, merge) driven by
replayed responses (agents/replay_backend.py) and a scripted STACK check.
Used by tests/test_new_question_pipeline.py and by the stand-in server
(webapp/server/standin.py), so the web app's API tests and its browser test
can go plan -> build -> review -> Add to bank / Keep / Discard / Ask for
changes without billing anything.

SCRIPTED, NOT RECORDED. Every response below was written by hand. None was
recorded from a real run: recording one bills a model, which needs
Michele's go-ahead. Each one follows its agent's real output format (the
Planner's plan sections, the Author's fields, the Retriever's
select_sheets call), so the pipeline parses, assembles and routes them
exactly as it would real ones; what it can't show is how a real model
would have answered. Every entry says so ("scripted": true, model
"scripted"), and the Planner's greeting says it in the chat.

THE QUESTION: factorise a monic quadratic x^2+(p+q)x+pq, p and q distinct
positive whole numbers. Its one input and one-node PRT are what the
stand-in STACK-API (webapp/server/standin.py's _StandinQuestion) can
render and grade, so the browser's preview of the draft works too.

THE PLAN IS SAVED AS A DRAFT (issue #6 part B, 2026-10-13): the Planner's
draft reply also calls save_plan_draft with the plan, as a real Planner is
told to, so the plan file is on the draft's branch from the first draft and
the plan editor can open it. Replay runs only decision tools
(agents/replay_backend.py), so ScriptedPlanner runs this one itself.

THE SCENARIOS (`scenario`):
- "main": the person describes the question, presses Build it ("start"),
  the build passes with ONE mark to confirm (test 4: the expanded form gets
  full marks, because the plan only asks for the right value), and the
  review waits for a button. Add to bank with that mark confirmed merges
  it; Keep as draft and Discard need no further response.
- "changes" (Ask for changes): at the review the person types a message,
  the Planner sends the draft back (REJECT, the mark judged a "bug", the
  plan revised to require a factorised answer), round 2 builds a draft
  that checks the form with NO marks to confirm, and Add to bank merges it.
- "given up": the description says "never mind", the Planner takes it as
  giving the question up, and the page asks what becomes of the draft.
  A description with "slow review" makes the Planner's review last some seconds, in any of them.
- "auto" (the stand-in server): "main", unless the person's description,
  their first message to the Planner, contains the word "change" or
  "changes", in which case "changes" ("never mind": "given up"). The first two share everything up to the
  first review, so the choice can wait until then.

A sitting that leaves the script (another message where the script
expects a button, say) runs out of responses: the run ends with
CassetteExhausted, which the web app shows as a crash. That is the honest
limit of a script.
"""

import re
from typing import Optional

from agents.new_question import new_question_pipeline
from agents.replay_backend import Cassette, ReplayBackend
from agents.stack_api_client import QtestObservation, StackApiCheckResult, qtest_descriptions

SCENARIOS = ("main", "changes", "given up")

# What the person says in each scenario (tests and the browser test send these).
DESCRIPTION = ("Students factorise a monic quadratic with two distinct positive whole-number roots, "
               "like x^2+5x+6. It's for the first week of the algebra unit.")
CHANGES_DESCRIPTION = DESCRIPTION + " I may ask for changes at the review."
CHANGES_REQUEST = "No: the expanded form must not get the mark. The whole point is to factorise."

# --- The Planner -----------------------------------------------------------------------------------

PLANNER_OPENING = (
    "Hello! I'm the stand-in Planner: my replies here are scripted, no model runs. "
    "Tell me what this question should do: what the student is given, what they have to "
    "produce, and where it sits in the course. The file name is only a first guess at the topic."
)

PLAN = """\
GOAL (non-negotiable): The student factorises a monic quadratic x^2+(p+q)x+pq into (x+p)(x+q), by finding two whole numbers with the right sum and product.
STRUCTURE (non-negotiable): A single part: one algebraic input for the factorised form.
RANDOMIZATION (negotiable): p from 1 to 5 and q from p+1 to p+4, so the two numbers are distinct positive whole numbers and every variant factorises over the integers. The quadratic is built from them, never randomised coefficient by coefficient; the worked solution is the same for every variant.
ANSWER TESTS (negotiable): ans1: an algebraic expression equal to (x+p)(x+q), in either order of the factors. The work is done by hand, so the factor command is not allowed in the input.
FEEDBACK (negotiable): The worked solution finds the two numbers whose sum is p+q and whose product is pq, then writes the quadratic as (x+p)(x+q). A wrong answer is told to multiply its brackets out and compare with the quadratic.
PRT/QTEST SUGGESTIONS: (none)
REFERENCE POINTERS (optional): (none)
ADDITIONAL LANGUAGES (optional): (none)"""

PLANNER_DRAFT_REPLY = (
    "Good, a first-week factorising question. I'd randomise the two numbers rather than the "
    "coefficients, so every variant factorises nicely, and keep them distinct: a perfect square "
    "is a different skill. Here is the plan:\n\n" + PLAN + "\n\nShall I build it, or would you change anything?"
)
PLANNER_DRAFT_THINKING = (
    "The teacher wants factorising of monic quadratics, first week. Randomise p and q, not the "
    "coefficients, so every variant factorises over the integers. Distinct values avoid a perfect "
    "square, which is its own skill. Positive values keep it introductory. Single part, one input."
)

REVIEW_OPENING = (
    "The draft passed STACK's checks. Have a look at the preview: the quadratic changes with "
    "each variant and the worked solution follows it.\n\n"
    "One mark to confirm. Test 4 enters the expanded form and expected 0 marks, but it got full "
    "marks: the plan only asks for an answer equal to (x+p)(x+q), and the expanded form is equal "
    "to it. If only the value matters, confirm the mark as intended and add the question to the "
    "bank. If the answer must be factorised, ask for changes and I'll have the form checked."
)
REVIEW_OPENING_THINKING = (
    "Build passed. One observation: test 4, the expanded form, expected F and got T. That follows "
    "from the plan, which grades the value only. The teacher has to decide whether the form matters."
)

REVISED_PLAN = PLAN.replace(
    "ANSWER TESTS (negotiable): ans1: an algebraic expression equal to (x+p)(x+q), in either order of "
    "the factors.",
    "ANSWER TESTS (non-negotiable): ans1: equal to (x+p)(x+q), in either order of the factors, AND "
    "factorised: an answer with the right value that is not factorised (the expanded form, say) "
    "scores 0, with feedback saying the value is right but it must be written as a product of brackets.",
).replace(
    "PRT/QTEST SUGGESTIONS: (none)",
    "PRT/QTEST SUGGESTIONS: The expanded form: right value, not factorised, 0 marks.",
).replace(
    "REFERENCE POINTERS (optional): (none)",
    "REFERENCE POINTERS (optional):\n- Authoring/Answer_Tests/Form.md",
)
FEEDBACK_TO_AUTHOR = (
    "The answer must be factorised: keep the value check, then check the form, so that the "
    "expanded form (or any unfactorised form) scores 0 with its own feedback. Both orders of "
    "the factors still score 1."
)
REJECT_REPLY = "Sent back: the Author will add a check that the answer is factorised, with its own feedback."
REJECT_THINKING = "The teacher says the form matters, so test 4's mark is a grading bug. Revise ANSWER TESTS and send it back."

REVIEW_OPENING_ROUND_2 = (
    "The new draft passed, with no marks to confirm: the answer now has to be factorised.\n\n"
    "The expanded form gets 0 with its own feedback (the value is right, but write it as a product of "
    "brackets), and both orders of the factors still get full marks. The worked solution follows each "
    "variant, and the feedback for a sign slip names the slip.\n\n"
    "SUGGESTED DECISION: APPROVE"
)

DESCRIPTION_MAIN = """\
GOAL: The student factorises a monic quadratic x^2+(p+q)x+pq into (x+p)(x+q), by finding two whole numbers with the right sum and product.
DESCRIPTION: One part. The student sees a quadratic such as x^2+6x+8 and types its factorised form in one algebraic input.
STRUCTURE: A single part, one input (ans1), one PRT (prt_ans1).
RANDOMIZATION: p from 1 to 5, q from p+1 to p+4: distinct positive whole numbers. The quadratic is built from them.
ANSWER TESTS: ans1 is marked on its value: any expression equal to (x+p)(x+q) gets full marks, the expanded form included. The factor command is forbidden in the input.
FEEDBACK: The worked solution finds the two numbers with sum p+q and product pq. A wrong answer is told to multiply its brackets out and compare.
IMPLEMENTATION NOTES: The form is deliberately not checked: at review, test 4 (the expanded form) scoring full marks was confirmed as intended, and its expectation now says so."""

DESCRIPTION_CHANGES = """\
GOAL: The student factorises a monic quadratic x^2+(p+q)x+pq into (x+p)(x+q), by finding two whole numbers with the right sum and product.
DESCRIPTION: One part. The student sees a quadratic such as x^2+6x+8 and types its factorised form in one algebraic input.
STRUCTURE: A single part, one input (ans1), one PRT (prt_ans1) with two nodes: the value, then the form.
RANDOMIZATION: p from 1 to 5, q from p+1 to p+4: distinct positive whole numbers. The quadratic is built from them.
ANSWER TESTS: ans1 must equal (x+p)(x+q), in either order, and be factorised. The right value in another form (the expanded form, say) scores 0. The factor command is forbidden in the input.
FEEDBACK: The worked solution finds the two numbers with sum p+q and product pq. A wrong value is told to multiply its brackets out and compare; the right value not factorised is told to write it as a product of brackets.
IMPLEMENTATION NOTES: The form check was asked for at the first review, where the expanded form was getting full marks. It calls STACK's FacForm test in the feedback variables, so the node itself stays AlgEquiv against a true/false flag."""

# --- The Retriever ----------------------------------------------------------------------------------

SHEETS_ROUND_1 = ["CAS/Random.md", "Authoring/Question_note.md"]
SHEETS_ROUND_2 = ["Authoring/Answer_Tests/Form.md", "CAS/Random.md"]

# --- The Author -------------------------------------------------------------------------------------

_SHARED_FIELDS = r"""QUESTIONTEXT:
<p>Factorise \({@poly@}\).</p>
<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>

QUESTIONVARIABLES:
p: 1+rand(5);
q: p+1+rand(4);
poly: x^2+(p+q)*x+p*q;
ta1: (x+p)*(x+q);

GENERALFEEDBACK:
<p>Look for two numbers whose sum is \({@p+q@}\) and whose product is \({@p*q@}\): they are \({@p@}\) and \({@q@}\). So \({@poly@} = {@ta1@}\).</p>

QUESTIONNOTE:
\({@poly@} = {@ta1@}\)

INPUT ans1:
TYPE: algebraic
TANS: ta1
FORBIDWORDS: factor
"""

AUTHOR_ROUND_1 = _SHARED_FIELDS + r"""
PRT prt_ans1:
NODE 0:
DESCRIPTION: Is it equal to the quadratic?
TANS: ta1
FALSEFEEDBACK: <p>Not quite: multiply your brackets out and compare with \({@poly@}\).</p>

QTEST 1:
DESCRIPTION: The correct factorisation
INPUT ans1: ta1
EXPECT prt_ans1: T

QTEST 2:
DESCRIPTION: The factors in the other order
INPUT ans1: (x+q)*(x+p)
EXPECT prt_ans1: T

QTEST 3:
DESCRIPTION: Trivial probe: zero must not score
INPUT ans1: 0
EXPECT prt_ans1: F

QTEST 4:
DESCRIPTION: The expanded form (right value, not factorised)
INPUT ans1: ev(expand(ta1), simp)
EXPECT prt_ans1: F
"""

AUTHOR_ROUND_2 = _SHARED_FIELDS + r"""
PRT prt_ans1:
FEEDBACKVARIABLES:
factorised: second(ATFacForm(ans1, ta1, x));
NODE 0:
DESCRIPTION: Is it equal to the quadratic?
TANS: ta1
TRUENEXT: 1
FALSESCORE: 0
FALSEFEEDBACK: <p>Not quite: multiply your brackets out and compare with \({@poly@}\).</p>
NODE 1:
DESCRIPTION: Is it factorised?
SANS: factorised
TANS: true
TRUESCORE: 1
FALSESCORE: 0
FALSEFEEDBACK: <p>Your answer is equal to \({@poly@}\), but it isn't factorised: write it as a product of two brackets.</p>

QTEST 1:
DESCRIPTION: The correct factorisation
INPUT ans1: ta1
EXPECT prt_ans1: NODE1-T

QTEST 2:
DESCRIPTION: The factors in the other order
INPUT ans1: (x+q)*(x+p)
EXPECT prt_ans1: NODE1-T

QTEST 3:
DESCRIPTION: Trivial probe: zero must not score
INPUT ans1: 0
EXPECT prt_ans1: NODE0-F

QTEST 4:
DESCRIPTION: The expanded form (right value, not factorised)
INPUT ans1: ev(expand(ta1), simp)
EXPECT prt_ans1: NODE1-F
"""

AUTHOR_THINKING = (
    "Build the quadratic from p and q so it always factorises. Display it through one variable, "
    "poly. Forbid factor in the input. One PRT, value check against ta1. Qtests: the answer, the "
    "other order, zero, and the expanded form."
)
AUTHOR_ROUND_2_THINKING = (
    "The form must be checked now. Keep node 0 for the value, then a node on a flag computed with "
    "ATFacForm in the feedback variables. The expanded form ends at node 1, false, score 0."
)


# --- The cassette -----------------------------------------------------------------------------------


def _entry(agent: str, text: str = "", tool_calls: tuple = (), thinking: str = "", seconds: Optional[int] = None,
           about: str = "") -> dict:
    """One scripted response, in a cassette entry's shape (agents/replay_backend.py)."""
    entry = {
        "agent_label": agent,
        "scripted": True,  # written by hand, not recorded from a model (module docstring)
        "request_fingerprint": "",
        "user_message_preview": about,
        "response": {
            "text": text, "model": "scripted", "input_tokens": 0, "output_tokens": 0,
            "tool_calls": [f"{name}({tool_input})" for name, tool_input in tool_calls],
            "tool_calls_detail": [{"name": name, "input": tool_input} for name, tool_input in tool_calls],
            "agent_label": agent,
        },
    }
    if thinking:
        entry["thinking"] = {"text": thinking, "seconds": seconds}
    return entry


def _retriever_runs() -> bool:
    """
    Whether the build asks the Retriever: only when the pipeline in use leaves its docs_reader tool off. With it
    on (ours, as the app has really run it since 2026-11-26), the desk takes the Retriever's place, its finder
    and readers stand-ins here (NothingFound), so the script has no Retriever step.
    """
    from agents import pipelines
    try:
        return "docs_reader" not in pipelines.chosen().tools
    except pipelines.PipelineProblem:
        return "docs_reader" not in pipelines.get(pipelines.DEFAULT).tools


def _shared_until_review(opening: bool = True) -> list:
    """The responses both scenarios share: planning, the first build, the first review's opening."""
    records = [
        *([_entry("planner", PLANNER_OPENING, about="the opening: a new question, nothing decided")] if opening else []),
        _entry("planner", PLANNER_DRAFT_REPLY, thinking=PLANNER_DRAFT_THINKING, seconds=5,
               tool_calls=(("save_plan_draft", {"plan": PLAN}),), about="the person's description"),
        # "start" (Build it) asks nothing of the Planner: code locks the plan it saved (2026-12-30).
        _entry("retriever", "", tool_calls=(("select_sheets", {"paths": SHEETS_ROUND_1}),),
               about="round 1: planning-mode sheet selection"),
        _entry("author", AUTHOR_ROUND_1, thinking=AUTHOR_THINKING, seconds=14, about="round 1: write the question"),
        _entry("planner", REVIEW_OPENING, thinking=REVIEW_OPENING_THINKING, seconds=3,
               about="round 1: the review's opening"),
    ]
    return records if _retriever_runs() else [r for r in records if r["agent_label"] != "retriever"]


def scripted_records(scenario: str, opening: bool = True) -> list:
    """
    Every scripted response of `scenario` ("main" or "changes"), in the order the pipeline asks for them.
    `opening=False`: no opening call of the Planner's own, as when the description is already on its way
    (agents/ui_bridge.py's first_message_on_its_way: every sitting the web app starts with one).
    """
    if scenario not in SCENARIOS:
        raise ValueError(f"scenario must be one of {SCENARIOS}, not {scenario!r}")
    records = _shared_until_review(opening)
    if scenario == "given up":
        records = [*([_entry("planner", PLANNER_OPENING)] if opening else []),
                   _entry("planner", "All right, I'll stop here.", tool_calls=(("abandon_session", {}),),
                          about="the person's description, taken as giving up")]
    elif scenario == "main":
        # Add to bank is a button (no Planner call); the description comes after it.
        records.append(_entry("planner", DESCRIPTION_MAIN, about="after Add to bank: the final description"))
    else:
        records += [
            _entry("planner", REJECT_REPLY, thinking=REJECT_THINKING, seconds=2, about="the person asks for changes",
                   tool_calls=(("submit_review_decision", {
                       "decision": "REJECT", "keep_draft": True, "plan_changed": True,
                       "revised_plan": REVISED_PLAN, "feedback_to_author": FEEDBACK_TO_AUTHOR,
                       "qtest_verdicts": [{"testcase": "4", "prt": "prt_ans1", "verdict": "bug"}],
                   }),)),
            _entry("retriever", "", tool_calls=(("select_sheets", {"paths": SHEETS_ROUND_2}),),
                   about="round 2: the revised plan, so a new selection"),
            _entry("author", AUTHOR_ROUND_2, thinking=AUTHOR_ROUND_2_THINKING, seconds=9,
                   about="round 2: revise the draft"),
            _entry("planner", REVIEW_OPENING_ROUND_2, about="round 2: the review's opening"),
            _entry("planner", DESCRIPTION_CHANGES, about="after Add to bank: the final description"),
        ]
    if not _retriever_runs():
        records = [record for record in records if record["agent_label"] != "retriever"]
    for index, record in enumerate(records):
        record["call_index"] = index
    return records


def scripted_cassette(scenario: str = "main", opening: bool = True) -> Cassette:
    """`scenario`'s responses as a cassette, ready to replay (held in memory: replay never writes it)."""
    return Cassette(f"<scripted sitting: {scenario}>", records=scripted_records(scenario, opening))


class _ChosenByDescription(Cassette):
    """
    The "auto" scenario: the main scenario's responses until the person's
    description arrives, then whichever scenario it asks for (see the
    module docstring). Both share their first responses, so swapping the
    rest in at that point changes nothing already replayed.
    """

    def __init__(self, opening: bool = True):
        super().__init__("<scripted sitting: auto>", records=scripted_records("main", opening))
        self.scenario = None
        self.opening = opening

    def choose(self, description: str) -> None:
        self.scenario = "given up" if re.search(r"\bnever mind\b", description, re.IGNORECASE) else "changes" if re.search(r"\bchanges?\b", description, re.IGNORECASE) else "main"
        self.records = scripted_records(self.scenario, self.opening)


class ScriptedPlanner(ReplayBackend):
    """
    The Planner's replay, which also runs its recorded save_plan_draft calls
    through the session's own executor (the commit and the plan_saved record:
    agents/planning_session.py). Replay itself runs only decision tools,
    whose executors touch nothing but the turn's outcome
    (agents/replay_backend.py's DECISION_SIGNAL_TOOLS); this one writes the
    plan file on the sitting's own draft, which the scripted sitting made
    itself, so it is run here, for the stand-in only.
    """

    def generate(self, *args, **kwargs):
        response = super().generate(*args, **kwargs)
        executor = kwargs.get("tool_executor")
        for call in response.tool_calls_detail or []:
            if call.get("name") == "save_plan_draft" and executor is not None:
                executor("save_plan_draft", call.get("input") or {})
        return response


class _PlannerChoosingScenario(ScriptedPlanner):
    """
    The Planner's replay for "auto": its first call carrying the person's words picks the scenario (the
    second call, after an opening of its own; the first, when the opening rode on the description).
    """

    def generate(self, *args, **kwargs):
        if self.cassette.scenario is None and (kwargs.get("conversation_history") or not self.cassette.opening):
            self.cassette.choose(kwargs.get("user_message", ""))
            self.slow_review = "slow review" in kwargs.get("user_message", "").lower()
        elif getattr(self, "slow_review", False):
            self.pace_seconds = 1.0   # time to take the question while its review runs (the browser test)
        return super().generate(*args, **kwargs)


def scripted_backends(scenario: str = "main", pace_seconds: float = 0.0) -> dict:
    """
    {"author", "retriever", "planner"}: replay backends sharing one scripted
    cassette (one cursor, so the global order is enforced), for
    agents/new_question.py's run_new_question. `pace_seconds` > 0 makes the
    replay watchable (agents/replay_backend.py's ReplayBackend). Made on the
    run's own thread, so it knows whether the Planner will open with a call
    of its own or wait for the description (first_message_on_its_way).
    """
    from agents.ui_bridge import first_message_on_its_way
    opening = not first_message_on_its_way()
    if scenario == "auto":
        cassette = _ChosenByDescription(opening)
        planner = _PlannerChoosingScenario(cassette, pace_seconds=pace_seconds)
    else:
        cassette = scripted_cassette(scenario, opening)
        planner = ScriptedPlanner(cassette, pace_seconds=pace_seconds)
    return {
        "author": ReplayBackend(cassette, pace_seconds=pace_seconds),
        "retriever": ReplayBackend(cassette, pace_seconds=pace_seconds),
        "planner": planner,
    }


# --- The STACK check ----------------------------------------------------------------------------------


def _tag(text: str, tag: str) -> str:
    match = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.DOTALL)
    return match.group(1) if match else ""


class ScriptedStackCheck:
    """
    Stands in for StackApiClient.check_question, the one STACK-API call the
    build makes (agents/authoring_loop.py). No engine runs: every draft the
    pipeline assembled passes, and what the real engine would report for
    THIS question is scripted from the draft itself: when the PRT checks
    only the value (no FacForm), the qtest entering the expanded form gets
    full marks, so a test expecting less is reported as ONE qtest
    observation, with the numbers taken from the draft's own XML; once the
    form is checked, nothing is. `checked`: every XML it was given.
    """

    def __init__(self):
        self.checked = []

    def check_question(self, xml: str) -> StackApiCheckResult:
        self.checked.append(xml)
        observations = [] if "ATFacForm" in xml else self._expanded_form_marks(xml)
        messages = ["All checks passed (scripted check: no STACK engine ran)."]
        if observations:
            messages = [f"All blocking checks passed. {len(observations)} qtest observation(s) recorded — "
                        f"mismatches on cases expecting less than full marks; they did not block this build "
                        f"and await resolution at review. (Scripted check: no STACK engine ran.)"]
        return StackApiCheckResult(passed=True, messages=messages, observations=observations)

    @staticmethod
    def _expanded_form_marks(xml: str) -> list:
        """The observation for the qtest entering the expanded form, when it expects less than full marks."""
        for block in re.findall(r"<qtest>.*?</qtest>", xml, re.DOTALL):
            if "expanded" not in _tag(block, "description").lower():
                continue
            expected = re.search(r"<expected>.*?</expected>", block, re.DOTALL)
            if expected is None or float(_tag(expected.group(0), "expectedscore") or 0) >= 1:
                return []
            test_input = re.search(r"<testinput>.*?</testinput>", block, re.DOTALL).group(0)
            recipe = re.sub(r"^CT:\{#(.*)#\}$", r"\1", _tag(test_input, "value"), flags=re.DOTALL)
            # The tree ends at the root node's true branch: the value is right.
            return [QtestObservation(
                testcase=_tag(block, "testcase"), prt_name=_tag(expected.group(0), "name"),
                # In check_question's own shape: name='what was entered'.
                entered=f"{_tag(test_input, 'name')}={recipe!r}",
                expected_score=_tag(expected.group(0), "expectedscore"),
                expected_penalty=_tag(expected.group(0), "expectedpenalty"),
                expected_note=_tag(expected.group(0), "expectedanswernote"),
                observed_score="1", observed_penalty="0", observed_note=_tag(xml, "trueanswernote"),
                description=qtest_descriptions(xml).get(_tag(block, "testcase").strip(), ""),
            )]
        return []


# --- The stand-in server's hook -------------------------------------------------------------------------


def standin_new_question_pipeline(bank_name: str, save_path: str, scenario: str = "auto",
                                  pace_seconds: float = 0.0, resume_branch: str = "", change: bool = False):
    """
    What a New question's sitting runs on the stand-in server: the real
    pipeline (agents/new_question.py) with the scripted responses and the
    scripted STACK check. A no-argument callable, as an AgentRun runs.
    `change`: Change with the AI on a question already in the bank (the same
    script plans and builds over it).
    """
    inner = new_question_pipeline(
        bank_name, save_path,
        backends_factory=lambda: scripted_backends(scenario, pace_seconds=pace_seconds),
        stack_api_factory=ScriptedStackCheck, resume_branch=resume_branch, change=change,
    )

    def pipeline():
        # The docs finder and readers are built by name deep in the pipeline (ours' desk, the Planner's similar
        # questions): here they find nothing, and no model is called (agents/backend_router.py's stand_in_backends).
        from agents.backend_router import stand_in_backends
        with stand_in_backends({"docs_finder": NothingFound(), "docs_reader": NothingFound()}):
            return inner()
    return pipeline


class NothingFound:
    """A docs finder that names nothing and a docs reader that finds nothing: the stand-in's desk, no model."""

    def generate(self, *args, **kwargs):
        from agents.backend import AgentResponse
        label = kwargs.get("agent_label", "")
        return AgentResponse(text="PAGES:" if label == "docs_finder" else "NOTHING", model="stand-in",
                             input_tokens=0, output_tokens=0, agent_label=label)


# --- A stand-in orchestrator (session 5, 2026-10-22) -------------------------------------------------


class ScriptedOrchestrator:
    """
    The orchestrator on the stand-in server: no model. Each turn it reads the
    batch with its real read_batch tool (agents/orchestrator.py) and answers
    with what the code says, in a fixed form that says it is scripted. Enough to
    see the batch's page with its chat; not a check of what a real model says.
    """

    def generate(self, system_prompt, user_message, tools=None, tool_executor=None, agent_label="orchestrator",
                 conversation_history=None, **kwargs):
        from agents.backend import AgentResponse
        from agents.progress_log import emit
        status = tool_executor("read_batch", {}) if tool_executor else ""
        lines = [line for line in status.splitlines() if line.startswith("Q")]
        text = ("I'm the stand-in orchestrator: my replies are scripted, no model runs. From the batch's own "
                "numbers:\n" + "\n".join(f"- {line}" for line in lines))
        emit(agent_label, "message", text, console=False)
        return AgentResponse(text=text, model="scripted", input_tokens=0, output_tokens=0, agent_label=agent_label)


def standin_orchestrator_pipeline(batch_id: str):
    """What a sitting with the orchestrator runs on the stand-in server (create_app's orchestrator_pipeline)."""
    from agents.orchestrator import orchestrator_pipeline
    return orchestrator_pipeline(batch_id, backend_factory=ScriptedOrchestrator)
