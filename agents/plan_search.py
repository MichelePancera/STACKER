"""
Similar questions for a plan being written (Michele, 2026-11-05: select them "at the start of the plan,
to have proposals", and again "when the plan starts to become clear", not only from the request).

THE SEARCH. The author's examples index (agents/examples_search.py): the words, weighted by how rare
they are, against each plan's words (what it tests, what it asks, its search words, its topic and
title), plus the Maxima it computes against the plan's expressions. Once the plan has parts, their
shape counts too: the same number of parts, the same answer boxes, the same kind of right answer.

THE TWO MOMENTS. At the start, only the request's words are known (the drafter's KEYWORDS, in English,
since the library is); once what it tests and its parts are agreed, the form searches with everything
it holds.

WHAT A PROPOSAL IS FOR. Ideas: the person may start from one (adopt()), and the drafter is shown the
nearest plans' rows. From STACK's library only the plan in our words is used, never the question's
text (issue #52); each idea taken keeps its source and licence in the plan's SOURCE.
"""

import re
from typing import Callable, Optional

from agents.examples_catalog import Example
from agents.examples_search import ExampleIndex
from agents.golden import ranking_key
from agents.plan_form import EXAMPLE, PlanForm, accept_category, apply_rows, read_rows, to_rows
from agents.plan_library import PlanEntry

# Among the good matches (within GOOD_MATCH of the best one's score), golden questions first, then the better scored
# (Michele, 2026-11-30: "search should prioritize golden, then 5 then 4"); a question with no score yet counts as
# UNSCORED, so the open bank's library isn't buried under every scored one. A weaker match never jumps ahead.
# Measured 2026-11-30 on the 30 restated requests, 3,291 of 3,375 questions scored: at 0.8 the asked question is in
# the first 6 for 23 and the first 12 for 25, as with no reordering, and the mean score of the first 6 rises from
# 3.49 to 3.78; at 0.75 the first 12 lose one, at 0.6 the first 6 fall to 19.
GOOD_MATCH = 0.8
UNSCORED = 3

# How much the plan's shape and its Maxima add, once it has parts (the words run from 0 to 1).
SHAPE_WEIGHT = 0.5
PLAN_CODE_WEIGHT = 0.3


_KEYWORDS = re.compile(r"^KEYWORDS:[ 	]*(.*?)(?=^[A-Z][A-Z /&-]{2,40}?(?: \([^)]*\))?:|\Z)", re.M | re.S)


def plan_keywords(plan: str) -> str:
    """
    A plan's KEYWORDS section: the usual names of its topic and its course, the words a teacher searches with
    (Michele, 2026-11-29: the plan words are part of the plan, not a file of their own). "" when it has none.
    """
    found = _KEYWORDS.search(plan or "")
    return re.sub(r"\s+", " ", found.group(1)).strip() if found else ""


def search_text(entry: PlanEntry) -> str:
    """
    The words a plan is found by: what it tests, its course and search words (from its plan's KEYWORDS, or, for
    a plan not written that way yet, its rows), the question's first words, and the start of its plan, which
    for a described question is its description's GOAL and DESCRIPTION. Measured on the 30 requests
    (tools/search_bench.py): with the words read by the plan reader (what it asks, each part's ask) the asked
    question was in the first 6 for 20 of 30 (2026-11-28), 22 once the person's own banks were described; read
    from the plan with its course and search words alone, 23 (2026-11-29). The description alone found 15.
    """
    form = entry.form()
    words = [form.get(key) for key in ("GOAL", "COURSE", "KEYWORDS")]
    words.append(plan_keywords(entry.plan))
    words.append(entry.description)
    if entry.plan:
        words.append(entry.plan[:600])
    return " ".join(w for w in words if w)


def _code(form: PlanForm) -> str:
    """The plan's Maxima, for the Maxima half of the score: its draws, answers and mistakes."""
    lines = [p.draw for p in form.parameters]
    for part in form.parts:
        for box in part.boxes:
            lines.append(box.answer)
            lines += [m.expression for m in box.mistakes]
    return ";\n".join(line for line in lines if line)


def _shape(form: PlanForm) -> tuple:
    boxes = [b for p in form.parts for b in p.boxes]
    return (len(form.parts), sorted(b.kind.lower() for b in boxes), sorted(accept_category(b.accept)[0] for b in boxes))


def _overlap(a: list, b: list) -> float:
    if not a and not b:
        return 1.0
    common, rest = 0, list(b)
    for item in a:
        if item in rest:
            rest.remove(item)
            common += 1
    return common / max(len(a), len(b))


