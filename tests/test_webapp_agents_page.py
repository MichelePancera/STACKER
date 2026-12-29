"""
Pipeline > Instructions and Reference pages (the Agents page until 2026-10-30): its routes
(agents/definitions.py in the web app, issue #13, 2026-10-15): each assistant's instructions
part by part, the person's own copy of a part saved and used, Back to default, and the edits
that are refused. At the end, the pages' own code: where an assistant's model is changed.
"""

import re
from pathlib import Path

from agents import definitions
from agents.author import build_author_system_prompt
from agents.concierge import build_concierge_system_prompt
from tests.test_webapp_materials import _client

TALK = "planner/3_talk.md"


def _planner(client):
    return next(a for a in client.get("/api/agents").json()["agents"] if a["agent"] == "planner")


def test_the_page_lists_every_assistant_part_by_part(tmp_path, bank):
    agents = _client(tmp_path, bank).get("/api/agents").json()["agents"]
    assert [a["agent"] for a in agents] == ["concierge", "orchestrator", "planner", "retriever", "author", "breaker", "student",
                                           "variant_mode", "variant_writer", "variants", "form_filler", "maxima", "writer", "solver", "diagnostician", "docs_finder", "docs_reader",
                                           "plan_router", "plan_listener", "plan_drafter", "plan_voice", "plan_reader",
                                           "ben_planner", "ben_author", "ben_reviewer", "ben_enricher", "description_keeper",
                                           "analysis_reviewer", "gaps_reader", "bank_organizer", "group_reviewer",
                                           "marking_judge", "teaching_reader", "document_reader", "set_editor", "examiner", "own_reader"]
    planner = next(a for a in agents if a["agent"] == "planner")
    assert planner["name"] == "Planner" and planner["placeholders"] == {"cheat_sheet_list": "the names of the STACK reference sheets"}
    # The parts are the files, in order, with the app's own text; nobody has a copy yet.
    assert [p["path"] for p in planner["parts"]] == [part.path for part in definitions.agent_parts("planner", personal=False)]
    talk = next(p for p in planner["parts"] if p["path"] == TALK)
    assert talk["name"] == "Talk" and talk["text"] == talk["default"] and not talk["changed"]
    author = next(a for a in agents if a["agent"] == "author")
    assert "STACK: Question text" in [p["name"] for p in author["parts"]]
    # The Pipeline page's boxes and arrows (agent.json, 2026-10-23).
    assert author["can_switch_off"] and author["off_means"] and not planner["can_switch_off"]
    assert {"to": "breaker", "what": "a draft that passes STACK"} in author["hands_to"]


