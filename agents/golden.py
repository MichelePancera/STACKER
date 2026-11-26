"""
Golden questions: hand-picked exemplary questions of the open bank, each with a description of WHY it is
golden (Santiago preparing the first four, 2026-11-26; Michele: "We might as well prepare for them").

NOT golden_steps. agents/golden_steps.py, reference/examples/golden_steps.json and the `golden_examples` code
tool are something else: pieces of our banks' questions, one per Small steps step. Nothing here reads or
writes them.

THE MARK. A question is golden when its folder holds `<name>_golden.md` beside `<name>.xml`: the description
of why it is golden, free Markdown. The file itself is the mark: present means golden, even when empty (then
there is no description to show). tools/build_open_bank.py copies the mark into both index entries, as
`golden: true` and `golden_why` (the file's text), so the Planner's search and the Author's examples see it.

WHAT IT CHANGES.
- The ranking (agents/plan_search.py, agents/examples_search.py): a golden question that matches counts as
  if it matched GOLDEN_LEAD better (ranking_key below), so it goes ahead of a question of similar score but
  not of a clearly better match, and one that matches nothing stays out.
- The rebuild never rewrites or removes a golden folder, not even one seeded from STACK's library.
- Later (step 8 of the open bank's plan): a golden question is never replaced automatically, only by a
  person: is_golden() is the check that step will call.
"""

import os
from typing import Optional

# The mark's file name, after the question's own name (the native layout: `<name>.xml`, `<name>_logs.md`).
GOLDEN_SUFFIX = "_golden.md"
# How much better a golden question counts in a ranking: 0.15 = as if its score were 15% higher. Small on
# purpose: it decides between questions that match about as well, never for one that matches poorly.
GOLDEN_LEAD = 0.15


def golden_file(folder: str) -> str:
    """Where a question folder's mark is: `<folder>/<name>_golden.md`, name being the folder's own."""
    folder = os.path.normpath(folder)
    return os.path.join(folder, os.path.basename(folder) + GOLDEN_SUFFIX)


def read_golden(folder: str) -> Optional[str]:
    """
    Why the question in `folder` is golden: its `_golden.md` text, stripped ("" for an empty file); None when
    the folder has no such file, so the question isn't golden.
    """
    path = golden_file(folder)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().strip()


def is_golden(thing) -> bool:
    """
    Whether a question is golden. `thing` is its folder (a path: the file decides, so this is the check to
    trust before replacing a question, since an index can be out of date), or an index entry (a PlanEntry or
    an Example: its `golden` field).
    """
    if isinstance(thing, (str, os.PathLike)):
        return os.path.isfile(golden_file(os.fspath(thing)))
    return bool(getattr(thing, "golden", False))


def golden_entries(entries: dict) -> dict:
    """
    id -> entry, only the golden ones, in the same order: from an examples catalog (load_catalog()) or a plan
    library (load_library()). For a shelf that should always hold the golden questions.
    """
    return {key: entry for key, entry in entries.items() if is_golden(entry)}


def ranking_key(score: float, golden: bool) -> float:
    """
    What a ranking sorts by: the score, made GOLDEN_LEAD higher for a golden question that matches at all. A
    multiplier rather than an added amount, so a golden question that matches nothing (0) stays at 0 and one
    that matches weakly stays behind a good match (0.3 against 0.9 is still 0.345 against 0.9). The score a
    search returns stays the real one: only the order changes.
    """
    return score * (1 + GOLDEN_LEAD) if golden and score > 0 else score
