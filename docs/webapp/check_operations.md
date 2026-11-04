# Operational readiness checklist: the STACK question web app

Written 2026-10-03 for Michele. It covers keeping users' data apart, backups, monitoring, logs, incidents and
the 72-hour breach rule, uptime, abuse, deleting an account, exporting data, security basics and support.
Each item says what, why, what to do, **when**, and whether it needs a lawyer or an accountant.

The repo was read at master `460e403` and **not changed**. No pipeline, live test or paid model call was run.
This note builds on `tech_plan.md`, `research_hosting.md`, `research_uploads.md` and `ground_single_user.md` in
this folder. It does not repeat their designs; it turns them into a list you can tick.

**This is orientation, not legal advice.** **[LAWYER]** marks a point a lawyer must confirm, and
**[ACCOUNTANT]** marks one for an accountant. **UNVERIFIED** marks anything I did not check against a source.
*ESTIMATE* means reasoned, not measured. Code claims cite `file:line`. Sources (with access dates) are in §9.

**When:**
- **P** = must be done before the **first paying customer**.
- **S** = before **scale** (roughly: more than ~50 paying users, a school or university contract, or metered
  billing going live).
- **L** = later.

**Words used here:** a *sitting* is one run of the agents from Start to its end. A *tenant* is the unit whose data
must stay apart: one user today, a workspace later (D11). *RLS* (row-level security) is Postgres refusing to show a
database row unless a rule allows it. *RPO* is how much recent data you can lose; *RTO* is how long recovery takes.

---

## 0. Bottom line

1. **The worst realistic incident is our own bug, not an attacker:** one teacher seeing another's transcript or
   files, or an agent acting with the wrong teacher's GitHub token. The code today **falls back to shared defaults
   when no user is set** (`agents/session.py:180-203`), and git runs with the machine's own login
   (`agents/question_bank.py:636`, no `env=`). Making these fail closed, and proving it with tests, is the largest
   item before anyone pays.
2. **Keep users apart twice in the database:** every query filtered by the app, **and** Postgres RLS forced on
   every tenant table, with the app connecting as a role that cannot bypass it. Postgres's own docs say table
   owners and `BYPASSRLS` roles skip RLS [S1]. A catalogue test should fail the build if a new table forgets it.
3. **An agent that can push to `main` must not be steerable by text.** The Concierge has `write_repo_file`,
   `delete_repo_file` and `merge_branch_to_main`, gated only by the words "Only on an explicit current request" in
   the tool description (`agents/concierge.py:495-521`). Issue bodies (`view_issue`, `concierge.py:353`) are
   untrusted text **today**, before uploads exist. Leave those tools out of the hosted product, or put them behind
   a button the interface shows (OWASP LLM06 [S7]).
4. **Model output and user content never go to server logs.** Today every token of thinking and reply is
   `print()`ed (`agents/backend.py:876-902`), and plan text goes into a shared CSV (`agents/retrieved_authoring.py:266`
   → `agents/api_check_log.py:28`). Both must be off in hosted mode.
5. **Backups:** continuous Postgres WAL archive plus daily backups, encrypted on our side, at a **second
   provider**, with a weekly automatic restore test. Targets for a small service: **RPO ≤ 5 minutes for the
   database, RTO ≤ 24 hours** (ESTIMATE; Michele decides). The teachers' banks are **not ours to back up**: they live
   in their own repos.
6. **The 72-hour clock is real and it starts when you are reasonably sure, not when you are finished.**
   GDPR Art. 33(1) says "not later than 72 hours after having become aware" [S2]. The EDPB says awareness means "a
   reasonable degree of certainty that a security incident has occurred that has led to personal data being
   compromised" [S3 ¶31]. A one-page runbook, templates and a tabletop rehearsal are **P** items (§3).
7. **Encryption done right can spare the users a breach e-mail.** Art. 34(3)(a) waives telling individuals when the
   data was "unintelligible ... such as encryption" [S4]. The EDPB says encrypted data whose key was **not**
   compromised is "in principle unintelligible" [S3 ¶76]. This is a strong reason to encrypt backups and stored
   keys with a key kept elsewhere.
8. **Deleting an account touches about eleven places** (§4). Two of them are slow by nature, backups and model
   providers, so the privacy notice must say so [LAWYER]. The user's own repos, branches and PRs are theirs and
   stay.
9. **Exporting data is mostly free by design.** Questions already live in the user's own repo. Add one "Download
   my data" ZIP for what only we hold (transcripts with thinking, settings, usage, uploads).
10. **Single-person risk.** Every runbook here assumes Michele (with Claude Code) is the only operator. A second
    trusted person with break-glass access to the password manager, a written runbook and a way to switch the service
    off should exist before the first paying customer (flag, §6).

---

## 1. Assumptions that change the answers [LAWYER]

- **Where the business is established.** If it is in Italy (UNVERIFIED; I was not told), the lead supervisory
  authority for cross-border processing is the Garante, which takes breach notifications only through its online
  procedure at `https://servizi.gpdp.it/databreach/s/` (since 1 July 2021) [S5]. If the business has **no** EU
  establishment, the EDPB says an Art. 27 representative "does not trigger the one-stop-shop", so a breach must be
  notified "to every supervisory authority for which affected data subjects reside in their Member State"
  [S3 ¶73]. **[LAWYER]**
- **Controller or processor.** For a teacher's own account (login, e-mail, keys, usage, transcripts) we are the
  **controller** (ESTIMATE). For an institution that buys seats and uploads course material, we may be its
  **processor**. A processor must "notify the controller without undue delay" (Art. 33(2) [S2]) and has no 72-hour
  deadline of its own, but the EDPB recommends prompt notice "in phases" so the controller can meet its 72 hours
  [S3 ¶45]. The runbook covers both. **[LAWYER]** (also the DPA wording for institutions).
- **Worldwide users.** The UK, US states and other countries have their own breach and deletion rules. This note
  covers the EU GDPR only. **[LAWYER]** before selling outside the EU.
