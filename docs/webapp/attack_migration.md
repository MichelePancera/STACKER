# Adversarial review: the MIGRATION PATH

Reviewer lens: every change the plan makes *below the service* (ModelAccess, RepoHost, per-user workspaces, runner
processes, the event stream across processes, the layout interface, gitsync, the usage ledger, fail-closed hosted
mode). For each one: does Streamlit (`ui/app.py`), the terminal pipeline (`run_planned_experiment.py`) and the
live-test harness (`run_live_test.py` + `.claude/commands/live-test.md`) keep working, and does `tests/` keep
passing with no API key, Docker, Postgres or bank? Where are the big-bang steps, the ordering errors, and the
places where two code paths will drift?

Written 2026-10-03. Read: `tech_plan.md`, `tech_sync_addendum.md`, `ui_synthesis.md` (parts), `ui_sync_addendum.md`
(M8, §9), `checklist.md` (grep), `ground_parity.md` / `ground_single_user.md` / `research_workspaces.md` (grep), and
the repo at master `460e403`: `agents/session.py`, `agents/app_service.py`, `agents/event_stream.py`,
`agents/progress_log.py`, `agents/question_banks.py`, `agents/question_bank.py` (parts), `agents/human_edit.py:298-345`,
`agents/bank_hooks.py`, `agents/concierge.py` (parts), `agents/concierge_session.py:85-99`,
`agents/planned_authoring.py:636-720`, `agents/moodle_export.py:85-125`, `agents/pipeline_usage_log.py`,
`tests/conftest.py`, `tests/test_question_bank.py:255-336`, `ui/tab_state.py`, `ui/app.py:86-128`,
`ui/navigation_sync.py:40-125`, `bank_tools/check_import_safe.py`, `run_live_test.py`,
`.claude/commands/live-test.md`, `tools/affected_tests.py:1-80`, `pytest.ini`, `.gitignore`, `TODO.md`.
No repo file changed; nothing run except read-only `grep`/`sed`/`ls`. Labels: *Fact* = read in the file cited;
**UNVERIFIED** = not checked.

Severity: critical = would leak a customer's data/keys/money or lose work, or makes the plan unworkable;
high = must fix before customers; medium; low.

---

## Summary table

| # | Sev | Title |
|---|---|---|
| M1 | critical | `HOSTED=1` is an env flag that is off by default: the hosted deploy fails OPEN (operator key, operator banks), and a laptop build can bake `.env` into the image |
| M2 | critical | A bank's layout has two sources of truth (Postgres `banks.layout_kind` vs `question_banks.json`), and the native→gitsync migration ignores open branches: Streamlit/CLI break or strand work outside `top/` |
| M3 | high | Locks live in one process family only: phase-0 in-memory leases, Postgres leases/bank locks, while Streamlit, the live-test and the local web app share the same clones |
| M4 | high | `gh`→`RepoHost` and `_run`→`run_git` land as one phase-2 big-bang on `question_bank.py`; the 10 test fakes that intercept `gh` through `_run` go silently dead |
| M5 | high | Per-user banks have no path into the agents: Concierge/Planner call module-level `list_known_banks()`/`resolve_bank()` on the run thread |
| M6 | high | Postgres creeps into shared choke points (`emit()`, backend usage hooks, `merge_pr`, `RunHost.start`): Streamlit/terminal/tests would need a database |
| M7 | high | The default suite and `affected_tests.py` silently stop checking the new code (DB tests skipped, pty driver on Windows, TS/Alembic not followed, no CI yet) |
| M8 | high | `tests/conftest.py` gets no new rails for the new side effects (network via httpx, `WORKSPACE_ROOT`, ledger file, `DATABASE_URL`, `HOSTED`, Moodle) |
| M9 | high | `QuestionRef.ref_id = hash(bank, root, path)` is not stable across the very layout change the plan anticipates |
| M10 | medium | `InProcessRunHost` (Streamlit, phases 0-1) and `DbRunHost` (hosted) differ in semantics the plan doesn't list: mid-run settings, one stream per tab vs per sitting, pre-start previews, orphaned runs |
| M11 | medium | The display projection and `bank_root` stripping are web-only; Streamlit keeps its own copy and `navigation_sync` needs `bank_root` |
| M12 | medium | Agent prompts and tool lists are shared across front ends, but the plan makes capabilities differ per mode (Moodle export wording, admin tools, key text, sub-issues) |
| M13 | medium | The live-test harness can only drive the terminal path; the planned `ask_user` rewrite would break it and the cassette inputs |
| M14 | medium | Two usage producers: CSV (one row per `generate()`, misses Stop/retries) vs ledger (one row per attempt) will disagree |
| M15 | medium | Version skew: runners live hours after a deploy, the sync worker deploys on its own cadence, all share `agents/` and one schema (and the addendum renames `banks.layout`) |
| M16 | medium | Decision 60 (new banks gitsync-shaped from birth) ships before the agents stop choosing raw paths; no code writes `gitsync_category.xml`; the drift test misses `bank_tools/` |

