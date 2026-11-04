# The desktop app (Electron): plan

*Decided by Michele on 2026-10-08 (log of that day). This pauses the web-app
build; **the web app stays the end goal**. The desktop app is the same
pages and the same server, packaged for one person's computer, so
everything built here carries over to the web app and nothing is a second
code base.*

**Michele's brief:** "I want to make the desktop app, we use Electron. It
doesn't have to be fully offline: we will always need GitHub and the AI
providers' APIs. For code signing, a colleague of mine does the signing.
For the STACK-API we use IDEMS's. We use the look and the features we were
already building for the web UI. I want to do it fairly fast, keeping
quality as far as possible."

## Why it is smaller than it looks

- **The server already runs locally for one person.** It has one local
  account (`webapp/server/foundations.py`), works on the bank's clones, and
  calls `gh`. The hard part of the web-app plan is hosting (login,
  Postgres, keeping users apart); a desktop app needs none of it. It is
  today's local mode, packaged.
- **The pages are the ones we are building** (`webapp/web/`). Electron opens
  a window on the local server: same look, same features.
- **IDEMS's STACK server** is one setting (`STACK_API_URL`), so Docker goes
  away, which was the main obstacle for teachers (plan decision 46).

## What changes in earlier decisions

- Plan decision 46 (`docs/webapp_plan.md`): its recommendation was "no
  downloadable app before phase 2". Michele reverses it.
- `docs/webapp/review_resolution.md` A12.1 (the app always runs hosted) and
  A12.6 (it keeps its own copies of the banks): the desktop app works on the
  person's own clones, as the Streamlit tool and the terminal do today. Both
  stay right for the hosted web app later.

## The steps

Size: 8 steps, an estimated 3-5 working sessions. The slow ones are step 4
(getting PyInstaller to include everything) and step 7 (a clean Windows).

1. **Check IDEMS's STACK server** (done 2026-10-08, findings below). Run a handful of real bank questions
   through it and through our local STACK-API and compare the answers
   (render, validate, grade, question tests). On 2026-10-04 it did not return
   the question note ours does, so it may run another STACK version. Write
   down what differs for IDEMS (list below).
2. **Desktop mode in the server** (built 2026-10-08, `webapp/server/desktop.py`; log of that day). A new entry point
   `webapp/server/desktop.py`: settings from the user's folder
   (`%APPDATA%\...`), not `.env`; a free port and a secret per launch, so
   other programs on the machine can't use the server; serves the built pages
   (MathJax included); logs in the user's folder. Tests in the same change.
