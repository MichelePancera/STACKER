# The app's documentation

How to use STACKER, what its words mean, and how it works (issue #47), laid out as Open App Builder lays out theirs:

- `mkdocs.yml`: the settings and the menu, split by reader;
- `docs/`: one Markdown file per page, with the screenshots in `docs/assets/screens/`;
- `requirements.txt`: what builds it, pinned (Zensical, which reads `mkdocs.yml` as MkDocs would).

The same pages have three readers:

- **the site**: `python tools/build_docs.py` builds it into `site/` (untracked); every push to master publishes it at <https://michelepancera.github.io/STACKER/>, from the GitHub mirror (`.github/workflows/documentation.yml`); `.forgejo/workflows/documentation.yml` sends a second copy to IDEMS's pages server, <https://idemsinternational.pages.idems.international/STACKER/>, once its secret is set;
- **the app**: the **Documentation** link behind **?** opens it under `/help/`, at the page you are on;
- **the assistants**: the Guide, the Planner and the Coordinator read the same files on demand (`agents/app_docs.py`), with pictures as their alt text and links as paths.

```powershell
pip install -r documentation/requirements.txt
python tools/build_docs.py                    # the glossary from hints.json, then the site
zensical serve -f documentation/mkdocs.yml    # a live preview while you write
python tools/docs_screenshots.py              # the screenshots, on the stand-in
python -m pytest tests/test_documentation.py  # what keeps it true to the app
```

How to write a page: [docs/contributors/writing-pages.md](docs/contributors/writing-pages.md).
