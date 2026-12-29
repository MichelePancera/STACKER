"""
agents/edit_apply.py — applying Author's/Reviewer's proposed diffs.

Worth testing carefully because this is the one place a wrong answer is
silent: a diff that applies to the wrong occurrence produces a valid-looking
question that says something nobody wrote, and neither the STACK API check
nor a human reading the PR diff would obviously flag it as a
misapplication rather than an intentional edit.
"""

from agents.edit_apply import Edit, EditFailure, apply_edits, closest_excerpt, describe_apply_failures


def test_applies_a_single_edit():
    result = apply_edits("hello world", [Edit(old_string="world", new_string="there")])
    assert result.succeeded
    assert result.resulting_text == "hello there"
    assert result.failures == []


def test_applies_edits_in_order_each_against_the_previous_result():
    """Edits compose: the second sees the first's output, not the original."""
    result = apply_edits("a", [
        Edit(old_string="a", new_string="b"),
        Edit(old_string="b", new_string="c"),
    ])
    assert result.succeeded
    assert result.resulting_text == "c"


def test_ambiguous_old_string_is_refused_rather_than_guessed():
    """
    The important one. Replacing the first of several identical matches
    would 'work' and silently edit a place nobody meant.
    """
    result = apply_edits("x = 1\nx = 1", [Edit(old_string="x = 1", new_string="x = 2")])
    assert not result.succeeded
    assert result.resulting_text is None
    assert result.failures[0].reason == "ambiguous"
    assert result.failures[0].match_count == 2


def test_missing_old_string_is_reported_not_silently_skipped():
    result = apply_edits("hello", [Edit(old_string="nope", new_string="x")])
    assert not result.succeeded
    assert result.failures[0].reason == "not_found"


def test_nothing_is_applied_when_any_edit_fails():
    """
    A partially-applied diff would leave the question in a state neither
    Author nor the reviewer of the PR ever asked for — worse than no edit.
    """
    result = apply_edits("keep this", [
        Edit(old_string="keep", new_string="CHANGED"),
        Edit(old_string="absent", new_string="x"),
    ])
    assert not result.succeeded
    assert result.resulting_text is None


def test_every_failure_is_reported_not_just_the_first():
    """Author gets one retry per round, so it needs the full list, not a trickle."""
    result = apply_edits("text", [
        Edit(old_string="absent one", new_string="x"),
        Edit(old_string="absent two", new_string="y"),
    ])
    assert len(result.failures) == 2
    assert [f.index for f in result.failures] == [0, 1]


def test_empty_edit_list_is_a_no_op_success():
    result = apply_edits("unchanged", [])
    assert result.succeeded
    assert result.resulting_text == "unchanged"


def test_failure_descriptions_say_what_to_do_about_it():
    """
    This text is fed straight back to Author as retry feedback, so it has
    to name the actual problem — 'add more context' vs 'it wasn't there'
    lead to different fixes.
    """
    text = describe_apply_failures([
        EditFailure(index=0, old_string="dup", reason="ambiguous", match_count=3),
        EditFailure(index=1, old_string="gone", reason="not_found"),
    ])
    assert "matched 3 times" in text
    assert "add more surrounding context" in text
    assert "was not found" in text
    assert "exact, character-for-character" in text


# === closest_excerpt — the near-miss quote for a not-found old_string (2026-08-10)

def test_closest_excerpt_finds_a_whitespace_near_miss():
    """The live failure shape: the Author's old_string differed from the real text by whitespace alone."""
    document = "QUESTIONTEXT:\n<p>Solve.</p>\n\nFORBIDWORDS: diff\n\nINPUT ans1:\nTYPE: algebraic"
    excerpt = closest_excerpt(document, "FORBIDWORDS:  diff")
    assert excerpt == "FORBIDWORDS: diff"


def test_closest_excerpt_matches_multi_line_targets_window_by_window():
    document = "AAA\nINPUT ans1:\nTYPE: algebraic\nTANS: ta1\nBBB"
    excerpt = closest_excerpt(document, "INPUT ans1:\nTYPE: algebraic\nTANS: ta2")
    assert excerpt == "INPUT ans1:\nTYPE: algebraic\nTANS: ta1"


def test_closest_excerpt_returns_nothing_when_nothing_comes_close():
    """A below-threshold match would misdirect the retry, not anchor it — silence is the honest answer."""
    assert closest_excerpt("completely unrelated text", "FORBIDWORDS: diff") == ""


def test_describe_apply_failures_quotes_the_near_miss_only_when_given_the_document():
    failures = [EditFailure(index=0, old_string="FORBIDWORDS:  diff", reason="not_found")]
    without_doc = describe_apply_failures(failures)
    with_doc = describe_apply_failures(failures, document="FORBIDWORDS: diff\nTANS: ta1")
    assert "closest text" not in without_doc
    assert "closest text actually in the document" in with_doc
    assert "FORBIDWORDS: diff" in with_doc


def test_backslashes_escaped_once_too_often_are_read_as_meant():
    """T05 on Haiku, 2026-12-29: every backslash of a proposed edit was doubled."""
    text = "Find \\(x\\) in \\(\\frac{1}{2}\\)."
    result = apply_edits(text, [Edit("Find \\\\(x\\\\) in", "Work out \\\\(y\\\\) in")])
    assert result.succeeded and result.resulting_text == "Work out \\(y\\) in \\(\\frac{1}{2}\\)."
    kept = apply_edits("a \\\\ b", [Edit("a \\\\ b", "c \\\\ d")])
    assert kept.resulting_text == "c \\\\ d", "a doubled one that is in the text stays doubled"
