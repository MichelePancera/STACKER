"""
The code tools on a whole fields text, the format the AI author writes
(agents/author_fields.py), so the pipeline it builds in (ours) mends and
checks what Small steps does, with no model (2026-11-03; Michele: "the
improvements we make, put them in the other pipeline too, when it makes
sense"; docs/small_steps_pipeline.md §7, step 8).

WHAT IT DOES, block by block, leaving every other line as written:
- QUESTIONVARIABLES and each PRT's FEEDBACKVARIABLES: tidy_maxima
  (agents/maxima_tidy.py). Its mends go in; what it reports comes back as
  problems for the free local retry.
- QUESTIONTEXT, GENERALFEEDBACK and each node's TRUEFEEDBACK/FALSEFEEDBACK:
  tidy_castext's mends (agents/castext_tidy.py): `<` in maths, `@q@`,
  Markdown bold, and a value that can be negative in parentheses after a
  times sign or a bracket. A feedback in another script than the question text is a
  problem.
- An INPUT's SYNTAXHINT that is a sentence becomes a placeholder (SYNTAXATTRIBUTE: 1).
- With tidy_maxima, the numcheck block first in QUESTIONVARIABLES when the
  question calls real_number_p, equal_p ... and defines none
  (agents/numcheck_block.py).

WHAT IT DOESN'T: the mends tied to Small steps' row format (NEED, ADD,
`name | expression | what`); the answer boxes' missing tags, since in ours a
PRT is named freely (`prt1`), so `[[feedback:prt_ans1]]` would name nothing
(bank sweep, 2026-11-03: 48 questions would have had one added); and the
sign shown by a variable code defines,
which would add a variable the author didn't write; ours' display check
still reads every render for signs.
"""

import dataclasses
import re

from agents.castext_tidy import (box_left_in_maths, boxes_out_of_maths, correct_said_once, drawings_that_start, nothing_but_correct, sets_with_braces, language_problems, math_comparisons, names_that_can_be_negative,
                                 parenthesised_negatives, plain_markup, plots_out_of_maths)
from agents.maxima_tidy import RANDOM_PLACE, tidy
from agents.numcheck_block import with_numcheck

_TOP = re.compile(r"^(QUESTIONTEXT|QUESTIONVARIABLES|GENERALFEEDBACK|QUESTIONNOTE|PENALTY|DEVIATIONS):\s*$"
                  r"|^(INPUT|PRT|QTEST) \w+:\s*$")
_NODE_LINE = re.compile(r"^(NODE \d+|DESCRIPTION|TEST|ANSWERTEST|SANS|TANS|TESTOPTIONS|QUIET|TRUESCORE|FALSESCORE|"
                        r"TRUENEXT|FALSENEXT|TRUEPENALTY|FALSEPENALTY|TRUEFEEDBACK|FALSEFEEDBACK|TRUEANSWERNOTE|"
                        r"FALSEANSWERNOTE|SCOREMODE|VALUE|AUTOSIMPLIFY|FEEDBACKSTYLE)\s*:")
_FEEDBACK_LINE = re.compile(r"^((?:TRUE|FALSE)FEEDBACK:[ \t]*)(.*)$")


def tidy_fields(fields_text: str, tools) -> tuple:
    """(fields text, fixes, problems): the tools in `tools` ("tidy_maxima", "tidy_castext") on each block."""
    tools = set(tools or ())
    if not tools & {"tidy_maxima", "tidy_castext"} or not fields_text:
        return fields_text, [], []
    blocks = _blocks(fields_text)
    question_text = next((body for header, body in blocks if header.startswith("QUESTIONTEXT")), "")
    variables = next((body for header, body in blocks if header.startswith("QUESTIONVARIABLES")), "")
    signed = names_that_can_be_negative(variables)
    fixes, problems, out = [], [], []
    for header, body in blocks:
        if header.startswith("QUESTIONVARIABLES") and "tidy_maxima" in tools:
            body = _maxima(body, "QUESTIONVARIABLES", fixes, problems)
        elif header.startswith(("QUESTIONTEXT", "GENERALFEEDBACK")) and "tidy_castext" in tools:
            body, more = _castext(body, signed)
            fixes += [f"{header.rstrip(':')}: {fix}" for fix in more]
            if header.startswith("QUESTIONTEXT"):
                problems += box_left_in_maths(body)
            if header.startswith("GENERALFEEDBACK"):
                problems += language_problems(body, question_text, "The worked solution")
        elif header.startswith("INPUT ") and "tidy_castext" in tools:
            body = _hint_in_words(header.rstrip(":"), body, fixes)
        elif header.startswith("PRT "):
            body = _prt(header.split()[1].rstrip(":"), body, tools, question_text, signed, fixes, problems)
        out.append((header, body))
    if "tidy_maxima" in tools:
        out = _numcheck_added(out, fixes)
    text = "\n".join((f"{header}\n{body}" if header else body).rstrip("\n") for header, body in out)
    return text + ("\n" if fields_text.endswith("\n") else ""), fixes, problems


