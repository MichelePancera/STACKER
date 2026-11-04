# Archive

Finished research and superseded drafts, moved here on 2026-10-01 (cleanup
review, item A6) so the rest of the repo shows only what is in use.
Nothing here is read by the pipeline or the tests, and nothing here is
kept up to date. It stays because `PROJECT_LOG.md` refers to it, and
because the retrieval data records billed runs that cannot be repeated.

Each file keeps its old path below `archive/`, so an old log entry's
`docs/x.md` is now `archive/docs/x.md`.

- `docs/design_question_tools.md`: the July draft (in Italian) for the
  question-editing tools, replaced by the typed tools the agents use today.
- `TODO_until_2026-10-02.md`: `TODO.md` as it was before the cleanup
  review cut it to open items only (item E2, 2026-10-02): every dated
  story and every ticked item. The one file here that doesn't keep its
  old path, since a new, short `TODO.md` took that path.
- `evaluation/retrieval/`: the frozen July measurement of which reference
  pages the agents fetched (42 questions, 20 real fetches). Its
  `score_rules.py` still runs, offline and free, against
  `agents/reference_rules.py`.
