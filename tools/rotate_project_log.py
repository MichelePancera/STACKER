"""
Keep PROJECT_LOG.md to the current month: move earlier months into log/,
and keep an index of every entry at the bottom of PROJECT_LOG.md.

WHY THIS EXISTS (cleanup review, item E3, 2026-10-02):
By October 2026 PROJECT_LOG.md had 4,993 lines and over 1 MB, which made
it slow to open and hard to search. Splitting it once by hand would only
put the problem off by a month, so this script does the split and is run
again at the start of every month.

WHAT IT DOES:
1. Reads the entries of PROJECT_LOG.md. Every "## YYYY-MM-DD ..." heading
   below the "New entries go below" line starts one, and it runs up to
   the next. Their order is kept exactly as written (newest first).
2. Moves every entry from a month EARLIER than the current one into
   log/YYYY-MM.md, above anything already there (those files are newest
   first too). A month file that doesn't exist yet is created with a
   short header.
3. Rebuilds the index at the bottom of PROJECT_LOG.md from the headings
   in log/: one line per entry, grouped by month, newest month first.
   Many code comments say "see PROJECT_LOG.md, <date or title>"; searching
   PROJECT_LOG.md still finds that line, and the index names the month
   file to open.

Each entry moves byte for byte, nothing in it is rewritten. Running it a
second time in a row changes nothing.

USAGE (from the project root):
    python tools/rotate_project_log.py             # move earlier months, rebuild the index
    python tools/rotate_project_log.py --dry-run   # say what would move, change nothing
"""

import argparse
import datetime
import os
import re
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_FILE = os.path.join(PROJECT_ROOT, "PROJECT_LOG.md")
LOG_DIR = os.path.join(PROJECT_ROOT, "log")

# The line just above the first entry, in PROJECT_LOG.md and in every
# month file. Everything above it (the title, how to use the log, the
# standing principles) is never touched.
ENTRIES_MARKER = "<!-- New entries go below this line, newest first. -->"

# The index sits between these two lines and is regenerated on every
# run, so an edit made by hand between them would be lost.
INDEX_START = "<!-- index:start (written by tools/rotate_project_log.py; edits here are overwritten) -->"
INDEX_END = "<!-- index:end -->"

# An entry heading: "## " then a full date. The month is group 1.
ENTRY_HEADING = re.compile(r"^## (\d{4}-\d{2})-\d{2}\b.*$", re.MULTILINE)

# A month file's name: 2026-09.md
MONTH_FILE = re.compile(r"^(\d{4}-\d{2})\.md$")

# Spelled out rather than taken from strftime("%B"), which follows the
# machine's language setting.
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]


def month_title(month: str) -> str:
    """'2026-09' -> 'September 2026'."""
    year, number = month.split("-")
    return f"{MONTH_NAMES[int(number) - 1]} {year}"


def split_entries(region: str) -> tuple:
    """
    Cut the text below the marker into entries.

    Returns (lead, entries): `lead` is whatever comes before the first
    entry heading (normally a blank line), and `entries` is a list of
    (month, text) pairs, in the order they appear.
    """
    starts = [m.start() for m in ENTRY_HEADING.finditer(region)]
    if not starts:
        return region, []
    entries = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(region)
        text = region[start:end]
        entries.append((ENTRY_HEADING.match(text).group(1), text))
    return region[:starts[0]], entries


def _join_entries(texts: list) -> str:
    """Entries back into one block, each ending in exactly one blank line."""
    return "".join(t.rstrip("\n") + "\n\n" for t in texts)


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _new_month_file(month: str) -> str:
    return (
        f"# Project log: {month_title(month)}\n\n"
        "Entries moved here from `PROJECT_LOG.md` by `tools/rotate_project_log.py`,\n"
        "newest first. The index at the bottom of `PROJECT_LOG.md` lists every\n"
        "month's entries.\n\n"
        "---\n\n"
        f"{ENTRIES_MARKER}\n\n"
    )


def build_index(log_dir: str) -> str:
    """The index block (markers included), built from the month files in log/."""
    months = []
    if os.path.isdir(log_dir):
        months = sorted((m.group(1) for m in map(MONTH_FILE.match, os.listdir(log_dir)) if m),
                        reverse=True)
    lines = [INDEX_START, "## Index of earlier months", ""]
    if not months:
        lines += ["(none yet)", ""]
    for month in months:
        headings = [h.group(0)[3:].strip()
                    for h in ENTRY_HEADING.finditer(_read(os.path.join(log_dir, f"{month}.md")))]
        lines.append(f"### {month_title(month)}: [log/{month}.md](log/{month}.md), "
                     f"{len(headings)} entries")
        lines.append("")
        lines += [f"- {h}" for h in headings]
        lines.append("")
    lines.append(INDEX_END)
    return "\n".join(lines) + "\n"


def rotate(log_file: str, log_dir: str, current_month: str, dry_run: bool = False) -> dict:
    """
    Move every entry older than `current_month` ('YYYY-MM') out of
    `log_file` into `log_dir`, then rebuild the index. Returns
    {month: number of entries moved}.

    Refuses (ValueError) when a marker is missing, rather than guess where
    the entries or the index begin.
    """
    text = _read(log_file)
    for marker in (ENTRIES_MARKER, INDEX_START, INDEX_END):
        if marker not in text:
            raise ValueError(f"{os.path.basename(log_file)} has no line {marker!r}; "
                             "put it back before running this.")
    head, rest = text.split(ENTRIES_MARKER, 1)
    region, index_and_after = rest.split(INDEX_START, 1)
    after_index = index_and_after.split(INDEX_END, 1)[1]

    lead, entries = split_entries(region)
    keep = [t for month, t in entries if month >= current_month]
    moving = {}
    for month, t in entries:
        if month < current_month:
            moving.setdefault(month, []).append(t)

    if dry_run:
        return {month: len(texts) for month, texts in moving.items()}

    os.makedirs(log_dir, exist_ok=True)
    for month, texts in moving.items():
        path = os.path.join(log_dir, f"{month}.md")
        existing = _read(path) if os.path.exists(path) else _new_month_file(month)
        if ENTRIES_MARKER not in existing:
            raise ValueError(f"{path} has no line {ENTRIES_MARKER!r}; put it back before running this.")
        top, below = existing.split(ENTRIES_MARKER, 1)
        _write(path, top + ENTRIES_MARKER + "\n\n" + _join_entries(texts) + below.lstrip("\n"))

    new_region = lead if lead.strip() else "\n\n"
    new_region += _join_entries(keep)
    _write(log_file, head + ENTRIES_MARKER + new_region + build_index(log_dir) + after_index.lstrip("\n"))
    return {month: len(texts) for month, texts in moving.items()}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="say what would move, change nothing")
    args = parser.parse_args(argv)

    current = datetime.date.today().strftime("%Y-%m")
    moved = rotate(LOG_FILE, LOG_DIR, current, dry_run=args.dry_run)
    verb = "Would move" if args.dry_run else "Moved"
    if not moved:
        print(f"Nothing to move: every entry in PROJECT_LOG.md is from {current} or later."
              + ("" if args.dry_run else " Index rebuilt."))
    for month, count in sorted(moved.items(), reverse=True):
        print(f"{verb} {count} entries to log/{month}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
