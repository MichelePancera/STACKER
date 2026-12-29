"""
The Small steps build (Michele, 2026-11-02; docs/small_steps_pipeline.md):
the AI author's work cut into small steps, each checked by code, to find how
small a model each step needs. Same contract as the AI author's block
(agents/retrieved_authoring.py's build_question): a locked plan in, a
BuildResult out, nothing written to git. The pipeline that uses it is
definitions/pipelines/small_steps/; ours is untouched.

THREE PHASES.
1. The core: the Maxima author writes the question variables, the model
   answers and the named mistakes; the text author writes the question text,
   showing only those variables and asking for any it lacks (NEED). Code
   checks the two together (agents/small_steps_format.py, then the build's
   own checks and STACK's engine on every variant, with a PRT that only asks
   "is it the model answer?"); the text author then reads the question as
   STACK shows it on a few variants. Round again until all agree, at most
   `core_rounds` times. Then the blind solver answers the first variant from
   what a student sees; a disagreement goes to the Maxima author, which keeps
   its model answer or fixes it. The core is then fixed.
2. The rest, at the same time where it can: the grading of each answer
   (Maxima: an answer test, or a flag), the feedback on each answer and the
   worked solution (text). Their NEEDs go to the Maxima author, which may only
   add. Code writes the inputs, the PRTs in one shape and the test cases.
3. The check, at most `check_rounds` times: the build's local checks, the
   observed qtests and STACK's check, as the AI author's build has them. A
   failure goes to the step that owns it when the code can tell from the
   engine's words; otherwise the diagnostician says whose it is.

An agent's reply that doesn't read as its format (or breaks the text
author's one rule: show variables, compute nothing) is sent back once,
without spending a round, as the AI author's format retry does.

Orchestration only lives here (standing principle #2): what each reply looks
like is agents/small_steps_format.py; the checks are the build's own.
"""

import contextvars
import threading
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Callable, Optional

from agents.agent_settings import live_settings
from agents.answer_probes import unreached_routes
from agents.author_fields import parse_author_fields
from agents.authoring_loop import RoundFailure
from agents.backend import ResponseCutOffError
from agents.castext_tidy import (language_problems, math_comparisons, names_that_can_be_negative,
                                 parenthesised_negatives, plain_markup, sign_problems, signs_inline, tidy_tags)
from agents.definitions import agent_prompt
from agents.forbidden_names import fix_forbidden_names
from agents.golden_steps import load_corpus, similar
from agents.pipelines import SMALL_STEPS_TYPES
from agents.pipeline_steps import SMALL_STEPS_ALWAYS, SMALL_STEPS_FINAL, Draft, run_checks
from agents.plan_answer_tests import answer_test_notes
from agents.progress_log import emit
from agents.qtest_observation import observe_qtests
from agents.question_fields_bridge import apply_fields_to_xml
from agents.retrieved_authoring import BuildResult
from agents.docs_reader import ReferenceDesk
from agents.examples_catalog import buildable, fields_as_steps, load_catalog
from agents.retriever import load_sheets, paste_reference
from agents.review_checks import _as_text
from agents.rules import with_rules
from agents.small_steps_sheet import check_code, check_xml, combinations, parse_sheet, read_check
from agents.small_steps_sheet import variables as sheet_variables
from agents.small_steps_format import (
    Core, Grading, Need, ReplyError, StudentAnswerUsed, castext_problems, defined_names, feedback_slots, fields,
    free_symbols, input_tag_problems,
    need_problems, parse_additions, parse_answers, parse_core, parse_diagnosis, parse_feedback,
    parse_grading, parse_reading, parse_solution, parse_text, parse_variants, prt_block, qtest_blocks, randomised_names,
    sections, variant_lines_block, with_meanings, CHOICE_TYPES, _ALLOWED_BLOCKS, model_value,
)
from agents.stack_api_client import _DEPLOYED_SEED, CHECK_SEEDS, StackApiClient, _xml_with_seeds
from agents.unknown_functions import unknown_function_problems
from agents.maxima_eval import parse_evals, run_evals, strip_evals
from agents.seed_choice import (choose_seeds, draws_to_fix, failing_draws, fields_with_todo, is_randomised,
                                todo_text, with_deployed_seeds, with_todo)
from agents.mistake_check import RECOMPUTE_VARIANTS, disagreement_lines, disagreement_message, recompute_mistakes
from agents.nearest_question import nearest, nearest_block
from agents import first_look, variant_checks
from agents import python_sandbox
from agents.variant_rows import (VariantsProblem, conditions_code, given_problem, parse_more, parse_written,
                                 read_conditions)

AGENTS = ("variant_mode", "variant_writer", "variants", "maxima", "writer", "solver", "diagnostician", "docs_finder", "docs_reader")
# What the question's authors write. With the reference desk (agents/docs_reader.py, 2026-11-04) the documentation
# is looked up once at the start for all of it (QUESTION_JOB), once a failed round for what went wrong, and for
# an author's ASK line (Michele: "la ricerca all'inizio e poi una per ciclo, più le ask"; a lookup per job and
# per step's failure made 28 finder calls a build).
STEP_JOBS = {
    "maxima core": "Write the question's Maxima: the question variables (the random draws and the values made "
                   "from them), each answer box's model answer, and the named mistakes.",
    "maxima grading": "Write how one answer box is graded in STACK: the answer test and its options, or a "
                      "true/false flag in Maxima from the student's answer, and the other correct forms.",
    "writer text": "Write the question text the student reads: HTML and CASText showing the question variables, "
                   "each answer box's tags where its part is asked, and any block the question needs.",
    "writer feedback": "Write the feedback a student reads after answering one box: HTML and CASText, for the "
                       "right answer, each named mistake and any other answer.",
    "writer solution": "Write the worked solution: HTML and CASText showing the steps on the question variables.",
}
QUESTION_JOB = "Build the whole question, in these steps:\n" + "\n".join(f"- {job}" for job in STEP_JOBS.values())
ASKING = ("maxima", "writer")
MAX_ASKS = 2
_ASK_LINE = re.compile(r"^\s*ASK:\s*(.+?)\s*$", re.M)
# The one line the authors are told, with the docs reader on (Michele approved it, 2026-11-04).
ASK_OFFER = ("STACK's documentation: if you need a part of it, reply only `ASK: <what you need to know>`, one line "
             "each; the answer comes back quoted from it.")
# The maxima_eval tool (agents/maxima_eval.py, 2026-11-05): the Maxima author may try its Maxima on the local
# engine before it replies (Michele: a link to Maxima "to see whether things run as expected"; 23% of its
# bench failures were errors found only when the whole question rendered). EVAL rounds are free like ASK
# rounds: neither a format retry nor a build round.
# DRAFT for Michele
EVAL_OFFER = ("To check Maxima before you reply, reply only `EVAL: <Maxima statements; the last one's value is "
              "shown>`, one line each; the local STACK engine runs it on a few variants.")
MAX_EVAL_ROUNDS = 2
# The Maxima steps that write the question variables themselves: their EVAL lines run on nothing before them.
_CORE_STEPS = ("maxima core", "maxima sheet")
_THEN = "\n\nNow reply in the format asked."   # what the ASK answers end with: said once when EVAL's follow
# The sheets each agent reads, fixed by its job: no model picks them (docs/small_steps_pipeline.md).
SHEETS = {
    "maxima": ("CAS/Random.md", "Authoring/Variables.md", "Authoring/Answer_Tests/Grading_recipes.md"),
    "writer": ("Authoring/CASText.md",),
}
NUMBERS_SHEET = "CAS/Genuine_numbers_and_zero.md"
# Sheets an agent always reads whole, the desk on or off: for the Maxima author, what STACK's Maxima changes
# from the standard one (rand not random, no kill, plot not plot2d, safe_op, sequences...).
ALWAYS_SHEETS = {"maxima": ("CAS/Maxima_background.md",)}
READ_VARIANTS = 3
# Variants the blind solver answers, each with different drawn values (B6, 2026-11-04: a key wrong on two
# cases of three passed with the first variant only). One render, one call and one grading each.
SOLVER_VARIANTS = 3
# Variants the named mistakes are checked on, each a render (per candidate): five catch a common
# collision; a rare one is still caught by the test cases at the grading.
COLLISION_VARIANTS = 5
# Solved examples a step reads (the golden_examples tool), and how much of an example's plan it shows:
# the approach shows in its first part, and a small model's context stays small.
EXAMPLES = 2
# Sent with every fix about the drawn values (bench, 2026-11-02: degenerate draws asked to be excluded
# three times running, never excluded, B14, B18, B41): the one way that always works in STACK's Maxima.
EXCLUDE_DRAWS = ("To exclude draws, draw from a list of the good ones: `good: sublist(makelist(k, k, -9, 9), "
                 "lambda([k], k # 0 and k # 3))`, then `a: rand(good)`; for several values together, list the good "
                 "tuples the same way, `sublist(listify(cartesian_product(setify(L1), setify(L2))), lambda([t], ...))`, "
                 "and draw one (cartesian_product takes sets, not lists).")
# With the sheet, code writes the draws: what to keep out is a condition (agents/small_steps_sheet.py).
SHEET_EXCLUDE = "Keep those draws out with a CONDITION in the sheet: code then draws only the ones that meet it."
# The variants designer (the block's `variants` setting, 2026-11-06; definitions/agents/variants/): what the
# Maxima author reads with its lines, and what the designer reads when the text author found something on the
# drawn values. DRAFT for Michele: both are read by a model.
VARIANTS_HEADER = "THE VARIANTS (the variants designer's lines; each holds on every draw):"
VARIANTS_ASK = ("Build the draws so that every line holds by construction: draw the case first and the data from it, "
                "or draw from a list of the good values. Then add a section `CHECKS:`, one line per numbered line, "
                "`number | Maxima on the question variables`: for an ALWAYS line a condition true on every draw, for a "
                f"VARIES line the outcome's value; code computes them on {variant_checks.CHECK_DRAWS} draws.")
VARIANTS_REVIEW = ("The text author read the question on a few variants and found this on the drawn values. Reply "
                   "with both sections again, changed where a line was missing or wrong (the Maxima author then "
                   "redraws), or only `KEEP: <why>` if it is chance among the few variants read.")
# The variant_lists tool (agents/variant_rows.py; Michele, 2026-12-02/03): the variants chooser picks how the
# variants are made, the variants writer makes them as a list (by hand or in Python), the Maxima author computes
# from them. DRAFT for Michele: every constant below is read by a model.
MODES = {
    "MAXIMA": "the Maxima author draws the values in Maxima: no randomisation, or very simple draws (a from 2 to 9)",
    "LIST": "the variants writer writes the variants by hand, as a list of values, and conditions every one meets",
    "PYTHON": "the variants writer writes Python (with SymPy) that makes the list, and conditions every one meets: "
              "for properties hard to find by hand, or many variants",
}
MODE_ASK = "Reply with two lines: `MODE: <one of {modes}>` and `WHY: <one sentence>`."
LIST_ASK = ("Write the variants BY HAND. Reply with exactly these sections:\n"
            "CONDITIONS:\n<one line per condition every variant meets: `Maxima on the names | what it means`; `(none)` if none>\n"
            "NAMES:\n<one line: the names a variant sets, `a | b | M`>\n"
            "VARIANTS:\n<one line per variant: its values in NAMES' order, each a Maxima value, `3 | -2 | matrix([1,2],[3,4])`>")
PYTHON_ASK = ("Write the variants IN PYTHON. Reply with exactly these sections:\n"
              "CONDITIONS:\n<one line per condition every variant meets: `Maxima on the names | what it means`; `(none)` if none>\n"
              "PYTHON:\n<code that sets `rows`, a list of dicts, one per variant, by name: `{\"a\": 3, \"M\": sympy.Matrix(...)}`; "
              "a value is an integer, a fraction (fractions.Fraction or sympy.Rational), True/False, a matrix or a list of "
              "these; imports: sympy, fractions, itertools, math, random, functools, collections; code that tries random "
              "values until it has enough is fine>")
MORE_ASK = ("Code computed your conditions on every variant and left these out:\n{dropped}\n{left} variants are left. "
            "If this question needs more, reply {how}; if those left are enough, reply only `KEEP`.")
MORE_HOW = {"list": "`VARIANTS:` with only the rows to add, one per line, in the same NAMES' order",
            "python": "`PYTHON:` with the code again"}
REREAD_ASK = ("The text author read the question on a few variants and found this on the values:\n{found}\n"
              "Reply with your sections again, the variants changed (the same NAMES), or only `KEEP: <why>`.")
ROWS_GIVEN = ("THE VARIANTS ARE GIVEN: code writes them into the question, one per row, and sets these names on every "
              "variant. QUESTIONVARIABLES draws nothing (no rand) and doesn't set these names again: compute everything "
              "else from them.")
# The review's notes: the rows code left out (the conditions; the engine check), the chooser's choice.
VARIANTS_NOTE = "The variants"
ROWS_NOTE = "The rows students get"
EXAMPLE_PLAN_SHOWN = 1500
# The choose_seeds tool's lines in the review: the note on the variants deployed (cut to SEEDS_NOTE_SHOWN, as a
# bad draw's reason can be long and 30 of them a page), and the record of who checked what.
SEEDS_NOTE = "The variants students see"
SEEDS_NOTE_SHOWN = 2000
SEEDS_CHECKED = "code chose the variants students see"
# What each step is asked to fix keeps the last few failures, not a history (2026-07-31: a
# stateless loop oscillates unless it carries a bounded record of what was tried).
TRIED_KEPT = 3
# What _call gives back for a reply that ran out of room (agents/backend.py's ResponseCutOffError).
_CUT_OFF = "(the reply ran out of room before it finished)"


class _Unsupported(Exception):
    """The plan needs what this pipeline can't build yet; the message says what."""


class _Unreachable(Exception):
    """STACK's engine didn't answer."""


class _StepFailed(Exception):
    """A step's reply didn't read twice running."""


class _AnswerNeeded(_StepFailed):
    """Variables the question text asked for that only the student's answer could give: the text author's to change."""


# The documentation a failure calls for, pasted with the fix (Michele, 2026-11-04: the agents must get the
# right parts of STACK's documentation): each agent's sheets are fixed by its job (SHEETS), and B6's text
# author, asked for boxes shown by the student's choice, never had STACK's page on the blocks that do it.
DOCS_FOR = (
    ("writer", re.compile(r"\[\[if|\[\[reveal|depends? on the student's answer|not on the page", re.I),
     ("Authoring/Question_blocks/Conditional_blocks.md", "Authoring/Question_blocks/Dynamic_blocks.md")),
)
# A NEED that names the student's answer or choice: no question variable can hold it.
_ANSWER_BOUND = re.compile(r"\bans\d+|\bstudent'?s? (?:choice|chose|choos|pick|select|answer)", re.I)


def _join(lines: list) -> str:
    return "\n".join(f"- {line}" for line in lines)


def _unsupported_in(text: str) -> None:
    """
    A Maxima reply that says, on any line, the plan needs what this pipeline can't build: the AI author's
    to build (B6, 2026-11-04: `ADD:` then `UNSUPPORTED: ...`, refused as prose three replies running).
    """
    said = re.search(r"^\s*UNSUPPORTED\s*:\s*(.*)", text or "", re.M | re.S)
    if said:
        raise _Unsupported(said.group(1).strip()[:300])


