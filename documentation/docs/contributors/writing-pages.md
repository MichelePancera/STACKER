---
description: How to write or change a page of this documentation so it serves people and the assistants alike, and what the tests check.
---
# Writing a page

Two kinds of reader use these pages: people, on this site and from **?** in the app, and the assistants, who read the same files when someone asks them about the app. There is one text for both, so write every page with both in mind.

## Where pages go

| Folder | What goes there |
|---|---|
| `start/` | Installing the app and the first steps. |
| `pages/` | One file per page of the app, named by the page's id in `webapp/web/src/shell/pages.json` (`editor.md`, `quizzes.md`, ...). |
| `tasks/` | How to do one thing, step by step, across pages. |
| `concepts/` | How one part of the app works. |
| `glossary.md` | The words. The first list is made from `webapp/web/src/shell/hints.json`: change a word there, not here. |
| `developers/`, `contributors/` | For people working on the app or on these pages. |

A new page also goes in the `nav` of `documentation/mkdocs.yml`. The tests check that each one is there.

## Every page starts the same way

```markdown
---
description: One line on what the page is for. The assistants choose pages by it.
page: editor
---
# The editor
```

Only a page in `pages/` has `page:`, which holds its id in `pages.json`. Put the description in double quotes when it holds a colon (`description: "Moodle: a file you import"`), or the build stops.

## A page of the app has this shape

1. One or two sentences: what the page is for and how you get to it.
2. Its screenshot, with alt text that says what matters on it.
3. `## What it shows`: each part of the page, from top to bottom.
4. `## Buttons`: each button in bold, named exactly as on the screen, and what happens after it.
5. `## Next`: where people usually go from here.
6. `## See also` (optional): links to related tasks and concepts.

A task page is a numbered list of steps, each naming the page and the button. A concept page explains one idea, with a diagram where a picture says it faster.

## Writing for people and for the assistants

- **Short.** Say what someone needs to use the page. Leave out how the code does it.
- **The screen's own words, in bold**: **Add to bank**, not "the merge button". If a label changes in the app, change it here in the same commit.
- **One heading per part**, so an assistant can open the section a question is about.
- **Every fact in the text.** The assistants don't see pictures, only their alt text. Never write "as shown above".
- **The app as it is today.** No dates, no history, no plans. Leave out anything not built yet.
- **Plain words.** Link a STACK or git word to the [glossary](../glossary.md) the first time a page uses it, for example `[draft](../glossary.md#draft)`.
- **Diagrams in Mermaid**, written as text in the page so anyone can edit them:

  ````markdown
  ```mermaid
  flowchart LR
    Plan --> Build --> Review --> Bank[In your bank]
  ```
  ````

- **Say where the person decides.** The app speeds up what it makes sense to speed up, and stops where the person's judgment matters. Mark each such point with a short box:

  ```markdown
  !!! note "You decide"
      Whether the plan is right. Nothing is built until you press **Build it**.
  ```

  Where it applies, also say how the person can step in: by hand, or by asking in the chat. See [What the app does, and what you decide](../concepts/you-decide.md).

- **No instructions for the assistants here.** A line such as "say so when this page doesn't cover it" belongs in their own instructions (`definitions/agents/`), because people read these pages too.

## STACK: a line and a link

These pages explain the app, not STACK. STACK has its own documentation. Where a page meets a STACK idea (an answer test, a potential response tree, question variables), give it one line, just enough to use the app, and link to the official page, for example [Answer tests](https://docs.stack-assessment.org/en/Authoring/Answer_Tests/). Don't copy or retell STACK's documentation here.

Choose a page the app also keeps a copy of, under `reference/stack-docs/on-demand/`. The assistants are sent to that copy, and the tests check that it exists. The address is the copy's path with `.md` (or `/index.md`) replaced by `/`, after `https://docs.stack-assessment.org/en/`.

## Screenshots

`python tools/docs_screenshots.py` takes them in the stand-in app (`webapp/server/standin.py`: practice banks, no real bank, nothing billed), at desktop width, and saves them as `assets/screens/<id>.png`. Run it again after a page changes, and don't edit the pictures by hand. To add one, add its address to the list in the script, then reference it as `![What matters on it](../assets/screens/<id>.png)`.

## Building and previewing

```powershell
pip install -r documentation/requirements.txt
python tools/build_docs.py          # the glossary from hints.json, then the site into documentation/site/
zensical serve -f documentation/mkdocs.yml   # a live preview while you write
```

The app's **?** links to the built site under `/help/`.

## What the tests check

`tests/test_documentation.py` checks that:

- every page of the app has its page here, and no page here describes a page the app no longer has;
- every file is in the menu, and every menu entry is a file;
- every page has a `description`;
- every link to another page, picture or glossary word leads somewhere;
- every link to STACK's documentation points at a page the app keeps a copy of;
- the glossary's list matches `hints.json`;
- every button verb in `webapp/web/src/next/actions.json` appears on some page.
