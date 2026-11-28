"""
A finished question read back into a plan's form, by code (Michele, 2026-11-05: "for those 2,500
questions we should also have a corresponding plan, that both the user and the small-steps planner
can consult"; docs/small_steps_planner.md).

WHAT CODE READS, from the question itself (agents/question_model.py), so it is free and never wrong:
- the parts, in the question's order: where the text labels them ("Part 2.", "(b)", "a)", "Passo 3."),
  a part holds every box up to the next label (B81 on the planner bench, 2026-11-06: x, y and z of one
  system are one part); where it doesn't, one part per box, a PRT grading the next box too joining it;
- each box's kind (algebraic, radio, ...; a Parsons block or a JSXGraph board when the question text
  binds the box to one);
- what counts as right, from the answer test of the first node that grades the box, or a later node
  checking the form of the same answer (FacForm after AlgEquiv: "factored form"), on the form's menu;
- the right answer, the teacher's answer one step resolved through the question variables;
- the named mistakes: later nodes comparing the same answer with another expression, with the score
  of their true branch;
- follow-through: the box's grading uses an earlier box's answer;
- the values drawn (every question variable made with rand...), written readably where the draw is a
  common one ("integer -5..5, not 0");
- the marking (penalty, partial credit, follow-through), whether a worked solution is shown, the
  languages, and where the question came from.

WHAT IT LEAVES TO WORDS: what the question tests, what the student does, what the course has taught,
which cases to balance, what each part asks, and what each mistake means. For a question of our own
banks code copies the part's words and the mistakes' feedback; for STACK's library it copies no text
at all (Michele, 2026-11-05: the library is used for search and inspiration, issue #52): those
fields are written in our own words by the plan reader agent (agents/plan_library.py).
"""

import html
import re
from typing import Optional

from agents.plan_form import CODE, Box, Mistake, Parameter, Part, PlanForm, accept_category, box_key

# An answer test -> what counts as right, in the form's menu (agents/plan_form.py's ACCEPT_MENU).
# `{n}` is the test's option (the figures, the places, the tolerance).
TEST_ACCEPTS = {
    "AlgEquiv": "any equivalent form", "AlgEquivNouns": "any equivalent form", "CasEqual": "any equivalent form",
    "SubstEquiv": "any equivalent form", "SysEquiv": "any equivalent form", "Sets": "any equivalent form",
    "Equiv": "any equivalent form", "EquivFirst": "any equivalent form", "Diff": "any equivalent form",
    "FacForm": "factored form", "Expanded": "expanded form", "LowestTerms": "a fraction in lowest terms",
    "PartFrac": "partial fractions", "CompSquare": "completed square", "Int": "up to an added constant",
    "EqualComAss": "exactly as written, up to order", "EqualComAssRules": "exactly as written, up to order",
    "NumSigFigs": "rounded to {n} significant figures", "SigFigsStrict": "rounded to {n} significant figures",
    "NumDecPlaces": "rounded to {n} decimal places", "NumDecPlacesWrong": "rounded to {n} decimal places",
    "NumAbsolute": "within {n} of the answer", "NumRelative": "within {n} of the answer",
    "GT": "other: greater than the answer", "GTE": "other: at least the answer",
    "UnitsSigFigs": "with units", "UnitsStrictSigFigs": "with units", "UnitsRelative": "with units",
    "UnitsAbsolute": "with units", "UnitsStrictRelative": "with units", "UnitsStrictAbsolute": "with units",
    "String": "other: the same text", "StringSloppy": "other: the same text", "SRegExp": "other: text matching a pattern",
}
# The tests that check a form, not a value: after an equivalence node they say what is required.
FORM_TESTS = {"FacForm", "Expanded", "LowestTerms", "PartFrac", "CompSquare", "EqualComAss", "EqualComAssRules"}
# NumRelative's tolerance when its options are empty (STACK's default, 5%).
_RELATIVE_DEFAULT = "5%"
_CHOICE_TYPES = ("radio", "dropdown", "checkbox")

