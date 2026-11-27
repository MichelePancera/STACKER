"""
Where a response tree starts: Moodle and the STACK-API disagree when its root isn't the first node listed.

Read in STACK's source (2026-11-27, the community banks' pass, issue #74):
- Moodle, saving or importing a question, takes the root from the links: the node no other node points to
  (questiontype.php, `$graph->get_roots()`), whatever the order.
- The STACK-API has no root (api/util/StackQuestionLoader.php sets `firstnodename = null`), so it starts from the
  first node listed (stack/prt.class.php: "we need to guess the firstnode if it is not defined").
A tree whose root is listed second works in Moodle and grades wrongly on the STACK-API, so in STACKER and in a
PreTeXt book: right answers got 0 (three partial-fraction questions of STACK's library, 2026-11-26; 9 trees in 7 of
the 1,919 questions of the community's banks). Listing the root first changes nothing in Moodle.
"""

import re

_PRT = re.compile(r"<prt>.*?</prt>", re.S)
_NODE = re.compile(r"<node>.*?</node>", re.S)
_NAME = re.compile(r"<name>\s*(.*?)\s*</name>", re.S)
_NEXT = re.compile(r"<(?:true|false)nextnode>\s*(.*?)\s*</(?:true|false)nextnode>", re.S)


def roots(prt_xml: str) -> list:
    """The names of a tree's nodes no other node points to, in the order listed (one, in a well-formed tree)."""
    nodes = _NODE.findall(prt_xml)
    targets = {t for node in nodes for t in _NEXT.findall(node)}
    return [name for name in (_NAME.search(node).group(1) for node in nodes) if name not in targets]


def misplaced_roots(xml: str) -> list:
    """(tree, its root, the node listed first) for every tree whose single root isn't listed first."""
    found = []
    for prt in _PRT.findall(xml):
        nodes = _NODE.findall(prt)
        tree_roots = roots(prt)
        first = _NAME.search(nodes[0]).group(1) if nodes else ""
        if len(tree_roots) == 1 and tree_roots[0] != first:
            found.append((_NAME.search(prt).group(1), tree_roots[0], first))
    return found


def root_first(xml: str) -> tuple:
    """(the question with every tree's single root listed first, the trees changed). Nothing else moves."""
    changed = []

    def fix(match):
        prt = match.group(0)
        nodes = _NODE.findall(prt)
        tree_roots = roots(prt)
        if not nodes or len(tree_roots) != 1 or _NAME.search(nodes[0]).group(1) == tree_roots[0]:
            return prt
        root = next(node for node in nodes if _NAME.search(node).group(1) == tree_roots[0])
        start = prt.index(nodes[0])
        rest = prt[start:].replace(root, "\0", 1)
        rest = re.sub(r"\n?[ \t]*\0", "", rest, count=1)
        indent = re.search(r"[ \t]*$", prt[:start]).group(0)
        changed.append(_NAME.search(prt).group(1))
        return prt[:start] + root + "\n" + indent + rest

    return _PRT.sub(fix, xml), changed
