"""
The question's sheet: the mathematics before any Maxima, checked on every draw by code, written as
Maxima by code (Small steps; first version 2026-11-03 evening, the second the same night).

WHY. In the GLM-5.3 Flash loops of 2026-11-03 the core was the step that failed most: 55 rounds of 80
builds, 23 of them syntax and 28 the draws (variants alike, a mistake equal to the answer on some draw,
a division by zero, a degenerate case). Writing the draws is a problem of constraints, and writing it as
code is what a small model gets wrong most. Asked for each value's range and the conditions every draw
must meet, it says what it knows; code writes the draws and checks them all.

The first version split the core into three model calls (the sheet, then the answers, then the
mistakes) and lost what one step had defined on the way to the next (loop 13: 50%, then 60%, against 95%
without it). This one is ONE reply (Michele, 2026-11-03 night: "uno pseudocodice, questo viene
controllato, poi costruisce il codice e viene controllato"):

  PARAMETERS:  `a | integer -9..9, not 0 | ...`, `k | one of [1, 2, 5] | ...`,
               or `A | drawn genmatrix(lambda([i,j], rand(19)-9), n, n) | ...` (Maxima that draws)
  CONDITIONS:  `a*c # 0 | ...`: a Maxima condition every draw meets
  VALUES:      `d | b^2-4*a*c | ...`: computed from the parameters
  ANSWERS:     `ans1 | algebraic | 2*a*x+b | ...`: each box's model answer, as an expression
  MISTAKES:    `m1_1 | ans1 | 0 | a*x+b | ...`: each named mistake's wrong answer, as an expression

WHAT CODE DOES WITH IT.
1. check_code: Maxima that takes every combination of the parameters (or CHECK_DRAWS random draws when
   they are more, or one is drawn by Maxima), keeps the ones meeting every condition, and on each
   computes the values, the answers and the mistakes, catching errors. It reports how many draws are
   good, how many different answers they give, and the draws where a mistake equals its answer or
   another mistake on the same box, or where something fails. The engine runs it once; read_check turns
   the report into problems that name the draws ("a = 1, b = 0: m1_1 equals ta1").
2. variables: the draws (from the good combinations, or drawn again until the conditions hold), then
   the values, `taN` and the mistakes, as question-variable rows the core's own parser reads.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

from agents.small_steps_format import CHOICE_TYPES, ReplyError, _rows, sections

_NAME = r"[A-Za-z][A-Za-z0-9_]*"
_INTEGER = re.compile(r"^integers?\s+(-?\d+)\s*\.\.\s*(-?\d+)\s*(?:,?\s*(?:not|except|but not)\s+(.+))?$", re.I)
_ONE_OF = re.compile(r"^(?:one of\s*)?(\[.*\])$", re.I | re.S)
_DRAWN = re.compile(r"^drawn\s*:?\s*(.+)$", re.I | re.S)
# Combinations the draws filter in one go: more and a render can time out (B9's timeouts, 2026-11-03).
MAX_COMBINATIONS = 4000
# Draws the check computes on: every combination up to this many, else this many random draws.
CHECK_DRAWS = 200
_REPORT = re.compile(r"SHEETREPORT\[(.*?)\]SHEETREPORT", re.S)


@dataclass
class Parameter:
    name: str
    values: str     # a Maxima list, e.g. "[-3,-2,-1,1,2,3]"; for a drawn one, the Maxima that draws it
    count: int      # how many values (0 for a drawn one: code can't count them)
    what: str = ""

    @property
    def drawn(self) -> bool:
        return self.count == 0


@dataclass
class Sheet:
    parameters: list = field(default_factory=list)   # [Parameter]
    conditions: list = field(default_factory=list)   # [(Maxima condition, why)]
    values: list = field(default_factory=list)       # [(name, expression, what)]
    answers: list = field(default_factory=list)      # [(ans1, type, expression, what)]
    mistakes: list = field(default_factory=list)     # [(m1_1, ans1, score, expression, what)]
    good: int = -1        # draws meeting every condition, from the check (-1: not checked)
    different: int = -1   # different model answers among them

    def text(self) -> str:
        """The sheet as the steps read it."""
        lines = ["PARAMETERS:"] + [f"{p.name} | {'drawn ' + p.values if p.drawn else p.values} | {p.what}"
                                   for p in self.parameters]
        lines += ["CONDITIONS:"] + ([f"{c} | {why}" for c, why in self.conditions] or ["(none)"])
        lines += ["VALUES:"] + ([f"{n} | {e} | {w}" for n, e, w in self.values] or ["(none)"])
        lines += ["ANSWERS:"] + [f"{a} | {t} | {e} | {w}" for a, t, e, w in self.answers]
        lines += ["MISTAKES:"] + ([f"{m} | {a} | {s} | {e} | {w}" for m, a, s, e, w in self.mistakes] or ["(none)"])
        return "\n".join(lines)


def parse_sheet(text: str, input_types: list) -> Optional[Sheet]:
    """The Maxima author's sheet; None when it says the plan needs what this pipeline can't build."""
    if re.search(r"^\s*UNSUPPORTED\s*:", text or "", re.M):
        return None
    found = sections(text, {"PARAMETERS", "CONDITIONS", "VALUES", "ANSWERS", "MISTAKES", "DEVIATIONS"})
    sheet = Sheet()
    for row in _rows(found.get("PARAMETERS", "")):
        sheet.parameters.append(_parameter(row))
    sheet.conditions = conditions_from(found.get("CONDITIONS", ""))
    for row in _rows(found.get("VALUES", "")):
        if len(row) < 2 or not re.match(rf"^{_NAME}$", row[0]) or not row[1].strip():
            raise ReplyError(f"A VALUES line has the form `name | Maxima expression | what it is`, not `{' | '.join(row)}`.")
        sheet.values.append((row[0], row[1].strip().rstrip(";"), row[2] if len(row) > 2 else ""))
    for row in _rows(found.get("ANSWERS", "")):
        if len(row) < 3 or not re.match(r"^ans\d+$", row[0]) or not row[2].strip() or _prose(row[2]):
            raise ReplyError(f"An ANSWERS line has the form `ans1 | type | Maxima expression of the model answer | "
                             f"what it is`, not `{' | '.join(row)}`.")
        kind = row[1].lower()
        if kind not in input_types:
            raise ReplyError(f"{row[0]}'s type is one of {', '.join(input_types)}, not `{kind}` (if the plan needs "
                             "another kind of answer box, reply only `UNSUPPORTED: <what>`).")
        if row[2].strip().lower() in input_types:
            # Loop 13, 2026-11-03 (B31): `ta1: numerical`, the type copied where the answer goes.
            raise ReplyError(f"{row[0]}'s model answer is `{row[2].strip()}`, a box's type: write the answer itself, "
                             "a Maxima expression in the parameters and values.")
        sheet.answers.append((row[0], kind, row[2].strip().rstrip(";"), row[3] if len(row) > 3 else ""))
    if not sheet.answers:
        raise ReplyError("ANSWERS lists no answer box: one line each, `ans1 | type | Maxima expression | what it is`.")
    boxes = {a for a, _t, _e, _w in sheet.answers}
    for row in _rows(found.get("MISTAKES", "")):
        if len(row) < 4 or not re.match(r"^m\d+_\d+$", row[0]) or not row[3].strip() or _prose(row[3]):
            raise ReplyError(f"A MISTAKES line has the form `m1_1 | ans1 | score | the wrong answer as a Maxima "
                             f"expression | what the student did`, not `{' | '.join(row)}`.")
        name, box, score = row[0], row[1], row[2]
        if box not in boxes:
            raise ReplyError(f"The mistake `{name}` is on `{box}`, which isn't in ANSWERS.")
        try:
            if not 0 <= float(score) < 1:
                raise ValueError
        except ValueError:
            raise ReplyError(f"The mistake `{name}`'s score is a number from 0 to below 1, not `{score}`.") from None
        sheet.mistakes.append((name, box, score, row[3].strip().rstrip(";"), row[4] if len(row) > 4 else ""))
    names = ([p.name for p in sheet.parameters] + [n for n, _e, _w in sheet.values]
             + [m for m, _a, _s, _e, _w in sheet.mistakes])
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise ReplyError(f"{', '.join(twice)} is named twice in the sheet: one line each.")
    return sheet


_KEYWORDS = {"and", "or", "not", "if", "then", "else", "elseif", "do", "for", "thru", "while", "step", "from", "in"}


def _prose(cell: str) -> bool:
    """Two words in a row outside strings, neither a Maxima keyword: what a cell says, not an expression."""
    code = re.sub(r'"[^"]*"', '""', cell)
    return any(a.lower() not in _KEYWORDS and b.lower() not in _KEYWORDS
               for a, b in re.findall(r"(?<![\w%])([A-Za-z]{2,})\s+([A-Za-z]{2,})(?![\w(])", code))


def conditions_from(block: str) -> list:
    """[(condition, why)] from `CONDITIONS:` rows (`(none)` and empty lines left out)."""
    found = []
    for row in _rows(block):
        if row[0].strip("() .").lower() in ("none", "no", "-", ""):
            continue
        condition = row[0].strip().rstrip(";")
        if condition.count("(") != condition.count(")") or condition.count("[") != condition.count("]"):
            raise ReplyError(f"The condition `{condition}` leaves a bracket open.")
        # Prose in a condition would be code in the draws (loop 13, 2026-11-03, B26: "any integer").
        from agents.maxima_tidy import tidy
        tidied = tidy(condition + ";", "CONDITIONS")
        if any("prose made a comment" in fix for fix in tidied.fixes):
            tidied.problems.append(f"`{condition}` reads as prose.")
        if tidied.problems:
            raise ReplyError("A condition is a Maxima comparison in the parameters, nothing else: "
                             + " ".join(tidied.problems))
        condition = tidied.code.rstrip(";").strip()
        if re.match(r"^if\b", condition) and not re.search(r"\belse\b", condition):
            # `if caso = 1 then x > 0` means "when caso is 1": with no else Maxima gives false, and every
            # other draw went (the trial of 2026-11-03, B18). One reading: the other draws stay.
            condition += " else true"
        found.append((condition, row[1] if len(row) > 1 else ""))
    return found


def _parameter(row: list) -> Parameter:
    if len(row) < 2 or not re.match(rf"^{_NAME}$", row[0]):
        raise ReplyError(f"A PARAMETERS line has the form `name | integer LO..HI`, `name | one of [v1, v2, ...]` "
                         f"or `name | drawn <Maxima that draws it>`, then what it is: not `{' | '.join(row)}`.")
    name, spec, what = row[0], row[1].strip(), row[2] if len(row) > 2 else ""
    integer = _INTEGER.match(spec)
    if integer:
        low, high = int(integer.group(1)), int(integer.group(2))
        if high < low or high - low > 400:
            raise ReplyError(f"{name}'s range {low}..{high} runs backwards or is too wide (400 values at most).")
        kept_out = (integer.group(3) or "").strip()
        if kept_out and not re.fullmatch(r"-?\d+(\s*(,|and|or)\s*-?\d+)*", kept_out):
            # The varied set, 2026-11-03 night (B42): `not all of u1,u2,u3 zero` read as leaving out 1, 2 and 3.
            raise ReplyError(f"{name}: after `not`, list only the values to leave out (`not 0, 3`); a condition "
                             f"on several parameters goes in CONDITIONS, not `{kept_out}`.")
        left_out = {int(v) for v in re.findall(r"-?\d+", kept_out)}
        values = [v for v in range(low, high + 1) if v not in left_out]
        if not values:
            raise ReplyError(f"{name}'s range keeps no value.")
        return Parameter(name, "[" + ",".join(map(str, values)) + "]", len(values), what)
    listed = _ONE_OF.match(spec)
    if listed:
        inner = listed.group(1)[1:-1].strip()
        if not inner:
            raise ReplyError(f"{name}'s list of values is empty.")
        return Parameter(name, listed.group(1), _count_items(inner), what)
    drawn = _DRAWN.match(spec)
    if drawn and "rand" in drawn.group(1):
        return Parameter(name, drawn.group(1).strip().rstrip(";"), 0, what)
    raise ReplyError(f"{name}: write its values as `integer LO..HI` (with `, not V, W` to leave some out), "
                     f"`one of [v1, v2, ...]` or `drawn <Maxima with rand that draws it>`, not `{spec}`.")


def _count_items(inner: str) -> int:
    """Top-level items of a list's inside, `1, [2, 3], f(4, 5)` -> 3."""
    return len(_top_level(inner))


