"""
One block of red entries per wrong matrix, not one per node (the planner bench, 2026-11-06; PROJECT_LOG.md
of that day).

WHY. AlgEquiv on two matrices adds feedback of its own when they differ: the student's matrix with the
entries that differ underlined in red (ATMatrix, stackmaxima.mac). B75 on Haiku compared ans_ab with the
right product, then with two mistakes, none of them QUIET: a wrong matrix got three blocks, each underlined
against a different matrix, so they disagreed ("only (1,2) is wrong", then "all four are"). Both students
found it; STACK's checks and the qtests can't see feedback. The bank's own version has QUIET on the
mistake nodes.

WHAT IT DOES. For each PRT, each way through the tree (agents/prt_qtest_format.score_routes) that leaves two
or more AlgEquiv (or AlgEquivNouns) nodes false on the same matrix input, none of them QUIET, is a problem:
the Author is asked to put QUIET: 1 on the nodes comparing with a mistake. On an edit only the PRTs the
edit changes are checked, as for agents/silent_marks.py.
"""

import re

from agents.author_fields import parse_author_fields
from agents.prt_qtest_format import parse_prt_spec, score_routes
from agents.text_sections import iter_top_level_blocks

# The answer tests that reach ATMatrix, the one that underlines the entries (stackmaxima.mac, ATAlgEquivfun).
_MATRIX_TESTS = {"algequiv", "algequivnouns"}


# TWO ANSWERS COMPARED AS ONE LIST, `[ans2, ans3]` with `[y0, x0]` to catch values swapped (Careful on Sonnet 5.6,
# 2026-12-30): AlgEquiv on lists and sets underlines the "wrong entries" in red too, and there it fails for every right
# answer, which then read "The entries underlined in red below are those that are incorrect" beside "Both values are
# correct". The student typed no list, so STACK's words about one never help: code makes such a node quiet.
#
# TRUE OR FALSE, `famok` with `true` (Careful on Haiku, T31, 2026-12-30): when the variable can't be worked out for an
# answer, STACK adds "Your answer should be an equation, inequality or a logical combination...", once per node. The
# author couldn't find where it came from in two rounds, and the lecturer quieted four nodes by hand.
_NODE = re.compile(r"^NODE \d+:")
_LIST_TESTS = _MATRIX_TESTS | {""}


def quiet_own_lists(text: str, existing_text: str = "") -> tuple:
    """(the fields, what was changed): QUIET: 1 on every node that compares a list or set the question makes of its boxes, or a true or false it worked out."""
    if "\nPRT " not in f"\n{text or ''}":
        return text, []
    unchanged = {body.strip() for body in _existing_prts(existing_text).values()}
    fixes = []
    for label, body in _prt_blocks(text).items():
        if body.strip() in unchanged:
            continue
        lines, out, node = body.split("\n"), [], []

        def close():
            at = next((i for i, line in enumerate(node) if line.startswith("SANS:")), None)
            test = next((line.split(":", 1)[1].strip().lower() for line in node if line.startswith(("TEST:", "ANSWERTEST:"))), "")
            if at is not None and test in _LIST_TESTS and not any(line.startswith("QUIET:") for line in node):
                sans = node[at].split(":", 1)[1].strip()
                tans = next((line.split(":", 1)[1].strip().lower() for line in node if line.startswith("TANS:")), "")
                if tans in ("true", "false"):
                    node.insert(at + 1, "QUIET: 1")
                    fixes.append(f"{label}, {node[0].rstrip(':')}: QUIET: 1, so STACK's words about equations aren't shown for a true or false the question worked out")
                    out.extend(node)
                    node.clear()
                    return
                made = re.search(rf"(?:^|[;\n])\s*{re.escape(sans)}\s*:(?![:=])\s*([\[{{])", body)
                if sans[:1] in ("[", "{") or (made and re.fullmatch(r"[A-Za-z_]\w*", sans)):
                    node.insert(at + 1, "QUIET: 1")
                    fixes.append(f"{label}, {node[0].rstrip(':')}: QUIET: 1, so STACK's red \"wrong entries\" isn't shown for a list the student didn't type")
            out.extend(node)
            node.clear()

        for line in lines:
            if _NODE.match(line):
                close()
            node.append(line)
        close()
        text = text.replace(body, "\n".join(out), 1)
    return text, fixes


def _prt_blocks(prt_spec: str) -> dict:
    try:
        return {label: body for label, body in iter_top_level_blocks(prt_spec or "", {"PRT"})}
    except ValueError:
        return {}


def _existing_prts(existing_text: str) -> dict:
    if not (existing_text or "").strip():
        return {}
    try:
        return _prt_blocks(parse_author_fields(existing_text).prt_spec)
    except ValueError:
        return {}


def repeated_matrix_feedback_problems(text: str, existing_text: str = "") -> list:
    """One line per PRT where a wrong matrix gets STACK's red entries from more than one node ([] when none does)."""
    try:
        fields = parse_author_fields(text)
    except ValueError:
        return []  # the local checks report fields that don't parse
    matrices = {spec.name: spec.tans.strip() for spec in fields.inputs if spec.type.strip().lower() == "matrix"}
    if not matrices:
        return []
    unchanged = _existing_prts(existing_text)
    problems = []
    for label, body in _prt_blocks(fields.prt_spec).items():
        if unchanged.get(label, "").strip() == body.strip():
            continue
        try:
            spec = parse_prt_spec(label[len("PRT "):].strip(), body, require_tans=False)
        except ValueError:
            continue  # the format check reports it
        loud = {}  # input -> the nodes that underline it on some route, in tree order
        for route in score_routes(spec):
            by_input = {}
            for node, branch in route.steps:
                if (branch == "F" and node.test.strip().lower() in _MATRIX_TESTS and node.sans.strip() in matrices
                        and (node.quiet or "0").strip() != "1"):
                    by_input.setdefault(node.sans.strip(), []).append(node)
            for name, nodes in by_input.items():
                if len(nodes) > 1:
                    for node in nodes:
                        if node not in loud.setdefault(name, []):
                            loud[name].append(node)
        for name, nodes in loud.items():
            right = [node for node in nodes if node.tans.strip() == matrices[name]]
            to_quiet = [node for node in nodes if node not in right] if right else nodes[1:]
            listed = ", ".join(str(node.name) for node in nodes)
            problems.append(
                f"PRT {spec.name}: a wrong {name} that fails nodes {listed} gets STACK's block of red entries "
                f"from each (AlgEquiv on a matrix adds its own, underlined against that node's TANS), so the "
                f"student sees {len(nodes)} blocks that disagree. Write QUIET: 1 on node"
                f"{'s' if len(to_quiet) > 1 else ''} {', '.join(str(node.name) for node in to_quiet)}, the "
                f"mistake{'s' if len(to_quiet) > 1 else ''}, and leave it off the node comparing with the "
                f"right answer."
            )
    return problems
