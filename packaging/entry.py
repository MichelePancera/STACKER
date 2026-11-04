"""
The desktop app's one Python program (docs/desktop_plan.md, step 4). PyInstaller
builds it into stack-authoring-server.exe (packaging/build_server.py); the
Electron shell starts it.

    stack-authoring-server.exe [desktop options]          the server in desktop mode (webapp/server/desktop.py)
    stack-authoring-server.exe check-import-safe FILE...  the bank's pre-commit check (bank_tools/check_import_safe.py)

WHY ONE PROGRAM WITH TWO JOBS: inside the app there is no Python, so the
pre-commit hook a bank clone gets (agents/bank_hooks.py) can't run the
checker script the way a developer's hook does. It runs this program
instead, and the checker comes bundled in it.
"""

import os
import sys

CHECK_IMPORT_SAFE = "check-import-safe"

# bank_tools/ is a folder of scripts, not a package: the checker is imported
# from it by name (PyInstaller is pointed at the same folder with --paths).
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bank_tools"))


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == [CHECK_IMPORT_SAFE]:
        import check_import_safe

        return check_import_safe.main(argv[1:])
    from webapp.server import desktop

    desktop.main(argv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
