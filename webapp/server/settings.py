"""
Settings and the first run, for the desktop app (docs/desktop_plan.md, step 3;
the screens are flow 14 of the mockup, docs/webapp/mockup/src/screens/desktop.js).

Everything lives in the person's folder (webapp/server/desktop.py's data
dir) or with Windows:
- AI keys: Windows Credential Manager (WindowsKeyStore), never a file. One
  provider is enough (Michele, 2026-10-08); agent_settings.recommended_for_keys()
  picks the setup from the keys there are.
- GitHub: gh's own sign-in, shared with git and gh on the computer (Gh).
- Banks: question_banks.json, written through agents/question_banks.py.
- STACK's address, the Moodle import page, the open bank's address: settings.env.
- The assistants' models and efforts: assistants.json, applied to every new
  sitting (apply_assistants).
- Whether the first run is done: app.json.

THE ROUTES (all under /api/settings, all through guard()):
  GET  ""                     everything a Settings or first-run page shows
  POST /keys                  {provider, key}: test it, then keep it
  POST /keys/{p}/test, DELETE /keys/{p}
  GET  /github, POST /github/login (gh's one-time code), GET /github/login, POST /github/logout
  GET  /github/repos          the repositories this GitHub account can open, and its organizations
  POST /banks/inspect         {path}: is this folder a bank?
  POST /banks, DELETE /banks/{name}, POST /banks/{name}/default
  POST /banks/clone, POST /banks/create   (jobs: GET /jobs/{id})
  POST /banks/example         the example bank, on this computer: no account, no network
  POST /banks/here            {name}: a new, empty bank on this computer
  POST /banks/{name}/publish  {owner, repo, private}: one of those put on GitHub (a job)
  PUT  /stack, POST /stack/test
  GET  /open-bank             the open bank's view alone (what Setup asks while a copy runs: no GitHub call)
  PUT  /open-bank             {url}: the open bank's address (OPEN_BANK_URL; blank: IDEMS's), copied at once
  POST /open-bank/update      copy or update the open bank now (Setup's and Settings' Try again, Update now)
  GET/PUT /assistants, POST /assistants/reset, PUT /model (one for all of them), GET /spending
  PUT  /batches               {max_runs}: how many of a batch's questions run at once (agents/batch.py), in settings.env
  PUT  /pipeline              {name}: the pipeline new conversations use (agents/pipelines.py), PIPELINE in settings.env
  PUT  /moodle, POST /setup/done, GET /computer/report

Slow work (GitHub's sign-in, copying or creating a bank) runs as a job the
page asks about, so no request waits on GitHub. gh, the key check and the
key store are passed in, so the tests use stand-ins and nothing here ever
reaches GitHub or an AI provider from a test.
"""

import datetime
import json
import os
import platform
import re
import subprocess
import threading
import time
import uuid
from typing import Callable, Optional

import requests
from dotenv import dotenv_values, set_key, unset_key
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import (agent_registry, agent_settings, batch, community_banks, computer_banks, local_github, model_registry,
                    moodle_sites, open_bank, pipelines, question_banks, reporting, web_access)
from agents import idle_checks, live_prices, local_stack
from agents.question_banks import BankInfo
from agents.app_name import APP_NAME
from agents.pipeline_usage_log import spent_by_day
from agents.whole_files import replace_whole
from webapp.server import model_list
from webapp.server.foundations import LOCAL_WORKSPACE_ID
from webapp.server.run_host import CREATED, ENDED_STATES, WAITING_FOR_USER
from webapp.server.update_check import UpdateCheck

APP_VERSION = "0.4.0"   # the same as desktop/package.json (a test checks)
SETTINGS_FILE = "settings.env"
ASSISTANTS_FILE = "assistants.json"
APP_FILE = "app.json"
# The University of Edinburgh's STACK-API (the server SRM-Textbook's
# publication.ptx uses): a demo server, kept small on purpose so that
# nobody relies on it. A choice in Settings, never the default.
EDINBURGH_STACK_API_URL = "https://stack-api.maths.ed.ac.uk"

# The AI keys Settings can hold. `short` is the provider's name in a sentence;
# `first_run`, whether the first-run setup offers it as "one key runs every
# assistant". OpenAI and OpenRouter joined on 2026-12-03; OpenAI stays out of
# the first run until a real call with an OpenAI key has worked (none has yet:
# PROJECT_LOG.md, that day). Which models one key gives: agents/agent_settings.py.
PROVIDERS = {
    "anthropic": {"env": "ANTHROPIC_API_KEY", "name": "Anthropic (Claude)", "short": "Anthropic", "first_run": True},
    "xai": {"env": "XAI_API_KEY", "name": "xAI (Grok)", "short": "xAI", "first_run": True},
    "openai": {"env": "OPENAI_API_KEY", "name": "OpenAI (GPT)", "short": "OpenAI", "first_run": False},
    "openrouter": {"env": "OPENROUTER_API_KEY", "name": "OpenRouter (many models, open ones too)", "short": "OpenRouter",
                   "first_run": True},
}

# A free request that only a working key passes: the provider's list of models,
# or for OpenRouter (whose list of models answers anyone) the key's own details.
_BEARER = lambda key: {"Authorization": f"Bearer {key}"}  # noqa: E731
_KEY_CHECKS = {
    "anthropic": ("https://api.anthropic.com/v1/models", lambda key: {"x-api-key": key, "anthropic-version": "2023-06-01"}),
    "xai": ("https://api.x.ai/v1/models", _BEARER),
    "openai": ("https://api.openai.com/v1/models", _BEARER),
    "openrouter": ("https://openrouter.ai/api/v1/key", _BEARER),
}


def one_key_models(provider: str) -> dict:
    """The models one key of `provider` gives, by name: the Planner's (main) and the reference picker's (small)."""
    chosen = agent_settings.recommended_for_keys({PROVIDERS[provider]["env"]: "set"})
    return {"main": model_registry.spec(chosen["planner"].model).display_name,
            "small": model_registry.spec(chosen["retriever"].model).display_name}

# Each assistant's name and role, in the pipeline's order: from its agent.json
# (agents/agent_registry.py), so a new agent appears here by being registered.
AGENT_ROLES = {agent.name: (agent.title, agent.role) for agent in agent_registry.AGENTS}


def enabled_choices(data: dict) -> dict:
    """
    The person's on/off choice per switchable assistant, from assistants.json:
    `enabled` ({agent: bool}, since 2026-10-22), or the older `author_enabled`.
    An assistant not named keeps its default (agent.json's on_by_default).
    """
    chosen = {agent.name: agent.on_by_default for agent in agent_registry.AGENTS if agent.can_switch_off}
    if data.get("author_enabled") is False and "author" in chosen:
        chosen["author"] = False
    for agent, on in (data.get("enabled") or {}).items():
        if agent in chosen and isinstance(on, bool):
            chosen[agent] = on
    return chosen


def drop_byte_order_mark(path: str) -> None:
    """
    Rewrite `path` without the invisible mark PowerShell's Out-File puts at
    its start (a BOM). python-dotenv's set_key/unset_key don't skip it, so
    with it the first line's name never matches and a key there could never
    be removed (review, 2026-10-08).
    """
    if not os.path.exists(path):
        return
    with open(path, "rb") as f:
        content = f.read()
    if content.startswith(b"\xef\xbb\xbf"):
        with open(path, "wb") as f:
            f.write(content[3:])


