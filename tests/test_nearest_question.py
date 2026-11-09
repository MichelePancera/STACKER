"""
The nearest question (agents/nearest_question.py, 2026-11-05): code finds the library question closest to
the plan, by its goal and by the Maxima written so far, and above an absolute score gives it whole to the
Maxima author, in the steps' form, to adapt; under it, nothing, so a plan the library doesn't cover gets no
off-topic question to copy.
"""

from agents.examples_catalog import Example
from agents.examples_search import ExampleIndex
from agents.nearest_question import (
    NEAREST_HEADER, NEAREST_MIN_SCORE, NEAREST_TEXT_CHARS, NearestIndex, goal_words, nearest, nearest_block,
)


def _example(key: str, topic: str, title: str, text: str, variables: str, licence: str = "CC BY-SA 4.0") -> Example:
    fields = (f"QUESTIONTEXT:\n<p>{text}</p>\n<p>[[input:ans1]] [[validation:ans1]]</p>\n\n"
              f"QUESTIONVARIABLES:\n{variables}\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta\n\n"
              "PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: ta\n")
    return Example(key, title, "STACK library collection", fields=fields, topic=topic, licence=licence)


LIBRARY = {
    "chain": _example("chain", "HELM › 11.5 The chain rule", "Differentiate a composite function",
                      "Differentiate the composite function sin(k x^2) using the chain rule.",
                      "k: rand(5)+2;\nf: sin(k*x^2);\nta: diff(f,x);"),
    "product": _example("product", "Calculus refresher › The product rule", "Differentiate a product",
                        "Use the product rule to differentiate the product of two polynomials p(x) q(x).",
                        "p: x^2+1;\nq: x-3;\nta: diff(p*q,x);"),
    # Calls product(): "differentiate a product" ranked it first with ranked() (2026-11-05, bench case B16).
    "lagrange": _example("lagrange", "HELM › 31.1 Polynomial approximations", "Lagrange interpolation",
                         "Find the Lagrange interpolating polynomial through the given points.",
                         "xs: [0,1,2];\nL: product((x-xs[j]), j, 1, 3);\nta: expand(L);", licence="CC BY-NC 4.0"),
    "eigen": _example("eigen", "Topics › Linear algebra › Eigenvalues and eigenvectors", "Eigenvalues of a matrix",
                      "Find the eigenvalues of the matrix A.",
                      "A: matrix([2,1],[1,2]);\nev: eigenvalues(A);\ncp: charpoly(A,x);\nta: first(ev);"),
    "sets": _example("sets", "HELM › 35.1 Sets", "Union and intersection",
                     "Write the union and the intersection of the two sets A and B.",
                     "A: {1,2,3};\nB: {2,3,4};\nta: union(A,B);"),
    "stats": _example("stats", "HELM › 36.1 Describing data", "Mean and median",
                      "Calculate the mean and the median of the data.",
                      "d: [3,5,7,9];\nta: mean(d);"),
}


def _plan(goal: str) -> str:
    return f"GOAL: {goal}\nPARTS:\n(a) one answer box\n"


# --- what the goal is about ------------------------------------------------------------------------------

def test_the_goal_keeps_its_mathematics_and_drops_how_a_plan_talks_about_assessing():
    words = goal_words("Test whether a student can correctly differentiate a product, including recognising a constant.")
    assert words.split() == ["differentiate", "product", "constant"]
    assert goal_words("Test the student's ability to solve ax+b=c") == "solve ax"
    # "test" alone, a margin of "error", a "common" factor are mathematics and stay.
    assert goal_words("Run a hypothesis test, with a margin of error, for a common factor").split() == \
        ["run", "hypothesis", "test", "margin", "error", "common", "factor"]


def test_the_goal_s_words_are_stemmed_once_by_the_index_not_twice():
    """Review, 2026-11-05: stems stemmed again ("lenses" -> "lens" -> "len") matched less or nothing."""
    from agents.examples_search import _words
    for goal in ("Find the foci of ellipses", "The focal length of thin lenses", "Test two hypotheses"):
        assert _words(goal_words(goal)) == _words(goal)
    library = {"ellipse": _example("ellipse", "Geometry › Conics", "Ellipse_1", "Find the foci of the ellipses below.",
                                   "a: 5;\nb: 3;\nta: sqrt(a^2-b^2);"),
               "lens": _example("lens", "Physics › Optics", "Thin lens", "The focal length of the thin lenses.",
                                "u: 10;\nv: 20;\nta: 1/(1/u+1/v);")}
    index = NearestIndex(library)
    for goal in ("Find the foci of ellipses", "The focal length of thin lenses"):
        scores = index.absolute_scores(goal_words(goal))
        assert scores and scores == index.absolute_scores(goal), "nearest scores the goal as the index's own stemming would"


# --- the nearest question -------------------------------------------------------------------------------

def test_the_nearest_question_is_the_one_about_the_plan_s_concept():
    found = nearest(_plan("Test whether a student can differentiate a composite function using the chain rule."), LIBRARY)
    assert found is not None
    example, score = found
    assert example.id == "chain" and score >= NEAREST_MIN_SCORE


