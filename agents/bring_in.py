"""
Bringing questions in from a Moodle XML file (2026-12-28): a teacher's own questions, exported from Moodle, or one an
ordinary AI chat wrote. Until now a question could only be written here: a blind tester with a broken question on
their computer found no way in at all (New question, Questions and the chat's paperclip each refused the file).

Two doors, one code: "Bring in from Moodle" on Questions (webapp/server/bring_in_routes.py, no AI), and the file
attached in the chat, which the Guide checks, puts right or adds (agents/guide_work.py).

- found_in(xml): what the file holds, in its order. Only STACK questions come in: the app neither checks nor shows
  any other type, so each of those is listed with why it stays out.
- keep(name, xml) / kept(file): the chat's file, held on this computer (the private materials folder), so a message
  carries its name and what is in it, never 40 KB of XML to an assistant.
- add(...): the chosen questions in ONE commit on the bank's main, as the person: they pressed the button, or asked.
  Written as every question is (stored_form: import-safe, with the bank's settings), under a name no question has.
- already_here(found, bank): which of them the bank has, and whether the file's says anything else. A question corrected
  in Moodle and brought in again is the next version of the one here (add's `over`), not a second one: until 2026-12-30
  bringing the same file back made a copy of every question.

A file that isn't well-formed XML is not turned away with a parser's message: chats write `&` and `<` unescaped, so
the line and what is near it are said.

Other option considered: each question as a draft with its pull request, as a new question is. Thirty pull requests
to press through for a course somebody already teaches with; what they bring in is theirs and in use.
"""

import hashlib
import html
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Optional
from urllib.parse import unquote

MOST_QUESTIONS = 2000   # a whole course: the first thing a newcomer does is bring in the bank they have (2026-12-29)
MOST_BYTES = 60_000_000
_FILE_ID = re.compile(r"^[0-9a-f]{12}$")
_OPENING = re.compile(r"<question\b[^>]*\btype\s*=")
_WHOLE = re.compile(r"<question\b[^>]*>.*?</question>", re.S)


@dataclass
class Found:
    """A question of the file: `number` from 1, `category` as the file has it ("A / B"), `problem` why it can't come in."""
    number: int
    name: str
    kind: str
    category: str
    xml: str
    problem: str = ""


def _text(element, path: str) -> str:
    found = element.find(path)
    return " ".join("".join(found.itertext()).split()) if found is not None else ""


def pictures_of(xml: str) -> dict:
    """{"come": how many files the question carries, "missing": [the names its texts show and the file doesn't carry]}."""
    carried = {html.unescape(name) for name in re.findall(r'<file\b[^>]*\bname="([^"]+)"', xml)}
    shown = {unquote(html.unescape(name)) for name in re.findall(r"@@PLUGINFILE@@/([^\"'\s<>?]+)", xml)}
    return {"come": len(carried), "missing": sorted(name for name in shown if name.rpartition("/")[2] not in carried)}


def _category(text: str) -> str:
    """`$course$/top/Default for X: 1/Algebra` as the bank can write it: "Default for X 1 / Algebra" (its folders)."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    parts = [p.strip() for p in text.replace("//", "\0").split("/")]
    parts = [" ".join(re.sub(r"[^\w \-]", " ", p.replace("\0", " ")).split()) for p in parts if not re.fullmatch(r"\$\w+\$", p)]
    parts = [p for p in parts if p]
    if parts and parts[0].lower() == "top":
        parts = parts[1:]
    return " / ".join(parts)


def _with_ampersands(xml: str) -> str:
    """The file with each bare & (and &nbsp;, which XML doesn't know) written as &amp;, outside CDATA: what a chat gets wrong."""
    parts = re.split(r"(<!\[CDATA\[.*?\]\]>)", xml, flags=re.S)
    return "".join(part if part.startswith("<![CDATA[") else re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)", "&amp;", part)
                   for part in parts)


def _parsed(xml: str):
    text = xml.lstrip("\ufeff \t\r\n")
    try:
        return ET.fromstring(text.encode("utf-8") if text.startswith("<?xml") and "utf-8" in text[:80].lower() else text)
    except (ET.ParseError, ValueError) as problem:
        line = getattr(problem, "position", (0, 0))[0]
        lines = text.splitlines()
        near = f" (line {line}: {lines[line - 1].strip()[:120]})" if 0 < line <= len(lines) else ""
        raise ValueError("The file isn't well-formed XML, so Moodle would refuse it too. Often it is an & or a < written "
                         f"as it is in a text outside CDATA, or a tag never closed{near}.") from None


