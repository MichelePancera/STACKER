"""The monthly STACK-docs reminder (tools/stack_docs_reminder.py): when it speaks, and when it stays quiet."""

from datetime import date

from tools.stack_docs_reminder import REMIND_AFTER_DAYS, reminder_text

TODAY = date(2026, 10, 19)


def test_quiet_while_the_copy_is_recent():
    assert reminder_text(date(2026, 10, 1), None, TODAY) is None


def test_reminds_once_the_copy_is_a_month_old():
    text = reminder_text(date(2026, 7, 24), None, TODAY)
    assert "2026-07-24" in text and "87 days" in text


def test_an_ignored_reminder_waits_a_month_before_coming_back():
    old_copy = date(2026, 7, 24)
    assert reminder_text(old_copy, date(2026, 10, 1), TODAY) is None
    assert reminder_text(old_copy, date(2026, 9, 19), TODAY) is not None


def test_the_threshold_is_inclusive():
    assert reminder_text(date.fromordinal(TODAY.toordinal() - REMIND_AFTER_DAYS), None, TODAY) is not None
    assert reminder_text(date.fromordinal(TODAY.toordinal() - REMIND_AFTER_DAYS + 1), None, TODAY) is None
