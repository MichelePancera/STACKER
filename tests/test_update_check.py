"""webapp/server/update_check.py: the app says when a newer version is out, and never installs it (issue #57)."""

from webapp.server.update_check import CHECK_EVERY, RETRY_AFTER_FAILURE, UpdateCheck, newest_release, parse_version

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
    assert newest_release(_PAGE, "0.2.0") == {"version": "0.2.1", "url": "https://forge/releases/tag/v0.2.1"}
    assert newest_release(_PAGE, "0.2.1") is None          # the newest: nothing to say
    assert newest_release(_PAGE, "0.10.0") is None         # 0.10 is above 0.2, not below
    draft = [{"tag_name": "v9.0.0", "html_url": "x", "draft": True}] + _PAGE
    assert newest_release(draft, "0.2.0")["version"] == "0.2.1"   # a draft never counts; pre-releases do


def test_asked_once_then_at_most_once_a_day():
    asked, clock = [], _Clock()
    check = UpdateCheck("0.2.0", fetch=lambda url: asked.append(url) or _PAGE, clock=clock, url="https://forge/api")
    assert check.status() == {"version": "0.2.0", "newest": "0.2.1", "url": "https://forge/releases/tag/v0.2.1", "known": True}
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
    assert check.status() == {"version": "0.2.0", "newest": None, "url": None, "known": False}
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

