"""
agents/show_page_tool.py: an agent moves the person's screen (issue #6 point 2, 2026-10-22).

The contract: the names an agent gives are checked before the screen moves, the record
carries the target the page follows, and nothing else changes. Plus two drift checks
against the front end, which builds the address from the record.
"""

import json
import re
from pathlib import Path

import pytest

from agents.show_page_tool import PAGES, SETTINGS_SECTIONS, SHOW_PAGE, execute_show_page, show_page_tool
from tests.conftest import write_question

WEB = Path(__file__).resolve().parent.parent / "webapp" / "web" / "src"
QUESTION = "<quiz><question type='stack'><name><text>T</text></name></question></quiz>"


@pytest.fixture
def records(monkeypatch):
    import agents.progress_log as progress_log
    seen = []
    monkeypatch.setattr(progress_log, "emit", lambda agent, event, message, **kw: seen.append((agent, event, message, kw)))
    return seen


@pytest.fixture
def named_bank(bank):
    """`bank` as the one configured bank, "Main Bank", with one question in it."""
    import agents.question_banks as question_banks
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Main Bank", "path": bank}], f)
    write_question(bank, "algebra/q/q.xml", QUESTION)
    return "Main Bank"


def _targets(records):
    return [kw["target"] for agent, event, message, kw in records if event == "show_page"]


def test_every_page_has_an_address_in_the_front_end():
    """A page the agent can name but the front end can't build would move nothing, silently."""
    source = (WEB / "shell" / "agentNavigation.ts").read_text(encoding="utf-8")
    handled = set(re.findall(r'case "([a-z_]+)"', source)) | {"back", "forward"}
    assert set(PAGES) <= handled, f"no address for: {set(PAGES) - handled}"
    assert 'target.page === "back"' in source and 'target.page === "forward"' in source


def test_the_settings_sections_are_the_settings_page_s():
    source = (WEB / "pages" / "SettingsPage.tsx").read_text(encoding="utf-8")
    block = source[source.index("const SECTIONS"):source.index("] as const")]
    assert tuple(re.findall(r'\["([a-z]+)",', block)) == SETTINGS_SECTIONS


def test_the_tool_offers_every_page():
    schema = show_page_tool()["input_schema"]
    assert schema["properties"]["page"]["enum"] == list(PAGES)
    assert schema["required"] == ["page"]


def test_a_question_page_moves_the_screen_with_its_target(named_bank, records):
    answer = execute_show_page({"page": "question", "bank_name": "main bank", "relative_path": "algebra/q/q.xml",
                                "version": 2}, "concierge")

    assert answer.startswith("The person's screen now shows the question “q”")
    assert _targets(records) == [{"page": "question", "bank_name": "Main Bank", "relative_path": "algebra/q/q.xml",
                                  "version": 2}]


def test_a_question_the_bank_never_had_is_refused(named_bank, records):
    answer = execute_show_page({"page": "editor", "bank_name": "Main Bank", "relative_path": "algebra/nope.xml"},
                               "planner")

    assert answer.startswith("Error:") and "no question at 'algebra/nope.xml'" in answer
    assert _targets(records) == []


def test_a_question_only_on_a_draft_branch_can_be_shown(named_bank, bank, records):
    from tests.conftest import _git
    _git(["checkout", "-b", "q/new"], cwd=bank)
    write_question(bank, "algebra/new/new.xml", QUESTION)  # pushes main: push the branch instead
    _git(["push", "origin", "q/new"], cwd=bank)
    _git(["checkout", "main"], cwd=bank)

    answer = execute_show_page({"page": "plan", "bank_name": "Main Bank", "relative_path": "algebra/new/new.xml",
                                "branch_name": "q/new"}, "planner")

    assert not answer.startswith("Error:")
    assert _targets(records)[-1]["branch_name"] == "q/new"


