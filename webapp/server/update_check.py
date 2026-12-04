"""
Is a newer version of the app out? (issue #57, Michele 2026-11-11: "only a
very easy" one, since anastom will bring updates by default in a few months.)

The server asks the project's public Releases page once when first asked,
then at most once a day, and says whether a release newer than this app is
there, with its page. Since 0.4.0 (Michele, 2026-12-03: "the option in-app to
update") it also names that release's file for this computer and the file's
SHA-256, read from the release's SHA256SUMS.txt: the desktop shell
(desktop/src/update.js) downloads it, checks it and installs it when the
person presses Update. Without that file, or without a file for this system,
there is no `download` and the person gets the page only.

NOTHING ABOUT THE PERSON IS SENT: one GET of a public page, no identifier, no
count of installs. Offline, or with the page not answering, the answer is
"don't know" and nothing shows; the next try is an hour later.

Pre-releases count: every release so far is one. A draft never does.
"""

import json
import os
import platform
import re
import sys
import threading
import time
import urllib.request
from typing import Callable, Optional

RELEASES_URL = "https://git.idems.international/api/v1/repos/IDEMSInternational/STACKER/releases?limit=10"
RELEASES_URL_ENV = "STACKER_RELEASES_URL"   # another page (a fork's), or "" to never ask
SUMS_FILE = "SHA256SUMS.txt"   # one "<sha256>  <file name>" line per file, as sha256sum writes it
CHECK_EVERY = 24 * 3600
RETRY_AFTER_FAILURE = 3600
_TIMEOUT = 5


def parse_version(tag: str) -> Optional[tuple]:
    """'v0.2.1' or '0.2.1' -> (0, 2, 1); anything else -> None."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (tag or "").strip())
    return tuple(int(part) for part in match.groups()) if match else None


def newest_release(releases: list, current: str) -> Optional[dict]:
    """The newest release above `current`, as {"version", "url", "assets"}; None when this app is the newest."""
    mine = parse_version(current)
    best = None
    for release in releases or []:
        version = parse_version(release.get("tag_name", ""))
        if release.get("draft") or version is None or mine is None or version <= mine:
            continue
        if best is None or version > best[0]:
            best = (version, release)
    if not best:
        return None
    return {"version": ".".join(map(str, best[0])), "url": best[1].get("html_url") or "",
            "assets": best[1].get("assets") or []}


def installer_name(version: str, system: str = sys.platform, machine: str = "") -> Optional[str]:
    """The release file this computer installs (packaging/build_app.py's names); None for another system."""
    if system == "win32":
        return f"STACKER-Setup-{version}.exe"
    if system == "darwin":
        chip = "Apple-silicon" if (machine or platform.machine()) == "arm64" else "Intel"
        return f"STACKER-{version}-Mac-{chip}.dmg"
    return None


def read_sums(text: str) -> dict:
    """SHA256SUMS.txt -> {file name: sha256}; lines that aren't "<64 hex>  <name>" are skipped."""
    sums = {}
    for line in (text or "").splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(?:.*/)?([^/\s]+)", line.strip())
        if match:
            sums[match.group(2)] = match.group(1).lower()
    return sums


def find_download(release: dict, fetch_text: Callable[[str], str], **system) -> Optional[dict]:
    """{"name", "url", "sha256"} of this computer's file in the release, or None (no file, no sums, sums unreadable)."""
    name = installer_name(release["version"], **system)
    links = {asset.get("name"): asset.get("browser_download_url") for asset in release.get("assets", [])}
    if not name or not links.get(name) or not links.get(SUMS_FILE):
        return None
    try:
        sha = read_sums(fetch_text(links[SUMS_FILE])).get(name)
    except Exception:  # the sums file didn't come: no in-app update this time, the page still works
        return None
    return {"name": name, "url": links[name], "sha256": sha} if sha else None


def _get(url: str, accept: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "STACKER", "Accept": accept})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:   # follows GitHub's redirect
        return response.read(1 << 20)


def _fetch(url: str) -> list:
    return json.loads(_get(url, "application/json"))


def _fetch_text(url: str) -> str:
    return _get(url, "text/plain").decode("utf-8", "replace")


class UpdateCheck:
    """The answer, kept between asks: {"version", "newest", "url", "download", "known"}."""

    def __init__(self, current: str, fetch: Callable[[str], list] = _fetch, clock: Callable[[], float] = time.time,
                 url: Optional[str] = None, fetch_text: Callable[[str], str] = _fetch_text):
        self.current = current
        self._fetch = fetch
        self._fetch_text = fetch_text
        self._clock = clock
        self._url = os.environ.get(RELEASES_URL_ENV, RELEASES_URL) if url is None else url
        self._lock = threading.Lock()
        self._answer = {"version": current, "newest": None, "url": None, "download": None, "known": False}
        self._next = 0.0

    def status(self) -> dict:
        with self._lock:
            if not self._url or self._clock() < self._next:
                return dict(self._answer)
            try:
                found = newest_release(self._fetch(self._url), self.current)
            except Exception:  # offline, the page down, an answer that isn't a list: say nothing, try later
                self._next = self._clock() + RETRY_AFTER_FAILURE
                return dict(self._answer)
            self._answer = {"version": self.current, "newest": found and found["version"],
                            "url": found and found["url"],
                            "download": find_download(found, self._fetch_text) if found else None, "known": True}
            self._next = self._clock() + CHECK_EVERY
            return dict(self._answer)
