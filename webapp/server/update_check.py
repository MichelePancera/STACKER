"""
Is a newer version of the app out? (issue #57, Michele 2026-11-11: "only a
very easy" one, since anastom will bring updates by default in a few months.)

TELL, DON'T INSTALL. The server asks the project's public Releases page once
when first asked, then at most once a day, and says whether a release newer
than this app is there, with its page. The person downloads it themselves.
Installing in the background (electron-updater) needs a signed installer and
is left for later (#57, "Later, separately").

NOTHING ABOUT THE PERSON IS SENT: one GET of a public page, no identifier, no
count of installs. Offline, or with the page not answering, the answer is
"don't know" and nothing shows; the next try is an hour later.

Pre-releases count: every release so far is one. A draft never does.
"""

import json
import os
import re
import threading
import time
import urllib.request
from typing import Callable, Optional

RELEASES_URL = "https://git.idems.international/api/v1/repos/IDEMSInternational/STACKER/releases?limit=10"
RELEASES_URL_ENV = "STACKER_RELEASES_URL"   # another page (a fork's), or "" to never ask
CHECK_EVERY = 24 * 3600
RETRY_AFTER_FAILURE = 3600
_TIMEOUT = 5


def parse_version(tag: str) -> Optional[tuple]:
    """'v0.2.1' or '0.2.1' -> (0, 2, 1); anything else -> None."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (tag or "").strip())
    return tuple(int(part) for part in match.groups()) if match else None


def newest_release(releases: list, current: str) -> Optional[dict]:
    """The newest release above `current`, as {"version", "url"}; None when this app is the newest."""
    mine = parse_version(current)
    best = None
    for release in releases or []:
        version = parse_version(release.get("tag_name", ""))
        if release.get("draft") or version is None or mine is None or version <= mine:
            continue
        if best is None or version > best[0]:
            best = (version, release.get("html_url") or "")
    return {"version": ".".join(map(str, best[0])), "url": best[1]} if best else None


def _fetch(url: str) -> list:
    request = urllib.request.Request(url, headers={"User-Agent": "STACKER", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
        return json.loads(response.read())


class UpdateCheck:
    """The answer, kept between asks: {"version", "newest", "url", "known"}."""

    def __init__(self, current: str, fetch: Callable[[str], list] = _fetch, clock: Callable[[], float] = time.time,
                 url: Optional[str] = None):
        self.current = current
        self._fetch = fetch
        self._clock = clock
        self._url = os.environ.get(RELEASES_URL_ENV, RELEASES_URL) if url is None else url
        self._lock = threading.Lock()
        self._answer = {"version": current, "newest": None, "url": None, "known": False}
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
                            "url": found and found["url"], "known": True}
            self._next = self._clock() + CHECK_EVERY
            return dict(self._answer)