@pytest.mark.parametrize("tool_input, problem", [
    ({"page": "nowhere"}, "`page` is one of"),
    ({"page": "question", "relative_path": "algebra/q/q.xml"}, "needs `bank_name`"),
    ({"page": "request"}, "needs the issue's `number`"),
    ({"page": "settings", "section": "colours"}, "`section` is one of"),
    ({"page": "agents", "agent": "planner", "part": "concierge/2_talk.md"}, "starts with 'planner/', as in Assistants › Instructions."),
    ({"page": "drafts", "bank_name": "Elsewhere"}, "isn't a known question bank"),
], ids=["page", "bank", "number", "section", "part", "unknown-bank"])
def test_a_wrong_name_comes_back_as_an_error_and_moves_nothing(named_bank, records, tool_input, problem):
    answer = execute_show_page(tool_input, "concierge")

    assert answer.startswith("Error:") and problem in answer
    assert _targets(records) == []


@pytest.mark.parametrize("tool_input, target", [
    ({"page": "back"}, {"page": "back"}),
    ({"page": "forward"}, {"page": "forward"}),
    ({"page": "settings"}, {"page": "settings", "section": "keys"}),
    ({"page": "request", "number": 12}, {"page": "request", "number": 12}),
    ({"page": "batch", "number": 12}, {"page": "batch", "number": 12}),
    ({"page": "requests", "closed": True}, {"page": "requests", "closed": True}),
    ({"page": "agents", "agent": "planner", "part": "planner/3_talk.md"},
     {"page": "agents", "agent": "planner", "part": "planner/3_talk.md"}),
    ({"page": "questions", "search": "matrix"}, {"page": "questions", "search": "matrix"}),
    ({"page": "pipeline"}, {"page": "pipeline"}),
], ids=["back", "forward", "settings", "request", "batch", "closed-requests", "agents-part", "search", "pipeline"])
def test_pages_without_a_question_move_the_screen(named_bank, records, tool_input, target):
    answer = execute_show_page(tool_input, "concierge")

    assert not answer.startswith("Error:")
    assert _targets(records) == [target]


def test_the_concierge_and_the_planner_have_the_tool(named_bank, records):
    from agents.concierge import build_concierge_tools, build_tool_executor
    from agents.planner import PLANNER_TOOLS, _planner_executor

    assert SHOW_PAGE in {t["name"] for t in build_concierge_tools()}
    assert SHOW_PAGE in {t["name"] for t in PLANNER_TOOLS}
    execute, _ = build_tool_executor()
    assert not execute(SHOW_PAGE, {"page": "drafts"}).startswith("Error:")
    assert not _planner_executor(None, None)(SHOW_PAGE, {"page": "materials"}).startswith("Error:")
    assert [t["page"] for t in _targets(records)] == ["drafts", "materials"]


def test_the_orchestrator_has_the_tool_and_moves_the_screen_to_the_batch(named_bank, records):
    """Michele, 2026-10-28: asked to go back to the batch's page, the orchestrator said it couldn't."""
    from agents import orchestrator
    tools = {t["name"]: t for t in orchestrator.build_tools(named_bank)}
    assert tools[SHOW_PAGE]["input_schema"]["properties"]["bank_name"]["enum"] == [named_bank]
    execute, _ = orchestrator.build_tool_executor("any-batch")  # show_page never reads the batch
    answer = execute(SHOW_PAGE, {"page": "batch", "bank_name": named_bank, "number": 194})
    assert not answer.startswith("Error:")
    assert _targets(records) == [{"page": "batch", "bank_name": named_bank, "number": 194}]
    assert [agent for agent, event, message, kw in records if event == "show_page"] == ["orchestrator"]


def test_the_concierge_s_preview_also_opens_the_question_s_page(named_bank, records):
    """2026-10-22: in the web app the preview record alone moved nothing."""
    from agents.concierge import build_tool_executor
    execute, _ = build_tool_executor()

    execute("preview_question", {"bank_name": "Main Bank", "relative_path": "algebra/q/q.xml"})

    assert _targets(records) == [{"page": "question", "bank_name": "Main Bank", "relative_path": "algebra/q/q.xml"}]


