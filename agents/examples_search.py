"""
The examples a step is shown, chosen by code (Michele, 2026-11-05): with STACK's whole library in the
catalog (about 2,500 questions) the docs finder can't read one row per example, so code picks a short
list first, by what the question is about and by the Maxima it computes, and the finder chooses among
those only.

Two scores, added:
- words: the request's words against each example's topic, title and question text, each word weighted
  by how rare it is across the catalog (BM25, the usual search-engine formula: "eigenvectors" counts for
  much more than "find");
- code: the Maxima functions the example calls (its `fingerprint`) against the ones the step's code
  calls, each weighted by rarity too (`eigenvalues` counts for more than `matrix`). A Maxima function
  named in the request's words ("find the eigenvalues") counts here as well.

Why both (a probe on 2026-11-05, Maxima functions alone): good neighbours where the computation is
distinctive (matrices, completing the square, the inverse of a matrix), poor ones where the Maxima is
generic (mcq_correct, gcd, ratsimp) or the concept lives in the words (a sample size, De Morgan's laws).
"""

import bisect
import math
import re
from typing import Optional

from agents.examples_catalog import _HEADING, _NODE
from agents.golden import ranking_key

# Examples the finder is shown for one request.
SHORTLIST = 15
# How much the code score counts against the words' (both run from 0 to 1 before this weight).
CODE_WEIGHT = 1.0

# Maxima calls that say nothing of the mathematics: drawing, list and string plumbing, control flow,
# rounding. Every `rand...` is plumbing too (see _is_plumbing).
PLUMBING = {
    "ev", "block", "if", "then", "else", "elseif", "do", "for", "thru", "while", "unless", "return", "error",
    "lambda", "is", "not", "and", "or", "first", "second", "third", "fourth", "fifth", "last", "rest",
    "length", "append", "copy", "cons", "endcons", "join", "delete", "reverse", "sort", "unique", "flatten",
    "makelist", "create_list", "map", "maplist", "apply", "sublist", "sublist_indices", "member", "part",
    "inpart", "args", "op", "subst", "psubst", "float", "simp", "string", "sconcat", "simplode", "ssubst",
    "strlen", "concat", "mod", "floor", "ceiling", "round", "truncate", "abs", "max", "min", "emptyp",
    "listp", "numberp", "integerp", "floatnump", "atom", "print", "disp", "ldisp", "texput", "tex1",
    "stack_include", "stack_include_contrib", "castext", "noun", "nounify", "verbify", "declare", "kill",
    "assume", "forget", "num_dps", "dispdp", "displaydp", "significantfigures", "decimalplaces",
}
# Words of a request that are no evidence of its topic.
STOPWORDS = {
    "a", "about", "after", "all", "also", "an", "and", "any", "are", "as", "at", "be", "been", "being", "both",
    "but", "by", "can", "could", "do", "does", "each", "either", "for", "from", "has", "have", "how", "if",
    "in", "into", "is", "it", "its", "may", "more", "most", "must", "no", "not", "of", "on", "one", "only",
    "or", "other", "our", "out", "should", "so", "some", "such", "than", "that", "the", "their", "them",
    "then", "there", "these", "they", "this", "those", "to", "two", "up", "use", "used", "using", "was",
    "we", "were", "what", "when", "where", "which", "while", "who", "why", "will", "with", "would", "you",
    "your", "find", "given", "give", "let", "show", "write", "enter", "type", "answer", "question",
    "calculate", "compute", "determine", "work", "following", "below", "above", "here", "student",
    # A name's particle: "De Morgan's laws" matched HELM's first-order DE questions on "de" (2026-11-05).
    "de", "von", "van", "der",
}
# Irregular plurals the light stemmer below can't bring to their singular.
_IRREGULAR = {"matrices": "matrix", "vertices": "vertex", "indices": "index", "axes": "axis", "radii": "radius"}
# A request word matches a longer or shorter word sharing its first 5+ letters ("integr" and "integrat"),
# at this fraction of an exact match.
_PREFIX_MIN, _PREFIX_WEIGHT = 5, 0.5
# BM25's two constants, at their usual values.
_K1, _B = 1.2, 0.75

_CALL = re.compile(r"\b([A-Za-z%][A-Za-z0-9_]*)\s*\(")
_DEFINED = re.compile(r"\b([A-Za-z%][A-Za-z0-9_]*)\s*\([^()]*\)\s*:=")
_STRING = re.compile(r'"(?:\\.|[^"\\])*"')
_COMMENT = re.compile(r"/\*.*?\*/", re.S)


def _is_plumbing(name: str) -> bool:
    return name in PLUMBING or name.startswith("rand")


def _blocks_after(fields_text: str, heading: str) -> list:
    """The text under every `heading` line (QUESTIONVARIABLES:, FEEDBACKVARIABLES:), up to the next heading."""
    lines, found = fields_text.split("\n"), []
    for i, line in enumerate(lines):
        if line.strip() == heading:
            j = i + 1
            while j < len(lines) and not _HEADING.match(lines[j]):
                j += 1
            found.append("\n".join(lines[i + 1:j]))
    return found


