"""
Similar questions for ours' Planner (Michele, 2026-11-05: select them "at the start of the plan, to have
proposals", and again "when the plan starts to become clear"; docs/small_steps_for_ours.md, step 1).

The same plan library and the same search as the small Planner's (agents/plan_library.py,
agents/plan_search.py), at the same two moments:

- AT THE START, the Planner asks, with `similar_questions`: it writes the search words, in English
  because the library is, whatever language the person writes in. A code search on the person's own
  words would miss an Italian request.
- ONCE THE PLAN IS CLEAR, code searches again: when the Planner saves its first draft, with the draft
  and the words it searched with, and what turned up new comes back with "Saved".

What was found stays in the Planner's system prompt's tail for the turns after (agents/planning_session.py),
so "start from the second one" still finds it. Ideas only: a STACK library question is shown as its plan
in our words, never its text (issue #52), with its source and licence.

The library is built data (tools/build_plan_library.py, gitignored): where it isn't built, the tool says
there is nothing to show, and the Planner carries on as before.
"""

import re
from typing import Callable, Optional

SIMILAR_QUESTIONS = "similar_questions"

SIMILAR_QUESTIONS_TOOL = {
    "name": SIMILAR_QUESTIONS,
    "description": "Find questions similar to this one, in the person's banks and STACK's library, as ideas for the plan.",
    "input_schema": {
        "type": "object",
        "properties": {
            "words": {"type": "string", "description": (
                "Search words in English: the topic, what the student does, the kind of answer "
                "(\"derivative chain rule polynomial\", \"eigenvalues 2x2 matrix\").")},
        },
        "required": ["words"],
    },
}

NONE_FOUND = "No similar question found."
OFF = "Similar questions are off in this pipeline: plan without them."
NOT_BUILT = "There are no similar questions here (the plan library isn't built): plan without them."

_index_cache = {}

# What the plan says the question tests and how it is cut: its GOAL and STRUCTURE. The whole plan searched
# worse: every plan our Planner writes has the same headers and much the same words about feedback and
# tests, and the bank's agreed plans matched on those (a derivative found "Gradient line through two
# points", 2026-11-05).
_ABOUT = re.compile(r"^\W*(?:GOAL|STRUCTURE)\b[^:\n]*:(.*?)(?=^\W*[A-Z][A-Z /]{3,}\b[^:\n]*:|\Z)", re.M | re.S)


def plan_words(plan: str) -> str:
    """A plan's words for the search: its GOAL and STRUCTURE, else its start."""
    about = " ".join(_ABOUT.findall(plan or "")) or (plan or "")[:600]
    return re.sub(r"\s+", " ", about).strip()


def default_index():
    """The plan library's index, built once per process; None where the library isn't built."""
    if "index" not in _index_cache:
        from agents.plan_library import load_library
        from agents.plan_search import PlanIndex
        library = load_library()
        _index_cache["index"] = PlanIndex(library) if library else None
    return _index_cache["index"]


def chosen_count() -> int:
    """How many the pipeline in use shows (its plan block's `similar_questions`); 0 when it plans otherwise."""
    from agents import pipelines
    try:
        pipeline = pipelines.chosen()
    except pipelines.PipelineProblem:
        pipeline = pipelines.get(pipelines.DEFAULT)
    return int(pipeline.plan_settings.get("similar_questions", 0)) if pipeline.plan_block == "planner" else 0


class SimilarQuestions:
    """One planning conversation's similar questions: what was searched, what was found, what to show."""

    def __init__(self, k: int = 3, index=None, exclude: Optional[Callable] = None,
                 load: Optional[Callable] = default_index):
        self.k = k
        self._index = index
        self.load = load                # the library is read on the first search, not when a plan starts
        self.exclude = exclude          # the bench leaves out the question being planned
        self.words = ""
        self.proposals = []
        self.searched_with_plan = False
        self.searches = []              # the words of each search, the draft's as "(the first draft)"

    @property
    def index(self):
        if self._index is None and self.load is not None:
            self._index, self.load = self.load(), None
        return self._index

    def search(self, words: str) -> str:
        """`similar_questions`: what the Planner reads."""
        if self.k <= 0:
            return OFF
        if self.index is None:
            return NOT_BUILT
        self.words = str(words or "").strip()
        self.searches.append(self.words)
        self.proposals = self.index.propose(self.words, k=self.k, exclude=self.exclude)
        return self.listing() or NONE_FOUND

    def with_plan(self, plan: str) -> str:
        """
        The second search, once, on the first saved draft: the listing when something new turned up, else "".
        """
        if self.searched_with_plan or self.k <= 0 or self.index is None:
            return ""
        self.searched_with_plan = True
        self.searches.append("(the first draft)")
        before = [entry.id for entry, _ in self.proposals]
        found = self.index.propose(f"{self.words} {plan_words(plan)}".strip(), k=self.k, exclude=self.exclude)
        if not found or [entry.id for entry, _ in found] == before:
            return ""
        self.proposals = found
        return self.listing()

    def listing(self) -> str:
        """The questions found, each with where it is from and its plan as rows (ideas, never its text)."""
        from agents.plan_form import to_rows
        blocks = []
        for number, (entry, _score) in enumerate(self.proposals, 1):
            where = "your bank" if entry.kind == "bank" else f"STACK's library, {entry.licence}"
            rows = to_rows(entry.form(), keywords=False)
            rows = "\n".join(line for line in rows.splitlines() if not line.startswith("SOURCE |"))
            blocks.append(f"{number}. {entry.title} — {entry.topic or entry.source} ({where})\n{rows}")
        if not blocks:
            return ""
        return ("SIMILAR QUESTIONS (found by code; ideas for this plan, never to copy):\n\n" + "\n\n".join(blocks))

    def block(self) -> str:
        """For the system prompt's tail: what the last search found, "" before any."""
        return self.listing()
