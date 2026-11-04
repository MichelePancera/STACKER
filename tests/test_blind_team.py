"""
The blind team's night between rounds (tools/blind_team.py; Michele, 2026-11-01): it ends once no
assistant is at work on any person's server, not after a fixed guess. No server is started: each
server's answer is faked.
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import blind_team  # noqa: E402


def fake_servers(monkeypatch, by_port: dict):
    """Each port's /api/sittings answer: a list of sittings, or None for a server that doesn't answer."""
    def urlopen(url, timeout=0):
        port = int(url.split(":")[2].split("/")[0])
        sittings = by_port.get(port)
        if sittings is None:
            raise OSError("no answer")
        return io.BytesIO(json.dumps({"sittings": sittings}).encode())
    monkeypatch.setattr(blind_team.urllib.request, "urlopen", urlopen)


def test_working_stopping_or_building_is_busy_and_waiting_for_the_person_is_not(monkeypatch):
    fake_servers(monkeypatch, {
        100: [{"state": "working"}],
        101: [{"state": "waiting_for_user", "build_running": True}],
        102: [{"state": "waiting_for_user"}, {"state": "finished"}],
        103: None,  # a server that doesn't answer doesn't hold the team up
    })
    assert blind_team.assistants_busy(100) == ["ana", "ben"]


def test_the_night_ends_when_the_assistants_are_done_and_never_runs_past_its_most(monkeypatch):
    clock = {"now": 0.0}
    monkeypatch.setattr(blind_team.time, "time", lambda: clock["now"])
    monkeypatch.setattr(blind_team.time, "sleep", lambda s: clock.__setitem__("now", clock["now"] + s))
    answers = iter([["ben"], ["ben"], []])
    monkeypatch.setattr(blind_team, "assistants_busy", lambda port: next(answers))
    assert blind_team.wait_for_the_assistants(100, most=8) == 1.7   # the least minute, then two checks 20 s apart
    monkeypatch.setattr(blind_team, "assistants_busy", lambda port: ["ana"])
    assert blind_team.wait_for_the_assistants(100, most=8) == 8.0   # still busy: the most, not more
