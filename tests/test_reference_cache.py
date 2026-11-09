"""
agents/reference_cache.py — the cross-agent preamble every agent call gets
prepended to its user message (session history, key facts, already-fetched
docs, Planner's recommendations).

Added 2026-07-18 alongside the KEY_FACTS mechanism (see PROJECT_LOG.md) —
this file had no direct unit coverage before, only indirect exercise via the
full pipeline. Worth pinning down directly now that preamble() has real
ordering logic to get right: key facts are meant to read as settled,
load-bearing context BEFORE the fuller session-history narrative, not
buried after it or silently dropped.
"""

from agents.question_metadata import MetadataEntry, append_entry, new_metadata_file
from agents.reference_cache import ReferenceCache


def test_from_metadata_seeds_key_facts_across_all_entries_deduplicated():
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, MetadataEntry(sequence=1, agent="reviewer", body="", key_facts=["fact one"]))
    text = append_entry(text, MetadataEntry(sequence=2, agent="reviewer", body="", key_facts=["fact one", "fact two"]))
    cache = ReferenceCache.from_metadata(text)
    assert cache.key_facts == ["fact one", "fact two"]


def test_preamble_is_empty_with_nothing_to_report():
    assert ReferenceCache().preamble() == ""


def test_preamble_includes_key_facts_when_present():
    cache = ReferenceCache(key_facts=["case_n=1 is a degenerate draw"])
    preamble = cache.preamble()
    assert "KEY FACTS" in preamble
    assert "case_n=1 is a degenerate draw" in preamble


def test_preamble_omits_key_facts_block_when_there_are_none():
    cache = ReferenceCache(session_history="round 1: did a thing")
    assert "KEY FACTS" not in cache.preamble()


def test_key_facts_come_before_session_history_in_the_preamble():
    """
    Deliberate ordering (see preamble()'s own docstring): key facts are
    meant to be read as settled constraints BEFORE the fuller narrative,
    not discovered midway through it or reconstructed from it.
    """
    cache = ReferenceCache(key_facts=["a settled fact"], session_history="a longer narrative")
    preamble = cache.preamble()
    assert preamble.index("a settled fact") < preamble.index("a longer narrative")


