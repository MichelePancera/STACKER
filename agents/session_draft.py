"""
Reading a question's current draft off its session branch, and writing a
build phase's outcome back to it — the git side of a build round.

WHY THIS IS A MODULE OF ITS OWN (2026-07-31):
The build phase itself (agents/retrieved_authoring.py) is deliberately
GitHub-independent: it takes fields as an argument and returns fields, and
imports nothing that knows what a commit is. Somebody still has to do the
reading and the committing, and there are exactly two callers that do —
agents/planned_authoring.py for the base build, and
agents/multilingual_pass.py for the translation finishing pass. They can't
share it via either of themselves (planned_authoring imports
multilingual_pass, so the dependency only runs one way), and duplicating it
in both is how the two would quietly drift apart. So it lives here: the one
place that knows a build round's before-and-after both live in git, kept
apart from the phase that knows how a question actually gets built.

WHAT "THE DRAFT" IS: the question's `.xml` on the branch is the single
source of truth (2026-07-26, see agents/question_fields_bridge.py); the
FIELDS the Author reads and diffs against are rendered from it on demand,
never stored separately. ANSWERTEST is the one fields-only signal the XML
can't carry, so it rides in the metadata log and is injected back into the
rendered view here.
"""

from typing import Optional

from agents.question_bank import EditingSession, commit_progress, read_session_files, session_baseline_sequence
from agents.question_fields_bridge import render_fields_view
from agents.question_metadata import (
    MetadataEntry, append_entry, entries_since, next_sequence, parse_answertests,
)
from agents.question_model import parse_question_xml
from agents.reference_cache import ReferenceCache


def read_current_draft(session: EditingSession, relative_path: str) -> tuple:
    """
    Everything a build round needs to start from, in one read:
    (xml, metadata, fields, reference_cache).

    A brand-new question (no XML committed yet) renders as empty fields,
    which is exactly what the build phase treats as "write this from
    scratch" — no separate flag, no special case.

    The ReferenceCache carries what earlier steps in this session already
    fetched, plus any files Planner explicitly recommended (see
    agents/reference_cache.py). It is the one thing still read out of the
    metadata log and handed downward — a genuine Planner-to-Author channel,
    so it travels as an argument like everything else now, rather than by
    an agent reading the log itself.
    """
    xml, metadata, _deprecated_fields_file = read_session_files(session, relative_path)
    baseline = session_baseline_sequence(session, relative_path)
    reference_cache = ReferenceCache.from_metadata(metadata, session_history=entries_since(metadata, baseline))
    fields = ""
    if xml.strip():
        fields = render_fields_view(parse_question_xml(xml), answertests=parse_answertests(metadata))
    return xml, metadata, fields, reference_cache


def commit_build_result(
    session: EditingSession,
    relative_path: str,
    metadata: str,
    build_result,
    round_label: str,
) -> str:
    """
    Write one build phase's outcome — pass or fail — to the branch as a
    single commit, and return the metadata text it produced. `build_result`
    is an agents/retrieved_authoring.py BuildResult (untyped here only to
    keep this module free of an import it would otherwise need purely for
    an annotation).

    ONE COMMIT PER PHASE, NOT ONE PER ATTEMPT (2026-07-31): the retired
    agents/reviewed_authoring.py committed every individual Author attempt
    as it happened, because git was also how each step received the
    previous one's work — an attempt that never got committed was genuinely
    lost to whatever came next. Nothing is passed through git below this
    line anymore, so per-attempt commits would only be noise in the PR's
    history. What they were also FOR — a readable record of what happened,
    including the attempts that didn't work — is kept, as one entry instead
    of three.

    A failed phase still commits whatever it managed to produce. That is
    deliberate: the user is about to discuss this with Planner, and "here
    is the broken draft, and here is why it's broken" is a far better
    starting point than an empty branch and a summary.
    """
    if build_result.succeeded:
        status = f"PASSED after {build_result.rounds_used} attempt(s)"
    else:
        status = (
            f"did NOT pass ({build_result.stopped_reason}) after "
            f"{build_result.rounds_used} attempt(s)"
        )

    body_lines = [f"STACK API check: {status}."]
    if build_result.selected_references:
        body_lines.append(f"Retriever gave the Author: {', '.join(build_result.selected_references)}")
    if build_result.deviations:
        body_lines.append(f"Deviations reported: {build_result.deviations}")

    metadata = append_entry(metadata, MetadataEntry(
        sequence=next_sequence(metadata), agent="author",
        round_label=round_label, body="\n".join(body_lines),
    ))
    # A phase that never produced anything (final_xml is None) still needs
    # SOMETHING written, so it re-commits whatever is already on the branch:
    # that commit's diff is then empty on the question itself and only the
    # metadata file actually changes, which git shows accurately.
    xml_to_commit: Optional[str] = build_result.final_xml
    if xml_to_commit is None:
        xml_to_commit, _, _ = read_session_files(session, relative_path)
    commit_progress(
        session, relative_path, xml_to_commit,
        f"{round_label.capitalize()}: STACK API check {status}",
        metadata_content=metadata,
    )
    return metadata
