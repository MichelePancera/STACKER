"""
Contributions to the open bank, waiting on this computer (Michele, 2026-11-29; agents/question_sharing.py says
when one is made, PROJECT_LOG.md of that day why).

WHAT ONE IS. A Community question of the person's bank, prepared exactly as it would go into the open bank, so
what is sent later is what the person agreed to at that moment, not whatever the bank holds by then:
- the question's folder in the open bank's own layout (native, whatever the person's bank is): `contributed/`
  then the question's category folders and its name (agents/open_bank.py's folder_for and leaf_name);
- `<leaf>.xml`: the bank's current version, import-safe (agents/moodle_import_defaults.py's make_import_safe;
  the bank's is already, this is the guard);
- `<leaf>_description.md`: its description as in the bank, when it has one (none is a designed state: it goes
  without one, and the page says so);
- `<leaf>_logs.md`: a fresh log in the open bank's shape (tools/build_open_bank.py reads its Source and Title
  lines), never the person's own log, which holds the agents' reasoning and the bank's issue numbers.
Its licence line is the open bank's own, CC BY-SA 4.0 (STACK's library's): DRAFT, for Michele to confirm. A
question started from a community bank's, whose licence isn't stated, is never sent (agents/question_sharing.py).

WHERE. In a folder of STACKER's own beside its copies of the open bank (agents/open_bank.py's copies_home:
OPEN_BANK_HOME, else ~/.stacker/open-bank), under `contributions/`, one folder per question of a bank, with its
record (`contribution.json`) beside the files. Never inside STACKER's copy of the open bank, nor in OPEN_BANK_DIR:
a copy with changes of its own refuses its daily update, and OPEN_BANK_DIR is the person's to keep. In the tests
OPEN_BANK_HOME is the test's own folder (tests/conftest.py's no_real_open_bank).

ITS STATE. "waiting": prepared, not sent; "sending"; "sent": in the open bank, or a pull request on it, its address
kept; "not_sent": the try failed, with why in words (Send again tries once more).

SENDING (Michele, 2026-11-29: "build it"; 2026-11-30: "STACKER should push straight to the community but with a
score"). From a working copy of the open bank of its own, `_sender/` beside the queue (never STACKER's read-only
copy, never OPEN_BANK_DIR): fetched, reset to the open bank's main, the prepared files put in, and the question's
index entry, example and score in one file of its own (index/added/, agents/open_bank.py), so two questions waiting
for review never change the same file; all in one commit, pushed straight to main: everyone's search finds it after
their daily update, ordered by its score like any other. Someone else's push meanwhile: started again from the new
main, once. A login that can't write to the open bank (every installed copy but its keepers', since it went public
on GitHub, 2026-12-01): the same commit as a pull request, from a fork under the person's own GitHub account, made
with the app's gh as a proposed fix is (agents/reporting.py); sent again, the same pull request is updated. On
GitHub the commit carries the person's GitHub name and their no-reply address (the bank is public, and a computer
may have no git name at all). Another server (OPEN_BANK_URL) gets Forgejo's AGit flow (`refs/for/main`). git never
asks anyone (open_bank.git_environment()). Before sending, the caller reads the bank's main again
(agents/question_sharing.py's send_again): a question made private since isn't sent.
"""

import hashlib
import json
import os
import re
import shutil
import threading
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from agents import open_bank, reporting
from agents.question_bank import _long_path

FOLDER = "contributions"
RECORD = "contribution.json"
WAITING = "waiting"
SENDING = "sending"
SENT = "sent"
NOT_SENT = "not_sent"
SENDER = "_sender"          # the working copy sending is done from, beside the queue
# The licence a contribution carries: the open bank's own (STACK's library's). DRAFT for Michele.
LICENCE = "CC BY-SA 4.0"
_PULL = re.compile(r"https?://\S+?/pulls?/\d+")
_GITHUB = re.compile(r"^https://(?:[^@/]+@)?github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", re.I)
_SCORE_REASON = re.compile(r"(?m)^(QUALITY *[:|] *\d)\b.*$")
NO_REVIEW_WORDS = "sign in to GitHub first (Settings › GitHub), then press Send again."
# git's words when the login may not write to main, or main moved on since the fetch.
_REFUSED = re.compile(r"403|permission|not allowed|denied|protected branch|unauthori[sz]ed|forbidden", re.I)
_MOVED_ON = re.compile(r"non-fast-forward|fetch first|rejected.*\(stale|updates were rejected", re.I)
# The folder every contribution goes under in the open bank, so its keepers see at once what came from people.
CONTRIBUTED = "contributed"
# What the page says of a contribution, by its state (DRAFT wording for Michele).
WORDS = {WAITING: "Waiting to be sent to the open bank.",
         SENDING: "Sending to the open bank…",
         SENT: "In the open bank: everyone's search finds it after their next daily update.",
         "sent_for_review": "Sent to the open bank for review: it joins when a maintainer accepts it.",
         NOT_SENT: "Not sent to the open bank yet: {problem}"}


