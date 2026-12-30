"""
The short form of "Write it myself": a text, its right answer, the numbers that change and the usual mistakes, made
into a whole STACK question by code. No AI and no key.

WHY (2026-12-29). A blind tester with a question in mind and no AI met Moodle's form: Maxima, ta1, PRT, AlgEquiv, the
answer written twice. "A simple form of question text and correct answer" is what they asked for. The engine that
turns Small steps' form into a question (agents/question_form.py) needs only what a teacher decides, so a teacher can
fill one in too: this module takes theirs, written as people write, and gives the sections of the hand editor.

WHAT A PERSON WRITES:
    text      "Solve {a}x + {b} = {c}": a name in braces is a number that changes. Maths can be marked with $...$;
              without any, it is found (_with_maths). Each line is a paragraph. [[ans1]] places a box; none: at the end.
    values    {"a": "2..9", "b": "-5..5"}: a range, a list (2, 3, 5), or worked out from the others (a*b)
    only_if   "b # 0", a condition a line
    boxes     [{"kind": "expression" | "choice", "answer", "check", "right", "otherwise",
                "mistakes": [{"answer", "says"}], "options": [{"text", "right", "says"}]}]
    solution  the worked solution

`build` answers {"sections", "seeds", "variants", "notes"} or {"problems": [{"where", "says"}]}, never both. Its problems are in
the words of the form.
"""

import html
import re

from agents import question_form
from agents.castext_tidy import percent_signs
from agents.question_form import CHECKS, FormProblem
from agents.small_steps_sheet import check_xml

VARIANTS = 10
# What a student reads when the person wrote nothing. The page shows both, filled in, so they are written in the question's own language.
OTHERWISE = "<p>That isn't right. Check each step and try again.</p>"
NEARLY = "<p>The value is right, but it isn't written as asked.</p>"
SHUFFLED = 4   # orders of a choice's options, when nothing else changes
MOST_BOXES = 6

_NAME = r"[A-Za-z][A-Za-z0-9_]*"
_BRACED = re.compile(r"(?<!\{)\{\s*(" + _NAME + r")\s*\}(?!\})")
_NAMED = re.compile(r"\{\s*(" + _NAME + r")\s*\}")
_COMMAND = re.compile(r"\\(?:[a-zA-Z]+(?:\[[^\]]*\])?|.)", re.S)
# Commands that take nothing in braces: what follows them is the person's.
_BARE = {"cdot", "times", "div", "pm", "mp", "le", "leq", "ge", "geq", "ne", "neq", "lt", "gt", "to", "quad", "left", "right"}
_DOUBLE = re.compile(r"\{\{\s*(" + _NAME + r")\s*\}\}")
_BOX = re.compile(r"\[\[\s*ans\d+\s*\]\]")
_MARKED = re.compile(r"\$\$?.+?\$\$?|\\\(.+?\\\)|\\\[.+?\\\]", re.S)
_WORDY = re.compile(r"^[A-Za-zÀ-ÿ'’-]{2,}$")
_FUNCTION = re.compile(r"^(?:sin|cos|tan|ln|log|exp|sqrt)\b", re.I)
_LATEX = {"sin": r"\sin", "cos": r"\cos", "tan": r"\tan", "ln": r"\ln", "log": r"\log", "exp": r"\exp"}


_RAISED = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _closing(text: str, at: int) -> int:
    """Where the brace opened at `at` closes, or -1."""
    depth = 0
    for i in range(at, len(text)):
        if text[i] in "{}" and (i == 0 or text[i - 1] != "\\"):
            depth += 1 if text[i] == "{" else -1
            if not depth:
                return i
    return -1