_ASSIGN = re.compile(r"^\s*([A-Za-z%][A-Za-z0-9_]*)\s*:(?!=)\s*(.*?)\s*[;$]?\s*$", re.S)
_IDENTIFIER = re.compile(r"(?<![A-Za-z0-9_%])([A-Za-z%][A-Za-z0-9_]*)")
_RANDOM_CALL = re.compile(r"\b(rand_with_prohib|rand_with_step|rand_selection|random_permutation|rand)\s*\(")
_TAG = re.compile(r"<[^>]+>")
_LANG = re.compile(r"\[\[lang\s+code=['\"]([^'\"]+)['\"]|<span\s+lang=['\"]([a-z]{2})['\"][^>]*multilang", re.I)
# A part's label in the question text: "Part 2.", "Parte (b):", "Passo 3.", or "(a)", "a)", "1." opening a line.
_LINE_BREAK = re.compile(r"<(?:p|br|li|div|h\d|tr|td|ol|ul)\b[^>]*>|</(?:p|li|div|h\d|tr)>", re.I)
_PART_LABEL = re.compile(
    r"\b(?:part|parte|punto|step|passo)\s*\(?(?:\d{1,2}|[a-h]|[ivx]{1,4})\)?\s*[.:)\-\u2013]"
    r"|(?:^|\n)[^\S\n]*\(?(?:[a-h]|[ivx]{1,4}|\d{1,2})\)(?:\s|$)"
    r"|(?:^|\n)[^\S\n]*(?:[a-h]|\d{1,2})\.(?:\s|$)", re.I)


def _plain(text: str) -> str:
    """HTML to plain words: tags out, entities read, spaces joined."""
    text = re.sub(r"<br\s*/?>|</p>|</li>", " ", text or "", flags=re.I)
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", text))).strip()


def _content(named) -> str:
    return (getattr(named, "content", "") or "") if named is not None else ""


def assignments(question_variables: str) -> dict:
    """name -> Maxima expression, for each `name: expression` statement of the question variables, in order."""
    from agents.examples_catalog import _statements
    found = {}
    for piece in _statements(question_variables or ""):
        if piece[0] != "statement":
            continue
        code = re.sub(r"/\*.*?\*/", " ", piece[1], flags=re.S).strip()
        match = _ASSIGN.match(code)
        if match:
            found[match.group(1)] = re.sub(r"\s+", " ", match.group(2)).strip().rstrip(";$").strip()
    return found


def readable_draw(expression: str) -> str:
    """A draw in plain words where it is a common one ("integer -5..5, not 0"), else the Maxima itself."""
    e = re.sub(r"\s+", "", expression)
    number = r"(-?\d+)"
    patterns = (
        (rf"^rand_with_prohib\({number},{number},\[([^\]]*)\]\)$",
         lambda m: f"integer {m[1]}..{m[2]}, not {', '.join(x for x in m[3].split(',') if x)}"),
        (rf"^rand_with_step\({number},{number},{number}\)$", lambda m: f"integer {m[1]}..{m[2]} step {m[3]}"),
        (r"^rand\(\[([^\[\]]*)\]\)$", lambda m: f"one of {', '.join(x for x in m[1].split(','))}"),
        (rf"^rand\({number}\)$", lambda m: f"integer 0..{int(m[1]) - 1}"),
        (rf"^rand\({number}\)\+{number}$", lambda m: f"integer {m[2]}..{int(m[1]) - 1 + int(m[2])}"),
        (rf"^{number}\+rand\({number}\)$", lambda m: f"integer {m[1]}..{int(m[2]) - 1 + int(m[1])}"),
        (rf"^rand\({number}\)-{number}$", lambda m: f"integer {-int(m[2])}..{int(m[1]) - 1 - int(m[2])}"),
    )
    for pattern, words in patterns:
        match = re.match(pattern, e)
        if match:
            return words(match)
    return expression


def _names_in(text: str) -> set:
    code = re.sub(r'"(?:\\.|[^"\\])*"', " ", text or "")
    return set(_IDENTIFIER.findall(code))


def _test_accept(node) -> str:
    """What a node's answer test says counts as right, on the form's menu."""
    test = (node.answer_test or "AlgEquiv").strip()
    if test == "AlgEquiv" and (node.tans or "").strip() == "true":
        return "has the property: " + (node.sans or "").strip()
    written = TEST_ACCEPTS.get(test, f"other: STACK's {test} test")
    if "{n}" in written:
        options = (node.test_options or "").strip().strip("[]").split(",")[0].strip()
        if not options and test == "NumRelative":
            options = _RELATIVE_DEFAULT
        elif test == "NumRelative":
            # A fraction of the answer: 0.01 is 1%, not "within 0.01" (read back for a review, 2026-11-05).
            try:
                options = f"{float(options) * 100:g}%"
            except ValueError:
                pass
        written = written.replace("{n}", options or "?")
    return written


