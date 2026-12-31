"""
A stand-in web-app server for browser tests (2026-10-07): the real API
(webapp/server/app.py) over things that cost nothing and touch nothing real.

    python -m webapp.server.standin --port 8765
    python -m webapp.server.standin --port 8765 --stack-down

WHAT IS STOOD IN, AND WHY EACH IS SAFE:
- THE BANKS: two throwaway git repos built at start-up in a temporary
  folder, each with its own local bare "origin" (so the browser's one
  download, `git fetch origin`, stays on this disk). "Stand-in bank"
  (native layout) holds six questions in two categories; "Stand-in gitsync
  bank" holds two. They are configured the way tests/conftest.py isolates
  banks: question_banks.json is read from the temporary folder and
  QUESTION_BANK_ROOT points at an empty one, so nothing can reach the real
  banks. Everything is deleted when
  the server is stopped with Ctrl+C (a killed process leaves the folder in
  the system's temporary folder, named stack-standin-...).
- THE STACK-API: StandinStackApi below, in this process. It answers
  /render, /validate and /grade in the STACK-API's own reply shapes, with
  a tiny arithmetic evaluator in place of Maxima: enough to see variants
  change, answers validate and marks come back, not a check of real STACK.
  `--stack-down` makes it not answer at all (the page's "STACK is down").
  The hand-edit check (edits/validate) is stood in by the same switch.
- THE AGENTS: a sitting runs a scripted conversation (standin_conversation),
  never a model; building a model client raises, as in tests/conftest.py.
  Each sitting's log goes to the temporary folder, never experiments/.
  A New question (since 2026-10-07) runs the REAL pipeline on scripted
  responses and a scripted STACK check (webapp/server/scripted_sitting.py):
  plan, build, review, Add to bank / Keep / Discard / Ask for changes. A
  description containing the word "changes" takes the Ask-for-changes
  script; any other takes the main one.
- GITHUB (since 2026-10-07, phase 1 step 2): StandinGitHub below answers
  every `gh` command the bank code runs, so Save draft and Add to bank work
  end to end: git itself is real (commits, pushes to the local origin, the
  merge into main), and only the pull requests are kept in this process's
  memory. Since 2026-10-12 (issue #5) it keeps issues too: the native bank
  starts with four requests (a parent with two sub-requests, one of them
  assigned to "anna-standin", and a lone one), and Requests, comments,
  assignees, closing and Start working on this all work. The person is
  "you-standin". Since 2026-10-31 it can also keep them in one file that
  several servers share, each its own person: that is the team stand-in
  (webapp/server/teamstand.py); this server keeps them in memory, as before.
- THE UI RESTRUCTURE'S STATES (2026-10-30): started from the command line,
  the stand-in also holds an issue assigned to you, a draft with only a
  plan, a quiz draft and a third bank with no questions
  (seed_restructure_fixtures; --bare leaves them out, and so does
  create_standin_app unless asked, for the tests that count drafts or
  banks). The Moodle import page starts unset (--moodle-import-url sets
  it) and PUT /api/standin/moodle switches it, as Settings › Moodle does in
  the desktop app.

NOT STOOD IN: the web pages themselves.
"""

import argparse
import ast
import atexit
import html
import json
import operator
import os
import random
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
from typing import Optional
from xml.etree import ElementTree

from pydantic import BaseModel

from agents.local_github import LocalGitHub, _write_whole, held_file_lock  # noqa: F401 - the team stand-in takes the last two from here
from webapp.server.preview import StackFailed, StackUnreachable

# --- A stand-in STACK-API --------------------------------------------------------------

# The plot this stand-in "draws", whatever the question asks for.
STANDIN_PLOT_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="160" viewBox="-3 -1 6 10">'
    '<path d="M -3 9 Q 0 -9 3 9" fill="none" stroke="#2a6fdb" stroke-width="0.08"/>'
    '<line x1="-3" y1="0" x2="3" y2="0" stroke="#888" stroke-width="0.04"/></svg>'
).encode("utf-8")


class StandinStackApi:
    """
    Answers like the STACK-API (POST /render, /validate, /grade; GET
    /plots/<file>) without Maxima. `down=True`: it doesn't answer at all.
    Every call is kept in `calls` and every plot handed over in
    `plot_fetches`, so a test can see what was asked.
    """

    def __init__(self, down: bool = False):
        self.down = down
        self.calls = []
        self.plot_fetches = []
        self.library_fetches = []

    def post(self, route: str, body: dict) -> dict:
        if self.down:
            raise StackUnreachable("the stand-in STACK-API is switched off (--stack-down)")
        self.calls.append((route, body))
        question = _StandinQuestion(body.get("questionDefinition", ""), body.get("seed"))
        if route == "render":
            return question.render(body.get("renderInputs", ""))
        if route == "validate":
            return question.validate(body.get("inputName", ""), body.get("answers") or {}, body.get("renderInputs", ""))
        if route == "grade":
            return question.grade(body.get("answers") or {})
        raise StackFailed(f"The stand-in STACK-API has no route '{route}'.")

    def plot(self, filename: str) -> tuple:
        if self.down:
            raise StackUnreachable("the stand-in STACK-API is switched off (--stack-down)")
        if not filename.startswith("standin-plot-"):
            raise StackFailed(f"No plot called {filename}.")
        self.plot_fetches.append(filename)
        return STANDIN_PLOT_SVG, "image/svg+xml"

    def library(self, filename: str) -> bytes:
        """STACK's widget files (cors.php): a one-line stand-in for the two every widget loads."""
        if self.down:
            raise StackUnreachable("the stand-in STACK-API is switched off (--stack-down)")
        if filename not in ("stackjsiframe.min.js", "jsxgraph.min.css"):
            raise StackFailed(f"No file called {filename}.")
        self.library_fetches.append(filename)
        return b"/* stand-in */ export default {};" if filename.endswith(".js") else b"/* stand-in */"

    def render(self, xml: str) -> tuple:
        """The stand-in for StackApiClient.render: what it shows, or why not."""
        try:
            return self.post("render", {"questionDefinition": xml}), None
        except (StackUnreachable, StackFailed) as exc:
            return None, f"Could not reach STACK: {exc}" if isinstance(exc, StackUnreachable) else str(exc)

    def test(self, xml: str) -> tuple:
        """The stand-in for StackApiClient.test: no Maxima here, so it says it graded nothing."""
        return None, "The stand-in STACK-API doesn't grade question tests."

    def check_question(self, xml: str):
        """The stand-in for StackApiClient.check_question (the hand edit's Validate): passes, or can't connect when down."""
        if self.down:
            return SimpleNamespace(connection_error="the stand-in STACK-API is switched off", passed=False,
                                   observations=[], messages=[])
        # Each question test, as if it had gone as it expects, on two variants: what the page's table is drawn from.
        def outcome(test: str) -> dict:
            tag = lambda name: re.findall(rf"<{name}>(.*?)</{name}>", test, re.S)   # noqa: E731
            return {"passed": True, "inputs": {name: {"inputentered": value, "inputstatus": "Score"} for name, value in
                                               zip(tag("name")[:len(tag("value"))], tag("value"))},
                    "outcomes": {name: {"score": score, "expectedscore": score, "answernotes": [note], "expectedanswernote": note}
                                 for name, score, note in zip(tag("name")[len(tag("value")):], tag("expectedscore"), tag("expectedanswernote"))}}
        cases = {re.search(r"<testcase>(.*?)</testcase>", test, re.S).group(1): outcome(test) for test in re.findall(r"<qtest>(.*?)</qtest>", xml, re.S)}
        return SimpleNamespace(connection_error=None, passed=True, observations=[], messages=[],
                               test_response={"results": {seed: {"outcomes": cases} for seed in ("1", "2")}} if cases else None)


# A tiny evaluator in place of Maxima: numbers, + - * / ^, brackets, x, and
# the question's own variables. rand(n) is 0..n-1, picked from the seed.
_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
              ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
_SAMPLE_POINTS = (0.5, 1.7, -2.3)


