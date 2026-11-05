# Technical plan, addendum: "Sync with Moodle" (gitsync) and banks that don't depend on a layout

Written 2026-10-03. This extends `tech_plan.md` (same folder). It does not replace it. It builds on
`research_gitsync.md` and on Michele's decisions of 2026-10-03:
- the server runs the official gitsync CLI with a per-user Moodle token, encrypted like the API keys;
- every sync shows a preview of what will change;
- deletions are a separate step that the teacher confirms;
- syncs run from `main` only;
- the manifests are committed to the bank;
- the "download the XML, open Moodle's import page" route stays as the fallback;
- nothing depends on today's two bank layouts.

**What I read.** The gitsync sources in `gitsync_src/`, plus four CLI entry scripts that were missing there. I fetched
those read-only from `github.com/maths/moodle-qbank_gitsync`, branch `main`, on 2026-10-03, and saved them in
`gitsync_cli/` (`importrepotomoodle.php`, `exportrepofrommoodle.php`, `deletefrommoodle.php`, `createrepo.php`). In the
repo, at master `460e403`, I read `agents/question_banks.py`, `agents/question_bank.py`,
`agents/planned_authoring.py:313-335` and the 2026-09-15 entry in `log/2026-09.md:514-526`. I changed no repo file.
I ran no pipeline and made no paid call.

**Labels** are the same as in the tech plan:
- *Fact* = read in code (`file:line`) or on a page;
- *ESTIMATE* = reasoned, not measured;
- **UNVERIFIED** = not checked (all collected in §16);
- *REC* = recommendation; Michele decides.

gitsync file references are relative to `gitsync_src/`, except the `cli/*.php` entry scripts, which are in
`gitsync_cli/`.

---

## 0. The addendum in twelve lines

1. **A sync worker runs the sync.** It is a separate container holding PHP 8.3, git, and one gitsync checkout per
   supported plugin version. It runs **one sync at a time** per container, inside a throwaway directory. It is not a
   container started per run, so it needs no Docker socket.
2. **The gitsync version is detected, then pinned.** Our server asks Moodle which version it has: one read call
   that *deliberately* fails the version check, whose error names the site's version. It then pins the link to the
   matching checkout. Unknown version → "Ask your Moodle administrator to install gitsync release X".
3. **The token is handled like an API key.** It is stored with the same envelope encryption and a write-only API,
   and the browser only ever sees its last 4 characters. It reaches the CLI only through a `config.php` that exists
   for one run, on a temporary disk, never on the command line we build. The CLI's output is scrubbed of the exact
   token value before it is stored.
4. **Every byte to Moodle goes through an egress proxy.** It refuses private, loopback, link-local and metadata
   addresses *when it connects*, which also defeats DNS rebinding. HTTPS only, no redirects, a per-user list of sites,
   and one fixed outgoing IP, so Moodle admins can IP-restrict the token as gitsync's docs ask.
5. **The CLI's y/n prompts are answered by a driver.** It reads each prompt and answers only what the confirmed
   preview allows. Anything unexpected → abort. The CLI has **no non-interactive flag, no dry-run, and exits 0 even
   when it aborts** (Fact, §1). So success is judged from the manifest and git, never from the exit code.
6. **Preview, "from Moodle":** the real export into a throwaway clone (it only *reads* Moodle, Fact), shown as a
   per-question diff.
7. **Preview, "to Moodle":** computed from the committed manifest, `git log` and one read-only `get_question_list`
   call. A Moodle-side change since the last sync shows as a conflict, and the run is not offered.
8. **Locks:** one active sync per bank link, enforced by a database index. No sync while a sitting holds a worktree
   on that bank. No new sitting on that bank while it syncs.
9. **Manifests are committed** next to `top/`, with a `.gitignore` written by us. That file *must* also ignore
   `manifest_backups/`, or the second sync aborts (Fact, §8). After every sync, one small commit of bookkeeping goes
   to `main`.
10. **New tables:** `moodle_sites`, `moodle_tokens`, `bank_links`, `sync_runs`, `sync_items`, and one `bank_locks` row
    type.
11. **A layout interface, `BankLayoutDriver`, grows out of today's `BankLayout`.** The web app sees only question
    references and Moodle-style categories, never paths. Companion notes move to a sidecar folder outside `top/`.
12. **Migration tool:** native → gitsync shape. When the questions are already in Moodle, *export from Moodle, then
    merge the bank's newer content into those paths*. Never re-import.

**Privacy:** gitsync moves questions, categories and quiz layouts, **no attempts, users or grades** (verified, §12).
"No student data" still holds. The reason is no longer "no connection"; it is now "the token can only call six
question functions, and our client calls only three of them".

---

## 1. Facts from the gitsync sources that the design rests on

