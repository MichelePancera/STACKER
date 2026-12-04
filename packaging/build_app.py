"""
Build the desktop app's installer in one command (docs/desktop_plan.md,
step 6), for the system it runs on: Windows' installer on Windows, a .dmg on
a Mac (2026-12-01; all three are built, checked and released on GitHub's
machines by .github/workflows/installers.yml).
On Windows:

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

On a Mac the same steps make STACKER.app, which is then signed "ad hoc" (no
Apple account: macOS asks the person to allow it once) and put in a .dmg
beside a link to Applications. Signing rounds are Windows' only.

On Linux the same steps make linux-unpacked/ and an AppImage (STACKER-<version>-<arch>.AppImage),
not signed; git is the system's own, as on a Mac (2026-12-01, first built on Debian 13).
"""

import argparse
import json
import os
import platform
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
MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
MAC_ARCH = "arm64" if platform.machine() in ("arm64", "aarch64") else "x64"   # electron-builder's names
# Where electron-builder leaves the app folder (a Mac's is the .app itself).
UNPACKED = (os.path.join(OUTPUT, "mac-arm64" if MAC_ARCH == "arm64" else "mac", "STACKER.app") if MAC
            else os.path.join(OUTPUT, "linux-arm64-unpacked" if MAC_ARCH == "arm64" else "linux-unpacked") if LINUX
            else os.path.join(OUTPUT, "win-unpacked"))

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


def app_layout(folder: str, product: str, mac: bool, linux: bool = False) -> tuple:
    """(the program, the file holding Electron's fuses, the parts the shell and the server look for)."""
    if mac:
        # A Mac's fuses are in Electron's framework, not in the app's own small program.
        parts = ["Contents/Resources/app.asar", "Contents/Resources/server/stack-authoring-server",
                 "Contents/Resources/server/tools/gh/bin/gh"]
        return (os.path.join(folder, "Contents", "MacOS", product),
                os.path.join(folder, "Contents", "Frameworks", "Electron Framework.framework", "Electron Framework"),
                parts)
    if linux:
        # git is the system's own on Linux; the program's name is desktop/package.json's linux.executableName.
        exe = os.path.join(folder, product.lower())
        return exe, exe, ["resources/app.asar", "resources/server/stack-authoring-server",
                          "resources/server/tools/gh/bin/gh"]
    exe = os.path.join(folder, f"{product}.exe")
    return exe, exe, ["resources/app.asar", "resources/server/stack-authoring-server.exe",
                      "resources/server/tools/git/cmd/git.exe", "resources/server/tools/gh/bin/gh.exe"]


def app_problems(folder: str, mac: bool = MAC, linux: bool = LINUX) -> list:
    """What is wrong with a built app folder (win-unpacked, a signed copy of it, or a .app); empty when nothing is."""
    with open(os.path.join(DESKTOP, "package.json"), encoding="utf-8") as handle:
        product = json.load(handle)["build"]["productName"]
    exe, fused, parts = app_layout(folder, product, mac, linux)
    if not os.path.isfile(exe):
        return [f"{exe} is missing"]
    problems = []
    if not os.path.isfile(fused):
        return [f"{fused} is missing"]
    with open(fused, "rb") as handle:
        try:
            fuses = read_fuses(handle.read())
            problems += [f"the {name} fuse is on" for name in FUSES_OFF if fuses.get(name, True)]
        except ValueError as problem:
            problems.append(f"{exe}: {problem}")
    # Where desktop/src/server.js and the server look for them.
    for part in parts:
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


def _installer_name(mac: bool = MAC, arch: str = MAC_ARCH, linux: bool = LINUX) -> str:
    with open(os.path.join(DESKTOP, "package.json"), encoding="utf-8") as handle:
        package = json.load(handle)
    if linux and not mac:
        return (package["build"]["linux"]["artifactName"].replace("${version}", package["version"])
                .replace("${arch}", "arm64" if arch == "arm64" else "x86_64").replace("${ext}", "AppImage"))
    if mac:
        chip = "Apple-silicon" if arch == "arm64" else "Intel"
        return f"{package['build']['productName']}-{package['version']}-Mac-{chip}.dmg"
    return package["build"]["nsis"]["artifactName"].replace("${version}", package["version"])


def _make_dmg(app: str, target: str) -> None:
    """Signs the app ad hoc, checks the signature, and makes the .dmg: the app beside a link to Applications."""
    # After electron-builder changed Electron's files (fuses, the server added), its own signature no longer
    # holds, and an Apple Silicon Mac runs no code without a valid one.
    _run(["codesign", "--force", "--deep", "--sign", "-", app], ROOT)
    _run(["codesign", "--verify", "--deep", "--strict", "--verbose=2", app], ROOT)
    stage = os.path.join(OUTPUT, "dmg")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    _run(["ditto", app, os.path.join(stage, os.path.basename(app))], ROOT)   # keeps links and the signature
    os.symlink("/Applications", os.path.join(stage, "Applications"))
    _run(["hdiutil", "create", "-volname", "STACKER", "-srcfolder", stage, "-ov", "-format", "UDZO", target], ROOT)
    shutil.rmtree(stage, ignore_errors=True)


def _size_mb(path: str) -> float:
    if os.path.isfile(path):
        return os.path.getsize(path) / 1_000_000
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(path) for f in files) / 1_000_000


def _electron_builder(*args: str) -> None:
    if not os.path.isdir(os.path.join(DESKTOP, "node_modules", "electron-builder")):
        _run(_npm("ci"), DESKTOP)
    # Never sign here, whatever certificates this computer holds: signing is the colleague's.
    os.environ["CSC_IDENTITY_AUTO_DISCOVERY"] = "false"
    system = (["--mac", f"--{MAC_ARCH}"] if MAC else ["--linux", f"--{MAC_ARCH}"] if LINUX
              else ["--win", "--x64"])
    _run(_npm("exec", "--", "electron-builder", *system, *args), DESKTOP)


def build_everything(stop_at_folder: bool, allow_uncommitted: bool = False) -> None:
    # Before anything slow: a folder with uncommitted files would ship them (build_server.not_committed).
    sys.path.insert(0, HERE)
    from build_server import not_committed
    unclean = not_committed()
    if unclean and not allow_uncommitted:
        raise SystemExit(f"{len(unclean)} files the app would carry aren't committed (first: {', '.join(unclean[:5])}). "
                         "Build from a clean checkout, or pass --allow-uncommitted for a build that stays here.")
    tools = os.path.join(BUILD, "tools")
    from fetch_tools import tools_here
    if not all(os.path.isdir(os.path.join(tools, name)) for name in tools_here()):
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
    if (MAC or LINUX) and (options.for_signing or options.from_signed):
        raise SystemExit("The signing rounds are Windows' only: on a Mac or Linux, run without them.")

    if MAC:
        build_everything(stop_at_folder=True, allow_uncommitted=options.allow_uncommitted)
        problems = app_problems(UNPACKED)
        if problems:
            raise SystemExit("The app failed its checks:\n  " + "\n  ".join(problems))
        installer = os.path.join(OUTPUT, _installer_name())
        _make_dmg(UNPACKED, installer)
        print(f"\nThe installer: {installer} ({_size_mb(installer):.0f} MB), signed ad hoc only.")
        return 0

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