---

## M1 (critical). `HOSTED=1` fails open, and a laptop build can bake `.env` into the image

**Attack.** Phase 2 runs runners with `HOSTED=1` in Compose. One deploy (a typo `HOSTED=true`, a staging compose file
copied without the line, a new `sa-sync-worker` service added without it, or a manual `docker run` during an incident)
starts a runner with the flag missing. Every fail-closed row in `tech_plan.md` §2.6 silently reverts to today's
behaviour: `current_session()` hands back the process default, `backend.py:653-660` loads `.env` and uses
`ANTHROPIC_API_KEY`, `openai_backend.py:317` reads `XAI_API_KEY` etc. from `os.environ`, and
`_resolve_bank_root(None)` reads `QUESTION_BANK_ROOT`. From phase 3 the server *will* hold a platform
`ANTHROPIC_API_KEY` (metered mode, `tech_plan.md` §5.4), so BYOK teachers' sittings bill the platform account with
no reservation or ledger enforcement (`PlatformAccess` is never consulted because the Session doesn't say
`funding=platform`). Nothing alerts: the code path that runs is the well-tested local one.

Second door: `tech_plan.md:873` keeps "the deploy as a plain script that also runs from a laptop". The repo has no
`.dockerignore` (*Fact*, `ls -a`), and `.env` and `question_banks.json` are only *git*-ignored (`.gitignore:1-7`). A
`docker build .` from Michele's working copy copies both into the build context; a `COPY . .` puts his API keys and
bank paths into an image pushed to GHCR.

**Evidence.** `tech_plan.md:220-221` ("A `HOSTED=1` switch (off by default, so terminal runs, tests and Streamlit
behave exactly as today)"), `:911-912`, `:960`; `agents/session.py:180-203` (process default);
`agents/question_banks.py:80-90` (falls back to `QUESTION_BANK_ROOT`); `agents/backend.py:653`,
`agents/openai_backend.py:286,317,330` (`load_dotenv` + `os.environ`); `tech_plan.md:873`; `.gitignore:1-7`; no
`.dockerignore` in the repo; the plan never mentions one.

**Smallest fix.** Make hosted mode a property the *server entry points* set in code, not an environment variable the
library reads: `api/main.py`, `runner/main.py` and `sync_worker/main.py` call `enable_hosted_mode()` before any
import of `agents.*` work, and build every `Session` with `hosted=True`. Each entry point refuses to start if
`ANTHROPIC_API_KEY`, any `*_API_KEY`, `QUESTION_BANK_ROOT` or a `question_banks.json` is visible to it, except a key
explicitly named `PLATFORM_*` and read only by `PlatformAccess`. Add a startup self-test (build a session, assert that
`current_session()` outside it raises). Add a `.dockerignore` (`.env*`, `question_banks.json`, `experiments/`,
`live_test_turns*/`, `moodle_exports/`) in the same change as the first Dockerfile, plus a CI check that the built
image contains no `.env`. Streamlit and the terminal never call `enable_hosted_mode()`, so they are untouched.

---

## M2 (critical). Two sources of truth for a bank's layout; the migration ignores open branches

**Attack.** Michele links the Trieste linear-algebra bank (native, already in Moodle) in the local web app (phase 1)
and runs case C (`tech_sync_addendum.md` §11.3). The migration PR `git mv`s every question from `questions/…` to
`top/…` and moves companions to `.stack-agents/`. On merge, the web app re-tags `banks.layout_kind = gitsync` in
Postgres (`:732` "Re-tag the bank `gitsync` only when the review is merged"). Michele's `question_banks.json` still
says `"layout": "native"` (or omits it, which means native, `agents/question_banks.py:105`). Then:

1. Streamlit, `run_planned_experiment.py` and `run_live_test.py` read `questions/`. With `verify()` at bank open
   (addendum §10.3 step 3), every sitting on that bank now crashes until someone hand-edits the JSON. Without it,
   the bank lists empty.
