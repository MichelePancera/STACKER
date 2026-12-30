"""
Hand a finished question over to Moodle: write its XML where the user can
find it, and point them at their course's import page.

WHY THIS IS A HAND-OFF AND NOT A REAL "PUSH":
Michele asked (2026-07-16) for a button/Concierge instruction to "push the
question to Moodle." Researched first: **Moodle core has no web service for
importing questions** — there is no API in Moodle that accepts a question
file. Nothing in this project could have pushed one without either:

- installing a third-party plugin on the Moodle instance
  (local_questions_importer_ws is the only one that does this; Moodle 4.5+,
  needs admin rights, web services enabled, a service account and a token —
  and it's a low-adoption plugin, 7 active sites at the time of writing, so
  it would be a fragile hard dependency for this whole project); or
- driving Moodle's real import form with a headless browser, which needs a
  genuine Moodle password sitting in .env and breaks whenever Moodle
  changes that page.

Michele's own call, given those three options laid out: hand off instead.
This automates everything up to the final click — the question comes out of
the bank as a real, named, importable file, with a link straight to the
import page — and the user does the upload itself. No Moodle credentials
exist anywhere in this project as a result, which is also why this module
needs no secrets and can't break when Moodle changes.

WHY THE IMPORT URL IS CONFIGURED, NOT CONSTRUCTED:
The obvious-looking design is MOODLE_URL + a course id, with this file
building "{base}/question/import.php?courseid={id}" itself. That path is
not stable across Moodle: it moved once when question banks were
reorganized into qbank plugins (4.x), and again in Moodle 5.0, which turned
question banks into a separate activity module entirely — so the correct
path depends on a version this project has no way to detect and no reason
to track. MOODLE_IMPORT_URL instead holds the whole URL, copied once from
the browser by whoever set it up: it is right by construction on every
Moodle version and every question-bank layout, including ones that don't
exist yet, and it costs the user one paste. Everything still works with it
unset — you just get the file and are told to import it yourself.
"""

import os
import re
from dataclasses import dataclass
from typing import Optional
from xml.sax.saxutils import escape as xml_escape

from dotenv import load_dotenv

from agents import moodle_sites
from agents.moodle_import_defaults import make_import_safe

# Sits next to experiments/ rather than inside the question-bank clone: this
# is a transient hand-off artifact for a human to upload, not question-bank
# content, and writing it into the bank would put untracked junk in a real
# git repo whose whole state this project carefully manages.
_EXPORT_DIR_NAME = "moodle_exports"

# Where export_for_moodle() writes when its caller names no folder. A module
# setting, read at call time, so the desktop app can move it to the person's
# own folder (webapp/server/log_folder.py): inside the installed app, this
# project's folder may be read-only, and an update would wipe it.
EXPORT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), _EXPORT_DIR_NAME)


@dataclass
class MoodleExport:
    """
    Where a question's XML was written for the user to upload, and where to
    upload it. `import_url` is None when MOODLE_IMPORT_URL isn't configured
    — a normal, supported state (this project has never required a Moodle
    to exist), not a failure.
    """
    file_path: str
    import_url: Optional[str] = None


def moodle_import_url() -> Optional[str]:
    """
    The user's first Moodle's import page (agents/moodle_sites.py: their list,
    else the older MOODLE_IMPORT_URL in .env), or None if they never set one.
    """
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    load_dotenv(os.path.join(project_root, ".env"))
    return moodle_sites.first_import_url()


def import_pages_words() -> str:
    """
    Every Moodle's import page, for an assistant's answer: "" with none, the
    address alone with one, "Trieste (https://…), Test site (https://…)" with
    several (the person picks the course; the app can't know which).
    """
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    load_dotenv(os.path.join(project_root, ".env"))
    listed = moodle_sites.list_moodles()
    if len(listed) == 1:
        return listed[0]["import_url"]
    return ", ".join(f"{m['name']} ({m['import_url']})" for m in listed)


