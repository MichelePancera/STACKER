"""
Reference material loader for the Author agent.

WHY THIS FILE EXISTS:
Splits STACK documentation and example questions into two groups (see
PROJECT_LOG.md, "Reference documentation strategy" and later entries):

- "core" — RETIRED 2026-07-31, the folders are gone and this always returns "";
  see load_core_content(). Was: always sent
  to the Author agent, every call. Small enough to be cheap even before
  caching.
- "on-demand" (reference/stack-docs/on-demand/, reference/examples/on-demand/)
  — only sent if the agent specifically asks for one, via a tool call. Most
  files here are large or only relevant to specific question styles (GeoGebra,
  Parsons, particular answer-test types, etc.), so they'd be wasteful to send
  on every single call regardless of topic.

This file has two jobs left: build a short "menu" listing what's available
on-demand, and fetch one specific on-demand file by the path the agent asks
for (with safety checks, since that path comes from the model's own output).

THE MENU IS NOT AN INVENTORY. It costs its full size on every Author and
Planner call forever, while a file it omits stays one tool call away — so a
line earns its place by changing what an agent does, not by existing. Listing
everything took 5,279 tokens; listing what's actually undiscoverable otherwise
takes ~1,850. See _hidden_from_menu() for the two suppressed families and
ON_DEMAND_HINTS for which files still get a gloss.
"""

import os
from typing import Optional

from agents import reference_files


# The project's root folder (one level up from this "agents" folder).
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The two on-demand folders, tagged with the short prefix the agent will use
# to refer to them in a tool call (e.g. "stack-docs/Authoring/Variables.md").
_ON_DEMAND_ROOTS = {
    "stack-docs": os.path.join(_PROJECT_ROOT, "reference", "stack-docs", "on-demand"),
    "examples": os.path.join(_PROJECT_ROOT, "reference", "examples", "on-demand"),
}

# The same folders as agents/reference_files.py names them (below reference/), which every
# read goes through since 2026-10-15 so a person's own pages count.
_ON_DEMAND_FOLDERS = {"stack-docs": "stack-docs/on-demand", "examples": "examples/on-demand"}
_CHEAT_SHEETS_FOLDER = "stack-docs/cheat-sheets"

# The cheat-sheet corpus (the Retriever's — see agents/retriever.py) is
# _CHEAT_SHEETS_FOLDER above. Sheets are named WITHOUT a prefix
# ("Authoring/Inputs/Matrix_input.md"), the way the Planner's prompt lists
# them, so read_on_demand_file() falls back to it for a path no on-demand
# root claims.

# The path read_reference_file answers with the on-demand menu itself
# (2026-10-01). The Planner no longer carries the menu in its prompt (see
# agents/planner.py's build_planner_system_prompt), so it fetches it here on
# the rare plan that needs a full document. Never recorded as a fetched file
# (agents/author.py's extract_fetched_paths skips it): pasting the menu back
# in as "already fetched" content would return its cost to every later call.
MENU_PATH = "menu"

_CORE_FOLDERS = [
    os.path.join(_PROJECT_ROOT, "reference", "stack-docs", "core"),
    os.path.join(_PROJECT_ROOT, "reference", "examples", "core"),
]