def found_in(xml: str) -> list:
    """Every question of a Moodle XML file. ValueError, in words for the person, for a file that holds none."""
    if len(xml.encode("utf-8")) > MOST_BYTES:
        raise ValueError("The file is over 60 MB. Export a category at a time from Moodle.")
    if not _OPENING.search(xml):
        raise ValueError("This isn't a Moodle XML file with questions in it. In Moodle: Question bank > Export > Moodle XML format.")
    if re.search(r"<!(DOCTYPE|ENTITY)", xml[:2000], re.I):
        raise ValueError("The file declares a document type of its own, which a Moodle export never does: it wasn't read.")
    try:
        root = _parsed(xml)
    except ValueError:
        repaired = _with_ampersands(xml)
        if repaired == xml:
            raise
        xml, root = repaired, _parsed(repaired)
    category, found = "", []
    questions = [root] if root.tag == "question" else list(root.iter("question"))
    # Each question as the file writes it, CDATA and all; rebuilt from what was read only when the two don't line up.
    as_written = _WHOLE.findall(xml)
    if len(as_written) != len(questions):
        for question in questions:
            question.tail = None
        as_written = [ET.tostring(question, encoding="unicode") for question in questions]
    for question, text in zip(questions, as_written):
        kind = question.get("type") or ""
        if kind == "category":
            category = _category(_text(question, "category/text"))
            continue
        problem = "" if kind == "stack" else f"not a STACK question ({kind}): it stays in Moodle"
        found.append(Found(len(found) + 1, _text(question, "name/text") or f"Question {len(found) + 1}", kind, category,
                           '<?xml version="1.0" encoding="UTF-8"?>\n<quiz>\n'
                           + text + "\n</quiz>\n", problem))
    if not found:
        raise ValueError("The file holds categories but no questions.")
    if len(found) > MOST_QUESTIONS:
        raise ValueError(f"The file holds {len(found)} questions; at most {MOST_QUESTIONS} at a time. Export a category at a time.")
    return found


# --- The chat's file ------------------------------------------------------------------------------


def _folder() -> str:
    from agents.materials import private_dir
    return os.path.join(private_dir(), "from_moodle")


def keep(name: str, xml: str) -> str:
    """Hold an attached file; the line about it that goes with the person's message."""
    file_id = hashlib.sha256(xml.encode("utf-8")).hexdigest()[:12]
    if len(xml.encode("utf-8")) > MOST_BYTES:
        raise ValueError(f"{name} is over 60 MB. Export a category at a time from Moodle.")
    os.makedirs(_folder(), exist_ok=True)
    with open(os.path.join(_folder(), file_id + ".xml"), "w", encoding="utf-8", newline="") as f:
        f.write(xml)
    try:
        found = found_in(xml)
        holds = f"{len(found)} question{'s' if len(found) != 1 else ''}: " + "; ".join(
            f"{q.number}. {q.name}" + (f" ({q.problem})" if q.problem else "") for q in found[:30])
        holds += f"; and {len(found) - 30} more" if len(found) > 30 else ""
    except ValueError as problem:
        holds = f"it can't be read as it is. {problem}"
    return f"[Attached: the Moodle file “{name}”, from_file \"{file_id}\". It holds {holds}]"


def kept(file_id: str) -> str:
    """The text of a file held by keep(). ValueError when there is none."""
    path = os.path.join(_folder(), f"{file_id}.xml")
    if not _FILE_ID.match(file_id or "") or not os.path.isfile(path):
        raise ValueError(f"There is no attached file '{file_id}'. Ask the user to attach it again.")
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def one_of(file_id: str, number: Optional[int]) -> Found:
    """One question of an attached file, by its number (the only one when there is one)."""
    found = found_in(kept(file_id))
    if number is None and len(found) == 1:
        number = 1
    chosen = next((q for q in found if q.number == number), None)
    if chosen is None:
        raise ValueError(f"Say which question of the file: a number from 1 to {len(found)}.")
    if chosen.problem:
        raise ValueError(f"“{chosen.name}” is {chosen.problem}.")
    return chosen


# --- Into the bank --------------------------------------------------------------------------------


def _known_by(xml: str) -> tuple:
    """(ID number, name) of a question, as the bank and Moodle know it; "" for none."""
    def of(pattern: str) -> str:
        found = re.search(pattern, xml, re.S)
        return html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", found.group(1))).strip() if found else ""
    return of(r"<idnumber>(.*?)</idnumber>"), of(r"<question\b[^>]*\btype=\"stack\"[^>]*>.*?<name>\s*<text>(.*?)</text>")


