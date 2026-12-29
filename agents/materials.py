"""
The person's own materials (notes, exercise sheets, a book as a PDF, a photo
of a page), which the agents (the Concierge, the orchestrator, the Planner and
the Author) can read to make or change a question from them.

EVERY AGENT KNOWS THEY ARE THERE (Michele, 2026-10-23: "all of them should
check if they are useful by default ... or ask the user if and which should
be used"): the opening of the Planner and of the orchestrator, and the
Author's reference block, carry names_line() below, the materials' names,
and each agent's instructions say to check them or ask which to use.

WHERE THEY LIVE (Michele, 2026-10-12):
- SHARED with a bank: in that bank's `materials/` folder on main, so every
  collaborator gets them through git. Adding or removing one is a commit
  pushed straight to main, as the person who did it (agents/question_bank.py,
  write_repo_files_bytes): the person asked for it in the app at that moment.
- PRIVATE: in a folder on this computer only (MATERIALS_DIR in .env; in the
  desktop app, "materials" in its data folder). Private materials are the
  person's own, so they show in every bank.

Each material has a name the agents use: "shared/<file>" or "private/<file>".

WHAT AN AGENT READS: always text. A PDF's text page by page (pypdf: BSD,
pure Python; PyMuPDF would be AGPL); a .txt/.md/.tex/.docx file cut into
"pages" of about PAGE_CHARS characters; an image's transcription, made once
when it is added (agents/attachments.py, plan decision 41) and kept beside it
as "<file>.txt". A scanned PDF has no text layer and reads as empty pages:
the menu says so.

The agents reach them through two read-only tools, READ_MATERIAL_TOOL and
SEARCH_MATERIALS_TOOL (execute_material_tool below). Search is keyword search
(plan, "Uploads ... keyword search first": no embedding model, so no
model-agnosticism question yet).
"""

import io
import os
import re
import threading
import unicodedata
import zipfile
from dataclasses import dataclass
from typing import Callable, Optional
from xml.etree import ElementTree

from agents import question_bank

SHARED, PRIVATE = "shared", "private"
SHARED_FOLDER = "materials"

# What can be added. Images are read into text when added.
TEXT_SUFFIXES = (".txt", ".md", ".tex")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg")
ALLOWED_SUFFIXES = (".pdf", ".docx") + TEXT_SUFFIXES + IMAGE_SUFFIXES
# GitHub refuses files over 100 MB and warns over 50 MB; a course PDF is well under this.
MAX_MATERIAL_BYTES = 25_000_000
# The suffix of an image's kept transcription.
TRANSCRIPTION_SUFFIX = ".txt"

# A text file's "page", in characters (about a printed page).
PAGE_CHARS = 4000
# The most one read_material call returns: pages, and characters overall.
MAX_PAGES_PER_READ = 10
MAX_CHARS_PER_READ = 40_000
# How many matching pages a search answers, and the excerpt around each match.
MAX_SEARCH_HITS = 8
EXCERPT_CHARS = 240

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class MaterialRefused(ValueError):
    """A material that can't be added, read or removed, with the reason in plain words."""


@dataclass(frozen=True)
class Material:
    """One material: its name for the agents ("shared/x.pdf"), where it lives, and what identifies this version of it."""

    name: str
    scope: str           # SHARED or PRIVATE
    filename: str        # the file's name inside its folder (may include subfolders for shared ones)
    size: int
    version: str         # a shared file's blob sha, a private file's mtime: the text cache's key
    transcription_version: str = ""  # an image's kept transcription, the same way


def private_dir() -> str:
    """This computer's private materials folder: MATERIALS_DIR, or materials_private/ in the project (untracked)."""
    from dotenv import load_dotenv

    load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))
    return os.environ.get("MATERIALS_DIR") or os.path.join(_PROJECT_ROOT, "materials_private")


def _suffix(filename: str) -> str:
    return os.path.splitext(filename)[1].lower()


