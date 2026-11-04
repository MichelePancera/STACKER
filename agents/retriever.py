"""
The Retriever agent (the model Michele has been calling the "embedder").

WHAT IT DOES:
Given a plan for a STACK question — or, on a validation failure, the authored
fields plus the STACK-API feedback — it SELECTS which cheat-sheets from the
corpus (reference/stack-docs/cheat-sheets/) go in front of the Author. It does
not embed vectors, write questions, or rewrite sheets: it names sheet paths,
and a deterministic step pastes those sheets, verbatim, into the Author's
reference slot. Selecting nothing is a valid answer for a question with no
STACK-specific traps.

IN-MEMORY, NOT VIA GITHUB (2026-07-31):
This agent communicates by RETURNING values, never by reading or writing a git
branch. It takes a plan (or fields + feedback) as arguments and returns a
RetrieverResult the caller — agents/authoring_loop.py's loop — hands straight
to the Author. Git enters only at the Planner's commit boundary. See
PROJECT_LOG.md, 2026-07-31, "log = trace, not transport".

PROMOTED FROM run_retriever_loop_experiment.py:
The standalone harness proved this shape (retriever -> author -> STACK-API, in
memory, up to 3 rounds). This is the real, configurable version: the model is
resolved per call from live settings (agents/agent_settings.py registers
"retriever", Haiku by default), and the entire cheat-sheet corpus is built into
one cached system-prompt block, so re-selecting on a failure re-reads the cache
instead of paying to rebuild it.
"""

import os
import re
from dataclasses import dataclass, field
from typing import Optional

from agents.backend import AgentBackend, AgentResponse
from agents import reference_files
from agents.definitions import agent_prompt



# The system prompt itself is in definitions/agents/retriever/ (moved out of
# this file 2026-10-14, issue #13). Promoted verbatim from the co-authored
# draft (DRAFT_retriever_system_prompt.md); the MANIFEST and the full sheet
# corpus are appended to it at build time by build_system_prompt() below.


# --- The cheat-sheet corpus, as this person's agents read it ----------------------
#
# Through agents/reference_files.py since 2026-10-15: the app's sheets with the
# person's own changes, additions and switched-off sheets (the Documentation tab of
# the Agents page). Read on every call, not cached: a change reaches the next call,
# and reading ~65 small files costs milliseconds. Unchanged files give a
# byte-identical prompt, so the provider's prompt cache still hits.

SHEETS_FOLDER = "stack-docs/cheat-sheets"
_NOT_SHEETS = ("MANIFEST.md", "README.md")


def load_sheets() -> dict:
    """
    Every cheat-sheet, keyed by its manifest path (e.g.
    'Authoring/Inputs/Matrix_input.md', forward slashes, relative to the
    cheat-sheets dir). MANIFEST.md and README.md are the map, not sheets, so
    they're excluded; so is a sheet the person switched off.
    """
    sheets = {}
    for path in reference_files.pages_in(SHEETS_FOLDER):
        relative = path[len(SHEETS_FOLDER) + 1:]
        if relative.endswith(".md") and relative.rsplit("/", 1)[-1] not in _NOT_SHEETS:
            sheets[relative] = reference_files.text_of(path)
    return sheets