class SmallStepsBuild:
    """One build: the state the steps share, and the steps themselves."""

    def __init__(self, plan: str, *, question_title: str, existing_fields: str, instruction: Optional[str],
                 client, bank_root: Optional[str], settings: dict, backends: dict,
                 suggested_sheets: Optional[list] = None):
        self.plan = plan
        self.suggested_sheets = list(suggested_sheets or [])   # the sheets the Planner named, for the docs finder
        self.desk = None   # the reference desk, with the docs_reader tool on (agents/docs_reader.py)
        self.start_docs = None   # the lines the desk quoted for the whole question, at the start
        self.fix_docs = {}   # round -> the lines the desk quoted for what went wrong in it
        self._docs_lock = threading.Lock()   # the core's candidates fix at once
        self.question_title = question_title
        self.instruction = (instruction or "").strip()
        self.client = client
        self.bank_root = bank_root
        self.settings = settings
        self.backends = backends
        self.responses = []
        self.failures = []
        # The shared engine check's memory and its last warnings (agents/authoring_loop.py's check_with_engine,
        # every build's since 2026-11-29): the (tree, answer test) the model answers failed on, and what passed
        # but the Planner should look at.
        self.missed_tests = set()
        self.warnings = []
        self.tried = {}
        self.round = 0
        self.name_fixes = []
        self.notes = []          # for the review: what a step kept or decided that the person should know
        # Who checked what, for the review record: code and the engine, an AI, a person (STACK's own review
        # list, maths/moodle-qtype_stack issue 1925: never present passing tests or an agent's approval as a
        # person's; 2026-11-03 night).
        self.checked = {"code": [], "AI": []}
        self.previous = None
        if existing_fields.strip():
            try:
                self.previous = parse_author_fields(existing_fields)
            except ValueError:
                self.previous = None
        sheets = load_sheets()
        self.sheets = sheets
        self.references = [path for agent in SHEETS for path in SHEETS[agent] if path in sheets]
        self.tails = {agent: paste_reference([p for p in paths if p in sheets], sheets) for agent, paths in SHEETS.items()}
        tools = settings.get("tools", ())
        # One catalog for both tools that read it; the desk gets it only with examples_reader on.
        catalog = load_catalog() if "examples_reader" in tools or "nearest_question" in tools else {}
        # Only the examples this block could build: no JSXGraph or Parsons question in its index.
        catalog = buildable(catalog, settings["input_types"], _ALLOWED_BLOCKS)
        examples = catalog if "examples_reader" in tools else {}
        # The nearest question (the nearest_question tool, agents/nearest_question.py, 2026-11-05): found
        # once, from the plan's goal, and given to the Maxima author with the core's first message. Its
        # review note is written where the block goes into a message (_maxima_core), not here: the sheet's
        # first message (_sheet_step) doesn't carry it, the example being in the steps' form, not the
        # sheet's, and the review must not claim what wasn't done (review, 2026-11-05).
        self.nearest = nearest(plan, catalog, exclude_title=question_title) if "nearest_question" in tools else None
        if self.nearest is not None:
            example, score = self.nearest
            emit("pipeline", "nearest_question", f"the library question nearest the plan: {example.title} "
                                                 f"({example.topic or example.id}), score {score:.2f}")
        if self._docs_on() or examples:
            # The desk gives each step its documentation, quoted, and with the examples_reader tool the
            # pieces of solved examples it needs (Michele, 2026-11-04, the same in both pipelines). The
            # backends are built here only when the caller gave none.
            from agents.backend_router import build_backend
            finder, reader = (self.backends.get(a) or build_backend(agent_name=a) for a in ("docs_finder", "docs_reader"))
            # The examples come in the form this pipeline's Maxima author writes, variables as rows (Michele,
            # 2026-11-05: "fields nel nostro formato"); ours reads them as the library wrote them.
            self.desk = ReferenceDesk(plan, finder, reader, suggested=self.suggested_sheets, sheets=sheets,
                                      docs=self._docs_on(), examples=examples or None,
                                      examples_view=fields_as_steps, whole_examples="whole_examples" in tools)
        if self._docs_on():
            # The documentation comes quoted: no whole sheet besides.
            self.tails = {}
            self.references = []
        # STACK's Maxima is not the standard one (Michele, 2026-11-05: "assicurarsi che questo modello sia a
        # conoscenza delle differenze fra Maxima standard e Maxima STACK"): the sheet of only what STACK changes,
        # adds or forbids reaches the Maxima author whole, with the desk or without (about 800 tokens, in its
        # system tail, where the provider caches it).
        for agent, paths in ALWAYS_SHEETS.items():
            missing = [p for p in paths if p in sheets and f"===== {p} =====" not in (self.tails.get(agent) or "")]
            if missing:
                self.tails[agent] = ((self.tails.get(agent) or "") + "\n\n" + paste_reference(missing, sheets)).strip()
        self.test_notes, _ = answer_test_notes(plan, sheets)
        # Finished questions' steps, for examples (the golden_examples tool; empty when it is off or unbuilt).
        self.corpus = load_corpus() if "golden_examples" in settings.get("tools", ()) else []
        input_types = ", ".join(settings["input_types"])
        self.systems = {
            "maxima": with_rules(agent_prompt("maxima", input_types=input_types), bank_root, can_ask=False),
            "variants": with_rules(agent_prompt("variants"), bank_root, can_ask=False),
            "variant_mode": agent_prompt("variant_mode"),
            "variant_writer": with_rules(agent_prompt("variant_writer"), bank_root, can_ask=False),
            "writer": with_rules(agent_prompt("writer"), bank_root, can_ask=False),
            "solver": agent_prompt("solver"),
            "diagnostician": agent_prompt("diagnostician"),
        }
        # Going up a model when a step is stuck (2026-11-03, Michele: "modelli dinamici"): the ladder
        # from the block's settings, the rung each agent is on now, the backends built for each rung.
        self.ladder = list(settings.get("escalate") or [])
        self.rung = {agent: 0 for agent in self.backends}
        self.rung_backends = {}
        # The sheet (agents/small_steps_sheet.py), when the block's `sheet` setting is on: the core as one
        # reply, checked on every draw by the engine and written as Maxima by code.
        self.sheet = None
        # What the steps make.
        self.core: Optional[Core] = None
        self.checked_core: Optional[Core] = None   # the core a candidate check already accepted, collisions included
        self.text = ""
        self.added = ""
        self.code_defs = {}   # variables code defines when asked for (a sign shown right): name -> Maxima
        self.needs = []
        self.gradings = {}
        self.feedback = {}
        self.solution = ""
        self.qtest_cases = []
        # With the choose_seeds tool, what the last choice found when it deployed nothing: the part other draws can
        # fix, for the Maxima author's core; the right answer marked wrong on too many draws, for the grading;
        # and everything, for the review (agents/seed_choice.py's SeedChoice).
        self.seed_problems = []
        self.seed_grading = []
        self.seed_report = []
        # Choosing the variants is a last resort (Michele, 2026-11-05): the failing draws go to the Maxima author
        # once (draws_told); code chooses only when they fail again or on the check's last round (seed_last),
        # and then the question carries a todo for a person (seed_todo, its words).
        self.draws_told = False
        self.seed_last = False
        self.seed_todo = ""
        # The variants designer's numbered lines (parse_variants), with the block's `variants` setting on, and what
        # the engine found on many draws the last time the lines were checked (agents/variant_checks.py).
        self.variant_lines = None
        self.variant_check = None
        # The variant_lists tool (agents/variant_rows.py): whether the sandbox can run here (asked once; None: not
        # yet), how the variants are made (the chooser's MODES key; None: not chosen yet), the list when the writer
        # made one (given to every core: Core.rows), and whether the build already moved on from Maxima's draws.
        self.sandbox_ok = None
        self.mode = None
        self.rows = None
        self.switched = False

    # --- Calling an agent --------------------------------------------------------------------------

    def _backend(self, agent: str, rung: Optional[int] = None):
        """The agent's backend on a rung (its current one by default): its own at 0, else the ladder's model."""
        rung = self.rung.get(agent, 0) if rung is None else rung
        if not rung:
            return self.backends[agent]
        model = self.ladder[rung - 1]
        if (agent, model) not in self.rung_backends:
            from agents.backend_router import build_backend
            self.rung_backends[(agent, model)] = build_backend(agent_name=agent, model=model)
        return self.rung_backends[(agent, model)]

    def _up(self, agent: str, why: str, rung: Optional[int] = None) -> Optional[int]:
        """
        The rung above `rung` (the agent's current one by default), or None at the top; said where the
        person sees it. With `rung` given only that number is returned (one call's own climb, safe in
        parallel); without, the agent's rung moves for the round.
        """
        current = self.rung.get(agent, 0) if rung is None else rung
        if current >= len(self.ladder):
            return None
        emit("pipeline", "escalated", f"the {agent} goes up to {self.ladder[current]} ({why[:200]})")
        self.notes.append(f"The {agent} went up to {self.ladder[current]} once: {why[:160]}")
        if rung is None:
            self.rung[agent] = current + 1
        return current + 1

    def _call(self, agent: str, message: str, rung: Optional[int] = None) -> str:
        if self._docs_on() and agent in ASKING:
            message = f"{message}\n\n{ASK_OFFER}"
        if self._eval_on(agent):
            message = f"{message}\n\n{EVAL_OFFER}"
        try:
            response = self._backend(agent, rung).generate(
                system_prompt=self.systems[agent], user_message=message, agent_label=agent,
                system_prompt_tail=self.tails.get(agent) or None, strip_code_fence=False,
            )
        except ResponseCutOffError:
            # A reply that ran out of room (GLM-5.3 Flash, 2026-11-03, B73: 64,000 tokens of thinking) is a
            # reply that didn't read: asked again like one, not the end of the build.
            emit(agent, "cut_off", "its reply ran out of room before it finished")
            return _CUT_OFF
        self.responses.append(response)
        return response.text or ""

    def _ask(self, agent: str, message: str, parse: Callable[[str], object], step: str = ""):
        """
        One agent call read by `parse`; a reply that doesn't read is sent back, free, up to the
        block's `format_retries` times (2026-11-02: small models, whose retries cost little, and
        problems precise enough to mend in one go).
        """
        retries = self.settings.get("format_retries", 1)
        rung = self.rung.get(agent, 0)   # this call's own rung: a climb here is this ask's alone
        reply = self._call(agent, message, rung)
        attempt = asked = evaled = 0
        while True:
            questions = [q for q in _ASK_LINE.findall(reply)][:MAX_ASKS] if self._docs_on() and agent in ASKING else []
            evals = parse_evals(reply) if self._eval_on(agent) else []
            answers = []
            if questions and asked < MAX_ASKS:
                # A question to the documentation (Michele, 2026-11-04): answered, then the same message again,
                # the answers kept in it for any retry after.
                asked += 1
                answers.append(self._answers(questions))
            if evals and evaled < MAX_EVAL_ROUNDS:
                # Maxima to try (the maxima_eval tool), answered in the same round as any ASK in the reply.
                evaled += 1
                answers.append(self._eval_results(evals, step))
            if answers:
                # Both answered: "Now reply in the format asked." said once, at the end.
                answers = [a.removesuffix(_THEN) for a in answers[:-1]] + answers[-1:]
                message = f"{message}\n\n" + "\n\n".join(answers)
                reply = self._call(agent, message, rung)
                continue
            if questions:
                reply = _ASK_LINE.sub("", reply)
            if evals:
                reply = strip_evals(reply)
            try:
                if reply == _CUT_OFF:
                    raise ReplyError("Your reply ran out of room before it finished: think less and reply only "
                                     "what is asked, in the format asked.")
                return parse(reply)
            except ReplyError as problem:
                if attempt == retries:
                    # Stuck on this reply: one rung up, a fresh try there, before the step fails.
                    higher = self._up(agent, f"its reply didn't read {retries + 1} times: {problem}", rung)
                    if higher is not None:
                        rung, attempt = higher, 0
                        reply = self._call(agent, f"{message}\n\nA REPLY BEFORE YOURS DIDN'T READ: {problem}"
                                                  + self._docs_for(agent, str(problem), message, step), rung)
                        continue
                    times = "twice" if retries == 1 else f"{retries + 1} times"
                    raise _StepFailed(f"The {agent} reply didn't read {times} running: {problem}") from None
                attempt += 1
                emit(agent, "format_retry", f"its reply didn't read ({problem}); asked once more")
                reply = self._call(agent, f"{message}\n\nYOUR LAST REPLY DIDN'T READ: {problem}\n"
                                          f"Reply again, in the format asked. It was:\n{reply[:3000]}"
                                          + self._docs_for(agent, str(problem), message, step), rung)

    def _eval_on(self, agent: str) -> bool:
        """The pipeline turns the maxima_eval tool on (agents/code_tools.py): for the Maxima author only."""
        return agent == "maxima" and "maxima_eval" in self.settings.get("tools", ())

    def _eval_results(self, snippets: list, step: str) -> str:
        """
        The Maxima author's EVAL lines run on the engine after the question variables the build has now:
        none for the steps that write them (the core, the sheet), the core and the additions for the others.
        """
        before = "" if step in _CORE_STEPS or self.core is None else self._variables()
        emit("maxima", "eval", f"tries {len(snippets)} line{'s' if len(snippets) != 1 else ''} of Maxima on the engine...")
        self._checked("code", "the engine ran the Maxima the Maxima author tried while it wrote (EVAL)")
        return run_evals(self.client, snippets, before)

    def _docs_for(self, agent: str, problems: str, message: str = "", step: str = "") -> str:
        """
        The documentation the problems call for (DOCS_FOR): with the desk, the lines it quotes for the
        failure from every shelf, those sheets as hints; without the docs_reader tool, those sheets whole
        besides, less any the agent reads already or `message` holds.
        """
        wanted = [path for who, pattern, paths in DOCS_FOR if who == agent and pattern.search(problems or "")
                  for path in paths]
        quoted = ""
        if self.desk is not None and wanted and step in STEP_JOBS:
            found = self._round_docs(problems)
            quoted = f"\n\n{found}" if found and found not in message else ""
        if self._docs_on():
            return quoted
        held = (self.tails.get(agent) or "") + message
        paths = [path for path in dict.fromkeys(wanted) if path in self.sheets and f"===== {path} =====" not in held]
        return quoted + ("\n\nSTACK'S DOCUMENTATION FOR THIS:\n" + paste_reference(paths, self.sheets) if paths else "")

    def _to_fix(self, step: str, todo: list) -> str:
        """
        The TO FIX block, with the documentation its problems call for. With the desk, every fix gets the
        lines quoted for what went wrong, as ours' Retriever chooses again after every failed round.
        """
        problems = " ".join(todo)
        text = "TO FIX:\n" + _join(todo)
        if self.desk is not None and step in STEP_JOBS:
            found = self._round_docs(problems)
            text += f"\n\n{found}" if found else ""
        # Without the docs_reader tool, the sheets the problems call for, whole, besides (the examples'
        # shelf alone replaces no sheet).
        return text if self._docs_on() else text + self._docs_for(step.split()[0], problems)

    # --- The reference desk (agents/docs_reader.py; the docs_reader tool, 2026-11-04) ----------------------

    def _docs_on(self) -> bool:
        """The pipeline turns the docs_reader tool on (agents/code_tools.py)."""
        return "docs_reader" in self.settings.get("tools", ())

    def _prepare_docs(self) -> None:
        """The whole question's documentation, looked up once before the core starts."""
        with self._docs_lock:
            if self.start_docs is None:
                self.start_docs = self.desk.for_job(QUESTION_JOB)
                if self.start_docs:
                    self._checked("AI", "the docs reader quoted STACK's documentation for the question")

    def _job_docs(self, step: str) -> list:
        """The question's documentation, as a part of a step's message ([] without the desk or with none)."""
        if self.desk is None:
            return []
        self._prepare_docs()
        return [self.start_docs] if self.start_docs else []

    def _round_docs(self, problems: str) -> str:
        """
        The lines the desk quotes for what went wrong, once a round (Michele, 2026-11-04: one lookup per
        cycle): made with every problem the round knows when it is first asked (the core's two authors'
        together, core_phase), and read by every fix of that round after; the sheets code knows the
        problems call for (DOCS_FOR) are the finder's hints.
        """
        wanted = [path for _who, pattern, paths in DOCS_FOR if pattern.search(problems or "") for path in paths]
        with self._docs_lock:
            if self.round not in self.fix_docs:
                # The Maxima written so far, when there is any, helps code choose the examples: a question
                # that computes alike is the one to learn from (Michele, 2026-11-05).
                code = self._variables() if self.core is not None else ""
                self.fix_docs[self.round] = self.desk.for_failure(QUESTION_JOB, problems,
                                                                  hints=tuple(dict.fromkeys(wanted)), code=code)
            return self.fix_docs[self.round]

    def _answers(self, questions: list) -> str:
        """An author's ASK lines answered at the desk."""
        lines = ["THE ANSWERS TO YOUR QUESTIONS, quoted from STACK's documentation:"]
        lines += [f"ASK: {question}\n{self.desk.answer(question)}" for question in questions]
        return "\n\n".join(lines) + "\n\nNow reply in the format asked."

    def _tidy(self) -> dict:
        """The tidy_maxima code tool's arguments for a parser: on when the pipeline turns it on."""
        return {"tidy": "tidy_maxima" in self.settings.get("tools", ()), "fixes": []}

    def _keep_fixes(self, fixes: list, what: str = "the Maxima") -> None:
        """What code mended in a reply that read: said as it happens, and kept for the review."""
        for fix in fixes:
            emit("pipeline", "tidied", f"code tidied {what}: {fix}")
            note = f"Code tidied {what}: {fix}"
            if note not in self.name_fixes:
                self.name_fixes.append(note)

    def _text_tool(self) -> bool:
        return "tidy_castext" in self.settings.get("tools", ())

    def _sign_problems(self, text: str, where: str) -> list:
        """A sign written before a variable that can be negative (the tidy_castext tool), before STACK renders."""
        if not self._text_tool():
            return []
        return sign_problems(text, names_that_can_be_negative(self._variables()), where)

    def _signs_inline(self, text: str) -> tuple:
        """
        (text, needs): a simple `x - {@a@}` shown by a variable code defines (tidy_castext), asked for as a
        need that the additions fill by code, with no model call (GLM-5.3 Flash, 2026-11-03, B14).
        """
        if not self._text_tool():
            return text, []
        signed = names_that_can_be_negative(self._variables())
        text, made = signs_inline(text, signed, self._variables())
        text, _ = parenthesised_negatives(text, signed)
        self.code_defs.update(made)
        return text, [Need(name, f"{expression}, shown with its sign right") for name, expression in made.items()]

    def _code_additions(self) -> None:
        # Each one once in the review: "`x-a` shown by `show_x_minus_a`, which code defined".
        """The needed variables code knows how to define, added where they are still missing."""
        defined = defined_names(self._variables())
        lines = [f"{need.name}: {self.code_defs[need.name]};" for need in self.needs
                 if need.name in self.code_defs and need.name not in defined]
        if lines:
            self.added = "\n".join(p for p in (self.added, *dict.fromkeys(lines)) if p.strip())
            self._keep_fixes([f"`{self.code_defs[line.split(':', 1)[0]]}` shown by `{line.split(':', 1)[0]}`, "
                              "which code defined" for line in dict.fromkeys(lines)], "the text")

    def _fail(self, step: str, problems: list) -> None:
        """A step's failure: kept for the review (RoundFailure) and for the step's next try."""
        text = "\n".join(problems).strip()
        if not text:
            return
        self.failures.append(RoundFailure(self.round, f"[{step}] {text}"))
        tried = self.tried.setdefault(step, [])
        tried.append(problems[0][:300])
        del tried[:-TRIED_KEPT]

    def _tried(self, step: str) -> str:
        tried = self.tried.get(step, [])
        return f"\n\nALREADY TRIED, AND STILL FAILING (don't do it again):\n{_join(tried)}" if tried else ""

    def _plan_block(self) -> str:
        block = f"THE PLAN:\n{self.plan.strip()}"
        if self.instruction:
            block += f"\n\nTHE REVIEW ASKS FOR THIS ROUND:\n{self.instruction}"
        return block

    def _answers_block(self) -> str:
        core = self.core
        lines = [f"{a.name} ({a.type}): {a.meaning or 'the answer'}; model answer {a.tans}" for a in core.answers]
        lines += [f"{m.name}, a mistake on {m.input} (scores {m.score}): {m.meaning}" for m in core.mistakes]
        return "THE ANSWER BOXES AND THE MISTAKES:\n" + "\n".join(lines)

    def _variables(self) -> str:
        return self.core.variables.strip() + (f"\n{self.added.strip()}" if self.added.strip() else "")

    def _readable(self, variables: str) -> str:
        """The variables as the text author reads them: each with what the Maxima author said it is."""
        return with_meanings(variables, self.core.meanings)

    # --- Solved examples (the golden_examples tool; docs/small_steps_pipeline.md §7, step 1) -------------
    # A small model imitates far better than it follows rules: each step reads two solved examples of that
    # very step, from the finished questions whose plan is most like this one (agents/golden_steps.py),
    # never this question itself (the bench builds questions that are in the corpus).

    def _similar(self, wanted: Callable[[dict], bool], k: int = EXAMPLES) -> list:
        return similar(self.plan, [entry for entry in self.corpus if wanted(entry)], k=k, exclude=self.question_title)

    def _core_examples(self) -> str:
        entries = self._similar(lambda entry: bool(entry.get("core")))
        examples = [f"EXAMPLE {number}\nITS PLAN:\n{_cut(entry['plan'], EXAMPLE_PLAN_SHOWN)}\nITS CORE:\n{entry['core'].strip()}"
                    for number, entry in enumerate(entries, 1)]
        return ("SOLVED EXAMPLES: finished questions with a similar plan, and their core (the format and the approach; "
                "your plan decides the content):\n\n" + "\n\n".join(examples)) if examples else ""

    def _grading_examples(self, answer) -> str:
        examples = []
        for entry in self._similar(lambda entry: bool(entry.get("core") and entry.get("gradings")), k=4 * EXAMPLES):
            try:
                core = parse_core(entry["core"], list(SMALL_STEPS_TYPES))
            except ReplyError:
                continue
            for other in (core.answers if core else []):
                if other.type == answer.type and other.name in entry["gradings"]:
                    examples.append(f"{other.name} | {other.type} | {other.tans} | {other.meaning}\n"
                                    + entry["gradings"][other.name].strip())
                    break
            if len(examples) == EXAMPLES:
                break
        return ("SOLVED EXAMPLES: how similar finished questions graded an answer box of the same kind:\n\n"
                + "\n\n".join(examples)) if examples else ""

    def _text_examples(self) -> str:
        entries = self._similar(lambda entry: bool(entry.get("text")) and entry.get("set") == "simple")
        examples = [entry["text"].strip() for entry in entries]
        return ("SOLVED EXAMPLES: the question text of similar finished questions (the form; your plan and "
                "variables decide the content):\n\n" + "\n\n".join(examples)) if examples else ""

    # --- The steps ---------------------------------------------------------------------------------

    def _maxima_core(self, todo: list) -> Optional[Core]:
        """The core, new or fixed. None when the reply is KEEP (only after a solver's disagreement)."""
        parts = [self._plan_block()] + self._job_docs("maxima core")
        if self.variant_lines:
            parts.append(f"{VARIANTS_HEADER}\n{variant_lines_block(self.variant_lines)}\n{VARIANTS_ASK}")
        if self.rows is not None:
            parts.append(f"{ROWS_GIVEN}\n{self.rows.header()}")
        if self.core is None and not todo:
            # The nearest library question (nearest_question tool) next to the solved examples: a starting point.
            nearest_one = nearest_block(self.nearest[0]) if self.nearest is not None else ""
            parts += [block for block in (self._core_examples(), nearest_one) if block]
            if nearest_one:
                example, score = self.nearest
                note = (f"The Maxima author was given the library question nearest the plan to adapt: "
                        f"{example.title} ({example.topic or example.id}; score {score:.2f}).")
                if note not in self.notes:   # once, also when several core candidates are asked at once
                    self.notes.append(note)
        if self.core is None and self.previous is not None:
            parts.append("THE DRAFT SO FAR (keep what the review didn't ask to change):\n"
                         f"QUESTIONVARIABLES:\n{self.previous.question_variables.strip()}")
        if self.core is not None:
            parts.append("YOUR CORE SO FAR:\nQUESTIONVARIABLES:\n" + self.core.variables
                         + "\nANSWERS:\n" + "\n".join(f"{a.name} | {a.type} | {a.tans} | {a.meaning}" for a in self.core.answers)
                         + "\nMISTAKES:\n" + ("\n".join(f"{m.name} | {m.input} | {m.score} | {m.meaning}"
                                                         for m in self.core.mistakes) or "(none)")
                         + ("\nCHECKS:\n" + "\n".join(f"{n} | {c}" for n, c in sorted(self.core.checks.items()))
                            if self.core.checks else ""))
            parts.append(f"THE TEXT AUTHOR'S QUESTION TEXT (names it shows must stay):\n{self.text}")
        if todo:
            parts.append(self._to_fix("maxima core", todo))
        message = "Write the core." if self.core is None else "Fix the core."
        message = f"{message}\n\n" + "\n\n".join(parts) + self._tried("maxima core")
        emit("maxima", "core", "writing the question variables, the model answers and the mistakes...")

        def parse(text: str):
            if self.core is not None and re.match(r"^\s*KEEP\b", text or ""):
                return "KEEP"
            tidy = self._tidy()
            core = parse_core(text, self.settings["input_types"], **tidy, variant_lines=self.variant_lines)
            if core is None:
                raise _Unsupported(re.sub(r"^\s*UNSUPPORTED\s*:\s*", "", text.strip())[:300])
            if re.search(r"\bs_assert\s*\(", core.variables):
                # GLM-5.3 Flash, 2026-11-03 (B18): s_assert(condition, "message") to keep out degenerate
                # draws; STACK's s_assert compares two values and stops the question on a failing draw.
                raise ReplyError("s_assert stops the question with an error on the draws it fails; it doesn't "
                                 "choose them. " + EXCLUDE_DRAWS)
            core = self._given_rows(core)
            self._keep_fixes(tidy["fixes"])
            return core
        result = self._ask("maxima", message, parse, "maxima core")
        return None if result == "KEEP" else result

    def _maxima_add(self, needs: list, fix: str = "") -> None:
        """The variables the text asks for: the Maxima author adds, never changes (the core is fixed)."""
        # A grading's feedback variable is defined already, where the feedback reads it (B17, 2026-11-03).
        self._code_additions()
        graded = set().union(*(defined_names(g.feedback_variables) for g in self.gradings.values()))
        missing = [n for n in needs if n.name not in defined_names(self._variables()) | graded | set(self.code_defs)]
        if not missing and not fix:
            return
        lines = [f"{n.name} | {n.what}" for n in missing]
        message = (f"Add these variables.\n\n{self._plan_block()}\n\nTHE QUESTION VARIABLES (fixed):\n{self.core.variables}"
                   + (f"\n\nWHAT YOU ADDED SO FAR:\n{self.added}" if self.added else "")
                   + ("\n\nASKED FOR:\n" + "\n".join(lines) if lines else "")
                   + (f"\n\nTO FIX IN WHAT YOU ADDED (give it all again, fixed):\n{fix}" if fix else "")
                   + self._tried("maxima additions"))
        emit("maxima", "adding", f"adding {', '.join(n.name for n in missing) or 'a fix'}...")
        base = self.core.variables if fix else self._variables()
        answer_bound = []   # the asked-for names the last reply could only define from the student's answer

        def parse(text: str) -> str:
            answer_bound.clear()
            _unsupported_in(text)
            tidy = self._tidy()
            try:
                added = parse_additions(text, base, **tidy)
            except StudentAnswerUsed as used:
                answer_bound.extend([n.name for n in missing if n.name in used.names] or [n.name for n in missing])
                raise
            still = need_problems(missing, f"{base}\n{added}")
            if still:
                raise ReplyError("Still not defined: " + " ".join(still))
            if self.rows is not None:
                problem = given_problem(added, self.rows)
                if problem:
                    raise ReplyError(problem)
            self._keep_fixes(tidy["fixes"])
            return added
        try:
            added = self._ask("maxima", message, parse)
        except _StepFailed:
            if not answer_bound:
                raise
            # What the text asked for needs the student's answer (B6, 2026-11-04: three replies running read
            # ans1, and the round was lost on the Maxima author): the text is what has to change.
            self.needs = [n for n in self.needs if n.name not in answer_bound]
            names = ", ".join(f"`{name}`" for name in answer_bound)
            one = len(answer_bound) == 1
            raise _AnswerNeeded(f"The question text asks for {names}: {'it depends' if one else 'they depend'} on the "
                                "student's answer, and the question variables are drawn before any answer. Write the "
                                f"question text without {'it' if one else 'them'}.") from None
        self.added = added if fix else "\n".join(p for p in (self.added, added) if p.strip())
        self._code_additions()

    def _writer_text(self, todo: list) -> None:
        parts = [self._plan_block(), f"THE QUESTION VARIABLES (the Maxima author's):\n{self._readable(self.core.variables)}",
                 self._answers_block()] + self._job_docs("writer text")
        if not self.text and not todo:
            parts += [block for block in (self._text_examples(),) if block]
        if self.previous is not None and not self.text:
            parts.append(f"THE DRAFT SO FAR (keep what the review didn't ask to change):\n{self.previous.question_text.strip()}")
        if self.text:
            parts.append(f"YOUR QUESTION TEXT SO FAR:\n{self.text}")
        if todo:
            parts.append(self._to_fix("writer text", todo))
        message = ("Write the question text." if not self.text else "Fix the question text.") + "\n\n" + "\n\n".join(parts)
        message += self._tried("writer text")
        emit("writer", "text", "writing the question text...")
        defined = defined_names(self.core.variables)
        answers = self.core.answers

        def parse(reply: str):
            text, needs = parse_text(reply)
            text, needs, fixes = _settings_renamed(text, needs)
            if self._text_tool():
                text, more = tidy_tags(text, answers)
                fixes += more
                text, more = math_comparisons(text)
                fixes += more
                text, more = plain_markup(text)
                fixes += more
            text, shown = self._signs_inline(text)
            needs += shown
            answer_bound = [n.name for n in needs if _ANSWER_BOUND.search(n.what)]
            problems = [f"NEED {', '.join(answer_bound)}: it depends on the student's answer, and the question text is "
                        "made when the variant is drawn, before any answer."] if answer_bound else []
            problems += castext_problems(text, defined | {n.name for n in needs}, "the question text")
            problems += input_tag_problems(text, answers)
            problems += self._sign_problems(text, "the question text")
            if problems:
                raise ReplyError(" ".join(problems))
            self._keep_fixes(fixes, "the text")
            return text, needs
        self.text, needs = self._ask("writer", message, parse, "writer text")
        first_look.show(self.text, self.core.variables if self.core else "", self.client)
        self.needs += needs

    def _writer_read(self, xml: str) -> tuple:
        """The text author reads the question as STACK shows it on a few variants."""
        question = _on_seed_all(xml)
        # Variants that differ: two alike would be read as a fault of the draws, which the collision probe
        # judges on more of them (GLM-5.3 Flash, 2026-11-03, B14: "variants 1 and 3 are the same", 3 rounds).
        seeds = _DEPLOYED_SEED.findall(question)[:READ_VARIANTS + 4] or [None]
        shown, seen = [], set()
        for seed in seeds:
            data, error = self.client.render(_xml_with_seeds(question, [seed]) if seed else question)
            if error is not None:
                if "Could not reach" in error:
                    raise _Unreachable(error)
                continue
            text = _for_reader(_as_text(data.get("questionrender", "")))
            if text in seen:
                continue
            seen.add(text)
            shown.append(f"Variant {len(shown) + 1}:\n{text}")
            if len(shown) == READ_VARIANTS:
                break
        if not shown:
            return True, [], [], []
        message = "Read the question as STACK shows it.\n\n" + self._answers_block() + "\n\n" + "\n\n".join(shown)
        if self.sheet is not None:
            # Change 5 (2026-11-03): what each variant is meant to be, so a case the plan wants isn't read as a fault.
            message += ("\n\nTHE SHEET (what the question is meant to be; every draw meets its conditions):\n"
                        + self.sheet.text())
        emit("writer", "reading", f"reading the question on {len(shown)} variants...")
        self._checked("AI", f"the text author read the question on {len(shown)} variants")
        return self._ask("writer", message, parse_reading)

    def _solve(self, xml: str) -> str:
        """
        The blind solver on up to SOLVER_VARIANTS variants with different drawn values: '' when it agrees
        (or can't tell), else what to tell the Maxima author. A choice box is shown with its options and
        graded like the rest (B6, 2026-11-04: a radio's key wrong on two cases of three passed, the solver
        seeing variant 1 only and leaving choice boxes out, since it never saw their options).
        """
        if not live_settings().get("solver").enabled:
            return ""
        variants = self._solver_variants(_on_seed_all(xml))
        if not variants:
            return ""
        emit("solver", "solving", f"a student solves {len(variants)} variant(s), seeing only what a student sees...")
        self._checked("AI", f"a blind student solved {len(variants)} variant(s) with different drawn values, "
                            "seeing only the question")
        meaning = {a.name: a for a in self.core.answers}
        lines = []
        for one, data in variants:
            view, options, teacher = _solver_view(data, self.core.answers)
            try:
                reply = self._call("solver", "The question, as you see it:\n\n" + view)
            except Exception:  # noqa: BLE001 - the solver is a check, not a step: its failure stops nothing
                continue
            answers = parse_answers(reply, self.core.answers)
            note = re.sub(r"<[^>]+>|\\[()]", "", _as_text(data.get("questionnote", ""))).strip()
            where = f", on the variant with {note}" if note else ""
            # A choice is compared by its place on the page with the teacher's (the render's sample
            # solution): an option's place isn't its value (B6's values were 0, 1, 2; local 4.13, 2026-11-04).
            for name, pick in answers.items():
                pick = pick.strip()
                if name in teacher and pick in options[name] and pick != teacher[name]:
                    lines.append(f"{name}{where}: the student chose option {pick} ({options[name][pick]}); your "
                                 f"model answer {meaning[name].tans} is option {teacher[name]} "
                                 f"({options[name].get(teacher[name], '?')}).")
            typed = {name: value for name, value in answers.items() if meaning[name].type not in CHOICE_TYPES}
            scores = _grade(one, self.client, typed) if typed else None
            for name in (n for n in typed if scores and scores.get(f"prt_{n}") == 0):
                lines.append(f"{name}{where}: the student answered `{typed[name]}`; your model answer "
                             f"{meaning[name].tans} differs.")
        if not lines:
            emit("solver", "agrees", "the student's answers are the model answers")
            return ""
        emit("solver", "disagrees", "the student's answer differs: " + "; ".join(lines))
        return (f"A student solved {len(variants)} variant(s), seeing only the question text, and disagrees:\n"
                + _join(lines) + "\nIf your model answer is right, reply only KEEP; otherwise reply the core, fixed.")

    def _solver_variants(self, question: str) -> list:
        """(xml, render) of up to SOLVER_VARIANTS deployed variants whose question notes (the drawn values) differ."""
        seeds = _DEPLOYED_SEED.findall(question) or [None]
        chosen, notes = [], set()
        for seed in seeds:
            one = _xml_with_seeds(question, [seed]) if seed else question
            data, error = self.client.render(one)
            if error is not None or not data:
                continue
            note = data.get("questionnote") or seed or ""
            if note in notes:
                continue
            notes.add(note)
            chosen.append((one, data))
            if len(chosen) == SOLVER_VARIANTS:
                break
        return chosen

    def _mistakes_on(self) -> bool:
        """The pipeline turns the mistake_check tool on (agents/code_tools.py)."""
        return "mistake_check" in self.settings.get("tools", ())

    def _mistake_disagreement(self, xml: str) -> list:
        """
        The named mistakes recomputed from their descriptions on the solver's variants, by the solver's model
        and its own system prompt: the disagreements (Disagreement), [] when they agree or it can't tell.
        Its calls go into the build's responses under the solver's label, so they are costed with the
        solver's. Off when the solver is switched off: it is the solver's model that recomputes.
        """
        if not live_settings().get("solver").enabled:
            return []
        variants = self._solver_variants(_on_seed_all(xml))
        answers = {a.name: a for a in self.core.answers}
        typed = [m for m in self.core.mistakes if m.input in answers and answers[m.input].type not in CHOICE_TYPES]
        if not variants or not typed:
            return []
        found = recompute_mistakes(self.core, variants, self._backend("solver"), self.client,
                                   system_prompt=self.systems["solver"], responses=self.responses)
        # The review says a check was done only when it compared something: a model that failed, a reply
        # that didn't read or an engine that refused every value is no check that passed (review, 2026-11-05).
        if found.compared:
            self._checked("AI", f"a second model recomputed the named mistakes from their descriptions alone, on "
                                f"{min(len(variants), RECOMPUTE_VARIANTS)} variant(s): {found.compared} value(s) compared")
        return list(found)

    def _maxima_grading(self, answer, todo: list) -> Grading:
        if answer.type in CHOICE_TYPES:
            return Grading(input=answer.name, test="AlgEquiv")  # the right option(s), by code; no model call
        position = [a.name for a in self.core.answers].index(answer.name)
        earlier = self.core.answers[:position]
        mistakes = self.core.mistakes_of(answer.name)
        parts = [self._plan_block(), f"THE QUESTION VARIABLES (fixed):\n{self._variables()}", self._answers_block(),
                 f"GRADE {answer.name} ({answer.type}): {answer.meaning}; model answer {answer.tans}."
                 + (f" Its named mistakes: {', '.join(m.name for m in mistakes)}." if mistakes else "")
                 + (f" Earlier answers it may follow from: {', '.join(a.name for a in earlier)}." if earlier else "")]
        if answer.name not in self.gradings:
            parts += [block for block in (self._grading_examples(answer),) if block]
        constant = _constant_of_integration(self.core.variables, answer.tans)
        if constant:
            parts.append(f"{answer.tans} holds a constant of integration (`{constant}`): CHECK: Int and the variable "
                         "(`Int x`), which accepts any constant.")
        form = [m.name for m in mistakes if m.name in self.core.form_mistakes]
        if form:
            parts.append(f"{', '.join(form)} equal{'s' if len(form) == 1 else ''} the model answer in value on every draw: "
                         "the difference is the form, so CHECK tests the form (FacForm, PartFrac, CompSquare, "
                         "EqualComAss, ...), not AlgEquiv.")
        if self.test_notes:
            parts.append(self.test_notes)
        if answer.type == "numerical" and NUMBERS_SHEET in self.sheets and not self._docs_on():
            parts.append(paste_reference([NUMBERS_SHEET], self.sheets))
        parts += self._job_docs("maxima grading")
        previous = self.gradings.get(answer.name)
        if previous is not None:
            parts.append(f"YOUR GRADING SO FAR:\nCHECK: {previous.test} {previous.options}".rstrip()
                         + (f"\nFEEDBACKVARIABLES:\n{previous.feedback_variables}" if previous.feedback_variables else "")
                         + (f"\nFOLLOW: {previous.follow}" if previous.follow else "")
                         + ("\nALSO RIGHT:\n" + "\n".join(previous.also_right) if previous.also_right else ""))
        if todo:
            parts.append(self._to_fix("maxima grading", todo))
        step = f"maxima grading {answer.name}"
        message = f"How is {answer.name} graded?\n\n" + "\n\n".join(parts) + self._tried(step)
        emit("maxima", "grading", f"grading {answer.name}...")
        count = self.settings.get("grading_candidates", 1)
        variables = defined_names(self._variables())

        def parse(text: str) -> Grading:
            _unsupported_in(text)
            tidy = self._tidy()
            grading = parse_grading(text, answer, earlier, **tidy)
            variable = _integration_variable(self._variables(), answer.tans, constant) if constant else ""
            if constant and grading.test != "Int" and variable:
                # One reading: an antiderivative is graded by Int (GLM-5.3 Flash, 2026-11-03, B2: told three
                # times, three replies with AlgEquiv).
                tidy["fixes"].append(f"{answer.name} graded by `Int {variable}`: its model answer holds `{constant}`")
                grading.test, grading.options = "Int", variable
            if constant and grading.test != "Int":
                raise ReplyError(f"CHECK: {answer.tans} holds a constant of integration (`{constant}`): grade it with "
                                 "`Int` and the variable (`CHECK: Int x`), which accepts any constant.")
            # A flag of its own is no way round it (GLM-5.3 Flash, 2026-11-03, B15: `ok` by
            # algebraic_equivalence, two rounds lost): STACK's form tests check value and form at once.
            if form and grading.test in ("AlgEquiv", "flag"):
                raise ReplyError(f"CHECK: {'a flag of your own' if grading.test == 'flag' else 'AlgEquiv'} can't tell "
                                 f"{form[0]} from the model answer, equal in value on every draw: test the form with "
                                 "STACK's own test, which checks the value too: EqualComAss (the same expression up to "
                                 "order and brackets: cancelled, expanded, simplified), FacForm x (factored), "
                                 "PartFrac x, CompSquare x.")
            # The same definition again is no clash: it goes (GLM-5.3 Flash, 2026-11-03, B7: `m1_1` copied in,
            # three replies refused).
            same = {name for name, value in _definitions(grading.feedback_variables).items()
                    if _definitions(self._variables()).get(name) == value}
            if same:
                grading.feedback_variables = "\n".join(
                    line for line in grading.feedback_variables.splitlines()
                    if not re.match(rf"\s*({'|'.join(map(re.escape, same))})\s*:(?!=)", line))
            clash = sorted(defined_names(grading.feedback_variables) & variables)
            if clash:
                raise ReplyError(f"FEEDBACKVARIABLES redefines {', '.join(clash)}, a question variable: use new names.")
            self._keep_fixes(tidy["fixes"])
            return grading
        if count <= 1:
            return self._ask("maxima", message, parse, "maxima grading")
        return self._grading_by_candidates(answer, count, lambda: self._ask("maxima", message, parse, "maxima grading"))

    def _grading_by_candidates(self, answer, count: int, ask: Callable[[], Grading]) -> Grading:
        """
        Generate and verify for a grading (change 4, 2026-11-03): `count` gradings asked at once, each tried
        on the engine with the question so far, the one whose test cases fail least kept (the first on a
        tie). A grading is where a small model is right about half the time, and the engine says which.
        """
        emit("maxima", "candidates", f"asking for {count} gradings of {answer.name} at once...")
        with ThreadPoolExecutor(max_workers=count) as pool:
            futures = [pool.submit(contextvars.copy_context().run, ask) for _ in range(count)]
            outcomes = []
            for future in futures:
                try:
                    outcomes.append(future.result())
                except _StepFailed as failed:
                    outcomes.append(failed)
        gradings = [g for g in outcomes if isinstance(g, Grading)]
        if not gradings:
            raise next(o for o in outcomes if isinstance(o, _StepFailed))
        if len(gradings) == 1:
            return gradings[0]
        scored = [(self._grading_failures(answer, g), index) for index, g in enumerate(gradings)]
        failures, best = min(scored)
        emit("maxima", "candidate_kept", f"grading {best + 1} of {len(gradings)} kept ({failures} failing on the engine)")
        return gradings[best]

    def _grading_failures(self, answer, grading: Grading) -> int:
        """How many of this answer box's test cases fail with `grading`, the rest of the question as it is now."""
        core = self.core
        gradings = {a.name: self.gradings.get(a.name) or Grading(input=a.name, test="AlgEquiv") for a in core.answers}
        gradings[answer.name] = grading
        prts = {a.name: prt_block(a, core.mistakes_of(a.name), _flagged(gradings[a.name], core.mistakes_of(a.name)),
                                  self.feedback.get(a.name, {}))
                for a in core.answers}
        qtests, cases = qtest_blocks(core, gradings)
        fields_text = fields(core, self.text, solution=self.solution, prts=prts, gradings=gradings, qtests=qtests,
                             added=self.added)
        try:
            xml = apply_fields_to_xml("", fields_text, self.question_title)
        except ValueError:
            return 99
        prt = f"prt_{answer.name}"
        observation = observe_qtests(xml, self.client)
        failing = [p for p in observation.problems if prt in p]
        if observation.problems and not failing:
            return 0 if not observation.problems else len(observation.problems)
        check = self.client.check_question(observation.xml)
        mistakes = {str(number) for number, kind, _input in cases if kind == "mistake"}
        failing += [m for m in check.messages if prt in m and "failed" in m.lower() or f"PRT '{prt}'" in m]
        failing += [o for o in check.observations if o.prt_name == prt and o.testcase in mistakes]
        return len(failing)

    def _writer_feedback(self, answer, grading: Grading, todo: list) -> dict:
        mistakes = self.core.mistakes_of(answer.name)
        slots = feedback_slots(answer, mistakes, grading)
        parts = [self._plan_block(), f"THE QUESTION TEXT:\n{self.text}",
                 f"THE QUESTION VARIABLES:\n{self._readable(self._variables())}",
                 f"THE FEEDBACK ON {answer.name} ({answer.meaning}; model answer {answer.tans}). Its slots:\n"
                 + "\n".join(f"{slot}: {when}" for slot, when in slots.items())]
        if grading.feedback_variables:
            parts.append(f"ITS FEEDBACK VARIABLES (may be shown too):\n{grading.feedback_variables}")
        previous = self.feedback.get(answer.name)
        if previous:
            parts.append("YOUR FEEDBACK SO FAR:\n" + "\n".join(f"FEEDBACK {slot}: {html}" for slot, html in previous.items()))
        parts += self._job_docs("writer feedback")
        if todo:
            parts.append(self._to_fix("writer feedback", todo))
        step = f"writer feedback {answer.name}"
        message = f"Write the feedback on {answer.name}.\n\n" + "\n\n".join(parts) + self._tried(step)
        emit("writer", "feedback", f"writing the feedback on {answer.name}...")
        allowed = (defined_names(self._variables()) | defined_names(grading.feedback_variables)
                   | {a.name for a in self.core.answers})

        kept = {}   # the slots a reply did write, when it missed others

        def parse(reply: str):
            feedback, needs = parse_feedback(reply, slots, kept)
            # A feedback variable is there already; one about the student's answer can't be a question
            # variable, so the additions could never define it (GLM-5.3 Flash, 2026-11-03, B17: `ok` asked
            # for three times, and B7's ADD used ans1).
            needs = [n for n in needs if n.name not in allowed]
            answer_bound = [n.name for n in needs if re.search(r"\bans\d+\b|\bstudent", n.what, re.I)]
            if answer_bound:
                raise ReplyError(f"NEED {', '.join(answer_bound)}: a value from the student's answer isn't a question "
                                 "variable. Show only the question variables, the answer and the feedback variables "
                                 "listed, or leave it out.")
            if self._text_tool():
                feedback = {slot: plain_markup(math_comparisons(html)[0])[0] for slot, html in feedback.items()}
            for slot, html in list(feedback.items()):
                feedback[slot], shown = self._signs_inline(html)
                needs += shown
            problems = []
            for slot, html in feedback.items():
                problems += castext_problems(html, allowed | {n.name for n in needs}, f"the feedback {slot}",
                                             symbols=free_symbols(self._variables()))
                problems += language_problems(html, self.text, f"The feedback {slot}")
                problems += self._sign_problems(html, f"the feedback {slot}")
            if problems:
                raise ReplyError(" ".join(problems))
            return feedback, needs
        feedback, needs = self._ask("writer", message, parse, "writer feedback")
        self.needs += needs
        return feedback

    def _writer_solution(self, todo: list) -> str:
        parts = [self._plan_block(), f"THE QUESTION TEXT:\n{self.text}",
                 f"THE QUESTION VARIABLES:\n{self._readable(self._variables())}", self._answers_block()]
        if self.previous is not None and not self.solution and self.previous.general_feedback.strip():
            parts.append(f"THE DRAFT'S WORKED SOLUTION SO FAR:\n{self.previous.general_feedback.strip()}")
        if self.solution:
            parts.append(f"YOUR WORKED SOLUTION SO FAR:\n{self.solution}")
        parts += self._job_docs("writer solution")
        if todo:
            parts.append(self._to_fix("writer solution", todo))
        message = "Write the worked solution.\n\n" + "\n\n".join(parts) + self._tried("writer solution")
        emit("writer", "solution", "writing the worked solution...")
        defined = defined_names(self._variables())

        def parse(reply: str):
            solution, needs = parse_solution(reply)
            if self._text_tool():
                solution = plain_markup(math_comparisons(solution)[0])[0]
            solution, shown = self._signs_inline(solution)
            needs += shown
            problems = castext_problems(solution, defined | {n.name for n in needs}, "the worked solution",
                                        symbols=free_symbols(self._variables()))
            problems += language_problems(solution, self.text, "The worked solution")
            problems += self._sign_problems(solution, "the worked solution")
            if problems:
                raise ReplyError(" ".join(problems))
            return solution, needs
        solution, needs = self._ask("writer", message, parse, "writer solution")
        self.needs += needs
        return solution

    def _diagnose(self, messages: list, fields_text: str) -> Optional[tuple]:
        steps = ["maxima: core"] + [f"maxima: grading {a.name}" for a in self.core.answers] + ["writer: text"] \
            + [f"writer: feedback {a.name}" for a in self.core.answers] + ["writer: solution"]
        message = ("Whose is this failure?\n\nTHE FAILURE:\n" + "\n".join(messages)
                   + "\n\nTHE STEPS:\n" + "\n".join(steps) + f"\n\nTHE QUESTION, AS FIELDS:\n{fields_text}")
        emit("diagnostician", "diagnosing", "the code can't tell whose this failure is: asking the diagnostician...")
        try:
            diagnosis = self._ask("diagnostician", message, lambda text: parse_diagnosis(text, self.core.answers))
        except _StepFailed:
            return None
        emit("diagnostician", "diagnosed", f"{diagnosis.owner}, {diagnosis.step}: {diagnosis.fix}")
        return f"{diagnosis.owner} {diagnosis.step}", [f"{diagnosis.fix} (The engine said: {' '.join(messages)[:600]})"]

    # --- Checks --------------------------------------------------------------------------------------

    def _fields(self, final: bool) -> str:
        if not final:
            return fields(self.core, self.text)
        prts = {a.name: prt_block(a, self.core.mistakes_of(a.name),
                                  _flagged(self.gradings[a.name], self.core.mistakes_of(a.name)), self.feedback.get(a.name, {}))
                for a in self.core.answers}
        qtests, self.qtest_cases = qtest_blocks(self.core, self.gradings)
        return fields(self.core, self.text, solution=self.solution, prts=prts, gradings=self.gradings,
                      qtests=qtests, added=self.added)

    def _fix_names_in_core(self) -> None:
        """random( -> rand( and a forbidden variable renamed, in the core and the text alike (agents/forbidden_names.py)."""
        fixed, fixes = fix_forbidden_names(self._fields(final=False))
        if not fixes:
            return
        parsed = parse_author_fields(fixed)
        self.core.variables, self.text = parsed.question_variables.strip(), parsed.question_text.strip()
        for fix in fixes:
            emit("pipeline", "name_fixed", fix)
            if fix not in self.name_fixes:
                self.name_fixes.append(fix)

    def _local_problems(self, fields_text: str, final: bool) -> tuple:
        """(xml, problems): every check that needs no engine but one, as the AI author's build has them."""
        try:
            parsed = parse_author_fields(fields_text)
        except ValueError as error:
            return None, [f"The fields could not be parsed: {error}"]
        # The checks from the list of the pipeline's steps (agents/pipeline_steps.py, issue #66), the same
        # ones as the AI author's build: always these three, then the text's needs, then, on the final draft,
        # the rest, with the plan as what may allow some.
        draft = Draft(fields=fields_text, parsed=parsed, topic=self.plan)
        problems = run_checks(SMALL_STEPS_ALWAYS, draft, off=self._steps_off())
        problems += need_problems(self.needs, self._variables())
        if final:
            problems += run_checks(SMALL_STEPS_FINAL, draft, off=self._steps_off())
        try:
            xml = apply_fields_to_xml("", fields_text, self.question_title)
        except ValueError as error:
            return None, problems + [f"The fields could not be assembled: {error}"]
        if not problems and "unknown_functions" not in self._steps_off():
            problems += unknown_function_problems(fields_text, xml, self.client)
        return xml, problems

    def _steps_off(self) -> tuple:
        """The house rules the pipeline switches off (its file's "steps_off", agents/pipeline_steps.py)."""
        return tuple(self.settings.get("steps_off", ()))

    def _core_by_candidates(self, todo: list) -> Optional[Core]:
        """
        Generate and verify (2026-11-02; docs/small_steps_pipeline.md §7, step 2). With the block's
        `core_candidates` above 1, that many cores are asked at once, and the first the engine accepts
        alone (its Maxima evaluated on every variant, the model answers at full marks) is kept; with
        none accepted, the first that read goes on, as a single core would. A small model right half
        the time, given a few tries and a verifier, is right far more often, and on a self-hosted
        model the tries are free. UNSUPPORTED holds when most candidates say it.
        """
        if self.settings.get("sheet"):
            return self._sheet_core(todo)
        count = self.settings.get("core_candidates", 1)
        if count <= 1:
            return self._maxima_core(todo)
        emit("maxima", "candidates", f"asking for {count} cores at once, to keep the first the engine accepts...")
        with ThreadPoolExecutor(max_workers=count) as pool:
            futures = [pool.submit(contextvars.copy_context().run, self._candidate, todo) for _ in range(count)]
            outcomes = [future.result() for future in futures]
        cores = [outcome for outcome in outcomes if isinstance(outcome, Core)]
        unsupported = [outcome for outcome in outcomes if isinstance(outcome, _Unsupported)]
        ended = [outcome for outcome in outcomes if isinstance(outcome, Exception)]
        if len(unsupported) * 2 > count:
            raise unsupported[0]
        if not cores:
            if ended:
                raise ended[0]
            return None  # KEEP, from every candidate
        for index, core in enumerate(cores, 1):
            if not self._core_alone_problems(core):
                emit("maxima", "candidate_kept", f"core {index} of {len(cores)} passes the engine on its own: kept")
                self.checked_core = core
                return core
        emit("maxima", "candidate_none", "no core passed the engine on its own: the first goes on, to be fixed")
        return cores[0]

    # --- The sheet: the core as one reply, checked on every draw (agents/small_steps_sheet.py) --------

    def _sheet_core(self, todo: list) -> Core:
        """
        The core from the sheet, `core_candidates` at once. The one kept is the best, not the first: of the
        sheets the engine's check of every draw passed, the one giving the most different answers whose core
        passes the engine on its own (Michele, 2026-11-03 night: "la prima che passa, non la migliore").
        """
        count = max(1, self.settings.get("core_candidates", 1))
        emit("maxima", "sheet", f"writing {count} sheet{'s' if count > 1 else ''}: the parameters, the conditions, "
                                "the values, the answers and the mistakes...")
        with ThreadPoolExecutor(max_workers=count) as pool:
            futures = [pool.submit(contextvars.copy_context().run, self._sheet_candidate, todo) for _ in range(count)]
            outcomes = [future.result() for future in futures]
        made = [outcome for outcome in outcomes if isinstance(outcome, tuple)]
        unsupported = [outcome for outcome in outcomes if isinstance(outcome, _Unsupported)]
        if len(unsupported) * 2 > count:
            raise unsupported[0]
        if not made:
            raise next(outcome for outcome in outcomes if isinstance(outcome, Exception))
        made.sort(key=lambda pair: -pair[0].different)
        for sheet, core in made:
            if not self._core_alone_problems(core):
                emit("maxima", "candidate_kept", f"the sheet with {sheet.different} different answers over "
                                                 f"{sheet.good} good draws passes the engine: kept")
                self.sheet, self.checked_core = sheet, core
                return core
        emit("maxima", "candidate_none", "no sheet's core passed the engine on its own: the best goes on, to be fixed")
        self.sheet = made[0][0]
        return made[0][1]

    def _sheet_candidate(self, todo: list):
        """One (sheet, core), or what ended it, so one candidate failing doesn't end the others."""
        try:
            return self._sheet_step(todo)
        except (_StepFailed, _Unsupported) as reason:
            return reason

    def _sheet_step(self, todo: list) -> tuple:
        """
        One sheet reply, made a core by code and checked by the engine on every good draw before it is kept:
        what goes wrong on some draw comes back at once, naming the draws, as a free re-ask.
        """
        message = "Write the question's sheet.\n\n" + "\n\n".join([self._plan_block()] + self._job_docs("maxima core"))
        if self.sheet is not None:
            message += "\n\nYOUR SHEET SO FAR:\n" + self.sheet.text()
        if todo:
            message += "\n\n" + self._to_fix("maxima core", todo)
        message += self._tried("maxima sheet")
        input_types = self.settings["input_types"]

        def parse(text: str):
            sheet = parse_sheet(text, input_types)
            if sheet is None:
                raise _Unsupported(re.sub(r"^\s*UNSUPPORTED\s*:\s*", "", text.strip())[:300])
            core = self._core_from_sheet(sheet)
            problems = self._sheet_check(sheet, core)
            if problems:
                raise ReplyError(" ".join(problems))
            return sheet, core
        return self._ask("maxima", message, parse, "maxima sheet")

    def _core_from_sheet(self, sheet) -> Core:
        """The sheet's core as the core step writes one, read by the same parser (its checks included)."""
        answers = [f"{a} | {t} | ta{a[3:]} | {w}" for a, t, _e, w in sheet.answers]
        mistakes = [f"{m} | {a} | {s} | {w}" for m, a, s, _e, w in sheet.mistakes] or ["(none)"]
        text = (f"QUESTIONVARIABLES:\n{sheet_variables(sheet)}\nANSWERS:\n" + "\n".join(answers)
                + "\nMISTAKES:\n" + "\n".join(mistakes))
        tidy = self._tidy()
        core = parse_core(text, self.settings["input_types"], **tidy)
        self._keep_fixes(tidy["fixes"])
        return core

    def _sheet_check(self, sheet, core: Core) -> list:
        """The engine's check of every good draw (check_code); [] when it passes, or when the engine can't say."""
        defined = {m.group(1): m.group(2) for m in re.finditer(r"(?m)^\s*(\w+)\s*:\s*(.*?);\s*$", core.variables)}
        names = ([n for n, _e, _w in sheet.values] + [f"ta{a[3:]}" for a, _t, _e, _w in sheet.answers]
                 + [m for m, _a, _s, _e, _w in sheet.mistakes])
        if any(name not in defined for name in names):
            return []
        try:
            data, error = self.client.render(check_xml(check_code(sheet, [(n, defined[n]) for n in names])))
        except Exception:  # noqa: BLE001 - no engine, or a test double without render: the core's checks say the rest
            return []
        if error is not None:
            # A timeout says nothing about the sheet; anything else is its Maxima, in the engine's words.
            return [] if "timeout" in error.lower() else [f"The engine couldn't compute the sheet on its draws: {error}"]
        problems = read_check((data or {}).get("questionrender", ""), sheet)
        self._checked("code", f"the engine computed the sheet on {sheet.good} good draws")
        emit("maxima", "sheet_checked", f"{sheet.good} good draws, {sheet.different} different answers"
                                        + (f": {problems[0][:160]}" if problems else ""))
        return problems

    def _candidate(self, todo: list):
        """One candidate core, or what ended it, so one candidate failing doesn't end the others."""
        try:
            return self._maxima_core(todo)
        except (_StepFailed, _Unsupported) as reason:
            return reason

    def _core_alone_problems(self, core: Core) -> list:
        """The checks and the engine on one candidate: with the text so far, or only its answer boxes' tags."""
        text = self.text or "<p>" + " ".join(f"[[input:{a.name}]] [[validation:{a.name}]] [[feedback:prt_{a.name}]]"
                                             for a in core.answers) + "</p>"

        def build() -> tuple:
            fields_text, _fixes = fix_forbidden_names(fields(core, text))
            try:
                parsed = parse_author_fields(fields_text)
                xml = apply_fields_to_xml("", fields_text, self.question_title)
            except ValueError as error:
                return None, [str(error)]
            problems = run_checks(SMALL_STEPS_ALWAYS, Draft(fields=fields_text, parsed=parsed))
            if problems or "unknown_functions" in self._steps_off():
                return xml, problems
            return xml, unknown_function_problems(fields_text, xml, self.client)
        observed, problems, _observations, _table = self._engine_with_decimals(core, build)
        return (problems or self._row_problems(core) or self._mistake_collisions(observed, core)
                or self._variant_problems(core))

    def _engine_with_decimals(self, core: Core, build: Callable[[], tuple], choose: bool = False,
                              every_row: bool = False) -> tuple:
        """
        _engine_problems on what `build` gives ((xml, local problems)), and once more when an input refused
        a decimal model answer: code lets that input take decimals and checks again, with no model call
        (bench, 2026-11-02: "entered '36.6' ... contains floating point numbers" ended builds).
        (the observed xml, problems, observations, the answers-tried table). `choose`: the variants are
        chosen first (the choose_seeds tool; the finished question's check only).
        """
        result = (None, [], [], "")
        for attempt in range(3):
            xml, problems = build()
            if problems or xml is None:
                return xml, problems, [], ""
            result = self._engine_problems(xml, choose=choose, rows=core.rows, every_row=every_row)
            refused = _float_refusals(result[1]) - core.floats_ok
            # A word STACK forbids a student (`lam`) that the question's own answers use: the input allows it
            # (GLM-5.3 Flash, 2026-11-03, B17: the model answer itself invalid, three core rounds).
            words = {(box, word) for box, word in _forbidden_words(result[1])
                     if word not in core.allow_words.get(box, set())}
            if (not refused and not words) or attempt == 2:
                return result
            core.floats_ok |= refused
            if refused:
                self._keep_fixes([f"{', '.join(sorted(refused))} take decimals: the model answer is one"], "the inputs")
            for box, word in sorted(words):
                core.allow_words.setdefault(box, set()).add(word)
                self._keep_fixes([f"{box} allows `{word}`: its answers are written with it"], "the inputs")
        return result

    def _mistake_collisions(self, xml: str, core: Core) -> list:
        """
        Each named mistake against its model answer and against the other mistakes of the same answer, on
        every variant, by STACK's own default check (ATAlgEquiv) evaluated in the question (2026-11-02, bench:
        a mistake equal to the answer, or to another mistake, on one draw failed the grading round after
        round). Found here, it goes back to the Maxima author with the variant, before the grading exists.
        """
        pairs = []   # (the answer box, a mistake, what it is compared with)
        for answer in core.answers:
            mistakes = [m.name for m in core.mistakes_of(answer.name)]
            pairs += [(answer, m, model_value(answer)) for m in mistakes]
            pairs += [(answer, a, b) for i, a in enumerate(mistakes) for b in mistakes[i + 1:]]
        if not xml:
            return []
        # Two verdicts a pair: equal in value (ATAlgEquiv), and the very same expression (`is(a=b)`).
        probe = "[" + ",".join(f"second(ATAlgEquiv({a},{b})),is({a}={b})" for _answer, a, b in pairs) + "]"
        texts = {}   # variant -> the question as STACK shows it, to tell draws that repeat (B14, 2026-11-03)
        question = re.sub(r"(<questiontext[^>]*>\s*<text>)(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?(</text>)",
                          lambda m: f"{m.group(1)}<![CDATA[<p>PROBE{{@{probe}@}}</p>{m.group(2)}]]>{m.group(3)}",
                          _on_seed_all(xml), count=1, flags=re.S)
        where = {index: [] for index in range(len(pairs))}   # each pair -> the variants where the two are equal
        same = {index: [] for index in range(len(pairs))}    # ... and where they are the very same expression
        checked = 0
        seed_of = {}   # variant number -> its seed: with a list, seed k is row k (the shared check may skip some)
        for number, seed in enumerate(_DEPLOYED_SEED.findall(question)[:COLLISION_VARIANTS] or [None], start=1):
            seed_of[str(number)] = seed
            data, error = self.client.render(_xml_with_seeds(question, [seed]) if seed else question)
            if error is not None or not data:
                continue
            rendered = _as_text(data.get("questionrender", "")).split("PROBE", 1)[-1]
            shown = rendered.split("\n", 1)[0]
            texts[str(number)] = rendered.split("\n", 1)[-1].strip()
            verdicts = [v.lower() for v in re.findall(r"\b(true|false)\b", shown, re.I)]  # STACK shows True, False
            if len(verdicts) != 2 * len(pairs):
                continue  # the probe didn't render as a list: nothing to say
            checked += 1
            for index in range(len(pairs)):
                if verdicts[2 * index] == "true":
                    where[index].append(str(number))
                if verdicts[2 * index + 1] == "true":
                    same[index].append(str(number))
        problems = []
        collided = {}   # with a list: row -> why (a named mistake equals another answer on it)
        for index, at in where.items():
            answer, a, b = pairs[index]
            if not at:
                continue
            if b == model_value(answer) and checked >= 2 and len(same[index]) == checked:
                # The model answer itself on every variant: no test, of value or form, tells them apart
                # (GLM-5.3 Flash, 2026-11-03, B7: `m1_1: (b-d)/(a-c)` simplified to x0, and the grading was
                # sent to test a form there isn't). The definition is the core's to fix.
                problems.append(f"The named mistake {a} is {b} itself on every variant: as defined it simplifies "
                                f"to the model answer, so no test can tell them apart. Define {a} as what a student "
                                "making this mistake writes.")
                continue
            if b == model_value(answer) and checked >= 2 and len(at) == checked:
                # Equal in value on every variant: the answer in another form (expanded where factored is
                # asked), a mistake only a form test tells apart. Not the core's to fix: the grading is told
                # (bench, 2026-11-02: B35, B41 sent back as collisions, round after round).
                core.form_mistakes.add(a)
                continue
            if core.rows is not None and len(at) < checked:
                # A list: on these rows the variant is at fault, not the Maxima, and the Maxima author can't exclude
                # anything. They are left out, said (Michele, 2026-12-03: selection when needed, in plain sight).
                for number in at:
                    if seed_of.get(number):
                        collided.setdefault(int(seed_of[number]), f"the named mistake {a} equals {b} there")
                continue
            if core.rows is not None:
                problems.append(f"The named mistake {a} equals {b} on every variant checked: define {a} as what a "
                                "student making this mistake writes, different from it. The variants are given.")
                continue
            problems.append(f"The named mistake {a} equals {b} on variant{'s' if len(at) > 1 else ''} {', '.join(at)}: "
                            f"a student giving it would score as {'right' if b == model_value(answer) else 'that other mistake'}. "
                            f"Exclude the draws where they coincide, or define {a} so it differs on every draw. "
                            + (SHEET_EXCLUDE if self.sheet is not None else EXCLUDE_DRAWS))
        # Two or more repeats in five variants: too few different questions to draw from. Fewer repeats can be
        # luck, so they are left to the text author's reading (GLM-5.3 Flash, 2026-11-03, B14: 2 of 3 alike).
        # Only when something is drawn: a question the plan wants fixed is the same on every variant. And only
        # once there is a question text: before it, a candidate core is shown with its answer boxes alone, the
        # same on every variant, and every candidate failed here (found the night of 2026-11-03: the core
        # candidates' choice never worked in a build's first round).
        if collided:
            self._collided_rows(core, collided)
        # Rows (the variant_lists tool) are all different, one per seed: alike texts mean the text hides the row.
        drawn = (re.search(r"\brand", core.variables) or core.rows is not None) if self.text else None
        if drawn and core.rows is None and self.sheet is not None and combinations(self.sheet) <= 12:
            drawn = None   # a handful of values the plan names (five angles, B24, loop 13): repeats are bound to come
        if drawn and len(texts) >= 5 and len(set(texts.values())) <= len(texts) - 2:
            alike = {}
            for number, text in texts.items():
                alike.setdefault(text, []).append(number)
            repeats = "; ".join(" and ".join(group) for group in alike.values() if len(group) > 1)
            if core.rows is not None:
                # The rows all differ: what hides them is the question text, the text author's.
                problems.append(f"Of {len(texts)} variants only {len(alike)} read differently (alike: variants "
                                f"{repeats}): the question text must show the values that make each variant different.")
                return problems
            problems.append(f"Of {len(texts)} variants only {len(alike)} differ (alike: variants {repeats}): the draws "
                            "give too few different questions. Draw each value from a wider range or more values, "
                            "keeping out the ones the plan excludes.")
        return problems

    def _engine_problems(self, xml: str, choose: bool = False, rows=None, every_row: bool = False) -> tuple:
        """
        (the observed xml, blocking problems, observations, the answers-tried table) from STACK's engine.
        With `choose`, a randomised question's variants are chosen first (_choose_seeds): the observation and
        the check then run on the chosen seeds, which with_check_seeds leaves as they are (it adds 1..10 only
        to a question with none), and the xml given back keeps them.
        """
        self.seed_problems, self.seed_grading, self.seed_report = [], [], []
        if rows is not None:
            # Variants made as rows (the variant_lists tool): seed k is row k, nothing chosen. Every row at the
            # finished question's check, the first CHECK_SEEDS during the build (_row_problems computes the
            # variables on all of them in one render).
            xml = with_deployed_seeds(xml, rows.seeds() if every_row else rows.seeds()[:CHECK_SEEDS])
        elif choose and is_randomised(xml):
            xml = self._choose_seeds(xml)
        # The engine check every build shares (Michele, 2026-11-29: "a set of things we apply to every
        # pipeline"): the bank's STACK version stamped, the answers tried, variants where a named mistake
        # equals another answer left out, the routes with marks no case reaches and a dropped failing test as
        # warnings, then STACK's own check. Until then Small steps had its own copy without the last three.
        from agents.authoring_loop import check_with_engine
        engine = check_with_engine(xml, self.client, self.bank_root, steps_off=self._steps_off(),
                                   missed_before=self.missed_tests)
        observation = engine.observation
        if rows is not None and every_row:
            self._rows_left_out(rows, engine.xml)
        if observation.problems:
            emit("stack_api", "check_failed", "FAILED: " + "; ".join(observation.problems))
            return observation.xml, list(observation.problems), [], observation.table
        check = engine.check_result
        self.warnings = list(engine.warnings)
        if check.connection_error:
            raise _Unreachable(check.connection_error)
        if not check.passed:
            emit("stack_api", "check_failed", "FAILED: " + "; ".join(check.messages))
            return engine.xml, list(check.messages), list(check.observations), observation.table
        emit("stack_api", "check_passed", "PASSED: " + "; ".join(check.messages))
        return engine.xml, [], list(check.observations), observation.table

    def _seeds_on(self) -> bool:
        """The pipeline turns the choose_seeds tool on (agents/code_tools.py)."""
        return "choose_seeds" in self.settings.get("tools", ())

    def _choose_seeds(self, xml: str) -> str:
        """
        The question with only good variants deployed (agents/seed_choice.py, 2026-11-05): STACK shows students
        only its deployed seeds, so instead of failing the build on any bad one of seeds 1..10, code tries 40
        draws and deploys the good ones (the bench: 29% of the Maxima author's failures were tests failing on
        some variant, 20% degenerate draws). Chosen, the dropped variants become one note for the review.
        Too few good ones, the question comes back as it was, for the usual check on seeds 1..10, and the
        choice's counts per test case wait: in self.seed_problems what other draws can fix, for the Maxima
        author's core; in self.seed_grading the right answer marked wrong on too many draws, for the grading;
        in self.seed_report all of it, for the review.
        """
        emit("stack_api", "choosing_seeds", "trying many draws, to deploy only those every test case passes on...")
        choice = choose_seeds(xml, self.client)
        # Each check round builds the question again and chooses again: only the last choice is told.
        self.notes = [note for note in self.notes if not note.startswith(SEEDS_NOTE)]
        self.checked["code"] = [line for line in self.checked["code"] if not line.startswith(SEEDS_CHECKED)]
        failing = failing_draws(choice) if choice.xml is not None else {}
        if failing and not self.seed_last and not self.draws_told:
            # The first time some draws break the question, the Maxima author fixes the draws and nothing is
            # deployed: leaving the bad ones out hides draws written badly (Michele, 2026-11-05: "deve essere
            # proprio un'ultima spiaggia"). Repeats alone are no fault, and are simply not deployed below.
            self.draws_told = True
            self.seed_problems = draws_to_fix(choice)
            emit("stack_api", "seeds_to_fix", "; ".join(self.seed_problems))
            return xml
        if choice.xml is not None:
            tried = [seed for seed, why in choice.dropped.items() if not why.startswith("not tried")]
            tried = len(tried) + len(choice.kept)
            left_out = [f"seed {seed}: {why}" for seed, why in choice.dropped.items()
                        if not why.startswith(("not needed", "not tried"))]
            if failing:
                # The last resort: the draws still fail, so code deploys the good ones and says so in the question.
                self.seed_todo = todo_text(choice)
                choice = replace(choice, xml=with_todo(choice.xml, self.seed_todo))
            self.notes.append(_cut(f"{SEEDS_NOTE}: code tried {tried} draws and deployed seeds "
                                   f"{', '.join(map(str, choice.kept))}, on which every test case passes and the "
                                   "question notes differ." + (" Left out: " + "; ".join(left_out) + "." if left_out else "")
                                   + (" A last resort: the question says so in a todo for a person." if failing else ""),
                                   SEEDS_NOTE_SHOWN))
            self._checked("code", f"{SEEDS_CHECKED} on {tried} draws: the {len(choice.kept)} "
                                  "deployed pass every test case and their question notes differ")
            emit("stack_api", "seeds_chosen", f"{len(choice.kept)} variants deployed of {tried} tried "
                                              f"({choice.seconds:.1f} s)")
            return choice.xml
        if choice.dropped:
            # The draws were tried and nothing is deployed. Only what other draws can fix goes to the Maxima
            # author's core: a test case failing on every draw is the grading's or the test's (B69), and the right
            # answer marked wrong on many draws is a bug to fix, not to hide (B5; the review of 2026-11-05).
            self.seed_problems = list(choice.draw_problems)
            self.seed_grading = list(choice.grading_problems)
            self.seed_report = list(choice.problems)
            # Told about its draws: next time they fail, code's last resort comes into play.
            self.draws_told = self.draws_told or bool(choice.draw_problems)
            emit("stack_api", "seeds_too_few", "; ".join(choice.problems))
        else:
            # The engine couldn't say (an upgrade error, no test results): the check below says it in its own words.
            emit("stack_api", "seeds_not_chosen", "; ".join(choice.problems))
        return xml

    # --- The variants as a list (the variant_lists tool; agents/variant_rows.py) -------------------------

    def _lists_on(self) -> bool:
        """The pipeline turns the variant_lists tool on (with the sheet off: the sheet makes its draws itself)."""
        return "variant_lists" in self.settings.get("tools", ()) and not self.settings.get("sheet")

    def _python_ok(self) -> bool:
        """
        The sandbox can run the writer's Python here. Asked once a build; with no sandbox (no Docker: an installed
        copy on the hosted engine) the list is written by hand, and the review says why, so it is never silent.
        """
        if self.sandbox_ok is None:
            ok, why = python_sandbox.ready()
            self.sandbox_ok = ok
            if not ok:
                emit("variant_mode", "python_off", f"Python can't run here ({why}): the variants are Maxima's or a list by hand")
                self.notes.append(f"{VARIANTS_NOTE}: the Python sandbox couldn't run ({why}), so the variants chooser "
                                  "was offered Maxima or a list written by hand.")
        return self.sandbox_ok

    def _modes(self) -> list:
        return ["MAXIMA", "LIST"] + (["PYTHON"] if self._python_ok() else [])

    def _choose_mode(self) -> None:
        """
        How the variants are made (Michele, 2026-12-03): the variants chooser reads the plan and picks Maxima's
        draws, a list by hand, or a list made by Python; then the writer makes the list. A reply that doesn't read,
        or a list that can't be made, leaves Maxima's draws, as before the tool, and the review says so.
        """
        modes = self._modes()
        forced = str(self.settings.get("variant_mode") or "").upper()
        if forced in modes:
            # The bench's knob (tools/author_bench.py --settings variant_mode=list), to try one way for sure: no
            # pipeline file sets it (agents/pipelines.py doesn't list it), so a person's builds always choose.
            self.notes.append(f"{VARIANTS_NOTE}: {forced}, set for this run (no chooser).")
            self.mode = forced
            if forced != "MAXIMA" and not self._make_list(forced):
                self.mode = "MAXIMA"
            return
        message = ("Choose how the variants are made.\n\n" + self._plan_block() + "\n\nTHE WAYS:\n"
                   + "\n".join(f"- {mode}: {MODES[mode]}" for mode in modes) + "\n\n"
                   + MODE_ASK.format(modes=", ".join(modes)))
        emit("variant_mode", "choose", "choosing how the variants are made...")

        def parse(text: str) -> tuple:
            said = re.search(r"^\W*MODE\W*:\W*([A-Za-z]+)", text or "", re.M)
            mode = said.group(1).upper() if said else ""
            if mode not in modes:
                raise ReplyError(MODE_ASK.format(modes=", ".join(modes)))
            why = re.search(r"^\W*WHY\W*:\s*(.+)", text or "", re.M)
            return mode, (why.group(1).strip()[:300] if why else "")
        try:
            mode, why = self._ask("variant_mode", message, parse, "variant mode")
        except _StepFailed as failed:
            self._fail("variant mode", [str(failed)])
            mode, why = "MAXIMA", "the chooser's reply didn't read"
        self._checked("AI", f"the variants chooser chose how the variants are made: {mode}")
        self.notes.append(f"{VARIANTS_NOTE}: the variants chooser chose {mode} ({why or 'no reason given'}).")
        emit("variant_mode", "chosen", f"{mode}: {why}")
        self.mode = mode
        if mode != "MAXIMA" and not self._make_list(mode):
            self.mode = "MAXIMA"

    def switch_to_list(self) -> bool:
        """
        Maxima's draws didn't come together in the core's rounds: the variants are made as a list instead (Python
        when it can run here, else by hand), once a build, and the core starts again. False when there is nothing
        to switch to: the tool off, the list already tried, or the list couldn't be made.
        """
        if not self._lists_on() or self.mode != "MAXIMA" or self.switched:
            return False
        self.switched = True
        mode = "PYTHON" if self._python_ok() else "LIST"
        emit("pipeline", "variants_switch", f"the core didn't come together with Maxima's draws: the variants are made "
                                            f"as a list ({mode}), and the core starts again")
        self.notes.append(f"{VARIANTS_NOTE}: the core didn't come together with Maxima's draws in "
                          f"{self.settings['core_rounds']} rounds, so code had the variants made as a list ({mode}) "
                          "and started the core again.")
        if not self._make_list(mode):
            return False
        self.mode = mode
        # The core and the text start again from the list: what they wrote named Maxima's draws.
        self.core = self.checked_core = None
        self.text, self.added, self.needs, self.code_defs = "", "", [], {}
        for step in ("maxima core", "writer text"):   # what failed named Maxima's draws: not the list's to avoid
            self.tried.pop(step, None)
        return True

    def _make_list(self, mode: str) -> bool:
        """The writer's list (self.rows), its conditions computed on every row; False when it couldn't be made."""
        try:
            self.rows = self._write_variants(mode.lower())
        except _StepFailed as failed:
            self._fail("variant writer", [str(failed)])
            self.notes.append(f"{VARIANTS_NOTE}: the variants writer's list couldn't be made ({_cut(str(failed), 300)}); "
                              "the Maxima author drew them.")
            self.rows = None
        return self.rows is not None

    def _write_variants(self, mode: str):
        """
        The variants writer's list, every condition computed on every row: the rows that fail one are left out,
        said in the question and the review, and the writer is asked once whether the question needs more (no
        minimum: some questions need one variant, most five to ten; Michele, 2026-12-03).
        """
        message = ("Write the variants.\n\n" + self._plan_block() + "\n\n" + (PYTHON_ASK if mode == "python" else LIST_ASK))
        emit("variant_writer", "write", "writing the variants " + ("in Python..." if mode == "python" else "by hand..."))

        def parse(text: str):
            try:
                rows = parse_written(text, mode)
            except VariantsProblem as problem:
                raise ReplyError(str(problem))
            return rows, self._conditions(rows)
        rows, failed = self._ask("variant_writer", message, parse, "variant writer")
        self._checked("AI", f"the variants writer wrote {rows.count} variants " + ("in Python" if mode == "python" else "by hand"))
        if not failed:
            return rows
        kept = rows.without(failed)
        dropped = "\n".join(f"- {rows.shown(k)}: {why}" for k, why in sorted(failed.items()))
        more = MORE_ASK.format(dropped=dropped, left=kept.count, how=MORE_HOW[rows.source])
        emit("variant_writer", "more", f"{len(failed)} of {rows.count} variants failed a condition and were left out")

        def parse_again(text: str):
            try:
                again = parse_more(text, kept)
            except VariantsProblem as problem:
                raise ReplyError(str(problem))
            return None if again is None else (again, self._conditions(again))
        try:
            answer = self._ask("variant_writer", f"Add variants, or keep those left.\n\n{self._plan_block()}\n\n{more}",
                               parse_again, "variant writer")
        except _StepFailed as failed_again:
            self._fail("variant writer", [str(failed_again)])
            answer = None
        if answer is not None:
            again, failed_now = answer
            if failed_now and len(failed_now) < again.count:
                kept = again.without(failed_now)   # left out again, said again; no more asking
            elif not failed_now:
                kept = again
        self._rows_dropped(kept)
        return kept

    def _conditions(self, rows) -> dict:
        """
        Every condition on every row, in one render: row number -> why it is left out ({} when all pass, or when
        the engine can't say). A condition no row computes, or every row failing, is the writer's to change.
        """
        try:
            data, error = self.client.render(check_xml(conditions_code(rows), variant_checks.REPORT, variant_checks.MARKER))
        except Exception:  # noqa: BLE001 - no engine, or a test double without render: the core's checks say the rest
            return {}
        if error is not None:
            if "timeout" in error.lower():
                return {}
            raise ReplyError(f"The engine couldn't read the variants: {_cut(error, 400)}")
        check = read_conditions((data or {}).get("questionrender", ""), rows)
        if check.problem:
            raise ReplyError(check.problem)
        if check.ran:
            self._checked("code", f"the engine computed the variants' {len(rows.conditions)} conditions on all {rows.count} rows")
        return check.failed

    def _collided_rows(self, core: Core, collided: dict) -> None:
        """
        Rows on which a named mistake equals another answer, left out of the core being checked and of the list
        (VariantRows.without: the question's comment says which and why). Only on the build's own core: a candidate
        is checked before it is kept, and the finished question's check leaves such rows out anyway (_rows_left_out).
        """
        if core is not self.core or len(collided) >= core.rows.count:
            return
        kept = core.rows.without(collided)
        emit("maxima", "rows_collided", f"{len(collided)} variants left out: a named mistake equals another answer there")
        self.rows = core.rows = kept
        core.variables = kept.attach(core.variables)
        self._rows_dropped(kept)

    def _rows_dropped(self, rows) -> None:
        """The rows code left out, in the review (the question's comment says it too: VariantRows.block)."""
        self.notes = [note for note in self.notes if not note.startswith(f"{VARIANTS_NOTE} left out")]
        if rows.dropped:
            self.notes.append(_cut(f"{VARIANTS_NOTE} left out by code, each with its reason: "
                                   + "; ".join(rows.dropped) + f". {rows.count} variants are left.", SEEDS_NOTE_SHOWN))

    def _reread_variants(self, value_fixes: list) -> list:
        """
        What the text author found on the values, put to the variants writer (the values are its): the list
        changed (same names) and given to the core, or kept with its reason. What still goes to the Maxima author.
        """
        mode = self.rows.source
        message = ("Write the variants.\n\n" + self._plan_block() + "\n\n" + (PYTHON_ASK if mode == "python" else LIST_ASK)
                   + "\n\nYOUR VARIANTS SO FAR: " + self.rows.header().splitlines()[0]
                   + "\n\n" + REREAD_ASK.format(found=_join(value_fixes)))
        emit("variant_writer", "reread", "looking at its variants again, with what the text author found...")
        names = self.rows.names

        def parse(text: str):
            keep = re.match(r"^\s*KEEP\b\s*:?\s*(.*)", text or "", re.S)
            if keep:
                return keep.group(1).strip()[:300] or "(no reason given)"
            try:
                rows = parse_written(text, mode)
            except VariantsProblem as problem:
                raise ReplyError(str(problem))
            if rows.names != names:
                raise ReplyError(f"Keep the same names, {', '.join(names)}: the question computes from them.")
            return rows, self._conditions(rows)
        try:
            answer = self._ask("variant_writer", message, parse, "variant writer")
        except _StepFailed as failed:
            self._fail("variant writer", [str(failed)])
            return value_fixes
        if isinstance(answer, str):
            self.notes.append(f"{VARIANTS_NOTE}: the text author found on the values: {_cut('; '.join(value_fixes), 400)}. "
                              f"The variants writer kept its variants ({answer}).")
            return []
        rows, failed = answer
        if failed:
            rows = rows.without(failed)
            self._rows_dropped(rows)
        self.rows = rows
        self.core.rows = rows
        self.core.variables = rows.attach(self.core.variables)
        self.checked_core = None
        return []

    def _given_rows(self, core: Core) -> Core:
        """
        The core with the list given to it (self.rows), its header first in its variables. With a list the core
        draws nothing and leaves the list's names alone: code holds it to that (variant_rows.given_problem), as the
        Maxima author's free retry.
        """
        if self.rows is None:
            return core
        problem = given_problem(core.variables, self.rows)
        if problem:
            raise ReplyError(problem)
        core.rows = self.rows
        core.variables = self.rows.attach(core.variables)
        return core

    def _row_problems(self, core: Core) -> list:
        """
        Every row in one render: the question variables computed on each (draw k is row k). The rows that
        break them, named, for the Maxima author; [] when all compute, or when the engine can't say.
        """
        if core.rows is None:
            return []
        rows = core.rows
        code = variant_checks.check_code(rows.expand(core.variables), {}, [], rows=rows.count, shown=rows.names)
        try:
            data, error = self.client.render(check_xml(code, variant_checks.REPORT, variant_checks.MARKER))
        except Exception:  # noqa: BLE001 - no engine, or a test double without render: the core's checks say the rest
            return []
        if error is not None:
            return [] if "timeout" in error.lower() else [
                f"The engine couldn't compute the question variables on the rows: {_cut(error, 400)}"]
        check = variant_checks.read_report((data or {}).get("questionrender", ""), [], {},
                                           rows.expand(core.variables), shown=rows.names)
        if not check.ran:
            return []
        self._checked("code", f"the engine computed the question variables on all {rows.count} rows")
        if not check.broken:
            return []
        shown = "; ".join(f"row {k}: " + ", ".join(f"{n} = {v}" for n, v in zip(rows.names, rows.rows[k - 1]))
                          for k in check.broken[:3])
        # These rows meet every stated condition, so the Maxima is at fault, not the row: never left out here.
        return [f"The question variables can't be computed on {len(check.broken)} of {rows.count} variants ({_cut(shown, 300)}). "
                "The variants are given and meet their conditions: make the variables work on every one."]

    def _rows_left_out(self, rows, checked_xml: str) -> None:
        """
        The rows the shared engine check left undeployed (on them a named mistake equals another answer:
        agents/authoring_loop.py, check_with_engine), said in the review, as Michele asked that any leaving out
        be explicit (2026-12-02). Whether to drop such rows at all is his open question.
        """
        self.notes = [note for note in self.notes if not note.startswith(ROWS_NOTE)]
        deployed = set(_DEPLOYED_SEED.findall(checked_xml or ""))
        left = [seed for seed in rows.seeds() if seed not in deployed]
        if left and deployed:
            self.notes.append(f"{ROWS_NOTE}: {len(rows.seeds()) - len(left)} of {rows.count} rows deployed; rows "
                              f"{', '.join(left[:20])} left out by the engine check (a named mistake equals another "
                              "answer on them).")

    # --- The variants designer (the block's `variants` setting; agents/variant_checks.py) ----------------

    def _variants_on(self) -> bool:
        """The block's `variants` setting, with the sheet off: the sheet writes its conditions itself."""
        return bool(self.settings.get("variants")) and not self.settings.get("sheet")

    def _design_variants(self, found: Optional[list] = None) -> str:
        """
        The variants designer's lines (self.variant_lines): written from the plan at the start, or looked at
        again with what the text author `found` on the drawn values. '' when it gave its lines, changed or
        not; its reason when it replied KEEP.
        """
        parts = [self._plan_block()]
        if found:
            parts.append(f"YOUR LINES SO FAR:\n{variant_lines_block(self.variant_lines)}")
            parts.append(f"{VARIANTS_REVIEW}\n{_join(found)}")
            counts = variant_checks.counts_text(self.variant_check, self.variant_lines) if self.variant_check else ""
            if counts:
                parts.append(counts)
        message = ("Look at your lines again." if found else "Write the lines.") + "\n\n" + "\n\n".join(parts)
        emit("variants", "lines", "looking at its lines again, with what the text author found..." if found
             else "deciding which draws make a fair exercise...")

        def parse(text: str):
            keep = re.match(r"^\s*KEEP\b\s*:?\s*(.*)", text or "", re.S)
            if found and keep:
                return keep.group(1).strip()[:300] or "(no reason given)"
            return parse_variants(text)
        result = self._ask("variants", message, parse, "variants")
        if isinstance(result, str):
            return result
        self.variant_lines = result
        self._checked("AI", "the variants designer wrote which draws make a fair exercise")
        return ""

    def _variant_problems(self, core: Core) -> list:
        """
        The designer's lines on many draws (agents/variant_checks.py), each by the core's CHECKS line: [] when
        they hold, or when the engine can't say. A VARIES line's counts are kept for the designer.
        """
        if not self.variant_lines or not self._variants_on():
            return []
        self.variant_check = None   # a check that can't run on this core leaves no counts of an earlier one
        numbers = sorted(line.number for line in self.variant_lines)
        if sorted(core.checks) != numbers:
            return [f"CHECKS has lines {', '.join(map(str, sorted(core.checks))) or 'none'}; THE VARIANTS has lines "
                    f"{', '.join(map(str, numbers))}: one CHECKS line for each, on the question variables."]
        # With rows (the variant_lists tool) the lines are checked on every row, once each; otherwise on
        # many draws, which a question drawing through stack_seed can't give in one render.
        rows = core.rows
        variables = rows.expand(core.variables) if rows else core.variables
        if rows is None and variant_checks.uses_the_seed(core.variables):
            return []
        code = variant_checks.check_code(variables, core.checks, self.variant_lines,
                                         rows=rows.count if rows else 0, shown=rows.names if rows else None)
        try:
            data, error = self.client.render(check_xml(code, variant_checks.REPORT, variant_checks.MARKER))
        except Exception:  # noqa: BLE001 - no engine, or a test double without render: the core's checks say the rest
            return []
        if error is not None:
            # A timeout says nothing about the lines; anything else is a CHECKS line, in the engine's words.
            return [] if "timeout" in error.lower() else [
                f"The engine couldn't compute the CHECKS lines on the question variables: {_cut(error, 400)}"]
        check = variant_checks.read_report((data or {}).get("questionrender", ""), self.variant_lines,
                                           core.checks, variables, shown=rows.names if rows else None)
        if not check.ran:
            return []
        self.variant_check = check
        self._checked("code", f"the engine computed the variants designer's lines on {check.draws} draws")
        emit("maxima", "variants_checked", f"the designer's lines on {check.draws} draws: "
                                           + (check.problems[0][:160] if check.problems else "every one holds"))
        return check.problems

    def _variants_answer(self, value_fixes: list) -> list:
        """
        What the text author found on the drawn values, put to the designer first (it owns which draws are
        fair): what still goes to the Maxima author, [] when the designer kept its lines and code's counts on
        many draws show every outcome varies. A KEEP the counts don't back goes on to the Maxima author.
        """
        try:
            kept = self._design_variants(value_fixes)
        except _StepFailed as failed:
            self._fail("variants", [str(failed)])
            return value_fixes
        if not kept:
            return value_fixes
        if variant_checks.every_outcome_varies(self.variant_check, self.variant_lines):
            self.notes.append(f"The text author found on the drawn values: {'; '.join(value_fixes)[:500]}. The variants "
                              f"designer kept its lines ({kept}); code's counts show every outcome varies.")
            return []
        self.notes.append(f"The variants designer kept its lines against the text author ({kept}), but no count "
                          "shows the outcomes vary: the Maxima author was asked anyway.")
        return value_fixes

    # --- The phases ----------------------------------------------------------------------------------

    def core_phase(self) -> Optional[str]:
        """The core, until the checks and the text author agree; its checked xml, or None."""
        maxima_todo, writer_todo = [], []
        solver_done = False
        last_todo = {}   # agent -> what it was asked to fix last round, to see it stuck (2026-11-03)
        if self.desk is not None:
            self._prepare_docs()
        if self._lists_on() and self.mode is None:
            self._choose_mode()
        if self._variants_on() and self.variant_lines is None:
            try:
                self._design_variants()
            except _StepFailed as failed:
                self._fail("variants", [str(failed)])
                self.notes.append("The variants designer's reply didn't read: the Maxima author drew without its lines.")
        for core_round in range(1, self.settings["core_rounds"] + 1):
            self.round += 1
            emit("pipeline", "round_start", f"=== Small steps, the core: round {self.round} ===", header=True)
            if self.desk is not None and (maxima_todo or writer_todo):
                self._round_docs(" ".join(maxima_todo + writer_todo))   # the round's one lookup, for both authors
            for agent, todo in (("maxima", maxima_todo), ("writer", writer_todo)):
                key = " ".join(todo)[:300]
                if key and last_todo.get(agent) == key:
                    self._up(agent, f"the same problem two core rounds running: {key[:160]}")
                last_todo[agent] = key
            try:
                if self.core is None or maxima_todo:
                    core = self._core_by_candidates(maxima_todo)
                    if core is not None:
                        self.core = core
                    maxima_todo = []
                if not self.text or writer_todo:
                    self._writer_text(writer_todo)
                    writer_todo = []
                if need_problems(self.needs, self.core.variables):
                    self._maxima_add(self.needs)
                    self.core.variables, self.added = self._variables(), ""
            except _AnswerNeeded as needed:
                self._fail("writer text", [str(needed)])
                writer_todo = [str(needed)]
                continue
            except _StepFailed as failed:
                self._fail("core", [str(failed)])
                maxima_todo = maxima_todo or ([str(failed)] if "maxima" in str(failed) else [])
                writer_todo = writer_todo or ([str(failed)] if "writer" in str(failed) else [])
                continue
            finally:
                self.rung = {agent: 0 for agent in self.rung}   # back down after the round
            self._fix_names_in_core()
            writer_problems, maxima_problems = [], []
            observed, problems, _observations, _table = self._engine_with_decimals(
                self.core, lambda: self._local_problems(self._fields(final=False), final=False))
            if not problems and observed is not None and self.core is not self.checked_core:
                problems = self._mistake_collisions(observed, self.core) or self._variant_problems(self.core)
            problems = _with_advice(problems)
            for problem in problems:
                if _owner(problem)[0] == "writer":
                    writer_problems.append(_for_writer(problem))
                else:
                    maxima_problems.append(problem)
            if problems:
                self._fail("maxima core" if maxima_problems else "writer text", problems)
                maxima_todo, writer_todo = maxima_problems, writer_problems
                continue
            try:
                ok, fixes, needs, value_fixes = self._writer_read(observed)
            except _StepFailed as failed:
                ok, fixes, needs, value_fixes = False, [str(failed)], [], []
            if not ok and value_fixes and self.rows is not None:
                # The values are the variants writer's: it changes them, or keeps them and says why.
                before = self.rows
                value_fixes = self._reread_variants(value_fixes)
                if self.rows is not before and not fixes and not needs:
                    continue   # the new list is checked from the top of the next round
                ok = not value_fixes and not fixes and not needs
            if not ok and value_fixes and self.variant_lines:
                # The drawn values are the designer's to judge first: it changes its lines, or keeps them when
                # code's counts on many draws answer the reader (three variants read: two of a yes/no agree).
                value_fixes = self._variants_answer(value_fixes)
                ok = not value_fixes and not fixes and not needs
            if not ok and value_fixes and self.sheet is not None:
                # With the sheet, variants that are only alike are a note for the review, not a condition:
                # a condition can't ask draws to differ (the trial of 2026-11-03, B18: "variants 1 and 3 are
                # alike" became one that kept out every draw). Code's own repeat check still holds.
                alike = [fix for fix in value_fixes if re.search(r"\b(alike|same|identical|repeat)", fix, re.I)]
                self.notes += [f"The text author found variants alike: {fix}" for fix in alike]
                value_fixes = [fix for fix in value_fixes if fix not in alike]
                ok = not value_fixes and not fixes and not needs
            if not ok:
                self.needs += needs
                if fixes:
                    self._fail("writer text", [f"The text author's reading: {fix}" for fix in fixes])
                if value_fixes:
                    # The drawn values are the Maxima author's (bench, 2026-11-02: degenerate variants sent to
                    # the text author, who can't change them, cost whole builds).
                    self._fail("maxima core", [f"The text author's reading, on the drawn values: {fix}" for fix in value_fixes])
                    maxima_todo = [f"The text author read the question on a few variants: {fix}" for fix in value_fixes]
                    if self.rows is None:
                        maxima_todo.append(SHEET_EXCLUDE if self.sheet is not None else EXCLUDE_DRAWS)
                writer_todo = fixes
                if needs:
                    try:
                        self._maxima_add(needs)
                        self.core.variables, self.added = self._variables(), ""
                    except _AnswerNeeded as needed:
                        writer_todo = writer_todo + [str(needed)]
                    except _StepFailed as failed:
                        maxima_todo = [str(failed)]
                continue
            if not solver_done:
                solver_done = True
                disagreement = self._solve(observed)
                if disagreement:
                    try:
                        core = (self._sheet_core([disagreement]) if self.settings.get("sheet")
                                else self._maxima_core([disagreement]))
                    except _StepFailed:
                        core = None
                    if core is not None:
                        self.core = core
                        self._fail("maxima core", [disagreement])
                        continue
                    self.notes.append("A blind student answered the first variant differently; the Maxima "
                                      "author kept its model answer. Worth a look in the review.")
            if self._mistakes_on():
                # The named mistakes computed a second time from their descriptions (the mistake_check tool,
                # agents/mistake_check.py, 2026-11-05): each round that gets this far, so a fixed core is
                # checked again. Its disagreement goes back as the solver's does: KEEP, or the core fixed.
                differ = self._mistake_disagreement(observed)
                disagreement = disagreement_message(differ)
                if differ and core_round == self.settings["core_rounds"]:
                    # No round left to check a fixed core: a check is never what ends the build. The note
                    # shows the disagreements only: "reply only KEEP" is for the model, not the person.
                    self.notes.append("A second computation of the named mistakes, from their descriptions alone, "
                                      "disagreed in the core's last round. Worth a look in the review:\n"
                                      + disagreement_lines(differ))
                elif differ:
                    try:
                        core = (self._sheet_core([disagreement]) if self.settings.get("sheet")
                                else self._maxima_core([disagreement]))
                    except _StepFailed:
                        core = None
                    if core is not None:
                        self.core = core
                        self._fail("maxima core", [disagreement])
                        continue
                    self.notes.append("A second computation of the named mistakes, from their descriptions alone, "
                                      "disagreed; the Maxima author kept them. Worth a look in the review.")
            emit("pipeline", "core_done", "the core is fixed: the variables, the model answers and the question text")
            return observed
        return None

    def rest_phase(self) -> None:
        """The grading, the feedback and the worked solution, at the same time where they can be."""
        emit("pipeline", "phase_start", "=== Small steps: the grading, the feedback and the worked solution ===", header=True)
        answers = self.core.answers

        def piece(step: str, future, fallback):
            """A step's result; a reply that didn't read twice is a failure the check round sends back."""
            try:
                return future.result()
            except _StepFailed as failed:
                self._fail(step, [str(failed)])
                return fallback

        with ThreadPoolExecutor(max_workers=max(2, len(answers) + 1)) as pool:
            solution = pool.submit(contextvars.copy_context().run, self._writer_solution, [])
            gradings = {a.name: pool.submit(contextvars.copy_context().run, self._maxima_grading, a, [])
                        for a in answers}
            feedbacks = {}
            for answer in answers:
                # A grading that didn't come is checked as the plainest one, and sent back by the check.
                self.gradings[answer.name] = piece(f"maxima grading {answer.name}", gradings[answer.name],
                                                   Grading(input=answer.name, test="AlgEquiv"))
                feedbacks[answer.name] = pool.submit(contextvars.copy_context().run, self._writer_feedback,
                                                     answer, self.gradings[answer.name], [])
            for answer in answers:
                self.feedback[answer.name] = piece(f"writer feedback {answer.name}", feedbacks[answer.name], {})
            self.solution = piece("writer solution", solution, "")
        if need_problems(self.needs, self._variables()):
            try:
                self._maxima_add(self.needs)
            except _StepFailed as failed:
                self._fail("maxima additions", [str(failed)])

    def _redo(self, step: str, todo: list) -> None:
        """Send failures back to the step that owns them."""
        by_name = {a.name: a for a in self.core.answers}
        if step == "maxima core":
            core = self._core_by_candidates(todo)
            if core is not None:
                self.core = core
        elif step.startswith("maxima grading "):
            answer = by_name[step.rsplit(" ", 1)[1]]
            before = feedback_slots(answer, self.core.mistakes_of(answer.name), self.gradings[answer.name])
            self.gradings[answer.name] = self._maxima_grading(answer, todo)
            if feedback_slots(answer, self.core.mistakes_of(answer.name), self.gradings[answer.name]) != before:
                self.feedback[answer.name] = self._writer_feedback(answer, self.gradings[answer.name], [])
        elif step == "maxima additions":
            self._maxima_add(self.needs, fix="\n".join(todo))
        elif step == "writer text":
            self._writer_text(todo)
        elif step.startswith("writer feedback "):
            answer = by_name[step.rsplit(" ", 1)[1]]
            self.feedback[answer.name] = self._writer_feedback(answer, self.gradings[answer.name], todo)
        elif step == "writer solution":
            self.solution = self._writer_solution(todo)
        if need_problems(self.needs, self._variables()):
            self._maxima_add(self.needs)

    def check_phase(self) -> BuildResult:
        """STACK's check on the whole question, failures back to their owners, at most `check_rounds` times."""
        previous_problems = None
        told_draws = None   # what the choose_seeds tool last told the Maxima author about the draws
        mistake_cases = set()
        fields_text, xml, observations, table = "", None, [], ""
        for check_round in range(1, self.settings["check_rounds"] + 1):
            self.round += 1
            emit("pipeline", "round_start", f"=== Small steps, the check: round {self.round} ===", header=True)
            def build() -> tuple:
                nonlocal fields_text
                fields_text = self._fields(final=True)
                return self._local_problems(fields_text, final=True)
            self.seed_problems, self.seed_grading, self.seed_report = [], [], []
            last = check_round == self.settings["check_rounds"]
            # On the last round, failing draws are left out by code as a last resort (_choose_seeds).
            self.seed_last, self.seed_todo = last, ""
            xml, problems, observations, table = self._engine_with_decimals(self.core, build, choose=self._seeds_on(),
                                                                         every_row=True)
            if self.seed_todo:
                # The todo code put in the question text goes into the fields stored with it too.
                fields_text = fields_with_todo(fields_text, self.seed_todo)
            mistake_cases = {str(number) for number, kind, _input in self.qtest_cases if kind == "mistake"}
            # A named mistake not ending on its own node is the grading's to fix while rounds remain;
            # on the last round it goes to the review, as any other observation.
            mine = [o for o in observations if o.testcase in mistake_cases]
            # Too few good variants (the choose_seeds tool) is the Maxima author's to fix while rounds remain;
            # on the last round it goes to the review the same way, and the question keeps the check's seeds.
            seed_problems = [] if last else self.seed_problems
            # Told once and the same again: the choice is the same every time, so telling it twice only stops
            # the build as stuck (no rung to climb), where the check's own verdict is what counts (the review of
            # 2026-11-05: a question the engine passed in round 1 ended as stuck_error).
            if seed_problems and seed_problems == told_draws:
                seed_problems = []
            told_draws = self.seed_problems
            # The right answer marked wrong on too many draws (seed_choice.RIGHT_ANSWER_SHARE) is never a pass,
            # on the last round too: deploying the draws where it happens to work would hide it (B5).
            grading = list(self.seed_grading)
            if not problems and not seed_problems and not grading and (not mine or last):
                if self.seed_report:
                    self.notes.append("Code found too few good variants to deploy, so none are: "
                                      + " ".join(self.seed_report))
                seeds = len(_DEPLOYED_SEED.findall(xml or "")) or 1
                self._checked("code", f"the engine ran every test case on {seeds} variant{'s' if seeds != 1 else ''} and read the question, "
                                      "the worked solution and every feedback branch the tests reach")
                return self._result(True, "passed", fields_text, xml, observations, table)
            if not problems:
                problems = [f"The named mistake on {o.prt_name} doesn't end on its own node: {o.describe()}" for o in mine]
            problems = problems + [line for line in grading if line not in problems]   # each names its PRT: to its grading
            owners = {}
            for problem in _with_advice(problems):
                owner = _owner(problem)
                if owner[0]:
                    step = owner[0] + " " + owner[1]
                    owners.setdefault(step, []).append(problem)
            if seed_problems:
                # The draws are the core's (the question variables), whatever test case the counts name: to the
                # Maxima author with the one way of excluding draws that always works.
                seed_problems = seed_problems + [SHEET_EXCLUDE if self.sheet is not None else EXCLUDE_DRAWS]
                owners.setdefault("maxima core", []).extend(seed_problems)
                problems = problems + seed_problems
            boosted = []
            if problems == previous_problems:
                # The same failure twice running: the steps it belongs to go up a model for one more try
                # (2026-11-03); only with no rung left does the build stop.
                stuck_agents = sorted({step.split()[0] for step in owners} or {"maxima"})
                boosted = [agent for agent in stuck_agents
                           if self._up(agent, f"the same failure twice: {problems[0]}") is not None]
                if not boosted:
                    self._fail("check", problems + ["[STOPPED: the same failure twice running; a person should look.]"])
                    return self._result(False, "stuck_error", fields_text, xml, observations, table)
            previous_problems = problems
            if not owners:
                diagnosis = self._diagnose(problems, fields_text)
                owners = {diagnosis[0]: diagnosis[1]} if diagnosis else {"maxima core": problems}
            for step, step_problems in owners.items():
                self._fail(step, step_problems)
            if last:
                break
            try:
                for step, step_problems in owners.items():
                    todo = step_problems if len(owners) > 1 else problems
                    self._redo(step, [_for_writer(t) for t in todo] if step.startswith("writer") else todo)
            except _StepFailed as failed:
                self._fail("check", [str(failed)])
            finally:
                for agent in boosted:
                    self.rung[agent] = 0   # back down after the round it was stuck on
        return self._result(False, "author_failed", fields_text, xml, observations, table)

    def _checked(self, who: str, what: str) -> None:
        """One line of the review record (self.checked), once: the latest wording of a repeated check wins."""
        lines = self.checked[who]
        head = what.split(" on ")[0]
        self.checked[who] = [line for line in lines if line.split(" on ")[0] != head] + [what]

    def _result(self, passed: bool, reason: str, fields_text: str, xml: Optional[str], observations: list,
                table: str) -> BuildResult:
        deviations = [self.core.deviations.strip()] if self.core and self.core.deviations.strip() else []
        deviations += self.name_fixes + self.notes
        if passed:
            deviations.append("Checked by code and the engine: " + "; ".join(self.checked["code"] or ["nothing"])
                              + ". By AI: " + "; ".join(self.checked["AI"] or ["nothing"])
                              + ". By a person: not yet; passing checks are not a person's approval.")
        probes = ""
        if passed and table:
            unreached = unreached_routes(xml, set())
            probes = table + ("\n\nRoutes no test case reaches (nobody has seen them work):\n" + "\n".join(unreached)
                              if unreached else "")
        if not passed:
            emit("pipeline", "stopped", f"Small steps could not produce a draft that passes the STACK API ({reason}).")
        elif xml and not self._seeds_on():
            # The variants just tested become the ones students get, as in ours (issue #60): without the
            # choose_seeds tool nothing else deploys them, and Moodle would hand out draws nobody checked.
            from agents.seed_choice import deploy_checked_seeds
            xml = deploy_checked_seeds(xml, self.client)
        return BuildResult(
            succeeded=passed, final_xml=xml, final_fields=fields_text or None, stopped_reason=reason,
            rounds_used=self.round,
            # The reference desk's calls and the sheets it read count with the build's own.
            responses=self.responses + (self.desk.responses if self.desk else []),
            selected_references=self.references + (self.desk.pages if self.desk else []),
            deviations="\n".join(d for d in deviations if d), round_failures=self.failures,
            observations=observations, probes=probes, warnings=list(self.warnings) if passed else [],
        )


