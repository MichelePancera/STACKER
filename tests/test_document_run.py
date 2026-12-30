"""agents/document_run.py: a teacher's document read into a list of questions, and the ticked ones written in one draft."""

import io
import time
import zipfile
from types import SimpleNamespace

import pytest

from agents import document_run as d, materials
from agents.written_list import DONE, FAILED

BANK = SimpleNamespace(name="Bank", path=None, layout="native")
ONE = """=== QUESTION
NAME: Solve a quadratic
PLACE: 1, page {page}
LANGUAGE: English
FIT: yes
STUDENT: the two solutions, as a set
TEXT:
Solve \\(x^2-5x+6=0\\) on page {page}.
ANSWER: \\(\\{{2,3\\}}\\)
"""
PROOF = """=== QUESTION
NAME: A proof
PLACE: 2, page 1
FIT: no | only a full proof
STUDENT: nothing
TEXT:
Prove that \\(\\sqrt{2}\\) is irrational.
"""


@pytest.fixture
def sheet(tmp_path, monkeypatch):
    """A text sheet of 7 "pages" among the person's own materials, and the reader stood in for."""
    monkeypatch.setenv(d.HOME_ENV, str(tmp_path / "documents"))
    monkeypatch.setenv("MATERIALS_DIR", str(tmp_path / "mine"))
    (tmp_path / "mine").mkdir()
    (tmp_path / "mine" / "Sheet_3 quadratics.txt").write_text("\n".join(f"page {n} " + "x" * 3980 for n in range(1, 8)), encoding="utf-8")
    monkeypatch.setattr(materials, "_shared_materials", lambda *_: [])
    asked = []

    def ask(message, files):
        asked.append(message)
        page = int(message.split("Its pages ")[1].split()[0])
        return ONE.format(page=page) + (PROOF if page == 1 else "")
    monkeypatch.setattr(d, "ask", ask)
    return SimpleNamespace(name="private/Sheet_3 quadratics.txt", asked=asked)


def _ended(run, going=d.alive):
    for _ in range(300):
        if not going(run):
            return d.view(run)
        time.sleep(0.02)
    raise AssertionError("it never ended")


def test_every_page_is_read_and_the_list_keeps_the_documents_order(sheet):
    shown = _ended(d.begin(BANK, sheet.name))
    assert [(p["first"], p["last"], p["state"]) for p in shown["parts"]] == [(1, 3, DONE), (4, 6, DONE), (7, 7, DONE)]
    assert [(q["page"], q["picked"]) for q in shown["questions"]] == [(1, True), (1, False), (4, True), (7, True)]
    assert shown["to_make"] == 3 and shown["category"] == "Sheet 3 quadratics" and shown["pages_read"] == 7
    first = next(m for m in sheet.asked if "pages 1 to 4" in m)
    assert "Yours: 1 to 3. Page 4 is the extra page." in first and "every exercise" in first


def test_an_exercise_read_by_two_calls_is_listed_once(sheet, monkeypatch):
    monkeypatch.setattr(d, "ask", lambda *_: ONE.format(page=4))
    assert len(_ended(d.begin(BANK, sheet.name))["questions"]) == 1


def test_a_wish_reads_the_document_as_a_whole(sheet):
    run = d.begin(BANK, sheet.name, pages="1-2")
    _ended(run)
    d.more(run, BANK, "five true or false on the theory")
    shown = _ended(run)
    assert "five true or false" in sheet.asked[-1] and "Already listed" in sheet.asked[-1] and len(sheet.asked) == 2
    assert shown["parts"][-1]["last"] == 7


def test_pages_are_checked_in_words(sheet, monkeypatch):
    for pages, said in (("9", "has 7 pages"), ("two", "isn't a page")):
        with pytest.raises(d.DocumentError, match=said):
            d.begin(BANK, sheet.name, pages=pages)
    monkeypatch.setattr(materials, "pages_of", lambda *_: ["text"] * 300)
    with pytest.raises(d.DocumentError, match="Say which ones"):
        d.begin(BANK, sheet.name)


