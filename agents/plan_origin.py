"""
Where a plan came from, when the Planner started it from a similar question (Michele, 2026-11-26; the open
bank, PROJECT_LOG.md of that day).

THE ORIGIN. The Planner's start_from (agents/similar_questions.py) saves a found plan as its first draft; this
module writes, in the question's log on the branch, which question that plan belongs to and the plan as it
was (an entry of its own, ORIGIN_LABEL), so a resumed conversation and the build after the lock both find it.
The question itself is not put on the branch then: an XML on the branch makes the session an edit of an
existing question (agents/planning_session.py), and the build decides what to start from only once the plan
is locked.

AT THE LOCK (agents/planned_authoring.py), by code:
- the plan is UNCHANGED (its sections as they were: whitespace and the optional last sections don't count):
  the origin's question is built as it is, checked only (agents/retrieved_authoring.py's as_is), every check
  and the students kept; the Author is called only when a check fails;
- the plan CHANGED: the Author gets the origin's question proposed whole, with what changed in the plan, and
  searches again as always (Michele: an edited plan may be closer to another question).
"""

import json
import os
import re
from dataclasses import asdict, dataclass
from typing import Optional

ORIGIN_LABEL = "started from"
# A built question that changed less than this share of the one it was started from is a variant of it, more is a
# new question (Michele, 2026-11-28: the half that decides between diffs and a rewrite; a new one is what a bank gains).
NEW_QUESTION_SHARE = 0.5


def changed_share(before: str, after: str) -> float:
    """
    How much of `before` (a question's fields) is not in `after`, 0 to 1, by lines, measured by code: what the
    model's own rough guess of the half is checked against, and what tells a variant from a new question.
    """
    import difflib
    old, new = [l.strip() for l in (before or "").splitlines() if l.strip()], \
               [l.strip() for l in (after or "").splitlines() if l.strip()]
    if not old and not new:
        return 0.0
    return round(1.0 - difflib.SequenceMatcher(None, old, new, autojunk=False).ratio(), 3)


def variant_or_new(share: float) -> str:
    return "new" if share >= NEW_QUESTION_SHARE else "variant"


@dataclass
class Origin:
    id: str          # its plan library id ("library:...", "bank:<bank>/<path>")
    kind: str        # "library" (the open bank) or "bank" (the person's own)
    title: str
    source: str      # its file in STACK's library, or "<bank>/<path>"
    path: str        # in the open bank: its folder under questions/; "" for a bank question
    where: str       # where it is from, as the person is told
    plan: str        # the plan as start_from saved it: what "unchanged" is measured against
    # A community bank's question (agents/community_banks.py): the bank's name; its file is found from `source`.
    # An origin written before 2026-11-28 reads it as "".
    community: str = ""

    def body(self) -> str:
        """The log entry's text: a line a person reads, then the record code reads back."""
        return f"Started from {self.title}, from {self.where}.\n\n```json\n{json.dumps(asdict(self), ensure_ascii=False, indent=1)}\n```"


_RECORD = re.compile(r"```json\n(.*?)\n```", re.S)


def origin_from_entry(entry, plan: str) -> Origin:
    """The origin of a plan start_from took from a plan library entry (agents/plan_library.py's PlanEntry)."""
    from agents.similar_questions import where_from
    return Origin(id=entry.id, kind=entry.kind, title=entry.title, source=entry.source,
                  path=getattr(entry, "path", "") or "", where=where_from(entry), plan=plan,
                  community=getattr(entry, "community", "") or "")


def read_origin(body: str) -> Optional[Origin]:
    """The origin an ORIGIN_LABEL entry's text holds; None when it holds none that reads."""
    match = _RECORD.search(body or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
        return Origin(**{key: str(data.get(key, "") or "") for key in Origin.__dataclass_fields__})
    except (ValueError, TypeError):
        return None


def latest_origin(session_metadata: str) -> Optional[Origin]:
    """The origin of this session's plan: the last ORIGIN_LABEL entry in the session's part of the log."""
    from agents.question_metadata import latest_entry_body
    return read_origin(latest_entry_body(session_metadata, "planner", ORIGIN_LABEL))


# --- Unchanged? ----------------------------------------------------------------------------------------

# The plan's last, optional sections: the build is given the plan without them, so they never make a change.
_TAIL = re.compile(r"^\W*(REFERENCE POINTERS|ADDITIONAL LANGUAGES)\b.*", re.M | re.S)


def _sections(plan: str) -> str:
    """The plan as compared: without the optional last sections, every run of spaces one space."""
    return re.sub(r"\s+", " ", _TAIL.sub("", plan or "")).strip()


def unchanged(origin: Origin, locked_plan: str) -> bool:
    """Whether the locked plan is the origin's, as start_from saved it."""
    return bool(origin.plan.strip()) and _sections(origin.plan) == _sections(locked_plan)


def what_changed(origin: Origin, locked_plan: str) -> str:
    """The plan's changes since start_from, in the words the Planner reads for a hand edit."""
    from agents.planning_session import describe_plan_change
    return describe_plan_change(origin.plan, locked_plan)


# --- The origin's question -----------------------------------------------------------------------------

def _leaf(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1]


def _long_path(path: str) -> str:
    from agents.question_bank import _long_path as long_path
    return long_path(path)


def origin_xml_path(origin: Origin) -> str:
    """The origin question's file on this machine; "" when it can't be found."""
    if origin.kind == "bank":
        from agents.question_banks import list_known_banks
        for bank in list_known_banks():
            name, root = getattr(bank, "name", ""), getattr(bank, "path", "")
            if origin.source.startswith(name + "/"):
                relative = origin.source[len(name) + 1:]
                candidate = os.path.join(root, "questions", *relative.split("/"), f"{_leaf(relative)}.xml")
                return candidate if os.path.isfile(candidate) else ""
        return ""
    if origin.community:   # a community bank's: top/<path>.xml in the copy read here (gitsync's layout)
        from agents.community_banks import question_file
        return question_file(origin.source)
    from agents.open_bank import open_bank_dir
    folder = open_bank_dir()
    if not folder or not origin.path:
        return ""
    candidate = os.path.join(folder, "questions", *origin.path.split("/"), f"{_leaf(origin.path)}.xml")
    return candidate if os.path.isfile(_long_path(candidate)) else ""


def as_new_question(xml: str, title: str) -> str:
    """
    The origin's XML made this new question's: its <name> the new question's title, its <idnumber> left out
    (two questions with one idnumber in one Moodle collide: the Trieste re-import, 2026-09).
    """
    xml = re.sub(r"<name>\s*<text>.*?</text>\s*</name>", lambda _m: f"<name>\n<text>{title}</text>\n</name>", xml,
                 count=1, flags=re.S)
    return re.sub(r"\s*<idnumber>.*?</idnumber>", "", xml, flags=re.S)


def origin_question(origin: Origin, title: str) -> str:
    """The origin's question as this new question starts it; "" when its file isn't here."""
    path = origin_xml_path(origin)
    if not path:
        return ""
    with open(_long_path(path), encoding="utf-8", errors="replace") as f:
        return as_new_question(f.read(), title)