def _constant_of_integration(variables: str, name: str) -> str:
    """
    `+c` (or `+C`) at the end of a model answer's definition, `c` not a question variable: an
    antiderivative, which only the Int test grades right (bench, 2026-11-02, B2: `%e^(3*x)/3+c` scored 0
    under AlgEquiv and a flag). "" if none.
    """
    definition = re.search(rf"^\s*{re.escape(name)}\s*:(?!=)(.*?);?\s*$", variables or "", re.M)
    constant = re.search(r"[+]\s*([cC])\s*$", definition.group(1).strip().rstrip(";")) if definition else None
    if not constant or constant.group(1) in defined_names(variables):
        return ""
    return f"+{constant.group(1)}"


def _integration_variable(variables: str, name: str, constant: str) -> str:
    """The one free letter of an antiderivative's definition (`x` in `a*x^3/3+c`), or "" when not just one."""
    definition = re.search(rf"^\s*{re.escape(name)}\s*:(?!=)(.*?);?\s*$", variables or "", re.M)
    letters = set(re.findall(r"(?<![%\w])([A-Za-z])(?![\w(])", definition.group(1))) if definition else set()
    letters -= defined_names(variables) | {constant.lstrip("+")}
    return letters.pop() if len(letters) == 1 else ""


# An input refusing a decimal model answer, as the core check and the test cases say it.
_FLOAT_REFUSED = re.compile(r"(?:refuses\s+|input\s+')(ans\d+)'?[^\n]{0,160}?floating point", re.I)


