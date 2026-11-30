"""
Community or private (agents/question_sharing.py, agents/open_bank_contributions.py, webapp/server/sharing_routes.py;
Michele, 2026-11-29): the choice kept in the bank beside the question, and a Community question prepared as a
contribution to the open bank, queued on this computer. On a real throwaway bank; nothing here reaches the network
or the open bank (tests/conftest.py's no_real_open_bank refuses any git run for it, and OPEN_BANK_HOME is the test's).
"""

import json
import os

import pytest

from agents import bank_settings, open_bank, open_bank_contributions, question_sharing
from agents.question_sharing import COMMUNITY, PRIVATE
from tests.conftest import _git, write_question

PATH = "algebra/roots/roots.xml"
# Compact on purpose: the contribution must come out import-safe whatever the bank holds.
XML = ('<?xml version="1.0" encoding="UTF-8"?>\n<quiz><question type="stack"><name><text>Roots</text></name>'
       '<questiontext format="html"><text><![CDATA[<p>Solve [[input:ans1]] [[validation:ans1]]</p>]]></text></questiontext>'
       '<input><name>ans1</name><type>algebraic</type><tans>[-2,2]</tans></input></question></quiz>\n')
DESCRIPTION = "# Roots\n\nGOAL: solve a quadratic.\n"
LOG = "# Metadata\n\n## Entry 1 — planner\n\n**Issue:**\n- #46\n\nsecret reasoning of the agents\n"


def _on_main(bank, folder):
    _git(["fetch", "origin"], cwd=bank)
    return set(_git(["ls-tree", "-r", "--name-only", "origin/main", "--", folder], cwd=bank).split())


def _commits(bank):
    _git(["fetch", "origin"], cwd=bank)
    return int(_git(["rev-list", "--count", "origin/main"], cwd=bank))


def _question(bank):
    write_question(bank, PATH, XML)
    write_question(bank, "algebra/roots/roots_description.md", DESCRIPTION)
    write_question(bank, "algebra/roots/roots_logs.md", LOG)


# --- the mark -------------------------------------------------------------------------------------------------


def test_only_a_mark_that_says_community_shares_a_question():
    assert question_sharing.read_mark(question_sharing.mark_text()) == COMMUNITY
    assert question_sharing.read_mark(None) == PRIVATE
    assert question_sharing.read_mark("not json") == PRIVATE
    assert question_sharing.read_mark('{"sharing": "everyone"}') == PRIVATE
    assert question_sharing.mark_path(PATH) == "sharing/algebra/roots/roots.xml.json"


def test_a_question_with_no_mark_is_private_and_the_bank_asks_by_default(bank):
    _question(bank)
    seen = question_sharing.view("B", PATH, bank, fetch=True)
    assert seen == {"sharing": PRIVATE, "default": "ask", "contribution": None}


# --- making it community, then private -------------------------------------------------------------------------


def test_community_puts_its_mark_on_main_and_queues_it_for_the_open_bank(bank):
    _question(bank)
    done = question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    assert done["sharing"] == COMMUNITY
    assert _on_main(bank, "sharing") == {"sharing/algebra/roots/roots.xml.json"}
    waiting = done["contribution"]
    assert waiting["state"] == "waiting" and waiting["has_description"]
    assert waiting["target"] == "questions/contributed/algebra/roots"

    record = open_bank_contributions.find("B", PATH)
    assert record["files"] == ["questions/contributed/algebra/roots/roots.xml",
                               "questions/contributed/algebra/roots/roots_description.md",
                               "questions/contributed/algebra/roots/roots_logs.md"]
    # In STACKER's own folder (OPEN_BANK_HOME), never inside a copy of the open bank.
    assert open_bank_contributions.queue_dir().startswith(open_bank.copies_home())
    files = _contribution_files("B", PATH)
    assert "<falsescore>" in files["roots.xml"] or "<forbidwords>" in files["roots.xml"]   # import-safe, not compact
    assert files["roots_description.md"] == DESCRIPTION
    log = files["roots_logs.md"]
    # A fresh log in the open bank's shape: never the person's own, with its issues and the agents' reasoning.
    assert "- **Title:** Roots" in log and "- **Source:**" in log
    assert "#46" not in log and "secret reasoning" not in log
    assert "- **Licence:** CC BY-SA 4.0" in log   # the open bank's own; DRAFT for Michele to confirm


