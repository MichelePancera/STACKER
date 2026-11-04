"""Inline the mockup's sources into one page.

    python docs/webapp/mockup/build.py

Writes two files from src/:
  mockup.html            a complete page: open it in a browser from the repo.
  dist/artifact.html     the same page without <!doctype>/<html>/<head>/<body>,
                         the form the claude.ai artifact publisher expects
                         (it adds the document skeleton itself).
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
# Load order matters: core first, then data, components, screens, and app.js last (it renders).
JS = ["core.js", "samples.js", "banks.js", "book.js", "data.js", "components.js",
      "screens/shell.js", "screens/setup.js", "screens/questions.js", "screens/question.js",
      "screens/ai.js", "screens/editor.js", "screens/shared.js", "screens/moodle.js",
      "screens/materials.js", "screens/textbook.js", "screens/settings.js", "screens/desktop.js", "screens/conversations.js", "screens/design.js", "app.js"]


def main() -> None:
    css = (SRC / "styles.css").read_text(encoding="utf-8")
    js = "\n\n".join(f"/* ===== {name} ===== */\n" + (SRC / name).read_text(encoding="utf-8") for name in JS)
    # A literal "</script" inside the inlined code would end the script element early.
    js = js.replace("</script", "<\\/script")
    page = (SRC / "page.html").read_text(encoding="utf-8").replace("/*__CSS__*/", css).replace("/*__JS__*/", js)
    (HERE / "dist").mkdir(exist_ok=True)
    (HERE / "dist" / "artifact.html").write_text(page, encoding="utf-8")
    full = ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
            + page.replace("<div id=\"root\">", "</head>\n<body>\n<div id=\"root\">", 1) + "\n</body>\n</html>\n")
    (HERE / "mockup.html").write_text(full, encoding="utf-8")
    print(f"mockup.html {len(full) // 1024} KB; dist/artifact.html {len(page) // 1024} KB")


if __name__ == "__main__":
    main()