# Short, hand-curated "when to use" hints for on-demand files, keyed by the
# exact "prefix/relative/path" string the agent sees in the menu and passes
# to read_reference_file. A file with no entry here still appears in the menu,
# just as a bare path — nothing breaks, the agent simply gets no gloss on it.
#
# WHY THIS EXISTS: bare paths alone once failed in practice — the Author wrote
# a Maxima if/then/else with embedded HTML rather than fetching
# Question_blocks/Conditional_blocks.md (see PROJECT_LOG.md). So every file got
# a hint, and the table grew to 129 entries.
#
# WHICH FILES GET ONE, since 2026-07-31 — this is now deliberately NOT "all of
# them". A hint answers "does this file exist and is it the one I want?", so it
# earns its per-call cost only where that question is live:
#
#   YES, hint it — the ~24 docs with no cheat-sheet twin (JSXGraph, GeoGebra,
#     free-text, drag-and-drop variants, a few CAS pages). Nothing else in the
#     pipeline will ever mention these, so the menu is their only discovery
#     path, and an unhinted line is an invisible one.
#   YES, hint it — any doc whose path is genuinely opaque about its contents
#     (Answer_Tests/Other.md, CAS/Rules.md, Errors.md vs Error_trapping.md).
#   NO, bare path — a doc that has a cheat-sheet twin AND a self-describing
#     path (CAS/Matrix.md, Inputs/Numerical_input.md). The Author only opens
#     one of these after a cheat-sheet on that exact construct fell short, so
#     by then it knows the construct and the path names it. The hint was
#     restating the filename for ~1,000 tokens a call, on two agents.
#
# The Conditional_blocks incident that motivated hint-everything is covered by
# a stronger mechanism now: that doc has a cheat-sheet, and the Retriever hands
# it over unasked rather than hoping the Author goes looking. Hints are the
# fallback for material no Retriever will ever push.
ON_DEMAND_HINTS: dict[str, str] = {
    "stack-docs/Authoring/Question_note.md": "what a <questionnote> should record to distinguish random variants",
    "stack-docs/Authoring/Error_trapping.md": "the STUDENT's answer causes a runtime error (divide by zero, tan at pi/2) a PRT must catch",
    "stack-docs/Authoring/Errors.md": "authoring-time errors when SAVING a question (forbidden redefinitions, unclear substitutions)",
    "stack-docs/Authoring/Inclusions.md": "sharing Maxima code or CASText across several questions",
    "stack-docs/Authoring/Inputs/Input_syntax.md": "insert-stars / implied multiplication — how student syntax is parsed",
    "stack-docs/Authoring/Inputs/Text_input.md": "string, free-text, JSON, Parsons/GeoGebra state, or never-marked notes input",
    "stack-docs/Authoring/Answer_Tests/Form.md": "factored, partial-fraction, single-fraction, completed-square, expanded or lowest-terms form",
    "stack-docs/Authoring/Answer_Tests/Other.md": "set equality, equivalence-reasoning chains, propositional logic, bespoke validator tests",
    "stack-docs/Authoring/Answer_Tests/Rule_based.md": "equality up to commutativity/associativity, optionally with named rules",
    "stack-docs/Authoring/Question_blocks/Conditional_blocks.md": "if/elif/else, foreach, define",
    "stack-docs/Authoring/Question_blocks/Dynamic_blocks.md": "reveal, hint, adapt, jsxgraph, jsstring, javascript",
    "stack-docs/Authoring/Question_blocks/Fact_sheets.md": "what each [[facts:tag]] actually renders (Greek alphabet, standard derivatives, trig identities)",
    "stack-docs/Authoring/Question_blocks/Static_blocks.md": "lang, comment, todo, debug, format, textdownload, include, template",
    # 2026-12-29: pages STACK added or split out since our first copy (.claude/skills/follow-stack).
    "stack-docs/Authoring/Accessibility.md": "making a question usable with a screen reader or keyboard: alt text, labels, tables, plots",
    "stack-docs/Authoring/Metadata.md": "the question's own metadata (author, licence, language, scope), from STACK 4.14",
    "stack-docs/Authoring/Tables.md": "tables in a question: truth tables, tables of values, highlighted cells",
    "stack-docs/Authoring/Question_blocks/ASCII.md": "showing students' or teachers' typed ASCII maths and calculations as maths",
    "stack-docs/Authoring/Expression_tree_display.md": "showing the tree structure of an algebraic expression",
    "stack-docs/Authoring/Question_options.md": "the question-level options: simplify, assume positive, penalty, decimal separator, matrix parentheses",
    "stack-docs/Authoring/Serving_out_data.md": "giving students random data: HTML tables, raw Maxima, a file to download",
    "stack-docs/Authoring/Question_blocks/ASCII_extractors.md": "taking an expression out of free text into another input, extractor by extractor",
    "stack-docs/Authoring/Question_blocks/Filter_calculations.md": "calculations between {@...@} in a student's free text: the calculation and cas filters",
    "stack-docs/Authoring/Question_blocks/Iframe_blocks.md": "a sandboxed iframe with your own style and script, under the dynamic blocks",
    "stack-docs/STACK_question_admin/Future_proof.md": "what keeps a question working over the years: tests, names, notes, CASText and CAS habits",
    "stack-docs/Topics/Curve_sketching.md": "ways to assess curve sketching, with GeoGebra, JSXGraph or without a sketch",
    "stack-docs/Topics/Differential_equations/Assessing_Responses.md": "marking an ODE's solution: satisfies the equation, the initial conditions, arbitrary constants",
    "stack-docs/Topics/Differential_equations/Notation.md": "writing, entering and displaying an ODE",
    "stack-docs/Topics/Differential_equations/Question_Variables.md": "solving and randomising ODEs in Maxima, Laplace transforms, ode2's % constants",
    "stack-docs/Topics/Discrete_mathematics.md": "points and edges of a graph, displayed with plot()",
    "stack-docs/Topics/Levenshtein_distance.md": "marking typed words with a tolerance for spelling",
    "stack-docs/Topics/Linear_algebra/Answer_tests.md": "what the answer tests do with matrices",
    "stack-docs/Topics/Linear_algebra/Eigen.md": "eigenvector and eigenvalue questions: the contributed library's checks and extraction",
    "stack-docs/Topics/Linear_algebra/Linear_algebra_core.md": "vector and matrix functions loaded in every question",
    "stack-docs/Topics/Linear_algebra/Matrix_factorisation.md": "diagonalisation, PLU, QR and singular values: the contributed library",
    "stack-docs/Topics/Linear_algebra/Matrix_library.md": "row operations, predicates, displaying systems, augmented matrices; formerly matrix.mac",
    "stack-docs/Topics/Linear_algebra/Random_Matrices.md": "random matrices with a structure or a property (triangular, diagonal, invertible, orthogonal)",
    "stack-docs/Topics/Linear_algebra/Randomisation_in_linear_algebra.md": "randomising linear algebra with nice numbers: subspaces, least squares, LU, eigenvalues",
    "stack-docs/Topics/Linear_algebra/Vector_geometry.md": "lines and planes, parametric answers: the contributed library",
    "stack-docs/Topics/Linear_algebra/Vector_space.md": "bases, subspaces, projections, equivalence of spans: the contributed library",
    "stack-docs/Topics/Linear_algebra/Vectors.md": "entering and displaying vectors, i j k notation",
    "stack-docs/Topics/Proof/Proof_CAS_library.md": "functions that build and display a proof as a tree of steps",
    "stack-docs/Topics/Proof/Proof_Parsons_workflow.md": "writing proof_steps for a Parsons question without fighting LaTeX backslashes",
    "stack-docs/Topics/Proof/Proof_assessment.md": "marking a Parsons proof: a proof as a tree, interleaved steps, bespoke feedback",
    "stack-docs/Topics/Proof/Proof_styles.md": "CSS classes for displaying a proof",
    "stack-docs/Topics/Propositional_Logic.md": "Boolean functions, logic answer tests, truth tables",
    "stack-docs/Topics/Statistics.md": "statistics questions: distribution functions, mean and variance, regression, presenting data",
    "stack-docs/Topics/Vector_Calculus.md": "vector calculus questions: grad, div, curl, integrals and vectors, notation",
    "stack-docs/CAS/Maxima_background.md": "Maxima object types and basic semantics (atom/expression/equation/set/list/matrix, a1 vs a_1, dot vs star)",
    "stack-docs/CAS/Numbers.md": "float vs integer display, trailing zeros, stackintfmt/stackfltfmt, rounding and sig-fig helpers",
    "stack-docs/CAS/Buggy_rules.md": "modeling a common wrong-but-plausible student manipulation (buggy power/fraction rules) for distractor feedback",
    "stack-docs/CAS/Inequalities.md": "comparing or normalizing single/chained inequalities and systems joined by and/or",
    "stack-docs/CAS/Numerical_rounding.md": "AlgEquiv unexpectedly fails on floating-point answers due to binary rounding — use a numerical test instead",
    "stack-docs/CAS/Rules.md": "Maxima's let/letsimp pattern-rewriting system",
    "stack-docs/CAS/STACK-Maxima_sandbox.md": "running wxMaxima locally with STACK libraries, to test question code offline",
    "stack-docs/CAS/Simplification.md": "simp:true/false, term ordering, unary minus, surds, unsimplified working",
    "stack-docs/CAS/Subscripts.md": "how atoms with underscores (a_1) TeX-display as subscripts",
    "stack-docs/CAS/Validator.md": "bespoke input-level validator function — not an answer test",
    "stack-docs/STACK_question_admin/Testing.md": "the qtest mechanism in full — answer-note matching, MCQ and decimal-separator test cases",
    "stack-docs/Specialist_tools/Graphics.md": "choosing between img, Maxima plot, JSXGraph and discrete graph",
    "stack-docs/Specialist_tools/Unsorted_multi_input.md": "several inputs fillable in any order, set-based or partial-credit marking across them",
    "stack-docs/Specialist_tools/Drag_and_drop/Grid.md": "a fixed rows-by-columns drag-and-drop matching question where items go into any cell",
    "stack-docs/Specialist_tools/Drag_and_drop/Grouping.md": "a drag-and-drop question sorting items into named groups (order within group irrelevant)",
    "stack-docs/Specialist_tools/Drag_and_drop/Troubleshooting.md": "a Parsons/drag-and-drop question shows one solid block or misbehaves — JSON/state-shape diagnosis",
    "stack-docs/Specialist_tools/Equivalence_reasoning/Equivalence_assessment.md": "reference on the Equiv/EquivFirst answer tests and displaying worked solutions",
    "stack-docs/Specialist_tools/Equivalence_reasoning/Equivalence_input.md": "reference on the equivalence-reasoning input type itself (options, syntax hints)",
    "stack-docs/Specialist_tools/Free_text_input/Authoring.md": "worked examples of authoring free-text questions, manually graded or linked to an algebraic input",
    "stack-docs/Specialist_tools/Free_text_input/Calculation.md": "letting students embed live calculations inside free-text answers that auto-evaluate client-side",
    "stack-docs/Specialist_tools/Free_text_input/Extractors.md": "pulling a specific expression out of a free-text answer into a normal STACK input",
    "stack-docs/Specialist_tools/GeoGebra/Question_block.md": "full reference for the [[geogebra]] block (material_id, set/watch/remember, naming rules)",
    "stack-docs/Specialist_tools/JSXGraph/Advanced_JSXGraph.md": "need a fully custom, dynamically created/destroyed JSXGraph object (advanced example)",
    "stack-docs/Specialist_tools/JSXGraph/Author_quickstart.md": "writing a first interactive JSXGraph input question end to end (drag a point, randomize, mark)",
    "stack-docs/Specialist_tools/JSXGraph/Basic_plots.md": "embedding a simple non-interactive dynamic function plot via [[jsxgraph]]",
    "stack-docs/Specialist_tools/JSXGraph/Example_plots.md": "example code for a graph-theory plot, or a catalogue of JSXGraph sizing options",
    "stack-docs/Specialist_tools/JSXGraph/Question_block.md": "reference for [[jsxgraph]] block options (size, style) and interactive slider/glider examples",
    "stack-docs/Specialist_tools/JSXGraph/Update_with_PRTs.md": "the JSXGraph plot needs to change after the student submits, based on PRT feedback",
    "stack-docs/Specialist_tools/STACK-JS/STACK_MP_LITE.md": "translating a Maxima expression string into JavaScript/JessieCode client-side",
    "stack-docs/Specialist_tools/STACK-JS/Validation_state_listener.md": "reacting to instant-validation changes to update a JSXGraph plot live (advanced, not routine)",
    "examples/parsons_mcq_multilang_vector_subspace_basis.xml": "multi-part example combining Parsons proof, checkbox MCQ, matrix input, and [[lang]] multilingual blocks",
    # The two Venn examples (2026-08-26) are hinted because nothing in their
    # filename says which one to open: both are the SAME question, differing
    # only in how the diagram is drawn. Their cheat-sheet is
    # Specialist_tools/Venn_diagrams.md.
    "examples/venn_diagram_randomised_inline_svg.xml": "Venn diagram with randomised region counts and a randomly chosen shaded set expression, drawn as inline SVG in the question text (no JavaScript) — validated against the STACK-API",
    "examples/venn_diagram_randomised_jsxgraph.xml": "the same Venn question drawn in a [[jsxgraph]] block with curveintersection/curvedifference shading — the starting point for a clickable diagram — validated against the STACK-API",
    # 2026-11-22: the one worked GeoGebra construction; its cheat-sheet is Specialist_tools/GeoGebra/GeoGebra.md.
    "examples/geogebra_construct_a_diameter.xml": "a [[geogebra]] construction marked in the PRT: no applet file, the student's tools chosen, the last segment's ends watched, how they were made sent too, redrawn after a reload — tried with real clicks in a browser",
}


