# docs/pipeline: maps of the system and the pipeline

Maps of how everything works, built on 22 October 2026 (commit `1641969`) by
reading the code. Read them before mapping the code again: the two mappings
together took five agents and about 800k tokens.

| File | What it is |
|---|---|
| `pipeline_map.md` | The pipeline as text: every piece with its file and function. **Start here for the pipeline.** |
| `system_map.md` | Everything around it: the ways in, the web app's pages and server routes, the Streamlit UI, the desktop app, materials, outside systems. **Start here for the rest.** |
| `graph-core.js` | The drawing engine both graphs share: layout, arrows, the click-for-details panel, styles. |
| `pipeline-graph.js` | Data of the pipeline graph: 57 boxes, 58 arrows, each box with its explanation and file. |
| `system-graph.js` | Data of the system graph: 85 boxes, 74 arrows; the pipeline is one outlined region in it. |
| `check-graph.js` | `node docs/pipeline/check-graph.js`: checks both graphs, so no arrow crosses a box that isn't one of its ends and no label sits on a box. |
| `system.html` | The whole system map: the system graph, a table of the 15 pages, then the pipeline graph (https://claude.ai/artifact/8CF32FDq4pVrkRMt4GRxG4). |
| `full.html` | The pipeline in full detail (https://claude.ai/artifact/HkNH114kzsoq193xyCcgLe). |
| `summary.html` | The pipeline on one page (https://claude.ai/artifact/SPqPnsQNt6GSjuUZpoN6tn). |

About the pages:
- The `.html` files are page bodies with no `<html>` skeleton (the artifact host adds one).
- They load `graph-core.js`, then the graph data files they need, from the same folder.
- A page shows a graph with `<div data-graph="pipeline">` or `<div data-graph="system">`.
- The pages are private until shared from their Share menu.
- An Italian version of the pipeline map, without the graph, is at https://claude.ai/artifact/J9VBq1VQyk9WiP7p2169fk.

## Bringing it up to date

1. See what changed since the map: `git log --oneline 1641969..HEAD -- agents definitions webapp ui desktop packaging`, and the `PROJECT_LOG.md` entries since 2026-10-22.
2. Update only the affected sections of the two `.md` files, and the boxes and arrows in the graph data files.
3. Run `node docs/pipeline/check-graph.js` after moving anything.
4. Republish each page to its URL above. Pass the `.js` files it loads as supporting files: `graph-core.js` and `pipeline-graph.js`, plus `system-graph.js` for `system.html`.
5. Change the commit and date at the top of the files and pages.

`docs/architecture.html` is the older, higher-level design page (principles,
roadmap). Where the two disagree on how things work today, this folder is newer.
