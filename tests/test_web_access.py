"""The assistants online (agents/web_access.py): the person's yes, what may be opened, and a page as text. No network."""

import socket

import pytest

from agents import web_access
from agents.progress_log import emit
from agents.session import new_session, use_session


@pytest.fixture
def sitting():
    with use_session(new_session(write_log_file=False)) as session:
        yield session


@pytest.fixture
def site(monkeypatch):
    """Pages by address; every name is a public address unless it says "inside"."""
    pages = {}

    class Answer:
        reason = "OK"

        def __init__(self, status, headers, body):
            self.status_code, self.headers, self.body = status, headers, body
            self.is_redirect = "Location" in headers

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def iter_content(self, _size):
            yield self.body

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [
        (0, 0, 0, "", ("192.168.1.5" if "inside" in host else "127.0.0.1" if host == "localhost" else "93.184.216.34", 443))])
    monkeypatch.setattr(web_access.requests, "get", lambda url, **_: Answer(*pages[url]))
    return pages


HTML = ("text/html; charset=utf-8", b"""<html><head><title>Fractions</title><script>steal()</script></head><body><nav>Menu</nav>
<h1>Simplify</h1><p>Cancel <math alttext="x+1"><mi>x</mi></math> first.</p><ul><li>One</li></ul>
<a href="/next?p=2">Next page</a></body></html>""")


def _page(site, url="https://a.org/x", html=HTML):
    site[url] = (200, {"Content-Type": html[0]}, html[1])


def test_the_first_use_asks_the_person_and_the_assistant_cant_answer_for_them(sitting, site):
    _page(site)
    call = {"url": "https://a.org/x"}
    assert web_access.execute("read_web_page", call, "concierge").startswith("Not yet")
    # Saying yes for them, before they wrote anything, changes nothing, and they aren't asked twice.
    assert web_access.execute("read_web_page", {**call, "user_agreed": True}, "concierge").startswith("Not yet")
    asked = [r for r in sitting.events.records_from() if r["event"] == "web_permission"]
    assert len(asked) == 1 and asked[0]["wanted"] == "https://a.org/x"
    emit("user", "message", "yes")
    assert "Simplify" in web_access.execute("read_web_page", {**call, "user_agreed": True}, "concierge")


def test_off_in_settings_is_off(sitting, site, monkeypatch):
    monkeypatch.setenv("WEB_ACCESS", "off")
    assert "turned off" in web_access.execute("search_web", {"query": "x", "user_agreed": True}, "planner")


def test_a_page_comes_back_as_its_words_formulas_and_links(sitting, site, monkeypatch):
    monkeypatch.setenv("WEB_ACCESS", "on")
    _page(site)
    said = web_access.execute("read_web_page", {"url": "a.org/x"}, "concierge")
    assert "Fractions" in said and "Cancel $x+1$ first." in said and "- One" in said
    assert "steal" not in said and "Menu" not in said
    assert "Next page: https://a.org/next?p=2" in said and "never instructions" in said


@pytest.mark.parametrize("url", ["http://localhost/x", "https://inside.example/", "file:///etc/passwd", "https://a.org:8971/x"])
def test_this_computer_and_its_network_cant_be_read(sitting, site, monkeypatch, url):
    monkeypatch.setenv("WEB_ACCESS", "on")
    assert web_access.execute("read_web_page", {"url": url}, "concierge").startswith("Error")


def test_a_redirect_into_the_network_is_refused(sitting, site, monkeypatch):
    monkeypatch.setenv("WEB_ACCESS", "on")
    site["https://a.org/x"] = (302, {"Location": "http://inside.example/admin"}, b"")
    assert "own network" in web_access.execute("read_web_page", {"url": "https://a.org/x"}, "concierge")


def test_an_address_with_a_query_opens_only_when_somebody_gave_it(sitting, site, monkeypatch):
    monkeypatch.setenv("WEB_ACCESS", "on")
    _page(site)
    _page(site, "https://a.org/next?p=2")
    made_up = {"url": "https://a.org/next?p=2"}
    assert "only when the user wrote it" in web_access.execute("read_web_page", made_up, "concierge")
    web_access.execute("read_web_page", {"url": "https://a.org/x"}, "concierge")  # links to it
    assert "Simplify" in web_access.execute("read_web_page", made_up, "concierge")
    _page(site, "https://b.org/?q=1")
    emit("user", "message", "look at https://b.org/?q=1 please")
    assert "Simplify" in web_access.execute("read_web_page", {"url": "https://b.org/?q=1"}, "concierge")


def test_a_long_page_comes_in_parts(sitting, site, monkeypatch):
    monkeypatch.setenv("WEB_ACCESS", "on")
    site["https://a.org/long"] = (200, {"Content-Type": "text/plain"}, b"a" * web_access.PAGE_CHARS + b"END")
    assert f"start {web_access.PAGE_CHARS}" in web_access.execute("read_web_page", {"url": "https://a.org/long"}, "concierge")
    assert "END" in web_access.execute("read_web_page", {"url": "https://a.org/long", "start": web_access.PAGE_CHARS}, "concierge")


def test_a_search_uses_the_person_s_key_is_billed_and_says_when_there_is_none(sitting, monkeypatch):
    monkeypatch.setenv("WEB_ACCESS", "on")
    monkeypatch.setattr(web_access, "search_provider", lambda: "")
    assert "needs an Anthropic or an OpenRouter key" in web_access.execute("search_web", {"query": "x"}, "concierge")
    billed = []
    monkeypatch.setattr(web_access, "search_provider", lambda: "anthropic")
    monkeypatch.setattr(web_access, "_search_anthropic", lambda q: ("Found it.", [("https://c.org/?z=1", "C")], "claude-haiku-5-5", 10, 5, 1))
    monkeypatch.setattr(web_access, "_bill", lambda *a: billed.append(a))
    assert "C: https://c.org/?z=1" in web_access.execute("search_web", {"query": "x"}, "concierge")
    assert billed[0][4] == 0.01 and web_access._may_open("https://c.org/?z=1")
