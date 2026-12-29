"""
tools/follow_stack.py: what is new in STACK since we last looked. No network and not STACK's clone: a small git
repository made here stands for it.
"""

import json
import re
import subprocess

import pytest

from tools import follow_stack as follow


def _git(folder, *args):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
                   check=True, capture_output=True, creationflags=follow._NO_WINDOW)


def _write(root, files: dict):
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8", newline="\n")


_INPUT = "<?php class stack_x_input {\n    protected $extraoptions = [\n%s    ];\n}\n"
_OLD = {
    "version.php": "$plugin->version = 2026062900;\n",
    "stack/input/algebraic/algebraic.class.php": _INPUT % "        'simp' => false,\n",
    "questiontype.php": "    public function export_to_xml($q) {\n        $output .= \"<stackversion>{$x}\";\n    }\n",
    "doc/en/Authoring/Inputs.md": "old\n",
    "agents/changelog.json": json.dumps({"changes": [{"id": "a", "version": "2026062900"}, {"id": "b", "version": "dev"}]}),
}
_NEW = {
    "version.php": "$plugin->version = 2026111800;\n",
    "stack/input/numerical/numerical.class.php": _INPUT % "        'realnum' => false,\n",
    "questiontype.php": _OLD["questiontype.php"].replace("<stackversion>{$x}", "<stackversion>{$x}<metadata>{$y}"),
    "doc/en/Authoring/Inputs.md": "new\n", "doc/en/Authoring/Metadata.md": "m\n", "doc/en/Installation/index.md": "i\n",
    "doc/en/Topics/Units.md": "u\n",
}


@pytest.fixture
def clone(tmp_path):
    root = tmp_path / "stack"
    root.mkdir()
    _git(root, "init", "-q", "-b", "master")
    for files, tag in ((_OLD, "v4.9.0"), (_NEW, "v4.15.0")):
        _write(root, files)
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", tag)
        _git(root, "tag", tag)
    _git(root, "tag", "nightly")
    for branch in ("master", "dev"):
        _git(root, "update-ref", f"refs/remotes/origin/{branch}", "HEAD")
    return root


def test_the_newest_release_is_by_number_not_by_name(clone):
    assert follow.newest_release(clone) == "v4.15.0"
    assert follow.plugin_version(clone, "v4.15.0") == "2026111800"
    assert follow.text_at(clone, "v4.15.0", "no/such/file") == ""


def test_what_an_author_can_use_is_read_from_stacks_source(clone):
    paths = ["stack/input", "questiontype.php"]
    with follow.files_at(clone, "v4.9.0", paths) as root:
        old = follow.surface(root)
    with follow.files_at(clone, "v4.15.0", paths) as root:
        new = follow.surface(root)
    assert follow.surface_changes(old, new) == ["input type, new: numerical", "input option, new: realnum",
                                                "XML element, new: metadata"]
    assert follow.surface_changes(new, new) == []


def test_our_own_lists_are_compared_with_stacks():
    assert follow.unknown_to_us({"input type": {"algebraic", "freetext"}, "answer test": {"AlgEquiv"}}) == []
    assert follow.unknown_to_us({"input type": {"hologram"}, "answer test": set()}) == [
        "input type our code doesn't list: hologram"]


def test_the_change_log_tells_the_new_entries_and_the_ones_now_released():
    before = {"changes": [{"id": "a", "version": "1"}, {"id": "b", "version": "dev"}]}
    after = {"changes": [{"id": "a", "version": "1"}, {"id": "b", "version": "2"}, {"id": "c", "version": "dev"}]}
    assert [entry["id"] for entry in follow.changelog_news(before, after)] == ["b", "c"]
    line = follow.entry_line({"id": "c", "type": "bug", "version": "2", "description": "First thing. Second thing."})
    assert line == "[bug, 2] c: First thing"


def test_the_documentation_is_brought_to_master_and_ours_stays(clone, tmp_path):
    copy = tmp_path / "copy"
    _write(copy, {"Authoring/Inputs.md": "old\n", "CAS/Gone.md": "x\n", "Authoring/Answer_Tests/Cases/Diff.md": "ours\n"})
    changes = follow.sync_docs(clone, copy)
    assert changes == {"changed": ["Authoring/Inputs.md"], "removed": ["CAS/Gone.md"],
                       "added": ["Authoring/Answer_Tests/Units.md", "Authoring/Metadata.md"]}
    assert (copy / "Authoring/Inputs.md").read_text(encoding="utf-8") == "new\n"
    assert (copy / "Authoring/Answer_Tests/Cases/Diff.md").exists() and not (copy / "CAS/Gone.md").exists()
    assert not any(follow.sync_docs(clone, copy).values()), "a second run finds nothing"


def test_marking_it_reviewed_moves_only_its_part_of_the_pin(clone, tmp_path, monkeypatch):
    pin = tmp_path / "PIN.json"
    pin.write_text(json.dumps({"files": {"x": 1}, "reviewed": {"release": "v4.9.0"}}), encoding="utf-8")
    monkeypatch.setattr(follow, "PIN_PATH", pin)
    monkeypatch.setattr(follow, "CHANGELOG_COPY", tmp_path / "changelog.json")
    follow.mark_reviewed(clone)
    now = json.loads(pin.read_text(encoding="utf-8"))
    assert now["files"] == {"x": 1}
    assert (now["reviewed"]["release"], now["reviewed"]["version"]) == ("v4.15.0", "2026111800")
    assert follow.changelog_news(json.loads((tmp_path / "changelog.json").read_text(encoding="utf-8")),
                                 json.loads(_OLD["agents/changelog.json"])) == []


def test_the_pin_and_the_compose_file_in_the_repo_read():
    pin = follow.read_pin()
    assert re.fullmatch(r"v\d+\.\d+\.\d+", pin["reviewed"]["release"])
    assert re.fullmatch(r"[0-9a-f]{40}", pin["docs"]["commit"])
    assert re.fullmatch(r"\d{10}", follow.running_version(follow.COMPOSE.read_text(encoding="utf-8")))
    assert follow.running_version("services: {}") == ""


def test_every_release_the_pin_names_can_be_chosen_for_a_bank():
    from agents.bank_settings import STACK_RELEASES
    reviewed = follow.read_pin()["reviewed"]
    assert (reviewed["release"][1:], reviewed["version"]) in [tuple(row) for row in STACK_RELEASES]
