"""
agents/question_bank.py — the git layer, against a real throwaway repo.

See conftest.py's `bank` fixture for why these run against real git rather
than a mock: the behaviour under test IS git's semantics, and the real bugs
this module has hit (a Windows `git show "rev:path"` filename-length crash,
cp1252 silently mangling em-dashes out of subprocess) were all things a
mock would have happily faked its way past.
"""

import json
import os
import shutil
from types import SimpleNamespace

import pytest

from agents.question_bank import (
    _is_externally_tracked_question, _is_transient_git_error, _layout_for, _logs_path_for, _long_path,
    _migrate_flat_question_to_folder, _pr_body_with_closing_line, _run, _safe_questions_filesystem_path, _slugify,
    _validate_relative_path, _worktree_dir_for, _worktrees_to_prune, commit_progress, create_repo_branch,
    delete_branch, delete_repo_branch, delete_repo_file, list_question_files, list_repo_files,
    fetch_bank, path_as_the_bank_has_it, prune_stale_worktrees, question_file_exists, read_all_question_files, read_question_file,
    read_repo_file, read_session_files,
    reserve_editing_session_for_edit, resume_editing_session, session_baseline_sequence, start_editing_session,
    verify_bank_layout, write_repo_file,
)
from agents.question_metadata import MetadataEntry, append_entry, new_metadata_file
from tests.conftest import _git, write_gitsync_question, write_question


QUESTION = "<quiz><question type='stack'><name><text>T</text></name></question></quiz>"


# --- path safety -----------------------------------------------------------
#
# There are deliberately TWO checks here with different jobs, and testing
# them as if they were one is a mistake worth not making: this suite's first
# draft asserted _validate_relative_path rejects "/absolute/path.xml", and
# it doesn't — by design. It guards git-TREE paths, where an absolute-looking
# string escapes nothing (git just won't find it). The filesystem boundary is
# _safe_questions_filesystem_path, and that's where the interesting escapes
# live. See both functions' own docstrings.

@pytest.mark.parametrize("path", [
    "../../../etc/passwd",
    "..\\..\\windows\\system32",
    "a/../../b.xml",
    "",
])
def test_git_tree_paths_with_traversal_are_refused(path):
    with pytest.raises(ValueError):
        _validate_relative_path(path)


def test_an_ordinary_nested_question_path_is_accepted():
    assert _validate_relative_path("algebra/roots/roots.xml") == "algebra/roots/roots.xml"


def test_backslashes_are_normalized_so_windows_input_behaves(tmp_path):
    assert _validate_relative_path("algebra\\roots\\roots.xml") == "algebra/roots/roots.xml"


def test_a_redundant_leading_questions_prefix_is_stripped():
    # Concierge's RELATIVE_PATH has been observed emitting both
    # "hypothesis-tests/foo/foo.xml" and "questions/hypothesis-tests/foo/foo.xml"
    # for the same question across different live runs. Callers like
    # read_session_files always prepend "questions/" themselves, so the
    # prefixed form must normalize to the same result as the bare one, or
    # it crashes downstream with a doubled "questions/questions/..." path
    # (confirmed live 2026-07-23).
    assert _validate_relative_path("questions/algebra/roots/roots.xml") == "algebra/roots/roots.xml"
    assert _validate_relative_path("questions\\algebra\\roots\\roots.xml") == "algebra/roots/roots.xml"


def test_bare_questions_prefix_alone_is_rejected():
    with pytest.raises(ValueError):
        _validate_relative_path("questions")
    with pytest.raises(ValueError):
        _validate_relative_path("questions/")


def test_a_redundant_leading_top_prefix_is_stripped_for_gitsync_layout():
    """Same normalization as the native "questions/" case, but under gitsync's own root folder."""
    assert _validate_relative_path("top/Modelling/ANOVA/q.xml", layout="gitsync") == "Modelling/ANOVA/q.xml"
    assert _validate_relative_path("Modelling/ANOVA/q.xml", layout="gitsync") == "Modelling/ANOVA/q.xml"
    # A native-layout path is unaffected by a "questions/" prefix when read as gitsync, and vice versa —
    # the two root folders are stripped independently, never cross-recognized.
    assert _validate_relative_path("questions/algebra/roots.xml", layout="gitsync") == "questions/algebra/roots.xml"


@pytest.mark.parametrize("path", [
    "../../../etc/passwd",
    "..\\..\\escape.xml",
    "C:/Windows/system32/evil.xml",
])
def test_filesystem_paths_that_escape_the_questions_folder_are_refused(path, tmp_path):
    """
    The drive-letter case is why this check resolves-then-compares rather
    than pattern-matching: "C:/Windows/..." contains no ".." and doesn't
    start with "/", so it sails through a plain string check and then
    silently overrides the intended root once handed to os.path.join.
    question_bank.py's own docstring records that as confirmed directly.
    """
    with pytest.raises(ValueError):
        _safe_questions_filesystem_path(path, str(tmp_path))


def test_a_normal_path_resolves_inside_the_questions_folder(tmp_path):
    resolved = _safe_questions_filesystem_path("algebra/roots/roots.xml", str(tmp_path))
    assert resolved.startswith(str(tmp_path))
    assert "questions" in resolved


# --- the three-file convention ---------------------------------------------

def test_metadata_path_follows_the_folder_per_question_convention():
    """
    A question whose parent folder matches its own name is a new-convention
    question, and its log is `<name>_logs.md` — not `<name>.md`, which is
    the OLD flat-layout form and still has to keep working. Both conventions
    coexist deliberately (no migration), so deriving the wrong one silently
    reads an absent file and reports "no history" for a question that has
    plenty.
    """
    assert _logs_path_for("algebra/roots/roots.xml") == "algebra/roots/roots_logs.md"
    assert _logs_path_for("Tests/flat_question.xml") == "Tests/flat_question.md"


# --- bank layouts (native vs. gitsync) --------------------------------------

def test_native_layout_uses_questions_folder_and_supports_nesting():
    layout = _layout_for("native")
    assert layout.root_folder == "questions"
    assert layout.supports_folder_per_question is True
    assert layout.excluded_filenames == frozenset()


def test_gitsync_layout_uses_top_folder_and_never_nests():
    layout = _layout_for("gitsync")
    assert layout.root_folder == "top"
    assert layout.supports_folder_per_question is False
    assert "gitsync_category.xml" in layout.excluded_filenames


def test_layout_for_raises_on_an_unknown_layout():
    with pytest.raises(ValueError, match="native.*gitsync|gitsync.*native"):
        _layout_for("not-a-real-layout")


def test_verify_bank_layout_passes_when_the_root_folder_exists(tmp_path):
    os.makedirs(tmp_path / "top")
    verify_bank_layout(str(tmp_path), layout="gitsync")  # should not raise


def test_verify_bank_layout_defaults_to_native(tmp_path):
    os.makedirs(tmp_path / "questions")
    verify_bank_layout(str(tmp_path))  # should not raise


def test_verify_bank_layout_raises_a_clear_error_when_the_root_folder_is_missing(tmp_path):
    with pytest.raises(ValueError, match="top"):
        verify_bank_layout(str(tmp_path), layout="gitsync")


# --- auto-migrating a flat/imported question ---------------------------------
#
# Regression coverage for the 2026-07-24 norm: an imported/legacy flat
# question is no longer stuck flat forever (the original 2026-07-09
# decision) — the FIRST editing session against it moves it into the
# folder-per-question convention automatically, no separate step or human
# action required. See _migrate_flat_question_to_folder()'s own docstring.

def test_migrating_a_flat_question_moves_every_sidecar_file(bank):
    """
    An imported question's .xml + its old-convention .md (logs) and
    .plan.md (description) siblings all move together, with real content
    preserved — not just the .xml on its own.
    """
    write_question(bank, "Tests/flat_question.xml", QUESTION)
    write_question(bank, "Tests/flat_question.md", "old history")
    write_question(bank, "Tests/flat_question.plan.md", "old plan")

    session, _ = start_editing_session("Tests/flat_question.xml", bank_root=bank)
    final_path = _migrate_flat_question_to_folder(session, "Tests/flat_question.xml")

    assert final_path == "Tests/flat_question/flat_question.xml"
    branch = session.branch_name
    assert _git(["show", f"{branch}:questions/{final_path}"], cwd=bank) == QUESTION
    assert _git(
        ["show", f"{branch}:questions/Tests/flat_question/flat_question_logs.md"], cwd=bank
    ) == "old history"
    assert _git(
        ["show", f"{branch}:questions/Tests/flat_question/flat_question_description.md"], cwd=bank
    ) == "old plan"

    # Nothing left behind at the old flat paths — a real move, not a copy.
    for old_path in ("Tests/flat_question.xml", "Tests/flat_question.md", "Tests/flat_question.plan.md"):
        with pytest.raises(RuntimeError):
            _git(["show", f"{branch}:questions/{old_path}"], cwd=bank)


