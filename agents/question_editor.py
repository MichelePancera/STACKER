"""
Asking Author to propose a change to a question's FIELDS (see
agents/author_fields.py) — a brand-new question, or a change to an
existing draft's fields — letting Author itself choose HOW to express that
change: either a targeted diff, or a complete rewrite. Never XML: the
"existing content" and "full question" this module talks about are both
the fields-text representation, exactly like every other Author-facing
surface since the Author/Reviewer role reshape (2026-07-17).

WHAT THIS DOES:
A single prompt covers every case: writing a question from scratch (no
existing content), a small fix to an existing question, or a substantial
rewrite of one. Author decides which of two response formats to use,
based on roughly how much of the question is actually changing — see
UNIFIED_CHANGE_INSTRUCTIONS_TEMPLATE below — and parse_proposed_change()
sniffs which one it actually used from the shape of the response.

WHY THE FORMAT IS CHOSEN PER-CALL, NOT FIXED BY THE ORCHESTRATION LAYER:
This module previously had two separate paths: agents/author.py's
write_question()/revise_question() (always a complete rewrite) for a
brand-new question, and this module's own propose_question_edits()
(always a diff) for editing an existing one — chosen by whether any
existing content existed at all, not by how much was actually changing.
That split had a real cost problem, worked out together with Michele (see
PROJECT_LOG.md, "diff vs. full rewrite cost crossover"): a diff only saves
tokens when the changed region is small relative to the whole document —
Author has to write out BOTH the old text being replaced AND the new text
replacing it, so past roughly the halfway point, a diff can cost as much
as, or more than, just rewriting the whole document once. The actual new
content being written is unavoidable either way, so what the two formats
really trade off is: a diff pays for reproducing what's being REPLACED
(old_string); a full rewrite pays for reproducing what ISN'T changing
(everything else). Whichever of those is smaller is cheaper — which is
exactly "does the changed region amount to more or less than about half
the document." Only Author, deciding what to actually change, can judge
that in the moment — so it's asked to choose, not told.

WHY {old_string, new_string} JSON FOR THE DIFF FORMAT, NOT A UNIFIED DIFF:
Unchanged from before: a traditional line-number-based diff depends on
line numbers staying correct — a model that gets one wrong produces a
patch that fails to apply, or worse, applies in the wrong place, silently.
Exact-substring matching fails loudly and specifically instead: the
snippet either exists uniquely in the document, or it doesn't. Same
approach Claude Code's own file-editing tool uses; a position/line-number
based scheme was considered and specifically rejected for this same
reason during this same design conversation.

WHY THIS USES THE AUTHOR'S OWN SYSTEM PROMPT UNCHANGED:
The same STACK/Maxima knowledge is needed to propose a correct change as
to write a question from scratch, so this sends exactly what
agents/author.py builds — byte-identical every call in a session, which is
what keeps it a prompt-cache hit rather than a rewrite.

WHY THE REFERENCE MATERIAL RIDES AS A SECOND SYSTEM BLOCK, NOT IN THE USER
MESSAGE (2026-08-10): `already_fetched` (the Retriever's pasted cheat-sheets
plus the session's reference-cache preamble) used to be prepended to the
user message. Measured on the 08-01 sittings, that made consecutive build
rounds share almost nothing: each round's message = [sheets][fields]
[feedback] as one blob, ~90% identical to the previous round's but not
byte-identical, so the whole ~27k tokens was re-written to cache every
round and only the system prompt ever cache-read (0.9x read:write — the
Author was writing more cache than it ever read back). As the system
prompt's tail block (see agents/backend.py's _build_system_param), the
stable material is byte-identical across retry rounds and cache-reads,
while the genuinely-varying part (fields, instruction, feedback) stays in
the user message. Since 2026-10-21 a FIX-mode re-pick of sheets no longer
busts the tail either: round 1's sheets stay, and the new ones ride in the
retry message (agents/authoring_loop.py).
"""

import json
import re
from dataclasses import dataclass, field

from agents.author import build_author_system_prompt, author_tools
from agents.backend import AgentBackend, AgentResponse, _strip_markdown_code_fence
from agents.edit_apply import Edit


