# One road for every question (issue #46)

Michele, 2026-11-01: one question and several go the same way; the
Coordinator's scheduler always manages the Planners. The three conditions in
#46 were settled by Claude on his "go on in the most automated way possible"
(2026-11-01); each is easy to overturn.

## The contract

`agents/work.py` is the only place a question's Planner starts.

    start_question(Start) -> Started
      Start:   bank, question path, its draft (or none yet: the Planner's first
               step makes it), NEW/EDIT, its issue (0: none), the first message
               and who sends it, a change of a question in the bank or not,
               the sitting it replaces (if any)
      Started: the Planner's sitting, the work item and the question's place in it

It finds the work item that already holds the question (by its draft, else by
its sub-issue), else makes an item of one; then starts the Planner through the
`PlannerHost` (the web app's run host) and keeps its sitting on the item.

- Held by an item whose Planner is working: refused, in words naming where
  (`AlreadyWorking`). Nothing is made.
- Held by a batch that hasn't started that question yet: refused, naming the
  batch (it starts it).
- Held, its Planner ended (kept, stopped, crashed, lost to a restart): the same
  question starts again in the same item, on the same draft.

The scheduler (`batch.tick`) follows every item the same way: how each sitting
ended, the locked plan, the final review, what it is doing now.

## The three conditions

1. **The code manages; the Coordinator speaks only when needed.** An item of
   one has no Coordinator turn, no trial run, no approval on a batch page (Build
   it is pressed in the conversation, as before), no cross-check and no
   request closing (its PR's "Closes #N" does that). No spending cap anywhere
   since 2026-11-01; the Planner's own retries are capped instead. Everything an item of one needs works with the Coordinator
   switched off.
2. **No issue required.** An item's issue is 0 when there is none. In the chat
   too: one new question asked for on its own starts with the Guide's
   `start_new_question`, no issue (its draft made by the Planner's first step);
   changing a question in the bank still goes through an issue there.
3. **The person talks straight to the Planner**, in the question's
   conversation, beside its page, as before.

## Two people, one question (#44)

- Start working on a sub-issue that a batch holds: refused at Start with the
  batch's name; nothing is made.
- A batch reaching a sub-issue whose draft someone already works on alone:
  the batch takes that conversation over (it doesn't start a second Planner);
  the person keeps talking to it where they were.

## Across computers (team run 3)

Each person runs their own app, so work items don't cross computers. What
does: one hidden line in the draft's pull request, "an assistant is writing
this draft" (`agents/draft_mark.py`): the person's login and a time 20
minutes ahead. `work.start_question` and the batch claim it before a Planner
starts on a draft, and refuse in words when a colleague's is fresh
("ana's assistant is writing this draft…"); the scheduler renews it every 10
minutes while the Planner works and removes it when it stops; a build
round's rewrite of the pull request's text keeps it. Best effort: GitHub
away or no pull request yet never stops a start, and a by-hand save doesn't
set one; issue #43's catch-up handles what slips through.

A question stopped on an error (a colleague's save first) says why on its
batch row and offers **Carry on from their version** (Carry on with the AI
for any other stop), which joins it to the batch again.

## Kept apart

Items of one are kept in the batch store, flagged `single`; the batch pages,
the batch list and `for_issue` see only batches.

## The Guide's hand-over (the chat's road)

In the app, the Guide's `start_work_on_question` goes the same way
(`work.question_starter()`, set for every Guide sitting by
`conversations.guide_starter`): the Planner starts in a sitting of its own,
added to the same conversation, so the chat carries on with it; the Planner
reads "[From the app] The Guide handed this question to you…" and the chat
shows one line, "The Guide handed the question to the Planner.". The Planner
makes no opening call of its own first: its opening rides on that message, one
call (2026-11-30; before, it greeted knowing only the file name, then answered
again). The Guide's sitting ends there. When the question is over, the person's next message
starts a Guide sitting that is given the conversation's earlier messages, as
after any question. A hand-over refused (the question is someone's) goes back
to the Guide with the reason.

The Streamlit dev UI and the command line keep the in-sitting handoff
(`planned_authoring.run_planned_pipeline`): they have no run host. Removing it
is Michele's call.

## Several at once (#38)

A question started while a Planner is in the tab's chat gets a chat of its
own; the other goes on, listed in the top bar ("1 more at work": Open, Stop).
A Guide only waiting for the person is ended instead, as before.
