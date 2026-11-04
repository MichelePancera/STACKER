"""
The agents' reference material (reference/: the cheat-sheets, the full STACK
documentation pages, the example questions), as each person's agents read it:
the app's own files, with the person's changes on top (issue #13, step 7 of
the plan of 2026-10-15, docs/rule_sorting_draft.md).

YOUR OWN COPY (the Documentation tab of the Agents page). Anyone can change
any page for themselves, switch one off, or add one of their own. Their files
are kept on their computer (MY_REFERENCE_DIR, or my_reference/ in the project,
untracked; in the desktop app, my_reference/ in the person's data folder), at
the same path as the page they replace, below reference/:
- a copy of an app page replaces it;
- a blank copy switches it off: no agent sees it, and a cheat-sheet leaves
  the Reference picker's choices and the Planner's list of names;
- a page with no app page at that path is one the person added.
Back to default deletes the person's file. The same idea as the assistants'
own copies of their parts (agents/definitions.py), and the same "blank is off".

EVERY READER GOES THROUGH HERE: agents/retriever.py (the sheets and their
manifest), agents/planner.py (the sheet names), agents/reference_loader.py
(any page by path, and the menu of the full documentation) and
agents/reference_rules.py (which pages have a sheet). So a change reaches
every agent from its next call, and none of them can disagree on what exists.
"""

import os
import re
from dataclasses import dataclass
from typing import Optional

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCE_DIR = os.path.join(_PROJECT_ROOT, "reference")
MY_REFERENCE_ENV = "MY_REFERENCE_DIR"

# The folders the agents read, below reference/, with what the Documentation tab calls them.
FOLDERS = {
    "stack-docs/cheat-sheets": "Cheat-sheets",
    "stack-docs/on-demand": "STACK documentation",
    "examples/on-demand": "Example questions",
    "app": "App documentation",
}
# The app's documentation (issue #47) is the one folder whose app pages aren't below reference/:
# they are documentation/docs/, where the site people read is built from (documentation/mkdocs.yml),
# so people and agents read one text. Only its Markdown files are pages (its pictures aren't).
# A person's own copy still goes below my_reference/, at "app/<its path>", like any page's.
DOCUMENTATION_DIR = os.path.join(_PROJECT_ROOT, "documentation", "docs")
_ELSEWHERE = {"app": DOCUMENTATION_DIR}
# The files a person may add: text the agents read as it is.
ADDABLE_SUFFIXES = (".md", ".xml", ".txt")


@dataclass(frozen=True)
class Page:
    path: str          # below reference/, with "/": "stack-docs/cheat-sheets/Authoring/Variables.md"
    text: str          # what the agents read ("" when switched off)
    default: str       # the app's own text ("" for a page the person added)
    changed: bool      # the person has their own file for it
    added: bool        # no app page at this path: the person's own
    off: bool          # switched off (a blank copy)


class PageRefused(ValueError):
    """A change that can't be made as asked; the message says why, for the person."""


class PageChanged(Exception):
    """The page changed since the person opened it."""


def my_reference_dir() -> str:
    """The folder holding this person's own pages (see the module docstring)."""
    return os.environ.get(MY_REFERENCE_ENV) or os.path.join(_PROJECT_ROOT, "my_reference")


def _full(root: str, path: str) -> str:
    return os.path.join(root, *path.split("/"))


def _read(full: str) -> Optional[str]:
    try:
        with open(full, encoding="utf-8") as f:
            return f.read()
    except OSError:  # missing, a folder, or a name Windows can't hold ("<TestName>.md", asked by an agent)
        return None


