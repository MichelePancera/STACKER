"""
Standalone experiment: the retriever -> Author -> STACK-API loop, on FIELDS.

WHAT THIS IS (and is NOT):
A throwaway harness to test the new LLM-selector retriever (the model Michele
has been calling the "embedder") feeding the new full-scope Author, against a
REAL plan pulled from a question's logs. Per the 2026-07-30 design.

Both halves run the LIVE prompts: the retriever's from agents/retriever.py,
the Author's from agents/author.py, with the chosen sheets sent the way the
pipeline sends them (a second system block, behind the same heading). Until
2026-10-01 the Author half read a hand-kept copy, DRAFT_author_system_prompt.md,
which had drifted six weeks behind the real prompt: a harness measuring a
prompt the pipeline no longer uses gives numbers that look real and mean
nothing (the retriever's copy went the same way, 2026-08-01). To try an
Author prompt variant WITHOUT touching the pipeline, save the live one,
edit the copy, and pass it back:
    python scripts/run_retriever_loop_experiment.py --print-author-prompt > variant.md
    python scripts/run_retriever_loop_experiment.py --author-prompt variant.md

It is deliberately NOT wired into the real pipeline: no Concierge, no Planner,
no branches/PRs. It reads one plan, runs the loop below, prints a
trace, and reports the dollar cost. Nothing is committed anywhere.

THE LOOP (max 3 attempts, all on fields):

    plan
      -> retriever (Haiku): reads the MANIFEST + all cheat-sheets, emits a
         SELECTED: list of sheet paths (reasoning from the plan's intent)
      -> those sheets are pasted, verbatim, into the Author's second
         system block (as in agents/authoring_loop.py)
      -> Author (Sonnet, low effort): writes the full fields (question text,
         variables, inputs, PRTs, qtests)
      -> parse_author_fields -> assemble_xml -> check_question
      -> PASS? stop.
         FAIL? re-run the retriever in FIX mode (given the authored fields +
         the STACK-API feedback, it re-selects sheets), the Author re-writes
         with the feedback, re-check. Up to 3 attempts total.

Michele's explicit design choices baked in here:
- On the FIRST API failure, the RETRIEVER is re-run (not just the Author) —
  with the full authored fields and the API feedback (2026-07-30).
- The retriever is a pure SELECTOR: it outputs sheet PATHS; this script does
  the verbatim paste, so a small model can't mangle sheet text.

Run it (costs real money + needs the STACK-API Docker containers up):
    python scripts/run_retriever_loop_experiment.py [path/to/<question>_logs.md]
Defaults to the eigenvalues_2x2 question in the Test bank, whose first planner
entry is a clean from-scratch plan.
"""

import argparse
import os
import re
import sys

from dotenv import load_dotenv

# This script lives in scripts/, one level below the project root: put the
# root on the import path so `from agents ...` works when it's run as
# `python scripts/run_retriever_loop_experiment.py`.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

from agents.agent_settings import live_settings  # noqa: E402
from agents.author import (  # noqa: E402
    READ_REFERENCE_FILE_TOOL, _tool_executor, build_author_system_prompt as live_author_prompt,
)
from agents.author_fields import parse_author_fields  # noqa: E402
from agents.authoring_loop import _join_reference_sections  # noqa: E402
from agents.backend_router import build_backend  # noqa: E402
from agents.pricing import estimate_cost_usd  # noqa: E402
from agents.question_assembler import assemble_xml  # noqa: E402
from agents.question_banks import resolve_bank_path  # noqa: E402
from agents.retriever import (  # noqa: E402
    build_select_sheets_tool, build_selection_executor, build_system_prompt, load_sheets,
    paste_reference,
)
from agents.stack_api_client import StackApiClient  # noqa: E402


# --- Configuration (Michele's calls, 2026-07-30) -----------------------------

RETRIEVER_MODEL = "claude-haiku-4-5"   # fast + cheap; Haiku takes no effort param
AUTHOR_MODEL = "claude-sonnet-5"
AUTHOR_EFFORT = "low"                  # "author should be sonnet low effort"
MAX_ATTEMPTS = 3

# The question this harness reads a plan from when given no argument. Only the
# path INSIDE a bank is fixed here; which bank, and where it is checked out,
# comes from question_banks.json like everywhere else (agents/question_banks.py).
# It used to be a full absolute path beginning "C:\\Users\\ACER\\..." — which
# meant this script only ran on one machine, against the project's own rule
# that no environment-specific value is hardcoded (see CLAUDE.md,
# "Infrastructure"). Pass any logs file or plan file as argv[1] to override.
_DEFAULT_BANK = "test-stack-questions"
_DEFAULT_QUESTION = os.path.join(
    "questions", "linear-algebra", "eigenvalues_2x2_characteristic_polynomial",
    "eigenvalues_2x2_characteristic_polynomial_logs.md",
)


