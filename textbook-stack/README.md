# textbook-stack

Support material for project 2: turning a PreTeXt textbook's exercises into STACK questions,
embedded back into that same book's own repo. See the `/stackify-textbook` command for the
full procedure — this folder just holds the two scripts that procedure points at.

Both were built and proven on `PreTeXtBooks/SRM-Textbook` in September 2026, one full batch of
eleven quick-review questions, all merged and live.

- **`gen_items.py`** — the item builder. Book-agnostic as it stands: reads a small JSON spec
  (statements or MCQ options, answers, one-sentence reasons, an optional intro) and writes an
  import-safe, STACK-API-checked question XML made of one input and one PRT per item. Copy it
  unchanged into a new book's own `stack-planning/` folder and write fresh specs there.
- **`edit_ptx_example.py`** — a worked example, not a library. It's SRM-Textbook's own instance
  of the tool that edits a chapter's `.ptx` file to embed a question, writes the shared
  correspondence file, and prints the commit message / PR title / PR body for each question.
  Its `Q` table is entirely SRM-specific; copy the file into the new book's `stack-planning/`
  and rewrite `Q` for that book's own exercises. The functions are what's reusable, not the data.

Nothing here talks to GitHub on its own — every write still goes through the same ask-first
rule as everything else in this project.
