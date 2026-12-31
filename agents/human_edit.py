"""
A person editing a question by hand, mid-session — the code behind the
UI's "Edit by hand" panel (ui/app.py), kept out of that file so every
piece of it is plain, testable Python with no Streamlit in sight.

WHAT THIS IS FOR (Michele's ask, 2026-08-26; on TODO.md's list since
2026-07-09 as "direct manual editing in the UI, saved as a distinctly-tagged
human commit"): during a Planner conversation the user sees, next to the
chat and the live preview, one editable box per section of the question's
current version — the same fields view the Author reads and diffs against
(agents/author_fields.py, rendered from the XML by
agents/question_fields_bridge.py) — can change any of them, preview the
result, validate it against the STACK API, and save it as a commit on the
session's branch. The next agent to read the branch (the Author, at the
top of a build round, via agents/session_draft.py) then starts from the
human's version rather than from its own last output; and the Planner is
told what changed at the very next turn (agents/planning_session.py's
per-turn resync, which is also what keeps the Planner's own end-of-
conversation commit from silently putting the old XML back).

WHY ONE TEXT BOX PER SECTION OF THE FIELDS VIEW, NOT A FORM PER XML
ELEMENT: the fields view already IS the editable surface of a question —
it is what the Author writes, what the diff mechanism targets, and what
apply_fields_to_xml() knows how to graft back into the XML byte-for-byte
around everything untouched (PRT plumbing included). A second, XML-shaped
edit surface would be a second write path with its own data-loss bugs to
find — the class of bug the 2026-07-26 XML-as-source-of-truth redesign
exists to kill. So a human edit goes through exactly the door an Author
edit goes through: sections in, fields text out, XML grafted. PRT and
QTEST sections are edited as their compact spec text
(agents/prt_qtest_format.py), the same thing the Author sees; a question
whose PRT can't be offered as an editable spec raises here exactly as it
does for the Author, and the UI says so instead of editing it.

HOW A HUMAN COMMIT IS MARKED (the sub-decision TODO.md had left open — "a
metadata field vs. a commit-message convention"): both, because each
serves a different reader and neither costs anything. The metadata log
gets an entry with agent="user" — the convention
agents/planned_authoring.py already uses for the user's own "start fresh"
revert, so every later agent reading the session history sees a human
action in the same place it sees every other action. The commit message
gets HUMAN_EDIT_COMMIT_PREFIX, so `git log` on the PR reads honestly
without opening any file.

WHY THE UI RECONSTRUCTS AN EditingSession FROM THE PROGRESS LOG: ui/app.py
never holds the pipeline's own EditingSession object — by design, the
pipeline doesn't know a UI exists, and everything the UI shows it reads
back from this session's event stream (see ui/app.py's module docstring).
So the events that already carry a question's XML onto the log
(agents/planning_session.py's question_preview and draft_ready) now also
carry the branch's identity — branch_identity() below — and
editing_session_from_record() turns that back into a session the git
helpers accept. The PR URL travels too, and is looked up afresh when the
record has none: commit_progress() opens a PR for a session whose pr_url
is None, which on a branch that already has one would be a second PR and
a failed `gh pr create`.
"""

import difflib
import re
from dataclasses import dataclass
from typing import Optional

from agents.author_fields import _TOP_LEVEL_KEYWORDS
from agents.question_bank import (
    EditingSession,
    commit_progress,
    derive_question_title,
    fetch_bank,
    list_unfinished_sessions,
    open_pr_url_for_branch,
    questions_changed_on_branch,
    read_question_file_at_commit,
    read_session_files,
    resume_editing_session,
    start_editing_session,
)
from agents.question_fields_bridge import apply_fields_to_xml, render_fields_view
from agents.question_metadata import MetadataEntry, append_entry, next_sequence
from agents.question_model import parse_question_xml
from agents.text_sections import iter_top_level_blocks

# Every human-edit commit's message starts with this — see module docstring.
HUMAN_EDIT_COMMIT_PREFIX = "Human edit:"

