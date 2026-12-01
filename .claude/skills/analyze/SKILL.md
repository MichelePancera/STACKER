---
name: analyze
description: Analyze a set of STACK questions - a question bank, part of one, a folder or a Moodle export - and say in the chat what could be improved (what fails, grading that marks right answers wrong, teaching, whether a part checks understanding), write description files if the person wants them, then guide the fixes one finding at a time. Use when the person asks to analyze, review, audit or check a bank or several questions.
---

<!-- This repo's door to the skill, with no plugin installed. The skill itself is
definitions/skills/analyze/SKILL.md (the plugin copies it); tests/test_bank_analysis.py keeps the two descriptions the same. -->

Read `definitions/skills/analyze/SKILL.md` and follow it.

Here the steps run as a command, not as the `analyze` tool: `python -m agents.bank_analysis <action>`, every argument an option of the same name, e.g.:
- `python -m agents.bank_analysis start --bank calculus --only "*limits*"`
- `python -m agents.bank_analysis check --run <run>` (the check goes on in the background; each call waits up to a minute for news)
- `python -m agents.bank_analysis review_batches --run <run> --describe missing`
- `python -m agents.bank_analysis decide --run <run> --finding F3 --path "*" --choice fixed`