def fingerprint(fields_text_or_code: str) -> set:
    """
    What an example computes, as a set: the Maxima functions called in its QUESTIONVARIABLES, its
    FEEDBACKVARIABLES and its PRT nodes' SANS and TANS (comments and strings out, plumbing out, the
    functions it defines itself out), plus `test:<AnswerTest>` for each node (AlgEquiv when a node
    names none, as tags_of reads it). Raw Maxima, with no fields headings, is read whole.
    """
    text = fields_text_or_code or ""
    tests = set()
    if "QUESTIONVARIABLES:" in text or "\nNODE " in text or text.startswith("NODE "):
        code = _blocks_after(text, "QUESTIONVARIABLES:") + _blocks_after(text, "FEEDBACKVARIABLES:")
        for node in _NODE.findall(text):
            code += re.findall(r"^[ST]ANS:[ \t]*(.*)$", node, re.M)
            test = re.search(r"^TEST:\s*(\w+)", node, re.M)
            tests.add(f"test:{test.group(1) if test else 'AlgEquiv'}")
        code = "\n".join(code)
    else:
        code = text
    code = _STRING.sub('""', _COMMENT.sub(" ", code))
    own = set(_DEFINED.findall(code))
    return {name for name in _CALL.findall(code) if not _is_plumbing(name) and name not in own} | tests


