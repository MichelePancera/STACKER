"""
The app's own documentation (documentation/docs/, issue #47) as the assistants read it.

ONE TEXT, TWO VIEWS. The same Markdown files are built into the site people
read (documentation/mkdocs.yml, built by tools/build_docs.py; the app's ?
opens it under /help/) and are read here by the assistants that talk with the
person: the Guide, the Planner and the Coordinator. Two hand-written versions
would drift apart, and drift is what the documentation is meant to prevent, so
the assistants' view is made from the people's text each time a page is read:
- the menu: every page in the order of mkdocs.yml's menu, each with its
  one-line `description`;
- a page: without its opening --- block, each picture replaced by its alt text
  (the assistants see no pictures), and each link turned into a path that
  read_app_docs takes: another page as "app/...", and a page of STACK's
  documentation as "stack-docs/..." (the app's own copy of it);
- a search by words, best sections first, for a question that names no page.

Read on demand only, never put into a prompt (issue #34, Michele 2026-10-23):
the whole documentation would cost tokens on every turn and bury each agent's
job. Every read goes through agents/reference_files.py, as for any reference
page (its folder "app"), so a person's own copy of a page counts, and
Pipeline > Reference pages lists these pages with the others.
"""

import math
import os
import re
import unicodedata
from typing import Optional

from agents import reference_files

FOLDER = "app"  # agents/reference_files.py's name for documentation/docs/
MENU_PATH = "menu"
MKDOCS_YML = os.path.join(os.path.dirname(reference_files.DOCUMENTATION_DIR), "mkdocs.yml")
STACK_DOCS_URL = "https://docs.stack-assessment.org/en/"
_STACK_COPIES = "stack-docs/on-demand"  # below reference/: the app's copies of STACK's pages

READ_APP_DOCS = "read_app_docs"
# Agent-facing wording: approved by Michele (2026-11-04, issue #47).
READ_APP_DOCS_TOOL = {
    "name": READ_APP_DOCS,
    "description": (
        "The app's own documentation: its pages, buttons, settings, words, and how it works. "
        "path 'menu' lists every page; a path from the menu reads it; words searches all pages."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string",
                     "description": "'menu', or a path from it (app/pages/editor.md), or a stack-docs/ path a page links to."},
            "words": {"type": "string", "description": "Instead of a path: what to look for, in a few words."},
        },
    },
}


# --- The menu, from mkdocs.yml -------------------------------------------------

_NAV_LINE = re.compile(r"^(?P<indent>\s*)-\s+(?:(?P<title>[^:\n]+?):\s*)?(?P<path>[\w./-]+\.md)?\s*$")


def nav_entries(mkdocs_text: Optional[str] = None) -> list:
    """
    The menu of mkdocs.yml as (section, path) pairs, in order: section is the
    menu's headings above the page ("Using the app › Questions"), path is below
    documentation/docs/. Read with a pattern, not YAML: the file carries a
    Python tag YAML's safe loader refuses, and the menu's shape is simple.
    """
    if mkdocs_text is None:
        with open(MKDOCS_YML, encoding="utf-8") as f:
            mkdocs_text = f.read()
    lines = mkdocs_text.splitlines()
    try:
        start = lines.index("nav:") + 1
    except ValueError:
        return []
    entries, headings = [], []  # headings: [(indent, title)]
    for line in lines[start:]:
        if line and not line.startswith((" ", "-")):
            break  # the next top-level key
        found = _NAV_LINE.match(line)
        if not found:
            continue
        indent = len(found.group("indent"))
        headings = [(i, t) for i, t in headings if i < indent]
        if found.group("path"):
            entries.append((" › ".join(t for _i, t in headings), found.group("path")))
        elif found.group("title"):
            headings.append((indent, found.group("title").strip()))
    return entries


def front_matter(text: str) -> dict:
    """The opening --- block's `key: value` lines (only flat ones: description, page)."""
    lines = (text or "").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    found = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return found
        key, sep, value = line.partition(":")
        if sep and not key.startswith(" "):
            found[key.strip()] = value.strip().strip("\"'")
    return {}  # never closed: not a front matter


