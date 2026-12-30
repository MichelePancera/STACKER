"""
The team stand-in (2026-10-31, docs/blind_test_plan.md section 6): several
app servers, one per person, sharing one fake GitHub and the same banks, with
the real AI and the real STACK-API, so blind testers can work as a team
through the app, and only through it.

    python -m webapp.server.teamstand --team C:/teams/t1 --people ana,ben,cai,dee --user ana --port 8991
    python -m webapp.server.teamstand --team C:/teams/t1 --user ben --port 8992
    python -m webapp.server.teamstand --team C:/teams/t1 --costs

The first start makes the team folder (--people names the team, once);
every later start, of anyone on it, joins it. The folder is kept when a
server stops: it is the record of the test.

WHAT IS REAL, AND WHY (what the testers are there to try):
- THE AI: every assistant, the two students and the reading of images, on
  Grok only, or with --ai haiku on Claude Haiku only (the evals, 2026-12-28), or
  with --ai recommended on each one's recommended Claude model (dearer; what
  follows is then the same with Anthropic's key). This process keeps XAI_API_KEY and drops every other provider's
  key, so agents/agent_settings.py's XAI_ONLY applies (Grok costs less,
  Michele 2026-10-31). The key comes from the shell, else from this
  project's .env (that one name only). No key: the server refuses to start.
- THE STACK-API at STACK_API_URL (http://localhost:3080 unless set):
  JSXGraph graphs only render there.
- GIT: every commit, branch, push and merge is real git, on banks under the
  team folder.
- THE APP: create_app()'s own pipelines, routes and, when built
  (webapp/web/dist), its pages, at one address per person.

WHAT IS FAKED, AND WHY (nothing a tester does may reach anything real):
- GITHUB: webapp/server/standin.py's StandinGitHub, shared: the issues and
  pull requests of every bank in one file, <team>/github.json, read and
  written under a lock for every `gh` command, so each person's server sees
  the same requests, assignees, drafts and merges. Each server is its own
  person (`gh api user` answers the --user login) and the people a request
  can be assigned to are the team. It refuses any bank whose origin isn't
  under the team folder, and the real `gh` is never run.
- THE BANKS' GITHUB COPIES: bare repos under <team>/origins, built once
  when the team is made, from the stand-in's banks (build_standin_banks:
  real questions to work on), under names that don't say "stand-in".
- SETTINGS: the desktop app's own (webapp/server/settings.py), in the person's folder, so a tester meets the app a
  lecturer meets: the model and today's cost in the top bar, Settings with something in it (2026-12-30: four testers
  of nine stopped at "These settings live in the desktop app"). The key is the one this server already holds, whatever
  is typed (TeamKeys), GitHub is the team's (TeamGh), and with --ai haiku only Haiku is ever called.
- REPORTS TO THE PROJECT: install_standin_reports, so nothing is ever filed
  anywhere (each sitting's transcript keeps what an assistant reported).

WHERE EVERYTHING GOES: <team>/team.json (the people and the banks),
<team>/github.json, <team>/origins/, and for each person
<team>/people/<login>/: their own clone of each bank (banks/), their
conversations, materials, rules, copies of the assistants' instructions,
batches, Moodle files, issue images, and logs/ with the usage journal that
records what their AI cost (--costs adds them up). Never a real bank, the
real GitHub, the real logs or experiments/: a team folder inside this
project is refused.
"""

import argparse
import contextlib
import csv
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

from dotenv import dotenv_values

from webapp.server import settings as settings_module
from webapp.server.settings import APP_VERSION, DesktopSettings, Gh, KeyStore, apply_assistants, save_enabled, settings_routes
from webapp.server.standin import (StandinGitHub, _git, _isolate, _remove, build_standin_banks, held_file_lock,
                                   install_standin_reports)

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TEAM_FILE = "team.json"
GITHUB_FILE = "github.json"
ORIGINS_DIR = "origins"
PEOPLE_DIR = "people"
DEFAULT_STACK_API_URL = "http://localhost:3080"