def _top_level(inner: str) -> list:
    """`1, [2, 3], f(4, 5)` -> ["1", "[2, 3]", "f(4, 5)"]."""
    depth, cells, current = 0, [], []
    for ch in inner:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    cells.append("".join(current).strip())
    return cells


def combinations(sheet: Sheet) -> int:
    """How many different draws the parameters can give at most (0 when one is drawn by Maxima)."""
    size = 1
    for p in sheet.parameters:
        if p.drawn:
            return 0
        size *= max(p.count, 1)
    return size


def _tied(sheet: Sheet) -> list:
    """The parameters a condition names."""
    return [p for p in sheet.parameters
            if any(re.search(rf"(?<![\w%]){re.escape(p.name)}(?![\w(])", c) for c, _ in sheet.conditions)]


def _one_draw(p: Parameter) -> str:
    return p.values if p.drawn else f"rand({p.values})"


def draw_code(sheet: Sheet) -> str:
    """
    The Maxima that draws the parameters, as question-variable rows. With conditions: the parameters a
    condition names drawn together from the combinations that meet every condition (STACK filters them on
    each variant); or, when one of them is drawn by Maxima or the combinations are more than
    MAX_COMBINATIONS, all drawn again until the conditions hold. The others each on its own.
    """
    tied = _tied(sheet)
    lines = []
    size = 1
    for p in tied:
        size *= max(p.count, 1)
    if tied and (any(p.drawn for p in tied) or size > MAX_COMBINATIONS):
        # Every parameter drawn again, in the sheet's order, until the conditions hold: a drawn one may use
        # one before it (`A | drawn genmatrix(..., n, n)`; the engine's check of the night of 2026-11-03), and
        # nine parameters in the conditions make millions of combinations (the varied set, B42), too many to list.
        test = " and ".join(f"is({c})" for c, _ in sheet.conditions)
        draws = ", ".join(f"{p.name}: {_one_draw(p)}" for p in sheet.parameters)
        lines.append("sheet_met: false;")
        lines.append(f"for sheet_k: 1 thru 500 while not sheet_met do ({draws}, sheet_met: {test});")
        return "\n".join(lines)
    if tied:
        binds = ", ".join(f"{p.name}: t[{i}]" for i, p in enumerate(tied, 1))
        test = " and ".join(f"is({c})" for c, _ in sheet.conditions)
        sets = ", ".join(f"setify({p.values})" for p in tied)
        lines.append(f"sheet_good: sublist(listify(cartesian_product({sets})), lambda([t], block([{binds}], {test})));")
        lines.append("sheet_pick: rand(sheet_good);")
        for i, p in enumerate(tied, 1):
            lines.append(f"{p.name} | sheet_pick[{i}] | {p.what or 'drawn'}")
    for p in sheet.parameters:
        if p not in tied:
            lines.append(f"{p.name} | {_one_draw(p)} | {p.what or 'drawn'}")
    return "\n".join(lines)


