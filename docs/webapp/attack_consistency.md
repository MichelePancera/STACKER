# Adversarial review: consistency and feasibility across the web-app plan

Reviewer lens: contradictions between what the UI promises (`ui_synthesis.md`, `ui_sync_addendum.md`), what is
built and when (`tech_plan.md`, `tech_sync_addendum.md`) and what law/ops require (`checklist.md`), measured against
Michele's 2026-10-03 decisions (gitsync sync is the normal case; bank structure will change).
Written 2026-10-03. Read-only: no repo file changed, no pipeline run, no paid call. Repo read at master `460e403`.
gitsync sources: the copies in `gitsync_src/` (main `70a48fc`).

Labels: **Fact** = read in code/source today (file:line) or on a page (URL, accessed 2026-10-03).
**UNVERIFIED** = not checked. **REASONED** = derived from facts, not run.

---

## Summary

The five documents were written in parallel and the two addenda were bolted on after; they disagree in ways that
matter. The four worst problems:

1. **Bring-from-Moodle per-question choices (UI M5) have no backend design.** Built the natural way, "untick" silently
   marks a colleague's Moodle edit as already in the bank. The next bank edit then overwrites it without warning (C1).
2. **The tech roadmap never builds the chosen UI.** Phase 1 builds Streamlit parity, and about ten UI "NEEDS SERVICE"
   items have no work line (H1).
3. **The sync design breaks on its own mechanics:**
   - the createrepo commit fails under the planned empty git environment, so every question gets re-versioned in live
     quizzes (H2);
   - Stop-by-kill can create duplicates (H3);
   - protected `main` branches and the App's permissions block the bookkeeping commit (H4).
4. **Requirement 2 is not met.** Ids, leases, selections and "parts" are still keyed by repo path, and the open
   decisions that would fix this sit in the wrong phase (H5, H7).

The checklist still says "no network call to Moodle", in at least five places (H6).

| ID | Sev | Title |
|---|---|---|
| C1 | critical | "Untick" / partial Bring silently records Moodle edits as in the bank: lost work later |
| H1 | high | The chosen UI concept has no build phase; ~10 UI NEEDS SERVICE items have no tech work line |
| H2 | high | createrepo's "Initial Commit" fails in the planned env → every question re-sent as a new Moodle version |
| H3 | high | Stop = kill (tech) vs "stop after this question" + "no duplicates" (UI): kill window creates Moodle duplicates |
| H4 | high | Bookkeeping commit to `main` vs protected branches and the App's permission set |
| H5 | high | "Nothing depends on layouts" is violated by path-derived ids, leases and selections |
| H6 | high | Checklist still built on "no network call to Moodle"; Moodle tokens missing from breach, erasure, kill-switch, data-map items |
| H7 | high | Open/contradictory decisions block phase 0-1 (sitting per tab vs per user; one link vs parts; migration now vs later; Postgres) |
| H8 | high | Sync is scheduled in phase 1 before its prerequisites (encryption, RepoHost, run_git, Postgres leases) |
| H9 | high | UI's optional admin request for core listing functions contradicts the tech's own privacy condition |
| M1 | medium | The strict sync lock makes the UI's headline flow (Add to bank → Send to Moodle) fail |
| M2 | medium | After a stopped send, the computed preview shows our own sends as conflicts and blocks "Send the rest" |
| M3 | medium | The sync worker's "only way out is the egress proxy" also blocks its git push to the repo host |
| M4 | medium | UI computes a colleague's Moodle state "if anyone's key allows": cross-user credential use |
| L1 | low | Release naming: UI says "Gitsync 1.2.1", the plugin reports "1.2.0"; "four tags" is really six |
| L2 | low | Leftover UI copy and columns that contradict the decision or gitsync's API |

---

## C1 (critical). "Untick" / partial Bring silently records Moodle edits as in the bank

**UI promise.**
- `ui_sync_addendum.md:625-626`: "Unticking 'take it' leaves that question out of the draft. The bank keeps its
  version, and the next Send is blocked for it again (honest note shown)."
