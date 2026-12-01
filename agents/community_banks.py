"""
The community banks: STACK banks their community shared, which STACKER reads beside the open bank (Michele,
2026-11-28: "The system should be able to read the banks"; issue #74, PROJECT_LOG.md of 2026-11-27).

WHAT ONE IS. A repo in the shape Moodle's qbank_gitsync syncs (top/ the questions, stacker/ their plans and logs,
quality/ the check, index/ what STACKER reads), made by tools/build_community_bank.py after every check. Its index
is the open bank's kind: index/plan_library.json (agents/plan_library.py's PlanEntry, ids `open:<bank>/<path>`,
`source` `<bank>/top/<path>.xml`) and index/examples_catalog.json (the Author's examples). Only the questions the
check passed are in it, and one copy of each (tools/community_duplicates.py).

WHICH ONES. definitions/banks/community_banks.json, ours (a name and an address each); COMMUNITY_BANKS in the
settings replaces it: addresses, one a line (or separated by commas), or `off` for none. COMMUNITY_BANK_DIRS, when
set, wins: folders of the person's own (a bank's clone, or a folder holding several), read and never touched, as
OPEN_BANK_DIR is for the open bank.

WHERE THEY ARE KEPT, AND KEPT UP TO DATE. As the open bank (agents/open_bank.py, whose code does it): each address
cloned into a folder of its own under the open bank's copies folder (OPEN_BANK_HOME, else ~/.stacker/open-bank),
in community/, with git's long paths on (a plan's path repeats its question's name, past Windows' 260 characters),
then pulled at most once a day, in the background, with no way for git to ask anything. Ours are public on GitHub
(since 2026-12-01), so no login is needed. A bank that can't be copied (no network, a private address) is simply not read: the open bank and the person's banks
still are, and status() says why for that one.
"""

import json
import os
import re
from typing import Optional

from agents import open_bank

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST_PATH = os.path.join(PROJECT_ROOT, "definitions", "banks", "community_banks.json")
URLS_ENV = "COMMUNITY_BANKS"
DIRS_ENV = "COMMUNITY_BANK_DIRS"
OFF = "off"
COPIES_FOLDER = "community"
# A community index's source: "<bank>/top/<path>.xml" (tools/build_community_bank.py).
_SOURCE = re.compile(r"^([^/]+)/top/(.+\.xml)$")


def default_banks() -> list:
    """Ours: [{"name", "url"}] from definitions/banks/community_banks.json ([] when it can't be read)."""
    try:
        with open(LIST_PATH, encoding="utf-8") as f:
            return [b for b in json.load(f).get("value", []) if isinstance(b, dict) and b.get("url")]
    except (OSError, ValueError):
        return []


def _name_of(url: str) -> str:
    """A bank's name from its address when the list gives none: the repo's name, without STACKER-bank-."""
    name = re.sub(r"\.git$", "", open_bank.shown_url(url).rstrip("/").rsplit("/", 1)[-1])
    return re.sub(r"^STACKER-bank-", "", name) or url


def banks(environ: Optional[dict] = None) -> list:
    """The community banks to read: [{"name", "url"}]; [] when COMMUNITY_BANKS is off."""
    setting = (open_bank._environ(environ).get(URLS_ENV) or "").strip()
    if setting.lower() == OFF:
        return []
    if not setting:
        return default_banks()
    known = {b["url"]: b["name"] for b in default_banks()}
    urls = [u for u in re.split(r"[\s,]+", setting) if u]
    return [{"name": known.get(u) or _name_of(u), "url": u} for u in urls]


def own_dirs(environ: Optional[dict] = None) -> list:
    """
    COMMUNITY_BANK_DIRS: folders of the person's own, separated by `;` or new lines; each a bank (it has an index/
    folder) or a folder holding several. [] when unset: STACKER keeps its own copies.
    """
    setting = (open_bank._environ(environ).get(DIRS_ENV) or "").strip()
    found = []
    for folder in (f.strip() for f in re.split(r"[;\n]", setting)):
        if not folder or not os.path.isdir(folder):
            continue
        if os.path.isdir(os.path.join(folder, "index")):
            found.append(folder)
        else:
            found += [os.path.join(folder, d) for d in sorted(os.listdir(folder))
                      if os.path.isdir(os.path.join(folder, d, "index"))]
    return found


def copy_dir(url: str, environ: Optional[dict] = None) -> str:
    """STACKER's own copy of the bank at `url` (which may not be there yet)."""
    return os.path.join(open_bank.copies_home(environ), COPIES_FOLDER, open_bank.folder_name(url))


