"""agents/checked_marks.py: the ticks in a bank's list. agents/idle_checks.py: the checks run while nobody is there."""
import pytest

from agents import bank_analysis, checked_marks, idle_checks

ONE = "<question type=\"stack\"><name><text>%s</text></name><questionvariables><text>a: rand(5);%s</text></questionvariables>%s%s</question>"


def _question(name="q", seeds=4, tests="", asks=""):
    return ONE % (name, asks, tests, "".join(f"<deployedseed>{s}</deployedseed>" for s in range(1, seeds + 1)))


@pytest.fixture(autouse=True)
def file(tmp_path, monkeypatch):
    monkeypatch.setenv(checked_marks.FILE_ENV, str(tmp_path / "checked.sqlite"))


def _state(xml):
    return checked_marks.of([checked_marks.key(xml)]).get(checked_marks.key(xml), {}).get("state")


def test_two_variants_are_some_and_all_of_them_all_and_nothing_takes_that_back():
    xml = _question()
    checked_marks.keep(xml, tried=2)
    assert _state(xml) == "some"
    checked_marks.keep(xml)
    assert _state(xml) == "all"
    checked_marks.keep(xml, tried=2)              # analysed again, on two
    checked_marks.keep(xml, deep=False)           # added to a bank
    assert _state(xml) == "all"


def test_a_change_takes_the_tick_away_and_its_tags_dont():
    checked_marks.keep(_question())
    assert _state(_question(seeds=5)) is None and _state(_question().replace("rand(5)", "rand(6)")) is None
    assert _state(_question("another name")) == "all", "renamed, it is the same question (T38, 2026-12-31)"
    assert _state(_question().replace("</question>", "<tags><tag><text>new</text></tag></tags></question>")) == "all"


def test_only_its_own_tests_never_hides_a_fault_and_is_not_a_full_tick():
    xml = _question()
    checked_marks.keep(xml, deep=False)
    assert _state(xml) == "some"
    checked_marks.keep(xml, wrong=["the right answer gets 0"], tried=2)
    checked_marks.keep(xml, deep=False)
    assert _state(xml) == "found"


def test_a_build_s_question_keeps_its_full_tick_when_the_build_s_tests_are_taken_out():
    checked_marks.keep(_question(tests="<qtest><testcase>1</testcase></qtest>"))
    checked_marks.keep(_question(), deep=False)
    assert _state(_question()) == "all"


def test_stack_not_answering_marks_nothing_and_a_remark_is_no_fault():
    xml = _question()
    checked_marks.from_analysis(xml, {"level": -1, "failed": ["unchecked"]})
    assert _state(xml) is None
    checked_marks.from_analysis(xml, {"level": 1, "failed": []}, 2)
    assert _state(xml) == "some"
    checked_marks.from_analysis(xml, {"level": 3, "failed": ["it doesn't run"]}, 2)
    assert _state(xml) == "found"


def test_a_broken_file_is_no_trouble(tmp_path):
    (tmp_path / "checked.sqlite").write_text("only words " * 200, encoding="utf-8")
    checked_marks.keep(_question())
    assert checked_marks.of([checked_marks.key(_question())]) == {}


# --- while nobody is there ---------------------------------------------------------------------------------------

@pytest.fixture
def idle(monkeypatch):
    clock, asked = {"t": 0.0}, []
    files = {"Mine": {"old": _question(asks="old"), "new": _question(asks="new"), "one": _question(asks="one", seeds=2)}}

    def check(path, file, plan, client, root, variants):
        asked.append((path, variants))
        clock["t"] += 1
        return {"level": 0, "failed": []}
    monkeypatch.setattr(bank_analysis, "check_sorted", check)
    monkeypatch.delenv(idle_checks.SETTING, raising=False)
    worker = idle_checks.IdleChecks(
        banks=lambda: list(files), keys=lambda bank: {p: checked_marks.key(x) for p, x in files[bank].items()}, read=lambda bank: (files[bank], "root"),
        changed=lambda bank: {"old": "2026-01-01", "new": "2026-12-31", "one": "2026-06-01"}, client=lambda: object(), battery=lambda: False, now=lambda: clock["t"])
    worker.clock, worker.asked, worker.files = clock, asked, files
    return worker


def test_nobody_there_the_newest_first_on_two_variants_then_the_others_on_all(idle):
    assert idle.work() == 0 and not idle.asked          # somebody was here a moment ago
    idle.clock["t"] = idle_checks.AWAY + 1
    assert idle.work() == 5
    assert idle.asked == [("new", 2), ("one", 2), ("old", 2), ("new", 0), ("old", 0)]
    assert idle.work() == 0                             # all done: STACK isn't asked again
    idle.files["Mine"]["old"] = _question(asks="old, changed")
    assert idle.work() == 2


def test_the_page_says_somebody_is_there_well_before_the_checks_would_start():
    """After 5 seconds since 2026-12-31: told every 20, as it was, they would have started while the person was typing."""
    import re
    with open("webapp/web/src/shell/here.ts", encoding="utf-8") as f:
        every = int(re.search(r"EVERY_MS = ([\d_]+)", f.read())[1].replace("_", "")) / 1000
    assert idle_checks.AWAY == 5 and every * 2 < idle_checks.AWAY


def test_the_battery_is_looked_at_once_a_minute(idle):
    looks = []
    idle._battery = lambda: looks.append(1) or True
    for second in range(30):
        idle.clock["t"] = idle_checks.AWAY + second
        assert not idle.may_work()
    assert len(looks) == 1


def test_it_stops_when_the_person_is_back(idle, monkeypatch):
    idle.clock["t"] = idle_checks.AWAY + 1
    check = bank_analysis.check_sorted

    def back(*given):
        idle.person_is_here()
        return check(*given)
    monkeypatch.setattr(bank_analysis, "check_sorted", back)
    assert idle.work() == 1


@pytest.mark.parametrize("why", ["switched off", "battery", "a shared server", "an assistant at work"])
def test_when_it_never_starts(idle, monkeypatch, why):
    idle.clock["t"] = idle_checks.AWAY + 1
    if why == "switched off":
        monkeypatch.setenv(idle_checks.SETTING, "off")
    elif why == "battery":
        idle._battery = lambda: True
    elif why == "a shared server":
        idle._client = lambda: None
    else:
        idle._busy = lambda: True
    assert idle.work() == 0 and not idle.asked


def test_a_stack_that_doesnt_answer_isnt_asked_for_ever(idle, monkeypatch):
    idle.clock["t"] = idle_checks.AWAY + 1
    monkeypatch.setattr(bank_analysis, "check_sorted", lambda path, *a: idle.asked.append(path) or {"level": -1, "failed": ["unchecked"]})
    assert idle.work() == 0 and len(idle.asked) == bank_analysis.LOST_IN_A_ROW
