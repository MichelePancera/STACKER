"""
Requests and drafts (issue #5, 2026-10-12): the bank's GitHub issues and
open pull requests, read and acted on by hand from the web app
(agents/bank_requests.py, webapp/server/requests_routes.py). The pure parts
on their own; the whole road on the stand-in server: a real git bank, the
stand-in GitHub keeping issues and pull requests, no network.
"""

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agents import bank_requests, editor_store, question_bank
from webapp.server.standin import create_standin_app

ON_THIS_MACHINE = ("127.0.0.1", 50000)
BANK = "/api/banks/Stand-in bank"


# --- The tie between a draft and its requests -----------------------------------------------------


def test_a_draft_names_its_requests_by_the_line_its_pr_ends_with():
    assert bank_requests.request_ties("Built.\n\nCloses #12.") == [(12, True)]
    assert bank_requests.request_ties("Part of #3.\nPart of #3.\nCloses #40.") == [(3, False), (40, True)]


def test_a_request_number_never_matches_inside_a_longer_one():
    assert bank_requests.request_ties("Closes #12.") != [(1, True)]
    assert bank_requests.request_ties("see #1 and #12") == [], "only the closing line ties, not any mention"


def test_a_draft_with_nobody_assigned_shows_whoever_opened_it():
    pr = {"headRefName": "b", "number": 7, "author": {"login": "anna"}, "assignees": [], "body": "Part of #2."}
    draft = bank_requests.draft_from_pr(pr, ["algebra/q/q.xml"])
    assert draft["working"] == ["anna"] and draft["assignees"] == []
    assert draft["requests"] == [{"number": 2, "closes": False}]
    pr["assignees"] = [{"login": "luca"}]
    assert bank_requests.draft_from_pr(pr, [])["working"] == ["luca"], "an assignee, once set, is who is on it"


def test_a_request_lists_only_the_drafts_that_name_it():
    drafts = [bank_requests.draft_from_pr({"headRefName": "a", "body": "Closes #5."}, ["x.xml"]),
              bank_requests.draft_from_pr({"headRefName": "b", "body": "Part of #6."}, ["y.xml"])]
    request = bank_requests.request_from_issue({"number": 5, "title": "T", "subIssuesSummary": {"total": 2,
                                                                                                "completed": 1}}, drafts)
    assert [d["branch"] for d in request["drafts"]] == ["a"]
    assert (request["sub_total"], request["sub_done"], request["parent"]) == (2, 1, None)


def test_writes_refuse_empty_words_before_reaching_github():
    bank = SimpleNamespace(path="unused", name="b", layout="native")
    with pytest.raises(ValueError):
        bank_requests.create_request(bank, "   ", "")
    with pytest.raises(ValueError):
        bank_requests.comment_on_request(bank, 1, " ")
    with pytest.raises(ValueError):
        bank_requests.set_request_state(bank, 1, open_it=False, reason="because")
    with pytest.raises(ValueError):
        bank_requests.start_working(bank, 1, "DELETE", "x.xml", False)


# --- The whole road, on the stand-in ----------------------------------------------------------------


def _git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=True).stdout


@pytest.fixture
def standin(tmp_path, monkeypatch):
    """The stand-in server, with the globals it changes put back after the test."""
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    folder = tmp_path / "standin"
    folder.mkdir()
    return SimpleNamespace(client=TestClient(create_standin_app(str(folder)), client=ON_THIS_MACHINE),
                           origin=str(folder / "native" / "origin.git"))


def _requests(client, state="open"):
    answer = client.get(f"{BANK}/requests", params={"state": state})
    assert answer.status_code == 200, answer.text
    return {r["title"]: r for r in answer.json()["requests"]}


def test_the_requests_tab_lists_the_banks_issues_with_who_is_on_them_and_sub_requests(standin):
    answer = standin.client.get(f"{BANK}/requests").json()
    assert answer["me"] == "you-standin"
    listed = {r["title"]: r for r in answer["requests"]}
    parent = listed["We need 5 questions on eigenvalues"]
    assert (parent["sub_total"], parent["sub_done"], parent["assignees"]) == (2, 0, [])
    child = listed["Eigenvalues of a 2x2 matrix"]
    assert child["assignees"] == ["anna-standin"] and child["parent"]["number"] == parent["number"]
    assert _requests(standin.client, "closed") == {}


def test_a_new_request_and_a_sub_request_become_issues_and_show_in_the_list(standin):
    client = standin.client
    made = client.post(f"{BANK}/requests", json={"title": "Questions on the dot product", "body": "Unit 9."})
    assert made.status_code == 201, made.text
    number = made.json()["number"]
    sub = client.post(f"{BANK}/requests", json={"title": "Angle between two vectors", "parent": number}).json()
    listed = _requests(client)
    assert listed["Questions on the dot product"]["sub_total"] == 1
    assert listed["Angle between two vectors"]["parent"]["number"] == number
    full = client.get(f"{BANK}/requests/{number}").json()
    assert full["body"] == "Unit 9." and full["sub_requests"][0]["number"] == sub["number"]
    assert client.post(f"{BANK}/requests", json={"title": "  "}).status_code == 422


