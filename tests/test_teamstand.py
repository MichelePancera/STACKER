"""
The team stand-in (webapp/server/teamstand.py, 2026-10-31): several servers, one per
person, on one fake GitHub kept in a shared file, and banks whose origins live in the
team folder. No model, no STACK-API, no network: git runs for real on tmp_path.
"""

import json
import os
import subprocess
import sys
import threading
import time

import pytest

from agents import question_bank
from agents.agent_settings import XAI_ONLY, recommended_for_keys
from webapp.server import teamstand
from webapp.server.teamstand import TeamStandRefused

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUM_QUESTION = "questions/algebra/sum_of_two_integers/sum_of_two_integers.xml"


def _git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout.strip()


@pytest.fixture(scope="module")
def _made_team(tmp_path_factory):
    """One team (ana, ben) with its origins built, made once for the module: building the banks takes a few seconds."""
    team = str(tmp_path_factory.mktemp("team-template") / "team")
    teamstand.open_team(team, ["ana", "ben"])
    return team


@pytest.fixture
def team(tmp_path, _made_team):
    """A team of its own for each test (a copy of the one made above), with ana's and ben's clones and GitHubs."""
    import shutil
    folder = str(tmp_path / "team")
    shutil.copytree(_made_team, folder)
    record = teamstand.open_team(folder)
    people = {}
    for login in ("ana", "ben"):
        banks = teamstand.join_team(folder, record, login)
        people[login] = (teamstand.team_github(folder, record, login), banks[0]["path"])
    return folder, record, people


def _gh(person, *args):
    github, clone = person
    return github.answer(list(args), clone, question_bank._run)


# --- One GitHub, seen by everyone ----------------------------------------------------------------


def test_an_issue_made_on_one_server_shows_on_the_other_each_as_its_own_person(team):
    _, _, people = team
    ana, ben = people["ana"], people["ben"]
    _gh(ana, "issue", "create", "--title", "Six questions on derivatives", "--body", "Two with a graph.")

    listed = json.loads(_gh(ben, "issue", "list", "--json", "number,title,author,assignees"))
    assert [(i["title"], i["author"]["login"]) for i in listed] == [("Six questions on derivatives", "ana")]
    assert (_gh(ana, "api", "user"), _gh(ben, "api", "user")) == ("ana\n", "ben\n")
    # Who a request can be assigned to: the team, and nobody else.
    assert _gh(ben, "api", "repos/{owner}/{repo}/assignees", "--jq", ".[].login") == "ana\nben\n"


def test_an_assignment_by_one_shows_for_the_other_and_me_is_whoever_asks(team):
    _, _, people = team
    ana, ben = people["ana"], people["ben"]
    _gh(ana, "issue", "create", "--title", "Split the derivatives", "--body", "")
    number = json.loads(_gh(ana, "issue", "list", "--json", "number"))[0]["number"]

    _gh(ana, "issue", "edit", str(number), "--add-assignee", "ben")
    _gh(ben, "issue", "edit", str(number), "--add-assignee", "@me")    # "@me" is ben on ben's server
    _gh(ben, "issue", "comment", str(number), "--body", "I'll take the graphs.")
    seen_by_ana = json.loads(_gh(ana, "issue", "view", str(number), "--json", "assignees,comments"))
    assert seen_by_ana["assignees"] == [{"login": "ben"}]
    assert [(c["author"]["login"], c["body"]) for c in seen_by_ana["comments"]] == [("ben", "I'll take the graphs.")]
    with pytest.raises(RuntimeError, match="not found"):
        _gh(ana, "issue", "edit", str(number), "--add-assignee", "anna-standin")   # not on this team


