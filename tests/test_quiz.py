"""
Quizzes (agents/quiz.py; session 4 of docs/batch_work_plan.md): gitsync's
quiz file in its upstream schema exactly, our Moodle-settings file beside it,
the check (a quiz in, problems out), where quizzes live in each bank layout,
the draft + pull request route, the export (import-safe XML and the steps),
the Concierge's four tools and the web app's three routes. On a real
throwaway git bank, with the stand-in GitHub for pull requests.
"""

import json
import os
import re
import subprocess

import pytest
from fastapi.testclient import TestClient

from agents import quiz as quizzes
from agents.moodle_import_defaults import make_import_safe
from tests.conftest import _git, write_gitsync_question, write_question

# gitsync's own sample, testrepoparent/testrepo_quiz_quiz-1/import-quiz_quiz.json at
# maths/moodle-qbank_gitsync 70a48fc, copied as it is.
UPSTREAM_SAMPLE = r"""{
    "quiz": {
        "name": "Quiz 1",
        "intro": "Quiz intro",
        "introformat": "0",
        "questionsperpage": "0",
        "grade": "100.00000",
        "navmethod": "free"
    },
    "sections": [
        {"firstslot": "1", "heading": "Heading 1", "shufflequestions": 0},
        {"firstslot": "2", "heading": "Heading 2", "shufflequestions": 0}
    ],
    "questions": [
        {"quizfilepath": "\/top\/Quiz-Question.xml", "slot": "1", "page": "1", "requireprevious": 0,
         "maxmark": "1.0000000"}
    ],
    "feedback": [
        {"feedbacktext": "Quiz feedback", "feedbacktextformat": "0", "mingrade": "0.0000000", "maxgrade": "50.000000"}
    ]
}"""


def _xml(name, category_block=False):
    category = ('<question type="category"><category><text>$course$/top/Old</text></category></question>'
                if category_block else "")
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<quiz>{category}<question type="stack"><name><text>{name}</text>'
            f"</name><questiontext format=\"html\"><text>Q</text></questiontext>"
            f"<input><name>ans1</name><type>algebraic</type><tans>x</tans></input>"
            f"<prt><name>prt1</name><node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans>"
            f"<tans>x</tans><trueanswernote>t</trueanswernote><falseanswernote>f</falseanswernote></node></prt>"
            f"</question></quiz>")


BANK_PATHS = ["algebra/q1/q1.xml", "algebra/q2/q2.xml", "algebra/q3/q3.xml", "algebra/linear/q4/q4.xml",
              "geometry/g1/g1.xml"]


def _three(**extra):
    return quizzes.quiz_from_request("Week 3: Linear maps!", [
        {"question": "algebra/q1/q1.xml"}, {"question": "algebra/q2/q2.xml", "maxmark": 2},
        {"category": "algebra", "randomcount": 1},
    ], **extra)


# --- The names and the two files -------------------------------------------------------------


def test_the_file_name_follows_gitsyncs_rule():
    """cli_helper::get_quiz_structure_path: 100 bytes, ASCII lowercase, each run of bad characters one "-"."""
    assert quizzes.quiz_stem("Quiz 1") == "quiz-1"
    assert quizzes.quiz_stem("Week 3: Linear maps!") == "week-3-linear-maps-"
    assert quizzes.quiz_stem("Équations, partie 2") == "Équations,-partie-2"  # PHP's strtolower leaves É
    assert len(quizzes.quiz_stem("a" * 150).encode()) == 100
    assert quizzes.quiz_file_path("quiz-1") == "quizzes/quiz-1/quiz-1_quiz.json"
    assert quizzes.settings_file_path("quiz-1", "gitsync") == "quizzes/quiz-1/quiz-1_quiz_settings.json"
    assert quizzes.draft_branch("quiz-1") == "quiz-edit/quiz-1"  # a plain stem is its own branch name
    assert quizzes.draft_branch("week-3-linear-maps-") == "quiz-edit/week-3-linear-maps-"
    with pytest.raises(ValueError):
        quizzes.quiz_folder("../x")
    with pytest.raises(ValueError):
        quizzes.quizzes_folder("moodle")


def test_every_quiz_has_its_own_draft_branch():
    """C2 (review of 2026-10-22): "Verifica unità 1" and "Verifica unit 1" both became quiz-edit/verifica-unit-1."""
    stems = [quizzes.quiz_stem(name) for name in ("Verifica unità 1", "Verifica unit 1", "Verifica unit, 1",
                                                   "Équations, partie 2", "a" * 90, "a" * 91)]
    branches = [quizzes.draft_branch(stem) for stem in stems]
    assert len(set(branches)) == len(branches)
    assert branches[1] == "quiz-edit/verifica-unit-1"
    for branch in branches:
        assert len(branch) <= len("quiz-edit/") + 80 and re.fullmatch(r"quiz-edit/[a-z0-9_-]+", branch), branch
    assert quizzes.draft_branch(stems[0]) == branches[0], "the same quiz, the same branch"