# A raw-XML diff is the fallback description when the fields view can't
# express a change (see describe_branch_change); capped so an odd imported
# document can't flood a Planner turn or a metadata entry.
_RAW_XML_DIFF_CAP = 4000


# Sections an empty box deletes — see fields_text_from_sections.
_DELETABLE_SECTIONS = {"PRT", "QTEST", "SETTINGS"}  # emptied SETTINGS: nothing to set


@dataclass
class EditableSection:
    """
    One top-level section of the fields view, as one text box: `label` is
    the header without its colon ("QUESTIONTEXT", "INPUT ans1",
    "PRT prt_ans1", "QTEST 1"), `body` everything under it.
    """
    label: str
    body: str


# --- XML <-> editable sections -------------------------------------------


def fields_text_from_xml(xml: str) -> str:
    """
    The fields view of `xml` — "" for a question with no content yet.
    Raises ValueError when a PRT/qtest can't be offered as an editable
    spec (agents/question_fields_bridge.py's guardrail), which the caller
    shows as "not editable here" rather than working around.
    """
    if not xml.strip():
        return ""
    return render_fields_view(parse_question_xml(xml))


def sections_from_fields_text(fields_text: str) -> list:
    """Split a fields view into its top-level sections, in document order."""
    return [
        EditableSection(label=label, body=body)
        for label, body in iter_top_level_blocks(fields_text, _TOP_LEVEL_KEYWORDS)
    ]


def sections_from_xml(xml: str) -> list:
    """The editable sections of a question — what the UI seeds its text boxes from."""
    return sections_from_fields_text(fields_text_from_xml(xml))


def fields_text_from_sections(sections: list, extra_text: str = "") -> str:
    """
    Reassemble edited sections into one fields view — the text
    agents/author_fields.py's parse_author_fields() reads. `extra_text` is
    appended verbatim: it's the UI's "new sections" box, where a person
    pastes a brand-new INPUT/PRT/QTEST block in the same format, so
    adding an input by hand needs no special form.

    An emptied PRT or QTEST section is left out, which deletes it: that is
    how the UI's "Delete PRT" works (2026-09-29), and since it is only an
    empty box, ↶ Undo and "Back to last save" bring the PRT back.
    """
    parts = [
        f"{section.label}:\n{section.body.strip()}" for section in sections
        if section.body.strip() or section.label.split(" ", 1)[0] not in _DELETABLE_SECTIONS
    ]
    text = "\n\n".join(parts)
    if extra_text.strip():
        text = f"{text}\n\n{extra_text.strip()}"
    return text + "\n"


def xml_from_fields_text(old_xml: str, fields_text: str, relative_path: str) -> str:
    """
    The edited question as XML — `fields_text` grafted into `old_xml` by
    the same write path an Author edit takes (agents/question_fields_bridge.py),
    so everything the person didn't touch keeps its exact bytes. Raises
    ValueError with a specific message when the edited text doesn't parse
    (a missing TYPE line, an unrecognised header, ...) — shown to the
    person as-is, the same words the Author would get as retry feedback.
    """
    return apply_fields_to_xml(old_xml, fields_text, derive_question_title(relative_path))


# --- Describing a change -------------------------------------------------


def _normalised(fields_text: str) -> str:
    """A fields view re-rendered from its own sections — so whitespace a text box added or lost doesn't read as a change."""
    return fields_text_from_sections(sections_from_fields_text(fields_text))


def _unified_diff(before: str, after: str) -> str:
    return "\n".join(difflib.unified_diff(
        before.splitlines(), after.splitlines(), fromfile="before", tofile="after", lineterm="", n=2,
    ))


def changed_sections(old_fields_text: str, new_fields_text: str) -> tuple:
    """
    (changed, added, removed): the section labels ("QUESTIONTEXT",
    "PRT prt_ans1", ...) that differ between two fields views, each list in
    document order. Whitespace-only differences don't count.
    """
    old_sections = {section.label: section.body for section in sections_from_fields_text(old_fields_text)}
    new_sections = {section.label: section.body for section in sections_from_fields_text(new_fields_text)}
    changed = [
        label for label in new_sections
        if label in old_sections and old_sections[label].strip() != new_sections[label].strip()
    ]
    added = [label for label in new_sections if label not in old_sections]
    removed = [label for label in old_sections if label not in new_sections]
    return changed, added, removed


