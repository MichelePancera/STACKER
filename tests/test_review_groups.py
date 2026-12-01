"""
agents/review_groups.py, the review groups an analysis starts with (2026-12-01): code's proposal from the folders and
the quizzes, the format the organizer writes and the person edits, its read-back and its errors, the organizer's brief
and its reply kept in the run. No model, no engine, no git: quizzes are stand-ins.
"""

import json
import re

import pytest

from agents import bank_analysis as a
from agents import quiz
from agents import review_groups as rg
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.question_fields_bridge import apply_fields_to_xml

XML = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "Worked example")


def _bank(root, questions):
    """A native bank: a folder per question under questions/."""
    for relative in questions:
        leaf = relative.rsplit("/", 1)[-1]
        folder = root / "questions" / relative
        folder.mkdir(parents=True)
        (folder / f"{leaf}.xml").write_text(XML, encoding="utf-8")
    return str(root)


def _info(*paths, **more):
    return {"name": "b", "questions": [{"path": p, "xml": "", "plan": ""} for p in paths], **more}


@pytest.fixture
def home(tmp_path):
    return str(tmp_path / "runs")


def _run(tmp_path, home, paths):
    bank = _bank(tmp_path / "b", paths)
    return re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)


def _same(groups):
    return [(g.id, g.title, g.goal, g.paths) for g in groups]


# --- code's own proposal -------------------------------------------------------------------------------------

def test_a_group_per_top_folder_a_subgroup_per_folder_below_and_numbers_counted_as_numbers():
    info = _info("Unit 10/q1", "Unit 2/Sub/q3", "Unit 2/q1", "Unit 2/Sub/q2", "Unit 2/Other/q10", "Unit 2/Other/q9")
    groups = rg.proposed_groups(info)
    assert _same(groups) == [
        ("G1", "Unit 2", "", ["Unit 2/Other/q9", "Unit 2/Other/q10", "Unit 2/q1", "Unit 2/Sub/q2", "Unit 2/Sub/q3"]),
        ("G1.1", "Other", "", ["Unit 2/Other/q9", "Unit 2/Other/q10"]),
        ("G1.2", "Sub", "", ["Unit 2/Sub/q2", "Unit 2/Sub/q3"]),
        ("G2", "Unit 10", "", ["Unit 10/q1"]),
    ], "Unit 2 before Unit 10, q9 before q10; a group holds its subgroups' questions too"
    assert groups[1].parent == "G1" and groups[0].parent == "" and rg.Group("G1.2.3", "t", "").parent == "G1.2"
    assert all(g.source == "folder" for g in groups)
    titles = [g.title for g in rg.proposed_groups(_info("Unit 2.5/q1", "Unit 2 - Review/q1", "Unit 2/q1"))]
    assert titles == ["Unit 2", "Unit 2 - Review", "Unit 2.5"], "folder by folder, not the whole path's letters"


def test_a_folder_that_holds_all_of_its_group_is_not_repeated_as_a_subgroup():
    groups = rg.proposed_groups(_info("U1/Only/A/q1", "U1/Only/B/q2"))
    assert [(g.id, g.title) for g in groups] == [("G1", "U1"), ("G1.1", "A"), ("G1.2", "B")]


def test_a_quiz_is_a_group_in_its_own_order_with_only_the_set_s_questions():
    info = _info("U1/a", "U1/b", "U2/c")
    groups = rg.proposed_groups(info, quizzes=[("Week 1", ["U2/c", "Elsewhere/x", "U1/a"]), ("Empty", ["Elsewhere/y"])])
    assert _same(groups[:1]) == [("G1", "Quiz: Week 1", "", ["U2/c", "U1/a"])] and groups[0].source == "quiz"
    assert [g.title for g in groups] == ["Quiz: Week 1", "U1", "U2"], "a quiz using none of the set is no group"


def test_questions_in_no_folder_and_no_quiz_go_in_a_last_group():
    groups = rg.proposed_groups(_info("U1/a", "loose1", "loose2"), quizzes=[("Q", ["loose2"])])
    assert _same(groups)[-1] == ("G3", rg.NOT_GROUPED, "", ["loose1"]), "loose2 is in the quiz: grouped"


# --- the app's quizzes ---------------------------------------------------------------------------------------

