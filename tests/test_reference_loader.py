"""
agents/reference_loader.py had no direct unit coverage before (only indirect
exercise via the full pipeline) — added alongside the new "rag" reference
mode (see agents/agent_settings.py's REFERENCE_MODES), since load_core_content()
and build_on_demand_menu() now branch on it and that branch is worth pinning
down directly. Doesn't touch the real reference/ folder's content — that's
already covered implicitly by every other pipeline test that runs in
"tool_call" mode (the default) and would break if these returned garbage.
"""

import os

from agents.agent_settings import live_settings
from agents.reference_loader import (
    build_on_demand_menu, build_previously_fetched_paths_only_preamble, load_core_content,
    read_on_demand_file,
)


def test_nothing_is_always_injected_any_more():
    """
    THE always-injected core block is retired (2026-07-31). It used to be
    ~14,000 tokens on every Author call — 55% of that prompt — and 14 of its
    17 documents existed, at the identical path, as cheat-sheets the Retriever
    already selects per question. It was an older generation of the same idea,
    running alongside its own replacement.

    This asserts the folder stays empty, not merely that the function copes:
    dropping a file back into reference/stack-docs/core/ would silently
    reinstate the always-on cost and the duplication, in every mode, with
    nothing else complaining.
    """
    assert load_core_content() == ""


def test_build_on_demand_menu_is_non_empty_in_tool_call_mode():
    assert build_on_demand_menu() != ""


# === Menu suppression, added 2026-07-31 =======================================
#
# The menu stopped being an inventory: it costs its full size on every Author
# AND Planner call forever, while an unlisted file stays one tool call away.
# Two families came out (~2,050 tokens), on a rule the cheat-sheet corpus had
# already written down in its own MANIFEST — that Answer_Tests/Results/* dumps
# and navigational index.md pages "are not authoring knowledge". The menu had
# gone on listing both, so the two halves of the reference system disagreed.
#
# The property that must not rot is SUPPRESSED IS NOT UNREACHABLE. If a future
# change ever makes _hidden_from_menu() gate the fetcher too, these agents lose
# 53 documents silently — no error, just an agent that can no longer reach
# them.

def test_the_menu_does_not_list_the_auto_generated_answer_test_result_dumps():
    menu = build_on_demand_menu()
    assert "Results/AlgEquiv.md" not in menu
    assert "Results/NumDecPlaces.md" not in menu
    # Nor their compact replacement (2026-10-19): one convention line instead.
    assert "Cases/AlgEquiv.md" not in menu


def test_the_menu_does_not_list_navigational_index_pages():
    """Their own curated hints said 'skip, fetch the specific file you need'."""
    assert "/index.md" not in build_on_demand_menu()


def test_the_menu_still_signposts_the_suppressed_results_pages_by_convention():
    """
    One sentence replaces 42 listed lines — but only if it survives. Without
    it the pages become undiscoverable rather than merely unlisted.
    """
    menu = build_on_demand_menu()
    assert "Cases/<TestName>.md" in menu
    assert "build the path from the test's own name" in menu


def test_a_suppressed_file_is_still_fetchable_by_exact_path():
    """The whole trade-off depends on this: unlisted, not unreachable."""
    for path in (
        "stack-docs/Authoring/Answer_Tests/Results/AlgEquiv.md",
        "stack-docs/Authoring/Answer_Tests/Cases/AlgEquiv.md",
        "stack-docs/Authoring/index.md",
    ):
        content = read_on_demand_file(path)
        assert not content.startswith("Error:"), path
        assert content.strip()