def test_a_draft_merged_by_one_is_merged_for_the_other_and_lands_in_the_shared_origin(team):
    folder, record, people = team
    ana, ben = people["ana"], people["ben"]
    ana_clone, ben_clone = ana[1], ben[1]
    _git(["checkout", "-b", "question-edit/derivative-of-a-cubic"], ana_clone)
    path = "questions/calculus/derivatives/derivative_of_a_cubic.xml"
    os.makedirs(os.path.join(ana_clone, os.path.dirname(path)), exist_ok=True)
    with open(os.path.join(ana_clone, path), "w", encoding="utf-8") as f:
        f.write("<quiz/>\n")
    _git(["add", "."], ana_clone)
    _git(["commit", "-m", "A cubic"], ana_clone)
    _git(["push", "-u", "origin", "question-edit/derivative-of-a-cubic"], ana_clone)
    _gh(ana, "pr", "create", "--head", "question-edit/derivative-of-a-cubic", "--title", "New question", "--body", "")

    drafts = json.loads(_gh(ben, "pr", "list", "--json", "headRefName,author"))
    assert drafts == [{"headRefName": "question-edit/derivative-of-a-cubic", "author": {"login": "ana"}}]
    _gh(ben, "pr", "merge", "question-edit/derivative-of-a-cubic", "--merge")

    assert json.loads(_gh(ana, "pr", "view", "question-edit/derivative-of-a-cubic", "--json", "state")) == \
        {"state": "MERGED"}
    origin = teamstand.origin_path(folder, record["banks"][0])
    assert _git(["log", "-1", "--format=%s", "main"], origin).startswith("Merge pull request #")
    assert _git(["show", f"main:{path}"], origin) == "<quiz/>"
    # Ana's commit is signed with her login; ben's clone has fetched the merge.
    assert _git(["log", "-1", "--format=%an", "main^2"], origin) == "ana"
    assert _git(["rev-parse", "origin/main"], ben_clone) == _git(["rev-parse", "main"], origin)


# --- The lock holds -----------------------------------------------------------------------------


def _fast_github(folder, login):
    """A team GitHub and a `real` that answers the origin without running git, so writers race as hard as they can."""
    github = teamstand.StandinGitHub(folder, shared_file=os.path.join(folder, teamstand.GITHUB_FILE), me=login,
                                     people=("ana", "ben"))
    origin = os.path.join(folder, "origins", "department.git")
    return github, lambda args, cwd: origin


def test_two_writers_in_one_process_lose_no_update(tmp_path):
    folder = str(tmp_path)
    made = {}

    def write(login):
        github, real = _fast_github(folder, login)
        for i in range(25):
            github.answer(["issue", "create", "--title", f"{login} {i}", "--body", ""], folder, real)
        made[login] = 25

    writers = [threading.Thread(target=write, args=(login,)) for login in ("ana", "ben")]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join()

    reader, real = _fast_github(folder, "ana")
    issues = json.loads(reader.answer(["issue", "list", "--json", "number,title"], folder, real))
    assert sorted(i["number"] for i in issues) == list(range(1, 51))
    assert len({i["title"] for i in issues}) == 50


_WRITER = """
import sys, time
from webapp.server.standin import StandinGitHub
folder, shared, login, start, stop = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
github = StandinGitHub(folder, shared_file=shared, me=login, people=("ana", "ben"))
origin = folder + "/origins/department.git"
while time.time() < start:
    time.sleep(0.005)
made = 0
while time.time() < stop:
    github.answer(["issue", "create", "--title", f"{login} {made}", "--body", ""], folder, lambda args, cwd: origin)
    made += 1
print(made)
"""


