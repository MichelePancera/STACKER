"""
agents/question_metadata.py — the per-question append-only history log.

This file is how a stateless agent finds out what happened before it: each
call re-reads the metadata from the branch rather than being handed state
in-process. So a parsing slip here doesn't crash anything — it silently
feeds the next agent the wrong context, or renumbers an entry so a session's
history reads out of order, and the only symptom is an agent behaving oddly
for reasons nobody can trace back.
"""

from agents.question_metadata import (
    MetadataEntry, append_entry, entries_since, format_entry, new_metadata_file,
    next_sequence, parse_closes_on_merge, parse_fetched_files, parse_issue_ref, parse_key_facts,
    parse_recommended_files,
)


def entry(sequence, agent="author", body="did a thing", **kw):
    return MetadataEntry(sequence=sequence, agent=agent, body=body, **kw)


def test_a_new_file_names_its_question_and_has_no_entries():
    text = new_metadata_file("algebra/roots/roots.xml")
    assert "algebra/roots/roots.xml" in text
    assert next_sequence(text) == 1


def test_appending_never_rewrites_what_is_already_there():
    """Append-only is the whole contract — history must survive every write."""
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, body="first thing"))
    text = append_entry(text, entry(2, body="second thing"))
    assert "first thing" in text
    assert "second thing" in text
    assert text.index("first thing") < text.index("second thing")


def test_next_sequence_counts_from_the_highest_entry_present():
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1))
    assert next_sequence(text) == 2
    text = append_entry(text, entry(2))
    assert next_sequence(text) == 3


def test_next_sequence_of_an_empty_string_is_one():
    """A question from before this feature has no metadata at all — that's normal, not an error."""
    assert next_sequence("") == 1


def test_entries_since_returns_only_this_sessions_entries():
    """
    Agents are fed only the current session's history, deliberately — the
    full cross-session history of an old question would grow prompt cost
    without clear benefit (see the function's own docstring).
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, body="from an old merged session"))
    text = append_entry(text, entry(2, body="this session, first"))
    text = append_entry(text, entry(3, body="this session, second"))

    scoped = entries_since(text, baseline_sequence=2)
    assert "from an old merged session" not in scoped
    assert "this session, first" in scoped
    assert "this session, second" in scoped


def test_entries_since_baseline_one_returns_everything():
    text = append_entry(new_metadata_file("a/b.xml"), entry(1, body="only thing"))
    assert "only thing" in entries_since(text, baseline_sequence=1)


def test_entries_since_a_future_baseline_returns_nothing():
    """A session that has committed nothing yet has no history to feed anyone."""
    text = append_entry(new_metadata_file("a/b.xml"), entry(1))
    assert entries_since(text, baseline_sequence=99).strip() == ""


def test_fetched_files_are_read_back_across_all_entries_deduplicated():
    """
    This drives the cross-agent reference cache: a file already fetched
    this session gets injected rather than re-fetched, so a miss here costs
    a real, billed round-trip.
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, fetched_files=["docs/one.md"]))
    text = append_entry(text, entry(2, fetched_files=["docs/one.md", "docs/two.md"]))
    assert parse_fetched_files(text) == ["docs/one.md", "docs/two.md"]


def test_recommended_files_are_kept_separate_from_fetched_ones():
    """
    Planner recommending a file ("Author will need this") and an agent
    having actually read it are different facts — conflating them would
    make the cache think a file was already in context when it wasn't.
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, agent="planner", recommended_files=["docs/rec.md"]))
    text = append_entry(text, entry(2, agent="author", fetched_files=["docs/got.md"]))
    assert parse_recommended_files(text) == ["docs/rec.md"]
    assert parse_fetched_files(text) == ["docs/got.md"]


def test_already_available_files_are_not_reported_as_fetched():
    """
    "I already had this" is informational only — counting it as a fetch
    would duplicate whatever earlier entry really did fetch it.
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, fetched_files=["docs/one.md"]))
    text = append_entry(text, entry(2, already_available=["docs/one.md"]))
    assert parse_fetched_files(text) == ["docs/one.md"]


def test_key_facts_are_read_back_across_all_entries_deduplicated():
    """
    Same cross-session-union treatment as fetched/recommended files (see
    the two tests above) — added 2026-07-18 after a live test found
    Reviewer misremembering, two rounds later, whether a flawed qtest case
    had been removed or validated (see PROJECT_LOG.md). A fact recorded in
    an earlier session must still be there for a much later one re-opening
    the same question, not just within the session that recorded it.
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, agent="reviewer", key_facts=["case_n=1 is degenerate"]))
    text = append_entry(text, entry(2, agent="reviewer", key_facts=["case_n=1 is degenerate", "seed is fixed"]))
    assert parse_key_facts(text) == ["case_n=1 is degenerate", "seed is fixed"]


def test_key_facts_render_before_the_fetched_files_bookkeeping():
    """
    Key facts are meant to read as the entry's own headline — both for a
    human skimming the file and for the next agent call reading its
    preamble (see agents/reference_cache.py) — so they must appear before
    the more mechanical fetched-files list, not buried after it.
    """
    formatted = format_entry(entry(1, agent="reviewer", key_facts=["removed the flawed qtest case"]))
    assert formatted.index("removed the flawed qtest case") < formatted.index("Reference files fetched")


def test_an_entry_with_no_key_facts_omits_the_section_entirely():
    """Most rounds have nothing to carry forward — the section shouldn't clutter every entry regardless."""
    formatted = format_entry(entry(1))
    assert "Key facts" not in formatted