# Two whole families of on-demand file are deliberately kept OUT of the menu
# (2026-07-31). They still exist on disk and read_reference_file still serves
# them by exact path — they are just no longer advertised, because advertising
# them cost ~2,050 tokens on every Author AND Planner call, forever, to list
# material the project had already decided isn't authoring knowledge.
#
# That decision wasn't made here; it was made by the cheat-sheet corpus and
# written down in its own manifest (reference/stack-docs/cheat-sheets/
# MANIFEST.md): "the auto-generated Answer_Tests/Results/* tables (the per-test
# example dumps, ~66% of the doc tokens) and navigational index.md pages are
# deliberately excluded (they're not authoring knowledge)." The menu had gone
# on listing both anyway, so the two halves of the reference system disagreed
# with each other. This is the menu catching up.
#
# - Answer_Tests/Results/*  — 42 auto-generated per-answer-test feedback-example
#   dumps. Their paths follow a strict convention, so ONE sentence in the menu
#   header (see _RESULTS_CONVENTION below) replaces 42 listed lines with no
#   loss of reachability.
# - */index.md — 11 navigational link-lists. Their own curated hints said things
#   like "skip, fetch the specific file you need": we were paying, every call,
#   to tell two agents not to read something.
#
# - Answer_Tests/Cases/* (2026-10-19, issue #24) — the same per-test cases as
#   Results/, written compactly by tools/answer_test_brief.py: ~33k tokens for
#   all 41 instead of ~330k (AlgEquiv alone 52k -> 6k). The menu now points
#   here; Results/ stays on disk, fetchable by exact path, but unadvertised.
#
# - Pages about running STACK, not writing a question (2026-12-29, copied with the sync of that day).
_NOT_FOR_WRITING = {"stack-docs/" + page for page in (
    "Authoring/Author_FAQ.md", "Authoring/LLM_authoring.md", "Authoring/Question_blocks/System_blocks.md",
    "Moodle/Import_Export.md", "STACK_question_admin/Authoring_workflow.md", "STACK_question_admin/Bulk_testing.md",
    "STACK_question_admin/Deploying.md", "STACK_question_admin/Deploying_matched_variants.md",
    "STACK_question_admin/Deploying_systematically.md", "STACK_question_admin/Fixing_broken_questions.md",
    "Topics/Proof/Proof_samples.md")}