def test_gitsync_finds_only_the_quiz_file_in_the_folder():
    """importquiztomoodle picks the file matching /.*_quiz\\.json/ (import_quiz.php); the settings file must not match."""
    import re
    pattern = re.compile(r".*_quiz\.json")
    assert pattern.search("week-3_quiz.json")
    assert not pattern.search("week-3_quiz_settings.json")


def test_the_quiz_file_has_gitsyncs_keys_exactly_and_its_value_types():
    content = quizzes.gitsync_file(_three(), "native")
    upstream = json.loads(UPSTREAM_SAMPLE)
    assert list(content) == list(upstream)
    assert sorted(content["quiz"]) == sorted(upstream["quiz"])
    assert sorted(content["sections"][0]) == sorted(upstream["sections"][0])
    for ours, theirs in ((content["quiz"], upstream["quiz"]), (content["sections"][0], upstream["sections"][0])):
        assert {k: type(v) for k, v in ours.items()} == {k: type(v) for k, v in theirs.items()}
    question = content["questions"][0]
    assert question == {"nonquizfilepath": "/questions/algebra/q1/q1.xml", "slot": "1", "page": "1",
                        "requireprevious": 0, "maxmark": "1.0000000"}
    assert {k: type(v) for k, v in question.items() if k != "nonquizfilepath"} == \
        {k: type(v) for k, v in upstream["questions"][0].items() if k != "quizfilepath"}
    assert len(content["questions"]) == 2  # the random pick is not gitsync's: it is in the settings file
    assert quizzes.gitsync_schema_problems(content) == []


def test_the_upstream_sample_reads_and_an_extra_key_is_refused():
    quiz = quizzes.quiz_from_files(UPSTREAM_SAMPLE, None, "import-quiz")
    assert quiz.name == "Quiz 1" and quiz.grade == 100 and quiz.questionsperpage == 0
    assert quiz.questions[0].in_quiz_folder and quiz.questions[0].question == "top/Quiz-Question.xml"
    assert [s.heading for s in quiz.sections] == ["Heading 1", "Heading 2"]
    assert quiz.feedback[0].maxgrade == 50
    assert quiz.settings["preferredbehaviour"] == "deferredfeedback"  # no settings file: Moodle's defaults
    back = quizzes.gitsync_file(quiz)
    assert back["questions"][0]["quizfilepath"] == "/top/Quiz-Question.xml"

    content = json.loads(UPSTREAM_SAMPLE)
    content["quiz"]["preferredbehaviour"] = "adaptive"  # Moodle's web service would refuse this key
    content["questions"][0]["nonquizfilepath"] = "/top/x.xml"
    problems = quizzes.gitsync_schema_problems(content)
    assert any("'quiz' block" in p for p in problems) and any("exactly one of" in p for p in problems)
    with pytest.raises(quizzes.QuizProblems):
        quizzes.quiz_from_files(json.dumps(content), None, "x")


def _saved_back(quiz):
    """What save_quiz makes of read_quiz's output, unchanged: the shape read_quiz shows, through quiz_from_request."""
    request = quizzes.quiz_as_request(quiz)
    return quizzes.quiz_from_request(request.pop("name"), request.pop("slots"), stem=quiz.stem, **request)


def test_read_then_save_keeps_the_text_formats_and_the_quizs_own_questions():
    """C3: introformat and feedbacktextformat went back to 0; a quizfilepath question couldn't be saved back."""
    content = json.loads(UPSTREAM_SAMPLE)
    content["quiz"]["introformat"] = "1"
    content["feedback"][0]["feedbacktextformat"] = "1"
    quiz = quizzes.quiz_from_files(json.dumps(content), None, "import-quiz")
    again = _saved_back(quiz)
    assert quizzes.gitsync_file(again) == quizzes.gitsync_file(quiz)
    assert again.questions[0].in_quiz_folder and again.introformat == 1 and again.feedback[0].feedbacktextformat == 1


def test_everything_read_quiz_shows_is_a_key_save_quiz_takes():
    """The save_quiz schema refuses unknown keys, so a key read_quiz shows but the schema lacks can't be saved back."""
    from agents.concierge import _save_quiz_tool
    schema = _save_quiz_tool({"type": "string"}, {"type": "string"})["input_schema"]["properties"]
    content = json.loads(UPSTREAM_SAMPLE)
    content["quiz"]["introformat"] = "1"
    content["feedback"][0]["feedbacktextformat"] = "1"
    content["questions"][0]["requireprevious"] = 1
    request = quizzes.quiz_as_request(quizzes.quiz_from_files(json.dumps(content), None, "import-quiz"))
    assert set(request) <= set(schema)
    assert set(request["slots"][0]) == {"question", "page", "maxmark", "requireprevious", "in_quiz_folder"}
    assert set(request["slots"][0]) <= set(schema["slots"]["items"]["properties"])
    assert set(request["feedback"][0]) <= set(schema["feedback"]["items"]["properties"])


