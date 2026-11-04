# Research: "Sync with Moodle" for the web app (qbank_gitsync), and banks whose structure will change

Researched 2026-10-03. Nothing in the repo was modified and nothing billed was run.
Raw copies of the gitsync sources I read are in `scratchpad/webapp/gitsync_src/`.

**Sources** (all accessed 2026-10-03):
- Repo: https://github.com/maths/moodle-qbank_gitsync (README, `doc/*.md`, `version.php`, `db/services.php`, `db/access.php`, `cli/config_sample.txt`, `classes/*.php`, `.github/workflows/moodle-ci.yml`), read through `gh api` on branch `main`.
- Latest release **v1.2.1-beta, published 2026-09-02**. Last push/commit 2026-09-02 (`70a48fc`, "Merge pull request #109 from maths/dev"). Earlier releases: v1.2.0-beta (2026-01-29), v1.1.0-beta (2025-10-14), v1.0.0-beta (2025-05-23). Maturity: BETA. 8 stars, 4 open issues (all design discussions from 2023).
- Dependency: https://github.com/maths/moodle-qbank_importasversion. Latest release v1.5.1 (2026-04-21), "1.5.1 for Moodle 4.0+".
- **moodle.org plugin page: not found.** `https://moodle.org/plugins/qbank_gitsync` returned 404, and `view.php?plugin=qbank_gitsync` returned 403 to the fetcher. UNVERIFIED whether gitsync is listed in the Moodle plugins directory at all. The README tells admins to install it by `git clone` into `question/bank/gitsync`, which suggests it is GitHub-only.
- Repo files: `agents/question_banks.py`, `agents/question_bank.py`, `log/2026-09.md` (2026-09-15 entry), `CLAUDE.md`, `TODO.md`.
- Memory files: `project_gitsync_pr_moodle_versioned_sync.md`, `project_moodle_api_state.md`, `project_trieste_manual_reimport.md`.

---

## 1. qbank_gitsync, from its current sources

### What it is
It is a Moodle question-bank plugin plus a set of PHP command-line scripts. In the README's words: "The purpose of this module is to synchronise questions from a moodle context question bank to an external file system." The scripts "are run from your local computer - not on the Moodle server". They call the plugin's web service over REST (`<moodle>/webservice/rest/server.php`, and `/webservice/upload.php` for file uploads) and write one file per question into a local git repo. It is built by the STACK people at Edinburgh and the Open University (copyright headers: "2023 University of Edinburgh" and "2023 The Open University").

### Moodle side (what a site admin must do)
- **Versions.** `version.php` has `requires = 2022112805`, which is Moodle 4.1.5. The comment says 4.2.0 and 4.2.1 lack the question-delete fix that gitsync needs, so use 4.2.2 or later. Release string: "1.2.0 for Moodle 4.1+". The file says 1.2.0 even though the tag is 1.2.1. The CI matrix tests Moodle 4.1 (PHP 7.4), 4.2 (PHP 8.1), 4.5, 5.0, 5.1 (PHP 8.2), 5.2 and main (PHP 8.3).
- **Hard dependency:** `qbank_importasversion` version 2025121600 or later. This is what makes a re-import become a new *version* of the same question rather than a new question.
- **Install:** `git clone https://github.com/maths/moodle-qbank_gitsync.git question/bank/gitsync`, then install the plugin through Moodle.
- **Web service setup** (`doc/webservicesetup.md`):
  - Enable web services.
  - Either run `php cli/webservicesetup.php` on the server, or do it by hand:
    - create user `ws-gitsync-user`;
    - create role `ws-gitsync-role` with `webservice/rest:use`, `qbank/gitsync:importquestions`, `:exportquestions`, `:deletequestions` and `:listquestions`, and assign it at system level;
    - enable the `qbank_gitsync` external service, including "file upload";
    - add the user as an authorised user of the service;
    - create a token under Site administration > Server > Web services > Manage tokens;
    - give the user Manager on the courses it should reach, or site-wide;
    - accept any site policies on the user's behalf.