def test_every_doc_with_no_cheat_sheet_keeps_its_hint():
    """
    Hints were dropped for docs that have a cheat-sheet twin AND a
    self-describing path: the Author only opens one of those after a sheet on
    that exact construct fell short, so by then it knows the construct.

    They were KEPT for the ~20 docs no sheet covers, because nothing else in
    the pipeline will ever mention those — no Retriever will push them — so
    the menu is their only discovery path and an unhinted line is an invisible
    one. That makes this an ongoing invariant, not a one-time state: ADDING an
    on-demand doc without either a cheat-sheet or a hint silently buries it.

    Derived from the corpus rather than a hardcoded list on purpose. The first
    version of this test named three example paths and one of them turned out
    to have a sheet after all — a hardcoded list here tests the list, not the
    rule.
    """
    cheat_sheets_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "reference", "stack-docs", "cheat-sheets",
    )
    sheets = {
        os.path.relpath(os.path.join(root, name), cheat_sheets_dir).replace(os.sep, "/")
        for root, _dirs, files in os.walk(cheat_sheets_dir)
        for name in files if name.endswith(".md")
    }

    unhinted = []
    for line in build_on_demand_menu().splitlines():
        path = line.split(" — ")[0]
        if not path.startswith("stack-docs/") or " — " in line:
            continue
        if path[len("stack-docs/"):] not in sheets:
            unhinted.append(path)
    assert not unhinted, (
        "on-demand docs with neither a cheat-sheet nor a menu hint — an agent "
        f"has no way to learn these exist: {unhinted}"
    )


def test_no_hint_still_advertises_the_retired_always_injected_block():
    """
    Sixteen hints used to end "a condensed version of this is already in core".
    Core is gone (see test_nothing_is_always_injected_any_more); a hint still
    pointing at it would send the agent looking for something that cannot be
    fetched.
    """
    assert "in core" not in build_on_demand_menu()


# === build_previously_fetched_paths_only_preamble, added 2026-07-24 ===
#
# Companion to build_already_fetched_preamble(), but paths only, no file
# content — see agents/reference_cache.py's current_session_paths for why:
# an earlier-session fetch shouldn't cost full re-embedded content forever.

def test_previously_fetched_preamble_is_empty_for_no_paths():
    assert build_previously_fetched_paths_only_preamble([]) == ""


def test_previously_fetched_preamble_lists_paths_without_reading_file_content():
    """
    Must not touch the filesystem at all — a stale path from a since-deleted
    reference file (confirmed live 2026-07-24: this is exactly what happened
    when a large, low-value on-demand file was removed from the docs) must
    not raise just because it's mentioned here.
    """
    preamble = build_previously_fetched_paths_only_preamble(["stack-docs/does/not/exist.md"])
    assert "stack-docs/does/not/exist.md" in preamble
    assert "earlier session" in preamble.lower()


# === The menu and the cheat-sheets, one lookup away (2026-10-01, cleanup C2) ==

def test_the_menu_path_returns_the_on_demand_menu():
    """The Planner's prompt no longer carries the menu; this is how it still reaches every document."""
    from agents.reference_loader import MENU_PATH

    content = read_on_demand_file(MENU_PATH)
    assert build_on_demand_menu() in content


def test_a_cheat_sheet_is_readable_by_the_path_the_planner_sees():
    """
    Regression: the logs show four Planner fetches of a sheet by its listed
    path ('Authoring/Answer_Tests/Grading_recipes.md'), all answered "not a
    valid reference file path" — only the two on-demand roots were served.
    """
    for path in (
        "Authoring/Answer_Tests/Grading_recipes.md",
        "cheat-sheets/Authoring/Answer_Tests/Grading_recipes.md",
    ):
        content = read_on_demand_file(path)
        assert not content.startswith("Error:"), path
        assert content.strip()


def test_a_path_escaping_the_reference_folders_is_still_refused():
    for path in ("stack-docs/../../.env", "../../.env", "cheat-sheets/../../../README.md"):
        assert read_on_demand_file(path).startswith("Error:"), path


def test_fetching_the_menu_is_not_recorded_as_a_fetched_document():
    """Recorded, it would be pasted back as 'already fetched' content into every later call — the cost C2 removed."""
    from agents.author import extract_fetched_paths
    from agents.reference_loader import MENU_PATH

    detail = [
        {"name": "read_reference_file", "input": {"path": MENU_PATH}},
        {"name": "read_reference_file", "input": {"path": "stack-docs/Authoring/Variables.md"}},
    ]
    assert extract_fetched_paths(detail) == ["stack-docs/Authoring/Variables.md"]
