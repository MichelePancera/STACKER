# The agents' instructions

What every agent is told, for everyone who uses the system: the first layer
of the rules (issue #13).

- `agents/<agent>/`: each agent's instructions (concierge, planner, author,
  retriever), split into parts, exactly as the agent receives them.
- `skills/<skill>/`: the skills of STACKER's Claude Code plugin, one folder
  each (`SKILL.md`, its `name:` the folder's, and anything it reads beside
  it). Adding a folder adds a skill; `python tools/build_plugin.py` copies
  them into `plugin/stacker/`, and `tests/test_plugin.py` fails until it has.
  A change for everyone is a pull request here.

**How the parts work.** A part is one file named `<n>_<name>.md`. The
number sets the order; the rest is the part's name, which the agent sees as
the part's heading (`2_teaching_choices.md` → "## Teaching choices") and
which the app will show. A folder named the same way groups parts under its
name (`4_STACK/1_question_text.md` → "STACK: Question text"). Inside a part,
sub-headings are `###`. Adding a part is adding a file; renaming a file
renames the part.

**The split is temporary** (Michele, 2026-10-15): we expect to change it.
To move text between parts and check nothing was lost:

    python tools/agent_prompts.py save BEFORE
    (move the text, rename the files)
    python tools/agent_prompts.py save AFTER
    python tools/agent_prompts.py compare BEFORE AFTER

The plan behind the split: `docs/rule_sorting_draft.md`, "The plan agreed
with Michele".

**Editing a part.** Write the text as the agent should read it. STACK's own
syntax (`{@a@}`, `{#expr#}`) is written as itself. A name in single braces
that the code fills in is a placeholder; keep it:

| Part | Placeholders |
|---|---|
| `agents/concierge/1_job.md` | `{bank_list}`, the configured banks |
| `agents/planner/6_reference.md` | `{cheat_sheet_list}`, the names of the cheat-sheets |
| `agents/author/1_job.md` | `{input_option_keys}`, the input options the fields accept |
| `agents/retriever/` | none (the cheat-sheets are added after it) |

A placeholder may move to another part of the same agent. The Author's worked
example is a part of its own (`agents/author/2_worked_example.md`), which the
tests use too; an edit must still read as fields the app can assemble.

**Your own copy of a part** (the web app's Pipeline › Instructions): anyone can change any part for
themselves. The copy is kept on their computer (`my_agents/` in the project,
untracked, or `MY_AGENTS_DIR`; in the desktop app, in the person's data
folder) at the same path as the part, and the agent reads it instead.
Back to default deletes it; a part left blank is switched off. Changing a part
for everyone is a pull request here.

House style for these files: one line per rule, no backstory, nothing the
code already enforces. A rule the code can check goes in the code.

**The layers on top** (issue #13, `agents/rules.py`), added after an agent's
instructions, each under its own heading: **This bank's rules**
(`bank_rules.md` at the root of the bank repo, as on main; a change is a pull
request, applied once someone with write access merges it), **My rules** (in
every bank: `my_rules.md` in the person's data folder) and **My rules for one
bank** (`my_rules_by_bank/`). The order is each person's own (drag and drop
on the Rules page); by default the more personal comes later and wins. The
Planner says so the first time two disagree.

**Remembering:** the Concierge and the Planner can save, change or remove one
rule in those layers from the chat (`remember_rule`, `agents/rules.py`); the
chat shows each save with Undo. A bank's rules take only what the person
asked for, and the agent says it changes a file shared with the whole bank.

My rules and the bank's rules are read and edited on the Pipeline's Rules tab (for the bank
last opened); these instructions on its Instructions tab. The agents' reference pages
(`reference/`) are on its Reference pages tab, with the person's own copies, added pages and switched-off pages
(`agents/reference_files.py`).
