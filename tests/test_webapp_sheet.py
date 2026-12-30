"""
Questions on paper (webapp/server/sheet_routes.py, 2026-12-28): the sheet of the questions asked
for, its answers, the numbers it uses, and what it says of a question that can't be printed.
On the real throwaway git bank, with the stand-in STACK.
"""

import pytest

from agents.concierge import build_tool_executor
from agents.session import current_session
from tests.conftest import write_question
from tests.test_concierge import _configure_native_bank
from tests.test_webapp_preview import BILINGUAL_XML, DownStackApi, PLOT_XML
from tests.test_webapp_server import FakeBrowser
from webapp.server.app import create_app
from webapp.server.run_host import InProcessRunHost
from webapp.server.standin import StandinStackApi

LIMIT, PARABOLA, EMPTY = "calculus/limit/limit.xml", "algebra/parabola/parabola.xml", "algebra/new/new.xml"


class Choices(StandinStackApi):
    """A question with a menu, as STACK sends one: no formula of the right answer, its options in the configuration."""

    def post(self, route, body):
        reply = super().post(route, body)
        reply["questioninputs"] = {"ans1": {
            "samplesolution": {"": "2"}, "samplesolutionrender": "", "validationtype": "2",
            "configuration": {"type": "dropdown", "options": {"": "(Clear my choice)", "1": "less", "2": "more"}},
            "render": '<select><option value="">(Clear my choice)</option><option value="1">less</option></select>'}}
        return reply


@pytest.fixture
def sheet(tmp_path, bank):
    from fastapi.testclient import TestClient

    from agents.session import new_session
    write_question(bank, LIMIT, BILINGUAL_XML)
    write_question(bank, PARABOLA, PLOT_XML)
    write_question(bank, EMPTY, "")

    def ask(params, stack_api=None):
        app = create_app(host=InProcessRunHost(pipeline=lambda: None, new_session=lambda: new_session(log_path=str(tmp_path / "s.jsonl"))),
                         new_browser=FakeBrowser, stack_api=stack_api or StandinStackApi(), bank_root=lambda name: bank)
        return TestClient(app, client=("127.0.0.1", 50000)).get("/api/banks/Bank/sheet", params=params)
    return ask


def test_a_sheet_holds_the_questions_in_the_order_asked_with_their_answers_apart(sheet):
    reply = sheet([("q", LIMIT), ("q", PARABOLA), ("title", "Friday <test>")])
    assert reply.status_code == 200, reply.text
    page = reply.text
    questions, answers = page.split('<section class="answers">')
    assert "Friday &lt;test&gt;" in page
    assert questions.index("1.</b>") < questions.index("2.</b>") and questions.count('class="question"') == 2
    assert "[[input:" not in page and "[[validation:" not in page
    assert "Limit" not in questions and "Limit" in answers, "a title can give the answer away: it is with the answers"
    assert "/api/preview/plots/" in questions


def test_the_sheet_runs_only_the_apps_own_scripts_and_has_no_origin(sheet):
    policy = sheet([("q", LIMIT)]).headers["content-security-policy"]
    assert policy.startswith("sandbox allow-scripts allow-modals;") and "script-src 'self';" in policy and "same-origin" not in policy


def test_other_numbers_go_round_the_questions_variants(sheet):
    stack = StandinStackApi()
    for variant in ("1", "2", "3"):
        assert sheet([("q", LIMIT), ("variant", variant)], stack).status_code == 200
    assert [call[1]["seed"] for call in stack.calls if call[0] == "render"] == [4, 9, 4]


def test_a_question_not_written_yet_is_a_line_and_the_others_are_printed(sheet):
    page = sheet([("q", EMPTY), ("q", LIMIT)]).text
    assert "isn't on this sheet: it isn't written yet" in page.replace("&#x27;", "'") and "2.</b>" in page


def test_a_menus_right_answer_is_its_option_in_words(sheet):
    assert "<li>more</li>" in sheet([("q", LIMIT)], Choices()).text.split('class="answers"')[1]


def test_nothing_to_print_and_stack_down_are_said(sheet):
    assert sheet([]).status_code == 422
    down = sheet([("q", LIMIT)], DownStackApi())
    assert down.status_code == 503 and "STACK isn't answering" in down.json()["detail"]


def test_the_guide_puts_a_print_button_in_the_chat(bank):
    write_question(bank, LIMIT, BILINGUAL_XML)
    name = _configure_native_bank(bank)
    execute, _ = build_tool_executor()
    said = execute("print_sheet", {"bank_name": name, "relative_paths": ["calculus/limit"]})
    assert "Print button" in said, said
    row = [r for r in current_session().events.records_from() if r["event"] == "sheet_ready"][-1]
    assert row["paths"] == [LIMIT] and row["answers"] is False
    assert "ticked already" in execute("print_sheet", {"bank_name": name, "relative_paths": ["calculus/limit"], "answers": True})
    assert [r for r in current_session().events.records_from() if r["event"] == "sheet_ready"][-1]["answers"] is True
    assert execute("print_sheet", {"bank_name": name, "relative_paths": ["nope"]}).startswith("Error: not in the bank")