- `:610-611`: "Deleted in Moodle… keep / remove". "Changed in both: keep Moodle's / keep your bank's / combine".
- `:634-636`: Discard says "The next send stays blocked until you bring them again."

**Backend.**
- `tech_sync_addendum.md` §4.2 (`:319-322`) runs the real export into the sync clone, then "Apply commits from that same
  tree". §3.2 "From Moodle" step 4 (`:220-223`) forbids changing exported files.
- There is no design anywhere for **per-question manifest handling**. Export rewrites both the file and the manifest
  entry (`exportedversion`).

**Attack (REASONED from Fact).** Ana edits *Bilinearity* in Moodle (v6 → v8). Michele presses Bring and unticks it.
The obvious build:
1. revert the file to the bank's content;
2. commit the rest of the tree, including the manifest, which now says `exportedversion = 8`;
3. merge.

The file's last commit on `main` is unchanged, so `currentcommit == moodlecommit` (the import skips it:
`gitsync_src/classes/import_repo.php:821-826`). Moodle's version 8 equals `exportedversion`, so there is no conflict
(G15). The UI shows **"In Moodle / in step"** while Moodle holds Ana's text and the bank holds the old one.

Months later Michele edits the bank copy. The next Send passes gitsync's own check, because 8 is now "known". It pushes
Michele's version over Ana's edit with no warning. Ana's work is lost to every quiz set to "Always latest".
"Always latest" is Moodle's default when a question is added to a quiz (secondary sources: help.otago.ac.nz,
MDLQA tracker, via search 2026-10-03; official page not fetched).

The same hole opens for "Keep the bank's" if the implementer also keeps the manifest from the export. Discarding the
whole draft is safe only because the branch is thrown away.

**Evidence.**
- `ui_sync_addendum.md:599-636`;
- `tech_sync_addendum.md:216-226, 317-322`;
- `gitsync_src/classes/import_repo.php:815-831` (skip rule), `:1162-1185` (version check, cited by the UI addendum).

**Fix.** Add a §4.3 "Applying a Bring draft" to the tech addendum. Per question, the manifest entry is written from the
teacher's choice:
- taken → export's entry;
- unticked or discarded → the *pre-export* entry restored byte for byte, so the conflict stays visible;
- "keep the bank's" → export's `exportedversion` plus the bank file content, committed as a *new* commit so
  `currentcommit ≠ moodlecommit`.

Add a regression test for each of the three. Until it exists, remove "untick" from M5.

---

## H1 (high). The chosen UI concept has no build phase; its NEEDS SERVICE list is unscheduled

**Contradiction.**
- `tech_plan.md` §11 Phase 1 (`:935-951`) builds the **Streamlit dev UI's** shape:
  - "three panel toggles";
  - "Navigation row: Bank/Question/Version… Talking to / Switch";
  - "Save as commit / Save & tell Planner / Save & start Planner".
- Its done-criterion is parity with `ground_parity.md` §1.
- `ui_synthesis.md` (the chosen teacher_first concept) replaces exactly these:
  - C8 (`:121`): "Save verbs drop from four to two (Save draft, Add to bank)";
  - Questions/Materials places, the road, cards, S1-S18.
- `tech_plan.md` never cites `ui_synthesis.md`. Phases 2-4 contain no "build the teacher UI" line either. Phase 3's
  done-when (`:991-995`) assumes screens that no phase builds.

**UI NEEDS SERVICE items with no tech work line.** Counted with grep on 2026-10-03; each term occurs 0 times in
`tech_plan.md` and in the addendum.
- Structured review decision (Q1; `ui_synthesis.md:1573`; 6.2 item 4).
- Direct "Planner on a new question" entry (Q2; 6.2 item 5).
- Code-gated human "Add to bank" merge and revert (Q3; 6.2 item 6).
- Driver tab / "Take over" lock (E8; 6.2 item 7).
- Specific feedback, Options and deployed variants in the editable model (6.2 item 12).
- Section diff "What changed" (6.2 item 13).
- Presets computed from the keys held (Q9).
- Sample bank (Q12).
- "Bring in a Moodle XML file" (Q13).
- **Repo creation**, which is S2's *default* card "Start a new, empty bank" (`ui_synthesis.md:422-427`). The tech
  plan explicitly drops it: "Repo creation left out of v1" (`tech_plan.md:370`).