- **Web service functions** (`db/services.php`): `qbank_gitsync_export_question` (read), `qbank_gitsync_import_question` (write), `qbank_gitsync_delete_question` (write, "Deletes all versions of a question"), `qbank_gitsync_get_question_list` (read), `qbank_gitsync_export_quiz_data` (read), `qbank_gitsync_import_quiz_data` (write). They are bundled into the service `qbank_gitsync_ws`, with `restrictedusers = 1`.
- **Capabilities** (`db/access.php`): the four `qbank/gitsync:*` capabilities, defined at system level, granted to `manager` by default. `importquestions` and `deletequestions` carry `RISK_DATALOSS`. The import code also calls `question_require_capability_on($question, 'edit')`.
- **The docs' security warning, verbatim:** "The token essentially allows question export, import and delete for all contexts for which the webservice user has question edit permissions. It's like a manager password but less obscured - be careful! ... **Also create severely limited lifespan tokens and/or restrict the valid IP address.**"
- **No scheduled tasks.** The repo tree has no `db/tasks.php`, so Moodle never syncs by itself; every sync starts from the CLI. (Verified from the repo file list.)

### CLI side (the real scripts in `cli/`, with their flags as documented)
The scripts need PHP with the `curl` extension, plus git. On Windows they also need a CA bundle set in `php.ini`. Composer is needed only for YAML. Configuration is in `cli/config.php`, copied from `config_sample.txt`. It holds:
- `$moodleinstances` (nickname => URL);
- `$token` (nickname => token, **stored in plain text**);
- `$instance`, `$rootdirectory`, `$manifestpath`, `$usegit`, `$ignorecat`, `$useyaml`, `$usefragments`, `$maxcatlength = 200`, `$maxqlength = 230`, `$usecontinue`.

| Script | Purpose | Flags (short/long) |
|---|---|---|
| `createrepo.php` | Moodle → new repo (the first export) | i moodleinstance, r rootdirectory, d directory, o defaultfile, s subcategory, k istargeted, l contextlevel (system/coursecategory/course/module), c coursename, m modulename, g coursecategory, q questioncategoryid, n instanceid, p nonquizmanifestpath, t token, u usegit, x ignorecat, y useyaml, b usefragments, h help |
| `importrepotomoodle.php` | repo → Moodle | i, r, f manifestpath, d, o, s subdirectory, k targetcategory, a targetcategoryname, l, c, m, g, n, t, u, x, **z forceimport**, y, b, h |
| `exportrepofrommoodle.php` | Moodle → existing repo | i, r, p, f, o, s subcategory, q questioncategoryid, t, u, x, y, b, h |
| `deletefrommoodle.php` | delete orphaned questions from Moodle, one interactive y/n per question | i, r, f, d, s, l, c, m, g, n, t, u, x, h |
| `importquiztomoodle.php` | first-time import of a quiz (its questions and its structure) | i, r, p, a quizdatapath, d, o, s, l, c, n, t, u, x, z, y, b, h |
| `exportquizstructurefrommoodle.php` | quiz layout → `<quiz-name>_quiz.json` (normally run for you) | i, r, p, f quizmanifestpath, t, u, h |
| `importquizstructuretomoodle.php` | quiz layout → Moodle | i, r, p, f, a, t, u, h |
| `createwholecourserepo.php` / `exportwholecoursefrommoodle.php` / `importwholecoursetomoodle.php` | a course plus all its quizzes in one repo | as above; contextlevel is "always course for Moodle < 5", "always module for Moodle 5+" |
| `webservicesetup.php`, `webserviceupgrade.php` | run **on the Moodle server** by an admin | (not documented in the docs) |

Behaviour that matters for automating these scripts:
- **They ask questions on stdin.** Several points stop with "Abort? y/n" (or "Continue? y/n" if `$usecontinue` is set). The prompt is in `cli_helper::handle_abort` and `import_repo::handle_abort`. Deletion asks y/n for each question (`import_repo::handle_delete`). Automating the scripts means feeding answers into stdin. The docs list no dry-run flag. A preview has to be built outside the CLI (see §3).
- **The local CLI version must match the plugin version exactly.** `get_question_list` throws `versionmismatch` if `localversion !== serverversion` ("Your local version of Gitsync (...) does not match the version of the plugin installed in Moodle (...)"). Every Moodle site you sync with must run the same gitsync version as the CLI checkout used for it.
- **They need a clean git working tree and they commit themselves.** `git add .`, then `git diff-index` aborts if anything is uncommitted. `createrepo` runs `git commit -m "Initial Commit - ..."`. After an export, the user commits.
- **A failed run can be re-run.** Import stores pending manifest updates in a `*_manifest_update.tmp` file, so a re-run does not create duplicate versions. For a failed export, the docs say to `git reset` and re-run.