def _export_filename(relative_path: str) -> str:
    """
    A filename the user will recognize in their Downloads-style folder and
    in Moodle's own file picker: the question's own name, not a timestamp.
    'linear-algebra/intersecting_lines/intersecting_lines.xml' ->
    'intersecting_lines.xml'.

    Deliberately stable rather than unique — re-exporting the same question
    overwrites its own previous export, which is what you want for a
    hand-off file (the newest content, under the name you already know)
    rather than accumulating intersecting_lines_3.xml files nobody can tell
    apart. Nothing is lost: the real, versioned copy lives in the question
    bank's git history, which is the whole point of this project.
    """
    return os.path.basename(relative_path.replace("\\", "/"))


def import_safe_file(relative_path: str, xml: str) -> tuple:
    """
    (file name, content) of the Moodle-importable copy of `xml`: what
    export_for_moodle writes to disk, and what the web app sends as a
    download (phase 0, 2026-10-07: a hosted server can't write into the
    user's folders, so the browser saves the file). ValueError on empty XML,
    for the reason export_for_moodle gives.
    """
    if not xml.strip():
        raise ValueError(
            f"'{relative_path}' has no content yet — there's nothing to import into Moodle."
        )
    # Not verbatim: every element Moodle's importer would otherwise fill
    # in with its own (version- or site-dependent) default is written out
    # explicitly first — see agents/moodle_import_defaults.py for the
    # 2026-08-26 imports that made this necessary. The bank keeps its
    # compact form; only this hand-off copy is expanded.
    return _export_filename(relative_path), _for_moodle(xml)


# --- Several questions in one file (the UI restructure's Download for Moodle, 2026-10-30) ----------
#
# Ticked questions, a category, or the whole bank, as ONE Moodle XML file: Moodle imports a file
# with many questions in one go, and its category lines put each question where the bank keeps it
# ("Get category from file", ticked by default on Moodle's import page). Every question is made
# import-safe, as a single question's download is. Built for docs/ui_restructure.md §8.4.

_QUESTION_BLOCK = re.compile(r"<question\b[^>]*>.*?</question>", re.DOTALL)
_CATEGORY_BLOCK = re.compile(r"""^<question\s+type\s*=\s*["']category["']""")
_CATEGORY_TEXT = re.compile(r"<category>\s*<text>(.*?)</text>", re.DOTALL)
# Characters a downloaded file's name may hold: it travels in a header, which takes no others.
_PLAIN = re.compile(r"[^A-Za-z0-9_.-]+")


def plain_file_name(name: str, fallback: str = "questions") -> str:
    """`name` with every character a download's header can't carry made "-" ("Stand-in bank" -> "Stand-in-bank")."""
    return _PLAIN.sub("-", name).strip("-.") or fallback


def category_text_of(category_file_xml: str) -> Optional[str]:
    """The category path a gitsync category file names ("$course$/top/Geometry"), unescaped; None when it names none."""
    from html import unescape

    found = _CATEGORY_TEXT.search(category_file_xml or "")
    return unescape(found.group(1).strip()) if found and found.group(1).strip() else None


def moodle_category_for(bank_name: str, relative_path: str, layout: str = "native",
                        gitsync_categories: Optional[dict] = None) -> str:
    """
    The Moodle category a question goes into on import, kept from the bank:
    - a gitsync bank's folders ARE its Moodle categories: the one its folder's
      gitsync_category.xml names (`gitsync_categories`: {folder: category
      path}), else "$course$/top/<its folders>";
    - a native bank's categories go under one named after the bank,
      "$course$/top/<bank>/<category>", so a download never scatters
      questions at the top of the course's question bank, and a question at
      the bank's top still lands in a category of its own.
    """
    from agents.quiz import bank_category

    if layout == "gitsync":
        folder = os.path.dirname(relative_path.replace("\\", "/"))
        named = (gitsync_categories or {}).get(folder)
        if named:
            return named
        if folder:
            return "$course$/top/" + folder
    top = bank_name.replace("/", "-").strip() or "Questions"
    parts = [part.replace("/", "-") for part in bank_category(relative_path, layout).split("/") if part]
    return "$course$/top/" + "/".join([top, *parts])


