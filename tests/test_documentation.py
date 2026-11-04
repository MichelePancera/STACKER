"""
The app's documentation (documentation/, issue #47) stays true to the app, and
the assistants read the same text people do (agents/app_docs.py).

What drifts first is caught here, without building the site: a page of the app
with no page in the documentation (or one described that is gone), a file
missing from the menu, a broken link, picture or glossary word, a link to a
STACK page the app keeps no copy of, a glossary list behind hints.json, and a
button verb no page names. The site's own strict build (tools/build_docs.py)
catches the rest.
"""

import json
import re
from pathlib import Path

import pytest

from agents import app_docs, reference_files
from tools import build_docs

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "documentation" / "docs"
PAGES_JSON = ROOT / "webapp" / "web" / "src" / "shell" / "pages.json"
ACTIONS_JSON = ROOT / "webapp" / "web" / "src" / "next" / "actions.json"

MARKDOWN = sorted(p.relative_to(DOCS).as_posix() for p in DOCS.rglob("*.md"))
LINK = re.compile(r"(!?)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*(?:\{#([^}]+)\})?\s*$", re.M)
FENCE = re.compile(r"^(`{3,}|~{3,}).*?^\1", re.S | re.M)
INLINE_CODE = re.compile(r"`[^`\n]+`")


def _text(path: str) -> str:
    return (DOCS / path).read_text(encoding="utf-8")


def _without_code(text: str) -> str:
    """The page without its code, fenced or inline: a link or heading shown as an example isn't one."""
    return INLINE_CODE.sub("", FENCE.sub("", text))


def _anchors(path: str) -> set:
    return {found.group(2) or app_docs.slug(found.group(1)) for found in HEADING.finditer(_without_code(_text(path)))}


def _listed_pages() -> list:
    pages = json.loads(PAGES_JSON.read_text(encoding="utf-8"))["pages"]
    return [page["id"] for page in pages if page.get("level") != "unlisted"]


# --- Every page of the app has its page, and only those -----------------------------

def test_every_page_of_the_app_has_its_page_in_the_documentation():
    missing = [page_id for page_id in _listed_pages() if f"pages/{page_id}.md" not in MARKDOWN]
    assert not missing, f"no documentation page for {missing}: add documentation/docs/pages/<id>.md"


def test_no_documentation_page_describes_a_page_the_app_no_longer_has():
    ids = set(_listed_pages())
    described = [p for p in MARKDOWN if p.startswith("pages/") and p != "pages/index.md"]
    gone = [p for p in described if Path(p).stem not in ids]
    assert not gone, f"{gone} describe no page in pages.json"
    for path in described:
        assert app_docs.front_matter(_text(path)).get("page") == Path(path).stem, f"{path}: its page: isn't its id"


# --- The menu, and what every page starts with -----------------------------------------

def test_every_page_is_in_the_menu_once_and_every_menu_entry_is_a_page():
    listed = [path for _section, path in app_docs.nav_entries()]
    assert len(listed) == len(set(listed)), "a page is in the menu twice"
    assert sorted(listed) == MARKDOWN, (
        f"not in mkdocs.yml's nav: {sorted(set(MARKDOWN) - set(listed))}; "
        f"in the nav but no file: {sorted(set(listed) - set(MARKDOWN))}")


@pytest.mark.parametrize("path", MARKDOWN)
def test_every_page_has_its_one_line_and_a_title(path):
    text = _text(path)
    assert app_docs.front_matter(text).get("description"), f"{path}: no description in its front matter"
    assert re.search(r"^# ", _without_code(text), re.M), f"{path}: no title"


# --- Links, pictures and glossary words lead somewhere ------------------------------------

@pytest.mark.parametrize("path", MARKDOWN)
def test_every_link_and_picture_leads_somewhere(path):
    folder = (DOCS / path).parent
    for picture, target in LINK.findall(_without_code(_text(path))):
        if re.match(r"^[a-z]+:", target):
            continue  # another site: STACK's documentation has its own test below
        address, _sep, anchor = target.partition("#")
        landing = (folder / address).resolve() if address else DOCS / path
        assert landing.is_file(), f"{path}: {target} leads nowhere"
        if anchor:
            assert anchor in _anchors(landing.relative_to(DOCS).as_posix()), f"{path}: no heading #{anchor} in {address or path}"
        if picture:
            assert alt_text_of(_text(path), target), f"{path}: the picture {target} has no alt text"