def _is_transcription_of(filename: str, others: set) -> bool:
    """Whether `filename` is an image's kept transcription ("photo.jpg.txt" beside "photo.jpg"), not a material of its own."""
    return filename.endswith(TRANSCRIPTION_SUFFIX) and filename[: -len(TRANSCRIPTION_SUFFIX)] in others \
        and _suffix(filename[: -len(TRANSCRIPTION_SUFFIX)]) in IMAGE_SUFFIXES


# --- Listing --------------------------------------------------------------------------------


def list_materials(bank_root: Optional[str], fetch: bool = True) -> list:
    """Every material this person can read in this bank: the bank's shared ones, then their private ones, each sorted by name."""
    return _shared_materials(bank_root, fetch) + _private_materials()


def _shared_materials(bank_root: Optional[str], fetch: bool) -> list:
    try:
        files = question_bank.list_repo_folder(SHARED_FOLDER, bank_root=bank_root, fetch=fetch)
    except (RuntimeError, ValueError, OSError):
        return []  # no bank, no folder or no remote to read: no shared materials (the private ones still show)
    by_name = {path[len(SHARED_FOLDER) + 1:]: (sha, size) for path, sha, size in files}
    names = set(by_name)
    materials = []
    for filename in sorted(by_name):
        if _is_transcription_of(filename, names) or _suffix(filename) not in ALLOWED_SUFFIXES:
            continue
        sha, size = by_name[filename]
        transcription = by_name.get(filename + TRANSCRIPTION_SUFFIX, ("", 0))[0]
        materials.append(Material(f"{SHARED}/{filename}", SHARED, filename, size, sha, transcription))
    return materials


def _private_materials() -> list:
    folder = private_dir()
    if not os.path.isdir(folder):
        return []
    names = set(os.listdir(folder))
    materials = []
    for filename in sorted(names):
        path = os.path.join(folder, filename)
        if not os.path.isfile(path) or _is_transcription_of(filename, names) or _suffix(filename) not in ALLOWED_SUFFIXES:
            continue
        stat = os.stat(path)
        transcription_path = path + TRANSCRIPTION_SUFFIX
        transcription = str(os.stat(transcription_path).st_mtime_ns) if os.path.isfile(transcription_path) else ""
        materials.append(Material(f"{PRIVATE}/{filename}", PRIVATE, filename, stat.st_size, str(stat.st_mtime_ns), transcription))
    return materials


def find_material(name: str, bank_root: Optional[str], fetch: bool = False) -> Material:
    """
    The material called `name` ("shared/x.pdf"); MaterialRefused, naming the menu, when there is none.
    A bare file name ("x.pdf") finds the one material with that file name: in the 2026-10-12
    round the Planner was refused one and spent its last tool round reading the menu.
    """
    wanted = name.strip().replace("\\", "/")
    materials = list_materials(bank_root, fetch=fetch)
    for material in materials:
        if material.name == wanted:
            return material
    same_file = [material for material in materials if wanted in (material.filename, material.filename.rsplit("/", 1)[-1])]
    if len(same_file) == 1:
        return same_file[0]
    if same_file:
        raise MaterialRefused(f"Several materials are called '{name}': "
                              f"{', '.join(m.name for m in same_file)}. Name one in full.")
    raise MaterialRefused(f"There is no material called '{name}'. Read 'menu' for the list.")


# --- Text ------------------------------------------------------------------------------------

# Extracted pages, by (name, version): a PDF of a few hundred pages takes seconds to read.
_PAGES_CACHE: dict = {}
_PAGES_CACHE_LOCK = threading.Lock()
_PAGES_CACHE_LIMIT = 64


def _bytes_of(material: Material, bank_root: Optional[str], transcription: bool = False) -> bytes:
    if material.scope == SHARED:
        sha = material.transcription_version if transcription else material.version
        return question_bank.read_repo_blob_bytes(sha, bank_root=bank_root)
    path = os.path.join(private_dir(), material.filename + (TRANSCRIPTION_SUFFIX if transcription else ""))
    with open(path, "rb") as f:
        return f.read()