def _values(text: str, show, inside: bool = False) -> str:
    """
    The text with each number that changes put as `show` says. {a} is one, in LaTeX too, except where the braces are LaTeX's own:
    around the whole of what a command takes, \\frac{x}{2}, and in there after ^ or _. Two braces, {{a}}, are always one.
    `\\frac{{a}+{a}\\sqrt{8}}{{a}}` once kept its letters above the line (blind tester, 2026-12-29).
    """
    out, i = [], 0
    while i < len(text):
        command = _COMMAND.match(text, i)
        if command:
            out.append(command.group(0))
            i = command.end()
            while command.group(0)[1].isalpha() and command.group(0)[1:] not in _BARE and text[i:i + 1] == "{":
                end = _closing(text, i)
                if end < 0:
                    break
                taken = text[i + 1:end]
                out.append("{" + (taken if re.fullmatch(_NAME, taken.strip()) else _values(taken, show, True)) + "}")
                i = end + 1
                if command.group(0) == "\\end" or (command.group(0) == "\\begin" and taken not in ("array", "tabular")):
                    break   # \\begin{cases} takes its name only
            continue
        double, single = _DOUBLE.match(text, i), _NAMED.match(text, i)
        raised = i > 0 and text[i - 1] in "^_"
        if double:
            out.append("{" + show(double.group(1)) + "}")
            i = double.end()
        elif single and raised:
            out.append(single.group(0) if inside else "{" + show(single.group(1)) + "}")
            i = single.end()
        elif single:
            out.append(show(single.group(1)))
            i = single.end()
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def names(form: dict) -> list:
    """The numbers that change: the names in braces, in the order they are written, text first."""
    said = [str(form.get("text") or ""), str(form.get("solution") or "")]
    for box in form.get("boxes") or []:
        said += [str(box.get(k) or "") for k in ("answer", "right", "otherwise")]
        said += [str(one.get(k) or "") for one in [*(box.get("mistakes") or []), *(box.get("options") or [])]
                 for k in ("answer", "text", "says")]
    found = []
    for text in said:
        _values(text, lambda name: found.append(name) or "")
    return list(dict.fromkeys(found))


# --- As people write -> as the form reads -------------------------------------------------------------

def _expression(text: str, given: set) -> str:
    """An answer as a person writes it, in Maxima: {a} is a, |x| is abs(x), pi and e are the numbers."""
    text = _BRACED.sub(r"(\1)", _DOUBLE.sub(r"{\1}", str(text or "").strip().strip("$")))
    text = re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "^" + m.group(0).translate(_RAISED), text)
    text = re.sub(r"\((" + _NAME + r")\)", lambda m: m.group(1) if _alone(text, m) else m.group(0), text)
    text = re.sub(r"\|([^|]+)\|", r"abs(\1)", text)
    if "pi" not in given:
        text = re.sub(r"(?<![\w%])pi(?!\w)(?:\s*(?=\())?", lambda m: "%pi*" if text[m.end():m.end() + 1] == "(" else "%pi", text)
    if "e" not in given:
        text = re.sub(r"(?<![\w%])e(?!\w)(?!\()", "%e", text)
    text = re.sub(r"(?<=[\w)])(?<!\band)(?<!\bor)(?<!\bnot)[ \t]+(?=[\w(%])(?!(?:and|or|not)\b)", "*", text)   # 3 cos(x)
    # 2x is 2*x everywhere; ab is a*b only when both are numbers that change.
    text = re.sub(r"(?<![\w.%])([a-zA-Z]{2,4})(?![\w(])",
                  lambda m: "*".join(m.group(1)) if m.group(1) not in given and set(m.group(1)) <= given | set("xyzt") else m.group(1), text)
    text = re.sub(r"(?<![\w%])(" + "|".join(sorted(map(re.escape, given), key=len, reverse=True)) + r")\s*(?=\()", r"\1*", text) if given else text
    return text


def _slip(answer: str) -> str:
    """What STACK would only refuse much later, in its own words or by never ending; "" when there is nothing."""
    if re.fullmatch(r"-?\d+,\d+", answer):
        return f"a decimal is written with a point here: {answer.replace(',', '.')}. (Two answers go in a set: {{{answer}}}.)"
    if re.search(r"\bor\b", answer) and not re.search(r"[<>]", answer):
        return "one answer a box: write two solutions as a set, {2, 3}, and ask for a set in the text."
    return ""


