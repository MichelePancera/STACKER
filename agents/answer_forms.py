r"""
Right answers written another way, and answers that build on an earlier one (2026-12-30).

WHY. Eight questions written by Haiku were judged blind by a suspicious STACK expert. They passed every check, and still
marked right answers wrong for their form: `+K` where the model answer had `+c`, `4*x-1 = y` where it had `y = 4*x-1`;
and one gave full marks to `y-5 = 4*x-1`, because it read only the right side. The build typed the model answer in other
forms (expanded, factored), which all share its letter and its sides. So:

- own_constant(): the model answer with its constant under another letter must get full marks.
- equation_forms(): with its two sides swapped it must get full marks, unless the question fixes the form; with 1 added
  to one side only it is another equation, and must not.
  agents/qtest_observation.py types both on every variant, and says what to change.
- earlier_answer_problems(): a part that tells students to use their own earlier answer, and whose marking never reads
  that answer, takes marks off twice for one mistake. A local check, before STACK.
"""
import re

from agents.author_fields import parse_author_fields
from agents.silent_marks import _prt_blocks

_NAME = re.compile(r"(?<![A-Za-z0-9_%])[A-Za-z][A-Za-z0-9_]*")
_STRING_OR_COMMENT = re.compile(r'"(?:[^"\\]|\\.)*"|/\*.*?\*/', re.S)
_ASSIGNED = re.compile(r"(?:^|[;$\n])\s*([A-Za-z_]\w*)\s*:(?![:=])")
# The letters a student writes for a constant of their own.
CONSTANT_LETTERS = ("c", "C", "k", "K", "A", "B", "D")
# Where the student names a constant themselves.
OWN_CONSTANT = re.compile(r"(?i)constants? of integration|arbitrary constant|general solution|anti-?derivative|indefinite integral"
                          r"|constant of your (?:own )?choice|any letter")
# "Use the letter \\(c\\) to denote the arbitrary constant" (two of STACK's own questions): the letter is given, no other is asked for.
_LETTER_GIVEN = re.compile(r"(?i)\b(?:use|using|call(?:ed)?|denote[ds]?|usa|usando|chiama)\b[^.?!]{0,60}?(?-i:(?<![A-Za-z\\])[A-DKck](?![A-Za-z]))[^.?!]{0,60}?\b(?:constant|costante)"
                           r"|(?i:\b(?:constant|costante)\b[^.?!]{0,40}?\b(?:by|as|with|con)\b)[^.?!A-Za-z]{0,6}[A-DKck](?![A-Za-z])")
# The question itself says how the equation must be written.
_FIXED_FORM = re.compile(r"(?i)\bform\b|slope-intercept|\bforma\b|\bforme\b|y\s*=\s*m\s*x")

CONSTANT_HINT = (
    " The student may name the constant with another letter: don't compare with one written answer. For an integral use the "
    "answer test Int, with the variable as TESTOPTIONS; for a differential equation, check in FEEDBACKVARIABLES that the "
    "answer satisfies it and holds one letter of its own.")
SIDES_HINT = (
    " An equation is right with its sides swapped or its terms moved: compare the whole equation, SANS {name} with the model "
    "equation as TANS and AlgEquiv, not rhs({name}) or lhs({name}).")


def _written_out(tans: str, variables: str) -> str:
    """The model answer with the variables it names replaced by their definitions, a few steps deep."""
    code = _STRING_OR_COMMENT.sub('""', variables or "")
    text = tans.strip()
    for _ in range(4):
        before = text
        for name in set(_NAME.findall(text)):
            found = re.findall(rf"(?:^|[;$\n])\s*{re.escape(name)}\s*:(?![:=])([^;$]*)", code)
            if len(found) == 1 and len(text) + text.count(name) * len(found[0]) < 4000:   # long tables of data, each naming the last, grew without end
                text = re.sub(rf"(?<![A-Za-z0-9_%]){re.escape(name)}(?![A-Za-z0-9_])", lambda _: f"({found[0].strip()})", text)
        if text == before:
            break
    return text


def _constant_in(tans: str, variables: str) -> tuple:
    """(the names the model answer leaves free, those of them that are a constant: c, K, k_c)."""
    # `c(1,2)` is a column vector, not a constant (a community bank's particular solutions, met on the sweep).
    free = set(re.findall(rf"{_NAME.pattern}(?!\w|\s*\()", _written_out(tans, variables))) - set(_ASSIGNED.findall(variables or ""))
    return free, [name for name in sorted(free) if name in CONSTANT_LETTERS or re.fullmatch(r"[cCkK]_\w+", name)]


