"""
The house numcheck functions, added by code where a question calls them and
defines none (2026-11-03).

WHY. The sheet reference/stack-docs/cheat-sheets/CAS/Genuine_numbers_and_zero.md
tells an author to grade a typed number with `real_number_p`, `exactly_zero_p`,
`equal_p` and the rest, and to paste the block that defines them
(bank_tools/numcheck/numcheck.mac, battery-tested against the STACK-API on
2026-10-06; the U16 questions carry it). The models call the functions and
leave the block out: on 2026-11-03 GLM-5.3 Flash wrote `real_number_p` 55
times in one evening's replies and never defined it, and builds were lost to
"neither Maxima nor STACK has a function real_number_p". Pasting a fixed
block is code's job, so code does it, and the models never see it: their
context stays as it was.

Both pipelines use it: Small steps when it writes a finished question
(agents/small_steps_format.py's fields), ours on a new question's fields
(agents/fields_tidy.py, with the tidy_maxima tool).
"""

import re
from pathlib import Path

NUMCHECK_FUNCTIONS = ("real_number_p", "exactly_zero_p", "equal_p", "all_real_p", "zero_vector_p",
                      "parallel_p", "exact_rank")
NUMCHECK_FILE = Path(__file__).resolve().parent.parent / "bank_tools" / "numcheck" / "numcheck.mac"


def with_numcheck(variables: str, other_code: str) -> str:
    """`variables` with the numcheck block before them when they or `other_code` call a numcheck function no code defines."""
    code = f"{variables}\n{other_code}"
    calls = any(re.search(rf"(?<![\w%]){name}\s*\(", code) for name in NUMCHECK_FUNCTIONS)
    defines = any(re.search(rf"(?<![\w%]){name}\s*\([^()]*\)\s*:=", code) for name in NUMCHECK_FUNCTIONS)
    if not calls or defines:
        return variables
    return f"{NUMCHECK_FILE.read_text(encoding='utf-8').strip()}\n{variables}"
