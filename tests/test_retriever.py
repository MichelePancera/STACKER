"""
Tests for the Retriever agent (agents/retriever.py) — the sheet selector that
sits between the Planner and the Author.

No billed calls: the tool/executor layer is pure, and select_references() is
exercised with a scripted tool-calling fake (same pattern as
tests/test_planning_session.py's), so nothing here touches a real model or
the network.
"""

from agents import retriever
from agents.definitions import agent_prompt
from tests.conftest import FakeResponse


class _ToolCallingBackend:
    """
    A backend that answers by actually invoking the select_sheets executor —
    that is how the retriever decides since 2026-08-11 (its `SELECTED:` text
    format was the last text protocol in the pipeline; see PROJECT_LOG.md).
    `script` is a list of path-lists, one per call; None means the model never
    called the tool that turn.
    """

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        selection = self.script.pop(0) if self.script else None
        if selection is not None:
            kwargs["tool_executor"]("select_sheets", {"paths": selection})
        return FakeResponse(text="", agent_label="retriever")


# --- the select_sheets tool and its executor ---------------------------------

def test_the_tools_enum_is_the_real_corpus_so_a_fake_path_is_unrepresentable():
    """
    The whole point of the conversion: across the 08-01 and 08-10 live
    sittings the model emitted prompt scaffolding (`</final>`,
    `</input_summary>`, ...) and one plausible-but-nonexistent sheet as
    paths, six times. The enum makes every one of those a schema violation
    the API rejects, instead of something our code has to silently drop.
    """
    tool = retriever.build_select_sheets_tool()
    enum = tool["input_schema"]["properties"]["paths"]["items"]["enum"]
    assert "Authoring/Answer_Tests/Grading_recipes.md" in enum
    assert set(enum) == set(retriever.load_sheets())
    assert "</final>" not in enum
    assert "MANIFEST.md" not in enum


def test_the_executor_records_a_selection_and_dedupes_it():
    execute, outcome = retriever.build_selection_executor()
    reply = execute("select_sheets", {"paths": ["CAS/Matrix.md", "CAS/Matrix.md", "CAS/Numbers.md"]})
    assert outcome.paths == ["CAS/Matrix.md", "CAS/Numbers.md"]
    assert "2 sheet(s)" in reply


def test_a_second_call_overwrites_the_first_so_self_correction_wins():
    execute, outcome = retriever.build_selection_executor()
    execute("select_sheets", {"paths": ["CAS/Matrix.md"]})
    execute("select_sheets", {"paths": ["CAS/Numbers.md"]})
    assert outcome.paths == ["CAS/Numbers.md"]


def test_an_empty_selection_is_a_deliberate_answer_not_a_missing_one():
    execute, outcome = retriever.build_selection_executor()
    assert outcome.paths is None  # before the call: no answer at all
    execute("select_sheets", {"paths": []})
    assert outcome.paths == []    # after: an explicit "(none)"


def test_the_prompt_no_longer_teaches_a_text_output_format():
    prompt = agent_prompt("retriever")
    assert "SELECTED:" not in prompt
    assert "select_sheets" in prompt


# --- the corpus and the system prompt ----------------------------------------

def test_load_sheets_reads_the_real_corpus_and_excludes_the_map_files():
    sheets = retriever.load_sheets()
    assert "Authoring/Answer_Tests/Grading_recipes.md" in sheets
    assert "MANIFEST.md" not in sheets
    assert "README.md" not in sheets


def test_system_prompt_carries_the_body_the_manifest_and_the_sheets_and_is_byte_identical():
    prompt = retriever.build_system_prompt()
    assert "You pick reference cheat-sheets" in prompt      # the body
    assert "SHEET MANIFEST" in prompt                        # the manifest section
    assert "===== SHEET: Authoring/Answer_Tests/Grading_recipes.md =====" in prompt
    # Rebuilt on every call since 2026-10-15 (a person's change reaches the next call), but the
    # same files give the same bytes, so a re-selection after a failure still hits the prompt cache.
    assert retriever.build_system_prompt() == prompt


# --- paste_reference ----------------------------------------------------------

def test_paste_reference_wraps_each_selected_sheet_and_is_empty_for_none():
    sheets = {"CAS/Numbers.md": "the numbers sheet body"}
    pasted = retriever.paste_reference(["CAS/Numbers.md"], sheets)
    assert "===== CAS/Numbers.md =====" in pasted
    assert "the numbers sheet body" in pasted
    assert retriever.paste_reference([], sheets) == ""


