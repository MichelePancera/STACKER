"""
The answer a teacher's document gives, typed into the question made from it, and what STACK makes of it.

WHY. A teacher brings a sheet whose printed answers they don't trust (evals T15, 2026-12-29 and 30, twice): the question came
out right, the sheet's wrong answer was never mentioned, and the doubt they came with was still there. Two answers worked
out apart, the sheet's and the question's, are the cheapest check there is of both.

HOW. The solver, which types answers into a question it sees only as a student does, is handed the document's answer to type
as it stands; STACK marks it. No AI says who is right: code says only that they differ, twice in a row, and the teacher looks.
Only a question that keeps the printed numbers can be asked this.
"""

import re
from typing import Callable, Optional

SOLVER = "solver"
# Agent-facing wording: a DRAFT for Michele (2026-12-30).
MESSAGE = """The question, as you see it:

{view}

Somebody has answered it already. Don't solve it: type their answer into the boxes as it stands, right or wrong, only put into STACK's syntax. A box their answer says nothing about: leave its line out.

Their answer:
{answer}"""
_LINE = re.compile(r"^\W*(\w+)\W*?\s*:\s*(.+?)\s*$", re.M)

AGREES = "The document's own answer gets full marks"


def _ask(message: str) -> str:
    from agents.backend_router import build_backend
    from agents.definitions import agent_prompt
    reply = build_backend(agent_name=SOLVER).generate(system_prompt=agent_prompt(SOLVER), user_message=message, agent_label=SOLVER, strip_code_fence=False)
    return getattr(reply, "text", "") or ""


def compared(xml: str, answer: str, client, ask: Optional[Callable] = None) -> dict:
    """
    {"agrees": True}, {"agrees": False, "words": what to tell the teacher}, or {} when it can't tell: an answer that leaves a
    box out, one STACK can't read, STACK or the AI not answering. A check that fails stops nothing.
    """
    from agents.student_view import BlindQuestion
    if not answer.strip():
        return {}
    try:
        question = BlindQuestion(xml, client)
        view, told = question.show(1), {}
        if view.startswith("Error") or not question._inputs:
            return {}
        for _ in range(2):   # a slip in the typing isn't the sheet's mistake
            typed = {n: v.strip("` ") for n, v in _LINE.findall((ask or _ask)(MESSAGE.format(view=view, answer=answer))) if n in question._inputs}
            if set(typed) != set(question._inputs):
                return {}
            marked = question.marks(typed, question._seeds[0])
            if not marked or not marked[2] or not marked[0]:
                return {}
            if all(score >= 1 for score in marked[0].values()):
                return {"agrees": True}
            told = {"typed": ", ".join(typed.values()), "some": any(score > 0 for score in marked[0].values())}
    except Exception:  # noqa: BLE001 - only a check
        return {}
    return {"agrees": False, "words": f"The document's own answer, {told['typed']}, gets {'only some of the' if told['some'] else 'no'} marks here. "
                                      "One of the two is wrong, so work it out before you add it"}
