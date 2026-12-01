"""
The community banks STACKER reads beside the open bank (agents/community_banks.py, 2026-11-28): which ones, their
copies kept with the open bank's code, and their questions in the Planner's library, the Author's examples, a
plan started from one of them and where it is said to come from. git is a fake here (tests/conftest.py).
"""

import json
import os
import subprocess

from agents import community_banks, open_bank
from agents.community_banks import banks, copy_dir, default_banks, refresh, status

T0 = 1_800_000_000.0


class FakeGit:
    """open_bank.run_git's stand-in: a clone that works makes the folder with a community bank's index."""

    def __init__(self, clone=(0, "")):
        self.calls, self.clone = [], clone

    def __call__(self, command, cwd, env, timeout):
        self.calls.append(command)
        code, stderr = self.clone
        if command[3] == "clone" and code == 0:
            os.makedirs(os.path.join(command[-1], ".git"))
            os.makedirs(os.path.join(command[-1], "index"))
            for name in ("plan_library.json", "examples_catalog.json"):
                with open(os.path.join(command[-1], "index", name), "w", encoding="utf-8") as f:
                    f.write("[]")
        return subprocess.CompletedProcess(command, code, "", stderr)


def test_ours_are_the_eight_public_banks_on_github_unless_the_settings_say_otherwise():
    ours = default_banks()
    assert len(ours) == 8 and all(b["url"].startswith("https://github.com/IDEMSInternational/STACKER-bank-")
                                  for b in ours)
    assert banks({}) == ours
    assert banks({"COMMUNITY_BANKS": "off"}) == [], "off: none (as in every test's own settings)"
    mine = banks({"COMMUNITY_BANKS": f"{ours[0]['url']}, https://example.org/me/STACKER-bank-geometry.git"})
    assert [b["name"] for b in mine] == [ours[0]["name"], "geometry"], "a known address keeps our name"


def test_each_is_copied_into_a_folder_of_its_own_with_long_paths_and_named_in_its_messages(tmp_path):
    env = {"OPEN_BANK_HOME": str(tmp_path / "copies"),
           "COMMUNITY_BANKS": "https://example.org/a/STACKER-bank-calc.git,https://example.org/a/STACKER-bank-stats.git"}
    git = FakeGit()
    assert set(refresh(env, runner=git, now=T0).values()) == {"copying"}
    clones = [c for c in git.calls if c[3] == "clone"]
    assert len(clones) == 2 and all("core.longpaths=true" in c for c in clones)
    assert [v["found"] for v in status(env)] == [True, True]
    assert copy_dir("https://example.org/a/STACKER-bank-calc.git", env).startswith(str(tmp_path / "copies" / "community"))
    # A day hasn't passed: nothing again.
    assert set(refresh(env, runner=git, now=T0 + 60).values()) == {"not due"}

    # A private repo with no login: that bank isn't read, said with its own name, and the open bank is untouched.
    env = {"OPEN_BANK_HOME": str(tmp_path / "other"), "COMMUNITY_BANKS": "https://example.org/a/STACKER-bank-calc.git"}
    refresh(env, runner=FakeGit(clone=(128, "fatal: could not read Username for 'https://example.org'")), now=T0)
    [view] = status(env)
    assert not view["found"] and view["problem"].startswith("The community bank calc couldn't be copied")
    assert "The community bank calc couldn't be read from example.org" in view["problem"] and "OPEN_BANK_DIR" not in view["problem"]
    assert not os.path.exists(open_bank.managed_dir({**env, "OPEN_BANK_URL": open_bank.DEFAULT_URL}))


def _community_bank(root, name, path="C/q"):
    """A community bank's clone as tools/build_community_bank.py leaves it: its question, its index, its catalog."""
    bank = root / name
    question = bank / "top" / (path + ".xml")
    question.parent.mkdir(parents=True)
    question.write_text('<quiz><question type="stack"><name><text>Q</text></name></question></quiz>', encoding="utf-8")
    (bank / "index").mkdir()
    entry = {"id": f"open:{name}/{path}", "title": "Q", "kind": "open", "licence": "not stated",
             "source": f"{name}/top/{path}.xml", "path": path, "rows": ""}
    (bank / "index" / "plan_library.json").write_text(json.dumps([entry]), encoding="utf-8")
    (bank / "index" / "examples_catalog.json").write_text(
        json.dumps([{"id": f"open:{name}/{path}", "title": "Q", "level": "community bank question"}]), encoding="utf-8")
    return bank


def test_their_questions_are_in_the_library_the_examples_and_a_plan_started_from_one(tmp_path, monkeypatch):
    from agents.examples_catalog import load_catalog
    from agents.plan_library import library_signature, load_library
    from agents.plan_origin import origin_from_entry, origin_xml_path
    from agents.similar_questions import where_from
    _community_bank(tmp_path, "calculus")
    _community_bank(tmp_path, "linear-algebra", "L/r")
    monkeypatch.setenv("COMMUNITY_BANK_DIRS", str(tmp_path))   # a folder holding several: each one read
    before = library_signature()

    library = load_library()
    entry = library["open:calculus/C/q"]
    assert entry.community == "calculus" and library["open:linear-algebra/L/r"].community == "linear-algebra"
    assert where_from(entry) == "the community bank Calculus (calculus/top/C/q.xml, licence not stated)"
    from agents.plan_search import where_text
    assert where_text(entry) == "the community bank Calculus, licence not stated"
    assert {"open:calculus/C/q", "open:linear-algebra/L/r"} <= set(load_catalog())

    # A plan started from it builds from its question, found in the bank's top/.
    origin = origin_from_entry(entry, "the plan")
    assert origin.community == "calculus"
    assert origin_xml_path(origin) == str(tmp_path / "calculus" / "top" / "C" / "q.xml")

    # A bank's index changing is a library changing (a long-running server reads it again).
    index = tmp_path / "calculus" / "index" / "plan_library.json"
    os.utime(index, (T0, T0))
    assert library_signature() != before


def test_the_open_bank_s_own_copy_wins_and_a_bank_s_folder_of_the_person_s_own_is_never_touched(tmp_path, monkeypatch):
    from agents.plan_library import load_library
    _community_bank(tmp_path / "community", "calculus")
    open_dir = tmp_path / "open"
    (open_dir / "index").mkdir(parents=True)
    (open_dir / "index" / "plan_library.json").write_text(json.dumps(
        [{"id": "open:calculus/C/q", "title": "The open bank's", "kind": "open", "source": "Topics/q.xml"}]),
        encoding="utf-8")
    monkeypatch.setenv("OPEN_BANK_DIR", str(open_dir))
    monkeypatch.setenv("COMMUNITY_BANK_DIRS", str(tmp_path / "community" / "calculus"))   # one bank named itself
    entry = load_library()["open:calculus/C/q"]
    assert entry.title == "The open bank's" and entry.community == ""
    assert community_banks.refresh() == {}, "the person's own folders: nothing copied or updated"
    assert [v["own"] for v in status()] == [True]
