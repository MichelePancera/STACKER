"""
A bank's Overview (agents/bank_overview.py, webapp/server/overview_routes.py;
2026-11-09): the description is the bank's README.md, saved as one commit to
main and refused over someone else's; the activity counts the changes on main
by day and by person; the settings (agents/bank_settings.py) are read and
saved the same way. On the real throwaway git bank.
"""

import datetime
import os
import subprocess

from fastapi.testclient import TestClient

from agents import bank_overview, bank_settings, question_bank
from tests.conftest import _git
from tests.test_webapp_materials import _client


def _commit(bank, name, author, day):
    """A change on main, made by `author` on `day` ("YYYY-MM-DD"), pushed."""
    with open(os.path.join(bank, name), "w", encoding="utf-8") as f:
        f.write(f"{author} {day}\n")
    _git(["add", name], cwd=bank)
    env = {**os.environ, "GIT_AUTHOR_DATE": f"{day}T12:00:00", "GIT_COMMITTER_DATE": f"{day}T12:00:00"}
    subprocess.run(["git", "-c", f"user.name={author}", "commit", "-m", f"Change {name}"], cwd=bank, env=env,
                   check=True, capture_output=True)
    _git(["push", "origin", "main"], cwd=bank)


def test_a_bank_without_a_readme_has_an_empty_description_and_saving_writes_one(bank):
    assert bank_overview.read_description(bank) == ""
    after = bank_overview.save_description("# Algebra\n\nFor the first year.", bank, opened_as="")
    assert after == "# Algebra\n\nFor the first year."   # (read back without its last newline)
    # One commit on main, the README as GitHub will show it.
    assert question_bank.read_repo_file("README.md", bank_root=bank) == after
    assert _git(["log", "origin/main", "-1", "--format=%s"], cwd=bank) == "Describe this bank"


def test_a_save_over_someone_else_s_change_is_refused_and_writes_nothing(bank):
    bank_overview.save_description("Theirs.", bank, opened_as="")
    commits = _git(["rev-list", "--count", "origin/main"], cwd=bank)
    try:
        bank_overview.save_description("Mine.", bank, opened_as="")   # opened before theirs was saved
        raise AssertionError("saved over a description changed meanwhile")
    except bank_overview.DescriptionChanged:
        pass
    assert bank_overview.read_description(bank) == "Theirs."
    assert _git(["rev-list", "--count", "origin/main"], cwd=bank) == commits


def test_the_same_text_again_makes_no_commit(bank):
    bank_overview.save_description("Same.", bank, opened_as="")
    commits = _git(["rev-list", "--count", "origin/main"], cwd=bank)
    bank_overview.save_description("Same.\n", bank, opened_as="Same.\n")
    assert _git(["rev-list", "--count", "origin/main"], cwd=bank) == commits


def test_activity_counts_changes_by_day_and_person_over_the_last_year(bank):
    today = datetime.date(2026, 11, 9)
    _commit(bank, "a.txt", "Anna", "2026-11-02")
    _commit(bank, "b.txt", "Anna", "2026-11-02")
    _commit(bank, "c.txt", "Ben", "2026-10-15")
    _commit(bank, "d.txt", "Ben", "2025-01-10")   # more than a year before today: not counted
    seen = bank_overview.activity(bank, today=today)
    assert seen["since"] == "2025-11-04"           # 371 days, today included
    assert seen["days"]["2026-11-02"] == 2 and seen["days"]["2026-10-15"] == 1
    assert "2025-01-10" not in seen["days"]
    assert seen["people"][0] == {"name": "Anna", "changes": 2}
    # Newest day first (the fixture's own first commit, "Test", carries the real date of the run).
    ours = [r["subject"] for r in seen["recent"] if r["author"] != "Test"]
    assert ours == ["Change b.txt", "Change a.txt", "Change c.txt"]
    assert seen["started"] is not None             # the fixture's first commit


def test_the_bank_s_web_address_comes_from_its_origin(bank, monkeypatch):
    for remote, web in [("git@github.com:idems/algebra.git", "https://github.com/idems/algebra"),
                        ("https://github.com/idems/algebra.git", "https://github.com/idems/algebra"),
                        ("https://token@git.idems.international/IDEMS/bank", "https://git.idems.international/IDEMS/bank")]:
        _git(["remote", "set-url", "origin", remote], cwd=bank)
        assert bank_overview.web_address(bank) == web
    _git(["remote", "set-url", "origin", "C:/somewhere/origin.git"], cwd=bank)
    assert bank_overview.web_address(bank) is None


def test_the_routes_read_and_save_and_say_why_a_save_was_refused(tmp_path, bank):
    client: TestClient = _client(tmp_path, bank)
    seen = client.get("/api/banks/Bank/overview").json()
    assert seen["description"] == "" and "days" in seen["activity"]
    saved = client.put("/api/banks/Bank/description", json={"text": "Ours.", "opened_as": ""})
    assert saved.status_code == 200 and saved.json()["description"] == "Ours."
    stale = client.put("/api/banks/Bank/description", json={"text": "Late.", "opened_as": ""})
    assert stale.status_code == 409 and "changed this bank's description" in stale.json()["detail"]


def test_the_settings_routes_read_and_save_and_say_why_a_save_was_refused(tmp_path, bank):
    """The bank's settings (agents/bank_settings.py) beside its description, refused the same way."""
    client: TestClient = _client(tmp_path, bank)
    seen = client.get("/api/banks/Bank/settings").json()
    assert seen["settings"] == {"stack_version": "", "feedback_placement": "inline", "sharing": "ask"}
    assert {"release": "4.11.1", "stack_version": "2026010500"} in seen["releases"]
    assert seen["releases"][0]["release"] == bank_settings.STACK_RELEASES[-1][0], "newest first"
    assert seen["suggested"] is None   # the fixture's questions carry no STACK version
    wanted = {"stack_version": "2026010500", "feedback_placement": "end", "sharing": "community"}
    saved = client.put("/api/banks/Bank/settings", json={"settings": wanted, "opened_as": seen["settings"]})
    assert saved.status_code == 200 and saved.json() == {"settings": wanted}
    assert client.get("/api/banks/Bank/settings").json()["settings"] == wanted
    stale = client.put("/api/banks/Bank/settings", json={"settings": {"stack_version": ""}, "opened_as": seen["settings"]})
    assert stale.status_code == 409 and "changed this bank's settings" in stale.json()["detail"]
    bad = client.put("/api/banks/Bank/settings", json={"settings": {"stack_version": "4.11.1"}, "opened_as": wanted})
    assert bad.status_code == 422 and "10-digit" in bad.json()["detail"]
    assert client.get("/api/banks/Bank/settings").json()["settings"] == wanted


def test_latest_changes_name_the_question_not_its_file():
    from agents.bank_overview import change_words

    assert change_words("Human edit: algebra/expand_a_square/expand_a_square.xml") == "Edited by hand: Expand a square"
    assert change_words("Put back as it was at 0123456789ab") == "Put back as it was in an earlier version"
    assert change_words("Changed from the chat: use x/2 instead") == "Changed from the chat: use x/2 instead"