def test_a_request_can_be_commented_on_assigned_closed_and_reopened(standin):
    client = standin.client
    number = _requests(client)["Sum of two integers: say why a wrong answer is wrong"]["number"]
    assert client.post(f"{BANK}/requests/{number}/comments", json={"body": "I'll look at it tomorrow."}).status_code == 201
    assert client.patch(f"{BANK}/requests/{number}", json={"add_assignees": ["@me", "luca-standin"]}).status_code == 200
    full = client.get(f"{BANK}/requests/{number}").json()
    assert full["comments"][0] == {"by": "you-standin", "at": full["comments"][0]["at"], "body": "I'll look at it tomorrow."}
    assert full["assignees"] == ["you-standin", "luca-standin"]
    client.patch(f"{BANK}/requests/{number}", json={"remove_assignees": ["luca-standin"]})
    assert client.get(f"{BANK}/requests/{number}").json()["assignees"] == ["you-standin"]

    assert client.patch(f"{BANK}/requests/{number}", json={"state": "closed", "reason": "not planned"}).status_code == 200
    closed = _requests(client, "closed")["Sum of two integers: say why a wrong answer is wrong"]
    assert (closed["state"], closed["state_reason"]) == ("CLOSED", "NOT_PLANNED")
    client.patch(f"{BANK}/requests/{number}", json={"state": "open"})
    assert "Sum of two integers: say why a wrong answer is wrong" in _requests(client)
    assert client.patch(f"{BANK}/requests/{number}", json={"state": "maybe"}).status_code == 422


def test_an_issue_can_be_deleted_from_the_list_unless_work_hangs_on_it_or_github_refuses(standin, monkeypatch):
    # Michele, 2026-12-03: close and delete issues from the Issues list, without opening each one.
    from webapp.server.standin import StandinGitHub
    client = standin.client
    listed = _requests(client)
    plain = listed["Sum of two integers: say why a wrong answer is wrong"]["number"]
    parent = listed["We need 5 questions on eigenvalues"]["number"]

    # Its sub-issues still open: refused, so they aren't left pointing at nothing.
    answer = client.delete(f"{BANK}/requests/{parent}")
    assert answer.status_code == 409 and "sub-issues still open" in answer.json()["detail"]

    # Not one of the bank's admins: GitHub refuses, said in words with the way out.
    monkeypatch.setattr(StandinGitHub, "ADMIN", False)
    answer = client.delete(f"{BANK}/requests/{plain}")
    assert answer.status_code == 422 and "only the bank's admins" in answer.json()["detail"]
    assert "Close it as not planned" in answer.json()["detail"]
    monkeypatch.setattr(StandinGitHub, "ADMIN", True)

    # A draft made for it: refused (discard the draft first).
    questions = client.get(f"{BANK}/questions").json()["questions"]
    path = next(q["path"] for q in questions if "sum_of_two_integers" in q["path"])
    assert client.post(f"{BANK}/requests/{plain}/start", json={"mode": "EDIT", "path": path}).status_code == 201
    answer = client.delete(f"{BANK}/requests/{plain}")
    assert answer.status_code == 409 and "has drafts made for it" in answer.json()["detail"]

    # Nothing on it: gone, from both lists.
    free = listed["Diagonalise a symmetric 3x3 matrix"]["number"]
    assert client.delete(f"{BANK}/requests/{free}").status_code == 200
    assert "Diagonalise a symmetric 3x3 matrix" not in _requests(client)
    assert "Diagonalise a symmetric 3x3 matrix" not in _requests(client, "closed")


def test_a_draft_can_be_discarded_from_in_progress_and_the_bank_is_untouched(standin):
    # Michele, 2026-12-03: a draft in In progress couldn't be thrown away from there.
    client = standin.client
    path, branch = _draft_on_sum_of_two_integers(client, text="Work out the sum")
    before = _git(["show", f"main:questions/{path}"], standin.origin)
    answer = client.post(f"{BANK}/drafts/discard", json={"branch": branch})
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"discarded": True, "left": []}
    assert client.get(f"{BANK}/drafts").json()["drafts"] == []
    assert branch not in _git(["branch", "--list"], standin.origin), "the branch is deleted"
    assert _git(["show", f"main:questions/{path}"], standin.origin) == before, "the bank is as it was"
    listed = {q["path"]: q for q in client.get(f"{BANK}/questions").json()["questions"]}
    assert listed[path]["open_branches"] == [], "no longer shown as Draft open"
    again = client.post(f"{BANK}/drafts/discard", json={"branch": branch})
    assert again.status_code == 422 and "isn't open in this bank any more" in again.json()["detail"]


def test_discarding_a_draft_is_refused_while_an_assistant_works_on_it(standin, monkeypatch):
    client = standin.client
    _, branch = _draft_on_sum_of_two_integers(client)
    working = [{"state": "working", "conversation": {"question": {"branch_name": branch}}}]
    monkeypatch.setattr(client.app.state.host, "list", lambda workspace_id: working)
    answer = client.post(f"{BANK}/drafts/discard", json={"branch": branch})
    assert answer.status_code == 409 and "still working on this draft" in answer.json()["detail"]
    assert [d["branch"] for d in client.get(f"{BANK}/drafts").json()["drafts"]] == [branch], "still a draft"


def test_assigning_someone_github_doesnt_know_fails_in_words(standin):
    number = _requests(standin.client)["Sum of two integers: say why a wrong answer is wrong"]["number"]
    answer = standin.client.patch(f"{BANK}/requests/{number}", json={"add_assignees": ["nobody-here"]})
    assert answer.status_code == 502 and "nothing changed" in answer.json()["detail"]