def _default_logs() -> str:
    """
    Resolve the default plan source, or explain what to do instead.

    Deliberately not resolved at import time: a missing/renamed bank should
    fail with a readable message when the harness is actually RUN with no
    argument, not break importing the module for someone who was going to
    pass their own path anyway.
    """
    try:
        return os.path.join(resolve_bank_path(_DEFAULT_BANK), _DEFAULT_QUESTION)
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(
            f"No default plan source: {exc}\n"
            f"Pass a question's *_logs.md (or any plain plan file) as the first argument."
        )


# --- Prompts: the live retriever and the live Author ---------------------------

def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _load_sheets() -> dict:
    """The real corpus loader — see agents/retriever.py's load_sheets()."""
    return load_sheets()


def build_retriever_system_prompt(sheets: dict) -> str:
    """
    The retriever's REAL system prompt, straight from agents/retriever.py.

    This used to rebuild it here from DRAFT_retriever_system_prompt.md, with a
    private copy of the corpus loader and the manifest/sheet concatenation.
    That made sense while the retriever existed only as a draft — but it was
    promoted into agents/retriever.py on 2026-07-31, and the two copies then
    drifted (by 2026-08-01 the draft was missing the planner-suggestion rule
    entirely). A harness measuring a prompt the pipeline no longer uses
    produces numbers that look real and mean nothing, so it now measures the
    live one. `sheets` is ignored, kept only so callers need not change.
    """
    return build_system_prompt()


def author_reference_block(selected_paths: list, sheets: dict):
    """
    The Author's second system block: the selected sheets pasted verbatim,
    behind the same heading the pipeline uses (agents/authoring_loop.py), or
    None when the retriever chose nothing, which is also what the pipeline
    sends then.
    """
    return _join_reference_sections(paste_reference(selected_paths, sheets), "") or None


# --- Pulling the initial plan out of a question's logs -----------------------

def extract_initial_plan(logs_path: str) -> str:
    """
    The plan text from the FIRST real planner entry in a question's _logs.md —
    the '## Entry N — planner (timestamp)' heading (NOT 'planner · review'),
    whose body is a fenced ```text ...``` block. This is the "initial plan in
    the logs" Michele pointed at.
    """
    text = _read(logs_path)
    entries = re.split(r"(?m)^## Entry ", text)
    # Since 2026-10-09 the approved plan's entry is labelled 'planner · plan
    # locked', and a later plain 'planner' entry holds only the line "Wrote the
    # current-state plan description..." (the final description's commit). So
    # the first 'plan locked' entry wins; the plain heading is the fallback for
    # logs written before then. Taking the plain one first fed every run of the
    # 2026-10-13 A/B that one line as its whole plan.
    for heading in (r"\d+ — planner · plan locked \(", r"\d+ — planner \("):
        for entry in entries:
            header = entry.splitlines()[0] if entry else ""
            if re.match(heading, header):
                match = re.search(r"```text\s*\n(.*?)```", entry, re.DOTALL)
                if match:
                    return match.group(1).strip()
    raise ValueError(f"No plain 'planner' entry with a ```text``` plan block found in {logs_path}")


# --- Running the retriever (tool-call selection, same as the live pipeline) ---

def _run_retriever(backend, system_prompt: str, user_message: str):
    """
    One retriever call, returning (response, selected_paths). Since 2026-08-11
    the selection arrives via the select_sheets tool (enum of the real corpus
    — see agents/retriever.py), not a parsed `SELECTED:` text block, so this
    harness passes the same tool and executor the live pipeline does.
    """
    executor, outcome = build_selection_executor()
    response = backend.generate(
        system_prompt=system_prompt,
        user_message=user_message,
        agent_label="retriever",
        tools=[build_select_sheets_tool()],
        tool_executor=executor,
        # As the live select_references() does since 2026-08-24: the tool call
        # IS the answer. Without this the harness asked for a closing reply,
        # Haiku sent an empty one, and 9 of 10 runs of the 2026-10-13 A/B crashed.
        terminal_tools={"select_sheets"},
    )
    return response, outcome.paths if outcome.paths is not None else []


def _run_author(backend, system_prompt: str, reference_block, user_message: str):
    # The same reference tool the real pipeline gives the Author (added
    # 2026-08-01): the prompt tells the Author read_reference_file exists,
    # so running it without the tool would advertise a capability it cannot
    # use — and the failure would look like a bad Author, not a bad harness.
    return backend.generate(
        system_prompt=system_prompt,
        system_prompt_tail=reference_block,
        user_message=user_message,
        agent_label="author",
        tools=[READ_REFERENCE_FILE_TOOL],
        tool_executor=_tool_executor(),
    )