def _evaluate(expression: str, names: dict):
    """The value of `expression`, or None when it isn't simple arithmetic over `names`."""
    try:
        tree = ast.parse(expression.replace("^", "**"), mode="eval")
    except SyntaxError:
        return None

    def value(node):
        if isinstance(node, ast.Expression):
            return value(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](value(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 10:
                raise ValueError("too big")
            return _OPERATORS[type(node.op)](left, right)
        raise ValueError("not simple arithmetic")

    try:
        return value(tree)
    except (ValueError, ZeroDivisionError, TypeError, OverflowError):
        return None


def _shown(number) -> str:
    return str(int(number)) if float(number).is_integer() else f"{number:g}"


class _FoldConstants(ast.NodeTransformer):
    """Works out every part of an expression that is only numbers: (2+4)*x becomes 6*x."""

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.left, ast.Constant) and isinstance(node.right, ast.Constant):
            number = _evaluate(ast.unparse(node), {})
            if number is not None and number >= 0:
                return ast.Constant(int(number) if float(number).is_integer() else number)
        return node


def _folded(expression: str) -> str:
    """`expression` with its number-only parts worked out, as STACK's simplification shows it; unchanged if it won't parse."""
    try:
        tree = _FoldConstants().visit(ast.parse(expression.replace("^", "**"), mode="eval"))
    except SyntaxError:
        return expression
    return ast.unparse(tree).replace(" ** ", "^").replace("**", "^").replace(" ", "")


class _StandinQuestion:
    """One question as the stand-in STACK-API sees it: its texts, variables (for one seed), inputs and PRTs."""

    def __init__(self, definition: str, seed):
        try:
            root = ElementTree.fromstring(definition)
        except ElementTree.ParseError as exc:
            raise StackFailed(f"The question definition doesn't parse: {exc}") from exc
        question = root if root.tag == "question" else root.find("question")
        if question is None:
            raise StackFailed("No question in the definition.")
        self.question = question
        self.seed = int(seed) if str(seed).lstrip("-").isdigit() else 1
        self.definitions = self._variables(self._text("questionvariables"))
        # Each variable's number, where it has one, worked out in order as
        # Maxima does, so `q: p+1` is a number once p is.
        self.numbers = {}
        for name, definition in self.definitions.items():
            number = _evaluate(definition, self.numbers)
            if number is not None:
                self.numbers[name] = number
        self.inputs = [(i.findtext("name", ""), i.findtext("type", "algebraic"), i.findtext("tans", ""))
                       for i in question.findall("input")]
        self.prts = []
        for prt in question.findall("prt"):
            node = prt.find("node")
            self.prts.append((prt.findtext("name", ""), float(prt.findtext("value", "1") or 1),
                              node.findtext("sans", "") if node is not None else "",
                              node.findtext("tans", "") if node is not None else ""))

    def _text(self, field: str) -> str:
        return self.question.findtext(f"{field}/text", "") or ""

    def _variables(self, text: str) -> dict:
        """{name: expression}, with each rand(n) already replaced by the seed's pick."""
        picks = random.Random(self.seed)
        definitions = {}
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        # A question made from a form holds its variants as rows (agents/variant_rows.py): the seed's row, written in.
        rows = [row.split(",") for row in re.findall(r"^\s*\[(.*?)\],?\s*$", (re.search(r"sv_rows: \[\n(.*?)\n\];", text, re.S) or [""] * 2)[1], re.M)]
        if rows:
            row = rows[(self.seed - 1) % len(rows)]
            text = re.sub(r"sv_rows\[sv_i\]\[(\d+)\]", lambda m: row[int(m.group(1)) - 1].strip(), text)
        for statement in text.split(";"):
            name, colon, expression = statement.partition(":")
            if colon and re.fullmatch(r"\s*[A-Za-z]\w*\s*", name):
                expression = re.sub(r"rand\((\d+)\)", lambda m: str(picks.randrange(int(m.group(1)))), expression)
                definitions[name.strip()] = expression.strip()
        return definitions

    def _expanded(self, expression: str) -> str:
        """`expression` with the question's variables written out (as numbers where they are), so only x is left."""
        for _ in range(10):
            before = expression
            for name, definition in self.definitions.items():
                number = self.numbers.get(name)
                written = (f"({definition})" if number is None
                           else _shown(number) if number >= 0 else f"({_shown(number)})")
                expression = re.sub(rf"\b{re.escape(name)}\b", written, expression)
            if expression == before:
                break
        return expression

    def _value_at(self, expression: str, x: float):
        return _evaluate(self._expanded(expression), {"x": x})

    def _display(self, expression: str) -> str:
        """How {@expression@} shows: a number when it is one, otherwise the expression with the variables' values in."""
        number = _evaluate(self._expanded(expression), {})
        return _shown(number) if number is not None else _folded(self._expanded(expression))

    def _castext(self, text: str, assets: dict) -> str:
        """Teacher text as the STACK-API returns it: English [[lang]] blocks, {@...@} filled, plots as file names."""
        blocks = re.findall(r"\[\[lang code=['\"]([^'\"]*)['\"]\]\]", text)
        has_english = any("en" in [c.strip() for c in codes.split(",")] for codes in blocks)

        def lang_block(match):
            codes = [c.strip() for c in match.group(1).split(",")]
            shown = "en" in codes or (not has_english and "other" in codes)
            return match.group(2) if shown else ""

        text = re.sub(r"\[\[lang code=['\"]([^'\"]*)['\"]\]\](.*?)\[\[/lang\]\]", lang_block, text, flags=re.DOTALL)

        def filled(match):
            expression = match.group(1).strip()
            if expression.startswith("plot("):
                name = f"!ploturl!standin-plot-{len(assets) + 1}.svg"
                assets[name] = f"standin-plot-{self.seed}-{len(assets) + 1}.svg"
                return f'<img src="{name}" alt="A plot (stand-in)" />'
            return self._display(expression)

        return re.sub(r"\{@(.*?)@\}", filled, text, flags=re.DOTALL)

    def render(self, prefix: str) -> dict:
        report = re.search(r"FORMREPORT\[", self._text("questiontext"))
        if report:   # a form's own check (agents/question_form.py's probe): every draw is fine, its answers all different
            listed = re.search(r"fp_rows: \[(.*?)\];", self._text("questionvariables"), re.S)
            drawn = max(1, listed.group(1).count("], [") + 1 if listed else 1)
            rows = ";;".join(f"{k}####answer {k}##" + "." * 60 for k in range(1, min(drawn, 40) + 1))
            return {"questionrender": f"<p>FORMREPORT[{drawn}@@@@{rows}]FORMREPORT</p>"}
        assets: dict = {}
        questionrender = self._castext(self._text("questiontext"), assets)
        inputs = {}
        for name, kind, tans in self.inputs:
            solution = self._display(tans)
            inputs[name] = {
                "render": (f'<input type="text" name="{prefix}{name}" id="{prefix}{name}" size="16.5" '
                           f'style="width: 13.6em" autocapitalize="none" spellcheck="false" class="{kind}" '
                           f'value="" data-stack-input-type="{kind}" />'),
                "samplesolution": {name: solution},
                "samplesolutionrender": solution,
                "validationtype": 1,
                "configuration": {"options": None},
            }
        seeds = [int(s.text) for s in self.question.findall("deployedseed") if (s.text or "").strip().isdigit()]
        return {
            "questionrender": questionrender,
            "questionsamplesolutiontext": self._castext(self._text("generalfeedback"), assets),
            "questionnote": f"Stand-in variant {self.seed}",
            "questioninputs": inputs,
            "questionassets": assets or [],   # PHP sends an empty object as []
            "questionseed": self.seed,
            "questionvariants": seeds,
            "iframes": [],
        }

    @staticmethod
    def _problem(answer: str) -> str:
        """Why an answer is invalid, in STACK's words, or "" when it isn't."""
        if answer.count("(") != answer.count(")"):
            return "You have a missing bracket: check your answer's brackets."
        if re.search(r"\d[A-Za-z(]", answer):
            return "You seem to be missing * characters. Perhaps you meant to type " \
                   + html.escape(re.sub(r"(\d)([A-Za-z(])", r"\1*\2", answer)) + "."
        if _evaluate(answer, {"x": 1.0}) is None:
            return "This answer is invalid: the stand-in only understands numbers, x, + - * / ^ and brackets."
        return ""

    def validate(self, input_name: str, answers: dict, prefix: str) -> dict:
        answer = str(answers.get(input_name, "")).strip()
        if not answer:
            return {"validation": "", "iframes": []}
        problem = self._problem(answer)
        hidden = f'<input type="hidden" name="{prefix}{input_name}_val" value="{html.escape(answer)}" />'
        if problem:
            return {"validation": f'<div class="stackinputfeedback standard"><p>This answer is invalid.</p>'
                                  f'<span class="stackinputerror">{problem}</span>{hidden}</div>', "iframes": []}
        return {"validation": f'<div class="stackinputfeedback standard"><p>Your last answer was interpreted as '
                              f'follows: <span class="filter_mathjaxloader_equation"><span class="nolink">'
                              f'\\({html.escape(answer)}\\)</span></span></p>{hidden}</div>', "iframes": []}

    def grade(self, answers: dict) -> dict:
        given = {name: str(answers.get(name, "")).strip() for name, _, _ in self.inputs}
        if any(not value or self._problem(value) for value in given.values()):
            return {"isgradable": False, "score": None, "scores": {}, "scoreweights": {}, "prts": {},
                    "specificfeedback": "", "gradingassets": [], "responsesummary": "", "iframes": []}
        total_value = sum(value for _, value, _, _ in self.prts) or 1
        prts, scores, weights, summary = {}, {}, {}, [f"Seed: {self.seed}"]
        for name, value, sans, tans in self.prts:
            student = given.get(sans, "")
            right = all(
                (s := _evaluate(student, {"x": x})) is not None and (t := self._value_at(tans, x)) is not None
                and abs(s - t) < 1e-9 * max(1, abs(t))
                for x in _SAMPLE_POINTS
            )
            scores[name] = 1 if right else 0
            weights[name] = value / total_value
            prts[name] = ('<div class="correct">Correct answer, well done.</div>' if right
                          else '<div class="incorrect">Incorrect answer.</div>')
            summary.append(f"{name}: # = {scores[name]} | {name}-1-{'T' if right else 'F'}")
        score = sum(scores[n] * weights[n] for n in scores)
        scores["total"] = score
        weights["total"] = float(self.question.findtext("defaultgrade", "1") or 1)
        assets: dict = {}
        return {
            "isgradable": True, "score": score, "scores": scores, "scoreweights": weights, "prts": prts,
            "prtresults": {n: {"score": scores[n], "penalty": 0, "answernotes": [f"{n}-1-{'T' if scores[n] else 'F'}"],
                               "prtanswernotes": [f"{n}-1-{'T' if scores[n] else 'F'}"], "errors": [], "fverrors": []} for n in prts},
            "specificfeedback": self._castext(self._text("specificfeedback"), assets),
            "gradingassets": assets or [],
            "responsesummary": "; ".join(summary + [f"{n}: {v} [score]" for n, v in given.items()]),
            "iframes": [],
        }


# --- A stand-in bank -----------------------------------------------------------------------


def stack_question(name: str, questiontext: str, variables: str, tans: str, idnumber: str = "", tags=(),
                   generalfeedback: str = "", seeds=(), specificfeedback: str = "[[feedback:prt1]]") -> str:
    """A STACK question with one input (ans1) and one PRT (prt1), import-safe enough for the stand-in."""
    tag_xml = "".join(f"<tag><text>{tag}</text></tag>" for tag in tags)
    from agents.moodle_import_defaults import explicit_note   # Moodle refuses a random question with no note
    return explicit_note(f"""<?xml version="1.0" encoding="UTF-8"?>
<quiz>
  <question type="stack">
    <name><text>{name}</text></name>
    <questiontext format="html"><text><![CDATA[{questiontext}]]></text></questiontext>
    <generalfeedback format="html"><text><![CDATA[{generalfeedback}]]></text></generalfeedback>
    <defaultgrade>1</defaultgrade>
    <penalty>0</penalty>
    <hidden>0</hidden>
    <idnumber>{idnumber}</idnumber>
    <questionvariables><text><![CDATA[{variables}]]></text></questionvariables>
    <specificfeedback format="html"><text><![CDATA[{specificfeedback}]]></text></specificfeedback>
    <questionnote format="moodle_auto_format"><text></text></questionnote>
    {"".join(f"<deployedseed>{seed}</deployedseed>" for seed in seeds)}
    <input>
      <name>ans1</name>
      <type>algebraic</type>
      <tans>{tans}</tans>
      <boxsize>15</boxsize>
      <mustverify>1</mustverify>
      <showvalidation>1</showvalidation>
    </input>
    <prt>
      <name>prt1</name>
      <value>1.0000000</value>
      <autosimplify>1</autosimplify>
      <feedbackvariables><text></text></feedbackvariables>
      <node>
        <name>0</name>
        <answertest>AlgEquiv</answertest>
        <sans>ans1</sans>
        <tans>{tans}</tans>
        <truescore>1</truescore>
        <falsescore>0</falsescore>
        <truepenalty>0</truepenalty>
        <falsepenalty>0</falsepenalty>
        <trueanswernote>prt1-1-T</trueanswernote>
        <falseanswernote>prt1-1-F</falseanswernote>
      </node>
    </prt>
    <tags>{tag_xml}</tags>
  </question>
</quiz>
""")


_INPUT_LINE = "<p>[[input:ans1]] [[validation:ans1]]</p>"

# The sum question in its three versions, oldest first: the bank's one question with a history.
_SUM_VERSIONS = [
    ("Add the sum question", stack_question(
        "Sum of two integers", "<p>What is \\({@a@}+{@b@}\\)?</p>" + _INPUT_LINE,
        "a: 2+rand(8); b: 3+rand(9); ta1: a+b;", "ta1", idnumber="TS.DEMO.ALG.01", tags=["algebra"])),
    ("Sum question: clearer wording", stack_question(
        "Sum of two integers", "<p>Add the two whole numbers: \\({@a@}+{@b@}\\).</p>" + _INPUT_LINE,
        "a: 2+rand(8); b: 3+rand(9); ta1: a+b;", "ta1", idnumber="TS.DEMO.ALG.01", tags=["algebra"])),
    ("Sum question: worked solution, three variants, warm-up tag", stack_question(
        "Sum of two integers", "<p>Add the two whole numbers: \\({@a@}+{@b@}\\).</p>" + _INPUT_LINE,
        "a: 2+rand(8); b: 3+rand(9); ta1: a+b;", "ta1", idnumber="TS.DEMO.ALG.01", tags=["algebra", "warm-up"],
        generalfeedback="<p>\\({@a@}+{@b@}={@ta1@}\\).</p>", seeds=[1, 2, 3])),
]

# (relative path under questions/, commit message, XML): the native bank's other questions.
_NATIVE_QUESTIONS = [
    ("algebra/expand_a_square/expand_a_square.xml", "Add the expansion question", stack_question(
        "Expand a square", "<p>Expand \\((x+{@a@})^2\\).</p>" + _INPUT_LINE,
        "a: 1+rand(6); ta1: x^2+2*a*x+a^2;", "ta1", idnumber="TS.DEMO.ALG.02", tags=["algebra"],
        generalfeedback="<p>\\((x+{@a@})^2 = x^2+{@2*a@}x+{@a^2@}\\).</p>")),
    ("algebra/solve_a_linear_equation/solve_a_linear_equation.xml", "Add the linear equation question",
     stack_question(
         "Solve a linear equation", "<p>Solve \\({@a@}\\,y = {@c@}\\) for \\(y\\).</p>" + _INPUT_LINE,
         "a: 2+rand(5); c: a*(1+rand(4)); ta1: c/a;", "ta1")),
    ("calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial.xml",
     "Add the derivative question", stack_question(
         "Derivative of a polynomial", "<p>Differentiate \\({@a@}x^3\\) with respect to \\(x\\).</p>" + _INPUT_LINE,
         "a: 2+rand(4); ta1: 3*a*x^2;", "ta1", idnumber="TS.DEMO.CAL.01", tags=["calculus", "derivatives"])),
    ("calculus/parabola_crossing/parabola_crossing.xml", "Add the parabola question (with a plot)", stack_question(
        "Where a parabola crosses the axis",
        "<p>Here is the graph of \\(f(x)=x^2-{@a@}\\).</p><p>{@plot(x^2-a,[x,-3,3])@}</p>"
        "<p>At which positive \\(x\\) does it cross the \\(x\\)-axis?</p>" + _INPUT_LINE,
        "ta1: 1+rand(4); a: ta1^2;", "ta1", idnumber="TS.DEMO.CAL.02", tags=["calculus", "graphs"])),
    ("calculus/limit_of_a_rational_function/limit_of_a_rational_function.xml",
     "Add the bilingual limit question", stack_question(
         "Limit of a rational function",
         "[[lang code='en']]<p>Find the limit as \\(x\\) goes to infinity of \\(\\frac{{@a@}x+1}{x}\\).</p>[[/lang]]"
         "[[lang code='it']]<p>Calcola il limite per \\(x\\) che tende a infinito di "
         "\\(\\frac{{@a@}x+1}{x}\\).</p>[[/lang]]" + _INPUT_LINE,
         "a: 2+rand(5); ta1: a;", "ta1", idnumber="TS.DEMO.CAL.03", tags=["calculus", "bilingual"],
         generalfeedback="[[lang code='en']]<p>The limit is {@a@}.</p>[[/lang]]"
                         "[[lang code='it']]<p>Il limite è {@a@}.</p>[[/lang]]")),
]

# The plans the stand-in banks start with (issue #6 part B): a question's plan file
# (agents/question_bank.py's _description_path_for), on main, so the plan editor has
# one to open in each layout. Written as a Planner writes a plan.
DERIVATIVE_PLAN = """GOAL (non-negotiable): The student differentiates a cubic monomial a*x^3, using the power rule.
STRUCTURE (non-negotiable): A single part: one algebraic input for the derivative.
RANDOMIZATION (negotiable): a from 2 to 5, so the derivative's coefficient changes with each variant.
ANSWER TESTS (negotiable): ans1: algebraically equal to 3*a*x^2.
FEEDBACK (negotiable): The worked solution applies the power rule: bring down the 3, lower the power by one.
PRT/QTEST SUGGESTIONS: (none)
REFERENCE POINTERS (optional): (none)
ADDITIONAL LANGUAGES (optional): (none)
"""
AREA_PLAN = """GOAL: The student finds the area of a square from its side.
STRUCTURE: One numerical input.
RANDOMIZATION: The side from 2 to 8.
"""

# (relative path under top/, XML): the gitsync bank, one flat file per question in its category's folder.
_GITSYNC_QUESTIONS = [
    ("Geometry/area_of_a_square.xml", stack_question(
        "Area of a square", "<p>A square has side \\({@s@}\\). What is its area?</p>" + _INPUT_LINE,
        "s: 2+rand(7); ta1: s^2;", "ta1", idnumber="TS.DEMO.GEO.01", tags=["geometry"])),
    ("Geometry/Rectangles/perimeter_of_a_rectangle.xml", stack_question(
        "Perimeter of a rectangle",
        "<p>A rectangle is \\({@w@}\\) by \\({@h@}\\). What is its perimeter?</p>" + _INPUT_LINE,
        "w: 2+rand(5); h: 3+rand(6); ta1: 2*(w+h);", "ta1", idnumber="TS.DEMO.GEO.02", tags=["geometry"])),
]


def _git(args: list, cwd: str, when: str = None) -> None:
    """Run git in `cwd`; `when` sets the commit's date, so versions have distinct ones."""
    env = dict(os.environ)
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when
    result = subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding="utf-8", env=env)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr}")


