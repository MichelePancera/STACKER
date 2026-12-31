---
name: follow-stack
description: Find what is new in STACK itself (releases, features, documentation, files for AI authors) and bring STACKER up to it - its checks, reference sheets, documentation and STACK-API - or write the issues for what is big. Use when Michele asks what is new in STACK, when the monthly reminder or the weekly job says so, or after a STACK release.
---

Read `../improve-stacker/ground_rules.md` and `docs/stack_upstream/issues_to_file.md` (what the last rounds left).

STACK's source is a clone of `github.com/maths/moodle-qtype_stack` (`STACK_SOURCE_DIR` in `.env`). Only `git fetch` it: never commit there,
switch its branch or change its files. Read a file with `git show <ref>:<path>`. Three places: the newest release tag is what
people's Moodles can do; `master` is what STACK's documentation site shows; `dev` is the next release.

1. **List it.** `python tools/follow_stack.py --images`. Exit 3 means something is new. It compares STACK with `docs/stack_upstream/PIN.json`
   and our own lists: release, change log, input types, options, answer tests, blocks, XML elements, forbidden names, documentation, files for AI authors.
   For a new release read its section of `doc/en/Developer/Development_history.md` too.
2. **Ask four questions of each line**, in this order. Most lines need nothing: say so and go on.
   - *Would we lose or break it?* A new XML element or option must survive a round trip (`tests/test_question_metadata_element.py`), a question that is right must still pass.
   - *Does STACK now refuse what we write?* Then our checks refuse or mend it first, with STACK's reason.
   - *Did a bug we work around go?* Remove the workaround only when the STACK-API we run has the fix, and people's Moodles would too.
   - *Can a question be better with it?* Then a sheet says so, with the version it needs.
3. **Try it before you believe it.** Start the new release beside ours: a copy of `stack-api/` in a temporary folder, the new image numbers,
   another port, `docker compose -p stackcheck up -d --build`. Send the same questions to both (`StackApiClient(url).check_question`), at least 60
   from the open bank, and one made for each change that matters. Stop it with `docker compose -p stackcheck down`. Never touch the one that is running.
4. **Do now** (small, safe, tested in the same commit):
   - the names: `python tools/stack_forbidden_names.py --write --ref <release> --also <the release our STACK-API runs>`;
   - the documentation the assistants read: `python tools/follow_stack.py --sync-docs`; the answer tests' cases: `python tools/answer_test_brief.py --write-cases <folder> --ref <release>`;
   - STACK's files for AI authors: `python tools/fetch_stack_ai_rules.py --ref master`; read the diff for a rule our code can check;
   - the release in `agents/bank_settings.py` (`STACK_RELEASES`), an input type in `agents/keyed_form.py`, an answer test in `agents/answer_tests.py`;
   - the sheets (`reference/stack-docs/cheat-sheets/`, a row in `MANIFEST.md` for a new one) and STACKER's own `documentation/`. **Same change, always**:
     a feature the sheets don't name doesn't exist for the assistants, one the documentation doesn't name doesn't exist for people.
   - Write the version beside anything newer than the oldest STACK our users may have ("from STACK 4.14"): older ones often ignore it in silence.
   - if the release moves in `stack-api/`, the STACK the app installs on people's own computers moves with it (`stack-local/`: Windows; `stack-local/mac/build.sh`:
     Macs, by STACK's commit): the same release and the same Maxima, or the same question gets two answers. Make the answers they are compared with again
     (`python tools/same_answers.py ask http://localhost:3080 <STACK's samplequestions/stacklibrary> tests/stack_answers_expected.json.gz`), then try both:
     `tools/try_local_stack.py` on Windows, the workflow "STACK on a Mac" on GitHub;
5. **Write an issue for the rest** in `docs/stack_upstream/issues_to_file.md`: moving the STACK-API's image, a new page or block, a change to a bank's
   questions, anything that needs Michele's choice. What it is, what it gives, what breaks, your recommendation. File it on Forgejo
   (`IDEMSInternational/STACKER`) when Michele says so, then delete it from the file. A fault of STACK's own stays a draft there: the person files it.
6. **Close it.** `python tools/follow_stack.py --reviewed` moves the pin: only when every line was dealt with or has its issue.
   Run the tool again: it should find nothing. Log entry with the reasons; commit.

Report: what is new that a question author would feel, with versions; what STACKER does differently now; what waits for a yes.
