"""
Reports to the project (agents/reporting.py, issue #13 milestone 3): automatic
by default, a setting each; never naming the person's banks; a likely
duplicate checked first; STACK's tracker a draft unless the person chose
otherwise. gh is a stand-in that records what it was asked: nothing reaches
GitHub.
"""

import json

import pytest

from agents import progress_log, reporting
from agents.concierge import build_tool_executor
from agents.planner import PLANNER_TOOLS, _planner_executor
from agents.reporting import MAIN_REPO, UPSTREAM_REPO, execute_report_tool
from tests.test_webapp_materials import _client

REPORT = {"about": "app", "title": "The preview loses the plot after Start again",
          "body": "Start again on a question with a JSXGraph plot leaves the board empty. Workaround: reload."}


@pytest.fixture
def records(monkeypatch):
    seen = []
    monkeypatch.setattr(progress_log, "emit", lambda agent, event, message, **details: seen.append(
        {"agent": agent, "event": event, "message": message, **details}))
    return seen


@pytest.fixture
def github(monkeypatch):
    """A stand-in gh: open issues to search, and every command it ran."""
    class FakeGitHub:
        def __init__(self):
            self.ran, self.open_issues = [], []

        def __call__(self, args):
            self.ran.append(args)
            if args[:2] == ["issue", "list"]:
                return json.dumps([{"number": n, "title": t} for n, t in self.open_issues])
            if args[:2] == ["issue", "create"]:
                return f"https://github.com/{args[args.index('--repo') + 1]}/issues/42"
            if args[:2] == ["issue", "comment"]:
                return f"https://github.com/{args[args.index('--repo') + 1]}/issues/{args[2]}#issuecomment-1"
            return ""
    fake = FakeGitHub()
    monkeypatch.setattr(reporting, "_gh", fake)
    return fake


def test_by_default_a_problem_is_filed_on_the_main_repo_and_the_chat_gets_its_link(github, records):
    answer = execute_report_tool(REPORT, "planner")
    assert answer.startswith("Filed as #42: https://github.com/" + MAIN_REPO)
    create = next(args for args in github.ran if args[:2] == ["issue", "create"])
    assert create[create.index("--repo") + 1] == MAIN_REPO
    assert create[create.index("--body") + 1].endswith("Reported from the STACKER app by the Planner.")
    [record] = records
    assert record["event"] == "report_filed" and record["number"] == 42 and record["url"].endswith("/issues/42")


def test_a_likely_duplicate_goes_back_to_the_agent_then_becomes_a_comment(github, records):
    github.open_issues = [(16, "Preview: JSXGraph board empty after Start again")]
    answer = execute_report_tool(REPORT, "concierge")
    assert "#16: Preview: JSXGraph board empty" in answer and "same_as" in answer
    assert not any(args[:2] == ["issue", "create"] for args in github.ran) and records == []
    answer = execute_report_tool({**REPORT, "same_as": 16}, "concierge")
    assert answer.startswith("Commented on #16")
    assert records[0]["message"].startswith("Added to #16") and records[0]["commented"] is True
    # None of them the same: a new issue, with no second search.
    github.ran.clear()
    execute_report_tool({**REPORT, "same_as": 0}, "concierge")
    assert [args[:2] for args in github.ran] == [["issue", "create"]]


def test_a_new_issue_is_always_checked_first_even_when_the_agent_says_it_checked(github, records):
    """
    Live test 2026-10-14: the Planner sent same_as 0 on its first call, the check
    never ran, and the same bug was filed twice. Now the open issues are shown
    first whatever same_as says, the most recent ones too: the duplicate was the
    same problem in other words, which a search by words doesn't find.
    """
    class WordsOnly:
        """Like GitHub: the search finds nothing for other words; the recent list has the issue."""
        def __init__(self, inner):
            self.inner = inner

        def __call__(self, args):
            if args[:2] == ["issue", "list"] and "--search" in args:
                self.inner.ran.append(args)
                return "[]"
            return self.inner(args)

    github.open_issues = [(100, "JSXGraph plot vanishes after pressing Start again in student preview")]
    reporting._gh = WordsOnly(github)
    answer = execute_report_tool({**REPORT, "title": "Restarting a question makes the graph vanish", "same_as": 0}, "planner")
    assert answer.startswith("Before filing, the open issues") and "#100: JSXGraph plot vanishes" in answer
    assert not any(args[:2] == ["issue", "create"] for args in github.ran) and records == []
    # Shown once: same_as 0 now files a new one, without showing them again.
    assert execute_report_tool({**REPORT, "title": "Restarting a question makes the graph vanish", "same_as": 0},
                               "planner").startswith("Filed as #42")


