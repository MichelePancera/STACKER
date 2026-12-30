"""
The compact PRT/QTEST spec format the Author writes instead of raw XML,
and the deterministic expander that turns it into the real <prt>/<qtest>
XML agents/question_assembler.py embeds.

WHY THIS EXISTS:
PRT/QTEST authorship was the one part of this pipeline still hand-written
raw XML (see agents/question_assembler.py's "one remaining risk") — and its
verbosity was a measured, real cost: one live response was 18,138 output
tokens, almost entirely boilerplate XML tags repeated per node/testcase,
not the actual judgment behind them (2026-07-22, see PROJECT_LOG.md; the
agent writing it then was the since-retired Reviewer, but the format
outlived it unchanged and the Author writes exactly this today). This
format keeps everything the author's own real judgment decides — which comparison, which branch, which
score/penalty, which feedback text — and turns the surrounding XML
skeleton, node numbering, and the mechanical trueanswernote/
falseanswernote convention entirely into this module's job, the same
"an LLM states judgment, code builds structure" split agents/author_fields.py
already established for the rest of a question (agents/question_assembler.py's
assemble_xml()).

WHAT THE AUTHOR ACTUALLY WRITES, under a `PRT <name>:` section (the section
header itself is unchanged — agents/author_fields.py's parse_author_fields()
still splits on it exactly as before):

    NODE 0:
    TEST: AlgEquiv
    SANS: ans1
    TANS: ta1
    FALSENEXT: 1
    NODE 1:
    TANS: ta2
    TRUESCORE: 0
    TRUEFEEDBACK: <p>You gave the other function's value.</p>
    FALSEFEEDBACK: <p>Not correct — check the formula again.</p>

Two nesting levels, each with its own line shape: `NODE <n>:` (and the
optional `FEEDBACKVARIABLES:`, see below) are CONTAINER headers — the
colon stands alone, whatever follows up to the next NODE/FEEDBACKVARIABLES
is that node's own body, same "header alone, body follows" convention
agents/author_fields.py's own QUESTIONTEXT:/INPUT <name>: headers already
use. Inside one NODE, TEST/SANS/TANS/... are plain `KEY: value` lines, one
value per line, same convention as an INPUT block's own TYPE:/TANS: lines.

TEST defaults to "AlgEquiv"; any STACK answer test may replace it since
2026-10-19 (issue #24), with TESTOPTIONS when it takes options, and one
Moodle would refuse is refused at expansion (agents/answer_tests.py). SANS
defaults to the input this PRT's own name implies
(`prt_ans1` -> `ans1`) so the common case never
needs to state it at all. TANS is the one field every node must give.
TRUESCORE/FALSESCORE: since 2026-10-20 every branch that ends a multi-node
tree states its score, and every branch of a +/- PRT does (see "Scores:
every way a tree can end" below: an implied 1 gave mistake branches full
marks); a one-node PRT may still leave them at STACK's defaults (true 1,
false 0). TRUENEXT/FALSENEXT/TRUEPENALTY/FALSEPENALTY/TRUEFEEDBACK/
FALSEFEEDBACK are optional, written only when the node deviates from
STACK's own defaults (no branch, no extra feedback).
TRUEANSWERNOTE/FALSEANSWERNOTE are NEVER
written by the author at all — see _answer_note() below for why that's safe
to fully automate. TRUESCOREMODE/FALSESCOREMODE (`+`/`-`, added
2026-09-29 for Moodle-made PRTs, and a style a person may ask for in their
rules) are optional; without them _build_node_xml() below always
pairs an explicit TRUESCORE/FALSESCORE with an emitted "=" (absolute) mode
tag; see the comment there for the real Moodle-import bug (2026-07-28) that
made this non-optional.

FEEDBACKVARIABLES is optional and PRT-level (shared by every node,
matching STACK's own schema) — same container-header shape as NODE, except
its Maxima code may start right on the header's own line, or on the
following line(s) — either is fine, unlike NODE (whose own fields always
start on the next line):

    FEEDBACKVARIABLES: tol: 0.01;
    NODE 0:
    TANS: is(abs(sa1-ta1)<tol)

Under a `QTEST <n>:` section, one test case:

    DESCRIPTION: Wrong value
    INPUT ans1: ta1+1
    EXPECT prt_ans1: F

DESCRIPTION is optional. Each INPUT line is a Maxima RECIPE over the
question variables (`ta1`, `ta1+1`, `round(ta1*10^d)/10^d`, `setify([l1,l2])`,
...) — what the submitted value IS for whatever variant runs, never a
seed-specific literal. build_qtest_xml() wraps it as STACK's `CT:{#...#}` so
it is evaluated to a concrete value (the seed's variables substituted)
before submission — see _qtest_input_value() for why that is what makes a
recipe survive input validation. An explicit `RAW:`/`CT:` prefix is passed
through untouched.

Each EXPECT line is the outcome for one PRT: `T`/`F` (the branch of a
single-node PRT — the common case under the AlgEquiv-on-a-flag convention),
`NODE<i>-T`/`NODE<i>-F` for a specific node of a multi-node tree, or a
whole-PRT outcome: `BAIL` (a feedback-variable runtime error bailed the tree)
or `NULL` (the input rejected the value, so no PRT ran).
The assembler derives the expected answer note, score AND penalty from the
PRT's own declared nodes (2026-08-11, after a live sitting lost six build
rounds to hand-reconciled expectations — see PROJECT_LOG.md):

- SCORE is the asserted branch's own TRUESCORE/FALSESCORE (default: T = full
  marks, F = zero) — so a partial-credit branch's qtest cannot contradict the
  node it tests, which is exactly what happened live.
- PENALTY follows the engine's real rule, confirmed against that sitting's
  STACK-API results: full marks incur NO penalty; anything less incurs the
  branch's own TRUEPENALTY/FALSEPENALTY if declared, else the QUESTION's own
  penalty — including on a *true* branch reached through earlier false ones,
  which the old per-branch default (T: 0) got wrong every time. The question's
  penalty is passed in (`question_penalty`): 0 for every question the pipeline
  creates (Michele's house rule, 2026-09-25 — see NEW_QUESTION_PENALTY), whatever its
  `<penalty>` says for an existing question, and STACK's 0.1 when it has none.
- The note stays the terminal node's own `<prt>-<n>-<T/F>`. The engine
  reports the full traversed path (`prt_ans1-1-F | prt_ans1-2-T`) and
  compares a single expected note with the LAST note of that path (checked
  live on STACK 4.12 and 4.13, 2026-10-14; the 2026-08-10 reading
  "contained in the path" gave the same result for terminal notes).
  STACK 4.13 also accepts a whole route (`prt1-1-F | prt1-2-T`), but 4.11
  and 4.12 fail it, and the IDEMS server and Trieste are on those (issue
  #9), so routes are not written yet.

An `EXPECT` that could never pass is rejected at expansion instead of burning
a validation round: a PRT name with no `PRT` block, a node index the tree
doesn't have, or a branch that routes onward to another node (the tree ends
somewhere else, so the asserted note can never be the outcome). Inline
`SCORE=`/`PENALTY=` overrides still win when given, but are now only for the
rare expectation that should deliberately differ from what the tree declares
— e.g. `EXPECT prt_ans1: NODE0-F PENALTY=0.2`.

An invalid input has no score or answer note: a value the box rejects makes
no PRT run. It can still be a test case, expecting NULL (`EXPECT <prt>: NULL`;
checked live on the local STACK-API 2026-11-24: a letter in a numeric matrix
with a validator is "Invalid", and the test passes). The build adds one such
case to each matrix input itself (agents/qtest_observation.py).

WHY NO ESCAPE HATCH BACK TO RAW XML (yet): every real PRT this project has
built so far — including every multi-node diagnostic branch seen in live
testing — fits this shape. Adding a raw-XML fallback now would be building
for a need no real question has actually hit; if one ever does, that's the
moment to design the escape hatch against a real, concrete case rather than
a hypothetical one.
"""

import re
from dataclasses import dataclass, field
from typing import Optional
from xml.sax.saxutils import escape

from agents.answer_tests import answer_test_problem
from agents.text_sections import iter_top_level_blocks