def test_pages_that_fail_say_why_and_are_read_again_on_go(sheet, monkeypatch):
    right, broken = d.ask, [True]
    monkeypatch.setattr(d, "ask", lambda m, f: (_ for _ in ()).throw(RuntimeError("no answer")) if broken and "Its pages 4" in m else right(m, f))
    run = d.begin(BANK, sheet.name)
    shown = _ended(run)
    assert [p["state"] for p in shown["parts"]] == [DONE, FAILED, DONE] and shown["parts"][1]["said"] == "no answer"
    broken.clear()
    d.go(run, BANK)
    assert [p["state"] for p in _ended(run)["parts"]] == [DONE] * 3 and len(sheet.asked) == 3, "what was read isn't read again"


def test_the_list_shows_while_it_is_written_and_a_correction_stays(sheet, monkeypatch):
    from agents.live_thinking import update_live_answer
    seen = []

    def ask(message, files):
        update_live_answer(ONE.format(page=1) + "=== QUESTION\nNAME: half")
        run = d.listing("Bank")[0]["run"]
        seen.extend(q["name"] for q in d.view(run)["questions"])
        d.keep_question(run, "0-0-0", name="Mine", picked=False)
        return ONE.format(page=1)
    monkeypatch.setattr(d, "ask", ask)
    shown = _ended(d.begin(BANK, sheet.name, pages="1"))
    assert seen == ["Solve a quadratic"]
    assert (shown["questions"][0]["name"], shown["questions"][0]["picked"]) == ("Mine", False)


def test_the_ticked_ones_are_written_in_one_draft_and_not_twice(sheet, monkeypatch):
    run = d.begin(BANK, sheet.name)
    _ended(run)
    asked, saved = [], []
    monkeypatch.setattr("agents.guide_work._written", lambda request, bank, title: asked.append(request) or SimpleNamespace(
        succeeded="page 7" not in request or len(asked) > 3, final_xml="<quiz/>", stopped_reason="", last_feedback="a test fails"))
    monkeypatch.setattr("agents.one_draft.OneDraft.save", lambda self, title, category, xml, message: saved.append(category) or (f"{category}/q.xml", "draft-1"))
    d.settle(run, vary=False)
    d.make(run, BANK)
    assert d.listing("Bank")[0]["to_write"] == 3, "In progress can say so before there is a draft"
    shown = _ended(run, d._writing.alive)
    assert [i["state"] for i in shown["making"]["items"]] == [DONE, DONE, FAILED] and "a test fails" in shown["making"]["items"][2]["said"]
    assert shown["making"]["branch"] == "draft-1" and saved == ["Sheet 3 quadratics"] * 2 and shown["to_make"] == 1
    assert "reads in English, whatever" in asked[0] and "no random values" in asked[0] and "Solve \\(x^2-5x+6=0\\)" in asked[0] and "The document's own answer" in asked[0]
    d.make(run, BANK)
    assert _ended(run, d._writing.alive)["to_make"] == 0 and len(asked) == 4
    with pytest.raises(d.DocumentError, match="Nothing is ticked"):
        d.make(run, BANK)


class _Stack:
    """The engine for one box: 2 is right."""
    def ask(self, route, body):
        if route == "render":
            return {"questionrender": "<p>1+1?</p>[[input:ans1]]", "questioninputs": {"ans1": {"render": "", "configuration": {}}}}, None
        right = body["answers"]["ans1"] == "2"
        return {"isgradable": True, "prts": {"prt1": ""}, "scores": {"prt1": 1 if right else 0, "total": 1}}, None


