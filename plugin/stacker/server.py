"""
Starts STACKER's MCP server for the Claude Code plugin (made by tools/build_plugin.py; never edit by hand).
STACKER is found at STACKER_HOME, else in the repo this plugin sits in (a marketplace added from a local
folder loads the plugin in place there).
"""
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
home = next((folder for folder in (os.environ.get("STACKER_HOME", ""), os.path.dirname(os.path.dirname(here)))
             if folder and os.path.isfile(os.path.join(folder, "agents", "mcp_server.py"))), None)
if home is None:
    sys.stderr.write("STACKER isn't found: set STACKER_HOME to the folder you cloned STACKER into.\n")
    sys.exit(1)
# STACKER's code first, and not this folder, whose agents/ holds the subagents' files.
sys.path[0] = home
# A path the person's model gives is their project's: Claude Code starts the server there.
project = os.environ.get("CLAUDE_PROJECT_DIR", "")
if os.path.isdir(project):
    os.chdir(project)
from agents.mcp_server import main  # noqa: E402

sys.exit(main())
