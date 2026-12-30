"""
The hand editor's PRT form, as plain logic: Moodle's PRT settings and one
block per node, the changes a person makes to them (add node, delete node,
set a field), and the tree as data for a drawing.

Moved here from ui/prt_editor.py for the web app (2026-10-07, phase 1 step
2), so the dev UI's Streamlit form and the web app's page share ONE parser
and one set of rules (tech plan section 11, "PRT editor served from the
server's parser": no TypeScript copy to drift). ui/prt_editor.py keeps the
Streamlit widgets and imports everything below from here.

THE CONTRACT, as before: a PRT is kept as its spec text (the text the
Author reads and writes, agents/prt_qtest_format.py). Every change parses
that text, applies one operation, and writes the text back, so undo, the
preview and Save work on text exactly as they did.

WHY (Michele, 2026-09-29): the panel showed each PRT as its compact spec
text, "completely unusable for a human user; the way Moodle does it is way
more clear".
"""

import copy
import textwrap
from typing import Optional

from agents.answer_tests import ANSWER_TEST_TABLE, REQUIRED
from agents.prt_qtest_format import (
    PrtNodeSpec,
    PrtSpec,
    answer_note,
    format_prt_spec_body,
    input_name_for_prt,
    parse_prt_spec,
)

# Moodle's answer tests, in the order its form lists them (read from the
# saved STACK edit page, 2026-09-29): (value stored in the XML, label shown).
# (code, Moodle's label), AlgEquiv first and the rest by label, as Moodle's
# own menu lists them. Derived from agents/answer_tests.py, the one table.
ANSWER_TESTS = [("AlgEquiv", "AlgEquiv")] + sorted(
    ((code, entry.label) for code, entry in ANSWER_TEST_TABLE.items() if code != "AlgEquiv"),
    key=lambda pair: pair[1].lower(),
)
SCORE_MODES = ["=", "+", "-"]
FEEDBACK_STYLES = [("0", "Formative"), ("1", "Standard"), ("2", "Compact"), ("3", "Symbol only")]

# The answer tests that need Test options, and what goes there (Moodle won't
# save the question without it). Until 2026-10-19 a hand-kept list that
# missed six tests; now derived from the one table.
TEST_OPTIONS_NEEDED = {
    code: entry.what for code, entry in ANSWER_TEST_TABLE.items() if entry.options == REQUIRED
}


# --- The changes: PrtSpec in, PrtSpec out -----------------------------------


def add_node(spec: PrtSpec) -> PrtSpec:
    """
    `spec` with one more node at the end, numbered one above the highest
    number in use and not yet connected to any other (like Moodle's "Add
    node"). It starts as a copy of the last node's comparison — the next node
    usually compares the same answer — with no scores, routing or feedback.
    """
    new = copy.deepcopy(spec)
    last = new.nodes[-1]
    # Scores written out, as Moodle's form starts a node: since 2026-10-20 a
    # branch that ends the tree must state its score (prt_score_problems).
    new.nodes.append(PrtNodeSpec(
        test=last.test, sans=last.sans, tans=last.tans, testoptions=last.testoptions,
        name=max(node.name for node in new.nodes) + 1, truescore="1", falsescore="0",
    ))
    return new


def delete_node(spec: PrtSpec, position: int) -> PrtSpec:
    """
    `spec` without the node at `position` in the list. The other nodes keep
    their numbers, as in Moodle, so routing needs no renumbering: only a
    branch that went to the deleted node changes, and it now stops. Refuses
    to delete the last node left (a PRT needs one — delete the PRT instead).
    """
    if len(spec.nodes) <= 1:
        raise ValueError("A PRT needs at least one node — delete the PRT instead.")
    new = copy.deepcopy(spec)
    removed = new.nodes.pop(position).name
    for node in new.nodes:
        for attr in ("truenext", "falsenext"):
            if getattr(node, attr) == removed:
                setattr(node, attr, None)
    return new


def set_prt_setting(spec: PrtSpec, attr: str, value) -> PrtSpec:
    """`spec` with one PRT-level setting changed; a value at STACK's default is stored as "not stated"."""
    new = copy.deepcopy(spec)
    if attr == "feedbackvariables":
        new.feedbackvariables = value
    elif attr == "value":
        new.value = value.strip() or None
    else:  # autosimplify, feedbackstyle — "1" is STACK's default for both
        new_value = str(value)
        setattr(new, attr, None if new_value == "1" else new_value)
    return new


