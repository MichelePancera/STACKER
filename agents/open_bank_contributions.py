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
Its licence line is the open bank's own, CC BY-SA 4.0 (STACK's library's): DRAFT, for Michele to confirm; the pull
request is reviewed before it is merged, so a contribution's licence can still change there.

WHERE. In a folder of STACKER's own beside its copies of the open bank (agents/open_bank.py's copies_home:
OPEN_BANK_HOME, else ~/.stacker/open-bank), under `contributions/`, one folder per question of a bank, with its
record (`contribution.json`) beside the files. Never inside STACKER's copy of the open bank, nor in OPEN_BANK_DIR:
a copy with changes of its own refuses its daily update, and OPEN_BANK_DIR is the person's to keep. In the tests
OPEN_BANK_HOME is the test's own folder (tests/conftest.py's no_real_open_bank).

ITS STATE. "waiting": prepared, not sent; "sending"; "sent": a pull request on the open bank's Forgejo, its address
kept; "not_sent": the try failed, with why in words (Send again tries once more).

SENDING (Michele, 2026-11-29: "build it"; 2026-11-30: "STACKER should push straight to the community but with a
score"). From a working copy of the open bank of its own, `_sender/` beside the queue (never STACKER's read-only
copy, never OPEN_BANK_DIR): fetched, reset to the open bank's main, the prepared files put in, the question's entry
added to the open bank's index and catalog (tools/build_open_bank.py's index_from_files) and its score to its
quality/review.jsonl, all in one commit (git's own name and email on this computer: the person's), pushed straight
to main: everyone's search finds it after their daily update, ordered by its score like any other. Someone else's
push meanwhile: started again from the new main, once. A login that can't write to the open bank: pushed instead
with Forgejo's AGit flow (`refs/for/main`, a topic per question), which opens a pull request for its keepers. git
never asks anyone (open_bank.git_environment()). Before sending, the caller reads the bank's main again
(agents/question_sharing.py's send_again): a question made private since isn't sent.
"""

import hashlib
import json
import os
import re
import shutil
import threading
from datetime import datetime, timezone
from typing import Callable, Optional

from agents import open_bank

FOLDER = "contributions"
RECORD = "contribution.json"
WAITING = "waiting"
SENDING = "sending"
SENT = "sent"
NOT_SENT = "not_sent"
SENDER = "_sender"          # the working copy sending is done from, beside the queue
# The licence a contribution carries: the open bank's own (STACK's library's). DRAFT for Michele.
LICENCE = "CC BY-SA 4.0"
_PULL = re.compile(r"https?://\S+?/pulls/\d+")
# git's words when the login may not write to main, or main moved on since the fetch.
_REFUSED = re.compile(r"403|permission|not allowed|denied|protected branch|unauthori[sz]ed|forbidden", re.I)
_MOVED_ON = re.compile(r"non-fast-forward|fetch first|rejected.*\(stale|updates were rejected", re.I)
# The folder every contribution goes under in the open bank, so its keepers see at once what came from people.
CONTRIBUTED = "contributed"
# What the page says of a contribution, by its state (DRAFT wording for Michele).
WORDS = {WAITING: "Waiting to be sent to the open bank.",
         SENDING: "Sending to the open bank…",
         SENT: "In the open bank: everyone's search finds it after their next daily update.",
         "sent_for_review": "Sent to the open bank as a pull request, for its keepers to review: this login can't add to it directly.",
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


def _push(key: str, record: dict, run: Callable, environ: Optional[dict]) -> tuple:
    """("", "") when it went straight into the open bank's main, (the pull request's address, "") when it went as one,
    or ("", why): the git of send()."""
    url = open_bank.open_bank_url(environ)
    if not url:
        return "", "STACKER's open bank is switched off on this computer (OPEN_BANK_URL=off)."
    env = open_bank.git_environment()
    home = queue_dir(environ)
    work = os.path.join(home, SENDER)
    git = open_bank.GIT

    def failed(result) -> str:
        return open_bank.describe(result, url, work)

    if not os.path.isdir(os.path.join(work, ".git")):
        shutil.rmtree(work, ignore_errors=True)
        cloned = run([*git, "clone", "--quiet", "--", url, work], home, env, open_bank.COPY_SECONDS)
        if cloned.returncode != 0:
            return "", failed(cloned)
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
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(source, *relative.split("/")), target)
    _index_it(work, record)
    added = run([*git, "add", "--", record["target"], "index", "quality"], work, env, 60)
    if added.returncode != 0:
        return failed(added)
    committed = run([*git, "commit", "--quiet", "-m", title], work, env, 60)
    if committed.returncode != 0:
        if "nothing to commit" in f"{committed.stdout}{committed.stderr}":
            return "the open bank already holds this question exactly as it is: there is nothing new to send."
        return failed(committed)
    return ""


def _index_it(work: str, record: dict) -> None:
    """The question's entry in the working copy's index and catalog, and its score in quality/review.jsonl."""
    from dataclasses import asdict
    from agents.open_bank_index import Folder, index_from_files
    folder = record["target"].split("/", 1)[1]   # under questions/
    leaf = open_bank.leaf_name(folder)
    log_path = os.path.join(work, open_bank.QUESTIONS_FOLDER, *folder.split("/"), f"{leaf}_logs.md")
    with open(log_path, encoding="utf-8") as f:
        log = f.read()
    made = index_from_files(Folder(path=folder, log=log, seed_key="", seed_only=False, golden_why=None),
                            os.path.join(work, open_bank.QUESTIONS_FOLDER))
    if made is None:
        return
    entry, example = made

    def upsert(path: str, item: dict, key: str) -> None:
        try:
            with open(path, encoding="utf-8") as f:
                items = json.load(f)
        except (OSError, ValueError):
            items = []
        items = [i for i in items if i.get(key) != item.get(key)] + [item]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)

    upsert(os.path.join(work, open_bank.INDEX_RELATIVE), asdict(entry), "id")
    if example is not None:
        upsert(os.path.join(work, open_bank.CATALOG_RELATIVE), asdict(example), "id")
    if record.get("quality"):
        review_path = os.path.join(work, "quality", "review.jsonl")
        reviews = {}
        if os.path.isfile(review_path):
            with open(review_path, encoding="utf-8") as f:
                reviews = {r["path"]: r for r in (json.loads(line) for line in f if line.strip())}
        reviews[folder] = {"path": folder, "score": record["quality"], "reason": record.get("quality_reason", ""),
                           "problems": record.get("quality_problems", []), "by": "its contributor's STACKER",
                           "date": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
        os.makedirs(os.path.dirname(review_path), exist_ok=True)
        with open(review_path, "w", encoding="utf-8", newline="\n") as f:
            for path in sorted(reviews):
                f.write(json.dumps(reviews[path], ensure_ascii=False) + "\n")


def _pull_request(key: str, record: dict, title: str, run: Callable, git: list, work: str, env: dict, url: str,
                  failed) -> tuple:
    """The same commit, as a pull request (Forgejo's AGit flow): for a login that can't write to the open bank."""
    description = (f"A question contributed from a STACKER bank: its question, written out import-safe, its "
                   f"description, its index entry and its rough score ({record.get('quality') or 'none yet'} of 5). "
                   f"Licence: {LICENCE}. Sent with STACKER.")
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
    shutil.rmtree(partial, ignore_errors=True)
    target = target_folder(relative_path)
    leaf = open_bank.leaf_name(target)
    files_dir = os.path.join(partial, open_bank.QUESTIONS_FOLDER, *target.split("/"))
    os.makedirs(files_dir, exist_ok=True)
    when = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    title = question_title(xml)
    files = {f"{leaf}.xml": make_import_safe(xml).rstrip() + "\n", f"{leaf}_logs.md": _log_text(target, title, when)}
    description = (description or "").strip()
    if description:
        files[f"{leaf}_description.md"] = description + "\n"
    for name, text in files.items():
        with open(os.path.join(files_dir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    quality = quality or {}
    record = {"bank": bank_name, "path": relative_path, "state": WAITING, "queued": when, "title": title,
              "quality": int(quality.get("score") or 0), "quality_reason": quality.get("reason", ""),
              "quality_problems": list(quality.get("problems") or []),
              "target": f"{open_bank.QUESTIONS_FOLDER}/{target}", "has_description": bool(description),
              "files": sorted(f"{open_bank.QUESTIONS_FOLDER}/{target}/{name}" for name in files)}
    with open(os.path.join(partial, RECORD), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    # Put in place whole, so a contribution is never half there.
    shutil.rmtree(folder, ignore_errors=True)
    os.replace(partial, folder)
    return record


def withdraw(bank_name: str, relative_path: str) -> bool:
    """Take the question's waiting contribution out of the queue; False when none was waiting."""
    folder = os.path.join(queue_dir(), _key(bank_name, relative_path))
    if not os.path.isdir(folder):
        return False
    shutil.rmtree(folder, ignore_errors=True)
    return not os.path.isdir(folder)

