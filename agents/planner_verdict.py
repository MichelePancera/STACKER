"""
What a Planner says at the end of its review, read by code: would it add the
question as it is, or change something first?

WHY (Michele's batches, 2026-12-28): a build that passed STACK's tests, with no
student finding left, counted as ready, and the page said "add it to your
bank" while its Planner had just written "Suggested decision: REJECT", with a
real marking fault. In 47 reviews of passed drafts read that day, more than
half ended by asking for a change. The Planner has no field for its opinion
(its decision tool acts, it doesn't advise), so its closing words are read.

Since that day its instructions ask for one closing line, "Suggested decision: APPROVE", REJECT or YOURS: when it
is there it is the answer, and the words are read only without it.

CAREFUL ON PURPOSE: only a clear yes is FINE, only a clear no is OBJECTS;
anything else is UNSURE, and the person reads it. Never enough to add a
question: that is always the person's own press.
"""

import re

FINE, OBJECTS, UNSURE = "fine", "objects", "unsure"
# Its opinion stands at the end, after the points it went through.
_CLOSING = 700

_NO = re.compile(
    r"\breject\b|\bretry (?:to|with|on|so)\b"
    r"|\b(?:would|do|can|could|should)(?: not|n[o'’]t|not) (?:\*\*)?(?:merge|approve|add)"
    r"|\bsend (?:it|this|that|the draft|this draft) back\b|\bbefore (?:it goes in|adding it|you add it|approval)\b"
    r"|\b(?:drop|fix|change)\b[^.?!]{0,120}\band rebuild\b|\brebuild with\b|\bproposed fix\b",
    re.IGNORECASE)
_YES = re.compile(
    r"\bI(?: would|'d|’d) \**(?:approve|merge|add)\b|\bready to (?:merge|add|go)\b|\bready for (?:the|your) bank\b"
    r"|\bhappy to approve\b|\bhappy with it\b|\bif you(?:'re| are) happy\b|\bsay \**(?:to )?approve\b|\bapprove as[- ]is\b"
    r"|\bnothing (?:left|here|that should|to fix|blocks?)\b|\b(?:suggested decision|recommendation):?\W*approve\b",
    re.IGNORECASE)

_LINE = re.compile(r"suggested decision:?[\W_]*(approve|reject|yours)\b", re.IGNORECASE)
_SAID = {"approve": FINE, "reject": OBJECTS, "yours": UNSURE}

# A yes with a reason not to: "Approving would merge a second copy. ... otherwise pause or abandon."
_DOUBT = re.compile(r"\bsecond copy\b|\babandon\b|\bduplicate of\b", re.IGNORECASE)


def says(message: str) -> str:
    """FINE, OBJECTS or UNSURE: what the closing words of a Planner's review message say about adding the question."""
    closing = message.strip()[-_CLOSING:]
    line = _LINE.findall(closing[-160:])
    if line and not _DOUBT.search(closing):
        return _SAID[line[-1].lower()]
    if _NO.search(closing):
        return OBJECTS
    return FINE if _YES.search(closing) and not _DOUBT.search(closing) else UNSURE