_SIMPLIFY_OFF = re.compile(r"(?m)^\s*QUESTIONSIMPLIFY:\s*(?:0|false|no)\s*$", re.I)
_NUMBER_DRAWN = re.compile(r"(?m)^(\s*[A-Za-z_]\w*\s*:\s*)((?:[\d\s+\-*/(),.\[\]]|\brand(?:_with_prohib|_with_step)?\()+)(;\s*)$")


def random_numbers_worked_out(fields_text: str) -> tuple:
    """
    (fields text, fixes): with QUESTIONSIMPLIFY off, `p: rand(5)+1` stays `4+1`, is shown so, and stops the question as a
    place in a list. A repair that switched it off spent three tries and three minutes there (T17, 2026-12-30). Only plain
    numbers get `ev(..., simp)`: an expression may be meant to stay as written. Unlike tidy_fields, for an edit too.
    """
    if not _SIMPLIFY_OFF.search(fields_text or ""):
        return fields_text, []
    fixes, out = [], []
    for header, body in _blocks(fields_text):
        if header.startswith("QUESTIONVARIABLES") and not re.search(r"(?m)^\s*simp\s*:", body):
            body, places = RANDOM_PLACE.subn(r"[ev(\1,simp)]", body)

            def worked_out(match) -> str:
                if "rand" not in match[2] or not re.search(r"\)\s*[-+*/]|[-+*/]\s*rand", match[2]):
                    return match[0]
                fixes.append(match[1].strip(" :\n"))
                return f"{match[1]}ev({match[2].strip()}, simp){match[3]}"
            body = _NUMBER_DRAWN.sub(worked_out, body)
            fixes += ["a place in a list"] * bool(places)
        out.append(f"{header}\n{body}" if header else body)
    return ("\n".join(out), [f"QUESTIONVARIABLES: worked out with `ev(..., simp)`, simplification being off: {', '.join(fixes)}"]) if fixes else (fields_text, [])


# Each of these also asks whether the answer equals the teacher's (agents/answer_tests.py).
_FORM_AND_VALUE = ("SingleFrac", "PartFrac", "FacForm", "CompSquare")


def value_before_form(fields_text: str, existing_fields: str = "") -> tuple:
    """
    (fields text, fixes): a tree that asks first "is it one fraction?" and, on yes, "is it right?" can never reach its second no:
    SingleFrac says no to a wrong value too. Every wrong sum was told "write it as one fraction", and the hint for adding the
    denominators was never seen (T41, 2026-12-31). The two nodes change places, each with its own words.
    A tree that was already so in an edited question is left.
    """
    from agents.prt_qtest_format import format_prt_spec_body, parse_prt_spec
    blocks, swapped = _blocks(fields_text or ""), {}
    for at, (header, body) in enumerate(blocks):
        if not header.startswith("PRT ") or body.strip() in (existing_fields or ""):
            continue
        name = header.strip()[4:].rstrip(":").strip()
        try:
            spec = parse_prt_spec(name, body)
        except ValueError:
            continue
        form = spec.nodes[0]
        value = next((node for node in spec.nodes if node.name == form.truenext), None)
        roads = [to for node in spec.nodes for to in (node.truenext, node.falsenext)]
        same = value is not None and all("".join(getattr(form, side).split()) == "".join(getattr(value, side).split()) for side in ("sans", "tans"))
        if form.test not in _FORM_AND_VALUE or not same or value.test != "AlgEquiv" or form.falsenext is not None or roads.count(value.name) != 1 or form.name in roads:
            continue
        # The value's node takes the first place, and keeps its no; the form's takes the second, with the value's yes.
        first, second = dataclasses.replace(value, name=form.name), dataclasses.replace(form, name=value.name)
        for field in dataclasses.fields(value):
            if field.name.startswith("true"):
                setattr(first, field.name, getattr(form, field.name))
                setattr(second, field.name, getattr(value, field.name))
        first.truenext, first.truefeedback = value.name, ""
        spec.nodes = [first if node is form else second if node is value else node for node in spec.nodes]
        blocks[at] = (header, format_prt_spec_body(spec) + "\n")
        swapped[name] = (form.name, value.name)
    if not swapped:
        return fields_text, []

    def end(match) -> str:
        """An author's test that ends at one of the two noes, at its new place."""
        one, other = swapped.get(match[2], (None, None))
        node = int(match[3])
        return f"{match[1]}NODE{other if node == one else one if node == other else node}-F"
    out = [(header, re.sub(r"(?m)^(EXPECT (\w+):[ \t]*)NODE(\d+)-F", end, body) if header.startswith("QTEST") else body) for header, body in blocks]
    return "\n".join(f"{header}\n{body}" if header else body for header, body in out), \
        [f"PRT {name}: asks whether the value is right before asking its form, which said no to every wrong value" for name in swapped]


