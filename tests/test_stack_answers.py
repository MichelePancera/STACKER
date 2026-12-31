"""agents/stack_answers.py: STACK is never asked twice about the same variant of the same question."""
import pytest

from agents import stack_answers
from agents.stack_api_client import StackApiClient

XML = "<quiz><question type=\"stack\"><stackversion><text>2026062900</text></stackversion>%s</question></quiz>"


def _question(*seeds):
    return XML % "".join(f"<deployedseed>{s}</deployedseed>" for s in seeds)


@pytest.fixture
def asked(tmp_path, monkeypatch):
    monkeypatch.setenv(stack_answers.FILE_ENV, str(tmp_path / "answers.sqlite"))
    calls = []

    def post(self, route, body, timeout=None):
        import re
        seeds = re.findall(r"<deployedseed>(\d+)", body["questionDefinition"])
        calls.append((self.base_url, *seeds))
        said = "the CAS timed out" if "9" in seeds else ""
        return {"messages": "", "isupgradeerror": False, "results": {s: {"passes": 1, "messages": said, "outcomes": {"1": {"passed": True}}} for s in seeds}}, None
    monkeypatch.setattr(StackApiClient, "_post", post)
    return calls


def test_more_variants_ask_only_for_the_new_ones_and_the_answer_is_whole(asked):
    client = StackApiClient(base_url="https://one.example.org")
    client.test(_question(1, 2, 3))
    reply, error = client.test(_question(1, 2, 3, 4, 5))
    assert error is None and sorted(reply["results"]) == ["1", "2", "3", "4", "5"]
    assert sorted(seed for _, seed in asked) == ["1", "2", "3", "4", "5"]


def test_a_change_another_server_or_a_week_asks_again(asked, monkeypatch):
    client = StackApiClient(base_url="https://one.example.org")
    client.test(_question(1, 2))
    client.test(_question(1, 2).replace("</question>", "<!-- changed --></question>"))
    assert len(asked) == 4
    StackApiClient(base_url="https://two.example.org").test(_question(1, 2))
    assert len(asked) == 6
    monkeypatch.setattr(stack_answers, "KEPT_FOR", -1)
    client.test(_question(1, 2))
    assert len(asked) == 8


def test_an_answer_with_a_complaint_in_it_isnt_kept(asked):
    client = StackApiClient(base_url="https://one.example.org")
    client.test(_question(8, 9))
    client.test(_question(8, 9))
    assert [seed for _, seed in asked].count("9") == 2 and [seed for _, seed in asked].count("8") == 1


def test_a_broken_file_is_no_trouble(asked, tmp_path):
    (tmp_path / "answers.sqlite").write_text("not a database at all, only words " * 50, encoding="utf-8")
    reply, error = StackApiClient(base_url="https://one.example.org").test(_question(1, 2))
    assert error is None and len(reply["results"]) == 2


def test_a_drawn_question_is_asked_once_unless_stack_picks_or_it_has_a_picture_or_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv(stack_answers.FILE_ENV, str(tmp_path / "answers.sqlite"))
    calls, extra = [], {}

    def post(self, route, body, timeout=None):
        calls.append(route)
        return {"questionrender": "<p>Compute</p>", "questionassets": {}, **extra}, None
    monkeypatch.setattr(StackApiClient, "_post", post)
    client = StackApiClient(base_url="https://one.example.org")
    assert client.render(_question(1)) == client.render(_question(1)) and len(calls) == 1
    for question, more in ((_question(1, 2), {}), (_question(), {}), (_question(3), {"questionassets": {"a.svg": "b.svg"}}), (_question(4), {"questionrender": "Rendering of text content failed"})):
        calls.clear()
        extra.clear()
        extra.update(more)
        client.render(question)
        client.render(question)
        assert len(calls) == 2, question
