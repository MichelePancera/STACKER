---
description: "Where someone joining the project starts: setting it up, how the code is laid out, where decisions are recorded, and how the tests work."
---
# Developers

This documentation is for the people using the app. For working on the app itself, the repository's own files are the source, kept beside the code they describe.

| To... | Read |
|---|---|
| Set the project up from scratch | [README.md](https://git.idems.international/IDEMSInternational/STACKER/src/branch/master/README.md) |
| Learn the rules for working in the repository | [CLAUDE.md](https://git.idems.international/IDEMSInternational/STACKER/src/branch/master/CLAUDE.md) |
| See how the pipeline works, piece by piece | [docs/pipeline/pipeline_map.md](https://git.idems.international/IDEMSInternational/STACKER/src/branch/master/docs/pipeline/pipeline_map.md) |
| See the UI, the server and the desktop app | [docs/pipeline/system_map.md](https://git.idems.international/IDEMSInternational/STACKER/src/branch/master/docs/pipeline/system_map.md) |
| See how the pieces fit together | [docs/architecture.html](https://git.idems.international/IDEMSInternational/STACKER/src/branch/master/docs/architecture.html) |
| Find why a decision was made | [PROJECT_LOG.md](https://git.idems.international/IDEMSInternational/STACKER/src/branch/master/PROJECT_LOG.md), newest first |
| Learn the house rules every question follows | [AUTHORING_RULES.md](https://git.idems.international/IDEMSInternational/STACKER/src/branch/master/AUTHORING_RULES.md) |
| Change what an assistant is told | `definitions/agents/<agent>/`, one file per part |

## The tests

`tests/` needs no API key, no Docker and no question bank. Run the ones a change can affect:

```powershell
python tools/affected_tests.py --run
```

## This documentation

The pages are in `documentation/docs/`. The assistants read the same files (`agents/app_docs.py`). See [Writing a page](../contributors/writing-pages.md).