def test_two_servers_writing_at_once_lose_no_update(tmp_path):
    folder = str(tmp_path)
    shared = os.path.join(folder, teamstand.GITHUB_FILE)
    # Both start writing at the same moment (after both have imported) and write for the same while.
    # 6 s to import: at 2.5 one writer, slowed by the full suite running in parallel, began after the
    # window had closed and wrote nothing (2026-11-01).
    start = time.time() + 6
    writers = [subprocess.Popen([sys.executable, "-c", _WRITER, folder, shared, login, str(start), str(start + 0.8)],
                                cwd=PROJECT_ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
               for login in ("ana", "ben")]
    made = []
    for writer in writers:
        out, err = writer.communicate(timeout=60)
        assert writer.returncode == 0, err
        made.append(int(out.strip()))

    reader, real = _fast_github(folder, "ana")
    issues = json.loads(reader.answer(["issue", "list", "--json", "number,title"], folder, real))
    assert min(made) > 0
    assert sorted(i["number"] for i in issues) == list(range(1, sum(made) + 1))
    assert len({i["title"] for i in issues}) == sum(made)


def test_a_bank_outside_the_team_folder_is_refused(tmp_path):
    folder = str(tmp_path / "t1")
    github = teamstand.StandinGitHub(folder, shared_file=os.path.join(folder, "github.json"), me="ana")
    # A folder whose name only starts like the team's is outside it too.
    for outside in (str(tmp_path / "elsewhere" / "origin.git"), str(tmp_path / "t1-other" / "origin.git")):
        with pytest.raises(RuntimeError, match="of the banks on this computer only"):
            github.answer(["issue", "list", "--json", "number"], folder, lambda args, cwd, o=outside: o)
    assert not os.path.exists(os.path.join(folder, "github.json"))


# --- Making the team and joining it ---------------------------------------------------------------


def test_the_team_is_made_once_and_each_person_clones_its_origins(tmp_path, monkeypatch):
    built = []
    real_build = teamstand.build_standin_banks
    monkeypatch.setattr(teamstand, "build_standin_banks", lambda folder: built.append(folder) or real_build(folder))
    folder = str(tmp_path / "team")

    record = teamstand.open_team(folder, ["ana", "ben"])
    assert [b["name"] for b in record["banks"]] == ["Department bank", "Geometry bank"]
    assert sorted(os.listdir(os.path.join(folder, "origins"))) == ["department.git", "geometry.git"]
    assert teamstand.open_team(folder) == record          # the second start finds it made
    assert len(built) == 1
    assert set(os.listdir(folder)) == {"team.json", "team.lock", "origins"}   # the building clones are gone

    for login in ("ana", "ben"):
        native = teamstand.join_team(folder, record, login)[0]["path"]
        assert native == os.path.join(folder, "people", login, "banks", "department")
        assert _git(["config", "--get", "remote.origin.url"], native) == teamstand.origin_path(folder, record["banks"][0])
        assert _git(["config", "user.name"], native) == login
        assert os.path.isfile(os.path.join(native, SUM_QUESTION))

    # A later start keeps the person's clone as they left it.
    with open(os.path.join(folder, "people", "ana", "banks", "department", "note.txt"), "w") as f:
        f.write("mine")
    teamstand.join_team(folder, record, "ana")
    assert os.path.isfile(os.path.join(folder, "people", "ana", "banks", "department", "note.txt"))


def test_a_team_in_a_long_folder_is_made_and_joined(tmp_path):
    """
    The smoke of 2026-10-31: in a team folder with a long path, building the banks inside it
    passed Windows' 260 characters ("Filename too long" from git). Now they are built in the
    system's temporary folder, and each person's clone checks out with core.longpaths.
    """
    # A team folder of 140 characters, about the smoke's.
    padding = max(1, 140 - len(str(tmp_path)) - len("\\\\team"))
    folder = str(tmp_path / ("a-long-folder-name-" * 10)[:padding] / "team")
    longest = "questions/calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial_description.md"
    assert len(os.path.join(folder, "building-12345678", "native", "bank", longest)) > 260    # where it was built
    assert len(os.path.join(folder, "people", "ana", "banks", "department", longest)) > 260
    record = teamstand.open_team(folder, ["ana"])
    native = teamstand.join_team(folder, record, "ana")[0]["path"]
    assert _git(["ls-files", longest], native) == longest
    assert _git(["status", "--porcelain"], native) == ""     # checked out whole


def test_a_team_half_made_leaves_the_folder_empty_for_the_next_start(tmp_path, monkeypatch):
    folder = str(tmp_path / "team")

    def broken(team):
        os.makedirs(os.path.join(team, "origins", "department.git"))
        raise RuntimeError("git stopped")

    real_build = teamstand._build_origins
    monkeypatch.setattr(teamstand, "_build_origins", broken)
    with pytest.raises(RuntimeError, match="git stopped"):
        teamstand.open_team(folder, ["ana"])
    assert os.listdir(folder) == ["team.lock"]
    # (Not monkeypatch.undo(): that would also undo tests/conftest.py's rails.)
    monkeypatch.setattr(teamstand, "_build_origins", real_build)
    assert teamstand.open_team(folder, ["ana"])["people"] == ["ana"]


def test_a_team_folder_is_refused_where_it_could_do_harm(tmp_path):
    with pytest.raises(TeamStandRefused, match="inside this project"):
        teamstand.open_team(os.path.join(PROJECT_ROOT, "experiments", "a-team"), ["ana"])
    assert not os.path.exists(os.path.join(PROJECT_ROOT, "experiments", "a-team"))
    busy = tmp_path / "busy"
    busy.mkdir()
    (busy / "something.txt").write_text("not a team")
    with pytest.raises(TeamStandRefused, match="isn't empty"):
        teamstand.open_team(str(busy), ["ana"])
    with pytest.raises(TeamStandRefused, match="name its people"):
        teamstand.open_team(str(tmp_path / "new"))


def test_people_must_be_logins_on_the_team(team):
    folder, record, _ = team
    with pytest.raises(TeamStandRefused, match="isn't on this team"):
        teamstand.join_team(folder, record, "cai")
    with pytest.raises(TeamStandRefused, match="already the team of ana, ben"):
        teamstand.open_team(folder, ["ana", "cai"])
    assert teamstand.parse_people(" ana, ben ,cai-2 ") == ["ana", "ben", "cai-2"]
    for bad in ("ana,../x", "ana,Ana", "-ana"):
        with pytest.raises(TeamStandRefused):
            teamstand.parse_people(bad)


# --- The process: Grok only ------------------------------------------------------------------------


def test_the_process_keeps_only_the_xai_key():
    environ = {"ANTHROPIC_API_KEY": "sk-ant", "XAI_API_KEY": "xai", "DEEPSEEK_API_KEY": "d", "QWEN_API_KEY": "q",
               "OPENROUTER_API_KEY": "o", "MOODLE_IMPORT_URL": "https://moodle.example/import"}
    teamstand.team_environment("ana", environ, project_env={"ANTHROPIC_API_KEY": "sk-ant-from-env-file"})
    assert not {"ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "QWEN_API_KEY", "OPENROUTER_API_KEY"} & set(environ)
    assert environ["XAI_API_KEY"] == "xai"
    # The agents' own load_dotenv() calls are switched off, so .env's Anthropic key can't come back.
    assert environ["PYTHON_DOTENV_DISABLED"] == "1"
    assert (environ["STACK_API_URL"], environ["GITHUB_LOGIN"], environ["MOODLE_IMPORT_URL"]) == \
        ("http://localhost:3080", "ana", "")
    assert recommended_for_keys(environ) is XAI_ONLY


def test_the_xai_key_and_stack_address_may_come_from_the_project_env_file_and_nothing_else():
    environ = {"STACK_API_URL": "http://127.0.0.1:3090"}
    teamstand.team_environment("ben", environ, project_env={
        "XAI_API_KEY": "xai-from-file", "ANTHROPIC_API_KEY": "sk-ant", "STACK_API_URL": "http://elsewhere:3080",
        "QUESTION_BANK_ROOT": "C:/real/bank"})
    assert environ["XAI_API_KEY"] == "xai-from-file"
    assert environ["STACK_API_URL"] == "http://127.0.0.1:3090"      # the shell's wins
    assert "ANTHROPIC_API_KEY" not in environ and "QUESTION_BANK_ROOT" not in environ
    with pytest.raises(TeamStandRefused, match="No XAI_API_KEY"):
        teamstand.team_environment("ben", {"ANTHROPIC_API_KEY": "sk-ant"}, project_env={})


def test_on_haiku_only_the_anthropic_key_stays_and_every_assistant_is_on_haiku(monkeypatch):
    environ = {"XAI_API_KEY": "xai", "OPENROUTER_API_KEY": "o"}
    teamstand.team_environment("ana", environ, project_env={"ANTHROPIC_API_KEY": "sk-ant"}, ai="haiku")
    assert environ["ANTHROPIC_API_KEY"] == "sk-ant" and not {"XAI_API_KEY", "OPENROUTER_API_KEY"} & set(environ)
    from agents.agent_settings import RECOMMENDED
    for name, setting in list(RECOMMENDED.items()):
        monkeypatch.setitem(RECOMMENDED, name, setting)     # put back after the test
    from agents import agent_settings
    from agents.backend_router import build_backend
    monkeypatch.setattr(agent_settings, "ONLY_MODEL", "")
    teamstand.every_assistant_on_haiku()
    assert {setting.model for setting in recommended_for_keys(environ).values()} == {teamstand.HAIKU}
    # Whatever a tester picks: Finest's own models, a model in Settings, Small steps' bigger ones (2026-12-29).
    live = agent_settings.LiveSettings(agent_settings.RECOMMENDED)
    monkeypatch.setattr(live, "_pipelines_choices", lambda: {"author": {"model": "claude-opus-5-6", "effort": "medium"}})
    live.set_model("planner", "claude-sonnet-5-6")
    assert {live.get(name).model for name in ("author", "planner", "concierge")} == {teamstand.HAIKU}
    assert build_backend(agent_name="author", model="claude-opus-5-6")._resolve_model() == teamstand.HAIKU


def test_on_the_recommended_models_the_same_key_stays_and_no_assistant_is_moved():
    environ = {"XAI_API_KEY": "xai"}
    teamstand.team_environment("ana", environ, project_env={"ANTHROPIC_API_KEY": "sk-ant"}, ai="recommended")
    assert environ["ANTHROPIC_API_KEY"] == "sk-ant" and "XAI_API_KEY" not in environ
    assert len({setting.model for setting in recommended_for_keys(environ).values()}) > 1


def test_the_costs_are_each_persons_journal_added_up(team):
    folder, _, _ = team
    logs = os.path.join(folder, "people", "ana", "logs")
    os.makedirs(logs)
    with open(os.path.join(logs, "pipeline_usage_journal.csv"), "w", encoding="utf-8", newline="") as f:
        f.write("agent,cost_usd\nplanner,0.0125\nauthor,0.5\n")
    assert teamstand.team_costs(folder) == {"ana": 0.5125, "ben": 0.0}


def test_a_testers_settings_are_the_apps_with_one_key_and_no_real_github():
    """Testers met "these settings live in the desktop app" on three pages (2026-12-30)."""
    environ = {"ANTHROPIC_API_KEY": "real"}
    keys = teamstand.TeamKeys("ANTHROPIC_API_KEY", environ)
    keys.save("ANTHROPIC_API_KEY", "made up")
    keys.save("XAI_API_KEY", "made up")
    assert environ == {"ANTHROPIC_API_KEY": "real"}, "never a made-up key, never another provider's"
    gh = teamstand.TeamGh("ana")
    assert gh.login_name() == ("ana", None) and gh.repos() == [] and gh.run(["repo", "list"]).returncode == 1


def test_a_colleagues_unfinished_question_waits_for_who_comes_next(team):
    folder, record, people = team
    teamstand.leave_unfinished(folder, "ben")
    drafts = json.loads(_gh(people["ana"], "pr", "list", "--json", "number,title,author"))
    issues = json.loads(_gh(people["ana"], "issue", "list", "--json", "title,author"))
    assert len(drafts) == 1 and drafts[0]["author"]["login"] == "ben" and "finish the draft" in issues[0]["title"]
