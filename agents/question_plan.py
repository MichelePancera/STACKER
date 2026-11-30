"""
Per-question "current state" plan file — the third file that travels
alongside a question's `.xml` (the question itself) and `.md` metadata
log (agents/question_metadata.py, an append-only HISTORY of every action
taken on it). This file is neither of those: it's a living, CURRENT
description of what the question actually is, right now.

WHY THIS IS A SEPARATE FILE, NOT PART OF THE METADATA LOG:
The metadata log is deliberately append-only — great for understanding
how a question evolved, but not a quick way to answer "what does this
question actually do, today?" without reading the whole log end to end.
This file answers that second question directly, and gets REPLACED (not
appended to) whenever it's updated — see agents/planner.py's
describe_final_question().

WHY IT STARTS AS BOILERPLATE, NOT THE INITIAL PLAN:
A session's plan can change over several planning-conversation and
reject-cycle rounds before anything is ever merged — writing an
intermediate, possibly-discarded plan into this file would make it lie
about the question's actual current state if the session is abandoned or
still in progress. This file only ever gets REAL content at the one
point that's actually settled: the moment a session is approved and
merged (see agents/planned_authoring.py) — created empty at the same
moment as the empty XML stub and fresh metadata file, so all three files
always exist together from a question's very first commit.

SINCE 2026-10-13 (issue #6 part B, Michele: the plan and the description are
one file): on a draft's branch this file also holds the WORKING plan, written
by the Planner's save_plan_draft / finalize_plan and by the plan editor's
hand saves; at merge the Planner still replaces it with the final description.
Its boilerplate counts as "no plan yet" everywhere (is_placeholder_plan).
"""

import re


def new_plan_file(relative_path: str) -> str:
    """
    The initial content of a brand-new plan file — just a title and a
    short explanation, matching agents/question_metadata.py's
    new_metadata_file(). Filled in with a real description only once a
    session is approved and merged (see module docstring).
    """
    return (
        f"# Current plan — {relative_path}\n"
        f"\n"
        f"A living description of what this question CURRENTLY is — not a\n"
        f"history of how it got there (see the .md metadata file for that),\n"
        f"and not necessarily the plan it started from, if that changed\n"
        f"during authoring. Written once a session is approved and merged;\n"
        f"empty until then.\n"
    )


# --- "No plan yet", and the plan as sections (issue #6 part B, 2026-10-13) ---------
#
# Since the plan editor (Michele, 2026-10-13: the plan and the description are one
# file, editable from the Planner's first draft), the file above also holds the
# WORKING plan on a draft's branch. Its boilerplate counts as "no plan yet"
# everywhere: is_placeholder_plan() is the one test of that.
#
# The plan editor shows the plan as sections, one per heading the Planner writes
# ("GOAL:", "REFERENCE POINTERS (optional):"), each under plain words a person
# reads (PLAN_LABELS). plan_sections() splits, plan_from_sections() joins back:
# the round trip gives the very same text, so a section nobody touched is saved
# exactly as it was.

# The Planner's plan headings (agents/planner.py's plan format), in plain words.
PLAN_LABELS = {
    "GOAL": "What it's for",
    "DESCRIPTION": "What students see",
    "STRUCTURE": "How it's built",
    "RANDOMIZATION": "What changes",
    "RANDOMISATION": "What changes",
    "ANSWER TESTS": "How it's marked",
    "FEEDBACK": "What they're told",
    "PRT/QTEST SUGGESTIONS": "Answers we'll test",
    "QTEST SUGGESTIONS": "Answers we'll test",
    "ADDITIONAL LANGUAGES": "Other languages",
    "REFERENCE POINTERS": "Reference sheets",
    "IMPLEMENTATION NOTES": "Notes",
    "KEYWORDS": "Search words",
    "QUALITY": "Rough quality",   # 2026-11-30: the Planner's score at approval, which orders the search   # 2026-11-29: the words a teacher searches with, part of the plan
}
# What the text before the first heading is called, when there is any.
PREAMBLE_LABEL = "The plan"

# A heading line: capitals (and / & - spaces), an optional note in brackets, a
# colon. The same rule as the chat's plan card used (webapp/web/src/chat/transcript.ts).
_HEADING = re.compile(r"^\s*([A-Z][A-Z /&-]{2,40}?)\s*(?:\([^)]*\))?:[ \t]*")


def is_placeholder_plan(text: str) -> bool:
    """True when `text` holds no plan: empty, or only new_plan_file()'s boilerplate (whatever question it names)."""
    stripped = (text or "").strip()
    if not stripped:
        return True
    first, _, rest = stripped.partition("\n")
    boiler_first, _, boiler_rest = new_plan_file("x").strip().partition("\n")
    return first.startswith(boiler_first[:-1]) and rest.strip() == boiler_rest.strip()


def plan_label(heading: str) -> str:
    """A heading's plain words: PLAN_LABELS' when it has one, else the heading in sentence case."""
    heading = heading.strip()
    return PLAN_LABELS.get(heading) or (heading[:1] + heading[1:].lower())


def plan_sections(text: str) -> list:
    """
    The plan as sections, in its own order: [{"head", "label", "body"}].
    A line starting with a heading starts a section; `head` is that line's
    heading with its colon and the spaces after it, `body` the rest of the
    section (the heading line's own words, then its lines). Text before the
    first heading is a section with head "". Placeholder text is no
    sections. plan_from_sections() gives the text back.
    """
    if is_placeholder_plan(text):
        return []
    sections = []
    for line in text.split("\n"):
        match = _HEADING.match(line)
        if match:
            sections.append({"head": match.group(0), "label": plan_label(match.group(1)),
                             "lines": [line[match.end():]]})
        elif sections:
            sections[-1]["lines"].append(line)
        else:
            sections.append({"head": "", "label": PREAMBLE_LABEL, "lines": [line]})
    return [{"head": s["head"], "label": s["label"], "body": "\n".join(s["lines"])} for s in sections]


def plan_from_sections(sections: list) -> str:
    """The plan's text from its sections (dicts or objects with head and body): each head and body, one section per line."""
    def part(section, key):
        return (section.get(key) if isinstance(section, dict) else getattr(section, key, "")) or ""

    return "\n".join(part(s, "head") + part(s, "body") for s in sections)