# A 'KEY: value' line, where KEY may be a single all-caps word (TEST, TANS,
# DESCRIPTION, ...) or a compound one (NODE 0, INPUT ans1, EXPECT prt_ans1)
# — same shape as agents/text_sections.py's own header-line pattern, but
# deliberately NOT anchored to "nothing after the colon": this format's
# lines carry their value inline on the same line, the same convention
# agents/author_fields.py's INPUT blocks already use (TYPE: algebraic).
_KV_LINE = re.compile(r"^([A-Z][A-Z0-9_]*(?: [A-Za-z0-9_]+)?):[ \t]*(.*)$")


def _iter_kv_blocks(text: str) -> list:
    """
    Split `text` into (key, value) pairs, one per recognized 'KEY: value'
    line — a line with no value on it starts a value that continues on
    every following line up to the next recognized key (so TRUEFEEDBACK,
    FEEDBACKVARIABLES, etc. can span several lines; TEST/TANS/... stay
    single-line in the common case simply because the next line is usually
    another key). Raises ValueError on any non-blank line before the first
    recognized key — the same "fail loud with a specific message" contract
    agents/author_fields.py's own parsers use, since the message becomes
    the next retry's feedback verbatim.
    """
    blocks = []
    current_key = None
    current_lines = []
    for line in text.splitlines():
        match = _KV_LINE.match(line)
        if match:
            if current_key is not None:
                blocks.append((current_key, "\n".join(current_lines).strip()))
            current_key = match.group(1)
            first_line_value = match.group(2)
            current_lines = [first_line_value] if first_line_value else []
        else:
            if current_key is None:
                if line.strip():
                    raise ValueError(f"Expected a 'KEY: value' line, got: {line!r}")
                continue
            current_lines.append(line)
    if current_key is not None:
        blocks.append((current_key, "\n".join(current_lines).strip()))
    return blocks


@dataclass
class PrtNodeSpec:
    """
    One <node> — see this module's docstring for what each field means and defaults to.

    The fields after `falsefeedback` are the node's remaining Moodle settings
    (MOODLE SETTINGS below). None/"" means "not stated": the XML built from
    this spec then leaves them at STACK's default.
    """
    test: str = "AlgEquiv"
    sans: str = ""
    tans: str = ""
    truenext: Optional[int] = None
    falsenext: Optional[int] = None
    truescore: Optional[str] = None
    falsescore: Optional[str] = None
    truepenalty: Optional[str] = None
    falsepenalty: Optional[str] = None
    truefeedback: str = ""
    falsefeedback: str = ""
    description: str = ""
    testoptions: str = ""
    quiet: Optional[str] = None
    truescoremode: Optional[str] = None
    falsescoremode: Optional[str] = None
    trueanswernote: Optional[str] = None
    falseanswernote: Optional[str] = None
    # The node's number — its STACK <name>, which routing and answer notes
    # use. Not necessarily its position (see parse_prt_spec).
    name: int = 0


@dataclass
class PrtSpec:
    """
    One whole <prt> — its name (e.g. "prt_ans1") and its ordered nodes, plus
    the PRT's own Moodle settings (None = not stated, STACK's default).
    """
    name: str
    feedbackvariables: str = ""
    nodes: list = field(default_factory=list)  # list[PrtNodeSpec]
    value: Optional[str] = None
    autosimplify: Optional[str] = None
    feedbackstyle: Optional[str] = None


@dataclass
class QtestExpectSpec:
    """
    One <expected> block within a qtest case — which PRT, and the outcome
    expected of it.

    `kind` is the outcome's shape:
      - "node": a specific node's branch terminated the tree — the ordinary
        case, using node_index + branch (and any score/penalty override).
      - "bail": the tree bailed out on a runtime error in the feedback
        variables.
      - "note": any other note STACK can match, as written: a whole route,
        "[ prt1-1-T | prt1-2-F ]" (2026-12-29).
      - "null": the input rejected the value, so no PRT ran (STACK's "NULL"
        note, with no score or penalty; see _parse_expect_value).
    node_index/branch are only meaningful when kind == "node".
    """
    prt_name: str
    kind: str = "node"
    node_index: int = 0
    branch: str = "T"  # "T" or "F"
    score: Optional[str] = None
    penalty: Optional[str] = None
    note: str = ""


@dataclass
class QtestCaseSpec:
    """One whole <qtest> test case — its inputs and what it expects from each PRT it exercises."""
    description: str = ""
    inputs: list = field(default_factory=list)   # list[(input_name, value)]
    expects: list = field(default_factory=list)  # list[QtestExpectSpec]


def _input_name_for_prt(prt_name: str) -> str:
    """
    The input a PRT's own node comparisons default to, from this project's
    own established naming convention (confirmed across every real question
    built so far): a PRT is always named `prt_<input name>`.
    """
    return prt_name[len("prt_"):] if prt_name.startswith("prt_") else prt_name


def _answer_note(prt_name: str, node_index: int, branch: str) -> str:
    """
    STACK's own auto-numbering convention for an answer note, confirmed
    directly against every real PRT this project has produced so far:
    '<prt name>-<node index + 1>-<T or F>'. Purely mechanical — never a
    judgment call — which is exactly why no agent writes it at all;
    a model asked to type this by hand is also a model that can typo
    or miscount it, and nothing here depends on it being anything other
    than this one fixed formula.
    """
    return f"{prt_name}-{node_index + 1}-{branch}"


# Public names for the two conventions above, for the hand editor's forms
# (agents/prt_form.py, webapp/server); the underscored names stay for the
# modules that already use them.
answer_note = _answer_note
input_name_for_prt = _input_name_for_prt


# MOODLE SETTINGS (2026-09-29, Michele: every field Moodle's edit form has
# must be visible and editable here). Until then the spec was deliberately
# "lean" — these settings were left out and preserved only by the splice
# writer — which broke the moment a PRT had to be REBUILT from the spec
# (adding a node, or feedback on a branch that had none): quiet, test
# options, score modes, descriptions, custom answer notes and the PRT's own
# value/simplify/style were silently reset. Now each one is a key, written
# only when it differs from STACK's default, so a question the pipeline
# wrote reads exactly as before and a Moodle-made one shows what it has.
_NODE_SETTING_KEYS = {
    "DESCRIPTION", "TESTOPTIONS", "QUIET",
    "TRUESCOREMODE", "FALSESCOREMODE", "TRUEANSWERNOTE", "FALSEANSWERNOTE",
}
_NODE_KEYS = {
    "TEST", "SANS", "TANS", "TRUENEXT", "FALSENEXT",
    "TRUESCORE", "FALSESCORE", "TRUEPENALTY", "FALSEPENALTY",
    "TRUEFEEDBACK", "FALSEFEEDBACK",
} | _NODE_SETTING_KEYS
_NODE_INT_KEYS = {"TRUENEXT", "FALSENEXT"}
_TREE_ENDS = {"-1", "", "none", "null", "stop", "end", "-", "n/a"}
_NODE_RAW_KEYS = {"TRUESCORE", "FALSESCORE", "TRUEPENALTY", "FALSEPENALTY"}
_NODE_TEXT_KEYS = {"TRUEFEEDBACK", "FALSEFEEDBACK"}
# The allowed values of the settings that are a choice, as Moodle's own
# form offers them (read from the saved STACK edit page, 2026-09-29).
_SCORE_MODES = {"=", "+", "-"}
_YES_NO = {"0", "1"}
_FEEDBACK_STYLES = {"0", "1", "2", "3"}  # formative, standard, compact, symbol only


def _check_choice(where: str, key: str, value: str, allowed: set) -> str:
    """`value` stripped, or ValueError naming the allowed values (the message becomes retry feedback)."""
    value = value.strip()
    if value not in allowed:
        raise ValueError(f"{where}: '{key}' must be one of {', '.join(sorted(allowed))}, got {value!r}.")
    return value