def test_both_files_round_trip_and_the_settings_use_moodles_names():
    quiz = _three(settings={"preferredbehaviour": "adaptive", "attempts": 3,
                            "reviewrightanswer": {"during": False, "immediately": False}},
                  sections=[{"firstslot": 1, "heading": "Warm-up"}, {"firstslot": 3, "heading": "Random"}],
                  feedback=[{"feedbacktext": "Well done", "mingrade": 5, "maxgrade": 11}])
    settings = quizzes.settings_file(quiz)
    assert settings["preferredbehaviour"] == "adaptive" and settings["attempts"] == 3
    assert settings["reviewrightanswer"] == {"during": False, "immediately": False, "open": True, "closed": True}
    assert settings["reviewoverallfeedback"]["during"] is False  # Moodle's own default
    assert settings["randomslots"] == [{"slot": 3, "page": 3, "maxmark": 1.0, "category": "algebra",
                                        "includesubcategories": False, "randomcount": 1}]
    back = quizzes.quiz_from_files(json.dumps(quizzes.gitsync_file(quiz)), json.dumps(settings), quiz.stem)
    assert back == quiz
    assert quizzes.quiz_from_request(**{k: v for k, v in quizzes.quiz_as_request(back).items()
                                        if k != "slots"}, slots=quizzes.quiz_as_request(back)["slots"]) == quiz


def test_an_unknown_setting_or_slot_field_is_refused_not_ignored():
    with pytest.raises(quizzes.QuizProblems, match="'behaviour' is not a quiz setting"):
        _three(settings={"behaviour": "adaptive"})
    with pytest.raises(quizzes.QuizProblems, match="takes boxes named"):
        _three(settings={"reviewmarks": {"sometimes": True}})
    with pytest.raises(quizzes.QuizProblems, match="either a question or a category"):
        quizzes.quiz_from_request("Q", [{"page": 1}])
    with pytest.raises(quizzes.QuizProblems, match="mark"):
        quizzes.quiz_from_request("Q", [{"question": "a/a.xml", "mark": 2}])


def test_the_code_numbers_the_slots_and_pages_from_questionsperpage():
    quiz = quizzes.quiz_from_request("Q", [{"question": "a/a.xml"}, {"category": "algebra", "randomcount": 3},
                                           {"question": "b/b.xml"}], questionsperpage=2)
    assert [(s.slot, s.page) for s in quiz.slots_in_order()] == [(1, 1), (2, 1), (5, 2)]
    assert quiz.slot_count() == 5
    one_page = quizzes.quiz_from_request("Q", [{"question": "a/a.xml"}, {"question": "b/b.xml"}], questionsperpage=0)
    assert [s.page for s in one_page.slots_in_order()] == [1, 1]


# --- The check: a quiz in, problems out --------------------------------------------------------


def test_a_good_quiz_has_no_problems():
    assert quizzes.quiz_problems(_three(), BANK_PATHS) == []


@pytest.mark.parametrize("change, expected", [
    (lambda q: setattr(q.questions[1], "slot", 4), "No question in slot 2"),
    (lambda q: setattr(q.questions[1], "slot", 1), "Slot 1 is taken twice"),
    (lambda q: setattr(q.questions[1], "page", 5), "pages start at 1 and go up by one"),
    (lambda q: setattr(q.questions[0], "requireprevious", True), "first slot can't require"),
    (lambda q: setattr(q.questions[1], "question", "algebra/nope/nope.xml"), "isn't in the bank"),
    (lambda q: setattr(q.questions[1], "question", "algebra/q1/q1.xml"), "in the quiz twice"),
    (lambda q: setattr(q.sections[0], "firstslot", 2), "first section must start at slot 1"),
    (lambda q: setattr(q.randomslots[0], "category", "nowhere"), "Category 'nowhere' has no question"),
    (lambda q: setattr(q.randomslots[0], "randomcount", 2), "fewer than the 2 random"),
    (lambda q: q.settings.update(preferredbehaviour="adaptivemultipart"), "not a question behaviour"),
    (lambda q: q.settings.update(gradepass=50), "'gradepass' must be between"),
    (lambda q: q.feedback.extend([quizzes.FeedbackBand("a", 0, 6), quizzes.FeedbackBand("b", 5, 11)]), "overlap"),
    (lambda q: setattr(q, "navmethod", "random"), "Navigation must be"),
])
def test_each_problem_is_named_in_plain_words(change, expected):
    quiz = _three()
    change(quiz)
    problems = quizzes.quiz_problems(quiz, BANK_PATHS)
    assert any(expected in p for p in problems), problems