def test_the_author_gets_a_sheet_without_its_front_matter():
    """2026-10-21 (Michele): title, summary, covers, source and stale notes are the picker's, not the Author's."""
    sheets = {"CAS/Numbers.md": "---\ntitle: Numbers\nsummary: floats\nstale: old note\n---\n\n# Numbers\nthe body\n"}
    pasted = retriever.paste_reference(["CAS/Numbers.md"], sheets)
    assert pasted == "===== CAS/Numbers.md =====\n# Numbers\nthe body"


def test_sheets_not_in_keeps_only_the_sheets_not_already_given():
    sheets = {"A.md": "body a", "B.md": "body b\n\nmore b", "C.md": "body c"}
    already = retriever.paste_reference(["A.md"], sheets)
    new = retriever.sheets_not_in(retriever.paste_reference(["A.md", "B.md", "C.md"], sheets), already)
    assert new == retriever.paste_reference(["B.md", "C.md"], sheets)
    assert retriever.sheets_not_in(already, already) == ""


# --- select_references (with the tool-calling fake) ---------------------------

def test_select_references_planning_mode_passes_the_plan_verbatim():
    backend = _ToolCallingBackend([["CAS/Numbers.md", "Authoring/Answer_Tests/Grading_recipes.md"]])
    result = retriever.select_references(backend, plan="round ln(b) to d places")

    assert result.selected == ["CAS/Numbers.md", "Authoring/Answer_Tests/Grading_recipes.md"]
    assert result.signalled is True
    assert "===== CAS/Numbers.md =====" in result.reference_text
    # PLANNING mode: the user message is exactly the plan, nothing wrapped.
    assert backend.calls[0]["user_message"] == "round ln(b) to d places"
    assert backend.calls[0]["agent_label"] == "retriever"
    # The tool and its executor actually reach the backend call.
    assert backend.calls[0]["tools"][0]["name"] == "select_sheets"


def test_select_references_fix_mode_feeds_the_fields_and_the_api_feedback():
    backend = _ToolCallingBackend([["Authoring/Inputs/Numerical_input.md"]])
    retriever.select_references(
        backend,
        plan="the plan",
        fields="INPUT ans1: ...",
        feedback="Apostrophes are not permitted in responses.",
    )
    sent = backend.calls[0]["user_message"]
    assert "FAILED the STACK" in sent
    assert "INPUT ans1: ..." in sent
    assert "Apostrophes are not permitted" in sent


def test_a_model_that_never_calls_the_tool_degrades_to_an_empty_selection():
    """
    Same graceful degradation the old text parser had for a response with no
    SELECTED: block — the build proceeds with no sheets — but `signalled`
    records the difference, so the trace can say "degraded call", not "(none)".
    """
    backend = _ToolCallingBackend([None])
    result = retriever.select_references(backend, plan="the plan")
    assert result.selected == []
    assert result.signalled is False


# === Planner's suggestions, added 2026-07-31 ==================================
#
# Planner names cheat-sheets in its REFERENCE POINTERS and they arrive here as
# `suggested`. Two properties matter and neither is obvious from reading the
# call: the suggestions must reach the model at all, and they must stay a HINT
# rather than being merged into the result behind the retriever's back.

def test_planner_suggestions_reach_the_model_as_a_hint():
    backend = _ToolCallingBackend([["CAS/Numbers.md"]])
    result = retriever.select_references(
        backend,
        plan="round ln(b) to d places",
        suggested=["Authoring/Answer_Tests/Grading_recipes.md"],
    )
    sent = backend.calls[0]["user_message"]
    assert "round ln(b) to d places" in sent
    assert "Authoring/Answer_Tests/Grading_recipes.md" in sent
    assert "hints, not instructions" in sent
    # A suggestion the retriever didn't pick stays unpicked — it is evidence
    # offered to the agent, never a selection made on its behalf.
    assert result.selected == ["CAS/Numbers.md"]


def test_no_suggestions_leaves_the_planning_message_exactly_the_plan():
    """
    The no-suggestion path must stay byte-identical to what it was before this
    feature existed: an empty list is not "a hint with nothing in it".
    """
    backend = _ToolCallingBackend([[]])
    retriever.select_references(backend, plan="the plan", suggested=[])
    assert backend.calls[0]["user_message"] == "the plan"


