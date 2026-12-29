"""
The question's parts as they are written, for the work panel beside the page (webapp/web/src/work/LiveWork.tsx).

WHY. Michele, 2026-12-29, watching a Quick question for two minutes: "I'd like to see the question as it is made, field
by field, and what is being worked on; outside the chat, and something I can hide."

HOW. The Author answers with one labelled section after another (QUESTIONTEXT, QUESTIONVARIABLES, INPUT ans1, PRT ...).
Its streamed answer is split at the labels: each part is done when the next begins. While a call streams they are a slot
of the session's stream, as the thinking is; when the build has a whole version they become one `draft_parts` record.
Shown only: nothing is read back from it.
"""

import re
import time
import weakref

from agents.session import current_session

_LABEL = re.compile(r"^(QUESTIONTEXT|QUESTIONVARIABLES|GENERALFEEDBACK|QUESTIONNOTE|PENALTY|SETTINGS|DEVIATIONS|(?:INPUT|PRT)[ \t]+\w+(?=:[ \t]*$)|QTEST \w+):[ \t]*", re.M)   # a test's own "INPUT ans1: 3" is no part
_SECONDS_BETWEEN = 0.4
_PART_LIMIT = 4000   # characters of one part sent to a page
_last = weakref.WeakKeyDictionary()


def parts_of(answer: str, whole: bool = False) -> list:
    """[{"label", "text", "done"}] of an Author's answer; [] for one that isn't a question's fields (a small change)."""
    found = list(_LABEL.finditer(answer))
    if not any(m.group(1) == "QUESTIONTEXT" for m in found):
        return []
    ends = [m.start() for m in found[1:]] + [len(answer)]
    return [{"label": m.group(1), "text": answer[m.end():end].strip()[:_PART_LIMIT], "done": whole or i < len(found) - 1}
            for i, (m, end) in enumerate(zip(found, ends)) if m.group(1) != "DEVIATIONS"]


def follow(answer_so_far: str) -> None:
    """The answer a call has streamed so far: its parts, a couple of times a second."""
    stream = current_session().events
    now = time.monotonic()
    if now - _last.get(stream, 0.0) < _SECONDS_BETWEEN:
        return
    _last[stream] = now
    stream.set_live_draft(parts_of(answer_so_far))


def written(fields: str) -> None:
    """A whole version of the question is there: kept in the transcript, so the page shows it while STACK tries it."""
    from agents.progress_log import emit
    parts = parts_of(fields, whole=True)
    if parts:
        emit("author", "draft_parts", "", console=False, parts=parts)
