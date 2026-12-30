"""
A bank's own settings, shared by everyone who uses the bank (Michele, 2026-11-24).

Two settings, both about the Moodle the bank's questions go to:

- **stack_version**: the version of STACK on that Moodle, as STACK numbers it
  (`$plugin->version`, a date such as 2026010500 for STACK 4.11.1). Every
  question saved in the bank is stamped with it (`<stackversion>`): without the
  stamp, Moodle's bulk tester and the STACK-API's /test skip the question's
  tests (reference/stack-docs/cheat-sheets/AI_authors/stack_essentials.md,
  "Stamp the target STACK version"). It also decides whether the test cases
  the build writes expect the whole route through each answer tree
  ("prt1-1-F | prt1-2-T"): STACK 4.13 and later check a route, 4.11 and 4.12
  fail it (issue #9). Unset, nothing is stamped and the tests expect the last
  note alone, which every version checks. Never guessed: STACK's guidance is to
  take the number from the person, never a default (same sheet). The Overview
  page suggests the newest number found in the bank's own questions, those
  exported from the person's Moodle carry it.

- **feedback_placement**: where each part's feedback shows, "inline" (the
  default: next to its answer box, `[[feedback:prt_ans1]]` in the question
  text) or "end" (all together after the question, in `<specificfeedback>`).
  A layout choice only: STACK applies the quiz's "Specific feedback" review
  option to both places alike (renderer.php). The build always writes it
  inline; with "end", saving moves the tags (move_feedback_to_end), so every
  check that reads the inline tags keeps working.

- **sharing**: what Add to bank does about the open bank (agents/question_sharing.py): "ask" (the
  default: each time, Private picked), "private" or "community" (every question added becomes one, said
  beside the button). Set by whoever may write to the bank, for everyone in it, like the two above
  (Michele's decision to make: a default of the team's, or of each person's; PROJECT_LOG.md, 2026-11-29).

WHERE: `bank_settings.json` at the root of the bank repo, read from main like
the README (agents/bank_overview.py), saved as one commit to main as the
person. Other options considered: question_banks.json (on one computer only,
while the Moodle a bank goes to is the same for its whole team); bank_rules.md
(prose for the agents; these are values the code applies).
"""

import json
import os
import re
from typing import Optional

from agents import question_bank

SETTINGS_FILE = "bank_settings.json"
PLACEMENTS = ("inline", "end")
# What Add to bank does about the open bank (agents/question_sharing.py's DEFAULTS, kept here to avoid a cycle).
SHARING = ("ask", "private", "community")
DEFAULTS = {"stack_version": "", "feedback_placement": "inline", "sharing": "ask"}

# STACK releases and their version numbers ($plugin->version in each tag's
# version.php, read from github.com/maths/moodle-qtype_stack). For the
# Overview page's list; any other 10-digit number is accepted too.
STACK_RELEASES = (
    ("4.10.0", "2025073100"),
    ("4.11.0", "2025102100"),
    ("4.11.1", "2026010500"),
    ("4.12.0", "2026042200"),
    ("4.13.0", "2026062900"),
    ("4.13.1", "2026080600"),
    ("4.14.0", "2026101500"),
    ("4.15.0", "2026111800"),
)
# The first release whose question tests check a whole route of answer notes.
FULL_ROUTES_FROM = "2026062900"   # 4.13.0
# The STACK every question is tried on here (stack-api/docker-compose.yml's image).
TRIED_ON = "2026062900"

_VERSION = re.compile(r"^\d{10}$")
_STAMP = re.compile(r"<stackversion>\s*<text>\s*(\d*)\s*</text>\s*</stackversion>")


class SettingsChanged(Exception):
    """The settings changed on main since the page opened them: nothing was saved."""


def release_name(number: str) -> str:
    """"4.11.1" for 2026010500; "" for a number not in STACK_RELEASES."""
    return next((name for name, n in STACK_RELEASES if n == number), "")


def clean(raw) -> dict:
    """The settings from `raw` (a dict, maybe from a hand-edited file): unknown keys dropped, bad values back to their default."""
    settings = dict(DEFAULTS)
    if isinstance(raw, dict):
        version = str(raw.get("stack_version") or "").strip()
        if _VERSION.match(version):
            settings["stack_version"] = version
        if raw.get("feedback_placement") in PLACEMENTS:
            settings["feedback_placement"] = raw["feedback_placement"]
        if raw.get("sharing") in SHARING:
            settings["sharing"] = raw["sharing"]
    return settings