# === partition_sheet_paths ====================================================
#
# Planner writes cheat-sheets and full on-demand docs into ONE list, and they
# go to different places. The split is by resolving against the real corpus
# rather than by asking Planner to label them, so these pin the resolution.

def test_partition_splits_real_sheets_from_on_demand_paths():
    sheets, others = retriever.partition_sheet_paths([
        "Authoring/Inputs/Matrix_input.md",
        "stack-docs/Specialist_tools/JSXGraph/Binding.md",
    ])
    assert sheets == ["Authoring/Inputs/Matrix_input.md"]
    assert others == ["stack-docs/Specialist_tools/JSXGraph/Binding.md"]


def test_partition_tolerates_a_cheat_sheets_prefix_on_a_real_sheet():
    """
    Planner quotes paths out of the manifest, so a stray "cheat-sheets/" is a
    plausible slip. Left untolerated it wouldn't error — it would silently
    demote a real sheet into an on-demand fetch that then 404s at the Author.
    """
    sheets, others = retriever.partition_sheet_paths(["cheat-sheets/CAS/Matrix.md"])
    assert sheets == ["CAS/Matrix.md"]
    assert others == []


def test_partition_treats_an_unknown_path_as_on_demand_not_an_error():
    sheets, others = retriever.partition_sheet_paths(["not/a/real/sheet.md"])
    assert sheets == []
    assert others == ["not/a/real/sheet.md"]


def test_partition_deduplicates_sheets_named_more_than_once():
    sheets, _others = retriever.partition_sheet_paths(
        ["CAS/Matrix.md", "cheat-sheets/CAS/Matrix.md"]
    )
    assert sheets == ["CAS/Matrix.md"]


def test_every_sheet_on_disk_has_a_manifest_row_and_every_row_names_a_real_sheet():
    """
    Added 2026-08-26 with the Venn_diagrams sheet — the first sheet added
    since the manifest was written, i.e. the first time the two could drift.

    A sheet with no manifest row is invisible to the Planner (it names sheets
    from the manifest) even though the Retriever's enum still carries it; a
    row with no sheet is a path the Planner can suggest and the Retriever can
    never resolve. Both fail SILENTLY — the sheet simply never gets picked —
    so nothing but this test would notice.
    """
    sheets = set(retriever.load_sheets())
    rows = set()
    for line in retriever.load_manifest().splitlines():
        if not line.startswith("| `"):
            continue
        cell = line.split("|")[1].strip()
        if cell.endswith(".md`"):
            rows.add(cell.strip("`"))
    assert rows == sheets, {
        "on disk but no manifest row": sorted(sheets - rows),
        "manifest row but no sheet on disk": sorted(rows - sheets),
    }


def test_the_planner_names_sheets_from_the_corpus_the_retriever_selects_from():
    """
    Planner names sheets FOR the retriever, so both must resolve the same
    vocabulary. A separately-maintained Planner copy would fail silently — as
    suggestions nobody acts on — so this pins that the Planner's list IS the
    select_sheets enum. (Until 2026-10-01 the Planner carried the whole
    manifest; it now carries the names only — see agents/planner.py's
    build_planner_system_prompt.)
    """
    from agents.planner import build_cheat_sheet_list

    manifest = retriever.load_manifest()
    assert "| Sheet | Summary | Covers |" in manifest
    assert manifest in retriever.build_system_prompt()
    enum = retriever.build_select_sheets_tool()["input_schema"]["properties"]["paths"]["items"]["enum"]
    assert build_cheat_sheet_list().splitlines() == sorted(enum)


def test_select_references_declares_select_sheets_as_the_call_ending_tool():
    """
    Regression for the empty-reply crash (three times 2026-08-13, again
    2026-08-24 with the free re-ask empty too): the selection IS this
    agent's answer, so the backend must stop at the tool call instead of
    sending "Selection recorded" back and asking Haiku for a closing reply
    it had nothing to put in. See AgentBackend.generate()'s terminal_tools.
    """
    backend = _ToolCallingBackend([["CAS/Numbers.md"]])
    retriever.select_references(backend, plan="the plan")
    assert backend.calls[0]["terminal_tools"] == {"select_sheets"}