# Sent with every Author round. Compressed 2026-10-02 with the Author's
# system prompt (cleanup review C7). The rules on the two reply forms (the
# whole fields or a diff) moved to the Author's own instructions on
# 2026-10-21, word for word (definitions/agents/author/6_reply.md): there a
# person sees and edits them on the Agents page, the cap measures them, and
# they are cached with the rest of the instructions. The last line here
# points at them, where the reply is written.
UNIFIED_CHANGE_INSTRUCTIONS_TEMPLATE = """Topic: {topic}

{existing_content_section}

Task:
{instruction}
{retry_feedback_section}
Reply in one of the two forms your instructions' Reply part gives.
"""


def author_message(topic: str, existing_fields: str, instruction: str, retry_feedback: str = None) -> str:
    """
    The message one Author round gets: the plan, the fields so far, the task
    and what the last attempt failed. The app's build sends it (below), and the
    conductor hands the same text to the Author in the person's CLI
    (agents/conductor.py), so the two say the same thing.
    """
    existing_content_section = (
        f"Existing fields:\n{existing_fields}"
        if existing_fields.strip()
        else "Existing fields: none (a new question)."
    )
    retry_feedback_section = (
        f"\nYour previous attempt failed this check (found by running it, not a guess):\n{retry_feedback}\n"
        if retry_feedback else ""
    )
    return UNIFIED_CHANGE_INSTRUCTIONS_TEMPLATE.format(
        topic=topic,
        existing_content_section=existing_content_section,
        instruction=instruction,
        retry_feedback_section=retry_feedback_section,
    )


def propose_question_change(
    backend: AgentBackend,
    topic: str,
    existing_fields: str,
    instruction: str,
    retry_feedback: str = None,
    already_fetched: str = "",
    bank_root: str = None,
    ask_docs=None,
    try_maxima=None,
) -> AgentResponse:
    """
    Ask Author to propose a change implementing `instruction` — a
    brand-new question if `existing_fields` is empty, otherwise a change to
    it — letting Author itself choose the diff or full-fields response
    format (see module docstring). `retry_feedback`, if given, describes a
    specific, concrete problem with a previous attempt (edits that failed
    to apply, or a STACK-API failure after applying) — same "tell it
    exactly what went wrong" philosophy used throughout this project.

    `already_fetched` — see agents/author.py's write_question() docstring.

    `bank_root` — see agents/author.py's _tool_executor() docstring; the
    bank this editing session's branch actually lives in, so an on-demand
    read_issue tool call resolves against the right bank's issue numbering.

    `ask_docs` — the reference desk's answer (agents/docs_reader.py), with the
    docs_reader tool on: the Author gets ask_docs in read_reference_file's place.

    `try_maxima` — (question variables, expression) -> the engine's values, with the maxima_eval tool on.
    """
    system_prompt = build_author_system_prompt(bank_root)
    user_message = author_message(topic, existing_fields, instruction, retry_feedback)
    tools, executor = author_tools(bank_root, ask_docs, try_maxima)
    return backend.generate(
        system_prompt=system_prompt,
        system_prompt_tail=already_fetched or None,
        user_message=user_message,
        tools=tools,
        tool_executor=executor,
        agent_label="author",
    )


def parse_edit_response(text: str) -> list:
    """
    Parse a bare JSON array (the DIFF format above) into a list of Edit
    objects. Raises ValueError with a clear, specific message if the text
    isn't valid JSON, isn't a list, or an item is missing a required key —
    the caller (agents/authoring_loop.py) treats this exactly like any
    other failed round: catch it, build retry feedback from the message,
    try again, within the same bounded round budget every other loop in
    this project uses.
    """
    parsed = json.loads(text)
    if not isinstance(parsed, list):
        raise ValueError(f"Response must be a JSON array, got {type(parsed).__name__}.")

    edits = []
    for i, item in enumerate(parsed):
        if not isinstance(item, dict) or "old_string" not in item or "new_string" not in item:
            raise ValueError(
                f"Item {i} must be an object with 'old_string' and 'new_string' keys, got: {item!r}"
            )
        edits.append(Edit(old_string=item["old_string"], new_string=item["new_string"]))
    return edits


_DEVIATIONS_MARKER = re.compile(r"\bDEVIATIONS:\s*")