def test_the_documents_own_answer_is_typed_in_and_marked_and_only_a_sure_difference_is_said(monkeypatch):
    """A sheet with a wrong answer printed on it came out as right questions and not a word about it (T15, twice, 2026-12-30)."""
    from agents import printed_answer
    from tests.test_session_draft import QUESTION_XML
    asked = []

    def solver(*replies):
        left = list(replies)
        return lambda message: (asked.append(message), left.pop(0))[1]
    assert printed_answer.compared(QUESTION_XML, "two", _Stack(), solver("ans1: 2")) == {"agrees": True}
    assert "Their answer:\ntwo" in asked[0] and "Don't solve it" in asked[0]
    said = printed_answer.compared(QUESTION_XML, "3", _Stack(), solver("ans1: 3", "ans1: `3`"))
    assert said["agrees"] is False and "The document's own answer, 3, gets no marks here" in said["words"]
    assert printed_answer.compared(QUESTION_XML, "2", _Stack(), solver("ans1: 3", "ans1: 2")) == {"agrees": True}, "a slip in the typing"
    assert printed_answer.compared(QUESTION_XML, "see page 9", _Stack(), solver("I can't tell")) == {}
    assert printed_answer.compared(QUESTION_XML, "", _Stack(), solver()) == {}


def test_all_ticked_leaves_out_what_cannot_be_marked(sheet):
    run = d.begin(BANK, sheet.name)
    _ended(run)
    d.keep_question(run, "*", picked=False)
    d.keep_question(run, "*", picked=True)
    assert [q["picked"] for q in d.view(run)["questions"]] == [True, False, True, True]


def test_a_part_of_a_pdf_is_a_pdf_with_those_pages():
    from pypdf import PdfReader, PdfWriter
    whole, out = PdfWriter(), io.BytesIO()
    for width in (100, 200, 300, 400):
        whole.add_blank_page(width, 100)
    whole.write(out)
    assert [int(p.mediabox.width) for p in PdfReader(io.BytesIO(d.pdf_slice(out.getvalue(), 2, 3))).pages] == [200, 300]


def test_a_word_documents_equations_are_read():
    m, w = "http://schemas.openxmlformats.org/officeDocument/2006/math", "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

    def r(text):
        return f"<m:r><m:t>{text}</m:t></m:r>"
    equation = (f"<m:oMath><m:f><m:num><m:sSup><m:e>{r('x')}</m:e><m:sup>{r('2')}</m:sup></m:sSup></m:num><m:den>{r('3')}</m:den></m:f>{r('≤')}"
                f"<m:rad><m:radPr><m:degHide m:val='1'/></m:radPr><m:deg/><m:e>{r('y')}</m:e></m:rad></m:oMath>")
    body = f"<w:document xmlns:w='{w}' xmlns:m='{m}'><w:body><w:p><w:r><w:t>Solve </w:t></w:r>{equation}<w:r><w:t>.</w:t></w:r></w:p></w:body></w:document>"
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("word/document.xml", body)
    assert materials.docx_text(data.getvalue()) == r"Solve \(\frac{x^{2}}{3}\le \sqrt{y}\)."


def test_the_pages_of_a_pdf_reach_claude_as_a_document():
    from agents.backend import PDF, ImageInput, _anthropic_user_content
    content = _anthropic_user_content("read", [ImageInput(b"%PDF", PDF)])
    assert content[0]["type"] == "document" and content[0]["source"]["media_type"] == PDF and content[1]["text"] == "read"


def test_the_guide_opens_the_documents_page(sheet, monkeypatch):
    """2026-12-29: a sheet attached in the chat, "make a quiz of it": its page, and the Guide writes nothing itself."""
    from agents import guide_work
    shown = []
    monkeypatch.setattr("agents.show_page_tool.execute_show_page", lambda target, agent: shown.append(target))
    reply = guide_work.execute("questions_from", {"material": sheet.name, "wish": "", "pages": "1-3"}, BANK)
    assert shown == [{"page": "document", "bank_name": "Bank", "run": d.listing("Bank")[0]["run"]}] and "page is open" in reply
    assert guide_work.execute("questions_from", {"material": "private/none.txt"}, BANK).startswith("Error")
