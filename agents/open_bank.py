"""
The open bank: one shared repo of questions with their plans, which every STACKER clones, so the Planner and
the Author can start from a question or a plan that already exists (Michele, 2026-11-26; PROJECT_LOG.md of
that day).

WHAT IT HOLDS. A native bank (agents/question_bank.py's layout): a folder per question under questions/, with
the question's XML (import-safe), its plan (`<name>_description.md`, the plan as the Planner writes one) and
its log (`<name>_logs.md`, where the question came from, its licence and what was done to it). Seeded from
STACK's question library without HELM (CC BY-NC, issue #52) by tools/build_open_bank.py; people add to it
as they work, once that is built: a question the person makes a Community question (agents/question_sharing.py,
2026-11-29) is prepared as a contribution on their computer and sent from there (agents/open_bank_contributions.py), never
written into this copy. Only the person's Community choice sends one of their questions here. A question sent as a
pull request, once accepted, brings its index entry in a file of its own (index/added/), so two waiting ones never
change the same file.

ITS INDEX. index/plan_library.json, committed in the repo: one plan library entry per question
(agents/plan_library.py's PlanEntry, with `path`), so a STACKER that clones the repo has the library at once,
with nothing to build. Beside it index/examples_catalog.json, the same questions as the Author's examples
(agents/examples_catalog.py's Example records). The person's own banks are indexed on their machine, never
here (agents/plan_library.py's private index).

WHERE IT IS. Its address is part of STACKER: OPEN_BANK_URL, IDEMS's repo on GitHub (DEFAULT_URL) when blank or unset,
editable in the desktop app's Settings > Banks or in .env (Michele, 2026-11-26: "shouldn't the link to the
bank just be part of Stacker? Editable, of course."). STACKER keeps its own copy of it (a git clone) in a
folder of its own, OPEN_BANK_HOME: the desktop app's data folder (webapp/server/desktop.py sets it), else
~/.stacker/open-bank in the person's home. The home folder rather than this project's: every copy of the
project on a computer (worktrees, the CLI plugin) then shares one copy of the bank, and nothing of it is ever
inside a repo where a stray `git add` could pick it up. Each address gets its own folder there, so a changed
address is copied anew and the old copy is left as it was.
OPEN_BANK_URL=off switches the copying off (no open bank unless OPEN_BANK_DIR names one): tests/conftest.py and
the stand-in set it, so even a server a test starts as a program of its own never reaches the network.
OPEN_BANK_DIR, when set, wins: a copy of the person's own (a developer's clone, where tools/build_open_bank.py
writes). STACKER only reads that one, never copies into it or updates it: it is the person's to pull.

KEEPING IT UP TO DATE (refresh()). When it is first needed (open_bank_dir() and status() with the process's
own settings, which is how the plan library and the examples catalog ask) and when a server starts, STACKER
copies the bank in the background if it isn't there yet, and otherwise updates it (git pull, fast-forward
only) at most once a day. Nothing ever waits for it: a plan made while the copy is under way plans without
it, and status() says so. git runs with no way to ask anything (GIT_TERMINAL_PROMPT=0, standard input
closed) and with a time limit, so it can never hang. A copy that fails says why in plain words; an update that fails, or one refused because the copy has
changes of its own, keeps the copy as it is and says so: nothing in it is ever thrown away.
"""

import json
import os
import re
import subprocess
import threading
import time
from typing import Callable, Optional
from urllib.parse import urlsplit, urlunsplit

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPEN_BANK_ENV = "OPEN_BANK_DIR"            # a copy of the person's own: read, never touched
URL_ENV = "OPEN_BANK_URL"                  # where STACKER copies it from
HOME_ENV = "OPEN_BANK_HOME"                # where STACKER keeps the copies it makes
INDEX_RELATIVE = os.path.join("index", "plan_library.json")
CATALOG_RELATIVE = os.path.join("index", "examples_catalog.json")
ADDED_RELATIVE = os.path.join("index", "added")   # one file per question sent in: {"entry", "example", "quality"}
QUESTIONS_FOLDER = "questions"
# The open bank's repo on GitHub, public since 2026-12-01 so every installed copy reads it with no login, and
# sends to it with the GitHub sign-in the app already has (PROJECT_LOG.md of that day).
REPO = "IDEMSInternational/STACKER-open-bank"
DEFAULT_URL = f"https://github.com/{REPO}.git"
OFF = "off"                   # OPEN_BANK_URL=off: never copied nor updated