- **Other EU laws, as far as I could check:**
  - *NIS2:* the Commission says "as a rule, medium-sized and large entities" are in scope [S6]. A micro business
    is probably out (ESTIMATE). **[LAWYER]**
  - *Cyber Resilience Act:* its reporting duties apply from 11 September 2026 to "manufacturers ... of products
    with digital elements" [S8]. Secondary sources say pure SaaS is out of scope unless it is the remote processing of
    such a product (CRA recital 12, quoted via law-firm summaries; EUR-Lex did not load for me: **UNVERIFIED** at
    source). A downloadable plugin or desktop tool would change this. **[LAWYER]**
  - *Digital Services Act:* storing files at a user's request may make us a "hosting service". If so, Art. 12 (a
    single point of contact) and Art. 16 (a notice-and-action route for illegal content) would apply (secondary
    sources; the official text was not fetched: **UNVERIFIED**). **[LAWYER]**

---

## 2. The checklist

Format of each item: **ID. Item.** *Why.* → *Do.* — **When** · lawyer/accountant.

### A. Keeping each user's data apart (tenant isolation)

- [ ] **A1. Fail closed when no user is known.** *Why:* `current_session()` returns a shared process-wide default
  when nothing set one (`agents/session.py:180-203`). The Anthropic key falls back to `.env`
  (`agents/session.py:109-112`), so one forgotten `use_session()` mixes users or bills Michele. → In server mode,
  `current_session()` raises. Keys come only from the user's encrypted store, never `os.environ`. Add a test that a
  request handler without a session fails. — **P** · no
- [ ] **A2. One data-access layer that always takes the tenant.** *Why:* app-level filters are the first line, but a
  single `WHERE` forgotten in one route leaks. → Every query goes through repository functions whose first argument is
  the tenant id. No raw SQL in route handlers. Return **404, not 403**, for another tenant's object, so its existence
  doesn't leak. — **P** · no
- [ ] **A3. Postgres RLS forced, as the second line.** *Why:* "Table owners normally bypass row security", unless
  `FORCE ROW LEVEL SECURITY`. Superusers and `BYPASSRLS` roles "always bypass" it [S1]. → Three roles: `owner`
  (migrations only), `app` (no `BYPASSRLS`, not owner), `backup`. `ENABLE` and `FORCE ROW LEVEL SECURITY` on every table
  holding tenant data: users' keys, repo connections, sittings, events, transcripts, settings, usage, files, pages,
  chunks, vectors. Policy: `tenant_id = current_setting('app.tenant_id', true)::uuid`. Set it with **`SET LOCAL`**
  inside each transaction: `SET LOCAL` lasts "only till the end of the current transaction" [S9], so a pooled
  connection can't carry one user's id into another's request. A plain `SET` persists "until the end of the
  session" [S9], so **never use plain `SET`** for this. With the setting missing, `current_setting(..., true)` returns
  NULL [S10], which matches no row (fail closed). UNVERIFIED: after a `SET LOCAL` has ended, the setting may read as
  an empty string rather than NULL in the same session. Write the policy with `nullif(..., '')` and test it. — **P** ·
  no
- [ ] **A4. Watch what RLS does not cover.** *Why:* "Referential integrity checks, such as unique or primary key
  constraints and foreign key references, always bypass row security" [S1]. A global unique constraint can reveal
  that another tenant has a bank or file of that name. → Make unique constraints tenant-scoped (`UNIQUE (tenant_id,
  name)`). Use server-generated UUIDs for every id the browser sees. — **P** · no
- [ ] **A5. Object storage: private bucket, server-chosen keys, short presigned links.** *Why:* prefixes are not a
  security boundary. A presigned URL grants access to whoever holds it, using the credentials of the user who generated
  the URL [S11]. → Keys `tenants/<tenant_id>/files/<uuid>/…`, never the user's filename (`research_uploads.md` §2).
  The browser never gets a bucket URL, except a presigned GET issued **after** our own permission check, valid **≤ 5
  minutes**, with `Content-Disposition: attachment`. The app's storage credential can reach only the files bucket. The
  backup writer is a different credential. — **P** (when uploads ship, D9) · no
- [ ] **A6. Per-user folders on disk, and no path from the browser.** *Why:* clones, worktrees and scratch clones
  hold a user's repo. Today the hand-edit save rebuilds the git session from a client-supplied record including
  `bank_root` and `worktree_path` (`agents/human_edit.py:333-341`, used at `agents/app_service.py:618-619`). Scratch
  clones go to the shared system temp folder (`agents/question_bank.py:2157-2165`). → Folders under
  `<root>/u/<user>/…` with mode `0700` (layout in `tech_plan.md` §6.1). Resolve every path on the server from
  (logged-in user, bank, branch), then check that it sits under that user's root after resolving symlinks. Test with
  `../` and symlinks. Scratch clones go in the user's folder and are removed in `finally:` plus an age sweep. — **P** ·
  no
- [ ] **A7. Git runs with the user's token only, with a timeout.** *Why:* `_run()` calls `subprocess.run` with no
  `env=` and no `timeout=` (`agents/question_bank.py:636`). `gh` and git therefore use the server's own login, and a
  hung call blocks Stop. → Per call: a fresh `env` with the user's token, an empty `GH_CONFIG_DIR`, `HOME` set to the
  user's `tmp/`, `GIT_TERMINAL_PROMPT=0`, no credential helper, and a timeout that Stop also kills
  (`tech_plan.md` §4.4). — **P** · no
- [ ] **A8. File search scoped in code, not by the model.** *Why:* if the search tool took a workspace argument, a
  prompt injection could ask for someone else's. → Bind the tenant with `functools.partial` when the tool is built,
  as the bank is bound today (`tech_plan.md` §6.3). The `chunks` and `vectors` tables are under RLS (A3). Never put user
  uploads into the global reference caches (`ground_single_user.md` D7). — **P** (with D9) · no
- [ ] **A9. Isolation tests that would catch a regression.** *Why:* CLAUDE.md asks for a test with every confirmed
  fix, and isolation bugs are silent. → See §5 for the list. Postgres-backed tests need a database, which today's
  `tests/` deliberately avoids (CLAUDE.md "needs no API key, Docker or question bank"). Put them under a separate
  marker (e.g. `-m db`) run in CI with a Postgres service container: **Michele's decision** (§7). — **P** · no
- [ ] **A10. A separate process or container per user.** *Why:* the agents run no user code (Maxima runs in the STACK-API
  container), so threads in shared workers are acceptable (`ground_single_user.md` §3). → Revisit only if a feature
  ever runs user-supplied code, or a customer contract demands it. — **L** · no

### B. Backups and restores