@dataclass
class ProposedChange:
    """
    Author's proposed change, in whichever format it chose (see
    UNIFIED_CHANGE_INSTRUCTIONS_TEMPLATE) — exactly one of `edits` /
    `full_fields` is meaningful, matching `format`. `full_fields`, despite
    the name, is never XML — it's the flat fields-text format (see
    agents/author_fields.py), same as `edits`' old_string/new_string
    targets.
    """
    format: str  # "diff" or "full"
    edits: list = field(default_factory=list)   # only set when format == "diff"
    full_fields: str = ""                        # only set when format == "full"
    deviations: str = ""


_LABEL_START = re.compile(r"^[A-Z][A-Z0-9_]*(?: [A-Za-z0-9_]+)?:")
# A leading "DIFF:" / "FULL:" (or "DIFF FORMAT:"): the format's name, not content.
_FORMAT_NAME_LABEL = re.compile(r"^(?:DIFF|FULL)(?: FORMAT)?:\s*", re.IGNORECASE)


def human_readable_part_of_change(text: str) -> str:
    """
    The part of an Author reply written for a person to read — its
    DEVIATIONS note — rather than for the pipeline to apply. Returns "" when
    the reply is a plain diff/rewrite with nothing to say, and the text
    unchanged when it isn't a proposed change at all (so a caller can't
    accidentally swallow some future kind of Author reply).

    EXISTS FOR ui/app.py, AND WHY IT RETURNS TEXT RATHER THAN A BOOLEAN:
    Every Author reply is machine output — a JSON diff or a full fields
    block, never prose — and the UI rendered each one as a chat bubble
    (pre-reshape, up to 25,474 characters of raw XML at a time; the same
    concern applies to a full fields block, just shorter). Michele's own
    words (2026-07-16): "The full xml (or the diffs) is visible in the ui
    and i do not want to see that."

    But hiding Author's replies wholesale would be wrong for the same
    reason it was wrong for Planner (see
    the retired strip_planner_decision had for Planner): 6 of those 40
    carry a DEVIATIONS section, which is Author telling the user where it
    departed from the plan — including departures it marks NON-NEGOTIABLE.
    That's some of the most important text in the whole transcript, and a
    blunt "hide Author" would have silently deleted exactly the warnings
    worth reading. The diff/XML goes; the note stays.

    The DEVIATIONS label is kept in the returned text: without it the note
    reads as an unexplained complaint about the plan rather than a flagged
    deviation from it.
    """
    stripped = _strip_markdown_code_fence(text).strip()
    if not (stripped.startswith("[") or _LABEL_START.match(stripped)):
        return text
    match = _DEVIATIONS_MARKER.search(stripped)
    if not match:
        return ""
    note = stripped[match.end():].strip()
    return f"**DEVIATIONS from the plan:**\n\n{note}" if note else ""


def parse_proposed_change(text: str) -> ProposedChange:
    """
    Sniff which format Author actually used and parse accordingly, rather
    than the caller having committed to one format before generation (see
    module docstring for why the choice happens per-call). A DEVIATIONS
    section, if present, always comes last (see the template above) and is
    split off first, the same convention agents/author.py's
    _split_deviations() uses for the free-form write/revise path.

    Raises ValueError (same as parse_edit_response()) if the response is
    neither a parseable diff array nor something that looks like a fields
    block — the caller treats this like any other failed round and retries
    with specific feedback.
    """
    stripped = _strip_markdown_code_fence(text).strip()

    deviations = ""
    match = _DEVIATIONS_MARKER.search(stripped)
    if match:
        deviations = stripped[match.end():].strip()
        stripped = stripped[:match.start()].strip()

    # The Author once echoed the format's name as a label ("DIFF: [...]",
    # live 2026-10-02), which then read as a broken fields block.
    stripped = _FORMAT_NAME_LABEL.sub("", stripped, count=1)

    if stripped.startswith("["):
        try:
            edits = parse_edit_response(stripped)
        except json.JSONDecodeError as e:
            raise ValueError(f"Response looked like a diff but was not valid JSON: {e}")
        return ProposedChange(format="diff", edits=edits, deviations=deviations)

    if _LABEL_START.match(stripped):
        return ProposedChange(format="full", full_fields=stripped, deviations=deviations)

    raise ValueError(
        f"Response was neither a diff (starting with '[') nor a full fields block "
        f"(starting with a 'LABEL:' header, e.g. 'QUESTIONTEXT:'): {stripped[:80]!r}"
    )