def _response_cost(response) -> float:
    return estimate_cost_usd(
        model=response.model,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cache_creation_input_tokens=response.cache_creation_input_tokens,
        cache_read_input_tokens=response.cache_read_input_tokens,
        cache_ttl=response.cache_ttl,
    )


def run_loop(plan: str, author_prompt: str, author_model: str = AUTHOR_MODEL) -> None:
    """Run the loop, always reporting cost on the way out (pass, fail, or crash)."""
    responses = []
    try:
        _run_loop(plan, author_prompt, responses, author_model)
    finally:
        if responses:
            _report_cost(responses)


def _run_loop(plan: str, author_prompt: str, responses: list, author_model: str = AUTHOR_MODEL) -> None:
    sheets = _load_sheets()
    retriever_system = build_retriever_system_prompt(sheets)
    retriever_backend = build_backend(model=RETRIEVER_MODEL)
    author_backend = build_backend(model=author_model, effort=AUTHOR_EFFORT)
    print(f"Author model: {author_model}, effort {AUTHOR_EFFORT}")
    api = StackApiClient()

    print(f"Loaded {len(sheets)} cheat-sheets.")
    print("=" * 72)
    print("PLAN:")
    print(plan)
    print("=" * 72)

    # Attempt 1 runs the retriever in PLANNING mode (reason from the plan).
    # Every later attempt runs it in FIX mode (the authored fields + the API
    # feedback), per Michele's "re-run the retriever on the first API failure".
    retriever_message = plan
    previous_author_text = None
    previous_feedback = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"\n########## ATTEMPT {attempt}/{MAX_ATTEMPTS} ##########\n")

        # --- Retriever: pick the sheets ---
        mode = "PLANNING" if attempt == 1 else "FIX"
        print(f"[retriever · {mode} mode]")
        r_response, selected = _run_retriever(retriever_backend, retriever_system, retriever_message)
        responses.append(("retriever", attempt, r_response))
        # No unknown-path branch any more: the tool schema's enum makes a
        # path outside the corpus unrepresentable (see agents/retriever.py).
        print(f"  -> {len(selected)} sheet(s) pasted for the Author: {selected}")

        # --- Author: write the fields ---
        reference_block = author_reference_block(selected, sheets)
        if attempt == 1:
            author_message = plan
        else:
            author_message = (
                f"{plan}\n\n"
                f"You previously produced the fields below, and they FAILED the STACK "
                f"validation engine. Produce a corrected, complete fields response that "
                f"fixes the reported problems. Output the full fields again, not a diff.\n\n"
                f"YOUR PREVIOUS FIELDS:\n{previous_author_text}\n\n"
                f"STACK-API FEEDBACK:\n{previous_feedback}"
            )
        print("[author]")
        a_response = _run_author(author_backend, author_prompt, reference_block, author_message)
        responses.append(("author", attempt, a_response))
        author_text = a_response.text
        print(f"  author wrote {len(author_text)} chars of fields "
              f"in {a_response.duration_seconds:.1f}s.")

        # --- Parse + assemble + check ---
        # A ValueError anywhere in parse OR assemble is a real, actionable
        # failure (a malformed field, a bad PRT/QTEST spec) — it becomes the
        # next attempt's feedback rather than crashing the run.
        _save(f"attempt{attempt}_fields.txt", author_text)
        result_passed = False
        try:
            fields = parse_author_fields(author_text)
            # The DEVIATIONS section is where the Author reports what it found
            # hard or couldn't do faithfully — the "difficult parts" to watch.
            if fields.deviations:
                print("  AUTHOR DEVIATIONS (what it found hard / departed from):")
                print(_indent(fields.deviations, "    "))
            print(f"  inputs: {[(i.name, i.type, i.answertest) for i in fields.inputs]}")
            print(f"  PRT spec: {len(fields.prt_spec)} chars, "
                  f"QTEST spec: {len(fields.qtest_spec)} chars")
            xml = assemble_xml(fields, question_title="Retriever-loop experiment")
            _save(f"attempt{attempt}.xml", xml)
        except ValueError as e:
            messages = [f"The fields could not be parsed/assembled into a question: {e}"]
            print(f"  PARSE/ASSEMBLE FAILED: {e}")
        else:
            result = api.check_question(xml)
            result_passed = result.passed
            messages = result.messages
            if result.connection_error:
                print(f"\n!! STACK-API could not be reached: {result.connection_error}")
                print("   Is the STACK-API Docker stack up? (README step 4)")
                return
            print(f"  STACK-API check: {'PASSED' if result_passed else 'FAILED'}")
            for message in messages:
                print(f"    {message}")

        if result_passed:
            print(f"\n=== PASSED on attempt {attempt}. ===")
            return

        # Set up the next attempt's FIX-mode inputs.
        previous_author_text = author_text
        previous_feedback = "\n".join(messages)
        retriever_message = (
            "A question was authored from the plan below and FAILED the STACK "
            "validation engine. Given the authored fields and the engine's feedback, "
            "select the cheat-sheets whose gotchas bear on this failure.\n\n"
            f"PLAN:\n{plan}\n\n"
            f"AUTHORED FIELDS:\n{previous_author_text}\n\n"
            f"STACK-API FEEDBACK:\n{previous_feedback}"
        )

    print(f"\n=== Did not pass within {MAX_ATTEMPTS} attempts. ===")