### Contexts, and how a "course" is identified
- Before Moodle 5 there are four context levels: system (10), course category (40), course (50) and module/quiz (70). Each has its own question bank. You identify one by name (`-c` course name, `-m` module name, `-g` course-category name) or by `-n instanceid`, the `?id=` value in the Moodle URL.
- **Moodle 5+:** "there are no longer course, course category or system context question banks. Questions are contained in module level question banks." You always pass `-l module -n <cmid of the question bank>`. "To export the questions for a course you will need to specify each course question bank in turn and create a separate repo." **So on Moodle 5 the thing you sync is a question-bank activity (a cmid), not a course.** A course may hold several, and each quiz has its own bank. A "select the Moodle course" picker has to become "select the course, then select its question bank".
- To show what a context contains, `get_question_list` with `contextonly=1` returns the context information (course name and id, module name, category). Without that flag it returns every question (`questionbankentryid`, name, category, version) and the quizzes in a course (cmid, name).
- **There is no gitsync function that lists courses or question banks.** Listing a user's courses would need Moodle core functions added to the service, such as `core_enrol_get_users_courses` or `core_course_get_contents`. UNVERIFIED: I did not re-check these function names today. Also UNVERIFIED for today, though it is standard Moodle behaviour: a token is tied to one external service and can call only the functions in that service.

### Manifest files
- Name: `<instance>_<contextlevel>_<contextname>_question_manifest.json`. Targeted manifests have a longer name.
- Location: next to `top/`, in the same directory as `.git`.
- **Gitignored by default:** `**/*_question_manifest.json` and `**/*_manifest_update.tmp`. A backup goes to `manifest_backups/`.
- Contents:
  - `context`: contextlevel, coursename, modulename, coursecategory, instanceid, istargeted, defaultsubcategoryid, defaultsubdirectory, defaultignorecat, defaultdefault, moodleurl.
  - `questions[]`: questionbankentryid, filepath (relative to the repo, e.g. `/top/Default-for-T1/Slope-of-line.xml`), format, importedversion, exportedversion, currentcommit, moodlecommit.
- "The manifest file does not record what is in the repo - the file system itself does that." It is the link from a file path to a Moodle `questionbankentryid`.
- Sharing between users: "the manifest file will need to be shared in some fashion. One option is to add it to the repo." For a repo tied to a single Moodle site, committing the manifest is explicitly allowed. Users must then use the same instance nickname.

### Directions, versions, conflicts, deletions (`doc/processdetails.md`)
- **Moodle → repo (`exportrepofrommoodle`).** Aborts if anything is uncommitted. Re-exports every question in the manifest, overwriting its file. Exports questions that are new in Moodle into new files. Removes manifest entries for questions no longer in Moodle. Leaves files that have no Moodle question in place; those get created in Moodle on the next import. The user then reviews and commits.
- **Repo → Moodle (`importrepotomoodle`).** Aborts if anything is uncommitted.
  - **Aborts if any Moodle version differs from the manifest's imported or exported version.** The docs say "User will need to export and reconcile changes". This is the conflict rule: Moodle wins until you export and merge in git.
  - Imports only the files whose last-commit hash differs from `moodlecommit`, so unchanged questions do not get a new Moodle version. Each such file becomes **a new version** of the same question (via importasversion). A file with no manifest entry becomes **a new question**.
  - Lists Moodle questions that have no file, and Moodle questions that are not in the manifest. It does not delete them.