def _parse_node_body(prt_name: str, index: int, body: str, default_sans: str, require_tans: bool = True) -> PrtNodeSpec:
    node = PrtNodeSpec(sans=default_sans)
    where = f"PRT {prt_name} NODE {index}"
    for key, value in _iter_kv_blocks(body):
        if key not in _NODE_KEYS:
            raise ValueError(
                f"Unrecognized field in {where}: '{key}:' — expected one of "
                f"{', '.join(sorted(_NODE_KEYS))}."
            )
        attr = key.lower()
        if key == "TEST":
            node.test = value.strip() or "AlgEquiv"
        elif key == "SANS":
            node.sans = value.strip()
        elif key == "TANS":
            node.tans = value.strip()
        elif key in _NODE_INT_KEYS:
            if value.strip().strip(".").lower() in _TREE_ENDS:
                # STACK's own "-1" means "the tree ends here", the same as
                # leaving the line out. The Author wrote it live (2026-10-02)
                # and lost a whole round to the refusal. A blank value means
                # the same: refused, it cost rounds on 2026-10-02, 2026-10-09
                # and twice in the 2026-10-13 A/B; "none" a round of a minute (T17 on Haiku, 2026-12-29).
                continue
            if not value.strip().isdigit():
                raise ValueError(
                    f"{where}: '{key}' must be a plain node index "
                    f"(e.g. 'FALSENEXT: 1'), got {value!r}."
                )
            setattr(node, attr, int(value.strip()))
        elif key in _NODE_RAW_KEYS:
            setattr(node, attr, value.strip())
        elif key in _NODE_TEXT_KEYS:
            setattr(node, attr, value)
        elif key == "QUIET":
            node.quiet = _check_choice(where, key, value, _YES_NO)
        elif key in ("TRUESCOREMODE", "FALSESCOREMODE"):
            setattr(node, attr, _check_choice(where, key, value, _SCORE_MODES))
        else:  # DESCRIPTION, TESTOPTIONS, TRUE/FALSEANSWERNOTE — free text on one line
            setattr(node, attr, value.strip())
    if not node.tans and require_tans:
        raise ValueError(
            f"PRT {prt_name} NODE {index} is missing TANS — every node needs the expression to "
            f"compare the student's answer against."
        )
    return node


# VALUE / AUTOSIMPLIFY / FEEDBACKSTYLE are the PRT's own Moodle settings
# (see MOODLE SETTINGS above), each one short line with its value inline.
_PRT_SETTING_KEYS = {"VALUE", "AUTOSIMPLIFY", "FEEDBACKSTYLE"}
_PRT_BODY_KEYWORDS = {"FEEDBACKVARIABLES", "NODE"} | _PRT_SETTING_KEYS


def parse_prt_spec(prt_name: str, body: str, require_tans: bool = True) -> PrtSpec:
    """
    Parse one PRT's spec body (everything after its 'PRT <name>:' header)
    into a PrtSpec. Uses iter_top_level_blocks(), not the flat
    _iter_kv_blocks(), because a NODE's own body is itself a nested block of
    'KEY: value' lines (TEST/SANS/TANS/...) — the same "a header's body can
    contain header-shaped lines of its own" case
    agents/text_sections.py's iter_top_level_blocks() exists for, one level
    down from the PRT/QTEST split in agents/prt_qtest_format.py's
    expand_prt_qtest_spec().

    `inline_ok={"FEEDBACKVARIABLES"}` (2026-07-23): a FEEDBACKVARIABLES
    value is often one short Maxima line, and an author naturally writes it
    right after the colon rather than starting a new line — see
    iter_top_level_blocks()'s own docstring for the live bug this fixes
    (the value was silently dropped, not a parse error) and why NODE isn't
    given the same treatment (no observed need, and every NODE field is
    itself parsed as inline 'KEY: value' lines already via _parse_node_body's
    _iter_kv_blocks below, so there's no equivalent gap there).

    `require_tans=False`: a node with no TANS yet is read, not refused, for the
    editor's form (agents/prt_form.py), which shows it as an empty field to fill
    in, as Moodle's form does (2026-10-07, the web app's blank question). Building
    the question still refuses it.
    """
    default_sans = _input_name_for_prt(prt_name)
    feedbackvariables = ""
    settings = {}
    nodes_by_index = {}
    inline_ok = {"FEEDBACKVARIABLES"} | _PRT_SETTING_KEYS
    for key, value in iter_top_level_blocks(body, _PRT_BODY_KEYWORDS, inline_ok=inline_ok):
        if key == "FEEDBACKVARIABLES":
            feedbackvariables = value
            continue
        if key == "VALUE":
            try:
                float(value.strip())
            except ValueError:
                raise ValueError(f"PRT {prt_name}: 'VALUE' must be a number (the PRT's weight), got {value!r}.")
            settings["value"] = value.strip()
            continue
        if key == "AUTOSIMPLIFY":
            settings["autosimplify"] = _check_choice(f"PRT {prt_name}", key, value, _YES_NO)
            continue
        if key == "FEEDBACKSTYLE":
            settings["feedbackstyle"] = _check_choice(f"PRT {prt_name}", key, value, _FEEDBACK_STYLES)
            continue
        # key.startswith("NODE ") is guaranteed here — iter_top_level_blocks
        # only ever returns FEEDBACKVARIABLES or NODE <n> (the two entries
        # of _PRT_BODY_KEYWORDS), and FEEDBACKVARIABLES was just handled.
        index_str = key[len("NODE "):].strip()
        if not index_str.isdigit():
            raise ValueError(
                f"'{key}:' in PRT {prt_name} — a node's index must be a plain integer, "
                f"e.g. 'NODE 0:'."
            )
        index = int(index_str)
        if index in nodes_by_index:
            raise ValueError(f"'NODE {index}:' appears more than once in PRT {prt_name}.")
        node = _parse_node_body(prt_name, index, value, default_sans, require_tans=require_tans)
        node.name = index
        nodes_by_index[index] = node  # dicts keep insertion order: the nodes stay in document order
    if not nodes_by_index:
        raise ValueError(f"PRT {prt_name} has no NODE sections — every PRT needs at least one node.")
    # A node's number is its NAME, not its position (2026-09-29, Michele: "be
    # as flexible as Moodle"): STACK and Moodle let a node added later be
    # node 4 while it sits second, and route by that name. Until then this
    # format demanded 0, 1, 2... in order, which left nine MOOC questions
    # uneditable. What must hold is only that routing points at real nodes.
    for node in nodes_by_index.values():
        for key, target in (("TRUENEXT", node.truenext), ("FALSENEXT", node.falsenext)):
            if target is not None and target not in nodes_by_index:
                raise ValueError(
                    f"PRT {prt_name} NODE {node.name}: '{key}: {target}' — this PRT has no node {target} "
                    f"(its nodes are {', '.join(str(n) for n in nodes_by_index)})."
                )
    return PrtSpec(
        name=prt_name, feedbackvariables=feedbackvariables,
        nodes=list(nodes_by_index.values()),
        **settings,
    )


def node_by_name(spec: PrtSpec, name: int) -> Optional[PrtNodeSpec]:
    """The node of `spec` numbered `name` (its STACK <name>), or None."""
    return next((node for node in spec.nodes if node.name == name), None)


def _format_branch_lines(prefix: str, node: PrtNodeSpec) -> list:
    """One branch's lines (`prefix` "TRUE" or "FALSE"), each only when set."""
    get = lambda name: getattr(node, prefix.lower() + name)  # noqa: E731 - e.g. get("score") -> node.truescore
    lines = []
    if get("next") is not None:
        lines.append(f"{prefix}NEXT: {get('next')}")
    if get("scoremode") not in (None, "", "="):
        lines.append(f"{prefix}SCOREMODE: {get('scoremode')}")
    if get("score") is not None:
        lines.append(f"{prefix}SCORE: {get('score')}")
    if get("penalty") is not None:
        lines.append(f"{prefix}PENALTY: {get('penalty')}")
    if get("answernote"):
        lines.append(f"{prefix}ANSWERNOTE: {get('answernote')}")
    if get("feedback").strip():
        lines.append(f"{prefix}FEEDBACK: {get('feedback').strip()}")
    return lines


