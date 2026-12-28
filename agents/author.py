"""
The Author agent.

WHAT IT DOES:
Given a plan, produce one STACK question's complete structured fields (see
agents/author_fields.py) — question variables, question text, general
feedback, question note, every input, AND every input's real PRT and the
qtest cases that prove it. Never XML: agents/question_assembler.py (via
agents/prt_qtest_format.py) is the only thing that turns those fields into
real, Moodle-importable XML.

FULL SCOPE, ONE AGENT (2026-07-31 — see PROJECT_LOG.md, "Retired the
Reviewer; the Author owns the whole question"):
This used to be half a question. Between 2026-07-17 and 2026-07-31 the
Author wrote only the content fields and stated one `ANSWERTEST:` per
input, while a separate Reviewer agent built the real PRT/qtest logic on
top and a deterministic placeholder stood in until it did. That split is
gone: the same agent that decides what the question asks now decides how
it is graded and proves it with qtests, because those are one judgment,
not two — splitting them meant the grading was designed by whoever had
never seen the question take shape. What the Reviewer used to catch that
code cannot re-homes to people, not to another model: pedagogically-off
goes to the user and Planner in the review conversation, visual/rendering
goes to the UI preview and the user's own eyes.

REFERENCE MATERIAL: the Retriever (agents/retriever.py) runs before every
Author call and picks the cheat-sheets this question needs; they ride as
the system prompt's second, separately cached block (see
agents/question_editor.py). read_reference_file fetches anything else; its
path `menu` lists every document (agents/reference_loader.py).

write_question() below is used only by scripts/run_experiment.py's
standalone baseline. The pipeline goes through agents/question_editor.py's
propose_question_change(), which uses this file's system prompt and lets
the Author answer with a diff or a full rewrite.

THE PROMPT (rewritten 2026-10-02, cleanup review C7 + C8, with Michele):
one line per rule, no stories, nothing the code already does, house rules
from AUTHORING_RULES.md included. 9.4k tokens before, ~1.6k after. Keep it
that way: a new rule earns one line, and a rule the code can enforce goes
into the code instead.
"""

import functools
import re
from typing import Optional

from agents.backend import AgentBackend, AgentResponse
from agents.definitions import agent_prompt
from agents.issue_context import READ_ISSUE_TOOL, execute_read_issue_tool
from agents.materials import MATERIAL_TOOL_NAMES, READ_MATERIAL_TOOL, SEARCH_MATERIALS_TOOL, execute_material_tool
from agents.moodle_import_defaults import INPUT_DEFAULTS
from agents.question_settings import settings_for_the_author
from agents.reference_loader import MENU_PATH, read_on_demand_file
from agents.rules import with_rules


# The Author's whole system prompt is in definitions/agents/author/, in parts (moved
# out of this file 2026-10-14, issue #13). Rewritten 2026-10-02 with Michele
# (cleanup review C7 + C8): one line per rule, no backstory (the log has
# it), nothing the code already does (CDATA, answer notes, qtest scores),
# and his house rules from AUTHORING_RULES.md wired in. The documentation
# menu sits behind read_reference_file's `menu` path, as for the Planner.


def build_author_system_prompt(bank_root: Optional[str] = None) -> str:
    """
    The Author's system prompt: its parts (the worked example is one since
    2026-10-15), the input options filled in. Every caller goes through here (write_question() below and
    agents/question_editor.py's propose_question_change()), so the prompt is
    byte-identical across calls and shares one cache entry.
    """
    # Then the person's and this bank's rules (agents/rules.py, issue #13);
    # the Author never talks with the person, so it never asks about their order.
    return with_rules(agent_prompt(
        "author",
        # The keys agents/author_fields.py accepts, so the two can't drift apart.
        question_settings=settings_for_the_author(),
        input_option_keys=", ".join(f"`{key.upper()}:`" for key, _ in INPUT_DEFAULTS),
    ), bank_root, can_ask=False)