def test_the_pipeline_page_shows_the_pipeline_in_use(tmp_path, bank, monkeypatch):
    """Several pipelines (agents/pipelines.py, 2026-11-02): ours by default, with exactly its own boxes and arrows."""
    reply = _client(tmp_path, bank).get("/api/agents").json()["pipeline"]
    assert reply["name"] == "standard" and reply["problem"] == ""
    assert reply["agents"] == ["concierge", "document_reader", "set_editor", "orchestrator", "planner", "retriever", "docs_finder", "docs_reader", "author",
                               "breaker", "student", "description_keeper"]
    # The description keeper (2026-11-29): reached from the Planner, whose description it checks after a hand edit.
    assert ("planner", "description_keeper") in {(a["from"], a["to"]) for a in reply["arrows"]}
    assert {"from": "planner", "to": "retriever", "what": "the approved plan, and each new round"} in reply["arrows"]
    # The reference desk, ours' default since the measure of 2026-11-04 (the Retriever stays for docs_reader off).
    assert {("planner", "docs_finder"), ("docs_reader", "author")} <= {(a["from"], a["to"]) for a in reply["arrows"]}
    assert not any("maxima" in (arrow["from"], arrow["to"]) for arrow in reply["arrows"])

    # Every pipeline comes too (2026-11-09: the page shows any of them, and says which one is in use).
    every = _client(tmp_path, bank).get("/api/agents").json()
    assert [(p["name"], p["in_use"]) for p in every["pipelines"]] == [("standard", True), ("analysis", False), ("ben_demo", False), ("finest", False), ("small_steps", False), ("small_steps_v1", False)]
    assert every["pipelines_problem"] == ""

    monkeypatch.setenv("PIPELINE", "small_steps")
    every = _client(tmp_path, bank).get("/api/agents").json()
    reply = every["pipeline"]
    assert reply["title"] == "Small steps" and "form_filler" in reply["agents"] and reply["in_use"]
    assert {"from": "planner", "to": "form_filler", "what": "each new round, after the review"} in reply["arrows"]
    # Small steps' Planner takes the Concierge's question, not ours' (the file's arrows_without).
    pairs = {(a["from"], a["to"]) for a in reply["arrows"]}
    assert ("concierge", "plan_drafter") in pairs and ("concierge", "planner") not in pairs
    # How it plans and builds, in words, and the code between the assistants.
    assert reply["plan"]["title"] == "Small steps' Planner" and reply["build"]["title"] == "One form"
    assert any("at most 5 rounds" in step for step in reply["build"]["steps"])
    assert [p["name"] for p in every["pipelines"] if p["in_use"]] == ["small_steps"]
    # Its first version stays whole, one choice away.
    first = next(p for p in every["pipelines"] if p["name"] == "small_steps_v1")
    assert "maxima" in first["agents"] and "Tidy the Maxima" in [tool["title"] for tool in first["tools"]]

    monkeypatch.setenv("PIPELINE", "nonesuch")
    reply = _client(tmp_path, bank).get("/api/agents").json()["pipeline"]
    assert reply["name"] == "standard" and "no pipeline called 'nonesuch'" in reply["problem"]


def test_a_broken_pipeline_of_the_person_s_own_leaves_ours_on_the_page(tmp_path, bank, monkeypatch):
    """One bad file in their folder used to break the page (pipelines.get read it too): ours stay, with why."""
    mine = tmp_path / "mine" / "broken"
    mine.mkdir(parents=True)
    (mine / "pipeline.json").write_text("{ not json", encoding="utf-8")
    monkeypatch.setenv("MY_PIPELINES_DIR", str(tmp_path / "mine"))
    monkeypatch.setenv("PIPELINE", "broken")
    reply = _client(tmp_path, bank).get("/api/agents").json()
    assert reply["pipeline"]["name"] == "standard" and "can't be read as JSON" in reply["pipeline"]["problem"]
    assert [p["name"] for p in reply["pipelines"]] == ["standard", "analysis", "ben_demo", "finest", "small_steps", "small_steps_v1"]
    assert "can't be read as JSON" in reply["pipelines_problem"]


def test_my_copy_of_a_part_is_kept_and_the_assistant_reads_it(tmp_path, bank):
    client = _client(tmp_path, bank)
    talk = next(p for p in _planner(client)["parts"] if p["path"] == TALK)
    saved = client.put("/api/agents/planner/part", params={"path": TALK}, json={"text": "- Answer in Italian.\r\n\n", "opened_as": talk["text"]})
    assert saved.status_code == 200
    mine = next(p for p in saved.json()["parts"] if p["path"] == TALK)
    assert mine["changed"] and mine["text"] == "- Answer in Italian." and mine["default"] == talk["default"]
    assert "## Talk\n\n- Answer in Italian." in definitions.agent_prompt("planner")
    # The app's own text is untouched: the copy is the person's.
    assert talk["default"] in definitions.agent_prompt("planner", personal=False)
    # Back to default deletes the copy.
    reset = client.delete("/api/agents/planner/part", params={"path": TALK})
    assert reset.status_code == 200 and not next(p for p in reset.json()["parts"] if p["path"] == TALK)["changed"]
    assert "- Answer in Italian." not in definitions.agent_prompt("planner")