3. **First run and Settings** (React, same design system; a mockup of every
   state first, per the design rule: done 2026-10-08, flow 14 of the web
   mockup. Decided: one AI provider or none; Start a new bank included;
   long question tests split silently. Built 2026-10-08, log of that day). AI keys, stored in Windows Credential
   Manager, not a file; GitHub sign-in from the app (`gh`'s browser login);
   banks: clone one from GitHub or pick an existing folder (writes the
   banks list in the user's folder); STACK: IDEMS's address preset. The
   server's Settings routes don't exist yet ("NOT HERE YET" in
   `webapp/server/app.py`).
4. **Package Python, git and gh** (done 2026-10-08: `packaging/`, 199 MB; log of that day). PyInstaller for the server and the agents,
   with every file they read at run time (prompts, cheat-sheets, reference
   material: the exact list has to be found). MinGit and `gh.exe` inside the
   app: `agents/question_bank.py` calls `gh` in 18 places, so nobody installs
   anything.
5. **The Electron shell** (built 2026-10-08: `desktop/`, Electron 44.7; `cd desktop && npm install && npm start` runs it on this project's server; tested by `tests/test_desktop_shell.py`; log of that day). Starts the server, waits for it to answer, opens
   the window, stops the server on quit. One copy open at a time. Outside
   links open in the browser (GitHub, the Moodle import page). "Download for
   Moodle" opens a Save As dialog. The window may only visit the local
   server, and pages have no access to Node.
6. **Installer and signing** (built 2026-10-08: `python packaging/build_app.py`
   builds everything into a 172 MB per-user installer; how-to for the
   signing colleague in `docs/desktop_signing.md`; log of that day).
   electron-builder makes an unsigned Windows
   installer. Since 2026-10-13 it is the assisted kind (issue #3): the person
   picks the install folder and whether to start the app at the end; it
   stays per user, with no administrator prompt (`desktop/installer/installer.nsh`). A short how-to for Michele's colleague listing what to sign:
   the installer, the app's exe, and the Python server's exe too (unsigned
   PyInstaller exes are often flagged by antivirus).
7. **Testing.** An automatic test of the packaged app with the stand-in
   server (no keys, no GitHub), at desktop width. Then a run in **Windows
   Sandbox** (a clean Windows), as a colleague would see it: install, first
   run, browse, edit, Check with STACK, Add to bank on a test bank. Then one
   real build with the agents (billed: ask Michele first).
8. **Docs.** README section, log, TODO, `docs/architecture.html`.

## Left out to go fast

- **Auto-update.** At first a new version is downloaded and reinstalled.
- **Mac.** A separate build plus Apple's signing and notarisation; the
  colleague's certificate is probably Windows-only.
- **Streamlit** stays as it is.

## Risks

- IDEMS's STACK server: another STACK version, slow when it wakes up, how
  much traffic IDEMS accepts. Step 1 finds out before the rest is built.
- Size: the server folder measures 199 MB (Python and the code about 60, git
  96, gh 43); Electron 44.7's own folder measures 368 MB unpacked (step 5,
  with all its languages). Step 6 keeps English and Italian only: the
  installed app is 535 MB, its installer 172 MB.
- The window's address has a new port at every launch (the server picks it,
  step 2), so whatever the pages keep in the browser's storage is forgotten
  at the next launch: today the theme, the preview language and the "seen"
  notes (found in step 5; in TODO.md).

## Michele's answers (2026-10-08)

1. **Windows only** for the first version: yes.
2. **Who the first version is for:** Michele and colleagues who already use
   git (a colleague, Trieste). So the GitHub part of the first run (step 3) can
   stay plain: `gh`'s browser login and clone-or-pick-a-folder, without a
   guided tour for people new to git. Polishing it for teachers new to git
   comes later.
3. **Signing:** the colleague can sign several files (installer, the app's
   exe, the Python server's exe), whenever a release needs it. So we release
   when there is something worth releasing, with no fixed schedule.
4. **Installed per user** (step 6, answered 2026-10-08 after step 5): in the
   person's own folder (`%LOCALAPPDATA%\Programs`), no administrator rights
   needed, so colleagues install and update it themselves.
5. **The icon, for now** (same day): the bridge logo the pages already use,
   `webapp/web/public/favicon.svg`. Windows needs it as an .ico (several
   sizes), made from that file in step 6.

## Step 1: IDEMS's STACK server against ours (done 2026-10-08)

8 real questions from 5 banks: Trieste linear algebra U5.08, U4.10, U10.05
(matrix inputs, many variants); SRM `corolla_price` (numbers, statistics);
MOOC U16.05 and U15.A01; the test bank's quadratic MCQ with plots;
a Parsons question from the prova comune. Each one rendered, every input
validated and the question graded with STACK's own sample answers, its
question tests run, its plots fetched. `tools/compare_stack_servers.py`
runs it again (for instance after IDEMS updates the server).

**The same on both:** the question text, the inputs and their sample
answers, validation, every score, the plots, and the test results wherever
IDEMS finished (5 of 8; U15.A01 fails the same 142 of 150 checks on both,
a fault of the question, not of a server).

**Different:**

| What | Ours | IDEMS's | What it means for us |
|---|---|---|---|
| STACK version | 2026042200 | not stated; different, probably older | the evidence is the next four rows |
| Question note | returned | missing | the new pages don't use it; Streamlit's technical panel would show it blank |
| Parsons blocks | `import stack_js from` | `import {stack_js} from`; no sample answer | not yet tried in our preview |
| "Correct" icon (PRT feedback style 1) | green, larger | plain | cosmetic |
| A question with no `<specificfeedback>` | blank | raw text `[[feedback:prt1]]` in the grade reply | the student preview would show that text: our preview should send the question with an explicit one (TODO) |
| `/test` over 60 s | runs to the end | `504 upstream request timeout` | 3 of 8 questions (ours took 55 s and 38 s; the Parsons one didn't finish on ours either within the 2 minutes we gave it); ask IDEMS, or split the tests (TODO) |
| Speed, awake | render 0.1-3.6 s | 0.6-9.9 s | 2-5 times slower |
| Its home address | redirects to `sample.php` | `404` with a JSON message | nothing: "is it up?" accepts any answer |

## To tell IDEMS (not sent yet; Michele: "let's write it down to tell him")

About IDEMS's STACK server (https://stackapi-1-43834256136.europe-west1.run.app),
which the desktop app will use:

1. **The desktop app will use it.** Every author's app talks to it from
   their own computer: traffic from many addresses, not from one server of
   ours.
2. **How much traffic.** Each build makes several checks (render, validate,
   the question tests, a run per seed); a question can be checked many
   times while it is edited. Can it take that? Is there a limit we should
   respect?
3. **Which STACK version it runs, and can it match ours?** Step 1 (above)
   found it runs a different, probably older, STACK than our local STACK-API
   (`stackmaths/stackapi:2026042200`, with `goemaxima:2026042200`): no
   question note, Parsons blocks built differently, a PRT's "correct" icon
   drawn without its colour, and a blank specific feedback shown as the raw
   text `[[feedback:prt1]]`. Which image tag does it run, and can it move to
   2026042200 or later?
4. **Question tests are cut off at 60 seconds.** A `/test` that runs longer
   answers `504 upstream request timeout` (Cloud Run's request limit, we
   assume). 3 of the 8 questions we tried hit it: tests over every variant
   of a randomised question are long (240 and 390 checks: 55 s and 38 s on
   our machine). Can the limit be raised (Cloud Run allows up to 60 minutes)?
   If not, we split the tests into several calls on our side.
5. **Can it stay awake, and why is it slower?** The first call took 5.8 s
   (Cloud Run waking up). Awake, it is still 2-5 times slower than ours on
   the same question: render 0.6-9.9 s (ours 0.1-3.6 s), grade 1.5-14.8 s
   (ours 0.3-3.7 s). An author waits on it at every check. One grade call
   answered with something that wasn't JSON and worked when repeated.
6. **Open, or with a key?** If it needs a key, that key would ship inside the
   desktop app, where it can't be kept secret. We need to know which.
7. **Is it fine for this use** (EU, Belgium; no student data is ever sent:
   questions and test answers only)?
8. **The web app is still the goal.** The desktop app comes first; the
   hosting questions (README, "The web app: what hosting it will need") still
   stand for later.
