"""
agents/navigation_request.py — the message the dev UI's own controls send
instead of a typed chat line (2026-09-09), and the texts the agents read
because of it.

The one property everything else rests on: a request is recognised
DETERMINISTICALLY (exact marker + valid JSON) and nothing a person could
plausibly type is ever mistaken for one — the loops that parse this are
reading a chat channel, and the phrase-matching bug class this project
has hit before (see agents/planning_session.py's docstring) must not come
back through a side door.
"""

import pytest

from agents.navigation_request import (
    NAVIGATION_MARKER,
    NavigationRequest,
    QuestionSwitchRequested,
    describe_for_concierge,
    describe_left_session,
    format_navigation_request,
    parse_navigation_request,
)


def test_a_planner_request_round_trips_through_the_wire_form():
    request = NavigationRequest(bank_name="Test bank", relative_path="algebra/roots/roots.xml", agent="planner")
    assert parse_navigation_request(format_navigation_request(request)) == request


def test_a_concierge_request_with_nothing_selected_round_trips():
    request = NavigationRequest(bank_name="", relative_path="", agent="concierge")
    assert parse_navigation_request(format_navigation_request(request)) == request


@pytest.mark.parametrize("text", [
    "let's work on algebra/roots/roots.xml in Test bank",
    "",
    None,
    f"I typed {NAVIGATION_MARKER} in the middle of a sentence",
    f"{NAVIGATION_MARKER} not json at all",
    f'{NAVIGATION_MARKER} {{"bank_name": "b"}}',            # missing fields
    f'{NAVIGATION_MARKER} {{"bank_name": "b", "relative_path": "x", "agent": "author"}}',  # not a conversational agent
])
def test_anything_else_is_ordinary_text_not_an_error(text):
    assert parse_navigation_request(text) is None


def test_a_planner_request_must_name_a_question():
    with pytest.raises(ValueError):
        NavigationRequest(bank_name="Test bank", relative_path="", agent="planner")


def test_describe_target_reads_as_a_destination():
    planner = NavigationRequest(bank_name="Test bank", relative_path="a/b.xml", agent="planner")
    assert planner.describe_target() == "planning 'a/b.xml' in the bank 'Test bank'"
    assert NavigationRequest(bank_name="", relative_path="", agent="concierge").describe_target() == "the Guide"


# --- what the Concierge is told -----------------------------------------------

def test_the_concierge_is_told_not_to_re_ask_for_confirmation():
    """Michele, 2026-09-09: the dropdown IS the confirmation — no model may ask again."""
    text = describe_for_concierge(NavigationRequest(bank_name="Test bank", relative_path="a/b.xml", agent="concierge"))
    assert "do not ask them to confirm" in text
    assert "reported by the system itself" in text
    assert "a/b.xml" in text and "Test bank" in text


def test_a_switch_with_nothing_selected_just_says_so():
    text = describe_for_concierge(NavigationRequest(bank_name="", relative_path="", agent="concierge"))
    assert "chose to talk to you" in text
    assert "selected in the interface" not in text


def test_leaving_a_planner_session_names_the_branch_left_open():
    text = describe_for_concierge(
        NavigationRequest(bank_name="", relative_path="", agent="concierge"), left_path="algebra/old.xml",
    )
    assert "left the session for 'algebra/old.xml'" in text
    assert "review request open" in text


def test_a_failed_direct_jump_carries_the_reason_and_the_way_out():
    """The router couldn't take the user straight to the Planner; the Concierge must hear why and finish the job, not start a survey."""
    text = describe_for_concierge(
        NavigationRequest(bank_name="Test bank", relative_path="a/b.xml", agent="planner"),
        fallback_reason="it has no open session yet",
    )
    assert "but it has no open session yet, so it comes to you first" in text
    assert "start_work_on_question" in text


def test_a_failed_direct_jump_proposes_an_issue_and_creates_nothing_unasked():
    """
    Michele, 2026-09-29: no branch or PR unless the user asks for one. This
    sentence used to say "propose the issue ... and reserve the branch", and
    the Concierge did both straight away — four issues and three PRs in one
    bank, from selecting questions to look at them.
    """
    text = describe_for_concierge(
        NavigationRequest(bank_name="Test bank", relative_path="a/b.xml", agent="planner"),
        fallback_reason="it has no open session yet",
    )
    assert "create nothing until they say yes" in text
    assert "reserve the branch" not in text


def test_the_metadata_entry_says_the_branch_is_resumable():
    text = describe_left_session(NavigationRequest(bank_name="B", relative_path="a/b.xml", agent="planner"))
    assert "resumable" in text
    assert "planning 'a/b.xml'" in text


def test_the_exception_carries_the_request_and_the_billed_responses():
    request = NavigationRequest(bank_name="B", relative_path="a/b.xml", agent="planner")
    responses = ["r1", "r2"]
    left = QuestionSwitchRequested(request, responses)
    assert left.request is request
    assert left.responses == responses and left.responses is not responses
    assert QuestionSwitchRequested(request).responses == []
