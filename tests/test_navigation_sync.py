"""Tests for ui/navigation_sync.py — the Bank/Question dropdowns following the chat.

Live-confirmed defect on guard (Michele, 2026-09-30): he chatted his way to
the MOOC bank and to U15.B01, the Concierge handed him to the Planner,
and the dropdowns still showed another bank's question — the row only ever
worked from the dropdowns to the chat. The records below are shaped like
the ones that sitting actually logged (experiments/progress_log.jsonl,
14:45-14:47).
"""
from agents.question_banks import BankInfo
from ui.navigation_sync import ChatMove, apply_move, chat_move

BANKS = [
    BankInfo(name="Test bank", path="C:/banks/test"),
    BankInfo(name="MOOC U15 test", path="C:/banks/mooc-stack-test"),
]
B01 = "U15-MOOC-B/U15.B01/U15.B01.xml"


def _tool(tool_name, agent="concierge", **tool_input):
    return {"agent": agent, "event": "tool_call", "tool_name": tool_name, "tool_input": tool_input}


def test_the_live_sitting_ends_on_the_bank_and_question_the_chat_chose():
    records = [
        {"agent": "user", "event": "message"},
        _tool("survey_bank", bank_name="MOOC U15 test"),
        {"agent": "concierge", "event": "message"},
        _tool("read_question_description", bank_name="MOOC U15 test", relative_path=B01),
        _tool("start_work_on_question", bank_name="MOOC U15 test", relative_path=B01),
        {"agent": "pipeline", "event": "phase_start"},
        # The Planner names the bank only by its folder.
        {"agent": "planner", "event": "question_preview", "relative_path": B01, "xml": "<quiz/>",
         "bank_root": "C:\\banks\\mooc-stack-test"},
    ]
    assert chat_move(records, BANKS) == ChatMove("MOOC U15 test", B01)


def test_choosing_only_a_bank_moves_the_bank_and_names_no_question():
    move = chat_move([_tool("survey_bank", bank_name="MOOC U15 test")], BANKS)
    assert move == ChatMove("MOOC U15 test", None)


def test_reading_a_question_is_not_choosing_it():
    """A survey reads many questions; the dropdown mustn't jump through each."""
    records = [_tool("read_question_description", bank_name="MOOC U15 test", relative_path=B01)]
    assert chat_move(records, BANKS) == ChatMove("MOOC U15 test", None)


def test_the_users_own_picks_and_messages_are_not_chat_moves():
    records = [
        {"agent": "interface", "event": "question_preview", "bank_name": "Test bank",
         "relative_path": "Tests/q/q.xml", "xml": "<quiz/>"},
        {"agent": "user", "event": "message", "bank_name": "Test bank"},
    ]
    assert chat_move(records, BANKS) is None


def test_a_later_step_in_the_same_bank_keeps_the_question_but_another_bank_drops_it():
    chose = _tool("start_work_on_question", bank_name="MOOC U15 test", relative_path=B01)
    same_bank = _tool("view_issue", bank_name="MOOC U15 test", number=6)
    other_bank = _tool("survey_bank", bank_name="Test bank")
    assert chat_move([chose, same_bank], BANKS) == ChatMove("MOOC U15 test", B01)
    assert chat_move([chose, other_bank], BANKS) == ChatMove("Test bank", None)


def test_an_unknown_bank_is_ignored():
    assert chat_move([_tool("survey_bank", bank_name="Not configured")], BANKS) is None
    assert chat_move([{"agent": "planner", "event": "draft_ready", "relative_path": B01, "xml": "x",
                       "bank_root": "C:/elsewhere"}], BANKS) is None


def test_apply_move_writes_only_what_changes():
    bank_only = ChatMove("MOOC U15 test", None)
    # Already in that bank: the user's question pick stays.
    assert apply_move(bank_only, "MOOC U15 test", "U15-MOOC/U15.A01/U15.A01.xml") is None
    # Another bank: the old bank's question can't stay selected.
    assert apply_move(bank_only, "Test bank", "Tests/q/q.xml") == ("MOOC U15 test", None)
    question = ChatMove("MOOC U15 test", B01)
    assert apply_move(question, "MOOC U15 test", B01) is None
    assert apply_move(question, "Test bank", "Tests/q/q.xml") == ("MOOC U15 test", B01)
