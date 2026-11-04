"""
agents/instructions_tool.py (issue #13, step 8, 2026-10-15): the Concierge and
the Planner change the person's own copy of a part or a reference page when the
person asks, read it first, never from a guess, and the chat's Undo puts it
back. No agent runs.
"""

import pytest

from agents import definitions, progress_log, reference_files
from agents.instructions_tool import UndoRefused, execute_edit_instructions, undo_edit

TALK = "planner/3_talk.md"
SHEET = "stack-docs/cheat-sheets/Authoring/Inputs/Matrix_input.md"


@pytest.fixture
def records(monkeypatch):
    seen = []
    monkeypatch.setattr(progress_log, "emit", lambda agent, event, message, **details: seen.append(
        {"agent": agent, "event": event, "message": message, **details}))
    return seen


def test_an_empty_find_reads_the_text_as_the_agents_read_it():
    talk = execute_edit_instructions({"target": "part", "path": TALK}, "planner")
    assert "Never use the user's name." in talk
    assert execute_edit_instructions({"target": "page", "path": SHEET}, "planner") == reference_files.page(SHEET).text


def test_a_change_asked_for_is_kept_as_the_persons_copy_and_reaches_the_prompt(records):
    answer = execute_edit_instructions({"target": "part", "path": TALK, "find": "Never use the user's name.",
                                        "replace": "Use the user's first name.", "asked": True}, "concierge")
    assert answer.startswith("Saved as the person's own copy of Planner: Talk")
    assert answer.endswith("put it back in Assistants › Instructions.")   # where a part is, since 2026-10-30
    assert "Use the user's first name." in definitions.agent_prompt("planner")
    assert "Never use the user's name." not in definitions.agent_prompt("planner")
    [record] = records
    assert record["event"] == "instructions_changed" and record["message"] == "Changed your copy of Planner: Talk"
    assert record["path"] == TALK and "Never use the user's name." in record["before"]


def test_a_page_is_changed_the_same_way(records):
    answer = execute_edit_instructions({"target": "page", "path": SHEET, "find": "title: Matrix inputs",
                                        "replace": "title: Matrix inputs (mine)", "asked": True}, "planner")
    assert answer.startswith("Saved as the person's own copy of Matrix_input.md")
    assert answer.endswith("put it back in Assistants › Reference pages.")   # a page's own place
    assert reference_files.page(SHEET).changed and "title: Matrix inputs (mine)" in reference_files.page(SHEET).text


def test_never_from_a_guess_and_never_an_unclear_change(records):
    guess = execute_edit_instructions({"target": "part", "path": TALK, "find": "Never use the user's name.",
                                       "replace": "x", "asked": False}, "planner")
    assert guess.startswith("Refused: an assistant's instructions") and not definitions._part("planner", TALK).changed
    missing = execute_edit_instructions({"target": "part", "path": TALK, "find": "A line that isn't there.",
                                         "replace": "x", "asked": True}, "planner")
    assert missing.startswith("Refused: that text isn't there")
    assert execute_edit_instructions({"target": "part", "path": "nobody/1_job.md"}, "planner").startswith("Error: No assistant")
    assert execute_edit_instructions({"target": "page", "path": "../agents/rules.py"}, "planner").startswith("Error")
    assert records == []


def test_the_tool_names_the_parts_place_on_the_new_map():
    from agents.instructions_tool import edit_instructions_tool
    path = edit_instructions_tool()["input_schema"]["properties"]["path"]["description"]
    assert path.startswith("part: as in Assistants › Instructions,") and "Agents page" not in path


def test_what_the_app_fills_in_is_still_guarded():
    lost = execute_edit_instructions({"target": "part", "path": "concierge/1_job.md", "find": "{bank_list}",
                                      "replace": "(no banks)", "asked": True}, "concierge")
    assert lost.startswith("Refused: Keep {bank_list}")


def test_undo_puts_it_back_but_never_over_a_later_edit(records):
    execute_edit_instructions({"target": "part", "path": TALK, "find": "Never use the user's name.",
                               "replace": "Use the user's first name.", "asked": True}, "planner")
    saved = records[0]
    definitions.save_my_part("planner", TALK, saved["after"] + "\n- Edited by hand since.")
    with pytest.raises(UndoRefused):
        undo_edit("part", TALK, saved["before"], saved["after"])
    definitions.save_my_part("planner", TALK, saved["after"])
    undo_edit("part", TALK, saved["before"], saved["after"])
    # Back to the app's own text: no copy is left.
    assert not definitions._part("planner", TALK).changed


def test_the_chats_undo_route_puts_it_back_but_never_over_a_later_edit(tmp_path, bank, records):
    from tests.test_webapp_materials import _client
    client = _client(tmp_path, bank)
    execute_edit_instructions({"target": "part", "path": TALK, "find": "Never use the user's name.",
                               "replace": "Use the user's first name.", "asked": True}, "planner")
    saved = records[0]
    body = {"target": "part", "path": TALK, "before": saved["before"], "after": saved["after"]}
    definitions.save_my_part("planner", TALK, saved["after"] + "\n- Edited by hand since.")
    refused = client.post("/api/agents/undo", json=body)
    assert refused.status_code == 409 and "changed since" in refused.json()["detail"]
    assert "Open it in Assistants › Instructions" in refused.json()["detail"]
    definitions.save_my_part("planner", TALK, saved["after"])
    assert client.post("/api/agents/undo", json=body).json() == {"undone": True}
    assert not definitions._part("planner", TALK).changed
    assert client.post("/api/agents/undo", json={**body, "path": "nobody/1_job.md"}).status_code == 404


def test_the_undo_route_names_a_pages_own_place(tmp_path, bank, records):
    # A reference page changed since is edited in Pipeline › Reference pages, not Instructions (B's note 6, 2026-10-31).
    from tests.test_webapp_materials import _client
    client = _client(tmp_path, bank)
    execute_edit_instructions({"target": "page", "path": SHEET, "find": "title: Matrix inputs",
                               "replace": "title: Matrix inputs (mine)", "asked": True}, "planner")
    saved = records[0]
    reference_files.save_my_page(SHEET, saved["after"] + "\n\nEdited by hand since.")
    refused = client.post("/api/agents/undo", json={"target": "page", "path": SHEET, "before": saved["before"], "after": saved["after"]})
    assert refused.status_code == 409 and "Open it in Assistants › Reference pages to edit it." in refused.json()["detail"]