def test_an_edit_made_meanwhile_is_never_overwritten_unseen(tmp_path, bank):
    client = _client(tmp_path, bank)
    talk = next(p for p in _planner(client)["parts"] if p["path"] == TALK)
    assert client.put("/api/agents/planner/part", params={"path": TALK}, json={"text": "- Be brief.", "opened_as": talk["text"]}).status_code == 200
    # A second window still holds the app's text: its save is refused, and nothing changes.
    stale = client.put("/api/agents/planner/part", params={"path": TALK}, json={"text": "- Be long.", "opened_as": talk["text"]})
    assert stale.status_code == 409 and "changed since you opened it" in stale.json()["detail"]
    assert "- Be brief." in definitions.agent_prompt("planner")


def test_what_the_app_fills_in_and_the_worked_example_are_guarded(tmp_path, bank):
    client = _client(tmp_path, bank)
    lost = client.put("/api/agents/concierge/part", params={"path": "concierge/1_job.md"}, json={"text": "You help with banks."})
    assert lost.status_code == 422 and "Keep {bank_list}: the app puts the list of your banks there." in lost.json()["detail"]
    assert "{bank_list}" not in build_concierge_system_prompt()  # still filled in: nothing was kept
    example = next(p for p in definitions.agent_parts("author") if p.name == "Worked example")
    broken = client.put("/api/agents/author/part", params={"path": example.path}, json={"text": "QUESTIONTEXT:\nHello.\n"})
    assert broken.status_code == 422 and broken.json()["detail"].startswith("Worked example can't be kept as it is:")
    # A real change to the example is kept, and the Author learns from it.
    changed = example.default.replace("Differentiate", "Find the derivative of")
    assert client.put("/api/agents/author/part", params={"path": example.path}, json={"text": changed}).status_code == 200
    assert "Find the derivative of" in build_author_system_prompt()


def test_only_a_real_part_of_a_real_assistant_can_be_written(tmp_path, bank):
    client = _client(tmp_path, bank)
    assert client.put("/api/agents/nobody/part", params={"path": "nobody/1_job.md"}, json={"text": "x"}).status_code == 404
    # A path outside the assistant's parts never reaches the disk.
    assert client.put("/api/agents/planner/part", params={"path": "planner/../../escape.md"}, json={"text": "x"}).status_code in (404, 422)
    assert client.delete("/api/agents/planner/part", params={"path": "author/1_job.md"}).status_code == 404


# --- The Documentation tab (agents/reference_files.py, step 7) ------------------------------

SHEET = "stack-docs/cheat-sheets/Authoring/Inputs/Matrix_input.md"


def test_the_documentation_tab_lists_reads_switches_off_adds_and_resets(tmp_path, bank):
    client = _client(tmp_path, bank)
    folders = client.get("/api/reference").json()["folders"]
    # The app's own documentation too (issue #47): its pages, not its pictures.
    assert [f["name"] for f in folders] == ["Cheat-sheets", "STACK documentation", "Example questions", "App documentation"]
    assert {"path": "app/pages/editor.md", "title": "The editor", "changed": False, "added": False, "off": False} in folders[3]["pages"]
    assert all(page["path"].endswith(".md") for page in folders[3]["pages"])
    assert {"path": SHEET, "title": "Matrix inputs", "changed": False, "added": False, "off": False} in folders[0]["pages"]
    page = client.get("/api/reference/page", params={"path": SHEET}).json()
    assert page["text"] == page["default"]
    # Switched off: a blank copy, still listed (to switch on again), gone for the assistants.
    off = client.put("/api/reference/page", params={"path": SHEET}, json={"text": "", "opened_as": page["text"]}).json()
    assert off["off"] and off["changed"]
    assert next(p for p in client.get("/api/reference").json()["folders"][0]["pages"] if p["path"] == SHEET)["off"]
    back = client.delete("/api/reference/page", params={"path": SHEET}).json()
    assert not back["changed"] and back["text"] == page["default"]
    # A page of one's own, then deleted.
    added = client.post("/api/reference/page", params={"path": "stack-docs/cheat-sheets/CAS/Mine.md"}, json={"text": "Mine."})
    assert added.status_code == 200 and added.json()["added"]
    assert client.delete("/api/reference/page", params={"path": "stack-docs/cheat-sheets/CAS/Mine.md"}).json() == {
        "path": "stack-docs/cheat-sheets/CAS/Mine.md", "deleted": True}