- [ ] **B1. Know what is backed up and what is not.** → Back up Postgres (users, encrypted keys, repo connections,
  sittings, transcripts, usage, file index) and the uploads bucket. Configuration lives as code in git. **Not backed up
  by us:** the teachers' banks (their own repos; our clones are a cache, `tech_plan.md` §6.1), the event stream in
  memory (`agents/event_stream.py:72-80`; persisted rows are covered by Postgres), logs. Write this down in the privacy
  notice and in the terms ("your questions live in your repository"). — **P** · [LAWYER] for the wording
- [ ] **B2. Postgres: continuous WAL archive plus scheduled backups, at another provider.** → pgBackRest (weekly
  full, daily differential, WAL continuously; `archive_timeout` ~60 s), plus a nightly `pg_dump` to a second bucket
  (`research_hosting.md` §4.3). Store them at a **different provider** from the database. A managed database with
  point-in-time recovery once billing data exists (`tech_plan.md` §10). — **P** · no
- [ ] **B3. Encrypt backups on our side, with a key kept apart.** *Why:* provider-side encryption doesn't help if the
  provider account is breached. Encrypted data with an intact key may spare the users a breach notice (Art. 34(3)(a)
  [S4]; EDPB ¶76 [S3]). → pgBackRest repository encryption with a long random passphrase. It "cannot be changed"
  after the stanza is created [S12], so choose it once. Store the passphrase **and** the key-encryption key for
  users' API keys (D8) outside the database and its backups: server environment plus an offline copy in the password
  manager. — **P** · no
- [ ] **B4. Make the backups hard to delete.** *Why:* an attacker on the server, or a bad script, can delete backups
  along with the data. → The production server's backup credential can write but not delete. Turn on object lock or
  versioning with expiry on the backup bucket (Hetzner object storage lists both, `research_hosting.md` §4.3). — **P**
  · no
- [ ] **B5. Retention that matches the deletion promise.** *Why:* a backup kept a year keeps a deleted user's data for
  a year. The ICO (UK) accepts data in backups that is "simply held on your systems until it is replaced in line with
  an established schedule" and not used for anything else [S13]. The EU view was not checked (**UNVERIFIED**). →
  Start with **30 days** of point-in-time recovery and 30 daily dumps. Decide about monthly copies for 12 months against
  the deletion promise (§7). — **P** · [LAWYER]
- [ ] **B6. Replay deletions after any restore.** *Why:* restoring last week's backup brings back an account deleted
  yesterday. → Keep a small append-only **deletion log** (tenant ids and dates only) **outside** the database, e.g. a
  versioned object in the backup bucket. Every restore runbook ends with "re-run deletions since the backup's
  time". — **P** · no
- [ ] **B7. Restore drills.** *Why:* Art. 32(1)(c) and (d) ask for "the ability to restore ... in a timely manner"
  and "a process for regularly testing" [S14]. An untested backup is a hope. → Weekly automatic drill: restore the
  latest backup into a throwaway database, check row counts and the newest usage row, **decrypt one test API key**,
  then ping a heartbeat (no ping means an e-mail to Michele). Quarterly: rebuild from nothing by hand, timed, and
  write the time down as the measured RTO. **Wipe the restored copy afterwards:** it is real personal data, so the
  staging machine that holds it must be protected like production (flag, §6). — **P** (automatic), **S**
  (quarterly by hand) · no
- [ ] **B8. RPO and RTO targets, stated honestly.** → Database **RPO ≤ 5 min** (WAL archive), uploads **RPO ≤ 24 h**
  (daily copy to the second provider), **RTO ≤ 24 h** for losing the main provider, **≤ 4 h** for database corruption
  noticed in working hours. All ESTIMATE until the drills measure them. The terms say "best effort, no SLA, nobody on
  call at night" (`tech_plan.md` §10.4). — **P** · [LAWYER] (terms wording)
- [ ] **B9. Alert when WAL archiving fails.** *Why:* if archiving keeps failing, "the pg_wal/ directory will
  continue to fill" and a full disk causes "a PANIC shutdown" [S15]. → Alert on archive failures and on disk use
  above 80%. — **P** · no

### C. Error monitoring and alerting

- [ ] **C1. Error tracking, scrubbed before sending.** → Sentry SaaS in the EU region (`research_hosting.md` §4.2), with
  `before_send` scrubbing of key shapes, tokens and e-mails, and no request bodies or local variables. Sentry's own docs
  "strongly recommend" scrubbing in the SDK so data "never leaves the local environment" [S16]. The docs also say
  `send_default_pii` "will be phased out in favor of" a `data_collection` option [S16]; check which applies to the
  SDK version used (**UNVERIFIED**). Sentry EU still keeps account data in the US (`research_hosting.md` §6); if
  that's unacceptable, self-host GlitchTip. — **P** · [LAWYER] (sub-processor list)
- [ ] **C2. Show an error id to the user, not the traceback.** *Why:* today a crash puts the full traceback into the
  event stream (`agents/app_service.py:351`), and the UI shows it under "Technical details"
  (`ui/chat_panel.py:483-485`). A traceback can contain server paths, repo names and, in a bad case, part of a token.
  → Hosted: the user sees the plain-words message (`ui/run_status.py`) plus an error id. The traceback goes to
  Sentry (scrubbed) only. Keep the full traceback in the dev tool. — **P** · no
- [ ] **C3. A short list of alerts, all sent to Michele.** → Site down (outside monitor); STACK-API down (a synthetic
  preview of one fixed question through our proxy); a jump in errors or crashed sittings; backup or restore-drill
  heartbeat missed (B7); WAL archive failing or disk > 80% (B9); TLS certificate expiring within 14 days; the
  security.txt `Expires` date near (J8). In metered mode only: a user's spending jump or a provider spending alert
  (G4). Each alert names the first thing to check. — **P** (S for the metered ones) · no
- [ ] **C4. Alert routing that wakes nobody for nothing.** → E-mail for everything, plus a phone push only for
  "site down" and "backup failed twice". Review the alert list monthly and delete noisy alerts. — **P** · no

### D. Logs without secrets or personal content

- [ ] **D1. Stop printing model output on the server.** *Why:* `backend.py:876-902` prints every thinking and reply
  token, and `emit()` prints by default (`agents/progress_log.py:42`, `console=True`). On a server, that sends every
  user's content into the log collector. → Use a per-session console switch, off in hosted mode. Server logs get ids
  and metadata only. — **P** · no