# The stand-in's two banks as the team sees them, by layout: (name, folder). Not "Stand-in
# bank": a blind tester shouldn't be told by the screen that the thing is a stand-in.
TEAM_BANKS = {"native": ("Department bank", "department"), "gitsync": ("Geometry bank", "geometry")}

# What a team member's server takes from this project's .env when the shell didn't set it: the
# xAI key and address, and the STACK-API's address. Nothing else: the same file holds the
# Anthropic key, and with it the assistants would not all be on Grok.
FROM_PROJECT_ENV = ("XAI_API_KEY", "XAI_BASE_URL", "STACK_API_URL")

# --ai: which one provider's key the server keeps. "haiku" (2026-12-28, for the evals: a tenth of the price of
# the models before it) puts every assistant on HAIKU, whatever its recommended model.
# "recommended" leaves each on its own, all Claude: the check that closes a round (skill improve-stacker).
AI_KEYS = {"grok": "XAI_API_KEY", "haiku": "ANTHROPIC_API_KEY", "recommended": "ANTHROPIC_API_KEY"}
HAIKU = "claude-haiku-5-5"

# A GitHub login: letters, digits and single hyphens inside, at most 39. It names the
# person's folder too, so nothing else gets through.
_LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


class TeamStandRefused(Exception):
    """Why a team server won't start, in words for the person who started it."""


# --- The team: made once, joined by each person -------------------------------------------------


def parse_people(text: str) -> list:
    """The logins in "ana,ben,cai": each a GitHub-style login, none twice (Windows folders ignore case)."""
    people = [login.strip() for login in (text or "").split(",") if login.strip()]
    for login in people:
        if not _LOGIN.match(login):
            raise TeamStandRefused(f"'{login}' isn't a login: letters, digits and hyphens only, at most 39.")
    if len({login.lower() for login in people}) != len(people):
        raise TeamStandRefused(f"A login appears twice in {', '.join(people)}.")
    return people


def _refuse_inside_project(team: str) -> None:
    team_path, project = (os.path.normcase(os.path.realpath(p)) for p in (team, _PROJECT_ROOT))
    if team_path == project or team_path.startswith(project + os.sep):
        raise TeamStandRefused(f"{team} is inside this project: put the team folder elsewhere, so nothing a "
                               "tester does lands in the project's own files (experiments/ above all).")