def pages_of(material: Material, bank_root: Optional[str]) -> list:
    """The material's text, as a list of pages (see the module docstring for what a page is per kind)."""
    key = (material.name, material.version, material.transcription_version)
    with _PAGES_CACHE_LOCK:
        if key in _PAGES_CACHE:
            return _PAGES_CACHE[key]
    suffix = _suffix(material.filename)
    if suffix in IMAGE_SUFFIXES:
        text = _bytes_of(material, bank_root, transcription=True).decode("utf-8", "replace") \
            if material.transcription_version else ""
        pages = [text]
    elif suffix == ".pdf":
        pages = pdf_pages(_bytes_of(material, bank_root))
    elif suffix == ".docx":
        pages = text_pages(docx_text(_bytes_of(material, bank_root)))
    else:
        pages = text_pages(_bytes_of(material, bank_root).decode("utf-8", "replace"))
    with _PAGES_CACHE_LOCK:
        if len(_PAGES_CACHE) >= _PAGES_CACHE_LIMIT:
            _PAGES_CACHE.pop(next(iter(_PAGES_CACHE)))
        _PAGES_CACHE[key] = pages
    return pages


def pdf_pages(data: bytes) -> list:
    """A PDF's text, page by page; MaterialRefused for a file that isn't a readable PDF."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise MaterialRefused("This PDF is password-protected, so its text can't be read.")
        return [(page.extract_text() or "").strip() for page in reader.pages]
    except PdfReadError as error:
        raise MaterialRefused("This file isn't a readable PDF.") from error


def docx_text(data: bytes) -> str:
    """A Word file's text, a line per paragraph, its equations in LaTeX (its document.xml, read with the standard library)."""
    from agents.word_equations import M, latex_of
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as error:
        raise MaterialRefused("This file isn't a readable Word document.") from error
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def said(node) -> str:
        if node.tag == f"{w}t":
            return node.text or ""
        if node.tag in (f"{w}tab", f"{w}br"):
            return " "
        if node.tag == f"{M}oMath":
            return f"\\({latex_of(node)}\\)"
        if node.tag == f"{w}p":
            return ""   # a paragraph inside another (a text box) has its own line
        return "".join(said(child) for child in node)
    return "\n".join("".join(said(child) for child in paragraph) for paragraph in root.iter(f"{w}p"))


def text_pages(text: str) -> list:
    """Plain text cut into pages of about PAGE_CHARS characters, at line breaks where possible."""
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return [""]
    pages, current = [], ""
    for line in text.split("\n"):
        while len(line) > PAGE_CHARS:  # one huge line: cut it
            if current:
                pages.append(current)
                current = ""
            pages.append(line[:PAGE_CHARS])
            line = line[PAGE_CHARS:]
        if current and len(current) + len(line) + 1 > PAGE_CHARS:
            pages.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        pages.append(current)
    return pages


# --- The two tools -----------------------------------------------------------------------------

# DRAFT wording (2026-10-12), to be agreed with Michele before it ships: an
# agent reads these descriptions (CLAUDE.md, co-design).
READ_MATERIAL_TOOL = {
    "name": "read_material",
    "description": (
        "Read the user's own materials (notes, exercise sheets, books they uploaded). "
        "The name 'menu' lists them with their page counts."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Exact name from the menu, e.g. 'shared/cap3.pdf', or 'menu'."},
            "pages": {"type": "string", "description": "Pages to read, e.g. '4' or '4-6' (at most 10). Omit for the first pages."},
        },
        "required": ["name"],
    },
}

SEARCH_MATERIALS_TOOL = {
    "name": "search_materials",
    "description": "Search the user's materials for words; answers the best-matching pages with a short excerpt each.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Words to look for, e.g. 'Gram-Schmidt esercizio'."},
        },
        "required": ["query"],
    },
}