def test_a_quiz_page_and_its_editor_open_by_the_quiz_s_name_or_file_name(bank, standin_github, records):
    # Michele, 2026-10-30: the chat couldn't open a quiz page or the quiz editor.
    import agents.question_banks as question_banks
    from agents import quiz as quizzes
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Main Bank", "path": bank}], f)
    write_question(bank, "algebra/q/q.xml", QUESTION)
    quizzes.save_quiz_draft(quizzes.quiz_from_request("Week 3", [{"question": "algebra/q/q.xml"}]), bank_root=bank)

    for given in ("Week 3", "week-3", "week-3.xml"):
        answer = execute_show_page({"page": "quiz", "bank_name": "Main Bank", "quiz": given}, "concierge")
        assert answer.startswith("The person's screen now shows the quiz 'Week 3'"), given
    execute_show_page({"page": "quiz_editor", "bank_name": "Main Bank", "quiz": "Week 3"}, "concierge")
    execute_show_page({"page": "quiz_editor"}, "concierge")
    execute_show_page({"page": "quizzes"}, "concierge")
    assert _targets(records)[-3:] == [
        {"page": "quiz_editor", "bank_name": "Main Bank", "quiz": "Week 3", "quiz_stem": "week-3"},
        {"page": "quiz_editor"}, {"page": "quizzes"}]

    missing = execute_show_page({"page": "quiz", "bank_name": "Main Bank", "quiz": "Week 4"}, "concierge")
    assert missing.startswith("Error:") and "no quiz 'Week 4'" in missing
    assert execute_show_page({"page": "quiz", "bank_name": "Main Bank"}, "concierge").startswith("Error:")
    assert len(_targets(records)) == 6


def test_the_quiz_addresses_are_the_app_s_routes():
    # The addresses live in the page list (shell/pages.json), which App.tsx builds its routes from
    # (UI restructure, 2026-10-30); agentNavigation.ts asks the list for them by page id.
    pages = {p["id"]: p for p in json.loads((WEB / "shell" / "pages.json").read_text(encoding="utf-8"))["pages"]}
    for page_id, tail, agent in (("quizzes", "/quizzes", "quizzes"), ("quiz", "/quizzes/:quiz", "quiz"),
                                 ("quiz_editor", "/quizzes/:quiz/edit", "quiz_editor"), ("new_quiz", "/new-quiz", None)):
        assert pages[page_id]["path"] == f"/banks/:bank{tail}"
        assert pages[page_id].get("agent") == agent
    source = (WEB / "shell" / "agentNavigation.ts").read_text(encoding="utf-8")
    assert 'hrefFor("quiz_editor", { bank: b, quiz: target.quiz_stem })' in source and 'hrefFor("new_quiz", { bank: b })' in source
    routes = (WEB / "App.tsx").read_text(encoding="utf-8")
    # The routes are the data router's children since the walk round of 2026-10-30 (shell/leaveGuard.ts needs one).
    assert "...ROUTES," in routes and "createBrowserRouter(" in routes
    assert all(f"  {page_id}: <" in routes for page_id in ("quizzes", "quiz", "quiz_editor", "new_quiz"))


def test_the_guide_changes_the_text_size_itself():
    """2026-12-28: asked for a more comfortable screen, it could only open the page of settings."""
    from agents.session import current_session
    from agents.show_page_tool import TEXT_SIZES, execute_change_display
    assert execute_change_display({"text_size": "large"}, "concierge").startswith("Done")
    record = [r for r in current_session().events.records_from() if r["event"] == "display_changed"][-1]
    assert record["text_size"] == TEXT_SIZES["large"] and record["theme"] == ""
    assert execute_change_display({}, "concierge").startswith("Error")
    page = open("webapp/web/src/settings/theme.ts", encoding="utf-8").read()
    assert all(f'"{size}"' in page for size in TEXT_SIZES.values())