def _contribution_files(bank_name, path):
    record = open_bank_contributions.find(bank_name, path)
    home = open_bank_contributions.queue_dir()
    (key,) = [k for k in os.listdir(home) if os.path.isfile(os.path.join(home, k, "contribution.json"))]
    base = os.path.join(home, key, *record["target"].split("/"))
    found = {}
    for name in os.listdir(base):
        with open(os.path.join(base, name), encoding="utf-8") as f:
            found[name] = f.read()
    return found


def test_community_again_queues_the_bank_s_new_version_without_a_second_mark(bank):
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    before = _commits(bank)
    _git(["pull", "--ff-only", "origin", "main"], cwd=bank)   # the mark went to main from a scratch copy
    write_question(bank, PATH, XML.replace("Roots", "Roots again"))
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    assert _commits(bank) == before + 1                     # the new version's own commit only
    assert "Roots again" in _contribution_files("B", PATH)["roots.xml"]


def test_private_takes_the_mark_off_and_the_contribution_out_of_the_queue(bank):
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    done = question_sharing.set_sharing("B", PATH, PRIVATE, bank)
    assert done == {"sharing": PRIVATE, "default": "ask", "contribution": None}
    assert _on_main(bank, "sharing") == set()
    assert open_bank_contributions.find("B", PATH) is None


def test_private_on_a_question_never_shared_writes_nothing(bank):
    _question(bank)
    before = _commits(bank)
    question_sharing.set_sharing("B", PATH, PRIVATE, bank)
    assert _commits(bank) == before


def test_a_question_with_no_description_goes_without_one(bank):
    write_question(bank, PATH, XML)
    done = question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    assert not done["contribution"]["has_description"]
    assert set(_contribution_files("B", PATH)) == {"roots.xml", "roots_logs.md"}


def test_nothing_is_shared_for_a_question_not_in_the_bank_or_an_unknown_choice(bank):
    _question(bank)
    before = _commits(bank)
    with pytest.raises(ValueError, match="isn't in the bank"):
        question_sharing.set_sharing("B", "algebra/other/other.xml", COMMUNITY, bank)
    with pytest.raises(ValueError):
        question_sharing.set_sharing("B", PATH, "everyone", bank)
    assert _commits(bank) == before
    assert open_bank_contributions.find("B", "algebra/other/other.xml") is None


def test_the_open_bank_folder_keeps_a_question_s_category_and_name():
    assert open_bank_contributions.target_folder("algebra/roots/roots.xml") == "contributed/algebra/roots"
    assert open_bank_contributions.target_folder("old/flat.xml") == "contributed/old/flat"
    assert open_bank_contributions.target_folder("Top Level/a b.xml") == "contributed/Top_Level/a_b"


# --- the bank's default --------------------------------------------------------------------------------------------


def test_the_bank_s_default_is_ask_until_set_and_a_bad_one_is_refused(bank):
    assert bank_settings.clean({})["sharing"] == "ask"
    assert bank_settings.clean({"sharing": "community"})["sharing"] == "community"
    assert bank_settings.clean({"sharing": "everyone"})["sharing"] == "ask"
    with pytest.raises(ValueError):
        bank_settings.save_settings({"sharing": "everyone"}, bank, bank_settings.DEFAULTS)
    saved = bank_settings.save_settings({**bank_settings.DEFAULTS, "sharing": "private"}, bank, bank_settings.DEFAULTS)
    assert saved["sharing"] == "private"
    assert question_sharing.bank_default(bank) == "private"
    assert json.loads(_git(["show", "origin/main:bank_settings.json"], cwd=bank))["sharing"] == "private"


# --- the routes ------------------------------------------------------------------------------------------------------