| # | Fact | Where |
|---|---|---|
| G1 | Every prompt reads one line from a freshly opened `php://stdin`. With the default `$usecontinue = false`, the question is "Abort? y/n" and **only exactly `n` continues**. Anything else, including end of input, exits. | `classes/cli_helper.php:954-964`, `classes/import_repo.php:1072-1083`, `cli/config_sample.txt:82-84` |
| G2 | Deletion asks "Delete <path> from Moodle? y/n" for each question. Only exactly `y` deletes. | `classes/import_repo.php:956-957, 1020-1021, 1037-1066` |
| G3 | The context confirmation prints the Moodle URL, context level, course, module and category, then asks G1's question. | `classes/cli_helper.php:856-942` |
| G4 | "Manifest file is empty…" asks G1's question before a first import. A delete run with an empty manifest says "You probably want to abort" and asks. | `classes/import_repo.php:467-473, 980-984` |
| G5 | **No flag skips the prompts and there is no dry-run.** The option lists of the four entry scripts contain no such flag. | `gitsync_cli/importrepotomoodle.php`, `exportrepofrommoodle.php`, `deletefrommoodle.php`, `createrepo.php` (option arrays) |
| G6 | **Every abort exits with status 0**: `call_exit()` is a bare `exit;`. | `classes/cli_helper.php:825-827`, `classes/export_trait.php:353-355` |
| G7 | The scripts load `./config.php` **relative to the working directory**, so they must be run from inside `cli/`. The token's default comes from `$token[$instance]` in that file. | `gitsync_cli/importrepotomoodle.php:27, 141-147` |
| G8 | The "Processed N arguments" echo prints only **command-line** arguments, not defaults from `config.php`. A token passed with `-t` would be printed. | `classes/cli_helper.php:113-123` |
| G9 | **At module level** (every bank on Moodle 5, and quizzes), export starts a child `php` process **with the token on its command line**. The `-w` flag suppresses the echo. Quiz imports do the same. | `classes/export_trait.php:296-342`, `classes/import_repo.php:1373-1380` |
| G10 | The CLI sets no curl timeout and no `FOLLOWLOCATION`. Its only options are `RETURNTRANSFER`, `POST`, `POSTFIELDS`, and `CAINFO` when `GITSYNC_CAINFO` is set. The token travels in the POST body (`wstoken`). | `classes/curl_request.php:55-64`; `classes/import_repo.php:259`, `export_repo.php:244` |
| G11 | Before any work, `get_question_list` compares the CLI's `GITSYNC_VERSION` with the site's `get_config('qbank_gitsync')->version` and throws `versionmismatch` with both numbers. The check runs **before** the context is resolved. Today's value is `2026090200`. | `classes/external/get_question_list.php:145-152`; `classes/cli_helper.php:57`; `version.php:28` |
| G12 | The git checks run `git add .`, then `git diff-index --quiet HEAD`, and abort on any change anywhere in the repo. | `classes/cli_helper.php:781-800` |
| G13 | "Repo initialised" means `git rev-parse --git-dir` must **end in `.git`**. In a linked `git worktree` that command returns `…/.git/worktrees/<name>` (git's documented behaviour; not run here), so **a sync cannot use today's editing worktrees** and needs a real clone (to confirm in spike S1). | `classes/cli_helper.php:740-752` |
| G14 | A `.gitignore` is written only if none exists. It ignores `**/*_question_manifest.json` and `**/*.tmp`. Every run copies the manifest into `manifest_backups/<timestamp>_<name>`. | `classes/cli_helper.php:720-731, 808-813` |
| G15 | Import updates each manifest entry's `currentcommit` from `git log -n 1 -- <file>`. It imports only the files whose `currentcommit ≠ moodlecommit`, and aborts if a Moodle version differs from both `importedversion` and `exportedversion`. The server checks that again on each import. | `classes/cli_helper.php:641-660`; `classes/import_repo.php:818-881, 1089-1180`; `classes/external/import_question.php:140-152` |
| G16 | Export and create call only `export_question` and `get_question_list`. Both are read functions. | `classes/export_repo.php:244-255`, `classes/create_repo.php:227-238`, `db/services.php:28-58` |
| G17 | A failed import leaves `*_manifest_update.tmp`, and the next import's `recovery()` reads it so it does not create the same questions twice. | `classes/import_repo.php:907`; `classes/cli_helper.php:556-620`; `doc/processdetails.md` |
| G18 | File and folder names: the characters `/ \ ? % ' * : | " < > . $ ! `` ` `` & tab` and spaces are replaced by `-`, so `..` cannot survive. Category names are cut at 200 characters, question names at 230. | `classes/cli_helper.php:83`; `classes/export_trait.php:170-200, 266-273` |
| G19 | The `qbank_gitsync_ws` service holds exactly six functions, `restrictedusers = 1`. | `db/services.php:64-77` |
| G20 | Importing a quiz *structure* into an existing quiz resets its settings: no password, open and close times set to 0, no time limit, fixed review options. The docs say to use it only on a new, blank quiz. | `classes/external/import_quiz_data.php:140-186`; `doc/importquizstructuretomoodle.md` |

---

## 2. Where the PHP CLI runs

### 2.1 Options

| Option | How | For | Against |
|---|---|---|---|
| A. A container per sync | The worker starts `docker run --rm sa-gitsync:<ver> …` | Strongest isolation: own process table, so G9's token in argv is visible to nobody else; one image per version | The worker needs the Docker socket, which is root on the host. A socket proxy limits that but adds a moving part. About 1-2 s start-up (ESTIMATE). |
| B. **A sync worker container, one sync at a time** (REC) | One long-lived Python process claims `sync_runs` rows. It copies the pinned gitsync checkout into a per-run temp directory, writes `config.php` there, and runs `php cli/<script>.php` as a child, behind a pseudo-terminal driver (§3.3) | No Docker socket. Several gitsync versions side by side as plain folders. The same image runs locally (phase 1) and hosted. Since only one sync runs per container at a time, G9's argv token is visible only to the sync's own processes. | Throughput is one sync per container. Scale by adding replicas: syncs are rare and short (ESTIMATE seconds to a few minutes for 100-1,000 questions; one HTTP request per question, G10). |
| C. Inside the runner processes | — | Nothing new to run | Mixes PHP and Moodle egress into the process that holds every user's model keys. Rejected. |
| D. Our own Python port of the CLI (research's variant a′) | — | Clean previews, no stdin | Reimplements the manifest logic and follows every release. Research said "not first". Agreed; kept as the long-term exit if upstream will not take §3.5's flags. |

### 2.2 The sync worker (REC B), concretely

- **Image** `sa-sync-worker`:
  - Debian slim + `php8.3-cli`, `php8.3-curl`, `php8.3-xml` (SimpleXML is required: `importrepotomoodle.php`
    exits without it), `git`, `composer install --no-dev` in each checkout (whether the YAML converter needs
    `vendor/` even when YAML is off is UNVERIFIED, so install it anyway), Python 3.x with our sync package.
  - About 150-250 MB (ESTIMATE). x86 and ARM are both fine, unlike the STACK images.
- **Several gitsync versions** live under `/opt/gitsync/<plugin_version_int>/` (e.g. `/opt/gitsync/2026090200/`).
  - A build script, `tools/build_gitsync_versions.py`, walks the history of `version.php` on gitsync's `main`. For each
    `$plugin->version` value it takes the **last** commit that carries it, checks it out and records the commit in a
    `versions.json` inside the image.
  - Sites install gitsync by `git clone` of `main` (README), so a site can sit on an untagged commit. The version
    number is the only thing the server checks (G11), so the number is the key.
  - Whether two commits with the same number can behave differently against the same plugin is UNVERIFIED. REC:
    officially support only numbers that match a **tagged release** (today four tags: v1.0.0-beta, v1.1.0-beta,
    v1.2.0-beta, v1.2.1-beta per `research_gitsync.md`). Other numbers run with a warning, or are refused (decision
    51).
  - PHP: gitsync's CI tests PHP 7.4 to 8.3 (`.github/workflows/moodle-ci.yml` per research). REC one PHP 8.3 for all
    versions. If an old version fails on 8.3, add a second PHP binary for it. Whether v1.0.0-beta runs on 8.3 is
    UNVERIFIED.
  - **Adding a version** = rebuild the image (one CI job) and redeploy the sync worker. Sittings are not touched,
    because the sync worker is separate from the runners. No version is ever deleted while a `bank_links` row pins
    it.
- **Version detection.**
  1. When a teacher adds a site and token, our Python client calls `qbank_gitsync_get_question_list` with
     `localversion=0` and dummy context fields.
  2. G11's check fires before context resolution, so the reply is a `versionmismatch` exception that carries the site's
     number. We parse it from the exception's `debuginfo`/`message`. The exact text comes from the language string in
     `lang/en/qbank_gitsync.php`, which I did not read: UNVERIFIED. If parsing fails, the teacher picks the version
     from a list that shows release names.
  3. The number is stored on `moodle_sites.plugin_version` and re-probed before **every** sync, because a site can
     upgrade overnight.
  4. If the probe shows a new number with no matching checkout, the sync is not offered: "Your Moodle now has gitsync
     2026xxxx00. We support up to 2026090200. We have been notified." An alert reaches Michele.
  - The probe is a read call and has no side effects.
- **Per-run directory** (tmpfs, `0700`, deleted in `finally:`):

  ```
  /run/sync/<run_id>/
    gitsync/            # copy of /opt/gitsync/<ver>/ (a few MB): cli/, classes/, vendor/
      cli/config.php    # written for this run only (0600): §5.3
    repo/               # a real clone, not a worktree (G13): §8.1
  ```
  - The child process is started with `cwd=…/gitsync/cli` (G7).
  - Its environment starts empty, plus `PATH`, `LANG`, `HOME=/run/sync/<run_id>/home` and the proxy variables (§6).
  - It gets an overall timeout (REC 15 min, configurable) and a **no-output timeout** (REC 120 s), because the CLI has
    no curl timeout (G10).
  - It runs in its own process group, which is killed on Stop or on a timeout.
  - `ulimit`s on memory and file size apply.
- **Concurrency 1 per worker container.** The worker claims rows with `SELECT … FOR UPDATE SKIP LOCKED`, like the
  runners (`tech_plan.md` §2.3), and heartbeats a lease.
- **Network:** the worker container sits on a Docker network whose only way out is the egress proxy (§6). It has no
  route to Postgres's admin port, to the STACK-API or to the runners. It reaches Postgres through the normal app
  role.

### 2.3 What changes in the tech plan's box diagram (`tech_plan.md:53-101`)

- Add the box "Sync worker(s), PHP gitsync CLI ×N versions, one sync at a time", with the arrows Postgres ↔ sync worker
  (claims and results), sync worker → repo host (git over HTTPS with the user's token, same `run_git` environment as
  `tech_plan.md` §4.4), and sync worker → **egress proxy** → teachers' Moodle sites (HTTPS, `/webservice/rest/server.php`
  and `/webservice/upload.php`).
- The web/API process also calls Moodle, read-only, through the same proxy: the version probe, "Test connection", and
  the `get_question_list` call behind the "to Moodle" preview.
- **Delete** the line "Never: any call to a user's Moodle (export is a download + a link to their import page)"
  (`tech_plan.md:100`). Replace it with: "Calls to a user's Moodle only through the egress proxy, only to that user's
  sites, only the gitsync functions (§5.4). The download + import-page route stays as the fallback."
- §1.2 table, new rows:

  | From → to | Over | Carries |
  |---|---|---|
  | Sync worker → Moodle | HTTPS POST via the egress proxy | token in the body, question XML both ways |
  | Web/API → Moodle | HTTPS POST via the egress proxy | read-only list and probe calls |

---

## 3. A sync, step by step

### 3.1 The flow the teacher sees (backed by these calls)

| Step | Teacher sees | Server does |
|---|---|---|
| 1. Pick bank | the bank (by name) | — |
| 2. Pick Moodle place | site ▸ course ▸ (Moodle 5) question bank. On a bank with an existing link this is pre-filled. | **There is no gitsync function that lists courses or banks** (`research_gitsync.md` §1). REC v1: the teacher pastes the course or question-bank URL from their browser. We parse `id=`/`cmid=` and confirm with `get_question_list(contextonly=1)`, which returns course, module and category names (`get_question_list.php:66-80, 225-237`). Listing courses needs core functions added to the service, which widens the token (§5.2); not in v1. |
| 3. Direction | "Send the bank's questions to Moodle" / "Bring Moodle's changes into the bank" | — |
| 4. Preview | §4. Per question: new, new version, unchanged, **changed in Moodle (conflict)**, removed from the bank, only in Moodle. The exact target (site, course, bank, category) is shown in words. | Builds `sync_runs` (state `awaiting_confirm`) + `sync_items`. Stores `base_commit` (the `main` SHA) and `preview_hash`. |
| 5. Confirm | one button; the warning in 3.4 | `confirmed_at`. The run is queued only if `main` still equals `base_commit` and the site's version is unchanged; otherwise "Something changed, here is the new preview". |
| 6. Run | progress per question (from parsed CLI output); **Stop** always visible | The worker claims the run (§3.2). |
| 7. Result | per question: old → new Moodle version, link to `…/question/bank/history/history.php?entryid=<qbe>` (memory: Trieste re-import procedure); what did not happen and why | `sync_items.outcome`; the bookkeeping commit (§8.2) |
| 8. Deletions (separate) | "3 questions are in Moodle but no longer in the bank. Tick the ones to delete in Moodle." The default is none ticked. Questions used in quizzes are hidden, not deleted (gitsync docs). | A separate `sync_runs` row, `direction='delete_in_moodle'`, with its own preview and confirmation (§3.3). |

### 3.2 The run, per direction

**To Moodle** (`importrepotomoodle.php`):
1. Take the bank lock (§7).
2. Fetch `main`. If it is not `base_commit`, abort to a new preview.
3. Make or refresh the link's **sync clone**: a full clone of `main` (G13, G15 need history), kept per link as a
   cache (§8.1).
4. Restore a saved `*_manifest_update.tmp` if the last run left one (G17).
5. Write `config.php`, run the script with `-f <manifest path>` and **no `-t`** (G8).
6. Drive the prompts (§3.3).
7. On exit:
   - parse the output into `sync_items` outcomes;
   - re-read the manifest: every planned item must now have `moodlecommit == currentcommit` and an `importedversion`;
   - if a `.tmp` file still exists, the run is **failed with recovery pending**: store the file in
     `sync_runs.recovery_blob`, and mark the link `needs_recovery`.
8. Commit and push the bookkeeping (§8.2).

**From Moodle** (`exportrepofrommoodle.php`):
1. The same lock and clone.
2. Run the script (it only reads Moodle: G16).
3. The changed files form the diff.
4. Check the exported files with the import-safe checker (`bank_tools/check_import_safe.py` logic). A compact file
   cannot come from a full Moodle export (`usefragments=false` is forced in our `config.php`). If one appears anyway,
   stop and report; do not "fix" it, because changing a file right after export makes the next import create a
   no-change version.
5. Flag questions whose penalty is not 0. They are shown, never changed (the house rule applies to what *we* write).
6. Land the result as a **review** (PR) or as a commit to `main`: decision 47. REC a review, except a first export into
   an empty bank.

**First link** (`createrepo.php`) and **migration**: §11.

**Delete in Moodle** (`deletefrommoodle.php`): only the teacher-ticked qbe ids, answered `y` one by one (§3.3).

### 3.3 Answering the prompts: the prompt driver

- Run the child under a **pseudo-terminal** (`pty` on Linux) and read its output line by line. Write **one answer only
  after the matching prompt has been printed**. Never pipe all the answers in up front.
  - Reason: each prompt `fopen`s `php://stdin` anew and `fclose`s it (G1, G2). If several answers sit in a pipe, the
    first read could swallow them all. That PHP buffering detail is UNVERIFIED; answering one at a time works either
    way.
- **What the driver answers.** It holds a small table of the prompts it recognises:

  | Prompt (text match) | Answer |
  |---|---|
  | Context confirmation (G3): "Preparing to update Moodle from your local repository:" … "Abort? y/n" | `n` (continue) **only if** every printed field (Moodle URL, context level, course, module, category, subdirectory, "Creating or expecting XML files", "full question files not fragments") equals what the confirmed preview showed. Otherwise `y` (abort). |
  | "Manifest file is empty…" (G4) | `n` only if the preview said "first sync into an empty Moodle bank" and our own list call returned 0 questions; else `y` |
  | "Delete <path> from Moodle? y/n" / "Delete <category> - <name> from Moodle? y/n" (G2) | `y` only for items in the confirmed deletion list (matched by path, or by category + name and the qbe id printed just before, `import_repo.php:1012-1013`); else `n` |
  | "Manifest file is empty or inaccessible. You probably want to abort." | `y` (abort) |
  | Any other `y/n` prompt, or 120 s of silence | Close input (G1: end of input aborts), kill the group after a grace period, and record "unexpected question from gitsync" + the redacted output for Michele |

- **Success is never read from the exit code** (G6). It is decided from the manifest, the `.tmp` file, `git status`
  and the parsed lines (Moodle error lines such as "Broken JSON returned from Moodle", or `exception` messages).
- **Stop.**
  - Stop kills the process group.
  - An import may have created some Moodle versions already. G17's `.tmp` file records them, and it is saved
    (`recovery_blob`).
  - An export is simply discarded with the throwaway changes in the clone (`git reset --hard && git clean -fdx`; the
    docs advise `git reset` and re-running).
  - The teacher reads: "Stopped. 12 of 30 questions were already sent to Moodle; the next sync finishes the job without
    duplicates."
- **Tests.**
  - Recorded CLI transcripts for every prompt type, replayed against the driver.
  - A fake child that prints an unknown prompt must cause an abort.
  - No PHP or Moodle is needed in the unit suite, which keeps "tests need no Docker".
  - A `slow`-marked integration test against a local Moodle runs separately (§14, spike S1).

### 3.4 One warning the confirm step must carry

A new version in Moodle reaches quizzes whose slot is set to "Always latest". Students who start an attempt after the
sync get the new version. (This is Moodle 4.0+ question-versioning behaviour, from memory: **UNVERIFIED**.) gitsync
gives no way to see which quizzes use a question (no such function, G19). So the confirm button carries a plain line:
"Questions used in a quiz set to 'Always latest' will change for students who start after this. Don't sync during an
exam." Wording is for Michele.

### 3.5 What to propose upstream (gitsync is GPL-3.0, built by the STACK people)

Each of these would delete code on our side:
- a `--non-interactive` mode with explicit `--confirm-context=<hash>` and `--delete-ids=…`;
- non-zero exit codes on abort;
- `--json` progress output;
- `--dry-run` for import;
- reading the token from an environment variable or file instead of argv in child calls (G9).

REC: offer these as PRs (decision 58). Michele's contact with the STACK core team (memory: the thread with the STACK core team) makes
this realistic. Until they ship, the driver above is the adapter, isolated in one module.

---

## 4. Building the preview

### 4.1 To Moodle: from the manifest + git + one read call

Inputs:
- the committed manifest, `M`;
- the sync clone at `base_commit`;
- `get_question_list(contextlevel, instanceid, qcategoryname=<manifest default>, ignorecat=<manifest ignorecat>,
  localversion=<pinned>)` → Moodle's questions `{qbe id, name, category, version}`. Hidden questions are not listed
  (`get_question_list.php:248`).

Classification. It mirrors gitsync's own rules (G15) and `doc/processdetails.md`:

| Item | Rule | Shown as |
|---|---|---|
| File under `top/`, `.xml`, not `gitsync_category.xml`, not matched by `ignorecat`, **no manifest entry** | → `create` | "New in Moodle" (+ "new category X" when its folder has no category in Moodle) |
| Manifest entry, `git log -n 1 -- <file>` ≠ `moodlecommit` | → `new_version` | "Changes: becomes version v+1" |
| …same, but the file's content is byte-identical to the last exported content | still `new_version` (gitsync cannot tell, see `processdetails.md` step 21) | "No real change; gitsync will still save a new version" (the noise after every export, §8.3) |
| Manifest entry, hashes equal | `unchanged` | hidden behind a count |
| Moodle version ∉ {`importedversion`, `exportedversion`} | `conflict` | "Changed in Moodle since the last sync". **The whole sync is not offered** (gitsync would abort, G15); a "Bring Moodle's changes in first" button goes there instead |
| Manifest entry with no file | `delete_candidate` | "Removed from the bank, still in Moodle" (deletion step only) |
| In Moodle, not in the manifest | `moodle_only` | "Only in Moodle" (untouched; brought in by "from Moodle") |
| In the manifest, missing from Moodle | `removed_in_moodle` | "Deleted in Moodle; will be dropped from the link" |

- **Drift check.** After every run, compare the CLI's actual per-question outcomes with the preview. Any difference →
  `sync_runs.error_category='preview_mismatch'`, an alert, and the transcript saved as a test fixture. This is the
  safety net for re-implementing gitsync's rules. Retire it when `--dry-run` exists upstream.
- Cost: one list call (all questions in one reply) + one `git log` per file. ESTIMATE under 5 s for 1,000 questions,
  apart from Moodle's own latency.

### 4.2 From Moodle: the real export, into a throwaway clone

Export only reads Moodle (G16). So the "preview" is the real run in the link's sync clone, with nothing committed:
`git diff --stat` + a per-question diff, shown in Moodle-like field terms (the editor's fields view) rather than raw
XML where possible. "Apply" then commits (decision 47) from that same tree. If `main` moved in between, the run is
redone.

One side effect: each export logs a `questions_exported` event in Moodle under the token's user
(`export_question.php:130-134`). That is harmless, and shows up in the site's logs.

---

## 5. The Moodle token

### 5.1 Storage (same as API keys, `tech_plan.md` §5.2)

- Table `moodle_tokens` (§9), envelope encryption:
  - a fresh 32-byte data key per token, AES-256-GCM;
  - associated data `user|site|row|"moodle_token"|schema`, so a ciphertext copied to another row won't decrypt;
  - the data key wrapped by the key-encryption key behind `KeyWrapper`.
- Write-only route `PUT /api/moodle-sites/{site_id}/token` (body only). `GET` returns
  `{last4, status, last_tested_at, valid_until_told}`. Request-body logging off on that route. Re-login before adding
  one (as for keys).
- Decrypted only inside the sync worker for one run, or inside the web process for one read call. It is held in the
  `Secret` wrapper (`tech_plan.md` §5.3) and dropped after use.
- **Re-wrap and revocation:** the same jobs as API keys. "Remove token" deletes the row and cancels queued syncs. It
  cannot revoke the token in Moodle (no function for that, G19), so the page says: "Also delete it in Moodle: Site
  administration ▸ Server ▸ Web services ▸ Manage tokens (your administrator can)."
- **Breach playbook addition.** A leaked token store means attackers could import or delete questions in schools'
  Moodles (`RISK_DATALOSS`, `db/access.php`). Incident steps:
  1. wipe `moodle_tokens`;
  2. e-mail each site's contact (the teacher) with the token's last 4 characters and the revoke path above;
  3. the IP restriction (§5.2) limits the damage if the attacker is not on our egress IP.

### 5.2 Scope: what to ask the Moodle admin for

gitsync's own setup (`doc/webservicesetup.md`, `cli/webservicesetup.php:45-71`):
- user `ws-gitsync-user`;
- role `ws-gitsync-role` at **system** level with `webservice/rest:use` and the four `qbank/gitsync:*` capabilities;
- the `qbank_gitsync_ws` service enabled with file upload;
- the user authorised on the service;
- a token;
- the user given Manager "on the courses it should reach, or site-wide".

The docs warn that the token is "like a manager password", and advise limited-lifespan and IP-restricted tokens.

**REC: the token belongs to the teacher's own Moodle account, not a shared `ws-gitsync-user`** (decision 49):
- The admin gives that teacher's account the gitsync role at system level, authorises it on the service, and issues
  a token with **IP restriction = our egress IP** and **valid until ≤ 12 months**. (Both fields are in Moodle's token
  form, from memory: UNVERIFIED for 4.1-5.2.)
- **Why:** every web function also checks the user's own rights in the context (`validate_context` +
  `require_capability`, e.g. `export_question.php:111-120`; the import also calls
  `question_require_capability_on(…, 'edit')`, per research). So the token then reaches exactly the courses where
  that teacher can edit questions. Memory says the same ("a token on the user's own account with the gitsync role at
  system level reaches exactly the courses that user can edit"). Confirm on the test Moodle (spike S1).
- A shared Manager-level account would reach the whole site, and one leak would expose every course.
- What we give admins: a one-page "For your Moodle administrator" text (plain words, pre-filled with our egress IP,
  the two plugins and their versions, the role, the service, "don't add other functions to this service").
  Some sites' IT will decline the plugin, so **expect refusals**. The fallback route (§0) is
  first-class, not hidden.
- **We cannot see whose token it is.** `core_webservice_get_site_info` is not in the gitsync service (G19), so the app
  cannot show "this token belongs to Mario Rossi". It shows what `contextonly=1` returns (course and bank names) and
  asks the teacher to check them.

### 5.3 Never in the browser, never in logs

- **Into the CLI only via `config.php`**: a 0600 file on tmpfs inside the per-run directory (§2.2), containing
  `$moodleinstances = [nick => url]`, `$token = [nick => token]`, `$usegit = true`, `$useyaml = false`,
  `$usefragments = false`, `$usecontinue = false`, `$manifestpath = null`, `$ignorecat = null`. The file is deleted
  in `finally:`. **Never `-t`** (G8).
- **Child processes (G9)** do get the token in argv, inside the sandbox. That is acceptable because the worker runs one
  sync at a time, `/proc` is not readable across containers, and v1 does no quiz flows (decision 52). Upstream fix:
  §3.5.
- **Output scrubbing.** Before storing or showing anything, replace the exact token string (we know it) and any
  32-hex-character run with `…<last4>`. Store only a bounded, redacted copy (`sync_runs.cli_output_redacted`, REC
  ≤ 256 KB), shown under "Technical details".
- **Python client:**
  - the token in the POST body, never the URL (Moodle's REST server accepts POST; gitsync does the same, G10). So the
    token never lands in proxy or web-server access logs, which record URLs;
  - `httpx` event hooks with the request body off;
  - Sentry `before_send` gets the token regex too (`tech_plan.md` §5.3 item 4).
- **Regression test** in the same change: a fake token `0123…cdef` never appears in events, `sync_runs`, logs or a
  Sentry payload, even when the fake CLI echoes it.

### 5.4 Our client calls only three functions

An allow-list in code: `get_question_list` (probe, context, preview) and, inside the CLI, whatever the CLI calls. The
only functions our *own* code may call are `get_question_list`, `export_question` (per-question diffs, optional) and
nothing that writes. Writes happen only through the CLI, after a confirmed preview.

---

## 6. Network egress: SSRF and DNS rebinding

A teacher typing a Moodle URL turns our server into something that connects to addresses chosen by users. The rules:

1. **URL canonicalisation when a site is added:**
   - `https` only (http only in local dev, behind a flag);
   - no user-info, no fragment, no query; path kept (Moodle can live under `/moodle`);
   - trailing slash removed (gitsync's config wants none; the manifest records `moodleurl`, and import aborts when the
     URL differs: `import_repo.php:404`);
   - IDN to punycode;
   - port 443 only in v1 (decision 59).
   - The canonical URL is what goes into `config.php` and the manifest, byte for byte.
2. **Per-user allow-list:** a sync or read call may go only to the host of a `moodle_sites` row the requesting user
   can use, and only to `/webservice/rest/server.php` and `/webservice/upload.php` under its path.
3. **Address policy, enforced at connect time by an egress proxy.** All Moodle traffic from the web process and the
   sync worker goes through an HTTP CONNECT proxy that resolves the name itself and refuses:
   - 0.0.0.0/8, 10/8, 100.64/10, 127/8, 169.254/16 (cloud metadata), 172.16/12, 192.0.0/24, 192.168/16, 198.18/15,
     224/4 and above;
   - `::/128`, `::1`, `fc00::/7`, `fe80::/10`, `ff00::/8`, and IPv4-mapped forms of all of the above;
   - plus our own VMs' public addresses.

   Because the check happens on the address actually connected to, **DNS rebinding cannot slip past it**: a check in
   Python followed by PHP's own resolution would leave that gap. Candidate: Stripe's **Smokescreen**, open-source,
   built for this (licence and current maintenance UNVERIFIED), or a 50-line CONNECT proxy of our own. PHP's libcurl
   honours `https_proxy` from the environment (standard libcurl behaviour, to confirm with this PHP build in S1).
   `httpx` gets `proxy=`. The worker's Docker network has **no other route out**, so a library that ignores the proxy
   variable fails closed.
4. **No redirects.** gitsync's curl does not follow them (G10). Our `httpx` client sets `follow_redirects=False`.
5. **Timeouts and caps:**
   - connect 10 s, read 60 s on our client;
   - the CLI's no-output and overall limits (§2.2);
   - responses capped (REC 50 MB per response at the proxy) against a hostile server.
6. **"Test connection" is rate-limited** (REC 10 per user per hour) and its errors are uniform ("Could not reach a
   Moodle with gitsync at this address"), so the feature can't be used to scan ports.
7. **A hostile Moodle** is assumed possible. A teacher can point at any server.
   - Returned XML is parsed with entity resolution off (the same parser rules as the bank; whether
     `make_import_safe()`'s parser disables external entities is UNVERIFIED and must be checked).
   - File names are sanitised by gitsync (G18), and we re-check that every written path stays under the sync root.
   - Exported content reaches the preview only through the sandbox origin (`tech_plan.md` §8.2).
8. **One fixed egress IP** for all Moodle traffic, published on the admin page, so admins can IP-restrict tokens
   (§5.2). On Hetzner or Scaleway that means the proxy runs on a host with a stable public IPv4 (ESTIMATE about €1-4 a
   month for a floating IP; price UNVERIFIED). Decision 50.

The same proxy later serves the "user-typed OpenAI-compatible URL" (`tech_plan.md` §5.2, decision 11), so this work is
not wasted.

---

## 7. Locking: one sync at a time, never during a run on the same bank

| Rule | Mechanism |
|---|---|
| One active sync per bank link | Partial unique index on `sync_runs(bank_link_id) WHERE state IN ('awaiting_confirm','queued','running')`. A second "Sync" click attaches to the existing one. |
| One active sync per **bank** (two links of one bank write the same `main`) | A `bank_locks` row `(bank_id PK, holder_kind 'sync', holder_id, heartbeat_at)`, taken at claim, heartbeated, and released in `finally:`. The sweeper frees it after the heartbeat has been stale for 2 minutes. |
| No sync while a sitting may write the bank | At confirm and again at claim: refuse if any `worktree_leases` row for that bank has a live heartbeat. "*Ana* is working on *U07.03* in this bank. Sync when she is done, or ask her to stop." (Team banks: within the workspace; we can't see outside our app.) |
| No sitting starts on a bank while it syncs | `RunHost.start` checks `bank_locks`. The sitting waits with "Waiting for the Moodle sync to finish (about a minute)". It is not refused, because sittings are long and syncs are short. Merges to `main` (`merge_pr`, `question_bank.py:2020`) take the same lock. |
| One Moodle place linked to one bank | Unique index on active `bank_links(moodle_site_id, context_level, instance_id, category_path)`. A second bank trying to link the same place: "Already linked to bank *X*". (Links made *outside* our app, e.g. a teacher's own CLI, can't be seen. §8.4 covers what happens then.) |
| Preview staleness | Confirm is refused if `main` ≠ `base_commit` or the plugin version changed (§3.1 step 5). |

Strictness ("no sync while *any* sitting holds that bank") is decision 53. It is the conservative reading of Michele's
"never during a run that writes the same bank". A narrower lock (only around the merge-to-`main` moment) is possible
later.

---

## 8. The manifest in the bank

### 8.1 Where things live

- **v1: one sync root per bank** = the repo root: `top/`, the manifest(s), `.gitignore`. This is today's gitsync layout
  (`question_bank.py:286-289`, `root_folder="top"`). Several roots per repo (Moodle 5 courses with several question
  banks, whole-course repos) come later through the layout interface's `sync_roots()` (§10). Decision 54.
- **The sync clone** is a full, real clone per link: `<WORKSPACE_ROOT>/u/<user12>/b/<bank12>/sync/<link12>/repo`. It is
  a cache, like every folder (`tech_plan.md` §6.1), except that a pending `.tmp` is also kept in the database. It is
  separate from the editing clone and its worktrees, so a sync never touches anybody's draft.
- **Manifest file name:** `<nickname>_<contextlevel>_<contextname>_question_manifest.json`, where the nickname is
  lowercased and sanitised (`cli_helper.php:439-470`). **The nickname belongs to the link, not the user**, and is fixed
  at link time (e.g. `moodle-units-it`). Every team member's sync then reads and writes the same committed manifest.
  gitsync's docs require "Users sharing a manifest file should use the same instance nickname" (`config_sample.txt:25-28`).

### 8.2 `.gitignore` and the bookkeeping commit

- We write the sync root's `.gitignore` ourselves **before** gitsync can write its own (G14 writes only if none
  exists):

  ```
  *_manifest_update.tmp
  manifest_backups/
  ```
  - Manifests are *not* ignored, so they can be committed.
  - **`manifest_backups/` must be ignored**: G14 drops a dated copy there on every run, and G12's `git add .` +
    `diff-index` would then see it as a change and abort the *next* sync. (Reasoned from the code; confirm in S1.)
- After a successful import, the manifest has changed (G15 updates `currentcommit`, `moodlecommit`,
  `importedversion`). The worker commits **only the manifest file(s)** with the message "Moodle sync: record versions
  (sync <id>)" and pushes to `main`, as the teacher (user token), co-authored by the app.
  - This is a push to `main` without a review. The tech plan excluded such tools from hosted v1
    (`tech_plan.md` §4.6, decision 9).
  - It is allowed here only because (a) the teacher pressed Sync, (b) the commit touches only manifest paths, which the
    worker asserts before pushing, and (c) leaving it uncommitted would break the next sync (G12).
  - Decision 48. If `main` moved during the sync, the worker rebases its one-file commit. If that conflicts, which
    can't happen unless someone else edited the manifest, it stops and alerts.
- **History must never be rewritten on `main`.** `moodlecommit` holds commit hashes. A force-push or a rebase of `main`
  would make every file look changed, and the next sync would create a new version of every question. REC: turn on
  branch protection against force-pushes when a bank is linked (GitHub REST; Forgejo has the same idea; exact API
  UNVERIFIED for Forgejo). Squash-merging PRs is fine: it creates new commits and rewrites nothing.

### 8.3 Known noise, stated plainly

- After a "from Moodle" export, the next "to Moodle" sync re-imports the exported files as new versions with the same
  content. That is gitsync's documented behaviour (`processdetails.md` step 21). The preview labels them "no real
  change" (§4.1).
- The **first** export may rewrite every file into Moodle's own formatting (CDATA, field order, whitespace), which
  makes a large, mostly cosmetic diff. Whether STACK's XML export differs from our writer's output is UNVERIFIED;
  measure it in S1. If it does, the first export is a separate "formatting only" review.

### 8.4 When someone also runs the CLI by hand

- With the committed manifest and the same nickname, their runs and ours interleave safely, as long as each run
  commits the manifest.
- With gitsync's default `.gitignore` on their side, the manifest stays local. Moodle's versions then move ahead of the
  committed manifest, and our next "to Moodle" preview shows **conflicts**: the safe outcome, never duplicates.
- Our help page says: "If you also use gitsync yourself, commit the manifest."

### 8.5 Public banks

A committed manifest exposes:
- the Moodle URL;
- course and question-bank names;
- question bank entry ids.

This is not student data, but it is institutional detail. On a public repo the link step warns: "This bank is public.
Linking it will publish your Moodle address and course name in the bank." Decision 57.

---

## 9. Data model additions (to `tech_plan.md` §3)

```
moodle_sites   (id, workspace_id → workspaces, base_url (canonical, §6.1), host, display_name,
                nickname (gitsync instance key, fixed), plugin_version int NULL, plugin_version_checked_at,
                importasversion_version int NULL  -- UNVERIFIED that it can be read; no gitsync function returns it
                status 'unverified'|'ok'|'unreachable'|'version_unsupported'|'blocked',
                created_by_user_id, UNIQUE(workspace_id, base_url))
moodle_tokens  (id, user_id → users, moodle_site_id → moodle_sites,
                ciphertext, nonce, wrapped_dek, kek_id, kek_version, last4, fingerprint,
                valid_until_told date NULL, ip_restricted_told bool NULL,     -- what the teacher says; we can't read it
                status 'untested'|'ok'|'invalid'|'forbidden'|'version_mismatch'|'revoked', last_tested_at,
                UNIQUE(user_id, moodle_site_id))
bank_links     (id, bank_id → banks, moodle_site_id → moodle_sites,
                sync_root_path text DEFAULT '' (repo-relative dir holding top/), manifest_path text,
                context_level 'system'|'coursecategory'|'course'|'module', instance_id bigint,
                category_path text DEFAULT 'top', ignorecat text NULL,
                context_label jsonb (course/module/category names from contextonly=1, refreshed each sync),
                gitsync_version_pinned int, status 'active'|'paused'|'needs_recovery'|'broken'|'archived',
                created_by_user_id,
                UNIQUE(bank_id, sync_root_path, moodle_site_id),
                partial UNIQUE(moodle_site_id, context_level, instance_id, category_path) WHERE status <> 'archived')
sync_runs      (id, bank_link_id → bank_links, user_id, direction 'to_moodle'|'from_moodle'|'delete_in_moodle'
                |'first_link'|'migrate', state 'previewing'|'awaiting_confirm'|'queued'|'running'|'succeeded'
                |'failed'|'stopped'|'needs_recovery'|'superseded',
                base_commit text, preview jsonb, preview_hash text, confirmed_at NULL, gitsync_version int,
                worker_id NULL, lease_expires_at NULL, started_at, finished_at,
                result_commit NULL, review_ref NULL (PR/review id via RepoHost),
                recovery_blob bytea NULL (encrypted; the *_manifest_update.tmp), cli_output_redacted text NULL,
                error_category NULL, error_text NULL)
                partial UNIQUE(bank_link_id) WHERE state IN ('awaiting_confirm','queued','running')
sync_items     (sync_run_id → sync_runs, item_key text, repo_path NULL, qbe_id bigint NULL, display_name,
                category_path, planned_action 'create'|'new_version'|'unchanged'|'conflict'|'delete_candidate'
                |'moodle_only'|'removed_in_moodle'|'export_new'|'export_update'|'delete',
                selected bool DEFAULT false (deletions only), moodle_version_before NULL, moodle_version_after NULL,
                outcome 'done'|'skipped'|'failed'|'not_run' NULL, message NULL, PK(sync_run_id, item_key))
bank_locks     (bank_id PK → banks, holder_kind 'sync'|'merge', holder_id, heartbeat_at)
```

Changes to existing tables:
- **`banks.layout`** (`tech_plan.md:259`) changes from an enum to `layout_kind text` + `layout_detected jsonb` (evidence
  from `detect()`, §10.3) + `layout_confirmed_by/at`, so a third layout needs no migration.
- **`audit_log`** gains the actions `moodle_site_added`, `moodle_token_set/removed`, `bank_linked/unlinked`,
  `sync_confirmed`, `delete_in_moodle_confirmed` (with the qbe ids).
- **`usage_event`**: each sync gets one row (`kind='moodle_sync'`, item counts, seconds), so it can be rate-limited or
  priced later. Not charged now.
- **Erasure:** deleting an account deletes its `moodle_tokens` and the sync clones. `sync_runs` and `sync_items` are
  kept as the bank's history only if the workspace survives, otherwise deleted. The manifests live in the teacher's
  repo, not ours.

Encryption of `recovery_blob`: same envelope scheme. The file holds qbe ids, versions and paths. It is not secret, but
it is the teacher's content.

---

## 10. The layout interface the web app uses exclusively

### 10.1 What exists (Fact)

- **`question_banks.py`.** `_KNOWN_BANK_LAYOUTS = {"native", "gitsync"}` (`:47`). `BankInfo(name, path, layout)`
  (`:52-56`). Unknown tags are refused at read time (`:105-112`). `resolve_bank()` (`:116`).
- **`question_bank.py`.**
  - The frozen `BankLayout(root_folder, supports_folder_per_question, excluded_filenames, managed_externally)`
    (`:239-279`), its two instances (`:282-290`), and `_layout_for()` (`:293-307`).
  - `verify_bank_layout()` (`:310-327`), **called from nowhere** (its own docstring says so; the 2026-09-15 log lists it as open).
  - Path rules spread over the module: `root_folder` concatenations at `:742, 784, 834, 853, 884, 1129, 1189, 1252,
    1282, 1776, 1981`; companion paths in `_logs_path_for/_description_path_for/_fields_path_for` (`:482-536`);
    nesting in `_nest_new_question_path` (`:372`) and the reserve step (`:1635-1643`); the delete refusal
    (`:2231-2290`).
- **`planned_authoring.py:326-331`** refuses a leading `questions/` whatever the layout. On a gitsync bank a leading
  `top/` is not caught there, although `_validate_relative_path` strips it later (`question_bank.py:141-146`). Low
  severity, but it is exactly the "assumes native" drift the 2026-09-15 log warned about.
- **`list_question_versions`** runs `git log -- <path>` without `--follow` (`question_bank.py:1262`). A migrated
  question (§11) would lose its visible history in the Version dropdown.

### 10.2 The interface

```python
class BankLayoutDriver(Protocol):
    kind: str                                   # "native", "gitsync", later anything
    caps: LayoutCaps                            # see below

    # discovery
    @classmethod
    def detect(cls, tree: RepoTree) -> Detection          # evidence + confidence; never decides alone
    def verify(self, tree) -> list[Problem]               # replaces verify_bank_layout(); run at every bank open
    def sync_roots(self, tree) -> list[SyncRoot]          # dir, manifests found, Moodle site/context read from them

    # browsing (what the UI shows: categories and names, never paths)
    def categories(self, tree, root: SyncRoot | None = None) -> CategoryNode   # display names, Moodle path
    def list_questions(self, tree, category: CategoryRef | None = None) -> list[QuestionRef]

    # content
    def read(self, tree, ref: QuestionRef) -> str                          # XML
    def write(self, wt: Worktree, ref: QuestionRef, xml: str) -> None      # make_import_safe() inside, always
    def place_new(self, tree, category: CategoryRef, name: str) -> QuestionRef   # layout picks the path
    def rename(self, wt, ref, new_name: str) -> RenameResult               # gitsync: <name> only, path stays
    def move(self, wt, ref, category: CategoryRef) -> MoveResult           # gitsync: refused or "new Moodle question"
    def delete(self, wt, ref) -> DeleteResult                              # gitsync: "removed; Moodle at next sync"
    def companions(self, ref) -> CompanionPaths                            # log, description, plan, fields
    def history_paths(self, tree, ref) -> list[str]                        # for git log --follow / past paths

class LayoutCaps:
    path_is_identity: bool          # gitsync True: a new path = a new Moodle question
    folder_per_question: bool       # native True
    housekeeping_files: frozenset   # {"gitsync_category.xml"}, manifests, .gitignore
    has_moodle_ids: bool            # a manifest maps refs to qbe ids
    delete_means: Literal["delete", "orphan_until_sync"]
    max_name_len: int | None        # gitsync 230 (G18)

@dataclass(frozen=True)
class QuestionRef:
    ref_id: str              # opaque, stable: hash(bank_id, root, path); the only id the browser ever gets
    display_name: str        # from the XML <name>, not the file name
    category: CategoryRef    # Moodle-style path, e.g. ("top", "U04 - Sottospazi")
    idnumber: str | None     # from the XML; the cross-layout identity used by the migration
    moodle_qbe_id: int | None
    _path: str               # server-only; never serialised to the browser
```

Rules:
- **The web app's API speaks `ref_id` and category paths only.** `GET /api/banks/{id}/categories`,
  `GET /api/banks/{id}/questions?category=…`. This follows the tech plan's rule that no path is ever accepted from the
  browser (§6.3). If the layout changes, users still see the same tree.
- **Categories:**
  - gitsync: display names come from each folder's `gitsync_category.xml` (the real Moodle path, e.g.
    `top/cat 2/subcat 2_1`, per research), not from the sanitised folder names.
  - native: the folder names under `questions/`, de-slugged (the native layout has no category file; a
    `categories.json` could be added later).
  - Moodle 5 with several sync roots: one top-level node per root, named after the question bank (`context_label`).
- **Companion files move to a sidecar** outside `top/`: `.stack-agents/<path under root without .xml>/{log,description,plan}.md`.
  - gitsync reads only `.xml`/`.yml` under the chosen directory (`import_repo.php` ~l.779), so any `.xml` we put in
    `top/` would be imported as a question. The sidecar removes that trap for good and tidies the Moodle-mirrored
    tree.
  - This answers TODO.md:49 (decision 56).
  - Native keeps today's in-folder companions until it is migrated or a bank opts in.

### 10.3 How today's `BankLayout` grows into it

Each step leaves the terminal pipeline and Streamlit working; each is a separate change with its tests (CLAUDE.md).

1. **New module `agents/bank_layout.py`** (S-M):
   - `BankLayoutDriver`, plus `NativeDriver` and `GitsyncDriver`, each wrapping the existing `BankLayout` dataclass
     (kept as their `rules`) and today's helpers, so behaviour is unchanged;
   - `driver_for(bank_info)` replaces `_layout_for()`;
   - `question_banks.BankInfo` keeps its `layout` string.
2. **Route the 11 `root_folder` concatenations and the three companion-path helpers through the driver** (M). This is
   the "forgetful call site" risk from 2026-09-15. Add a test that greps `agents/` and `ui/` for literal `"questions/"`
   and `"top/"` outside `bank_layout.py`, so drift fails the suite. `planned_authoring._validate_save_path` asks the
   driver for its root name.
3. **Call `verify()` once per bank open** (S): in `resolve_bank()`'s callers, the dev UI's bank pick, and the web API's
   bank open. That closes the 2026-09-15 open item.
4. **`detect()`** (S): a bank whose tag says native but which has `top/` + `gitsync_category.xml` (or a manifest) is
   reported, never silently re-tagged. The UI already plans "detect, then confirm" (`ui_synthesis.md:443-445`).
5. **Web-app-only methods** (M): `categories`, `list_questions` returning `QuestionRef`, `place_new`, `rename` (name
   only on gitsync), `delete` with `orphan_until_sync`, and `history_paths` + `git log --follow` in
   `list_question_versions`.
6. **Relax the delete refusal** (S, decision 55): on a linked gitsync bank, "Remove from bank" is allowed; the
   question becomes a `delete_candidate` at the next sync (§4.1). Renames stay name-only; moves stay refused (or an
   explicit "this creates a new Moodle question"). The Concierge admin `delete_repo_file` stays as it is
   (`question_bank.py:2252-2290`) until the admin tools are reconsidered (`tech_plan.md` §4.6).
7. **Sidecar companions** (M, after decision 56): a driver switch plus a one-off mover with `git mv`.

---

## 11. Migration tool: native → gitsync shape (and the other first-link cases)

### 11.1 The cases the link wizard detects

| Bank | Moodle place (from `get_question_list`) | Path |
|---|---|---|
| gitsync-shaped **with** a committed manifest for this site+context | anything | Link directly: read the context from the manifest, check it matches the chosen place, done |
| gitsync-shaped, **no** manifest (someone's local, gitignored one) | has questions | **Never import** (every file would become a NEW question, duplicating all of them). Export from Moodle into a fresh sync root (`createrepo`), then reconcile as in case C |
| any | **empty** | First import. The preview lists every question as "New in Moodle"; G4's prompt is answered "continue" only here |
| empty bank | has questions | `createrepo` → the bank's first content (one commit, or a review: decision 47) |
| **native**, questions **not** in Moodle | empty | Case B |
| **native**, questions **already in Moodle** (manual imports) | has questions | Case C |

### 11.2 Case B: move only

Produces a review (PR) named "Prepare this bank for Moodle sync", made because the teacher pressed the button, which
counts as asking:
1. `git mv questions/<cat…>/<name>/<name>.xml top/<Cat…>/<Name>.xml`. Folder and file names follow gitsync's rule
   (G18): sanitised from the category display name and the XML `<name>`, `_1` on a collision.
2. Write a `gitsync_category.xml` in each new folder, as a Moodle-XML category question holding the real path. Whether
   gitsync's import creates missing ones itself is UNVERIFIED, so we write them in the format gitsync exports (copy
   one from S1's test export).
3. Companions → the sidecar (§10.2). `make_import_safe()` on every moved XML (it already is safe; this is a check).
4. Re-tag the bank `gitsync` only when the review is merged.

Then the first sync to Moodle is a normal import into an empty place.

### 11.3 Case C: already in Moodle. Export first, then merge the bank's newer content in. Never re-import.

The Trieste lesson (memory `project_trieste_manual_reimport.md`): a manual re-import always made a new question, and
Moodle was sometimes the newer side.

0. **Pre-check: duplicates in Moodle.**
   - List the Moodle place. If two Moodle questions share an `idnumber`, or a name in the same category, **stop** with
     the list: "Moodle has these twice. Delete or hide the extra copies in Moodle, then try again."
   - The tool never deletes in Moodle during migration.
   - Memory: the LA category must be de-duplicated first.
1. **`createrepo`** from the chosen Moodle place into a fresh branch's sync root.
   - It is read-only on Moodle (G16), and commits "Initial Commit" itself (`cli_helper.php:666-685`).
   - That gives `top/…` + manifest with every Moodle question's qbe id.
2. **Match** each bank question to a Moodle question:
   - by `idnumber` first;
   - then by exact `<name>` within the matching category;
   - then a content-similarity suggestion that the **teacher confirms**.
   - Unmatched on either side are listed.
3. **For each matched pair, show which side is newer.** Compare the bank's last commit date with Moodle's version
   number, and show a field-level diff. Defaults:
   - identical → nothing to do;
   - bank changed after the last known import → "Keep the bank's";
   - otherwise ask.

   The teacher picks per question, or "Keep the bank's for all".
4. **"Keep the bank's" = copy the bank XML's content into the exported path** (the path is the identity; G15).
   `make_import_safe()`, commit. The next "to Moodle" sync then makes a **new version** of the same Moodle question,
   with quizzes kept and the idnumber kept.
5. **Bank-only questions:** placed under `top/<Category>/` → "New in Moodle" at the next sync, shown in its preview.
   **Moodle-only questions:** already in the export.
6. Companions → sidecar; history preserved with `git mv` where a bank file maps to an exported path (otherwise the old
   path is listed in `history_paths`).
7. The result is one review (PR) for the teacher to read. Merge → re-tag → the first "to Moodle" preview should show
   exactly the "Keep the bank's" items as new versions and nothing else. Anything else is a bug: stop.

**Size and risk.** The tool is about matching and showing diffs; the CLI does the Moodle work. M-L (§14). It is also
the answer to "the banks' structure will very likely change": the same export-then-merge shape works for any future
layout.

---

## 12. Privacy re-check now that the server talks to Moodle

### 12.1 Does gitsync move student data? No (verified from the plugin's web-service code)

- **The service holds six functions** (G19). Each is limited to question-bank and quiz-layout tables. These are all the
  tables named in `lib.php` and `classes/external/*.php`:
  `context`, `course`, `course_modules`, `modules`, `qbank`, `question`, `question_bank_entries`,
  `question_categories`, `question_references`, `question_versions`, `quiz`, `quiz_slots`, plus the record calls on
  `quiz_sections` and `quiz_feedback` (`export_quiz_data.php:128-157`).
- **No attempt, grade, user, enrolment or log table is read** (searched for `attempt`, `user`, `grade`, `email`,
  `get_records`, `SELECT` across `classes/external/*.php` and `lib.php`, 2026-10-03).
- What leaves Moodle:
  - **question XML** from Moodle's own `qformat_xml` exporter (`export_question.php:113-128`). Whether the core
    exporter includes author or `createdby` fields is UNVERIFIED (from memory it does not);
  - **ids, names, categories and versions** (`get_question_list.php:83-97, 245-258`);
  - **course and module names** (`contextinfo`);
  - for quizzes, the **intro, the max grade of the quiz itself, sections, slots and overall-feedback bands**
    (`export_quiz_data.php:128-157`). `grade` is the quiz's maximum mark, not a student's grade.
- `import_question` uses `$USER` only for the token user's own file draft area (`import_question.php:62, 118`).
- Moodle itself records a `questions_exported` event under the token's user (`export_question.php:130-134`). That is
  on their side.
- **Conditions under which this stays true:**
  1. our code calls only the gitsync functions (§5.4);
  2. we tell admins **not** to add other functions to the service. A custom service with, say,
     `core_enrol_get_enrolled_users` would let the same token read rosters. We would never call it, but the token would
     then be more powerful;
  3. no quiz-*results* features (checklist STU-4/STU-7).

  Whether a Moodle token can call only the functions of its own service is standard Moodle behaviour, and **UNVERIFIED
  today** (research said the same). Confirm in S1 by calling a core function with the token and expecting a refusal.
- **Teacher-written content** can contain anything: a student's name typed into feedback, for example. That is the same
  exposure as today's bank and uploads, and is covered by STU-1/TRM-1 wording.

### 12.2 What the checklist must change (proposed text; `checklist.md` itself is not edited here)

| Where | Today | Proposed |
|---|---|---|
| §1 item 2 (`checklist.md:63-64`) | "…already true by design: no network call to Moodle (`agents/moodle_export.py:23`)" | "…true by design: the only Moodle calls are gitsync's six question-bank functions, through a token that cannot reach attempts, grades or users (addendum §12.1); the fallback is a downloadable file." |
| §2.3 (`checklist.md:259-263`) | "there is no network call to Moodle… export is a downloadable file" | Same reasoning as above. Keep the promise sentence: "It never receives quiz attempts, grades, student answers, rosters…" |
| STU-7 (`checklist.md:1117`) | "Any feature that reads Moodle results, analytics or gitsync attempts…" | gitsync has no attempt functions, so the trigger reads: "Any feature that reads Moodle results or analytics, **or that asks admins to add functions to the gitsync service**…" |
| Standing-rules note (`checklist.md:1406`) | "No network call to Moodle: the backbone of 'no student data'" | "Moodle calls only through gitsync's question functions (Michele, 2026-10-03, reversing 2026-07-16 for the web app)" |

New checklist items:
- **MDL-1. The Moodle token is a high-impact secret**: storage §5.1, the breach playbook, and the admin page's IP
  restriction. Owner: us. Before phase 2.
- **MDL-2. Privacy notice:**
  - we process the teacher's Moodle site address, course and question-bank names and question ids;
  - the teacher's own Moodle is **not** our subprocessor: the teacher instructs us to send to their system, the same
    reasoning as GitHub at `checklist.md:331`. **[LAWYER]** to confirm.
- **MDL-3. Institutions may ask for a security review** before an admin issues a token. Keep a one-page security
  summary: what we store, encryption, the egress IP, the functions called, deletion. Refusals are
  expected.
- **MDL-4. Integrity, not privacy:** a sync can change live quiz questions (§3.4) and can delete questions (confirmed
  step only). The terms say the teacher is responsible for when they sync. **[LAWYER]** wording.
- **MDL-5. A DPIA screening note:** the new processing is low-risk (no student data, no profiling). Record it in the
  PRV-7 screening rather than starting a new DPIA.
- **MDL-6. gitsync is GPL-3.0.** Running it unmodified on our servers as a separate program, without distributing it,
  is normally fine. If we patch it and ever ship the image to customers (self-hosting), GPL duties apply. Add it to the
  lawyer list (`tech_plan.md` decision 38). Light.

---

## 13. Changes to existing sections of `tech_plan.md` (to apply when it is next edited)

- **§0 line 9 and §1.1 `:100`:** remove "Never: any call to a user's Moodle". Add the sync worker and the egress proxy
  (§2.3 here).
- **§2.6 table, Moodle export row (`:234`):** unchanged. Add the row "Moodle tokens → never from `.env`; hosted reads
  `moodle_tokens` only".
- **§3.1 `banks.layout`:** see §9 here.
- **§6.1 folders:** add `sync/<link12>/repo` under each bank.
- **§6.2 locking:** add the fourth layer, `bank_locks` (§7 here).
- **§10.1 hosting:**
  - a sync-worker service and an egress-proxy service in Compose;
  - a stable egress IPv4;
  - a **test Moodle on staging** (moodle-docker, the latest supported Moodle 4.5 and 5.x, gitsync + importasversion
    pinned), with its own throwaway token. It holds no real data. ESTIMATE 2-4 GB RAM extra on staging.
- **§10.3 monitoring:**
  - alerts on `preview_mismatch`, `needs_recovery`, `version_unsupported`;
  - a weekly job that checks gitsync's GitHub releases and opens a TODO line when a new version appears.
- **§12 decision 9 (push-to-`main` tools):** note the narrow exception for manifest-only bookkeeping commits (decision
  48).
- **CLAUDE.md** (repo; Michele's decision already given, not edited by this addendum): the 2026-07-16 "No Moodle
  connection, by design" paragraph needs rewriting for the web app, plus a log entry with the why and the options
  (a/b/c/d from `research_gitsync.md` §3). The terminal pipeline can keep making no Moodle calls.
- **`ui_synthesis.md`:** three texts assume an administrator runs gitsync: `:915` "Moodle picks this up the next time
  your administrator's gitsync runs", `:982-983`, and `:444` "renaming and deleting stay in Moodle". They need the new
  Sync flow and §10.3 step 6's delete wording. That belongs to the UI task, not here.

---

## 14. Where it fits in the roadmap (sizes as in `tech_plan.md` §11: S = 1 session, M = 2-4, L = 5-10, XL = more than 10)

**Spike S1, before or alongside phase 0 (M, about 2-3 sessions).** It needs no money and no Moodle of Michele's:
- **Set up:** a local Moodle with `moodle-docker`, on 4.5 and on 5.x, with gitsync v1.2.1-beta + importasversion
  v1.5.1 and the setup script.
- **Run each script by hand** against a throwaway bank: createrepo, import, export, delete, plus one Moodle-5 module
  context.
- **Confirm:**
  - G13 (worktree), the `manifest_backups/` abort (§8.2), the version-probe message (§2.2), token-service scoping
    (§12.1), the per-teacher token reach (§5.2);
  - the first-export formatting diff (§8.3), PHP 8.3 with each tagged version, the libcurl proxy variable (§6.3);
  - the prompt texts, recorded as fixtures.
- This also closes TODO.md:73 ("a real test against a gitsync-managed bank").

**Phase 0 (adds M, about 3-4 sessions).**
- The layout interface, steps 1-4 of §10.3: the driver module, routing every path rule through it, `verify()` at bank
  open, `detect()`, and the drift test.
- A pure refactor; Streamlit and the terminal unchanged.
- Full suite, because `question_bank.py` is shared infrastructure (CLAUDE.md).

**Phase 1, local single user (adds L, about 6-9 sessions):**

| Work | Size |
|---|---|
| `sa-sync-worker` image (PHP, gitsync versions, build script), run locally beside the STACK-API containers | M |
| Prompt driver + output parser + redaction, with recorded-transcript tests | M |
| Previews (§4.1 computed, §4.2 real-export), `sync_runs`/`sync_items` in local Postgres, the lock rules (in-process for one user) | M |
| Web flow: add site + token (local `LocalMasterKey`), link bank (paste URL → `contextonly` confirm), to/from Moodle, result page with history links, separate deletion step | M |
| Layout steps 5-6 (§10.3): refs, categories, rename, delete-as-orphan | M |
| Migration tool, cases B and C (§11) | M-L |

**Done when:** on the test Moodle, a native bank is migrated (case C, with a deliberate Moodle-newer question), and
both directions run with previews that match the outcomes. Stop mid-import leaves a recoverable state, with no
duplicates on re-run. The deletion step deletes exactly the ticked questions. Streamlit is unchanged.
**Checked by:** the slow integration test against moodle-docker (not in the default suite); the unit suite with fakes;
one run against a *real* Moodle only with Michele's go-ahead and his admin's token.

**Phase 2, hosted for invited users (adds M, about 3-5 sessions).**
- The egress proxy + network isolation.
- The stable egress IP + admin page.
- `moodle_tokens` under the production key-encryption key, the breach playbook.
- `bank_locks` in Postgres across the web, runner and sync-worker processes; locks checked by `RunHost.start` and
  `merge_pr`.
- Rate limits on "Test connection".
- Staging test Moodle + alerts.
- **Done when** the cross-user suite also covers sites, tokens and links (user B cannot sync A's bank, see A's token
  status, or reach A's site), an SSRF test suite passes (private, loopback, metadata, rebinding host, redirect,
  oversized reply), and the token-scrubbing test passes.

**Phase 3, customer-ready (adds M-L, about 4-7 sessions).**
- Several sync roots per bank (Moodle 5 courses with several question banks).
- Sidecar companions (decision 56).
- Automated gitsync-version image builds.
- Upstream PRs (§3.5) and, once merged, retiring the driver and the computed preview.
- Optional whole-course and quiz flows (decision 52).
- Team rules for shared links.

**Total added: about 18-28 sessions (ESTIMATE),** mostly in phase 1. Phase 1 grows from L-XL to XL. If Michele would
rather keep phase 1 at parity, the sync work can be its own phase "1b, Moodle sync (local)" between 1 and 2, with the
same content.

---

## 15. New decisions for Michele (numbered after `tech_plan.md` §12's 46)

| # | Decision | REC | Alternatives |
|---|---|---|---|
| 47 | "From Moodle" changes land how? | As a review (PR) the teacher merges; direct commit only for the first export into an empty bank | Always direct to `main` (faster, but no look before it lands) |
| 48 | The manifest bookkeeping commit after each sync goes straight to `main` | Yes: manifest files only, as the teacher, asserted in code | Through a review each time (the next sync waits for the merge) |
| 49 | Whose Moodle account the token belongs to | The teacher's own account, IP-restricted to our egress IP, valid ≤ 12 months | gitsync's default shared `ws-gitsync-user` with Manager (site-wide reach) |
| 50 | A fixed outgoing IP for Moodle traffic | Yes (needed for IP-restricted tokens) | No restriction (gitsync's docs advise against) |
| 51 | Which gitsync versions we support | Tagged releases only, newest two by default, others built on request | Any version number, best effort |
| 52 | Quiz structures and whole-course repos in v1 | No: question banks only (G20 shows quiz-structure import resets quiz settings) | Include export-only quiz layouts |
| 53 | How strict "no sync during a run on the bank" is | Refuse a sync while any sitting holds a worktree on that bank; new sittings wait during a sync | Lock only around merges to `main` |
| 54 | One Moodle place per bank in v1 (sync root at the repo root) | Yes | Several roots now (Moodle 5 courses with several question banks) |
| 55 | Deleting a question on a linked bank | Allowed as "remove from bank; offered for deletion in Moodle at the next sync" | Keep today's refusal |
| 56 | Companion notes on gitsync banks (TODO.md:49) | Sidecar folder `.stack-agents/` outside `top/` | Leave them in `top/` |
| 57 | Linking a public bank | Allowed, with a warning that the Moodle address and course name become public | Refuse; or keep the manifest server-side for public banks |
| 58 | Offer gitsync PRs upstream (non-interactive mode, exit codes, JSON, dry-run, token not in argv) | Yes, you open the conversation with the STACK team | Keep the adapter forever |
| 59 | Moodle sites on other ports or plain http | HTTPS on 443 only in v1 | Allow listed exceptions |
| 60 | Layout of **new** banks made in the app | gitsync-shaped (`top/` + category files) from birth, so linking later needs no migration; still read only through the driver | Native until linked |
| 61 | Warning text before "to Moodle" about live quizzes (§3.4) | Your wording; always shown | Shown only the first time |
| 62 | Whether the terminal pipeline (not the web app) may also call Moodle | No: the CLAUDE.md rule is rewritten for the web app only | Same sync available from the terminal |

---

## 16. Flags, UNVERIFIED items and sources

### 16.1 Flags

- **This reverses CLAUDE.md's 2026-07-16 rule for the web app** (Michele decided it today). The repo's CLAUDE.md and
  the log still say the opposite. A log entry with reasons and options is owed when the build starts.
- **Repo-agnostic: holds.**
  - The CLI uses plain git (G12, G15), so it works on GitHub and Forgejo clones alike.
  - Reviews and pushes go through `RepoHost`.
  - One GitHub-specific item: branch protection against force-push (§8.2) needs a `RepoHost` capability, because
    Forgejo's API for it is UNVERIFIED.
- **Model-agnostic: unaffected.** No model call is involved in syncing.
- **A new hard dependency on a BETA plugin with exact version lock-step** (G11). Sites upgrading gitsync before we add
  the version will see "sync unavailable" until a rebuild. That is an operations burden on Michele (the weekly
  release check, §13).
- **gitsync behaviours that clash with the house rules**, each handled:
  - fragments would store the compact form (forced off in `config.php`);
  - the default `.gitignore` keeps the manifest out of git (we write our own);
  - renames create new Moodle questions (paths are identity; names-only rename).
- **Exit code 0 on abort (G6) and no timeouts (G10)** mean a naive wrapper would report a failed sync as success. The
  driver must never trust the exit code.
- **Found in the repo while reading (not reproduced):**
  - `planned_authoring.py:326-331` hardcodes `questions/` (layout drift; low impact);
  - `list_question_versions` has no `--follow` (`question_bank.py:1262`), which matters once files move.
  - Per CLAUDE.md, each fix ships with its regression test.

### 16.2 UNVERIFIED (to settle in spike S1 unless noted)

1. That `git rev-parse --git-dir` in a linked worktree makes gitsync's "repo initialised" check fail (G13).
2. That an untracked `manifest_backups/` makes the next run abort when manifests are not ignored (§8.2).
3. The exact `versionmismatch` message text, and parsing the site's version from it (§2.2).
4. That a Moodle token can call only its own service's functions (§12.1).
5. That a token on a teacher's own account with the system-level gitsync role reaches exactly that teacher's editable
   courses (§5.2).
6. Moodle's token form offering IP restriction and "valid until" on 4.1-5.2 (§5.2).
7. PHP buffering when several answers sit in one stdin pipe (§3.3; the design avoids it).
8. PHP 8.3 running every tagged gitsync version; whether `vendor/` is needed with YAML off (§2.2).
9. That libcurl in our PHP build honours `https_proxy` (§6.3).
10. Smokescreen's licence and maintenance status (§6.3).
11. Whether `qformat_xml` exports author or `createdby` fields (§12.1).
12. "Always latest" quiz slots picking up new versions for new attempts (§3.4).
13. The size of the first-export formatting diff for STACK questions (§8.3).
14. Whether gitsync's import creates missing `gitsync_category.xml` files (§11.2).
15. Whether `make_import_safe()`'s XML parser disables external entities (§6.7).
16. Whether two commits with the same plugin version number behave the same (§2.2).
17. Price of a floating IPv4 at Hetzner or Scaleway (§6.8).
18. Forgejo's branch-protection API (§8.2).
19. Whether `importasversion`'s installed version can be read through the gitsync service (§9: no function seen, so
    probably not).
20. Carried over from `research_gitsync.md`: the moodle.org listing, core functions for listing courses and banks,
    per-site upload, time and throttle limits, whether anyone else runs the CLI server-side, and whether Moodle
    5.1/5.2 core gained a question import/export web service.

### 16.3 Sources

- **gitsync**, https://github.com/maths/moodle-qbank_gitsync, branch `main`, read 2026-10-03:
  - `gitsync_src/` (copied by the research task): `classes/cli_helper.php`, `classes/import_repo.php`,
    `classes/export_repo.php`, `classes/export_trait.php`, `classes/create_repo.php`, `classes/curl_request.php`,
    `classes/external/*.php`, `lib.php`, `db/services.php`, `db/access.php`, `version.php`, `cli/config_sample.txt`,
    `cli/webservicesetup.php`, `doc/processdetails.md`, `doc/usinggit.md`, `doc/importquizstructuretomoodle.md`;
  - `gitsync_cli/importrepotomoodle.php`, `exportrepofrommoodle.php`, `deletefrommoodle.php`, `createrepo.php` (fetched
    for this addendum with `gh api repos/maths/moodle-qbank_gitsync/contents/cli/<name>.php?ref=main`, 2026-10-03).
- **Repo**, master `460e403`: `agents/question_banks.py:36-143`; `agents/question_bank.py:93-170, 236-330, 482-536,
  730-900, 1122-1290, 1635-1643, 2020, 2231-2290`; `agents/planned_authoring.py:313-335`; `log/2026-09.md:514-526`;
  `TODO.md:49, 73, 87`; `CLAUDE.md` "Infrastructure".
- **Notes in this folder:** `research_gitsync.md`, `tech_plan.md`, `checklist.md` (lines cited), `ui_synthesis.md`
  (lines cited).
- **Memory** (Michele's, as context only): `project_gitsync_pr_moodle_versioned_sync.md`,
  `project_moodle_api_state.md`, `project_trieste_manual_reimport.md`.
