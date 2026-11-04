# Research: building Moodle quizzes from the bank (issue #8, with #15)

Researched 2026-10-22 by a read-only research agent (no Moodle was called). Saved here unchanged apart from this line; cited file:line refer to the commits named below.

**Sources and how they were read**
- qbank_gitsync: https://github.com/maths/moodle-qbank_gitsync, read with `gh api` **pinned to commit `70a48fc`** (2026-09-02, "Merge pull request #109", tag v1.2.1-beta, still the latest release today). "gs:" below means a path in that repo at that commit.
- Moodle core: https://github.com/moodle/moodle, branches `MOODLE_401_STABLE` … `MOODLE_503_STABLE` and `main`. `main` is now "6.0dev (Build: 20261021)" (`public/version.php:35`). From 5.1 on the code lives under `public/`. "moodle:" below means a path on `main` unless a branch is named.
- STACK: https://github.com/maths/moodle-qtype_stack `master` @ `33383047af` (2026-10-16), release "4.14.0 for Moodle 4.2+" (`version.php:32`). The local mirror `reference/stack-docs/` has no quiz, behaviour or deploying pages (only PRT and feedback pages mention behaviours), so the deploying and quick-start pages were read upstream.
- docs.moodle.org pages (fetched today, each cited where used).
- Repo: `docs/webapp/research_gitsync.md` (2026-10-03), `docs/webapp/tech_sync_addendum.md`, `docs/webapp_plan.md` §4, `agents/question_bank.py:240-291`, `agents/moodle_export.py` docstring, issues #8 and #15.

---

## 1. qbank_gitsync and quizzes

### What a quiz is to gitsync
- **One JSON file per quiz, named `<sanitised-lowercase-quiz-name>_quiz.json`.** The name comes from `get_quiz_structure_path()`: the name is cut to 100 characters, lowercased, bad characters become `-`, and `_quiz.json` is appended (gs:`classes/cli_helper.php:70, 525-531`).
- **Exactly four blocks** (export schema in gs:`classes/external/export_quiz_data.php:60-95`; sample in gs:`testrepoparent/testrepo_quiz_quiz-1/import-quiz_quiz.json`):
  ```json
  {
    "quiz":     {"name": "Quiz 1", "intro": "Quiz intro", "introformat": "0",
                 "questionsperpage": "0", "grade": "100.00000", "navmethod": "free"},
    "sections": [{"firstslot": "1", "heading": "Heading 1", "shufflequestions": 0}],
    "questions":[{"quizfilepath": "/top/Quiz-Question.xml", "slot": "1", "page": "1",
                  "requireprevious": 0, "maxmark": "1.0000000"}],
    "feedback": [{"feedbacktext": "Quiz feedback", "feedbacktextformat": "0",
                  "mingrade": "0.0000000", "maxgrade": "50.000000"}]
  }
  ```
  - `quiz.grade` is the quiz's maximum grade. `questions[]` holds the slot order, page, "require previous" and the per-slot max mark. `sections[]` holds the headings and per-section shuffle. `feedback[]` holds the overall-feedback grade bands.
  - Each question is a **file path, not a Moodle id**. `quizfilepath` is a question in the quiz's own question bank. `nonquizfilepath` is a question in one other context: the course before Moodle 5, a question-bank activity on 5+. The export converts Moodle ids into these paths and deliberately drops the id ("including relative file location but not QBE id so Moodle independent", gs:`classes/export_quiz.php` export_quiz_data, around l.264). Paths look like `/top/<cat>/<file>.xml`, relative to that context's manifest.
- **What the file does NOT hold** (taken from the SQL and the schema above, not stated in the docs):
  - **Quiz settings.** No behaviour, attempts, grading method, timing, review options, password, shuffle-within-questions or decimal places.
  - **Random-question slots.** The export reads only `question_references` with `questionarea='slot'` (gs:`export_quiz_data.php:139-150`), and random slots are stored in `question_set_references` (moodle:`mod/quiz/backup/moodle2/backup_quiz_stepslib.php:58-60`). Inference, not run: a quiz with random slots exports without them. gitsync's code contains no "random" anywhere (grep of `classes/` and `cli/`).
  - **Which version a slot uses.** On import, slots are added through `quiz_add_quiz_question()` (gs:`import_quiz_data.php:202`), which writes `version = null; // Always latest.` (moodle:`mod/quiz/locallib.php`, about l.1859).
  - **Newer slot fields:** custom display numbers (`displaynumber`, Moodle 4.2+) and multiple grade items (`quizgradeitemid` / `quiz_grade_items`, 4.4+).