MATERIAL_TOOL_NAMES = frozenset({READ_MATERIAL_TOOL["name"], SEARCH_MATERIALS_TOOL["name"]})


def execute_material_tool(tool_name: str, tool_input: dict, bank_root: Optional[str]) -> str:
    """What the agent reads back from one of the two tools. Never raises: a problem is said as text, as every tool here does."""
    try:
        if tool_name == "read_material":
            name = str(tool_input.get("name", "") or "").strip()
            if not name or name.lower() == "menu":
                return menu(bank_root)
            return read_pages(name, str(tool_input.get("pages", "") or ""), bank_root)
        if tool_name == "search_materials":
            return search(str(tool_input.get("query", "") or ""), bank_root)
        return f"Error: unknown tool '{tool_name}'."
    except MaterialRefused as refusal:
        return f"Error: {refusal}"
    except Exception as error:  # a broken file, a git hiccup: the agent says so instead of the sitting crashing
        return f"Error: the material couldn't be read ({type(error).__name__})."


def names_line(bank_root: Optional[str]) -> str:
    """
    One line naming every material this person can read in this bank, "" when
    there is none: what an agent is told up front, so it knows to check them.
    Names only and no git fetch (the menu gives the pages), so it costs nothing
    to put in an opening; a material added in the last minutes may be missing.
    """
    try:
        names = [material.name for material in list_materials(bank_root, fetch=False)]
    except Exception:  # the line is a pointer: never let it fail the call it rides on
        return ""
    if not names:
        return ""
    return "The person's materials (read_material, search_materials): " + ", ".join(names) + "."


def menu(bank_root: Optional[str]) -> str:
    """Every material with its size in pages, shared first; a line saying there are none otherwise."""
    materials = list_materials(bank_root, fetch=True)
    if not materials:
        return "The user has no materials yet. They can add some on the Materials page."
    lines = []
    for material in materials:
        pages = pages_of(material, bank_root)
        empty = sum(1 for page in pages if not page.strip())
        note = ""
        if _suffix(material.filename) == ".pdf" and empty == len(pages):
            note = " (scanned: no text to read)"
        elif _suffix(material.filename) in IMAGE_SUFFIXES:
            note = " (an image, as its text)"
        lines.append(f"- {material.name}: {len(pages)} page{'s' if len(pages) != 1 else ''}{note}")
    return "Materials (shared ones come with the bank; private ones are the user's own):\n" + "\n".join(lines)


def _page_range(spec: str, page_count: int) -> range:
    """'4' or '4-6' (1-based, inclusive) as a range of indexes, capped at MAX_PAGES_PER_READ; empty: the first pages."""
    spec = spec.strip().replace(" ", "").replace("–", "-")
    if not spec:
        return range(0, min(page_count, MAX_PAGES_PER_READ))
    match = re.fullmatch(r"(\d+)(?:-(\d+))?", spec)
    if not match:
        raise MaterialRefused(f"'{spec}' isn't a page or a range of pages, like '4' or '4-6'.")
    first = int(match.group(1))
    last = int(match.group(2) or first)
    if first < 1 or last < first or first > page_count:
        raise MaterialRefused(f"Pages {spec} aren't in this material: it has {page_count} page{'s' if page_count != 1 else ''}.")
    last = min(last, page_count, first + MAX_PAGES_PER_READ - 1)
    return range(first - 1, last)