def test_from_metadata_seeds_issue_ref():
    """
    Added 2026-07-18 as part of the issue-linked-branch feature (see
    PROJECT_LOG.md) — every agent gets the bare pointer via preamble();
    Planner alone additionally gets the issue's full content forced in
    separately (see agents/issue_context.py and agents/planning_session.py,
    not this module).
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, MetadataEntry(sequence=1, agent="concierge", body="", issue_ref="#46"))
    cache = ReferenceCache.from_metadata(text)
    assert cache.issue_ref == "#46"


def test_preamble_mentions_the_issue_pointer_when_present():
    cache = ReferenceCache(issue_ref="#46")
    assert "#46" in cache.preamble()


def test_preamble_omits_issue_mention_when_there_is_none():
    cache = ReferenceCache(session_history="round 1: did a thing")
    assert "issue" not in cache.preamble().lower()


# === topic= / "rag" reference mode, added 2026-07-22 ===

def test_from_metadata_seeds_current_session_paths_from_session_history_only():
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, MetadataEntry(
        sequence=1, agent="reviewer", body="", fetched_files=["stack-docs/old-session-file.md"],
    ))
    # session_history simulates entries_since() — only sequence 2 onward, i.e. THIS session.
    session_history_text = append_entry(
        new_metadata_file("a/b.xml"),
        MetadataEntry(sequence=2, agent="reviewer", body="", fetched_files=["stack-docs/this-session-file.md"]),
    )
    cache = ReferenceCache.from_metadata(text + session_history_text, session_history=session_history_text)
    assert cache.current_session_paths == ["stack-docs/this-session-file.md"]


def test_record_adds_new_fetches_to_both_paths_and_current_session_paths():
    class _FakeResponse:
        tool_calls_detail = [{"name": "read_reference_file", "input": {"path": "stack-docs/new.md"}}]

    cache = ReferenceCache()
    cache.record(_FakeResponse())
    assert cache.paths == ["stack-docs/new.md"]
    assert cache.current_session_paths == ["stack-docs/new.md"]


def test_preamble_gives_full_content_only_to_this_session_fetches(monkeypatch):
    """
    The actual split this whole mechanism exists for: a path recorded THIS
    session goes through build_already_fetched_preamble (full content); a
    path only present from an earlier session goes through
    build_previously_fetched_paths_only_preamble (path only) — verified by
    monkeypatching both so this test doesn't depend on real on-demand files.
    """
    import agents.reference_cache as reference_cache_module

    calls = {}

    def fake_full_content(paths):
        calls["full_content"] = paths
        return "FULL_CONTENT_BLOCK"

    def fake_paths_only(paths):
        calls["paths_only"] = paths
        return "PATHS_ONLY_BLOCK"

    monkeypatch.setattr(reference_cache_module, "build_already_fetched_preamble", fake_full_content)
    monkeypatch.setattr(reference_cache_module, "build_previously_fetched_paths_only_preamble", fake_paths_only)

    cache = ReferenceCache(
        paths=["stack-docs/old.md", "stack-docs/new.md"],
        current_session_paths=["stack-docs/new.md"],
    )
    preamble = cache.preamble()

    assert calls["full_content"] == ["stack-docs/new.md"]
    assert calls["paths_only"] == ["stack-docs/old.md"]
    assert "FULL_CONTENT_BLOCK" in preamble
    assert "PATHS_ONLY_BLOCK" in preamble


def test_a_sheet_the_retriever_pasted_is_not_sent_again_among_the_files_read(monkeypatch):
    """
    2026-10-21: the Planner had read the Parsons sheet and the Retriever
    pasted it too, so the Author got it twice. The caller names what it
    pastes; those paths are left out of the already-fetched blocks.
    """
    import agents.reference_cache as reference_cache_module
    from agents.retriever import paste_reference, pasted_sheet_paths

    calls = {}
    monkeypatch.setattr(reference_cache_module, "build_already_fetched_preamble",
                        lambda paths: calls.setdefault("full", paths) and "FULL")
    monkeypatch.setattr(reference_cache_module, "build_previously_fetched_paths_only_preamble",
                        lambda paths: calls.setdefault("older", paths) and "OLDER")
    pasted = paste_reference(["Specialist_tools/Drag_and_drop/Parsons.md"],
                             {"Specialist_tools/Drag_and_drop/Parsons.md": "sheet text"})
    cache = ReferenceCache(
        paths=["Specialist_tools/Drag_and_drop/Parsons.md", "stack-docs/new.md", "cheat-sheets/CAS/Random.md"],
        current_session_paths=["Specialist_tools/Drag_and_drop/Parsons.md", "stack-docs/new.md"],
    )

    cache.preamble(pasted_sheets=pasted_sheet_paths(pasted) + ["CAS/Random.md"])

    assert calls["full"] == ["stack-docs/new.md"]
    assert calls["older"] == []


# === Sheet-vs-doc routing, added 2026-07-31 ===================================
#
# Planner writes cheat-sheets and full on-demand docs into ONE list, and this
# cache stores it verbatim. The two are told apart by resolving each path
# against the real sheet corpus, not by Planner labelling them.

def test_suggested_sheets_picks_out_only_the_real_cheat_sheets():
    cache = ReferenceCache(recommended_paths=[
        "Authoring/Inputs/Matrix_input.md",
        "stack-docs/Specialist_tools/JSXGraph/Binding.md",
    ])
    assert cache.suggested_sheets() == ["Authoring/Inputs/Matrix_input.md"]


def test_a_suggested_sheet_is_not_also_pasted_as_an_on_demand_recommendation():
    """
    The Retriever decides whether a suggested sheet reaches the Author, and
    pastes the ones it accepts — so a sheet in the Author's recommended block
    would be a second, unvetted copy. (Until 2026-10-01 it would also have
    been an error string dressed up as reference material: read_on_demand_
    file() served no cheat-sheet paths then.)
    """
    cache = ReferenceCache(recommended_paths=["Authoring/Inputs/Matrix_input.md"])
    preamble = cache.preamble()
    assert "Authoring/Inputs/Matrix_input.md" not in preamble
    assert "Error:" not in preamble


def test_on_demand_recommendations_still_reach_the_author():
    """The routing must not swallow the channel it is splitting."""
    cache = ReferenceCache(recommended_paths=["stack-docs/Specialist_tools/JSXGraph/Binding.md"])
    assert "JSXGraph/Binding.md" in cache.preamble()


def test_suggested_sheets_is_derived_so_older_questions_route_without_migration():
    """
    Questions whose metadata was written before sheets could be recommended
    must still resume correctly. Nothing is stored about WHICH kind a path is,
    so a resumed question re-resolves against today's corpus.
    """
    cache = ReferenceCache.from_metadata(
        new_metadata_file("a/b.xml"), session_history="",
    )
    assert cache.suggested_sheets() == []


# === The plan is not repeated to the Author (2026-10-01, cleanup review C6) ===

_PLAN = (
    "GOAL (non-negotiable): Evaluate a definite integral of a*e^x + b/x by direct antiderivatives.\n"
    "STRUCTURE (non-negotiable): One part, one algebraic input, exact answer.\n"
    "RANDOMIZATION (negotiable): a, b nonzero integers in -4..4; limits 1 <= p < q <= 5."
)


def test_copies_of_the_current_plan_in_the_history_become_a_pointer():
    """
    The Author's message carries the plan as its topic; the session history
    carried it again in the "plan finalized" entry and once more in a review
    decision's "Revised plan:" — up to three copies per Author call.
    """
    history = (
        f"## 1 planner\n{_PLAN}\n\n"
        f"## 3 planner review\nReview decision: REJECT\nRevised plan:\n{_PLAN}\nADDITIONAL LANGUAGES: (none)"
    )
    cache = ReferenceCache(session_history=history)

    preamble = cache.preamble(plan_shown_elsewhere=_PLAN)

    assert _PLAN not in preamble
    assert preamble.count("[the current plan") == 2
    assert "Review decision: REJECT" in preamble, "everything else in the history stays"


def test_the_pointer_survives_the_real_metadata_format():
    """
    The replacement is an exact-text match, so it only works while the
    metadata log keeps an entry's body verbatim. Through the real
    append_entry/entries_since: if a format change ever re-wraps or indents
    bodies, this fails instead of the Author silently getting three copies.
    """
    from agents.question_metadata import MetadataEntry, append_entry, entries_since, next_sequence

    metadata = new_metadata_file("a/b.xml")
    metadata = append_entry(metadata, MetadataEntry(sequence=next_sequence(metadata), agent="planner", body=_PLAN))
    metadata = append_entry(metadata, MetadataEntry(
        sequence=next_sequence(metadata), agent="planner", round_label="review",
        body=f"Review decision: REJECT (keep_draft=True, plan_changed=True)\nRevised plan:\n{_PLAN}",
    ))
    cache = ReferenceCache.from_metadata(metadata, session_history=entries_since(metadata, 1))

    preamble = cache.preamble(plan_shown_elsewhere=_PLAN)

    assert _PLAN not in preamble
    assert preamble.count("[the current plan") == 2


def test_a_superseded_plan_stays_in_the_history():
    """Only exact copies of the CURRENT plan go: an earlier version is the record of what changed."""
    old_plan = _PLAN.replace("-4..4", "-9..9")
    cache = ReferenceCache(session_history=f"## 1 planner\n{old_plan}")

    assert old_plan in cache.preamble(plan_shown_elsewhere=_PLAN)


def test_a_short_topic_is_never_cut_out_of_the_history():
    """A one-line topic could occur inside an unrelated entry — only a substantial text is pointed at."""
    cache = ReferenceCache(session_history="## 2 author\nDeviations reported: derivative of x^2 kept as-is")

    assert "derivative of x^2" in cache.preamble(plan_shown_elsewhere="derivative of x^2")


def test_the_planner_still_reads_the_plan_in_its_history():
    """No argument, no change: during a review the session history is where the Planner reads the plan."""
    cache = ReferenceCache(session_history=f"## 1 planner\n{_PLAN}")

    assert _PLAN in cache.preamble()



def test_with_the_reference_desk_no_page_goes_to_the_author_whole():
    """2026-11-04: with the docs_reader tool on, the documentation comes quoted; the facts and history stay."""
    cache = ReferenceCache(key_facts=["a settled fact"], recommended_paths=["stack-docs/Authoring/Inclusions.md"])
    assert "Inclusions" in cache.preamble()
    quiet = cache.preamble(documents=False)
    assert "a settled fact" in quiet and "Inclusions" not in quiet