- **Only two contexts per quiz.** "If your quiz questions are spread between 3 or more contexts you will need to consolidate them" (gs:`classes/export_quiz.php`, missing-questions message; gs:`doc/exportquizstructurefrommoodle.md` "If you have questions in a third location, the export will fail").

### The scripts
| Script | Does | Needs | Source |
|---|---|---|---|
| `importquiztomoodle.php` | **First import of a new quiz**: creates the quiz, imports the quiz-context questions, then adds the slots, sections and feedback | a course (`-n` course id, `-c` name, or `-p` a course/qbank manifest); the quiz folder (`-d`); the `_quiz.json` (found automatically if it is the only one, else `-a`) | gs:`doc/importquiztomoodle.md:8-47`, gs:`classes/import_quiz.php:347-403` |
| `importquizstructuretomoodle.php` | Adds the structure to an existing quiz; normally called by the script above | a quiz manifest (`-f`) and/or `-a`; `-p` for questions in another context | gs:`doc/importquizstructuretomoodle.md` |
| `exportquizstructurefrommoodle.php` | Moodle → `_quiz.json`; run for you by `createrepo`, `exportrepofrommoodle` and `createwholecourserepo` | a quiz manifest (`-f`); `-p` for other-context questions | gs:`doc/exportquizstructurefrommoodle.md` |
| `createwholecourserepo` / `importwholecoursetomoodle` / `exportwholecoursefrommoodle` | A course plus all its quizzes. Each quiz gets a sibling folder `<course>_quiz_<quiz>/` | course name or id; `-l course` (Moodle < 5) or `-l module -n <qbank cmid>` (5+) | gs:`doc/createwholecourserepo.md`, gs:`doc/importwholecoursetomoodle.md` |

**How a first quiz import works** (gs:`classes/import_quiz.php:347-403`, gs:`classes/external/import_quiz_data.php:119-277`):
1. The web service `qbank_gitsync_import_quiz_data` is called with no `cmid`. It creates the quiz with `add_moduleinfo()` and adds no questions.
2. `importrepotomoodle.php -l module -n <new cmid>` imports the quiz folder's `top/` into the quiz's own bank.
3. The service is called again with the `cmid`. It adds each slot (`quiz_add_quiz_question` with `page` and `maxmark`), sets `requireprevious`, recomputes sumgrades, then writes the sections. Feedback bands are inserted.

