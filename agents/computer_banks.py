"""
Banks kept on this computer only (2026-12-29): a bank anyone can have in a second, with no GitHub account.

WHY. The first start asked for a GitHub account, then a bank on GitHub, before showing one question: every way past
the first two screens needed GitHub, so a teacher who only wanted to look had nowhere to go. Now the app opens on
an example bank, or on the person's own questions from a Moodle file, at once; GitHub comes when they want to share.

WHAT ONE IS. The same as any bank: a git copy with every version, whose `origin` is a bare repository on this disk,
<COMPUTER_BANKS_DIR>/<bank>/origin.git. agents/local_github.py does GitHub's part (drafts, issues, merges). So every
page and every assistant works in it as in a bank on GitHub.

- make(name, folder, files): a new one, with its first files.
- make_example(folder): ours, from definitions/banks/example (tools/build_example_bank.py fills it).
- publish(folder, repo, private, gh): put it on GitHub, drafts and open issues too. From then on it is an ordinary
  bank: its `origin` is the GitHub repository. The bare repository is left where it is, as a last copy.
"""

import json
import os
import re
import shutil
import subprocess
from typing import Callable, Optional

from agents import draft_mark, local_github, question_bank
from agents.app_name import APP_NAME

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE_FOLDER = os.path.join(PROJECT_ROOT, "definitions", "banks", "example")
EXAMPLE_NAME = "Example bank"
# The one a new person's first click opens: its feedback says what went wrong, which is what STACK is for.
EXAMPLE_FIRST = "Calculus/an-integral-with-helpful-feedback/an-integral-with-helpful-feedback.xml"
PREVIEWS = "previews"      # in the example's folder: its questions as STACK showed them, so the first opens at once


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "bank"


def _free(folder: str) -> str:
    """`folder`, or the first of `folder 2`, `folder 3`... that isn't there (or is empty)."""
    at, number = folder, 2
    while os.path.exists(at) and (not os.path.isdir(at) or os.listdir(at)):
        at, number = f"{folder} {number}", number + 1
    return at


def is_on_this_computer(bank_root: str) -> bool:
    """Whether the bank's `origin` is one of ours, on this disk."""
    try:
        return local_github.is_ours(question_bank._run(["git", "config", "--get", "remote.origin.url"], cwd=bank_root))
    except (RuntimeError, OSError):
        return False


def _files_under(folder: str) -> dict:
    """{path from `folder`, with /: bytes} of every file in it but the kept previews."""
    found = {}
    for at, folders, names in os.walk(folder):
        if at == folder:
            folders[:] = [f for f in folders if f != PREVIEWS]
        for name in names:
            path = os.path.join(at, name)
            with open(question_bank._long_path(path), "rb") as f:
                # A checkout on Windows may have \r\n: the same bytes everywhere, or the kept previews (found by the
                # question's own hash) would not be found.
                found[os.path.relpath(path, folder).replace(os.sep, "/")] = f.read().replace(b"\r\n", b"\n")
    return found


def make(name: str, folder: str, files: Optional[dict] = None, message: str = "") -> str:
    """
    A new bank on this computer: its copy in `folder` (or the first free name after it), holding `files`
    ({path: bytes}; a README when there are none). Answers the copy's folder. RuntimeError with git's words when git
    fails, OSError when git isn't there or the folder can't be written; nothing half-made is left.
    """
    home = local_github.home()
    if not home:
        raise RuntimeError("This server keeps no banks of its own (COMPUTER_BANKS_DIR isn't set).")
    folder = _free(os.path.abspath(folder))
    ours = _free(os.path.join(home, _slug(name)))
    origin = os.path.join(ours, local_github.ORIGIN_FOLDER)
    git = question_bank._run
    try:
        os.makedirs(ours, exist_ok=True)
        os.makedirs(folder, exist_ok=True)
        git(["git", "init", "--quiet", "--bare", "-b", "main", origin], ours)
        git(["git", "init", "--quiet", "-b", "main"], folder)
        git(["git", "config", "core.longpaths", "true"], folder)
        # \n in every version, whatever the computer: a save writes \r\n on Windows (question_bank.commit_progress),
        # and the whole question would show as changed.
        git(["git", "config", "core.autocrlf", "input"], folder)
        git(["git", "remote", "add", "origin", origin], folder)
        question_bank._commit_as_the_person(folder)
        for path, data in (files or {"README.md": f"# {name}\n".encode("utf-8")}).items():
            full = question_bank._long_path(os.path.join(folder, *path.split("/")))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(data)
        git(["git", "add", "--all"], folder)
        git(["git", "commit", "--quiet", "-m", message or f"Start {name}"], folder)
        git(["git", "push", "--quiet", "-u", "origin", "main"], folder)
    except (RuntimeError, OSError):
        local_github._remove(ours)
        local_github._remove(folder)
        raise
    return folder