**Attack.** Michele follows the tech roadmap with Claude Code. After about 30 sessions he has a React clone of
Streamlit, not the product the UI work chose. Then the S2 onboarding default fails for every new teacher, because the
backend cannot create a bank.

**Fix.**
- Re-cut phase 1 as "teacher_first shell on the service". Keep Streamlit parity only as the *service* checklist.
- Add a table to `tech_plan.md` §11 mapping every `ui_synthesis.md` 6.2 item and every `ui_sync_addendum.md` 9.2
  item to a phase.
- Make S2's default "Use a bank I already have" until repo creation is verified, and add the GitHub permission for it
  to the spike list.

---

## H2 (high). createrepo's "Initial Commit" fails in the planned environment → mass re-versioning in live Moodle

**Fact.**
- `createrepo` ends in `commit_hash_setup()`: `exec("git add --all"); exec('git commit -m "Initial Commit - …"')`,
  then sets `currentcommit`/`moodlecommit` only `if ($commithash)` (`gitsync_src/classes/cli_helper.php:666-684`).
- `exec` ignores the exit status.
- The tech addendum starts the child with an empty environment, "plus `PATH`, `LANG`, `HOME=/run/sync/<run_id>/home`
  and the proxy variables" (`tech_sync_addendum.md:153`).
- `tech_plan.md` §4.4 also sets `GIT_CONFIG_GLOBAL=/dev/null`. No `GIT_AUTHOR_*`, `GIT_COMMITTER_*` or
  `user.email` reaches the CLI.

**Attack (REASONED).**
1. `git commit` dies with "Please tell me who you are". The commit hashes are never set.
2. The manifest is written without `moodlecommit`.
3. Our worker then commits the tree as the Bring review, and the teacher merges.
4. At the first Send, `import_repo.php:821-826` skips a question only when both commits are set and equal. So
   **every one of the 57 questions is re-imported as a new Moodle version**.
5. Every "Always latest" quiz in the live course moves to a new version. During term this is visible to students and
   pollutes history.

The case-C migration (`tech_sync_addendum.md:746-747`) relies on exactly this "Initial Commit".

**Fix.**
- The sync worker's child env must carry `GIT_AUTHOR_NAME/EMAIL` and `GIT_COMMITTER_NAME/EMAIL` from the user's
  identity, the same values as `run_git`.
- After every createrepo/export, assert that each manifest entry has `moodlecommit` and `currentcommit`. Otherwise fail
  the run with `preview_mismatch`.
- Add a recorded-transcript test of an env with no git identity.

---

## H3 (high). Stop semantics disagree, and the tech version can duplicate questions in Moodle

**Contradiction.**
- UI: "Stop after this question… A re-run creates no duplicates" (`ui_sync_addendum.md:531-533`; QS13; M4 "Stopped"
  variant).
- Tech: "Stop kills the process group" (`tech_sync_addendum.md:251-258`), with no wait for a question boundary.

**Fact.** In `import_repo.php:848-883`:
- the question is created in Moodle by the HTTP call (`execute()`, `:854`);
- only afterwards is the success line written to the temp record (`fwrite($tempfile, …)`, `:883`);
- nothing is flushed explicitly, and a success prints nothing to stdout.

**Attack.** Stop lands after Moodle answered "created qbe 4711" but before `fwrite`, or the write is still in PHP's
stream buffer (UNVERIFIED whether PHP buffers it). `recovery()` never learns of 4711. "Send the rest" re-creates the
question: a duplicate in the live course, the exact Trieste failure the plan set out to avoid. The UI's per-question
progress ("✓ … Moodle version 7") has no stdout source either; only the temp file can feed it.

