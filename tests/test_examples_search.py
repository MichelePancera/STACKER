"""
The shortlist of examples a step is shown (agents/examples_search.py, 2026-11-05): code ranks STACK's
whole library by the request's words, weighted by rarity, and by the Maxima the step computes, so the
docs finder chooses among a few examples instead of reading 2,500 rows.
"""

from agents.examples_catalog import Example
from agents.examples_search import SHORTLIST, ExampleIndex, fingerprint, shortlist


def _example(key: str, topic: str = "", title: str = "", variables: str = "", nodes: str = "", text: str = "") -> Example:
    fields = f"QUESTIONTEXT:\n{text}\n\nQUESTIONVARIABLES:\n{variables}\n\nPRT prt1:\n{nodes}\n"
    return Example(key, title or key, "STACK library collection", topic=topic, fields=fields)


# --- fingerprint ----------------------------------------------------------------------------------------

def test_a_fingerprint_is_the_maxima_an_example_computes_and_its_answer_tests():
    fields = ("QUESTIONTEXT:\n<p>{@determinant(M)@} is not code: only the variables and the PRTs are</p>\n\n"
              "QUESTIONVARIABLES:\n"
              "a: rand(5)+1; /* expand(x) in a comment is no call */\n"
              "M: matrix([a,1],[0,a]);\n"
              "s: \"charpoly(M) in a string is none either\";\n"
              "g(t) := first(makelist(t^k, k, 1, 3));\n"
              "ev: eigenvalues(M);\n"
              "w: g(2);\n\n"
              "INPUT ans1:\nTYPE: matrix\nTANS: invert(M)\n\n"
              "PRT prt1:\nFEEDBACKVARIABLES:\nsa: ratsimp(ans1);\n"
              "NODE 0:\nSANS: transpose(sa)\nTANS: M\n"
              "NODE 1:\nTEST: FacForm\nSANS: ans1\nTANS: factor(a)\n\n"
              "QTEST 1:\nINPUT ans1: inverse_not_read(M)\n")
    assert fingerprint(fields) == {"matrix", "eigenvalues", "ratsimp", "transpose", "factor",
                                   "test:AlgEquiv", "test:FacForm"}, \
        "plumbing (rand, first, makelist), the author's own g, comments, strings, the input's TANS and the tests out"


def test_raw_maxima_reads_whole():
    assert fingerprint("A: matrix([a,b],[c,d]); ev: eigenvalues(A); n: length(ev);") == {"matrix", "eigenvalues"}
    assert fingerprint("") == set()


# --- ranking --------------------------------------------------------------------------------------------

CATALOG = {e.id: e for e in (
    _example("eigen", "HELM › 22.1 Basic concepts of eigenvalues and eigenvectors", "Eigenvalues of a 2x2 matrix",
             "A: matrix([1,2],[3,4]);\nev: eigenvalues(A);", "NODE 0:\nTANS: ev\n"),
    _example("inverse", "Topics › Linear algebra › Matrix calculations", "Inverse matrix",
             "A: matrix([1,2],[3,4]);\nB: invert(A);", "NODE 0:\nTANS: B\n"),
    _example("square", "Algebra refresher › 15 Quadratic equations", "Completing the square",
             "p: expand((x-2)^2+3);", "NODE 0:\nTEST: EqualComAss\nTANS: p\n", text="Complete the square of {@p@}."),
    _example("sets", "Topics › Sets", "Union of sets", "A: {1,2};\nB: {2,3};\nu: union(A, B);",
             "NODE 0:\nTEST: Sets\nTANS: u\n", text="Find the union of two sets."),
    _example("integral", "Calculus refresher › Integration by substitution", "Integrate",
             "f: x*exp(x^2);\nF: integrate(f, x);", "NODE 0:\nTEST: Int\nTANS: F\n"),
)}


def test_the_request_s_words_find_the_example_about_them():
    index = ExampleIndex(CATALOG)
    assert list(index.shortlist("Find the eigenvectors of a matrix", k=1)) == ["eigen"], "a light stem: eigenvector(s)"
    assert list(index.shortlist("Complete the square of a quadratic", k=1)) == ["square"], "completing ~ complete"
    assert list(index.shortlist("Integration by parts", k=1)) == ["integral"]
    assert list(index.shortlist("Intersection and union of two sets", k=1)) == ["sets"]