def test_migrating_a_flat_question_takes_its_review_mark_along(bank):
    """2026-11-11 (#28): the review mark follows the question to its own folder, in the same commit."""
    write_question(bank, "Tests/marked.xml", QUESTION)
    mark = os.path.join(bank, "reviews", "Tests", "marked.xml.json")
    os.makedirs(os.path.dirname(mark), exist_ok=True)
    with open(mark, "w", encoding="utf-8") as f:
        f.write('{"fingerprint": "x", "by": ["person"], "when": null}\n')
    _git(["add", "."], cwd=bank)
    _git(["commit", "-m", "mark"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)
    session, _ = start_editing_session("Tests/marked.xml", bank_root=bank)
    _migrate_flat_question_to_folder(session, "Tests/marked.xml")
    branch = session.branch_name
    assert '"person"' in _git(["show", f"{branch}:reviews/Tests/marked/marked.xml.json"], cwd=bank)
    with pytest.raises(RuntimeError):
        _git(["show", f"{branch}:reviews/Tests/marked.xml.json"], cwd=bank)


def test_migrating_a_flat_question_takes_its_community_mark_along(bank):
    """2026-11-29: a Community question stays one in its own folder, and nothing is left at the old path."""
    write_question(bank, "Tests/shared.xml", QUESTION)
    mark = os.path.join(bank, "sharing", "Tests", "shared.xml.json")
    os.makedirs(os.path.dirname(mark), exist_ok=True)
    with open(mark, "w", encoding="utf-8") as f:
        f.write('{"sharing": "community", "when": "2026-11-29T10:00:00Z"}' + chr(10))
    _git(["add", "."], cwd=bank)
    _git(["commit", "-m", "share"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)
    session, _ = start_editing_session("Tests/shared.xml", bank_root=bank)
    _migrate_flat_question_to_folder(session, "Tests/shared.xml")
    branch = session.branch_name
    assert '"community"' in _git(["show", f"{branch}:sharing/Tests/shared/shared.xml.json"], cwd=bank)
    with pytest.raises(RuntimeError):
        _git(["show", f"{branch}:sharing/Tests/shared.xml.json"], cwd=bank)


def test_migrating_a_bare_flat_question_moves_just_the_xml(bank):
    """
    A question predating even the metadata feature has no .md/.plan.md/
    .fields.md at all — that's a normal state (see _fields_path_for()'s own
    "tolerant of missing" note), not something migration should choke on.
    """
    write_question(bank, "Tests/bare.xml", QUESTION)
    session, _ = start_editing_session("Tests/bare.xml", bank_root=bank)
    final_path = _migrate_flat_question_to_folder(session, "Tests/bare.xml")
    assert final_path == "Tests/bare/bare.xml"
    assert _git(["show", f"{session.branch_name}:questions/{final_path}"], cwd=bank) == QUESTION


def test_migrating_an_already_nested_question_is_a_no_op(bank):
    """A question already in the new convention must not be touched or re-nested a second time."""
    write_question(bank, "Tests/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("Tests/roots/roots.xml", bank_root=bank)
    before = _git(["rev-parse", session.branch_name], cwd=bank)

    final_path = _migrate_flat_question_to_folder(session, "Tests/roots/roots.xml")

    assert final_path == "Tests/roots/roots.xml"
    assert _git(["rev-parse", session.branch_name], cwd=bank) == before  # nothing committed


def test_long_path_prefixes_only_on_windows_and_is_idempotent():
    """
    _long_path() is the fix for a real crash (see the test right below) —
    checked in isolation here since the Windows-only branch can't be
    exercised on another OS running this same suite.
    """
    sample = "C:\\some\\path.xml" if os.name == "nt" else "/some/path.xml"
    once = _long_path(sample)
    if os.name != "nt":
        assert once == sample
        return
    assert once.startswith("\\\\?\\")
    assert _long_path(once) == once  # already-prefixed input is left alone, not double-prefixed


def test_commit_progress_writes_a_path_beyond_windows_max_path(monkeypatch, bank):
    """
    Regression for a real crash, live 2026-07-24: reserve_editing_session_for_edit()
    migrating an old/imported flat question nests an already-long, descriptive
    filename into `stem/stem.xml` — doubling it. Combined with a worktree's own
    path prefix, this comfortably exceeds Windows' legacy 260-character MAX_PATH.
    `git mv`/`git commit` tolerated the resulting path; plain open() did not — it
    raised a bare FileNotFoundError that read exactly like "the directory doesn't
    exist," when the directory (just created by os.makedirs one line above) was
    fine and the path was simply too long for Windows' non-extended path handling.
    Reproduced directly against the real question bank this project actually hits
    it against (see agents/reviewer.py's bilingual-parity fix from the same day
    for the question that first surfaced this) — a long, realistic stem, not an
    artificially short one that would pass even without the fix.

    `gh pr create` faked out the same way test_reserving_an_edit_session_...
    above does — commit_progress()'s first commit always tries to open a real
    PR, which has nothing to do with what this test is actually checking.
    """
    import agents.question_bank as question_bank
    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "create"]:
            return "https://github.com/example/repo/pull/1\n"
        return real_run(args, cwd)

    monkeypatch.setattr(question_bank, "_run", fake_run)

    long_stem = (
        "questions-STACK TEST -- ALGEBRA LINEARE-Determine a cartesian equation "
        "of a line-20260720-0948-U07.01"
    )
    relative_path = f"{long_stem}/{long_stem}.xml"
    session, _ = start_editing_session(relative_path=None, bank_root=bank)
    commit_progress(session, relative_path, QUESTION, "Long path regression test")
    assert _git(["show", f"{session.branch_name}:questions/{relative_path}"], cwd=bank) == QUESTION


def test_reserving_an_edit_session_migrates_a_flat_question_and_reports_the_real_path(monkeypatch, bank):
    """
    reserve_editing_session_for_edit() must hand back the path work actually
    landed at, not the flat one it was asked to edit — a caller that kept
    using the original flat path (see agents/planned_authoring.py's
    _execute_issue_action(), the one real caller) would build a PR
    title/push_and_open_pr() call pointed at a path this branch no longer
    has, after a migration.

    `gh pr create` is faked out here the same way started_session()'s
    docstring explains for every other gh-touching path in this file —
    everything else, including the real git mv/commit migration does, runs
    for real.
    """
    import agents.question_bank as question_bank
    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "create"]:
            return "https://github.com/example/repo/pull/1\n"
        return real_run(args, cwd)

    monkeypatch.setattr(question_bank, "_run", fake_run)

    write_question(bank, "Tests/flat_question.xml", QUESTION)
    write_question(bank, "Tests/flat_question.md", "old history")

    session, final_path = reserve_editing_session_for_edit(
        "Tests/flat_question.xml", "#1", "Reserved as part of issue #1.", bank_root=bank,
    )

    assert final_path == "Tests/flat_question/flat_question.xml"
    assert session.relative_path == final_path
    xml, metadata, _fields = read_session_files(session, final_path, bank_root=bank)
    assert xml == QUESTION
    assert "old history" in metadata
    assert "Reserved as part of issue #1" in metadata


def test_reserving_an_edit_of_a_gitsync_question_never_migrates_it_into_a_folder(monkeypatch, bank):
    """
    A gitsync bank's layout doesn't support folder-per-question (see
    BankLayout.supports_folder_per_question) — reserving an edit must
    leave a gitsync-tracked file exactly where it was, since moving it
    would desync gitsync's own manifest (keyed by filepath).
    """
    import agents.question_bank as question_bank
    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "create"]:
            return "https://github.com/example/repo/pull/1\n"
        return real_run(args, cwd)

    monkeypatch.setattr(question_bank, "_run", fake_run)

    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    write_gitsync_question(bank, "Modelling/q.md", "old history")

    session, final_path = reserve_editing_session_for_edit(
        "Modelling/q.xml", "#1", "Reserved as part of issue #1.", bank_root=bank, layout="gitsync",
    )

    assert final_path == "Modelling/q.xml"  # unchanged — never nested into Modelling/q/q.xml
    assert session.relative_path == final_path
    xml, metadata, _fields = read_session_files(session, final_path, bank_root=bank)
    assert xml == QUESTION
    assert "old history" in metadata
    assert "Reserved as part of issue #1" in metadata


# --- reading ---------------------------------------------------------------

def test_reads_a_question_from_main(bank):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    assert read_question_file("algebra/roots/roots.xml", bank_root=bank) == QUESTION


def test_reading_a_missing_question_raises_rather_than_returning_empty(bank):
    """
    Silence here would look identical to "an empty stub", which is a real
    and different state — that ambiguity is exactly what crashed a live run
    (see PROJECT_LOG.md, edit_target_missing).
    """
    with pytest.raises(ValueError):
        read_question_file("nope/missing.xml", bank_root=bank)


def test_a_question_named_loosely_is_found_by_the_banks_own_path(bank):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    for given in ("algebra/roots/roots", "algebra/roots", "questions/algebra/roots/roots.xml", "/algebra/roots/roots.xml",
                  "algebra\\roots\\roots.xml", "algebra/roots/roots.xml"):
        assert path_as_the_bank_has_it(given, bank_root=bank) == "algebra/roots/roots.xml", given
    for given in ("", "algebra", "algebra/other", "algebra/roots/other.xml"):  # nothing fits: left for the caller to refuse
        assert path_as_the_bank_has_it(given, bank_root=bank) == given


def test_question_file_exists_distinguishes_present_from_absent(bank):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    assert question_file_exists("algebra/roots/roots.xml", bank_root=bank)
    assert not question_file_exists("algebra/nope.xml", bank_root=bank)


def test_listing_questions_returns_only_xml_not_companion_files(bank):
    """
    Every question has .md/.plan.md siblings; an unfiltered listing would
    report three times as many "questions" as exist.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    write_question(bank, "algebra/roots/roots.md", "# metadata")
    write_question(bank, "algebra/roots/roots.plan.md", "# plan")
    assert list_question_files(bank_root=bank) == ["algebra/roots/roots.xml"]


def test_reading_all_questions_at_once_matches_reading_them_one_by_one(bank):
    """
    The dev UI's Question dropdown labels every option with its idnumber
    and tags (2026-09-30), so it reads the whole bank in one git call. The
    byte-size framing of `cat-file --batch` is where this could go wrong
    quietly: a non-ASCII character (2+ bytes, 1 char) would shift every
    later file if sizes were counted in characters.
    """
    accented = "<quiz><question type='stack'><name><text>Proiezione — è ortogonale</text></name></question></quiz>"
    write_question(bank, "a/first.xml", accented)
    write_question(bank, "b/second.xml", QUESTION)
    write_question(bank, "b/second.md", "# metadata")
    fetch_bank(bank_root=bank)
    everything = read_all_question_files(bank_root=bank)
    assert sorted(everything) == list_question_files(bank_root=bank) == ["a/first.xml", "b/second.xml"]
    for path, xml in everything.items():
        assert xml == read_question_file(path, bank_root=bank)


def test_a_question_whose_path_has_an_accented_letter_is_listed_and_read(bank):
    """
    Regression (2026-11-18): git quotes a non-ASCII path in its listings
    ("questions/Proporzionalit\\303\\240/..."), so the `.xml` filter dropped
    it. Importing the Trieste Moodle bank lost 26 of 392 questions that way.
    """
    path = "Session 1 - Proporzionalità/Rette è funzioni/Rette è funzioni.xml"
    write_question(bank, path, QUESTION)
    assert list_question_files(bank_root=bank) == [path]
    fetch_bank(bank_root=bank)
    assert read_all_question_files(bank_root=bank) == {path: QUESTION}


def test_reading_all_questions_of_a_gitsync_bank_skips_its_category_marker(bank):
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    write_gitsync_question(bank, "Modelling/gitsync_category.xml", "<quiz><question type='category'/></quiz>")
    fetch_bank(bank_root=bank)
    assert read_all_question_files(bank_root=bank, layout="gitsync") == {"Modelling/q.xml": QUESTION}


def test_reading_a_gitsync_question_looks_under_top_not_questions(bank):
    write_gitsync_question(bank, "Modelling/ANOVA/q.xml", QUESTION)
    assert read_question_file("Modelling/ANOVA/q.xml", bank_root=bank, layout="gitsync") == QUESTION
    # Same relative path, read under the native layout's questions/ folder instead: nothing there.
    assert not question_file_exists("Modelling/ANOVA/q.xml", bank_root=bank)


def test_listing_a_gitsync_bank_excludes_its_own_category_marker(bank):
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    write_gitsync_question(bank, "Modelling/gitsync_category.xml", "<quiz><question type='category'/></quiz>")
    assert list_question_files(bank_root=bank, layout="gitsync") == ["Modelling/q.xml"]


def test_an_awkward_auto_generated_moodle_filename_can_be_read(bank):
    """
    Regression for a confirmed live crash (2026-07-13): `git show
    "rev:path"` on Windows fell back to a filesystem stat() while resolving
    "is this rev:path or a filename containing a colon?", and failed with
    "Filename too long" — on exactly the auto-generated export names the
    edit-old-questions feature exists to handle. Fixed by using
    ls-tree/cat-file, which take rev and path as separate arguments and
    never hit that ambiguity.

    The name here is shortened from the real 170-char original: a temp dir
    is already deep enough that the full one exceeds Windows' 260-char
    MAX_PATH at write time, which would fail this test for a reason that
    has nothing to do with the bug. The spaces and dashes are what matter —
    they're what made git's rev:path parsing ambiguous in the first place.
    """
    awkward = "Tests/questions-STACK TEST -- ALGEBRA LINEARE-Determine equations-20260713-1017.xml"
    write_question(bank, awkward, QUESTION)
    assert read_question_file(awkward, bank_root=bank) == QUESTION


def test_unicode_content_survives_a_git_round_trip(bank):
    """
    Regression for a real silent-corruption bug: subprocess decoded git's
    UTF-8 output with the OS codepage (cp1252 on Windows) and mangled
    em-dashes with no error — which would corrupt an "## Entry N — agent"
    header and make the metadata misparse invisibly.
    """
    content = "<quiz><!-- α — β ≤ γ, naïve café --></quiz>"
    write_question(bank, "algebra/unicode/unicode.xml", content)
    assert read_question_file("algebra/unicode/unicode.xml", bank_root=bank) == content


# --- slugify -----------------------------------------------------------

def test_slugify_truncates_a_long_moodle_export_name():
    """
    Regression for a confirmed live crash (2026-07-20): start_editing_session()
    builds a branch name as f"question-edit/{slug}-{timestamp}", and _slugify()
    used to keep the WHOLE cleaned-up filename with no length cap — for a real,
    170+ char auto-generated Moodle-export filename, that produced a branch
    name too long for the filesystem, and `git checkout -b` failed outright,
    permanently blocking that question from ever getting a branch (there is
    no shorter path through this code once the file itself is that long).
    """
    long_name = (
        "questions-STACK TEST -- ALGEBRA LINEARE-Determine parametric and cartesian "
        "equations of the line in standard three-dimensional affine space-20260720-0950-U07.04.xml"
    )
    slug = _slugify(long_name)
    assert len(slug) <= 40


def test_slugify_does_not_end_in_a_trailing_hyphen_after_truncation():
    """Truncating mid-word can leave a dangling '-' right at the cut point — stripped, not left in the branch name."""
    long_name = "a-" * 100 + ".xml"  # every other character is a hyphen, so a naive cut is likely to land on one
    slug = _slugify(long_name)
    assert not slug.endswith("-")


def test_slugify_short_names_are_unaffected():
    """The common case (a normal, short filename) must come out exactly as before — no truncation artifact."""
    assert _slugify("algebra/roots/roots.xml") == "roots"


# --- sessions --------------------------------------------------------------

def test_starting_a_session_branches_and_returns_existing_content(bank):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, existing = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    assert existing == QUESTION
    assert session.branch_name.startswith("question-edit/")


def test_starting_a_new_question_session_reads_nothing(bank):
    """relative_path=None means a brand-new question — there's nothing to read yet."""
    session, existing = start_editing_session(None, bank_root=bank)
    assert existing is None
    assert session.branch_name.startswith("question-edit/")