def test_the_drafts_list_reads_each_draft_once_and_still_sees_a_new_push(standin, monkeypatch, tmp_path):
    """
    2026-11-10 (Michele: a question's preview took 70 s; In progress and Issues "load each time"): every
    read of the drafts list ran 5-8 git calls a draft, 19 s on a bank with 30 open drafts, and several pages
    read it at once. Each draft's details are now kept under its commit and main's: a second read runs no
    git call per draft, and a push to the draft is a new commit, so it is read again.
    """
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    started = client.post(f"{BANK}/requests/{number}/start",
                          json={"mode": "NEW", "category": "algebra", "name": "Diagonalise a symmetric matrix", "closes": True})
    branch, path = started.json()["branch"], started.json()["path"]

    git_calls = []
    inner = question_bank._run
    monkeypatch.setattr(question_bank, "_run", lambda args, cwd: git_calls.append(args[:2]) or inner(args, cwd))
    per_draft = lambda: [c for c in git_calls if c[0] == "git" and c[1] in ("diff", "ls-tree", "cat-file", "show")]  # noqa: E731

    first = client.get(f"{BANK}/drafts").json()["drafts"]
    assert [d["branch"] for d in first] == [branch]
    assert per_draft(), "the first read works the draft out from the copy"
    git_calls.clear()
    assert client.get(f"{BANK}/drafts").json()["drafts"] == first
    assert per_draft() == [], "read again: the draft's details are kept, only GitHub's list is asked"

    # A colleague names the question on the draft and pushes; Read the bank again downloads it.
    clone = tmp_path / "colleague"
    _git(["clone", "--quiet", "--branch", branch, standin.origin, str(clone)], tmp_path)
    question = clone / "questions" / path
    question.parent.mkdir(parents=True, exist_ok=True)
    question.write_text("<?xml version='1.0' encoding='UTF-8'?>\n<quiz><question type='stack'><name><text>"
                        "Eigenvalues by hand</text></name></question></quiz>\n", encoding="utf-8")
    _git(["add", "-A"], clone)
    _git(["-c", "user.name=Colleague", "-c", "user.email=c@example.org", "commit", "--quiet", "--no-verify",
          "-m", "Name it"], clone)
    _git(["push", "--quiet", "origin", branch], clone)
    assert client.post(f"{BANK}/refresh").status_code == 200
    after = client.get(f"{BANK}/drafts").json()["drafts"]
    assert after[0]["titles"] == {path: "Eigenvalues by hand"}, "a new commit is a new key: read again, never the old"


def test_start_working_on_a_new_question_makes_a_draft_tied_to_the_request_and_assigns_you(standin):
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    started = client.post(f"{BANK}/requests/{number}/start",
                          json={"mode": "NEW", "category": "algebra", "name": "Diagonalise a symmetric matrix",
                                "closes": True})
    assert started.status_code == 201, started.text
    branch, path = started.json()["branch"], started.json()["path"]
    assert path.startswith("algebra/") and path.endswith(".xml")
    assert branch in _git(["branch", "--list"], standin.origin), "the branch is on the bank's origin"

    request = client.get(f"{BANK}/requests/{number}").json()
    assert request["assignees"] == ["you-standin"]
    assert [(d["branch"], d["questions"], d["working"]) for d in request["drafts"]] == [(branch, [path], ["you-standin"])]
    drafts = client.get(f"{BANK}/drafts").json()["drafts"]
    assert drafts[0]["requests"] == [{"number": number, "closes": True}], "Closes #N.: adding it finishes the request"
    linked = client.get(f"{BANK}/question-requests", params={"path": path}).json()
    assert [r["number"] for r in linked["requests"]] == [number] and linked["drafts"][0]["branch"] == branch


def test_assigning_an_issue_puts_the_person_on_its_open_drafts_too(standin):
    # Issue #39 (team run 3): the coordinator split the work, and every draft still said she was on it.
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    branch = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise"}).json()["branch"]
    assert client.patch(f"{BANK}/requests/{number}", json={"add_assignees": ["luca-standin"]}).status_code == 200
    request = client.get(f"{BANK}/requests/{number}").json()
    assert "luca-standin" in request["assignees"]
    assert "luca-standin" in next(d for d in request["drafts"] if d["branch"] == branch)["working"]
    client.patch(f"{BANK}/requests/{number}", json={"remove_assignees": ["luca-standin"]})
    draft = next(d for d in client.get(f"{BANK}/drafts").json()["drafts"] if d["branch"] == branch)
    assert "luca-standin" not in draft["working"]


def test_a_new_issue_can_say_who_it_is_for(standin):
    client = standin.client
    made = client.post(f"{BANK}/requests", json={"title": "Five questions on limits", "assignees": ["anna-standin"]})
    assert made.status_code == 201, made.text
    assert client.get(f"{BANK}/requests/{made.json()['number']}").json()["assignees"] == ["anna-standin"]


def test_a_draft_says_whose_assistant_is_writing_it(standin):
    # The draft's mark (agents/draft_mark.py), read from its pull request like everything else on the row.
    import datetime

    from agents import draft_mark
    soon = draft_mark._now() + datetime.timedelta(minutes=5)
    pr = {"headRefName": "b", "number": 3, "author": {"login": "anna"}, "assignees": [],
          "body": "x\n\n" + draft_mark.line_for("luca", soon)}
    assert bank_requests.draft_from_pr(pr, [])["writing"] == "luca"
    assert bank_requests.draft_from_pr({**pr, "body": "x"}, [])["writing"] == ""


