# CLAUDE.md — STACKER

An application for managing banks of STACK questions for Moodle, and for
writing, testing and improving them, by hand or with AI assistants; the
person decides. Originally built by
Michele Pancera (`michele.pancera@idems.international`).

This file holds the rules for working here. The reasons behind them are
in the log; each rule names the entry.

## Where things are written

- `README.md`: setting the project up from scratch, and the design principles.
- `PROJECT_LOG.md`: why each decision was made, newest first. A new entry
  goes at the top. Earlier months are in `log/YYYY-MM.md`, and the index at
  the bottom of `PROJECT_LOG.md` finds any date or title a code comment
  cites. At the start of a month, run `python tools/rotate_project_log.py`.
- `TODO.md`: what's left to do, one line per item. Delete an item when it's
  done; the log is the record.
- `docs/architecture.html`: how the pieces fit together.
- `docs/pipeline/`: the map of how the pipeline works today, piece by piece,
  read from the code (`pipeline_map.md`, and `system_map.md` for the UI, server and
  desktop app; graphs in `pipeline-graph.js` and `system-graph.js`).
  Read it before mapping the code again; update it when the pipeline changes.
- `docs/live_test_checklist.md`: what each live test should run, check and
  record.
- `tools/test_moodle.py`: a real Moodle with STACK in Docker, on this computer only, to
  see a file go in, work and come back the same. Run `trip` when what is exported changes, `gitsync` (with the real plugin) when how a gitsync bank is read or written does.
- `evals/`: whether the app is getting better: objectives given to people who
  have never seen it, every run's numbers, and `next.md`, what to work on next.
  `evals/scoreboard.html` shows it all with a search box; `evals/README.md` explains.
- `.claude/skills/`: how to improve the app, one skill a job. `improve-stacker`
  runs a round and calls the others; its `ground_rules.md` says what the app
  should be and what may be done without asking. `follow-stack` brings STACKER
  up to STACK's new releases and documentation (`tools/follow_stack.py`; what we
  last went through is pinned in `docs/stack_upstream/`).
- `definitions/pipelines/`: the pipelines, ours (`standard`, the default, and
  `small_steps`); a person's own in `my_pipelines/`. The one in use is
  `PIPELINE` (`agents/pipelines.py`). Changing ours is changing `standard`.
- `documentation/`: the app's documentation for the people using it (issue
  #47), laid out as Open App Builder's: `mkdocs.yml` (the menu), `docs/` (a
  page per app page as `docs/pages/<id>.md`, tasks, concepts, a glossary made
  from `hints.json`). The Guide, the Planner and the Coordinator read the same
  files (`agents/app_docs.py`); **?** opens the built site under `/help/`. A
  change that adds, renames or removes a page, button or setting updates its
  page in the same commit; `tests/test_documentation.py` catches most misses.
  How to write a page: `documentation/docs/contributors/writing-pages.md`.
- `AUTHORING_RULES.md`: the house rules every question follows (follow-through
  scores 1, ...). Read it before writing or editing one.
