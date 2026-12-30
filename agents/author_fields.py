"""
The structured-fields format the Author writes instead of raw XML — see
PROJECT_LOG.md, "Designed two large changes: Planner-owned agent
enable/disable, and the Author/Reviewer role reshape" (2026-07-17) for the
original design, and "Retired the Reviewer; the Author owns the whole
question" (2026-07-31) for the shape it has now.

WHAT THIS IS:
The Author's output is a flat "LABEL:\n...content..." text block — never
XML. PRT and QTEST sections hold `prt_spec`/`qtest_spec` — as of
2026-07-22, this is NOT literal XML either (see agents/prt_qtest_format.py
for the full reasoning and the compact format itself): it's the same kind
of judgment-only spec text the rest of this format already uses, expanded
into real `<prt>...</prt>`/`<qtest>...</qtest>` XML deterministically by
agents/question_assembler.py's assemble_xml() (via
agents/prt_qtest_format.py's expand_prt_qtest_spec()), not by an LLM.
agents/question_assembler.py is the only thing that ever turns the whole
document into a complete STACK question XML document — deterministically,
end to end, never by asking an LLM to write XML syntax for anything,
including the PRT/QTEST content (that boundary moved 2026-07-22; see
agents/prt_qtest_format.py's own module docstring for what changed and
why).

ONE AGENT FILLS ALL OF IT IN (2026-07-31):
Between 2026-07-18 and 2026-07-31 this format was filled in by two agents
and a code path: the Author wrote the content fields plus one
`ANSWERTEST:` per input, a deterministic build_trivial_prt_qtest_text()
stapled on a placeholder PRT/qtest so the draft could get past the
render/parse gate, and the Reviewer replaced that placeholder with real
authorship. All three of those seams are gone — the Author now writes
`PRT`/`QTEST` sections itself, as real content from the first attempt.
`InputSpec.answertest` survives the change but means something narrower
now; see its own docstring.

WHY WRAPPED TEXT, NOT JSON OR NESTED STRUCTURE:
This format has to stay diffable via agents/edit_apply.py's exact-substring
{old_string, new_string} mechanism, unchanged — so it needs to be one flat,
human/LLM-writable text block a diff can target directly, not a nested
structure a diff would have to reach inside of. It reuses
agents/text_sections.py's header-splitting, so this format costs no new
parsing risk.

WHY PARSING IS THE LOAD-BEARING DIRECTION, NOT FORMATTING:
The fields text a diff is applied against always holds whatever raw text
the Author actually produced, verbatim — never a reformatted/round-tripped
version. format_author_fields() below exists for tests and fixtures, not
for the real pipeline: nothing in agents/retrieved_authoring.py or
agents/authoring_loop.py ever formats an AuthorFields back to text, only
parses text into one to hand to the assembler.
"""

import re
from dataclasses import dataclass, field

from agents.definitions import default_part_text
from agents.moodle_import_defaults import INPUT_DEFAULTS
from agents.question_settings import parse_settings
from agents.text_sections import iter_top_level_blocks

# The worked example the Author reads, kept as its own part of the Author's
# instructions since 2026-10-15 (definitions/agents/author/, "Worked example"),
# so a person can read and change it on the Agents page. This is the app's
# own text, which the tests and fixtures use; check_worked_example() below
# guards a person's copy.
FIELDS_FORMAT_EXAMPLE = default_part_text("author", "Worked example") + "\n"


def check_worked_example(text: str) -> None:
    """
    A person's copy of the worked example (agents/definitions.py, save_my_part)
    must still be a question the app can read and assemble, or the Author
    would learn the format from a broken one. ValueError says what's wrong.
    """
    from agents.question_fields_bridge import apply_fields_to_xml  # it imports this module
    apply_fields_to_xml("", text, "Worked example")


