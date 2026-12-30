"""The short form of "Write it myself" (agents/short_form.py): what a teacher types becomes a STACK question by code, or is refused in words."""

import re

import pytest

from agents import short_form as s
from agents.question_assembler import assemble_xml
from agents.author_fields import parse_author_fields
from webapp.server.standin import StandinStackApi, create_standin_app


def _box(answer, **more):
    return {"kind": "expression", "answer": answer, **more}


def _made(form):
    made = s.build(form, StandinStackApi())
    assert "problems" not in made, made
    return made, {one["label"]: one["body"] for one in made["sections"]}


def _said(form, engine=None):
    return [(p["where"], p["box"], p["number"], p["says"]) for p in s.build(form, engine or StandinStackApi())["problems"]]


def test_a_text_and_an_answer_are_a_whole_question():
    made, sections = _made({"text": "Solve {a}x + {b} = {c}.", "boxes": [_box("({c}-{b})/{a}", otherwise="No.", mistakes=[
        {"answer": "({c}+{b})/{a}", "says": "You added {b}."}])]})
    assert r"Solve \({@a@}x + {@b@} = {@c@}\)." in sections["QUESTIONTEXT"] and "[[input:ans1]]" in sections["QUESTIONTEXT"]
    assert "ta1: (c-b)/a;" in sections["QUESTIONVARIABLES"] and "m1_1: (c+b)/a;" in sections["QUESTIONVARIABLES"]
    assert "You added" in sections["PRT prt_ans1"]
    assert made["variants"] == 10 and made["seeds"] == [str(n) for n in range(1, 11)]
    fields = "\n\n".join(f"{label}:\n{body}" for label, body in sections.items())
    assert "<questiontext" in assemble_xml(parse_author_fields(fields), "A line")


@pytest.mark.parametrize("text, found", [
    ("Add {a} and {b}", ["a", "b"]), (r"Find $\frac{x}{2}$", []), (r"Find $\frac{{{t}}}{2}$", ["t"]), (r"Find $\frac{{t}}{2} + {k}$", ["k", "t"]),
    (r"Find $\frac{{a}x+1}{ {b} }$", ["a", "b"]), (r"Find $\frac{e^{x}}{2}$", [])])
def test_the_numbers_that_change_are_the_names_in_braces(text, found):
    assert sorted(s.names({"text": text})) == found


@pytest.mark.parametrize("written, read", [
    ("({c}-{b})/{a}", "(c-b)/a"), ("ab", "a*b"), ("2 pi {r}^2", "2*%pi*r^2"), ("pi({r}+1)", "%pi*(r+1)"), ("|x-{a}|", "abs(x-a)"), ("x² + 3x³", "x^2+3*x^3"),
    ("a cos({a}x)", "a*cos(a*x)"), ("e^({a}x)", "%e^(a*x)"), ("x<1 or x>3", "x<1 or x>3")])
def test_an_answer_as_people_write_it(written, read):
    from agents.question_form import _maxima
    in_maxima = _maxima(s._expression(written, {"a", "b", "c", "r"})).replace(" ", "")
    assert re.sub(r"(?<![a-z])\((\w)\)", r"\1", in_maxima) == read.replace(" ", "")


@pytest.mark.parametrize("written, shown", [
    ("What is the capital of Italy?", "<p>What is the capital of Italy?</p>"),
    ("Differentiate f(x) = {a}x^2 with respect to x.", r"<p>Differentiate \(f(x) = {@a@}x^2\) with respect to \(x\).</p>"),
    ("Tom has {n} apples & eats 2", r"<p>Tom has \({@n@}\) apples &amp; eats 2</p>"),
    (r"Find $\sqrt{x}$ at {a}", r"<p>Find \(\sqrt{x}\) at \({@a@}\)</p>"),
    ("One\nTwo", "<p>One</p><p>Two</p>"),
    ("Work out {p}% of {a}.", r"<p>Work out \({@p@}\%\) of \({@a@}\).</p>"),
    # 2026-12-29, a blind tester: the letters stayed above the line, and spaces inside the braces lost the lot.
    (r"$\frac{{a}+{a}\sqrt{8}}{{a}}$", r"<p>\(\frac{{@a@}+{@a@}\sqrt{8}}{{@a@}}\)</p>"),
    (r"$\frac{ {a}+{a}\sqrt{8} }{ {a} }$", r"<p>\(\frac{ {@a@}+{@a@}\sqrt{8} }{ {@a@} }\)</p>"),
    (r"$\frac{a}{2} + \frac{e^{x}}{{b}}$", r"<p>\(\frac{a}{2} + \frac{e^{x}}{{@b@}}\)</p>"),
    (r"$3\cdot{a}, x^{n}$", r"<p>\(3\cdot{@a@}, x^{{@n@}}\)</p>"),
    (r"$\begin{cases}{a}x\\ \{{b}\}\end{cases}$", r"<p>\(\begin{cases}{@a@}x\\ \{{@b@}\}\end{cases}\)</p>")])
def test_the_maths_in_a_line_is_found(written, shown):
    assert s.rich(written) == shown