def bank_export_file_name(bank_name: str, paths: list, category: Optional[str] = None) -> str:
    """
    The download's name: one question keeps its own file name (as its single
    download always has); a category is "<bank>_<category>.xml"; the whole
    bank "<bank>_all-questions.xml"; ticked questions "<bank>_<n>-questions.xml".
    """
    if len(paths) == 1 and category is None:
        return plain_file_name(_export_filename(paths[0]), "question.xml")
    bank = plain_file_name(bank_name, "bank")
    if category is not None:
        return f"{bank}_{plain_file_name(category.replace(' / ', '-'), 'all-questions')}.xml"
    return f"{bank}_{len(paths)}-questions.xml"


def bank_export(bank_name: str, questions: dict, layout: str = "native",
                gitsync_categories: Optional[dict] = None) -> str:
    """
    One Moodle XML file holding every question in `questions` ({path: XML}),
    each after the category line that puts it where the bank keeps it
    (moodle_category_for), categories in order and questions in path order
    within each, made import-safe (agents/moodle_import_defaults.py: the
    bank's rule, never compact). A question file's own category lines are
    left out: the file's are the bank's. ValueError, in words for the
    person, for a file with no question in it yet (an empty new question on
    a draft) or none asked for.
    """
    if not questions:
        raise ValueError("There are no questions to download. Tick some, or pick a category that has some.")
    by_category: dict = {}
    for path in sorted(questions):
        blocks = [b for b in _QUESTION_BLOCK.findall(questions[path] or "") if not _CATEGORY_BLOCK.match(b)]
        if not blocks:
            raise ValueError(f"'{path}' has no question in it yet, so nothing was downloaded. "
                             "Write it first, or leave it out.")
        category = moodle_category_for(bank_name, path, layout, gitsync_categories)
        by_category.setdefault(category, []).extend(blocks)
    parts = ['<?xml version="1.0" encoding="UTF-8"?>', "<quiz>"]
    for category in sorted(by_category):
        parts.append(f"  <question type=\"category\">\n    <category>\n      <text>{xml_escape(category)}</text>\n"
                     f"    </category>\n  </question>")
        parts.extend("  " + block for block in by_category[category])
    parts.append("</quiz>")
    return _for_moodle("\n".join(parts) + "\n")


def _for_moodle(xml: str) -> str:
    """Every value written out, and the STACK version of a question that has none."""
    from agents.bank_settings import with_a_version   # imported here: bank_settings imports the bank's module
    return with_a_version(make_import_safe(xml))


def export_for_moodle(relative_path: str, xml: str, export_dir: Optional[str] = None) -> MoodleExport:
    """
    Write `xml` out as a Moodle-importable file for `relative_path`, and
    report where it went and where to upload it.

    Takes the XML explicitly rather than fetching it, so each caller stays
    in charge of WHICH version it hands over — they legitimately differ:
    the Concierge exports what's saved in the bank's main branch, while
    the UI's button exports exactly what's on screen in the preview panel,
    which mid-session may be an unmerged draft. Both are the right answer
    to what was actually asked.

    Raises ValueError on empty XML: a question with no content produces a
    file Moodle rejects outright, so failing here with a sentence the user
    can act on beats handing them a file that fails confusingly later.
    """
    filename, content = import_safe_file(relative_path, xml)
    if export_dir is None:
        export_dir = EXPORT_DIR
    os.makedirs(export_dir, exist_ok=True)

    file_path = os.path.join(export_dir, filename)
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    return MoodleExport(file_path=file_path, import_url=moodle_import_url())


def describe_export(export: MoodleExport) -> str:
    """
    One human-readable "here's what to do next", shared by both callers (the
    Concierge tool and the UI button) so they can't drift into telling the
    user two different stories about the same feature.
    """
    if export.import_url:
        return (
            f"Saved to {export.file_path}. Import it at {export.import_url} — choose "
            f"'Moodle XML format', upload that file, and it lands in the course's "
            f"question bank."
        )
    return (
        f"Saved to {export.file_path}. Import it from your course's question bank "
        f"(Question bank -> Import -> 'Moodle XML format', upload that file). Add "
        f"your course's import page in Settings › Moodle (or moodles.json) and this "
        f"will link you straight there next time."
    )