# The tool definition the Anthropic API needs to know this tool exists.
# The actual logic lives in agents/reference_loader.py, not here.
READ_REFERENCE_FILE_TOOL = {
    "name": "read_reference_file",
    "description": (
        "Read one STACK reference file (a cheat-sheet, a documentation page "
        "or an example question) by its exact path. The path 'menu' lists "
        "every document."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "The exact path from the reference material list, e.g. 'stack-docs/Authoring/Inclusions.md'.",
            }
        },
        "required": ["path"],
    },
}


# With the docs_reader tool on (agents/docs_reader.py, 2026-11-04): the Author asks the reference desk in
# place of opening files, as Small steps' authors write an ASK line. The same desk, the same answers.
ASK_DOCS_TOOL = {
    "name": "ask_docs",
    "description": (
        "Ask about STACK in plain words (\"how do I show a part only after the student picks an "
        "option?\"); the answer is lines quoted from STACK's documentation."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"question": {"type": "string", "description": "What you need to know, in one sentence."}},
        "required": ["question"],
    },
}
# What the Author is told with the docs reader on (Michele approved it, 2026-11-04), in the task, since its
# instructions' Reference part still describes read_reference_file.
ASK_DOCS_OFFER = ("STACK's documentation in this build: what this question needs comes quoted with these "
                  "instructions; for anything else call `ask_docs` with your question, and the answer comes back "
                  "quoted. `read_reference_file` isn't part of this build.")


# With the maxima_eval tool on (agents/maxima_eval.py, the AI author's block too since 2026-11-29): the Author
# tries its Maxima on the local engine inside the same call, as Small steps' Maxima author writes EVAL lines.
# On the factorising question of 2026-11-29 it would have shown `(2*x-8)*(2*x+8)` before the build did.
# DRAFT for Michele: the description is the only text the Author reads about it.
TRY_MAXIMA_TOOL = {
    "name": "try_maxima",
    "description": (
        "Run Maxima on STACK's engine before you reply: your question variables, then an expression; you get the "
        "expression's value on 3 variants, or the engine's error."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "question_variables": {"type": "string", "description": "The question variables to run first, as in QUESTIONVARIABLES."},
            "expression": {"type": "string", "description": "Maxima whose value you want, e.g. [ta2, factor(q2)]."},
        },
        "required": ["expression"],
    },
}


def _execute_tool(tool_name: str, tool_input: dict, bank_root: Optional[str] = None, ask_docs=None,
                  try_maxima=None) -> str:
    """Called by the backend whenever the Author agent uses a tool."""
    if tool_name == "ask_docs" and ask_docs is not None:
        return ask_docs(str(tool_input.get("question", "")))
    if tool_name == "try_maxima" and try_maxima is not None:
        return try_maxima(str(tool_input.get("question_variables", "") or ""), str(tool_input.get("expression", "")))
    if tool_name == "read_reference_file" and ask_docs is None:
        return read_on_demand_file(tool_input["path"])
    if tool_name == "read_issue":
        return execute_read_issue_tool(tool_input, bank_root=bank_root)
    # The person's materials, as the Planner has them (Michele, 2026-10-23: every agent can check them).
    if tool_name in MATERIAL_TOOL_NAMES:
        return execute_material_tool(tool_name, tool_input, bank_root)
    return f"Error: unknown tool '{tool_name}'."


# The Author's tools, in the build (agents/question_editor.py) and the standalone write_question below.
AUTHOR_TOOLS = [READ_REFERENCE_FILE_TOOL, READ_ISSUE_TOOL, READ_MATERIAL_TOOL, SEARCH_MATERIALS_TOOL]


def _tool_executor(bank_root: Optional[str] = None):
    """
    Bind _execute_tool to a specific bank, so an on-demand read_issue call
    resolves the issue number against the bank THIS session is actually
    working in, not whichever bank QUESTION_BANK_ROOT happens to default
    to. Confirmed live 2026-07-20: without this, Planner's own forced
    issue context (agents/issue_context.py's fetch_issue_context_block(),
    already bank-scoped) was correct, but a follow-up on-demand read_issue
    tool call silently fetched the SAME issue NUMBER from the wrong bank —
    an unrelated, already-merged issue — because every caller of
    _execute_tool left bank_root at its default of None.
    """
    return functools.partial(_execute_tool, bank_root=bank_root)


