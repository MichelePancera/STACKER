"""
The app's map stays tied together (docs/ui_restructure.md section 6.3).

The web app's pages are written once, in webapp/web/src/shell/pages.json (their addresses,
places, names, parents, what the assistants and the "Sees:" line call them), each page's
states and next steps in next/<page>.json, and the buttons as verbs from next/actions.json.
These tests tie that data to what reads it: App.tsx's views, the assistants' page names
(agents/show_page_tool.py), the "Sees:" words (agents/app_service.py), the front end's
literal <NextSteps page=... state=...>, and the roads.

Test 7 (retired words) is on since the integration step of 2026-10-30, and reads toasts and
strings built in code too. Test 4 (every basic page has a way forward) stays off until the page
slices S1-S6, not built that day, write the next/ files.
"""

import json
import re
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "webapp" / "web" / "src"
PAGES_FILE = WEB / "shell" / "pages.json"
NEXT = WEB / "next"


def _map() -> dict:
    return json.loads(PAGES_FILE.read_text(encoding="utf-8"))


def _pages() -> list:
    return _map()["pages"]


def _address_parts(path: str) -> set:
    """The parts of an address a page's name can use: ":bank" -> bank, "*" -> path."""
    return {seg[1:] for seg in path.split("/") if seg.startswith(":")} | ({"path"} if "*" in path.split("/") else set())


def _actions() -> dict:
    return json.loads((NEXT / "actions.json").read_text(encoding="utf-8"))


def _next_files() -> dict:
    """Every page's states, by its file's name; notes (keys starting with _) left out."""
    files = {}
    for path in NEXT.glob("*.json"):
        if path.stem == "actions":
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        files[path.stem] = {key: state for key, state in data.items() if not key.startswith("_")}
    return files


def _front_end_sources() -> list:
    return [p for p in WEB.rglob("*.ts*") if p.suffix in (".ts", ".tsx")]


# --- 1. The list itself ---------------------------------------------------------------------------

def test_page_ids_and_addresses_are_unique():
    pages = _pages()
    ids = [p["id"] for p in pages]
    assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]
    # Two pages may share an address only when a query tells them apart (Instructions, Reference pages).
    addresses = []
    for p in pages:
        query = tuple(sorted((p.get("query") or {}).items()))
        addresses += [(path, query) for path in [p["path"], *p.get("also", [])]]
    assert len(addresses) == len(set(addresses)), addresses


def test_places_parents_tabs_and_redirects_name_real_pages():
    data = _map()
    ids = {p["id"] for p in data["pages"]}
    places = {place["id"]: place for place in data["places"]}
    for page in data["pages"]:
        assert page["place"] is None or page["place"] in places, page
        assert page["parent"] is None or page["parent"] in ids, page
        assert page["level"] in ("basic", "expert", "unlisted"), page
    for place in data["places"]:
        assert place["home"] in ids, place
        assert place["side"] in ("work", "how"), place
    # The top bar's places of your work, in this order (docs/ui_restructure.md 2.1; To do split
    # into In progress and Issues, 2026-11-09; the Moodle place taken away the same day: its
    # download is on Questions, its setup in Settings › Moodle, its quizzes under Questions).
    work = sorted((p for p in data["places"] if p["side"] == "work"), key=lambda p: p["order"])
    # Overview first since 2026-11-09: what choosing a bank opens.
    assert [p["label"] for p in work] == ["Overview", "Questions", "In progress", "Issues"]
    assert all(p["place"] == "questions" for p in data["pages"] if p["id"] in ("quizzes", "quiz", "quiz_editor", "new_quiz"))
    by_id = {p["id"]: p for p in data["pages"]}
    for area in data["areas"]:
        assert area["place"] in places, area
        for tab in area["tabs"]:
            assert tab in ids, (area["id"], tab)
            assert by_id[tab]["place"] == area["place"], (area["id"], tab)
    for redirect in data["redirects"]:
        assert redirect["to"] in ids, redirect


def test_a_part_named_in_a_page_s_name_is_in_its_address():
    for page in _pages():
        for part in re.findall(r"\{(\w+)\}", page["label"]):
            assert part in _address_parts(page["path"]), (page["id"], part)