# How a section is named to a person in chat — the headers' own spelling
# ("QUESTIONTEXT") is the format's, not anyone's way of talking.
_FRIENDLY_SINGLE_LABELS = {
    "QUESTIONTEXT": "question text",
    "QUESTIONVARIABLES": "question variables",
    "GENERALFEEDBACK": "general feedback",
    "QUESTIONNOTE": "question note",
    "SETTINGS": "options",
}


def friendly_section_name(label: str) -> str:
    """A section label as a person would say it: "question text", "input ans1", "PRT prt_ans1", "question test 1"."""
    if label in _FRIENDLY_SINGLE_LABELS:
        return _FRIENDLY_SINGLE_LABELS[label]
    kind, _, name = label.partition(" ")
    if kind == "PRT":
        return label
    if kind == "INPUT":
        return f"input {name}".strip()
    if kind == "QTEST":
        return f"question test {name}".strip()
    return label.lower()


def hand_edit_message(changed: list, added: list, removed: list, note: str = "") -> str:
    """
    The chat message "Save & tell Planner" sends in the user's name
    (Michele, 2026-09-30): which sections the hand edit touched, then his
    optional note. The full diff isn't repeated here — the Planner gets it
    anyway, as the BRANCH UPDATE agents/planning_session.py puts in front
    of this very message, so the names are for the chat's reader.
    """
    parts = []
    if changed:
        parts.append(", ".join(friendly_section_name(label) for label in changed))
    if added:
        parts.append("added " + ", ".join(friendly_section_name(label) for label in added))
    if removed:
        parts.append("removed " + ", ".join(friendly_section_name(label) for label in removed))
    message = "I edited the question by hand: " + "; ".join(parts) + "." if parts else "I edited the question by hand."
    if note.strip():
        message += "\n\n" + note.strip()
    return message


def describe_fields_change(old_fields_text: str, new_fields_text: str) -> str:
    """
    What changed between two fields views, for a reader who thinks in
    sections (the Planner, the metadata log, a person reading the PR):
    which sections changed / were added / were removed, then a unified
    diff of the two views. "" when nothing changed once whitespace is
    normalised — the UI uses that to refuse a no-op save.
    """
    changed, added, removed = changed_sections(old_fields_text, new_fields_text)
    if not (changed or added or removed):
        return ""
    headline = []
    if changed:
        headline.append("changed: " + ", ".join(changed))
    if added:
        headline.append("added: " + ", ".join(added))
    if removed:
        headline.append("removed: " + ", ".join(removed))
    diff = _unified_diff(_normalised(old_fields_text), _normalised(new_fields_text))
    return "Sections " + "; ".join(headline) + ".\n" + diff


def describe_branch_change(old_xml: str, new_xml: str) -> str:
    """
    What changed between two versions of a question's XML, in the terms
    the fields view uses — the description the Planner gets when the
    branch moved under a conversation (agents/planning_session.py). Falls
    back to a capped raw-XML diff when either version can't be rendered as
    fields, or when the change lives outside the fields view (an option
    element, a deployed seed) — never "" for two genuinely different XMLs,
    since the caller only asks when they differ and needs SOMETHING to say.
    """
    try:
        old_fields, new_fields = fields_text_from_xml(old_xml), fields_text_from_xml(new_xml)
    except ValueError:
        old_fields = new_fields = None
    if old_fields is not None and new_fields is not None:
        if not old_fields.strip() and new_fields.strip():
            return "The question had no content before. It now reads (fields view):\n" + new_fields
        if old_fields.strip() and not new_fields.strip():
            return "The question's content was removed — the file is empty now."
        described = describe_fields_change(old_fields, new_fields)
        if described:
            return described
    diff = _unified_diff(old_xml, new_xml)
    if len(diff) > _RAW_XML_DIFF_CAP:
        diff = diff[:_RAW_XML_DIFF_CAP] + "\n… (diff truncated)"
    return "Raw XML diff (the change isn't visible in the fields view):\n" + diff