UPDATE_EVERY = 24 * 3600      # an update at most once a day
RETRY_AFTER = 3600            # after a failure, the next try by itself an hour later (Try again: at once)
COPY_SECONDS = 900            # the longest a first copy may take before git is stopped
UPDATE_SECONDS = 300
# The return codes the runner gives when git couldn't run at all (127, as a shell says) or was stopped (124).
GIT_MISSING, GIT_STOPPED = 127, 124


# --- Where it is ------------------------------------------------------------------------------------

def _environ(environ: Optional[dict]) -> dict:
    """The settings to read: those given (a test's), else this process's, with this project's .env."""
    if environ is None:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
        return os.environ
    return environ


def open_bank_url(environ: Optional[dict] = None) -> str:
    """
    The address STACKER copies the open bank from: OPEN_BANK_URL, or IDEMS's repo when that is blank (as
    Settings saves the default: no line at all). "" when it is OFF.
    """
    url = (_environ(environ).get(URL_ENV) or "").strip() or DEFAULT_URL
    return "" if url.lower() == OFF else url


def shown_url(url: str) -> str:
    """The address without a login in it (https://name:secret@host/...), for the screen and folder names."""
    parts = urlsplit(url)
    if "@" not in parts.netloc:
        return url
    return urlunsplit(parts._replace(netloc=parts.netloc.rsplit("@", 1)[1]))


def own_dir(environ: Optional[dict] = None) -> str:
    """OPEN_BANK_DIR: the person's own copy, or "" when STACKER keeps its own."""
    return (_environ(environ).get(OPEN_BANK_ENV) or "").strip()


def copies_home(environ: Optional[dict] = None) -> str:
    """The folder that holds the copies STACKER makes: OPEN_BANK_HOME, else ~/.stacker/open-bank."""
    return (_environ(environ).get(HOME_ENV) or "").strip() or os.path.join(os.path.expanduser("~"), ".stacker",
                                                                           "open-bank")


def folder_name(url: str) -> str:
    """
    One folder per address, so a different address never shares a copy: the repo's name, then a short
    fingerprint of the whole address ("STACKER-open-bank-1a2b3c4d"; the record beside it names the address).
    """
    import hashlib
    shown = shown_url(url).strip()
    name = re.sub(r"\.git$", "", urlsplit(shown).path.rstrip("/").rsplit("/", 1)[-1]) or "open-bank"
    return f"{_slug(name)}-{hashlib.sha1(shown.encode('utf-8')).hexdigest()[:8]}"


def managed_dir(environ: Optional[dict] = None) -> str:
    """STACKER's own copy of the bank at OPEN_BANK_URL (which may not be there yet); "" when copying is off."""
    environ = _environ(environ)
    url = open_bank_url(environ)
    return os.path.join(copies_home(environ), folder_name(url)) if url else ""


def open_bank_dir(environ: Optional[dict] = None) -> str:
    """
    The open bank's folder to read: OPEN_BANK_DIR when set, else STACKER's own copy (maybe not there yet:
    every reader checks its files). Asked with the process's own settings (no `environ`), it also wakes
    refresh() in the background, a check in memory most times, so the first need copies the bank and a
    long-running app keeps it up to date.
    """
    real = environ is None
    environ = _environ(environ)
    own = own_dir(environ)
    if own:
        return own
    if real and open_bank_url(environ):
        refresh_in_background()
    return managed_dir(environ)