def test_ask_me_first_drafts_and_off_sends_nothing(github, records, monkeypatch):
    monkeypatch.setenv("REPORT_ISSUES", "ask")
    assert execute_report_tool(REPORT, "planner").startswith("Drafted, not filed")
    assert github.ran == [] and records[0]["event"] == "report_drafted" and records[0]["repo"] == MAIN_REPO
    monkeypatch.setenv("REPORT_ISSUES", "off")
    assert execute_report_tool(REPORT, "planner").startswith("Reporting is off")
    assert github.ran == [] and len(records) == 1


def test_stack_problems_are_a_draft_the_person_files_unless_they_chose_otherwise(github, records, monkeypatch):
    stack = {"about": "stack", "title": "NumSigFigs rejects 0.0", "body": "Minimal: ta=0.0, sa=0.0 marks wrong."}
    assert "they file it on STACK's GitHub themselves" in execute_report_tool(stack, "planner")
    assert github.ran == []
    assert records[0]["upstream"] is True and records[0]["url"].startswith(f"https://github.com/{UPSTREAM_REPO}/issues/new?")
    monkeypatch.setenv("REPORT_UPSTREAM", "auto")
    execute_report_tool({**stack, "same_as": 0}, "planner")
    create = next(args for args in github.ran if args[:2] == ["issue", "create"])
    assert create[create.index("--repo") + 1] == UPSTREAM_REPO


def test_a_report_naming_the_persons_bank_never_leaves(github, records, bank):
    import agents.question_banks as question_banks
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Trieste LA", "path": bank}], f)
    answer = execute_report_tool({**REPORT, "body": "In Trieste LA, question U4.10 breaks."}, "planner")
    assert answer.startswith('Refused: the report names the person\'s bank "Trieste LA"')
    assert github.ran == [] and records == []


def test_github_refusing_is_said_plainly(monkeypatch, records):
    def refused(args):
        raise RuntimeError("HTTP 404: Could not resolve to a Repository")
    monkeypatch.setattr(reporting, "_gh", refused)
    assert execute_report_tool({**REPORT, "same_as": 0}, "planner").startswith("Not sent: GitHub refused")
    assert records == []


def test_both_agents_have_the_tool(github, records):
    assert any(tool["name"] == "report_problem" for tool in PLANNER_TOOLS)
    assert _planner_executor(None, None)("report_problem", {**REPORT, "same_as": 0}).startswith("Filed as #42")
    execute, _ = build_tool_executor()
    assert execute("report_problem", {**REPORT, "same_as": 0}).startswith("Filed as #42")


# --- From the chat: File this issue, Close it -------------------------------------------

def test_a_draft_is_filed_and_a_filed_report_closed_from_the_chat(tmp_path, bank, github):
    client = _client(tmp_path, bank)
    filed = client.post("/api/reports/file", json={"repo": MAIN_REPO, "title": "T", "body": "B"})
    assert filed.status_code == 200 and filed.json()["number"] == 42
    assert client.post("/api/reports/close", json={"repo": MAIN_REPO, "number": 42}).status_code == 200
    assert ["issue", "close", "42", "--repo", MAIN_REPO] == github.ran[-1][:5]
    # STACK's tracker (or any other repo) is never written from here.
    assert client.post("/api/reports/file", json={"repo": UPSTREAM_REPO, "title": "T", "body": "B"}).status_code == 422


def test_the_chat_gets_what_its_rows_need():
    from agents.display_projection import project_record
    shown = project_record({"agent": "planner", "event": "report_drafted", "message": "Drafted a report",
                            "repo": MAIN_REPO, "title": "T", "body": "B", "upstream": False, "url": ""})
    assert shown["details"]["repo"] == MAIN_REPO and shown["details"]["body"] == "B"


def test_an_answer_gh_never_gives_doesnt_crash_the_agents_turn(monkeypatch, records):
    """Found in the live test of 2026-10-14 (a stand-in's fault there): the turn must survive anything gh says."""
    monkeypatch.setattr(reporting, "_gh", lambda args: "<html>not json</html>")
    assert execute_report_tool(REPORT, "planner").startswith("Not sent: GitHub refused")
    assert records == []


