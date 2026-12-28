"""
The pipeline in use, chosen on the Assistants page in a browser (2026-12-28): a blind tester sent to use Ben Davies's way
of working found it described, and no button.
"""

import pytest

from agents import ben_kit, pipelines


def test_the_one_picked_is_in_use_until_another_is(monkeypatch):
    monkeypatch.setenv("PIPELINE", "small_steps")
    assert pipelines.chosen_name() == "small_steps", "a developer's .env, as before"
    assert pipelines.choose("standard") == "standard"
    assert pipelines.chosen().name == "standard"


def test_an_unknown_one_is_refused_and_nothing_changes():
    with pytest.raises(pipelines.PipelineProblem):
        pipelines.choose("no such")
    assert pipelines.chosen_name() == pipelines.DEFAULT


def test_bens_way_fetches_his_kit_and_says_when_it_cant(monkeypatch):
    fetched = []
    monkeypatch.setattr(ben_kit, "kit_problem", lambda: "" if fetched == [""] else "not here")
    monkeypatch.setattr(ben_kit, "fetch_kit", lambda: "couldn't be downloaded")
    with pytest.raises(pipelines.PipelineProblem, match="couldn't be downloaded"):
        pipelines.choose("ben_demo")
    assert pipelines.chosen_name() == pipelines.DEFAULT
    monkeypatch.setattr(ben_kit, "fetch_kit", lambda: "")
    assert pipelines.choose("ben_demo") == "ben_demo"


def test_the_pages_button(tmp_path):
    from fastapi.testclient import TestClient

    from agents.session import new_session
    from tests.test_webapp_server import FakeBrowser
    from webapp.server.app import create_app
    from webapp.server.run_host import InProcessRunHost
    app = create_app(host=InProcessRunHost(pipeline=lambda: None, new_session=lambda: new_session(log_path=str(tmp_path / "s.jsonl"))),
                     new_browser=FakeBrowser)
    here, elsewhere = (TestClient(app, client=(host, 50000)) for host in ("127.0.0.1", "10.0.0.9"))
    assert here.put("/api/pipeline", json={"name": "small_steps"}).json() == {"name": "small_steps"}
    assert here.get("/api/agents").json()["pipeline"]["name"] == "small_steps"
    assert here.put("/api/pipeline", json={"name": "no such"}).status_code == 422
    assert elsewhere.put("/api/pipeline", json={"name": "standard"}).status_code == 403