def test_a_configured_bank_s_quizzes_are_read_on_main_by_slot_without_random_or_quiz_folder_questions(monkeypatch):
    quizzes = {
        "week-1": quiz.Quiz(name="Week 1", questions=[
            quiz.QuizQuestion(question="U1/b/b.xml", slot=2), quiz.QuizQuestion(question="U1/a/a.xml", slot=1),
            quiz.QuizQuestion(question="own/q.xml", slot=3, in_quiz_folder=True)],
            randomslots=[quiz.RandomSlot(slot=4, category="U2")]),
        "other": quiz.Quiz(name="Other", questions=[quiz.QuizQuestion(question="Elsewhere/z/z.xml", slot=1)]),
    }
    seen = []

    def read(stem, ref, root, layout):
        seen.append((ref, root, layout))
        if stem == "broken":
            raise ValueError("not gitsync's schema")
        return quizzes[stem]

    monkeypatch.setattr(quiz, "_quiz_stems_on_ref", lambda ref, root, layout: ["broken", "other", "week-1"])
    monkeypatch.setattr(quiz, "read_quiz_at", read)
    info = _info("U1/a", "U1/b", "U2/c", kind="configured", dir="/bank", layout="native")
    assert rg.bank_quizzes(info) == [("Week 1", ["U1/a", "U1/b"])]
    assert set(seen) == {("origin/main", "/bank", "native")}
    assert rg.bank_quizzes({**info, "kind": "path"}) == []
    monkeypatch.setattr(quiz, "_quiz_stems_on_ref", lambda *args: (_ for _ in ()).throw(RuntimeError("no git")))
    assert rg.bank_quizzes(info) == [], "quizzes are optional: never an error"


def test_a_gitsync_quiz_question_keeps_its_last_part():
    assert rg._run_path("Unit 3/q1.xml", "gitsync") == "Unit 3/q1"
    assert rg._run_path("Unit 3/q1/q1.xml", "native") == "Unit 3/q1"


# --- the format ----------------------------------------------------------------------------------------------

KNOWN = {"Unit 3/Systems/q1", "Unit 3/Systems/q2", "Unit 4/q3"}
GOOD = """GROUP | G1 | Linear systems | Solve and classify small linear systems
- Unit 3/Systems/q1
- Unit 3/Systems/q2

GROUP | G1.1 | Gaussian elimination | Row-reduce a 3x3 system by hand | even with a bar
- unit 3/systems/q2
- Unit 3/Systems/q2
GROUP | G2 | Quiz: Week 1 |
- Unit 4/q3
- Unit 3/Systems/q1
NOTE | Unit 4 has one question only.
"""


def test_the_format_is_read_with_its_order_a_question_in_two_groups_and_the_note():
    groups = rg.read_groups(GOOD, KNOWN)
    assert _same(groups) == [
        ("G1", "Linear systems", "Solve and classify small linear systems", ["Unit 3/Systems/q1", "Unit 3/Systems/q2"]),
        ("G1.1", "Gaussian elimination", "Row-reduce a 3x3 system by hand | even with a bar", ["Unit 3/Systems/q2"]),
        ("G2", "Quiz: Week 1", "", ["Unit 4/q3", "Unit 3/Systems/q1"]),
    ]
    assert rg.read_note(GOOD) == "Unit 4 has one question only."
    assert rg.read_groups("```\n" + GOOD + "```\n", KNOWN) == groups, "a code fence is no harm"


@pytest.mark.parametrize("text, said", [
    ("GROUP | G1 | A | a\n- Unit 9/q\n", "not a question of this set"),
    ("GROUP | G1 | A | a\nGROUP | G2 | B | b\n- Unit 4/q3\n", "the group G1 has no questions"),
    ("GROUP | G1.1 | A | a\n- Unit 4/q3\n", "the subgroup G1.1 has no group G1"),
    ("GROUP | G1 | A | a\n- Unit 4/q3\nGROUP | G1 | B | b\n- Unit 4/q3\n", "the id G1 is used twice"),
    ("GROUP | 1 | A | a\n- Unit 4/q3\n", "isn't an id like G1"),
    ("- Unit 4/q3\nGROUP | G1 | A | a\n- Unit 4/q3\n", "comes before any GROUP line"),
    ("GROUP | G1 | A | a\n* Unit 4/q3\n", "is neither a GROUP line"),
    ("Here are the groups.\n", "is neither a GROUP line"),
    ("", "there is no GROUP line"),
])
def test_a_reply_that_doesn_t_read_says_what_to_fix(text, said):
    with pytest.raises(ValueError, match=re.escape(said)):
        rg.read_groups(text, KNOWN)


