# my_reference: your versions of the pages the assistants look up

| Folder here | Mirrors | What it holds |
|---|---|---|
| `stack-docs/cheat-sheets/` | `reference/stack-docs/cheat-sheets/` | the short sheets the Retriever picks for the Author |
| `stack-docs/on-demand/` | `reference/stack-docs/on-demand/` | STACK's full documentation pages |
| `examples/on-demand/` | `reference/examples/on-demand/` | example questions |
| `app/` | `documentation/docs/` | the app's help pages, as the Guide and Planner read them |

- A file at the same path as one of ours replaces it.
- An EMPTY file switches that page off: no assistant sees it.
- A file at a path we don't have is a page you've added (`.md`, `.xml` or `.txt`).
- Delete your file to go back to ours.

Only put pages INSIDE the four folders: every file there is read as a page.
This README is at the top level, where nothing is read.
Your copy of a help page changes what your assistants read, not the help site.