def test_a_random_pick_counts_subcategories_only_when_asked():
    quiz = quizzes.quiz_from_request("Q", [{"category": "algebra", "randomcount": 4}])
    assert any("fewer than the 4" in p for p in quizzes.quiz_problems(quiz, BANK_PATHS))
    quiz.randomslots[0].includesubcategories = True
    assert quizzes.quiz_problems(quiz, BANK_PATHS) == []


# --- Export ---------------------------------------------------------------------------------


def test_the_export_is_one_import_safe_file_with_a_category_per_bank_category():
    quiz = _three()
    xml = {path: _xml(f"Name {path}", category_block=True) for path in BANK_PATHS}
    export = quizzes.build_quiz_export(quiz, xml)
    assert export.xml_filename == "week-3-linear-maps_questions.xml"
    assert make_import_safe(export.xml) == export.xml  # already explicit: never compact
    assert "<falsescore>" in export.xml and "<mustverify>" in export.xml
    assert "$course$/top/Old" not in export.xml  # the files' own category lines are dropped
    assert export.xml.count('type="category"') == 1  # q1, q2 and the random pool (q3) are all in algebra
    assert "<text>$course$/top/Week 3: Linear maps!/algebra</text>" in export.xml
    for path in ("algebra/q1/q1.xml", "algebra/q2/q2.xml", "algebra/q3/q3.xml"):
        assert f"Name {path}" in export.xml
    assert "Name geometry" not in export.xml and "Name algebra/linear" not in export.xml
    # The name comes from the first real question, past a file's own category line.
    assert export.question_names["algebra/q1/q1.xml"] == "Name algebra/q1/q1.xml"


def test_a_quiz_named_with_an_ampersand_exports_a_file_that_parses():
    """C1: the category path went into <text> unescaped, so "Algebra & Geometry" made Moodle's import fail."""
    from xml.etree import ElementTree
    quiz = quizzes.quiz_from_request("Algebra & Geometry <1>", [{"question": "algebra/q1/q1.xml"}])
    export = quizzes.build_quiz_export(quiz, {"algebra/q1/q1.xml": _xml("Q1")})
    ElementTree.fromstring(export.xml.encode("utf-8"))
    assert "<text>$course$/top/Algebra &amp; Geometry &lt;1&gt;/algebra</text>" in export.xml


def test_the_steps_cover_the_settings_and_each_slot_random_ones_too():
    quiz = _three(settings={"preferredbehaviour": "interactive", "attempts": 2, "timelimit": 1800,
                            "reviewcorrectness": {"during": False}})
    export = quizzes.build_quiz_export(quiz, {path: _xml(f"Title {path[-6:]}") for path in BANK_PATHS}, "native")
    steps = export.checklist
    assert "Upload week-3-linear-maps_questions.xml" in steps
    assert "How questions behave: Interactive with multiple tries" in steps
    assert "Attempts allowed: 2" in steps and "Time limit: 30 minute(s)" in steps
    assert "Slot 2 (page 2): Add > from question bank > category \"Week 3: Linear maps!/algebra\" > \"Title q2.xml\". Mark: 2." in steps
    assert "Slot 3 (page 3): Add > a random question > category \"Week 3: Linear maps!/algebra\"" in steps
    assert "'Whether correct' during the attempt is not ticked" in steps
    assert "Nothing here was sent to Moodle" in steps


def test_a_gitsync_banks_steps_warn_about_gitsyncs_own_import():
    steps = quizzes.build_quiz_export(_three(), {p: _xml(p) for p in BANK_PATHS}, "gitsync").checklist
    assert "visible to students at once" in steps and "adds only the fixed questions" in steps


# --- In a bank: the draft and its pull request, in both layouts -------------------------------