def load_manifest() -> str:
    """
    The cheat-sheet manifest — one row per sheet: path, summary, `covers` tags.

    Shared, not retriever-private: the Planner reads the same file to name
    sheets in its REFERENCE POINTERS (see agents/planner.py), and it matters
    that both agents are looking at ONE map. If Planner ever got a trimmed or
    separately-maintained copy, its suggestions would drift out of the
    vocabulary the Retriever actually resolves, and the mismatch would show up
    as silently-ignored pointers rather than as an error.

    The person's own changes count here too: a switched-off sheet's row goes,
    and each sheet they added gets a row (its first line as the summary).
    """
    manifest = reference_files.text_of(f"{SHEETS_FOLDER}/MANIFEST.md") or ""
    sheets = load_sheets()
    rows = []
    for line in manifest.splitlines():
        cell = line.split("|")[1].strip() if line.startswith("| `") else ""
        listed = cell.strip("`")
        if cell and listed.endswith(".md") and listed not in sheets:
            continue  # a sheet the person switched off
        rows.append(line)
    added = [relative for relative in sorted(sheets) if reference_files.page(f"{SHEETS_FOLDER}/{relative}").added]
    if added:
        rows += ["", "## Sheets this person added", "| Sheet | Summary | Covers |", "|---|---|---|"]
        for relative in added:
            first = next((line.strip("# ").strip() for line in sheets[relative].splitlines() if line.strip()), "")
            rows.append(f"| `{relative}` | {first} | |")
    return "\n".join(rows) + ("\n" if manifest.endswith("\n") else "")


def partition_sheet_paths(paths: list) -> tuple:
    """
    Split a list of reference paths into (sheet_paths, other_paths).

    Planner writes both kinds into one REFERENCE POINTERS list — a cheat-sheet
    ("Authoring/Inputs/Matrix_input.md") and a full on-demand doc
    ("stack-docs/Specialist_tools/JSXGraph/Binding.md") — and they go to
    completely different places: a sheet is a hint for the Retriever, an
    on-demand doc is pasted into the Author's own reference cache. Routing by
    RESOLUTION rather than by asking Planner to label them keeps the prompt to
    one section and makes a mislabelled path impossible: a path either names a
    real sheet or it doesn't.

    Tolerates a "cheat-sheets/" prefix and stray "./" — Planner is quoting
    paths out of the manifest, and a harmless prefix shouldn't silently
    demote a real sheet into an on-demand fetch that then 404s.
    """
    sheets = load_sheets()
    sheet_paths, other_paths = [], []
    for path in paths:
        candidate = path.strip().lstrip("./")
        if candidate.startswith("cheat-sheets/"):
            candidate = candidate[len("cheat-sheets/"):]
        if candidate in sheets:
            if candidate not in sheet_paths:
                sheet_paths.append(candidate)
        else:
            other_paths.append(path)
    return sheet_paths, other_paths


def build_system_prompt() -> str:
    """
    The retriever's full system prompt = the prompt body, then the MANIFEST
    (its selection guide), then every sheet in full. Rebuilt on every call
    (2026-10-15): the same files give the same bytes, so every call in a
    session — including a re-selection after a STACK-API failure — still hits
    the same prompt cache, and a person's change to a sheet or to the
    Retriever's own parts reaches its next call instead of the next restart.
    """
    sheets = load_sheets()
    sheet_blocks = "\n\n".join(
        f"===== SHEET: {path} =====\n{content.strip()}"
        for path, content in sorted(sheets.items())
    )
    return (
        f"{agent_prompt('retriever')}\n\n"
        f"========================= SHEET MANIFEST =========================\n\n"
        f"{load_manifest()}\n\n"
        f"========================= FULL CHEAT-SHEETS =========================\n\n"
        f"{sheet_blocks}\n"
    )


# --- The selection signal: one tool whose schema IS the corpus ---------------
#
# THE `SELECTED:` TEXT FORMAT THAT USED TO BE PARSED HERE WAS RETIRED
# 2026-08-11. Its parse_selected() silently dropped anything that wasn't a
# real sheet path — which was the right degradation, but live runs kept
# exercising it: across the 2026-08-01 and 2026-08-10 sittings the model
# emitted its own prompt scaffolding as paths six separate times
# (`</final_SELECTED>`, `</system_prompt>`, `</input_summary>`,
# `</final_answer>`, `</final>`) plus one plausible-but-nonexistent sheet
# (`CAS/Variables.md`). Same conversion as the Concierge (07-31) and the
# Planner (08-10), plus the Concierge's own bank_name-enum lesson one step
# further: the tool's schema lists the real corpus paths as an enum, so a
# scaffolding artifact or misremembered path is not dropped — it is
# UNREPRESENTABLE, rejected by the API's own schema validation before any
# code of ours runs.


