"""
agents/human_edit.py — a person editing a question by hand from the UI
(2026-08-26): sections in, XML grafted out, a distinctly-marked commit.

The UI itself (ui/app.py's editor panel) is Streamlit and isn't tested
here; everything it calls is, so a regression in what a save actually
commits — the thing that would silently corrupt a question — fails here
rather than in a live sitting. The commit tests run against a real
throwaway repo (conftest's `bank`), same reasoning as test_session_draft.py.
"""

import json
import subprocess

from agents.author_fields import parse_author_fields
from agents.human_edit import (
    HUMAN_EDIT_COMMIT_PREFIX,
    EditableSection,
    branch_identity,
    commit_human_edit,
    describe_branch_change,
    changed_sections,
    describe_fields_change,
    friendly_section_name,
    hand_edit_message,
    editing_session_from_record,
    fields_text_from_sections,
    fields_text_from_xml,
    sections_from_xml,
    xml_from_fields_text,
)
from agents.question_bank import EditingSession, read_session_files, start_editing_session
from agents.moodle_import_defaults import make_import_safe
from tests.conftest import write_gitsync_question, write_question
from tests.test_session_draft import QUESTION_XML, RELATIVE_PATH

EDITED_XML = QUESTION_XML.replace("What is 1+1?", "What is 2+2?")


def _sections_with(sections: list, label: str, body: str) -> list:
    return [EditableSection(s.label, body if s.label == label else s.body) for s in sections]


def _between(text: str, start_tag: str, end_tag: str) -> str:
    start = text.index(start_tag)
    return text[start:text.index(end_tag, start) + len(end_tag)]


# --- XML <-> sections ------------------------------------------------------


def test_the_sections_are_the_fields_view_the_author_reads_one_box_per_top_level_section():
    """One text box per top-level section of the fields view — nested PRT lines (NODE 0:, TANS:) stay inside their PRT box."""
    sections = sections_from_xml(QUESTION_XML)
    assert [s.label for s in sections] == [
        "QUESTIONTEXT", "QUESTIONVARIABLES", "GENERALFEEDBACK", "QUESTIONNOTE", "INPUT ans1", "PRT prt_ans1",
    ]
    prt_box = next(s for s in sections if s.label == "PRT prt_ans1")
    assert "NODE 0:" in prt_box.body and "TANS: ta1" in prt_box.body


def test_untouched_sections_reassemble_into_the_same_fields_the_author_would_parse():
    sections = sections_from_xml(QUESTION_XML)
    reassembled = parse_author_fields(fields_text_from_sections(sections))
    assert reassembled == parse_author_fields(fields_text_from_xml(QUESTION_XML))


def test_a_new_question_test_with_no_answer_yet_still_builds():
    """
    The walk round (2026-10-30): the editor's "Add a question test" sends the test with
    "INPUT ans1: " empty, and the build refused it ("'INPUT ans1' appears more than once").
    """
    sections = sections_from_xml(QUESTION_XML) + [
        EditableSection("QTEST 1", "DESCRIPTION: \nINPUT ans1: \nEXPECT prt_ans1: NODE0-T")]
    xml = xml_from_fields_text(QUESTION_XML, fields_text_from_sections(sections), RELATIVE_PATH)
    assert "<qtest>" in xml and xml.count("<name>ans1</name>") >= 1
    assert [s.label for s in sections_from_xml(xml)][-1] == "QTEST 1", "the test reads back as one box"


def test_an_edited_section_is_grafted_into_the_xml_and_everything_else_keeps_its_bytes():
    """
    The load-bearing property: a hand edit goes through the same write path an
    Author edit does (agents/question_fields_bridge.py), so the input and PRT
    the person never touched come back byte-for-byte.
    """
    sections = sections_from_xml(QUESTION_XML)
    edited = _sections_with(sections, "QUESTIONTEXT", "<p>What is 2+2?</p> [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]")
    new_xml = xml_from_fields_text(QUESTION_XML, fields_text_from_sections(edited), RELATIVE_PATH)

    assert "What is 2+2?" in new_xml and "What is 1+1?" not in new_xml
    assert _between(new_xml, "<input>", "</input>") == _between(QUESTION_XML, "<input>", "</input>")
    assert _between(new_xml, "<prt>", "</prt>") == _between(QUESTION_XML, "<prt>", "</prt>")


