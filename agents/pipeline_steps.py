"""
The steps on the pipeline's arrows (issue #66, Michele, 2026-11-26): the code that runs between the
assistants, and the moments the run waits for the person, in one list. The Pipeline page draws this list
(pipelines.view), and the build runs its local checks from it (authoring_loop.local_checks, Small steps'
_local_problems), so the page shows what runs, not a description that can fall behind it.

- A STEP is one piece of code with no model: a check, a mend, a call to STACK's engine, a record for the
  review, a write to the bank. Each has a name, plain words for the page, a kind (KINDS), a group (GROUPS),
  the function that does it, and, per build block, where it sits: at an assistant's box (it runs on that
  assistant's reply) or on an arrow "from>to" (it runs on what passes there).
- ORDER says which steps each build block runs, in its order. The local checks are run from the list
  (run_checks); the other steps are listed and drawn, and still called by their own code, in the order
  given here. tests/test_pipeline_steps.py fails when the build calls a step that isn't listed.
- A MOMENT is where the person comes in: the run WAITS for them (a plan to approve, a review to decide),
  or they CAN STEP IN while it runs (a note to the AI author, Stop). Each names the states of the
  conversation page it shows as (webapp/web/src/next/conversation.json) and the buttons it offers (verbs
  of next/actions.json), so the panel offers only what the page has.

A leaf module: it imports the checks it runs (so the desktop app's bundler and tools/affected_tests.py see
them), looks each function up only when it runs (so a test that replaces a check is heard), and imports
nothing of the build loop or the pipelines.
"""

from dataclasses import dataclass, field, replace
from typing import Callable, Optional

from agents import (answer_forms, answers_too_early, author_scope_check, call_arity, check_lists, forbidden_names, form_only_marks, promised_values,
                    integration_constant, matrix_feedback, silent_marks)

# What each kind of step does, as the page says it.
KINDS = {
    "mends": "mends: fixes something on its own",
    "sends_back": "sends back: stops the draft and asks the assistant again",
    "warns": "warns: the draft goes on, and the review names it",
    "calls_stack": "calls STACK: asks STACK's engine",
    "records": "records: writes down what the review reads",
    "writes": "writes: changes your bank",
}

# The groups a place's steps are shown in, in this order.
GROUPS = {
    "reply": "Reading the reply",
    "mends": "Tidying",
    "local": "Checks before STACK",
    "text": "Checks on the text",
    "engine": "STACK's engine",
    "after": "After the build",
}

# What a moment of the person's is.
MOMENT_STATES = {
    "waits": "waits for you: nothing goes on until you act",
    "step_in": "you can step in: it carries on, and you may act",
}


@dataclass
class Draft:
    """What a check reads: the fields, read once, the question before the change, and the plan."""
    fields: str
    parsed: object = None      # the fields read (author_fields.parse_author_fields)
    existing: str = ""         # the fields before the change ("" for a new question)
    topic: str = ""            # the plan or the instruction: the checks a plan may allow read it




@dataclass(frozen=True)
class Step:
    name: str
    title: str
    what: str                  # what it does, in plain words
    kind: str                  # a key of KINDS
    group: str                 # a key of GROUPS
    module: str                # where its code is
    function: str              # the function that does it
    at: dict                   # per build block, where it sits: an assistant ("author") or an arrow ("author>planner")
    # For a step run from the list: (Draft, the function to use, ours when None) -> problems. The function is the
    # person's own code when they have a copy (agents/my_code.py, issue #66 part 4).
    run: Optional[Callable] = None
    tool: str = ""             # the code tool that turns it on (agents/code_tools.py), "" when always on
    when: str = ""             # when it runs, if not always, in plain words
    can_switch_off: bool = False   # a house rule a pipeline may switch off (HOUSE_RULES below)


def _check(module, function: str, *args: str) -> Callable:
    """A check run from the list: the fields first, then the Draft's other parts it reads, by name."""
    def run(draft, fn=None):
        found = (fn or getattr(module, function))(draft.fields, *(getattr(draft, a) for a in args))
        # Ours give a list or a tuple; a person's own code must give a list (agents/my_code.py checks it), so that a
        # text isn't taken for a list of its letters.
        return list(found) if fn is None else found
    return run


_AUTHOR, _AFTER = "author", "author>planner"
_FORM, _FORM_AFTER = "form_filler", "form_filler>planner"
_MAXIMA, _WRITER, _SS_AFTER = "maxima", "writer", "writer>planner"

