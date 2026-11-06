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

from agents.author_fields import parse_author_fields
from agents.prt_qtest_format import parse_prt_spec, score_routes
from agents.text_sections import iter_top_level_blocks

# The answer tests that reach ATMatrix, the one that underlines the entries (stackmaxima.mac, ATAlgEquivfun).
_MATRIX_TESTS = {"algequiv", "algequivnouns"}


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