class PlanIndex:
    """The plan library, indexed once, searched for each plan."""

    def __init__(self, library: dict):
        self.library = dict(library)
        # The Example records here carry no `golden`: a golden plan's lead is given once, in propose(), on
        # its whole score (words, Maxima and shape), not on its words alone too.
        self.index = ExampleIndex({key: Example(id=key, title=entry.title, level=entry.kind, topic=entry.topic,
                                                description=search_text(entry), fingerprint=list(entry.fingerprint),
                                                tags=list(entry.tags))
                                   for key, entry in self.library.items()})
        self._shapes = {key: _shape(entry.form()) for key, entry in self.library.items()}

    def propose(self, words: str, form: Optional[PlanForm] = None, k: int = 3,
                exclude: Optional[Callable[[PlanEntry], bool]] = None) -> list:
        """
        [(PlanEntry, score)], at most `k`, best first, only plans that match something. `form`, when it has
        parts, adds the Maxima it holds and its shape. `exclude` drops entries (the question being built).
        """
        if not self.library:
            return []
        code = _code(form) if form is not None else ""
        ranked = self.index.ranked(words or "", "")
        # A plan's Maxima is a few expressions: one common function (`exp`) made the words' best neighbours
        # lose to questions about something else (the bench, 2026-11-05, B2: radioactive decay for an
        # integral). So it counts for less here than in the author's search, where it is a whole question's.
        code_scores = {self.index._ids[position]: value for position, value in self.index._code_scores("", code).items()}             if code.strip() else {}
        shape = _shape(form) if form is not None and form.parts else None
        scored = []
        for key, score in ranked:
            score += PLAN_CODE_WEIGHT * code_scores.get(key, 0.0)
            entry = self.library[key]
            if exclude is not None and exclude(entry):
                continue
            if shape is not None and score > 0:
                count, boxes, accepts = self._shapes[key]
                score += SHAPE_WEIGHT * ((count == shape[0]) + _overlap(boxes, shape[1]) + _overlap(accepts, shape[2])) / 3
            if score > 0:
                scored.append((score, key))
        # A golden plan (agents/golden.py) that matches goes ahead of one of similar score; the score given
        # back is its real one.
        def order_key(pair: tuple) -> tuple:
            score, key = pair
            return -round(ranking_key(score, getattr(self.library[key], "golden", False)), 9), key

        scored.sort(key=order_key)
        scored = better_first(scored, self.library)
        return [(self.library[key], round(score, 3)) for score, key in scored[:max(k, 0)]]


_QUALITY_LINE = re.compile(r"^QUALITY:[ \t]*([1-5])\b", re.M)


def quality_of(entry) -> int:
    """A question's rough quality, 1 to 5, 0 when unknown: its bank's score, else the QUALITY line the Planner wrote
    in its plan at approval (2026-11-30)."""
    found = getattr(entry, "quality", 0) or 0
    if not found:
        line = _QUALITY_LINE.search(getattr(entry, "plan", "") or "")
        found = int(line.group(1)) if line else 0
    return found


def better_first(scored: list, library: dict) -> list:
    """
    [(score, key)] best match first, with the good matches (within GOOD_MATCH of the best) reordered: golden first,
    then by quality (5 to 1, UNSCORED for none), then by match. The rest keep their order after them.
    """
    if not scored:
        return scored
    top = scored[0][0]
    good = [pair for pair in scored if pair[0] >= GOOD_MATCH * top]
    rest = [pair for pair in scored if pair[0] < GOOD_MATCH * top]

    def rank(pair: tuple) -> tuple:
        entry = library[pair[1]]
        return (not getattr(entry, "golden", False), -(quality_of(entry) or UNSCORED), -pair[0], pair[1])

    return sorted(good, key=rank) + rest


def where_text(entry: PlanEntry) -> str:
    """
    Where a plan comes from, as the person reads it: their bank, STACK's library (as seeded into the open
    bank), or another question of the open bank; and "golden" for a golden question (agents/golden.py).
    """
    if entry.kind == "bank":
        where = "your bank"
    elif getattr(entry, "community", ""):   # a community bank's (agents/community_banks.py)
        from agents.community_banks import shown_name
        where = f"the community bank {shown_name(entry.community)}, licence {entry.licence or 'not stated'}"
    elif entry.kind == "open":
        where = "the open bank" + (f", {entry.licence}" if entry.licence else "")
    else:
        where = f"STACK's library, {entry.licence}"
    # DRAFT wording for Michele: how a golden question is named to the person.
    return where + (", a golden question" if getattr(entry, "golden", False) else "")


def proposal_lines(proposals: list) -> str:
    """The proposals as the person reads them: number, title, where it is from, what it tests if we know."""
    lines = []
    for number, (entry, _score) in enumerate(proposals, 1):
        goal = entry.form().get("GOAL")
        where = where_text(entry)
        lines.append(f"{number}. {entry.title} — {entry.topic or entry.source} ({where})" + (f": {goal}" if goal else ""))
    return "\n".join(lines)


def example_block(proposals: list, k: int = 2) -> str:
    """The nearest plans' rows, for the drafter: ideas from other questions, never their text."""
    blocks = []
    for entry, _score in proposals[:k]:
        rows = to_rows(entry.form(), keywords=False)
        rows = "\n".join(line for line in rows.splitlines() if not line.startswith("SOURCE |"))
        blocks.append(f"({entry.title}; {entry.topic or entry.source})\n{rows}")
    return "SIMILAR PLANS (ideas from other questions):\n\n" + "\n\n".join(blocks) if blocks else ""


def adopt(form: PlanForm, entry: PlanEntry) -> tuple:
    """
    (the form, what changed) once the person starts from `entry`: every field of its plan the person hasn't
    decided, as an idea from it (EXAMPLE + its id); their parts kept as they confirmed them. Its source
    and licence go into SOURCE, by code.
    """
    who = EXAMPLE + entry.id
    theirs = entry.form()
    structure_agreed = any(form.origin.get(f"PART {p.number} ASK") == "person" for p in form.parts)
    rows = []
    for line in to_rows(theirs, keywords=False).splitlines():
        key = line.split("|", 1)[0].strip()
        if key in ("SOURCE", "MARKING", "SOLUTION", "LANGUAGES"):
            continue
        if key.startswith("PART ") and structure_agreed and int(key.split()[1]) > len(form.parts):
            continue
        rows.append(line)
    new, changed, _kept = apply_rows(form, read_rows("\n".join(rows)) if rows else [], who)
    where = entry.source + (f", {entry.licence}" if entry.licence else "")
    new.values["SOURCE"] = f"ideas from {entry.title} ({where})"
    new.origin["SOURCE"] = "code"
    return new, changed + ["SOURCE"]