def test_a_new_block_pasted_in_the_extra_box_adds_an_input():
    """Adding an input needs no special form: a pasted INPUT block in the same format is grafted in."""
    sections = sections_from_xml(QUESTION_XML)
    extra = "INPUT ans2:\nTYPE: algebraic\nTANS: ta1\nANSWERTEST: AlgEquiv"
    new_xml = xml_from_fields_text(QUESTION_XML, fields_text_from_sections(sections, extra_text=extra), RELATIVE_PATH)
    assert "<name>ans2</name>" in new_xml
    assert "<name>ans1</name>" in new_xml


def test_a_malformed_edit_is_refused_with_the_authors_own_specific_message():
    sections = sections_from_xml(QUESTION_XML)
    broken = _sections_with(sections, "INPUT ans1", "TANS: ta1\nANSWERTEST: AlgEquiv")  # TYPE line deleted
    try:
        xml_from_fields_text(QUESTION_XML, fields_text_from_sections(broken), RELATIVE_PATH)
    except ValueError as exc:
        assert "TYPE" in str(exc)
    else:
        raise AssertionError("a missing TYPE line must be refused, not silently grafted")


# --- Describing a change ---------------------------------------------------


def test_describe_fields_change_names_the_sections_and_shows_a_diff():
    before = fields_text_from_xml(QUESTION_XML)
    after = fields_text_from_xml(EDITED_XML)
    described = describe_fields_change(before, after)
    assert described.startswith("Sections changed: QUESTIONTEXT.")
    assert "-<p>What is 1+1?</p>" in described
    assert "+<p>What is 2+2?</p>" in described


def test_describe_fields_change_ignores_whitespace_a_text_box_added_and_is_empty_when_nothing_changed():
    before = fields_text_from_xml(QUESTION_XML)
    assert describe_fields_change(before, before) == ""
    sections = sections_from_xml(QUESTION_XML)
    padded = [EditableSection(s.label, "\n  " + s.body + "  \n\n") for s in sections]
    assert describe_fields_change(before, fields_text_from_sections(padded)) == ""


def test_describe_fields_change_reports_added_and_removed_sections():
    before = fields_text_from_xml(QUESTION_XML)
    sections = sections_from_xml(QUESTION_XML)
    without_prt = [s for s in sections if s.label != "PRT prt_ans1"]
    added_qtest = "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T"
    described = describe_fields_change(before, fields_text_from_sections(without_prt, extra_text=added_qtest))
    assert "added: QTEST 1" in described
    assert "removed: PRT prt_ans1" in described


def test_changed_sections_lists_the_labels_describe_fields_change_names():
    before = fields_text_from_xml(QUESTION_XML)
    sections = sections_from_xml(QUESTION_XML)
    without_prt = [s for s in sections if s.label != "PRT prt_ans1"]
    added_qtest = "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T"
    after = fields_text_from_sections(without_prt, extra_text=added_qtest)
    assert changed_sections(before, after) == ([], ["QTEST 1"], ["PRT prt_ans1"])
    assert changed_sections(before, fields_text_from_xml(EDITED_XML)) == (["QUESTIONTEXT"], [], [])


def test_section_names_read_the_way_a_person_says_them():
    assert friendly_section_name("QUESTIONTEXT") == "question text"
    assert friendly_section_name("GENERALFEEDBACK") == "general feedback"
    assert friendly_section_name("INPUT ans1") == "input ans1"
    assert friendly_section_name("PRT prt_ans1") == "PRT prt_ans1"
    assert friendly_section_name("QTEST 3") == "question test 3"
    assert friendly_section_name("SPECIFICFEEDBACK") == "specificfeedback"


def test_the_save_and_tell_message_names_the_sections_then_the_note():
    """Michele, 2026-09-30: the chat line lists the touched fields; the diff itself reaches the Planner as its BRANCH UPDATE."""
    message = hand_edit_message(["QUESTIONTEXT", "PRT prt_ans1"], ["QTEST 3"], [], note="  check (b)'s feedback  ")
    assert message == (
        "I edited the question by hand: question text, PRT prt_ans1; added question test 3."
        "\n\ncheck (b)'s feedback"
    )
    assert hand_edit_message([], [], ["PRT prt2"]) == "I edited the question by hand: removed PRT prt2."


