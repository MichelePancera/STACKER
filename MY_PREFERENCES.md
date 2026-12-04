# My preferences: the personal layers of the onion

Everything you put in these files and folders is yours, on your computer only:
git ignores it, so it is never committed or shared. Only this file and each
folder's `README.md` are in the repo, to explain them. A fresh clone has the
folders with their README and none of the files: each file appears the first
time you save something into it, or you create it yourself.

The assistants' instructions are built in layers, from ours outwards to yours.
A file that doesn't exist, or is empty, adds nothing. To change something for
everyone instead, open a pull request on the repo.

| File / folder | What it is | Starts as |
|---|---|---|
| `my_agents/` | Your versions of the assistants' instruction parts. | empty folder (see its README) |
| `my_reference/` | Your versions of reference pages (cheat-sheets, STACK docs, examples, the app's help), and pages you add. | empty folders (see its README) |
| `my_rules.md` | Your rules, in every bank. One rule per line, plain Markdown. | empty: no rules |
| `my_rules_by_bank/` | Your rules for one bank only: `<bank name>.md`, one rule per line. | empty folder |
| `rules_order.json` | Which rules layer wins when two disagree: the LAST one in the list wins. `bank` = the bank's `bank_rules.md`, `mine` = `my_rules.md`, `mine_bank` = `my_rules_by_bank/<bank>.md`. | the default order |
| `my_pipelines/` | Pipelines you make: `<name>/pipeline.json`. | empty folder (see its README) |
| `my_checks/` | Your versions of the lists the code checks use. | empty folder (see its README) |
| `my_code/` | Your own code for a check. | empty folder (see its README) |
| `moodles.json` | Your Moodles: a name and an import page each, the first used first. | `[]`: none |

Not here:
- The team's layer is `bank_rules.md` at the root of each bank's own repo,
  changed by pull request.
- AI keys, STACK's address, the pipeline in use and the banks are in `.env` and
  `question_banks.json`.

You can edit every file by hand, from the app's pages (Rules, Pipeline ›
Instructions, Reference pages), or by asking Claude Code. All three write the
same files.

## Keeping them in another folder

To keep them all in one folder of your own (outside the repo, so they survive a
re-clone), move them there and add to `.env`:

```
MY_RULES_FILE=<folder>/my_rules.md          # my_rules_by_bank/ and rules_order.json follow it
MY_AGENTS_DIR=<folder>/my_agents
MY_REFERENCE_DIR=<folder>/my_reference
MY_PIPELINES_DIR=<folder>/my_pipelines
MY_CHECKS_DIR=<folder>/my_checks
MY_CODE_DIR=<folder>/my_code
MOODLES_FILE=<folder>/moodles.json
```

The desktop app doesn't read these: it keeps its own set in its data folder
(`%APPDATA%\STACK Authoring\`).
