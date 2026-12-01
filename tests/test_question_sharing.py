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



# --- sending it to the open bank on GitHub (git and gh stood in) -----------------------------------------------


class _Git:
    """A stand-in git: records each command; answers by verb ("push-main" and "push-pr" for the two pushes), a list
    of answers taken one a call."""

    def __init__(self, answers=None):
        self.commands, self.answers = [], {k: list(v) if isinstance(v, list) else [v] for k, v in (answers or {}).items()}

    def __call__(self, command, cwd, env, timeout):
        import subprocess
        self.commands.append(command)
        verb = next(word for word in command
                    if word in ("clone", "fetch", "checkout", "clean", "add", "commit", "push", "config", "remote"))
        if verb == "push":
            verb = "push-main" if command[-1] == "HEAD:main" else "push-pr"
        if verb == "clone":
            os.makedirs(os.path.join(command[-1], ".git"), exist_ok=True)
        assert env["GIT_TERMINAL_PROMPT"] == "0", "git never asks anyone"
        queue = self.answers.get(verb) or [(0, "", "")]
        code, out, err = queue.pop(0) if len(queue) > 1 else queue[0]
        return subprocess.CompletedProcess(command, code, out, err)

    def pushes(self):
        return [c for c in self.commands if "push" in c]


PULL = "https://github.com/IDEMSInternational/STACKER-open-bank/pull/7"


class _Gh:
    """A stand-in gh, signed in as "teacher" (or not at all), recording each command."""

    def __init__(self, signed_in=True, waiting=()):
        self.commands, self.signed_in, self.waiting = [], signed_in, list(waiting)

    def __call__(self, args):
        self.commands.append(args)
        if args == ["api", "user"]:
            if not self.signed_in:
                raise RuntimeError("To get started with GitHub CLI, please run: gh auth login")
            return json.dumps({"login": "teacher", "id": 42})
        if args[:3] == ["api", "-X", "POST"] and args[3].endswith("/forks"):
            return json.dumps({"full_name": "teacher/STACKER-open-bank"})
        if args[0] == "api":
            return "{}"
        if args[:2] == ["pr", "list"]:
            return json.dumps(self.waiting)
        if args[:2] == ["pr", "create"]:
            return PULL
        raise AssertionError(args)


@pytest.fixture
def gh(monkeypatch):
    from agents import reporting
    stand_in = _Gh()
    monkeypatch.setattr(reporting, "_gh", stand_in)
    return stand_in


def _sender(*parts):
    return os.path.join(open_bank_contributions.queue_dir(), "_sender", *parts)


def test_a_community_question_goes_straight_into_the_open_bank_with_its_entry_and_its_score(bank, monkeypatch, gh):
    """Michele, 2026-11-30: "STACKER should push straight to the community but with a score"."""
    monkeypatch.setenv("OPEN_BANK_URL", open_bank.DEFAULT_URL)   # git is stood in: no network
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    open_bank_contributions.prepare("B", PATH, XML, DESCRIPTION,
                                    quality={"score": 4, "reason": "works", "problems": ["no hint on a sign slip"]})
    git = _Git()
    record = open_bank_contributions.send("B", PATH, runner=git)
    assert record["state"] == "sent" and record["pull_request"] == ""
    assert [p[-1] for p in git.pushes()] == ["HEAD:main"], "straight into main, no pull request"
    assert os.path.isfile(_sender("questions", "contributed", "algebra", "roots", "roots.xml"))
    [name] = os.listdir(_sender("index", "added"))
    item = json.load(open(_sender("index", "added", name), encoding="utf-8"))
    assert item["entry"]["path"] == "contributed/algebra/roots", "its entry in the same commit, in its own file"
    assert item["quality"] == 4 and "no hint on a sign slip" not in json.dumps(item), "the score, not the faults"
    assert not os.path.exists(_sender("index", "plan_library.json")), "no shared file for two sends to fight over"
    add = next(c for c in git.commands if "add" in c)
    assert f"index/added/{name}" in add
    assert ["git", "-c", "core.longpaths=true", "config", "user.email",
            "42+teacher@users.noreply.github.com"] in git.commands, "the commit is by their GitHub no-reply address"
    # What was sent is what a search of another copy of the open bank reads.
    from agents.examples_catalog import load_catalog
    from agents.plan_library import load_library
    monkeypatch.setenv("OPEN_BANK_DIR", _sender())
    entry = load_library()[item["entry"]["id"]]
    assert entry.quality == 4 and entry.path == "contributed/algebra/roots"
    assert item["example"]["id"] in load_catalog()
    monkeypatch.setenv("OPEN_BANK_DIR", "")
    shown = question_sharing.view("B", PATH, bank)["contribution"]
    assert shown["words"].startswith("In the open bank") and shown["quality"] == 4