def test_describe_branch_change_uses_the_fields_diff_when_it_can():
    described = describe_branch_change(QUESTION_XML, EDITED_XML)
    assert described.startswith("Sections changed: QUESTIONTEXT.")


def test_describe_branch_change_falls_back_to_raw_xml_when_the_fields_view_cannot_show_it():
    """A change to the question's <name> (page metadata, not a field) still gets described, never silently dropped."""
    renamed = QUESTION_XML.replace("<name><text>Sample</text></name>", "<name><text>Sample (renamed)</text></name>")
    described = describe_branch_change(QUESTION_XML, renamed)
    assert described.startswith("Raw XML diff")
    assert "Sample (renamed)" in described


def test_describe_branch_change_handles_a_question_that_had_no_content_before():
    described = describe_branch_change("", QUESTION_XML)
    assert "had no content before" in described
    assert "QUESTIONTEXT:" in described


# --- The branch's identity on the log ---------------------------------------


def test_branch_identity_round_trips_through_a_log_record():
    session = EditingSession(
        branch_name="question-edit/x", relative_path=RELATIVE_PATH, bank_root="C:/bank",
        worktree_path="C:/bank-worktrees/x", pr_url="https://github.com/example/repo/pull/7",
    )
    record = {"event": "draft_ready", "relative_path": RELATIVE_PATH, "xml": "<quiz/>", **branch_identity(session)}
    assert editing_session_from_record(json.loads(json.dumps(record))) == session


def test_a_record_without_a_branch_identity_yields_no_session():
    """An older record, or an emit site that only ever meant to SHOW a question — nothing to commit to."""
    assert editing_session_from_record({"event": "question_preview", "relative_path": RELATIVE_PATH, "xml": "<quiz/>"}) is None


def test_branch_identity_round_trips_a_gitsync_layout_too():
    """
    Regression: before layout was added to branch_identity()'s dict, a
    session reconstructed from a log record always came back layout=
    "native" regardless of the real session's own layout — silently
    writing a saved human edit to the wrong folder for a gitsync bank,
    the same class of bug Concierge's own tools had (see
    agents/question_bank.py's BankLayout).
    """
    session = EditingSession(
        branch_name="question-edit/x", relative_path=RELATIVE_PATH, bank_root="C:/bank",
        worktree_path="C:/bank-worktrees/x", pr_url="https://github.com/example/repo/pull/7", layout="gitsync",
    )
    record = {"event": "draft_ready", "relative_path": RELATIVE_PATH, "xml": "<quiz/>", **branch_identity(session)}
    rebuilt = editing_session_from_record(json.loads(json.dumps(record)))
    assert rebuilt == session
    assert rebuilt.layout == "gitsync"


def test_a_record_without_a_layout_key_defaults_to_native():
    """An older record, from before layout was added — every one of them really was a native-layout session."""
    record = {
        "branch_name": "question-edit/x", "relative_path": RELATIVE_PATH, "bank_root": "C:/bank",
        "worktree_path": "C:/bank-worktrees/x", "pr_url": None,
    }
    assert editing_session_from_record(record).layout == "native"


# --- Committing ------------------------------------------------------------