2. Worse: a pre-migration branch with an open PR (Michele has several, `TODO.md:64-69`: PR #81, #83, Ghana branches)
   still has `questions/…`. Resuming it in Streamlit (`resume_editing_session`, `question_bank.py:1706`) keeps
   committing there, and the record carries `layout: native` (`agents/human_edit.py:313-318, 343`). When that PR
   merges, the edit lands under `questions/` on `main`, outside `top/`: gitsync never imports it (it reads only under
   the chosen directory, addendum §10.2), and the web app's `GitsyncDriver` never lists it. The teacher believes the
   fix is in Moodle; it is stranded. That is lost work in effect.
3. Persisted transcripts (`run_events`) hold `relative_path` + `layout: native` + `worktree_path`; the hosted
   "hand-edit save looks the record up by `seq`" (`tech_plan.md:592-594`) rebuilds a native `EditingSession` on a
   gitsync bank: the exact "writes to the wrong folder" class `branch_identity()`'s docstring warns about.

**Evidence.** `tech_sync_addendum.md:584-585` (layout moves to Postgres), `:722-734` (case B), `:736-769` (case C,
no check for open reviews), `:694` (verify at bank open), `:947` (decision 60); `agents/question_banks.py:101-112`;
`agents/human_edit.py:298-345`; `agents/question_bank.py:1706`; `TODO.md:64-69`.

**Smallest fix.** (a) Put the layout in the bank, not in either registry: the migration PR commits a small
`.stack-agents/bank.json` (`{"layout": "gitsync", "sync_roots": [...]}`); `resolve_bank()` (Streamlit/CLI) and the
Postgres row both *read* it, and `question_banks.json`'s `layout` becomes an override that must agree or the bank
refuses to open with a plain message. One source of truth, readable by every front end. (b) The migration wizard
lists open reviews/branches that touch the bank (`RepoHost.list_open_reviews`) and refuses until they are merged or
closed, or offers to re-base them onto the new paths in the same PR. (c) `editing_session_from_record()` re-checks the
record's `layout` against the bank's current one and refuses on mismatch. Each with its regression test.

---

## M3 (high). Locks only work inside one process family, but the clones are shared across processes

**Attack.** Phase 0-1 runs FastAPI (one uvicorn worker) *beside* Streamlit, on the same `question_banks.json` clones
(`tech_plan.md:118-122`). Michele also runs live-tests in the background on the same clones (`run_live_test.py`
docstring: "the question bank … already gives each session its own git worktree"). The phase-0 fix for the two known
races uses "an in-memory lease registry for now" (`tech_plan.md:924`). That registry is per process. So:

- The Concierge's `prune_stale_worktrees()` (`question_bank.py:1338-1385`, called from `concierge.py:739` on every
  survey) in the Streamlit process deletes a worktree the web-app process created a moment earlier, before its PR
  exists, with uncommitted hand edits in it. The race the plan says it fixes in phase 0 is still there, between
  exactly the two front ends Michele is told to use side by side.
- Two processes resuming the same branch get the same worktree folder (`question_bank.py:1035-1040`).
- Phase 1 runs real syncs locally with "the lock rules (in-process for one user)" (addendum `:893`). Michele's rule
  "never sync during a run that writes the same bank" (addendum §7) is checked against `worktree_leases` rows, which
  Streamlit and the live-test never write. The sync is offered while a Streamlit build round is pushing to that bank.
- Phase 2+: `merge_pr` takes the bank lock (addendum `:464`) only where Postgres exists; Michele's own Streamlit/CLI
  merges on a hosted-linked bank never take it.

**Evidence.** `tech_plan.md:118-122, 567-581, 924`; `tech_sync_addendum.md:463-464, 893`;
`agents/question_bank.py:1035-1040, 1338-1385`; `agents/concierge.py:730-739`; `run_live_test.py` docstring.