def test_maxima_names_among_the_goal_s_words_are_english_not_code():
    """
    2026-11-05, bench case B16: "differentiate a product" ranked Lagrange interpolation (it calls product())
    first; the shortlist now counts a Maxima name from the words only written as a call, and nearest never.
    """
    plan = _plan("Test whether the student can differentiate a product of two polynomials by the product rule.")
    assert ExampleIndex(LIBRARY).ranked("differentiate a product of two polynomials by the product rule")[0][0] == "product", \
        "the shortlist: product() as a plain word is English"
    example, _ = nearest(plan, LIBRARY)
    assert example.id == "product"


def test_a_plan_the_library_does_not_cover_gets_no_nearest_question():
    assert nearest(_plan("Compute the required sample size for a confidence interval's margin."), LIBRARY) is None


def test_the_score_is_absolute_so_the_best_of_a_bad_lot_stays_out():
    """ranked divides by the best words score: its best is 1.0 or more however weak; nearest's is not."""
    goal = "Find the determinant of a 3x3 matrix by cofactor expansion, then its inverse and its adjugate."
    best, relative = ExampleIndex(LIBRARY).ranked(goal)[0]
    assert best == "eigen" and relative >= 1.0
    scores = NearestIndex(LIBRARY).absolute_scores(goal_words(goal))
    assert 0 < scores["eigen"] < NEAREST_MIN_SCORE, "one word of six (matrix) matched"
    assert nearest(_plan(goal), LIBRARY) is None
    assert nearest(_plan(goal), LIBRARY, min_score=0)[0].id == "eigen", "the threshold is a parameter"


def test_the_maxima_written_so_far_counts_when_there_is_some():
    plan = _plan("Find the values of a 2x2 matrix's characteristic polynomial.")
    index = NearestIndex(LIBRARY)
    without = index.absolute_scores(goal_words("Find the values of a 2x2 matrix's characteristic polynomial."))
    example, score = nearest(plan, LIBRARY, code="M: matrix([1,2],[3,4]);\nl: eigenvalues(M);\np: charpoly(M,x);",
                             index=index)
    assert example.id == "eigen" and score > without.get("eigen", 0.0), "the shared eigenvalues and charpoly add"


def test_never_the_question_itself():
    """The catalog may later hold our banks: a question titled like ours is that question, not an example."""
    plan = _plan("Test whether a student can differentiate a composite function using the chain rule.")
    found = nearest(plan, LIBRARY, exclude_title="differentiate_a_composite_function", min_score=0)
    assert found is not None and found[0].id != "chain"
    assert nearest(plan, {"chain": LIBRARY["chain"]}, exclude_title="Differentiate a composite function") is None


def test_no_examples_no_nearest_question():
    assert nearest(_plan("Differentiate by the chain rule."), {}) is None


def test_between_equal_scores_the_first_id_so_a_plan_always_gets_the_same_example():
    twin = Example("a-twin", LIBRARY["chain"].title, "STACK library collection", fields=LIBRARY["chain"].fields,
                   topic=LIBRARY["chain"].topic)
    library = {**LIBRARY, "a-twin": twin}
    plan = _plan("Differentiate a composite function using the chain rule.")
    assert nearest(plan, library)[0].id == "a-twin"
    assert nearest(plan, dict(reversed(list(library.items()))))[0].id == "a-twin"


# --- what the Maxima author reads -----------------------------------------------------------------------

def test_the_block_is_the_header_then_the_fields_in_the_steps_form():
    block = nearest_block(LIBRARY["lagrange"])
    header, fields = block.split("\n\n", 1)
    assert header == NEAREST_HEADER.format(where="HELM › 31.1 Polynomial approximations; CC BY-NC 4.0")
    assert "QUESTIONTEXT:\n<p>Find the Lagrange interpolating polynomial" in fields
    assert "QUESTIONVARIABLES:\nxs | [0,1,2] |\nL | product((x-xs[j]), j, 1, 3) |\nta | expand(L) |" in fields, \
        "variables as the steps write them: name | Maxima | what it is"
    assert "PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: ta" in fields
    assert nearest_block(LIBRARY["lagrange"], view=lambda text: text).endswith(LIBRARY["lagrange"].fields), \
        "another view (our pipeline's raw fields) is a parameter"


def test_a_long_question_text_is_cut_and_the_cut_said():
    long_text = "word " * 600
    example = _example("long", "Topics › Algebra", "Long", long_text, "ta: 1;")
    block = nearest_block(example, view=lambda text: text)
    text = block.split("QUESTIONTEXT:\n", 1)[1].split("\n\nQUESTIONVARIABLES:", 1)[0]
    body, note = text.rsplit("\n", 1)
    assert len(body) <= NEAREST_TEXT_CHARS and note.startswith("[... the rest of the question text cut:")
    assert "QUESTIONVARIABLES:\nta: 1;" in block and "PRT prt1:" in block, "only the question text is cut"


def test_an_example_without_topic_or_licence_is_named_by_its_title():
    bare = Example("bare", "Solve a linear equation", "STACK library collection", fields="QUESTIONTEXT:\n<p>x</p>\n")
    assert nearest_block(bare).startswith(NEAREST_HEADER.format(where="Solve a linear equation") + "\n\n")
    untitled = Example("untitled", "", "", fields="QUESTIONTEXT:\n<p>x</p>\n")
    assert nearest_block(untitled).startswith("A SOLVED QUESTION CLOSE TO THIS ONE, from STACK's library: adapt")
