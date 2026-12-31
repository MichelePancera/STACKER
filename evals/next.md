# What to work on next

The round's first page to read. Worst for a newcomer first. Delete a line when it is measured as fixed. Why each thing was
done is in `PROJECT_LOG.md`; what an older version of this page said is in git.

## The measure: does everybody finish?

Not the averages of the scores (2.9 to 3.2 whatever we did), but how many people finish what they came for, in a time they
would accept. `python tools/evals.py left` lists what wasn't finished in its latest run.
Four things come before real lecturers get it: everybody finishes; "would you use it?" answered yes and not maybe; a clean install and
a real import in Moodle; an update tried from one published version to the next.

## Would they use it? (rounds 47 to 56: 15 yes, 65 maybe, 1 no; asked for ONE to open next time, round 56: STACKER 7, a chat 1, T08)

What they set it against is Moodle's own form and a chat with an AI. Better than the form: the live preview, the variants side by side, many answers
at once, the versions. Better than a chat: STACK really runs and marks. Worse: slower, wordier, more to learn. Tried on eight standard requests (log, 2026-12-31): Haiku in a
chat 0 of 8 files work, Haiku in STACKER 8, Sonnet in a chat 8, marking as well as ours. So what is ours is the rest: sets, one's own bank, changing, proof. Why "maybe":
the trip to Moodle (tried on a real one since, `tools/test_moodle.py`; the app doesn't say so yet); what was checked (real answers above the question since round 55: noticed by T25, T42, T54); too much to read (reviews folded since round 50); waits.

## Still stops people (rounds 42 to 53, 2026-12-31)

- **Round 65** (8 visits, 5 cents: 6 done, 2 partly; would use it: 2 yes, 6 maybe; next question in STACKER 7, an AI chat 1, for its speed). Asked for now: who wrote each question
  and when, in the list; to mark one as looked at; a note on a question; one's own reader to be able to refuse; the Assistants page, too much at once.
- **Round 64** (8 visits, 4 cents: 6 done, 2 partly; would use it: 1 yes, 7 maybe; next question in STACKER, not Moodle: all 8). Asked for now: to see on the first page where one's 400
  Moodle questions would come in (T58); a list of one's own student answers tried on every variant at once (T32); a plot whose range can
  hide the answer counted among the ideas (T32); several choices at once when writing multiple choice (T57).
- **Rounds 62 and 63** (16 visits: 12 done, 4 partly; would use it: 6 yes, 10 maybe). Asked for now: taking one change of a proposal and not another (T29); a sight of a whole bank's health, for 400 old
  questions (T58: it is Analyze, which they never opened); the exported file beside the original (T28); "what goes to the AI, and where is my work kept" in one plain place (T57, T58);
  the Assistants page, too much at once (T57, T58); a question that had no deployed variants gets six from Improve, said in half a line (T29).
- **An ugly variant in several questions** (T56): only one of them was mended.
- **Two questions at once** (T18): the chat and the pill mix the two; which is which isn't said.
- **A graph with a point to drag** (T08) was written, then lost to another change; not tried again.
- **The chat's words lag behind**: "it isn't in the bank yet" after it was added (T39, T42).
- **A first variant with given numbers** can't be forced, and the Planner says it can (T36). **[a, b] for a point** is refused, with a clear message (T08).
- "Deployed variants" and "seeds" are STACK's words (T56).
- **Improve** starts at one press, with no word of cost (T24). **A quiz from a set** takes them all: choosing some is removing the others (T41).
- **The short form** has one answer box and no random values (T44).

- **Waits.** A plan about a minute, a build 2 to 3 minutes, a set up to 7. Since round 44 the first plan says how long it takes; a build says
  which round it is, not how long is left.
- **The AI's thinking on the page**: long, technical, and read as an error or as the answer.
- **The same thing said in three places** (top bar, chat, strip), and long pages.
- **Quick, Careful, Small steps**: words that say little. Nor do Planner, Coordinator, PRT, node, "Form only", "Silent marks".
- **The app speaks English only** (T47, T34): Michele's to decide.
- **Moodle can't import a quiz**, only its questions: the steps are given, and it is always a disappointment (T16, T45).
- **The exacting author (T08)** has the five questions in the bank and the file for Moodle after round 49, in 16 minutes over five visits. The assistant said "done" at half the job.
- **Taking a version back** is two steps (restore, then Add to bank) and the history is hard to find (T22).

## Known faults, small

- New question's menu has no "mend a file" (T04). A fraction is given that isn't in lowest terms, 4/8 + 1/7 (T18).
- A graph whose grid lines are dropped in silence (T50).
- `2*(x+4)(x+5)/2` got full marks where a factorised form was asked; an EqualComAss too strict for a right polynomial.
- A list where a set is meant; feedback that isn't true of the answer typed.
- The chat says a change was made that the screen doesn't show (T08, round 52).
- An undo that fails says so in the chat of another question. "Add anyway" can race a fix.
- The Guide's account of a set (how many are in the bank, why a test failed) is sometimes untrue.
- A question for the screen printed on paper still says "type your answer as a list" (T45).
- Nothing shows that a rule was followed (T12, T46). The fields of a tree aren't named by tree and node.
- The question tests aren't in Improve's differences (T29); the plan isn't compared with the tree that was built (T31).
- The questions of a Moodle file can't be put in another order, and nothing is said of their pictures (T28).
- After a restart, a finished question is a draft to add, but its review can't be opened again.
- The multiplication sign is a dot in school algebra: Michele's to choose, for a bank or for everybody.
- Small steps can write a matrix with no name, or a number the student was never told.
- Ben Davies's pipeline is left as it is: no work on it and no tester (T13) until Michele says so (2026-12-31).
- The models added on 2026-12-30 have not made a question yet.

## Before a change to saving, or a release

`webapp/web/e2e/break_test.py` tries to lose work on purpose.

## Projects: designed with Michele first, one at a time

1. Pipelines a person makes: left are assistants in other places of the graph.
2. Bring your own bank: any repo, or Moodle itself (#86).
3. Later, not now: point at a repo that holds a pipeline and use it. Ben Davies's (T13) is the first example.