def test_issue_ref_set_once_is_read_back():
    """
    Added 2026-07-18 as part of the issue-linked-branch feature (see
    PROJECT_LOG.md) — the entry that reserves/starts a branch records
    which GitHub issue it belongs to, so Planner (and, via a tool,
    Author/Reviewer) can retrieve it later without re-deriving it from
    conversation.
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, agent="concierge", issue_ref="#46"))
    assert parse_issue_ref(text) == "#46"


def test_issue_ref_survives_later_entries_without_one():
    """issue_ref is set once per branch; later entries (no issue) don't clear it."""
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, agent="concierge", issue_ref="#46"))
    text = append_entry(text, entry(2, agent="author", body="wrote the question"))
    assert parse_issue_ref(text) == "#46"


def test_an_edit_branch_reads_its_own_issue_not_the_creation_one():
    """
    Live 2026-10-09: the metadata file is merged with the question, so an
    edit's file still holds the issue that created it. Reading the first one
    made the edit PRs say "Closes #84"/"Closes #88" and leave their own
    issues #104/#105 open. The latest entry's issue, and its closes flag, win.
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, agent="concierge", issue_ref="#84", closes_on_merge=True))
    text = append_entry(text, entry(2, agent="author", body="wrote the question"))
    text = append_entry(text, entry(3, agent="concierge", issue_ref="#104"))
    assert parse_issue_ref(text) == "#104"
    assert parse_closes_on_merge(text) is False, "the creation branch's 'Closes' must not leak into the edit"


def test_no_issue_ref_recorded_is_empty_not_an_error():
    """A question predating this feature, or edited without ever being re-linked, simply has none."""
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1))
    assert parse_issue_ref(text) == ""


def test_issue_ref_renders_before_key_facts():
    """
    This is meant to read as identifying what the whole entry (and the
    branch itself) is FOR — even more foundational than key facts, so it
    goes first (see format_entry()).
    """
    formatted = format_entry(entry(1, agent="concierge", issue_ref="#46", key_facts=["some fact"]))
    assert formatted.index("#46") < formatted.index("some fact")


def test_closes_on_merge_true_is_read_back():
    """
    Added 2026-07-19 after a live run found the actual "Closes #N" text
    was being written straight into a PR body and then silently destroyed
    by a later, unrelated body update (see PROJECT_LOG.md) — recording the
    fact here instead lets push_and_open_pr() derive the correct wording
    fresh on every call, regardless of what body the caller passes.
    """
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, agent="concierge", issue_ref="#46", closes_on_merge=True))
    assert parse_closes_on_merge(text) is True


def test_closes_on_merge_defaults_to_false_when_never_recorded():
    """Presence of the header means yes; its absence means no/unknown — never an explicit 'no' bullet."""
    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, agent="concierge", issue_ref="#46"))
    assert parse_closes_on_merge(text) is False


def test_closes_on_merge_without_an_issue_ref_is_not_rendered():
    """closes_on_merge is meaningless without an issue_ref — format_entry() never emits it on its own."""
    formatted = format_entry(entry(1, agent="concierge", closes_on_merge=True))
    assert "Closes on merge" not in formatted


def test_a_body_containing_code_fences_does_not_break_the_entry():
    """
    Reviewer findings routinely quote XML inside their own markdown fences.
    A fence that terminates its wrapper early would corrupt every entry
    after it, and the file is only ever read back by a parser and a human —
    neither would obviously flag it.
    """
    body = "Found this:\n```xml\n<quiz></quiz>\n```\nfix it"
    text = append_entry(new_metadata_file("a/b.xml"), entry(1, body=body))
    assert next_sequence(text) == 2          # still parseable
    assert "<quiz></quiz>" in text


def test_entry_header_records_agent_and_round():
    formatted = format_entry(entry(3, agent="reviewer", round_label="round 2"))
    assert "Entry 3" in formatted
    assert "reviewer" in formatted
    assert "round 2" in formatted


def test_unicode_in_a_body_survives_a_round_trip():
    """
    Non-ASCII is everywhere here (em-dashes in this project's house style,
    maths symbols, accented text in multilingual questions) and has already
    caused one real silent-corruption bug via subprocess decoding.
    """
    text = append_entry(new_metadata_file("a/b.xml"), entry(1, body="α — β ≤ γ"))
    assert "α — β ≤ γ" in text
    assert next_sequence(text) == 2


def test_latest_entry_body_finds_the_latest_labelled_entry():
    """A resumed session finds the plan the user last approved (live 2026-10-09: four crashed runs lost it)."""
    from agents.question_metadata import latest_entry_body

    text = new_metadata_file("a/b.xml")
    text = append_entry(text, entry(1, agent="planner", round_label="plan locked", body="GOAL: first plan"))
    text = append_entry(text, entry(2, agent="author", body="built it"))
    text = append_entry(text, entry(3, agent="planner", round_label="plan locked", body="GOAL: revised plan"))
    text = append_entry(text, entry(4, agent="planner", round_label="review", body="REJECT"))
    assert latest_entry_body(text, "planner", "plan locked") == "GOAL: revised plan"
    assert latest_entry_body(text, "planner", "nothing like this") == ""
