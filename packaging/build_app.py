"""
Build the desktop app's Windows installer in one command (docs/desktop_plan.md,
step 6):

    python packaging/build_app.py                      # everything -> an unsigned installer
    python packaging/build_app.py --for-signing        # everything, stopping at the app folder
    python packaging/build_app.py --from-signed DIR    # the installer, from a folder already signed

In order: git and gh (fetch_tools.py, only when missing), the pages
(webapp/web), the help (tools/build_docs.py), the server folder (build_server.py), the server's own checks
(check_build.py), then electron-builder (desktop/package.json, "build"),
which puts the server folder in resources\\server, turns Electron's fuses off
and makes the per-user installer. Every result goes in packaging/build/app/:
the app folder win-unpacked\\ and STACKER-Setup-<version>.exe.

Signing is a colleague's job, in two rounds (docs/desktop_signing.md):
--for-signing gives the folder whose two programs they sign; --from-signed
makes the installer from that folder without changing a byte of it (no new
fuses, no new icon); then they sign the installer.

After building, the app folder is checked: the fuses are off, the server,
git and gh are where the shell looks for them. A failed check stops with a
message and a non-zero exit.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DESKTOP = os.path.join(ROOT, "desktop")
PAGES = os.path.join(ROOT, "webapp", "web")
BUILD = os.path.join(HERE, "build")
SERVER_FOLDER = os.path.join(BUILD, "dist", "stack-authoring-server")
OUTPUT = os.path.join(BUILD, "app")
UNPACKED = os.path.join(OUTPUT, "win-unpacked")

# Electron's fuses: switches inside its exe that only a build can change
# (https://www.electronjs.org/docs/latest/tutorial/fuses). The sentinel marks
# where they start; each is one byte, "0" off and "1" on, in this order.
FUSE_SENTINEL = b"dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX"
FUSE_NAMES = [
    "RunAsNode", "EnableCookieEncryption", "EnableNodeOptionsEnvironmentVariable",
    "EnableNodeCliInspectArguments", "EnableEmbeddedAsarIntegrityValidation",
    "OnlyLoadAppFromAsar", "LoadBrowserProcessSpecificV8Snapshot", "GrantFileProtocolExtraPrivileges",
]
# The ones that must be off in the app (desktop/package.json's electronFuses):
# each lets whoever starts the exe run their own code inside it, through an
# environment variable (VS Code's terminals set ELECTRON_RUN_AS_NODE) or a switch.
FUSES_OFF = ["RunAsNode", "EnableNodeOptionsEnvironmentVariable", "EnableNodeCliInspectArguments"]


def read_fuses(exe_bytes: bytes) -> dict:
    """The fuses of an Electron exe, {name: True/False}; raises ValueError when there are none to read."""
    at = exe_bytes.find(FUSE_SENTINEL)
    if at < 0:
        raise ValueError("no fuses found: is this an Electron program?")
    version, length = exe_bytes[at + len(FUSE_SENTINEL)], exe_bytes[at + len(FUSE_SENTINEL) + 1]
    if version != 1:
        raise ValueError(f"fuses in an unknown layout (version {version})")
    wire = exe_bytes[at + len(FUSE_SENTINEL) + 2: at + len(FUSE_SENTINEL) + 2 + length]
    # "r" (removed) counts as off: Electron no longer reads that fuse at all.
    return {name: wire[i:i + 1] == b"1" for i, name in enumerate(FUSE_NAMES) if i < len(wire)}


def app_problems(folder: str) -> list:
    """What is wrong with a built app folder (win-unpacked or a signed copy of it); empty when nothing is."""
    with open(os.path.join(DESKTOP, "package.json"), encoding="utf-8") as handle:
        product = json.load(handle)["build"]["productName"]
    exe = os.path.join(folder, f"{product}.exe")
    if not os.path.isfile(exe):
        return [f"{exe} is missing"]
    problems = []
    with open(exe, "rb") as handle:
        try:
            fuses = read_fuses(handle.read())
            problems += [f"the {name} fuse is on" for name in FUSES_OFF if fuses.get(name, True)]
        except ValueError as problem:
            problems.append(f"{exe}: {problem}")
    # Where desktop/src/server.js and the server look for them.
    for part in ["resources/app.asar", "resources/server/stack-authoring-server.exe",
                 "resources/server/tools/git/cmd/git.exe", "resources/server/tools/gh/bin/gh.exe"]:
        if not os.path.isfile(os.path.join(folder, part)):
            problems.append(f"{part} is missing")
    return problems


def _run(args: list, cwd: str) -> None:
    """Runs one build step, showing its output; a failure stops the build."""
    print(f"\n> {' '.join(os.path.basename(a) if i == 0 else a for i, a in enumerate(args))}  (in {os.path.relpath(cwd, ROOT) or '.'})", flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def _npm(*args: str) -> list:
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("npm isn't on PATH: install Node.js first (README, the desktop app).")
    return [npm, *args]


def _installer_name() -> str:
    with open(os.path.join(DESKTOP, "package.json"), encoding="utf-8") as handle:
        package = json.load(handle)
    return package["build"]["nsis"]["artifactName"].replace("${version}", package["version"])


def _size_mb(path: str) -> float:
    if os.path.isfile(path):
        return os.path.getsize(path) / 1_000_000
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(path) for f in files) / 1_000_000


def _electron_builder(*args: str) -> None:
    if not os.path.isdir(os.path.join(DESKTOP, "node_modules", "electron-builder")):
        _run(_npm("ci"), DESKTOP)
    # Never sign here, whatever certificates this computer holds: signing is the colleague's.
    os.environ["CSC_IDENTITY_AUTO_DISCOVERY"] = "false"
    _run(_npm("exec", "--", "electron-builder", "--win", "--x64", *args), DESKTOP)


def build_everything(stop_at_folder: bool, allow_uncommitted: bool = False) -> None:
    # Before anything slow: a folder with uncommitted files would ship them (build_server.not_committed).
    sys.path.insert(0, HERE)
    from build_server import not_committed
    unclean = not_committed()
    if unclean and not allow_uncommitted:
        raise SystemExit(f"{len(unclean)} files the app would carry aren't committed (first: {', '.join(unclean[:5])}). "
                         "Build from a clean checkout, or pass --allow-uncommitted for a build that stays here.")
    tools = os.path.join(BUILD, "tools")
    if not (os.path.isdir(os.path.join(tools, "git")) and os.path.isdir(os.path.join(tools, "gh"))):
        _run([sys.executable, os.path.join(HERE, "fetch_tools.py")], ROOT)
    if not os.path.isdir(os.path.join(PAGES, "node_modules")):
        _run(_npm("ci"), PAGES)
    _run(_npm("run", "build"), PAGES)
    _run([sys.executable, os.path.join(ROOT, "tools", "build_docs.py")], ROOT)  # the help, documentation/site
    _run([sys.executable, os.path.join(HERE, "build_server.py")] + (["--allow-uncommitted"] if allow_uncommitted else []), ROOT)
    _run([sys.executable, os.path.join(HERE, "check_build.py"), "--app", SERVER_FOLDER], ROOT)
    # A folder left from an earlier build would mix old files into the new one.
    shutil.rmtree(UNPACKED, ignore_errors=True)
    _electron_builder("--dir" if stop_at_folder else "--publish=never")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--for-signing", action="store_true", help="stop at the app folder, for its programs to be signed")
    group.add_argument("--from-signed", metavar="DIR", help="make the installer from this app folder, already signed")
    parser.add_argument("--allow-uncommitted", action="store_true",
                        help="build even with uncommitted or ignored files in what the app carries (a build that stays here)")
    options = parser.parse_args()

    if options.from_signed:
        folder = os.path.abspath(options.from_signed)
        problems = app_problems(folder)
        if problems:
            raise SystemExit("The signed folder isn't a complete app:\n  " + "\n  ".join(problems))
        _electron_builder("--prepackaged", folder, "--publish=never")
    else:
        build_everything(stop_at_folder=options.for_signing, allow_uncommitted=options.allow_uncommitted)
        problems = app_problems(UNPACKED)
        if problems:
            raise SystemExit("The app folder failed its checks:\n  " + "\n  ".join(problems))
        print(f"\nThe app folder: {UNPACKED} ({_size_mb(UNPACKED):.0f} MB); fuses off: {', '.join(FUSES_OFF)}.")
        if options.for_signing:
            print("Next: the two programs in it are signed (docs/desktop_signing.md), then\n"
                  "    python packaging/build_app.py --from-signed <the signed folder>")
            return 0

    installer = os.path.join(OUTPUT, _installer_name())
    if not os.path.isfile(installer):
        raise SystemExit(f"No installer at {installer}.")
    print(f"\nThe installer: {installer} ({_size_mb(installer):.0f} MB), not signed"
          f"{' (the programs inside are as signed)' if options.from_signed else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