def test_start_working_on_a_question_in_the_bank_reserves_it_as_part_of_the_request(standin):
    client = standin.client
    questions = client.get(f"{BANK}/questions").json()["questions"]
    path = next(q["path"] for q in questions if "sum_of_two_integers" in q["path"])
    number = _requests(client)["Sum of two integers: say why a wrong answer is wrong"]["number"]
    started = client.post(f"{BANK}/requests/{number}/start", json={"mode": "EDIT", "path": path})
    assert started.status_code == 201, started.text
    draft = client.get(f"{BANK}/drafts").json()["drafts"][0]
    assert draft["questions"] == [path] and draft["requests"] == [{"number": number, "closes": False}]
    listed = {q["path"]: q for q in client.get(f"{BANK}/questions").json()["questions"]}
    assert listed[path]["open_branches"] == [started.json()["branch"]], "the list shows it as Draft open"


def test_start_working_on_a_question_that_isnt_there_says_so_and_makes_nothing(standin):
    client = standin.client
    number = _requests(client)["Sum of two integers: say why a wrong answer is wrong"]["number"]
    answer = client.post(f"{BANK}/requests/{number}/start", json={"mode": "EDIT", "path": "nowhere/q.xml"})
    assert answer.status_code == 422 and "no such question" in answer.json()["detail"]
    assert client.get(f"{BANK}/drafts").json()["drafts"] == []
    assert client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": " "}).status_code == 422


def test_a_draft_can_be_marked_and_unmarked(standin):
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    branch = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise"}).json()["branch"]
    client.post(f"{BANK}/drafts/assign", json={"branch": branch, "add": ["anna-standin"], "remove": ["@me"]})
    assert client.get(f"{BANK}/drafts").json()["drafts"][0]["working"] == ["anna-standin"]


def _draft_on_sum_of_two_integers(client, text="Add up the two whole numbers", question_text=None):
    """
    A draft changing a question already in the bank (it passes the stand-in STACK's check): reserved
    by the issue's Start working on this, then its question text changed (`text` in place of its first
    words, or the whole of it `question_text`) and saved by hand.
    """
    questions = client.get(f"{BANK}/questions").json()["questions"]
    path = next(q["path"] for q in questions if "sum_of_two_integers" in q["path"])
    number = _requests(client)["Sum of two integers: say why a wrong answer is wrong"]["number"]
    branch = client.post(f"{BANK}/requests/{number}/start", json={"mode": "EDIT", "path": path}).json()["branch"]
    sitting = client.post("/api/sittings").json()["id"]
    seq = client.post(f"/api/sittings/{sitting}/preview", json={"bank_name": "Stand-in bank",
                                                                 "relative_path": path}).json()["seq"]
    sections = client.get(f"/api/sittings/{sitting}/records/{seq}/fields").json()["sections"]
    for section in sections:
        if section["label"] == "QUESTIONTEXT":
            section["body"] = question_text or section["body"].replace("Add the two whole numbers", text)
    saved = client.post(f"/api/sittings/{sitting}/edits/save", json={"seq": seq, "sections": sections})
    assert saved.status_code == 200 and saved.json()["branch_name"] == branch, saved.text
    return path, branch


def test_merge_from_in_progress_puts_the_draft_in_the_bank_and_ends_it(standin):
    client = standin.client
    path, branch = _draft_on_sum_of_two_integers(client, text="Work out the sum")
    answer = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"merged": True, "questions": [path], "holds": ["questions"]}
    assert "Work out the sum" in _git(["show", f"main:questions/{path}"], standin.origin)
    assert client.get(f"{BANK}/drafts").json()["drafts"] == []
    listed = {q["path"]: q for q in client.get(f"{BANK}/questions").json()["questions"]}
    assert listed[path]["open_branches"] == [], "no longer shown as Draft open"
    assert branch not in _git(["branch", "--list"], standin.origin), "the branch is deleted"


def test_merge_is_refused_unless_stack_passes_and_nothing_changes(standin, monkeypatch):
    client = standin.client
    _, branch = _draft_on_sum_of_two_integers(client)

    class Failing:
        def check_question(self, xml):
            return SimpleNamespace(connection_error=None, passed=False, messages=["PRT prt1 has no nodes."],
                                   observations=[])

    monkeypatch.setattr(editor_store, "StackApiClient", Failing)
    answer = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    assert answer.status_code == 422 and "PRT prt1 has no nodes." in answer.json()["detail"]
    assert [d["branch"] for d in client.get(f"{BANK}/drafts").json()["drafts"]] == [branch], "still a draft"


def test_merge_lists_the_questions_own_tests_that_fail_and_add_anyway_adds_it(standin, monkeypatch):
    """Michele, 2026-11-02: a test that disagrees with the question no longer goes in as a quiet note."""
    from agents.stack_api_client import QtestObservation
    client = standin.client
    path, branch = _draft_on_sum_of_two_integers(client)
    mark = QtestObservation(testcase="2", prt_name="prt1", entered="ans1=0", expected_score="0", expected_penalty="0",
                            expected_note="prt1-1-F", observed_score="1", observed_penalty="0",
                            observed_note="prt1-1-T", description="0 is never the answer")

    class Disagreeing:
        def check_question(self, xml):
            return SimpleNamespace(connection_error=None, passed=True, messages=[], observations=[mark])

    monkeypatch.setattr(editor_store, "StackApiClient", Disagreeing)
    answer = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    detail = answer.json()["detail"]
    assert answer.status_code == 409 and detail["anyway"] is True and "Nothing was changed" in detail["message"]
    assert detail["problems"] == ["Test 2 (“0 is never the answer”): it expects a mark of 0, STACK gives 1."]
    assert [d["branch"] for d in client.get(f"{BANK}/drafts").json()["drafts"]] == [branch], "still a draft"
    added = client.post(f"{BANK}/drafts/merge", json={"branch": branch, "anyway": True})
    assert added.status_code == 200 and added.json()["questions"] == [path]