def set_node_field(spec: PrtSpec, index: int, attr: str, value) -> PrtSpec:
    """
    `spec` with one field of the node at list position `index` changed, normalised the way the
    spec text writes it: an empty score/penalty/answer note means "not
    stated", "=" is the default score mode, an answer note equal to STACK's
    automatic one is left automatic, quiet is "1" or nothing.
    """
    new = copy.deepcopy(spec)
    node = new.nodes[index]
    if attr in ("truenext", "falsenext"):
        setattr(node, attr, value)
    elif attr == "quiet":
        node.quiet = "1" if value else None
    elif attr in ("truescoremode", "falsescoremode"):
        setattr(node, attr, None if value == "=" else value)
    elif attr in ("truescore", "falsescore", "truepenalty", "falsepenalty"):
        setattr(node, attr, value.strip() or None)
    elif attr in ("trueanswernote", "falseanswernote"):
        automatic = answer_note(spec.name, node.name, "T" if attr.startswith("true") else "F")
        setattr(node, attr, None if value.strip() in ("", automatic) else value.strip())
    elif attr == "test":
        node.test = value or "AlgEquiv"
    elif attr == "sans":
        node.sans = value.strip() or input_name_for_prt(spec.name)
    else:  # tans, description, testoptions, truefeedback, falsefeedback
        setattr(node, attr, value.strip() if attr in ("tans", "description", "testoptions") else value)
    return new


def next_node_choices(spec: PrtSpec, index: int) -> list:
    """Where a branch of the node at position `index` can go: None (stop) or any other node's number."""
    return [None] + [node.name for i, node in enumerate(spec.nodes) if i != index]


def unreachable_nodes(spec: PrtSpec) -> list:
    """
    Numbers of the nodes no branch leads to — worth a warning, as Moodle
    gives. The first node in the list is where the tree starts, so it never
    counts.
    """
    targets = {t for n in spec.nodes for t in (n.truenext, n.falsenext) if t is not None}
    return [node.name for node in spec.nodes[1:] if node.name not in targets]


def undescribed_nodes(spec: PrtSpec) -> list:
    """
    Numbers of the nodes with no description. The web editor says how many
    in ONE quiet line per tree, never a warning per node, and never blocks a
    save (Michele, 2026-10-07, the mockup review's D3).
    """
    return [node.name for node in spec.nodes if not node.description.strip()]


# --- The tree, for a drawing ---------------------------------------------------


def _branch_end_label(node: PrtNodeSpec, prefix: str) -> str:
    mode = getattr(node, prefix + "scoremode") or "="
    score = getattr(node, prefix + "score")
    if score is None:
        score = "1" if prefix == "true" else "0"
    return f"{mode}{score}"


def node_caption(spec: PrtSpec, node: PrtNodeSpec) -> str:
    """
    What a node does, for a drawing (Michele, 2026-10-06): its description,
    or, when it has none, the test it runs, e.g. "AlgEquiv(ans1, ta)".
    """
    sans = node.sans or input_name_for_prt(spec.name)
    return " ".join((node.description.strip() or f"{node.test}({sans}, {node.tans})").split())


def _node_caption(node: PrtNodeSpec) -> str:
    """node_caption() wrapped to short lines and escaped for a Graphviz label (the dev UI's drawing)."""
    text = node.description.strip() or f"{node.test}({node.sans}, {node.tans})"
    wrapped = textwrap.wrap(" ".join(text.split()), width=28) or [""]
    return "\\n".join(line.replace("\\", "\\\\").replace('"', '\\"') for line in wrapped)


def tree_dot(spec: PrtSpec) -> str:
    """
    The PRT as a Graphviz diagram, like the one Moodle draws: nodes numbered
    from 1, T/F edges, the score where a branch stops; plus, beside each
    node, what it checks (_node_caption). Drawn by the dev UI.
    """
    lines = [
        "digraph prt {",
        '  rankdir=TB; forcelabels=true; node [shape=circle, fontsize=11]; edge [fontsize=10];',
    ]
    for node in spec.nodes:
        i = node.name
        lines.append(f'  n{i} [label="{i + 1}", xlabel="{_node_caption(node)}"];')
        for prefix, colour in (("true", "#2e7d32"), ("false", "#c62828")):
            letter = prefix[0].upper()
            target = getattr(node, prefix + "next")
            if target is None:
                lines.append(f'  s{i}{letter} [shape=plaintext, label="{_branch_end_label(node, prefix)}"];')
                lines.append(f'  n{i} -> s{i}{letter} [label="{letter}", color="{colour}"];')
            else:
                lines.append(f'  n{i} -> n{target} [label="{letter}", color="{colour}"];')
    lines.append("}")
    return "\n".join(lines)


def _score_change(node: PrtNodeSpec, prefix: str, goes_on: bool) -> str:
    """
    The change a branch makes to the score, as the drawing writes it: "= 1",
    "+ 0.3"; "" for a "+ 0" or "- 0" on a branch that goes on (it changes
    nothing). An "=" always shows: it resets the score.
    """
    mode = getattr(node, prefix + "scoremode") or "="
    score = getattr(node, prefix + "score")
    if score is None:
        score = "1" if prefix == "true" else "0"
    if goes_on and mode in ("+", "-"):
        try:
            if float(score) == 0:
                return ""
        except ValueError:
            pass
    return f"{mode} {score}"


