---
name: analyze
description: Analyze a set of STACK questions - a question bank, part of one, a folder or a Moodle export - as a whole made of groups (units, quizzes, a course): a bank organizer groups them with the person, every question is checked, each group is reviewed (a sequence in order, or a set), the whole is studied as teaching (what students learn, what is never asked, which usual mistakes get an answer), what is missing is found, and the fixes the person chooses go to a batch, a Planner and an author for each question. Use when the person asks to analyze, review, audit or check a bank, a quiz, a course or several questions, or how good a quiz is as teaching.
---

<!-- This repo's door to the skill, with no plugin installed. The skill itself is
definitions/skills/analyze/SKILL.md (the plugin copies it); tests/test_bank_analysis.py keeps the two descriptions the same. -->

Read `definitions/skills/analyze/SKILL.md` and follow it.

Here the steps run as a command, not as the `analyze` tool: `python -m agents.bank_analysis <action>`, every argument an option of the same name. Use the repo's own Python if there is one (`.venv/bin/python`, on Windows `.venv\Scripts\python`); on a Mac with none, `python3`. E.g.:
- `python -m agents.bank_analysis start --bank calculus --only "*limits*"`
- `python -m agents.bank_analysis check --run <run>` (the check goes on in the background; each call waits up to a minute for news; `--every` for the other random variants)
- `python -m agents.bank_analysis review_batches --run <run> --describe missing`
- `python -m agents.bank_analysis decide --run <run> --finding F3 --path "*" --choice batch`
- `python -m agents.bank_analysis groups --run <run> --text "<the edited groups>"`