**Fix.**
- Implement Stop as the UI says. Set a flag, watch the temp file grow by one line, then kill. Use a hard kill only
  after a timeout (REC 60 s), and in that case label the result "may have created one extra copy: check *name*".
- Drive progress from the temp file, not stdout.
- Add a test: kill between the response and the temp write → the next preview flags the possible duplicate.

---

## H4 (high). Bookkeeping commits to `main` vs protected branches and the App's permissions

**Contradiction.**
- `tech_sync_addendum.md` §8.2 (`:502-513`):
  - pushes "Moodle sync: record versions" straight to `main` after every Send;
  - recommends turning on **branch protection against force-push** when a bank is linked.
- `tech_plan.md` §4.2 (`:368-370`) asks for Contents, Pull requests, Issues and Metadata only, "all at once, so org
  owners approve once".
- `checklist.md` ABU-3 (`:878-883`) says "nothing administrative".
- **Fact** (https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps, accessed
  2026-10-03): branch-protection and ruleset endpoints need **Administration: write**. So the REC cannot run as
  specified. Adding the permission later forces every org owner to re-approve, and it breaks ABU-3.
- UI QS3's fallback for protected `main`, "a draft that is added automatically" (`ui_sync_addendum.md:1134`), cannot
  work where reviews are required. Standard GitHub behaviour (not re-checked today): an author cannot approve their own
  PR.

**Attack.** IDEMS-style org banks with required reviews:
1. The Send succeeds in Moodle.
2. The record push is refused. The UI shows "Couldn't save the record" (`ui_sync_addendum.md:559`).
3. `main`'s manifest is stale, so the next preview sees Moodle versions it doesn't know as "Changed in Moodle", which
   blocks Send.
4. "Bring first" exports, and that again needs a merge nobody can self-approve.

The bank is stuck. The tech addendum's rebase-then-alert path (`:508-509`) does not cover a protected branch.

**Fix.**
- Drop the branch-protection REC, or make it advice to the owner rather than an API call.
- At link time, detect protection on `main` through `RepoHost` (a read needs only Metadata/Contents, UNVERIFIED) and
  refuse the link with plain words, or offer a dedicated `moodle-sync` branch.
- Add a decision: "manifests on a side branch vs `main`" (note: gitsync reads the manifest from the working tree, so a
  side branch is feasible, REASONED).

---

## H5 (high). "Nothing depends on today's layouts" is violated by path-keyed identity

**Michele's requirement 2:** the structure will change; go through a layout interface; never paths.

**Contradiction in the plan's own data model.**
- `QuestionRef.ref_id` is "opaque, stable: **hash(bank_id, root, path)**" (`tech_sync_addendum.md:656`). It changes
  the moment a migration `git mv`s a file (§11.2, §11.3) or a future layout re-roots it.
- `selections (… relative_path …)`, `worktree_leases (… question_path …, UNIQUE(user_id, bank_id, question_path))`
  (`tech_plan.md:284-286`), `sync_items.repo_path` and `bank_links.sync_root_path` are all path-keyed.
- The UI routes `/b/{bank}/q/{question}` and drafts per question (`ui_synthesis.md:265`) use whatever id the backend
  hands out.
- The "cross-layout identity" is the XML `idnumber` (`tech_sync_addendum.md:659`), but the UI's own wireframes show
  most rows with "no idnumber" (`ui_sync_addendum.md:733-741`).
- Phase 0 ships `banks/questions/versions` routes (`tech_plan.md:926`) **before** layout step 5 (refs and categories,
  phase 1: `tech_sync_addendum.md:895`). The first public API contract is therefore path-shaped.

**Attack.** Michele migrates the LA bank (case B):
- every bookmark, open draft link, saved selection, lease and Version history (`git log` without `--follow`,
  `agents/question_bank.py:1262`, Fact) points at nothing;
- two refs now exist for one question;
- K4's uniqueness on `question_path` lets the same question be opened twice under its old and new path.

