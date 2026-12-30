"""
Moving and deleting a bank's questions by hand (agents/bank_admin.py and
webapp/server/bank_admin_routes.py, 2026-10-23). Real git banks with a local
origin; GitHub is the stand-in's (pull requests in memory, merges as real
merge commits), so nothing reaches the network.
"""
import json
import os
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agents import bank_admin, editor_store, question_bank, question_banks, quiz
from tests.conftest import write_gitsync_question, write_question
from tests.test_webapp_server import all_api_routes
from webapp.server.standin import create_standin_app

XML = '<?xml version="1.0" encoding="UTF-8"?>\n<quiz><question type="stack"><name><text>{}</text></name></question></quiz>\n'
EXPAND = "algebra/expand/expand.xml"
SOLVE = "algebra/solve/solve.xml"


def _git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout


def _on_main(bank, folder="questions"):
    _git(["fetch", "origin"], cwd=bank)
    return set(_git(["ls-tree", "-r", "--name-only", "origin/main", "--", folder], cwd=bank).splitlines())   # one path a line: a category can hold spaces


def _native(bank):
    """Two folder-per-question questions (one with its plan next to it) and an older flat one with its log."""
    write_question(bank, EXPAND, XML.format("Expand"))
    write_question(bank, "algebra/expand/expand_description.md", "GOAL: expand.\n")
    write_question(bank, SOLVE, XML.format("Solve"))
    write_question(bank, "old/flat.xml", XML.format("Flat"))
    write_question(bank, "old/flat.md", "log\n")


