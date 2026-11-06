"""
No student answer in the question variables (the planner bench, 2026-11-06; PROJECT_LOG.md of that day).

WHY. The question variables are worked out when the question is set, before any answer exists: there an
input's name is only a letter. B58 on Sonnet computed `cflag` in the question variables from ans3, and part
(c)'s only node compared cflag with true: it was false for every answer, so the right answer scored 0. The
build passed (the check couldn't see it then); two students and the review found it. What depends on the
answer belongs in the PRT's FEEDBACKVARIABLES.

WHAT IT DOES. An input's name in the question variables (outside strings and comments) is a local problem:
the Author is asked again in the same round. On an edit only a name the edit brings in is reported, so an
old question isn't held up by what it already had.
"""

import re

from agents.author_fields import parse_author_fields
from agents.forbidden_names import _STRING_OR_COMMENT


# The names a function defined here takes, or a lambda or block makes local: `grade3(ans3, d) := ...`, called
# from the feedback variables with the answer, is right (the Linear Algebra bank's U4.11, met on the sweep of
# the banks that day).
_PARAMETERS = re.compile(r"[A-Za-z_%][A-Za-z0-9_%]*\s*\(([^()]*)\)\s*:=|\b(?:lambda|block)\s*\(\s*\[([^\]]*)\]")
_NAME = r"(?<![A-Za-z0-9_%]){}(?![A-Za-z0-9_%])"


def _named(code: str, names: list) -> list:
    code = _STRING_OR_COMMENT.sub('""', code or "")
    local = " ".join(a or b for a, b in _PARAMETERS.findall(code))
    return [name for name in names
            if re.search(_NAME.format(re.escape(name)), code) and not re.search(_NAME.format(re.escape(name)), local)]


def answers_too_early_problems(text: str, existing_text: str = "") -> list:
    """One line naming the inputs the question variables read ([] when they read none)."""
    try:
        fields = parse_author_fields(text)
    except ValueError:
        return []  # the local checks report fields that don't parse
    names = [spec.name for spec in fields.inputs if spec.name.strip()]
    found = _named(fields.question_variables, names)
    if found and (existing_text or "").strip():
        try:
            already = set(_named(parse_author_fields(existing_text).question_variables, names))
        except ValueError:
            already = set()
        found = [name for name in found if name not in already]
    if not found:
        return []
    listed = ", ".join(found)
    return [
        f"QUESTIONVARIABLES use {listed}, the student's answer{'s' if len(found) > 1 else ''}: the question "
        f"variables are worked out before the student answers, so there {listed} "
        f"{'are only letters' if len(found) > 1 else 'is only a letter'} and whatever is computed from "
        f"{'them' if len(found) > 1 else 'it'} is the same for every answer. Compute it in the PRT's "
        f"FEEDBACKVARIABLES instead."
    ]