**The values gitsync writes on every create or update** (gs:`import_quiz_data.php:136-184`): `preferredbehaviour='deferredfeedback'`, `quizpassword=''`, `timeopen=0`, `timeclose=0`, `timelimit=0`, `graceperiod=0`, `grademethod=1` (highest), `shuffleanswers=true`, `decimalpoints=2`, `questiondecimalpoints=-1`, **`visible=true`**, **`section=1`** (the course's first topic). Review options are fixed: `reviewattempt=69888` (0x11100 = during + immediately after + later while open), and correctness, marks, specific feedback, general feedback, right answer and overall feedback each `4352` (0x1100 = immediately after + later while open). The bit values are from moodle:`mod/quiz/classes/question/display_options.php:40-49`.

Consequences for STACK quizzes:
- **Behaviour.** Every quiz gitsync creates is deferred feedback, so an adaptive or interactive quiz has to be switched by hand afterwards.
- **Review options.** With these review values "Whether correct" is not shown *during* the attempt. Moodle docs say adaptive mode requires that box (https://docs.moodle.org/405/en/Question_behaviours).
- **Visibility.** The quiz is **visible to students as soon as it is created.**
- **Settings not in the list.** I did not check what `add_moduleinfo` stores for settings gitsync leaves unset (attempts, overdue handling, `attemptonlast`).

**Limits:**
- **New quizzes only.** "If you update the quiz structure in the repo and want to update Moodle, create a new quiz and start again" (gs:`doc/importquizstructuretomoodle.md:35`).
- **Re-importing a course leaves the structure alone.** "Quiz structure will not be updated" (gs:`doc/importwholecoursetomoodle.md:62`). The script prints "Structures of existing quizzes in Moodle will not be updated" (gs:`cli/importwholecoursetomoodle.php`).
- **A failed structure import** means "delete the quiz in Moodle and start again" (gs:`doc/importquizstructuretomoodle.md:39`).
- **Running it on an existing quiz resets its settings** to the values above. The code calls `update_moduleinfo` with them (gs:`import_quiz_data.php:161-166`); this is G20 in `tech_sync_addendum.md:94`.
- **Folder placement (whole-course scripts).** They look for quiz folders **next to the course folder**: `scandir(dirname($basedirectory))` and keep any directory with `_quiz_` in its name (gs:`classes/import_repo.php:1196-1214`). The course manifest records each created quiz under `quizzes[]` (`directory`, `moduleid`).
- **A quiz folder may have no `top/` of its own** when all its questions are `nonquizfilepath` references. The code comment says that case "is not an error, there's just nothing local to import" (gs:`classes/import_repo.php:518-525`). I did not run this.
- **Stdin prompts.** The scripts ask "Abort? y/n" on stdin (gs:`import_quiz.php:565-575`). The local CLI must match the plugin version exactly (`GITSYNC_VERSION = '2026090200'`, gs:`cli_helper.php:57`). Both points were already in `research_gitsync.md`.
- **Upstream has no plan for quiz settings.** gitsync issue #2, "Facilitating sharing quizzes", is still open. In it Sangwin says quiz order matters ("information … immediately followed by relevant questions") but is "later down the project track". aharjula suggests "a quiz is just an ordered set of those files and possibly some metadata needed to match Moodle (or any other VLE) quiz settings". No settings format exists upstream (`gh issue view 2 --repo maths/moodle-qbank_gitsync`).

---

## 2. Moodle quiz settings, and the ones that matter for STACK

### Every setting the `quiz` record holds
From moodle:`mod/quiz/db/install.xml` and the backup field list in moodle:`mod/quiz/backup/moodle2/backup_quiz_stepslib.php:33-44`. The admin defaults are from moodle:`mod/quiz/settings.php` (line numbers given). The form labels are from https://docs.moodle.org/405/en/Quiz_settings.

| Form section | Field (DB name) | Values / admin default |
|---|---|---|
| General | `name`, `intro`, `introformat` | |
| Timing | `timeopen`, `timeclose` (0 = no limit), `timelimit` (s; default 0, l.101), `overduehandling` (`autosubmit` default, `graceperiod`, `autoabandon`; l.109-111), `graceperiod` | |
| Grade | `attempts` (0 = unlimited; default 0, l.139-141), `grademethod` (highest default, average, first, last; l.147-149), `grade` (maximum grade; site default 10, l.154-155), plus grade category and grade to pass (gradebook, not the quiz table) | |
| Layout | `questionsperpage` (default 1, l.166-168), `navmethod` (`free` default or `sequential`, l.174-176) | |
| Question behaviour | `shuffleanswers` (default 1, l.182-184), `preferredbehaviour` (default `deferredfeedback`, l.190-192), `canredoquestions` (default 0, l.197-199), `attemptonlast` (default 0, l.206-209) | |
| Review options | `reviewattempt`, `reviewcorrectness`, `reviewmaxmarks`, `reviewmarks`, `reviewspecificfeedback`, `reviewgeneralfeedback`, `reviewrightanswer`, `reviewoverallfeedback`. Each is a bit field over 4 times: during (0x10000), immediately after (0x01000), later while open (0x00100), after close (0x00010) | |
| Appearance | `showuserpicture`, `decimalpoints` (default 2, l.242-244), `questiondecimalpoints` (-1 = same), `showblocks` | |
| Safe Exam Browser | `quizaccess_seb` subplugin settings | |
| Extra restrictions | `password`, `subnet`, `delay1`, `delay2`, `browsersecurity`, `allowofflineattempts` | |
| Overall feedback | `quiz_feedback` rows (`feedbacktext`, `mingrade` inclusive, `maxgrade` exclusive) | |
| Completion | `completionattemptsexhausted`, `completionminattempts` (in the backup list) | |
| Newer | `precreateattempts` (5.0+), `duedate` (5.3+). Version checks in §5 | |

**Inside the quiz (the "Questions" page)** (https://docs.moodle.org/405/en/Building_Quiz, schema as above):
- **Slots** (`quiz_slots`): `slot`, `page`, `requireprevious`, `maxmark`, `displaynumber` (4.2+), `quizgradeitemid` (4.4+).
- **Each slot's question:** a fixed question or "Always latest" (`question_references.version` null), or a **random question** from a category with a tag filter and an include-subcategories option (`question_set_references`). The docs say "The same question will never appear twice in a quiz."
- **Sections** (`quiz_sections`): `firstslot`, `heading`, `shufflequestions`. Each section has its own Shuffle box.
- **Require previous** "works only with the Interactive with multiple tries or Immediate Feedback behaviour and the 'Free' navigation method" (Building_Quiz).
- **Max mark per slot:** "The default is one point per question and a 100.00 maximum grade" (Building_Quiz). In code, a slot added without a mark takes the question's `defaultmark` (moodle:`mod/quiz/locallib.php` `quiz_add_quiz_question`, about l.1799-1803).
- **Overrides** (per user or group) live in `quiz_overrides`. They are student-related, so they are out of scope under #8's "no student data" rule.

### Behaviours, and how STACK maps them
- **STACK replaces some of the quiz's behaviours with its own** (STACK `question.php:317-342`):
  - `adaptive` and `adaptivenopenalty` → **`adaptivemultipart`**, which grades each PRT separately.
  - `deferredfeedback` → **`dfexplicitvaildate`** when an input needs validation.
  - `deferredcbm` → `dfcbmexplicitvaildate`.
  - A question with no inputs runs as `informationitem`; one with no PRTs, or marked manually graded, runs as `manualgraded`.

  STACK declares all three behaviours as hard dependencies (STACK `version.php:34-37`).
- **Interactive with multiple tries:**
  - Tries = **number of hints + 1**: `set_behaviour_var('_triesleft', count($this->question->hints) + 1)` (moodle:`question/behaviour/interactive/behaviour.php:150`).
  - Each extra try costs the question's `penalty` (same file, l.222).
  - The Moodle docs page as fetched also said "with a minimum of three". The code shows no such minimum, so I could not confirm it. Trust the code.
- **Adaptive:**
  - The mark is `fraction - penalty * prevtries` (moodle:`question/behaviour/adaptive/behaviour.php:124`).
  - "Adaptive mode (no penalties)" ignores the penalty. STACK's docs say so: "if you set the behaviour as 'Adaptive mode (no penalties)' the penalty assigned will be ignored" (`reference/stack-docs/on-demand/Authoring/Potential_response_trees.md:79`).
  - STACK's per-node penalties apply only in the penalty behaviours (`…/Feedback.md:63-76`).
- **Matters here:** this project's new questions default to **penalty 0** (memory "Penalty 0 is a default"). So under adaptive or interactive, extra tries cost nothing unless an author sets a penalty. The orchestrator should treat behaviour and penalty as one choice.
- **What STACK's own guide says about each behaviour** (STACK `doc/en/AbInitio/Authoring_quick_start_9.md:20-38`):
  - Immediate: "one try".
  - Deferred: "useful for examinations".
  - Interactive: "finite amount of tries … hint … after each".
  - Adaptive: "as many tries as they want".
  - The guide also recommends "turning off `Right answer`" in the review options, for both practice and coursework quizzes.
- **Feedback visibility:** STACK says whether feedback is shown "is a function of the quiz … It should not be set at the level of an individual question" (`…/Potential_response_trees.md:83`).

### Random variants (STACK) inside a quiz
- **How many variants a question declares** (STACK `question.php:1574-1587`): `get_num_variants()` returns 1 if the question has no randomisation, the number of **deployed seeds** if any are deployed, and **1,000,000** otherwise.
- **Which variant a student gets.** The quiz picks a variant per attempt with `least_used_strategy` across the quiz's attempts (moodle:`mod/quiz/locallib.php:251`). So students spread over the deployed variants.
- **"Each attempt builds on the last" keeps the same variant.** `start_based_on()` calls `start($oldqa->behaviour, $oldqa->get_variant(), …)` (moodle:`question/engine/questionattempt.php:1102-1104`, called from `quiz_start_attempt_built_on_last`, locallib l.318-329). A practice quiz that wants a new variant per attempt must leave `attemptonlast` off.
- **STACK strongly advises deploying variants:** "the teacher is strongly advised to pre-generate, test, and 'deploy' variants" (STACK `doc/en/STACK_question_admin/Deploying.md:7`). Also: "do not change anything related to the random generation of questions" once a quiz is underway (l.19). This ties in with "Always latest" slots.
- **Deployed seeds travel with the question.** They are carried in the question XML (`<deployedseed>`, handled in `agents/question_model.py:27`) and in STACK's backup data (`stackdeployedseeds`, STACK `backup/moodle2/backup_qtype_stack_plugin.class.php`).
- **Matched variants across questions.** A non-empty, identical "Random Group" field plus copied seeds links variants between separate questions in one quiz. There is "currently no way to formally record" the link (STACK `Deploying_matched_variants.md:10-18`). A quiz file could record such a group, since STACK cannot.

---

## 3. Every route to a quiz in Moodle without our code calling Moodle

| Route | What the user does | What we can automate | Risks / limits |
|---|---|---|---|
| **A. Moodle XML + checklist (manual build)** | Import one XML file into a category; create the quiz; add the questions; set the settings from our checklist | Everything except the clicks: the per-quiz XML (questions in one category named after the quiz), the order, the marks and a settings sheet | Moodle XML is "questions and categories only"; `<quiz>` is just a wrapper (https://docs.moodle.org/en/Moodle_XML_format). Each import makes new questions (the known Trieste lesson). Settings are entered by hand, so mistakes are possible. I did not check whether "add selected questions" keeps our order. |
| **B. gitsync (`importquiztomoodle`)** | Their admin installs gitsync and importasversion and issues a token; then a person runs the sync (CLI locally, or our future server job) | Writing `_quiz.json` and the quiz folder; picking the course. Order, pages, sections, marks, require-previous and feedback bands go across | New quizzes only. Settings are forced (deferredfeedback, fixed review options, visible, section 1). No random slots. Two contexts at most. Beta plugin, version lock-step. Trieste's IT has declined it for now (issue #8). Running it from our server reverses the "no Moodle connection" rule; `webapp_plan.md` §4 already accepts that for the web app. |
| **C. Generated activity backup (.mbz)** | Course → Restore → upload the .mbz | In theory everything: every quiz field, the sections, random slots (set references), grade items, feedback, and the questions with STACK's own tables including deployed seeds | The format is Moodle's internal backup schema, not a published exchange format. A quiz backup is `quiz.xml` (fields as in moodle:`backup_quiz_stepslib.php:33-60`, plus subplugin, grade-item, slot, section and feedback elements), `questions.xml` (categories → question_bank_entries → versions → questions, moodle:`backup/moodle2/restore_stepslib.php:5139-5194`, with STACK's plugin subtree), `moodle_backup.xml` and further files. It changed in 4.0 (references), 4.4 (grade items) and 5.0 (qbank). No published generator was found (web search). Each restore makes a new quiz and new questions with no version link to the bank. I did not check whether a restore reuses identical existing questions. **Permissions are fine:** `moodle/restore:restoreactivity` and `:uploadfile` are granted to `editingteacher` by default (moodle:`lib/db/access.php`). Generating one by hand is possible but costly to build and keep up across versions; a spike on one Moodle version would show it. |
| **D. Core web services** | n/a | n/a | **No create function exists.** mod_quiz offers attempt and read functions plus editing calls: `mod_quiz_add_random_questions` (4.3+), `mod_quiz_update_slots`, `create/update/delete_grade_items` (4.4+), `mod_quiz_set_question_version`, overrides. None of them **creates a quiz or adds a fixed question** (moodle:`mod/quiz/db/services.php` on 4.1/4.5/5.0/5.3/main). `core_courseformat_new_module` creates a module only if it supports `FEATURE_QUICKCREATE` (moodle:`course/format/classes/external/new_module.php`). Quiz does not: no QUICKCREATE in `mod/quiz/lib.php`, and a code search finds only `mod/subsection`. `core_course_import_course` and `duplicate_course` copy between existing courses. Using any of these would mean our code calls Moodle anyway. |
| **E. Third-party plugin** | Admin installs it and issues a token | `local_qbankremotemanager_upload_quiz` "creates a quiz in a course, imports questions … and adds them" from a `config` object ("name, timing, grading, visibility, completion, etc."). Maintainer Peter Vanát (thesis, TU Košice). Release 2026-03-30. Listed for 4.0-5.2. **7 installs** (https://marketplace.moodle.com/plugins/local_qbankremotemanager). | Our code would call Moodle (breaks the rule). Low adoption. I did not find the source or the exact config fields. |
| **F. Template quiz in Moodle (manual)** | Teacher sets up one quiz with the right settings, duplicates it (or backs up and restores it), then swaps the questions | We produce the questions and the order | Settings are right because the teacher set them once. Still manual. |

There is **no CSV or other core quiz import**. Moodle XML, GIFT and similar formats carry questions only (Moodle XML doc above). I found no other core import.

---

## 4. Representing a quiz in the bank repo

**gitsync already defines the file, so match it rather than invent one.** `<quiz-name>_quiz.json` with exactly the four blocks above. Rules that follow:
- **Unknown keys break the import.** The CLI sends every key of `quiz{}` as a `quiz[<key>]` parameter (gs:`import_quiz.php:478-480`), and Moodle's web-service validation throws "Unexpected keys (…) detected in parameter array" (moodle:`lib/external/classes/external_api.php:372-374`). Settings gitsync does not carry must go in a **separate sidecar file**, e.g. `<quiz-name>_quiz_settings.json`. That file is ours, using Moodle's own field names (`preferredbehaviour`, `attempts`, `grademethod`, `review*` as named checkboxes, `timelimit`, `shuffleanswers`, `attemptonlast`, `canredoquestions`, `navmethod`…), so it maps one-to-one to the form, to a checklist and to a future .mbz or plugin.
- **The name must match** `get_quiz_structure_path()`: lowercase, sanitised, ≤100 characters, `_quiz.json`.
- **Question references** are `quizfilepath` / `nonquizfilepath` paths like `/top/<cat>/<file>.xml`. For a bank whose questions are shared course or qbank questions, every slot is a `nonquizfilepath`, and the quiz folder may have no `top/` (gs:`import_repo.php:518-525`, not run).
- **Where it can live:**
  - Whole-course scripts want `<repo>/<course>/top/…` and the sibling `<repo>/<course>_quiz_<quiz>/<quiz>_quiz.json` (gs:`import_repo.php:1196-1214`). **Our gitsync layout puts `top/` at the repo root** (`agents/question_bank.py:287-290`), so "sibling of the course folder" would be *outside* the repo.
  - With today's layout, quizzes need the per-quiz script (`importquiztomoodle -d <quizfolder> -p <bank manifest>`), with the quiz folder anywhere inside the repo (e.g. `quizzes/<quiz>/`). Not run.
  - The alternative is moving gitsync banks to the `<course>/top` shape; that is a layout decision.
  - Either way, `.json` files are never read as questions: gitsync imports only `.xml` and `.yml` (`research_gitsync.md` §1).
- **Native banks** (`questions/<cat>/<name>/<name>.xml`) can keep the same JSON with native paths and convert them at export. In git the file versions like any question, and a PR diff shows a reordered or re-weighted quiz plainly.
- **What gitsync gives back:** `exportquizstructurefrommoodle` rewrites the same file from Moodle, so Moodle-side layout edits can come back as a diff. Settings never come back; the sidecar stays the source of truth for those.

---

## 5. Moodle version differences

- **Sections are not new.** `quiz_sections` (headings, per-section shuffle) first appears in `MOODLE_29_STABLE` (absent in 2.8). Every target version has them.
- **4.0: question versioning.** `question_references` appears in `MOODLE_400_STABLE` (absent in 3.9). Slots point at a question-bank entry with "Always latest" or a fixed version. A new version reaches new attempts on "Always latest" slots (`tech_sync_addendum.md` §3.4). Random slots became set references.
- **4.2:** `displaynumber` (custom question numbers). **4.3:** `mod_quiz_add_random_questions`. **4.4:** multiple grade items (`quiz_grade_items`, `quizgradeitemid`) and `mod_quiz_update_slots`. Checked in each branch's install.xml and services.php.
- **5.0: question banks became the `mod_qbank` activity.**
  - The component exists on `MOODLE_500_STABLE` (`mod/qbank/version.php`).
  - On upgrade, course questions go to a "[course] shared question bank". Category and system questions go to shared banks in new or front-page courses. "Questions previously created in the activity context are saved in a quiz question bank", and "Each quiz has a question bank" (https://docs.moodle.org/en/Question_banks_in_upgraded_sites). A quiz can draw questions from shared banks ("Switch bank", https://docs.moodle.org/503/en/Sharing_question_banks).
  - **For gitsync:** the sync unit is a qbank activity (`-l module -n <cmid>`), not a course. A quiz's `nonquizfilepath` then means "that qbank". Questions from several qbanks plus the quiz's own bank break the two-context limit.
  - `importquiztomoodle` still creates the quiz in a *course* (`get_context(CONTEXT_COURSE…)`, gs:`import_quiz_data.php:127`). It has a 5.0 branch for creating the quiz bank's default category (l.255-265). gitsync's CI covers 4.1-5.2 and main (`research_gitsync.md` §1).
- **5.0** `precreateattempts`. **5.1** the code moved under `public/`. **5.3** `duedate`. A generated .mbz would have to follow all of these; a gitsync JSON is not affected.

---

## Options

### Option 1: "Quiz recipe" in the bank, handed over by hand (works today, no Moodle link)
The orchestrator writes `<quiz>_quiz.json` (gitsync format) and `<quiz>_quiz_settings.json` (ours), reviewed in a PR like questions. The export gives:
- one import-safe Moodle XML file with the quiz's questions in a category named after the quiz;
- a short settings sheet built from the sidecar (behaviour, attempts, review boxes, timing, order, marks, sections);
- the existing import-page link.

| Pros | Cons |
|---|---|
| Keeps the CLAUDE.md rule untouched. Works at Trieste and on any Moodle. The manual path is the product, which fits "every action by hand or by agents". | The teacher does the clicks; settings can be mistyped. No sync back. Each import creates new questions. |

### Option 2: Option 1 files + gitsync delivery (the web-app path already chosen)
The same two files. On a site with gitsync, a person runs `importquiztomoodle` (locally, or in the planned server job) for a **new** quiz, then applies the sidecar settings by hand (gitsync forces deferred feedback, fixed review options, visible, section 1). Layout edits made in Moodle can be exported back as a diff.

| Pros | Cons |
|---|---|
| Order, pages, sections, marks, require-previous and feedback bands arrive exactly. Questions stay versioned and linked to the bank. Matches upstream's file, so nothing to migrate later. | Needs gitsync on the site (declined at Trieste for now). New quizzes only. Settings still manual. No random slots. Folder placement needs a decision (per-quiz script, or a `<course>/top` layout). The quiz is visible from creation. |

### Option 3: Generated .mbz activity backup
The orchestrator's quiz becomes a restorable backup carrying every setting and the questions.

| Pros | Cons |
|---|---|
| Full fidelity, including behaviour, review options and random slots. Any editing teacher can restore it. No plugin, no credentials. | Reverse-engineers an internal format that changes between versions (4.0, 4.4, 5.0, 5.3). STACK's backup subtree has to be generated too. No link to bank versions. Large build and upkeep. Unproven: no existing generator found. |

### Recommendation
**Option 1 now, built so that Option 2 is a drop-in later.**
1. Make the gitsync `_quiz.json` the bank's quiz file, exactly upstream's schema, plus our own `_quiz_settings.json` sidecar, for both layouts.
2. The orchestrator's output is these two files per quiz. That also answers #15's "what is a batch": a quiz file is a reviewable, versioned "set of questions with an order".
3. Deliver by the manual route (XML + settings sheet) everywhere, and by `importquiztomoodle` where gitsync exists, with a plain warning that settings must then be set by hand and the quiz is visible on creation.
4. Hold off on .mbz. If teachers find the manual settings step too costly, a one-day spike on one Moodle version would show whether a *settings-only* or full backup restores cleanly.
5. Before building, decide where quiz folders live in a gitsync bank. Then test `importquiztomoodle` once with a `nonquizfilepath`-only quiz folder on a test Moodle (the code says it works; nobody here has run it).

## Could not confirm
- That a quiz folder holding only a `_quiz.json` with `nonquizfilepath` slots imports end to end (code comment only).
- What Moodle stores for the settings gitsync leaves unset (attempts, overdue handling, attemptonlast).
- That random slots are dropped on export (inferred from SQL; not run).
- The Moodle docs' "minimum of three" tries (the code says hints + 1).
- Whether Moodle's "add selected questions" keeps a given order, and whether an .mbz restore reuses identical existing questions.
- The source code and exact `config` fields of `local_qbankremotemanager`.
- Which Moodle versions Trieste and other target sites run (this decides which §5 differences bite).