def read_settings(bank_root: Optional[str] = None, fetch: bool = False, strict: bool = False) -> dict:
    """
    The bank's settings as on main; the defaults when it has no
    bank_settings.json or an unreadable one. `strict`: a git command that
    fails (no connection) raises RuntimeError instead of reading as the
    defaults, so a save offline says so, not "someone changed them".
    """
    try:
        text = question_bank.read_repo_file(SETTINGS_FILE, bank_root=bank_root, fetch=fetch)
        return clean(json.loads(text))
    except RuntimeError:
        if strict:
            raise
        return dict(DEFAULTS)
    except (ValueError, OSError):
        return dict(DEFAULTS)


def settings_for(bank_root: Optional[str]) -> dict:
    """
    The settings to apply while building or saving in the bank at `bank_root`
    (offline: main as last fetched). The defaults when there is no bank, so a
    build outside any bank (the bench, a test) stamps nothing and moves nothing.
    """
    if not bank_root or not os.path.isdir(bank_root):
        return dict(DEFAULTS)
    return read_settings(bank_root, fetch=False)


def save_settings(settings: dict, bank_root: str, opened_as: dict) -> dict:
    """
    Make `settings` the bank's bank_settings.json: one commit to main, as the
    person. `opened_as` is what the page showed; when main's differs now,
    SettingsChanged and nothing is written. The same settings as main write
    nothing. ValueError for a version that isn't STACK's 10-digit number or an
    unknown placement or sharing default. Returns the settings as now on main.
    """
    version = str(settings.get("stack_version") or "").strip()
    if version and not _VERSION.match(version):
        raise ValueError("The STACK version is a 10-digit number, such as 2026010500 for STACK 4.11.1.")
    if settings.get("feedback_placement", "inline") not in PLACEMENTS:
        raise ValueError(f"Feedback goes {' or '.join(PLACEMENTS)}.")
    if settings.get("sharing", "ask") not in SHARING:
        raise ValueError(f"The default at Add to bank is one of: {', '.join(SHARING)}.")
    wanted = clean(settings)
    root = question_bank._resolve_bank_root(bank_root)
    current = read_settings(root, fetch=True, strict=True)
    if current != clean(opened_as):
        raise SettingsChanged("This bank's settings changed since you opened them.")
    if wanted == current:
        return current
    text = json.dumps(wanted, indent=2) + "\n"
    question_bank.write_repo_files_bytes({SETTINGS_FILE: text.encode("utf-8")}, "Set this bank's settings", bank_root=root)
    return read_settings(root)


def suggested_stack_version(bank_root: str) -> Optional[dict]:
    """
    The newest STACK version number found in the bank's own questions, with
    how many carry it: questions exported from a Moodle carry that site's
    number, so this is likely the person's Moodle. A suggestion the person
    confirms, never applied on its own. None when no question carries one.
    """
    counts: dict = {}
    for folder, dirs, files in os.walk(bank_root):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            if not name.endswith(".xml"):
                continue
            try:
                with open(os.path.join(folder, name), encoding="utf-8", errors="ignore") as f:
                    text = f.read()
            except OSError:
                continue
            for number in set(_STAMP.findall(text)):
                if _VERSION.match(number):
                    counts[number] = counts.get(number, 0) + 1
    if not counts:
        return None
    newest = max(counts)
    return {"stack_version": newest, "release": release_name(newest), "questions": counts[newest]}


# --- applying them to a question -------------------------------------------

_STACK_QUESTION = re.compile(r'<question type="stack">.*?</question>', re.DOTALL)


def _stamp_one(question: str, version: str) -> str:
    if "<stackversion>" in question:
        # Replace the number inside the element, keeping its layout; a malformed one is rewritten whole.
        return re.sub(r"(<stackversion>\s*<text>)[^<]*(</text>\s*</stackversion>)|<stackversion>.*?</stackversion>",
                      lambda m: f"{m.group(1)}{version}{m.group(2)}" if m.group(1)
                      else f"<stackversion><text>{version}</text></stackversion>",
                      question, count=1, flags=re.DOTALL)
    # Where Moodle's own export puts it: after <idnumber>, else before the question variables.
    anchor = re.search(r"([ \t]*)<idnumber\b.*?(?:</idnumber>|/>)\n?", question, re.DOTALL)
    if anchor:
        at = anchor.end()
        indent = anchor.group(1)
        return question[:at] + f"{indent}<stackversion>\n{indent}  <text>{version}</text>\n{indent}</stackversion>\n" + question[at:]
    # Else before the question variables, else at the end: never silently unstamped.
    anchor = re.search(r"([ \t]*)<questionvariables\b", question) or re.search(r"([ \t]*)</question>", question)
    indent = anchor.group(1)
    return (question[:anchor.start()] + f"{indent}<stackversion>\n{indent}  <text>{version}</text>\n{indent}</stackversion>\n"
            + question[anchor.start():])


