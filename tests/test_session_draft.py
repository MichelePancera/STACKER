"""
agents/session_draft.py — the git side of a build round (2026-07-31).

This module is small on purpose, but it sits on the seam the whole rewire
turned on: the build phase no longer reads or writes git at all, so if these
two functions get it wrong there is nothing downstream to notice. Both run
against a real temp repo (see conftest's `bank` fixture for why real git
rather than a mocked subprocess).
"""

from agents.question_bank import commit_progress, read_session_files, start_editing_session
from agents.moodle_import_defaults import make_import_safe
from agents.question_metadata import MetadataEntry, append_entry, new_metadata_file, next_sequence
from agents.retrieved_authoring import BuildResult
from agents.session_draft import commit_build_result, read_current_draft

QUESTION_XML = """<?xml version="1.0" encoding="UTF-8"?>
<quiz>
  <question type="stack">
    <name><text>Sample</text></name>
    <questiontext format="html"><text>&lt;p&gt;What is 1+1?&lt;/p&gt; [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</text></questiontext>
    <questionvariables><text>ta1: 2;</text></questionvariables>
    <input>
      <name>ans1</name>
      <type>algebraic</type>
      <tans>ta1</tans>
    </input>
    <prt>
      <name>prt_ans1</name>
      <node>
        <name>0</name>
        <answertest>AlgEquiv</answertest>
        <sans>ans1</sans>
        <tans>ta1</tans>
        <trueanswernote>prt_ans1-1-T</trueanswernote>
        <falseanswernote>prt_ans1-1-F</falseanswernote>
      </node>
    </prt>
  </question>
</quiz>
"""

RELATIVE_PATH = "algebra/sample/sample.xml"


