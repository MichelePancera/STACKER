"""
An agent switches an assistant on or off at the person's request
(agents/assistant_switch.py; Michele, 2026-10-23: "activate author" got the
Concierge asking which question).
"""
import pytest

from agents import assistant_switch, concierge, orchestrator
from agents.session import current_session, new_session, use_session
from webapp.server.settings import enabled_choices, save_enabled


@pytest.fixture
def sitting():
    with use_session(new_session(write_log_file=False)):
        yield current_session()


def test_switching_the_author_changes_this_sitting_and_the_saved_choice(sitting, monkeypatch):
    saved = []
    monkeypatch.setattr(assistant_switch, "_saver", lambda agent, on: saved.append((agent, on)))
    assert assistant_switch.execute_switch_assistant({"agent": "author", "on": False}) == \
        "The author is off, here and on the Assistants page."   # its box there, since 2026-10-30
    assert sitting.settings.get("author").enabled is False
    assistant_switch.execute_switch_assistant({"agent": "author", "on": True})
    assert sitting.settings.get("author").enabled is True
    assert saved == [("author", False), ("author", True)]


def test_an_assistant_without_a_switch_is_refused_and_without_a_saver_only_this_sitting_changes(sitting, monkeypatch):
    monkeypatch.setattr(assistant_switch, "_saver", None)
    assert assistant_switch.execute_switch_assistant({"agent": "planner", "on": False}).startswith(
        "Error: 'planner' has no on/off switch")
    assert "for this conversation" in assistant_switch.execute_switch_assistant({"agent": "breaker", "on": False})
    assert sitting.settings.get("breaker").enabled is False


def test_the_concierge_and_the_orchestrator_have_the_switch():
    tools = {t["name"]: t for t in concierge.build_concierge_tools()}
    # The switch is an assistant's box on the Pipeline page since 2026-10-30; Settings lists no Assistants.
    assert "as its box on the Assistants page does" in tools[assistant_switch.SWITCH_ASSISTANT]["description"]
    assert "Settings" not in tools[assistant_switch.SWITCH_ASSISTANT]["description"]
    # The orchestrator takes an issue, the word on screen since 2026-10-23 ("request" was the old one).
    handoff = tools["hand_to_orchestrator"]
    assert handoff["description"].startswith("Hand an issue with several questions")
    assert "request" not in str(handoff).lower()
    assert assistant_switch.SWITCH_ASSISTANT in {t["name"] for t in concierge.build_concierge_tools()}
    assert assistant_switch.SWITCH_ASSISTANT in {t["name"] for t in orchestrator.build_tools("Bank")}
    execute, _ = concierge.build_tool_executor()
    assert execute("switch_assistant", {"agent": "nobody", "on": True}).startswith("Error:")


class Kept:
    """DesktopSettings' assistants.json, in memory."""

    def __init__(self, data):
        self.data = data

    def assistants(self):
        return dict(self.data)

    def save_assistants(self, data):
        self.data = data


def test_the_saved_choice_is_the_one_settings_reads_and_replaces_the_older_author_field():
    kept = Kept({"author_enabled": False, "enabled": {"breaker": False}, "cache_ttl": "5m"})
    save_enabled(kept, "author", True)
    assert kept.data == {"enabled": {"breaker": False, "author": True}, "cache_ttl": "5m"}
    assert enabled_choices(kept.data)["author"] is True
