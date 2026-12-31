"""
How a question marks an answer, as rows to read: each response tree, each of its nodes, what it compares, and what
happens either way (marks, the next node, the words the student gets). Shown folded under "Try it as a student" wherever
a question is, so a lecturer reads the marking without opening the editor (2026-12-30: two STACK experts asked for the
tree beside a question they were about to accept, and only Edit had it).

Read from the question's own XML, so it is what STACK runs, not what a plan or an agent says of it.
"""

import html
import re

from agents.question_model import parse_question_xml

_STOPS = ("", "-1")


def _words(content) -> str:
    text = getattr(content, "content", "") if content is not None else ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(text or ""))).strip()


def _number(index: str) -> str:
    """A node as Moodle numbers it: its name plus 1."""
    return str(int(index) + 1) if index.strip().isdigit() else index


def _short(value: str) -> str:
    """"1.0000000", as Moodle writes it, is "1"."""
    value = value.strip()
    return (value.rstrip("0").rstrip(".") or "0") if re.fullmatch(r"\d+\.\d+", value) else value


def _branch(branch, right: bool) -> dict:
    mode, score = branch.score_mode.strip() or "=", _short(branch.score) or ("1" if right else "0")
    goes_on = branch.next_node.strip() not in _STOPS
    # A node that goes on and adds nothing changes no mark: saying "+ 0" on each would hide the ones that do.
    changes = not (goes_on and mode in "+-" and score.strip("0.") == "")
    return {"marks": (score if mode == "=" else f"{mode} {score}") if changes else "",
            "next": _number(branch.next_node) if goes_on else None, "feedback": _words(branch.feedback)}


def variables(xml: str) -> str:
    """The question variables as their author wrote them (T36, 2026-12-31: "I'd need to see the tree and the variables up front")."""
    found = parse_question_xml(xml).question_variables
    return found.content.strip() if found else ""


def marking(xml: str) -> list:
    """[{"name", "value", "variables", "nodes": [{"number", "description", "test", "options", "student", "right", "yes", "no"}]}]"""
    return [{
        "name": prt.name, "value": _short(prt.value) or "1", "variables": prt.feedback_variables.strip(),
        "nodes": [{
            "number": _number(node.index), "description": node.description.strip(), "test": node.answer_test,
            "options": node.test_options.strip(), "student": node.sans.strip(), "right": node.tans.strip(),
            "yes": _branch(node.true_branch, True), "no": _branch(node.false_branch, False),
        } for node in prt.nodes],
    } for prt in parse_question_xml(xml).prts]