_FORBIDDEN_WORD = re.compile(r"input '(ans\d+)': entered '[^']*' \(status: Invalid, errors: Forbidden variable or "
                             r"constant: (?:<[^>]*>)?([A-Za-z]\w*)")


def _forbidden_words(problems: list) -> set:
    return {match.groups() for problem in problems for match in _FORBIDDEN_WORD.finditer(problem)}


def _float_refusals(problems: list) -> set:
    return {match.group(1) for problem in problems for match in _FLOAT_REFUSED.finditer(problem)}


def _settings_renamed(text: str, needs: list) -> tuple:
    """
    (text, needs, fixes): a variable asked for under the name of one of Maxima's settings (`simp`), which the
    additions would refuse every time, renamed `simp_shown` in the NEED and in the text (held-out measure 2,
    2026-11-03, B70: stuck three rounds on it).
    """
    from agents.maxima_tidy import SETTINGS
    fixes = []
    for need in needs:
        if need.name in SETTINGS:
            new = f"{need.name}_shown"
            text = re.sub(rf"\{{@\s*{need.name}\s*@\}}", "{@" + new + "@}", text)
            fixes.append(f"`{need.name}`, one of Maxima's settings, asked for as `{new}`")
            need.name = new
    return text, needs, fixes


def _flagged(grading: Grading, mistakes: list) -> Grading:
    """
    The grading as its PRT is written: each flag a node tests made true or false (_flags_true_or_false).
    Only there: the Maxima author always sees its own text (held-out measure 2, 2026-11-03, B75: shown the
    wrapped form, it copied it, and `is(is(is(...)))` with no `= true` failed every round).
    """
    from dataclasses import replace
    flags = {"ok", grading.follow} | {f"is_{m.name}" for m in mistakes}
    return replace(grading, feedback_variables=_flags_true_or_false(grading.feedback_variables, flags))