def variables(sheet: Sheet) -> str:
    """The question variables as rows (the core's format): the draws, the values, the model answers, the mistakes."""
    lines = [draw_code(sheet)]
    lines += [f"{n} | {e} | {w or 'computed'}" for n, e, w in sheet.values]
    lines += [f"ta{a[3:]} | {e} | the model answer to {a}" + (f": {w}" if w else "") for a, _t, e, w in sheet.answers]
    lines += [f"{m} | {e} | the mistake on {a}" + (f": {w}" if w else "") for m, a, _s, e, w in sheet.mistakes]
    return "\n".join(line for line in lines if line.strip())


def check_code(sheet: Sheet, definitions: list) -> str:
    """
    Maxima for the engine: the good draws, and on each the values, answers and mistakes, as one report
    string `sheet_report` (read_check reads it). `definitions` are the sheet's values, answers and mistakes
    as [(name, Maxima expression)], in order, as the core's tidy wrote them.
    """
    names = [p.name for p in sheet.parameters]
    if 0 < combinations(sheet) <= CHECK_DRAWS:
        every = f"sheet_all: listify(cartesian_product({', '.join(f'setify({p.values})' for p in sheet.parameters)}));"
    else:
        draws = ", ".join(f"{p.name}: {_one_draw(p)}" for p in sheet.parameters)
        every = (f"sheet_draw() := block([{', '.join(names)}], {draws}, [{', '.join(names)}]);\n"
                 f"sheet_all: makelist(sheet_draw(), sheet_k, 1, {CHECK_DRAWS});")
    binds = ", ".join(f"{n}: sheet_t[{i}]" for i, n in enumerate(names, 1))
    test = " and ".join(f"is({c})" for c, _ in sheet.conditions) or "true"
    local = ", ".join([*names, *(name for name, _e in definitions)])
    # Each definition on its own: the one that can't be computed is named, and the others still are (the varied
    # set, 2026-11-03 night, B42: one bad line made "an error" of every draw, and the model couldn't tell which).
    steps = ", ".join(f"{name}: block([sheet_e: errcatch({expression})], if sheet_e = [] then "
                      f"(sheet_failed: endcons(\"{name}\", sheet_failed), sheet_none_{name}) else sheet_e[1])"
                      for name, expression in definitions)
    position = {name: i for i, (name, _e) in enumerate(definitions, 1)}
    kinds = {a: t for a, t, _e, _w in sheet.answers}
    flags = []
    for m, box, _s, _e, _w in sheet.mistakes:
        if kinds.get(box) in CHOICE_TYPES:
            continue   # a choice's mistake is an option's value, not an expression to compare
        flags.append(f'if algebraic_equivalence(r[{position[m]}], r[{position["ta" + box[3:]]}]) '
                     f'then f: endcons("{m} equals ta{box[3:]}", f)')
        for other, other_box, _s2, _e2, _w2 in sheet.mistakes:
            if other_box == box and position[other] < position[m]:
                flags.append(f'if algebraic_equivalence(r[{position[m]}], r[{position[other]}]) '
                             f'then f: endcons("{m} equals {other}", f)')
    answers = ", ".join(f"sheet_e[1][1][{position['ta' + a[3:]]}]" for a, _t, _e, _w in sheet.answers)
    return "\n".join([
        every,
        f"sheet_ok: sublist(sheet_all, lambda([sheet_t], block([{', '.join(names)}], {binds}, {test})));",
        f"sheet_eval(sheet_t) := block([{local}, sheet_failed: []], {binds}, {steps}, "
        f"[[{', '.join(name for name, _e in definitions)}], sheet_failed]);",
        "sheet_flags(sheet_t) := block([sheet_e: errcatch(sheet_eval(sheet_t)), r, f: []], "
        "if sheet_e = [] then return([\"an error\"]), r: sheet_e[1][1], "
        "f: map(lambda([n], sconcat(n, \" can't be computed\")), sheet_e[1][2])"
        f"{''.join(', ' + flag for flag in flags)}, f);",
        "sheet_bad: sublist(map(lambda([sheet_t], [sheet_t, sheet_flags(sheet_t)]), sheet_ok), lambda([p], p[2] # []));",
        "sheet_answers: unique(map(lambda([sheet_t], block([sheet_e: errcatch(sheet_eval(sheet_t))], "
        f"if sheet_e = [] then false else [{answers}])), sheet_ok));",
        "sheet_shown: makelist(sconcat(string(sheet_bad[sheet_i][1]), \" -> \", simplode(sheet_bad[sheet_i][2], \", \")), "
        "sheet_i, 1, min(3, length(sheet_bad)));",
        "sheet_report: sconcat(length(sheet_ok), \"#\", length(sheet_answers), \"#\", length(sheet_bad), \"#\", "
        "simplode(sheet_shown, \";; \"));",
    ])