def _quiz(bank, name, fixed=(), random=None):
    """A quiz on main: `fixed` question paths, `random` (category, count) picks."""
    one = quiz.Quiz(name=name, questions=[quiz.QuizQuestion(question=p, slot=i + 1) for i, p in enumerate(fixed)])
    if random:
        one.randomslots = [quiz.RandomSlot(slot=len(fixed) + 1, category=random[0], randomcount=random[1])]
    for path, content in ((quiz.quiz_file_path(one.stem), quiz.gitsync_file(one)),
                          (quiz.settings_file_path(one.stem), quiz.settings_file(one))):
        full = os.path.join(bank, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(json.dumps(content))
    _git(["add", "."], cwd=bank)
    _git(["commit", "-m", f"quiz {name}"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)


# --- moving -----------------------------------------------------------------------------------


def test_a_move_takes_the_whole_question_folder_in_one_merged_pull_request(bank, standin_github):
    _native(bank)
    done = bank_admin.apply_change(bank, "native", "move", [EXPAND, SOLVE], "Algebra / Linear ")
    assert done["merged"] and done["url"] and done["branch"].startswith("bank-edit/")
    assert done["moved"] == {EXPAND: "Algebra/Linear/expand/expand.xml", SOLVE: "Algebra/Linear/solve/solve.xml"}
    files = _on_main(bank)
    assert {"questions/Algebra/Linear/expand/expand.xml", "questions/Algebra/Linear/expand/expand_description.md",
            "questions/Algebra/Linear/solve/solve.xml"} <= files
    assert not any(f.startswith("questions/algebra/") for f in files)
    standin_github.answer(["pr", "list", "--state", "open", "--json", "headRefName"], bank, question_bank._run)  # GitHub notices the push
    prs = [pr for pr in standin_github.prs.values() if pr["headRefName"] == done["branch"]]
    assert len(prs) == 1 and prs[0]["state"] == "MERGED"     # one change, one pull request
    assert "Move 2 questions to Algebra / Linear" == prs[0]["title"]


def test_a_flat_question_moves_with_its_companion_files(bank, standin_github):
    _native(bank)
    bank_admin.apply_change(bank, "native", "move", ["old/flat.xml"], "new")
    files = _on_main(bank)
    assert {"questions/new/flat.xml", "questions/new/flat.md"} <= files
    assert "questions/old/flat.xml" not in files


def test_a_move_into_a_category_with_spaces_works(bank, standin_github):
    """Michele, 2026-12-04: category names can hold spaces, as the folders of banks imported from Moodle do."""
    _native(bank)
    done = bank_admin.apply_change(bank, "native", "move", [EXPAND], "algebra / linear equations")
    assert done["merged"] and done["moved"] == {EXPAND: "algebra/linear equations/expand/expand.xml"}
    assert "questions/algebra/linear equations/expand/expand.xml" in _on_main(bank)
    change = bank_admin.check_change(bank, "native", "move", [SOLVE], "linear: equations")
    assert "isn't a valid category name" in " ".join(change.refusals)


def test_a_move_to_the_top_keeps_the_question_folder(bank, standin_github):
    _native(bank)
    change = bank_admin.check_change(bank, "native", "move", [EXPAND], "")
    assert change.moves == [("questions/algebra/expand", "questions/expand")] and not change.refusals


@pytest.mark.parametrize("category, refused", [
    ("algebra", "already in algebra"),
    ("../elsewhere", "can't be used"),
])
def test_a_move_nowhere_new_or_outside_the_bank_is_refused(bank, category, refused):
    _native(bank)
    change = bank_admin.check_change(bank, "native", "move", [EXPAND], category)
    assert refused in " ".join(change.refusals)


def test_a_move_onto_a_question_with_the_same_name_is_refused(bank):
    _native(bank)
    write_question(bank, "geometry/expand/expand.xml", XML.format("Another expand"))
    change = bank_admin.check_change(bank, "native", "move", [EXPAND], "geometry")
    assert "already a question called 'expand' in geometry" in " ".join(change.refusals)


def test_a_question_with_an_open_draft_or_not_in_the_bank_is_refused(bank):
    _native(bank)
    change = bank_admin.check_change(bank, "native", "delete", [EXPAND, "nowhere/x/x.xml"],
                                     held={EXPAND: ["question-edit/expand"]})
    words = " ".join(change.refusals)
    assert "'expand' has a draft" in words and "'x' isn't in the bank" in words
    with pytest.raises(ValueError):
        bank_admin.apply_change(bank, "native", "delete", [EXPAND], held={EXPAND: ["question-edit/expand"]})


def test_a_question_a_quiz_uses_is_refused_naming_the_quiz(bank):
    _native(bank)
    _quiz(bank, "Weekly test", fixed=[EXPAND])
    for action in ("move", "delete"):
        change = bank_admin.check_change(bank, "native", action, [EXPAND], "geometry")
        assert "The quiz 'Weekly test' uses 'expand'" in " ".join(change.refusals)


def test_a_change_leaving_a_random_pick_short_is_refused(bank):
    _native(bank)
    _quiz(bank, "Random algebra", random=("algebra", 2))
    assert not bank_admin.check_change(bank, "native", "move", ["old/flat.xml"], "algebra").refusals
    change = bank_admin.check_change(bank, "native", "move", [SOLVE], "geometry")
    assert "The quiz 'Random algebra' would no longer work" in " ".join(change.refusals)


def _branch_with(bank, branch, files, when=None):
    """Push `branch` from main with `files` ({path: text}) changed; `when` dates its commit (an ISO date)."""
    _git(["checkout", "-q", "-b", branch, "origin/main"], cwd=bank)
    for path, text in files.items():
        full = os.path.join(bank, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
    _git(["add", "."], cwd=bank)
    env = {**os.environ, **({"GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when} if when else {})}
    subprocess.run(["git", "commit", "-q", "-m", f"on {branch}"], cwd=bank, check=True, env=env)
    _git(["push", "-q", "origin", branch], cwd=bank)
    _git(["checkout", "-q", "main"], cwd=bank)


def test_a_question_an_open_quiz_draft_uses_is_refused_naming_the_draft(bank):
    """Issue #33: a quiz draft not in the bank yet would break when merged, just the same."""
    _native(bank)
    one = quiz.Quiz(name="Midterm", questions=[quiz.QuizQuestion(question=EXPAND, slot=1)])
    branch = quiz.draft_branch(one.stem)
    _branch_with(bank, branch, {quiz.quiz_file_path(one.stem): json.dumps(quiz.gitsync_file(one)),
                                quiz.settings_file_path(one.stem): json.dumps(quiz.settings_file(one))})
    drafts = {branch: {"number": 7, "url": "", "branch": branch}}
    for action in ("move", "delete"):
        change = bank_admin.check_change(bank, "native", action, [EXPAND], "geometry", quiz_drafts=drafts)
        assert "The quiz draft 'Midterm' (not in the bank yet) uses 'expand'" in " ".join(change.refusals)
    # Its pull request closed: no longer a draft, nothing refused.
    assert not bank_admin.check_change(bank, "native", "delete", [EXPAND], quiz_drafts={}).refusals


def test_a_draft_just_started_counts_as_in_progress_an_old_one_without_a_pull_request_not(bank, monkeypatch):
    """Issue #33: a question-edit/ branch pushed under 30 minutes ago may not have its pull request yet."""
    _native(bank)
    monkeypatch.setattr(quiz, "open_quiz_drafts", lambda root: {"quiz-edit/x": {"number": 1}})
    _branch_with(bank, "question-edit/young", {"questions/algebra/expand/expand_description.md": "GOAL: new.\n"})
    _branch_with(bank, "question-edit/old", {"questions/algebra/solve/solve_description.md": "GOAL: old.\n"},
                 when="2020-01-01T10:00:00")
    held, quiz_drafts = bank_admin.in_progress(bank, "native", {})
    assert held == {EXPAND: ["question-edit/young"]}
    assert quiz_drafts == {"quiz-edit/x": {"number": 1}}
    # A branch the open pull requests already name is not listed twice.
    held, _ = bank_admin.in_progress(bank, "native", {EXPAND: ["question-edit/young"]})
    assert held == {EXPAND: ["question-edit/young"]}
    assert "has a draft" in " ".join(bank_admin.check_change(bank, "native", "delete", [EXPAND], held=held).refusals)


def test_a_gitsync_bank_refuses_a_move_but_deletes_with_a_note(bank, standin_github):
    write_gitsync_question(bank, "Geometry/area.xml", XML.format("Area"))
    write_gitsync_question(bank, "Geometry/area.plan.md", "GOAL\n")
    moved = bank_admin.check_change(bank, "gitsync", "move", ["Geometry/area.xml"], "Elsewhere")
    assert moved.refusals == [bank_admin.GITSYNC_MOVE_REFUSAL]
    deleting = bank_admin.check_change(bank, "gitsync", "delete", ["Geometry/area.xml"])
    assert not deleting.refusals and deleting.notes == [bank_admin.GITSYNC_DELETE_NOTE]
    assert deleting.deletes == ["top/Geometry/area.xml", "top/Geometry/area.plan.md"]
    assert bank_admin.apply_change(bank, "gitsync", "delete", ["Geometry/area.xml"])["merged"]
    assert not {"top/Geometry/area.xml", "top/Geometry/area.plan.md"} & _on_main(bank, "top")


def test_deleting_removes_the_whole_question_folder(bank, standin_github):
    _native(bank)
    bank_admin.apply_change(bank, "native", "delete", [EXPAND])
    assert not any(f.startswith("questions/algebra/expand/") for f in _on_main(bank))


def _marked(bank, path):
    """A review mark on main for `path` (agents/question_review.py, #28), as Add to bank leaves one."""
    from agents.question_review import mark_path, mark_text, new_mark
    full = os.path.join(bank, *mark_path(path).split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(mark_text(new_mark(XML.format("Expand"), ["person"])))
    _git(["add", "."], cwd=bank)
    _git(["commit", "-m", f"mark {path}"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)


def test_a_moved_question_keeps_its_review_mark(bank, standin_github):
    # 2026-11-11: a moved question read "Never reviewed", its mark left behind under the old path.
    _native(bank)
    _marked(bank, EXPAND)
    bank_admin.apply_change(bank, "native", "move", [EXPAND, SOLVE], "Algebra / Linear")
    assert _on_main(bank, "reviews") == {"reviews/Algebra/Linear/expand/expand.xml.json"}   # SOLVE had none


def test_a_deleted_question_takes_its_review_mark_with_it(bank, standin_github):
    _native(bank)
    _marked(bank, EXPAND)
    bank_admin.apply_change(bank, "native", "delete", [EXPAND])
    assert _on_main(bank, "reviews") == set()


def _shared(bank, path):
    """A Community question's mark on main (agents/question_sharing.py)."""
    from agents.question_sharing import mark_path, mark_text
    full = os.path.join(bank, *mark_path(path).split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(mark_text())
    _git(["add", "."], cwd=bank)
    _git(["commit", "-m", f"share {path}"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)


def test_a_moved_community_question_stays_one_and_a_deleted_one_leaves_no_mark(bank, standin_github):
    _native(bank)
    _shared(bank, EXPAND)
    _shared(bank, SOLVE)
    bank_admin.apply_change(bank, "native", "move", [EXPAND], "Algebra / Linear")
    bank_admin.apply_change(bank, "native", "delete", [SOLVE])
    assert _on_main(bank, "sharing") == {"sharing/Algebra/Linear/expand/expand.xml.json"}


def test_a_merge_github_refuses_leaves_the_pull_request_open(bank, standin_github, monkeypatch):
    _native(bank)

    def refuse(*args, **kwargs):
        raise RuntimeError("Pull Request is not mergeable")
    monkeypatch.setattr(question_bank, "merge_branch_to_main", refuse)
    done = bank_admin.apply_change(bank, "native", "delete", [EXPAND])
    assert not done["merged"] and "waits In progress" in done["problem"]
    assert standin_github.prs[next(k for k in standin_github.prs if k[1] == done["branch"])]["state"] == "OPEN"
    assert "questions/algebra/expand/expand.xml" in _on_main(bank)


def test_a_deleted_question_comes_back_as_it_was(bank, standin_github):
    """2026-12-30: a tester deleted one, asked for it back, and was sent to somebody who knows Git."""
    _native(bank)
    _shared(bank, EXPAND)
    before = _on_main(bank), _on_main(bank, "sharing")
    bank_admin.apply_change(bank, "native", "move", [SOLVE], "Linear")   # moved, not deleted
    bank_admin.apply_change(bank, "native", "delete", [EXPAND])
    gone = bank_admin.deleted_questions(bank, "native")
    assert [(one["path"], one["category"]) for one in gone] == [(EXPAND, "algebra")]
    assert bank_admin.apply_change(bank, "native", "restore", [EXPAND])["merged"]
    now = _on_main(bank)
    assert "questions/algebra/expand/expand_description.md" in now and now >= {f for f in before[0] if "solve" not in f}
    assert _on_main(bank, "sharing") == before[1] and bank_admin.deleted_questions(bank, "native") == []
    with pytest.raises(ValueError, match="in the bank already"):
        bank_admin.apply_change(bank, "native", "restore", [EXPAND])


def test_tags_go_on_and_off_several_questions_at_once(bank, standin_github):
    _native(bank)
    bank_admin.apply_change(bank, "native", "tag", [EXPAND, SOLVE], add_tags=["exam, easy"])
    done = bank_admin.apply_change(bank, "native", "tag", [EXPAND], add_tags=["2027"], remove_tags=["easy"])
    assert done["merged"]
    def tags(path):
        return bank_admin.details_of(_git(["show", f"origin/main:questions/{path}"], cwd=bank))[bank_admin.TAGS]
    assert (tags(EXPAND), tags(SOLVE)) == ("exam, 2027", "exam, easy")
    with pytest.raises(ValueError, match="already"):
        bank_admin.apply_change(bank, "native", "tag", [SOLVE], add_tags=["exam"])
    with pytest.raises(ValueError, match="Write a tag"):
        bank_admin.apply_change(bank, "native", "tag", [SOLVE])
    with pytest.raises(ValueError, match="put its old tags back"):
        bank_admin.apply_change(bank, "native", "tag", [SOLVE], add_tags=["x"], held={SOLVE: ["question-edit/solve"]})


def test_a_question_gets_a_new_name_and_nothing_else_changes(bank, standin_github):
    """From its menu it opened the whole editor, whose button waited for Enter (two testers, 2026-12-30)."""
    _native(bank)
    read = lambda: _git(["show", f"origin/main:questions/{EXPAND}"], cwd=bank)
    before = read()
    assert bank_admin.apply_change(bank, "native", "rename", [EXPAND], title=" Open  the brackets ")["merged"]
    changed = [(a, b) for a, b in zip(before.splitlines(), read().splitlines(), strict=True) if a != b]
    assert len(changed) == 1 and "Open the brackets" in changed[0][1]
    for wrong, title in (("already", "Open the brackets"), ("Write its new name", " ")):
        with pytest.raises(ValueError, match=wrong):
            bank_admin.apply_change(bank, "native", "rename", [EXPAND], title=title)


# --- the routes -------------------------------------------------------------------------------


@pytest.fixture
def standin(tmp_path, monkeypatch):
    """The stand-in server, with the globals it changes put back after the test."""
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    monkeypatch.setattr(question_banks, "_config_path", question_banks._config_path)
    monkeypatch.setenv("QUESTION_BANK_ROOT", str(tmp_path / "unused"))
    folder = tmp_path / "standin"
    folder.mkdir()
    client = TestClient(create_standin_app(str(folder)), client=("127.0.0.1", 50000))
    return SimpleNamespace(client=client, app=client.app)


def test_the_routes_ask_read_to_check_and_write_to_apply(standin):
    checks = {r.path: [d.call.permission_check for d in r.dependant.dependencies if hasattr(d.call, "permission_check")]
              for r in all_api_routes(standin.app) if "/manage/" in r.path}
    assert checks == {"/api/banks/{bank_name}/manage/check": [("bank.read", "bank")],
                      "/api/banks/{bank_name}/manage/apply": [("bank.write", "bank")],
                      "/api/banks/{bank_name}/manage/deleted": [("bank.read", "bank")]}


def test_moving_from_the_page_lands_in_the_new_category(standin):
    path = "algebra/expand_a_square/expand_a_square.xml"
    body = {"action": "move", "paths": [path], "category": "Algebra / Squares"}
    checked = standin.client.post("/api/banks/Stand-in bank/manage/check", json=body)
    assert checked.status_code == 200 and checked.json()["refusals"] == []
    done = standin.client.post("/api/banks/Stand-in bank/manage/apply", json=body)
    assert done.status_code == 200 and done.json()["merged"], done.text
    listed = standin.client.get("/api/banks/Stand-in bank/questions").json()["questions"]
    moved = [q for q in listed if q["path"].endswith("/expand_a_square.xml")]
    assert [q["category"] for q in moved] == ["Algebra / Squares"]


def test_a_refused_change_is_409_with_the_reason(standin):
    body = {"action": "move", "paths": ["Geometry/area_of_a_square.xml"], "category": "Shapes"}
    checked = standin.client.post("/api/banks/Stand-in gitsync bank/manage/check", json=body).json()
    assert checked["refusals"] == [bank_admin.GITSYNC_MOVE_REFUSAL]
    done = standin.client.post("/api/banks/Stand-in gitsync bank/manage/apply", json=body)
    assert done.status_code == 409 and "linked to Moodle through gitsync" in done.json()["detail"]