def _unknown(answer: str, known: set, none: str = "x") -> str:
    """The letter an answer is written in, for a check that needs one (factored in t): x when it is there."""
    letters = [n for n in re.findall(r"(?<![a-zA-Z_%])[a-zA-Z](?!\w)(?!\s*\()", answer) if n not in known]
    return "x" if "x" in letters else letters[0] if letters else none


def _alone(text: str, match: re.Match) -> bool:
    """Whether `(a)` can lose its brackets: nothing right before or after that would run into the name."""
    before, after = text[:match.start()], text[match.end():]
    return not re.search(r"[\w)%]\s*$", before) and not re.match(r"\s*[\w(]", after)


def _shown(text: str) -> str:
    """{a} as a value to show, inside maths; |x| safe from the form's own bars."""
    return percent_signs(_values(text, lambda name: "{@" + name + "@}")).replace("|", r"\vert ")


def _in_maths(piece: str) -> str:
    piece = re.sub(r"(?<!\\)\b(sin|cos|tan|ln|log|exp)\b", lambda m: _LATEX[m.group(1)], piece)
    piece = re.sub(r"(?<!\\)\bsqrt\(([^()]*)\)", r"\\sqrt{\1}", piece)
    piece = re.sub(r"(?<=[\w})])\s*\*\s*(?=[\w({\\])", lambda m: r"\cdot ", piece)
    piece = re.sub(r"\^\(([^()]*)\)", r"^{ \1 }", piece)
    return "\\(" + _shown(piece) + "\\)"


def _is_maths(token: str) -> bool:
    bare = token.strip(".,;:?!()")
    if not bare:
        return False
    if _BRACED.search(token) or _FUNCTION.match(bare):
        return True
    if re.fullmatch(r"[a-zA-Z]'{0,2}\([a-zA-Z0-9]\)", token.strip(".,;:?!")):   # f(x)
        return True
    if re.search(r"[=+*/^<>|]", bare) and not re.fullmatch(r"[A-Za-z]{2,}/[A-Za-z]{2,}", bare):
        return True
    return bool(re.fullmatch(r"-?\d+(?:\.\d+)?[a-z]?|[b-hj-zA-HJ-Z]|[-−]", bare))


def _with_maths(text: str) -> str:
    """
    A line with no maths marked, its maths found: the longest runs of tokens that aren't words, kept when they hold a
    number that changes or a sign. "Solve {a}x + {b} = {c}." -> "Solve \\({@a@}x + {@b@} = {@c@}\\)."
    """
    tokens, out, run = re.split(r"(\s+)", text), [], []

    def close() -> None:
        while run and not run[-1].strip():
            out_space.insert(0, run.pop())
        said = "".join(run)
        if said:
            if _BRACED.search(said) or re.search(r"[=+*^<>|]|[a-z]'*\(\w\)|\d[a-z]|(?<=\w)/(?=\w)", said) or _FUNCTION.match(said) or re.fullmatch(r"[b-hj-zB-HJ-Z][.,;:?!]*", said):
                tail = re.search(r"[.,;:?!]*$", said).group(0)
                body = said[:len(said) - len(tail)] if tail else said
                out.append(_in_maths(body) + tail)
            else:
                out.append(html.escape(said, quote=False))
        run.clear()
    out_space = []
    for token in tokens:
        if not token.strip():
            (run if run else out).append(token)
        elif _BOX.fullmatch(token.strip(".,;:")) or not _is_maths(token):
            close()
            out += out_space + [token if _BOX.search(token) or "<" in token else html.escape(token, quote=False)]
            out_space.clear()
        else:
            run.append(token)
            if re.search(r"[.;:?!]$", token) or token.endswith(","):
                close()
                out += out_space
                out_space.clear()
    close()
    out += out_space
    return "".join(out)