def _hidden_from_menu(path: str) -> bool:
    """True for a menu-suppressed on-demand file — still fetchable, just not listed."""
    return ("/Answer_Tests/Results/" in path or "/Answer_Tests/Cases/" in path
            or path.endswith("/index.md") or path in _NOT_FOR_WRITING)


# Stands in for the 41 suppressed Answer_Tests/Cases/* lines. Kept as its own
# constant so the menu never silently loses the only remaining signpost to them.
_RESULTS_CONVENTION = (
    "stack-docs/Authoring/Answer_Tests/Cases/<TestName>.md — what STACK itself returns on its "
    "own test cases for one answer test (edge cases, known failures), for every test name "
    "(AlgEquiv, FacForm, NumSigFigs, Units, ...); build the path from the test's own name."
)


def _find_files(folder: str) -> list[str]:
    """Return every file under `folder`, as paths relative to `folder`, sorted for consistency."""
    found = []
    for dirpath, _dirnames, filenames in os.walk(folder):
        for filename in filenames:
            full_path = os.path.join(dirpath, filename)
            found.append(os.path.relpath(full_path, folder))
    return sorted(found)


def load_core_content() -> str:
    """
    RETIRED 2026-07-31 — returns "" because the folders it read are gone.

    It used to concatenate reference/stack-docs/core/ and
    reference/examples/core/ into the Author's system prompt on every single
    call: ~14,000 tokens, 55% of that prompt. Fourteen of its seventeen
    documents existed at the identical relative path in
    reference/stack-docs/cheat-sheets/ — the corpus the Retriever selects
    from per question — so the block was an older generation of the same
    idea running alongside its replacement, and the project's own measured
    retrieval data had already found the duplication was the largest single
    source of wasted fetches. The three docs with no cheat-sheet twin were
    index/overview pages; every one of the seventeen remains fetchable in
    full from reference/stack-docs/on-demand/, and the three example
    questions moved to reference/examples/on-demand/.

    Kept as a function rather than deleted: it is the seam a future
    always-injected block would go back through. Nothing should reinstate one
    without re-reading the above — tests/test_reference_loader.py pins the
    empty result for exactly that reason. (It had a second reason until
    2026-08-10: the "rag" reference mode branched on it. That mode is gone, so
    the seam is the only reason left.)
    """
    sections = []
    for folder in _CORE_FOLDERS:
        for relative_path in _find_files(folder):
            full_path = os.path.join(folder, relative_path)
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()
            sections.append(f"--- {relative_path} ---\n{content}")
    return "\n\n".join(sections)


