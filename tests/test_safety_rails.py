"""
Tests for the guardrails themselves (conftest.py's autouse fixtures).

A suite that quietly spent money, or committed to Michele's real question
bank, or appended junk to the experiment logs that this project reads back
as its own record of what happened, would be worse than having no suite at
all — the damage would be invisible and the tests would still pass. So the
rails get the same treatment as the code: verified, not assumed.

The progress-log rail specifically is not theoretical. On 2026-07-16, two
throwaway verification scripts written while building the Concierge hub and
the preview panel both appended synthetic records to the real
experiments/progress_log.jsonl and had to be manually found and removed
before committing. A permanent suite runs orders of magnitude more often.
"""

import os

import pytest

from agents.progress_log import emit


def test_emit_does_not_touch_the_real_progress_log():
    """The exact accident that happened twice by hand, now impossible."""
    real_log = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "experiments", "progress_log.jsonl",
    )
    before = os.path.getsize(real_log) if os.path.exists(real_log) else None

    emit("test", "synthetic", "this must never reach the real log")

    after = os.path.getsize(real_log) if os.path.exists(real_log) else None
    assert before == after, "a test wrote to the real experiments/progress_log.jsonl"


def test_emit_still_works_and_writes_somewhere(isolated_session):
    """The rail must redirect the log, not disable logging — otherwise it hides real bugs."""
    emit("test", "synthetic", "hello")
    with open(isolated_session.log_path, encoding="utf-8") as f:
        assert "hello" in f.read()


def test_each_test_gets_its_own_session_rather_than_the_process_default(isolated_session):
    """
    The progress-log rail works by never letting a test BE the default
    session (see conftest's isolated_session) — so if current_session() ever
    started handing tests the default one back, emit() would quietly resume
    writing to the real experiments/progress_log.jsonl and the rail above
    would be the only thing that noticed.
    """
    from agents.session import DEFAULT_LOG_PATH, current_session

    assert current_session() is isolated_session
    assert current_session().log_path != DEFAULT_LOG_PATH


def test_the_question_bank_root_is_not_michele_real_bank():
    """
    Every git helper falls back to QUESTION_BANK_ROOT when not given an
    explicit bank_root — so a forgotten argument must land in a sandbox,
    not in the real repo.
    """
    root = os.environ["QUESTION_BANK_ROOT"]
    assert "not-the-real-bank" in root
    assert not os.path.exists(os.path.join(root, ".git")), "the sandbox must not be a real repo"


def test_constructing_a_real_anthropic_client_is_refused():
    """
    Standing project rule: a run never happens without an explicit
    go-ahead, because every call costs real money. A test suite that could
    bill anything would break that on every single run.
    """
    import anthropic
    with pytest.raises(AssertionError, match="billed API calls"):
        anthropic.Anthropic(api_key="sk-not-a-real-key")


def test_the_bank_fixture_is_isolated_from_the_real_bank(bank):
    """The throwaway repo is a real git repo, but definitively not the real one."""
    assert os.path.exists(os.path.join(bank, ".git"))
    assert "pytest" in bank.replace("\\", "/").lower() or "tmp" in bank.replace("\\", "/").lower()


def test_no_test_sees_a_real_key_even_after_a_load_dotenv(tmp_path):
    """
    (review, 2026-10-08) new_session() loads .env, and conftest makes one per
    test, so this machine's real keys sat in os.environ for the whole run.
    """
    from dotenv import load_dotenv
    from tests.conftest import _KEY_VARIABLES

    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=sk-from-a-dotenv\n", encoding="utf-8")
    load_dotenv(env)   # what every agent module does when it needs a value
    assert [name for name in _KEY_VARIABLES if name in os.environ] == []


@pytest.mark.parametrize("step", ["set", "check"])
def test_a_key_a_test_sets_does_not_outlive_it(step):
    """delenv alone records nothing for an unset name: the rail sets it first, so it is undone."""
    if step == "set":
        os.environ["XAI_API_KEY"] = "set-by-a-test"
    else:
        assert "XAI_API_KEY" not in os.environ