def test_the_same_problem_isnt_reported_twice_in_one_conversation(github, records, monkeypatch):
    """Live test 2026-10-14: the Planner drafted the same STACK report again a turn later. Drafts reach no GitHub."""
    stack = {"about": "stack", "title": "Dropdown options show raw LaTeX", "body": "Minimal: an option written as LaTeX shows its source."}
    execute_report_tool(stack, "planner")
    again = execute_report_tool({**stack, "title": "LaTeX not rendered in dropdown options"}, "planner")
    assert again.startswith("Already reported in this conversation:")
    assert "Dropdown options show raw LaTeX (a draft for maths/moodle-qtype_stack)" in again
    assert len(records) == 1
    # A different problem, said so: it goes through.
    assert execute_report_tool({**stack, "title": "Matrix input loses its size", "same_as": 0}, "planner").startswith("Drafted")


# --- Round 2: a trivial fix as a pull request -------------------------------------------

from agents.definitions import agent_parts, agent_prompt  # noqa: E402
from agents.reporting import NotTrivial, apply_fix, apply_fix_to_parts  # noqa: E402

PLANNER_LINE = "Never use the user's name."


def test_a_trivial_fix_is_applied_where_the_text_is_even_wrapped_differently():
    text = agent_prompt("planner")
    fixed = apply_fix(text, "planner", PLANNER_LINE, PLANNER_LINE + "\n- Ask whether an Italian version is wanted.")
    assert "- Ask whether an Italian version is wanted." in fixed and fixed.count(PLANNER_LINE) == 1
    # A model rarely quotes its prompt's line breaks: the same words, wrapped otherwise, still match.
    wrapped = "Short messages (a few sentences, not a multi-paragraph analysis), one question at a time"
    assert apply_fix(text, "planner", wrapped, "Short messages, one question at a time") != text


def test_a_fix_that_isnt_small_and_certain_is_never_opened():
    text = agent_prompt("planner")
    with pytest.raises(NotTrivial, match="isn't in the instructions"):
        apply_fix(text, "planner", "A sentence the instructions never had.", "x")
    with pytest.raises(NotTrivial, match="more than a few lines"):
        apply_fix(text, "planner", PLANNER_LINE, PLANNER_LINE + "\n- a" * 10)
    with pytest.raises(NotTrivial, match="placeholder"):
        apply_fix(text, "planner", "{cheat_sheet_list}", "(no list)")


def test_a_fix_changes_the_one_part_that_holds_the_text():
    parts = {"planner/1_job.md": "Plan well.\n\n{cheat_sheet_list}\n", "planner/3_talk.md": "- Be brief.\n- Be kind.\n"}
    # The placeholder lives in another part: changing this one can't lose it.
    assert apply_fix_to_parts(parts, "planner", "Be brief.", "Be short.") == (
        "planner/3_talk.md", "- Be short.\n- Be kind.\n")
    with pytest.raises(NotTrivial, match="more than once"):
        apply_fix_to_parts({**parts, "planner/2_more.md": "Be brief.\n"}, "planner", "Be brief.", "x")
    with pytest.raises(NotTrivial, match="isn't in the instructions"):
        apply_fix_to_parts(parts, "planner", "Be loud.", "x")
    with pytest.raises(NotTrivial, match="placeholder"):
        apply_fix_to_parts(parts, "planner", "{cheat_sheet_list}", "(no list)")


class FakeGitHubApi:
    """gh api and gh pr as GitHub answers them, for one repo; `writable` False sends the branch to a fork."""

    def __init__(self, writable=True):
        import base64
        self.writable, self.ran, self.put = writable, [], {}
        # The Planner's instructions as the repo holds them: a folder of parts.
        self.files = {f"definitions/agents/{part.path}": base64.b64encode((part.text + "\n").encode()).decode()
                      for part in agent_parts("planner")}

    def __call__(self, args):
        import json as _json
        self.ran.append(args)
        if args[:2] == ["issue", "list"]:
            return "[]"
        if args[:2] == ["issue", "create"]:
            return f"https://github.com/{MAIN_REPO}/issues/42"
        if args[0] == "api" and args[-1].endswith("/forks"):
            return _json.dumps({"full_name": "someone/stack-agents-michele"})
        if args[0] == "api" and args[1] == "-X" and args[2] == "POST" and args[3].endswith("/git/refs"):
            if not self.writable and args[3].startswith(f"repos/{MAIN_REPO}/"):
                raise RuntimeError("HTTP 403: Resource not accessible")
            return ""
        if args[0] == "api" and args[1] == "-X" and args[2] == "PUT":
            self.put = dict(a.split("=", 1) for a in args if "=" in a and not a.startswith("repos/"))
            self.put["where"] = args[3]
            return ""
        if args[0] == "api" and "--jq" in args and args[-1] == ".default_branch":
            return "master"
        if args[0] == "api" and "--jq" in args:
            return "abc123"
        if args[0] == "api" and "/git/trees/" in args[1]:
            return _json.dumps({"tree": [{"path": "README.md", "type": "blob"}, {"path": "definitions", "type": "tree"}]
                                + [{"path": path, "type": "blob"} for path in self.files]})
        if args[0] == "api" and "/contents/" in args[1]:
            path = args[1].split("/contents/", 1)[1].split("?", 1)[0]
            return _json.dumps({"content": self.files[path], "sha": "file-sha"})
        if args[0] == "api":
            return "{}"
        if args[:2] == ["pr", "create"]:
            return f"https://github.com/{MAIN_REPO}/pull/7"
        raise RuntimeError(f"fake gh: {args}")