def open_team(team: str, people=()) -> dict:
    """
    The team at `team` (its team.json), made first if it isn't one yet: then `people` must
    name it, and the folder must be empty or new. Two servers started at once on a new folder
    make it once: the second waits on the lock, then finds it made.
    """
    team = os.path.abspath(team)
    _refuse_inside_project(team)
    os.makedirs(team, exist_ok=True)
    with held_file_lock(os.path.join(team, "team.lock")):
        record_path = os.path.join(team, TEAM_FILE)
        if os.path.exists(record_path):
            with open(record_path, encoding="utf-8") as f:
                record = json.load(f)
            if people and list(people) != record["people"]:
                raise TeamStandRefused(f"{team} is already the team of {', '.join(record['people'])}: leave out "
                                       "--people, or give a new folder for a new team.")
            return record
        if set(os.listdir(team)) - {"team.lock"}:
            raise TeamStandRefused(f"{team} isn't a team folder and isn't empty (or a team was half made there "
                                   "and stopped): give an empty or a new folder.")
        if not people:
            raise TeamStandRefused(f"{team} is a new team: name its people once, with --people ana,ben,cai.")
        try:
            banks = _build_origins(team)
        except BaseException:
            # Back to an empty folder, so starting again just works.
            if os.path.isdir(os.path.join(team, ORIGINS_DIR)):
                _remove(os.path.join(team, ORIGINS_DIR))
            raise
        record = {"people": list(people), "banks": banks, "made": time.strftime("%Y-%m-%dT%H:%M:%S")}
        # Written last, so a team half made (stopped while building) is never taken for one.
        with open(record_path, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
        return record


def _build_origins(team: str) -> list:
    """The banks' shared origins under <team>/origins, from the stand-in's banks. Their team.json entries."""
    # Built in the system's temporary folder, as the stand-in builds them, then moved: a bare repo's
    # own paths are short, but the clone it's built from holds the questions' long paths, and inside
    # a long team folder's path git stopped with "Filename too long" (the smoke of 2026-10-31).
    scratch = tempfile.mkdtemp(prefix="team-build-")
    try:
        banks = []
        os.makedirs(os.path.join(team, ORIGINS_DIR))
        for built in build_standin_banks(scratch):
            name, folder = TEAM_BANKS[built["layout"]]
            origin = _git_output(["config", "--get", "remote.origin.url"], built["path"])
            # Copied, not moved: the team may be on another drive, and _remove below deals with git's read-only files.
            shutil.copytree(origin, os.path.join(team, ORIGINS_DIR, f"{folder}.git"))
            banks.append({"name": name, "layout": built["layout"], "folder": folder})
        return banks
    finally:
        _remove(scratch)  # the clones they were built in, and the first copy of the origins


def _git_output(args: list, cwd: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


def origin_path(team: str, bank: dict) -> str:
    return os.path.join(os.path.abspath(team), ORIGINS_DIR, f"{bank['folder']}.git")


def person_folder(team: str, login: str) -> str:
    return os.path.join(os.path.abspath(team), PEOPLE_DIR, login)


def join_team(team: str, record: dict, login: str) -> list:
    """
    `login`'s own clone of every bank, made on their first start (from the shared origins,
    commits signed with their login); later starts keep theirs as they left it. Their
    question_banks.json entries.
    """
    if login not in record["people"]:
        raise TeamStandRefused(f"'{login}' isn't on this team ({', '.join(record['people'])}).")
    banks = []
    for bank in record["banks"]:
        clone = os.path.join(person_folder(team, login), "banks", bank["folder"])
        if not os.path.isdir(os.path.join(clone, ".git")):
            os.makedirs(os.path.dirname(clone), exist_ok=True)
            # core.longpaths from the first checkout: inside the team folder a question's path can pass
            # Windows' 260 characters (agents/question_bank.py sets the same on every bank it opens).
            _git(["-c", "core.longpaths=true", "clone", "--quiet", "-c", "core.longpaths=true", origin_path(team, bank),
                  clone], cwd=os.path.dirname(clone))
            _git(["config", "user.name", login], cwd=clone)
            _git(["config", "user.email", f"{login}@team.invalid"], cwd=clone)
        banks.append({"name": bank["name"], "path": clone, "layout": bank["layout"]})
    return banks


def team_github(team: str, record: dict, login: str) -> StandinGitHub:
    """The team's one fake GitHub, as `login` sees it: their own "me", the team's people."""
    team = os.path.abspath(team)
    return StandinGitHub(team, shared_file=os.path.join(team, GITHUB_FILE), me=login, people=record["people"])


# --- The process: Grok only, and who this server is ---------------------------------------------


def provider_key_names() -> set:
    """Every variable that holds an AI provider's key (Anthropic's, and each model's in agents/model_registry.py)."""
    from agents import model_registry
    names = {model_registry.spec(model).api_key_env for model in model_registry.known_ids()}
    return ({"ANTHROPIC_API_KEY"} | names) - {None, ""}


def every_assistant_on_haiku() -> None:
    """This process's recommended settings, all on HAIKU, and no other model called whatever a tester picks."""
    from agents import agent_settings
    agent_settings.recommend_only(HAIKU)
    agent_settings.ONLY_MODEL = HAIKU


def team_environment(login: str, environ=None, project_env=None, ai: str = "grok") -> None:
    """
    Make the environment (this process's by default) a team member's: the key of `ai`
    (AI_KEYS) and no other provider's, so every assistant runs on it; STACK_API_URL set;
    GITHUB_LOGIN their login (the account's GitHub identity); no Moodle import page.
    `project_env`: this project's .env by default, from which only FROM_PROJECT_ENV and
    that key are taken.
    """
    key = AI_KEYS[ai]
    environ = os.environ if environ is None else environ
    if project_env is None:
        path = os.path.join(_PROJECT_ROOT, ".env")
        project_env = dotenv_values(path, encoding="utf-8-sig") if os.path.exists(path) else {}
    for name in (*FROM_PROJECT_ENV, key):
        if not environ.get(name) and project_env.get(name):
            environ[name] = project_env[name]
    # Every agent module calls load_dotenv() when it needs a value: switched off (python-dotenv's
    # own switch, as the desktop app does), or the Anthropic key in .env would come back.
    environ["PYTHON_DOTENV_DISABLED"] = "1"
    for name in provider_key_names() - {key}:
        environ.pop(name, None)
    if not environ.get(key):
        raise TeamStandRefused(f"No {key}, in the shell or in this project's .env: the team stand-in runs "
                               f"every assistant on {ai.capitalize()} and needs that key (no other provider's is used).")
    if not environ.get("STACK_API_URL"):
        environ["STACK_API_URL"] = DEFAULT_STACK_API_URL
    environ["GITHUB_LOGIN"] = login
    # The developer's own Moodle (MOODLE_IMPORT_URL) is no tester's.
    environ["MOODLE_IMPORT_URL"] = ""


# The person's server lock, held until this process ends (see _one_server_each).
_HELD_FOR_LIFE = contextlib.ExitStack()


def _one_server_each(team: str, login: str) -> None:
    """Refuse a second server for the same person: two would write one clone and one set of conversations at once."""
    folder = person_folder(team, login)
    os.makedirs(folder, exist_ok=True)
    try:
        _HELD_FOR_LIFE.enter_context(held_file_lock(os.path.join(folder, "server.lock"), timeout_seconds=0))
    except RuntimeError:
        raise TeamStandRefused(f"{login} already has a server running on this team: one each.") from None


class TeamKeys(KeyStore):
    """The one key this server runs on: a tester can take it away and put it back, never see it or use another."""

    def __init__(self, env: str, environ=os.environ):
        super().__init__(environ)
        self.env, self._key = env, environ.get(env, "")

    def save(self, env: str, key: str) -> None:
        if env == self.env:   # another provider's would be called with a made-up key
            self.environ[env] = self._key


class TeamGh(Gh):
    """Settings › GitHub on the team's own GitHub: signed in as the person; the real `gh` is never run."""

    def __init__(self, login: str):
        super().__init__()
        self._login = login

    def run(self, args: list, cwd=None, timeout: float = 60) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(["gh", *args], 1, "", "This trial copy of the app has only its own banks: GitHub isn't reached from here.")

    def login_name(self) -> tuple:
        return self._login, None

    def start_login(self) -> subprocess.Popen:
        raise OSError("This trial copy of the app has only its own banks: GitHub isn't reached from here.")

    def repos(self) -> list:
        return []


def _desktop_settings(folder: str, login: str, ai: str) -> DesktopSettings:
    """The desktop app's settings in the person's folder, the first run already done (banks and key are there)."""
    from webapp.server.update_check import UpdateCheck

    settings = DesktopSettings(folder, TeamKeys(AI_KEYS[ai]), TeamGh(login), lambda provider, key: ("works", ""),
                               os.environ["STACK_API_URL"], UpdateCheck(APP_VERSION, url=""))
    settings.mark_setup_done()
    return settings


def create_team_app(team: str, login: str, people=(), pages_dir: str = "", ai: str = "grok"):
    """
    `login`'s server on the team at `team` (made first, with `people`, if new): the real app
    (create_app's own pipelines, assistants, students, transcription and STACK-API) over the
    team's shared fake GitHub and their own clones and records. Changes this process's
    settings and environment, so one per process. `pages_dir`: the built pages to serve
    (webapp/web/dist by default; none there, the API alone).
    """
    from fastapi import Request
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    from agents import session as sessions
    from agents import assistant_switch
    from webapp.server.app import create_app, guard
    from webapp.server.desktop import DEFAULT_PAGES_DIR, _serve_pages
    from webapp.server.run_host import InProcessRunHost

    team = os.path.abspath(team)
    if not _LOGIN.match(login or ""):
        raise TeamStandRefused(f"'{login}' isn't a login: letters, digits and hyphens only, at most 39.")
    team_environment(login, ai=ai)
    if ai == "haiku":
        every_assistant_on_haiku()
    record = open_team(team, people)
    if login not in record["people"]:
        raise TeamStandRefused(f"'{login}' isn't on this team ({', '.join(record['people'])}).")
    _one_server_each(team, login)
    folder = person_folder(team, login)
    banks = join_team(team, record, login)
    new_sitting_session = _isolate(folder, banks)
    os.environ["BATCHES_DIR"] = os.path.join(folder, "batches")
    os.environ["STACKER_ANALYZE_HOME"] = os.path.join(folder, "analyses")  # not beside the person's own analyses
    os.environ["STACKER_DOCUMENTS_HOME"] = os.path.join(folder, "documents")
    os.environ["COMPUTER_BANKS_DIR"] = os.path.join(folder, "computer_banks")
    settings_module.bank_folder = lambda: os.path.join(folder, "more_banks")   # never the Documents of whoever runs the test
    os.environ["STACKER_SETS_HOME"] = os.path.join(folder, "sets")
    # Events with no sitting of their own go to the process's default session, whose log is
    # experiments/progress_log.jsonl unless moved: moved to the person's logs.
    sessions.DEFAULT_LOG_PATH = os.path.join(folder, "logs", "progress_log.jsonl")

    github = team_github(team, record, login)
    github.install()
    install_standin_reports()

    settings = _desktop_settings(folder, login, ai)

    def new_session_with_choices():
        session = new_sitting_session()
        apply_assistants(session, settings)
        return session

    # Everything else is create_app's default: the real thing.
    app = create_app(host=InProcessRunHost(new_session=new_session_with_choices),
                     conversations_dir=os.path.join(folder, "conversations"))
    app.state.standin_github = github
    app.include_router(settings_routes(guard, settings))
    app.state.desktop_settings = settings
    assistant_switch.use_saver(lambda agent, on: save_enabled(settings, agent, on))

    @app.middleware("http")
    async def _mathjax_for_the_preview(request: Request, call_next):
        """MathJax's fonts are fetched with CORS from the preview's sandboxed frame (as webapp/server/desktop.py)."""
        response = await call_next(request)
        if request.url.path.startswith("/mathjax/"):
            response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    # A request must name this machine: this server holds a real AI key (as the desktop app).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    pages_dir = pages_dir or DEFAULT_PAGES_DIR
    app.state.team_pages = os.path.isfile(os.path.join(pages_dir, "index.html"))
    if app.state.team_pages:
        _serve_pages(app, pages_dir)
    return app


def leave_unfinished(team: str, by: str) -> None:
    """`by`, a colleague, left the derivative question half changed, with an issue saying what is missing (T16 looked for such a thing and there was none, 2026-12-30)."""
    from agents import question_bank
    from agents.human_edit import open_session_for_save, SaveTarget
    from agents.question_bank import commit_progress, read_question_file
    record = open_team(team)
    bank = join_team(team, record, by)[0]
    path = next(p for p in question_bank.list_question_files(bank["path"]) if "derivative" in p)
    xml = read_question_file(path, bank_root=bank["path"], layout=bank["layout"])
    github, real = team_github(team, record, by), question_bank._run
    github.install()
    try:
        session = open_session_for_save(SaveTarget(branch_name=None, current_xml=xml), path, bank_root=bank["path"], layout=bank["layout"])
        commit_progress(session, path, xml.replace("Differentiate ", "TODO say it for a product too. Differentiate ", 1), "Half way: a product is still missing")
        github.answer(["issue", "create", "--title", "Derivatives: finish the draft I left", "--body",
                       "The question should also cover a product, and a student who forgets the power needs a message. I only wrote the first line."],
                      bank["path"], real)
    finally:
        question_bank._run = real


# --- What the team's AI cost ---------------------------------------------------------------------


def team_costs(team: str) -> dict:
    """{login: dollars} the AI has cost each person so far, from their usage journal (the cost_usd column)."""
    with open(os.path.join(os.path.abspath(team), TEAM_FILE), encoding="utf-8") as f:
        people = json.load(f)["people"]
    costs = {}
    for login in people:
        journal = os.path.join(person_folder(team, login), "logs", "pipeline_usage_journal.csv")
        total = 0.0
        if os.path.exists(journal):
            with open(journal, encoding="utf-8", newline="") as f:
                total = sum(float(row.get("cost_usd") or 0.0) for row in csv.DictReader(f))
        costs[login] = total
    return costs


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        description="One team member's app server: the real AI (Grok only) and STACK-API, a fake GitHub "
                    "shared by the team, and banks under the team folder.")
    parser.add_argument("--team", required=True, help="the team's folder (made on the first start; kept afterwards)")
    parser.add_argument("--user", default="", help="whose server this is: one of the team's logins")
    parser.add_argument("--people", default="",
                        help="the team's logins, comma-separated: needed once, when the team folder is made")
    parser.add_argument("--port", type=int, default=8991)
    parser.add_argument("--pages", default="",
                        help="the built pages to serve (webapp/web/dist by default; the API alone without them)")
    parser.add_argument("--ai", choices=sorted(AI_KEYS), default="haiku", help="the one AI every assistant runs on (billed)")
    parser.add_argument("--dear", action="store_true", help="with --ai recommended: Michele named those models for this run")
    parser.add_argument("--unfinished", default="", metavar="WHO", help="this colleague left a question half changed and an issue about it, before the first start")
    parser.add_argument("--costs", action="store_true", help="print what the AI has cost each person, and stop")
    args = parser.parse_args(argv)
    if args.ai == "recommended" and not args.dear:
        parser.error("--ai recommended runs Opus and Sonnet: only when Michele named them for this run (--dear); else --ai haiku")

    try:
        if args.costs:
            costs = team_costs(args.team)
            for login, dollars in costs.items():
                print(f"{login}: ${dollars:.4f}")
            print(f"Team: ${sum(costs.values()):.4f}")
            return
        if not args.user:
            raise TeamStandRefused("Say whose server this is: --user <login>.")
        if args.unfinished and not os.path.exists(os.path.join(args.team, TEAM_FILE)):
            open_team(args.team, parse_people(args.people))
            team_environment(args.unfinished, ai=args.ai)
            leave_unfinished(os.path.abspath(args.team), args.unfinished)
        app = create_team_app(args.team, args.user, people=parse_people(args.people), pages_dir=args.pages, ai=args.ai)
    except TeamStandRefused as refused:
        raise SystemExit(f"Team stand-in: {refused}") from None

    import uvicorn

    from agents.stack_api_client import StackApiClient

    team = os.path.abspath(args.team)
    with open(os.path.join(team, TEAM_FILE), encoding="utf-8") as f:
        people = json.load(f)["people"]
    address = f"http://127.0.0.1:{args.port}"
    print(f"Team stand-in: {args.user}, on the team of {', '.join(people)} ({team}).")
    if app.state.team_pages:
        print(f"Open {address}/  (API docs: {address}/api/docs)")
    else:
        print(f"API only, at {address}/api (no built pages: `npm run build` in webapp/web, or Vite with "
              f"WEBAPP_API={address}).")
    stack = os.environ["STACK_API_URL"]
    print(f"Real: the AI on {"each assistant's recommended model" if args.ai == "recommended" else args.ai.capitalize() + " only"} ({AI_KEYS[args.ai]}, billed), the STACK-API at {stack}"
          + ("." if StackApiClient().is_reachable(timeout_seconds=2) else ", WHICH DOESN'T ANSWER: start it first."))
    print(f"Faked: GitHub, shared by the team ({os.path.join(team, GITHUB_FILE)}); reports to the project, "
          "never filed.")
    print(f"{args.user}'s banks, conversations and logs: {person_folder(team, args.user)} (kept when stopped; "
          f"costs: python -m webapp.server.teamstand --team \"{team}\" --costs).", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