def test_a_drafts_stage_comes_from_its_questions_history():
    # Team run 4: "writing it" didn't say when a draft was ready to review; a fix asked for was lost.
    from agents.question_metadata import MetadataEntry, append_entry, new_metadata_file, next_sequence

    def add(m, agent, body, label=""):
        return append_entry(m, MetadataEntry(sequence=next_sequence(m), agent=agent, body=body, round_label=label))

    history = new_metadata_file("a/q.xml")
    assert bank_requests.stage_from_history(history) == ""
    history = add(history, "author", "STACK API check: PASSED after 1 attempt(s).", "round 1")
    assert bank_requests.stage_from_history(history) == "ready"
    history = add(history, "planner", "Review decision: REJECT (keep_draft=True, plan_changed=False)", "review")
    assert bank_requests.stage_from_history(history) == "changes_asked"
    history = add(history, "author", "STACK API check: did NOT pass (stuck_error) after 3 attempt(s).", "round 2")
    assert bank_requests.stage_from_history(history) == "failed"


def test_add_to_bank_refuses_a_draft_whose_asked_changes_arent_built_or_a_colleague_writes(standin, monkeypatch):
    # Issue #28's first part (team run 4): the old version went in while its fix was being built elsewhere.
    client = standin.client
    _, branch = _draft_on_sum_of_two_integers(client)
    monkeypatch.setattr(bank_requests, "draft_stage", lambda bank, b, questions, changed=None: "changes_asked")
    answer = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    assert answer.status_code == 409 and "would put the old version in the bank" in answer.json()["detail"]

    monkeypatch.setattr(bank_requests, "draft_stage", lambda bank, b, questions, changed=None: "ready")
    real = bank_requests.list_drafts
    monkeypatch.setattr(bank_requests, "list_drafts", lambda bank, by_branch: [
        {**d, "writing": "anna-standin"} if d["branch"] == branch else d for d in real(bank, by_branch)])
    answer = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    assert answer.status_code == 409 and "anna-standin's assistant is writing this draft" in answer.json()["detail"]
    assert [d["branch"] for d in client.get(f"{BANK}/drafts").json()["drafts"]] == [branch], "still a draft"


def test_merge_is_refused_while_an_assistant_works_on_the_draft(standin, monkeypatch):
    client = standin.client
    _, branch = _draft_on_sum_of_two_integers(client)
    working = {"state": "working", "conversation": {"question": {"branch_name": branch}}}
    monkeypatch.setattr(client.app.state.host, "list", lambda workspace_id: [working])
    answer = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    assert answer.status_code == 409 and "still working on this draft" in answer.json()["detail"]
    assert [d["branch"] for d in client.get(f"{BANK}/drafts").json()["drafts"]] == [branch]


def test_the_people_a_request_can_be_assigned_to(standin):
    answer = standin.client.get(f"{BANK}/people").json()
    assert answer == {"people": ["anna-standin", "luca-standin", "you-standin"], "me": "you-standin"}


def _until(condition, timeout=10.0):
    import time
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_with_the_ai_author_the_planner_works_on_the_requests_draft_and_reads_the_request_first(standin):
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    draft = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise"}).json()
    answer = client.post(f"{BANK}/requests/{number}/plan", json=draft)
    assert answer.status_code == 201, answer.text
    sitting_id = answer.json()["id"]
    host = client.app.state.host

    def said(text):
        return any(text in str(e.data.get("message", "")) for e in host.events_after(sitting_id, 0))

    assert _until(lambda: said(f"Issue #{number}: Diagonalise a symmetric 3x3 matrix")), \
        "the request reaches the Planner as the person's first message"
    assert _until(lambda: said(f"Resuming session {draft['branch']}")), "on the draft Start working made, not a new one"
    client.post(f"/api/sittings/{sitting_id}/commands", json={"type": "stop", "client_id": "stop-1"})


def test_with_the_ai_author_the_question_is_an_item_of_one_the_scheduler_follows(standin):
    # The one road (agents/work.py, issue #46): the issue's Planner starts in an item of one, and a
    # second one on the same draft is refused while it works, with nothing started.
    from agents import batch as batches
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    draft = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise"}).json()
    sitting_id = client.post(f"{BANK}/requests/{number}/plan", json=draft).json()["id"]

    [item] = batches.store().all()
    assert item.single and item.issue == number
    assert (item.questions[0].sitting, item.questions[0].branch) == (sitting_id, draft["branch"])
    again = client.post(f"{BANK}/requests/{number}/plan", json=draft)
    assert again.status_code == 409 and "already working on this draft" in again.json()["detail"]
    assert len(client.get("/api/sittings").json()["sittings"]) == 1
    client.post(f"/api/sittings/{sitting_id}/commands", json={"type": "stop", "client_id": "stop-1"})