- [ ] **D2. No shared CSVs of user content.** *Why:* `retrieved_authoring.py:266` passes the whole plan text as
  `topic` into `experiments/api_check_log.csv` (`agents/api_check_log.py:15-33`). Four more shared files are listed in
  `ground_single_user.md` C1-C6. → Hosted: these go to per-tenant database rows (usage) or nowhere. — **P** · no
- [ ] **D3. What a log line may contain.** *Why:* the OWASP Logging Cheat Sheet's "data to exclude" includes
  "Session identification values", "Access tokens", "Sensitive personal data and some forms of personally
  identifiable information (PII)", "Encryption keys and other primary secrets" [S17]. → Allowed: timestamp, request
  id, pseudonymous user id, sitting id, route, status, duration, model name, token counts, error class. **Never:**
  prompts, thinking, question XML, uploaded text, file names, API keys, OAuth codes, cookies, e-mail addresses,
  repo contents. A `Secret` wrapper whose `repr` hides the value (`tech_plan.md` §5.3; today `Session.api_key` has
  no `repr=False`, `agents/session.py:112`). — **P** · no
- [ ] **D4. Strip query strings from access logs.** *Why:* the GitHub login callback carries `code` and `state` in
  the URL (`research_auth.md` §2.2). A reverse-proxy access log would keep them. → Log the path without the query, or
  redact `code`, `state` and `token`. Treat IP addresses as personal data. — **P** · no
- [ ] **D5. A canary test.** → A fake key (`sk-ant-TEST…`) and a fake e-mail go through a full fake sitting (the
  existing `fake_backend` fixture, `tests/conftest.py:340`). The test asserts they appear in no log line, no event and
  no Sentry payload. — **P** · no
