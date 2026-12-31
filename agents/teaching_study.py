"""
The set studied as teaching (2026-12-29). Michele: "l'obiettivo di Analyze non e' solo trovare i difetti delle singole
domande, ma anche da un punto di vista pedagogico studiare i quiz, ... uno sguardo anche molto piu' high level".

The other readers of an analysis (agents/bank_analysis.py) look at one question, one group's order, or what to add.
This one reads the whole set, after the group reviewers, and says what it is as teaching: what a student learns in
each group and what that doesn't show, what each question asks of them (recall ... apply), which usual mistakes get an
answer, and at most six pieces of advice, the most useful first.

- `study_brief` writes the instructions (definitions/agents/teaching_reader/) and the set: every group with its goal
  and its reviewer's words, every question with what it asks and WHAT A WRONG ANSWER IS TOLD, read from its marking.
- `study_apply` reads the reply and keeps run/teaching.json. The code counts the kinds of demand itself.
- `study_lines` is the report's first section; advice about named questions is also a finding
  (`study_findings`), so the person decides on it like the rest.
- `study_in_app`: the same with the app making the call.
"""

import os
import re
from typing import Optional

from agents import bank_analysis, group_review
from agents.whole_files import read_json, write_json

STUDY_AGENT = "teaching_reader"
DEMANDS = ("recall", "procedure", "connect", "reason", "apply")
# How the report names them, in a teacher's words.
DEMAND_WORDS = {"recall": "remember a fact", "procedure": "carry out a known method",
                "connect": "choose a method or link representations", "reason": "explain or justify",
                "apply": "model a situation"}
ADVICE_KINDS = ("understanding", "progression", "feedback", "balance", "alignment", "assessment")
ADVICE_MAX = 6

# Past the first, each question is told shortly; past the second, only a part of each group is read (and said so).
SHORT_FROM, MOST_QUESTIONS = 150, 600


# --- what the reader reads ----------------------------------------------------------------------------------------

def _cut(text: str, most: int) -> str:
    text = re.sub(r"\s+", " ", re.sub(r"\[\[(validation|feedback):[^\]]*\]\]", " ", text or "")).strip()
    return text if len(text) <= most else text[:most - 3].rstrip() + "..."


# The answer tests that speak to the student by themselves unless the node is quiet (STACK's Answer_Tests pages).
SPEAKING_TESTS = {"FacForm": "says when it isn't factored", "CompSquare": "says when it isn't a completed square",
                  "PartFrac": "says what isn't in partial fractions", "SingleFrac": "says when it isn't one fraction",
                  "LowestTerms": "says when a fraction isn't in lowest terms", "Diff": "says when they integrated instead",
                  "Int": "says when the constant is missing or they differentiated", "Units": "says when the units are wrong",
                  "UnitsStrict": "says when the units are wrong", "UnitsRelative": "says when the units are wrong",
                  "UnitsAbsolute": "says when the units are wrong", "UnitsStrictRelative": "says when the units are wrong",
                  "UnitsStrictAbsolute": "says when the units are wrong", "NumSigFigs": "says when the figures are wrong",
                  "Sets": "says which elements are wrong",
                  "SysEquiv": "says what is wrong in the system", "Equiv": "marks each line of the working",
                  "EquivFirst": "marks each line of the working"}


def _told(model) -> list:
    """What the marking says to an answer that doesn't get full marks: the feedback written on such a branch."""
    said = []
    for prt in model.prts:
        for node in prt.nodes:
            own = SPEAKING_TESTS.get(node.answer_test)
            if own and (node.quiet or "0").strip() in ("", "0") and f"(STACK itself {own})" not in said:
                said.append(f"(STACK itself {own})")
            for branch, default in ((node.true_branch, "1"), (node.false_branch, "0")):
                words = bank_analysis._plain(branch.feedback)
                try:
                    full = float(branch.score or default) >= 1
                except ValueError:   # a score worked out by the question's code
                    full = False
                if words and not full and words not in said:
                    said.append(words)
    return said