def test_planning_a_draft_that_isnt_open_is_refused_and_starts_nothing(standin):
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    answer = client.post(f"{BANK}/requests/{number}/plan", json={"branch": "no-such-branch", "path": "x/x.xml"})
    assert answer.status_code == 422 and "isn't open" in answer.json()["detail"]
    assert client.get("/api/sittings").json()["sittings"] == []


def test_by_hand_the_blank_forms_first_save_fills_the_requests_draft_not_a_new_one(standin):
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    draft = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise"}).json()
    sitting = client.post("/api/sittings").json()["id"]
    made = client.post(f"/api/sittings/{sitting}/blank",
                       json={"bank_name": "Stand-in bank", "name": "Diagonalise", "draft_path": draft["path"]})
    assert made.status_code == 200, made.text
    assert made.json()["relative_path"] == draft["path"]
    seq = made.json()["seq"]
    sections = client.get(f"/api/sittings/{sitting}/records/{seq}/fields").json()["sections"]
    filled = {"QUESTIONTEXT": "<p>Expand (x+1).</p>\n<p>[[input:ans1]] [[validation:ans1]]</p>\n<p>[[feedback:prt1]]</p>",
              "INPUT ans1": "TYPE: algebraic\nTANS: x+1\nANSWERTEST: AlgEquiv",
              "PRT prt1": "NODE 0:\nSANS: ans1\nTANS: x+1"}
    sections = [dict(s, body=filled.get(s["label"], s["body"])) for s in sections]
    saved = client.post(f"/api/sittings/{sitting}/edits/save", json={"seq": seq, "sections": sections})
    assert saved.status_code == 200 and saved.json()["saved"] is True, saved.text
    assert saved.json()["branch_name"] == draft["branch"], "into the request's draft, with no choice to make"
    drafts = client.get(f"{BANK}/drafts").json()["drafts"]
    assert len(drafts) == 1 and drafts[0]["requests"] == [{"number": number, "closes": False}], \
        "still one draft, still tied to its request"
    assert "Expand (x+1)" in _git(["show", f"{draft['branch']}:questions/{draft['path']}"], standin.origin)
    assert drafts[0]["titles"] == {draft["path"]: "Diagonalise"}, "a new question's name, read from its draft"
    request = client.get(f"{BANK}/requests/{number}").json()
    assert request["drafts"][0]["titles"] == {draft["path"]: "Diagonalise"}


def test_by_hand_a_draft_with_no_name_yet_is_named_from_its_file_not_new_question(standin):
    # Blind tester P6, 2026-10-31: written by hand from a draft holding only its plan, the question
    # went into the bank as "New question", and the form can't rename it.
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    draft = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise it"}).json()
    sitting = client.post("/api/sittings").json()["id"]
    made = client.post(f"/api/sittings/{sitting}/blank",
                       json={"bank_name": "Stand-in bank", "name": "", "draft_path": draft["path"]})
    assert made.status_code == 200, made.text
    fields = client.get(f"/api/sittings/{sitting}/records/{made.json()['seq']}/fields").json()
    assert fields["settings"]["name"] == "Diagonalise it"


def test_the_blank_form_refuses_a_draft_path_no_open_draft_holds(standin):
    sitting = standin.client.post("/api/sittings").json()["id"]
    made = standin.client.post(f"/api/sittings/{sitting}/blank",
                               json={"bank_name": "Stand-in bank", "name": "X", "draft_path": "algebra/x/x.xml"})
    assert made.status_code == 422 and "isn't open" in made.json()["detail"]


# --- The UI restructure (2026-10-30): what a draft holds, Carry on with the AI, Add to bank ------------


@pytest.fixture
def restructured(tmp_path, monkeypatch):
    """The stand-in with the restructure's states (webapp/server/standin.py's seed_restructure_fixtures)."""
    from webapp.server import standin as standin_module
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    folder = tmp_path / "standin"
    folder.mkdir()
    app = standin_module.create_standin_app(str(folder), fixtures=True)
    return SimpleNamespace(client=TestClient(app, client=ON_THIS_MACHINE), app=app, names=standin_module,
                           origin=str(folder / "native" / "origin.git"))


def _drafts(client) -> dict:
    return {d["branch"]: d for d in client.get(f"{BANK}/drafts").json()["drafts"]}


def test_the_standin_holds_the_states_the_new_screens_need(restructured):
    client, names = restructured.client, restructured.names
    assert [b["name"] for b in client.get("/api/banks").json()["banks"]][-1] == names.EMPTY_BANK_NAME
    assert client.get(f"/api/banks/{names.EMPTY_BANK_NAME}/questions").json() == {"questions": []}
    listed = _requests(client)
    assert listed[names.ASSIGNED_ISSUE_TITLE]["assignees"] == ["you-standin"] and not listed[names.ASSIGNED_ISSUE_TITLE]["drafts"]
    assert listed["We need 5 questions on eigenvalues"]["sub_total"] == 2
    quizzes = {q["name"]: q for q in client.get(f"{BANK}/quizzes").json()["quizzes"]}
    assert quizzes[names.QUIZ_DRAFT_NAME]["draft"] and not quizzes[names.QUIZ_DRAFT_NAME]["on_main"]