def test_a_login_that_can_t_write_to_the_open_bank_sends_a_pull_request_from_their_fork(bank, monkeypatch, gh):
    monkeypatch.setenv("OPEN_BANK_URL", open_bank.DEFAULT_URL)
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    git = _Git({"push-main": (1, "", "remote: Permission to IDEMSInternational/STACKER-open-bank.git denied to teacher.\n"
                                     "fatal: unable to access: The requested URL returned error: 403")})
    record = open_bank_contributions.send("B", PATH, runner=git)
    assert record["state"] == "sent" and record["pull_request"] == PULL
    pushed = git.pushes()[-1]
    assert pushed[-2] == "https://github.com/teacher/STACKER-open-bank.git"
    assert pushed[-1].startswith("HEAD:refs/heads/contribution/")
    create = next(c for c in gh.commands if c[:2] == ["pr", "create"])
    assert create[create.index("--head") + 1].startswith("teacher:contribution/")
    assert "review" in question_sharing.view("B", PATH, bank)["contribution"]["words"]
    # Sent again while it waits: the same pull request, updated by the push, none opened beside it.
    gh.waiting = [{"url": PULL, "headRepositoryOwner": {"login": "teacher"}}]
    gh.commands.clear()
    assert open_bank_contributions.send("B", PATH, runner=git)["pull_request"] == PULL
    assert not [c for c in gh.commands if c[:2] == ["pr", "create"]]


def test_without_a_github_sign_in_nothing_is_sent_and_it_says_to_sign_in(bank, monkeypatch, gh):
    monkeypatch.setenv("OPEN_BANK_URL", open_bank.DEFAULT_URL)
    gh.signed_in = False
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    git = _Git()
    record = open_bank_contributions.send("B", PATH, runner=git)
    assert record["state"] == "not_sent" and "sign in to GitHub" in record["problem"] and not git.commands


def test_another_server_gets_forgejo_s_pull_request(bank, monkeypatch):
    monkeypatch.setenv("OPEN_BANK_URL", "https://forge.example.org/me/open-bank.git")
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    git = _Git({"push-main": (1, "", "remote: User permission denied for writing.\nerror: failed to push some refs"),
                "push-pr": (0, "", "remote:   https://forge.example.org/me/open-bank/pulls/3\n")})
    record = open_bank_contributions.send("B", PATH, runner=git)
    assert record["state"] == "sent" and record["pull_request"].endswith("/pulls/3")
    assert "HEAD:refs/for/main" in git.pushes()[-1]


def test_someone_else_s_push_meanwhile_is_met_by_starting_again_from_the_new_main(bank, monkeypatch, gh):
    monkeypatch.setenv("OPEN_BANK_URL", open_bank.DEFAULT_URL)
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    git = _Git({"push-main": [(1, "", " ! [rejected] HEAD -> main (fetch first)\nerror: failed to push some refs"),
                              (0, "", "")]})
    record = open_bank_contributions.send("B", PATH, runner=git)
    assert record["state"] == "sent" and len(git.pushes()) == 2
    assert sum(1 for c in git.commands if "fetch" in c) == 2, "fetched again before the second try"


def test_a_send_that_fails_says_why_and_can_be_sent_again(bank, monkeypatch, gh):
    monkeypatch.setenv("OPEN_BANK_URL", open_bank.DEFAULT_URL)
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    no_login = _Git({"push-main": (128, "", "fatal: could not read Username for 'https://github.com'")})
    record = open_bank_contributions.send("B", PATH, runner=no_login)
    assert record["state"] == "not_sent" and "github.com" in record["problem"]
    words = question_sharing.view("B", PATH, bank)["contribution"]["words"]
    assert words.startswith("Not sent to the open bank yet:")
    unchanged = _Git({"commit": (1, "nothing to commit, working tree clean", "")})
    assert "nothing new to send" in open_bank_contributions.send("B", PATH, runner=unchanged)["problem"]
    assert not unchanged.pushes(), "nothing pushed when nothing changed"


def test_a_question_started_from_a_community_bank_s_stays_private(bank):
    """Those banks state no licence, and the open bank's is CC BY-SA (2026-12-01)."""
    from agents.plan_origin import Origin
    origin = Origin(id="open:calculus/x", kind="open", title="A limit", source="calculus/top/x.xml", path="x",
                    where="the community bank Calculus", plan="GOAL: a limit.", community="calculus")
    _question(bank)
    write_question(bank, "algebra/roots/roots_logs.md", LOG + "\n## Entry 2 — planner\n\n" + origin.body() + "\n")
    with pytest.raises(ValueError, match="community bank"):
        question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    assert question_sharing.view("B", PATH, bank, fetch=True)["sharing"] == PRIVATE
    assert open_bank_contributions.find("B", PATH) is None


def test_send_again_reads_the_bank_first_and_never_sends_a_question_made_private(bank):
    _question(bank)
    question_sharing.set_sharing("B", PATH, COMMUNITY, bank)
    again = question_sharing.send_again("B", PATH, bank)
    assert again["sharing"] == COMMUNITY and again["contribution"]["state"] == "waiting"
    question_sharing.set_sharing("B", PATH, PRIVATE, bank)
    with pytest.raises(ValueError, match="isn't a community question any more"):
        question_sharing.send_again("B", PATH, bank)
    assert open_bank_contributions.find("B", PATH) is None