LESSON = {"about": "instructions", "title": "The Planner never asks about other languages",
          "body": "Teachers in bilingual courses had to ask for an Italian version themselves.", "same_as": 0,
          "fix_agent": "planner", "fix_find": PLANNER_LINE,
          "fix_replace": PLANNER_LINE + "\n- Ask whether a version in another language is wanted."}


def test_a_lesson_with_a_trivial_fix_becomes_an_issue_and_a_pull_request(monkeypatch, records):
    import base64
    github = FakeGitHubApi()
    monkeypatch.setattr(reporting, "_gh", github)
    answer = execute_report_tool(LESSON, "planner")
    assert "Filed as #42" in answer and "pull request for a maintainer to review: https://github.com/" in answer
    # Only the part holding the text changes.
    assert github.put["where"] == f"repos/{MAIN_REPO}/contents/definitions/agents/planner/3_talk.md"
    assert github.put["branch"] == "app-fix/issue-42" and github.put["sha"] == "file-sha"
    assert "Ask whether a version in another language is wanted." in base64.b64decode(github.put["content"]).decode()
    pr = next(args for args in github.ran if args[:2] == ["pr", "create"])
    assert pr[pr.index("--head") + 1] == "app-fix/issue-42" and "Closes #42." in pr[pr.index("--body") + 1]
    assert [r["event"] for r in records] == ["report_filed", "fix_proposed"]
    # The issue carries the fix too.
    issue = next(args for args in github.ran if args[:2] == ["issue", "create"])
    assert "Proposed fix, in `definitions/agents/planner/`" in issue[issue.index("--body") + 1]


def test_without_write_access_the_pull_request_comes_from_the_persons_fork(monkeypatch, records):
    github = FakeGitHubApi(writable=False)
    monkeypatch.setattr(reporting, "_gh", github)
    execute_report_tool(LESSON, "planner")
    assert github.put["where"] == "repos/someone/stack-agents-michele/contents/definitions/agents/planner/3_talk.md"
    pr = next(args for args in github.ran if args[:2] == ["pr", "create"])
    assert pr[pr.index("--head") + 1] == "someone:app-fix/issue-42" and pr[pr.index("--repo") + 1] == MAIN_REPO


def test_a_fix_that_isnt_trivial_stays_in_the_issue_and_the_setting_turns_pull_requests_off(monkeypatch, records):
    github = FakeGitHubApi()
    monkeypatch.setattr(reporting, "_gh", github)
    answer = execute_report_tool({**LESSON, "fix_find": "A sentence the instructions never had."}, "planner")
    assert "wasn't opened as a pull request (the text it replaces isn't in the instructions)" in answer
    assert not any(args[:2] == ["pr", "create"] for args in github.ran)
    monkeypatch.setenv("REPORT_FIXES", "off")
    reporting._made.clear()
    github.ran.clear()
    assert "pull request" not in execute_report_tool({**LESSON, "title": "Another lesson"}, "planner")
    assert not any(args[:2] == ["pr", "create"] for args in github.ran)


def test_a_report_by_hand_is_a_filled_in_issue_that_never_names_a_bank(monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    text = lambda url: parse_qs(urlsplit(url).query)["body"][0]
    monkeypatch.setattr(reporting, "_names_a_bank", lambda t: "Algebra" if "Algebra" in t else "")
    url = reporting.blank_issue_url("The question page stopped working", "TypeError: x is undefined", "0.4.0")
    assert url.startswith(f"https://github.com/{MAIN_REPO}/issues/new?")
    assert "TypeError: x is undefined" in text(url) and "STACKER 0.4.0" in text(url)
    assert "Algebra" not in text(reporting.blank_issue_url("", "no such bank: Algebra", "0.4.0"))


def test_the_page_gets_that_address_from_the_server(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    answer = client.post("/api/reports/blank", json={"about": "", "details": ""})
    assert answer.status_code == 200 and answer.json()["url"].startswith("https://github.com/")