def _question_lines(number: int, name: str, xml: str, short: bool) -> list:
    model = group_review._parse(xml)
    if model is None:
        return [f"{number}. {name}: couldn't be read"]
    facts = group_review._facts(model)
    told = _told(model)
    shown = [_cut(words, 100 if short else 200) for words in told[:1 if short else 4]]
    return [f"{number}. {name}",
            f"   asks: {_cut(bank_analysis._plain(model.question_text), 160 if short else 450)}",
            f"   boxes: {', '.join(facts['boxes']) or 'none'}; {'random variants' if facts['randomised'] else 'always the same'}; "
            f"{'a worked solution' if facts['solution'] else 'no worked solution'}",
            "   a wrong answer is told: " + (" / ".join(shown) + (f" (and {len(told) - len(shown)} more)"
                                             if len(told) > len(shown) else "") if told else "only that it is wrong")]


def _groups_of(folder: str, info: dict) -> list:
    """The groups that hold questions of their own, in order, each question once; then the ones in no group."""
    groups, seen = [], set()
    for group in group_review._groups(folder) or bank_analysis.run_groups(folder):
        paths = [p for p in group.get("paths") or [] if p not in seen]
        seen.update(paths)
        if paths:
            groups.append({**group, "paths": paths})
    # A group of one question isn't reviewed as a group, but it is part of the set.
    for group in bank_analysis.run_groups(folder):
        paths = [p for p in group.get("paths") or [] if p not in seen]
        seen.update(paths)
        if paths:
            groups.append({**group, "paths": paths})
    left = [q["path"] for q in info["questions"] if q["path"] not in seen]
    if left:
        groups.append({"id": "rest" if groups else "all", "title": "In no group" if groups else info["name"],
                       "kind": "set", "goal": "", "paths": left})
    return groups


def _some(paths: list, share: float) -> list:
    """An even pick of a group's questions, first and last kept, when the set is too big to read whole."""
    want = max(2, int(len(paths) * share))
    if want >= len(paths):
        return paths
    return [paths[round(i * (len(paths) - 1) / (want - 1))] for i in range(want)]


def _out(folder: str) -> str:
    return os.path.join(folder, "teaching")