def test_the_routes_read_and_change_it(bank, tmp_path, monkeypatch):
    from agents.question_banks import BankInfo
    from tests.test_webapp_server import _client
    from webapp.server import sharing_routes
    _question(bank)
    monkeypatch.setattr(sharing_routes, "resolve_bank", lambda name: BankInfo(name=name, path=bank))
    client = _client(tmp_path)
    assert client.get("/api/banks/Bank/sharing", params={"path": PATH}).json()["sharing"] == PRIVATE
    made = client.put("/api/banks/Bank/sharing", json={"path": PATH, "sharing": COMMUNITY})
    assert made.status_code == 200 and made.json()["contribution"]["state"] == "waiting"
    assert client.get("/api/banks/Bank/sharing", params={"path": PATH}).json()["sharing"] == COMMUNITY
    missing = client.put("/api/banks/Bank/sharing", json={"path": "nope/nope.xml", "sharing": COMMUNITY})
    assert missing.status_code == 422 and "Nothing was changed" in missing.json()["detail"]
    # Add to bank's page asks with no question yet (a draft's row): the bank's default alone.
    assert client.get("/api/banks/Bank/sharing", params={"path": ""}).json() == \
        {"sharing": PRIVATE, "default": "ask", "contribution": None}



# --- sending it: a pull request on the open bank (git stood in) -----------------------------------------------


class _Git:
    """A stand-in git: records each command, answers what `answers` says for its verb."""

    def __init__(self, answers=None):
        self.commands, self.answers = [], answers or {}

    def __call__(self, command, cwd, env, timeout):
        import subprocess
        self.commands.append(command)
        verb = next(word for word in command if word in ("clone", "fetch", "checkout", "clean", "add", "commit", "push"))
        if verb == "clone":
            os.makedirs(os.path.join(command[-1], ".git"), exist_ok=True)
        assert env["GIT_TERMINAL_PROMPT"] == "0", "git never asks anyone"
        code, out, err = self.answers.get(verb, (0, "", ""))
        return subprocess.CompletedProcess(command, code, out, err)


PULL = "https://git.idems.international/IDEMSInternational/STACKER-open-bank/pulls/7"


def test_a_community_question_is_sent_as_a_pull_request_with_the_person_s_own_login(bank, monkeypatch):
    monkeypatch.setenv("OPEN_BANK_URL", open_bank.DEFAULT_URL)   # git is stood in: no network
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    git = _Git({"push": (0, "", f"remote: Visit the existing pull request:\nremote:   {PULL}\n")})
    record = open_bank_contributions.send("B", PATH, runner=git)
    assert record["state"] == "sent" and record["pull_request"] == PULL
    push = next(c for c in git.commands if "push" in c)
    assert "HEAD:refs/for/main" in push and any(o.startswith("topic=") for o in push)
    assert any(o.startswith("title=Contributed: Roots") for o in push)
    sender = os.path.join(open_bank_contributions.queue_dir(), "_sender")
    assert os.path.isfile(os.path.join(sender, "questions", "contributed", "algebra", "roots", "roots.xml"))
    shown = question_sharing.view("B", PATH, bank)["contribution"]
    assert shown["state"] == "sent" and shown["pull_request"] == PULL and "review" in shown["words"]


def test_a_send_that_fails_says_why_and_can_be_sent_again(bank, monkeypatch):
    monkeypatch.setenv("OPEN_BANK_URL", open_bank.DEFAULT_URL)   # git is stood in: no network
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    no_login = _Git({"push": (128, "", "fatal: could not read Username for 'https://git.idems.international'")})
    record = open_bank_contributions.send("B", PATH, runner=no_login)
    assert record["state"] == "not_sent" and "login" in record["problem"]
    words = question_sharing.view("B", PATH, bank)["contribution"]["words"]
    assert words.startswith("Not sent to the open bank yet:") and "git ls-remote" in words
    unchanged = _Git({"commit": (1, "nothing to commit, working tree clean", "")})
    assert "nothing new to send" in open_bank_contributions.send("B", PATH, runner=unchanged)["problem"]
    assert not any("push" in c for c in unchanged.commands), "nothing pushed when nothing changed"


def test_send_again_reads_the_bank_first_and_never_sends_a_question_made_private(bank):
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    again = question_sharing.send_again("B", PATH, bank)
    assert again["sharing"] == COMMUNITY and again["contribution"]["state"] == "waiting"
    question_sharing.set_sharing("B", PATH, PRIVATE, bank)
    with pytest.raises(ValueError, match="isn't a community question any more"):
        question_sharing.send_again("B", PATH, bank)
    assert open_bank_contributions.find("B", PATH) is None