def _stem(word: str) -> str:
    """A light stemmer: "eigenvalues"/"eigenvalue" -> "eigenvalu", "completing"/"complete" -> "complet"."""
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    for suffix in ("ation", "ing", "ed", "ion", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[:-len(suffix)]
    return word


def _words(text: str) -> list:
    """The stems of a text's words, lowercased, stopwords, numbers and single letters out."""
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [_stem(t) for t in tokens if len(t) > 1 and not t.isdigit() and t not in STOPWORDS]


# How a plan talks about assessing, not about mathematics: no evidence of what the question is about, and
# library question texts rarely say them, so they weigh as rare words. "Test whether a student can..."
# matched "convergence tests" and STACK's own "answer box sizes test" (2026-11-05). Only words that are
# never mathematics: "error" (a margin of error), "common" (a common factor), "level" (a confidence level)
# and "test" alone (a hypothesis test) stay.
PLAN_PHRASES = re.compile(r"\btest(?:s|ing)?\s+(?:whether|that|if|how|the\s+student'?s\s+ability\s+to)\b"
                          r"|\bthe\s+student'?s\s+ability\s+to\b", re.I)
PLAN_WORDS = {
    "whether", "student", "students", "pupil", "correctly", "understand", "understands", "understanding",
    "ability", "able", "recognise", "recognize", "recognising", "recognizing", "specific", "specifically",
    "emphasis", "attention", "explicit", "explicitly", "including", "involving", "apply", "applies",
    "applying", "year", "just", "rather", "actual", "actually", "target", "targeting", "targets", "mistake",
    "mistakes", "mechanics", "isolation", "preparation", "randomised", "randomized", "graded", "nice",
}
_PLAN_STEMS = {_stem(word) for word in PLAN_WORDS}


def goal_words(goal: str) -> str:
    """
    The goal's words about mathematics, the plan's way of talking about assessing taken out. The words
    as written, not their stems: the index stems them, and a stem stemmed again is a different one
    ("lenses" -> "lens" -> "len", "ellipses" -> "ellips" -> "ellip"), which matched less or nothing
    (review, 2026-11-05). A word _words drops (a stopword, a number, a single letter) is dropped here too.
    """
    words = re.findall(r"[a-z0-9]+", PLAN_PHRASES.sub(" ", goal or "").lower())
    return " ".join(word for word in words if _words(word) and _stem(word) not in _PLAN_STEMS)


def _question_words(fields_text: str) -> str:
    """An example's question text as plain words: HTML, CASText, LaTeX commands and injected CAS out."""
    text = fields_text.split("QUESTIONTEXT:", 1)[-1].split("\nQUESTIONVARIABLES:", 1)[0]
    text = re.sub(r"\{[@#].*?[@#]\}|\[\[.*?\]\]|<[^>]+>|\\[A-Za-z]+|&\w+;", " ", text, flags=re.S)
    return text


class ExampleIndex:
    """The catalog's examples, indexed once per build, ranked for each request."""

    def __init__(self, examples: dict):
        self.examples = dict(examples)
        self._ids = sorted(self.examples)
        n = len(self._ids)
        # Words: per example, how often each stem appears; the topic and title count twice, being what
        # the example is about, the question text once (or the description, for an entry without fields).
        self._postings, self._lengths = {}, []
        # Code: per example, its fingerprint; per function, the examples that call it.
        self._prints, code_postings = [], {}
        for position, key in enumerate(self._ids):
            example = self.examples[key]
            body = _question_words(example.fields) if example.fields else example.description
            counts = {}
            for stem in _words(f"{example.topic} {example.title}") * 2 + _words(body):
                counts[stem] = counts.get(stem, 0) + 1
            for stem, count in counts.items():
                self._postings.setdefault(stem, []).append((position, count))
            self._lengths.append(sum(counts.values()))
            prints = set(example.fingerprint) if example.fingerprint else fingerprint(example.fields)
            self._prints.append(prints)
            for name in prints:
                code_postings.setdefault(name, []).append(position)
        self._average_length = (sum(self._lengths) / n) if n else 0.0
        self._vocabulary = sorted(self._postings)
        self._word_idf = {stem: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for stem, p in self._postings.items()}
        self._code_postings = code_postings
        self._code_idf = {name: math.log(1 + n / len(p)) for name, p in code_postings.items()}

    # --- the two scores ------------------------------------------------------------------------------

    def _matching_stems(self, stem: str) -> dict:
        """The catalog's stems a request stem matches, with their weight: itself 1, a prefix relation less."""
        matched = {stem: 1.0} if stem in self._postings else {}
        if len(stem) >= _PREFIX_MIN:
            start = bisect.bisect_left(self._vocabulary, stem)
            while start < len(self._vocabulary) and self._vocabulary[start].startswith(stem):
                matched.setdefault(self._vocabulary[start], _PREFIX_WEIGHT)
                start += 1
            for size in range(_PREFIX_MIN, len(stem)):
                if stem[:size] in self._postings:
                    matched.setdefault(stem[:size], _PREFIX_WEIGHT)
        return matched

    def _word_scores(self, request: str) -> dict:
        """position -> BM25 score of the request's words; each request word counts once per example."""
        scores = {}
        for stem in dict.fromkeys(_words(request)):
            best = {}
            for term, weight in self._matching_stems(stem).items():
                idf = self._word_idf[term]
                for position, count in self._postings[term]:
                    norm = _K1 * (1 - _B + _B * self._lengths[position] / self._average_length)
                    value = weight * idf * count * (_K1 + 1) / (count + norm)
                    if value > best.get(position, 0.0):
                        best[position] = value
            for position, value in best.items():
                scores[position] = scores.get(position, 0.0) + value
        return scores

    def _code_scores(self, request: str, code: str) -> dict:
        """
        position -> how alike the Maxima is, 0 to 1. With code: the rarity-weighted Jaccard of the two
        fingerprints (shared weight over the weight of both together, so a much bigger question scores
        less). With only function calls in the request: how much of their weight the example calls.
        A Maxima name counts from the request only written as a call, `invert(A)`: as a plain word it is
        English, and "differentiate a product" ranked Lagrange interpolation first, which calls product()
        (2026-11-05, the nearest-question measure); the word itself still counts among the words.
        """
        named = {name for name in _CALL.findall(request or "")
                 if name in self._code_idf and name.lower() not in STOPWORDS and not _is_plumbing(name)}
        wanted = {name for name in (fingerprint(code) if code.strip() else set()) | named if name in self._code_idf}
        if not wanted:
            return {}
        weight = self._code_idf
        wanted_weight = sum(weight[name] for name in wanted)
        touched = {position for name in wanted for position in self._code_postings[name]}
        scores = {}
        for position in touched:
            prints = self._prints[position]
            shared = sum(weight[name] for name in wanted & prints)
            if code.strip():
                scores[position] = shared / (wanted_weight + sum(weight.get(name, 0.0) for name in prints - wanted))
            else:
                scores[position] = shared / wanted_weight
        return scores

    # --- the ranking ---------------------------------------------------------------------------------

    def ranked(self, request: str, code: str = "") -> list:
        """
        [(id, score)] for every example, best first; ties, and examples matching nothing, by id. A golden
        question (agents/golden.py) that matches goes ahead of one of similar score (ranking_key); the score
        given back is its real one.
        """
        words = self._word_scores(request)
        top = max(words.values(), default=0.0)
        scores = {position: value / top for position, value in words.items()} if top else {}
        for position, value in self._code_scores(request, code or "").items():
            scores[position] = scores.get(position, 0.0) + CODE_WEIGHT * value

        def order_key(position: int) -> tuple:
            golden = getattr(self.examples[self._ids[position]], "golden", False)
            return -round(ranking_key(scores.get(position, 0.0), golden), 9), self._ids[position]

        order = sorted(range(len(self._ids)), key=order_key)
        return [(self._ids[p], scores.get(p, 0.0)) for p in order]

    def shortlist(self, request: str, code: str = "", k: int = SHORTLIST) -> dict:
        """
        id -> Example, at most the `k` examples most like `request` (and `code`, Maxima, when given), best
        first, and only examples that match something: none when nothing matches. Filling the list with
        unrelated examples (the first version did, in id order) would hand a small model k questions on
        something else (2026-11-05: De Morgan's laws, which no library question covers).
        """
        return {key: self.examples[key] for key, score in self.ranked(request, code)[:max(k, 0)] if score > 0}


def shortlist(examples: dict, request: str, code: str = "", k: int = SHORTLIST,
              index: Optional[ExampleIndex] = None) -> dict:
    """One-off ranking: ExampleIndex(examples).shortlist(...), or `index`'s when given."""
    return (index or ExampleIndex(examples)).shortlist(request, code, k)
