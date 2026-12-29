---
name: improve-stacker
description: Run one round of improving the STACKER app - measure it with newcomers, choose the worst problems, fix them, measure again, report. Use when Michele asks to improve, polish or review STACKER as a whole, or on a weekly or monthly schedule.
---

Read `ground_rules.md` beside this file, `evals/README.md`, `evals/next.md` and the newest page in `evals/rounds/`.

A round is small: at most three problems, measured before and after. If Michele named a theme, that is the round.

**The first round is a big one** (Michele, 2026-12-28: "you have permission to change a lot"). While `evals/rounds/` is empty, the limit
of three doesn't hold: expect the app to be buggy and slow, redesign a page or a whole road where patches wouldn't make it professional, and go on area by
area, batches first, until T08's author would sign for it. Work in steps that each leave the app working, and show Michele screenshots
before and after each area. Everything a person can do today must still be possible, though it may move, merge or change shape.

1. **Measure.** Skill `walk-the-app` on the tasks nearest the theme. With no theme: T01, T07, T08, and the one longest not run.
   Walk them all yourself; send a blind tester only on the two that went worst (each can use $1 to $16 worth of subscription).
2. **Choose.** Put together the walk, `evals/next.md` and the open issues. Order: work lost or wrong marks; can't
   finish; gets lost; too slow; too many clicks; looks. Take the top three. Tell Michele which and why, and go on.
3. **Fix.** `cut-the-clicks` for a road that is too long, `break-the-app` where something failed,
   otherwise directly. A project in `next.md` is not a fix: write its design in one page, with a
   recommendation, and stop there for Michele.
4. **Measure again**: the same two tasks, personas and models.
5. **Everything billed runs on Haiku.** Sonnet and Opus only when Michele names them for that run (2026-12-29: $16 of checks nobody had asked for);
   the benches and the test server refuse them without `--dear`. Close with one question through the road you changed, on Haiku.
6. **Write the round** in `evals/rounds/<date>.md`: the numbers before and after, what changed (commits), what
   got worse, what Michele must decide, the cost and the time. Update `next.md`. Add a log entry for each decision.

Monthly, as well: `tidy-the-repo`, `tend-the-issues`, `check-the-questions`, `follow-stack`.

**Stop** when the three are done, the budget is spent, or two attempts at the same problem changed nothing:
then say so and propose something different. Two rounds in a row with no gain means the next thing is a
project or a real user, not another round.

Report to Michele in plain words, outcome first: can a newcomer now do something they couldn't?
