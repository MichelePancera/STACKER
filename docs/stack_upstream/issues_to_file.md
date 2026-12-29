# Issues to file about STACK's updates

Written by the skill `follow-stack`; nothing here is filed yet. Each goes to Forgejo (`IDEMSInternational/STACKER`) when Michele
says so, and is then deleted from this file. Last round: 2026-12-29, STACK 4.13.0 to 4.15.0 and what `dev` holds for 4.16.0.

## 1. Move our STACK-API from 4.13.0 to 4.15.0, or straight to 4.16.0

**What.** We test on 4.13.0 (June 2026). 4.14.0 came in October, 4.15.0 on 19 November. The change is in `stack-api/docker-compose.yml`:

- maxima: `image: mathinstitut/goemaxima:2026111800-latest`
- stack: `STACK_API_IMAGE: stackmaths/stackapi:2026111800-latest` and `image: stack-agents/stackapi:2026111800-compiled-cache`
- then `docker compose up -d --build` in `stack-api/`.

Both images are on Docker Hub, and our compiled-question cache builds on the new one (tried on 2026-12-29 beside the running one).
IDEMS's shared STACK server, which the desktop app uses, is updated by whoever runs it (`tools/compare_stack_servers.py` compares the two).

**What it gives.** Equal numbers written differently count as equal more often (`sqrt(19+6*sqrt(10))` and `3+sqrt(10)`; `cos(pi/5)` and `(sqrt(5)+1)/4`; the same inside sets).
A numerical box can accept real numbers only (`realnum`). Maxima's own error message arrives instead of a silence.

**What breaks.** 4.15.0 runs no test of a question with a variable students may type (issue 3 below), and it counts two innocent cases as such:

- one of Maxima's settings that students may type, such as `logabs:true` or `logexpand:false`;
- `stack_include("contribl://matrix.mac")`, for a name inside that library. Fixed for 4.16.0 (`include-block-locals`).

Of 60 questions of the open bank that pass on 4.13.0, 58 pass on 4.15.0; the two others set `tan`, `tau` and `i`. Ten files of our banks load `matrix.mac`.

**Recommendation.** Wait for 4.16.0, which mends the second case, unless somebody needs the better radicals now. Then repeat the comparison on all banks.
After the move: refresh the names without `--also`; look at `_seed_groups` in `agents/stack_api_client.py` (4.15.0 mended the test route's mixing of variants, which it works around).

## 2. Ask for the Moodle's STACK version when a bank is made

**What.** From 4.15.0 "every question must have a version number": without one, the bulk tester and the question dashboard report the question, and its tests don't run.
Our banks' setting starts at **Not set**, and then we write no version: 29 of the 60 questions above have none.

**Recommendation.** Ask it once, where a bank is made or its first Moodle file is downloaded, with "I don't know" kept. When the bank holds a Moodle export, propose the version it carries (`suggested_stack_version` finds it already).
Still never guessed: a wrong number changes what the tests check.

## 3. Questions whose variables students can read

**What.** A student who types `mu` in a question that sets `mu` is given the teacher's value. It was always so; STACK 4.15.0 warns about it. New questions are safe since 2026-12-29 (the build renames `mu` to `mu_1`).
A rough count over our clones, 4,834 files: 555 set such a name; 87 in the open bank, 229 in the community banks, 186 in HELM's, 53 in our own. Loop counters are counted too, so the real number is lower.

**Recommendation.** A finding in Analyze ("a student can read this value"), with the rename as its one-click mend, since the mend is exact. Then our own banks and the open bank. Changing a bank needs Michele's yes.

## 4. A question's metadata on its page

**What.** From 4.14.0 a question carries metadata: author, licence, language, scope, as JSON in `<metadata>`. STACKER keeps it through an edit (tested), but doesn't show it.

**What it gives.** Licence and author travel with a question, which a shared bank needs.

**Recommendation.** Show it on the question's page, editable, and fill licence and language for a question sent to the open bank. It can hold people's names and contacts: show them before a question is shared.
From 4.16.0 STACK also gives each question an ATLAS id there (`<prescribedmetadata>`): a copy made as a new question must not keep it (today it doesn't).

## 5. What 4.16.0 will bring (not released)

- **Validators with arguments** (`validator:validate_lincomb([v,w])`) and ready ones for linear algebra: reject a wrong kind of answer before marking. For the sheet `CAS/Validator.md`, which already says it is coming.
- **`strictMoodleCompatibility`** on the API's test route: STACK's own check that a file imports into Moodle unchanged. It could replace part of our import-safe checks.
- **`/diff` says which defaults it used**, by question, input and node.
- **A Parsons box without its block** fails its tests, instead of passing them with nothing to drag.

## 6. Draft for STACK's own tracker (the person files it)

> **Setting a Maxima option counts as a student-readable variable (4.15.0)**
>
> `student-readable-variables-warning` also fires for Maxima's option variables that have an `s` entry in the security map. With `logabs:true;` or
> `logexpand:false;` in the question variables, the editing form warns that students can read the value, and the API's `/test` route runs none of the tests.
> Here the assignment is the only way to turn the option on, so renaming it, as the message suggests, isn't possible.
> Could option variables be left out of the check, or the finding be a warning which doesn't stop the tests?
>
> Seen on `stackmaths/stackapi:2026111800-latest`; `simp:false` is not affected.

Checked on `dev` of 24 December: the change log has no entry about it. Search the tracker before filing.

> **An `[[if]]` with an `[[elif]]` and no `[[else]]` prints "false" when no test holds**
>
> With `n:3;` in the question variables, `A[[if test="n=1"]]one[[elif test="n=2"]]two[[/if]]B` shows `AfalseB`. Without the `[[elif]]` it shows `AB`,
> as expected. An empty `[[else]]` is a way round it. In feedback, students read a stray "false" at the end.
>
> Seen on the STACK-API with STACK 4.13.0; not tried on later versions.

STACKER adds the empty `[[else]]` itself since 2026-12-29 (`agents/castext_tidy.py`'s `closed_choices`). Try it on 4.15 before filing.

> **Library question "test_2_rectangle": the teacher's answer to part 3 is the longer side**
>
> In `stacklibrary/Topics/Algebra/test_2_rectangle.xml`, part 3 asks for the length of the shorter side. The tree marks `-rn` right (the shorter side), but the
> input's model answer is `rp`, the longer one: students are shown a wrong "correct answer", and typing it gets no marks.

Checked in our copy of the library. STACKER's example bank keeps the question as it is, and says one of its questions has a mistake.