**Fix.**
- A `questions` table: `ref_id` = server-generated UUID, plus `(bank_id, layout_kind, current_path, past_paths[])`.
  The layout driver updates `current_path` on rename/move/migration.
- Leases, selections and sync_items reference `ref_id`.
- Move layout step 5 into phase 0 before any bank route ships.

---

## H6 (high). The checklist still rests on "no network call to Moodle", and has no Moodle-token items

**Now false** (the decision of 2026-10-03 reverses the rule for the web app):
- `checklist.md:63-64` (short version item 2);
- `:261-263` (§2.3 "already true by design: there is no network call to Moodle");
- `:1406` (§6.2 standing rules);
- `ui_synthesis.md:968` S14 copy "We never connect to your Moodle" (kept "unchanged in shape" by
  `ui_sync_addendum.md:846`).

The tech addendum's §12.2 rewrites only four of these and is "not edited here".

**Missing entirely**, although the tech addendum calls the token "like a manager password" with `RISK_DATALOSS`
(`tech_sync_addendum.md:345-349`):
- data map §5.1 (`:1136-1152`): no Moodle tokens, site URLs, course names, `sync_runs.cli_output_redacted`,
  `recovery_blob` or sync clones;
- DEL-1 / §5.10 erasure: no tokens or sync clones;
- DEL-3: cancels sittings, not a **running delete-in-Moodle sync**;
- INC-2 kill switches: no "pause all Moodle syncs" or "wipe `moodle_tokens`";
- INC-4 notification texts: none for the schools' Moodle admins, who alone can revoke;
- SEC-2 rotation list;
- SEP-3 RLS table list;
- DEL-6 export (sites and links);
- ABU-6 says "no user-typed URLs" in phase 2, but Moodle URLs are user-typed from phase 1 (`tech_sync_addendum.md`
  §14).

**Attack.** A store breach leaks tokens for N schools' Moodles. The runbook has no step, no template and no contact
path. The 72-hour clock runs while someone works out that only each school's admin can revoke a token.

**Fix.** Apply §12.2 and MDL-1..6 to `checklist.md` now, plus the items listed above:
- "Moodle tokens" in the data map, DEL-1, DEL-3 ("stop syncs, then delete tokens"), INC-2(g) and INC-4(5)
  "message to the school's Moodle admin";
- SEC-2 and SEP-3;
- reword ABU-6 to "user-typed URLs only through the egress proxy, Moodle only".

Remove "We never connect to your Moodle" from S14 for linked banks and reword it for unlinked ones.

---

## H7 (high). Open or contradictory decisions block phase 0-1

| Topic | UI says | Tech says | Blocks |
|---|---|---|---|
| Sittings | "one run per user in v1" (`ui_synthesis.md:658`) | Decision 1 REC "one per tab" (`tech_plan.md:1016`) | Phase 0 `/api/sittings` and the run-registry shape |
| Links per bank | QS1 REC "several links, one per **part**, plus send-only copies" (`ui_sync_addendum.md:392-396, 1132`) | Decision 54 REC "one Moodle place per bank in v1, sync root at the repo root"; several roots in **phase 3** (`tech_sync_addendum.md:478-480, 917, 941`). Links have no direction concept | M2/M3/M8 screens; `bank_links` schema |
| Both sides have questions | M2 case 3 "bring Moodle's into a new **part**" + QS7 "no automatic matching in v1" | §11.3 case C: export, then **match by idnumber/name** and merge, built in **phase 1** | The first-link wizard |
| Migration / new-bank shape | QS10 "only after the new bank structure is decided" | Phase 1 builds migration B+C (M-L); decision 60 makes new banks gitsync-shaped "from birth" | Decision 60 effectively *chooses* the structure that Michele said will change |
| Bring landing | QS2 "always a draft" | Decision 47: direct commit for a first export into an empty bank | Flow 12 |
| Postgres | — | Decision 2 is open ("wait until phase 2" is an alternative) | Phase-1 sync needs `sync_runs`/`sync_items` in Postgres (`tech_sync_addendum.md:893`) |