def format_prt_spec_body(spec: PrtSpec) -> str:
    """
    A PrtSpec as spec text (everything after its `PRT <name>:` header) — the
    inverse of parse_prt_spec(). Writes a field only when it is set, and TEST
    / SANS only when they differ from their defaults (AlgEquiv, the input the
    PRT's name implies). Used both to show a question's PRT (agents/
    question_views.py builds the spec from the XML first) and by the UI's
    structured PRT editor to write its widgets back as text.
    """
    parts = []
    for key, value in (("VALUE", spec.value), ("AUTOSIMPLIFY", spec.autosimplify), ("FEEDBACKSTYLE", spec.feedbackstyle)):
        if value is not None:
            parts.append(f"{key}: {value}")
    if spec.feedbackvariables.strip():
        # Header alone, code on the following line(s) — safe for multi-line Maxima.
        parts.append(f"FEEDBACKVARIABLES:\n{spec.feedbackvariables.strip()}")
    default_sans = _input_name_for_prt(spec.name)
    for node in spec.nodes:
        lines = [f"NODE {node.name}:"]
        if node.description:
            lines.append(f"DESCRIPTION: {node.description}")
        if (node.test or "AlgEquiv") != "AlgEquiv":
            lines.append(f"TEST: {node.test}")
        if node.sans and node.sans != default_sans:
            lines.append(f"SANS: {node.sans}")
        lines.append(f"TANS: {node.tans}")
        if node.testoptions:
            lines.append(f"TESTOPTIONS: {node.testoptions}")
        if node.quiet not in (None, "", "0"):
            lines.append(f"QUIET: {node.quiet}")
        lines += _format_branch_lines("TRUE", node)
        lines += _format_branch_lines("FALSE", node)
        parts.append("\n".join(lines))
    return "\n".join(parts)


# A node/branch outcome: either the full `NODE<i>-T/F`, or the bare `T`/`F`
# shorthand (node 0 implied) that a single-node PRT — the common case under
# the "grade with one AlgEquiv-on-a-flag node" convention — only ever needs.
_EXPECT_NODE_REF = re.compile(r"^(?:NODE(\d+)-)?([TF])\b\s*(.*)$")
# STACK also matches a whole route, "[ prt1-1-T | prt1-2-F ]", and any note somebody typed: kept as it is.
_EXPECT_NOTE = re.compile(r"^NOTE=(.*?)(?:\s+SCORE=(\S+))?(?:\s+PENALTY=(\S+))?$")
_EXPECT_OVERRIDE = re.compile(r"([A-Z]+)=(\S+)")
_QTEST_INPUT_PREFIX = "INPUT "
_QTEST_EXPECT_PREFIX = "EXPECT "


def _parse_expect_value(prt_name: str, value: str) -> QtestExpectSpec:
    v = value.strip()
    # The input rejects the value (a float in a forbid-float box, a syntax
    # error), so no PRT runs. STACK passes this with the note "NULL" and an
    # EMPTY score and penalty (checked live on 4.12, 4.13 and in 4.11.1's
    # source, 2026-10-14). The attempt of 2026-07-31 that concluded "an
    # invalid input cannot be qtested" had expected score 0, which is why it
    # failed.
    if v == "NULL":
        return QtestExpectSpec(prt_name=prt_name, kind="null")
    # The one whole-PRT outcome that IS testable: a feedback-variable runtime
    # error bails the tree, producing STACK's "<prt>-bail" answer note.
    if v == "BAIL":
        return QtestExpectSpec(prt_name=prt_name, kind="bail")
    as_written = _EXPECT_NOTE.match(v)
    if as_written:
        return QtestExpectSpec(prt_name=prt_name, kind="note", note=as_written.group(1).strip(),
                               score=as_written.group(2), penalty=as_written.group(3))
    match = _EXPECT_NODE_REF.match(v)
    if not match:
        raise ValueError(
            f"EXPECT {prt_name}: {value!r} — expected T or F (a single-node PRT's "
            f"branch), NODE<index>-T / NODE<index>-F for a specific node, or "
            f"BAIL (a feedback-variable runtime error), optionally with SCORE=... "
            f"and/or PENALTY=... (e.g. 'NODE0-F SCORE=0 PENALTY=0.1')."
        )
    node_index = int(match.group(1)) if match.group(1) is not None else 0
    branch, overrides_text = match.group(2), match.group(3)
    overrides = dict(_EXPECT_OVERRIDE.findall(overrides_text))
    return QtestExpectSpec(
        prt_name=prt_name, kind="node", node_index=node_index, branch=branch,
        score=overrides.get("SCORE"), penalty=overrides.get("PENALTY"),
    )


def parse_qtest_spec(body: str, needs_input: bool = True) -> QtestCaseSpec:
    """Parse one test case's spec body (everything after its 'QTEST <n>:' header) into a QtestCaseSpec.
    `needs_input=False`: an edited question's own test, which may answer nothing."""
    spec = QtestCaseSpec()
    for key, value in _iter_kv_blocks(body):
        if key == "DESCRIPTION":
            spec.description = value
        elif key.startswith(_QTEST_INPUT_PREFIX):
            name = key[len(_QTEST_INPUT_PREFIX):].strip()
            if not name:
                raise ValueError("A QTEST 'INPUT' line is missing its input name, e.g. 'INPUT ans1: ta1'.")
            spec.inputs.append((name, value.strip()))
        elif key.startswith(_QTEST_EXPECT_PREFIX):
            prt_name = key[len(_QTEST_EXPECT_PREFIX):].strip()
            if not prt_name:
                raise ValueError(
                    "A QTEST 'EXPECT' line is missing its PRT name, e.g. 'EXPECT prt_ans1: NODE0-T'."
                )
            spec.expects.append(_parse_expect_value(prt_name, value))
        else:
            raise ValueError(
                f"Unrecognized line in a QTEST block: '{key}:' — expected DESCRIPTION, "
                f"INPUT <input name>, or EXPECT <prt name>."
            )
    if needs_input and not spec.inputs:
        raise ValueError("A QTEST block has no INPUT line — every test case needs at least one.")
    # No EXPECT line (2026-10-21): the build tries the answer and writes what
    # the engine does as the expectation (agents/qtest_observation.py).
    return spec


def _feedback_block(tag: str, content: str) -> str:
    # CDATA-wrapping happens later, once, over the whole assembled document
    # (agents/question_assembler.py's ensure_cdata_wrapped()) — the exact
    # same safety net Author's own text fields already rely on, so this
    # doesn't duplicate that logic.
    return f'    <{tag} format="html">\n      <text>{content.strip()}</text>\n    </{tag}>'


def _build_node_xml(prt_name: str, index: int, node: PrtNodeSpec) -> str:
    lines = ["  <node>", f"    <name>{index}</name>"]
    if node.description:
        lines.append(f"    <description>{escape(node.description)}</description>")
    lines += [
        f"    <answertest>{node.test}</answertest>",
        f"    <sans>{node.sans}</sans>",
        f"    <tans>{node.tans}</tans>",
    ]
    if node.testoptions:
        lines.append(f"    <testoptions>{escape(node.testoptions)}</testoptions>")
    if node.quiet is not None:
        lines.append(f"    <quiet>{node.quiet}</quiet>")
    if node.truenext is not None:
        lines.append(f"    <truenextnode>{node.truenext}</truenextnode>")
    # Both branches' score MODE and SCORE are always written, even when they
    # sit at STACK's own default (true: "=" 1, false: "=" 0) — see this
    # module's docstring, "SCORE MODE" note below _NODE_KEYS. Two live
    # Moodle imports taught this, one per element:
    #   - 2026-07-28: an explicit <truescore> with no <truescoremode> came
    #     back additive against the node's starting score, so a diagnostic
    #     branch scored 0 came back as 1 -> the mode always accompanies a
    #     score ("=" unless the spec states TRUESCOREMODE/FALSESCOREMODE,
    #     which only a Moodle-made PRT carries — added 2026-09-29).
    #   - 2026-08-26: STACK 4.11.1's importer fills a MISSING <falsescore>
    #     with 1 (4.12's fills it with 0), so seven Unit-7 questions written
    #     in this format — which until then omitted any score at its default
    #     — imported with full marks on every wrong branch.
    # Moodle's importer, not STACK's engine, decides what an absent element
    # means, and it has now been wrong in both directions: so this format
    # states every score and relies on no default at all.
    lines.append(f"    <truescoremode>{node.truescoremode or '='}</truescoremode>")
    lines.append(f"    <truescore>{node.truescore if node.truescore is not None else '1'}</truescore>")
    if node.truepenalty is not None:
        lines.append(f"    <truepenalty>{node.truepenalty}</truepenalty>")
    lines.append(f"    <trueanswernote>{escape(node.trueanswernote or _answer_note(prt_name, index, 'T'))}</trueanswernote>")
    if node.truefeedback.strip():
        lines.append(_feedback_block("truefeedback", node.truefeedback))
    if node.falsenext is not None:
        lines.append(f"    <falsenextnode>{node.falsenext}</falsenextnode>")
    # Always written — see the comment on the true branch above.
    lines.append(f"    <falsescoremode>{node.falsescoremode or '='}</falsescoremode>")
    lines.append(f"    <falsescore>{node.falsescore if node.falsescore is not None else '0'}</falsescore>")
    if node.falsepenalty is not None:
        lines.append(f"    <falsepenalty>{node.falsepenalty}</falsepenalty>")
    lines.append(f"    <falseanswernote>{escape(node.falseanswernote or _answer_note(prt_name, index, 'F'))}</falseanswernote>")
    if node.falsefeedback.strip():
        lines.append(_feedback_block("falsefeedback", node.falsefeedback))
    lines.append("  </node>")
    return "\n".join(lines)


