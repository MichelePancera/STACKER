"""
Sessions: the thing that stops one person's run reaching another person's.

WHAT'S WORTH TESTING HERE, AND WHY:
agents/session.py exists for a system that doesn't exist yet — the web
service. That makes it exactly the kind of code that rots silently: today
there is only ever one session at a time, so every one of these properties
could break and every real run would still look perfectly fine. Nobody would
find out until the day two people used it at once, which is the worst
possible day to find out.

So the properties that matter are the ones a single-user run can never
demonstrate:
  - two sessions genuinely do NOT share settings (the bug this replaces: one
    user's effort slider moving everyone's agents mid-run);
  - two sessions genuinely do NOT share a progress log (the bug where two
    users' conversations interleave into one file and each sees fragments of
    the other's chat — the log IS the transcript, see ui/app.py);
  - a backend bills the session's own API key, so two users can bring their
    own;
  - and, underneath all three, that a new thread does NOT inherit a session
    — because that's the sharp edge the UI has to know about, and the reason
    ui/app.py enters use_session() inside its pipeline thread rather than
    around it.

Plus the boring-but-critical one: that a run which mentions no session at
all still behaves exactly as it did before any of this existed. Every
terminal entry point depends on that, and none of them were changed.
"""

import json
import os
import threading

import anthropic
import pytest

from agents.agent_settings import RECOMMENDED, live_settings
from agents.backend import AnthropicBackend
from agents.progress_log import emit
from agents.session import (
    DEFAULT_LOG_PATH,
    current_session,
    new_session,
    use_session,
)


@pytest.fixture
def recorded_client(monkeypatch):
    """
    Capture the api_key a backend hands to the Anthropic client, without
    building a real one.

    conftest's no_api_calls makes anthropic.Anthropic() raise on purpose. The
    thing under test here is decided entirely before any call is made — which
    key gets passed in — so recording the arguments and returning an inert
    object keeps that guarantee intact (this cannot reach the network) while
    letting the constructor run.
    """
    recorded = {}

    def fake_client(*args, **kwargs):
        recorded["api_key"] = kwargs.get("api_key")
        return object()

    monkeypatch.setattr(anthropic, "Anthropic", fake_client)
    return recorded


def _read_log(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# --- settings isolation: the effort-slider bug ---------------------------


def test_two_sessions_do_not_share_settings(tmp_path):
    """
    THE bug this file exists to prevent, and the one a single-user run can
    never show: with one process-wide settings object, one user turning
    Author down to "low" turned it down for every other user's Author too,
    mid-run. These must be two separate objects.
    """
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    bob = new_session(log_path=str(tmp_path / "bob.jsonl"))

    alice.settings.set_effort("author", "low")

    assert alice.settings.get("author").effort == "low"
    assert bob.settings.get("author").effort == RECOMMENDED["author"].effort


def test_live_settings_follows_whichever_session_is_running(tmp_path):
    """
    live_settings() is what every caller actually uses (the backend, the
    /effort command). It has to answer with the CURRENT session's settings,
    not one fixed set — otherwise the isolation above exists but nothing
    benefits from it.
    """
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    bob = new_session(log_path=str(tmp_path / "bob.jsonl"))
    # "xhigh", not "max": the planner defaults to Grok since 2026-09-03, and
    # Grok's ladder has no "max" — "xhigh" is its top and valid either way.
    alice.settings.set_effort("planner", "xhigh")

    with use_session(alice):
        assert live_settings().get("planner").effort == "xhigh"
    with use_session(bob):
        assert live_settings().get("planner").effort == RECOMMENDED["planner"].effort


def test_a_backend_reads_the_settings_of_the_session_it_runs_in(tmp_path, recorded_client):
    """
    The end of the chain the sliders depend on. A backend built and used
    inside one session must not see another session's effort — this is the
    same property as test_backend_resolves_its_settings_live_not_at_
    construction in tests/test_agent_settings.py, but across sessions rather
    than across time.
    """
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    bob = new_session(log_path=str(tmp_path / "bob.jsonl"))
    alice.settings.set_effort("author", "low")

    with use_session(alice):
        author = AnthropicBackend(agent_name="author")
        assert author._resolve_for_turn() == ("claude-sonnet-5-5", "low")

    with use_session(bob):
        author = AnthropicBackend(agent_name="author")
        assert author._resolve_for_turn() == ("claude-sonnet-5-5", RECOMMENDED["author"].effort)


# --- log isolation: the interleaved-transcript bug -----------------------


def test_two_sessions_write_to_their_own_logs(tmp_path):
    """
    The other half of the bug: because the progress log IS the transcript
    the UI reads back (see ui/app.py), two sessions sharing one file means
    each user sees pieces of the other's conversation.
    """
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    bob = new_session(log_path=str(tmp_path / "bob.jsonl"))

    with use_session(alice):
        emit("user", "message", "alice's private question", console=False)
    with use_session(bob):
        emit("user", "message", "bob's private question", console=False)

    alice_messages = [record["message"] for record in _read_log(alice.log_path)]
    bob_messages = [record["message"] for record in _read_log(bob.log_path)]

    assert alice_messages == ["alice's private question"]
    assert bob_messages == ["bob's private question"]


def test_emit_needs_no_session_argument_to_land_in_the_right_log(tmp_path):
    """
    THE property that makes this affordable: emit() is called from a dozen
    files, dozens of times, from three layers down inside a model call. None
    of those call sites pass a session, and none of them should have to — see
    agents/session.py. If this broke, the alternative is threading a session
    argument through every agent and orchestration file.
    """
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))

    def deep_inside_some_agent():
        emit("author", "thinking", "no session in sight", console=False)

    with use_session(alice):
        deep_inside_some_agent()

    assert len(_read_log(alice.log_path)) == 1


