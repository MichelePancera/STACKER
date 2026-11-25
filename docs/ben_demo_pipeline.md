# Ben system (demonstration): Ben Davies's kit as a STACKER pipeline

Michele, 2026-11-25: "Voglio che il sistema di Ben sia all'interno del nostro stacker. Come dimostrazione
... capace di fare tutto quello che fa. Però nel nostro sistema ... poi lo togliamo se è necessario. Voglio
solo dimostrare in una riunione che questa cosa è possibile." Decisions below are Claude's, at his word
("tutto il resto fallo tu con le tue raccomandazioni"), each open to his change.

## What it is

A third pipeline beside Ours and Small steps, `definitions/pipelines/ben_demo/`, titled "Ben system
(demonstration)". Chosen on the Pipeline page like the others; its graph shows Ben's four roles.

| His kit (`STACK-Authoring-Toolkit`, main 5c5a422) | In STACKER |
|---|---|
| `textbook-planner` plans the section, the person approves | the plan block: his planner's instructions, in our chat; the plan locked as ours is |
| `textbook-author` writes the XML, validates up to 3 rounds | the build block: his author's instructions, our model backend, his checks as its tools |
| `api-check`, `render-sweep`, `audit-draft`, `audit-test-inputs` | run as his own scripts, separate programs, on the draft; their output to the author |
| `textbook-reviewer` (fixes trivially or sends back) | a step of the build block after the checks pass |
| `textbook-enricher` (diagnostic feedback) | a step after the reviewer; his "sent back to the author" kept |
| style guide, checklist, showcase, prototypes, skills | read by his agents through a read tool, from his kit |
| publish to Moodle | not in this version: the question goes to our bank (PR), and Moodle's import file |

What STACKER adds around it, as for every pipeline: the bank (import-safe, branch, PR), the preview, the
review with the person, and our blind students if switched on.

## Decided

1. **His text is never copied into this repo.** `tools/fetch_ben_kit.py` clones his public repo at a fixed
   commit into `external/ben-toolkit/` (not tracked). The pipeline reads his agents' instructions and
   reference files from there; without it, the pipeline says how to fetch it and builds nothing. Removing
   the demo is deleting the pipeline folder and that one. (His kit is GPL v3; ours has no licence yet:
   Michele will decide. Running his scripts as separate programs, never importing them.)
2. **On our model backends, not through Claude Code.** His agents run in Claude Code with file and shell
   tools; here each runs through `backend.generate` with the few tools its job needs, so the demo works
   on any provider the app has (standing principle: model-agnostic). The models: his roles name none; ours
   pick one per agent in `agent.json`, as for every agent.
3. **One question per build,** as the app works. His unit is a section (several questions in one file);
   a section split into bank questions is the next step, not this one.
4. **No Moodle in this version** (Michele's choice of the two): the build ends at the import-safe file and
   the bank PR. A local Moodle in Docker (about 12 GB) for his final gate is possible after.

## Build order

1. Fetch the kit (`tools/fetch_ben_kit.py`), read its agents and reference files (`agents/ben_kit.py`).
2. His checks as one function each, on a file (`agents/ben_checks.py`).
3. The build block `ben`: author with his tools until his checks pass (3 rounds), reviewer, enricher.
4. The plan block `ben_planner`: his planner in our chat.
5. The pipeline file, its agents on the Pipeline page, the docs page, the tests.
6. One trial build (billed, about $1–3 on Sonnet), then the demo run.