**Attack.** Claude Code starts phase 0 on the tech REC (per tab), and the UI is drawn per user. Phase 1 builds a
migration into a layout that the "very likely change" then replaces. "Several parts" UI screens are built against a
schema that holds one root.

**Fix.**
- One reconciled decision list, merging tech §12 + §15 with UI §5 + §9.3.
- Mark as "must answer before phase 0":
  - 1 / sittings;
  - the future bank structure (a new decision);
  - 54 / QS1;
  - 60 / QS10;
  - 47 / QS2;
  - 2.
- Until the structure is decided, take migration out of phase 1, as QS10 recommends.

---

## H8 (high). Sync is scheduled in phase 1, before its prerequisites exist

`tech_sync_addendum.md` §14 phase 1 (`:887-900`) needs several pieces the tech plan only builds in phase 2:
- encrypted tokens: "add site + token (local `LocalMasterKey`)". But `KeyWrapper`/`LocalMasterKey`/envelope
  encryption is phase-2 BYOK work (`tech_plan.md:961`);
- Bring "as a review (PR)" and a bookkeeping push "as the teacher (user token)". But `RepoHost` and the per-user token
  are phase 2 (`:963`). Phase 1 has only Michele's `gh` login on the host, which a separate sync-worker container
  cannot use;
- the lock "no sync while a sitting holds a worktree". But `worktree_leases` in Postgres is phase 2 (`:964`); phase 0
  has only "an in-memory lease registry" (`:924`) inside the web process, which the separate worker cannot see;
- `run_git` with a fresh env and timeouts is phase 2 (`:963`).

**Attack.**
- Phase 1 either pushes with Michele's ambient credentials from a container: a new secret-plumbing hack, against SEP-7.
- Or it stalls.
- Or the sync worker grows a second, divergent git/credential path that phase 2 then has to undo.

The phase-1 "done when" includes "one run against a real Moodle with his admin's token". An IP-restricted token
(decision 50) cannot work from Michele's home connection before the egress IP exists (phase 2).

**Fix.**
- Either make sync its own phase "1b" *after* the phase-2 security foundations (RepoHost, `run_git`, KeyWrapper,
  Postgres leases),
- or move those four items into phase 1 explicitly and resize it.

State that phase-1 real-Moodle tests use an unrestricted, short-lived token on a test Moodle only.

---

## H9 (high). The UI asks admins to widen the token; the tech makes "don't" a condition of the privacy promise

**Contradiction.**
- `ui_sync_addendum.md:264-269`: an optional fifth line asks the admin to "add the functions
  core_enrol_get_users_courses and core_course_get_contents to that service". M2's first wireframe (`:316-330`) shows
  a **course list** as the normal step 2.
- `tech_sync_addendum.md` §12.1 condition 2 (`:800-802`): "we tell admins **not** to add other functions to the
  service", or the token gets more powerful. §2 step 2 (`:191`): listing is "not in v1".
- The tech addendum's own proposed STU-7 text (`:816`) makes "asks admins to add functions to the gitsync service" a
  DPIA-reopening trigger.

**Attack.** The admin follows our message and adds core functions, possibly more than the two named, since admins copy
whole sets. The stored token, already able to delete questions, can now read enrolments and course contents. The
privacy notice's "token cannot reach users" becomes false for that school, and nothing in our code notices.

**Fix.**
- Delete line 5 and make "paste the address" the only M2 step-2 path in v1.
- Add a startup check: call one core function with the token and expect a refusal. If it succeeds, warn the teacher
  and Michele ("this key can do more than [App] needs").
- Resolve the function names (UNVERIFIED) before ever reinstating the line.

---

## M1 (medium). The strict sync lock breaks the UI's headline flow

`tech_sync_addendum.md` §7 (`:463`; decision 53) refuses a sync "while any sitting holds a worktree on that bank".
Leases belong to the run and live until the idle limit, REC 4 h (`tech_plan.md:211, 1032`).