def build_select_sheets_tool() -> dict:
    """
    The one tool the retriever answers with. Built from the live corpus, so
    the schema's enum and the sheets in the prompt can never disagree; ~550
    tokens of enum against a ~37.6k prompt, cached with everything else.
    """
    return {
        "name": "select_sheets",
        "description": (
            "Submit your selection: the cheat-sheets to put in front of the "
            "writer, in reading order. Call exactly once; an empty list means "
            "no sheet applies."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string", "enum": sorted(load_sheets())},
                    "description": "Manifest paths of the chosen sheets, in reading order.",
                },
            },
            "required": ["paths"],
        },
    }


@dataclass
class _SelectionOutcome:
    """Where the executor lands the selection. `paths` is None until select_sheets is actually called."""
    paths: Optional[list] = None


def build_selection_executor() -> tuple:
    """
    (executor, outcome) for one select_references() call — same pattern as
    agents/concierge.py's and agents/planner.py's signal executors. The enum
    already guarantees every path names a real sheet, so the executor only
    dedupes (order preserved) and records. A second call overwrites the
    first, deliberately: the model correcting itself mid-turn should win.
    """
    outcome = _SelectionOutcome()

    def _execute(tool_name: str, tool_input: dict) -> str:
        if tool_name != "select_sheets":
            return f"Error: unknown tool '{tool_name}'."
        deduped = []
        for path in tool_input.get("paths", []):
            if path not in deduped:
                deduped.append(path)
        outcome.paths = deduped
        return f"Selection recorded ({len(deduped)} sheet(s))."

    return _execute, outcome


def paste_reference(paths: list, sheets: dict) -> str:
    """
    The selected sheets, pasted verbatim and ready to drop into the Author's
    reference slot — each under a '===== <path> =====' header, in the order
    given. Empty string when nothing was selected (the caller decides what note
    to show the Author in that case).
    """
    if not paths:
        return ""
    return "\n\n".join(f"===== {path} =====\n{_without_front_matter(sheets[path]).strip()}" for path in paths)


# A sheet's opening `---` block (title, summary, covers, source, stale) is for
# the picker's manifest, not the Author: 12% of the four sheets pasted on
# 2026-10-20, and Parsons' "stale" note there was itself out of date.
# Michele, 2026-10-21: the Author gets the sheet without it.
_FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)


def _without_front_matter(sheet_text: str) -> str:
    """The sheet without its opening `---` block."""
    return _FRONT_MATTER.sub("", sheet_text, count=1)


def pasted_sheet_paths(reference_text: str) -> list:
    """The sheet paths paste_reference() put in `reference_text`, read back from its headers."""
    return re.findall(r"^===== (.+?) =====$", reference_text or "", re.M)


def sheets_not_in(reference_text: str, already: str) -> str:
    """The sheets pasted in `reference_text` that `already` doesn't hold, pasted the same way."""
    have = set(pasted_sheet_paths(already))
    sections = re.split(r"\n\n(?====== .+? =====$)", reference_text or "", flags=re.M)
    return "\n\n".join(section for section in sections
                       if pasted_sheet_paths(section) and pasted_sheet_paths(section)[0] not in have)


# --- Running the agent --------------------------------------------------------

@dataclass
class RetrieverResult:
    """
    One retriever call's outcome, returned to the loop in memory.

    `selected`       sheet paths chosen via the select_sheets tool, in order.
                     (There is no `unknown` field any more — the tool schema's
                     enum makes a nonexistent path unrepresentable.)
    `reference_text` those sheets pasted verbatim, ready for the Author's slot.
    `signalled`      False when the model never called select_sheets at all —
                     treated as an empty selection, but surfaced so the trace
                     shows a degraded call rather than a deliberate "(none)".
    `response`       the raw AgentResponse (tokens, timing, cost, text) for the trace.
    """
    selected: list = field(default_factory=list)
    reference_text: str = ""
    signalled: bool = True
    response: Optional[AgentResponse] = None