def _without_front_matter(text: str) -> str:
    if not front_matter(text):
        return text
    lines = text.splitlines()
    end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    return "\n".join(lines[end + 1:]).lstrip("\n")


def _pages_in_order() -> list:
    """(section, path below reference/) for every page the person's assistants see: the menu's order, then any others."""
    seen = set(reference_files.pages_in(FOLDER))
    ordered = []
    for section, path in nav_entries():
        full = f"{FOLDER}/{path}"
        if full in seen:
            ordered.append((section, full))
            seen.discard(full)
    ordered += [("Added by you", path) for path in sorted(seen)]  # a person's own pages
    return ordered


def menu() -> str:
    """Every page by path, with its one line, grouped under the menu's headings."""
    lines, last = [], None
    for section, path in _pages_in_order():
        if section != last:
            lines.append(f"\n{section or 'Home'}:")
            last = section
        text = reference_files.text_of(path) or ""
        description = front_matter(text).get("description", "")
        title = reference_files.title_of(path, _without_front_matter(text))
        lines.append(f"{path} — {title}" + (f": {description}" if description else ""))
    return ("The app's documentation, by path (read one with read_app_docs):\n" + "\n".join(lines)).rstrip()


# --- A page, as the assistants read it --------------------------------------------

_PICTURE = re.compile(r"!\[(?P<alt>[^\]]*)\]\((?P<target>[^)\s]+)(?:\s+\"[^\"]*\")?\)(?:\{[^}]*\})?")
_LINK = re.compile(r"(?<!!)\[(?P<text>[^\]]+)\]\((?P<target>[^)\s]+)\)")
_HEADING_ID = re.compile(r"\s*\{#[^}]*\}\s*$", re.M)
_COMMENT = re.compile(r"<!--.*?-->\n?", re.S)


def stack_copy(url: str) -> Optional[str]:
    """The app's copy of a page of STACK's documentation ("stack-docs/Authoring/Variables.md"), or None."""
    if not url.startswith(STACK_DOCS_URL):
        return None
    address = url[len(STACK_DOCS_URL):].split("#")[0].strip("/")
    candidates = [f"{address}.md", f"{address}/index.md"] if address else ["index.md"]
    for candidate in candidates:
        if reference_files.text_of(f"{_STACK_COPIES}/{candidate}") is not None:
            return f"stack-docs/{candidate}"
    return None


def _resolved(page_path: str, target: str) -> str:
    """A link's target as the assistants can follow it (see the module docstring)."""
    if target.startswith(STACK_DOCS_URL):
        return stack_copy(target) or target
    if re.match(r"^[a-z]+:", target) or target.startswith("#"):
        return target  # another site, or a place on the same page
    address, _sep, anchor = target.partition("#")
    if not address.endswith(".md"):
        return target
    folder = os.path.dirname(page_path[len(FOLDER) + 1:])
    joined = os.path.normpath(os.path.join(folder, address)).replace(os.sep, "/")
    return f"{FOLDER}/{joined}" + (f"#{anchor}" if anchor else "")


def agent_view(page_path: str, text: str) -> str:
    """The page as the assistants read it: no front matter, pictures as words, links as paths they can read."""
    body = _COMMENT.sub("", _without_front_matter(text))
    body = _PICTURE.sub(lambda m: f"[Picture: {m.group('alt') or 'no description'}]", body)
    body = _LINK.sub(lambda m: f"[{m.group('text')}]({_resolved(page_path, m.group('target'))})", body)
    return _HEADING_ID.sub("", body).strip() + "\n"