_UNITS = "mm cm dm m km s ms min h g mg kg N J kJ W kW Pa kPa V A Hz K C mol L ml mL cL".split()
SPACE_HINT = " Everybody writes the unit after a space: give this box INSERTSTARS: 4, which reads both `24 km/h` and `24km/h` (or TYPE: units)."


def unit_of(tans: str, variables: str) -> tuple:
    """("m/s", True) for `stackunits(v, m/s)`, ("m/s", False) for `v*m/s`; ("", False) for an answer without a unit."""
    text = _written_out(tans, variables)
    while text.startswith("(") and _closes_at(text) == len(text) - 1:
        text = text[1:-1].strip()
    if text.startswith("stackunits"):
        unit = re.search(r",\s*([A-Za-z][A-Za-z0-9*/^() -]*)\)$", text)
        return (unit[1].strip(), True) if unit else ("", False)
    unit = re.search(r"\*\s*(\(?\s*[A-Za-z]+(?:\s*\^\s*\d+)?(?:\s*[*/]\s*[A-Za-z]+(?:\s*\^\s*\d+)?)?\s*\)?)$", text)
    names, own = re.findall(r"[A-Za-z]+", unit[1]) if unit else [], _ASSIGNED.findall(variables or "")
    return (unit[1].strip("() "), False) if names and all(name in _UNITS and name not in own for name in names) else ("", False)


def unit_after_a_space(tans: str, variables: str, question_text: str) -> str:
    """"18.8 m/s", as everybody types it: refused three rounds running, each time from a box written another way (T54)."""
    from agents.question_assembler import answers_with_a_unit
    unit, declared = unit_of(tans, variables)
    if not answers_with_a_unit(tans, variables, question_text):
        return ""
    value = f"first(args({tans.strip()}))" if declared else f"ev(({tans.strip()})/({unit}), simp)"
    return f"CT:{{#{value}#}} {unit}"


NUMBER_HINT = (
    " A particular number is no constant of integration: treat it as the missing constant. The answer test Int says so by itself "
    "(the variable as TESTOPTIONS); by hand, check that the answer holds a letter besides the variable.")
_ASKS_THE_CONSTANT = re.compile(r"(?i)constant of integration|costante d.integrazione|constante d.intégration|constante de integraci[óo]n|Integrationskonstante")


def number_for_constant(tans: str, variables: str, question_text: str) -> str:
    """The model answer with a 5 where its constant is, "" when the question asks for none: x^3/3+5 got full marks (against a chat's question, 2026-12-31)."""
    letters = _constant_in(tans, variables)[1] if _ASKS_THE_CONSTANT.search(question_text or "") else []
    return f"ev(subst(5, {letters[0]}, {tans.strip()}), simp)" if len(letters) == 1 else ""


def own_constant(tans: str, variables: str, question_text: str) -> str:
    """The model answer with its constant under another letter, or "" when the question has no such constant."""
    if not OWN_CONSTANT.search(question_text or "") or _LETTER_GIVEN.search(question_text or ""):
        return ""
    free, letters = _constant_in(tans, variables)
    if len(letters) != 1:
        return ""
    other = "K" if letters[0][0].lower() == "c" else "C"
    return "" if other in free or other in _ASSIGNED.findall(variables or "") else f"ev(subst({other}, {letters[0]}, {tans.strip()}), simp)"


def _closes_at(text: str) -> int:
    """Where the bracket that opens the text closes, -1 when it doesn't."""
    depth = 0
    for at, sign in enumerate(text):
        depth += (sign == "(") - (sign == ")")
        if not depth:
            return at
    return -1


def _is_equation(text: str) -> bool:
    """`y = 4*x-1`, and not a list, a set, or a comparison inside a call."""
    text = text.strip()
    while text.startswith("(") and _closes_at(text) == len(text) - 1:
        text = text[1:-1].strip()
    depth = 0
    if re.match(r"(?:if|block)\b", text) or re.search(r"\b(?:or|and)\b", text):
        return False
    found = False
    for at, sign in enumerate(text):
        depth += (sign in "([{") - (sign in ")]}")
        if sign == "," and depth == 0:
            return False    # `x=1, y=0`: two answers, not one equation
        found = found or (sign == "=" and depth == 0 and text[at - 1:at] not in tuple("<>:#="))
    return found


def equation_forms(tans: str, variables: str, question_text: str) -> tuple:
    """(the model equation with its sides swapped, the same with 1 added to its left side), "" for what isn't to be tried."""
    if not _is_equation(_written_out(tans, variables)):
        return "", ""
    name = tans.strip()
    swapped = "" if _FIXED_FORM.search(question_text or "") else f"ev(rhs({name}), simp) = ev(lhs({name}), simp)"
    return swapped, f"ev(lhs({name})+1, simp) = ev(rhs({name}), simp)"


