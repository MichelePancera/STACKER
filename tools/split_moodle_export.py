"""
A Moodle question export, split into a bank in gitsync's shape (Michele, 2026-11-27: the community's STACK
banks, each in a repo of its own that Moodle's qbank_gitsync can sync, checked and improved like the open
bank; issue #74's pass applied to them).

    python tools/split_moodle_export.py --export "questions-STACK for Basic Maths-....xml" --out C:/path/to/repo

THE SHAPE (as STACK's own library has it, samplequestions/stacklibrary, and agents/question_bank.py's gitsync
BankLayout reads it):
- top/<category folders>/<question>.xml: one question a file, inside <quiz>; a STACK question written out
  import-safe (agents/moodle_import_defaults.py: the bank never holds compact XML, CLAUDE.md).
- top/<category folders>/gitsync_category.xml: the category's full path, as the export names it without
  `$course$/` (STACK's library writes `top/stacklibrary/...`).
- A folder's and a file's name is the category's or question's own, made file-safe; two questions with the
  same name in one category get -2, -3 after it, in the export's order, so a rerun gives the same files.
Every other question type (multichoice, cloze, ...) is written too, as the export has it: it belongs to the
bank, though STACKER neither checks nor indexes it.
- --leave-out names a category (its path below top/, e.g. "STACK for Applied Mathematics/A teacher's questions"),
  left out with its subcategories and their questions: Michele (2026-11-27) leaves out every category named
  after a person, open or not, to be safe.

NOT VERIFIED YET: an import of such a repo through qbank_gitsync itself; the category text format is taken
from STACK's library, which gitsync writes.
"""

import argparse
import collections
import os
import re
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

CATEGORY_FILE = "gitsync_category.xml"
_QUESTION = re.compile(r'<question type="([^"]+)">.*?</question>', re.S)
_CATEGORY_TEXT = re.compile(r"<category>\s*<text>(.*?)</text>", re.S)
_NAME = re.compile(r"<name>\s*<text>(.*?)</text>", re.S)
_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)
_UNSAFE = re.compile(r"[^A-Za-z0-9_]+")

_CATEGORY_XML = """<?xml version="1.0" encoding="UTF-8"?>
<quiz>
  <question type="category">
    <category>
      <text>{path}</text>
    </category>
    <info format="moodle_auto_format">
      <text/>
    </info>
    <idnumber/>
  </question>
</quiz>
"""


def file_safe(name: str) -> str:
    """A category's or question's name as a file name: letters, digits and _, every other run one '-'."""
    safe = _UNSAFE.sub("-", _CDATA.sub(r"\1", name)).strip("-")
    return safe[:80].rstrip("-") or "unnamed"


def category_path(text: str) -> str:
    """`$course$/top/A/B` -> `top/A/B` (a category's path as gitsync's marker file has it)."""
    text = _CDATA.sub(r"\1", text).strip()
    return re.sub(r"^\$[a-z]+\$/", "", text)


def _left_out(path: str, leave_out) -> bool:
    below_top = re.sub(r"^top/", "", path)
    return any(below_top == c or below_top.startswith(c.rstrip("/") + "/") for c in leave_out)


def split(export_xml: str, leave_out=()) -> list:
    """
    (path in the repo, its text) of every file, in the export's order: category markers and questions; the
    categories in `leave_out` (paths below top/) left out with everything under them.
    """
    from agents.moodle_import_defaults import make_import_safe
    files, folder, taken, skipping = [], "top", collections.Counter(), False
    for match in _QUESTION.finditer(export_xml):
        kind, xml = match.group(1), match.group(0)
        if kind == "category":
            path = category_path(_CATEGORY_TEXT.search(xml).group(1))
            skipping = _left_out(path, leave_out)
            if skipping:
                continue
            parts = path.split("/")
            folder = "/".join(["top"] + [file_safe(p) for p in parts[1:]] if parts[0] == "top"
                              else ["top"] + [file_safe(p) for p in parts])
            files.append((f"{folder}/{CATEGORY_FILE}", _CATEGORY_XML.format(path=path)))
            continue
        if skipping:
            continue
        name = _NAME.search(xml)
        base = file_safe(name.group(1) if name else kind)
        # The first free name, case aside (Windows): "Q", "Q", then a question named "Q 2" got "Q-2" twice and the
        # second overwrote the first (4 questions of a bank lost, 2026-11-27).
        stem, number = base, 1
        while (folder, stem.lower()) in taken:
            number += 1
            stem = f"{base}-{number}"
        taken[(folder, stem.lower())] += 1
        text = f'<?xml version="1.0" encoding="UTF-8"?>\n<quiz>\n  {xml}\n</quiz>\n'
        if kind == "stack":
            text = make_import_safe(text)
        files.append((f"{folder}/{stem}.xml", hide_concept_links(text)))
    return files


# The design document a question's description links to (`<p id="concept">https://docs.google.com/...</p>`, the
# community banks' template): often a team's own document, so the link goes and the line stays (Michele,
# 2026-11-27). Only that line: a link students see (a worked solution in the feedback) is part of the question.
CONCEPT_HIDDEN = "a design document, not public (its link removed by STACKER, 2026-11-27)"
# Also its typo `<p>id="concept">https://...</p>` (a basic-maths question, 2026-11-27).
_CONCEPT = re.compile(r'(<p id="concept">|<p>id="concept">)(.*?)(</p>)', re.S)


def hide_concept_links(xml: str) -> str:
    """The question with every concept line's link replaced by CONCEPT_HIDDEN; a line without a link stays."""
    return _CONCEPT.sub(lambda m: m.group(1) + CONCEPT_HIDDEN + m.group(3) if "http" in m.group(2) else m.group(0), xml)


def hide_links_in(bank_dir: str) -> int:
    """hide_concept_links() on every file of a bank already split; returns how many files changed."""
    changed = 0
    for dirpath, _dirs, names in os.walk(os.path.join(bank_dir, "top")):
        for name in names:
            if not name.endswith(".xml"):
                continue
            path = os.path.join(dirpath, name)
            with open(path, encoding="utf-8", newline="") as f:
                text = f.read()
            hidden = hide_concept_links(text)
            if hidden != text:
                with open(path + ".tmp", "w", encoding="utf-8", newline="") as f:
                    f.write(hidden)
                os.replace(path + ".tmp", path)
                changed += 1
    return changed


def write(files: list, out_dir: str) -> collections.Counter:
    """Writes the files under out_dir (LF line ends); returns how many of each question type."""
    counts = collections.Counter()
    for path, text in files:
        target = os.path.join(out_dir, *path.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        kind = _QUESTION.search(text)
        counts[kind.group(1) if kind else "?"] += 1
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--export", help="the Moodle XML export")
    parser.add_argument("--out", required=True, help="the bank repo's folder (top/ is written in it)")
    parser.add_argument("--leave-out", action="append", default=[],
                        help="a category to leave out, with everything under it (its path below top/)")
    parser.add_argument("--hide-links-only", action="store_true",
                        help="only remove the concept links from a bank already split, in place")
    args = parser.parse_args()
    if args.hide_links_only:
        print(f"{hide_links_in(args.out)} files changed")
        return 0
    if not args.export:
        parser.error("--export is needed, unless --hide-links-only")
    with open(args.export, encoding="utf-8") as f:
        counts = write(split(f.read(), args.leave_out), args.out)
    print(", ".join(f"{n} {kind}" for kind, n in counts.most_common()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