def _line(text: str) -> str:
    if not _MARKED.search(text):
        return _with_maths(text)
    out, at = [], 0
    for match in _MARKED.finditer(text):
        out += [_plain(text[at:match.start()]), _marked(match.group(0))]
        at = match.end()
    return "".join(out + [_plain(text[at:])])


def _plain(text: str) -> str:
    """Words beside maths the person marked: a value alone is shown as maths."""
    held = re.split(r"(</?[a-zA-Z][^<>]*>|\[\[\s*ans\d+\s*\]\])", text)
    return "".join(piece if n % 2 else _BRACED.sub(r"\\({@\1@}\\)", html.escape(piece, quote=False).replace("|", "&#124;"))
                   for n, piece in enumerate(held))


def _marked(maths: str) -> str:
    if maths.startswith("$$"):
        return "\\[" + _shown(maths.strip("$")) + "\\]"
    return "\\(" + _shown(maths.strip("$")) + "\\)" if maths.startswith("$") else _shown(maths)


def rich(text: str) -> str:
    """What a person wrote, as the question holds it: a paragraph a line, its maths marked. Their own HTML stays."""
    text = str(text or "").replace("\r\n", "\n").strip()
    if not text:
        return ""
    if re.search(r"</?(?:p|div|ul|ol|table|br)\b", text, re.I):
        return "".join(_line(piece) if not piece.startswith("<") else piece for piece in re.split(r"(<[^<>]+>)", text))
    return "".join(f"<p>{_line(line.strip())}</p>" for line in text.split("\n") if line.strip())


# --- The form -----------------------------------------------------------------------------------------

def _source(form: dict) -> list:
    """The person's form as agents/question_form.py's [(label, body)]."""
    given = [n for n in names(form)]
    values = {str(k).strip(): str(v or "").strip() for k, v in (form.get("values") or {}).items() if str(k).strip()}
    known = set(given) | set(values)
    boxes = (form.get("boxes") or [])[:MOST_BOXES]
    if not str(form.get("text") or "").strip():
        raise FormProblem(["TEXT: write what the student reads."])
    source = [("VALUES", "\n".join(f"{n} | {_spec(values.get(n) or '2..9', known)}" for n in dict.fromkeys([*given, *values])))]
    if str(form.get("only_if") or "").strip():
        source.append(("ONLY IF", "\n".join(_expression(line, known) for line in str(form["only_if"]).split("\n") if line.strip())))
    source.append(("TEXT", rich(form["text"])))
    problems, right = [], []
    for number, box in enumerate(boxes, 1):
        where, otherwise = f"BOX ans{number}", rich(box.get("otherwise")) or OTHERWISE
        if box.get("kind") == "choice":
            options = [o for o in box.get("options") or [] if str(o.get("text") or "").strip()]
            rights = [o for o in options if o.get("right")]
            if len(options) < 2 or not rights:
                problems.append(f"{where}, OPTION: " + ("write at least two options." if len(options) < 2 else "tick the right one."))
                continue
            source += [(f"{where}, TYPE", "checkbox" if len(rights) > 1 else "radio"),
                       (f"{where}, SHUFFLE", "no" if box.get("in_order") else "yes")]
            for at, option in enumerate(options, 1):
                text = re.sub(r"^<p>(.*)</p>$", r"\1", rich(option["text"]), flags=re.S)
                source.append((f"{where}, OPTION {at}", f"{text} | {'right' if option.get('right') else 'wrong'} | {rich(option.get('says'))}"))
            right.append(", ".join(re.sub(r"^<p>(.*)</p>$", r"\1", rich(o["text"]), flags=re.S) for o in rights))
        else:
            answer = _expression(box.get("answer"), known)
            if not answer:
                problems.append(f"{where}, ANSWER: write the right answer.")
                continue
            slip = _slip(answer)
            if slip:
                problems.append(f"{where}, ANSWER: {slip}")
                continue
            # "x = 5": the box asks for the 5. An equation in more letters (y = 2x+1) is an answer of its own.
            named = re.fullmatch(r"([a-zA-Z])\s*=\s*([^=]+)", answer)
            if named and named.group(1) not in known and _unknown(named.group(2), known, "") in ("", named.group(1)):
                answer = named.group(2)
            check = str(box.get("check") or "value").strip()
            # The right answer written before its working, x^2-4 to be factorised: STACK writes it as asked.
            if check == "expanded":
                answer = f"expand({answer})"
            elif check == "factored" and not re.search(r"\*\s*\(|\)\s*[\^(*]|\w\(", answer):
                answer = f"factor({answer})"
            source += [(f"{where}, TYPE", "algebraic"), (f"{where}, ANSWER", answer)]
            source.append((f"{where}, CHECK", f"factored {_unknown(answer, known)}" if check == "factored" else check))
            if check.split(" ")[0] in ("factored", "expanded", "lowest", "single", "completed", "partial", "decimals", "figures"):
                source.append((f"{where}, NEARLY", "0.5 | " + (rich(box.get("nearly")) or NEARLY)))
            for at, mistake in enumerate((m for m in box.get("mistakes") or [] if str(m.get("answer") or "").strip()), 1):
                source.append((f"{where}, MISTAKE {at}", f"{_expression(mistake['answer'], known)} | 0 | {rich(mistake.get('says')) or otherwise}"))
            right.append(f"\\({{@ta{number}@}}\\)")
        if str(box.get("right") or "").strip():
            source.append((f"{where}, RIGHT", rich(box["right"])))
        source.append((f"{where}, OTHERWISE", otherwise))
    if problems or not boxes:
        raise FormProblem(problems or ["BOX ans1, ANSWER: write the right answer."])
    source.append(("SOLUTION", rich(form.get("solution")) or f"<p>{'; '.join(right)}</p>"))
    return source