def test_ensure_worktree_enables_core_longpaths(bank):
    """
    Live-test crash, 2026-07-22 (see PROJECT_LOG.md): resuming a branch that
    predated a filename-shortening cleanup crashed `git worktree add`
    outright on Windows ("Filename too long") because core.longpaths wasn't
    set. Every worktree creation now sets it unconditionally, regardless of
    whether this particular branch happens to need it.
    """
    start_editing_session(None, bank_root=bank)
    assert _git(["config", "--get", "core.longpaths"], cwd=bank).strip() == "true"


def started_session(bank, relative_path, layout="native"):
    """
    A session with a PR already recorded against it.

    commit_progress opens a PR via `gh` on a session's FIRST commit (when
    pr_url is None) and plain-pushes on every commit after — so pre-setting
    pr_url puts these tests on the "PR already exists" path and keeps them
    off the network. This is the real contract, not a workaround: PR
    creation itself needs a genuine GitHub remote and `gh` auth, so it stays
    live-test territory (see TODO.md's To Test section) rather than
    something this suite pretends to cover.
    """
    session, _ = start_editing_session(relative_path, bank_root=bank, layout=layout)
    session.pr_url = "https://github.com/example/repo/pull/1"
    return session


def test_committed_work_is_readable_from_the_session_branch(bank):
    """
    The core of stateless-via-GitHub: each agent reads the branch, not
    in-process state. If a commit isn't visible to the next read, every
    agent after it works from stale content.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session = started_session(bank, "algebra/roots/roots.xml")

    revised = "<quiz><question type='stack'><name><text>REVISED</text></name></question></quiz>"
    metadata = append_entry(
        new_metadata_file("algebra/roots/roots.xml"),
        MetadataEntry(sequence=1, agent="author", body="revised it"),
    )
    commit_progress(session, "algebra/roots/roots.xml", revised, "author: revise", metadata_content=metadata)

    xml, metadata_back, _ = read_session_files(session, "algebra/roots/roots.xml", bank_root=bank)
    assert xml == revised
    assert "revised it" in metadata_back


def test_xml_and_metadata_land_in_one_commit_so_they_cannot_drift(bank):
    """
    One commit tells the whole story of one round: the XML change via git's
    diff, the reasoning via the metadata append. Split across two commits,
    a reader (or a resumed session) could see one without the other.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session = started_session(bank, "algebra/roots/roots.xml")

    metadata = append_entry(
        new_metadata_file("algebra/roots/roots.xml"),
        MetadataEntry(sequence=1, agent="author", body="reasoning"),
    )
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>NEW</quiz>", "author: round 1",
                    metadata_content=metadata)

    # By branch name, not "HEAD": the commit landed in the session's own
    # worktree, whose HEAD `bank` (the registered clone) doesn't share —
    # only refs/objects are shared across worktrees, so `bank` can still
    # read the commit, just not as "HEAD".
    changed = _git(["show", "--name-only", "--format=", session.branch_name], cwd=bank).split()
    assert "questions/algebra/roots/roots.xml" in changed
    assert "questions/algebra/roots/roots_logs.md" in changed


def test_committing_a_gitsync_question_writes_flat_under_top(bank):
    """
    A gitsync bank's session writes land under top/, flat — never nested
    into a folder-per-question layout the way a native bank's would.
    """
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    session = started_session(bank, "Modelling/q.xml", layout="gitsync")

    metadata = append_entry(
        new_metadata_file("Modelling/q.xml"),
        MetadataEntry(sequence=1, agent="author", body="reasoning"),
    )
    commit_progress(session, "Modelling/q.xml", "<quiz>NEW</quiz>", "author: round 1", metadata_content=metadata)

    changed = _git(["show", "--name-only", "--format=", session.branch_name], cwd=bank).split()
    assert "top/Modelling/q.xml" in changed
    assert "top/Modelling/q.md" in changed  # flat naming — never "q_logs.md"


def test_main_is_untouched_by_work_on_a_session_branch(bank):
    """A session must not change main until its PR is merged."""
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>CHANGED</quiz>", "author: revise")
    assert read_question_file("algebra/roots/roots.xml", bank_root=bank) == QUESTION


def test_two_saves_of_one_draft_in_the_same_moment_both_go_in(bank):
    """2026-12-31: Save draft pressed as the author's second look was being saved was refused by git."""
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>0</quiz>", "first")
    with ThreadPoolExecutor(4) as several:
        for saved in [several.submit(commit_progress, session, "algebra/roots/roots.xml", f"<quiz>{n}</quiz>", f"save {n}") for n in range(1, 5)]:
            saved.result()   # none refused
    said = subprocess.run(["git", "log", "--format=%s", session.branch_name], cwd=bank, capture_output=True, text=True).stdout
    assert all(f"save {n}" in said for n in range(1, 5))


def test_reading_session_files_tolerates_a_question_with_no_metadata_yet(bank):
    """An old question predating the metadata feature is a normal state, not a failure."""
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    xml, metadata, fields = read_session_files(session, "algebra/roots/roots.xml", bank_root=bank)
    assert xml == QUESTION
    assert metadata == ""
    assert fields == ""


def test_session_baseline_is_where_this_sessions_own_history_starts(bank):
    """
    The baseline separates "already merged" entries from this session's,
    which is what entries_since() scopes agent context to. Getting it wrong
    silently feeds agents either too much history or none.
    """
    metadata = append_entry(
        new_metadata_file("algebra/roots/roots.xml"),
        MetadataEntry(sequence=1, agent="planner", body="from a previous, merged session"),
    )
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    # _logs_path_for's folder-per-question form — see the convention test above.
    write_question(bank, "algebra/roots/roots_logs.md", metadata)

    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    assert session_baseline_sequence(session, "algebra/roots/roots.xml", bank_root=bank) == 2


# --- PR body closing-line derivation (2026-07-19) ---------------------------
#
# push_and_open_pr() itself calls real `gh` and so is deliberately untested
# here, same convention as every other gh-touching function in this module
# (see module docstring) — this is the pure string logic pulled out of it
# specifically so it CAN be tested without gh: given a body and whatever
# issue_ref/closes_on_merge is recorded in a question's metadata, does the
# right "Closes #N."/"Part of #N." line get appended. Regression coverage
# for a real bug found live: the closing line used to be built by the
# CALLER and passed straight into a full-overwrite `gh pr edit --body`, so
# any later caller that updated the body for an unrelated reason (a build
# result, a plan) silently destroyed it — see PROJECT_LOG.md, 2026-07-19.

def _metadata_with(issue_ref="", closes_on_merge=False):
    text = new_metadata_file("a/b.xml")
    return append_entry(text, MetadataEntry(
        sequence=1, agent="concierge", body="reserved", issue_ref=issue_ref, closes_on_merge=closes_on_merge,
    ))


def test_closing_line_appended_when_this_branch_closes_the_issue():
    metadata = _metadata_with(issue_ref="#46", closes_on_merge=True)
    assert _pr_body_with_closing_line("Some PR body.", metadata) == "Some PR body.\n\nCloses #46."


def test_part_of_line_appended_when_this_branch_does_not_close_the_issue():
    metadata = _metadata_with(issue_ref="#46", closes_on_merge=False)
    assert _pr_body_with_closing_line("Some PR body.", metadata) == "Some PR body.\n\nPart of #46."


def test_an_empty_body_becomes_just_the_closing_line():
    """The very first PR body a branch ever gets (see _execute_issue_action) is exactly this case."""
    metadata = _metadata_with(issue_ref="#46", closes_on_merge=True)
    assert _pr_body_with_closing_line("", metadata) == "Closes #46."


def test_no_issue_ref_recorded_leaves_the_body_untouched():
    """A question predating the issue-linked-branch feature has no issue_ref — nothing to append."""
    metadata = _metadata_with()
    assert _pr_body_with_closing_line("Some PR body.", metadata) == "Some PR body."


def test_a_later_body_update_still_gets_the_closing_line_reapplied():
    """
    The exact bug this replaced: a caller that knows nothing about issues
    (e.g. a build-result/plan update) hands in a plain body — the closing
    line must still land, derived fresh from metadata, not from whatever
    the body previously contained.
    """
    metadata = _metadata_with(issue_ref="#46", closes_on_merge=True)
    plan_body = "Automated authoring via stack-agents-michele.\n\nPlan:\nGOAL: ..."
    result = _pr_body_with_closing_line(plan_body, metadata)
    assert result.endswith("Closes #46.")
    assert "Plan:" in result


# --- concurrent sessions / worktree isolation (2026-07-20) ------------------
#
# Two sessions used to share one working tree (the bank's own clone), so
# start_editing_session()/commit_progress() checking out a branch in one
# session could stomp on another session's in-progress work. Each session now
# gets its own `git worktree` off the same clone instead — these tests cover
# that isolation, plus the crash-recovery paths merge_pr()/close_pr()'s
# cleanup wouldn't run for. merge_pr()/close_pr() themselves call real `gh`
# and stay untested here, same convention as push_and_open_pr() above;
# delete_branch() calls no `gh` at all, so it's covered directly.

def test_starting_a_session_gives_it_its_own_worktree_directory(bank):
    session, _ = start_editing_session(None, bank_root=bank)
    assert os.path.isdir(session.worktree_path)
    assert os.path.abspath(session.worktree_path) != os.path.abspath(bank)
    checked_out = _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=session.worktree_path)
    assert checked_out == session.branch_name


def test_worktree_dir_stays_short_regardless_of_branch_name_length():
    """
    Regression test for a real live failure, 2026-07-21 (see PROJECT_LOG.md,
    "A record/replay backend"'s live-test follow-up): the OLD _worktree_dir_for
    embedded the entire branch name verbatim, so a realistic worst-case branch
    name (a full _SLUG_MAX_LENGTH=40-char slug + timestamp + uuid8, ~80 chars)
    made `git worktree add`'s own checkout fail with "Filename too long" on
    ORDINARY, already-reasonable per-question files (not just genuinely
    oversized legacy ones) — nearly all of Windows' ~260-char MAX_PATH budget
    was gone before a single file's own relative path even started. The fix
    must keep this directory name short and BOUNDED, independent of how long
    branch_name itself is.
    """
    short_branch = "question-edit/x-20260721_113501-9b529faa"
    worst_case_branch = "question-edit/" + ("x" * 40) + "-20260721_113501-9b529faa"

    short_dir = _worktree_dir_for("C:\\some\\bank", short_branch)
    worst_case_dir = _worktree_dir_for("C:\\some\\bank", worst_case_branch)

    # The whole point: a much longer branch name must not produce a much
    # longer directory name. Generous cap (well under the old ~80-char
    # embedded branch name), not pinned to one exact number.
    assert len(os.path.basename(worst_case_dir)) < 40
    # Same length bound regardless of how short or long branch_name was.
    assert len(os.path.basename(short_dir)) < 40


def test_worktree_dir_for_is_deterministic_and_unique_per_branch():
    """
    Two properties _ensure_worktree() actually depends on: the SAME branch
    name must always map to the SAME directory (crash-recovery reuse — see
    _ensure_worktree()'s own docstring), and two DIFFERENT branch names must
    never collide onto the same directory (two sessions would then fight over
    one worktree).
    """
    branch_a = "question-edit/algebra-roots-20260721_113501-9b529faa"
    branch_b = "question-edit/algebra-roots-20260721_113502-1a2b3c4d"

    assert _worktree_dir_for("C:\\some\\bank", branch_a) == _worktree_dir_for("C:\\some\\bank", branch_a)
    assert _worktree_dir_for("C:\\some\\bank", branch_a) != _worktree_dir_for("C:\\some\\bank", branch_b)