- **Deletion** is never automatic. You `git rm` the file, and `deletefrommoodle.php` then offers each orphan for deletion one at a time. Questions used in quizzes are hidden rather than deleted. The docs say deletion "does introduce the possibility of data loss".
- **Rename or move of a file** = a delete plus a new file. The new path has no manifest entry, so it becomes a NEW Moodle question and the old one becomes an orphan. Moving a question between categories *inside Moodle* does not move its file ("it is the moodle DB questionid number which is relevant").
- **Categories = directories.** The category file system is `top/` plus one directory per Moodle category, named from the sanitised category name: bad characters become `-`, names are cut at 200 characters. Every directory below `top/` has a `gitsync_category.xml`. It is a Moodle-XML `<question type="category">` holding the real path (e.g. `top/cat 2/subcat 2_1`) and the category info. Category data is not versioned: "If you rename or move categories they will be treated as new". Import only fills in category info where there was none before (`doc/todo.md`).
- **Question file names** come from the sanitised Moodle question name, cut at 230 characters, with `_1`, `_2`... added on a collision (`export_trait.php`). Import walks every `.xml` and `.yml` file under the chosen directory except `gitsync_category.xml` (`import_repo.php` ~l.779). **Any other `.xml` or `.yml` file under `top/` is treated as a question.**
- **Quizzes.**
  - A quiz's structure (sections, slots, pages, max marks, feedback bands) is exported to `<quiz-name>_quiz.json`, with `quizfilepath` and `nonquizfilepath` pointing at the question files.
  - The whole-course scripts put the course in `<dir>/<course>` and each quiz in a sibling directory, `<course>_quiz_<sanitised-quiz-name>`.
  - Re-importing a course updates the questions but **not** the quiz structure ("Quiz structure will not be updated").
- **Subsets.** Two ways: a subcategory or subdirectory (`-s`, which keeps the category path), or a *targeted* manifest (`-k`, which maps a subdirectory to a category). The two cannot always be combined.
- **Formats.** Full Moodle XML is the default. With `useyaml` (`-y`) questions are stored as YAML. With `usefragments` (`-b`) STACK questions are stored as **difference files**: fields equal to the defaults are stripped. **That is the compact form, and it clashes with the house rule "the bank holds import-safe XML only, never compact".** The bank's pre-commit hook would refuse such files. A gitsync bank for this project must keep `$usefragments = false` and `$useyaml = false`.

### Where it can run
- **It must run on a machine with the git repo checked out.** The scripts read the working tree, run `git log` per file and commit. The docs assume "your local computer".
- **Running it on our server** is technically plausible but not documented as a use case (UNVERIFIED that anyone does it). It would need:
  - PHP 8.x with curl, and git;
  - a clone of each bank;
  - outbound HTTPS from our server to each teacher's Moodle;
  - each teacher's token in a `config.php` (or passed with `-t`);
  - answers fed into the stdin prompts;
  - one gitsync checkout per plugin version installed on the users' Moodles, because of the exact version match;
  - the manifests (machine state) kept on our server, or committed to the bank.
- **Rate and size limits:** none documented by gitsync (UNVERIFIED). Each question is one HTTP request (export_question or import_question + upload). Large banks therefore mean many requests, bounded by the Moodle site's own upload size, request time limits and any web-service throttling it has (UNVERIFIED for any given site). The docs' example of a large bank is FAC, at more than 1,000 questions.

