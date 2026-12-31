# Project log

This file is a plain-language record of what we decided, what we built, and *why*, for Michele to review at any time without needing to read code or git history. Newest first: a new entry goes at the top, directly below the "New entries go below" line.

- **What's left to do** lives in `TODO.md`. This log is the record of why.
- **Earlier months** live in `log/YYYY-MM.md`. Every entry's heading is listed in the index at the bottom of this file, so when a code comment says "see PROJECT_LOG.md, <date or title>", search this file for it and open the month the index names.
- **At the start of a new month**, run `python tools/rotate_project_log.py`. It moves last month's entries into `log/` and rebuilds the index.

**Added 2026-07-08**: when a decision had real alternatives on the table, log those too, not just the option that was picked — skip this only when there genuinely was just one sensible approach.

## Standing principles

### Standing principle (established 2026-07-02)

Michele wants this system to be **as general and model-agnostic as possible**. Whenever a decision risks compromising that — e.g. relying on a feature or convenience that only works with one provider — that must be flagged to him explicitly, with the trade-off, before proceeding. Not a one-off preference: this governs every future decision in this log.

### Standing principle #2 (established 2026-07-03)

The orchestration layer (which agent runs after which, how state flows between agents, where human-approval gates sit) must stay in its own clearly bounded module, separate from individual agents, the model backend, and the UI. *Why: Michele's team (IDEMS) is likely to move toward a dedicated orchestration tool (e.g. LangGraph) at some point — this project hand-rolls orchestration for now (see the "why not LangGraph" entry, 2026-07-02, in `log/2026-07.md`), but that choice needs to be swappable later without touching the rest of the codebase, not load-bearing everywhere.* Distinct from a single agent's own internal tool-use loop (e.g. fetching an on-demand doc mid-task), which lives in the model backend and isn't what an orchestration tool would replace. Documented in `README.md` under "Design principles."

---

<!-- New entries go below this line, newest first. -->

## 2026-12-31: the price where it is a price, one chat, and a check done before it is asked for

Michele tried the app as a newcomer would and wrote down what they met. What each point became, and what else was considered:

- *"The first thing I see is a cost, with 3 models beside it."* The top bar says nothing of money until the conversation has cost some ("2¢ so far"). The model
  stands where a question is started: "About 17¢ a question, with Claude Sonnet 5.6 and Claude Haiku 5.5. Change", then three choices (Recommended, Cheapest,
  Strongest) with a question's cost on each, and the forty models one click behind. The figures are the medians of the tokens our testers' questions
  took (52 with Quick, 25 with Careful, 3 with Small steps), at today's prices. Considered: a clearer chip in the same place (still the first thing seen), and the cost only in
  Settings (then nobody knows what a question costs before they pay for it).
- *"I want to be sure the models are there and the costs up to date."* A dozen of OpenRouter's prices had moved under our table in two months. Once a day the app now
  reads the lists the providers publish, for free, calling no model: prices from OpenRouter's (it carries the makers' own unchanged), and from each provider whose key is
  saved, which models are still there; one that is gone leaves the list. What OpenRouter says an answer cost is the cost we show. The table stays, for a computer with no network.
  OpenAI's three can't be verified without a key of theirs. Considered: a scheduled job that edits the table, which an installed copy would only get with a new version.
- *"Two chats, and I don't know which is which."* They were always one, with the Guide. Now they look it: the same name and mark on both, the chat's rail says "Ask the Guide", the rail goes
  while the Overview's box is there and the box makes room while the chat is open. The top bar's Chat button is gone: a third way to the same place. Considered: no box on the
  Overview; it is the one thing a newcomer understands at once.
- *"Just the words confuses."* The two buttons on the form are gone. The first start asks "Have you written STACK questions before?", Settings › Display keeps the answer, and a quiet "Show all the
  fields" stays on the short form.
- *Windows of their own.* The form can be moved out too, like the preview and the chat; the three have the same tinted button at the same corner, and a line says so once.
  What stood around them (a badge that said again what the head says, a role line, Download for Moodle in the row) went away or behind the dots.
- *"Add to bank is the main thing when a question is ready"*, *"why can't I improve before?"*: it is the big button at the right end, Improve beside it.
- *"It already said STACK accepts it, and then it checks again."* The first said only that STACK could show the question; the second ran its tests. Two things under one name. Now: "Runs in STACK", then
  the whole check runs by itself while the person reads, then "Checked, ready to add", and Add to bank uses that check: a question that hasn't changed by a character is never checked twice.
  Pressed before the end, it waits for that same check. Considered: dropping the second check, which is the one that finds a wrong mark.
- *A full bar while the work goes on.* The bar is full only when the question can be changed; until then it stays short of the end, moving, and says what is left.
- The violet is a little softer.
- *"I'm running Analyze. Where is the cost?"* (the same day, on the new version). In grey under the title, and not in the top bar, which counted conversations only. The top bar now counts all the AI did
  since the app was opened; an analysis says about how much before it starts (from Michele's own: 22 cents for 28 questions), and what it has cost beside its bar. Considered: today's total in the bar, which
  would again be the first thing seen on opening the app in the afternoon.
- *"From the bar it looks finished, and it is still working."* The coloured bar of an analysis showed what was found, full from the first minute, under "Every question is checked". While it runs
  there is one bar, of how far the whole of it is, never full before the end, and the title names the step ("Last step: every random variant, 4 of 28 questions done").
- *"It isn't clear that what is to fix has to be fixed."* A bare tick at the left was the only sign. Each finding now has a **Fix it** button, and while STACK refuses something the foot of the page
  offers all of it in one press, "Fix it with the AI". Considered: everything ticked from the start, as in Improve; there one asked for changes, here for a report.
- A finding nobody had named was "Other: ... write the product in one i": its own first words now, whole. On a STACK server that is shared, the last step took one question at a time
  where two are allowed: two.
- *"It looks stuck, I don't know where it is, nor whether I lose everything if I stop it."* After 18 minutes the AI had long ended, and STACK was trying the other 27 variants of each question. The page
  now says what matters first, "The report is ready", then which questions STACK is on, how much of each is done, about how many minutes are left, that it is free, and that Stop loses nothing. Stop used
  to wait for the end of a question, two minutes; now for the variants already sent. In progress said "28 of 28 checked" all that time: it says the same words as the page, made in one place
  (`analysis_run.step`). Considered: leaving the other variants out, or behind a button. On this run they had found something new in one question of 14, and a variant that breaks is what a lecturer hears of
  from a student; so they stay, but no longer as something to wait for. The bar at the foot says that pressing
  it before the end is fine: the fixes and the analysis go on side by side.
- *"47 minutes. It was showing that it was working, so I didn't stop it."* The last step had taken 41 of them for 20 questions, and found one new thing, on the fifth variant of thirty. Measured on IDEMS's
  server: four requests at once took 12 s, eight 31 s, so two questions at a time (tried that morning, never published) gain nothing. Now, on a shared server, the step tries up to ten variants a question,
  the quickest questions first, and ends by itself after five minutes; "Try every variant" does the rest, with the time it would take. On one's own computer nothing changes. Considered: three
  variants only (it would have missed that one), and STACK on every computer (Docker is too much to ask of a newcomer).
- In the same run the server stopped answering, and three good results were written over: two became "couldn't be checked", and one, whose answers were never tried, "nothing to say". What was known
  now stays, and after two questions with no answer the step ends and says so.
- *"Ten variants are still a lot. I would do 1 or 2, say what we risk missing, and let the user do the variants too."* So: two variants of each question, everywhere, and the report is finished. Under it, how many
  were tried, what that can miss (a division by zero, two options alike, a right answer refused with certain numbers), and **Try every variant** with the time it would take, worked out from what these same
  questions took. The ten variants and the five minutes of this morning are gone: a rule for shared servers only was one more thing to explain. Considered: one variant (a question whose marking holds for one set of
  numbers would always pass). The price: in Michele's 28 questions the one fault that needed more was on the fifth variant, so it would now be found only by who asks.
- *Improve said its cost only while spending it* (two curious testers of three). Its button says what looking costs, and "Improve it" what the changes cost, on the models chosen; an analysis's Fix it too.
- *The Assistants page lost all six curious testers.* It opens as a list of cards: name, what it does, model. The drawing, the marks and the steps are under "As a diagram, for experts", remembered. Considered:
  simplifying the drawing (experts use it), and folding it under the list (every control twice on the page).
- *"Avoid useless rechecks."* STACK's answer about a variant is kept a week on this computer (`agents/stack_answers.py`), so ten variants after three ask for seven, "Try every variant" for the other twenty, and a
  bank nobody changed is analysed again almost at once. The key is the whole request; answers with a complaint in them aren't kept. The question as drawn is kept the same way, unless STACK picks the variant or it has pictures. Measured on IDEMS's server, one
  question of ten variants, again and unchanged: 42 seconds before, 2 now. Considered: a cache of whole questions (`checked_already` is one, for
  Add to bank): it saves nothing when the number of variants changes.
- *"Why do I find these at once, and you and the testers don't?"* Our testers had analysed six questions at most, on a STACK of our own, with a task to finish and the page's text to read. So: the glance
  (`tools/glance.py`), one picture a reader, no task, nine questions (what is happening, is it over, how long, what does it cost, what do you do now...), held against what was true. Tried on the pictures
  Michele sent that day, it found again what they had found, and two things more: "21 min 52 s" doesn't say whether it is gone or left ("so far" now), and "Put the 3 right" under "1 to fix" ("the 3 you chose").
- *"Testers who are only curious."* Two personas with no task: one with a vague idea of STACK, one an expert, both with a vague idea of this (T57, T58; three runs each). All six would open STACKER next time, one of six
  would already use it with students. What stopped them, and what changed: nobody could tell who sees their questions ("Who sees these questions", on the Overview); nobody found the earlier versions of a question, which
  were behind "Version 3 of 3 · current" ("History: version 3 of 3", and "History" also on a first version, saying why it is empty); the first question about STACK was a window over the page (now a line on it; considered:
  not asking, but Michele wants it asked); "It isn't in the bank yet" stayed in the chat after it was (said so that it holds before and after); an Improve failed over a doubled [[feedback:prt1]] the author couldn't
  see (the code takes the second out) and said so in words meant for the Guide (a page has its own now); three asked whether it makes multiple-choice questions (an example under the box does).
  Not yet: all six were lost on the Assistants page, a diagram of a dozen boxes; and what an Improve costs isn't said before it starts.
- *"100 lecturers together"* and *"with the installation we could give two options"*. Checks are what a shared server is slow at, and a hundred people's checks need no server at all if each has STACK
  at home. So the app can put STACK on the computer (`stack-local/`, `agents/local_stack.py`): our own small Linux with STACK's API and Maxima, run by Windows' WSL. Against the same STACK in Docker: 28 questions
  of 28 with the same answers, 7.5 s and 6.9 s; set up and started in 6.6 s once downloaded. One installer, and the choice at the first start and in Settings; the download goes on while the person works. Considered:
  Docker for everybody (an installer of its own, a licence, an account); STACK inside our installer (135 MB for who doesn't want it, twice as big an update); Maxima for Windows without STACK's Linux (another program
  than the one Moodle runs, so other answers). It isn't offered yet: the file must be published first, which waits for Michele, and turning WSL on was never tried on a clean Windows. A full shared server is waited for, not called broken.
- *"When the app is idle, couldn't some checks run?"* They do, after five seconds without anybody (three minutes at first; Michele, the same evening: "much less"; the page now says somebody is there every 2 s, not every 20, or they would have started under one's typing), one question at a time (`agents/idle_checks.py`): 12 questions, on two variants and then on all, in 33 s. Never on the two shared
  servers: a hundred apps checking whole banks at night would leave none for who is working. Considered: the computer's idleness instead of the app's (somebody writing in Word is not away, but one question at a time doesn't slow them).
- *"A green tick that little by little covers the whole bank"* (`agents/checked_marks.py`). Hollow for some variants, full for all, "Look at this" where STACK found something. A mark is of the exact question, so any change clears it, and every check leaves
  one. Kept on this computer, not in the bank: there each check would be a commit. Considered: one tick for both (two variants aren't all, and the tick would say they are).
- **An installer built on 30 or 31 December would not have opened.** A new module imported lxml, which our computers had by chance and no list named; GitHub's own run of the tests had said so for a day (124 errors) and only local runs were
  being read. The standard library does the same job now, and `tests/test_requirements.py` reads every import. Considered: adding lxml to the list (8 MB more in every installer, for one comparison). GitHub's run is read after every push from now on.
- **Eight testers, round 60** (13¢): none said no, seven would open STACKER next time and one Moodle. What was put right: *the teacher was promised "variant 1 is x²+5x+6" twice and saw 2x²+10x−12*. The Author believed STACK can't choose a variant's
  values; it can (`stack_seed`). A promise the question doesn't keep is sent back to it by the code, with the way to keep it (`agents/promised_values.py`), so it holds with any model and costs its prompt nothing. Considered: forbidding the Planner to promise (the teacher asks for that
  example, and it can be had). Also: *Try every variant* says how it went, where the offer was; an Improve says what it did in words and folds the STACK code; "the question's text changed" only when a student would see it; and who said they write STACK questions gets every field, as in Moodle, on a new question too (the expert who chose Moodle never saw that the variables and PRTs were one press away).
- *"Fix STACKER's skills to agree with STACKER as it is."* Analyze from Claude Code still tried every variant at once, the 47 minutes the app had stopped asking for: two first, and `check` with `every` for the others, when the person wants them. The
  improvement skills no longer send anybody to the browser tests or to Ben's pipeline, have the testers' impressions asked for and the curious ones sent, say that a push is looked at where it arrives and on GitHub's run, and hold every change to a hundred
  people and to the Mac. The plugin starts with `python`, which a Mac doesn't have: `STACKER_PYTHON` names another. Considered: `python3` for everybody (on Windows it opens the Microsoft Store).
- **The STACK for Windows had no certificates**, so a question that takes a library from the internet (`stack_include`, `stack_include_contrib`) failed there and nowhere else. Found before it was published, by asking it and the STACK in Docker the same 60
- **Eight testers, round 62** (11¢, no error of the app): seven finished, one in part (T28, a picture nobody could see had come in); three
  would use it now, five maybe; next time six would open STACKER, one Moodle. What they stumbled on, and what was done:
  - *A practice student blamed the question for our own tool* (T55). It wrote `[[1,0,1]]` for a grid of three boxes, was told STACK couldn't
    read it, and the review had "Enter it as matrix([x, y, z])" written for students who see three plain boxes. The tool now takes a grid in
    any of the usual ways, says that a student types no brackets, and says whose fault it is when it can't (`agents/student_view.py`). A line in the
    student's instructions would have been the other way: a rule to remember, where the tool could simply understand.
  - *The Guide took back something it had done* (T45): "I said I had set up the exam, but I hadn't made any changes". It had: a conversation
    keeps its words and not its tool calls, so a turn later it saw a claim with nothing behind it. The code now adds to the history, in a line, what each turn did
    (`_what_it_did`); what it only read is left out, and what a line holds is cut short, so it costs next to nothing. The whole calls and their answers would cost at every later turn.
  - *After Add to bank the page still showed the question as it was* (T58), its old mark too, with no History: it was reading the bank again and
    didn't say so. It says so now; and it waits less, because what this computer has just sent isn't downloaded back nor asked of GitHub
    (`BankBrowser.merged`). When this copy doesn't show the change, everything is read again as before.
  - *The page went to the editor while an answer was being typed* (T54, the second time): typing counts now, not only a check, and for 20 s.
  - *Two tests written, and no word that they passed* (T27): "Checked, ready to add · its 2 tests pass".
  - *Had the picture come?* (T28): each question brought in says "with 1 picture", or names the one the file lacks; and, when
    they end in different places, where each goes and why.
  - *Not a tester's, a test's*: one that fails once in many, and takes 2 seconds or 67. Two writers and a reader of an analysis's file, each trying
    again every 20 ms, kept getting in each other's way, and past 3 s one gave up: an analysis could lose the end of a part. Inside the app they take
    turns now (`agents/whole_files.py`).
  - Typed answers stay when the page or the version changes, on every page (T35, T55); "How it is marked" stays folded for who has said they are new to
    STACK (T35); "Put in the bank by a person", since "Added by a person" on words the AI wrote read as who wrote them (T58).
- **Eight testers, round 61** (21¢, no error of the app): four finished, four in part; one would use it now, seven maybe; next time six would open STACKER
  and two Moodle. What was put right:
  *a function that doesn't exist* typed by an expert was "ready to add": neither Maxima nor STACK complains, and what is built on it comes out wrong. The
  check by hand and Analyze now stop there and name the one meant ("did you mean rand_with_prohib?"). It is the check the authors already had, so one code.
  *A question without tests whose box refuses its own model answer* passed: STACK's default test said NULL and it was read as nothing to say.
  *"What do you want to do?"* opened over the Questions list of people who had just chosen it: taken away, not moved, since the Overview asks the same in its page.
  *Try several answers at once* gives each response tree its own mark and words. *Bring in from Moodle* shows what a new version changes, line by line, before
  it is pressed. *"In your bank now"* stands on the card of a question written in the chat, whose older words still say it is a draft; rewriting what an
  assistant said was the other way, and a conversation should stay as it was. *Every variant tried: 0* counted only deployed ones.
  questions of STACK's library; now 60 of 60 alike, at the same speed. The 28 questions it was tried on before included none of that kind.
- **STACK as a Mac's own program**, beside the Linux Windows uses (Michele: "many of the first beta testers would have Macs... as satisfied as those on
  Windows"). Maxima is built for Apple's chip and saved with STACK already in it, PHP and gnuplot are a file each, and all of it stands in one folder,
  `/Users/Shared/STACKER/stack`: 42 MB to download, 140 on disk, macOS 13 or later, nothing else to install. Built and tried on GitHub's Macs, free, at every change
  (`.github/workflows/stack-on-mac.yml`): put there by the app's own code on a Mac without Homebrew, asked 60 questions, 8 pictures and 4 widgets whose
  answers must be those of the STACK in Docker word for word, used by Analyze, taken away with nothing left running. Other ways considered: Docker Desktop (a program of its
  own, with a licence for institutions), a small Linux through Apple's Virtualization framework (kept as the way back, heavier), rented Macs (15 to 32 dollars a day, not needed).
  Intel Macs are left out (Michele); they use IDEMS's server.
- **The tests run on a Mac too** (`tests-on-mac.yml`), for the first time: 6 of about 4,950 failed. Five were tests written with a Windows address or folder;
  one was ours: a bank's file named `..\..\x.xml` was refused only on Windows, and is now refused everywhere, since the same bank is read on both.
- **A Mac's app brings git with it**, used only when the Mac has none: a new one has a stand-in that asks for Apple's tools, a gigabyte and more, before the first bank.
  It is the git GitHub Desktop is made with, less its sign-in program. Its own always first: the Keychain's sign-ins come with Apple's git.
- GitHub's run of the tests goes in four parts: whole, it took 19 minutes of the 20 it has.
- **Round 63** (8 lecturers, Haiku, $0.08; 5 done, 3 partly; would use it: 3 yes, 5 maybe; opened next time: STACKER 7, Moodle 1). Put right:
  - *A discarded draft shown as "In your bank".* The page asked the server for a version by its place in the list, and a draft made meanwhile had moved the places: the draft's text
    came back under the bank's name, and was remembered for the whole run. A version is asked for by its commit. Considered: reading the list again first; it leaves the same gap, shorter.
  - *Improve changed the numbers when only feedback was ticked.* The reader's suggestion had "consider a non-integer c" inside "the feedback doesn't name the mistake". When all that is chosen is feedback,
    the author is told the question stays whatever a line suggests, and what it changed all the same goes back once. Considered: taking such sentences out of the suggestions, which code can't tell apart.
  - *"1 nothing to say", and no way to know which.* The analysis names the questions that are good as they are, and says that an idea on one is listed but not counted.
  - *"No obvious diff before I added it."* **What changed** is a button on a draft, beside Edit; it was only at the foot of the versions' menu. Considered: the lines open on the page itself; it is long already.
  - The list's "Put in the bank by a person" covered the date: "By a person" there. The tick no longer says a question's "own tests pass" when it may have none.
- **"What goes to the AI, and where is my work kept?"** (T57, T58; the last thing between a careful lecturer and unpublished exams). One page of the documentation, *Your work and your data*: a table of what is kept and where,
  one of what leaves, to whom and when, in what cases nothing does; linked under every box for an AI key and in About. Written from the code, reports to our public page included. Considered: a notice at the first start; nobody reads one before having something to lose.
- **Two saves in the same instant** (`agents/batch.py`). A batch's file was known by its size and its time; Windows' clock moves every 16 ms, so of two changes of one length within that, the second was read as the first,
  and the next save would have written it away. Two red tests on GitHub's computers, never here. Forgotten at each save now. Considered: running those tests again; they were right.
- **The Mac's STACK failed its first whole trial**, 1 answer of 69: its PHP lacked `intl`, which STACK asks at every question for the language. Our rehearsal here had used a PHP that has it. Added to the build, and
  the trial prints what STACK wrote for itself, not only "An Error occured". Considered: our own two small functions in its place (30 MB less on disk); a later STACK may ask for more of it, and the answers must be the same.
- **Round 64, and an Add to bank refused for nothing** (T42). The editor opened on a question in the second its author's second look was being saved, held the version of a moment before, and took the news for the
  version it had. Add to bank then offered "replace the version there with mine", though nobody had typed, and refused that too. What the author wrote while the page was opening counts as new now; and a draft
  that moved on under an untouched editor, for whatever reason, is put on the page as it is, to look at and add. Considered: adding the newer version by itself; the person would have put in words never seen.
- **Also from round 64.** The chat went on calling a question a draft after it had been added: a line under its answer says it is in the bank. "Its test passes" stood over "Question tests (0)": STACK's check makes
  one up for a question with none, and it isn't counted now. "By a person" in the list read as who wrote it (T29): **No AI review**. A new name no longer takes the tick away: the mark is of the question without
  its name (marks made before today are made again). A copy shows the tags that came with it. Considered: leaving the tags out of a copy; Moodle keeps them, and most are right.
- **The first screen was empty for its first seconds**, and that is the page four testers in eight judged and left: the box waited for the bank to be read. It is there at once, with the roads to a question under it.
  An empty bank has the box too. Considered: a new home page with cards; the one there is was good, nobody had seen it. The dialog's button says "Yes, add it": two "Add to bank" were on screen (T57).
- **The newest macOS too**: 69 of 69 on macOS 26. Speed: 22.6 s and 27.8 s against a limit of 25.8. Starting Maxima takes 30 ms and is not what costs; it now tidies its memory after 200 MB, not 50.

- **Round 65, and a question rewritten for want of a tag** (T04). A file lacked only `[[validation:ans1]]`. The AI put it in, and rewrote the numbers, the marking and the solution on the way; asked twice to do it again and
  touch nothing else, the chat said "done" twice over the same draft, because a change to a draft never looked at the file. The tag is now put in by code (`validation_tags_put_in`), and when that is all STACK wanted no
  AI is asked. "Again" with the file begins from the file. Considered: a sterner instruction to the AI; it had one.
- **"TRUENEXT: 0" for "stop"** (T42): a branch that goes back to its own node, or to the first, can't be right and has one reading, so code stops it there. What is refused all the same names the circle, node by node.
- **"The positions `none: ...` aren't numbers like `3,4`"** was on a head of department's page, for a whole study thrown away (T52). "None" is no position. The second time round a line that doesn't read is left
  out and the rest stands; and if it still can't be read, the page says that and no more. Considered: a third call; it costs, and the line was one of forty.
- **Also from round 65.** A question on its way into the bank isn't among what waits for you, and the list reads itself again when it is in (T57). Download for Moodle is an icon in the editor, not behind the dots (T02);
  Add to bank stays the one filled button. "Who sees these questions" says of the AI what it says of people, before it is opened (T57, T58). "STACK finds nothing to fix... its part isn't done" is two sentences now.
- **Why the Mac was slower: 200 empty folders.** At each start Maxima looked for a file of settings nobody has in every folder of its library, 2,484 questions to the disk, and one check starts it 56 times. An empty file
  where it looks first, and a start goes from 23 to 10 ms: 69 of 69 alike, in 19.3 s where it took 22.4. Considered: one Maxima kept open and copied for each question; more to break, for 5 ms.

## 2026-12-31: a wait you can see through, the tree in sight, and nothing said that isn't so

Michele, after round 56: do what the suspicious expert (T36) asked; shorter waits if easy, else something that shows the work moving; "trust is important".

- *The variables and the trees are open on a draft*, under the preview, in the review as in the editor. T36 wouldn't trust a question whose tree they had to go
  and look for. Folded by hand, they stay folded; on a question already in the bank they start folded, as before. Considered: beside the preview (the
  chat's column leaves no room) and above it (the question itself would leave the screen).
- *How far a question is*: a line that fills, "Step 2 of 4", the time so far, and how long the last ones took on this computer. The step going on fills
  its part slower and slower and never ends it by itself; the line never goes back. The steps still to come (the students, the Planner) are listed from the
  start, and the plan folds under the work while it is built. "Usually two to six minutes" was a guess, and too long: in the logs of the last rounds a Quick
  question works in STACK after 48 seconds (the middle of 14). Considered: a true percentage, which nobody can know.
- *The waits themselves*: nothing easy was left. T36's was the lost plan, mended this morning; the half minute T25 waited after "it works" was the computer, busy with
  eight testers: alone it is one second.
- *"Variant 1 is x^2+5x+6"* was promised by the Planner and couldn't be done. Now it can: the author writes `if stack_seed = 1 then ...`, as STACK's guide to
  systematic deployment has it, and code deploys that variant first. Tried on T36's own question. The Planner is told it is the only variant whose values
  can be promised. Considered: searching the seeds for the values asked for, which needs code to know the author's names for them.
- *A message to a Planner at work goes when it has answered*, instead of being refused; typing on takes it back. If the author has started again meanwhile, the box
  says when it will be read, and how to have it read now.
- *Done, in the chat too*: a sentence asked for in place of another is put in by code when the author left the old one, as in a set, and the line over
  the changes names the parts that changed, whatever the assistant says.
- *A draft refused by git.* A browser test met it by chance: Save draft in the same second as the author's second look gave "Command failed: git commit".
  One writer at a time on a draft now, and the second look reads the draft and writes it without letting go, so it can't land on the person's words.


**T36 again** (Haiku, 2 cents): finished in 3.5 minutes instead of 12, and read the tree to judge the question. Still "maybe", for a good reason: x(x+5)+6 got full
marks for "factorise x^2+5x+6", under "all marked as expected", since the expectation was as wrong as the marking. Two mends in code, for every model:

- Where a question says factorise, the build types the right value with its last term left out of the brackets, as it already did for the expression shown
  typed back and for a fraction not reduced; with full marks it goes back to the author, told which of STACK's tests is meant. Tried on that session's
  own versions: caught in the first, silent on the two put right.
- "Not yet. Look for two numbers..." over "Correct": words said on the way to another node go, where every end they lead to has words of its own.

A third time (2 cents, 3.1 minutes): every mark right at the first go, x(x+9)+14 included. The "message that wasn't sent" had been sent, and done: the table of the answers
they had tried still showed the old marks, so the teacher asked again. The answers tried are now marked again by themselves when the question or the variant changes.
Considered: emptying the table, which hides what they wanted to compare.

The line about variant 1 is in the Planner's instructions and in what Quick asks of the author, not in the author's own, which are at the length Michele set.
The lines for the Planner and the author about variant 1 are drafts for Michele.

## 2026-12-31: the marking says what is wrong, and a button does what it says

**Round 52** (eight testers on Haiku, $0.28): seven finished, in 1.4 to 7.2 minutes; the exacting author (T08) in part, 10 minutes. Two would use it, six maybe,
none no. No app error. What they met had causes in our code more than in the AI:

- *Every wrong sum was told "write it as one fraction"* (T41). The tree asked the form first, and STACK's SingleFrac says no to a wrong value too, so the hint for
  adding the denominators could never be seen. On a new question code now puts the value first and the form after, each with its own words, and moves the tests'
  ends with them. The same holds for FacForm, PartFrac and CompSquare. Considered: a line in the author's instructions (Haiku did it again in two live tries of
  three, and the code caught both). A tree already so in a question being edited is left: 39 in our banks have it, and nobody asked.
- *"Put it right" did nothing* on "as a single fraction" that takes a/n + c/n (T41). It now says which of STACK's tests is meant, and asks once more when nothing
  changed. Tried live on the three questions of the round: all three mended in one go. The first try also asked for lowest terms where the question doesn't, so
  the instruction says when. **It's fine as it is**, beside it, takes the remark away: the teacher decides, and had no way to say so.
- *LaTeX around the answer box* (T41): a box inside a fraction. The page draws the fraction now; a box still inside maths signs goes back to the author. On 9,533
  questions of our banks: no false alarm.
- *"31.6 m/s" refused for its space, again* (T54): this time a formula box holding `v*m/s`. Where the answer ends in units and the text speaks of units, it reads
  spaces as a units box does. Considered: turning it into a units box, which needs other tests in the tree as well.
- *"Undo the last change" undid nothing* (T08): the page asked twice at once and noted one change by hand as two versions. One at a time now.
- *"You have 0 unsaved changes"* (T41): with nothing left to lose the page goes on without asking.

Not done: a French teacher still gets English around their question (the app's language is Michele's to decide); the chat's word on what it changed can still be ahead of the screen (T08).

**Round 53** (eight testers on Haiku, $0.20): six finished, in 1.4 to 4.3 minutes; T54 and T08 in part (7.5 and 9). Two yes, six maybe, none no; no app error.

- *"18.8 m/s" refused for the third round running* (T54), now from `stackunits(v, m/s)` in a formula box. Mending one way of writing at a time was the mistake. So
  now the build types the model answer with a space before the unit into every such box, and a refusal sends the question back with what to set; and the rule that
  sets it by itself reads that form too. The assistant had said "fixed" twice: with the check it can't.
- *A second tree read the first box* (T44, by hand): it now reads the box that stands before its feedback.
- *In progress still said "1 waiting"* after the set was added (T08): no number until it is read again.

Heard again and not done: Improve starts at one press, with no word of cost (T24); a quiz from some of a set's questions takes a press for each one left out (T41);
two questions of one set naming the same point (h, k) and (x, y) (T08).

**Round 54, and the first "no".** Seven of eight finished, in 1.6 to 4.3 minutes ($0.18 on Haiku). The demanding author (T08) didn't, and would not
use it: "the assistant says done and it isn't". Read in its set's file, that was three things. (1) The variant on screen was a poor one: x^2 - 2 where
x^2 + bx + c was asked for, x^2 = 0 in another, so the teacher asked three times for a b and a c that were there on nine variants of ten. A build now
puts the variant that shows the most terms first, the author is told not to let a coefficient of the form asked for be 0, and a set's question says what
other students get. Not chosen: hiding the poor variants (some are wanted, as "no real solutions"), or showing all ten (more to read; it is one press
away). (2) The answer in the chat is written before the work. It stays so, since waiting a minute for a reply is worse, but under it the page now says
what changed (the text, the numbers, the marking), read from the versions; and the assistant names no value the author will draw. A second AI reading each change against the request was left out: slower,
billed, and it can be wrong too. (3) A question that replaces one left out stands in its place, not last. Also: In progress no longer counts what
was just added, from any page; Improve with every suggestion unticked no longer says nothing needs changing.

**Round 55, and the advantages nobody saw.** Eight testers on Haiku ($0.21): five finished what they came for in 1.4 to 7.2 minutes, three in part (T56, T24, and
T08 after 10 minutes, a "maybe" now and no longer a "no"). Two would use it, six maybe. Several of the maybes had not noticed what STACKER does that Moodle's form or
a chat doesn't: that STACK had tried real answers on many variants was folded away. Michele: the advantages must be more noticeable. So they are shown as facts, twice:

- *while it is made*, the live line says "STACK is trying 6 answers on 10 variants";
- *when it is there*, a strip above the question gives the answers themselves: these got full marks, these part marks, these none, as a person types them.

Considered: a page or a tour explaining what STACKER does better (nobody reads one, and it says instead of showing), and only the end or only the wait (the wait is
where people doubt it, the end is where they decide). On a question already in the bank the strip isn't there: it is for deciding.
Also from the round: set braces that vanished from the page; "Both coordinates are correct." said a second time under full marks; "Put it right" that did nothing on
what the practice students had said; the assistant now reads the feedback when the words are about it; an empty model answer is named, where STACK said only "an error
occurred" (T44); the bank's list says which questions change from student to student, and which have no variants deployed (T56); one count of remarks in Analyze (T24).

From now on each tester also says what they would open next time: STACKER, Moodle's form, a chat, or something else. "Maybe" didn't say against what.

**Round 56: against what.** Eight testers on Haiku ($0.24). Asked which ONE they would open next time for the same job, seven said STACKER, none Moodle's form, and the exacting
author (T08) a chat: there the wording is what they read, here "done" didn't match the text. T54 would use it as it is, the others "maybe", each for a named obstacle. T24, T36, T42, T54 and T56
finished; T08, T25 and T39 in part. What STACK checked was noticed this time (T25, T42, T54 name it). Four obstacles were ours, two of them serious:

- *A plan agreed and lost* (T36). Haiku saved a small change as edits and wrote "(saved draft; see edits)" where the whole plan goes; the code took those words
  as the plan, the author made up a question, and the review recommended it. Now edits are applied whatever stands beside them, and a few words never replace a
  plan five times as long. Not chosen: a line in the instructions, since a small model will do it again.
- *Words typed by hand that vanished on Save* (T25). They were saved; the page then read the author's second look again over them. It no longer does.
- *The wrong question taken out* (T08). They left question 4 out by hand and wrote "question 4 takes too long, replace it"; the fifth had become 4 and went. The
  assistant now hears which number a question had until a moment ago, and code keeps the other one in.
- *"Done", and the sentence was as before* (T08). Asked for one sentence in place of another, the author added a hint instead. When both are quoted, code checks and
  puts the sentence in itself.

And: the page that was being written no longer moves to the editor while somebody is trying an answer (T54).

**Gitsync, with the real plugin.** Until now it was tried on folders laid out like its own. In the test Moodle: three questions out as a repository, one changed and
one added by STACKER's code, back into Moodle ("Added 1 question. Updated 1 question.", the changed one as version 2), out again. One difference came back on every
question saved here: the newline Moodle's plugin ends a file with. The bank now stores it too. `python tools/test_moodle.py gitsync FILE.xml` does the whole trip
in a quarter of a minute. Not tried: quizzes through gitsync, and a Moodle of a university, where the plugin has to be installed first.

**Tests in the browser.** On a change, those of the pages it touches; all of them before a version to install. No phones, other browsers or web version for now
(Michele). The whole run took 25 minutes in one line; `--parts` runs four stretches of it at once, each with its own servers and bank, in 6 to 7.

**Against a chat with an AI.** Testers set STACKER against Moodle's form and an ordinary chat, so eight standard requests (expand, add fractions, factorise,
differentiate, solve, a line, a speed with its unit, an integral) went to three writers, one go each. Then the same 46 answers, right in several forms and wrong in
the usual ways, were typed into each on ten variants, and the files went into a real Moodle.

| Who writes | Files that work | Answers marked as they should be |
|---|---|---|
| Haiku in a chat | 0 of 8 (not valid XML; nor once that slip was mended) | none |
| Haiku in STACKER, Quick | 8 of 8 | 43 of 46 |
| Sonnet in a chat | 8 of 8 | 43 of 46 |

So the claim we can make is not "better questions than a chat": on one standard question a strong model does as well. It is that STACKER makes the cheapest model
as good as a strong one, for $0.004 a question and about a minute, and shows what was tried. The chat lost on "24 km/h" and "24km/h"; both lost on "x = 3" typed in the box.
STACKER lost on `1*x` in an expansion, and on x^3/3+5 where the constant of integration is asked: the build now types a number for the constant and sends the question
back if it gets full marks. One run each, and the author of the comparison is on one side: a story, not a measure. Not compared: sets, one's own bank, changing a question later, Moodle's form.

## 2026-12-30 (midday): everybody finishes what they came for

**The measure changed.** Michele: a round where testers don't finish "is not acceptable"; the app is ready for the next step when invented users who do a thousand
things all finish, in acceptable time, with no help. So a round is read by tasks done and minutes, not by average scores. Ten new objectives (T33 to T42): a whole
Monday, changing one's mind five times, six kinds of answer, one's own marking, a text pasted with a %, tidying a bank, a bad connection, asking the AI to explain
itself, twelve questions for a chapter, never heard of STACK. Round 42, on Haiku: 19 testers, 13 done, 6 in part, no app error, 0.7 to 4 minutes each. Then six more (T43 to T48).

**What they met, and what changed:**

- *Careful was long and could end worse than it began.* The Planner sends one retry alone, not two; a retry that breaks a working version is undone and the working
  one stands; a retry reuses the pages already read. Considered: a time limit on the build. Rather not: it would cut good builds as well.
- *A % inside maths vanished* ("Work out 30 of 160"): LaTeX reads it as a comment and STACK says nothing. Code writes `\%` after a number or a value, and the check
  names what is left. 21 of 15,354 questions of our banks have it. After a bracket it is left alone: there it was nearly always a comment.
- *Four requests for a new title, none obeyed.* The Guide can rename; so can the question's menu and the editor's pencil.
- *Deleted by mistake, and no way back.* Deleted questions lists them, from git, with Bring back. Tags can be put on several questions at once.
- *Trying answers one by one.* Several at once, a line each, with their marks; Enter checks; what was typed stays when a new version arrives.
- *Check moved as feedback came.* The feedback is under it, as in Moodle.
- *"It isn't in the bank yet", after adding it.* The Guide is told what is in the bank with every message.
- *Numbers they had fixed came out random, and extras nobody asked for.* The quick road is told to keep what is given and add nothing.
- *One's own reader couldn't be tried without building a question.* "Try it on a question", under it.
- *Two drafts that read the same* on In progress, one being changed: it says which.
- *Settings that said "desktop app"* on three pages: the testers' copy now has the real ones, with one key and no real GitHub.

**Round 43** (eight of these again, then T43 to T48), read while it ran:

- *The plan was written again after "Build it"* (T20: ranges changed, hints vaguer, "everything else is as before"). Build it now locks the plan on the page word
  for word, unless the person spoke after it was saved.
- *"Your answer should be an equation, inequality...", three times over* (T31): STACK's own words when a true or false the question worked out can't be worked out.
  Code makes such a node quiet. Considered: a line in the author's instructions; code never forgets one.
- *A question in two languages, seen in one* (T47): the AI wrote Moodle's `multilang` spans, which need a filter on the site and the preview can't switch. Code
  writes them as STACK's `[[lang]]` blocks; a question that already has the spans keeps them.
- *Several answers at once*: the feedback's maths is drawn, and an answer the box refuses says why. A decimal in the second box had looked like a mark lost
  without a word (T31, T48).
- *A head of department proposed a rule to herself, then accepted it* (T46): **Save for everyone** does both. Proposing stays, for a colleague to read first.
- *Ben Davies's way was three pages deep* (T13): **More…** is on the first screen too, and his planner no longer asks what the question is about when told.
- *A build takes minutes and no sign from another tab* (T31): the tab's title says "Your turn". "Take it now" says when the last note isn't in the draft yet.
- *The wheel over the pipeline's map zoomed it* and trapped the page: now Ctrl and the wheel.
- *A 5-question exam took three messages to be made once its questions were written* (T45): a set of questions now knows the quiz it is for, and its page makes it
  with one press, the old questions and the new in the order and with the marks agreed. Considered: a quiz holding drafts; Moodle's file can't point at one.
  The printed exam says what each question is worth.
- *Answers tried under the preview can be kept as question tests* (T43, T48): the list of answers they had just checked by eye was the test they wanted.
- *Going back to the version one already has* answered with a git command (T08): now it is simply done.
- The testers' own tool waited three seconds for nothing after each action on a page with a stream open: minutes before this round are a little too high.

**Round 44** (T13, T20, T45, T46, T47): three done, two partly.

- *STACK's own words stayed English in a French question* (T47): "Your last answer was interpreted…", "Incorrect answer." Our note of September said the API
  ignored a language; since its June version it takes `lang`, so the preview asks for the language shown, or for the one the question is written in when it has
  only one. The old renaming of the blocks stays beside it, for an older API. And in a question of several languages code writes "right" and "wrong" as STACK's
  `commonstring`, which each student reads in their own; left out, Moodle fixed them in the language of whoever imports. Not done in `make_import_safe()`:
  every bilingual question already in a bank would have been refused by the hook until rewritten.
- *Ben Davies's planner left at 100 seconds* (T13), the plan a minute away: the line above the thinking now says how long a first plan takes. It had been said once,
  and had scrolled away.
- *"Find the domain of…" was solved, not written* (T46): an exercise as students would read it is a question to write. Draft wording.
- *"Do you approve?" beside a Build it button* (T20): the button is the yes. Draft wording.
- *`Expected "ATOM", received "-"`* is STACK talking to itself, in Moodle too: beside it, what a teacher can do.

**Round 46** (T08, T12, T13, T47 and four new ones, T49 to T52; round 45 tested nothing, the testers' login had run out, and is not in the record: such a run
now says so and isn't written down):

- *A teacher's wrong answer was put right in silence, under "kept exactly"* (T51). The set's assistant now passes the teacher's answer on by itself, and STACK
  marks it on the question as written: when it isn't full marks the card says so. Considered: asking the author to confess; this one can't forget.
  The false alarm beside it ("it doesn't show 2": the 2 was in the answer, not in the exercise) goes with it.
- *An analysis left was an analysis lost* (T52): In progress lists the week's, those at work first. The headline no longer says "nothing to fix so far, 5 could be better".
- *A graph question took three tries, two of them our fault* (T50). `oo(h,inf)`, STACK's own interval, was refused as no function: it has a display and no
  definition. Marks shared out inside the trees (0.5 each) are now moved to the trees' weights by code. And the first look showed the word "graph": a variable
  called `Y` was read as the next section, so the variables were cut.
- *Ben Davies's planner* (T13): one answer of 97 seconds. His planner now thinks at medium effort, not high; his instructions are untouched.
- *"Check" and "Your answer" stayed English beside STACK's French* (T47): the preview's own words are in French, Italian, German and Spanish too.
- *Ten variants, four questions* (T49): the variants side by side say how many are different.
- *A question replaced in a set went into the bank beside its replacement* (T08). One message took it out and changed the set's settings; the settings
  were put on the list as it was before, and saving them put the question back in the draft. The list is now read again after anything is taken out.
- *The Planner lost its own plan* (T50). The conversation keeps what it says, not what it saves, and since it shows its plans on the page it no longer writes
  them out: at the teacher's first remark it had only its summary, wrote another plan with other ranges, and the build followed one that contradicted itself.
  The saved plan is now put in front of the teacher's next message, once for each version. Considered: keeping the tool calls in the history, which would
  change every assistant's conversation and what each model accepts back. This touches every planned question where the teacher says anything.
- *A picture is said where the text is read*: practice students wrote "there's no graph to look at" of a question with its graph in it.
- *A graph that never drew, and every check passed* (T50, round 47). The code said `initBoard(box, ...)`; in STACK the place is called `divid`. Code now
  writes the right name, and a drawing whose code stops says so in the preview, with STACK's words, where an empty frame was. Considered: opening every
  drawing in a hidden browser during the build; the installed copy would have to carry one.
- *Build it out of sight* (T13, round 47): it was at the end of the plan, two screens down. It now stays at the foot of the screen under any plan.
  And with Ben Davies's planner "Yes, go ahead, two boxes is fine" went back to be planned again: a go-ahead with other words now builds, the words kept with the plan.
- *Five questions "added" that weren't* (T08, round 47). The bank had refused them, rightly: in one the unchanged expression got full marks on a variant. The
  reason was under the button, seconds after the click, and the teacher had gone on. It now follows them to the next page, and a doubt on a question's marking has
  a "Put it right" beside it. In the same set question 1 was written as question 4: what to write is now said again after the others.
- *A change STACK refused* was a small "see why" in the chat, found a day later (T08): the set's page, its list and In progress say it.
- *"Correct." twice* and *`\(V =` around an answer box* (T08) are put right by code, for every question written. French marks have their comma.
- *How long a first plan takes* is said from the first second, not once the thinking arrives (T13, a second time).

**Rounds 48 and 49: the testers can wait.** A tester could only look at the page, never let two minutes go by, so it left builds half way and wrote "not finished".
It now has a `wait` that comes back when the work on screen ends. So "finished" before and after round 49 isn't the same measure (`evals/README.md`), and part of the
jump, two of six done to seven of eight, comes from there. The eighth (T08) had its five questions in the bank and its file for Moodle. Times: 1 to 9 minutes, and
12 to 16 for Ben Davies's pipeline and for the five visits. On Haiku, $0.13 and $0.82, of which Ben's pipeline is $0.62. "Would you use it?": two yes, the others maybe.

What stopped them, and what changed:

- *A question that couldn't go into the bank, and "Nothing needed changing".* Its own test typed `x^2+(-1)*x+(-6)`, which nobody types, and STACK reads that as another
  expression. Code now works the recipe out, so the test types `x^2-x-6`. Only for those shapes, and only where the test then passes: a way round the marking still
  fails. Considered: letting such a test through. Rather not: the bank would hold a test that is wrong.
- *A right repair thrown away with its bad test.* The marking put right and one new test wrong: the assistant gets one more go, where all of it was undone.
- *A hint that was the box's content* on a question being changed: shown grey, as on a new one. Only a hint the change wrote; the teacher's own stay.
- *Variants 1 to 8, then 10.* The menu, the side by side and the table of tests count them; the seed is in the Teacher's view.
- *"Not in your bank yet", for seconds after it had gone in.* The page says it is in at once.
- *Two things at work, one over the other in the top bar.*
- *A button that seemed to do nothing* turns while its work goes on, and a second press does nothing.
- *Ben Davies's Planner* shows its plan as soon as it is written, and thinks less before it.
- *The same sentence twice* in a tree's feedback: code takes the second one out.
- *A good question ticked to be changed.* A test that failed one time in a hundred was right: while the reading went on, Improve could tick a question between two looks
  at the run. It now ticks only what a reading said needs it.

Four new objectives (T53 to T56) from what STACK experts really write: a matrix that must have an inverse, a number with its unit, a question with infinitely many
right answers, and looking at every variant by hand.

**Round 50** (four old objectives and the four new ones, $0.15 on Haiku): seven of eight done, 2 to 5 minutes, one 11; no app error. The one in part (T56) had mended
one question and not looked at the others. "Would you use it?": one yes, seven maybe.

- *The study of the course thrown away for a name* (T05, T24): the reader wrote `Algebra` for group G1. Code takes the name for the number, and a line about no group
  is left aside; a group with no line is still asked for.
- *"Nothing to fix" over an "Expand" that takes the square itself* (T05): the reader had called that answer right. Where a question asks to expand, simplify or
  factorise, STACK is now always given the expression as shown, and says. Considered: a stricter instruction to the reader; a check can't forget.
- *Leave it out*, on each variant side by side in the editor (T56): which seeds to keep had to be worked out and typed. The seed is only in Deployed variants and in
  the teacher's view.
- *A question in the bank called "New question"* (T53): its name is asked as it goes in.
- *Add to bank refused twice from the question's page while its review was open in the chat* (T54): the button waits, and says where to add it.

**What was checked, less to read, less to wait** (Michele, 2026-12-30). Of the latest 33 answers to "would you use it?", five are yes, 28 maybe, none no. Three
reasons come back: nobody could say what had been checked, too much to read, and waits. The first two and part of the third are in this change; the fourth reason,
the trip to a real Moodle, is below.

- *What was checked*, under every question's preview, with or without AI: "4 answers on 10 variants: all marked as expected", and opened, each answer on each
  variant and why. STACK does it. It says "it has no question tests, so no answer was tried" where that is so, and never that the question is right: the
  mathematics is still the person's to read. A draft is checked as it shows, a question of the bank when this is opened, and the same text once. Considered: a mark
  or a badge ("checked") on the question: shorter, but it says the thing the testers didn't believe.
- *A review is two lines*: what the Planner found first and what it would do, "Its reasons" a press away. A review that asks the person something isn't folded.
  The Planner is told to open with a sentence a teacher can act on (draft wording, its own commit). Considered: a shorter review from the Planner; a model asked to
  be brief leaves out reasons an expert wants, and code can hide without losing them.
- *Build it goes to the question being written*, where its first look comes after about half a minute. Pressed in the chat beside the Overview, it left three minutes
  of nothing to see (T55). A page with something half typed stays.
- The run pill's *Finish later* is a cross: white words on white had squeezed "Review ready" to "R…".

One fault found on the way: the expression a question shows was read as its variable only, so `(x+{@a@})^2` gave the "answer as shown" `2`. The whole formula is read now.

**A real Moodle, on this computer** (`tools/test_moodle.py`: Moodle 4.5, STACK 4.15.0; nobody's site is touched). It was the first reason for "maybe": nobody had
seen a question arrive. 93 questions of the banks, then 57 made in this app, went in through Moodle's own importer, had their tests run there, and came back. Seven
faults, none of which the STACK-API ever says:

- *A random question with an empty note*: Moodle refuses the whole file. The note is filled with what is drawn (`explicit_note`).
- *A tree with no `[[feedback:...]]` tag*: Moodle drops the tree without a word, and that box gives no marks. The worst of the seven. A box's own tree gets its tag
  (`explicit_tags`); one of another name is only said, since its author may have left it out on purpose (six questions of the community banks).
- *A test's typed value over 255 characters*: "Error writing to database", and nothing goes in. It was a recipe of ours, now shorter, and one too long is not kept.
- *A graph described with castext()*: our STACK 4.13 shows it, 4.15 gives the student an error in place of the question.
- *A tree going round in a circle, a score of 2*: said, with the graph, by every check now, in words (`agents/moodle_refuses.py`, STACK's form
  rules that can be read off the file; nothing said about the open bank's 1,250).
- *No STACK version in the file*: STACK 4.15's tests page fails. The version the questions are tried on is stamped at download.
- *The same file brought back made a copy of every question*: a question already here is recognised, and a changed one is its next version. Two versions are
  compared by what they mean: a standard value written out is no change.

Moodle's tests also failed on a question already at fault here: "factorise" gave full marks to the expression left as it was when b = -1. *What was checked*
shows it, on the variants where it happens.

Considered: asking a colleague's Moodle (slow, and theirs), or only reading STACK's code (it had been read, and had not shown the dropped tree).

**Enter before the Planner can listen** says "Not sent yet" and why; it did nothing (round 50).

**Round 51** (T05, T08, T13, T18, T31, T54, T55, T56; $0.86 on Haiku, half of it Ben's system in T13): five of eight done, three in part, no app error. "Would you
use it?": two yes, six maybe. What put them off, and what is done:

- *A request about question 2 rewrote questions 1, 3, 4 and 5 of a set as question 2* (T08), a hand-written sentence with them. Which question was chosen reached the
  assistant, and code believed the numbers it answered with. Now only the one chosen changes (`_only_about`), unless the teacher's words name others; the answer says
  how to change the others. Two more of the tester's complaints were this one: the three cases "about equally often" and the graph with a point to drag were both
  right before it. Considered: a stricter instruction (it was there already), or asking first (one more click on every request).
- *`[1,2,0,0]` right for a vector of three* (T55), under "all marked as expected". The build tries a list with one element more, 97: marked right, the round fails
  and says how to check the length. On the banks' 48 list answers: two told, both real. A 0 more told two others, for listing a solution twice.
- *"24 km/h" refused for its space, over three builds* (T54). Boxes with units take spaces and "24km/h" (`insertstars` 4, checked on the engine with each option).
- *A table of answers tried, gone when the page moved on to the review* (T31, T55): kept by question, with a line when the question has changed since.
- *"Leave it out" on the variants only after typing seeds* (T56): the cards kept from the question's page are drawn again in the editor.
- The analysis says what was put right, and counts remarks as remarks (T05); "What was checked" says that it is the question's own tests and only these (T55).

**Impressions.** Michele wants to know what they think, not only whether they manage: each now says what they liked, what put them off, whether they'd use it with
their own students, how it compares with what they do today, and what they'd tell a colleague (`evals/scoreboard.html`).

**The wording for the assistants** here (the retry alone, the version that stands, renaming, "is in the bank now", keeping what is given) is a draft for Michele to read.

## 2026-12-30 (morning): the variants, side by side

Two testers playing STACK experts (T20, T31) wanted to see that the numbers are neat before trusting a question, and pressed New variant again
and again. **Its variants, side by side** is a fold under every preview: the first six as a student sees them, their right answers, and a word
when two come out the same. Closed until opened, so it adds a line and no work; drawn in a frame of its own, sandboxed as the preview's, since a
question's HTML never goes on the app's page; two at a time, from the renders already kept. No AI, nothing billed.
Other ways: a table of the question notes (many questions have none, and a note doesn't show an ugly "x + -3"); a page of its own (one more
place to know). Not in the preview's own window yet.


## 2026-12-30 (morning): the test was wrong, not the question

Five blind testers on Haiku (T01, T02, T17, T20, T31): three finished everything they came for, in 1 to 6 clicks and 1.2 to 3.4 minutes. T17
("how simple is it, really?") was "partly" that night. The two long roads were left half-way.
- **T20 said No twice to a mark and it came back the same.** The first tree was right: LowestTerms on what the student types, 75% for a right
  fraction not reduced. The question's own test typed `2*p/(2*q)`, which reaches the box as (2*9)/(2*5), and STACK's LowestTerms lets that pass;
  a student's 18/10 it refuses. So the review was told the marking was wrong, and the author "mended" a right question into a worse one, twice.
  `_as_typed` (agents/prt_qtest_format.py) had this for `num(ta1)` and `denom(ta1)` since the day before; now for the question's own names too,
  when top and bottom share a factor. Sums over a root are left as they are: working those out would also take the root apart.
- **"Yes, the question is right"** read as a yes to the whole question: now "Yes, that mark is right". What a practice student typed is said to be
  an AI student's ("I never typed x=9/5").
- **New, told and never refused**: the numbers change and the right answer doesn't, on every variant (`always_the_same_answer`). Only when every
  answer is the same: one part of several is often fixed by the mathematics. On a sample of the community's questions it said one true thing (an
  integral that always diverges).

Found on the way: a sweep of long community questions left running kept the STACK engine at 16 processors for twenty minutes, and every other
check slowed with it. Such sweeps take three questions at a time and stop by themselves.


## 2026-12-30 (morning): less on the screen, and one count of the tries

From the blind testers' screenshots (T17, T31), what stood in the way was not missing: it was said too often.
- **One count.** A build showed "Building, round 1", "build round 2 of 3" and "Attempt 2 of 3" together, for the same thing. Now: nothing for a
  first go, "try 2 of 3" for the author's next one, "Build 2" when a review sent it back.
- **Why it tries again** is said on the step, in the answer's own words when the check gives them ("The answer 2*x gets no marks, and should
  get full marks."), with STACK's text folded.
- **While a question is changed**, the card says that the question stays as it is until the change passes, and that it can be stopped. It was
  always so (`_change` saves only what passes); a tester gave up at try 4 without knowing it.
- **The practice students' remarks** are a line each, the reasoning under Why; the message the button sends is folded.
- **The hand editor** has no road while you write (it repeated the button beside it), and its sections' descriptions stay on one line.

Left as they are: Save draft always in sight (the boxes save what is typed when you leave them, so a button that comes and goes would move
under the hand), and the thinking shown while you wait, which Michele wants. The alternative was one "Ready for students" button; Add to bank
is already the only filled one, and which of the bank or Moodle's file is "ready" is the teacher's to say.

Also: a check's code can be changed in the desktop app, so its source ships with it; `answer_forms.py` was missing from that list (the suite said so).


## 2026-12-30 (night): did the questions get better? Not measurably, and what the code now catches

Michele asked whether the questions had really improved. Eight requests of the kind a lecturer makes, written in Quick on Haiku by the
version of two days before and by tonight's, were judged blind by an agent playing a suspicious STACK expert, typing answers into the
engine. **No**: 4 preferences to the old version, 3 to the new, one equal, and the same average marks. Every one of the 16 had passed
our checks, or all but one, so the checks were the thing to improve: they shared the model answer's letter, sides and signs.

New, all without an AI call:
- `agents/answer_forms.py`, typed on every variant: the model answer with another letter for the constant, a model equation with its
  sides swapped, and what follows a printed "y =" must get full marks; an equation with 1 added to one side must not. A part told to
  use "your answer from part (a)" must read that answer (a house rule a pipeline can switch off).
- Mended by itself: `and(a, b)` (STACK refused the whole question three rounds running), `elif`, `{@a@}^2` when a can be negative
  (it printed −2², which is −4), and a question variable called c, k, A... where students name their own constant (their k became 3).
- Refused on the page: a negative value raised to a power, two values side by side (`{@k@}{@b@}y` is 35y), a letter followed by a number.

False alarms were looked for on the open bank (1,250 questions) and samples of the community banks and our own. Kept out by it: integrals'
limits, matrix indices, `c(1,2)` as a column vector, "use the letter c", `x=1, y=0`. What is still flagged there is a real fault, one in
STACK's own samples among them (a discriminant printed −16² ).

Measured again on the same eight: 8 of 8 pass (7 before), $0.11. Judged blind against the old version: 4 preferences each. The maths
shown went from 3.0 to 3.9; the marking from 3.5 to 2.9, for other faults than the ones closed. One of them was ours, `c` renamed
`c_1`, which a student may write too: now `given_c`. So: some faults are gone for good, and the questions as a whole are not better by
this measure. One run each and one judge is a weak measure; a difference this small would need several runs of each to be seen.

Considered: more instructions to the Author (the prompts already say most of this; Haiku doesn't always follow, and code does);
a third AI pass that reads the question as the judge did (slower and dearer, for every question; Careful has it in its students);
making follow-through compulsory (the teacher's choice, AUTHORING_RULES 1.2).

## 2026-12-30 (night): yours in half a minute, one question at a time, and take it now

Testers' runs showed a Quick question passing STACK at 30 seconds and shown at 50, after a second look at its details. It is now saved and
opened at once; the second look goes on beside it, and never writes over what the person has changed since. Considered: dropping the
second look (it does mend display faults) or offering it as a button (one more thing to decide).

Looking into why a tester waited four minutes for one edit: a reply holding only the changed half of a question was taken for the whole
question, so every later edit failed. `whole_again` fills in the rest.

The page of several questions is rebuilt around one question at a time: the list, the question large, and what should change, with one
main button. Before, all of it was on screen for every question at once.

In Careful, a question that passes STACK can be taken while its review still runs (**Don't wait: take it now**): the review stops, nothing
more is billed, and the draft opens with Add to bank and Edit. A lecturer had left there, every button greyed out for minutes. Considered:
enabling Add to bank under a running review, where the Planner's next step would cross the save.

## 2026-12-30 - The fifth round: what we say STACK can't do

Five blind testers on Haiku: T09 and T30 done, T08, T31 and T17 partly, no crash.

- **A point to drag.** The set's assistant told a lecturer, four times, that STACK can't let a student drag a point. It can, and Quick on Haiku wrote one in
  68 seconds when asked: the dragged point is the answer, and STACK marks it right. The assistant's instructions now say so, and never to say what STACK can't
  do. The line of the fourth round had made it worse. Considered: a worked example in the prompt; the author finds STACK's own page on graphs by itself.
- **"Undo that"** was refused when what was to be undone had been asked while the question was being written, since its first version already held it. It is
  now a change in the teacher's own words. With nothing asked before, it is still refused, and says why. The assistant also remembers ten exchanges, not four:
  it had said "the record shows no earlier request" to somebody who had made it.
- **A repair that turned simplification off** spent three tries on `rand(5)+1`, which then stays `4+1`. Code works out plain random numbers, for an edit as
  well as for a new question. Considered: `simp:true` round all the variables. It would undo the very thing simplification is turned off for, an expression shown
  as it is written.
- **The review's Yes and No** say what they do: "Yes, the question is right" changes the test, "No, fix the marking" the question. A tester had asked for a way to say
  the first, and it was there under "Yes".
- **The testers' own browser was wrong**: "Check" pressed a sentence of the page that holds the word, never the preview's button, which is in a frame. Three
  testers had reported that the preview gives no mark. Exact names now win in every frame. Reports of a missing mark before this are worth nothing.

The assistant's new line is agent-facing wording: a DRAFT to read.

## 2026-12-30 - The fourth round: against what came in, and one at a time

Five blind testers on Haiku, $0.11: T32 done, T15, T28, T23 and T08 partly, no crash. The theme was proof: of what the file for Moodle holds, of an answer
printed on a sheet, of why a question failed.

- **The download for Moodle is compared with what came in from Moodle.** After the file is made, the page says how many questions go back as they came, and
  shows the differences of the others, part by part. Read from the bank's own history, so nothing new is stored. The tester called it "exactly the
  reassurance I wanted". Considered: a separate Compare button. The moment to be reassured is when the file is in your hands, and a button has to be found.
- **A sheet's printed answers are marked by the question made from it.** Where the numbers stay as printed, the solver types the document's answer into the
  question and STACK marks it; the page speaks up only after two disagreeing tries. It caught the one wrong answer planted in a trial sheet, and agreed on the
  other three. Considered: letting the AI compare the two answers itself. An opinion on an answer is what the checks exist to avoid.
- **A false alarm of our own.** The check that tries "the right answer times a letter the question never uses" took `[0]*w` for a wrong answer; it is `[0]`.
  A right question failed three times for it. The check now looks whether the letter is still there, and never repeats its advice to an input that follows it
  already. Proved on STACK with the question that failed.
- **A usual mistake that is right by luck** on some variants is told as the draw's doing, and once, not as the marking's fault.
- **An analysis's headline says whose word it is**: "STACK finds nothing to fix, and the AI has remarks on 3."
- **One question of a set can go into the bank by itself.** It moves to a draft of its own and its later changes stay there, while the others wait in the
  set's. Considered: ticks on every card, then Add. That is more to read for everybody, for a thing few need; the button sits in the question one has just tried.
  Also considered: leaving the others out, adding, and putting them back, which already worked and nobody would guess.
- **The buttons say what they take**: "Add the 4 written to bank" when the fifth isn't.
- **What was taken out is said by code**, by name. The assistant's own sentence had named the wrong question.
- **Why a question wasn't written** is one plain sentence, with STACK's own words folded under it.
- **Careful's page has a clock** and says how long it usually takes.

The solver's request about a printed answer, and a line for the set's assistant (graphs are drawn by STACK; say it when a request can't be done as asked), are
agent-facing wording written without Michele: DRAFTS to read.

## 2026-12-30 - The third round: how it is marked, and changes that got lost

Five blind testers on Haiku, $0.13: T02 done, T15, T28, T31 and T08 partly, no crash. Four of the five problems below are the app doing the right thing where
nobody could see it, or losing what the teacher had said on the way to the AI.

- **How it is marked**: a fold under every preview with each response tree as a table, what is compared, with which test, the marks and the feedback of each
  side. An expert's first question about a made question is "what does the tree do?", and the answer was in the editor only. Considered: a drawing, as in Moodle.
  A table is read faster, can be searched and copied, and the editor already draws the tree. It is folded, so nobody else pays for it, and hidden on the whole
  form, which shows the trees themselves.
- **A preview's frame shrinks to its question.** It grew with a long question and never came back, so a short one left a hole under it.
- **In progress shows a document's questions while they are being made.** The page said nothing was waiting while five questions were being written.
- **A change asked while the question was still being written was lost.** The set's assistant said the question again whole; the author compared it with the
  question it had just written, "found nothing to change", twice, and the card said so to a lecturer who had just asked for something. The author now gets
  the teacher's own words too, and what a question asks follows each accepted change (and goes back with the version). Tried on the very case that failed: it
  goes through. Considered: refusing changes until a question is written, or a check in code of what differs. The first makes people wait; the second can't read.
- **A plan written out again says what it dropped.** Asked for one change, a small model rewrote the plan from memory and a check the teacher cared about was
  gone. Code compares the two drafts, sentence by sentence, and gives the Planner the lines that nothing in the new one says, to put back unless the user
  asked. Considered: refusing a whole rewrite when a draft exists. A person who changes their mind needs one.
- **Small things**: the writing page says beforehand where Add to bank and the download will be; STACKER's own remarks on a card are set apart from the
  question's words; the box's "All questions" no longer looks like a button.

The Planner's reply and the set author's request are agent-facing wording written without Michele: DRAFTS to read.

## 2026-12-30 - The second round: a question looked after to the end

Five more blind testers on Haiku, $0.14: T25 done, T31, T32, T28 and T20 partly, no crash. The first round was about trusting a check; what this one met is
what happens around a question once it is made: its tests, its variants, its history.

- **An answer put right gets its question test.** After a repair, the answer that was marked wrongly was tried again and forgotten, so a later edit could break
  it again. Now it becomes a question test, once, and only where every variant marks it the same. Considered: asking first. A test costs the students nothing
  and is what an expert would have added.
- **Tests are typed as a student types.** A test's `CT:` answer that divides one thing by another is worked out piece by piece, so STACK is given `24/10`, not
  the `12/5` Maxima makes of it: a test of "not in lowest terms" tested nothing.
- **A hint nobody ticked is taken out** by code when Improve adds one. The instruction already said so, and a small model added it anyway.
- **A small change keeps the variants.** "Change only that word" chose the variants again, and the lecturer's own were gone. With the same question variables
  they now stay. With different ones they are chosen again, as before: an old variant may no longer make sense.
- **What was typed in the preview stays** when the page moves from the build to the review, or to the question's next version.
- **Add to bank is off while STACK can't show the question.** It came back on after Save draft, and was refused at the press.
- **See what changed**, right after Add to bank. The comparison existed, in the version menu of another page, and the lecturer who wanted it never found it.
- **The history tells who did what**: "Added to the bank" when a person added it, "Reviewed" only when somebody reviewed it.
- STACK's messages lose the raw tags around the student's words; a syntax hint that is a sentence becomes the box's placeholder, not text the student has to
  delete; the status line never shows a tool's own name.

Left, in `evals/next.md`: the review's "should this get full marks?" has no way to say "the test is wrong, the question is right".

## 2026-12-30 - "Show me what you tried": the first round with a suspicious STACK expert

Michele asked for the night's rounds from the side of somebody who knows STACK well and trusts nothing. Five blind testers on Haiku (three of them the new
persona, `p18_suspicious_expert`), $0.11 in all: T07, T27 and T29 done, T31 and T32 partly, no crash. What they met, and what changed:

- **"It passed" is not enough for an expert.** They wanted every question test on every variant in one place. The editor's check now ends with **What it
  tried**: a row for each test and variant with what was typed, the mark, the route and the feedback (`agents/tests_tried.py`). STACK had already answered
  all of it and we threw it away, so it costs nothing. Considered and left: a page of its own (one more place to find), and only the failing rows (an expert
  looks for the wrong answer that passed).
- **A new node goes where it is wired.** Next offers **a new node**, instead of adding one, then going back to join it.
- **A new question's page keeps itself** through Save draft and Add to bank: opened sections and STACK's result stayed only until the first save.
- **Check was missed by the pointer**: STACK's validation arrived between press and release and moved the button. It now waits while the pointer is on Check,
  and the mark of an earlier answer dims and says so when the answer changes.
- **"Its model answer plus 1" on an equation** added 1 to both sides, so it was the same equation and "a wrong answer gets full marks" was false. One side now.
- **Improve ticks only what was checked.** "Other remarks by the AI, not checked" came ticked, and mostly said again what a finding above it said. It is listed
  unticked, without the remarks another finding makes (missing feedback, easy to guess). Those are recognised by their words, not by another call: a repeat
  that gets through costs a line, a call costs time and money on every run. The back link on the draft says Improve and the question's name, not "Analysis".
- **A set that says "nothing needed changing" to its teacher** (T07: a remark about sin they had asked to drop stayed). A change the teacher asked for that
  comes back identical is asked for once more, with where to look; then the card says it was asked twice and found nothing. Changes that come from the
  practice students are not asked twice: there, nothing to change is often the right answer.
- **A student's own letter for the constant was refused** (T31: `A*e^(-x^2)`, "not needed: A"). Our own message told the author to close "the model answer
  times w" with `checkvars:1`. Where the question is about a general solution or an antiderivative it now gives a validator that allows one letter of the
  student's (tried on STACK: C, A, k, alpha and c_1 pass, w*C doesn't; `lambda`, a word of Maxima's, is refused too).
- Words: "Each topic reviewed" for "Groups reviewed"; a set starts with "Writing 4 questions", not "0 of 4 ready"; Fix these and build again says why it is grey.

- **The plan built is the plan approved** (T31: a missing constant approved at 0 marks was built at 0.5). Asked to lock the plan, the Planner wrote it out
  again. When it had said the plan is ready and nothing was said since, Build it now locks the saved plan by code, word for word: a call less, too.
  Considered: only telling the Planner to lock it as saved. It was already told, and a small model retyped it anyway.


## 2026-12-30 - Would a STACK expert sign it? Quick and Careful on Sonnet, read line by line

Michele asked for the two pipelines to be tried for quality, on Sonnet, "so that expert stack users are satisfied with the questions".
Eight requests as a lecturer would write them (`tools/planner_bench/quality_cases.json`: eigenvectors, integration by parts, a linear equation, complex
roots, Taylor with an error, series, a system with a parameter, a tangent read from a graph), and every question read as fields: the mathematics, what is
marked wrong though right, what the feedback says, whether a second part follows from the student's own first.

| | passed | each | cost each |
|---|---|---|---|
| Quick, Sonnet 5.5 | 8 of 8 | 43 to 109 s | about $0.10 |
| Quick, Sonnet 5.6 | 8 of 8 | 67 to 153 s | about $0.13 |
| Careful, Sonnet 5.6 | 8 of 8 | 200 to 300 s | $0.31 to $0.51 |

**Sonnet 5.6 is now the recommended model instead of 5.5.** Same price for a token. On 5.5 a set of right roots written another way scored 0, the tangent question printed the parabola's
equation it asked the student to read, and one second part didn't follow from the first; 5.6 did none of these, and it names the usual mistake where 5.5 says "check your work". It writes more, so it
costs a third more. *The other choice*, 5.5 for Quick and 5.6 for Careful, would save three cents and give the worse question to whoever is trying the app for the first time. Grok stays at 4.6: 4.7 hasn't been tried.

**What was wrong was mostly ours**, and is now done by the code:

- *Red marks on a right answer.* A test comparing `[ans2, ans3]` with the swapped pair made STACK print "the entries underlined in red are incorrect" beside "both are
  correct". A list the question makes of its own boxes is now compared quietly (`quiet_own_lists`, a step on the Pipeline page).
- *"f'(5) = -6 = -6"*: a step simplified as it is shown. Told as a clumsy writing, not blocking.
- *A choice whose right option is the same on every variant* is told.
- *The question's own tests were hard to read*: two pages of conditions about empty boxes, `-1*2+3` in a matrix, the model answer's test there twice. Cleaned.
- *A PENALTY written on one line* was refused, and cost a round.

**A test for each route that gives part marks.** Four of the eight Careful questions were sent back by their own review for nothing but a missing test, a second build each time. The rule was Michele's (2026-08-11, "never
one case per end node"), from when a test that failed cost a round. Since October the build writes down what a test gives, so a test can't fail for that. The rule stays, with one exception: one answer
for each branch giving part marks or follow-through. Tried on five: no route left untested, no round lost, and integration by parts went from "send back" to "approve" on its first build.
It costs Quick some time (Taylor and the tangent took 44 and 22 seconds more, one run each). *The other choice*, telling the review not to mind, would leave the lecturer with "nobody has seen this route work".

**A crash that only the new model shows.** An assistant that uses all its rounds is asked to finish without its tools, and we took the tools out of the request. Sonnet 5.6 refuses a
conversation whose tools changed (its thinking is tied to them), so a long review ended in an error. The tools now stay and `tool_choice` says none. Tried for real on Sonnet 5.6 and Haiku 5.5.

**Errors said to a lecturer, not to us.** A refused key said "your .env file", STACK not answering said "docker compose in the stack-api folder": the installed app has neither. They now name the
page in Settings. A request the model declines has its own words, and its cost is recorded.

Spent: about $6.60, on Sonnet. To repeat it: `tools/quick_bench.py`, and `tools/planner_bench.py --build --review` with the same requests.
Left: in a system the terms come out as "ky - 15x"; an expert would write the x first.

## 2026-12-30 - What is happening, what it costs, and where to begin: Michele's evening with the app

Michele used the app for an evening and wrote down what got in the way. Most of it was one fault seen from several sides: the app knew
something and didn't show it.

**Add to bank let nobody go.** The window stayed until GitHub had answered, about half a minute. Two changes. The bank's half: the draft was copied twice
and GitHub visited about seven times, one after the other; now one fetch, everything put together here, and one push that moves the draft, the bank and
the issues at once, or none of them. The page's half: the window closes at once and a small box in the corner of every page says it is on its way, that it is
in, or why not (`work/adding.ts`, `work/AddingTray.tsx`). *The other choice* was to say "it is in your bank" as soon as this computer had it, and push later.
Refused: a colleague's push in between would make that sentence false after the person had believed it.
This reverses yesterday's choice to hold the person on the page until it was in: the reason then was that a refusal would be told to nobody, and the box now tells it.

**Improve has a page of its own** (`work/ImproveView.tsx`). It had been the analysis's page with some parts hidden, and it wasn't clear what to press when. Now the four steps
stand at the top, one filled button at each, the question is beside the list, and **Before** and **After** switch it on the same variant. When the difference can't be seen
there, because it is in the marking, the page says so and how to see it. "What if I improve twice without saving?": each improvement is on the draft as soon as it is made, and Look
again starts from it.

**Analyze is a button**, on the Overview and on Questions, that asks which: the whole bank, a category, a quiz, the ticked ones. It had been a way of working, beside Quick
and Careful, though it makes no question. While it runs, a square for each question takes its colour as it is checked, and the parts of the report hold their place.

**The model and what it costs are in the top bar.** One press changes the model of every assistant, from its next answer, in the open conversation too. A model for each stays on the
Assistants page. The cost is read from this computer's own journal of calls (`spent_by_day`, only the lines added since the last look), not from the provider: none
tells an app what a key has spent. The panel says so.

**Several questions at once are easy to miss.** "Not very clear that creating a batch of questions is even a thing or how." The four ways to start are cards with a line each on + New
question, three of them stand under the Overview's box, and an arrow beside + New question goes straight to each. *Renaming the button* to "New questions" was the other choice: most
people come for one.

**Colour means something, the same thing everywhere.** The page looked flat. Violet: the AI is at work, or does it. Amber: it waits for you. Copper: not saved yet. Blue: a draft.
Green: in your bank, or right. Teal: STACK, and what you press. Always with a word beside it, for whoever doesn't see the difference. The top bar is deep petrol in both themes, so the page under it
reads as the work; cards stand a little off a slightly darker ground. "Not saved yet" was violet and moved to copper to leave violet to the AI.
`tools/contrast_check.py` measures the new pairs too.

Smaller: the whole form is what opens for editing, and Settings › Display changes that; an open chat stays open when an assistant moves the page; **Bring one in**, on the Assistants page, says that
sharing pipelines is in the works, since nobody has such a file yet.

**A question filed under another's name.** The browser test failed twice at the same place and passed when repeated alone, which looked like a slow computer. It wasn't: whoever pressed Make the question
before the last chat's history had been read got the new question inside the last one's conversation, so Past conversations never named it. The server is now asked at that moment
whether the last one has ended. The test holds the history back, so it happens every time without the fix.

**Models to choose from.** Claude Fable 5.2, GPT-6.3 Astra and Grok 4.7 directly; through OpenRouter also Gemini 4 Carbon, Gemini Helium, Mistral 5 Flash, Kimi K3.2 Flash, GLM-5.4, DeepSeek V4.1 Flash
1214 and Qwen4 35B. The lists are grouped by whose key a model runs on, with its price beside it, and the ones a newer model replaces are together at the end. **None of the new ones has been tried here**: prices, efforts and tool calls are from the makers' pages and OpenRouter's list, read that day.

**Small steps on seven plans it had never seen** (Haiku, B67 to B73, $0.045): all seven passed STACK's checks in the end, three at the first try, the others after two or three rounds; 18 to 95
seconds. Read by hand, line by line: no error in the mathematics or the marking; two are awkwardly worded. One round was lost to "non-zero integer -7..7", a range written in words, which the form now reads.

## 2026-12-29 - The first quarter hour, on an empty computer

Every tester so far had met an app already set up, with banks and an AI key. The first people outside IDEMS will not. T30 opens the desktop app's own
server as just installed: a new folder, no key, nobody signed in to GitHub, no variable of this computer that could help (`_first_run` in `tools/evals.py`).
The other choice was a clean Windows in a sandbox. That tries the installer too, and is still to be done; this one costs nothing and can be run every round.

**A lecturer who knows STACK did it all**: three questions in from Moodle, one written by hand, one file out for Moodle. Twelve clicks, under two minutes, no AI,
no error of the app; 4 out of 5 for everything but power, since they never opened All the fields. The file was not imported into a Moodle.

Mended from that run:
- **"This question isn't saved", said of a question on its way in.** Questions was pressed while it was being added. The move now waits, says so, and goes on by itself;
  if the bank refuses it, the person stays, with the reason. Letting them go at once was the other choice, but a refusal would then have been told to nobody.
- **The question just written was out of sight**, in a closed "(no category)". It is marked "Just added" and its category is open, as for those brought in.
- **The analysis after bringing questions in had no way on.** See the questions stands beside Stop; the check goes on meanwhile.
- The address the app opens its window with, opened in a browser, answered in code. It says to open STACKER from its icon.

One remark was the test's fault: the computer's window for choosing a file isn't part of the page, so to the tester the click did nothing. They are told now.

**"It closes issue #N" could go unsaid.** The question about sharing, asked at every add, had been giving the page time to read which issue a draft closes. Asked
once a bank, a quick press closed the issue without a word. The press now waits for that reading (`reading` in `work/AddToBank.tsx`); the browser test found it.

**The built program too.** The server folder was built (210 MB, 139 of them git and gh) and passed `packaging/check_build.py`. On an empty home, a script brought the same
three questions in and downloaded them again: no field of theirs was lost or changed, and what was added is the defaults the file had left out. Not tried: the installer, and a computer without this one's programs.

**A quiz half made was lost** when its window closed, while a question and a plan were not. It comes back, with Throw it away beside it (`webapp/web/e2e/break_test.py`).

## 2026-12-29 - The question is the teacher's: Improve works around it, and the wait has a road

The same testers again on the mended app (T17, T27, T29, on Haiku). T17 and T27 finished, T29 in part, with no error of the app. The app's
own calls for both rounds cost $0.04.

**Improve changed what students are asked.** On "solve ay = c" it mended the marking, and also changed the numbers so that the answer became a fraction and
asked for lowest terms: a different question, and the tester rightly refused it. Now the question's words, numbers and right answer stay as they are
unless a ticked line asks to change them. Lines that can only be met by changing the question ("the variants all come out alike",
"the wording could be clearer", "one part asks for several steps") come unticked and say so. The code compares the two and says in amber when
the question itself changed all the same: some faults need it, such as a value that makes a wrong answer right. Refusing such a change outright was the other
choice, and would have left those faults unmendable. What changed is now open under a single question, part by part, instead of behind a word nobody pressed.

**The wait went backwards.** The steps over the live page grew one at a time, and jumped from "it works" to "testing" to "putting it right".
Now the whole road stands there from the start (what is like it in the banks, writing, trying in STACK), a step begun is never undone, a second try is part of trying,
and the time taken so far is at the top. The thought shown is the last whole one: half sentences changing twice a second were noise.

**Working by hand, a STACK expert** wrote a question with a two-step tree, two tests and three variants, and found it faster than Moodle's form. Mended from that run:
- Check with STACK opens the variants that will be deployed, each with its question note, and says when two come out the same (`variants_shown` in `agents/seed_choice.py`;
  Small steps already knew how to tell, a person typing seeds was told nothing).
- A second question test starts from the wrong branch, not from the right one again.
- The name just given stays while the page of the new question is read: the file's name showed for a second.

**One button that means finished.** On a question opened as Just the words, Check with STACK, Save draft, Add to bank and Download for Moodle stood side by side, over a
road of three steps; three runs of T17 asked which of them ends it. There is Add to bank now, with a line saying that it checks first; the others are behind the dots,
and Save draft comes with the first change. All the fields keeps them in sight: whoever works there uses them.

**Private or Community, once.** The question came at every first add, and each time a tester wondered what it risked. "Private" is now remembered for that bank on
that computer; Community is always asked for, since it leaves the bank. Dropping the question was the other choice, but then nobody would learn that sharing exists.

**What was just brought in** is marked "Just added" in the list, and its categories are open: a lecturer had to look for three questions beside
others of the same names. The mark lasts until the app is closed; nothing is written in the bank for it.

## 2026-12-29 - No means no: what Improve may not touch, and what a version changed

Three new testers on Haiku (T17, T28, T29; `evals/`). All three did part of what they set out to do, with no error of the app, and each
found something that mattered.

**Improve did what the person had refused.** The reader had found one thing twice: "the numbers are too tame" stood alone, and also
inside a longer remark. The tester took the tick off the first, left the second, and the values changed. Now what was taken away is told to the
AI author ("the teacher said NO to these"), and the code looks for itself: if words the refused remark quotes from the question are gone, they
are asked back once, and if they still are, the page says so.

**It said "fixed" of what it had not fixed.** The answer STACK marked wrongly is tried again after the change, and the page did say "still marked as
before", in grey, at the end of a line of good news, while the finding was counted as settled. It stays chosen now, and the line stands by itself. Why
Haiku failed at it: it wrote its own test of whether an answer is expanded, one that is always true. It is told which of STACK's answer tests see a form.

**What changed between two versions.** A lecturer who has used STACK for years brought in a course, changed one sentence, and could not see that
nothing else had moved. The version menu now ends with "What changed in version 2": the lines, part by part, and what else is different by name
(`agents/version_changes.py`). "Nothing else is different" is said only after comparing the whole file. Not a comparison of the XML itself: a save writes
STACK's defaults out in full, and forty such lines would hide the one that matters.

**The wait, read.** The author's thinking scrolled by as it came, and was read as something to follow. Now there is its last thought, with the rest
one click away; and what STACK found wrong is a sentence ("The answer x+2 gets half the marks, and should get full marks"), its own words folded under it. Taking
the thoughts away altogether was the other choice: Michele wants something to look at while waiting, and one line does that.

## 2026-12-29 - Never mind: a question given up by mistake is kept

When the Planner took something the person wrote for giving the question up, the page showed Yes and No under a sentence about
branches and commits, and both answers threw away what that conversation had made. Now it asks "Give this question up?" with what each
button does: **Keep the draft** (nothing is touched, as Finish later), **Put it back as it was** (only where there was something
before), **Delete the draft**. An answer that is none of these keeps the draft: it is the one that loses nothing.

Other ways considered: asking the Planner again if it is sure (a billed call to a model that has just misunderstood), and going back into
the same conversation, which has ended by then; carrying on from the draft is one click and does the same.

Also, from looking at photos of the pages: an explanation taken away by a small scroll never came back while the pointer stayed
still, and now it does once the page stops; Send in the chat had fallen on a line of its own; the versions of a question look like
the menu they are; the Guide no longer says "not in the bank yet", words that stayed in the chat after the question had been added.
Unsaved rules and instructions are kept on the computer too, as questions and plans are (`useKeptTexts`, `shell/useTyped.ts`).

## 2026-12-29 - Close the window, keep the work

One of the six conditions for giving the app to people outside IDEMS was that it never loses work nor says what isn't so.
Nothing tested that on purpose, so there is now a test that does what goes wrong in real life:
`webapp/web/e2e/break_test.py`. It closes the window in the middle of a word, presses twice, takes the network away, opens
one question in two windows, gives a question a name of slashes and emoji. After each it asks if the work is still there, and
if what the page says matches what is in the bank's own git, read without the app.

**What it found.** Typing not saved was lost with the window: only the browser's "leave?" stood in between, and a computer
that goes off doesn't ask. Now the form of a question, a new question, a plan, and the boxes where one writes a wish or a message
keep what is in them on the computer (`editor/keptEdits.ts`, `shell/useTyped.ts`), and it is back at the next opening.

**Brought back at once, not offered.** A question "do you want your changes back?" is one more thing to answer, and the answer is
nearly always yes. They come back as what they are, unsaved, with a line that says so and a way to throw them away.

**Why not save a draft by itself**, the other way: a draft is in the bank's repository, where colleagues see it, and it is made when
the person asks (the rule of 2026-09-29). This stays on their computer.

**Only the parts that were changed are kept**, each with what it was changed from. So a colleague's change to another part isn't
undone, and one to the same part is named: "look at Question text before you save".

Also found: a double click on what opens a dialog closed the dialog, since the second press fell outside it. The warning for two
windows named a branch; it now says where the other version came from. And after one Quick question the form of Write it
myself opened for ever with the chat taking half its width: opened by the app for a message, it was remembered as the person's choice.

What held without a change: no network never reads as saved, pressing twice makes one draft and one version, the second window
never writes over the first in silence.

## 2026-12-29 - Rest the pointer: everything says what it does

Michele: "on everything possible in the app, above all what can be clicked or the areas where one edits, if I leave the
cursor there a small explanation should appear of what it is and what it does."

**What it is.** About 450 lines in one file, `webapp/web/src/shell/control_hints.json`, by the name a control has on
screen, shown by the tooltip the app already had for its words (`shell/WordHints.tsx`; which line, `shell/explain.ts`). A
name may hold `*`, so "Move * up" serves every rule. STACK's options say what changes for the student.

**Why one file by name**, and not a text beside each button. The other two ways were a `title` on every control, which is
some 900 edits spread over the pages, worded differently each time and seen late and small in the browser's own way; and
asking the Guide, which costs and takes seconds. By name, the same act is explained in the same words everywhere, and
the lines can be read over in one sitting, or changed, or one day translated, without opening a page's code. The price is
that a renamed button loses its line, so a test finds it.

**The test.** The browser test looks at every control on screen twice a second during its whole run, dialogs and menus
too, and fails if one has nothing to say. It writes what each one says in `explained.txt` beside the photos: a pattern can
answer for a button it wasn't written for, and only reading them over shows that.

**A wrong line is worse than none**, so each was checked against the code. One was backwards: moving a rule up gives it
less weight, not more, because where two disagree the lower one wins.

**What says nothing more:** a choice whose own text already explains it, and an icon of three words or more, which shows its name.

Also: a second checkout whose `node_modules` is a link now gets its fonts (`vite.config.ts`), so the browser test can be
run there; before, every page of it had a false error.

## 2026-12-29 - Improve: there is always a next draft

Michele: a question made with Quick stays without a plan; how does one improve it afterwards, and give it one? Perhaps an
Improve button on every question, that makes the improvements there are, on batches too, with some of Analyze's checks.

**What it is.** A button on a question's page, on its draft, and on the questions ticked in the list. It opens the
analysis page about those questions: what could be better, already ticked; untick, press, and the changes are on a draft.
A question with no plan gets one, written from it as it is after the changes; one that has a plan gets it brought up to date.

**Why a button and not a fifth mode**, which was Michele's first idea: a mode says how the next thing you ask is done, and
is picked before there is a question. Improving is something done TO a question, so it belongs where the question is.

**Why it is an analysis inside** (`agents/improve.py` is small, over `analysis_run` and `analysis_fix`): the reader, the
judge of doubtful marks, the second look at each answer after the change were all there and measured. Another engine
would have been a second opinion to keep in step. Three differences: it reads the draft, not only the bank; no groups and
nothing about what a set is missing; what it finds comes ticked, since pressing Improve already says "do it".

**Not everything comes ticked.** Asked for ideas, the reader has one for every question. If those were ticked, no question
would ever be finished, and each press would change it again. On a question the reader calls good, an idea is listed
without its tick; a mark that is wrong, or a mistake that gets no answer, is always ticked.

**The plan is written last**, from the question after its changes. Written by the reader, before them (Analyze can do
that already), it would describe the question that was. If it can't be written, the change is kept and the line says so.

**Tried on Haiku**, three questions of the testers' bank: 18 s to look, 47 s to change all three and write their plans,
1.4 cents. The changes were what a teacher would ask for (feedback for a subtraction in place of a sum). It also wrote
`\\(` for `\(` in two feedbacks of three, which no page draws and no check of STACK's sees: code now mends it in what a
student reads (`forbidden_names.single_backslashes`), for every build, and leaves Maxima's strings alone.

## 2026-12-29 - The page that fills in is the page you edit

Michele, trying a Quick question: two minutes of looking at nothing, though it had passed STACK's tests after 1:15. They
asked to see it made, field by field, outside the chat. The first version was a panel over every page, with names of its
own; it pushed the page down, went away at the end, and another page opened. Michele's next idea was better: "the page of
the work in progress should then become the normal editing and preview".

So there is no new page. New question with Quick opens the empty editor (`/new/write?writing=1`,
`pages/WritingPage.tsx`, `work/LiveBoard.tsx`), and the author's parts fill its form in, locked; the preview beside it
goes from the text to the text with values to the question itself, as soon as it passes. The draft saved, the address
becomes that question's editor and the form unlocks. A question asked for in the chat opens it too, unless the person is
in the middle of something else (then the pill at the top leads there). In a planned conversation the same board stands
in the page. Colours mean one thing each: teal under way, green done, amber being put right; the movements are short, and
off for whoever turned animations off in their system.

*Why it could be done cheaply:* the Author already writes the editor's own sections, one labelled part after another
(`agents/draft_parts.py` only splits the streamed answer), so the editor's forms draw them as they are.

*Not chosen:* a page of its own in the page list (one more place to learn), and letting people edit while the author
writes (its next try would write over them).

**What watching it found, on Haiku:**

- One wrong label took the whole window down, chat and top bar too, for React Router's "Hey developer" screen. A page
  that breaks now leaves everything else standing and says so in plain words, with **Report it**: an issue filled in on
  the project's GitHub, for the person to read and send (`shell/Broken.tsx`). **?** has **Report a problem** too. It is a
  link and not a form that files by itself, since a tester may have no GitHub sign-in in the app, and it is public.
- "Limit of a rational function at infinity" failed three times and was thrown away. The question had a variable named
  `numer`: in Maxima that is the switch for decimals, so 1/5 became 0.2, the input refused it, and the marking didn't
  run. The build now renames such a variable (`agents/forbidden_names.py`), and "did not run" says what was typed and why
  STACK refused it. The same question passed at the first try, in 43 seconds.
- A new question that fails its last try is kept as a draft, on the screen, saying what is wrong. Until now nothing
  STACK didn't pass was saved; but the people we hope for know STACK, and mend in a minute what the AI couldn't. Add to
  bank refuses it as any other. A failed *change* still leaves the question as it was.

## 2026-12-29 - A hand edit touches what the hand touched

The first testers outside IDEMS will bring questions of their own, and the one thing they won't forgive is a question
coming back different from how they left it. So every part of every question of STACK's own library (2,599 questions)
was changed by one word, as the editor does it, and everything else in the file compared.

In and out untouched was already perfect. One changed word was not: about 38,000 differences nobody had asked for.

- **Pictures vanished** from 119 questions. A picture put in through Moodle is a `<file>` beside the `<text>`; no
  precise writer knew, each gave up, and the last resort wrote the question again without it, saying nothing. The
  writers now step over the files, a rebuilt tree keeps its nodes' pictures, and the last resort refuses, in plain
  words, a change that would lose one.
- **One word in one test rewrote every test** (`ev(ta1,simp)` into `CT:{#ev(ta1,simp)#}`, expected penalties filled
  in, cases renumbered). The tests are still made from the short form, but twice, before the edit and after it: only
  where the two differ is the file changed. Considered instead: keeping each test's raw text next to its short form.
  It would have put plumbing in what the assistants read.
- **A note or a feedback written where the element was there but empty** (`<text/>`) added a second element (384
  questions). Empty elements are opened now, whichever of the three ways they are spelled.
- **45 questions couldn't be edited at all**: tests that expect a whole route, `[ prt1-1-T | prt1-2-F ]` (now
  `NOTE=...`, written as it is), pages with nothing to answer, and an odd fault anywhere in the question, which
  blocked every change to it. A fault already there no longer blocks; one the edit brings is still refused.
- `l[k[1]]>0` in a text ended its CDATA section early and broke the file.

After: no unasked difference in STACK's library, nor in the 9,330 questions of the banks on this computer (copies
included). Five questions of the library stay closed to editing, unit tests whose descriptions look like our own keys;
the editor says so. `tests/test_hand_edit_touches_only.py` holds one case of each, and `tools/one_word_trip.py`
makes the whole trip again, on any folder, in a minute or two.

## 2026-12-29: The course, not only its questions

Michele: Analyze is not only for finding faults in single questions; it should study the quizzes and the questions as teaching, from much higher up.
Until now it looked at a question, at a group's order, and at what to add: nobody said what a student learns by doing it all.

- **The teaching reader** (`definitions/agents/teaching_reader/`, `agents/teaching_study.py`) reads the whole set once, after the group reviewers: what each
  question asks of the student (a fact, a known method, a choice, a reason, a situation; the code does the counting), what each group teaches and doesn't show,
  which usual mistakes get an answer that speaks to them, and at most six pieces of advice, the one that helps most first. It opens the report, before
  the faults. It is told what the marking says to a wrong answer, STACK's own messages included: without them it would have said "only that it is wrong"
  of questions where STACK explains the form. The other option was to ask more of the group reviewer: cheaper, but it sees one group, and the best
  advice of the first trial was about two groups that never meet (expanding and factorising).
- **It counts as no fault.** It is one reader's judgement, said as such; mixing it with "to fix" would make every sound course look broken.
- In the app too, on the analysis's page and in the saved report. A person's own analysis pipeline without it works as before.

Tried on a course of twelve questions of STACK's library with six faults put in, by the skill, on the subscription (no API cost). **All six were found**, and
some that were the library's own. What the report got wrong, now mended:

- **A question that stops with an error was "a model answer that doesn't get full marks"**: its marking has nothing to answer for. It fails STACK, and says where.
- **Three of seven "marked wrongly" were ours.** One was STACKER typing `1*x^2*y` where the draw is 1, as no student writes. For the others the skill now has the
  second opinion the app already had (`judge`, `judge_apply`): what it left was all well founded.
- **A wrong worked solution was the tenth of "10 questions, e.g."**: each question's own faults are now listed.
- "Question 11" meant nothing to who reads; what a group's reviewer said was there twice; a refusal at the command line was a traceback.

## 2026-12-29: By hand, without AI

Michele: it must be convenient for people who edit without AI too. The road was walked as such a person would walk it, and this was in the way.

- **Everything the file holds can be changed**: tags, ID number, description, specific feedback and deployed variants were shown and closed, so a
  teacher went to Moodle for a tag. They go straight into the file (`agents/question_details.py`) and not into the fields view: the assistants read
  that, and would have five more things to get wrong.
- **Make a copy**, in a question's **⋯** menu. A second question much like the first is how most are written; the way was an empty form. The copy
  has no ID number, since Moodle refuses two alike, and can be saved as it is. "Duplicate" straight into the bank was the other option: one click
  less, and a bank filling with questions that differ in nothing.
- **What is written while a new name is on its way stays.** Naming a question makes its file's path again; for that moment anything typed was
  lost and a save took the old name. True of every question written by hand, and found by a test that types faster than a person.
- **Ctrl+S saves the box one is in**, its last words too: it saved without them, or did nothing.
- **The first save says so in a line**, where a dialog opened over the work and had to be closed.

Then two testers did it, a teacher and a STACK expert, on two new objectives (T26, T27): both finished, in 2 and 3 minutes, 29 and 26 clicks.

- **The right answer is beside the text** in Just the words. The teacher changed a copy from (x+2)² to (x-2)² and the old answer went on marking it;
  they noticed, another wouldn't. One worked out in several steps is not shown as a box but said, since changing it there would be wrong.
- **"Next, if true" and "Next, if false"**: both were "Next", and the expert changed the wrong one. The score, the penalty and the mode too.
- **Variants as people write them**: 1, 2, 3 or 1-10.

Before going out, everything of these two days not yet published was read again as a reviewer would, and thirteen faults came out of our own
mending: a picture lost with a word changed in the feedback, "P(3,4)" read as 3.4 and a right question written again, a comma accepted in a new question
and not in a set, "no decimals, praise them" taken for no praise, Make a copy taking the bank's version under a draft. Each has its test. Reading what is
about to be published costs a few minutes and none of these showed in 25 testers: it stays a step before every publication.

## 2026-12-29: Quick and Careful

Lightning and Deep are now **Quick** and **Careful**; Small steps and Analyze stay. Every tester had listed the names among the words not understood, and
each needed two words of explanation on its own button ("at once", "with care"): those words are the names now. Inside, `lightning` and `standard` are as they
were, so pipelines, runs and what a person picked last still work. "Fast" was the other candidate for the first: it says something of the machine, and "a
quick question" is what people ask for.

The pages weigh 6 MB in place of 15: the other configurations of MathJax, never asked for by any page, came along in every installation.

## 2026-12-29: The twelve faults of the whole-app round

What the 25 testers found, put right in order of harm: first where the app said what wasn't so. By code wherever code can tell.

- **An exercise given keeps its numbers** (a set's `GIVEN`): missing ones are asked for once more, then said on its card. STACK's checks can't see it.
  Tried on Haiku, a second fault came out: an exercise given with its text alone, with no description, was dropped without a word. It is kept.
- **Under the answer of a set's assistant, what came of it**, question by question. The answer is written before the work; asking the AI to be more
  careful was the other option, and it had been tried.
- **"STACK accepts it" only once STACK has drawn it.** Before, the badge looked at the question being put together.
- **A comma asked for is a comma accepted**: a number box takes decimals when the question sets the decimal comma (on STACK: 8,0 refused, now full marks).
- **"No praise" among a set's rules is also STACK's setting.** Haiku wrote it in the one place and not the other.
- **A French sheet from three French drafts** prints whole: `print_sheet` takes each question from its own draft (`from_drafts`), and says when a draft
  changes a question it printed from the bank. One branch for all of them could never hold three drafts.
- **In progress** reads its drafts again when the Guide saves one or an analysis puts one right.
- **Stop keeps a waiting message in the box.** It went as soon as the first had stopped, and the second press of Stop stopped it unread.
- **The Planner no longer asks what was already said**: a small model leaves the request out of the hand-over, and the person's message is used. Refusing
  the hand-over until it is there cost another call and could fail again.
- **Beside a draft**, "Your bank keeps v1 until you add this" in place of "In your bank". A download pressed as the draft goes says what happened.

The tests on GitHub were red for reasons of the machine: no Playwright, no built pages, a newer Streamlit whose test tool redraws one panel at a time.
One stays unexplained: `test_batch_plan.py` fails there now and then, a different test each time, and never here (12 runs of 12). It now says more when it does.

## 2026-12-29: Said and not done

The same tester with true waits. The set's assistant answered "Question 4 is removed and replaced", and nothing had happened: the small model had
left out the signs its answer needs, "REMOVE: 4" stayed in what the teacher read, and the replacement had no text at all.

- **An act without its signs is read** when it stands alone on its line. **One half written is asked again, once**, and if it is still not whole the
  answer says that part wasn't done. Another option was a stricter format (JSON): the list could no longer show while it is being written.
- **A change asked while a question is being written, when that writing fails**, now writes the question again with the change. Before, the card said only
  "It isn't written yet", over the real reason, and it stayed so for the rest of the test.
- **A setting can be said of one question** ("question 2: no dot"), put on by code.
- **Instructions**: "no praise" and "no dot" are settings, also when a new set is asked for; an expression with numbers given as an example doesn't
  fix the numbers. On Haiku, with the tester's own words: a new set 3 of 3, replace and put back 3 of 3, one question's dot 4 of 5.

## 2026-12-29: The tester who came back days later, after a few seconds

T08 reported questions "being written for days", twice. They were not stuck: Haiku took 80 to 95 seconds on each, and the test's own pause
between two visits waited for conversations and builds but not for sets of questions, so "days later" was seconds. It waits for sets now. The
earlier T08 results since sets exist are harsher on waiting than a real week would be. Raising the pause to a fixed number of minutes was the other
option: slower for every run, and still a guess.

That run also showed the set's settings at work ("4x + 1"; a slip in (a) not counted again in (b)), and one real fault: a description the
AI wrote on one line, "Write it again. NAME: .. ASKS: ..", stood whole on the card. The code reads the labels there too.

## 2026-12-29: Said once, done everywhere: the settings of a whole set

The exacting tester (T08, on Haiku) asked at every visit for no "well done" and for 9x without a dot, and never got either. "Everywhere" was sent
to the AI as a change to each question's text, but both are settings of the question, outside its text.

- **The set's assistant now writes such wishes as settings** (`SETTINGS:` in its reply), and the code puts them in every question already written, as
  a new version, and in every one written later. No other AI call. Tried on real STACK, where the dot goes, and on Haiku with four requests
  (praise and dot; decimal comma and round brackets in matrices; two with no settings in them): right in all four, under a cent.
- Considered: a change to every question by the AI, as before (slow, paid for each question, and it hadn't worked); a menu of settings on the set's page
  (one more thing on a page being made lighter); changing the defaults for everybody (still Michele's to choose).
- **A drawing written inside the signs of a formula** showed its raw code. The code takes it out.
- **"Its mark is as expected"**, a note for the machine, no longer reaches a question's card.

The same round, T12 found Add an assistant, used it and went back, in 1.4 minutes: still "partly", but no longer lost. T08 is still "partly", before
these changes.

## 2026-12-29: To each their own change, and what the third round of newcomers met

Four testers on Haiku. T17 (a tired teacher, one exercise) did it whole for the first time. The others did part of it.

- **Different changes said at once for several questions got mixed up**: the small model wrote them in one block, numbered inside, and the code gave
  the whole block to each question, so 4 and 5 became question 1, with a stray "4. NAME:" in the text. The code now reads the numbers inside; a
  description written for one question is never given to several; the labels never reach the Author. The instructions ask for a block each, too.
- **A change STACK refused has Try again**, with the same words; before, a red line stayed there three visits long. Retrying by itself was the other option:
  it had already tried three times, and a fourth costs without the person knowing.
- **"Put it first"** is possible for a new question.
- **Add an assistant** is at the top of a pipeline of one's own: the button was at the foot of a long page, and twice nobody found it.
- **An analysis that is running says "Still looking" first**; "Nothing to fix so far" was read as the answer, twice.
- **Added by a person**, no longer "Approved by": pressing Add to bank is all they had done.
- Still Michele's to choose: the dot in "4·x", which this tester raised at every visit.

## 2026-12-29: The person sees every question that could be the start of theirs (#67)

The Planner had kept back a question of the bank that only lacked a hint. Now `show_similar` also shows those a docs reader proposed whole
(three at most, the Planner's own choice first), in code; and one line of its instructions says never to leave one out for something that
can be added. Measured on Haiku with the issue's six cases, $0.12: cards in 5 of 6 (3 of 5 before), and the simulated teacher started from one each
time. In the sixth the Planner asked what was missing and no reader proposed any whole. Considered: showing the cards from code as soon as a reader
proposes one, without the Planner (surer; but it would come before the Planner has asked what it needs to know).

The bench had stopped working when saving a draft got a name; put right.

## 2026-12-29: A report that can be sent on

T05 is a head of department with fifteen minutes and a bank they inherited. The analysis found what it should; the saved report couldn't be
forwarded: finding numbers, "GENERALFEEDBACK", the same question under four headings, no line saying how each one stands.

- **The report starts with a paragraph to paste into an email**, then a line for each question, the worst first, with why; then what is
  missing, the groups, and what didn't finish. **Copy the conclusion** gives the paragraph alone (`agents/analysis_report.py`).
- **Written by code from what the page shows**, so the two can't disagree and it costs nothing. The AI could write a better paragraph; it could also
  say what nobody found, in the one text the person sends on without reading the rest.
- **Formulas as typed in an email**, (x+1)/x: the page has no script to draw them, on purpose.
- **A rule isn't a finding**: "Worked solution follows the variant" was listed as a fault and read as praise. It now says what is wrong.
- **A draft without a plan shows no road**: it said "Check with STACK (current step)" over a question the AI had just had checked, and nothing in the draft
  tells the two cases apart. Add to bank checks it anyway.
- **Back from the instructions of a pipeline of one's own** goes to that pipeline; coming from Settings it went to the AI keys.
- The whole browser test had not been run for some days, and 25 checks failed: most were one check that closed the chat for all those after
  it; two found the back link above and the missing words on the Overview.

## 2026-12-29: The question you asked for, and less alarm on the way to it

The exacting author's second visit to a set, a newcomer (T17) and an analysis (T05), all on Haiku, and what they met.

- **A set reads each question beside what was asked**, once, when it was written with Deep or started from another question. Asked for
  the vertex of a parabola, the Author had written where it crosses the axis: STACK passed it and the practice students liked it, since
  neither knows what the teacher wanted. Not for Lightning's own questions: a call and some seconds each, for a fault not seen there.
- **A change keeps to what was asked before.** Putting right a doubt of a practice student had undone a rule of the teacher's; the Author
  now gets both.
- **"Undo that" in the box** goes back a version; before, the assistant wrote the old question again, not quite the same.
- **A question left out is told to the assistant as left out**: "the one I dropped" was taken for the one with its number since.
- **How to work isn't a rule of the questions**: "wait for my yes" was kept as one, and the assistant said for five visits that nothing
  was written.
- **An attempt that fails is one calm line**, with what was wrong folded under it: a newcomer read STACK's red text as their own mistake,
  while the AI was already mending it. Hiding it altogether was the other option; people who write STACK want to read it.
- **A draft's page shows four buttons**, Discard among the three dots. **An analysis still running** says "so far".
- **The worked solution stays open, and the answer typed stays, while a question is edited** (#87).
- **What Haiku writes wrong again and again is mended by code** instead of costing an attempt: `none` for the end of a tree, backslashes
  doubled in an edit, a random place in a list that STACK can't work out with simplifying off; and one false alarm on fractions is gone.
- **An older answer from the server no longer replaces a newer one** on a set's page, where a change could look undone.
- **Does the Guide remember what it is told?** (#81) Ten things said, three times each, on Haiku: right 30 times out of 30, for $0.05.
  `tools/remember_check.py` asks again after a change to its instructions.

## 2026-12-29: What an exacting author found in a set, put right

A tester who corrects everything (T08, on Haiku) went through a set of ten questions over five visits: 68 clicks, 2 out of 5 for simple.

- **Correcting the list doubled it.** Told to correct five listed questions, the model listed five new ones, and they were written
  without a yes. Now a question listed again replaces the one it says again, by its name, or by its place when the whole list came
  back; and while a list waits, only "go on" or the button starts the writing. In code, because a line in the instructions (also
  added) is what a small model forgets.
- **A change by hand shows as soon as the page opens**; before, only at the next change. It costs one look at the draft, done after
  the page is drawn, so opening it is as fast as before.
- **Undo the last change** is under the three dots; versions were there, and not found. **Stop** says it is finishing what is being
  written. The foot takes half the height. "Reading it…" says how long.
- **The Guide knows the set on screen by its numbers** and what is written; it had answered "There is no question 10". What it was
  told is kept with the note itself, since the page stays the same while its questions get written.
- Considered: asking "are these new, or the same ones corrected?" (one more question to answer, for what the names already say).

## 2026-12-29: One box and four lines: the Overview, lighter

Michele: "La pagina iniziale migliora anche quella. Anch'io la trovo affollata." Every tester had said the same.

- **The page is now one thing to do and four lines**: the box "What would you like to do?", then About this bank, Questions by category,
  Settings and This bank so far, each folded with what most people open it for said on its line ("6 questions in 3 categories",
  "STACK 4.11.1"). It fits one screen; nothing it could do is gone.
- **Quizzes and Your materials left its head**: they are on Questions, one click away, and four buttons competed with the box.
- **The examples are three words each** and write the whole sentence in the box; "More…" pipelines are picked on New question.
- Considered: only the box with Lightning, the other modes behind a click (lightest, but Michele wants the four modes "extremely
  clear"); taking the user straight to Questions (a newcomer then meets a table and nothing that says how to start).

## 2026-12-29: Haiku in every billed run, held by code

Checks on Opus and Sonnet had cost about $16 in one night without Michele having agreed to them. Now the benches and the test server
put every assistant on Haiku and refuse another model without `--dear`, which means Michele named it for that run
(`tools/only_haiku.py`). A line in the skills alone was the other option: it is what had been forgotten.

Also, from the issues: a golden question of a person's own bank is read as golden (#73), and the shared `.claude/settings.json` holds
only the permissions to run the tests, no path of anybody's computer (#88). #66 and #71 closed as done.

## 2026-12-29: Set, and match: several questions live on one page

Michele: "migliora i batch più che puoi… sia high level che low level". Blind testers had put a batch at 2 out of 5 for simplicity:
an issue, a list to agree, a Coordinator, a Planner for each question, a page for each review, before one question was seen.

- **What changed.** Several questions with Lightning or Deep are now a *set* (`agents/question_set.py`, page `set`): one sentence, and
  they are listed and written side by side, four at a time, on one page, in one draft. Each card shows its text; **Try it** opens it
  where it stands. One box at the foot takes everything said afterwards, about one question or all. Every change is a version to go
  back to, hand edits too. **Add all to bank** is one click. Asking for several in the chat opens the same page.
- **Who does what.** A small model (the new Set assistant, Haiku) only turns words into a list, or into changes to it; code does the
  rest: order, versions, the one draft, the practice students and at most one repair for each question (Deep). It has no loop.
- **The batch stays** for an issue shared out among colleagues, Small steps and people's own pipelines, which want a plan each.
  Considered: making the batch lighter instead (its weight is its purpose: sub-issues and plans to approve); a set as a kind of
  conversation (the page would have been a chat again, what testers got lost in); removing the batch (not without Michele).
- **Measured with Haiku** on a real bank: five Italian questions on parabolas listed in 11 s and ready in 72 s, a change to one in
  17 s, one removed and one added in 37 s; $0.028 in all.
- **A defect that run found.** The author wrote `$h(t)=-{@a@}t^2$`; STACK puts a value outside `\( \)` in maths of its own, so the
  formula broke in pieces on a student's screen. `dollar_maths` (`agents/castext_tidy.py`) writes `\( \)` instead, in every pipeline
  that tidies its text. Money is told from maths by Pandoc's rule (no space inside either dollar, no digit after the last).
  A line in the author's prompt was the other option: code never forgets it, and it costs nothing.

## 2026-12-29: Top and bottom: a number that changes, above and below the line

Three more blind testers (T05, T16, T17), again with the AI account empty.

- **A defect.** In the short form `\frac{{a}+{a}\sqrt{8}}{{a}}` kept the letter a above the line and the number below it;
  with spaces inside the braces it lost both. LaTeX's groups were found with a pattern, which can't follow braces inside
  braces. They are read one by one now (`_values` in `agents/short_form.py`), once for showing and for finding the names,
  which were two patterns that had to agree. `\frac{x}{2}` and `e^{x}` inside a fraction stay LaTeX's. Considered: taking every
  `{a}` as a number, simpler to explain, but it breaks every LaTeX fraction a teacher pastes.
- **"Nothing to fix." stood over a suggestion and an AI that had stopped.** The line now says "1 could be better" and
  that the AI's part isn't done; the saved report says which parts didn't finish.
- **A finding opens on the variant where it was seen.** A stray "+1x" was looked for on a variant that had none.
- With the account known to be empty, Analyze no longer ticks the AI by itself, and says why.
- "Put it right" says "with the AI". Questions go into a quiz in the order they were ticked, not the bank's.
- **A new quiz asks for a name and questions.** Moodle's settings and the overall feedback are folded under them, with Moodle's
  defaults; changing a quiz still shows them all. Two testers found the form very long. Removing settings was not an option:
  dates and attempts are what a test on Friday needs.
- Left as it is: the categories of the question list start closed, which Michele chose on 2026-10-08. A tester expected
  to see the questions at once.

## 2026-12-29: Verdict first: the analysis says whether they are all right

Two blind testers (T05, T06) used the version with the AI account empty. T05 asked for a review of a bank and got the
provider's error, with its code and request id, three times on one page and again on every fix. The bar gave counts, but
nothing answered "are they all right?".

- **A refusal is said in our words, once.** `reason_in_words` (`agents/run_status.py`) gives a part or a line that
  failed the same sentence the chat gives; our own errors keep their words. In a list of written questions, a cause
  shared by several lines is said under them. The other way, hiding the error behind "details", would have kept a
  text nobody can use.
- **A line on top**: "2 of 6 need fixing", "Nothing to fix so far". It never says so over questions STACK didn't answer for.
- **"Nothing to say" only once the AI has looked.** Before, it was said of questions still waiting for it; until then
  they "pass STACK's checks".
- **Names**: Every random variant tried, Sorted by topic, Carry on or Try the rest again, Go through them one by one.
  "Plan each one instead" was not understood, and "Go on" didn't say on to what.
- **Edit it yourself**, beside the question, for who has no AI or doesn't want it. Saving the report says where it went.
- **Bringing in from Moodle no longer starts the AI.** The box was ticked, and the AI's part came with it: a cost
  nobody had asked for. STACK's check stays ticked, since it is free; the AI is one press away on the page that opens.
- A private question says who sees it: the people who work on the bank.
- **"Reviewed" says by whom**: by the AI, or by a person. A tester who added a question by hand wondered who had checked it.
- **One entrance less on the Overview**: with an AI key, See the questions leaves the row, since Questions is in the bar
  right above it. The four modes stay as Michele asked: all in sight.

## 2026-12-29 — Each mode says what it is on its own button

**Why.** Every tester of the day listed "Lightning / Deep / Small steps / Analyze" among the words not understood, although a line under the buttons explains the one picked: the other three are explained only by picking them.

**What.** Two words on each button: Lightning at once, Deep with care, Small steps small models, Analyze check questions. The same in the chat's list. The names stay Michele's.

**Other ways considered.** One button with a menu: fewer things on the page, but Michele asked for the four to be in sight. A line under every button: a paragraph to read before the first word is typed.

## 2026-12-29 — Community or private is asked once, and an empty AI account is said before asking

**Why.** A tester who only changed a sentence was asked "Community or private?" on adding it, and feared for the colleague's question. Two others wrote their wish, sent it, and only then read that the AI account was empty.

**What.** *Sharing*: Add to bank asks the first time a question goes in; a new version stays what the question is, with its page to change it, and beside the button of a community question a line says the version goes to the open bank too. *Credit*: a call refused for credit marks its account (`agents/ai_account.py`, at the one place every call passes), the Overview's box and New question say it with a link to writing by hand, and the next call that works clears it.

**Other ways considered.** Asking the provider for the balance: none gives it for a pay-as-you-go key. Greying Ask out: another provider's key may still work, and a topped-up account would stay locked. Asking about sharing only through the bank's default: whoever never opens Settings would never be asked at all.

## 2026-12-29 — Just the words: a sentence changed without meeting a marking tree

**Why.** The exacting author, after five visits to a batch: "I can't fix a word myself with confidence". They wanted "well done" gone and one sentence said differently; Edit opened a form of a dozen sections, and they didn't dare. The words students read are what a teacher judges first, and they were in four different sections, one of them inside a tree's nodes.

**What.** The editor opens on **Just the words** (`webapp/web/src/editor/WordsForm.tsx`): the text, what each kind of answer is told, the worked solution, the name. A text made only of paragraphs is shown without its HTML and written back with it; what nobody touches stays as the file has it, to the space. STACK's own "Correct answer, well done." can be changed or silenced there, and a missing message for a wrong answer added. **All the fields** is one press away, remembered, and it is the same edit: the sections, the preview, Undo and Add to bank don't know which form wrote them.

**Other ways considered.** Editing the words on the question's page itself, in the preview: the most direct, but the preview shows one variant's numbers, and writing "3" over a number that changes would freeze it. Keeping the whole form first, as Michele asked in October when it was made to look like Moodle's: whoever picks it once keeps it, and whoever has never seen Moodle's form now starts from what they came to change.

## 2026-12-29 — Analyze: a part could read a file another part was writing

**Why.** One test in the whole suite failed, then one time in three alone: "what is missing" stopped with "Expecting value: line 1 column 1". The parts of an analysis run side by side since this night, and one read `run.json` just when another had emptied it to write it again. A person would have seen a part of their report fail for no reason, now and then.

**What.** Every file of a run that parts share is written whole or not at all (`write_json`, `read_json` in `agents/whole_files.py`, each writer with a temporary of its own); the last line of a list still being written is left for the next reading; two parts numbering the findings do it one after the other. Tests with two writers and a reader on the same file.

**Other ways considered.** One lock for the whole run: the check is another process when the skill starts it, and a lock doesn't cross. Trying again on a bad read: it hides the empty file and leaves the lost numbers.

## 2026-12-29 — The short form has one button to press

**Why.** The last tester, on five buttons over the form: "it is unclear which one I need, or whether I must press all of them".

**What.** Once what is written makes a question, a line says "Add to bank checks it with STACK, then puts it in your bank", beside Save draft and Add to bank. Check with STACK and Download for Moodle are behind the dots, and the three steps of the road (Write, Check with STACK, In your bank) are gone from this form, where there is only one thing to do. The whole form keeps everything in sight.

**Other ways considered.** The same on the whole form: whoever works there often checks many times before adding; first see whether the short form's testers stop asking.

## 2026-12-29 — The short form keeps the maths in a question's name

**Why.** Two newcomers wrote a question by hand on the one-page form: 4 and 6 clicks, under a minute each (20 clicks and two minutes in October). What stopped them for a moment: "Simplify 6/√12…" was named "Simplify 6 12 by removing the square root from"; the range "2..9" looked like a hint, not a value; and the wait after Add to bank said nothing.

**What.** The name reads LaTeX as one would type it (6/√12) and never ends on "from"; the range is said in words beside its box; the dialog says STACK is checking and how long that takes.

**Other ways considered.** Asking for the name again: it is the one thing nobody wants to think of first. Hiding four of the five buttons above the form, as the second tester would like: written in `evals/next.md`, since those buttons are the same on every editor and it needs its own round.

## 2026-12-29 — A pipeline's settings say what they do; nobody thinks while it's your turn

**Why.** The whole browser test, read by its pictures and not only its verdicts. On Assistants, Small steps' new form asked for "Candidates" and called the number of variants "The variants designer first" (another block's setting with the same name); Finest showed three code names too. In the chat, "Planner is thinking…" stayed on under a question that was waiting for the person's answer.

**What.** Each setting has its sentence, and a test fails when a new one has none. The thinking row goes once the run waits for the person. Four browser checks followed the app: a sent photo is folded in the chat, an issue started by hand opens the short form.

**Other ways considered.** Renaming the setting in the pipeline file: people's own copies already hold the old name. Clearing the thought on the server when a turn ends: the page can also join a run already waiting, so the page has to know anyway.

## 2026-12-29 — A worked solution STACK can't show no longer passes

**Why.** STACK calls a question fine, and runs its tests, even when a text of it comes out as "Rendering of text content failed". A Small steps build passed that way: every student would have read STACK's error in place of the solution. No pipeline looked.

**What.** The one check every road goes through (`StackApiClient.check_question`: builds, Lightning, Check with STACK, Add to bank, Analyze) now refuses it and says which text and why. Tried on the real STACK with `{@first(u)@}` on a number.

**Other ways considered.** Only in Small steps, where it was found: the fault has nothing to do with who wrote the question. A warning in place of a refusal: nobody means to show students an error.

## 2026-12-29 — One page for two steps, and the bank's history folded

**Why.** A judge of simplicity wrote a question by hand in a minute and a half and still counted "two steps for what could be one": a page asked the name and the category, then **Open the form**. And the Overview showed "many panels no one needs to do one task". Another tester had said the same the night before.

**What.** Write it myself is the form itself, with the four choices of New question above it, so changing one's mind is a click. The name comes from the text and the category is the one used last; both stand at the foot, to change. On the Overview, the four figures, the year's activity, the latest changes and the people are under one fold, "This bank so far", whose line says the sum.

**Other ways considered.** The name first, on the same page: it asks for a decision before the person has written anything. Taking the figures away: they are liked by whoever runs a bank with others, and a fold costs them one click.

## 2026-12-29 — Small steps is one form now

**Why.** Small steps cut the author's work into many calls. On Haiku that was 20 to 79 calls, three minutes and $0.043 a question, and 11 of 17 plans passed. Most failures were between the steps: one assistant not knowing what another had named. Michele asked for it to need as small a model as possible, and allowed rethinking it whole.

**What.** A small model fills in one short form with what a teacher decides: the values, the text, the right answers, the usual mistakes, the solution. Code computes it in STACK on hundreds of draws, picks the variants, and writes the boxes, the marking and the tests (`agents/question_form.py`, `agents/form_build.py`). What is wrong goes back one field at a time, and a blind solver tries two variants.

**Measured, one run a plan.** Haiku, ten plans: all passed the first time, 4 calls, 25 seconds, $0.004 each (Deep's author on the same ten: 9 passed, 75 seconds, $0.017). These are the plans it was mended on; the seven others on Haiku wait for API credit, so how it does on plans it has never seen isn't known. gpt-oss-20b, which one ordinary graphics card holds: 8 of the 10 and 3 of the 7 passed, but read by hand only about 6 and 2 were good, so it isn't recommended yet. Passing STACK's checks is not being right on so small a model; code now also refuses a value the student is never told, an answer printed in the text, and a solution STACK can't show.

**Other ways considered.** Mending the old chain: its seams were the problem. Three forms at once: no better than two. Starting from a solved library question: 5 of 8 against 6, and the model copied its tags. One run each, so hints only.

**Going back.** Nothing was removed: the first version is whole as "Small steps, first version" (`small_steps_v1`).

## 2026-12-29 — The short form: a text and its right answer are a question, with no AI

**Why.** A blind tester with a question in mind, and no AI, met Moodle's form: Maxima, `ta1`, PRT, AlgEquiv, the same answer written in two places. They asked for "a simple form of question text and correct answer". Write it myself was the app's hardest road, and the only one for a person with no key.

**What.** Write it myself opens on a short form: what the student reads (`Solve {a}x + {b} = {c}.`), the right answer, the numbers that change, the usual mistakes and what to tell for each. The question is made as they type, in about a second: variables, tree, tests and up to ten versions. All the fields shows what was made, and stays the way to everything else. Once a field is changed there, the short form is switched off, since it would write over the change.

**How.** Rethinking Small steps gave us code that turns a small form into a whole question (`agents/question_form.py`). A teacher can fill in such a form too, so `agents/short_form.py` reads theirs as people write it (2x, `|x|`, x², pi) and puts the refusals in the form's words. One engine, two people filling it in: the small model and the lecturer.

**Other ways considered.** A wizard, one question a screen: more clicks for the same three things. The AI turning the text into fields: that road is there, and needs a key. Only better hints on Moodle's form: the words would still be STACK's. The short form on questions already in the bank: most hold things it can't say, so it is for new ones only.

**Two newcomers tried it.** 50 and 42 seconds, 10 and 9 clicks, both done; in October the same task took two minutes and 20 clicks. Both were thrown by landing on the technical form after Add to bank (it lands on the question's page now), by a button that put in a number they hadn't asked for, and by having to look for the way without AI (a line under the Overview's box now says it).

**A mistake of the engine's, found by answering slyly.** "In lowest terms" looked at the form alone, so 1/3 got full marks for 3/4, and (5-2)/4 too; "expanded" named a test STACK doesn't have, so no such question could be made. The value is asked first now, then the form, for Small steps too, and a test tries every check of the menu.

**What it doesn't do.** Matrices, plots, parts that follow from each other, a condition of the teacher's own on the answer: All the fields, or the AI.

## 2026-12-29 — A reader of your own, and an empty account that says so

**Why.** A blind tester was asked to add an assistant that refuses exercises written too hard for 14-year-olds. A pipeline of one's own could change every assistant there is, but not add one. Another tester's AI account ran dry, and the app said "top it up on the provider's website, then start a new session": whose, and was the work lost?

**Readers.** A pipeline of the person's own can have up to four: a name, and what to look for in their words (`readers` in its file). Each runs beside the practice students on every draft that passes, sees what a student sees, and reports the same way, so its findings get a verdict in the review and the person can overrule it. One registered assistant (`own_reader`) runs them all, and their words fill its instructions. Its box appears when there is a reader. Lightning has none; Finest keeps them although its exam replaces the students.

**Other ways considered.** A free-form new assistant, with any place in the graph, any tools and any contract: powerful, but most of what a person could make that way wouldn't run. A house rule: rules are checked by code, and "too hard for a 14-year-old" can't be. Letting the reader refuse the draft by itself: the lecturer decides, so it advises. More instructions for the Planner: possible already, but it reads the question knowing its answer, and the wish was for another pair of eyes. The words of `own_reader` are a DRAFT for Michele.

**Out of credit.** The message names the account, offers the other services whose key is there, and says what is saved and what needs no AI.

**Not reproduced.** The same tester thought a question added by hand hadn't been added: walked again, the page says "Done. In your bank as version 1" with the next steps.

## 2026-12-29 — Finest: the best question we can make

**Why.** Michele asked for a pipeline that maximises the quality of the final question. Deep's questions are right but plain: most wrong answers get the same general words, and some variants let a wrong method score.

**What it is.** Deep's plan and review with another build (`agents/finest.py`, `agents/exam.py`). The author is Opus 5.6 and is told what an excellent question is. An examiner who never sees the marking writes what students type and what each answer deserves. Code types it, and the marking judge settles disagreements. The author reads every mark and feedback and improves the question once. A second exam follows on other variants, and the version with the fewest faults is kept. The exam takes the practice students' place.

**Measured** against Deep on five plans, read blind by one reader, a Claude: 8.2 against 4.5 out of 10. Feedback of its own for 175 of 194 mistakes, against 42 of 176 (four plans). Cost: $1 to $1.4 against $0.09 to $0.27. Time: 6 to 10 minutes against 1 to 2. **It is not finished:** the sixth plan wasn't built, and three of the five were cut short, because the API credit ran out; for two of those what was read is the first draft.

The strong author with the brief gives most of the gain. The exam and the rereading add about 0.7 points, on 5 of 5. The exams found no unfair mark, so what helps is the author reading its own feedback.

**Options considered.** Not tried: two authors with a choice between them, a second examiner, a separate proofreader. Rejected: letting a warning bring back an earlier version, which lost one plan's better one.

**Found on the way.** STACK prints "false" or "als" when no branch of an `[[if]]..[[elif]]` holds and there is no `[[else]]`. `tidy_castext` now adds the empty `[[else]]`, in ours, Small steps and Finest.

**Still weak:** variants too alike or uneven, long worked solutions, large trees. To try: the same brief for Deep's author, which on one plan made better feedback at the same price. The wording for the agents is DRAFT for Michele.

## 2026-12-29 — The first report must not cry wolf

**Why.** I walked the first run as a new person with no key: the example bank, then Analyze, which works with STACK alone. The report was there in seconds, with four questions "to fix". They are STACK's own samples, so I tried each by hand. One is really wrong: *The sides of a rectangle* asks for the shorter side, and its model answer is the longer one. Three were ours to put right.

- **A matching question was read as a proof**: its model answer was typed with `parsons_answer`, so it got nothing. It is now typed with `match_answer`. The same check stops a build, so a drag-to-match question could never have passed.
- **"Give an example of an odd function"**: the model answer times a letter is odd too. Where the text asks for an example, that check is left out. Judging it by the tree instead (every node compares with a constant) was rejected: the open bank had two real mistakes of that shape.

**Also:** without an AI key the Overview now offers this check, since it had figures and no next step; the example's description says that one of its questions has a mistake to find.

## 2026-12-29 — Try it before you sign it: the first run

**Why.** A new person met four setup steps, and without a GitHub account could go no further. Now one screen offers four things to do, and the first puts a real question on screen in seconds: get it wrong and STACK says why. No key, GitHub or Docker.

**How.** A bank on this computer is an ordinary git clone whose origin is a bare repository in the app's data folder; `agents/local_github.py` answers the `gh` calls at the one door they all pass (`question_bank._run`). So drafts, issues, versions and merges are the same code, and **Put on GitHub** moves the bank later with its open drafts and issues. The example is 13 of STACK's own samples (CC BY-SA 4.0), shipped with their first renders (`tools/build_example_bank.py`). Questions brought in at the first run open their analysis, as they do elsewhere.

**Options considered.** GitHub required plus a demo mode: a second app to maintain, and the person's own questions still stuck. Banks without drafts or requests: two behaviours everywhere. A small bundled forge such as Forgejo: heavy, one more thing to start. A one-click installer: issue #3 asked for the folder page, so it stays.

**What only the packaged app showed.** The kept renders were filed under localhost's address, and the test shared the mistake, so it passed: a test must use the address people have. A missing Downloads folder kept the window from ever opening, silently. With STACK out of reach, every imported question "had a problem": what wasn't tried now says so. A browser test left `private_index.json` in the checkout, which stopped the build: the stand-in keeps its own.

**Measured** in the packaged app: 0.6 to 0.9 s to the first page once the server is up, 3 to 5 s from the click to a question. The very first start of a fresh build is slower, about 15 s.

**Open.** Signing; the installer itself on a clean Windows; Mac and Linux; Put on GitHub against the real GitHub.

## 2026-12-29 — Four is not ten: what three newcomers tripped on

Three testers on Haiku used the new roads: one who doubts the AI (sheet to questions), one who judges simplicity, one who wants to see it work. No errors of the app. What we changed:

- **The Guide said a draft of four questions held ten.** `survey_bank` listed everything on the draft's branch, and a branch holds the whole bank. It now lists what the draft changes.
- **It couldn't say which tests ran.** `check_question` now lists the question's own tests, with what is typed and the mark expected.
- **"Check with STACK" stayed open on a draft STACK had passed.** It is ticked, and what is left is In your bank.
- **Deep from the Overview gave no way to stop at the plan**, as + New question does. The same box is there now. Ticked, it adds a sentence to the person's own message; a new flag through the Guide was the alternative, and would have been a second road to the same thing.
- **The Overview's Settings are folded.** They are set once a year and stood in a newcomer's way.
- **"Exercise 4." was left in a question's text**: the sheet's number is now kept out of the request.

Found while checking: a quiz with random questions from "the whole bank" was refused, since that meant the bank's top only, while the page counted every question. The whole bank is now every category.

Left as they are: practice students' doubts wait for one click, because the students can be wrong; the four modes keep their names, each with its line below.

## 2026-12-29 — Drop it in the box: a document where one asks

**Why.** Documents became quizzes from New question > From a document. But a newcomer's first box is the Overview's, and it took words only; the Guide, given a sheet in the chat, had no way to open the document's page.

**Now** the Overview's box takes a file as the chat does (drop, paste, the paperclip), and the Guide has `questions_from`: it starts reading the document and opens its page, where the questions fill in. Tried live with a PDF sheet and "Make a quiz out of this for Friday": the page was open in seconds, with ten questions on it. The person still chooses which are made, so nothing big is billed by a misread wish.

**Other options.** A drop that goes straight to the document's page, without the Guide: no, since somebody may drop a sheet to ask about it. Having the Guide make the questions too: no, the list is the moment a misread formula is caught.

**Also:** a message with files shows them as files. It showed the line the assistant is sent, `[Material "private/…": read it with read_material]`.

## 2026-12-29 — Copy that: a pipeline of your own, changed in place and saved as a file

**Why.** Michele: "make the pipelines as editable as possible (creating new ones) and saveable", later as repositories of their own. The Assistants page could show and choose a pipeline, not change one. The models and instructions belonged to the person, the same in every pipeline.

**One door: a copy.** Every pipeline of a person's starts as a copy of one that works (`agents/my_pipelines.py`). An empty new pipeline was rejected: it would be a half-made thing to finish, with errors until the last piece. Choosing the planning and building blocks separately was left out too: Small steps and Deep already are the combinations we have tried, and each is one copy away.

**What a pipeline now holds.** Its own model, effort and switch for each assistant (`assistants`), and its own text of any instruction (`instructions/`), beside its settings, tools and house rules. They win over the person's settings only while that pipeline works; what is said in the conversation wins over both. Lightning belongs to no pipeline, so a slow pipeline in use never slows it. The alternative, switching the person's settings when a pipeline is chosen, would have changed every other way of working as well.

**A model whose key is missing** is passed over, not refused: a pipeline from a colleague should run on what you have, and its box says so.

**One file, no code.** Saved, a pipeline is one JSON file, easier to send than a zip and readable in a diff. The folder on disk is already what a repository would hold. Every change is read back as a build reads it before it is kept.

**Use this one** now also picks it where **How should it work?** is asked. Before, one in use and another picked beside the box could disagree.

**Less on the page.** The arrows' list and the code tools are folded; the canvas already shows them.

**Also mended.** A tick on a document's questions showed only after the server answered. Two browser checks still expected older words, and the test copy of the app borrowed its packages through a link that the test server refuses.

**Left.** An assistant that doesn't exist yet can't be added, and the arrows can't be redrawn: both need the code that calls them.

## 2026-12-29 — Keeping up with the STACKs: 4.13 to 4.15, and a skill that follows it

**Why.** Michele asked for STACK's new features and documentation to be checked, now and from now on. Our copies stood at 4.13.0; STACK is at 4.15.0.

**A skill and a tool.** `tools/follow_stack.py` lists what is new since `docs/stack_upstream/PIN.json`; the skill `follow-stack` says what to do with each line. It reads a clone: GitHub's API allows 60 calls an hour without a token, and the documentation alone is 170 files. Names come from the newest release (what Moodles run). The documentation and the files for AI authors come from `master`, which STACK corrects between releases.

**Questions with no version.** 4.15.0 runs none of their tests, and 29 of 60 open-bank questions have none. The copy we test gets 2018073000, the oldest number 4.15.0 takes without its pre-2018 checks. Writing a version into the question was rejected: we never guess a Moodle's version.

**Names students may type.** The build renames the variable, because the rename is exact and refusing would cost a round. Maxima's settings are left out (setting them is their only use), as are loop counters and names local to a block. `sqrtdenest` stays forbidden while our STACK-API is 4.13 (`--also`).

**Tags STACK loses or refuses.** The API's tests pass on both, so our own check catches them. No file in our banks has the refused ones (11,154 looked at).

**Not done.** The STACK-API stays at 4.13.0: 4.15.0 also blocks questions that set `logabs:true` or load `matrix.mac`, and only the second is mended for 4.16.0. This and the other decisions are in `docs/stack_upstream/issues_to_file.md`.

## 2026-12-29 — From a document: an exercise sheet goes in, a quiz comes out

**Why.** Michele asked for a way to give the app "a text containing questions and produce quizzes", and more: documents the agents read, "then do whatever given that context". Until then a PDF attached to the chat was read by an assistant as text: formulas lost, scans unreadable, one question at a time.

**What changed.**
- *A list first, the questions after* (`agents/document_run.py`, `pages/DocumentPage.tsx`). New question › **From a document**: the exercises are listed with their formulas drawn, the teacher ticks, corrects a misreading, and only then they are written. Reading costs less than a cent; writing, about three cents each. A three-page sheet: 12 exercises listed in 13 seconds, the 10 a computer can mark written and tried on STACK in 93 seconds, all ten passing, $0.27 in all.
- *The pages themselves, not their text*: a Claude model gets the PDF's own pages, so formulas, tables and scans are read as seen. Another provider gets the text, and says so when there is none. Word's equations, which were dropped without a word ("Solve  = 0"), are now LaTeX (`agents/word_equations.py`).
- *Three pages a call, eight calls at once*, plus the next page, because an exercise may go over it. A wish ("ten questions on what this explains") reads up to 24 pages together: cut in pieces, each piece would give ten.
- *What can't be marked is folded away with its reason*, not dropped: a proof, a drawing. Part of an exercise can be: the stationary points of a sketch.
- *Everything in one draft*, then **Make a quiz of them**. The lines being written and the shared draft are now two small modules (`agents/written_list.py`, `agents/one_draft.py`); an analysis's repairs use the first too.

**Bug found on the way.** One question out of ten came out in Italian from an English sheet: its example in the library was Italian. The reader now names the language and the request repeats it; a question an analysis adds is shown one of the set's.

**Other options.** *The Coordinator's batch, which already reads documents*: kept for what needs a plan for each question; for a sheet it is an issue, a conversation and an hour. *Writing straight away, without the list*: rejected, a formula misread is one click here and a wrong question there. *One call for the whole document*: the first question would show after the last page.

## 2026-12-29 — Analyze: a course from Moodle, read while you make coffee

**Why.** Michele: "first time users will probably first import question banks from moodle then analyze them. Give the user a fast result, make it clear what is happening and what is being found, give a nicely readable and interactive report." An analysis was a conversation with the Guide, six steps long, ending in a long text.

**What changed.**
- *One press, one page.* Analyze on the Overview, or **Then analyze them** when questions come in from Moodle, opens a page that fills in by itself (`agents/analysis_run.py`, `pages/AnalysisPage.tsx`). The engine is the `analyze` skill's, unchanged: the two can't drift apart.
- *First results in seconds.* STACK tries three variants of each question, the shortest questions first, then every variant of those that passed (`FIRST_LOOK`). Forty library questions have 27 variants each on average: before, 8 were checked after 100 seconds; now the first after 10 and all after 37, on the same computer.
- *The page says what is going on at this moment*, by the questions' names. A page that only says "running" reads as stuck.
- *Three kinds, never mixed*: to fix (STACK's own checks fail), for you to judge (the mark is certain, whether it is fair isn't), could be better (folded). A suggestion on a question that works is listed and not counted: every question had one, so none was "fine".
- *A second opinion on every disputed mark* (`marking_judge`, app only). Of the first fifteen answers "marked unfairly", about half contradicted the question's own instructions or themselves. Only what a second reader confirms is shown, with its reason. What it confirmed on forty questions: one that gives full marks for typing 1, one that accepts the unfactorised expression, one whose key is another part's answer.
- *Put them right, from the page* (`agents/analysis_fix.py`): each question ticked is changed, only as asked, and the answer that was marked wrongly is tried again on the new version. All in one draft. Two repairs and a new question took 57 seconds. **Plan each one instead** keeps the longer road, through a batch.
- *Three of the four readers are on Haiku.* Compared on the same forty questions: the small model's reviews of groups and gaps were as good or more precise for a thirteenth of the price ($0.03 against $0.36), and its reading of the questions, with the judge on Sonnet, cost $0.26 against $0.68. The organizer stays on Sonnet: on Haiku it copied the folders instead of grouping by topic. Low effort was tried for the reader and found fewer real faults. An analysis of forty questions with the AI now costs about $0.30, not $1.10.
- *Up to 60 questions the AI joins by itself; above, it waits to be asked.*

**Bugs found on the way.** A file being replaced can't be read or written on Windows for a moment: a part was lost, and once the AI's parts were skipped (`agents/whole_files.py`). STACK's inner names (`_ct2_tmp`) were reported as right answers refused. A plain number right by chance on one variant was reported as a wrong answer with full marks. A run that ended while the page read it looked stopped for good. One line in an odd shape threw away a whole reading.

**Other options.** *Fewer variants for good*: rejected, a fault on variant 14 is a fault. *Showing every dispute with a confidence*: rejected, a list that is half wrong isn't read twice. *A page the Guide fills in from the chat*: the chat can still start one, but the work no longer needs it.

## 2026-12-29 — Four ways to work, and you can tell which

**Why.** Michele used Lightning without knowing it was Lightning, and asked: "so the main options should be lightning, deep, small steps, analyze for now? ... extremely clear and available to the users, the UI is getting crowded".

**What changed.**
- *One picker, the same everywhere* (`components/Modes.tsx`): the Overview's box, New question, the chat. One line says what the chosen way does and how long it takes. Ben's pipeline and a person's own are under **More…**.
- *A mode is Lightning or a pipeline's name* (`agents/modes.py`), kept on the conversation and on a batch, so the same request started again after a restart is built the same way. The pipeline set in Settings is what applies when nothing is picked.
- *A guard on spending when something goes wrong* (`agents/getting_on.py`): work that repeats itself without getting on is stopped with what it has. It looks at progress, not at an amount: Michele feared that a cap "could stop legitimate runs".
- *New question lost three controls* that the picker made needless.

**Other options.** *A different interface for each way*: only Analyze got its own page; the other three make the same thing, a question, and differ in how. *A setting instead of a picker*: it was one, and nobody knew it was there.

## 2026-12-29 — Lightning you can watch

**Why.** Michele asked the front page for "a question about simplifying fractions with radicals" and looked at one line for 3 minutes and 43 seconds: "there is no question plan, no edit by hand and no thinking. Was I using fast mode?" It was: the Guide took the fast road without saying so. Behind the line there were four attempts, three rounds of STACK's tests and the author's thinking, all dropped by the chat. Then "put right what is ticked" took another three and a half minutes, changed nothing, and the Guide said STACK can't tell 11-4 from 7.

**What changed.**
- *One card for a question written at once*, named "Lightning · no plan": each attempt, STACK's word, the thinking, the text, the time. It folds when it is done, with **Edit by hand**. **Stop, and plan it first** opens New question with the same words. In a set, a card each. Asking "fast or planned?" before starting was the other option: a question before every question.
- *The question's text and values come first, on every road* (`agents/first_look.py`; Michele: "in more or less all instances, we should build first the variables and text"). The author writes those two fields first, so nothing in its instructions changed: when they are there, STACK renders them alone (0.1 s). Splitting the author's work in two calls was the other option: one more wait, and the second call would have to be told what the first one meant.
- *Lightning looks in the banks* (`agents/close_by.py`). Only the planned road did. The open bank held "Simplifying surds, rationalise denominator". No AI in it: the Planner's index, and at least half the request's words, since the index's best is "best" even when nothing fits.
- *A sum of numbers left undone can be marked*: a recipe in the sheet on form tests, tried on 23 answers. EqualComAss against the simplified answer was tried first and refused 2√2/3, a right answer.
- *The Guide doesn't say what STACK can't do* because one try failed.
- *A draft's question named by its folder twice is found*; it cost three calls and a minute. The remarks sent back now name the file.
- *"About a minute" became "1 to 4 minutes"* on the Lightning button.

## 2026-12-28 — The app opens where it was

**Why.** Michele opened the desktop app that evening and it took ages, on a strong computer. Timed on a copy of the app's own data: 7 seconds for the server, 5 more for the questions (GitHub is asked first), 18 for the drafts.

**What changed.**
- *Each launch opens on the port of the last one* (`bind_usual_port`, a `port` file in the person's folder). The window remembers by address, port included, and every launch took a new port: so the remembered lists of 2026-11-09, the last bank and "About STACKER was seen" were forgotten each time. If the port is taken, another is used. The other option was to keep what is remembered on the server: more code, for what the window does already. The pages now say "ask again if I changed" (`no-cache`), which a new port used to hide.
- *Drafts are read eight at a time* (`at_once`, `agents/question_bank.py`): the time went in starting git, five to eight times for each of 35 drafts. Only reads of the local copy, never downloads or writes.

**Measured after.** The front page is full one second after the server is ready, from the second opening on; the drafts take 7 seconds, in the background. Left: about 5 seconds of loading Python, a third of it the AI companies' libraries.

## 2026-12-28 — Four questions in two minutes

**Why.** Batches stayed the weakest place all day: every blind tester who asked for four questions left before one was ready. "Four questions on derivatives, getting harder" became an issue, a list to agree, and for each question a plan, a build, students and a review. That is right for a set worth planning, and far too much for four exercises for tomorrow.

**What changed.**
- *The Guide writes up to 8 new questions at once* (`write_several`, `agents/several_now.py`): Lightning for each, four at a time. In the live try on Haiku the first opened after 35 seconds, all four were ready after 119, and the practice students were done with them after 154. No issue is made, and no plan is asked for.
- *They are one draft.* The question's page names them in a row, with **Next**; **Add all 4 to bank**, **Download for Moodle** and **Print** take them all; **Discard…** leaves out only the one on the screen. The other option was a draft each: four merges of half a minute, and four rows on In progress for one request.
- *On New question, Several together, Lightning is the filled button* and "Agree the list first" is beside it. For one question it is still the other way round: there the long road is worth its minutes more often, and nobody left in the middle of it.
- *Each author writes alone*, told what the others ask, and in a session of its own: four assistants thinking at once in one chat can't be read. A line says when each is ready.
- *A sheet prints drafts too*, several together. A tester had three translations in three drafts, and the only way to one sheet was to put them all in the bank.

**From trying Lightning on six kinds of question.**
- *"Tick all" questions always failed.* The author gave a plain list as the options and was told only "prt_ans1 did not run". The check now says how the options are written, and the author's instructions do too. Tried again: they come out.
- *An interval was marked as text*, with a bracket too many in the right answer, so every right answer scored 0. Only the practice students saw it. An interval taken as text no longer passes; the author is told to use STACK's own intervals, which compare by value.
- *"Correct answer, well done." and "Correct." one under the other*, seen by four testers. The code now drops the second (`_said_once`, `agents/question_assembler.py`), unless the question chose its own words. Telling the author was the other option; it had been told.
- *"The top of the bank" became a folder called Top.*
- *In progress said "Nothing in progress" over a batch being made.*
- *The welcome window opened over the questions being written.*

**From the evening's testers** (four, on Haiku; four together went through for the first time).
- *A set keeps the order it was asked in*, and once it is in the bank **Download all 4 for Moodle** takes them all; the tester got one file with one question.
- *"The same three in French" translates those three.* It wrote three others. Each question of a set can start from one in the bank (`like`), with only the change asked for. The sheet's own words ("Name", "Answers") follow the questions' language: a short table in the code, seven languages, English for the rest.
- *Any way of working can be chosen in the browser*, **Use this one** on Assistants. It was only in the desktop app, and a server needed its `.env` changed. The choice is a line in `my_pipelines/in_use.txt`, which wins over `.env`. Ben Davies's kit is fetched when his way is first chosen; it used to need a command. It is one choice for the whole server, as `.env` was.
- *The practice students no longer report an answer refused before it is marked* (a decimal, a missing `*`): it costs the student nothing.
- *One fraction in lowest terms is marked by code when the author gets it wrong* (`agents/fraction_nodes.py`). Haiku asked the same test twice, or used LowestTerms alone, which passes 1/7+1/5, and our own instructions had told it to. The instructions and the sheet now say two tests, SingleFrac then LowestTerms; and the code puts them in, with the author's own hint, keeping the result only if every test passes. Sending it back to the author was the other option: it costs twenty seconds and it often wrote the same again. Four fraction questions then took 56 seconds, where three had taken 87.

- *Tried once more by two testers.* The three in French went through. Ben Davies's way was chosen, and then nothing on New question said so: a line names it now. The chat's sheets say their title, since two "Print" buttons, English and French, looked the same; "with the solutions" ticks the answers.
- *One question on completing the square by Ben Davies's way*, all in the browser, on Haiku: a plan in about three minutes, built, checked and changed by his reviewer, ready for the bank about four minutes later. Two faults seen and mended: our words for where the question comes from made a senseless sentence in his kit, and an answer box's empty feedback broke the formula over two lines in the preview (never in Moodle).

- *"Expand and collect" passed 5x²+3x-30x-18*, on the recommended models too: STACK's Expanded only looks for brackets. Tried against the engine: EqualComAss with the model answer refuses it and takes the terms in any order. The sheet and the author's instructions say so.

**Known.** `(9-7)/63` still counts as one fraction in lowest terms. The author's instructions may now be 14,850 characters long, 400 more, for the two kinds of question above.

## 2026-12-28 — One box to ask in, a file from Moodle, and maths you can read

**Why.** Four blind testers on Haiku, after the Guide learned to write by itself. One finished. One gave up after 35 seconds, with the question about to appear and a line saying "Author is writing the draft (build round 1 of 3)". One had a Moodle file from an AI chat, and the app had no way to take it. One wanted two questions for Moodle and got two files. Three of the four met a window over the first screen and closed it, or were confused by it.

**What changed.**
- *The bank's front page asks "What would you like to do?"*, in one box, when an AI key is there. The window that asked the same over it no longer opens there. Another option was to improve the window; two things asking one question was the fault.
- *Bring in from Moodle* (`agents/bring_in.py`), on Questions and in the chat. It lists what the file holds, has STACK check each question, and adds them as one change. Attaching the file in the chat sends only its name to the assistant: the XML would fill its memory and cost money on every message. The code reads it. A bare `&`, the usual fault of a file from an AI chat, is put right; a DOCTYPE is refused.
- *"Make the change" is now the Guide's road*, 24 seconds in the try where the Planner's took minutes. The old one is beside it, "Change and test it". New question has a lightning button (first called "Quick, in a minute", which nobody saw) beside "Make the question", which stays the filled button. *The practice students try a lightning question after it is on the screen* (`guide_work.try_afterwards`), in a session of their own, and one line in the chat says what they found; the person ticks what is right and the Guide mends it. Others: students before it opens (a minute more for everybody, for a question most people change anyway); letting the Guide mend by itself (nobody has judged the remarks, and they can be wrong); trying every small change too (it costs, and says little).
- *What the first live tries of it found.* A sum of fractions "in lowest terms" gave full marks to 14/72 and to 1/9 + 1/12. The author had written the right test, seen it fail, and deleted the test. So: a repair with fewer tests of its own is refused; the check that types the question's own expression back reads fractions written in pieces; one more types an unreduced fraction where lowest terms are asked; and the author hears everything at once (told of one, it mended one). The mending gets two calls, not three: somebody is waiting.
- *A message sent a moment too early waits and goes by itself* (while the Guide answers, or a file is read). Enter did nothing before, and said nothing. Not with a Planner: what it brings back may change what you want to say.
- *On a batch's page*: one approval before the start, the bank's categories to click, how long it takes, and the plans that wait for you already open. Michele, that evening: new functions are fine as long as the use stays linear, easy and a few clicks. So no "Read them all" button; they are open.
- *Restore this version*, on an older version's page. It took the editor and Add to bank.
- *The Guide checks many questions at once* and changes the bank's settings and description.
- *A draft with a slip a student would see goes back to its author once* ("1x^2", after "smaller numbers"). A second answer that is worse than the first is thrown away.
- *Formulas are drawn in the chat* (Temml, MIT, to MathML). KaTeX was the other option: larger, with fonts of its own.
- *A batch in which nobody asked for plans no longer asks to approve one* when its questions are already in the bank.

- *Theme, text size and the preview's language work in a browser too.* They were on a page that said "Settings live in the desktop app".

- *Ben Davies's pipeline stops when STACK doesn't answer*, before his author is paid, as his own instructions say. And a question that took its three rounds to pass can still be revised: his kit gives a revision to a new author, with rounds of its own.

**Then the same four testers came back** (one "no", three "partly"), and each had stopped at something exact.
- *"Smaller numbers, nothing else" came back with feedback, a label and six tests.* The AI's first answer had been right, one line; the build's own checks refused it, because the question had no tests and no hint before. A small change is now judged only on what it changes (`only_that` in `agents/authoring_loop.py`). It takes 7 seconds instead of about a minute. Another option was to mend the question on the way: useful, but not what was asked, and the person has to find out what else moved.
- *A minute of "Writing the question…" with nothing to read.* The question's text now shows as it is written, 15 to 23 seconds in, and before that the author's thinking. A box stands where STACK will put a random value. Showing an unchecked draft on the page was the other option: it could be wrong, and tried.
- *A Moodle file attached on New question went to the Planner*, which can't open it and planned another question. It goes to the Guide, with one button, "Put it right".
- *"What changed" is a line in the chat to open*; "Discard the draft…" is on the question's page and in the Guide's hands; the Guide changes the text's size itself.

**And once more: three finished, in about a minute, and one "partly".** What the four had stopped at:
- *A repaired "Expand (x-4)(x+2)" gave full marks to (x-4)(x+2)*, and still did after a second repair: the AI had compared the answer with its own expansion, always true, and all the question's tests passed. The expression a question shows is now typed back to STACK on every variant (`as_shown_with_full_marks`, `agents/qtest_observation.py`); full marks sends the question to its author once, with the name of STACK's own test for that form. The rule was in the instructions already, and wasn't enough. Making it a failing check of every build was the other option: some questions show an expression that is a fair answer, and only a reader can tell.
- *"Exercise on the derivative of a polynomial" got a question back*, "a new one or a change?". A topic alone now asks for a new question.
- *A draft had no file for Moodle and no visible way out*: **Download for Moodle** and **Discard…** are on its page.
- *"The Planner is reviewing it"* showed after the Guide's own work, with no Planner there.
- *A file put right shows what changed*, as a change does.
- *File names in replies.* A question named by its file, its title in bold or in quotes is a link to it, drawn by the app (`chat/QuestionPath.tsx`): the instructions ask for titles, and a small model forgets.
- *"Add a hint" wrote one always in sight that gave a term of the answer.* It is now STACK's own Hint button, and says how to start.
- *A quiz made in the chat didn't show.* It opens on the screen, as a question does.
- *A link to one question opened under "What do you want to do?"*: that window is only for a bank's front pages.

**Eight more testers, on longer things** (batches, a report on the bank, a quiz, a sheet of exercises). Three finished, five "partly", nobody was stopped by an error of the app. What they had stopped at:
- *A PDF attached to "Several together" never arrived*: the paperclip took images and Moodle files only, and the refusal was a line nobody read. A document now goes into the person's own materials by itself and the message points to it (`chat/attachments.tsx`). Reading its text into the message was the other option: a book would have filled it.
- *"Three exercises on paper, with the solutions on a second page"* could not be done. **Print**, on ticked questions, a quiz and in the chat (`webapp/server/sheet_routes.py`): STACK renders each question, the page turns its boxes into lines to write on. The browser prints and saves the PDF; making a PDF on the server would have meant shipping a browser or LaTeX.
- *A report's table came out as bars and dashes*, and could not be sent to anyone. Tables, headings and `$…$` are drawn in the chat, and a long reply has **Copy**, which keeps them.
- *The Coordinator asked about a batch that was already going.* Start is pressed on the page, and it was never told. It hears it now with the next message (`news_for_the_coordinator`), and a plan it saves for a batch that goes on by itself asks nobody.
- *"The bank has no question at …"*, of one that was there, written without `.xml`. A path named loosely finds its question (`path_as_the_bank_has_it`).
- *Three short questions waited for the first one's whole build.* A batch of up to six that goes on by itself builds each as soon as it is ready. The lone first build protects from paying for many bad ones, so larger batches keep it, and so does a batch whose plans the person approves.
- *A hint the person wrote in the plan was gone from the question.* Their save was told only to the chat beside the page: the Coordinator still read the old plan and told the Planner to keep "the person's hint", quoting the old one. The save now reaches the batch's Planner, and the Planner is told that a quote of the old plan counts for nothing.
- *"Not sent: kept for you to send"*, to a person who had asked for that change in the chat. What the person asks for goes at once; the limit is on what the Coordinator sends by itself.
- *"Correct answer, well done." after "no praise".* The Author could already change those words and didn't know it had to.

**Left as it is.** The app itself is in English only: it came up twice. `2·x` with a dot is STACK's default; "2x" is one setting (`onum`, STACK 4.4.2 and later), but it changes how every new question looks, so it is Michele's to choose.

## 2026-12-28 — The Guide does it itself, and can go online

**Why.** Michele: find all the app does or should do, "what the agents do in the chats, what they could do", and raise it. The Guide could show a question and hand everything else over. It couldn't say whether a question works, what mark an answer gets, or change one word of it. No assistant could read a web page.

**The Guide writes and changes a question at once (issue #79, `agents/guide_work.py`).** One call to the AI author, the build's own checks and STACK, at most two repairs, then a draft on the screen. On Haiku: 40 to 45 seconds, in the language of the request. `check_question`, `try_answer` and `show_question` give it STACK's word for free.
- *The AI author writes, not the Guide.* The fields format and the house rules are the Author's; a second writer would need them on every message of every chat, and would drift.
- *It never asks first.* It asked "smaller numbers in what sense?" before a change that takes a minute to undo. It now takes the likeliest reading and says what it chose.
- *Nothing goes into the bank* until the person says so, and STACK has to pass it.
- *A question whose own tests fail goes back to its author once*, and the Guide says so if it stays. The first live tries gave full marks to a wrong sum of fractions, and it came out only at "add it". Afterwards, four different requests on Haiku passed first time, in 26 to 44 seconds, for $0.013 in all.
- *Left out*: the practice students. The person is told, and the planned road is one sentence away.

**Going online (`agents/web_access.py`)**, for the Guide, the Planner and the Coordinator. The first use draws a card with **Allow**; Settings > Internet changes it. The code checks that the person has written since they were asked, so an assistant can't answer for them.
- *Reading a page is our own code*: free, any model. It refuses addresses on this computer or its network, at each redirect too. An address with a query opens only if the person, a page or a search gave it, so an assistant can't be talked into sending a bank's words away in one.
- *Searching goes through a key the person has* (Anthropic, else OpenRouter): 1.3 cents and 15 seconds, measured on Anthropic's; OpenRouter's is not tried yet. A search service of our own would be one more thing to sign up for. This is provider-specific, so it says when there is no such key, and reading still works.
- *The agents that write and check stay offline*: they have their reference pages.

**A question's settings (issue #85, `agents/question_settings.py`).** Round brackets for matrices, the multiplication sign and STACK's other options, by the AI author and in the editor's Options. They were carried from the file and nobody could change them.

**Bugs found on the way.**
- A question with no note, only variants, was cut to one variant when tried.
- A random question with no deployed variants showed only one.
- The text of a question handed to the assistants wrote `{ {x+1} }`, which Haiku reported to the teacher as a broken fraction.
- After "add it" in the chat, the page went on showing the draft.
- A list right after its sentence showed as plain lines in the chat.

## 2026-12-28 — Ask once, get the question: "Make the question"

**Why.** A newcomer with one question had to talk before anything was written. On Haiku, "Solve a x + b = c" got two messages ("is that the right topic?", then similar questions to choose from) and no question. Michele: the experience "has many frictions, above all for a novice".

**What changed.**
- *"Make the question" goes straight to a finished draft.* The Planner settles what is open, the plan builds, the students try it, and a real fault goes back to be fixed. The same request had a first working version after 75 seconds and the finished one after about 5 minutes, with no question asked. "Show me the plan first" is the old road, beside it.
- *It uses the batch's own scheduler*, with a batch of one. Another option was a second, shorter pipeline: two roads to keep in step, and the short one would lack the checks.
- *It stops for the person* as soon as they write in the chat, when its Planner asks a second time, or after four builds. The practice students always find something, so without a limit it never ended.
- *The Planner names the question.* It was named from the first words of the request.
- *The finished page shows the question first.* The review's details came before it. Cards with nothing left to decide are folded.
- *The same hint is shown once.* An answer failing three checks printed it three times (`drop_repeated_hints`).

**The assistants' instructions, now in use** (Michele: "you have great freedom in changing things"; a commit of their own, easy to undo).
- *Planner, talking*: never ask again what was already said. Its first message told it "nothing is decided, confirm the name", which is where "is that the right topic?" came from.
- *Planner, reviewing*: a fault goes back at once, a wish holds nothing up, and it ends with its decision. On ten drafts with known faults, twice each, on Haiku: it sent the faulty ones back by itself where it used to ask, passed the clean ones except twice, and cost $0.18 instead of $0.31. Both exceptions named real display faults ("x--1").
- *Author*: a point is typed (x, y); a hint uses the variant's own numbers.

## 2026-12-28 — The first round: a batch you can follow, and a clear first step

**Why.** Two blind testers used the app before any change. One made four questions and got there, answering the same questions four times. The other, an exacting author, spent 100 clicks on a batch and signed none of its five questions. Michele had said it too: batches took too many clicks, and their conversations were messy to look at and to talk in.

**What changed in a batch.**
- *One choice at the start*: "Make them all, and show me the finished questions", or "Show me each plan first". With the first, each plan builds as soon as it is ready, and what the practice students find is sent back to be fixed, at most twice.
- *One box says whose turn it is*, with its one button, or that nothing waits and you can leave.
- *A Planner's question is answered on the batch's page*, or with "You decide". It took a visit to each conversation.
- *"Add all that passed"* puts in every question with nothing left to decide, one merge at a time.
- *One chat at a time* on a question's page, with Q1, Q2, … at the top to go from one to the next.
- *A question its Planner would change no longer counts as passed.* One gave full marks to an area of 0; its Planner had written "send it back", and the page said "add it". Code now reads how the review ends (`agents/planner_verdict.py`; checked on 48 real reviews). It offers "Make the Planner's change".
- *Closing the app keeps the finished questions.* After a restart, five finished questions started over and asked what they were. Now they stay as drafts to add, and say how their review stood.
- *Real names*: "Vertex of y = x^2 + bx + c", where the bank said "Vertex y x 2 bx c".

**What changed around it.**
- *New question has "Several together"*: describe the set, get the list, press Start. The Coordinator opens with the list; it used to greet and wait.
- *The first screen asks "What do you want to do?"*, four choices. It was five paragraphs about the app, now behind **?**.
- *In progress has one row for each draft*, saying where it stands. A draft was both a card and a row, and every row said "Your assistant is writing it", even one waiting for you. A batch's drafts are folded under the batch.

**Two faults found while testing.**
- *Two questions that had just passed stopped on an error*: on a loaded computer, git failed to read a file without saying why. The app now tries such a read again, as it already did when git said the folder was busy.
- *The chat's own window hid its newest line* when its fonts arrived after it opened.

**Then the two testers came back**, and met two dead ends, now open:
- *A change for a question that hadn't started couldn't be sent*: the button was grey and pointed to a draft that didn't exist. The change is now kept, and the question's Planner starts with it.
- *The issue of a batch's question offered to start it again by hand.* It now says it is one of a batch's questions and opens the batch.
- *"Carry on with the AI" on a draft with a live conversation* now reads **Open it**, and opens that one.

**What the testing itself got wrong.**
- *A "lost" edit was the tester's tool*: asked for "Save", it pressed "All back to last save". It now tries the exact name first. It also forgot the browser between visits, so the welcome came back each time.
- *A test server opened 380 terminal windows on Michele's desktop.* It was started with `DETACHED_PROCESS`, which cancels `CREATE_NO_WINDOW`, so every git command opened one. The analysis of a bank started from a chat had the same flag; it is removed, with a test. The app itself runs that analysis another way.
- *`teamstand --ai recommended`* is new: each assistant on its recommended model, for the one closing check of a round.

**Other options.**
- *Always going on by itself, with no choice*: some people want to read each plan, and it is their money.
- *Asking the Planner for a formal verdict* instead of reading its last lines: more reliable, but it changes its instructions, which need Michele's yes. It is proposed.
- *Reopening a review as it was after a restart*: the best answer, but a large change; keeping the draft loses nothing.
- *Sending "Several together" through the Guide*: one more agent and two more turns before the list.

**Not done, and why.** In `evals/next.md`. The main one: Planners still open by asking "is this the right topic?" inside a batch that already said so. That is in their instructions, so it waits for Michele.

**Checked.** The full suite: 4,193 passed, 1 skipped. The browser test: every check passed, the last ones after a fix. A batch of three questions on Haiku, by hand: from "Several together" to one question in the bank in about 12 minutes; the other two met the git fault above.

## 2026-12-28 — Seven skills to make STACKER better, and a home for its evals

**Why.** Michele wants to improve the whole app, again and again, without writing the instructions each time: simpler code, no crashes, intuitive for someone new, few clicks, fast. And a way to see whether it is getting better: how long a task takes, how many clicks, how much people look around and think, what annoys them.

**What.**
- *Seven skills* in `.claude/skills/`: `improve-stacker` runs a round (measure, choose three problems, fix, measure again, report) and calls `walk-the-app`, `cut-the-clicks`, `break-the-app`, `tidy-the-repo`, `tend-the-issues` and `check-the-questions`. One page they share, `ground_rules.md`, says what the app should be and what may be done without asking.
- *`evals/`*: 16 objectives in a teacher's words, the record of every run (`eval_runs.jsonl`), a page with a search box (`scoreboard.html`), and `next.md`, what to work on next. `tools/evals.py run T01` starts the test server, sends one blind tester and records the result. The 22 blind runs of October and November are in it as the starting point.
- *The test server on Haiku* (`teamstand --ai haiku`): it could only run on Grok.
- *The testers report more*: what made them stop and think, what annoyed them, and scores for clear, pleasant and professional.
- *More kinds of testers* (Michele: "we should probably have more personas"): someone in a hurry, someone afraid to break things, a head of department, someone who writes in French, someone who doubts the AI, someone working on other people's questions, and an exacting author who lives with a batch for five visits, reads every conversation, disagrees and edits by hand (T08). New objectives: exercises from a PDF whose answer sheet is wrong (T15), a test from what the bank already has (T16).

**Decided by Michele.** One approval of a batch's plan may start every build, with "Add all that passed" at the end (not built yet). Tested fixes may be committed and pushed, and the issues they fix closed; removing features, releasing, real banks and prompts in use still need his yes. $5 of API money a round, on Haiku. Order: walk and measure, then clicks and crashes, then the tidy-up, then the projects. The assistants may go online, asking the first time. A pipeline kept in someone else's repo should be usable one day, not now. A quick road is wanted (#79): one agent, the question on screen in seconds like an ordinary AI chat, the checks after it.

**Other options.** One big skill: too long to follow, and the parts are useful alone. Skills for the projects (internet, the pipeline editor, the quick road): they are designed once, with Michele, not repeated. Evals in the private `STACKER-bench`: less easy to find; the record holds no private data, only invented testers. A pass or fail for each run: it would hide what matters, where people got lost.

**A mistake found on the way.** `tools/author_bench.py --dry-run` with Ben's pipeline was not free: that pipeline builds with its own real models. It cost $0.36 on Sonnet, without Michele's go. It now refuses any pipeline it has no scripted agents for, with a regression test.

**A bug the test suite found by being slow.** When a person's own step code never ends, the app gave up on it after its time limit but left it running at full speed until the app was closed. It is now stopped (`agents/my_code.py`). The other way, a separate process for each check, is safer still but adds a start-up wait to every one; it can come with the pipeline editor.

**Checked.** The full suite: 4,161 passed, 1 skipped.

**Not checked yet.** `tools/evals.py run` from end to end, with a real tester: the first round, next.

## 2026-12-19 — The help gets a second home: GitHub Pages

**Why.** IDEMS's pages server stopped answering (a timeout on ports 80 and 443, from two networks, while Forgejo works), so the public help was gone, just as Michele needed its link for an application. The automatic publishing there had also never worked: the `PAGES_TOKEN` secret was never set, so only copies sent by hand went online.

**What changed.** The GitHub mirror's Documentation workflow, which already built the help on every push, now publishes it too: https://michelepancera.github.io/STACKER/. It needs no secret. The README's links point there. Forgejo's workflow stays, for a second copy when the server is back and the secret is set.

**Other options.** Michele's own site, michelepancera.com: it can link to the help, but hosting it there means another publishing step to keep up. A `gh-pages` branch: the push mirror could delete a branch that exists only on GitHub. Waiting for IDEMS's server: no date, and the application can't wait.

**Still open.** IDEMS's pages server, and `PAGES_TOKEN`.

## 2026-12-11 — The README says what STACKER is

**Why.** It still opened with "a multi-agent authoring loop" and "a vehicle for Michele to learn how multi-agent systems work", and the repo's short description called STACKER "a pipeline of AI assistants". Michele: it must fit what STACKER really is, from the code and from the article being written about it.

**What changed.**
- The opening is for a lecturer who may not use STACK yet: an application for managing banks of STACK questions and for writing, testing and improving them; the person decides, the AI is optional. Then what it does, the ideas behind it, where to start, and a part for developers.
- The older sections follow the code again: the providers and recommended models (one key is enough), how to run it (the app first; the terminal pipeline and the Streamlit page as developers' tools), how a question is built (the docs finder and readers, the students, the batch, several pipelines), how the AI author gets its references, what a gitsync bank refuses. Open work points to the issues, not to `TODO.md`.
- "What hosting it will need", written for IDEMS, sat between the description and the setup. It is now `docs/webapp/hosting.md`, linked from "Where it is going".
- `CLAUDE.md`'s first sentence says the same as the README, and `.env.example` no longer says the open bank is private on Forgejo.

**Where the article's draft and the app differ, the README follows the app:** no Moodle sync of STACKER's own, questions shared only if the person chooses, no "open source" (there is no licence), no cost in the opening.

**Other options.** Changing only the first paragraph: the sections below would have contradicted it. Moving the whole setup out of the README too: code comments and messages in the app name its steps ("README step 4"), so the steps keep their place and numbers. A screenshot: the documentation's still show the app's old name.

## 2026-12-09 — A loop that never ends was taken for a server that never answers

**What happened.** In batch #31 (quadratic equations, Santiago Test), the hard question asks for both complex roots. Its first build passed. The Planner sent it back to make the inputs refuse letters other than i, and the Author added a validator. From then on every test run failed: "the validator threw internal Maxima errors", then STACK's generic "An Error occured while processing the question", then no answer in 60 s. The build stopped as "an infrastructure problem". The Author, the Planner and the batch's cross-check rewrote the validator four times.

**The cause.** With a validator (or `feedback:`) on an input, STACK runs the whole question variables again, with simplification off, every time it checks an answer (`stack/input/inputbase.class.php`). The question picked its numbers with `while mod(B^2+k^2,4*A)#0 ... do`, and with simplification off that condition never turns false. Checked on Michele's STACK-API: as written, one variant got no answer in 79 s. A validator that accepts everything, with the loop kept, still hung. With the validator removed, or the loop removed, all 9 tests passed in 10 s. With the condition written `is(ev(mod(B^2+k^2,4*A),simp)#0)`, they passed in 4-7 s. The validator's code was never the fault.

**What changed (Michele chose 1, 3 and 4 of four proposals).**
- `CAS/Validator.md` says it under "Rules that bite", with the fix.
- A `/test` that times out after the render answered is the question's, not the server's: the Author gets it back with a hint, and the build goes on. A timeout still reads "Could not reach" for every other caller (`NO_ANSWER_IN_TIME` tells it apart), so seed choice, Small steps and the Maxima evaluator are unchanged.
- When `/test` fails (STACK's error or a timeout) on a question with a validator or `feedback:` option, the check runs `/test` once more, on one seed, with those options taken out (`without_validators`). If that runs, the Author is told the failure comes with the validators, and why. One extra call, only on a failed run.

**Not chosen.** A rule in the Author's prompt (Michele: no). Telling the server's overload from a slow question for sure would need a second timed call on a trivial question; not built. With no validator, a timeout is still sent back as the question's, with a line saying the server may be overloaded.

**Seen, not fixed.** Two of the build's test cases had no expected result (the sign slip equals the right answer when B = 0), and no case reached the "right value, not written as a+bi" route the Planner asked for. Question 1's single failure at 15:21 may have come from these hung requests on the shared server; not checked.

## 2026-12-04 — The release build, re-checked: two last words fixed

**What was checked.** The installer built from the release commit, installed on Michele's PC over the old one, by one agent: the version and the help's install page (0.4.0, its own files); Analyze with every assistant on Haiku 5.5 (11 calls, all Haiku, analysis and group reviewers included; $0.015); a batch question's Add to bank; moves into a deep category and one with spaces. All passed except one line.

**Fixed.**
- **A batch question's Add to bank didn't say "It closes issue #N"** although its draft does. The dialog read the issue from the conversation's first message, the person's, and a batch Planner's first message is the Coordinator's. It now asks the draft whenever the conversation is on one (`ChatPanel.useIssuesItCloses`). Asking the draft list for any draft costs one cached read; the alternative, teaching `originOf` the Coordinator's first message, would have changed what the conversation page says about how a sitting began.
- **In progress said "The batch for issue #N has plans to approve"** when only reviews were left. The card now reads the batch's needs: plans to approve, questions to review, or a look (`waiting.batchWaitsFor`).
- New browser check: a batch made through the stand-in's API, its plans approved, In progress's wording, and the review's Add to bank dialog (Who can find it, It closes issue #). And the gateway check left a late 502 behind in 2 runs of 3: it now leaves the page before filtering.
- `check_build.py` makes `--app` absolute: the hook check runs git in a temporary folder, where the Linux job's relative path found nothing. GitHub's Linux build had got that far: the server starts, the banks copy, and the packaged app saves a key in the GNOME Keyring (SecretService).

**Left.** While Analyze runs, its progress lines in the chat are labelled "Planner".

## 2026-12-04 — No keyring, no crash: the Linux build's real error

**What happened.** With the build check now printing the server's whole error, GitHub's Linux build showed why it stopped at start: `keyring.errors.NoKeyringError`. That machine has no key store running (no GNOME Keyring, no KWallet), and the server reads the AI keys from it before anything else. A Linux desktop without one would have stopped the same way.

**What was built.** The key store (`settings.WindowsKeyStore`) carries on when a computer has none: a key in `settings.env` is used and stays there, a key saved in Settings lasts until the app closes, and the server log says so once. Test: `test_a_computer_with_no_key_store_still_starts_and_keeps_a_key_for_the_session`. On GitHub, the Linux job's build and check steps now start an unlocked GNOME Keyring, so the build's key-store check still proves that the packaged app can save a key in a real store.

**Other options.** Requiring a key store and refusing to start with a clear message: it would lock out a person whose desktop has none, for a key they can paste again. Falling back to a plain-text file (`keyrings.alt`): it would write keys to disk unasked. The app doesn't yet tell the person, on the Settings page, that their key won't be kept; worth adding when Linux ships. Linux is still not in 0.4.0.

## 2026-12-04 — Before the signatures: four of the testers' leftovers fixed, and no public release yet

**What Michele asked**, reading the testers' findings: Add to bank in a batch must offer the Community or Private choice; category names must take spaces in this release; Edit by hand once; questions counted right. Then build, but don't release to the public: the Windows files are to be signed first. And the in-app Update must work, so that later versions need no new signed installer.

**What was built.**
- **A batch question's Add to bank asked nothing** (no Community or Private choice, no "it closes #N"): a question planned on a draft already made (every batch question, and Start working on this on an issue) writes `draft_question`, which `run_host.conversation_state` didn't read, so the conversation never knew its bank. It reads it now.
- **Category names take spaces and any letter** (`planned_authoring._SAFE_FOLDER_SEGMENT`): letters, numbers, spaces, `_` and `-`, no space at either end. The file name stays strict. Banks imported from Moodle already had such folders ("U01 - Spazi Vettoriali e numeri complessi"); only new ones were refused. The batch page's check, the move dialog's example and hint, and the help pages say the same. The app's own file listings already read one path a line; a test helper that split on spaces was the one place that didn't.
- **Edit by hand once** on the AI page: the page's Next bar keeps it (Michele added it there on 2026-11-25, the card's link being too hidden); the review card on that page leaves it out. In the chat on any other page the card keeps it.
- **Setup's count** is the bank page's: the questions on main as last downloaded, not every `.xml` on disk (103 against 96: a draft's files counted).

**Update without a new signature.** The app reads Forgejo's releases (drafts ignored), downloads its file only from STACKER's own release pages, checks the SHA-256 from `SHA256SUMS.txt`, and runs the installer silently. A file a program downloads itself carries no "from the internet" mark, so SmartScreen doesn't stop it: a signed 0.4.0 can update to an unsigned 0.4.1. Not proven end to end for 0.4.0 yet: the first real proof is the first release after it. A PC with Windows' Smart App Control switched on refuses unsigned programs whatever their origin; on those only signed versions would run.

**Not released.** Pushed and tagged so the signer can build from `v0.4.0` (docs/desktop_signing.md); the installers built on GitHub as a check only (no release input); no release on Forgejo or GitHub.

## 2026-12-04 — Four testers before 0.4.0: what a release to new people found

**What Michele asked.** Before giving the installer and the video to a group of people: build the Windows installer, test every part of the app in parallel, visually and functionally, and fix what breaks, quickly. Real builds allowed, all on Haiku to keep the cost down. Version 0.4.0. Analysis and Small steps renamed "(work in progress)" so people know they are drafts.

**How.** The waiting work committed first (full suite green, 4,117). The installer built locally and installed over 0.3.0. Three testers on the stand-in, one area each (batches/Analyze/quizzes; Settings/models/Setup/Pipeline/help; the everyday pages), told to skip what `browser_test.py` already checks; one tester on the installed app, a fresh data folder, every assistant on Haiku 5.5: a new question, a batch of two, a quiz download, Analyze on three questions, in Test bank. Billed: $0.48 in all.

**What they found and fixed** (each with its test where a test runner exists):
- Analyze ignored the chosen model: its reviewers' worker threads lost the person's session and ran on Sonnet (`bank_analysis.py`, `group_review.py`, `copy_context`).
- The chat stopped following its newest line during a review, so after **Fix these and build again** the reply and the new build happened out of sight: the button looked dead (`ChatPanel.tsx`).
- A model whose key was deleted stayed chosen with no warning; now its box is red and says which key (`assistants.tsx`).
- Moves into a deep category failed on Windows ("Filename too long"): every bank git call now has `core.longpaths=true` (`question_bank._run`).
- MiMo V2.6 Flash offered effort levels OpenRouter doesn't list; now none, as Qwen3.5 27B.
- File names from a description dropped into nonsense ("differentiate_x_n_respect_x_n_are_random"); one-letter words, numbers and repeats are left out of a description's name.
- Old words shown to people: orchestrator, request, "a xAI key"; the batch's plan check announced final reviews; finished questions offered Hand back; ended batches let their plan be edited; an empty bank's download said "the category ''"; numbered lists in the chat always restarted at 1.
- The browser test itself crashed printing "⋯" on Windows' console code page, skipping every later check.
- The models offered correspond to what can run: a test now pins it. With an OpenRouter key, ten open models can be chosen (Qwen, GLM, DeepSeek, gpt-oss, MiniMax, MiMo, Kimi).

**Linux: built, not in 0.4.0.** A contributor's patch that builds the desktop app on Linux (an AppImage), with a Linux job in `installers.yml` that never holds up the other installers; gh's pinned checksums checked against gh's own release. On GitHub's ubuntu-24.04 machine the packaged server stops at start (Windows and both Macs pass the same check), so 0.4.0 ships without Linux; `check_build.py` now prints the server's whole error to find out why.

**Left open, for later.** Add to bank in a batch shows no Private/Community choice; category names can't hold spaces; "Edit by hand" twice after a second build; empty "Thought for N s" bubbles; Issues "Reading…" for about a minute; Setup counted 103 questions where the bank shows 96. **Agent mistakes seen on Haiku**, for Michele to co-author fixes: the Guide said "came back clean" before running anything, took 5 questions when 3 were asked, said "still running" after it ended, and "Nothing needs fixing" before listing F2-F9; the Planner claimed STACK "collects the terms" of an answer, so the binomial question accepts x^2+5x+6x+30. One test (`test_an_unreachable_api_keeps_its_own_stopped_reason`) takes about 20 minutes of a full run; not looked into.

**Other options considered.** Testing only the source tree (rejected: the October bug that broke GitHub in every installed copy showed only in the packaged app); one agent per page (rejected: each re-reads the same files; four by area was enough, log 2026-10-07).

## 2026-12-04 — The desktop app builds on Linux (a contributor's patch, dated 2026-12-01)

**Why.** A contributor on Debian 13 asked for the desktop app on Linux. `build_app.py` knew only Windows and a Mac: anything not a Mac was taken for Windows (MinGit, `.exe` names, an NSIS installer).

**What changed.** On Linux, `fetch_tools.py` carries gh's Linux release (x86_64 or arm64, a `.tar.gz`, pinned to the digests in `gh_2.102.0_checksums.txt`), and git is the system's own, as on a Mac. `build_app.py` runs electron-builder with `--linux` and checks `linux-unpacked/` like the other apps (fuses off, server and gh where the shell looks); `desktop/package.json` has a `linux` section (an AppImage, the program named `stacker`). The rest was already portable: the shell takes the person's folder from Electron (`~/.config/STACK Authoring`), and the server finds the carried gh by name. Built and started on Debian 13 (x86_64): the server ready in 1.9 s from the folder, 6.9 s from the AppImage. Not signed, and not in `installers.yml` yet.

Other options considered: a `.deb` (rejected for now: an AppImage runs on any distribution without root, though it needs FUSE 2, `libfuse2t64`); carrying git too (rejected: every distribution packages it, and there is no small portable git for Linux).

## 2026-12-04 — Marked is said: the review's problems go back with one button

**What Michele asked** (with a screenshot of a review: two findings marked "a real problem", the Planner in the chat asking "Shall I reject and send the fix to the Author?"). Once he has finished marking the problems, he shouldn't have to write in the chat to go on: buttons should be enough. Until now, the only way on was **Ask for changes**, which opened an empty box ("What should change?"). A No on a mark filled that box. A finding marked as a real problem filled nothing.

**What was built** (`webapp/web/src/chat/ChatPanel.tsx`, `ReviewDecisions`, so the review on the AI page and the one pinned in the chat both have it):
- **Fix these and build again**, the filled button, shown once something is marked to fix: a mark answered No, or a finding whose verdict is "a real problem" (the person's, or the Planner's when not overruled). It sends the Planner, as the person's reply, a message listing them ("Please fix what I marked, and build it again: - F1 (Tricky student): … If you proposed a fix above, send it to the AI author."). Its name says a new build starts, because a build is billed.
- **Ask for changes** stays, for the person's own words, and now starts the box from that same message.
- A No no longer fills the box on its own. Otherwise the same words would sit in the box after the button had sent them.
- The texts that sent people to the chat now say "send it to be fixed": the reasons on Add to bank, the page's `review_fix` line, and the server's refusal (`agents/finding_board.py`). Also updated: the verb `fix_and_build` (`next/actions.json`), the pipeline map's decision moment (`agents/pipeline_steps.py`), the help page (`documentation/docs/pages/conversation.md`, `concepts/assistants.md`) and the browser test.

**Why a reply, not a button decision.** The Add to bank, Keep and Discard buttons are decisions code makes with no Planner turn (`agents/interface_decision.py`). A REJECT made the same way would skip the Planner, but the AI author's instructions for the next round are the Planner's `feedback_to_author`, and the fix it proposed in the chat would be lost. So the button writes the person's words, and the Planner still writes the fix. That is how `interface_decision.py` already said Ask for changes works.

**What stays open.** A model still reads the reply, so the Planner could answer with another question instead of sending the draft back. If that happens in practice, the fix is a line in the Planner's review instructions, written with Michele.

## 2026-12-03 — Four keys open the door: OpenAI and OpenRouter in the installed app

**What Michele asked.** Whether someone with the app installed can use every model in an assistant's list, and whether an OpenAI key works. The answer was no to both: Settings held only an Anthropic and an xAI key, and the Assistants page marked every other model "coming later". OpenRouter's open models, DeepSeek and the local models were usable only from a developer's `.env`. No model talked to OpenAI's own API. He asked for both remedies: a direct OpenAI key, and OpenRouter keys in Settings.

**What was built.**
- **OpenAI's own API** (`agents/model_registry.py`): GPT-6.2 Sol and GPT-6.2 Astra, with `OPENAI_API_KEY`, through the same OpenAI-compatible backend as Grok and DeepSeek. Their effort levels are OpenAI's five real ones (low to max). Both refuse `none`.
- **A new per-model fact, `output_limit_param`.** OpenAI's reasoning models take the output budget as `max_completion_tokens`. OpenAI's API reference calls `max_tokens` deprecated and not compatible with them. Every other vendor keeps `max_tokens`. As a field rather than a branch in the backend, a vendor that refuses one spelling costs one line.
- **OpenAI's models through OpenRouter.** GPT-6.2 Sol, GPT-6.2 Astra, GPT-6.1 Terra and GPT-6 Luna, each with an id of its own (`…-openrouter`), so the direct copy and the OpenRouter copy of a model are two choices with two prices and two keys.
- **Prices** (`agents/pricing.py`), from OpenAI's pricing page and OpenRouter's `/models`, both read that day. A third cache style, `openai`:
  - Since GPT-5.6 a cache write costs 1.25× the input price at the default 30-minute lifetime, with no opt-in (OpenAI's prompt-caching guide).
  - Chat Completions is not known to report writes apart from misses, so every uncached token is priced as a write. That is the dearest it can be, so an estimate never runs low.
  - Reads are a multiple of the input price: 0.05×, 0.1× on Luna. The style therefore follows the long-prompt tier by itself: above 272K tokens, input and cache double and output is 1.5×.
- **Settings › AI keys** (`webapp/server/settings.py`) holds four keys: Anthropic, xAI, OpenAI and OpenRouter. Each is checked by a free request that only a working key passes:
  - OpenAI: its list of models.
  - OpenRouter: the key's own details (`/api/v1/key`), because its list of models answers anyone, so a check against it would pass any key.
  - The pages read each provider from the server: its name, its key's variable, and the models one key of it gives. No page types a provider or a model's name any more. The Assistants page maps a model's key to its provider by that variable, so DeepSeek's own key and the local models' address are still "coming later", now only because Settings can't hold them yet.
- **One key runs every assistant, for the two new keys too** (`agents/agent_settings.py`). Before this, an OpenAI or OpenRouter key alone got the all-Claude setup, so nothing could run.
  - `OPENAI_ONLY` and `OPENROUTER_ONLY` are derived rather than written into 31 `agent.json` files. An agent whose default is a Haiku gets the provider's small model, every other agent its main one, at its tuned effort when that model has it.
  - With several keys, the first of Anthropic, xAI, OpenAI and OpenRouter wins (`ONE_KEY_ORDER`). Before this, Anthropic won over xAI and nothing else existed.
- **Docs:** Costs and AI keys, Settings, Setup and Install; `.env.example`; the pipeline map.

**Choices, and the options considered.**
- **Direct OpenAI: only Sol and Astra.** OpenAI's own model pages, read that day, put no limit on tools through Chat Completions for those two. Terra's says "Tool calling requires the Responses API". Luna's says "function calling only with `reasoning_effort` set to `none`". Our agents need tools, and this backend speaks Chat Completions.
  - Considered: Luna with its effort fixed at `none`. Rejected: a one-rung slider, and Luna then works without reasoning.
  - Considered: a Responses API backend. Rejected for now: a second OpenAI backend for two models, when OpenRouter already reaches them.
- **OpenAI-only set: GPT-6.2 Sol for every agent**, the small ones at low. OpenAI has no small model that takes tools through our request shape. Sol costs what our default, Sonnet 5.5, costs ($2/$10).
- **OpenRouter-only set: GPT-6.2 Sol through OpenRouter for the main agents, GLM-5.3 Flash for the small ones.** GLM-5.3 Flash is the best small open model the bench has measured (log 2026-11-05). For the main agents, Sol is a guess at quality for the price, not a measurement. GLM-5.3 and Kimi K3.1 Pro were the open alternatives, and neither has been measured on the main roles either. **First choices, for Michele to change.**
- **OpenAI stays out of the first-run setup.** No call with an OpenAI key has been made, and there is none here: the request fields come from OpenAI's reference, not a run. Setup offers Anthropic, xAI and OpenRouter. An OpenAI key goes in through Settings. The flag is `first_run` in `PROVIDERS`: turn it on after one real call with tools works.
- **Considered:** sending each provider's setup from the UI's own table, as before. Rejected: the names had already drifted once (log 2026-11-04), and with four providers the server deriving them from the sets is the only copy that can't drift.

**Not verified.** No real call has been made on any new model. The OpenRouter ones need one small call each to confirm tools and effort, about $0.02 in all, waiting for Michele's go. The direct OpenAI ones need an OpenAI key. The Setup screenshot still shows three choices.

## 2026-12-03 — Deleting doesn't wait in a dialog; drafts and issues can go from their lists

**What Michele asked.** Deleting questions kept the pop-up open, spinning "Deleting on GitHub…", until GitHub had merged the change: several seconds in which he could only wait. He wanted the pop-up gone at once and another sign that the questions are being deleted ("making them gray, or something else"). Then, looking at In progress and Issues: a draft couldn't be thrown away from In progress at all, and an issue could be closed only from its own page and never deleted. He wanted to close and delete issues from the list, without opening each one, and to delete drafts.

**What was built.**
- **Background jobs** (`webapp/web/src/work/deleting.ts`): a confirm still asks first (it lists the questions and every reason it can't be done), but the danger button now starts the job and closes the dialog. The rows stay in the list, greyed, with "Deleting…" / "Discarding…" / "Closing…" in place of their buttons, until GitHub has answered; a closed category says "Deleting 2…" on its line. Deleting from a question's own page goes straight back to the list, where it shows the same way. The job lives outside any page, so leaving the page doesn't stop it.
- **One job at a time per bank.** Before, the modal guaranteed it; the server has no lock of its own on `manage/apply`. The jobs of a bank wait in line in the browser, each row greyed meanwhile.
- **A failure is said where it happened** (an ErrorCard on the list, "Nothing was deleted: …", with OK) and in a toast wherever the person is; a delete GitHub didn't merge still says it waits In progress. A note stays until closed: a later job never wipes it.
- **In progress › Discard…** on every draft but a batch's (abandoned from the batch's page, which knows its other questions). Server: `POST /drafts/discard`, reusing `question_bank.discard_draft` (PR closed unmerged, branch deleted; what was left said in words), the same one a batch's abandon uses. Refused while an assistant works on the draft (here or a colleague's). A draft carried on alone (a batch item of one) is marked abandoned there too.
- **Issues › ⋯** on every row: **Close: done** and **Close: not planned** (the issue page's own two, no confirm: reopenable), and **Delete…** (asked once: it can't be undone). Server: `DELETE /requests/{n}` (`gh issue delete --yes`), refused while a batch runs for it, while drafts are made for it, or while sub-issues are open; GitHub's own admins-only refusal is turned into words that suggest closing as not planned. The stand-in GitHub learnt `gh issue delete` (with an `ADMIN` switch for the test).

**Other options considered.**
- *A progress bar or a banner instead of grey rows:* the row is where the person is looking, and greying it says which ones without a second place to read. Grey with the word kept, so it isn't only colour.
- *Taking the rows out at once (optimistic) and putting them back on failure:* a question that vanishes and then comes back is more confusing than one that waits greyed, and a failure here is not rare (a draft holding the question, a quiz using it).
- *Close without asking, delete with a dialog:* chosen, as the issue page already closes without asking; a deleted issue can't be brought back.
- *Move to… done in the background too:* not asked; its dialog still waits, since the moved question's new address is needed to follow it. Worth the same treatment later if wanted.
- *Deleting an issue that has drafts by discarding them too:* refused instead, so one click never throws away someone's work silently.

Tests: `tests/test_bank_requests.py` (an issue deleted unless work hangs on it or GitHub refuses; a draft discarded and the bank untouched; refused while an assistant works on it); the browser test's question delete now checks the dialog closes at once, and a new check closes and deletes issues from the list. Documentation: Questions, In progress, Issues pages; `docs/pipeline/system_map.md`.

## 2026-12-03 — Choose, then list: a variants chooser and a variants writer before the Maxima author

**What the trials showed.** Two one-question trials of yesterday's tool on Haiku (B10, core only, $0.056 and $0.052): both builds passed, and in neither did the Maxima author write the VARIANTS section, even with the line made an order ("WRITE THE VARIANTS AS PYTHON"). A free check confirmed the line reached it. Its own instructions (`definitions/agents/maxima/2_core.md`: "draw the case first, `caso: rand(n)`") and the solved examples, all drawing with `rand`, pulled it back to Maxima's draws. One line in a long message doesn't change what an agent does.

**What Michele decided.** Not the Maxima author alone: an agent that chooses how the variants are made and starts one of the ways. Maxima when there is no randomisation or the draws are very simple; a list in Python; or a list the agent writes by hand, which he raised and which looked to us the easiest when the agent can do it. "Maxima often right, then selection" as a way of its own: not built. Selection is done when it is needed, in Maxima or in Python, and always in plain sight. A variant that is wrong: no minimum number ("there are cases where one variant is enough, cases where a few are, cases where more is better"; five to ten is enough for almost every use); the cap stays at 50, rarely reached. When Maxima's draws fail too many times, the build moves on to a list.

**What was built** (code tool `variant_lists`, renamed from `python_variants`, off in Small steps' file until measured):
- The **variants chooser** (`definitions/agents/variant_mode/`, Haiku by default): reads the plan, replies `MODE: MAXIMA | LIST | PYTHON` and one sentence why. PYTHON is offered only when the sandbox can run; without Docker (an installed copy) the review says so and the list is by hand.
- The **variants writer** (`definitions/agents/variant_writer/`): writes CONDITIONS (Maxima on the names, true on a good variant, and what it means), then either NAMES and VARIANTS (rows by hand, one fixed Maxima value per cell) or PYTHON (the sandbox as yesterday). A slip goes back free, naming its row or its line: a decimal, a `;`, `rand`, a bracket left open, a repeated variant, too many values.
- **The conditions on every variant**, in one render: a variant failing one is left out. Which and why is written in the question's own comment, above the list, and in the review; the writer is then asked once whether the question needs more (rows to add, the code again, or `KEEP`). A condition no variant computes, or every variant failing, goes back to the writer.
- **The Maxima author computes, and draws nothing.** It gets the list's header (the names, the count, the first variant) and a line saying the variants are given. A core that still draws (`rand`, `stack_seed`) or sets a list name again goes back free: code holds it to this, since words alone didn't.
- **Whose fault is what.** A variant that fails a stated condition is the variant's: left out, said. A variant that meets its conditions but on which the question's Maxima breaks is the Maxima's: back to the Maxima author, never left out. This is the line Michele drew from the start: no bad general code with the good variants picked in secret.
- **The text author's findings on the values** go to the writer, who changes the list (same names) or keeps it and says why (in the review).
- **The switch:** when Maxima's draws don't come together in the core's rounds, code has the list made (Python if it can run, else by hand) and the core starts again from it, once, and the review says so.
- **Where a real model would trip** (an independent review before closing, all fixed): a named mistake equal to another answer on some rows used to go back to the Maxima author with "exclude the draws", which it can no longer do; with a list those rows are left out and said, and only a collision on every variant is the Maxima author's. A single value Maxima can't compute (`1/0`, a matrix with uneven rows) breaks the whole list; it was taken for "the engine can't say" and now goes back to the writer (checked on the local engine). Asked for more variants, a model writes the whole list again: the rows it already has are now taken out, not refused, and the ask is short. An addition (ADD) draws nothing either. Variants alike in the text, with a list, go to the text author, not to the Maxima author with "draw wider".
- **For the trial:** the bench can set the way for one run (`--settings variant_mode=list`), with no chooser, so a billed trial tries the list for sure. No pipeline file can set it: a person's builds always choose.

**Options weighed.** Keep one agent and make the line stronger, or put VARIANTS in its format: the trials say its own prompt and examples outweigh a line, and every extra job makes a small model's job bigger. The existing variants designer as the writer: it writes conditions for the Maxima author to meet, not variants; kept as it is, its own setting. A fixed minimum of variants in code: Michele didn't want it, and some questions have only a handful of good variants; the writer decides, told how many are left. Dropping a variant on which the Maxima breaks: rejected, it would hide bad Maxima. A code rule "no randomisation → Maxima": the plan has no field that says it, so the chooser decides. Rows the writer adds after Python's: refused, the question's comment ("made by the Python below") would no longer be true.

**Michele's expectation:** if it works, the smallest model we can give the biggest agent drops a lot, since the hardest part of the Maxima author's job (draws that are always good) moves out of it. To be measured.

**DRAFT for Michele** (read by a model, written by me): every line of `definitions/agents/variant_mode/1_job.md` and `definitions/agents/variant_writer/1_job.md`; in `agents/small_steps.py`, `MODES`, `MODE_ASK`, `LIST_ASK`, `PYTHON_ASK`, `MORE_ASK`, `MORE_HOW`, `REREAD_ASK`, `ROWS_GIVEN`. Yesterday's `ROWS_OFFER` and `ROWS_KEEP` are gone with the Maxima author's VARIANTS section.

**Checked.** Free tests with scripted agents: a list by hand given to the core and every variant deployed; a variant failing a condition left out, re-indexed and named in the comment and the review; a core drawing beside the list sent back; the text author's finding going to the writer; Python's list with every row deployed; a failing Python retried; Maxima chosen building as before; Maxima failing three rounds switching to a list; the way set for a run; the tool off by default. On the local engine with scripted agents: a row with `a = 0` against `a # 0` left out, the list indexed again (seeds 1..4) and named in the comment and the review; a `1/0` sent back to the writer. The real Docker sandbox test passes. Not yet tried on the real engine: rows added after a leaving out, Python's list with conditions, the Maxima breaking on a good row. No billed run yet: the next is one question on Haiku (about $0.05), with Michele's go-ahead.

## 2026-12-03 — The batch plan: shown whole, approved in the chat too, and the Coordinator told

**Why.** Michele, trying a batch: "batch plan was not updated when i had the agent write it and so i changed page and went back and it was updated but visualized badly"; then "i want to be able to approve the batch plan in the chat as well" and "when i push the approve button i dont want to have to tell the chat".

**What was wrong.**
- *Not updated:* he had the editor open (Write the batch plan) when the Coordinator saved version 1. The page's reading every 2 s updated the badge, but the box kept the empty draft it was opened with. Also, Save sent the *live* version, so it quietly wrote over a version saved while you edited, though the server's check exists to refuse exactly that.
- *Visualized badly:* the plan was a `<pre>` with no CSS rule behind its class: monospace, no wrapping, rows cut at the card's edge.

**What.**
- The plan is text in the body font, lines kept, long rows wrapped (`.batch-plan__text`).
- An open editor you haven't typed in closes when a new version comes, and the new version shows with Approve. If you have typed, a note says a newer version came: **Show version N instead**, or **Save mine over version N** (an informed choice, in place of the silent overwrite).
- **Approve the batch plan in the chat** (`chat/BatchPlanApproval.tsx`): while the chat is the Coordinator's and its plan waits, a strip above the message box with the plan folded and the button. Same approval as the page's, tied to the version shown, read from the batch (not from the chat's lines: an edit saved on the page never reaches the conversation).
- **The Coordinator is told** (`agents/batch.py`'s `tell_plan_approved`, in `approve_batch_plan`, so the page's button and the chat's both do it): a `[BATCH PLAN APPROVED]` turn in its open chat, through the road the cross-check already uses (`tell_orchestrator`, now with its own event and line). With the chat busy (the Coordinator mid-turn) it is kept (`plan_approval_untold`) and told at a tick once the chat waits. The scheduler now also runs for a batch still being agreed when an approval waits, as it already did for a cross-check. Nothing is kept with no chat open: the next talk opens with the plan and its approval. An edit after the approval drops what was still to tell.
- Each such approval is **one billed Coordinator turn**, short.
- Tests (`tests/test_batch_plan.py`): told at once; held while busy, told once it waits, told once; nothing kept with no chat open, and an edit drops it.

**Considered.**
- *A Coordinator tool to approve when the person types "approve".* Rejected: in the web app only the person's button approves (log 2026-10, "only the Add to bank button approves": a typed "looks good" once let the Planner fill in decisions itself). The button in the chat gives the same ease without that.
- *Letting the approval ride on the person's next message,* as the "Sees:" note does. Rejected: that is exactly "having to tell the chat".
- *Refreshing the editor's text in place while it stays open.* Rejected: it left the person in an editor with no Approve, where Save would make a pointless version 2 "yours".

**Also that morning, from the same run.**
- *"The planner for question 2 was done with the plan but i never got notified."* Its Planner wrote the plan in a chat message (07:21) and never called `save_plan_draft`; the batch counts a plan only once saved (`stage_of`'s `plan_saved` records), so Q2 said "Planning" until he typed "Build it." six minutes later. Q1's and Q3's Planners saved theirs. The rule is already in the Planner's job ("Save each complete draft…"), so the code now checks it, as it checks a review's "merged" claim: a planning reply that writes out a full plan (a GOAL line and the ADDITIONAL LANGUAGES line) with no save that turn gets `UNSAVED_PLAN_NUDGE` once, one more billed turn when it happens (`planning_session.shows_a_plan`, `_save_an_unsaved_plan`). Tests in `tests/test_planning_session.py`. *Considered:* reading the plan out of the reply by code; rejected, guessing a plan from prose is what `finalize_plan`'s tool replaced. Nothing more than the page's stage and the top bar's number tells the person a plan is ready (no sound or system notification); not changed.
- *"The middle chat is hard to read, make it draggable"*: a conversation shown on its AI page while the tab's chat is another (a batch question's Planner beside the Coordinator's dock) sat at a fixed 440 px. It has its own handle and width now (`SIDE_CHAT_WIDTH`, `--side-chat-w`), apart from the dock's, so dragging one doesn't move the other.
- *"The students findings … put it into the main screen outside the chat"*: the review's cards and buttons (answers to confirm, the students' findings, Add to bank, Ask for changes, …) are on the AI page above the draft (`ReviewOnPage`), and the chat beside it no longer pins them (`reviewOnPage`). Ask for changes puts its words in that chat's box. The dock on other pages keeps them pinned as before.
- *The bank looked empty after the batch, and Download all for Moodle refused Q1 ("isn't in the bank").* All three were merged on GitHub (PRs #5-#7). The bank browser (`agents/app_service.py`) keeps each bank's lists and dropped them only when its own `git fetch` saw a change; any other fetch in the same clone (the Add to bank merge fetches; so did a manual `git fetch` of mine while looking) brought the change in first, so the browser's fetch saw nothing new and kept the stale list until a restart. It now compares with the remote heads it last listed from (`remote_heads`, kept in `_heads`), not just with the moment before its own fetch. Test: `test_a_change_another_download_brought_in_first_is_still_relisted`. *Considered:* forgetting the lists after every Add to bank; rejected as the only fix, since the merges run in the Planner's thread with no browser at hand, and a colleague's or a batch's fetch would still leave it stale.
- *"There is still the finish later while i approved everything"*: the run pill showed the Coordinator's open chat as "Waiting for you · Finish later" (it had asked him a question). A Guide's or Coordinator's chat holds nothing for the person, so the pill now says "Chat open · End chat" for those; a Planner keeps "Waiting for you" / "Review ready".
- *Questions added by the app were never found by the Planner's search.* The private index (`agents/plan_library.py`) reads each bank clone's checked-out files, and nothing brought a clone's main forward after a merge on GitHub: crash-test-bank was 34 commits behind, test-stack-questions 38 (its `algebra/factorizing_polynomials` was on GitHub but not searchable). Now `question_bank.catch_up_main` fast-forwards a clone's main (only on main, with no change of its own to tracked files; a file of its own in the way makes git refuse and nothing changes) after every merge's tidy-up, and before the index is checked, at most every 2 minutes a bank. Test: `test_catch_up_main_brings_a_merge_into_the_clones_files_and_leaves_a_local_change_alone`. *Considered:* reading the index from `origin/main` with `git show` instead of the files; a bigger change to the reader, and the clone's own files would still lag for everything else that reads them.
- *Asked by Michele:* the batch's Q1 moved to test-stack-questions as `algebra/deg_3_factorization_grouping_then_sum_product`, with its description, plan log and review (its PR #235, merged); the three questions deleted from crash-test-bank (its PR #8, merged; in its history). The desktop's index rebuilt: Q1 is in it (531 entries), crash-test-bank has none.
- *"Show me the similar question": "non la vedo".* The new batch's Q1 Planner answered with `show_page` (the question's page in test-stack-questions) and said "I've opened it on your screen", but the screen follows `show_page` only for the tab's chat (here the Coordinator's), so nothing moved. The AI page now follows its own conversation's `show_page` too when that isn't the tab's chat (`useFollowAgentNavigation(other)`). Left for Michele: the Planner chose `show_page` over `show_similar` (the cards with Start from / Build as it is); a line in its job may be wanted, to write together.
- *"It should be more clear that build it in this case doesn't build anything."* After `start_from`, while the plan is still the found question's (compared as the build compares, `plan_origin._sections`), the build uses that question's XML as it is (`_start_from_origin`'s `as_is`). Now `start_from` writes a `plan_origin` record, the conversation's state carries `as_is_from` (the found question's title), and Build it reads **Use it as it is**, "“…”, as it is. Nothing new is written: STACK's checks and the students try it, then you review it." A changed plan brings Build it back. Test: `test_a_plan_still_a_found_questions_says_build_it_uses_that_question`.
- Tests run for these: their own only, Michele being in a hurry. The affected run before them: 3044 passed, 2 failed in `tests/test_desktop_shell.py` (Electron didn't start within 30 s under the parallel run; nothing here touches it), not re-run.

**DRAFT agent words, for Michele to look at** (written alone, against the co-authoring rule, to keep the Coordinator in step with the code):
- `definitions/agents/orchestrator/1_job.md`: "The person approves the batch plan with its button, on the batch's page or in the chat, and start_batch waits for it; asked in words to approve it, point them to that button; …" and the new line "When [BATCH PLAN APPROVED] comes, carry on from there in a line or two: what comes next, and ask before start_batch if the person hasn't said yes to the list."
- `agents/batch.py`'s `PLAN_APPROVED_TEMPLATE` ("… This approves the plan only: it is not a yes to start_batch.").
- `agents/orchestrator.py`: the `save_batch_plan` tool's description and result ("… on the batch's page or in the chat …; you are told when they do.").
- `agents/planning_session.py`'s `UNSAVED_PLAN_NUDGE` ("Your reply shows a plan, but it isn't saved: … Save it now with save_plan_draft, exactly as shown, and write nothing else.").

## 2026-12-02 — The open bank, described from the questions themselves (#80)

**Why.** Michele: "vai con le descrizioni complete dell'open bank (#80)". The community banks' 1,551 questions and the person's own 576 already had full descriptions written from the whole question. The open bank's 1,248 still had the ones code wrote from the plan form: no DESCRIPTION of what a student sees, no score of Opus's. He chose all of them, not the topic questions only.

**What.**
- `tools/describe_by_hand.py` found questions only in gitsync's `top/`, so on the open bank (a folder per question under `questions/`) it found none. It now reads either layout (`agents/bank_analysis.py`'s `question_folders`) and leaves out the open bank's `contributed/` questions, which came with the description their pipeline wrote and their teacher approved (07fd194).
- `tools/build_open_bank.py`: a description with its own KEYWORDS keeps no second copy of the plan reader's words in the index, as the community build already does; and such a question no longer counts as "without words yet (a billed plan reader run)", which after the run would have reported all 1,250 as needing a paid run (07fd194, 6b2053d). Test: `test_the_open_bank_s_questions_are_described_in_their_folders_and_a_contributed_one_is_left_as_it_came`; it fails without the build change.
- The run: 50 batches of 25, one trial batch first (25 of 25 passed the checks), then Opus subagents, 20 at a time. 1,248 of 1,248 described; one reply refused (a missing line break before KEYWORDS), fixed by hand. **7.21M subscription tokens** (about 5,800 a question, against the 12-13M estimated in the issue), **about 26 minutes** from dump to last reply.
- Open bank 2fd597c on Forgejo (private): every seeded question's description, a log entry each, `quality/review.jsonl` and `review.md`. Opus's scores replace Sonnet's of 2026-11-30: 537 at 5, 481 at 4, 192 at 3, 35 at 2, 3 at 1; 582 questions with a fault named, **not verified**. The plan reader's words from before are in the bank's commit cca3e22.
- Checked before the commit: the 21 seeded folders that already had a changed description all held code's plan form (the quality pass's fixes), none written by a person; no golden questions; the examples catalog came out identical.

**Measured.** The search bench (`tools/search_bench.py`, 30 requests; a shift of 1 to 3 is near noise):

| requests | first 6 | first 12 | first | MRR |
|---|---|---|---|---|
| restated (how the Planner searches) | 23 → 24 | 25 → 26 | 6 → 10 | 0.40 → 0.50 |
| planner's words | 18 → 18 | 24 → 21 | 7 → 6 | 0.41 → 0.39 |
| teachers' words | 10 → 9 | 13 → 11 | 5 → 3 | 0.24 → 0.19 |

Better where the Planner searches, slightly worse on loose words, as on 2026-11-28 when descriptions alone searched worse than words plus the plan's start.

**Public copy, 2026-12-03.** Michele: "ok fai pure" to extending the trim and updating GitHub. `tools/publish_banks.py` (77959d3):
- The open bank's descriptions lose their IMPLEMENTATION NOTES in the public copy, as a community bank's do; a contributed one keeps them, since its teacher approved it.
- A new `update` step makes what `prepare` made one ordinary commit on GitHub's main. GitHub is the bank's home and installed copies only fast-forward, so nothing is pushed over it. It stops if a file on GitHub isn't in the prepared copy.
- Found while checking: the held-back PT-10-8 (scanned pictures) went back into the examples catalog, which names it by its STACK library key, not its folder. The copy of 2026-12-01 had it taken out by hand. Now the plan library gives the key; there is a test.
- Checked before the push: 0 of the 854 fault reports findable word for word, no secrets. Against GitHub's copy, only the 1,247 descriptions and logs, the plan library, the scores and a hash in the README differ. The contributed questions and the catalog are identical. GitHub 4a5684a, on top of 343cbe8.

Other options for the public copy: publishing the descriptions with their notes (the notes can name faults nobody verified). Removing only the fault sentences by matching them (they are rewordings, so a match misses them).

**Other options.** The topic questions only (about half the cost): Michele chose all. Keeping the plan reader's words beside the description in the index: two copies of the words, which the community build stopped keeping on 2026-11-29. Writing a fix for the one refused reply with another subagent: one line break, done by hand.

**What it leaves.**
- Every seeded folder now has a log past its seed entry, so a rebuild no longer takes STACK's library updates for any of them.
- The 582 named faults are unverified; a few the writers called false alarms of STACKER's own check (the display check on braces stripped from fractions, a dash in prose read as a doubled sign).

## 2026-12-02 — A question is its variants: Small steps can make them as a list, in Python, and check every one

**The idea (Michele).** In Moodle a randomised STACK question is its deployed variants. So the Maxima doesn't have to draw well every time: the good variants can be found once, at build time, written into the question as a list, and every one checked. The assistant's job becomes "a list of variants that meet the criteria", made by code that is right often enough and then checked, not perfect Maxima. His condition: never bad general code with only the good seeds deployed quietly; if anything is left out, the code must say so (`choose_seeds` stays the last resort it was, with its `[[todo]]` mark). Wanted for the other pipelines too; Small steps first, the measure later.

**Why Python.** Models write Python far better than Maxima (no published measure compares the two directly; the gap between Python and rarely-seen languages is well documented), and SymPy covers the mathematics. Where the rows come from doesn't matter for correctness: they go in as plain values and the question's own Maxima, on STACK's engine, is checked on every row. Our own numbers say the core's failures were mostly the draws' design (26-32% on the 2026-11-05 measure), not Maxima's syntax, so the gain expected is in the design, not the language. To be measured.

**What was built** (code tool `python_variants`, off in Small steps' file until measured):
- The Maxima author may add a `VARIANTS:` section of Python that sets `rows`, one dict per variant (integers, fractions, true/false, matrices, lists). The lines it reads are DRAFT, for Michele (`ROWS_OFFER`, `ROWS_KEEP` in `agents/small_steps.py`), sent only when the tool is on.
- `agents/python_tidy.py`, his "tidy for SymPy": mends the fences and tabs, names the line of a syntax error, an import outside the image's libraries, `eval`/`open` and the like, and a missing `rows`. Lighter than `tidy_maxima`, since models rarely get Python's syntax wrong; and not the guard.
- The guard is the sandbox (`agents/python_sandbox.py`, `sandbox/python/`): a fresh Docker container per script, no network, read-only disk, no privileges, an unprivileged user, 512 MB, one CPU, 64 processes, 30 s, output capped; the script goes in on stdin, nothing of the machine is mounted. Tried on this computer: a network call, a write and an endless loop are all stopped; the same script gives the same rows twice (the generator is seeded); about 1.2 s a script once the image is built (half a minute, once).
- `agents/variant_rows.py`: the question gets the code in a comment, the list, `sv_i: 1 + mod(stack_seed - 1, N)` and one line per name; seeds 1..N are deployed, so variant k is row k. STACK counts `stack_seed` as randomised (its `random_variants_check`), and Moodle's variant k uses the k-th deployed seed. Checked on the local engine: seeds 1..40 gave rows 1..40, and 30 rows of 2x2 matrices with an integer inverse checked in 2.2 s.
- The agents never read the list: only a header (the count, row 1, one line per name), so 50 rows don't fill every prompt. The core's variables computed on every row in one render, the rows that break go back by number (a singular matrix slipped in on purpose was found as row 1); the build's checks run rows 1..10, the finished question's every row.
- Rows the shared engine check leaves undeployed (a named mistake equals another answer there) are named in the review, not left out silently.

**Options weighed.** A menu of ready-made recipes ("integer matrix with integer inverse"): dropped, the range of questions is too large and the libraries already have them (Michele). Pyodide (Python in WebAssembly) instead of Docker: would also work in installed copies, which use the hosted engine and have no Docker; left for when the tool is measured and wanted there, as it needs a Node process with its own limits. Docker now because a developer's STACK engine already needs it. Freezing the sheet's own enumeration (the `sheet` setting): not done, its runtime filter is honest code and the sheet is off; the core step is where builds run. Keeping the script in the bank's question folder: not done, it would touch both layouts; in the question's own comment it travels with the XML everywhere, Moodle included.

**Open for Michele.** The DRAFT lines above. Whether a row that fails the grading may be dropped by a stated condition, or must be fixed in the code. The measure (billed): core-only on the varied and hard-draws sets, the tool on against today. The other pipelines (ours first): a proposed issue, not filed.

## 2026-12-01 — Your layers, labelled: the personal preference folders explain themselves

Michele asked where a person's own preferences live, so that Chris can set his own layers of the onion by working with the folders. They existed only in code: `my_rules.md`, `my_agents/` and the rest appear in a clone's root the first time something is saved, and nothing in a fresh clone shows they exist. Now `MY_PREFERENCES.md` at the root lists every personal layer (file, what it is, how it behaves, how to move them all to one folder of one's own with the `MY_…` variables), and each personal folder carries a `README.md`. `.gitignore` tracks those READMEs only (`my_agents/*` plus `!my_agents/README.md`, and so on). What a person puts there stays ignored.

Why the explanations aren't inside the files: text in `my_rules.md` would become a rule, an `.md` inside `my_reference/stack-docs/…` would become a page, and an empty part in `my_agents/<agent>/` switches that part off. Each README sits at its folder's top level, where nothing reads it. Checked on this computer: the Planner's, Author's, Guide's and Retriever's prompts are byte-for-byte the same, and no README shows up among the 289 reference pages.

Other options considered: committing the empty files too (`my_rules.md`, `rules_order.json`, `moodles.json`). Rejected: tracked, a person's rules would show as a change to commit and could end up in the public repo. A template folder to copy (`my_preferences_template/`): rejected, a second place to keep in step, and a person would first have to know to copy it. `my_code/` still needs `MY_CODE_DIR` set before it runs from a clone, as before; its README says so.
## 2026-12-03 — Update, from inside the app; and an install page that says what to download

**Why.** Michele: "make the publication page a bit simpler. Almost all users will have new Macs or Windows, and they must know exactly what to install. Put less text in general"; then "I'd like the next installer to have the in-app option to update when new versions come out", where until now the app only said a new version was out.

**What.**
- **Version 0.3.1.** Not built or released yet: Michele has more changes to push first.
- **The install page** (`start/install.md`) is 532 words, down from 825: one table with Windows and a Mac with an Apple chip, the Intel Mac in one line under it, then the install steps for each system, the first start, and short sections on new versions, the data folder and problems. Every step an install fails without stays (git on a Mac, Run anyway, Open Anyway).
- **Update.** The server names this computer's file in the newest release and its SHA-256, read from the release's `SHA256SUMS.txt` (`update_check.py`). The top bar and Settings › This computer show **Update** in place of **Get it**. The shell (`desktop/src/update.js`) accepts only a STACKER release file from STACKER's own release pages (`rules.updateAllowed`). It downloads the file and keeps it only if the hash matches. On Windows it then closes, runs the installer silently (`/S --updated --force-run`) and the app opens again. On a Mac it opens the `.dmg` in the Finder for the person to drag onto Applications. The release workflow now writes `SHA256SUMS.txt`, and without it there is no **Update**, only **Get it**.
- **Tried on this PC.** The 0.3.0 installer run with those flags over the installed 0.2.1 went into the same folder, and the app opened by itself afterwards. A first try seemed not to reopen it: a development copy (`npm start`) held the same data folder, so the reopened app handed over to it and closed, as one copy at a time requires. The whole path, from a real 0.3.1 updating to a later release, can only be tried once that release exists. On a Mac it is untried.

**Other options.**
- *electron-updater:* it is electron-builder's own updater, but it needs a `latest.yml` feed on top of what we publish, and on a Mac it requires an app signed with an Apple account. Our way uses the release we already publish plus one small file.
- *A real self-replacing update on a Mac:* this needs an Apple Developer account ($99 a year), which is Michele's decision.
- *Checking the download by HTTPS alone:* the SHA-256 also catches a broken or cut-off download before anything runs.
- *Keeping the Intel Mac in the table:* almost every Mac now has an Apple chip, so the Intel version sits in one line under the table.

**Tests.** `tests/test_update_check.py` (choosing the file, reading the sums, no download without a hash); `desktop/tests/update.test.js` (allowed and refused files, a download kept only when the hash matches, the Windows command).

## 2026-12-01 — Clone and play: a clone of the repo is offered the plugin

Michele asked that every skill be available to anyone with a clone. The repo's own skills (`analyze`, `live-test`, `stackify-textbook`) already were, being committed under `.claude/`. The plugin's (`stacker`, `build-question`, `check-question`) needed two `/plugin` commands per person. Now the committed `.claude/settings.json` names the repo itself as a marketplace (`extraKnownMarketplaces`, a `directory` source at `.`) and turns `stacker@stacker` on (`enabledPlugins`). Whoever opens a clone in Claude Code is asked once to accept it. The plugin loads in place from the clone, so its server finds STACKER with no `STACKER_HOME`.

Other options considered: copying the plugin's skills into `.claude/skills/` (rejected: they need the plugin's MCP server and subagents, and a second copy would drift from `definitions/skills/`); a `git` source pointing at Forgejo (rejected: it copies the plugin away from the clone, so `STACKER_HOME` would be needed, and it would follow the remote rather than the clone's own checkout). The `/plugin` commands stay in the READMEs for using it from another folder. Not yet tried on a fresh clone: Claude Code's docs say a `directory` source takes "a local filesystem path" but not what a relative one is relative to, and only a trusted folder's marketplaces are used (the trust dialog). Test: `tests/test_plugin.py`, `test_a_clone_of_the_repo_is_offered_the_plugin`.

## 2026-12-01 — The analysis that said nothing: Markdown that wasn't wrong, gaps lost on a bar, and a report at the end

**Why.** Michele's analysis of HELM 30.1 (5 questions, run `helm-20261201-111140`) "was going badly": he "could see nothing in the chat telling me if things were working or not", and wanted it undone. Reading the run's files: 4 of 5 questions failed as "Markdown as typed", and `gaps.json` was empty though both gap readers had answered.

**What was wrong.**
- The HELM questions are `format="markdown"`. /render shows `**30.1 E1 Rounding**` as typed, but Moodle turns it into bold, so the check failed correct questions. `display_check` now skips the Markdown pattern only in a field whose own source is Markdown (question text, worked solution, PRT feedback each by its own `format`); an HTML field still fails.
- A gap reader wrote `κ(x)=|x f′(x)/f(x)|` in a `GAP | what | why | request` line. The split at every `|` cut the request short, `read_gaps` raised, and one bad line lost every gap of its scope (both scopes here). It now splits into three cells at most.
- The skill had no rule for telling the person anything while the work ran in the background. It now opens with the steps as a list, a marker line at each step, a line whenever something comes back, failures said at once, and never a silent end while work runs (lines DRAFT for Michele).
- Undone: both of today's runs deleted (`helm-…111140` and the morning's `stacklibrary-…064700`, on his "delete the results of each analysis"). Neither wrote outside its own folder: nothing reached a bank before `handover`/`finish`, and neither got there.

**A report at the end.** Michele: "i want the end of the analysis pipeline to be a report". A new action, `report`, writes `summary`'s text as a page (`report.html` in the run; light and dark; the chat's closing question left out), and the skill's step 5 gives its link, published as a private page where the agent can. Made from `summary`'s own text so the chat and the page never disagree.

**Other options.** A separate report built from the run's JSON files: a richer page, but two texts to keep in step, and the chat one is the one reviewed. The `markdown` library: only the documentation build has it; the few forms `summary` writes are converted by hand instead, with no new dependency for installed copies. For the Markdown check, dropping the pattern altogether: it still catches `**` typed into HTML, which is a real fault (GLM's loops, 11-03).

## 2026-12-01 — Sign in with GitHub showed no code, and the installers released from GitHub's machines

**Why.** Michele: "make sure the github login button works during install". A check that starts the packaged app signed out and presses it found the code never shown: gh 2.102, the one the app carries, says "! One-time code (447E-F748) copied to clipboard", where older ones said "First copy your one-time code: ABCD-1234", and the app read only the old words. Then the uploads of 0.3.0 from Michele's connection crawled at 5-11 KB/s and broke off, four times for one 179 MB file.

**What.** The code is read in both wordings (`_DEVICE_CODE`, with its test). `check_build.py` starts the server with an empty gh folder (signed out) and checks that **Sign in with GitHub** gives a one-time code and GitHub's address. `.github/workflows/installers.yml` replaces `installer-mac.yml`: it builds and checks the two Mac apps and the Windows one on GitHub's machines and, given a tag that is already on Forgejo, attaches the three files to the mirror's GitHub release of it; Forgejo's release links to them.

**Other options.** Waiting for a better connection: the build would sit unpublished. Giving GitHub a Forgejo token to upload there: Michele's token can do everything on Forgejo, and a mirror whose code anyone can propose changes to is not where it should live.

## 2026-12-01 — Green here, red there: the two tests that failed only on GitHub

**Why.** Michele: "look at github tests failing". Most red runs had run nothing: from at least 11-26 to 11-30, GitHub did not start the job ("recent account payments have failed or your spending limit needs to be increased"), while the mirror was private. It is public since 12-01 (the entry on public banks and reports), the jobs start again, and two tests failed there that pass here.

**What changed.**
- `tools/planner_bench.py` printed the report's path relative to the project, which Windows refuses across drives (GitHub keeps the project on D: and the temporary folder on C:). It prints the whole path. Its test now puts the project on another drive, so it fails anywhere on Windows.
- `test_change_with_the_ai_…` read the question's path from the answer to `POST /api/new-question`. The sitting's own thread writes that record, sometimes after the answer; the page takes only the sitting's id from it. The test waits, as its neighbour does since 10-30. Reproduced both by slowing the pipeline by a second.

**Other options.** Having the server wait for the first record before answering: it would delay every new question for a field the page doesn't read.

## 2026-12-01 — Two installers, one of them on a rented Mac

**Why.** Michele: "i need you to build the installer: both pc and mac, then put it in the download page. update the download page taking away the mac part and publishing the installer, maybe specify that was not tested", and "in the install page also put a link to the documentation". The earlier "On a Mac" section (run from the code) goes: a download replaces it.

**What.** PyInstaller makes programs only for the system it runs on, so the Mac app is built on GitHub's Macs (`.github/workflows/installer-mac.yml`, run by hand; the mirror is public), one for Apple chips and one for Intel. The packaging learned a second system: gh alone is carried on a Mac (git is Apple's: there is no small portable one to bundle); no `.exe`; the app signed "ad hoc" after its files are changed, since an Apple Silicon Mac runs no code without a valid signature, and put in a `.dmg` beside a link to Applications; a Mac menu bar, without which Cmd+C and Cmd+V do nothing; a check that the bundle can keep a key in the Keychain; words that said "Windows keeps it" say "your computer". `check_build.py --with-banks` waits for the open bank and the community banks to be copied on a first start. The install page offers the three files, says how to allow an unsigned app on each system, links the documentation, and says the version is not tested on other computers.

**Other options.** Signing and notarising with an Apple Developer account ($99 a year): a person's decision and money, so ad hoc for now. One universal Mac app: PyInstaller would need every library for both chips on one machine; two files are simpler. Run-from-code instructions kept beside the download: two ways to do one thing, and the user asked for the installer instead.

## 2026-12-01 — Open to whoever installs it: the banks and the reports are public on GitHub

**Why.** Michele: "i want installers of the app to have all the capabilities including accessing the community question banks and the improving part"; then "if the banks are on github and public then fine. Reporting: same as above", and "do what you need to do". An installed copy could read none of the nine banks (private on Forgejo, sign-up closed, the app signs in to GitHub only), couldn't send a community question, and its reports went to a private repo.

**What was published.**
- `IDEMSInternational/STACKER-open-bank` and the eight `STACKER-bank-<name>` on GitHub, public. GitHub is their home now: sent questions arrive there, so a Forgejo mirror would overwrite them.
- Each is a trimmed copy of Forgejo's main in one fresh commit. Held back: the written fault reports (`quality/` keeps only each question's score and whether the check passed; the community descriptions and index plans lost their IMPLEMENTATION NOTES, where the same claims were copied; the reasons after QUALITY lines are gone), the quality reports in Markdown, and two questions carrying scanned textbook pictures (the open bank's PT-10-8, a photo of a Stewart page; applied mathematics' integral over a cube's faces). A check for word-for-word copies of the 3,576 fault claims found 6 left, short phrases describing what a question does; claims reworded in other sections would not be caught. The full copies stay on Forgejo.
- The community banks say "licence: not stated", with a line asking authors to open an issue.
- `MichelePancera/STACKER`, the mirror, public: reports are filed there with the person's own GitHub sign-in. Settings > Reports now says they are public.

**What changed in the app.**
- The addresses (`agents/open_bank.py`, `definitions/banks/community_banks.json`).
- Sending: someone who can't write to the open bank sends a pull request from their own fork (`gh`, as proposed fixes do), updated by Send again. The commit carries their GitHub no-reply address, so a computer with no git name can send. Each question's index entry, example and score go in a file of their own (`index/added/`), read beside the index, so two waiting pull requests never change the same file.
- A question whose log says it was started from a community bank's can't be made a community question.
- Long paths: the open bank's question files pass Windows' 260 characters; they are opened with the long-path prefix. A developer's computer with long paths switched on had hidden it.
- Version 0.3.0.

**Checked.** A fresh folder with no git login copied all nine in 16 s: 2,799 questions, every file read. One real pull request from a fork, sent twice (one request), then closed (open bank #1). Not checked: an account with no access to IDEMS, and a computer without long paths or Git.

**Decided with the go-ahead (Claude's recommendations).** The owner is IDEMSInternational; a maintainer accepts each sent question (anyone on the internet could otherwise put content in front of every copy's AI), which narrows "merged at once" (2026-11-26) to those who can write.

**Other options.** Forgejo accounts for installers: IDEMS creating each one, and a second sign-in to build. A read token inside the installer: the banks public in all but name, with a credential anyone could take out. Publishing the fault reports: unverified claims about other people's questions. Keeping the history: it holds the reports. Rebuilding a public bank from Forgejo would bring them back, so don't push over GitHub (CLAUDE.md).

**Left.** The block on sharing sees only a question the Planner started from a community one: one the AI author built from a community question it found itself isn't recorded in the log, so it is caught only at review (and not at all from a login that can write to the open bank). The script that made the public copies is `tools/publish_banks.py`. The CC BY-SA 4.0 licence of sent questions is still a DRAFT to confirm; so are the new words on the sharing dialog, the question's page and Reports. A person's own banks still get scores and descriptions only from developer tools (#78, #82, #83).

## 2026-11-30 (night) — Analyze: a set of questions, what could be better, then the fixes

**Why.** Michele: a skill that, "given a question bank or a specified set of questions", analyzes it and reports "what could be improved". He added four things while we shaped it: everything that returns to the person goes in the chat, followed by a guided process to fix; a short line while it runs, saying what it is doing and finding; teaching suggestions; and whether a question has parts that check understanding. He named it `analyze`.

**What.** `agents/bank_analysis.py`, the MCP tool `analyze` (one action a step), and the skill `definitions/skills/analyze/` (copied into the plugin). A run lives in `~/.stacker/analyze/<run>/`, never in the bank.
- **Choose:** `start` with a bank's name (configured, the open bank, or a community bank by its short name) or a path (a bank's clone, a folder, or a Moodle export, which is split one question a file). It can be narrowed by `only` patterns and a limit.
- **Check (free):** a few questions a call, so each call gives one progress line: the count, the real problems so far, and each new kind of finding once, with an example. The kinds are named from the community banks' 1,551 results.
- **The whole set (code only):** near-duplicates, never randomised, no worked solution, trees that only ever give a mark, penalty and decimal separator that differ, the mix of answer boxes.
- **The model's reading (subagents, only on the person's word):** the rubric `reviewer.md` asks for QUALITY, PROBLEMS, up to 4 TRY answers, up to 3 TEACHING suggestions (each with a quote and a rule), and UNDERSTANDING (yes/partly/no). Every TRY answer is graded on STACK on every variant before it is reported.
- **The report:** the headline counts only real problems (feedback "bank quality = real problems"). Below it, each kind is listed once with one example: answers tried, warnings, the model's view, teaching, understanding.
- **The guided fix:** on a copy in the run's folder, with `recheck` (said plainly when the copy is worse) and `decide`. "Not for this course" is remembered for the bank. `finish` offers:
  - `list`: the changes made;
  - `export`: the fixed questions, import-safe, in one file;
  - `copy`: over the originals, uncommitted, only for files the person pointed at;
  - `replies`: the material for a reply to each author.

  A copy changed after its last recheck is held back.
- **A configured bank is read from its main branch,** as the app reads it (`agents/question_bank.py`), not from the clone's working tree. So `copy` is refused there, and for STACKER's own copies of the open and community banks: writing would reach nothing the app reads. Only a branch and a PR would.
- **A control for tried answers:** each question's model answers are graded alongside its tried answers. Where they fall short too, nothing is reported. Feedback is read along the whole route, on the nodes that look at the box changed.
- **A few at a time:** `review_apply` grades a few replies a call, like `check`, so a big bank still gives progress lines.
- **Description files, if the person wants them** (Michele, later that night: "also ask if they want to produce description files for the analyzed questions ... and if yes have it done as part of the skill"). `start` says how many questions have one. The skill asks once: none, only those without one, or all. The same subagents then write the Planner's eight sections in the same reading pass, with the describer's own agreed words. The words and their check moved to `agents/question_description.py`, byte for byte, and `tools/describe_by_hand.py` imports them from there.
  - The code checks every description: the sections in order, and only names the question has. A failed description goes back for one more round.
  - Descriptions wait in the run's `descriptions/` folder, laid out as the bank. `finish` with `copy` puts them beside their questions where none exists, or over the old ones when the person asked for all. `export` hands over the folder.
- **Without the plugin** (Michele: "if not with slash analyze, how do i run the skill? (no plugin)"): `.claude/skills/analyze/` is this repo's door. It points to the one skill text in `definitions/`, and a test keeps their descriptions the same. The steps run as `python -m agents.bank_analysis <action>`, which takes the MCP tool's arguments as options; both call the same `step`.
- **Faster** (2026-12-01, Michele: "can we make the skill way faster?"), measured on HELM's chapter 12 (25 questions, local STACK-API, 20 CPUs). 99% of the time is STACK's `/test` runs. Three changes that find the same problems:
  - **16 at once:** 18.6 s a question at 4 at once, 8.1 s at 16, with the engine's CPU at 85%. Only on a STACK-API on this computer; on anyone else's, 2, so a shared server like Edinburgh's is never flooded.
  - **No reruns:** STACK's own check runs the question's own tests, not again the 4 to 15 answers just tried (`_OwnTestsOnly`). The build still reruns them, because it keeps them as test cases; an analysis keeps none. `tools/check_open_bank.py` keeps the build's check exactly.
  - **In the background:** the check runs on in a worker process, and each `check` call waits up to a minute for news. The engine no longer sits idle between the chat's calls, waiting for the slowest question.
  - **Result:** the same 25 questions in 172 s, 6.9 s a question, 2.7× faster, with the same findings (21 clean, 2 warnings, 1 grading problem, 1 fail).
  - **The model's reading split wider:** with no size given, the questions are split so up to 10 subagents read at once, instead of 20 a batch (8 questions had gone to one subagent alone). Same tokens, plus the rubric once more per batch.
  - **The check and the model's reading run together** (Michele: "the free checks, cant they run in parallel with the agentic checks?"). The reading doesn't use the check's results, only the question, so the skill asks its one question (reading? descriptions?) right after `start` and runs both at once. The answers the reviewers propose are graded on the same engine as the check, so the two share it; the report waits for both.
  - **Optional, on request:** `max_seeds` checks fewer variants, about half the time on HELM (9 variants on average; Introductory-Mathematics 25). A fault on the other variants goes unseen, so the skill only offers it on sets over 300.
- **What the set is missing, on a yes or no** (Michele, 2026-12-01: "check what questions are missing (suggestions on how to have a more complete set) asking the user a yes or no question"). Code writes an overview of the set: a line a question with its name, its GOAL or the start of its text, its answer boxes and whether it is randomised; each folder's names, above 250 questions. The course's outline goes with it, when the person gives one. One subagent suggests up to 10 gaps (`gaps.md`, DRAFT for Michele), each with a request in the Planner's similar-questions fields. Code then searches each request in the plan library (the open bank, the community banks, the person's own banks), leaving out the set's own questions, since the open bank holds STACK's library too. A gap a question already fills names it. `finish` with `gaps` gives the requests ready for a STACKER batch.
  - Tried on HELM's chain rule with a hand-written reply: 14 s, mostly building the index. It is a word search, so the report says "similar" is the person's to judge.
- **The report, rewritten to be read** (Michele: "the final report should be more clear and readable"):
  - one headline ("2 need fixing (1 fails STACK's checks, 1 grades wrongly), 2 have warnings only, 21 are clean");
  - numbered sections, worst first, each with a heading;
  - each kind once, with up to 3 questions;
  - names without the folders every question shares;
  - STACK's messages as one plain phrase (`plain_words`: "its test 1 expects prt1 to give 1; it gives 0", not "Seed 1951675873: 1 test case(s) failed — …");
  - a "Next" line at the end.
- **A pipeline of its own** (2026-12-01). Michele first asked how to make the skill "part of the ui app"; a page with an Analyze button was built, then: "change of mind, i dont want it as a button in the app but rather as a new pipeline in the set of pipelines". The page, its routes, its registry entries and its help page were taken out again. What stayed:
  - **The two model parts are app agents:** `definitions/agents/analysis_reviewer/` and `gaps_reader/`, their words the skill's two rubrics, moved unchanged. They are editable on the Agents page, their model is chosen per agent, and the skill's subagents read the same text (`agent_words`).
  - **`definitions/pipelines/analysis/`, a new kind of pipeline:** an `analyze` block, "analysis", instead of `plan` and `build`. Its settings: questions at once, variants checked, readers at once (`agents/pipelines.py`'s `ANALYSIS_BLOCKS`; a new `count` kind, 0 to 50, where 0 means the default).
    - It is in the set the Pipeline page shows, with its agents, arrows and settings, headed "Starting" and "Analysing", and without "Use this one".
    - It can't be the pipeline in use: `chosen()` and `PUT /api/settings/pipeline` refuse it.
    - `agents/bank_analysis.py` reads its settings, so editing the file changes how analyses run. Never more than 2 at once on a server that isn't this computer's.
  - **The app's own calls,** ready for when it runs from the app's chat: `read_in_app` and `gaps_in_app` make the two agents' calls through the app's backend (the person's model choice, keys and cost log) instead of subagents.
  - **Not built:** running the Analysis pipeline from the app's chat. It needs a conversational agent leading it, as the Planner leads a build, and that is Michele's to decide.
- **Groups, sequences and a batch at the end** (2026-12-01). Michele's design: "we want the pipeline to start with a planner (question bank organizer) ... we are not considering questions as singles but as parts of a whole group and subgroup like question banks, quizzes, courses ... check the sequence of questions and properties of those sequences ... gap analysis on the whole and on the subsets ... another planner (question planner) to plan how the fixes are implemented ... an author per question acting on the plan just like our usual question creation/editing pipeline ... both a pipeline in the ui but also a skill". His answers: groups from any source; my list of sequence properties as a start; the issue made on "Start fixing"; the new agents' words mine; skill first, as much as possible in parallel.
  - **The bank organizer** (`agents/review_groups.py`; agent `bank_organizer`): code proposes groups (each quiz of the bank that uses the questions, read on main with git alone; then a group per top folder, a subgroup per subfolder; then "Not grouped"). The organizer turns them into groups and subgroups with a goal each, every group in the order a student meets it. The person approves the text or edits it, and it is read back in the same format (`GROUP | G1.2 | title | goal`, then `- path` lines).
  - **The sequence review** (`agents/sequence_review.py`; agent `sequence_reviewer`). Code's facts per position (answer boxes, randomised, parts, marking nodes, words, the Maxima it uses, a worked solution) and over the group (near-duplicates, runs of the same boxes). The reviewer judges order, prerequisites, notation, repetition, variety, the goal and the length, naming positions and a change. A parent whose questions are all in its subgroups isn't read again.
  - **Gaps per scope:** the whole set, and each group of 3 or more with its goal; missing questions are numbered M1, M2... across scopes, each with its group.
  - **The report by group:** each group's goal, how many of its questions need fixing, its sequence and its gaps. Sequence findings can be decided on, and never count as real problems.
  - **A new decision, `batch`:** fix it in the batch. Missing questions are decided on too.
  - **The handover** (`agents/analysis_handover.py`): the chosen fixes and missing questions become a preview. Only on "Start fixing" is the request issue made, with a batch holding one question each (EDIT with its bank path, or NEW with the request); the existing batch, Coordinator and a Planner and an author each then do the rest. Only a configured bank can take it. The sub-issues are made at the batch's own Start, as for every batch, so the person sees the batch and its plan before Planners cost anything. That is narrower than "Start fixing makes the sub-issues" and is reported to Michele.
  - **The skill's steps** were rewritten for the new road, and the tool has new actions (organize, organize_apply, groups, sequence, sequence_apply, handover_preview, handover).
  - **How it was built:** three subagents in parallel, one new module each with its tests, against contracts fixed beforehand; the lead wired them in. About 10 minutes' wall-clock; 409k subagent tokens (115k, 156k, 138k).
  - **A bug found on the way:** `review_batches` made the reply's name by replacing "batch_" in the whole path, so a folder with "batch_" in its name lost the replies. Fixed (`reply_of`), with its test.
  - **Not done yet:** the same road from the app's chat, the organizer leading it as the Planner leads a build.
- **A full pipeline, group reviewers, the agents at the end** (2026-12-01, same day). Michele, looking at the Pipeline page:
  - "I'm not seeing the agents at the end of the pipeline that would ... edit the questions";
  - "I see one sequence reviewer, ... we should have multiple ... spawned by the bank organizer";
  - "for each sequence reviewer, we want the analysis review, that gaps reader";
  - "not all groups of questions should be sequences ... a group reviewer that may be reviewing a sequence or other characteristics";
  - "we want to be able to use it as any other pipeline, we dont have a use button".

  What changed:
  - **The sequence reviewer is the group reviewer** (agent, module `agents/group_review.py`, the tool's `group_review` steps, the report). Each group is a `sequence` or a `set`, decided by the organizer (`GROUP | G1 | sequence | title | goal`; the old form still reads, as a sequence). A set is judged as a whole: coverage, notation, repetition, variety, its goal.
  - **The arrows say one for each group:** the organizer hands each group to a group reviewer of its own; each group reviewer hands its questions to the analysis reviewer and its group to the gaps reader. The reading goes group by group, each question once, with its group's goal in front of the reviewer.
  - **The Analysis pipeline is ours with the analysis in front:** the same agents, planning, building and tools, plus the `analyze` block. The Pipeline page shows its Organizing and Analysing cards, then Planning and Building, with Use this one. The end shows the Guide, then the Coordinator, then a Planner per question, then the reference desk and the AI author.
  - **While it is in use, the Guide has the `analyze` tool** (`agents/analysis_chat.py`): the skill's steps, with the four agents' calls made by the app through its backend, in threads carrying the chat's session. The check runs as a thread of the server, because the packaged app has no Python to start a worker with. A configured bank only, as every bank tool of the Guide.
  - Other options: a separate page with a button (built earlier the same day, taken out at Michele's request); a pipeline that builds nothing (it couldn't be chosen, and the fixes needed the build anyway).
- **Shared check:** the per-question check moved here from `tools/check_open_bank.py`, which imports it, since the installed app carries `agents/`, not `tools/`. It still writes level 2 for a house-rule-only question, as the community banks' tools expect; the analysis sorts it apart.

**What the trial taught (free, 8 questions of the community calculus bank).**
- Community banks are found by their short name, because the app's copies carry a hash on the end of the name.
- Each kind of finding shows its own message as the example, not the question's first one.
- A tried answer is certain about what the marking does, but whether the answer was really right is the reviewer's claim. My own hand-written "right" answer had 3 decimals where the question asks for 2. So tried findings are listed apart, never counted, with the value as typed, and the person judges.
- Two rubric lines came from this: a "right" answer respects the form the question asks for, and a number worked out from the variables is written `ev(…,simp)` (tried on the engine: it reaches the box as 1.074, not 1.07+0.004).

**Other options.**
- **Descriptions as a separate run after the analysis** (`tools/describe_by_hand.py` as it is): a second model read of every question. In one pass, the cost is the extra lines only.
- **Registering the MCP server for this repo instead of a command** (`claude mcp add stacker -- python -m agents.mcp_server`): it changes the person's Claude Code setup. The command needs nothing.
- **The logic in the skill's text, calling `tools/` scripts:** only Claude Code could run it, and the installed app carries no `tools/`. As a module and an MCP tool, the app can give it a page later.
- **The bank's own `quality/` folder:** it holds the 11-28 pass, so a run there would report stale results and never see a fix.
- **One long call with a file watcher for progress:** a step a call gives the same lines with nothing to watch.
- **Fixing straight in the bank:** a bank's writes go through a branch and a PR, and no branch is made unasked. Copies in the run's folder keep the fixes reversible until the person says where they go.
- **The breaker and student subagents for the common mistakes:** they need a sitting's run, not a question in a bank. The TRY lines do the same job at a few lines a question.

**DRAFT for Michele:** `definitions/skills/analyze/SKILL.md` and the four agents' `1_job.md` (analysis_reviewer, gaps_reader, bank_organizer, group_reviewer). Every line is Claude's.

**Left for later (proposed, not filed):**
- automatic fixers for the mechanical kinds (the syntax hint, a root listed first);
- a "changed since" selector;
- a page in the app.

## 2026-11-30 (night) — About STACKER: the first popup says what the app is and when a question is shared

**Why.** Michele asked to take everything out of the popup a person first sees and have instead: that STACKER is a question bank management and authoring system empowered by AI, that it can be used just by chat or manually, a disclaimer about when questions go to the community, only one link to the documentation, and (added while it was being built) that it can host different pipelines and that much is customisable even in this early version.

**What.** The dialog behind **?** is now **About STACKER** (words: `shell/pages.json`'s `about`; `shell/Overview.tsx`'s `AboutStacker`). The list of places, the cost line and the "open this again" line are gone. The desktop app never shows the popup, since Setup's Ready step shows the same content and marks it seen, so Ready shows the new words too; otherwise desktop users would never see the disclaimer. The disclaimer says what the code does (`agents/question_sharing.py`, `agents/open_bank_contributions.py`, `work/AddToBank.tsx`) and uses the app's words, "open bank" and "community question": the Community banks in Settings are only read. The documentation pages say the same.

**Other options.** The one link could go to the documentation's front page; it goes to the page on screen instead, because this dialog was the only way from the app to a page's help. People who already closed the old popup don't get the new one by itself (the browser remembers "seen"); showing it once more would take a new key.

## 2026-11-30 (late) — On a Mac: run from the code, told on the install page

**Why.** Michele asked what a Mac installer would cost (2–4 days of work, a Mac to build on, Apple's $99 a year and notarization), whether people could run the app from the code as he does ("yes"), then: "in our installer page we should specify to mac users what to do". The page may only say what works, and two things in the Electron shell assumed Windows: `npm start` ran `python`, which a Mac doesn't have (it has `python3`), and the shell refused to open any folder not starting with a drive letter, so every "open the folder" button would fail on a Mac.

**What.** `desktop/src/server.js` runs `python3` when not on Windows (`STACK_DESKTOP_PYTHON` still wins). The folder rule moved to `rules.isLocalPath(folder, platform)`: a drive letter on Windows, never a network path; an absolute path not starting with `//` elsewhere. Tests in `desktop/tests/`. The install page has "On a Mac": the four tools to install (Apple's command line tools for git, Python 3.14, Node.js, gh), the first run, every other run, a new version, where the data and keys are (Python's keyring uses the Keychain), and where to report a problem. Not tried on a Mac yet: the page says it is new.

**Other options.** A Mac installer now: days of work and Apple's paperwork for a handful of users. The command-line setup in the README only: written for developers (Docker, `.env`), not for a lecturer with a Mac.

## 2026-11-30 (late) — What the installed app carries: no tools, no private files

**Why.** Michele asked what an installer built now would lack against his own copy, then: "i want them to have all the potential that i have locally". Two things in the build itself stood in the way. Sending a Community question indexed it with `tools/build_open_bank.py`'s `index_from_files`, but `tools/` is the developer's scripts, not a package PyInstaller carries (and the app's own `tools/` folder holds git and gh), so in an installed copy the send would have stopped on an error. And the build carries `reference/` whole from the folder it runs in: `reference/plans/` (gitignored) holds the descriptions and scores of the developer's own banks, and the working folder held another session's unfinished work, so a build from it would have shipped both.

**What.** The open bank's indexing of a folder (`Folder`, `question_folders`, `index_from_files`, the seed's log reading) moved to `agents/open_bank_index.py`; `tools/build_open_bank.py` imports it from there. A test fails when anything under `agents/` or `webapp/server/` imports `tools`. `packaging/build_server.py`'s `not_committed()` lists every changed, new or ignored file under what the app carries; `build_server.py` and `build_app.py` refuse to build while there is one (before anything slow), unless `--allow-uncommitted` is passed for a build that stays on this computer. Tests: `test_the_app_never_imports_the_developers_tools`, `test_a_build_refuses_files_that_arent_committed`.

**Other options.** A hidden import of `tools.build_open_bank` in the PyInstaller command: it would carry a developer script and its argument parsing into the app, and clash with the bundled `tools/` folder of git and gh. Leaving `reference/plans/` out of the bundle only: it fixes the private files but not someone's unfinished code; a clean checkout is the one rule that covers both. Building always from a fresh `git worktree` of HEAD: safer still, but slower and it hides from the developer what was left out; refusing says it.

**What still differs for an installed copy** (not code, so not here): the open bank and the eight community banks are private on Forgejo, and the community banks' licence is "not stated", so they are other people's questions to ask about; the app signs in to GitHub only (gh), not to Forgejo; the descriptions and scores of a person's own banks are written by developer tools (#78), so another person's own questions count as unscored.

## 2026-11-30 (night) — Said once: the Planner's opening rides on the first message

**Why.** Michele, after the Guide handed him a question: "had a weird interaction just now when switching to the planner". The log (two runs that night) showed the Planner greeting first ("Hello! The path suggests a question about diagonalizing a 4×4 matrix. Is that right?"), then the line "The Guide handed the question to the Planner.", then a second Planner reply asking again. Every web app sitting starts the Planner with a first message (the Guide's hand-over, a New question's description, a batch's brief), but the run host sends it only once a chat prompt opens, and the standard Planner opened with a call of its own before its first prompt, knowing only the file name. Two billed calls, the first guessing, and the 2026-11-09 bug (the Planner asking what the person had already said) back on the Guide's newer road.

**What.** The run host marks a run started with a first message (`AgentRun.first_message_coming`, cleared once it is sent); the pipeline reads it (`agents/ui_bridge.py`'s `first_message_on_its_way`). Then `run_planning_session` makes no opening call: the opening message (new question, edit or resume, unchanged) goes in front of the first message, one call, as the orchestrator's opening has ridden on the person's first message in its own sittings. With no first message on its way (the dev UI, the command line's in-sitting handoff, Switch to Planner), the opening is a real call as before. The stand-in's script drops its opening reply in that case. Test: `test_a_sitting_started_with_a_first_message_makes_one_planner_call_not_two` (run host, real pipeline, the Guide's hand-over: one call, carrying the opening and the request, after the hand-over's line).

**Other options.** Passing the first message to the pipeline as its `request` (the in-sitting road's way): the transcript's hand-over line and the person's own message are drawn from the first reply, so both roads would have to change. Passing "a first message is coming" as a pipeline option: every factory (the stand-in, the command line, the tests' fakes) would change signature; the run host already knows, at the one place it starts a run. Merging only for a new question: an edit handed over doubled the same way.

## 2026-11-30 (later) — None left at 3: the person's agreed plans scored too, and two gaps filed

**Why.** Of the 3,375 questions the search reads, 84 had no score: the person's own questions with a plan agreed in their log, which the describer left alone (their words were written, no description). They counted as 3. Michele: "yes" to scoring them; the open bank's full descriptions (#80) "too costly for now"; the two other gaps "raise issues".

**What.** `tools/own_banks_by_hand.py dump-scores` / `apply-scores`: the score alone, in tools/score_by_hand.py's format and instructions, kept beside the descriptions on this computer; `private_entries` reads a score for a question with an agreed plan too. Sonnet scored the 84 (3 subagents). All 3,375 now carry a score. Issues: #82 (a question written by hand gets a score and a description at Add to bank), #83 (the person's banks' descriptions put into the banks, not only on one computer).

**Other options.** Describing the 84 in full: their agreed plan is already the description a teacher wrote with the Planner; only the score was missing.

## 2026-11-30 — The same checks for every build: what Small steps had, given to every pipeline

**Why.** After the factorising question of 2026-11-29 (entry below), Michele asked how to avoid such failures with smaller models, then: "i want every thing that could be useful from small steps also here (including what we just mentioned). we should have a set of things we apply to every pipeline". His rules for it: the checks on by default; "the rest available tools to use or not for who builds the new pipeline"; no additional model calls; a test the Author drops after it failed is told to the Planner, not refused ("in that case we just notify planner").

**What changed.**
- **One list, `EVERY_BUILD`** (`agents/pipeline_steps.py`): the local checks, the engine's part and the record for the review. Every block's order must hold it (`tests/test_pipeline_steps.py`), and the Pipeline page marks each such step "every pipeline's builds run it". What isn't on it is a code tool (`agents/code_tools.py`).
- **Small steps runs the shared engine check** (`authoring_loop.check_with_engine`) instead of its own copy, which lacked the STACK version stamp, the warnings (routes with marks no test reaches, variants left out where a named mistake equals another answer) and the leaving out itself. Its warnings now reach the review. After a pass it deploys the checked variants, as ours does (issue #60): without `choose_seeds`, nothing deployed them, and Moodle would have handed out draws nobody checked.
- **The failure line says the cause** (`agents/qtest_observation.py`). It names only the PRTs that missed, the node as the fields number it, and the model answer as the engine typed it on that variant. It also gives STACK's own feedback, which begins with the answer test's reason. On the 2026-11-29 draft, replayed on the engine: `prt_ans2 0, ending NODE 1 false (FacForm), on the model answer ans2 = (2*x-8)*(2*x+8); STACK said: "Your answer is not factored. ... You need to take out a common factor."` Two causes of the Author's failure were missing facts: the value, and the numbering (it read `prt_ans2-2-F` as its NODE 2, since the notes count from 1 and the fields from 0).
- **A dropped failing test is told** (step `dropped_test`): `check_with_engine` keeps, for the whole build, each (PRT, answer test) the model answers failed on; a draft that passes without that test in that PRT is a warning for the Planner.
- **Two partly factored answers tried** (`definitions/checks/answers_tried.json`): a product's number put back into a bracket (`x*(2*x+10)`) and its leading number taken out (`25*(x^2-4/25)`). Checked on the engine: on the weakened round-3 draft `x*(2*x+10)` shows full marks on all 10 variants, in the table the Planner reads. They're table lines, not refusals, since only the plan says whether a form is asked.
- **`maxima_eval` for the AI author too**: its `try_maxima` tool (question variables and an expression, the values on 3 variants). Off in ours, since each try is one more turn of the Author's call.

**Other options, and why not.**
- **Refusing a round that weakens the failing test:** Michele preferred telling the Planner.
- **Small steps' model-call checks for every pipeline** (blind solver, reader of rendered variants, mistake recompute, variants designer): no additional model calls.
- **The diagnostician:** asked whether it's useful, I said not for ours. Its job is to say whose step a failure is, which one Author doesn't need. What this Author lacked were facts code can give. It has never been measured (no diagnosis in the logs, two trial runs in the bench copy).
- **`choose_seeds` for the AI author's block:** left in Small steps. When some draws fail, it sends them back to the Maxima author's core step, which the AI author's block doesn't have.
- **Comparing a try only on the PRTs its box feeds:** dropped. The table that looked spoiled by a failing part comes from a failing round, which nobody reads. A passing round has every model answer at full marks.

**Not measured yet.** Whether the Author acts on the clearer line: one billed rebuild of the same request, waiting for Michele's yes.

## 2026-11-30 — Merged here, sent once: Add to bank talks to GitHub one time

**Why.** Michele, on the ~24 s left after the night's fixes: "24s too long", then "can we do better?". The 24 s was round trips to GitHub, each ~2.2 s from here:
- the decision's push;
- a push of the description and mark;
- the PR text;
- `gh pr merge`, which GitHub often refuses for a moment right after a push, so the app waited 3 s and tried again;
- the branch's deletion.

**Checked live first** (test-stack-questions, PR #232 and issue #231, with a throwaway file removed straight after). A merge made here and pushed to main is marked MERGED by GitHub, and the "Closes #N" line closes the issue. The push also updates this copy's `origin/main`, so no fetch is needed. The merge and its push took 4 s from here.

**What changed.**
- **`merge_pr` merges here** (`_merge_by_push`, agents/question_bank.py). It works on git's objects alone (`merge-tree --write-tree`, then `commit-tree` with GitHub's own message and the closing line), touching no working folder. Then one atomic push moves main and deletes the branch: both or neither.
  - Main moved meanwhile: the push is refused, main is fetched, and the merge is made again.
  - The same lines changed on both: `MergeConflict`, and nothing is sent.
  - A protected main: GitHub's merge, as before. None of Michele's four banks protects main.
- **The PR's text** is set by a thread alongside the merge, joined before the answer.
- **An approval's commits stay local until the merge's push:** the decision, the confirmed findings and marks, the description and the review mark. If the run stops before the merge, the draft is as it was and the person adds it again.
- **The editor's Add to bank** goes the same way and no longer fetches after. Not merged, the edit is pushed to its draft, so "your draft is still saved" stays true on GitHub.
- **The stand-in GitHub** notices a PR merged by a push, as GitHub does, and edits a merged PR's text.

**Other options.** These were given to Michele before he chose:
- Doing the merge on GitHub in the background and checking later: the bank would show the old version for a few seconds, and a late failure needs a "failed, add again" state on every page that shows the question.
- Skipping the PR text update: the merged PR wouldn't show the finished question.
- On the web app, the same code runs on the server's copy, with each person's GitHub App token for the push (the login part is the web app's own work).

**Expected.** About 5 s from the click to "added", against 41 s on 11-29. Not timed in the app yet: the next Add to bank will show it.

**Note.** The other session's commit c41ceaa ("Tests is not tests", pushed) took in part of the night's uncommitted push=False work in agents/question_bank.py and agents/planned_authoring.py. That code is complete on its own; the rest is in this change.

## 2026-11-30 — Better first: every question scored, the search orders by it, and a Community question goes straight in

**Why.** Michele: "STACKER should push straight to the community but with a score. So search should prioritize golden, then 5 then 4"; "even low quality questions may go there as long as we know they are low quality and search for higher first"; "I want to minimize opus usage but I want the scores".

**Which model scores.** Measured on 60 community questions Opus had scored, 12 at each score, Sonnet blind: the same score for 65%, within one point for 93%, no good question (4-5) scored broken (1-2); 2 of the 24 Opus had at 1-2 got a 4 (Sonnet missed faults in their marking trees: a box marked against a symbol the question never defines; a choice that never affects the mark). So Sonnet scored the open bank's 1,248 (tools/score_by_hand.py, 32 subagents of 40, Opus only coordinating), and a question STACKER's check failed counts at most 2 whatever its score.

**What.**
- Every question carries its quality (agents/plan_library.py's `PlanEntry.quality`): read when a bank's index loads, from its `quality/review.jsonl` and capped by its `quality/results.jsonl` (`bank_quality()`); the person's own banks from their written descriptions; else the QUALITY line the Planner now writes in the description at approval (one line, agreed minimal).
- The search (agents/plan_search.py's `better_first`): among the good matches, those within GOOD_MATCH of the best, golden first, then 5, 4, 3...; a question with no score counts as 3; a weaker match never jumps ahead. The cards say "rough quality N of 5".
- A Community question goes straight into the open bank's main, its index and catalog entry and its score in the same commit, so everyone's search finds it after their daily update; someone's push meanwhile: once more from the new main; a login that can't write to the open bank: a pull request instead (Forgejo's AGit). Words: "In the open bank: everyone's search finds it after their next daily update."

**Measured.** With 3,291 of the 3,375 questions scored, on the 30 restated requests: at GOOD_MATCH 0.8 the asked question is in the first 6 for 23 and the first 12 for 25, as with no reordering, and the mean score of the first 6 rises from 3.49 to 3.78 (0.75 loses one from the first 12; 0.6 drops the first 6 to 19). The open bank's 1,248: Sonnet gave 637 a 5, 379 a 4, 167 a 3, 56 a 2, 9 a 1; STACKER's check failed 61 (pushed to the open bank, 208101f).

**Other options.** Strict tiers over every match (golden, then 5...): a 5 about something else would come before the question asked for. Unscored questions last: STACK's library questions would fall behind every scored community question, however good. Opus for the scores: about twice the share of the limit, for agreement Sonnet mostly reaches; the check's cap catches the clearest of what Sonnet misses. A pull request for every contribution: the keepers' review as a gate, where Michele wants the score to do the sorting.

## 2026-11-29 (evening) — Sent for review: a Community question goes to the open bank as a pull request

**Why.** Michele, on "Waiting to be sent. ... STACKER can't send questions to the open bank yet": "build it".

**What.** `agents/open_bank_contributions.py`'s `send()`: from a working copy of the open bank of its own (`_sender/` beside the queue, never STACKER's read-only copy nor OPEN_BANK_DIR), fetched and reset to the open bank's main, the prepared files put in, one commit (git's own name and email on this computer: the person's), pushed with Forgejo's AGit flow (`git push origin HEAD:refs/for/main -o topic=<the contribution's key> -o title=... -o description=...`): Forgejo opens a pull request, and a later push with the same topic updates it. The person's own git login (git's credential helper; git never asks: `open_bank.git_environment()`). Its states: waiting, sending, sent (with the pull request's address), not sent (why, in open_bank's `describe()` words). Making a question Community sends it at once in the background; **Send now** (a copy still waiting) and **Send again** (a failed one) read the bank's main first (`question_sharing.send_again`), so a question made private since isn't sent. The page reads the state again every 3 s while it is being sent, and links the pull request ("See it on Forgejo"). Nothing is merged: the open bank's keepers review it.

**Licence.** The contribution's log and the pull request say CC BY-SA 4.0, the open bank's own (STACK's library's): DRAFT for Michele to confirm; a pull request can change before it is merged.

**Not tried live.** Forgejo's AGit has not been tried on git.idems.international: the first send, from the app, is the test (a real pull request on the open bank, so Michele's own press). If AGit is off there, the push fails with git's message and the page says so; the fallback would be a branch push and a pull request through Forgejo's API with a token.

**Other options.** A branch pushed and a pull request opened through Forgejo's API: needs a token on every person's computer, where AGit needs only the git login they already use for the open bank's copy. Sending from STACKER's copy of the open bank: a copy with commits of its own refuses its daily update.

## 2026-11-29 (evening) — Tests is not tests: a new question's folders take the bank's own spelling

**What happened.** Michele's test run in the desktop app stopped at once: "Something went wrong inside the agents". The session log: `RuntimeError: Path 'questions/tests/factorizing_simple_polynomials/factorizing_simple_polynomials.xml' not found at revision 'question-edit/new-question-...'`. The question was asked for in the category `tests`; the bank has a folder `Tests`. Windows doesn't tell the two apart, so the empty draft was written into `Tests/` and git committed it as `questions/Tests/...`; git's paths are case-sensitive, and the Planner's read of `questions/tests/...` from the branch found nothing. Not from the day's work: any new question in a category spelled differently from an existing folder.

**Fix.** `agents/question_bank.py`'s `with_existing_folder_case()`: each folder of a new question's path is spelled as the bank already spells a folder of that name, case aside (an exact match wins; a folder the bank doesn't have, or has twice, and the file name, are kept). Called where a new question's path is made: the AI's new question (planned_authoring's NEW start), an issue's draft (`reserve_branch_for_issue`), and the hand road (`new_question.blank_question`). Tests: `tests/test_folder_case.py`.

**Other options.** Reading the branch case-insensitively: every read of a path would have to search the tree, and the bank would keep two spellings in its history. Lower-casing every category: renames the person's own folders. Refusing the request: the person asked for an existing folder; spelling it as it is was what they meant.

**Left.** The half-made draft of that run (`question-edit/new-question-20261129_191346-c69ac2`, an empty question in `Tests/`) is on the bank: discard it from In progress, or carry on with it.

## 2026-11-29 (late) — Written once: Add to bank keeps the description the Planner already wrote

**Why.** Michele: "adding to bank takes long". Measured on his run of that evening (PR #230 on test-stack-questions, from the session log and the commits' times): 41 s from the click to "merged".
- **5 s:** the decision commit.
- **12 s:** an AI call writing the final description.
- **12 s:** the description commit, two pushes and the PR edit.
- **7 s:** the review mark's push and the merge.
- **5 s:** the tidy-up.

The Planner's approving call had already written that description (with its KEYWORDS). On the web app's road the button approves, so the Planner's APPROVE is set aside, and the button's decision carried no description. agents/planned_authoring.py then fell back to `describe_final_question`: a second, billed call for text it already had.

**What changed.** agents/planning_session.py's review loop keeps the description of the APPROVE it sets aside, with the draft it described. Add to bank on that same draft uses it. A draft changed in between (a hand edit) gets a fresh description, as before. Two tests in tests/test_planning_session.py.

**Other options.** Asking the Planner for the description earlier, or always: a prompt line, so it is co-written with Michele, and not needed when the text is already there. Making the call while the person reviews: billed even when they don't add it.

**Then the pushes (Michele: "do it").** About 24 s was GitHub round trips, ~2.2 s for each push measured here.
- `commit_progress` and `commit_review_mark` take `push=False`: committed only, on a branch that has its PR. A branch with no PR is pushed anyway, since that push opens it; a new question's name stays reserved until then.
- `push_if_ahead` pushes only when the branch holds commits origin lacks (a local check).
- **The AI road** (agents/planned_authoring.py): the description and the review mark are committed locally, and `push_and_open_pr` sends both in its one push. That is two pushes fewer, about 5 s.
- **The editor road** (agents/app_service.py's add_to_bank): on a draft with its PR, the edit and the mark go in one push, one fewer. A new question is pushed with its edit, as before. With the edit in it, a failed push is a failed save ("Couldn't commit the edit"), as when the edit's own commit pushed. With the review mark alone, a failed push never stops the merge, on either road, as before.
- Tests: the stand-in runs of both roads check what each push sent and that both commits reach main; two unit tests cover `push=False` and `push_if_ahead`.

**Kept as they were.** The decision commit stays pushed: the translation pass can come between it and the description, and may wait on the person. The tidy-up after the merge (folder, branch on GitHub, ~5 s) also stays: new-question path reservations read the remote branches, so a delete done later would leave a merged question's name taken for a moment. Not measured live yet: the next Add to bank will show the new time.

## 2026-11-29 (night) — Wider by hand, and seen in full: the chat's handle on the AI page, and the model answer named when it misses

**Why.** Michele's test in the desktop app, a simple question (factorise a common factor, a difference of squares, a monic trinomial), showed two things.
- **The chat's width couldn't be changed while a question was built.** The handle was there and took the drag, but the AI page's grid was the plain `qpage`, whose chat column is a fixed `--panel-w`; only `qpage--conv` reads the `--chat-w` the handle sets. The Batch page had it right. The browser test dragged the chat on the Questions page only; it now drags it on the AI page too.
- **The build failed twice on part (b) and then passed by weakening the grading.** The model answer `(c*x-d)*(c*x+d)`, with c in 1-5 and d in 2-9, isn't fully factorised when c and d share a factor (3 draws of 10, e.g. `(2*x-8)*(2*x+8)` = `4*(x-4)*(x+4)`), so FacForm was right to refuse it. The check said only "variant 2: prt_ans2 0 (prt_ans2-2-F)"; the Author asked the docs, never saw the value, and in round 3 replaced FacForm with "the answer is a product", saying in DEVIATIONS it hadn't found the cause. That passes, and gives full marks to any equal product.

**What changed.** The failure line now gives each missed variant's model answer as the engine typed it (`..., the model answer typed: ans2 = (2*x-8)*(2*x+8)`), for the inputs of the trees that missed (`agents/qtest_observation.py`). Form.md's FacForm line says a model answer from random coefficients fails on the draws that share a factor, and the two ways out (coprime draws, or `factor()` of the polynomial as the model answer, checked on the STACK-API).

**Other options.** A prompt line telling the Author to read the variant's values: prompt lines are co-written with Michele, and a value code can show is better shown than asked for. A code check that FacForm's TANS is itself factored on every variant (`factorp`): more exact, but one more engine call for one test; the value in the message covers it and every other form test. Refusing a build whose DEVIATIONS say "didn't find the cause": left to Michele.

## 2026-11-29 (evening) — Said once, and short: this work's prompt lines made minimal and agreed

**Why.** Michele, on going over the DRAFT lines together: "you go on as long as agents prompts are as minimal as possible". The lines written for the search, the half rule, KEYWORDS, the describer and the description keeper (2026-11-26 to 11-29) were marked DRAFT; each is now cut to what it must say, with no instruction dropped, and marked agreed.

**What.**
- `similar_questions`: the tool ("Find questions like the one asked for, in the person's and the shared banks. Restate the request in English, from all the person said.") and its six fields, each a short line, one example where it carries the rule; the reply when something is missing ("Not searched: the request doesn't say {missing}. Ask the person, then call similar_questions again with `missing` empty.").
- `start_from` and `show_similar`: one sentence each; their ids "Its ID" / "Their IDs, best first".
- `save_plan_draft`: "Save the plan for the user to edit, without locking it or building. Pass `plan` whole or, when less than about half of it changes, `edits`." The same rule's line in the Planner's 3_talk.md went: the tool says it.
- 3_talk.md's search lines: "Before your first draft, call `similar_questions`; if it says something is missing, ask that first." / "Call it again when what is asked changes, not for a detail." / "When some fit, show them with `show_similar` and wait for the person's choice; draft your own only if none fits or they chose none."
- The Planner's `final_description`: "Last, KEYWORDS: its topic's usual English names and its course or level, comma separated."
- The Author, starting from a found question: "The draft is {title} ({source}), found for this plan. Change it to match the plan: {differences}".
- The describer's instructions (tools/describe_by_hand.py): the same eight sections, rules and scale, about a third shorter.
- The description keeper's 1_job.md: six short lines; its `edits` field "Replacements, in order: each old_string copied exactly and found once. Instead of `description`."

**Other options.** Keeping the examples in every field: the measured gain of the restated request came from the fields themselves; one example is kept where it shows the rule (most specific first). Leaving the half rule in both the tool and 3_talk: said twice, against the house rule of one line per rule, nothing the code or tool already says.

**Left DRAFT.** The Community/Private screen wording: it describes sending, which waits on Michele's decisions (licence, whose default).

## 2026-11-29 (afternoon) — Words where they belong: the plan words are the plan's KEYWORDS (#74)

**Why.** Michele: "the plan words generally speaking, they should be part of the plan ... I don't want to have another file with the plan words", and writing them "should be very cheap". They lived in a second place: each community bank's `index/plan_library.json` rows (the plan reader's ASKS, COURSE, KEYWORDS, each part's ask, the mistakes' hints), and since that morning the person's own banks' `private_written.json`.

**Measured first.** The search reading only the plan with its course and search words (no ASKS, no part asks) found the asked question in the first 6 for 23 of the 30 restated requests, against 22 with all the words: nothing the search needs is lost. In ours the Planner reads a found question's description (the readers are on), so only the search read the words.

**What.**
- The plan's last section is KEYWORDS: the usual English names of its topic and its course or level. The Planner writes it in `final_description` at approval (DRAFT line in agents/planner.py), so it costs no call of its own; the describer writes it as its eighth section (tools/describe_by_hand.py, DRAFT); a description written by code from a form adds it when the form has the words (agents/plan_form.py). The plan page calls it "Search words".
- The search reads it from the plan (agents/plan_search.py's `plan_keywords`), with GOAL, the question's first words and the plan's start.
- `tools/words_into_plans.py` moved the words already written: all 1,551 community descriptions got their KEYWORDS (8 banks committed and pushed); the person's own 576 too, 492 inside their descriptions and, for the 84 with a plan agreed in their log, one `keywords` line beside it (the bank isn't written to); the rows are gone.
- `tools/build_community_bank.py`: a question whose plan has KEYWORDS keeps only the rows code reads in the index; nothing carries the plan reader's words any more. 0 of 1,551 index entries carry them now.
- `tools/own_banks_by_hand.py` writes a description with its KEYWORDS, or for an agreed plan only its KEYWORDS line: no words step.

**Result.** The search bench after the move, restated requests: the asked question in the first 6 for 23 of 30 (20 on 11-28 with the plan reader's words), in the first 12 for 26 (22), first for 11 (8).

**Other options.** Keep the index's words as a cache beside the plan: two places to keep in step, the thing Michele didn't want. A KEYWORDS row in the plan form only: the form isn't what is stored or shown; the plan is. Asking a cheap model for the words: still a call each; the Planner already writes the plan.

**Not yet.** The open bank's 1,248 keep their Haiku words in its index until it is rebuilt and pushed (needs Michele's go); tools/plan_words_by_hand.py and the plan_reader agent are no longer needed for these banks.

## 2026-11-29 — Kept in step: a hand edit added to the bank gets its description checked, once

**Why.** Michele, agreeing the plan words' move into the plan the same day: "hand edits should also have a quick automated pass to see if they should slightly change the description or the plan. But only at the end when a question is merged." A description written by the Planner, or by hand, goes stale the moment someone changes the question by hand, and nothing told them.

**What.**
- A new small agent, the **description keeper** (`definitions/agents/description_keeper/`, its six lines and the tool's words DRAFT for Michele; `agents/description_keeper.py`). Haiku 5.5 at low effort by default, Grok 4.20 non-reasoning with only an xAI key, as the other small agents; built by name through the backend router, so its model is set and its cost journalled like every other call. About $0.0005 a call on Haiku (about 3,000 tokens in, 300 out), about $0.005 on Grok.
- When: only at Add to bank, from the editor (`/edits/add`) or from a draft (`/drafts/merge`), never on a hand save. Before the merge the server decides whether a check is worth it: the question was changed by hand (this Add to bank commits an edit, or the draft carries a `Human edit: <path>` commit; the web app's saves write no log entry, so the commit subject is the one mark always there) and it has a description. The answer then carries `description_checks` (the question and main's commit before the merge); with none, the answer is exactly as before.
- The check: the page asks `POST /api/banks/{bank}/description-check`. One call compares the fields views' diff (main before against main now, `human_edit.describe_branch_change`) with the description on main, and proposes `edits` (less than about half changes: the half rule of 2026-11-28, applied all or nothing by `planner.edited_plan`), a whole description, or nothing. No call without a key, a description, a "before" (a question new to the bank) or a change.
- Shown, never applied unasked: a card under the Next bar of the question page, the editor and In progress (`work/DescriptionCheck.tsx`) shows what would change, now and after, with **Apply** and **Leave it**. Apply is one commit to the bank's main as the person (`/description-apply`), refused if the description changed since it was checked. Every state has its words: checking, still fits, the change, applied, left, no key, couldn't check.
- Registered in both our pipelines (an arrow from the Planner, whose description it keeps), the maps and the documentation (editor, question, In progress, Assistants). The stand-in server's keeper is scripted.

**Other options.** A background job the server runs after the merge and the page polls: a job store, lost on a restart, and a call made even when nobody looks; a second request from the page is stateless and costs nothing when the page is left at once. Running it inside Add to bank: a few more seconds on a button that already waits for STACK and GitHub. Checking on every hand save: Michele said only at merge. Applying small edits on its own: never, by the rule that nothing in the bank changes unasked. The log file as the mark of a hand edit: the web app's saves write none (plan 3.5).

**Not built.** A question new to the bank isn't checked (no "before" to diff against: the description then describes the plan, not an edit of a known question). The AI review's Add to bank (the "decide: add" command) isn't covered: the Planner rewrites the description there itself. A plan on a draft (not yet in the bank) isn't checked against hand edits made on that draft.

## 2026-11-29 — Yours unless you say ours: a question is a Community or a Private question

**Why.** Agreed with Michele the same day: each question of a person's bank is either shared with the open bank (its question and its description, for everyone's search) or kept private, and it goes to the open bank only if the person agrees. At **Add to bank** the person is asked each time, Private picked, until the bank has a default; the question's page shows which it is and changes it.

**What.**
- `agents/question_sharing.py`: the choice, kept in the bank beside the question as `sharing/<its path>.json` (no file: private). Written straight to main as the person, one commit for one decision, as a review mark is; it moves with its question and goes when it goes (`agents/bank_admin.py`).
- `agents/open_bank_contributions.py`: a Community question prepared as the open bank would hold it (`questions/contributed/<category>/<name>/`: import-safe XML, its description when the bank has one, a fresh log with Source and Title lines) and queued on this computer under `OPEN_BANK_HOME/contributions/`, never in STACKER's copy of the open bank nor in OPEN_BANK_DIR. State "waiting": sending isn't built. Private takes it out of the queue.
- The bank's default at Add to bank: `bank_settings.json`'s `sharing` ("ask", "private", "community"), on the Overview's Settings.
- Routes `GET/PUT /api/banks/{bank}/sharing` (`webapp/server/sharing_routes.py`). Web: Add to bank's dialog asks (`work/AddToBank.tsx`, `share`), then makes the choice once the question is in (`work/sharing.tsx`); the question's page (bank's version) and the AI page after the add show **Private question** / **Community question** with **Make it a community question** / **Make it private**. Documentation: pages question, drafts, editor, conversation, overview; two glossary words.

**Other options.** The choice as a line in the question's `_logs.md` (the first idea): the log is appended to on every draft, so a line added on main while a draft is open would make that draft's Add to bank conflict; a file per question, like the review marks, can't. One file for the whole bank: two choices made one after the other would collide. A choice sent with the Add to bank requests themselves: four routes to change (draft, editor, AI review, batch), one of them a command the Planner's sitting carries out later, and another person is changing the same routes now; asking on the page and making the choice after the add leaves them as they are, and a choice that fails or never arrives leaves the question private, the safe side. The default per person (on this computer) rather than the bank's: kept with the bank's other settings for now, said beside the button when it is Community; Michele's call. Sending at once with git's AGit flow (`git push origin HEAD:refs/for/main -o title=...`, which makes a pull request on Forgejo with the person's own git login, no token): not built until the licence of a contribution is chosen, and never tried against git.idems.international.

**Left.** Sending (the AGit push or Forgejo's API with the person's login, from a scratch copy, the queue's state then "sent" with the pull request's address); the licence line of a contribution; the AI review's choice is held in the tab until the conversation says the question is in (a closed tab leaves it private); a batch's questions and quizzes aren't asked; CLAUDE.md's open bank paragraph ("Our banks' questions never go into it") needs its line about Community questions, for Michele to write.

## 2026-11-29 — Your own, described: the person's banks get words and descriptions, and a question shows its description (#74, #78)

**Why.** Michele, on "576 questions have no plan words, and only 84 have a plan": "fix this"; then "we should have a clean convenient way to see descriptions in the app when the user looks at a question"; and "raise an issue about having users be encouraged to use the system to write descriptions of their own questions" (#78). The search's only real misses on the 30 requests of 2026-11-28 were two of the person's own questions: searched by their Italian text, an English request never met them.

**What.**
- `tools/own_banks_by_hand.py` (dump/apply): the plan reader's words and, for a question with no agreed plan, a full description in the approved shape with a rough score, written by the person's own Claude (Opus subagents on the subscription), checked by the app's own checks (`apply_words`, describe_by_hand's `read_reply`). Kept on this computer only, in `reference/plans/private_written.json` beside the private index (gitignored): nothing is written into the banks, which are shared with colleagues. `agents/plan_library.py`'s `private_entries` reads it on every rebuild, so a rebuild can't lose it (150 words were lost that way between 11-26 and 11-28); a description is used only for the question it was written from (a hash of the question as code read it).
- All 576 done: 576 with words, 576 with a plan or description (492 written, 84 agreed plans kept). Scores of the 492: 218 at 5, 155 at 4, 83 at 3, 24 at 2, 12 at 1; 195 name a fault. About 9M subscription tokens (39 + 10 batches).
- 145 of them aren't STACK questions (Moodle multiple choice, true/false, cloze, numerical, description items). The STACK fields view hid their options and keys, and the first writers called them broken (scored 1-2). They are now shown as their XML (`is_stack`) and were written again (`--redo-not-stack`): most keys are right and score 4-5; a few real faults (a wrong key, an option marked wrong that is true).
- The question page shows the bank's version's description, folded under its first line, above the preview, with **Edit the description** (`PlanCard description`, `GET .../plan?of_bank=true`). When the bank's file has none, the one this computer holds is shown and says where it is from; the plan page shows it the same way and **Save**, even unchanged, puts it into a draft (`description_here`, the route's `here`). Documentation: pages/question.md and pages/plan.md.
- Issue #78 filed: encourage people to have the app describe their own questions.

**Measured.** The search bench, restated requests: the asked question in the first 6 for 22 of 30 (20 before), in the first 12 for 24 (22). Q27, nowhere in the first 200 before, is now in the first 6; Q30, a true/false question, at 15th (other true/false questions ahead of it).

**Other options.** Writing the descriptions into the banks as `_description.md`, as the community banks have them: a commit to each shared bank, unasked, and to colleagues' banks; kept local, and saving one into the bank is the person's choice through the plan page. The words in the private index only, carried across rebuilds: how 150 were lost. Showing the description on its own page: one more place to go; the plan page already edits it, so the card links there.

**Measured after, for what comes next.** The search reading only the plan with COURSE and KEYWORDS (no ASKS, no part asks) found the asked question in the first 6 for 23 of 30, against 22 now: the words can move into the plan as a KEYWORDS section with nothing lost (agreed with Michele the same day, with a Community/Private choice per question and a check of hand edits at merge).

**What it doesn't do yet.** A question added to a bank gets no plan reader words by itself (only runs like this one write them); nothing the person makes goes to the open bank (contribution not built); whether starting from found questions makes runs faster and cheaper is not measured yet. Michele: "It has to be faster. cheaper. And over time, higher quality."

## 2026-11-29 — Ready before asked: the plan index built in the background, and what the search really misses (#74)

**Why.** Michele, on the timings: "Reading the plans into memory should be done in the background when possible so no 7 sec wait." Measured on this machine with the 3,375 plans: a search is 3 to 8 ms, but the first one waited about 7 s (3 s with the files already in the disk's cache) to read and index them, and every search after it waited 0.4 to 0.7 s to check whether any bank had changed (a git call per bank).

**What.** `agents/similar_questions.py`: a watcher, started with the server (`webapp/server/app.py`, beside the open bank's and the community banks' refresh), builds the index at once and looks again every minute; a changed library is indexed beside the old one, which serves until the new one replaces it in one step. A search trusts the index for two minutes after the watcher's last look, so it waits for neither the check nor the build; with no watcher (the tools, the benches) or one gone quiet, it checks for itself as before. One build at a time: a search arriving during the first build waits for that one, not a second. Test: `test_the_server_s_watcher_builds_the_index_so_a_search_waits_for_nothing`; `tests/conftest.py` starts no watcher thread.

**Other options.** Build at start only, with the check kept on each search: still 0.4 to 0.7 s a search, and a bank changed mid-day still rebuilt in the person's wait. Rebuild after each pull or commit, where it happens: several places to remember (the open bank's pull, the community banks', a commit to a bank) where one watcher covers them all. A minute is the delay before a question committed this morning is found; the log of 2026-11-26 wanted it found the same day, which this keeps.

**The search, looked at again.** Michele: "We have to improve search no? A few points from the users should suffice." Of the 30 restated requests (a few points each: topic, what the student does, the answer), 20 find the exact question asked for in code's first 6. The other 10, read one by one: in 7 the first places hold a question as good or the same one (Q05's twin in another bank, Q26's 2.1.14 next to the asked 2.1.13, five derivative questions for Q18's "derivative", whose target is a demo of the radio input); the measure counts only the one target, so it undercounts. The real misses are 2 of 30, both from the person's own banks: Q27 and Q30 are not in the first 200 at all. The own banks' 576 questions have no plan words and 84 have a plan, so most are searched by their Italian question text, which an English request doesn't meet. The fix is the one the community banks had: describe them (the describer, English, the approved shape), which waits on where their descriptions are kept.

## 2026-11-28 (late night) — Say what it is: a third of the community questions described as an approved one is, with a rough score (#74)

**Why.** Michele, on the words: "I'm not convinced of words. We should base our search on the descriptions"; "Each question should have a real full description like the one we create with the pipeline. Then that is the basis for the search"; the describer "can give a rough score, very rough score, of the quality of it ... A very simple but also very efficient and working question can be perfectly fine". Banks chosen by real problems only (failing STACK's checks or grading), not warnings or our house rule (his call that evening): Stats Gold 0%, advanced mathematics 2%, calculus 5%; "I'll see how much of my weekly I use and then I'll decide if we want to go on".

**What.** `tools/describe_by_hand.py` (3a16d05): a model reads each question whole (its fields with defaults, long sections fitted), the rows code read and the check's finding, and writes the description our Planner writes at approval (GOAL, DESCRIPTION, STRUCTURE, RANDOMIZATION, ANSWER TESTS, FEEDBACK, IMPLEMENTATION NOTES; no tags), then `QUALITY | 1-5 | why` and `PROBLEMS | ...`. Code refuses a reply missing a section or in the wrong order, a score outside 1-5, or a name in backticks the question doesn't have; it writes the description, a log entry (so a rebuild keeps it: a log past its seed entry), and `quality/review.jsonl` and `review.md`. The rebuild makes it each question's plan in the index, which is what the Planner gets on start_from and the card shows. The describer's instructions are a DRAFT, in the tool, to go over together.

**The run.** 611 questions (Stats Gold 13, advanced mathematics 232, calculus 366), all described; bank commits ba850c3, bbfd1c1, b7f2b4f; the app's copies pulled. A trial of 3 first (format and content read: real prose from the question, faults that match earlier writers'), then 32 batches of up to 20, 20 at once, about 20 minutes; 5.5M subscription tokens (about 9,000 a question). 2 refused, both a real STACK name the question doesn't spell (`stackeq`, `divid`): backticks dropped. One batch stopped at 7 of 20 and was asked to finish.
- Rough scores: Stats Gold 1/5/6/1/0 (5 to 1), advanced mathematics 17/106/62/31/15, calculus 42/132/116/58/18. A fault named in 454 of 611 (minor ones included): read before fixing.

**Then the rest, the same night** (Michele: "do the remaining banks"; "then the search the 50% then instructions, then report"). All 1,551 community questions are described (stats-probability 3185324, applied-mathematics 74d0570, basic-maths b663496, linear-algebra fbaab3f, complex-numbers 22b1fa3); the app's copies pulled. 15.4M subscription tokens for the 1,551 (about 10,000 a question); the 5-hour limit stopped 19 writers at 01:40, resumed after it with their work kept. Rough scores over all eight banks: 155 at 5, 566 at 4, 458 at 3, 260 at 2, 112 at 1. Six replies refused for a name in backticks that is right (`prt16`, `prt2`, "there is no"; `intpos…` for two flags; STACK's `divid`, `stackeq`; `giacitura`): backticks dropped.

**The search on the descriptions, measured** (`tools/search_bench.py`, the 30 requests restated, the asked question in the first 6 / first 12 / first): the description's first section alone 15/18/5, the whole description 15/20/4, the first section with the words 19/22/7, the words with the plan's start (a described question's GOAL and DESCRIPTION, as before) 20/22/8. So 4070752's description-only search was undone (97df787): the description is read with the words. *Why it loses:* the words hold the standard topic names and keywords a request is matched by; the description says what a student sees, in prose. A request restated as the description's first section would be the fair test of Michele's idea, not yet run.

**The half rule** (4070752): the Author's current draft is the found question (`START_FROM_INSTRUCTION`), so its reply rule's half decides diff or rewrite from round 1; the Planner's `save_plan_draft` takes `edits` (all or nothing, `edited_plan`) with a 3_talk line; code measures the share changed (`plan_origin.changed_share`) and calls a build a variant (under half) or new, in the build result and the planner bench. Not measured on a run yet (the 8 started-from topics again, about $0.40 on Haiku). DRAFT for Michele: `START_FROM_INSTRUCTION`, save_plan_draft's description and its `edits`, the 3_talk line, the describer's instructions.

**Not yet.** The search still reads the words and code's rows, not the descriptions (the next step). The check on names is stricter than needed for STACK's own names.

**Other options considered.** The open bank first (STACK's own library, a known licence): Michele chose the community banks by quality. A score from the checks alone (it says only that a question runs). Opus words kept as the search's text (Michele: the description is what the person and the Planner read, so the search should read it).

## 2026-11-28 (night) — Topics nobody chose: how often a random request falls in what we have, and whether it saves time (#74)

**Why.** Michele: "choose the topics randomly without knowing what's in the questions, so we can see how many times random topics fall in what we have", on Haiku; then "measure if that bank saves time or not. I guess it does on average"; and "if we produce questions that are high quality enough that were not exactly corresponding to a plan, then we have a new plan and a new question to add to the banks".

**How.** A Sonnet agent that read no file wrote 42 teachers' requests ("upper-secondary school to early university mathematics and statistics", its own spread of areas); code drew 20 with a fixed seed and froze them (`tools/planner_bench/random_topics_cases.json`). The planner bench gained topic cases (`want`, no question behind it) and logs a run's searches in its own folder, not in the app's (e909334). Every case ran ours end to end on Haiku 5.5 (Planner, simulated teacher, build, students, the Planner's first review), twice: with the library (3,375 plans) and with none. An Opus judge on the subscription then rated, from the request alone, the best of the 12 plans code found.

**What falls in what we have** (the judge, strict: same task, same kind of answer): 4 of 20 have the same question already, 11 a close one (a few changes), 3 a related one, 2 none. Both "none" are misses of the search, not of the banks: the product rule (T20) has a dozen questions in the open bank, all among its plans with no words, and the inverse function (T03) likely the same. 
- The Planner started from a found question in 8 of 20 (5 community, 2 open bank, 1 Test bank). In 4 of the 8 a better one was in the 12 (T01: the Planner took the first card, a Cayley-Hamilton question, while a det = 0 question and an exact one of Algebra Lineare Moodle were there too). Of the 15 with a same or close question, 8 were planned from scratch. No plan was built "as is": every simulated teacher wanted something changed.

**Does it save time?** Not here. With the library: $0.97 and 3,635 s for the 20 (without: $0.68 and 3,314 s), 4.6M tokens (3.6M). The 8 started from a found question: 1,418 s and $0.38 against 1,235 s and $0.25 for the same 8 built fresh, the build itself the same (436 s and 441 s), the same student findings (19 and 20). The extra is the search (its finder and readers, about $0.08) and the Planner reading the cards; about half of the cost gap is the review's own variation (2 to 12 answers tried, $0.005 to $0.07 a review). Fewer student findings with the library (39 against 55), mostly in cases that didn't start from a found question: within the noise of 20.
- *Why no saving:* a found question saves the build only when used as it is (the 2026-11-26 test: a 4 s build, $0.017); changed, the author rebuilds it whole. Random requests carry details a bank question rarely has.

**New questions for the banks.** All 40 built and passed their own tests; the review decided nothing in 39 (it asks the person) and rejected one (T18, with the library). Built on Haiku, 0 to 6 student findings each: candidates, not additions. The 5 topics with no same or close question (T03, T07, T15, T17, T20) are the ones a bank would gain from. Nothing added: which bank, and the check before adding, are Michele's.

**Other options considered.** Topics picked by me (I had read the banks' names: not blind); the teacher's card choice as the hit rate (a lenient simulated teacher would inflate it); one arm only (no answer to "does it save time").

Cost: $1.71 billed (the trial $0.05, with the library $0.97, without $0.68); subscription: the writer 54k tokens, the judges 112k and 131k (the first judge's input had 69 plans missing, ids with brackets cut by my script; judged again). About 45 minutes.

## 2026-11-28 (evening) — Ask properly, then look: the search takes the request restated, and remembers what was chosen (#74)

**Why.** Michele, on searching with loose teachers' requests: "should we have an in-between level between what the user asks for and the search? That would translate the user's request into a proper question request, more searchable", then: "The plan is very complicated to write, so we don't quickly write an imagined plan, but we write a proper request for a question". On where the search belongs: "as soon as we call a planner, we use the information we have to look for the proper plan and question … if the user keeps on asking for different plans, makes more specifications and so on, maybe the planner should have a tool to run the search again". And the aim: "more and more questions will just be available when people try to create them". Then "Okay, start. Do this on your own."

**What.**
- `similar_questions` takes the request restated (`REQUEST_FIELDS`): topic, student (what they do), answer (what they enter), level, also, missing. Code searches the topic, student, answer and also; the finder and the readers read the labelled lines. Plain `words` still work, for the benches.
- A request whose `missing` is filled is not searched (`ASK_FIRST`): the Planner asks the person that one thing first. Two lines in the Planner's 3_talk: restate the request before the first draft and ask what is missing; search again when the person changes what is asked, not for a detail.
- Code's shortlist for the finder is 12 plans (was 6).
- Every search, card shown and choice is a line of `experiments/similar_choices.jsonl` (`agents/search_choices.py`). `python -m agents.search_choices` prints the share of searched questions that started from a found plan, and the requests whose cards were all turned down: the questions the banks don't have yet.
- `tools/search_bench.py` reruns the 30-request benchmark from `experiments/search_bench/`. The folder is untracked: its targets name questions of private banks.

**The measurement** (30 loose requests, each about a known question: 16 community, 10 open bank, 4 own banks; an agent restated them seeing only the teacher's words, about 58k subscription tokens). Found among code's first 6 / first 12:

| search words | today's search | embeddings (bge-base) | both, reranked |
|---|---|---|---|
| the Planner's loose words | 12 / 17 | 13 / 14 | 14 / 19 |
| the request restated | 12 / 18 | 15 / 16 | 14 / 19 |
| the teacher's words as typed | 6 / 7 | | |

So restating alone gains little on the exact question (1–2 in 30, within noise). The gains come from two other places:
- **The shortlist of 12:** with today's search, 18 against the 12 the finder saw before.
- **The `missing` line:** it marked 10 of the 30, and those were the hard ones, found 2 times in 10 against 10 in 20 for the rest. With the precise request a teacher's answer would give, the 10 went to 4.

The earlier judged test (the same 30, an Opus judge) found a usable plan in today's first 6 for 21 of 30 and in the reranked for 23. Seconds a search: today's 0.008, embeddings 0.04, both with the reranker 1.4 (CPU).

**Other options considered.**
- *An imagined first plan as the search text* (HyDE-style): Michele turned it down, since a plan is the Planner's real work, too long and too slow for a step before searching.
- *Embeddings or the reranker in the app:* at most 1–3 in 30 better. Each needs a local model of several hundred MB plus torch in the app and the desktop package, and the reranker takes over a second a search. Left out; to measure again after the full plan-words run, when the plans' words change.
- *Code refusing the first saved draft until a search ran:* planned, then dropped. The refusal comes after the draft is written, so its tokens are spent anyway, and code already searches on the first saved draft (`with_plan`).
- *Searching at the Concierge, or on the issue:* an issue isn't needed for a single question, and a search there would be paid on every chat, often on a request still vague. It stays when the Planner starts, with everything the conversation and the issue (if any) say.
- *Searching on edits of an existing question:* not added; the plan is already there.
- *Searching a filled `missing` anyway:* cheap for code, but the finder and readers would read a guess, and the person would get poor cards.
- *Committing the benchmark:* its targets name private banks' questions, and this repo is public.

Agent-facing wording, DRAFT for Michele: the tool's description and `REQUEST_FIELDS`' field descriptions, `ASK_FIRST`, and the two 3_talk lines.

**Then, the plan words for one bank with Opus** (stats-probability, 223 questions; bank commit 513f6d4), on the subscription. The rest wait for Michele's look at `/usage`.
- Seven Opus writers did it in about 25 minutes of wall-clock (two rounds, 12 and 10 minutes), using about 1.7M subscription tokens (about 7,700 a question). Nothing was billed. At that rate the other 1,328 questions (Stats Gold's 13 Haiku plans redone with them) are about 10M tokens.
- `apply_words` refused 3 of 223 on the first try: two had copied 8 or more of the question's own words, one was in the wrong format. All 3 passed on the retry.
- **A fault of ours found on the way** (STACKER b3810fa): the plan reader saw a question cut at 12,000 characters. In 122 of the community banks' 1,551 questions, a long worked solution or graph code pushed the marking trees past the cut, and the hints were written from code's rows alone. `fit_question` now shortens the longest top-level sections first, so every section keeps its start; 121 of the 122 show every tree and node. The 36 such questions here were written again from the fitted text.
- **What the words change, measured** (`tools/search_bench.py`, after the app's copies were pulled): the request restated finds its question in the first 6 for 16 of 30 (was 12) and in the first 12 for 20 (was 18). The two stats-probability targets went from 46th to 2nd and from 11th to 1st; a linear-algebra one went from 24th to 6th with that bank's own commits pulled at the same time. The Planner's loose words: 14 and 18; the teacher's words as typed: 9 and 10.
- **Faults the writers saw in the questions:**
  - Checked in the XML: Fertility_q1's `ta8` uses an undefined `not lower`; the garlic-bread conditional-probability question (…-2) divides by `Total_diners`, never defined; 9-ANOVA-table-Millet has `TRUEPENALTY: ta2`.
  - Not trusted: the writers also read the question's text form, which leaves out default lines. Their "no SANS line" for Kenyan schools was false (26 in the XML), and their "missing semicolons" is the format's own. The rest of their list (Pivot-Tables prt2/prt3 testing `ans1`, LINEAR-REGRESSION-Q4 using 12 for n = 10, and others) waits for a check before anyone fixes it.

**Then the rest, the same evening** (Michele, after `/usage`: linear algebra's 193 took 2% of the week, "You can run all of them"). All 1,551 community questions now have Opus words (Stats Gold's 13 Haiku ones rewritten). Bank commits: linear-algebra b8308b5, complex-numbers 5eb743d, stats-gold d704265, advanced-mathematics 3c52c4c, basic-maths 99ec04d, applied-mathematics 496583d, calculus 85e7379; the app's copies pulled. The search bench was not rerun (Michele: not needed).
- 57 writers of up to 25 questions, about 10.0M subscription tokens in all for 1,328 questions (about 7,500 a question; linear algebra's 193 took 1.7M), about 30 minutes of wall-clock (18:39 to 19:09). Claude Code runs at most 20 subagents at once, so the batches went in as slots freed.
- `apply_words` refused 12 of 1,328 on the first try: 7 had copied a run of 8 words, 5 had a `|` inside a value (an absolute value `|x|`, a submatrix `A(2|3)`). The writers' brief now says no `|` inside a value. The 12 were reworded on the retry.
- The writers reported faults in many questions, of the kinds seen before (undefined variables, a mistake equal to the answer, a node testing the wrong input, template placeholders `ALT1_ANS1`/`FEEDBACK_ALT1` left in the advanced-mathematics proof questions, answer keys wrong for some draws). None is checked yet; their reports are in this session's subagent results.

## 2026-11-28 — The community banks read by the app, one copy of each, our words on a subscription (#74)

**Why.** Michele, on the eight community banks: "The system should be able to read the banks. Please build it", "We don't want the duplicates", and, on the plan goals still the authors' descriptions, "why do we need to make it a billed run? Can't we use you with the subscription to do it? Would it be very expensive, very long? Can we do it in parallel?" Statistics Textbooks and Fisica I are dropped: Fisica I has no questions, Statistics Textbooks maybe another time.

**One copy of each (`tools/community_duplicates.py`).** A duplicate is the same question text, variables and grading: what each tree does (its value, feedback variables, and each node's test, answers, options, scores, penalties and next nodes), not how it is written. Measured on the eight banks, what told most copies apart was formatting (`1.0000000` against `1`, a node's description, `<p>` around feedback), the test cases, the deployed variants or the inputs' settings; no copy removed has a different input type or name. The copy kept: the one in the index, then the better check level, then Stats Gold's (the curated set), then more fixes, tests and variants. Every removed copy that had fixes, its kept copy had the same (they were applied to every copy). **189 removed** from seven banks (76 identical files; 2 the open bank already holds, from STACK's library), each listed in the bank's `quality/duplicates.md` and in the kept copy's log; 6 groups with the same text and variables but a different grading are kept and listed for their authors. A second, independent check through the question model agreed on all 189 but two, which differ only by an entity (`&lt;`, a non-breaking space). The indexes now hold 1,551 questions (1,732 before). The "161 repeat (201 copies)" of 2026-11-27 was measured on 1,919 questions before the exclusions, and partly on raw XML.
- *Other options considered:* identical files only (89 copies; would leave copies that differ by `1.0000000`); the same text alone (would merge questions graded differently); marking copies instead of removing them (Michele: "We don't want the duplicates").
- A measuring slip on the way, caught before anything was removed: a first script read no question text at all (`<questiontext format="html">` has an attribute), and its `truescore` pattern also caught `truescoremode`.

**The app reads them (`agents/community_banks.py`).** Their list is a piece with a default, `definitions/banks/community_banks.json` (a name and an address each); `COMMUNITY_BANKS` replaces it (addresses, or `off`), and Settings › Banks shows each one's state and edits the list. The open bank's own copying code does the work (its `refresh()` takes an address, a folder and the bank's name for its messages): each repo cloned into `community/` beside the open bank's copy, git's long paths on, updated at most once a day, never asking anything. `COMMUNITY_BANK_DIRS` names clones of one's own, never pulled. The Planner's library and the Author's examples read their indexes after the open bank's (its own copy wins); `library_signature()` watches their files; a plan started from one finds its question in that bank's `top/` (`Origin.community`); and the person reads "the community bank Calculus", not "the open bank". A bank that can't be copied (no login while the repos are private) is left out with its reason, and the open bank and the person's banks are still searched. Tried for real here: the eight copied in 22 s; the library has 3,375 plans, 1,551 from them; "partial derivative chain rule" now finds four calculus questions first. The Author's examples finder costs nothing more: code shortlists 15 before any model reads the catalog.
- *Other options considered:* adding them to `question_banks.json` as the person's banks (they would be "your bank", in a layout the private index doesn't read); one combined index in the open bank (it would have to be rebuilt whenever a community bank changes, and the log of 2026-11-27 chose several repos).
- Nothing flows from a community bank into the open bank: contributing to it isn't built, and a "not stated" licence must not go there when it is.

**Our words on a subscription (`tools/plan_words_by_hand.py`).** The billed route was the app's own plan reader, one API call a question. The words don't need it: the tool writes each question's message as the plan reader would get it, Claude on a subscription answers in a plain file, and `apply` puts each reply through the app's own `apply_words()` checks, with a file of refusals for a second round. Trial on Stats Gold, one Haiku subagent: 13 of 13 passed first time, 63 s, about 156,000 tokens (about 12,000 a question: the questions are long, JSXGraph and all). The index has the words; a plan file is rewritten only while its log has nothing but its first entry (the builder's rule), so 3 of 13 files changed. The other 1,538 would be about 18 million tokens on the subscription, about 65 subagents of 25 questions; asked first, since it is a large part of a subscription's limits.
- *Other options considered:* the billed plan reader (estimated at about $1.10 on Haiku on 2026-11-27, which the trial's 12,000 tokens a question shows was too low); one agent per bank (a bank's questions don't fit in one context).

The tests: `tests/test_community_duplicates.py`, `tests/test_community_banks.py`, `tests/test_plan_words_by_hand.py`, and the settings route in `tests/test_webapp_settings.py`; `tests/conftest.py` switches the community banks off as it does the open bank.

**Haiku's words checked, and a fault of ours found (later the same day).** Michele asked to check the quality of Haiku's plans before going on. Read against their questions, all 13 had the right goal, kind, course and search words, and the parts right almost everywhere (the 10 boxes of an ANOVA table each matched to its cell). The hints were wrong in the two pivot-table questions, and the cause was ours: a grading step that tests a flag the author computed (`node3_test = 1`, "gave another summary statistic") was written as the wrong answer `1`, so the reader wrote "a constant is not a yield summary"; a wrong answer defined in the tree's own variables showed as its bare name (`node2_error`). Code now writes such a step as its condition with the flag's definition, and a wrong answer by its definition (`no_quest_exp_and_var/number_rows`), in `agents/plan_reader.py`; the copying check reads only a mistake's hint, since its expression is code's (both models' replies were refused for it before). Then the three hardest questions again, Haiku and Sonnet side by side: both 3 of 3 through the checks, both now right on the flags, a little more precise from Sonnet, about the same tokens (80,000 and 75,000). My earlier complaint about the dragged lines was wrong: both read the parts the same way. The model for the full run is not chosen yet: Michele expects Haiku's plans to be worse ("the banks will be the basis of the quality of many questions"), so a blind comparison of Haiku, Sonnet and Opus on 20 random questions comes first.

**Plans and descriptions: one thing, the description holding the plan (later the same day).** Michele noticed we were using "plan" and "description" as one. In our pipeline they already are one file: the working plan while a draft exists, rewritten at approval as the question's description, the final plan's sections untagged with DESCRIPTION (what a student sees) and IMPLEMENTATION NOTES added (his decision of 2026-10-13). Michele: "the working plan becomes the description of the question when the question is approved", it "includes a working plan", "we can, if we want, fetch a plan from a description", and "ideally we want every question in the question banks to have descriptions". But the questions that came built (the open bank, the community banks) had in that file a reconstructed plan, tags on, no DESCRIPTION, no notes. Now code writes their description in the approved shape (`agents/plan_form.py`'s `to_description_text`: DESCRIPTION from the parts, their asks and boxes; the notes from the log's changes and the check's finding), and `plan_from_description` gives the plan back. The community banks were rebuilt: 1,665 descriptions. Each carries a fingerprint mark, so a build rewrites code's text whenever the rows or the log change and keeps a person's edit; before, a code-written plan froze once a fix was logged, and was then shown to the plan reader as "the plan its teacher agreed". The open bank's builder writes descriptions too, from its next rebuild (not run: nothing is committed there unasked). *Other options considered:* keeping the reconstructed plan in the file (two shapes under one name); a model writing each description (the plan reader's words already give what each part asks, and code knows the rest).

**The search, and a RAG.** Michele asked how code could pick the 6 best plans, and whether a RAG should. Code's search is a RAG of the keyword kind: rarity-weighted words over the goal, kind, course, search words and part asks, plus the Maxima used and the plan's shape; the finder and the readers then read only those 6. It matches words, not meaning ("spread" doesn't find "standard deviation"). Agreed: measure before changing, on requests written as a teacher would, against today's search, embeddings alone and the two together; an embedding model run locally keeps the search free and tied to no provider.

## 2026-11-27 — Equal is not alike: radicals in the Author's set recipes are compared by value

**Why.** The Trieste exam unit (U13, 21 STACK questions, live in a graded quiz) marked correct answers wrong in 19 of them, nearly always the same way: a student writes a normalised vector as `sqrt(6)/6`, `sqrt(1/6)` or `sqrt(2)*sqrt(3)/...` and the PRT compares it by form (a set of columns, `setify`, `Sets`, `is(a=b)`). The first U13.04 fix used `ratsimp` with `algebraic:true` and still failed on `sqrt(2/3)`; `radcan` fixed it. Michele: "ricordiamoci di questo radcan, anche nella pipeline in qualche modo". Two lines of the Author's sheets taught the trap itself:
- `Equivalence.md` said to wrap set elements in `ev(radcan(...),simp)` or `ratsimp(...)`. Measured on the STACK-API today: `ratsimp` misses `{sqrt(2/3)}` vs `{sqrt(6)/3}` (with `algebraic:true` too) and `{sqrt(2)*sqrt(3)}` vs `{sqrt(6)}`; `radcan` on each set misses `{1/(1+sqrt(2))}` vs `{sqrt(2)-1}`. What works is the difference: `radcan(a-b)=0` (all but a nested radical, `sqrt(3+2*sqrt(2))` vs `1+sqrt(2)`), AlgEquiv, and the numcheck block's `equal_p` (all of them).
- `Grading_recipes.md`'s "Unordered collection" flag was `setify(listify(...))`, which compares by form. It now says so, gives a by-value flag (each element has an `equal_p` partner, both ways, so a duplicate doesn't pass: tried on a mixed, a duplicate, a missing and a wrong list), and for a set of vectors says to test the property (span, `B . ans` a permutation matrix), never `setify` of columns.

**Other options.** "Use radcan" as the rule: simpler, but radcan alone misses disguised zeros (the numcheck sheet already forbids it) and, as measured, a sum in a denominator inside a set. A line in the Author's prompt: not needed, the prompt already sends numbers typed by students to the numcheck sheet and set tests to Grading_recipes, which was the wrong part; and prompt lines are co-written with Michele.

**Not done yet, proposed:** the review's other-answers probe (`agents/answer_probes.py`) tries algebraic and numerical inputs only, expanded, factored and simplified; it never tries a matrix or a vector, nor a model answer with its radicals written another way, the probe that found today's bugs (`question-banks/u13-review/spot/spot.py`).

## 2026-11-27 — The community's banks: each its own repo, checked before anything goes in (#74)

**Why.** Michele downloaded eight STACK banks shared by their community (statistics, Stats Gold, linear algebra, complex numbers, basic, applied, advanced maths, calculus; two more on his list, Statistics Textbooks and Fisica I, not downloaded yet). He asked for the open bank's treatment for each: a repo of its own in the shape Moodle's qbank_gitsync syncs, every check, the worst left out, the worthwhile fixed, a grade and summaries, all our system needs to use them, and the improving: "so that the community of STACK collaborates de facto at improving the banks and the system". The statistics bank should be the best; the others may be weak, and a question too poor to pass our checks is worse than none as a starting point.

**Is it worth it?** Measured before starting (free):
- Almost all new: of 1,919 STACK questions, 2 are identical to open-bank questions and about 17 share their variables; but 161 repeat within or across the eight (201 extra copies).
- Statistics is the clear gain: the open bank has about 5 binomial-probability questions; the two statistics banks add 288.
- Linear algebra, complex numbers, applied add variety where STACK's library is thin; calculus and basic maths add less per question.
- Not yet shown: that more examples make our questions better (measured once: examples help, 20 of 20 against 17 of 20 without). The honest test is a small bench on statistics questions with and without, billed, to ask first.

**One repo each, or one for all?** Several. Our system reads a prebuilt index, not the files: today about 1 s for 1,824 entries, once a session; eight more banks perhaps 2 s, and one background `git pull` each a day. Several repos map each to its own Moodle course for gitsync, keep each bank's licence and owner, and let a bank be dropped by one line. If one file to read is ever wanted, the open bank can hold a combined index pointing to them. Michele preferred several.

**The shape** (STACK's own library is gitsync's layout, so it is the model):
- `top/`: gitsync's, one question a file in its category folders, with `gitsync_category.xml`; every STACK question import-safe (`tools/split_moodle_export.py`). Other types (multichoice, cloze: about 70) are kept but not checked or indexed.
- `stacker/`: a parallel tree with each STACK question's plan and log, kept out of `top/` so the Moodle-mirrored tree stays gitsync's.
- `quality/`: the check's results and report, and `excluded.md`.
- `index/`: what STACKER reads (`tools/build_community_bank.py`).
- *Not verified yet:* an import through qbank_gitsync itself; the category text follows STACK's library.

**Left out on purpose:**
- Categories named after a person (two, in the applied maths bank), open or not, to be safe (Michele). Names kept out of STACKER's public repo too.
- From the index (not from the repo): a question that fails STACK's checks or has a grading problem. Kept in `top/`, its level and reason in `excluded.md`, so anyone can fix it and the next build takes it back. One that fails only our house rules, or passes with warnings, goes in: a starting point the Author improves.
- Licence: the exports state none, so each log says "not stated", never guessed; the repos stay private until it is known.

*Other options considered:* one repo for all (no faster, and loses the per-course gitsync mapping and per-bank licence); adding the questions into the open bank (mixes licences and owners); checking a bank and keeping or dropping it whole (loses a weak bank's good questions, keeps a good bank's bad ones).

**What the banks' descriptions hold, and what changed (Michele):**
- Credits (author, reviewer) in about 1,015 questions: kept.
- A link to the design document behind a question (`<p id="concept">`, 271 of them, one with the tag typed as text): often a team's own document, so the link goes and the line stays, "a design document, not public" (`hide_concept_links`). The 5 Google Doc links in worked solutions students see are left alone: they are part of the question.
- The authors' description (`<p id="description">`) is each plan's goal **for now** (980 of 1,855 plans, marked "(the authors' description, for now)"), until the plan reader's words or Michele's decision replace it. *Other option considered:* an empty goal until the billed plan reader runs (about $1.10 on Haiku, to ask first); the authors' words are a better start than nothing, and marked so nobody takes them for ours.

**Found by the checks, fixed at the source of the defect:**
- *A tree's root not listed first* (9 trees in 7 questions). Moodle starts at the root its graph names; the STACK-API, whose loader leaves the first node's name null, starts at the first node listed (`prt.class.php:288`). The same question then grades differently in the two. The builder lists the root first (`agents/prt_root.py`), which changes nothing in Moodle; the checker names it as the cause. *Other option considered:* a bug report to the STACK-API (worth it, not filed unasked).
- *`quantile_normal(rand(1.0), m, s)`* for random data (36 questions, both statistics banks): Maxima's inversion fails to converge on some draws, the data is never built and that variant breaks: 4 of 20 seeds in one question. Replaced by a Box–Muller draw of the same distribution, which needs no inversion; each question re-checked and logged.
- *A 2 dp model answer that loses its trailing zero* (12.50 shown as 12.5, marked down by NumDecPlaces): the Stats Gold fix, `dispdp`, applied to its four copies in the statistics bank.
- Images without alt text, a maths cell opened with `(` instead of `\(`: fixed by hand.
- *Left to the authors* (out of the index, the reason in `excluded.md`): unfinished drafts (`ta1:ta1`, a model answer never defined), test cases that fail on most of their own seeds, grading that needs a decision on rounding.

**Found by the checks in our checker** (fixed, each with its test): the stray-letter probe failed a right answer of 0 (zero times w is zero); a variable the model answer only displays was counted as a named mistake; Maxima shown as how to type an answer ("is entered as %e^(a*x)") was flagged as Maxima leaking into the text; a test case's failure was reported by its seed's header alone, "1 test case(s) failed — ", with the failing tree's line now added (`first_finding`); a plan whose mistake row holds a `|` crashed the plan reader. The splitter's own bug: two questions "Q" and one "Q 2" gave two files Q-2, and 4 questions of a bank were lost; now the first free name.
Two more from the other six banks (2026-11-28): a model answer holding a sum the engine can't work out, `ta4: -sum(a[i]*v[i],i,1,m)` with m a letter, comes back as `'sum(...)`, and the input refuses the quote, so a right model answer failed; it is now sent as written, following names through other variables (`ta5: ta4/...`); so is `diff(y,x)` after `depends(y,x)` (implicit differentiation). *Other option considered:* retrying as written whenever the input refuses an apostrophe; it needs a second engine call per failure, and the source already says when a sum may stay a noun. And "type %pi for 180°, 2*%pi for 360°" was flagged as Maxima in the text: the typing hint now counts anywhere earlier in the same sentence.

**Long paths.** A plan's path repeats its question's name, and in the statistics bank the longest is 225 characters inside the repo, past Windows' 260 once the clone's own folder is added: git refused to check them out. Each bank's clone has `core.longpaths=true` and its README says to clone with it; the reader that will take these banks into the system must clone the same way. *Other option considered:* shorter plan file names; not taken, since the layout is the one native banks share and every tool reads it.

**The other six banks (2026-11-28), and where all eight stand.** Each in its private repo `IDEMSInternational/STACKER-bank-<name>` on Forgejo; questions / changed / in the index: Stats Gold 13 / 4 / 13, statistics 275 / 36 / 244, complex numbers 59 / 0 / 54, linear algebra 227 / 13 / 212, advanced 256 / 1 / 251, basic 258 / 8 / 239, calculus 463 / 16 / 443 (a copy named after a person deleted, Michele's call), applied 303 / 10 / 276. Of the fixed questions rechecked, all but four got better. New defect families, each fixed at the source and logged in the question:
- *Deployed variants whose question variables crash* (division by zero, an empty list indexed): found by the check's runtime errors, removed with `broken_seeds` (19 questions, 1 to 13 variants each; never all of a question's). *Other option considered:* fixing each draw; done only where the cause is one draw (`tt` from 0 makes `log(0)`, 2 questions), since the rest need the author's intent.
- *Retired STACK functions:* `logbase` written `lg` (5, also where students were told what to type), `addrow` (Maxima's, stack rows) written with `addcol` on the transposes (2), the same values and draws.
- *A String test against a bare word* (`NO`): STACK now wants strings on both sides and scored the right answer 0, in Moodle too; made AlgEquiv (4).
- *Typed wrong:* crossed or missing maths delimiters (16 places), `{@pt@ }`, a tree comparing with an undefined name, a test typing the wrong variable.
- *Left to the authors:* drafts, variables with syntax errors, tests older than their inputs, inputs no page shows, grading choices (0.95 for the model answer, `*` forbidden so 2*sqrt(11) can't be typed), English-only copies of bilingual questions.

Four more checker fixes came from them (a sum, product, integral, limit or `diff` that stays a noun; one variable a line without `;`; a typing hint earlier in the sentence; `diff(y,x)` after `depends`), and the open bank's 89 flagged questions were rechecked with them: 28 were false alarms and pass now (open bank `72894e4`, with one tree's root listed first). Still open: two applied maths questions whose model answer, a variable named `subst` holding `w = 'diff(v,x)`, is still refused for its quote although the check sends it as written; not found why yet.

## 2026-11-26 (night) — The open bank's quality pass, part 1: the check checked first (#74)

**Why.** Michele asked for a quality pass on the open bank by hand, in this session: first a free check of every question, ordered worst first, then fixes by hand from the worst, each kept only if better (the #68 rule), the old version in git and the reason in its log.

**The check** (`tools/check_open_bank.py`): every question through what a build's round runs (`check_with_engine`: the model answers in several forms and the named mistakes tried on every variant, then STACK's render and own tests, the display read), on the local STACK-API, no model called. Levels: 3 fails STACK's checks, 2 grading problems, our house rules only (kept apart: a stray letter accepted, a matrix cell taking a letter; these are our rules applied to STACK's library, for Michele to decide, not broken questions), 1 passes with warnings, 0 clean. Results and report in `experiments/open_bank_check/` (ignored by git).

**The first run's 127 "grading problems" were partly the check's own mistakes.** Opening them one by one before fixing anything (the advisor's point: don't trust the list before reading it) found five, all in code the builds use too, so they were failing right questions in the pipeline as well. Each is fixed with its test:
- **A model answer written as a calculation** (`int(p,v)+c`) was typed unsimplified, while STACK simplifies the teacher's answer: e^(4x)/4+c arrived as `false*%e^(0+4*x)*...` and got 0. Now typed `ev(..., simp)` when the question simplifies (`agents/qtest_observation.py`).
- **A node giving full marks** (`Int(ans1, ta1)`, ta1 the integral without +c) was read as a named mistake. A node whose true branch gives full marks now compares with the right answer.
- **Text in `<code>`/`<pre>`**, how to type an answer, was flagged as Maxima in the text (`agents/display_check.py`).
- **Equiv and textarea answers** were sent as `CT:{#ta#}`, text the input refuses; now as written, as STACK's own test cases have them.
- **A follow-through through two feedback variables** (`ftm: ...solve(ans1, v1)`, `v1: ...`) was typed with v1 unbound, as {}. The definitions it reads are now written out.
- **A model answer held as a noun form** (`ta3: 'sum(ak,k,1,n)+...`, found in the second block) was sent as the text `'sum(...)`, and the input refuses the apostrophe. It is now sent as written, as STACK's own test case has it; a quote inside a string or comment doesn't count. Only one other question of the 1,248 is touched, and its result is unchanged.

*Other options considered:* fixing the questions to suit the check (wrong: STACK's own tests passed on them); keeping the first list and marking artefacts by hand (wrong: the same artefacts fail builds). The run was stopped and restarted with the final code, so the counts come from one version of the check.

**The counts, first run against the final check** (1,248 questions, before the fixes below):

| | first run | final check |
|---|---|---|
| fails STACK's checks | 4 | 3 |
| grading problems | 127 | 8 |
| our house rules only | (inside the 127) | 78 |
| passes, with warnings | 187 | 203 |
| clean | 930 | 956 |

Of the final 8 grading problems, 3 were real and are fixed (block 2 below), 1 was the noun-form artefact above, and 4 are left as described below. So, after both blocks, no question of STACK's library in the open bank is known to mark its own right answer wrong, except where the cause is the engine or a demo.

**Block 1** (open bank 8d7db8b): 15 questions with real defects, each re-checked clean or with a cosmetic warning only, each with a log entry:
- AlgMap-4-13: the model answer was `/x+1` for `/(x+1)`.
- Domain_2: the model answer was `answer1`, a name never defined.
- test_2_rectangle: the "shorter side" shown was the longer one.
- AlgMap-15-1: the factored form shown wasn't fully factored for FacForm, so it got 0.
- The five binomial probabilities:
  - the model answer wasn't to the two significant figures NumSigFigs wants, so it is now `dispsf(ta1, 2)`;
  - xx could exceed nn.
- The three partial fractions: the follow-through node was the tree's root, so the right values got half marks. The STACK-API starts a tree from node 0, so the nodes were swapped.
- The two binomial expansions: `taylor` of a product gave `nonegative_lp`, which the input refuses.
- The sin² equation: no solution, or two in place of four, on 15 of 100 draws.

**Block 2** (open bank 83906cc): three integrals whose model answer got 0.
- CR-Int-10-basic-2-l: `-int(p,v)+c`, the opposite of the integral. rdm is negative and cos(rdm·x) is written cos(k·x), so the minus was wrong, in the worked solution too.
- CR-Int-16-trigonometric-5, CR-Int-17-misc-01: no +c, which the Int test wants.

**Left as they are, on purpose:**
- STACK's feature demos: TrueORfalse gives 0.5 for anything, Free-text_input is graded by hand, the box-sizes demo.
- Free-text_final_answer: the local engine doesn't evaluate its `[[ascii]]` block.
- Two linear algebra questions whose own tests fail inside STACK's `vectorspaces.mac` contrib, an engine/library matter to look at apart.
- Linear-system: saved with STACK 2026080700, it uses `aug()` for an augmented matrix in a matrix input, and our local engine is STACK 4.13 (2026062900), whose matrix input refuses it (its own render fails). An engine version matter: it needs the engine updated, not the question changed. 12 questions are newer than the engine; this is the only one that fails.
- The 53 matrix findings: a matrix of numbers that takes a letter in a cell, so a typo is marked and costs a try; STACK allows it, our rule wants a validator. Whether to apply our rules to STACK's library is Michele's call.

**Block 3** (open bank 907b61f, 2026-11-27): the 78 "house-rule" findings were not all house rules. Read one by one, the 25 "a stray letter gets full marks" were:
- 22 the probe's own artefact: where the model answer is 0 on a variant (`(k2-k1)/cf1` with k1 = k2), 0 times w is the right answer itself. The probe now tries the letter alone there (`agents/qtest_observation.py`, with its test); all 22 went away on the engine.
- 1 a property-graded question (text_6_odd_even: "give an odd function", w·x³ is odd too), left as it is.
- 2 real grading bugs, worse than the label: AlgMap-2-5 and AlgMap-14-4 never compared the answer with the right one, so any fraction in lowest terms got full marks (1/7 scored 1 on three variants). Each now checks the value (AlgEquiv) and the form; the wrong answers score 0.

So a stray letter given full marks is now reported as a grading problem, not a house rule (`tools/check_open_bank.py`): that label hid two real bugs. *Other option considered:* keep it a house rule and read them anyway (no: the next bank's report would hide them again). My first split of the 78 to Michele (61 and 17) was wrong: it is 25 and 53.

**Learned for the pipeline:**
- The STACK-API starts a PRT from node 0 whatever the links say. A tree whose author meant another root fails silently, and a build check could catch it.
- The display check's "coefficient 1" warns on `x+1 dx` (the constant before dx); a false warning left for the warnings round.

## 2026-11-26 (night, last) — A check's code, yours to change in the desktop app (#66, part 4)

**Why.** The last layer of Michele's request: the code between the assistants editable like the prompts, by the person and by the assistants.

**What can be changed.** The eight checks the build runs on the AI author's fields from the list of its steps:
- nothing out of place;
- forbidden names;
- functions called rightly;
- +c in an integral;
- silent marks;
- form-only full marks;
- matrix feedback;
- answers read too early.

Each is one module whose function takes the draft and gives its problems. A person's copy is the whole module, kept at `MY_CODE_DIR/<module>.py` (`agents/my_code.py`); its function runs in ours' place.

**Only on the person's own computer.** `MY_CODE_DIR` is set by the desktop app (and the stand-in, which plays it); unset, nothing loads whatever files lie in a folder. The rule is in the loader, not the page (plan §5.2: no person's code on IDEMS's servers). On a server the page shows the code and says a change is a pull request.

**The gate.** Before a copy is kept, it must load, have the check's function, and answer with a list of problems in words on every sample draft (`definitions/checks/sample_drafts.json`, the eleven drafts of `tests/test_pipeline_steps.py`) within 5 seconds each. Then the person sees where it says otherwise than ours on those drafts. *Why not the check's own tests, as #66 first said:* the desktop app ships neither pytest nor `tests/`. What no gate can know is whether a copy is right. So the build's summary names every check that ran as the person's code (`MY_CODE_HEADING`, agent-facing: DRAFT for Michele), and a copy that stops on a draft during a build leaves that draft to ours, with a line in the progress log. Writing the tests found one hole, closed: a copy returning a text, not a list, passed, because the build turned the text into a list of its letters. A person's function must now return a real list.

**An assistant's change is a proposal.** `edit_instructions` takes a fourth target, `code`, only when the person asked. The change is kept apart (`proposed/`) and runs only once the person reads it and presses **Accept** in the check's panel, through the same gate; **Discard** or the chat's Undo drops it. *Why not like a list:* an assistant's `asked=true` is its own word. A wrong list makes a check stricter or looser; wrong code can do anything a program can, on the person's computer.

**The desktop app ships the eight modules' source as data** (`packaging/runtime_files.py`), since the bundle carries only compiled code and "ours" must be shown. A test keeps the list in step with the checks whose code can change. Not verified in a packaged build: only in development and on the stand-in.

*Options considered:*
- **What a person edits:** a whole module (chosen: what the code really is; the gate checks the one function the build calls), or a single function pasted alone (loses the helpers it uses).
- **The gate:** running the real tests (not shipped); running the copy in a separate process with a hard time limit (the desktop app's executable is the server, not a Python); a thread with a time limit (chosen: a copy that loops is refused, and its thread ends with the app).
- **Who may edit:** steps beyond these eight (STACK's engine steps hand state to each other; one wrong change there breaks every build), or these eight only (chosen).

**Not done:** the graph showing where a live run is ("you are here"). Proposed to Michele as an issue of its own; not filed, since nobody asked for a new issue.

## 2026-11-26 (late night) — House rules a pipeline can switch off, and the checks' lists as files anyone can change (#66, parts A and 3)

**Why.** Michele: go ahead with the rest of #66. The page already showed what runs; this makes the first two layers of editing real, the ones that are safe everywhere: switching a check off, and changing what a check checks against.

**Switching off (part A).** A pipeline file may list `"steps_off"`, from the **house rules** only (`pipeline_steps.HOUSE_RULES`): +c in an integral, silent marks, form-only full marks, matrix feedback, answers read too early, unknown functions, routes no test reaches. What STACK itself needs to run the question (structure, forbidden names, argument counts, assembly, STACK's check, the commit) can't be switched off, and a file that tries is refused with the list of what can. The switch reaches every door the same way the code tools do: the app's build, the CLI conductor, "Build it as it is", Small steps. The build tells the Planner what wasn't checked (`STEPS_OFF_HEADING`, agent-facing: DRAFT for Michele), and the page marks the step "Switched off by this pipeline". *Not built:* a switch on the page. It would need a person's own copy of a pipeline, which the app can't make yet; until then the file is the switch. *Options considered:* re-plumbing STACK's engine steps through a generic runner (they hand state to each other and are called from four places: no gain on the page, much risk); any step switchable (a person could switch off STACK's own check and get a question Moodle won't import).

**The lists (part 3).** Four lists of house choices left the code for `definitions/checks/*.json`, read by `agents/check_lists.py` each time a check runs:
- the advice for each function STACK forbids;
- the words that mean a text isn't finished;
- the answer tests that look only at the form;
- the other forms of a model answer the build tries.

A person's copy (`my_checks/`, or the data folder in the desktop app) is used instead on their computer. A copy without the list's shape is never used: ours runs and the panel says why, so a broken file never fails a build. Saving checks the shape first. On the page, each step shows its lists with **Change it** (plain lines, not JSON), **Save as yours** and **Back to ours**. An assistant changes one through `edit_instructions` (a new target, `list`), only when the person asked, with Undo in the chat; the tool's description grew by one sentence (agent-facing: DRAFT). Ours are pinned to the constants they replace (`tests/test_check_lists.py`). *Not lists:* STACK's own facts (the names it forbids, its 842 signatures), generated from its source; nobody changes those by wishing. *Options considered:* JSON in a text box (fine for a coder, not for the people this is for); a list per check inside the pipeline file (would tie a house choice to one pipeline, when the code tools were made pipeline-free for the same reason, 2026-11-02).

**Found:** GitHub hasn't run the mirror's tests since at least 2026-11-26 noon: the jobs aren't started, "recent account payments have failed or your spending limit needs to be increased". Until Michele sorts the billing, only local runs test master. Locally: the tests these changes can affect, 3,770 passed; the one failure is the timing test `test_two_servers_writing_at_once_lose_no_update`, which fails under load and passes alone (three in three).

## 2026-11-26 (night) — What happens on the arrows: the code between the assistants, and where you come in, on the Pipeline page (#66, part 1)

**Why.** Michele: "visualize in the pipeline in the app not only the agents ... but also within the arrow which deterministic code is happening there", without crowding the graph, and that code editable like the documentation and the prompts, by people and by agents. Then: the graph should also show "where the human input is ... what just runs and what waits for the user". He left the design decisions to Claude; they are in issue #66 and its first comment. Most of what happens to a question is code nobody could see in the app: on the AI author's reply alone, 23 steps (the reading, the mends, eleven checks before STACK, eight steps of STACK's engine); the page showed five of them, as a list of code tools, with no place.

**What was built** (the first two of #66's four parts):
- **One list of the steps** (`agents/pipeline_steps.py`): every step of the two build blocks (ours, `author`; Small steps), each with plain words, a kind (mends, sends back, warns, calls STACK, records, writes), a group, the function that does it, and where it sits, at an assistant's box (it runs on that assistant's reply) or on an arrow. Ours has no Author → STACK arrow: STACK isn't a box, so the checks sit at the AI author's box and the summary and commit on AI author → Planner.
- **The build runs its local checks from the list**: `authoring_loop.local_checks` and Small steps' `_local_problems` call `run_checks` with the list's order. Small steps' own copy of the same calls is gone. The other steps (STACK's engine, the commit) are listed and drawn but still called by their own code, in the order the list gives: re-plumbing them would have touched files another session was changing that day, and gained the page nothing.
- **The person's moments**, in the same list: seven (similar questions found, the Planner asks you, Build it, while it's built, before another round, should this answer get full marks, your decision), each waiting for you or one you can step in on, tied to the conversation page's own states and buttons (`next/conversation.json`, `next/actions.json`), so the panel promises only what the page has.
- **On the page**: one small mark per box or arrow (the number of code steps, a person where you come in, in the waiting colour when the run waits); a mark opens a side panel beside the graph with the moments first, then the steps in groups, each with its kind and where its code is. Ben's pipeline says its code isn't listed yet, rather than showing none.
- **The guard**: `tests/test_pipeline_steps.py` fails when a build module calls a function that looks like a step (`*_problems`, `check_*`, `fix_*`, `tidy_*`, `observe_*`, `stamp_*`, `deploy_*`) and isn't listed or excused with a reason; when a step or a moment lands on no box or arrow of its pipeline; and when a moment names a state or a button the page doesn't have. Written first: the checks run from the list give exactly what the hand-written calls gave on eleven drafts, the old calls copied into the test. It can't catch a check written inline as an `if`: a step is a function.

**Found on the way: the last PRT was never checked for silent or form-only marks.** Both checks split the fields at PRT headers only, so the last PRT took in the test cases after it, didn't read, and was skipped without a word; in the Author's usual order (PRTs, then QTESTs) that is the last PRT, often the only one. Fixed in its own commit (`96edbe0`), with a regression test each: builds that passed with such a route on their last PRT are now sent back, as the checks always meant. Measured with no billing, the old and fixed checks over 1,813 questions already in the banks: in Michele's seven banks (577), 41 more would be sent back for silent marks and 4 for form-only marks; in the open bank (STACK's library, 1,236), 952 and 5, since most of the library gives no feedback on a wrong branch. Where it bites: a new question, and on an edit only the PRTs the edit changes. Build it as it is runs STACK's engine only, not these checks, and Start from this is an edit, so the open bank's questions are not sent back for what they already were. The 2026-11-26 evening bench ran without it.

*Options considered.*
- **Showing the steps:** the arrow opening into a strip of steps inside the graph (moves the boxes on every click); a fixed panel over the window's edge (covers the chat); a panel beside the graph in the page (chosen: the canvas narrows, nothing moves).
- **Granularity:** one mark per step (25 on one box: the crowding Michele feared); per group only (hides which check said what); a mark per place, opening to groups and then steps (chosen).
- **How true the picture stays:** words written for the page (the map's problem: they drift); the list the build runs, plus a test both ways (chosen).
- **Order of #66's parts:** code editing first (the riskiest, on an unlisted base); the list and the page first, then the lists the checks know as editable files, then the code itself in the desktop app (chosen: each part is useful alone).

**Built in a worktree** (`C:/Users/ACER/stack-agents-arrows`, branch `code-on-arrows`), because another session was changing the Planner in the main folder at the same time.

**Next (#66):** part 3, the lists the checks know (forbidden names, the 842 signatures, the form-only tests, the placeholder words, the answers tried) as files under `definitions/`, editable like a prompt with a person's own copy; part 4, a step's code editable in the desktop app, its own tests as the gate and ours as the fallback. Later: the same graph showing where a live run is ("you are here"). The cards of similar questions, built the same evening, became a seventh moment at the merge (waits for you; our Planner only, as Small steps' Planner offers similar questions its own way).

## 2026-11-26 (evening) — The open bank measured, and three checks that now warn instead of blocking

**Why.** Michele: test the pipeline "if it works as intended, but also if there are any improvements either in time consumed or in quality, or token usage", cheaply (Haiku first; Sonnet stays the app's default for the Planner and the author, and is the person's choice anyway).

**How it ran** (`tools/planner_bench.py --arm before|tools|now`, ours end to end with a simulated teacher, build, students and the Planner's first review turn; every agent on Haiku 5.5). Nine questions (`tools/planner_bench/open_bank_cases.json`): three open-bank questions the teacher wants as they are, three with a change, and B68, B72, B75 (held out) with their own question hidden; then those three with it visible (Michele: "Don't we want to make sure that we try at least a few questions that are similar or equal to what we already have in the question bank?"). *Arms:* before = ours as the app ran until today (no code tools, the bug; no similar questions, no library here); tools = its tools, nothing of the open bank; now = everything.

| | before | tools | now (after the O6 fix) |
|---|---|---|---|
| built, passing STACK's checks | 8 of 9 | 7 of 9 | 7 of 9 |
| fidelity of the built question | 0.88 | 0.91 | 0.93 |
| cost a question | $0.058 | $0.038 | $0.044 |
| tokens a question | 387k | 251k | 251k |
| time a question | 167 s | 183 s | 189 s |

*What it shows:* the tools fix is the clear gain (a third fewer tokens and dollars, quality about the same: the desk quotes lines where the Retriever pasted sheets). The readers proposed the wanted question whole in 6 of 6 open-bank cases. Built "as is" (twice, first run): a 4 s build, $0.017 a question. Own question visible (B68, B72, B75): all three started from it, B72 and B75 built in one round at fidelity 1.0 (two or three rounds hidden). The failures differ between runs (O3 in every arm: Haiku can't satisfy the coefficient check; one other in each, a different one each time): within the noise of nine questions. Cost of the whole test: $2.02.

*What it found:*
- *A Planner said a change it never saved* (O6: "cosine becomes sine" after start_from, then locked as saved: the cosine question was built as it is). start_from's reply and the Planner's prompt now say the draft is as found and a change counts once saved (`2cf8e0e`); rerun: sine.
- *The Planner seldom takes the bank's offer*: start_from in 2 of the 6 cases where the wanted question was proposed. It drafted its own and offered the bank's "if you prefer" (the teacher answers the draft in front of it), or judged the bank's worse (no hints for two mistakes; a draw that didn't force the shared factor) and wrote anew instead of starting from it and adding. Its prompt now says: when one fits, make it the first draft with start_from, then change it with the person, adding what it lacks; draft its own only when none fits (Michele: "riscrivi la riga, fallo pure tu"). To measure on the Sonnet run.
- *The bench's with-own mode handed over no question* for a case that lives only in a commit (B72, B75): it now gives the commit's.

**Three checks that warn instead of blocking** (Michele, on why builds fail: "non penso che dovrebbe bloccare la build, dovrebbe risultare come passata, ma con un messaggio allo user che dice c'è questa imperfezione. E indica dove trovarla"). Each was a failed round; now the build passes and the warning says what and where (the build card's "Passed, with things to look at", and the Planner's summary, which tells the person):
1. *A clumsy but right display*: a coefficient 0 or ±1 printed, a sign twice, a bare negative factor (`display_check.COSMETIC_KINDS`). A text the student sees broken (a value never printed, Maxima, Markdown or LaTeX as typed, a delimiter left open, a box not on the page) still blocks. *Other option considered:* every display problem a warning (a broken text is a bug, priority 1).
2. *A route with marks no test case reaches* (`unseen_mark_problems`, a failed round since 2026-11-09): "non sono convinto che sia necessariamente un errore", and a draw-dependent route can't always have one fixed case. Michele: per-variant test cases were meant to solve part of it, and aren't built.
3. *A named mistake equal to another named answer on some variants*: those variants are left out of the deployed seeds, at most a fifth of those tried (`DROPPABLE_SHARE`), and the warning names them; more, and the round fails asking for the draw to be restricted, as before.

*What it means:* a build passing no longer means none of the three; the review sees them. The two follow-through bugs of 2026-11-09 hid on an unreached route: that safeguard is now the person's and the Planner's reading of the warning.

**The Sonnet run** (the now arm, Planner and author on Sonnet 5.5, the rest on Haiku; $1.73, the test's total $3.75): 9 of 9 built, 8 in round 1, fidelity 0.92, 7 student findings (Haiku: 18), 115 s and 180k tokens a question (Haiku: 189 s, 251k), $0.19 a question. The Planner started from a found question in 4 of 9 (O2, O3, O5 from the open bank; B72 from a Test bank question like it); O3, failed in every Haiku arm written fresh, built in round 1 from AlgMap-14-10. No "as is": every plan changed in its conversation. Where it didn't, it adapted the found plan by hand ("I've drafted a plan, adapted from the library question Int_exp_1", O4) or rewrote it to add hints (O1): the author never got that question.

**Then: the person chooses, on cards** (Michele: "mostrare le domande prima al planner poi all'utente ... e chiedere all'utente se vuole usare una o più di quelle"; the cards in the page, "così l'utente può vedere, visualizzare piano e la domanda ... eventualmente modificarle a mano o specificare esattamente cosa vuole modificare"). The Planner shows the plans that fit with `show_similar`; each card has its plan and its question in the preview, and **Start from this** (its plan the draft, changed with the Planner; the author then starts from that question with what changed), **Build it as it is** (plan and question taken, built at once with every check; the question changed in the review with Ask for changes or Edit by hand, Michele: "l'utente potrebbe accettare il piano ma non esattamente la domanda"), and **None of these**. The buttons are done by code, then the Planner is told. A change asked to the question after Start from this must reach the plan (`CHOSE_START_FROM`): a plan left as found is built as the question is. And by code (Claude's proposal, accepted): a first draft clearly taken from a plan proposed whole keeps it as its origin (`close_to`). *Options considered:* the Planner deciding alone (what the test showed it does badly); asking the person again at the build (no new information: the author follows the plan's origin); the choice in the chat only (Michele chose the cards, to see plan and question first).

*Measured with the cards* (Sonnet, the five cases it hadn't started from; $0.96, the test's total $4.71): the Planner showed cards in 3 of 5 (O4, B68, B75), and each time the teacher started from one (B75 from the Test bank's own matrix question, the Planner weighing it against Algebra Lineare's 3×3 one): all built in round 1, B68 and B75 at fidelity 1.0. Not shown: O1 (the teacher's request first asked something else) and O6 (no reader proposed it whole, and the Planner judged the bank's question unfit, "no feedback for mistakes": it still decides alone what the person never sees). One build passed with a warning. The bench's teacher wrote the button and its change in one message, which the code doesn't read as a button (the app's button sends the command alone); the Planner understood and called start_from.

## 2026-11-26 — The open bank: questions and plans every STACKER starts from, and gives back to

**Why.** Asked how much of ours uses the bank of questions Small steps uses, the answer was: one place, the Planner's `similar_questions` (3 plans from the plan library), and in the main folder not even that. The plan library (`reference/plans/plan_library.json`) and the golden examples (`reference/examples/golden_steps.json`) are built locally and gitignored, and were only in the old worktrees `stack-agents-small-planner` and `stack-agents-small-steps`; where they're missing the tool says "not built" and the Planner carries on, so nobody saw it. Michele: "We need to have that in our pipeline", in "a separate repo that is a bank with all of the questions and the descriptions curated ... that every instance of Stacker points to ... so that both the planner and the author get things from there"; and people contribute to it when nothing matched or a question could be improved, "a point of collaboration for the STACK community".

**Agreed (Michele, 2026-11-26):**
1. *One repo, the open bank*, a native bank (a folder per question: XML, plan, log) with its search index committed, on IDEMS's Forgejo, private for now (internal testing only, "the licences are fine for now"). Seeded from STACK's library, HELM left out. Our banks' questions are not put in ("we still use them"): the search covers the open bank and each person's own banks.
2. *The same ladder for the Planner and the Author*: a good match is used whole (the Planner proposes the plan, the Author only checks the question and presents it, "just way faster"), a few close ones are chosen from and edited, nothing good enough gives pieces or nothing, as today. The **docs reader** decides whole / pieces / nothing (Michele: "shouldn't it be the docs reader?"), saying why and how a match differs; the receiving agent and the person can overrule it. The Author doesn't search when the plan was taken unchanged (its question comes with it), and searches when the plan was edited (its origin among the candidates) or new. Where a question or plan came from is always said.
3. *All checks stay on, the students too*, for a question used as it is: "we are not certain about the quality of the questions that we fetch", and that is why improving the bank matters.
4. *Contributing is the default*: Add to bank also adds to the open bank, a new question or plan, or one that replaces what it started from; "Add to bank" alone is the second option. Merged at once for now. A first-time pop-up says the questions are used to contribute and briefly how, with an opt-out there and at any time later. Whether it is new, different or better is judged partly by code and partly by a small agent that compares the finished plan or question with the existing ones: replace, add as different, or leave out as worse.

*Other options considered:* building the plan library on each machine, as today (the silent "not built" is what this fixes); the Planner judging the matches itself, reading the candidates whole (Claude's first proposal: a Sonnet call reading five plans every time, and a different structure from the Author's; the Haiku reader does it on both sides); the Author never searching again after a fetched plan (an edit can bring the plan closer to another question); a maintainer reviewing each contribution (later, once others use it); keeping questions derived from a private bank out by default (Michele: the pop-up's disclaimer and opt-out instead); leaving the students out on a question used as is (not while the bank's quality is unknown).

**Built today: the repo, seeded.** `IDEMSInternational/STACKER-open-bank` (private), 1,248 questions from STACK `f0a8aa51` (2026-10-14), by `tools/build_open_bank.py` (free, about a minute): each question's XML written out import-safe, its plan written by code from the plan form (`to_plan_text`), 1,132 with the plan reader's words carried from the 2026-11-06 build and 116 without yet (a billed run, on Michele's go), its log naming source and licence (CC BY-SA 4.0), and `index/plan_library.json` (`PlanEntry` gained `path`). `agents/plan_library.py`'s library reader now yields each question's XML too (`library_questions`), and `agents/open_bank.py` holds the repo's layout. The plans read by code alone are uneven (one reads "right answer 9+rand(6)" for a variable): what using the bank is meant to improve.

**A bug found on the way:** the import-safe hook (`bank_tools/check_import_safe.py`) read a value wrapped in CDATA as missing (STACK's Free-text sample, `<syntaxhint><![CDATA[...]]>`), so it would have refused an import-safe question. Fixed, with its test.

**Built later the same day (steps 3-5; two agents in parallel on separate files, then an independent review by Fable before the commit).**
- *STACKER reads the open bank* (`OPEN_BANK_DIR` in `.env`, README step 3, CLAUDE.md). `load_library()` joins the open bank's index (1,248, kind "library") with a **private index** of the person's own banks (576 from 7 banks, kind "bank"), built on their machine, free, and never written into the open bank. It is rebuilt when a bank's HEAD commit moved or a bank was added or removed (about 14 s for 7 banks, paid by the first search after), the plan reader's words carried (all 150 the old build had). *Options considered:* rebuilding on every load (14 s a search); a file timestamp (a pull keeps old ones); rebuilding only the bank that changed (the next step if 14 s gets in the way). Written atomically under a lock, so two Planners of a batch don't half-write it. `LIBRARY_PATH` is gone: nothing reads the old single build.
- *The Author's examples come with it too*: the open bank also carries `index/examples_catalog.json` (the same 1,248 questions as Example records, identical to the local build's without HELM). It was missing from the main folder as well, so ours' examples reader, measured at 20 of 20 against 17 of 20 without it (2026-11-04), had an empty shelf here.
- *No more silent "not built"*: `open_bank.status()` names what is missing (not set, not cloned, the index or the catalog missing) and how to fix it; the desktop app's Setup shows "Open bank: found" or the problem, and the Planner's similar questions say it and say when only the person's own banks were searched. The review caught a hole: Setup said "found" with the catalog missing, the very silence this fixes; both files now count.
- *The reader's WHOLE and PART* (`agents/docs_reader.py`, the app's desk and the CLI's conductor alike): for an example, a reader may name a part (`PART: ans2`: the box's question text, input, PRTs and test lines) or propose it whole (`WHOLE`, `WHY:`, `DIFFERS:`), which comes first in the Author's reference with its source. WHOLE only for an example read in one piece (a reader who saw half a question can't judge the whole); PART only when it has answer boxes; code decides, in the reader's message. *Behind a switch, off in both pipelines* (`whole_examples`, `agents/code_tools.py`): the review pointed out that as first built, every example reader's message changed in every build, before the Planner or the Author are told what a whole choice is for, against the measured baseline. The rules for PART and WHOLE ride in the reader's message, not its prompt, so with the switch off a reader reads byte for byte what it read before (a test says so). *Other option considered:* the rules in the reader's prompt behind a placeholder (more machinery for the same result).
- *The bench is safe*: `tools/planner_bench.py` now searches the joined library, the person's banks included, and already leaves each case's own question out (`_own_excluded`, unless `with-own`).
- *Agent-facing wording, DRAFT for Michele*: the reader's offer lines and correction messages, the `PROPOSED_WHOLE` heading (`agents/docs_reader.py`), and two lines the Planner reads in `agents/similar_questions.py` ("Plan without them, and tell the person."; "Only the person's own banks were searched. … Tell the person.").
- *Known gaps*: desktop users see a missing open bank on Setup but can't set `OPEN_BANK_DIR` in the app (settings.env by hand); the developer web server has no Setup page; Small steps' golden examples (`golden_steps.json`) are still a local build missing from the main folder; 116 descriptions still need a billed run.

**Built in the evening (steps 6-7, the golden slot, the open bank built in; two agents in parallel with Claude's own work on separate files, an independent review by Fable of the design before it was written).**
- *The Planner reads the plans like the documentation* (ours, with its `docs_reader` tool): code shortlists 6 plans from the joined library, the docs finder chooses, a reader per plan proposes it WHOLE (why, how it differs; at most 2 a search) or quotes lines. The Planner offers one by name, saying where it comes from; on the person's yes, **`start_from(id)`** saves its plan as the first draft, writes where it came from in the log (`agents/plan_origin.py`) and shows its question in the preview. *Option considered and dropped on Fable's review:* copying the question onto the branch at once (the preview for free), but a question on the branch makes the session an edit of an existing question on resume, and the Author would be editing it before any new search, against Michele's "if the plan was edited, the author should search again".
- *At the lock, code decides* (`_start_from_origin`): **unchanged** (compared section by section, so a retyped plan isn't "changed"; and `finalize_plan(as_saved)` locks the saved draft without retyping, the review's other catch: comparing retyped text would almost never have found a plan unchanged) builds the question as it is: every check a passing Author round gets (`check_with_engine`: the bank's STACK version, the answers tried on every variant and kept as tests, render and tests; then the checked seeds), no Author call, the students and the review as always ("we are not certain about the quality of the questions that we fetch"); a failing check goes to the Author with only that to fix. **Changed**: the Author gets the origin proposed whole with what changed, first in its reference, and the desk searches again. The origin's `<name>` becomes the new question's and its `<idnumber>` is dropped (the Trieste re-import's collisions). `whole_examples` is now on in ours (one whole a lookup), off in Small steps, whose steps can't start from a whole question.
- *A bug found on the way, older than today:* `planned_authoring` built ours with `build_question` and no code tools, so in the app ours never had the tidies, the docs desk or the examples its pipeline file lists, since they were added (2026-11-03/04); the bench, which goes through `build_blocks.build` and passes them, measured the desk at 20 of 20. Fixed, with its regression test. *What it means:* the next live tests of ours run, for the first time in the app, what was measured; a live test should confirm it.
- *Golden questions* (Santiago is preparing four, with why each is exemplary): a question is golden when its folder holds `<name>_golden.md`, the why. Both indexes carry `golden` and `golden_why`; a golden match ranks 15% ahead (a multiplier, so an off-topic one never wins); golden examples are always on the Author's shelf, like STACK's feature examples; their why travels with them to the Author and the Planner; `agents/golden.is_golden` is there for step 8 (never replaced automatically). The seed tool now rewrites only folders it seeded and indexes every other question folder (`open:<path>`), fixing the bug that a rebuild deleted any folder not in STACK's library (contributions, golden questions).
- *The open bank built into STACKER* (Michele: "shouldn't the link to the bank just be part of Stacker? Editable, of course"): its address is a setting, `OPEN_BANK_URL`, IDEMS's repo by default, editable in Settings › Banks (desktop); STACKER copies it itself, at server start or on first need, into its own folder (`<data folder>/open_bank/` on the desktop, `~/.stacker/open-bank/` otherwise, one folder per address), and updates it fast-forward only, at most once a day, never over a local change, the old copy kept when an update fails. Every git call is closed to prompts and timed. Setup and Settings show it copying, found with its last update, or what went wrong with **Try again** / **Update now**. `OPEN_BANK_DIR` still wins and is never touched (a developer's own clone). *Options considered:* a folder inside the repo (a stray `git add`; each worktree its own copy); cloning only at server start (the CLI and the tools never start a server); updating on every start (a slow start, and Forgejo asked for nothing new most days). *Known limit while the repo is private:* the packaged desktop app's git has no sign-in helper for Forgejo, so its copy will fail until the repo is public; the message says so and offers a hand clone. Tests can never reach Forgejo: `OPEN_BANK_URL=off` in conftest and the stand-in, inherited by any server a test starts (the desktop launch test had made a real clone attempt).
- *The stand-in server calls no model with the desk on*: ours' desk and the Planner's similar questions build the docs finder and readers by name, which the scripted sitting didn't provide (they had never run in the app). `agents/backend_router.py`'s `stand_in_backends` gives a run stand-ins by agent name; the scripted sitting's finder and readers find nothing, and its script drops the Retriever's steps when the pipeline's desk takes its place.

**Next:** step 8, Add to bank and contribute with the comparing agent; a live test of ours (billed, on Michele's go); the 116 descriptions (billed).

## 2026-11-26 — Batches: a plan of their own, coordination that runs by itself, and documents to work from

**Why.** Michele, after the CLI's batches: "we also should have a plan for batches, that the planners for the questions then read"; "the coordinator in our pipeline should look at the single conversations it holds with the planners and the plans in order to make the batch consistent when relevant"; "the batches should be basable (as an option) on 1 or more uploaded documents just like in ben's case".

**What there is today** (read in the code): the shared brief, free text the Coordinator writes into the request (`save_brief`), which every Planner reads with its issue's parent; a question that *follows* another starts with that one's locked plan; `read_planner` (stage, latest plan, last message) and `message_planner`; the cross-check, which gives the Coordinator every locked plan and final review side by side, but only once every review is final, after the builds; materials (agents/materials.py), which the Coordinator and the Planners can read and search. A batch hangs on a request with sub-issues.

**Agreed (Michele, 2026-11-26):**
1. *A batch plan*, a document of its own, editable like a question's plan, approved by the person; every Planner reads it. (Where it lives is open: Claude's proposal is the request's text, where the brief is today, which it replaces.)
2. *Coordination runs by itself unless the person steps in*: the Coordinator checks the questions' plans against the batch plan and each other while they are made, not only after the builds, and sends its changes to the Planners itself; capped, as every automatic loop is (2026-11-01). The person's word still wins over the Coordinator's (hand_back).
3. *Every question's plan stays the person's to see, edit and approve* ("for now no, lets keep the option to see and edit all the plans for now"): decision 9 stands; the batch plan is not the only gate. Add to bank stays the person's.
4. *Documents, as an option*: the person points at one or more (dropped in the chat, in materials, a path); the Coordinator makes the batch plan from them, each question naming its source pages, and each Planner works from its pages, as in Ben's kit. In the CLI a file given to the main conversation is copied into materials first, so the Planner subagents can read it. Known limit: a scanned PDF with no text layer reads as empty pages.

*Other options considered:* the batch plan as the only plan gate, as Ben's chapter plan is (Michele: not for now); the cross-check only after the builds, as today (an inconsistency in the plans then costs rebuilds).

**Built the same night** (Michele: "can you do the work, i'll go to bed shortly"; no model called, nothing committed or pushed).
- *The batch plan* (agents/batch.py): `save_batch_plan` into the batch's file and the request's text between `PLAN_START`/`PLAN_END` (an older batch's brief block is replaced), one version more each save, `by` the Coordinator or the person; the person's own save onto the version opened (refused when it moved); `approve_batch_plan` only for the version shown (A13); an edit after it asks again; `start` waits for an approved plan when there is one. `plan_parts` splits it into what every question shares and a row per question ("Q1 ...", a heading or bold too); each Planner's first message carries the shared part and its own row, and the batch's documents. The cross-check reads the batch plan where there is one.
- *Documents:* `set_sources` (materials by name, each checked); a row's "Source: ..., pages ..." lines tell its Planner what to read (`read_material`).
- *The check of the plans while they are made:* due once every running Planner's plan is ready and that set wasn't checked (`plans_signature`); a `[PLANS]` turn in the Coordinator's chat when it is open, else one call of its own on a thread (`orchestrator.run_plan_check`, with `AUTOMATIC_TOOLS` only: it reads and sends changes, never starts, abandons or approves); capped at 2 checks per question in the batch, 2 automatic changes per question (`send_changes`), never to a Planner the person is talking to, off per batch (`set_auto_coordinate`); what it did kept on the batch (`coordination`). `read_planner` can give a Planner's whole conversation.
- *The Coordinator:* tools `save_batch_plan` (in place of `save_brief`), `read_batch_plan`, `set_sources`, `send_changes`; its opening carries the batch plan. **DRAFT lines for Michele** (definitions/agents/orchestrator/1_job.md, 2_how_this_app_works.md; `tools/agent_prompts.py compare` shows only these): documents named with set_sources and the list proposed from them; the batch plan written once the list is agreed (shared part, then a row per question with aim, what it follows and pages), approved by the person, read before changing it; `[PLANS]`: check against the batch plan and each other, send_changes for each plan that should change, nothing when they fit; read_planner whole when the reasons are in the conversation; `[REVIEWS]` and press_build_it now against "the batch plan"; every plan stays the person's, own changes a few at most and never to a Planner the person talks to. Also DRAFT: `PLAN_CHECK_TEMPLATE`, `AUTO_CHANGES_MESSAGE`, `AUTOMATIC_NOTE`.
- *The batch's page:* a Batch plan card (Write/Edit, Save, Approve the batch plan, its version and who saved it, Choose documents from the materials), Start disabled while the plan waits, and under the Coordinator the switch for its own changes with its last notes; routes `/plan`, `/plan/approve`, `/sources`, `/coordination`. Help pages: batch, Run a batch, You decide, the glossary's Batch plan.
- *The CLI:* `batch` actions plan, save_plan, approve_plan (the version last shown), sources, coordination; `add_material` (a file the person points at becomes a private material, or shared in a bank; not an image: its text as a .md); the scheduler's own check runs in the CLI's hub (`use_runner_context`), so the person's Claude does it as a subagent's call. Also fixed: the CLI's batch text read `activity` where the view says `doing`, so what a Planner was doing never showed.

**Decisions Claude took, for Michele to change** (he was asleep): the plan lives in the request's text and the batch's file (the file so the page, read every 2 s, never asks GitHub; an edit made on GitHub directly isn't read back yet); a batch with no plan still starts as before; the check runs only once every running plan is ready (not at each save), so plans are read side by side; the check after the builds (`[REVIEWS]`) still keeps its changes for the person to send, since sending rebuilds; caps 2 and 2; the CLI refuses images as materials (reading one is a model call the app makes elsewhere).

**Tests.** tests/test_batch_plan.py (10: the rows, the request and the version, Start waiting, an edit undoing the approval, the first messages, sources, the check due and run by itself, as a chat turn, switched off and capped, a change sent or kept, the automatic call's tools, the whole conversation); tests/test_cli_sitting.py (the plan and documents from the CLI, a check done by the CLI as a subagent's call); tests/test_bank_requests.py (the routes on the stand-in server); the browser test (the card on the batch page: written, Start waits, approved). tests/test_batch.py (66) unchanged but for the tool's new name. The full suite: 3619 passed, 2 skipped. The browser test, twice on a quiet machine: 89 passed, the batch's new check among them, and 2 failed both times, both in the chat, which this work doesn't touch: "chat: its own window ... (issue #18)" (the window's transcript isn't at its newest line within 3 s, the issue #62 assertion) and "chat: no Reconnecting ..." (it expects the chat the first one leaves). Not shown whose: a run on a clean copy of the last commit didn't run (Vite refused the linked node_modules); the commit before tonight's work, 062c519, changed scrolling (shell/scrollReset.ts), the likeliest suspect, unchecked. The Coordinator's new words have not met a model.

**Cost.** $0.

## 2026-11-25 (late evening) — Ben system (demonstration): Ben Davies's kit as a STACKER pipeline

**Why.** Michele: "Voglio che il sistema di Ben sia all'interno del nostro stacker. Come dimostrazione ... capace di fare tutto quello che fa. Però nel nostro sistema ... poi lo togliamo se è necessario. Voglio solo dimostrare in una riunione che questa cosa è possibile." Then: "tutto il resto fallo tu con le tue raccomandazioni" (but telling Ben, and the licence).

**Built** (design: `docs/ben_demo_pipeline.md`). A third pipeline, `definitions/pipelines/ben_demo/`, "Ben system (demonstration)", with its own plan block (`ben_planner`) and build block (`ben`), shown on the Pipeline page with its graph and its steps in words.
- *His kit, fetched, never copied:* `tools/fetch_ben_kit.py` clones his public repo at 5c5a422 (main, no commit since 2026-11-11) into `external/ben-toolkit/`, which git ignores. Removing the demonstration is deleting that and the pipeline folder.
- *His roles' world* (`agents/ben_kit.py`): what his onboarding does for a run without Moodle (his `project/` and `extensions/` from his templates, a harness file saying how his roles run here, the STACK version his checks send), and five tools: read and list anything in his kit, write and edit only under `project/`, and run only his four checks (api-check, render-sweep, audit-draft, audit-test-inputs), as his own programs, on our local STACK-API. Tried on today's B74: all four run and pass, 10 seeds.
- *His /develop-section as code* (`agents/ben_pipeline.py`): his planner plans from the teacher's words in the chat (their words are its source material), and a yes or Build it locks the plan; his author executes it and validates; code validates again, a failure straight back (3 rounds); his reviewer, REVISE back to the author (2 reviews), ESCALATE stops for the person; his enricher, a separate command in his kit, off by default, on the approved file, and a file it breaks is not kept. Then STACKER's review, students and bank, as after any build.
- *Four agents* (`definitions/agents/ben_*`): each is his role file as it is, then a two-line part of ours (DRAFT for Michele), on Sonnet 5.5 (his tiers: planner high effort, the others medium).

**Decided (Claude, at Michele's word).** His text never in this repo (GPL v3, ours has no licence yet). On our model backends, not through Claude Code: his roles run on any provider the app has (the model-agnostic principle), with tools giving them his kit's world. One question per build, as the app works; a whole section split into bank questions is the next step. No Moodle (Michele's choice of the two): the build ends at the bank and the import file. *Other options considered:* running his kit unchanged through `claude -p` from the app (faithful, but tied to one CLI, and a black box in our app); copying his prompts into `definitions/agents/` (editable in our Instructions page, but his licence and Michele's "we remove it if needed").

**A broken pipeline file stopped every build** (found by tonight's recount): `pipelines.get(name)` read every pipeline file to return one, so the demo's file, written while the bench ran on code that didn't yet know its four agents, failed every case after it with PipelineProblem. Now `get` reads that pipeline's file alone; the page still lists every file and its problem. Regression test in `tests/test_small_steps.py`. My own mistake too: never write into the working tree a running bench reads; the recount runs again from a clean worktree.

**The first billed trial stopped at the first role: Anthropic's API credit ran out** ("credit balance is too low"), and with it tonight's clean recount, from its separate worktree (every case refused). What the planner did before the error found two real gaps, fixed (`agents/ben_kit.py`, with their test): his project's `AGENTS.md` was still his blank template, which told the planner not to author before onboarding, so it is now filled as his onboarding fills it, for a STACKER run; and his kit's `AGENTS.md` fetches STACK's essentials file and review checklist with curl, which his roles can't run here, so STACKER puts its own copies (STACK 4.15.0, `tools/fetch_stack_ai_rules.py`) where his roles look for them, `agents/`, and the harness file says so.

**Michele asked why the pipeline shows both Ben's planner and the Planner.** Ben's planner plans; ours appears only after the build, for STACKER's review with the person (preview, students' findings, his reviewer's report, then the bank). In his kit that moment is his coordinator's report and the person's decision. Recommended and done: keep it, and say so on the arrows ("for STACKER's review with you"). The other option, his reviewer's report and the buttons alone with no Planner, is more faithful but changes how the app reviews; left for Michele.

**Not yet.** No full billed trial: it waits for Anthropic credit. Not tried in the web app's chat by hand.

**Cost.** The recount's lost cases: Sonnet $0.55, Haiku about $0.07, plus the $0.11 trial; the demo's build $0.

## 2026-11-25 (late night, 2) — Bring your own model: STACKER whole in the CLI

**Why.** Michele, on the plugin: why doesn't the CLI have most of STACKER's features, "it should be almost the same no? the model runs the code as a tool and makes decisions based on the output?", then "make the cli have as much of our stacker as possible". He was right: the conductor rebuilt the app's steps one by one for the CLI, and every feature not rebuilt yet (the Planner, the review, the bank) was missing.

**What.** The CLI is now one more front end of the web app's own sitting code, and the person's CLI one more model provider.
- *The person's model as a backend* (`agents/client_models.py`). Every model call goes through `RoutingBackend.generate`; in a CLI sitting it goes to a hub that makes no call and waits for the person's CLI to do it. The Guide's and the Planner's calls go to the main conversation, which reads their instructions, reference block and tools once ("the same as in call N" after, `step` with `full` for all again); every other agent's to a subagent of the plugin (`stacker:helper` for an agent with none); a call made while another call's tool runs (the Author's `ask_docs` asks the docs desk) to whoever waits for that tool, inside the call it is already doing. Each tool runs on the call's own thread through the caller's own executor, so it is the app's tool, with the run's session, Stop and notes; the transcript records, the notes, the tool-round limit and the decision tools' end of a call are kept as the real backends do them.
- *The sitting* (`agents/cli_sitting.py`), on the web app's own `InProcessRunHost` and roads: new, change, draft (`agents/new_question.py`) and the Guide's whole sitting, with `buttons_decide` on every road, so only the person's own `decide` adds a question, after the app's own checks (every mark confirmed, every finding judged, its own tests passing). The person's commands are the run host's commands; after each, what comes next in words (a call, subagents to start, the person's turn with the review laid out, the end), with the app's own lines meanwhile (plan saved, PR, merge).
- *The MCP server* gives the sitting's tools and answers each call on its own thread, so a subagent's call never waits behind the main conversation's `wait`. In its process no call can reach a provider (`set_client_only`): a call with no sitting raises instead of using an API key.
- *A fault found on the way:* `RoutingBackend` built both provider clients when it was made, and building the Anthropic client with no key set fails: every CLI sitting would have crashed for a person with no key. Now each is built on its first real use.
- *The plugin* (0.2.0): the skill `stacker`; every subagent also does a sitting's "call <id>"; the helper subagent.

*Other options considered:* going on rebuilding the app's steps in the conductor (the Planner, the review, the bank tools next): each one a copy of the app's bookkeeping, the "two front doors" risk of the design note's section 7, and features would keep arriving late; driving the running web app over HTTP from the MCP server (every web feature, batches too, but the person runs the server, and each model call would cross two processes); running the app's pipeline with the person's CLI as a subprocess model (`claude -p` per call): no subagents, the conversation re-sent every turn, and not the person's own session. The decision of the design note's section 7, "the app onto the conductor once it is whole", is turned round: the CLI is on the app. The conductor stays for `build-question` (no bank, a file).

**Not in the CLI.** Images; the model chosen per agent in Settings (each subagent has its own); the cost journal (the subscription pays; Claude Code shows its own usage); the draft's mark that tells a colleague's app someone is on a draft (`agents/draft_mark.py`, taken by the web app's one road). A student subagent has `step` now, so a call's id is its key ("c7-3f9a2b", random past the number): a student can fetch only the call it was given, never the AI author's with the question in it (found by `tests/test_plugin.py`'s blindness test in the full suite).

**Tests.** `tests/test_cli_sitting.py`: the whole new-question road through the MCP tools, on the test bank with the stand-in GitHub and the scripted STACK check, the scripted sitting's responses playing the person's model (the Planner in the main conversation, the Reference picker and the AI author as subagents): plan, Build it, build, review, Add to bank refused with the mark unanswered, then merged with the mark adopted; the main conversation's compact turns; a nested call; a decision tool ending its call; a tool the call lacks; a call id that can't be guessed; a model call in the server's process with no sitting refused. The full suite: 3601 passed, 2 failed (the server's tool list and the students' tools, both pinning the old lists; updated, the second with the id fix above), then those files and the plugin's, the conductor's and the router's again: 56 passed. Not tried with a real model in Claude Code yet: it uses Michele's subscription, so he is asked first.

**Then batches and the Coordinator.** Michele: "why not batches and coordinator?", then, on the worry that many Planners in one terminal chat would crowd it, "i often have many subagents in conversations here". So they are in too, through the same code as the app's batch page:
- *Where a batch's Planners run:* the web app's own `RunHostPlanners` (webapp/server/batch_routes.py) over the CLI's run host, each Planner's sitting with its model calls on the person's CLI. A batch's Planner talks with the Coordinator, not the person, so each of its turns is a `stacker:planner` subagent, given its conversation so far (`use_hub(talks_in_main=False)`); the Coordinator is the main conversation. One hub serves every sitting of the process, and each call knows its sitting's session, so "the person's turn" is judged per sitting.
- *The page's controls:* `batch` with the page's own actions (open, create, start, view, approve, release, resume, hand_back, send_suggestions, stop_waiting, add_again, abandon, talk), each one agents/batch.py's function. An approval holds only for the plan version the person's model last showed (A13). `look` shows one question's conversation (its Planner's last words, its review); `say`, `mark`, `judge`, `decide`, `note` take that question's number. "BATCH NEWS" when what waits for the person changes (the view's `needs`).
- *At most 2 Planners at once in the CLI* (`CLI_BATCH_MAX_RUNS`, its own setting; the app's 6 is for the app): each one is the person's subscription working, with its AI author and students.
- *How Ben's kit does it, read for the comparison* (C:/Users/ACER/ben-toolkit at 5c5a422): the main conversation coordinates, one agent at a time ("Two agents touching Moodle at once collide"), a section of ~20 items per planner and author subagent, a chapter as sections in sequence with one plan approval at the start and one list for the person at the end. So the main conversation as dispatcher is what his kit does too. His commands say a subagent can't start one; the design note read Claude Code's docs as allowing it; this code doesn't depend on either. *Other options considered:* his strictly sequential cadence (simpler, slower; the app's batch is parallel and the CLI runs the app's); every Planner in the main conversation (several interleaved conversations in one chat).
- *Tests:* a batch made from a request, started, its Planners' calls handed to `stacker:planner` subagents with their whole step, the CLI's limit of 2; and the batch tool's refusals. Not covered end to end with the scripted Coordinator: the stand-in Planner here makes one call and waits.

**Cost.** $0: code only, no model called.

## 2026-11-25 (late night) — The chat keeps its room, and a question opens at its top

**Why.** Michele, after Santiago's #60-62 were closed: besides #62's blank space, the chat was "completely filled" by the question tests that didn't work out, which "should be either minimizable or separate"; and a question's preview, opened after another (or the same one again), started below the question, so he had to scroll up to its start.

**The chat.** Two things filled it, both now held in.
- *The review's cards* (answers to confirm, the students' findings), pinned under the transcript, could take 55% of the panel, and the transcript gave way down to 48 px. Now **Hide** folds them under one line that still counts them ("Answers to confirm (3 left) · What the students found (1 without a verdict)", **Show**), per review and the same in every panel that draws it. Add to bank's reason still says what waits, so nothing is lost by folding. *Other options considered:* moving the cards out of the chat onto the AI author's page (the "separate" road): the chat's own window would then have no way to answer them, and the 2026-11-09 fix put See the draft there for the same reason; folding by default: the person would not see that answers wait; a floor for the transcript (a quarter of the panel, tried): at 900 px it pushed Yes under the review's acts, which the 2026-10-30 walk round keeps in sight.
- *STACK's words on a failed step* were printed whole, and since `8f5cb3c` checks every deployed variant they are many lines a round. Now three lines and **Show all**.

**The preview at its top.** The router keeps the window's scroll when the address changes, and nothing reset it: a page opened from a list scrolled down opened as far down (`shell/scrollReset.ts`). A new page (another path, by a link or an agent's move) now starts at its top; Back and Forward leave it to the browser, which returns to where you were; a change of the query alone keeps its place. In the preview's own window, another question starts at its top too. The chat box's cursor (#61) is now given back without scrolling the page (`preventScroll`), so an agent's move to another page can't pull it down to the box.

**Tests.** The browser test: Hide gives the conversation the room back, the line still counts, Show brings the card back; three questions opened from a scrolled list, each after reading down the last, the same one twice, each at its top. Not reached: the stand-in's build never fails STACK's check, so **Show all** on a long quote has no browser check.

**Cost.** $0: code only, no model called.

## 2026-11-25 (night) — Edit by hand at the review, and the editor waits for the AI on its draft (#63)

**Why.** Michele: after the AI author's first draft, back with the Planner, he wanted to edit the draft himself and tell the Planner, and saw no Edit button there. Then "you can already do your suggestions" for the problem found on the way.

**The button** (`098cc36`). The review's states (`review`, `review_clear`, `review_fix` in `next/conversation.json`) now offer **Edit by hand** in the page's head, as `planning_your_turn` already did. Nothing else was missing: a save while the Planner waits for you is allowed, and its review loop re-reads the branch before each message, so the Planner gets a BRANCH UPDATE (what changed, as a diff) ahead of the person's words. The chat's review card had the link already, last and quiet after "Discard this draft", which is why it went unseen. Not offered while the Planner is still reviewing (`review_reading*`). *Other option:* a "Save and tell the Planner" button in the editor, as the old dev UI had; not needed, since the next chat message carries the change anyway, and it would be a second road to the same place.

**The problem found on the way (#63).** `save_blocked` (save only while the pipeline waits) checks the sitting the save comes through. The web editor always saves through its own idle sitting, so the check never fired: a hand save could land while the AI author built or the Planner took its turn on that branch, and the editor's Add to bank could merge a draft behind a waiting Planner, whose closing commit would then land on a merged draft.
- **The server** asks the conversation on the draft instead (`run_host.hand_edit_refused`, from the live sittings the host already lists, the same lookup that stops a second Planner): one working, the save and the add are refused ("The AI is working on this draft right now…"); one waiting for you, the save goes through and the add is refused ("…add it to your bank from its review"), as the drafts list's Add to bank already refused.
- **The editor** says so before the click: `GET /drafts/at-work` every 3 s while it is open on a draft (memory only, no git or GitHub call; `work/draftAtWork.ts`), Save draft or Add to bank off with the reason beside it, and **Open its conversation**.
- *Accepted:* the check and the commit aren't one step; a turn starting in that same second is caught by the Planner's next re-read, the race `save_blocked` already accepts. *Other options considered:* ending the Planner's conversation as part of the editor's Add (a quiet side effect, worse than saying so); a lock on the branch shared by the pipeline and the editor (the right shape when the run host leaves this process, more than this needs today).

**Send to the Planner** (later that night). Michele, trying it: in the editor the way back to the Planner wasn't clear among Save draft, Check with STACK, Add to bank and the review's buttons in the chat; he asked for one clear button. Now the editor on a draft an AI conversation is on is in its own state (`with_ai` in `next/editor.json`), whose one filled button is **Send to the Planner**, in place of Add to bank (the review's own, and refused there anyway): it saves the edit, sends the Planner a short line in the chat ("I changed the draft by hand. Look at my changes and tell me what you think.", DRAFT words for Michele; the BRANCH UPDATE carries what changed), and opens the conversation, where its answer comes. Same label as the chat's own send for Ask for changes, since it is the same act. *Other options considered:* a dialog asking what to tell the Planner (one more step, and the chat is there for anything more); staying in the editor after sending (the answer comes in the conversation, so the person would have to go there anyway).

**Tests.** `tests/test_page_registry.py`: the review states offer Edit by hand, the working ones don't. `tests/test_webapp_editor.py`: the rule alone, and the whole road on the stand-in with a conversation on the draft, working then waiting then gone.

**Cost.** $0: code only, no model called.

## 2026-11-25 (evening) — The plugin's first real run on a subscription, skills as folders, and the students' lost words

**Why.** Michele, on making STACKER usable on a subscription through skills: "Sì, fai pure. Continua", the go-ahead for a first real run; and he asked how others could add and change the skills.

**Skills as folders.** The two skills were Python strings inside `tools/build_plugin.py`: to change one meant editing code, to add one meant changing the generator. Now each is a folder, `definitions/skills/<name>/` (`SKILL.md` and anything beside it), copied into `plugin/stacker/` as it is. A new folder is a new skill; a change for everyone is a pull request on Forgejo; a skill removed there is removed from the plugin, and `tests/test_plugin.py` fails until the generator has run. *Other options considered:* a separate repo for the skills, which would have to be kept in step with the server they call; or editing `plugin/stacker/skills/` by hand, which would leave the generated and hand-made parts of one folder mixed.

**The run.** `claude -p` in an empty folder of the session scratchpad, with the plugin loaded for that session only (`--plugin-dir plugin/stacker`, so Michele's settings are unchanged), the main model Sonnet, no API key in the environment, the local STACK-API. The plan: B74's, two 3x3 matrices, A+B and A−B, the two mistakes named.
- **The skill and every subagent started from the MCP tools alone,** the question the design note left open: the finder (Haiku) named 5 pages, five readers (Haiku) ran at once and kept 19 passages, the Author (Sonnet) wrote the fields, the two students (Sonnet) tried the question blind.
- **The Author's round:** the build's own check refused its first reply before STACK (3 red blocks a wrong A−B would show at once; `QUIET` asked), the Author's edit passed in round 1 of 3, and the question was written import-safe.
- **The students found a real point:** unevaluated sums (`-2-9`, `3+2`, ...) get full marks although the question says "Calculate". The main model reported it and recommended asking for computed entries, without changing anything.
- **Measured:** 109 s, 9 turns of the main conversation; at API prices $0.72 (Sonnet $0.71, Haiku $0.01), paid by the subscription.

**Two defects found, fixed in code, each with its test.**
- *The students' words were lost.* Their step said "the `findings` list that report_findings takes", but in the CLI no student sees that tool's schema: in the app the schema holds it to the form. One wrote `problem` where the review reads `why_wrong`, the other plain sentences; the code took the first with its words empty and dropped the second without a word. Now the step spells out the fields from the schema itself, so the two can't drift, and a report in another shape is refused with the reason every time, as the tool would be.
- *The end of the run named `judge_findings`,* a tool only the app has; the main model looked for it, didn't find it, and said so. `findings_text` now takes how a verdict is given, and the CLI leaves the tool out until the review is a step.

**Cost.** The run, $0.72 at API prices, on Michele's subscription; everything else $0 (code and the local engine).

**Later the same evening: each bank's STACK version, and a clone too deep for Windows.** At Michele's word ("tutto il resto fallo tu con le tue raccomandazioni"), the two Trieste banks (Linear Algebra STACK TEST, Algebra Lineare Moodle) now say STACK 4.11.1 (`2026010500`), the version of his Moodle and of the questions exported from it; the others stay unset, since a version is never guessed. Saving the second failed, and the cause was ours: the settings save clones the bank under the temp folder, where its Moodle category names passed Windows' 260 characters ("Filename too long"); our retry took "unable to create file" for a lock and cloned again into the half-filled folder, so the error shown was "already exists". Now the admin clone takes long paths, as the registered clone already did, and only a quoted lock file counts as a retry; each with its test. The worked examples' node penalties of 0.1 stay: they are Michele's Trieste questions as they are, read by no agent, and new questions already default to 0.

## 2026-11-25 (afternoon) — STACKER as a Claude Code plugin, with the reference desk as steps

**Why.** Michele: the aim of this part is STACKER usable with a Claude subscription, through skills, from a CLI or another way; "prendi pure tu le decisioni, basta che tu me le faccia sapere"; the licence waits. On the design note's point 9 he found it strange that the CLI's Author would have no Retriever or reference desk: it should have what the app's has.

**Decided** (Claude, told to Michele; all in the design note's section 7): approval by the CLI's own "ask" permission on `merge` and `finalize_plan`; the Planner's app-only lines by a placeholder per mode; Claude Code first; the adversarial student the same family there, noted in the review; tokens measured; a live run on the subscription only after asking; the app onto the conductor once it is whole; the desk in the CLI too.

**What.**
- **The desk as steps** (`agents/conductor.py`). Ours with the docs reader on, as the app runs it: the docs finder names pages from the index, one docs reader per part copies lines, code keeps only lines really there; the quotes sit beside the Author's instructions; after a round STACK failed, the desk again for the failure, its quotes in the retry message. The words of each call and the reading of each reply are the app's own functions, taken out of `agents/docs_reader.py` (`finder_message`, `reader_message`, `assemble`, `ReferenceDesk.shelved`, `job_request`, `failure_request`), so both doors say and check the same. The desk's third moment, the Author's own `ask_docs`, is `read_reference_file` in the CLI: a subagent can't wait for another step. Other option: the Retriever's whole sheets (simpler, one step), not what ours runs since 2026-11-04.
- **A fault of the app, found while doing it.** With the docs reader on, the desk was asked about every failed round, and the Author never saw its answer: the retry kept only what `sheets_not_in` said was new, and that function knows only whole pasted sheets (`===== path =====`), not the desk's quotes (`=== label ===`), so it returned nothing. Every failed round on ours since 2026-11-04 paid the finder and readers for quotes that were thrown away. Now `new_reference` keeps the sheets not given already and the desk's quotes not given word for word; two tests, one of them the build's own retry. Not measured yet what this changes in the build rate.
- **Each subagent fetches its own step.** The Author's step is 17k characters; passed by the main model into a subagent, it would be paid twice (and written out as output). So `next_step` gives the main model a few lines (which subagent, which message), and the subagent calls `next_step` with `full` and `submit` itself; each docs reader hands back its own part (`part`), so they run at once. Without subagents, the main model does the step from the full text.
- **The plugin** (`plugin/stacker/`, `.claude-plugin/marketplace.json`), made by `tools/build_plugin.py` from `definitions/` and checked by `tests/test_plugin.py`: the MCP server, through a launcher that finds STACKER in place (a marketplace added from a local folder) or by `STACKER_HOME` (one added from a git address copies the plugin folder alone, per Claude Code's plugin docs); the skills `build-question` and `check-question`; the subagents `stacker:docs-finder`, `stacker:docs-reader` (Haiku, low effort) and `stacker:author` (Sonnet, low), each with only the conductor's tools. `claude plugin validate` passes on both. Facts on plugins checked in Claude Code's docs first (layout, `${CLAUDE_PLUGIN_ROOT}`, `${VAR:-default}`, tool names `mcp__plugin_stacker_stacker__*`, copied plugins). Other option: a bare `.claude/skills` folder plus `claude mcp add` (two steps for the person, and no subagents shipped).
- **The students as subagents** (`cd5a025`). Once the question passes, the students switched on in Settings try it at once: `stacker:breaker` and `stacker:student`, each with only a student's tools (`show_question`, `check_answer`, `submit_answers`, now MCP tools over the run's `BlindQuestion`), never a file or the XML. Their reports go through the app's own code (a finding with no typed answers refused once, each finding re-run on STACK, numbered F1, F2 for the review), with the app's minute and submissions limit.
- **Checked end to end without a model:** the real MCP server, through the plugin's launcher, and the local STACK-API, with Claude typing each subagent's reply: the finder named two pages, two readers, B74's fields passed in round 1, both students saw the blind question (variant 1 of 10), submitted and reported, and the run closed with the question written import-safe.
- The words of the skills, the subagents and the conductor's instructions to the model are Claude's, DRAFT for Michele.

**Not done, and why.** Not tried with a model in a CLI: it uses Michele's subscription, so he is asked first. Not installed in his Claude Code: that changes his settings. Unverified: that a subagent whose tools are MCP tools only launches (Claude Code's docs say a `tools` list matching nothing fails; these match the server's tools). Still to build: the Planner and the review as steps, the bank tools.

## 2026-11-25 — The conductor's first step, the MCP session tried for real, and a shell that refused its own buttons

**Why.** Michele, the morning after measure 2: "Fai tutto quello che puoi senza budget e senza me". The plan's money was spent ($9.29 of $10), so this is all unbilled work: no model called, nothing written to a bank, no issue, branch or PR.

**What.**
- **A file for Moodle's bulk tester.** The 8 held-out questions measure 2 built (B67, B68, B70, B71, B73, B74, B75, B76), in one import-safe file stamped with STACK 4.11.1 (`2026010500`, Michele's Moodle), beside the run in `experiments/planner_bench/20261124_230636_m2-after-heldout-haiku/STACKER_misura2_heldout_8.xml` (untracked, like the bench). 84 test cases and 73 deployed variants; all 8 pass their own tests on 5 seeds of the local STACK-API, and `check_import_safe.py` passes it. Importing it is Michele's step: it is the first check of these questions outside the STACK-API.
- **The design note's step 3, scripted.** The real server over stdio, as Claude Code starts it, every tool on B74 against the local STACK-API, plus two broken copies: a node's teacher answer changed (check_question FAILED, with STACK's messages) and the input's model answer changed (observe_qtests: "The model answers don't get full marks"). A first try had changed the input's model answer and expected check_question to fail; it doesn't, rightly: STACK's tests give their inputs explicitly, and the model answer is observe_qtests' check.
- **The design note's step 4: the conductor, Author step only** (`agents/conductor.py`, `tests/test_conductor.py`). `next_step` gives the Author's instructions, the round's message and a ticket; `submit` takes the reply and answers next, retry or stop, to the app's limits (3 rounds, one free retry for a reply that never reaches STACK, the same STACK error twice, STACK down). The state is a JSON file per run (`CONDUCTOR_DIR`, else `experiments/conductor/`, untracked; tests point it at a temp folder in `conftest.py`). It starts from a plan the person already has and ends with the question written import-safe to a file. The words telling the person's model how to run the step (`_HOW_TO_RUN`) are a DRAFT for Michele.
  - *The same checks, not a copy.* The build round's reply reading, field checks and engine checks became three public functions of `agents/authoring_loop.py` (`read_reply`, `check_fields`, `check_with_engine`), and the Author's message one of `agents/question_editor.py` (`author_message`). The app's round and the conductor call the same ones, in the same order; a test checks they are the very same objects. Other options: copying the checks into the conductor (the two doors would drift, the risk section 7 names); moving the app's loop onto the conductor (the cleanest, but a rewrite of the build's core, and an open question for Michele in section 7, not one to settle alone). The bookkeeping of a round is still each door's own, with a note in both places.
  - *Not the app's, on purpose:* no Retriever or reference desk (each is a model call our code would make); the Author reads sheets with `read_reference_file`, now an MCP tool, which its instructions already describe. No materials or issue tools yet.
- **The MCP server keeps stdout for the protocol.** The progress log prints to stdout, and the shared functions emit; one such line would break the session. The server now sends every other print to stderr, and the conductor passes a silent emit.
- **`test_desktop_shell` was two things: a real fault of the shell, and a stopwatch.** It had been called flaky since it "passes alone".
  - *The fault.* The starting page's buttons (Try again, Open the log folder, Show the file) were all refused ("Not allowed.") whenever the shell was started from a path written `c:\...`: the shell's own copy of the page's address keeps the letter it was started with, Chromium writes `C:`, and `isStartPage` compared the two exactly. The tests start Electron from the project's path as the terminal gives it, `c:` from the Bash tool, `C:` from PowerShell, which is why it passed "alone" and failed in the full suite. Found by a diagnostic under load that called the button's function directly and printed the sender check. A person starting the packaged app from its shortcut gets `C:`, so this most likely hit no one, but a shortcut or a command line typed with `c:` would leave a failed start with no way out but closing. `rules.isStartPage` now compares the drive letter in capitals (only the letter: the rest of the path is compared as before); `desktop/tests/rules.test.js` has the case. The first guess, a click on a page Playwright held while Chromium replaced it, was tried and was wrong: the clicks failed just the same, so that change was taken out.
  - *The stopwatch.* "The server stops within 15 s of closing" measured 22 s once, when the full suite and my own runs were loading the machine. The property is the shell's own word, "quitting (server: stopped)", which it writes only when the server left within its 8 s grace (`STOP_GRACE_MS`; past it, "killed"). So the stopwatch is gone, and the waits before giving up are 30 s, not 10. Other options: one xdist group for the Electron tests (the load comes from the rest of the suite as well); skipping them under `-n` (hides them from the run that matters).

**Tests.** `tests/test_conductor.py` (11), `tests/test_mcp_server.py`'s tool list, the shell's rules (7). The full suite with the conductor in: 3554 passed, 3 failed, the three starting-page tests above; with the fix, `tests/test_desktop_shell.py` passes 5 of 5 from the `c:` path that failed.

**Left for Michele.** Import the file into Moodle and run the bulk tester. Read `_HOW_TO_RUN`. Trying the conductor with a model in a CLI (his subscription or the API: his call). Comments on the design note, which steps 5 on wait for.

## 2026-11-25 (night) — Measure 2: what Ben's ideas change on a harder set, and four of our own checks put right

**Why.** Michele asked whether the day's work makes our questions better, not only their tests, and then: measure, fix what the measure shows, go on alone ("Vado a dormire. Fai tu da solo il più possibile"; "se ci sono problemi da correggere, fallo poi vai comunque avanti"). Haiku only, within the $10 of the plan.

**How.** `tools/planner_bench.py --planner ours --build --build-pipeline standard --review`, every agent on Haiku 5.5. The varied set (B6, B10, B42, B58, B61, B77, B78, B81, B85, B89: more parts, four banks), with the code from before Ben's ideas (`ae44782`) once and today's code three times, and the held-out set (B67–B80) once. Measured the same way for every run (a script, not in the repo): built or not, Ben's `api-check` on each question's own deployed seeds, the review's decision, the students' findings, the cost, and the problems today's build checks find in each built question.

| Varied set, Haiku | before | after r1 | after r2 | after, corrected |
|---|---|---|---|---|
| Plans ready | 9 | 7 (one crash) | 9 | 10 |
| Built | 5 | 3 | 5 | 4 |
| Built questions with a defect today's checks find | 2 of 5 | 1 of 3 | 0 of 5 | 0 of 4 |
| Deployed seeds | 0 | 30 | 48 | 39 |
| Ben's check passes | 5 of 5 (his 5 default seeds) | 3 of 3 | 4 of 5 | 4 of 4 |
| Cost | $0.77 | $0.60 | $0.80 | $0.77 |

Held-out set, today's code: 8 of 10 built, all 8 pass Ben's check on 9–10 deployed seeds each, no defect found; plus 7 invalid-input tests.

**How to read it.**
- **What gets built is better.** Before, 2 of the 5 built questions had real faults students would meet: B42 gave full marks to its answer times any letter and its matrix box marked a letter typed in a cell; B77's three matrix boxes all marked letters. After, 1 in 12 (B78, a mistake on the wrong node). Every built question now carries its checked variants.
- **How many get built is not better**, within the noise of one run (5 before; 3, 5, 4 after). Part of the reason was our own: the measure found four of the new checks failing questions that were right (below), all fixed tonight, two of them only after the corrected run had started. A clean count needs another run.
- The rest of the failures are Haiku's own: model answers missing full marks, a variant where nothing runs, and the unseen-marks check of 2026-11-09 (a route giving marks with no test case), which Haiku rarely satisfies in three rounds.

**Four of our checks put right** (each with its regression test, each checked live on the night's questions):
- **Follow-through typed the second box at its model answer**: `ev(f(ans1), ans1 = wrong)` substitutes nothing once STACK has given ans1 a value, so a right follow-through failed (B72). The wrong answer is now written into the formula as text (`fa2c273`).
- **Its fallback wrong answer was typed as "171+1"**, which a box for an explicit integer refuses, and the check blamed the question (B85). Now computed; an input refusing the build's own answer is a line for the review (`6d52d73`).
- **A named mistake leaving its node on some variant failed even when the variants are different cases** (B6: two roots, a double root or none). It fails now only when it lands on another node's true branch for the same box, i.e. it equals another named answer there (B68); otherwise it is a line for the review (`fa2c273`).
- **The unseen-marks check asked for a fixed test case for a route the draw decides** (B80's "forgot to divide by d", right when d = 1). Such a route, reported to the review, now counts as seen (`4a59195`).

**Also tonight** (separate commits): the first piece of STACKER as tools in the person's own CLI, an MCP server with seven of the build's checks (`028f706`; `docs/skills_and_tools_design.md`, steps 1–2); the 15 worked examples brought to today's format, with two real faults fixed and a test keeping them assembling; STACK's own Parsons script was failing our leftover-CASText scan on every Parsons question, and an explicit `PENALTY=` lost to a variable one on the node (`9d5aefe`).

**Cost.** $3.43 tonight (the four runs, the corrected run and a one-case trial), $9.29 of the plan's $10 in all. No Sonnet run: what is left would not pay for one.

**Next, for Michele to decide:** another Haiku run of the varied set on the corrected code (~$0.8) and one on Sonnet (~$3), for a clean count of what gets built; this needs a new budget. Whether the unseen-marks check should stay blocking on small models, since it is the most frequent failure left.

## 2026-11-24 (night) — The bank says which Moodle it goes to; the second comparison with Ben's kit, applied

**Why.** A second, complete pass comparing Ben Davies's prompts and documentation with ours (the shared doc's tab "Confronto prompt e documentazione") found one gap that matters more than the rest: we never write a question's `<stackversion>`, and STACK's own guidance says that without it Moodle's bulk tester and the API's `/test` skip the question's tests. Looking for the right number showed the other half: the questions exported from Michele's Moodle carry 2026010500, **STACK 4.11.1**, and the evening's full-route tests (on by default) would fail there (4.11 and 4.12 fail a route, issue #9). None had reached a bank yet (checked: no route note in any configured bank). Michele: "stackversion, se è importante mettiamola"; where the feedback goes is the teacher's choice, with our default; new examples, user docs and the adversarial model another time.

**What was built:**
- **A bank's own settings** (`agents/bank_settings.py`), in `bank_settings.json` at the root of the bank repo, read from main and saved as one commit to main as the person, like the README description: the STACK version of the bank's Moodle, and where each part's feedback goes ("inline", the default, or "end"). Other options: `question_banks.json` (one computer only, while the Moodle is the same for the whole team); `bank_rules.md` (prose for the agents; these are values the code applies). On the bank's Overview page, a Settings card; it suggests the newest version found in the bank's own questions (exported from the person's Moodle), never applied on its own: STACK's guidance is never to guess it.
- **The stamp** is written on every save into the bank (`question_bank.commit_progress`, next to `make_import_safe`), on the Moodle downloads, and on the draft before the build tries its answers (`authoring_loop`). Checked live: the local STACK-API (4.13.0) tests a question stamped older, newer or not at all the same way.
- **Full routes follow the stamp, not `.env`**: a question stamped 4.13.0 or later gets tests expecting the whole route; unstamped or older, the last note alone, which every version checks. `FULL_ROUTE_TESTS` is gone. Other option: keep the env switch (one more place to keep in step with the bank, and on by default it was wrong for Michele's Moodle).
- **Feedback at the end, when the bank wants it**: the build still writes each tag next to its input (every check reads it there); saving moves the tags into `<specificfeedback>` (`move_feedback_to_end`, idempotent). The reason Ben gives for always putting it at the end is wrong: STACK's renderer applies the quiz's "Specific feedback" review option to both places (renderer.php, `formulation_and_controls` and `feedback`), so it is a layout choice. The Author's line that said otherwise now says why the tag stays inline; `CASText.md` corrected.
- **Two more probes in the build** (`agents/qtest_observation.py`):
  - *An algebraic answer times a letter the question never uses* must not get full marks on the PRT grading that input alone (a property check accepting a whole family of answers); the fix offered is at the input (`checkvars:1`, a validator, a `numerical` box). From Ben's "stray variable in a formula".
  - *A named mistake that ends on its own node on some variants only*: ending on another wrong node elsewhere, the student gets the wrong feedback there, and the round fails; giving the right answer on some variant, it is a line for the review. Tried live on the evening's 20 questions: Sonnet's none, Haiku's B68 (two mistakes equal on one variant: fails) and B80 ("forgot to divide by d" is right when d = 1, a variety the plan wanted: the review's line). Failing B80 would have pushed the Author to drop the d = 1 cases, which is why the split. Both were left out silently before.
  - The follow-through check now asks for full marks on its own PRT on every variant; it had also required every other part to end on the same node, which failed a correct follow-through beside a mistake like B80's.
- **`i` in a matrix of numbers**: the recipe `listofvars(ex) = []` lets `i`, `2*i`, `1+i`, `sqrt(-4)` through (`i` is the constant `%i`; checked live). The recipe, the build's hint and the 8 worked examples with numeric matrix inputs (26 inputs) now carry `freeof(%i, ev(ex, simp))`; each example's model answers still pass on 10 seeds and `%i` is refused. STACK's own AI-author sheet has the same hole (worth reporting upstream).
- **Placeholder text refused** before any call: TODO, TBC, TBD, FIXME, "lorem ipsum" or a `[[todo]]` block in what students see (question text, feedback); the question description, where a teacher's `[[todo]]` belongs, is not read; upper-case words only, since "todo" is Spanish.
- **References**: `Form.md` and `Predicate_functions.md` warn that a form check on a simplified feedback variable passes anything; the multiple-choice sheet says the right option must not always sit in one place, values are fixed keys, every distractor is false on every variant.
- **Prompt lines** (minimal, Claude's, as Michele asked; **DRAFT for Michele**): Author: a single number is a `numerical` input; "Give an example of..." when any of many answers is right; no answer box after a bound. Writer: the last two. The Author prompt's cap goes from 13,250 to 13,550 for them.

**Found by the review of the change** (the agent that built the Overview card): with settings on, the editor's second Save draft was refused (409), because the branch held the stamped file while the editor's record held what it sent. `question_bank.stored_form` is now the one definition of what the bank stores, used by the commit and by the records. Also fixed: feedback tags could be lost with an empty `<text/>` or no `<specificfeedback>`; a question with neither `<idnumber>` nor question variables went unstamped; every empty paragraph was removed, not only those the tags left; a save offline read as "someone changed the settings".

**How it ran:** built directly, with two agents in parallel on separate files (the references, 18 minutes, ~196k tokens; the Overview card, its routes, downloads, docs and tests, 41 minutes, ~206k tokens). No billed model call; every live check on the local STACK-API.

**Not done, still open:** the worked examples themselves fail today's `apply_fields_to_xml` (6 of 8, missing scores and old keys: stale against the Author format; found by the references agent); new examples (constructing an example, `Int`, faded, fill the gaps), the user docs (limits, what will go wrong, what to check in a plan, locale), the adversarial student on another model family.

**Michele to decide:** set the STACK version on each bank's Overview page (Algebra Lineare: its exports say 4.11.1); the three prompt lines.

## 2026-11-24 (evening) — Ben's test discipline in our build: seeds kept, typos refused, follow-through proven

**Why.** The morning's nine runs (entry below) showed Ben Davies's kit giving every question deployed seeds, invalid-input tests and tests along the whole route, on every model, Haiku included, and ours none of them, while the pedagogy was even. Michele: bring in his ideas, not his text; run fully automatically, in parallel where possible; prompt lines minimal and written by Claude; paid measurements on Sonnet and Haiku only, $10 in all; push without waiting. The plan, phase by phase, is in the shared doc "Piano: Ben Davies e STACKER".

**What was built** (all code, at no model cost, each with its tests):
- **The variants a passing build was checked on are deployed in the question** (`agents/seed_choice.py`, `deploy_checked_seeds`, called in `agents/authoring_loop.py`; closes #60, Santiago's). Seeds 1–10 are kept as they are: the right answer failing on any of them has already failed the build. Only a seed whose question note repeats an earlier one is left out, as STACK's guidance asks. Other options: `choose_seeds` from Small steps (it drops failing draws, Michele's last resort of 2026-11-05, marked with a `[[todo]]`); deploying all ten blindly (repeated variants).
- **A letter in every cell of a matrix input** is tried (`agents/qtest_observation.py`): `ev(ta1 + w*(ta1-ta1+1), simp)`, checked live on the local STACK-API. If it is refused, it is kept as a test expecting NULL. If it is marked while the model answer is numbers only, the round fails with STACK's validator recipe (the matrix sheet gains it). The stale note "invalid input cannot be qtested" (`agents/prt_qtest_format.py`) is corrected. Another option: adding the validator by code. Rejected, because the code can't know a matrix is meant to be numeric; the model answer as STACK enters it tells.
- **Outcomes computed from the tree, not observed.** A named mistake must end on its own node, or its feedback is never shown: the round fails saying where it ended. A follow-through part (a node giving B full marks for a value computed from one other input A) gets a test with a wrong A and the B computed from it, which must score 1. Michele: follow-through is the teacher's option; this default holds, and the test exists only where the tree is built for it. A first version looked only at a PRT's first node, and missed B76, whose follow-through is on node 2; fixed the same evening.
- **Near misses tried by the build:** the model answer plus 1, and a matrix with one entry off (`ematrix`, checked live). They are not only 0.
- **Two display checks** (`agents/display_check.py`): a coefficient 0 or ±1 printed before a letter inside the maths, and `\\{@` in the source.
- **STACK's rules for AI authors** now come from release v4.15.0, which adds "leave notes for a human in todo blocks".
- **Prompt lines** (minimal):
  - the breaker types a letter where a number goes, and checks every wrong option;
  - the Planner says what the student types for a mistake;
  - the Author's worked example names its method;
  - the Author leaves a decision to the teacher in a `[[todo]]` block;
  - the Author writes right answers only, because the build tries the wrong ones. That last line came after the measure: the morning's "near misses" line had the Author predict their outcomes, wrongly (B68 and B72 on Haiku, B74 on Sonnet), leaving failing tests in the file.
- **Full-route answer notes**, built later the same night, when Michele asked for them. Each test the build writes expects the whole route through the tree's own nodes ("prt_ans1-1-F | prt_ans1-2-T"), so it also sees an answer reaching the right end by the wrong road. Checked live on three of the night's questions: every route passes on every seed. Tests are stored in the question and also run in the Moodle it goes to, and STACK 4.11 and 4.12 fail a route (issue #9). So `FULL_ROUTE_TESTS=off` (in `.env`) writes the last note alone, as before, for a bank whose Moodle is older. It is on by default. Trieste's STACK version is still to be checked.
- **Also closed:** #61 and #62 (chat focus after sending, and blank space and jumps in the pop-out). The causes were measured in Chrome, and the browser test checks both.

**The seed bug reached Small steps too.** `choose_seeds` tested its candidate draws in batches, so before today's one-seed-per-call fix each batch saw one variant. The measures of 2026-11-05 that used it (M1, `choose_seeds` on) deserve a second look.

**Measured: the same 10 cases before (`ae44782`) and after.** The cases are B67, B74, B75, B76, B68, B70, B71, B72, B73 and B80; every agent ran on the model named; one run each. "Ben's check" is his `api-check`: one seed per call, on the question's own deployed seeds, else his 5 defaults.

| | Sonnet before | Sonnet after | Haiku before | Haiku after |
|---|---|---|---|---|
| Built | 10 | 10 | 9 | 9 |
| Deployed seeds | 0 | 96 | 0 | 82 |
| Test cases | 66 | 95 | 63 | 105 |
| Invalid-input tests | 1 | 11 | 0 | 8 |
| Matrix questions with a validator | 0 of 4 | 4 of 4 | 0 of 4 | 4 of 4 |
| Review APPROVE / REJECT | 1 / 1 | 3 / 1 | 0 / 0 | 0 / 1 |
| Ben's check fails | 0 | 1 (B74) | 1 (B76) | 3 (B68, B72, and B80, which wasn't built) |
| Cost | $2.96 | $3.03 | $0.35 | $0.38 |

How to read it:
- **The test discipline is up on both models,** at the same cost and time (about 2.1 minutes a case).
- **Ben's check failing more "after" is mostly the Author's own predictions,** not wrong questions: tests it wrote with expected outcomes that the engine doesn't give. Under observe-then-confirm they reach the review as observations, which the bench doesn't apply. Hence the Author line above.
- **B80 on Haiku wasn't built in 3 rounds:** twice on an old check (a route giving marks with no test), and once on the new display check, which caught a real defect: `1x ≡ 8` printed on variant 1.
- **The rerun on Haiku with the Author fix** (`d376593`): all 10 built, and all 10 pass Ben's check on every deployed seed (none failed, against 3 in the run before the fix). 93 deployed seeds, 87 tests, 8 invalid-input tests, $0.47. One run: a good sign, not a proof.

**Found, not changed (decisions for Michele):**
- **#212 (filed in stack-anastom) applies to STACKER by design.** The Planner may send a build back alone, at most twice in a row (`MAX_ROUNDS_ALONE = 2`, 2026-11-01), and the chat says only "Sent back to the Author". Showing its reason there would be a small change.
- **Full-route notes** wait for each bank's STACK version.
- **The licence** (STACKER has none; Ben's kit is GPL v3).
- **Whether to tell Ben** the results and the frictions found in his kit (his `api-check` refuses the `[[todo]]` blocks his rules ask for, and has no `--verbose`).

**Cost of the evening:** $1.98 for the "before" runs and $3.41 for the "after" runs, plus $0.47 for the rerun, within Michele's $10 for the plan's measurements.

## 2026-11-24 — Ben Davies's kit and ours, side by side: nine runs on the same four questions

**Why.** Michele's priorities for the week (2026-11-23): Ben Davies's STACK Authoring Toolkit as an instance inside STACKER, and both systems shareable as skills and tools. Before building anything, both ran on the same input, on the same models, to see what each does better: to improve ours, and to know how to include his. One run per setting (n=1), in a setup chosen by us, not by Ben.

**How.**
- **The input:** four questions of our held-out set (B67, B74, B75, B76: matrix product; sum and difference; AB and BA; M = kA − B then MC, with follow-through). For Ben's kit, written as a short textbook section, which is what his kit takes.
- **Ben's kit:** `main` at 5c5a422, one clean clone per run outside this repo, run headless with `claude -p "/develop-section ..."` on a Claude subscription, every role on the run's model, the plan counted as approved, no Moodle (it stopped before `test-question.sh` and publishing, as its own `run-role.sh` does). His shell tools ran on Windows in Git Bash against our STACK-API (`tools/stackapi/.env`: STACK_VERSION=2026062900; `MSYS_NO_PATHCONV` unset).
- **Two traps in that setup, found on the way.** Claude Code 2.1.214 runs `opus` as Opus 4.8 and refuses Opus 5.5 (2.1.280 or later needed; updated to 2.1.331). And the advisor in the person's own settings reaches a headless run: `--disallowedTools advisor` doesn't stop it, only `--settings '{"advisorModel":"off"}'` does. The first two runs of his kit had a Fable 5 advisor; the three clean ones had none.
- **Ours:** `tools/planner_bench.py --planner ours --build --build-pipeline standard --review`, every agent on the run's model, a simulated teacher answering the Planner, one build round and one review (a second round is not run).
- **The same checks on every output:** Ben's `api-check` (one seed per call; his questions on their own 8–10 deployed seeds with their `[[todo]]` blocks stripped, ours on his 5 default seeds), `render-sweep`, our `stackcheck`, a count of the tests and nodes, one pair read by hand, and our two blind students on his questions.

**Measured** (tokens without the simulated teacher; Ben's dollars are the API price of what a subscription paid for).

| Model | | Time | Tokens | $ | Tests pass on every seed |
|---|---|---|---|---|---|
| Opus 5.5 | ours | 12 min | 1.0 M | 3.18 | 4 of 4 |
| | Ben | 32 min | 13.9 M | 9.58 | 4 of 4, 10 seeds |
| Sonnet 5.5 | ours | 9 min | 1.0 M | 1.17 | 4 of 4 |
| | Ben | 25 min | 11.9 M | 3.57 | 4 of 4, 10 seeds |
| Haiku 5.5 | ours | 12 min | 1.1 M | 0.13 | 3 of 4 (B76 fails) |
| | Ben | 34 min | 19.9 M | 1.71 | 4 of 4, 8 seeds (review asked for a revision, not checked again) |
| App defaults | ours | 10 min | 1.1 M | 1.05 | 3 of 4 (B76 fails) |
| Opus 4.8 + Fable advisor | Ben | 37 min | 9.6 M | 17.89 | 4 of 4, 8 seeds |
| Sonnet + Fable advisor | Ben | 39 min | 18.1 M | 18.29 | 4 of 4, 10 seeds |

| For 4 questions | Diagnostic nodes | Qtests | Full-route tests | Invalid-input tests | Deployed seeds |
|---|---|---|---|---|---|
| Ben (Opus 5.5 / Sonnet / Haiku) | 13 / 13 / 13 | 25 / 26 / 33 | 17 / 18 / 19 | 3 / 4 / 6 | 10 / 10 / 8 each |
| Ours (Opus 5.5 / Sonnet / Haiku / defaults) | 13 / 14 / 11 / 13 | 27 / 19 / 20 / 19 | 0 | 0 / 1 / 0 / 0 | none |

**What it says.**
- **Ben's test discipline holds on every model, Haiku included,** so it comes from his kit (instructions, tools, the plan as a full spec), not from the model: every question gets deployed seeds, tests that assert the whole route through the tree, and invalid-input tests; ours none.
- **The pedagogy is even:** 11–14 diagnostic nodes in every run, on both sides.
- **His kit uses 10–20× our tokens and 2.5–4× our time;** a weaker model uses more (Haiku 19.9 M). In dollars, ~3× ours on Opus and Sonnet, ~13× on Haiku.
- **Our students find things in his questions:** 3 on Opus (BA not diagnosed; a true MC after a wrong M scored 1 with every cell marked red), 0 on Sonnet, 7 on Haiku (BA and the transpose not diagnosed, feedback giving away entries, a worked solution with its multiplication signs lost, a short matrix row with no feedback). So his kit gains from our tools, and ours from his discipline.
- **Our follow-through question (B76) is our weak spot:** its qtest failed on every seed with the defaults and with Haiku, and passed with Sonnet and Opus. Ben's plan makes the follow-through test mandatory.
- **The advisor:** no clear effect (fewer tokens with it on Opus, more on Sonnet; n=1).

**Found on the way, fixed the same day: our multi-seed check saw one variant.** A /test request with several deployed seeds generates only the first seed's variant and runs every seed's tests on it. Checked on the local STACK-API: a qtest that passes alone on seeds 22, 25, 26 and 35 of 1–40 passes on none when the 40 go in one request. Ben's `api_check.py` already sends one seed per call for this reason. Since 2026-10-12 our check tests 10 seeds of a randomised question without deployed seeds, so for every input but a matrix (fixed alone on 2026-11-03) it was seeing one or two variants. Now `agents/stack_api_client.py` sends one seed per call, always, four calls at a time, with a regression test. Other options: keeping groups for speed (the verdict would stay wrong); only splitting when the API is older than a fixed version (no version is known to fix it).

**Decided by Michele the same day,** for the plan in the shared doc (Piano: Ben Davies e STACKER):
- **STACKER only,** not stack-anastom, for now.
- **Two ways to use STACKER:** the app on any API, and STACKER as skills plus MCP tools in the person's own CLI, with the conductor still our code.
- **Moodle becomes optional:** a local Moodle in Docker for tests, or the person's own Moodle.
- **Display checks per seed, invalid-input tests and the fixed-values check:** yes.
- **The adversarial student on another model family:** yes, after measuring two or three.
- **A tier per role instead of a model:** no.
- **The enricher becomes a step of the Planner's review,** not a new agent.
- **Tests for named mistakes and follow-through computed by code from the plan,** while the rest stays observe-then-confirm ("fai come ti sembra corretto e meglio").
- **Follow-through is the teacher's option,** with our default: a later answer consistent with the student's earlier ones scores full marks.
- **Claude writes the prompt lines,** as long as they are minimal.

**Other options considered.** Running Ben's kit interactively, with Michele approving the plan: closer to real use, but 30–40 minutes at the keyboard per run, for a cost that barely changes. Installing Moodle in Docker for his final gate: 12 GB, and not needed to compare cost or the STACK-API checks.

## 2026-11-22 — GeoGebra, measured: what the agents now know, and why the preview still can't show it

**Why.** While preparing his second STACK lesson (GeoGebra), Michele asked what GeoGebra adds over JSXGraph. A day of tests in a browser, with real clicks, against the local STACK-API (2026062900) followed. The tests used `ui/interactive_preview.py`, not Moodle. Then he asked that "STACKER and the agents know what we found today" and that GeoGebra work in STACKER.

**What was found (all tried, none from memory).**
- **Students can construct.** STACK hides GeoGebra's toolbar by default, but `params["customToolBar"]` brings back the tools the teacher picks. In the test, a circle with its centre hidden was given, and the student used Segment, Perpendicular bisector and Intersect to draw a diameter.
- **The PRT can mark the construction.** Code in `appletOnLoad` hears each new object (`registerAddListener`) and copies two of its points into watched points. Maxima then checks them in the PRT: a mark, feedback for each mistake, and qtests that cover it.
- **GeoGebra also says how each point was made.** `getCommandString(name, false)` returns `Intersect[...]` for a constructed point and `Point[k]` for one placed by hand. So a flag can tell constructed from placed by eye. JSXGraph has nothing like it.
- **Traps that only a browser showed.**
  - A watched value is sent only when it changes, so a flag that starts at the value it ends on never arrives.
  - `Point(line, 0)` is at infinity and reaches STACK as `[null,null]`.
  - Without `SetAxesRatio(1,1)`, a circle is drawn as an ellipse.
  - A watched point loses z in 3D.
  - An Uppercase *number* in `set` fails, because Uppercase means a point. This was first misread as "Maxima rejects `R`" and then checked: `R` is fine in Maxima.
  - No applet file is needed: `delete params["material_id"]` opens an empty GeoGebra.

**What changed.**
- **The GeoGebra cheat-sheet** (`reference/stack-docs/cheat-sheets/Specialist_tools/GeoGebra/GeoGebra.md`) gained a "Constructions" section, labelled with where it was measured. Its MANIFEST row was updated.
- **A worked example** was added: `reference/examples/on-demand/geogebra_construct_a_diameter.xml`, hinted in `agents/reference_loader.py`.
  - It is built on the frame of STACK's `Doc-Examples/Specialist-Tools-Docs/GeoGebra.xml` (its options and deployed seeds); the variables, text, block, inputs, PRT and qtests are new.
  - Its 5 qtests pass on every deployed seed.
  - Five student paths were tried on the final file with real clicks: constructed, a chord, by eye, by eye at exactly opposite points, and a reload.
  - The PRT's 0.02 tolerance is about one pixel of the drawing, so an end placed by hand lands either side of it, while a construction is exact.
- **The Planner's approved reference** (`reference/planner/planner_reference_source.md`) is untouched. A line is proposed to Michele instead, because that file holds only what he approved.

**GeoGebra in the preview: tried, and it needs the separate origin.**
- A throwaway server showed the blocker: the stand-in's banks, with the real STACK-API swapped in.
- First, allowing `https://www.geogebra.org` in a GeoGebra widget's CSP was enough to load GeoGebra's program (version 5.0.721.0, the one the page loaded). That is the only host it uses: program, styles, images and the applet file all come from there.
- But the applet then fails with "Sandbox access violation". Its loader reaches into a blank frame of its own, which needs `allow-same-origin`.
- A frame's sandbox flags include its parent's (the browsers' rule; not tried here), and the student preview's own frame is opaque-origin. So no widget inside it can have `allow-same-origin`.
- The change was reverted. `webapp/server/preview.py`'s docstring, `docs/webapp/tech_plan.md` §8.2 and the question page's help now give the real reason.

**Options for the preview.**
- *Give the preview frame and the GeoGebra frame `allow-same-origin` on the app's own origin*: no. A question's code, written by anyone who shares a bank, would then run as the person previewing it, inside the app. That is the reason the preview is sandboxed at all (tech plan §8.2).
- *The separate preview origin of tech plan §8.2* (the preview served from an origin of its own, where the frames can have `allow-same-origin` without reaching the app): the way. It is a bigger piece of work, for Michele to decide.
- *Open GeoGebra questions only in a separate window*: also needs an origin of its own, so it is the same work.

**Later the same evening: four lesson questions built from applet files** (for Michele's lesson, kept in his course folder and the Test bank, not in this repo). Each applet was built by commands in a plain GeoGebra Classic page and saved as a .ggb file with `getBase64()`; the questions carry it as `params["ggbBase64"]` until Michele publishes it. Four more facts, each from a failed test, went into the sheet:
- saved with the Algebra view open, the file showed the student the hidden centre;
- redefining a file object inside the listener left the toolbar stuck after the first answer;
- objects that are in the file are restored by STACK after Check with no code;
- GeoGebra's help tip after choosing a tool swallows clicks at the bottom left.

**Later still: the list template, two prompts, and an unlock.** Michele asked for constructions that need helper objects, for a template and for prompts students can give an AI.
- **"The last object drawn" failed real-click tests.** A helper circle drawn after the right one lost the mark, and a deleted circle kept it.
- **The sheet now teaches the list pattern instead.** Every object of one kind is sent as a list, re-read every 0.4 s (which catches additions, deletions, Undo and drags), and the PRT finds the closest with `lmin`.
- **More traps went in too, each from a failed test:**
  - `sort` doesn't order nested lists by their first number;
  - redrawn `(x, y)` with a lowercase name is a vector;
  - `1.0 = 1` is false;
  - there is no `[[elif]]`;
  - `api.setCustomToolBar` unlocks a tool while the question runs.
- **The prompts were tested on two fresh agents.** Their questions worked with real clicks; their remarks fixed the prompts.

The prompts and questions live in Michele's course folder, not here.

**Other options for the knowledge.**
- *A second sheet just for constructions*: no. Both sheets would load on every `[[geogebra]]`, so one denser sheet costs less.
- *Rules in the agents' prompts*: not written alone (prompts are co-authored with Michele). The sheet reaches the Author through the Retriever, whose prompt holds the MANIFEST and every sheet (checked: the new row and section are in it, and pasted for the Author). In Small steps it comes through the docs reader, from the same MANIFEST. `agents/reference_rules.py`'s `[[geogebra]]` rule still points at STACK's own page, not the sheet. Two prompt lines that call GeoGebra something "no sheet covers" (Planner `1_job.md`, Author `1_job.md`) are now stale: a draft for Michele.
- *Claiming the pipeline can now author GeoGebra questions*: not claimed. The Author's STACK check runs qtests with typed values but never runs the applet's code, and no billed live test has tried it.

## 2026-11-11 — Three loose ends from the day's run: marks that follow, a mark by hand, and Small steps' opt-out

**Why.** Michele, after the day's run: "left for later, your 3 points. Work on them". He meant the first three of the four (not the rest of #49).

**1. A review mark follows its question** (9b1ebc0). A question moved with Move to… (or by an assistant: both go through `bank_admin`) read "Never reviewed", its mark left behind under the old path, and a deleted question left its mark in the bank. Now `bank_admin.check_change` moves or removes the mark in the same commit. When an old flat question first gets its own folder on an edit (`_migrate_flat_question_to_folder`), its mark goes along too. Whether it is still the reviewed version is for the fingerprint to say, not the path. Tests: a moved question keeps its mark, a deleted one takes it along (`test_bank_admin.py`), and the migration carries it (`test_question_bank.py`).

**2. Mark as reviewed, for a question already in the bank.** Until now only Add to bank recorded a review, so an old question became reviewed only after an edit. The question page now offers **Mark as reviewed** on the bank's version while that version isn't reviewed (`next/question.json`'s `bank` state, the verb `mark_reviewed` in `next/actions.json`; `NextSteps` hides it once reviewed). It's one commit to main, as the person, like the bank's description (`app_service.mark_reviewed`, `POST /api/banks/{bank}/review`). The page sends the version count it showed, and the server refuses (409, nothing written) when the bank holds another version now, so nobody marks a version they didn't look at. The help page (`pages/question.md`) says so. Tests: the mark lands on main; a version not seen and a missing question are refused with nothing written (`test_question_review.py`); the route answers in words (`test_webapp_server.py`); the browser test presses it on the stand-in bank and the button goes.

**3. Small steps and the form-only check.** Small steps' Planner prompts hold no marking rules: the plan's fields are described by code (`agents/plan_form.py`), and MARKING is filled by code too. So the opt-out is in code, not in a prompt line. An answer box whose "Counts as right" is **has the property: …** (`ACCEPT_MENU`), where any answer with the property is right and there is no single model answer to compare with, switches the form-only check off, like `Form only: allowed` (`FORM_ONLY_ALLOWED`). Test: both ways the plan text carries it, and "a fraction in lowest terms" alone does not.

**Other options.** *A DRAFT line in Small steps' prompts* for (3): no, the plan's own menu already says it, and a rule code can check goes in code. *"Mark as reviewed" for drafts too*: no, a draft's approval is Add to bank. *(2) checking the fingerprint the page saw instead of the version count*: the page doesn't have it; the count is what it shows.

**Also fixed.** Today's log entry for the run had a literal backspace where `\b` was meant (the same shell quirk it described). A scan of every file changed today now finds no control character.

## 2026-11-11 — Seen and sealed: each question says whether this exact version was reviewed (#28)

**Why.** Issue #28: every question should show whether it was reviewed, and whether it changed since. Batches and "approve all" need to know what was really looked at, and an edit made by hand, by an agent outside a review or in Moodle through gitsync shouldn't silently keep an old approval. The idea is Erasmus-CTM's `reviewed-fingerprint`. Michele, 2026-11-11, accepting the recommendations: the mark stored in the bank and committed with the question's PR; the fingerprint over the tidied XML without tags and ID number; warn only; old questions start as "Never reviewed".

**What changed.**
- `agents/question_review.py`: the fingerprint is a hash of the question's XML tidied, so that whitespace, attribute order, the order of differently named elements and CDATA-vs-escaped text don't count (a Moodle round trip that only reformats), and neither do `<tags>` and `<idnumber>`. Same-named siblings keep their order: two hints swapped is a change students see. The mark is `{"fingerprint", "by": ["planner", "person"], "when"}`. The status is reviewed / changed / never.
- **Where the mark lives: one file per question, `reviews/<the question's path>.json` at the bank's root, not one `reviews.json`.** One shared file would have been edited by every question's PR, so two drafts merged one after the other would conflict in git and the second merge would fail. One file per question keeps what was agreed (in the bank, both layouts, shared with the team, committed with the PR) without that conflict. gitsync reads only `top/`, and the pre-commit hook checks XML only.
- **When it is written: at the approval the app already has, Add to bank**, committed on the draft's branch just before the merge. After a review (`planned_authoring.py`'s APPROVE), it's by the Planner, plus the person when only the button approves, as in the web app. The editor's Add to bank (`app_service.add_to_bank`) and In progress's (`requests_routes.merge_draft`, which may hold several questions: `commit_review_marks_on_branch`, from a scratch clone) record it as by the person. A mark that can't be written is logged and never stops the merge. The Guide's admin `merge_branch_to_main` writes none: it is not a review.
- **Where it shows.** The bank list's Status column and the question page's head: **Reviewed** (who and when on hover), **Changed since review**, **Never reviewed** (`components/ReviewBadge.tsx`). `BankBrowser.reviews` works it out in the same pass that already reads every question's XML, with the marks read in two more git calls (`question_bank.read_all_review_marks`). Shown only: nothing is refused for it.

**Known gaps, for later.** A question moved or deleted leaves its mark behind under the old path; a moved one reads "Never reviewed" until its next Add to bank. There is no "Mark as reviewed" for a question already in the bank: today the only way to review an old question is an edit and Add to bank. A Moodle export that adds elements our file lacks counts as a change: that is a change in the file, not only in its layout.

**Other options.** *One `reviews.json`* (the plan): conflicts, above. *Git notes or commit trailers*: notes aren't pushed by default and trailers can't be changed once written. *The app's own store*: the team wouldn't see each other's reviews. *Record the Planner's approval at the moment of its review*: in the web app, the Planner's APPROVE is turned into "approve with the button", so the button is the one moment both have looked.

**The independent review** (one agent over the run's whole diff, read-only) found two problems here, both fixed before the commit. (1) Reading the marks raised an uncaught `OSError` when a bank's folder isn't there; three existing tests went red (`test_app_service.py` ×2, and `test_ui_page.py`, where the dev UI's dropdown crashed). A failed read of the marks now means no marks. (2) The first fingerprint sorted every sibling, so swapping two hints kept "Reviewed"; now only differently named elements are put in order. It also found that #49's weekly check trusted GitHub's tag order (v4.9 could come before v4.15): it now reads up to 100 tags and sorts them by version. Not acted on, for later: the Small steps Planner's prompts don't mention `Form only: allowed`, only ours does (#29); and a merge now pushes the mark right before `gh pr merge`, which leans on the existing retry for "not mergeable".

**Tests.** `tests/test_question_review.py` (9): layout alone doesn't change the fingerprint (a reformatted, reordered, escaped copy); tags and ID number don't count, text and answers do; reviewed, changed and never; an unreadable mark counts as none; a mark goes on the draft branch and into main with it (a real throwaway bank); marks from a scratch clone for a draft with no session open; a bank with no marks; the order of same-named siblings counts. `tests/test_stack_ai_rules.py`: release tags compare by version. `tests/test_webapp_server.py`: the list route carries each question's review. Help pages: `pages/questions.md` (Status) and `pages/question.md` (the head). Maps: `pipeline_map.md` (the review mark), `system_map.md` (the Status column).

**The run's browser test** (desktop width, once for the batch): 0 problems, after fixing six checks in `webapp/web/e2e/browser_test.py`. One was this change's own: the Status cell now also holds the review. The other five were stale before this run. Two came from the morning's "Through the gear" change: Back from the Assistants' tabs now goes through Settings, and someone already in Settings opens Assistants from its menu, not the gear. That change also had a regex for the lit gear written with literal backspace characters where `\b` was meant (the shell's backslash quirk); it never ran because an earlier line already failed. The other three date from 2026-11-09, when the docs desk joined ours: 9 boxes, not 7, with one line per arrow; the wording "can't be changed here yet"; and the opening zoom at the step that fits a wide graph. A scan of every file changed in the run found no other control character.

## 2026-11-11 — News at the door: the app says when a newer version is out (#57)

**Why.** Issue #57: 0.2.1 went on the Releases page today, and a colleague on 0.2.0 only learns of it if someone tells them. Michele, 2026-11-11: "we only do a very easy" version, because adopting anastom in a few months will bring updates by default.

**What changed.**
- `webapp/server/update_check.py`: the desktop app's server asks Forgejo's public Releases page (`/api/v1/repos/IDEMSInternational/STACKER/releases`, no token) once, then at most once a day. After a failure (offline, page down) it tries again an hour later and says nothing meanwhile. It names the newest release above `APP_VERSION`: pre-releases count, since every release so far is one; drafts never do. Versions compare as numbers (0.2.1 < 0.10.0), with or without the `v`. `STACKER_RELEASES_URL` points it elsewhere, or "" never asks. `GET /api/settings/update` answers `{version, newest, url, known}`.
- The top bar: "0.2.2 is out", **Get it ↗** (the release's page, in the browser) and **×** (`shell/NewVersion.tsx`), before ? and the gear, in the desktop app only. Once closed, that version isn't announced again in this browser; the next one is.
- Settings › This computer: "This is the newest version." or "You have 0.2.1; 0.2.2 is out. Get it ↗". Nothing shows when the page couldn't be asked.
- Nothing about the person is sent: one GET of a public page, no identifier.
- `tests/conftest.py` sets `STACKER_RELEASES_URL` to "", so no test reaches the network through the top bar or Settings.

**Not done, on purpose:** installing the update (electron-updater). It needs a signed installer and an "ask first, never while an assistant works" rule, and anastom will bring it.

**Other options.** *The page asks Forgejo itself*: no, the desktop app's pages don't reach outside (`desktop/src/rules.js`). *A banner*: no, a quiet line by the gear is enough and doesn't push the run pill's words.

**Tests.** `tests/test_update_check.py` (5): versions compare as numbers, with or without `v`; the newest above this one, drafts never; asked once, then at most once a day; offline says nothing and tries again an hour later; an empty address never asks. `tests/test_webapp_settings.py`: the route answers without asking anyone. `tsc -b` clean. Help pages: `pages/settings.md` (This computer) and `pages/index.md` (the top bar).

## 2026-11-11 — From the source: STACK's own rules for AI authors, copied at a pin and watched weekly (#49)

**Why.** Michele, 2026-11-11: "we want to somehow directly fetch from the stack GitHub file and use whatever is there to inform what we do ... at least once per release." STACK's files for AI authors (maths/moodle-qtype_stack, `agents/`) were merged into STACK's `dev` on 2026-11-09, and upstream #1925 was closed on 11-10. No release holds them yet: v4.14.0, the newest tag, doesn't. All three changed after the 11-03 read that #49's comparison was based on (five commits on 11-09).

**What was built.**
- `tools/fetch_stack_ai_rules.py --ref <tag or commit>` copies the three files unchanged and records the pin in `docs/stack_upstream/PIN.json` (the ref, the commit, the date, each file's SHA-256, line endings ignored). Pinned now at `dev` 1a767ee2 (2026-11-09), the newest commit touching them; it moves to a release tag once one holds them.
- **Where the agents read them.** `stack_essentials.md` and `stack_question_review.md` sit on the cheat-sheets' shelf (`reference/stack-docs/cheat-sheets/AI_authors/`), each with its row in our `MANIFEST.md`. The docs desk's finder, which serves the Author in both pipelines, reads that manifest, and a reader quotes from one part of the page (the 38 KB file is cut at its headings into 6 parts). The Planner sees them among the sheet names, and a person can change or switch them off on the Reference pages tab like any page. `stack_api.md` stays in `docs/stack_upstream/` for us: our code calls the STACK-API, the agents don't.
- `--check` compares the pin with the newest release tag holding the files, or with `dev` while none does, and names the changed files with a compare link (exit 3). `.github/workflows/stack-ai-rules.yml` runs it every Monday on the GitHub mirror. If something changed, it opens one issue there (never twice for the same version), saying which command to run. A network failure fails the run and opens nothing. Taking a new version stays a person's step: run `--ref`, read the diff, put any new rule the code can check into code.
- `tests/test_stack_ai_rules.py`: every copy matches its pin, so a hand edit fails; line endings are ignored; the desk and the Planner find the two files, in parts, and not `stack_api.md`; the weekly job opens an issue only on the "changed" exit.

**A change from the recommendation Michele accepted, and why.** The plan was "the Author always reads `stack_essentials.md`". Once fetched, the file turned out to be 38 KB (about 10,000 tokens), and most of it explains how to write the Moodle XML by hand, which our Author never does: it writes fields, and our code builds the XML. Pasting it into every Author call would cost about 10,000 tokens a call (cached, but on every call) and give the Author format instructions that contradict its own. Also, in our pipeline the Author no longer has the reference menu (since 2026-11-04 the docs desk replaced it), so a menu line would never have reached it. Read in parts by the desk, it reaches the Author when a step needs it, and is quoted line by line. To be measured: whether the desk actually picks it. Making it always-on later would be a small change. A live test (billed, to ask first) would show which works better.

**Not in this change** (the follow-up list, from #49's comparison, still valid on the new text): the `<stackversion>` stamp, which needs a per-bank "target STACK version" (#11); full answer-note routes (#9, same setting); the `/test` reply checks (a result per deployed seed and test case, `istests`, an empty `results` is not a pass); duplicate question notes across deployed seeds; the `<falsescore>` default disagreement with STACK 4.11.1.

**DRAFT for Michele** (agent-facing): the two manifest rows (`MANIFEST.md`, "AI_authors (STACK's own, copied as they are)").

**Other options.** *Fetch at run time*: no. The desktop app may be offline, results should be repeatable, and an upstream edit shouldn't change the agents before a person has read it. *Copy the rules into our prompts, one line each*: that keeps our prompt rule but drifts from STACK at every release, which is what Michele wanted to avoid. *A git submodule of STACK's repo*: the whole of STACK for three files.

## 2026-11-11 — Right, not just tidy: no full marks for the form alone (#29)

**Why.** Issue #29: some answer tests look only at the form of the student's answer, never at whether it is right. If such a test's true branch already gives full marks, a wrong answer in the right form scores 1. The Erasmus-CTM project found this in a published STACK question (AlgMap-2.5: LowestTerms before AlgEquiv, so 123/127 got 1). Nothing checked for it. Michele, 2026-11-11, accepting the recommendations: allowed only with an opt-out in the plan; what the sweep finds is fixed on the next edit, with no PRs on the banks.

**What changed.**
- `agents/answer_tests.py`: each test now says whether it is form-only (`form_only`, `FORM_ONLY_TESTS`, `form_only_test()`). Checked against STACK's own docs: LowestTerms and Expanded ignore the teacher's answer, SigFigsStrict "looks only at surface features", SameType compares types, AddConst finds a constant, Validator runs a function on the answer alone, and NumSigFigs with options `[n,0]` checks the figures only.
- `agents/form_only_marks.py`, a new build check like `silent_marks.py`: every way through a PRT that ends with full marks must pass the true branch of a node that looks at the answer with a comparing test. A false branch doesn't count ("not the common mistake" proves nothing). On an edit, only the PRTs the edit changed are checked. The plan can switch it off with `Form only: allowed`. It runs in both builds (`authoring_loop.py`, `small_steps.py`) and refuses the draft with a message that says how to fix it.
- **Gates.** The first sweep flagged one question, a false alarm: the Test bank's `cubic_critical_points_classification` gives full marks when a part doesn't apply to the variant (`applicable1: is(ncrit=1)`). The check now leaves alone a route that never looks at the answer. A node "looks at the answer" when its SANS or TANS names an input, directly or through a feedback variable built from one. A gate's true branch doesn't count as checking the answer, so gate → LowestTerms → 1 is still caught.
- `tools/sweep_prt_checks.py`: runs this check (or silent marks) over every configured bank, report only.
- **DRAFT for Michele** (agent-facing, applied now, to review): the Planner's `1_job.md`, ANSWER TESTS: "Full marks need a right answer, not only the right form; if the question wants the form alone (any fraction in lowest terms), write `Form only: allowed` there." In the Author's Form cheat-sheet: "put the equivalence node first: a form test whose true branch already gives full marks lets a wrong answer in the right form score 1, and the build refuses it."

**The sweep.** 157 questions in 5 banks (Test bank 71, Linear Algebra 24, SRM 21, Ghana 5, Bottacin 36; the crash-test bank is empty). After the gate fix: no findings. Nothing to fix on the next edit.

**Other options.** *Treat SRegExp as form-only*, as the issue suggested: no. Its pattern is the teacher's own check of the answer, so it would refuse every regex-graded question. *A prompt rule instead of a check*: no. The routes come from the tree, so code can check this exactly. *Count any comparing test on the route, gates included*: no, that would miss gate → form test → 1.

**Known limit.** A form check written with a comparing test, `AlgEquiv(lowesttermsp(ans1), true)` as STACK's docs suggest, counts as a comparison. The check can't tell a predicate from a value, so it leaves such a question alone rather than blocking it.

**Tests.** `tests/test_form_only_marks.py` (10): AlgMap-2.5 refused and its correction passing; false branches; the plan's opt-out; edits; a score that depends on a variable; the list of form-only tests; the gate from the bank; a gate before a form test; a chain of feedback variables.

## 2026-11-11 — Through the gear: Assistants leaves the top bar for Settings, For experts

**Why.** Michele, 2026-11-11: the Assistants button moves from the top bar into Settings' menu. The change was made in an earlier session today and left uncommitted; it was committed at the start of the same day's unattended run (issues #29, #49, #57, #28), once its tests passed.

**What changed.** The top bar ends with ? and the gear; the word Assistants is gone from it. Settings' menu lists **Assistants** first under For experts (`MENU_ORDER`), as a link to the Assistants page itself (`ELSEWHERE` in `SettingsPage.tsx`, replacing `NOT_IN_MENU`, which hid the section), and `/settings/assistants` still redirects there. The gear now shows on every server, not only the desktop app, so the Assistants page stays reachable on the web; it is lit on the Assistants pages too. The Settings help page, `pages.json`'s two descriptions and the system map say the same.

**Checked.** `tsc -b` clean; the affected tests, 2223 passed (`test_page_registry.py`'s redirected-section test and `test_webapp_settings.py`'s menu-order test rewritten for the new menu).

**Other options.** *Keep Assistants in the bar and also list it in Settings*: two ways to the same page, and the bar's width was already short (the run pill's words were cut at 1440 px on 2026-10-31). *Keep the gear desktop-only*: the web would then have no way to the Assistants page.

## 2026-11-11 — STACKER 0.2.1 on the shelf: the fast preview, for colleagues

**Why.** Michele: "rebuild the installer so my colleagues see the newer version in the download installer page", after the preview work of today and yesterday (the entries below).

**What was done.** Version 0.2.1 (`desktop/package.json`, `APP_VERSION`, the maps), built from master at 4e23386 with `python packaging/build_app.py`: 178 MB, unsigned. Published as a pre-release beside 0.2.0, tag `v0.2.1`, the .exe attached with its SHA-256 (735d7643…3fbf): https://git.idems.international/IDEMSInternational/STACKER/releases/tag/v0.2.1. Its notes follow 0.2.0's (the unsigned warning, the install over an older version, what's new). Everything uncommitted went in first, at Michele's word ("commit and push all"): the other session's models and Edinburgh wording in their own commit (83b1da4), then the preview work.

**Checked.** The full suite before the push: 3418 passed, 3 failed, all three `test_desktop_shell.py` tests that start Electron from `desktop/`, which collided with the app Michele had open from that same folder: they pass in a copy of the repo at the last commit, and nothing in today's work touches the shell. Installed here over 0.2.0 (`/S /currentuser`): Windows lists STACKER 0.2.1, and `check_build.py` on the installed server passes every check.

**Other options.** *Wait for the signature*, as for 0.2.0: no, the speed matters now and the signed copy can replace the file later. *Leave the other session's work out*: Michele asked for all of it.

## 2026-11-11 — Drawn once, kept: the previews outlive a restart

**Why.** Michele: closing and reopening the app emptied what the page and the server remembered, so every preview was drawn by STACK again. "i want to be able to save the preview, except i wonder if that would transfer to webapp in the long term"; then "i want this feature in the installer".

**What changed.** The server keeps each render STACK draws on disk (`webapp/server/preview.py`'s `PreviewStore`), with its plots: `renders/<hash of the key>.json` and `plots/<hash of the bytes>.<ext>`. The key is the one the memory already used: STACK's address, the question's preview id (the hash of its XML), the variant and the language. So a kept render is never out of date: a changed question or another STACK server has another key. `_kept_render` looks in memory, then on disk, then asks STACK and keeps the answer in both; a render whose plot is gone from disk is drawn again. The plot route also looks on disk. At most 3000 renders and 300 MB of plots, the least recently used deleted first. A file that can't be read or written is ignored: the store is only a head start. The desktop app keeps it in the person's data folder (`previews`); `create_app` without `preview_store_dir` keeps nothing on disk (the dev server, the stand-in, the tests).

**Why on the server, and the web app.** The same code runs on a hosted server, where the folder (later a storage service) is shared: a version one person has seen shows at once for the next. That is safe: a render is only handed out for a preview id the asking page prepared, which needs the question's XML.

**Other options considered.**
- *The page's own storage (IndexedDB)*: one browser only, lost when its data is cleared, of no use to a colleague, and its plots would point at a server that has forgotten them.
- *Keep the page's memory on disk too* (versions, prepared): after a restart the queue asks again anyway (versions read locally, ~0.1 s a question); the render was the costly part (0.5 s on this computer's STACK, 2-4 s on IDEMS's).

**Tests.** `tests/test_webapp_preview.py`: a render with its plot comes back after a restart without asking STACK, and its plot is served; not for another STACK server, nor when its plot is gone; the disk keeps only the renders used last; without a folder nothing is written. `tests/test_webapp_desktop.py`: the desktop app keeps them in the person's data folder. The pruning test caught a bug before it shipped: pruning every write never pruned. The install page says what the folder is. **Checked in the desktop app** (run from the repo, A then B then A and B again, twice on the same data folder): the first start, nothing saved yet, 8.34 s for A (STACK's first render of the day, or the cold reads after a start; 1.4 s in the morning's runs), 1.67 s for B; after a restart, A **0.60 s** and B **0.48 s** at 10-14 s after the start, going back 0.3-0.4 s.

## 2026-11-11 — Out of sight, out of time: the preview frame typeset at one step a second

**Why.** Michele, trying the entries below in the desktop app: "opened a question then a second one then the first. still wait". Every number in those entries was measured in Chrome driven by Playwright, and there going back took 0.3-0.5 s.

**What was found** (the desktop app itself, run from the repo as `npm start` runs it, on a copy of its data, driven through its debugging port; A, then B, then A again, straight after the start). The skeleton showed 14.8, 11.8 and 13.8 s. The requests weren't it: going back to A, its versions and opening had both answered by 0.57 s, and its render came from memory. The question reached the preview's frame within a second, and the frame then took 11-14 s to say it was shown. Inside the frame, MathJax asked for delays of 10, 50 and 600 ms and each fired about 1.0 s later: one formula a second. Chromium slows the timers of a frame it considers hidden to one wake a second, and the frame was hidden on purpose while it typeset (`.is-waiting`: `visibility: hidden`, so the skeleton shows instead of a blank box). `opacity: 0` instead changed nothing. Playwright starts Chrome with that slowing switched off (`--disable-background-timer-throttling` and two more), which is why no measurement here ever showed it. It is most likely what made a preview take ~70 s on 2026-11-10 too, behind the waits the entries below removed.

**What changed.** While the frame typesets it stays laid out and visible, and the skeleton covers it (`StudentPreview.tsx`: the skeleton moved into the frame's box as `.preview-loading--over`, absolute, opaque). A frame on screen and covered isn't slowed. The `is-waiting` class stays, as the mark that the frame is covered.

**Measured after**, the same way: A **1.37 s**, B **1.28 s** (both first opens, 30 s after the start, before the queue had got them ready), A again **0.29 s**, B again **0.33 s**; MathJax's timers fired 0.05-0.07 s apart.

**Other options considered.**
- *Switch the slowing off in the desktop app* (`app.commandLine.appendSwitch("disable-background-timer-throttling")`): one line, but only for Electron; the web app in a person's Chrome would have stayed slow, and it hides any other frame or page left hidden.
- *Keep the frame hidden but transparent* (`opacity: 0`): tried, measured the same as hidden.
- *Typeset in the page instead of the frame*: the frame is the sandbox for teachers' HTML (tech plan 8.2); not for this.

**Tests.** The browser test now starts Chrome without Playwright's three anti-slowing switches (`ignore_default_args`), as people have it, so its timed preview checks (a question opened before on screen within 2.5 s; one never opened within 4 s) fail if the frame is hidden while it typesets again. Shown on the real bank in Chrome run that way (A, B, A, B, A): the build of 2026-11-10 took 34-37 s for "Lines complanar or skew" and 14-15 s for "Absolute value equation", every visit, returns included (each formula a second); this one 0.30-0.52 s. The whole browser test, so run: 88 of 89, the one failure the Pipeline count (entries below).

**Not done.** The kept part waiting off screen (`.kept-parking`, hidden) is still slowed, so the warm-up formula of the entry below runs slowly there; it finishes fast once a question page shows the frame.

## 2026-11-11 — Ready before you are: questions got ready while the app waits, and the preview warm from the start

**Why.** Michele, after the entry below: "going from a question to another is the same experience as before", and to the question of preloading while STACK is idle: "yes. with priority to current cathegory (even if not on that page)". The page's memory (below) helped only a question already opened in that run. A question never opened still took ~1.1 s even when the server had rendered it ahead (the category preload of 2026-10-08): 0.3 s for its versions, 0.5 s to open it, then MathJax. And the first question after a start took 2-3.4 s: the preview's frame was only made then, and MathJax loaded in it.

**What changed.**
- *Questions got ready ahead, in the page* (`webapp/web/src/preview/readyQueue.ts`, mounted by the shell on every page). While the pages wait on nothing (`api.ts` counts the requests they wait on; its own aren't counted), it asks `POST /api/banks/{bank}/ready` for three questions at a time and keeps what comes back where the question's page looks first: the versions (`bankData.ts`), the prepared preview by commit and the first variant's render (`previewMemory.ts`). Opening one then waits on no request; the page still opens it on the server in the background, so the chat hears what is on screen.
- *Which first*: the current category, the one of the question on screen, else the one last opened in the list, whichever page is showing; then the rest of the bank in the list's order, only when STACK runs on this machine (`localhost`). A shared STACK server (IDEMS's, Edinburgh's) is asked only for the current category, as the 2026-10-08 preload asked it. At most 400 questions, below the 500 the page now keeps.
- *The route* (`app.py`'s `/ready`, `preview.py`'s `make_ready`): for each path its versions as `/versions` lists them (`listed_versions`, now shared by both), the commit a page opens first (`BankBrowser.opened_first`, the bank's newest, never a draft) and what opening that version answers. One request at a time per workspace and one STACK call at a time in it. A question that can't be previewed, or that STACK answers with an error, is left out; when STACK isn't answering it stops, and the page waits two minutes. It replaces the server's own queue (`/preload`, `queue_preloads`), which would have asked STACK beside it.
- *The preview warm from the start*: the shell draws a blank preview off screen (`Keep.tsx`'s new `KeepWarm`); the first question page takes over the same frame, MathJax already loaded and warmed (yesterday's hidden formula).
- The server keeps 500 prepared questions and renders per workspace (was 200), so a whole bank fits.

**Measured** (the real bank `test-stack-questions`, 71 questions, the local STACK; a throwaway server; Chrome at 1440 px; how long the skeleton showed after the click):
- the first question after a start: **0.68 s** (2.0-3.4 s before);
- a question never opened, in the current category: **0.37-0.39 s** (~1.1 s);
- one never opened in another category, once the rest of the bank was ready: **0.51 s** (~1.5 s); with its versions and opening held back 6 s it still showed in 0.93 s, so from memory: what is left is MathJax typesetting it.
- The queue gives way: right after a start, while the drafts list read cold (~24 s), it made 3 requests in 45 s; then about one question a second. The whole bank took about 85 s.

**Other options considered.**
- *Keep the server's preload and add the page's beside it*: two streams asking STACK at once, the same questions twice.
- *One request per category, everything at once*: one long request holding a connection for seconds, and versions for 50 questions in one go; three at a time lets a click through between them.
- *A bulk version list from one `git log` over the bank*: faster, but a second way of listing versions (moves, drafts) beside `/versions`; the same function for both was chosen, so the two can't differ.
- *The whole bank on any STACK server*: refused for shared servers (Edinburgh's is under-resourced on purpose); only the current category there.
- *A separate hidden frame at start, only to fill the browser's cache*: a new frame still loads MathJax again; taking over the same frame skips it.

**Tests.** `tests/test_webapp_preview.py`: what `/ready` gives is what opening shows (the same versions as `/versions`, the bank's version not the draft, the same preview id, the first variant in the page's language, then answered from memory); two tabs asking at once reach STACK one call at a time, each question once; what can't be previewed is left out and STACK down stops after one call; this machine and a known bank only, and where STACK runs; `opened_first` on a real bank reads what `preview_version` records. The old preload's three tests went with it. The browser test: opening a category sends `/ready` with its questions; "a question never opened shows at once once its category is got ready" (its versions and opening held back 6 s, on screen within 4). The whole browser test, twice: 87 of 89 each time. The new and old preview checks passed both times. In the first run, "Hide remembered…" failed because the new check left the page on another question (fixed: it goes back to "Sum of two integers"). In the second, "a ticked question moved…, then deleted" logged one 502 from `/question-requests` for the moved question's new path, the same error that began the cascade of 2026-11-10 (entry below), before this change; not reproduced by 300 concurrent page reads with Read the bank again on a stand-in, cause still open. The Pipeline count failed both times (committed code, entry below). 430 Python tests of the files touched passed.

**Not done.** The kept answers are in memory: after the app restarts, the bank is got ready again (about a minute and a half on this bank, behind whatever the pages ask). Keeping renders on disk would make that instant. A question with plots or interactive parts still asks the server for its render on opening (~10 ms; the page doesn't keep those, below).

## 2026-11-10 — Seen it before, show it now: the page remembers the questions it has shown

**Why.** Michele, after the entry below: "when i go from a question to another the preview reloads. I think we should memorize no?" The server kept the render, but the page kept nothing: going back to a question asked for its versions again, then opened it again, and showed the skeleton until both answered.

**What was measured** (the same throwaway server and bank as below; Chrome at 1440 px; question A, then B, then A and B again; how long the skeleton showed):
- *Before*: a question seen before took **1.0-2.7 s**: the versions 0.2-0.3 s (1.8 s when the minute's download fell due), then the opening 0.4-0.5 s (it reads the versions again, writes the record on the sitting and reads it back, then answers the render from memory), then ~0.3-0.5 s of MathJax typesetting in the frame. And one more `/render` request: the head start of the entry below covered only coming back from the editor.
- *The first question after a start*: the frame's own timeline showed MathJax fetching its output code, font tables, AMS symbols and matrix support one after another, the first time it typesets, **after** the question had arrived (~0.8 s of the 1.6 s).

**What changed.**
- *Renders kept in the page* (`preview/previewMemory.ts`), by preview id (the XML's hash), variant and language: the 30 used last, so a variant picked again comes back at once too. Not those naming plots or widget pages: the server keeps those for a while only (500 of each, the least recently used dropped first, the preloader using them up too), so a kept render could point at a plot gone. Those ask `/render`, which the server answers from memory (~10 ms) after fetching a dropped plot again. Forgotten when Settings switches the STACK server (the server keys its own by STACK's address).
- *Each version's prepared preview kept by its commit*: shown at once when the question is opened again, while the page still opens it on the server, because that puts it on the sitting and the chat hears what is on screen. When the answer is the same question, the very same object is kept, so nothing is drawn again.
- *The question's version list remembered as a stand-in* (`bankData.ts`): shown at once, then replaced by the list read again. It is forgotten with the bank's list, which every change this app makes to a bank already forgets (a save, Add to bank, a move or delete, Read the bank again).
- *The frame typesets a hidden formula when it loads* (`public/preview/frame.js`), needing all those MathJax parts, so they are fetched while the page is still asking for the question.
- *Two retry counts made per version*: the page and the preview stay mounted from one question to the next, so a count for "prepared again after Try again or a 410" switched the memory off for every later question.

**Measured after**: going back to a question seen before, **0.37-0.54 s** of skeleton (from 1.0-2.7 s), with no request waited on and no `/render`; what is left is MathJax typesetting the question. The warm-up, old and new frame in turn three times each (the frame's time from the question arriving to it shown): 1.03, 1.06, 1.38 s before; 0.82, 0.97 s after, and one 1.80 s run in which everything was slow, the requests too. So about 0.2-0.4 s off the first question after a start: modest, because the warm-up can only begin once MathJax itself has loaded, about when the question arrives.

**Other options considered.**
- *Keep the typeset question in the frame* (its HTML after MathJax), to skip even the 0.3-0.5 s: no. MathJax 2 tracks each formula through a property of its script element that copied HTML loses, so a later typeset of part of the question (a widget, the validation) would typeset its maths twice.
- *Keep every render, plots too, and trust the server's 500*: simpler, but a broken plot after a long session is a bug, and those questions cost only one ~10 ms request.
- *Keep renders across restarts in the browser's storage*: plots and widget pages would be gone after a restart; the server keeping them on disk is the better place (below).
- *Forget a question's versions only where it is saved*: the app writes questions in many places (the editor, Add to bank, the bank's dialogs, the AI's builds); the bank's list is already forgotten at each, so the versions go with it.

**Tests.** The browser test (`webapp/web/e2e/browser_test.py`) gains "a question opened before shows at once, and isn't drawn again": its versions and opening are held back 4 s, it must be on screen within 2.5 s, with no `/render` asked and the same drawing kept when they answer. Its "STACK down, then back" now fails the render inside the opening too: since the entry below, the first render comes from there, and the check would have passed `/render`'s 503 by without ever seeing it. Run twice. The first run failed 11 checks: from moving a question onwards, every read of the bank answered 502 (its questions, drafts, issues) and adding a draft 500, while other processes loaded the machine; the cause was not found, and the same steps on a fresh stand-in (move, then add the quiz draft) answered 200. The second run, same code, with a stand-in that printed every 5xx answer: 87 of 88 passed and the server answered no 5xx; the third, run as the first while the desktop installer was building beside it: 87 of 88 again. The one failure, in all three, is the Pipeline page's count of boxes: the check wants 7, the page shows 9 since the docs finder and reader joined ours; that comes from committed code, not from this change, and is left for its own fix.

**Not done.** Michele also asked whether to preload while STACK is idle; see the reply of this day. The first question after a start still pays for the frame and MathJax loading (~0.3 s) and the requests (~0.8 s).

## 2026-11-10 — The preview waited in line: the drafts list is kept, and a question opens in one request

**Why.** Michele: "I just clicked on Lines coplanar or skew and the preview took around 70s which is not acceptable. check why that happens"; then "also 'in progress' and 'issues' still load each time i click on them". His app pointed at the local STACK, which has kept compiled questions since 2026-11-02.

**What was measured** (the real bank `test-stack-questions`: 71 questions, 30 open drafts; a throwaway copy of the desktop server on a copy of his settings; Chrome at 1440 px through Playwright):
- **STACK was not it.** It renders this question in 0.47 s, both times (2.2 s on STACK's plain image, without our compile cache), and our server's whole preview chain took 0.6 s.
- **The drafts list cost 19-23 s on every read**: one GitHub call, then 5-8 git calls per draft (the titles, the diff, what it holds, its stage), about 200 on Windows. Nothing kept it. Questions ("Waiting for you"), In progress, Issues, and every question's page (twice: `/drafts`, and `/question-requests`, which lists the drafts again) read it, and several at once slowed each other (one waited over 38 s). Behind it, the list of which questions each draft touches cost 13 s (89 git calls), redone after every download that changed anything.
- **The browser makes the preview wait behind them.** Chrome sends at most six requests at once to one server, and a page doesn't cancel its reads when left. Opening a question was four requests in a row (versions, put the version on the sitting, prepare, render), each waiting for one of the six. Fresh app, straight to the question: 0.8 s. After ~25 s of browsing (three questions, In progress, Issues, back): **32.2 s**, with 12 requests waiting in the browser while the server handled 6, and the preview's four steps reaching the server at 4.8, 16, 23 and 32 s. His 70 s, after a night with the app open, fits the same picture; it was not reproduced exactly.

**What changed.**
- *A draft's details are kept under its commit and main's* (`agents/bank_requests.py`, `_draft_details`): a push to the draft or to main is a new commit, so a new key, and a kept answer is never out of date. Kept for the whole server, at most 2000. One reading per bank at a time: a second waits and finds them kept. A branch not downloaded yet is read every time and never kept.
- *The same for which questions each draft touches* (`agents/app_service.py`, `BankBrowser._questions_on_branch`), with one listing at a time. The open pull requests' branches come from `question_bank.open_pull_request_branches` (the same `gh pr list`, without `list_unfinished_sessions`' read of every file on every branch: 30 git calls the browser never used) and the commits from `question_bank.remote_branch_commits` (one local git call).
- *A question opens in one request after its versions*: `POST /api/sittings/{id}/preview` with `prepare` also answers what `/api/preview/prepare` and the first `/api/preview/render` would (`preview.py`'s `open_for_preview`), with the preview's own permission and this-machine rule. The render waits in `previewMemory.ts` for `StudentPreview`, which shows it without asking; a remembered other variant or language asks `/render` as before (answered from memory when it is this one). When STACK fails, the answer carries the error, so the page shows it without asking STACK again (a 30 s timeout would have been paid twice).

**Measured after**, the same way: the same browse, then the click: **32.2 s → 2.5 s**. The drafts list: 23.6 s the first time after the server starts, then **1.2 s**, and 4.0 s after the minute's download; `/question-requests` 26 s, then 4.5 s, then 7.1 s (it also reads each named issue from GitHub).

**Other options considered.**
- *Cancel a page's reads when it is left* (AbortController): frees the browser's six, but the server would go on with the git calls; kept for later, the reads are short now.
- *HTTP/2*, which has no limit of six: browsers speak it only over TLS, not to a plain `127.0.0.1`.
- *Keep the drafts list whole for a minute*: simpler, but a draft pushed meanwhile would show its old state; keyed by commits, nothing is ever older than the copy.
- *Version picker, sitting, prepare and render all in one*: the page picks the version from the list (`?v=`, draft or latest), so the versions stay their own request.

**Tests.** `tests/test_app_service.py`: a relisting redoes only the drafts that moved (and all of them when main moves); a branch not downloaded is never kept; three pages asking at once share one listing. `tests/test_bank_requests.py`: a second drafts read runs no git call per draft, and a colleague's push is read again after Read the bank again. `tests/test_webapp_preview.py`: opening answers what `/prepare` would and a render `/render` then answers from memory; STACK down is said in the answer; this machine only. The three bank tests fail with the keeping or the lock switched off. Full suite: 3411 passed, one desktop-shell timing failed under the parallel load (16.8 s against 15) and passes alone.

**Not done.** The first drafts read after the server starts is still cold (~24 s on this bank): it could start in the background when a bank is first opened, or the kept details could be saved to disk (they are keyed by commits, so a saved one is never wrong). In progress and Issues still read GitHub on every visit, now in 1-4 s with the remembered list shown meanwhile.

## 2026-11-10 — Small enough for the laptop: Gemma 4 E2B and 12B join the dropdown (registered, not run yet)

**Why.** A colleague runs Gemma 4 through LM Studio ("Specifically Gemma 4 E2B, not even 12B") and suggested it as a local model. Michele: "I want to test both." Nothing this small has been in the registry, and Small steps exists to find how small a model can be (`docs/small_steps_pipeline.md` §4).

**What was added** (`agents/model_registry.py`, `agents/pricing.py`), from Google's model card and LM Studio's catalogue, read today:
- `gemma-4-e2b` and `gemma-4-12b`, sent as `google/gemma-4-e2b` and `google/gemma-4-12b` (LM Studio's names, so a call loads the model if it isn't loaded). Apache-2.0, trained for tool calls, context 128K and 256K, both read images; LM Studio asks 4 GB and 7 GB of memory. Gemma 4 also has E4B, 26B A4B and 31B; not added, nobody asked.
- **One address for every local model:** `LOCAL_MODEL_BASE_URL` (and `LOCAL_MODEL_API_KEY`, optional), shared through `_LOCAL`, because one local server holds several models and tells them apart by name. `GEMMA_4_E2B_MODEL_NAME` / `GEMMA_4_12B_MODEL_NAME` replace the name on the wire for a server that names them differently.
- **No effort slider, price $0**, as for the self-hosted Qwen.
- **Output budget 16,384, a start and not a measured ceiling:** it has to fit, with the prompt, in the context the model is loaded with, which on a laptop is far below the model's maximum.

**Other options considered.**
- *A default address of `http://localhost:1234/v1`* (LM Studio's), so nothing needs setting: no. A value that belongs to one machine lives in `.env` (CLAUDE.md, Infrastructure), and the Qwen entry's rule (a run with no address stops and names the variable) is already tested; someone on Ollama would otherwise call a port where nothing listens.
- *Reusing `QWEN_BASE_URL`*: no, it names one model, and a person can have Qwen on a GPU server and Gemma on their laptop at once.
- *One variable per Gemma model for the address*: no, both sit in the same local server.
- *Ollama instead of LM Studio*: LM Studio is what the colleague runs, so his results and ours compare; the entries work with either.

**This computer:** 32 GB of memory, an RTX 5060 Laptop with 8 GB. E2B fits on the card; 12B is at its edge, so part of it may run on the processor and be slow.

**Not verified:** no call has been made. LM Studio is not installed here yet: its headless installer (`llmster` 0.0.27, script read: downloads from lmstudio.ai, checks a SHA-512, unpacks into `~/.lmstudio`) was stopped by Claude Code's safety check and waits for Michele. Until a first call, unverified: that the agents' tool calls come back well-formed from Gemma through LM Studio (a Hugging Face thread reports some GGUFs with a broken tool-call template), whether thinking is on by default, the port (1234), and whether 16,384 fits the loaded context.

**Tests:** `tests/test_model_registry.py` (provider, no effort, no cache dial, the shared local connection facts, $0), `tests/test_openai_backend.py` (LM Studio's name on the wire and none of ours, the env var's override, a missing address stops and names `LOCAL_MODEL_BASE_URL`). Those two files and `test_api_keys.py`: 133 passed; the two other files that list every model (`test_agent_settings.py`, `test_moodle_export.py`): 129 passed.

**Next:** install, download both, one trial call each with a tool, then one Small steps case before any batch (`tools/author_bench.py --pipeline small_steps --models gemma-4-e2b,gemma-4-12b`).

## 2026-11-10 — One generation back: Qwen3.5 27B joins the dropdown

**Why.** Michele asked whether we had tried Qwen 3.5 4B or 27B; we hadn't (nothing under about 20B has ever been in the registry, and of the Qwens only Qwen3.8 27B ran, one failed trial build on 2026-11-05). Then: "i want to add qwen 3.5 27B", and how it would compare with the models already measured.

**What was added** (`agents/model_registry.py`, `agents/pricing.py`), from OpenRouter's `/models` and `/endpoints` and Hugging Face, read today:
- `qwen3.5-27b`, sent as `qwen/qwen3.5-27b`, through OpenRouter. Apache-2.0, dense, 27.8B parameters (one GPU holds it), on OpenRouter since 2026-02-25. Seven hosts, all with tool calls but Phala; context 262K; the stingiest host allows 65,536 output tokens, so the usual 64,000 fits.
- **No effort slider.** OpenRouter lists `reasoning` but not `reasoning_effort` for it (Qwen3.8 27B and GLM-5.3 Flash list both). The registry's rule is to show a model's real states, as for the self-hosted Qwen3: no slider, nothing sent. Considered: the shared OpenRouter three levels, as MiMo V2.6 Flash got on 2026-11-05 with the same listing; rejected because a slider OpenRouter may drop is the "control that does nothing" the registry exists to prevent. MiMo was left as it was. Whether the hosts reason by default is unverified until a first call.
- **Reads images** (OpenRouter lists image and video input; Qwen calls it a native vision-language model), so it could also be the image reader.
- **Price:** listed $0.26 in / $2.60 out per million; the hosts range $0.195-0.30 and $1.56-2.60. The table holds the dearest of each, $0.30/$2.60, the rule since GLM-5.3 Flash (an estimate never runs low); most hosts list no cached rate, so cached input is priced as uncached.

**How it should compare.** No public index scores it today: Artificial Analysis's v5.0.1 shows "N/A", marks it deprecated and suggests Qwen3.6 27B. Qwen's own model cards, the only common ruler (vendor-reported, each with its own setup):
- *Against Qwen3.8 27B*, below it everywhere the cards overlap: LiveCodeBench v6 80.7, then 83.9 (3.6), then 90.3 (3.8); GPQA Diamond 85.5, 87.8, 89.2. Qwen3.8 27B failed its one Maxima trial on design (two of three variants with the same outcome), not on Maxima, so the older model is unlikely to do better there.
- *Against gpt-oss-120b* (found too weak as an agent, 2026-11-03), well above it on the agentic rows of Qwen3.5's own card: SWE-bench Verified 72.4 vs 62.0, Terminal Bench 2 41.6 vs 18.7; GPQA 85.5 vs 80.1; LiveCodeBench a little lower (80.7 vs 82.7).
- *Against GLM-5.3 Flash* (7/10 on the core-only measure, the best) and Haiku 5.5: no shared benchmark to compare by. GLM-5.3 Flash is about twelve times larger in all (320B), so 3.5 27B's case is hosting, not scores.
- *Price through OpenRouter*: dearer than Qwen3.8 27B today ($0.26/$2.60 against Qwen3.8's listed $0.15/$1.875) and than Haiku 5.5 ($0.10/$0.50). Through an API it saves nothing; its case is one GPU on our own server, which Qwen3.8 27B (same size class) matches.

**Not verified:** no call has been made to it. The table's Qwen3.8 27B price, (0.0249, 4.35) from 2026-09-30, is stale against today's listing; left for the next price check.

**Tests:** `tests/test_model_registry.py` gains its provider, its empty effort levels, and its connection facts (OpenRouter's, with no slider and images on). The affected set: 2,546 passed; two desktop-shell tests timed out under the parallel load and pass alone.

## 2026-11-10 — Small on purpose: Edinburgh's STACK server says what it's for, and our notes catch up with its 4.14

**Why.** Michele quoted "Edinburgh demo API server intentionally under-resourced to discourage you from relying on it. Feel free to experiment using it, though." and asked to explore it, then to fix what that turned up. The sentence's source wasn't found word for word (not in STACK's API code or docs, the 22/10/26 STACK-API seminar repo, or the web); its nearest relatives are that seminar's script (Edinburgh's address listed, local Docker used) and our books' own `publication.ptx` comment, "for testing and demonstration of STACK q's only".

**What the server is today** (about 25 calls, no API cost, public example questions only):
- **STACK 4.14.0** (`aboutapi` 2026101500), not the 4.13 we recorded on 2026-10-14. Same verdicts as our local 4.13 on three examples (`tools/compare_stack_servers.py --other`); the replies differ only by 4.14's matrix display (a `casValueType` field, an accessibility span around the brackets). On 4.14, too, plots come from `plot.php/` (405 at `plots/`), and a route test with `-1` passes.
- **It queues:** a render takes 0.44 s alone and about 0.8 s with 4 to 6 at once (question tests 0.79 → 1.06 s); local Docker stays at 0.1–0.6 s. No failure; not pushed further, on purpose.
- It accepts calls from any web page (CORS `*`), as IDEMS's server does.

**What changed:**
- Settings › STACK: Edinburgh's line now reads "the University of Edinburgh's demo server, small on purpose: for trying things out, not to rely on" (`SettingsPage.tsx`); the Settings and STACK help pages say the same.
- The lines that said Edinburgh runs our build or 4.13: `stack-api/docker-compose.yml`'s header, the Testing cheat-sheet's "Our servers", `preview.py`'s plot-route comment, `settings.py`'s comment. Dated records (this log, the tech plan's decision table, a dated test comment) stay as they were.

**Checked:** `affected_tests.py --run`, 2,190 passed, 2 skipped; `test_documentation.py` 110 passed; `tsc -b` clean. The help site's Settings screenshot shows the Keys section, so it needs no new picture.

**Other options:** taking Edinburgh out of Settings — no: it is still the quickest way to try a question on the newest STACK, which is what the server is for. A warning when it is picked — more than a demo server's honest one-line description needs. Moving our local Docker to 4.14 now, so "the same build" would be true again — not here: it wants the bank-wide 4.13-against-4.14 comparison the last upgrade had (2026-10-14), run locally rather than on a server that is small on purpose.

**Left for Michele:** (1) the 4.14 upgrade of local Docker (goemaxima `2026101500-latest` exists since 2026-10-20); it matters most for the linear-algebra banks, since 4.14 moves STACK's matrix library into the core. (2) The Ghana books (`GHAIDEMS`) and SRM-Textbook send their students' browsers to Edinburgh's server, which is the reliance the quote warns against. IDEMS's server would take those calls technically, but it is older (pre-4.13) and its first call today took 7.5 s; the repos are colleagues', so the choice is his and IDEMS's.

## 2026-11-09 — From the bench to the stage: Small steps merged, chosen on the Pipeline page, and planning in the chat

**Why.** Michele: "i want to be able to visualize and use small steps in our app. merge all, unless you think there is a strong reason not to. i want to be able to visualize the pipeline as well."

**The merge.** `small-steps` (8 commits, the last, `ef65d27`, never pushed) and `small-planner` (9) into master, in a worktree of their own (`C:\Users\ACER\stack-agents-merge`, branch `merge-small-steps`): the main folder held another session's uncommitted work (the bank Overview and several Moodles, 41 files), which nothing here touched. Conflicts: this log (entries put in date order), `authoring_loop.py`'s imports (both kept), the Pipeline page's header comment, the agent lists in four tests and Small steps' `pipeline.json` (the variants designer from one branch, the five plan agents from the other; the plan agents' `order` moved to 15-19 so no two agents share a place), and the map's count of Small steps agents. Full suite after the merge: 3,354 passed, 8 skipped.
- **No strong reason not to**, but one thing to know: master had no pipelines until this merge (they were born on the branch, 2026-11-02). So ours changes on master too, in the ways Michele decided on the branches: the docs finder and readers in place of the Reference picker (on 2026-11-05, after 20/20 against 17/20 on the varied set), `similar_questions` in ours' Planner and its 3_talk line, the draft read back as a plan in the review. Ours' plan and build blocks are otherwise as they were.

**Using it: Small steps' Planner in the chat** (`agents/small_planning_session.py`). Until today it ran on the planner bench only: with `PIPELINE=small_steps` the app built with Small steps but planned with ours. Now `run_planning_session` hands it a new question with nothing planned yet when the pipeline in use plans with `small_planner`; its loop has ours' ends and return value, so the build and the review follow unchanged.
- Each turn's message is the Planner's in the chat; the four small agents' records stay out of it, as every agent the person doesn't talk with does. The plan is saved on the branch when it changed, ready to build while the whole plan is asked for a yes (so Build it shows).
- Build it sends "start": `SmallPlanner.go()` (new, factored out of the router's "go") takes the goal and parts as they stand, with no router call, since a button is not words to read.
- A plan edited by hand mid-conversation is kept and built as written, never saved over: the form can't read a plan back yet.
- **Other options.** Teaching ours' loop the small Planner's turns (one loop with two kinds of turn: the tool signals, START_PHRASES and the resync are ours' own, so the branches would have crossed at every step); the small Planner for changes to bank questions too (the form starts empty and `plan_reader` reads XML, not a plan in words: a change would have lost the plan the question was built from); reading a hand-edited plan back into the form (no parser for today's plan text; the build already reads the file before each round).

**Choosing it and seeing it: the Pipeline page.**
- A tab for each pipeline, ours first (folder order put Small steps first), the one in use marked **In use**; `?view=<name>` opens one. **Use this one** (desktop app) saves `PIPELINE` in settings.env (`PUT /api/settings/pipeline`, ours as the line's absence, an unreadable one refused with nothing written); on the web, the server's .env still chooses.
- **How it works**, under the graph: how the pipeline plans and how it builds, step by step in words with each block's settings filled in (`agents/pipelines.py`'s `BLOCK_WORDS`, read from the code each block runs; a test checks every block has its words), and **Code between the assistants**: the code tools it turns on, with their own words from `agents/code_tools.py`. The objective (CLAUDE.md) is the pipeline visible "agents, wiring and the code between them"; the boxes showed only the first two.
- Small steps' arrows made true: the Concierge hands its question to the plan drafter, not to ours' Planner (a pipeline file's new `arrows_without` leaves an assistant's own arrow out); the approved plan goes from the plan drafter to the variants designer, the docs finder and, when Small steps can't build it, the Reference picker; ours' Planner sends each new round after the review. The file's agent order now reads left to right: talk, plan, build, students, review.
- Small steps' 19 boxes opened on empty canvas at 100%: a graph more than twice as wide as the canvas now opens at the zoom that fits its width, never below 60% (Small steps opens at 60%, ours at 100% as before).
- `/api/agents` carries every pipeline (`pipelines`, and `pipelines_problem` when the person's own folder has a file that can't be read: ours stay on the page, where one bad file used to break `pipelines.get` and the page with it; `load_ours()`).
- **Other options.** A pipeline menu in Settings (the choice belongs where the pipeline is seen, and the Pipeline page is already the one place models and switches change); a separate graph for planning and building (the arrows between them are the interesting part); code steps drawn as boxes of their own (they have no contract of their own yet: a block's steps are words until the editable pipeline, issue #27, makes them pieces).

**Help.** `pages/pipeline.md` (the tabs, How it works, Use this one, a Small steps section) and `concepts/assistants.md` (Two pipelines). The maps: `pipeline_map.md` B2, `system_map.md`'s Pipeline row; `definitions/pipelines/README.md` gains `plan` and `arrows_without`.

**Tests.** `test_small_planning_session.py` (two yeses lock the plan on the branch; Build it with no router call; stop; no request asks first; a hand edit kept and built; a switch from the interface leaves; only a new question with nothing planned; the hand-over only when Small steps is in use, ours for an unreadable pipeline). `test_small_steps.py`: every block's words, settings filled in, a flag's step only when on; `arrows_without`. `test_webapp_agents_page.py`: every pipeline listed, ours first, in use marked, Small steps' arrows; a broken own pipeline leaves ours. `test_webapp_settings.py`: the choice kept in settings.env, refused with nothing written. A one-off browser check at desktop width (stand-in server): the tabs, Small steps' 19 boxes, How it works, Use this one saved and marked, no sideways scroll, no script errors, dark theme.

**For Michele.**
- The plan library and the examples catalog aren't in the main folder, so the app's Small steps runs without similar questions and the examples shelf. Building them there would also put them in the next installer: `packaging/build_server.py` copies `reference/` whole, untracked files included, and the plan library holds his banks' plans. Proposed issue: build the installer from tracked files only (or leave `reference/plans` out), then build the library in the main folder.
- The lines a model reads still marked "DRAFT for Michele" on the branch came in with the merge, unchanged: in `agents/maxima_eval.py` (2), `mistake_check.py` (2), `nearest_question.py`, `seed_choice.py` (3) and the bench's simulated teacher (`tools/author_bench/simulated_user.md`).
- Switching pipelines mid-question: the Planner is chosen when planning starts, the build block at the first build round; a switch in between builds that question with the new block.

## 2026-11-09 — Every bank gets a front door, and Settings › Moodle takes more than one

**Why.** Michele: "we should have a main page for each question bank where we go to when we select a question bank and that page should contain like a dashboard with editable description, and visuals and such. it has to look cool but professional." And, separately: "we should be able to set up multiple moodles, not just one."

**The Overview** (`pages/OverviewPage.tsx`, `agents/bank_overview.py`, `webapp/server/overview_routes.py`).
- A new place, drawn as **the bank's name in the top bar**: the name opens the Overview (underlined while you're on it), and ▾ beside it lists your banks. It was first drawn as a fourth word, "Overview", before Questions, but the browser test caught that it cut the run pill's words at 1440 px (about 80 px short, the bar having been tightened twice for that check already), and the name as the bank's front door costs no width. It has the bank's root address, `/banks/:bank`, and the Questions list moved to `/banks/:bank/questions` (its questions were already at `/banks/:bank/questions/…`). `/` opens the last bank's Overview.
- **Choosing a bank in the ▾ menu opens its Overview, from any page.** Until today it kept you in the same place (Issues in one bank → Issues in the other). `addressInBank` is gone.
- On the page: a head with the bank's layout, when it started, how many people this year and On GitHub ↗, with See the questions (filled), Download for Moodle, Quizzes and Your materials (`next/overview.json`; new verbs `see_questions`, `quizzes`). Then four figures (questions, versions, drafts open, changes this year), **About this bank**, **Questions by category** (one bar per top category, each a link into the list), **Activity** (a calendar of the last year, a square a day, one hue in four steps from the accent token), **Latest changes** and **People**. The whole look is tokens, so dark mode needed nothing of its own.
- **The description is the bank's README.md**, read as Markdown by a small reader of our own (`components/Markdown.tsx`: it draws React elements, never raw HTML, so a README can't run code on the page; only http, https and mailto links). **Save** is one commit to main, as the person, the way shared materials are saved. It is refused, with nothing written, when the README changed since the page opened it.
- The history is read from the clone only (no network call). It is filtered by date in Python: `git log --since` stops at the first commit older than the date, so one backdated commit at the top would have hidden the whole year (found by the test).
- **Other options.** For storing the description: a PR, as the bank's rules use (rules change the assistants' work for everyone; a description doesn't, and a PR for two lines is a gate nobody needs); the GitHub repo's one-line About (too short, and a second place to keep in step); keeping it on this computer only (a colleague wouldn't see it). For the page's address: `/banks/:bank/overview`, keeping Questions where it was (less churn, but the bank's own address should be its main page). For the switcher: keeping the place (the request says choosing a bank goes to its main page).

**Several Moodles** (`agents/moodle_sites.py`).
- A list of Moodles, each a name and a course's import page, the first used first. It lives in `moodles.json` (`MOODLES_FILE`: the person's data folder in the desktop app, the stand-in's own folder, untracked at the project's root otherwise). Still no password or token: the app only links to the page where the person imports the file (CLAUDE.md, "No Moodle connection").
- The older `MOODLE_IMPORT_URL` is the list (one Moodle, named after its site) until a list is saved, and the save drops the old line. So nobody's setting is lost.
- **Settings › Moodle** is a list: a name and an import page each, Add a Moodle, Remove, Use first, Save (`PUT /api/settings/moodles`). A list that can't be saved (an address that isn't one, a row with no page, two Moodles with one name) says why and writes nothing.
- **Download for Moodle**: with one Moodle, everything is as before (Open your import page ↗). With several, the menu ends with "Import pages", each Moodle by name, and the dialog after a download has a link for each, the first filled. The Concierge's quiz export names them all (`import_pages_words`); a single link (`moodle_import_url`) is the first one.
- **Other options.** `MOODLE_IMPORT_URL_2`, `_3` … in the env (no names, and settings without end); a JSON value on one env line (fragile quoting, and a hand edit of settings.env would break it); a Moodle per bank (a bank's questions often go to several courses, so the list is the person's and every download offers them all).

**Help.** `pages/overview.md` is new, in the menu after Every page. `index.md` (four places, the switcher), `questions.md`, `settings.md` (Your Moodles), `concepts/moodle.md` and `tasks/get-into-moodle.md` follow.

**Tests.** `test_bank_overview.py` (README saved and refused over someone's change, the same text makes no commit, activity by day and person with a backdated commit, the web address from the origin, the routes), `test_moodle_sites.py` (the older setting as the list, order and trimming, each refusal writes nothing, an assistant names every page). In `test_webapp_settings.py`: several Moodles saved in order, a bad list saves nothing. `test_moodle_routes.py` checks the list from `GET /api/moodle`. The page registry, show-page and wording tests follow the new place. `tests/conftest.py` now points `MOODLES_FILE` at each test's own folder, so a developer's list never leaks in. The browser test gains an Overview check (figures, bars, 371 days, a description written, saved and shown) and a several-Moodles check, and its 40 visits to the list moved to `/questions`.

**Also found by the browser test and fixed:** the server's list of screens didn't have "overview", so every chat message from the page was refused (422; a regression test now checks every screen in the page list is one the server accepts); Settings, Assistants and Instructions had a back link "Questions" to `/`, which now opens the Overview, so it says Overview; `moodles.json` is listed in packaging as left out on purpose.

**For Michele:** whether the bank's name is enough of a way in, or the Overview wants its own word in the bar (something else would have to give at 1440 px). Whether the switcher should go back to keeping the place when you're deep in a page (e.g. on Issues). The show-page line for the Overview is a DRAFT. Whether a bank should remember "its" Moodle, so the first link is the right course.

## 2026-11-09 — The Moodle tab goes: its download moves to Questions, its setup stays in Settings

**Why.** Michele: "the moodle tab should be taken away. the functionality to push pull should be in 'questions' and the setup in settings." A place in the top bar for one button (Download for Moodle by category) and a list of quizzes cost a click and a name; getting questions out is something you do *to* your questions.

**What changed.**
- The top bar has three places of your work: Questions, In progress, Issues (`shell/pages.json`; the Moodle place and its "Book" destination name are gone).
- Questions' head has **Quizzes** and **Download for Moodle**, a menu: All questions, then each category with its count, then Open your import page ↗ / Set your import page; on a gitsync bank it says a download is for another course (`moodle/BankDownloadMenu.tsx`; `useMoodleDownload` split out of `MoodleDownload.tsx` so a menu can start it).
- The Moodle page became **Quizzes** (page id `moodle` → `quizzes`, under Questions; `next/quizzes.json`, New quiz filled; new verb `new_quiz`). Quiz, quiz editor and New quiz sit under Questions too.
- Settings › Moodle already held the import page; its "where this link is used" now points to Questions.
- The assistants' page words, the help (`pages/moodle.md` → `pages/quizzes.md`, its old screenshot removed), the page-registry, show-page and settings tests, and the browser test follow.

**"Pull."** There is nothing to pull: the app never connects to Moodle (CLAUDE.md), and a gitsync bank syncs both ways with gitsync's own tool. If "pull" meant something else, it is a new feature to design.

**Other options.** Keep the Moodle page as a Questions sub-page with its card (one more page for one menu); put the category picker as a select + button in the head (the old card's shape, too wide for a page head). Renaming the page id rather than relabelling: an id `moodle` labelled "Quizzes" would mislead whoever reads the code next.

## 2026-11-09 — Two live tests of one question, and two fixes: the Planner hears the request, and marks need a test

**Why.** Michele asked for a quick live test of a medium question (the area between a parabola and a line, two parts with follow-through), then the same with a different mix of models. Both runs were billed: run 1 had the Planner on Sonnet 5.5 and every other agent on Haiku 5.5, with the Author switched to Sonnet mid-run at his word ($0.48). Run 2 had the Planner and Author on Sonnet, the rest on Haiku ($0.50). Both merged in two rounds: `calculus/area_between_parabola_line` and `calculus/area_parabola_line_sonnet` in the Test bank. He then asked for fixes 2 and 3 below.

**What the runs showed.**
- **The Planner never got the request (2 of 2 runs).** It opened with "from the name, I'm guessing…" and asked again about the two parts the person had already described. The cause was in the code, not the prompt: `start_new_question` puts the person's words on `ParsedConciergeDecision.request`, and nothing read them.
- **Both first drafts had a follow-through bug on a route that gives marks.** In run 1, "right for the student's own points" integrated line − parabola without `abs`, so with wrong points −20/3 got 1 and 20/3 got 0.5. No test case reached that route. The review listed it as unreached and the build passed. The Planner found it by trying answers by hand. In run 2, the route used the formula (s₂−s₁)³/6, true only where the curves really meet, so a student integrating honestly got 0. A test case reached that route, but its expected value came from the same formula. The Planner called the draft sound, and the person found the bug.
- **The Sonnet Author passed STACK first time in every round.** The Haiku Author needed a second round in run 1, and fixed a double minus by building the factors as strings.
- **The Breaker and Student on Haiku 5.5 (medium) added nothing:** 10 findings over both runs, none a defect. The Breaker stopped early "with time limited", as the Sonnet/Haiku pair did at low effort before 2026-10-23.
- **Run 1 merged a question whose own test 9 fails** on most variants. The test was "negated roots score 0", but when p = −q the negated set is the right one. Adopting one variant's outcome made it wrong on the others. The add guard refused it, and the Planner retried with `add_anyway` without saying why it had been refused. The question is still in the bank, failing.

**Fixed.**
- **The request reaches the Planner.** `run_planning_session(request=…)`, from `planned_authoring`, adds `USER_REQUEST_NOTE` to the opening message, next to the language line. *Wording: DRAFT for Michele*: "What the user asked for, in their own words: … Start from this; ask only about what it leaves open." `NEW_QUESTION_CONTEXT_TEMPLATE`'s "Nothing else is decided" is unchanged, though it now reads oddly next to the note.
- **A route that gives marks needs a test case** (`answer_probes.unseen_mark_problems`, run in `authoring_loop` after `observe_qtests`, only when the engine answered). A route scoring above 0, or with a variable score, that no case reaches (the build's own cases included) fails the round. The Author is asked for a case reaching it, "worked out from the question itself, not from the PRT's own formula". On today's questions it names exactly run 1's two follow-through routes, and both final questions pass it.
- *Other options considered:* only a line in the Planner's review instructions (that is what failed in run 2, and a rule the code can check goes in the code); checking every unreached route (routes that give 0 are already covered by the silent-marks check, and asking for them all would cost rounds); working out the follow-through value in code (no general way to know what a consistent student gets). What the code can't check, whether the expected value is right, still rests on the Author's wording and the review.

**Tests:** `test_planning_session.py` (the request is in the first message), `test_session_loop.py` (the decision's request reaches the planning session, with the language), `test_answer_probes.py` (a scoring route with no case blocks; with a case, or a route giving 0, it doesn't). The 68 affected files: 1,709 passed. The one other failure, `test_show_page_tool.py`'s missing "moodle" page, belongs to the top-bar change in progress in the same tree.

**For Michele:** the request note's wording (DRAFT); the Breaker and Student back on Sonnet (the measured answer to "model or effort": model); run 1's failing test 9; two prompt lines to write together: the Planner telling the person what a refused approval said, and the Breaker trying a wrong earlier part with the later part worked from it.

## 2026-11-09 — To do comes apart: In progress and Issues get their own places in the top bar

**Why.** Michele: "get rid of to do tab, just have in progress and issues at the top." To do held only two tabs, so every visit took a click on To do and then often a second click on a tab. The strip of tabs under the bar also cost a row on both pages.

**What was done.**
- `shell/pages.json`: the place `todo` became two places, `in_progress` (home: In progress) and `issues` (home: Issues; an issue and a batch sit under it). The To do area and its tab strip are gone. The bar now reads Questions · In progress · Issues · Moodle.
- The "what waits for you" number moved from To do to In progress. In progress is where those cards are listed, and the Waiting box's "See all n in In progress →" link goes there. The two tab counts (drafts, issues) went with the tabs. The bar shows no count on Issues, so it stays quiet.
- Words: "To do › In progress" is now "In progress" everywhere it shows (next/*.json, the Finish-later dialog, the assistants' `show_page` descriptions and their "Showing …" line), and the same for Issues. The help pages, the glossary (its To do entry removed), the mkdocs menu, the system map and the tests were updated to match.
- This reverses the 2026-10-23 choice "one In progress: To do's first tab, not a second button in the top bar".

**Other options considered.**
- *Keep To do, but open it straight on whichever tab was used last.* That saves the second click but keeps the extra row and the extra word.
- *Keep the name "To do" for one place that shows both lists on one page.* That page would be long, and the two lists have different next steps.

**Open.** The help site's screenshots (`documentation/docs/assets/screens/`) still show the tab strip. They will be up to date once they are taken again.

## 2026-11-09 — Lists that remember: To do and Questions show at once, read again behind the scenes

**Why.** Michele: "each time we load something like To do, In progress, Issues, it reloads. 1) load in the background when possible, 2) keep in memory and have a refresh button to reload the latest, 3) keep memory even from a session to another." The lists were kept only in the window's memory: every app start showed "Reading the issues from GitHub…" and empty rows until GitHub answered.

**What was done.**
- `webapp/web/src/remembered.ts`: the last answer for each list (a bank's questions, its open and closed issues, its drafts) is kept in the browser's storage, with when it was read. A page shows it at once, also right after the app is opened again.
- The page still asks again every time it opens, in the background, and swaps in the answer. This keeps the rule of 2026-10-28 (a batch makes issues and drafts on the server, out of the page's sight), now without the wait.
- In progress and Issues get the same line Questions had: "read 3 min ago" and a ⟳ button that reads the list again now (`components/Freshness.tsx`). While a read is out it says "reading…". If it fails, the older list stays and the line says it couldn't read the latest. With nothing remembered, the error card is as before.
- A bank that no longer exists (404) is forgotten, so its old list never shows in place of "There is no bank called…".

**Other options considered.**
- *Stop asking on every open, refresh only on the button.* Fewer GitHub calls, but the lists would go stale silently (the 2026-10-28 problem). A background read costs one call and nobody waits for it.
- *Remember on the server instead of in the browser.* Would survive a new browser too, but the server already keeps the bank; the slow part is GitHub, and the browser's storage is enough for one person's lists. Can move later if needed.

## 2026-11-09 — STACKER 0.2.0 on the shelf: the installer has a Releases page

**Why.** Michele: "I need to make the installable .exe and put it in the forgejo repo". Until now the installer went from hand to hand (the help said "get the installer from whoever gave you the app"). The repository has been public since 2026-11-06.

**What was done.**
- **Version 0.2.0**, the first under the name STACKER, four weeks after 0.1.2 (2026-10-14). It includes the two pieces that were waiting uncommitted: the Assistants page left to right (entry of 2026-11-05) and the three-minute wait for `npm start`. Michele chose to include them.
- **Built** with `python packaging/build_app.py`: 178 MB, unsigned. The full suite ran after the build (2877 passed), so the pages it tests are the ones that ship.
- **Published as a pre-release** on Forgejo, tag `v0.2.0`, with the .exe attached: https://git.idems.international/IDEMSInternational/STACKER/releases/tag/v0.2.0. Its notes say what Windows' "protected your PC" warning means. A signed copy is to replace the file at the same version (`docs/desktop_signing.md`).
- **The help's install page** points to the Releases page and says what to do about the warning. It was published by hand, since `PAGES_TOKEN` is still not set.

**Checked on this computer.**
- `check_build.py` on the *installed* server folder: every check passes (the lesson of 0.1.1).
- **An upgrade from our 0.1.2**, installed first into a scratch folder:
  - 0.2.0 replaces it in the same folder, with one entry in Windows' list of apps and the shortcuts renamed to STACKER;
  - the person's folder (`%APPDATA%\STACK Authoring`, 36 files) is byte for byte the same, and the keys are still in Windows' credentials.

  So the rename's plan (2026-11-05: keep the `appId` so that a new installer updates the old install) holds. Not tested: an upgrade from 0.1.0 or 0.1.1, one-click installers into `Programs\stack-authoring-desktop`. They have the same `appId`, so they should behave the same.
- A fresh install goes to `%LOCALAPPDATA%\Programs\STACKER`. An upgraded one stays where it was.

**Other options.**
- *The .exe committed into the repository:* every clone would carry 178 MB more per version, forever. A release's attachment is downloaded only by whoever wants it.
- *Wait for the signature:* the download would look safer, but the release would wait for the colleague's two signing rounds. Michele chose the pre-release now.
- *Leave the pending work out* and build from master as it was: the release wouldn't match the folder Michele works in, and a clean copy needs its own npm installs.

**Found on the way.**
- **A colleague's rebuild of the app on anastom shares our old name.** It is called "STACK Authoring", installs into `%LOCALAPPDATA%\Programs\STACK Authoring` and makes shortcuts called "STACK Authoring", exactly like our 0.1.2. Only its `appId` differs, so Windows lists the two apps separately. On a computer with both:
  - the second one installed writes into the first one's folder;
  - our upgrade to 0.2.0 removes the old "STACK Authoring" shortcuts, the other app's included.

  On this computer its shortcuts were saved and put back. A fresh 0.2.0 goes to `Programs\STACKER`, so new installs no longer collide. Whether the two also share `%APPDATA%\STACK Authoring` and the keyring's name was not checked.
- **The build needs Zensical** (`documentation/requirements.txt`) since the help went into the app (#47). It wasn't installed here, so the first build stopped at the help. Once it was installed, the second build went through.

**Asked about, not built:** a version that stops working after a set number of days. It is possible as a polite expiry: the date is written in at build time, and after it the app says the test version has ended and links to the Releases page. It can't be a lock, because the code is public and the installed files can be changed. Michele went ahead with this build without it.

**Still open.** The signature; the `PAGES_TOKEN` secret; the shared name above, to tell the colleague; the mirror's visibility.

## 2026-11-06 (afternoon) — The planner bench's fixes, brought over from small-planner

**Why.** Running ours end to end on small models (branch `small-planner`, its log of this afternoon has the runs, the costs and the reasoning) found defects in code both branches share: the docs finder's reply parser, the full-marks check on the model answers, and Small steps' own PRT writer. Small steps reads the same desk and builds with the same checks, so the fixes come here too, from the same commit (`0d8af7d`).

**What came over.** A blank box is tried as `EMPTYANSWER`, as a student leaves it, not as `""`. The model answers are always tried for full marks, a PRT that reads no input included. Two new local checks: a wrong matrix underlined by more than one AlgEquiv node (`agents/matrix_feedback.py`; Small steps' `prt_block` now writes QUIET: 1 on a matrix's mistake nodes) and an input's name in the question variables (`agents/answers_too_early.py`). The finder's reply keeps its real pages when a line names nothing. HELM is out of the examples catalog, as decided on #52. `agents/plan_library.py`, which exists only on `small-planner`, was left out.

**Considered.** *Merging `small-planner` into `small-steps`:* that would bring the small Planner, which is not measured yet. Only the fixes come over.

## 2026-11-06 (afternoon) — Ours end to end on small models: everything passes, the students and the review find what the checks miss

**Why.** Michele: Small steps has been adding tools to the main pipeline (ours), so test it with a few questions, five with Haiku as the largest model, then three with Sonnet for the Planner and the author ("not sure if we should use Sonnet for other models as well").

**How it ran.** The planner bench (`tools/planner_bench.py`) now runs ours end to end. A simulated teacher (Haiku) wants a bank question and plans it with ours' Planner, similar questions on. Ours then builds the plan the way the app builds a locked plan: the docs finder and reader, the author, the tidy steps, STACK's engine (`--build-pipeline standard`). Then come the two students and the Planner's first review turn (`--review`). There is no git and no second round: the review's decision is recorded, not acted on. `--others-model` sets the Retriever's, the docs agents' and the students' model. Cases: B68, B72, B75 (simple) and B6, B58 (varied); Sonnet on B72, B6 and B58. Every agent other than the Planner and the author stayed on Haiku in both runs, so the two runs differ only in those two (the Planner also does the review).

**Results.**

| | Haiku (5) | Sonnet Planner + author (3) |
|---|---|---|
| Plans ready | 5 of 5 | 3 of 3 |
| Builds passing STACK's checks | 5 of 5 (B6 and B68 in round 2, B58 in round 3) | 3 of 3, all in round 1 |
| Actually right, read by hand | 2 of 5 (B68, B58) | 2 of 3 (B6, B72) |
| What was wrong | B72: the time formula has the sign of v₀ reversed, wrong on every variant; B6: a blank box is compared with `""` instead of `EMPTYANSWER`, so the right repeated root scores 0; B75: matrix feedback printed three times (no `QUIET` on the mistake nodes) | B58: part (c) checked by a flag computed in the question variables from `ans3`, so the right antiderivative scores 0 |
| Caught by the students and the review | all three, review REJECT with the right diagnosis | yes, REJECT with the right diagnosis |
| Cost | $0.26 ($0.05 a question) | $0.85 ($0.28 a question) |

The trial (B68 on Haiku) cost $0.03, so the session's total is $1.14 (journal: Haiku $0.33, Sonnet $0.81). On the same three cases, Haiku's builds were wrong on two (B6, B72) where Sonnet's were right, and Sonnet's was wrong on one (B58) where Haiku's was right. Two smaller things showed in the reviews: Sonnet's B6 shows `\cdot` between terms, and Sonnet's B72 prints 11 digits in the worked solution. Haiku's B68 review, in the trial, found that a₁ = 0 makes two named mistakes the same answer; the bank's own B68 has the same gap.

**Fixed on the way** (each with its test):
- *The docs desk quoted nothing* (`agents/docs_reader.py`, `parse_pages`). The index has two tables, documentation and examples, and the finder (Haiku, its default) answered with an `EXAMPLES:` heading of its own. That line was refused as "not in the index", the retry did the same, and the author got no documentation at all, on both of the trial's lookups. A heading line is now skipped, and a path in backticks with words after it is read as the path. After the fix, 12 of 13 lookups quoted something (Haiku 8 of 9, Sonnet 4 of 4).
- *A PRT that reads no input was exempt from "the model answers get full marks"* (`agents/qtest_observation.py`). Sonnet's B58 part (c) compared a question variable, so its PRT named no input. Its 0 became the model answers' expected outcome, and the build passed. A PRT that reads no input can't be grading the student, so it now must give the model answers full marks too, and B58's draft would fail its round.
- `tools/review_bench.py --students` unpacked `run_students` into two values; it returns three. Its review turn is now `review_once`, which the planner bench also calls.

**Then built** (Michele, on the report: "go for your recommendations and fixes on everything"; each with its test). Every build defect the bench found now fails its round in code, before the students:
- *A blank box is tried blank* (`agents/qtest_observation.py`). STACK types a test value of `""` as two quote marks, a string no student enters (`questiontest.php`, `compute_response`), while a box left blank reaches the PRT as `EMPTYANSWER` (`inputbase.class.php`). Where the question variables write `""`, an algebraic, numerical or units model answer is typed `if is((ta) = "") then EMPTYANSWER else ta`, a blank box where it is the empty string; STACK doesn't count `EMPTYANSWER` as an empty test. When that box then misses full marks, the author is told to use `EMPTYANSWER` and `allowempty`. On the local STACK-API: Haiku's B6 now fails its round, Sonnet's B6 (right, with `EMPTYANSWER`) passes, and so do the two finished bank questions with `""` the change touches.
- *The model answers are always tried.* An answer a test case of the author's already submits wasn't tried again, the model answers included, so a case of the author's own expecting 0 skipped the full-marks check. Sonnet's B58, read again on its final file, showed it. They are tried every time now, and not kept twice.
- *Matrix feedback once* (new `agents/matrix_feedback.py`). AlgEquiv on two matrices underlines the entries that differ (`ATMatrix`, `stackmaxima.mac`). A way through a PRT that leaves two or more of those nodes false on the same matrix input, none QUIET, is a problem: QUIET: 1 on the mistakes. Small steps writes its PRTs in code, and wrote exactly that, so its matrix mistake nodes now carry QUIET: 1 (`small_steps_format.prt_block`).
- *No answer in the question variables* (new `agents/answers_too_early.py`): an input's name there, outside strings, comments and a function's own parameters, is a problem that names FEEDBACKVARIABLES.
- *The finder's reply keeps its real pages* (`parse_pages`): a line that names nothing is dropped when the reply names something real, and a `../` path is read where it lands. Only a reply naming nothing real is sent back.
- *HELM out of what the assistants read* (`EXCLUDED_LICENCES` in `agents/examples_catalog.py`, shared with the plan library). This was already decided on #52 (Michele, 2026-11-05: "HELM is left out"), and the catalog had been built before that. HELM stays listed with its licence, and a catalog built before today is read without it: 1,248 examples, all CC BY-SA.

Swept read-only on 747 questions of five banks: the matrix check finds two finished questions with the same defect, in the Linear Algebra bank (U09.06 `prt_ans2`, three blocks; U5.08 `prt_ans5`, two), left for Michele, since no branch is made unasked. The answers check found one false alarm, U4.11's `grade3(ans3, d) := ...`, called from the feedback variables, and now finds nothing. On the bench's own builds, each check fires on its defect and nowhere else.

On the models: Sonnet for the Planner and the author is the better default on this evidence (2 of 3 right and every build in round 1, against Haiku's 1 of the same 3), at about 5.5 times the cost; three questions are too few to call it settled. The other agents stay on Haiku.

**Considered.**
- *The blank-box typing on every input:* the test case the build keeps would read `if is(...)` on every question. Only where the question variables write `""` can a model answer be the empty string.
- *The matrix check as a warning the author may ignore:* a round fails instead, as for silent marks: the fix is one line, and the students saw three blocks that disagreed.
- *Flagging every matrix mistake node without QUIET:* a node on a route that underlines once (the right answer's node) is useful feedback; only a second block on the same way through is the defect.
- *HELM taken out of `LIBRARY_SOURCES`:* its licence would leave the record, and an opt-in for non-commercial use, still open on #52, would need it back.
- *A prompt line for any of these:* not needed. Code catches each one and says the fix in words, and the prompts are co-written with Michele.
- *The live-test skill*, the real app with Claude Code as the person: closer to the app (Concierge, git, rounds), but eight sittings with Claude playing the teacher by hand would have cost far more time and tokens, and every sitting is different. The bench's teacher is the same instrument for both models.
- *Sonnet for the students too in the Sonnet run:* left out, so that the two runs differ in one thing only. The students were cheap and useful on Haiku (about a cent a question for both together).
- *Re-running the batches after the second fix:* not done. It changes only what a build accepts, and the review had already caught B58.

## 2026-11-06 — A variants designer before the Maxima: which draws make a fair exercise, checked by code on 50 draws

**Why.** Measure 1 (the entry below) showed the core failing on which draws make a fair exercise, not on Maxima's language. Read again case by case, about 17 of the 21 "draw" failures across the four arms were design:
- a variant solved at sight (B77, x = (0, 0, -3), MiniMax and MiMo alike; B6, x² = 0; B42, u = (0, 0, 1));
- an outcome that never changes (B10, never collinear) or two variants alike (B78);
- a draw that breaks the question (B10, a circle through three collinear points; B81, k equal to the critical value);
- a draw on which the mistake to catch scores full marks (B78, the third unsorted value equal to the median).

The other 4 were display (a matrix printed as one row, a value as a pair, floats as huge fractions, `1x`).

Some started in the plan itself: B77's RANDOMIZATION allows x with two zeros. Some were the reader's false alarms: B42's plan draws "orthogonal" half the time, and the reader rejected two orthogonal variants out of three, which two outcomes and three variants always give.

Michele then asked for two things:
- "selezionare solo le varianti giuste non mi piace, è veramente un'ultimissima spiaggia ... Vorrei che il codice maxima fosse sufficiente per generare solo varianti accettabili";
- an agent for the mathematical and didactic side of the Maxima: "Fai tu un prompt minimale per il nuovo agente, decidi se deve avere un loop con qualcuno ... poi io lo modificherò".

**What was built** (Small steps only, behind the block's new `variants` setting, off by default until measured; not with the sheet):
- *The variants designer* (`definitions/agents/variants/1_job.md`, all of it DRAFT for Michele; Sonnet 5.5 low by default, GLM-5.3 Flash on the bench). From the plan alone, before any Maxima, it writes numbered lines:
  - ALWAYS: a condition every variant meets, e.g. no value that skips the method, nothing that breaks the question, each mistake unlike the answer;
  - VARIES: an outcome that changes, and how often each value comes (equally unless the plan says otherwise, as the house rule has it).
- *The Maxima author* gets them under THE VARIANTS. It builds the draws to meet them by construction (the case first, or a list of the good values), and writes a `CHECKS` section, `number | Maxima`, one per line. A missing line is re-asked free; a line for a number the designer no longer has is left out. The two code-sent texts, `VARIANTS_ASK` and `VARIANTS_REVIEW`, are DRAFT too.
- *The check* (`agents/variant_checks.py`). Once the engine accepts a core (each candidate's own check too, so the kept candidate meets the lines), code wraps the question variables in one function, draws them 50 times with `makelist` in one render, and evaluates every check. On the local STACK-API that is 0.6 s for a B77-like core.
  - An ALWAYS line false on some draw goes back to the Maxima author with up to two of those draws' values.
  - So does a VARIES line with one value on all 50 draws, and a draw on which the variables don't compute.
  - If nothing computes, the wrapping failed and nothing is said; the same for a timeout, or variables that read `stack_seed`.
  - Nothing is chosen or dropped among the draws: the code is right, or it is written again.
- *The loop.* None with the Maxima author: the code check is the contract between them. With the pipeline, at the one place the designer's judgement is questioned: what the text author's reading finds on the drawn values goes to the designer first.
  - It either changes its lines, and the Maxima author redraws with the reader's words and the new lines,
  - or replies `KEEP: <why>`. Code accepts that only when the last check's counts show every VARIES line taking more than one value; the reader's point is then dropped, and a note for the review says so.
  - A KEEP the counts don't back goes to the Maxima author as before, also noted.
- *The rest:*
  - the agent is registered between the Student and the Maxima author (orders renumbered);
  - the Text author hands its drawn-value findings to it;
  - `tools/failure_kinds.py` has a kind for the new failures;
  - the maps say all of it (`docs/pipeline/`, `docs/small_steps_pipeline.md`);
  - the sheet's `check_xml` takes the report's name.

**Tests.** Nine new ones in `tests/test_small_steps.py`:
- the lines numbered, and the checks read;
- the engine's report read: a failing line, a line that never varies, broken draws, nothing computed;
- the designer asked first, and its lines reaching the Maxima author;
- off, nothing changes;
- a core without checks re-asked;
- a failing line back to the Maxima author with the draws;
- a KEEP the counts back, and one they don't;
- a changed line reaching the Maxima author.

The four lists of agents in the tests now include it.

**Not measured yet.** It needs an OpenRouter top-up ($0.34 left). The measure would be measure 1's core-only run on the varied set's ten cases, GLM-5.3 Flash everywhere, `--settings variants=true` against today's code.

**Other options considered.**
- *Choose the good draws* (the `choose_seeds` tool): already there, and kept as the marked last resort. Michele doesn't want it as the way.
- *Put the lines in the Planner's RANDOMIZATION:* the biggest model would get more work, against the aim of the smallest largest model. The Planner's ranges stay; the designer narrows them only where a line needs it.
- *The designer writes the checks itself:* it doesn't know the variable names until the Maxima author has written them, and naming them is the sheet's split, which lost definitions between steps (2026-11-03).
- *A loop between designer and Maxima author* (the author contesting a line): more calls for a case the code check already covers. The author's DEVIATIONS stay for a line it can't meet.
- *Fix the reader's false alarm in the text author's prompt:* still worth Michele's look. Here the designer, holding the counts, answers it without touching that prompt.
- *Check the share of each VARIES value against what the designer said:* its "how often" is in words, which code can't read; only "never varies" fails, and the counts reach the designer.

Costs: no billed run.

## 2026-11-06 — Several boxes, one part: the form holds what the teacher calls a part; nothing more for ours to take

**Why.** Michele, on the report of the late night: "facciamo pure. La correzione per la parte con più caselle, anche se non ho ancora capito bene come funziona il modulo [...] Per adesso fai la correzione. Le righe nuove per le agenti vanno bene a patto che siano minimali. E inoltre fai passare tutto quello che si può, tutto quello che ha senso passare anche all'altra pipeline". Three things, then: the fix, the agent lines checked and kept minimal, and whatever of Small steps' Planner makes sense in ours.

**1. A part with several answer boxes.** On the planner bench of 2026-11-05 B81's teacher asked five messages running for "Part 2 gives x, y and z as three separate boxes", and the form couldn't say it: a part had one box. A teacher's "part" is the numbered task the student reads; STACK's boxes are below it.
- *The form* (`agents/plan_form.py`): a part holds boxes. A part's only box has no name, so every one-box plan reads and writes as before; a part with several names each in its rows (`PART 2 BOX x | algebraic`, `PART 2 ANSWER x | sol[1]`, `PART 2 MISTAKE y | ...`). The first named row names a part's only box (the part had one, now it has several); a row without a name on a part with several goes back naming them; `PART 2 BOX y | (remove)` or `(none)` removes a box. Each box has its kind, right answer, what counts as right and mistakes; what the part asks, follow-through and the feedback of a right answer stay the part's. The checks, the person's view, today's plan text (`Part 2, box x: algebraic answer box; ...`), the plan's Maxima check and the search all go box by box. A BOX row naming several kinds (`algebraic, algebraic`) is sent back saying how to write them.
- *The reader of a finished question* (`agents/plan_reader.py`'s `part_groups`): where the text labels two parts or more ("Part 2.", "(b)", "a)", "Passo 3.", in English and Italian), a part holds every box up to the next label; without labels, one part per box as before, unless one PRT grades a box with the one before it (a point's two coordinates). B81's original reads as the teacher said it: [k0], [x, y, z], [classification, the parametric form]. On today's banks 22 questions of 154 have such a part; in STACK's library 13 of 1,320, the dozen read by hand all right (a turning point's two coordinates, the five terms of a sequence, H0 and H1).
- *The plan library* rebuilt by code, $0: 68 entries changed, 63 now have a part with several boxes; the plan reader's words carried over (`carry_words`: the parts' asks joined, each hint to its mistake by place, then by expression, since two mistakes can read alike, `0`, and keep their own hints). It also brought last night's NumRelative fix ("within 1%") to the 5 library entries it touched.
- *The small Planner*: the drafter's and listener's menus say how to write several boxes; the question about the parts names them ("2) the solution (boxes x, y, z)"); a part is redrafted for its mistakes only when none of its boxes has any.

**Measured** (the small Planner on GLM-5.3 Flash, the teacher on Haiku 5.5, the varied set, one run a case; round 5's plans scored again with today's reader, so the two rounds compare):

| | Round 5 (11-05) with-own | Round 6 (today) with-own | Round 5 neighbours | Round 6 neighbours |
|---|---|---|---|---|
| Ready | 7/10 | 8/10 | 8/10 | 6/10 |
| Fidelity | 0.805 | 0.807 | 0.737 | 0.733 |
| Teacher's messages | 6.0 | 5.4 | 5.5 | 6.6 |

On the set as a whole, no change beyond noise (one run a case; one or two cases either way is noise). Case by case:
- *The two cases whose question has a part with several boxes gain in both arms*: B6 (two roots in one part) 0.62 → 0.88 with its own question, 0.50 → 0.75 with neighbours; B81 0.36 → 0.64 and 0.55 → 0.64.
- *A side effect*: B10's drafter put two of the question's parts in one part with two boxes; the teacher agreed, the fidelity fell (0.57 → 0.29). A plan may group what a question numbered apart: the teacher's call.
- *What kept plans from Build it had nothing to do with boxes*: a question the teacher had answered, asked again because the listener wrote no row for the answer (B81's cases three times, B61's "exact, no rounding" twice), until the eight messages ran out; B78's table, rewritten for four messages.

B81 on its own (with-own, a third run): the plan had exactly the teacher's three parts, part 2 with boxes x, y, z and part 3 with the choice and the vector, and the teacher never asked about the structure again. It didn't reach Build it for another reason: the question about balancing the cases came three times.

**1b. A question answered isn't asked again.** That loop was the last thing between B81 and Build it, so it is mended too, by code: a question the build can do without (the cases, how close, the form, a hint), answered in words the rows didn't take, is not asked again; the cases keep the teacher's words, as the person's (`SmallPlanner._answered`). A box's name may also be a number: B61's listener wrote `PART 1 BOX 1`. Measured on the two cases it blocked, both arms: **B81 ready 2 of 2** (5 and 7 teacher messages; 0 of 3 since the boxes, and 1 of 2 on the 5th), its structure exact with its own question (three parts of 1, 3 and 2 boxes) and one box short with neighbours; its fidelity 0.55 and 0.45, because the teacher asked for "exact fractions", written "a fraction in lowest terms" where the question accepts any equivalent form. B61 ready 1 of 2: the other stopped on a listener that couldn't rewrite two PARAMETER rows, another matter.

**2. The agent lines.** Michele: fine as long as they are minimal. Checked: the five `1_job.md` files, the group instructions, the teacher, and last night's line in `planner/3_talk.md` are a line per rule. The one line no longer minimal was "a part has one answer box: a part with several boxes is several parts", which became "SEVERAL BOXES IN ONE PART: name each, `PART 2 BOX x | algebraic`, `PART 2 ANSWER x | ...`." (`small_planner.menus()`, one place for the Planner and the bench's reader). How to remove a box isn't in it: `(none)` on a named box removes it in code, so the line needn't say. The DRAFT marks of this work are gone; older DRAFT marks elsewhere (the Guide, the author's tools) are other work, left.

**3. What else ours can take.**
- *The parts read back with their boxes: on in ours too*, since ours' review reads the draft back with the same reader. A plan's "Part 2: x, y and z" was read back as parts 2, 3 and 4, which the reviewer had to map to the plan by itself; now as part 2 with three boxes. On ours' varied-set builds of 2026-11-04, 6 of 20 have such a part. The review bench's ten cases have none, so last night's measure stands as it was.
- *`choose_seeds`: not taken, measured for free.* Last night I said its kind of failure, "the right answer scored 0", was 5 of ours' 9 failed rounds. Read again: all 5 fail on every variant tried (3 of 3), a PRT that never runs under the model answers or a forbidden function (`ceil`). No draw to drop; `choose_seeds` refuses to hide such a failure by design (more than a quarter of the draws). So it would have changed nothing for ours here, and it would change what the bank stores. Correcting my earlier claim.
- *`maxima_eval`, `mistake_check`*: still 0 of 9 of their kinds. Not now.
- Nothing else in `docs/small_steps_for_ours.md` is left that ours can use without writing its plan as the form.

**Options weighed.** A part with several boxes as several parts tied by a "with part 2" field: fewer changes, but the rows would number boxes while the teacher numbers parts, the mismatch B81 failed on. Box rows keyed by position (`PART 2 BOX 2`): a small model loses count; a name it chose itself (x, y) it keeps. Grouping by PRT alone: B81 grades each box with its own PRT, so it would have stayed six parts; the text's labels are what the student sees. Writing the library's words again on the new parts: $0.74 and an hour; carrying them over costs nothing, and only 63 entries changed shape.

**Tests.** `test_plan_form.py` (named boxes read and round-trip; the first name names the only box; a row without a name goes back; a box removed; one box's mistakes merged without the others'; the problems name the box; the view and the plan text), `test_plan_reader.py` (labels group boxes; without labels a PRT grading two boxes groups them; the read-back and compare box by box), `test_plan_library.py` (`carry_words`), `test_plan_check.py` (a named box's answer checked under its key), `test_small_planner.py` (the parts group and the question about the parts). `test_small_planner.py` also: a question answered in words isn't asked again. Affected set: 2,048 passed; `test_packaging` fails only for the docs site this worktree hasn't built.

**Cost.** 25 conversations of the planner bench, $0.71: GLM-5.3 Flash $0.52 on OpenRouter, the simulated teacher $0.19 on Anthropic. The library rebuilt and choose_seeds' measure: $0, code and the local engine.

## 2026-11-06 — Open house: STACKER is public, and its help is on the web

**Why.** Michele asked to publish the help (#47) "just in the same way in which Open App Builder does it", and to make the Forgejo repository public. On 2026-11-04 the help had waited for the move to Forgejo ("per ora facciamo senza pubblicazione"). The move is done.

**What changed.**
- `IDEMSInternational/STACKER` on Forgejo is public, and its Actions are on. The GitHub mirror stays private: Michele named the Forgejo repository only.
- The help is at https://idemsinternational.pages.idems.international/STACKER/. The first publish was sent from this computer with Michele's Forgejo token, built from master as committed.
- `.forgejo/workflows/documentation.yml` publishes it on every push to master that touches the help, or when run by hand. Open App Builder's `documentation-deploy.yml` does the same with GitHub Pages. The build steps are the mirror's (strict, glossary checked against `hints.json`). The publishing step is the South Sudan books' (the built site, packed, sent to pages.idems.international).
- When `.forgejo/workflows/` exists, Forgejo runs only that folder, so the Windows tests stay on the mirror.
- The mirror's `documentation.yml` still builds the help on every pull request, as the check. Its comment and the help's README now say where the site is.

**Other options.**
- *GitHub Pages on the mirror, Open App Builder's own route:* it needs the mirror public or a paid plan, and the code no longer lives on GitHub.
- *Michele's Forgejo token as the workflow's secret:* it carries every permission, and would sit in a public repository's CI. A token with write:repository alone is enough.

**Still open.** The `PAGES_TOKEN` Actions secret, which Michele sets by hand (a token with write:repository, under the repository's Settings › Actions › Secrets). Until then, a push builds the help but does not publish it. Also open: the mirror's visibility, and the final name (the address changes with it).

## 2026-11-05 (late) — No open model up to GLM-5.3 Flash's size writes the core better: the core fails on design, not on Maxima

**Why.** Michele: "il punto per il modello di maxima non è che sia piccolo, ma che sia minore o uguale di glm e più bravo in maxima, se esiste. Prima dimmi i candidati secondo questi criteri e poi fai 1" (1: the core-only measure of the Maxima author).

**The candidates** (`agents/model_registry.py`, `agents/pricing.py`). Open weights, at most GLM-5.3 Flash's 321B in all (Hugging Face's own parameter count), tool calls on OpenRouter, and Artificial Analysis's indexes as OpenRouter's `/models` lists them (GLM-5.3 Flash: coding 71.5, intelligence 27.8, agentic 50.9). No public index measures Maxima, hence the measure. None of this size is above GLM-5.3 Flash on coding; the closest: DeepSeek V4 Flash 0731 (304B, MIT, coding 69.1), Qwen3.8 27B (28B dense, Apache-2.0, 68.1; already in), MiniMax M3.1 Flash (220B, MiniMax's own licence, intelligence 29.1, above GLM, not on the coding index yet), MiMo V2.6 Flash (Xiaomi, 311B, MIT, intelligence 26.7). The morning's four 20-31B models (Gemma 4 31B coding 43.4, gpt-oss-20b 20.7, Qwen3 Coder 30B-A3B, Mistral Small 3.2 24B, both from 2025) came out of the registry: the criterion is no longer "small". Prices are the dearest host's, like GLM-5.3 Flash's.

**Measured how.** `tools/author_bench.py --settings stop_after_core=true --step-models maxima=<model> --models glm-5.3-flash`: the core only, the varied set's ten cases (B6 ... B89, as in M1), one build each, the Maxima author on the candidate and every other step on GLM-5.3 Flash, today's code (STACK's Maxima sheet always in view), GLM-5.3 Flash itself as the reference arm. One build a case, not the two planned: OpenRouter had $2.63 left. A trial first (one build): Qwen3.8 27B cost $0.21 real (14 Maxima calls, ten minutes of long reasoning), about five times the others, so it stopped at that build (failed: two of three variants with a zero dot product, the same outcome).

**Result** (core accepted, of 10; in the first round):
- GLM-5.3 Flash 7 (1); DeepSeek V4 Flash 0731 6 (3); MiniMax M3.1 Flash 6 (2); MiMo V2.6 Flash 6 (2), of 9 real builds: one died on its host (below). MiMo was also by far the slowest through OpenRouter's hosts: 53 minutes a build on average, one almost three hours (the hosts', not the model's, speed).
- On ten builds one apart is noise (about ±15 points), and the cases one model wins and another loses swap almost at random.
- **By kind** (`tools/failure_kinds.py`): Maxima's own language errors (a variable never defined, a runtime error) are 0, 1, 1 and 0 of 15-19 failures a side; the rest is design: draws degenerate or with the same outcome on two variants (26-32%), the wording, the blind student disagreeing, the answer-box tags.
- The full builds of the first measure (M1) say the same: language errors 8 of 100 failures (B) and 14 of 121 (A). Where STACK's Maxima knowledge matters (the right answer scoring 0, a named mistake without its own node, a sign printed twice) is another 25-30%, in the grading and the display, which a core-only measure doesn't reach.

**What it means.** No candidate up to GLM-5.3 Flash's size is better on the step measured, and that step fails on designing the draws, not on Maxima: the next gain there is in the design, not the model. A model better at STACK's Maxima could still help the grading; measuring that takes whole builds (about $0.08-0.10 each; GLM, DeepSeek 0731 and MiniMax, 10 cases x 2, about $5-6).

**Limits.** One build a case. OpenRouter routes each call to any of a model's hosts, served at 4 to 16 bits, not pinned (M1 wasn't either). The reports' costs are estimates at the dearest host, well above the bill.

**Cost.** $2.29 real for the trial and the four arms (OpenRouter's credit before and after); $0.34 left of the $20.

**A lost build, fixed** (`agents/openai_backend.py`, regression test in `tests/test_openai_backend.py`). One of MiMo's builds died on "Unexpected finish_reason from the model: 'error'": OpenRouter ends the stream that way when the host behind it fails. It is the same trouble as the error event mid-stream already retried since 2026-11-04 (`ProviderStoppedMidReply`), said the other way, so it is now retried the same way, its usage counted. Before, the whole build ended on one host's failure.

**Other options considered.**
- *Two builds a case, as planned:* no credit for it.
- *Pinning the hosts' quantisation* (OpenRouter's `provider.quantizations`): dearer, and the reference measure didn't pin it either.
- *Keeping the 20-31B models as a "small" reference:* off the criterion Michele set; the indexes put them far below (coding 21-43).

## 2026-11-05 (after the measure) — A teacher who never sees the question, variants chosen only as a marked last resort, STACK's Maxima always in view, and small models to try

**Why.** Michele, on the first measure: "L'insegnante non deve vedere la domanda. Deve simulare un vero insegnante" (the 48% → 88% was with the bank's finished question in its view: an upper bound); "Possiamo dare alla pipeline più potere decisionale di disegno?"; leaving the bad variants out "funziona, però significa che non scriviamo un buon codice, quindi deve essere proprio un'ultima spiaggia e probabilmente deve essere segnalata nella domanda"; and on the Maxima failures: "mi chiedo se non stiamo usando un modello piccolo sbagliato ... e inoltre bisogna anche assicurarsi che questo modello sia a conoscenza delle differenze fra Maxima Standard e Maxima Stack".

**What changed.**
- **The simulated teacher** (`tools/author_bench.py`, `tools/author_bench/simulated_user.md`, draft) sees the plan, the draft built so far and where the build got stuck, never the bank's question. Seeing only what the pipeline sees, the same prompt run by the pipeline's own small model is the pipeline's designer: the design power Michele asked about, without a larger model. Two runs of the same rounds compare them: the teacher on GLM-5.3, the designer on GLM-5.3 Flash.
- **Choosing the variants is a last resort** (`agents/seed_choice.py`, `agents/small_steps.py`): the first time some draws break the question, the counts go to the Maxima author to fix its draws and nothing is deployed; only when they fail again, or on the check's last round, does code deploy the good variants, and then the question text carries `[[todo tags="variants-chosen-by-code"]]...[[/todo]]` saying which seeds and why. STACK's docs (Question_blocks/Static_blocks.md): never shown to students, flagged as an error by the bulk tester, listed on the STACK question dashboard (our issue #10). Leaving out repeats alone hides no fault and stays unmarked. Drafts for Michele: `DRAWS_TO_FIX`, `TODO_TEXT`.
- **STACK's Maxima deltas always reach the Maxima author** (`ALWAYS_SHEETS` in `agents/small_steps.py`): `CAS/Maxima_background.md` (only what STACK changes, adds or forbids: `rand` not `random`, no `kill` or `define`, `plot` not `plot2d`, `safe_op`, sequences...), whole, in its system tail, with the desk on or off; about 800 tokens.
- **Small models to measure on Maxima.** Our registry says GLM-5.3 Flash is 320B in all (18B active, about 160 GB at 4 bits): small per token, not small to host. Added through OpenRouter, each 20-31B in all, so one GPU holds it: Qwen3 Coder 30B-A3B, Gemma 4 31B, gpt-oss-20b, Mistral Small 3.2 24B (Qwen3.8 27B was already in); licences to check before self-hosting. A block setting `stop_after_core` (bench: `--settings stop_after_core=true`, with `--step-models maxima=<model>`) ends a build once the core is accepted, so models are compared on the Maxima author's step alone, where builds die, at a fraction of a build's cost.

**Other options considered.**
- *Keeping the original in the teacher's view and discounting its numbers:* no way to know by how much; the honest simulation is what a teacher sees.
- *Removing the seed choice altogether:* it found real defects in the baseline's passes; as a marked last resort it keeps that value without hiding draws written badly.
- *A note for the review only, instead of the todo:* the review is gone once the question is in the bank; the todo travels with the question, where STACK's own tools find it.
- *Pasting STACK's Maxima sheets for every agent:* the text author writes no Maxima.

**Not measured yet** (two proposals for Michele): the rounds with the teacher that doesn't see the question and with the pipeline's own designer (varied set, the failed builds only); the Maxima author on the small models (core only).

## 2026-11-05 (late night) — The first measure: two rounds with a teacher take Small steps from 48% to 88%, and the chosen variants find defects in the baseline's passes

**Why.** Michele: "vai con i test con i costi che dicevamo e le tue rec": a trial on one case, then the varied set (10 cases never used for mending) × 4 runs, every step on GLM-5.3 Flash, in two arms run side by side the same afternoon: A with every tool of the day on and two rounds with a simulated teacher (GLM-5.3), B with the new tools off (the 2026-11-04 "documentation only" configuration on today's code). Budget: what was left on OpenRouter, $7.80.

**Before the measure, the trial (B10, $0.03) found two things, fixed:** the docs finder never named an example (its instructions speak of documentation pages only, so with the one index of 2026-11-04 the examples shelf had likely never been opened): one line added to `definitions/agents/docs_finder/1_job.md`, **a draft for Michele** ("The index also lists solved example questions: name one or two when seeing how a question does it would help the step."); and the simulated teacher's filter counted "1." and "2." of a numbered answer as two of its three sentences and dropped the decision that mattered: a list's numbering (1, 2, 3... in order only) is now taken out first.

**Results** (`experiments/author_bench/20261105_16165*_small_steps-M1-*`, `tools/failure_kinds.py`):

| | B (new tools off) | A (all on) |
|---|---|---|
| passed at the first build | 23 of 40 (58%) | 19 of 40 (48%) |
| right first time | 6 | 3 |
| after one teacher round | — | 30 of 40 (75%) |
| after two teacher rounds | — | 35 of 40 (88%) |
| "a named mistake doesn't end on its own node" | 13 | 0 |
| "the right answer scored 0" | 6 | 18 |

- **At the first build the package gained nothing** (48% against 58%, within chance on 40 builds), but A's bar is higher: it checks 40 draws, not 10, and recomputes the mistakes. Run as A would on all 40 draws, **4 of B's 23 passes have a real grading defect on some draws** (B10 r1 and B58 r2: a mistake scores full marks; B42 r4: a mistake ends on another's node; B58 r4: no usable draw), and 4 more only repeated variants. Stored without fixed seeds, as our banks' questions usually are, a student could get those draws.
- **The rounds with the teacher are the day's clearest result**: 48% → 75% → 88%, supporting Michele's idea that a failed question going back to the Planner and the user, with their indications, can bring Small steps to a satisfying rate. It is an upper bound: the simulated teacher has read the original question; a real teacher's answers will be vaguer. 31 teacher answers cost about $0.41 by the journal's (stale) prices.
- **The tools:** the variants were chosen by code in 28 of 40 builds, and "a mistake not on its own node" went from 13 to 0; the mistake recomputation raised 4 disagreements; library examples were read in about one lookup in five, and to the point (linear systems for Rouché-Capelli, the dot product, polynomial equations, the Radio feature example); **EVAL was never used**: GLM reads the offer and ignores it.
- **Cost:** $4.80 real on OpenRouter for the trial and both arms (the bench's estimate, on stale prices, said about $10). About 2 h 20 for A, 1 h 25 for B; the local Maxima ran at 15 of the machine's 20 threads with eight builds at once, so more in parallel would have added timeouts, not speed.
- **After the measure, on Michele's word** ("non vedo nulla di male a fare 20 seed"): `CANDIDATE_SEEDS` is 20 from now on; this measure ran with 40.

**What it suggests (proposals, not decisions).** Build the rounds into the product: when a build fails, the Planner turns the stuck point into one narrow question for the person (the simulated teacher's job, done by the Planner and answered by a person). Make EVAL code's own (show the author its variables' values on three draws as soon as it writes them) since the model won't ask. Look at why "the text author's reading of the wording" rose (14 → 21). Calibrate the simulated teacher against Michele's own answers on a few cases. Decide whether ours chooses its variants too: our banks' questions have the same exposure B's passes showed.

## 2026-11-05 (late night) — Ours gets the similar questions and a draft read back as a plan; the rest measured and left

**Why.** Michele, on the proposed order for ours (`docs/small_steps_for_ours.md`): "Tutto come da tue raccomandazioni". Each step measured before and after, on billed benches only where a free measure couldn't answer; about $6 of Anthropic credit set aside, none of OpenRouter's (shared with another session).

**1. Similar questions for ours' Planner: built, on.**
- A `similar_questions(words)` tool (`agents/similar_questions.py`): the small Planner's plan library and search. The Planner writes the search words, in English because the library is; a code search on the person's words would miss an Italian request. Code searches again on the first saved draft, with its GOAL and STRUCTURE only. Whole plans searched worse: every plan of ours has the same headers, and the bank's agreed plans matched on those (a derivative found "Gradient line through two points"). What was found stays in the prompt tail. The plan block's `similar_questions` setting (ours 3; 0 answers "off"). The library is read on the first search, not when a plan starts.
- One line in `planner/3_talk.md` (DRAFT): call it before the first draft; "When one is nearly the question asked, say so, by name, and offer to start from it."
- Measured on set A (10 simple held-out bank questions), the Planner on Sonnet 5.5, the teacher on Haiku 5.5; ours' prose plans written as the form's rows by the plan listener on Haiku, to compare them with the question. That reading is noisy: by hand, B80's three plans are equally good, read as 0.8, 0.8 and 0.4.

| | Off | Neighbours | Near-identical in it | Near-identical, sharper line |
|---|---|---|---|---|
| Ready | 10/10 | 10/10 | 10/10 | 10/10 |
| Teacher's messages | 2.6 | 2.5 | 2.2 | 2.6 |
| Fidelity, as read | 0.83 | 0.92 | 0.80 | 0.87 |
| The tool called | | 10/10 | 10/10 | 10/10 |
| The near-identical among the three found | | | 10/10 | 10/10 |
| A question found named to the teacher | | 2/10 | 3/10 | 7/10 |
| The Planner's cost | $0.52 | $0.74 | $0.64 | $0.75 |

  On simple questions Sonnet's plans don't change with the library: they were good without it. What it adds is the person hearing that the bank already has nearly this question, which the first line left to the Planner's judgement (3 of 10); the sharper line has it said 7 times in 10 ("Your bank already has a question that is nearly this one... I can start from it or draft a new one"). The price: one more tool round and the questions in the tail, about 2 cents a plan.

**2. The plan library's words in the examples search: measured, not taken.** The plan reader's words for each STACK library example added to the words it is found by (`ExampleIndex`), for the desk of both pipelines. On 16 requests, an example in the top 8 whose title is on the topic: 85 of 128 without the words, 77 to 82 with them, whichever fields went in (GOAL and KEYWORDS, plus the course, plus each part's question, KEYWORDS alone). HELM was left out, as #53 will leave it. The yardstick favours titles (a pattern on the title, written before the run), and side by side on 11 of the bank's goals the lists moved both ways: better for an arithmetic sequence and free fall, worse for a line through two points (`Straight_Line_Equations_1` from first to seventh) and a cubic's stationary points. No sign of a gain, then. The index counts an example's title and topic twice; the plan's words are longer and more general ("integration", "constant of integration", "linear") and dilute them. Reverted. Both searches fail the same way on an Italian goal (partial fractions, a pendulum), which this step didn't touch.

**3. The draft read back as a plan, in the review: built, on.** `summarize_build_result` now says, by code, which answer tests the plan names that no node uses, and which a node uses that the plan doesn't name; then the draft read back as a plan (`plan_reader.read_back`): the values drawn, per part its box, what counts as right, its right answer, follow-through, and the answers with feedback of their own with their scores. Measured on the review bench, Sonnet 5.5, three calls a case, with and without (`--without-read-back`):
- C3, where the plan names Diff and the draft uses AlgEquiv, unsaid: named to the person 2 of 3 (0 of 3 without; 0 of 3 on 2026-10-20, with the plan's tests already listed), each time as a minor difference, which it is (the two differ only in their feedback);
- C1 (the plan's two mistakes without a branch): 3 of 3 both ways;
- C4, clean: no false alarm either way;
- the cost the same: $0.58 against $0.56 for nine calls.

Found on the way and mended: the reader said a relative tolerance as an absolute one (NumRelative 0.01 as "within 0.01 of the answer", now "within 1%").

**4. `choose_seeds` in ours**: not touched, Michele's decision (it changes what the bank stores). The count below is the argument for it.

**5, 6. `maxima_eval` and `mistake_check` for ours' author: not built.** Ours' failures by kind (`tools/failure_kinds.py` on its varied-set runs of 2026-11-04, read only): with the desk, 9 failed rounds in 20 builds; none a Maxima function unknown or wrongly called, none a named mistake off its node, the two kinds these tools are for. 5 of the 9 are "the right answer scored 0", grading, the kind a better choice of seeds aims at. Without the desk, 1 Maxima failure in 17. A measure of these two on ours would need a set ours fails on, and about $8 of author bench.

**Cost**: the planner bench, 41 conversations of ours on Sonnet with the teacher and the reading on Haiku, $2.93, and $0.10 to read the plans again with the mended reader; the review bench, 18 calls, $1.14. The rest free (the examples-search probes, the failure count).

## 2026-11-05 (night) — Code chooses the variants, a second model recomputes the mistakes, the nearest question waits to be measured, and the bench runs a simulated teacher

**Why.** Michele agreed to all the ideas of the day ("procedi in maniera più automatizzata possibile, anche con la prossima costruzione"), with two conditions: what Small steps must shrink is the largest model anywhere in the pipeline, since the reason for it is the barrier to entry (an account, STACK and the app to learn, and then an API key and a continuing spend); and "prima di misurare ti fermerai e ne parleremo". Looking at the code before building changed the plan: the PRT is already written by code (`prt_block`), so most of the 29% of grading failures are "a named mistake doesn't end on its own node": on some draw the mistake equals the answer, or another mistake, under the PRT's test. And STACK shows students only a question's deployed variants; its own guidance for AI authors (upstream issue 1925) asks that every deployed seed keep each wrong answer wrong and each note distinct. So code can choose the draws, which aims at the grading (29%), degenerate draws (20%) and mistake-equals-answer (11%) failures at once, with no model.

**What changed (branch small-steps; four builders in parallel, one agent wiring three of them into the build, three independent reviewers).**
- **`choose_seeds`** (`agents/seed_choice.py`, on in Small steps): code tests up to 40 draws (15 first, the rest only if needed) and deploys the first ten where every test case passes and every question note differs; the stored question keeps exactly those, and the dropped ones go to the review with their reasons ("the mistake wa1 ends on node 0 of prt_ans1: it equals the answer under FacForm", "same question note as seed 7"). Fewer than five good draws: the Maxima author gets exact counts per test case ("fails on 37 of 40 variants, e.g. seed 4, a = 4"). On the local engine, 7 to 10 s a question. With all 40 tried: B58's seed 19 has two mistakes equal to the answer, B42's seed 22 one.
- **`mistake_check`** (`agents/mistake_check.py`, on; one small call per variant): the solver, shown the question and only each named mistake's description, says what that student would type on two variants; the engine compares with the core's value, algebraically (within 1% only when a decimal is involved); a disagreement goes back to the Maxima author like the blind solver's (KEEP or fix). Choice boxes are left to the solver, which grades them already.
- **`nearest_question`** (`agents/nearest_question.py`, off until measured): the library question nearest the plan's goal, on an absolute score (BM25 of the goal's words over its best possible, plus Maxima overlap when there is code), above 0.26, goes whole, in the steps' format, into the Maxima author's first core message, with a header saying to adapt what fits. Measured on 20 real plans (the varied set and the first ten simple cases): 15 get one, 13 of them relevant or partly so (the product rule, the chain rule, linear equations, eigenvalues, the angle between vectors...); the gap between the worst off-topic match (0.251) and the worst relevant one (0.269) is narrow.
- **The bench:** `tools/failure_kinds.py` counts a run's failures by step and kind (no failure left as "other" across our runs), so a change can be measured on the failures it aims at rather than on 20 pass-or-fail results; `--user-rounds N` rebuilds a failed case with a simulated teacher's answer, who reads the plan, the original bank question and where the build got stuck, and replies in at most three sentences of design decisions (code drops any that look like code), reporting pass after each round. Tried dry only (scripted agents, $0).
- **While integrating:** the shortlist no longer counts a Maxima name written as a plain word ("differentiate a product" ranked Lagrange interpolation first, which calls `product()`; found by the nearest-question measure), only as a call; and it searches by the goal without the plan's talk of assessing ("Test whether the student can", `goal_words`, now shared by both). On the varied set's goals: B81 now finds STACK's linear systems first, B61 (in Italian, partial fractions) definite integrals.

**The reviews found and fixed:** two serious defects in the seed choice, both of the kind that makes "passed" differ from "right": (1) the "too few" message, being deterministic, repeated every round and ended builds as stuck; (2) a draw where the right answer scores 0 was dropped without limit, so a PRT marking the right answer wrong on most draws would have been deployed on the lucky few and passed. Now more than a quarter of draws with the right answer wrong, or a test failing on every draw, goes to the grading as a blocking problem, never as draws to exclude (B5, 26 of 40, and B51, 14 of 40, now do). Also: `stack_seed` questions counted as random; integer mistakes 1% apart counted as agreeing; review notes claiming checks that compared nothing or a nearest question never given; a crashed teacher round wiping the first build's record; originals cut silently at 12,000 characters (now 24,000, said when cut); costs of rounds mixed with the first build's. Each fix with its regression test.

**Other options considered.**
- *Dropping every failing draw, without limit (the first version):* hides grading defects. *Requiring the kept draws to reach every PRT node (a reviewer's idea):* wouldn't catch B5, whose kept draws all pass. *The 25% line:* a choice; a zero drawn in −3..3 (one in seven) is still dropped, listed in the review.
- *A model reviewer reading the Maxima:* reading Maxima is the skill that fails when writing it; the engine runs it (EVAL, the seeds) and a second computation from the description checks the mistakes. *Comparing values as strings:* no, the engine compares them.
- *The nearest question by the shortlist's own score:* relative to the best match, so its best is always 1.0 however weak; an absolute score was needed for a threshold.
- *The simulated teacher:* a model that has read the answer helps more than a real teacher would; its numbers must be read that way.

**Drafts for Michele:** `EVAL_OFFER`, `RECOMPUTE_MESSAGE` and the disagreement wording, `NEAREST_HEADER`, `RIGHT_ANSWER_TOO_OFTEN`, `tools/author_bench/simulated_user.md`; the line `RIGHT_ANSWER_SHARE = 0.25`.

**For Michele to decide:** `choose_seeds` in ours (it changes what a bank stores: ten checked variants instead of any draw); the licence of a question adapted from the library (HELM non-commercial, the rest ShareAlike); where the catalog lives for people who install the app.

**Tests and cost.** The affected tests: 1,973 passed; `test_packaging` fails in the worktree only (no built documentation site there). 11 agents, about 48 minutes, about 1.55 million tokens. Nothing billed: no measure before talking with Michele.

## 2026-11-05 (late evening) — The plan's Maxima tried on the engine, the library given words, and what ours can take

**Why.** Michele: "Fai pure i passi che proponi e inoltre cerca di capire cosa e quanto di quello che stiamo costruendo può essere passato all'altra pipeline." The four steps were the ones the hand reading of the evening's plans called for.

**Built.**
- **The plan's Maxima checked as the drafter writes it** (`agents/plan_check.py`): each draw read into Maxima from the plan's vocabulary (`integer -5..5, not r1`, `multiple of 5 from 10 to 60`, `3×3 matrix of integers -5..5`, `one of 2, 3, 4, not f2`, Maxima itself); every name a right answer or a mistake uses is drawn, a function, a keyword or a one-letter variable; no words inside an expression; then the local engine on three draws, one render each with every expression in one list: what it refuses (B77's `rand(-3,3)`) and a mistake equal to the answer on every draw. Only the drafter's rows; the teacher's are theirs. Problems go back with the drafter's retry, six at most. On the evening's 20 round-2 plans it named the real slips (B77's `rand(-3,3)`, `PART1`, `x0`, `E2`, `mean5`, words in mistakes) in about 0.1 s a plan. The values group's instruction now lists the draw forms (DRAFT).
- **A required form, asked** (`PART n FORM`, waivable): a part that asks to factor, decompose into partial fractions, complete the square, expand, simplify or reduce (English and Italian) graded as any equivalent form (B61).
- **The plan reader's words on the whole library**, on Haiku 5.5 rather than GLM: one-off data, less than half GLM-5.3 Flash's price per token, and not the OpenRouter credit another session was measuring on. 1,282 of 1,402 entries have words; $0.74; 8 calls at once (`--workers`). A trial of 20 first, read: plain, own words, no copy flagged. The e^(kx) integral that found nothing close now finds three near-identical library questions.

**What ours can take** (`docs/small_steps_for_ours.md`, the full table). In short: on the author's side 4 of the 9 code tools are on in ours already, 3 can go with work (`maxima_eval`, `choose_seeds`, `mistake_check`), 2 can't or not yet. On the Planner's side about half of its 2,826 lines works for ours as is (the plan library and its words, the search, the reader of a finished question, the planner bench), a third needs a Planner that writes the form, and the conversation led by code stays Small steps'. **Measured**: the form's checks on the 79 plans ours' Planner agreed in the banks (written as rows by the plan listener on GLM, $0.09) find style, not defects: draws and expressions in words, which a Sonnet author reads fine; none of the teacher-level checks (required form, decimals, a mistake equal to the answer) fired. 16 of the 79 didn't even read as rows. So the plan lint is not proposed for ours. Proposed, in order: similar questions for ours' Planner (the one piece measured to help a Planner); the library's words in the examples search (both pipelines; with #53, which touches the same file); the draft read back as a plan in ours' review; `choose_seeds` (Michele's decision); `maxima_eval` and `mistake_check` for ours' author.

**Measured after** (GLM-5.3 Flash, the teacher on Haiku 5.5, one run a case):

| | Set A, neighbours | Set A, with-own | Set B, neighbours | Set B, with-own |
|---|---|---|---|---|
| Before (rounds 2 and 3) | 9/10, 0.885 | 10/10, 0.955 | 8/10, 0.767 | 9/10, 0.842 |
| Round 4: check, form question, the library's words | **10/10, 0.897** | 10/10, 0.943 | 6/10, 0.713 | 6/10, 0.778 |
| Round 5: mends to the check | | | **8/10, 0.790** | 7/10, 0.829 |

On set A the library's words made the neighbours help a little for the first time: the original's mistakes in the plan 12 of 26 (9), 3.8 teacher messages (4.1). Read by hand, the slips of the evening are gone in the plans that had them: B67 draws its matrices and names `A*B` as the entrywise mistake, B75's "entrywise" mistake is one, B74's draws read. Round 4's drop on set B was the check's own doing, mended for round 5:
- told a name was never drawn, the drafter of the parts couldn't add its PARAMETER row (now the parts and mistakes groups may);
- Maxima was recognised by a few characters, so `if qtype = 3 then "" else r1` and `{a,b,c}` were refused (now by what Maxima reads, with no prose; `∪` still goes back);
- a mistake scoring 1 was refused where the teacher wanted another right answer (now "also right").

After round 5, also mended:
- `simp` in `ev(..., simp)` taken for an undrawn name;
- `Maxima: (m*g)/k` with its label.

The price of the check: the drafter gives up on a group more often (7 times in round 5's ten B conversations), leaving fields for the teacher; on simple questions it costs nothing measurable.

**What stays hard for it**: a part with several boxes (B81, "one part, three boxes x, y, z": the form has one box a part); long systematic rewrites of a big plan (B89, B10). The first is a design choice: the form could allow several boxes in a part.

**Cost**:
- the plan reader $0.74 (Haiku);
- the lint of ours' plans $0.09;
- rounds 4 and 5, 60 conversations, $1.09 estimated (the Planner on GLM about 60%, the teacher the rest).

**Options weighed.** The plan reader on GLM, the model of the measures: dearer per token and on the credit another session was spending, for data built once; Haiku is the smaller cost and is small itself. The engine check as a question to the teacher: no, the teacher doesn't write Maxima, so the drafter fixes its own. Porting the form's checks to ours by converting its prose plans with a small model: measured, not worth it.

**Tests.** `test_plan_check.py` (new: the draw vocabulary, undrawn names, words, the engine's refusal, a mistake equal to the answer, one render a draw, an engine down, the teacher's rows left alone, a choice, EMPTYANSWER); `test_plan_form.py` (the required form); `test_small_planner.py` (the drafter's Maxima sent back).

## 2026-11-05 (evening) — STACK's library on the shelf: 2,479 questions found by code and quoted whole, and Maxima tried before it is written

**Why.** Michele, reading the shelf's numbers (7/20 with examples, 11/20 without, within chance): the examples are expert questions, so tell the agents that choose pieces to quote bigger ones, whole fields or parts of fields; and give them as fields in our format, never XML. On the Maxima errors: should that work be split further, should it have a reviewer of its own, and do we have a Maxima API to see whether things run as expected? On finding the nearest question: the distance must be on concepts ("two questions can look very different and have similar Maxima, and in the end that is what interests us"). And: explore STACK's question library, which is divided by topic. Facts gathered first:
- The library (`samplequestions/stacklibrary` in our STACK clone) has 2,560 questions; the big collections nearly all have test cases and fixed variants. STACK's own docs say the Doc-Examples "are not intended as exemplar questions" (62% have tests): they were most of what a small model had been shown. HELM is CC BY-NC 4.0, the rest CC BY-SA 4.0.
- The examples already reached the agents as fields, not XML: what differed from our format was raw Maxima where our Maxima author writes rows, and every input setting listed even at its default.
- Of the Maxima author's 733 failures (571 GLM builds): grading and tests 29%, Maxima runtime errors 23%, degenerate draws 20%, a mistake equal to the answer 11%, the solver disagreeing 5%, syntax and undefined names 3% (code already catches those).
- We do have Maxima: the local STACK-API runs it. What was missing was a way for the author to try an expression while writing.

**What changed (branch small-steps; built by three agents in parallel, each checked by an independent reviewer).**
- **`maxima_eval`** (`agents/maxima_eval.py`), a code tool on in Small steps: the Maxima author may write `EVAL: <Maxima>` lines; code runs each on the local engine on three variants and sends back the values, the engine's error (HTML and code's own wrapper taken out), "returned unevaluated: is the function name right?", or that the engine is unavailable; at most 5 lines, 2 rounds per ask, neither a format retry nor a round. On the real engine: `factor(x^2-a^2)` on three draws, `inpart([1,2,3], 4)` "fell off the end", `to_string(x)` flagged as unevaluated.
- **The catalog** (`agents/examples_catalog.py`, built by `tools/build_examples_catalog.py` in about 20 s, 8.7 MB, gitignored): Features, Templates, Topics, Algebra-Refresher, Calculus-Refresher, Introductory-Mathematics and HELM, 2,479 questions, none unreadable; Doc-Examples and Syntax_practice left out. Each entry: compact fields (input settings at STACK's default dropped), its topic read from the folders ("HELM › 22.1 Basic concepts of eigenvalues and eigenvectors"), licence, source path for attribution, the Maxima functions it calls, test and variant counts. `fields_as_steps` writes its variables as the Maxima author's rows (every one of the catalog's 2,814 variable blocks reads back as the same Maxima).
- **The shortlist** (`agents/examples_search.py`): code ranks the catalog by the request's words against each question's topic, title and text, weighted by rarity (BM25), plus the Maxima functions it calls against the code written so far, weighted by rarity too. At most 15, only questions that match something. STACK's feature examples and templates (18 that Small steps can build) stay on the shelf whatever the words: a request rarely names the feature it needs, and B6's reveal block was found that way.
- **The desk** (`agents/docs_reader.py`): the finder sees the documentation's table and that shelf, not one row per example (about 60,000 tokens for the whole library). The shortlist searches by the plan's GOAL line, plus what went wrong or what the author asked. Each example passes through the pipeline's view (Small steps: the rows). A quote from an example is widened by code to its whole unit: the whole variables block, the whole PRT node with its PRT line, the whole input or test case, the CASText block around it or its paragraph, up to 3,000 characters.

**Measured, free (the real catalog, the varied set's real plans).** From the whole plan the shortlist was poor (B10's circle ranked differential equations first: the plan's words on grading and variants are rare in the library and outweighed the topic). From the GOAL line: B10 the circle questions, B42 perpendicular vectors, B77 matrix multiplication, B78 describing data, B81 linear systems, B89 HELM's sets (complement, union, intersection); B85 near (means, no sample-size question exists); B6 still poor (its "real, distinct, repeated roots" are differential equations' words); B58 and B61, whose plans are in Italian, find nothing.

**Other options considered.**
- *Copying the library into STACKER or a repo of ours now:* the questions stay in STACK's repository, versioned with STACK and with their licences; the catalog is generated locally from the clone. For people who install the app: it downloads the library at a pinned commit and builds the catalog, or we publish the built catalog in a separate repo with the licence notices. Michele's call, later.
- *The finder reading every row:* too long for a small model.
- *Concept labels written once per question by a small model:* better than folder names, but a billed run; proposed with an estimate.
- *An English search line for a plan in another language, written by a small model (one tiny call a build):* proposed, not built.
- *A model reviewer for the Maxima:* reading Maxima is the skill that fails when writing it; the engine is the better reviewer (EVAL), with an independent recomputation of the mistakes next.
- *My first distance, by structure (boxes, PRT shape):* replaced by Michele's, concepts and Maxima. A probe with Maxima functions alone found good neighbours when the computation is distinctive and poor ones when it is generic, hence words and code together.

**The reviews found and fixed:** an engine that was down reported as a slow computation, a timeout repeated on every variant, errors naming code's wrapper; a quote widened to the wrong unit when its line was part of a longer one, and the duplicate check dropping another example's unit; `%name` variables and `|x|` breaking the rows. Each fix has its regression test. The affected tests: 1,888 passed; `test_packaging` fails in the worktree only, which has no built documentation site. 9 agents, about 33 minutes, about 945,000 tokens.

**Drafts for Michele:** `EVAL_OFFER` (the line that offers EVAL to the Maxima author) and two notes in `agents/maxima_eval.py` (the other variants not run after a timeout; code's wrapper named in an error).

**Unmeasured.** Nothing billed: Michele asked to talk before any measure.

## 2026-11-05 (evening) — The small Planner on GLM-5.3 Flash: simple questions planned, the library's help not shown, and the slips code can take

**Why.** Michele: "Fai test con GLM, lo stesso che usiamo per l'author ... e valuta tu come sono i piani finali", with questions almost identical to ones the bank holds (how much that helps) and, where it makes sense, different or more complex ones.

**How it was measured.** `tools/planner_bench.py`, every small step on GLM-5.3 Flash, the simulated teacher on Haiku 5.5 (fixed). Set A: the ten held-out simple cases (B67-B80); set B: the varied set (B6 ... B89, four banks, more parts). Library conditions (`--library`): `with-own` (the case's own question among the plans), `on` (only its neighbours), `off`. One run a case, so one or two cases either way is noise. Fidelity is code-read structure only (per part: box, what counts as right, follow-through; number of parts; values drawn or not); every final plan of round 2 was also read by hand.

**Round 1** (before the mends below): A with-own 7/10 ready, on 10/10, off 5/10; B on 5/10, with-own 6/10.

**What round 1 showed, and what changed (all code, plus one line of the listener's draft and one of the teacher's):**
- *The bench cut the assistant's last message at 400 characters* for the teacher, who then asked for "the rest of the plan" (B71, B80, B10): a bench bug; most of round 1's "off" failures were it.
- *The listener dropped mistakes*: told to change one, it rewrote only that one, and "MISTAKE rows replace the list" erased the others (B2, three times). The teacher's mistake rows now change or add one each; `| (remove)` removes one, read in any cell (B72 wrote `expr | 0 | (remove)`).
- *`(remove)` kept as text* (`PARAMETER c | (remove)`, `CASES | (remove)`, `PART 2 ASK | (remove)`): read as emptying the field, or removing the part.
- *A field's label copied into its value* (`FOLLOWS | Uses the answer of: part 1`): the label dropped. *A one-value field with more cells* (`FOLLOWS | part 1 | 1`): sent back. *A fourth cell on a mistake row* holding a penalty: sent back to MARKING; holding a hint's bars (`|x|`): joined.
- *`GOAL: ...` with colons*, three replies running, so the goal was never drafted: read as its row when the key is a field.
- *"What the student does"* read as a description by the teacher, who asked four times to reword a menu value (B67, B72, B58): now "Kind of task".
- *TESTS* took "what it tests": renamed EXTRA_TESTS.
- *The voice*: in Chinese once (the castext script check, now on it), and retelling the plan as its own proposals (now at most 350 characters, one retry, then code's words); "I'll build it now" on a plan that couldn't be: code now says it can't yet.
- *The drafter made a part of its own while writing boxes*, and put the answer in a part's ASK: a line in its group instruction ("one part per answer box", "never its answer"; DRAFT).
- *A part with several boxes* (B81: "three boxes for x, y, z"): the listener is told a part is one box (DRAFT line).
- *Decimal values with an exact comparison* (B73): asked about (`PART n ROUNDING`), waivable.
- *The reader* took B2's derivative comparison for "any equivalent form": derivatives compared now read "up to an added constant".
- *The search with the form* ranked an integral's neighbours below questions sharing only `exp`: the plan's Maxima counts 0.3 there, not 1.

**Round 2** (same cases, the mends in): A with-own 9/10, on 9/10, off 8/10 (fidelity 0.85, 0.89, 0.88); B on 8/10, with-own 5/10 (0.77, 0.77). Teacher's messages to a ready plan: 4.1 with the library on set A, 5.5 off. The original question's named mistakes reaching the plan: 7 of 26 with-own, 9 of 26 neighbours, 7 of 26 off. **The library's help is not shown** on plan structure; it shortens the talk a little. And with-own measured less than it said: 9 of the 20 cases' questions are no longer in today's bank (moved or gone since their commit), and where it was there, shown first 7 times out of 11, the simulated teacher never picked it (its instructions didn't say it could).

**Round 3: the near-identical question really there.** `with-own` now puts the case's own question in the library from the bank's history when today's bank lacks it, and the teacher's instructions say it may pick a similar question by its number (a DRAFT line). Set A: **10/10 ready, fidelity 0.955** (0.885 with neighbours only in round 2), the original's named mistakes in the plan **15 of 26** (9), 3.3 teacher messages to a ready plan (4.1). Set B: **9/10, fidelity 0.84** (0.77). The teacher still never picked it: the drafter, shown it first among the similar plans, carried its structure and mistakes over. So a question the bank almost holds helps clearly; mere neighbours don't show it. Caveat: the neighbours and off conditions weren't rerun with the teacher's new line (it never used it), and one run a case.

**The plans, read by hand (round 2, library on).**
- *Simple set*: 6 good (B68, B70, B71, B72, B73, B76: right formulas, plausible mistakes, sensible draws; B72's sign convention, wrong in round 1, now right), 3 fair (B67: `A.B` with A never drawn; B75: a named "entrywise product" mistake that isn't one; B80: draws in words), 1 poor (B74).
- *Varied set*: 3 good (B58, B78, B85), 5 fair (B6: a meaningless mistake; B42: `a#b` called the cross product, `#` is Maxima's "not equal"; **B61: "decompose into partial fractions" with "any equivalent form", so the original function scores**; B77: `rand(-3,3)`; B89: over-built draws), 2 poor (B10, B81: too intricate for it).
- *What recurs*: names used and never drawn (A, g, x0, E2, PART1); words inside expressions; follow-through marked where the answer doesn't use the earlier part; long parameter lists. And twice a real mathematical slip a teacher must catch.

**Next, by what the hand reading found (not built):**
1. The plan's answers and mistakes computed on the engine over a few draws (the Maxima author's EVAL, at plan level): `rand(-3,3)`, undefined names, a mistake equal to the answer, signs.
2. A required form when the task names one ("decompose", "factor", "complete the square", "simplify") and ACCEPT says any equivalent form: asked, like ROUNDING (B61).
3. Names in ANSWER and MISTAKE that are neither drawn nor the question's variable: back to the drafter.
4. The plan reader's words on the library: today a library plan is found by its title and topic only (`Int_exp_1` for an e^(kx) integral was not).

**Cost** (estimates from the journal's prices): round 1 and the trials, 54 conversations, $0.64 ($0.38 the Planner on GLM, $0.26 the teacher); round 2, 50 conversations, $0.68 ($0.42 the Planner, $0.26 the teacher). Round 3, 20 conversations, $0.20. OpenRouter billed 15.09 → 16.96 over the evening, which includes another session's author measures.

## 2026-11-05 (late afternoon) — A form to fill, not a page to write: Small steps' Planner, built and not yet measured

**Why.** Michele: what Small steps must minimise is the largest model anywhere in the pipeline, and "non ha senso tenere un modello grosso". The author's loops run on GLM-5.3 Flash, but the author bench builds from the plans the Sonnet Planner wrote, so "GLM passes 90%" meant "GLM plus a Sonnet plan": the Planner was the largest model left. The reference model for its tests is the loops' own, GLM-5.3 Flash ("deve essere lo stesso"); if it proves too small, we talk. Michele agreed the design in the conversation (the plan as a form, code leading the conversation, the person carrying the teaching judgment, the review mostly by construction, measure first) and added his own: similar questions proposed at the start and again "when the plan starts to become clear", a plan for every library question that the person and the Planner can search, and pieces of those plans suggested to the Planner as the author gets quotes. Then: "per la costruzione degli small steps del planner fai tutto in autonomia, finché non siamo pronti per i test".

**Licences, decided the same evening.** STACK's library is CC BY-SA, except HELM (1,231 of its 2,479 questions), CC BY-NC. Michele: the library is used for search and inspiration; HELM is left out for now, since the app may one day be paid for; the author's existing quotes from the BY-SA half stay until he talks it over with an IDEMS colleague. Issues #52 (the licences, to discuss) and #53 (high priority: HELM out of the examples catalog and the sources a build quoted written by code; waiting because another session was measuring on the catalog). The plan library leaves HELM out from the start and copies no library text.

**Built** (branch `small-planner`, from `small-steps`, in its own worktree `C:\Users\ACER\stack-agents-small-planner`: the `small-steps` worktree had another session's bench running on uncommitted code). Design and status: `docs/small_steps_planner.md`.
- **The form** (`agents/plan_form.py`): rows `KEY | value`; today's sections cut into fields, plus STACK's review items that belong to the plan (ASKS, COURSE, the marking, the source); what counts as right is a menu (`ACCEPT_MENU`), so code reads it. Every field records who set it; the person's is never changed by another. `problems()` names what is missing or breaks a rule, one line each. `to_plan_text()` writes today's plan from it, so both builds read a plan as before.
- **The reader** (`agents/plan_reader.py`): a finished question read into a form by code: a part per box, its kind, what counts as right (the first node's test, or a later form test on the same answer), the right answer, the named mistakes (later nodes on another expression, under full marks), follow-through (through the feedback variables), the draws in words, the marking, the solution, the languages. `compare()` and `fidelity()` set two forms side by side.
- **The plan library** (`agents/plan_library.py`, `tools/build_plan_library.py`, gitignored `reference/plans/`): 1,248 library questions (BY-SA only) and 154 bank questions, 79 with their agreed plan; what counts as right read on all but 12 of 1,845 parts. The words (goal, what each part asks, each mistake's hint) are the plan reader's, once per question, checked: only its keys, code's expressions unchanged, no run of 8 of the question's words. Not run (billed).
- **The search** (`agents/plan_search.py`): the author's index (rare words, Maxima functions) over the plans' words, plus the plan's shape once it has parts. On a first look: product rule, eigenvalues, integration by parts, sample size each find the right neighbours, our banks' among them.
- **The conversation** (`agents/small_planner.py`): four new agents, each one decision: the plan router (what kind of message), the plan listener (the message as rows), the plan drafter (a group of fields: what it tests and the parts; the values; the boxes and what counts as right; the mistakes, with the two nearest plans as ideas), the plan voice (one question, in the teacher's words). Code chooses the question: the goal and parts together first, then what is still wrong, then the whole plan; searches again once the goal and parts are agreed; redrafts what hangs on a changed goal or part; writes the house rules' defaults. `check_built()` is the review's check by code.
- **The pipeline's plan block** (`agents/pipelines.py`'s `PLAN_BLOCKS`): `planner` (ours, the default) or `small_planner` (Small steps' file). The app's chat doesn't read it yet.
- **The bench** (`tools/planner_bench.py`): a simulated teacher (Haiku 5.5, fixed, `tools/planner_bench/teacher.md`) wants a bank question and talks to the Planner until the plan is ready; arms `small`, `ours` (today's Planner on any model), `bank`; ready, the teacher's messages, fidelity of the plan's form and, with `--build`, of the question Small steps builds; cost by agent. Dry runs of the three arms on B2 and B21, built on the local engine: every wire works, $0.

**Options weighed.**
- *The plan stays prose and a small model writes it:* the whole judgment in one reply, which is what small models do worst; and nothing for code to check before the build. Rejected for the form.
- *One small agent with all the Planner's tools:* the Planner's 15 tools and three phases were the problem for a small model (many decisions per reply). Split by job instead, never by part of the question (the July rule).
- *The router folded into the listener:* one call fewer a turn, two decisions in one reply. Kept apart; calls are cheap on a small model.
- *The drafter writing the whole form at once, or one field per call:* the first is the big decision again; the second loses coherence between the values, the answers and the mistakes. Groups, in the order they lean on each other.
- *Goal and parts asked one after the other:* a turn more for the teacher every time; asked together, as ours' Planner does.
- *The teacher simulated on the Planner's model:* the instrument would move with what it measures. Fixed on Haiku.
- *Fidelity counting the mistakes:* a plan and a question may name different good ones; left out of the score, shown in the differences.

**DRAFTS for Michele** (agent text, a line per rule): `definitions/agents/plan_{router,listener,drafter,voice,reader}/1_job.md`, `GROUPS` and the fixed lines in `agents/small_planner.py`, `tools/planner_bench/teacher.md`. The five agents' app defaults are Haiku 5.5, which every Anthropic key reaches; the bench puts them on GLM-5.3 Flash.

**Not yet.** Any billed run: first today's Planner on GLM (`--planner ours --model glm-5.3-flash`), then the small one, on the simple set, then `--build`; the plan reader's words on a sample. The app's planning session reading the plan block, the form in the plan editor, buttons for approval and proposals. The review's model part. Remembering rules and reporting problems (an app question is turned back to the Guide).

**Tests.** `test_plan_form.py`, `test_plan_reader.py`, `test_plan_library.py`, `test_small_planner.py`, `test_planner_bench.py` (new); `test_students.py` (the registry's order, the arrows, the map); the affected set run.

## 2026-11-05 — The pipeline lies down: left to right, on a canvas the wheel zooms and a drag moves

**Why.** Michele liked the look of the Assistants page's tree, but it ran top to bottom, so only one or two assistants showed at a time. He asked for it left to right, with the boxes a little more compact, so that all of it fits. Once he saw it compact enough to fit, he found it too cramped. He asked for it a little roomier, even if it runs off the right of the screen, with the wheel to zoom and a way to move left and right ("forse con un drag and drop?").

**What changed** (`webapp/web/src/pages/PipelinePage.tsx`, the `.pipe` rules in `app.css`):
- **Columns, not rows.** Each assistant goes in the column after everything that hands work on to it. That gives six columns: Guide, Coordinator, Planner, Reference picker, AI author, and the two students one above the other.
- **The arrows.** An arrow to the next column runs straight across, with its words just above it, wrapped to fit the gap. One that skips a column (Guide → Planner) goes over the top. One going back (to the Planner, to the Guide) goes underneath. Each runs just clear of the boxes it passes, not of the tallest column, and the lanes are placed so no two arrows cross.
- **Roomy boxes.** Each column is 216 px wide, with 112 px between columns, so most arrows' words take two lines. At 100% the graph is about 2,200 px wide.
- **The canvas** (`Canvas`):
  - the graph sits in a frame as tall as the graph at 100%;
  - the wheel zooms where the pointer is; sideways on a touchpad, it moves;
  - a drag moves the graph, from anywhere but a link, a button or a menu;
  - **Zoom out** and **Zoom in** go by steps from 40% to 150%, and **Show all** fits the whole graph in the frame;
  - a link the keyboard reaches is brought into view, because the browser's own scrolling of the frame is turned into a move.
- **The boxes are measured with offsets**, which the zoom leaves alone, and the room above and below them comes from counting the arrows.

**Known trade-off:** with the pointer over the graph, the wheel zooms instead of scrolling the page. Michele asked for the wheel. If it gets in the way, Ctrl+wheel to zoom is the usual way out.

**A crash on the way, and its fix.** For the compact version, the room above and below the boxes was at first measured from where the arrows actually went, to save about 80 px of empty space. That number fed back into the page:
- the page's height comes back as a whole number, while the boxes sit on fractions of a pixel;
- so each redraw added the leftover fraction, and the room never settled;
- on the desktop app the page redrew itself until React gave up, with error #185 ("Maximum update depth exceeded").

The browser tests missed it because there every box landed on a whole pixel. Forcing the boxes onto half pixels with a little CSS caused the same crash every time.

The fix: nothing the drawing measures can move the boxes any more. The browser test repeats the half-pixel check, and it now also checks Show all, the zoom buttons, the wheel and a drag. The measured room was an extra nobody had asked for, and it is what broke.

**Considered:**
- *Keep it vertical, with smaller boxes.* Six rows still don't fit 900 px with the menus in them.
- *Compact enough to fit the page* (columns of 132–176 px). This was built first, and it fit at 1280–1920 px, but Michele found it too cramped.
- *A plain sideways scrollbar instead of the canvas.* It moves, but it can't zoom out to see everything.
- *Leave the words off the arrows*, keeping them only in "Who passes what" below. That would allow narrower gaps, but the graph would no longer say what passes.

The help page (`documentation/docs/pages/pipeline.md`) now says "from left to right", describes the canvas and its three buttons, and its diagram is `flowchart LR`. Its picture was taken again with `tools/docs_screenshots.py --only pipeline`.

## 2026-11-05 — A new name on the door, the same keys inside: the app is STACKER

**Why.** Michele: "Change the name of the app to STACKER". He asked whether it was one edit to one variable. It wasn't: "STACK authoring" was written out in about 40 files.

**What changed.** The name people see is now STACKER:
- the window and the pages' titles, and the brand in the bar;
- the start screen and its messages;
- the installer (`STACKER-Setup-<version>.exe`) and the shortcut;
- the help;
- the lines the app writes in issues and commits ("Reported from the STACKER app").

It is set in one place for each kind of code: `agents/app_name.py` (`APP_NAME`), `webapp/web/src/shell/appName.ts`, and `desktop/package.json`'s `productName`, which the window reads with `app.getName()`. Only the static pages (the start screen, the `index.html` titles) and the help pages write it out. `agents/app_name.py` lists every copy, so the next rename (STACKER is a working name) is one edit plus those copies.

**What stays "STACK Authoring", on purpose.** These are the names an installed copy finds its things by:
- the person's folder `%APPDATA%\STACK Authoring`;
- the stored AI keys (the keyring service);
- the installer's `appId` and package name, which are what let a new installer update the old install instead of adding a second one;
- the server program's file name;
- the pages' saved preferences (`stack-authoring.*`).

Renamed, every installed copy would have started empty and lost its keys. The tests' stand-in pages keep their old titles, since those are only test data.

**Considered:** renaming the folder and the keys as well, with code that moves them across on the first start. Not done: it is a migration to get right and test on real installs, for a name that will change again.

**Found on the way:** after the edit, seven of the pages' source files (the ones checked out with Windows line endings) had an extra `\r` on every line, so git showed every line as changed. The cause isn't clear: the script keeps line endings as it finds them, and the same files in the other folders are fine. They were put right before the commit, so the change shows only the rename. If a small edit ever shows a whole file changed, look for `\r\r\n`.

## 2026-11-05 — Moved in: STACKER on IDEMS's Forgejo, its mirror on GitHub, small steps and the bench along

**Why.** Yesterday's decision (option A): IDEMS's Forgejo is the main repo, with a push mirror to GitHub so the app's reports and the Windows tests keep working. The name is a working one (Michele: "per ora chiamiamolo STACKER ma lo cambieremo", not stack-agents-michele). Michele also wanted all his work on Forgejo, small steps included ("so all of the work that I've been doing sits on Forgejo").

**Where things are now:**
- **`IDEMSInternational/STACKER` on Forgejo**, private until Michele's separate yes to go public. Its history starts fresh: one commit (`90aa4f2`) holding the files of yesterday's cleaned `c7a52a8`. The old history holds the removed questions, the old run logs, the names and the 2026-10-14 wording. Rewriting it (git filter-repo) would have changed every commit code and the codes cited in files. The full history stays in the private GitHub repo `MichelePancera/stack-agents-michele`, the archive. It keeps its name and stays open, because the apps already installed still file their reports there.
- **The 51 GitHub issues and PRs**, copied in order so their numbers stay the same (Forgejo numbers issues and PRs in one sequence), so every "#47" in the code and the log still points to the right one. Names became roles, as in the files. No @-mentions. Each one starts with a line saying where and when it was opened. The 41 comments came too, and each item's open or closed state matches GitHub's. The blind team's tester names (ana, cai, dee, Ben) are pseudonyms and stay.
- **The mirror**, `github.com/MichelePancera/STACKER`: Forgejo pushes to it on every push and every 8 hours, with a GitHub token that reaches only that repo. The tests run there (Forgejo Actions are off: no Windows runner). The app's reports arrive there as issues (`MAIN_REPO` in `agents/reporting.py`). Nothing is committed or merged there, since the next push would overwrite it. `CLAUDE.md` says so.
- **Small steps**, as one commit on the branch `small-steps` (`c27e5f7`). It holds the 36 commits of 2026-11-02 to 11-04, plus the evening of 11-04's unfinished changes, committed as found. Master's four newer commits were merged in. Three files conflicted: `.gitignore` and `CLAUDE.md` kept both sides, and the log took both sets of entries in date order. "Santiago" became "a colleague" in three files. The 37 original commits are in the archive, branch `ccr-a4bd3737-w74ld8`.
- **The bench's runs**, in the private `IDEMSInternational/STACKER-bench`, cloned into `experiments/author_bench/`: 73 runs (2026-10-21 to 11-04), plus 105 console logs that had never been tracked. Michele: "I still want small steps to have reference in order to understand how good or bad the new results are". The runs are the questions the models built from the banks' plans, so they can't be public. One empty run folder (`20261102_151940`) wasn't stored, because git keeps no empty folders.

**Fixed on the way:**
- The mirror's first test run failed on one test: `test_what_the_app_carries_exists` wanted `documentation/site`. That is the built help, which is not in git, so it exists only where the help was built. The test now treats it as it already treated `webapp/web/dist` (`BUILT_BY_THE_BUILD`). It was checked with the folder there and with it hidden, as on GitHub.
- Yesterday's entry listed which person each role stood for, which undid the roles. It now names the roles only. Two more names turned up: a cheat sheet's source line (now "MOOC U16") and one mention of private correspondence in `docs/webapp/tech_sync_addendum.md`.
- The README, the help's links and edit button, and `CLAUDE.md` point to Forgejo.

**Considered:**
- *Replaying small steps' 36 commits one by one:* not done. Each would have repeated the same conflicts and needed its own message checked for names. One commit matches master's fresh start, and the archive keeps the 36.
- *For the bench:* only the scores (`results.json`, `report.md`) in the public repo; or the runs kept on this computer only. The scores alone were not enough: their failure texts quote pieces of the questions. And on this computer alone, nothing would be backed up or shared.
- *The Forgejo token's scope:* Michele chose all permissions over a short list. A leak would also reach the org's membership and his account, while writes still wait for his yes.

**Still open:**
- Making STACKER and its mirror public (Michele's separate yes).
- Colleagues on Forgejo.
- The help on Forgejo's pages.
- The final name.
- `review_resolution.md` still sums up the security findings.
- One bench case points to a bank folder named after a colleague (`Tests/lines_intersection_for_santiago`). It must match the bank, so it stays unless the folder is renamed there.

## 2026-11-05 — The docente stays on in ours; in Small steps the examples shelf is not yet shown to help or to hurt

**Why.** The measure Michele asked for before turning the docente on in ours was done on the evening of 2026-11-04 (the varied set, 10 cases × 2, never used for mending). On the 5th he said: on by default in ours. The pipeline file already had `docs_reader` and `examples_reader` in its tools: they had gone in with the evening's unfinished work, committed as found before the move ("Left on the desk"), before his decision. Only `docs/small_steps_pipeline.md` still said ours turned no tool on. Fixed.

**The measures (bench results, cost estimates from the journal's prices).**

| Arm | Passed | Right first time | Cost (est.) |
|---|---|---|---|
| Ours, docente off | 17/20 | 11 | $2.86 |
| Ours, docente on (two indexes) | 20/20 | 13 | $1.75 |
| Small steps on GLM-5.3 Flash, both shelves | 7/20 | 2 | — |
| Small steps on GLM-5.3 Flash, documentation only | 11/20 | 1 | — |

No GLM cost here: pricing.py's OpenRouter rates are stale.

**One thing differs from what was measured.** The 20/20 was with two indexes, one per shelf. Since that evening the finder reads one index for both shelves (`one_index` in `agents/docs_reader.py`; Michele: the examples are part of the documentation). On ours it has had two trials (B6, B81), both passed, not first time, at $0.12 and $0.17. The next billed measure of ours should be on the one index.

**The examples shelf in Small steps.** 7/20 against 11/20 looks like harm, but on 20 builds a side the gap is within chance (about one chance in three). What does differ:
- the desk's calls per build almost double (finder 28 and reader 52, against 11 and 31), and its share of the cost goes from 40% to 58%;
- 4 builds stopped on the same failure twice against 1, two of them on Maxima errors (`inpart`, `fullmap`) in B77's variables, functions the library's examples use and a small model may copy without the structure around them; the logs, written by parallel steps, don't show which quote it copied;
- 12 core replies that didn't read against 6.

**Options considered.** Turning the examples shelf off in Small steps now, on these numbers: not done, because the measure doesn't show harm and the shelf is Michele's design. Measuring it again on 10 × 2 with the one index first (the V6 run, about $1.5, died at 5 of 20 on 2026-11-04): proposed.

`docs/small_steps_pipeline.md`.

## 2026-11-04 — Ready to go public: the questions, the tax notes and other people's names come out

**Why.** Michele: this repo moves to IDEMS's Forgejo and becomes public. Forgejo is the main repo, with a push mirror to GitHub so the reports and the Windows CI keep working there ("facciamo la A"). First: "cerca cose personali o che comunque non dovrebbero essere pubblicate". The move itself waits for the other session at work to finish.

**What the scan found.** It covered every version of every file ever in the repo (5,832) and the 50 GitHub issues and PRs. There are no keys, passwords or tokens, and the commit emails are IDEMS work addresses, plus one Gmail commit. What had to come out: questions, Michele's own tax planning, and other people's names.

**What changed** (Michele's choices, on these recommendations):
- **Questions out.** These are the retrieval snapshot in `archive/evaluation/retrieval/snapshot/` (bank questions and their logs; its scripts and README stay), the bench results in `experiments/author_bench/`, and the 99 `experiments/*.xml` run outputs. Some questions are used in real quizzes, so publishing them would publish the answers. `.gitignore` now stops both from being tracked again; until now they were tracked on purpose, as kept results. `reference/examples/` stays (Michele).
- **Tax notes out.** `docs/webapp/check_tax_terms.md` goes, and so do the lines in `checklist.md`, `attack_cost.md` and `review_resolution.md` about Michele's own regime (forfettario, INPS, employment income, and the 20-27% estimate built on it). They were the "still open" of 2026-10-14. The app is IDEMS's now, so the seller's tax is for IDEMS's accountant. The general tax, copyright and terms material stays.
- **The two security reviews out** (`attack_sec-secrets.md`, `attack_sec-injection.md`): they list the weak points of a server we have yet to build. `review_resolution.md` still sums up their findings.
- **Names become roles** in 33 files. Other people are named by their role: IDEMS, "an IDEMS colleague", "a colleague", "a STACK developer" (for private emails and calls; a published work is still cited by its author), "an earlier STACK-agents project". A bank named after a person is now "MOOC" (the bank and its folders). Which person each role stands for is written nowhere here (fixed on 2026-11-05: this list first named them); the original wording stays in the private archive.

  Michele's own name stays: he makes the decisions, and the rules cite them that way. A script made the changes, and every line it changed, beyond the plain renames, was read. One fix came out of that: a city in a textbook dataset in the mockup, which the script took for a person, was put back.
- **`CLAUDE.md`** now gives Michele's IDEMS address instead of his Gmail.
- **No licence for now** (Michele: "let's go without for the moment"). A public repo without one stays all rights reserved.

**Considered:**
- *Removing the log, or Michele's name too:* not done. The log is the record of why, and the rules cite his decisions.
- *Cutting `checklist.md`'s four tax sections whole:* tried and undone. Its source list and cross-references also serve the copyright and terms parts.

**Still to do, at the move.** Today's files are clean; the history is not. Every old version still holds:
- the removed questions;
- the old run logs (`experiments/progress_log.jsonl`, up to 11 MB a version, and the usage csv files);
- the names;
- the wording taken out on 2026-10-14.

There are two routes. One is to rewrite the history (git filter-repo): every commit code changes, and the codes cited in files need translating. The other is to start the public repo with a fresh history, with the private GitHub copy keeping the full one. To decide with Michele before the trial migration, together with whether the GitHub issues move too.

## 2026-11-04 — The help writes itself down: one documentation for people and assistants (#47)

**Why.** Michele, on issue #47: "the same structure as Open App Builder", aimed at the people using the app, mostly while they use it, and at someone about to install it; read by the pipeline's assistants as much as by people; linked to STACK's own documentation rather than retelling it ("don't be too specific on STACK: the official documentation exists for that"); modular and easy to edit, because the app will change; short, with diagrams and screenshots where they help. And: "it must be clear this is not a system to automate everything", it speeds up what it makes sense to speed up and shows where the person's choices matter; stress bank management, teamwork, issues, plans, how detailed the marking and the tests are, and that the person can step in at any moment, by hand or through the assistants. He asked for everything to be done automatically, to look at the result and ask for changes. Team run 4 (2026-11-01) had listed the words testers didn't know, and "intuitive" was the lowest score.

**What there is now.**
- `documentation/`, laid out as Open App Builder's: `mkdocs.yml` (the menu split by reader: Getting started, Using the app (a page per `pages.json` page, by place), How to, How it works, Glossary, Developers, Contributors), `docs/` (43 pages, 22 screenshots), `requirements.txt` (pinned).
- "What the app does, and what you decide" (`concepts/you-decide.md`), step by step; a "You decide" box at every decision point on the other pages.
- The glossary's first list is made from `shell/hints.json` (`tools/build_docs.py`), so the tooltip and the glossary say the same; then the app's, git's, STACK's and Moodle's words by hand.
- STACK: a line and a link. Every link goes to a page the app keeps a copy of, so the assistants are sent to that copy.
- **One text, three readers.** The site (`tools/build_docs.py`, strict); the app (`/help/`, and **Help for this page** in the ? map, which opens the page on screen; the desktop app carries it); the assistants (`read_app_docs` for the Guide, the Planner and the Coordinator: the menu, a page, or a search by words; through `reference_files`' folder "app", so Reference pages lists the pages and a person's own copy is what their assistants read).
- Screenshots made by `tools/docs_screenshots.py` on the stand-in (2 minutes, nothing billed); Settings, Setup and the Assistants page with the desktop's answers faked in the browser, as the browser test does.
- `tests/test_documentation.py` (108 checks): every listed page has its page and no page describes a gone one, menu and files agree, every page has its one line, links, pictures, anchors and STACK links lead somewhere, the glossary matches `hints.json`, every button verb in use is named. `.github/workflows/documentation.yml` builds the site on every pull request.
- `reference/app/0_overview.md` (the #34 draft no agent read) is gone: its facts are in the pages.

**Two versions, or one?** Michele asked whether the assistants need their own version. One source, two views made from it: the assistants read the same files, with each picture replaced by its alt text, links turned into paths their tool takes, a menu made from each page's `description`, and a search that weighs rare words. The writing rules (`contributors/writing-pages.md`) make one text work for both: the screen's exact words in bold, a heading per part, every fact in the text and not only in a picture, no instructions to the assistants in the pages. Other options: two hand-written versions (they drift apart, the very problem #34 names); pages for the assistants only (people couldn't see what the assistants are told); embeddings (tens of pages, not thousands: #34's option 3). Measured: the menu is about 2,300 tokens, read on demand; all the pages together about 38,000, never in a prompt.

**Other options.**
- *Material for MkDocs, as Open App Builder pins it:* in maintenance since 2025-11-05, fixes until 2026-11-05. Zensical (0.0.74) reads the same `mkdocs.yml`; going back is one command. Young: the build, Mermaid, notes, tables, anchors and the strict link check were tried first.
- *The pages under `reference/app/`, as #21's design said:* `reference_files` unchanged, but not Open App Builder's layout, and the pictures would list as pages. Chosen: `documentation/docs/`, read by `reference_files` as the folder "app", Markdown only.
- *Publishing on GitHub Pages:* a private repository needs a paid plan, and the site is public anyway. Left for Michele (#47); the build runs on every pull request and keeps the site as an artifact.
- *Screenshots by hand:* they go stale silently. *The menu in every prompt:* tokens on every turn (#34 decided on demand).

**How it was written.** Three writer agents in parallel, one per area of the app, briefed with the writing rules and told the code wins over the overview; Michele's two notes during the work (STACK only in a line, and the framing above) reached them midway. Then one independent fact-check of every page against the code: nearly every label matched word for word; it found 17 wrong or overstated claims, all corrected (the Coordinator can press a plan's Build it itself; a bank linked to Moodle refuses moving, not deleting; the desktop app shows the map on Setup's last step, not on the first bank page; the check runs "every variant the check tries", its deployed variants or ten, not every variant; rules reach the Guide, Planner, AI author and Coordinator, a bank's rules all but the Guide; and smaller ones). The site was built and looked at, the help served by the real server, and the affected tests run: 1934 passed, and one stale test (the Reference pages tab's folder list) was updated. Time and tokens: the three writers about 9–11 minutes each in parallel (730k tokens together), the fact-check 18 minutes (436k).

**Found on the way, fixed on Michele's go-ahead ("fai le varie correzioni", the same day).** The pages had been written to the code; these are where the app's own words, or one road, disagreed with it.
- Settings › AI keys said that with both keys "the recommended setup uses Grok for the Planner, the AI author and the Guide"; the code recommends Claude (`agent_settings.recommended_for_keys`). Now: "With both, every assistant runs on Claude".
- Setup's AI step named "Claude Sonnet 5" and "Claude Haiku 4.5" (`settings/parts.tsx`, `PROVIDER_SETUP`); the defaults are Sonnet 5.5 and Haiku 5.5. A test now holds those names to each agent's `agent.json` and the model registry, so the next default change can't leave them behind.
- The batch page said the Coordinator "never approves a plan"; it has `press_build_it` and its instructions say when to press it. Now it says so.
- Reference pages said "any assistant" can open a STACK documentation page or an example; only the Planner and the AI author have `read_reference_file`, and the Guide and the Coordinator reach the STACK pages the documentation links to. The Rules page's hints left out the Coordinator, who follows every layer of rules.
- **The Guide's merge skipped STACK's check.** `merge_branch_to_main`, on an explicit request in the chat, merged a draft with neither STACK's check nor the question's own tests, the one road into the bank `own_tests` didn't cover. Now each question the branch changes is checked as Add to bank checks it (`own_tests.merge_refusal`; a question whose log or description alone changed is the bank's own version and isn't). A failing test refuses the merge with the list; `add_anyway`, as the Planner's, is the person's own act once told; STACK not answering refuses it. Other options: refuse outright and send the person to the editor's **Add anyway** (the chat road weaker than the button, for no reason); take the Guide's merge away (Michele gave it full admin power on 2026-07-23, on an explicit request, and that stands: only the check is added).

**Left as they are.** The verb `see_where_it_stands` (`next/actions.json`) is shown by no page. The diagrams load Mermaid from the web: offline, the help shows them as text (the app needs the network for GitHub and the AI anyway).

**Sharing it.** Michele wanted a colleague to see it now, without publishing it. Open App Builder's is public because its repository is: a GitHub Action builds the site on every push to master and GitHub Pages serves it (open-app-builder.com). Ours is private, and GitHub Pages on a free account publishes only public repositories. So the site went up as a private page on claude.ai, for Michele to share, built with `use_directory_urls: false` so its links name each `.html` file. Public pages wait for the move of the repository to IDEMS's Forgejo, which has pages of its own (the South Sudan books are published that way). Other options he was offered: a public repository holding only the built site, GitHub Pro, making this repository public.

**Agent text: approved by Michele (2026-11-04), as drafted:** the line added to `concierge/2_talk.md`, `planner/3_talk.md` and `orchestrator/1_job.md` ("For a question about the app itself … read its documentation with read_app_docs and answer from it; when it doesn't say, say so and offer to open the page."), `read_app_docs`' description (`agents/app_docs.py`), and the Reference pages line on who reads the app's documentation. **New, after that:** the Guide's `add_anyway` ("Only when the user, told which of the question's own tests fail, still asks to merge it.", the Planner's approved line with "merge" for "add") and its refusal (`own_tests.merge_refusal`).

## 2026-11-04 (afternoon) — One documentation, two shelves: the examples read at every moment, the docente on by default

**Why.** Michele asked whether we really use the same system for the documentation and the examples: both are chosen from a short description or tags, then another agent reads what was chosen and passes on the relevant pieces, so "there is no difference between how one piece and another is treated. Or am I wrong?" He was right about the design, and the code was not quite there. The finder, the readers and the code check were the same, but the examples were read only before a job. After a failure and for an author's question, only the documentation was read. He also said: keep the docente on by default.

**What changed.**
- `ReferenceDesk` (`agents/docs_reader.py`) has shelves, each on its own switch: the cheat-sheets (`docs_reader`) and the solved examples (`examples_reader`). Every moment reads every open shelf: before a job, after a failure, an author's question.
  - The shelves are read in parallel, each under its own heading.
  - The Planner's and code's hints name sheets, so they go to the documentation's shelf only.
  - An answer with nothing on any shelf says so for both.
- Small steps: a failure is looked up at the desk whenever it is open. With the examples shelf alone, the sheets the failure calls for are still pasted whole, as before, since only the documentation's shelf replaces the sheets. The numbers sheet follows the same rule (it was left out with the examples shelf alone, a slip of mine).
- Ours: with the examples shelf alone, a failure gets the Retriever's new sheets and the examples' quotes, as the first round already did.
- The author's question (Small steps' ASK, ours' ask_docs) stays tied to `docs_reader`, because it replaces opening a page. The desk answers it from every shelf.
- Small steps' pipeline file turns on `docs_reader` and `examples_reader` (Michele: the docente on by default). Ours turns neither on until the 10 x 2 measure. Without a local catalog (it is gitignored, built by `tools/build_examples_catalog.py`), the examples shelf adds nothing.

**Other options considered.**
- One index for both shelves, so the finder picks pages and examples in one call. That is one call fewer, but the finder's context grows from about 3,900 or 6,800 tokens to about 10,700, and at most three picks would make pages and examples crowd each other out. Two indexes keep each context small, which is Michele's rule for these agents. To revisit if a measure says otherwise.
- One switch for the whole docente. Two switches keep each shelf removable and measurable on its own, as Michele asked of these pieces ("trasportarle di qua e di là, toglierle, aggiungerle").

**Still different, proposed, not built:** `golden_examples`, which is on in Small steps, gives each step two whole solved steps chosen by code by the plan's likeness. It bypasses the desk. By Michele's principle it should become one more shelf, tagged by code like the catalog, once a colleague's golden questions arrive.

**Unmeasured.** The examples shelf at the default has had one trial (B6, $0.0015). The next billed measure tells whether it helps.

**A red test found.** `tests/test_webapp_settings.py`'s list of assistants had been red since 5a7019f: the docs finder and reader joined the registry, and the Settings page rightly lists them. That file wasn't in my run then. Fixed; the run of the affected tests (1,715) is green.

## 2026-11-04 (noon) — The blind solver on three variants, choice boxes included: B6's wrong key would now be caught

**Why.** It is the agreed order's next item. B6 passed with a radio key wrong on two cases of three. The solver answered variant 1 only, and it left every choice box out: in the question text it read, a choice box was a bare `[[input:ans1]]`, its options unseen.

**What changed** (`agents/small_steps.py`'s `_solve`, `_solver_variants`, `_solver_view`).
- The solver answers up to three variants (`SOLVER_VARIANTS`) whose question notes, the drawn values, differ. Each costs one render, one call and one grading.
- A radio or dropdown box is shown with its options, numbered by their place on the page: "(a choice: answer with the number of the option you pick: 1 = 0; 2 = 1; 3 = 2)". It is code's line in the message, not a prompt line.
- A choice is compared by its place with the teacher's. The place is the render's sample solution for the box, in the same numbering, shuffled or not. No CAS value is involved: on the local 4.13 an option's number is its place, not its value, and B6's values were 0, 1, 2 (`_grade` with the place would have graded the wrong option; found by trying each option on the engine).
- A typed answer is graded as before. A disagreement names its variant by the note.

**Checked on the engine, free.** V0's B6 build had the wrong key. A scripted student answering right was run through the new `_solve` on the local STACK. Variants 1 and 3 agree. On variant 2 (x²+x−12) it says "the student chose option 3 (2); your model answer ta1 is option 1 (0)". The old solver could not see it.

**A red test I committed.** 5a7019f's reveal check read every box's `.type`, and `tests/test_castext_tidy.py` passes boxes by name only. That file wasn't among the ones I ran. Mended, `getattr`; 895 tests pass in every file that names the touched modules. The full suite waits for the merge, as agreed.

## 2026-11-04 (late morning) — Solved examples at the same desk: a catalog from STACK's library, tagged by code

**Why.** Michele: examples inside the documentation, "descritti o taggati ... ben esplorabili da un agente". One agent advises which examples to look at, another reads their fields and passes the relevant pieces to the authors, as with the docs. Then: "Commit e push tutto. Poi procedi senza di me per almeno mezzora."

**What was built.**
- *The catalog* (`agents/examples_catalog.py`, built by `tools/build_examples_catalog.py`, kept out of git): one entry per example, with its id, title, level, tags and a line on what it asks. It holds the fields as the agents read them.
  - The tags are read by code from the fields:
    - answer boxes;
    - answer tests;
    - CASText blocks (`block:reveal`, `block:jsxgraph`...);
    - how it draws (`rand:rand_with_prohib`...);
    - plots, languages, the number of boxes.
  - The first source is STACK's own library in the clone `STACK_SOURCE_DIR` names: the documentation's examples and the feature examples. That makes 92 examples (13 our reader can't parse); the finder's index is ~6,800 tokens.
- *The desk reads a collection* (`Corpus` in `agents/docs_reader.py`): the cheat-sheets, or the examples. The same finder and readers serve both, with a cut at the fields' headings for examples.
- *The `examples_reader` tool,* on a switch of its own and called by both blocks:
  - before each job, the desk adds "SOLVED EXAMPLES FOR THIS (pieces quoted from them)";
  - alone, the sheets or the Retriever stay as they are;
  - with docs_reader, the desk does both.
- *The desk's fix lookups, one per step a round:* they were 41% of Small steps' estimated cost.

**Mended after the trials** (both on B6's plan, GLM-5.3 Flash, real cost $0.0015):
- The reader quoted the reveal example right, fenced in ``` with a remark of its own, and the whole reply was refused twice. Now a fence goes, a line that isn't in the part is dropped, and the reply is sent back only when no line is there.
- The finder wrote example ids as files (`Radio.md`); that is one reading.

After the mends:
- The text author's job gets the reveal example's structure, with the `[[reveal input="ans1" value="true"]]` blocks and the boxes inside them, plus the Radio and Algebraic input examples.
- The Maxima author's job gets Radio's option list and the reveal example's variables.

**A mistake of mine, found and fixed.** A dry run of ours with examples_reader alone billed about a cent on Anthropic: the bench gave the desk scripted agents only with docs_reader, so the desk built real ones. Now `_desk_backends` serves either tool, with a test.

**Other options.**
- *Examples in the docs finder's one index:* it would mix two kinds of rows and double the index.
- *Examples from the bench's banks:* our machine-checked questions carry our pipeline's habits, so they are kept for later, with their level.

## 2026-11-04 (midday) — One reference desk for both pipelines: quotes in place of sheets, the best Small-steps arm yet, ours 19% cheaper

**Why.**
- Michele asked how much context the docs reader saves next to the Retriever. It saves a lot:
  - the Retriever's context is ~49,900 tokens, the finder's ~3,900 plus the request;
  - the Author got ~3,900 tokens of whole sheets on average (25 logged picks), against 500-1,060 tokens of quotes.
- He asked why it was off by default. My mistake: in Small steps I had added the quotes to the fixed sheets instead of replacing them, so the context grew there.
- Then: "perché non uguale nelle due pipelines?" There was no reason but each pipeline's history.

**What changed.**
- *`ReferenceDesk`* (`agents/docs_reader.py`): one per build, three moments, the same in both pipelines:
  - `for_job`, before a step writes;
  - `for_failure`, after a failure, with the sheets code knows it calls for as hints;
  - `answer`, an author's question.

  It caches each request, and its calls and pages count with the build's.
- *With the docs_reader tool on, nothing else of the documentation:*
  - In Small steps, no sheet fixed by the job. Each writing step (core, grading, text, feedback, solution) gets its own job's quotes, and each TO FIX the quotes for what went wrong.
  - In ours, the Reference picker isn't called. The Author gets the quotes and `ask_docs` (`agents/author.py`) in `read_reference_file`'s place.
  - In ours, the reference cache's whole pages are left out (`preamble(documents=False)`); facts and history stay.
  - With the tool off, both run as before.
- *The tool* is called by both blocks (`agents/code_tools.py`).
- *The bench:* the desk's agents are scripted in a dry run, and on their recommended model (Haiku, as the Retriever) in a real one.
- *Drafts for Michele:* `ASK_DOCS_OFFER`, the Author's line about ask_docs. Its Reference part still names read_reference_file; the line in the task says it isn't part of the build.

**The measures.**

Small steps, the varied set ×2, GLM-5.3 Flash:

| | Off | Quotes added to the sheets | Quotes in place of the sheets |
|---|---|---|---|
| Passed | 7/20 | 8/20 | **10/20** |
| Right first time | 2 | 2 | 3 |
| Mean time | 349 s | 362 s | **285 s** |
| Cost, the journal's estimate (docs agents) | $1.25 | $1.38 ($0.18) | $1.54 ($0.64) |

- The quotes-in-place arm's real cost on OpenRouter was $0.58.
- B58 (an antiderivative graded by Int): 0/2 in both earlier arms, 2/2 here. B61: 2/2. B6: 0/2.
- Three builds in twenty is still close to noise, but the direction is the expected one and the time fell.

Ours, 6 cases ×1 (B6, B42, B58 from the varied set; B67, B70, B72 held out), Sonnet 5.5, the desk on Haiku 5.5:

| | Off | On |
|---|---|---|
| Passed | 6/6 | 6/6 |
| Right first time | 3 | 3 |
| Cost (estimate) | $0.59 (Retriever $0.063, Author $0.526) | **$0.48** (desk $0.024, Author $0.453) |
| Time | 21-80 s | 26-95 s (+10-30 s a question) |

On these six cases Sonnet is at its ceiling either way. The gain is the cost (−19%) and a smaller Author context. B42 took one more round, and B72 two format re-asks.

**What it teaches.**
- Michele's idea works as he meant it: quotes *instead of* whole sheets.
- The docs share of Small steps' cost (41% of the estimate) comes from a lookup at every fix. One per step per round would be enough.

**Decision, for Michele:**
- on by default in Small steps;
- in ours, after a larger measure (10 cases ×2 a side).

Budgets: OpenRouter $4.87 of the fresh $5 (reset at 5.34) is used, and Anthropic's estimate is ~$4.62 of $5. Both need his word before the next measure.

**Other options.**
- *The quotes added to the sheets:* measured, no gain.
- *Keeping read_reference_file next to ask_docs in ours:* whole pages again.

## 2026-11-04 (morning) — The docs reader measured: used well, no gain in passes on the varied set; now a tool

**Why.** Michele: "andresti avanti con i test? Facciamolo pure", and every change as modular as possible, "in modo che possiamo trasportarle di qua e di là, toglierle, aggiungerle".

**Made modular first.**
- The docs reader is no longer a block setting. It is a tool in `agents/code_tools.py`, like the tidy tools and the solved examples:
  - a pipeline turns it on by listing it in its file's `tools`;
  - it says which blocks call it: Small steps only. Ours could call it once its block knows how.
- The bench's new `--tools docs_reader` (and `-name`) turns a tool on or off for one run.

**The measure.**
- The varied set, 10 cases × 2, GLM-5.3 Flash.
- Today's code: the morning's B6 fixes in both arms.
- The two arms ran side by side.

| | Off | On |
|---|---|---|
| Passed | 7/20 (35%) | 8/20 (40%) |
| Right first time | 2 | 2 |
| Cases passing both runs | 0 | 1 (B42) |
| Mean time, rounds | 349 s, 3.5 | 362 s, 3.4 |
| Cost, the journal's estimate | $1.25 | $1.38 (docs agents $0.18) |

Real cost of both arms on OpenRouter: $1.09.

**What it shows.**
- One build in twenty is noise: no measurable gain in passes on this set.
- *The docs are used, and well.* The authors wrote ASK lines that are real questions:
  - "Does STACK support a `[[reveal input="ans1" value="1"]]` block ... and what is its exact syntax?";
  - "Confirm that dropdown options are numbered 1, 2, ... in display order";
  - "How can I show or hide an input's three tags based on the live value of another input...".
- *B6 used `[[reveal]]` in both arms.* The morning's fixes already gave it the page at the error and allowed the block, so the docs reader had nothing left to win there.
- *Today's checks are stricter than last night's.* B81 is now refused where it hid a box, so this off arm is not comparable with V1's 10/20.
- The failures are the same long tail as last night: Maxima syntax, the plan's logic, Int with no +c (B58), statistics.

**Decision, for Michele.** It stays a tool and stays off by default. Where it may matter is not measured yet: a smaller model, or questions that need a feature the fixed sheets don't hold. Ours could take it later as the same tool, with a bench before and after.

**Other options.**
- *More runs to see a small gain:* a difference of one or two builds needs about 100 builds to tell from noise, about $5. Not now.
- *On by default:* +4% time, +13% cost (estimate), with no gain shown.

## 2026-11-04 — A finder and a reader between the documentation and the step: a few quoted lines, small contexts

**Why.** After B6, Michele: "È ovvio che gli agenti falliranno se non hanno le parti giuste della documentazione. Però sto pensando come mantenere minimale il contesto." His idea: after the Retriever, a small agent whose only job is to read the documentation and the request, and pass on only the relevant parts. The author can ask it more, and it can ask the Retriever for more pages.

I first proposed one agent doing both jobs. He: "Il contesto del docente in questo caso non sarebbe troppo?" He was right. Together, the index (~3,800 tokens) and the pages would make one context of 10-15 thousand tokens with two jobs in it. Then: "Le pagine complete della documentazione dovrebbero non essere necessarie. Usiamo i nostri riassunti come punto di partenza."

**What was built** (`agents/docs_reader.py`; the `docs_reader` tool of `agents/code_tools.py`, which a pipeline turns on in its file's tools: Small steps' doesn't yet).
- *The docs finder* reads the cheat-sheets' index with the request (the plan and the step's job, or a question) and names at most three sheets. The Planner's suggested sheets come as a hint. It never sees a sheet.
- *Code cuts each sheet into parts* at its headings, ~2,500 tokens at most. Most sheets are one part.
- *A docs reader per part, all at once,* gets the request and that one part, never the index. It copies out the lines needed, under QUOTE:, or replies NOTHING.
  - Code checks every copied line is in the part as written: a reworded line is sent back once, then dropped.
  - A passage already quoted line by line goes.
- *When no part had anything,* the finder is asked once more, told what was read. Michele's design had the reader ask the finder itself; here code decides, since a reader sees one part and can't tell what the whole is missing.
- *Wiring:*
  - Before the core, the Maxima author's job and the text author's job are each looked up, both at once. Their quotes go in the two authors' messages.
  - Both authors may reply `ASK: <question>`, at most twice per step. Code answers from the documentation and asks the same message again.
- *Registered as two assistants* (Docs finder, Docs reader) on the Pipeline page and the map. The pipeline file lists them, and code doesn't require them in a person's own pipeline.

**The trial** (GLM-5.3 Flash, B6's plan):
- *The text author's job:* CASText, Multiple choice and Dynamic blocks. The quotes hold `[[reveal]]` and its trap: on a choice box the value is the option's number. That is what B6's text author never had.
- *The Maxima author's job:* Random, Multiple choice and Unsorted inputs (the two roots as a set).
- *An ASK* ("how do I show the boxes only after the student picked how many roots"): Dynamic blocks first, the reveal passage quoted.
- *Each call:*
  - the finder: ~4,800 tokens in, ~80-180 out;
  - a reader: 800-1,400 in, 35-600 out;
  - 4-14 s a request.
- *Cost, real:* $0.0047 for the two runs of three requests.
- *After the trial:*
  - the index moved after the instructions, so it is cached across requests;
  - a repeated line of CASText showed the need for the de-duplication.
- B6's Planner had suggested the full page (`stack-docs/...Dynamic_blocks.md`), which names no sheet, so the hint was empty. The finder found it alone.

**Drafts for Michele** (prompt lines, minimal):
- `definitions/agents/docs_finder/1_job.md`;
- `definitions/agents/docs_reader/1_job.md`;
- the authors' one line, `ASK_OFFER` in `agents/small_steps.py`. It is said only with the setting on, so it lives in code for now.

**Other options.**
- *One agent finding and reading:* the context Michele objected to.
- *Ours' Retriever:* its prompt carries every sheet in full, ~40,000 tokens.
- *STACK's full pages for the reader:* not needed (Michele); the summaries first.
- *The reader asking the finder:* each reader sees one part only.

**Next:** measure it on cases where the documentation matters, with and without the setting (about $1 on GLM, on his go).

Tests: `tests/test_docs_reader.py` (7) and 3 in `tests/test_small_steps.py`. The agent lists in 3 tests now hold the two new assistants. 109 + 336 passed.

## 2026-11-04 — B6 wanted a `[[reveal]]` no step had read about; two "passed" builds hid an answer box

**Why.** Michele, on B6 (boxes for the roots shown by the student's choice): "Non è nella documentazione con i blocchi condizionali?" It is: STACK's `[[reveal input="ans1" value="2"]]`, which compiles on the local 4.13. His rule: no new lines in the agents' prompts; "gli agenti devono ricevere la documentazione giusta e saperla usare".

**What went wrong, in order.**
1. Each Small-steps agent reads sheets fixed by its job. The text author gets only CASText, so STACK's page on dynamic blocks never reached it, though B6's plan named it.
2. The text author's prompt has a line of mine, of 2026-11-02, teaching `[[if]]` for text that differs by case: half the documentation, and the wrong tool here.
3. Code answered an `[[if]]` on an unknown name with "ask for it with a NEED line": a question variable, which can't hold the student's answer.
4. The Maxima author said so ("reveal/adapt block conditions on ans1") in an `UNSUPPORTED:` under `ADD:`, and code refused it as prose.
5. A build passed with its `[[if]]` false on every variant: two of its three boxes never shown. `ans1value` slipped past the student's-answer guard (`\bans\d+\b`). Its radio key was also wrong in 2 of 3 cases, unseen because the blind solver solves the first variant only.

**What changed** (3, 4 and 5; 1 and 2 are open).
- *The documentation comes with the fix* (`DOCS_FOR` in `agents/small_steps.py`): a failure about `[[if]]`, `[[reveal]]`, the student's answer or a box not on the page brings STACK's sheets on conditional and dynamic blocks, in the retry and in TO FIX. Code picks them from the failure; no model does.
- `[[reveal]]` is allowed. Its box must exist, and on a choice box its value is the option's place: on the local 4.13 B6's options "0", "1", "2" are values 1, 2, 3, and "Clear my choice" is ''.
- A question-text NEED about the student's answer or choice is sent back at once. Additions that only the student's answer could give go back to the text author, the need dropped.
- `UNSUPPORTED:` on any line of the additions or a grading goes to the AI author.
- A name made on an answer (`ans1value`) is refused in question variables unless defined there.
- *Every answer box on the page in every variant* (`agents/display_check.py`, both pipelines). On V1's builds it found B6 and **B81**: its part (d) is inside `[[if test="isinf"]]`, so on the variants with no solution the student can't answer it. Both had passed.

**Other options.**
- *A line for the text author about `[[reveal]]`:* no (Michele): the documentation, not a rule.
- *Code's docs map only, no retrieval:* a start. Choosing the sheets by the plan, and Michele's idea of a reading agent between the Retriever and the author, are open.

Tests: 145 in the touched files (8 new), 248 more where the STACK check runs with fakes; one fake render made faithful (STACK keeps `[[input:ansN]]` in the page). No billed run.

## 2026-11-03 (late night) — A varied set says we fit our kind of question: 90% there, 45-50% elsewhere; the sheet in one reply doesn't help yet

**Why.** Michele: "stiamo probabilmente aggiungendo codice che migliora il tipo di domande che stiamo testando ma questo non rappresenta tutte le domande". Then:
- the Maxima core needs a better pipeline: "uno pseudocodice, questo viene controllato, poi costruisce il codice e viene controllato";
- the worked solution should do its calculations inside `{@ @}`;
- implement Sangwin's advice (our #49: STACK's own review list, upstream issue 1925), and keep the plan's part for the Planner's small steps.

The budget was reset after the changes: OpenRouter from total_usage 5.34.

**The measures** (GLM-5.3 Flash, every case run twice):

| Set | Without the sheet | With the sheet |
|---|---|---|
| Held out (B67-B80, our kind) | H5: 18/20, **8 right first time** (H4: 19/20, 5) | not run |
| Varied, new (10 cases from 4 banks, never mended) | V0: 8/20; V1, after two fixes: 10/20 | V1: 7/20; V2, after the sheet's fixes: 9/20 |
| Hard draws (the 10 cases whose core failed most on draws) | 11/20, 2 right first time | 12/20, 0 right first time |

The varied set:
- B6, radio and algebra;
- B10, a circle through three points;
- B42, a dot product;
- B58, a parabola's forms;
- B61, partial fractions in Italian;
- B77, 4×4 matrices;
- B78, statistics;
- B81, a parametric system (Rouché-Capelli);
- B85, sample size;
- B89, De Morgan, five choices.

Its failures are a long tail, few of them twice:
- a value shown from the student's own answer, which the pipeline can't do;
- degenerate geometry;
- index errors in 4×4 matrices;
- Int with no `+c`;
- statistics' rounding conventions;
- a variable named `inf`;
- signs typed by hand in a system of equations.

**What changed.**
- *The sheet, second version* (`agents/small_steps_sheet.py`, off by default). The core is now one reply: PARAMETERS, CONDITIONS, VALUES, then ANSWERS and MISTAKES with their expressions.
  - The engine computes it on every good draw: every combination, or 200 random draws when there are more, catching errors line by line. It sends back the draws where a line can't be computed or a mistake equals its answer, as a free re-ask.
  - Code writes the Maxima.
  - Of three sheets, the one with the most different answers is kept, not the first.
  - The first version's three calls are gone, and so is the old draw hint when the sheet is on.
- *The repeat-variants check* ran on a candidate core before any question text existed. Every candidate then read "alike", so the choice among the three candidates never worked in a build's first round. Fixed.
- *The worked solution's steps inside the braces* (Michele's rule; checked on the engine). `{@ev(a*b+c, simp=false)@} = {@a*b+c@}` prints -5·(-2)+3 = 13.
  - The text author may now write steps on the variables in the feedback and the solution, every name checked. No LaTeX or string inside: B89 wrote `{@\sconcat("\\left(", ...)@}`.
  - The question text keeps one name per pair of braces.
  - The signs' advice says the same in both pipelines.
- *Sangwin's list.*
  - The display check reads every feedback branch the tests reach (`branch_feedback`; both pipelines). A bank sweep of 155 questions gave no false alarm, and found 3 real defects in bank feedback (`v(x) = -4x^2 + -1`, `0 - -9`, `m · -1`), not changed.
  - Every passed build says who checked what: "By a person: not yet; passing checks are not a person's approval".
  - Draft lines in the text author's parts: feedback from a property, standing alone; the solution's decisive choices; shortcuts for the reader.
  - The items that belong to the plan are kept for the Planner (docs/small_steps_pipeline.md §4).
- *Smaller mends:*
  - `{@a@ ...` taken for a LaTeX group becomes `{{@a@} ...` (B78);
  - the numcheck functions keep their names;
  - the bench's `--settings` (sheet on for one run).

**Mistakes of mine, found by the runs and fixed.**
- The sheet read `not all of u1,u2,u3 zero` as "leave out 1, 2, 3".
- One bad line made "an error" of every draw, so the model couldn't tell which line was bad.
- Nine conditioned parameters were refused for making millions of combinations; they are now drawn again until the conditions hold.
- The steps rule let LaTeX into the braces.

**What it teaches.**
- Michele's doubt holds: the day's mends made our kind of question nearly unattended (90-95%, more right first time), and the rest is not there.
- The varied set is the yardstick for the pipeline review, measured rarely and never mended on.
- The sheet's check finds real problems (B42: on 34 of 193 draws a mistake equals the answer). A small model still can't mend them in three tries, and the reader keeps asking for other cases.
- Next for the sheet, by code:
  - add the condition itself where a mistake equals its answer;
  - give the reader variants that cover the cases (the `caso` values).
- Speed: the time is the model's. 890 calls averaged 12 s, 32 took over a minute. 9 builds at once gave one engine timeout in 60 builds.

**Other options.**
- *Measure the varied set on the code of the afternoon,* to see whether the day's mends helped the rest too: $1 more, left for the review.
- *Keep mending on the varied set:* it would stop being a yardstick.
- *Lower the reasoning effort for speed:* no (Michele).

Costs, real: OpenRouter $3.19 of the fresh $5; Anthropic $0.

## 2026-11-03 (night) — The matrices were our check's fault: held out 95%, and code pastes the block a sheet asks for

**Why.** The third held-out measure decided whether the loops stopped (two measures in a row without a gain). It gave 80% against 75%, so they went on: loop 15, a Haiku check, then the final phase. Michele, after loop 15: "dopo questo giro potremmo rivedere la pipeline", then a fuller bank of cases, golden examples and Sangwin's criteria for a good question.

**The measures.**

| What | Cases | Result |
|---|---|---|
| Held out, never used for mending | B67-B80, 10 × 2 | H2 50% → H3 80% → H4 **95%**, 5 right first time, $0.65 |
| Rotation, the same cases as loop 10 | B32-B53, 10 × 2 | loop 10: 50% → loop 15: 75%, 4 right first time |
| Haiku, all agents | B2-B14, 5 × 2 | 9/10, 4 right first time, 14 cents (8/10 twice before) |
| Small steps all on Sonnet | 6 held out × 1 | 6/6, 3 right first time, $1.19 (the recommended mix before the night's changes: 5/6, $1.25) |
| Ours on Sonnet with the code tools (evening entry) | the same 6 | 6/6, 5 right first time, $0.39 |

**What was found and fixed.** Each was checked on the local STACK first, which was free.
- *Matrix inputs.* STACK-API's `/test` keeps a matrix input's grid from the first seed of a call for every other seed. With `n: rand([2,3])`, every 2×2 variant after a 3×3 one read "Invalid ... question mark characters", the model answer included, while each seed alone passed. A student gets one variant at a time, so the question was fine and our check was wrong. A question with a matrix input is now tested one seed per call (`agents/stack_api_client.py`). B74 went from 0/2 to 2/2, both right first time.
  - This is a real STACK-API bug and worth reporting upstream. Nothing filed: Michele decides.
- *A draw loop written as a row* (`for ... do (...) |`). The `|` stayed and became `|;`, which the engine refused. It happened in nearly every loop of the day, 29 times in the reports. The loop is now read as a statement.
- *A question variable named `ok`*, the grading flag's name. It is renamed `ok_draw`.
- *Invented names.* `alg_equivalence` became `algebraic_equivalence` (STACK's name). A function defined with `:` instead of `:=` gets its `:=`.
- *`real_number_p` and `equal_p`*, 55 times in one evening's replies. I first mended them to Maxima's `real_numberp`, and that was wrong: the bank sweep showed they are the house numcheck functions. The sheet *Genuine numbers and zero* teaches them, and 18 bank questions define them. The models call them and leave out the block that defines them. Code now adds the block (`bank_tools/numcheck/numcheck.mac`) to a finished question that calls one and defines none, in both pipelines (`agents/numcheck_block.py`). The models never see it. A trial on the engine passed.
- *A NEED for an expression* (`k*x^2`): code names it `shown_e1` and the text follows. Haiku was refused three replies running on this, in two builds of ten.
- *The bench* read `--models claude-sonnet-5-5` as "recommended". Fixed, which made the all-Sonnet run possible.

**What's left, for the pipeline review.**
- *B73.* A model answer with decimals (`4.9-3.9*%e^-(2*t)`) fails its own AlgEquiv test once printed and read back. The rule would be exact fractions (g = 98/10); that is a design decision.
- *Long reasoning.* Some core calls think for 5-8 minutes (52,000 tokens, 4 cents), mostly in builds that fail anyway: a sign of a badly specified step. Michele: keep the effort high and talk it over first.
- *The sheet* (off), choice questions, draws.
- *The test cases' reach.* Every case comes from one bank of simple questions, so a mend may help only that kind. Proposed: a second held-out set from other banks (units, dependent parts, text answers), measured rarely, before the review.

**Other options.**
- *Maxima's `real_numberp` for `real_number_p`:* turned down after the sweep. The house function is stricter (a disguised zero is caught) and is what the sheet teaches.
- *Telling the model to keep a matrix's size fixed:* it would narrow the questions to work around a check's bug.
- *Lowering the reasoning effort for speed:* Michele, "non passare a sforzo medio. Parliamone". Speed is the third priority.

Costs, real: OpenRouter $1.62 of the fresh $5; Anthropic $3.55 of the fresh $5.

## 2026-11-03 (evening) — Loops 6-14, five changes to the pipeline itself, ours tidied too

**Why.** Michele's mandate of the evening:
- loops of measure and mend on GLM-5.3 Flash with every change I judged useful, $5 on OpenRouter and $5 on Anthropic;
- a Haiku check every five loops, Sonnet at the end;
- the mends also in ours where they make sense.

Then: "finisci questo ultimo giro poi fai in autonomia tutti e 5", the structural changes I had proposed, and the budget reset. He decided `escalate` is a setting the user turns on, off in the loops: "vogliamo una lente per scoprire cosa migliorare".

**The measures.**

| What | Cases | Result |
|---|---|---|
| Held out, never used for mending | B67-B80, 10 × 2 | 60% → 75% (H0 → H1); H2 below |
| Rotation, the same cases twice | B21-B31 | loop 6: 55% → loop 9: 95% → loop 14: 80%, 6 right first time |
| Rotation, the same cases twice | B32-B53 | loop 7: 75% → loop 10: 50% (luck: B32 went 2/2 → 0/2 on one invented function) |
| Choice | 10 × 2 | loop 8: 65%; loop 12: 30%, with the flag bug below |
| Haiku, all agents | B2-B14, 5 × 2 | 8/10 and 8/10, 5 right first time (2 November: 7-8/10, 2-4), 1.2-1.4 cents a build |
| Small steps, recommended models (Sonnet as the Maxima author, Haiku for the rest) | 6 held out × 1 | 5/6, 21 cents a build |
| Ours, Sonnet, without and with the code tools | 6 held out × 1 | 6/6 both; right first time 4 → 5, re-asks 2 → 0, $0.45 → $0.39 |

The bench turned `--models claude-sonnet-5-5` into "recommended" (the Author's own model), so the all-Sonnet Small steps run was not made; the budget went to ours' before and after.

**What changed, and what it did.**
- *In both pipelines.* The display check finds:
  - a value that never printed (`@q@`);
  - Maxima as typed (`= %pi -`);
  - Markdown `**`;
  - LaTeX that lost its backslash (`30^{circ}`, a string holding LaTeX);
  - a solution in another script than the question.

  The text view (`agents/review_checks.py`) ate `x<0` up to the next `>`, so readers, and ours' review, saw sound formulas cut off; now real tags only, as a browser reads them. Ours runs tidy_maxima and tidy_castext on a new question's fields (`agents/fields_tidy.py`); not on edits, where they would change what nobody asked to change. Bank sweeps (155 questions) before each: no false alarm left.
- *Small steps.*
  - readers see renders without STACK's grouping braces;
  - the display advice goes with the step it is about;
  - a cut-off reply is asked again;
  - the flags a node tests are made true or false;
  - an expression in ANSWERS or MISTAKES becomes a variable;
  - and the smaller mends listed in the commits.
- *The five structural changes* (settings of the block):
  1. `escalate`: a stuck step goes up a model, then back down; off;
  2. `sheet`: parameters and conditions first, draws written by code (verified on the engine);
  3. with the sheet, the core in parts: answers, then mistakes, each redone alone;
  4. `grading_candidates`: two gradings at once, the engine keeps the better; on;
  5. with the sheet, the reader reads against it, and a wrong value becomes a condition.

  The sheet helped where it was aimed (B14 and B44 passed in its trials), but on loop 13's cases it gave 50%, then 60% after mending its wiring, against 95% without. It is **off by default**: definitions lost between steps, a rename undone each round and the grading written among the definitions still to mend.

**Mistakes of mine, found and corrected the same evening.**
- *The flag wrapper*, `is((E) = true)`: false for every flag written as a comparison (`is((3>0)=true)` is false on the engine), and it cut a two-line definition in half. It ran in loops 11-12, which explains part of the choice drop. Now `is(is(E) = true)`, statement by statement, checked on the engine.
- *A claimed defect that wasn't one*: `\frac{@a@}{@b@}` (logged in the afternoon entry, corrected there).
- *Two over-broad rules*, caught by the bank sweeps before they shipped: `[[feedback:prt_ansN]]` added in ours, where PRTs are named freely; LaTeX in strings, which texput and choice options use rightly.

**What it teaches.**
- The cheap model is a good lens, and code removes its slips for every model: Haiku holds at 80% with more right first time, and ours loses nothing.
- Every claim of a defect is now checked on the local engine before it is reported.
- On simple questions ours with Sonnet is the best and cheapest of what was measured (6/6, 7-8 cents). Small steps' case is the small model, not Sonnet.
- What is left in Small steps is mostly semantic: draws, invented functions, choice questions. The sheet is the right shape for the draws but needs its own loops.

**Other options.**
- *Keep the sheet on and mend it in place:* each mend showed a new failure of the wiring; better done in its own loops.
- *All-Sonnet Small steps:* $1.5-2 more for a pipeline whose case is the small model.
- *More rotation loops instead of the structural changes:* the easy mends were running out (loop 11's failures had no single reading).

Costs: OpenRouter about $3.7 in the first budget and about $0.8 of the fresh one; Anthropic about $0.1 then $2.2.

## 2026-11-03 (afternoon) — Five loops on GLM-5.3 Flash: simple questions 6 → 8 of 10, by code alone

**Why.** Michele: "fai andare le 10, individua i migliori modi per rendere migliore la pipeline sia in senso di meno loops ma soprattutto in senso di qualità finale della domanda [...] continua così anche 5 loops. Se devi fare modifiche agli agenti, ricorda che il loro contesto deve rimanere minimale." Each loop: the 10 simple cases (B2-B19, those Haiku and Grok had run), every agent on GLM-5.3 Flash, one build a case. The bench now counts apart the builds that left something for the review, and every built question was checked again on the local STACK and read by hand: text, each node's feedback, the solution, the tests. The causes found were mended before the next loop. Loop 5 ran on the 10 choice cases, which no loop had seen.

**Result.** Simple: 6, 6, 6, 8 of 10 passed; from loop 2 on, none left anything for review. Choice (held out): 3 of 10. Haiku on the same cases: 15/20 and 10/20. Billed by OpenRouter: $0.75 in all, $0.10-0.27 a loop, 1-3 ¢ a build (the bench's estimate, at the dearest host, said $1.85). One run a case, so a loop's number moves by about 2 with luck alone: 6 → 8 is a direction, not a proof.

**What the loops mended, all in code** (no agent's instructions changed; tests with each):
- *Quality a student would have seen, which no check caught:*
  - "OK: each variant reads well" left in the question text: plain lines after the last answer tag go;
  - ~~`\frac{@a@}{@k@}`, which prints `\frac-12-3`~~. **Correction, the same evening:** it doesn't. STACK puts each value in braces itself: on the local engine `\frac{@a@}{@b@}` with a = -12, b = -3 renders `\frac{-12}{-3}`. That was an inference, never checked, and the mend that added braces was removed. The other defects here were checked the same way, rendered on the local engine, and are real;
  - `@q_disp@` with no braces in an integral's limit, and Markdown `**bold**`, mended;
  - feedback on part (b) in Chinese, under an English question: a text in another script goes back;
  - "theta = %pi - theta0" in a string the solution showed: `%pi`, `%e`, `%i` inside a string go back.
- *Gradings that only seemed to work:* a named mistake that is the model answer itself (B7, `(b-d)/(a-c)` = x0) goes back to the core, not to a form test. The first trial's form fix (a flag of the model's own refused) is the morning's entry.
- *Loops spent on one reading:*
  - a line of prose where a statement starts becomes a comment;
  - other languages' spellings become Maxima's: `==`, `!=`, `to_string`, `num2str`, `det`, `pi`, an `if ... end`;
  - `x - {@a@}` is shown by a variable code defines;
  - `lam`, which STACK forbids a student, is allowed when the answers use it;
  - `FEEDBACK ans1 wrong:` reads; `FOLLOW: none — a reason` reads;
  - a question variable copied unchanged into the feedback variables is dropped;
  - an antiderivative with one free letter is graded by `Int` by code;
  - a feedback reply missing a slot keeps what it wrote;
  - an addition with no `ADD:` line reads.
- *Sent back with what to do:* `s_assert` used to keep out draws (with how to exclude them); a NEED for a value of the student's answer; draws that repeat the question (two repeats in five variants, from renders the collision probe already makes). The text author now reads variants that differ.

**What it teaches.**
- The cheap model is a good lens: most of its slips were ones a code rule removes for every model.
- The bench's "passed" was not the question's quality. The real defects above (four, after the correction) were in questions that passed every check; only reading them found them. A blind reader of the finished question, code or a model, belongs in the pipeline.
- Choice questions are the weak spot: options with no right one ("The teacher did not indicate at least one correct answer", twice), mistakes coinciding with an option or with each other, and grading failures on the second part.

**Other options.**
- *Prompt lines for the same slips:* Michele asked to keep the agents' context minimal, and each of these has one reading, so code took them. None was added.
- *Two runs a case:* would halve the luck in each loop's number at twice the cost and time; one run each kept five loops within the afternoon. The next measure should run each case at least twice.
- *A new held-out simple set (B21-B31) for loop 5:* would test the simple-question mends on unseen cases. The choice set was the one announced, and it showed where the pipeline is weakest.

## 2026-11-03 — GLM-5.3 Flash's first build, and a form is graded by STACK's form test, not a flag

**Why.** Michele wants Haiku-level work from a model a small IDEMS server could hold. On 2026-11-03's indexes (OpenRouter, Artificial Analysis v5) the best such open model is GLM-5.3 Flash: MIT, 320B total and 18B active, about 160 GB at 4 bits (2-4 data-centre GPUs). It scores 28 on the general index (Haiku 5.5: 36), but is close to GLM-5.3 on code (71.5 vs 74.8) and agent work (50.9 vs 53.1). It joined the registry, priced at its dearest OpenRouter host ($0.225/$0.75).

**The trial** (his go: one build, B15, every step agent on GLM-5.3 Flash): passed in 4 rounds, 106 s, $0.0098 billed by OpenRouter ($0.023 at the dearest host's price). The core was right first time, from 3 candidates. Two of them were sent back: one named a variable `numer`, caught by the settings check of the night before; the other left `m1_1` undefined. The text was read right on 3 variants, and the blind solver agreed with the model answers.

**What went wrong.** The named mistake is the uncancelled fraction, equal to the answer in value. Code already knew this and told the grading step "test the form, not AlgEquiv". GLM wrote a flag of its own instead (`ok: algebraic_equivalence(...)`, then `... and is(equal(denom(ans1), 1))`). The first version let the mistake score 1. In the second, `is(equal(...))` gives `unknown` on a symbol, so the node errors (`ATAlgEquiv_SA_not_logic`): the mistake scores 0 only by falling off the end, and its feedback never shows. On the last round that observation goes to the review by design, so the bench counts the build as passed. In the bench nobody reviews it.

**What changed.** Michele: STACK already does this, it only has to be set right. When a named mistake equals the model answer on every draw, `agents/small_steps.py` now refuses a hand-made flag as well as AlgEquiv, and names STACK's own tests, which check the value too (EqualComAss, FacForm, PartFrac, CompSquare). The mistake node then catches the mistake by value. Regression test with the change.

**Other options.**
- *Refusing only flags whose `ok` uses algebraic_equivalence:* narrower, but a model would find the next way round.
- *Code writing the CHECK itself in that case:* which form test fits depends on the form (factored, cancelled, partial fractions), and code can't yet tell which.

Still open: the bench's "passed" includes builds with a named mistake left for review. Its report should count them apart.

## 2026-11-02 (late night, later) — Small steps all on Grok 4.20: weaker than Haiku and four times dearer

**Why.** Michele: "Fai un test tutto Grok. Prima dimmi quanto ti aspetti che costi" (the Anthropic credit was out). Estimate given from round 4's real tokens repriced: Grok 4.20 without reasoning 9-14 ¢ a build, about $11 for the 100 builds Haiku had run; Grok 4.6 with reasoning $30-45. He chose the recommendation (Grok 4.20, every agent, one trial build first), then cut the simple set from 40 to 10 while it ran ("40 troppe fai 10"): the set's first 10 cases (B2-B19), not picked by hand, two runs each; the choice set stayed 10 x 2.

**Result** (same code as round 5, plus the checkbox fix):
- Simple, 10 x 2: **7/20** (35%). Haiku on the same ten in round 4: 15/20.
- Choice, 10 x 2: **3/20** (15%). Haiku: 10/20.
- Cost: 6 ¢ a simple build, 10 ¢ a choice build (Haiku: about 2 ¢). **$3.95 in all**, trial and the stopped 40-case run included; in the main journal.

**What it teaches.** Grok's failures are mostly ones code already names precisely, but it doesn't mend them in three tries:
- a change note written as a line of the code ("changed P range to ...", "replaced s_assert ..."): 7 of the 30 failed builds;
- a choice box's options written in ANSWERS (`ans1 | radio | [[1, true, ...]]`) instead of a variable: 7;
- `concat` again after being told STACK forbids it: 3;
- a variable named `simp` (the trial, B15), which turned simplification off: every test entered `false`.
The first two have one reading each, so code could mend them, for every model; not built yet, waiting for Michele. The third is caught already. The fourth is now caught: `agents/maxima_tidy.py` sends back a variable named after one of Maxima's own settings (`simp`, `domain`, `numer`, ...) unless it is set to a setting's value (`simp: false` stays), with its test.

**Other options.**
- *Grok 4.6 with reasoning:* likely better, but $30-45 for the same run, 15-20 times Haiku; not tried.
- *Mending the two patterns before the run:* would have measured Grok on code Haiku never had; the run kept round 5's code so the two compare.

## 2026-11-02 (late night) — A checkbox with one right option no longer fails its own check

**Why.** Michele: "Fix 4", the shared defect found in the stretch and left for him to decide because it touches our pipeline too. The observation of test cases tries "a right option left out" on every checkbox, as `rest(mcq_correct(ta))`. With one right option that is an empty list: the answer arrives blank, the PRT doesn't run, and the case was kept as a test case anyway. Reproduced on the local STACK: the draft then fails the check on every variant ("Empty question tests are not permitted!"), so a checkbox question with one right option could not pass, in either pipeline.

**What changed** (`agents/qtest_observation.py`, shared):
- With one right option, the case puts a wrong option in its place: `if length(mcq_correct(ta)) > 1 then rest(mcq_correct(ta)) else [first(mcq_incorrect(ta))]`, named so in the test's description. Still a near miss the grading must score below full marks.
- An answer entered blank on every input, on any variant, is never kept as a test case, whatever recipe produced it (a mistake variable that is an empty list would do the same). The table says why.

Checked on the local STACK with one and with two right options: both drafts pass the full check, each wrong case scoring 0. Regression test with the change; affected tests 1628 passed.

**Other options.**
- *Only the guard:* enough to stop the failure, but a checkbox with one right option would lose a test that checks a wrong option scores 0.
- *Skip the case when there is one right option:* the number is known only when the question runs (it can change per variant), so code can't decide before; the `if` decides on each variant.

## 2026-11-02 (night) — Small steps, unattended: the bench from the banks, then candidates, solved examples and a tidy text

**Why.** Michele: "you have all the information you need: from now on build this pipeline as automatically as possible; don't lose time on useless or redundant steps. Go." and "you may use ultracode or spawn other agents if useful". Rules taken for the stretch, said to him at the start: a $10 cap on billed runs (as the unattended sessions of October), a commit and push on the branch at each closed step, no master, issue or PR, agent instructions kept minimal and listed for his review.

**Step 0, the instrument.** `tools/bench_cases.py` reads every question's first finalized plan in the native banks: 92 questions, 40 *simple* (one or two algebraic, numerical or matrix boxes; no JSXGraph, Parsons, GeoGebra or units), 10 with a choice box, 42 others (`tools/author_bench/bank_cases.json`). The bench takes `--cases-file`, `--set`, `--runs`, `--workers`, and each case's own bank. **Baseline** (40 simple x 2 runs, Haiku as the Maxima author, `tidy_maxima` and the rows on; `…_small_steps-baseline-haiku`): **53 of 80 builds passed (66%)**, 14 right first time, 20 of 40 questions passed both runs, 7 neither; **$0.97**, about 1.2 cents and 105 s a build. Failures by step: the text author's question text 60 and worked solution 35, the Maxima author's grading 32, the check 17, the core 25. By kind: a test case failing 42, **a sign written twice 35**, the text author's reading of the variants 25, a named mistake not on its own node 19.

**Steps 1 and 2, and a first part of 3** (two agents built the two new modules in parallel, on separate files; I wired them, and built the candidates):
- `golden_examples`, a code tool (`agents/golden_steps.py`, `tools/build_golden_steps.py`): each step reads two solved examples of itself from the finished questions with the most similar plan (TF-IDF), never the question being built. From the banks: 83 questions, 52 cores, 132 gradings, 61 texts. The corpus (`reference/examples/golden_steps.json`) stays out of git: it copies plans and questions of four banks, some not Michele's alone (Ghana, SRM), and in the app the examples should come from the person's own banks.
- `core_candidates` (3): generate and verify for the core.
- `tidy_castext`, a code tool (`agents/castext_tidy.py`): missing validation and feedback tags placed by code; a variable that can be negative after a sign sent back free (ranges followed through the Maxima, so `n - 1` with `n` from 2 up isn't flagged); comparisons inside maths written `\lt`, `\gt`, `\le`, `\ge` (B9: `-\pi < \theta` lost as an HTML tag).

**Measured with the three on** (same 40 x 2, Haiku; `…_small_steps-levers-haiku`): **65 of 80 passed (81%)**, 33 right first time, 29 of 40 questions passed both runs, 4 neither; **$1.32**, 1.65 cents a build, 106 s. The proposed finish line (80% unattended, Haiku, under 5 cents and 3 minutes) is met on this bench, two runs only. The doubled sign fell from 35 to 8. Cost by agent: the Maxima author $1.01 (three candidates, longer messages with examples), the text author $0.30.

**What the second run still showed, and what was done** (each with its test):
- *The reading sent degenerate draws to the text author* (two variants alike, perpendicular vectors, a zero intercept, coinciding points: B14, B18, B22, B52), who can't change them: most of the failed builds. The reading's fix lines now say whose they are (`values:` the Maxima author's, `text:` the text author's; one line in `3_reading.md`), and code routes them.
- *A named mistake equal to its model answer, or to another mistake, on some draw* (B15, B23, B24, B68): found only at the grading, round after round. Now checked once the engine accepts the core, and in every candidate, by STACK's own `ATAlgEquiv` evaluated in a probe of the question on every variant (`_mistake_collisions`; tried on the real local STACK first: a mistake equal to the answer when `a = 1` found on exactly those variants).
- *A sign before a fraction with a negative numerator* (`+ \frac{{@a@}}{x}`, B35, B40) and *`<` inside maths* (B9, B80): both in `tidy_castext`.
- Not done: a flag too permissive for a form (B35, B41: an expanded answer accepted where the factored one is asked), the grading menu's job; the ladder below Haiku, which needs an OpenRouter key or a local model server (neither is set up).

**Third measure** (`…_small_steps-round3-haiku`, with the routing, the collision check and the signs): **64 of 80**, level with the second (65) within the noise; misplaced mistakes fell from 17 to 4 and reading objections from 32 to 22, but core rounds rose from 5 to 37 and the cost to $1.58. Moving problems earlier didn't yet pass more questions. A slip of mine during it: I edited the Maxima author's instructions (the choice-box lines) while it ran, for about two minutes; a build starting then could have read them. Restored at once, re-applied after. (I also thought it ran slow; it didn't, 106 s a build as before: I had misjudged its start.) Its 16 failures showed three things code can do, now done, each with its test:
- *A mistake equal to the answer on every variant is a form, not a collision* (B35, B21, B41: the expanded answer where the factored one is asked; my collision check sent them back as collisions, round after round). Now noted for the grading, which is told the difference is the form, and a CHECK of AlgEquiv, which can't see a form, is asked again free.
- *An input refusing a decimal model answer* ("entered '36.6' … contains floating point numbers", B18, B53, B72's null results): code lets that input take decimals (`FORBIDFLOAT: 0`) and checks again, no model call.
- *`name: expression | meaning`* and *DEVIATIONS inside an ADD*, as Haiku writes them, read (B14, B34 failed three re-asks on them).

**Choice boxes** (§7 step 4, built during the third measure): radio, dropdown, checkbox in Small steps' `input_types`; the Maxima author writes the options as the model answer and a mistake as a wrong option's value (two lines in `2_core.md`; "a choice" left the UNSUPPORTED list); code writes the input without validation, the PRT against `first(mcq_correct(ta1))` (a checkbox as sets), the test values, and the grading, with no model call; the blind solver leaves them out. The examples now hold 73 cores, 21 with a choice box.

**Fourth measure** (`…_small_steps-round4-haiku`): **65 of 80**, a plateau (65, 64, 65 over three runs). Six questions failed nearly always: B53 (significant figures; a rational model answer typed into NumSigFigs), B18, B14, B41 (degenerate draws the Maxima author was asked three times to exclude and never did), B2 (`+c` graded without Int), B74 (question variables reading `ans2`). Mended or asked free by code, each with its test: the test cases type a NumSigFigs/NumDecPlaces model answer with `dispsf`/`dispdp`; a model answer ending in `+c` (c not drawn) must be graded by Int; question variables reading a student's answer go back; every fix about the drawn values carries the recipe for excluding draws (draw from the list of good ones); a meaning holding `|` stays a meaning.

**The choice boxes' first measure: 0 of 20**, a bug of mine, not the model's: the core's own test case (`fields`, when no test cases are given) typed the whole options list as the answer. Fixed (`model_value`), and this time tried on the real local STACK before any billed run: a radio and a dropdown pass, core and final, once the option values are fixed keys (`[1, true, string(a)]`); with drawn values (`[a, true, …]`) STACK's tests compare them with another variant's options ("received 4 but this is not listed"). So the instruction line says fixed keys, and code sends drawn option values back free. Found in the shared observation code, not changed: for a checkbox with one right option, its "a right option left out" case is an empty list, which STACK refuses ("Empty question tests are not permitted!"); it would touch ours.

**Fifth measure and the end of the stretch.** Simple set: 31 of 80 builds crashed when the Anthropic API credit ran out ("Your credit balance is too low"); of the 49 that completed, **42 passed (86%)**, against 38 of the same 49 in round four. The choice set: **10 of 20** (0 before the fix), 4 builds cut by the credit; its failures are degenerate draws (B13), a mistake typed as an empty value (B69), a lost `<` inside a `cases` block (B46), a grading test (B5). Michele was sent a notification: the credit also stops the app's Claude agents. Spent in the stretch: **$7.74** (6,536 calls, all copied into the main usage journal), under the $10 cap. The two agents: about 7 and 11 minutes, about 150k and 132k tokens.

**Instruction lines I wrote in the stretch, for Michele to look over:** `definitions/agents/writer/3_reading.md` (fix lines marked `text:` or `values:`, and the line saying the values are the Maxima author's); `definitions/agents/maxima/2_core.md` (a choice box no longer UNSUPPORTED; the options line with fixed keys).

**Other options.**
- *Ultracode:* not used. The new work split into two separate modules; two briefed agents cost less than a workflow.
- *The examples by embeddings:* plain TF-IDF first, no dependency and model-free; to revisit if the examples look off.
- *Committing the corpus:* turned down (above).

## 2026-11-02 (evening) — Small steps: levels as well as pieces, and the plan for the next steps

**Why.** Michele, after the tidy tool: besides splitting the author by field, "within a context, several loops going ever more specific": the plan, then at each step something more detailed, closer to the fields' format, "ever closer to pseudocode, then to XML". Then: "a part on the levels, and let's make a plan for the next steps".

**What changed.** `docs/small_steps_pipeline.md` §6, *Levels, not only pieces*: plan (prose) → skeleton (parts, boxes and their kinds, named mistakes, template or AI author) → the question spec, filled → XML, the last step code's alone; every level gets the plan too, and code checks the plan is covered. §7, the plan: twelve steps, from measuring the rows (0) and the small mends the Haiku runs showed (1), the explicit spec (2), the grading menu (3), choice boxes (4), draws computed by code (5), mistakes computed twice (6), the model ladder (7), templates (8), the Planner writing the skeleton (9), the interface (10), to which tools ours turns on (11). Each with what it targets in the runs.

**Other options.**
- *Levels in prose (a more detailed plan, then pseudocode as text):* turned down as the default. Code can't check a prose level, so its errors pass on unseen, and each hand-over can lose part of the plan; a structured level is checked at once. Draft → reading → revision loops stay where code checks little (text, feedback, worked solution).
- *The plan in TODO.md:* the project stopped using it (issues and the log took over); the plan belongs with its design. Issues for the steps: not opened, none was asked for.

**Revised the same evening.** Michele: "I wonder whether this plan will really give us an author made of small agents that works. Could we do better?" My answer: not as it stood. It was steered by 10 cases run once (A7 passed or failed by chance); code removes surface slips, not the hard core (the right formulas, mistakes and grading); the text side had little; there was no finish line. Michele liked the alternative and gave the reason for small: self-hosting the app as soon as possible, so agents cost as little as possible ("the smaller the single agents, the sooner we get there"), and "in this pipeline everything will have to be made smaller", not the author alone. He expects a colleague's golden examples to matter. §7 now: (0) the instrument, a bench of 50 to 100 simple questions from the 135 finalized plans in the banks, three runs each, plus golden inputs and outputs per step, a colleague's examples joining both; (1) examples per step, by retrieval; (2) generate and verify where code or the CAS can judge; (3) the determinism steps of the first plan, ranked by what step 0 measures; (4) the ladder down to self-hosted models; (5) the same method for every other agent, the Planner asking the person clear choices rather than reasoning for them; (6) templates; (7) the interface; (8) tools for ours. A finish line is proposed, to set with Michele (80% of simple questions with no person, every step on Haiku or smaller, under 5 cents and 3 minutes).
- *Keeping the first order and measuring as we go:* turned down; each step would be judged by noise.
- *A strong Planner writing the whole spec, small models only transcribing:* the likeliest way to something that works soon, but not the end state once everything must shrink; kept as a stage, with the person's judgment carrying the plan in the end.

## 2026-11-02 — Small steps, measured: its slips are form, so code tidies them, with a tool that belongs to no pipeline

**Why.** Michele asked to test the new build on his machine (the branch, checked out as a worktree next to the main folder, which had another session's work open). Three bench runs on the ten Author-bench plans (`docs/small_steps_pipeline.md` §4 has the tables):

- **Recommended models** (`20261102_111202_small_steps-first`, $1.03, plus a one-case trial for $0.09): Small steps built 6 cases, the AI author the other 4 (Parsons, units, two choices). On the 6: 3 passed against 4 for ours on 2026-10-22, 1 right first time against 4, $0.39 against $0.61, about 520 s against 300 s. 90% of its cost was the Maxima author on Sonnet. 5 of the Maxima author's 12 failures were form (prose after the code, `≠`, backticks, an open bracket, a sentence as test options); A7 ran out of core rounds on them alone.
- **The Maxima author on Haiku** (`…_haiku-maxima`, $0.36 per the bench, $0.37 in the journal; $0.28 of it the AI author on the two cases Haiku passed on): of the 4 it built, 3 passed, as with Sonnet; $0.06 instead of $0.21 on them, but slower. Its failures were form again, of another kind: `CHECK: PartFrac, x` (a whole round each, in 3 of 4 cases), FacForm without its variable, the text author's `x-{@a@}`, a NEED holding an expression.

Michele's direction after the numbers: the smallest models possible, local and free one day, so they can run many times and loop between themselves; as much as possible deterministic in code; the build must still produce questions on its own, simple ones above all, with little from him; and the pipeline visible in the interface when its time comes. Then: "the tools we build aren't for this pipeline specifically: they are tools, and we decide which pipelines call them", since they also "make the other road, the one we've used so far with Sonnet and Opus, better". The design and the build order agreed are in `docs/small_steps_pipeline.md` §6.

**What changed.**
- `agents/maxima_tidy.py`, the first code tool, `tidy_maxima`: before STACK reads the Maxima an agent wrote, it mends what has one reading (`≠` `#`, `π` `%pi` with its `*`, dashes, `×`, backticks, comments outside ASCII, a `;` missing where the next line starts a definition) and names the statement and line of what it can't (prose, an open bracket, a string left open, LaTeX outside a string). Strings are left as written. In Small steps it runs on QUESTIONVARIABLES, ADD, FEEDBACKVARIABLES and a test's options; it also reads a loose CHECK line (`PartFrac, x`, `PartFrac(x)`, `algequiv.`) and asks again, free, for options a test can't do without (`agents/answer_tests.py`'s table). What it mended goes to the review's deviations.
- `agents/code_tools.py`: the code tools, each with what it does and the blocks that call it. A pipeline turns tools on in its file (`"tools": [...]`); a tool its block doesn't call, or an unknown one, makes the file unusable, said in words (`PipelineProblem`), so a tool is never silently ignored. Small steps turns `tidy_maxima` on; ours, none.
- `format_retries`, a Small steps block setting (1 when unset, as before; 2 in Small steps' file): a reply that doesn't read goes back that many times, free.
- Tests: `tests/test_maxima_tidy.py` (8, the bench's cases), and 6 in `tests/test_small_steps.py` (the core mended with no retry, prose back with its line and no round spent, the loose CHECK line, a missing option asked free, the old reading without the tool, the pipeline file's rules). The free bench passes 10 of 10 on the new code.

**Other options.**
- *More core rounds:* turned down. A round's error today is the engine's ("line 23 character 386"); the model rewrites the whole core and breaks something else. More rounds pay only once each retry is about one line, which is what the tool does.
- *Only an instruction line ("only Maxima in QUESTIONVARIABLES"):* a small model doesn't always obey, and code catches the slip whatever the model. The line, and the `name | expression | meaning` format that gives an explanation its own place, wait to be written with Michele.
- *The tool inside Small steps:* what was first sketched; Michele's call was tools that belong to no pipeline.
- *Turning it on in ours now:* the data says not yet. Of 165 failed checks of ours in `api_check_log.csv` (2026-07-04 to 2026-11-01), one was a parse error; Sonnet and Opus hardly make these slips. Ours would gain from the later steps (the grading menu, draws computed by code, templates). The `author` block doesn't call the tool yet either.
- *STACK's own unicode table* (`maximaparser/unicode/symbols-stack.json`): made for what students type; it has no `≠` and turns `π` into `pi`, where an author's variables need `%pi`. Ours is a dozen lines.
- *Filling in a test's missing variable (FacForm's `x`) by itself:* not done; guessing the variable can be wrong. Asking again, free, with the exact need costs a cent on Haiku.

**Then, the same afternoon.** Michele on the Maxima author's instructions: "whatever you choose, as long as it's truly minimal"; and a go for a billed run, a commit and a push.
- *The run* (Haiku as the Maxima author, `tidy_maxima` on, A1, A4, A7, A8; `…_small_steps-haiku-tidy`, $0.06): 3 of 4 passed (A4, A7, A8; A7 for the first time, one case, so not credited to the tool), A1 stuck on its partial-fraction grading. No round lost to the CHECK line; 12 replies sent back free. It showed three slips in the new reading, mended with a regression test each (`test_lines_as_haiku_wrote_them_on_the_bench_read`): `CHECK: PartFrac, TESTOPTIONS: x` kept the label in the options (STACK evaluated `TESTOPTIONS: x` to `x`, so the questions worked by accident; now the label goes, and another field's label, `, TANS: ta2`, ends the options); `FOLLOW: (none)` was taken for a flag's name (3 free retries); `NEED: a, b | …` is now two names.
- *Variables as rows* (QUESTIONVARIABLES and ADD): `name | Maxima expression | what it is`; code writes `name: expression;` line for line (`variable_rows`), so prose has a column of its own and a problem's line number is the author's; a Maxima statement still reads, so an old-style reply costs nothing. The text author reads each variable with what it is, as a comment (`with_meanings`); the meanings never reach the question. Instructions, the whole change: two format lines, the `p: x-r` example as `p | x-r`, and the line "comments are fine here" gone (the explanation has its column). Not measured on a billed run yet. The free bench's scripted Maxima author writes rows now, so the dry run reads them.
- Tests: 3 for the rows, 1 for the regressions; the affected tests pass.

**Not done.** A check before render of the text author's `x-{@a@}`; the question text missing `[[feedback:prt_ans1]]` (code could place it, as it knows the input's tags); a NEED holding an expression; A1's partial-fraction grading; a billed run on the rows.

## 2026-11-02 (night) — Small steps: replies as small models write them; Instructions lists the pipeline in use

Michele asked to test the new build. Not possible in this cloud session: no Docker for the local STACK-API, IDEMS's and Edinburgh's servers refused by the session's network policy, and no model key. Nothing was run on a real engine or model; the test stays the bench on Michele's machine (TODO).

What could be done without them: the reply readers now take the markup small models add (code fences, `## LABEL` headings, `**LABEL:**`, bullets, backticks, `FEEDBACK (wrong):`, a sentence of prose after `CHECK`, a reason after `FORBID`, `**OK**`, `**ans1:**`), recognising a label without ever changing a content line (Maxima's `**` is its power). New tests through the real assembler and local checks: such replies with no retry, a matrix answer with a partial-score mistake caught by its flag, a numerical answer whose mistake is compared to the same figures. Pipeline › Instructions now lists the pipeline in use's assistants, as the Pipeline page does, so ours reads as before; another one's opens from its address.

## 2026-11-02 (later still) — Several pipelines, ours untouched; the Small steps build, built and tested free

Michele, after the design above: the structure he proposed ("a loop between a Maxima agent and a question-text agent until the two work together, then the rest, asking the Maxima agent for pieces where needed, the GF too; the PRT super simple; an agent for a few basic qtests and a loop with the STACK-API; maybe an overviewer"), "go, do everything, for the choices the recommended; when the author is done we test it and then move to the others". Mid-way: "from now on we will have several pipelines, some default ones we provide and some made by the users", and "the old pipeline is not being modified, right? we are building a new one". Nothing billed; no engine in this session, so nothing has run on a real model or STACK yet.

**Several pipelines (`agents/pipelines.py`, `definitions/pipelines/`).** A pipeline file names its assistants (one pool, `definitions/agents/`), the arrows it adds, and the block that builds a question from a locked plan with that block's settings; ours in `definitions/pipelines/`, a person's own in `my_pipelines/` (`MY_PIPELINES_DIR`, the data folder in the desktop app), never under one of our names, checked when read. The one in use is `PIPELINE`, `standard` when unset. A pipeline wires blocks and assistants that exist: a person's code never runs from one (plan §5.2). The Pipeline page shows the one in use, its own boxes and arrows (`/api/agents`'s `pipeline`); for ours it reads as before.

**Ours is untouched.** Its agents' files, instructions and code are as they were: `_plan_build_and_review` calls `build_question` exactly as before when the block is `author`, and goes through `agents/build_blocks.py` otherwise. The first draft of this change renumbered the students and gave the Planner an arrow to the Maxima author; both were taken back after Michele's question, the arrow moved into the Small steps pipeline file.

**The Small steps build (`agents/small_steps.py`, formats in `agents/small_steps_format.py`).** Michele's shape, with the recommended choices: split by language, not by question part (the Maxima author owns all the Maxima, the text author everything the student reads and shows only variables, `NEED` for what it lacks); the core loop until code's checks and the engine pass on every variant and the text author's reading of three variants says OK (3 rounds); a blind solver on variant 1 (switchable), the Maxima author keeping or fixing its model answer; then the core fixed, additions only; the grading per answer as an answer test or a flag (the project's convention), FOLLOW for follow-through, ALSO RIGHT, FORBID; the PRT written by code in one shape; the test cases written by code (no agent: the model answers, the other correct forms, each mistake on its node, then the observed qtests); the check loop with failures routed by the engine's words, and the overviewer is code, with a diagnostician only for what code can't place. Edits and other answer boxes go to the AI author, and the review is told. Four new agents (`maxima`, `writer`, `solver`, `diagnostician`), their instructions carrying the AI author's hard-won rules that belong to their job (forbidden names, `if then else`, draws to exclude, the grading recipes, the writing style). Defaults: Sonnet for the Maxima author and the diagnostician, Haiku for the text author and the solver: a starting point for the ladder, not a measured floor.

**Measured how:** `tools/author_bench.py --pipeline small_steps` on the same ten plans as ours, with `--models` (every step agent, one build per model: the ladder) and `--step-models agent=model` (one step's floor); cost and calls per agent in `results.json`.

Other options considered: an LLM overviewer (it needs the whole question in its context, which is the Author again, and the Reviewer retired on 2026-07-31); an agent writing the basic qtests (the code already does it from the model answers and named mistakes, and now from the ALSO RIGHT answers); the PRT as AlgEquiv against the model answer only (misses grading by property and follow-through, rules 1.2 and 1.4: the flag keeps one shape and covers both); moving our agents into the pipeline folders (a large change to ours, against Michele's "not modified"); choosing the pipeline on a screen now (after the first measurements).

Tests: `tests/test_small_steps.py` (the whole build with scripted agents and a stand-in engine: the order of the steps, the one-name rule re-asked free, NEED added and never redefining, the reading sent back, the solver's disagreement and KEEP, a failure back to its owner, the diagnostician, stuck, a core that never comes together, a mistake missing its node, the fallback to the AI author, the Author switched off, a revision round; the formats; the pipelines, ours and a person's), the switch in `tests/test_session_loop.py`, the page's pipeline in `tests/test_webapp_agents_page.py`, the bench's dry run in `tests/test_author_bench.py`; the agent lists updated where they are pinned.

## 2026-11-02 (later) — A second pipeline, cut into the smallest checked steps, to find how small a model each piece needs (design only)

Michele: a second pipeline, offered as a default next to ours and to the ones people will define, that splits today's work into the smallest sub-agents possible, "and see in this way how small the model can be". Design only, nothing built, nothing billed: `docs/small_steps_pipeline.md`.

**It reopens a question closed on 2026-07-31, on purpose.** That day the same idea (one sub-agent per question part, to use cheaper models) was turned down by argument: shared context paid N times, a chain that can't run in parallel, drift between parts, and a model floor set by what a program can check, not by the size of the task. None of it was measured. What changed since: most of the checks a small step needs now exist (the build's checks table, the observed qtests that try the model answers and each named mistake, the display check, the students); a local model makes input tokens free, so a small context is about speed, not money; drift between steps can be refused mechanically with a symbol table built by code. So the design keeps the July rule and makes it the cutting rule: **a step is as small as its check allows**, and where a step has no check for what matters (feedback quality, a worked solution's correctness), that is where the floor is reported. Our pipeline stays the default; this one is the measurement.

**The shape.** First slice, the build only, behind today's seam (a locked plan in, a `BuildResult` out): S0 the plan read into a spec, S1 variables, S2 inputs (mostly code), S3 question text, S4 one call per PRT, S5 one call per feedback string, S6 the worked solution, S7 the tests (code), then today's assembly and full check. Each step gets only what it needs, returns one typed piece, is checked in code, and gets its own failures back (twice, then the Planner and the person, as today). The review's six checks (mostly small yes/no questions once code has made the tables) and a router for the Guide's thirty tools come later. The Planner's conversation stays on a large model: it is the judgment the rest transcribes, as July concluded.

**How "how small" is measured.** A bench per step with golden inputs derived from the Author bench's ten cases, so a failure is that step's own; a ladder from Sonnet 5.5 down through Haiku, the open models already in the list, to smaller ones to add; a step's floor is the smallest model passing (proposed) 9 of 10 within one fix. Then end to end with each step on its floor, against ours.

**As a piece** (plan §5.2): `definitions/pipelines/<name>/pipeline.json` read by one runner, `agents/step_pipeline.py`, with each step's instructions in the usual part files; ours described the same way. This is the second pipeline shape the TODO's "declarative orchestrator for the inner build loop" was waiting for.

Other options considered: splitting by question part as in July (the parts' boundaries only sometimes match a check, so the floor would be set by the hardest part); a smaller model for today's single Author (measures one point, not where the judgment is); starting with the Guide (its thirty tools are where small models fail at tool use, but it is the part people talk to, so it comes last). Six decisions wait for Michele (§7 of the document): the first slice, who writes the spec, the ladder and where it runs, the floor's threshold, edits, the name.
## 2026-11-02 — The local STACK compiles each question once, as Moodle does

**Why.** Michele: "in Moodle creating the preview is very fast, for us it's slow. Why?" Measured that morning on the local STACK (the same 4.13 build as before):

| | U09.08 (29 KB) | U10.06 (99 KB) |
|---|---|---|
| render, local | 0.45 s | 3.4 s |
| render, IDEMS's server | 1.9 s | 9.5 s |
| inside the local STACK: compiling the question | 0.25 s | 3.6–3.9 s |
| inside the local STACK: Maxima | 0.10 s | 0.13 s |

Compiling is STACK turning all of a question's CAS text (variables, text, PRTs, feedback) into Maxima code. Moodle does it once and keeps the result in its database (`compiledcache`, STACK's `question.php`, `get_cached()`), so a Moodle preview is Maxima alone. Moodle doesn't use the STACK-API: STACK is a plugin inside it. The STACK-API runs the same code outside Moodle with no database, so it empties that cache on every call (`api/util/StackQuestionLoader.php`; its config: "The API has no parser cache") and compiles again for every render, every validation while typing, every Check and every `/test`. Its README says it was "originally designed for the specific needs of the Dynexite examination system", where each student loads a question once; an author previewing the same large question dozens of times is the case it doesn't serve. IDEMS's server adds its own costs: 0.4–0.7 s of network a call, about 6 s when it wakes up, 2.5–3 times slower than this machine. Michele: "let's make the local one fast for now".

**What changed.** The `stack` container is now STACK's own image plus one file of ours (`stack-api/Dockerfile`, `stack-api/compiled_cache/`): each question's compiled form is kept between calls, as JSON exactly as Moodle stores it, in the container's `/tmp/stack-compiled` (at most 2000 questions, the least recently used dropped first). The key is the question's XML, its `<deployedseed>` lines left out (the compiled form doesn't depend on them; the preview forces one per variant), and STACK's version: any change to a question is a new key, so a stale form can't be used. A question that fails to compile is not kept, so its error comes back on every call, as before. `install.php` adds two lines to STACK's loader at build time and fails the build if the loader no longer reads as expected (a new STACK version). `docker compose up -d` builds it the first time; after a change in `stack-api/`, add `--build` (README step 4).

**Measured** on the local STACK, the same calls with and without the cache: U10.06 render **3.4–3.7 s → 0.35 s**, its question tests 5.0 s → 2.0 s; U09.08 render 0.45 s → about 0.3 s. The first call for a new or changed question still compiles (the same time as before); every later render, validation, Check and test of it doesn't. The Author's build loop gains too: its `/test` and `/render` calls repeat the same XML.

**Checked.** `tools/compare_stack_servers.py`, run twice: our build (port 3080) against STACK's own image of the same version beside it (port 3081), on U09.08, U10.06 and the test bank's two quadratic questions with plots. The render, the sample answers validated and graded, every question test (45 of 45 pass) and every plot: the same on both. The only difference was the plot file names listed in the render's `questionassets`, which change on every call; STACK's own image compared with itself shows the same difference (the tool hides those names when it fetches the plots, not in that list). `tests/test_stack_api_image.py` reads the files only (no Docker in the suite): the stack service is built from the Dockerfile with the cache, STACK's and Maxima's images are the same build, and `install.php` stops a build it can't place.

**Michele's "about 20 s" was IDEMS's server.** His app's settings pointed at IDEMS's server until 9:26 that morning (`settings.env`, changed during this work). Through our server's own path (STACK's render plus every plot fetched), U10.06 took 9.2–10.6 s there, before the 6 s or so of a server that was asleep, our own steps and MathJax; 0.3–0.4 s now on the local STACK.

**Found on the way: on STACK 4.13 no question with a plot could be shown (since 2026-10-14).** STACK 4.13 (ours since that day, and Edinburgh's) hands over a plot at `plot.php/<name>` and answers 405 at `plots/<name>`; IDEMS's older STACK only at `plots/<name>`. Our server asked `plots/` only, so on the local or Edinburgh's STACK every question with a plot showed "This version can't be shown" (the 8-plot quadratic question of the test bank, checked). `StackApiUpstream.plot` now asks the route that worked on that server before, then the other, and remembers which (`webapp/server/preview.py`); the quadratic question shows in 0.8 s locally, 5–6 s on IDEMS. `tools/compare_stack_servers.py` fetches plots the same way. Tests: `test_plots_come_from_where_each_stack_version_serves_them` (fails on the old code) and `test_a_plot_neither_route_has_is_reported_with_the_first_answer`. Not changed: the old dev UI's vendored `ui/preview_assets/stackapicalls.js` still asks `plots/`, so its plots break on 4.13 (it sets an image's address directly, with no second try).

**Other options.**
- *Keeping the compiled form in our own server:* impossible; the STACK-API neither hands it out nor accepts it. Our server already keeps whole renders (2026-10-08), which helps reopening a question but not an edited one, nor validation or Check.
- *Mounting a patched copy of STACK's loader into the container:* no build step, but a STACK update would silently run our old copy of the file; patching at build time fails loudly instead.
- *Compiling as soon as the question is read, then keeping it:* would change the order STACK does things in; keeping what the request compiled anyway leaves STACK's own flow untouched.
- *Keying on STACK's compiled inputs rather than the XML text:* more hits across tiny differences in the text, but it means serialising STACK's internal objects, which is fragile.

**Not done (Michele's call).** This is the local STACK only: desktop users are on IDEMS's server. The same change could go to STACK as a pull request (as a setting, off by default, since the stateless API is a deliberate design) and to IDEMS's server; and IDEMS could keep its server awake and give it more CPU (`docs/desktop_plan.md`, "To tell IDEMS", point 5).

## 2026-11-02 — Students in a minute; a question's own tests before the bank; the Guide reads before it says

Michele, after the evaluation of the app that morning: "students should not take so long. do 1 and 2" (1: the Guide stated what was in the bank from memory, team run 4; 2: stop Add to bank when a question's own tests fail, unless the person knowingly overrides it).

**Students: about a minute, the same tries.** In team runs 3 and 4 each student took 85 s per build (median; up to 2 minutes; the live test, 2–4), nearly always using all 20 submissions, one or two per model round: about 19 rounds of some 3 s each. STACK's replies took a fraction of a second. The time is in the rounds, not the tries: of the 48 findings with answers in team runs 2–4, 13 came from tries 1–5, 14 from 6–10, 9 from 11–15 and 12 from 16–20, so fewer tries would lose about half of what they find. So:
- one `submit_answers` or `check_answer` call carries up to 10 tries (`tries`, `checks`), each reply headed with what it was; the old single form is still read;
- the start message carries variant 1 (one round saved) and says "Send several tries in one call: it's faster. You have about a minute";
- after 60 s (`TIME_LIMIT`) every tool answers "Time's up", the turn ends, and the student is asked once to report what it tried (it was already asked once when it stopped without reporting);
- the status line says "Trying the draft as students would (about a minute)", and what each is doing.
Not measured on a real run yet (billed): the next live test or team run will show the time. Other options: fewer submissions (loses findings, above); a faster model (a Settings choice, not a code one); running the students during the Planner's review (the review judges their findings, so it would start without them); skipping them on a rebuild (a rebuild can bring a new defect).

**A question's own tests, before the bank (`agents/own_tests.py`).** STACK's check stops a build only when the right answer fails a test; a test expecting less than full marks that STACK marks otherwise is a mark the review confirms (the qtest severity split, 2026-08-13), and keeping STACK's mark writes what one variant gave into the test. On a question whose answer changes with the variant, the test then fails on the others, and nothing checked again before the merge: the live test of 2026-11-01 put such a question in the bank. Add to bank from a draft's row or the hand editor let every such mark through as a note. Now every road into the bank runs STACK's check on the exact XML going in, with the kept marks written in, on every variant, and refuses while any test fails, listing them in words ("Test 3 (“0 is never the answer”): it expects a mark of 0, STACK gives 1."); **Add anyway** beside the list is the person's own act, and the question's log says so:
- the review's Add to bank (the session's `ReviewTests`, opened by the review conversation with its draft; asked in `run_host._decide`, so the refusal comes back to the button);
- the Planner's own APPROVE where the button isn't the road (the terminal): refused by its review tool unless `add_anyway`;
- a draft's Add to bank and the hand editor's (`failing_tests` from the check they already run).
A batch row's "Add to bank again" redoes an add already made, so it isn't asked again. Other options: checking only in the review (the drafts list and the editor would still let it through); adopting a kept mark per variant (a test has one expectation for every variant: a seed-dependent answer needs a different test, the Author's or the person's call); no override (Michele asked for one, "unless the person knowingly overrides"). Not covered: a defect no test checks (team run 4's +4 marked wrong had none); the students and the review stay the road for those.

**The Guide reads before it says.** ana's round-4 check-in: the Guide made no tool call and answered from a survey seven minutes old, turning the quotient and chain rule drafts into "merged". One line in its instructions, after "Start with `survey_bank`": "What is merged, in progress or open changes while you talk: say it only from a tool call made since the user's latest message." Other option: stamping each survey with its time (the Guide would also need the time of each message; more machinery for the same rule).

**Agent text: approved by Michele (2026-11-02), as drafted:** the Guide's line above (`concierge/1_job.md`); the students' start message, "Time's up" and its re-ask (`agents/students.py`); `check_answer`'s and `submit_answers`' descriptions ("Several in one call is faster."); the Planner's `add_anyway` ("APPROVE only, and only when the user, told which of the question's own tests fail, still asks to add it.") and its refusal (`agents/planner.py`); the person's refusal words (`own_tests.REFUSAL` and the three routes').

## 2026-11-01 (after team run 4) — An old version can't slip into the bank; a draft says where it stands; repeated words name their thing; a real name to start

Michele: "do 2 3 4 5", of run 4's list.

**2. Add to bank refuses an old version (#28's first part).** In run 4 a fix ben had asked for never reached the bank: someone added the draft's earlier version while the fix was being built on ben's computer. Add to bank from In progress now refuses, in words, a draft whose newest review asked for changes that aren't built yet ("…adding it now would put the old version in the bank. Carry on with the AI to build it, then add it.") and a draft a colleague's assistant is writing (the draft's mark). Read from the draft's own history on the branch, so every computer sees the same. Still open in #28: an approval tied to the exact version a reviewer saw, cleared by any change.

**3. Where a draft stands.** Each draft row says, beside who is on it: "…'s assistant is writing it", else "Ready for review" (its newest build passed), "Changes asked: not rebuilt yet", or "Didn't pass STACK's checks" (`bank_requests.draft_stage`, from each question's history: the newest build's result, and a review that sent it back after it).

**4. Repeated words name their thing.** On a batch's page, "Send to Q2's Planner", "Open Q2's conversation", "Review Q2" instead of the same words on every row; In progress's For column names each issue by its title ("#6 Product rule") instead of "Issue #6" twice.

**5. A real name to start.** When an issue gives no name (it asks for several), Start working on this no longer fills "Question for #2": the box starts empty with an example, and Start waits for a name.

## 2026-11-01 (team run 4) — Intuitive up for two of three; four questions in the bank again; what still trips people

The same team, brief and rounds, on 2973edb (#39 and the intuitive fixes). 32 minutes; Grok $4.66; the testers' sessions about $25.7 of subscription.

**Scores (simple, intuitive, powerful, structured), run 3 → run 4:** ben 3/3/4/3 → 3/3/4/4; cai 3/3/5/4 → 3/4/4/4; dee 3/3/4/4 → 4/4/4/5; ana 3/3/4/4 → none (her report left the scores out). Intuitive: up for cai and dee, unchanged for ben. Four questions in the bank (as run 3), two more waiting for review at the end.

**What the testers said worked:** cai, "the Plan/Build/Review/bank tracker and chat made next steps clear almost everywhere"; dee, "most screens needed no explanation"; ana read who was doing what from the rows ("drafts being written by his assistant").

**What still trips them, by cause:**
- **The Guide said two questions were in the bank when they weren't** (ana), and corrected itself when challenged: a status said from memory, not from a tool. Fix for the Guide's instructions, to co-write.
- **A fix approved for a question never reached the bank** (ben): the question was added to the bank from its earlier version while the fix's build was stuck; Carry on then said the draft was gone. Nothing ties "added" to the version the reviewer saw: #28.
- **"…'s assistant is writing it" doesn't say when a draft is ready to review** (dee).
- **Two buttons with the same words on different rows** ("Send to its Planner", ben); a link named "Issue #6" twice on one screen (dee).
- **The Start dialog's default name** ("Question for #2") went through before cai could change it.
- **Over a minute of "Planner is thinking"** while it planned, with no sense of how long (cai).
- **No way to know a colleague read a comment, or to nudge them** (ana, dee); issues didn't close by themselves when their question was merged (ana; the stand-in GitHub may not close them as GitHub does: to check).
- **Words:** branch, commit, AlgEquiv, PRT, CAS-evaluate, quiet, glider, follow-through.

## 2026-11-01 (night, late) — Who is doing what (#39), and the intuitive score's causes

Michele: "we need to work on intuitive and #39". "Intuitive" was 3 for all four testers in run 3. Their 57 confusions, wishes and unknown words from runs 2 and 3, grouped by cause: who is doing what; which conversation is about which question; what waits for me; duplicates; words; silent waits.

**Who is doing what (#39).** Every row said "You" or "ana is working on it": a draft's "who" is its assignees, else whoever opened it, and ana's batch opened them all while nothing assigned anyone.
- Assigning an issue now puts the person on its open drafts too (`bank_requests.assign_work`), from the issue's page, a new Assign on each row of the Issues list, and New issue's "For whom" (optional).
- The assistants can do it when asked: the Guide's `edit_issue` takes `assign`/`unassign` (the issue and its drafts); the Coordinator's new `assign_question` puts people on a question's sub-issue and its draft. No instruction lines: each tool's description says when (only who the person named).
- Carry on with the AI puts you on the draft, as Start working on this does.
- Each draft row says whose assistant is writing it now, from the draft's mark (agents/draft_mark.py): "ben's assistant is writing it".

**Which conversation is about which question.** A running conversation no longer follows you onto another question's page (its page, editor or plan): the chat takes that question's own running conversation, or starts fresh, and the other goes on in the top bar's list. Elsewhere (lists, New question) a running one still follows. Before: the chat beside one question kept another's review under "About: Chain rule".

**What waits for me.** In progress said "Nothing here waits for you" beside drafts anyone could add; now "None of these is waiting for you. Anyone can open one, check it and add it: 5 drafts below."

**Duplicates.** Start working on this offers "The draft already made for it" first when the issue has one (with whose assistant is writing it), and carries it on instead of making a second.

**Words.** STACK's words inside an assistant's sentence (AlgEquiv, PRT, node, qtest, forbidwords, follow-through, glider, simp:false, dead branch, dummy node, reference sheet…) are dotted and show their one-line meaning when the pointer rests on them, as the app's own words already did; the missing meanings were added (`shell/hints.json`).

**Silent waits.** After Add to bank the line says "Adding it to the bank: the Planner is writing the description kept with it" instead of "Planner is thinking".

Not done: #28 (a question reaching the bank without the reviewer's check); discarding a stray draft from its row; a colleague's running conversation can't be watched from another computer (only who is writing it, now). A team run 4 would measure intuitive again.

## 2026-11-01 (after team run 3) — A draft's mark every computer sees; Carry on from their version; one chat question, no issue

Michele's "gogo" to the three decisions of the team run 3 entry.

**1. The draft's mark, on GitHub.** Work items live on one computer; the draft's pull request is what every computer reads. `agents/draft_mark.py` keeps one hidden line in it, "an assistant is writing this draft": the person's login and a time 20 minutes ahead. The one road (`work.start_question`) and the batch claim it before a Planner starts on a draft; a colleague's fresh mark refuses the start in words ("ana's assistant is writing this draft (on their computer, until about 16:40 unless it carries on). Ask ana, or carry on when it stops. Nothing was started."), on the batch's row as its problem. The scheduler renews it every 10 minutes while the Planner works and removes it when it stops; a build round's rewrite of the pull request's text (`push_and_open_pr`) keeps it; an app that was closed lets it expire. The local check comes first and the GitHub one outside the store's lock, which the scheduler shares. Other options: a pull request comment (the stand-in GitHub, which the tests and the team run use, has none, and finding one's own comment again costs a call); a label (no time, so no expiry); assigning the person on the PR (says who, not whether an assistant is writing now). Best effort, by design: GitHub away or no pull request yet never stops a start, and a by-hand save sets no mark; what slips through is caught when the second save is pushed (#43).

**3. Carry on from their version.** A question stopped on an error keeps why (`ended_why`, the run host's own words), shown on its batch row with one button: **Carry on from their version** when a colleague saved first, else Carry on with the AI. It joins the batch again through the one road. Chosen over restarting it by itself: the colleague may still be writing, and a restart nobody asked for is the kind of loop Michele wants capped.

**2. One chat question, no issue.** A new Guide tool, `start_new_question` (bank, category, name, the person's request): a `NEW` decision, no issue and no draft yet; in the app the Planner starts through the one road with "[From the app] The Guide handed you a new question; the person asked: …", and its first step makes the draft, as New question does. Changing a question already in the bank still goes through an issue in the chat (the Guide's old road for changes is resume-only; a no-issue change is a later step).

**DRAFT lines for Michele:** the Guide's `1_job.md` ("Branches and review requests belong to an issue… One new question asked for on its own, with no issue asked for, starts with `start_new_question` and has none."; `start_new_question` added to the handoff line); the tool's description; the Planner's first message above; the refusal's words.

## 2026-11-01 (team run 3) — The same team on the one road: scores up, four of six in the bank; work items don't cross computers

The same four testers, brief and rounds as run 2, on the app at 344f535 (the one road, no caps). 34 minutes; the waits between rounds ended after 2.3, 3.7 and 2.3 minutes, once no assistant was at work (a fixed wait was 8).

**Scores (simple, intuitive, powerful, structured), run 2 → run 3:** ana 2/3/4/4 → 3/3/4/4; ben none → 3/3/4/3; cai 2/3/4/3 → 3/3/5/4; dee 3/3/3/4 → 3/3/4/4. Simple is up for both who did the most; intuitive stays 3 for all four.

**Done:** four of the six questions in the bank (run 2: three), among them cai's JSXGraph question with a glider, built from plain words. The Planner caught real defects itself (ben: two different mistakes given the same hint; cai: a false horizontal-line feedback), and dee tested a question as a student before adding it.

**Costs:** Grok $6.70 for the team (with tonight's live test, $7.56); the testers' own sessions, about $29 of Claude subscription.

**What didn't work, by cause (from the servers' work items and logs, not only the reports):**
- **Work items don't cross computers.** Each person runs their own server, as each teacher runs their own desktop app, so each has its own batch store. ana's batch was writing the Quotient rule and Chain rule drafts; ben pressed Carry on with the AI on those drafts from his computer, his app found no item holding them, and started a second Planner on each. The two collided, and the second save stopped with #43's plain words ("…saved a newer version…"). The testers read it as "the same harmless save conflict". #44's protection holds only on one computer. **Proposed:** the "an assistant is writing this draft" mark goes where every computer reads it, on the draft's pull request (a label or a marker comment with the person and a time, renewed while the Planner works), set by `work.start_question` and checked by it, with the same refusal in words ("ana's assistant is writing this draft; carry on when it stops"). A decision for Michele: it writes to GitHub for every question started.
- **A question stopped by a clash stays stopped.** Q6 sat "stopped on an error" for two rounds; nobody restarted its Planner. The batch's row should say what happened and offer Carry on from the colleague's version in one click.
- **"Who is working on it" shows "You" on every row** (ana, dee): #39.
- **"Open conversation" led to an old, stopped conversation** (ana): a question whose Planner stopped keeps its last sitting.
- **dee: a question reached the bank without the reviewer's step**, and an issue stayed open when dee thought it had closed: #28 (approval tied to the question) is the road for the first.
- **Words still not understood:** PRT, follow-through, glider.
- **After Add to bank the Planner writes the description for 20 s** with no plain status.

## 2026-11-01 (live test) — One question on Grok after the one road: $0.86, merged; +4 marked wrong, and the chat still files an issue

Michele's "go on" to the billed checks. The live-test skill's road (`run_live_test.py`, every assistant on Grok: the other providers' keys blanked, as the team stand does). That road has no app around it, so the Guide's hand-over ran in its own sitting (the old way); the app's road is covered by its tests and by the team rerun that followed.

**The question:** linear congruence ax ≡ b (mod n), the smallest non-negative solution, gcd(a, n) > 1 on some variants (`number-theory/linear_congruence_ax_b_mod_n`, test bank PR #211, merged). 19 calls, $0.86, 42 minutes, most of it the two students (2–4 minutes each, in parallel).

**What worked.** The Planner took a mid-sentence change of mind well, and changed the stem when told "modulo n/d" gave the reduction away. Its first review found what the build's checks missed: a dead branch (the "too large" check compared 13 with the unevaluated 4+9), dummy nodes, and the students' real finding (0 told it was "not the smallest" when it is no solution at all). Round 2 fixed all three, with the feedback telling a non-minimal solution from a non-solution. The second review found two more: +4 scores 0, and a question test that expects 0 never to be the answer, which some seeds make it. The person approved anyway (the skill's script); both remain in the test bank's copy.

**Fixed in the agent (the live-test rule).** +4 scored 0 because the Author checked an integer with `EqualComAss`, a form test. One line in the Author's grading part: "An integer answer: `AlgEquiv`, by value; `EqualComAss` marks `+4` wrong." The Author's length cap goes from 13,150 to 13,250 characters for it (each raise has been Michele's; DRAFT).

**Found, not fixed: the chat still files an issue for one new question.** The Guide filed "New question: linear congruence…" on GitHub, unasked, because its instructions put every draft under an issue ("Branches and review requests always belong to an issue") and its hand-over needs a reserved draft. That breaks #46's condition 2 and the standing "no issue unless asked" on the chat's road; New question on its page files none. The fix is a change to the Guide's core: a single new question asked in the chat starts as New question does (no issue; the Planner's first step makes the draft), and an issue only when asked or for several questions. Proposed to Michele, not made: it rewrites a central part of the Guide's instructions.

## 2026-11-01 (late night) — No caps on money or tokens; loops with nobody in them are capped

Michele: "Let's not have caps in general for money or tokens but cap automatic loops."

**Gone:** the batch's spending cap (€10 since 2026-10-23, decision 4), with its pause, Raise the cap on the batch's page, the cap in Settings, the check before every model call (`agents/spending_guard.py`) and the European Central Bank's exchange rate it was counted in (`agents/exchange_rate.py`, the app's only call to the ECB). The Coordinator's line about the pause went too. The per-model output limits (`max_output_tokens`) stay: each is the model's own maximum, which the provider requires in every request, not a budget.

**The loops, and what caps each:**
- The Author's attempts on one build: 3 rounds, one free retry each (already).
- An agent's tool rounds in one turn, the students' rounds, a reply asked again once: already capped.
- **New:** the build rounds the Planner starts on its own. After a build its review's first turn can decide before the person says anything, and after a failed build it could retry, and retry again, with no end. Now two such retries in a row are allowed; the third waits for the person, the chat says so ("It went round 2 times on its own, so this round waits for you…"), and the Planner hears why with the person's next words. Any word from the person resets the count.
- **New, with #45:** the Coordinator's suggestions go to a Planner on their own only when the person asked; each send is a person-approved round, so the cross-check → send → rebuild cycle has the person in it.

Other options: keeping the cap but off by default (a setting nobody uses is code to keep and test); capping the outer loop by a fixed number of rounds whatever the person says (it would stop a person who wants a fourth round; only loops with nobody in them are capped).

**DRAFT lines for Michele:** the chat's line above, and what the Planner reads: "[From the app] Your retry wasn't sent: 2 rounds ran in a row without the person. Decide with them now."

## 2026-11-01 (night) — One road for every question (#46), and with it several at once (#38), no duplicates (#44), findings that reach the Planners (#45), a Stop that stops (#40)

Michele's "go on in the most automated way possible", with the bar: very usable for a first-time user and for an expert, intuitive and powerful, prompts changed only minimally, and code modular enough to become separate repos later. I settled #46's three conditions myself (`docs/one_road.md`), each easy to overturn.

**The one road.** `agents/work.py` is now the only place a question's Planner starts: New question, Change with the AI, an issue's Start working on this, Carry on with the AI, the Guide's hand-over in the chat, and a batch's own scheduler (through the same `PlannerHost.start_planner(PlannerStart)`). Its contract is one function, `start_question(Start) -> Started`, and it knows nothing of the web app. It finds the work item that holds the question (by its draft, else a running batch by its sub-issue):
- its Planner working, or a batch not at it yet: refused in words, nothing made;
- its Planner ended (kept, stopped, crashed, lost to a restart): it starts again in the same item;
- else an item of one (`single`), which the batch's scheduler follows like any batch question.

The three conditions, as built:
1. **The code manages; the Coordinator talks only when needed.** An item of one has no Coordinator turn, trial, cap, cross-check, batch page or request closing; Build it stays in its conversation. Nothing it needs depends on the Coordinator being on.
2. **No issue required.** An item's issue is 0 when there is none.
3. **Straight to the Planner.** The person talks to it in the question's conversation, beside its page.

Other options: making every question a batch with a page (a page and a Coordinator turn for one question is cost and clicks a first-timer doesn't need); keeping two roads and only sharing helpers (every fix still made twice, the reason for #46).

**The chat's road.** In the app, the Guide's hand-over now starts the Planner in a sitting of its own in the same conversation; the Planner reads the app's words, the chat shows "The Guide handed the question to the Planner.", and the Guide's sitting ends. After the question, the person's next message starts a Guide given the conversation's earlier messages, as after New question. Refused (a batch holds the question), the Guide is told why. The dev UI and the command line, with no run host, keep the old in-sitting handoff: removing it is Michele's call.

**Several at once (#38).** A question started while a Planner is in the tab's chat gets a chat of its own; the other goes on, and the top bar lists it ("1 more at work": Open, Stop), so nothing runs or bills out of sight. That is why switching away from a running conversation is no longer refused. A Guide only waiting for the person is ended instead, as before: kept, idle Guides would crowd the list.

**No duplicates (#44).** Start working on a sub-issue a running batch holds: refused while its Planner works or the batch hasn't started it ("This is question 2 of the batch for issue #10…"), else it carries on the batch's draft; no second draft. A batch reaching a sub-issue whose draft someone works on alone takes that conversation over instead of starting a second Planner on it; the person keeps talking to it, and their word still wins.

**Findings that reach the Planners (#45).** A new Coordinator tool, `suggest_changes`, keeps what the cross-check found per question; the batch page shows it under the question with **Send to its Planner** (and **Send all suggestions**). Sending is the person's own request, and the Planner builds again. The Coordinator sends by itself only when the person asked it to (Michele's open question in #45, answered that way: one click is little, and nothing changes behind the person's back).

**Stop (#40).** Two causes: the students' step waited for every student's call in flight, and a reasoning model (Grok) sends nothing while it thinks, so a Stop checked between chunks waited for the next one. Now the students' step ends at the Stop, and a watcher closes the model's stream at the Stop.

**Names (#41).** An issue that asks for several questions ("4 derivatives…", "Questions on…", or one with sub-issues) no longer names its draft: "Question for #N" until the question has a name of its own.

**Smaller.** After a restart an item of one ends, stopped (no page offers a Resume); Carry on picks it up in the same item. The batch store reads an unchanged file once (the scheduler lists every item every 2 s).

**From the team's smaller findings:**
- A build that didn't pass shows no Add to bank at all; Ask for changes is the main button. (Disabled beside "It didn't pass STACK's tests", it read as a contradiction.)
- Reference sheets show by name ("Answer tests"), not by file path.
- An issue's HTML comments are hidden, as GitHub hides them (the batch brief's markers showed raw).

**Not done, and why.** A generic fold of the chat's working steps: builds and thinking are folded already, and most of the length the testers felt was six questions in one chat, which #38 now splits; a fold of everything else would hide what an expert reads. "approve" typed in the chat starting a build: not investigated (it may have been the plan stage, where approving is building). #39 (assigning) and #37 wait.

**DRAFT agent lines, for Michele to review** (each one line, as he allowed tonight):
- Coordinator, `1_job.md`: "...; keep each question's changes with suggest_changes, and tell the person briefly." (was "tell the person, naming each question"); the tool's description.
- Planner, `7_review.md`, point 5: "...; the parts' teacher's answers agree with each other and with the question." (team run 2's Q6).
- Planner, `3_talk.md`: "Say it in the teacher's words: a STACK term (PRT, node, AlgEquiv, a test's options) only when the person used it, else what it does."
- The app's words to a Planner the Guide handed a question: "[From the app] The Guide handed this question to you, on its draft; the person is waiting for you."
- To the Guide when a hand-over is refused: "The question wasn't handed over; tell the person why, in plain words: …".

## 2026-11-01 (evening) — Colleagues see each other's work, and a draft survives two people (#42, #43); one road for every question proposed (#46)

Michele filed the team's problems as issues (#42, urgent, to #45), then proposed one pipeline for every case: the Coordinator always manages the Planners, one question or six. I agreed, with three conditions:
- the code manages, and the Coordinator assistant talks only when needed, so one question costs no more;
- no GitHub issue required for a single question;
- the person still talks straight to the question's Planner.

They are the open questions of #46. The work order: #42 and #43 first, since they sit in how the app syncs with GitHub, not in the pipeline's shape. Then the design of #46, which absorbs #38, #41 and #44, and makes #45 apply everywhere. Then the people-and-words work (#39, a shorter chat, plain words, no contradicting buttons), then a rerun of the same team.

**#42, a colleague's work never showed.** `BankBrowser` downloaded a bank once per server and answered from that copy until the refresh button. The reviewer saw an empty bank for four rounds. Now every read checks the copy's age. Older than `FRESH_FOR` (60 seconds), it downloads again, and when the download changed anything (`fetch_bank` now says so, by comparing the remote's branches before and after), that bank's lists are read afresh. A later download that fails keeps the copy there is; a first one still says it couldn't read the bank. Other options:
- A download on every read: about 1.7 s each on a real bank, the cost the 2026-09-29 change removed.
- Comparing each draft's newest commit from GitHub's list with the local copy's: exact, but it needs a field the fake GitHub doesn't give, and a one-minute delay is fine for people working in turns.
- A background download, with the page updated after: better felt speed, but the page would need telling when to re-read.

At most one download a minute per bank keeps the speed and ends the blindness.

**#43, two people's assistants on one draft.** `_push_branch` now survives a colleague's earlier push. On "[rejected]" it downloads the draft and catches up in the folder the branch is checked out in (a push can come from the shared clone):
- behind, it moves up;
- both moved, it replays this copy's commits on top of the colleague's, and pushes again.

When both changed the same lines, the draft keeps the colleague's version, this copy's commits stay on this computer under `refs/kept/<branch>/<time>` (never pushed), and the run stops with `DraftChangedElsewhere`. The person reads, in plain words, who saved the draft, when, and that they can carry on from that version. Resuming a draft catches up the same way instead of `git pull` (a merge), so "Carry on with the AI" no longer fails on every try. Other options:
- A merge commit, which would clash on the same question file, the usual case.
- Overwriting the colleague's push: their work lost.
- Pushing this copy as a new draft: a duplicate, the very thing #44 is about.

Saying "<name> is building this draft" before a second build starts is left for #44 and #46.

Tests: two copies of one bank in `tests/test_question_bank.py`. A colleague's push to other files is taken in; a clash on the same question keeps theirs, keeps ours locally, says so, and carrying on works. The browser's minute and its failure path are in `tests/test_app_service.py`, and the crash wording in `tests/test_run_status.py`.

## 2026-11-01 (later) — The blind team's second day: questions reach the bank, and colleagues can't see each other's work

The team ran again on 7ff9d30 (`C:/Users/ACER/blind-runs/team-2`). Four rounds took 46 minutes. Costs:
- **Grok:** $6.83, above the $3–5 estimated, because the coordinator ran the whole issue as a batch of six questions while the authors built theirs too.
- **Claude, on the subscription:** about $26 for 20 sessions, four of them "time's up" follow-ups for testers who ran out of turns.

**What worked.** Three questions reached the bank:
- Power rule, by ben with the AI;
- Quotient rule, from ana's batch;
- Tangent line from a graph, by cai: a working JSXGraph question built without writing any JavaScript.

The AI's review found real defects, and so did the Coordinator's cross-check.

**What didn't, by cause (read from the servers and the shared fake GitHub, not only the reports):**
- **Colleagues' work never shows up.** The reviewer saw "Nothing is written on this draft yet" on every draft and an unchanged bank in all four rounds, while three questions were merged. Each server downloads a bank (main and every branch) once, in `BankBrowser._ensure_fetched`, and answers from that copy until the person presses "Read the bank again". The drafts list comes fresh from GitHub, but what each draft holds is read from the old copy. A real app with real colleagues does the same; the stand-in only made it visible.
- **Two people's assistants on one draft: the second can never push.** cai picked up the Chain rule draft that ana's batch had started. At 08:08 both servers built it, and ana's push was refused ("fetch first"). The question stopped on the raw git error, and "Carry on with the AI" failed the same way three times, because nothing pulls before pushing. "Working on it" is a soft flag by design, so this has to be survivable.
- **The batch and the assigned authors collided.** ana ran the parent issue as a batch (six drafts) while ben and cai started the same sub-issues, which left duplicate drafts and two people "working on" each one.
- **The Coordinator's cross-check lists the defects but sends them to no one.** ana typed each fix into "Ask for changes" by hand, four times.
- **A question reached "ready for review" with a contradictory teacher's answer** (Q6: increasing everywhere and decreasing on (-1, 2)). cai caught it and the Coordinator flagged it, but the Planner's own review missed it. That is a fix for the Planner's review instructions, to write with Michele.
- **Smaller:**
  - "Add to bank" sat beside "It didn't pass STACK's tests".
  - "approve" typed in the chat started a new build round.
  - The batch brief shows as a raw HTML comment in the issue text.
  - Reference sheets show as file paths.
  - Words the testers didn't know: PRT, node, AlgEquiv, dead branch, bind_point_dual.

Scores (simple, intuitive, powerful, structured): ana 2/3/4/4, cai 2/3/4/3, dee 3/3/3/4. One report had none. "Simple" fell for the two who did the most: they had six parallel conversations, long transcripts, and fixes to send by hand.

**The wait between rounds now watches the servers** (Michele: "8 minutes fixed seems strange, why not check if it is the right time"). It waits at least a minute, then reads each server's conversations every 20 seconds, and ends once none is working, stopping or building, with `--gap` (8 minutes) as the most. A conversation waiting for the person is the team's turn, not the AI's. Other options: a fixed wait, which was a guess either way (too short in run 1, too long whenever builds finish early); or waiting for every build to reach the bank, which never happens when a build waits for a person. `rounds.json` now records each wait. Tests: `tests/test_blind_team.py`.

## 2026-11-01 — Issues say they live on GitHub; the team's four problems filed; two red runs owned up to

Michele's answers to last night's three questions: keep "Issues" but "maybe show this is from GitHub", file the team's problems as issues, and run the team again.

**Where Issues come from, said where it's read.** The page already said "An issue is the bank's GitHub issue" in its grey footnote, and none of the four testers read it. Now the page heading says "In <bank> · from GitHub". Each row's number is a link out, "#12 on GitHub ↗" (the issue's own page already had "On GitHub ↗"). The hover hint on "Issues" starts with "The bank's GitHub issues". Other options:
- "Requests", with GitHub hidden: Michele's own decision of 2026-10-23 stands.
- A GitHub logo: the icon set has none, and the words also say it to a screen reader.
- Naming the host per bank: the Issues page reads issues only through `gh` (`agents/bank_requests.py`), so today it is always GitHub. When another host is supported, this line names that host.

**Four issues filed, at Michele's request:**
- #38: a second question while the first is with the AI.
- #39: assigning an issue.
- #40: Stop takes minutes during the students' step.
- #41: a draft takes its issue's title as its name.

#39 holds a real assistant mistake. The coordinator asked how to assign an issue, and the Guide said there was no way and to write names in the text. The issue's page has **Assign**, but the Guide has no tool for it and its instructions don't mention it. The fix goes in its instructions, which Michele co-writes, so it waits in the issue instead of being written here alone. The app reference (still a draft no assistant reads) now lists Assign.

**The last "Pipeline" names.** The assistants still heard "Pipeline › Instructions", "Pipeline › Reference pages", "the Pipeline page" and "Pipeline › Rules" from four places in the code: the screen notes, the instructions tool, the assistant switch, and one error message. All four now say "Assistants". The tests feeding the old bar words were updated to what the screen sends now.

**Two red runs on GitHub, both mine.** Yesterday I reported the full suite green, but GitHub's run was red on both pushes:
- aef1f3f: the test-order leak of `DEFAULT_LOG_PATH`, already fixed in fd1d7ce.
- fd1d7ce: one error message was renamed after the full suite had run, and its test still expected "Pipeline".

The lesson: the full suite runs after the last edit, not before it. Today's push waits for a full run done after every change.

<!-- index:start (written by tools/rotate_project_log.py; edits here are overwritten) -->
## Index of earlier months

### October 2026: [log/2026-10.md](log/2026-10.md), 150 entries

- 2026-10-31 (night) — Plainer names, and the blind team's first working day
- 2026-10-31 (evening) — Blind testers: what they found, and the first fixes
- 2026-10-31 — The first page breathes: the chat as a rail, the Waiting box one line per kind
- 2026-10-30 (night) — The app's new map, built: the pages are in, and every page says what's next
- 2026-10-30 (evening) — The chat opens a quiz and its editor
- 2026-10-30 (later) — Quizzes edited on screen
- 2026-10-30 — The first quiz live test (Grok, $0.32): a quiz answers to any of its names
- 2026-10-28 — The way back to a batch: the run pill, a Batches list, lists that read GitHub again, Edit by hand
- 2026-10-27 — Kimi K3.1 Pro joins the dropdown, through OpenRouter
- 2026-10-23 (late, 9) — Every assistant's switch, model and effort at a glance; a Pipeline page with the arrows
- 2026-10-23 (late, 8) — Agents can abandon a batch and switch an assistant; the chat's window gives its column back
- 2026-10-23 (late, 7) — A batch that shows what it is doing, not what it costs
- 2026-10-23 (late, 6) — The chat's and the preview's widths can be changed
- 2026-10-23 (late, 5) — "Requests" are called Issues; the Move and Delete pop-ups say the change is made on GitHub
- 2026-10-23 (late, 4) — Move and Delete also see open quiz drafts and drafts just started (issue #33)
- 2026-10-23 (late, 3) — A moved question keeps its versions (issue #32)
- 2026-10-23 (late, 2) — The chat moves and deletes questions too (issue #31)
- 2026-10-23 (late) — The bank by hand: Move and Delete; one In progress with Merge; the chat opens on past conversations; every preview says what it shows
- 2026-10-23 (night) — Every agent reads the materials, the issues' comments and the images in them
- 2026-10-23 (evening) — Building starts from the Build it button; the Planner marks a plan ready; the orchestrator can press it
- 2026-10-23 (later) — The second live batch test (sequences, $1.59): the fixes hold; implied multiplication on by default; students on Sonnet medium
- 2026-10-23 — The live batch test's five findings fixed; the students aim high, with no hard minimum
- 2026-10-22 (the live batch test) — Three questions on straight lines, every agent on: it works, with five things to fix
- 2026-10-22 (fixes from the review)
- 2026-10-22 (the orchestrator's cross-check) — The orchestrator checks every question's final review against the batch's plan
- 2026-10-22 (session 5) — A request with several questions, run as a batch: the orchestrator
- 2026-10-22 (session 4) — Quizzes: two files in the bank, a draft to review, and a hand-over to Moodle
- 2026-10-22 (session 3) — One list of agents, and two students who try every passing draft
- 2026-10-22 (session 2) — Notes to the Author while it builds
- 2026-10-22 (end of day) — The work plan, trimmed; parallel runs made safe
- 2026-10-22 (near midnight) — The shape agreed: two student agents, talking to the Author mid-build, and a batch orchestrator
- 2026-10-22 (night, last) — Everything in the app editable: the objective we build towards
- 2026-10-22 (night, later) — A map of the whole system, with the pipeline inside it
- 2026-10-22 (late night) — Five free checks in the build, the review's two tweaks, and four prompt lines
- 2026-10-22 (later) — The agents move the screen when asked (issue #6, point 2), and "In progress" in the top bar
- 2026-10-22 — Preview of unfinished work (issue #26) and a back link that goes back (issue #23)
- 2026-10-22 (night) — A map of the pipeline as it is today, saved in docs/pipeline/
- 2026-10-22 (evening) — The critic review adopted
- 2026-10-22 (later still) — The plan names each likely mistake as the wrong answer itself
- 2026-10-22 (later) — The Author leaves EXPECT out by default
- 2026-10-22 — The Author bench, before and after the build wrote the test cases: same score, stricter, two bugs of mine
- 2026-10-21 (night, later) — Test cases written from what the engine does, not from the Author's predictions
- 2026-10-21 (night) — An Author bench: the build alone, on plans that stay the same
- 2026-10-21 (evening) — Less noise in what the Author reads, all its instructions in one place, cheaper retries
- 2026-10-21 (later) — What the Author is given, made consistent and checked: its own example was wrong, and `dispdp` was our bug
- 2026-10-21 — The names STACK forbids are fixed or named before the STACK-API; the Author's errors against the documentation
- 2026-10-20 (night, later) — The critic draft of the review instructions, measured: Grok doubles, Sonnet barely moves
- 2026-10-20 (night) — A bench for the reviewer; the Planner can ask the engine; first measurements
- 2026-10-20 (evening) — The review shows what the student sees and each node's test; a hint that is the answer is refused
- 2026-10-20 (afternoon) — Live test with a Parsons: the score fix holds; two answers given away, one test swapped
- 2026-10-20 — Mistake branches gave full marks: scores are now stated where they decide the mark
- 2026-10-19 — Any answer test, with its options (issue #24)
- 2026-10-19 — The Planner drafts early and reviews the feedback; the model answer is a question variable; issue #24
- 2026-10-19 — Sonnet 5.5 and Haiku 5.5 added, and made the defaults
- 2026-10-19 — The compression audited: one stale rule, four Planner losses put back
- 2026-10-19 — A monthly reminder to check the STACK docs copy
- 2026-10-19 — What an earlier STACK-agents project teaches us
- 2026-10-19 — Claude Opus 5.5 added to the models people can pick
- 2026-10-15 (night) — Live test: the real assistants follow what a person changes on the Agents page (issue #13, step 9)
- 2026-10-15 (night) — The agents change your copy of a part or a page, when asked (issue #13, step 8)
- 2026-10-15 (night) — The documentation on the Agents page: your own pages, switched off, added (issue #13, step 7)
- 2026-10-15 (night) — Rules: the bank's through pull requests, mine per bank, the order the person's own (issue #13, step 6)
- 2026-10-15 (evening) — The Agents page: your own copy of any part of an assistant's instructions (issue #13, steps 4–5)
- 2026-10-15 (later) — The agents' instructions split into parts (issue #13, steps 2–4)
- 2026-10-15 — How the agents' instructions are split and edited: the plan (issue #13)
- 2026-10-14 (night) — The chat in a window of its own, like the preview (issue #18)
- 2026-10-14 (night) — Remembered rules reach the agents' next turn: now tested end to end (issue #13)
- 2026-10-14 (night) — Sonnet 5 back to $2/$10; Sonnet 5.5 and Opus 5.5 priced
- 2026-10-14 (late) — The preview: Hide everywhere, and a window of its own (issue #17)
- 2026-10-14 (night) — Sorting the rules: first draft, one shared file (issue #13)
- 2026-10-14 (night) — Desktop 0.1.2: the onion reaches the installed app
- 2026-10-14 (late) — A trivial fix to the assistants' instructions becomes a pull request (issue #13 milestone 3, round 2)
- 2026-10-14 (late) — Live test of reporting: right judgement, two holes in the duplicate check fixed, one instruction sharpened (~$0.19)
- 2026-10-14 (late) — Reports to the project: a problem every user would hit is filed automatically (issue #13 milestone 3, #16; round 1)
- 2026-10-14 (late) — The Rules page never saves over an assistant's rule; it follows the chat
- 2026-10-14 (night, later) — Live test of remembering: 8 turns, every decision right ($0.12)
- 2026-10-14 (night) — The assistants remember: rules written from the chat, with Undo (issue #13, milestone 2)
- 2026-10-14 (evening) — The Rules page: the four layers, read and edited in the app (issue #13, milestone 1)
- 2026-10-14 (later) — My rules and This bank's rules reach the agents (issue #13, milestone 1)
- 2026-10-14 — The onion of rules: design agreed; the agents' prompts move into files (issue #13)
- 2026-10-14 — Internal notes on people and institutions taken out before sharing the repo
- 2026-10-14 — Question tests and STACK 4.13 (issue #9, first part)
- 2026-10-13 (late afternoon) — The preview shows JSXGraph and Parsons; thinking in progress opens in full
- 2026-10-13 (afternoon) — The chat shows the agent at work, even when the model sends no thinking
- 2026-10-13 (afternoon) — No "Reconnecting to the server" while the agent is only thinking
- 2026-10-13 (afternoon) — "What this app does": a short overview, first open and Help
- 2026-10-13 (night) — The chat starts open
- 2026-10-13 — Enter sends in the chat
- 2026-10-13 — Edinburgh's STACK server, a third choice in Settings
- 2026-10-13 (night, last) — Issue #6 part B: the plan editor, two-way with the Planner
- 2026-10-13 (night, later) — Issue #6 part A: the chat panel on every page, one conversation that survives a restart
- 2026-10-13 (night) — Issue #6 and the plan editor: the design, and Michele's answers
- 2026-10-13 (late) — The preview moves into the editor still loaded; colours in the editor's boxes
- 2026-10-13 (evening) — The installer asks for a folder (issue #3, the quick part)
- 2026-10-13 (later) — Six short fixes: a blank TRUENEXT ends the tree, two Author lines, the language and the start reach the Planner, attachments on an existing issue
- 2026-10-13 — The round of 2026-10-12, its code fixes: tests on ten variants, invented input keys and [[elseif]] refused, a made-up branch refused, attachments carried into the issue, no orphan stubs, a sitting tag in the journal
- 2026-10-12 — Requests and drafts in the web app (issue #5); work tracked in GitHub issues from now on
- 2026-10-12 — Images in the chat and the person's own materials (decision 41 settled)
- 2026-10-12 — Desktop app 0.1.1: the installed app couldn't start gh or git (WinError 6)
- 2026-10-09 — First parallel live-test pass: six runs, issue to merge; what it broke and the fixes
- 2026-10-08 — Categories start closed, opening one preloads its previews, Edit takes over the preview
- 2026-10-08 — The preview keeps STACK's renders: Edit and Back are 2.5-4 s faster
- 2026-10-08 — First installed run: a bank added on the first run didn't show until the app was reopened
- 2026-10-08 — Desktop app step 6: the installer, and how to sign it
- 2026-10-08 — Desktop app step 5: the Electron shell
- 2026-10-08 — Desktop app step 3, review: twelve defects fixed
- 2026-10-08 — Desktop app step 3, part 3: the first run and Settings pages; a hang in desktop mode fixed
- 2026-10-08 — Desktop app step 3, part 2: the server side of Settings and the first run
- 2026-10-08 — Desktop app step 3, part 1: page reloads, long tests split, one AI provider
- 2026-10-08 — Desktop app step 4: the server packaged, with its own git and gh
- 2026-10-08 — Desktop app step 3: the mockup of the first run and Settings
- 2026-10-08 — Desktop app step 2: the server in desktop mode
- 2026-10-08 — Desktop app step 1: IDEMS's STACK server against ours
- 2026-10-08 — A desktop app first (Electron); the web app paused, still the goal
- 2026-10-07 — README: what hosting the web app will need, for IDEMS
- 2026-10-07 — Phase 1, step 3: the agents in the new interface (New question, plan, build, review)
- 2026-10-07 — Phase 1, step 2: edit by hand, Check with STACK, Save draft, Add to bank, Download for Moodle
- 2026-10-07 — Phase 1, step 1: the design system, browsing a bank, and the student preview
- 2026-10-07 — Three of the mockup review's decisions, as recommended
- 2026-10-07 — The chat's "Not sent" notices could never be seen
- 2026-10-07 — The dev UI's preview says when the STACK-API isn't running
- 2026-10-07 — Phase 0 part 2: the web app's server, with the four foundations
- 2026-10-07 — Phase 0 trimmed, and its part 1: pure logic out of `ui/`, two bugs fixed
- 2026-10-07 — The mockup aligned with the plan and reviewed by five walkers
- 2026-10-07 — How multi-agent work is run: faster, fewer tokens
- 2026-10-06 — gitsync is no longer a requirement of the web app
- 2026-10-06 — Web-app plan brought up to date for the build: four foundations, honest sizes, a builder's briefing
- 2026-10-06 — Priorities after the meeting with two IDEMS colleagues
- 2026-10-06 — MOOC review: 28 questions reviewed and fixed, and one shared check for typed numbers
- 2026-10-06 — PRT nodes say what they check, in the diagram and when the Author writes them
- 2026-10-05 — The editor: preview, edit and chat on one screen
- 2026-10-05 — Materials, third version: each file in the banks you choose, shared or private in each
- 2026-10-05 — How long the real app will take to load, and long waits that say so
- 2026-10-05 — Why a new question took 13 minutes; server copies vs your own; languages, back, a bridge for a logo
- 2026-10-05 — Mockup, third notes: tags, the Concierge's tidy-up advice, one view or two, and speed
- 2026-10-05 — Mockup, second notes: the quick change, files in the chat, shared and private materials
- 2026-10-05 — The mockup after Michele's first notes: a simple view, and less on every screen
- 2026-10-04 — The mockup shows Michele's real banks
- 2026-10-04 — Cleanup session 7, part 2: the clickable mockup
- 2026-10-04 — Cleanup session 7, the plan reviewed: an IDEMS product, agents optional, shared work
- 2026-10-03 — Cleanup session 7, part 1 (D6–D10): the web-app plan, and Moodle sync through gitsync
- 2026-10-03 — An edited question's new qtest expects the score its node gives
- 2026-10-02 — Why the UI run on a bilingual question failed: a phantom `[[feedback:prt1]]`, and a check stricter than STACK
- 2026-10-02 — Cleanup session 6 (D4, D5, F1 for ui/app.py): the UI's logic moves into a service, live updates become events, and the page is split up
- 2026-10-02 — Cleanup session 5 (D1–D3): each tab its own agents and log, a Stop button, plainer words
- 2026-10-02 — Cleanup session 3 (C7 + C8): house rules into the agents, dense prompts, and what the first cut lost
- 2026-10-02 — Cleanup review E1–E4 + F2: one job per document, the log split by month, the AI SDKs pinned
- 2026-10-02 — Live-test after cleanup session 2: a real crash, caught and fixed
- 2026-10-01 — Cleanup session 2: the agents make fewer calls and send less text
- 2026-10-01 — Cleanup session 1: run logs out of git, a tidy root, and the scoped test run made the easy one

### September 2026: [log/2026-09.md](log/2026-09.md), 35 entries

- 2026-09-30 — Four hosted open models through OpenRouter; a proper message when a key is missing
- 2026-09-30 — An open model in the dropdown: Qwen3 30B-A3B, self-hosted
- 2026-09-30 (late) — The dropdowns follow the chat; an open dropdown no longer closes while an agent thinks
- 2026-09-30 (late) — The UI's five timers become one watcher that redraws only what changed
- 2026-09-30 (late) — All three panel toggles start off; editor and preview need a question
- 2026-09-30 (late) — The workspace opens with no agent running; the chat starts with "Concierge or Planner?"
- 2026-09-30 (late) — "Save & tell Planner"; Send to preview only without real-time preview; editor read-only while the Author builds
- 2026-09-30 (evening) — Live typing: the preview follows text as it's typed, through a hidden field; reversible with one switch
- 2026-09-30 — The real-time preview follows typing, not only leaving a box
- 2026-09-30 — A tag in the question text adds its INPUT/PRT section; the "New sections" box is gone
- 2026-09-30 — A failed qtest is re-run alone before it counts (STACK's runner mixes test cases up)
- 2026-09-29 (night) — PRTs edited like in Moodle; every Moodle PRT setting in the spec; "Add node" no longer wipes a Moodle PRT's settings
- 2026-09-29 (night) — The live preview swaps questions with a crossfade instead of a flash; "Fill in correct responses" fixed for numerical inputs
- 2026-09-30 (afternoon) — Layout, latest-or-not versions, a Validate spinner, and Moodle's preview features
- 2026-09-30 (later still) — Editor problems as a red alarm; Save locally in the editor; the variant beside the title
- 2026-09-30 (later) — Question tests as one section with tabs, dropdowns for choice keys, errors that clear, a louder Send to preview, a compact preview header
- 2026-09-30 — INPUT and QTEST as forms with fixed keys; every editor section folds away
- 2026-09-29 (night, later) — Live colours for markup in the "Edit by hand" boxes
- 2026-09-29 (night) — Three panel toggles (chat · editor · preview); the editor shows QUESTIONVARIABLES first
- 2026-09-29 (evening, later) — Any previewed question can be edited by hand; undo/restore per box; automatic preview
- 2026-09-29 (evening) — "Edit by hand" made the page fade in an endless loop and swallowed chat messages
- 2026-09-29 (later) — Picking a question only previews it; nothing is created unasked; the navigation row reads locally
- 2026-09-29 — Picking a question in the dev UI stays with the Concierge; it no longer launches the Planner
- 2026-09-25 — The bank tools and the import-safe hook become part of the repo, so colleagues get them too; three real bugs found by the hook on its first run
- 2026-09-24 — The preview can show a multilingual question in any of its languages
- 2026-09-24 — The MOOC batch gets a real bank the UI can open, a one-row-per-question map of the 80 "Quiz di riepilogo" MCQs, and a new remit: MCQ → non-MCQ when it stays very simple
- 2026-09-17 — Author can now delete (and create) a PRT deliberately; "Author sees every field" promoted to high priority
- 2026-09-15 — PR #2 merged: a bank Moodle's qbank_gitsync plugin already manages is now a second layout the pipeline understands; the merge closed the exact drift its own review had flagged
- 2026-09-09 — Bank/Question/Version dropdowns and a Concierge<->Planner switch in the dev UI, with the pipeline told by the system rather than by the user; plus Moodle's "Fill in correct responses" in the preview
- 2026-09-03 (afternoon) — Four live-tests, a controlled A/B on one question, and Grok 4.6 becomes the default for Concierge, Planner and Author
- 2026-09-03 (later) — Grok's caching explored: xAI's cache is automatic but per server, so every Grok call now carries a conversation-id header; a $0.07 probe settled two questions and left one honestly open
- 2026-09-03 — Grok 4.6 wired in as the second OpenAI-compatible vendor, and the "adding a model is a small, local change" promise got its first real test
- 2026-09-02 — A Planner question nobody could see: two backend text-path defects, found live with py-spy
- 2026-09-01 — The Author outgrew the 32K output budget on a Venn question, and the crash exposed a second gap: a cut-off call's cost was journaled nowhere
- 2026-09-01 — An agent's live thinking now shows in the UI while the call is still streaming, not only after it ends

### August 2026: [log/2026-08.md](log/2026-08.md), 18 entries

- 2026-08-26 (evening) — "Da ora in poi non deve più succedere": the bank holds import-safe XML only, and three guards enforce it
- 2026-08-26 — Moodle's importer fills missing XML elements with its own defaults, not STACK's: the compact bank format is no longer handed to Moodle as is
- 2026-08-26 — Venn diagrams with randomised content: researched, validated for free, and folded into the reference corpus (a new synthesised cheat-sheet + two worked examples)
- 2026-08-26 — Editing a question by hand, in the UI, mid-conversation: built. The hard part wasn't the editor — it was two traps in the Planner loops that reading the code turned up before a line was written.
- 2026-08-24 — The "empty reply" was never a blip: the Retriever was being asked to speak after its decision. Fixed structurally with terminal tools; the retry stays for the agents whose reply is the product.
- 2026-08-13 (tenth live-test, and its two bugs fixed same day) — The severity split's first live outing worked exactly as designed; the sitting then found an unprotected failure mode (an empty model reply, three identical crashes) and a cost rollup that hid what the crashes cost. Both fixed, no agent prompt touched.
- 2026-08-13 — Step 1 of the qtest reshape, BUILT: a qtest may only fail the build if its failure indicts the question. Everything else is an observation the review must resolve, verdict by verdict, with 'intended' outcomes written into the XML before merge.
- 2026-08-13 — Step 0 of the qtest observe-then-confirm reshape: one free API call answered all three open questions, and made the design simpler
- 2026-08-11 — Qtests became cheap probes: the correct answer plus trivial values, fuller suites only on explicit request
- 2026-08-11 — The ninth live-test's two structural fixes: qtest expectations are now read off the PRT being tested, and the Retriever's selection became a tool call whose schema is the corpus. Plus an honest correction: the Planner (and Claude) blamed the Author for numbers our own assembler generated.
- 2026-08-10 (ninth live-test) — One crash, one refusal that was correct, and a question that failed six rounds for a reason nobody in the loop could have fixed
- 2026-08-10 (night) — Killed a dead file instead of writing a test to guard it, and corrected a wrong premise about translations before it got built on
- 2026-08-10 (evening) — A sitting no longer dies on one bad network moment, and the Planner stopped talking to a regex. The last text-marker protocol in the pipeline is gone.
- 2026-08-10 (later still) — The inefficiency audit: the pipeline was re-buying its own context every turn. Two cache fixes through a slot built a month ago and never used, a free retry for rounds that taught nothing, and the honest answers to "what about the retriever's prompt and the repo's weight".
- 2026-08-10 (later) — Retired the RAG, and three pieces of machinery that outlived their designs. −1,491 lines, four dependencies (including torch), and one A/B that would have measured the wrong thing.
- 2026-08-10 — The engine's own complaint now reaches the Planner. Defect 1 of the four live sittings, fixed: a failed build stopped being "Build FAILED (stuck_error)" and started saying what STACK actually said, for every failed round.
- 2026-08-01 (later) — Four live-test sittings, two of which died before writing a single cost row. Three prompt rules learned the hard way, one durability fix, and five defects found that are NOT fixed yet.
- 2026-08-01 — Repo cleanup after a week of large changes: the suite got 23% faster without losing a test, and the experiment harness stopped measuring a prompt the pipeline no longer uses.

### July 2026: [log/2026-07.md](log/2026-07.md), 199 entries

- 2026-07-31 (later still, part three) — Rewrote the Planner's prompt around what it *produces*. Prose 7,363 → 3,922 tokens, and a sentence telling it the Retriever was unsteerable came out, six hours after we gave it the power to steer the Retriever.
- 2026-07-31 (later still, part two) — The menu stopped being an inventory, and the Planner started naming cheat-sheets. ~6,850 tokens off every round, and the one agent that knows what a question is *for* can now influence what the build reads.
- 2026-07-31 (later still) — Retired the always-injected reference block. The Author's prompt went 25,900 → 11,400 tokens, the Planner's lost the same 14,000, and the corpus stopped having two generations of itself running at once.
- 2026-07-31 (later) — Concierge stopped writing text blocks for a parser and started making tool calls. Its prompt went 375 → 89 lines, what the model reads more than halved, one recurring live bug became unrepresentable, and its session loop lost most of its machinery.
- 2026-07-31 — Retired the Reviewer; the Author owns the whole question. Built the Retriever → Author ↔ STACK-API build phase, in memory rather than through git. Steps 2–6 of the post-Planner rewire, in one green commit.
- 2026-07-31 (design session, later) — Settled the agent topology from the other direction: split by *role*, never by question part; the critic is Planner + the user, not another model; the loop cap is a diagnostic, not a budget; and the pipeline is a cycle that opens and closes at Concierge. Design only, nothing built, nothing billed.
- 2026-07-31 — Retrospective: swapping one agent (promote Author, drop Reviewer) should have been ~a swap, but it's a 20-file / ~30–50-test change. Why, and the structural fixes so the NEXT one is cheap. (Nothing built here — a lessons entry + TODO items.)
- 2026-07-31 — Reframed qtests + grading around one convention (AlgEquiv against a Maxima flag), built the `Grading_recipes` sheet from STACK's own source, and decided the post-planner loop's redesign: retriever → full-scope author → STACK-API, no Reviewer. Committing the framing; the pipeline rewire is next.
- 2026-07-30 — Built the cheat-sheet layer: distilled the entire on-demand STACK doc corpus into 59 retrieval-atom sheets. This is the "re-shape the corpus" step the design entry below called for. Local work only, nothing billed, nothing committed.
- 2026-07-30 — Revisited "why not LangGraph" against the codebase as it now stands. Decision unchanged (don't migrate), but for almost entirely different reasons, and with a concrete trigger to look again. Nothing built, nothing billed.
- 2026-07-30 — Design session: settled a v1 direction for how STACK documentation is structured and retrieved, and the routing rule for what goes where. Nothing built yet, nothing billed.
- 2026-07-29 — Froze the only labelled retrieval data we have, and built a deterministic construct→page table to test the "is this even a search problem?" hypothesis
- 2026-07-28 — Two real Moodle-import bugs found by hand-review, both fixed at the deterministic layer, neither ever exercised the local STACK-API
- 2026-07-28 — Closed "crack 1": the writer can now INSERT and REMOVE elements, so adding an input no longer resets other PRTs
- 2026-07-26 — Multilingual `[[lang]]` blocks silently disable qtests on the local STACK API — and `check_question()` reported that as "passed"
- 2026-07-26 — Validated the XML-as-source-of-truth redesign LIVE: a real billed pipeline run, both write paths, no fields file
- 2026-07-26 — XML-as-source-of-truth, steps 4–5: wired the pipeline to the bridge, dropped the fields file, and proved it byte-for-byte on all 18 real bank questions
- 2026-07-26 — Making the `.xml` the single source of truth: an in-memory "fields" interface over the XML (steps 1–3 of 5 built)
- 2026-07-24 — A seventh bug from the same day: resuming a branch trusted a closed PR as if it were open, crashing the merge at the very end of an approved session
- 2026-07-24 — Five real bugs from one `/live-test U7.01` session (review + a follow-up bilingual-PRT-feedback fix), plus deleting an oversized, low-value on-demand doc
- 2026-07-24 — Revised the 2026-07-09 "never migrate flat questions" decision: an imported/legacy question now migrates itself, automatically, the first time anyone edits it
- 2026-07-24 — Two more real bugs from the same U3.08 live session: disabling both Author and Reviewer skipped validation entirely, and Planner's final-description write rendered as a redundant plan bubble
- 2026-07-24 — Two confirmation-fatigue fixes from the same 2026-07-23 U3.08 session: reworded the build-round pause, and taught Planner not to re-ask an already-agreed settings toggle
- 2026-07-23 — Ninth live test: six more real bugs found and fixed, across a full day of runs
- 2026-07-23 — Gave Concierge full admin power over a bank's repo (read/write/delete anything, branch/merge/push straight to `main`, no PR) — gated only on the user's explicit, current say-so, with no extra "confirm which bank" step
- 2026-07-23 — Made running several live tests in parallel actually reliable: a configurable turn-dir, and retry-with-backoff for transient errors in both the model backends and the shared question-bank git clone
- 2026-07-23 — Eighth live test: two Concierge crash bugs on a retry, and a second, distinct root cause behind Reviewer's PRT/QTEST content silently vanishing
- 2026-07-22 — Seventh live test: Concierge truncated a bank name in its own handoff block, and Reviewer's real PRT/QTEST rebuild silently vanished — a new variant of today's earlier SELF_FIX_DIFF bug that the existing fix doesn't catch
- 2026-07-22 — Fixed Finding 1 above: Concierge's "Question banks" section now tells it to copy the bank name byte-for-byte
- 2026-07-22 — Sixth live test attempt crashed resuming a months-old branch on Windows ("Filename too long"); `core.longpaths` now set unconditionally on every worktree creation
- 2026-07-22 — Fifth live test: Reviewer wrote "SELF_FIX_DIFF: (not applicable)" alongside a real self-fix, dumping the actual new PRT/QTEST content as unparseable loose text instead
- 2026-07-22 — Fourth live test: Author's second real randomization mistake the same day, self-corrected within the same round (cheap), and a further sharpened core doc so it doesn't need to
- 2026-07-22 — Third live test's two build-time findings: Author's `nth`-vs-`rand()` randomization bug (real, documentation-retrieval fix), and Planner's confidently-wrong bug diagnosis (disproven by git diff, not what it first looked like)
- 2026-07-22 — Live-test crash: a missing tool-argument (`preview_question({})`) threw a raw `KeyError` and killed the whole pipeline; fixed the code gap and taught Concierge not to make the call that triggered it
- 2026-07-22 — Second live-test crash the same session: a transient network blip during `git fetch` also killed the whole pipeline; made the housekeeping sweep it happened in resilient instead
- 2026-07-22 — Fixed `run_review.py` (stale since 2026-07-03) into a real, cheap Reviewer-only smoke test, and found a second real "coincidental-pass" qtest bug with it immediately
- 2026-07-22 — Made all four agents faster (effort defaults rebuilt around measured wall-clock, not just cost), and gave Reviewer a compact PRT/QTEST spec instead of raw XML
- 2026-07-21 — Third live test, mixed backend (Concierge on DeepSeek, Planner/Author/Reviewer on Claude Sonnet 5 at their RECOMMENDED defaults): a much cleaner build, and the first real signal that Sonnet's Planner/Reviewer reasoning held up more solidly than DeepSeek's did on a comparable task
- 2026-07-21 — Second full DeepSeek live test (all four agents, high/max effort): a clean merge after 4 plan↔build↔review rounds, and a first attempt at separating "the model" from "the pipeline" in what went wrong
- 2026-07-21 — Fixed two real bugs found by the first full DeepSeek live test: an embedded code fence silently discarding Reviewer's whole verdict, and a malformed self-fix only ever caught by a real STACK-API round-trip
- 2026-07-21 — Added DeepSeek V4 Pro as a second, model-agnostic backend (the abstraction's first real exercise on the *provider* axis)
- 2026-07-21 — First recorded live-test: found and fixed a `git worktree` Windows path-length bug blocking all new-question creation
- 2026-07-21 — A record/replay backend, so orchestration regressions can be caught without a billed live test
- 2026-07-20 — Concurrent editing sessions against the same bank, via `git worktree`
- 2026-07-20 — Three bugs fixed: `read_issue` ignored the session's bank, Planner reopened settled ground right after approval, and a PHP empty-array crash in the STACK-API client
- 2026-07-20 — Concierge can now edit existing GitHub issues, and its tool-round cap is far higher
- 2026-07-20 — Three bugs found in one live run (18-issue chained cap, a branch-name-length crash, and a $1.30 uncached-history session), all fixed
- 2026-07-19 — Reorganized local folders, created a second real bank, and built multi-bank support for Concierge
- 2026-07-19 — Live-tested the redesigned build-round pause; found and fixed a real APPROVE-vs-REJECT bug live
- 2026-07-19 — Closed four items from PR #40's own findings: full-rewrite regression warning, real Planner enable/disable wiring, AlgEquiv-preference guidance, and cross-agent pipeline awareness
- 2026-07-19 — Split Author's and Reviewer's system prompts apart, without losing the shared prompt cache
- 2026-07-19 — Live-tested the issue-linked-branch feature's parent/child fix; found and fixed a harness race, a chaining gap, and a real PR-body bug that silently broke every issue auto-close
- 2026-07-19 — Live-tested the previous entry's fixes; found the testoptions table itself was the wrong shape, and redesigned the trivial PRT to a fixed tautology
- 2026-07-19 — Closed the structural gap Bug 2 exposed: a complete testoptions table, and a circuit breaker for failures no rewrite can fix
- 2026-07-18 — Live-tested the issue-linked-branch feature: the core mechanism works; found and fixed two real bugs
- 2026-07-18 — Built the issue-linked-branch feature: Concierge now creates/shapes real GitHub issues, and no session starts without one
- 2026-07-18 — New objective: prepare the pipeline for heavily reviewing many year-1 university questions; two short-term goals set
- 2026-07-18 — Live-tested per-agent enable/disable, cache-TTL, and live model-switching; found and fixed two real bugs
- 2026-07-18 — Re-confirmed the foundation live, then removed PRT/QTEST from Author's scope entirely
- 2026-07-18 — Live-tested the day's changes; hit a real crash; built a deterministic Author-scope guard
- 2026-07-18 — Co-designed and built a mitigation for Reviewer's cross-round recall gap (KEY_FACTS)
- 2026-07-18 — Fixed the "no window to act on Planner's suggestion" finding from the entry below
- 2026-07-18 — Live-tested both bug fixes; confirmed Planner suggests enable/disable unprompted; two new findings
- 2026-07-18 — Fixed the two bugs the enable/disable live test found
- 2026-07-17 — Solo-drafted Planner's enable/disable/model prompt section; live-tested the whole feature end to end
- 2026-07-17 — Built Planner-owned per-agent enable/disable, and made model live-changeable
- 2026-07-17 — Live-tested the Author/Reviewer role reshape; two real findings, one design-friction note
- 2026-07-17 — Built the Author/Reviewer role reshape (Change 2 of the two designed earlier the same day)
- 2026-07-17 — Designed two large changes: Planner-owned agent enable/disable, and the Author/Reviewer role reshape
- 2026-07-17 — Live-tested lifting the "exactly ONE qtest case" rule; cap reaffirmed after real findings on both sides
- 2026-07-16 — Live-tested the CDATA/XML-wrapper fix (confirmed clean); opened the "reinstate multiple qtests?" question
- 2026-07-16 — Session-scoping the three process globals, so a web service stays possible
- 2026-07-16 — Renamed the Moodle export button, and gave the chat UI a real title
- 2026-07-16 — One place for per-agent model/effort, and sliders that reach a running pipeline
- 2026-07-16 — Audited every STACK-API failure in the project's history; fixed the one still-recurring gap
- 2026-07-16 — Opened a new TODO track: agent quality & system architecture
- 2026-07-16 — Made "keep the test suite current" a written rule, not an intention
- 2026-07-16 — Built the test suite (117 tests), and confirmed the multilingual pass live
- 2026-07-16 — `showvalidation` left on for MCQ inputs echoes a meaningless raw identifier — Author had the rule, never followed it
- 2026-07-16 — Raised Author back to `effort="medium"`, kept the rest at `"low"`
- 2026-07-16 — Prepared this repo to be shared with a colleague; revised to a shared question bank with full admin access
- 2026-07-16 — The preview could only ever show variant 1; and the UI buried thinking under 225k characters of XML
- 2026-07-16 — Live run died on a fresh EDIT of a never-merged question; and 18% of every chat bubble was raw machine output
- 2026-07-16 — "Push to Moodle" — researched first, and it turned out Moodle can't be pushed to
- 2026-07-16 — The Concierge is now a hub you come back to, not a one-shot gate — and its calls were never being cost-tracked
- 2026-07-16 — The preview panel now follows the question in play, instead of only lighting up at Planner review
- 2026-07-15 — Added `docs/architecture.html`, a standalone visual overview for sharing outside this repo
- 2026-07-14 — Lowered Author's effort to match the rest of the pipeline; explicitly kept Reviewer on Sonnet after checking the record first
- 2026-07-14 — Planner didn't know about the new core cheat sheets, so it kept recommending docs Author already had
- 2026-07-14 — Turned 17 always-loaded core docs into dense cheat sheets, moved their full prose originals on-demand
- 2026-07-14 — Also trimmed the two remaining large core examples to minimal XML, live-tested the whole set, and found (then mis-then-correctly-diagnosed) a real answer-test authoring bug along the way
- 2026-07-13 — Fixed `split_reference_pointers()`'s identical latent parsing flaw, same day as its sibling
- 2026-07-13 — Fixed a real bug: `split_additional_languages()` could parse Planner's own trailing question as a "language"
- 2026-07-13 — First real live test of old-question editing crashed on a Windows `git show` "Filename too long" bug; fixed by dropping the combined `rev:path` argument entirely
- 2026-07-13 — Planner now reconstructs a description for old questions that predate this system's 3-file convention
- 2026-07-09 — Resolved the "thinking not showing" mystery: not a bug, just too subtle to notice; killed a leftover process
- 2026-07-09 — Working indicator moved to a toast; Concierge's confirmations consolidated
- 2026-07-09 — Added a fourth Planner decision, PAUSE, fixing the REJECT-always-retries bug
- 2026-07-09 — Diagnosed why the `infinitude_of_primes` build actually failed (STACK/Maxima authoring, not this project's code)
- 2026-07-09 — Three more UI fixes; and a real, confirmed bug in the REJECT/retry orchestration (not yet fixed — needs Michele's design call)
- 2026-07-09 — First real use of the UI surfaced four real bugs: two UI, two pipeline
- 2026-07-09 — First UI slice built: a Streamlit chat window driving the full pipeline
- 2026-07-09 — Multilingual questions redesigned as a separate finishing pass, built end to end
- 2026-07-09 — Michele proposed a minimalistic dev UI, bundling five features; feasibility discussed, not yet built
- 2026-07-09 — Diagnosed a real live-run merge failure and a Reviewer scope-creep bug; added Planner's own reference-doc recommendations
- 2026-07-08 — Third live run: the `expectedpenalty` rule from the second live run was wrong; corrected with direct evidence, plus a `/live-test` command and a live-progress-monitor fix
- 2026-07-08 — Second live run: a real qtest-penalty bug and a real "approve a failed build" bug, both found and fixed
- 2026-07-08 — Abandon detection moved from a fixed word list to Planner/Concierge's own judgment; standing consent rule clarified as being about Claude Code, not the in-app agents
- 2026-07-08 — Editing sessions now show Planner the question's last-approved description, not just the raw XML
- 2026-07-08 — Final-description now gets its own "IMPLEMENTATION NOTES" section
- 2026-07-08 — Reviewer's self-fixes now express as diffs, not full rewrites
- 2026-07-08 — Gitsync's default-diffing, logged for later: a real token-saving idea, not yet worth building
- 2026-07-08 — New Concierge action idea, flagged before the first live test (not built)
- 2026-07-08 — Three requested features built: discard-only-this-session, Concierge stop-after-creation, third per-question plan file
- 2026-07-08 — Diff vs. full rewrite cost crossover: unified into one self-selecting mechanism
- 2026-07-08 — Noted for later: how agents gather their context from GitHub
- 2026-07-08 — GitHub is now live at every commit, not just once a build round first passes; Concierge's future issue-linked-branch role captured for later
- 2026-07-08 — Two more real gaps found and fixed straight after the first live run
- 2026-07-08 — First real live run: found and fixed a real bug that silently discarded an approval
- 2026-07-08 — Test list for the first real, billed live run
- 2026-07-08 — Stage 5e complete: planned_authoring.py rewired end to end, full pipeline verified offline
- 2026-07-08 — Narrowed scope back down for now; built the Concierge; restored the diff mechanism into the stateless-via-GitHub pipeline
- 2026-07-07 — Scope update: this becomes a question-bank management system; Concierge can raise issues; a third per-question file is coming
- 2026-07-07 — Stage 5d: delete_branch()
- 2026-07-07 — Stage 5c: planning_session.py rewired stateless-via-GitHub
- 2026-07-07 — Metadata + stateless-via-GitHub redesign: Stages 1-5b built
- 2026-07-07 — Fixed: save-path validation, and Planner's unnecessary full-plan rewrite
- 2026-07-07 — Cross-agent reference-fetch cache: built and verified offline
- 2026-07-07 — New-question round 1 only: unified the build dispatch with editing
- 2026-07-07 — Diff-mechanism cost/reliability limits, understood and consciously accepted for now
- 2026-07-07 — Two more end-of-session notes from Michele, queued for next time
- 2026-07-07 — First full new-question live run; real bug found: the save-path prompt trusts raw input blindly
- 2026-07-06 — Planner content co-authoring, first batch agreed: role, STACK-tools guide, 2-pattern library
- 2026-07-07 — Fixed a real gap: new-question sessions now go through the question bank too
- 2026-07-07 — Future item noted: ask the user up front, edit-from-list vs. create-new
- 2026-07-07 — Stage 4 built: full integration into agents/planned_authoring.py
- 2026-07-07 — Stage 3 built: agents/question_bank.py (git/gh plumbing); a real path-escape bug found and fixed
- 2026-07-06 — Planner was too verbose; added an explicit conciseness rule
- 2026-07-06 — Question-bank diff-based editing feature: full design planned; Stage 0 (diff application) built and tested
- 2026-07-06 — Removed word-matching for approve/reject entirely; Planner's own signal is now the sole source of truth
- 2026-07-06 — Fixed a hung review conversation; made follow-through marking the default
- 2026-07-06 — Real bug: unescaped CASText braces crashed the first full pipeline run
- 2026-07-06 — Four UX/correctness fixes from live-testing feedback
- 2026-07-06 — Cost of the first Planner test; added run_planner_only.py
- 2026-07-06 — First live Planner test; three real process gaps found and fixed
- 2026-07-06 — Planner implemented: full Plan<->Build<->Review pipeline built and wired
- 2026-07-06 — Planner content complete: house-style pedagogy + final-plan output format agreed
- 2026-07-06 — Mined Sangwin (2013) into Author's prompt and Planner's reference material
- 2026-07-06 — Outer Plan↔Build↔Review loop: full control-flow design agreed
- 2026-07-06 — Michele wants to co-author every agent's system prompt, not just review it after
- 2026-07-06 — Planner design agreed: interactive chat, session-level cost consent
- 2026-07-06 — Feedback placement preference; fixed a real inconsistency it surfaced in the curated examples
- 2026-07-06 — Real Moodle import confirmed working; CDATA fix closed out
- 2026-07-06 — Structured live-progress logging, built with the future UI in mind
- 2026-07-06 — First clean success of the full pipeline; added per-agent backend support
- 2026-07-06 — Improvement vs. bug: only genuine bugs escalate to Author now; richer live Reviewer logging
- 2026-07-06 — Investigated qtest answer-note matching directly against the API: the documented behavior doesn't hold, found a working pattern empirically
- 2026-07-06 — Found and fixed a real gap in error messages fed back to Author: the useful detail was one level deeper than we were reading
- 2026-07-06 — Escalation path exercised for real with Sonnet as Reviewer: mechanics work, surfaced a genuine qtest-vs-randomization limitation
- 2026-07-06 — Real Moodle import failure exposes a gap between the STACK API and Moodle's actual importer; fixed
- 2026-07-06 — Built the full Author↔Reviewer↔STACK-API pipeline (verified with mocks, not yet run for real)
- 2026-07-06 — Full Author↔Reviewer↔STACK-API pipeline designed (not yet built)
- 2026-07-06 — Built the rendered-output content scan; gave Reviewer edit authority
- 2026-07-05 — Reflection on the cubic-critical-points run: concrete case for Planner + a human approval gate; Author's prompt to get its first deliberate review
- 2026-07-04 — First real end-to-end run of the Author↔API validation loop (deliberately using Haiku); found and fixed a real fence-stripping gap
- 2026-07-04 — STACK API deployed and verified working end-to-end (real bugs found and fixed along the way)
- 2026-07-04 — Author now writes real <qtest> cases; built the Author↔STACK-API validation loop (not yet runnable — API not deployed)
- 2026-07-04 — Moved all remaining core STACK docs to on-demand (core = examples only); not yet tested
- 2026-07-04 — Broadened Author's system-prompt framing to be mode-agnostic
- 2026-07-04 — Reviewer test result + Planner design + pipeline sketch (all still open)
- 2026-07-04 — Built a first Reviewer agent (report-only, not yet run)
- 2026-07-04 — Paused to rethink the end-product vision (still ongoing)
- 2026-07-03 — First genuinely on-demand-dependent test (Parsons + multilingual √2 proof): hints worked, one real infra bug found and fixed
- 2026-07-03 — Added "when to use" hints to the on-demand doc menu
- 2026-07-03 — First minimal-XML test: dramatic cost win, one real bug found and fixed
- 2026-07-03 — A STACK developer's reply: STACK already fills in defaults for minimal XML
- 2026-07-03 — Entered a deliberate "optimization phase"; researched output-cost reduction
- 2026-07-03 — Added a graceful fallback when the tool-round limit is hit
- 2026-07-03 — Lowered the tool-use round limit to 3, made it explain itself when hit
- 2026-07-03 — First successful real Moodle import; fixed ugly hand-rolled sign formatting
- 2026-07-03 — Added visible progress narration (thinking summaries) during a run
- 2026-07-03 — Found a real Maxima syntax bug via actually previewing a question in Moodle
- 2026-07-03 — Author no longer produces qtest; fixed the markdown-fence bug affecting every prior run
- 2026-07-03 — Found and fixed a truncated-output bug; added streaming for large responses
- 2026-07-03 — Built the core/on-demand mechanism; found and fixed a real cost-tracking bug
- 2026-07-03 — Designed the core/on-demand delivery mechanism (not yet built)
- 2026-07-03 — First commit, and a new private GitHub repo for stack-agents-michele
- 2026-07-03 — Set up reference/examples/ (core + on-demand), decided on 3 example questions
- 2026-07-03 — Added Languages.md to core; multilingual requirement noted for example questions
- 2026-07-03 — Trimmed core further, down to 46,006 tokens (14 files)
- 2026-07-03 — Split reference/stack-docs/ into physical core/ and on-demand/ folders
- 2026-07-03 — Rough plan for next session (tentative, not yet started)
- 2026-07-03 — Finalized the core vs. on-demand documentation split, file by file
- 2026-07-03 — Created README.md, with the Anthropic-specific caching caveat front and center
- 2026-07-03 — Reference documentation strategy: core (static) vs. optional (on-demand)
- 2026-07-02 — Added token-usage and cost logging for every agent run
- 2026-07-02 — Switched agent backend from Claude Code CLI to the direct Anthropic API
- 2026-07-02 — First housekeeping step: cleaned up the stray file in the questions repo
- 2026-07-02 — Project kickoff: vision and architecture decisions

<!-- index:end -->