def build_prt_xml(spec: PrtSpec) -> str:
    """Deterministically build one complete <prt>...</prt> block from a PrtSpec."""
    lines = ["<prt>", f"  <name>{spec.name}</name>"]
    for tag, value in (("value", spec.value), ("autosimplify", spec.autosimplify), ("feedbackstyle", spec.feedbackstyle)):
        if value is not None:
            lines.append(f"  <{tag}>{value}</{tag}>")
    if spec.feedbackvariables.strip():
        # <feedbackvariables> wraps its Maxima code in its own <text>, same
        # as every other content element here — confirmed against a real
        # merged question's XML (questions/algebra/quadratic_roots_by_
        # discriminant), not assumed.
        lines.append(
            f"  <feedbackvariables>\n    <text>{spec.feedbackvariables.strip()}</text>\n  </feedbackvariables>"
        )
    for node in spec.nodes:
        lines.append(_build_node_xml(spec.name, node.name, node))
    lines.append("</prt>")
    return "\n".join(lines)


def _format_decimal(value: str) -> str:
    """
    STACK's own expectedscore/expectedpenalty convention, confirmed across
    every real question this project has produced: a plain decimal to 7
    places (e.g. "1.0000000"). Accepts any numeric-looking string the author
    writes ("0", "0.1", "1") and normalizes it to that exact shape.
    """
    try:
        return f"{float(value):.7f}"
    except ValueError:
        raise ValueError(f"Expected a plain number for a SCORE/PENALTY override, got {value!r}.")


# The score a qtest outcome is expected to have when nothing says otherwise:
# a true branch full marks (which incur no penalty), a false branch zero. The
# false branch's default PENALTY is not fixed here: it is the question's own
# (see default_expectation()).
_DEFAULT_TRUE_SCORE, _DEFAULT_TRUE_PENALTY = "1.0000000", "0.0000000"
_DEFAULT_FALSE_SCORE = "0.0000000"

# What STACK charges an answer below full marks in a question with no
# <penalty> element of its own — the engine's default.
ENGINE_DEFAULT_PENALTY = "0.1000000"
# Michele's preferred default for a new question (2026-09-25; a setting, not a rule,
# since 2026-10-09: the fields' PENALTY sets any other value).
NEW_QUESTION_PENALTY = "0"


def effective_question_penalty(declared: Optional[str]) -> str:
    """
    The penalty STACK actually charges below full marks in a question whose
    <penalty> element reads `declared` — None (no such element) or blank
    means the engine's own 0.1. Written in the 7-decimal style of every
    expected value ("0" -> "0.0000000"), since it becomes the expected
    penalty of a qtest outcome below full marks.
    """
    if declared is None or not declared.strip():
        return ENGINE_DEFAULT_PENALTY
    try:
        return f"{float(declared):.7f}"
    except ValueError:
        raise ValueError(f"This question's <penalty> is not a number: {declared!r}.")


def default_expectation(branch: str, question_penalty: str) -> tuple:
    """
    (score, penalty) a `branch` ("T"/"F") outcome is expected to have when
    the qtest gives no SCORE=/PENALTY= and its PRT can't decide: true is
    full marks and no penalty, false is zero and the question's own penalty.
    The fallback of expectation_default().
    """
    if branch == "T":
        return _DEFAULT_TRUE_SCORE, _DEFAULT_TRUE_PENALTY
    return _DEFAULT_FALSE_SCORE, question_penalty


def _expectation_from_node(node: PrtNodeSpec, branch: str, question_penalty: str, score: Optional[str] = None,
                           penalty: Optional[str] = None) -> tuple:
    """
    (score, penalty) of a qtest outcome ending on `node`'s `branch`, read off
    the node: its declared score (or 1/0 if it declares none), and the
    penalty that score incurs. `score` is an explicit SCORE= that wins over
    the node's; the penalty follows whichever score is in effect, unless
    `penalty`, an explicit PENALTY=, says it: then the node's penalty is not
    read at all, so a variable one (`lpen`) is no error (2026-11-24 night,
    found bringing the worked examples up to date).
    """
    declared_score = node.truescore if branch == "T" else node.falsescore
    if score is not None:
        score = _format_decimal(score)
    elif declared_score is not None:
        score = _format_decimal(declared_score)
    else:
        score = _DEFAULT_TRUE_SCORE if branch == "T" else _DEFAULT_FALSE_SCORE
    if penalty is not None:
        return score, _format_decimal(penalty)

    declared_penalty = node.truepenalty if branch == "T" else node.falsepenalty
    if float(score) == 1.0:
        # The engine's own rule, confirmed live 2026-08-10: full marks incur
        # no penalty, whatever the branch declares. (The PRT's max is 1 —
        # assemble_xml() never writes a <value> override.)
        penalty = "0.0000000"
    elif declared_penalty is not None:
        penalty = _format_decimal(declared_penalty)
    else:
        penalty = question_penalty  # what the engine charges below full marks when the node names no penalty
    return score, penalty