LENGTH_HINT = (
    " A list with one element too many is another answer: check first that `is(length({name}) = length({tans}))`, in the feedback "
    "variables, and tell the student how many are wanted.")
_ANY_NUMBER_OF_THEM = re.compile(r"(?i)\b(?:at least|at most|one or more|two or more|as many as|some|almeno|al massimo|uno o più)\b")


def one_more(tans: str, variables: str, question_text: str) -> str:
    """The model answer with a 97 more (a 0 may repeat a solution already there), where it is a list written out: `[1,2,0,0]` was right for a vector of three, as the
    tree summed the first three products (T55, 2026-12-30). "" for what isn't a list, or when any number of them will do."""
    if _ANY_NUMBER_OF_THEM.search(re.sub(r"<[^>]*>", " ", question_text or "")) or not re.fullmatch(r"[\s(]*\[.*\][\s)]*", _written_out(tans, variables), re.S):
        return ""
    return f"append({tans.strip()}, [97])"


LABEL_HINT = (
    " The page already writes the left side before the box, so a student types only the rest: accept that too, or take the "
    "`y =` out of the text.")


def after_its_label(tans: str, variables: str, question_text: str, name: str) -> str:
    """
    The right side alone, where the page writes "y =" before a box whose model answer is a whole equation: `8*x+9` was
    marked wrong there, and the solution printed "y = y = 8x+9" (judged blind, 2026-12-30). "" when there is no such label.
    """
    before = re.split(rf"\[\[input:{re.escape(name)}\]\]", question_text or "")[0][-200:]
    label = re.search(r"([A-Za-z])(?:\s*\([a-z]\))?\s*=\s*$", re.sub(r"<[^>]*>|\\[()\[\]]|&nbsp;|\\[,;: ]", " ", before))
    if not label or not _is_equation(_written_out(tans, variables)):
        return ""
    return f"ev(rhs({tans.strip()}), simp)"


_INPUT_TAG = re.compile(r"\[\[input:([^\]]+)\]\]")
_THEIR_OWN = re.compile(
    r"(?i)\b(?:use|using|from|with|apply|substitut\w+|evaluat\w+)\s+your\s+(?:own\s+)?[^.?!<\[]{0,60}?\b(?:part|question|step|point)\b"
    r"|\byour\s+(?:own\s+)?(?:answer|result|solution)\s+(?:to|from|in|of)\s+(?:the\s+)?(?:part|question|step|point|\(|previous|first)"
    r"|\b(?:usa|usando|utilizza|utilizzando|con)\s+(?:la\s+tua|il\s+tuo|la\s+sua|il\s+suo)\s+(?:risposta|risultato|soluzione)")
_NO_FOLLOW_THROUGH = re.compile(r"(?i)follow[- ]through\s*:?\s*(?:no\b|not\b|none|off)|\b(?:no|without) follow[- ]through")


def earlier_answer_problems(candidate_fields: str, existing_fields: str = "", plan: str = "") -> list:
    """One line per part that tells students to use their own earlier answer while its marking never reads that answer."""
    if _NO_FOLLOW_THROUGH.search(plan or ""):
        return []
    try:
        fields = parse_author_fields(candidate_fields)
    except ValueError:
        return []
    kinds = {spec.name: spec.type.strip().lower() for spec in fields.inputs}
    bodies, unchanged = _prt_blocks(candidate_fields), _prt_blocks(existing_fields)

    def reads(body: str, name: str) -> bool:
        return bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", body))
    problems, earlier, at = [], [], 0
    for tag in _INPUT_TAG.finditer(fields.question_text):
        name, before = tag.group(1).strip(), fields.question_text[at:tag.start()]
        at = tag.end()
        said = _THEIR_OWN.search(before)
        marking = {label: body for label, body in bodies.items() if reads(body, name)}
        if (said and earlier and marking and kinds.get(name) in ("algebraic", "numerical", "units", "matrix")
                and not any(reads(body, other) for body in marking.values() for other in earlier)
                and any(unchanged.get(label, "").strip() != body.strip() for label, body in marking.items())):
            problems.append(
                f"{name}: the text says \"{re.sub(r'\s+', ' ', said.group(0)).strip()}\", but {', '.join(marking)} never reads "
                f"{' or '.join(earlier)}, so a student with a slip there and right work here loses the marks twice. Work out the "
                f"answer expected from the student's own {earlier[-1]} in FEEDBACKVARIABLES and give it full marks too.")
        earlier.append(name)
    return problems
