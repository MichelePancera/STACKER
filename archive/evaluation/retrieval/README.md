# Retrieval evaluation data

Frozen 2026-07-29. Nothing here was billed — it is all copied from runs that
already happened.

**The snapshot itself (`snapshot/`) was taken out on 2026-11-04**, before the
repo went public: it held real questions from the banks and their logs.
`collect_snapshot.py` is what wrote it.

## Why this folder exists

We want to change how agents get STACK documentation. We cannot tell whether
a change helps unless we can compare it against something. The only record
that ties a real question to the documentation an agent actually wanted for
it lives in each question bank's `<name>_logs.md` files — and that mechanism
is on its way out (the web-app direction stops relying on per-question log
files).

That data cannot be recreated. It is a record of choices agents made in runs
that already cost money. Once the log files go, "did we improve retrieval?"
becomes a question with no possible answer. So it is copied here, into a repo
we control, before that happens.

## What's in `snapshot/`

Collected by `collect_snapshot.py`, which reads the banks listed in
`question_banks.json` and never writes to them.

| | |
|---|---|
| `logs/<bank>/<question>_logs.md` | verbatim copies — nothing parsed away |
| `questions/<bank>/<question>.xml` | the question each log belongs to |
| `index.csv` | one row per question: which bank and branch it came from |
| `fetches.csv` | one row per reference event, for analysis |

The raw copies matter as much as the CSV. A CSV only answers the questions we
thought to ask on the day we wrote it; the raw logs still answer the ones we
think of next month.

**Collected across branches, not just the checked-out files.** A bank keeps a
branch per authoring session and some were never merged. The working trees held
34 log files; the branches together held 42, and two questions had a *longer*
log on a side branch than on `main`. For each log the largest version wins
(these files are append-only within a run, so bigger means more complete) and
`index.csv` records which branch it came from.

**`fetched` and `recommended` are kept apart** in `fetches.csv`. A *fetch* is an
agent actively asking for a page — evidence of a real need. A *recommendation*
is Planner predicting what will be needed, without opening it — model output.
Merging them would quietly contaminate the ground truth with a guess.

## What the data actually says

| | |
|---|---|
| questions | 42 |
| agent entries | 530 |
| real fetches | **20** (10 distinct pages, 16 questions) |
| Planner recommendations | 91 (26 distinct pages, 30 questions) |

Two things to be honest about:

**This is a small sample.** 20 fetch events. Differences of one or two are
noise. It is enough to show the shape of a problem, not to settle a close call.

**It contradicts an earlier figure.** A measurement taken 2026-07-27 reported
"147 fetches across 25 distinct pages". That number does not reproduce from
these logs. The likely cause is that it counted every line mentioning a
reference path, including the ~91 Planner recommendations and paths quoted
inside agents' free-text reasoning; a raw `grep` for one page name finds 32
occurrences where only 24 are inside an actual reference list. The figures in
this README come from parsing the two labelled headings specifically, and
`collect_snapshot.py` is the code that produced them, so they can be checked.
Prefer these.

## Scoring something against it

`score_rules.py` scores the deterministic lookup table in
`agents/reference_rules.py` against the real fetches. Result as of
2026-07-29: **9 of 20** real fetches would have been supplied for free by the
table, at a median of 4 suggested pages per question.

The 11 misses are the interesting part, and they split cleanly:

- **7 were for a page already condensed into the always-injected core block**
  (`Testing.md` ×4, `Potential_response_trees.md` ×2, `Answer_Tests/index.md`).
  The agent had that material in front of it and paid a round-trip anyway.
  That is not a retrieval failure — it is the core block, and the
  "a condensed version is already in core" hint, not working.
- **4 were genuine open-ended need** (`STACK_Maxima_library_functions.txt` ×2,
  `Answer_Tests/Other.md`, `Numerical_input.md`) — an agent *deciding* what to
  use, before the construct exists in the XML to be detected.

So of 20 real fetches: 9 are a lookup, 7 are a documentation problem, 4 are
the actual search problem. That is the case for fixing the docs before
building retrieval on top of them.

Caveats on the score, in the script's own docstring: the snapshot holds each
question's *final* XML while the fetch happened mid-authoring, and a fetch is
evidence an agent *wanted* a page, not that it needed it. Recall here is a
floor, not a quality measure.

## A note on what's copied here

These files mirror question content from private question banks into this
repo, which is also private. If this repo is ever made public, this folder
goes first.

## Re-running

```
python archive/evaluation/retrieval/collect_snapshot.py     # refresh from the banks
python archive/evaluation/retrieval/score_rules.py          # score the lookup table
```

Re-running the collector overwrites the snapshot with whatever the banks hold
*now*. That is fine while the logs still exist; once they start disappearing,
stop re-running it and treat the committed copy as the record.