def _files_below(root: str, folder: str) -> set:
    """Every file under `folder` (below `root`), as paths below `root` with "/"."""
    base = _full(root, folder)
    found = set()
    for dirpath, _dirnames, filenames in os.walk(base):
        for name in filenames:
            found.add(os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/"))
    return found


def _folder_of(path: str) -> Optional[str]:
    return next((folder for folder in FOLDERS if path.startswith(folder + "/")), None)


def _default_file(path: str) -> str:
    """Where the app's own page at `path` is: below reference/, or in its folder's other place (_ELSEWHERE)."""
    folder = _folder_of(path)
    if folder in _ELSEWHERE:
        # "" (no file) for a picture: read as text it would only fail.
        return _full(_ELSEWHERE[folder], path[len(folder) + 1:]) if path.endswith(".md") else ""
    return _full(REFERENCE_DIR, path)


def _default_files_below(folder: str) -> set:
    """The app's own pages under `folder` (a FOLDERS key or a folder inside one), as paths below reference/."""
    top = next((name for name in _ELSEWHERE if folder == name or folder.startswith(name + "/")), None)
    if top is None:
        return _files_below(REFERENCE_DIR, folder)
    inside = folder[len(top) + 1:]
    return {f"{top}/{path}" for path in _files_below(_ELSEWHERE[top], inside) if path.endswith(".md")}


def _safe(path: str) -> str:
    """`path` if it is a file path inside one of the folders, with no way out of it; else PageRefused."""
    path = path.strip().replace("\\", "/")
    parts = path.split("/")
    if not _folder_of(path) or any(part in ("", ".", "..") for part in parts) or ":" in path:
        raise PageRefused(f"{path!r} isn't a page in the reference folders.")
    return path


def page(path: str) -> Optional[Page]:
    """One page as this person's agents read it, or None when there is none at `path`."""
    path = _safe(path)
    default = _read(_default_file(path))
    own = _read(_full(my_reference_dir(), path))
    if default is None and own is None:
        return None
    text = own if own is not None else default
    off = own is not None and not own.strip()
    return Page(path, "" if off else text, default or "", own is not None, default is None, off)


def text_of(path: str) -> Optional[str]:
    """What the agents read at `path`: None when there is no such page or it is switched off."""
    try:
        found = page(path)
    except PageRefused:
        return None
    return found.text if found and not found.off else None


def pages_in(folder: str, include_off: bool = False) -> list:
    """
    The paths (below reference/) of every page in `folder` as this person's
    agents see it: the app's, plus the ones they added, minus the ones they
    switched off (unless `include_off`). Sorted.
    """
    paths = _default_files_below(folder) | _files_below(my_reference_dir(), folder)
    if include_off:
        return sorted(paths)
    return sorted(p for p in paths if text_of(p) is not None)


# An example question's name, its first <name><text>.
_QUESTION_NAME = re.compile(r"<name>\s*<text>(.*?)</text>", re.S)


def title_of(path: str, text: str) -> str:
    """
    A page's title, so it can be found by it in Pipeline › Reference pages, which lists
    pages by path (the walk round of 2026-10-30, V38): a cheat-sheet's `title:` in its
    opening --- block, else a Markdown page's first heading ("# CASText"), else an
    example question's name; "" when it has none.
    """
    text = text or ""
    lines = text.splitlines() or [""]
    if path.endswith(".md"):
        if lines[0].strip() == "---":
            for line in lines[1:]:
                if line.strip() == "---":
                    break
                if line.startswith("title:"):
                    return line[len("title:"):].strip().strip("\"'")
        heading = next((line for line in lines if line.startswith("#")), "")
        return heading.strip("#").strip()  # "## Introduction ##" too
    found = _QUESTION_NAME.search(text)
    return found.group(1).strip() if found else ""


def save_my_page(path: str, text: str, opened_as: Optional[str] = None) -> Page:
    """
    Keep `text` as this person's own copy of the page at `path`: blank
    switches it off; the app's own text again deletes the copy. PageChanged
    when the page no longer reads `opened_as`.
    """
    current = page(path)
    if current is None:
        raise PageRefused(f"There's no page at {path!r}. Add it as a new page instead.")
    if opened_as is not None and current.text != opened_as:
        raise PageChanged(f"{path} changed since you opened it")
    text = text.replace("\r\n", "\n")
    if not current.added and text == current.default:
        return reset_my_page(path)
    _write(current.path, text)
    return page(current.path)


def add_my_page(path: str, text: str) -> Page:
    """A page of the person's own, at a path where the app has none and they have none yet."""
    path = _safe(path)
    if not path.endswith(ADDABLE_SUFFIXES):
        raise PageRefused(f"A page ends in {', '.join(ADDABLE_SUFFIXES)}.")
    if page(path) is not None:
        raise PageRefused(f"There's already a page at {path}.")
    if not text.strip():
        raise PageRefused("A new page needs some text.")
    _write(path, text.replace("\r\n", "\n"))
    return page(path)


def reset_my_page(path: str) -> Optional[Page]:
    """Back to the app's own page (for a page the person added: gone). Deletes their file."""
    path = _safe(path)
    try:
        os.remove(_full(my_reference_dir(), path))
    except FileNotFoundError:
        pass
    return page(path)


def _write(path: str, text: str) -> None:
    target = _full(my_reference_dir(), path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
