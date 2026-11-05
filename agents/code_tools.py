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
        blocks=("small_steps", "author"),   # ours since 2026-11-03, through agents/fields_tidy.py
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
        blocks=("small_steps", "author"),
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
        blocks=("small_steps", "author"),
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
              "out the pieces, and code keeps only what is really there. The catalog is built locally by "
              "tools/build_examples_catalog.py, first from STACK's own library; without it, nothing is added."),
        module="agents/examples_catalog.py",
        blocks=("small_steps", "author"),
    ),
}