def build_on_demand_menu() -> str:
    """
    List what's available on-demand — paths, not content — so the Author
    agent knows what it can ask for with the read_reference_file tool. Each
    path is followed by a short curated "when to use" hint where one exists
    (see ON_DEMAND_HINTS above) — bare paths alone weren't enough for the
    agent to reliably pick the right file for its topic.

    Two families of file are suppressed rather than listed — see
    _hidden_from_menu() above for which, and why the saving is worth more than
    the listing. Suppressed is not unreachable: read_reference_file still
    serves every one of them by exact path.

    This used to return "" in "rag" reference mode, where nothing was fetched
    by exact path at all. That mode was removed 2026-08-10, so the menu is now
    unconditional.
    """
    lines = []
    for prefix, folder in _ON_DEMAND_FOLDERS.items():
        # The person's pages too, without the ones they switched off (agents/reference_files.py).
        # Ordered as the folder walk always was, so an unchanged menu is byte-identical.
        relatives = [path[len(folder) + 1:] for path in reference_files.pages_in(folder)]
        for relative_path in sorted(relatives, key=lambda r: r.replace("/", os.sep)):
            # Forward slashes always, so the path looks the same on Windows and elsewhere.
            path = f"{prefix}/{relative_path}"
            if _hidden_from_menu(path):
                continue
            hint = ON_DEMAND_HINTS.get(path)
            lines.append(f"{path} — {hint}" if hint else path)
    lines.append(_RESULTS_CONVENTION)
    return "\n".join(lines)


