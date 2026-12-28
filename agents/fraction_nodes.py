"""
"One fraction in lowest terms", put right in the marking by code.

WHY. Haiku's Author, asked for a sum of fractions in simplest form, kept writing a second node that could never say no:
the same AlgEquiv the first node had just answered, or LowestTerms alone, which passes 1/7+1/5 because every fraction
in it is in lowest terms. Sent back with the reason, it sometimes wrote the same again (live tries, 2026-12-28).

WHAT IT DOES. Where the right value (AlgEquiv, true) leads to such a node, a SingleFrac node goes in between and the node
itself asks LowestTerms: STACK's two tests that together say "one fraction, reduced". The new node's "no" is the old one's,
score and hint, so no word is written here and the hint stays in the question's language. The old node keeps its answer
notes, so the author's own tests still name the right end. Nothing else is touched. The caller checks the result with
STACK and keeps it only when it marks no worse and every test passes (agents/guide_work.py, _written).
"""

import re

_NODE = re.compile(r"[ \t]*<node>.*?</node>\s*?\n?", re.S)


def _field(node: str, tag: str) -> str:
    found = re.search(rf"<{tag}>(.*?)</{tag}>", node, re.S)
    text = found.group(1).strip() if found else ""
    return re.sub(r"^<!\[CDATA\[(.*)\]\]>$", r"\1", text, flags=re.S).strip()


def _with(node: str, tag: str, value: str) -> str:
    return re.sub(rf"<{tag}>.*?</{tag}>", lambda _: f"<{tag}>{value}</{tag}>", node, count=1, flags=re.S)


def _same(one: str, other: str) -> bool:
    return "".join(one.split()) == "".join(other.split())


def _one_tree(prt: str) -> str:
    nodes = [m.group(0) for m in _NODE.finditer(prt)]
    named = {_field(node, "name"): node for node in nodes}
    if not named or not all(name.isdigit() for name in named):
        return prt
    for first in nodes:
        then = named.get(_field(first, "truenextnode"))
        if _field(first, "answertest") != "AlgEquiv" or not then or not _same(_field(first, "sans"), _field(then, "sans")):
            continue
        test = _field(then, "answertest")
        if test != "LowestTerms" and not (test == "AlgEquiv" and _same(_field(first, "tans"), _field(then, "tans"))):
            continue
        if sum(_field(node, side) == _field(then, "name") for node in nodes for side in ("truenextnode", "falsenextnode")) != 1:
            continue    # reached another way too: the new node would stand on one road only
        number = max(map(int, named)) + 1
        single = _with(_with(_with(then, "name", str(number)), "answertest", "SingleFrac"), "tans", _field(first, "tans"))
        single = _with(single, "description", "Is it one fraction?")
        for side, mark in (("true", "T"), ("false", "F")):
            single = _with(single, f"{side}answernote", f"{_field(prt, 'name')}-{number + 1}-{mark}")
        single = _with(single, "truenextnode", _field(then, "name"))
        single = re.sub(r"(<truefeedback[^>]*>\s*)<text>.*?</text>", r"\1<text></text>", single, count=1, flags=re.S)
        lowest = _with(_with(then, "answertest", "LowestTerms"), "description", "Is it in lowest terms?")
        return (prt.replace(first, _with(first, "truenextnode", str(number)), 1).replace(then, lowest + single, 1))
    return prt


def one_reduced_fraction(xml: str) -> str:
    """The question with the pair of nodes put in, tree by tree; the same text when there is no such node."""
    return re.sub(r"<prt>.*?</prt>", lambda m: _one_tree(m.group(0)), xml or "", flags=re.S)