def _flags_true_or_false(code: str, flags: set) -> str:
    r"""
    Each flag a PRT node tests (`ok`, `is_m1_1`, the FOLLOW flag) made true or false on every answer:
    `ok: is(is(...) = true)`. `is(equal(...))` gives `unknown` on a symbol, and a node testing `unknown`
    errors (ATAlgEquiv_SA_not_logic), so the mistake or the right answer never reaches its node
    (GLM-5.3 Flash loops, 2026-11-03: B15, B26, B34). Unknown counts as false: the answer isn't shown right.
    The inner `is` evaluates a comparison first: `is((3 > 0) = true)` is false, `is(is(3 > 0) = true)` true
    (checked on the engine the same evening, after the first form broke every flag written as a comparison).
    Whole statements, however many lines they take (B51: a two-line `ok:` cut in half by the first form).
    """
    out, at = [], 0
    for start, name, end in _statements(code or ""):
        if name in flags:
            head, expression = re.match(r"(\s*\w+\s*:(?!=)\s*)(.*)$", code[start:end], re.S).groups()
            expression = expression.strip()
            if expression and not expression.startswith("is(is("):
                out.append(code[at:start] + f"{head}is(is({expression}) = true)")
                at = end
    out.append(code[at:])
    return "".join(out)


def _statements(code: str) -> list:
    """[(start, name, end)] of each `name: ...` statement outside strings and comments, up to its `;` or `$`."""
    found, i, start, depth, quoted = [], 0, 0, 0, False
    while i < len(code):
        if not quoted and code.startswith("/*", i):
            close = code.find("*/", i + 2)
            i = len(code) if close < 0 else close + 2
            continue
        ch = code[i]
        if quoted:
            if ch == "\\":
                i += 2
                continue
            quoted = ch != '"'
        elif ch == '"':
            quoted = True
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch in ";$" and depth == 0:
            found += _statement(code, start, i)
            start = i + 1
        i += 1
    if code[start:].strip():
        found += _statement(code, start, len(code.rstrip()))
    return found