# --- The branch's identity, carried on the progress log -------------------


def branch_identity(session: EditingSession) -> dict:
    """
    The five values a progress-log record needs to carry for a UI to
    commit back to this session's branch — spread into an emit() call as
    `**branch_identity(session)` (see module docstring).

    `layout` (added for gitsync-bank support) travels alongside the rest:
    without it, editing_session_from_record() below would rebuild a
    session that silently defaults to this project's own convention,
    which for a gitsync bank means writing to the wrong folder entirely —
    the same class of bug Concierge's own tools had before they were
    fixed to do the same thing (see agents/question_bank.py's
    BankLayout).
    """
    return {
        "branch_name": session.branch_name,
        "bank_root": session.bank_root,
        "worktree_path": session.worktree_path,
        "pr_url": session.pr_url,
        "layout": session.layout,
    }


def editing_session_from_record(record: dict) -> Optional[EditingSession]:
    """
    The EditingSession a progress-log record describes, or None when the
    record doesn't carry a branch identity (an older record, or an emit
    site that only ever meant to show a question, never to edit it).

    `record.get("layout", "native")`: a record written before
    branch_identity() carried layout (see its own docstring) simply won't
    have the key — defaulting to "native" is safe for exactly those old
    records, since gitsync-bank support didn't exist yet when they were
    written, so every one of them really was a native-layout session.
    """
    if any(not record.get(key) for key in ("branch_name", "bank_root", "worktree_path")):
        return None
    return EditingSession(
        branch_name=record["branch_name"],
        relative_path=record.get("relative_path"),
        bank_root=record["bank_root"],
        worktree_path=record["worktree_path"],
        pr_url=record.get("pr_url"),
        layout=record.get("layout", "native"),
    )


# --- Committing ----------------------------------------------------------


def commit_human_edit(session: EditingSession, relative_path: str, new_xml: str, change_summary: str,
                      log: bool = True, push: bool = True) -> None:
    """
    Commit `new_xml` on the session's branch as a human edit: the XML and
    one metadata entry (agent="user", carrying `change_summary`) in a
    single commit whose message starts with HUMAN_EDIT_COMMIT_PREFIX —
    see the module docstring for why both markings. Pushes like every
    other commit here (commit_progress()); raises RuntimeError from git/gh
    the same way, for the caller to show.

    `log=False` commits the XML alone, with no entry in the question's log
    file: the web app's saves (plan section 3.5, decided 2026-10-04: no log
    file in banks the web app writes). The dev UI keeps its log.

    Resolves the branch's open PR first when the session doesn't know it
    (a session rebuilt from a log record written before the PR existed):
    commit_progress() would otherwise try to open one, and on a branch that
    already has an open PR that is a second PR and a failed `gh pr create`.

    `push=False`: committed only when the branch has its PR, for Add to
    bank's one push before the merge (commit_progress's `push`).
    """
    if session.pr_url is None:
        session.pr_url = open_pr_url_for_branch(session.branch_name, bank_root=session.bank_root)
    if not log:
        commit_progress(session, relative_path, new_xml, f"{HUMAN_EDIT_COMMIT_PREFIX} {relative_path}", push=push)
        return
    _, metadata, _ = read_session_files(session, relative_path)
    metadata = append_entry(metadata, MetadataEntry(
        sequence=next_sequence(metadata), agent="user",
        body=("Edited by hand in the UI.\n" + change_summary).strip(),
    ))
    commit_progress(
        session, relative_path, new_xml, f"{HUMAN_EDIT_COMMIT_PREFIX} {relative_path}",
        metadata_content=metadata, push=push,
    )


