"""
The values promised for variant 1 are in the question (a tester's session of 2026-12-31; PROJECT_LOG.md of that day).

WHY. A plan may promise values for variant 1 only: "Variant 1 is x^2+5x+6, your example". The Author drew them all the
same, noting that "STACK cannot select a variant", and the teacher, told twice what they would see, saw 2x^2+10x-12.
STACK can: stack_seed, the variant's number, is there for the question variables to read, and variant 1 is deployed first
(agents/seed_choice.py). The Author's sheet says so now; this makes sure of it, whatever the model.

WHAT IT DOES. A plan that gives variant 1 values, and question variables that draw at random and never read stack_seed:
a local problem, so the Author is asked again in the same round. On an edit that leaves the question variables as they
were, nothing is said.
"""

import re

from agents.author_fields import parse_author_fields
from agents.forbidden_names import _STRING_OR_COMMENT

# "Variant 1 has k = 1", "variant 1 is x^2+5x+6", "la variante 1 usa p = 2"; not "variant 1 is not fixed to k = 1", nor "variant 10".
_PROMISE = re.compile(r"\b(?:variant|variante) 1\b(?!\.\d)(?:'s values are|:| (?:has|is|uses|gives|shows|ha|è|usa)\b)"
                      r"(?! (?:not|non|never|drawn|random|free)\b)[^\n]*?[=^²][^\n]*", re.I)
_DRAWS = re.compile(r"\brand\w*\s*\(", re.I)


def _variables(text: str) -> str:
    return _STRING_OR_COMMENT.sub('""', parse_author_fields(text).question_variables or "")


def promised_values_problems(text: str, existing_text: str = "", plan: str = "") -> list:
    """One line with the promise the question doesn't keep ([] when there is none, or it is kept)."""
    promise = _PROMISE.search(plan or "")
    if not promise:
        return []
    try:
        code = _variables(text)
        before = _variables(existing_text) if (existing_text or "").strip() else None
    except ValueError:
        return []  # the local checks report fields that don't parse
    if not _DRAWS.search(code) or re.search(r"\bstack_seed\b", code) or code == before:
        return []
    return [f'The plan promises the teacher values for variant 1 ("{promise.group(0).strip()[:160]}"), and QUESTIONVARIABLES draw them '
            "at random. Give them to variant 1 and draw the others: `k: if stack_seed = 1 then 1 else rand(3)+1;`, for each value "
            "promised. stack_seed is the variant's number, and STACK lets the question variables read it."]
