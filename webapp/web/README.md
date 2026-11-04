# The web app's pages

React + TypeScript, built with Vite. How to run them, with the server, is in the
repo's README ("The web app"). What they are and why: `docs/webapp_plan.md`
(sections 0, 3.1, 3.7) and `docs/webapp/tech_plan.md`.

- `src/styles/`: the design system, from the mockup (`docs/webapp/mockup/src/styles.css`).
- `src/components/ui.tsx`: its components, as the screens built so far need them.
- `src/editor/`: the hand editor's parts (its state with per-box undo, the PRT and INPUT/QTEST forms, the tree drawing); the page is `src/pages/EditorPage.tsx`. The forms come from the server's parser (`webapp/server/editor.py`), never one in the browser.
- `public/preview/`: the student preview's sandboxed frame (see `src/preview/StudentPreview.tsx`).
- `e2e/browser_test.py`: the browser test, desktop width, on a stand-in bank and a fake STACK-API.
- `tools/contrast_check.py`: WCAG contrast of every colour pair, both themes.