def _statement(code: str, start: int, end: int) -> list:
    """[(start, name, end)] for code[start:end] when it is `name: ...` once its leading comments are skipped."""
    lead = re.match(r"(?:\s*/\*.*?\*/)*\s*", code[start:end], re.S).end()
    match = re.match(r"([A-Za-z_]\w*)\s*:(?!=)", code[start + lead:end])
    return [(start + lead, match.group(1), end)] if match else []


def _definitions(code: str) -> dict:
    """name -> its expression, spaces out, for each one-line `name: expression;` in `code`."""
    return {name: re.sub(r"\s+", "", value)
            for name, value in re.findall(r"(?m)^\s*([A-Za-z%_]\w*)\s*:(?!=)\s*(.+?)\s*;?\s*$", code or "")}


def _solver_view(data: dict, answers: list) -> tuple:
    """
    (what the blind solver reads of one rendered variant, {choice box: {place: what the option shows}},
    {choice box: the teacher's option's place}). A radio or dropdown box is shown with its options,
    numbered by their place on the page as STACK numbers them (the render's questioninputs; on the
    local 4.13, 1 for the first, 2026-11-04), and the solver answers with the number. The teacher's
    place is the render's sample solution for the box, the same numbering, shuffled or not.
    """
    text = data.get("questionrender", "")
    options, teacher = {}, {}
    for answer in answers:
        if answer.type not in ("radio", "dropdown"):
            continue
        detail = (data.get("questioninputs") or {}).get(answer.name) or {}
        config = detail.get("configuration") or {}
        shown = {str(key): _as_text(str(label)).strip() for key, label in (config.get("options") or {}).items() if key}
        sample = detail.get("samplesolution")
        place = str(next(iter(sample.values()), "")) if isinstance(sample, dict) else str(sample or "")
        if not shown or place not in shown:
            continue
        options[answer.name], teacher[answer.name] = shown, place
        listing = "; ".join(f"{key} = {label}" for key, label in shown.items())
        text = text.replace(f"[[input:{answer.name}]]",
                            f"[[input:{answer.name}]] (a choice: answer with the number of the option you pick: {listing})")
    return _for_reader(_as_text(text)), options, teacher


