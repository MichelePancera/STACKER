"""
The desktop app's installer settings and the checks its build runs
(docs/desktop_plan.md, step 6): desktop/package.json's "build" section and
packaging/build_app.py. No build here: the settings are read as data, and the
fuse reader is tried on stand-in programs (and on the development Electron,
when it is installed). The real build is checked by build_app.py itself.
"""

import json
import os
import struct
import sys

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "packaging"))
import build_app  # noqa: E402
import build_server  # noqa: E402

PACKAGE_FILE = os.path.join(PROJECT_ROOT, "desktop/package.json")
ICON_FILE = os.path.join(PROJECT_ROOT, "desktop/installer/icon.ico")
SHELL_SERVER_FILE = os.path.join(PROJECT_ROOT, "desktop/src/server.js")
SHELL_MAIN_FILE = os.path.join(PROJECT_ROOT, "desktop/src/main.js")
DEV_ELECTRON = os.path.join(PROJECT_ROOT, "desktop", "node_modules", "electron", "dist", "electron.exe")


@pytest.fixture(scope="module")
def build():
    with open(PACKAGE_FILE, encoding="utf-8") as handle:
        return json.load(handle)["build"]


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def test_the_fuses_that_run_other_code_are_off(build):
    """RunAsNode, NODE_OPTIONS and --inspect: each would let whoever starts the exe run their own code in it."""
    names = {"RunAsNode": "runAsNode", "EnableNodeOptionsEnvironmentVariable": "enableNodeOptionsEnvironmentVariable",
             "EnableNodeCliInspectArguments": "enableNodeCliInspectArguments"}
    assert sorted(names) == sorted(build_app.FUSES_OFF)
    for name in build_app.FUSES_OFF:
        assert build["electronFuses"][names[name]] is False, name


def test_the_server_folder_goes_where_the_shell_starts_it(build):
    """extraResources puts build_server.py's folder in resources\\server, where server.js looks for its exe."""
    (resource,) = build["extraResources"]
    assert resource["to"] == "server"
    source = os.path.normpath(os.path.join(PROJECT_ROOT, "desktop", resource["from"]))
    assert source == os.path.normpath(os.path.join(build_server.BUILD, "dist", build_server.NAME))
    assert source == os.path.normpath(build_app.SERVER_FOLDER)
    server_js = _read(SHELL_SERVER_FILE)
    assert 'path.join(resourcesPath, "server")' in server_js
    assert f'const SERVER_NAME = "{build_server.NAME}";' in server_js


def test_installed_per_user_and_the_persons_folder_survives_uninstall(build):
    """
    Michele's answer 4: in %LOCALAPPDATA%\\Programs, no administrator. And
    deleteAppDataOnUninstall would remove %APPDATA%\\<productName>, which was
    the person's folder (settings.env, the banks list, the logs). Since the app
    became STACKER (2026-11-05) the folder keeps its old name while the
    productName doesn't, so the shell and the server must still agree on it.
    """
    from webapp.server import desktop

    nsis = build["nsis"]
    assert nsis["perMachine"] is False
    assert nsis["deleteAppDataOnUninstall"] is False
    assert desktop.APP_FOLDER_NAME == "STACK Authoring"   # what installed copies already use
    assert f'const APP_FOLDER_NAME = "{desktop.APP_FOLDER_NAME}";' in _read(SHELL_MAIN_FILE)


def test_the_installer_asks_for_a_folder_but_never_for_administrator_rights(build):
    """
    Issue #3: the assisted installer, with the install folder to choose. Its
    "for me / for everyone" page is skipped (installer.nsh forces "for me"),
    and it never asks to run as administrator. The finish page offers to
    start the app; the shortcuts are still always made.
    """
    nsis = build["nsis"]
    assert nsis["oneClick"] is False
    assert nsis["allowToChangeInstallationDirectory"] is True
    assert nsis["allowElevation"] is False
    assert nsis["runAfterFinish"] is True
    assert nsis["createDesktopShortcut"] is True and nsis["createStartMenuShortcut"] is True
    script = _read(os.path.join(PROJECT_ROOT, "desktop", nsis["include"]))
    assert "!macro customInstallMode" in script
    assert 'StrCpy $isForceCurrentInstall "1"' in script