@dataclass
class InputSpec:
    """
    One question input — a `[[input:NAME]]` slot. `options` holds only
    NON-DEFAULT keys (boxsize, forbidwords, showvalidation, strictsyntax,
    the options block for radio/checkbox/dropdown, ...), lower-cased —
    same "omit what STACK defaults" philosophy the pre-reshape Author
    prompt already used for raw XML, carried into the fields format.

    `answertest` — optional, AlgEquiv when absent (2026-10-02); no longer the
    grading decision it was between 2026-07-18 and 2026-07-31. Real
    grading lives in this input's own PRT, whose nodes use any answer test
    since 2026-10-19 (issue #24), so the Author leaves this at `AlgEquiv` and
    the only thing it still drives is agents/question_assembler.py's
    `forbidfloat` default, together with the tests of the nodes that grade
    this input — i.e.
    how STACK VALIDATES what was typed, not how it is marked. Kept as a
    real field rather than removed because it is what a question's
    existing XML round-trips back through (see
    agents/question_fields_bridge.py) and because an input that must
    accept a decimal still needs the distinction.
    """
    name: str
    type: str
    tans: str
    answertest: str = ""
    options: dict = field(default_factory=dict)


@dataclass
class AuthorFields:
    """
    The Author's full structured output — everything
    agents/question_assembler.py needs to build one complete STACK question
    XML document. `prt_spec`/`qtest_spec` hold the compact PRT/QTEST spec
    text (see agents/prt_qtest_format.py) — concatenated, own headers
    ('PRT <name>:', 'QTEST <n>:') included, in the order they appeared if a
    question has more than one PRT/qtest block. No field on this dataclass
    is ever literal XML syntax — that only exists once
    agents/question_assembler.py assembles the final document.
    """
    question_text: str
    question_variables: str
    general_feedback: str
    question_note: str
    inputs: list = field(default_factory=list)  # list[InputSpec]
    prt_spec: str = ""
    qtest_spec: str = ""
    deviations: str = ""
    penalty: str = ""  # the question's own penalty; "" = keep what it has (0 for a new question)
    settings: str = ""  # the question-wide settings to set (agents/question_settings.py); what it leaves out stays


_KNOWN_SINGLE_LABELS = {
    "QUESTIONTEXT": "question_text",
    "QUESTIONVARIABLES": "question_variables",
    "GENERALFEEDBACK": "general_feedback",
    "QUESTIONNOTE": "question_note",
    "PENALTY": "penalty",
    "SETTINGS": "settings",
}

_OPTION_LINE = re.compile(r"^([A-Z][A-Z0-9_]*):\s*(.*)$")

# This format's own genuine top-level keywords — a PRT/QTEST section's own
# compact spec body (agents/prt_qtest_format.py, 2026-07-22) uses the exact
# same 'KEY:'/'KEY <n>:' line shape for ITS OWN nested structure ('NODE 0:',
# 'FEEDBACKVARIABLES:', ...), so parsing must only treat one of THESE
# keywords as a new top-level boundary — see
# agents/text_sections.py's iter_top_level_blocks() for why plain,
# keyword-agnostic splitting would mistake a nested 'NODE 0:' for a sibling
# of QUESTIONTEXT/PRT/QTEST/... and split that PRT's body apart mid-way.
_TOP_LEVEL_KEYWORDS = {"QUESTIONTEXT", "QUESTIONVARIABLES", "GENERALFEEDBACK", "QUESTIONNOTE", "PENALTY", "SETTINGS", "INPUT", "PRT", "QTEST", "DEVIATIONS"}


# The input elements STACK reads (its own export's list), plus the
# misspelling the assembler maps to allowwords; anything else is refused.
_INPUT_OPTION_KEYS = {key for key, _ in INPUT_DEFAULTS} | {"allowedwords"}


