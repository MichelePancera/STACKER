# Resolving the adversarial review of the web-app plan

Written 2026-10-03. Covers every finding from the six reviews (`attack_sec-secrets.md`, `attack_sec-injection.md`,
`attack_cost.md`, `attack_complexity.md`, `attack_migration.md`, `attack_consistency.md`). Applies to
`tech_plan.md`, `tech_sync_addendum.md`, `ui_synthesis.md`, `ui_sync_addendum.md` and `checklist.md`.

**What this file is.** Part 1 gives one decision per finding. Parts 2-5 are the amended deltas: architecture,
roadmap, checklist, and Michele's decisions. Part 6 is the cost-per-user table. Nothing in the repo was changed, no
pipeline was run and no paid call was made.

**Labels.** *Fact* means read in a file (file:line given). **UNVERIFIED** means not checked. **ESTIMATE** means
arithmetic or judgement. Web facts give a URL and the access date (2026-10-03).

**What I checked myself** (the brief asked me to check the medium/low findings, which were not independently
verified):
- Repo, master `460e403`:
  - `agents/pricing.py:51` still has Sonnet 5 at $3/$15.
  - `agents/backend.py:314,833`: 6 retries, `max_tokens` 64000.
  - `agents/question_bank.py:2220` has the literal-substring import-safe guard.
  - `agents/concierge.py:517-522`: branch create, delete and merge are gated by prompt text only.
  - `agents/concierge.py:884` → `planned_authoring.py:1066`: `resume_branch` goes to git unvalidated.
  - `agents/question_model.py:401,452` and `ui/interactive_preview.py:210`: plain `ElementTree.fromstring`.
  - `agents/concierge.py:174,177,283`: the prompt says "does not put anything into Moodle", "Full repo admin power"
    and "no Moodle credentials".
  - Nothing writes `gitsync_category.xml` (only exclusion rules at `question_bank.py:262,288`).
    `bank_tools/check_import_safe.py:67-68` hard-codes both layouts.
  - Four modules chain on `builtins.input`: `input_capture.py`, `settings_command.py`, `turn_bridge.py`,
    `ui_bridge.py`.
  - `ui/navigation_row.py:62-68` matches a record's bank by `bank_root`.
  - `requirements.txt:9,15`: anthropic 0.112.0 and openai 2.38.0. The file's own comment says newer major versions
    1.11 and 3.23 existed on 2026-10-02.
  - `agents/app_service.py:98`: the run reads model and effort from the session's settings on every call.
- Plan files:
  - `tech_plan.md:338` (webhooks off), `:365` (the installation-token push fallback), `:466-467` (BYOK "never money").
  - `tech_sync_addendum.md:150-160` (worker environment, concurrency 1), `:288-316` (preview rules), `:457-470` and
    decision 53 (lock).
  - `ui_sync_addendum.md:852` ("if anyone's key allows"), `:238` (installs "1.2.1"), `:649,659` ("used in 1 quiz",
    UNVERIFIED there).
  - `gitsync_src/version.php:35` (`release = '1.2.0 for Moodle 4.1+'`).
  - `research_preview_proxy.md:152,180,210` (preview_id *is* the hash; plots use "same + unguessable name"; the token
    is bound to its allowed ids).
