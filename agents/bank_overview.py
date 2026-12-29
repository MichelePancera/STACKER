"""
A bank's Overview page, the server side (Michele, 2026-11-09: "a main page for
each question bank where we go when we select a question bank ... a dashboard
with editable description, and visuals").

What it reads, all from the bank's own git history, as this clone last fetched
main (no network call: the Questions list's refresh fetches):
- the description: the bank's README.md, the same file GitHub shows on the
  repo's front page, so the people sharing the bank see one description;
- the activity: how many changes reached main on each day of the last year
  (merges left out: a merged draft is counted by its own commits);
- who made them, the most active first;
- the latest changes, newest first;
- the bank's address on GitHub, for a link.

Saving the description is ONE commit to main, as the person (the way shared
materials are saved: they asked for it in the app, at that moment), refused
with nothing written when the README changed since they opened it.

Other options considered (log of 2026-11-09): a pull request, as the bank's
rules do (a description changes no assistant's work, and a PR for two lines
is a gate nobody needs); the GitHub repo's one-line "About" (too short for a
description, and a second place to keep in step); keeping it on this
computer only (then a colleague opening the bank wouldn't see it).
"""

import datetime
import re
from typing import Optional

from agents import question_bank

README_FILE = "README.md"
ACTIVITY_DAYS = 371          # 53 weeks: a full year of columns, whichever weekday today is
RECENT_CHANGES = 8
TOP_PEOPLE = 6


class DescriptionChanged(Exception):
    """The README changed on main since the page opened it: nothing was saved."""


def read_description(bank_root: str, fetch: bool = False) -> str:
    """The bank's README.md as on main, or "" when it has none (a bank needs no README to be opened)."""
    try:
        return question_bank.read_repo_file(README_FILE, bank_root=bank_root, fetch=fetch)
    except (ValueError, RuntimeError, OSError):
        return ""


def _as_saved(text: str) -> str:
    """One newline at the end, Unix line ends: what git and GitHub expect of a README."""
    return text.replace("\r\n", "\n").strip() + "\n"


def save_description(text: str, bank_root: str, opened_as: str) -> str:
    """
    Make `text` the bank's README.md: one commit to main, as the person.
    `opened_as` is the README the page showed; when main's differs now
    (someone saved meanwhile), DescriptionChanged and nothing is written.
    The same text as main writes nothing. Returns the README as now on main.
    A failed git command (no write access, no connection) raises RuntimeError.
    """
    root = question_bank._resolve_bank_root(bank_root)
    current = read_description(root, fetch=True)
    if current.strip() != opened_as.strip():
        raise DescriptionChanged("This bank's description changed since you opened it.")
    if text.strip() == current.strip():
        return current
    question_bank.write_repo_files_bytes({README_FILE: _as_saved(text).encode("utf-8")},
                                         "Describe this bank", bank_root=root)
    return read_description(root)


def web_address(bank_root: str) -> Optional[str]:
    """The bank's page on GitHub (or another forge), from its `origin`; None for a local-only remote."""
    try:
        url = question_bank._run(["git", "remote", "get-url", "origin"], cwd=bank_root).strip()
    except RuntimeError:
        return None
    ssh = re.match(r"^(?:ssh://)?git@([^:/]+)[:/](.+?)(?:\.git)?/?$", url)
    if ssh:
        return f"https://{ssh.group(1)}/{ssh.group(2)}"
    web = re.match(r"^(https?://)(?:[^@/]+@)?(.+?)(?:\.git)?/?$", url)
    return f"{web.group(1)}{web.group(2)}" if web else None


def _history(root: str, since: datetime.date) -> list:
    """(day, author, subject) for each change on main since `since`, newest first; [] when main can't be read."""
    # Filtered here, not with git's --since: that one stops at the first commit older than the date,
    # so one backdated commit at the top (a rebase, a cherry-pick) would hide the whole year.
    try:
        out = question_bank._run(["git", "log", "origin/main", "--no-merges", "--date=short",
                                  "--format=%ad%x1f%an%x1f%s"], cwd=root)
    except RuntimeError:
        return []
    rows = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) == 3 and parts[0] >= since.isoformat():
            rows.append((parts[0], parts[1], parts[2]))
    # Newest day first; git's own order on one day is kept (sorted is stable).
    return sorted(rows, key=lambda row: row[0], reverse=True)


def change_words(subject: str) -> str:
    """
    A commit's subject as a teacher reads it in Latest changes: a question by its name, not its file's path, and no commit
    number ("Human edit: algebra/expand_a_square/expand_a_square.xml" -> "Edited by hand: Expand a square").
    """
    def name(found: re.Match) -> str:
        words = re.sub(r"[_-]+", " ", found.group(1)).strip()
        return words[:1].upper() + words[1:]

    said = re.sub(r"(?:[\w.-]+/)*([\w.-]+)\.xml\b", name, subject)
    said = re.sub(r"^Human edit:", "Edited by hand:", said)
    return re.sub(r"^(Put back as it was) at [0-9a-f]{7,40}\b", r"\1 in an earlier version", said)


def _first_change(root: str) -> Optional[str]:
    """The day the bank began: its first commit on main (None when unknown)."""
    try:
        out = question_bank._run(["git", "log", "origin/main", "--reverse", "--date=short", "--format=%ad"], cwd=root)
    except RuntimeError:
        return None
    return out.splitlines()[0] if out.strip() else None


def activity(bank_root: str, today: Optional[datetime.date] = None) -> dict:
    """
    The bank's history, for the Overview's visuals:
    - "days": {"YYYY-MM-DD": changes} for every day of the last ACTIVITY_DAYS
      with at least one change (a day not listed had none);
    - "since": the first day those days cover;
    - "people": [{"name", "changes"}], the most active first (at most TOP_PEOPLE);
    - "recent": [{"date", "author", "subject"}], the newest first;
    - "started": the day of the bank's first commit.
    """
    root = question_bank._resolve_bank_root(bank_root)
    today = today or datetime.date.today()
    since = today - datetime.timedelta(days=ACTIVITY_DAYS - 1)
    rows = _history(root, since)
    days: dict = {}
    people: dict = {}
    for day, author, _subject in rows:
        days[day] = days.get(day, 0) + 1
        people[author] = people.get(author, 0) + 1
    ranked = sorted(people.items(), key=lambda item: (-item[1], item[0].lower()))[:TOP_PEOPLE]
    return {
        "since": since.isoformat(),
        "days": days,
        "people": [{"name": name, "changes": n} for name, n in ranked],
        "recent": [{"date": day, "author": author, "subject": change_words(subject)} for day, author, subject in rows[:RECENT_CHANGES]],
        "started": _first_change(root),
    }
