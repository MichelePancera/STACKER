---
description: Turn a PreTeXt textbook's exercises into STACK questions embedded in that book's own repo — read the book, evaluate what's worth STACKing, plan it with Michele, then build, embed, and PR the questions.
---

Book repo (+ any scope note, e.g. "just chapters 3-5"): $ARGUMENTS

Project 2's pipeline (`project_textbook_pretext_pipeline.md`, `project_srm_textbook.md` in
memory), proven on `PreTeXtBooks/SRM-Textbook`. **Do not use this repo's agents**
(`agents/concierge.py`, `planner.py`, `author.py`). Use only `agents.moodle_import_defaults
.make_import_safe`, `agents.question_assembler.check_well_formed`,
`agents.stack_api_client.StackApiClient`, and the local STACK-API docker container.
`textbook-stack/` holds the two proven scripts — copy them into the book clone's own
`stack-planning/` and adapt (see its README).

**Ask before every commit, push, issue, comment, or PR on the book's repo — every time, not
once per session.** Cloning, reading, local builds, and the local STACK-API are free.

1. **Clone and read** the whole book, not just exercises — style, formality, and any notation
   it has already taught its reader (don't treat established terms as jargon of your own).
   **An IDEMS book on git.idems.international has two repos: `<book>-conversion` (the
   workspace, possibly empty PreTeXt) and `<book>-svc` (the real base: text, svc-ids, tools).
   Read the `-svc` one, and re-check it before telling its author anything is missing.** The
   questions then go in a separate repo, an svc variant of that base (2026-10-29, South Sudan).
2. **Inventory** every exercise and quiz-like item, matched back to its original source (Rmd,
   bookdown export, ...), not the possibly-lossy PTX conversion. `srm_inventory.py` /
   `srm_evaluate.py` in the SRM clone are a pattern to reimplement per book, not to run as-is.
3. **Evaluate**: auto-gradable? randomised? needs a scenario pool so the outcome varies across
   variants ([[feedback_vary_outcomes_across_variants]])? Group into natural clusters — this
   drives step 5's issue hierarchy. Decide one notation, terminology, and feedback-phrasing
   style for all of this book's questions, and hold to it — consistent with each other, not
   just with the book. Write the plan somewhere Michele can read it.
4. **Talk it through** with Michele before creating anything on GitHub.
5. **On his go, create issues as a hierarchy, not flat**: one parent issue for the whole book,
   sub-issues for logical groups, recursing down to one leaf issue per question. Use GitHub's
   sub-issue linking if available; else a `- [ ] #N` checklist in the parent as fallback.
   (SRM's issues were flat, pre-existing — not the template for issue shape.)
6. **Build**: JSON spec per question → XML (`gen_items.py`) → `make_import_safe` →
   `check_well_formed` → `StackApiClient.check_question()` against local STACK-API. Must pass.
7. **Embed + PR**: `<exercise><stack label="stk-<key>" source="stack/<key>.xml"/></exercise>`,
   file physically under `pretext/assets/stack/` (PreTeXt always resolves `source` as
   `external/` + that string — no live cross-repo fetch). `edit_ptx_example.py` is the pattern
   for the PTX edit + commit/PR text. One shared `correspondence.csv`, identical across PRs.
   One branch + PR per leaf issue, closing it. Build locally against local STACK-API before
   pushing; revert any local-only `publication.ptx`/`project.ptx` test edits first.
8. **Verify, don't assume**:
   - A red check may not be your fault — reproduce failures unrelated to your edit before
     blaming the book (an upstream tool/dependency can break independently).
   - Re-running a check replays its frozen snapshot. After a base-branch fix, force a genuinely
     new run (empty commit, or close/reopen) rather than `gh run rerun` on the old one.
   - After merge: fetch the live page and confirm the question is really there; ideally check
     the live file against the book's actual STACK server, not just a local one.

Report status at each natural pause (end of inventory, end of evaluation, before any GitHub
write, after each PR batch): done / next / needs Michele's input / any real cost incurred.
