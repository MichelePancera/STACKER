# Adversarial review: complexity and operability

Written 2026-10-03. Lens: **can Michele (who reads code but doesn't write it) and Claude Code keep this running?**
The plan was attacked on four things: how many moving parts there are, what wakes someone at 3am, the upgrade
treadmills, and the failures nobody would notice.

**Read:** `tech_plan.md`, `tech_sync_addendum.md`, `ui_synthesis.md` (structure and screens), `ui_sync_addendum.md`
§0-3, `checklist.md` §1, §2.11-2.15 and §3.6, `research_hosting.md` §0-2, `research_gitsync.md` (header and §1),
the gitsync sources in `gitsync_src/` (`classes/cli_helper.php`, `classes/export_trait.php`,
`classes/curl_request.php`, `version.php`), and these repo files at master `460e403`: `requirements.txt`,
`stack-api/docker-compose.yml`, `agents/replay_backend.py:1-30`, `PROJECT_LOG.md:25-137`, and the commit history.
Nothing was changed in the repo. No pipeline was run and no paid call was made.

**Labels.** *Fact* = read in a file (`file:line`). *ESTIMATE* = my own arithmetic or judgement. **UNVERIFIED** = not
checked. Severity uses the brief's scale: critical / high / medium / low.

---

## 0. Verdict in ten lines

1. **What the plan gets right.** Each piece, taken alone, is careful: it fails closed, it is honest about what is
   UNVERIFIED, it puts recovery on the branch, and it keeps tests free of Docker. The problem is the **sum**.
2. **By phase 3 the plan runs about 12 kinds of service.** Counted with the staging copy and the test Moodles, that
   becomes about 16. On top: about 15 outside accounts, 15-20 secrets, about 25 jobs that run on a schedule, 6-7
   separate lease and lock schemes, about 40 tables, and 62 decisions for Michele (§1).
   - That fits a small team with someone on call.
   - It does not fit one operator who doesn't write code, selling to teachers in every time zone.
3. **Three things in the plan would leak or corrupt data, and nobody would notice:**
   - The weekly restore drill moves production data **and the production key-encryption key** to staging. The same
     notes say staging never holds real keys (F3).
   - gitsync throws away git's error codes. With the sync worker's stripped-down environment, its first commit can
     fail without a word, and the next "send" then makes a new Moodle version of **every** question in a live course
     (F7).
   - The tests for Postgres-backed code (user isolation, leases, the usage ledger) are skipped when Docker is down,
     and the suite still shows green (F9).
4. **There is no plan for how Michele and Claude Code reach production.** By design, logs hold no content and there
   is no "view as this user" screen. So an incident can't be debugged, or gets debugged from a root shell that holds
   every user's decryption key (F4).
5. **The Moodle sync adds a lock-step upgrade treadmill**, per Moodle site and per gitsync version. It also adds a
   second implementation of gitsync's rules that must track every gitsync release, and an egress IP that becomes a
   promise to every customer's Moodle admin (F6, F8).
6. **Proposed minimum viable hosted system (MVHS) for invited users** (§3): one VM, managed Postgres, one FastAPI
   process with in-process sittings, the STACK-API, plus the sync worker and egress proxy only once a real admin has
   said yes.
   - About 6 containers, about 8 accounts, about 8 secrets, about 8 scheduled jobs.
   - Everything else waits for a named trigger.
7. **The roadmap sizes are plausible item by item, but the totals aren't credible.** About 82-121 sizes sessions are
   counted. Left uncounted: 129 checklist items "before the first paying customer", the ongoing operations load,
   accessibility work across 27 screens, and the outside waits (lawyer, Moodle admins, gitsync upstream) (F16).

---

## 1. The moving-parts count (as planned, phase 3, hosted)

| Kind | Count | Items (source) |
|---|---|---|
| Services/containers in production | ~12 kinds | reverse proxy (Caddy/kamal-proxy); FastAPI web + preview routes; runners 1-4; stackapi 1-2; goemaxima 1..N; Postgres 18 + pgvector + pgBackRest (`tech_plan.md:41-42, 79-89`); sync worker(s) with N gitsync checkouts; egress proxy (`tech_sync_addendum.md:33-45, 423-435`); ClamAV `clamd` (`tech_plan.md:637-638`); sandboxed ingestion worker (Docling/PyTorch image, `:646-649`); embedding service (TEI, if self-hosted, `:676`); background-job runner (`:327-330`) |
| Extra on staging | +2-4 | the whole stack again, plus a **test Moodle on 4.5 and on 5.x** (each a web server + DB) with gitsync + importasversion (`tech_sync_addendum.md:851-852`) |
| Images we build or pin | ~12 | our api/runner image, frontend bundle, `sa-sync-worker` (N gitsync versions), ingestion worker; pinned: stackapi, goemaxima, postgres(+pgvector), caddy/kamal-proxy, clamav, TEI, Smokescreen, moodle-docker |
| Outside accounts | ~15 | VM provider; a second provider for backups; uploads bucket; managed Postgres (phase 3); KMS (phase 3); Sentry; uptime/heartbeat + status page; DNS registrar for **two** domains (app + a separate preview domain, `tech_plan.md:722`); GitHub (App ×2 prod/staging, Actions, GHCR); one OAuth client per Forgejo instance; SMTP; password manager; floating IPv4; MoR (phase 4); provider org accounts (metered) |
| Secrets to rotate | 15-20 | GitHub App private key ×2, client secret ×2, webhook secret, session-signing key, key-encryption key (KEK), DB role passwords, backup passphrase ("cannot be changed", `checklist.md:750`), storage keys ×2-3, SMTP, Sentry DSN, KMS creds, Forgejo client secrets, deploy SSH key (SEC-2, `checklist.md:904-908`) |
| Scheduled/background jobs | ~25 | WAL archiving; weekly full / daily differential backups; nightly `pg_dump`; weekly restore drill; quarterly rebuild; run-lease sweeper; worktree sweep; clone eviction (14/60 days); idle-sitting stopper; `bank_locks` sweeper; sync leases; key re-wrap; daily usage rollups; reconciliation; local usage-log replayer; GitHub installations re-check; token refresh; gitsync version re-probe; weekly gitsync release check; monthly price re-check; weekly base-image rebuild; `freshclam`; TLS renewal; security.txt expiry; erase jobs + tombstone replay |
| Lease/lock mechanisms written by hand | 6-7 | `runs` lease (`tech_plan.md:183`); `worktree_leases` (`:285`); per-clone thread lock + `flock` (`:571-573`); `bank_locks` (`tech_sync_addendum.md:462`); `sync_runs` lease (`:158-159`); `ingest_jobs`/`background_jobs`; git's own lock files |
| Interfaces with ≥2 implementations | 8 | `RunHost`, `RepoHost`, `ModelAccess`, `KeyWrapper`, `BlobStore`, `BankLayoutDriver`, the embedding interface, the gitsync prompt driver (one fixture set per version) |
| Tables | ~40 | `tech_plan.md` §3 (34) + `tech_sync_addendum.md` §9 (6); row-level security on 4 |
| Screens / flows | 27 / 13 | S1-S18 (`ui_synthesis.md:384-1094`) + M1-M9 (`ui_sync_addendum.md:180-866`) |
| Decisions for Michele | 62 | `tech_plan.md` §12 (1-46) + `tech_sync_addendum.md` §15 (47-62) |
| User interfaces kept working | 2, forever | Streamlit "never breaks" and "stays as the dev tool" (`tech_plan.md:910-916, 989`) |

For scale (*Fact*): the whole repo has 175 commits since 2026-07-01 (`git log --oneline | wc -l`). It has no CI and
no `.github/` folder, and `requirements.txt` floats every dependency except the two AI SDKs (`requirements.txt:9,15`).
The plan starts its operations from zero.

---

## 2. Findings

### F1. critical: the hosted system as planned is more than one operator who doesn't write code can run

- **Attack.** It is month 2 of phase 3, 02:40 CET, and a teacher in Chile is mid-sitting. A WAL-archive failure,
  from the backup provider rotating a key, has been filling `pg_wal/` since the evening. Postgres hits a PANIC
  shutdown when the disk fills (`checklist.md:771-772`). Then, all at once:
  - the runners lose their leases;
  - the sweeper that would mark sittings `interrupted` runs inside the runners (F10);
  - `bank_locks` stay held;
  - ClamAV and the ingestion worker crash-loop on reconnect;
  - the uptime monitor e-mails Michele, who is asleep.

  By morning the in-flight sittings are gone and three teachers have written in. Michele asks Claude Code to fix it.
  Claude Code now has to work out pgBackRest, WAL, a full volume, a Docker restart order and lease state, on a
  production box, with no runbook for that combination. Each part is documented somewhere in about 5,000 lines of
  notes. No single page says what to do.
- **Evidence.** The count in §1. Alerts go "all to Michele's e-mail" (`tech_plan.md:885`), with "nobody on call at
  night" (`:901`) and "one operator" (`checklist.md:105-106`), while the product is sold worldwide (brief).
- **Fix (smallest).** Make §3's MVHS the definition of "hosted, phase 2". Give every other component a **written
  trigger** that must fire before it is built: uploads, ClamAV, the ingestion worker, embeddings, KMS, separate
  runners, Forgejo, teams, metering, bubblewrap and the second web process. Add one rule to the plan: *a component
  that needs a human to recover goes in only with a one-page runbook that Claude Code has rehearsed on a throwaway
  VM.*

### F2. high: Postgres self-run in phase 2, then migrated to a managed service in phase 3

- **Attack.** In phase 2 Michele and Claude Code run Postgres 18 in a container with pgBackRest, WAL archiving to
  another provider, an encrypted repository whose passphrase "cannot be changed", a nightly dump, and a home-made
  weekly restore drill (`tech_plan.md:896-901`; `checklist.md:744-772`). In phase 3, once billing data exists, they
  migrate the live database across providers to OVHcloud or Scaleway (`tech_plan.md:862`).
  - That is two database regimes, two sets of runbooks, and one cutover with downtime and a risk of losing data.
  - It all happens just when the data starts to matter (keys, ledger).
  - A cutover gone wrong (a sequence or role missing, row-level-security policies owned by the wrong role, the
    `pgvector` extension version) is exactly the expert database work Claude Code would be doing in production with
    no safety net.
- **Evidence.** `tech_plan.md:41-42` ("Managed Postgres once billing data exists"), `:862`, `:1041` (decision 21).
  `research_hosting.md:84-91` documents managed PITR at OVHcloud (Discovery from about $64/month, 48 h) and managed
  Postgres at Scaleway (from about €11/month, logical backups; PITR not documented).
- **Fix.** Use managed Postgres from the **first hosted day**, and delete pgBackRest, WAL tuning, the self-run part of
  BAK-2/3/9 and the cutover from the plan.
  - For invited users, a one-day recovery point (Scaleway's daily logical backups) is acceptable, provided the terms
    say so.
  - Move to a plan with PITR when paying users arrive. That move is a plan change within one provider, not a
    migration.
  - The restore drill becomes "restore the latest backup into a new instance through the provider's API, check, then
    delete it": a 30-line script, not a system.
  - Costs about €10-60/month more (ESTIMATE). That is cheaper than one lost weekend.

### F3. high: the weekly restore drill puts production data and the production KEK on staging

- **Attack.** The drill runs "on staging", "restores the latest production backup … decrypts one test key"
  (`research_hosting.md:175`; `tech_plan.md:899-900`). To decrypt, staging needs the **production KEK** and read
  access to the production backups. The same notes promise that staging has "never real customer keys"
  (`research_hosting.md:142`; `tech_plan.md:879`).
  - The result: every week, the second, less-watched VM holds a full copy of every user's encrypted keys, Moodle
    tokens and GitHub refresh tokens, **plus** the key that unlocks them.
  - Staging runs throwaway branches, test Moodles and experiments, which makes it the softer target.
  - A compromise of staging becomes "every customer's API keys and Moodle tokens". The Moodle tokens can delete
    questions in schools' Moodles (`tech_sync_addendum.md:345-349`).
- **Evidence.** The contradiction above. `checklist.md:766` notices half of it ("protected like production") but not
  the KEK.
- **Fix.**
  - Run the drill **in the production provider account, on a throwaway instance the drill creates and destroys**. With
    F2's managed Postgres, that is a restore into a temporary instance.
  - Decrypt the test key with the KEK there, and destroy the instance in `finally:`.
  - Staging never holds the production KEK or backup credentials. Write that as an invariant and test it: the staging
    `.env` must not contain the production KEK's fingerprint.

### F4. high: no plan for how Michele and Claude Code operate production, so incidents can't be debugged or get debugged dangerously

- **Attack.** A teacher reports "my sync said 'stopped' and now Moodle has two copies". The logs hold "ids and metadata
  only" (`tech_plan.md:891`), content is never logged (`checklist.md:803-809`), and there is no "view as user" screen
  (`checklist.md:918-920`, SEC-5). So Claude Code has two options.
  - **Read rows in production.** That means a shell as the deploy user, who can read the single `.env` holding the
    KEK, the GitHub App private key and the DB owner password (`tech_plan.md:882-883`).
    - One `cat .env`, or one traceback echoed into the chat, and every user's secret sits in a Claude Code transcript
      on Michele's laptop.
    - One wrong `psql` command (an `UPDATE` without `WHERE`, an `alembic downgrade`) runs against live data. Michele
      approves the permission prompt because he can't judge it.
  - **Guess.**
- **Evidence.** The plan names Sentry, logs and the restore drill. It names no operator tooling, no read-only
  database role for diagnosis, and no support bundle. The memory rule "ask before running the agent" covers billed
  calls, not production shells.
- **Fix.**
  1. An `ops/` folder of a few scripts that Claude Code may run on production, allow-listed in `settings.json`:
     `status`, `logs <run_id>`, `sitting <run_id>` (state, events **without** data), `sync <id>` (state +
     `cli_output_redacted`), `drain`, `deploy`, `migrate`, `restore-drill`. Nothing else without Michele typing it.
  2. A **read-only database role** for those scripts. The app's role and the owner role are never in an interactive
     shell.
  3. The KEK readable only by the app container's user (a Docker secret), never in the deploy user's environment.
  4. A **"Send this sitting to support"** button. With the teacher's tick, it exports the redacted events, the
     cassette of model replies (`agents/replay_backend.py:20-30` already records and replays them) and the sync
     transcript. Debugging then happens **locally**, by replaying it. That is where Claude Code is strong, and it
     stays inside SEC-5's consent rule.

### F5. high: three code versions run against one schema, with no migration discipline beyond "two steps"

- **Attack.** The plan deploys the web tier "freely" but drains runners "at night CET", where the old runner "lives on
  until its sittings end or hit the idle limit" (`tech_plan.md:213, 874-877`). The idle limit is "a few hours (e.g. 4)"
  (`:1032`). Migrations run "before new processes start" (`:878`). The sync worker is redeployed for every new gitsync
  version (`tech_sync_addendum.md:129-131`), and the ingestion worker ships its own image (`tech_plan.md:648`).
  - So for hours at a time, **old runner code, new web code and a third sync-worker build all share one schema**.
  - Example: Claude Code adds `NOT NULL` to `usage_event.question_ref`, or renames `runs.prompt_kind`. The old
    runners' inserts fail. The usage ledger "fails closed" in metered mode (`tech_plan.md:230, 790`), so every
    in-flight metered sitting stops. In BYOK mode the failure is only "logged and alerted".
  - Expand/contract migrations are an expert discipline. Getting them wrong costs data or sittings, and nothing in
    the plan checks it.
- **Evidence.** `tech_plan.md:878` ("destructive changes in two steps") is the only rule given.
- **Fix.**
  - Write the rule down: *every migration must work with the previous release's code. Additive only. Remove a column
    one release after the code stops using it.*
  - Add a CI job that runs the previous release's DB-backed tests against the new schema.
  - Each process records its schema version at start, and a runner refuses to claim work when the schema is newer
    than any version it knows.
  - In the MVHS (§3) there is one process, so every deploy is a drained restart and the problem mostly goes away until
    the runners are split out.

### F6. high: Moodle sync puts a lock-step treadmill and a second implementation of gitsync on one person

- **Attack.** A school upgrades gitsync on a Tuesday. Its teachers see "We support up to 2026090200" and sync stops
  (`tech_sync_addendum.md:139-142`). To bring it back, Michele and Claude Code must, each time:
  1. add a checkout to the image;
  2. check that it runs under PHP 8.3 (`:126-128`);
  3. **re-record the prompt fixtures**, because the driver matches English CLI text and aborts on anything it
     doesn't recognise (`:239-247`);
  4. check that our **Python copy of gitsync's classification rules** (the "to Moodle" preview, `:289-315`) still
     matches;
  5. run the slow test against **two** test Moodles on staging (`:851-852`);
  6. rebuild and redeploy.

  Every miss shows up as a `preview_mismatch` alert in Michele's inbox (`:311-313, 854`). Meanwhile gitsync is BETA,
  has 8 stars, and has had four releases in 16 months (`research_gitsync.md:8`). Each release can change prompt text
  or manifest semantics, and the CLI exits 0 even on abort (`gitsync_src/classes/cli_helper.php:825-827`, verified).
  With more customers, the support matrix becomes gitsync version × Moodle 4.1-5.2 × PHP. There is no budget for it
  in the roadmap.
- **Evidence.** `tech_sync_addendum.md:965-967` names this burden itself ("an operations burden on Michele").
  `research_gitsync.md:171` already judged a reimplementation "higher maintenance". The computed preview **is** a
  partial reimplementation.
- **Fix.**
  - Support **one gitsync version (the latest tag) plus the one before it**, no more (tighten decision 51).
  - Make the upstream PRs (non-interactive mode, `--dry-run`, `--json`, non-zero exit codes) a **precondition** for
    widening support. Michele raises them with the STACK team now (decision 58), not "until they ship".
  - Give the work its own roadmap line: "per gitsync release: about 1 session".
  - Keep the test Moodle on Michele's own machine, not as a permanent staging service.

### F7. high: gitsync throws away git's error codes, and the worker's stripped environment makes its first commit fail without a word

- **Attack.** The worker's child environment "starts empty, plus `PATH`, `LANG`, `HOME=/run/sync/<run_id>/home` and
  the proxy variables" (`tech_sync_addendum.md:153`). That means no `user.name`/`user.email` and no
  `GIT_AUTHOR_*`/`GIT_COMMITTER_*`. In a container, git then usually fails to work out an identity
  (**UNVERIFIED** for our image; standard git behaviour). Here is what follows.
  1. `createrepo` runs `exec("git add --all"); exec('git commit -m "Initial Commit …"')` and **ignores both results**
     (`gitsync_src/classes/cli_helper.php:673-674`, verified).
  2. It then sets `currentcommit`/`moodlecommit` only `if ($commithash)` (`:676-680`). With no commit, both stay unset
     and the manifest is written anyway (`:683`).
  3. Our worker commits the bookkeeping. The next "to Moodle" sees `currentcommit ≠ moodlecommit` on **every** file
     and makes a new version of every question in a live course. Quizzes set to "Always latest" change for students
     (`tech_sync_addendum.md:267-271`).
  4. The preview labels identical-content new versions as harmless noise ("No real change; gitsync will still save a
     new version", `:304`). The drift check compares the preview with the outcome, and both agree. So nothing fires.

  Two more traps of the same kind:
  - git's "dubious ownership" refusal, if the cached sync clone is owned by another container's user.
  - The addendum contradicts itself about where the sync clone lives: on tmpfs per run (`:144-151`) or cached under the
    user's workspace (`:481-483`). The cached version would make the sync worker share a volume, and its owners, with
    the runners.
- **Evidence.** The gitsync lines above. Other `exec()` calls with unchecked results: `cli_helper.php:647, 747,
  789-791`, `create_repo.php:420`.
- **Fix.**
  - Put `GIT_AUTHOR_*`/`GIT_COMMITTER_*` into the child environment (the same as `tech_plan.md:422`).
  - Add a **pre-flight check**: in the sync clone, `git status` and `git var GIT_COMMITTER_IDENT` must succeed.
  - Add a **post-run check**: every manifest entry has a non-empty `currentcommit` and `moodlecommit`. Otherwise the
    run fails and nothing is committed.
  - Block a send where more than 20% of items are "no real change" (ESTIMATE threshold) until the teacher confirms it
    with that count spelled out.
  - Choose one clone location: per run on tmpfs, re-cloned each time (banks are 2-9 MB, `tech_plan.md:562`).
  - Each fix ships with its regression test (CLAUDE.md).

### F8. high: the fixed egress IP becomes a promise to every customer's Moodle admin, and the plan expects to move hosts

- **Attack.** Decision 50 asks admins to IP-restrict each teacher's token to "our egress IP" (`tech_sync_addendum.md:
  363-366, 448-450`). Then one of the following happens:
  - Hetzner turns out not to be orderable (`research_hosting.md:9`);
  - the VM is rebuilt during a quarterly drill (`tech_plan.md:900`);
  - phase 3 moves things around.

  The IP changes, and **every** IP-restricted token in every school stops working at once. Moodle just answers
  "invalid token" or an access error. The fix needs each school's admin to re-issue tokens, and some admins will not
  install the plugin at all (`tech_sync_addendum.md:374-376`). No alert says "the egress IP changed".
- **Evidence.** The floating IP is priced (UNVERIFIED) but never tied to a lifetime or to a provider move. Decision 16
  keeps the provider choice open.
- **Fix.**
  - Put the egress proxy on **its own small host with a reserved IP that is never released**, separate from the app
    VM's lifecycle.
  - Publish "this address changes only with 90 days' notice".
  - Make the proxy check at start-up that its public address equals the published one, and refuse to run (with an
    alert) if not.
  - Write the IP into the admin one-pager **with a date**.
  - Plan for two published IPs from the start, so a move is a rollover rather than a cliff.

### F9. high: the most dangerous tests are skipped silently whenever Docker is down

- **Attack.** The plan keeps "tests need no Docker" by marking DB tests and **skipping** them when no Postgres is
  running (`tech_plan.md:945`; UNVERIFIED item 8, `:1146`). Those tests cover user isolation (row-level security),
  `worktree_leases`, `bank_locks`, the usage ledger's idempotency, and the cross-user suite (`:973-975`).
  - Michele's daily gate is `python tools/affected_tests.py --run` (CLAUDE.md).
  - Docker on his machine is sometimes down: "Not re-run live: Docker was down" (*Fact*, `PROJECT_LOG.md:48`, today).
  - So a change that breaks tenant isolation can pass the local gate green, get committed, and reach production.
  - The repo has no CI today (*Fact*: no `.github/`).
- **Fix.**
  - Skipped DB tests print a loud banner and **make the run fail** when `REQUIRE_DB=1`. CI always sets it, and so does
    `affected_tests.py` whenever the diff touches a DB-backed module.
  - Alternatively, use an in-process Postgres for tests, so no Docker is needed at all (which library: UNVERIFIED).

### F10. medium: the watchers run inside the processes they watch, and six lease schemes are each written by hand

- **Attack.** Background jobs, including the sweeps, rollups and restore-drill heartbeat, are "driven by the runners"
  (`tech_plan.md:327-330`), and the lease sweeper is what marks a dead runner's sittings `interrupted` (`:213`). Now
  suppose the only runner crash-loops (an OOM, a bad deploy). Nothing then:
  - expires the leases;
  - frees `bank_locks` (its sweeper, `tech_sync_addendum.md:462`, is not placed anywhere);
  - runs the worktree sweep;
  - pings the heartbeat.

  Teachers see "Ana is working on U07.03" forever. Separately, the runs, worktree, bank, sync and ingest leases each
  get their own claim, heartbeat and expiry code. That is five chances for the classic double-claim or stuck-lock bug.
- **Fix.**
  - Run **one maintenance loop** in a process that is not a runner: the web process, or a tiny cron container. It
    pings its own heartbeat to the uptime monitor.
  - Use **one** lease table and one library (Procrastinate, or a 100-line module with its own tests) for every claim.
    Each new kind of lease is then a row type, not new code.

### F11. medium: separate runner processes are built for three to five invited users

- **Attack.** Phase 2 builds `DbRunHost`: runner processes, `SELECT … SKIP LOCKED` claims, leases, heartbeats,
  NOTIFY, the UNLOGGED `run_live` table, `run_commands`, and SIGTERM handling (`tech_plan.md:965`, size L, 5-10
  sessions). Yet the same plan keeps **one web process through phase 2** for the preview limits (`:753-755`). The
  runners buy zero-downtime deploys of the web tier, for 3-5 invited users who could simply be told "updates at 22:00
  CET". Every part listed above is a new way for things to fail (F1, F5, F10).
- **Fix.** Ship phase 2 on `InProcessRunHost`. Deploys drain first: refuse new sittings, wait for the rest or for the
  idle limit, then restart. "Continue this question" covers the rest. Keep the `RunHost` interface, and build
  `DbRunHost` when a trigger fires: a second machine, more than about 20 concurrent sittings (ESTIMATE), or deploy
  pain that has actually been measured. This saves about 5-10 sessions in phase 2.

### F12. medium: the strict sync lock lets one colleague's idle draft block a whole team bank for hours

- **Attack.** "No sync while any `worktree_leases` row for that bank has a live heartbeat", and "no sitting starts on a
  bank while it syncs" (`tech_sync_addendum.md:463-464`, decision 53). A sitting waiting for a reply keeps its lease
  for up to the idle limit, about 4 h (`tech_plan.md:1032`). So Ana leaves a draft open at lunch, and nobody in the
  workspace can send to Moodle until mid-afternoon. They write to Michele.
  - The strictness buys nothing. The sync uses its **own** clone of `main`, "so a sync never touches anybody's draft"
    (`tech_sync_addendum.md:482-483`).
  - A sitting reaches `main` only through a merge, and merges already take `bank_locks` (`:464`).
- **Fix.** Take decision 53's alternative: lock only **merges to `main` against syncs**. Delete the coupling between
  `worktree_leases` and syncs, and the "waiting for the Moodle sync" state for sittings. That is less code, fewer
  support tickets, and the same safety.

### F13. medium: the planned VMs can't hold the components added later, and the uploads stack is the heaviest operating cost for an unmeasured feature

- **Attack, memory.**
  - Staging is a CX23 (2 vCPU / 4 GB, `research_hosting.md:62`). The addendum puts a test Moodle on it, on 4.5 **and**
    5.x, at "2-4 GB RAM extra" (`tech_sync_addendum.md:851-852`), on top of a full copy of the stack.
  - Production is a CX33 (8 GB, `tech_plan.md:861`). Phase 3 adds ClamAV, "~3-4 GB RAM, the biggest item in this stack"
    (`:637-638`), plus a PyTorch ingestion worker (`:648`), alongside Postgres, goemaxima, runners and the sync worker.
    Yet "compute stays on VMs" without re-sizing (`:862`).
  - Without per-container memory limits, the kernel's OOM killer chooses its victim at random, and it is often
    Postgres or `clamd`.
- **Attack, uploads.** Uploads (D9) bring a large set of parts: a `BlobStore`, quarantine, ClamAV, a sandboxed parser
  worker, Docling + PyTorch, TEI embeddings, RLS on four tables, erasure across six places, and a DSA notice route
  (`tech_plan.md:620-691`; `checklist.md:88-90`). The project's own measurement of the retired RAG found 20 real
  fetches, of which 4 were a genuine search (memory `project_rag_findings.md`). Nobody has shown the value yet.
- **Fix.**
  - Re-size each phase in the plan.
  - Set `mem_limit` on every container.
  - Keep the test Moodle local.
  - Uploads v1 is **per user only** (originals never served to anyone else, so ClamAV isn't needed yet), with formats
    parsed in-process by pypdf (PDF, .tex, .md, .txt) and keyword search.
  - Defer ClamAV to team-shared files, and embeddings and Docling until the retrieval evaluation shows a gap. That
    cuts about half of phase 3's L-XL uploads line (ESTIMATE).

### F14. medium: the sync worker's network isolation "fails closed" only if one Compose setting is right, and nothing checks it

- **Attack.** The plan relies on the worker's Docker network having "no other route out", so that "a library that
  ignores the proxy variable fails closed" (`tech_sync_addendum.md:434-435`). In Compose that means `internal: true`
  on the worker's network, with the proxy attached to two networks.
  - One edit by Claude Code that drops `internal: true` (to "fix" a failing `composer install`, say) quietly turns the
    guarantee into "fails open".
  - PHP's libcurl honouring `https_proxy` is itself UNVERIFIED (`:433`).
  - The planned SSRF test suite tests the proxy's own rules (`:913-914`), not the bypass.
- **Fix.** Add a **deploy-time smoke check** in the deploy script. From inside the sync-worker container:
  - a direct TCP connection to a public IP must fail;
  - a connection through the proxy to `169.254.169.254` must be refused.

  The deploy aborts otherwise. That is two lines of shell, and it runs on every deploy.

### F15. medium: 62 decisions, most of them technical, for an owner who asked for fewer confirmation loops

- **Attack.** Michele faces 62 numbered decisions (`tech_plan.md:1008-1076`; `tech_sync_addendum.md:930-949`). They
  include line endings (#19), the MathJax version (#4), Sentry vs GlitchTip (#20), session length (#18) and supported
  gitsync versions (#51). Each one he defers blocks a phase. Each one he answers without the background becomes a
  "Michele decided" that nobody revisits. This runs against his memory rules: "reduce confirmation loops" and "pause
  when tired".
- **Fix.** Split the list in two.
  - **About 12 product, legal or money decisions** only he can make: #7, 10, 13, 22, 33-36, 40-41, 49, 61.
  - **About 50 technical defaults**, adopted unless he objects within a week, listed on one page with the REC
    pre-filled.

### F16. high: the roadmap's per-item sizes are plausible, but the totals leave out most of the work

- **The plan's own sums** (sizes as stated):

  | Phase | Count |
  |---|---|
  | 0 | 7-10, plus layout 3-4 |
  | Spike S1 | 2-3 |
  | 1 | 12-18, plus sync 6-9 |
  | 2 | 16-24, plus sync 3-5, plus 3 spikes |
  | 3 | 22-32, plus sync 4-7 |
  | 4 | 4-6 |
  | **Total** | **about 82-121 sessions** |

- **Left out:**
  1. **129 checklist items "before the first paying customer"** (counted: `checklist.md` §2). Many are code:
     - the deletion job and the data-export ZIP (DEL-1, DEL-5, DEL-6);
     - six kill switches, each practised on staging (INC-2);
     - CI with lockfiles, Dependabot or Renovate, and `pip-audit` (SEC-1);
     - the canary test (MON-9);
     - security.txt and a status page;
     - "Report a problem" (SUP-1);
     - the AI Act's machine-readable marking (§1 item 7);
     - the DSA report route;
     - **WCAG 2.2 AA across 27 screens**, including streaming chat and a PRT tree (A11Y-2..9).

     ESTIMATE: 20-40 sessions.
  2. **Ongoing operations from the first hosted day:** dependency PRs, image rebuilds, alerts, gitsync releases (F6),
     STACK image upgrades, new models' prices. ESTIMATE: 0.5-1 session a week, so 15-50 sessions over the build.
  3. **Branches where a spike fails.** For example, `ghu_` tokens turn out not to work for `git push`
     (`tech_plan.md:362-366`); there is no plan B for "Hetzner not orderable" beyond a name.
  4. **Phase 1's frontend.** 27 screens, 13 flows, a design system, a PRT editor, a sandboxed preview, Ctrl+K and a
     "driver tab" with "Take over", all at 12-18 sessions. It also has to meet Michele's "mockup first, every state
     designed" bar (memory). That is the most optimistic line. For comparison, today's Streamlit page reached 3,395
     lines over months (`PROJECT_LOG.md:112`).
  5. **Two front ends kept working for good** (`tech_plan.md:910-916`). Every service change is tested twice.
  6. **Outside waits:** the lawyer, an accountant, real Moodle admins agreeing to gitsync, and upstream gitsync.
- **Credible total (ESTIMATE): 140-230 sessions.** Velocity from the log: 4-12 commits on active days, with
  multi-week gaps. At about 3-5 sessions a week, that is roughly **9-15 months** to "customer-ready", not the
  impression the phase table gives.
- **Fix.**
  - Add a phase line "pre-customer checklist (code items)" with its size, and an "operations, ongoing" line per week.
  - Mark phase 1 as XL.
  - Freeze Streamlit at today's features: new features (sync, uploads, teams) are web-only, and the "Streamlit never
    breaks" gate covers only what it already does.
  - Re-plan after phase 0, using the measured speed.

### F17. medium: the upgrade treadmills have no owner, no schedule and no budget, and one of them fails without a word

| Treadmill | Cadence (ESTIMATE unless cited) | What breaks without a word |
|---|---|---|
| STACK-API images (stackapi, goemaxima) | the plan already wants an upgrade (decision 5; images `2026042200-latest`, *Fact* `stack-api/docker-compose.yml:3,15`) | Teachers' Moodles run many STACK versions, but our preview and validation run one. After an upgrade, a question that passes with us may fail on an older site, or the other way round. The STACK-JS files are copied "out of the pinned image at build time" (`tech_plan.md:711-713`), so every bump also changes the frontend's assets |
| gitsync per site | per release (F6) | sync unavailable, or the driver aborts |
| Moodle on the test Moodles | about every 2 months (security releases; UNVERIFIED cadence) | the slow test passes against an outdated Moodle |
| AI SDKs | *Fact*: pinned at `anthropic==0.112.0`, `openai==2.38.0`, while 1.11 / 3.23 were already out (`requirements.txt:1-14`) | new models or features need a major-version jump, and each bump needs a billed check call per backend |
| Python web stack | FastAPI, plus a `starlette>=1.6` we pin ourselves (`tech_plan.md:741`), SQLAlchemy, psycopg, Alembic | the body-size limit disappears if the pin is dropped |
| Node/React/TS toolchain | weekly `npm audit` noise | the build breaks on a transitive major; Michele can't read TS |
| Postgres 18 + pgvector + pgBackRest | yearly major (self-run only; F2 removes it) | — |
| ClamAV signatures, Docling/PyTorch, TEI | daily / monthly | scanning silently stale |
| MathJax 2.7.9 (self-hosted, end-of-line) | frozen | an a11y gap (A11Y-10) |
| OS, Docker, git security releases | monthly | "keep server git above the July 2025 fixes" (`tech_plan.md:430`) has no reminder |
| Model price table | monthly reminder (`tech_plan.md:832`) | a wrong ledger (already happened: decision 6) |

- **Fix.**
  - Keep **one `UPGRADES.md` table** (component, pinned version, how to test, last done), checked monthly by a
    scheduled Claude Code routine that opens one PR.
  - Group Dependabot or Renovate updates into one monthly batch.
  - Show the STACK version on the preview ("Checked with STACK 4.12"), and let the link wizard warn when the teacher's
    Moodle runs an older STACK (if it can be read: UNVERIFIED).
  - Keep the frontend's dependency list short on purpose: no state library, no UI-kit framework (an ESTIMATE that this
    is enough for 27 screens).

---

## 3. Minimum viable hosted system (MVHS) for invited users

| Keep (phase 2) | Why it stays |
|---|---|
| 1 VM, Docker Compose: Caddy, **one** FastAPI process with `InProcessRunHost`, stackapi + goemaxima (internal only, memory limits) | the product |
| **Managed Postgres** (provider backups; drill = restore into a temporary instance) | removes pgBackRest, WAL and the phase-3 migration (F2, F3) |
| GitHub App login, `RepoHost` (GitHub only), `run_git` fresh environment, per-user folders, one-provider-at-a-time BYOK with `LocalMasterKey` | the security core: fail closed, keys never logged |
| Usage ledger rows (BYOK, charges 0) | cheap, and it keeps metering a switch |
| Preview proxy + sandbox origin + in-flight caps | D10, and the CPU guard |
| One maintenance loop + one lease table (F10) | one place to look |
| Sentry EU (free), UptimeRobot with heartbeats, e-mail alerts | the minimum signal |
| `ops/` scripts + read-only diagnosis role + "Send to support" bundle (F4) | makes incidents debuggable by Claude Code, locally |
| **Sync worker + egress proxy on its own reserved-IP host: only after** spike S1 passes **and** one real Moodle admin has issued a token | until then, the download + import-page fallback is the product |

| Defer, with its trigger | Trigger |
|---|---|
| `DbRunHost` + runners (F11) | a second machine, about 20 concurrent sittings, or measured deploy pain |
| Permanent staging VM | replaced by an **on-demand** VM built from the deploy script for each release rehearsal and then destroyed. That doubles as BAK-10's rebuild-from-nothing drill. |
| Test Moodles | on Michele's machine, for the slow test only |
| Uploads beyond per-user keyword search; ClamAV; Docling; TEI/embeddings (F13) | team-shared files; a retrieval evaluation that shows a gap |
| KMS | first paying customer, or a contract that demands it |
| Forgejo, teams/workspaces, metering, bubblewrap, checkpoints, several sync roots, quiz flows | each its own customer request |
| Second web process, Redis/Valkey | load-test numbers |

**Count after the cut (ESTIMATE):**

| Kind | Count |
|---|---|
| Containers | about 5 (about 7 with sync) |
| Outside accounts | about 8: VM provider, managed Postgres (same provider), Sentry, uptime, DNS, GitHub, SMTP, password manager |
| Secrets | about 8 |
| Scheduled jobs | about 8: maintenance loop, restore drill, TLS, image rebuild, lease sweep, worktree/clone eviction, price reminder, upgrades check |
| Lease schemes | 1 (plus git's own) |

That's about half of §1 on every row. It is what one operator with Claude Code can plausibly keep running, and every
deferred piece already sits behind an interface the plan has defined.

---

## 4. What would page Michele at 3am (as planned), and what the MVHS changes

| Event | As planned | With the MVHS |
|---|---|---|
| WAL archiving fails, disk fills, Postgres PANIC | self-run: manual fix (F1) | managed: the provider's problem |
| Runner OOM / crash-loop | leases stuck, sweeper dead (F10) | one process, restarted by Docker; the maintenance loop's heartbeat alerts |
| A site's gitsync upgrade | "sync unavailable" for that school until a rebuild (F6) | the same, but only 2 versions to support, and the fallback is the default |
| Egress IP change | every token in every school breaks (F8) | the reserved IP never moves |
| ClamAV/ingestion OOM | takes out its neighbours (F13) | not present |
| A provider outage (Anthropic, GitHub) | an alert with nothing to do | status-page text; no page |
| Restore-drill heartbeat missed | staging problem, with prod secrets exposed (F3) | provider-restore script, run in the prod account |

---

## 5. UNVERIFIED in this review

1. That git in the `sa-sync-worker` image, with no identity configured, fails `git commit` (F7). That is standard git
   behaviour inside a container, but not run here.
2. Whether the cached sync clone and the runners' workspace would have different owners (F7).
3. The cadence of gitsync and Moodle releases going forward (F6, F17).
4. An in-process Postgres library suitable for tests without Docker (F9).
5. All session and calendar estimates in F16 and §3, and the 20% "no real change" threshold in F7.
6. Whether a teacher's Moodle STACK version can be read through the gitsync service (F17); probably not, given the six
   functions (`tech_sync_addendum.md:93`).
7. Scaleway managed-Postgres restore-by-API behaviour, and OVHcloud prices (taken from `research_hosting.md`, not
   re-fetched).