def _parse_input_block(name: str, body: str, known_keys_only: bool = True) -> InputSpec:
    """Parse one INPUT block's body — 'KEY: value' lines, one per line. An unknown key is refused unless known_keys_only is False."""
    type_value = None
    tans_value = None
    answertest_value = None
    options = {}
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _OPTION_LINE.match(line)
        if not match:
            raise ValueError(
                f"Could not parse a line in 'INPUT {name}': {line!r} — expected 'KEY: value'."
            )
        key, value = match.group(1), match.group(2).strip()
        if key == "TYPE":
            type_value = value
        elif key == "TANS":
            tans_value = value
        elif key == "ANSWERTEST":
            answertest_value = value
        elif key.lower() in _INPUT_OPTION_KEYS or not known_keys_only:
            options[key.lower()] = value
        else:
            # An invented key used to pass through as an element STACK
            # ignores: in the 2026-10-12 round 'VALIDATOR:' shipped a
            # validator that never runs and 'ALLOWEMPTY:' stuck a build.
            raise ValueError(
                f"'INPUT {name}' has an unknown key {key}:. STACK inputs only take "
                f"TYPE, TANS, {', '.join(k.upper() for k in sorted(_INPUT_OPTION_KEYS - {'allowedwords'}))}. "
                f"Extra options go comma-separated in OPTIONS:, e.g. 'OPTIONS: allowempty, validator:fn'."
            )
    # ANSWERTEST is optional since 2026-10-02: the grading test lives on the
    # PRT's nodes, so the Author's prompt no longer asks for it (cleanup
    # review C7).
    if answertest_value is None:
        answertest_value = "AlgEquiv"
    if type_value is None or tans_value is None:
        missing = [n for n, v in (("TYPE", type_value), ("TANS", tans_value)) if v is None]
        raise ValueError(f"'INPUT {name}' is missing required field(s): {', '.join(missing)}.")
    return InputSpec(name=name, type=type_value, tans=tans_value, answertest=answertest_value, options=options)


def parse_author_fields(text: str, known_keys_only: bool = True, needs_input: bool = True) -> AuthorFields:
    """
    Parse the Author's flat fields-text response into an
    AuthorFields. Raises ValueError with a specific, actionable message on
    anything malformed — same failure contract as
    agents/question_editor.py's parse_edit_response()/parse_proposed_change()
    — so the existing retry-with-feedback loops need no new error-handling
    shape: the message becomes next round's retry_feedback verbatim.

    `known_keys_only=False` reads a question already in the bank: one that
    holds an invented input element must still open, to be fixed.
    `needs_input=False` reads one with nothing to answer (STACK's "information items": only text, 2026-12-29).
    """
    # A penalty is one number, often written on the label's own line: read strictly, "PENALTY: 0.1" stayed in the question
    # note above it, where the teacher read it (Quick on Sonnet 5.6, 2026-12-30).
    blocks = list(iter_top_level_blocks(text, _TOP_LEVEL_KEYWORDS, inline_ok={"PENALTY"}))
    if not blocks:
        raise ValueError(
            "Response did not contain any recognized 'LABEL:' section headers — "
            "expected at least QUESTIONTEXT:, QUESTIONVARIABLES:, and one INPUT block."
        )

    values = {}
    inputs_by_name = {}
    input_order = []
    prt_parts = []
    qtest_parts = []
    deviations = ""

    for label, body in blocks:
        if label in _KNOWN_SINGLE_LABELS:
            values[_KNOWN_SINGLE_LABELS[label]] = body
            continue
        if label == "DEVIATIONS":
            deviations = body
            continue

        keyword = label.split(" ", 1)[0]
        if keyword == "INPUT":
            name = label[len("INPUT"):].strip()
            if not name:
                raise ValueError("An 'INPUT' section is missing its input name (e.g. 'INPUT ans1:').")
            if name in inputs_by_name:
                raise ValueError(f"'INPUT {name}' appears more than once — each input name must be unique.")
            inputs_by_name[name] = _parse_input_block(name, body, known_keys_only)
            input_order.append(name)
        elif keyword == "PRT":
            # The header is re-embedded (not just the body) because a
            # question can have more than one PRT: prt_spec/qtest_spec are
            # single concatenated strings (see AuthorFields' own docstring),
            # so the name each block belongs to has to survive inside that
            # text itself for agents/prt_qtest_format.py's
            # expand_prt_qtest_spec() to split them back apart later.
            prt_parts.append(f"{label}:\n{body}")
        elif keyword == "QTEST":
            qtest_parts.append(f"{label}:\n{body}")
        else:
            raise ValueError(
                f"Unrecognized section header '{label}:' — expected one of QUESTIONTEXT, "
                f"QUESTIONVARIABLES, GENERALFEEDBACK, QUESTIONNOTE, PENALTY, SETTINGS, INPUT <name>, PRT <name>, "
                f"QTEST <n>, or DEVIATIONS."
            )

    missing_required = [
        header for header, key in _KNOWN_SINGLE_LABELS.items()
        if key in ("question_text", "question_variables") and key not in values
    ]
    if missing_required:
        raise ValueError(f"Response is missing required section(s): {', '.join(missing_required)}.")
    if needs_input and not inputs_by_name:
        raise ValueError("Response has no INPUT section — every question needs at least one input.")
    if known_keys_only:
        parse_settings(values.get("settings", ""))  # an unknown setting is said now, not by STACK refusing the question

    return AuthorFields(
        question_text=values.get("question_text", ""),
        question_variables=values.get("question_variables", ""),
        general_feedback=values.get("general_feedback", ""),
        question_note=values.get("question_note", ""),
        inputs=[inputs_by_name[name] for name in input_order],
        prt_spec="\n\n".join(prt_parts),
        qtest_spec="\n\n".join(qtest_parts),
        deviations=deviations,
        penalty=values.get("penalty", "").strip(),
        settings=values.get("settings", "").strip(),
    )


