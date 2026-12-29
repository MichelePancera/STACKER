"""
agents/definitions.py: the agents' instructions read from definitions/agents/
(issue #13, 2026-10-14), split into parts since 2026-10-15. The files must
hold the prompt exactly as the agent sees it, so a person can edit one
without knowing any Python escaping.
"""

import pytest

from agents import definitions
from agents.author import build_author_system_prompt
from agents.concierge import build_concierge_system_prompt
from agents.definitions import agent_names, agent_parts, agent_prompt
from agents.planner import build_planner_system_prompt


def test_every_agent_has_its_instructions():
    assert agent_names() == ["analysis_reviewer", "author", "bank_organizer", "ben_author", "ben_enricher", "ben_planner", "ben_reviewer", "breaker", "concierge", "description_keeper", "diagnostician", "docs_finder", "docs_reader", "document_reader", "examiner", "form_filler", "gaps_reader", "group_reviewer", "marking_judge", "maxima", "orchestrator", "own_reader", "plan_drafter", "plan_listener", "plan_reader", "plan_router", "plan_voice", "planner", "retriever", "set_editor", "solver", "student", "teaching_reader", "variant_mode", "variant_writer", "variants", "writer"]
    for agent in agent_names():
        values = {"input_types": "algebraic"} if agent == "maxima" else {}
        assert agent_prompt(agent, **values).strip(), agent
        assert all(part.text.strip() for part in agent_parts(agent)), agent


def test_the_built_prompts_have_every_placeholder_filled():
    built = {
        "concierge": (build_concierge_system_prompt(), ["{bank_list}"]),
        "planner": (build_planner_system_prompt(), ["{cheat_sheet_list}"]),
        "author": (build_author_system_prompt(), ["{input_option_keys}"]),
        "maxima": (agent_prompt("maxima", input_types="algebraic, numerical, matrix"), ["{input_types}"]),
    }
    for agent, (prompt, placeholders) in built.items():
        for placeholder in placeholders:
            assert placeholder not in prompt, (agent, placeholder)


def test_stack_braces_in_a_file_reach_the_agent_unchanged():
    # STACK's {@p@} is written as itself in the file: no doubled braces to
    # escape, and none reaching the agent.
    raw = agent_prompt("author")
    built = build_author_system_prompt()
    assert "`{@p@}`" in raw and "`{@p@}`" in built
    assert "{{@" not in raw and "{{@" not in built


def _agent_file(tmp_path, monkeypatch, text, newline="\n"):
    """An agent "someone" whose instructions are one part, "Job"."""
    monkeypatch.setattr(definitions, "AGENTS_DIR", str(tmp_path))
    (tmp_path / "someone").mkdir()
    (tmp_path / "someone" / "1_job.md").write_bytes(text.replace("\n", newline).encode("utf-8"))


def test_a_placeholder_the_file_has_lost_is_an_error_not_a_silent_gap(tmp_path, monkeypatch):
    _agent_file(tmp_path, monkeypatch, "Banks:\nnone listed\n")
    with pytest.raises(ValueError, match="bank_list"):
        agent_prompt("someone", bank_list="Bank A")


def test_only_the_named_placeholders_are_filled_and_only_once(tmp_path, monkeypatch):
    _agent_file(tmp_path, monkeypatch, "Show {@a@}. Banks: {bank_list}. Sheets: {cheat_sheet_list}.\n")
    # A value that happens to contain another placeholder's name is not filled again.
    assert agent_prompt("someone", bank_list="{cheat_sheet_list}", cheat_sheet_list="S") == (
        "## What it does\n\nShow {@a@}. Banks: {cheat_sheet_list}. Sheets: S.\n"
    )


def test_a_file_saved_with_windows_line_endings_gives_the_same_prompt(tmp_path, monkeypatch):
    _agent_file(tmp_path, monkeypatch, "Line one\nLine {x}\n", newline="\r\n")
    assert agent_prompt("someone", x="two") == "## What it does\n\nLine one\nLine two\n"


# --- Parts (2026-10-15): a folder of numbered files, the name of each its heading ----------

