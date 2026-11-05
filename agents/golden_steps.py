"""
Golden examples for each step of the Small steps build, read from finished
questions (2026-11-02; docs/small_steps_pipeline.md §7, step 1 "Examples per
step").

WHY. Small models imitate examples far better than they follow rules. Every
question in the banks is a solved example of each step Small steps asks a
model for: its variables, answers and mistakes (the core), how each answer
is graded, its question text. Read back into the very reply formats the
step agents write (agents/small_steps_format.py), two or three of them, from
the questions whose plan is most like the one being built, show the model
what a right reply looks like for a question like this one.

WHAT IS HERE:
- steps_from_xml(xml): a question's XML -> each step's golden reply, or None
  where the question can't give one. A piece is kept only if the project's
  own parser reads it back (parse_core, parse_grading, parse_text) and, for
  the text, if it passes the text step's own checks: an example that fails
  the step's check would teach the failure.
- similar(plan, corpus): the corpus entries whose plan is most like `plan`,
  by TF-IDF cosine in plain Python, leaving out the question being built.
- load_corpus(): the corpus tools/build_golden_steps.py writes
  (reference/examples/golden_steps.json).

WHAT IS READ FROM THE XML (agents/question_model.py does the parsing):
- core: QUESTIONVARIABLES, one row per statement (`name | expression | the
  comment on its line`); ANSWERS, the algebraic, numerical and matrix inputs
  (none if the question has another kind: Small steps doesn't build it);
  MISTAKES, the PRT nodes after the first that compare the input with
  another question variable for less than full marks (what the student
  did: the node's description).
- gradings: per input, its PRT's first node: `CHECK: <test> <options>` when
  it compares the input with the model answer; `CHECK: flag` and the PRT's
  feedback variables when it tests a true/false variable, which is renamed
  `ok` as Small steps names it. FORBID from the input's forbidden words.
- text: the question text, its PRT feedback tags named `prt_<input>` as
  Small steps names its PRTs.
"""

import json
import math
import os
import re
from collections import Counter
from typing import Optional

from agents.question_model import parse_question_xml
from agents.small_steps_format import (
    Answer, ReplyError, castext_problems, defined_names, input_tag_problems, parse_core, parse_grading, parse_text,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN_STEPS_PATH = os.path.join(PROJECT_ROOT, "reference", "examples", "golden_steps.json")

# The answer boxes Small steps builds (its core's input types).
BUILT_TYPES = ["algebraic", "numerical", "matrix"]
# The cores Small steps builds, choice boxes included (2026-11-02); their grading is code's, so no example.
CORE_TYPES = BUILT_TYPES + ["radio", "dropdown", "checkbox"]
# Words code adds to a numerical input's forbidden words itself (small_steps_format._NOT_NUMBERS).
_ADDED_BY_CODE = {"inf", "minf", "infinity", "und", "ind"}
_IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_ASSIGNMENT = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)\s*:(?!=)\s*(.*)$", re.S)
_FUNCTION = re.compile(r"^([A-Za-z][A-Za-z0-9_]*\([^()|]*\))\s*:=\s*(.*)$", re.S)
_WORD = re.compile(r"\w+")


# --- Reading the question variables as rows -----------------------------------------------------