def test_the_documentation_routes_refuse_what_they_must(tmp_path, bank):
    client = _client(tmp_path, bank)
    assert client.get("/api/reference/page", params={"path": "stack-docs/cheat-sheets/Nope.md"}).status_code == 404
    assert client.get("/api/reference/page", params={"path": "../agents/rules.py"}).status_code == 422
    assert client.post("/api/reference/page", params={"path": SHEET}, json={"text": "x"}).status_code == 422
    page = client.get("/api/reference/page", params={"path": SHEET}).json()
    client.put("/api/reference/page", params={"path": SHEET}, json={"text": "Mine.", "opened_as": page["text"]})
    stale = client.put("/api/reference/page", params={"path": SHEET}, json={"text": "Old window.", "opened_as": page["text"]})
    assert stale.status_code == 409


# --- The pages' own code (docs/ui_restructure.md 8.10): read as text, there is no runner for the front end. ---

WEB_SRC = Path(__file__).resolve().parent.parent / "webapp" / "web" / "src"


def _code(path: str) -> str:
    """A front-end file without its comments, so a note about a control doesn't count as using it."""
    text = (WEB_SRC / path).read_text(encoding="utf-8")
    return re.sub(r"^\s*//.*$", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S), flags=re.M)


def test_an_assistant_s_switch_model_and_effort_are_changed_only_on_its_pipeline_box():
    """
    One home for them (9 Q3, issue #22 done differently): they could be changed in three places
    (Settings > Assistants, the Agents table, the Pipeline box). Only the Pipeline's box has the
    controls now; Pipeline > Instructions shows them read-only, with a link to the Pipeline.
    """
    controls = re.compile(r"<(OnOff|ModelPick|EffortPick)\b")
    users = {p.relative_to(WEB_SRC).as_posix() for p in WEB_SRC.rglob("*.tsx")
             if controls.search(_code(p.relative_to(WEB_SRC).as_posix()))}
    assert users == {"pages/PipelinePage.tsx"}, users
    instructions = _code("pages/AgentsPage.tsx")
    for shown in ("<OnShown", "<ModelShown", "<EffortShown", 'hrefFor("pipeline")'):
        assert shown in instructions, shown


def test_a_box_off_its_recommended_settings_and_a_changed_part_carry_the_default_mark():
    """The one "yours against the default" mark (section 5): DefaultChip, on a Pipeline box and an instruction part."""
    pipeline = _code("pages/PipelinePage.tsx")
    assert "<DefaultChip changed={offRecommended(row)}" in pipeline
    assert "model: row.recommended.model, effort: row.recommended.effort" in pipeline   # Back to default goes to the recommended
    instructions = _code("pages/AgentsPage.tsx")
    assert "<DefaultChip changed onReset={() => setResetting(part)}" in instructions
    # One Back to default per part: the mark's (two buttons of the same name would be one too many).
    assert instructions.count("Back to default</Button>") == 1   # the confirming dialog's
    assert "<DefaultChip changed onReset={reset}" in _code("pages/DocumentationPanel.tsx")


def test_instructions_show_each_assistant_s_role_and_link_to_rules():
    """Section 2.6: an assistant's name with its role line (agent.json); Rules a real link, in the last bank opened."""
    instructions = _code("pages/AgentsPage.tsx")
    assert "{agent.role}" in instructions and "a.role" in instructions
    assert 'hrefFor("rules", { bank })' in instructions and "useLastBank(" in instructions
    # Reference pages is its own tab of the Pipeline area now, not a row of the assistants' table.
    assert 'onClick={() => open("documentation")}' not in instructions