# --- Saving a question that isn't on a branch yet (2026-09-29) --------------
#
# Michele: "whenever the user is previewing a question the user should also
# be able to select edit by hand and edit the question." A question picked
# from the UI's dropdowns (or shown by the Concierge) is only a LOOK at a
# commit — its log record carries no branch, so there was nowhere to save
# to. The branch is now found or made at the moment the person presses
# Save, with plain git/gh calls and no agent in between:
#   - the question has exactly one open session -> commit there (whoever
#     picks that session up next sees the edit);
#   - none -> a new branch off main, committed and pushed, which opens its
#     PR (commit_progress() does that on a branch's first commit);
#   - several -> the person chooses; the UI shows the options.
# No issue is filed: Michele's rule of the same day is "no issue, branch or
# PR unless the user asks", and pressing Save IS asking for the commit —
# not for an issue. The PR is the record.


@dataclass
class SaveTarget:
    """
    One place a hand edit can be saved: an open session's branch, or
    (`branch_name` None) a new branch off main. `current_xml` is the
    question as it stands there right now — the UI compares it with the
    version the person started editing from, and asks before a save would
    replace a newer version (see based_on_current).
    """
    branch_name: Optional[str]
    current_xml: str


def _xml_at_ref(ref: str, relative_path: str, bank_root: str, layout: str) -> str:
    try:
        return read_question_file_at_commit(ref, relative_path, bank_root=bank_root, layout=layout)
    except ValueError:
        return ""


def save_targets_for_question(relative_path: str, bank_root: str, layout: str = "native") -> list:
    """
    Where a hand edit of `relative_path` can go: one SaveTarget per open
    session whose branch changes this question, or — when there is none —
    a single SaveTarget(None, ...) for a new branch off main. Downloads the
    bank first (one fetch), so a session opened from elsewhere since the
    UI last looked is not missed; the reads after that are local.
    """
    return save_targets_for_questions([relative_path], bank_root=bank_root, layout=layout)[relative_path]


def save_targets_for_questions(relative_paths: list, bank_root: str, layout: str = "native") -> dict:
    """{path: its save targets}, the bank downloaded and its drafts listed once for them all."""
    fetch_bank(bank_root=bank_root)
    changed = {
        session.branch_name: questions_changed_on_branch(session.branch_name, bank_root=bank_root, layout=layout, fetch=False)
        for session in list_unfinished_sessions(bank_root=bank_root, layout=layout, fetch=False)
    }
    return {path: _targets(path, [branch for branch, paths in changed.items() if path in paths], bank_root, layout)
            for path in relative_paths}


def _targets(relative_path: str, branches: list, bank_root: str, layout: str) -> list:
    if not branches:
        return [SaveTarget(branch_name=None, current_xml=_xml_at_ref("origin/main", relative_path, bank_root, layout))]
    return [
        SaveTarget(branch_name=branch, current_xml=_xml_at_ref(f"origin/{branch}", relative_path, bank_root, layout))
        for branch in branches
    ]


def based_on_current(base_xml: str, current_xml: str) -> bool:
    """
    True when the version the person started editing from is still the one
    at the save target — False means saving would replace a different
    (usually newer) version: an older version picked from the Version
    dropdown, or a commit that landed since. Surrounding whitespace is
    ignored (`git show` drops a trailing newline).
    """
    return base_xml.strip() == current_xml.strip()


def is_new_question(target: SaveTarget) -> bool:
    """A save of a question not in the bank yet (the web app's blank form): no branch, nothing on main."""
    return target.branch_name is None and not target.current_xml.strip()


def open_session_for_save(
    target: SaveTarget, relative_path: str, bank_root: str, layout: str = "native",
) -> EditingSession:
    """
    An EditingSession on the target's branch, ready for commit_human_edit():
    the open session's branch resumed (worktree + pull + its open PR looked
    up), or a brand-new branch off main. Nothing is committed here — for a
    new branch, the save's own commit is the first one, and it opens the PR.
    For a new question, call it, and commit, inside reserved_new_question_path
    (agents/app_service.py's commit_hand_edit does), with the path it yields.
    """
    if is_new_question(target):
        # A question not in the bank yet (the web app's blank form, 2026-10-07):
        # there is no file on main to read, so the branch starts empty and
        # the save's commit creates the file, as the AI road's draft does.
        session, _ = start_editing_session(None, bank_root=bank_root, layout=layout)
    elif target.branch_name is None:
        session, _ = start_editing_session(relative_path, bank_root=bank_root, layout=layout)
    else:
        session, _ = resume_editing_session(target.branch_name, bank_root=bank_root, layout=layout)
    # resume_editing_session guesses the question from the branch's file
    # list (the whole bank is on every branch); the caller knows it.
    session.relative_path = relative_path
    return session