def index_path(bank_dir: str) -> str:
    return os.path.join(bank_dir, INDEX_RELATIVE)


def catalog_path(bank_dir: str) -> str:
    return os.path.join(bank_dir, CATALOG_RELATIVE)


def added(bank_dir: str) -> list:
    """The questions sent in since the index was built, from index/added/ (a file that can't be read is left out)."""
    from agents.question_bank import _long_path
    folder = os.path.join(bank_dir, ADDED_RELATIVE)
    found = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    for name in names:
        if not name.endswith(".json"):
            continue
        try:
            with open(_long_path(os.path.join(folder, name)), encoding="utf-8") as f:
                item = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(item, dict) and isinstance(item.get("entry"), dict) and item["entry"].get("id"):
            found.append(item)
    return found


# --- Running git ------------------------------------------------------------------------------------

GIT = ["git", "-c", "core.longpaths=true"]   # a question's folder can be deep: Windows' 260 characters


def git_environment(base: Optional[dict] = None) -> dict:
    """
    git's environment for the copy and the update: never a question to anyone (no terminal prompt, Git
    Credential Manager's window off, ssh in batch mode), and git's messages in English whatever the
    computer's language, since describe() reads them. The login comes from git's credential helper.
    """
    env = dict(os.environ if base is None else base)
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", LC_ALL="C")
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    return env


def run_git(command: list, cwd: str, env: dict, timeout: float) -> subprocess.CompletedProcess:
    """
    Run git with its standard input closed and a time limit. git missing or stopped answers a result
    (GIT_MISSING, GIT_STOPPED) rather than raising, so the caller says it in words.
    """
    try:
        return subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        return subprocess.CompletedProcess(command, GIT_MISSING, "", "git: not found")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, GIT_STOPPED, "", f"stopped after {int(timeout)} seconds")


# The runner refresh() uses: tests/conftest.py puts one that refuses in its place, so no test reaches the network.
_runner: Callable = run_git


def _host(url: str) -> str:
    return urlsplit(shown_url(url)).hostname or "its server"


def _repo_path(url: str) -> str:
    path = urlsplit(shown_url(url)).path.strip("/")
    return re.sub(r"\.git$", "", path) or shown_url(url)


_LOGIN = re.compile(r"could not read (username|password)|terminal prompts disabled|authentication failed|"
                    r"unauthorized|access denied|permission denied \(publickey|repository not found|"
                    r"repository '[^']*' not found|returned error: 40[134]|http basic", re.I)
_NETWORK = re.compile(r"could not resolve host|failed to connect|couldn't connect|connection (timed out|refused|"
                      r"reset)|network is unreachable|unable to access|ssl|tls", re.I)
_NOT_FORWARD = re.compile(r"not possible to fast-forward|diverg|non-fast-forward", re.I)


def describe(result: subprocess.CompletedProcess, url: str, folder: str, what: str = "The open bank") -> str:
    """
    Why git failed, in words a person can act on (git's own last line when it is none of the known cases). `what`
    names the bank ("The open bank", or a community bank's, agents/community_banks.py).
    """
    the = what[:1].lower() + what[1:]
    text = f"{result.stderr or ''}\n{result.stdout or ''}".strip()
    host, shown = _host(url), shown_url(url)
    again = "then press Try again in Settings › Banks (STACKER also tries again by itself every hour)"
    if result.returncode == GIT_MISSING:
        return f"git isn't on this computer (or not where programs are found): install Git, {again}."
    if result.returncode == GIT_STOPPED:
        return f"git took too long reaching {host} and was stopped: check this computer's internet connection, {again}."
    if _LOGIN.search(text):
        own = (", or copy it yourself with git clone and name that folder in OPEN_BANK_DIR (README, step 3)"
               if what == "The open bank" else "")
        return (f"{what} couldn't be read from {host}: it is private there, or the address is wrong. Check the "
                f"address ({shown}) and that you have access to {_repo_path(url)}{own}, {again}.")
    if _NOT_FORWARD.search(text):
        return (f"The copy at {folder} has commits of its own that aren't in {the}, so it can't be "
                f"brought up to date by itself. Nothing in it was touched.")
    if _NETWORK.search(text):
        return f"{host} couldn't be reached: check this computer's internet connection, {again}."
    last = text.splitlines()[-1].strip() if text else f"it stopped with code {result.returncode}"
    return f"git said: {last[:300]}"


