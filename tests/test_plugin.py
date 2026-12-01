"""
STACKER's Claude Code plugin (plugin/stacker/, made by tools/build_plugin.py, 2026-11-25): the files in the
repo are what the generator makes; every step the conductor hands out has its subagent, whose tools the
server has; the launcher finds STACKER in place, or by STACKER_HOME once copied. No model, no key.
"""

import json
import os
import shutil
import subprocess
import sys

from agents import conductor, mcp_server
from tools import build_plugin

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugin", "stacker")


def test_the_plugin_in_the_repo_is_what_the_generator_makes():
    assert build_plugin.differences() == [], "run python tools/build_plugin.py"


def test_every_step_has_its_subagent_and_every_subagent_tool_is_the_server_s():
    # The conductor's steps (build-question) and a sitting's calls (agents/client_models.py), each a subagent.
    from agents import client_models
    names = {f"stacker:{name}" for name, *_rest in build_plugin.SUBAGENTS + [build_plugin.HELPER]}
    assert set(conductor.SUBAGENTS.values()) | set(client_models.SUBAGENTS.values()) | {client_models.HELPER} == names
    served = {tool["name"] for tool in mcp_server.TOOLS}
    for _name, _agent, _what, tools, _also in build_plugin.SUBAGENTS + [build_plugin.HELPER]:
        assert set(tools) | set(build_plugin._CALL_TOOLS) <= served
    text = build_plugin.files()[os.path.join("plugin", "stacker", "agents", "author.md")]
    assert "tools: mcp__plugin_stacker_stacker__next_step, " in text and "model: sonnet" in text


def test_the_marketplace_offers_the_plugin_by_its_own_name():
    files = build_plugin.files()
    market = json.loads(files[os.path.join(".claude-plugin", "marketplace.json")])
    plugin = json.loads(files[os.path.join("plugin", "stacker", ".claude-plugin", "plugin.json")])
    assert market["plugins"][0]["name"] == plugin["name"] == "stacker"
    assert os.path.isdir(os.path.join(ROOT, market["plugins"][0]["source"]))


def _initialize(server, cwd, env):
    message = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
    return subprocess.run([sys.executable, server], cwd=cwd, input=message, capture_output=True, text=True,
                          env={**os.environ, **env}, timeout=120)


def test_a_clone_of_the_repo_is_offered_the_plugin():
    # The committed project settings name this repo as a marketplace and turn the plugin on, so whoever
    # opens a clone in Claude Code is offered it with no /plugin commands (log 2026-12-01).
    with open(os.path.join(ROOT, ".claude", "settings.json"), encoding="utf-8") as f:
        settings = json.load(f)
    with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
        market = json.load(f)
    source = settings["extraKnownMarketplaces"][market["name"]]["source"]
    assert source == {"source": "directory", "path": "."}
    assert settings["enabledPlugins"] == {f"{market['plugins'][0]['name']}@{market['name']}": True}


def test_the_launcher_finds_stacker_in_place_or_by_stacker_home(tmp_path):
    run = _initialize(os.path.join(PLUGIN, "server.py"), tmp_path, {"CLAUDE_PROJECT_DIR": str(tmp_path)})
    assert json.loads(run.stdout)["result"]["serverInfo"]["name"] == "stacker"

    # Installed from a git address, the plugin folder is copied alone (Claude Code's plugin docs).
    copy = tmp_path / "cache" / "stacker"
    shutil.copytree(PLUGIN, copy)
    run = _initialize(str(copy / "server.py"), tmp_path, {"STACKER_HOME": ""})
    assert run.returncode == 1 and "set STACKER_HOME" in run.stderr
    run = _initialize(str(copy / "server.py"), tmp_path, {"STACKER_HOME": ROOT})
    assert json.loads(run.stdout)["result"]["serverInfo"]["name"] == "stacker"


def test_the_students_have_only_a_student_s_tools():
    files = build_plugin.files()
    for name in ("breaker", "student"):
        text = files[os.path.join("plugin", "stacker", "agents", f"{name}.md")]
        tools = text.split("tools: ")[1].split("\n")[0].split(", ")
        # A student's tools, and a sitting's call tools (agents/cli_sitting.py), whose call ids can't be
        # guessed (agents/client_models.py): never a file, the question's XML, or a check of it.
        assert {tool.rsplit("__", 1)[1] for tool in tools} == {
            "next_step", "submit", "show_question", "check_answer", "submit_answers",
            "step", "use_tool", "reply", "wait"}


def test_every_skill_folder_is_a_skill_named_as_its_folder():
    found = build_plugin.skills()
    folders = {path.split(os.sep)[1] for path in found}
    assert {"build-question", "check-question"} <= folders
    for folder in folders:
        text = found[os.path.join("skills", folder, "SKILL.md")]
        head = text.split("---")[1]
        assert f"\nname: {folder}\n" in head and "\ndescription: " in head, folder


def test_a_new_skill_folder_reaches_the_plugin(tmp_path, monkeypatch):
    skills = tmp_path / "definitions" / "skills" / "my-skill"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("---\nname: my-skill\ndescription: x\n---\nDo it.\n", encoding="utf-8")
    (skills / "notes.md").write_text("More.\n", encoding="utf-8")
    monkeypatch.setattr(build_plugin, "ROOT", str(tmp_path))
    assert build_plugin.skills() == {os.path.join("skills", "my-skill", "SKILL.md"): "---\nname: my-skill\ndescription: x\n---\nDo it.\n",
                                     os.path.join("skills", "my-skill", "notes.md"): "More.\n"}


def test_a_skill_removed_from_definitions_is_a_difference(tmp_path, monkeypatch):
    for sub in ("definitions/skills/kept", "plugin/stacker/skills/kept", "plugin/stacker/skills/gone"):
        (tmp_path / sub).mkdir(parents=True)
    (tmp_path / "definitions/skills/kept/SKILL.md").write_text("k\n", encoding="utf-8")
    (tmp_path / "plugin/stacker/skills/kept/SKILL.md").write_text("k\n", encoding="utf-8")
    (tmp_path / "plugin/stacker/skills/gone/SKILL.md").write_text("g\n", encoding="utf-8")
    monkeypatch.setattr(build_plugin, "ROOT", str(tmp_path))
    monkeypatch.setattr(build_plugin, "SUBAGENTS", [])
    monkeypatch.setattr(build_plugin, "_model", lambda agent: ("sonnet", ""))
    assert build_plugin._left_over() == [os.path.join("plugin", "stacker", "skills", "gone", "SKILL.md")]
