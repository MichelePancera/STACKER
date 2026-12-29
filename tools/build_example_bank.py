"""
Fills definitions/banks/example, the bank a new person's first click opens (agents/computer_banks.py).

    python tools/build_example_bank.py --stack <a clone of maths/moodle-qtype_stack>

Thirteen of STACK's own sample questions, one for each thing worth seeing, with names a teacher would use, written
import-safe; and each one's first render from IDEMS's STACK server (previews/), so the first question is on the
screen at once, with no network. Run it again after changing a question, the list, or STACK's address
(webapp/server/desktop.py's IDEMS_STACK_API_URL): a kept render is found by the question's text and that address.
tests/test_computer_banks.py checks they still match.
"""

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from agents.moodle_import_defaults import make_import_safe  # noqa: E402

DEMO, LIBRARY = "stackdemo", "stacklibrary/Topics"
# (the folder in the bank, the name, STACK's file under samplequestions/)
QUESTIONS = [
    ("Calculus", "An integral with helpful feedback", f"{DEMO}/10_integration_with_feedback.xml"),
    ("Calculus", "Match functions with their derivatives", f"{DEMO}/70_Drag_drop_Using_images.xml"),
    ("Calculus", "Differentiate with the chain rule", f"{LIBRARY}/Calculus/Derivatives/Diff_Chain_1.xml"),
    ("Algebra", "Solve a quadratic line by line", f"{DEMO}/50_equivelence_reasoning.xml"),
    ("Algebra", "The sides of a rectangle", f"{LIBRARY}/Algebra/test_2_rectangle.xml"),
    ("Functions", "Odd and even functions", f"{DEMO}/35_odd_even_functions.xml"),
    ("Functions", "One function, four properties", f"{DEMO}/20_multiple_properties.xml"),
    ("Linear algebra", "Multiply two matrices", f"{LIBRARY}/LinearAlgebra/Matrix-Calculations/Matrices_Mult_1.xml"),
    ("Linear algebra", "Find the matrix from a picture",
     f"{LIBRARY}/LinearAlgebra/Transformations/JSXGraph-Find-matrix-from-effect-on-object.xml"),
    ("Proof and logic", "Put the proof in order", f"{DEMO}/90-Parsons-Proof-odd-iff-square-odd.xml"),
    ("Proof and logic", "A question in logic", f"{DEMO}/60_logic.xml"),
    ("Complex numbers", "A quadratic with complex roots", f"{LIBRARY}/Complex-Numbers/Quadratic_1.xml"),
    ("Science", "Speed of a cart, with units", f"{DEMO}/30_units_and_lab_data.xml"),
]

# The first question a new person sees: STACK's introduction, a page of its own, in one line that says what to do.
FIRST = "An integral with helpful feedback"
FIRST_SAYS = '<p><em>Get this one wrong first: type <code>{#(v-a)^(n+1)#}</code> and check it.</em></p>'

README = """# Example bank

Thirteen questions to look at, answer, change and break. One of them has a mistake in its model answer:
press **Analyze** and see which. They come from the samples
[STACK](https://github.com/maths/moodle-qtype_stack) is shipped with, under the same licence, [Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

`SOURCES.md` says where each one was and what was changed.
"""

SOURCES = """# Where these questions come from

`samplequestions/` in https://github.com/maths/moodle-qtype_stack, by STACK's authors, under the
[Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/) licence.

Changed here: their names, the introduction of the first one, their STACK version left blank, and settings STACK
leaves out written in full.

| Question | In STACK's samples |
|---|---|
{rows}
"""


def folder_for(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()


def write_questions(stack: str, out: str) -> list:
    """The questions, README and settings, in `out`; the questions' paths in the bank."""
    paths = []
    for group, name, source in QUESTIONS:
        with open(os.path.join(stack, "samplequestions", *source.split("/")), encoding="utf-8") as f:
            xml = f.read()
        xml, changed = re.subn(r"(<name>\s*<text>).*?(</text>)", lambda m: m.group(1) + escape(name) + m.group(2), xml, count=1, flags=re.S)
        if not changed:
            raise SystemExit(f"{source} has no name")
        if name == FIRST:
            xml, changed = re.subn(r'<br>\s*<div class="stack-comment">.*?</div>\s*<br>', lambda m: FIRST_SAYS, xml, count=1, flags=re.S)
            if not changed:
                raise SystemExit(f"{source}'s introduction isn't where it was")
        # The STACK version says which Moodle a question came from: these came from none of the person's.
        xml = re.sub(r"(<stackversion>\s*<text>).*?(</text>)", r"\1\2", xml, flags=re.S)
        slug = folder_for(name)
        path = f"{group}/{slug}/{slug}.xml"
        full = os.path.join(out, "questions", *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(make_import_safe(xml.replace("\r\n", "\n")))
        paths.append(path)
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(README)
    with open(os.path.join(out, "SOURCES.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(SOURCES.format(rows="\n".join(f"| {name} | `{source}` |" for _, name, source in QUESTIONS)))
    with open(os.path.join(out, "bank_settings.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"sharing": "private"}, indent=2) + "\n")
    return paths


def keep_renders(paths: list, out: str) -> None:
    """Each question opened once in the real server, on a folder of its own; what it kept goes in `out`/previews."""
    from fastapi.testclient import TestClient

    from agents import computer_banks
    from webapp.server import desktop
    from webapp.server.settings import Gh, KeyStore

    class NoGitHub(Gh):
        def login_name(self):
            return None, None

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        for name in ("STACK_API_URL", "QUESTION_BANKS_FILE", "QUESTION_BANK_ROOT"):
            os.environ.pop(name, None)
        # Kept under the address an installed app asks: with none set they were made by a STACK on this computer
        # (localhost:3080), where no installed app ever finds them (2026-12-29).
        os.environ["STACK_API_URL"] = desktop.IDEMS_STACK_API_URL
        app = desktop.create_desktop_app(home, "builder", 49998, key_store=KeyStore(environ={}), gh=NoGitHub())
        computer_banks.give_git_a_name(home)
        client = TestClient(app, base_url="http://127.0.0.1:49998", client=("127.0.0.1", 50000), headers={"origin": "http://127.0.0.1:49998"})
        client.get("/desktop/open?key=builder")
        made = client.post("/api/settings/banks/example")
        made.raise_for_status()
        for at in range(0, len(paths), 5):
            answer = client.post(f"/api/banks/{made.json()['name']}/ready", json={"paths": paths[at:at + 5]})
            answer.raise_for_status()
            for path, ready in answer.json()["questions"].items():
                render = (ready or {}).get("render")
                print(f"  {'kept' if render else 'NOT RENDERED'}  {path}")
        for part in ("renders", "plots"):
            if os.path.isdir(os.path.join(home, "previews", part)):
                shutil.copytree(os.path.join(home, "previews", part), os.path.join(out, computer_banks.PREVIEWS, part))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--stack", required=True, help="a clone of moodle-qtype_stack; read, never written")
    args = parser.parse_args()
    from agents.computer_banks import EXAMPLE_FOLDER
    shutil.rmtree(EXAMPLE_FOLDER, ignore_errors=True)
    paths = write_questions(args.stack, EXAMPLE_FOLDER)
    print(f"{len(paths)} questions in {EXAMPLE_FOLDER}")
    keep_renders(paths, EXAMPLE_FOLDER)


if __name__ == "__main__":
    main()