def _started(bank):
    """
    A session with a PR already recorded against it — same reason as
    test_question_bank.py's own started_session(): commit_progress() opens a
    PR via `gh` on a session's FIRST commit and plain-pushes after, so
    pre-setting pr_url puts these tests on the "PR already exists" path and
    keeps them off the network.
    """
    session, _ = start_editing_session(relative_path=None, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    return session


def test_a_brand_new_question_reads_back_as_empty_fields(bank):
    """
    Nothing committed yet means empty fields, which is exactly what the build
    phase treats as "write this from scratch" — no separate flag and no
    special case, which is the only reason build_question() needs no notion
    of new-vs-edit at all.
    """
    session = _started(bank)
    commit_progress(
        session, RELATIVE_PATH, "", "Start new question (empty stub)",
        metadata_content=new_metadata_file(RELATIVE_PATH),
    )

    xml, metadata, fields, reference_cache = read_current_draft(session, RELATIVE_PATH)
    assert xml.strip() == ""
    assert fields == ""
    assert reference_cache is not None


def test_an_existing_question_renders_back_into_fields_the_author_can_diff(bank):
    """
    The XML is the single source of truth and the fields are derived from it
    (2026-07-26). If this rendering broke, an edit round would hand the
    Author an empty starting point and it would silently rewrite the whole
    question instead of diffing it.
    """
    session = _started(bank)
    commit_progress(
        session, RELATIVE_PATH, QUESTION_XML, "Add a question",
        metadata_content=new_metadata_file(RELATIVE_PATH),
    )

    _xml, _metadata, fields, _cache = read_current_draft(session, RELATIVE_PATH)
    assert "QUESTIONTEXT:" in fields
    assert "INPUT ans1:" in fields
    assert "PRT prt_ans1:" in fields


def test_the_answertest_comes_back_from_the_metadata_log(bank):
    """
    ANSWERTEST is the one fields-only signal the XML has nowhere to put, so
    it rides in the metadata log and is injected back here (see
    agents/question_fields_bridge.py). Losing it would make every edit round
    look like the Author had dropped the field.
    """
    session = _started(bank)
    metadata = append_entry(new_metadata_file(RELATIVE_PATH), MetadataEntry(
        sequence=next_sequence(new_metadata_file(RELATIVE_PATH)), agent="author",
        body="build round 1", answertests={"ans1": "AlgEquiv"},
    ))
    commit_progress(session, RELATIVE_PATH, QUESTION_XML, "Add a question", metadata_content=metadata)

    _xml, _metadata, fields, _cache = read_current_draft(session, RELATIVE_PATH)
    assert "ANSWERTEST: AlgEquiv" in fields


def test_a_successful_build_is_committed_with_a_readable_trace(bank):
    """
    ONE commit per phase, not one per attempt (see this module's own
    docstring): the entry has to carry what the old per-attempt commits
    carried between them — whether it passed, how many attempts it took, and
    which sheets the Author was reading — or the PR history stops being
    readable at exactly the point someone needs it.
    """
    session = _started(bank)
    commit_progress(
        session, RELATIVE_PATH, "", "Start new question (empty stub)",
        metadata_content=new_metadata_file(RELATIVE_PATH),
    )
    _xml, metadata, _fields, _cache = read_current_draft(session, RELATIVE_PATH)

    result = BuildResult(
        succeeded=True, final_xml=QUESTION_XML, final_fields="FIELDS", stopped_reason="passed",
        rounds_used=2, selected_references=["CAS/Matrix.md"], deviations="Excluded a=0.",
    )
    updated = commit_build_result(session, RELATIVE_PATH, metadata, result, "build round 1")

    committed_xml, committed_metadata, _ = read_session_files(session, RELATIVE_PATH)
  # the bank stores the IMPORT-SAFE form of what was produced (2026-08-26): compare with that, not verbatim
    assert committed_xml.strip() == make_import_safe(QUESTION_XML).strip()
    assert committed_metadata.strip() == updated.strip()
    assert "PASSED after 2 attempt(s)" in updated
    assert "CAS/Matrix.md" in updated
    assert "Excluded a=0." in updated


def test_a_failed_build_still_commits_what_it_managed_to_produce(bank):
    """
    Deliberate: the user is about to discuss this with Planner, and a broken
    draft plus the reason it's broken is a far better starting point than an
    empty branch and a summary.
    """
    session = _started(bank)
    commit_progress(
        session, RELATIVE_PATH, "", "Start new question (empty stub)",
        metadata_content=new_metadata_file(RELATIVE_PATH),
    )
    _xml, metadata, _fields, _cache = read_current_draft(session, RELATIVE_PATH)

    result = BuildResult(
        succeeded=False, final_xml=QUESTION_XML, final_fields="FIELDS",
        stopped_reason="author_failed", rounds_used=3,
    )
    updated = commit_build_result(session, RELATIVE_PATH, metadata, result, "build round 1")

    committed_xml, _metadata, _ = read_session_files(session, RELATIVE_PATH)
  # the bank stores the IMPORT-SAFE form of what was produced (2026-08-26): compare with that, not verbatim
    assert committed_xml.strip() == make_import_safe(QUESTION_XML).strip()
    assert "did NOT pass (author_failed)" in updated


def test_a_build_that_produced_nothing_leaves_the_branchs_own_content_alone(bank):
    """
    final_xml is None when a round never got as far as a draft (an
    unparseable first response). Writing that to the file would destroy
    whatever the branch already had; the commit must record the metadata
    entry and leave the question itself exactly as it was.
    """
    session = _started(bank)
    commit_progress(
        session, RELATIVE_PATH, QUESTION_XML, "Add a question",
        metadata_content=new_metadata_file(RELATIVE_PATH),
    )
    _xml, metadata, _fields, _cache = read_current_draft(session, RELATIVE_PATH)

    result = BuildResult(succeeded=False, final_xml=None, stopped_reason="author_failed", rounds_used=1)
    updated = commit_build_result(session, RELATIVE_PATH, metadata, result, "build round 1")

    committed_xml, _metadata, _ = read_session_files(session, RELATIVE_PATH)
    assert committed_xml.strip() == make_import_safe(QUESTION_XML).strip(), "an empty-handed round must not wipe the existing draft"
    assert "did NOT pass" in updated
