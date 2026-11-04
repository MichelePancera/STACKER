# Blind testers: the plan

Michele, 2026-10-31: send testers who know nothing about the app, each with
different use cases so that together they cover every feature, JSXGraph
questions in particular. Most of them work through the chat, with manual
edits only in part; one or two use the app without AI. A sub-group works as
a team through GitHub, but only through the app: different roles, splitting
the work, to see how they orchestrate themselves. Live runs use Grok
everywhere, to cost less. The aim: everything comes out **simple,
intuitive, powerful and structured**.

Status: plan, written 2026-10-31. Nothing has run yet.

## 1. Two layers

| | Free layer | Live layer |
|---|---|---|
| Server | the stand-in (`webapp/server/standin.py`) | the **team stand-in** (§6): one server per person |
| AI | scripted, no model | real, **Grok on every assistant** (only `XAI_API_KEY` in the server's environment, so `XAI_ONLY` applies) |
| STACK | faked | the real STACK-API (`localhost:3080`): JSXGraph graphs only render there |
| GitHub | faked, one person | faked, **several people** sharing it; no real repo is ever touched |
| Who | the personas without AI, the cold reviewers | the chat-first personas, the JSXGraph cases, the team |
| Cost | Claude tokens only | Claude tokens + Grok (billed, §8) |

The scripted stand-in only answers "You said: …", so a persona who works
through the chat needs the live layer.

## 2. Blind, really

The walk round's "newcomer" (2026-10-30) was not blind: it had read the
design and the morning's findings, and every agent started from the repo
gets its `CLAUDE.md`. Here each tester is a separate `claude -p` process:

- started in an **empty folder** (no project `CLAUDE.md`, no project memory);
- with **one tool**, a browser (Playwright MCP, its own profile, 1440×900),
  and every file, shell and web tool disallowed: it can't read the repo,
  the docs or the log;
- given a persona and a goal **in a teacher's words**, never the app's
  ("put a quiz on derivatives into Moodle", not "Download for Moodle");
- told to think aloud: at each step what they expected, what they saw,
  where they hesitated, with a screenshot.

**Leak check:** a tester using an app word ("Planner", "draft", "Add to
bank") before it appeared on their screen means something leaked; the
pilot (§9 step 3) checks this before anything is scaled up.

## 3. The personas (invented)

| # | Persona | Works | Layer |
|---|---|---|---|
| P1 | **Secondary-school teacher**, never used STACK, reads English slowly | chat first | live |
| P2 | **Geometry lecturer** who wants interactive graphs | chat first | live |
| P3 | **Textbook author**, works from requests in batches | chat first | live |
| P4 | **Busy coordinator** who organises the bank and hands work out | chat first | live (team) |
| P5 | **STACK expert**, new to this app, wants full control | by hand, no AI | free |
| P6 | **Careful teacher who won't use AI** for anything | by hand, no AI | free |
| P7 | **Pipeline tinkerer**: changes models, instructions, rules | mixed | free (+1 live check) |
| P8 | **Keyboard-only user** | by hand | free |

"Chat first" means: ask the assistant first; use buttons only when the
chat can't do it or when it is plainly faster.

## 4. The use cases

Each persona gets two or three, chained like a real working session. Every
feature is covered at least twice, by a newcomer and by an expert.

| # | Use case | Personas |
|---|---|---|
| U1 | First time: open the app knowing nothing, get a first question into the bank | P1, P6 |
| U2 | Write a question from scratch by hand, check it, add it | P5, P6, P8 |
| U3 | Change an existing question by hand, and with the AI | P5, P1 |
| U4 | Explore the bank: find a question, try it as a student, variants, go back to an older version | P5, P8 |
| U5 | From materials: notes or a photo of an exercise into a question | P1, P3 |
| U6 | From a request: three questions as a batch, approve the plans, follow them | P3, P4 |
| U7 | Pick up after a break: a stopped draft, a review waiting | P3, P6 |
| U8 | A set of questions into Moodle | P1, P4 |
| U9 | Build a quiz and download it | P4, P6 |
| U10 | Organise: move, delete, tidy categories | P4, P5 |
| U11 | Get things done by talking ("move these three into calculus", "open question X") | P1, P4 |
| U12 | Expert: an assistant's model, an instruction, a rule, back to default | P7 |
| J1 | **JSXGraph with the AI**: an interactive graph ("drag the point to where the lines meet"), try it as a student | P2, P3 |
| J2 | **JSXGraph by hand**: change the graph in the editor, where it is code inside the question text | P5, P2 |
| J3 | **JSXGraph into Moodle**: does the graph survive the download | P2 |

## 5. The team (live)

Four people, each their own login on the team stand-in, talking **only
through the app** (issues, comments, drafts, reviews): never GitHub itself,
and no channel outside the app.

| Role | Persona | Does |
|---|---|---|
| Coordinator | P4 | opens a request ("6 questions on derivatives for the test, two with a graph"), splits it, assigns the parts |
| Author A | P1 | takes a part, through the chat and the AI |
| Author B | P2 | takes the graph part (JSXGraph), chat first |
| Reviewer | P3 | looks at the drafts, asks for changes, adds them to the bank, then the quiz into Moodle |

They work in **rounds**, like a working day: in each round every member
acts once (about ten minutes), then everyone looks at the app again. Four
rounds. What we look at: does each one understand what is theirs (Waiting
for you, To do), can they hand work on and say what they need, what
happens when two touch the same thing, and "I couldn't tell my colleague
X" (a missing feature, not a bug).

## 6. The team stand-in (to build)

`python -m webapp.server.teamstand --team <folder> --user <login> --port <n>`:

- **Shared** under `<folder>`: the banks' origins (bare git repos) and the
  fake GitHub's issues and pull requests in one file, read and written
  under a lock, so every person's server sees the same requests,
  assignees, drafts and merges.
- **Per person**: their own clone of each bank, conversations, settings,
  materials, logs (as `_isolate` does now), and their login (`StandinGitHub.ME`).
  The people the app can assign are the team's logins.
- **Real**: the pipeline, the chat's assistants, the students, the
  transcription, the STACK-API. Only `XAI_API_KEY` passed on, so every
  assistant runs on Grok (`XAI_ONLY`).
- **Faked**: GitHub (multi-user), and reports to the project (no issue
  is ever filed anywhere).
- Costs go to the team folder's own usage journal, summed at the end.
- Tests: two servers on one team see the same issue; each sees its own
  "yours"; a merge by one shows in the other's bank; the lock holds under
  two writers; nothing can point at a bank outside the team folder.

The free layer keeps the existing stand-in, each tester with its own
ports and folder (possible since 2026-10-30).

## 7. What each quality is measured by

- **Simple:** steps and time against the shortest road we know; the app
  words a newcomer didn't understand.
- **Intuitive:** done without help or not; first click in the right
  direction; wrong turns; time spent looking; for each page, "did it tell
  me what to do next?"
- **Powerful:** the expert tasks done or not; and, apart from bugs, the
  list of "I wanted to do X and there was no way".
- **Structured:** a short "where would you look for…?" test (ten
  questions, no app in front of them) before and after the session,
  checked against `webapp/web/src/shell/pages.json`: a good structure
  raises the right answers after one session. Plus the consistency of
  words and places across pages.

Each tester returns, for each use case: done or not, steps, wrong turns,
the moments of confusion (step, expected, saw, screenshot), unknown words,
"wanted X, couldn't", and the before/after answers.

**Cold reviewers** (free layer): one agent per area looks only at
screenshots of single pages and answers "what is this page for, and what
would you click next?", without having used the app.

**One verifier who knows the app** reproduces each finding and labels it:
a real problem, the agent's own clumsiness, or the normal learning curve.
Grok's answers are judged as Grok's, not as the app's.

## 8. Cost and time

- **Free layer:** Claude tokens only (Michele's plan), no API bill. About
  the size of the 2026-10-30 walk round (about 3 h, 1.8M tokens) or a bit
  more.
- **Live layer, rough:** from the log's live runs on Grok, a quiz cost
  $0.32 and a batch of three questions $1.59. Five chat-first sessions,
  three JSXGraph questions and the team's six questions come to roughly
  **$8–15** of Grok. The exact estimate comes after one trial job.
- **Rule for every billed step:** the estimate first, one trial job, its
  actual cost reported, then Michele's go-ahead before the rest.

## 9. Steps

1. Write this plan. *(done)*
2. Build the team stand-in (§6), with its tests.
3. **Pilot, free:** one blind tester (P6, U1) on the stand-in. Check that it
   is really blind and that its report has what §7 needs.
4. Free layer: P5–P8 and the cold reviewers, in parallel.
5. **Stop.** Report the free layer's findings; give the live layer's
   estimate; one trial job on Grok; Michele's go-ahead.
6. Live layer: P1–P3 alone, then the team's four rounds.
7. The verifier, then one report: a use case × persona table, the four
   qualities, and the fixes in order.