_STEPS = [
    # --- The AI author's reply (ours) ---
    Step("read_reply", "Read the reply",
         "The reply is read as the question's fields: a whole block, or changes applied to the last draft. A reply "
         "that doesn't read, an empty change against a failure, or a change whose text isn't in the draft is sent "
         "back once, free, without using up a round.",
         "sends_back", "reply", "agents.authoring_loop", "read_reply", {"author": _AUTHOR}),
    # --- The form (Small steps, agents/question_form.py) ---
    Step("read_form", "Read the form",
         "The form is read line by line. What has one reading is mended (2x becomes 2*x, dollars become STACK's maths, "
         "STACK's own test names become the form's words); anything else goes back, naming its line.",
         "sends_back", "reply", "agents.question_form", "parse_form", {"one_form": _FORM}),
    Step("compute_form", "Compute it on many draws",
         "One render computes the values, the conditions, the answers and the mistakes on up to 240 draws. Draws that "
         "break something are left out; when too few are left, the line at fault goes back.",
         "calls_stack", "reply", "agents.question_form", "probe_problems", {"one_form": _FORM}),
    Step("choose_variants", "Choose the variants",
         "The variants students get: different answers, each case and each right option about equally often, and "
         "none that prints a coefficient 1 or 0 when there are others.",
         "mends", "reply", "agents.question_form", "choose_rows", {"one_form": _FORM}),
    Step("mend_shown", "What the student sees",
         "The right answer shown in the text goes back (an integral already worked out is put back undone). A step "
         "printed twice is dropped, a long decimal cut, a negative value after a sign put in brackets.",
         "mends", "reply", "agents.question_form", "mend_shown", {"one_form": _FORM}),
    Step("write_question", "Write the question",
         "The answer boxes, the marking, the test cases, the note and the list of variants, all from the form.",
         "mends", "reply", "agents.question_form", "fields", {"one_form": _FORM}),
    # --- Tidying ---
    Step("fix_forbidden_names", "Replace forbidden names",
         "A name STACK forbids that has one exact replacement is replaced (key becomes key_1, random( becomes "
         "rand(). So is a variable named with a word students may type, such as mu, which would show them its value. "
         "The assistant is told, so it keeps the change.",
         "mends", "mends", "agents.forbidden_names", "fix_forbidden_names", {"author": _AUTHOR, "one_form": _FORM, "small_steps": _MAXIMA}),
    Step("tidy_maxima", "Tidy the Maxima",
         "Mends what has one reading in the Maxima (≠ to #, π to %pi, a missing ;) and names the line of anything "
         "else, so the assistant fixes one line.",
         "mends", "mends", "agents.fields_tidy", "tidy_fields", {"author": _AUTHOR, "small_steps": _MAXIMA},
         tool="tidy_maxima", when="on a new question"),
    Step("quiet_lists", "No red marks on right answers",
         "Two answers compared as one list, to catch them swapped: STACK's own \"entries underlined in red are incorrect\" is "
         "switched off there, since it would show under right answers too.",
         "mends", "mends", "agents.matrix_feedback", "quiet_own_lists", {"author": _AUTHOR}),
    Step("variant_list", "Read the list of variants",
         "The variants writer's list is read: rows written by hand (one fixed Maxima value per name), or Python run "
         "in a sandbox with no network or disk. A slip goes back, free, naming its row or its line.",
         "sends_back", "reply", "agents.variant_rows", "parse_written", {"small_steps": "variant_writer"},
         tool="variant_lists"),
    Step("variant_conditions", "The conditions on every variant",
         "The writer's conditions are computed on every variant in one go. A variant failing one is left out, and "
         "the question's comment and the review say which and why; the writer is asked once whether the question "
         "needs more. No minimum: some questions need one variant, most five to ten.",
         "mends", "engine", "agents.variant_rows", "read_conditions", {"small_steps": "variant_writer"},
         tool="variant_lists"),
    Step("given_variants", "The core draws nothing",
         "With the variants given as a list, a core that draws (rand) or sets one of their names again goes back, free.",
         "sends_back", "reply", "agents.variant_rows", "given_problem", {"small_steps": _MAXIMA},
         tool="variant_lists"),
    Step("every_row", "Every variant computed",
         "The question variables are computed on every variant of the list in one go; the ones that break them meet "
         "their conditions, so they go back to the Maxima author by number, never left out. The finished question's "
         "test cases then run on every variant.",
         "sends_back", "engine", "agents.variant_checks", "check_code", {"small_steps": _MAXIMA},
         tool="variant_lists"),
    Step("tidy_castext", "Tidy the text",
         "Adds an answer box's missing validation or feedback tag, and names a value printed after a sign when it "
         "can be negative (x - -5). A [ typed right before a tag gets a space: STACK would lose the tag. "
         "An [[elif]] with no [[else]] gets an empty one: STACK would print \"false\".",
         "mends", "mends", "agents.fields_tidy", "tidy_fields", {"author": _AUTHOR},
         tool="tidy_castext", when="on a new question"),
    Step("tidy_tags", "Tidy the answer box tags",
         "Adds the tags an answer box needs in the question text, after its other tags.",
         "mends", "mends", "agents.castext_tidy", "tidy_tags", {"small_steps": _WRITER}, tool="tidy_castext"),
    # --- Checks before STACK ---
    Step("fields", "The fields read",
         "The fields are a question: known headings, a question text and variables, an answer box, and each box's "
         "type, right answer and answer test.",
         "sends_back", "local", "agents.author_fields", "parse_author_fields",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("scope", "Nothing out of place",
         "No stray XML, every answer box graded, a test case, feedback only to a PRT that exists, every node "
         "described.",
         "sends_back", "local", "agents.author_scope_check", "check_author_scope",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _MAXIMA},
         run=lambda d, fn=None: list(author_scope_check.check_author_scope(d.parsed)) if fn is None else fn(d.parsed)),
    Step("forbidden_names", "No forbidden names left",
         "A name STACK forbids that no exact fix could replace, with what to use instead.",
         "sends_back", "local", "agents.forbidden_names", "forbidden_name_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _MAXIMA}, run=_check(forbidden_names, "forbidden_name_problems")),
    Step("arity", "Functions called rightly",
         "A STACK function called with the wrong number of arguments (842 known).",
         "sends_back", "local", "agents.call_arity", "argument_count_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _MAXIMA}, run=_check(call_arity, "argument_count_problems")),
    Step("needs", "The text has what it needs",
         "Every variable the text author asked for is in the question variables.",
         "sends_back", "local", "agents.small_steps_format", "need_problems", {"small_steps": _WRITER}),
    Step("integration_constant", "+c in an integral",
         "An answer graded as an integral whose model answer has no +c.",
         "sends_back", "local", "agents.integration_constant", "integration_constant_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER},
         run=_check(integration_constant, "integration_constant_problems")),
    Step("silent_marks", "No silent marks",
         "A way through a PRT that loses marks with no feedback, unless the plan allows it.",
         "sends_back", "local", "agents.silent_marks", "silent_mark_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER},
         run=_check(silent_marks, "silent_mark_problems", "existing", "topic")),
    Step("form_only", "Full marks for the answer, not its form",
         "A way to full marks that only checks the answer's form, so a wrong answer in the right form scores 1, "
         "unless the plan allows it.",
         "sends_back", "local", "agents.form_only_marks", "form_only_mark_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER},
         run=_check(form_only_marks, "form_only_mark_problems", "existing", "topic")),
    Step("matrix_feedback", "One feedback for a wrong matrix",
         "A wrong matrix underlined by more than one node, each against its own matrix.",
         "sends_back", "local", "agents.matrix_feedback", "repeated_matrix_feedback_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER},
         run=_check(matrix_feedback, "repeated_matrix_feedback_problems", "existing")),
    Step("answers_too_early", "No answer read too early",
         "A student's answer read in the question variables, where it doesn't exist yet.",
         "sends_back", "local", "agents.answers_too_early", "answers_too_early_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER},
         run=_check(answers_too_early, "answers_too_early_problems", "existing")),
    Step("earlier_answer", "Marks lost once",
         "A part that tells students to use their own earlier answer, while its marking never reads it: one slip "
         "would cost the marks twice. Unless the plan says no follow-through.",
         "sends_back", "local", "agents.answer_forms", "earlier_answer_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER},
         run=_check(answer_forms, "earlier_answer_problems", "existing", "topic")),
    Step("promised_values", "Variant 1 as promised",
         "Values the plan gives to variant 1, which the question draws at random like all the others.",
         "sends_back", "local", "agents.promised_values", "promised_values_problems",
         {"author": _AUTHOR, "one_form": _FORM},
         run=_check(promised_values, "promised_values_problems", "existing", "topic")),
    Step("assembly", "Put together as a question",
         "The fields become the question's XML, keeping on an edit what the change doesn't touch; a PRT or test "
         "written wrongly, or an answer test that doesn't exist, is named.",
         "sends_back", "local", "agents.question_fields_bridge", "apply_fields_to_xml",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("unknown_functions", "Functions that exist",
         "A function neither Maxima nor STACK has: one render asks the engine. Only on a draft otherwise sound, "
         "and silent when the engine can't answer.",
         "calls_stack", "local", "agents.unknown_functions", "unknown_function_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _MAXIMA}),
    # --- Checks on the text (Small steps) ---
    Step("castext", "The text reads",
         "The question text, feedback and worked solution use only defined values, and blocks STACK knows.",
         "sends_back", "text", "agents.small_steps_format", "castext_problems", {"small_steps": _WRITER}),
    Step("input_tags", "Every answer box in the text",
         "Each answer box appears in the question text, with its tags.",
         "sends_back", "text", "agents.small_steps_format", "input_tag_problems", {"small_steps": _WRITER}),
    Step("signs", "No sign printed twice",
         "A value printed after a sign when it can be negative (x - -5).",
         "sends_back", "text", "agents.castext_tidy", "sign_problems", {"small_steps": _WRITER}, tool="tidy_castext"),
    Step("language", "One language",
         "The feedback and the worked solution in the question text's language.",
         "sends_back", "text", "agents.castext_tidy", "language_problems", {"small_steps": _WRITER}),
    # --- STACK's engine ---
    Step("stamp", "Your Moodle's STACK version",
         "The question is stamped with the STACK version of the bank's Moodle; it decides what the test cases can "
         "expect.",
         "mends", "engine", "agents.bank_settings", "stamp_stack_version", {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("answers_tried", "Answers tried",
         "The model answers, other forms of them, near misses and the named mistakes are tried on every variant. "
         "Outcomes the same on every variant become test cases; a model answer below full marks sends the draft "
         "back; the rest goes in the table the review reads.",
         "sends_back", "engine", "agents.qtest_observation", "observe_qtests",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _MAXIMA}),
    Step("unseen_marks", "Routes no test reaches",
         "A route through a PRT that gives marks and that no test case reaches is named for the review.",
         "warns", "engine", "agents.answer_probes", "unseen_mark_problems", {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("seeds_left_out", "Variants left out",
         "Variants where a named mistake equals another answer are left out of those students get (at most a "
         "fifth; more sends the draft back), and named for the review.",
         "warns", "engine", "agents.seed_choice", "with_deployed_seeds", {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("dropped_test", "A failing test dropped",
         "A draft that passes without the answer test an earlier round's model answers failed on, in the same "
         "PRT, is named for the review: the fault may have been the model answer, not the test.",
         "warns", "engine", "agents.qtest_observation", "dropped_test_warnings",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("engine_check", "STACK's check",
         "STACK renders the question and runs its test cases on the variants checked. Before it, text a student "
         "would see that isn't finished (TODO, lorem ipsum) or unwrapped is sent back; after it, text left "
         "unrendered.",
         "calls_stack", "engine", "agents.stack_api_client", "StackApiClient",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("syntax_hints", "Syntax hints",
         "An answer box's hint that is itself a full-marks answer, or LaTeX in the box.",
         "sends_back", "engine", "agents.syntax_hint_check", "hint_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("display", "How it shows",
         "Every variant checked is rendered: a text the student would see broken sends the draft back; a clumsy "
         "but right one (a coefficient 1, x - -3) is named for the review.",
         "sends_back", "engine", "agents.display_check", "display_problems",
         {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    Step("deploy_seeds", "The variants students get",
         "The variants just checked become the ones students get, each with its own note.",
         "mends", "engine", "agents.seed_choice", "deploy_checked_seeds", {"author": _AUTHOR, "one_form": _FORM, "small_steps": _WRITER}),
    # --- The exam (Finest) ---
    Step("sit_exam", "The exam typed",
         "Every answer the examiner wrote is typed into its variant, and the mark and the feedback are kept. An "
         "answer of an earlier exam is typed again into each new version, where the right answers are the same.",
         "calls_stack", "engine", "agents.exam", "Room", {"finest": "examiner"}),
    Step("dispute", "Only the marks in doubt",
         "The marks that aren't what the examiner expected go to the marking judge; those it doesn't uphold are dropped.",
         "records", "engine", "agents.exam", "dispute", {"finest": "examiner>marking_judge"}),
    Step("best_version", "The best version kept",
         "Of the versions that pass STACK, the one with the fewest faults is the question, the latest on a tie.",
         "records", "after", "agents.finest", "best_version", {"finest": _AFTER}),
    # --- After the build ---
    Step("read_back", "The draft read back as a plan",
         "Code reads the draft back as a plan (values drawn, each box, what counts as right, the scores), so the "
         "review compares it with the plan.",
         "records", "after", "agents.plan_reader", "read_back", {"author": _AFTER, "one_form": _FORM_AFTER, "small_steps": _SS_AFTER}),
    Step("summary", "The build, for the review",
         "The verdict, every failed round's message, the routes per PRT, the answers tried, the warnings and the "
         "draft go to the Planner for the review with you.",
         "records", "after", "agents.retrieved_authoring", "summarize_build_result",
         {"author": _AFTER, "one_form": _FORM_AFTER, "small_steps": _SS_AFTER}),
    Step("commit", "Saved on the draft's branch",
         "The draft is saved as one commit on its branch, import-safe and with your bank's settings; nothing is "
         "written to your bank until you add it.",
         "writes", "after", "agents.session_draft", "commit_build_result",
         {"author": _AFTER, "one_form": _FORM_AFTER, "small_steps": _SS_AFTER}),
]
# The house rules a pipeline may switch off ("steps_off" in its file, issue #66 part A): checks of what makes a
# good question, not of what STACK needs to run it. Its structure, names, calls, assembly, STACK's own check and
# the commit can't be switched off.
HOUSE_RULES = {"integration_constant", "silent_marks", "form_only", "matrix_feedback", "answers_too_early", "earlier_answer",
               "unknown_functions", "unseen_marks"}
# Finest's build is the AI author's, and more after it (agents/finest.py): every step of the author's is there too.
_STEPS = [replace(step, at={**step.at, "finest": step.at["author"]}) if "author" in step.at else step for step in _STEPS]
STEPS = {step.name: replace(step, can_switch_off=step.name in HOUSE_RULES) for step in _STEPS}

# The local checks run from the list, in order (authoring_loop.local_checks, between reading the fields and
# putting them together); and Small steps' two lists (always, and on the final draft only).
OUR_LOCAL_CHECKS = ["scope", "forbidden_names", "arity", "integration_constant", "silent_marks", "form_only",
                    "matrix_feedback", "answers_too_early", "earlier_answer", "promised_values"]
SMALL_STEPS_ALWAYS = ["scope", "forbidden_names", "arity"]
SMALL_STEPS_FINAL = ["integration_constant", "silent_marks", "form_only", "matrix_feedback", "answers_too_early", "earlier_answer"]

# THE CHECKS EVERY BUILD RUNS (Michele, 2026-11-29: "we should have a set of things we apply to every pipeline";
# "the checks should be on by default, the rest available tools to use or not for who builds the new pipeline").
# Whatever block writes the draft, these run on it: the local checks, the engine's part (one function,
# authoring_loop.check_with_engine, which Small steps calls too since that day) and the record for the review.
# A new build block's ORDER must hold them all (tests/test_pipeline_steps.py); a house rule among them can still
# be switched off by a pipeline, as before. What is not here is a tool (agents/code_tools.py): a pipeline turns
# it on or not.
EVERY_BUILD = ["fix_forbidden_names", "scope", "forbidden_names", "arity", "integration_constant", "silent_marks",
               "form_only", "matrix_feedback", "answers_too_early", "earlier_answer", "assembly", "unknown_functions", "stamp",
               "answers_tried", "unseen_marks", "seeds_left_out", "dropped_test", "engine_check", "syntax_hints",
               "display", "deploy_seeds", "read_back", "summary", "commit"]

# Each build block's steps, in the order they run.
ORDER = {
    "author": ["read_reply", "fix_forbidden_names", "tidy_maxima", "tidy_castext", "fields", *OUR_LOCAL_CHECKS,
               "assembly", "unknown_functions", "stamp", "answers_tried", "unseen_marks", "seeds_left_out",
               "dropped_test", "engine_check", "syntax_hints", "display", "deploy_seeds", "read_back", "summary",
               "commit"],
    "one_form": ["read_form", "compute_form", "mend_shown", "choose_variants", "write_question", "fix_forbidden_names",
                 "fields", *OUR_LOCAL_CHECKS, "assembly", "unknown_functions", "stamp", "answers_tried", "unseen_marks",
                 "seeds_left_out", "dropped_test", "engine_check", "syntax_hints", "display", "deploy_seeds", "read_back",
                 "summary", "commit"],
    "small_steps": ["variant_list", "variant_conditions", "fix_forbidden_names", "tidy_maxima", "given_variants",
                    *SMALL_STEPS_ALWAYS, "unknown_functions",
                    "answers_tried", "every_row",
                    "tidy_tags", "castext", "input_tags", "signs", "language", "fields", "needs",
                    *SMALL_STEPS_FINAL, "assembly", "stamp", "unseen_marks", "seeds_left_out", "dropped_test",
                    "engine_check", "syntax_hints", "display", "deploy_seeds", "read_back", "summary", "commit"],
}


ORDER["finest"] = [name for step in ORDER["author"]
                   for name in ((["sit_exam", "dispute", "best_version"] if step == "read_back" else []) + [step])]


def run_checks(names: list, draft: Draft, off=()) -> list:
    """The problems the named checks find, in the order named; a check the pipeline switched off is skipped."""
    from agents import my_code
    problems = []
    for name in names:
        if name in off:
            continue
        step, mine = STEPS[name], my_code.function(name)
        if mine is not None:
            # The person's own code for this check (agents/my_code.py): trusted for this draft only if it answers
            # in words; if it stops, ours runs, and the progress log says so.
            try:
                found = step.run(draft, mine)
                if isinstance(found, list) and all(isinstance(problem, str) for problem in found):
                    problems += found
                    continue
                raise TypeError("it didn't give a list of problems in words")
            except Exception as error:  # noqa: BLE001 - the person's code, whatever it does wrong
                from agents.progress_log import emit
                emit("pipeline", "my_code_failed",
                     f"Your copy of the check '{step.title}' stopped ({type(error).__name__}: {error}); ours ran instead.")
        problems += step.run(draft)
    return problems


def switchable(block: str) -> list:
    """The steps of a build block a pipeline may switch off, in its order."""
    return [name for name in ORDER.get(block, ()) if STEPS[name].can_switch_off]


def steps_off_problem(block: str, given) -> str:
    """Why a pipeline file's "steps_off" can't be used ("" when it can): each a step of its block that can be off."""
    if not isinstance(given, list) or not all(isinstance(name, str) for name in given):
        return "steps_off is a list of step names"
    allowed = switchable(block)
    wrong = [name for name in given if name not in allowed]
    if wrong:
        return (f"steps_off: {', '.join(map(repr, wrong))} can't be switched off in the {block!r} block "
                f"(these can: {', '.join(allowed) or 'none'})")
    return ""


def steps_off_words(off) -> str:
    """The steps switched off, for the build's summary to the Planner ("" when none): the review must see them."""
    return ", ".join(STEPS[name].title for name in off if name in STEPS)


# --- The person's moments ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class Moment:
    name: str
    title: str
    what: str                  # what happens there, and what you can do, in plain words
    state: str                 # a key of MOMENT_STATES
    page_states: tuple         # the conversation page's states it shows as (next/conversation.json)
    # Where it sits: the first of these the pipeline has, a box or an arrow "from>to" (Small steps' own first).
    at: tuple
    buttons: tuple = field(default=())   # the verbs it offers (next/actions.json)
    plans: tuple = field(default=())     # the planning blocks it belongs to (pipelines.PLAN_BLOCKS); () for every one


MOMENTS = [
    # The cards of similar questions (2026-11-26 evening, chat/SimilarQuestions.tsx): their buttons are the cards' own.
    Moment("similar_choice", "Similar questions found",
           "When the Planner finds questions like yours in the banks, it shows them as cards and waits for you: Start "
           "from this (its plan becomes the draft, changed with the Planner), Build it as it is, or None of these.",
           "waits", ("similar_choice",), ("planner",), plans=("planner",)),
    Moment("planning_answer", "The Planner asks you",
           "When the Planner asks something, it waits for your answer in the chat. You can also edit the plan by hand.",
           "waits", ("planning_your_turn",), ("plan_voice", "planner"), ("edit_by_hand",)),
    Moment("plan_ready", "Build it",
           "Nothing is built until you say so: Build it, or change the plan in the chat first.",
           "waits", ("plan_ready",),
           ("plan_drafter>form_filler", "plan_drafter>maxima", "planner>docs_finder", "planner>retriever"),
           ("build_it",)),
    Moment("building", "While it's built",
           "You can send the AI author a note in the chat (it reads it at its next step) or stop the run. You can "
           "also leave: it carries on.",
           "step_in", ("building",), ("form_filler", "maxima", "author"), ("stop_working",)),
    Moment("build_pause", "Before another round",
           "After the AI author was switched on or off, the next round waits: say Continue in the chat.",
           "waits", ("build_pause",), ("planner>form_filler", "planner>maxima", "planner>retriever")),
    Moment("answers_to_confirm", "Should this answer get full marks?",
           "For each answer tried whose mark only you can judge, the review asks Yes or No. You can start while the "
           "Planner is still reviewing.",
           "waits", ("review", "review_reading_answers"), ("form_filler>planner", "writer>planner", "author>planner")),
    Moment("decision", "Your decision",
           "Add it to your bank, keep it as a draft, discard it, send what you marked to be fixed, ask for changes in the "
           "chat, or edit it by hand. "
           "Nothing goes into your bank before you choose.",
           "waits", ("review_clear", "review_fix"), ("planner>concierge",),
           ("add_to_bank", "keep_as_draft", "fix_and_build", "ask_for_changes", "edit_by_hand")),
]


def moment_view(moment: Moment) -> dict:
    return {"name": moment.name, "title": moment.title, "what": moment.what, "state": moment.state,
            "state_words": MOMENT_STATES[moment.state], "buttons": list(moment.buttons)}


def _step_view(step: Step, tools: set, off: set) -> dict:
    return {"name": step.name, "title": step.title, "what": step.what, "kind": step.kind,
            "kind_words": KINDS[step.kind], "module": step.module, "function": step.function,
            "tool": step.tool, "on": (not step.tool or step.tool in tools) and step.name not in off,
            "switched_off": step.name in off, "can_switch_off": step.can_switch_off, "when": step.when,
            # One of the checks every build runs, whatever pipeline (EVERY_BUILD, 2026-11-29).
            "every_build": step.name in EVERY_BUILD,
            # The lists it checks against, ours and the person's (agents/check_lists.py, issue #66 part 3).
            "lists": check_lists.views_for(step.name),
            # Whether its code is one a person may change (agents/my_code.py, part 4).
            "code": step.run is not None}


def view(pipeline) -> dict:
    """
    What the Pipeline page draws for this pipeline: for each box or arrow that has steps or moments, its
    steps in groups (in the block's order) and its moments. `listed` is False for a block whose steps aren't
    in the list yet (Ben's): the page then says so, rather than showing no code.
    """
    boxes = set(pipeline.agents)
    from agents.pipelines import arrows   # here, not at the top: pipelines doesn't import this module either
    arrow_names = {f"{start}>{end}" for start, end, _what in arrows(pipeline)}
    places: dict = {}

    def place(at: str) -> dict:
        return places.setdefault(at, {"at": at, "groups": [], "steps": 0, "moments": []})

    order = ORDER.get(pipeline.block)
    if order is not None:
        tools = set(pipeline.tools)
        off = set(pipeline.settings.get("steps_off", ()))
        for name in order:
            step = STEPS[name]
            at = step.at[pipeline.block]
            here = place(at)
            if not here["groups"] or here["groups"][-1]["group"] != step.group:
                here["groups"].append({"group": step.group, "title": GROUPS[step.group], "steps": []})
            here["groups"][-1]["steps"].append(_step_view(step, tools, off))
            here["steps"] += 1
    for moment in MOMENTS:
        if moment.plans and pipeline.plan_block not in moment.plans:
            continue
        at = next((a for a in moment.at if a in boxes or a in arrow_names), None)
        if at is not None:
            place(at)["moments"].append(moment_view(moment))
    return {"listed": order is not None, "places": list(places.values()),
            "kinds": KINDS, "moment_states": MOMENT_STATES}