def test_only_the_shells_own_files_go_in(build):
    """The shell's src and package.json: not its tests, not the icon's source, not a developer's leftovers."""
    assert build["files"] == ["src/**/*", "package.json"]


def test_the_icon_holds_every_size_windows_asks_for(build):
    """packaging/make_icon.py's .ico: a valid icon directory with the sizes up to 256."""
    assert build["win"]["icon"] == "installer/icon.ico"
    with open(ICON_FILE, "rb") as handle:
        data = handle.read()
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind) == (0, 1)
    sizes = []
    for i in range(count):
        width, _, _, _, _, _, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        assert offset + length <= len(data)
        sizes.append(width or 256)
    assert {16, 32, 48, 256} <= set(sizes)


def test_the_mac_installer_is_named_for_its_chip_and_carries_git_and_gh(build):
    """2026-12-01: a .dmg for each of Apple's chips; git too since 2026-12-31, as a new Mac has none."""
    import fetch_tools

    assert build["mac"]["identity"] is None   # no Apple account: signed ad hoc by build_app.py itself
    assert os.path.isfile(os.path.join(PROJECT_ROOT, "desktop", build["mac"]["icon"]))
    version = json.loads(_read(PACKAGE_FILE))["version"]
    assert build_app._installer_name(mac=True, arch="arm64") == f"STACKER-{version}-Mac-Apple-silicon.dmg"
    assert build_app._installer_name(mac=True, arch="x64") == f"STACKER-{version}-Mac-Intel.dmg"
    assert build_app._installer_name(mac=False, linux=False) == f"STACKER-Setup-{version}.exe"
    assert list(fetch_tools.tools_here("darwin", "arm64")) == ["git", "gh"]
    assert list(fetch_tools.tools_here("darwin", "x86_64")) == ["gh"]
    assert "macOS_amd64" in fetch_tools.tools_here("darwin", "x86_64")["gh"]["url"]
    assert list(fetch_tools.tools_here("win32")) == ["git", "gh"]


def test_linux_gets_an_appimage_and_carries_gh_only(tmp_path, build):
    """2026-12-01: on Linux, as on a Mac, git is the system's own and gh is carried; the app is an AppImage."""
    import tarfile
    import fetch_tools

    version = json.loads(_read(PACKAGE_FILE))["version"]
    assert build_app._installer_name(mac=False, arch="x64", linux=True) == f"STACKER-{version}-x86_64.AppImage"
    assert build_app._installer_name(mac=False, arch="arm64", linux=True) == f"STACKER-{version}-arm64.AppImage"
    assert list(fetch_tools.tools_here("linux", "x86_64")) == ["gh"]
    assert fetch_tools.tools_here("linux", "aarch64")["gh"]["url"].endswith("linux_arm64.tar.gz")
    exe, fused, parts = build_app.app_layout(str(tmp_path), build["productName"], mac=False, linux=True)
    assert exe == fused == os.path.join(str(tmp_path), build["linux"]["executableName"])
    assert "resources/server/stack-authoring-server" in parts and not any("git" in p or p.endswith(".exe") for p in parts)

    # gh's Linux release is a .tar.gz with a wrapping folder: unpacked like a Mac's zip
    source = tmp_path / "src" / "gh_1_linux_amd64" / "bin"
    source.mkdir(parents=True)
    (source / "gh").write_text("x")
    archive = tmp_path / "gh.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        tf.add(source.parent, arcname="gh_1_linux_amd64")
    fetch_tools._unpack(str(archive), str(tmp_path / "out"))
    assert os.listdir(tmp_path / "out") == ["bin"]
    assert os.access(tmp_path / "out" / "bin" / "gh", os.X_OK)


def test_a_mac_apps_parts_are_looked_for_where_a_mac_keeps_them(tmp_path):
    exe, fused, parts = build_app.app_layout(str(tmp_path), "STACKER", mac=True)
    assert exe.endswith(os.path.join("Contents", "MacOS", "STACKER"))
    assert fused.endswith(os.path.join("Electron Framework.framework", "Electron Framework"))
    assert "Contents/Resources/server/stack-authoring-server" in parts and not any(p.endswith(".exe") for p in parts)
    assert build_app.app_problems(str(tmp_path), mac=True, linux=False) == [f"{exe} is missing"]