def whole_again(reply: str, before: str) -> str:
    """
    A reply holding only the sections it changed, made whole with the rest of the question as it was. A reply without the question's
    text or variables can't mean to delete them, as a missing PRT may. It was taken as the question itself, and every edit
    after it was made to that half: a change went on for four minutes with no way to pass (evals T17, 2026-12-30).
    """
    new, old = ([(label, body) for label, body in iter_top_level_blocks(text or "", _TOP_LEVEL_KEYWORDS, inline_ok={"PENALTY"})
                 if label != "DEVIATIONS"] for text in (reply, before))
    needed = {"QUESTIONTEXT", "QUESTIONVARIABLES"}
    named, there = {label for label, _ in new}, {label for label, _ in old}
    if not new or needed <= named or not needed <= there:
        return reply
    replaced = dict(new)
    parts = [(label, replaced.get(label, body)) for label, body in old] + [(label, body) for label, body in new if label not in there]
    return "\n\n".join(f"{label}:\n{body}" for label, body in parts)


def format_author_fields(fields: AuthorFields) -> str:
    """
    Render an AuthorFields back into the flat text format — the inverse of
    parse_author_fields(), for tests and fixtures only (see module
    docstring for why the real pipeline never calls this).
    """
    lines = [
        "QUESTIONTEXT:", fields.question_text, "",
        "QUESTIONVARIABLES:", fields.question_variables, "",
        "GENERALFEEDBACK:", fields.general_feedback, "",
        "QUESTIONNOTE:", fields.question_note, "",
    ]
    if fields.penalty:
        lines += ["PENALTY:", fields.penalty, ""]
    if fields.settings:
        lines += ["SETTINGS:", fields.settings, ""]
    for input_spec in fields.inputs:
        lines.append(f"INPUT {input_spec.name}:")
        lines.append(f"TYPE: {input_spec.type}")
        lines.append(f"TANS: {input_spec.tans}")
        lines.append(f"ANSWERTEST: {input_spec.answertest}")
        for key, value in input_spec.options.items():
            lines.append(f"{key.upper()}: {value}")
        lines.append("")
    # No extra "PRT:"/"QTEST:" wrapper header here — prt_spec/qtest_spec
    # already carry their own 'PRT <name>:'/'QTEST <n>:' header(s) inline
    # (see parse_author_fields()'s own comment on why), so adding another
    # bare one would nest a header inside a header instead of reproducing
    # the original text.
    if fields.prt_spec:
        lines.append(fields.prt_spec)
        lines.append("")
    if fields.qtest_spec:
        lines.append(fields.qtest_spec)
        lines.append("")
    if fields.deviations:
        lines.append("DEVIATIONS:")
        lines.append(fields.deviations)
    return "\n".join(lines).strip() + "\n"
