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
import shutil
import sys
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


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(name: str) -> str:
    """Download one tool (or reuse a download that still matches its digest), check it, unpack it; answer its folder."""
    spec = TOOLS[name]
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
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(target)
    return target


def main() -> int:
    for name in TOOLS:
        print(f"{name}: {fetch(name)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