def test_each_draft_says_who_opened_it_and_what_it_would_add(restructured):
    client, names = restructured.client, restructured.names
    drafts = _drafts(client)
    plan_only = drafts[names.PLAN_ONLY_BRANCH]
    assert plan_only["questions"] == [names.PLAN_ONLY_PATH] and plan_only["holds"] == ["plan"], \
        "a plan written, the question not yet"
    assert plan_only["author"] == "you-standin"
    (quiz,) = [d for d in drafts.values() if d["branch"].startswith("quiz-edit/")]
    assert quiz["holds"] == ["quiz"] and quiz["questions"] == []
    # A question changed and saved by hand: it holds a question.
    _, branch = _draft_on_sum_of_two_integers(client)
    assert _drafts(client)[branch]["holds"] == ["questions"]
    # A reservation only (Start working on this, nothing written yet): nothing to add.
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    reserved = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise"}).json()
    assert _drafts(client)[reserved["branch"]]["holds"] == []


def test_a_quiz_draft_names_its_quiz_so_its_line_opens_the_quiz(restructured):
    """
    "Finish it" on a quiz draft opened the Moodle page, not the quiz: the drafts list didn't
    say which quiz, and its branch name can't always be read back (build 1, note 3; 2026-10-30).
    """
    from agents.quiz import quiz_stem
    client, names = restructured.client, restructured.names
    drafts = _drafts(client)
    (quiz,) = [d for d in drafts.values() if d["branch"].startswith("quiz-edit/")]
    assert quiz["quiz"] == quiz_stem(names.QUIZ_DRAFT_NAME)
    assert client.get(f"{BANK}/quizzes/{quiz['quiz']}").status_code == 200, "the quiz page's own name"
    assert drafts[names.PLAN_ONLY_BRANCH]["quiz"] == "", "a question's draft names no quiz"


def test_a_draft_s_quiz_is_the_one_its_branch_is_named_after():
    """A branch changing two quizzes: the one whose own draft branch it is (agents/quiz.py's draft_branch)."""
    from agents.quiz import draft_branch
    bank = SimpleNamespace(path="unused", name="b", layout="native")
    changed = {"quizzes/a-quiz/a-quiz_quiz.json", "quizzes/warm-up/warm-up_quiz.json", "questions/x/x.xml"}
    assert bank_requests.draft_quiz(bank, draft_branch("warm-up"), changed=changed) == "warm-up"
    assert bank_requests.draft_quiz(bank, "question-edit/x", changed=changed) == "a-quiz", "else the first by name"
    assert bank_requests.draft_quiz(bank, "question-edit/x", changed={"questions/x/x.xml"}) == ""


def test_an_issue_s_drafts_say_what_they_hold(restructured):
    """The issue's page offers Add to bank only on a draft with something to add, as In progress does."""
    client = restructured.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    reserved = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise"}).json()
    (draft,) = client.get(f"{BANK}/requests/{number}").json()["drafts"]
    assert draft["branch"] == reserved["branch"]
    assert (draft["holds"], draft["quiz"], draft["author"]) == ([], "", "you-standin")
    assert draft["requests"] == [{"number": number, "closes": False}], "the issue it names, and whether adding it closes it"


def test_add_to_bank_refuses_a_draft_with_only_a_plan_and_changes_nothing(restructured):
    client, names = restructured.client, restructured.names
    answer = client.post(f"{BANK}/drafts/merge", json={"branch": names.PLAN_ONLY_BRANCH})
    assert answer.status_code == 422
    assert answer.json()["detail"].startswith("This draft has only a plan; nothing to add yet.")
    assert names.PLAN_ONLY_BRANCH in _drafts(client), "still a draft"


def test_add_to_bank_takes_a_quiz_draft_after_the_quizs_own_check(restructured, monkeypatch):
    from agents import quiz as quizzes
    client, names = restructured.client, restructured.names
    (branch,) = [b for b in _drafts(client) if b.startswith("quiz-edit/")]

    with monkeypatch.context() as patched:
        patched.setattr(quizzes, "check_quiz", lambda *args, **kwargs: ["Slot 2: the question isn't in the bank."])
        refused = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    assert refused.status_code == 422
    assert refused.json()["detail"]["problems"] == ["Slot 2: the question isn't in the bank."]
    assert branch in _drafts(client), "still a draft"

    added = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    assert added.status_code == 200, added.text
    assert added.json() == {"merged": True, "questions": [], "holds": ["quiz"]}
    quiz = {q["name"]: q for q in client.get(f"{BANK}/quizzes").json()["quizzes"]}[names.QUIZ_DRAFT_NAME]
    assert quiz["on_main"] and quiz["draft"] is None


def test_add_to_bank_refuses_a_draft_question_with_no_text(restructured):
    """The same door as the editor's (the walk of 2026-10-30): a draft saved with only its answer box."""
    client = restructured.client
    _, branch = _draft_on_sum_of_two_integers(client, question_text="<p>[[input:ans1]] [[validation:ans1]]</p>")
    answer = client.post(f"{BANK}/drafts/merge", json={"branch": branch})
    # The question by its name, not its file's path (2026-10-30: the path is no word the person knows).
    assert answer.status_code == 422
    assert answer.json()["detail"] == "“Sum of two integers” needs its text before it goes in your bank. Nothing was changed."
    assert branch in _drafts(client)


def test_carry_on_with_the_ai_starts_the_planner_on_the_draft_with_its_one_line(restructured):
    client, names, host = restructured.client, restructured.names, restructured.app.state.host
    answer = client.post(f"{BANK}/drafts/continue", json={"branch": names.PLAN_ONLY_BRANCH, "path": names.PLAN_ONLY_PATH})
    assert answer.status_code == 201, answer.text
    sitting_id = answer.json()["id"]

    def said(text):
        return any(text in str(e.data.get("message", "")) for e in host.events_after(sitting_id, 0))

    # The question has no name yet (its file is empty): the line names its file.
    assert _until(lambda: said("Carry on with this draft: difference_of_two_squares.")), "the Planner's first message"
    assert _until(lambda: said(f"Resuming session {names.PLAN_ONLY_BRANCH}")), "on the draft itself, not a new one"
    client.post(f"/api/sittings/{sitting_id}/commands", json={"type": "stop", "client_id": "stop-1"})