def _compares_derivatives(prt, node) -> bool:
    """Whether a node compares derivatives: both sides a diff(...) call, directly or through a feedback variable."""
    defined = assignments(prt.feedback_variables)

    def is_diff(expression: str) -> bool:
        expression = (expression or "").strip()
        return bool(re.match(r"^diff\s*\(", defined.get(expression, expression)))
    return is_diff(node.sans) and is_diff(node.tans)


def _is_full(score: str) -> bool:
    try:
        return float(score) >= 1
    except (TypeError, ValueError):
        return False


def _score(score: str) -> str:
    try:
        return f"{float(score):g}"
    except (TypeError, ValueError):
        return "0"


def _box_kind(input_model, question_text: str) -> str:
    """The box's kind; a string box a Parsons block or a JSXGraph board writes into, by that name."""
    name = input_model.name
    if re.search(rf"\[\[parsons[^\]]*input=['\"]{re.escape(name)}['\"]", question_text):
        return "parsons"
    if "[[jsxgraph" in question_text and re.search(rf"input-ref-{re.escape(name)}\b", question_text):
        return "jsxgraph"
    return (input_model.type or "algebraic").strip()


def _ask_words(question_text: str, input_name: str) -> str:
    """The words just before the box in the question text, plain, at most 160 characters (own banks only)."""
    tag = question_text.find(f"[[input:{input_name}]]")
    if tag < 0:
        return ""
    before = question_text[:tag]
    # From the end of the box before it (its last tag), or the start.
    previous = max(before.rfind("]]"), 0)
    words = _plain(re.sub(r"\[\[[^\]]*\]\]", " ", before[previous + 2 if previous else 0:]))
    if len(words) > 160:
        words = "…" + words[-159:]
    return words


def _labelled(fragment: str) -> bool:
    """Whether a stretch of question text holds a part's label, its maths and tags left out."""
    text = _LINE_BREAK.sub("\n", fragment)
    text = re.sub(r"\[\[[^\]]*\]\]", " ", text)
    text = html.unescape(_TAG.sub(" ", text))
    text = re.sub(r"\\\(.*?\\\)|\\\[.*?\\\]|\{@.*?@\}", " ", text, flags=re.S)
    return bool(_PART_LABEL.search(text))


def part_groups(question_text: str, input_names: list, graded_with: dict) -> list:
    """
    The question's parts as lists of its boxes, in order. Where the text labels two parts or more, a box
    with no label between it and the box before joins that box's part; otherwise each box is a part, but
    a box the same PRT grades with the box before it (`graded_with`: box -> the boxes its PRT's first node
    compares) joins it, as a point's two coordinates do.
    """
    before, start = [], 0
    for name in input_names:
        tag = question_text.find(f"[[input:{name}]]", start)
        before.append(None if tag < 0 else question_text[start:tag])
        if tag >= 0:
            start = tag + len(f"[[input:{name}]]")
    labels = [fragment is not None and _labelled(fragment) for fragment in before]
    by_labels = sum(labels) >= 2
    groups = []
    for index, name in enumerate(input_names):
        previous = input_names[index - 1] if index else ""
        joins = groups and ((by_labels and not labels[index] and before[index] is not None)
                            or previous in graded_with.get(name, ()))
        if joins:
            groups[-1].append(name)
        else:
            groups.append([name])
    return groups