@pytest.mark.parametrize("form, where, says", [
    ({"text": "", "boxes": []}, ("text", 0, 0), "Write what the student reads."),
    ({"text": "Solve {a}x = 6", "boxes": [_box("")]}, ("answer", 1, 0), "Write the right answer."),
    ({"text": "Add {a} and {b}", "values": {"a": "lots"}, "boxes": [_box("{a}+{b}")]}, ("numbers", 0, 0), "isn't a range (-5..5 not 0) or a list"),
    ({"text": "Half of 5?", "boxes": [_box("2,5")]}, ("answer", 1, 0), "with a point here: 2.5"),
    ({"text": "Solve x^2 = 4", "boxes": [_box("x=2 or x=-2")]}, ("answer", 1, 0), "as a set"),
    ({"text": "Pick", "boxes": [{"kind": "choice", "options": [{"text": "A"}, {"text": "B"}]}]}, ("option", 1, 0), "Tick the right one."),
])
def test_what_is_missing_is_said_where_it_is_in_the_form_s_words(form, where, says):
    (*place, said), = _said(form)
    assert tuple(place) == where and says in said


def test_stack_away_is_said_and_nothing_is_made():
    assert _said({"text": "2+2?", "boxes": [_box("4")]}, StandinStackApi(down=True))[0][3].startswith("STACK isn't answering")


def test_the_engine_s_advice_becomes_a_person_s():
    """The engine speaks of COMPUTED and MISTAKE 2, which the page doesn't have."""
    problems = s._in_words(["BOX ans1, MISTAKE 2: `a-b` equals the right answer on 3 of 40 variants, e.g. a = 1. Write another",
                            "BOX ans2, ANSWER: `q` isn't defined: define it in COMPUTED or VALUES"])
    assert problems[0] == {"where": "mistake", "box": 1, "number": 2, "says":
                           "`a-b` is the right answer too, on 3 of 40 variants, e.g. a = 1: leave those numbers out, or write another mistake."}
    assert "COMPUTED" not in problems[1]["says"] and "{name}" in problems[1]["says"]


def test_a_shuffled_choice_with_no_numbers_deploys_its_orders():
    """STACK refused a random question with no variants and no note (2026-12-29)."""
    made, sections = _made({"text": "The capital of Italy?", "boxes": [{"kind": "choice", "options": [
        {"text": "Rome", "right": True}, {"text": "Milan", "says": "It's bigger, but no."}]}]})
    assert made["seeds"] == ["1", "2", "3", "4"] and "maplist(first" in sections["QUESTIONNOTE"]


def test_an_answer_that_ignores_the_numbers_is_worth_a_look():
    assert "same for every student" in _made({"text": "Add {a} and {b}", "boxes": [_box("7")]})[0]["notes"][0]
    assert _made({"text": "Add {a} and {b}", "boxes": [_box("{a}+{b}")]})[0]["notes"] == []
    choice = {"kind": "choice", "options": [{"text": "Yes", "right": True}, {"text": "No"}]}
    assert "The same option is right" in _made({"text": "Is {n} even?", "boxes": [choice]})[0]["notes"][0]


def test_x_equals_is_the_number_and_an_equation_stays_one():
    """`x = 5` as the right answer passed, and then wanted the student to type the whole equation (2026-12-29)."""
    assert "ta1: 5;" in _made({"text": "Solve x+1 = 6", "boxes": [_box("x = 5")]})[1]["QUESTIONVARIABLES"]
    assert re.search(r"ta1: y ?= ?2\*x", _made({"text": "Write the line", "boxes": [_box("y = 2x+1")]})[1]["QUESTIONVARIABLES"])


def test_a_form_asked_for_is_in_the_answer_s_own_letter():
    _, sections = _made({"text": "Factorise t^2 - {a}^2", "boxes": [_box("(t-{a})(t+{a})", check="factored")]})
    prt = sections["PRT prt_ans1"]
    assert "FacForm" in prt and "TESTOPTIONS: t" in prt


def test_the_page_gets_sections_and_their_variants_go_in_the_file(tmp_path):
    """The route, then the edit it fills: the variants chosen travel as DEPLOYED, which isn't a section of the fields."""
    from fastapi.testclient import TestClient
    with TestClient(create_standin_app(str(tmp_path)), client=("127.0.0.1", 50000)) as client:
        made = client.post("/api/forms/short", json={"text": "Double {a}", "boxes": [_box("2{a}")]})
        assert made.status_code == 200, made.text
        made = made.json()
        assert made["names"] == ["a"] and len(made["seeds"]) == made["variants"] > 1
        sitting = client.post("/api/sittings").json()["id"]
        blank = client.post(f"/api/sittings/{sitting}/blank", json={"bank_name": "Stand-in bank", "category": "geometry", "name": "Double it"}).json()
        saved = client.post(f"/api/sittings/{sitting}/edits/save", json={"seq": blank["seq"], "sections": [
            *made["sections"], {"label": "DEPLOYED", "body": " ".join(made["seeds"])}]})
        assert saved.status_code == 200 and saved.json()["saved"], saved.text
        xml = client.get(f"/api/sittings/{sitting}/records/{saved.json()['seq']}/xml").text
        assert xml.count("<deployedseed>") == len(made["seeds"]) and "DEPLOYED" not in xml
