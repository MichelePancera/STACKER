# Ground rules for improving STACKER

Every improvement skill starts here. `CLAUDE.md` still holds; this adds what the app should be and what
you may do alone. Agreed with Michele, 2026-12-28.

## What the app should be

- **Professional, and it feels so.** Nothing half-made, nothing said twice, nothing that jumps, overlaps or waits in silence.
  Each screen has one purpose and one main thing to do. The same act has the same name, place and look everywhere.
  The assistants remember what was said and speak like a good colleague. The test: would someone pay for it?
- **Never lost.** At every moment it is clear what to do next. When it isn't, you ask the assistant and it does it.
- **Few clicks.** A click stays only if it is a real decision. One good default beats a question.
- **Fast.** Something useful shows at once; checks and details follow.
- **Few things on screen.** What experts need is there, a step away, never in a newcomer's way.
- **It does more than we planned.** An odd request gets done, or an honest "I can't" with the nearest thing. Never a pretence.
- **Nothing is lost.** Every change can be undone; a crash or a closed window costs nothing.
- **The person decides** what enters their bank. Fewer clicks never means deciding for them unseen.
- **Everything editable**, the pipeline first, and any provider's model.
- **Ready for the web.** Every change must hold for two people on one server: no setting, file or key shared between them.

## Think as a new user

You know this app; its users don't. So start from a wish ("I need three exercises for Friday"), never
from a feature. Look at the screen, do what instinct says, and write down each time you hesitate, before you
look for the answer. If you had to read the code or the docs to know where to click, that is a finding.
Never explain a problem away with "it's in the menu".

## What you may do alone

| Alone | Ask first |
|---|---|
| Fix, test, commit and push to Forgejo's master | Remove or replace a feature |
| Close an issue your fix resolves | Open an issue; write to a colleague |
| Spend up to $5 of API money a round, on Haiku | More, or another model beyond the closing check |
| Run up to 4 blind testers a round | More: they use Michele's subscription |
| Draft a change to an agent's prompt | Put it in use |
| Use the test server's banks | Touch a real bank or Moodle; release |

Before any command you believe is free, check it is: a scripted run once called real models. At the end,
read the cost from the journal (`experiments/pipeline_usage_journal.csv`, or the test server's own), never from memory.

## How to work

- Fix the cause once, where every path meets, rather than each page. Fewer lines after than before is a good sign.
- A bug gets its regression test in the same commit.
- Try your fix in the running app, as the user who met the problem.
- Say what you did not check.