def read(path: str) -> str:
    """What read_app_docs answers for `path`: the menu, a page, or a plain error the agent can act on."""
    path = (path or "").strip().replace("\\", "/")
    if path.lower() in (MENU_PATH, ""):
        return menu()
    path = path.split("#")[0]
    if path.startswith("stack-docs/"):
        from agents import reference_loader  # its own folder rules (cheat-sheets, examples)
        return reference_loader.read_on_demand_file(path)
    if not path.startswith(FOLDER + "/"):
        path = f"{FOLDER}/{path}"  # "pages/editor.md", as a page's own links are written
    text = reference_files.text_of(path) if path.endswith(".md") else None
    if text is None:
        return f"Error: there's no page at '{path}'. The path '{MENU_PATH}' lists them."
    return agent_view(path, text)


# --- Searching by words --------------------------------------------------------------

def slug(heading: str) -> str:
    """A heading's anchor, as the site makes it (Python-Markdown's toc): "Add to bank" -> "add-to-bank"."""
    value = unicodedata.normalize("NFKD", heading).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^\w\s-]", "", value).strip().lower()
    return re.sub(r"[-\s]+", "-", value)


_STOP = set("the a an and or of to in on for is it its how what do does i my can be with this that at by from "
            "as are was there where which who why when you your me we our not".split())
_HEADING_LINE = re.compile(r"^(#{1,4})\s+(.+?)\s*(?:\{#[^}]*\})?\s*$", re.M)
SEARCH_RESULTS = 4
EXCERPT_CHARS = 900


def _sections(path: str, text: str) -> list:
    """(anchor, heading, section text) for each part of a page, in the assistants' view."""
    body = agent_view(path, text)
    marks = list(_HEADING_LINE.finditer(body))
    if not marks:
        return [("", "", body)]
    sections = [("", "", body[:marks[0].start()])] if body[:marks[0].start()].strip() else []
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        sections.append((slug(mark.group(2)), mark.group(2), body[mark.start():end]))
    return sections


def search(words: str) -> str:
    """
    The sections that use the most of `words`, best first. A rare word counts
    for more than a common one ("reports" over "off", which half the pages
    use), and a word in a section's heading three times over. Past three uses a word adds
    nothing: a long section that says "off" six times is no more about it.
    """
    wanted = [w for w in re.findall(r"[a-z0-9]+", (words or "").lower()) if w not in _STOP and len(w) > 1]
    if not wanted:
        return "Error: give a few words to look for, or a path ('menu' lists the pages)."
    sections = []
    for _section, path in _pages_in_order():
        text = reference_files.text_of(path) or ""
        title = reference_files.title_of(path, _without_front_matter(text))
        sections += [(path, title, anchor, heading, section) for anchor, heading, section in _sections(path, text)]
    uses = {w: sum(bool(re.search(rf"\b{re.escape(w)}", s[4].lower())) for s in sections) for w in wanted}
    weight = {w: math.log((1 + len(sections)) / (1 + uses[w])) + 0.1 for w in wanted}
    scored = []
    for path, title, anchor, heading, section in sections:
        lowered, head = section.lower(), heading.lower()
        score = sum(weight[w] * (min(3, len(re.findall(rf"\b{re.escape(w)}", lowered))) + 3 * (w in head)) for w in wanted)
        if score:
            place = f"{path}#{anchor}" if anchor else path
            scored.append((score, place, f"{title} › {heading}" if heading else title, section.strip()))
    if not scored:
        return f"Nothing in the documentation uses those words. The path '{MENU_PATH}' lists every page."
    scored.sort(key=lambda found: -found[0])
    parts = []
    for _score, place, name, section in scored[:SEARCH_RESULTS]:
        excerpt = section if len(section) <= EXCERPT_CHARS else section[:EXCERPT_CHARS].rsplit(" ", 1)[0] + " …"
        parts.append(f"--- {place} ({name})\n{excerpt}")
    return "The best matches (read a whole page by its path):\n\n" + "\n\n".join(parts)


def execute(tool_input: dict) -> str:
    """read_app_docs: words searches, else path reads (the menu when neither is given)."""
    words = (tool_input or {}).get("words")
    if words and not (tool_input or {}).get("path"):
        return search(words)
    return read((tool_input or {}).get("path") or MENU_PATH)