# A brace group that only groups: not an argument (after a command, `^`, `_` or another group), not `\{`.
_GROUPING = re.compile(r"(?<![\\\w^_}])\{([^{}]*)\}")


def _for_reader(rendered: str) -> str:
    r"""
    The render as a reader sees it, without the braces that only group: STACK wraps each value it puts in
    (`A = {\left[ -4 , 1 \right]}`), and those print nothing. Read raw, they were taken for braces on the
    page (GLM-5.3 Flash loops, 2026-11-03: B52, B53, a text round each, three times). `\frac{a}{b}`, `x^{2}`
    and `\{1, 2\}` stay as they are.
    """
    text, previous = rendered or "", None
    while text != previous:
        previous, text = text, _GROUPING.sub(r"\1", text)
    return text


def _cut(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + " [...]"


def _on_seed_all(xml: str) -> str:
    """The question with the check's variants deployed (the ones the engine checked)."""
    from agents.stack_api_client import explicit_specificfeedback, with_check_seeds
    return with_check_seeds(explicit_specificfeedback(xml))


def _grade(xml: str, client, answers: dict) -> Optional[dict]:
    """prt -> score (None when it didn't run) for `answers` on the question's one variant; None when the engine can't say."""
    from xml.sax.saxutils import escape

    from agents.question_model import parse_question_xml
    from agents.review_checks import _CASE, _QTEST_BLOCK
    from agents.stack_api_client import _as_dict, _as_float
    try:
        model = parse_question_xml(xml)
        inputs = "".join(f"\n  <testinput>\n    <name>{name}</name>\n    <value>{escape(value)}</value>\n  </testinput>"
                         for name, value in answers.items())
        expected = "".join(f"\n  <expected>\n    <name>{prt.name}</name>\n    <expectedscore>0</expectedscore>"
                           f"\n    <expectedpenalty>0</expectedpenalty>\n    <expectedanswernote></expectedanswernote>\n  </expected>"
                           for prt in model.prts)
        case = f"<qtest>\n  <testcase>{_CASE}</testcase>{inputs}{expected}\n</qtest>"
        reply, error = client.test(_QTEST_BLOCK.sub("", xml).replace("</question>", case + "\n</question>", 1))
    except Exception:  # noqa: BLE001 - a check that can't run says nothing
        return None
    if error is not None or not reply or reply.get("isupgradeerror"):
        return None
    seed_result = next(iter(_as_dict(reply.get("results", {})).values()), {}) or {}
    outcome = _as_dict(seed_result.get("outcomes", {})).get(str(_CASE)) or {}
    if not outcome:
        return None
    return {prt: _as_float((result or {}).get("score")) for prt, result in _as_dict(outcome.get("outcomes", {})).items()}


_PRT = re.compile(r"prt_(ans\d+)")
_REFUSES = re.compile(r"refuses (ans\d+)")


_SIGNS_ADVICE = "write the calculation inside the braces"   # agents/display_check.py's _SIGNS


def _for_writer(problem: str) -> str:
    """
    A failure in the words the text author can act on. The signs' advice says to write the calculation
    inside the braces, which the feedback and the worked solution may (castext_problems' steps); the
    question text shows one variable each, so there it says to ask for one.
    """
    at = problem.lower().find(_SIGNS_ADVICE)
    if at >= 0 and "question text" in problem[:at].lower():
        return (problem[:at] + "Show such an expression as one variable that prints right: ask for it with a "
                "NEED line (`p | x-a, as one expression`), or put the variable in parentheses.")
    return problem


# The display check's advice lines (agents/display_check.py), after the problems they are about.
_ADVICE = (_SIGNS_ADVICE, "write each value as", "keep maths out of strings",
           "write bold as", "write it in the question's language", "put every answer box")


def _with_advice(problems: list) -> list:
    """
    The display check's advice put on each problem it is about, not left as a line of its own: alone it
    went to the text author, also when only the worked solution was wrong (GLM-5.3 Flash loops,
    2026-11-03: a writer-text step on every such round, for nothing).
    """
    advice = [p for p in problems if p.lower().startswith(_ADVICE)]
    shown = [p for p in problems if p.startswith("Variant ")]
    if not advice or not shown:
        return problems
    return [f"{p} {' '.join(advice)}" if p.startswith("Variant ") else p for p in problems if p not in advice]


def _owner(problem: str) -> tuple:
    """
    (agent, step) a failure belongs to, read from the engine's or the check's own words; ("", "")
    when the code can't tell (the diagnostician then says).
    """
    low = problem.lower()
    if low.startswith(_SIGNS_ADVICE):
        return "writer", "text"
    if "question variables" in low or "questionvariables" in low or "question note" in low:
        return "maxima", "core"
    if "was asked for and isn't defined" in low:
        return "maxima", "additions"
    if "worked solution" in low or "general feedback" in low or "generalfeedback" in low or "questionsamplesolutiontext" in low:
        return "writer", "solution"
    prt = _PRT.search(problem) or _REFUSES.search(problem)
    if prt:
        name = prt.group(1)
        if "feedback" in low and "feedbackvariables" not in low and "feedback variables" not in low:
            return "writer", f"feedback {name}"
        return "maxima", f"grading {name}"
    if "question text" in low or "questiontext" in low or "questionrender" in low:
        return "writer", "text"
    if "model answers don't get full marks" in low:
        return "maxima", "core"
    return "", ""


def build_small_steps(
    plan: str,
    *,
    question_title: str,
    settings: dict,
    existing_fields: str = "",
    instruction: Optional[str] = None,
    stack_api_client: Optional[StackApiClient] = None,
    bank_root: Optional[str] = None,
    backends: Optional[dict] = None,
    suggested_sheets: Optional[list] = None,
) -> tuple:
    """
    (BuildResult, None), or (None, why) when this plan needs what the pipeline can't build yet (the
    caller then hands it to the block named by the pipeline's `otherwise`). `settings` are the
    pipeline's block settings (agents/pipelines.py): core_rounds, check_rounds, input_types.
    `backends` maps each agent to its backend; omitted, each is built from Settings.
    `suggested_sheets` are the cheat-sheets the Planner named, a hint for the docs finder.
    """
    if stack_api_client is None:
        stack_api_client = StackApiClient()
    if backends is None:
        from agents.backend_router import build_backend
        backends = {agent: build_backend(agent) for agent in AGENTS}
    build = SmallStepsBuild(plan, question_title=question_title, existing_fields=existing_fields,
                            instruction=instruction, client=stack_api_client, bank_root=bank_root,
                            settings=settings, backends=backends, suggested_sheets=suggested_sheets)
    emit("pipeline", "phase_start", "=== Build, in small steps: the Maxima author and the text author write the "
                                    "core together, then the grading, the feedback and the solution ===", header=True)
    try:
        observed = build.core_phase()
        if observed is None and build.switch_to_list():
            # Maxima's draws didn't come together: the variants are made as a list instead, and the core starts
            # again from them (Michele, 2026-12-03).
            observed = build.core_phase()
        if observed is None:
            emit("pipeline", "stopped", "Small steps: the core didn't come together in its rounds.")
            fields_text = fields(build.core, build.text) if build.core and build.text else ""
            return build._result(False, "author_failed", fields_text, None, [], ""), None
        if settings.get("stop_after_core"):
            # The bench's Maxima measure: the core was accepted, and that is all it asks.
            emit("pipeline", "stopped", "Small steps: the core came together (stop_after_core).")
            return build._result(True, "core_passed", fields(build.core, build.text), None, [], ""), None
        build.rest_phase()
        return build.check_phase(), None
    except _Unsupported as why:
        emit("pipeline", "unsupported", f"Small steps can't build this yet ({why}): the AI author builds it.")
        return None, str(why)
    except _Unreachable as error:
        emit("stack_api", "unreachable", f"UNREACHABLE: {error}")
        build.failures.append(RoundFailure(build.round, f"UNREACHABLE: {error}"))
        return build._result(False, "api_unreachable", "", None, [], ""), None
    except _StepFailed as failed:
        build._fail("build", [str(failed)])
        fields_text = ""
        if build.core is not None and build.text:
            try:
                fields_text = build._fields(final=bool(build.gradings) and len(build.gradings) == len(build.core.answers))
            except KeyError:
                fields_text = fields(build.core, build.text)
        return build._result(False, "author_failed", fields_text, None, [], ""), None