def alt_text_of(text: str, target: str) -> str:
    found = re.search(r"!\[([^\]]*)\]\(" + re.escape(target), text)
    return found.group(1).strip() if found else ""


def test_every_screenshot_is_shown_by_a_page():
    shown = {target.rsplit("/", 1)[-1] for path in MARKDOWN for _p, target in LINK.findall(_text(path)) if "screens/" in target}
    files = {p.name for p in (DOCS / "assets" / "screens").glob("*.png")}
    assert not files - shown, f"pictures no page shows: {sorted(files - shown)}"


def test_every_link_to_stack_documentation_has_the_apps_copy():
    for path in MARKDOWN:
        for _picture, target in LINK.findall(_without_code(_text(path))):
            if target.startswith(app_docs.STACK_DOCS_URL):
                assert app_docs.stack_copy(target), f"{path}: {target} isn't a page the app keeps a copy of"


# --- The words: the glossary and the buttons ---------------------------------------------

def test_the_glossary_list_matches_hints_json():
    assert build_docs.glossary_is_current(), "run python tools/build_docs.py: the glossary is behind hints.json"


def test_the_glossary_list_is_remade_between_its_markers():
    made = build_docs.glossary_text(f"before\n{build_docs.BEGIN}\nTHE-OLD-LIST\n{build_docs.END}\nafter")
    assert made.startswith("before\n") and made.endswith("after") and "THE-OLD-LIST" not in made
    first_word = next(iter(build_docs.hint_words()))
    assert f"### {first_word}\n" in made
    with pytest.raises(ValueError):
        build_docs.glossary_text("no markers")


def _verbs_in_use(verbs: dict) -> dict:
    """The verbs some page shows: named by a page's states (next/<page>.json) or by the pages' code."""
    web = ROOT / "webapp" / "web" / "src"
    sources = [p for p in (web / "next").glob("*.json") if p.name != "actions.json"]
    sources += [p for p in web.rglob("*.ts*") if p.suffix in (".ts", ".tsx")]
    text = "\n".join(p.read_text(encoding="utf-8") for p in sources)
    return {name: verb for name, verb in verbs.items() if re.search(rf"[\"']{re.escape(name)}[\"']", text)}


def test_every_button_verb_is_named_on_some_page():
    verbs = _verbs_in_use(json.loads(ACTIONS_JSON.read_text(encoding="utf-8"))["verbs"])
    everything = "\n".join(_text(path) for path in MARKDOWN)
    # A label with a part the page fills ("Back to issue #{number}") has no fixed words to look for.
    labels = [verb["label"] for verb in verbs.values() if "{" not in verb["label"]]
    missing = [label for label in labels if label.rstrip(" ↗") not in everything]
    assert not missing, f"no page names these buttons: {missing}"


# --- The assistants' view of the same pages ---------------------------------------------------

def test_the_assistants_menu_lists_every_page_in_the_menus_order_with_its_line():
    menu = app_docs.menu()
    order = [f"app/{path}" for _section, path in app_docs.nav_entries()]
    positions = [menu.index(path + " — ") for path in order]
    assert positions == sorted(positions)
    assert "app/pages/editor.md — " in menu and app_docs.front_matter(_text("pages/editor.md"))["description"] in menu
    assert "Using the app › Questions:" in menu


def test_a_page_as_the_assistants_read_it_has_words_for_pictures_and_paths_for_links():
    seen = app_docs.read("app/pages/editor.md")
    assert not seen.startswith("---") and "![" not in seen and "](../" not in seen
    assert "[Picture: " in seen
    assert "](app/" in seen, "links to other pages become paths read_app_docs takes"
    # The same page asked for without the folder, as a page's own links write it.
    assert app_docs.read("pages/editor.md") == seen


def test_a_link_to_stack_becomes_the_apps_own_copy():
    seen = app_docs.agent_view("app/concepts/stack.md", _text("concepts/stack.md"))
    assert "(stack-docs/Authoring/Variables.md)" in seen
    assert app_docs.read("stack-docs/Authoring/Variables.md").startswith("#")


