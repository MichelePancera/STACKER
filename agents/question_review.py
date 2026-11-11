"""
Each question shows whether it is reviewed (issue #28; Michele, 2026-11-11,
accepting the recommendations): an approval tied to the exact question, which
any later change clears. The idea is Erasmus-CTM's `reviewed-fingerprint`.

THE FINGERPRINT. A hash of the question's XML in a tidied form, so that only
a real change clears a review: whitespace, attribute order, the order of
sibling elements and CDATA-vs-escaped text don't count (a Moodle export round
trip that only reformats; same-named siblings keep their order, which
students see), and neither do <tags> and <idnumber>, which
students never see. An element Moodle adds on export does count: that is a
change in the file, not only in its layout.

THE MARK. One small JSON file per question, in the bank, at
`reviews/<the question's path>.json` (the same path the question has below
its layout's folder, `questions/` or `top/`), committed on the question's
draft branch just before it is merged, so the mark goes into the bank with
the question's PR and the team sees it. One file per question, not one file
for the bank: two drafts merged one after the other would otherwise both edit
the same file, and the second merge would conflict.

    {"fingerprint": "<sha256>", "by": ["planner", "person"], "when": "2026-11-11T10:00:00Z"}

WHEN IT IS WRITTEN. At the approval the app already has: Add to bank. After a
review conversation with the Planner (agents/planned_authoring.py's APPROVE),
by the Planner and the person who pressed the button; a draft added from the
editor (agents/app_service.py's add_to_bank), by the person.

WHAT IT SAYS. "reviewed" (the mark's fingerprint is the question's), "changed"
(a mark, for an earlier version: edited since, by hand on GitHub, in Moodle
through gitsync, or by an agent outside a review), or "never". Shown only,
never blocking (Michele's call): nothing is refused for it. Questions from
before this all start as "never".
"""

import hashlib
import json
from datetime import datetime, timezone
from typing import Optional
from xml.etree import ElementTree

REVIEWS_FOLDER = "reviews"
# Fields students never see, left out of the fingerprint (Michele, 2026-11-11).
_NOT_COUNTED = frozenset({"tags", "idnumber"})
REVIEWERS = ("planner", "person")


def mark_path(question_path: str) -> str:
    """Where a question's mark is, from the bank's root: reviews/<its path>.json."""
    return f"{REVIEWS_FOLDER}/{question_path.strip('/')}.json"


def _canonical(element: ElementTree.Element):
    text = " ".join((element.text or "").split())
    # Sorted by element name only, and stably: a Moodle export that writes <input> before <prt> doesn't
    # count, but the order of same-named siblings does (hint 1 and hint 2 swapped is a change students see).
    kept = [child for child in element if isinstance(child.tag, str) and child.tag not in _NOT_COUNTED]
    children = [_canonical(child) for child in sorted(kept, key=lambda child: child.tag)]
    return [element.tag, sorted(element.attrib.items()), text, children]


def fingerprint(xml: str) -> Optional[str]:
    """The question's fingerprint (see the module docstring), or None when the XML has no question in it."""
    try:
        root = ElementTree.fromstring(xml.strip().encode("utf-8"))
    except (ElementTree.ParseError, AttributeError):
        return None
    question = root if root.tag == "question" else root.find("question")
    if question is None:
        return None
    blob = json.dumps(_canonical(question), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def new_mark(xml: str, by: list, when: Optional[str] = None) -> Optional[dict]:
    """The mark for this exact question, approved by `by` (some of REVIEWERS); None when it can't be read."""
    found = fingerprint(xml)
    if found is None:
        return None
    reviewers = [who for who in REVIEWERS if who in by]
    when = when or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {"fingerprint": found, "by": reviewers, "when": when}


def mark_text(mark: dict) -> str:
    return json.dumps(mark, indent=2) + "\n"


def read_mark(text: Optional[str]) -> Optional[dict]:
    """A mark file's content, or None when there is none or it can't be read (a hand edit gone wrong)."""
    try:
        mark = json.loads(text or "")
    except ValueError:
        return None
    return mark if isinstance(mark, dict) and isinstance(mark.get("fingerprint"), str) else None


def status(xml: Optional[str], mark: Optional[dict]) -> dict:
    """{"state": "reviewed" | "changed" | "never", "by": [...], "when": ...} for a question and its mark."""
    if not mark:
        return {"state": "never", "by": [], "when": None}
    current = fingerprint(xml or "")
    state = "reviewed" if current is not None and current == mark["fingerprint"] else "changed"
    return {"state": state, "by": [who for who in mark.get("by", []) if who in REVIEWERS], "when": mark.get("when")}