The UI's road is different:
- S10/S12 Add to bank → receipt "Not in Moodle yet. [Send to Moodle]" (`ui_sync_addendum.md:943`);
- S6 primary "Send to Moodle".

Both appear while the Planner's sitting is typically still open and waiting on that bank. The UI has no state or copy
for "your own assistant conversation blocks the send" (M7 lists only "Ana is sending").

**Attack.** Every teacher who presses the very next button on the road is refused, for up to 4 hours, until they find
"End".

**Fix.** Take decision 53's alternative: lock only around merges to `main`. The sync clone is separate and syncs read
`main` only (`tech_sync_addendum.md:481-483`). Or add an M7 row with an [End the conversation and send] action.

---

## M2 (medium). After a stopped or crashed send, the preview blocks its own recovery

The "to Moodle" preview uses "the committed manifest, M" (`tech_sync_addendum.md:291-296`). After a stopped import,
the new Moodle versions are recorded only in `recovery_blob`, not in M (`:209-213`). Those questions' Moodle versions
∉ {importedversion, exportedversion}, so they are classified **conflict**, and "the whole sync is not offered" (`:306`).

gitsync itself would run `recovery()` first and pass (`gitsync_src/classes/import_repo.php:900-910`). The UI promises
**[Send the rest]** (`ui_sync_addendum.md:555-557, 702`). Instead the teacher is told "Moodle has newer edits:
Bring first", for edits they made themselves. Bringing then exports and rewrites those files, creating churn.

**Fix.** The preview builder applies a pending `recovery_blob` to M before classifying (mirroring `recovery()`). Add a
test: stop after k of n → the preview shows k as done, n−k as to send, and no conflicts.

---

## M3 (medium). The sync worker's only exit is the egress proxy, but it must also push to the repo host

`tech_sync_addendum.md:160-162`: "the worker container sits on a Docker network whose **only way out is the egress
proxy**". The proxy allows only hosts of the user's `moodle_sites` rows (`:421-422`). §2.3 (`:167`) and §8.2 also make
the worker clone, fetch and push to GitHub/Forgejo "with the user's token".

**Attack.**
- Either every git operation fails,
- or someone adds github.com to the allow-list and Forgejo `host_base_url`s, which are user-supplied (`tech_plan.md:257`).

The second option reopens SSRF through the repo-host path, which no egress rule covers.

**Fix.** Proxy policy per destination class:
- Moodle: per-user allow-list;
- repo hosts: the registered `host_clients` base URLs only, same private-address refusal.

Run git through the proxy too (`https.proxy` in the `run_git` env), and add an SSRF test for a Forgejo URL that
resolves to a private address.

---

## M4 (medium). The UI shows a colleague's Moodle state computed with someone else's key

`ui_sync_addendum.md:852`: a user without a key sees "state from the record + last check **if anyone's key allows**".
`:145-146`: the check runs whenever the Questions page opens. So Michele's page views spend Ana's decrypted token on
Moodle calls (logged in Moodle under Ana, `export_question.php:130-134` for exports). The tech plan scopes decryption
to "the web process for one read call" for the token's owner (`tech_sync_addendum.md:340-341`) and says "the key
belongs to the person" (UI §0 point 2).

**Fix.** Show a shared check only when it was run by its owner (cache per link with `checked_by`). Never decrypt a
token for another user's request; otherwise show "Moodle not checked" for keyless users.

---

## L1 (low). Version naming does not line up

- The plugin's own release string is `'1.2.0 for Moodle 4.1+'` at version `2026090200`
  (`gitsync_src/version.php:28,35`, Fact).
- UI copy and the admin message say "Gitsync 1.2.1" (`ui_sync_addendum.md:193, 238`).
- The probe returns only the integer (`tech_sync_addendum.md:132-139`).
- Admins will see "1.2.0" in Moodle's plugin list after following our "install 1.2.1" message.
- The tech addendum says "today four tags" (`:123`). GitHub lists **six**: v0.8.0-beta, v0.9.0-beta, v1.0.0-beta,
  v1.1.0-beta, v1.2.0-beta, v1.2.1-beta (https://github.com/maths/moodle-qbank_gitsync/releases, accessed
  2026-10-03).