def test_search_finds_the_section_a_question_is_about():
    found = app_docs.search("how do I get a question into Moodle")
    assert found.startswith("The best matches")
    assert "Moodle" in found.split("\n\n")[1]
    # A rare word outweighs a common one: "reports" decides, not "off", which half the pages use.
    assert app_docs.search("turn off reports").split("\n\n")[1].startswith("--- app/pages/settings.md#reports")
    assert app_docs.search("").startswith("Error")
    assert app_docs.search("zzzzqqq").startswith("Nothing")


def test_an_unknown_page_says_where_the_list_is():
    assert app_docs.read("app/pages/nothing.md").startswith("Error") and "menu" in app_docs.read("app/pages/nothing.md")
    assert app_docs.execute({}).startswith("The app's documentation")
    assert app_docs.execute({"words": "Add to bank"}).startswith("The best matches")


def test_the_menu_of_mkdocs_yml_is_read_with_its_sections():
    entries = app_docs.nav_entries("site_name: x\nnav:\n  - Home: index.md\n  - Using:\n      - Q:\n          - pages/a.md\n"
                                   "      - pages/b.md\nmarkdown_extensions:\n  - toc\n")
    assert entries == [("", "index.md"), ("Using › Q", "pages/a.md"), ("Using", "pages/b.md")]


# --- The same pages through agents/reference_files.py, like every reference page --------------

def test_the_documentation_is_a_reference_folder_of_markdown_pages_only():
    pages = reference_files.pages_in("app")
    assert "app/pages/editor.md" in pages and all(path.endswith(".md") for path in pages)
    assert reference_files.page("app/assets/screens/editor.png") is None, "a picture isn't a page"


def test_my_copy_of_a_documentation_page_is_what_my_assistants_read():
    reference_files.save_my_page("app/pages/editor.md", "---\ndescription: Mine.\n---\n# The editor, my way\n")
    assert app_docs.read("app/pages/editor.md").startswith("# The editor, my way")
    assert "app/pages/editor.md — The editor, my way: Mine." in app_docs.menu()
    reference_files.reset_my_page("app/pages/editor.md")
    assert not app_docs.read("app/pages/editor.md").startswith("# The editor, my way")


def test_a_page_of_my_own_comes_after_the_menus_pages():
    reference_files.add_my_page("app/my-notes.md", "---\ndescription: My notes.\n---\n# My notes\n")
    assert app_docs.menu().rstrip().endswith("app/my-notes.md — My notes: My notes.")


# --- Who reads it ------------------------------------------------------------------------------

def test_the_assistants_that_talk_with_the_person_have_the_tool():
    from agents.concierge import build_concierge_tools
    from agents.orchestrator import build_tools as coordinator_tools
    from agents.planner import PLANNER_TOOLS
    for tools in (build_concierge_tools(), PLANNER_TOOLS, coordinator_tools("Stand-in bank")):
        assert app_docs.READ_APP_DOCS in [tool["name"] for tool in tools]


def test_the_planner_reads_it_through_its_executor():
    from agents.planner import _planner_executor
    assert _planner_executor(None, None)(app_docs.READ_APP_DOCS, {"path": "menu"}).startswith("The app's documentation")


def test_their_instructions_say_when_to_read_it():
    for part in ("concierge/2_talk.md", "planner/3_talk.md", "orchestrator/1_job.md"):
        assert "read_app_docs" in (ROOT / "definitions" / "agents" / part).read_text(encoding="utf-8"), part


# --- The help under /help/ ---------------------------------------------------------------------

def test_the_help_says_how_to_build_it_until_it_is_built(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from webapp.server.app import _Help
    app = FastAPI()
    app.mount("/help", _Help(directory=str(tmp_path), html=True, check_dir=False), name="help")
    client = TestClient(app)
    answer = client.get("/help/")
    assert answer.status_code == 404 and "tools/build_docs.py" in answer.text
    (tmp_path / "pages" / "editor").mkdir(parents=True)
    (tmp_path / "index.html").write_text("<p>front</p>", encoding="utf-8")
    (tmp_path / "pages" / "editor" / "index.html").write_text("<p>editor</p>", encoding="utf-8")
    assert client.get("/help/").text == "<p>front</p>"
    assert client.get("/help/pages/editor/").text == "<p>editor</p>", "built after start-up, shown without a restart"


def test_the_server_mounts_the_help(tmp_path):
    from tests.test_webapp_server import _client
    assert "help" in [getattr(route, "name", None) for route in _client(tmp_path).app.routes]
