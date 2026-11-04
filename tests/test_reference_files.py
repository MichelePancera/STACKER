"""
agents/reference_files.py (issue #13, step 7, 2026-10-15): the agents' reference
pages with the person's own on top. A copy replaces a page, a blank copy
switches it off, a page with no app page at its path is added, and every
reader (the Reference picker's sheets and manifest, the Planner's sheet names,
the menu and the pages read by path) sees the same thing.
"""

import pytest

from agents import reference_files, reference_loader, retriever
from agents.planner import build_cheat_sheet_list
from agents.reference_rules import _cheat_sheet_paths

SHEET = "stack-docs/cheat-sheets/Authoring/Inputs/Matrix_input.md"
DOC = "stack-docs/on-demand/Authoring/Variables.md"


def test_with_nothing_of_the_persons_every_page_is_the_apps():
    page = reference_files.page(SHEET)
    assert page.text == page.default and not (page.changed or page.added or page.off)
    assert "Authoring/Inputs/Matrix_input.md" in retriever.load_sheets()


def test_my_copy_of_a_sheet_reaches_every_reader():
    reference_files.save_my_page(SHEET, "# Matrix input, my way\nAlways give the size.\n")
    assert retriever.load_sheets()["Authoring/Inputs/Matrix_input.md"].startswith("# Matrix input, my way")
    assert "Always give the size." in retriever.build_system_prompt()
    assert reference_loader.read_on_demand_file("Authoring/Inputs/Matrix_input.md").startswith("# Matrix input, my way")
    # The app's own text is untouched, and back to default deletes the copy.
    assert reference_files.page(SHEET).default != reference_files.page(SHEET).text
    reference_files.reset_my_page(SHEET)
    assert not reference_files.page(SHEET).changed


def test_saving_the_apps_own_text_keeps_no_copy():
    default = reference_files.page(SHEET).default
    assert not reference_files.save_my_page(SHEET, default).changed


def test_a_switched_off_sheet_leaves_every_list():
    reference_files.save_my_page(SHEET, "")
    assert reference_files.page(SHEET).off
    assert "Authoring/Inputs/Matrix_input.md" not in retriever.load_sheets()
    assert "Authoring/Inputs/Matrix_input.md" not in build_cheat_sheet_list()
    assert "`Authoring/Inputs/Matrix_input.md`" not in retriever.load_manifest()
    assert "Authoring/Inputs/Matrix_input.md" not in retriever.build_select_sheets_tool()["input_schema"]["properties"]["paths"]["items"]["enum"]
    assert "stack-docs/Authoring/Inputs/Matrix_input.md" not in _cheat_sheet_paths()
    assert reference_loader.read_on_demand_file("Authoring/Inputs/Matrix_input.md").startswith("Error")


def test_a_switched_off_page_leaves_the_menu_and_reads_as_missing():
    reference_files.save_my_page(DOC, "  \n")
    assert "stack-docs/Authoring/Variables.md" not in reference_loader.build_on_demand_menu()
    assert reference_loader.read_on_demand_file("stack-docs/Authoring/Variables.md").startswith("Error")


def test_an_added_sheet_is_offered_with_its_first_line_as_the_summary():
    reference_files.add_my_page("stack-docs/cheat-sheets/CAS/My_trick.md", "Use ev(..., simp) for dates.\nDetails.\n")
    assert reference_files.page("stack-docs/cheat-sheets/CAS/My_trick.md").added
    assert "CAS/My_trick.md" in retriever.load_sheets() and "CAS/My_trick.md" in build_cheat_sheet_list()
    assert "| `CAS/My_trick.md` | Use ev(..., simp) for dates. | |" in retriever.load_manifest()
    assert "CAS/My_trick.md" in retriever.build_select_sheets_tool()["input_schema"]["properties"]["paths"]["items"]["enum"]
    # Deleting it (back to default) leaves nothing behind.
    assert reference_files.reset_my_page("stack-docs/cheat-sheets/CAS/My_trick.md") is None
    assert "CAS/My_trick.md" not in retriever.load_sheets()


def test_an_added_example_is_in_the_menu():
    reference_files.add_my_page("examples/on-demand/my_example.xml", "<quiz/>\n")
    assert "examples/my_example.xml" in reference_loader.build_on_demand_menu()
    assert reference_loader.read_on_demand_file("examples/my_example.xml") == "<quiz/>\n"


def test_what_cant_be_added_or_changed_is_refused():
    with pytest.raises(reference_files.PageRefused, match="already a page"):
        reference_files.add_my_page(SHEET, "x")
    with pytest.raises(reference_files.PageRefused, match="isn't a page"):
        reference_files.add_my_page("stack-docs/cheat-sheets/../../../agents/evil.md", "x")
    with pytest.raises(reference_files.PageRefused, match="isn't a page"):
        reference_files.add_my_page("definitions/agents/planner/1_job.md", "x")
    with pytest.raises(reference_files.PageRefused, match="ends in"):
        reference_files.add_my_page("stack-docs/cheat-sheets/CAS/x.py", "x")
    with pytest.raises(reference_files.PageRefused, match="needs some text"):
        reference_files.add_my_page("stack-docs/cheat-sheets/CAS/Empty.md", " ")
    with pytest.raises(reference_files.PageRefused, match="no page"):
        reference_files.save_my_page("stack-docs/cheat-sheets/CAS/Nope.md", "x")


def test_a_page_changed_since_it_was_opened_is_not_overwritten():
    opened = reference_files.page(SHEET).text
    reference_files.save_my_page(SHEET, "Mine.")
    with pytest.raises(reference_files.PageChanged):
        reference_files.save_my_page(SHEET, "Theirs.", opened_as=opened)


def test_a_page_s_title_is_found_whatever_kind_of_page():
    """Pipeline › Reference pages finds a page by its title too (walk V38): each kind has its own."""
    assert reference_files.title_of(SHEET, reference_files.page(SHEET).text) == "Matrix inputs"  # the --- block's title
    assert reference_files.title_of(DOC, "Intro\n## Variables ##\nText.") == "Variables"       # the first heading
    assert reference_files.title_of("examples/on-demand/q.xml",
                                    "<quiz><question><name>\n <text>Find subspaces</text></name>") == "Find subspaces"
    assert reference_files.title_of(DOC, "No heading at all.") == ""
    assert reference_files.title_of(DOC, "") == ""
    # A sheet whose --- block has no title falls back to its first heading.
    assert reference_files.title_of(SHEET, "---\nsummary: s\n---\n# Mine\n") == "Mine"


def test_the_tests_never_read_a_real_personal_folder(tmp_path):
    assert reference_files.my_reference_dir() == str(tmp_path / "my_reference")