def read_on_demand_file(requested_path: str) -> str:
    """
    Read one on-demand file by the path the agent requested, e.g.
    "stack-docs/Authoring/Variables.md" or "examples/some_example.xml".

    Returns the file's content, or a plain error message (not an XML/prompt
    injection risk, just a string) if the path is invalid — the agent can
    then adjust and try again, rather than the whole call crashing.

    Two more things it answers since 2026-10-01: MENU_PATH returns the
    on-demand menu itself, and a cheat-sheet path ("Authoring/Inputs/
    Matrix_input.md", optionally prefixed "cheat-sheets/") returns that
    sheet. The second fixes a silent failure the logs show four times: the
    Planner, quoting a path out of its sheet list, asked for a sheet and
    got "not a valid reference file path", because only the two on-demand
    roots were served.
    """
    path = requested_path.strip()
    if path.lower() == MENU_PATH:
        return (
            "The full STACK documentation and example questions, by path — read one with "
            "read_reference_file, using the path before the \"—\":\n\n" + build_on_demand_menu()
        )

    # Through agents/reference_files.py (2026-10-15): the person's own pages count, a page they
    # switched off reads as missing, and no path can leave the reference folders.
    prefix, _sep, remainder = path.partition("/")
    if prefix in _ON_DEMAND_FOLDERS and remainder:
        content = reference_files.text_of(f"{_ON_DEMAND_FOLDERS[prefix]}/{remainder}")
        if content is not None:
            return content

    sheet_path = path[len("cheat-sheets/"):] if path.startswith("cheat-sheets/") else path
    content = reference_files.text_of(f"{_CHEAT_SHEETS_FOLDER}/{sheet_path}") if sheet_path.endswith(".md") else None
    if content is not None:
        return content

    if prefix not in _ON_DEMAND_ROOTS or not remainder:
        return (
            f"Error: '{requested_path}' is not a valid reference file path. Paths must start "
            f"with 'stack-docs/' or 'examples/' (the path '{MENU_PATH}' lists them), or name a "
            f"cheat-sheet exactly as listed."
        )
    return f"Error: no file found at '{requested_path}'."


