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
No licence line: which licence a contribution carries is Michele's decision, still open.

WHERE. In a folder of STACKER's own beside its copies of the open bank (agents/open_bank.py's copies_home:
OPEN_BANK_HOME, else ~/.stacker/open-bank), under `contributions/`, one folder per question of a bank, with its
record (`contribution.json`) beside the files. Never inside STACKER's copy of the open bank, nor in OPEN_BANK_DIR:
a copy with changes of its own refuses its daily update, and OPEN_BANK_DIR is the person's to keep. In the tests
OPEN_BANK_HOME is the test's own folder (tests/conftest.py's no_real_open_bank).

ITS STATE. "waiting": prepared, not sent. Sending (a pull request on the open bank's Forgejo, with the person's own
login) isn't built yet, so nothing here reaches the network, and "waiting" is the only state a contribution has.
"""

import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from typing import Optional

from agents import open_bank

FOLDER = "contributions"
RECORD = "contribution.json"
WAITING = "waiting"
# The folder every contribution goes under in the open bank, so its keepers see at once what came from people.
CONTRIBUTED = "contributed"
# What the page says of a waiting contribution (DRAFT wording for Michele).
WAITING_WORDS = ("Waiting to be sent. It is ready on this computer; STACKER can't send questions to the open bank "
                 "yet, so it goes once that is built.")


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
    """What the page shows of a contribution: its state in words, where it goes, and whether it has a description."""
    return {"state": record.get("state", WAITING), "words": WAITING_WORDS, "queued": record.get("queued", ""),
            "target": record.get("target", ""), "has_description": bool(record.get("has_description"))}


def prepare(bank_name: str, relative_path: str, xml: str, description: str = "") -> dict:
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
    record = {"bank": bank_name, "path": relative_path, "state": WAITING, "queued": when, "title": title,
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