def check_key(provider: str, key: str) -> tuple:
    """("works" | "refused" | "unreachable", detail): one free request to the provider (its list of models)."""
    url, headers = _KEY_CHECKS[provider]
    try:
        response = requests.get(url, headers=headers(key), timeout=20)
    except requests.exceptions.InvalidHeader:   # its message holds the key itself: never sent back
        return "refused", "The key has characters a key can't have."
    except requests.RequestException as problem:
        return "unreachable", str(problem)
    if response.status_code == 200:
        return "works", ""
    if response.status_code in (401, 403):
        return "refused", f"{response.status_code} {response.text[:200]}"
    return "unreachable", f"{response.status_code} {response.text[:200]}"


# --- Where the AI keys are kept ---------------------------------------------------------


class KeyStore:
    """Keys in this process only (its environment, where the agents read them). The base for the Windows store, and the tests' store."""

    def __init__(self, environ=os.environ):
        self.environ = environ

    def saved(self, env: str) -> bool:
        return bool(self.environ.get(env))

    def save(self, env: str, key: str) -> None:
        self.environ[env] = key

    def delete(self, env: str) -> None:
        self.environ.pop(env, None)


class WindowsKeyStore(KeyStore):
    """
    Keys in Windows Credential Manager (Python's keyring), under SERVICE,
    copied into this process's environment when the app starts (load) and
    whenever one is saved. A key found in settings.env (where step 2 kept
    them) moves into Credential Manager and out of the file.
    """

    SERVICE = "STACK Authoring"

    # A computer with no key store at all (a Linux without GNOME Keyring or KWallet; 2026-12-04, GitHub's Linux
    # machine: keyring's NoKeyringError stopped the server at start). The app starts anyway: a key saved
    # then is kept until the app closes, and the server log says so once.
    no_store_said = False

    def _no_store(self, problem) -> None:
        if not self.no_store_said:
            print(f"settings: this computer has no key store ({type(problem).__name__}); "
                  f"an AI key saved now is kept only until the app closes.", flush=True)
            self.no_store_said = True

    def load(self, settings_path: str) -> None:
        import keyring
        from keyring.errors import NoKeyringError

        drop_byte_order_mark(settings_path)
        in_file = dotenv_values(settings_path, encoding="utf-8") if os.path.exists(settings_path) else {}
        for spec in PROVIDERS.values():
            env = spec["env"]
            try:
                if in_file.get(env):
                    keyring.set_password(self.SERVICE, env, in_file[env])
                    removed, _ = unset_key(settings_path, env, encoding="utf-8")
                    if removed is None:   # the server log; never fatal, the key is already safe in Credential Manager
                        print(f"settings: couldn't take {env} out of {settings_path}; remove that line by hand.", flush=True)
                key = keyring.get_password(self.SERVICE, env)
            except NoKeyringError as problem:   # no store: the file's key (if any) stays in the file
                self._no_store(problem)
                key = in_file.get(env)
            if key:
                self.environ[env] = key
            else:
                self.environ.pop(env, None)

    def save(self, env: str, key: str) -> None:
        import keyring
        from keyring.errors import NoKeyringError

        try:
            keyring.set_password(self.SERVICE, env, key)
        except NoKeyringError as problem:
            self._no_store(problem)
        super().save(env, key)

    def delete(self, env: str) -> None:
        import keyring
        from keyring.errors import NoKeyringError, PasswordDeleteError

        try:
            keyring.delete_password(self.SERVICE, env)
        except (PasswordDeleteError, NoKeyringError):
            pass
        super().delete(env)


# --- GitHub, through gh ------------------------------------------------------------------