- [ ] **D6. Retention and an audit log.** → Application logs kept **14-30 days**, then deleted. A separate **audit
  log** of security events (login, key added or removed, repo connected, repo write by an agent with its sitting id,
  deletion request, admin access to a user's data), without content, kept longer (12 months is my ESTIMATE). Strip
  newlines from logged values to prevent log injection [S17]. — **P** · [LAWYER] (periods)

### E. Incident response and the 72-hour rule

- [ ] **E1. A one-page runbook, written before it is needed.** → See §3. Store it outside the servers it describes
  (the password manager or a printed copy). — **P** · [LAWYER] (review once)
- [ ] **E2. Kill switches in the product.** *Why:* containment comes before investigation. → (a) "Pause all sittings":
  a global flag checked where Stop is checked (`agents/backend.py:869`), plus subprocess timeouts (A7). (b) "Disable
  repo writes" for everyone. (c) Disable one user. (d) Sign everyone out by rotating the session-signing key. (e)
  Rotate the GitHub App private key and client secret. GitHub warns the private key "grants access to every account
  that the app is installed on" [S18]. (f) Revoke a user's GitHub token through `DELETE
  /applications/CLIENT_ID/token` [S19]. Practise each once on staging. — **P** · no
- [ ] **E3. A breach register.** *Why:* Art. 33(5) requires documenting **every** breach, notified or not [S2]. →
  A private document with date, facts, data affected, the risk assessment, the decision (notify or not) and why,
  and the remedial actions. Start it now, empty. — **P** · [LAWYER] (format)
- [ ] **E4. Pre-written notification texts.** → (1) The supervisory-authority form, with the Art. 33(3) fields:
  nature, categories and approximate numbers, a contact point, likely consequences, measures [S3 ¶49]. (2) A
  plain-words e-mail to affected users (what happened, what data, what we did, what they should do: "rotate your API
  key", "check your repository's recent commits"). (3) A processor notice to institutional customers. (4) A status-page
  notice. English and Italian. — **P** · [LAWYER]
- [ ] **E5. A contact sheet.** → Hosting provider support, object storage, Sentry, GitHub (App security contact),
  each model provider (metered mode: our org keys), domain registrar, lawyer, the supervisory authority's portal
  (`servizi.gpdp.it/databreach/s/` if the Garante applies [S5]). Name a backup person. — **P** · [LAWYER] (choosing the
  lawyer)
- [ ] **E6. Tabletop rehearsal.** → One hour with the runbook and an invented scenario ("a user reports seeing
  another teacher's transcript"). Time the steps up to "notification drafted". Repeat yearly and after any real
  incident. NIST SP 800-61 Rev. 3 (April 2025) frames this as preparation inside CSF 2.0 [S20]. — **P** (one
  rehearsal) · no
- [ ] **E7. Security incidents that are not personal-data breaches.** → An outage, a leaked operator key or a
  Maxima crash loop gets the same runbook minus the notification branch. A **user's BYOK key** that leaked from us:
  tell that user at once to revoke it, whatever the GDPR assessment says. — **P** · no

### F. Uptime and status page

- [ ] **F1. An outside uptime monitor.** → Checks from outside our servers every 1-5 minutes: the home page, an
  authenticated health endpoint that touches Postgres, the STACK-API through our proxy (C3), the SSE endpoint. The
  vendors and prices are compared in `research_hosting.md` §4.2. — **P** · no
- [ ] **F2. A public status page.** *Why:* a teacher in a lesson needs to know whether the problem is theirs. → A
  hosted status page from the uptime vendor (pricing **UNVERIFIED**), on its own subdomain, so it works when our
  servers don't. It also announces planned maintenance. Model-provider outages are shown as "the AI provider you
  chose is having problems", which stays model-agnostic. — **P** (a simple page), **S** (incident history) · no
- [ ] **F3. Maintenance that doesn't kill sittings.** *Why:* a sitting runs in a daemon thread, which dies silently
  on deploy (`agents/app_service.py:252`). → Drain before a deploy: stop accepting new sittings, wait or warn, then
  restart. Announce long maintenance windows on the status page. — **S** · no

### G. Abuse prevention

- [ ] **G1. Agents can't write to a repo on the strength of text.** *Why:* OWASP LLM06 "Excessive Agency": "Require
  a human to approve high-impact actions", "Limit the extensions ... to only the minimum necessary", "Execute ...
  within individual user contexts" [S7]. Today the push-to-`main` tools (`agents/question_bank.py:2205, 2252,
  2325`; offered at `agents/concierge.py:495-521`; executed at `:897-910`) and `create_or_use_issue`
  (`concierge.py:369`) are gated only by prompt words. → Hosted: drop the three push-to-`main` tools
  (`tech_plan.md` §4.6). Issue, branch and PR creation, and merging, need a **confirmation token produced by a UI
  click**, checked in code. This also enforces in code the standing rule "no issue, branch or PR unless the user
  asks". — **P** · no
- [ ] **G2. Mark untrusted text.** *Why:* issue bodies, repo files written by colleagues, uploads (D9) and STACK
  error messages all reach the agents. → Wrap such text in a delimited "untrusted content" block in every prompt.
  Tool results never get to call tools by themselves. Write the rule into the agents' prompts, co-authored with
  Michele (his standing rule on prompts). — **P** · no
- [ ] **G3. Least-privilege GitHub App.** *Why:* "Select the minimum permissions" [S18]. → Contents and pull requests
  read/write; issues read/write only if the issue flow stays; metadata read; nothing administrative. The user
  chooses which repos to install on. Act with **user** tokens (expiring "after eight hours", refresh token "after six
  months" [S19]). Store the refresh tokens encrypted like D8 keys. Before each use, re-check that the user still has
  access through `GET /user/installations` [S18]. The same rules apply in the Forgejo implementation (repo-agnostic;
  Forgejo token scopes in `research_auth.md` §3.2, not re-checked here). — **P** · no
- [ ] **G4. Limits on what one user can spend or use.** *Why:* OWASP API4:2023 recommends rate limits, maximum
  sizes, and "spending limits for all service providers/API integrations", or else "billing alerts" [S21]. →
  BYOK: our own costs still apply (STACK-API Maxima, workers, storage). Apply per-user concurrency caps (one or two
  sittings), preview rate limits and calls-in-flight caps (`tech_plan.md` §8.3), and upload size caps. Metered:
  per-sitting and per-month money caps, checked before each model call. When a cap stops a sitting, say so in plain
  words; this is not a running cost display. Set a spending limit or alert on **each** provider org account (which
  providers offer a hard limit: **UNVERIFIED**). — **P** (BYOK limits), **S** (metered) · no
- [ ] **G5. Signup abuse.** *Why:* login is GitHub-only (D7), so fake accounts cost an attacker a GitHub account
  each. Free model credit is what attracts abuse. → Before the first paying customer: invite-only or a waitlist, no
  free metered credit. Later: a per-IP signup rate limit, a minimum GitHub account age or a verified e-mail
  (whether GitHub exposes account age usefully: **UNVERIFIED**), and a CAPTCHA only if abuse appears. — **P**
  (invite-only), **L** (the rest) · no
- [ ] **G6. Content and acceptable-use rules.** *Why:* in metered mode a user's abuse can get **our** provider
  account suspended. Uploads may make us a DSA "hosting service" (§1). → An acceptable-use policy, a way to suspend a
  user (E2c), and an `abuse@` address or form. — **P** (AUP and suspension), **S** (DSA notice-and-action if it
  applies) · [LAWYER]
- [ ] **G7. No user-typed model endpoints yet.** *Why:* a server fetching a URL the user chose is an SSRF route into
  the internal network, including the STACK-API (`ground_single_user.md` A6). → Phase 2 uses the fixed model
  registry only. A custom endpoint comes later, behind an egress proxy that refuses private addresses. This **narrows**
  model-agnosticism for a while (flag, §6). — **P** (keep it off) · no
- [ ] **G8. STACK-API never public.** *Why:* `stack-api/docker-compose.yml:18-19` publishes port `3080` on the host.
  On a public server, anyone could run Maxima on our machine. → An internal network only, reached through our
  authenticated proxy (D10). Add a firewall rule as a second guard. — **P** · no

### H. Deleting an account, end to end

- [ ] **H1. One tracked deletion job.** *Why:* "within one month of receipt of the request" (Art. 12(3) [S22]). → The
  user re-authenticates, sees a plain-words page ("We will delete: … We will not touch: your repositories, their
  branches and pull requests"), and confirms. A job then works through the map in §4 and records each step in the
  audit log, without content, and an e-mail confirms when it's done. — **P** · [LAWYER]
- [ ] **H2. Grace period.** → 7 or 14 days during which the account is disabled but restorable, then the hard
  delete. **Michele's decision** (§7). — **P** · [LAWYER]
- [ ] **H3. Stop everything first.** → Cancel that user's running sittings (cooperative Stop plus subprocess kill,
  A7), invalidate sessions, revoke the GitHub token [S19], and tell the user how to uninstall the App from their
  GitHub account (whether we can do it for them: **UNVERIFIED**). — **P** · no
- [ ] **H4. React to "I revoked the App on GitHub".** *Why:* the `github_app_authorization` webhook ("Someone revoked
  their authorization of a GitHub App") is sent by default and cannot be unsubscribed [S23]. → Treat it as
  "disconnect": drop the tokens, keep the account, and tell the user at next login. Forgejo equivalent:
  **UNVERIFIED** (repo-agnostic gap). — **P** · no
- [ ] **H5. Usage and invoices kept for the accountant.** *Why:* accounting rules may require keeping billing
  records for years. → Keep the invoice and usage rows, linked to a pseudonymous id, and drop the content. How long
  and in what form: **[ACCOUNTANT]**. — **S** (when payments start) · [ACCOUNTANT] [LAWYER]
- [ ] **H6. Deletion test.** → An end-to-end test: create a user with a sitting, upload, key, settings and usage
  rows; delete; then assert that no row with that tenant id remains (except H5), no object under the prefix, no
  folder. — **P** · no

### I. Data export

- [ ] **I1. "Download my data".** *Why:* Art. 20(1): personal data the user provided, "in a structured, commonly used
  and machine-readable format" [S24]. → A self-service ZIP containing: `account.json` (profile, settings, repo
  connections, usage history); transcripts per sitting as JSON plus a readable HTML or Markdown file (including the
  agents' thinking, which the product shows); the uploaded originals; and, for convenience, each touched question as
  Moodle-importable XML (the existing `agents/moodle_export.py:92`, returned as bytes, not written to a shared server
  folder). Never included: API keys (they are write-only, D8). — **P** (a manual export on request), **S** (the
  self-service button) · [LAWYER]
- [ ] **I2. Say where the questions are.** → The help page explains that every question already lives in the user's
  own repository as import-safe XML. This is the strongest portability promise and costs nothing. — **P** · no

### J. Security basics

- [ ] **J1. A lockfile and automatic dependency updates.** *Why:* `requirements.txt` pins only the two AI SDKs
  (`:9`, `:15`); `python-dotenv`, `requests`, `streamlit>=1.57` and the test tools float (`:16-32`). The repo has no
  CI and no `.github/` folder (checked). → A lockfile with hashes for Python and for npm (React). Dependabot or
  Renovate for pip, npm, Docker images (stackapi, goemaxima, Postgres) and CI actions. Dependabot opens PRs for
  vulnerable dependencies [S25]. Renovate also runs on Forgejo (**UNVERIFIED**), which would keep this
  repo-agnostic. Add `pip-audit` and `npm audit` in CI. Rebuild base images weekly. Turn on unattended OS security
  updates. — **P** · no
- [ ] **J2. Secrets management.** → No secret in git. One `.env` per environment, readable only by the deploy user,
  written by the deploy job. Turn on secret scanning: free on public repos; private repos need GitHub Secret
  Protection on Team or Enterprise [S26]. Otherwise run gitleaks in CI (licence **UNVERIFIED**). Keep a **rotation
  list**: GitHub App private key, client secret, webhook secret, session-signing key, D8 key-encryption key, database
  passwords, backup passphrase, storage keys, SMTP, metered provider keys. — **P** · no
- [ ] **J3. 2FA on every admin account, passkeys where offered.** → GitHub (require 2FA in the organisation that owns
  the App and the code: "members ... who do not use 2FA will not be able to access your organization's resources"
  [S27]), the hosting provider, the **domain registrar** (with registrar lock), the domain e-mail, object storage,
  Sentry, the uptime vendor, the password manager, every model-provider console, and later payments. CISA's Secure by
  Design asks for MFA available "at no extra cost" [S28]; offer it to users through GitHub login. — **P** · no
- [ ] **J4. Least-privilege credentials everywhere.** → Database roles as in A3. Storage keys per bucket and purpose.
  The backup writer can't delete (B4). SSH keys only, no root login, a firewall allowing 443 (and 22 from known
  addresses). The GitHub App as in G3. The STACK-API internal only (G8). — **P** · no
- [ ] **J5. Operator access to users' data.** *Why:* teachers will ask "can you read my transcripts?". → Policy:
  Michele opens a user's data only for support, with that user's permission, and every access is written to the audit
  log (D6). There is no admin "view as user" screen in v1. — **P** · [LAWYER] (privacy notice)
- [ ] **J6. Web basics.** → HTTPS only with HSTS, secure/HttpOnly/SameSite cookies, CSRF header, a content security
  policy, the preview on a separate sandbox origin (D10, `tech_plan.md` §8.2), request size limits. Details in
  `research_auth.md` and `research_preview_proxy.md`. — **P** · no
- [ ] **J7. security.txt.** *Why:* it tells researchers where to report. RFC 9116 requires `Contact` and `Expires`,
  served at `https://<domain>/.well-known/security.txt` as `text/plain; charset=utf-8`, with `Expires` "less than a
  year into the future" recommended [S29]. → `Contact: mailto:security@<domain>`, `Expires`, `Preferred-Languages:
  en, it`, `Policy:` linking to a short disclosure page ("report here; we reply within 5 working days; no legal action
  against good-faith research"). Optionally sign it with OpenPGP (recommended [S29]). Set a calendar alert before
  `Expires` (C3). — **P** · [LAWYER] (the safe-harbour sentence)
- [ ] **J8. A security review before launch.** → A `/security-review` pass on the hosted code paths (auth, keys,
  proxy, uploads, repo writes), plus a basic external scan. A paid penetration test is **S**. — **P** (review), **S**
  (pentest) · no

### K. Support channel

- [ ] **K1. One support address and an in-app "Report a problem".** → `support@<domain>`, plus a form that attaches
  the sitting id and error id. Question content is attached **only if the user ticks a box**. Replies in English and
  Italian. Promise a realistic response time ("within 2 working days, best effort"). — **P** · no
- [ ] **K2. Separate routes for privacy, security and abuse.** → `privacy@` (data requests, one-month clock, H1),
  `security@` (J7), `abuse@` (G6). All may land in one mailbox at first, but each needs its own label and deadline.
  If the DSA applies, the single point of contact must be public (§1). — **P** · [LAWYER]
- [ ] **K3. Help pages in plain words.** → Connecting a repo, adding an API key, what a sitting costs (outside a
  run), what Stop does, where questions live, exporting to Moodle, deleting the account. No unexplained git or STACK
  words (Michele's rule). — **P** · no
- [ ] **K4. A ticket tool.** → A shared mailbox is enough at first. Choose a ticket tool when volume needs one; it
  becomes a sub-processor. — **L** · [LAWYER]

---

## 3. The breach runbook (one page; print it)

**Clock.** The 72 hours run from becoming "aware": "a reasonable degree of certainty that a security incident has
occurred that has led to personal data being compromised" [S3 ¶31]. A short investigation is allowed first, but it
"should begin as soon as possible" [S3 ¶34]. Weekends count. If the facts aren't all in, notify "in phases" (Art.
33(4) [S2]).

1. **Hour 0: write it down.** Open a breach-register entry (E3): who reported, when, what is known. Note the
   time of awareness, with the reason.
2. **Contain (first hour).** Use the kill switches (E2) as needed: pause sittings, disable repo writes, disable the
   user, rotate the keys involved. Keep the evidence: snapshot the logs, don't wipe the server.
3. **Assess (by hour 24).** Which data (accounts, transcripts, uploads, BYOK keys, GitHub tokens)? Whose? How many?
   Was it encrypted, with the key intact [S3 ¶76]? Rate the risk to people as none, risk or high risk (EDPB section
   IV [S3]).
4. **Decide and notify (by hour 72).**
   - *We are the controller and there is a risk:* notify the lead authority (if the Garante: online procedure [S5]).
     With no EU establishment: every authority where affected users live [S3 ¶73]. **[LAWYER]** on the phone before
     sending if at all possible.
   - *We are the processor for an institution:* notify that institution "without undue delay" [S2], in phases [S3
     ¶45]. They notify their authority.
   - *High risk to people:* e-mail the affected users "without undue delay" (Art. 34(1) [S4]), unless Art.
     34(3)(a) applies (data unintelligible, e.g. encrypted) [S4].
   - *Unlikely to result in a risk:* no notification, but **record the reasoning** (Art. 33(5) [S2]).
   - *A user's API key or GitHub token was exposed:* tell that user immediately to revoke it, whatever the above
     says (E7).
5. **Recover.** Fix the cause, restore if needed (then replay deletions, B6), confirm with a test that it can't
   recur (CLAUDE.md: the regression test goes in with the fix).
6. **After (within 2 weeks).** A short write-up: timeline, cause, what worked, what changes. Update this runbook.
   Post a note on the status page if users were affected.

---

## 4. Account deletion map

| # | Where the user's data lives | How it is erased | When |
|---|---|---|---|
| 1 | Postgres: user, identities, repo connections, encrypted API keys, settings | `DELETE` under the tenant id; the API key ciphertext is useless without its data key, so also delete the wrapped data key | Job, minutes |
| 2 | Postgres: sittings, transcripts including thinking, events | `DELETE`, then VACUUM | Job |
| 3 | Postgres: files, pages, chunks, vectors (D9) | `DELETE`; an HNSW index may be slow to clean (`research_uploads.md` §7.5) | Job |
| 4 | Object storage: uploads and derived files | Delete the prefix, then expire old object versions | Job, plus the version expiry window |
| 5 | Disk: clones, worktrees, scratch clones | Delete `<root>/u/<user>/` | Job |
| 6 | Postgres: usage and invoices | Keep, with a pseudonymous id, for the accounting period [ACCOUNTANT] | Per law |
| 7 | Backups (Postgres, bucket copies) | Expire on schedule (30 days, B5); deletion log replayed after any restore (B6) | ≤ retention |
| 8 | Application logs | Expire (14-30 days, D6); they hold ids only (D3) | ≤ retention |
| 9 | Sentry events | Expire by the plan's retention; deletion by user id **UNVERIFIED** | ≤ retention |
| 10 | Model providers | BYOK: the user's own contract. Metered: the provider's retention (per provider, **UNVERIFIED**); listed in the privacy notice [LAWYER] | Provider's terms |
| 11 | Support mailbox and tickets | Delete the threads, unless one is needed for a legal claim [LAWYER] | Job, by hand |
| — | **Not ours:** the user's repos, branches, PRs, issues on GitHub or Forgejo | Untouched; the confirmation page says so | — |

---

## 5. Isolation tests to write

All of these follow the project's rule that a test ships with the change. Tests 1-5 need no Postgres; 6-9 need the
`-m db` marker (A9).

1. **Fail-closed session:** in server mode, code reached without `use_session()` raises; it never falls back to
   `.env` (`agents/session.py:180-203`).
2. **Every route, two users:** walk the FastAPI route table, call each route that takes an id with user B's login
   against user A's id, and expect 404. The test fails when a new route has no rule (so it can't be forgotten).
3. **Paths:** the hand-edit save, file download and every route that touches disk refuse `../`, absolute paths and
   symlinks out of the user's root (A6).
4. **Git environment:** a subprocess spy asserts that every git or gh call has `env=` with that user's token, an
   empty `GH_CONFIG_DIR`, `GIT_TERMINAL_PROMPT=0` and a timeout (A7).
5. **Secret canary:** the fake key and fake e-mail never appear in logs, events or a Sentry payload (D5).
6. **RLS present:** a catalogue query that lists every table with a `tenant_id` column and asserts
   `relrowsecurity` and `relforcerowsecurity` are on, and that the `app` role is not the owner and has no
   `rolbypassrls`.
7. **RLS works:** as `app`, with no tenant set: zero rows. With tenant B: none of A's rows. After the transaction
   ends, on the same pooled connection: zero rows (the `SET LOCAL` and empty-string case, A3).
8. **Search scoping:** user B's file search, keyword and vector, never returns A's chunks, even with a query copied
   from A's text.
9. **Presigned links:** B can't get a link for A's file (404); a link stops working after its expiry.
10. **Deletion:** H6.

---

## 6. Flags (risks, problems with decided items, and gaps)

- **D6/D11, runs surviving a refresh:** persisting events means persisting **transcripts with the agents' thinking**
  (shown by Michele's rule). That is personal and copyrighted content in our database. It must be covered by
  export (I1), deletion (§4), RLS (A3) and retention. Decide how long transcripts are kept (§7).
- **D7, GitHub App:** refresh tokens last six months [S19]. They are secrets and need the same encryption as D8 keys.
  The revocation webhook (H4) is GitHub-specific; the Forgejo equivalent is **UNVERIFIED**, a repo-agnostic gap to
  close before Forgejo ships.
- **D8, BYOK keys:** the key-encryption key must not live in the database or its backups (B3), and every restore
  drill must prove it can decrypt (B7). Losing it means every user re-enters their keys. Store one offline copy.
- **D9, uploads:** they open the injection path to repo writes (G1, G2). Issue bodies already do today
  (`concierge.py:353`), so **G1 is needed even if D9 slips**.
- **D10, STACK preview:** the compose file publishes `3080` on the host (`stack-api/docker-compose.yml:18-19`). In
  production this must be internal only (G8).
- **Model-agnostic:** no item here ties us to one model vendor. **G7** (no user-typed endpoints in phase 2)
  temporarily narrows "any OpenAI-compatible endpoint" to the fixed registry. G4's spending limits depend on what
  each provider offers (**UNVERIFIED**). Show provider outages generically (F2).
- **Repo-agnostic:** H4 (revocation webhook), G3 (scopes) and J1/J2 (Dependabot, GitHub secret scanning) are
  GitHub tools. Prefer Renovate and gitleaks if repo-agnosticism of our **own** tooling matters; that they run on
  Forgejo is **UNVERIFIED**.
- **Restore drills put real data on staging** (`research_hosting.md` §4.3 proposes running them on staging). Staging
  then holds production personal data and must be protected like production, or the drill runs in a throwaway
  container that is destroyed afterwards (B7).
- **The standing rule "no issue/branch/PR unless the user asks" is enforced only by prompts today**
  (`concierge.py:369, 495-521`). For a paying product it should be enforced in code (G1).
- **Tracebacks shown to users** (`ui/chat_panel.py:485`) are fine in the dev tool but not in the product (C2).
- **One operator.** Nobody else can respond if Michele is unreachable. Name a backup person with sealed break-glass
  access, and say "best effort, no SLA" in the terms (B8).
- **Tests needing Postgres** change the project's "tests need no Docker" rule (A9). That is Michele's call.

---

## 7. Decisions only Michele can make

1. A backup person for incidents (E5, §6).
2. Backup retention: 30 days only, or monthly copies for a year (B5)?
3. Transcript retention: forever until deleted, or N months (§6)?
4. Deletion grace period: none, 7 or 14 days (H2)?
5. Support languages and response-time promise (K1).
6. Whether Postgres-backed isolation tests join the suite under a marker, and whether CI is set up (A9, J1).
7. Whether issue creation stays in the hosted product, behind a confirmation click (G1).
8. Invite-only start (G5).
9. Which lawyer, and when: the §1 questions, the privacy notice, terms, AUP, DPA for institutions.

---

## 8. UNVERIFIED list

1. Where the business is established, and so which authority leads (§1).
2. Whether the CRA (recital 12, via secondary sources) and the DSA (hosting-service status) apply.
3. The EU (not UK ICO) position on data held in backups after erasure.
4. Whether `current_setting(name, true)` returns `''` rather than NULL after a `SET LOCAL` has ended in the same
   session.
5. Sentry's `send_default_pii` versus `data_collection` for the SDK version used; deleting Sentry data by user.
6. Uptime and status-page vendor prices and features.
7. Which model providers offer hard spending limits on org accounts.
8. Whether GitHub exposes account age or e-mail verification usefully for signup checks; whether we can uninstall
   the App for a user.
9. Forgejo equivalents: authorization-revoked event, token scopes. Renovate and gitleaks on Forgejo, and gitleaks'
   licence.
10. Model providers' retention of request data, per provider.
11. All the ESTIMATE figures: the RPO/RTO targets, log and audit retention periods, presigned-link lifetime, and
    the response times.

---

## 9. Sources (all accessed 2026-10-03)

- [S1] PostgreSQL 18 docs, Row Security Policies: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- [S2] GDPR Art. 33. EUR-Lex (https://eur-lex.europa.eu/eli/reg/2016/679/oj) returned an empty bot-check page
  (HTTP 202) to both WebFetch and curl. Text read on the unofficial mirror https://gdpr-info.eu/art-33-gdpr/ and
  cross-checked against the EDPB's quotation of Art. 33(3) [S3 ¶49].
- [S3] EDPB, Guidelines 9/2022 on personal data breach notification under GDPR, version 2.0, adopted 28 March 2023,
  ¶31, 34, 45, 49, 73, 76:
  https://www.edpb.europa.eu/system/files/documents/2023-04/edpb_guidelines_202209_personal_data_breach_notification_v2.0_en.pdf
- [S4] GDPR Art. 34(1), 34(3)(a), via https://gdpr-info.eu/art-34-gdpr/ (unofficial mirror; EUR-Lex unreachable as
  in S2).
- [S5] Garante per la protezione dei dati personali, "Violazioni di dati personali (Data Breach)":
  https://www.garanteprivacy.it/it/data-breach (online procedure https://servizi.gpdp.it/databreach/s/, since
  1 July 2021).
- [S6] European Commission, NIS2 Directive page (updated 2 July 2026):
  https://digital-strategy.ec.europa.eu/en/policies/nis2-directive
- [S7] OWASP GenAI, LLM06:2025 Excessive Agency: https://genai.owasp.org/llmrisk/llm062025-excessive-agency/ ; see
  also LLM01:2025 Prompt Injection, https://genai.owasp.org/llmrisk/llm01-prompt-injection/ (cited in
  `research_uploads.md`).
- [S8] European Commission, CRA reporting obligations (updated 11 September 2026):
  https://digital-strategy.ec.europa.eu/en/policies/cra-reporting . The SaaS scope comes from secondary summaries
  only, e.g. https://www.orrick.com/en/Insights/2026/09/EU-Cyber-Resilience-Act-New-Guidance-Clarifies-Scope-Reporting
  (law firm, not official).
- [S9] PostgreSQL 18 docs, SET: https://www.postgresql.org/docs/current/sql-set.html
- [S10] PostgreSQL 18 docs, System Administration Functions (`current_setting`):
  https://www.postgresql.org/docs/current/functions-admin.html
- [S11] AWS S3 User Guide, Sharing objects with presigned URLs:
  https://docs.aws.amazon.com/AmazonS3/latest/userguide/ShareObjectPreSignedURL.html
- [S12] pgBackRest User Guide (encryption, retention): https://pgbackrest.org/user-guide.html
- [S13] ICO (UK), Right to erasure (backups "beyond use"):
  https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-erasure/
  (UK GDPR guidance; indicative only for the EU).
- [S14] GDPR Art. 32(1), via https://gdpr-info.eu/art-32-gdpr/ (unofficial mirror).
- [S15] PostgreSQL 18 docs, Continuous Archiving and PITR:
  https://www.postgresql.org/docs/current/continuous-archiving.html
- [S16] Sentry Python SDK, Scrubbing Sensitive Data:
  https://docs.sentry.io/platforms/python/data-management/sensitive-data/
- [S17] OWASP Logging Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
- [S18] GitHub Docs, Best practices for creating a GitHub App:
  https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/best-practices-for-creating-a-github-app
- [S19] GitHub Docs, Refreshing user access tokens:
  https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens
- [S20] NIST SP 800-61 Rev. 3 (April 2025): https://csrc.nist.gov/pubs/sp/800/61/r3/final
- [S21] OWASP API Security Top 10 2023, API4 Unrestricted Resource Consumption:
  https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption
- [S22] GDPR Art. 12(3), via https://gdpr-info.eu/art-12-gdpr/ (unofficial mirror).
- [S23] GitHub Docs, Webhook events and payloads (`github_app_authorization`):
  https://docs.github.com/en/webhooks/webhook-events-and-payloads#github_app_authorization
- [S24] GDPR Art. 20, via https://gdpr-info.eu/art-20-gdpr/ (unofficial mirror).
- [S25] GitHub Docs, About Dependabot security updates:
  https://docs.github.com/en/code-security/dependabot/dependabot-security-updates/about-dependabot-security-updates
- [S26] GitHub Docs, About secret scanning:
  https://docs.github.com/en/code-security/secret-scanning/introduction/about-secret-scanning
- [S27] GitHub Docs, Requiring 2FA in your organization:
  https://docs.github.com/en/organizations/keeping-your-organization-secure/managing-two-factor-authentication-for-your-organization/requiring-two-factor-authentication-in-your-organization
- [S28] CISA, Secure by Design: https://www.cisa.gov/securebydesign
- [S29] RFC 9116, A File Format to Aid in Security Vulnerability Disclosure (April 2022):
  https://www.rfc-editor.org/rfc/rfc9116.html

Not fetched: the official texts of the DSA and CRA on EUR-Lex (blocked as in S2). Not researched: non-EU breach
laws, tax record-keeping periods.