def form_from_question(model, *, own: bool, source: str = "", licence: str = "") -> PlanForm:
    """
    The plan's form for a finished question (a QuestionModel), every field code can read, each marked
    as code's. `own`: a question of the person's banks, whose words may be copied (the part's words,
    the mistakes' feedback); False for STACK's library, whose text is never copied (issue #52).
    """
    form = PlanForm()
    variables = assignments(_content(model.question_variables))
    question_text = _content(model.question_text)
    input_names = [i.name for i in model.inputs]

    def resolve(expression: str) -> str:
        expression = (expression or "").strip()
        return variables.get(expression, expression)

    # The values drawn: every question variable made with a rand... call.
    for name, expression in variables.items():
        if _RANDOM_CALL.search(expression):
            form.parameters.append(Parameter(name, readable_draw(expression)))
            form.origin[f"PARAMETER {name}"] = CODE

    # Which grading reads which box: a PRT grades the boxes its first node compares; it also *uses* every
    # box its nodes or feedback variables name (an earlier one: follow-through).
    # A node often compares a feedback variable made from the box (`sa: ans1*2`): its names are followed
    # through the feedback variables' definitions, two steps deep.
    prt_of, uses, named_by, graded_with = {}, {}, {}, {}
    for prt in model.prts:
        defined = assignments(prt.feedback_variables)

        def expand(names: set) -> set:
            for _ in range(2):
                names = names | {m for n in names if n in defined for m in _names_in(defined[n])}
            return names

        nodes = prt.nodes
        named = set()
        for node in nodes:
            named |= _names_in(node.sans) | _names_in(node.tans)
        named = expand(named | _names_in(prt.feedback_variables))
        named_by[prt.name] = named
        first = nodes[0] if nodes else None
        graded = [n for n in input_names if first is not None and n in expand(_names_in(first.sans))] or \
                 [n for n in input_names if n in named][:1]
        for name in graded:
            graded_with.setdefault(name, set()).update(n for n in graded if n != name)
            if name not in prt_of:
                prt_of[name] = prt
                uses[name] = {n for n in input_names if n in named and n != name}
    # A box no PRT's first node compares is graded with the others in a PRT that names it (a point's two
    # coordinates in one PRT): what counts as right is that PRT's.
    for name in input_names:
        if name not in prt_of:
            prt = next((p for p in model.prts if name in named_by.get(p.name, set())), None)
            if prt is not None:
                prt_of[name] = prt
                uses[name] = set()

    any_partial, any_follow = False, False
    groups = part_groups(question_text, input_names, graded_with)
    part_of = {name: number for number, group in enumerate(groups, 1) for name in group}
    by_name = {i.name: i for i in model.inputs}
    for number, group in enumerate(groups, 1):
        part = Part(number, boxes=[])
        if own:
            part.ask = _ask_words(question_text, group[0])
        for name in group:
            # A part's only box has no name in the form; boxes of a part with several keep the question's.
            box = _read_box(by_name[name], "" if len(group) == 1 else name, prt_of.get(name), question_text, own, resolve)
            part.boxes.append(box)
            any_partial = any_partial or any(float(m.score) > 0 for m in box.mistakes)
            for sub, value in (("BOX", box.kind), ("ANSWER", box.answer), ("ACCEPT", box.accept)):
                if value:
                    form.origin[box_key(number, sub, box.name)] = CODE
            if box.mistakes:
                form.origin[box_key(number, "MISTAKES", box.name)] = CODE
        earlier = [part_of[n] for name in group for n in uses.get(name, ()) if part_of[n] < number]
        if earlier:
            part.follows = f"part {max(earlier)}"
            any_follow = True
        form.parts.append(part)
        for sub in ("ASK", "FOLLOWS"):
            if getattr(part, sub.lower()):
                form.origin[f"PART {number} {sub}"] = CODE

    penalty = next((o.content.strip() for o in model.options if o.tag == "penalty"), "")
    marking = [f"penalty {_score(penalty)}" if penalty else ""]
    if any_partial:
        marking.append("partial credit for named mistakes")
    if any_follow:
        marking.append("follow-through")
    _set(form, "MARKING", "; ".join(m for m in marking if m))
    if _plain(_content(model.general_feedback)):
        _set(form, "SOLUTION", "worked solution shown after the attempt")
    languages = sorted({(a or b).lower() for a, b in _LANG.findall(question_text)} - {"en"})
    if languages:
        _set(form, "LANGUAGES", ", ".join(languages))
    if source:
        _set(form, "SOURCE", source + (f" ({licence})" if licence else ""))
    return form