def one_message_each(fields_text: str, existing_fields: str = "") -> tuple:
    """
    (fields text, fixes): "Not yet. Look for two numbers..." said by a node's no on the way to the node that gives full marks: the right answer was told
    "Not yet" and "Correct" together (T36, 2026-12-31); and the sign mistake, worth 0.4, "Not yet" and its own hint. Those words go, where every
    end they lead to has words of its own or full marks, so nobody is left with none. A tree that was already so in an edited question is left.
    """
    from agents.prt_qtest_format import format_prt_spec_body, parse_prt_spec
    blocks, quiet = _blocks(fields_text or ""), []
    for at, (header, body) in enumerate(blocks):
        if not header.startswith("PRT ") or body.strip() in (existing_fields or ""):
            continue
        name = header.strip()[4:].rstrip(":").strip()
        try:
            spec = parse_prt_spec(name, body)
        except ValueError:
            continue
        nodes = {node.name: node for node in spec.nodes}

        def ends(start, seen=()) -> list:
            """(gives full marks, has words) of each end reached from this node."""
            node, found = nodes.get(start), []
            if node is None or start in seen:
                return []
            for to, score, words, usual in ((node.truenext, node.truescore, node.truefeedback, "1"), (node.falsenext, node.falsescore, node.falsefeedback, "0")):
                try:
                    full = float(score or usual) >= 1
                except ValueError:   # a score worked out by the tree: not known here
                    full = False
                found += [(full, bool(words.strip()))] if to is None else ends(to, (*seen, start))
            return found
        changed = False
        for node in spec.nodes:
            after = ends(node.falsenext) if node.falsenext is not None and node.falsefeedback.strip() else []
            if after and all(full or words for full, words in after):
                node.falsefeedback, changed = "", True
        if changed:
            blocks[at] = (header, format_prt_spec_body(spec) + "\n")
            quiet.append(name)
    if not quiet:
        return fields_text, []
    return "\n".join(f"{header}\n{body}" if header else body for header, body in blocks), \
        [f"PRT {name}: words said on the way to a node that has its own, so that two messages came together, taken out" for name in quiet]


def full_marks_within_reach(fields_text: str) -> tuple:
    """
    (fields text, fixes): a tree whose best answer scores 0.5, because the question's marks were shared out inside the trees,
    as STACK wants it: its scores up to 1 and the share in the tree's VALUE. The mark is the same. It was refused, and an
    author's try went on the arithmetic (T50, 2026-12-30). Only where every score is a plain number set with `=`.
    """
    from agents.prt_qtest_format import parse_prt_spec, score_routes
    if not fields_text:
        return fields_text, []
    blocks, share = _blocks(fields_text), {}
    for header, body in blocks:
        if not header.startswith("PRT "):
            continue
        name = header.strip()[4:].rstrip(":").strip()
        try:
            spec = parse_prt_spec(name, body)
        except ValueError:
            continue
        routes = score_routes(spec)
        plain = all((mode or "=") == "=" for node in spec.nodes for mode in (node.truescoremode, node.falsescoremode))
        if plain and routes and all(route.score is not None for route in routes) and 0 < max(r.score for r in routes) < 1 - 1e-9:
            share[name] = (max(r.score for r in routes), float(spec.value or 1))
    if not share:
        return fields_text, []

    def up(number: str, best: float) -> str:
        return f"{min(1.0, float(number) / best):.4g}"
    out = []
    for header, body in blocks:
        name = header.strip()[4:].rstrip(":").strip() if header.startswith("PRT ") else ""
        if name in share:
            best, value = share[name]
            body = re.sub(r"^((?:TRUE|FALSE)SCORE:[ \t]*)([\d.]+)", lambda m: m.group(1) + up(m.group(2), best), body, flags=re.M)
            body = f"VALUE: {best * value:.4g}\n" + re.sub(r"^VALUE:.*\n?", "", body, flags=re.M)
        elif header.startswith("QTEST"):
            body = re.sub(r"^(EXPECT (\w+):.*?\bSCORE=)([\d.]+)", lambda m: m.group(1) + up(m.group(3), share[m.group(2)][0]) if m.group(2) in share else m.group(0),
                          body, flags=re.M)
        out.append(f"{header}\n{body}" if header else body)
    return "\n".join(out), [f"PRT {name}: its best answer scored {best:g}; now 1, with {best * value:.4g} as the tree's weight" for name, (best, value) in share.items()]


