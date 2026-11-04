# bank_tools

Scripts for checking and fixing question XML by hand, outside the pipeline.
You'd use them when reviewing a question, or editing one directly in a bank
clone. They need the local STACK-API running (README step 4) only for
`stackcheck.py`.

Until 2026-09-25 these lived in a folder on Michele's machine
(`question-banks/_tools/`), outside any repo. Colleagues cloning the project
didn't get them, and neither did the pre-commit hook that depends on
`check_import_safe.py`. They're versioned here now, so everyone has the same
copy.

| Script | What it does |
|---|---|
| `check_import_safe.py [FILE.xml ...]` | Reports every question Moodle's importer would fill in with its own defaults (a "compact" question). Exit code 1 if any. With no files, it checks the bank clone you run it from. The pre-commit hook runs it. |
| `expand_for_moodle.py "FILE.xml"` | Fixes a compact question in place: writes out every element at its stock value. CRLF-safe, and idempotent. |
| `stackcheck.py test FILE.xml [N]` | Runs the question's own qtests on seeds 1..N against the local STACK-API. Also warns if the file isn't import-safe, or if a qtest still expects a penalty the question no longer has. |
| `stackcheck.py grade FILE.xml SEED ans1=... ans2=...` | Grades raw student answers on one seed, for probing unusual correct answers (`AUTHORING_RULES.md` 1.4). Fill **every** input. Matrix answers can be given as `matrix([..],[..])`; they're expanded into the per-cell keys `/grade` needs. |
| `stackcheck.py render FILE.xml [SEED]` | Question text and general feedback as plain text, to spot runtime errors. For a real preview with working inputs, use `ui/interactive_preview.py` instead: `/render` alone shows raw `[[input:]]` placeholders. |
| `numcheck/` | The shared check for numbers a student types (genuine real number? exactly zero?) and its test battery. See `numcheck/README.md`. |

`stackcheck.py` keeps the Italian `[[lang]]` block and drops the English one
before sending: the local API skips qtests on multilingual questions, and
grading doesn't depend on language. It reads `STACK_API_URL` from the
project's `.env`, like the pipeline does.

## The pre-commit hook

Every bank clone should refuse to commit a compact question. You don't need
to install anything by hand:
- The pipeline installs the hook itself at the start of every editing
  session (`agents/bank_hooks.py`).
- To install it right away in every bank in your `question_banks.json`,
  for example just after adding a new bank, run this from the project folder:

      python -m agents.bank_hooks

It never overwrites a pre-commit hook it didn't write. It reports those
instead.