# --- Copying and updating it -----------------------------------------------------------------------

_lock = threading.Lock()
_busy = {}          # folder -> "copying" or "updating", while this process does it
_not_before = {}    # folder -> when refresh() next looks at the disk: most wake-ups stop here, in memory


def _state_path(folder: str) -> str:
    """What was last tried, beside the copy, never inside it (a file inside would count as a change of its own)."""
    return folder + ".json"


def read_state(folder: str) -> dict:
    """{"url", "tried", "updated", "problem"}: the last try's time, the last success's, and the last failure in words."""
    try:
        with open(_state_path(folder), encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_state(folder: str, state: dict) -> None:
    try:
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        temporary = f"{_state_path(folder)}.{os.getpid()}.new"
        with open(temporary, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(temporary, _state_path(folder))
    except OSError:
        pass   # the record only spaces the tries out: without it STACKER tries again sooner


def is_copy(folder: str) -> bool:
    return os.path.isdir(os.path.join(folder, ".git"))


def _remove(folder: str) -> None:
    """Delete a half-made copy (git's own files are read-only on Windows)."""
    import shutil
    import stat

    def writable_then_again(function, path, _error):
        os.chmod(path, stat.S_IWRITE)
        function(path)

    try:
        from agents.question_bank import _long_path
        if os.path.isdir(folder):
            shutil.rmtree(_long_path(folder), onexc=writable_then_again)
    except OSError:
        pass   # best effort: a file held open elsewhere must not hide git's own reason for a failure


def _sweep(folder: str, now: float) -> None:
    """Half copies left by a STACKER that stopped mid-copy (another process's): removed once surely abandoned."""
    home, name = os.path.split(folder)
    for entry in os.listdir(home) if os.path.isdir(home) else []:
        path = os.path.join(home, entry)
        try:
            stale = entry.startswith(name + ".copying-") and os.path.getmtime(path) < now - COPY_SECONDS
        except OSError:
            stale = False
        if stale:
            _remove(path)


def _copy(url: str, folder: str, runner: Callable, what: str = "The open bank") -> str:
    """
    The first copy: cloned into a folder beside, then renamed, so a copy cut off half-way (the app closed)
    never looks like the bank. Answers the problem in words, "" when it worked.
    """
    home = os.path.dirname(folder)
    os.makedirs(home, exist_ok=True)
    partial = f"{folder}.copying-{os.getpid()}"
    _remove(partial)
    _sweep(folder, time.time())
    result = runner([*GIT, "clone", "--quiet", "--", url, partial], home, git_environment(), COPY_SECONDS)
    if result.returncode != 0:
        _remove(partial)
        return f"{what} couldn't be copied to this computer. " + describe(result, url, folder, what)
    try:
        if os.path.isdir(folder) and not os.listdir(folder):
            os.rmdir(folder)        # an empty folder left by hand would stop the rename
        os.rename(partial, folder)
    except OSError as problem:
        _remove(partial)
        if not is_copy(folder):     # another STACKER on this computer may have made it first: then all is well
            return f"{what} was copied, but couldn't be put in {folder}: {problem}"
    return ""


def _update(url: str, folder: str, runner: Callable, what: str = "The open bank") -> str:
    """
    git pull, fast-forward only, and never over a change of the copy's own: those are refused, and the copy
    stays as it is. Answers the problem in words, "" when it worked (also when there was nothing new).
    """
    env = git_environment()
    changed = runner([*GIT, "status", "--porcelain", "--untracked-files=no"], folder, env, 60)
    if changed.returncode != 0:
        return f"{what} couldn't be updated: " + describe(changed, url, folder, what)
    if changed.stdout.strip():
        return (f"{what} wasn't updated: its copy at {folder} has changes of its own, and nothing in it "
                f"was touched. Keep them elsewhere and undo them there (git stash), and it updates again.")
    pulled = runner([*GIT, "pull", "--ff-only", "--quiet"], folder, env, UPDATE_SECONDS)
    if pulled.returncode != 0:
        return f"{what} couldn't be updated. " + describe(pulled, url, folder, what)
    return ""


def _start(work: Callable) -> None:
    """Run the copy or the update in the background (tests/conftest.py runs it in place, with no thread)."""
    threading.Thread(target=work, name="open-bank", daemon=True).start()


def refresh(environ: Optional[dict] = None, force: bool = False, runner: Optional[Callable] = None,
            now: Optional[float] = None, url: Optional[str] = None, folder: Optional[str] = None,
            what: str = "The open bank") -> str:
    """
    Copy STACKER's own copy of the open bank if it isn't there, or update it if it is due (once a day; an hour
    after a failure), in the background. `force` (Try again, a changed address): now, whatever the time.
    Answers what happened: "own" (OPEN_BANK_DIR, never touched), "off" (OPEN_BANK_URL=off), "busy" (already
    under way here), "not due", or "copying" / "updating" (started). `runner` and `now` are for the tests.
    With `url` and `folder`, that bank instead, named `what` in its messages: a community bank
    (agents/community_banks.py), copied and kept up to date the same way.
    """
    environ = _environ(environ)
    if url is None:
        if own_dir(environ):
            return "own"
        url, folder = open_bank_url(environ), managed_dir(environ)
    if not url:
        return "off"
    now = time.time() if now is None else now
    with _lock:
        if folder in _busy:
            return "busy"
        if not force and now < _not_before.get(folder, 0):
            return "not due"
        state = read_state(folder)
        there = is_copy(folder)
        wait = UPDATE_EVERY if there and not state.get("problem") else RETRY_AFTER
        if not force and now - float(state.get("tried") or 0) < wait:
            _not_before[folder] = float(state.get("tried") or 0) + wait
            return "not due"
        job = "updating" if there else "copying"
        _busy[folder] = job
        # The try is written before it starts, so another STACKER on this computer doesn't start one too.
        _write_state(folder, {**state, "url": shown_url(url), "tried": now})

    def work():
        problem = f"STACKER stopped while copying or updating {what[:1].lower() + what[1:]}."
        try:
            problem = (_update if there else _copy)(url, folder, runner or _runner, what)
        except OSError as error:   # a folder that can't be written: said like any other failure
            problem = f"{what} couldn't be copied or updated in {folder}: {error}"
        finally:
            with _lock:
                state = {**read_state(folder), "url": shown_url(url), "tried": now, "problem": problem}
                if not problem:
                    state["updated"] = now
                _write_state(folder, state)
                _busy.pop(folder, None)
                _not_before.pop(folder, None)

    _start(work)
    return job


def refresh_in_background() -> None:
    """
    The automatic wake-up (a reader's first need, a server starting): refresh() with the process's settings,
    never raising, since a plan must never fail because of it. tests/conftest.py makes it do nothing.
    """
    try:
        refresh()
    except Exception:   # noqa: BLE001 -- the bank is a help to a plan, never a reason for one to fail
        pass


# --- What a person sees ----------------------------------------------------------------------------

def _when(stamp) -> str:
    """A time kept in the record, as the screen shows it ("2026-11-26 14:05"), "" when there is none."""
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(stamp))) if stamp else ""
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def status(environ: Optional[dict] = None) -> dict:
    """
    Whether this STACKER can read the open bank, for what a person sees: the folder, the address, whether it
    is the person's own copy (OPEN_BANK_DIR), whether it is there with its index and catalog, `busy`
    ("copying", "updating" or ""), `updated` (the last copy or update that worked, "" when unknown),
    `update_problem` (the last update failed or was refused: the copy is still read, as it was), and
    `problem`, one sentence saying what keeps the bank from being read and how to fix it ("" when it can be).
    Only `problem` means the bank isn't searched (agents/similar_questions.py reads it so).
    """
    real = environ is None
    environ = _environ(environ)
    own = own_dir(environ)
    url = shown_url(open_bank_url(environ))
    if real and not own and url:
        refresh_in_background()   # Setup or the Planner asking is a need too
    folder = own or managed_dir(environ)
    state = read_state(folder) if folder and not own else {}
    busy = _busy.get(folder, "") if folder and not own else ""
    cloned = bool(folder) and (os.path.isdir(folder) if own else is_copy(folder))
    has_index = cloned and os.path.isfile(index_path(folder))
    has_catalog = cloned and os.path.isfile(catalog_path(folder))
    last_problem = str(state.get("problem") or "")
    if not folder:
        problem = ("There's no open bank here: copying it is switched off (OPEN_BANK_URL=off) and no copy of your "
                   "own is named (OPEN_BANK_DIR).")
    elif own and not cloned:
        problem = (f"The open bank isn't at {folder} (OPEN_BANK_DIR, a copy of your own): correct the folder, "
                   f"or clear OPEN_BANK_DIR and STACKER keeps its own copy of {url}.")
    elif not cloned and busy:
        problem = (f"The open bank is being copied to this computer now, from {url}: the assistants use it as "
                   f"soon as it is there.")
    elif not cloned and last_problem:
        problem = last_problem
    elif not cloned:
        problem = (f"The open bank isn't on this computer yet: STACKER copies it by itself from {url} (or set "
                   f"OPEN_BANK_DIR to a copy of your own).")
    elif not has_index or not has_catalog:
        # Either file missing leaves an assistant without its shelf: the index the Planner's similar questions,
        # the catalog the Author's examples. Both count, or Setup would say "found" with a shelf empty.
        missing = " and ".join(name.replace(os.sep, "/") for name, there in
                               ((INDEX_RELATIVE, has_index), (CATALOG_RELATIVE, has_catalog)) if not there)
        fix = "A git pull there may fix it." if own else "Updating it may fix it."
        problem = f"{folder}{' (OPEN_BANK_DIR)' if own else ''} has no {missing}: is it a copy of {url}? {fix}"
    else:
        problem = ""
    return {"dir": folder, "url": url, "own": bool(own), "cloned": cloned, "has_index": has_index,
            "has_catalog": has_catalog, "busy": busy, "updated": _when(state.get("updated")),
            "update_problem": last_problem if cloned else "", "problem": problem}


# --- The repo's layout -----------------------------------------------------------------------------

def _slug(text: str) -> str:
    """A folder name: letters, digits, '-' and '_' only (Windows and git both read it)."""
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_-]+", "_", text)).strip("_") or "question"


def folder_for(key: str, taken: set) -> str:
    """
    The question's folder in the open bank, from its key in STACK's library: the library's folders kept (they
    are its topics), the file's name as the question's own folder, "_2" for a file's second question. `taken`
    holds the folders given so far, compared without case (Windows): a clash gets "_b", "_c", ...
    """
    file_part, _, number = key.partition("#")
    folders, _, name = file_part.rpartition("/")
    leaf = _slug(name) + (f"_{number}" if number else "")
    path = "/".join([_slug(f) for f in folders.split("/") if f] + [leaf])
    candidate, suffix = path, ord("b")
    while candidate.lower() in taken:
        candidate, suffix = f"{path}_{chr(suffix)}", suffix + 1
    taken.add(candidate.lower())
    return candidate


def leaf_name(path: str) -> str:
    """The question's file names start with its folder's own name (the native layout)."""
    return path.rsplit("/", 1)[-1]