def _statements(maxima: str) -> list:
    """
    [(statement, [comments])] of a block of Maxima, split at `;` and `$` outside strings and
    comments. A comment belongs to the statement on its line (`a: 2; /* the slope */` too); a
    comment on a line of its own (a section heading) belongs to none and is dropped.
    """
    found = []
    code, comments = [], []
    closed = None        # the statement just ended, while we are still on its line
    in_string = False
    i, n = 0, len(maxima)
    while i < n:
        ch = maxima[i]
        if in_string:
            code.append(ch)
            if ch == "\\" and i + 1 < n:
                code.append(maxima[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if maxima.startswith("/*", i):
            end = maxima.find("*/", i + 2)
            end = n if end < 0 else end
            comment = " ".join(maxima[i + 2:end].split())
            if "".join(code).strip():
                comments.append(comment)
            elif closed is not None:
                closed[1].append(comment)
            i = end + 2
            continue
        if ch == "\n":
            closed = None
        if ch in ";$":
            statement = " ".join(part.strip() for part in "".join(code).splitlines() if part.strip())
            if statement:
                closed = (statement, comments)
                found.append(closed)
            code, comments = [], []
        else:
            if ch == '"':
                in_string = True
            if not ch.isspace():
                closed = None
            code.append(ch)
        i += 1
    rest = " ".join(part.strip() for part in "".join(code).splitlines() if part.strip())
    if rest:
        found.append((rest, comments))
    return found


def variable_rows_from_maxima(maxima: str) -> tuple:
    """
    (the QUESTIONVARIABLES rows, name -> what it is) of a question's variables: `name | expression |
    what it is` per assignment, `f(x) | expression | what it is` per function, from the comments on
    its line. A statement that is neither (a `texput`, a loop) stays a Maxima line, as a model may write.
    """
    rows, meanings = [], {}
    for statement, comments in _statements(maxima or ""):
        meaning = "; ".join(c for c in comments if c).replace("|", "/")
        function = _FUNCTION.match(statement)
        assignment = None if function else _ASSIGNMENT.match(statement)
        match = function or assignment
        if match:
            rows.append(f"{match.group(1)} | {match.group(2).strip()} | {meaning}".rstrip())
            if meaning:
                meanings[match.group(1).split("(")[0]] = meaning
        else:
            rows.append(f"{statement}; /* {meaning} */" if meaning else f"{statement};")
    return rows, meanings


# --- Which PRT grades which input ---------------------------------------------------------------

def _first_node(prt):
    """The PRT's first node: the one no other node leads to (STACK's root), else the first written."""
    if not prt.nodes:
        return None
    targets = {n.true_branch.next_node for n in prt.nodes} | {n.false_branch.next_node for n in prt.nodes}
    roots = [n for n in prt.nodes if n.index not in targets]
    return roots[0] if roots else prt.nodes[0]


def _prt_of(model, input_name: str):
    """The input's PRT: `prt_ans1` (Small steps' name), `prt1` for `ans1` (older questions), else the one PRT whose first node reads it."""
    by_name = {prt.name: prt for prt in model.prts}
    names = [f"prt_{input_name}"]
    if input_name.startswith("ans"):
        names.append("prt" + input_name[3:])
    for name in names:
        if name in by_name:
            return by_name[name]
    reading = [prt for prt in model.prts if _first_node(prt) and _first_node(prt).sans.strip() == input_name]
    return reading[0] if len(reading) == 1 else None


def _same(a: str, b: str) -> bool:
    return "".join((a or "").split()) == "".join((b or "").split())


def _score(text: str) -> Optional[str]:
    """A node's score as the formats write it (`0`, `0.5`), or None when it isn't a number."""
    try:
        return f"{float(text):g}"
    except (TypeError, ValueError):
        return None


# --- The pieces ---------------------------------------------------------------------------------

def _core(model, variables: str, reasons: list) -> Optional[str]:
    """The core reply, or None (with the reason in `reasons`)."""
    if not model.inputs:
        reasons.append("core: no inputs")
        return None
    other = sorted({i.type for i in model.inputs if i.type not in CORE_TYPES})
    if other:
        reasons.append(f"core: an input of another type ({', '.join(other)})")
        return None
    rows, meanings = variable_rows_from_maxima(variables)
    defined = defined_names(variables)
    answers = [f"{i.name} | {i.type} | {i.tans} | {meanings.get(i.tans, '')}".rstrip() for i in model.inputs]
    mistakes, seen = [], set()
    for item in model.inputs:
        prt = _prt_of(model, item.name)
        if prt is None:
            continue
        first = _first_node(prt)
        for node in prt.nodes:
            name, score = node.tans.strip(), _score(node.true_branch.score)
            if (node is first or node.sans.strip() != item.name or name not in defined or _same(name, item.tans)
                    or score is None or float(score) >= 1 or (name, item.name) in seen):
                continue
            seen.add((name, item.name))
            mistakes.append(f"{name} | {item.name} | {score} | {_mistake_meaning(node.description, name)}".rstrip())
    reply = ("QUESTIONVARIABLES:\n" + "\n".join(rows) + "\n\nANSWERS:\n" + "\n".join(answers)
             + "\n\nMISTAKES:\n" + ("\n".join(mistakes) if mistakes else "(none)"))
    try:
        if parse_core(reply, CORE_TYPES) is None:
            reasons.append("core: reads as UNSUPPORTED")
            return None
    except ReplyError as error:
        reasons.append(f"core: {_reason(error)}")
        return None
    return reply


def _grading(model, item, earlier: list, reasons: list) -> Optional[str]:
    """One input's grading reply, or None (with the reason in `reasons`)."""
    prt = _prt_of(model, item.name)
    first = _first_node(prt) if prt else None
    if first is None:
        reasons.append("grading: no PRT for the input")
        return None
    sans, tans = first.sans.strip(), first.tans.strip()
    feedback_variables = prt.feedback_variables.strip()
    if sans == item.name:
        if not _same(tans, item.tans):
            reasons.append("grading: the first node compares with something other than the model answer")
            return None
        reply = f"CHECK: {first.answer_test} {first.test_options.strip()}".rstrip()
    elif _IDENT.match(sans) and sans in defined_names(feedback_variables) and tans == "true":
        if sans != "ok":
            if re.search(r"\bok\b", feedback_variables):
                reasons.append("grading: the flag isn't `ok` and `ok` is taken")
                return None
            # Small steps names the flag `ok`: the same feedback variables, the flag renamed.
            feedback_variables = re.sub(rf"\b{re.escape(sans)}\b", "ok", feedback_variables)
        reply = f"CHECK: flag\nFEEDBACKVARIABLES:\n{feedback_variables}"
    elif _IDENT.match(sans) and sans in defined_names(feedback_variables):
        reasons.append("grading: the first node compares a feedback variable with something other than true")
        return None
    else:
        reasons.append("grading: the first node's student answer is an expression")
        return None
    forbid = [w.strip() for w in _option(item, "forbidwords").split(",")]
    forbid = [w for w in forbid if _IDENT.match(w) and not (item.type == "numerical" and w in _ADDED_BY_CODE)]
    if forbid:
        reply += f"\nFORBID: {', '.join(forbid)}"
    answer = Answer(item.name, item.type, item.tans, "")
    try:
        parse_grading(reply, answer, earlier)
    except ReplyError as error:
        reasons.append(f"grading: {_reason(error)}")
        return None
    return reply


def _text(model, variables: str, reasons: list) -> Optional[str]:
    """The text reply, or None (with the reason in `reasons`)."""
    text = (model.question_text.content if model.question_text else "").strip()
    if not text:
        reasons.append("text: none")
        return None
    for item in model.inputs:
        prt = _prt_of(model, item.name)
        if prt is not None and prt.name != f"prt_{item.name}":
            text = text.replace(f"[[feedback:{prt.name}]]", f"[[feedback:prt_{item.name}]]")
    reply = f"QUESTIONTEXT:\n{text}"
    try:
        parse_text(reply)
    except ReplyError as error:
        reasons.append(f"text: {_reason(error)}")
        return None
    answers = [Answer(i.name, i.type, i.tans, "") for i in model.inputs]
    problems = castext_problems(text, defined_names(variables), "QUESTIONTEXT") + input_tag_problems(text, answers)
    if problems:
        reasons.append(f"text: {_problem_kind(problems[0])}")
        return None
    return reply


def _mistake_meaning(description: str, name: str) -> str:
    """
    What the student did, from the node's description: the author's own label ("Forgot the square
    root"), or the meaning inside the one Small steps writes ("The mistake m1_1: kept the power?").
    """
    meaning = description.strip()
    wrapped = re.match(rf"^The mistake {re.escape(name)}:\s*(.*?)\??$", meaning)
    if wrapped:
        meaning = wrapped.group(1)
    return meaning.replace("|", "/")


def _option(item, tag: str) -> str:
    return next((o.content for o in item.options if o.tag == tag), "")


def _reason(error: Exception) -> str:
    """A ReplyError's message, without the names that make each one different, so reasons can be counted."""
    message = str(error).split("\n", 1)[0]
    return re.sub(r"`[^`]*`", "`…`", message)[:110]


def _problem_kind(problem: str) -> str:
    """One of the text step's check problems, by kind (for counting)."""
    if "computes" in problem:
        return "computes in a CAS injection"
    if "isn't defined" in problem:
        return "shows a name that isn't a question variable"
    if "isn't used here" in problem:
        return "a block Small steps doesn't write (jsxgraph, foreach, ...)"
    if "tests `" in problem:
        return "an [[if]] on an expression"
    if "/* */" in problem:
        return "a /* */ comment"
    if "isn't an answer box" in problem:
        return "a tag for something that isn't an input"
    return "an input's three tags not once each"


def steps_from_xml(xml: str, reasons: Optional[list] = None) -> dict:
    """
    Each step's golden reply from a finished question: {"core": str or None, "gradings": {input:
    reply}, "text": str or None}. Why a piece wasn't derived goes in `reasons`, one line each.
    """
    reasons = reasons if reasons is not None else []
    try:
        model = parse_question_xml(xml)
    except ValueError as error:
        reasons.append(f"xml: {error}")
        return {"core": None, "gradings": {}, "text": None}
    variables = model.question_variables.content if model.question_variables else ""
    gradings, earlier = {}, []
    for item in model.inputs:
        if item.type in BUILT_TYPES:
            reply = _grading(model, item, earlier, reasons)
            if reply:
                gradings[item.name] = reply
        earlier.append(item.name)
    return {"core": _core(model, variables, reasons), "gradings": gradings, "text": _text(model, variables, reasons)}


# --- Finding the most similar plans -------------------------------------------------------------

def _tokens(text: str) -> list:
    """Lowercase words; a token of digits only says nothing about the question."""
    return [w for w in _WORD.findall((text or "").lower()) if not w.isdigit()]


def _leaf(path: str) -> str:
    return (path or "").rstrip("/").rsplit("/", 1)[-1]


def similar(plan: str, corpus: list, k: int = 2, exclude: str = "") -> list:
    """
    The k corpus entries whose plan is most like `plan`, most similar first: TF-IDF over the
    corpus's plans (log-scaled counts, smoothed IDF), cosine. Never an entry whose path ends in
    `exclude`: the bench builds questions the corpus holds, and one mustn't be its own example.
    """
    candidates = [e for e in corpus if (e.get("plan") or "").strip() and not (exclude and _leaf(e.get("path", "")) == exclude)]
    if not candidates or k <= 0:
        return []
    counts = [Counter(_tokens(e["plan"])) for e in candidates]
    frequency = Counter(word for c in counts for word in c)
    idf = {word: math.log((1 + len(counts)) / (1 + df)) + 1 for word, df in frequency.items()}

    def vector(c: Counter) -> dict:
        # Words the corpus never uses can't match anything: left out, as in a fitted vocabulary.
        weights = {w: (1 + math.log(n)) * idf[w] for w, n in c.items() if w in idf}
        norm = math.sqrt(sum(v * v for v in weights.values())) or 1.0
        return {w: v / norm for w, v in weights.items()}

    query = vector(Counter(_tokens(plan)))
    documents = [vector(c) for c in counts]
    scores = [sum(weight * document.get(w, 0.0) for w, weight in query.items()) for document in documents]
    order = sorted(range(len(candidates)), key=lambda i: -scores[i])  # stable: ties keep the corpus's order
    return [candidates[i] for i in order[:k]]


def load_corpus(path: str = GOLDEN_STEPS_PATH) -> list:
    """The golden steps (tools/build_golden_steps.py); an empty list when the file isn't there."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f).get("steps", [])