def already_here(found: list, bank) -> dict:
    """
    {number: {"path", "same", "what": [the parts the file has otherwise], "parts" and "others": how (version_changes)}} for the questions the bank already has:
    by ID number, else by name when no other question here, or in the file, has that name. Reads the bank only.
    """
    from agents import question_bank
    from agents.version_changes import changes
    here = question_bank.read_all_question_files(bank_root=bank.path, layout=bank.layout)
    by_id, by_name = defaultdict(list), defaultdict(list)
    for path, xml in here.items():
        number, name = _known_by(xml)
        by_id[number].append(path)
        by_name[name].append(path)
    ours = [(q, *_known_by(q.xml)) for q in found if not q.problem]
    ids, names = Counter(number for _, number, _ in ours), Counter(name for _, _, name in ours)
    known, taken = {}, set()
    for q, number, name in ours:
        paths = by_id[number] if number and ids[number] == 1 and by_id.get(number) else []
        if not paths and name and names[name] == 1:
            # The same name with another ID number is another question.
            paths = [p for p in by_name.get(name, []) if not number or _known_by(here[p])[0] in ("", number)]
        if len(paths) == 1 and paths[0] not in taken:
            taken.add(paths[0])
            known[q.number] = paths[0]

    def against(number: int) -> dict:
        path = known[number]
        xml = next(q.xml for q in found if q.number == number)
        try:
            told = changes(here[path], question_bank.stored_form(xml, bank.path))
        except (ValueError, SyntaxError):   # one of the two can't be compared: shown as different, to look at
            return {"path": path, "same": False, "what": [], "parts": [], "others": []}
        others = [o for o in told["others"] if not o.startswith("the STACK version")]
        what = [part["name"] for part in told["parts"]] + others
        # Line by line too: "New version · question text" didn't say what the bank's one would lose (T28, 2026-12-31).
        return {"path": path, "same": not what, "what": what, "parts": told["parts"], "others": others}
    return {number: against(number) for number in known}


def add(found: list, bank, category: Optional[str] = None, over: Optional[dict] = None) -> dict:
    """
    Add these questions to the bank in one commit; {number: its path in the bank}. `category`: where all of them
    go; None: each in the category the file gives it. `over`: {number: the path of the question here it is the next
    version of} (already_here). ValueError in words when one can't come in.
    """
    from agents import question_bank
    from agents.new_question import file_name_for, save_path_for
    if not found:
        raise ValueError("No question was chosen.")
    for q in found:
        if q.problem:
            raise ValueError(f"“{q.name}” is {q.problem}.")
    layout = question_bank._layout_for(bank.layout)
    root = question_bank._resolve_bank_root(bank.path)
    files, paths = {}, {}
    with question_bank._new_question_lock(root):
        here = question_bank.list_question_files(root, layout=bank.layout)
        taken = question_bank._paths_held_by_drafts(root, bank.layout) | set(here)
        folders = {path.rpartition("/")[0] for path in here}
        for q in found:
            if (over or {}).get(q.number) in here:
                paths[q.number] = over[q.number]
                files[over[q.number]] = q.xml
                continue
            wanted = save_path_for(q.category if category is None else category, file_name_for(q.name, set()))
            if layout.managed_externally and wanted.rpartition("/")[0] not in folders:
                raise ValueError("This bank is linked to Moodle by gitsync, which makes its categories: choose one it already has.")
            if layout.supports_folder_per_question:
                wanted = question_bank._nest_new_question_path(wanted)
            path = _free(wanted, taken, layout.supports_folder_per_question)
            taken.add(path)
            paths[q.number] = path
            files[path] = q.xml
        what = f"“{found[0].name}”" if len(found) == 1 else f"{len(found)} questions"
        question_bank.write_question_files(files, f"Bring in {what} from a Moodle file", bank_root=root, layout=bank.layout)
    return paths


def _free(path: str, taken: set, nested: bool) -> str:
    """A path no question has, case aside (Windows): a/b/b.xml, then a/b_2/b_2.xml (nested) or a/b_2.xml."""
    folder, _, name = path.rpartition("/")
    stem, held, number = name[:-len(".xml")], {t.lower() for t in taken}, 1
    parent = folder.rpartition("/")[0] if nested else folder
    while path.lower() in held:
        number += 1
        new = f"{stem}_{number}"
        path = "/".join(part for part in (parent, new if nested else "", f"{new}.xml") if part)
    return path