def make_example(folder: str, previews_dir: Optional[str] = None) -> str:
    """
    The example bank, in `folder`. Its questions as STACK showed them go into `previews_dir` (the preview's own
    store, webapp/server/preview.py): the first question is on the screen with nothing asked of STACK.
    """
    made = make(EXAMPLE_NAME, folder, _files_under(EXAMPLE_FOLDER), "The example bank")
    kept = os.path.join(EXAMPLE_FOLDER, PREVIEWS)
    if previews_dir and os.path.isdir(kept):
        try:
            shutil.copytree(kept, previews_dir, dirs_exist_ok=True)
        except (OSError, shutil.Error):
            pass   # only a head start: STACK is asked instead
    return made


# --- On to GitHub ---------------------------------------------------------------------------------------


class NameTaken(Exception):
    """The account already has a repository of that name: nothing was made."""


def _created(gh, repo: str, private: bool) -> None:
    out = gh.run(["repo", "create", repo, "--private" if private else "--public", "--description", "STACK questions"],
                 timeout=120)
    if out.returncode == 0:
        return
    words = (out.stderr or out.stdout).strip()
    if "already exists" in words.lower():
        raise NameTaken(repo)
    raise RuntimeError(words[-500:] or "GitHub didn't create it.")


def publish(bank_root: str, repo: str, private: bool, gh, url: str = "", run: Optional[Callable] = None) -> dict:
    """
    Put the bank on GitHub as `repo` (owner/name): a new repository with every version, then each open draft with its
    pull request and each open issue. Answers {"drafts", "issues", "left"}: how many went, and what didn't, in words.
    `gh` makes the repository (webapp/server/settings.py's Gh). Until everything is pushed the bank stays as it was, so
    a failure loses nothing: the new, empty repository is all there is to delete. NameTaken when the name is in use.
    """
    git = run or question_bank._run
    origin = git(["git", "config", "--get", "remote.origin.url"], bank_root)
    if not local_github.is_ours(origin):
        raise RuntimeError("This bank is on GitHub already.")
    here = local_github.for_bank(bank_root, git)
    drafts = json.loads(here.answer(["pr", "list", "--json", "headRefName,title,body"], bank_root, git))
    issues = json.loads(here.answer(["issue", "list", "--json", "number,title,body"], bank_root, git))
    url = url or f"https://github.com/{repo}.git"
    _created(gh, repo, private)
    git(["git", "push", "--quiet", url, "refs/heads/main:refs/heads/main"], origin)   # first, so GitHub makes it the default
    git(["git", "push", "--quiet", url, "refs/heads/*:refs/heads/*"], origin)
    git(["git", "remote", "set-url", "origin", url], bank_root)
    git(["git", "fetch", "--quiet", "--prune", "origin"], bank_root)
    draft_mark.forget_login(bank_root)   # "you" until now; from here, the GitHub account
    done, left, numbers = {"drafts": 0, "issues": 0}, [], {}
    for issue in sorted(issues, key=lambda i: i["number"]):
        try:
            made = git(["gh", "issue", "create", "--title", issue["title"], "--body", issue["body"] or ""], bank_root)
            numbers[str(issue["number"])] = made.strip().splitlines()[-1].rsplit("/", 1)[-1]
            done["issues"] += 1
        except RuntimeError:
            left.append(f"the issue “{issue['title']}”")
    for draft in drafts:
        # A draft says which issue it answers by number (agents/bank_requests.py's _TIE): GitHub gave them new ones.
        body = re.sub(r"\b(Closes|Part of) #(\d+)\.", lambda m: f"{m.group(1)} #{numbers.get(m.group(2), m.group(2))}.", draft["body"] or "")
        try:
            git(["gh", "pr", "create", "--title", draft["title"], "--body", body, "--head", draft["headRefName"]], bank_root)
            done["drafts"] += 1
        except RuntimeError:
            left.append(f"the draft “{draft['title']}”")
    return {**done, "left": left}


# --- Who the person is, for git ----------------------------------------------------------------------------

IDENTITY_FILE = "git.config"


def _has_identity(environ) -> bool:
    try:
        out = subprocess.run(["git", "config", "--global", "--includes", "user.email"], stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, env=dict(environ), timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return True   # no git here: nothing to help
    return out.returncode == 0 and bool(out.stdout.strip())


def give_git_a_name(data_dir: str, environ=os.environ) -> bool:
    """
    git refuses to save a version for somebody it doesn't know ("Please tell me who you are"), which is every
    computer git was never set up on. There, and only there, git gets a name from a file of the app's own, which
    first says the name and then reads the person's own ~/.gitconfig: the day they set one, theirs wins. Their file
    is never written. True when the app's file is in use.
    """
    if _has_identity(environ):
        return False
    home = os.path.expanduser("~").replace("\\", "/")
    path = os.path.join(data_dir, IDENTITY_FILE)
    os.makedirs(data_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f'# Written by {APP_NAME} at each start: a name for git on a computer where it has none.\n'
                f'[user]\n\tname = {APP_NAME}\n\temail = stack-authoring@localhost\n'
                f'[include]\n\tpath = "{home}/.config/git/config"\n\tpath = "{home}/.gitconfig"\n')
    environ["GIT_CONFIG_GLOBAL"] = path
    return True
