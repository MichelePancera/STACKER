---
name: check-question
description: Check a STACK question (a Moodle XML file) the way STACKER's build checks one. Use when the person wants a question they wrote or edited checked, or asks what is wrong with one.
---

# Check a STACK question with STACKER

- `check_question`: STACK renders it, its test cases pass on each variant, nothing a student sees is placeholder text.
- `observe_qtests`: the answers the build tries (model answers, other forms, near misses, the named mistakes, follow-through) on every variant; `save_as` writes the question with the steady outcomes kept as test cases.
- `display_check`: each variant as a student reads it.
- `unreached_routes`: the routes no test case reaches.
- `preview`: the question to try in a browser.
- `local_checks`: the same checks on STACKER's fields format, before STACK.

Report what each says in plain words, and change the question only when the person asks.