def _git(args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _bank_with_questions(bank, layout="native"):
    for path in BANK_PATHS:
        if layout == "native":
            write_question(bank, path, _xml(path))
        else:
            write_gitsync_question(bank, path.replace("/q1/", "/").replace("/q2/", "/").replace("/q3/", "/")
                                   .replace("/q4/", "/").replace("/g1/", "/"), _xml(path))


def _branch_file(bank, branch, path):
    _git(["fetch", "origin"], bank)
    return subprocess.run(["git", "show", f"origin/{branch}:{path}"], cwd=bank, capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout


def test_a_new_quiz_is_a_draft_with_a_pull_request_and_a_change_adds_to_it(bank, standin_github):
    _bank_with_questions(bank)
    quiz = _three()
    saved = quizzes.save_quiz_draft(quiz, bank_root=bank)
    assert saved["branch"] == "quiz-edit/week-3-linear-maps-" and saved["changed"] and saved["number"]
    content = json.loads(_branch_file(bank, saved["branch"], "quizzes/week-3-linear-maps-/week-3-linear-maps-_quiz.json"))
    assert quizzes.gitsync_schema_problems(content) == []
    assert json.loads(_branch_file(bank, saved["branch"],
                                   "quizzes/week-3-linear-maps-/week-3-linear-maps-_quiz_settings.json"))["randomslots"]

    (listed,) = quizzes.list_quizzes(bank_root=bank)
    assert (listed.stem, listed.name, listed.on_main, listed.draft["number"]) == (
        "week-3-linear-maps-", "Week 3: Linear maps!", False, saved["number"])

    with pytest.raises(quizzes.QuizProblems, match="already exists"):
        quizzes.save_quiz_draft(_three(), bank_root=bank)

    changed = _three(settings={"attempts": 1})
    changed.stem = listed.stem
    again = quizzes.save_quiz_draft(changed, bank_root=bank, is_new=False)
    assert again["number"] == saved["number"]  # the same pull request
    read, draft = quizzes.read_quiz(listed.stem, bank_root=bank)
    assert read.settings["attempts"] == 1 and draft["branch"] == saved["branch"]
    assert len([pr for pr in standin_github.prs.values() if pr["state"] == "OPEN"]) == 1


def test_a_draft_branch_holding_another_quiz_is_not_this_quizs_draft(bank, standin_github, monkeypatch):
    """C2: should two stems ever share a branch, a change to one must not land in the other's pull request."""
    _bank_with_questions(bank)
    monkeypatch.setattr(quizzes, "draft_branch", lambda stem: "quiz-edit/shared")
    first = quizzes.save_quiz_draft(_three(), bank_root=bank)
    other = quizzes.quiz_from_request("Other quiz", [{"question": "algebra/q1/q1.xml"}])
    with pytest.raises(quizzes.QuizProblems, match="holds another quiz"):
        quizzes.save_quiz_draft(other, bank_root=bank)
    with pytest.raises(quizzes.QuizNotFound):
        quizzes.read_quiz(other.stem, bank_root=bank)  # not read from the other quiz's draft
    assert len(standin_github.prs) == 1 and first["branch"] == "quiz-edit/shared"


def test_a_quiz_with_problems_writes_nothing(bank, standin_github):
    _bank_with_questions(bank)
    bad = quizzes.quiz_from_request("Bad", [{"question": "algebra/nope/nope.xml"}])
    with pytest.raises(quizzes.QuizProblems, match="isn't in the bank"):
        quizzes.save_quiz_draft(bad, bank_root=bank)
    with pytest.raises(quizzes.QuizProblems, match="no quiz"):
        quizzes.save_quiz_draft(_three(), bank_root=bank, is_new=False)
    assert not standin_github.prs and quizzes.list_quizzes(bank_root=bank) == []


def test_a_gitsync_bank_names_its_questions_as_gitsyncs_manifest_does(bank, standin_github):
    os.makedirs(os.path.join(bank, "top"), exist_ok=True)
    _bank_with_questions(bank, "gitsync")
    quiz = quizzes.quiz_from_request("G", [{"question": "algebra/q1.xml"}, {"category": "geometry", "randomcount": 1}])
    assert quizzes.quiz_problems(quiz, ["algebra/q1.xml"], "gitsync")  # geometry has nothing yet: checked
    saved = quizzes.save_quiz_draft(quiz, bank_root=bank, layout="gitsync")
    content = json.loads(_branch_file(bank, saved["branch"], "quizzes/g/g_quiz.json"))
    assert content["questions"][0]["nonquizfilepath"] == "/top/algebra/q1.xml"
    read, _ = quizzes.read_quiz("g", bank_root=bank, layout="gitsync")
    assert read.questions[0].question == "algebra/q1.xml"
    # The same path in a native bank isn't a question of it.
    with pytest.raises(ValueError, match="/questions/"):
        quizzes.read_quiz("g", bank_root=bank, layout="native")


def test_once_merged_the_quiz_is_in_the_bank_and_exports_from_main(bank, standin_github, tmp_path):
    _bank_with_questions(bank)
    saved = quizzes.save_quiz_draft(_three(), bank_root=bank)
    from agents import question_bank
    question_bank._run(["gh", "pr", "merge", saved["branch"], "--merge"], cwd=bank)  # through the stand-in
    (listed,) = quizzes.list_quizzes(bank_root=bank)
    assert listed.on_main and listed.draft is None
    quiz, draft = quizzes.read_quiz(listed.stem, bank_root=bank)
    export = quizzes.export_quiz(quiz, bank_root=bank)
    xml_path, steps_path = quizzes.write_quiz_export(export, str(tmp_path / "out"))
    assert os.path.basename(xml_path) == "week-3-linear-maps_questions.xml"
    assert "algebra/q3/q3.xml" in open(xml_path, encoding="utf-8").read()
    assert "Slot 3" in open(steps_path, encoding="utf-8").read()


# --- The Concierge's tools ---------------------------------------------------------------------


def _configure(bank, layout="native"):
    import agents.question_banks as question_banks
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Algebra", "path": bank, **({"layout": layout} if layout != "native" else {})}], f)


def test_the_concierge_makes_reads_lists_and_exports_a_quiz(bank, standin_github, tmp_path, monkeypatch):
    from agents import moodle_export
    from agents.concierge import QUIZ_TOOL_NAMES, build_concierge_tools, build_tool_executor
    monkeypatch.setattr(moodle_export, "EXPORT_DIR", str(tmp_path / "exports"))
    _bank_with_questions(bank)
    _configure(bank)

    tools = {t["name"]: t for t in build_concierge_tools()}
    for name in QUIZ_TOOL_NAMES:
        assert tools[name]["input_schema"]["properties"]["bank_name"]["enum"] == ["Algebra"]
    assert "Only when the user asked" in tools["save_quiz"]["description"]
    settings = tools["save_quiz"]["input_schema"]["properties"]["settings"]["properties"]
    assert set(settings) == set(quizzes.SETTINGS_DEFAULTS) | set(quizzes.REVIEW_FIELDS)

    execute, _ = build_tool_executor()
    assert execute("list_quizzes", {"bank_name": "Algebra"}) == "(no quizzes in this bank yet)"
    made = execute("save_quiz", {"bank_name": "Algebra", "name": "Week 3", "slots": [
        {"question": "algebra/q1/q1.xml"}, {"category": "algebra", "randomcount": 2}],
        "settings": {"preferredbehaviour": "adaptive"}})
    assert "is made on the draft quiz-edit/week-3" in made and "github.invalid" in made
    assert "on the user's screen now" in made   # made, and the page stayed where it was (2026-12-28)
    assert "week-3: \"Week 3\" (open draft #" in execute("list_quizzes", {"bank_name": "Algebra"})

    read = execute("read_quiz", {"bank_name": "Algebra", "quiz": "week-3"})
    shape = json.loads(read.split("As save_quiz takes it:\n", 1)[1])
    assert shape["settings"] == {"preferredbehaviour": "adaptive"}
    shape["slots"].append({"question": "algebra/linear/q4/q4.xml", "maxmark": 3})
    changed = execute("save_quiz", {"bank_name": "Algebra", "quiz": "week-3", **shape})
    assert "is changed on the draft" in changed

    refused = execute("save_quiz", {"bank_name": "Algebra", "name": "Bad", "slots": [{"question": "x/x.xml"}]})
    assert refused.startswith("Error:") and "isn't in the bank" in refused

    exported = execute("export_quiz", {"bank_name": "Algebra", "quiz": "week-3"})
    assert "only in its open draft" in exported and "nothing is in Moodle yet" in exported
    assert sorted(os.listdir(tmp_path / "exports")) == ["week-3_moodle_steps.txt", "week-3_questions.xml"]


def test_the_quiz_tools_find_a_quiz_by_any_of_its_names(bank, standin_github, tmp_path, monkeypatch):
    # Live test 2026-10-30: the Concierge passed "differentiation-check.xml" to export_quiz, was told
    # there was no such quiz, and reported a bug that wasn't there (issue #36).
    from agents import moodle_export
    from agents.concierge import build_tool_executor
    monkeypatch.setattr(moodle_export, "EXPORT_DIR", str(tmp_path / "exports"))
    _bank_with_questions(bank)
    _configure(bank)
    execute, _ = build_tool_executor()

    made = execute("save_quiz", {"bank_name": "Algebra", "name": "Week 3", "slots": [{"question": "algebra/q1/q1.xml"}]})
    assert "(file name 'week-3')" in made  # the reply names what the other tools take

    for given in ("week-3.xml", "week-3.md", "Week 3", "week-3_quiz.json", "quizzes/week-3/week-3_quiz_settings.json"):
        assert "only in its open draft" in execute("export_quiz", {"bank_name": "Algebra", "quiz": given}), given
        assert "As save_quiz takes it" in execute("read_quiz", {"bank_name": "Algebra", "quiz": given}), given
    changed = execute("save_quiz", {"bank_name": "Algebra", "quiz": "Week 3", "name": "Week 3",
                                    "slots": [{"question": "algebra/q1/q1.xml", "maxmark": 2}]})
    assert "is changed on the draft" in changed

    missing = execute("export_quiz", {"bank_name": "Algebra", "quiz": "week-4.xml"})
    assert missing.startswith("Error:") and "'week-4'" in missing


def test_wherever_a_quiz_has_random_picks_it_says_moodle_never_repeats_a_question(bank, standin_github, tmp_path,
                                                                                 monkeypatch):
    # Live tests 2026-10-30: twice the Concierge told the person a random pick could repeat a fixed
    # question. Moodle 4.5's code says it never does; the tools' results now say so.
    from agents import moodle_export
    from agents.concierge import build_tool_executor
    monkeypatch.setattr(moodle_export, "EXPORT_DIR", str(tmp_path / "exports"))
    _bank_with_questions(bank)
    _configure(bank)
    execute, _ = build_tool_executor()
    never = quizzes.RANDOM_PICKS_NEVER_REPEAT

    fixed_only = execute("save_quiz", {"bank_name": "Algebra", "name": "Fixed", "slots": [{"question": "algebra/q1/q1.xml"}]})
    assert never not in fixed_only and never not in execute("read_quiz", {"bank_name": "Algebra", "quiz": "fixed"})

    made = execute("save_quiz", {"bank_name": "Algebra", "name": "Mixed", "slots": [
        {"question": "algebra/q1/q1.xml"}, {"category": "algebra", "randomcount": 2}]})
    assert never in made and never in execute("read_quiz", {"bank_name": "Algebra", "quiz": "mixed"})
    execute("export_quiz", {"bank_name": "Algebra", "quiz": "mixed"})
    assert never in (tmp_path / "exports" / "mixed_moodle_steps.txt").read_text(encoding="utf-8")


def test_the_quiz_editor_makes_and_changes_a_quiz_through_its_draft(bank, standin_github):
    # The editing screen (pages/QuizEditor.tsx): the same checks and the same draft as save_quiz.
    from tests.test_webapp_server import FakeBrowser
    from webapp.server.app import create_app
    from webapp.server.run_host import InProcessRunHost

    _bank_with_questions(bank)
    client = TestClient(create_app(host=InProcessRunHost(pipeline=lambda: None), new_browser=FakeBrowser,
                                   bank_root=lambda name: bank))

    form = client.get("/api/banks/Bank/quiz-form").json()
    assert form["behaviours"]["interactive"] == "Interactive with multiple tries"
    assert form["grade_methods"]["1"] == "Highest grade"
    assert form["defaults"]["preferredbehaviour"] == "deferredfeedback"
    assert form["defaults"]["reviewoverallfeedback"]["during"] is False  # Moodle's own default

    new = {"name": "Week 4", "intro": "", "grade": 10, "navmethod": "free", "questionsperpage": 1,
           "slots": [{"question": "algebra/q1/q1.xml", "maxmark": 2, "page": 1},
                     {"category": "algebra", "randomcount": 2, "maxmark": 1, "page": 2}],
           "sections": [{"firstslot": 1, "heading": "Warm-up", "shufflequestions": False},
                        {"firstslot": 2, "heading": "Random", "shufflequestions": False}],
           "feedback": [], "settings": {**form["defaults"], "attempts": 2}}
    made = client.post("/api/banks/Bank/quizzes", json=new)
    assert made.status_code == 200, made.text
    assert made.json()["stem"] == "week-4" and made.json()["changed"] and made.json()["number"]

    # The editor opens it in the shape it saves, every setting filled in, each question with its title.
    edit = client.get("/api/banks/Bank/quizzes/week-4").json()["edit"]
    assert edit["settings"]["attempts"] == 2 and "reviewmarks" in edit["settings"]
    assert "title" in edit["slots"][0] and edit["slots"][1]["randomcount"] == 2
    assert [s["heading"] for s in edit["sections"]] == ["Warm-up", "Random"]

    # A change: renamed, interactive; it goes on the same draft, the file name kept.
    edit.update(name="Week 4 (revised)", settings={**edit["settings"], "preferredbehaviour": "interactive"})
    changed = client.put("/api/banks/Bank/quizzes/week-4", json=edit)
    assert changed.status_code == 200, changed.text
    assert changed.json()["stem"] == "week-4" and changed.json()["number"] == made.json()["number"]
    shown = client.get("/api/banks/Bank/quizzes/week-4").json()
    assert shown["name"] == "Week 4 (revised)" and shown["edit"]["settings"]["preferredbehaviour"] == "interactive"

    # The same again: nothing changed, said so.
    assert client.put("/api/banks/Bank/quizzes/week-4", json=shown["edit"]).json()["changed"] is False

    # Problems come back as a list the page shows; a second quiz of the same file name is refused.
    bad = client.post("/api/banks/Bank/quizzes", json={**new, "name": "Other", "slots": [{"question": "nope/x.xml"}]})
    assert bad.status_code == 422 and bad.json()["detail"]["problems"]
    assert any("isn't in the bank" in p for p in bad.json()["detail"]["problems"])
    again = client.post("/api/banks/Bank/quizzes", json=new)
    assert again.status_code == 422 and "already exists" in " ".join(again.json()["detail"]["problems"])


def test_the_status_line_names_each_quiz_tool():
    from agents.concierge import QUIZ_TOOL_NAMES
    from agents.run_status import _TOOL_DOINGS
    assert all(name in _TOOL_DOINGS for name in QUIZ_TOOL_NAMES)


def test_the_agent_hears_which_quiz_is_on_screen():
    from agents.app_service import screen_note, screen_seen
    from webapp.server.conversations import SCREEN_PAGES
    assert {"quizzes", "quiz"} <= set(SCREEN_PAGES)
    assert "the quiz 'week-3' in bank 'Algebra'" in screen_note({"page": "quiz", "bank_name": "Algebra",
                                                                  "relative_path": "week-3"})
    assert screen_seen({"page": "quizzes", "bank_name": "Algebra"}) == "Quizzes in Algebra"


# --- The web app ---------------------------------------------------------------------------------


def test_the_web_app_lists_shows_and_exports_a_quiz(tmp_path, bank, standin_github, monkeypatch):
    from tests.test_webapp_server import FakeBrowser
    from webapp.server.app import create_app
    from webapp.server.run_host import InProcessRunHost

    _bank_with_questions(bank)
    quizzes.save_quiz_draft(_three(settings={"attempts": 2}), bank_root=bank)
    client = TestClient(create_app(host=InProcessRunHost(pipeline=lambda: None), new_browser=FakeBrowser,
                                   bank_root=lambda name: bank))

    (listed,) = client.get("/api/banks/Bank/quizzes").json()["quizzes"]
    assert listed["stem"] == "week-3-linear-maps-" and listed["draft"]["number"]

    shown = client.get("/api/banks/Bank/quizzes/week-3-linear-maps-").json()
    assert shown["name"] == "Week 3: Linear maps!" and shown["problems"] == []
    assert [s["kind"] for s in shown["slots"]] == ["question", "question", "random"]
    assert shown["slots"][1]["maxmark"] == 2
    assert {"label": "Attempts allowed", "value": "2"} in shown["settings"]
    assert shown["files"][0] == "quizzes/week-3-linear-maps-/week-3-linear-maps-_quiz.json"

    xml = client.get("/api/banks/Bank/quizzes/week-3-linear-maps-/export", params={"part": "xml"})
    assert xml.status_code == 200 and 'filename="week-3-linear-maps_questions.xml"' in xml.headers["content-disposition"]
    assert make_import_safe(xml.text) == xml.text
    assert "<text>2026062900</text>" in xml.text   # the STACK they were tried on (tests/test_moodle_export.py)
    # The bank's settings (agents/bank_settings.py) ride on every download for Moodle: these small
    # questions have nowhere the stamp goes (tests/test_bank_settings.py), so what is checked is that
    # the file handed over is this bank's settings applied to the export (read, not saved: a commit
    # to main here would leave the clone behind for the rest of the test).
    from agents import bank_settings
    wanted = {"stack_version": "2026010500", "feedback_placement": "end"}
    monkeypatch.setattr(bank_settings, "settings_for", lambda root: wanted if root == bank else bank_settings.DEFAULTS)
    applied = []
    real_apply = bank_settings.apply
    monkeypatch.setattr(bank_settings, "apply", lambda xml, settings: applied.append(settings) or real_apply(xml, settings))
    client.get("/api/banks/Bank/quizzes/week-3-linear-maps-/export", params={"part": "xml"})
    assert applied == [wanted]
    steps = client.get("/api/banks/Bank/quizzes/week-3-linear-maps-/export", params={"part": "steps"})
    assert "Attempts allowed: 2" in steps.text

    assert client.get("/api/banks/Bank/quizzes/nope").status_code == 404
    assert client.get("/api/banks/Bank/quizzes/week-3-linear-maps-/export", params={"part": "pdf"}).status_code == 422

    # Only in a draft so far; once the bank has it, a draft on it holds changes (the quiz page says
    # which: "Draft · not in your bank yet" against "Changes in a draft", S5 of the UI restructure).
    assert shown["on_main"] is False
    _git(["fetch", "origin"], cwd=bank)
    _git(["merge", "--no-ff", "-m", "Add the quiz", f"origin/{listed['draft']['branch']}"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)
    assert client.get("/api/banks/Bank/quizzes/week-3-linear-maps-").json()["on_main"] is True
