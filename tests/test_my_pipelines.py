"""
A person's own pipelines (agents/my_pipelines.py, 2026-12-29): copied from one that works, changed, saved as one file
and brought in elsewhere; their models and instructions count only while they are the pipeline at work.
"""

import json
import os

import pytest

from agents import definitions, modes, my_pipelines, pipelines
from agents.agent_settings import live_settings
from agents.pipelines import PipelineProblem
from agents.session import new_session, use_session


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")


def at_work(mode):
    session = new_session(write_log_file=False)
    session.way.mode = mode
    return use_session(session)


def a_part():
    """A part of the Planner's with nothing the app fills in: it can be rewritten freely."""
    return next(p for p in definitions.agent_parts("planner", personal=False) if "{cheat_sheet_list}" not in p.text)


def test_a_copy_is_the_persons_and_builds_as_the_first_does():
    mine = my_pipelines.copy("standard")
    first = pipelines.get("standard")
    assert (mine.title, mine.ours, mine.name) == ("My Deep", False, "my_deep")
    assert (mine.agents, mine.settings, mine.plan_settings) == (first.agents, first.settings, first.plan_settings)
    assert my_pipelines.copy("standard").title == "My Deep 2"
    assert my_pipelines.copy("standard", "Lightning").name != modes.LIGHTNING, "a way of working's own name"
    assert modes.known("my_deep")


@pytest.mark.parametrize("name", sorted(pipelines.load_ours()))
def test_every_one_of_ours_can_be_copied_saved_and_brought_in(name):
    text = my_pipelines.to_file(my_pipelines.copy(name).name)
    again, left_out = my_pipelines.bring_in(text)
    assert left_out == "" and again.agents == pipelines.get(name).agents and again.settings == pipelines.get(name).settings


def test_a_change_is_kept_only_when_it_could_run():
    name = my_pipelines.copy("small_steps_v1").name
    changed = my_pipelines.change(name, {"title": "Quick and small", "build": {"core_rounds": 5}})
    assert (changed.title, changed.settings["core_rounds"]) == ("Quick and small", 5)
    before = my_pipelines.to_file(name)
    for wrong in ({"build": {"core_rounds": 99}}, {"build": {"block": "author"}}, {"tools": ["no such"]}, {"title": " "},
                  {"assistants": {"planner": {"on": False}}}, {"assistants": {"planner": {"model": "no such"}}}, {"agents": []}):
        with pytest.raises(PipelineProblem) as problem:
            my_pipelines.change(name, wrong)
        assert os.sep not in str(problem.value), "a person reads it: no paths"
    assert my_pipelines.to_file(name) == before
    assert not [f for f in os.listdir(pipelines.my_pipelines_dir()) if f.startswith(".making")]


def test_ours_are_never_changed():
    with pytest.raises(PipelineProblem, match="copy"):
        my_pipelines.change("standard", {"title": "Mine"})
    with pytest.raises(PipelineProblem, match="copy"):
        my_pipelines.remove("standard")
    with pytest.raises(definitions.PartRefused, match="copy"):
        definitions.save_my_part("planner", a_part().path, "Other words.", pipeline="standard")


def test_its_models_count_only_while_it_is_at_work(key):
    name = my_pipelines.copy("standard").name
    my_pipelines.change(name, {"assistants": {"planner": {"model": "claude-opus-5-5", "effort": "high"}, "breaker": {"on": False}}})
    usual = new_session(write_log_file=False).settings.get("planner")
    with at_work(name):
        assert (live_settings().get("planner").model, live_settings().get("planner").effort) == ("claude-opus-5-5", "high")
        assert not live_settings().get("breaker").enabled and not live_settings().all()["breaker"].enabled
        live_settings().set_effort("planner", "low")
        assert live_settings().get("planner").effort == "low", "what is said in the conversation wins"
        assert live_settings().get("planner").model == "claude-opus-5-5"
    pipelines.choose(name)
    with at_work(""):
        assert live_settings().get("planner").model == "claude-opus-5-5", "in use: the way of a session that picked none"
    for other in ("standard", modes.LIGHTNING):
        with at_work(other):
            assert live_settings().get("planner") == usual


def test_the_persons_settings_are_under_the_pipelines(key):
    """Settings' own models are put on each new session (apply_assistants): they aren't something said in it."""
    name = my_pipelines.copy("standard").name
    my_pipelines.change(name, {"assistants": {"planner": {"model": "claude-opus-5-5"}}})
    with at_work(name):
        live_settings().set_model("planner", "claude-haiku-5-5")
        live_settings().set_model("author", "claude-haiku-5-5")
        live_settings().settled()
        assert live_settings().get("planner").model == "claude-opus-5-5"
        assert live_settings().get("author").model == "claude-haiku-5-5"


