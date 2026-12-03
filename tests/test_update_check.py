"""webapp/server/update_check.py: the app says when a newer version is out (issue #57), and names the file and its
SHA-256 the desktop shell installs (Update, 2026-12-03)."""

from webapp.server.update_check import (CHECK_EVERY, RETRY_AFTER_FAILURE, UpdateCheck, find_download, installer_name,
                                        newest_release, parse_version, read_sums)

_PAGE = [
    {"tag_name": "v0.2.1", "html_url": "https://forge/releases/tag/v0.2.1", "draft": False, "prerelease": True},
    {"tag_name": "v0.2.0", "html_url": "https://forge/releases/tag/v0.2.0", "draft": False, "prerelease": True},
]


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_versions_compare_as_numbers_with_or_without_v():
    assert parse_version("v0.2.1") == (0, 2, 1) == parse_version("0.2.1")
    assert parse_version("0.2.0") < parse_version("0.2.1") < parse_version("0.10.0")
    assert parse_version("nightly") is None and parse_version("v1.2") is None


def test_the_newest_release_above_this_one_is_named_with_its_page():
    assert newest_release(_PAGE, "0.2.0") == {"version": "0.2.1", "url": "https://forge/releases/tag/v0.2.1", "assets": []}
    assert newest_release(_PAGE, "0.2.1") is None          # the newest: nothing to say
    assert newest_release(_PAGE, "0.10.0") is None         # 0.10 is above 0.2, not below
    draft = [{"tag_name": "v9.0.0", "html_url": "x", "draft": True}] + _PAGE
    assert newest_release(draft, "0.2.0")["version"] == "0.2.1"   # a draft never counts; pre-releases do


def test_asked_once_then_at_most_once_a_day():
    asked, clock = [], _Clock()
    check = UpdateCheck("0.2.0", fetch=lambda url: asked.append(url) or _PAGE, clock=clock, url="https://forge/api")
    assert check.status() == {"version": "0.2.0", "newest": "0.2.1", "url": "https://forge/releases/tag/v0.2.1",
                              "download": None, "known": True}
    clock.now += CHECK_EVERY - 1
    check.status()
    assert len(asked) == 1
    clock.now += 2
    check.status()
    assert len(asked) == 2


def test_offline_says_nothing_and_tries_again_an_hour_later():
    clock, calls = _Clock(), []

    def offline(url):
        calls.append(url)
        raise OSError("no network")

    check = UpdateCheck("0.2.0", fetch=offline, clock=clock, url="https://forge/api")
    assert check.status() == {"version": "0.2.0", "newest": None, "url": None, "download": None, "known": False}
    clock.now += RETRY_AFTER_FAILURE - 1
    check.status()
    assert len(calls) == 1
    clock.now += 2
    check.status()
    assert len(calls) == 2


def test_an_empty_address_never_asks():
    def never(url):
        raise AssertionError("asked the Releases page")

    assert UpdateCheck("0.2.0", fetch=never, url="").status()["known"] is False



# --- The file to install, and its SHA-256 ---------------------------------------------------------------------

_GH = "https://github.com/MichelePancera/STACKER/releases/download/v0.3.2/"
_SHA_EXE, _SHA_ARM = "a" * 64, "B" * 64
_SUMS = f"{_SHA_EXE}  STACKER-Setup-0.3.2.exe\n{_SHA_ARM}  out/STACKER-0.3.2-Mac-Apple-silicon.dmg\nnot a line\n"
_RELEASE = {"tag_name": "v0.3.2", "html_url": "https://forge/releases/tag/v0.3.2", "draft": False, "assets": [
    {"name": n, "browser_download_url": _GH + n}
    for n in ("STACKER-Setup-0.3.2.exe", "STACKER-0.3.2-Mac-Apple-silicon.dmg", "STACKER-0.3.2-Mac-Intel.dmg",
              "SHA256SUMS.txt")]}


def test_each_system_installs_its_own_file():
    assert installer_name("0.3.2", system="win32") == "STACKER-Setup-0.3.2.exe"
    assert installer_name("0.3.2", system="darwin", machine="arm64") == "STACKER-0.3.2-Mac-Apple-silicon.dmg"
    assert installer_name("0.3.2", system="darwin", machine="x86_64") == "STACKER-0.3.2-Mac-Intel.dmg"
    assert installer_name("0.3.2", system="linux") is None


def test_the_sums_file_is_read_as_sha256sum_writes_it():
    assert read_sums(_SUMS) == {"STACKER-Setup-0.3.2.exe": _SHA_EXE, "STACKER-0.3.2-Mac-Apple-silicon.dmg": "b" * 64}


def test_the_download_names_the_file_its_address_and_its_sha256():
    found = newest_release([_RELEASE], "0.3.1")
    assert find_download(found, lambda url: _SUMS, system="win32") == {
        "name": "STACKER-Setup-0.3.2.exe", "url": _GH + "STACKER-Setup-0.3.2.exe", "sha256": _SHA_EXE}
    assert find_download(found, lambda url: _SUMS, system="darwin", machine="arm64")["sha256"] == "b" * 64


def test_no_download_without_a_sha256_to_check_it_by():
    found = newest_release([_RELEASE], "0.3.1")
    assert find_download(found, lambda url: _SUMS, system="darwin", machine="x86_64") is None   # Intel not in the sums
    assert find_download(found, lambda url: _SUMS, system="linux") is None

    def down(url):
        raise OSError("no network")

    assert find_download(found, down, system="win32") is None
    no_sums = dict(found, assets=[a for a in found["assets"] if a["name"] != "SHA256SUMS.txt"])
    assert find_download(no_sums, lambda url: _SUMS, system="win32") is None


def test_the_status_carries_the_download():
    check = UpdateCheck("0.3.1", fetch=lambda url: [_RELEASE], url="https://forge/api", fetch_text=lambda url: _SUMS)
    status = check.status()
    assert status["newest"] == "0.3.2" and status["known"] is True
    assert status["download"] == find_download(newest_release([_RELEASE], "0.3.1"), lambda url: _SUMS)