def test_every_field_is_fixed_or_layerable():
    data = _map()
    schema = data["schema"]
    for kind, rule in schema.items():
        assert not set(rule["fixed"]) & set(rule["layerable"]), kind
    for kind, items in (("page", data["pages"]), ("place", data["places"]), ("area", data["areas"]),
                        ("redirect", data["redirects"])):
        allowed = set(schema[kind]["fixed"]) | set(schema[kind]["layerable"])
        for item in items:
            assert set(item) <= allowed, (kind, item.get("id", item), set(item) - allowed)


def test_the_back_link_names_the_page_it_goes_to():
    """
    Issue #23's leftovers (docs/ui_restructure.md 7): the back link to a new quiz said "New
    question", to a batch "Issue", to the quizzes "Back": each page's name now comes from the
    list (backTrail.ts labelFor reads it), so these are the names.
    """
    labels = {p["id"]: p["label"] for p in _pages()}
    assert labels["new_quiz"] == "New quiz"
    assert labels["batch"] == "Batch for issue #{number}"
    assert labels["pipeline"] == "Assistants"
    assert labels["quizzes"] == "Quizzes"
    source = (WEB / "shell" / "backTrail.ts").read_text(encoding="utf-8")
    assert 'export { labelFor } from "./pages"' in source and "RegExp" not in source


def test_every_page_has_a_view_in_app_tsx():
    """App.tsx builds one route per address from the list; a page with no view would open nothing."""
    source = (WEB / "App.tsx").read_text(encoding="utf-8")
    block = source[source.index("const VIEWS"):source.index("};", source.index("const VIEWS"))]
    views = set(re.findall(r"^\s+(\w+): <", block, re.M))
    assert {p["id"] for p in _pages()} == views


# --- 2. The pages the assistants can open ---------------------------------------------------------

def test_the_pages_the_assistants_open_are_the_list_s():
    from agents.show_page_tool import PAGES
    named = {p["agent"] for p in _pages() if p.get("agent")}
    assert named == set(PAGES) - {"back", "forward"}
    source = (WEB / "shell" / "agentNavigation.ts").read_text(encoding="utf-8")
    cases = set(re.findall(r'case "([a-z_]+)"', source))
    assert cases <= named, cases - named


# --- 3. What the "Sees:" line calls each page -------------------------------------------------------

# Screens agents/app_service.py leaves silent on purpose: the AI author's page (its conversation is
# already about its question) and pages outside a bank's work (Setup, Design).
SILENT_SCREENS = {"ai", "other"}


def test_every_screen_is_one_the_sees_line_words():
    # What the assistant hears about the screen (screen_note, the same place words the "Sees:" line
    # shows the person); the screen as useScreen sends it, with the bar's place and the page's name.
    from agents.app_service import screen_note
    screen = {"bank_name": "B", "relative_path": "algebra/q.xml", "title": "T", "request_number": 1}
    places = {place["id"]: place["label"] for place in _map()["places"]}
    for page in _pages():
        if page["screen"] in SILENT_SCREENS:
            continue
        sent = {**screen, "page": page["screen"], "place": places.get(page["place"], ""), "label": page["label"]}
        assert screen_note(sent), page["id"]
    # And each is one the front end's Screen type allows.
    api = (WEB / "api.ts").read_text(encoding="utf-8")
    union = api[api.index("export type ScreenPage"):api.index(";", api.index("export type ScreenPage"))]
    allowed = set(re.findall(r'"([a-z_]+)"', union))
    assert {p["screen"] for p in _pages()} <= allowed


def test_every_screen_is_one_the_server_accepts():
    """
    The Overview's first browser run (2026-11-09): its screen, "overview", was in api.ts but not in the
    server's list, so every chat message from it was refused (422) and the chat broke on that page.
    """
    from webapp.server.conversations import SCREEN_PAGES
    assert {p["screen"] for p in _pages()} <= set(SCREEN_PAGES), {p["screen"] for p in _pages()} - set(SCREEN_PAGES)


# --- 4. Every basic page has a way forward ----------------------------------------------------------

def test_every_basic_page_has_a_way_forward():
    """On since the page slices landed (S1-S6, 2026-10-30): a basic page with no next/ file has no way forward to draw."""
    files = _next_files()
    for page in _pages():
        name = page.get("next", page["id"])
        if name is False:
            assert page["level"] == "expert", f"only an expert page may say no ending: {page['id']}"
            continue
        if page["level"] != "basic":
            continue
        assert name in files, f"{page['id']} has no next/{name}.json"
        for state_id, state in files[name].items():
            if state["ends"]:
                assert state.get("primary") or state.get("actions"), f"next/{name}.json {state_id}: an ending with no step"