def test_every_problem_is_said_at_once():
    with pytest.raises(ValueError) as caught:
        rg.read_groups("GROUP | G1 | A | a\n- Unit 9/q\nGROUP | G1.2.1 | B | b\n", KNOWN)
    assert all(s in str(caught.value) for s in ("Unit 9/q", "G1.2.1 has no questions", "has no group G1.2"))


def test_the_text_shown_to_the_person_reads_back_the_same():
    info = _info("U1/S/a", "U1/S/b", "U1/T/c", "U2/d", "e")
    proposal = rg.proposed_groups(info, quizzes=[("Week | 1", ["U2/d", "U1/S/a"])])
    known = {q["path"] for q in info["questions"]}
    for groups in (proposal, rg.read_groups(GOOD, KNOWN)):
        allowed = known if groups is proposal else KNOWN
        text = rg.groups_text(groups, shown={p: p.rsplit("/", 1)[-1] for p in allowed})
        assert _same(rg.read_groups(text, allowed)) == _same(groups)
        assert text == rg.groups_text(groups), "the short names never change the text"
    assert "GROUP | G1 | sequence | Quiz: Week / 1 |" in rg.groups_text(proposal), "a bar in a title can't split the line"


# --- the organizer: brief, reply, kept ---------------------------------------------------------------------

PATHS = ["Unit 1/Systems/q1", "Unit 1/Systems/q2", "Unit 2/q3"]
REPLY = """GROUP | G1 | Systems | Solve a small linear system
- Unit 1/Systems/q2
- Unit 1/Systems/q1
GROUP | G1.1 | One step | Do the first step
- Unit 1/Systems/q2
NOTE | Unit 2 stands alone.
"""


def test_the_organizer_gets_its_words_the_set_code_s_proposal_and_the_outline(tmp_path, home):
    run = _run(tmp_path, home, PATHS)
    outline = tmp_path / "outline.txt"
    outline.write_text("1. Linear systems. 2. Matrices.", encoding="utf-8")
    said = rg.organizer_brief(run, outline=str(outline), home=home)
    assert "reply.md" in said and "`organizer_apply`" in said
    folder = f"{home}/{run}/groups"
    view = open(f"{folder}/overview.md", encoding="utf-8").read()
    assert all(f"- {p}" in view for p in PATHS), "every path, exactly as the reply must copy it"
    assert "CODE'S PROPOSAL" in view and "GROUP | G1 | set | Unit 1 |" in view and "GROUP | G2 | set | Unit 2 |" in view
    assert "| Systems |" not in view, "Systems holds all of Unit 1: no subgroup repeating it"
    assert "THE QUIZZES: none." in view, "a path's run reads no quizzes"
    assert "THE COURSE'S OUTLINE (from the teacher):\n1. Linear systems. 2. Matrices." in view
    words = open(f"{folder}/instructions.md", encoding="utf-8").read()
    assert words == a.agent_words("bank_organizer") and "GROUP | G1 |" in words
    rg.organizer_brief(run, outline="Week 1: systems", home=home)
    assert "THE COURSE'S OUTLINE (from the teacher):\nWeek 1: systems" in open(f"{folder}/overview.md", encoding="utf-8").read()


def test_the_organizer_sees_the_quizzes_and_in_a_big_set_every_path_in_code_s_proposal(tmp_path, home, monkeypatch):
    run = _run(tmp_path, home, PATHS)
    monkeypatch.setattr(rg, "bank_quizzes", lambda info: [("Week 1", ["Unit 2/q3", "Unit 1/Systems/q1"])])
    monkeypatch.setattr(a, "OVERVIEW_LINES", 2)
    rg.organizer_brief(run, home=home)
    view = open(f"{home}/{run}/groups/overview.md", encoding="utf-8").read()
    assert "GROUP | G1 | sequence | Quiz: Week 1 |\n- Unit 2/q3\n- Unit 1/Systems/q1" in view
    assert "THE QUIZZES (the teacher's own order):\n- Week 1: 2 of the set's questions" in view
    assert all(f"- {p}\n" in view for p in PATHS), "a big set's overview shows titles: the paths are in the proposal"