def _started(bank):
    """A session with a PR already recorded — keeps commit_progress() off `gh pr create` (see test_session_draft.py's twin)."""
    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    session, _ = start_editing_session(RELATIVE_PATH, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    return session


def test_commit_human_edit_lands_the_xml_and_a_user_entry_in_one_prefixed_commit(bank):
    session = _started(bank)

    commit_human_edit(session, RELATIVE_PATH, EDITED_XML, "Sections changed: QUESTIONTEXT.")

    xml, metadata, _ = read_session_files(session, RELATIVE_PATH)
    # stored import-safe (2026-08-26); `git show` also drops the trailing newline
    assert xml.strip() == make_import_safe(EDITED_XML).strip()
    # The two markings, both: the metadata entry every later agent reads
    # (agent "user", same convention as the start-fresh revert) and the
    # commit message a person reads on the PR.
    assert "— user" in metadata
    assert "Edited by hand in the UI." in metadata
    assert "Sections changed: QUESTIONTEXT." in metadata
    subject = subprocess.run(
        ["git", "log", "-1", "--format=%s", session.branch_name],
        cwd=bank, capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert subject.startswith(HUMAN_EDIT_COMMIT_PREFIX)


def test_commit_human_edit_writes_flat_under_top_for_a_gitsync_bank(bank):
    """
    End-to-end, not just the round-trip in isolation: a session reconstructed
    with layout="gitsync" (as editing_session_from_record() now carries
    through) must actually write to the right place — top/, flat — same as
    every other write path this project has for a gitsync bank.
    """
    relative_path = "Modelling/q.xml"
    write_gitsync_question(bank, relative_path, QUESTION_XML)
    session, _ = start_editing_session(relative_path, bank_root=bank, layout="gitsync")
    session.pr_url = "https://github.com/example/repo/pull/1"

    commit_human_edit(session, relative_path, EDITED_XML, "Sections changed: QUESTIONTEXT.")

    changed = subprocess.run(
        ["git", "show", "--name-only", "--format=", session.branch_name],
        cwd=bank, capture_output=True, text=True, check=True,
    ).stdout.split()
    assert "top/Modelling/q.xml" in changed


def test_commit_human_edit_looks_up_the_open_pr_when_the_session_has_none(bank, monkeypatch):
    """
    A session rebuilt from a log record written before the branch's PR
    existed has pr_url None — commit_progress() would then try to open a
    SECOND PR on the branch. The open one must be looked up first, and
    `gh pr create` never reached.
    """
    import agents.question_bank as question_bank
    real_run = question_bank._run

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "view"]:
            return json.dumps({"url": "https://github.com/example/repo/pull/39", "state": "OPEN"})
        if args[:3] == ["gh", "pr", "create"]:
            raise AssertionError("a second PR must never be opened on a branch that already has one")
        return real_run(args, cwd)

    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    session, _ = start_editing_session(RELATIVE_PATH, bank_root=bank)
    assert session.pr_url is None
    monkeypatch.setattr(question_bank, "_run", fake_run)

    commit_human_edit(session, RELATIVE_PATH, EDITED_XML, "Sections changed: QUESTIONTEXT.")

    assert session.pr_url == "https://github.com/example/repo/pull/39"
    xml, _, _ = read_session_files(session, RELATIVE_PATH)
    # stored import-safe (2026-08-26); `git show` also drops the trailing newline
    assert xml.strip() == make_import_safe(EDITED_XML).strip()


# --- Saving a question that isn't on a branch yet (2026-09-29) -------------
#
# Michele, live: a question picked from the dropdowns could be shown but not
# saved — its record carries no branch. The branch is now found or made at
# Save time (agents/human_edit.py's save_targets_for_question /
# open_session_for_save). `gh` is never reached in these tests: the open-PR
# listing is faked, and so is the one `gh pr create` a new branch's first
# commit makes.

OTHER_PATH = "other/q2.xml"


def _fake_gh(monkeypatch, open_branches=()):
    """Open sessions = `open_branches`; `gh pr create` answers with a fake URL; nothing else reaches gh."""
    import agents.human_edit as human_edit
    import agents.question_bank as question_bank
    from agents.question_bank import UnfinishedSession

    monkeypatch.setattr(human_edit, "list_unfinished_sessions", lambda **kwargs: [
        UnfinishedSession(branch_name=b, title="t", pr_url="u", relative_paths=[]) for b in open_branches
    ])
    real_run = question_bank._run
    created = []

    def fake_run(args, cwd):
        if args[:3] == ["gh", "pr", "create"]:
            created.append(args)
            return "https://github.com/example/repo/pull/99"
        if args[:3] == ["gh", "pr", "view"]:
            raise RuntimeError("no PR")
        return real_run(args, cwd)

    monkeypatch.setattr(question_bank, "_run", fake_run)
    return created


def _open_session_with_edit(bank, relative_path, xml):
    """An open session's branch that really changes `relative_path` — what list_unfinished_sessions would report."""
    session, _ = start_editing_session(relative_path, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    commit_human_edit(session, relative_path, xml, "setup")
    return session.branch_name


def test_with_no_open_session_the_only_save_target_is_a_new_branch_holding_mains_version(bank, monkeypatch):
    from agents.human_edit import save_targets_for_question
    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    _fake_gh(monkeypatch)

    targets = save_targets_for_question(RELATIVE_PATH, bank_root=bank)

    assert len(targets) == 1
    assert targets[0].branch_name is None
    assert targets[0].current_xml.strip() == QUESTION_XML.strip()


def test_an_open_session_on_the_question_is_the_save_target_and_one_on_another_question_is_not(bank, monkeypatch):
    from agents.human_edit import save_targets_for_question
    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    write_question(bank, OTHER_PATH, QUESTION_XML)
    ours = _open_session_with_edit(bank, RELATIVE_PATH, EDITED_XML)
    theirs = _open_session_with_edit(bank, OTHER_PATH, EDITED_XML)
    _fake_gh(monkeypatch, open_branches=[ours, theirs])

    targets = save_targets_for_question(RELATIVE_PATH, bank_root=bank)

    assert [t.branch_name for t in targets] == [ours]
    assert "What is 2+2?" in targets[0].current_xml


def test_two_open_sessions_on_the_question_are_both_offered(bank, monkeypatch):
    from agents.human_edit import save_targets_for_question
    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    first = _open_session_with_edit(bank, RELATIVE_PATH, EDITED_XML)
    second = _open_session_with_edit(bank, RELATIVE_PATH, QUESTION_XML.replace("What is 1+1?", "What is 3+3?"))
    _fake_gh(monkeypatch, open_branches=[first, second])

    assert {t.branch_name for t in save_targets_for_question(RELATIVE_PATH, bank_root=bank)} == {first, second}


def test_saving_to_a_new_branch_commits_there_opens_its_pr_and_leaves_main_alone(bank, monkeypatch):
    from agents.human_edit import SaveTarget, open_session_for_save
    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    created = _fake_gh(monkeypatch)

    session = open_session_for_save(SaveTarget(None, QUESTION_XML), RELATIVE_PATH, bank_root=bank)
    commit_human_edit(session, RELATIVE_PATH, EDITED_XML, "Sections changed: QUESTIONTEXT.")

    xml, metadata, _ = read_session_files(session, RELATIVE_PATH)
    assert "What is 2+2?" in xml and "Edited by hand in the UI." in metadata
    assert session.relative_path == RELATIVE_PATH
    assert len(created) == 1 and session.pr_url == "https://github.com/example/repo/pull/99"
    main_xml = subprocess.run(
        ["git", "show", f"origin/main:questions/{RELATIVE_PATH}"], cwd=bank, capture_output=True, text=True, check=True,
    ).stdout
    assert "What is 1+1?" in main_xml


def test_saving_a_question_not_in_the_bank_yet_starts_an_empty_branch_and_creates_the_file(bank, monkeypatch):
    # Regression (2026-10-07, the web app's blank form): the new branch was started by
    # reading the file from main, which raised for a question that isn't there yet.
    from agents.human_edit import SaveTarget, open_session_for_save, save_targets_for_question
    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    _fake_gh(monkeypatch)
    new_path = "algebra/brand_new/brand_new.xml"
    targets = save_targets_for_question(new_path, bank_root=bank)
    assert [(t.branch_name, t.current_xml) for t in targets] == [(None, "")]

    session = open_session_for_save(targets[0], new_path, bank_root=bank)
    commit_human_edit(session, new_path, EDITED_XML, "Sections changed: QUESTIONTEXT.", log=False)  # as the web app saves

    assert "What is 2+2?" in read_session_files(session, new_path)[0]
    assert session.relative_path == new_path


def test_saving_to_an_open_session_commits_on_that_branch_and_opens_no_second_branch(bank, monkeypatch):
    from agents.human_edit import SaveTarget, open_session_for_save
    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    branch = _open_session_with_edit(bank, RELATIVE_PATH, EDITED_XML)
    _fake_gh(monkeypatch, open_branches=[branch])
    third = QUESTION_XML.replace("What is 1+1?", "What is 4+4?")

    session = open_session_for_save(SaveTarget(branch, EDITED_XML), RELATIVE_PATH, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    commit_human_edit(session, RELATIVE_PATH, third, "Sections changed: QUESTIONTEXT.")

    assert session.branch_name == branch
    assert "What is 4+4?" in read_session_files(session, RELATIVE_PATH)[0]


def test_based_on_current_spots_a_save_that_would_replace_a_different_version():
    from agents.human_edit import based_on_current
    assert based_on_current(QUESTION_XML, QUESTION_XML + "\n")
    assert not based_on_current(QUESTION_XML, EDITED_XML)


def test_an_emptied_prt_section_deletes_the_prt_and_nothing_else():
    """
    The UI's "Delete PRT" (ui/prt_editor.py, 2026-09-29) empties the PRT's
    box rather than removing it, so ↶ Undo can bring it back; the fields
    text then leaves that section out, which removes the PRT from the XML.
    An emptied non-structural box (a question note) is still written.
    """
    from agents.question_model import parse_question_xml
    sections = sections_from_xml(QUESTION_XML)
    prt_labels = [s.label for s in sections if s.label.startswith("PRT ")]
    assert prt_labels, "the fixture needs a PRT for this test to mean anything"
    emptied = [EditableSection(s.label, "" if s.label == prt_labels[0] else s.body) for s in sections]

    text = fields_text_from_sections(emptied)
    assert f"{prt_labels[0]}:" not in text
    new_xml = xml_from_fields_text(QUESTION_XML, text, RELATIVE_PATH)
    remaining = [p.name for p in parse_question_xml(new_xml).prts]
    assert prt_labels[0].split(" ", 1)[1] not in remaining

    note_emptied = [EditableSection(s.label, "" if s.label == "QUESTIONNOTE" else s.body) for s in sections]
    assert "QUESTIONNOTE:" in fields_text_from_sections(note_emptied)


# --- sections the question text's tags call for (2026-09-30) ----------------


def test_a_new_input_tag_and_feedback_tag_add_their_sections_as_moodle_does():
    """Michele, 2026-09-30: "In Moodle when we write in the question text ...
    that there should be a PRT or an input, the proper sections are added"."""
    from agents.human_edit import sections_for_new_tags
    sections = [
        EditableSection("QUESTIONTEXT", "<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt1]]</p>"
                                        "<p>[[input:ans2]] [[validation:ans2]] [[feedback:prt2]]</p>"),
        EditableSection("INPUT ans1", "TYPE: numerical\nTANS: ta1\nANSWERTEST: AlgEquiv"),
        EditableSection("PRT prt1", "NODE 0:\nSANS: ans1\nTANS: ta1"),
    ]
    added = sections_for_new_tags(sections)
    assert [s.label for s in added] == ["INPUT ans2", "PRT prt2"]
    assert added[0].body == "TYPE: algebraic\nTANS:\nANSWERTEST: AlgEquiv"
    assert "SANS: ans2" in added[1].body  # prt2 grades ans2, by the name's number


def test_nothing_is_added_when_every_tag_has_its_section():
    from agents.human_edit import sections_for_new_tags
    assert sections_for_new_tags(sections_from_xml(QUESTION_XML)) == []


def test_a_new_prt_takes_its_inputs_model_answer_when_it_has_one():
    from agents.human_edit import sections_for_new_tags
    sections = [
        EditableSection("QUESTIONTEXT", "[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]"),
        EditableSection("INPUT ans1", "TYPE: algebraic\nTANS: ta1\nANSWERTEST: AlgEquiv"),
    ]
    (prt,) = sections_for_new_tags(sections)
    assert prt.label == "PRT prt_ans1" and prt.body == "NODE 0:\nSANS: ans1\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0"


def test_a_new_tree_reads_the_box_before_it():
    """T44, 2026-12-31: a tree called "vertex" read the first box, the roots'."""
    from agents.human_edit import _input_for_prt
    text = "[[input:roots]] [[feedback:zeros]] [[input:v]] [[validation:v]] [[feedback:vertex]]"
    inputs = {"roots": "", "v": ""}
    assert _input_for_prt("zeros", inputs, text) == "roots" and _input_for_prt("vertex", inputs, text) == "v" and _input_for_prt("prt1", inputs) == "roots"