def _read_box(input_model, name: str, prt, question_text: str, own: bool, resolve) -> Box:
    """One answer box as the form holds it: its kind, what counts as right, its right answer, its named mistakes."""
    box = Box(name, _box_kind(input_model, question_text))
    if box.kind in _CHOICE_TYPES or box.kind == "boolean":
        box.accept = "the right option"
    elif prt is not None and prt.nodes:
        first = prt.nodes[0]
        box.accept = _test_accept(first)
        # Derivatives compared (`diff(ans1,x)` against the answer's): right up to an added constant.
        if (first.answer_test or "AlgEquiv") == "AlgEquiv" and _compares_derivatives(prt, first):
            box.accept = "up to an added constant"
        right = (first.tans or "").strip()
        defined = assignments(prt.feedback_variables)
        # A later node checking the form of the same right answer says which form is required.
        for node in prt.nodes[1:]:
            if (node.answer_test or "") in FORM_TESTS and (node.tans or "").strip() == right:
                box.accept = TEST_ACCEPTS[node.answer_test]
                break
        for node in prt.nodes[1:]:
            tans = (node.tans or "").strip()
            if (node.answer_test or "") in FORM_TESTS or not tans or tans == right or tans == "true":
                continue
            branch = node.true_branch
            if _is_full(branch.score):
                continue   # another right answer, not a mistake
            hint = _plain(_content(branch.feedback))[:200] if own else ""
            expression = resolve(tans)
            if expression == tans and tans in defined:   # a wrong answer the tree's own variables make
                expression = re.sub(r"\s+", " ", defined[tans]).strip()
            if (node.sans or "").strip() and input_model.name not in _names_in(node.sans):
                expression = _condition(node, defined, resolve)
            box.mistakes.append(Mistake(expression, _score(branch.score), hint))
    if box.kind not in _CHOICE_TYPES and box.kind != "boolean":
        box.answer = resolve(input_model.tans)
    return box


# The tests a condition is written with as a relation; any other as STACK's test applied to the two sides.
_RELATIONS = {"AlgEquiv": "=", "CasEqual": "=", "GT": ">", "GTE": ">="}


def _condition(node, defined: dict, resolve) -> str:
    """
    A mistake node that doesn't compare the box's answer itself, as the condition it tests: a flag the author
    computed (`node3_test = 1, where node3_test: if member(ans1, all_summaries) then 1 else 0`), or another
    box (`ans1 > ans2`). Written as the wrong answer alone (`1`), the plan reader took it for one: "a constant
    is not a yield summary" (Stats Gold's pivot-table questions, 2026-11-28).
    """
    sans, tans = (node.sans or "").strip(), resolve(node.tans)
    test = (node.answer_test or "AlgEquiv").strip()
    said = f"{sans} {_RELATIONS[test]} {tans}" if test in _RELATIONS else f"{test}({sans}, {tans})"
    definition = re.sub(r"\s+", " ", defined.get(sans, "")).strip()
    if definition and "|" not in definition:   # a plan's row is split at |
        said += f", where {sans}: {definition[:200]}"
    return said


def _set(form: PlanForm, key: str, value: str) -> None:
    if value:
        form.values[key] = value
        form.origin[key] = CODE


def code_fields(form: PlanForm) -> dict:
    """
    What code read of a form, in a shape two forms compare on (the bench's fidelity, the review's check):
    per part its boxes' kinds, what counts as right in each (its category and number), whether it follows,
    how many mistakes; and how many values are drawn.
    """
    return {
        "parts": [{"boxes": [b.kind.lower() for b in p.boxes], "accept": [accept_category(b.accept) for b in p.boxes],
                   "follows": bool(p.follows), "mistakes": len(p.all_mistakes())} for p in form.parts],
        "parameters": len(form.parameters),
    }


def compare(planned: PlanForm, built: PlanForm) -> list:
    """
    Where a built question differs from its plan, in what code can read (code_fields), one line each:
    the review's check that the draft keeps what the plan decided, and the bench's measure of how close a
    plan came to the question it was meant to be. A plan may name more mistakes than the question grades
    on its own node, and fewer: both are said.
    """
    a, b = code_fields(planned), code_fields(built)
    found = []
    if len(a["parts"]) != len(b["parts"]):
        found.append(f"parts: {len(a['parts'])} planned, {len(b['parts'])} built")
    for number, (p, q) in enumerate(zip(a["parts"], b["parts"]), 1):
        if len(p["boxes"]) != len(q["boxes"]):
            found.append(f"part {number}'s answer boxes: {len(p['boxes'])} planned, {len(q['boxes'])} built")
        several = len(p["boxes"]) > 1
        for index, (kind, built_kind, accept, built_accept) in enumerate(zip(p["boxes"], q["boxes"], p["accept"],
                                                                              q["accept"]), 1):
            where = f"part {number}'s box {index}" if several else f"part {number}"
            if kind != built_kind:
                found.append(f"{where}'s answer box: {kind or '?'} planned, {built_kind or '?'} built" if not several
                             else f"{where}: {kind or '?'} planned, {built_kind or '?'} built")
            if accept[0] != built_accept[0]:
                found.append(f"{where}, what counts as right: {accept[0] or '?'} planned, {built_accept[0] or '?'} built")
            elif accept[1] != built_accept[1]:
                found.append(f"{where}, what counts as right: {accept[1]} planned, {built_accept[1]} built")
        if p["follows"] != q["follows"]:
            found.append(f"part {number}: follow-through {'planned' if p['follows'] else 'not planned'}, "
                         f"{'built' if q['follows'] else 'not built'}")
        if p["mistakes"] != q["mistakes"]:
            found.append(f"part {number}'s named mistakes: {p['mistakes']} planned, {q['mistakes']} built")
    if (a["parameters"] > 0) != (b["parameters"] > 0):
        found.append(f"values drawn: {a['parameters']} planned, {b['parameters']} built")
    return found