**Smallest fix.** Make the phase-0 lease cross-process from day one with no database: a lease file per worktree
(`<clone>-worktrees/.leases/<branch-hash>.json` with pid, host, heartbeat), written and checked under the per-clone
file lock the plan already wants in phase 2 (`tech_plan.md:571-574`; bring it forward). The sweep skips any worktree
with a live lease file. Phase 2's `worktree_leases` table becomes a second implementation of the same `LeaseStore`
interface, and the hosted sync consults both. Say plainly in the sync preview that edits made outside the app
(Streamlit, terminal, someone's own CLI) can't be seen.

---

## M4 (high). `RepoHost` and `run_git` are a phase-2 big-bang on the riskiest file; existing test fakes go dead

**Attack.** `_run()` (`question_bank.py:607-627`) runs *both* `git` and `gh`. The plan replaces `gh` with
`RepoHost` "on the server path" in phase 2 (one L item, together with `run_git`, per-user workspaces and the commit
identity: `tech_plan.md:963`) while "terminal mode can keep `gh` until the interface lands" (`:402`). That means
either ~18 call sites in a 2,364-line file branch on mode (two code paths with different JSON shapes:
`gh --json headRefName` vs REST `head.ref`, and different "already exists" retry semantics, `question_bank.py:555-562`),
or a switch-over that changes Streamlit's behaviour too. Meanwhile `run_git` "with a fresh environment per call"
(`HOME` = empty tmp, `GIT_CONFIG_GLOBAL=/dev/null`, `tech_plan.md:411-422`) is described for `_run()` itself, with no
local variant: applied to Streamlit/terminal it removes Michele's credential helper, his `user.name/email`, and gh's
own login (gh finds its token through the user's config dir), so every push and every `gh` call fails.

Tests: 10 tests fake GitHub by monkeypatching `question_bank._run` and matching `args[:3] == ["gh","pr","create"]`
(`tests/test_question_bank.py:263-270, 297-304, 329-336, 886-898, 907-919, 956-963, 995-1002`;
`tests/test_human_edit.py`, 2 more). Once PR creation goes through `RepoHost`, those fakes intercept nothing and the
code under test reaches for the real host. If that host is the REST client, the tests make network calls (nothing in
`conftest.py` blocks httpx; see M8); if it's still `gh`, they fail without a login, so whoever fixes them will be
tempted to mark them xfail.

**Evidence.** `agents/question_bank.py:607-627` (`_run`), `:1152 … 2354` (18 `gh` calls), `:2176-2181` (hard-coded
"Concierge" identity); `tech_plan.md:399-407, 411-430, 963`; the test files above.

**Smallest fix.** Reorder: in **phase 0**, introduce `RepoHost` with one implementation, `GhCliRepoHost`, wrapping
today's exact `gh` commands, and a `GitRunner` with `AmbientGitRunner` (today's environment). Move all 18 call sites
and the 12 tests to `FakeRepoHost` in that change (full suite, it's shared infrastructure). Both are chosen per
`Session` (default: gh + ambient, so Streamlit and the terminal are unchanged). Phase 2 only adds
`GitHubRestRepoHost` + `TokenGitRunner` behind the same seams. Then there is one code path in `question_bank.py`
and the hosted part is a new backing, not a rewrite.

---

## M5 (high). Per-user banks have no path into the agents

**Attack.** In a hosted runner, the Concierge builds its bank enum and opening line by calling module-level
`list_known_banks()` (`agents/concierge.py:256`, `:952`; `agents/concierge_session.py:91`) and resolves every tool's
bank with `resolve_bank()` (`agents/concierge.py:719`; `agents/planned_authoring.py:442, 539, 934, 988`). Those
read the project-root `question_banks.json` or `QUESTION_BANK_ROOT` (`agents/question_banks.py:67-113`). They take
no user. The plan's §2.6 row says "Per-user/workspace bank rows in Postgres", and the Session gains `user_id`,
`provider_keys`, `funding` (`tech_plan.md:471`), but nothing carries the user's bank list or clone paths to the run
thread. With `HOSTED=1` raising, every sitting dies at the Concierge's first line; with M1's fail-open, every user is
offered the operator's banks. The clone-on-first-use step (the per-user `clone/` under `WORKSPACE_ROOT`,
`tech_plan.md:546-556`) also has no owner: `BankBrowser._ensure_fetched` assumes the clone exists
(`app_service.py:397-403`).

**Evidence.** As cited. `ground_single_user.md` B4 asked that "`resolve_bank()` takes a user or workspace" and that
the Concierge's enum be built from that user's list; the tech plan's code-change lists (§2.2, §5.1, phase tables)
do not carry it.

**Smallest fix.** A `BankRegistry` port on `Session` (`list()`, `resolve(name) -> BankInfo`, `ensure_clone(bank)`):
`JsonFileBankRegistry` (today's behaviour, default) and `WorkspaceBankRegistry` (Postgres rows + per-user clone
paths, provisioned on first use). `list_known_banks()`/`resolve_bank()` become one-line delegations to
`current_session().banks`, so no agent call site changes. Put it in phase 0 with the RepoHost seam (M4); tests use a
`FakeBankRegistry`.

---

## M6 (high). Postgres creeps into the shared choke points

**Attack.** The plan adds database writes or checks inside code that Streamlit, the terminal and every test run
through:

- `progress_log.emit()` is "the one place to add the Postgres write" (`tech_plan.md:135`); from phase 1 "every event
  is also written to `run_events`" (`:180-181`).
- Usage ledger hooks per attempt inside `backend.py:865-914` and `openai_backend.py:484-545`, "append … then
  `INSERT`" (`tech_plan.md:793-799, 828`).
- `merge_pr` takes the `bank_locks` row (`tech_sync_addendum.md:464`).
- `RunHost.start` checks `bank_locks` (`:464`), and `InProcessRunHost` is what Streamlit keeps (`tech_plan.md:912`).

Unless each one is a pluggable sink with a no-database default, Streamlit and `run_planned_experiment.py` start
needing a running Postgres (Docker), and the existing suite (`test_backend*.py`, `test_pipeline_runner.py`,
`test_question_bank.py`, `test_app_service.py`) either fails or needs a database fixture. The plan's only guard is
"DB tests marked and skipped when no Postgres" (`:945`), which covers *new* tests, not old tests whose code path
grew a DB call.

**Evidence.** As cited; `agents/progress_log.py:79-86` (emit writes to the session's stream and file, nothing
else today); `tests/conftest.py:95-127` (tests rely on `emit()` being file-only).

**Smallest fix.** One rule in the plan: *no module under `agents/` imports a database driver*. Every durable side
effect is a port on `Session`: `EventSink` (default: the log file), `UsageSink` (default: today's CSVs), `LockProvider`
(default: the file locks of M3). The Postgres implementations live in `server/` and are wired only by the server
entry points. Add a test that imports every `agents.*` module and runs a fake-backend sitting with `psycopg` and
`sqlalchemy` made unimportable (`monkeypatch.setitem(sys.modules, "psycopg", None)`).

---

## M7 (high). The suite silently stops checking the new code

**Attack.** CLAUDE.md: "a test that still passes but checks nothing teaches the wrong thing". Three holes:

1. **DB tests skip when there is no Postgres** (`tech_plan.md:945`). On Michele's machine, without Docker up, the
   claim/lease/heartbeat/NOTIFY logic, `worktree_leases`, `bank_locks`, the sync tables, and the phase-2 "cross-user
   test suite" (user B can't read A's sitting/keys/folders, `:973-975`) all report as skipped, and
   `python tools/affected_tests.py --run` prints green. The repo has no CI today (`checklist.md:899`), and the plan's CI
   (`tech_plan.md:870-871`) doesn't say it provides a Postgres service.
2. **The prompt driver is pty-based** ("Run the child under a pseudo-terminal (`pty` on Linux)", addendum `:234`).
   Python's `pty` module is POSIX-only (it needs `termios`), so the driver's "fake child prints an unknown prompt"
   tests (`:259-262`) can't run on Michele's Windows machine: they'll be skipped there too. **UNVERIFIED** whether a
   Windows-compatible pty library is intended.
3. **`affected_tests.py` follows Python imports only** (`tools/affected_tests.py:14-33`). A change to the display
   projection in `agents/` won't select the React tests that consume it; an Alembic migration (not imported by
   anything) selects nothing; a TypeScript change selects nothing. Contract drift between the Python event shape and
   the TS types will pass locally.

**Evidence.** As cited; `pytest.ini` (only a `slow` marker).

**Smallest fix.** (a) A `db` marker whose skip is *loud*: `conftest.py` prints "N database tests NOT RUN" in the
summary, `affected_tests.py` exits non-zero when it selected `db` tests that were skipped (override flag
`--allow-db-skip`), and CI runs a Postgres service and fails on any `db` skip. The cross-user suite is in CI before
any invited user. (b) Split the driver into a pure state machine (prompt text → answer/abort; runs everywhere, holds
all the logic) and a thin pty transport covered by the `slow` Linux integration test. (c) Generate the TS types from
the FastAPI OpenAPI schema and commit a snapshot; a Python test fails when the schema changes without the snapshot,
and `affected_tests.py` treats `web/` and `alembic/` as dependents of `server/`.

---

## M8 (high). No new conftest rails for the new side effects

**Attack.** Today `tests/conftest.py` makes three things impossible: touching the real bank, writing the real logs,
building a real model client (`:59-185`). The plan adds new ways for a test to reach the outside world and names only
one rail (`FakeRepoHost`, `QUESTION_BANK_ROOT` kept; `tech_plan.md:407`):

- REST clients for GitHub/Forgejo and Moodle are plain `httpx` (`:401`, addendum §5.3). Nothing blocks a real
  request. After M4's swap, an old test whose `_run` fake no longer intercepts reaches `api.github.com`.
- `WORKSPACE_ROOT` from `.env` (`tech_plan.md:546`): a test that builds a workspace without overriding it creates
  clones under Michele's real root, and the sweep tests could delete real folders.
- The ledger's "per-runner local log" (`:828`) is a new file; `no_real_logs` patches only the four CSV paths
  (`conftest.py:147-153`).
- `DATABASE_URL`: a test run on a machine where `.env` points at the phase-1 local Postgres writes into Michele's real
  `runs`/`run_events`/`sync_runs` tables.
- `HOSTED` (M1), the `LocalMasterKey` file, and the egress proxy variables for Moodle.

**Evidence.** As cited; `load_dotenv` is called by six modules (`agents/api_keys.py:41`, `backend.py:653`,
`moodle_export.py:71`, `openai_backend.py:286`, `question_bank.py:102`, `question_banks.py:82`), so anything in `.env`
reaches tests.

**Smallest fix.** Add, in the same change as each new side effect, an autouse rail: `no_network` (an `httpx`
transport that raises unless a test opts in with a `respx`-style mock), `WORKSPACE_ROOT` → `tmp_path`, ledger path →
`tmp_path`, `DATABASE_URL` unset (a `db` fixture creates a throwaway database explicitly), `HOSTED` unset and a
throwaway KEK. List these rails in the plan's phase 0, since the first one (network) is needed the day `RepoHost` lands.

---

## M9 (high). `ref_id` is derived from the path, so it is not stable across the layout change the plan anticipates

**Attack.** Michele decided today that "nothing may depend on today's layouts". The addendum's identity is
`ref_id: opaque, stable: hash(bank_id, root, path)` (`tech_sync_addendum.md:656`). Every path change produces a new id:
the native→gitsync migration (every question moves), a future third layout, the sidecar move, a category move on an
unlinked bank (M8.3 "it just moves"). Everything keyed on it then dangles: `selections.relative_path`
(`tech_plan.md:284`), deep links and bookmarks the browser holds, `run_events` records that point at a question,
`sync_items.item_key`, "continue this question" after an interruption, the "My sittings" list. The Version dropdown
history is already path-keyed and loses history after a move (`list_question_versions` has no `--follow`, noted by
the addendum itself at `:616-617`).

**Evidence.** As cited; `agents/question_bank.py:1239` (`list_question_versions`).

**Smallest fix.** Give each question a stable id that lives with the question, not its path: a UUID in the sidecar
index (`.stack-agents/index.json`: `uuid → current path`, plus past paths), written by `place_new`, updated by
`move`/`rename`/the migration tool in the same commit as the `git mv`. `ref_id = hash(bank_id, uuid)`. Native banks get
the index on first open (a one-off commit, made only when the user saves something, per the no-unasked-writes rule).
`history_paths()` reads past paths from the index, which also fixes `--follow`'s guessing.

---

## M10 (medium). The two RunHosts differ in ways the plan doesn't list; Streamlit is pinned to the in-process one

**Attack.** "Same `AgentRun` code both times" (`tech_plan.md:31`) hides four behaviour differences:

1. **Settings mid-run.** Today the sidebar writes the live `Session.settings` object from the UI thread while the run
   reads it every turn (`ui/settings_sidebar.py:53-80`), and the build-round pause invites "change a setting above
   first" (`agents/planned_authoring.py:686`). `DbRunHost` snapshots settings at claim (`runs.settings_snapshot`,
   `tech_plan.md:279`) and the command set is only `reply|continue|navigate|stop` (`:173, 281`). In phase 2 a settings
   change during a sitting silently does nothing, and the Planner's own `AGENT_SETTINGS_CHANGE` changes the runner's
   copy while the gear shows the saved one.