# --- Sections the question text's tags call for (2026-09-30) ----------------
#
# Michele: "In Moodle when we write in the question text ... that there
# should be a PRT or an input, the proper sections are added to the edit
# interface." The editor's free "New sections" box, which asked the person
# to type a whole INPUT/PRT block in the spec format, is gone; instead a
# [[input:X]] / [[validation:X]] tag in the question text with no INPUT X
# section, or a [[feedback:Y]] tag with no PRT Y, gets that section added,
# pre-filled the way Moodle's form starts a new one. Add-only: removing a
# tag leaves its section alone (deleting one is a deliberate act — an
# emptied PRT box deletes it, see fields_text_from_sections).

_INPUT_TAG = re.compile(r"\[\[\s*(?:input|validation)\s*:\s*([A-Za-z][A-Za-z0-9_]*)\s*\]\]")
_FEEDBACK_TAG_IN_TEXT = re.compile(r"\[\[\s*feedback\s*:\s*([A-Za-z][A-Za-z0-9_]*)\s*\]\]")


def _key_value(body: str, key: str) -> str:
    for line in body.splitlines():
        if line.strip().startswith(key + ":"):
            return line.split(":", 1)[1].strip()
    return ""


def _input_for_prt(prt_name: str, inputs: dict, text: str = "") -> str:
    """The input a new PRT most likely grades: prt_ans2 -> ans2, prt2 -> ans2, else the box last seen before its feedback in the text
    (a tree called "vertex" read the first box, the roots', and only an error said so: T44, 2026-12-31), else the first input."""
    if prt_name.startswith("prt_") and prt_name[4:] in inputs:
        return prt_name[4:]
    digits = re.search(r"(\d+)$", prt_name)
    if digits and f"ans{digits.group(1)}" in inputs:
        return f"ans{digits.group(1)}"
    before = re.split(rf"\[\[\s*feedback\s*:\s*{re.escape(prt_name)}\s*\]\]", text)[0] if text else ""
    boxes = [name for name in _INPUT_TAG.findall(before) if name in inputs]
    if boxes:
        return boxes[-1]
    return next(iter(inputs), "")


def sections_for_new_tags(sections: list) -> list:
    """
    The EditableSections the QUESTIONTEXT's tags call for that `sections`
    doesn't have yet, inputs first, in the order their tags appear. A new
    INPUT starts as Moodle's does — algebraic, AlgEquiv — with an empty
    model answer (TANS) for the person to fill in. A new PRT starts with
    one node comparing its input (see _input_for_prt) with that input's
    model answer, when there is one.
    """
    labels = {section.label for section in sections}
    text = next((s.body for s in sections if s.label == "QUESTIONTEXT"), "")
    inputs = {s.label[len("INPUT "):]: s.body for s in sections if s.label.startswith("INPUT ")}
    new_inputs, new_prts = [], []
    for name in _INPUT_TAG.findall(text):
        if f"INPUT {name}" not in labels and name not in inputs:
            inputs[name] = "TYPE: algebraic\nTANS:\nANSWERTEST: AlgEquiv"
            new_inputs.append(EditableSection(label=f"INPUT {name}", body=inputs[name]))
    seen_prts = set()
    for name in _FEEDBACK_TAG_IN_TEXT.findall(text):
        if f"PRT {name}" in labels or name in seen_prts:
            continue
        seen_prts.add(name)
        graded = _input_for_prt(name, inputs, text)
        # Scores written out, as Moodle's form starts a node (2026-10-20: a
        # branch that ends the tree must state its score).
        body = f"NODE 0:\nSANS: {graded}\nTANS: {_key_value(inputs.get(graded, ''), 'TANS')}\nTRUESCORE: 1\nFALSESCORE: 0"
        new_prts.append(EditableSection(label=f"PRT {name}", body=body))
    return new_inputs + new_prts
