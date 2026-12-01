"""
A question's description, as STACKER's Planner writes one for an approved question: GOAL, DESCRIPTION, STRUCTURE,
RANDOMIZATION, ANSWER TESTS, FEEDBACK, IMPLEMENTATION NOTES and KEYWORDS. The words a model is given to write one from
an existing question, and the check of what it wrote. Shared by tools/describe_by_hand.py (the community banks,
2026-11-28) and the `analyze` skill (agents/bank_analysis.py, 2026-11-30: Michele, "also ask if they want to produce
description files for the analyzed questions ... and if yes have it done as part of the skill").
"""

import re

SECTIONS = ("GOAL", "DESCRIPTION", "STRUCTURE", "RANDOMIZATION", "ANSWER TESTS", "FEEDBACK", "IMPLEMENTATION NOTES",
            "KEYWORDS")   # KEYWORDS since 2026-11-29: the plan words are part of the plan
_SECTION = re.compile(r"^(" + "|".join(re.escape(s) for s in SECTIONS) + r"):", re.M)
_NAME = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")

# The describer's words (agreed minimal with Michele, 2026-11-29). Its sections follow the Planner's final_description.
DESCRIBE = """You describe questions of a STACK bank as STACKER's Planner describes an approved question: for a teacher choosing or editing it later, with no memory of how it was made. A search reads these descriptions too.

For each question, these sections in this order, each on its own line starting with its name and a colon:
GOAL: one sentence: what the student practises.
DESCRIPTION: what a student sees and does, with its mathematics; how many parts; what each box takes.
STRUCTURE: the parts and how they depend on each other.
RANDOMIZATION: what is drawn, from where, any condition; "None: the values are fixed." if nothing is.
ANSWER TESTS: per part, the right answer and what counts as right.
FEEDBACK: the mistakes it recognises, their marks and hints; the worked solution, if any.
IMPLEMENTATION NOTES: only what its code doesn't show at once (a non-obvious choice, a fragile spot); else "Nothing notable beyond the above."
KEYWORDS: its topic's usual English names and its course or level, comma separated.

- Say plainly what it shows; "appears to" for what you infer; never invent.
- English, your own words: quote its mathematics, not its paragraphs.
- Backticks only for names the question uses (`ta1`, `prt2`).
- A tree's last node scoring 0 with nothing to test (`1 = 1`) ends the marking; it is not a mistake.
- Long sections may be shortened, marked "[... N characters left out ...]".
"""


def description_in(reply: str, fields: str, stop: str) -> str:
    """
    The description a reply holds: its eight sections, each once and in order, up to the first line matching `stop`
    (the lines that follow it in the reply, e.g. QUALITY). ValueError saying what to fix: a section missing or out
    of order, or a name in backticks the question doesn't have.
    """
    marks = list(_SECTION.finditer(reply or ""))
    names = [m.group(1) for m in marks]
    if names != list(SECTIONS):
        missing = [s for s in SECTIONS if s not in names]
        raise ValueError(f"the sections must be {', '.join(SECTIONS)}, each once and in that order"
                         + (f"; missing: {', '.join(missing)}" if missing else f"; found: {', '.join(names)}"))
    after = re.compile(stop, re.M).search(reply, marks[-1].end())
    description = reply[marks[0].start():after.start() if after else len(reply)].strip()
    unknown = sorted({n for n in _NAME.findall(description)
                      if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", fields)})
    if unknown:
        raise ValueError(f"these names in backticks aren't in the question: {', '.join(unknown)}; "
                         "name only what the question names, or drop the backticks")
    return description