# --- 5. Every verb exists, and every state named in the code ----------------------------------------

def test_every_state_is_well_formed_and_its_verbs_are_in_the_list():
    verbs = _actions()["verbs"]
    for name, states in _next_files().items():
        for state_id, state in states.items():
            assert isinstance(state.get("ends"), bool), (name, state_id)
            assert set(state) <= {"ends", "say", "primary", "actions", "lead", "tone"}, (name, state_id, set(state))
            assert state.get("tone", "done") in ("done", "neutral", "error"), (name, state_id)
            assert state["ends"] or not ("lead" in state or "tone" in state), f"next/{name}.json {state_id}: only a Next bar has a lead"
            named = ([state["primary"]] if state.get("primary") else []) + state.get("actions", [])
            for verb in named:
                assert verb in verbs, f"next/{name}.json {state_id}: '{verb}' isn't in next/actions.json"


def test_an_ending_that_isnt_a_success_doesnt_open_with_done():
    """The walk round (2026-10-30): a crash, a stop, a discard and a batch that ended with nothing all
    opened with a green tick and "Done."; only what really got done does now."""
    files, done = _next_files(), _actions()["next_bar_lead"]
    not_done = [("conversation", "stopped"), ("conversation", "crashed"), ("conversation", "discarded"),
                ("chat", "stopped"), ("chat", "crashed"), ("chat", "discarded"),
                ("batch", "ended"), ("batch", "ended_none"), ("batch", "abandoned")]
    for name, state_id in not_done:
        state = files[name][state_id]
        assert state.get("lead") and state["lead"] != done, (name, state_id)
        assert state.get("tone") in ("neutral", "error"), (name, state_id)
    assert files["conversation"]["crashed"]["tone"] == files["chat"]["crashed"]["tone"] == "error"
    for name, state_id in [("conversation", "added"), ("conversation", "kept"), ("batch", "done"), ("editor", "added")]:
        assert files[name][state_id].get("tone", "done") == "done" and "lead" not in files[name][state_id], (name, state_id)


def test_a_verb_that_goes_somewhere_names_a_real_page():
    ids = {p["id"] for p in _pages()}
    for verb_id, verb in _actions()["verbs"].items():
        assert verb.get("label"), verb_id
        assert verb.get("to") is None or verb["to"] in ids, verb_id
        assert verb.get("kind") in (None, "back", "external"), verb_id


def test_every_literal_next_steps_in_the_code_exists():
    files = _next_files()
    for path in _front_end_sources():
        source = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)  # not the usage notes
        for tag in re.finditer(r"<NextSteps\b(.*?)/?>", source, re.S):
            attrs = tag.group(1)
            page = re.search(r'\bpage="([^"]+)"', attrs)
            state = re.search(r'\bstate="([^"]+)"', attrs)
            if page:
                assert page.group(1) in files, f"{path.name}: no next/{page.group(1)}.json"
                if state:
                    assert state.group(1) in files[page.group(1)], f"{path.name}: next/{page.group(1)}.json has no '{state.group(1)}'"


def test_the_review_offers_edit_by_hand_on_the_page_but_not_while_the_planner_works():
    """
    Once the Planner's review waits for you, the page itself offers Edit by hand (Michele,
    2026-11-25: after the first build the only way to change the draft yourself was the chat
    card's last link). Not while the Planner or the AI author is still working: a save then
    could cross its turn.
    """
    states = _next_files()["conversation"]
    for waiting in ("planning_your_turn", "review", "review_clear", "review_objects", "review_fix"):
        assert "edit_by_hand" in states[waiting].get("actions", []), waiting
    for working in ("building", "review_reading", "review_reading_answers", "finishing"):
        assert "edit_by_hand" not in states[working].get("actions", []), working


def test_a_question_that_passes_can_be_taken_while_its_review_still_runs():
    """Every button of a long review was greyed out on a question STACK had passed, and a lecturer left it there (T31, 2026-12-30)."""
    states = _next_files()["conversation"]
    for reading in ("review_reading", "review_reading_answers"):
        assert states[reading].get("actions") == ["take_it_now"], reading
    assert "take_it_now" not in states["review_failed"].get("actions", []), "only a draft that passed"