def read_check(rendered: str, sheet: Sheet) -> list:
    """
    Problems from the engine's report on the draws (check_code), each naming the draws it is about; [] when
    every good draw computes and no mistake equals its answer, or when the report isn't there to read.
    Fills in sheet.good and sheet.different.
    """
    found = _REPORT.search(rendered or "")
    if not found:
        return []
    parts = found.group(1).strip().strip('"').split("#", 3)
    if len(parts) < 4 or not all(p.strip().isdigit() for p in parts[:3]):
        return []
    good, different, bad, shown = int(parts[0]), int(parts[1]), int(parts[2]), parts[3]
    sheet.good, sheet.different = good, different
    names = [p.name for p in sheet.parameters]
    if good == 0:
        return ["No draw meets every condition: loosen one of them, or widen a parameter's values."]
    problems = []
    if bad:
        examples = []
        for item in shown.split(";; "):
            values, _arrow, what = item.partition(" -> ")
            values = values.strip()
            cells = _top_level(values[1:-1]) if values.startswith("[") else [values]
            examples.append(", ".join(f"{n} = {v}" for n, v in zip(names, cells)) + f": {what}")
        problems.append(f"On {bad} of {good} good draws the sheet goes wrong, e.g. " + "; ".join(examples)
                        + ". Keep those draws out with a CONDITION, or define what goes wrong so it can't.")
    if different == 1 and good > 1:
        problems.append(f"All {good} good draws give the same model answers: make the answers depend on the parameters.")
    return problems


def check_xml(code: str, report: str = "sheet_report", marker: str = "SHEETREPORT") -> str:
    """
    A question that only runs `code` and shows its report: what the engine renders for the check. `report`
    is the variable `code` leaves the report in, shown between `marker[` and `]marker` (the variants'
    check, agents/variant_checks.py, uses its own).
    """
    cdata = code.replace("]]>", "]]]]><![CDATA[>")
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<quiz><question type=\"stack\"><name><text>sheet check</text></name>"
            f"<questiontext format=\"html\"><text><![CDATA[<p>{marker}[{{#{report}#}}]{marker}</p>]]></text>"
            "</questiontext><generalfeedback format=\"html\"><text></text></generalfeedback><defaultgrade>1</defaultgrade>"
            "<penalty>0</penalty><hidden>0</hidden><idnumber></idnumber><stackversion><text></text></stackversion>"
            f"<questionvariables><text><![CDATA[{cdata}]]></text></questionvariables>"
            "<specificfeedback format=\"html\"><text></text></specificfeedback>"
            "<questionnote format=\"html\"><text></text></questionnote><deployedseed>1</deployedseed></question></quiz>")