def _spec(text: str, known: set) -> str:
    """`-5 to 5 not 0`, `2, 3, 5`, `{a}*{b}` as VALUES reads them."""
    text = _BRACED.sub(r"\1", text)
    if "," in text and re.fullmatch(r"[-\d\s.,/]+", text):
        return "one of " + text
    return text if re.search(r"\d\s*(?:\.\.|to)\s*-?\d", text) else _expression(text, known)


_PLACES = (
    (r"VALUES", "numbers", ""), (r"ONLY IF", "only_if", "Only when"), (r"COMPUTED", "numbers", ""), (r"TEXT", "text", ""),
    (r"SOLUTION", "solution", ""), (r"BOX (ans\d+), MISTAKE (\d+)", "mistake", ""), (r"BOX (ans\d+), OPTION(?: (\d+))?", "option", ""),
    (r"BOX (ans\d+), CHECK", "check", ""), (r"BOX (ans\d+)", "answer", ""),
)
_WORDS = (   # the engine's advice is for a model that writes its form: what a person can do here instead
    (r"isn't defined: define it in COMPUTED.*", "isn't a number that changes: write it as {name}, or put * between letters."),
    (r"no variant meets every condition; (`.*?`) fails most.*", r"no numbers meet \1: widen the ranges."),
    (r"(`.*?`) equals the right answer (on .*?)\. Write.*", r"\1 is the right answer too, \2: leave those numbers out, or write another mistake."),
    (r"(`.*?`) equals MISTAKE \d+ (on .*?)\. Write.*", r"\1 is the same as another mistake, \2."),
    (r"isn't a range \(.*", "isn't a range (-5..5 not 0) or a list (2, 3, 5)."),
    (r"(`.*?`) doesn't read as Maxima: .*", r"STACK can't read \1: write it as you'd type it, 2*x+1."),
    (r"can't be computed by STACK's Maxima", "can't be worked out"), (r"`\{@(.*?)@\}`", r"`{\1}`"),
    (r"a product needs `\*`", "put * between the things multiplied"),
)