_FIX_MODE_TEMPLATE = (
    "A question was authored from the plan below and FAILED the STACK "
    "validation engine. Given the authored fields and the engine's feedback, "
    "select the cheat-sheets whose gotchas bear on this failure.\n\n"
    "PLAN:\n{plan}\n\n"
    "AUTHORED FIELDS:\n{fields}\n\n"
    "STACK-API FEEDBACK:\n{feedback}"
)

# Appended to either mode's message when Planner named sheets of its own.
# Deliberately worded as evidence, not instruction: these arrive already
# resolved against the real corpus (partition_sheet_paths), so every path here
# names a sheet that exists — the only open question is whether it still fits.
_SUGGESTIONS_TEMPLATE = (
    "\n\nSHEETS THE PLANNER SUGGESTED, from its knowledge of what this question "
    "is pedagogically for:\n{paths}\n"
    "Weigh these as informed hints, not instructions. Include one unless you "
    "can see it doesn't apply, and add whatever else the question needs — the "
    "planner names what it thought of, never the full set."
)


def select_references(
    backend: AgentBackend,
    *,
    plan: str,
    fields: Optional[str] = None,
    feedback: Optional[str] = None,
    suggested: Optional[list] = None,
) -> RetrieverResult:
    """
    Run the retriever and return its selection in memory.

    PLANNING mode (the default): pass just `plan` — it reasons from the plan's
    intent about which constructs the question needs. FIX mode: also pass the
    authored `fields` and the STACK-API `feedback` — it reads what's actually
    present and what the engine complained about, and selects for that failure.

    `suggested` is any sheet Planner named in its REFERENCE POINTERS (see
    agents/planner.py, and partition_sheet_paths() above). It is appended to
    the user message as a hint, NOT merged into the result: the retriever still
    decides, so a stale pointer on a plan that has since changed can be
    dropped. Planner is worth listening to here because it knows what the
    question is FOR — the pedagogical intent behind a grading choice — which
    the retriever can only infer from the plan's wording.

    `backend` is built by the caller via agents/backend_router.build_backend(
    agent_name="retriever"), so the model follows live settings like every
    other agent.
    """
    sheets = load_sheets()
    if fields is not None or feedback is not None:
        user_message = _FIX_MODE_TEMPLATE.format(
            plan=plan, fields=fields or "", feedback=feedback or ""
        )
    else:
        user_message = plan
    if suggested:
        user_message += _SUGGESTIONS_TEMPLATE.format(paths="\n".join(suggested))

    executor, outcome = build_selection_executor()
    response = backend.generate(
        system_prompt=build_system_prompt(),
        user_message=user_message,
        agent_label="retriever",
        tools=[build_select_sheets_tool()],
        tool_executor=executor,
        # The selection IS the answer: once select_sheets has run, the call
        # is over. Without this the loop sent "Selection recorded" back and
        # asked the model for a closing reply it had no reason to write —
        # Haiku answered with an empty message, which crashed the whole build
        # session (three times 2026-08-13, again 2026-08-24 with the one free
        # re-ask empty too). See AgentBackend.generate()'s terminal_tools.
        terminal_tools={"select_sheets"},
    )
    # A call that never reached the tool degrades to "nothing selected" —
    # same behavior the old text parser had for a response with no
    # SELECTED: block — but `signalled` records the difference for the trace.
    selected = outcome.paths if outcome.paths is not None else []
    return RetrieverResult(
        selected=selected,
        reference_text=paste_reference(selected, sheets),
        signalled=outcome.paths is not None,
        response=response,
    )