def test_the_editor_on_an_ai_draft_sends_to_the_planner_and_never_adds():
    """
    The editor on a draft an AI conversation is on: one filled button, Send to the Planner (Michele,
    2026-11-25: among Save draft, Add to bank and the review's buttons the way back wasn't clear),
    and no Add to bank, which is the review's and which the server refuses there (issue #63).
    """
    with_ai = _next_files()["editor"]["with_ai"]
    assert with_ai["primary"] == "send_to_planner"
    assert "add_to_bank" not in with_ai.get("actions", [])
    source = (WEB / "pages" / "EditorPage.tsx").read_text(encoding="utf-8")
    assert '? "with_ai"' in source and "send_to_planner:" in source, "the page draws the state and its button"


def test_a_page_s_own_next_file_name_is_a_real_page_or_its_next():
    """A next/<name>.json belongs to a page: its id, or a page's `next` (the blank form shares the editor's)."""
    names = {p["id"] for p in _pages()} | {p["next"] for p in _pages() if isinstance(p.get("next"), str)}
    # The chat's endings and the Waiting box have their own files, beside the pages (docs/ui_restructure.md 8.5, 8.6).
    names |= {"chat", "waiting"}
    assert set(_next_files()) <= names, set(_next_files()) - names


# --- 6. Every road a page names exists -------------------------------------------------------------

def test_every_road_a_page_names_exists():
    data = _map()
    for page in data["pages"]:
        if page.get("road"):
            assert page["road"] in data["roads"], page
    assert "bank" in data["road_ends"]


# --- 7. Retired words -------------------------------------------------------------------------------

# Words the restructure retired (docs/ui_restructure.md 2.6): one name per act.
RETIRED = [
    (re.compile(r"Merge into the bank"), "Add to bank"),
    (re.compile(r"^\s*Merge\s*$"), "Add to bank, or Accept the change for the bank's rules"),  # a bare Merge button
    (re.compile(r"Pull request #"), "a small On GitHub link"),
    # "request" for an issue (the 2026-10-23 rename); "pull request", git's own word, is another matter.
    (re.compile(r"(?<!pull )\brequests?\b", re.I), "issue"),
    # Settings > Assistants opens the Pipeline since 2026-10-30 (9 Q3): a line sending people there is stale.
    (re.compile(r"Settings\s*[›→>]\s*Assistants"), "the Pipeline page"),
]

# Text between ">" and "<" that is code, not words on screen (a type's <...>, a comparison).
CODE_HINTS = (";", "=>", "&&", "||", " = ", "?.", "(null)", "',", "\",", "${", "==", ",\n", "()")

# Words on screen that use "request" in its everyday sense, not for an issue.
ALLOWED = (
    "a free request",  # checking an AI key is one request to the provider (settings/parts.tsx)
)


def _template_text(body: str) -> str:
    """A template string's own words: each ${...} as "…", and nothing from an unclosed one (a nested template)."""
    text = re.sub(r"\$\{[^{}`]*(?:\{[^{}`]*\}[^{}`]*)*\}", "…", body)
    return text.split("${")[0]


def _visible_text(source: str) -> list:
    """
    The words a .ts or .tsx file shows (a heuristic): JSX text between tags, also where a {value}
    interrupts it ("Issue #{n} is closed"); the props a person reads; and the strings a toast, an
    error or a line built in code shows ("You're working on issue #${n}."), that is any quoted or
    template string with a space in its own words, which leaves out addresses, class names and ids.
    """
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    source = re.sub(r"^\s*//.*$", "", source, flags=re.M)
    # Each pattern is linear: a run of text characters, then a look at what ends it (the earlier form,
    # with a letter required in the middle of two runs, took two minutes on the whole front end).
    jsx = [m.group(1) for m in re.finditer(r">([^<>{}]+)(?=[<{])", source)]
    jsx += [m.group(1) for m in re.finditer(r"\}([^<>{}]+)(?=<)", source)]
    texts = [t for t in jsx if re.search(r"[A-Za-z]", t)
             and not any(hint in t for hint in CODE_HINTS) and not t.strip().startswith("/")]
    texts += [m.group(1) for m in re.finditer(r'\b(?:title|label|aria-label|loadingLabel|reason|text|safe)="([^"]+)"', source)]
    for m in re.finditer(r"`((?:[^`\\]|\\.)*)`", source):
        text = _template_text(m.group(1))
        if " " in text.strip() and re.search(r"[A-Za-z]", text) and not text.lstrip().startswith("/"):
            texts.append(text)
    for m in re.finditer(r"\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'", source):
        text = m.group(1) or m.group(2) or ""
        if " " in text.strip() and re.search(r"[A-Za-z]", text):
            texts.append(text)
    return [t for t in texts if not any(allowed in t for allowed in ALLOWED)]


