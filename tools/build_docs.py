"""
Build the app's documentation (documentation/, issue #47).

    python tools/build_docs.py            # the glossary from hints.json, then the site
    python tools/build_docs.py --check    # only say whether the glossary is current (exit 1 if not)

1. THE GLOSSARY'S FIRST LIST is made from webapp/web/src/shell/hints.json, the
   one-line meanings the app shows when the pointer rests on a word. It is
   written between two markers in documentation/docs/glossary.md, so a word is
   changed in one place and the screen and the glossary say the same.
   tests/test_documentation.py fails while the list is stale.
2. THE SITE: Zensical (documentation/requirements.txt) builds
   documentation/mkdocs.yml into documentation/site/, strict, so a broken link
   or a page missing from the menu stops the build. The web server serves it
   under /help/ (webapp/server/app.py).
"""

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HINTS = os.path.join(ROOT, "webapp", "web", "src", "shell", "hints.json")
GLOSSARY = os.path.join(ROOT, "documentation", "docs", "glossary.md")
MKDOCS_YML = os.path.join(ROOT, "documentation", "mkdocs.yml")
BEGIN = "<!-- BEGIN hints.json: made by python tools/build_docs.py; change a word in webapp/web/src/shell/hints.json -->"
END = "<!-- END hints.json -->"


def hint_words() -> dict:
    """hints.json's words and their lines, in its own order, without its notes."""
    with open(HINTS, encoding="utf-8") as f:
        hints = json.load(f)
    return {word: line for word, line in hints.items() if not word.startswith("_")}


def glossary_list() -> str:
    """The generated list: one heading per word (its anchor is the word's slug), then its line."""
    return "\n\n".join(f"### {word}\n\n{line}" for word, line in hint_words().items())


def glossary_text(current: str) -> str:
    """`current` with the list between the markers made anew. ValueError when the markers are missing."""
    if BEGIN not in current or END not in current:
        raise ValueError(f"{GLOSSARY} has lost its markers: put back\n{BEGIN}\n{END}")
    before, rest = current.split(BEGIN, 1)
    _old, after = rest.split(END, 1)
    return f"{before}{BEGIN}\n\n{glossary_list()}\n\n{END}{after}"


def glossary_is_current() -> bool:
    with open(GLOSSARY, encoding="utf-8") as f:
        current = f.read()
    return glossary_text(current) == current


def write_glossary() -> bool:
    """Write the list; True when the file changed."""
    with open(GLOSSARY, encoding="utf-8") as f:
        current = f.read()
    made = glossary_text(current)
    if made != current:
        with open(GLOSSARY, "w", encoding="utf-8", newline="\n") as f:
            f.write(made)
    return made != current


def build_site() -> int:
    """Zensical's strict build of mkdocs.yml; its exit code."""
    command = [sys.executable, "-m", "zensical", "build", "--strict", "--clean", "-f", MKDOCS_YML]
    try:
        return subprocess.run(command, cwd=os.path.dirname(MKDOCS_YML)).returncode
    except FileNotFoundError:
        print("Zensical isn't installed: pip install -r documentation/requirements.txt", file=sys.stderr)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the app's documentation.")
    parser.add_argument("--check", action="store_true", help="only check that the glossary matches hints.json")
    args = parser.parse_args()
    if args.check:
        if glossary_is_current():
            print("The glossary matches hints.json.")
            return 0
        print("The glossary is stale: run python tools/build_docs.py", file=sys.stderr)
        return 1
    if write_glossary():
        print("Glossary: made anew from hints.json.")
    return build_site()


if __name__ == "__main__":
    sys.exit(main())