def test_session_with_a_realistic_long_branch_name_gets_a_short_worktree_path(bank):
    """
    End-to-end version of test_worktree_dir_stays_short_regardless_of_branch_name_length
    above, through the real start_editing_session() path rather than calling
    _worktree_dir_for() directly — confirms the fix actually reaches a real
    session, not just the pure function in isolation.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    assert len(os.path.basename(session.worktree_path)) < 40
    assert os.path.isdir(session.worktree_path)


def test_the_registered_clone_never_switches_branches_for_a_new_session(bank):
    """
    The actual race this whole feature exists to fix: starting a session
    used to `git checkout -b` right in the shared clone. Now it must stay
    on `main` throughout, since a second, concurrent session reads/writes
    through the very same directory.
    """
    start_editing_session(None, bank_root=bank)
    assert _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=bank) == "main"


def test_two_sessions_started_back_to_back_get_independent_worktrees(bank):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session_a, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session_b, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    session_a.pr_url = "https://github.com/example/repo/pull/1"  # see started_session()'s docstring

    assert session_a.worktree_path != session_b.worktree_path
    assert session_a.branch_name != session_b.branch_name

    revised = "<quiz>FROM SESSION A</quiz>"
    commit_progress(session_a, "algebra/roots/roots.xml", revised, "author: session A round")

    # Session B's own worktree must still show ITS branch checked out,
    # untouched by session A's commit — this is the exact failure mode a
    # shared working tree used to allow.
    assert _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=session_b.worktree_path) == session_b.branch_name
    xml_b, _, _ = read_session_files(session_b, "algebra/roots/roots.xml", bank_root=bank)
    assert xml_b == QUESTION


def test_resuming_reuses_a_worktree_a_crashed_run_left_behind(bank):
    """
    merge_pr()/close_pr() are what normally remove a session's worktree —
    a crash means neither ever runs, so the worktree is still sitting
    there, still checked out, when the branch is resumed. Must be reused,
    not treated as an error ("branch already checked out").
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    original, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    original.pr_url = "https://github.com/example/repo/pull/1"  # see started_session()'s docstring
    commit_progress(original, "algebra/roots/roots.xml", "<quiz>V1</quiz>", "author: round 1")

    resumed, relative_paths = resume_editing_session(original.branch_name, bank_root=bank)

    assert resumed.worktree_path == original.worktree_path
    assert relative_paths == ["algebra/roots/roots.xml"]


def test_resuming_a_gitsync_session_excludes_the_category_marker(bank):
    """
    A session branch forks from main, so a category marker already on main
    (gitsync's own housekeeping — see BankLayout.excluded_filenames) is
    just as visible on the branch as any real question, and must be
    filtered out here the same way list_question_files() already is.
    """
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    write_gitsync_question(bank, "Modelling/gitsync_category.xml", "<quiz><question type='category'/></quiz>")
    original, _ = start_editing_session("Modelling/q.xml", bank_root=bank, layout="gitsync")
    original.pr_url = "https://github.com/example/repo/pull/1"  # see started_session()'s docstring
    commit_progress(original, "Modelling/q.xml", "<quiz>V1</quiz>", "author: round 1")

    resumed, relative_paths = resume_editing_session(original.branch_name, bank_root=bank, layout="gitsync")

    assert relative_paths == ["Modelling/q.xml"]