def fidelity(planned: PlanForm, original: PlanForm) -> float:
    """
    How much of what code reads of `original` the plan matches, from 0 to 1: per part its boxes (their
    kinds, in order), what counts as right in each and follow-through, one point each; plus one for the
    number of parts and one for drawing values or not. Mistakes are left out: a plan and a question may
    name different but good ones.
    """
    a, b = code_fields(planned), code_fields(original)
    points = total = 0
    total += 1
    points += len(a["parts"]) == len(b["parts"])
    for number, q in enumerate(b["parts"]):
        p = a["parts"][number] if number < len(a["parts"]) else None
        total += 3
        if p is not None:
            points += ((p["boxes"] == q["boxes"]) + ([c for c, _n in p["accept"]] == [c for c, _n in q["accept"]])
                       + (p["follows"] == q["follows"]))
    total += 1
    points += (a["parameters"] > 0) == (b["parameters"] > 0)
    return round(points / total, 3) if total else 0.0


def form_from_xml(xml: str, *, own: bool, source: str = "", licence: str = "") -> Optional[PlanForm]:
    """form_from_question on a question's XML (one <question>, or a <quiz> holding it); None when it can't be read."""
    from agents.question_model import parse_question_xml
    text = xml if "<quiz" in xml else f"<quiz>{xml}</quiz>"
    try:
        return form_from_question(parse_question_xml(text), own=own, source=source, licence=licence)
    except Exception:   # a question the reader can't parse has no form: the caller counts it
        return None


def read_back(xml: str) -> str:
    """
    A draft read back as a plan, by code, for the review (docs/small_steps_for_ours.md, step 3): the values
    it draws, and per part its answer box, what counts as right, its right answer, whether it may use an
    earlier part's answer, and the answers with feedback of their own, with their scores. In the plan's
    terms, so the reviewer sets it beside the plan rather than reading it out of the XML. "" when the XML
    doesn't read as a question.
    """
    form = form_from_xml(xml, own=True) if xml else None
    if form is None or not form.parts:
        return ""
    lines = []
    if form.parameters:
        lines.append("- values drawn: " + ", ".join(p.name for p in form.parameters))
    def said(box: Box) -> list:
        return [f"{box.kind} box" if box.kind else "", f"counts as right: {box.accept}" if box.accept else "",
                f"right answer `{box.answer}`" if box.answer else ""]

    def mistakes(box: Box, indent: str) -> None:
        for mistake in box.mistakes:
            hint = re.sub(r"\s+", " ", mistake.hint or "").strip()
            lines.append(f"{indent}- `{mistake.expression}` scores {mistake.score}"
                         + (f": {hint[:120]}" + ("..." if len(hint) > 120 else "") if hint else ""))

    for part in form.parts:
        follows = [f"may use the answer of {part.follows}"] if part.follows else []
        if len(part.boxes) == 1:
            lines.append(f"- part {part.number}: " + "; ".join(s for s in said(part.boxes[0]) + follows if s))
            mistakes(part.boxes[0], "  ")
            continue
        lines.append(f"- part {part.number}: {len(part.boxes)} boxes" + "".join(f"; {s}" for s in follows))
        for box in part.boxes:
            lines.append(f"  - box {box.name}: " + "; ".join(s for s in said(box) if s))
            mistakes(box, "    ")
    return "\n".join(lines)


def answer_tests_used(xml: str) -> list:
    """The STACK answer tests the draft's nodes use, in order, each once; [] when the XML doesn't read."""
    from agents.question_model import parse_question_xml
    try:
        model = parse_question_xml(xml if "<quiz" in xml else f"<quiz>{xml}</quiz>")
    except Exception:   # an aid for the review, never a reason to fail it
        return []
    used = []
    for prt in model.prts:
        for node in prt.nodes:
            if node.answer_test and node.answer_test not in used:
                used.append(node.answer_test)
    return used