def queue_dir(environ: Optional[dict] = None) -> str:
    """The folder that holds the contributions waiting on this computer."""
    return os.path.join(open_bank.copies_home(environ), FOLDER)


def _key(bank_name: str, relative_path: str) -> str:
    """One folder per question of a bank: its name, then a fingerprint of the bank and the path."""
    digest = hashlib.sha1(f"{bank_name}\n{relative_path}".encode("utf-8")).hexdigest()[:10]
    leaf = os.path.splitext(relative_path.rsplit("/", 1)[-1])[0]
    return f"{open_bank._slug(leaf)}-{digest}"


def target_folder(relative_path: str) -> str:
    """
    The question's folder in the open bank, under questions/: contributed/<its category folders>/<its name>. A
    question in its own folder (algebra/roots/roots.xml) is named by that folder, a flat one (algebra/roots.xml)
    by its file.
    """
    parts = [p for p in relative_path.strip("/").split("/") if p]
    name = os.path.splitext(parts[-1])[0]
    folders = parts[:-1]
    if folders and folders[-1] == name:
        folders = folders[:-1]
    return open_bank.folder_for("/".join([CONTRIBUTED, *folders, name]), set())


def _log_text(target: str, title: str, when: str) -> str:
    leaf = open_bank.leaf_name(target)
    return (f"# Metadata — {target}/{leaf}.xml\n\n"
            f"## Entry 1 — contributed from a STACKER bank\n\n"
            f"- **Source:** contributed from a person's own STACKER bank, {when[:10]}.\n"
            f"- **Licence:** {LICENCE}\n"
            f"- **Title:** {title or leaf}\n"
            f"- **Changed:** written out import-safe.\n")


def _record_path(key: str) -> str:
    return os.path.join(queue_dir(), key, RECORD)


def find(bank_name: str, relative_path: str) -> Optional[dict]:
    """The contribution waiting for this question of this bank, or None."""
    try:
        with open(_record_path(_key(bank_name, relative_path)), encoding="utf-8") as f:
            record = json.load(f)
        return record if isinstance(record, dict) else None
    except (OSError, ValueError):
        return None


def view_of(record: dict) -> dict:
    """What the page shows of a contribution: its state in words, its pull request once sent, where it goes, and
    whether it has a description."""
    state = record.get("state", WAITING)
    shown = "sent_for_review" if state == SENT and record.get("pull_request") else state
    return {"state": state, "words": WORDS.get(shown, WORDS[WAITING]).format(problem=record.get("problem", "")),
            "quality": record.get("quality", 0),
            "pull_request": record.get("pull_request", ""), "queued": record.get("queued", ""),
            "sent": record.get("sent", ""), "target": record.get("target", ""),
            "has_description": bool(record.get("has_description"))}