def _is_number(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


def _scores_outright(prt: PrtSpec) -> bool:
    """True when every node SETS the score (`=`, STACK's default), so the node a test ends on decides it."""
    return all(mode in (None, "", "=") for node in prt.nodes for mode in (node.truescoremode, node.falsescoremode))


def expectation_default(
    prt: Optional[PrtSpec], node_index: int, branch: str, question_penalty: str, score: Optional[str] = None,
) -> tuple:
    """
    (score, penalty) an `EXPECT <prt>: NODE<i>-<T|F>` line of an EDITED
    question expects when it states no SCORE=/PENALTY= (`score`: its SCORE=,
    if any; the default penalty follows the score in effect). Shared by both
    directions, agents/question_views.py's rendering and the write-back
    (expand_prt_qtest_spec's notes_only), so an existing qtest round-trips
    exactly whichever default applies.

    Read off the node when it can decide: an ordinary PRT (every node scores
    with `=`), a branch that ends the tree, and a score/penalty written as a
    number. Otherwise the per-branch default (default_expectation()): `+`/`-`
    modes add up along the path, so the last node's score isn't the outcome
    (U07.11); a score that is a variable (`lsc`, a Linear Algebra question)
    has no value until the question runs; and with no PRT there is nothing
    to read.

    Until 2026-10-02 an edit always used the per-branch default, while the
    Author's prompt says scores are derived from the tree: a new qtest
    `EXPECT prt_ans2: NODE0-T` on a branch scoring 0 expected 1, so a
    correct question failed its own tests (the 2026-10-02 UI run).
    """
    node = node_by_name(prt, node_index) if prt is not None else None
    ends_here = node is not None and (node.truenext if branch == "T" else node.falsenext) is None
    if ends_here:
        declared = (node.truescore, node.truepenalty) if branch == "T" else (node.falsescore, node.falsepenalty)
        numeric = all(_is_number(value) for value in declared if value is not None)
    if not ends_here or not numeric or not _scores_outright(prt):
        default_score, default_penalty = default_expectation(branch, question_penalty)
        return (_format_decimal(score) if score is not None else default_score), default_penalty
    return _expectation_from_node(node, branch, question_penalty, score)


# A qtest value that must keep its zeros (8.30) is built with STACK's dispdp
# or dispsf, as STACK's docs say. STACK's own test-input path turns
# dispdp(8.3, 2) into the digits 8.30; the CT:{#...#} construction below
# prints it as `displaydp(8.3,2)`, which the input refuses as a forbidden
# function. Four failed checks between September and 2026-10-20, blamed on
# STACK's docs until 2026-10-21 (PROJECT_LOG.md of that day).
_DISPLAY_CALL = re.compile(r"(?<![A-Za-z0-9_%])(dispdp|dispsf)\s*\(")


def display_variables(question_variables: str) -> frozenset:
    """The question variables set to such a value (`ta3s: dispdp(ta3, 2)`), so a recipe naming one is sent as written too."""
    names = set()
    for match in re.finditer(r"(?m)^\s*([A-Za-z_%][A-Za-z0-9_%]*)\s*:(?![:=])([^;]*)", question_variables or ""):
        if _DISPLAY_CALL.search(match.group(2)):
            names.add(match.group(1))
    return frozenset(names)


def _shows_zeros(recipe: str, display_names: frozenset) -> bool:
    """Does the recipe build a number shown with its zeros: a dispdp/dispsf call, or a variable holding one?"""
    if _DISPLAY_CALL.search(recipe):
        return True
    return any(re.search(rf"(?<![A-Za-z0-9_%]){re.escape(name)}(?![A-Za-z0-9_%])", recipe) for name in display_names)


# WHAT A STUDENT TYPES, NOT HOW IT WAS WORKED OUT (tester T20, 2026-12-30). `2*num(ta1)/(2*denom(ta1))` reached the box as
# (2*12)/(2*5), which STACK's LowestTerms calls reduced, and `ev(ta1, numer)` as 12/5: the test of "not reduced" got full
# marks, the test of "a decimal" too, while the question was right. The review asked the person about both, their No sent the
# question back, and five builds went by. Top and bottom are worked out one by one; a decimal is asked for with float().
# The same with the question's own names, `2*p/(2*q)`, when top and bottom share a factor (T20 again, that night: a right
# tree was "mended" twice, and got worse).
_FACTOR = r"(?:\d+|(?:num|denom)\(\s*\w+\s*\)|[A-Za-z_]\w*)"
_PRODUCT = rf"{_FACTOR}(?:\s*\*\s*{_FACTOR})*"
_UNREDUCED = re.compile(rf"(?:\(\s*({_PRODUCT})\s*\)|({_PRODUCT}))\s*/\s*(?:\(\s*({_PRODUCT})\s*\)|({_FACTOR}))")
_AS_DECIMAL = re.compile(r"ev\((.+),\s*numer\s*\)", re.S)


def _as_typed(recipe: str) -> str:
    """The recipe wrapped as STACK's CT:, so that the box gets what a student would type."""
    fraction = _UNREDUCED.fullmatch(recipe)
    if fraction and "(" in recipe:
        top, bottom = (next(filter(None, pair)) for pair in (fraction.groups()[:2], fraction.groups()[2:]))
        above, below = ([factor.strip() for factor in side.split("*")] for side in (top, bottom))
        named = any(re.fullmatch(r"[A-Za-z_]\w*", factor) for factor in above + below)
        if not named or set(above) & set(below):
            return f"CT:({{#ev({top},simp)#}})/({{#ev({bottom},simp)#}})"
    decimal = _AS_DECIMAL.fullmatch(recipe)
    return f"CT:{{#{f'float({decimal.group(1).strip()})' if decimal else recipe}#}}"


def _qtest_input_value(value: str, display_names: frozenset = frozenset()) -> str:
    """
    Emit a qtest input as a construct-time-evaluated recipe.

    An input value is a Maxima expression over the question variables (e.g.
    `ta1`, `round(ta1*10^d)/10^d`, `setify([l1,l2])`) — the author states what
    the value IS for whatever variant runs, not a seed-specific literal. It is
    wrapped as STACK's `CT:{#...#}` construction so it is EVALUATED, with the
    seed's question variables substituted, into a concrete value BEFORE it is
    submitted as the student's answer. That is what stops a recipe reaching
    input validation with an unbound question-variable name still in it (the
    "Forbidden variable" failure this whole reframe exists to kill) or as an
    inert display expression. An author who deliberately wants the raw,
    unevaluated string keeps control with an explicit `RAW:` prefix (or their
    own `CT:`), which is passed through untouched.
    """
    stripped = value.strip()
    if stripped.startswith("RAW:") or stripped.startswith("CT:"):
        return stripped
    # Sent as written: STACK evaluates it with the variant's variables, and
    # keeps the zeros (see _DISPLAY_CALL).
    if _shows_zeros(stripped, display_names):
        return stripped
    return _as_typed(stripped)


def _derive_expectation(expect: QtestExpectSpec, prt: PrtSpec, question_penalty: str) -> tuple:
    """
    (score, penalty), derived from the PRT's own declared nodes — the fix for
    the 2026-08-10 live sitting, where six build rounds were lost to a qtest
    hand-asserting values its own PRT contradicted (see the module docstring's
    EXPECT section for the full derivation rules and their live evidence).
    `question_penalty` is what a branch with no penalty of its own charges.
    Also rejects, loudly, an EXPECT that could never pass: a node the tree
    doesn't have, or a branch that routes onward instead of ending the tree.
    """
    node = node_by_name(prt, expect.node_index)
    if node is None:
        raise ValueError(
            f"EXPECT {expect.prt_name}: NODE{expect.node_index}-{expect.branch} — "
            f"this PRT only has node(s) {', '.join(str(n.name) for n in prt.nodes)}, so this test could never pass."
        )
    next_node = node.truenext if expect.branch == "T" else node.falsenext
    if next_node is not None:
        raise ValueError(
            f"EXPECT {expect.prt_name}: NODE{expect.node_index}-{expect.branch} — that branch "
            f"routes on to node {next_node}, so the tree does not end there and this note can "
            f"never be the outcome. Assert the node the tree actually ends on for this answer."
        )
    return _expectation_from_node(node, expect.branch, question_penalty, expect.score, expect.penalty)


def _expected_block(
    expect: QtestExpectSpec, prt: Optional[PrtSpec], note_prt: Optional[PrtSpec] = None,
    question_penalty: str = ENGINE_DEFAULT_PENALTY,
) -> str:
    """
    One <expected> block — the ordinary node/branch case, or the whole-PRT
    BAIL case. With the PRT's own spec in hand (the assemble_xml() path),
    score/penalty are DERIVED from the tree being tested — see
    _derive_expectation(). `prt=None` (an edited question's qtests, written
    back by agents/question_fields_bridge.py and agents/question_views.py)
    uses expectation_default() on `note_prt`, the edited question's own PRT:
    the same default its rendering left SCORE=/PENALTY= out against, so an
    existing qtest comes back unchanged. Either way, `question_penalty` is the
    penalty a false (or partial-credit) outcome incurs unless something says
    otherwise.
    """
    if expect.kind == "bail":
        # The tree bailed on a feedback-variable runtime error — STACK's own
        # "<prt name>-bail" answer note.
        score, penalty, note = "0.0000000", "0.0000000", f"{expect.prt_name}-bail"
    elif expect.kind == "null":
        # No PRT ran: STACK matches an empty score/penalty to "no score".
        score, penalty, note = "", "", "NULL"
    elif expect.kind == "note":
        score, penalty, note = expect.score or "", expect.penalty or "", expect.note
    else:
        if prt is not None:
            score, penalty = _derive_expectation(expect, prt, question_penalty)
        else:
            score, penalty = expectation_default(note_prt, expect.node_index, expect.branch, question_penalty, expect.score)
            if expect.penalty is not None:
                penalty = _format_decimal(expect.penalty)
        note = _answer_note(expect.prt_name, expect.node_index, expect.branch)
        # `note_prt` (see expand_prt_qtest_spec's `notes_only`) is the edited
        # question's PRT: its answer notes and, via expectation_default(), its
        # default scores, never the strict validation of _derive_expectation().
        note_source = prt if prt is not None else note_prt
        node = node_by_name(note_source, expect.node_index) if note_source is not None else None
        if node is not None:
            # A Moodle-made node may carry its own answer note (see MOODLE
            # SETTINGS) — the expectation must name the note the tree emits.
            note = (node.trueanswernote if expect.branch == "T" else node.falseanswernote) or note
    return (
        f"  <expected>\n    <name>{expect.prt_name}</name>\n"
        f"    <expectedscore>{score}</expectedscore>\n"
        f"    <expectedpenalty>{penalty}</expectedpenalty>\n"
        f"    <expectedanswernote>{escape(note)}</expectedanswernote>\n  </expected>"
    )


def build_qtest_xml(
    testcase_number: int, spec: QtestCaseSpec, prts_by_name: Optional[dict] = None,
    note_prts_by_name: Optional[dict] = None, question_penalty: str = ENGINE_DEFAULT_PENALTY,
    display_names: frozenset = frozenset(),
) -> str:
    """
    Deterministically build one complete <qtest>...</qtest> block from a
    QtestCaseSpec. `display_names` are the question variables holding a
    number shown with its zeros (display_variables()). `prts_by_name` ({name: PrtSpec}) is the question's own
    parsed PRTs, when the caller has the whole document — it makes every
    expectation derived-and-validated against the tree it tests (see
    _expected_block()). None falls back to expectation_default() on the
    edited question's PRTs in `note_prts_by_name`, or to the per-branch
    defaults for a qtest expanded alone. `question_penalty` is the
    question's own penalty (see effective_question_penalty()); left out, it
    is STACK's default for a question that states none.
    """
    lines = ["<qtest>", f"  <testcase>{testcase_number}</testcase>"]
    if spec.description.strip():
        lines.append(f"  <description>{escape(spec.description.strip())}</description>")
    for name, value in spec.inputs:
        lines.append(
            f"  <testinput>\n    <name>{name}</name>\n"
            f"    <value>{_qtest_input_value(value, display_names)}</value>\n  </testinput>"
        )
    for expect in spec.expects:
        prt = None
        if prts_by_name is not None:
            prt = prts_by_name.get(expect.prt_name)
            if prt is None:
                raise ValueError(
                    f"EXPECT {expect.prt_name}: this question declares no 'PRT {expect.prt_name}:' "
                    f"block, so the test could never run. Check the PRT name."
                )
        note_prt = (note_prts_by_name or {}).get(expect.prt_name)
        lines.append(_expected_block(expect, prt, note_prt, question_penalty))
    lines.append("</qtest>")
    return "\n".join(lines)


# --- Scores: every way a tree can end (2026-10-20) ---------------------------
#
# WHY SCORES ARE NEVER IMPLIED ANY MORE. Until 2026-10-20 a branch with no
# TRUESCORE scored 1 and one with no FALSESCORE 0, STACK's per-node default.
# On a node that recognises a MISTAKE ("forgot h0", "the derivative instead
# of the antiderivative") the true branch then gave the wrong answer full
# marks: 15 branches in 4 of the 6 questions of that day's live test (Opus
# and Sonnet alike), and once already on 2026-07-31, each time with the
# score simply left out and the node's DESCRIPTION naming the mistake. The
# qtests could not see it: since 2026-08-11 they read the expected score off
# the same tree. So every branch that decides the score states it, and a tree
# where no answer can reach full marks is refused (PROJECT_LOG.md 2026-10-20).
#
# WHICH BRANCHES DECIDE. With `=` (sets the score: STACK's default, and what
# this format writes unless told otherwise) only the branch where the tree
# ends counts: a later `=` overwrites anything before it (STACK's compiled
# PRT, prt.class.php: `%PRT_SCORE:%_TMP`). With `+`/`-` (a PRT built by
# adding and subtracting, a style a person may ask for in their rules) every
# branch on the way counts, so every branch states its score.


@dataclass
class ScoreRoute:
    """One way through a PRT: the (node, "T"/"F") branches taken, and the score it ends with."""
    steps: list
    score: Optional[float]   # None when a score on the way is a variable (known only when the question runs)


def _branch(node: PrtNodeSpec, branch: str) -> tuple:
    """(next node, score as written, score mode) of one branch."""
    if branch == "T":
        return node.truenext, node.truescore, node.truescoremode or "="
    return node.falsenext, node.falsescore, node.falsescoremode or "="


def score_routes(spec: PrtSpec) -> list:
    """
    Every route from the root (the node nothing points to) to a branch that ends the
    tree, with the score STACK would give: the running score starts at 0, `=`
    sets it, `+`/`-` add or subtract, and the result is kept between 0 and 1
    (prt.class.php). An unstated score counts as STACK's default (1 true,
    0 false), so the routes can be shown for any PRT, valid or not.
    """
    by_name = {node.name: node for node in spec.nodes}
    routes = []

    def walk(node, steps, score, seen):
        for branch in ("T", "F"):
            nxt, written, mode = _branch(node, branch)
            value = written if written is not None else ("1" if branch == "T" else "0")
            try:
                number = float(value)
            except (TypeError, ValueError):
                number = None
            new = None if score is None or number is None else (
                score + number if mode == "+" else score - number if mode == "-" else number
            )
            path = steps + [(node, branch)]
            if nxt is None or nxt not in by_name or nxt in seen:
                routes.append(ScoreRoute(path, None if new is None else max(0.0, min(1.0, new))))
            else:
                walk(by_name[nxt], path, new, seen | {nxt})

    # The root is the node no other node points to, as STACK finds it on save
    # (questiontype.php: the graph's one root), not the first in the list:
    # a Moodle-made PRT may list its nodes in any order.
    targets = {n for node in spec.nodes for n in (node.truenext, node.falsenext) if n is not None}
    roots = [node for node in spec.nodes if node.name not in targets] or spec.nodes[:1]
    if roots:
        walk(roots[0], [], 0.0, {roots[0].name})
    return routes


def _always_true(node: PrtNodeSpec) -> bool:
    """A node that only gives feedback, comparing 1 with 1: nobody takes its false branch (a build turned back for its score, evals t1 and t2)."""
    return (node.sans or "").strip().rstrip(";") == (node.tans or "").strip().rstrip(";") in ("1", "true")


def prt_score_problems(spec: PrtSpec) -> list:
    """
    Why this PRT's scores can't be trusted, as retry feedback ([] when they
    can): a branch that decides the score with none written, or no route that
    reaches full marks. See the comment above for which branches decide.
    """
    problems = []
    adds_up = not _scores_outright(spec)
    # A one-node `=` PRT can't hide the mistake: its node checks the answer,
    # so true is right (1) and false wrong (0), STACK's own defaults. The one
    # way to get it wrong, a lone node that recognises a mistake, leaves no
    # route to full marks, which the check below refuses. So the scores are
    # required where the bug lives: two or more nodes, or +/- scoring. (The
    # Author is told to write them everywhere; this is only what is refused.)
    must_state = adds_up or len(spec.nodes) > 1
    for node in spec.nodes if must_state else ():
        for branch, word in (("T", "TRUE"), ("F", "FALSE")):
            nxt, written, _mode = _branch(node, branch)
            if branch == "F" and _always_true(node):
                continue
            if written is None and (nxt is None or adds_up):
                where = "ends the tree" if nxt is None else "adds to the score (+/- mode)"
                problems.append(
                    f"PRT {spec.name} NODE {node.name}: the {word.lower()} branch {where}, so it must state "
                    f"{word}SCORE: 1 if an answer ending here is right (another form, follow-through), "
                    f"0 or a fraction if it is wrong, partly right or in the wrong form."
                )
    routes = score_routes(spec)
    if routes and all(route.score is not None for route in routes) and max(r.score for r in routes) < 1 - 1e-9:
        problems.append(
            f"PRT {spec.name}: no answer can reach full marks — every way the tree ends scores less than 1. "
            f"The branch that recognises the right answer must score 1."
        )
    return problems


def drop_repeated_hints(spec: PrtSpec) -> None:
    """
    A hint written on a branch that goes on, and again on a later node of the same route, is shown once for each:
    "Not quite: ..." three times over (the walk of 2026-12-28; the practice students sent the draft back for it).
    Only the last on the route keeps it: the one before says it nowhere else.
    """
    by_name = {node.name: node for node in spec.nodes}

    def later(name, text, seen) -> bool:
        """Every way on from node `name` shows `text`, or a hint of its own, before the tree ends."""
        node = by_name.get(name)
        if node is None or name in seen:
            return False
        told = [_plain(node.truefeedback), _plain(node.falsefeedback)]
        if text not in told:
            return False
        return all(own or later(nxt, text, seen | {name})
                   for own, nxt in zip(told, (node.truenext, node.falsenext)))

    for node in spec.nodes:
        for branch, nxt in (("truefeedback", node.truenext), ("falsefeedback", node.falsenext)):
            text = _plain(getattr(node, branch))
            if text and nxt is not None and later(nxt, text, {node.name}):
                setattr(node, branch, "")


def _plain(text: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", text or "").split())


def _node_test(node: PrtNodeSpec) -> str:
    """'node 0: Diff(ans2, ta2; options x)', the node's answer test as STACK runs it."""
    options = f"; options {node.testoptions}" if node.testoptions else ""
    return f"node {node.name}: {node.test}({node.sans}, {node.tans}{options})"


def describe_score_routes(spec: PrtSpec) -> str:
    """
    The PRT's answer test per node, then its routes as one line each, for a
    person or the Planner to check against what each node is for:
    "node 0 false → node 1 true (Forgot h0): 0".

    The tests come first (live test of 2026-10-20, afternoon): an Author
    swapped the plan's Diff for AlgEquiv and the Planner passed it, reading
    the XML. Named next to the scores, a swap is one glance away.
    """
    lines = [f"  {spec.name} tests: " + "; ".join(_node_test(node) for node in spec.nodes)]
    for route in score_routes(spec):
        parts = []
        for node, branch in route.steps:
            label = f"node {node.name} {'true' if branch == 'T' else 'false'}"
            parts.append(f"{label} ({node.description})" if node.description and (node, branch) == route.steps[-1] else label)
        score = "depends on a variable" if route.score is None else f"{route.score:g}"
        lines.append(f"  {spec.name}: {' → '.join(parts)}: {score}")
    return "\n".join(lines)


def inputs_graded_by(prt_spec_text: str, tests) -> set:
    """
    The names of the inputs some PRT node compares (its SANS) with one of
    `tests`. For the assembler's forbidfloat default: an input a numerical
    test grades must accept decimals. A PRT text that doesn't parse gives an
    empty set: expand_prt_qtest_spec() reports the error itself.
    """
    graded = set()
    try:
        for label, body in iter_top_level_blocks(prt_spec_text, {"PRT"}):
            for node in parse_prt_spec(label[len("PRT "):].strip(), body).nodes:
                if node.test in tests:
                    graded.add(node.sans.strip())
    except ValueError:
        return set()
    return graded


def expand_prt_qtest_spec(
    prt_spec_text: str, qtest_spec_text: str, notes_only: bool = False,
    question_penalty: str = ENGINE_DEFAULT_PENALTY, check_build_rules: bool = True,
    question_variables: str = "", once_a_hint: bool = False,
) -> tuple:
    """
    Turn the Author's compact PRT/QTEST spec text into real STACK XML — the one place this happens,
    called by agents/question_assembler.py's assemble_xml(). Each argument
    may hold more than one 'PRT <name>:'/'QTEST <n>:' block (a question with
    more than one input has one PRT per input, and usually several qtest
    cases) — returns (prt_xml, qtest_xml), each the concatenation of every
    block found, in the order it appears. Raises ValueError on anything
    unparseable, with a specific message — the same failure contract as
    agents/author_fields.py's own parsers, so a caller (agents/
    authoring_loop.py's retry loop) can feed it straight back as retry
    feedback without translating it first.

    `question_penalty` is the penalty of the question these qtests belong
    to, in 7-decimal form (see effective_question_penalty()) — what an
    outcome below full marks is expected to incur unless its node or the
    EXPECT line says otherwise. assemble_xml() passes 0 for a new question;
    an edit passes the edited question's own.

    `check_build_rules=False` skips the two refusals below (a test Moodle
    wouldn't save, and scores that can't be trusted): for
    agents/question_views.py's "can this PRT be represented?" round-trip,
    which asks about the format, not validity. An imported question whose
    NumRelative has no options must stay editable.

    `once_a_hint`: a new question's repeated hints are dropped (drop_repeated_hints); never in a
    question somebody already wrote.

    Splits each argument with iter_top_level_blocks(), filtered to only
    "PRT"/"QTEST" respectively — NOT the plain iter_labeled_blocks() — for
    the same reason agents/author_fields.py's own top-level split needs
    the filtered version: a PRT's body can itself contain header-shaped
    lines ('NODE 0:', 'FEEDBACKVARIABLES:'), which must stay embedded in
    that PRT's body, not be mistaken for a second, sibling PRT block.
    """
    prt_xmls = []
    prt_specs = []
    prt_blocks = list(iter_top_level_blocks(prt_spec_text, {"PRT"}))
    if prt_spec_text.strip() and not prt_blocks:
        raise ValueError(
            f"Could not find a 'PRT <name>:' header in the PRT spec: {prt_spec_text!r}."
        )
    for label, body in prt_blocks:
        prt_name = label[len("PRT "):].strip()
        spec = parse_prt_spec(prt_name, body)
        # A test Moodle would refuse to save (unknown, or missing its
        # options) is refused here, before the build: the local STACK-API
        # doesn't check it, so it would pass the build and fail on import,
        # or grade with STACKERROR_OPTION at run time (issue #24).
        if check_build_rules:
            problems = [f"PRT {prt_name} NODE {node.name}: {answer_test_problem(node.test, node.testoptions)}"
                        for node in spec.nodes if answer_test_problem(node.test, node.testoptions)]
            # Every branch that decides the score states it, and some answer
            # can reach full marks (see "Scores: every way a tree can end").
            # All of them at once: one retry round fixes them all.
            problems += prt_score_problems(spec)
            if problems:
                raise ValueError("\n".join(problems))
        if once_a_hint:
            drop_repeated_hints(spec)
        prt_specs.append(spec)
        prt_xmls.append(build_prt_xml(spec))

    # With the PRTs in hand, every qtest expectation is derived from — and
    # validated against — the tree it tests (see build_qtest_xml). A call
    # with no PRT text at all (question_views.py's and
    # question_fields_bridge.py's single-section round-trips) passes None,
    # keeping the per-branch defaults those paths were built on.
    prts_by_name = {spec.name: spec for spec in prt_specs} if prt_blocks else None
    # notes_only=True (2026-09-29): how an EDITED question's qtests are
    # written back (agents/question_fields_bridge.py). The PRTs supply a
    # node's custom answer note (a Moodle-made PRT expects e.g.
    # "prt1-5-T-case2", not "prt1-5-T") and, since 2026-10-02, the default
    # score of expectation_default(), the same one the qtests were rendered
    # against; never the strict derivation and validation of a new question.
    note_prts_by_name = None
    if notes_only:
        note_prts_by_name, prts_by_name = prts_by_name, None

    qtest_xmls = []
    qtest_blocks = list(iter_top_level_blocks(qtest_spec_text, {"QTEST"}))
    if qtest_spec_text.strip() and not qtest_blocks:
        raise ValueError(
            f"Could not find a 'QTEST <n>:' header in the QTEST spec: {qtest_spec_text!r}."
        )
    # `question_variables` (the question's own) says which variables hold a
    # number shown with its zeros: a recipe naming one is sent as written.
    display_names = display_variables(question_variables)
    for testcase_number, (label, body) in enumerate(qtest_blocks, start=1):
        qtest_xmls.append(build_qtest_xml(
            testcase_number, parse_qtest_spec(body, needs_input=not notes_only), prts_by_name, note_prts_by_name, question_penalty,
            display_names=display_names,
        ))

    return "\n\n".join(prt_xmls), "\n\n".join(qtest_xmls)