def author_tools(bank_root: Optional[str] = None, ask_docs=None, try_maxima=None) -> tuple:
    """
    (tools, executor) for one Author call: AUTHOR_TOOLS as always, or with `ask_docs` (the reference
    desk's answer, agents/docs_reader.py) the ask_docs tool in read_reference_file's place; with
    `try_maxima` (question variables, expression -> the engine's values; the maxima_eval tool) try_maxima too.
    """
    if ask_docs is None and try_maxima is None:
        return AUTHOR_TOOLS, _tool_executor(bank_root)
    tools = list(AUTHOR_TOOLS) if ask_docs is None else (
        [ASK_DOCS_TOOL] + [tool for tool in AUTHOR_TOOLS if tool is not READ_REFERENCE_FILE_TOOL])
    if try_maxima is not None:
        tools.append(TRY_MAXIMA_TOOL)
    return tools, functools.partial(_execute_tool, bank_root=bank_root, ask_docs=ask_docs, try_maxima=try_maxima)


def extract_fetched_paths(tool_calls_detail: Optional[list]) -> list:
    """
    Pull the reference-file paths back out of an AgentResponse's
    tool_calls_detail (see agents/backend.py) — the one place that knows
    read_reference_file's shape is {"path": "..."}, since this module is
    the one that defines that tool. Used by agents/reference_cache.py to
    build up the set of files already fetched somewhere earlier in the
    same pipeline run, so a later agent call doesn't pay to re-fetch them.

    The documentation menu (MENU_PATH) is a lookup, not a document: it is
    left out, so it never comes back as "already fetched" content pasted
    into every later call (see agents/reference_loader.py's MENU_PATH).
    """
    if not tool_calls_detail:
        return []
    return [
        call["input"]["path"]
        for call in tool_calls_detail
        if call["name"] == "read_reference_file"
        and str(call["input"].get("path", "")).strip().lower() != MENU_PATH
    ]


_DEVIATIONS_MARKER = re.compile(r"\bDEVIATIONS:\s*")


def _split_deviations(response: AgentResponse) -> AgentResponse:
    """
    Split a "DEVIATIONS:" section (see the prompt's Plan rules) out of
    Author's raw response text, in place: response.text becomes just the
    XML, and response.deviations carries whatever Author reported (empty
    string if there was no such section — the normal case for a plain
    topic with no plan, where there's nothing to deviate from).
    """
    match = _DEVIATIONS_MARKER.search(response.text)
    if match:
        response.deviations = response.text[match.end():].strip()
        response.text = response.text[:match.start()].strip()
    return response


def write_question(
    backend: AgentBackend, topic: str, already_fetched: str = "", bank_root: Optional[str] = None,
) -> AgentResponse:
    """
    Ask the Author agent to produce one complete STACK question about `topic`.
    Returns the XML text plus token usage (see agents/backend.py) — usage is
    summed across any reference-file lookups the agent made along the way.

    `already_fetched`, if given, is a preamble (see
    agents/reference_loader.py's build_already_fetched_preamble) listing
    reference material some earlier agent in this same pipeline run already
    looked up — prepended to the user message so Author doesn't pay for a
    redundant tool round-trip to re-fetch it. Empty string (the default)
    adds nothing.

    `bank_root` — which question bank's issues the read_issue tool should
    resolve numbers against (see _tool_executor() above); this standalone
    entry point has no real session/bank behind it (see this function's own
    "only used by scripts/run_experiment.py" note below), so it defaults to None.
    """
    system_prompt = build_author_system_prompt(bank_root)
    user_message = f"{already_fetched}\n\n{topic}" if already_fetched else topic
    response = backend.generate(
        system_prompt=system_prompt,
        user_message=user_message,
        tools=AUTHOR_TOOLS,
        tool_executor=_tool_executor(bank_root),
        agent_label="author",
    )
    return _split_deviations(response)