2. **One stream per tab vs per sitting.** One `Session` (one `EventStream`) spans every sitting in a tab:
   `AgentRun.first_record` is an offset into it and "a new sitting in the same tab starts where the last one ended"
   (`agents/app_service.py:171-181`; `ui/tab_state.py:32-35`; `ui/app.py:86-128`). `DbRunHost` builds a fresh
   `Session` per claimed sitting, so `seq` restarts at 1 and earlier sittings' records aren't in it, while
   `InProcessRunHost` keeps session-wide `seq`. `run_events PK(run_id, seq)` means different things in phase 1 and 2.
3. **Pre-start previews.** In Streamlit a preview *is* a transcript record carrying the XML
   (`BankBrowser.preview_version`, `app_service.py:464-485`), written before any agent starts. In `DbRunHost` there is
   no runner and no Session before Start; the plan moves previews to a `selections` row (`tech_plan.md:209, 284`).
   The editor and preview then load from two different places depending on the host.
4. **Orphans in phase 1.** With `InProcessRunHost` writing `run_events`, a FastAPI restart kills the sitting
   (`:212`) but leaves `runs.state = working` with no lease and no sweeper (leases are phase 2): the UI shows a
   sitting forever "working" whose Stop does nothing.

**Smallest fix.** Add `settings` to the command kinds (applied by the runner to its live object, echoed as an event
that the gear reads). Define `seq` as per sitting in both hosts (`InProcessRunHost` gives each `AgentRun` its own
`EventStream` view starting at 1) and let the Streamlit page keep the per-tab chat by concatenating sittings. Make the
preview a non-transcript `selection` event in both hosts (Streamlit's preview panel reads it too, same change). On
FastAPI startup, mark every `working`/`waiting_for_user` run of the local host `interrupted`. Add a parity test that
runs the same replayed sitting through both hosts and compares the event list.

---

## M11 (medium). The display projection is web-only; Streamlit keeps its own copy

**Attack.** Plan §2.2 item 4 adds "a display projection on the server" (which records become bubbles, which are
hidden or reduced, truncation, stripping `bank_root`/`worktree_path`), re-implementing `ui/chat_panel.py:66-309`. The
phase-0 "move pure logic out of `ui/`" list (`tech_plan.md:922`) does not include `chat_panel`'s display rules, so
Streamlit keeps its own copy and the two drift: exactly what `app_service.py`'s docstring says it exists to prevent
("A second front end could only have copied it, and copies drift", `:7-10`). Separately, the "follow the chat" logic
the plan *does* move (`navigation_sync`) finds a Planner record's bank only by matching `bank_root` against the
configured clone paths (`ui/navigation_sync.py:58-73`). If the projection strips `bank_root` (and persisted
`run_events` don't hold it), the web app's dropdowns can't follow the Planner, and in hosted mode the clone path is
per user anyway.

**Smallest fix.** Move the display rules to `agents/display.py` in phase 0 and make Streamlit's `chat_panel` render
from it in the same change. Stamp every record with `bank_id`/bank name at `emit()` time (via `branch_identity()`), so
`navigation_sync` matches on the name, and strip paths only in the projection, never in the stored record.

---

## M12 (medium). Shared prompts and tool lists, but capabilities now differ per front end

**Attack.** The same Concierge prompt and tools serve Streamlit, the terminal and the web app. The plan makes them
differ per mode without saying how the prompt follows:

- The prompt says "An export prepares a file and points at the import page — it does not put anything into Moodle.
  Don't imply otherwise" and that the project "holds no Moodle credentials" (`agents/concierge.py:171-175, 282-283`).
  In the web app with sync this becomes false; changed globally, it becomes false for Streamlit/terminal (decision
  62: they don't sync).
- `export_to_moodle` writes into the project's `moodle_exports/` folder and returns that *server file path* to the user
  (`agents/moodle_export.py:112-125`; `agents/concierge.py:667-686`). Hosted, the plan changes only the UI's export to a
  download (`tech_plan.md:234`); the agent's tool would still hand a teacher a runner's file path.
- "Full repo admin power" is advertised in the prompt (`agents/concierge.py:177-181`) while hosted v1 removes those
  tools (`tech_plan.md:443-450`); sub-issues are hidden on Forgejo (`:404-406`); the missing-key text changes to "Add
  your key in Settings" (`:474-475`), which Streamlit doesn't have.

CLAUDE.md and the memory say prompts are co-authored with Michele, one line per rule; none of this is scheduled.

**Smallest fix.** A `Capabilities` record on `Session` (moodle_sync, admin_tools, sub_issues, export_kind,
key_help_text) that builds *both* the tool list and the prompt's capability lines from one table. Schedule its
wording as a co-design item in phase 0 (before the first billed API sitting), with snapshot tests for the Streamlit
and hosted variants.

---

## M13 (medium). The live-test harness can only drive the terminal path; `ask_user` would break it

**Attack.** CLAUDE.md: live-tests teach agents. The harness drives `run_live_test.py` through files and greps stdout
for `Concierge:|Planner:|…|  [stack_api]` (`.claude/commands/live-test.md` §3). Nothing in the plan lets it drive the
API, so every runner-only behaviour (command translation, lease, settings snapshot, BYOK key lookup, REST PRs, per-user
clones, fail-closed raises) is only ever exercised by Michele by hand, and the live-test that would catch an agent
regression never runs on the path customers use. Phase 1/2 "one billed live-test through the web app"
(`tech_plan.md:950`) has no tooling.

Second, plan §2.2 item 9 replaces the process-wide `builtins.input` patch with `ask_user()` at five call sites
("medium term", unscheduled). Four harness pieces patch `builtins.input` in a chain: `turn_bridge.install`
(`agents/turn_bridge.py:114`), the cassette input recorder (`agents/input_capture.py:76`), the console settings
commands (`agents/settings_command.py:226`) and `ui_bridge` (`:115`). Switching the call sites without porting them
silently breaks live-tests, `--record` cassettes and `/effort` mid-run, and the existing `.inputs.json` cassettes.

**Smallest fix.** Add `run_live_test.py --via-api URL`: same turn files, same stdout line format (it prints the SSE
events as today's emit lines), so the skill and its Monitor grep work unchanged against the local or staging API. Put
it in phase 0's done criteria. When `ask_user` is scheduled, port the four input layers to an `InputChannel` chain on
the Session in the same change, with a test that replays one recorded `.inputs.json` through it.

---

## M14 (medium). Two usage producers that will disagree

**Attack.** Local runs keep today's CSVs: one row per `generate()` (sums tool rounds and re-asks), never a row for a
call ended by Stop (`RunStopped` is a `BaseException`) and none for a dropped-then-retried first attempt
(`tech_plan.md:793-795` L1-L3; `agents/pipeline_usage_log.py:111-130`). The ledger records one row per attempt
including Stop and retries. Michele reports the cost of every billed run (memory "Always report costs"); the live-test
skill reports a per-agent cost breakdown. The same replayed or live sitting will show a lower total in the
Streamlit/terminal record than in the web app's usage page, and nobody will know which is right.

**Smallest fix.** One producer: fix L1-L3 in `backend.py` by emitting a per-attempt `UsageEvent` object; the CSV
journal and the ledger are two `UsageSink`s fed by it (M6). The CSV gains `attempt`/`outcome` columns at the end
(appended, so readers by position don't shift, as `pipeline_usage_log.py`'s docstring requires).

---

## M15 (medium). Version skew between runners, sync worker and web, on one schema

**Attack.** Runners are deployed "rarely", blue/green, the old one "lives on until its sittings end or hit the idle
limit" (a few hours, decision 12; `tech_plan.md:213, 876-877`). The sync worker redeploys on its own cadence ("Adding a
version = rebuild the image and redeploy the sync worker. Sittings are not touched", addendum `:129-131`). All three
import `agents/` (layout driver, `make_import_safe`, `run_git`, KeyWrapper) and share one Postgres schema. Concretely:
the addendum changes `banks.layout` from an enum to `layout_kind text` + `layout_detected jsonb` (`:584-585`); an old
runner reading `banks.layout` breaks for hours after the migration. When the sidecar-companions switch ships
(decision 56), an old runner writes companions into `top/` while a new sync worker expects `.stack-agents/`, on the
same bank. "Destructive changes in two steps" (`tech_plan.md:878`) is the right words but names neither case.

**Smallest fix.** A `code_version` column on `runs` and `sync_runs`; a worker only claims rows whose
`min_code_version` it meets, and a bank whose rules changed (layout, sidecar) records `rules_version` in its repo
marker (M2) so an older worker refuses to write it. Spell out expand/contract for `banks.layout` (add `layout_kind`,
dual-write, switch readers, drop after the last old runner is gone).

---

## M16 (medium). Gitsync-shaped new banks before the agents stop choosing raw paths

**Attack.** Decision 60 recommends making new banks gitsync-shaped from birth. Today the agents choose
`relative_path` themselves (Concierge/Planner tools; `_nest_new_question_path` nests them folder-per-question for
native only, `question_bank.py:372`), and no code anywhere writes a `gitsync_category.xml` (*Fact*: `grep` finds it
only in exclusion rules, `question_bank.py:262, 288, 1127`). On a gitsync-from-birth bank, whatever path an agent
invents becomes a Moodle category, with unsanitised names (G18 not applied), and the web app's `categories()`, which
reads names from `gitsync_category.xml`, has nothing to show. `place_new(category, name)` is only in layout step 5
(phase 1), and the agents' tool schemas would need a co-designed change to call it. Separately, the planned drift test
greps only `agents/` and `ui/` (addendum `:691-692`), but `bank_tools/check_import_safe.py:71-72` hard-codes
`questions/**` and `top/**` for its no-argument mode, and that is what the sweep and `stackcheck` rely on.

**Smallest fix.** Gate decision 60 on (a) the agents' "new question" tools taking a category plus a name and calling
`place_new` (co-design item), and (b) `place_new` writing the category file when it creates a folder. Extend the
drift test to `bank_tools/` and `tools/`, and make `check_import_safe.py`'s no-argument mode ask the layout driver (or
read the repo marker from M2) for its roots.

---

## What holds up (checked, no finding)

- **Typed commands and the `then` hand-over moving server-side** are safe for Streamlit: `take_queued_navigation()`
  hands a request over once and returns None after (`app_service.py:299-308`), so a Streamlit page that still calls
  it can't double-send.
- **The pre-commit hook in hosted clones** keeps working with a fresh git environment as long as `PATH` keeps `sh`,
  `grep` and `xargs`. It is written with absolute paths to the runner's own checker and Python
  (`agents/bank_hooks.py:72-109`). The sync worker's throwaway clones carry no hook, but the addendum runs the
  import-safe check on exported files itself (§3.2 step 4).
- **`InProcessRunHost` as a thin wrapper** over `AgentRun` + `EventStream` is realistic: `events_after`,
  `wait_for_news` and live thinking already exist (`event_stream.py:133-183`).
- **Citation drift (low):** the plan cites `_run()` at `question_bank.py:633-645` and its argv-in-error line at `:640`;
  at `460e403` `_run` is `:607-627` and the message is `:625`. Harmless, but it shows the file moves under the plan.

## UNVERIFIED in this review

1. That Python's `pty` module can't be used on Windows (standard-library docs say it is POSIX-only; not run here).
2. That `gh` loses its login under the plan's fresh environment on Windows (gh keeps its token under the user's
   config directory; the exact lookup with `HOME`/`APPDATA` removed was not tested).
3. That GitHub's merge of a pre-migration branch would put files back under `questions/` rather than follow the
   rename. It depends on git's rename detection and on what the branch changed; for companions and new files it
   cannot follow, because their old folder no longer exists.