def study_brief(run: str, outline: str = "", home: Optional[str] = None) -> str:
    """Write the instructions and the whole set for ONE reader; `study_apply` reads its reply."""
    folder, info = bank_analysis._load(run, home)
    out = _out(folder)
    os.makedirs(out, exist_ok=True)
    reply = os.path.join(out, "reply.md")
    if os.path.isfile(reply):   # numbered for another grouping: it would land on the wrong questions
        os.remove(reply)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(bank_analysis.agent_words(STUDY_AGENT))
    by_path, names = {q["path"]: q for q in info["questions"]}, bank_analysis.short_names(info)
    reviewed = bank_analysis._group_review(folder)
    total = len(info["questions"])
    share = min(1.0, MOST_QUESTIONS / max(1, total))
    lines, keys, ids = [f"THE SET: {info['name']}, {total} questions."], [], []
    if share < 1:
        lines.append(f"Too many to show: an even pick of each group's, about {MOST_QUESTIONS} in all.")
    given = bank_analysis.outline_text(outline)
    if given:
        lines += ["", "THE COURSE'S OUTLINE (from the teacher):", given]
    for group in _groups_of(folder, info):
        ids.append(group["id"])
        lines += ["", f"=== {group['id']}", f"TITLE: {group.get('title') or '(none)'}",
                  f"KIND: {group.get('kind') or 'sequence'} ({len(group['paths'])} questions)",
                  f"GOAL: {group.get('goal') or '(none given)'}"]
        found = reviewed.get(group["id"]) or {}
        if found:
            lines.append("ITS REVIEWER SAID: " + "; ".join(
                [found["ok"]] * bool(found.get("ok")) + [f"{i['kind']}: {i['what']}" for i in found.get("issues", [])]))
        for path in _some(group["paths"], share):
            keys.append(path)
            lines += _question_lines(len(keys), names.get(path, path), group_review._read_xml(by_path.get(path)),
                                     total > SHORT_FROM)
    scope = os.path.join(out, "set.md")
    with open(scope, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    write_json(os.path.join(out, "keys.json"), {"paths": keys, "groups": ids})
    return (f"One subagent: read {os.path.join(out, 'instructions.md')} and {scope}; write the answer to {reply}. "
            "Then `study_apply`.")


# --- the reply ----------------------------------------------------------------------------------------------------

_LINE = re.compile(r"^(PICTURE|DEMAND|LEARNS|MISTAKE|STRONG|ADVICE)[ \t]*\|(.*)$", re.M)


def _cells(rest: str, how_many: int, shape: str) -> list:
    cells = [c.strip() for c in rest.split("|", how_many - 1)]
    if len(cells) < how_many:
        raise ValueError(f"a line is `{shape}`, not `{rest.strip()[:80]}`")
    return cells


def _numbers(cell: str, most: int) -> list:
    if cell.strip().lower() in ("", "all", "-", "none", "empty"):   # the whole set
        return []
    found = group_review._positions(cell)
    outside = [n for n in found if not 1 <= n <= most]
    if outside:
        raise ValueError(f"question {', '.join(map(str, outside))} isn't in the set (1 to {most})")
    return found


def _by_title(folder: str, info: dict) -> dict:
    """{a group's title: its id}, for the titles only one group has."""
    titles = [(str(g.get("title", "")).casefold(), g["id"]) for g in _groups_of(folder, info)]
    return {t: i for t, i in titles if t and sum(t == other for other, _ in titles) == 1}


def _read_line(study: dict, tag: str, rest: str, count: int, groups: list, titles: dict) -> None:
    if tag == "PICTURE":
        study["picture"] = rest.strip()
    elif tag == "DEMAND":
        kind, numbers = _cells(rest, 2, "DEMAND | <kind> | <numbers>")
        if kind.lower() not in DEMANDS:
            raise ValueError(f"`{kind}` isn't a kind of demand: one of {', '.join(DEMANDS)}")
        for number in _numbers(numbers, count):
            if study["demand"].get(number, kind.lower()) != kind.lower():
                raise ValueError(f"question {number} is under two kinds of demand")
            study["demand"][number] = kind.lower()
    elif tag == "LEARNS":
        group, can, unseen = _cells(rest, 3, "LEARNS | <group> | <can do> | <doesn't show>")
        # Its name for its number: the whole study was thrown away for that (T05 and T24, 2026-12-30).
        if group not in groups:
            word = group.split()[0].strip("`:,") if group.split() else ""
            group = titles.get(group.strip("`\"").casefold()) or (word if word in groups else group)
        if group not in groups:
            return   # a part of a group, or one it made up: a group left without its line is asked for below
        study["learns"][group] = {"can": can, "unseen": unseen}
    elif tag == "MISTAKE":
        what, where, answered, told = _cells(rest, 4, "MISTAKE | <mistake> | <numbers> | <answered or not answered> | <told>")
        study["mistakes"].append({"what": what, "numbers": _numbers(where, count),
                                  "answered": not answered.lower().startswith("not"), "told": told})
    elif tag == "STRONG":
        study["strong"].append(rest.strip())
    else:
        kind, where, what, change = _cells(rest, 4, "ADVICE | <kind> | <numbers> | <what is so> | <what to do>")
        if kind.lower() not in ADVICE_KINDS:
            raise ValueError(f"`{kind}` isn't a kind of advice: one of {', '.join(ADVICE_KINDS)}")
        study["advice"].append({"kind": kind.lower(), "numbers": _numbers(where, count), "what": what, "change": change})


def read_study(text: str, count: int, groups: list, titles: dict | None = None, last_go: bool = False) -> dict:
    """The reply as data, or ValueError saying what to ask the reader again. `last_go`: a line that doesn't read is left out."""
    study = {"picture": "", "demand": {}, "learns": {}, "mistakes": [], "strong": [], "advice": []}
    for tag, rest in _LINE.findall(text or ""):
        try:
            _read_line(study, tag, rest, count, groups, titles or {})
        except ValueError:
            if not last_go:
                raise   # else the line is left out, and the rest of the study stands
    if not study["picture"]:
        raise ValueError("no PICTURE line")
    missing = [n for n in range(1, count + 1) if n not in study["demand"]]
    if missing:
        raise ValueError("no DEMAND line has question " + ", ".join(map(str, missing[:20])))
    without = [g for g in groups if g not in study["learns"]]
    if without:
        raise ValueError("no LEARNS line for " + ", ".join(without))
    study["advice"] = study["advice"][:ADVICE_MAX]
    return study


def study_apply(run: str, home: Optional[str] = None, last_go: bool = False) -> str:
    """Read the reply and keep run/teaching.json, question numbers turned back into paths."""
    folder, info = bank_analysis._load(run, home)
    out = _out(folder)
    reply = os.path.join(out, "reply.md")
    if not os.path.isfile(reply):
        raise bank_analysis.AnalyzeError("No reply from the teaching reader yet: `study`, then its subagent.")
    keys = read_json(os.path.join(out, "keys.json"))
    paths = keys["paths"]
    with open(reply, encoding="utf-8") as f:
        text = f.read()
    # The reader's `#7` becomes the question's name: a number of its own list means nothing to the person.
    names = bank_analysis.short_names(info)
    shown = [names.get(p, p) for p in paths]
    leaves = [name.rsplit("/", 1)[-1] for name in shown]

    def name(match):
        n = int(match.group(1))
        return f"`{leaves[n - 1] if leaves.count(leaves[n - 1]) == 1 else shown[n - 1]}`" if 1 <= n <= len(paths) else match.group(0)
    try:
        study = read_study(re.sub(r"#(\d+)\b", name, text), len(paths), keys["groups"], _by_title(folder, info), last_go)
    except ValueError as why:
        raise bank_analysis.AnalyzeError(f"The study didn't read: {why}. Ask the reader again, with this.") from why
    for item in study["mistakes"] + study["advice"]:
        item["paths"] = [paths[n - 1] for n in item.pop("numbers")]
    study["demand"] = {paths[n - 1]: kind for n, kind in sorted(study["demand"].items())}
    write_json(os.path.join(folder, "teaching.json"), study)
    answered = sum(1 for m in study["mistakes"] if m["answered"])
    return (f"The study is read: {len(study['advice'])} pieces of advice, {len(study['mistakes'])} usual mistakes "
            f"({answered} answered), {len(study['learns'])} groups.")


def load_study(folder: str) -> dict:
    path = os.path.join(folder, "teaching.json")
    return read_json(path) if os.path.isfile(path) else {}


# --- the report ---------------------------------------------------------------------------------------------------

def demand_counts(study: dict, paths: Optional[list] = None, every: bool = False) -> list:
    """[(kind, how many)] in the order of DEMANDS, only those that occur unless `every`; `paths` narrows to a group."""
    kinds = [kind for path, kind in (study.get("demand") or {}).items() if paths is None or path in paths]
    return [(kind, kinds.count(kind)) for kind in DEMANDS if every or kind in kinds]


def advice_kind(advice: dict) -> str:
    """A piece of advice as a finding's kind: what it is known by in findings.json and decisions.jsonl."""
    return f"course: {_cut(advice['change'], 90)}"


def study_findings(folder: str) -> list:
    """The advice about named questions, one finding each: {"kind", "paths", "detail"}."""
    return [{"kind": advice_kind(a), "paths": a["paths"],
             "detail": f"{bank_analysis._ended(a['what'])} Change: {a['change']}"} for a in load_study(folder).get("advice", []) if a["paths"]]


def study_lines(folder: str, shown: dict, ids: dict) -> list:
    """The report's first section. `ids`: a finding's kind -> its id (F7), for the advice the person can decide on."""
    study = load_study(folder)
    if not study:
        return []
    told = bank_analysis._ended

    def named(paths: list) -> str:
        names = ", ".join(f"`{shown.get(p, p)}`" for p in paths[:4])
        return names + (f" and {len(paths) - 4} more" if len(paths) > 4 else "")
    total = len(study["demand"])
    lines = ["", "### As teaching", "_One AI reader's judgement of the whole set, for you to weigh; not counted as faults._",
             told(study["picture"]), "", "#### What the questions ask of a student"]
    lines += [f"- {DEMAND_WORDS[kind][0].upper() + DEMAND_WORDS[kind][1:]}: {n} of {total}" for kind, n in demand_counts(study)]
    never = [DEMAND_WORDS[kind] for kind in DEMANDS if kind not in study["demand"].values()]
    if never:
        lines.append(f"- Never asked: {'; '.join(never)}")
    if study["advice"]:
        lines += ["", "#### What would improve it most"]
        for number, a in enumerate(study["advice"], 1):
            name = ids.get(advice_kind(a), "") if a["paths"] else ""
            lines.append(f"{number}. **{a['kind'].capitalize()}**: {told(a['what'])}" + (f" ({name})" if name else ""))
            lines.append(f"   - To do: {told(a['change'])}")
            if a["paths"]:
                lines.append(f"   - In: {named(a['paths'])}")
    if study["mistakes"]:
        lines += ["", "#### Usual mistakes, and what the student is told"]
        lines += [f"- {m['what'].rstrip('.')}: " + ("answered. " if m["answered"] else "**not answered**. ") + told(m["told"])
                  + (f" ({named(m['paths'])})" if m["paths"] else "") for m in study["mistakes"]]
    if study["strong"]:
        lines += ["", "#### What it does well"] + [f"- {told(s)}" for s in study["strong"]]
    return lines


def group_lines(study: dict, group: dict) -> list:
    """What a group is as teaching, for the report's By group section."""
    learns = (study.get("learns") or {}).get(group["id"])
    if not learns:
        return []
    asks = ", ".join(f"{DEMAND_WORDS[kind]} {n}" for kind, n in demand_counts(study, group.get("paths") or []))
    return [f"- A student who does it can: {bank_analysis._ended(learns['can'])}", f"- It doesn't show: {bank_analysis._ended(learns['unseen'])}"] \
        + ([f"- It asks them to: {asks}"] if asks else [])


# --- the same with the app making the call ------------------------------------------------------------------------

def study_in_app(run: str, outline: str = "", ask=None, home: Optional[str] = None) -> str:
    """One call, and one more with what to fix when the answer didn't read."""
    ask = ask or bank_analysis.ask_agent
    study_brief(run, outline, home=home)
    folder, _ = bank_analysis._load(run, home)
    out = _out(folder)
    with open(os.path.join(out, "instructions.md"), encoding="utf-8") as f:
        instructions = f.read()
    with open(os.path.join(out, "set.md"), encoding="utf-8") as f:
        message = f.read()

    def answer(asked: str) -> str:
        text = ask(STUDY_AGENT, instructions, asked) or ""
        with open(os.path.join(out, "reply.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return text
    last = answer(message)
    try:
        return study_apply(run, home=home)
    except bank_analysis.AnalyzeError as why:
        answer(f"{message}\n\nYOUR LAST ANSWER:\n{last}\n\nIT DIDN'T READ: {why}\nWrite the whole answer again.")
    try:
        return study_apply(run, home=home, last_go=True)
    except bank_analysis.AnalyzeError as why:   # its own words are for the AI: a teacher read them (T52, 2026-12-31)
        raise bank_analysis.AnalyzeError("The AI's answer couldn't be read, twice over. Everything else here is done: run this part again.") from why
