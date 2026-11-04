"""
agents/issue_context.py — fetching/formatting GitHub issue content for
agent context (see PROJECT_LOG.md, 2026-07-18 issue-linked-branch feature).

view_issue() itself (agents/question_bank.py) talks to real `gh` and, like
every other `gh`-touching function in this project, has no pytest coverage
of its own — see tests/test_question_bank.py's own scope (git-only,
subprocess-free-of-`gh` functions). What's tested here is the pure logic
built ON TOP of it: given some result from view_issue(), does this module
format it correctly and handle the empty/broken cases sanely.
"""

import agents.issue_context as issue_context
from agents.issue_context import execute_read_issue_tool, fetch_issue_context_block


def _issue(number=46, title="Author eigenvalue questions", body="Two 2x2-matrix questions.", state="OPEN", parent=None):
    return {"number": number, "title": title, "body": body, "state": state, "parent": parent}


def test_empty_issue_ref_returns_nothing():
    assert fetch_issue_context_block("") == ""


def test_fetches_and_formats_the_linked_issue(monkeypatch):
    monkeypatch.setattr(issue_context, "view_issue", lambda number, bank_root=None: _issue())
    block = fetch_issue_context_block("#46")
    assert "#46" in block
    assert "Author eigenvalue questions" in block
    assert "Two 2x2-matrix questions." in block


def test_accepts_an_issue_ref_without_the_hash(monkeypatch):
    captured = []
    monkeypatch.setattr(issue_context, "view_issue", lambda number, bank_root=None: captured.append(number) or _issue())
    fetch_issue_context_block("46")
    assert captured == [46]


def test_includes_the_parent_issue_when_present(monkeypatch):
    def fake_view_issue(number, bank_root=None):
        if number == 46:
            return _issue(number=46, parent={"number": 40})
        return _issue(number=40, title="The whole batch", body="Twelve questions on eigenvalues.")

    monkeypatch.setattr(issue_context, "view_issue", fake_view_issue)
    block = fetch_issue_context_block("#46")
    assert "#40" in block
    assert "The whole batch" in block
    assert "Twelve questions on eigenvalues." in block


def test_no_parent_means_no_parent_section(monkeypatch):
    monkeypatch.setattr(issue_context, "view_issue", lambda number, bank_root=None: _issue(parent=None))
    block = fetch_issue_context_block("#46")
    assert "ITS PARENT ISSUE" not in block


def test_a_deleted_or_unreachable_issue_returns_empty_not_a_crash(monkeypatch):
    """A missing/broken reference shouldn't crash a planning session — see the function's own docstring."""
    def raises(number, bank_root=None):
        raise RuntimeError("gh: issue not found")

    monkeypatch.setattr(issue_context, "view_issue", raises)
    assert fetch_issue_context_block("#46") == ""


def test_invalid_issue_ref_text_returns_empty():
    assert fetch_issue_context_block("not a number") == ""


def test_read_issue_tool_formats_a_single_issue(monkeypatch):
    monkeypatch.setattr(issue_context, "view_issue", lambda number, bank_root=None: _issue())
    result = execute_read_issue_tool({"number": 46})
    assert "#46" in result
    assert "Author eigenvalue questions" in result


def test_read_issue_tool_reports_errors_without_raising(monkeypatch):
    def raises(number, bank_root=None):
        raise RuntimeError("gh: issue not found")

    monkeypatch.setattr(issue_context, "view_issue", raises)
    result = execute_read_issue_tool({"number": 999999999})
    assert "Error" in result


# --- Comments and images, for every agent (Michele, 2026-10-23) ------------------------------------


def _comment(body, login="michele", at="2026-10-23T09:00:00Z"):
    return {"author": {"login": login}, "createdAt": at, "body": body}


def test_an_issue_reads_with_its_comments(monkeypatch):
    """A photo attached to an existing request is a comment (concierge._post_sources_on): no agent saw it."""
    issue = {**_issue(), "comments": [_comment("Attached by the person in the chat:\n\n[Image ...]")]}
    monkeypatch.setattr(issue_context, "view_issue", lambda number, bank_root=None: issue)
    result = execute_read_issue_tool({"number": 46})
    assert "Two 2x2-matrix questions." in result
    assert "Comments (1):\n- michele, 2026-10-23:\nAttached by the person in the chat:" in result


def test_the_planner_reads_the_parent_requests_comments(monkeypatch):
    def fake_view_issue(number, bank_root=None):
        if number == 46:
            return _issue(number=46, parent={"number": 40})
        return {**_issue(number=40, title="The batch"), "comments": [_comment("Use the notation of cap3.pdf.")]}

    monkeypatch.setattr(issue_context, "view_issue", fake_view_issue)
    assert "Use the notation of cap3.pdf." in fetch_issue_context_block("#46")


def test_only_the_newest_comments_are_shown_and_the_rest_counted():
    comments = [_comment(f"comment {n}") for n in range(issue_context.MAX_COMMENTS + 5)]
    text = issue_context.readable_text({"number": 1, "body": "Body.", "comments": comments})
    assert f"Comments ({len(comments)}, the newest {issue_context.MAX_COMMENTS} shown):" in text
    assert "comment 4\n" not in text and f"comment {len(comments) - 1}" in text


def test_a_comment_from_read_request_reads_the_same():
    """agents/bank_requests.py's read_request gives comments as by/at/body (the orchestrator's opening)."""
    text = issue_context.readable_text({"number": 1, "body": "", "comments": [{"by": "ana", "at": "2026-10-20T1", "body": "Hi"}]})
    assert text.startswith("(no text)") and "- ana, 2026-10-20:\nHi" in text


def test_an_image_in_a_comment_is_read_into_text(monkeypatch):
    from agents import issue_images
    monkeypatch.setattr(issue_images, "download", lambda address: b"\x89PNG\r\n\x1a\n" + b"0" * 10)
    monkeypatch.setattr(issue_images, "transcribe_image", lambda data, name: "Exercise 3: solve x^2 = 4.")
    issue = {"number": 46, "body": "See the comment.", "comments": [_comment("![ex3.png](https://github.com/user-attachments/assets/9)")]}
    text = issue_context.readable_text(issue, html_texts=lambda: ["", '<img src="https://signed.example/9.png">'])
    assert '[Image "ex3.png", transcribed by AI]\nExercise 3: solve x^2 = 4.\n[End of image]' in text
