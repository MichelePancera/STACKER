"""A form of Small steps (agents/question_form.py) and a stand-in for STACK's engine that finds nothing wrong with one."""

import re

from agents import question_form
from agents.stack_api_client import StackApiCheckResult

FORM = r"""VALUES:
a | -5..5 not 0
b | 1..10
COMPUTED:
fx | a*x^2+b*x
TEXT:
<p>Differentiate \(f(x) = {@fx@}\) with respect to \(x\). [[ans1]]</p>
BOX ans1: algebraic
ANSWER: diff(fx, x)
CHECK: value
RIGHT: <p>Right.</p>
MISTAKE: a*x+b | 0 | <p>Bring the exponent down.</p>
OTHERWISE: <p>Differentiate term by term.</p>
SOLUTION:
<p>\(f'(x) = {@diff(fx, x)@}\).</p>
"""


class FormEngine:
    """Answers the form's own check with "every draw is fine", its worked solution reaching the answer; and a question with its seed."""

    def __init__(self, solution: str = ""):
        self.solution, self.renders = solution, 0

    def render(self, xml):
        self.renders += 1
        if "FORMREPORT" in xml:
            drawn = max(1, xml.count("], [") + 1)
            looks = "".join("1" if look[0] == "reaches" else "." for look in question_form.looks(question_form.parse_form(FORM)))
            rows = ";;".join(f"{k}####answer {k}##{'.' * 60}##{looks}" for k in range(1, min(drawn, 40) + 1))
            return {"questionrender": f"<p>FORMREPORT[{drawn}@@@@{rows}]FORMREPORT</p>"}, None
        seed = re.search(r"<deployedseed>(\d+)<", xml)
        return {"questionrender": f"<p>Differentiate (variant {seed.group(1) if seed else ''})</p>",
                "questionsamplesolutiontext": self.solution}, None

    def test(self, xml):
        return None, "no engine in the tests"

    def check_question(self, xml):
        return StackApiCheckResult(passed=True, messages=["All checks passed."])