def hints_in_words(fields_text: str, existing_fields: str) -> tuple:
    """(fields text, fixes): on an edit, only a hint the edit wrote: "Please enter an algebraic expression" sat in the box as its content (T47, 2026-12-30)."""
    fixes, out = [], []
    for header, body in _blocks(fields_text):
        hint = re.search(r"^SYNTAXHINT:.*$", body, re.M) if header.startswith("INPUT ") else None
        if hint and hint[0].strip() not in (existing_fields or ""):
            body = _hint_in_words(header.rstrip(":"), body, fixes)
        out.append((header, body))
    if not fixes:
        return fields_text, []
    text = "\n".join((f"{header}\n{body}" if header else body).rstrip("\n") for header, body in out)
    return text + ("\n" if fields_text.endswith("\n") else ""), fixes


def _hint_in_words(name: str, body: str, fixes: list) -> str:
    """
    A syntax hint that is a sentence, shown grey in the box and not as its content: "Give your answer as a fraction in lowest
    terms." had to be deleted by the student first, and typed after it 2.4 was "invalid final character" (tester T20, 2026-12-30).
    """
    hint = re.search(r"^SYNTAXHINT:[ \t]*(.+)$", body, re.M)
    if not hint or len(re.findall(r"(?<!\S)[^\W\d_]{2,}(?=[\s.,:;!?]|$)", hint.group(1))) < 3 or re.search(r"^SYNTAXATTRIBUTE:[ \t]*1", body, re.M):
        return body
    fixes.append(f"{name}: its hint is words, so it is shown grey in the empty box")
    if re.search(r"^SYNTAXATTRIBUTE:", body, re.M):
        return re.sub(r"^SYNTAXATTRIBUTE:.*$", "SYNTAXATTRIBUTE: 1", body, flags=re.M)
    return body[:hint.end()] + "\nSYNTAXATTRIBUTE: 1" + body[hint.end():]


def _numcheck_added(blocks: list, fixes: list) -> list:
    """The blocks with the numcheck block first in QUESTIONVARIABLES when the question calls its functions and defines none."""
    prts = "\n".join(body for header, body in blocks if header.startswith("PRT "))
    out = []
    for header, body in blocks:
        if header.startswith("QUESTIONVARIABLES"):
            added = with_numcheck(body.strip("\n"), prts)
            if added != body.strip("\n"):
                fixes.append("QUESTIONVARIABLES: the numcheck block added, which the functions it calls "
                             "(real_number_p, equal_p, ...) need")
                body = added
        out.append((header, body))
    return out


def _blocks(text: str) -> list:
    """[(header line or "", body)] in order; joining them gives the text back."""
    blocks, header, lines = [], "", []
    for line in text.split("\n"):
        if _TOP.match(line.strip()):
            blocks.append((header, "\n".join(lines)))
            header, lines = line, []
        else:
            lines.append(line)
    blocks.append((header, "\n".join(lines)))
    return [(h, b) for h, b in blocks if h or b.strip()]


def _maxima(code: str, where: str, fixes: list, problems: list) -> str:
    tidied = tidy(code, where)
    fixes += tidied.fixes
    problems += tidied.problems
    return tidied.code if tidied.fixes else code


def _castext(text: str, signed: set) -> tuple:
    text, fixes = math_comparisons(text)
    text, more = plain_markup(text)
    fixes += more
    text, more = plots_out_of_maths(text)
    fixes += more
    text, more = drawings_that_start(text)
    fixes += more
    text, more = boxes_out_of_maths(text)
    fixes += more
    text, more = sets_with_braces(text)
    fixes += more
    text, more = parenthesised_negatives(text, signed)
    return text, fixes + more


_FIRST_SENTENCE = re.compile(r"^\s*(<p>)?\s*([^<\\{]{12,}?[.!])(?=\s|<|$)\s*")