- Agent prompts: `definitions/agents/<agent>/`, the exact text the agent
  sees, split into parts (one file each, `<n>_<name>.md`; the split is
  temporary, `tools/agent_prompts.py` checks a re-split lost nothing), with
  only `{named}` placeholders filled by code (`agents/definitions.py`). One line per rule, no backstory, nothing the
  code already enforces (Michele, 2026-10-02). A rule the code can check goes
  in the code. They are the first layer of the "onion" (issue #13).

## The objective every change serves

Everything in the app should end up visible and editable in the interface,
as if working on the repo itself; the pipeline first (agents, wiring and the
code between them), with ours as the default (Michele and an IDEMS colleague, 2026-10-22;
issue #27, log of that night, `docs/webapp_plan.md` §5.2). So build a new
feature as a piece (a file or folder with a type, an editor and a default,
layered like the onion) and a new pipeline step as a block with a stated
contract, not as one more hard-wired branch.

A new page, state or button names its place on the map and its next step: an
entry in `webapp/web/src/shell/pages.json`, its states in `next/<page>.json`,
and its buttons as verbs from `next/actions.json`. `tests/test_page_registry.py`
and the browser test's "every page has a way forward" fail otherwise (Michele,
2026-10-30; `docs/ui_restructure.md` §6.4, log of that day).

## Infrastructure

Nothing is hardcoded to one machine: every environment-specific value lives
in `.env` (untracked; see `.env.example`).

- **Where the code lives** (since 2026-11-05, log of that day): IDEMS's
  Forgejo, `IDEMSInternational/STACKER`, is the main repo; issues, PRs and
  every push go there (its API with `FORGEJO_TOKEN`; `gh` doesn't reach it).
  A push mirror copies it to `github.com/MichelePancera/STACKER`, where the
  tests run (Forgejo Actions are off) and the app's reports arrive as issues
  (`MAIN_REPO`, through people's own `gh`). Nothing is committed or merged on
  the mirror, since the next push overwrites it: a fix PR the app opens there
  is applied on Forgejo. The bench's runs are in the private `STACKER-bench`,
  cloned into `experiments/author_bench/`. The old
  `MichelePancera/stack-agents-michele` is the private archive of the full
  history.
- **Question banks.** Each bank is a separate GitHub repo whose default
  branch is `main`. The pipeline reads and writes questions there through
  real branches and PRs (`agents/question_bank.py`); README step 3 sets one up.
  - The banks Concierge can use (name + local clone path) are listed in
    `question_banks.json` (untracked; see `question_banks.json.example`).
    Never hardcode a path or guess which bank is meant. Resolve a bank by
    name with `agents/question_banks.py`'s `resolve_bank()`, which gives the
    path AND the layout, and pass `layout=bank.layout` down.
  - **Two layouts** (since 2026-09-15, PR #2): the native one, a folder per
    question under `questions/`; and `"layout": "gitsync"`, for a bank
    Moodle's `qbank_gitsync` plugin manages (one flat `.xml` per question
    under `top/`; delete and rename refused; see `BankLayout`). Every bank
    read/write takes a `layout` that defaults to native, so a call site that
    resolves only a bank's path silently reads the wrong folder on a gitsync
    bank. Syncing with Moodle stays gitsync's own CLI job.
  - `QUESTION_BANK_ROOT` in `.env` is the single-bank fallback when
    `question_banks.json` is missing. Keep it: `tests/conftest.py` relies on
    it to isolate tests.
  - Every bank-scoped Concierge tool takes the bank as an enum of the
    configured names, so a handoff to the Planner always names a real bank
    and there is no "confirm which bank" round (`_bank_name_property`).
  - In the dev UI, picking a bank or question in the dropdowns only previews
    it and sends nothing. The agent hears what the user is looking at with
    their next chat message. Only the Concierge<->Planner switch travels as
    a navigation request (`agents/navigation_request.py`).
  - **Standing rule (Michele, 2026-09-29): no issue, branch or PR is created
    unless the user asks for it.** Looking at or selecting a question is not
    asking.
    **One exception (Michele, 2026-10-14):** reports to the project
    (`agents/reporting.py`): a problem every user would hit is filed as an
    issue on the project's main repo automatically, by default, unless the
    person changes Settings > Reports. It never covers a bank's issues or
    branches, and STACK's tracker stays a draft the person files.
- **The open bank** (2026-11-26, log of that day): `IDEMSInternational/STACKER-open-bank`
  public on GitHub (since 2026-12-01, log of that day; GitHub is its home, never a
  mirror), a native bank seeded from STACK's library with its indexes committed
  (`index/`). The app clones it from `OPEN_BANK_URL` (default IDEMS's) into its own folder
  and pulls it once a day, in the background, with plain git that can't prompt;
  `OPEN_BANK_DIR`, a developer's own clone, wins and is never touched (`agents/open_bank.py`;
  tests can't reach it: `tests/conftest.py`'s `no_real_open_bank`). The Planner's
  similar questions and the Author's examples read it (`load_library()`, `load_catalog()`
  with no path), the library joined with a private index of the person's own banks built
  locally by itself (`reference/plans/private_index.json`). A question of ours goes into it
  only when the person makes it a community question; an installed copy sends it as a pull
  request Michele accepts. Nothing is committed there unasked. The community banks are
  public on GitHub too, as trimmed copies (no written fault reports): never push a
  Forgejo clone or a rebuild over them, which would publish the reports.
- **STACK-API**: the validation service, run locally from
  `stack-api/docker-compose.yml` (README step 4). It is at
  `http://localhost:3080` unless `STACK_API_URL` in `.env` says otherwise.
- **The bank holds import-safe XML only, never compact** (standing rule,
  Michele, 2026-08-26; log of that day). Moodle's importer fills an omitted
  element with its own default, not STACK's, and that depends on the
  version and the site (STACK 4.11.1 turns a missing `<falsescore>` into 1).
  Three guards keep the bank expanded:
  - `agents/question_bank.py` runs `make_import_safe()`
    (`agents/moodle_import_defaults.py`) on every question it writes.
  - `bank_tools/stackcheck.py test` warns NOT IMPORT-SAFE and fails on a
    compact file.
  - The bank clone's `pre-commit` hook (`bank_tools/check_import_safe.py`)
    refuses one. Git doesn't share hooks, so `agents/bank_hooks.py` installs
    it at the start of every editing session, or for every configured bank
    with `python -m agents.bank_hooks`.

  The fix for a compact file is `bank_tools/expand_for_moodle.py`. The
  compact form is fine for the STACK-API and the in-memory fields view; it
  is just never stored.
- **GitHub auth**: the `gh` CLI, logged in as whoever runs the pipeline.
  Each collaborator uses their own `gh` login and their own API keys in their
  own `.env`. A shared bank does not mean shared credentials.
- **No Moodle connection, by design** (2026-07-16). This codebase makes no
  network call to Moodle and holds no Moodle credentials. Moodle has no web
  service for importing questions, so `agents/moodle_export.py` writes an
  importable file and links to the user's own import page.
  `MOODLE_IMPORT_URL` is a convenience link, not a credential. If someone
  asks for a "real" push to Moodle, raise the trade-off first: a
  third-party plugin on their Moodle, or a real password in `.env` to drive
  the import form.
  **For the web app, Michele chose the plugin route (2026-10-03, log of that
  day):** its server will run the official qbank_gitsync scripts with a
  per-user Moodle token stored encrypted, a preview before every sync, and
  download + import kept as the fallback. Not built yet; until it is, the
  rule above holds for everything in this repo. Design in
  `docs/webapp_plan.md` section 4.

## Keeping the test suite honest

`tests/` needs no API key, Docker or question bank, and `tests/conftest.py`
makes it impossible for a test to bill an API call or touch the real bank
or logs. A suite that falls behind the code is worse than none: a test
that still passes but checks nothing teaches the wrong thing, and one that
fails for no real reason gets ignored. So, for anyone changing code here:

- **Fixing a confirmed bug means adding its regression test in the same
  change**, not as a follow-up.
- **Changing covered behavior means updating its test in the same change.**
  A test asserting the old behavior is worse than no test.
- **Run only the tests the change can affect** (Michele, 2026-09-29):
  `python tools/affected_tests.py --run` works the set out from `git diff`,
  following imports all the way up; add `--base origin/master` to cover
  everything since the last push. Run it before committing and resolve
  whatever it flags: either a real regression, or a test whose assumption
  is now stale. Never commit past a red test without knowing which.
  A quick check not tied to a change: `python -m pytest -m "not slow" -q`.
- **On the GitHub mirror, the whole suite runs on every push to master and
  every pull request** (`.github/workflows/tests.yml`, Windows, Python 3.14),
  above all for the fixes the app proposes to the assistants' instructions
  on its own (`agents/reporting.py`). A red run on such a PR means it is not
  applied. A PR on Forgejo gets no run: the full suite runs locally before
  it is merged.
- **The full suite is the exception**: when a change touches shared
  infrastructure (`tests/conftest.py`, `agents/backend*.py`,
  `agents/question_bank.py`, `agents/question_model.py`, or anything
  imported almost everywhere), before a push or PR, or when it hasn't run
  in several commits. Run it in the background and in parallel:
  `FULL_SUITE=1 python -m pytest -n auto -q`. A hook
  (`tools/full_suite_guard.py`) refuses a whole-suite run without
  `FULL_SUITE=1`.

## What live-tests are for

A live-test (the `live-test` skill) checks whether the question came out
right, and also what the run teaches. **When it shows an agent making a
real mistake, don't just patch that run: write the fix into that agent's
own prompt or reference material in the same change**, so the mistake
doesn't become a pattern. A hard-won instruction belongs to the job, not
to whichever agent held it: when an agent is retired, its rules move to the
agent that takes over the work (log 2026-07-22, 2026-07-31).

## Running multi-agent work

Agents cost time and tokens mostly by re-reading the same files; the
mockup session of 2026-10-06/07 took about 7 hours and over 230 agents
(log 2026-10-07).

- Build routine steps directly. Use agents only for truly parallel work on
  separate files, or for a big independent review; ultracode only when
  Michele asks.
- Fewer, bigger agents: one verifier per area or batch, not one per finding.
- Brief each agent with the exact sections and files it needs.
- Browser tests and screenshots at desktop width, once per batch.
- Keep one independent check per batch.
- After each multi-agent run, report its wall-clock time and tokens.