def test_resuming_recovers_when_the_worktree_directory_was_deleted_out_from_under_git(bank):
    """
    A harder crash than the one above: the worktree's own directory is
    gone (killed mid-`git worktree add`, or removed by hand), but git's
    own admin records still say the branch is checked out there. Must
    self-heal via `git worktree prune` rather than fail outright.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    original, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    original.pr_url = "https://github.com/example/repo/pull/1"  # see started_session()'s docstring
    commit_progress(original, "algebra/roots/roots.xml", "<quiz>V1</quiz>", "author: round 1")
    shutil.rmtree(original.worktree_path)

    resumed, relative_paths = resume_editing_session(original.branch_name, bank_root=bank)

    assert os.path.isdir(resumed.worktree_path)
    assert relative_paths == ["algebra/roots/roots.xml"]


def test_resuming_a_branch_only_known_to_origin_creates_a_fresh_worktree(bank):
    """
    The case where this machine's clone never had a local copy of the
    branch at all — e.g. resuming a session someone else's run pushed.
    """
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    original, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    original.pr_url = "https://github.com/example/repo/pull/1"  # see started_session()'s docstring
    commit_progress(original, "algebra/roots/roots.xml", "<quiz>V1</quiz>", "author: round 1")
    branch_name = original.branch_name
    shutil.rmtree(original.worktree_path)
    _git(["worktree", "prune"], cwd=bank)
    _git(["branch", "-D", branch_name], cwd=bank)

    resumed, relative_paths = resume_editing_session(branch_name, bank_root=bank)

    assert os.path.isdir(resumed.worktree_path)
    assert relative_paths == ["algebra/roots/roots.xml"]


def test_resuming_ignores_a_closed_pr_and_reports_no_pr_url(monkeypatch, bank):
    """
    Regression for a real crash, live 2026-07-24: `gh pr view` finds ANY PR
    ever opened from a branch, open or not. A branch whose PR was closed
    (e.g. an earlier session's ABANDON — that closes the PR but leaves the
    branch itself in place, resumable) still had `gh pr view` return that
    closed PR's URL, so session.pr_url looked "already set" and
    commit_progress() never opened a fresh one — merge_pr()'s own
    `gh pr merge` then failed outright at the very end of a real, approved
    session with "Pull Request is not mergeable". Only an OPEN PR should
    count; a closed one must resolve to pr_url=None, same as no PR at all.
    """
    import agents.question_bank as question_bank
    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "view"]:
            return json.dumps({"url": "https://github.com/example/repo/pull/39", "state": "CLOSED"})
        return real_run(args, cwd)

    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    original, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    original.pr_url = "https://github.com/example/repo/pull/1"
    commit_progress(original, "algebra/roots/roots.xml", "<quiz>V1</quiz>", "author: round 1")

    monkeypatch.setattr(question_bank, "_run", fake_run)
    resumed, _ = resume_editing_session(original.branch_name, bank_root=bank)

    assert resumed.pr_url is None


def test_resuming_uses_an_open_prs_url(monkeypatch, bank):
    """Companion to the closed-PR test above: a genuinely OPEN PR must still be picked up normally."""
    import agents.question_bank as question_bank
    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "view"]:
            return json.dumps({"url": "https://github.com/example/repo/pull/39", "state": "OPEN"})
        return real_run(args, cwd)

    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    original, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    original.pr_url = "https://github.com/example/repo/pull/1"
    commit_progress(original, "algebra/roots/roots.xml", "<quiz>V1</quiz>", "author: round 1")

    monkeypatch.setattr(question_bank, "_run", fake_run)
    resumed, _ = resume_editing_session(original.branch_name, bank_root=bank)

    assert resumed.pr_url == "https://github.com/example/repo/pull/39"


def test_delete_branch_removes_the_sessions_worktree(bank):
    session, _ = start_editing_session(None, bank_root=bank)
    worktree_path = session.worktree_path

    delete_branch(session, bank_root=bank)

    assert not os.path.exists(worktree_path)


def test_abandoning_a_session_that_keeps_its_branch_survives_the_prs_worktree_removal(bank, monkeypatch):
    """
    Live crash, 2026-07-23: agents/planned_authoring.py's _handle_abandon()
    used to call close_pr() — which unconditionally removes this session's
    worktree, see close_pr()'s own docstring — BEFORE running the "keep the
    branch, but revert" choice's commit_progress() call, which still needs
    that same worktree to do its own `git checkout`. The moment a real
    abandoned session actually had an open PR (so close_pr() ran) and the
    user chose "keep, revert" rather than "delete", that commit_progress()
    call crashed with a NotADirectoryError against the just-removed
    directory. _handle_abandon() now runs the revert commit first and only
    tears the worktree down afterward; this pins that ordering down so it
    can't quietly regress back.

    `gh pr close` is faked out here the same way push_and_open_pr()/
    merge_pr()/close_pr() already stay untested for their own `gh` calls
    (see started_session()'s docstring) — everything else, including the
    real `git worktree remove` close_pr() does internally, runs for real.
    """
    import agents.question_bank as question_bank
    from agents.planned_authoring import _handle_abandon

    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "close"]:
            return ""
        return real_run(args, cwd)

    monkeypatch.setattr(question_bank, "_run", fake_run)
    monkeypatch.setattr("agents.planned_authoring._ask_give_up", lambda: "put back")

    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>WIP</quiz>", "author: round 1")

    _handle_abandon(session, "algebra/roots/roots.xml", QUESTION)

    xml, _metadata, _fields = read_session_files(session, "algebra/roots/roots.xml", bank_root=bank)
    assert xml == QUESTION


# --- prune_stale_worktrees' pure decision logic -----------------------------
#
# prune_stale_worktrees()'s real success path calls real `gh pr list` and
# stays untested here (same convention as push_and_open_pr()/merge_pr()/
# close_pr()) — this is the selection logic pulled out specifically so it can
# be tested without gh, mirroring _pr_body_with_closing_line() above. Its
# network-failure resilience (below) is tested directly instead, since that
# only needs _run mocked, not a real gh call.

def test_prune_stale_worktrees_survives_a_network_failure(bank, monkeypatch):
    """
    Live-test crash, 2026-07-22 (see PROJECT_LOG.md): a transient network
    blip during `git fetch origin` crashed the whole pipeline, since
    prune_stale_worktrees() runs as a side effect of every
    list_unfinished_sessions() call (see agents/concierge.py) — a far more
    common operation than the cleanup sweep it rides along with.
    """
    import agents.question_bank as question_bank

    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:2] == ["git", "fetch"]:
            raise RuntimeError("Command failed: git fetch origin\nCould not connect to server")
        return real_run(args, cwd)

    monkeypatch.setattr(question_bank, "_run", fake_run)

    assert prune_stale_worktrees(bank_root=bank) == []

def test_prune_selects_question_edit_branches_with_no_open_pr():
    worktree_branches = [
        ("/wt/a", "question-edit/roots-20260720_100000"),
        ("/wt/b", "question-edit/roots-20260720_110000"),
    ]
    assert _worktrees_to_prune(worktree_branches, live_branches=set()) == ["/wt/a", "/wt/b"]


def test_prune_leaves_a_branch_with_an_open_pr_alone():
    worktree_branches = [("/wt/a", "question-edit/roots-20260720_100000")]
    live = {"question-edit/roots-20260720_100000"}
    assert _worktrees_to_prune(worktree_branches, live_branches=live) == []


def test_prune_never_touches_a_worktree_it_didnt_create():
    """Safety net: only this module's own naming convention is ever a candidate."""
    worktree_branches = [("/wt/main", "main"), ("/wt/other", "someone-elses-feature-branch")]
    assert _worktrees_to_prune(worktree_branches, live_branches=set()) == []


# --- _run()'s retry on transient git lock contention ------------------------
#
# Added 2026-07-23 for running several editing sessions against the SAME
# shared bank clone at once (see EditingSession's docstring) — a git lock
# held for a moment by another concurrent session's own git call is not a
# real failure and shouldn't crash a session over it. _is_transient_git_error
# is tested directly (pure, no subprocess); _run's actual retry loop is
# tested with subprocess.run mocked, same "mock only the retry mechanics,
# not git itself" scope as test_prune_stale_worktrees_survives_a_network_failure
# above.

@pytest.mark.parametrize("stderr", [
    "fatal: Unable to create '/repo/.git/index.lock': File exists.",
    "fatal: cannot lock ref 'refs/remotes/origin/main'",
    "error: unable to create '/repo/.git/worktrees/foo/HEAD.lock'",
    "fatal: Another git process seems to be running in this repository",
    "FATAL: ANOTHER GIT PROCESS SEEMS TO BE RUNNING",  # case-insensitive
    # live 2026-10-09: parallel runs on Windows, one rewriting .git/config
    "warning: unable to access '.git/config': Permission denied\nfatal: unknown error occurred while reading the configuration files",
    "error: could not lock config file .git/config: File exists",
    # live 2026-10-20 (afternoon): the same race, the path absolute; it crashed a session
    "warning: unable to access 'C:/Users/ACER/question-banks/test-stack-questions/.git/config': Permission denied\n"
    "fatal: unknown error occurred while reading the configuration files",
])
def test_is_transient_git_error_matches_known_lock_wording(stderr):
    assert _is_transient_git_error(stderr) is True


@pytest.mark.parametrize("stderr", [
    "fatal: pathspec 'no-such-file.xml' did not match any files",
    "fatal: 'nonexistent-branch' is not a commit and a branch cannot be created from it",
    "error: failed to push some refs (non-fast-forward)",
    # 2026-11-25: a clone whose checkout hit Windows' path limit; retried, it hid itself behind "already exists"
    "error: unable to create file questions/a/b.xml: Filename too long\nfatal: unable to checkout working tree",
    "",
])
def test_is_transient_git_error_does_not_match_a_real_failure(stderr):
    """A real error must never be mistaken for lock contention and silently retried away."""
    assert _is_transient_git_error(stderr) is False


def _fake_completed_process(returncode, stdout="", stderr=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def test_run_retries_a_transient_lock_error_then_succeeds(monkeypatch):
    import agents.question_bank as question_bank

    monkeypatch.setattr(question_bank.time, "sleep", lambda seconds: None)
    calls = []

    def fake_subprocess_run(args, cwd, stdin, capture_output, text, encoding):
        assert stdin is question_bank.subprocess.DEVNULL   # never the server's own (2026-10-12, WinError 6)
        calls.append(args)
        if len(calls) < 2:
            return _fake_completed_process(128, stderr="fatal: Unable to create '.git/index.lock': File exists.")
        return _fake_completed_process(0, stdout="deadbeef\n")

    monkeypatch.setattr(question_bank.subprocess, "run", fake_subprocess_run)

    result = _run(["git", "fetch", "origin", "main"], cwd="/fake/repo")

    assert result == "deadbeef"
    assert len(calls) == 2


def test_run_does_not_retry_a_real_git_failure(monkeypatch):
    """A genuine error (bad path, no such branch...) must raise on the very first attempt — no retry, no delay."""
    import agents.question_bank as question_bank

    sleep_calls = []
    monkeypatch.setattr(question_bank.time, "sleep", lambda seconds: sleep_calls.append(seconds))
    calls = []

    def fake_subprocess_run(args, cwd, stdin, capture_output, text, encoding):
        calls.append(args)
        return _fake_completed_process(128, stderr="fatal: pathspec 'missing.xml' did not match any files")

    monkeypatch.setattr(question_bank.subprocess, "run", fake_subprocess_run)

    with pytest.raises(RuntimeError, match="pathspec"):
        _run(["git", "show", "main:questions/missing.xml"], cwd="/fake/repo")

    assert len(calls) == 1
    assert sleep_calls == []


def test_run_gives_up_after_max_attempts_on_sustained_lock_contention(monkeypatch):
    """A lock that never clears (not just a momentary blip) must still eventually surface, not retry forever."""
    import agents.question_bank as question_bank

    monkeypatch.setattr(question_bank.time, "sleep", lambda seconds: None)
    calls = []

    def fake_subprocess_run(args, cwd, stdin, capture_output, text, encoding):
        calls.append(args)
        return _fake_completed_process(128, stderr="fatal: Unable to create '.git/index.lock': File exists.")

    monkeypatch.setattr(question_bank.subprocess, "run", fake_subprocess_run)

    with pytest.raises(RuntimeError, match="index.lock"):
        _run(["git", "fetch", "origin", "main"], cwd="/fake/repo")

    assert len(calls) == question_bank._GIT_RETRY_MAX_ATTEMPTS


# --- Concierge admin tools (2026-07-23) -------------------------------------
#
# list_repo_files/read_repo_file/write_repo_file/delete_repo_file/
# create_repo_branch/delete_repo_branch act on the WHOLE repo, not just
# questions/, and (for write/delete) push straight to main with no
# branch/PR — see question_bank.py's module docstring, "A SECOND, BROADER
# EXCEPTION." merge_branch_to_main is deliberately untested here — same
# convention as push_and_open_pr()/merge_pr()/close_pr() above (see that
# section's own comment): it always calls real `gh` first, before pytest
# could ever reach its plain-git fallback path.

def _write_repo_root_file(bank_root, relative_path, content):
    """
    Like conftest.py's write_question, but at the repo root rather than
    under questions/ — for testing the repo-wide (not questions/-scoped)
    admin tools against a path they wouldn't ordinarily touch.
    """
    full = os.path.join(bank_root, relative_path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    _git(["add", "."], cwd=bank_root)
    _git(["commit", "-m", f"add {relative_path}"], cwd=bank_root)
    _git(["push", "origin", "main"], cwd=bank_root)


def test_list_repo_files_is_not_limited_to_questions(bank):
    _write_repo_root_file(bank, "planning/notes.md", "# notes")
    files = list_repo_files(bank_root=bank)
    assert "planning/notes.md" in files
    assert "questions/.gitkeep" in files


def test_read_repo_file_reads_anything_not_just_questions(bank):
    _write_repo_root_file(bank, "README.md", "# a bank")
    assert read_repo_file("README.md", bank_root=bank) == "# a bank"


def test_read_repo_file_raises_on_a_missing_path(bank):
    with pytest.raises(ValueError):
        read_repo_file("nope.md", bank_root=bank)


def test_write_repo_file_creates_and_pushes_straight_to_main_no_branch(bank):
    write_repo_file("planning/notes.md", "# hello", "add notes", bank_root=bank)
    assert read_repo_file("planning/notes.md", bank_root=bank) == "# hello"
    assert _git(["log", "-1", "--format=%s", "origin/main"], cwd=bank) == "add notes"


def test_write_repo_file_overwrites_existing_content(bank):
    write_repo_file("planning/notes.md", "v1", "first", bank_root=bank)
    write_repo_file("planning/notes.md", "v2", "second", bank_root=bank)
    assert read_repo_file("planning/notes.md", bank_root=bank) == "v2"


def test_write_repo_file_does_not_touch_the_shared_clones_own_working_tree(bank):
    """
    write_repo_file() must act in its own scratch clone, never the shared
    registered clone (`bank`) — the same "never touch the shared checkout"
    rule commit_progress() already follows for session worktrees (see
    EditingSession's docstring). If it ever wrote into `bank` directly,
    `bank`'s own working tree would show the change here.
    """
    write_repo_file("planning/notes.md", "content", "msg", bank_root=bank)
    assert _git(["status", "--porcelain"], cwd=bank) == ""


def test_delete_repo_file_removes_it_and_pushes_to_main(bank):
    write_repo_file("planning/notes.md", "content", "add", bank_root=bank)
    delete_repo_file("planning/notes.md", "remove notes", bank_root=bank)
    with pytest.raises(ValueError):
        read_repo_file("planning/notes.md", bank_root=bank)


def test_delete_repo_file_raises_on_a_missing_path(bank):
    with pytest.raises(ValueError):
        delete_repo_file("nope.md", "remove", bank_root=bank)


# --- refusing to delete/rename a question in an externally-managed bank ----
#
# A gitsync bank's questions are also tracked by bookkeeping this project
# never touches (gitsync's own manifest, keyed by file path) — deleting or
# renaming (delete-old + write-new) one here would silently leave that
# bookkeeping pointing at a file that no longer exists, with no way for this
# project to fix it up. See BankLayout.managed_externally.

def test_is_externally_tracked_question_identifies_a_real_gitsync_question():
    assert _is_externally_tracked_question("top/Modelling/q.xml", "gitsync") is True


def test_is_externally_tracked_question_excludes_gitsyncs_own_category_marker():
    assert _is_externally_tracked_question("top/Modelling/gitsync_category.xml", "gitsync") is False


def test_is_externally_tracked_question_excludes_non_xml_files():
    assert _is_externally_tracked_question("top/Modelling/dataset.csv", "gitsync") is False


def test_is_externally_tracked_question_excludes_files_outside_the_root_folder():
    assert _is_externally_tracked_question("question-datasets/data.csv", "gitsync") is False


def test_is_externally_tracked_question_is_always_false_for_native():
    """A native bank has no external bookkeeping to desync — nothing here is ever refused."""
    assert _is_externally_tracked_question("questions/algebra/roots.xml", "native") is False


def test_delete_repo_file_refuses_to_delete_an_existing_gitsync_question(bank):
    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    with pytest.raises(ValueError, match="Refusing to delete"):
        delete_repo_file("top/Modelling/q.xml", "remove", bank_root=bank, layout="gitsync")
    # Untouched — still readable afterward.
    assert read_repo_file("top/Modelling/q.xml", bank_root=bank) == QUESTION


def test_delete_repo_file_still_deletes_non_question_files_in_a_gitsync_bank(bank):
    """The refusal is specific to real questions — a dataset or any other file is unaffected."""
    write_repo_file("question-datasets/data.csv", "1,2,3", "add dataset", bank_root=bank)
    delete_repo_file("question-datasets/data.csv", "remove dataset", bank_root=bank, layout="gitsync")
    with pytest.raises(ValueError):
        read_repo_file("question-datasets/data.csv", bank_root=bank)


def test_delete_repo_file_still_deletes_a_native_question(bank):
    """
    No regression for the default layout — a native bank's questions were
    never protected and still aren't. Written via write_repo_file rather
    than write_question(): delete_repo_file/read_repo_file are whole-repo-
    relative (see their own docstrings), so this deliberately avoids a
    path starting with "questions/", which _validate_relative_path's
    redundant-prefix stripping (meant for the questions-root-relative
    functions) would otherwise mangle here — a pre-existing quirk, not
    something this test is about.
    """
    write_repo_file("algebra/roots.xml", QUESTION, "add", bank_root=bank)
    delete_repo_file("algebra/roots.xml", "remove", bank_root=bank)
    with pytest.raises(ValueError):
        read_repo_file("algebra/roots.xml", bank_root=bank)


def test_create_repo_branch_points_at_mains_current_tip(bank):
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    create_repo_branch("scratch-branch", bank_root=bank)
    _git(["fetch", "origin"], cwd=bank)
    main_tip = _git(["rev-parse", "origin/main"], cwd=bank)
    branch_tip = _git(["rev-parse", "origin/scratch-branch"], cwd=bank)
    assert main_tip == branch_tip


def test_delete_repo_branch_removes_it_from_origin(bank):
    create_repo_branch("scratch-branch", bank_root=bank)
    delete_repo_branch("scratch-branch", bank_root=bank)
    _git(["fetch", "origin", "--prune"], cwd=bank)
    assert "origin/scratch-branch" not in _git(["branch", "-r"], cwd=bank)


# === Fixture isolation, added 2026-08-01 ======================================

def test_each_test_gets_its_own_origin_not_a_shared_one(bank, tmp_path):
    """
    The `bank` fixture copies a session-wide template repo instead of
    rebuilding one per test (conftest.py, ~20s saved). The copy inherits the
    TEMPLATE's absolute path in .git/config, so the remote is repointed at
    this test's own origin afterwards.

    Pinning it because getting that wrong fails silently, not loudly: every
    test would push into one shared bare repo and the suite would stay green
    until two tests happened to use the same branch name — then fail
    intermittently, somewhere unrelated, with a git error about a
    non-fast-forward push.
    """
    origin_url = _run(["git", "remote", "get-url", "origin"], cwd=bank).strip()
    assert os.path.realpath(origin_url).startswith(os.path.realpath(str(tmp_path)))
    assert "bank-template" not in origin_url


def test_a_fresh_bank_starts_with_no_questions_from_an_earlier_test(bank):
    """The copied template must arrive pristine — one test's commits must never be another's starting state."""
    assert list_question_files(bank) == []


# --- the network-transient markers (2026-08-10, the crash-2 class) -----------

@pytest.mark.parametrize("stderr", [
    # the exact shape that killed a live sitting on 2026-08-01 (crash 2)
    "error: RPC failed; HTTP 503 curl 22 The requested URL returned error: 503",
    "gh: Service Unavailable (HTTP 503)",
    "gh: Internal Server Error (HTTP 500)",
    "fatal: unable to access 'https://github.com/x/y.git/': Failed to connect to github.com port 443: Timed out",
    "fatal: unable to access 'https://github.com/x/y.git/': Could not resolve host: github.com",
    "fatal: the remote end hung up unexpectedly",
    "error: RPC failed; curl 56 Recv failure: Connection reset by peer",
    "fatal: early EOF",
])
def test_is_transient_git_error_matches_network_blips(stderr):
    """
    One real GitHub 503 on push took down an ENTIRE live sitting on
    2026-08-01 — model calls already retried this class of failure, git/gh
    calls raised on the first try. These are the wordings git and gh
    actually print for a transient network failure.
    """
    assert _is_transient_git_error(stderr) is True


@pytest.mark.parametrize("stderr", [
    # 4xx means the REQUEST is wrong — retrying can't fix it
    "gh: Not Found (HTTP 404)",
    "gh: Validation Failed (HTTP 422)",
    "remote: Permission to x/y.git denied to user.",
    # rate limits wait minutes, not seconds — surfacing beats hiding (see
    # the marker list's own comment)
    "gh: API rate limit exceeded for user",
    "CONFLICT (content): Merge conflict in questions/a.xml",
])
def test_is_transient_git_error_still_refuses_what_a_retry_cannot_fix(stderr):
    assert _is_transient_git_error(stderr) is False


# --- the bank holds import-safe XML only (2026-08-26) --------------------------

# A compact question: one input and one PRT node, both at STACK's stock defaults,
# i.e. exactly what Moodle's importer fills in itself (STACK 4.11.1: a missing
# <falsescore> becomes 1). See agents/moodle_import_defaults.py.
COMPACT_QUESTION = (
    '<quiz><question type="stack"><name><text>compact</text></name>'
    "<input><name>ans1</name><type>algebraic</type><tans>1</tans></input>"
    "<prt><name>prt1</name><node><name>0</name><answertest>AlgEquiv</answertest>"
    "<sans>ans1</sans><tans>1</tans><trueanswernote>prt1-1-T</trueanswernote>"
    "<falseanswernote>prt1-1-F</falseanswernote></node></prt></question></quiz>"
)


def _fake_gh_pr_create(monkeypatch):
    """commit_progress()'s first commit opens a real PR; keep `gh` out of it (same trick as above)."""
    import agents.question_bank as question_bank
    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "create"]:
            return "https://github.com/example/repo/pull/1\n"
        return real_run(args, cwd)

    monkeypatch.setattr(question_bank, "_run", fake_run)


def test_commit_progress_stores_a_compact_question_import_safe(monkeypatch, bank):
    """
    Regression for 2026-08-26: Michele imports straight from the bank folders, and a
    compact question imported into his Moodle (STACK 4.11.1) with every wrong branch
    scoring 1. The bank must therefore only ever hold import-safe XML: whatever the
    pipeline commits comes back with the falsescore (and the rest) written out.
    """
    _fake_gh_pr_create(monkeypatch)
    session, _ = start_editing_session(relative_path=None, bank_root=bank)
    commit_progress(session, "algebra/compact/compact.xml", COMPACT_QUESTION, "author: round 1")
    stored = _git(["show", f"{session.branch_name}:questions/algebra/compact/compact.xml"], cwd=bank)
    assert "<falsescore>0</falsescore>" in stored
    assert "<truescore>1</truescore>" in stored
    assert "<mustverify>1</mustverify>" in stored
    # and nothing else about the question changed
    assert "<sans>ans1</sans>" in stored and "<text>compact</text>" in stored


def test_commit_progress_leaves_an_explicit_question_unchanged(monkeypatch, bank):
    """make_import_safe() is idempotent, so an already-explicit question is stored byte for byte."""
    from agents.moodle_import_defaults import make_import_safe

    _fake_gh_pr_create(monkeypatch)
    explicit = make_import_safe(COMPACT_QUESTION)
    session, _ = start_editing_session(relative_path=None, bank_root=bank)
    commit_progress(session, "algebra/explicit/explicit.xml", explicit, "author: round 1")
    assert _git(["show", f"{session.branch_name}:questions/algebra/explicit/explicit.xml"], cwd=bank) == explicit


def test_write_repo_file_makes_a_stack_question_import_safe_but_leaves_other_files_alone(bank):
    """The admin door into the bank applies the same guard - and only to STACK question XML."""
    write_repo_file("questions/admin/q.xml", COMPACT_QUESTION, "admin: add question", bank_root=bank)
    stored = read_repo_file("questions/admin/q.xml", bank_root=bank)
    assert "<falsescore>0</falsescore>" in stored and "<sans>ans1</sans>" in stored
    write_repo_file("planning/notes.xml", "<notes><prt>not a question</prt></notes>", "admin: notes", bank_root=bank)
    assert read_repo_file("planning/notes.xml", bank_root=bank) == "<notes><prt>not a question</prt></notes>"


# --- view_issue's branches key (2026-09-01) -------------------------------
# The gh calls in view_issue() stay untested by this file's own convention;
# what IS tested is the pure filter behind its "branches" key. Live lesson:
# second Ghana-bank sitting, Concierge offered to reserve a second branch
# for an issue whose branch it had itself reserved the day before, because
# nothing an issue-reader saw stated the tie. The tie is the exact closing
# line push_and_open_pr() writes ("Closes #N." / "Part of #N.").

from agents.question_bank import _prs_referencing_issue


def test_prs_referencing_issue_matches_the_exact_closing_line():
    prs = [
        {"headRefName": "question-edit/a", "title": "New question: x", "url": "u1", "body": "blah\n\nCloses #8."},
        {"headRefName": "question-edit/b", "title": "New question: y", "url": "u2", "body": "blah\n\nPart of #8."},
        {"headRefName": "question-edit/c", "title": "New question: z", "url": "u3", "body": "blah\n\nCloses #18."},
        {"headRefName": "question-edit/d", "title": "New question: w", "url": "u4", "body": None},
    ]
    got = _prs_referencing_issue(prs, 8)
    assert [b["branch"] for b in got] == ["question-edit/a", "question-edit/b"]
    assert got[0]["closes_on_merge"] is True
    assert got[1]["closes_on_merge"] is False


def test_prs_referencing_issue_takes_the_period_seriously_so_1_never_matches_10():
    prs = [{"headRefName": "x", "title": "t", "url": "u", "body": "Closes #10."}]
    assert _prs_referencing_issue(prs, 1) == []


# --- a question's history, and which question a branch is about (2026-09-09) ---
#
# Built for the dev UI's navigation row (ui/app.py): the Version dropdown
# lists a question's commits, and the "go straight to the Planner" jump
# (agents/planned_authoring.py's resolve_navigation) needs to know which
# question an open branch works on — which UnfinishedSession.relative_paths
# can't say, since a branch carries the whole bank.

def test_a_questions_versions_list_newest_first_and_read_back_exactly(bank):
    from agents.question_bank import list_question_versions, read_question_file_at_commit

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    write_question(bank, "algebra/roots/roots.xml", "<quiz>v2</quiz>")
    write_question(bank, "algebra/other/other.xml", "<quiz>unrelated</quiz>")

    versions = list_question_versions("algebra/roots/roots.xml", bank_root=bank)

    assert len(versions) == 2, "only commits touching THIS question's xml count"
    assert [v.ref_label for v in versions] == ["main", "main"]
    assert all(v.date and v.subject for v in versions)
    assert read_question_file_at_commit(versions[0].commit, "algebra/roots/roots.xml", bank_root=bank) == "<quiz>v2</quiz>"
    assert read_question_file_at_commit(versions[1].commit, "algebra/roots/roots.xml", bank_root=bank) == "<quiz>v1</quiz>"


def _move_question_folder(bank_root, old_folder, new_folder):
    """A move as agents/bank_admin.py makes it: the question's whole folder, one commit, pushed."""
    os.makedirs(os.path.dirname(os.path.join(bank_root, "questions", new_folder)), exist_ok=True)
    _git(["mv", f"questions/{old_folder}", f"questions/{new_folder}"], cwd=bank_root)
    _git(["commit", "-m", f"Move {old_folder} to {new_folder}"], cwd=bank_root)
    _git(["push", "origin", "main"], cwd=bank_root)


def test_a_moved_question_keeps_its_versions_read_where_they_were(bank):
    """Issue #32: after a move the list still has every version, numbered as before; the move itself is none."""
    from agents.question_bank import list_question_versions, read_version_xml

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    write_question(bank, "algebra/roots/roots.xml", "<quiz>v2</quiz>")
    _move_question_folder(bank, "algebra/roots", "geometry/roots")
    write_question(bank, "geometry/roots/roots.xml", "<quiz>v3</quiz>")

    versions = list_question_versions("geometry/roots/roots.xml", bank_root=bank)

    assert [v.subject for v in versions] == ["add geometry/roots/roots.xml", "add algebra/roots/roots.xml",
                                             "add algebra/roots/roots.xml"], "the move commit is not a version"
    assert [v.path_at_commit for v in versions] == [None, "algebra/roots/roots.xml", "algebra/roots/roots.xml"]
    assert [read_version_xml(v, "geometry/roots/roots.xml", bank_root=bank) for v in versions] == [
        "<quiz>v3</quiz>", "<quiz>v2</quiz>", "<quiz>v1</quiz>"]


def test_a_new_question_made_from_a_similar_one_has_no_history_of_its_own_before(bank):
    """`git log --follow` follows copies too: a question made from another would show that one's versions."""
    from agents.app_service import question_histories
    from agents.question_bank import list_question_versions

    body = "<quiz><question type='stack'><name><text>Q</text></name>" + "<p>same words</p>" * 40 + "</question></quiz>"
    write_question(bank, "algebra/first/first.xml", body)
    write_question(bank, "algebra/first/first.xml", body.replace("Q", "Q1"))
    write_question(bank, "algebra/second/second.xml", body.replace("Q", "Q2"))

    assert len(list_question_versions("algebra/second/second.xml", bank_root=bank)) == 1
    assert question_histories(bank)["algebra/second/second.xml"][0] == 1


def test_a_moved_questions_count_includes_its_versions_before_the_move(bank):
    from agents.app_service import question_histories

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    write_question(bank, "algebra/roots/roots.xml", "<quiz>v2</quiz>")
    _move_question_folder(bank, "algebra/roots", "geometry/roots")
    write_question(bank, "geometry/roots/roots.xml", "<quiz>v3</quiz>")
    # A new question later made at the old place starts its own count.
    write_question(bank, "algebra/roots/roots.xml", "<quiz>another</quiz>")

    histories = question_histories(bank)
    assert histories["geometry/roots/roots.xml"][0] == 3
    assert histories["algebra/roots/roots.xml"][0] == 1


def test_a_draft_added_to_the_bank_is_one_version_not_one_per_draft_commit(bank):
    """
    Walk of 2026-10-30: a brand-new AI question opened as "Version 3 of 3". Its draft's three
    commits (stub, build round, the Planner's qtest outcomes) were reachable from main through
    the merge, so main's log counted each. Main's own line counts the merge once; a move on
    main after it is still followed.
    """
    from agents.app_service import question_histories
    from agents.question_bank import list_question_versions

    write_question(bank, "algebra/other/other.xml", "<quiz>unrelated</quiz>")
    _git(["checkout", "-b", "question-new/roots"], cwd=bank)
    folder = os.path.join(bank, "questions", "algebra", "roots")
    os.makedirs(folder, exist_ok=True)
    for round_ in ("stub", "round 1", "outcomes"):
        with open(os.path.join(folder, "roots.xml"), "w", encoding="utf-8") as f:
            f.write(f"<quiz>{round_}</quiz>")
        _git(["add", "."], cwd=bank)
        _git(["commit", "-m", f"Draft: {round_}"], cwd=bank)
    _git(["checkout", "main"], cwd=bank)
    _git(["merge", "--no-ff", "-m", "Add roots to the bank", "question-new/roots"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)

    versions = list_question_versions("algebra/roots/roots.xml", bank_root=bank)
    assert [v.subject for v in versions] == ["Add roots to the bank"]
    assert question_histories(bank)["algebra/roots/roots.xml"][0] == 1

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v2</quiz>")
    _move_question_folder(bank, "algebra/roots", "geometry/roots")
    moved = list_question_versions("geometry/roots/roots.xml", bank_root=bank)
    assert [v.subject for v in moved] == ["add algebra/roots/roots.xml", "Add roots to the bank"]
    assert [v.path_at_commit for v in moved] == ["algebra/roots/roots.xml", "algebra/roots/roots.xml"]
    assert question_histories(bank)["geometry/roots/roots.xml"][0] == 2


def test_reading_a_version_where_the_question_did_not_exist_is_a_clear_error(bank):
    from agents.question_bank import list_question_versions, read_question_file_at_commit

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    first = list_question_versions("algebra/roots/roots.xml", bank_root=bank)[0]
    with pytest.raises(ValueError):
        read_question_file_at_commit(first.commit, "algebra/never/never.xml", bank_root=bank)


def test_a_reserved_branch_is_matched_to_its_question_by_its_metadata_change_alone(bank):
    """A just-reserved EDIT branch has changed nothing but the metadata log — that must still identify the question."""
    from agents.question_bank import questions_changed_on_branch

    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    write_question(bank, "algebra/other/other.xml", QUESTION)
    session = started_session(bank, "algebra/roots/roots.xml")
    metadata = append_entry(
        new_metadata_file("algebra/roots/roots.xml"),
        MetadataEntry(sequence=1, agent="concierge", body="Reserved."),
    )
    commit_progress(session, "algebra/roots/roots.xml", QUESTION, "Reserve", metadata_content=metadata)

    assert questions_changed_on_branch(session.branch_name, bank_root=bank) == ["algebra/roots/roots.xml"]


def test_a_branches_own_xml_commits_come_first_in_the_version_list(bank):
    from agents.question_bank import list_question_versions

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>draft</quiz>", "Author: round 1")

    versions = list_question_versions("algebra/roots/roots.xml", bank_root=bank, branch_name=session.branch_name)

    assert [v.ref_label for v in versions] == [session.branch_name, "main"]
    assert versions[0].subject == "Author: round 1"


def test_catch_up_main_brings_a_merge_into_the_clones_files_and_leaves_a_local_change_alone(bank, tmp_path):
    """
    Regression (Michele's batch, 2026-12-03): the questions merged on GitHub never reached the clone's own
    files, which the Planner's search reads, so they were never found. A clone with a change of its own to a
    tracked file is left as it is.
    """
    import os
    import subprocess
    from agents.question_bank import catch_up_main

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    origin = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=bank, capture_output=True, text=True, check=True,
    ).stdout.strip()
    elsewhere = str(tmp_path / "colleague")
    subprocess.run(["git", "clone", "-q", origin, elsewhere], check=True)
    for args in (["config", "user.email", "c@example.com"], ["config", "user.name", "Colleague"]):
        subprocess.run(["git", *args], cwd=elsewhere, check=True)
    write_question(elsewhere, "algebra/new/new.xml", "<quiz>new</quiz>")
    new_file = os.path.join(bank, "questions", "algebra", "new", "new.xml")

    roots = os.path.join(bank, "questions", "algebra", "roots", "roots.xml")
    with open(roots, "a", encoding="utf-8") as f:
        f.write("<!-- a change of the person's own -->")
    assert catch_up_main(bank) is False and not os.path.exists(new_file), "a local change: left as it is"

    subprocess.run(["git", "checkout", "--", "."], cwd=bank, check=True)
    assert catch_up_main(bank) is True and os.path.exists(new_file)


def test_fetch_false_reads_the_local_copy_and_fetch_bank_brings_in_a_push_from_elsewhere(bank, tmp_path):
    """
    2026-09-29: the dev UI's navigation row downloads a bank once
    (fetch_bank) and then reads with fetch=False, because every fetch cost
    ~1.7s per question pick on a real bank. This pins both halves of that
    contract: fetch=False really does not download (a colleague's push stays
    invisible), and one fetch_bank() makes it visible to every helper.
    """
    import subprocess
    from agents.question_bank import fetch_bank, list_question_files, list_question_versions

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    origin = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=bank, capture_output=True, text=True, check=True,
    ).stdout.strip()
    elsewhere = str(tmp_path / "colleague")
    subprocess.run(["git", "clone", "-q", origin, elsewhere], check=True)
    for args in (["config", "user.email", "c@example.com"], ["config", "user.name", "Colleague"]):
        subprocess.run(["git", *args], cwd=elsewhere, check=True)
    write_question(elsewhere, "algebra/roots/roots.xml", "<quiz>v2</quiz>")
    write_question(elsewhere, "algebra/new/new.xml", "<quiz>new</quiz>")

    assert len(list_question_versions("algebra/roots/roots.xml", bank_root=bank, fetch=False)) == 1
    assert "algebra/new/new.xml" not in list_question_files(bank_root=bank, fetch=False)

    assert fetch_bank(bank_root=bank) is True, "a colleague's push is a change (issue #42)"

    assert len(list_question_versions("algebra/roots/roots.xml", bank_root=bank, fetch=False)) == 2
    assert "algebra/new/new.xml" in list_question_files(bank_root=bank, fetch=False)
    assert fetch_bank(bank_root=bank) is False, "nothing new: the browser keeps what it listed"


def test_questions_changed_on_branch_works_locally_after_one_fetch(bank):
    from agents.question_bank import fetch_bank, questions_changed_on_branch

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>draft</quiz>", "Author: round 1")

    fetch_bank(bank_root=bank)
    assert questions_changed_on_branch(session.branch_name, bank_root=bank, fetch=False) == ["algebra/roots/roots.xml"]


# --- the same three helpers on a gitsync bank (2026-09-15) ---------------------
#
# Regression: all three were written on 2026-09-09 with "questions/"
# hardcoded, before the gitsync-bank support (PR #2) merged with its
# `layout` argument. On a gitsync bank they silently looked under the wrong
# folder — an empty Version dropdown, and a branch that never matched its
# question. Each now takes `layout` like every other read in this module.

def test_a_gitsync_questions_versions_are_found_under_top(bank):
    from agents.question_bank import list_question_versions, read_question_file_at_commit

    write_gitsync_question(bank, "Modelling/q.xml", "<quiz>v1</quiz>")
    write_gitsync_question(bank, "Modelling/q.xml", "<quiz>v2</quiz>")

    assert list_question_versions("Modelling/q.xml", bank_root=bank) == [], "under questions/ there is nothing"
    versions = list_question_versions("Modelling/q.xml", bank_root=bank, layout="gitsync")
    assert len(versions) == 2
    assert read_question_file_at_commit(versions[0].commit, "Modelling/q.xml", bank_root=bank, layout="gitsync") == "<quiz>v2</quiz>"
    with pytest.raises(ValueError):
        read_question_file_at_commit(versions[0].commit, "Modelling/q.xml", bank_root=bank)


def test_a_gitsync_branch_is_matched_to_its_question_under_top(bank):
    from agents.question_bank import questions_changed_on_branch

    write_gitsync_question(bank, "Modelling/q.xml", QUESTION)
    write_gitsync_question(bank, "Modelling/other.xml", QUESTION)
    session = started_session(bank, "Modelling/q.xml", layout="gitsync")
    commit_progress(session, "Modelling/q.xml", "<quiz>draft</quiz>", "author: round 1")

    assert questions_changed_on_branch(session.branch_name, bank_root=bank) == []
    assert questions_changed_on_branch(session.branch_name, bank_root=bank, layout="gitsync") == ["Modelling/q.xml"]


def test_worktree_of_branch_is_the_folder_git_has_the_branch_in(bank):
    """What a hand-edit save checks a record's worktree_path against (2026-10-07): git's own answer, never the page's."""
    from agents.question_bank import worktree_of_branch

    write_question(bank, "Tests/wt.xml", QUESTION)
    session, _ = start_editing_session("Tests/wt.xml", bank_root=bank)
    assert os.path.normcase(worktree_of_branch(bank, session.branch_name)) == os.path.normcase(
        os.path.normpath(session.worktree_path))
    assert worktree_of_branch(bank, "question-edit/no-such-branch") is None


def test_branch_exists_on_origin_asks_the_remote_not_the_local_copy(bank):
    """The Concierge's resume_branch check (2026-10-13): a local-only branch doesn't count."""
    import subprocess

    from agents.question_bank import branch_exists_on_origin

    assert branch_exists_on_origin("main", bank_root=bank)
    subprocess.run(["git", "branch", "question-edit/local-only"], cwd=bank, check=True, capture_output=True)
    assert not branch_exists_on_origin("question-edit/local-only", bank_root=bank)
    subprocess.run(["git", "push", "origin", "question-edit/local-only"], cwd=bank, check=True, capture_output=True)
    assert branch_exists_on_origin("question-edit/local-only", bank_root=bank)
    assert not branch_exists_on_origin("q/129/made-up", bank_root=bank)


def test_a_failed_reservation_leaves_no_branch_behind(bank, monkeypatch):
    """Regression (round of 2026-10-12): each failed reservation left its stub branch,
    locally and once on GitHub, and the retry made another."""
    import subprocess

    from agents import question_bank
    from agents.question_bank import branch_exists_on_origin, create_new_question_stub

    made = []

    def pushed_then_failed(session, *args, **kwargs):
        made.append(session.branch_name)
        subprocess.run(["git", "push", "origin", f"HEAD:refs/heads/{session.branch_name}"],
                       cwd=session.worktree_path, check=True, capture_output=True)
        raise RuntimeError("gh pr create: HTTP 502")

    monkeypatch.setattr(question_bank, "commit_progress", pushed_then_failed)
    with pytest.raises(RuntimeError, match="HTTP 502"):
        create_new_question_stub("algebra/new/new.xml", issue_ref="#1", bank_root=bank)

    assert made and not branch_exists_on_origin(made[0], bank_root=bank)
    local = subprocess.run(["git", "branch", "--list", made[0]], cwd=bank, capture_output=True, text=True).stdout
    assert local.strip() == ""


# --- issue #43: two people's assistants on one draft (the blind team's second day, 2026-11-01) ----------


def _colleague_pushes_to(bank, tmp_path, branch, relative_file, content):
    """A colleague's own clone of the bank pushes one change to the draft's branch, as their server would."""
    import subprocess
    origin = _git(["remote", "get-url", "origin"], cwd=bank)
    elsewhere = str(tmp_path / "colleague")
    if not os.path.isdir(elsewhere):
        subprocess.run(["git", "clone", "-q", origin, elsewhere], check=True)
        for args in (["config", "user.email", "c@example.com"], ["config", "user.name", "Colleague"]):
            _git(args, cwd=elsewhere)
    _git(["fetch", "-q", "origin"], cwd=elsewhere)
    _git(["checkout", "-q", "-B", branch, f"origin/{branch}"], cwd=elsewhere)
    full = os.path.join(elsewhere, relative_file)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    _git(["add", "."], cwd=elsewhere)
    _git(["commit", "-q", "-m", "the colleague's change"], cwd=elsewhere)
    _git(["push", "-q", "origin", branch], cwd=elsewhere)


def test_a_push_after_a_colleagues_push_to_other_files_takes_both(bank, tmp_path):
    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>round 1</quiz>", "Author: round 1")
    _colleague_pushes_to(bank, tmp_path, session.branch_name, "questions/algebra/roots/notes.txt", "the colleague's note")

    commit_progress(session, "algebra/roots/roots.xml", "<quiz>round 2</quiz>", "Author: round 2")

    on_origin = f"origin/{session.branch_name}"
    _git(["fetch", "-q", "origin"], cwd=bank)
    assert _git(["show", f"{on_origin}:questions/algebra/roots/roots.xml"], cwd=bank) == "<quiz>round 2</quiz>"
    assert _git(["show", f"{on_origin}:questions/algebra/roots/notes.txt"], cwd=bank) == "the colleague's note"


def test_a_clash_on_the_same_question_keeps_theirs_says_so_and_carrying_on_works(bank, tmp_path):
    from agents.question_bank import DraftChangedElsewhere

    write_question(bank, "algebra/roots/roots.xml", "<quiz>v1</quiz>")
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>round 1</quiz>", "Author: round 1")
    _colleague_pushes_to(bank, tmp_path, session.branch_name, "questions/algebra/roots/roots.xml", "<quiz>theirs</quiz>")

    with pytest.raises(DraftChangedElsewhere) as refused:
        commit_progress(session, "algebra/roots/roots.xml", "<quiz>mine</quiz>", "Author: round 2")
    assert "Colleague saved a newer version of this draft" in str(refused.value)
    assert "[rejected]" not in str(refused.value), "plain words, not git's"

    _git(["fetch", "-q", "origin"], cwd=bank)
    assert _git(["show", f"origin/{session.branch_name}:questions/algebra/roots/roots.xml"], cwd=bank) == "<quiz>theirs</quiz>"
    kept = _git(["for-each-ref", "--format=%(refname)", f"refs/kept/{session.branch_name}"], cwd=bank)
    assert kept and _git(["show", f"{kept.splitlines()[0]}:questions/algebra/roots/roots.xml"], cwd=bank) == "<quiz>mine</quiz>"

    # Carry on with the AI: the resume starts from their version, where it failed on every try before.
    resumed, paths = resume_editing_session(session.branch_name, bank_root=bank)
    assert paths == ["algebra/roots/roots.xml"]
    resumed.pr_url = session.pr_url  # off the network, as started_session does
    commit_progress(resumed, "algebra/roots/roots.xml", "<quiz>theirs, then mine</quiz>", "Author: round 3")
    _git(["fetch", "-q", "origin"], cwd=bank)
    assert _git(["show", f"origin/{session.branch_name}:questions/algebra/roots/roots.xml"], cwd=bank) == "<quiz>theirs, then mine</quiz>"


def test_a_scratch_clone_allows_long_paths(monkeypatch, tmp_path):
    from agents import question_bank
    """A bank exported from Moodle keeps long category names: its admin clone must take them (2026-11-25)."""
    calls = []
    monkeypatch.setattr(question_bank, "_run", lambda args, cwd: calls.append(args) or "https://x/bank.git")
    monkeypatch.setattr(question_bank.tempfile, "mkdtemp", lambda prefix: str(tmp_path / "scratch"))
    question_bank._scratch_clone(str(tmp_path))
    clone = next(args for args in calls if "clone" in args)
    assert clone[:3] == ["git", "-c", "core.longpaths=true"]
    assert ["git", "config", "core.longpaths", "true"] in calls


# --- One push before a merge (Michele's Add to bank of 2026-11-29: 41 s, ~2-3 s a push) -----------

def _on_origin(bank, branch):
    """The branch's commit on origin, "" when origin hasn't got it."""
    listed = _git(["ls-remote", "origin", f"refs/heads/{branch}"], cwd=bank).split()
    return listed[0] if listed else ""


def test_a_commit_left_local_is_pushed_by_push_if_ahead_and_only_then(bank):
    from agents.question_bank import push_if_ahead
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", QUESTION.replace("<text>T</text>", "<text>T2</text>"), "local only", push=False)
    local = _git(["rev-parse", session.branch_name], cwd=bank).strip()
    assert _on_origin(bank, session.branch_name) != local, "push=False leaves it on this computer"

    assert push_if_ahead(session) is True
    assert _on_origin(bank, session.branch_name) == local
    assert push_if_ahead(session) is False, "nothing left to push: no round trip"


def test_a_branch_with_no_pr_yet_is_pushed_even_with_push_false(bank, standin_github):
    # Its first push opens the PR, and a new question's name is reserved until then.
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    assert session.pr_url is None
    commit_progress(session, "algebra/roots/roots.xml", QUESTION.replace("<text>T</text>", "<text>T3</text>"),
                    "first commit", push=False)
    assert session.pr_url is not None
    assert _on_origin(bank, session.branch_name) == _git(["rev-parse", session.branch_name], cwd=bank).strip()


# --- The merge made here, in one push (2026-11-30) ------------------------------------------------

def _draft_with_pr(bank, standin_github, text="T2"):
    """A draft with its PR on the stand-in GitHub, its last commit left local (push=False)."""
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    commit_progress(session, "algebra/roots/roots.xml", QUESTION.replace("<text>T</text>", "<text>T1</text>"), "first")
    commit_progress(session, "algebra/roots/roots.xml", QUESTION.replace("<text>T</text>", f"<text>{text}</text>"),
                    "the last one, local", push=False)
    return session


def _colleague_commits_on_main(bank, tmp_path, path, content):
    """A commit to origin's main from another clone: this copy doesn't know of it yet."""
    other = str(tmp_path / "colleague")
    _git(["clone", "--quiet", _git(["remote", "get-url", "origin"], cwd=bank).strip(), other], cwd=str(tmp_path))
    full = os.path.join(other, "questions", *path.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    _git(["add", "."], cwd=other)
    _git(["-c", "user.email=c@example.com", "-c", "user.name=Colleague", "commit", "-qm", "colleague"], cwd=other)
    _git(["push", "--quiet", "origin", "main"], cwd=other)


def test_merge_pr_merges_here_and_one_push_moves_main_and_deletes_the_branch(bank, standin_github):
    from agents.question_bank import merge_pr
    session = _draft_with_pr(bank, standin_github)
    assert merge_pr(session, relative_path="algebra/roots/roots.xml") == []
    assert "<text>T2</text>" in _git(["show", "origin/main:questions/algebra/roots/roots.xml"], cwd=bank), \
        "the local commit went up with the merge"
    assert _on_origin(bank, session.branch_name) == "", "the branch deleted in the same push"
    assert _git(["log", "-1", "--format=%s", "origin/main"], cwd=bank).startswith("Merge pull request #")
    (pr,) = standin_github.prs.values()
    assert pr["state"] == "OPEN"  # GitHub notices on its own; the stand-in at its next answer
    standin_github.answer(["pr", "list", "--state", "open", "--json", "headRefName"], bank, _run)
    assert pr["state"] == "MERGED"


def test_merge_pr_when_main_moved_meanwhile_merges_again_on_the_new_main(bank, standin_github, tmp_path):
    from agents.question_bank import merge_pr
    session = _draft_with_pr(bank, standin_github)
    _colleague_commits_on_main(bank, tmp_path, "algebra/other/other.xml", QUESTION)
    merge_pr(session, relative_path="algebra/roots/roots.xml")
    on_main = _git(["log", "--format=%s", "origin/main"], cwd=bank)
    assert "colleague" in on_main and on_main.startswith("Merge pull request #"), "the colleague's commit is kept"


def test_merge_pr_on_a_conflict_sends_nothing(bank, standin_github, tmp_path):
    from agents.question_bank import MergeConflict, merge_pr
    session = _draft_with_pr(bank, standin_github)
    _colleague_commits_on_main(bank, tmp_path, "algebra/roots/roots.xml", QUESTION.replace("<text>T</text>", "<text>C</text>"))
    _git(["fetch", "--quiet", "origin"], cwd=bank)
    main_before = _git(["rev-parse", "origin/main"], cwd=bank).strip()
    with pytest.raises(MergeConflict):
        merge_pr(session, relative_path="algebra/roots/roots.xml")
    _git(["fetch", "--quiet", "origin"], cwd=bank)
    assert _git(["rev-parse", "origin/main"], cwd=bank).strip() == main_before
    assert _on_origin(bank, session.branch_name), "the draft's branch is still on origin"


def test_merge_pr_on_a_protected_main_asks_github_to_merge(bank, standin_github, monkeypatch):
    from agents import question_bank
    from agents.question_bank import merge_pr
    session = _draft_with_pr(bank, standin_github)
    run = question_bank._run

    def protected(args, cwd):
        if args[:3] == ["git", "push", "--atomic"]:
            raise RuntimeError("Command failed: git push\nremote: error: GH006: Protected branch update failed")
        return run(args, cwd)
    monkeypatch.setattr(question_bank, "_run", protected)
    merge_pr(session, relative_path="algebra/roots/roots.xml")
    (pr,) = standin_github.prs.values()
    assert pr["state"] == "MERGED", "GitHub's own merge"
    assert "<text>T2</text>" in _git(["show", "origin/main:questions/algebra/roots/roots.xml"], cwd=bank), \
        "the local commit was pushed first"


def test_a_draft_goes_in_with_one_fetch_and_one_push_and_no_copy_of_the_bank(bank, standin_github, monkeypatch):
    """Add to bank on a draft copied the bank twice and asked GitHub seven times in a row (Michele, 2026-12-30)."""
    from agents import question_bank
    from agents.question_bank import merge_branch_to_main, read_all_review_marks
    session = _draft_with_pr(bank, standin_github)
    question_bank.push_if_ahead(session)
    calls = []
    run = question_bank._run
    monkeypatch.setattr(question_bank, "_run", lambda args, cwd: calls.append(args) or run(args, cwd))
    monkeypatch.setattr(question_bank, "_scratch_clone", lambda root: pytest.fail("the whole bank was copied"))
    draft = QUESTION.replace("<text>T</text>", "<text>T2</text>")
    merge_branch_to_main(session.branch_name, bank_root=bank, reviewed={"algebra/roots/roots.xml": draft}, closes=[7])

    asked = [args for args in calls if args[0] == "gh" or args[1] in ("fetch", "push")]
    assert [args[1] for args in asked] == ["fetch", "push"], asked
    assert "<text>T2</text>" in _git(["show", "origin/main:questions/algebra/roots/roots.xml"], cwd=bank)
    assert "algebra/roots/roots.xml" in read_all_review_marks(bank_root=bank), "its review mark went in with it"
    assert "Closes #7." in _git(["log", "-1", "--format=%B", "origin/main"], cwd=bank)
    assert _on_origin(bank, session.branch_name) == ""
    with open(os.path.join(bank, "questions", "algebra", "roots", "roots.xml"), encoding="utf-8") as f:
        assert "<text>T2</text>" in f.read(), "the clone's own files too"


def test_a_draft_merged_with_no_issues_given_closes_those_its_pull_request_names(bank, standin_github):
    from agents.question_bank import merge_branch_to_main, push_if_ahead
    session = _draft_with_pr(bank, standin_github)
    push_if_ahead(session)
    (pr,) = standin_github.prs.values()
    pr["body"] = "A draft.\n\nCloses #12."
    merge_branch_to_main(session.branch_name, bank_root=bank)
    assert "Closes #12." in _git(["log", "-1", "--format=%B", "origin/main"], cwd=bank)


def test_a_draft_saved_by_a_colleague_while_it_is_added_is_not_lost(bank, standin_github, monkeypatch, tmp_path):
    from agents import question_bank
    from agents.question_bank import MergeConflict, merge_branch_to_main, push_if_ahead
    session = _draft_with_pr(bank, standin_github)
    push_if_ahead(session)
    other = str(tmp_path / "colleague")
    _git(["clone", "--quiet", _git(["remote", "get-url", "origin"], cwd=bank).strip(), other], cwd=str(tmp_path))
    _git(["checkout", "--quiet", session.branch_name], cwd=other)
    run = question_bank._run

    def colleague_first(args, cwd):
        if args[:3] == ["git", "push", "--atomic"]:
            _git(["-c", "user.email=c@example.com", "-c", "user.name=C", "commit", "--allow-empty", "-qm", "theirs"], cwd=other)
            _git(["push", "--quiet", "origin", session.branch_name], cwd=other)
        return run(args, cwd)
    monkeypatch.setattr(question_bank, "_run", colleague_first)
    with pytest.raises(MergeConflict, match="another computer"):
        merge_branch_to_main(session.branch_name, bank_root=bank, closes=[])
    assert _on_origin(bank, session.branch_name) == _git(["rev-parse", "HEAD"], cwd=other).strip()


def test_every_bank_git_call_may_use_long_paths(monkeypatch):
    """2026-12-04: a move into a deep category failed on Windows with "Filename too long" (over 260 characters)."""
    import agents.question_bank as question_bank
    calls = []

    def fake_subprocess_run(args, cwd, stdin, capture_output, text, encoding):
        calls.append(args)
        return _fake_completed_process(0, stdout="ok\n")

    monkeypatch.setattr(question_bank.subprocess, "run", fake_subprocess_run)
    _run(["git", "mv", "a.xml", "b.xml"], cwd="/fake/repo")
    assert calls[0][:5] == ["git", "-c", "core.quotepath=off", "-c", "core.longpaths=true"]
    assert calls[0][5:] == ["mv", "a.xml", "b.xml"]


@pytest.mark.parametrize("args, returncode, stderr, tried", [
    (["git", "cat-file", "blob", "abc"], 1, "", 2),                      # a read cut short, without a word
    (["git", "commit", "-m", "x"], 0xC0000142, "", 2),                   # never started: it did nothing
    (["git", "commit", "-m", "x"], 1, "", 1),                            # a write may have done part of its work
    (["git", "cat-file", "blob", "abc"], 128, "fatal: Not a valid object name abc", 1),
])
def test_a_git_command_cut_short_by_a_busy_computer_is_tried_again(monkeypatch, args, returncode, stderr, tried):
    """Two finished questions stopped on an error: git had failed to read a file, saying nothing (2026-12-28)."""
    from types import SimpleNamespace

    from agents import question_bank
    calls = []

    def run(command, **_):
        calls.append(command)
        return SimpleNamespace(returncode=returncode if len(calls) == 1 else 0, stdout="<quiz/>", stderr=stderr)
    monkeypatch.setattr(question_bank.subprocess, "run", run)
    monkeypatch.setattr(question_bank.time, "sleep", lambda _s: None)
    if tried == 2:
        assert question_bank._run(args, cwd=".") == "<quiz/>"
    else:
        with pytest.raises(RuntimeError, match="Not a valid" if stderr else "exit code 1"):
            question_bank._run(args, cwd=".")
    assert len(calls) == tried


def test_the_history_says_reviewed_only_of_a_review():
    from agents.question_bank import _mark_said
    assert _mark_said(["a/q.xml"], ["person"]) == "Added to the bank: a/q.xml (person)"
    assert _mark_said(["a/q.xml", "b/r.xml"], ["planner", "person"]) == "Reviewed: a/q.xml, b/r.xml (planner and person)"


def test_saving_what_the_draft_already_has_is_no_error(bank):
    """T08, 2026-12-30: "Go back to version 2", which it already was, answered "Command failed: git ... commit"."""
    write_question(bank, "algebra/roots/roots.xml", QUESTION)
    session = started_session(bank, "algebra/roots/roots.xml")
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>new</quiz>", "first")
    before = _git(["log", "--format=%s", session.branch_name], cwd=bank)
    commit_progress(session, "algebra/roots/roots.xml", "<quiz>new</quiz>", "again")
    assert "first" in before and _git(["log", "--format=%s", session.branch_name], cwd=bank) == before