def _said_twice(body: str) -> tuple:
    """
    (PRT body, how many): a node whose feedback opens with the sentence the student has just read from the node before it:
    "Not the side that maximises the area." stood twice under one answer (T08, 2026-12-30). Taken out of the second only
    where every road to that node has said it.
    """
    lines, node, nodes = body.split("\n"), None, {}
    for at, line in enumerate(lines):
        field = re.match(r"\s*(NODE (\d+)|TRUENEXT|FALSENEXT|TRUEFEEDBACK|FALSEFEEDBACK)\s*:[ \t]*(.*)$", line)
        if field and field[2]:
            node = nodes.setdefault(field[2], {})
        elif field and node is not None:
            node[field[1]] = (at, field[3].strip())
    roads = {}
    for own in nodes.values():
        for side in ("TRUE", "FALSE"):
            to, said = own.get(f"{side}NEXT", (0, ""))[1], _FIRST_SENTENCE.match(own.get(f"{side}FEEDBACK", (0, ""))[1])
            if to in nodes:
                roads.setdefault(to, []).append(said[2] if said else "")
    out = 0
    for to, before in roads.items():
        for side in ("TRUE", "FALSE"):
            at, text = nodes[to].get(f"{side}FEEDBACK", (0, ""))
            opens = _FIRST_SENTENCE.match(text)
            if opens and set(before) == {opens[2]}:
                left = (opens[1] or "") + text[opens.end():]
                lines[at] = f"{side}FEEDBACK: " + ("" if left.strip() in ("", "<p></p>", "<p>") else left)
                out += 1
    return "\n".join(lines), out


def _zero_to_stop(body: str) -> tuple:
    """
    (PRT body, how many): "TRUENEXT: 0" meant as "stop". A branch that goes to its own node, or back to node 0 where every answer
    starts, can never be right, and has one reading. The question was refused twice for it, and the first thing a teacher saw was a
    draft that didn't work (T42, 2026-12-31). -1 is what stops.
    """
    lines, node, out = body.split("\n"), "", 0
    starts = re.findall(r"(?m)^\s*NODE (\d+)\s*:", body)
    for at, line in enumerate(lines):
        if (here := re.match(r"\s*NODE (\d+)\s*:", line)):
            node = here[1]
        elif node and (to := re.match(r"(\s*(?:TRUE|FALSE)NEXT\s*:\s*)(\d+)\s*$", line)) and (to[2] == node or to[2] == "0" == starts[0]):
            lines[at], out = f"{to[1]}-1", out + 1
    return "\n".join(lines), out


def _prt(name: str, body: str, tools: set, question_text: str, signed: set, fixes: list, problems: list) -> str:
    """A PRT block: its FEEDBACKVARIABLES through tidy_maxima, each node's feedback through tidy_castext."""
    body, stopped = _zero_to_stop(body)
    if stopped:
        fixes.append(f"PRT {name}: a branch that went back to where it came from stops there")
    lines, out, i = body.split("\n"), [], 0
    # STACK's own words are shown only in its standard style, and a node's score comes before its feedback.
    standard, full = not re.search(r"(?m)^\s*FEEDBACKSTYLE:\s*[^1\s]", body), False
    goes_on = False   # the node's true branch leads to another one
    while i < len(lines):
        line = lines[i]
        if (to := re.match(r"\s*(NODE \d+|TRUENEXT)\s*:\s*(\S*)", line)):
            goes_on = to.group(1) == "TRUENEXT" and to.group(2) not in ("", "-1")
        if (said := re.match(r"\s*(NODE \d+|TRUESCORE)\s*:\s*(\S*)", line)):
            full = said.group(1) == "TRUESCORE" and said.group(2) in ("1", "1.0")
        if line.strip().startswith("FEEDBACKVARIABLES:") and "tidy_maxima" in tools:
            first = line.split(":", 1)[1].strip()
            code = [first] if first else []
            i += 1
            while i < len(lines) and not _NODE_LINE.match(lines[i].strip()):
                code.append(lines[i])
                i += 1
            out += ["FEEDBACKVARIABLES:", _maxima("\n".join(code), f"PRT {name} FEEDBACKVARIABLES", fixes, problems)]
            continue
        feedback = _FEEDBACK_LINE.match(line.strip())
        if feedback and "tidy_castext" in tools:
            html, more = _castext(feedback.group(2), signed)
            if full and standard and feedback.group(1).startswith("TRUE"):
                html, once = correct_said_once(html)
                more = more + once
                if not goes_on:
                    html, once = nothing_but_correct(html)
                    more = more + once
            fixes += [f"PRT {name}: {fix}" for fix in more]
            problems += language_problems(html, question_text, f"PRT {name}'s feedback")
            line = feedback.group(1) + html
        out.append(line)
        i += 1
    body, twice = _said_twice("\n".join(out)) if "tidy_castext" in tools else ("\n".join(out), 0)
    if twice:
        fixes.append(f"PRT {name}: took out a sentence the node before it has just said")
    return body
