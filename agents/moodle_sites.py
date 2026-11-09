"""
The person's Moodles (Michele, 2026-11-09: "we should be able to set up
multiple moodles, not just one"). A teacher may import into a school's
Moodle, a university's and a test site, or into two courses of one Moodle.

Each Moodle is a name and its import page (the course's Question bank ›
Import address), nothing more: this app never connects to Moodle (CLAUDE.md,
"No Moodle connection, by design"), it only links to the page where the
person imports the file it downloaded. So there is no password or token here.

WHERE THEY ARE KEPT: one JSON file, a list of {"name", "import_url"}, the
first one the one used first (an assistant's single link, the menu's first
entry). MOODLES_FILE names it (the desktop app sets it to moodles.json in
the person's data folder, webapp/server/desktop.py); else moodles.json at
the project's root (untracked).

THE OLDER SETTING: until 2026-11-09 there was one import page,
MOODLE_IMPORT_URL (.env, or settings.env in the desktop app). While no list
is saved, that one is the list, named after its site's address; the first
save of the list replaces it (Settings › Moodle drops the old line).

Other options considered (log of 2026-11-09): MOODLE_IMPORT_URL_2, _3, ...
in the env (no names, and an unbounded family of settings); a JSON value in
one env line (dotenv quoting of JSON is fragile, and a person editing
settings.env by hand would break it); a Moodle per bank (a bank's questions
often go to more than one course, so the list is the person's, and every
download offers them all).
"""

import json
import os
import re
from typing import Optional
from urllib.parse import urlparse

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOODLES_FILE_ENV = "MOODLES_FILE"
OLD_SETTING = "MOODLE_IMPORT_URL"
MOST_MOODLES = 20
_ADDRESS = re.compile(r"https?://\S+")   # fullmatch: $ alone would let a final line break through


class MoodleRefused(ValueError):
    """The list can't be saved as it is; the message says why, in the person's words."""


def moodles_path() -> str:
    return os.environ.get(MOODLES_FILE_ENV) or os.path.join(_PROJECT_ROOT, "moodles.json")


def name_from_address(url: str) -> str:
    """ "https://moodle.units.it/question/bank/importquestions/…" -> "moodle.units.it" (a name until the person gives one)."""
    host = urlparse(url).hostname or ""
    return host.removeprefix("www.") or "My Moodle"


def list_moodles() -> list:
    """
    The person's Moodles, [{"name", "import_url"}], the first used first; []
    when there are none. The saved list wins; without one, the older single
    MOODLE_IMPORT_URL. A file that can't be read counts as none (the
    download still works; only the link to the import page is missing).
    """
    path = moodles_path()
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return []
        listed = data.get("moodles") if isinstance(data, dict) else data
        return [{"name": str(m.get("name", "")).strip(), "import_url": str(m.get("import_url", "")).strip()}
                for m in (listed or []) if isinstance(m, dict) and str(m.get("import_url", "")).strip()]
    old = (os.environ.get(OLD_SETTING) or "").strip()
    return [{"name": name_from_address(old), "import_url": old}] if old else []


def checked(moodles: list) -> list:
    """
    The list as it will be saved: names and addresses trimmed, a row with
    neither left out. MoodleRefused for an address that isn't a whole web
    address, a row with no address, two with the same name, or too many.
    A row with no name is named after its site.
    """
    out = []
    for i, m in enumerate(moodles, 1):
        name = str(m.get("name", "")).strip()
        url = str(m.get("import_url", "")).strip()
        if not name and not url:
            continue
        if not url:
            raise MoodleRefused(f"{name or f'Moodle {i}'} has no import page: paste its address, or remove it.")
        if not _ADDRESS.fullmatch(url):
            raise MoodleRefused(f"{name or f'Moodle {i}'}: paste the import page's whole address, starting with https://.")
        out.append({"name": name or name_from_address(url), "import_url": url})
    names = [m["name"].casefold() for m in out]
    twice = next((m["name"] for m in out if names.count(m["name"].casefold()) > 1), None)
    if twice:
        raise MoodleRefused(f"Two Moodles are called {twice!r}: give each its own name.")
    if len(out) > MOST_MOODLES:
        raise MoodleRefused(f"At most {MOST_MOODLES} Moodles.")
    return out


def save_moodles(moodles: list) -> list:
    """Save the list (checked first; MoodleRefused writes nothing). Returns it as saved."""
    good = checked(moodles)
    path = moodles_path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temporary = path + ".new"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump({"moodles": good}, f, indent=2, ensure_ascii=False)
    os.replace(temporary, path)
    return good


def first_import_url() -> Optional[str]:
    """The first Moodle's import page (what a single link uses), or None."""
    listed = list_moodles()
    return listed[0]["import_url"] if listed else None