def _build_reference_block(paths: list, label: str) -> str:
    """
    Shared by build_already_fetched_preamble() and
    build_recommended_preamble() below — both just read a list of on-demand
    paths' content and wrap it under a differently-worded label so the
    agent can tell "someone already looked at this" apart from "Planner
    thinks this is relevant, but no one's opened it yet" (see
    agents/reference_cache.py's preamble() docstring). Returns "" for an
    empty list either way, so a caller can concatenate the result
    unconditionally.

    Reads each file fresh via read_on_demand_file() rather than caching
    content elsewhere — these are small local files, so re-reading them
    from disk here is free; the actual cost this avoids is the API
    round-trip an agent would otherwise spend asking for the same file
    again.
    """
    if not paths:
        return ""
    sections = [f"--- {path} ---\n{read_on_demand_file(path)}" for path in paths]
    return f"{label}:\n\n" + "\n\n".join(sections)


def build_already_fetched_preamble(paths: list) -> str:
    """
    Build the "you already have this, no need to re-fetch it" block passed
    to a later agent call in the same pipeline run (see
    agents/reference_cache.py). `paths` is expected already deduplicated,
    in first-fetched order.
    """
    return _build_reference_block(
        paths,
        "ALREADY-FETCHED REFERENCE MATERIAL (looked up earlier in this same "
        "task — you do not need to re-fetch these, though you can still use "
        "read_reference_file for anything else you need)",
    )


def build_previously_fetched_paths_only_preamble(paths: list) -> str:
    """
    A short "you looked these up before, in an earlier session" mention —
    PATHS ONLY, no content. Companion to build_already_fetched_preamble()
    above: that one is for fetches THIS session (full content, so the
    agent doesn't pay a tool round-trip to see something it already has in
    front of it); this one is for everything fetched in an EARLIER
    session, deliberately not re-embedded.

    WHY: agents/reference_cache.py's ReferenceCache.paths accumulates
    across a question's entire cross-session history, with nothing ever
    pruned — a question re-opened for editing many times keeps adding to
    it, forever. Re-embedding full content for all of it (as this project
    did before 2026-07-24) makes every future call pay, unconditionally,
    for everything any earlier session ever looked up — confirmed live
    that day: one 835KB reference file, fetched once during an early
    round of a many-times-reviewed question, was being re-embedded in full
    on every subsequent call for that question, forever, an outsized share
    of a real, unusually expensive round. A path-only mention here costs a
    few words; re-fetching it for real, if actually still needed, costs one
    cheap tool round-trip — a far better trade than paying for the whole
    file on every single future call whether or not it's relevant that
    round.
    """
    if not paths:
        return ""
    listing = "\n".join(f"- {path}" for path in paths)
    return (
        "REFERENCE MATERIAL LOOKED UP IN AN EARLIER SESSION ON THIS QUESTION (not "
        "re-embedded here, to keep this prompt from growing without bound as a "
        "question accumulates review rounds — call read_reference_file for any of "
        "these you actually need again this round):\n\n" + listing
    )


def build_recommended_preamble(paths: list) -> str:
    """
    Build the "Planner flagged this as relevant, though no one has actually
    looked at it yet" block (see agents/planner.py's "REFERENCE POINTERS"
    plan section and agents/reference_cache.py's preamble()). Kept under
    its own label, distinct from build_already_fetched_preamble()'s, so the
    agent can weigh a recommendation (a judgment call, possibly wrong)
    differently from material someone already confirmed relevant by
    actually fetching it.
    """
    return _build_reference_block(
        paths,
        "PLANNER-RECOMMENDED REFERENCE MATERIAL (Planner judged these "
        "relevant to this plan, but has not necessarily verified them "
        "itself — its content is included below so you don't need a "
        "separate tool round-trip to check, but use your own judgment "
        "about whether it's actually needed)",
    )