def test_new_questions_print_together_each_from_its_own_draft(sheet, bank, standin_github, monkeypatch):
    """Blind test, 2026-12-28: three translations, three drafts, and no sheet in common unless they went into the bank."""
    from agents.human_edit import SaveTarget, open_session_for_save
    from agents.question_bank import commit_progress
    drafts = {}
    for path, xml in (("algebra/one.xml", BILINGUAL_XML), ("algebra/two.xml", PLOT_XML)):
        session = open_session_for_save(SaveTarget(branch_name=None, current_xml=""), path, bank_root=bank, layout="native")
        commit_progress(session, path, xml, "a draft")
        drafts[path] = [session.branch_name]
    assert len({b for branches in drafts.values() for b in branches}) == 2
    monkeypatch.setattr(FakeBrowser, "open_session_branches", lambda self, bank_name: drafts)
    page = sheet({"q": [*drafts, LIMIT]}).text
    assert page.count('<b class="number">3.</b>') == 2 and "isn't written yet" not in page

    name = _configure_native_bank(bank)
    execute, _ = build_tool_executor()
    said = execute("print_sheet", {"bank_name": name, "relative_paths": list(drafts)})
    assert "Print button" in said, said


def test_a_translated_question_prints_from_its_draft_when_asked(sheet, bank, standin_github, monkeypatch):
    """T14, 2026-12-29: the French sheet came out two thirds English, from questions of the bank with a French draft each."""
    from agents.human_edit import SaveTarget, open_session_for_save
    from agents.question_bank import commit_progress
    session = open_session_for_save(SaveTarget(branch_name=None, current_xml=BILINGUAL_XML), LIMIT, bank_root=bank, layout="native")
    commit_progress(session, LIMIT, PLOT_XML, "another version")
    monkeypatch.setattr(FakeBrowser, "open_session_branches", lambda self, bank_name: {LIMIT: [session.branch_name]})
    assert sheet({"q": LIMIT}).text != sheet({"q": LIMIT, "branch": "*"}).text

    name = _configure_native_bank(bank)
    execute, _ = build_tool_executor()
    monkeypatch.setattr("agents.guide_work.has_a_draft", lambda path, bank: True)
    said = execute("print_sheet", {"bank_name": name, "relative_paths": [LIMIT]})
    assert "from_drafts true" in said and LIMIT in said
    said = execute("print_sheet", {"bank_name": name, "relative_paths": [LIMIT], "from_drafts": True})
    row = [r for r in current_session().events.records_from() if r["event"] == "sheet_ready"][-1]
    assert row["branch"] == "*" and "from_drafts true" not in said


def test_printing_many_questions_asks_github_once(sheet, bank, standin_github, monkeypatch):
    name = _configure_native_bank(bank)
    execute, _ = build_tool_executor()
    asked = []
    monkeypatch.setattr("agents.guide_work.has_a_draft", lambda path, bank: asked.append(path) or True)
    monkeypatch.setattr("agents.concierge._held_by_drafts", lambda bank: ({LIMIT: ["question-edit/x"]}, []))
    from agents.question_bank import list_question_files
    others = [p for p in list_question_files(bank_root=bank) if p != LIMIT]
    said = execute("print_sheet", {"bank_name": name, "relative_paths": [LIMIT, *others]})
    assert others and asked == [LIMIT] and "from_drafts true" in said, "only the one a draft holds is looked into"


def test_the_sheets_own_words_follow_its_questions(sheet):
    """Blind test, 2026-12-28: "Name" and "Date" over questions in French."""
    page = sheet({"q": LIMIT, "sheet_language": "fr"}).text
    assert "Nom <span>" in page and "<h2>Réponses</h2>" in page and "<title>Exercices</title>" in page
    assert "Name <span>" in sheet({"q": LIMIT, "sheet_language": "sw"}).text, "a language it has no words for reads English"


def test_a_quizs_sheet_says_what_each_question_is_worth(sheet, monkeypatch):
    """T45, 2026-12-30: the paper copy of an exam had no marks on it."""
    from types import SimpleNamespace
    from agents import quiz as quizzes
    slots = [SimpleNamespace(question=q, in_quiz_folder=False, maxmark=m) for q, m in ((LIMIT, 2.0), (PARABOLA, 1.5))]
    monkeypatch.setattr(quizzes, "read_quiz", lambda *a, **k: (SimpleNamespace(name="Friday", questions=slots, randomslots=[]), None))
    questions, answers = sheet({"quiz": "friday"}).text.split('<section class="answers">')
    assert questions.index("[2]</span>") < questions.index("[1.5]</span>") and 'class="marks"' not in answers
    assert 'class="marks"' not in sheet({"q": LIMIT}).text