def _new_bank(folder: str, root_folder: str) -> str:
    """An empty bank: a clone with a local bare origin (as tests/conftest.py's _build_bank), its identity repo-local."""
    origin = os.path.join(folder, "origin.git")
    clone = os.path.join(folder, "bank")
    os.makedirs(origin)
    os.makedirs(os.path.join(clone, root_folder))
    _git(["init", "--bare", "--initial-branch=main"], cwd=origin)
    _git(["init", "--initial-branch=main"], cwd=clone)
    _git(["remote", "add", "origin", origin], cwd=clone)
    _git(["config", "user.email", "standin@example.com"], cwd=clone)
    _git(["config", "user.name", "Stand-in"], cwd=clone)
    return clone


def _commit(clone: str, path: str, content: str, message: str, when: str) -> None:
    full = os.path.join(clone, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    _git(["add", "."], cwd=clone)
    _git(["commit", "-m", message], cwd=clone, when=when)


def build_standin_banks(folder: str) -> list:
    """
    The two stand-in banks under `folder`, pushed to their local origins.
    Returns their question_banks.json entries.
    """
    native = _new_bank(os.path.join(folder, "native"), "questions")
    day = 0

    def when():
        nonlocal day
        day += 1
        return f"2026-09-{day:02d}T10:00:00+02:00"

    sum_path = "questions/algebra/sum_of_two_integers/sum_of_two_integers.xml"
    _commit(native, sum_path, _SUM_VERSIONS[0][1], _SUM_VERSIONS[0][0], when())
    for path, message, xml in _NATIVE_QUESTIONS:
        _commit(native, f"questions/{path}", xml, message, when())
    _commit(native, "questions/calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial_description.md",
            DERIVATIVE_PLAN, "The derivative question's plan", when())
    for message, xml in _SUM_VERSIONS[1:]:
        _commit(native, sum_path, xml, message, when())
    _git(["push", "-u", "origin", "main"], cwd=native)

    gitsync = _new_bank(os.path.join(folder, "gitsync"), "top")
    for category in ("Geometry", "Geometry/Rectangles"):
        _commit(gitsync, f"top/{category}/gitsync_category.xml",
                f'<?xml version="1.0" encoding="UTF-8"?>\n<quiz><question type="category"><category><text>'
                f'$course$/top/{category}</text></category></question></quiz>\n', f"Category {category}", when())
    for path, xml in _GITSYNC_QUESTIONS:
        _commit(gitsync, f"top/{path}", xml, f"Export {path}", when())
    _commit(gitsync, "top/Geometry/area_of_a_square.plan.md", AREA_PLAN, "The area question's plan", when())
    _git(["push", "-u", "origin", "main"], cwd=gitsync)

    return [{"name": "Stand-in bank", "path": native, "layout": "native"},
            {"name": "Stand-in gitsync bank", "path": gitsync, "layout": "gitsync"}]


# --- A stand-in conversation -----------------------------------------------------------------


def standin_conversation():
    """
    What a stand-in sitting runs: no model, just a greeting and an echo, until "bye".
    "remember: <rule>" calls the real remember_rule for My rules, as a model would
    (agents/rules.py), so the chat's notice and its Undo can be tried (browser_test.py).
    """
    from agents.progress_log import emit

    emit("concierge", "message",
         "Hello! I'm the stand-in Guide: no model runs here. Write anything; \"bye\" ends the sitting.",
         console=False)
    while True:
        # A reply can come with the interface's notes in front (what the person is looking at;
        # the chat panel's earlier messages, issue #6), each its own paragraph.
        parts = (input("You: ") or "").split("\n\n")
        notes = 0
        while len(parts) > 1 and parts[0].lstrip().startswith("[Interface note:"):
            parts, notes = parts[1:], notes + 1
        text = "\n\n".join(parts)
        if text.strip().lower() in ("bye", "quit", "exit"):
            emit("concierge", "message", "Goodbye.", console=False)
            return "done"
        if text.strip().lower().startswith("remember:"):
            from agents.rules import execute_rule_tool
            rule = text.strip()[len("remember:"):].strip()
            answer = execute_rule_tool("remember_rule", {"where": "mine", "rule": rule, "asked": True}, None, "concierge")
            emit("concierge", "message", "Saved to your rules." if answer.startswith("Saved") else answer, console=False)
            continue
        if text.strip().lower().startswith("tried:"):
            # What the practice students found after a question written at once (agents/guide_work.py's try_afterwards).
            where = {"relative_path": "algebra/expand_a_square/expand_a_square.xml", "bank_name": "Stand-in bank", "branch_name": ""}
            emit("concierge", "students_trying", "Practice students are trying it now.", console=False, **where)
            found = [{"number": "F1", "student_title": "Tricky student", "variant": 2, "about": "marking", "answers": {"ans1": "x^2+4*x+4"},
                      "what_happened": "Marked 0.", "why_wrong": "It is right."},
                     {"number": "F2", "student_title": "Typical student", "variant": 1, "about": "feedback", "answers": {},
                      "what_happened": "A long hint.", "why_wrong": "It says the same thing twice."}]
            emit("concierge", "students_tried", "The practice students tried it and doubt some of the marking.", console=False, findings=found, **where)
            emit("concierge", "message", "Have a look.", console=False)
            continue
        if text.strip().lower().startswith("write:"):
            # A question written at once, usable before its author's second look (agents/guide_work.py), with a stand-in for the author.
            from types import SimpleNamespace
            from agents import guide_work
            from agents.question_banks import resolve_bank
            goes = iter([("the first go", ["Variant 1: a coefficient of one"], 2), ("the second look", [], 3)])

            def by_the_author(request, bank, title, *_, **__):
                words, warnings, wait = next(goes)
                emit("author", "proposing", "proposing a change...", console=False)
                time.sleep(wait)
                emit("stack_api", "observing", "trying the model answers, other forms and the named mistakes...", console=False)
                time.sleep(wait)
                return SimpleNamespace(succeeded=True, final_xml=_SUM_VERSIONS[-1][1].replace("<p>", f"<p>After {words}: ", 1), warnings=warnings, observations=[],
                                       as_shown=[], stopped_reason="", last_feedback="")
            real, guide_work._by_the_author = guide_work._by_the_author, by_the_author
            try:
                answer = guide_work.execute("write_now", {"category": "algebra", "name": text.strip()[len("write:"):].strip(), "request": "stand-in"},
                                            resolve_bank("Stand-in bank"))
            finally:
                guide_work._by_the_author = real
            emit("concierge", "message", "It's on your screen." if answer.startswith("Done") else answer, console=False)
            continue
        if text.strip().lower().startswith("set:"):
            # Questions written together (agents/several_now.py), "set: name, name": each is a question of the bank.
            from agents import guide_work
            from agents.question_banks import resolve_bank
            bank = resolve_bank("Stand-in bank")
            names = [name.strip() for name in text.strip()[len("set:"):].split(",")]
            answer = guide_work.execute("write_several", {"category": "algebra", "name": "Asked in the chat", "questions": [{"name": n, "request": n} for n in names]}, bank)
            emit("concierge", "message", answer.split(":")[0] + ".", console=False)
            continue
        if text.strip().lower().startswith("instructions:"):
            # As a model would call edit_instructions (agents/instructions_tool.py):
            # "instructions: <part path> | <text now there> | <new text>", on the person's own copy.
            from agents.instructions_tool import execute_edit_instructions
            path, find, replace = (piece.strip() for piece in (text.strip()[len("instructions:"):].split("|") + ["", ""])[:3])
            answer = execute_edit_instructions({"target": "part", "path": path, "find": find, "replace": replace,
                                                "asked": True}, "concierge")
            emit("concierge", "message", "Changed your copy." if answer.startswith("Saved") else answer, console=False)
            continue
        if text.strip().lower().startswith("show:"):
            # As a model would call show_page (agents/show_page_tool.py): "show: {"page": "drafts"}".
            import json
            from agents.show_page_tool import execute_show_page
            try:
                tool_input = json.loads(text.strip()[len("show:"):])
            except ValueError:
                tool_input = {}
            answer = execute_show_page(tool_input, "concierge")
            emit("concierge", "message", "There it is." if answer.startswith("The person's screen") else answer,
                 console=False)
            continue
        if text.strip().lower().startswith("bank:"):
            # As a model would call apply_bank_change (agents/concierge.py, issue #31), after the
            # person's yes: "bank: {"bank_name": ..., "action": "move", "relative_paths": [...], "category": ...}".
            import json
            from agents.concierge import build_tool_executor
            try:
                tool_input = json.loads(text.strip()[len("bank:"):])
            except ValueError:
                tool_input = {}
            answer = build_tool_executor()[0]("apply_bank_change", tool_input)
            emit("concierge", "message", "Done." if answer.startswith(("Moved", "Deleted")) else answer, console=False)
            continue
        if text.strip().lower().startswith("report:"):
            # As a model would call report_problem (agents/reporting.py), on the stand-in's own GitHub.
            from agents.reporting import execute_report_tool
            title = text.strip()[len("report:"):].strip()
            answer = execute_report_tool({"about": "app", "title": title, "body": f"Stand-in report: {title}", "same_as": 0},
                                         "concierge")
            emit("concierge", "message", "Reported to the project." if answer.startswith("Filed") else answer, console=False)
            continue
        # A pause before the answer, as a model takes, with no thinking text meanwhile (as Grok
        # 4.6 sends none): the chat's thinking box shows the wait (browser_test.py checks it).
        time.sleep(2)
        emit("concierge", "thinking", "Thinking it over (stand-in).", console=False)
        heard = f" (The interface told me {notes} thing(s) first.)" if notes else ""
        emit("concierge", "message", f"You said: {text}{heard}", console=False)


def install_standin_reports() -> None:
    """
    Reports to the project (agents/reporting.py) go to a stand-in GitHub too: issues
    kept in memory and numbered from 900, so nothing ever reaches the real repo.
    """
    from agents import reporting
    issues = {"next": 900}

    def gh(args: list) -> str:
        repo = args[args.index("--repo") + 1] if "--repo" in args else ""
        if args[:2] == ["issue", "list"]:
            return "[]"
        if args[:2] == ["issue", "create"]:
            issues["next"] += 1
            return f"https://github.com/{repo}/issues/{issues['next']}"
        if args[:2] in (["issue", "comment"], ["issue", "close"]):
            return ""
        raise RuntimeError(f"The stand-in GitHub doesn't answer: gh {' '.join(args)}")

    reporting._gh = gh


# --- A stand-in GitHub ---------------------------------------------------------------------------


class StandinGitHub(LocalGitHub):
    """
    The GitHub of the stand-in's banks (agents/local_github.py, kept in memory, or in a file the team stand-in's
    servers share). install() wraps question_bank._run, the one door every git and gh call goes through: `gh` is
    answered here, everything else goes to git for real. Only banks under the stand-in's own folder: anything else is
    refused, so it can never act on a real bank, whatever calls it.
    """

    ME = "you-standin"
    PEOPLE = ("anna-standin", "you-standin", "luca-standin")
    PAGES = "https://github.invalid/standin"

    def install(self) -> None:
        from agents import question_bank

        real = question_bank._run

        def run(args: list, cwd: str) -> str:
            if args and args[0] == "gh":
                return self.answer(list(args[1:]), cwd, real)
            return real(args, cwd)

        question_bank._run = run


def _document_reader(message: str, _files: list) -> str:
    """The document reader on the stand-in: an exercise per line of the page that starts with a number ("1. Expand...")."""
    pages = re.split(r"^--- Page (\d+) ---$", message, flags=re.M)[1:]
    names = {"Expand": "Expand a square", "Solve": "Solve an equation", "For": "Exactly one solution", "Simplify": "Simplify a fraction", "Factorise": "Factorise a difference"}
    said = []
    for page, text in zip(pages[::2], pages[1::2]):
        for number, words in re.findall(r"^(\d+)[.)] (.+)$", text, re.M):
            no = words.startswith(("Prove", "Sketch"))
            said.append(f"=== QUESTION\nNAME: {names.get(words.split()[0], ' '.join(words.split()[:4]))}\nPLACE: Exercise {number}, page {page}\n"
                        f"FIT: {'no | it takes a proof or a drawing' if no else 'yes'}\nSTUDENT: the answer, as an expression\nTEXT:\n{words}\n")
    return "".join(said) or "NONE"


def _set_editor(message: str) -> str:
    """The set's assistant on the stand-in: three questions for a new set; "leave out N", "add" and any other words, which change what they name."""
    said = message.rsplit("THE TEACHER SAYS", 1)[-1]
    about, words = re.search(r"question (\d+)", said), said.split("\n", 1)[-1].strip()
    if "no questions yet" in message:
        names = ("Expand a square", "Factorise a difference", "Solve an equation")
        return "SAY: Three questions, easier first.\nNAME: Squares\n" + "".join(f"=== ADD\nNAME: {n}\nASKS: {n}, with small numbers.\n" for n in names)
    if words.startswith("Is this the question I asked for?"):   # question_set._make_it_fit
        return "SAY: It is what you asked."
    if words.startswith("leave out"):
        return f"SAY: Left out.\n=== REMOVE {about.group(1)}"
    if words.startswith("add"):
        return "SAY: One more.\n=== ADD\nNAME: One more\nASKS: another one"
    return f"SAY: Changed.\n=== CHANGE {about.group(1) if about else 'all'}\nstand-in change: {words}"


def _changed_at_once(request: str, old_xml: str):
    from types import SimpleNamespace
    time.sleep(1)
    return SimpleNamespace(succeeded=True, warnings=[], observations=[], as_shown=[], final_xml=old_xml.replace("<questiontext format=\"html\">\n", "<questiontext format=\"html\">", 1).replace(
        "<![CDATA[", f"<![CDATA[<p>({request.rsplit(':', 1)[-1].strip()})</p>", 1))


def _made_at_once(request: str, bank, title: str, *_, **__):
    """A question from a document, or of a set, on the stand-in: one of the bank's, a moment later."""
    from types import SimpleNamespace
    from agents.question_bank import read_question_file
    from agents.question_banks import resolve_bank
    time.sleep(1)
    ready = read_question_file("algebra/expand_a_square/expand_a_square.xml", bank_root=resolve_bank("Stand-in bank").path)
    return SimpleNamespace(succeeded=True, final_xml=ready, warnings=[], observations=[], as_shown=[])


def _analysis_reader(agent: str, _instructions: str, message: str) -> str:
    """
    The analysis's assistants on the stand-in: fixed answers in the shape each writes, about the questions it was
    given. STACK marks what they type for real, so the report's page can be tested and photographed whole.
    """
    if agent == "bank_organizer":
        paths = re.findall(r"^- ([^:\n]+): ", message, re.M)
        return "GROUP | G1 | set | Algebra | Expand, factorise and solve.\n" + "".join(f"- {p}\n" for p in paths)
    if agent == "marking_judge":
        return "\n".join(f"{n} | unfair | The question asks for the expanded form, and this isn't expanded."
                         for n in re.findall(r"^(\d+) \| typed", message, re.M))
    if agent == "group_reviewer":
        return "\n".join(f"{mark}\nOK | The questions go from easier to harder and share one notation."
                         for mark in re.findall(r"^=== \S+", message, re.M))
    if agent == "teaching_reader":
        numbers = re.findall(r"^(\d+)\. ", message, re.M)
        return (f"PICTURE | {len(numbers)} short exercises: the student is told the method and carries it out.\nDEMAND | procedure | 1-{len(numbers)}\n"
                + "".join(f"LEARNS | {g} | Carry out the method on new numbers. | That they can choose it.\n" for g in re.findall(r"^=== (\S+)", message, re.M))
                + "MISTAKE | Losing a sign when a bracket is opened | 1 | not answered | Only that it is wrong; say which term is off.\n"
                "STRONG | Every question has random numbers, so it can be done again.\n"
                "ADVICE | understanding | 1 | #1 asks for a result and never for a reason. | Show a wrong solution and ask which line is wrong.")
    if agent == "description_keeper":   # a question's plan, written from it (agents/improve.py)
        return "\n".join(f"{name}: {words}" for name, words in (
            ("GOAL", "The student expands a square."), ("DESCRIPTION", "One box takes the expanded form."), ("STRUCTURE", "Single part."),
            ("RANDOMIZATION", "One whole number."), ("ANSWER TESTS", "Equal to the expansion, and expanded."), ("FEEDBACK", "The missing middle term."),
            ("IMPLEMENTATION NOTES", "Nothing notable beyond the above."), ("KEYWORDS", "algebra, expand, square")))
    if agent == "gaps_reader":
        return ("GAP | Complete the square | The set solves quadratics but never rewrites one. | Quadratics; rewrites; an expression; school\n"
                "GAP | Linear inequalities | Every question is an equation, so no solution set is ever asked. | Inequalities; solves; an inequality; school")
    said = []
    for mark, text in re.findall(r"^(=== A\d+)\n(.*?)(?=^=== A|\Z)", message, re.M | re.S):
        square = re.search(r"square", text[:400], re.I)
        said.append(f"{mark}\nQUALITY | {3 if square else 5} | It works.\nPROBLEMS | none\n"
                    + ("TRY | ans1=(x+2)^2 | wrong | not expanded\nTEACHING | \"Expand\" | Say which term was left out | feedback names the mistake\n" if square else "")
                    + "UNDERSTANDING | partly | It could ask why the method works.")
    return "\n".join(said)


# --- The server ---------------------------------------------------------------------------------


def _no_model_clients() -> None:
    """Building a model client raises, as tests/conftest.py's no_api_calls does: nothing here may bill."""

    def forbidden(*args, **kwargs):
        raise RuntimeError("The stand-in server never calls a model.")

    import anthropic
    anthropic.Anthropic = forbidden
    try:
        import openai
        openai.OpenAI = forbidden
    except ImportError:
        pass
    # The two students (agents/students.py, session 3) would build model clients after every
    # passing build, and the forbidden client above crashed the AI author's road there (found
    # 2026-10-22, session 5): on the stand-in they get no backend, as in tests/conftest.py.
    from agents import students
    students.build_backends = lambda: {}


def _isolate(folder: str, banks: list):
    """
    Point the bank configuration and the logs at `folder`, the way
    tests/conftest.py does, so nothing reaches the real banks or experiments/.
    Answers what makes a sitting's session with its transcript there too
    (use_log_folder's): the team stand-in's real sittings use it; this
    stand-in's scripted ones make their own.
    """
    from agents import moodle_export, question_banks
    from webapp.server.log_folder import use_log_folder

    config = os.path.join(folder, "question_banks.json")
    with open(config, "w", encoding="utf-8") as f:
        json.dump(banks, f, indent=2)
    question_banks._config_path = lambda: config
    sandbox = os.path.join(folder, "not-a-bank")
    os.makedirs(sandbox, exist_ok=True)
    os.environ["QUESTION_BANK_ROOT"] = sandbox
    new_sitting_session = use_log_folder(os.path.join(folder, "logs"))
    # Events with no sitting of their own (a batch started, a model changed) go to the process's
    # default session, whose log is experiments/progress_log.jsonl unless moved: moved here too, as a
    # throwaway server never writes the real progress log (the blind testers' round of 2026-10-31
    # found a stand-in's "batch_started" there, and a browser test's "model_changed").
    from agents import session as sessions
    sessions.DEFAULT_LOG_PATH = os.path.join(folder, "logs", "progress_log.jsonl")
    moodle_export.EXPORT_DIR = os.path.join(folder, "moodle_exports")
    # Private materials (agents/materials.py) in the stand-in's folder, gone when it stops.
    os.environ["STACKER_MODEL_LISTS"] = "off"   # the makers' lists are never asked from here
    os.environ["MATERIALS_DIR"] = os.path.join(folder, "materials")
    # The person's own rules (agents/rules.py), likewise.
    os.environ["MY_RULES_FILE"] = os.path.join(folder, "my_rules.md")
    # Its Moodles too: the developer's own moodles.json never shows here (agents/moodle_sites.py).
    os.environ["MOODLES_FILE"] = os.path.join(folder, "moodles.json")
    # And their own copies of the assistants' instructions (agents/definitions.py).
    os.environ["MY_AGENTS_DIR"] = os.path.join(folder, "my_agents")
    os.environ["MY_PIPELINES_DIR"] = os.path.join(folder, "my_pipelines")
    os.environ["MY_CHECKS_DIR"] = os.path.join(folder, "my_checks")
    # The stand-in plays the desktop app, on this computer: a check's code can be changed (agents/my_code.py).
    os.environ["MY_CODE_DIR"] = os.path.join(folder, "my_code")
    os.environ["MY_REFERENCE_DIR"] = os.path.join(folder, "my_reference")
    os.environ["ISSUE_IMAGES_DIR"] = os.path.join(folder, "issue_images")
    # The index of the person's own banks (agents/plan_library.py): else a run from a checkout leaves
    # reference/plans/private_index.json there, which then stops a build of the app (2026-12-29).
    os.environ["PRIVATE_PLAN_INDEX"] = os.path.join(folder, "private_plan_index.json")
    # The open bank (agents/open_bank.py): never copied or updated from here, as no real bank is reached
    # (OPEN_BANK_URL=off, and git refuses besides); any copy would go in the stand-in's folder.
    from agents import open_bank
    os.environ["OPEN_BANK_URL"] = open_bank.OFF
    os.environ["OPEN_BANK_HOME"] = os.path.join(folder, "open_bank")
    open_bank.refresh_in_background = lambda: None
    open_bank._runner = _no_open_bank_git
    # Nor the community banks (agents/community_banks.py), copied with the open bank's code.
    from agents import community_banks
    os.environ["COMMUNITY_BANKS"] = community_banks.OFF
    community_banks.refresh_in_background = lambda: None
    return new_sitting_session


def _no_open_bank_git(command, cwd, env, timeout):
    """The stand-in's git for the open bank: it refuses, said in the open bank's status as a failure."""
    import subprocess
    return subprocess.CompletedProcess(command, 1, "", "The stand-in doesn't copy the open bank.")


# How long each scripted step of a New question's sitting takes on the stand-in (see
# agents/replay_backend.py's pace_seconds): enough to see, short enough for a browser test.
NEW_QUESTION_PACE_SECONDS = 0.15


class StandinMoodleBody(BaseModel):
    """
    The stand-in's own switch for the Moodle import pages: a URL sets the one page, "" unsets it;
    `moodles` ([{name, import_url}]) sets several instead, as Settings › Moodle saves them.
    """

    import_url: str = ""
    moodles: Optional[list[dict]] = None


def create_standin_app(folder: str, stack_down: bool = False, stream_seconds: float = 300.0,
                       fixtures: bool = False, moodle_import_url: str = ""):
    """
    The API over the stand-ins, everything kept under `folder` (which must
    exist and be empty). `fixtures`: also the states the UI restructure's
    checks need (seed_restructure_fixtures: an issue assigned to you, a draft
    with only a plan, a quiz draft, an empty bank); the command line starts
    with them, the tests that count drafts or banks without. The Moodle
    import page starts as `moodle_import_url` ("" = not set, whatever this
    machine's .env says), and PUT /api/standin/moodle changes it meanwhile.
    """
    _no_model_clients()
    banks = build_standin_banks(folder)
    if fixtures:
        banks.append(build_empty_standin_bank(folder))
    _isolate(folder, banks)
    # Set, even to "" (= not set), so the developer's own MOODLE_IMPORT_URL in .env never shows here.
    os.environ["MOODLE_IMPORT_URL"] = moodle_import_url.strip()
    # The batches (agents/batch.py, session 5) in the stand-in's folder, gone when it stops.
    os.environ["BATCHES_DIR"] = os.path.join(folder, "batches")
    os.environ["STACKER_ANALYZE_HOME"] = os.path.join(folder, "analyses")  # not beside the person's own analyses
    os.environ["STACKER_DOCUMENTS_HOME"] = os.path.join(folder, "documents")
    os.environ["STACKER_SETS_HOME"] = os.path.join(folder, "sets")
    from agents import bank_analysis, document_run, guide_work, question_set
    bank_analysis.ask_agent = _analysis_reader
    document_run.ask = _document_reader
    question_set.ask = _set_editor
    written = guide_work._written

    def at_once(request, bank, title, old_xml="", **more):
        if "stand-in change:" in request:
            return _changed_at_once(request, old_xml)
        if request.startswith("An analysis found this"):   # agents/analysis_fix.py, from Analyze and from Improve
            return _changed_at_once("stand-in change: Write it without brackets.", old_xml)
        if "from the teacher's document" in request or "It is one of a set" in request:
            return _made_at_once(request, bank, title)
        return written(request, bank, title, old_xml, **more)
    guide_work._written = at_once

    from agents import editor_store
    from agents.session import new_session
    from webapp.server.app import create_app
    from webapp.server.run_host import InProcessRunHost

    stack_api = StandinStackApi(down=stack_down)
    editor_store.StackApiClient = lambda: stack_api
    github = StandinGitHub(folder)
    github.install()
    install_standin_reports()
    seed_standin_requests(github, banks[0]["path"])
    if fixtures:
        seed_restructure_fixtures(github, banks[0]["path"])
    count = iter(range(1_000_000))
    host = InProcessRunHost(
        pipeline=standin_conversation,
        new_session=lambda: new_session(api_key=None,
                                        log_path=os.path.join(folder, "logs", f"sitting{next(count)}.jsonl")),
    )
    from agents.app_service import BankBrowser
    from webapp.server.scripted_sitting import standin_new_question_pipeline, standin_orchestrator_pipeline

    # A New question runs the real pipeline on scripted responses (webapp/
    # server/scripted_sitting.py), paced so a browser sees thinking and work.
    app = create_app(
        host=host, new_browser=BankBrowser, stack_api=stack_api,
        new_question_pipeline=lambda bank_name, save_path, resume_branch="", change=False: standin_new_question_pipeline(
            bank_name, save_path, pace_seconds=NEW_QUESTION_PACE_SECONDS, resume_branch=resume_branch, change=change),
        transcribe=standin_transcribe,
        describe_check=standin_describe_check,
        # The chat panel's conversations, in the stand-in's own folder; its agents need no
        # AI key, so the panel acts as it does with one.
        conversations_dir=os.path.join(folder, "conversations"),
        has_ai_key=lambda: True,
        stream_seconds=stream_seconds,
        # A batch's orchestrator (session 5): scripted, reading the batch with its real tool.
        orchestrator_pipeline=standin_orchestrator_pipeline,
    )
    app.state.standin_github = github

    from fastapi import Depends
    from webapp.server.app import guard

    @app.put("/api/standin/moodle")
    def set_standin_moodle(body: StandinMoodleBody, allowed=Depends(guard("account.read", "workspace"))):
        """
        The stand-in's own Settings › Moodle (the stand-in isn't the desktop app, which has the
        real one): the import page set or unset, so a browser check sees both states in one run.
        """
        from agents import moodle_sites
        if body.moodles is not None:
            moodle_sites.save_moodles(body.moodles)
        elif os.path.exists(moodle_sites.moodles_path()):
            os.remove(moodle_sites.moodles_path())   # back to the one page below
        os.environ["MOODLE_IMPORT_URL"] = body.import_url.strip()
        return {"import_url": moodle_sites.first_import_url()}

    return app


def seed_standin_requests(github: StandinGitHub, bank_path: str) -> None:
    """The requests the native stand-in bank starts with: a parent with two sub-requests (one taken), and a lone one."""
    parent = github.seed_issue(
        bank_path, "We need 5 questions on eigenvalues",
        "For Unit 8. Students should find eigenvalues of 2x2 and 3x3 matrices, by hand.",
        by="anna-standin", opened="2026-10-01T09:00:00Z")
    github.seed_issue(bank_path, "Eigenvalues of a 2x2 matrix", "Random integer entries, real eigenvalues.",
                      parent=parent, by="anna-standin", assignees=("anna-standin",), opened="2026-10-01T09:05:00Z")
    github.seed_issue(bank_path, "Diagonalise a symmetric 3x3 matrix", "", parent=parent, by="anna-standin",
                      opened="2026-10-01T09:06:00Z")
    github.seed_issue(bank_path, "Sum of two integers: say why a wrong answer is wrong",
                      "The feedback only says 'Incorrect'.", by="luca-standin", opened="2026-10-03T14:00:00Z")


# --- The UI restructure's states (2026-10-30, docs/ui_restructure.md §8.4) ----------------------------
#
# What the new screens' browser checks need to find on the stand-in, beside the requests above
# (which already hold an issue with sub-issues): an issue assigned to you with no draft yet (the
# Waiting box's "Start working on this…"), a draft holding only a plan (its "Carry on with the AI"),
# a quiz draft (its "Add to bank" from In progress), and a bank with no questions (the start card).
# The import page set and unset is create_standin_app's moodle_import_url and PUT /api/standin/moodle.

ASSIGNED_ISSUE_TITLE = "Questions on completing the square"
PLAN_ONLY_PATH = "algebra/difference_of_two_squares/difference_of_two_squares.xml"
PLAN_ONLY_BRANCH = "question-edit/difference-of-two-squares-standin"
PLAN_ONLY_PLAN = """GOAL (non-negotiable): The student factorises a difference of two squares a^2*x^2-b^2 into (a*x-b)*(a*x+b).
STRUCTURE (non-negotiable): A single part: one algebraic input for the factorised form.
RANDOMIZATION (negotiable): a from 1 to 3 and b from 2 to 9, so every variant factorises over the integers.
ANSWER TESTS (negotiable): ans1: an algebraic expression equal to (a*x-b)*(a*x+b), in factorised form.
FEEDBACK (negotiable): The worked solution spots the two squares and writes the product of the sum and the difference.
"""
QUIZ_DRAFT_NAME = "Algebra warm-up"
EMPTY_BANK_NAME = "Stand-in empty bank"


def build_empty_standin_bank(folder: str) -> dict:
    """A bank with no questions (only a README, so its main exists), pushed to its local origin. Its question_banks.json entry."""
    empty = _new_bank(os.path.join(folder, "empty"), "questions")
    _commit(empty, "README.md", "A stand-in bank with no questions yet.\n", "Start the bank", "2026-09-30T10:00:00+02:00")
    _git(["push", "-u", "origin", "main"], cwd=empty)
    return {"name": EMPTY_BANK_NAME, "path": empty, "layout": "native"}


def seed_restructure_fixtures(github: StandinGitHub, bank_path: str) -> None:
    """The native stand-in bank's extra states for the UI restructure's checks (see above)."""
    from agents import quiz as quizzes
    from agents.question_bank import _description_path_for, _logs_path_for
    from agents.question_metadata import new_metadata_file

    github.seed_issue(bank_path, ASSIGNED_ISSUE_TITLE, "Two or three, for the second week of the algebra unit.",
                      by="anna-standin", assignees=(StandinGitHub.ME,), opened="2026-10-05T10:00:00Z")

    # A new question's draft with its plan written and the question not yet: as the Planner leaves
    # one when the person stops after planning. Its own branch, pushed; its pull request opened by you.
    when = "2026-10-06T10:00:00+02:00"
    _git(["checkout", "-b", PLAN_ONLY_BRANCH], cwd=bank_path)
    _commit(bank_path, f"questions/{PLAN_ONLY_PATH}", "", "Start new question (empty stub)", when)
    _commit(bank_path, f"questions/{_logs_path_for(PLAN_ONLY_PATH)}", new_metadata_file(PLAN_ONLY_PATH),
            "Its metadata log", when)
    _commit(bank_path, f"questions/{_description_path_for(PLAN_ONLY_PATH)}", PLAN_ONLY_PLAN, "Planner: plan draft", when)
    _git(["push", "-u", "origin", PLAN_ONLY_BRANCH], cwd=bank_path)
    _git(["checkout", "main"], cwd=bank_path)
    github.seed_pr(bank_path, PLAN_ONLY_BRANCH, f"New question: {PLAN_ONLY_PATH}", opened="2026-10-06T08:00:00Z")

    # A quiz kept as a draft, made as the quiz editor makes one (its branch and pull request).
    quizzes.save_quiz_draft(quizzes.quiz_from_request(QUIZ_DRAFT_NAME, [
        {"question": "algebra/sum_of_two_integers/sum_of_two_integers.xml"},
        {"question": "algebra/expand_a_square/expand_a_square.xml"},
    ]), bank_root=bank_path, layout="native")


def standin_transcribe(data: bytes, filename: str) -> str:
    """An attached image's "text" with no model: a fixed exercise after a short pause, so a browser sees the reading state."""
    time.sleep(0.8)
    return f"Esercizio 1 ({len(data)} byte). Calcola \\(\\int_0^1 x^2\\,dx\\)."


def standin_describe_check(description: str, change: str) -> dict:
    """
    The description keeper with no model (agents/description_keeper.py), after a pause: a changed
    question text gets one line added to the description, anything else nothing to change.
    """
    time.sleep(0.8)
    if "QUESTIONTEXT" in change:
        return {"why": "Your edit changed the question text.", "description": description.rstrip()
                + "\n\nThe question text was changed by hand since this was written."}
    return {"nothing_to_change": True, "why": "Your edit doesn't change what the question is."}


def _remove(folder: str) -> None:
    """Delete the stand-in's folder; git marks some files read-only, which Windows won't delete as they are."""

    def make_writable_and_retry(function, path, _):
        os.chmod(path, stat.S_IWRITE)
        function(path)

    shutil.rmtree(folder, onexc=make_writable_and_retry)


def stand_in_folder(given: str = "") -> str:
    """
    Where a stand-in keeps its banks and logs: the folder its caller gave (made if missing; it
    must be empty), else a new temporary one. A caller that cleans up after itself passes its
    own, so it deletes only that (the walk round of 2026-10-30: the browser test deleted every
    stack-standin-* folder that appeared during its run, other runs' live banks too).
    """
    if not given:
        return tempfile.mkdtemp(prefix="stack-standin-")
    os.makedirs(given, exist_ok=True)
    if os.listdir(given):
        raise SystemExit(f"--folder {given}: not empty. Give an empty or a new folder.")
    return given


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="The web app's API over stand-ins: no model, no real bank, no Docker.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--stack-down", action="store_true", help="the stand-in STACK-API doesn't answer")
    parser.add_argument("--stream-seconds", type=float, default=300.0,
                        help="how long one events connection stays open (short: the browser test sees reconnections)")
    parser.add_argument("--bare", action="store_true",
                        help="without the UI restructure's extra states (an issue assigned to you, a draft with only "
                             "a plan, a quiz draft, an empty bank)")
    parser.add_argument("--moodle-import-url", default="",
                        help="start with this Moodle import page set (unset by default; PUT /api/standin/moodle changes it)")
    parser.add_argument("--folder", default="",
                        help="keep the stand-in's banks and logs in this empty folder (made if missing), which its "
                             "caller deletes; by default a new temporary folder, deleted when stopped with Ctrl+C")
    args = parser.parse_args(argv)

    import uvicorn

    folder = stand_in_folder(args.folder)
    atexit.register(_remove, folder)
    app = create_standin_app(folder, stack_down=args.stack_down, stream_seconds=args.stream_seconds,
                             fixtures=not args.bare, moodle_import_url=args.moodle_import_url)
    print(f"Stand-in API: http://127.0.0.1:{args.port}/api  (docs: http://127.0.0.1:{args.port}/api/docs)")
    print(f"Stand-in banks and logs in {folder} (deleted when stopped with Ctrl+C; a killed process leaves it)."
          + (" STACK is DOWN (--stack-down)." if args.stack_down else ""), flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