def test_gh_from_a_mac_release_loses_its_wrapping_folder_and_can_be_run(tmp_path):
    import zipfile
    import fetch_tools

    archive = tmp_path / "gh.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("gh_1_macOS_arm64/bin/gh", "x")
        zf.writestr("gh_1_macOS_arm64/LICENSE", "y")
    fetch_tools._unpack(str(archive), str(tmp_path / "out"))
    assert sorted(os.listdir(tmp_path / "out")) == ["LICENSE", "bin"]
    assert os.access(tmp_path / "out" / "bin" / "gh", os.X_OK)


def _fake_electron(wire: bytes) -> bytes:
    return b"MZ" + b"\0" * 100 + build_app.FUSE_SENTINEL + bytes([1, len(wire)]) + wire + b"\0" * 50


def test_the_fuse_reader():
    fuses = build_app.read_fuses(_fake_electron(b"01011r10"))
    assert fuses["RunAsNode"] is False
    assert fuses["EnableCookieEncryption"] is True
    assert fuses["EnableNodeCliInspectArguments"] is True
    assert fuses["OnlyLoadAppFromAsar"] is False      # "r", removed: Electron no longer reads it
    with pytest.raises(ValueError):
        build_app.read_fuses(b"MZ not an Electron program")
    with pytest.raises(ValueError):
        build_app.read_fuses(build_app.FUSE_SENTINEL + bytes([2, 1]) + b"1")


@pytest.mark.skipif(not os.path.isfile(DEV_ELECTRON), reason="Electron isn't installed: run `npm install` in desktop/")
def test_the_development_electron_still_has_them_on():
    """Electron as downloaded: the reader finds the fuses in a real exe, and they are on until a build turns them off."""
    with open(DEV_ELECTRON, "rb") as handle:
        fuses = build_app.read_fuses(handle.read())
    assert all(fuses[name] for name in build_app.FUSES_OFF)


def test_an_app_folder_is_checked_for_its_fuses_and_its_parts(tmp_path, build):
    folder = tmp_path / "win-unpacked"
    exe = folder / f"{build['productName']}.exe"
    for part in ["resources/app.asar", "resources/server/stack-authoring-server.exe",
                 "resources/server/tools/git/cmd/git.exe", "resources/server/tools/gh/bin/gh.exe"]:
        (folder / part).parent.mkdir(parents=True, exist_ok=True)
        (folder / part).write_bytes(b"x")
    exe.write_bytes(_fake_electron(b"01001111"))
    assert build_app.app_problems(str(folder), mac=False, linux=False) == []

    exe.write_bytes(_fake_electron(b"11011111"))        # as Electron ships: RunAsNode and --inspect on
    assert build_app.app_problems(str(folder), mac=False, linux=False) == ["the RunAsNode fuse is on", "the EnableNodeCliInspectArguments fuse is on"]

    exe.write_bytes(_fake_electron(b"01001111"))
    (folder / "resources/server/tools/gh/bin/gh.exe").unlink()
    assert build_app.app_problems(str(folder), mac=False, linux=False) == ["resources/server/tools/gh/bin/gh.exe is missing"]

    exe.unlink()
    assert build_app.app_problems(str(folder), mac=False, linux=False) == [f"{exe} is missing"]


def test_a_macs_git_is_only_git(tmp_path):
    """GitHub Desktop's git comes with a sign-in program and git-lfs, 130 MB of its 157 (2026-12-31)."""
    import fetch_tools
    core = tmp_path / "libexec" / "git-core"
    (core / "it").mkdir(parents=True)
    for name in ("git", "git-remote-http", "git-submodule", "git-lfs", "git-credential-manager.dll", "System.Text.Json.dll"):
        (core / name).write_text("x")
    fetch_tools._only_git(str(tmp_path))
    assert sorted(os.listdir(core)) == ["git", "git-remote-http", "git-submodule"]
    fetch_tools._only_git(str(tmp_path / "it"))   # Windows' MinGit and gh have no such folder