def test_a_redirected_settings_section_links_to_its_page_and_its_settings_have_a_home():
    """
    Build 1's open problem (2026-10-30): /settings/assistants opens the Pipeline, but the Settings
    menu still listed Assistants as a section of its own, and prompt caching, Back to recommended
    and the batch limits, which only that section showed, could no longer be reached. Those settings
    are on the Pipeline page, folded under "For all assistants". Since 2026-11-11 (Michele: the
    Assistants button moved from the top bar into Settings) the menu lists a redirected section
    again, as a link to the page it opens (ELSEWHERE), not to its own address.
    """
    redirected = {r["from"].split("/")[2] for r in _map()["redirects"] if r["from"].startswith("/settings/")}
    settings = (WEB / "pages" / "SettingsPage.tsx").read_text(encoding="utf-8")
    elsewhere = settings[settings.index("const ELSEWHERE"):settings.index(";", settings.index("const ELSEWHERE"))]
    assert redirected and redirected <= set(re.findall(r"([a-z]+): hrefFor\(", elsewhere))
    assert 'hrefFor("pipeline")' in elsewhere
    assert 'to={ELSEWHERE[id] ?? hrefFor("settings", { section: id })}' in settings
    assert "NOT_IN_MENU" not in settings   # every section is in the menu, in its own order (design question 12)
    # The top bar has no Assistants word any more: the gear is the way in, on every server, lit on its pages.
    shell = (WEB / "shell" / "AppShell.tsx").read_text(encoding="utf-8")
    assert 'howLink("pipeline"' not in shell and "{desktop ? (\n        <Link className" not in shell
    assert 'here === "settings" || here === "pipeline"' in shell
    pipeline = (WEB / "pages" / "PipelinePage.tsx").read_text(encoding="utf-8")
    assert "<ForAllAssistants" in pipeline
    shared = (WEB / "settings" / "assistants.tsx").read_text(encoding="utf-8")
    body = shared[shared.index("export function ForAllAssistants"):]
    for what in ("Prompt caching", "Back to recommended", "<Batches"):
        assert what in body, what


def test_the_word_check_sees_toasts_template_strings_and_interrupted_text():
    """S0's note 8 (docs/ui_restructure.md 6.3): the check read only JSX text between two tags and a few props."""
    source = """
      toast(`You're working on request #${request.number}. A draft was made.`, true);
      <p>This marks you as working on request #{request.number}, so colleagues can see it.</p>
      <GitHubLink url={d.url}>Pull request #{d.number}</GitHubLink>
      setProblem("That request is closed.");
      const url = `${base}/requests/${n}/start`;
      <Link to={requestHref(bank, r.number)}>Issue #{r.number}</Link>
      hint="We check it with your provider (a free request), then Windows keeps it."
    """
    texts = _visible_text(source)
    flagged = [t for t in texts if any(pattern.search(t) for pattern, _ in RETIRED)]
    assert any("You're working on request #" in t for t in flagged)
    assert any("working on request #" in t and "colleagues" not in t for t in flagged)  # the part before {…}
    assert any(t.startswith("Pull request #") for t in flagged)
    assert "That request is closed." in flagged
    assert not any("/requests/" in t for t in texts)  # an address isn't words on screen
    assert not any("free request" in t for t in texts)  # the everyday sense, allowed


def test_retired_words_appear_nowhere_on_screen():
    found = []
    for path in _front_end_sources():
        for text in _visible_text(path.read_text(encoding="utf-8")):
            for pattern, instead in RETIRED:
                if pattern.search(text):
                    found.append(f"{path.relative_to(WEB)}: '{text.strip()[:60]}' (say: {instead})")
    # In the next/ files, the words on screen: what a state says and a verb's name (not page ids like "request").
    shown = [(f"next/{name}.json {sid}", state.get("say", "")) for name, states in _next_files().items()
             for sid, state in states.items()]
    shown += [(f"next/actions.json {vid}", verb["label"]) for vid, verb in _actions()["verbs"].items()]
    for where, text in shown:
        for pattern, instead in RETIRED:
            if text and pattern.search(text):
                found.append(f"{where}: '{text[:60]}' (say: {instead})")
    # Just the list: pytest's long traceback of this function took two minutes to print.
    if found:
        pytest.fail("Retired words on screen:\n" + "\n".join(found), pytrace=False)