**Fix.** Keep a `versions.json` mapping int → tag → release string. Show the tag *and* "Moodle shows it as '1.2.0'"
in the admin message.

## L2 (low). Leftover copy and columns

- M6's "used in 1 quiz" column: the tech says no gitsync function returns quiz usage (`tech_sync_addendum.md:269`).
  `get_question_list` returns a quiz list only (`gitsync_src/classes/export_repo.php:433`). Drop the column.
- M4's "✓ every question builds in STACK" runs a STACK `/test` for every question on every preview. That has no
  backend line and no share in the preview proxy's in-flight caps (`tech_plan.md` §8.3). Run it on changed questions
  only, behind the worker `/test` share.
- `tech_plan.md:100` and §0 line 9 ("Never: any call to a user's Moodle") are still unedited. The addendum lists the
  change (§13) but the base document is what Claude Code will read first.

---

## Spot-check of cited facts (10+)

| # | Claim | Source cited | Result |
|---|---|---|---|
| 1 | `verify_bank_layout()` is called from nowhere | `agents/question_bank.py:310-327` | **Confirmed.** grep finds only the definition (plus a .pyc). |
| 2 | `BankLayout` and its two instances | `agents/question_bank.py:239-290` | **Confirmed** (`root_folder="questions"`/`"top"`). |
| 3 | `planned_authoring` refuses a leading `questions/` whatever the layout | `agents/planned_authoring.py:326-331` | **Confirmed.** |
| 4 | Run thread is a daemon | `agents/app_service.py:252` | **Confirmed.** |
| 5 | `Session.api_key` has no `repr=False` | `agents/session.py:112` vs `:122` | **Confirmed.** |
| 6 | `list_question_versions` has no `--follow` | `agents/question_bank.py:1262` | **Confirmed.** |
| 7 | Hard-coded "Concierge" git identity | `agents/question_bank.py:2180-2181` | **Confirmed.** |
| 8 | gitsync aborts exit 0, prompts read fresh stdin, worktree check, `.gitignore` only if absent | `gitsync_src/classes/cli_helper.php:720-760, 825-827, 954-964` | **Confirmed.** It also revealed H2 (createrepo commit at `:666-684`). |
| W1 | Branch protection needs a GitHub App permission (plan assumes the four listed suffice) | https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps, 2026-10-03 | **Needs Administration: write.** Contradicts the plan (H4). |
| W2 | gitsync has four release tags; latest v1.2.1-beta 2026-09-02 | https://github.com/maths/moodle-qbank_gitsync/releases, 2026-10-03 | **Latest confirmed; six tags, not four** (L1). |
| W3 | Moodle tokens can have IP restriction and Valid until (UNVERIFIED in the addendum) | https://docs.moodle.org/en/Using_web_services, 2026-10-03 | **Confirmed** for current docs ("you can also set IP restriction and Valid until on a token"); per-version 4.1-5.2 not checked. |
| W4 | A GitHub App user token as a git password is undocumented (plan marks it UNVERIFIED) | https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-with-a-github-app-on-behalf-of-a-user, 2026-10-03 | **Consistent.** The page says nothing about git over HTTPS. The spike stays load-bearing. |
| W5 | FastAPI native SSE from 0.135.0, 15 s keep-alive | https://fastapi.tiangolo.com/tutorial/server-sent-events/, 2026-10-03 | **Confirmed.** |
| W6 | "Always latest" quiz slots pick up new versions (UNVERIFIED in both addenda) | Web search 2026-10-03: help.otago.ac.nz, Moodle tracker MDLQA | **Supported by secondary sources:** "Always latest" is the default when adding to a quiz; submitted attempts keep their version. The official docs page was not fetched (404 on the URL tried). |

No cited fact checked here was wrong in substance. The errors are in what the documents *infer* from them and in what
they leave out between documents.