# --- Small helpers -----------------------------------------------------------

def _indent(text: str, prefix: str = "    ") -> str:
    return "\n".join(prefix + line for line in text.splitlines())


def _save(name: str, content: str) -> None:
    """Write an artifact into the scratchpad so a run's output can be inspected."""
    scratch = os.environ.get("CLAUDE_SCRATCHPAD") or os.path.join(_PROJECT_ROOT, "_experiment_out")
    os.makedirs(scratch, exist_ok=True)
    with open(os.path.join(scratch, name), "w", encoding="utf-8") as f:
        f.write(content)


def _report_cost(records: list) -> None:
    """
    Break down time, tokens, and cost per agent per loop (attempt), then
    subtotal per agent, then the grand total. `records` is a list of
    (agent_name, attempt, AgentResponse).
    """
    def line(label: str, r) -> str:
        return (
            f"{label:<20} {r.model:<16} {r.duration_seconds:>5.1f}s  "
            f"in={r.input_tokens:>5} out={r.output_tokens:>5} "
            f"cw={r.cache_creation_input_tokens:>6} cr={r.cache_read_input_tokens:>6}  "
            f"${_response_cost(r):.4f}"
        )

    total = sum(_response_cost(r) for _, _, r in records)
    total_time = sum(r.duration_seconds for _, _, r in records)
    ttl = records[0][2].cache_ttl if records else "?"
    print("\n" + "=" * 88)
    print(f"COST/TIME — total ${total:.4f}, {total_time:.1f}s in models, "
          f"{len(records)} call(s), cache {ttl}")

    print("\nPer loop (attempt):")
    for attempt in sorted({a for _, a, _ in records}):
        rows = [(agent, r) for agent, a, r in records if a == attempt]
        sub = sum(_response_cost(r) for _, r in rows)
        sub_t = sum(r.duration_seconds for _, r in rows)
        print(f"  Attempt {attempt}:  {sub_t:.1f}s  ${sub:.4f}")
        for agent, r in rows:
            print("    " + line(agent, r))

    print("\nPer agent (all loops):")
    for agent_name in ("retriever", "author"):
        rows = [r for agent, _, r in records if agent == agent_name]
        if not rows:
            continue
        print(
            f"  {agent_name:<10} {len(rows)} call(s)  {sum(r.duration_seconds for r in rows):>5.1f}s  "
            f"in={sum(r.input_tokens for r in rows):>6} out={sum(r.output_tokens for r in rows):>6}  "
            f"${sum(_response_cost(r) for r in rows):.4f}"
        )
    print("=" * 88)


def main() -> None:
    parser = argparse.ArgumentParser(description="The retriever -> Author -> STACK-API loop on one plan (billed).")
    parser.add_argument("source", nargs="?",
                        help="a question's *_logs.md, or any plain plan file (default: the Test bank's eigenvalues_2x2)")
    parser.add_argument("--author-prompt", metavar="FILE",
                        help="try this Author prompt instead of the live one from agents/author.py")
    parser.add_argument("--author-model", default=AUTHOR_MODEL,
                        help=f"the Author's model (default {AUTHOR_MODEL}), e.g. grok-4.6 as in the live pipeline")
    parser.add_argument("--print-author-prompt", action="store_true",
                        help="print the live Author prompt and stop: save it, edit it, pass it back with --author-prompt")
    args = parser.parse_args()

    if args.print_author_prompt:
        # UTF-8 even when redirected to a file on Windows, whose default
        # encoding can't write the prompt's dashes and arrows.
        sys.stdout.reconfigure(encoding="utf-8")
        print(live_author_prompt())
        return

    load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))
    # Michele's call for this run: 5-minute cache, not the 1h default.
    live_settings().set_cache_ttl("5m")
    source = args.source or _default_logs()
    print(f"Plan source: {source}")
    # A '_logs.md' is a question's history — pull its first planner entry.
    # Anything else is treated as a plain plan file, read whole.
    plan = extract_initial_plan(source) if source.endswith("_logs.md") else _read(source)
    if args.author_prompt:
        print(f"Author prompt: {args.author_prompt} (a variant, not the live one)")
        author_prompt = _read(args.author_prompt)
    else:
        author_prompt = live_author_prompt()
    run_loop(plan, author_prompt, args.author_model)


if __name__ == "__main__":
    main()
