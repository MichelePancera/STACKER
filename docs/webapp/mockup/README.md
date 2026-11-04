# The web app's clickable mockup

A clickable mockup of the guided design (`docs/webapp_plan.md` §3, §3.6): every flow of §3.3 in its empty,
working, error and done states, both arrangements of the question page (guided and conversation-first), one view
(decision 45: what used to be the full view's appears only where it has something to show), and the design system
as its own page. No backend; nothing is sent anywhere.

- **Open it:** `mockup.html` in any browser (it loads fonts, MathJax and nothing else from the internet), or the
  published copy: https://claude.ai/artifact/WH1Au2LexmitFz57g9um3z (private to Michele until he shares it).
- **Find your way:** the dark bar at the top is the mockup's, not the product's. *All flows and states* lists every
  flow; *State* shows the current screen in its other states; *Notes* (the dashed blue boxes that say what is real
  and what is illustrative, off by default) and the theme are switches; *Design system* opens the tokens and every
  component state. Boxes headed *Draft for Michele to shape* or *Best guess* (dashed, always shown) mark a part of
  a screen that is not decided yet.

- **The desktop app** (flow 14, added 2026-10-08, `src/screens/desktop.js`; `docs/desktop_plan.md` step 3): starting
  and failing to start, GitHub through gh's sign-in code, banks as folders on this computer (one already cloned, or
  a copy from GitHub), AI keys kept by Windows, Ready, and Settings with STACK, GitHub and This computer. It reuses
  the web Settings' Assistants, Question defaults, Display and Language unchanged (`MK.settingsParts`). The open
  choices are flagged on the screens.

## What is real and what is made up

- **Real, measured:** the questions. Each comes from `reference/examples/`, rendered, marked and tested on the
  local STACK-API (`tools/extract_samples.py`, 2026-10-04). Every mark the preview shows, every question-test
  result and both STACK error messages are STACK's own. The marks for answers the mockup didn't measure are
  refused with a note, never guessed.
- **Shown with the house rules:** penalty 0 everywhere (the reference copies use STACK's 0.1).
- **The editor's Options** (and the standard feedback texts) come from the linear-algebra bank's own XML for U09.08
  and U07.02, since the reference `.fields` files carry none; the quadratic's file sets none, so STACK's defaults show.
  The out-of-order tree on the Design system page is U16.05's `prt_v3`, read from the MOOC bank.
- **Made for the mockup, then measured:** Draft 2 of the AI story is the quadratic question with its answer test
  switched from AlgEquiv to FacForm; it was rendered and graded on STACK like the others.
- **Your real banks:** the bank switcher also lists every bank in `question_banks.json`, read from its local clone
  (`tools/extract_banks.py`): real titles, idnumbers, tags, descriptions (from the next run), categories, git history and STACK renders; nothing marked, read-only.
- **Your real PreTeXt book:** the SRM-Textbook book (`tools/extract_book.py`, from its local clone and the SRM bank):
  chapters, exercises, tiers, answers, the checks a book needs on each mapped question, and the pull-request states
  as of 6 Oct. Its three screens (*Link a PreTeXt book*, *The book*, *Put it in the book*, plan §6.1) are a first
  proposal, flagged as a draft for Michele to shape.
- **Moodle is optional** (plan §1 principle 3 and §4, 2026-10-06): Moodle columns, chips, filters, Send and Bring,
  and Moodle's words in dialogs show only on a bank linked to Moodle (`MK.linked`, `MK.inMoodle` in `data.js`).
  A question's road ends at its bank's real destination: *In Moodle*, *In the book* for a question a linked book
  uses, or at *In your bank* when nothing uses the bank yet (Download for Moodle stays an action in the question's
  More). That last step is a best guess, flagged in one line with the hand-written road's flag, only where the
  road differs from the AI author's road to Moodle. Setup finds a link only on a bank that has one.
- **Illustrative:** people (Anna, Luca), dates, versions, Moodle states and names, requests, materials, usage
  amounts, the agents' words and thinking. Each screen's note says so.

## Files

- `src/`: the sources. `styles.css` (tokens and every component), `core.js` (state, icons), `data.js` (the pretend
  bank), `samples.js` (generated: the story's real questions), `banks.js` (generated: your real banks), `book.js` (generated: the SRM-Textbook book), `components.js` (the design system's components),
  `screens/*.js` (one file per area), `app.js` (routing, events, the mockup bar), `page.html` (the page shell).
- `build.py`: inlines `src/` into `mockup.html` (a complete page) and `dist/artifact.html` (the same without
  `<html>`/`<head>`, for publishing; ignored by git).
- `tools/extract_samples.py`: regenerates `src/samples.js` from `reference/examples/` (needs the STACK-API up).
- `tools/extract_banks.py`: regenerates `src/banks.js` from the banks in `question_banks.json` (needs the STACK-API).
- `tools/extract_book.py`: regenerates `src/book.js` from the SRM-Textbook clone (read through `git show origin/main`)
  and the SRM bank's clone. Local files only: no network, no model, no STACK-API.
- `tools/brand_mark.py`: prints the product mark's tile path (the bridge) for `MK.brandMark` in `core.js`.
- `tools/contrast_check.py`: WCAG contrast of every text and edge colour pair, both themes.
- `tools/smoke_test.py`: opens every screen in every state at 1440, 1024 and 390 px; reports script errors,
  sideways scrolling and (with `--axe`) WCAG 2.1 A/AA violations. `--only SCREEN` checks one screen.
- `tools/keyboard_test.py`: keyboard-only checks (tab order, menus with My conversations first, Ctrl+K as a
  combobox with arrow keys, the Help drawer, dialogs that give focus back to what opened them, no button in the
  editor that drops focus to the page, the book's chapter folds, row menus and pull-request dialog, Ctrl+. on a
  build and on a quick change).
- Mockup switch: a dialog that writes to GitHub (Add to bank, Save draft, Start working on this, New request,
  Keep a quick change, Moodle's changes) has a dashed *Mockup: make GitHub refuse this save* box, to draw the
  refused write: what happened, that nothing was lost, and Try again.
- `tools/walkthrough.py OUT_DIR`: clicks through the newcomer, hand-written (to Add to bank, then the question's page with its road), bank (blank chat, categories, Select
  and the bulk bar, a question's requests, a screenshot, a quick change) and tools (Ctrl+K, the editor, Materials
  from your menu and the paperclip, technical names) stories, screenshotting each step.

The tools need Python, Playwright and a local Chrome. Change a screen in `src/`, then `python build.py`, then the
tests.