def test_the_organizer_s_reply_is_kept_and_summed_up(tmp_path, home):
    run = _run(tmp_path, home, PATHS)
    assert rg.load_groups(run, home) == []
    with pytest.raises(a.AnalyzeError, match="No reply"):
        rg.organizer_apply(run, home)
    rg.organizer_brief(run, home=home)
    (tmp_path / "runs" / run / "groups" / "reply.md").write_text(REPLY, encoding="utf-8")
    said = rg.organizer_apply(run, home)
    assert said.startswith("1 group and 1 subgroup saved; 1 question in none: `Unit 2/q3`.")
    assert "The organizer's note: Unit 2 stands alone." in said
    kept = rg.load_groups(run, home)
    assert _same(kept) == _same(rg.read_groups(REPLY, set(PATHS))) and {g.source for g in kept} == {"organizer"}
    stored = json.load(open(f"{home}/{run}/groups.json", encoding="utf-8"))
    assert stored["note"] == "Unit 2 stands alone." and stored["groups"][0]["id"] == "G1"


def test_a_reply_that_doesn_t_read_saves_nothing_and_keeps_the_groups_before(tmp_path, home):
    run = _run(tmp_path, home, PATHS)
    rg.organizer_brief(run, home=home)
    reply = tmp_path / "runs" / run / "groups" / "reply.md"
    reply.write_text(REPLY, encoding="utf-8")
    rg.organizer_apply(run, home)
    before = _same(rg.load_groups(run, home))
    reply.write_text("GROUP | G1 | Systems | x\n- Unit 1/Systems/q9\n", encoding="utf-8")
    said = rg.organizer_apply(run, home)
    assert said.startswith("The bank organizer's reply doesn't read:") and "Unit 1/Systems/q9" in said
    assert _same(rg.load_groups(run, home)) == before


def test_the_person_s_edited_text_is_kept_or_refused_with_what_to_fix(tmp_path, home):
    run = _run(tmp_path, home, PATHS)
    _, info = a._load(run, home)
    text = rg.groups_text(rg.proposed_groups(info))
    said = rg.set_groups_from_text(run, text.replace("GROUP | G2 | set | Unit 2 |", "GROUP | G2 | set | Unit 2 | Read a matrix"), home)
    assert said == "2 groups and 0 subgroups saved; every question is in a group."
    kept = rg.load_groups(run, home)
    assert kept[-1].goal == "Read a matrix" and {g.source for g in kept} == {"person"}
    said = rg.set_groups_from_text(run, "GROUP | G3.1 | Lost | x\n- Unit 2/q3\n", home)
    assert said.startswith("The groups don't read:") and "Nothing was saved." in said
    assert rg.load_groups(run, home) == kept
    assert "Your note: Keep it short." in rg.set_groups_from_text(run, text + "NOTE | Keep it short.\n", home)
    with pytest.raises(a.AnalyzeError, match="no analysis called"):
        rg.set_groups_from_text("nowhere", text, home)



def test_a_group_is_a_sequence_or_a_set_and_the_old_form_reads_as_a_sequence():
    """Michele, 2026-12-01: "not all groups of questions should be sequences"."""
    text = ("GROUP | G1 | sequence | Systems | Solve | a goal with a bar\n- Unit 4/q3\n"
            "GROUP | G2 | set | Left over | Anything\n- Unit 4/q3\n"
            "GROUP | G3 | Old form | no kind\n- Unit 4/q3\n")
    groups = rg.read_groups(text, KNOWN)
    assert [(g.kind, g.title, g.goal) for g in groups] == [
        ("sequence", "Systems", "Solve | a goal with a bar"), ("set", "Left over", "Anything"), ("sequence", "Old form", "no kind")]
    again = rg.read_groups(rg.groups_text(groups), KNOWN)
    assert [(g.id, g.kind, g.paths) for g in again] == [(g.id, g.kind, g.paths) for g in groups]
