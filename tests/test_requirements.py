"""
Everything the app imports is in requirements.txt, so an installer built on a clean computer starts.

WHY (2026-12-31). A module imported lxml, which was on our computers by chance and in no list: every test passed here, and an
app installed from that day's code would not have opened on anybody's.
"""
import ast
import os
import re
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_IMPORTED_AS = {"dotenv": "python-dotenv", "starlette": "fastapi", "pydantic": "fastapi", "anyio": "fastapi", "PIL": "pillow"}   # Starlette, pydantic and anyio come with FastAPI


def test_every_package_the_app_imports_is_in_requirements():
    with open(os.path.join(PROJECT_ROOT, "requirements.txt"), encoding="utf-8") as f:
        listed = {re.split(r"[<>=\\[ ]", line.strip())[0].lower() for line in f if line.strip() and not line.startswith("#")}
    ours = {name.removesuffix(".py") for folder in (".", "bank_tools") for name in os.listdir(os.path.join(PROJECT_ROOT, folder))}
    missing = set()
    for folder in ("agents", os.path.join("webapp", "server"), "bank_tools"):
        for name in os.listdir(os.path.join(PROJECT_ROOT, folder)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(PROJECT_ROOT, folder, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
                for package in (n.split(".")[0] for n in names):
                    if package and package not in sys.stdlib_module_names and package not in ours and _IMPORTED_AS.get(package, package).lower() not in listed:
                        missing.add(f"{folder}/{name}: {package}")
    assert sorted(missing) == []