def read_pages(name: str, pages_spec: str, bank_root: Optional[str]) -> str:
    """The text of the pages asked for, each under its page number; says when it stopped early."""
    material = find_material(name, bank_root)
    pages = pages_of(material, bank_root)
    wanted = _page_range(pages_spec, len(pages))
    out, used = [], 0
    for index in wanted:
        text = pages[index] or "(no text on this page)"
        if used + len(text) > MAX_CHARS_PER_READ and out:
            out.append(f"[Stopped before page {index + 1}: too much text for one read. Ask for page {index + 1} onwards.]")
            break
        out.append(f"--- Page {index + 1} of {len(pages)} ---\n{text}")
        used += len(text)
    else:
        if wanted.stop < len(pages):
            out.append(f"[{len(pages) - wanted.stop} more page(s) after page {wanted.stop}.]")
    return f"{material.name}\n" + "\n\n".join(out)


def _folded(text: str) -> str:
    """Lower case without accents, so 'perché' matches 'perche' and 'Matrice' matches 'matrice'."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


@dataclass(frozen=True)
class SearchHit:
    """One page that matches: how many of the query's words it has, which material and page, and an excerpt around the first match."""

    words_found: int
    words_asked: int
    name: str
    page: int        # 1-based
    excerpt: str


def search_hits(query: str, bank_root: Optional[str], limit: int = MAX_SEARCH_HITS) -> tuple:
    """
    (hits, how many pages matched in all): the pages with more of the query's
    words first, then more matches. Case and accents don't count. Empty for
    a query with no words.
    """
    words = [w for w in re.findall(r"\w+", _folded(query)) if len(w) > 1]
    if not words:
        return [], 0
    found_pages = []
    for material in list_materials(bank_root, fetch=True):
        for index, page in enumerate(pages_of(material, bank_root)):
            folded = _folded(page)
            found = [w for w in words if w in folded]
            if found:
                found_pages.append((len(found), sum(folded.count(w) for w in found), material.name, index, page, found[0]))
    found_pages.sort(key=lambda hit: (-hit[0], -hit[1], hit[2], hit[3]))
    hits = []
    for found_count, _, name, index, page, first_word in found_pages[:limit]:
        at = _folded(page).find(first_word)
        start = max(0, at - EXCERPT_CHARS // 2)
        hits.append(SearchHit(found_count, len(words), name, index + 1, " ".join(page[start:start + EXCERPT_CHARS].split())))
    return hits, len(found_pages)


def search(query: str, bank_root: Optional[str]) -> str:
    """search_hits() as the agent reads it."""
    if not re.findall(r"\w\w+", query):
        return "Error: give some words to look for."
    hits, total = search_hits(query, bank_root)
    if not hits:
        return f"No page of the user's materials mentions {query.strip()}."
    lines = [f"- {h.name}, page {h.page} ({h.words_found} of {h.words_asked} words): …{h.excerpt}…" for h in hits]
    more = f"\n({total - len(hits)} more matching pages.)" if total > len(hits) else ""
    return "Best matches:\n" + "\n".join(lines) + more + "\nRead a page with read_material."


def material_pointer(name: str) -> str:
    """The line a message carries when the person points the assistant to one of their materials (the app's From materials)."""
    return f'[Material "{name}": read it with read_material]'


# --- Adding and removing ---------------------------------------------------------------------


def clean_filename(filename: str) -> str:
    """The file's own name, without folders, with only safe characters (letters of any language, digits, . - _ and spaces)."""
    name = os.path.basename((filename or "").replace("\\", "/")).strip()
    name = re.sub(r"[^\w.\- ]", "_", name).strip(" .")
    if not name or _suffix(name) not in ALLOWED_SUFFIXES:
        raise MaterialRefused(
            "Materials can be PDF, Word (.docx), text (.txt, .md, .tex) or images (PNG, JPEG)."
        )
    return name[:150]


def _a_free_name(name: str, data: bytes) -> str:
    """`name`, or "name 2.pdf", ... when a private material with other contents has it already."""
    stem, suffix = os.path.splitext(name)
    for number in range(1, 1000):
        candidate = name if number == 1 else f"{stem} {number}{suffix}"
        path = os.path.join(private_dir(), candidate)
        if not os.path.exists(path):
            return candidate
        with open(path, "rb") as f:
            if f.read() == data:
                return candidate
    return name


def add_material(data: bytes, filename: str, scope: str, bank_root: Optional[str],
                 transcribe: Optional[Callable] = None, keep: bool = False) -> Material:
    """
    Add a material and answer it. An image is read into text first (one
    billed call, `transcribe`: agents/attachments.py's reader by default), and
    the text is kept beside it. A file of the same name is replaced; with
    `keep` a different one stays, and this one is "sheet 2.pdf" (private only). A shared
    one is committed to the bank's main straight away (see the module
    docstring); MaterialRefused for a file that can't be a material.
    """
    if scope not in (SHARED, PRIVATE):
        raise MaterialRefused("A material is either shared with the bank or private.")
    name = clean_filename(filename)
    if not data:
        raise MaterialRefused("The file is empty.")
    if keep and scope == PRIVATE:
        name = _a_free_name(name, data)
    if len(data) > MAX_MATERIAL_BYTES:
        raise MaterialRefused(f"The file is too big ({len(data) / 1_000_000:.0f} MB; at most {MAX_MATERIAL_BYTES // 1_000_000} MB).")
    files = {name: data}
    suffix = _suffix(name)
    if suffix in IMAGE_SUFFIXES:
        from agents import attachments

        try:
            text = (transcribe or attachments.transcribe_image)(data, name)
        except attachments.ImageRefused as refusal:
            raise MaterialRefused(str(refusal)) from refusal
        files[name + TRANSCRIPTION_SUFFIX] = text.encode("utf-8")
    elif suffix == ".pdf":
        pdf_pages(data)  # refuse a broken PDF now, not when an agent first reads it
    elif suffix == ".docx":
        docx_text(data)
    if scope == SHARED:
        question_bank.write_repo_files_bytes(
            {f"{SHARED_FOLDER}/{filename}": content for filename, content in files.items()},
            f"Add material {name}", bank_root=bank_root,
        )
    else:
        folder = private_dir()
        os.makedirs(folder, exist_ok=True)
        for filename, content in files.items():
            with open(os.path.join(folder, filename), "wb") as f:
                f.write(content)
    return find_material(f"{scope}/{name}", bank_root)


def remove_material(name: str, bank_root: Optional[str]) -> None:
    """Remove a material (and an image's kept text); a shared one in one commit to the bank's main."""
    material = find_material(name, bank_root)
    if material.scope == SHARED:
        paths = [f"{SHARED_FOLDER}/{material.filename}"]
        if material.transcription_version:
            paths.append(f"{SHARED_FOLDER}/{material.filename}{TRANSCRIPTION_SUFFIX}")
        question_bank.delete_repo_paths(paths, f"Remove material {material.filename}", bank_root=bank_root)
        return
    path = os.path.join(private_dir(), material.filename)
    for doomed in (path, path + TRANSCRIPTION_SUFFIX):
        if os.path.isfile(doomed):
            os.remove(doomed)


def main(argv: Optional[list] = None) -> int:
    """
    For live tests and by hand:
        python -m agents.materials list BANK
        python -m agents.materials add BANK FILE [--shared]   (private unless --shared; an image is one billed call)
        python -m agents.materials remove BANK NAME
    """
    import sys

    from agents.question_banks import resolve_bank

    args = sys.argv[1:] if argv is None else argv
    if len(args) < 2 or args[0] not in ("list", "add", "remove"):
        print(main.__doc__)
        return 2
    bank_root = resolve_bank(args[1]).path
    try:
        if args[0] == "list":
            print(menu(bank_root))
        elif args[0] == "add":
            with open(args[2], "rb") as f:
                material = add_material(f.read(), os.path.basename(args[2]), SHARED if "--shared" in args else PRIVATE, bank_root)
            print(f"Added {material.name}")
        else:
            remove_material(args[2], bank_root)
            print(f"Removed {args[2]}")
    except MaterialRefused as refusal:
        print(refusal)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