def test_a_rare_word_counts_for_more_than_a_common_one():
    """Two examples about matrices, one about eigenvalues: "matrix" decides nothing, "eigenvalues" decides."""
    ranked = [key for key, _score in ExampleIndex(CATALOG).ranked("matrix eigenvalues")]
    assert ranked[:2] == ["eigen", "inverse"]


def test_the_step_s_code_finds_the_example_that_computes_alike():
    index = ExampleIndex(CATALOG)
    assert list(index.shortlist("", code="M: matrix([2,0],[0,3]); e: eigenvalues(M);", k=2)) == ["eigen", "inverse"], \
        "both build a matrix; eigenvalues, rarer, decides"
    assert list(index.shortlist("", code="F: integrate(sin(x), x);", k=1)) == ["integral"]


def test_a_maxima_call_written_in_the_request_counts_as_code_a_plain_word_does_not():
    """
    'invert' is no word of any example's topic or title here, only a function the inverse example calls:
    written as a call it counts as code; as a plain English word it doesn't (2026-11-05: "differentiate a
    product" ranked an example calling product() first).
    """
    index = ExampleIndex(CATALOG)
    assert list(index.shortlist("Use invert(A)", k=1)) == ["inverse"]
    assert index._code_scores("Use invert", "") == {}, "a plain word is no Maxima call"


def test_words_and_code_add_up():
    two = {e.id: e for e in (
        _example("a", "Topics › Matrix calculations", "Matrices", "M: matrix([1]);\nd: determinant(M);"),
        _example("b", "Topics › Matrix calculations", "Matrices", "M: matrix([1]);\nt: transpose(M);"),
        _example("c", "Topics › Sets", "Sets", "d: determinant(matrix([1]));"),
    )}
    index = ExampleIndex(two)
    assert [key for key, _ in index.ranked("matrix calculations")][:2] == ["a", "b"], "a word tie, broken by id"
    assert [key for key, _ in index.ranked("matrix calculations", code="t: transpose(N);")][:2] == ["b", "a"], \
        "the code breaks the words' tie"
    assert [key for key, _ in index.ranked("sets", code="t: transpose(N);")][0] == "c", \
        "the words still count: the only example about sets comes first"


def test_at_most_k_matching_examples_best_first_and_the_same_order_every_time():
    index = ExampleIndex(CATALOG)
    matching = index.shortlist("matrix", k=100)
    assert 1 < len(matching) < len(CATALOG), "only the examples that match: the fixture has some about matrices"
    assert len(index.shortlist("matrix", k=1)) == 1
    assert list(index.shortlist("eigenvalues", k=100))[0] == "eigen"
    assert index.shortlist("nothing matches this", k=3) == {} and index.shortlist("x", k=100) == {}, \
        "no match: nothing, never k unrelated examples (2026-11-05, De Morgan's laws, which no example covers)"
    reversed_catalog = dict(reversed(list(CATALOG.items())))
    assert list(ExampleIndex(reversed_catalog).shortlist("matrix", k=5)) == list(index.shortlist("matrix", k=5)), \
        "the order doesn't depend on the catalog's"
    assert SHORTLIST == 15 and list(shortlist(CATALOG, "matrix")) == list(matching), "the module-level call, default k"
    assert list(shortlist({}, "matrix", index=index, k=1)) == list(index.shortlist("matrix", k=1)), "a prebuilt index is used when given"
    assert shortlist({}, "matrix") == {}, "an empty catalog: nothing to show"


def test_a_stored_fingerprint_is_used_when_the_entry_has_one():
    """A built catalog stores each example's fingerprint; the index doesn't recompute it from the fields."""
    stored = {"only-fingerprint": Example("only-fingerprint", "x", "level", fingerprint=["eigenvalues", "matrix"]),
              "other": Example("other", "y", "level", fingerprint=["diff"])}
    assert list(ExampleIndex(stored).shortlist("", code="eigenvalues(A)", k=1)) == ["only-fingerprint"]
