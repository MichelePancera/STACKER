"""
A new question's folders take the case the bank already gives them (2026-11-29): on Windows a question asked for in
`tests`, where the bank has `Tests`, was written into Tests/ and committed so, and the Planner's read of
`questions/tests/...` from the branch found nothing ("Path ... not found at revision"): the run stopped.
"""

import os

from agents.question_bank import with_existing_folder_case


def _bank(tmp_path):
    for folder in ("Tests", "test", os.path.join("Algebra", "Linear")):
        os.makedirs(tmp_path / "questions" / folder)
    return str(tmp_path)


def test_a_folder_the_bank_has_is_spelled_as_the_bank_spells_it(tmp_path):
    root = _bank(tmp_path)
    assert with_existing_folder_case("tests/factor/factor.xml", bank_root=root) == "Tests/factor/factor.xml"
    assert with_existing_folder_case("test/q/q.xml", bank_root=root) == "test/q/q.xml", "an exact match wins"
    assert with_existing_folder_case("algebra/linear/q/q.xml", bank_root=root) == "Algebra/Linear/q/q.xml"


def test_a_new_folder_and_the_file_name_are_kept_as_given(tmp_path):
    root = _bank(tmp_path)
    assert with_existing_folder_case("Geometry/Area/Area.xml", bank_root=root) == "Geometry/Area/Area.xml"
    assert with_existing_folder_case("tests/NEW/New.xml", bank_root=root) == "Tests/NEW/New.xml"


def test_every_new_question_path_goes_through_it():
    """The three places a new question's path is made: the AI's, an issue's draft, the hand road's."""
    import inspect
    from agents import new_question, planned_authoring
    assert "with_existing_folder_case(" in inspect.getsource(new_question.blank_question)
    assert inspect.getsource(planned_authoring).count("with_existing_folder_case(") == 2
