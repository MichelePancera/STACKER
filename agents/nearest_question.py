"""
The nearest question (Michele, 2026-11-05): adapting the library question closest to the plan is easier
for a small model than designing one from scratch. Code finds it, by what the plan is about (its GOAL
line) and, once there is some, by the Maxima written so far; above a score threshold the Maxima author is
given it whole, in the form the steps write, as a starting point to adapt.

Michele's two worries, and the answers here:
- finding the right one, by concept and by similar Maxima, not by looks: the words are weighted by how
  rare they are across the library (agents/examples_search.py's BM25), the Maxima by the functions it
  calls (its fingerprint);
- what to do when even the nearest is too different: give nothing. The score is absolute (how much of the
  goal's own weight the example matches), not relative to the best of the day, so "the best of a bad lot"
  stays out.

Why not ExampleIndex.ranked as it is (measured 2026-11-05, 20 bench plans): its words score is divided by
the best one's, so the best always scores 1.0 however weak it is, and with no code it counts Maxima names
found among the request's words, which in a plan's prose are ordinary English: "differentiate a product"
ranked HELM's Lagrange interpolation (it calls product()) above the product rule, "a definite integral of a
quadratic" ranked the volume of a cone first. Here the Maxima counts only when there is Maxima.
"""

import math
import re
from typing import Callable, Optional

from agents.docs_reader import plan_goal
from agents.examples_catalog import _HEADING, Example, fields_as_steps
from agents.examples_search import CODE_WEIGHT, PLAN_WORDS, ExampleIndex, _stem, _words, goal_words  # noqa: F401

# The least score a nearest question needs to be shown (see NearestIndex.absolute_scores for the scale).
# Measured 2026-11-05 on the GOALs of the varied set and the first ten simple cases (20 plans, against the
# 2,346 library questions Small steps can build), words only: every match judged relevant scored 0.269 or
# more (the product rule 0.94, the chain rule 0.91, the angle between vectors 0.59, a definite integral of a
# quadratic 0.30, a parametric linear system 0.28, AB and BA 0.269); every one under 0.252 was off topic (two
# Italian goals, a missing value's mean, a sample size, De Morgan's laws: the library has no such question,
# or its words are not the plan's). The threshold sits in that gap. Two wrong matches still pass, so the
# header says to adapt, not to copy: the roots of a quadratic found a complex square root (0.56), |x-a|=b a
# quartic's repeated roots (0.36). 15 of the 20 plans get one, 13 of them relevant or partly so.
# Measured again the same day once the goal's words were stemmed once, not twice (review): the scores moved
# by a few hundredths and the gap with them, from 0.26-0.28 to 0.252-0.269, so 0.27 became 0.26.
# With code, the code part adds to the words', so the threshold only gets easier to reach.
NEAREST_MIN_SCORE = 0.26
# The example's question text is cut to this, so the author's context stays small: the variables and the
# PRTs are what it adapts. 1,200 is above nine questions in ten of the library (median 345 characters).
NEAREST_TEXT_CHARS = 1200
# DRAFT for Michele: the line the Maxima author reads above the example.
NEAREST_HEADER = ("A SOLVED QUESTION CLOSE TO THIS ONE, from STACK's library ({where}): adapt what fits the plan, "
                  "change what doesn't, never copy a part the plan doesn't ask for")

def _same_title(a: str, b: str) -> bool:
    """Titles alike but for case and punctuation: "finding_roots_of_a_polynomial" is "Finding roots of a polynomial"."""
    def plain(title: str) -> str:
        return " ".join(re.findall(r"[a-z0-9]+", (title or "").lower()))
    return bool(plain(a)) and plain(a) == plain(b)


class NearestIndex(ExampleIndex):
    """ExampleIndex, scored on an absolute scale (ranked and shortlist unchanged)."""

    def absolute_scores(self, request: str, code: str = "") -> dict:
        """
        id -> score, for the examples that match something. The words part: the request's BM25 score
        divided by the most an average-length example could score matching every request word once (a
        word the library never uses counts at the weight of the rarest), so about 1 means the goal's words
        all there, 0.3 a third of their weight; an example repeating them can pass 1. The code part, only
        when there is `code`: the rarity-weighted overlap of the Maxima functions (0 to 1, times
        CODE_WEIGHT), as ranked adds it; Maxima names among the request's words don't count here.
        """
        stems = list(dict.fromkeys(_words(request)))
        rarest = math.log(1 + (len(self._ids) + 0.5) / 0.5)
        ceiling = sum(max((weight * self._word_idf[term] for term, weight in self._matching_stems(stem).items()),
                          default=rarest) for stem in stems)
        scores = {position: value / ceiling for position, value in self._word_scores(request).items()} if ceiling else {}
        if (code or "").strip():
            for position, value in self._code_scores("", code).items():
                scores[position] = scores.get(position, 0.0) + CODE_WEIGHT * value
        return {self._ids[position]: value for position, value in scores.items() if value > 0}


def nearest(plan: str, examples: dict, code: str = "", min_score: float = NEAREST_MIN_SCORE,
            exclude_title: str = "", index: Optional[NearestIndex] = None) -> Optional[tuple]:
    """
    (Example, score) of the library question closest to the plan's goal (and to `code`, the Maxima so far,
    when given), or None when even the closest scores under `min_score`. Never an example titled like the
    question itself (`exclude_title`): the catalog may later hold our own banks, and a question is no
    example for itself. `index` reuses one built before (NearestIndex(examples)).
    """
    if not examples and index is None:
        return None
    index = index or NearestIndex(examples)
    scores = index.absolute_scores(goal_words(plan_goal(plan)), code)
    candidates = [(score, key) for key, score in scores.items()
                  if score >= min_score and not (exclude_title and _same_title(index.examples[key].title, exclude_title))]
    if not candidates:
        return None
    # The highest score; between equals, the first id, so the same plan always gets the same example.
    score, key = min(candidates, key=lambda pair: (-round(pair[0], 9), pair[1]))
    return index.examples[key], score


def _cut_question_text(fields: str, limit: int = NEAREST_TEXT_CHARS) -> str:
    """The fields with QUESTIONTEXT cut to `limit` characters, the cut said; the rest untouched."""
    lines = fields.split("\n")
    for i, line in enumerate(lines):
        if line.strip() != "QUESTIONTEXT:":
            continue
        end = i + 1
        while end < len(lines) and not _HEADING.match(lines[end]):
            end += 1
        text = "\n".join(lines[i + 1:end])
        body, gap = text.rstrip(), text[len(text.rstrip()):]    # the blank lines before the next heading stay
        if len(body) > limit:
            body = body[:limit].rstrip() + f"\n[... the rest of the question text cut: {len(body) - limit} characters]"
            return "\n".join(lines[:i + 1] + [body + gap] + lines[end:])
        return fields
    return fields


def nearest_block(example: Example, view: Callable[[str], str] = fields_as_steps) -> str:
    """
    What the Maxima author reads: NEAREST_HEADER, then the example's fields in `view`'s form (the steps'
    rows by default), its question text cut to NEAREST_TEXT_CHARS.
    """
    where = "; ".join(part for part in (example.topic or example.title, example.licence) if part)
    header = NEAREST_HEADER.format(where=where) if where else NEAREST_HEADER.replace(" ({where})", "")
    return f"{header}\n\n{view(_cut_question_text(example.fields))}"