def _save(key: str, record: dict) -> None:
    path = _record_path(key)
    partial = f"{path}.{os.getpid()}.tmp"
    with open(partial, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    os.replace(partial, path)


_sending = threading.Lock()   # one send at a time: they share the working copy


def send(bank_name: str, relative_path: str, runner: Optional[Callable] = None,
         environ: Optional[dict] = None) -> dict:
    """
    Send the question's waiting contribution to the open bank as a pull request (the module docstring), and return
    its record: SENT with the pull request's address, or NOT_SENT with why, in words. ValueError when nothing is
    waiting for it.
    """
    key = _key(bank_name, relative_path)
    record = find(bank_name, relative_path)
    if record is None:
        raise ValueError("Nothing is waiting to be sent for this question.")
    with _sending:
        record.update(state=SENDING, problem="")
        _save(key, record)
        try:
            pull, problem = _push(key, record, runner or open_bank._runner, environ)
        except Exception as exc:   # noqa: BLE001 -- a send must end in a state the page can say
            pull, problem = "", f"it stopped on an error ({exc})."
        if problem:
            record.update(state=NOT_SENT, problem=problem)
        else:
            record.update(state=SENT, problem="", pull_request=pull,   # "" when it went straight into main
                          sent=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        _save(key, record)
        return record


def _github_account() -> Optional[dict]:
    """The GitHub account the app's gh is signed in with ({"login", "id"}), None when it isn't."""
    try:
        account = json.loads(reporting._gh(["api", "user"]))
        return {"login": str(account["login"]), "id": int(account["id"])}
    except (OSError, RuntimeError, ValueError, KeyError, TypeError):
        return None


def _identity(account: Optional[dict], run: Callable, git: list, work: str, env: dict, failed) -> str:
    """
    Who the commit is by, set in the working copy: the person's GitHub name and no-reply address when sending to
    GitHub; otherwise git's own on this computer, and the app's when there is none. "" or why.
    """
    if account:
        wanted = {"user.name": account["login"],
                  "user.email": f"{account['id']}+{account['login']}@users.noreply.github.com"}
    else:
        wanted = {}
        for name, fallback in (("user.name", "STACKER"), ("user.email", "stack-authoring@localhost")):
            own = run([*git, "config", name], work, env, 60)
            if own.returncode != 0 or not (own.stdout or "").strip():
                wanted[name] = fallback
    for name, value in wanted.items():
        done = run([*git, "config", name, value], work, env, 60)
        if done.returncode != 0:
            return failed(done)
    return ""


def _push(key: str, record: dict, run: Callable, environ: Optional[dict]) -> tuple:
    """("", "") when it went straight into the open bank's main, (the pull request's address, "") when it went as one,
    or ("", why): the git of send()."""
    url = open_bank.open_bank_url(environ)
    if not url:
        return "", "STACKER's open bank is switched off on this computer (OPEN_BANK_URL=off)."
    on_github = _GITHUB.match(url)
    account = _github_account() if on_github else None
    if on_github and not account:
        return "", NO_REVIEW_WORDS
    env = open_bank.git_environment()
    home = queue_dir(environ)
    work = os.path.join(home, SENDER)
    git = open_bank.GIT

    def failed(result) -> str:
        return open_bank.describe(result, url, work)

    if not os.path.isdir(os.path.join(work, ".git")):
        shutil.rmtree(_long_path(work), ignore_errors=True)
        cloned = run([*git, "clone", "--quiet", "--", url, work], home, env, open_bank.COPY_SECONDS)
        if cloned.returncode != 0:
            return "", failed(cloned)
    else:   # a working copy kept from before may be of another address (the open bank moved to GitHub)
        pointed = run([*git, "remote", "set-url", "origin", url], work, env, 60)
        if pointed.returncode != 0:
            return "", failed(pointed)
    problem = _identity(account, run, git, work, env, failed)
    if problem:
        return "", problem
    title = f"Contributed: {record.get('title') or open_bank.leaf_name(record['target'])}"
    for attempt in (1, 2):   # main moved on during the first: once more, from the new main
        problem = _commit(key, record, title, run, git, work, env, failed)
        if problem:
            return "", problem
        pushed = run([*git, "push", "origin", "HEAD:main"], work, env, open_bank.UPDATE_SECONDS)
        if pushed.returncode == 0:
            return "", ""
        said = f"{pushed.stdout}\n{pushed.stderr}"
        if _MOVED_ON.search(said) and attempt == 1:
            continue
        if _REFUSED.search(said):
            if on_github:
                return _github_pull_request(key, record, title, run, git, work, env, url, on_github.group(1), failed)
            return _pull_request(key, record, title, run, git, work, env, url, failed)
        return "", failed(pushed)
    return "", "the open bank kept changing while it was being sent: try again in a minute."


def _commit(key: str, record: dict, title: str, run: Callable, git: list, work: str, env: dict, failed) -> str:
    """The open bank's main, fetched, with the question, its index entry and its score in one commit: "" or why."""
    for command in (["fetch", "--quiet", "origin"], ["checkout", "--quiet", "--force", "-B", "contribution", "origin/main"],
                    ["clean", "-fdq"]):
        result = run([*git, *command], work, env, open_bank.UPDATE_SECONDS)
        if result.returncode != 0:
            return failed(result)
    source = os.path.join(queue_dir(), key)
    for relative in record.get("files", []):
        target = os.path.join(work, *relative.split("/"))
        os.makedirs(_long_path(os.path.dirname(target)), exist_ok=True)
        shutil.copyfile(_long_path(os.path.join(source, *relative.split("/"))), _long_path(target))
    paths = [record["target"]] + ([_index_it(work, record)] if _indexable(work, record) else [])
    added = run([*git, "add", "--", *[p for p in paths if p]], work, env, 60)
    if added.returncode != 0:
        return failed(added)
    committed = run([*git, "commit", "--quiet", "-m", title], work, env, 60)
    if committed.returncode != 0:
        if "nothing to commit" in f"{committed.stdout}{committed.stderr}":
            return "the open bank already holds this question exactly as it is: there is nothing new to send."
        return failed(committed)
    return ""


def _indexable(work: str, record: dict) -> bool:
    """Whether the prepared files are there to index."""
    folder = record["target"].split("/", 1)[1]
    leaf = open_bank.leaf_name(folder)
    return os.path.isfile(_long_path(os.path.join(work, open_bank.QUESTIONS_FOLDER, *folder.split("/"), f"{leaf}.xml")))


def _index_it(work: str, record: dict) -> str:
    """
    The question's index entry, example and score, written to its own file in the working copy (index/added/);
    its path from the bank's root, "" when the question can't be indexed.
    """
    from dataclasses import asdict
    from agents.open_bank_index import Folder, index_from_files
    folder = record["target"].split("/", 1)[1]   # under questions/
    leaf = open_bank.leaf_name(folder)
    log_path = os.path.join(work, open_bank.QUESTIONS_FOLDER, *folder.split("/"), f"{leaf}_logs.md")
    with open(_long_path(log_path), encoding="utf-8") as f:
        log = f.read()
    made = index_from_files(Folder(path=folder, log=log, seed_key="", seed_only=False, golden_why=None),
                            os.path.join(work, open_bank.QUESTIONS_FOLDER))
    if made is None:
        return ""
    entry, example = made
    name = f"{leaf[:40]}-{hashlib.sha1(folder.encode('utf-8')).hexdigest()[:10]}.json"
    relative = "/".join([*open_bank.ADDED_RELATIVE.split(os.sep), name])
    target = os.path.join(work, *relative.split("/"))
    os.makedirs(_long_path(os.path.dirname(target)), exist_ok=True)
    with open(_long_path(target), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"entry": asdict(entry), "example": asdict(example) if example is not None else None,
                   "quality": record.get("quality") or 0}, f, ensure_ascii=False, indent=1)
    return relative


def _github_pull_request(key: str, record: dict, title: str, run: Callable, git: list, work: str, env: dict,
                         url: str, repo: str, failed) -> tuple:
    """
    The same commit as a pull request from the person's own fork of the open bank (GitHub makes it, or answers the
    one they have): for a login that can't write to it. One branch per question, so sent again it updates the pull
    request already open.
    """
    gh = reporting._gh
    try:
        fork = json.loads(gh(["api", "-X", "POST", f"repos/{repo}/forks"]))["full_name"]
        for attempt in range(10):   # a new fork takes GitHub a few seconds
            try:
                gh(["api", f"repos/{fork}/git/ref/heads/main"])
                break
            except RuntimeError:
                if attempt == 9:
                    raise
                time.sleep(3)
        branch = f"contribution/{key}"
        pushed = run([*git, "push", "--force", f"https://github.com/{fork}.git", f"HEAD:refs/heads/{branch}"],
                     work, env, open_bank.UPDATE_SECONDS)
        if pushed.returncode != 0:
            return "", failed(pushed)
        owner = fork.split("/")[0]
        waiting = json.loads(gh(["pr", "list", "--repo", repo, "--state", "open", "--head", branch,
                                 "--json", "url,headRepositoryOwner"]) or "[]")
        for pull in waiting:
            if (pull.get("headRepositoryOwner") or {}).get("login", "").lower() == owner.lower():
                return pull["url"], ""
        made = gh(["pr", "create", "--repo", repo, "--base", "main", "--head", f"{owner}:{branch}",
                   "--title", title, "--body", _pull_words(record)])
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        return "", f"GitHub didn't take it ({str(error)[:200]}): press Send again in a minute."
    found = _PULL.search(made)
    return (found.group(0) if found else url.removesuffix(".git") + "/pulls"), ""


def _pull_words(record: dict) -> str:
    return (f"A question contributed from a STACKER bank: its question, written out import-safe, its "
            f"description, its index entry and its rough score ({record.get('quality') or 'none yet'} of 5). "
            f"Licence: {LICENCE}. Sent with STACKER.")


def _pull_request(key: str, record: dict, title: str, run: Callable, git: list, work: str, env: dict, url: str,
                  failed) -> tuple:
    """The same commit, as a pull request (Forgejo's AGit flow): for a login that can't write to the open bank."""
    description = _pull_words(record)
    pushed = run([*git, "push", "origin", "HEAD:refs/for/main", "-o", f"topic={key}", "-o", f"title={title}",
                  "-o", f"description={description}"], work, env, open_bank.UPDATE_SECONDS)
    if pushed.returncode != 0:
        return "", failed(pushed)
    found = _PULL.search(f"{pushed.stdout}\n{pushed.stderr}")
    return (found.group(0) if found else url.removesuffix(".git") + "/pulls"), ""


def send_in_background(bank_name: str, relative_path: str) -> None:
    """send() on a thread of its own, so making a question Community doesn't wait for the network
    (tests/conftest.py makes it do nothing)."""
    threading.Thread(target=lambda: send(bank_name, relative_path), name="open-bank-send", daemon=True).start()


def prepare(bank_name: str, relative_path: str, xml: str, description: str = "", quality: Optional[dict] = None) -> dict:
    """
    Prepare the question as a contribution (the module docstring) and queue it, in place of one waiting already
    for the same question (the newest version is the one agreed to). Returns its record.
    """
    from agents.moodle_import_defaults import make_import_safe
    from agents.preview_service import question_title

    key = _key(bank_name, relative_path)
    folder = os.path.join(queue_dir(), key)
    partial = f"{folder}.new"
    shutil.rmtree(_long_path(partial), ignore_errors=True)
    target = target_folder(relative_path)
    leaf = open_bank.leaf_name(target)
    files_dir = os.path.join(partial, open_bank.QUESTIONS_FOLDER, *target.split("/"))
    os.makedirs(_long_path(files_dir), exist_ok=True)
    when = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    title = question_title(xml)
    files = {f"{leaf}.xml": make_import_safe(xml).rstrip() + "\n", f"{leaf}_logs.md": _log_text(target, title, when)}
    # The score travels, the reviewer's reasons don't: the open bank is public (2026-12-01).
    description = _SCORE_REASON.sub(r"\1", (description or "").strip())
    if description:
        files[f"{leaf}_description.md"] = description + "\n"
    for name, text in files.items():
        with open(_long_path(os.path.join(files_dir, name)), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    quality = quality or {}
    record = {"bank": bank_name, "path": relative_path, "state": WAITING, "queued": when, "title": title,
              "quality": int(quality.get("score") or 0),
              "target": f"{open_bank.QUESTIONS_FOLDER}/{target}", "has_description": bool(description),
              "files": sorted(f"{open_bank.QUESTIONS_FOLDER}/{target}/{name}" for name in files)}
    with open(os.path.join(partial, RECORD), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    # Put in place whole, so a contribution is never half there.
    shutil.rmtree(_long_path(folder), ignore_errors=True)
    os.replace(_long_path(partial), _long_path(folder))
    return record


def withdraw(bank_name: str, relative_path: str) -> bool:
    """Take the question's waiting contribution out of the queue; False when none was waiting."""
    folder = os.path.join(queue_dir(), _key(bank_name, relative_path))
    if not os.path.isdir(folder):
        return False
    shutil.rmtree(_long_path(folder), ignore_errors=True)
    return not os.path.isdir(folder)