def _in_words(problems: list) -> list:
    """The engine's problems as this form's: [{"where", "box", "number", "says"}]."""
    out = []
    for problem in problems:
        label, _, says = problem.partition(": ")
        place = {"where": "form", "box": 0, "number": 0}
        for pattern, where, _title in _PLACES:
            found = re.match(pattern, label)
            if found:
                groups = [g for g in found.groups() if g]
                place = {"where": where, "box": int(groups[0][3:]) if groups else 0, "number": int(groups[1]) if len(groups) > 1 else 0}
                break
        for pattern, words in _WORDS:
            says = re.sub(pattern, words, says or label, flags=re.S)
        out.append({**place, "says": says[:1].upper() + says[1:]})
    return out


def build(form: dict, client) -> dict:
    """The question of a person's form as the hand editor's sections, and the variants to deploy; or what to change."""
    try:
        source = _source(form)
        read = question_form.parse_form(source, person=True)
    except FormProblem as problem:
        return {"problems": _in_words(problem.problems)}
    rows = question_form.sample_rows(read) or [[]]
    data, error = client.render(check_xml(question_form.probe_code(read, rows), "fp_report", "FORMREPORT"))
    if error is not None and "Could not reach" in error:
        return {"problems": [{"where": "stack", "box": 0, "number": 0, "says": "STACK isn't answering, so the question can't be made yet."}]}
    probe = question_form.read_probe((data or {}).get("questionrender", ""))
    if probe is None:
        from agents.form_build import unread
        return {"problems": _in_words(unread(read, client) or ["BOX ans1: STACK can't read the answer: write it as you'd type it, 2*x+1."])}
    problems = question_form.probe_problems(read, probe, rows, VARIANTS)
    chosen = question_form.choose_rows(read, probe, rows, VARIANTS)
    if problems or not chosen:
        return {"problems": _in_words(problems or ["ONLY IF: no numbers are left."])}
    question_form.mend_shown(read, probe)   # signs it can put right by itself; what is left is only looks
    answers = [cells.split(" & ") for _n, whys, cells, _s in probe.rows if not whys]
    numeric = {box.name for at, box in enumerate(read.boxes)
               if all(not question_form.names_in(row[at]) - {"matrix"} for row in answers if at < len(row))}
    from agents.human_edit import sections_from_fields_text
    fields, count = question_form.fields(read, chosen, numeric), len(chosen)
    if not read.values and any(box.shuffle for box in read.boxes):
        # Only the order of the options changes: a few orders, told apart by it, as STACK asks of every random question.
        count = SHUFFLED
        fields += "\nQUESTIONNOTE:\n" + ", ".join(f"{{@maplist(first, {box.ta})@}}" for box in read.boxes if box.shuffle) + "\n"
    return {"sections": [{"label": s.label, "body": s.body} for s in sections_from_fields_text(fields)],
            "seeds": [str(n) for n in range(1, count + 1)] if count > 1 or read.values else [], "variants": count, "notes": _notes(form, read)}


def _notes(form: dict, read) -> list:
    """Worth a look, never in the way: the person may mean it."""
    drawn, used = {v.name for v in read.values}, set()
    for name, expression in reversed(question_form.definitions(read)):
        if name.startswith("ta") or name in used:
            used |= question_form.names_in(expression)
    if any(box.get("kind") == "choice" for box in form["boxes"]):
        # "Is {n} even?" with Yes right: wrong for half the students, and nothing in the form can tell.
        options = {**form, "text": "", "solution": ""}
        return [] if not drawn or names(options) else ["The same option is right whatever the numbers are: check that it is, for all of them."]
    if drawn and not drawn & used:
        return ["The right answer is the same for every student. If it should follow their numbers, use {" + sorted(drawn)[0] + "} in it."]
    return []


def checks() -> list:
    """The ways of checking the page offers, of agents/question_form.py's CHECKS."""
    return [name for name in CHECKS if name != "true when"]