def _what(bank: dict) -> str:
    return f"The community bank {bank['name']}"


def refresh(environ: Optional[dict] = None, force: bool = False, runner=None, now: Optional[float] = None) -> dict:
    """
    Each bank copied when it isn't here and updated when due, in the background (agents/open_bank.py's refresh()):
    {address: what happened}. Nothing when the person names their own folders (COMMUNITY_BANK_DIRS).
    """
    environ = open_bank._environ(environ)
    if own_dirs(environ):
        return {}
    return {b["url"]: open_bank.refresh(environ, force=force, runner=runner, now=now, url=b["url"],
                                        folder=copy_dir(b["url"], environ), what=_what(b))
            for b in banks(environ)}


def refresh_in_background() -> None:
    """The automatic wake-up, never raising: a plan never fails for a community bank. tests/conftest.py stops it."""
    try:
        refresh()
    except Exception:   # noqa: BLE001 -- a help to a plan, never a reason for one to fail
        pass


def bank_dirs(environ: Optional[dict] = None) -> list:
    """
    The folders to read, those that are there: the person's own (COMMUNITY_BANK_DIRS), else STACKER's copies.
    Asked with the process's own settings, it also wakes the copying and updating in the background.
    """
    real = environ is None
    environ = open_bank._environ(environ)
    own = own_dirs(environ)
    if own:
        return own
    if real and banks(environ):
        refresh_in_background()
    return [d for d in (copy_dir(b["url"], environ) for b in banks(environ)) if open_bank.is_copy(d)]


def index_paths(environ: Optional[dict] = None) -> list:
    return [p for p in (open_bank.index_path(d) for d in bank_dirs(environ)) if os.path.isfile(p)]


def catalog_paths(environ: Optional[dict] = None) -> list:
    return [p for p in (open_bank.catalog_path(d) for d in bank_dirs(environ)) if os.path.isfile(p)]


def bank_of(source: str) -> str:
    """The community bank an index entry comes from, by its source ("calculus/top/..." -> "calculus"); "" if none."""
    found = _SOURCE.match(source or "")
    return found.group(1) if found else ""


def shown_name(bank: str) -> str:
    """A bank's name as a person reads it ("stats-probability" -> "Statistics and Probability"), from ours."""
    for known in default_banks():
        if re.sub(r"\.git$", "", known["url"].rstrip("/")).endswith(f"/STACKER-bank-{bank}"):
            return known.get("name") or bank
    return bank


def question_file(source: str, environ: Optional[dict] = None) -> str:
    """The question's file on this computer, from its index entry's source; "" when no bank read here has it."""
    found = _SOURCE.match(source or "")
    if not found:
        return ""
    for folder in bank_dirs(environ):
        candidate = os.path.join(folder, "top", *found.group(2).split("/"))
        from agents.question_bank import _long_path
        if os.path.isfile(_long_path(candidate)):
            return candidate
    return ""


def status(environ: Optional[dict] = None) -> list:
    """
    Each community bank as a person sees it: name, address, folder, `own` (COMMUNITY_BANK_DIRS), `found` (there with
    its index), `busy` ("copying", "updating" or ""), `updated` (the last copy or update that worked), and
    `problem`, why it isn't read ("" when it is). A bank not read leaves the others and the open bank searched.
    """
    real = environ is None
    environ = open_bank._environ(environ)
    own = own_dirs(environ)
    if own:
        return [{"name": os.path.basename(os.path.normpath(d)), "url": "", "dir": d, "own": True,
                 "found": os.path.isfile(open_bank.index_path(d)), "busy": "", "updated": "", "problem": ""}
                for d in own]
    if real and banks(environ):
        refresh_in_background()
    views = []
    for bank in banks(environ):
        folder = copy_dir(bank["url"], environ)
        state = open_bank.read_state(folder)
        busy = open_bank._busy.get(folder, "")
        found = open_bank.is_copy(folder) and os.path.isfile(open_bank.index_path(folder))
        if found:
            problem = ""
        elif busy:
            problem = f"{_what(bank)} is being copied to this computer now."
        elif state.get("problem"):
            problem = str(state["problem"])
        elif open_bank.is_copy(folder):
            problem = f"{folder} has no index/plan_library.json: is it a community bank? Updating it may fix it."
        else:
            problem = f"{_what(bank)} isn't on this computer yet: STACKER copies it by itself."
        views.append({"name": bank["name"], "url": open_bank.shown_url(bank["url"]), "dir": folder, "own": False,
                      "found": found, "busy": busy, "updated": open_bank._when(state.get("updated")),
                      "problem": problem})
    return views