### Known issues and caveats (from the docs)
- MDL-80256: nested categories without questions may lack category files after an export.
- Category renames and moves are treated as new categories.
- Windows path-length limits (hence `$maxcatlength` and `$maxqlength`). Truncated duplicate category names get merged.
- Open issue #8, "Reduce command line dependence" (2023, no progress): "The initial version will be for power users who are familiar with Git."
- Recent fixes in v1.2.1 (2026-09): "Fix 5 crashes found while testing against a real Moodle instance" (#103), embedded files in YAML repos (#104), file-name sanitisation (#97). The tool is still maturing.

---

## 2. What this repo already has (PR #2, merged 2026-09-15). Untested on a real gitsync bank.

- **`agents/question_banks.py`.** A `question_banks.json` entry may carry `"layout": "gitsync"`; the known set is `{"native", "gitsync"}` and an unknown value is refused when the config is read. `resolve_bank()` returns name, path and layout.
- **`agents/question_bank.py`.** A frozen `BankLayout` dataclass with four fields:
  - `root_folder`: `"questions"` for native, `"top"` for gitsync;
  - `supports_folder_per_question`: native True, gitsync False;
  - `excluded_filenames`: gitsync `{"gitsync_category.xml"}`;
  - `managed_externally`: gitsync True.

  Every read and write takes `layout`, defaulting to `"native"`. An `EditingSession` remembers its layout. Two refusals apply:
  1. a gitsync question is never auto-migrated into its own folder;
  2. `delete_repo_file()` (Concierge's admin tool) **refuses to delete or rename an existing gitsync question**. The reason given is that "this project has no way to update that external bookkeeping".
- **Log, 2026-09-15.** The PR came from a colleague at IDEMS, and the full suite passed at 1,101. Merging it exposed exactly the drift its review had warned about: the 2026-09-09 navigation helpers had `questions/` hardcoded. That was fixed and three regression tests were added. The log entry says: "Syncing with Moodle itself stays gitsync's CLI job, run outside the pipeline — the 'no Moodle network calls' constraint in CLAUDE.md holds unchanged."
- **Still open** (TODO.md):
  - `verify_bank_layout()` is shipped but never called;
  - the companion `.md` files (`_logs.md`, `_description.md`, `_fields.md`, `.plan.md`) land inside `top/` (harmless, because gitsync reads only `.xml`/`.yml`, but untidy);
  - **no test against a real gitsync bank** (TODO line 73);
  - real git↔Moodle sync stays parked until Michele picks a trade-off (TODO line 87).
- **The refusal is a little stricter than gitsync needs.** In gitsync's own workflow, deleting a file (`git rm`, then `deletefrommoodle`) is normal, and the manifest is local and gets tidied on the next run. Refusing *renames* is right, because a rename makes a new Moodle question. Refusing *deletes* only protects against an un-synced deletion. The web app could allow a delete as "remove from bank; Moodle deletion happens at the next sync, after you confirm it".
- **CLAUDE.md, "No Moodle connection, by design" (2026-07-16):** "This codebase makes no network call to Moodle and holds no Moodle credentials." `agents/moodle_export.py` writes an importable file and links to the import page. "If someone asks for a 'real' push to Moodle, raise the trade-off first."
- **Memory:**
  - The Moodle core API has no question import/export web service. This was re-verified 2026-07-28 and **not re-checked today**.
  - A site's IT may **decline** to install gitsync (site policy, security review).
  - At Trieste a manual import always creates a new question. The importer silently drops a duplicate idnumber, so the old question has to be moved to CESTINO_OLD first.
  - A token issued on the user's own account, with the gitsync role at system level, reaches exactly the courses that user can edit.

---

## 3. Design options for "Sync with Moodle"

What the user should see in every option:
1. pick a bank;
2. pick a Moodle target: site, then course, then (on Moodle 5) the question bank activity;
3. choose a direction;
4. **preview**: new, changed, conflicting and orphaned questions;
5. run;
6. **result**: per question, the old and new Moodle version, with a link to `question/bank/history/history.php?entryid=<qbe id>`;
7. deletions offered as a separate step that needs confirmation.

**A preview is possible even though gitsync has no dry-run flag:**
- repo → Moodle: compare `git log` per file with the manifest's `moodlecommit`, and Moodle's versions (`get_question_list`) with `importedversion`/`exportedversion`. Different hash = will be imported. Moodle version moved = conflict, so the import would abort.
- Moodle → repo: `get_question_list` gives the set of questions and their versions.

Both previews need the manifest and a live call to `get_question_list`. In other words, a preview needs a Moodle connection.

### (a) Our server runs the gitsync CLI with a per-user Moodle token
- **Who operates it:** the teacher, entirely in the web app. The site admin does a one-time setup: install gitsync and importasversion, the role, and a token for the teacher's own account, ideally restricted to our server's IP address.
- **Credentials:** we store a token that docs call "like a manager password but less obscured". It must be stored encrypted like the API keys, scoped to one user, and revocable. We never store a Moodle password. The IP restriction is actually *easier* here, because the admin whitelists one server address.
- **Mechanics:**
  - one isolated job per sync (a container with PHP, curl and git);
  - a gitsync checkout pinned to each site's plugin version;
  - stdin answered by the wrapper: never auto-confirm deletions, always surface aborts;
  - each manifest per bank and context either committed to the bank (the docs allow this for single-instance repos, and it gives the web app the qbe ids for links) or stored server-side.
- **Variant a′:** call the six gitsync web functions directly from Python, without the PHP CLI. This gives clean previews and structured results with no stdin, but it reimplements gitsync's manifest logic and has to keep pace with its releases and the version check. Higher maintenance; I would not start there.
- **Risks:**
  - the server holds tokens with data-loss capability;
  - a bug syncs the wrong context, so the target must be shown and confirmed in the preview;
  - the version lock-step breaks after each plugin upgrade;
  - the teacher's own local runs would collide with ours unless the manifest is shared (committed).
- **This reverses CLAUDE.md's "No Moodle connection, by design" rule (2026-07-16): our code would make network calls to Moodle and hold Moodle credentials.**

### (b) The teacher runs the CLI locally; we generate the commands or a small helper
- **Who operates it:** the teacher, on their own computer, after installing PHP, curl, git and gitsync and filling in `config.php`.
- **Credentials:** none stay with us; the token lives in the teacher's `config.php`.
- **Web app role:** show the exact commands for the chosen bank and target (for example `php importrepotomoodle.php -f "<bank>/<manifest>.json"`), or ship a small wrapper script. The preview is limited to the repo side (what changed since the last sync), unless the manifest is committed so we can read it.
- **Assessment:** keeps the rule intact, but it is the opposite of "slick" for teachers who don't write code. Setting up PHP on Windows alone needs `php.ini` edits and a CA bundle. Gitsync's own issue #8 calls the CLI "for power users who are familiar with Git".

### (c) A Moodle-side scheduled sync that pulls from the repo
- **gitsync does not support this**: there is no `db/tasks.php` and everything starts from the CLI. A GitHub search ("moodle qbank git", "moodle question bank repository sync", "moodle questions github import", and others) found no other plugin besides gitsync. UNVERIFIED that none exists; the search was not exhaustive, and the moodle.org directory could not be fetched.
- Doing this would mean writing and publishing a **new Moodle plugin** (ours, or with IDEMS or Edinburgh) that Moodle admins would have to install, a hard ask.
- **Credentials:** Moodle would hold a read-only deploy key or token for the GitHub or Forgejo repo. Our code would not call Moodle, so it arguably keeps the letter of the rule, but it is still a Moodle integration and a Moodle-side install. Showing a preview of changes before they happen would be hard.
- Only one direction (repo → Moodle) unless the plugin also pushes.

### (d) Today's no-connection route
- Download the import-safe XML and open the Moodle import page (`agents/moodle_export.py`).
- No credentials, nothing to install, works on any Moodle (it is the only thing that works at Trieste today).
- But each import creates a **new question**: no versions, the idnumber trap, quizzes don't pick it up. Moodle → repo is a manual export.

### Recommendation (the choice is Michele's)
If gitsync is going to be "the normal case", **(a) is the only option that delivers a slick select-bank, select-course, sync flow in a web app.** I recommend:
- **(a) as the target design**, using the official gitsync CLI in an isolated job rather than reimplementing it;
- per-user tokens, encrypted, IP-restricted to our server;
- manifests committed to the bank, so a sync is reproducible from any machine and the web app can show Moodle links;
- a preview built from the manifest plus `get_question_list`;
- deletions only as a separate confirmed step;
- **keep (d) as the fallback** for sites without the plugin;
- keep (b) only as an "advanced: run it yourself" panel that shows the commands.

Skip (c): it needs a plugin nobody has written and an admin install, and it doesn't give a preview.

**(a) reverses the 2026-07-16 rule** ("This codebase makes no network call to Moodle and holds no Moodle credentials"). (c) changes its nature too. Per CLAUDE.md, this trade-off goes to Michele before any build. Before deciding, he should also consider:
- the token's data-loss power;
- the plugin-version lock-step;
- that sync should run only against `main`, after the PR is merged, never on editing branches, because gitsync needs a clean tree and commits to the current branch;
- the open question whether the Moodle → repo direction should land as a PR (export onto a branch, then a PR) rather than a direct commit to main. My suggestion is a PR, which fits the "no unasked branches" rule only if the user explicitly pressed "sync from Moodle".

---

## 4. Not depending on today's bank layouts

**What gitsync dictates (if gitsync is the normal case, this becomes THE structure):**
- One "sync root" per Moodle context. It holds `top/`, the manifest(s) and optionally `questiondefaults.*`.
- **Every directory under `top/` is a Moodle category** and gets a `gitsync_category.xml`.
- **One `.xml` per question**, named from the question name, placed in its category's directory.
- **Quiz directories** sit next to the course root (`<course>_quiz_<quiz>/top/...` plus `<quiz>_quiz.json`).
- Several sync roots per repo are normal: a whole course, Moodle 5 with several qbank activities, targeted subsets, two sites with two manifests.

Consequences:
1. **Today's native folder-per-question layout (`questions/<cat>/<name>/<name>.xml`) cannot be synced by gitsync as it stands.** Every per-question folder would become its own one-question Moodle category. The `questions/` root is also not `top/`.
2. **Companion files must not be `.xml` or `.yml` under `top/`,** or gitsync tries to import them as questions. Today's `.md` files are safe but clutter the Moodle-mirrored tree. Better: a sidecar tree outside `top/`, for example `.stack-agents/<path-under-top>/{logs,description,fields,plan}.md`, or one metadata file per sync root.
3. **Paths are identities.** Renaming or moving a file creates a new Moodle question. "Rename" in the UI should change the question's `<name>` (a new version in Moodle, same path), never the path. A "move to category" should happen in Moodle followed by an export, or be an explicit "creates a new question" action.
4. Formats must stay full XML (no fragments or YAML), because of the import-safe rule.

**A layout interface the web app talks to, instead of folder conventions.** It is a superset of today's `BankLayout`:
- `detect(repo)`: work out the layout and the sync roots from the files (`top/` + `gitsync_category.xml` + manifests) rather than trusting a config tag. Also run the never-called `verify_bank_layout()` check.
- `sync_roots()`: each with its bound Moodle site and context (contextlevel + instanceid/cmid), read from the manifest.
- `categories(root)`: a tree with display names taken from `gitsync_category.xml` (the real Moodle path, e.g. "U04 - Sottospazi"), not from sanitised directory names.
- `list(root, category)` returns question references: stable path, display name, idnumber, and the Moodle qbe id if a manifest is present.
- `read(ref)` and `write(ref, xml)`; write still runs `make_import_safe()`.
- `create(category, name)`: the layout picks the path, using gitsync's naming rule.
- `rename_display_name(ref)`.
- Capability flags: `can_move_path`, `can_delete` (and what a delete means: "orphaned until the next sync"), `has_external_ids`.
- `companions(ref)`: the sidecar location.
- **The UI browses by Moodle category and question name, never by file path**, so a layout change does not change what users see.

**What a native → gitsync migration involves:**
1. Move `questions/<cat>/<name>/<name>.xml` to `top/<Category-name>/<name>.xml`, choosing category names to match Moodle's.
2. Write `gitsync_category.xml` per directory (or generate them by a first export).
3. Move the companion files to the sidecar tree.
4. **If the questions already exist in Moodle** (from manual imports), do not import the repo; that duplicates them all. Instead, run `createrepo` from Moodle into a fresh repo, reconcile the bank's newer content into *those* paths, commit, and then import. This is the Trieste lesson: de-duplicate the Moodle category first, and compare which side is newer first.
5. For questions not yet in Moodle, a plain first import is enough.

**UNVERIFIED items:**
- the moodle.org listing and install counts;
- core function names for listing courses and question banks;
- whether tokens are service-scoped (standard Moodle behaviour, not re-checked today);
- per-site upload, time and throttle limits;
- whether anyone runs the gitsync CLI server-side;
- whether a Moodle-side "pull from git" plugin exists;
- whether Moodle 5.1/5.2 core added any question import/export web service since the 2026-07-28 check.