# gh's words for it changed: "First copy your one-time code: ABCD-1234", and since 2.10x (the one the app
# carries) "One-time code (ABCD-1234) copied to clipboard". The button showed no code (2026-12-01).
_DEVICE_CODE = re.compile(r"one-time code\W{1,3}([A-Z0-9]{4}-[A-Z0-9]{4})", re.I)
_DEVICE_URL = re.compile(r"(https://github\.com/login/device\S*)")
_GITHUB_REMOTE = re.compile(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$")
_SAVING_PERMISSIONS = {"ADMIN", "MAINTAIN", "WRITE"}


class Gh:
    """The gh commands the settings need. Every call has a time limit; nothing here prompts."""

    def __init__(self, program: str = "gh"):
        self.program = program

    def run(self, args: list, cwd: Optional[str] = None, timeout: float = 60) -> subprocess.CompletedProcess:
        return subprocess.run([self.program, *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)

    def login_name(self) -> tuple:
        """(the GitHub login this computer is signed in as, or None; a problem reaching GitHub, or None)."""
        try:
            out = self.run(["api", "user", "--jq", ".login"], timeout=20)
        except OSError as problem:
            return None, f"The app couldn't start gh: {problem}"
        except subprocess.TimeoutExpired:
            return None, "GitHub didn't answer within 20 seconds."
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip(), None
        text = out.stderr + out.stdout
        if "auth login" in text or "not logged" in text.lower() or "401" in text:
            return None, None
        return None, text.strip()[:300] or "gh couldn't reach GitHub"

    def start_login(self) -> subprocess.Popen:
        """gh's browser sign-in, which prints a one-time code and the address to type it at, then waits for GitHub."""
        return subprocess.Popen([self.program, "auth", "login", "--hostname", "github.com", "--git-protocol", "https",
                                 "--web", "--skip-ssh-key"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                env={**os.environ, "BROWSER": "none"})

    def logout(self, login: str) -> subprocess.CompletedProcess:
        return self.run(["auth", "logout", "--hostname", "github.com", "--user", login], timeout=30)

    def repos(self) -> list:
        """[{repo, private, can_save}] for every repository this account can open (own, collaborator, organization)."""
        out = self.run(["api", "--paginate", "user/repos?per_page=100&affiliation=owner,collaborator,organization_member",
                        "--jq", ".[] | {repo: .full_name, private: .private, can_save: (.permissions.push // false)}"],
                       timeout=60)
        if out.returncode != 0:
            raise RuntimeError(out.stderr.strip()[:300] or "gh couldn't list your repositories")
        return [json.loads(line) for line in out.stdout.splitlines() if line.strip()]

    def orgs(self) -> list:
        out = self.run(["api", "user/orgs", "--jq", ".[].login"], timeout=30)
        return [line.strip() for line in out.stdout.splitlines() if line.strip()] if out.returncode == 0 else []

    def can_save(self, repo: str) -> Optional[bool]:
        """Whether this account can push to `repo`; None when GitHub can't say (offline)."""
        try:
            out = self.run(["repo", "view", repo, "--json", "viewerPermission", "--jq", ".viewerPermission"], timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if out.returncode != 0:
            return None
        return out.stdout.strip() in _SAVING_PERMISSIONS

    def clone(self, repo: str, folder: str) -> subprocess.CompletedProcess:
        return self.run(["repo", "clone", repo, folder], timeout=1800)

    def create(self, repo: str, private: bool) -> subprocess.CompletedProcess:
        return self.run(["repo", "create", repo, "--private" if private else "--public", "--add-readme",
                         "--description", "STACK questions"], timeout=120)


class GitHubLogin:
    """One sign-in in progress: gh's code and address as soon as gh prints them, then "done" or "failed"."""

    def __init__(self, process: subprocess.Popen):
        self.process = process
        self.code = None
        self.url = "https://github.com/login/device"
        self.output = []
        self.state = "waiting"
        self.told = False   # the settings asked GitHub again after "done"
        self._printed = threading.Event()
        threading.Thread(target=self._follow, daemon=True).start()

    def _follow(self):
        for line in self.process.stdout:
            self.output.append(line.rstrip())
            if (code := _DEVICE_CODE.search(line)):
                self.code = code.group(1)
            if (url := _DEVICE_URL.search(line)):
                self.url = url.group(1)
            if self.code:
                self._printed.set()
        self.state = "done" if self.process.wait() == 0 else "failed"
        self._printed.set()

    def wait_for_code(self, seconds: float = 20) -> None:
        self._printed.wait(seconds)

    def as_dict(self) -> dict:
        return {"state": self.state, "code": self.code, "url": self.url,
                "message": "" if self.state != "failed" else "\n".join(self.output[-5:])}


# --- A bank folder ------------------------------------------------------------------------


def _git(args: list, cwd: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60)


def _count_questions(folder: str, layout: str) -> int:
    """
    How many questions the bank holds: the ones its Questions page lists, on the main branch as last
    downloaded (question_bank.list_question_files, no download). Counting the .xml files on disk said 103
    where the bank showed 96 (tester, 2026-12-04): a checked-out draft's files and other .xml files counted
    too. A folder with no main branch yet (a new clone) is counted on disk, as before.
    """
    from agents import question_bank
    try:
        return len(question_bank.list_question_files(folder, layout=layout, fetch=False))
    except Exception:  # noqa: BLE001 - no origin/main yet: the files on disk
        root = os.path.join(folder, "top" if layout == "gitsync" else "questions")
        count = 0
        for _, _, files in os.walk(root):
            count += sum(1 for name in files if name.endswith(".xml") and name != "gitsync_category.xml")
        return count


def inspect_folder(path: str, gh: Gh) -> dict:
    """
    Is `path` a bank this app can use? {state: notfound | notbank | nogithub | found, ...}:
    a git copy, with a GitHub address (origin), whether this account can
    save to it, its layout (a top/ folder means Moodle gitsync's), and how
    many questions it holds. Reads only; changes nothing.
    """
    if not path.strip().strip('"'):
        return {"state": "notfound", "path": ""}
    path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
    if not os.path.isdir(path):
        return {"state": "notfound", "path": path}
    try:
        top = _git(["rev-parse", "--show-toplevel"], cwd=path)
        if top.returncode != 0:
            return {"state": "notbank", "path": path}
        folder = os.path.normpath(top.stdout.strip())
        remote = _git(["remote", "get-url", "origin"], cwd=folder)
    except OSError as problem:
        raise HTTPException(502, f"The app couldn't start git, so it can't look inside the folder: {problem}")
    address = remote.stdout.strip() if remote.returncode == 0 else ""
    match = _GITHUB_REMOTE.search(address)
    here = local_github.is_ours(address) and os.path.isdir(address)   # a bank on this computer only
    if not match and not here:
        return {"state": "nogithub", "path": folder}
    repo = "" if here else f"{match.group(1)}/{match.group(2)}"
    layout = "gitsync" if os.path.isdir(os.path.join(folder, "top")) else "native"
    return {"state": "found", "path": folder, "repo": repo, "layout": layout,
            "count": _count_questions(folder, layout), "can_save": True if here else gh.can_save(repo),
            "name": os.path.basename(folder)}


# --- What is kept in the person's folder --------------------------------------------------


class DesktopSettings:
    """The person's settings files, in `data_dir`, and the services the routes use."""

    def __init__(self, data_dir: str, key_store: KeyStore, gh: Gh, key_checker: Callable = check_key,
                 idems_stack_url: str = "", update_check: Optional[UpdateCheck] = None):
        self.data_dir = data_dir
        # Is a newer version out? Asked once, then at most once a day (#57).
        self.update_check = update_check or UpdateCheck(APP_VERSION)
        self.key_store = key_store
        self.gh = gh
        self.key_checker = key_checker
        self.idems_stack_url = idems_stack_url
        self.login: Optional[GitHubLogin] = None
        self.jobs = {}
        self.lock = threading.Lock()
        self.example_lock = threading.Lock()   # two quick clicks make one example bank
        self._github = None                    # (login, problem), as GitHub last said; None while it hasn't answered
        self._github_answered: Optional[threading.Event] = None   # None: never asked
        self._github_lock = threading.Lock()
        self.banks_lock = threading.Lock()   # the list of banks is read, changed and written back: one change at a time

    def path(self, name: str) -> str:
        return os.path.join(self.data_dir, name)

    def ask_github(self) -> None:
        """Ask GitHub, in the background, who this computer is signed in as; github() answers it when it comes."""
        answered = threading.Event()
        with self._github_lock:
            self._github, self._github_answered = None, answered

        def ask():
            try:
                answer = self.gh.login_name()
            except Exception as problem:  # noqa: BLE001 - the page says it; the other settings still show
                answer = (None, str(problem)[:300] or "gh couldn't reach GitHub")
            with self._github_lock:
                if self._github_answered is answered:   # else asked again since (signed in or out): that answer counts
                    self._github = answer
            answered.set()

        threading.Thread(target=ask, name="who-on-github", daemon=True).start()

    def github(self, wait: float) -> Optional[tuple]:
        """
        (login, problem), or None when GitHub hasn't answered within `wait` seconds. Every page that shows a setting
        waited for GitHub, the first screen of all among them: two seconds online, twenty offline (2026-12-29).
        """
        if self._github_answered is None:
            self.ask_github()
        with self._github_lock:
            answer, answered = self._github, self._github_answered
        if answer is None and wait and answered.wait(wait):
            with self._github_lock:
                answer = self._github
        return answer

    def write_setting(self, name: str, value: Optional[str]) -> None:
        """One line of settings.env, and the same value in this process's environment; None removes it."""
        path = self.path(SETTINGS_FILE)
        drop_byte_order_mark(path)
        if value is None:
            if os.path.exists(path):
                unset_key(path, name, encoding="utf-8")
            os.environ.pop(name, None)
            return
        os.makedirs(self.data_dir, exist_ok=True)
        if not os.path.exists(path):
            open(path, "w", encoding="utf-8").close()
        set_key(path, name, value, quote_mode="never", encoding="utf-8")
        os.environ[name] = value

    def _read_json(self, name: str) -> dict:
        try:
            with open(self.path(name), encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_json(self, name: str, data: dict) -> None:
        os.makedirs(self.data_dir, exist_ok=True)
        temporary = self.path(name) + ".new"
        with open(temporary, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        replace_whole(temporary, self.path(name))

    def assistants(self) -> dict:
        return self._read_json(ASSISTANTS_FILE)

    def save_assistants(self, data: dict) -> None:
        self._write_json(ASSISTANTS_FILE, data)

    def setup_done(self) -> bool:
        return bool(self._read_json(APP_FILE).get("setup_done"))

    def mark_setup_done(self) -> None:
        self._write_json(APP_FILE, {**self._read_json(APP_FILE), "setup_done": True})

    def start_job(self, work: Callable) -> str:
        """Run `work()` in the background; it answers a dict that becomes the job's result. Answers the job's id."""
        job_id = uuid.uuid4().hex[:12]
        self.jobs[job_id] = {"state": "running"}

        def run():
            try:
                self.jobs[job_id] = {"state": "done", **work()}
            except Exception as problem:  # the page shows it; the server keeps running
                self.jobs[job_id] = {"state": "failed", "message": str(problem)[:500]}

        threading.Thread(target=run, daemon=True).start()
        return job_id


def save_enabled(settings: DesktopSettings, agent: str, on: bool) -> None:
    """One assistant switched on or off by an agent at the person's request (agents/assistant_switch.py), kept as Settings keeps it."""
    data = settings.assistants()
    data["enabled"] = {**(data.get("enabled") or {}), agent: on}
    if agent == "author":
        data.pop("author_enabled", None)  # the older field would otherwise still be read
    settings.save_assistants(data)


def apply_assistants(session, settings: DesktopSettings) -> None:
    """
    The person's own choice of model and effort per assistant (assistants.json),
    on a new sitting's settings, over what their keys recommend. A choice that
    is no longer valid (a model removed from the registry) is skipped, never
    fatal: the sitting then keeps the recommended one.
    """
    data = settings.assistants()
    for agent, choice in (data.get("agents") or {}).items():
        if agent not in agent_settings.AGENT_NAMES or not isinstance(choice, dict):
            continue
        try:
            if choice.get("model"):
                session.settings.set_model(agent, choice["model"])
            if choice.get("effort"):
                session.settings.set_effort(agent, choice["effort"])
        except ValueError:
            continue
    for agent, on in enabled_choices(data).items():
        session.settings.set_enabled(agent, on)
    if data.get("cache_ttl") in agent_settings.CACHE_TTLS:
        session.settings.set_cache_ttl(data["cache_ttl"])
    # Their usual choice, not something said in this conversation: a pipeline's own models go over it.
    session.settings.settled()


# --- Request bodies -------------------------------------------------------------------------


class KeyBody(BaseModel):
    provider: str
    key: str


class FolderBody(BaseModel):
    path: str


class AddBankBody(BaseModel):
    path: str
    name: str = ""


class CloneBody(BaseModel):
    repo: str
    folder: str
    name: str = ""


class CreateBody(BaseModel):
    owner: str
    name: str
    private: bool = True
    folder: str


class HereBody(BaseModel):
    name: str


class PublishBody(BaseModel):
    owner: str
    repo: str
    private: bool = True


class SwitchBody(BaseModel):
    on: bool


class StackBody(BaseModel):
    url: Optional[str] = None   # None: IDEMS's STACK server


class OpenBankBody(BaseModel):
    url: Optional[str] = None   # None or "": the default, IDEMS's repo (agents/open_bank.py's DEFAULT_URL)


class CommunityBanksBody(BaseModel):
    # None: ours (definitions/banks/community_banks.json); []: none; else these addresses.
    urls: Optional[list] = None


class AssistantChoice(BaseModel):
    model: str
    effort: Optional[str] = None


class ModelBody(BaseModel):
    model: str


class AssistantsBody(BaseModel):
    agents: dict[str, AssistantChoice] = {}
    enabled: dict[str, bool] = {}               # per switchable assistant
    author_enabled: Optional[bool] = None       # the older form, still read
    cache_ttl: Optional[str] = None


class MoodleBody(BaseModel):
    import_url: str = ""


class MoodleSite(BaseModel):
    name: str = ""
    import_url: str = ""


class MoodlesBody(BaseModel):
    """Settings › Moodle: the person's Moodles, the first used first (agents/moodle_sites.py)."""

    moodles: list[MoodleSite] = []


class BatchesBody(BaseModel):
    """Settings > Assistants, Batches: how many questions at once (no spending cap: Michele, 2026-11-01)."""

    max_runs: int


class PipelineBody(BaseModel):
    """The Pipeline page's Use this one (2026-11-09): the pipeline new conversations use (agents/pipelines.py)."""

    name: str


class WebBody(BaseModel):
    """Settings > Internet (agents/web_access.py): "ask", "on" or "off"."""

    mode: str


class ReportingBody(BaseModel):
    """Settings > Reports (agents/reporting.py): what the assistants do with a problem every user would hit."""

    issues: str = "auto"
    upstream: str = "draft"
    fixes: str = "auto"
    repo: str = ""


# --- The routes -------------------------------------------------------------------------------

# How long the settings wait for GitHub to say who is signed in, before they show without it.
GITHUB_PATIENCE_SECONDS = 1.0

NO_GIT = ("The app couldn't start git, which keeps every version of your questions. On a Mac, open Terminal, type "
          "xcode-select --install, choose Install, and try again when it has finished. On Linux, install git.")


def bank_folder() -> str:
    """Where a new or copied bank goes unless the person picks another folder."""
    return os.path.join(os.path.expanduser("~"), "Documents", "STACK banks")


def _banks() -> list:
    """
    The person's banks: question_banks.json only (no QUESTION_BANK_ROOT
    fallback in the desktop app). No file means no banks; a file that can't
    be read is an error (409), so nothing is ever saved over a list someone
    could still mend (review, 2026-10-08).
    """
    if not os.path.exists(question_banks._config_path()):
        return []
    try:
        return question_banks.list_known_banks()
    except RuntimeError as problem:
        raise HTTPException(409, f"Your list of banks can't be read, so nothing was changed. {problem}") from None


def _banks_or_problem() -> tuple:
    """(the banks, or [] and the reason they can't be read), for what only shows them."""
    try:
        return _banks(), None
    except HTTPException as problem:
        return [], problem.detail


def settings_routes(guard: Callable, settings: DesktopSettings) -> APIRouter:
    router = APIRouter(prefix="/api/settings")
    read, write = guard("settings.read", "workspace"), guard("settings.write", "workspace")

    def forget_bank_cache(request: Request) -> None:
        """The bank browser keeps each bank it opened; after a change to the list it must look again."""
        request.app.state.browsers.clear()

    def summary(request: Request) -> dict:
        who = settings.github(wait=GITHUB_PATIENCE_SECONDS)
        login, problem = who or (None, None)
        banks, banks_problem = _banks_or_problem()
        recommended = agent_settings.recommended_for_keys(os.environ)
        stack_url = os.environ.get("STACK_API_URL") or settings.idems_stack_url
        return {
            "setup_done": settings.setup_done(),
            "ai": {
                "providers": [{"id": pid, "name": spec["name"], "short": spec["short"], "env": spec["env"],
                               "first_run": spec["first_run"], "saved": settings.key_store.saved(spec["env"]),
                               **one_key_models(pid)}
                              for pid, spec in PROVIDERS.items()],
                "setup": {agent: {"model": s.model, "effort": s.effort} for agent, s in recommended.items()},
            },
            # `asking`: GitHub hasn't answered yet, so "not signed in" isn't known either; the page asks again.
            "github": {"login": login, "problem": problem, "asking": who is None},
            # `here`: on this computer only, not on GitHub (agents/computer_banks.py).
            "banks": [{"name": b.name, "path": b.path, "layout": b.layout, "default": i == 0,
                       "here": computer_banks.is_on_this_computer(b.path)}
                      for i, b in enumerate(banks)],
            "banks_problem": banks_problem,
            "stack": {"url": stack_url, "idems_url": settings.idems_stack_url,
                      "is_idems": stack_url.rstrip("/") == settings.idems_stack_url.rstrip("/"),
                      "edinburgh_url": EDINBURGH_STACK_API_URL,
                      "is_edinburgh": stack_url.rstrip("/") == EDINBURGH_STACK_API_URL,
                      "is_here": stack_url.rstrip("/") == local_stack.ADDRESS, "here": local_stack.view(),
                      "idle_checks": idle_checks.wanted()},   # agents/idle_checks.py; never on the two shared servers
            # The shared bank of questions and plans the Planner and the AI author start from
            # (agents/open_bank.py): its address and folder, whether it is being copied or updated, when it
            # last was, and what is missing when it can't be read.
            "open_bank": open_bank_view(),
            # The community banks read beside it (agents/community_banks.py): each one's state.
            "community_banks": community_view(),
            "moodle": {"import_url": moodle_sites.first_import_url() or "", "moodles": moodle_sites.list_moodles()},
            "batches": {"max_runs": batch.max_runs(), "default_max_runs": batch.DEFAULT_MAX_RUNS},
            "web": {"mode": web_access.mode(), "search": web_access.search_provider()},
            "reporting": {"issues": reporting.issue_mode(), "upstream": reporting.upstream_mode(), "fixes": reporting.fix_mode(),
                          "repo": reporting.main_repo(), "default_repo": reporting.MAIN_REPO},
            "computer": {"version": APP_VERSION, "data_dir": settings.data_dir,
                         "logs": settings.path("logs"),
                         # Where a copied or new bank goes unless the person picks another folder.
                         "bank_folder": bank_folder()},
        }

    @router.get("")
    def read_settings(request: Request, allowed=Depends(read)):
        return summary(request)

    # --- AI keys ---

    def provider_spec(provider: str) -> dict:
        if provider not in PROVIDERS:
            raise HTTPException(422, f"There's no AI provider called {provider!r} here.")
        return PROVIDERS[provider]

    @router.post("/keys")
    def save_key(body: KeyBody, allowed=Depends(write)):
        spec = provider_spec(body.provider)
        key = body.key.strip()
        if not key:
            raise HTTPException(422, "Paste the key first.")
        if re.search(r"[\s\x00-\x1f\x7f]", key):
            raise HTTPException(422, "The key has a space or a line break inside it: paste it again, all on one line.")
        state, detail = settings.key_checker(body.provider, key)
        if state == "works":
            settings.key_store.save(spec["env"], key)
            live_prices.key_changed()
        return {"state": state, "detail": detail}

    @router.post("/keys/{provider}/test")
    def test_key(provider: str, allowed=Depends(write)):
        spec = provider_spec(provider)
        key = os.environ.get(spec["env"])
        if not key:
            raise HTTPException(404, f"There's no {spec['name']} key to test.")
        state, detail = settings.key_checker(provider, key)
        return {"state": state, "detail": detail}

    @router.delete("/keys/{provider}")
    def delete_key(provider: str, allowed=Depends(write)):
        settings.key_store.delete(provider_spec(provider)["env"])
        live_prices.key_changed()
        return {"deleted": True}

    # --- GitHub ---

    @router.get("/github")
    def github(allowed=Depends(read)):
        settings.ask_github()
        login, problem = settings.github(wait=25) or (None, "GitHub didn't answer.")
        return {"login": login, "problem": problem}

    @router.post("/github/login")
    def github_login(allowed=Depends(write)):
        with settings.lock:
            if settings.login is None or settings.login.state != "waiting":
                try:
                    settings.login = GitHubLogin(settings.gh.start_login())
                except OSError as problem:
                    raise HTTPException(502, f"The app couldn't start gh: {problem}") from None
            login = settings.login
        login.wait_for_code()
        return login.as_dict()

    @router.get("/github/login")
    def github_login_state(allowed=Depends(read)):
        if settings.login is None:
            raise HTTPException(404, "No sign-in has been started.")
        if settings.login.state == "done" and not settings.login.told:
            settings.login.told = True
            settings.ask_github()   # who they are now, before the page reads the settings again
        return settings.login.as_dict()

    @router.post("/github/logout")
    def github_logout(allowed=Depends(write)):
        login, _ = settings.gh.login_name()
        if login is None:
            return {"login": None}
        out = settings.gh.logout(login)
        if out.returncode != 0:
            raise HTTPException(502, (out.stderr or out.stdout).strip()[:300] or "gh couldn't sign out.")
        settings.ask_github()
        return {"login": None}

    @router.get("/github/repos")
    def github_repos(allowed=Depends(read)):
        try:
            return {"repos": settings.gh.repos(), "orgs": settings.gh.orgs()}
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as problem:
            raise HTTPException(502, str(problem)) from None

    # --- Banks ---

    def check_new_bank(banks: list, name: str, path: str) -> str:
        """The bank's name, trimmed, if neither it nor its folder is one of `banks` already; 422 or 409 otherwise."""
        name = (name or "").strip()
        if not name:
            raise HTTPException(422, "Give the bank a name.")
        if any(b.name.strip().lower() == name.lower() for b in banks):
            raise HTTPException(409, f"You already have a bank called {name!r} here: choose another name.")
        if any(os.path.normcase(os.path.abspath(b.path)) == os.path.normcase(path) for b in banks):
            raise HTTPException(409, "That folder is already one of your banks.")
        return name

    def add_bank(found: dict, name: str) -> dict:
        with settings.banks_lock:
            banks = _banks()
            name = check_new_bank(banks, name or found.get("name"), found["path"])
            banks.append(BankInfo(name=name, path=found["path"], layout=found["layout"]))
            question_banks.save_known_banks(banks)
        # The name chosen last: `found` holds the folder's suggested one, which overwrote it (2026-10-08).
        return {**found, "name": name}

    @router.post("/banks/inspect")
    def inspect(body: FolderBody, allowed=Depends(read)):
        return inspect_folder(body.path, settings.gh)

    @router.post("/banks", status_code=201)
    def add_folder(body: AddBankBody, request: Request, allowed=Depends(write)):
        found = inspect_folder(body.path, settings.gh)
        if found["state"] != "found":
            raise HTTPException(422, {"notfound": "There's no such folder.", "notbank": "This folder isn't a bank: it isn't a git copy of a repository.",
                                      "nogithub": "This bank isn't on GitHub: its git copy has no GitHub address."}[found["state"]])
        added = add_bank(found, body.name)
        forget_bank_cache(request)
        return added

    @router.delete("/banks/{name}")
    def remove_bank(name: str, request: Request, allowed=Depends(write)):
        with settings.banks_lock:
            banks = _banks()
            kept = [b for b in banks if b.name != name]
            if len(kept) == len(banks):
                raise HTTPException(404, f"There's no bank called {name!r} here.")
            question_banks.save_known_banks(kept)
        forget_bank_cache(request)
        return {"removed": name}

    @router.post("/banks/{name}/default")
    def make_default(name: str, request: Request, allowed=Depends(write)):
        with settings.banks_lock:
            banks = _banks()
            first = [b for b in banks if b.name == name]
            if not first:
                raise HTTPException(404, f"There's no bank called {name!r} here.")
            question_banks.save_known_banks(first + [b for b in banks if b.name != name])
        forget_bank_cache(request)
        return {"default": name}

    def new_folder(folder: str) -> str:
        if not folder.strip().strip('"'):
            raise HTTPException(422, "Choose the folder to put the bank in.")
        folder = os.path.abspath(os.path.expanduser(folder.strip().strip('"')))
        if os.path.exists(folder) and os.listdir(folder):
            raise HTTPException(409, "That folder already exists and isn't empty: choose a new one.")
        return folder

    @router.post("/banks/clone", status_code=202)
    def clone(body: CloneBody, request: Request, allowed=Depends(write)):
        folder = new_folder(body.folder)
        name = check_new_bank(_banks(), body.name or body.repo.split("/")[-1], folder)   # before the copy, not after

        def work():
            os.makedirs(os.path.dirname(folder), exist_ok=True)
            out = settings.gh.clone(body.repo, folder)
            if out.returncode != 0:
                raise RuntimeError((out.stderr or out.stdout).strip()[-500:] or "The copy stopped.")
            added = add_bank(inspect_folder(folder, settings.gh), name)
            forget_bank_cache(request)
            return {"bank": added}

        return {"job": settings.start_job(work)}

    @router.post("/banks/create", status_code=202)
    def create(body: CreateBody, request: Request, allowed=Depends(write)):
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", body.name) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", body.owner):
            raise HTTPException(422, "Use only letters, digits, dots, dashes and underscores in the name.")
        folder = new_folder(body.folder)
        check_new_bank(_banks(), body.name, folder)   # before GitHub makes the repository, not after
        repo = f"{body.owner}/{body.name}"

        def work():
            made = settings.gh.create(repo, body.private)
            if made.returncode != 0:
                text = (made.stderr or made.stdout).strip()
                if "already exists" in text.lower():
                    return {"taken": True}
                raise RuntimeError(text[-500:] or "GitHub didn't create it.")
            os.makedirs(os.path.dirname(folder), exist_ok=True)
            out = settings.gh.clone(repo, folder)
            if out.returncode != 0:
                raise RuntimeError((out.stderr or out.stdout).strip()[-500:] or "Created on GitHub, but the copy stopped.")
            added = add_bank(inspect_folder(folder, settings.gh), body.name)
            forget_bank_cache(request)
            return {"bank": added}

        return {"job": settings.start_job(work)}

    # --- Banks on this computer only: no account needed (agents/computer_banks.py) ---

    def made_here(request: Request, name: str, make: Callable) -> dict:
        """The bank `make(its name)` writes, in the person's list; when git can't, what stopped it, in words."""
        taken, free, number = {b.name.strip().lower() for b in _banks()}, name, 2
        while free.lower() in taken:
            free, number = f"{name} {number}", number + 1
        try:
            folder = make(free)
        except FileNotFoundError:
            raise HTTPException(502, NO_GIT) from None
        except (RuntimeError, OSError) as problem:
            words = str(problem)
            raise HTTPException(502, NO_GIT if "xcode-select" in words or "xcrun" in words else words[-500:]) from None
        added = add_bank({"path": folder, "layout": "native"}, free)
        forget_bank_cache(request)
        return {"name": added["name"], "path": added["path"]}

    @router.post("/banks/example", status_code=201)
    def example_bank(request: Request, allowed=Depends(write)):
        """The example bank, made once: while it is in the list, asking again answers that one."""
        with settings.example_lock:
            home = settings.path("example_bank")
            for bank in _banks():
                if os.path.normcase(os.path.dirname(os.path.abspath(bank.path))) == os.path.normcase(os.path.abspath(home)):
                    return {"name": bank.name, "path": bank.path, "first": computer_banks.EXAMPLE_FIRST}
            made = made_here(request, computer_banks.EXAMPLE_NAME, lambda name: computer_banks.make_example(
                os.path.join(home, name), settings.path("previews")))
            return {**made, "first": computer_banks.EXAMPLE_FIRST}

    @router.post("/banks/here", status_code=201)
    def bank_here(body: HereBody, request: Request, allowed=Depends(write)):
        name = " ".join(body.name.split())
        if not name or len(name) > 80 or any(sign in name for sign in '\\/:*?"<>|') or name.strip(".") != name:
            raise HTTPException(422, 'Give the bank a name, without \\ / : * ? " < > | or a dot at the ends.')
        return made_here(request, name, lambda name: computer_banks.make(name, os.path.join(bank_folder(), name)))

    @router.post("/banks/{name}/publish", status_code=202)
    def publish_bank(name: str, body: PublishBody, request: Request, allowed=Depends(write)):
        """Put a bank of this computer on GitHub, with its drafts and issues."""
        bank = next((b for b in _banks() if b.name == name), None)
        if bank is None:
            raise HTTPException(404, f"There's no bank called {name!r} here.")
        if not computer_banks.is_on_this_computer(bank.path):
            raise HTTPException(409, "This bank is on GitHub already.")
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", body.repo) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", body.owner):
            raise HTTPException(422, "Use only letters, digits, dots, dashes and underscores in the name.")
        if any(s["state"] not in ENDED_STATES + (CREATED, WAITING_FOR_USER) for s in request.app.state.host.list(LOCAL_WORKSPACE_ID)):
            raise HTTPException(409, "An assistant is working: wait until it has finished, or stop it, then try again.")

        def work():
            try:
                done = computer_banks.publish(bank.path, f"{body.owner}/{body.repo}", body.private, settings.gh)
            except computer_banks.NameTaken:
                return {"taken": True}
            forget_bank_cache(request)
            return {"published": done}

        return {"job": settings.start_job(work)}

    @router.get("/jobs/{job_id}")
    def job(job_id: str, allowed=Depends(read)):
        if job_id not in settings.jobs:
            raise HTTPException(404, "There's no such job.")
        return settings.jobs[job_id]

    # --- STACK ---

    @router.put("/stack")
    def set_stack(body: StackBody, request: Request, allowed=Depends(write)):
        url = (body.url or "").strip().rstrip("/")
        if url and not re.fullmatch(r"https?://[^\s/]+\S*", url):   # whole address: a line break would add a line to settings.env
            raise HTTPException(422, "Type the STACK server's address, starting with http:// or https://.")
        settings.write_setting("STACK_API_URL", url or None)
        if not url:
            os.environ["STACK_API_URL"] = settings.idems_stack_url
        request.app.state.stack_api.base_url = os.environ["STACK_API_URL"].rstrip("/")
        return summary(request)["stack"]

    @router.post("/stack/here")
    def stack_here(request: Request, allowed=Depends(write)):
        """
        STACK put on this computer and used from now on (agents/local_stack.py), as a job: `says` and `share` while it goes.
        Until it answers the app keeps the server it had.
        """
        def work():
            def say(words: str, share: float) -> None:
                settings.jobs[started["job"]] = {"state": "running", "says": words, "share": round(share, 3)}
            local_stack.install(settings.data_dir, say)
            settings.write_setting("STACK_API_URL", local_stack.ADDRESS)
            request.app.state.stack_api.base_url = local_stack.ADDRESS
            return {}

        started: dict = {}
        ready = threading.Event()

        def when_named():
            ready.wait(5)
            return work()

        started["job"] = settings.start_job(when_named)
        ready.set()
        return started

    @router.delete("/stack/here")
    def stack_not_here(request: Request, allowed=Depends(write)):
        """Taken off this computer; the app goes back to IDEMS's server if it was in use."""
        used = local_stack.in_use()
        local_stack.remove()
        if used:
            settings.write_setting("STACK_API_URL", None)
            os.environ["STACK_API_URL"] = settings.idems_stack_url
            request.app.state.stack_api.base_url = os.environ["STACK_API_URL"].rstrip("/")
        return summary(request)["stack"]

    @router.put("/stack/idle-checks")
    def set_idle_checks(body: SwitchBody, request: Request, allowed=Depends(write)):
        settings.write_setting(idle_checks.SETTING, None if body.on else "off")
        return summary(request)["stack"]

    @router.post("/stack/test")
    def test_stack(body: Optional[StackBody] = None, allowed=Depends(read)):
        url = ((body.url if body else None) or os.environ.get("STACK_API_URL") or settings.idems_stack_url).rstrip("/")
        started = time.monotonic()
        if url == local_stack.ADDRESS:
            local_stack.again()
        try:
            requests.get(url, timeout=30, allow_redirects=False)
        except requests.RequestException as problem:
            return {"answered": False, "seconds": round(time.monotonic() - started, 1), "problem": str(problem)[:300]}
        return {"answered": True, "seconds": round(time.monotonic() - started, 1), "problem": ""}

    # --- The open bank ---

    def open_bank_view() -> dict:
        return {**open_bank.status(), "default_url": open_bank.DEFAULT_URL}

    @router.get("/open-bank")
    def get_open_bank(allowed=Depends(read)):
        return open_bank_view()

    @router.put("/open-bank")
    def set_open_bank(body: OpenBankBody, allowed=Depends(write)):
        """
        The open bank's address. Blank, or IDEMS's own, is the line's absence (the default). A login in the
        address is refused: settings.env is plain text, and git asks for the login and keeps it itself.
        A new address is copied at once, into a folder of its own; the old copy is left as it was.
        """
        url = (body.url or "").strip()
        if url and not re.fullmatch(r"https?://[^\s/]+/\S+", url):   # whole address, no line break
            raise HTTPException(422, f"Type the open bank's address, starting with https://, for example {open_bank.DEFAULT_URL}.")
        if url and "@" in url.split("/")[2]:   # the host part: https://name:secret@host/...
            raise HTTPException(422, "Leave the login out of the address: git asks for it once and keeps it.")
        settings.write_setting(open_bank.URL_ENV, None if url in ("", open_bank.DEFAULT_URL) else url)
        open_bank.refresh(force=True)
        return open_bank_view()

    @router.post("/open-bank/update")
    def update_open_bank(allowed=Depends(write)):
        """Copy the open bank now, or update it (Try again, Update now): in the background; the view says how it goes."""
        open_bank.refresh(force=True)
        return open_bank_view()

    # --- The community banks ---

    def community_view() -> dict:
        """Each bank's state, whether the list is ours or the person's, and ours (to go back to)."""
        setting = (os.environ.get(community_banks.URLS_ENV) or "").strip()
        return {"banks": community_banks.status(), "own_dirs": bool(community_banks.own_dirs()),
                "ours": not setting, "off": setting.lower() == community_banks.OFF,
                "default": community_banks.default_banks()}

    @router.get("/community-banks")
    def get_community_banks(allowed=Depends(read)):
        return community_view()

    @router.put("/community-banks")
    def set_community_banks(body: CommunityBanksBody, allowed=Depends(write)):
        """
        Which community banks are read: None, ours (the line's absence); [] none (off); else these addresses,
        each a whole https:// address with no login in it (settings.env is plain text; git keeps the login).
        A new address is copied at once, into a folder of its own; a copy no longer listed is left as it was.
        """
        if body.urls is None:
            settings.write_setting(community_banks.URLS_ENV, None)
        else:
            urls = [str(u).strip() for u in body.urls if str(u).strip()]
            for url in urls:
                if not re.fullmatch(r"https?://[^\s/,]+/[^\s,]+", url):
                    raise HTTPException(422, f"\"{url[:120]}\" isn't a bank's address: type it whole, starting with https://.")
                if "@" in url.split("/")[2]:
                    raise HTTPException(422, "Leave the login out of the address: git asks for it once and keeps it.")
            ours = [b["url"] for b in community_banks.default_banks()]
            value = None if urls == ours else (",".join(urls) if urls else community_banks.OFF)
            settings.write_setting(community_banks.URLS_ENV, value)
        community_banks.refresh(force=True)
        return community_view()

    @router.post("/community-banks/update")
    def update_community_banks(allowed=Depends(write)):
        """Copy the community banks now, or update them: in the background; the view says how it goes."""
        community_banks.refresh(force=True)
        return community_view()

    # --- The assistants ---

    def assistants_view() -> dict:
        live_prices.keep_fresh()
        recommended = agent_settings.recommended_for_keys(os.environ)
        chosen = settings.assistants()
        rows = []
        enabled = enabled_choices(chosen)
        for info in agent_registry.AGENTS:
            agent, name, role = info.name, info.title, info.role
            mine = (chosen.get("agents") or {}).get(agent) or {}
            current = {"model": mine.get("model") or recommended[agent].model,
                       "effort": mine.get("effort") or recommended[agent].effort}
            spec = model_registry.spec(current["model"]) if current["model"] in model_registry.known_ids() else None
            rows.append({"agent": agent, "name": name, "role": role, **current,
                         "can_switch_off": info.can_switch_off, "enabled": enabled.get(agent, True),
                         "off_means": info.off_means,
                         "efforts": list(spec.effort_levels) if spec else [],
                         "recommended": {"model": recommended[agent].model, "effort": recommended[agent].effort}})
        return {"agents": rows, "models": model_list.choices(), "prices_checked": live_prices.checked_on(),
                "typical": model_list.typical({row["agent"]: row["model"] for row in rows}), "suggested": model_list.suggested(os.environ),
                "author_enabled": enabled.get("author", True),
                "cache_ttl": chosen.get("cache_ttl") or agent_settings.DEFAULT_CACHE_TTL,
                "cache_ttls": list(agent_settings.CACHE_TTLS)}

    @router.get("/assistants")
    def get_assistants(allowed=Depends(read)):
        return assistants_view()

    @router.put("/assistants")
    def put_assistants(body: AssistantsBody, allowed=Depends(write)):
        known = set(agent_settings.AVAILABLE_MODELS)
        for agent, choice in body.agents.items():
            if agent not in agent_settings.AGENT_NAMES:
                raise HTTPException(422, f"There's no assistant called {agent!r}.")
            if choice.model not in known:
                raise HTTPException(422, f"There's no model called {choice.model!r}.")
            levels = model_registry.spec(choice.model).effort_levels
            if choice.effort and levels and choice.effort not in levels:
                raise HTTPException(422, f"{choice.model} has no {choice.effort!r} effort.")
        if body.cache_ttl and body.cache_ttl not in agent_settings.CACHE_TTLS:
            raise HTTPException(422, f"Prompt caching can be {', '.join(agent_settings.CACHE_TTLS)}.")
        enabled = dict(body.enabled)
        if body.author_enabled is not None and "author" not in enabled:
            enabled["author"] = body.author_enabled
        for agent in enabled:
            if agent not in agent_settings.TOGGLABLE_AGENTS:
                raise HTTPException(422, f"{AGENT_ROLES.get(agent, (agent,))[0]} can't be switched off.")
        settings.save_assistants({"agents": {a: c.model_dump() for a, c in body.agents.items()},
                                  "enabled": enabled,
                                  **({"cache_ttl": body.cache_ttl} if body.cache_ttl else {})})
        return assistants_view()

    @router.get("/spending")
    def spending(allowed=Depends(read)):
        """What the AI cost today and this month, in dollars, from the calls this computer made (the top bar)."""
        days, today = spent_by_day(), datetime.date.today().isoformat()
        return {"today": round(days.get(today, 0.0), 4), "month": round(sum(v for d, v in days.items() if d[:7] == today[:7]), 4)}

    @router.put("/model")
    def one_model(body: ModelBody, request: Request, allowed=Depends(write)):
        """Every assistant on one model, or each on the one recommended for it, from its next answer: kept as Settings keeps it,
        and on the conversations open now."""
        if body.model == model_list.RECOMMENDED:
            settings.save_assistants({k: v for k, v in settings.assistants().items() if k != "agents"})
            for session in request.app.state.host.open_sessions():
                for name, choice in agent_settings.recommended_for_keys(os.environ).items():
                    session.settings.set_model(name, choice.model)
            return assistants_view()
        if body.model not in agent_settings.AVAILABLE_MODELS:
            raise HTTPException(422, f"There's no model called {body.model!r}.")
        levels, before = model_registry.spec(body.model).effort_levels, settings.assistants()
        recommended, agents = agent_settings.recommended_for_keys(os.environ), {}
        for name in agent_settings.AGENT_NAMES:
            effort = ((before.get("agents") or {}).get(name) or {}).get("effort") or recommended[name].effort
            agents[name] = {"model": body.model, "effort": effort if not levels or effort in levels else model_registry.default_effort(body.model)}
        settings.save_assistants({**before, "agents": agents})
        for session in request.app.state.host.open_sessions():
            session.settings.all_on(body.model)
        return assistants_view()

    @router.post("/assistants/reset")
    def reset_assistants(allowed=Depends(write)):
        settings.save_assistants({})
        return assistants_view()

    @router.put("/batches")
    def set_batches(body: BatchesBody, allowed=Depends(write)):
        """At most this many of a batch's questions at once (session 5)."""
        if not 1 <= body.max_runs <= 20:
            raise HTTPException(422, "A batch runs from 1 to 20 questions at once.")
        settings.write_setting(batch.MAX_RUNS_ENV,
                               None if body.max_runs == batch.DEFAULT_MAX_RUNS else str(body.max_runs))
        return {"max_runs": batch.max_runs()}

    @router.put("/pipeline")
    def set_pipeline(body: PipelineBody, allowed=Depends(write)):
        """
        The pipeline new conversations use (the Pipeline page's Use this one, 2026-11-09). One that can't
        be read is refused with the reason, and nothing is written. Ours is the line's absence, so a
        settings.env from before pipelines reads the same.
        """
        try:
            chosen = pipelines.get(body.name)
        except pipelines.PipelineProblem as problem:
            raise HTTPException(422, str(problem)) from None
        settings.write_setting(pipelines.CHOSEN_ENV, None if chosen.name == pipelines.DEFAULT else chosen.name)
        return {"name": pipelines.chosen_name()}

    # --- Moodle, the first run, this computer ---

    @router.put("/moodle")
    def set_moodle(body: MoodleBody, allowed=Depends(write)):
        """The older single import page: the list becomes that one Moodle (or none)."""
        url = body.import_url.strip()
        try:
            saved = moodle_sites.save_moodles([{"name": "", "import_url": url}] if url else [])
        except moodle_sites.MoodleRefused:
            raise HTTPException(422, "Paste your Moodle import page's whole address, starting with https://.") from None
        settings.write_setting(moodle_sites.OLD_SETTING, None)
        return {"import_url": saved[0]["import_url"] if saved else ""}

    @router.put("/moodles")
    def set_moodles(body: MoodlesBody, allowed=Depends(write)):
        """
        The person's Moodles, in their order (the first is used first). Refused,
        with nothing saved, for a row with no import page, an address that isn't
        one, or two with one name. The older MOODLE_IMPORT_URL line goes: the
        list holds it now.
        """
        try:
            saved = moodle_sites.save_moodles([m.model_dump() for m in body.moodles])
        except moodle_sites.MoodleRefused as refused:
            raise HTTPException(422, str(refused)) from None
        settings.write_setting(moodle_sites.OLD_SETTING, None)
        return {"moodles": saved}

    @router.put("/web")
    def set_web(body: WebBody, allowed=Depends(write)):
        """Settings > Internet, and the chat's card: whether the assistants may go online."""
        if body.mode not in web_access.MODES:
            raise HTTPException(422, "Choose one of the options shown.")
        settings.write_setting(web_access.SETTING, None if body.mode == "ask" else body.mode)
        return {"mode": web_access.mode()}

    @router.put("/reporting")
    def set_reporting(body: ReportingBody, allowed=Depends(write)):
        """Settings > Reports: automatic by default; each choice one line of settings.env."""
        if (body.issues not in reporting.ISSUE_MODES or body.upstream not in reporting.UPSTREAM_MODES
                or body.fixes not in ("auto", "off")):
            raise HTTPException(422, "Choose one of the options shown.")
        repo = body.repo.strip()
        if repo and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise HTTPException(422, "Write the repository as owner/name, for example MichelePancera/STACKER.")
        settings.write_setting("REPORT_ISSUES", None if body.issues == "auto" else body.issues)
        settings.write_setting("REPORT_UPSTREAM", None if body.upstream == "draft" else body.upstream)
        settings.write_setting("REPORT_FIXES", None if body.fixes == "auto" else body.fixes)
        settings.write_setting("REPORT_REPO", None if repo in ("", reporting.MAIN_REPO) else repo)
        return {"issues": reporting.issue_mode(), "upstream": reporting.upstream_mode(), "fixes": reporting.fix_mode(),
                "repo": reporting.main_repo()}

    @router.post("/setup/done")
    def setup_done(allowed=Depends(write)):
        settings.mark_setup_done()
        return {"setup_done": True}

    @router.get("/update")
    def update(allowed=Depends(read)):
        """Whether a newer version is on the Releases page: {"version", "newest", "url", "download", "known"} (#57)."""
        return settings.update_check.status()

    @router.get("/computer/report")
    def report(allowed=Depends(read)):
        """What to paste into a bug report: versions, the STACK server, the end of the log. Never a key (the log holds none)."""
        lines = [f"{APP_NAME} {APP_VERSION}", f"System: {platform.platform()}",
                 f"STACK server: {os.environ.get('STACK_API_URL', '')}",
                 f"AI keys: {', '.join(p for p, s in PROVIDERS.items() if settings.key_store.saved(s['env'])) or 'none'}",
                 f"Banks: {len(_banks_or_problem()[0])}", "", "Last lines of the log:"]
        try:
            with open(settings.path(os.path.join("logs", "server.log")), encoding="utf-8", errors="replace") as f:
                lines += f.read().splitlines()[-200:]
        except OSError:
            lines.append("(no log yet)")
        text = "\n".join(lines)
        for spec in PROVIDERS.values():   # belt and braces: a key never leaves in a report
            key = os.environ.get(spec["env"])
            if key:
                text = text.replace(key, "[key]")
        return {"text": text}

    return router
