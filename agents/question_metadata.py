"""
Per-question metadata file.

WHAT THIS IS:
Every question in the bank will have TWO files that travel together: the
`.xml` file (the actual STACK question, the thing that becomes live), and a
`.md` metadata file — the running, human-readable record of everything the
agents (and, later, the user) did to that question that ISN'T the XML
itself. See PROJECT_LOG.md, "Metadata + stateless-via-GitHub redesign" for
the full design conversation.

WHY IT EXISTS:
Today, the non-XML output of the agents — Planner's plan, the build's
findings and improvement notes, Author's deviations, and which reference
files each one fetched — lives only in memory for the length of one
pipeline run, then vanishes. If someone comes back a week later to edit the
question, none of that reasoning is recoverable from the question bank
itself. This file fixes that: it lives in the SAME git repo as the XML, so
a later agent (or the user) opening the question can fetch its full history
and know what was already decided and why, without re-deriving it.

WHAT GOES IN IT, AND WHAT DELIBERATELY DOESN'T:
- IN: the raw non-XML output each agent already produces (their reasoning,
  findings, notes), appended one entry per agent-call, in order — plus, as
  a small machine-readable list per entry, which reference files that call
  fetched.
- NOT IN: the actual XML, and NOT the {old_string, new_string} edit-list
  that produced each new XML version. Git already records the exact XML
  diff of every commit for free — duplicating it here would just bloat the
  file and bury the human-readable substance it's meant to hold.

WHY MARKDOWN, NOT JSON:
This content is mostly prose (findings, reasoning), meant to be read by a
human. Markdown keeps it readable both raw and rendered; JSON would force
all that prose through string-escaping for no benefit. The one piece that
IS machine-read — the list of fetched reference files — is written as a
plain bulleted list under a fixed header, which parse_fetched_files() below
reads back reliably.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class MetadataEntry:
    """
    One appended record: one agent-call (or one user action).

    `agent` is who produced it ("concierge", "planner", "author",
    "planner", or "user"). `round_label` is an optional human label for
    which loop iteration this belongs to (e.g. "round 2") — the design
    calls for entries to be ordered by which loop created them, and this
    is where that shows. `fetched_files` is the machine-read list of
    reference files THIS call actually fetched itself (may be empty).
    `already_available` lists reference files this call did NOT fetch but
    already had, silently injected via the ReferenceCache preamble because
    an earlier call in the same session fetched them (see
    agents/reference_cache.py) — purely informational (nothing reads it
    back), added so the log doesn't read as "fetched: (none)" for a call
    that in fact already had the file in front of it the whole time; may
    be empty. `recommended_files` is Planner's own list of on-demand paths
    it judged Author will specifically need for this plan, WITHOUT having
    fetched them itself (see planner.py's "REFERENCE POINTERS" plan
    section) — distinct from fetched_files (which means someone actually
    read the file); may be empty. `body` is the raw non-XML narrative the
    agent produced.

    `key_facts` — short, durable statements a later call (this session or a
    resumed one) must have right without re-deriving them from `body`'s
    prose (e.g. "qtest case for case_n=1 removed — sqrt(abs(disc))=0 makes
    every wrong-classification formula collapse to the true answer").
    Added 2026-07-18 (see PROJECT_LOG.md) after a live test found Reviewer
    misremembering a prior round's own conclusion from its own free-text
    narrative — re-reading a paragraph and getting the conclusion wrong is
    a real failure mode; re-reading a short standalone bullet is a much
    smaller ask. Same "carried forward across ALL entries, not just this
    session" treatment as `recommended_files` — a fact like this is true
    of the question itself, not just of one sitting, so a much later
    editing session should see it too. Nothing populates
    this; may be empty.

    `issue_ref` — the GitHub issue this question's branch belongs to
    (e.g. "#46"), set ONCE, by the Concierge, at the entry that reserves
    or starts this branch (see agents/question_bank.py's
    reserve_editing_session_for_edit() and run_planned_pipeline's
    NEW-question stub commit). Added 2026-07-18 as part of the
    issue-linked-branch feature (see PROJECT_LOG.md) — every branch
    created from now on is required to belong to an issue, and this is
    how Planner (and, via a lookup tool, the Author) retrieves which
    one without re-deriving it from conversation. Same cross-session
    "true of the question, not just of one sitting" treatment as
    `key_facts`, but expected to be a single, stable value rather than a
    growing list — parse_issue_ref() returns the latest entry's. Empty
    for any question created before this feature, or edited without ever
    being re-linked to an issue (not retroactive — Michele's own call).

    `closes_on_merge` — whether THIS branch is the one that should carry
    "Closes #N" (vs. "Part of #N") once it has a PR — set once, at the
    same entry as `issue_ref`, by whichever code path decided the answer
    (see agents/planned_authoring.py's _execute_issue_action(): a
    CREATE_NEW issue with exactly one declared branch is True; every
    other case — multiple branches, or USE_EXISTING, where earlier
    branches may already exist against the same issue — is False, since
    putting "Closes #N" on more than one PR would auto-close the issue
    the moment the first one merges). Added 2026-07-19 after a live run
    found that the actual closing keyword was being written straight
    into a PR body by the caller and then silently destroyed the next
    time anything else updated that body (agents/question_bank.py's
    push_and_open_pr() does a full overwrite, not an append) — recording
    it here instead means push_and_open_pr() can derive and re-append the
    correct wording itself, on every call, regardless of what body the
    caller passes. See PROJECT_LOG.md, 2026-07-19.
    """
    sequence: int
    agent: str
    body: str
    fetched_files: list = field(default_factory=list)
    already_available: list = field(default_factory=list)
    recommended_files: list = field(default_factory=list)
    key_facts: list = field(default_factory=list)
    issue_ref: str = ""
    closes_on_merge: bool = False
    round_label: str = ""
    timestamp: str = ""
    # Per-input answer test ({input_name: answer_test}), Author's own judgment
    # (see agents/author_fields.py's ANSWERTEST). Added 2026-07-26
    # when the .xml became the single source of truth and the fields file (where
    # ANSWERTEST used to live) went away: ANSWERTEST is a fields-only signal, not
    # an XML element, so it rides here across the round boundary
    # instead — read back by parse_answertests() and shown in the rendered
    # fields-view (agents/question_fields_bridge.py). Michele's call — see the
    # PROJECT_LOG 2026-07-26 entry. May be empty (an edit of an existing question
    # derives it from the PRT instead).
    answertests: dict = field(default_factory=dict)


# The exact header line the fetched-files bullet list always sits under.
# parse_fetched_files() keys off this precise string, so format_entry()
# must emit it verbatim — they're deliberately kept next to each other.
_FETCHED_FILES_HEADER = "**Reference files fetched:**"

# Header for the separate, purely-informational "already had this, didn't
# re-fetch it" list (see MetadataEntry.already_available's docstring).
# Deliberately NOT read back by parse_fetched_files() — every path here was
# already recorded under _FETCHED_FILES_HEADER by whichever earlier entry
# fetched it first, so re-parsing it here would only ever produce
# duplicates, never new information.
_ALREADY_AVAILABLE_HEADER = "**Already available (fetched earlier this session, not re-fetched):**"

# Header for Planner's own "worth checking, though I haven't fetched it
# myself" list (see MetadataEntry.recommended_files's docstring).
# parse_recommended_files() keys off this precise string, same convention
# as _FETCHED_FILES_HEADER above.
_RECOMMENDED_FILES_HEADER = "**Reference files recommended by Planner:**"

# Header for the durable "don't re-derive this" list (see
# MetadataEntry.key_facts's docstring). parse_key_facts() keys off this
# precise string, same convention as the two headers above. Placed FIRST in
# format_entry() below, ahead of even the fetched-files bookkeeping — this
# is the one part of an entry meant to be readable as a standalone headline,
# both for the next agent call's prompt and for a human skimming the file.
_KEY_FACTS_HEADER = "**Key facts to carry forward:**"

# Header for the per-input answer tests (see MetadataEntry.answertests's
# docstring). Its bullets are "- <input> = <answer test>"; parse_answertests()
# reads them back latest-wins (a later Author round overriding an earlier one),
# unlike the union-style parsers above, since only the most recent judgment
# stands.
_ANSWERTESTS_HEADER = "**Answer tests (per input):**"

# Header for the single "which issue does this branch belong to" fact (see
# MetadataEntry.issue_ref's docstring). parse_issue_ref() keys off this
# precise string, same convention as the headers above. Placed even before
# KEY_FACTS in format_entry() below — this is the one line that identifies
# what the whole entry, and the branch itself, is FOR.
_ISSUE_HEADER = "**Issue:**"

# Header for the "does this branch's PR carry Closes #N" fact (see
# MetadataEntry.closes_on_merge's docstring). Only ever emitted when True —
# same "presence means yes, absence means no/unknown" convention as
# key_facts/recommended_files above, rather than writing out an explicit
# "no" every time. parse_closes_on_merge() keys off this precise string.
_CLOSES_ON_MERGE_HEADER = "**Closes on merge:**"

# Matches an entry's header line, e.g. "## Entry 3 — author · build round 2 (...)".
# Used by next_sequence() to find the highest sequence already recorded.
_ENTRY_HEADER = re.compile(r"^## Entry (\d+) —", re.MULTILINE)


def _fence_for(body: str) -> str:
    """
    Choose a code-fence long enough to safely wrap `body`, even if the body
    itself contains backtick runs (Reviewer findings sometimes quote XML
    inside their own markdown fences). CommonMark lets an outer fence of N
    backticks contain any run shorter than N — so we use one backtick more
    than the longest run found inside. Same "wrap it to be safe" instinct
    as the CDATA rule in the Author prompt.
    """
    longest = 0
    for run in re.findall(r"`+", body):
        longest = max(longest, len(run))
    return "`" * max(3, longest + 1)


def format_entry(entry: MetadataEntry) -> str:
    """Render one MetadataEntry as the Markdown block that gets appended to the file."""
    timestamp = entry.timestamp or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    heading = f"## Entry {entry.sequence} — {entry.agent}"
    if entry.round_label:
        heading += f" · {entry.round_label}"
    heading += f" ({timestamp})"

    lines = [heading, ""]
    if entry.issue_ref:
        lines.append(_ISSUE_HEADER)
        lines.append(f"- {entry.issue_ref}")
        lines.append("")
        if entry.closes_on_merge:
            lines.append(_CLOSES_ON_MERGE_HEADER)
            lines.append("- yes")
            lines.append("")
    if entry.key_facts:
        lines.append(_KEY_FACTS_HEADER)
        lines.extend(f"- {fact}" for fact in entry.key_facts)
        lines.append("")
    if entry.answertests:
        lines.append(_ANSWERTESTS_HEADER)
        lines.extend(f"- {name} = {test}" for name, test in entry.answertests.items())
        lines.append("")

    lines.append(_FETCHED_FILES_HEADER)
    if entry.fetched_files:
        lines.extend(f"- {path}" for path in entry.fetched_files)
    else:
        lines.append("- (none)")
    lines.append("")

    if entry.already_available:
        lines.append(_ALREADY_AVAILABLE_HEADER)
        lines.extend(f"- {path}" for path in entry.already_available)
        lines.append("")

    if entry.recommended_files:
        lines.append(_RECOMMENDED_FILES_HEADER)
        lines.extend(f"- {path}" for path in entry.recommended_files)
        lines.append("")

    body = entry.body.strip()
    if body:
        # Fence the narrative so nothing inside it (a stray "## Entry", a
        # "**Reference files fetched:**" line quoted by an agent, etc.) can
        # be mistaken for real structure when the file is parsed later.
        fence = _fence_for(body)
        lines.append(f"{fence}text")
        lines.append(body)
        lines.append(fence)
    else:
        lines.append("_(no non-XML output for this entry)_")

    lines.append("")
    return "\n".join(lines)


def new_metadata_file(relative_path: str) -> str:
    """
    The initial content of a brand-new metadata file — just a title and a
    short explanation of what the file is. Entries get appended below this
    by append_entry(). Created by the Concierge agent at the same moment it
    creates the empty XML file (see the Stage 4/5 design).
    """
    return (
        f"# Metadata — {relative_path}\n"
        f"\n"
        f"Running record of every agent (and user) action on this question that\n"
        f"isn't the XML itself: the reasoning, findings, improvement notes, and\n"
        f"reference lookups behind each change. Entries are appended in order,\n"
        f"newest at the bottom. The XML changes themselves are recorded by git —\n"
        f"this file holds the substance and meaning behind them, not the diffs.\n"
    )


def append_entry(existing_metadata: str, entry: MetadataEntry) -> str:
    """
    Return `existing_metadata` with `entry` appended as a new block. Never
    mutates or rewrites what's already there — metadata is strictly
    append-only, so the full history is always preserved.
    """
    formatted = format_entry(entry)
    if existing_metadata.strip():
        return existing_metadata.rstrip() + "\n\n" + formatted + "\n"
    return formatted + "\n"


def next_sequence(metadata_text: str) -> int:
    """
    The sequence number the next appended entry should use: one past the
    highest already present, or 1 for a file with no entries yet. Lets the
    orchestration layer number entries correctly even though each agent
    call is stateless and re-reads the file fresh.
    """
    sequences = [int(match) for match in _ENTRY_HEADER.findall(metadata_text)]
    return max(sequences) + 1 if sequences else 1


def entries_since(metadata_text: str, baseline_sequence: int) -> str:
    """
    Just the entries with sequence >= baseline_sequence, as their own
    Markdown text — used to feed an agent only the CURRENT session's
    history as working context, not the question's full cross-session
    history all the way back to its creation.

    WHY SCOPED TO ONE SESSION, NOT THE WHOLE FILE:
    Michele's own call: a question that's been merged and re-opened for
    editing many times could accumulate a metadata file large enough that
    feeding the whole thing into every prompt would add real, growing cost
    without a clear benefit — what an agent actually needs to act correctly
    is what happened so far IN THIS SESSION (the latest instructions to it,
    what was just decided). Feeding the full history back further is a
    real, deliberately deferred idea, not rejected — logged here rather
    than built, in case a future need (e.g. a question with a long,
    relevant design history) makes it worth reconsidering.

    `baseline_sequence` is normally computed by
    agents/question_bank.py's session_baseline_sequence() — the sequence
    number that was already next-in-line at the point this session's
    branch forked from main, so entries before it belong to earlier,
    already-merged sessions.
    """
    blocks = []
    current_block = []
    current_sequence = None

    for line in metadata_text.splitlines():
        header_match = _ENTRY_HEADER.match(line)
        if header_match:
            if current_sequence is not None and current_sequence >= baseline_sequence:
                blocks.append("\n".join(current_block).rstrip())
            current_sequence = int(header_match.group(1))
            current_block = [line]
        elif current_sequence is not None:
            current_block.append(line)

    if current_sequence is not None and current_sequence >= baseline_sequence:
        blocks.append("\n".join(current_block).rstrip())

    return "\n\n".join(blocks)


def _parse_bullet_section(metadata_text: str, header: str) -> list:
    """
    The union of every path listed under `header` across ALL entries so
    far, in first-seen order, deduplicated — read straight from the
    metadata rather than from any in-memory object, so it survives across
    separate sessions. Shared by parse_fetched_files() and
    parse_recommended_files() below, which only differ in which header
    they key off.

    Deliberately fence-aware: a header line or a "- path" bullet appearing
    INSIDE an agent's fenced narrative body is ignored, so only the real
    structured lists are read.
    """
    result = []
    in_fence = False
    collecting = False

    for line in metadata_text.splitlines():
        stripped = line.strip()

        # A fence line (``` optionally followed by a language tag) toggles
        # whether we're inside an agent's narrative body, which must be
        # skipped entirely for parsing purposes.
        if stripped.startswith("```"):
            in_fence = not in_fence
            collecting = False
            continue
        if in_fence:
            continue

        if stripped == header:
            collecting = True
            continue

        if collecting:
            if stripped.startswith("- "):
                item = stripped[2:].strip()
                if item and item != "(none)" and item not in result:
                    result.append(item)
            else:
                # First non-bullet line ends this entry's list.
                collecting = False

    return result


def parse_fetched_files(metadata_text: str) -> list:
    """
    Every reference file fetched across ALL entries so far — see
    _parse_bullet_section(). This is what lets a later edit session know
    what earlier agents already looked up, without re-fetching. This is
    the machine-read half of the file; everything else here is for humans.
    """
    return _parse_bullet_section(metadata_text, _FETCHED_FILES_HEADER)


def parse_recommended_files(metadata_text: str) -> list:
    """
    Every reference file Planner has recommended (without necessarily
    having fetched it itself) across ALL entries so far — see
    _parse_bullet_section() and MetadataEntry.recommended_files's
    docstring. Lets a later Author call — in this session or a
    resumed later one — know what Planner flagged as relevant, the same
    way parse_fetched_files() carries forward actual fetches.
    """
    return _parse_bullet_section(metadata_text, _RECOMMENDED_FILES_HEADER)


def parse_key_facts(metadata_text: str) -> list:
    """
    Every durable "carry this forward" fact recorded across ALL entries so
    far — see _parse_bullet_section() and MetadataEntry.key_facts's
    docstring. Cross-entry union, same as parse_fetched_files()/
    parse_recommended_files(): a fact recorded three sessions ago is still
    a fact about this question today, not something that expires with the
    session that recorded it.
    """
    return _parse_bullet_section(metadata_text, _KEY_FACTS_HEADER)


def parse_answertests(metadata_text: str) -> dict:
    """
    The per-input answer tests recorded across all entries, as
    {input_name: answer_test}, LATEST-wins — a later Author round's judgment
    overrides an earlier one (unlike the union-style parsers above, which keep
    the first). See MetadataEntry.answertests's docstring for why this rides in
    the metadata rather than the (now-gone) fields file. Fence-aware, same as
    _parse_bullet_section().
    """
    result = {}
    in_fence = False
    collecting = False
    for line in metadata_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            collecting = False
            continue
        if in_fence:
            continue
        if stripped == _ANSWERTESTS_HEADER:
            collecting = True
            continue
        if collecting:
            if stripped.startswith("- ") and "=" in stripped:
                name, test = stripped[2:].split("=", 1)
                result[name.strip()] = test.strip()
            else:
                collecting = False
    return result


def _split_entries(metadata_text: str) -> list:
    """Each entry's own text, in file order."""
    starts = [match.start() for match in _ENTRY_HEADER.finditer(metadata_text)] or [0]
    return [metadata_text[start:end] for start, end in zip(starts, starts[1:] + [len(metadata_text)])]


def _latest_issue_entry(metadata_text: str) -> str:
    """
    The text of the LAST entry that records an issue — the current branch's.
    The metadata file outlives a branch (it is merged with the question), so
    an edit's file still holds the issue that created the question; reading
    the first one made edit PRs close that old issue instead of their own
    (live 2026-10-09: "Closes #84" for #104, "Closes #88" for #105).
    """
    for entry in reversed(_split_entries(metadata_text)):
        if _parse_bullet_section(entry, _ISSUE_HEADER):
            return entry
    return ""


_FENCED_BODY = re.compile(r"^(`{3,})text\n(.*?)\n\1$", re.MULTILINE | re.DOTALL)


def latest_entry_body(metadata_text: str, agent: str, round_label: str) -> str:
    """The narrative body of the last entry by `agent` with `round_label`, or "" if there is none."""
    heading = f"— {agent} · {round_label} ("
    for entry in reversed(_split_entries(metadata_text)):
        if heading in entry.split("\n", 1)[0]:
            match = _FENCED_BODY.search(entry)
            return match.group(2) if match else ""
    return ""


def latest_entry_recommended_files(metadata_text: str, agent: str, round_label: str) -> list:
    """The recommended files of the last entry by `agent` with `round_label`, or [] if there is none."""
    heading = f"— {agent} · {round_label} ("
    for entry in reversed(_split_entries(metadata_text)):
        if heading in entry.split("\n", 1)[0]:
            return _parse_bullet_section(entry, _RECOMMENDED_FILES_HEADER)
    return []


def parse_issue_ref(metadata_text: str) -> str:
    """
    The GitHub issue this question's branch belongs to (e.g. "#46"), or ""
    if none is recorded — see MetadataEntry.issue_ref's docstring. Set once
    per branch, at the entry that reserved or started it; the latest such
    entry is this branch's (see _latest_issue_entry).
    """
    found = _parse_bullet_section(_latest_issue_entry(metadata_text), _ISSUE_HEADER)
    return found[0] if found else ""


def parse_closes_on_merge(metadata_text: str) -> bool:
    """
    Whether this branch's PR should carry "Closes #N" rather than "Part of
    #N" — see MetadataEntry.closes_on_merge's docstring. Recorded in the
    same entry as the issue, so it is read from that entry only: an older
    branch's "yes" must not leak into this one. Presence of the header
    (emitted only when True — see format_entry()) means yes.
    """
    return bool(_parse_bullet_section(_latest_issue_entry(metadata_text), _CLOSES_ON_MERGE_HEADER))