def _parts(tmp_path, monkeypatch, files):
    monkeypatch.setattr(definitions, "AGENTS_DIR", str(tmp_path))
    for relative, text in files.items():
        path = tmp_path / "someone" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_parts_come_in_number_order_each_under_its_name(tmp_path, monkeypatch):
    # 10 after 2: the order is by number, not by spelling.
    _parts(tmp_path, monkeypatch, {
        "10_last_word.md": "Bye.\n",
        "2_teaching_choices.md": "Teach.\n\n\n",
        "1_job.md": "Work.\n",
        "3_STACK/2_grading.md": "Grade.\n",
        "3_STACK/1_question_text.md": "Write.\n",
        "notes.txt": "not a part",
    })
    assert [(part.name, part.path) for part in agent_parts("someone")] == [
        ("What it does", "someone/1_job.md"),
        ("Teaching choices", "someone/2_teaching_choices.md"),
        ("STACK: Question text", "someone/3_STACK/1_question_text.md"),
        ("STACK: Grading", "someone/3_STACK/2_grading.md"),
        ("Last word", "someone/10_last_word.md"),
    ]
    assert agent_prompt("someone") == (
        "## What it does\n\nWork.\n\n## Teaching choices\n\nTeach.\n\n## STACK: Question text\n\nWrite.\n\n"
        "## STACK: Grading\n\nGrade.\n\n## Last word\n\nBye.\n"
    )


def test_a_part_without_its_number_is_an_error_not_a_dropped_part(tmp_path, monkeypatch):
    _parts(tmp_path, monkeypatch, {"1_job.md": "Work.\n", "teaching.md": "Teach.\n"})
    with pytest.raises(ValueError, match="starts with its number"):
        agent_prompt("someone")


def test_a_placeholder_is_filled_whichever_part_holds_it(tmp_path, monkeypatch):
    _parts(tmp_path, monkeypatch, {"1_job.md": "Work.\n", "2_reference.md": "Sheets:\n{sheets}\n"})
    assert agent_prompt("someone", sheets="A.md").endswith("## Reference\n\nSheets:\nA.md\n")


def test_an_agent_with_no_folder_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(definitions, "AGENTS_DIR", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="nobody"):
        agent_prompt("nobody")


# --- The person's own copy of a part (the Agents page, 2026-10-15) ------------------------

def test_my_copy_replaces_the_part_and_back_to_default_removes_it(tmp_path, monkeypatch):
    _parts(tmp_path, monkeypatch, {"1_job.md": "Work.\n", "2_talk.md": "Be brief.\n"})
    monkeypatch.setenv(definitions.MY_AGENTS_ENV, str(tmp_path / "mine"))
    part = definitions.save_my_part("someone", "someone/2_talk.md", "Be kind.\r\n", opened_as="Be brief.")
    assert (part.text, part.default, part.changed) == ("Be kind.", "Be brief.", True)
    assert agent_prompt("someone") == "## What it does\n\nWork.\n\n## Talk\n\nBe kind.\n"
    assert agent_prompt("someone", personal=False).endswith("## Talk\n\nBe brief.\n")
    assert (tmp_path / "mine" / "someone" / "2_talk.md").read_text(encoding="utf-8") == "Be kind.\n"
    # Saving the app's own text again is back to default too: no copy is kept.
    assert not definitions.save_my_part("someone", "someone/2_talk.md", "Be brief.\n").changed
    assert not (tmp_path / "mine" / "someone" / "2_talk.md").exists()


def test_a_blank_part_is_switched_off(tmp_path, monkeypatch):
    _parts(tmp_path, monkeypatch, {"1_job.md": "Work.\n", "2_talk.md": "Be brief.\n"})
    definitions.save_my_part("someone", "someone/2_talk.md", "  \n")
    assert agent_prompt("someone") == "## What it does\n\nWork.\n"


def test_a_placeholder_may_move_between_parts_but_never_be_lost(tmp_path, monkeypatch):
    _parts(tmp_path, monkeypatch, {"1_job.md": "Banks:\n{bank_list}\n", "2_talk.md": "Be brief.\n"})
    monkeypatch.setitem(definitions.PLACEHOLDERS, "someone", {"bank_list": "the list of your banks"})
    with pytest.raises(definitions.PartRefused, match=r"Keep \{bank_list\}"):
        definitions.save_my_part("someone", "someone/1_job.md", "Banks: none.")
    definitions.save_my_part("someone", "someone/2_talk.md", "Be brief.\n{bank_list}")
    definitions.save_my_part("someone", "someone/1_job.md", "Work.")
    assert agent_prompt("someone", bank_list="A") == "## What it does\n\nWork.\n\n## Talk\n\nBe brief.\nA\n"


def test_a_part_changed_since_it_was_opened_is_not_overwritten(tmp_path, monkeypatch):
    _parts(tmp_path, monkeypatch, {"1_job.md": "Work.\n"})
    definitions.save_my_part("someone", "someone/1_job.md", "Work hard.")
    with pytest.raises(definitions.PartChanged):
        definitions.save_my_part("someone", "someone/1_job.md", "Work less.", opened_as="Work.")
    with pytest.raises(KeyError):
        definitions.save_my_part("someone", "someone/../../outside.md", "x")


def test_every_checked_part_exists():
    # The checks find their part by name: a renamed part would otherwise go unchecked.
    for agent, name in definitions._PART_CHECKS:
        assert definitions.default_part_text(agent, name), (agent, name)