def stamp_stack_version(xml: str, version: str) -> str:
    """Every STACK question in `xml` stamped `<stackversion>` = `version`; unchanged when `version` is empty."""
    if not version:
        return xml
    return _STACK_QUESTION.sub(lambda m: _stamp_one(m.group(0), version), xml)


def with_a_version(xml: str) -> str:
    """
    For Moodle: a question with no STACK version gets the one it was tried on (TRIED_ON); one that has it keeps it. Without,
    STACK 4.15's own tests page marks the question with an error (a real Moodle, 2026-12-30).
    """
    return _STACK_QUESTION.sub(lambda m: m.group(0) if stamped_version(m.group(0)) else _stamp_one(m.group(0), TRIED_ON), xml)


def stamped_version(xml: str) -> str:
    """The first STACK question's `<stackversion>` number, "" when it has none."""
    found = _STAMP.search(xml)
    return found.group(1) if found else ""


def checks_full_routes(xml: str) -> bool:
    """Whether the Moodle this question is stamped for checks a whole route of answer notes (STACK 4.13 and later)."""
    version = stamped_version(xml)
    return bool(version) and version >= FULL_ROUTES_FROM


_FEEDBACK_TAG = re.compile(r"\[\[feedback:\s*([A-Za-z0-9_]+)\s*\]\]")
_QUESTIONTEXT = re.compile(r"(<questiontext\b[^>]*>\s*<text>)(.*?)(</text>)", re.DOTALL)
_SPECIFIC = re.compile(r"(<specificfeedback\b[^>]*>\s*)(?:<text>(.*?)</text>|<text\s*/>)", re.DOTALL)
# A paragraph holding nothing but feedback tags, in CDATA or escaped HTML, goes with them, so the question
# text keeps no empty paragraph of this move's making; other empty paragraphs are left alone.
_TAG_ONLY_P = re.compile(r"<p>\s*(?:\[\[feedback:\s*[A-Za-z0-9_]+\s*\]\]\s*)+</p>\s*"
                         r"|&lt;p&gt;\s*(?:\[\[feedback:\s*[A-Za-z0-9_]+\s*\]\]\s*)+&lt;/p&gt;\s*")


def _with_tags_added(current: str, added: str) -> str:
    """`current` (a <text>'s content) with the `added` paragraphs at its end, in the form it is written in."""
    if "]]>" in current:
        at = current.rindex("]]>")  # inside the last CDATA section, after everything already there
        return current[:at] + added + current[at:]
    if current.strip():
        return current + added.replace("<", "&lt;").replace(">", "&gt;")
    return f"<![CDATA[{added}]]>"


def _move_one(question: str) -> str:
    text = _QUESTIONTEXT.search(question)
    specific = _SPECIFIC.search(question)
    if not text or not _FEEDBACK_TAG.search(text.group(2)) or specific is None:
        return question  # nowhere to move them to: left where they are, never lost
    names = list(dict.fromkeys(_FEEDBACK_TAG.findall(text.group(2))))
    have = set(_FEEDBACK_TAG.findall(specific.group(2) or ""))
    added = "".join(f"<p>[[feedback:{name}]]</p>" for name in names if name not in have)
    if added:
        element = specific.group(1) + "<text>" + _with_tags_added(specific.group(2) or "", added) + "</text>"
        question = question[:specific.start()] + element + question[specific.end():]
    text = _QUESTIONTEXT.search(question)  # found again: the specific feedback may sit before it
    body = _FEEDBACK_TAG.sub("", _TAG_ONLY_P.sub("", text.group(2)))
    return question[:text.start(2)] + body + question[text.end(2):]


def move_feedback_to_end(xml: str) -> str:
    """
    Every STACK question in `xml` with its parts' feedback tags moved from the
    question text to the end, `<specificfeedback>`, in the order they appeared;
    a tag already there is not repeated. Idempotent.
    """
    return _STACK_QUESTION.sub(lambda m: _move_one(m.group(0)), xml)


def apply(xml: str, settings: dict) -> str:
    """`xml` as the bank's settings want it saved: stamped, and its feedback moved when the bank puts it at the end."""
    settings = clean(settings)
    xml = stamp_stack_version(xml, settings["stack_version"])
    if settings["feedback_placement"] == "end":
        xml = move_feedback_to_end(xml)
    return xml
