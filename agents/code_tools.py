"""
The code tools a pipeline can turn on (Michele, 2026-11-02: "the tools we
build aren't for this pipeline specifically: they are tools, and we decide
which pipelines call them"). A code tool mends or checks what an agent
wrote, with no model, so a small model has less to get right and a large
one less to trip on.

A pipeline lists the tools it uses in its file ("tools": [...];
definitions/pipelines/README.md). A build block calls the ones it knows how
to call; a pipeline can't turn on a tool its block doesn't call yet
(agents/pipelines.py refuses the file and says so), so a tool is never
silently ignored.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CodeTool:
    name: str      # what a pipeline file calls it
    title: str     # what the app calls it
    what: str      # what it does, in plain words
    module: str    # where its code is
    blocks: tuple  # the build blocks that call it (agents/pipelines.py, BUILD_BLOCKS)


CODE_TOOLS = {
    "tidy_maxima": CodeTool(
        name="tidy_maxima",
        title="Tidy the Maxima",
        what=("Before STACK reads the Maxima an agent wrote, mends what has one reading (≠ to #, π to %pi, "
              "a missing ;, backticks) and names the statement and line of anything else (prose, a bracket "
              "left open), so the agent fixes one line without spending a round. Also reads a sloppy "
              "answer-test line (`PartFrac, x`) and asks again, free, for options a test can't do without."),
        module="agents/maxima_tidy.py",
        blocks=("small_steps", "author", "finest"),   # ours since 2026-11-03, through agents/fields_tidy.py
    ),
    "golden_examples": CodeTool(
        name="golden_examples",
        title="Solved examples",
        what=("Gives each step two solved examples of that very step (a core, a grading, a question text) "
              "from the finished questions whose plan is most like this one, never this question itself. "
              "The examples are built from the person's banks by tools/build_golden_steps.py; without them, "
              "the step reads none."),
        module="agents/golden_steps.py",
        blocks=("small_steps",),
    ),
    "tidy_castext": CodeTool(
        name="tidy_castext",
        title="Tidy the text",
        what=("Before STACK reads the text an agent wrote, adds an answer box's missing `[[validation:ansN]]` "
              "or `[[feedback:prt_ansN]]` right after its other tags, and names each `{@a@}` written after a "
              "sign when the question variables say `a` can be negative (`x - {@a@}`, printing `x - -5`), "
              "asking for one variable in the form it must print, so the slip costs a free retry, not a "
              "round after STACK renders."),
        module="agents/castext_tidy.py",
        blocks=("small_steps", "author", "finest"),
    ),
    # Not code alone: two small agents, the docs finder and reader, with code between them that checks
    # every quoted line is in the documentation (Michele, 2026-11-04). A tool all the same: a pipeline
    # turns it on or off, and both blocks call it at the same three moments (agents/docs_reader.py's
    # ReferenceDesk). In ours it takes the Retriever's place, and ask_docs read_reference_file's.
    "docs_reader": CodeTool(
        name="docs_reader",
        title="Docs finder and reader",
        what=("STACK's documentation for the authors in quoted lines, at three moments: before a job, for that "
              "job; after a failure, for that failure; and for an author's question. The docs finder names the "
              "cheat-sheets from their index only, a docs reader per part of a sheet copies out what is needed, "
              "and code keeps only lines that are really there. It replaces whole sheets and pages: in ours the "
              "Reference picker and read_reference_file, in Small steps the sheets fixed by each job."),
        module="agents/docs_reader.py",
        blocks=("small_steps", "author", "finest"),
    ),
    # The examples read like the documentation (Michele, 2026-11-04), on a switch of their own: either
    # tool works without the other.
    "examples_reader": CodeTool(
        name="examples_reader",
        title="Solved examples, quoted",
        what=("Adds the solved example questions to the documentation the authors are given, read the same way "
              "and at the same three moments (before a job, after a failure, an author's question): the docs "
              "finder names examples from a catalog where code tagged each one by what it uses (its answer boxes, "
              "answer tests, blocks such as reveal, how it draws), a docs reader per part of an example copies "
              "out the pieces, and code keeps only what is really there. The catalog comes with the open bank "
              "(OPEN_BANK_DIR), STACK's own library; or one built locally by tools/build_examples_catalog.py; "
              "without either, nothing is added."),
        module="agents/examples_catalog.py",
        blocks=("small_steps", "author", "finest"),
    ),
    # The open bank (Michele, 2026-11-26): a reader may propose a solved example whole, or name a part of it,
    # instead of quoting lines. Off in both pipelines until the Planner and the Author are told what to do
    # with a whole choice; without examples_reader it does nothing.
    "whole_examples": CodeTool(
        name="whole_examples",
        title="Whole examples and their parts",
        what=("With the solved examples on, lets a docs reader propose an example whole, saying why it fits and "
              "how it differs from what is asked, so the author starts from it; or name one of its parts (an "
              "answer box with its text, input, PRTs and tests) instead of quoting its lines. Code decides when "
              "each is offered: whole only for an example read in one piece, parts only when it has answer boxes."),
        module="agents/docs_reader.py",
        blocks=("small_steps", "author", "finest"),
    ),
    # Michele, 2026-11-05: a link to Maxima "to see whether things run as expected" (23% of the Small steps
    # Maxima author's bench failures were Maxima errors found only when the whole question rendered).
    "maxima_eval": CodeTool(
        name="maxima_eval",
        title="Try Maxima on the engine",
        what=("Lets the author try its Maxima before it replies: Small steps' Maxima author writes `EVAL:` lines, "
              "the AI author calls `try_maxima`, and code runs each on the local STACK engine after the question "
              "variables, on a few variants, and sends back the values or the engine's errors (an index past the "
              "end of a list, a timeout, a call to a function that doesn't exist and stays as written). No model "
              "of its own and no round spent; each try is one more turn of the author's call."),
        module="agents/maxima_eval.py",
        # The AI author's block since 2026-11-29 (Michele: what Small steps has, as tools any pipeline may use).
        blocks=("small_steps", "author", "finest"),
    ),
    # 2026-11-05, the bench (571 Small steps builds on GLM-5.3 Flash): 29% of the Maxima author's failures
    # were the grading tests failing on some variant, 20% draws the text author found degenerate. Small
    # steps only for now: in the AI author's block it would change what is stored in a bank (the deployed
    # seeds), which is Michele's to decide.
    "choose_seeds": CodeTool(
        name="choose_seeds",
        title="Choose the variants",
        what=("Before the finished question's tests are turned into fixes, code tries 40 draws of a randomised "
              "question on the local STACK engine and deploys the first ten good ones: every test case passes on "
              "them (each named mistake ends on its own node, the right answer gets full marks) and their question "
              "notes differ. The question stored keeps exactly those. With fewer than five good draws, the Maxima "
              "author is told, per test case, on how many of the 40 it fails and why. No model."),
        module="agents/seed_choice.py",
        blocks=("small_steps",),
    ),
    # Not code alone, like docs_reader: one small model call per variant (the blind solver's model), with
    # code between that compares the values on the engine (Michele, 2026-11-05: an independent double
    # computation, not a model reading the Maxima).
    "mistake_check": CodeTool(
        name="mistake_check",
        title="Recompute the mistakes",
        what=("Once the core passes its checks and the blind solver, a second model, which never saw the Maxima, "
              "reads the question as a student sees it on two variants, and each named mistake by its description "
              "alone, and says what that student would type: one call per variant, counted with the blind solver's. "
              "Code compares each value with the core's on STACK's engine, algebraically; a disagreement goes to "
              "the Maxima author, which keeps its mistake (KEEP) or fixes the core."),
        module="agents/mistake_check.py",
        blocks=("small_steps",),
    ),
    # Michele, 2026-11-05: adapting the closest library question is easier for a small model than designing
    # one. Off in Small steps until measured (its threshold was set on 20 plans).
    "nearest_question": CodeTool(
        name="nearest_question",
        title="Start from the nearest question",
        what=("Code finds the question in STACK's library closest to the plan (by the rare words of its goal) and, "
              "when it is close enough, gives it whole to the Maxima author with the core's first message, in the "
              "steps' own form, to adapt, never to copy. Needs the examples catalog (the open bank's, OPEN_BANK_DIR, or "
              "tools/build_examples_catalog.py's); without it, or when nothing is close, nothing is added. No model."),
        module="agents/nearest_question.py",
        blocks=("small_steps",),
    ),
    # Michele, 2026-12-02/03: a randomised question is its deployed variants, so they can be a list made once and
    # every one checked; an agent chooses how they are made. Small steps first; wanted for the other pipelines too
    # (PROJECT_LOG.md, those days). Off in Small steps until measured.
    "variant_lists": CodeTool(
        name="variant_lists",
        title="Variants as a list",
        what=("The variants chooser decides how a question's variants are made: drawn in Maxima, as before, or as a "
              "list the variants writer writes by hand or in Python (with SymPy, run in a sandbox: a Docker container "
              "with no network or disk). The writer also states the conditions every variant meets; code computes them "
              "on every variant and leaves out those that fail, saying which in the question and the review, and asks "
              "the writer once whether the question needs more. The list goes into the question, one seed per "
              "variant, every one checked; the Maxima author computes from it and draws nothing. Maxima's draws "
              "that don't come together switch to a list. Without Docker the list is written by hand."),
        module="agents/variant_rows.py",
        blocks=("small_steps",),
    ),
}