def test_a_model_whose_key_isnt_here_is_passed_over(key, monkeypatch):
    monkeypatch.setattr("agents.api_keys.load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    from agents import model_registry
    grok = next(m for m in model_registry.selectable_ids() if model_registry.spec(m).api_key_env == "XAI_API_KEY")
    name = my_pipelines.copy("standard").name
    my_pipelines.change(name, {"assistants": {"planner": {"model": grok}}})
    with at_work(name):
        assert live_settings().get("planner").model != grok


def test_putting_a_choice_back():
    name = my_pipelines.copy("standard").name
    my_pipelines.change(name, {"assistants": {"planner": {"model": "claude-opus-5-5", "effort": "max"}}})
    assert my_pipelines.change(name, {"assistants": {"planner": {"model": "claude-haiku-5-5"}}}).assistants == \
        {"planner": {"model": "claude-haiku-5-5"}}, "another model starts from its own effort"
    assert my_pipelines.change(name, {"assistants": {"planner": {"model": None}}}).assistants == {}


def test_its_instructions_go_over_the_persons_own_only_at_work():
    name, part = my_pipelines.copy("standard").name, a_part()
    definitions.save_my_part("planner", part.path, "My words everywhere.")
    saved = definitions.save_my_part("planner", part.path, "The pipeline's words.", pipeline=name)
    assert (saved.text, saved.whose) == ("The pipeline's words.", "pipeline")
    with at_work(name):
        assert "The pipeline's words." in definitions.assemble(definitions.agent_parts("planner"))
    with at_work("standard"):
        assert "My words everywhere." in definitions.assemble(definitions.agent_parts("planner"))
    # A copy of the copy, and the file, carry them.
    other = my_pipelines.copy(name).name
    assert part.path in json.loads(my_pipelines.to_file(other))["instructions"]
    # The words it would read anyway aren't kept twice.
    assert definitions.save_my_part("planner", part.path, "My words everywhere.", pipeline=name).whose == "yours"
    assert json.loads(my_pipelines.to_file(name))["instructions"] == {}


def test_a_file_that_isnt_a_pipeline_or_doesnt_fit():
    good = json.loads(my_pipelines.to_file("standard"))
    for text, words in (("{", "isn't a pipeline"), ("[]", "isn't a pipeline"), ('{"pipeline": {}}', "isn't a pipeline"),
                        (json.dumps({**good, "stacker_pipeline": 9}), "newer version"), ("x" * 2_000_001, "too big"),
                        (json.dumps({**good, "instructions": ["x"]}), "can't be read"),
                        (json.dumps({**good, "pipeline": {**good["pipeline"], "agents": ["../evil"]}}), "no assistant called")):
        with pytest.raises(PipelineProblem, match=words):
            my_pipelines.bring_in(text)
    pipeline, left_out = my_pipelines.bring_in(json.dumps({**good, "instructions": {"../../outside.md": "x", a_part().path: "Hers."}}))
    assert "left out" in left_out
    assert not os.path.exists(os.path.join(pipelines.my_pipelines_dir(), "outside.md"))
    assert list(json.loads(my_pipelines.to_file(pipeline.name))["instructions"]) == [a_part().path]
    listed = next(p for p in definitions.agent_parts("planner", personal=False) if "{cheat_sheet_list}" in p.text)
    with pytest.raises(PipelineProblem, match="Keep {cheat_sheet_list}"):
        my_pipelines.bring_in(json.dumps({**good, "instructions": {listed.path: "Nothing here."}}))


def test_removing_one_waits_until_it_isnt_in_use():
    name = my_pipelines.copy("standard").name
    pipelines.choose(name)
    with pytest.raises(PipelineProblem, match="in use"):
        my_pipelines.remove(name)
    pipelines.choose("standard")
    my_pipelines.remove(name)
    assert name not in pipelines.load()


def test_a_broken_one_doesnt_hide_the_others():
    name = my_pipelines.copy("standard").name
    broken = os.path.join(pipelines.my_pipelines_dir(), "broken")
    os.makedirs(broken)
    with open(os.path.join(broken, "pipeline.json"), "w", encoding="utf-8") as file:
        file.write("{")
    found, problems = pipelines.load_each()
    assert name in found and "standard" in found and len(problems) == 1


def test_the_page(tmp_path):
    from fastapi.testclient import TestClient

    from tests.test_webapp_server import FakeBrowser
    from webapp.server.app import create_app
    from webapp.server.run_host import InProcessRunHost
    app = create_app(host=InProcessRunHost(pipeline=lambda: None, new_session=lambda: new_session(log_path=str(tmp_path / "s.jsonl"))),
                     new_browser=FakeBrowser)
    here, elsewhere = (TestClient(app, client=(host, 50000)) for host in ("127.0.0.1", "10.0.0.9"))
    mine = here.post("/api/pipelines", json={"copy_of": "standard"}).json()
    assert mine["title"] == "My Deep" and mine["edit"]["tools"] and mine["edit"]["rules"]
    at = f"/api/pipelines/{mine['name']}"
    assert elsewhere.patch(at, json={"title": "Theirs"}).status_code == 403
    changed = here.patch(at, json={"assistants": {"planner": {"model": "claude-opus-5-5"}}, "tools": []}).json()
    assert changed["assistants"] == {"planner": {"model": "claude-opus-5-5"}} and changed["tools"] == []
    assert here.patch(at, json={"tools": ["no such"]}).status_code == 422
    part = a_part().path
    view = here.put(f"/api/agents/planner/part?path={part}&pipeline={mine['name']}", json={"text": "Its own."}).json()
    assert next(p for p in view["parts"] if p["path"] == part)["whose"] == "pipeline"
    everyone = here.get("/api/agents").json()
    assert next(p for a in everyone["agents"] for p in a["parts"] if p["path"] == part)["whose"] == "app"
    assert everyone["models"] and "ready" in everyone["models"][0]
    saved = here.get(at + "/file")
    assert "attachment" in saved.headers["content-disposition"]
    assert here.post("/api/pipelines/bring", json={"text": saved.text}).json()["title"] == "My Deep 2"
    assert here.delete(at).json() == {"removed": mine["name"]}
    assert here.get(at + "/file").status_code == 404