- The Anthropic price page (https://platform.claude.com/docs/en/about-claude/pricing, accessed 2026-10-03):
  - Sonnet 5 is $2/$10, and footnote 3 says the $3/$15 increase "will not occur".
  - Sonnet 5.5 is $2/$10. Opus 5.5 is $4/$20, with cache hits at 0.05x.
  - Claude 4.6+ includes the 1M context "at standard pricing".
  - `inference_geo: "us"` costs 1.1x, and the 4.7+ tokenizer gives "approximately 30% more tokens".
  - So decision 6 is **closed**.

---

## 0. The amendment in twelve lines

1. **Ship the minimum viable hosted system (MVHS) as phase 2.**
   - One VM; managed Postgres; one FastAPI process with `InProcessRunHost`; the STACK-API; the preview proxy.
   - Sync worker and egress proxy only after spike S1 passes **and** a real Moodle admin issues a token.
   - Everything else waits for a written trigger (R2).
2. **Managed Postgres from the first hosted day.** This drops pgBackRest, WAL, the never-changeable passphrase and
   the phase-3 cutover. We keep one encrypted nightly dump at another provider (A5).
3. **The restore drill never runs on staging.** It decrypts only a canary row. Staging has its own key (A4).
4. **The sync worker never writes user values into PHP.** A fixed `config.php` reads a JSON file, and the PHP child
   runs as its own user (A1). This was the one critical security finding.
5. **Moodle sync correctness fixes before any sync code ships:**
   - per-choice manifest rules when applying a Bring draft (C1);
   - a git identity for the CLI plus manifest checks after `createrepo` (H2/F7);
   - soft Stop plus reconciliation after any run that did not finish cleanly (H3);
   - previews that include a pending recovery or record (A10).
6. **The tenant model is written down now.** RLS plus per-service roles go in before customers (A3).
7. **Questions get a server UUID**, not a path hash (A11). Before the first question route ships in phase 0.
8. **Seams before the hosted work**, so Streamlit and terminal behaviour stay exactly as today:
   - hosted mode is set in code;
   - a bank registry on the Session;
   - session hooks for events, usage and locks;
   - file leases;
   - test rails in `conftest.py` (A12, A14).
9. **Phase 1 builds the chosen teacher_first UI**, not a React copy of the Streamlit dev UI. Ten design items that
   had no work line are now scheduled (R3).
10. **The Concierge is bound to one bank per sitting.**
    - `edit_issue` needs a click token.
    - Branch tools are out of the hosted product.
    - `resume_branch` is checked in code (A9).
11. **Cost guards:**
    - caps on file pages read per call and per sitting;
    - an optional per-sitting budget for BYOK users, which the user sets;
    - a retry budget per logical call;
    - `pricing.py` corrected;
    - the free trial is BYOK (A16, D-36).
12. **Honest sizes.** Recomputed from the plan's own rows plus the unscheduled work: about **120-210 sessions**
    (ESTIMATE), plus about 0.5-1 session a week of operations from the first hosted day, plus outside waits (lawyer,
    Moodle admins, gitsync upstream). The plan gives **no delivery date**. Re-plan after phase 0 from measured
    sessions (R1).

---

## 1. Decision on every finding

Columns: **Sev** is the severity after verification (for unverified items, my own after checking). **Decision** is
Accept / Partly / Reject / Refuted. **Change** points to a delta in parts 2-5.

### 1.1 Confirmed serious (39): all accepted, most in the verifier's smaller form

| ID | Sev | Finding | Decision | Change |
|---|---|---|---|---|
| sec-secrets:S1 | critical | User token/URL interpolated into `config.php` → code execution in the sync worker | **Accept** (verifier's better fix: fixed config.php + JSON, soft token check, separate UID, payload test) | A1, C-SEC-11 |
| sec-secrets:S2 | medium | KEK and all-tenant role in every decrypting process; env inheritance | **Accept** phased (Docker-secret KEK only in 3 services, core 0, swap, `question_bank.py:799` into `run_git`, subprocess `env=` test, option-C text fixed; per-service KMS identity at the KMS step) | A2 |
| sec-secrets:S3 | medium | Restore drill puts prod KEK + data on staging | **Accept** (drill on prod side, canary row, staging own KEK + start guard) | A4, C-BAK-7 |
| sec-secrets:S5 | medium | Shared egress IP launders stolen tokens through our app | **Accept** better fix (global HMAC fingerprint unique on host+path, denylist kept after wipe, breach step 3 rewritten, admin text honest) | A8 |
| sec-secrets:S6 | medium | Long-lived preview document + multi-id token | **Accept** better fix (one iframe and one token per preview_id, sandbox attr, parent message checks, no inline script in the shell, MathJax Safe, STACK-JS CSP as open item) | A6 |
| sec-secrets:S7 | medium | Sentry captures request bodies by default | **Accept** (`max_request_body_size="never"`, canary in a failing PUT, 422 `input` dropped on secret routes; exact-value registry as an extra) | A7, C-MON-1/9 |
| sec-secrets:S8 | medium | RLS only on uploads, no tenant model, workers read across tenants | **Accept** better fix (two ownership columns, SECURITY DEFINER claim functions, three roles, catalogue test; columns now, RLS before phase 3) | A3, C-SEP-3 |
| sec-injection:H2 | medium | Exfiltration sinks (edit_issue, cross-bank Concierge, PR body) | **Accept** better fix (one bank per sitting, edit_issue under click token, server-templated PR body, upload disclosure, explicit preview CSP, tests) | A9, A6 |
| sec-injection:H5 | low | Token in child argv on every Moodle-5 export; plan text wrong | **Accept** (correct §5.3, PHP child own UID, core dumps off, test `-w` in S1, keep upstream PR) | A1, A10.8 |
| cost:F5 | medium | No cap on file pages read; hold uses fixed 260K | **Accept** (≈10 pages / 15-20K tokens per call, ≈60K per sitting in code, hold from registry context limit, vision re-read BYOK-only) | A16.1 |
| cost:F6 | medium | Free tier has no amount, contradicts ABU-5, below Sonnet-class floor | **Accept** (wording: BYOK trial REC; metered trial alternative with a lifetime cap) | D-36, C-ABU-5 |
| complexity:F1 | high | More moving parts than one non-coding operator can run | **Accept**: MVHS as phase 2, runbook-before-component rule, named triggers, sweeper outside runners; RunHost choice made an explicit decision | R2, A15, D-63 |
| complexity:F3 | medium | Same as S3 | **Accept** (merged with S3) | A4 |
| complexity:F4 | medium | No plan for production access | **Accept** better fix (`ops` SSH user with forced-command scripts, read-only `support` role, KEK out of the deploy user's reach, consented support bundle, Claude Code deny rules) | A2.3, C-OPS-1, D-64 |
| complexity:F7 | medium | createrepo's silent commit failure → new version of every question | **Accept** (same as consistency:H2; merged) | A10.2 |
| complexity:F9 | medium | DB tests skip silently when Docker is down | **Accept** (REQUIRE_DB in CI with a Postgres service, deploy only from green CI, loud local banner) | A14.1 |
| complexity:F5 | medium | Three code versions on one schema | **Accept** better fix (written expand/contract rule incl. constraint tightening, `requires_drain` guard in the deploy script, rule copied into CLAUDE.md later) | A13 |
| complexity:F8 | medium | Egress IP is a promise to every admin | **Accept** better fix (reserved IP never released, start-up self-check, spike alert, second IP if Moodle's field takes a list, plain wording) | A10.9 |
| complexity:F2 | medium | Self-run Postgres then cross-provider migration | **Accept** (managed Postgres at the same provider from day one; keep our own encrypted dump; ask Scaleway about PITR/PG18) | A5, D-16, D-21 |
| complexity:F16 | medium | Totals leave out most of the work | **Accept** (recomputed headings, unscheduled checklist code items and screens added as rows, ops line, no date) | R1, R3 |
| migration:M1 | medium | `HOSTED=1` fails open; image could include `.env` | **Accept** (hosted mode set in code by server entry points, `PLATFORM_*` key names, start-up refusal, `.dockerignore`, test) | A12.1 |
| migration:M2 | medium | Migration ignores open branches; two layout sources | **Accept** better fix (list open drafts first, merge-time path check, verify() flags old-root files, config message; reconcile QS10) | A12.7 |
| migration:M3 | medium | In-memory leases across Streamlit/web/live-test | **Accept** better fix (lease file + per-clone lock in phase 0, sweep grace period, or separate `WORKSPACE_ROOT` for the web app) | A12.6 |
| migration:M4 | medium | gh→RepoHost big-bang, 11 tests fake gh via `_run` | **Accept** better fix (pure-move `GhCliRepoHost` first, `run_git(creds=None)` = ambient, guard tests rewritten as explicit assertions) | A12.2 |
| migration:M5 | medium | Banks per user have no path into the agents | **Accept** better fix (`Session.banks` registry, raise when hosted and unset, `ensure_clone` in RunHost/bank open, cross-user enum test) | A12.3 |
| migration:M6 | medium | Postgres creeping into `emit`, backends, `merge_pr` | **Accept** better fix (three optional session hooks, `agents/` never imports a DB driver, grep guard test) | A12.4 |
| migration:M7 | medium | Default suite and affected_tests stop checking new code | **Accept** better fix (db marker summary + affected_tests exit code, prompt-driver split, OpenAPI snapshot, Alembic drift test) | A14.1-4 |
| migration:M8 | medium | No conftest rails for new side effects | **Accept** better fix (dotenv no-op + sentinels, socket-level block, `_test` DB name guard, standing rule) | A14.5 |
| migration:M9 | medium | ref_id = hash(path) not stable | **Accept** better fix (server UUID in a `questions` table, past paths, rename reconciliation) | A11 |
| consistency:C1 | high | Unticking in a Bring draft silently records Moodle's edit | **Accept** better fix (per-choice manifest rules; keep the untick; one test per case) | A10.1 |
| consistency:H1 | high | teacher_first UI has no build phase; 10 items unscheduled; repo creation default | **Accept** better fix (phase 1 builds the ui_synthesis screens; mapping table; S2 defaults to "Use a bank I already have"; repo-creation permission into the phase-2 spikes) | R3, D-70, D-71 |
| consistency:H2 | medium | createrepo commit fails in empty env | **Accept** (identity via run_git env helper, post-createrepo manifest check, "link incomplete" preview state, test in the real container) | A10.2 |
| consistency:H3 | high | Stop is a kill; kill window can duplicate in Moodle | **Accept** better fix (soft stop on the next `.tmp` line, progress from `.tmp`, reconcile after any unclean run, three tests) | A10.3 |
| consistency:H4 | medium | Branch protection needs admin; record push can be refused | **Accept** better fix (drop the API protection rec, detect protection at link, `pending_record` + `record_pending` state, preview on main+pending) | A10.5, D-75 |
| consistency:H5 | medium | Path-derived ids, leases, selections | **Accept** (merged with M9; phase 0) | A11 |
| consistency:H6 | medium | Checklist still says "no network call to Moodle"; missing kill switch etc. | **Accept** better fix (apply addendum §12.2 + MDL-1..6, plus five items: sync kill switch, DEL-3 order, data-map row, INC-4 forwardable paragraph, ABU-6/S14 wording) | C-list |
| consistency:H7 | medium | Contradictory open decisions | **Accept** better fix (cross-reference table, reconciliation recommendations, a "before 1b" group) | D-reconcile |
| consistency:H8 | medium | Sync in phase 1 before its foundations | **Accept** better fix (`BankRemote`: worker never holds repo credentials; `bank_locks` in local Postgres from phase 1; KeyWrapper as a phase-1 item; phase-1 real-Moodle token note) | A10.6 |
| consistency:H9 | medium | Admin message asks for core functions | **Accept** better fix (line 5 moved to "later, after DPIA"; "don't add other functions" sentence; M2 paste-only; no probe) | A10.7 |

### 1.2 Refuted (13): no change from the finding itself

| ID | Why refuted (short) | Residue, handled where |
|---|---|---|
| sec-secrets:S4 | gitsync's delete runs Moodle core's `question_require_capability_on(...,'edit')` per question (core `helper.php`, MOODLE_401_STABLE and main, accessed 2026-10-03 by the verifier). The token cannot delete outside courses the teacher edits. | Wording only: the admin letter's "listing" may be slightly wider than "courses I can edit" (UNVERIFIED). `ui_sync_addendum.md:263` softened to match `tech_sync_addendum.md:372` |
| sec-injection:C1 | A hostile Moodle can only steer actions against itself. Deletes are keyed on our committed manifest, and Moodle-sourced delete prompts are always answered "n" (UI §M6). | `tech_sync_addendum.md` §3.3 row 3 contradicts UI §M6: always answer "n" (A10.4) |
| sec-injection:C2 | The three push-to-main tools are out of the hosted product; the check uses `BankLayout.root_folder`, not a literal `top/`; the delete preview catches merges. | Dev-only: `merge_branch_to_main` doesn't check gitsync deletes; the preview catches it. No change |
| sec-injection:C3 | Git allows https only (`protocol.allow=never` + https), so no metadata over http. Phase-2 repo host is github.com only. Plot names come from STACK, from our fixed upstream. | Forgejo base URLs: operator-enrolled only, with scheme rule + private-address refusal (A10.6 note); plot-name regex as cheap hardening (A6) |
| sec-injection:H1 | ABU-1 already requires a code-checked click token for issue, branch and PR creation and for merge (`checklist.md:868-874`). | `edit_issue` is not named → added (A9). "The user's own message" isn't verifiable in code → token only (A9) |
| sec-injection:H3 | The design fails closed (worker network's only exit is the proxy); the SSRF suite already planned. | Name `internal: true`; test a direct connection from inside the worker; proxy dials the vetted IP (A10.10) |
| sec-injection:H4 | Both preview options keep teacher HTML off the app origin; plots are not `ACAO:*`; the token is narrow. | Guardrail: never `allow-same-origin` together with `allow-scripts` on a srcdoc frame (A6) |
| sec-injection:H6 | The probe and "Test connection" already go through the proxy by name (`tech_sync_addendum.md:170-171,180,423`); the deny-list doesn't depend on the allow-list. | The web process's Moodle client is the one httpx client with `proxy=`; SSRF suite runs through the Test-connection route (A10.10) |
| cost:F1 | Credits are spent per model call (`credits_charged` per usage_event, `tech_plan.md:816,820-822`), so redo loops cost the buyer, not us. | Rename "question credits" in decision 40 so nobody later sells flat per-question credits (D-40) |
| cost:F2 | Charging point is each request's settlement (`tech_plan.md:457-463, 836-839`); Stop affects only the in-flight request. | Same rename (D-40); decision 42 says "the stopped request only" |
| cost:F3 | Plan already has L8/L10, the `reasoning_tokens` column, the regression test and the open question (`tech_plan.md:800,802,812,1110,1178`); no price is set from the undercounted numbers. | L8 reworded "very likely" (the repo's own probe shows it); a free check for Michele (compare xAI console spend for 2026-10-01/02 with the journal); `log/2026-09.md:584` needs a correction entry (A16.3) |
| cost:F4 | The "+30%" markup is a strawman; pricing is open and gated by TAX-4 with the accountant. | Part 6's floor table becomes the input to TAX-4 (C-TAX-4) |
| complexity:F6 | Decisions 51 and 58, version detection, the weekly release watch and the "exit 0" handling already cover it; §16.1 flags the burden. | One roadmap line: recurring cost per gitsync release, plus a written upgrade procedure (R1 ops line, A15.4) |

### 1.3 Medium/low, not independently verified (43): checked by me

| ID | My sev | Finding | Check | Decision | Change |
|---|---|---|---|---|---|
| sec-secrets:S9 | medium | Team workspaces outlive GitHub permission; editor swaps workspace key | Webhooks off (`tech_plan.md:338`); installations "re-checked regularly" (`:377`), no cadence; key ownership not restricted (`:297-300`). Holds, but only once teams ship (phase 3). | **Partly** | Re-check repo permission at sitting start and bank open (TTL 15 min), delete clone on 401/404; only owners set workspace keys, change audited and shown ("Paid with Ana's key"); turn on installation/authorization webhooks before teams ship. All in the phase-3 teams row (A18) |
| sec-secrets:S10 | medium | "All repositories" installs; App private key on runners if the fallback ships | Fallback exists (`tech_plan.md:365`), where it is minted is unstated. Holds. | **Accept** | Read `repository_selection`; warn on "all"; list only bank-shaped repos. Installation tokens minted only in the web process, per call, one repo, least permissions, after re-checking the user's permission; never on runners or the sync worker. Revoke on disconnect and deletion (`DELETE /applications/{client_id}/token`, auth UNVERIFIED item 13) (A18) |
| sec-secrets:S11 | medium | Committed manifest is untrusted input steering deletes | Preview has both `delete_candidate` and `removed_in_moodle` and never checks a manifest qbe id against the linked context (`tech_sync_addendum.md:303-310`). Core capability check (S4) limits it to courses the teacher can edit, but that can be another course. | **Accept** | A qbe id not in the linked context's `get_question_list` reply is never offered for delete/import; a manifest changed by a commit other than our bookkeeping commit blocks the sync until confirmed; agents and the hand editor refuse to write `*_question_manifest.json` (A10.4) |
| sec-secrets:S12 | medium | Keys pasted into chat or uploads | Nothing in plan or checklist. | **Accept** | Before a reply or upload text is persisted or sent: known prefixes (`sk-ant-`, `xai-`, `sk-or-`, `ghp_`, `ghu_`, `ghr_`, `github_pat_`), exact match against the user's stored secrets, 32-hex next to "token/key". Refuse with "This looks like a key. Add it in Settings; it was not sent." (A7) |
| sec-secrets:S13 | medium | Operating production via Claude Code puts secrets into transcripts | Same gap as complexity:F4. | **Accept** (merged) | A2.3; plus: Michele types the KEK himself in a break-glass step, never the agent; privacy notice names operator access (lawyer, UNVERIFIED) |
| sec-secrets:S14 | low | Hand-edit fix covers only paths, not branch/layout/pr_url | `tech_plan.md:590-593` resolves folder from (user, bank, branch); branch source unstated. | **Accept** | Whole record looked up by (run_id, seq); client sends only XML + field diff; refuse branch = default branch (A19) |
| sec-secrets:S15 | low | Plots public by content hash, outside erasure | `research_preview_proxy.md:180` "same + unguessable name"; `<img>` sends no Bearer, so the name is the credential. | **Partly** | Plot name = HMAC(workspace secret, content); `Cache-Control: private, max-age=900`; cache TTL so erasure is reached by expiry. No signed path segments (A6) |
| sec-injection:M1 | low | Untrusted XML parsed with plain ElementTree | Confirmed at `question_model.py:401,452`, `interactive_preview.py:210`. Python's ElementTree does not fetch external entities; billion-laughs is limited in expat ≥2.4.1 (Python docs, from memory, UNVERIFIED today) → DoS at worst. | **Partly** | One `parse_untrusted_xml()` helper that rejects DOCTYPE, used by every route that parses bank/Moodle XML; check the image's expat version (A17) |
| sec-injection:M2 | low | write_repo_file guard keys on a literal substring | Confirmed `question_bank.py:2220`. The tool is out of the hosted product, so it is a dev-tool gap. | **Partly** | Detect by parsing (`question` with `type="stack"`), and run the import-safe check inside the function, failing the write (A17) |
| sec-injection:M3 | — | preview_id = content hash lets anyone with the XML render it | Having the XML already discloses everything a render would. Tokens list only ids issued to that user (`research_preview_proxy.md:210`). | **Reject** | No change; S6's one-id-per-token rule makes it moot |
| sec-injection:M4 | medium | Issue bodies reach the Concierge unmarked | Covered by H2 + H1 changes. | **Accept** (merged) | A9: mutating tools gated by code; prompt wrapping done but never counted as the control |
| sec-injection:M5 | medium | Same as sec-secrets:S5 | — | **Accept** (merged) | A8, plus the code-enforced binding token → link → workspace → requesting user |
| sec-injection:M6 | medium | `resume_branch` and `relative_path` from the model reach git | Confirmed: `concierge.py:884` → `planned_authoring.py:1066` → `resume_editing_session` with no check. | **Accept** | Validate both in code against `list_unfinished_sessions` for the resolved bank and files under its root before any git op; test (A9) |
| sec-injection:L1 | low | Redaction regexes unverified | Overlaps S7. | **Accept** (merged) | Exact-value scrub first, shape regex as backstop, one real-shape sample per provider (A7) |
| sec-injection:L2 | medium | Branch create/delete are model-driven | Confirmed `concierge.py:517-522,912-922`: gate is prompt text. `delete_repo_branch` can destroy unmerged work. | **Accept** | Hosted drop set grows to five tools (adds `create_repo_branch`, `delete_repo_branch`); in Streamlit they stay (A9, D-9) |
| cost:F7 | medium | Price table wrong | **Verified by me** on the Anthropic page (see top). `pricing.py:51,104` confirmed. | **Accept** | Close decision 6: Sonnet 5 $2/$10, add Sonnet 5.5 and Opus 5.5, per-model cache-read multiplier, test in the same change; re-baseline README "about $0.50" and hold figures; monthly re-check becomes a dated CI warning (A16.2) |
| cost:F8 | medium | Retries and night deploys bill us | Confirmed `backend.py:314,833`. In BYOK it bills the teacher. | **Partly** | Retry budget per logical call (stop after 2 attempts that each returned ≥50% of `max_tokens`); provider-incident breaker pauses new sittings; with InProcessRunHost (D-63) deploys are drained at the measured quiet hour. "Resumes we cause are free" only matters for metered (phase 4 note) (A16.4) |
| cost:F9 | medium | BYOK has no money limit | `tech_plan.md:466-467` confirmed. A limit the teacher sets is not a running cost display. | **Accept** as a decision | D-66: an optional per-sitting budget in Settings, enforced by `check_budget()` from list prices |
| cost:F10 | medium | Sync worker serial and unthrottled | `tech_sync_addendum.md:154-158` confirmed (concurrency 1, 15 min). | **Partly** | One export-preview per bank per 10 min, cached tree reused; tmpfs size cap with disk fallback; queue position in plain words; worker count from the load test (A10.11) |
| cost:F11 | medium | Hosting per user at small N; RAM doesn't fit 8 GB | ClamAV is already phase 3 (`tech_plan.md` phase table), so the 8 GB problem is mostly phase 3. Hetzner availability is the cost reviewer's fetch, not mine. | **Partly** | Measured RAM budget per container + `mem_limit` on each (A15.3); pricing floor from the 10-user cost goes to D-41 |
| cost:F12 | low | STACK-API capacity per process | Plan has per-user in-flight caps; no CPU-seconds count. | **Partly** | Record Maxima CPU-s per user as a `stack_check` dimension; soft cap only if abuse appears; `/test` slots from the load test (A16.6) |
| cost:F13 | low | Transcript/backup growth | `tech_plan.md:154` truncates thinking to 800 chars in durable events; full XML per preview event. | **Accept** | Store the XML only when it changed from the previous round (hash otherwise); confirm thinking excerpts are covered by retention (A16.7) |
| cost:F14 | low | Free e-mail tier's 100/day cap | Resend figure from the cost reviewer. | **Accept** | One alert per incident (dedupe); alert mail separate from user mail (A15.5) |
| complexity:F10 | medium | Watchers inside the processes they watch | `bank_locks` sweeper not placed; runs sweeper in runners. | **Accept** | One maintenance loop in the web process with its own heartbeat; one tested lease module for every claim/expiry (A15.2) |
| complexity:F11 | medium | DbRunHost for 3-5 users | Real; trades zero-downtime deploys. | **Accept as decision** | D-63 (REC InProcessRunHost for invited users, trigger for runners) |
| complexity:F12 | medium | Strict sync lock blocks a team bank | Decision 53 confirmed. The sync reads `main` in its own clone; merges already take `bank_locks`. | **Accept as REC change** | D-53 REC becomes "lock merges and syncs against each other only", flagged because it reinterprets Michele's rule |
| complexity:F13 | medium | VMs too small; uploads heavy for unmeasured value | ClamAV/Docling/TEI already phase 3; value of uploads is a product call. | **Partly** | `mem_limit` everywhere (A15.3); test Moodles on Michele's machine, not staging; uploads v1 scope as D-73 |
| complexity:F14 | medium | Fail-closed isolation depends on one Compose setting | Same residue as injection:H3. | **Accept** | Deploy-time smoke check inside the worker container (direct connect fails; proxy refuses 169.254.169.254) (A10.10) |
| complexity:F15 | medium | 62 decisions for an owner who wants fewer loops | Fits Michele's "reduce confirmation loops" rule. | **Accept** | Part 5 splits decisions into ~15 owner decisions and technical defaults adopted unless he objects (D-74) |
| complexity:F17 | medium | Upgrade treadmills without owner | SDK versions confirmed from `requirements.txt:1-15` comment. | **Accept** | `UPGRADES.md` table + monthly scheduled check opening one PR; "Checked with STACK x.y" on the preview; small frontend dependency list (A15.4) |
| migration:M10 | medium | InProcess vs DbRunHost semantic differences | `app_service.py:98` confirms live settings mid-run. If D-63 keeps InProcessRunHost, most of this waits. | **Partly** | Now: orphaned `working` runs marked `interrupted` at FastAPI start; seq defined per sitting. With DbRunHost: a `settings` command + a parity test through both hosts (A12.8) |
| migration:M11 | medium | Display rules copied; navigation matches `bank_root` | Confirmed `ui/navigation_row.py:62-68`. | **Accept** | Display rules to `agents/display.py` in phase 0 with Streamlit rendering from it; records stamped with bank id at emit; navigation matches on the id; paths stripped only in the projection (A12.9) |
| migration:M12 | medium | Shared prompts lie to one front end | Confirmed `concierge.py:174,177,283`. | **Accept** | A `Capabilities` record on the Session drives the tool list and the prompt's capability lines; the wording is co-written with Michele (memory rule), scheduled in phase 0 before the first billed API sitting (A12.10) |
| migration:M13 | medium | Live-test harness can't drive the API; ask_user breaks four input layers | Four layers confirmed. | **Accept** | `run_live_test.py --via-api URL` in phase 1 (not phase 0: no hosted-only behaviour exists yet); when `ask_user` is built, port the four layers to one InputChannel in the same change, with a replayed `.inputs.json` test (A12.11) |
| migration:M14 | medium | CSV and ledger disagree | Real (L1-L3 in the plan). | **Accept** (merged with M6) | One per-attempt `UsageEvent`; CSV journal and ledger are two sinks; new CSV columns appended at the end (A12.4) |
| migration:M15 | medium | Version skew incl. `banks.layout` rename | Overlaps complexity:F5. | **Accept** (merged) | A13 rule + spelled-out expand/contract for `banks.layout` |
| migration:M16 | medium | Decision 60 before agents stop choosing paths | Confirmed: no writer of `gitsync_category.xml`; `check_import_safe.py:67-68` hard-codes layouts. | **Accept** | Decision 60 gated (D-60); `place_new` writes the category file; drift test covers `bank_tools/` and `tools/`; `check_import_safe` gets roots from the driver (A12.12) |
| consistency:M1 | medium | Strict lock blocks "Add to bank → Send" | Same root as complexity:F12. | **Accept** (merged) | D-53 |
| consistency:M2 | medium | After a stopped send, our own sends show as conflicts | Real given `tech_sync_addendum.md:300` and recovery kept only in `recovery_blob`. | **Accept** | The preview applies a pending recovery (and pending record, H4) to the manifest before classifying; test "stop after k of n" (A10.3) |
| consistency:M3 | medium | Worker's only exit is the Moodle proxy but it must push | Removed by H8's `BankRemote`: the worker never talks to the repo host. | **Accept** (handled by A10.6) | Forgejo destinations get their own proxy class later (A10.6 note) |
| consistency:M4 | medium | A colleague's token is spent on my page view | Confirmed `ui_sync_addendum.md:852`. | **Accept** | Never decrypt a token for another user's request; show only checks run by their owner (`checked_by`) or "Moodle not checked" (A10.12) |
| consistency:L1 | low | 1.2.1 vs 1.2.0 naming | Confirmed `version.php:35` vs `ui_sync_addendum.md:238`. | **Accept** | A `gitsync_versions.json` mapping version int, tag and release string; admin text shows both (A10.13) |
| consistency:L2 | low | Leftover copy (quiz-usage column, build check per preview, `tech_plan.md:100`) | Confirmed `tech_plan.md:100`, `ui_sync_addendum.md:659` (UNVERIFIED there). | **Accept** | Drop the "used in N quizzes" column until a source is verified; build check only on changed questions inside the worker `/test` share; apply the addendum's §13 edits to `tech_plan.md:100` (A10.13) |

---

## 2. Architecture deltas

Each delta names the plan section it amends and the findings it closes.

### A1. Sync worker configuration: no generated code (S1, H5) → `tech_sync_addendum.md` §2.2, §5.3

1. **A fixed `cli/config.php` ships in the image.**
   - It reads `json_decode(file_get_contents(getenv('GITSYNC_RUN_CONFIG') ?: './run_config.json'), true)` and sets
     `$moodleinstances`, `$token` and `$instance` from it.
   - `$usegit`, `$useyaml`, `$usefragments`, `$usecontinue`, `$manifestpath` and `$ignorecat` are hard-coded in the
     fixed file, never taken from a user.
   - Python writes only `run_config.json` (0600, tmpfs) with `json.dump`.
   - Never put JSON inside a PHP double-quoted string: PHP still interpolates `{${...}}` there.
   - gitsync's scripts `require_once('./config.php')` (`gitsync_cli/importrepotomoodle.php:27`), so the fixed file
     lives in each version's `cli/` folder at image build.
2. **Extra checks on input.**
   - A token must match `^[0-9a-f]{32}$`. This is a soft check: the plain-words error invites a bug report, because
     the token format is UNVERIFIED for all Moodle versions.
   - The URL path is stored percent-encoded.
   - The nickname is server-generated, `^[a-z0-9-]{1,40}$`.
3. **The PHP child runs as its own unprivileged UID.**
   - It cannot read the parent's `/proc`, Postgres credentials or the KEK.
   - The Python parent holds only the one decrypted token handed over at claim.
4. **`ulimit -c 0`; no process accounting.** §5.3's "v1 does no quiz flows" justification is deleted. Text: "on
   Moodle 5 every export or creation from Moodle runs a child with the token in its command line
   (`exportrepofrommoodle.php:161-164`, `createrepo.php:214-216`); containment is one sync per container, a
   per-container `/proc` and a separate UID".
5. **Spike S1 adds:**
   - whether `-w` (subcall) avoids the quiz-structure child for qbank modules;
   - what our worker must then do itself (clean-tree check, commit).
6. **Regression test in the same change.**
   - Payloads: `'`, `"`, `\`, `?>`, newline, `${`, `{${system('id')}}` in the token, the URL path and the nickname.
   - Assert that `config.php` is byte-identical to the shipped file and that the payload never runs.

### A2. Where secrets live, and how production is reached (S2, S13, complexity F4) → `tech_plan.md` §4.4, §5.2, §10.2; addendum §2.1

1. **Phase 2:**
   - Each Compose service gets an explicit environment list, with no shared `env_file`.
   - The KEK is a Docker secret file mounted only into web, runner (if any) and sync worker. It is never in STACK-API,
     goemaxima, ClamAV, ingestion or Postgres.
   - The KEK is read once into the `KeyWrapper` and never placed in `os.environ`.
   - `ulimits: core: 0` on those services; host swap off or encrypted.
   - Under hosted mode (A12.1) no `load_dotenv`; `.dockerignore` excludes `.env*`.
2. **Subprocess environments.**
   - `question_bank.py:799` (`git cat-file --batch`) joins the `run_git` rewrite.
   - A hosted-mode test spies on `subprocess.run`/`Popen` and fails on any call without an explicit allow-listed
     `env=`.
3. **Production access** (new §10.2 paragraph "Production access"):
   - Claude Code never uses the deploy user. The deploy user is in the docker group, which is root-equivalent, so a
     Docker secret does not protect against it.
   - Debugging goes through an `ops` SSH user whose `authorized_keys` forced command runs only these scripts:
     `status`, `logs <id>`, `sync-run <id>`, `deploy <sha>` and `migrate up` (no downgrade; roll back by redeploying
     the previous image).
   - The scripts use a read-only `support` DB role, which reads ids and metadata. Content is read only through a
     function that writes `audit_log` (SEC-5/MON-10).
   - Repo `.claude/settings.json` deny rules block `ssh`/`psql` to production except through `ops`, and block `cat
     .env`, `env`, `docker inspect` and `/proc/*/environ` on production hosts.
   - Michele types the KEK himself in break-glass steps (`read -s`), never the agent.
   - "Send this sitting to support": with the teacher's tick, it exports redacted events and, only if ticked, a
     replay cassette (`agents/replay_backend.py`). Most bugs are then reproduced locally.
4. **Addendum §2.1, option C:** the rationale changes to PHP and Moodle-egress isolation. State plainly that, until
   KMS, the KEK gives the same all-tenant reach in web, runner and sync worker.
5. **At KMS** (trigger: the first paying customer, or a contract that demands it):
   - one KMS identity per service;
   - web encrypts only, workers decrypt only, with an encryption context (tenant, provider, row);
   - the sync worker gets its own DB role (A3).

### A3. Tenant model and database roles (S8) → `tech_plan.md` §3; `checklist.md` SEP-3

- **Before the phase-2 schema** (columns are costly to add later):
  - Content rows carry `workspace_id`. Credential rows carry `user_id` (a workspace-owned `provider_credentials` row
    uses `workspace_id`).
  - `workspace_id` is copied onto `run_events`, `run_commands`, `selections`, `sync_runs` and `sync_items`, so every
    policy is a plain column comparison.
- **Policies.** Two shapes, `app.workspace_id` and `app.user_id`, each set with `SET LOCAL` and wrapped in
  `nullif(...,'')`. This replaces SEP-3's single `tenant_id`.
- **Claims.**
  - One SECURITY DEFINER function per queue (`claim_next_run()`, `claim_next_sync()`). It does the SKIP LOCKED claim
    and returns only the job id plus `user_id`/`workspace_id`.
  - The worker then sets them and reads everything else under forced RLS.
  - These functions are the only RLS bypass.
- **Roles.** `web`, `runner` and `sync`: non-owner, no BYPASSRLS.
  - `sync` has grants only on the sync tables, `moodle_sites`, `moodle_tokens` and `repo_connections`.
  - `runner` has no grant on `moodle_tokens`.
- **Tests.**
  - A catalogue test of which role can SELECT each credential table.
  - With no tenant set, every role sees zero rows on every tenant table.
- **Phasing.**
  - Phase 2 (invited users): application ownership checks plus the IDOR suite.
  - Phase-3 "Done when": RLS plus roles. With InProcessRunHost (D-63) only `web` and `sync` exist at first.

### A4. Restore drill (S3, complexity F3) → `tech_plan.md` §10.4; `research_hosting.md:175`; `checklist.md` BAK-7

- The drill never runs on staging.
  - With managed Postgres (A5): restore into a temporary managed instance in the production provider account,
    checked, then deleted.
  - Fallback: a throwaway container on an internal network on the production VM, removed in `finally:`.
- It decrypts only a **canary row**: a synthetic user whose fake key (MON-9's `sk-ant-TEST...`) went through the
  normal envelope path.
  - Compare a fingerprint and never print the plaintext.
  - Check `kek_id`/`kek_version`.
  - Ping the heartbeat only after the wipe.
- **Staging** has its own KEK with a different `kek_id`, and never holds production data, backups or the production
  KEK. A deploy-time guard refuses to start staging if its KEK fingerprint equals production's.
- One line goes into `tech_plan.md:879` and `checklist.md:256`: "staging never holds production data, backups or the
  production KEK."

### A5. Managed Postgres from the first hosted day (complexity F2, F1) → `tech_plan.md` §10.1, §10.4; decisions 16, 21

- **REC:** the same provider for compute and managed Postgres. Scaleway Instances plus Scaleway Managed PostgreSQL
  (DB-DEV-S about €11/month, from `research_hosting.md`, not re-fetched).
- **Before committing, ask Scaleway support** about PITR, PG18 and pgvector on the managed tier.
  - pgvector support is confirmed by the verifier from Scaleway docs (accessed 2026-10-03).
  - PG18 and PITR are UNVERIFIED.
  - If PITR is missing and a 24 h recovery point is unacceptable at billing time: OVHcloud managed from day one.
- **Delete** pgBackRest, WAL tuning, BAK-9's WAL alerts and the never-changeable passphrase.
- **Keep one thing of our own:** a nightly `pg_dump`, encrypted with `age`, key held outside the provider, sent to a
  bucket at another provider. This keeps BAK-2/3 true.
- **BAK-8:** invited users get RPO about 24 h (stated in the terms). It tightens to the provider's PITR before
  payments.
- **Phase 3's "managed Postgres with PITR"** becomes a backup-tier switch, not a cutover.
- **The phase-2 spike tests** the forced-RLS non-owner role on the managed service (managed services often withhold
  superuser).

### A6. Preview hardening (S6, S15, injection H2 item 5, H4/C3 residue) → `tech_plan.md` §8.2; `research_preview_proxy.md`

1. **One document per question.**
   - React mounts a fresh iframe per prepared `preview_id`.
   - The "smooth swap" is a cross-fade of two iframes.
   - The token is minted for exactly one `preview_id` and is not renewable beyond it.
2. **Sandbox.** `sandbox="allow-scripts allow-same-origin allow-downloads allow-forms"` on the preview-origin iframe.
   - No popups and no top navigation.
   - Guardrail plus test: never `allow-same-origin` together with `allow-scripts` on a srcdoc frame that sits on the
     app origin.
3. **The parent accepts a message only when** `event.source === iframe.contentWindow` and `event.origin ===
   PREVIEW_ORIGIN`.
   - Allowed messages: height, rendered, error.
   - No message ever maps to an app action.
4. **No inline script in the ported shell.**
   - Replace `onclick` attributes and the `javascript:download(...)` rewrite (`stackapicalls.js:113,517`;
     `interactive_preview.py:177-180`) with `addEventListener`.
   - Turn on MathJax 2's Safe extension.
   - **Explicit CSP:** `script-src 'self'` plus hashes; `img-src`, `connect-src` and `frame-src` set to self and our
     own origins only.
5. **Phase-1 tests:**
   - a question with an `onerror` attribute;
   - one with `\href{javascript:...}`;
   - one embedding an external image URL.
   None may execute or fetch.
6. **Open item:** STACK-JS srcdoc frames inherit the shell's CSP (UNVERIFIED until a browser test). If they need
   `unsafe-inline`, the per-question document limits the damage to one question. The inner opaque frame is the
   escalation path.
7. **Plots.**
   - Name = HMAC(workspace secret, content hash).
   - `Cache-Control: private, max-age=900`; a cache TTL so erasure is reached by expiry.
   - A bare-filename regex on upstream plot names.

### A7. Secret scrubbing and pasted secrets (S7, S12, injection L1) → `tech_plan.md` §5.2-5.3; addendum §5.3

- `sentry_sdk.init(..., max_request_body_size="never")`, with a comment that `send_default_pii` does not gate bodies
  (Sentry options page and `starlette.py`, verified by the S7 verifier 2026-10-03).
- Scrub by exact value from a per-process registry of live secrets that the `Secret` type fills. The shape regex is
  the backstop, with one real-shape sample per provider in the test.
- 422 responses on secret routes drop the `input` field.
- MON-9 canary extended:
  - raise inside `PUT /api/keys/{provider}` and inside the Moodle-token save route;
  - assert neither value appears in the captured envelope (transport stub).
- Pasted-secret guard (S12): checked before a chat reply or upload text is persisted or sent to a model.

### A8. Moodle tokens across users (S5, injection M5) → addendum §5.1-5.2, §9

- `moodle_tokens.fingerprint` = HMAC(server secret, token). It is globally unique on (canonical host+path,
  fingerprint) across all users and workspaces.
  - A second app user pasting a stored token is refused.
  - The first owner and Michele get an alert.
- **Denylist of fingerprints** for removed, revoked and breached tokens. Breach step 1 becomes "delete the
  ciphertexts, keep the fingerprints".
- **Breach step 3 rewritten:** "the IP restriction stops use from outside our service only; each school must revoke;
  new tokens for those sites are blocked until a fresh one arrives".
- **The admin text** says the restriction protects against use outside our app, not misuse through it.
- **Code binding:** a sync run loads only the token of the link's owner, checked against the requesting user (no run
  ever loads another user's token).
- **Optional at open signup:** per-user daily caps on deletions.
- **Test:** the same token from a second user, in a second workspace, and after a wipe, is refused every time.

### A9. The Concierge's reach (injection H2, H1 residue, M4, M6, L2) → `tech_plan.md` §4.6, §6.3; `checklist.md` ABU-1/2

1. **One bank per sitting, bound in code.**
   - It is the bank picked in the UI; tools get `bank_root` through `functools.partial`, as the Author's do.
   - Switching bank is a UI action.
   - Correct `tech_plan.md:597-598`: today only the Author is bound.
   - Test: a tool call naming another bank is refused.
2. **`edit_issue`** (title, body, comment, close) needs the ABU-1 click token, with the exact text shown. Consent is
   the token only; "the user's own message" is not verifiable in code.
3. **The hosted drop set has five tools:** `write_repo_file`, `delete_repo_file`, `merge_branch_to_main`,
   `create_repo_branch`, `delete_repo_branch`. All stay in Streamlit.
4. **`start_work_on_question`:** `resume_branch` must be one of `list_unfinished_sessions(bank)`; `relative_path`
   must exist under the resolved root. Both are checked in code before any git op, with a test.
5. **PR body and commit messages come from a server template:** title, path, and a link to the plan inside the app.
   The model's `plan_text` is no longer pasted into the PR (`planned_authoring.py:1257-1261`).
6. **Uploads feeding a shared bank:**
   - show which files fed a question;
   - when the bank has other members, the upload notice says questions built from the files are visible to them;
   - file-search tools go only to the Planner.
7. **Prompt marking of untrusted text** (ABU-2) is done, but is never counted as the control.

### A10. Moodle sync correctness → `tech_sync_addendum.md` §3-§8, §11, §14; `ui_sync_addendum.md` M1-M7

1. **Applying a Bring draft (C1).** New subsection under §3.2 step 6. The committed manifest starts from the
   pre-export manifest and merges export entries per choice:
   - **taken / "Keep Moodle's":** export entry + export file;
   - **"Keep the bank's":** export entry + bank file (sent at the next Send);
   - **unticked, changed in Moodle:** pre-export entry + bank file (the next preview shows a conflict, as the UI
     promises);
   - **unticked, new from Moodle:** drop the entry (stays "Only in Moodle", never a delete candidate);
   - **deleted in Moodle:** "Keep it" drops the entry; "Remove it" also deletes the file.

   One unit test per case asserts the §4.1 classification.
2. **The first link must record versions (consistency H2 / complexity F7).**
   - The CLI child's environment is built by the same helper as `run_git`: identity variables (logged-in teacher)
     and `GIT_CONFIG_GLOBAL`/`NOSYSTEM`.
   - Pre-flight: `git var GIT_COMMITTER_IDENT` must succeed.
   - After `createrepo` (and an export into a fresh root), assert that every manifest entry has
     `currentcommit == moodlecommit == git log -n 1 -- <file>` and that `git status --porcelain` is clean. Otherwise
     fail with "the first link did not record versions" and push nothing.
   - A new preview state, "link incomplete, sync not offered", replaces folding these entries into `new_version`.
   - Every first link: the first "to Moodle" must show zero no-change versions, otherwise stop (case C's rule
     generalised; the "20%" heuristic is dropped).
   - One clone location: per run, on tmpfs, owned by the worker UID (removes the cached-clone inconsistency at
     `:481-483`).
   - Spike S1 runs createrepo inside the real container, not by hand.
3. **Stop and reconciliation (consistency H3, M2).**
   - Stop is soft: the driver watches gitsync's `.tmp` file and kills the group right after the next appended line.
     "Stopping after this question…" now matches what happens.
   - Progress per question comes from the `.tmp` lines (§3.2 "parsed CLI output" is deleted).
   - After any run that did not finish cleanly (Stop, timeout, crash, "Broken JSON"), reconcile before "Send the
     rest" is offered:
     - call `get_question_list`;
     - match questions created since the run started to planned creates, by idnumber, else by name + category;
     - write matches into the recovery record so gitsync's `recovery()` adopts them;
     - an ambiguous match blocks with a plain message.

     Whether `get_question_list` returns idnumber or a creation time is UNVERIFIED (check in gitsync_src during S1).
   - The preview applies a pending recovery record (and a pending manifest record, item 5) before classifying.
   - Tests:
     - killed after Moodle replied but before the `.tmp` write;
     - killed mid-request;
     - "Broken JSON" after a create;
     - stop after k of n gives k done, n-k to send, and no conflicts.
4. **Manifest trust (S11; injection C1 residue).**
   - A manifest qbe id not in the linked context's list reply is never offered for delete or import.
   - A manifest change in a commit other than our bookkeeping commit blocks sync until the teacher confirms.
   - Agents and the hand editor refuse to write `*_question_manifest.json`.
   - §3.3 row 3 is corrected: Moodle-sourced "Delete <category> - <name>" prompts are always answered "n", matching
     UI §M6.
5. **Protected `main` (consistency H4).**
   - The "turn on protection via the API" recommendation is dropped (it needs Administration: write, against ABU-3).
     It becomes owner advice in the link wizard.
   - At link time, detect protection without admin rights. Candidate endpoints: `GET .../branches/main`, `GET
     .../rules/branches/main` (UNVERIFIED with read-only permissions; check in S1).
   - The post-run manifest is stored as `sync_runs.pending_record`. The link gets state `record_pending`, and [Try
     again] re-pushes it.
   - When `main` needs a PR, the record PR opens automatically ("Moodle sync record").
   - The preview builds on `main` + pending record. Whether a Send is allowed while a record is pending is D-75.
6. **Repo credentials never enter the sync worker (consistency H8, M3).**
   - A `BankRemote` seam in the orchestrating process does fetch, bookkeeping commit + push and the Bring
     review/PR. In phase 1 it uses today's host `gh`/git path; in phase 2 `RepoHost` + `run_git`.
   - The worker runs only PHP on a bind-mounted per-link clone, plus local git reads. That gitsync's CLI needs no
     remote git is UNVERIFIED; confirm in S1.
   - `bank_locks` rows in the local Postgres from phase 1 (Postgres exists there per decision 2).
   - `KeyWrapper` + `LocalMasterKey` is a phase-1 line item.
   - The phase-1 real-Moodle run uses an admin token that is short-lived and scoped to the gitsync service, either
     restricted to Michele's own IP or unrestricted. Decisions 49/50 apply from phase 2.
   - Forgejo hosts later get their own egress class (registered `host_clients`), with the private-address refusal.
7. **Admin message (consistency H9).**
   - The "optional fifth line" moves to "Later, only after the DPIA is reopened (STU-7)".
   - The message gains: "Please don't add other functions to this service: [App] only needs Gitsync's own."
   - M2's course step is paste-the-address only. NEEDS SERVICE item 9 becomes "parse pasted addresses + `contextonly`
     check".
   - No per-connection probe of a core function. S1 keeps the one-off refusal check.
8. **Argv exposure (injection H5):** see A1.4-5.
9. **Egress IP (complexity F8).**
   - A reserved floating IPv4 that is never released, with all Moodle egress source-NATed through it.
   - The runbook says reattach, never recreate.
   - Start-up and hourly self-check of the observed public IP. On a mismatch, refuse Moodle traffic and e-mail
     Michele.
   - Alert when access/IP errors spike across more than one site in an hour.
   - Second IP at the fallback provider, published from day one, **only if** Moodle's IP-restriction field accepts a
     list (UNVERIFIED, S1). Otherwise a dated "our IP" page with 90 days' notice and honest text in the terms.
   - Plain wording on the key row when a restricted token starts failing (once the error code is verified).
10. **Network isolation is checked (complexity F14; injection H3/H6 residue).**
    - The worker network is `internal: true`; the proxy is attached to both networks.
    - Deploy-time smoke check from inside the worker: a direct TCP connect to a public IP fails, and the proxy refuses
      169.254.169.254. Otherwise abort the deploy.
    - The proxy dials the IP it vetted.
    - The web process's Moodle client is one httpx client with an explicit `proxy=`, used only for Moodle.
    - The SSRF suite runs through the Test-connection route too.
11. **Sync load (cost F10).**
    - One export-preview per bank per 10 minutes, with the cached tree reused.
    - A tmpfs size cap with fallback to disk.
    - Queue position in plain words ("2 syncs ahead of yours").
    - Worker count from the load test.
12. **Whose token (consistency M4).** A page view never decrypts another user's token. The state shows checks run by
    their owner (`checked_by`, `checked_at`) or "Moodle not checked".
13. **Copy fixes (consistency L1, L2).**
    - `gitsync_versions.json` (version int, tag, release string); the admin text shows "1.2.1 (shown in Moodle as
      1.2.0 for Moodle 4.1+)" or whatever the mapping says.
    - Drop "used in N quizzes" until a source is verified.
    - M4's build check runs only on changed questions, within the worker `/test` share.
    - Apply addendum §13's edit to `tech_plan.md:100`.

### A11. Question identity (migration M9, consistency H5) → addendum §10; `tech_plan.md` §3.2

- New table `questions(ref_id uuid PK (UUIDv7), bank_id, workspace_id, current_path, idnumber NULL, moodle_qbe_id
  NULL, past_paths text[], last_seen_commit)`. No layout column.
- `QuestionRef.ref_id` is that UUID (fix the "opaque, stable: hash(...)" comment at `tech_sync_addendum.md:656`).
- `selections`, `worktree_leases` (K4 becomes `UNIQUE(user_id, bank_id, ref_id)`) and `sync_items` key on `ref_id`.
  `sync_items` also keeps `repo_path` as a snapshot.
- **Rows are created when a bank is first listed** (phase 0, size S). The full driver `list_questions` stays in
  layout step 5.
- **Every path change through the driver or the migration tool** updates `current_path` and `past_paths` in the same
  transaction.
- **Moves made outside the app** are reconciled at fetch, in this order:
  1. `git diff -M --name-status <last_seen_commit>..HEAD`;
  2. on linked banks, the manifest's qbe id;
  3. idnumber when present;
  4. otherwise a new row, offered as "is this the same as X?"; an old id resolves to "moved or removed", not a 404.
- **`history_paths()`** reads `past_paths`, with `--follow` as fallback.
- A repo-side index is a later, optional cache.

### A12. Seams that keep Streamlit and the terminal exactly as today (migration M1-M6, M10-M16) → `tech_plan.md` §2, §4.3-4.4, §6

1. **Hosted mode set in code (M1).**
   - The FastAPI app, the runner (if any) and the sync worker call `enable_hosted_mode()` first. Terminal, tests and
     Streamlit never do. The `HOSTED=1` variable is deleted.
   - Metered keys are named `PLATFORM_*`, readable only by `PlatformAccess`.
   - A server entry point refuses to start if it sees a non-`PLATFORM_*` provider key, `QUESTION_BANK_ROOT`, or a
     `.env`/`question_banks.json` beside the code.
   - `.dockerignore` comes with the first Dockerfile. Images are built in CI from a clean checkout only.
   - Isolation test 1 is extended to every entry point.
2. **RepoHost first, as a pure move (M4).** At the end of phase 1 or the start of phase 2, as its own change:
   - `GhCliRepoHost` runs today's gh argv, and the 18 gh call sites move to it.
   - `_run` becomes `run_git(args, cwd, creds=None, timeout=None)`. `creds=None` is today's ambient environment; a
     fresh environment only when creds are given.
   - In hosted mode a call without creds raises (a new row in the §2.6 table).
   - The 11 gh-faking tests move to a recording `FakeRepoHost`. Guard-style fakes become explicit assertions
     (`assert not fake.opened_reviews`).
   - Full suite. Phase 2 then only adds `GitHubRestRepoHost` behind the same seam.
3. **Bank registry on the Session (M5).**
   - `Session.banks: Optional[BankRegistry]` with `list()` and `resolve(name)`.
   - `list_known_banks()`/`resolve_bank()` delegate to it when set. When unset: raise if hosted, else today's JSON
     or `QUESTION_BANK_ROOT`. No agent call site changes.
   - `ensure_clone` is a RunHost and bank-open step under the per-clone lock.
   - Phase 0: the seam plus a `FakeBankRegistry` test. Phase 2: the Postgres registry.
   - Cross-user test: B's Concierge enum, intro and `resolve_bank` never contain A's bank.
   - The addendum §10.3 step-3 `verify()` goes through the same `resolve`.
4. **Session hooks, no DB driver in `agents/` (M6, M14).**
   - The Session carries `event_sink`, `usage_sink` and `bank_lock`, all `None` by default. The default is the JSONL
     log, the CSV journal that never raises, and in-process locks.
   - Only server entry points set Postgres implementations.
   - `tech_plan.md:135` changes to "the one place that calls the session's event sink". Write-through to `run_events`
     is a property of the server's wiring, not of the class Streamlit builds.
   - One per-attempt `UsageEvent` (fixes L1-L3) feeds both sinks. New CSV columns (`attempt`, `outcome`) go at the
     end so positional readers don't shift.
   - Guard test: grep `agents/` and `ui/` for `psycopg|sqlalchemy|asyncpg` and fail on any hit.
5. **`merge_pr` and `RunHost.start`** call `session.bank_lock` when set. Addendum `:464` and `:908` are reworded.
6. **Leases across processes from phase 0 (M3).**
   - `<worktree>.lease` holds pid + process start time, created `O_CREAT|O_EXCL` under the per-clone file lock. The
     lock moves from phase 2 to phase 0; the Windows library (`msvcrt`/`portalocker`) is still to be chosen.
   - A lease counts as live while its pid is alive.
   - `_ensure_worktree` refuses a branch with a live lease: "This question is already open in another window".
   - The sweep skips live leases and any worktree younger than N hours.
   - A `LeaseStore` interface: the file version now, Postgres later.
   - Simplest add-on: the phase-0/1 web app uses its own `WORKSPACE_ROOT` clones, not `question_banks.json`'s.
   - Two-subprocess regression tests.
7. **Layout migration guards (M2).**
   - The wizard lists the bank's open reviews and unmerged branches (RepoHost) and refuses until each is merged or
     closed, or the teacher ticks "close these drafts".
   - `merge_pr` and the web merge refuse a review whose changed paths fall outside the current driver's root or
     sidecar.
   - `verify()` flags files under the old root.
   - The result page tells the user to update `question_banks.json`.
   - A committed marker file waits for the new bank structure.
8. **RunHost semantics (M10).**
   - Now: at FastAPI start, orphaned `working` runs become `interrupted`, and seq is defined per sitting.
   - Only if DbRunHost is built (D-63):
     - a `settings` command applied to the live object and echoed as an event;
     - previews as a non-transcript selection event in both hosts;
     - a parity test running one replayed sitting through both hosts.
9. **Display rules (M11).**
   - `ui/chat_panel.py`'s rules move to `agents/display.py` in phase 0, with Streamlit rendering from it in the same
     change.
   - Every record is stamped with the bank id at emit, and `ui/navigation_row.py` matches on it.
   - Paths are stripped only in the projection.
10. **Capabilities record (M12).**
    - `Session.capabilities` (`moodle_sync`, `admin_tools`, `sub_issues`, `export_kind`, `key_help_text`) builds the
      tool list and the prompt's capability lines from one table.
    - Today's Concierge lines (`concierge.py:174,177,283`) become per-mode.
    - **The wording is co-written with Michele** (standing rule), in phase 0, before the first billed API sitting.
      Snapshot tests for both variants.
11. **Live tests through the API (M13).**
    - `run_live_test.py --via-api URL`: same turn files, same stdout line format printed from SSE events. Part of
      phase 1's "Done when".
    - When `ask_user` replaces `builtins.input`, port `input_capture.py`, `settings_command.py`, `turn_bridge.py` and
      `ui_bridge.py` to one InputChannel on the Session in the same change, with a replayed `.inputs.json` test.
12. **Decision 60 gate (M16).**
    - New banks are gitsync-shaped only after the agents' new-question tools take a category plus a name and call
      `place_new` (co-designed), and `place_new` writes `gitsync_category.xml` when it creates a folder (G18 name
      sanitising applied).
    - The drift test covers `bank_tools/` and `tools/`.
    - `check_import_safe.py`'s no-argument mode (`:67-68`) gets its roots from the driver.

### A13. Schema migration rule (complexity F5, migration M15) → `tech_plan.md` §10.2 (replaces `:878`)

- **The rule:** "Every migration works with the code still running.
  - Add only nullable or defaulted columns and new tables.
  - Never tighten a constraint (NOT NULL, CHECK, new FK), drop or rename in the same release as the code that needs
    it.
  - The contract step comes one release later, and only after the deploy script confirms no process on the old code
    remains."
- **Guard:** a migration with `requires_drain = True` is refused while any older process still holds work, read from
  heartbeat/lease rows.
- **Optional:** a process records the Alembic head it was built with and stops claiming when the DB head is unknown
  to it.
- **`banks.layout` → `layout_kind` + `layout_detected`:** add, dual-write, switch readers, drop after the last old
  process is gone.
- **The rule goes into CLAUDE.md** when the first migration is written (a repo change, not done here). Claude Code
  writes the migrations.
- **The "previous release's tests against the new schema" CI job** waits for metered billing.
- With InProcessRunHost (D-63) every deploy is a drained restart, so skew comes mostly from the sync worker.

### A14. Tests that cannot silently stop checking (complexity F9, migration M7, M8) → `tech_plan.md` §10.2, phase rows; `tests/conftest.py` plan

1. **DB tests.**
   - A `db` marker in `pytest.ini`.
   - A `pytest_terminal_summary` hook prints "N database tests NOT RUN (Postgres not reachable)".
   - `affected_tests.py` exits non-zero when a selected `db` test skipped, unless `--allow-db-skip`.
   - CI declares a Postgres service and `REQUIRE_DB=1`, which turns every db skip into a failure.
   - Deploy refuses a SHA whose CI run (DB tests included) is not green.
   - Phase 2's "Done when": "the cross-user suite run with 0 skips in CI".
   - This answers UNVERIFIED item 8 / SEP-9.
2. **Prompt driver.** Split into a pure state machine (tested from recorded transcripts on every OS) and a thin `pty`
   transport (a `slow` test, skipped on Windows).
3. **Contract.**
   - A pytest snapshot of FastAPI's `app.openapi()` against a committed `web/src/api/openapi.json`.
   - TS types generated from it (openapi-typescript); `tsc --noEmit` plus frontend unit tests in CI.
4. **Alembic.** A `db` test runs `alembic upgrade head` on an empty database, then an autogenerate comparison
   against the models.
5. **conftest rails, in phase 0, one change** (this touches shared infrastructure, so full suite):
   - `load_dotenv` becomes a no-op in tests (patch the module and every direct importer).
   - Every web-app variable is set to a sentinel, never unset (python-dotenv refills unset ones):
     - `WORKSPACE_ROOT=tmp/ws`, ledger log in `tmp`;
     - `DATABASE_URL=""`;
     - hosted mode off;
     - a throwaway KEK;
     - Moodle/GitHub tokens `""`.
   - A socket-level block except an explicit opt-in (pytest-socket or a `socket.connect` patch). Subprocesses get
     dead `HTTPS_PROXY`/`GIT_ASKPASS`.
   - The `db` fixture refuses a database whose name does not end in `_test`.
   - **Standing rule** (§11): every new env-derived path or outbound client ships with its rail in the same change.

### A15. Operability (complexity F1, F10, F13, F17; cost F14) → `tech_plan.md` §10, §11

1. **Runbook before component.** A stateful or human-recovered component ships only with a one-page runbook, kept off
   the server, covering:
   - symptoms and the alert;
   - restart order;
   - clearing stuck leases (runs, worktree leases, `bank_locks`, `sync_runs`);
   - when to tell users.

   Claude Code rehearses it once on staging (or the on-demand VM) before production.
2. **One maintenance loop** in the web process, with its own heartbeat to the uptime monitor. It runs:
   - lease and lock sweeps, including `bank_locks`;
   - worktree and clone eviction;
   - idle-sitting stop;
   - the restore-drill trigger.

   **One tested lease module** serves every claim/heartbeat/expiry (a row type per lease kind).
3. **`mem_limit` on every container** and a measured RAM budget per container in §10.1 (phase-2 load test). The test
   Moodles live on Michele's machine. Staging becomes an on-demand VM built from the deploy script for each release
   rehearsal (it doubles as BAK-10's rebuild drill).
4. **`UPGRADES.md`** (component, pin, how to test, last done) for:
   - STACK images, gitsync versions, the AI SDKs (anthropic 0.112.0 / openai 2.38.0, with major versions 1.11/3.23
     already out per `requirements.txt` comment);
   - starlette/FastAPI, the Node toolchain, base images;
   - the price table.

   A monthly scheduled check opens one PR. A written per-gitsync-release procedure, and a recurring cost line in R1.
   The preview shows "Checked with STACK x.y".
5. **Alerts.** One per incident (deduplicated); alert mail separate from user mail. Resend Pro is budgeted from phase 3.

### A16. Cost guards (cost F5, F7-F9, F12, F13; refuted F3 residue) → `tech_plan.md` §5.4-5.5, §7.3, §9.4

1. **Uploads (F5).**
   - `read_my_file_pages` returns at most about 10 pages or 15-20K tokens (provider tokenizer), whichever comes
     first, plus "pages X-Y not shown; ask for them or use search".
   - A per-sitting file-text budget of about 60K tokens (ESTIMATE, tune from live tests). Past it the tool returns
     "use search_my_files".
   - Enforced in code; one unit test per cap.
   - The hold's input side = min(model context limit from the registry, current context + the largest allowed tool
     result), priced with L9's long-context threshold and multiplier (Grok doubles at ≥200K per the cost reviewer's
     xAI fetch; Claude 4.6+ has no surcharge, per the Anthropic page above).
   - Decision 27: vision re-read needs a BYOK key.
2. **Price table (F7).**
   - `pricing.py`: Sonnet 5 at $2/$10; add Sonnet 5.5 ($2/$10) and Opus 5.5 ($4/$20).
   - A per-model cache-read multiplier (0.1 standard; 0.05 Opus 5.5; 0.025 Fable/Mythos 5.1).
   - Its test goes in the same change.
   - Note the `inference_geo` 1.1x and the 4.7+ tokenizer's about 30% more tokens.
   - Re-baseline the README's per-question figure.
   - A repo change, made when Michele asks; not done here.
3. **Grok reasoning (refuted F3 residue).**
   - L8 is reworded "very likely": the repo probe `experiments/grok_cache_probe_20260903_114123.json` shows
     `completion_tokens` excluding reasoning.
   - **Free check for Michele:** compare xAI console spend for 2026-10-01/02 with the journal's Grok sum.
   - A correction entry for `log/2026-09.md:584`.
4. **Retries (F8).** A retry budget per logical call; the provider-incident breaker pauses new sittings.
5. **BYOK budget (F9).** D-66.
6. **STACK compute (F12).** Record Maxima CPU-s per user as a `stack_check` dimension. A soft cap only if abuse
   appears.
7. **Transcripts (F13).** A preview event stores the XML only when it changed (hash otherwise). Thinking excerpts (800
   chars, `tech_plan.md:154`) fall under decision 33's retention.

### A17. XML input (injection M1, M2)

- One `parse_untrusted_xml()` that rejects DOCTYPE, used by:
  - the preview prepare route;
  - the fields view (`question_model.py:401,452`);
  - `interactive_preview.py:210`;
  - the from-Moodle check.
- Check the image's expat version.
- `write_repo_file` detects STACK questions by parsing, not by substring, and runs the import-safe check itself.

### A18. GitHub installs and teams (S9, S10) → `tech_plan.md` §4.1-4.2, phase-3 teams row

- **Installs:**
  - read `repository_selection`; warn on "all" and link to narrowing;
  - list only bank-shaped repos;
  - installation tokens minted only by the web process, per call, for one repo and least permissions, after
    re-checking the user's permission. Never minted on runners or the sync worker.
  - Revoke on disconnect and on account deletion.
- **Teams (phase 3):**
  - re-check repo permission at sitting start and bank open (TTL 15 min); delete the cached clone on 401/404;
  - workspace keys set by owners only, changes audited, "Paid with Ana's key" shown;
  - installation and authorization webhooks on before teams ship.

### A19. Hand-edit save (S14) → `tech_plan.md` §6.3

The server looks up the whole record by (run_id, seq). The client sends only the XML and the field diff. A branch
equal to the default branch is refused.

---

## 3. Roadmap deltas

### R1. Honest sizes

The plan's phase headings are below their own rows. The F16 verifier summed them with the S=1 / M=2-4 / L=5-10 key:

| Phase | Heading | Rows | Unscheduled work that this review adds | Amended (ESTIMATE) |
|---|---|---|---|---|
| 0 | 7-10 | 8-23 | Seams A12.1-6/9/10, A11 table, conftest rails A14.5, sync layout steps 1-4 (+3-4, addendum) | **15-30** |
| 1 | 12-18 | 18-41 | teacher_first screens beyond parity, the 10 unscheduled 6.2 items (R3), preview hardening A6, design system | **25-45** |
| 1b sync (local) | (addendum 6-9 + S1 2-3) | — | A10 fixes (C1, H2, H3, H4, H8, S11) | **12-18** |
| 2 (MVHS) | 16-24 | 30-58 | minus DbRunHost (−5-10), minus pgBackRest/staging VM (−3-5); plus ops access A2.3, tests A14.1, kill switches, canary, CI | **22-38** |
| 2b sync hosted | (addendum 3-5) | — | A8, A10.9-10, A1 UID | **5-8** |
| 3 | 22-32 | not re-summed | checklist code items with no row (kill switches, canary, Dependabot/lockfiles, WCAG audit + fixes + statement, AI Act Art. 50 marking, DSA notice route, data export), A3 RLS + roles | **35-60** |
| 4 | 4-6 | 4-6 | unit-economics table + checks | **5-8** |
| **Total** | 82-121 | — | — | **≈ 120-210 sessions**, plus ops |

- **Operations, ongoing:** about 0.5-1 session a week from the first hosted day (ESTIMATE). This covers:
  - the runbook rehearsals;
  - the monthly upgrades PR;
  - gitsync releases (about one tagged release every 4 months, per the complexity:F6 verifier's `gh api` count,
    accessed 2026-10-03);
  - support.
- **Outside waits** are named dependencies, not sessions: the lawyer (decision 38), the accountant (TAX-4), a Moodle
  admin with gitsync installed (Trieste needs a site admin), gitsync upstream (decision 58).
- **No delivery date.** The complexity reviewer's 9-15 months is their ESTIMATE of calendar time. I don't know
  Michele's weekly session rate, so I give no calendar figure. Re-plan after phase 0 from measured sessions.

### R2. Phase 2 = the minimum viable hosted system

- **Keep:**
  - one VM with Compose: Caddy, one FastAPI process with `InProcessRunHost` (D-63), stackapi + goemaxima (internal,
    memory limits);
  - managed Postgres (A5);
  - GitHub App login; RepoHost (GitHub); `run_git`; per-user folders; BYOK with `LocalMasterKey` and the KEK as a
    Docker secret (A2);
  - the usage ledger (BYOK, zero charges); preview proxy + sandbox origin + caps;
  - one maintenance loop + one lease module;
  - Sentry EU (free), uptime with heartbeats, e-mail alerts;
  - `ops` scripts + `support` role + support bundle;
  - CI with Postgres + deploy from green.
- **Sync in phase 2 ("2b")** only when spike S1 has passed **and** one real Moodle admin has issued a token. Until
  then the download + import-page route is the product.
- **Deferred, each with its trigger:**
  - `DbRunHost` and runners: more than about 5 concurrent sittings, daytime deploys needed, or a second machine.
  - A permanent staging VM: replaced by an on-demand VM per release rehearsal.
  - Uploads beyond per-user keyword search; ClamAV; Docling; TEI: team-shared files, or a retrieval evaluation that
    shows a gap (D-73).
  - KMS: the first paying customer, or a contract that demands it.
  - Forgejo, teams, metering, bubblewrap, checkpoints, several sync roots, quiz flows: each on its own customer
    request.
  - A second web process / Redis: load-test numbers.
- **Count after the cut** (complexity reviewer's ESTIMATE): about 5 containers (about 7 with sync), about 8 outside
  accounts, about 8 secrets, about 8 scheduled jobs, one lease scheme.

### R3. Phase order and content changes

- **Phase 0** (local, single user):
  - today's rows;
  - A11 `questions` table before the first bank route;
  - A12.1 (hosted mode in code, inert locally), A12.3-4 seams, A12.6 file leases + per-clone lock, A12.9 display
    module, A12.10 Capabilities (prompt co-design with Michele);
  - A14.5 conftest rails;
  - the addendum's layout steps 1-4.
  - "Done when" adds: no DB driver import under `agents/`; Streamlit unchanged.
- **Phase 1** (consistency H1; D-70):
  - Build the **ui_synthesis screens** on the service (shell, road/assistant panel, editor, PRT editor, preview,
    Save draft / Add to bank).
  - The Streamlit panel toggles, Talking-to/Switch row and four save verbs are **not** rebuilt in React.
  - `ground_parity.md` §1 stays the service-capability floor.
  - A mapping table from every `ui_synthesis.md` 6.2 and `ui_sync_addendum.md` 9.2 item to a phase:
    - **in phase 1:** items 4 (structured review decision), 5 (direct Planner entry), 6 (human Add-to-bank merge and
      revert), 7 (driver lock / Take over), 8 (safety code gate), 12 (Specific feedback / Options / hints / deployed
      variants), 13 (section diff, pre-download checks), presets from the keys held;
    - **in phase 2/3:** the sample bank and "Bring in a Moodle XML file".
  - Preview hardening A6.
  - `--via-api` live test (A12.11).
  - DB tests rules A14.1-4.
- **Phase 1b** (local sync):
  - after phase 1, with the A10 fixes built in;
  - migration case C **removed** until the bank structure is decided (D-60/QS10); case B and the first link stay.
- **Phase 2:** R2, plus the spikes:
  - the `ghu_` push test;
  - the hosting choice + managed PG questions (A5);
  - the STACK-API load test;
  - the repo-creation permission (UNVERIFIED item 13);
  - the protection-detection endpoints (A10.5).
- **Phase 2b** (hosted sync): A1, A8, A10.9-10, `moodle_tokens` under the production KEK. "Done when" as the addendum,
  plus: config-injection payload test green, network smoke check green.
- **Phase 3:** the trigger list above, plus A3 RLS + roles, the unscheduled checklist code items, the S9/S10 team and
  install rules.
- **Streamlit:** see D-69.

---

## 4. Checklist deltas (`checklist.md`)

- **Apply now:** `tech_sync_addendum.md` §12.2 (replaces `:63-64, :259-263`, STU-7, `:1406`) and MDL-1..6.
- **INC-2:**
  - add (g) "pause all Moodle syncs", a global flag checked before claim and between CLI phases;
  - add (h) "wipe `moodle_tokens`, keep fingerprints" (A8).
- **INC-4:** add (5): the e-mail to teachers with the token's last 4 characters and a paragraph to forward to their
  Moodle administrator.
- **DEL-1/DEL-3:**
  - cancel queued and running `sync_runs` (kill the group; a running delete is recorded `needs_recovery`), then
    delete `moodle_tokens` and sync clones;
  - point at addendum §9;
  - plots expire by TTL (A6).
- **Data map (§5.1):** a row for Moodle site URL, course/bank names, qbe ids and the encrypted token (Postgres
  `moodle_sites`/`moodle_tokens`, tmpfs clones; a credential; never sent back).
- **ABU-1:**
  - name `edit_issue` and the two branch tools;
  - consent = click token only;
  - hosted drop set = five tools (A9).
- **ABU-5:** "a free tier is decision 36; BYOK until that row is answered".
- **ABU-6** and `:1421`: "no user-typed model endpoints; user-typed Moodle URLs only through the egress proxy (addendum
  §6)". The S14 copy "We never connect to your Moodle" appears only on unlinked banks.
- **SEP-3:** replaced by A3's two policy shapes, three roles and the catalogue test.
- **SEP-9:** answered by A14.1 (the `db` marker in CI with REQUIRE_DB).
- **SEC-2:** "Moodle tokens are under the D8 key-encryption key"; the KEK is a Docker secret in three services only.
- **BAK-2/3/7/8/9/10:** rewritten for managed Postgres + our own `age`-encrypted dump (A5) and the production-side
  canary drill (A4). BAK-9's WAL alerts are removed.
- **MON-1:** `max_request_body_size="never"` named. **MON-9:** failing secret-route canary added (A7).
- **TAX-4:** input is Part 6's floor table, to check with the accountant.
- **New items:**
  - **SEC-11** config-injection test (A1).
  - **SEC-12** pasted-secret guard (A7).
  - **SEC-13** staging-KEK guard (A4).
  - **SEC-14** network smoke check (A10.10).
  - **OPS-1** production access (A2.3).
  - **OPS-2** runbook before component (A15.1).
  - **OPS-3** `UPGRADES.md` monthly (A15.4).
  - **OPS-4** schema migration rule + `requires_drain` (A13).
  - **OPS-5** egress-IP self-check and runbook (A10.9).
  - **TST-1** conftest rails and the standing rule (A14.5).
  - **TST-2** deploy only from green CI with DB tests run (A14.1).
  - **SYNC-1** Bring-draft manifest rules (A10.1).
  - **SYNC-2** first-link version check (A10.2).
  - **SYNC-3** reconciliation after an unclean run (A10.3).
  - **SYNC-4** manifest trust (A10.4).
  - **COST-1** file-text caps (A16.1).
  - **COST-2** retry budget (A16.4).
- **Mapping:** each of the 129 "before the first paying customer" items gets the phase it lands in, by ID (F16
  better fix (b)). This is done when the checklist is next edited.

---

## 5. Michele's decisions, amended

**Split (D-74).** About 15 decisions only Michele can make: product, money, legal, people, and anything that touches
his own rules or model/repo-agnosticism. The rest are **technical defaults**, listed once with their REC and adopted
unless he objects within a week. Defaults: 4, 5, 18, 19, 20, 26, 30, 32, 39, 44, 46, 51, 56, 59, plus the new ones
marked "default" below.

### 5.1 Owner decisions (changed or new)

| # | Decision | REC | Alternatives |
|---|---|---|---|
| **6** | Sonnet 5 price | **Closed:** Anthropic's page (2026-10-03) says $2/$10 is standard; fix `pricing.py` + test when you say go | — |
| **16 / 21** (changed) | Hosting and database | **Same provider for VM and managed Postgres from the first hosted day** (Scaleway, if support confirms PITR/PG18; else OVHcloud managed); our own encrypted nightly dump at another provider; RPO ≈24 h for invited users, stated in the terms | Hetzner VM + self-run Postgres with pgBackRest (cheaper, more to run, migration later); a PaaS |
| **36** (changed) | Free trial | **BYOK trial only, with a guided "get a key" step**, until metered billing is live | Metered trial: lifetime cap per account (e.g. $2), a floor-class model only, uploads off, the separate free-traffic provider workspace with a daily budget, after per-IP signup limits. **Flag (model-agnostic):** a "one cheap model only" trial ties the first impression to one vendor; if chosen, pick the model by price class, not by name |
| **40** (changed wording) | Customer unit | Credits spent **per model request**, called "credits" (not "question credits", so nobody later reads it as a flat per-question price) | Currency |
| **41** (input added) | What a BYOK teacher pays | Flat subscription, priced from the **10-user** cost (Part 6: about €8-17/month floor at 10 users; €4-5 at 100), annual option to pay the MoR's fixed fee once | Lower price accepted as a loss until ~50-100 users |
| **42** (clarified) | Stop/crash tokens | Absorb **only the stopped or failed request** in year one; completed requests are settled as normal | Charge them |
| **53** (REC changed; **flag: it reinterprets your rule**) | Sync while a sitting is open on the bank | **Lock only merges to `main` and syncs against each other.** A sync reads `main` in its own clone and never sees drafts; the sitting's later "Add to bank" waits for the sync. This keeps the intent of "never during a run that writes the same bank", since a run writes `main` only at the merge | Today's strict rule (any open sitting blocks a sync for up to the idle limit; one teacher's idle draft blocks a team bank) |
| **60** (changed) | Layout of new banks | **Deferred**: native until linked, until (a) the bank structure is decided and (b) the agents' new-question tools take a category + name (co-designed) | Gitsync-shaped from birth now |
| **63** (new) | How sittings run in phase 2 | **`InProcessRunHost`** for invited users: deploys are drained at a quiet hour, an interrupted sitting is "continue this question". Trigger for separate runners: more than about 5 concurrent sittings, daytime deploys needed, or a second machine | `DbRunHost` + runners now (zero-downtime web deploys, more to run) |
| **64** (new) | Production access | An `ops` SSH user with a fixed list of scripts and a read-only DB role; Claude Code never uses the deploy user; you type the key-encryption key yourself when it is ever needed | Claude Code with a deploy-user shell (fast, every secret reachable) |
| **65** (new) | Concierge scope | **One bank per sitting**, chosen in the page; switching bank is a click | The model picks among all your banks on each call (today; enables cross-bank leaks via injected text) |
| **66** (new) | BYOK money limit | An **optional** per-sitting limit you set in Settings (off by default, suggested $5). Stops with "This sitting reached the limit you set." Never a running cost display | No limit (today) |
| **67** (new) | Where the weekly restore drill runs | On the production side, decrypting a canary row only | A short-lived restore VM created and destroyed by the drill |
| **69** (new) | Streamlit features from now on | **Freeze new end-user features in Streamlit**; it keeps working as the dev tool, and new features land in the web app first | Keep both front ends at feature parity (doubles UI work) |
| **70** (new) | What phase 1 builds | The **teacher_first screens** (ui_synthesis) on the service | A React copy of the Streamlit dev UI first, redesign later (builds a UI the chosen design discards) |
| **71** (new) | Setup's first choice (S2) | "Use a bank I already have" pre-selected until repo creation is verified | "Start a new, empty bank" pre-selected (fails today: repo creation is out of v1) |
| **73** (new) | Uploads v1 | Per-user files only (originals never shown to others), simple PDF/text extraction, keyword search; ClamAV, Docling and embeddings wait for shared files or an evaluation that shows a gap | The full D9 stack in phase 3 as planned |
| **74** (new) | How decisions reach you | About 15 owner decisions; the rest technical defaults adopted unless you object within a week | All 62+ as open questions |
| **75** (new) | Sending to Moodle while a sync record waits for a reviewer (protected `main`) | **Refuse** a new Send until the record is merged, in plain words ("the last sync's record is waiting for a reviewer") | Allow it, building on the pending record |

### 5.2 Reconciled sync decisions (consistency H7): a new "before phase 1b" group

| Pair | Reconciled REC |
|---|---|
| QS1 ↔ 54 | One sync root per bank in v1. The UI's "both have questions" path becomes "bring Moodle's questions into a **new bank**". Several parts and send-only copies wait for phase 3 |
| QS7 ↔ case C step 2 | No automatic matching in v1. Case C is "export into a new bank, then compare by hand", and is deferred anyway (D-60) |
| QS10 ↔ §11 + 60 | Case C migration and decision 60 are out of phase 1 until the bank structure is decided. Case B (empty bank) and the first link stay |
| QS2 ↔ 47 | Pick one rule and state it identically in both addenda. REC: always a draft (review), **except** the first export into an empty bank, which commits directly because there is nothing to review against |
| "one run per user" ↔ 1, 14, 36 | "One run per user" means one **running** sitting per user. Sittings stay per tab (decision 1) |
| Phase-1 sync ↔ decision 2 | Phase-1 sync requires decision 2 = yes (local Postgres) |

### 5.3 Technical defaults added by this review (adopted unless Michele objects)

These need no owner decision:
- The fixed `config.php` (A1).
- Docker-secret KEK and `core: 0` (A2).
- The tenant columns (A3).
- One iframe per preview (A6).
- `max_request_body_size="never"` (A7).
- The HMAC fingerprint uniqueness (A8).
- A server-templated PR body (A9).
- All of A10, A11 (UUID question ids), A12-A14.
- `mem_limit`, `UPGRADES.md` and alert dedupe (A15).
- The file-text caps and the retry budget (A16).
- The XML helper (A17).
- The install rules (A18).

---

## 6. Cost per user (from the cost review, re-tagged)

**Tags.**
- **M** measured in this repo's logs (`experiments/pipeline_usage_log.csv`, `PROJECT_LOG.md:305,315`), as aggregated
  by the cost reviewer. I did not re-aggregate.
- **P** official price page, accessed 2026-10-03:
  - **P\*** = I fetched it myself (Anthropic);
  - **P** = the cost reviewer fetched it (xAI, Paddle, Lemon Squeezy, Resend, Sentry, Hetzner).
- **N** a research note's figure, not re-fetched.
- **E** estimate.
- **UNVERIFIED** as marked.

### 6.1 Inputs

| Item | Figure | Tag |
|---|---|---|
| Claude Sonnet 5 / 5.5 | $2 in, $10 out, cache read $0.20 (per M tokens) | P\* |
| Claude Opus 5.5 | $4 / $20, cache read $0.20 (0.05x) | P\* |
| Claude Opus 4.8 | $5 / $25 | P\* |
| Claude Haiku 4.5 | $1 / $5 | P\* |
| Claude long context | none: 1M at standard price (4.6+) | P\* |
| Grok 4.6 | $2 / $6 below 200K input; **$4 / $12 at or above 200K** | P (https://docs.x.ai/docs/models) |
| Cost per question, Grok 4.6 + Haiku | median **$0.575** (5 runs, 17-23 calls) | M |
| Cost per question, Sonnet 5 + Haiku | logged median $2.30 at $3/$15 → **≈ $1.53 at $2/$10** | M tokens × P\* price (repricing ×2/3 is E) |
| Overhead for crashes and redos | 1.62x in one measured case; **1.3x** used | M (one case) / E |
| Grok reasoning tokens possibly missing from the journal | +10-60% | E (probe M suggests the gap exists; size UNVERIFIED) |
| Phase-2 infrastructure | €25-75/month + €0-35 monitoring | N |
| MoR fee | 5% + 50¢ per purchase (Paddle, Lemon Squeezy) | P |
| Tax on gross revenue, if the seller's regime taxes revenue | the accountant's | UNVERIFIED (N) |

### 6.2 Per active teacher per month

Usage tiers (E): light 5 questions, typical 20, heavy 80.

| Cost item | Light (5 q) | Typical (20 q) | Heavy (80 q) | Tag |
|---|---|---|---|---|
| **Metered: model calls, Grok 4.6** ($0.575 × 1.3 ≈ $0.75/q; up to $1.05 with reasoning) | $3.7 (≤ $5.2) | $15 (≤ $21) | $60 (≤ $84) | M × E |
| **Metered: model calls, Sonnet 5** ($1.53 × 1.3 ≈ $2.00/q) | $10 | $40 | $160 | M × P\* × E |
| Metered: model calls, Opus 4.8 (≈2.5x Sonnet) | $25 | $100 | $400 | P\* × E |
| Embeddings (OpenAI 3-small) | <$0.01 | ~$0.02 | ~$0.40 | P × E |
| STACK-API compute | ≈ €0.0001 | ≈ €0.0003 | ≈ €0.001 | M × N × E |
| Storage (transcripts + uploads) | <€0.01 | ~€0.02 | ~€0.05 | M × E |
| Backups | <€0.01 | ~€0.02 | ~€0.05 (grows) | E |
| E-mail | €0 (free tier; see A15.5) | €0 | €0 | P |
| **Hosting share** (fixed ÷ users) | €2.5-11 at 10 users · €0.8-1.9 at 100 · €0.4-0.9 at 1,000 | same | same | N × E |
| Monitoring share | €0-3.5 at 10 users · €0-0.35 at 100 | same | same | N/P × E |
| MoR fee on a purchase | $0.75 on $5 (15%) | $1.50 on $20 (7.5%) | $5.50 on $100 (5.5%) | P |
| Tax on revenue | the accountant's | same | same | UNVERIFIED |

### 6.3 Totals and floors (all E, built on the rows above)

| Offer | Our cost per typical teacher (20 q/month) | Zero-profit floor | What breaks it (and the fix) |
|---|---|---|---|
| **BYOK subscription** (launch REC) | €3-15 at 10 users; €1-2.5 at 100; €0.5-1 at 1,000 | **≈ €8-17/month at 10 users; ≈ €4-5 at 100** | Fixed hosting at small N (D-41); the MoR's 50¢ per charge (annual option) |
| Metered, Grok 4.6 | $15-21 model + ~$1-2 other | **≈ $1.30-1.80 per question** (≈ $26-36/month) | Reasoning undercount (A16.3), uploads past 200K (A16.1), retries (A16.4) |
| Metered, Sonnet 5 | ~$40 + ~$1-2 | **≈ $3.30 per question** (≈ $66/month) | Uploads, retries |
| Metered, Opus 4.8 | ~$100 | **≈ $8 per question** | Must not share a price with Sonnet |
| Free trial, BYOK (D-36 REC) | €0.3-1 per trial user | — | Teachers without a key won't start |
| Free trial, metered, 3 questions | $2.25-3.15 Grok; ~$6 Sonnet | — | Fake GitHub accounts |

- **Rule of thumb (E):** metered is sustainable only at credit prices ≥ provider cost × 1.3 ÷ 0.675, about 2x the
  raw measured cost, per model class.
- **Where the money goes:** model calls are 90-98% of a metered teacher's cost above "light"; infrastructure matters
  only for BYOK and at small N.
- **Single behaviours with the biggest tail**, each now capped:
  - a big upload read in full (A16.1);
  - six retries of a 64K output, up to about $4 for one Sonnet call (A16.4);
  - Opus or Fable in metered mode (decision 43, per-class pricing).
- **Lower measured cost after session 2:** the project's own projection is $0.36-0.44 per Grok question
  (`PROJECT_LOG.md:352`). That is an ESTIMATE, not a measurement.

---

## 7. Still UNVERIFIED after this resolution

- Moodle token format (32 hex) on every supported version (A1.2).
- Python/expat entity behaviour in the production image (A17).
- STACK-JS srcdoc frames under a hash-only CSP (A6.6).
- Whether `get_question_list` returns idnumber or a creation time (A10.3).
- GitHub endpoints for detecting branch protection with read-only permissions (A10.5).
- Whether Moodle's token IP field accepts a list (A10.9).
- That gitsync's CLI needs no remote git operations (A10.6).
- `-w` subcall behaviour (A1.5).
- Scaleway managed PITR and PG18 (A5).
- Grok reasoning volume per call (A16.3).
- The seller's tax rate on revenue (accountant).
- Hetzner availability and prices today: the cost reviewer saw "currently unavailable"; not re-checked by me.
- Michele's weekly session rate (needed for any calendar date).
