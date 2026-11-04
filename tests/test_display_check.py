"""agents/display_check.py: what the student reads, on every variant the build checks (2026-10-22)."""

from agents.display_check import display_problems, text_problems


def test_a_sign_written_twice_is_found_across_the_maths_delimiters():
    # `x - {@a@}` with a = -3 renders as `x - \(-3\)`.
    assert text_problems(r"<p>Solve \(x\) - \(-3\) = 0</p>") == ["a sign written twice: `Solve x - -3 = 0`"]
    assert text_problems(r"<p>\(2 + {-1}\)</p>") == ["a sign written twice: `2 + -1`"]


def test_a_bare_negative_factor_is_found():
    assert text_problems(r"\(3\cdot -2\)") == ["a bare negative factor: `3· -2`"]
    assert text_problems("3 × -2") == ["a bare negative factor: `3 · -2`"]


def test_what_reads_well_is_left_alone():
    for fine in (
        r"\(x - \left(-3\right)\)",                         # a parenthesised negative
        r"\(x^{-2} - 3\)", r"\(e^{-x}\)",                   # negative exponents
        r"\(\begin{pmatrix} -1 & -2 \\ -3 & -4 \end{pmatrix}\)",  # matrix rows
        r"\[\begin{array}{c} a \\[2pt] b \end{array}\]",    # an array's line break is no delimiter
        "<!-- a comment -- here --><p>Fine.</p>",
        # A raw `<` in the maths is no tag (bank sweep 2026-10-22: 10 false alarms).
        r"<p>\(f(x)=\begin{cases} 1 & x\ge 0 \\ -1 & x<0 \end{cases}\)</p><p>\(0\)</p>",
    ):
        assert text_problems(fine) == [], fine


def test_a_delimiter_left_open_or_closed_twice_is_found():
    assert text_problems(r"<p>\(x+1\)\)</p>") == [r"a maths delimiter `\)` left open or closed twice"]
    assert text_problems(r"<p>\(x+1</p>") == [r"a maths delimiter `\(` left open or closed twice"]


class _FakeClient:
    """Renders seed N with `-N` in place of the variable, so only some variants go wrong."""

    def __init__(self):
        self.rendered = []

    def render(self, xml):
        seed = xml.split("<deployedseed>")[1].split("</deployedseed>")[0]
        self.rendered.append(seed)
        value = "-2" if seed == "2" else "2"
        return {"questionrender": rf"<p>\(x\) - \({value}\)</p>", "questionsamplesolutiontext": ""}, None


def test_every_variant_is_rendered_and_the_first_bad_one_is_named():
    client = _FakeClient()
    xml = "<question type=\"stack\">" + "".join(f"<deployedseed>{s}</deployedseed>" for s in (1, 2, 3)) + "</question>"
    already = {"questionrender": r"<p>\(x\) - \(2\)</p>", "questionsamplesolutiontext": ""}

    problems = display_problems(xml, client, ["1", "2", "3"], already, "1")

    assert sorted(client.rendered) == ["2", "3"]  # seed 1's render is reused
    assert problems[0] == "Variant 2, question text: a sign written twice: `x - -2`."
    assert problems[-1].startswith("Compute such an expression in Maxima")


def test_nothing_to_say_when_every_variant_reads_well():
    client = _FakeClient()
    xml = "<question type=\"stack\"><deployedseed>1</deployedseed></question>"
    assert display_problems(xml, client, ["1"]) == []
