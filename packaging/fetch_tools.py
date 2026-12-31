"""
Download the git and gh the desktop app carries (docs/desktop_plan.md, step 4),
check each against its pinned SHA-256, and unpack them where
build_server.py picks them up:

    python packaging/fetch_tools.py        ->  packaging/build/tools/git, packaging/build/tools/gh

MinGit is Git for Windows' own small git for applications; gh is GitHub's
command-line tool, which agents/question_bank.py calls for branches, pull
requests and sign-in. Each version is pinned with the SHA-256 GitHub
publishes for that release file (read on 2026-10-08), so a changed or
tampered download stops the build instead of going into the app. To move to
a newer release, change the version, the address and the digest together.
"""

import hashlib
import os
import platform
import shutil
import sys
import tarfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")

TOOLS = {
    "git": {
        "url": "https://github.com/git-for-windows/git/releases/download/v2.56.0.windows.2/MinGit-2.56.0.2-64-bit.zip",
        "sha256": "da35e72aa21c005a5a0d298cfbae110bc1609a815730ea0dde84b01a1b3cd3be",
    },
    "gh": {
        "url": "https://github.com/cli/cli/releases/download/v2.102.0/gh_2.102.0_windows_amd64.zip",
        "sha256": "ae64e556ecc240b200f7eba60d550e4bb60d78e860e69dd88c449405b86067f4",
    },
}


# A new Mac has no git: only a stand-in that asks to install Apple's command line tools, a download of a gigabyte or more
# before the first bank. So an Apple-chip app carries one too (2026-12-31): the git GitHub Desktop is made with
# (desktop/dugite-native), without its sign-in program and git-lfs (`_only_git`: 157 MB become under 20). It is used only on a
# Mac without its own (webapp/server/desktop.py). An Intel Mac's app carries gh alone. gh's digests are the ones its
# release publishes (gh_2.102.0_checksums.txt, read 2026-12-01); git's was read from GitHub on 2026-12-31.
MAC_TOOLS = {
    "arm64": {"git": {
        "url": "https://github.com/desktop/dugite-native/releases/download/v2.56.1-1/dugite-native-v2.56.1-43cd244-macOS-arm64.tar.gz",
        "sha256": "50d3cc0c2370304a137f52083912607b458fd05b2e1fed323379a8d264b5582a",
    }, "gh": {
        "url": "https://github.com/cli/cli/releases/download/v2.102.0/gh_2.102.0_macOS_arm64.zip",
        "sha256": "da922c20d1792e5b2cbf375593d7a658acf034c12c84e007e71c76ef959c337e",
    }},
    "x86_64": {"gh": {
        "url": "https://github.com/cli/cli/releases/download/v2.102.0/gh_2.102.0_macOS_amd64.zip",
        "sha256": "b245f24eb2bf5f75b426b4c26da3651a107f8d5b6f4fddfbfccc5679041378b3",
    }},
}


# On Linux, as on a Mac, only gh is carried: git is the system's own (every distribution packages it). Same
# checksums file, read 2026-12-01.
LINUX_TOOLS = {
    "aarch64": {"gh": {
        "url": "https://github.com/cli/cli/releases/download/v2.102.0/gh_2.102.0_linux_arm64.tar.gz",
        "sha256": "7862c86c72f43df3a2d93ddde6f473285b4e2af61b494849846827e513ef6484",
    }},
    "x86_64": {"gh": {
        "url": "https://github.com/cli/cli/releases/download/v2.102.0/gh_2.102.0_linux_amd64.tar.gz",
        "sha256": "bb766f710eef8ede859c18578c72c327597cd4c8a85b06001b1f3843c6019386",
    }},
}


def tools_here(system: str = sys.platform, machine: str = "") -> dict:
    """What a build on this computer carries: {name: {url, sha256}}."""
    if system == "darwin":
        return MAC_TOOLS[machine or platform.machine()]
    if system.startswith("linux"):
        return LINUX_TOOLS[machine or platform.machine()]
    return TOOLS


# What git-core holds that no command of the app's calls: GitHub Desktop's sign-in and git-lfs, mail, CVS and servers.
_NOT_NEEDED = ("git-lfs", "git-credential-manager", "git-imap-send", "git-http-push", "git-http-backend", "git-daemon", "git-shell",
               "git-cvs", "git-archimport", "git-send-email", "git-instaweb")


def _only_git(target: str) -> None:
    """Take out of a dugite git what isn't git. The links to git itself go too, but those another git, or git-remote-http, starts by name."""
    core = os.path.join(target, "libexec", "git-core")
    if not os.path.isdir(core):
        return
    for name in os.listdir(core):
        path = os.path.join(core, name)
        if os.path.islink(path):
            keep = name.startswith(("git-remote-", "git-upload-", "git-receive-"))
        else:
            keep = name.startswith("git") and not name.startswith(_NOT_NEEDED)
        if keep:
            continue
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)


def _unpack(archive: str, target: str) -> None:
    """Unpack, with the folder the release wraps everything in (gh on a Mac or Linux) taken off, and its programs runnable."""
    if archive.endswith(".tar.gz"):   # gh on Linux, git on a Mac
        with tarfile.open(archive) as tf:
            tf.extractall(target, filter="data")
    else:
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(target)
    inside = os.listdir(target)
    if len(inside) == 1 and os.path.isdir(os.path.join(target, inside[0], "bin")):
        wrapper = os.path.join(target, inside[0])
        for name in os.listdir(wrapper):
            shutil.move(os.path.join(wrapper, name), os.path.join(target, name))
        os.rmdir(wrapper)
    programs = os.path.join(target, "bin")
    if os.path.isdir(programs):   # zipfile forgets that a file could be run
        for name in os.listdir(programs):
            os.chmod(os.path.join(programs, name), 0o755)
    _only_git(target)


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(name: str) -> str:
    """Download one tool (or reuse a download that still matches its digest), check it, unpack it; answer its folder."""
    spec = tools_here()[name]
    downloads = os.path.join(BUILD, "downloads")
    os.makedirs(downloads, exist_ok=True)
    archive = os.path.join(downloads, spec["url"].rsplit("/", 1)[1])
    if not (os.path.isfile(archive) and _sha256(archive) == spec["sha256"]):
        print(f"Downloading {spec['url']}")
        urllib.request.urlretrieve(spec["url"], archive)
    found = _sha256(archive)
    if found != spec["sha256"]:
        os.remove(archive)
        raise SystemExit(f"{name}: the download's SHA-256 is {found}, not the pinned {spec['sha256']}. Nothing unpacked.")
    target = os.path.join(BUILD, "tools", name)
    shutil.rmtree(target, ignore_errors=True)
    _unpack(archive, target)
    return target


def main() -> int:
    for name in tools_here():
        print(f"{name}: {fetch(name)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
