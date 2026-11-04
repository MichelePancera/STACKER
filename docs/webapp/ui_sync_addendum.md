# UI addendum: Moodle sync, and banks browsed by category

An extension of `ui_synthesis.md` (the chosen concept, teacher_first with grafts) for the two requirements Michele
decided on 2026-10-03:

1. **Sync with Moodle through qbank_gitsync, both ways.** Our server runs the official gitsync CLI with a per-user
   Moodle web-service token, stored encrypted like the AI keys. Before every sync there is a preview of what will
   change. Deletions are a separate confirmed step. Syncs go from the bank's current versions only (main). The
   link records (gitsync's manifests) are committed to the bank. Download + Moodle import page stays as the fallback.
2. **Nothing depends on today's bank layouts.** Every read goes through a layout interface. Banks are browsed by
   Moodle-style categories, not by repo paths.

Written 2026-10-03, read-only. Nothing in the repo was changed and nothing billed was run.
Inputs: `ui_synthesis.md`, `research_gitsync.md`, the gitsync sources copied to `gitsync_src/` (v1.2.1-beta,
`main` at `70a48fc`, read 2026-10-03), `tech_plan.md`, `checklist.md` (all in this folder). Repo paths are
relative to `C:/Users/ACER/stack-agents-michele`.

Conventions are the synthesis's own:
- **UNVERIFIED** = not checked. **ESTIMATE** = reasoned, not measured. **ILLUSTRATIVE** = example values showing a
  screen's shape. **NEEDS SERVICE** = the UI needs something no code does today; 9.2 collects them.
- **GITSYNC FACT** = read in gitsync's own sources or docs on 2026-10-03, cited as `gitsync_src/<file>:<line>` or
  `research_gitsync.md` §n (which cites https://github.com/maths/moodle-qbank_gitsync, accessed 2026-10-03).
- Screen ids continue the synthesis: S1-S18 are its screens. New screens are **M1-M9**. Flows 10-13 are new.
- Site, course and question-bank names (`moodle.your-school.example`, *Linear algebra 2026*) are ILLUSTRATIVE.
  Question titles are the reference questions the synthesis already uses.
- `[App]` = the product name. No emoji in product chrome. Symbols in wireframes (✓ ● ○ ✗ ⚠ ▸ ↻ ⇄) stand for icons.

---

## 0. Key points first

1. **Three new nouns, no more.** A **Moodle site** you connect once (yours: your own Moodle key). A **link**
   between part of your bank and one of Moodle's question banks (it belongs to the bank, so colleagues share it).
   And two verbs: **Send to Moodle** and **Bring from Moodle**. "Sync" appears only in status lines.
2. **The link belongs to the bank, the key belongs to the person.** gitsync's manifests are committed to the bank,
   so a colleague opening a shared bank sees "Linked to *Linear algebra 2026* on moodle.your-school.example". To
   send or bring, each person connects that site with their own key (D8 pattern; no shared credentials).
3. **The preview is ours, because gitsync has no dry-run** (GITSYNC FACT, `research_gitsync.md` §1). It is built
   from the committed link record, each file's last change in the bank and one live Moodle call
   (`qbank_gitsync_get_question_list`). The preview **is** the confirm step: the button names the target and the
   count ("Send 4 questions to *Linear algebra 2026*"). No extra dialog, because sending creates new Moodle versions
   and destroys nothing.
4. **Moodle wins until you bring.** gitsync refuses the whole import when any question changed in Moodle since the
   last sync (GITSYNC FACT, `gitsync_src/classes/import_repo.php:1162-1185`, "Export questions from Moodle before
   proceeding"). The Send preview therefore shows that as a blocking banner with one way out, **Bring from Moodle
   first**, rather than as a per-question choice that gitsync can't honour.
5. **Everything that comes from Moodle arrives as a draft.** Bring from Moodle lands as one draft, *Changes from
   Moodle, 3 Oct*, reviewed with the synthesis's own What changed view and added with **Add to bank**. Questions
   changed on both sides get a per-question choice: keep Moodle's or keep the bank's. Pressing Bring is the
   teacher's request, so it fits "no branch or PR unless asked".
6. **Deletions are their own screen (M6), never part of a send.** Nothing is ticked by default, the danger button
   names the count, and one confirm dialog says what Moodle does: every version deleted, or hidden if a quiz uses
   it (GITSYNC FACT, `research_gitsync.md` §1).
7. **Sync status in the everyday UI, only once a link exists.** A newcomer with no link sees exactly the synthesis.
   With a link there are three things: a **Moodle chip** in the Questions header ("Moodle: 3 to send"), a quiet
   **Moodle column** in the list (a word in every row; colour only for the states that need you), and the road's
   last step, which becomes a real **In Moodle** (it was **Downloaded** in the synthesis, which stays for unlinked
   banks).
8. **Browse by Moodle category, never by path.** The Questions list groups by category. The names come from the
   layout interface (on a gitsync bank, from `gitsync_category.xml`: the real Moodle path, not the sanitised folder
   name). Paths appear only with "Show technical names". **Renaming a question changes its name, never its file**,
   so it stays the same Moodle question. **Moving it to another category makes a new Moodle question**, and the
   editor says so before you do it.
9. **The fallback is the synthesis's S14 unchanged in shape.** It stays the primary route for anyone without a
   link. A linked bank also offers it as "Download a file instead". One quiet line in S14 tells unlinked users that
   sending is possible if their Moodle has Gitsync.
10. **Biggest risks:**
    - The token can delete questions anywhere the account can edit them. The docs call it "like a manager password"
      (`research_gitsync.md` §1).
    - gitsync is beta, installed from GitHub, and needs an exact version match per site.
    - A site's IT may decline to install it.

    "The normal case" depends on admins saying yes. That makes the fallback a first-class road, not a footnote (9.1).

---

## 1. What gitsync dictates, and what the UI does about it

Each row is a GITSYNC FACT and the design decision it forces.

| gitsync behaviour | Source | UI consequence |
|---|---|---|
| No dry-run flag; the scripts ask y/n on stdin ("Abort? y/n", "Delete … from Moodle? y/n") | `gitsync_src/classes/cli_helper.php:954-956`; `import_repo.php:956, 1020` | Our preview (M4, M5) is computed by us. The server's wrapper answers every prompt from the teacher's recorded choices, never by default. NEEDS SERVICE. |
| The CLI's version must equal the plugin's version on that Moodle; the check runs before anything else | `gitsync_src/classes/external/get_question_list.php:145-153` | We keep one pinned gitsync checkout per supported plugin version. Test connection (M1) reads the site's version from the mismatch error and picks the matching checkout. Only an unsupported version is shown to the teacher. |
| Moodle 5+ has no course, category or system question banks; you sync a **question-bank activity** (a cmid), and a course can hold several | `research_gitsync.md` §1 "Contexts" | The link wizard (M2) asks for the course, then, on Moodle 5, for which of its question banks. One link = one Moodle question bank. |
| No gitsync function lists courses or question banks | `research_gitsync.md` §1 | The picker lists courses only if the admin added Moodle core listing functions to the service (names UNVERIFIED). Otherwise, and always as an alternative: "Paste the address of the question bank page", verified with `get_question_list(contextonly)`, which returns the course and bank names. |
| Categories = directories under `top/`, each with a `gitsync_category.xml` holding the real Moodle path; category renames and moves count as new categories | `research_gitsync.md` §1 "Directions…" | Browse by the category names in those files (M8). In a linked part, categories can be added but not renamed or moved in v1 (QS6). |
| A file's path is its identity: renaming or moving a file = a new Moodle question, and the old one is orphaned. Moving a question between categories *in Moodle* does not move its file | `research_gitsync.md` §1, §4 | Rename = change the question's name only (M8.3). Move = an explicit action with its consequence spelled out. A category that differs between Moodle and the bank is shown as a note, not silently "fixed". |
| Import refuses the whole run if any Moodle version differs from the last import/export | `import_repo.php:1162-1185` | A blocking banner on the Send preview: "Bring from Moodle first" (M4). |
| Import sends only files whose last commit differs from the last one sent; each becomes a new version of the same Moodle question; a file with no record becomes a new question | `doc/processdetails.md`; `import_repo.php:819-831` | Preview groups: Updated / New in Moodle. "Not changed" is folded away. |
| After a Bring, the next Send re-sends the brought questions once as new versions, "they might not have been changed but we have no way of knowing" | `doc/processdetails.md` "On Import" | An honest preview group: "Came from Moodle last time; Gitsync sends them back once as a new version, unchanged". |
| A question that fails is skipped and the run continues ("… not imported."); successes are written one by one to a temp record, so a re-run creates no duplicates | `import_repo.php:848-891`; `research_gitsync.md` §1 | A partial result (M4 "Some didn't go") with **Send the rest**. Stop = "stop after this question". Progress counts that temp record (ESTIMATE that it works as a progress source). |
| "Imported but has validation issues": Moodle adjusted a question while importing it | `import_repo.php:886-889` | A result line: "Moodle adjusted 1 question while importing it. Bring from Moodle to see what changed." |
| Export overwrites every linked file, adds files for questions new in Moodle, drops records for questions gone from Moodle, and needs the user to review and commit | `doc/processdetails.md` "On Export" | Bring = a draft the teacher reviews (M5, Flow 12). |
| Deletion is never automatic: separate script, one question at a time. Questions used in quizzes are hidden, not deleted | `import_repo.php:930-975`; `research_gitsync.md` §1 | M6 Removals, a separate confirmed step. |
| A question removed from the bank but kept in Moodle drops out of the link record at the next send; the next export brings it back as new | `doc/processdetails.md` (import: "Remove from manifest"; export: "Export all questions in Moodle but not in manifest"). Code path not traced: UNVERIFIED | M6 says so plainly: "If you keep it in Moodle, it comes back into your bank the next time you bring from Moodle." |
| Needs a clean working tree and commits itself | `research_gitsync.md` §1 | Sync runs on a fresh copy of the bank's current versions, never on a draft. Bring commits to a new draft branch. Send commits the updated link record (9.1 flag: a bookkeeping commit to main). |
| `usefragments` stores compact STACK files; `useyaml` stores YAML | `research_gitsync.md` §1 "Formats" | Both stay off: the bank holds import-safe XML only. A Bring draft also passes through `make_import_safe()`. Not a UI choice; never shown. |
| A Moodle question bank that has never been opened has no categories yet (`categoryerrornew`) | `get_question_list.php:194-216` | An M7 error with the fix in teacher words: "Open that question bank in Moodle once, then try again." (that opening creates it: UNVERIFIED; the code comment implies it) |
| Link record for another site ("Manifest file is for the wrong Moodle instance") | `import_repo.php:404` | M7 error: the link points at another site. |
| Every question type syncs, not only STACK | `research_gitsync.md` §1 (exports "every question") | Non-STACK questions appear in the bank view-only (M8.5, QS11). |

---

## 2. The model behind the screens

### 2.1 Three nouns, two verbs

| Thing | Teacher word | Whose | Where it lives | Technical |
|---|---|---|---|---|
| A Moodle site plus your key for it | **your Moodle** ("moodle.your-school.example, connected") | the person | Settings → Moodle; key encrypted in our database (D8 pattern) | site URL + web-service token for the `qbank_gitsync_ws` service |
| One part of a bank tied to one Moodle question bank | **link** ("Linked to *Linear algebra 2026*") | the bank: every collaborator sees it | in the bank, as gitsync's committed record | a sync root + manifest (`<instance>_<level>_<name>_question_manifest.json`) |
| Bank → Moodle | **Send to Moodle** | whoever presses it, with their own key | — | `importrepotomoodle.php` |
| Moodle → bank | **Bring from Moodle** | as above | lands as a draft | `exportrepofrommoodle.php` (first time on an empty part: `createrepo.php`) |
| Delete in Moodle what the bank removed | **Remove from Moodle** (M6) | as above | — | `deletefrommoodle.php` |

**A bank with one link** (the newcomer's case) never shows the word "part": the link line simply says "Linked to
*Linear algebra 2026*". **A bank with several links** (a Moodle 5 course with two question banks, say) shows each
linked part as a top-level group named after its Moodle question bank (M8). No new noun is introduced for "part".

### 2.2 Per-question Moodle states

The answer to "is this question in Moodle, and which version?", computed per question per link. Three sources:
- the committed link record (which file is which Moodle question; last version sent and brought);
- the bank's own history (when each file last changed);
- the last Moodle check (`get_question_list`: every question in that Moodle question bank with its version).

| State | Teacher words (badge) | Colour role | Means | Computed from | Next step offered |
|---|---|---|---|---|---|
| In step | **In Moodle** | muted text, no fill | Moodle has the bank's current version | record: last commit sent = file's last commit; check: Moodle version = last sent/brought | — |
| Changed here | **To send** | `draft` | the bank has a newer version than Moodle | file's last commit ≠ last commit sent | Send to Moodle |
| New here | **New · not in Moodle yet** | `draft` | no Moodle question yet | file has no record entry | Send to Moodle |
| Changed in Moodle | **Changed in Moodle** | `warning` | someone edited it in Moodle since the last sync | Moodle version ≠ last imported and ≠ last exported | Bring from Moodle |
| Changed in both | **Changed in both** | `danger` | both sides moved; gitsync will refuse to send | both of the above | Bring from Moodle, then choose (M5) |
| Only in Moodle | **Only in Moodle** | muted, row in italics | Moodle has it, the bank doesn't | in the check, not in the record | Bring from Moodle |
| Removed here | **Removed · still in Moodle** | muted, struck title | removed from the bank, still in Moodle | record entry, no file | Review removals (M6) |
| Not checked | **Moodle not checked** | muted | we have no live answer (site unreachable, key missing) | no check, or a failed one | the reason, with one way out |

Rules:
- **Drafts never sync**, so a draft has no Moodle state of its own. A question with a draft open shows the state of
  its bank version, plus the synthesis's "Draft" badge. Send always uses the bank's current version.
- **Bank-side states are known without Moodle** (from the record and the history). **Moodle-side states are only as
  fresh as the last check.** Every place that shows them also shows "Moodle checked 4 min ago ↻". There is never a
  "live" claim.
- A check is one Moodle call per link. It runs when the Questions page or M3 opens (at most once a minute per link,
  ESTIMATE of a sensible throttle) and on ↻. It never runs on a timer in the background. Checking uses no AI and is
  never charged.
- **Moodle's version numbers are not the bank's.** The bank says "version 3"; Moodle may be at version 7 after
  edits and re-sends. Plain screens never mix the two. M4 results and the expert's "Open in Moodle" line show both,
  labelled: "Bank version 3 · Moodle version 7".

---

## 3. Navigation changes

- **Still two places** (Questions, Materials). Moodle is a view **of a bank**, not a third place in the top bar.
- **Routes added:**

| Route | View |
|---|---|
| `/settings/moodle` | M1 Your Moodle sites (part of S16) |
| `/b/{bank}/moodle` | M3 The bank and Moodle (status, Send, Bring, history) |
| `/b/{bank}/moodle/link` | M2 Link wizard |
| `/b/{bank}/moodle/send`, `/b/{bank}/moodle/bring` | M4, M5 (preview → progress → result are states of one route, like Plan/Build/Review) |
| `/b/{bank}/moodle/removals` | M6 |
| `/b/{bank}/moodle/changes/{draft}` | M5's review of the Bring draft |

  Linked banks use `?link={id}` when they have more than one link. The id is server-side; no path reaches the browser.
- **The way in:** the Moodle chip on S5 (only when linked or detected), the road's last step on S6, "Send to Moodle"
  as S6's primary when the question is "To send", Settings → Moodle, and Ctrl+K ("Send to Moodle", "Bring from
  Moodle", "Check Moodle now", "Connect a Moodle site").
- **Top bar:** while a send or bring runs, a **SyncChip** sits left of the run pill: `⇄ Sending to Moodle · 12 of
  40  [■ Stop]`. When it finishes it shows `✓ Sent to Moodle` for 6 s, or `⚠ 2 didn't go · See` until opened. It
  is separate from the run pill: an agent run and a sync can both be going, and the pill's Stop must keep
  meaning "stop the assistant".
- **No new keyboard shortcuts.** Ctrl+. still stops the assistant only. A sync's Stop is a button (QS13).

---

## 4. The screens

### M1. Connect a Moodle site (Settings → Moodle; also opened inline from M2)

```
+-------------------------------------------------------------------------------------------------------------------+
| Settings     AI access · Assistant · Question defaults · Banks · [Moodle] · Workspace · Language · Account        |
|-------------------------------------------------------------------------------------------------------------------|
| Your Moodle sites                                                                                                 |
| Connect your school's Moodle once. Then you can send questions to a course and bring changes back, without       |
| downloading files. Your Moodle needs a free plugin called Gitsync, set up by your Moodle administrator.          |
|                                                                                                                   |
| ┌───────────────────────────────────────────────────────────────────────────────────────────────────────────┐    |
| │ moodle.your-school.example   ✓ Connected · Gitsync 1.2.1 · key added 3 Oct, ends 31 Dec                    │    |
| │ Used by: Linear algebra ⇄ Linear algebra 2026                       [ Test ] [ Replace key ] [ ⋯ ]         │    |
| └───────────────────────────────────────────────────────────────────────────────────────────────────────────┘    |
| [ + Connect a Moodle site ]                                                                                       |
|                                                                                                                   |
| Moodle import pages (for downloading instead)                                                                    |
| Linear algebra 2026 · https://moodle.your-school.example/question/bank/importquestions/…   [ Edit ] [ ⋯ ]         |
+-------------------------------------------------------------------------------------------------------------------+
```

**+ Connect a Moodle site** opens this sheet:

```
┌ Connect a Moodle site ───────────────────────────────────────────────────────────────────────────────────────┐
│ 1  Your Moodle's address                                                                                      │
│    [ https://moodle.your-school.example                                       ]                                │
│    The address you use to log in, up to the first "/" after the name is enough.                              │
│                                                                                                               │
│ 2  Your Moodle key                                                                                            │
│    A Moodle key lets [App] send and bring questions in the courses where you can already edit questions.     │
│    Only your Moodle administrator can make one. Your administrator may call it a "web service token".       │
│    ▸ What to ask your administrator                                       [ Copy a message for them ]        │
│    [ paste the key here                                                       ]                                │
│    It ends on (optional, your administrator will tell you)  [ 31 Dec 2026 ]   We'll remind you a week before. │
│                                                                                                               │
│    Keys are encrypted. Once saved, a key is never shown again, here or anywhere.                             │
│    You can delete it here at any time, and your administrator can cancel it in Moodle.                      │
│                                                                                                               │
│ ▸ My Moodle doesn't have Gitsync, or I can't get a key: download files for Moodle instead                    │
│                                                                           [ Cancel ]   [ Test and save ]      │
└───────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**"What to ask your administrator" (folded; the same text the copy button copies):**

```
Subject: Gitsync access for my STACK questions

Hello,

I write STACK questions with [App] and would like to send them to my Moodle courses and bring changes back, using
the Gitsync plugin made by the STACK team (University of Edinburgh and The Open University):
https://github.com/maths/moodle-qbank_gitsync

Could you please:
1. Install the plugins "qbank_gitsync" (version 1.2.1) and "qbank_importasversion", if they aren't installed yet.
2. Enable web services and the REST protocol, and the "qbank_gitsync" external service with file upload.
3. Allow my account ([your Moodle username]) to use that service, with a role at system level that has
   webservice/rest:use and the four qbank/gitsync capabilities, and create a web service token for my account
   for that service. Gitsync's setup guide: https://github.com/maths/moodle-qbank_gitsync/blob/main/doc/webservicesetup.md
4. If possible, limit the token to [App]'s server address, [our server address], and give it an end date.

What the token allows: listing, exporting, importing and deleting questions in the courses where my account can
already edit questions. [App] stores it encrypted, never shows it again, and I can delete it at any time.

Thank you.
```

Notes on that message:
- The plugin names, capabilities, service name and the security advice (limited lifespan, IP restriction) are
  GITSYNC FACTs (`research_gitsync.md` §1 "Web service setup").
- **"Version 1.2.1" must be generated** from the versions we support, never hard-coded.
- **"In the courses where my account can already edit questions"** rests on two things: the import code checks
  question-edit permission (`research_gitsync.md` §1 "Capabilities"), and the memory note (2026-09) says a token on
  the teacher's own account reaches exactly the courses that account can edit. It is **UNVERIFIED for today's
  code** and must be tested on a real site before this sentence ships.
- **The token is asked for the teacher's own account**, not gitsync's suggested `ws-gitsync-user` with Manager
  rights. That keeps its reach to the teacher's own courses. Some admins will prefer the dedicated user; both work
  for us.
- `[our server address]` depends on hosting (UNVERIFIED until deployed).

**Optional fifth line**, shown only if Michele confirms the functions:

> "5. Optionally, add the functions core_enrol_get_users_courses and core_course_get_contents to that service, so I
> can choose my courses from a list instead of pasting addresses."

The function names are **UNVERIFIED** (`research_gitsync.md` §1). Leave the line out until they are checked.

**Test and save: what it does.** One call to `qbank_gitsync_get_question_list` with `contextonly=1`. The version
check runs before anything else in that function (`get_question_list.php:145-153`), so the one call tells apart
"key refused", "no Gitsync", "Gitsync, but another version" and "works". A permission error on the system context
(the teacher has no system question bank) **counts as success**: the key and the plugin both answered. ESTIMATE
that every Moodle version answers this way; to be tested.

**States** (the sheet's button area, then the row):

| State | Copy | Way out |
|---|---|---|
| Testing | Three lines that tick in turn: "Reaching moodle.your-school.example… · Checking your key… · Checking Gitsync's version…" | Cancel |
| Works | "✓ Connected. Gitsync 1.2.1. Saved and encrypted." The key field empties into the row. | → back to where the sheet was opened (M2 continues by itself) |
| Address wrong | "We couldn't find a Moodle at moodle.your-scool.example. Check the address you use to log in." | edit the address |
| Not a Moodle | "That address answers, but it isn't a Moodle site we can talk to. Use the address you log in to Moodle with." | edit |
| Site unreachable | "moodle.your-school.example isn't answering. It may be down, or only reachable from your school's network: if so, your administrator needs to let [App]'s server in." | [Try again] |
| Web services off | "Your Moodle doesn't accept outside connections yet. Your administrator needs to turn on web services (step 2 of the message)." | [Copy the message again] |
| Key refused | "Moodle didn't accept this key. It may be mistyped, cancelled or for another service. Copy it again, or ask your administrator for a new one." | edit |
| Key expired | "This key ended on 30 Sep. Ask your administrator for a new one." | [Copy the message again] |
| Not from our server | "Moodle accepted the key, but not from [App]'s server. Your administrator limited it to another address: ask them to add [our server address]." | [Copy the message again] |
| No Gitsync | "Your Moodle doesn't have Gitsync, or this key isn't for it. Your administrator needs step 1 of the message. Until then you can download questions for Moodle." | [Copy the message again] · [Download instead] |
| Version we don't support yet | "Your Moodle has Gitsync 1.3.0. [App] works with 1.1.0 to 1.2.1 today. We add new versions as they come out; we've been told about this one. Your key is saved; you'll be able to send as soon as we support it." | [Download instead] |
| Version too old | "Your Moodle has Gitsync 1.0.0, which [App] no longer supports. Ask your administrator to update it to 1.2.1." | [Copy the message again] |
| Site policy | "Moodle wants your account to accept the site policy first. Log in to Moodle once, accept it, then test again." (error code UNVERIFIED) | [Test again] |
| Our check failed | "Something went wrong on our side while testing. Your key wasn't saved." | [Try again] |

- Every error has **▸ Technical details**: Moodle's own message verbatim, its error code, the URL called (never the
  key).
- The version numbers in the copy are ILLUSTRATIVE.
- Moodle's exact error codes for an expired key and an IP restriction are **UNVERIFIED**. They map to plain
  categories, and an unknown code falls back to "Moodle said: *…*".

**The row afterwards** (KeyRow pattern): works · ⚠ ends in 5 days · ✗ expired · ✗ refused today · testing ·
being replaced.
- **Replace key**: the old key is deleted only after the new one passes its test (E12).
- **⋯ → Remove this site**: "Remove moodle.your-school.example? Links stay in your banks for colleagues; you won't
  be able to send or bring until you connect it again. Delete the key in Moodle too: ask your administrator."

**Expiry reminder:** a banner on the next page load from 7 days before the date, never during an agent run:
"Your Moodle key for moodle.your-school.example ends on 31 Dec. [Replace it]".

### M2. Link a bank to Moodle

Opened from: the S5 Moodle chip ("Link to Moodle", shown once a site is connected or on any bank's ⋯ menu),
Settings → Banks, M3's empty state, or "Fill it from a Moodle course" in setup (S2, 6.1).

```
+-------------------------------------------------------------------------------------------------------------------+
| ← Back   Link Linear algebra to Moodle                                                                            |
| ●───────●───────○───────○        Moodle site · Course · Question bank · Check and link                            |
|-------------------------------------------------------------------------------------------------------------------|
| Which course?                                                                     moodle.your-school.example ▾    |
| [ Search your courses…                     ]                                                                      |
|  ◉ Linear algebra 2026                     LA-2026          you can edit questions here                          |
|  ○ Geometry and algebra (Engineering)      GEO-ENG-26                                                             |
|  ○ Linear algebra 2025 (archive)           LA-2025                                                                |
|                                                                                                                   |
|  ▸ My course isn't listed: paste the address of its question bank page instead                                   |
|                                                                                            [ Back ]  [ Next ]     |
+-------------------------------------------------------------------------------------------------------------------+
```

**Step 1, Moodle site:**
- One connected site: skipped, shown in the corner menu.
- None: the M1 sheet opens in place, and the wizard continues when it works.

**Step 2, course:**
- A list, when Moodle lets us list courses (NEEDS SERVICE; the core functions are UNVERIFIED).
- Otherwise the paste field opens by itself:

  ```
  Paste the address of the course's question bank page
  [ https://moodle.your-school.example/question/edit.php?courseid=212          ]
  How do I find it? ▸  ("In Moodle, open your course → More → Question banks, open the bank, then copy the
                        address bar.")
  ✓ Found: Linear algebra 2026 · question bank "Linear algebra 2026 course bank"
  ```

  The address is read leniently (course id, or the question bank's id on Moodle 5) and **always confirmed** with one
  `get_question_list(contextonly=1)` call, which returns the course and bank names (`research_gitsync.md` §1).
- Which address forms each Moodle version uses is **UNVERIFIED**. Moodle 5's menu wording ("More → Question
  banks") is **UNVERIFIED** too and must be checked on a Moodle 5 site before the copy is final.

**Step 3, question bank** (Moodle 5+ only; skipped on 4.x, where the course's own bank is the target):

```
| Which of the course's question banks?                                                                             |
|  ◉ Linear algebra 2026 course bank        shared question bank · 57 questions                                    |
|  ○ Quiz: Week 3 test                      this quiz's own bank · 8 questions                                     |
|  Moodle 5 keeps questions in question banks inside a course. Link one bank here; you can link another later.     |
|  ▸ Only one category of it (advanced)                                                                             |
```

- "Shared" vs "this quiz's own bank" mirrors Moodle 5's two kinds as described in `research_gitsync.md` §1. Moodle's
  own labels are **UNVERIFIED**.
- **Only one category** maps to gitsync's subcategory option (`-s`). It is offered from the categories the bank
  already knows, because no gitsync call lists Moodle's categories (`research_gitsync.md` §1).

**Step 4, check and link.** One Moodle call, then one of five cases, each with its own copy and primary:

| Case | What the teacher sees | Primary |
|---|---|---|
| **Bank part empty, Moodle has questions** (the most common first link) | "*Linear algebra 2026 course bank* has 57 questions in 6 categories. We'll bring them into your bank as a draft, so you can look before they're added. Nothing changes in Moodle." | **Bring 57 questions** → Flow 12 (first time = `createrepo`, onto a draft branch) |
| **Bank has questions, Moodle bank empty** | "Moodle's bank is empty. Linking now and sending puts your 21 questions there as new questions, in the same categories." | **Link and preview the send** → M4 |
| **Both have questions** | "Both your bank and Moodle's *Linear algebra 2026 course bank* have questions. Linking them directly would create a second copy of every question in Moodle. The safe way: bring Moodle's questions into a new part of your bank first, then compare the two and keep the newer of each." | **Bring Moodle's into a new part** · secondary: Choose another question bank · ▸ "Why not just match them?" ("We can't yet tell for sure which Moodle question is which of yours. Getting it wrong would overwrite the wrong question.") |
| **Both empty** | "Linked. New questions you add to this part go to Moodle when you send." | **Done** |
| **The bank already has a link record for this bank** (e.g. set up by a colleague or with Gitsync on someone's computer) | "This bank is already linked to *Linear algebra 2026 course bank*. [Use this link]" | **Use this link** |

**A native (not-yet-Moodle-shaped) bank** with questions, cases 2 and 3:

> "Your bank is arranged in a way Gitsync can't send yet. We can rearrange it into Moodle's categories, as a draft
> you check first. Your questions don't change, only where they're kept. [Show me the rearrangement]"

This is QS10 and depends on the new bank structure. NEEDS SERVICE.

**A bank with `top/` but no committed link record** (someone ran Gitsync on their own computer, where the record is
gitignored by default, `research_gitsync.md` §1 "Manifest files"):

> "This bank has been kept in step with Moodle from someone's own computer. The record of which question is which in
> Moodle isn't in the bank, so linking from here would create copies. Ask whoever runs Gitsync to add the record to
> the bank (▸ how), or bring Moodle's questions into a new part instead."

**Several links per bank (QS1).** Recommended for v1:
- **Yes, several links, one per part.** For example, two Moodle 5 question banks of one course become two parts.
- **A part may also have "send-only copies"**: the same part sent to a second site or course, for example a test
  Moodle and the live one.
- **Bring only from the part's main link**, so two Moodles never pull one question two ways.

gitsync supports several record files side by side, one per site and context (`research_gitsync.md` §4, "two
sites with two manifests").

Settings → Banks shows:

```
| Linear algebra   ⇄ Linear algebra 2026 course bank · moodle.your-school.example   send and bring   [ ⋯ ]           |
|                  → Test copy · moodle-test.your-school.example                     send only        [ ⋯ ]           |
|                  [ + Link another Moodle question bank ]                                                          |
```

**Unlink** (⋯): "Unlink *Linear algebra 2026 course bank*? Nothing is deleted, in your bank or in Moodle. The link's
record is removed from your bank, so sending again later would create copies. [Unlink] [Cancel]". This is a
confirm dialog, because it is hard to undo.

### M3. The bank and Moodle (the sync home)

```
+-------------------------------------------------------------------------------------------------------------------+
| [◇ App]  Linear algebra ▾   Questions   Materials        [ + New question ]   ( ⇄ chip only while syncing )  ?  (M) |
+-------------------------------------------------------------------------------------------------------------------+
| ← Questions   Linear algebra ⇄ Linear algebra 2026 course bank          moodle.your-school.example · Moodle checked 1 min ago ↻ |
|-------------------------------------------------------------------------------------------------------------------|
|  ┌ SEND TO MOODLE ──────────────────────────────┐   ┌ BRING FROM MOODLE ─────────────────────────────┐           |
|  │ 3 questions changed in your bank             │   │ 1 question was changed in Moodle               │           |
|  │ 1 new question isn't in Moodle yet           │   │ 2 questions are only in Moodle                 │           |
|  │ ⚠ Moodle has newer edits to 1 of them:       │   │                                                │           |
|  │   bring those first.                         │   │ They arrive as a draft you look at first.      │           |
|  │ [ Preview the send ]                         │   │ [ Preview what comes in ]                      │           |
|  └──────────────────────────────────────────────┘   └────────────────────────────────────────────────┘           |
|                                                                                                                   |
|  Removed from your bank, still in Moodle: 1   [ Review removals ]                                                 |
|  Drafts are never sent: 2 questions have drafts; Moodle gets their bank version.                                 |
|                                                                                                                   |
|  ▸ History   Sent 4 · 3 Oct 10:42 · Michele    Brought 2 · 1 Oct 16:05 · Ana    Sent 21 · 28 Sep · Michele         |
|  ▸ Download a file instead (one-off import in Moodle)                                                             |
+-------------------------------------------------------------------------------------------------------------------+
```

Counts, names and dates are ILLUSTRATIVE.
- **Primary:** whichever card has something to do. When both do and Moodle has newer edits, **Preview what comes in**
  is filled and the send card says why it waits. When nothing has changed: no primary; "✓ In step with Moodle.
  Checked 1 min ago."
- **Several links:** a link picker replaces the title ("Linear algebra 2026 course bank ▾"). Send-only copies show
  only the Send card.
- **Not connected** (a colleague's link, your key missing): both cards are replaced by "This bank is linked to
  *Linear algebra 2026 course bank* on moodle.your-school.example. To send or bring from here, connect that site with
  your own Moodle key. [Connect moodle.your-school.example]". The status column still shows bank-side states.
- **Loading:** "Asking Moodle what it has…" with skeleton counts. Bank-side counts show first; they need no Moodle.
- **History** (NEEDS SERVICE: a sync log per link): each row opens its result (M4/M5 result view). A sync someone
  ran with Gitsync outside [App] shows as "Changed outside [App] · 30 Sep", inferred from a record commit we didn't
  make.
- **Tablet:** the cards stack, Bring first when it is the primary.

### M4. Send to Moodle: preview, progress, result

**Preview.** Groups are listed in this order, empty groups hidden, all folded except the first two.

```
+-------------------------------------------------------------------------------------------------------------------+
| ← The bank and Moodle   Send to Moodle                                     Moodle checked just now ↻              |
|-------------------------------------------------------------------------------------------------------------------|
| From: Linear algebra, the bank's current versions           To: Linear algebra 2026 course bank                   |
|                                                                 moodle.your-school.example · Gitsync 1.2.1        |
|-------------------------------------------------------------------------------------------------------------------|
| ▾ Updated in Moodle (3): each becomes a new version of the same Moodle question                                  |
|     Determine a cartesian equation of the plane     U07 – Planes        bank v3 → Moodle   [ What changed ]      |
|     Ax=0 admits non trivial solutions                U04 – Systems       bank v4 → Moodle   [ What changed ]      |
|     Determine parameter for invertible matrix        U04 – Systems       bank v2 → Moodle   [ What changed ]      |
| ▾ New in Moodle (1)                                                                                               |
|     Factorise a monic quadratic (randomised)         on-demand           a new Moodle question in this category   |
| ▸ Moved to another category (1): Moodle gets a new question; the old one stays until you remove it               |
| ▸ Sent back unchanged (5): came from Moodle last time; Gitsync sends them once more as a new version             |
| ▸ Not sent (2): drafts never go to Moodle; Moodle keeps the bank's current version                               |
| ▸ Removed from your bank (1): still in Moodle; you decide about it after sending                                 |
| ▸ Not changed (48)                                                                                                |
|-------------------------------------------------------------------------------------------------------------------|
| Checks: ✓ every question has its validation tags   ✓ every question builds in STACK                               |
|                                                                                                                   |
| Quizzes that use "the latest version" of a question will use the new one; started attempts keep theirs.          |
| Sending uses no AI and is never charged.                                                                          |
|                                                [ Cancel ]   [ Send 4 questions to Linear algebra 2026 course bank ] |
+-------------------------------------------------------------------------------------------------------------------+
```

- **Primary** names the count and the target (`research_gitsync.md` §3: "the target must be shown and confirmed in
  the preview"). The count includes only Updated + New + Moved. "Sent back unchanged" is listed honestly, but its
  questions go too, so the button's count is the real total, with a hint: "4 questions, plus 5 sent back unchanged".
- **What changed:** the synthesis's section diff (E1/E6) between the version last sent and the bank's current one.
- **The quiz sentence is UNVERIFIED** (Moodle 4+ quiz slots can follow the latest version or stay on one; which one is
  the default, and whether started attempts keep theirs, was not checked today). Ship it only after checking, or
  drop it.
- **Checks** reuse E7 (missing `[[validation:x]]`, doesn't build). A failing question:

  ```
  ⚠ Factorise a monic quadratic: input ans2 has no [[validation:ans2]] tag. Moodle refuses such a question.
    [ Fix it ]  [ Send the others; this one will fail ]
  ```

  gitsync cannot skip one file inside a run; it tries it and Moodle refuses it (`import_repo.php:855-864`). So
  "send the others" is honest: the result will list it as not sent.
- **Blocking banner when Moodle has newer edits** (the button is disabled, with its reason beside it):

  ```
  ┌──────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
  │ ⚠ Moodle has newer edits to 1 question: Bilinearity Orthonormal basis (edited in Moodle since 1 Oct).        │
  │   Gitsync won't send anything until those edits are in your bank, so nobody's work is overwritten.           │
  │   [ Bring from Moodle first ]                                                                                 │
  └──────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
  [ Send 4 questions… ]  Bring Moodle's edits first
  ```

  This is gitsync's whole-run refusal (`import_repo.php:1162-1185`), not a choice we make. With **Only one category**
  chosen, only conflicts inside it block (gitsync checks the chosen subdirectory, `import_repo.php:1122-1127`).
- **Nothing to send:** "Nothing has changed in your bank since the last send. ✓ In step with Moodle." No button.
- **Someone else is sending or bringing on this link:** "Ana is sending this bank to Moodle right now. You can
  preview, and send when she's done." (one sync per link at a time; NEEDS SERVICE: a lock per link).

**Progress** (the preview is replaced; the SyncChip shows the same):

```
| Sending to Linear algebra 2026 course bank                                                       2:05  [■ Stop]  |
| ●●●●●●●●●○○○○  9 of 13                                                                                            |
|   ✓ Checked Moodle's versions                                                                                     |
|   ✓ Determine a cartesian equation of the plane        Moodle version 7                                           |
|   ✓ Ax=0 admits non trivial solutions                   Moodle version 5                                          |
|   ● Determine parameter for invertible matrix…                                                                    |
| You can leave this page; we'll keep going and tell you when it's done.                                           |
```

- One Moodle request per question (`research_gitsync.md` §1). Elapsed time only; no promise of duration.
- Large banks are slow by nature (the docs' large example has more than 1,000 questions). After 3 minutes: "Still
  sending. Big banks take a while; you can leave this page."
- **Stop:** "Stop after this question". The SyncChip and the button both turn to "Stopping after this question…".
  A re-run creates no duplicates (`research_gitsync.md` §1, the temp record). This is the standing "Stop always
  available" rule applied to syncs.

**Result:**

```
| ✓ Sent to Linear algebra 2026 course bank · 3 Oct 10:42                                                           |
|   3 updated  ·  1 new  ·  5 sent back unchanged                                                                   |
|   Determine a cartesian equation of the plane   bank v3 · Moodle version 7    [ Open in Moodle ↗ ]                |
|   Factorise a monic quadratic (randomised)      bank v2 · new in Moodle       [ Open in Moodle ↗ ]                |
|   …                                                                                                               |
| 1 question removed from your bank is still in Moodle.   [ Review removals ]                                       |
|                                                                                       [ Back to the bank ]        |
```

- **Open in Moodle ↗** goes to `question/bank/history/history.php?entryid=<id>` (the id is in the link record,
  `research_gitsync.md` §3). It opens in a new tab and needs the teacher to be logged in to Moodle there.
- The road's last step on each sent question becomes "In Moodle · 3 Oct".

**Result variants:**

| Variant | Copy | Way out |
|---|---|---|
| Some didn't go | "9 of 11 sent. 2 didn't: *Factorise a monic quadratic*: Moodle refused it: "*…*" (Moodle's words). *Ax=0…*: the connection dropped." | [Fix it] per question · [Send the rest] (a re-run sends only what didn't go) |
| Moodle adjusted one | "Sent. Moodle adjusted *Bilinearity Orthonormal basis* while importing it. Bring from Moodle to see what changed." (`import_repo.php:886-889`) | [Bring from Moodle] |
| Stopped | "Stopped by you after 9 of 13. The 9 are in Moodle; the other 4 weren't sent." | [Send the rest] |
| Someone changed Moodle between preview and send | "Nothing was sent: someone edited *U07.02* in Moodle a moment ago. Bring their edit first." (gitsync's own check runs first, `doc/processdetails.md`) | [Bring from Moodle] |
| Couldn't save the record | "The questions are in Moodle, but we couldn't save the record of this send to your bank: *GitHub's reason*. Until it's saved, the bank thinks they weren't sent." | [Try again] (NEEDS SERVICE: retry of the record commit; QS3) |
| Failed before sending anything | M7's error rows | as M7 |

### M5. Bring from Moodle: preview, the draft, choosing per question

**Preview** (from versions only, so it is fast; the full diff comes in the draft):

```
| ← The bank and Moodle   Bring from Moodle                                    Moodle checked just now ↻           |
|-------------------------------------------------------------------------------------------------------------------|
| From: Linear algebra 2026 course bank (moodle.your-school.example)         To: a draft in Linear algebra          |
|-------------------------------------------------------------------------------------------------------------------|
| ▾ Changed in Moodle (1)                                                                                           |
|     Bilinearity Orthonormal basis          U09 – Inner products     Moodle version 6 → 8                          |
| ▾ Changed in both (1): you'll choose which to keep                                                                |
|     Determine a cartesian equation of the plane   your bank changed on 2 Oct; Moodle's on 1 Oct                   |
| ▾ Only in Moodle (2): will be added to your bank                                                                  |
|     Kernel of a linear map (Moodle)          U05 – Linear maps                                                    |
|     Week 3 warm-up: true or false            U05 – Linear maps        Multiple choice · view-only in [App]        |
| ▸ Deleted in Moodle (1): stays in your bank; you choose below whether to keep it                                 |
| ▸ Not changed (52)                                                                                                |
|-------------------------------------------------------------------------------------------------------------------|
| Nothing changes in your bank until you look at the draft and press Add to bank. Nothing changes in Moodle.       |
|                                                   [ Cancel ]   [ Bring 4 questions into a draft ]                 |
```

- **Primary** names the count. Gitsync's export re-exports every linked question (`doc/processdetails.md`), so the
  progress counts all of them ("Bringing 57 of 57… only 4 changed"). That is honest about the time.
- **First bring into an empty part** (from M2): the same screen with one group, "All 57 questions, in 6 categories".
- **Progress and Stop** as M4. A stopped bring leaves no draft: "Stopped. Nothing was added; your bank didn't change."
  (an export is discarded unless it finished; `research_gitsync.md` §1 says to reset and re-run a failed export).

**The draft** (`/b/{bank}/moodle/changes/{draft}`):
- A multi-question draft is new. The synthesis's drafts are per question.
- It reuses S13's compare view per question, in Moodle's terms.

```
+-------------------------------------------------------------------------------------------------------------------+
| ← The bank and Moodle   Changes from Moodle · 3 Oct                              ● Draft · not in your bank yet    |
|-------------------------------------------------------------------------------------------------------------------|
| 4 questions · 1 needs your choice                                                       [ Add to bank ]  Choose 1 first |
|-------------------------------------------------------------------------------------------------------------------|
| ▾ Determine a cartesian equation of the plane          Changed in both                                             |
|    Your bank (2 Oct, by you)                          Moodle (1 Oct, Moodle version 6)                            |
|    Question text › second sentence  "… parallel to π" │ "… parallel to the plane π"                               |
|    Potential response tree prt2 › Node 1 › Score  1   │ 0.5                                                        |
|    ◉ Keep Moodle's   ○ Keep your bank's   ○ Open both and combine in the editor                                   |
|    Keeping your bank's: Moodle's edit stays in Moodle's history; yours goes to Moodle as the newest at the next send. |
| ▸ Bilinearity Orthonormal basis                         Changed in Moodle     [ What changed ]   ☑ take it        |
| ▸ Kernel of a linear map (Moodle)                       New from Moodle       [ Try it ]         ☑ take it        |
| ▸ Week 3 warm-up: true or false                         New from Moodle · multiple choice, view-only ☑ take it    |
| ▸ Deleted in Moodle: Rank of a 3×3 matrix               ◉ Keep it in your bank (it goes back to Moodle at the next send) |
|                                                         ○ Remove it from your bank too                            |
|-------------------------------------------------------------------------------------------------------------------|
| Checks: ⚠ Bilinearity Orthonormal basis: Moodle's copy has penalty 0.1; your default is 0. [Use 0] [Keep 0.1]     |
+-------------------------------------------------------------------------------------------------------------------+
```

The diff lines and penalty value are ILLUSTRATIVE.
- **Primary:** Add to bank, disabled with its reason until every "Changed in both" has a choice (the S10 pattern). It
  opens the S12 confirm dialog: "Add Moodle's changes to your bank? 4 questions. Each changed one gets a new version
  in your bank. [Add to bank]".
- **The default for "Changed in both" is no default.** Neither radio is pre-selected: losing either side's work must
  be a choice.
- **"Open both and combine"** opens S11 on this draft's copy, with the other side's version in Versions & compare
  (E6).
- **Unticking "take it"** leaves that question out of the draft. The bank keeps its version, and the next Send is
  blocked for it again (honest note shown).
- **Checks:**
  - E7 runs here.
  - **House-rule checks** (penalty 0) run against the user's Question defaults. They only offer; they never change
    silently.
  - Brought files pass `make_import_safe()` like every bank write (CLAUDE.md "import-safe only").
- **After Add to bank:** receipt "Moodle's changes are in your bank." The Send card notes: "5 questions came from
  Moodle; Gitsync sends them back once, unchanged, at the next send" (the GITSYNC FACT in section 1).
- **Keep as draft for later / Discard** as S10.
  - Discarding says: "Discard Moodle's changes? Your bank doesn't change. The next send stays blocked until you bring
    them again."
- **The draft is an ordinary draft:** it shows in S5 (one row per question, "Draft · from Moodle"), and the
  Concierge can talk about it.

### M6. Remove from Moodle (deletions, a separate confirmed step)

```
+-------------------------------------------------------------------------------------------------------------------+
| ← The bank and Moodle   Questions removed from your bank but still in Moodle                                      |
|-------------------------------------------------------------------------------------------------------------------|
| You removed these from your bank. They're still in Linear algebra 2026 course bank.                              |
| Choose what happens to each in Moodle. Nothing is deleted until you confirm.                                     |
|                                                                                                                   |
|  ☐ Rank of a 3×3 matrix            U04 – Systems     removed 2 Oct by you      used in 1 quiz                      |
|  ☐ Old: plane through three points U07 – Planes      removed 30 Sep by Ana     not in any quiz                    |
|                                                                                                                   |
|  Not ticked = keep it in Moodle. It will come back into your bank the next time you bring from Moodle.           |
|                                                                                                                   |
|                                                       [ Keep them all in Moodle ]  [ Delete 0 from Moodle ]       |
+-------------------------------------------------------------------------------------------------------------------+
```

- **Danger button**, disabled at 0 and naming the count.
- **"Used in 1 quiz"** comes from the quiz data gitsync can export (UNVERIFIED that `get_question_list`'s quiz
  list says which questions a quiz uses; if not, the column is left out).
- **The confirm dialog** (a dialog, because it destroys):

  ```
  ┌ Delete 1 question from Moodle? ──────────────────────────────────────────────────────────────────────────────┐
  │ Rank of a 3×3 matrix, in Linear algebra 2026 course bank.                                                     │
  │ Moodle deletes every version of it. If a quiz uses it, Moodle hides it instead of deleting it.              │
  │ This can't be undone in Moodle. Your bank's history still has every version.                                 │
  │                                                         [ Cancel ]   [ Delete 1 question from Moodle ]       │
  └──────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
  ```
- **Running:** one question at a time ("Deleting 1 of 2…"). Our wrapper answers gitsync's per-question y/n prompt
  only for the ticked ones (`import_repo.php:956`).
- **Result:** "Deleted 1. Hidden 1 (a quiz uses it)." If gitsync's output says so; that it does is UNVERIFIED.
- **"Keep them all in Moodle"** closes the step for these questions. M3 stops counting them. The note about their
  return at the next bring stays in M5's preview ("Only in Moodle").
- **Never offered:** deleting questions that are "Only in Moodle", i.e. never in the bank. Deleting something
  [App] never had is outside its job. gitsync's `deletefrommoodle` would offer those too
  (`import_repo.php:1012-1021`); the wrapper answers "n" for every one of them.

### M7. Errors during a send, a bring or a removal

Every message follows the synthesis's error rule: what happened, whether anything was lost, one way out, and
▸ Technical details (Moodle's own message, gitsync's output lines, never the key).

| Situation | Where | Copy | Way out |
|---|---|---|---|
| Key expired | M3 cards replaced; M1 row ✗ | "Your Moodle key for moodle.your-school.example ended on 30 Sep, so we can't reach your course. Nothing was sent or changed." | [Replace the key] · [Copy a message for your administrator] |
| Key refused / cancelled | same | "Moodle no longer accepts your key. Your administrator may have cancelled it. Nothing was sent or changed." | as above |
| Site unreachable | inline on M3/M4/M5 | "moodle.your-school.example isn't answering. Nothing was sent or changed. It may be down or in maintenance." | [Try again] · [Download a file instead] |
| Plugin updated to a version we don't support yet | M3 banner; M1 row ⚠ | "Your Moodle's Gitsync was updated to 1.3.0. [App] works with up to 1.2.1 today. We've been told and add new versions as they come out. Your questions are safe; meanwhile you can download files for Moodle." | [Download a file instead] |
| Plugin removed / service turned off | M3 banner | "Your Moodle no longer offers Gitsync to [App]. Ask your administrator whether it was turned off." | [Copy a message for your administrator] · [Download instead] |
| No permission on this course any more | M3 banner | "Your Moodle account can't edit questions in *Linear algebra 2026* any more. Nothing was sent or changed." | [Unlink] · [Choose another course] |
| Question bank or course deleted in Moodle | M3 banner | "*Linear algebra 2026 course bank* isn't in Moodle any more. Your bank's questions are safe." | [Link to another question bank] · [Unlink] |
| Question bank never opened (`categoryerrornew`) | M4 | "Moodle hasn't set up categories in that question bank yet. Open it once in Moodle, then try again." | [Open it in Moodle ↗] · [Try again] |
| Conflict (Moodle has newer edits) | M4 banner (above) | — | [Bring from Moodle first] |
| Partial failure | M4 result | above | [Send the rest] · [Fix it] |
| One question too big for Moodle's upload limit ("File upload problem", `import_repo.php:848-851`) | M4 result row | "Moodle refused *…* because the file is bigger than your Moodle accepts." | [Open it] (usually embedded images) |
| Link record points at another site (`import_repo.php:404`) | M3 banner | "This bank's link record is for moodle-test.your-school.example, not this site. Someone may have changed it outside [App]." | [Show the links] · [Unlink] |
| Link record missing or unreadable | M3 banner | "We can't read this bank's link record any more, so we can't tell which question is which in Moodle. Sending now would create copies." | [Bring from Moodle into a new part] · [Get help] |
| Bank changed during the sync (someone added to the bank) | M4 result | "The bank changed while we were sending. What was sent is listed; the rest goes next time." | [Preview the send again] |
| Can't save the sync record to the bank (GitHub refused or unreachable) | M4 result | above | [Try again] |
| Our sync job crashed | M4/M5 result | "Something went wrong on our side during the send. 9 of 13 questions reached Moodle before it stopped; a new send carries on without duplicates." | [Send the rest] |
| Two people at once | M4/M5 | "Ana is sending this bank right now. You can send when she's done." | [Notify me when free] (ESTIMATE of usefulness; optional) |
| Offline (browser) | top banner | "You're offline. A send that started keeps going on our side; you'll see the result when you're back." | automatic |

Moodle's exact error codes for each row are **UNVERIFIED** except `versionmismatch`, `categoryerror`,
`categoryerrornew` and `categorymismatcherror` (in `gitsync_src/classes/external/get_question_list.php`). A
classifier maps known codes to these rows. Anything unknown is shown as "Moodle said: *…*" with [Try again]
(NEEDS SERVICE).

### M8. Browsing a bank by category (layout-independent)

#### M8.1 What the list groups by

- **Categories come from the layout interface's `categories()`** (`research_gitsync.md` §4), never from folder names
  the UI parses itself.
  - On a gitsync-shaped part: the real Moodle path from each `gitsync_category.xml`.
  - On today's native layout: the layout's own category (today the top-level folder, e.g. *linear-algebra*).
  - On whatever structure comes next: whatever that layout reports.
- The UI never assumes `questions/` or `top/` (CLAUDE.md, "Two layouts"; today's code still has the two hardcoded
  in `BankLayout`, `agents/question_bank.py:239-289`).
- **Moodle's own conventions are mirrored:** the invisible `top` level is hidden, nesting is shown, and "Default for
  …" categories keep Moodle's name.

**S5 for a newcomer** (one link or none, few categories). This replaces the synthesis's S5 groups and "Folder" filter:

```
+-------------------------------------------------------------------------------------------------------------------+
| [ Search questions, idnumbers, tags…      ]  Category: All ▾   Status: All ▾   Language: All ▾        Updated 2 min ago ↻ |
| Linked to Linear algebra 2026 · Moodle: 3 to send · 1 changed in Moodle ▸                  [ Ask about your bank ] |
|-------------------------------------------------------------------------------------------------------------------|
| ☐ ▾ U07 – Planes · 4 questions                                                                       Moodle      |
| ☐   Determine a cartesian equation of the plane   TS.AL.U7.02  it · en  ● In bank · v3   30 Sep     To send     |
| ☐   Old: plane through three points               no idnumber  it      Removed · still in Moodle    —           |
| ☐ ▾ U09 – Inner products · 6 questions                                                                            |
| ☐   Bilinearity Orthonormal basis                 no idnumber  it · en  ● Draft · saved 30 Sep    Changed in Moodle |
| ☐ ▾ U05 – Linear maps · 3 questions                                                                               |
|     Kernel of a linear map (Moodle)               —            it       Only in Moodle         [ Bring from Moodle ] |
| ☐ ▾ on-demand · 6 questions                                                                                       |
| ☐   Factorise a monic quadratic (randomised)      no idnumber  en      ● In bank · v2    3 Oct     New · not in Moodle yet |
| ☐   Determine parameter for invertible matrix     no idnumber  it · en  ● In bank · v2   19 Aug    In Moodle      |
+-------------------------------------------------------------------------------------------------------------------+
```

Category names and Moodle states are ILLUSTRATIVE.
- **The Moodle column and the link line appear only when the bank has a link.** Without one, S5 is the synthesis's
  S5 with "Folder" renamed "Category".
- **Status: All ▾** gains a "Moodle" group: To send · Changed in Moodle · Changed in both · Only in Moodle · Removed.
- **"Only in Moodle" rows** are ghost rows: no checkbox, italic title, one action.
- **One category only:** no group headings at all (Moodle's "Default for …" alone is noise).

**The expert's view** (Settings → Workspace "Category tree beside the list", off by default; on by itself when a bank
has more than 12 categories or more than one level, ESTIMATE of a sensible threshold):

```
| CATEGORIES                     | [ Search… ]  Status ▾  Language ▾                                                |
| ▾ Linear algebra 2026 course   |  U07 – Planes · 4 questions · Moodle path: top/U07 – Planes                      |
|   bank ⇄                       |  …rows as above…                                                                |
|   ▸ U04 – Systems        (5)   |                                                                                  |
|   ▾ U07 – Planes         (4) ● |                                                                                  |
|   ▸ U09 – Inner products (6) ● |  ● = something to send or bring in this category                                |
| ▾ Quiz: Week 3 test ⇄    (8)   |                                                                                  |
| ▸ Not linked to Moodle         |                                                                                  |
|   ▸ on-demand            (6)   |                                                                                  |
| [ + New category ]             |                                                                                  |
```

- The top level shows the **linked parts by their Moodle question bank's name**, plus "Not linked to Moodle" when the
  bank has questions outside any link.
- **With "Show technical names"** the repo path appears in grey beside each category and row (e.g.
  `top/U07-Planes/Determine-a-cartesian-equation-of-the-plane.xml`) with the link record's file name. This is the
  only place a path appears.

#### M8.2 Category actions

| Action | Unlinked part | Linked part | Why |
|---|---|---|---|
| New category | yes | yes: "It becomes a new category in Moodle at the next send." | gitsync creates categories from new directories (`research_gitsync.md` §1) |
| Rename category | yes | **not in v1**: "Rename it in Moodle. [App] keeps showing the name it had when it was linked until it can follow Moodle's renames." (QS6) | a renamed directory = a new category and new questions; Moodle-side renames are not versioned (`research_gitsync.md` §1, `doc/todo.md`) |
| Move / nest category | yes | not in v1, same reason | same |
| Delete an empty category | yes | yes for a category never sent; otherwise not in v1 | gitsync has no category deletion |

#### M8.3 Question actions that change identity

Rename and move are **two different actions** with two different results.

- **Rename** (S6 ⋯ → Rename, or the editor's General → Question name):
  - Changes the question's name only, through the layout interface's `rename_display_name`. The stored file keeps
    its place.
  - Hint on a linked part: "Renaming keeps it the same question in Moodle: the new name arrives as a new version at
    the next send." **This replaces the synthesis's "Rename refused on a gitsync bank".**
  - NEEDS SERVICE: today's code can rename only by moving a file, and refuses that on gitsync
    (`agents/question_bank.py:2252-2280`).
- **Move to another category** (S6 ⋯ → Move to category…, or the editor's General → Category, which mirrors
  Moodle's form, where Category is the first field):
  - Unlinked part: it just moves.
  - Linked part, question not yet sent: it just moves.
  - Linked part, question already in Moodle: an inline warning under the field, then the confirm on Save:

    ```
    ⚠ This question is already in Moodle. Moving it to another category makes a new question in Moodle. Quizzes
      keep using the old one, which stays in Moodle with its students' results until you remove it.
      [ Move anyway ]  [ Make a copy in the other category instead ]  [ Keep it where it is ]
    ```

  This is QS5. The behaviour is the GITSYNC FACT "rename/move of a file = delete + new" (`research_gitsync.md` §1).
- **Moved in Moodle, not in the bank** (gitsync doesn't move the file, `research_gitsync.md` §1). After a bring, the
  category from Moodle's list differs from the bank's. The row and S6 show a note, never an automatic move:
  "In Moodle this question is in *U08 – Subspaces*." With technical names, both paths are shown. Fixing it is QS6's
  follow-up.
- **Remove from bank** (S6 ⋯; replaces the synthesis's "Delete, refused on a gitsync bank"):

  ```
  ┌ Remove "Rank of a 3×3 matrix" from your bank? ────────────────────────────────────────────────────────────────┐
  │ It leaves your bank's current versions; its history stays.                                                    │
  │ It's in Moodle too. Moodle keeps it until you remove it there: after your next send we'll ask you (nothing   │
  │ is deleted in Moodle without your say).                                                                        │
  │                                                                   [ Cancel ]   [ Remove from bank ]           │
  └───────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
  ```

  NEEDS SERVICE: a human removal done as a draft and then added to the bank, code-gated like Q3's human merge. The
  research note's "allow a delete as remove from bank; Moodle deletion at the next sync" (`research_gitsync.md` §2)
  is adopted.

#### M8.4 New questions

S7 "Save it in [ on-demand ▾ ]" becomes **Category [ U07 – Planes ▾ ]**: the same tree, with a "Not linked to Moodle"
group and "+ New category". On a linked part: "It goes to Moodle's *Linear algebra 2026 course bank* when you send."
The layout picks the file name from the question's name (the layout's `create`, using gitsync's naming rule on a
gitsync part). The teacher never types a path.

#### M8.5 Questions [App] can show but not edit

- A Bring can add other Moodle types (multiple choice, cloze…).
- They are listed with their type ("Multiple choice · view-only in [App]"), their text shown as plain HTML, and
  **no Try it, no Edit, no assistant**: "[App] keeps this question in step with Moodle but works only with STACK
  questions. Edit it in Moodle. [Open in Moodle ↗]".
- They are excluded from Test with STACK and from the assistant's bank tools.
- They still sync both ways, untouched.
- UNVERIFIED: whether `make_import_safe()` and the bank's pre-commit hook leave non-STACK XML alone. They must, or a
  Bring would fail on them.

### M9. The fallback: download and Moodle's import page

The synthesis's S14 stays as it is. What changes is when it is the main road and how the alternative is mentioned.

| Bank situation | S6 last road step | S6 primary when in the bank | S14 |
|---|---|---|---|
| No link (no Gitsync, or not set up) | **Downloaded** (as the synthesis) | Download for Moodle | as the synthesis, plus one quiet footer line, below |
| Linked, your key connected | **In Moodle** | **Send to Moodle** when "To send"; none when in step | under ⋯ "Download a file instead" and M3's fold; header note "This bank is linked to Moodle. A downloaded file imported by hand becomes a *separate* question in Moodle. [Send to Moodle instead]" |
| Linked, your key not connected (a colleague's link) | **In Moodle** (state from the record + last check if anyone's key allows; otherwise "Moodle not checked") | **Connect Moodle to send** (opens M1 for that site) | as linked |
| Detected Gitsync shape, no link record | **Downloaded** | Download for Moodle | note from M2 "kept in step from someone's own computer" |

**S14's footer, unlinked banks only, one line, never a dialog of its own:**

> "Does your Moodle have the Gitsync plugin? Then [App] can send questions straight to your course and bring changes
> back. [How it works]"

"How it works" opens Settings → Moodle with the "What to ask your administrator" fold open. Once dismissed, it
does not come back (per-viewer convenience).

The warning in the linked header is the Trieste lesson: a manual import always creates a new question (memory,
2026-09-08), so a hand-imported copy next to a synced one is a duplicate.

---

## 5. Flows

Same format as the synthesis's section 2.5: each step lists its four states.

### Flow 10. Connect Moodle and link a bank (first time)

| Step | Screen | Empty / start | Working | Error, way out | Done |
|---|---|---|---|---|---|
| 1 Ask the admin | M1 fold | "What to ask your administrator" + [Copy a message for them] | — | — | "Copied. Send it from your own e-mail." (we never send mail on the teacher's behalf) |
| 2 Connect | M1 sheet | address + key fields | three ticking lines | M1 table | "✓ Connected. Gitsync 1.2.1." |
| 3 Course | M2 step 2 | list or paste field | "Asking Moodle for your courses…" / "Checking that address…" | no listing → paste field opens · "That address isn't a course or question bank we can reach." | course chosen |
| 4 Question bank | M2 step 3 (Moodle 5) | list of the course's banks | "Reading the course's question banks…" | listing unavailable → "Paste the question bank's address" | bank chosen |
| 5 Check and link | M2 step 4 | the case's copy | "Comparing your bank with Moodle's…" | both have questions → the safe path · native bank → rearrangement (QS10) · record without link → M2 copy | link saved in the bank (a commit: NEEDS SERVICE; QS3); → Flow 12 (first bring) or Flow 11 (first send) |

### Flow 11. Send to Moodle

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Open | M3, or S6 primary "Send to Moodle" (opens M4 with that question highlighted: "This question and 3 others changed since the last send will go together.") | "Asking Moodle what it has…" | M7 | preview |
| Preview | "Nothing to send" | — | conflict banner → Flow 12 · failing checks → [Fix it] / [Send the others] · someone else syncing | button with count + target |
| Send | — | progress, Stop after this question | partial / stopped / changed-meanwhile / record not saved (M4 variants) | result; road "In Moodle"; SyncChip ✓; removals prompt if any |

**Why one question can't be sent alone:** gitsync sends everything changed under the chosen part or category
(`import_repo.php:819-831`). The preview says so instead of pretending otherwise.

### Flow 12. Bring from Moodle

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Preview | "Nothing new in Moodle since the last bring." | "Asking Moodle what changed…" | M7 | button "Bring n questions into a draft" |
| Bring | — | "Bringing 12 of 57…"; Stop | stopped → no draft · crash → no draft, [Try again] | draft *Changes from Moodle, 3 Oct*; toast "Moodle's changes are in a draft. [Look at them]" |
| Review the draft | — | per-question diffs load on opening | a question whose Moodle copy doesn't build: "Moodle's version of *…* doesn't build in STACK. [Keep your bank's] [Open it]" | choices made |
| Add to bank | disabled until every "Changed in both" is chosen | "Adding to your bank…" | as Flow 5's Add to bank | receipt; next Send is unblocked |

### Flow 13. Remove from Moodle

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Remove from bank (S6 ⋯) | dialog | "Removing from your bank…" | as Flow 5's errors | row shows "Removed · still in Moodle" |
| Next send | — | — | — | result line "1 question removed from your bank is still in Moodle. [Review removals]" |
| Review removals (M6) | nothing ticked | "Deleting 1 of 2…" | key/site errors (M7) · "Moodle didn't delete *…*: *reason*" per question | "Deleted 1. Hidden 1 (a quiz uses it)." |

### Flow 9 additions (errors and edge states)

All M7 rows, plus three more:
- **An agent asked to send or bring:** "I can't send to Moodle myself. Press Send to Moodle on the Moodle page when
  you're ready. [Open it]". The Concierge can *say* what's out of step; it never syncs (QS8).
- **Add to bank during a sync on that bank:** the Add to bank button reads "Add when the send is done". The same
  pattern as C11, so the link record and a merge never race (NEEDS SERVICE).
- **A Gitsync run outside [App]** changed the link record: M3 History shows "Changed outside [App]", and the states are
  recomputed from the new record.

---

## 6. Re-check of the concept's existing flows

Everything in `ui_synthesis.md` the decision changes, by section:

| Where | Today in the synthesis | Change | Why |
|---|---|---|---|
| §0 point 2, §2.2 road | *Plan → Build → Review → In your bank → Downloaded* | Last step depends on the bank: **In Moodle** when linked ("In Moodle · 3 Oct"; "To send" amber when the bank moved on; "Changed in Moodle" amber), **Downloaded** otherwise | Now knowable from the link record + the last check |
| §1.5, row 1 | "In Moodle" renamed "Downloaded": "We can't see your Moodle" | **Partly reversed.** Linked banks show In Moodle with "as of the last Moodle check"; unlinked banks keep Downloaded and its tooltip | The 2026-07-16 rule is reversed for the web app (Michele, 2026-10-03) |
| §1.5, last-but-one row | gitsync detected by `top/` and confirmed by the teacher | Detected from a **committed link record** through the layout interface. `top/` alone only raises M2's "kept in step from someone's own computer" note | `top/` without a record cannot be synced safely |
| S1 copy | "You try it as a student, then download it for Moodle." | "You try it as a student, then send it to your Moodle course, or download it." | — |
| S2 copy | "It is not Moodle's question bank: you move a question into Moodle by downloading it." | "It is not Moodle's question bank: you send questions to Moodle's question bank, or download them for it." | — |
| S2 gitsync confirm | "◉ Yes: renaming and deleting stay in Moodle ○ No, it's an ordinary bank" | With a record: "This bank is linked to *Linear algebra 2026 course bank* on moodle.your-school.example. [Connect that Moodle now] [Later]". Without: M2's note | Renaming and removing are now allowed (M8.3) |
| S2 cards | three cards | First card gains a link: "or fill it from a Moodle course ▸" → M1 (if needed) → M2 → first bring | A teacher's first wish is often "my questions, here" (Q13); this is the versioned version of it |
| S4 | "Optional: your Moodle import page" | "Using Moodle? ○ [Connect my Moodle] (if it has Gitsync) ○ [Just remember my import page] · Later" (one row, "Later" pre-chosen, no field shown until picked) | Keeps setup at four steps; Moodle stays optional |
| S5 | "Folder: All ▾"; groups by folder | **Category**; link line; Moodle column; Moodle statuses in the Status filter; ghost rows (M8.1) | Requirement 2 |
| S5 bulk bar | Download for Moodle, Test with STACK | **unchanged.** No bulk "send": a send is always the whole link (Flow 11) | gitsync sends per part, not per question |
| S5 empty state | "[Bring in a Moodle XML file]" | adds "[Bring them from a Moodle course]" when a site is connected | — |
| S6 primary | in bank, no draft → Download for Moodle | Linked: **Send to Moodle** when "To send", **Bring from Moodle** when changed in Moodle, none when in step. Unlinked: unchanged | "One primary, the next step on the road" |
| S6 ⋯ menu | "Rename / Delete (refused with a reason on a gitsync bank)" | **Rename** (name only) · **Move to category…** · **Remove from bank** · **Open in Moodle ↗** (linked) · Download a file instead | M8.3 |
| S6 Teacher's view | — | linked: one line "In Moodle: bank version 3 · Moodle version 7 · sent 3 Oct · [Open in Moodle ↗]" | Experts need the mapping; newcomers have the road |
| S7 | "Save it in [on-demand ▾]" | **Category [ ▾ ]** with the tree (M8.4) | — |
| S10 after Add to bank | primary becomes Download for Moodle | linked: **Send to Moodle**; receipt "Added to your bank as version 1. Not in Moodle yet. [Send to Moodle]" | — |
| S11 General | Question name · Default mark | **Category** first (as Moodle's form), then Question name with the rename hint (M8.3) | Moodle mirror |
| S12 | "Add to bank on a gitsync bank: Moodle picks this up the next time your administrator's gitsync runs." | **Removed.** Linked: receipt offers Send to Moodle. Record but no connection: "Connect Moodle to send it from here, or whoever runs Gitsync sends it." | The admin-runs-gitsync assumption is gone |
| S14 | gitsync note "questions arrive through it; the download is for a one-off" | M9 table and footer | — |
| S16 Settings → Moodle | import pages | **M1**: sites + keys, then import pages | — |
| S16 Settings → Banks | layout in words ("ordinary" / "kept in step with Moodle by gitsync") | **No layout words.** Each bank shows its links (M2's list) or "Not linked to Moodle · [Link to Moodle]" | Requirement 2: nothing user-facing depends on layouts |
| Flow 1 | step 2 gitsync confirm; step 4 import page | as S2 and S4 above; the "fill it from a Moodle course" skip path | — |
| Flow 5 | Download step ends the road | linked: a **Send** step (Flow 11) ends it, Download stays available | — |
| §2.3 cards | — | **No new card kinds.** Sync results live on M3/M4/M5, not in the assistant's conversation. A Concierge answer about sync status is an ordinary message | Keeps the conversation about the question |
| §2.3 safety card C9 | agent actions that change the bank | unchanged; additionally agents get **no** Moodle tools in v1 (QS8) | prompt injection via materials (D9) must not reach a token that can delete |
| §2.6 progress | no money during a run | syncs never show money either; "Sending uses no AI and is never charged" (true only if metered pricing never counts syncs; QS12) | — |
| §6.1 flag "Repo-agnostic risk" | — | gitsync needs only git, so it works on GitHub and Forgejo alike. The record commits go through `RepoHost` | still repo-agnostic |
| Q4 ("bank" vs Moodle's "question bank") | keep "bank" | **Revisit**: the link sentence puts both on one line ("Linear algebra ⇄ Linear algebra 2026 course bank"). Recommendation still to keep "bank", always saying "Moodle's question bank" in full and never "question bank" alone for ours | The clash is now on screen every day |
| tech_plan data model | `banks.layout 'native'\|'gitsync'` (`tech_plan.md:259`; `research_architecture.md:90, 419`) | becomes a **detected** layout id behind the layout interface, plus a `bank_links` view of the committed records; no enum of today's two layouts | Requirement 2 (flag 9.1) |

---

## 7. Glossary: additions and changes (section 4 of the synthesis)

| Technical term | Word on screen | What we tell the teacher | Where the technical word may appear |
|---|---|---|---|
| qbank_gitsync | **Gitsync** (a proper name, kept) | "A free Moodle plugin by the STACK team that lets [App] send questions to Moodle and bring changes back. Your Moodle administrator installs it." | M1, the admin message |
| qbank_importasversion | (not named on screen) | — | the admin message only |
| web-service token | **Moodle key** | "Lets [App] send and bring questions in the courses where you can already edit questions. Your administrator may call it a web service token." | M1 hint, the admin message, technical details |
| Moodle site / instance | **your Moodle** · the site's address | — | Settings → Moodle |
| context (course / module / system) | **course** · **Moodle's question bank** (on Moodle 5: one of a course's question banks) | "Moodle 5 keeps questions in question banks inside a course." | M2 |
| cmid / instanceid / courseid | (never) | — | technical names only |
| manifest | **link record** (only in rare error copy) / **link** | "Which question in your bank is which question in Moodle." | M2, M7; file name with technical names |
| sync root | (no own word; the Moodle question bank's name) | — | technical names |
| importrepotomoodle | **Send to Moodle** | "Puts your bank's current versions into Moodle. Changed questions get a new version there; nothing is deleted." | History, technical details |
| exportrepofrommoodle / createrepo | **Bring from Moodle** | "Brings Moodle's edits and new questions into a draft you look at first." | as above |
| deletefrommoodle | **Remove from Moodle** | "Deletes questions in Moodle that you removed from your bank, only the ones you tick." | as above |
| orphan | **Removed · still in Moodle** | — | — |
| question not in manifest | **Only in Moodle** | — | — |
| in sync | **In Moodle** (badge) · **In step with Moodle** (status line) | — | — |
| version conflict (import abort) | **Changed in Moodle** / **Changed in both** | "Someone edited it in Moodle since the last send. Gitsync sends nothing until those edits are in your bank." | — |
| Moodle question version | **Moodle version 7** (results and expert lines only) | "Moodle counts its own versions; they don't match your bank's." | M4 result, Teacher's view |
| questionbankentryid | (never) | — | technical names; the Open in Moodle link |
| question category | **category** | "Moodle's folders for questions. [App] shows the same ones." | everywhere |
| gitsync_category.xml / directory | (never) | — | technical names |
| plugin version mismatch | "works with Gitsync 1.1.0 to 1.2.1" | — | M1, M7 |
| layout (native / gitsync) | **(never on screen)** | — | technical names: "layout: gitsync" |

**Changed rows of the synthesis's glossary:**
- "Git repository → bank": the explanation becomes "…Not Moodle's question bank: you send questions to Moodle's
  question bank, or download them for it."
- "gitsync layout → kept in step with Moodle by gitsync": **deleted**. It is replaced by "Linked to *…*" (a link,
  not a layout).

**"Words that never appear on a normal screen"** keeps "token". The only exceptions are the M1 hint ("may call it a
web service token") and the admin message, both written for the bridge to the administrator. "manifest", "cmid",
"context" and "layout" are added to the list.

---

## 8. Design system: new and changed components (section 3.4 of the synthesis)

No new colour roles. The Moodle states reuse `draft` (to send, new), `warning` (changed in Moodle), `danger`
(changed in both), `muted` (in step, only in Moodle, removed), `success` (only on a just-finished result). Every
badge carries its word (2.8).

**New:**

| Component | Variants | States |
|---|---|---|
| **MoodleSiteRow** | — | works · ends soon (⚠ with date) · expired · refused · unsupported version · testing · being replaced |
| **ConnectMoodleSheet** | from Settings / inline from M2 | empty · testing (three ticking lines) · works · each M1 error |
| **AdminRequestNote** | folded / open | closed · open · copied ("Copied") |
| **LinkWizard** | Moodle 4 (3 steps) / Moodle 5 (4 steps) | each step: list · paste-an-address · loading · error; final step's five cases |
| **LinkLine** (S5 header, M3 title) | one link / link picker | linked · linked, not connected (colleague's link) · checking · not checked (reason) |
| **MoodleChip** (S5 header) | — | hidden (no link) · in step · n to send · n changed in Moodle · blocked (changed in both) · not checked |
| **MoodleStateBadge** (list column, S6) | the 8 states of 2.2 | static; hover shows "as of the Moodle check at 10:41" |
| **SyncCard** (M3) | Send / Bring | nothing to do · something to do (counts) · blocked with reason · unavailable (no key) |
| **SyncPreview** (M4, M5) | send / bring / first bring | loading · groups (folded/unfolded) · blocking banner · checks failing · nothing to do · someone else syncing |
| **SyncTargetButton** | — | the primary naming count and target; disabled-with-reason |
| **SyncProgress** | — | running (n of m, current question, elapsed) · stopping after this question · long-running note |
| **SyncResult** | sent / brought / partial / stopped / failed before sending / record not saved | each with its way out |
| **SyncChip** (top bar) | — | hidden · running (+ Stop) · done (6 s) · needs you (until opened) |
| **MoodleChangesDraft** (M5) | — | needs choices · ready · adding · added; per question: changed in Moodle · new from Moodle · changed in both (no default) · deleted in Moodle · not taken |
| **ConflictChoice** | — | unchosen · Moodle's · bank's · combine in editor |
| **RemovalsList** (M6) | — | none ticked · n ticked · deleting (n of m) · result (deleted / hidden / failed) |
| **CategoryTree** | inline group headings (newcomer) / side tree (expert) | collapsed · expanded · has-changes dot · linked part header (⇄) · "Not linked to Moodle" group · loading |
| **CategoryPicker** (S7, S11 General) | — | closed · open with tree · + New category inline · linked-part hint |
| **IdentityChangeWarning** (rename vs move) | rename hint / move warning | shown inline · confirmed · copy instead |
| **ViewOnlyQuestion** (M8.5) | — | non-STACK type, with Open in Moodle |
| **SyncHistoryRow** | by us / outside [App] | static, opens a result |

**Changed:**

| Component | Change |
|---|---|
| **RoadBar** | last step has two kinds: "Downloaded {date}" (unlinked) and "In Moodle {date}" (linked) with sub-states to send / changed in Moodle / not checked |
| **StatusBadge** | adds "Draft · from Moodle" and "Removed" |
| **QuestionRow** | optional Moodle column; ghost variant (only in Moodle, no checkbox); struck variant (removed) |
| **Dialog / Sheet** | adds: Unlink · Remove from bank · Delete n from Moodle · Move a synced question |
| **Banner** | adds: Moodle key ends soon · Gitsync version unsupported · link record unreadable |
| **CommandPalette** | adds: Send to Moodle · Bring from Moodle · Check Moodle now · Connect a Moodle site · Link to Moodle |
| **EditorSection: General** | adds Category (first field) and the rename hint |

---

## 9. Flags

### 9.1 Decisions and risks Michele should see

- **CLAUDE.md reversal.** "No Moodle connection, by design (2026-07-16). This codebase makes no network call to
  Moodle and holds no Moodle credentials" (`CLAUDE.md:83`) is reversed **for the web app** by today's decision.
  CLAUDE.md, the log and `agents/moodle_export.py:68-72`'s "import page only" framing need updating when this is
  built. Also: the Streamlit dev tool must never break, and the reversal is web-app only, so the dev UI keeps the
  download route unless Michele says otherwise (UNVERIFIED intent).
- **The token's power.** gitsync's docs: "It's like a manager password but less obscured … create severely limited
  lifespan tokens and/or restrict the valid IP address" (`research_gitsync.md` §1). The UI asks for an end date and
  for an IP limit, and stores the key like D8. Two further points are **not** UI:
  - gitsync takes the token from a plain-text `config.php` or the `-t` flag (`research_gitsync.md` §1). The tech
    plan forbids secrets in argv (`tech_plan.md` §4.4). The job wrapper must write a per-job config into a private
    temp folder and delete it afterwards. NEEDS SERVICE, and a security-review item.
  - Our server becomes a store of data-loss-capable Moodle credentials for many schools; the privacy notice and DPIA
    gain Moodle site URLs, Moodle usernames and keys (checklist PRV items). Sync reads questions, never student
    data, so `checklist.md` STU-7 (Moodle results) is **not** triggered, as long as nobody adds quiz-attempt
    reading later.
- **Admins may say no.** gitsync is beta (v1.2.1-beta, 2026-09-02), installed by `git clone` (a moodle.org listing
  not found, UNVERIFIED), and a site's IT may decline it. "Normally synced" may be the minority
  worldwide. That is why the fallback stays a full road (M9) and the setup never requires Moodle.
- **Version lock-step is an operations job.** Every gitsync release means a new pinned checkout on our server before
  users of that release can sync. Until then they see M7's "updated to a version we don't support yet". This needs
  a watch on gitsync's releases and an alert to Michele (an ops item to add to the checklist).
- **Bookkeeping commits to main (QS3).** After every send, gitsync updates the link record. With records committed
  (decided), that is a commit to the bank's main copy **without a draft**. It contains no question content, but it
  changes main. It can be refused by branch protection or race with an Add to bank. The recommendation is to allow
  it as a labelled "Moodle sync record" commit. A Bring, by contrast, always lands as a draft.
- **Re-send churn.** After every Bring, the next Send creates one extra Moodle version per brought question even if
  nothing changed (gitsync docs). This is honest in the preview but noisy in Moodle's history. If Moodle's export
  formatting differs from our import-safe form, the noise may be larger than "brought questions only" (UNVERIFIED
  until tried on a real site).
- **Layouts.** The tech plan's `banks.layout 'native'|'gitsync'` column (`tech_plan.md:259`) and today's two-value
  set (`agents/question_banks.py`, `BankLayout` at `agents/question_bank.py:239-289`) are the dependency requirement
  2 forbids. The UI side is clean (it only calls `categories()`, `list()`, `create()`, `rename_display_name()`,
  capability flags and `sync_roots()`). The service side needs that interface first. `verify_bank_layout()`
  (`agents/question_bank.py:310`) is still never called (TODO.md:49, 73).
- **Model-agnostic: unaffected** (no model is involved in syncing). **Repo-agnostic: kept**, since gitsync needs
  only git and our commits go through `RepoHost`. **New dependency on Moodle + gitsync** for the sync feature only;
  the product still works without them.
- **Agents and sync.** No Moodle tools for any agent in v1 (QS8). With D9 materials as a prompt-injection path,
  a tool that can delete Moodle questions must stay behind a human button.
- **Untested end to end.** PR #2's gitsync layout has never run against a real gitsync bank (TODO.md:73), and
  nobody is known to run gitsync's CLI server-side (`research_gitsync.md` §1, UNVERIFIED). A throwaway Moodle with
  gitsync should come before any mockup copy is frozen.

### 9.2 NEEDS SERVICE (what the service must add for this addendum)

1. **Moodle connections per user:** key encrypted like D8, never returned; test endpoint (M1); expiry date and
   reminders.
2. **A sync job runner:**
   - an isolated job with PHP + curl + git;
   - one pinned gitsync checkout per supported plugin version, chosen by the site's version;
   - the token given to the job through a private, per-job config file;
   - stdin answered from the recorded choices only;
   - stdout parsed into per-question results;
   - progress from gitsync's temp record;
   - Stop = after this question;
   - one sync per link at a time.
3. **A preview builder:** link record + per-file last commit + `get_question_list`. It produces the 2.2 states and
   M4/M5 groups, and caches the last check per link with its time.
4. **The layout interface** (`research_gitsync.md` §4): `detect`, `sync_roots`, `categories` with Moodle display
   names, `list`, `read`/`write` (still `make_import_safe`), `create(category, name)`, `rename_display_name`,
   capability flags, a companion-file sidecar outside `top/`.
5. **Bring into a draft:** export onto a new branch, `make_import_safe`, commit, open the review. Then the
   multi-question draft with per-question keep choices (M5), and Add to bank for it.
6. **Send from the current versions:** a fresh checkout of main, run, commit the updated link record (QS3), retry
   when the record commit fails.
7. **Removals:** a record of who removed what and when; the wrapper's per-question answers; gitsync's
   deleted-vs-hidden result.
8. **Human "Remove from bank" and "Move to category"** as code-gated drafts, like Q3's human merge.
9. **Listing courses and Moodle 5 question banks** (core functions, UNVERIFIED), and parsing pasted addresses plus a
   `contextonly` check.
10. **A sync history per link,** including changes to the record made outside [App].
11. **A Moodle error classifier** (codes → M1/M7 rows; unknown → Moodle's words).
12. **A registry of supported gitsync versions**, and an alert when a site reports a newer one.
13. **View-only handling of non-STACK questions** across list, preview, assistant tools and import-safe checks.
14. **Rearranging a native bank into Moodle's categories as a reviewed draft** (QS10), after the new bank structure
    is settled.
15. **A lock between Add to bank and a running sync** on the same bank ("Add when the send is done").

### 9.3 Open questions only Michele can answer

Each has a recommendation; the mockup draws the recommended answer.

| # | Question | Recommendation | Why |
|---|---|---|---|
| **QS1** | Several links per bank? | **Yes: one two-way link per part, plus optional send-only copies; bring only from a part's main link.** | Moodle 5 courses have several question banks; test + live sites are common; two-way pulls from two Moodles would fight. |
| **QS2** | Bring lands as a draft (branch + PR) rather than straight into the bank? | **Yes, always a draft.** | gitsync's export expects review before commit; "Changed in both" needs a choice; pressing Bring is the ask, so the no-unasked-PR rule holds. |
| **QS3** | Commit the updated link record straight to main after each send, without a draft? | **Yes, labelled "Moodle sync record", no question content.** Fallback when main is protected: a draft that is added automatically, marked as such. | A draft per send would leave the record wrong until someone clicks; gitsync's next run would then misjudge versions. |
| **QS4** | Allow "Remove from bank" on a linked part, with Moodle deletion as a later step? | **Yes** (M8.3, M6). | Matches gitsync's own workflow; the current blanket refusal (`agents/question_bank.py:2252-2280`) protects only against an unsynced delete. |
| **QS5** | Moving an already-synced question to another category: allow with the warning, or refuse? | **Allow with the warning, and offer "make a copy instead".** | It is gitsync's real behaviour; refusing would push teachers to do it by hand and get the same result less visibly. |
| **QS6** | Renaming and moving categories in a linked part? | **Not in v1.** Show Moodle's name when they differ; a later version can follow Moodle's renames. | gitsync treats them as new categories and new questions. |
| **QS7** | First link when both sides already have questions: match pairs automatically? | **No, not in v1.** Bring Moodle's into a new part, then compare by hand (Versions & compare). | Wrong matches overwrite the wrong question; the Trieste lesson says compare first. |
| **QS8** | May an agent send, bring or remove? | **No, not in v1.** The Concierge may report sync states. | Prompt-injection path (D9) to a data-loss-capable token. |
| **QS9** | Call the token "Moodle key" on screen? | **Yes**, with the "web service token" bridge in one hint and in the admin message. | "Token" is on the never-shown list; teachers already know "key" from AI keys. |
| **QS10** | Native banks: rearrange into Moodle's categories as a reviewed draft when linking? | **Yes, but only after the new bank structure is decided**; until then a native bank can link only to an empty part (first bring from Moodle). | Requirement 2: the structure is about to change; don't build a migration to a layout that may be replaced. |
| **QS11** | Keep non-STACK questions that come from Moodle, view-only? | **Yes.** | Leaving them out would make every Bring look incomplete and every Send look like it deletes. |
| **QS12** | Is syncing ever counted in metered plans? | **No.** "Sending uses no AI and is never charged." | It costs no model calls; a fee would discourage keeping Moodle in step. |
| **QS13** | Should Ctrl+. also stop a running sync? | **No.** Ctrl+. stops the assistant only; a sync's Stop is its own button. | One shortcut, one meaning; an accidental sync stop is harmless but confusing. |
| **QS14** | Which gitsync versions do we support? | **The latest two releases**, announced in Settings → Moodle. | Lock-step versions make each one an operations cost. |
| **Q4 (revisit)** | Keep "bank"? | **Keep**, always writing "Moodle's question bank" in full. | 6, last rows. |

### 9.4 Not verified in this document

- **Moodle behaviour:**
  - Moodle's error codes for an expired key, an IP restriction, a policy not accepted and web services being off
    (M1, M7).
  - Moodle 5 menu wording ("More → Question banks") and question-bank labels; the address forms for course and
    question-bank pages.
  - Core function names for listing courses and question banks.
  - That a token on the teacher's own account reaches exactly the courses that account can edit (memory note only).
  - Quiz behaviour after a new version (latest-version default; started attempts keep theirs).
  - That opening a never-opened Moodle 5 question bank creates its categories (`categoryerrornew` fix).
- **gitsync behaviour:**
  - That the test call with `contextonly=1` answers a system-context permission error after a passed version check
    on every Moodle version.
  - That the import step drops orphans from the record so a later export re-adds them (docs say so; code not
    traced).
  - That gitsync's output distinguishes deleted from hidden questions.
  - That the temp record works as a progress source.
  - That `get_question_list` says which questions each quiz uses (M6's "used in 1 quiz").
  - Whether anyone runs gitsync's CLI server-side.
  - Re-send noise after a Bring.
  - The moodle.org listing.
- **Our own code:** whether `make_import_safe()` and the bank's pre-commit hook leave non-STACK XML untouched.
- **Illustrative values:** all counts, names, dates, versions, version ranges ("1.1.0 to 1.2.1") and the server
  address.
- **Thresholds:** the throttles and thresholds marked ESTIMATE (one check a minute; the tree's automatic switch at
  12 categories).