def test_carry_on_is_refused_without_a_key_for_a_draft_not_open_and_while_another_chat_works_on_it(
        restructured, monkeypatch):
    from agents.new_question import NO_AI_KEY
    client, names, app = restructured.client, restructured.names, restructured.app
    body = {"branch": names.PLAN_ONLY_BRANCH, "path": names.PLAN_ONLY_PATH}

    # Set straight on the state, not through monkeypatch: the app is this test's own, so there
    # is nothing to undo, and pytest 9.2's monkeypatch undoes a Starlette State attribute by
    # deleting it, twice here, which fails at teardown (GitHub's run of 2026-10-31).
    app.state.has_ai_key = lambda: False
    assert client.post(f"{BANK}/drafts/continue", json=body).json()["detail"] == NO_AI_KEY
    app.state.has_ai_key = lambda: True

    gone = client.post(f"{BANK}/drafts/continue", json={"branch": "no-such-branch", "path": names.PLAN_ONLY_PATH})
    assert gone.status_code == 422 and "isn't open" in gone.json()["detail"]

    working = {"id": "other", "state": "waiting_for_user", "conversation": {"question": {"branch_name": names.PLAN_ONLY_BRANCH}}}
    with monkeypatch.context() as patched:
        patched.setattr(app.state.host, "list", lambda workspace_id: [working])
        busy = client.post(f"{BANK}/drafts/continue", json=body)
    assert busy.status_code == 409 and "already working on this draft" in busy.json()["detail"]
    assert client.get("/api/sittings").json()["sittings"] == [], "nothing started by any of them"


def test_the_standin_keeps_events_without_a_sitting_out_of_the_real_progress_log(tmp_path, monkeypatch):
    # The blind testers' round of 2026-10-31 found a stand-in's "batch_started" (and a browser
    # test's "model_changed") in experiments/progress_log.jsonl: the default session's log moves too.
    from agents import session as sessions
    monkeypatch.setattr(sessions, "DEFAULT_LOG_PATH", sessions.DEFAULT_LOG_PATH)
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    folder = tmp_path / "standin"
    folder.mkdir()
    create_standin_app(str(folder))
    assert Path(sessions.DEFAULT_LOG_PATH).resolve().is_relative_to(folder.resolve())


def test_a_batchs_plan_is_written_edited_and_approved_from_its_page(standin):
    """The batch page's batch plan (Michele, 2026-11-26): saved onto the version opened, approved as shown, Start waits."""
    number = _requests(standin.client)["We need 5 questions on eigenvalues"]["number"]
    base = f"{BANK}/requests/{number}/batch"
    assert standin.client.post(base).status_code == 201
    saved = standin.client.post(f"{base}/plan", json={"text": "Shared: capitals.\n\nQ1 A\nAim: x.", "version": 0}).json()
    assert saved["batch_plan"]["version"] == 1 and saved["batch_plan"]["approved"] is False
    assert "Shared: capitals." in standin.client.get(f"{BANK}/requests/{number}").json()["body"], "it is in the issue too"
    stale = standin.client.post(f"{base}/plan", json={"text": "Another.", "version": 0})
    assert stale.status_code == 422 and "changed since you opened it" in stale.json()["detail"]
    assert standin.client.post(f"{base}/start", json={"category": "algebra"}).status_code == 422, "the plan waits"
    assert standin.client.post(f"{base}/plan/approve", json={"version": 2}).status_code == 422
    approved = standin.client.post(f"{base}/plan/approve", json={"version": 1}).json()
    assert approved["batch_plan"]["approved"] is True
    assert standin.client.post(f"{base}/coordination", json={"on": False}).json()["auto_coordinate"] is False
    refused = standin.client.post(f"{base}/sources", json={"materials": ["nowhere.pdf"]})
    assert refused.status_code == 422 and "no material called" in refused.json()["detail"]


def test_a_draft_is_checked_while_it_is_looked_at_and_not_again_when_added(standin, monkeypatch):
    """Michele, 2026-12-31: "why doesn't the check happen before, in the background?" """
    from agents import checked_already
    checked_already.forget()
    real, checks = editor_store.StackApiClient, []

    def counting():
        return SimpleNamespace(check_question=lambda xml: checks.append(xml) or real().check_question(xml))
    client = standin.client
    path, branch = _draft_on_sum_of_two_integers(client, text="Work out the sum")
    checked_already.forget()
    monkeypatch.setattr(editor_store, "StackApiClient", counting)
    assert {**client.post(f"{BANK}/drafts/ready", json={"branch": branch}).json(), "tests": None} == {"checked": 1, "unreachable": False, "failing": 0, "tests": None}
    assert len(checks) == 1
    assert [d["branch"] for d in client.get(f"{BANK}/drafts").json()["drafts"]] == [branch], "still a draft"
    assert client.post(f"{BANK}/drafts/merge", json={"branch": branch}).status_code == 200
    assert len(checks) == 1
    assert "Work out the sum" in _git(["show", f"main:questions/{path}"], standin.origin)