# --- per-user API keys: change #1 ----------------------------------------


def test_a_backend_bills_the_key_of_the_session_it_runs_in(tmp_path, recorded_client):
    """
    What makes "bring your own Claude key" possible: two users' keys cannot
    both be the one ANTHROPIC_API_KEY of one running process, so the key has
    to travel with the session rather than with the environment.
    """
    alice = new_session(api_key="sk-alice-key", log_path=str(tmp_path / "alice.jsonl"))

    with use_session(alice):
        AnthropicBackend(agent_name="author")

    assert recorded_client["api_key"] == "sk-alice-key"


def test_an_explicit_key_wins_over_the_sessions(tmp_path, recorded_client):
    """Same precedence as model/effort pinning: an argument passed by hand always wins."""
    alice = new_session(api_key="sk-alice-key", log_path=str(tmp_path / "alice.jsonl"))

    with use_session(alice):
        AnthropicBackend(agent_name="author", api_key="sk-explicit-key")

    assert recorded_client["api_key"] == "sk-explicit-key"


def test_no_key_anywhere_means_the_client_falls_back_to_the_environment(recorded_client):
    """
    The case every terminal run is in, and the reason none of them changed:
    api_key=None is exactly what the Anthropic client receives when nobody
    passes one, and it then reads ANTHROPIC_API_KEY from .env itself — as it
    always did.
    """
    AnthropicBackend(agent_name="author")

    assert recorded_client["api_key"] is None


# --- threads: the sharp edge ui/app.py has to know about -----------------


def test_a_new_thread_does_not_inherit_the_session(tmp_path):
    """
    Documents the behaviour that forces ui/app.py to enter use_session()
    INSIDE its pipeline thread rather than around the thread's creation.
    This isn't a defect to fix — a thread not inheriting is exactly what
    makes two threads independent, which is the property a web service
    needs. It just has to be known, because the failure it causes is quiet:
    the thread would write to the default session's log instead.
    """
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    seen = {}

    def what_the_thread_sees():
        seen["session"] = current_session()

    with use_session(alice):
        thread = threading.Thread(target=what_the_thread_sees)
        thread.start()
        thread.join()

    assert seen["session"] is not alice


def test_a_thread_that_enters_the_session_itself_gets_it(tmp_path):
    """The other side of the above: exactly what ui/app.py's pipeline thread does."""
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    seen = {}

    def what_the_thread_sees():
        with use_session(alice):
            seen["session"] = current_session()

    thread = threading.Thread(target=what_the_thread_sees)
    thread.start()
    thread.join()

    assert seen["session"] is alice


# --- the default session: nothing changed for today's runs ---------------