def tree_data(spec: PrtSpec) -> dict:
    """
    The tree as data for the web page to draw (tech plan section 11: the
    graph as data, rendered in the browser). Nodes in list order; each says
    its Moodle number (name + 1), what it checks, whether that is a
    description, and where each branch goes as a POSITION in the list (or
    None: it stops) with the score change it makes.
    """
    position_of = {node.name: i for i, node in enumerate(spec.nodes)}
    unreachable = set(unreachable_nodes(spec))
    nodes = []
    for node in spec.nodes:
        branches = {}
        for prefix, letter in (("true", "T"), ("false", "F")):
            target = getattr(node, prefix + "next")
            goes_to = position_of.get(target)
            branches[letter] = {"next": goes_to, "change": _score_change(node, prefix, goes_to is not None)}
        nodes.append({
            "number": node.name + 1,
            "caption": node_caption(spec, node),
            "described": bool(node.description.strip()),
            "unreachable": node.name in unreachable,
            "branches": branches,
        })
    return {"nodes": nodes}


# --- The whole form, as data -------------------------------------------------------


def _node_data(spec: PrtSpec, node: PrtNodeSpec) -> dict:
    data = {
        "number": node.name + 1,
        "test": node.test,
        "sans": node.sans or input_name_for_prt(spec.name),
        "tans": node.tans,
        "testoptions": node.testoptions,
        "testoptions_needed": TEST_OPTIONS_NEEDED.get(node.test, ""),
        "quiet": node.quiet == "1",
        "description": node.description,
    }
    for prefix, letter in (("true", "T"), ("false", "F")):
        data[prefix] = {
            "scoremode": getattr(node, prefix + "scoremode") or "=",
            "score": getattr(node, prefix + "score") or "",
            "default_score": "1" if prefix == "true" else "0",
            "penalty": getattr(node, prefix + "penalty") or "",
            "next": getattr(node, prefix + "next"),
            "answernote": getattr(node, prefix + "answernote") or "",
            "automatic_note": answer_note(spec.name, node.name, letter),
            "feedback": getattr(node, prefix + "feedback"),
        }
    return data


def prt_form(prt_name: str, body: str, change: Optional[dict] = None) -> dict:
    """
    The PRT form for one PRT section: `body` is its spec text; `change`, if
    given, is one operation to apply first:
      {"kind": "node", "index": i, "attr": "truescore", "value": "0.5"}
      {"kind": "setting", "attr": "value", "value": "2"}
      {"kind": "add_node"}
      {"kind": "add_node", "after": i, "attr": "falsenext"}: that branch of node i goes to it
      {"kind": "delete_node", "index": i}
    Returns {"body": the spec text (changed), "settings", "nodes", "tree",
    "unreachable", "undescribed", "answer_tests", "score_modes",
    "feedback_styles"}: everything the page draws. A node's "next" is a node
    NAME (Moodle's number minus one), as the spec keeps it. Raises
    ValueError when the text doesn't read as a PRT, or the change can't be
    made; the page then shows the plain text box so it can be repaired.
    """
    # A node with no model answer yet (a blank question) shows as an empty field, as in Moodle.
    spec = parse_prt_spec(prt_name, body, require_tans=False)
    if change:
        kind = change.get("kind")
        if kind == "node":
            index = int(change["index"])
            if not 0 <= index < len(spec.nodes):
                raise ValueError(f"There is no node at position {index}.")
            value = change.get("value")
            attr = str(change["attr"])
            if value is None and attr not in ("truenext", "falsenext"):
                value = ""  # only a branch's Next may be None (it stops)
            spec = set_node_field(spec, index, attr, value)
        elif kind == "setting":
            spec = set_prt_setting(spec, str(change["attr"]), change.get("value") or "")
        elif kind == "add_node":
            spec = add_node(spec)
            if change.get("after") is not None:
                after, attr = int(change["after"]), str(change.get("attr"))
                if not 0 <= after < len(spec.nodes) - 1 or attr not in ("truenext", "falsenext"):
                    raise ValueError("A new node can only follow a branch of a node in this tree.")
                spec = set_node_field(spec, after, attr, spec.nodes[-1].name)
        elif kind == "delete_node":
            index = int(change["index"])
            if not 0 <= index < len(spec.nodes):
                raise ValueError(f"There is no node at position {index}.")
            spec = delete_node(spec, index)
        else:
            raise ValueError(f"Unknown change to a PRT: {kind!r}.")
        body = format_prt_spec_body(spec)
        spec = parse_prt_spec(prt_name, body, require_tans=False)  # what the text now says, exactly
    return {
        "body": body,
        "settings": {
            "value": spec.value or "",
            "autosimplify": spec.autosimplify or "1",
            "feedbackstyle": spec.feedbackstyle or "1",
            "feedbackvariables": spec.feedbackvariables,
        },
        "nodes": [_node_data(spec, node) for node in spec.nodes],
        "names": [node.name for node in spec.nodes],
        "tree": tree_data(spec),
        "unreachable": [name + 1 for name in unreachable_nodes(spec)],
        "undescribed": [name + 1 for name in undescribed_nodes(spec)],
        "answer_tests": ANSWER_TESTS,
        "score_modes": SCORE_MODES,
        "feedback_styles": FEEDBACK_STYLES,
    }