def test_use_session_puts_back_what_was_there_before(tmp_path):
    """
    Restores rather than clears, so a session entered inside another one
    doesn't quietly drop everyone back to the process default on the way out.
    """
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    bob = new_session(log_path=str(tmp_path / "bob.jsonl"))

    with use_session(alice):
        with use_session(bob):
            assert current_session() is bob
        assert current_session() is alice


def test_the_default_session_still_uses_the_shared_progress_log():
    """
    Every terminal entry point (run_planned_experiment.py and friends) never
    mentions a session, so it gets this one — and it must still write where
    it always did, because experiments/progress_log.jsonl is read back as
    this machine's own record of what happened (local, not in git).

    Deliberately does NOT call current_session(): conftest puts every test
    inside its own session, which is the point of that rail. This checks the
    default a real run would get.
    """
    from agents import session as session_module

    default = session_module.new_session(session_id="default")
    assert default.log_path == DEFAULT_LOG_PATH
    assert default.api_key is None


def test_a_session_cannot_be_repointed_underneath_a_run(tmp_path):
    """
    Frozen on purpose: a run already in flight must not have its log or its
    key swapped mid-turn. (The settings it holds are still live — that's what
    the effort sliders change; what's frozen is WHICH settings it uses.)
    """
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    with pytest.raises(Exception):
        alice.log_path = str(tmp_path / "somewhere-else.jsonl")


def test_each_interface_session_gets_a_log_of_its_own(tmp_path):
    """
    Cleanup review D1 (2026-10-02): each browser tab writes to its own file,
    because the page shows whatever its log holds. With the shared file, a
    second tab or a test copy of the UI put its questions in the first tab's
    preview (2026-09-30). Two tabs opened in the same second must still get
    two files, and the time comes first so the folder lists in order.
    """
    from agents.session import session_log_path

    first = session_log_path("aaaa1111", logs_dir=str(tmp_path))
    second = session_log_path("bbbb2222", logs_dir=str(tmp_path))

    assert first != second
    assert os.path.dirname(first) == str(tmp_path)
    assert os.path.basename(first).endswith("_aaaa1111.jsonl")
    assert os.path.basename(first)[:8].isdigit(), "the file name should start with the date"
    assert first != DEFAULT_LOG_PATH


# --- each session's own live event stream (cleanup review D5, 2026-10-02) ---


def test_each_session_has_its_own_event_stream_and_emit_reaches_only_its_own(tmp_path):
    """The page reads the stream, not the file: one tab's lines must not show in another's."""
    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    bob = new_session(log_path=str(tmp_path / "bob.jsonl"))
    assert alice.events is not bob.events

    with use_session(alice):
        emit("user", "message", "alice's line", console=False, relative_path="q.xml")
    with use_session(bob):
        emit("user", "message", "bob's line", console=False)

    assert [r["message"] for r in alice.events.records_from(0)] == ["alice's line"]
    assert [r["message"] for r in bob.events.records_from(0)] == ["bob's line"]
    # The stream holds exactly what the log file holds.
    assert alice.events.records_from(0) == _read_log(alice.log_path)


def test_a_session_can_keep_no_log_file_at_all(tmp_path, monkeypatch):
    """The log file is the record, and optional: without one, emit() still reaches the stream a front end reads."""
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    shared_before = os.path.getsize(DEFAULT_LOG_PATH) if os.path.exists(DEFAULT_LOG_PATH) else None
    quiet = new_session(write_log_file=False)
    assert quiet.log_path is None
    with use_session(quiet):
        emit("planner", "message", "kept in memory", console=False)
    assert [r["message"] for r in quiet.events.records_from(0)] == ["kept in memory"]
    assert list(workdir.iterdir()) == [], "no file may be written for a session without a log"
    shared_after = os.path.getsize(DEFAULT_LOG_PATH) if os.path.exists(DEFAULT_LOG_PATH) else None
    assert shared_after == shared_before, "nor may it fall back to the shared log"


def test_a_run_event_reaches_the_stream_but_never_the_log_file(tmp_path):
    from agents.event_stream import COST
    from agents.progress_log import emit_run_event

    alice = new_session(log_path=str(tmp_path / "alice.jsonl"))
    with use_session(alice):
        emit_run_event(COST, agent="planner", model="m", cost_usd=0.01, seconds=2.0)
    assert [event.kind for event in alice.events.events_after(0)] == [COST]
    assert not os.path.exists(alice.log_path)
