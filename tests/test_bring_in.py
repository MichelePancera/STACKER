"""Questions from a Moodle XML file into the bank (agents/bring_in.py): what the file holds, the chat's copy, the adding."""
import pytest

from agents import bring_in
from agents.question_bank import list_question_files, read_question_file
from agents.question_banks import BankInfo
from tests.conftest import write_question
from tests.test_session_draft import QUESTION_XML

INNER = QUESTION_XML[QUESTION_XML.index("<question"):QUESTION_XML.rindex("</question>") + len("</question>")]


def _named(name: str) -> str:
    start = INNER.index("<name>")
    end = INNER.index("</name>", start)
    return INNER[:start] + f"<name><text>{name}</text>" + INNER[end:]


EXPORT = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<quiz>\n<question type=\"category\"><category><text>$course$/top/Algèbre/Unit 1: sums"
          "</text></category></question>\n" + _named("Sum of two") + "\n" + _named("Sum of two")
          + "\n<question type=\"multichoice\"><name><text>Pick one</text></name></question>\n</quiz>")


def test_a_moodle_export_is_read_with_its_categories_and_only_stack_questions_can_come_in():
    found = bring_in.found_in(EXPORT)
    assert [(q.number, q.name, q.category) for q in found] == [
        (1, "Sum of two", "Algebre / Unit 1 sums"), (2, "Sum of two", "Algebre / Unit 1 sums"), (3, "Pick one", "Algebre / Unit 1 sums")]
    assert [bool(q.problem) for q in found] == [False, False, True] and "not a STACK question" in found[2].problem


@pytest.mark.parametrize("text, words", [
    ("hello", "isn't a Moodle XML file"),
    ("<quiz><question type=\"stack\"><name></quiz>", "isn't well-formed XML"),
    ("<!DOCTYPE x [<!ENTITY a 'b'>]><quiz><question type=\"stack\"/></quiz>", "document type of its own"),
])
def test_a_file_that_cant_be_read_says_why_in_words(text, words):
    with pytest.raises(ValueError, match=words):
        bring_in.found_in(text)


def test_a_bare_ampersand_an_ai_chat_leaves_is_put_right_and_cdata_is_left_alone():
    text = ("<quiz><question type=\"stack\"><name><text>R&D and x &lt; 2</text></name>"
            "<questiontext><text><![CDATA[<p>a & b&nbsp;</p>]]></text></questiontext></question></quiz>")
    found = bring_in.found_in(text)
    assert found[0].name == "R&D and x < 2" and "<![CDATA[<p>a & b&nbsp;</p>]]>" in found[0].xml


def test_a_picture_that_came_is_counted_and_one_the_file_lacks_is_named():
    """T28, twice, 2026-12-31: a question on a picture came in, and nothing said whether the picture had."""
    shown = '<img src="@@PLUGINFILE@@/my%20sketch.png">'
    whole = f'<question type="stack"><questiontext><text><![CDATA[{shown}]]></text><file name="my sketch.png" path="/" encoding="base64">AA==</file></questiontext></question>'
    assert bring_in.pictures_of(whole) == {"come": 1, "missing": []}
    assert bring_in.pictures_of(whole.replace('name="my sketch.png"', 'name="other.png"')) == {"come": 1, "missing": ["my sketch.png"]}
    assert bring_in.pictures_of(INNER) == {"come": 0, "missing": []}


def test_the_chats_file_is_held_here_and_the_message_only_names_it():
    line = bring_in.keep("export.xml", EXPORT)
    assert "3 questions: 1. Sum of two; 2. Sum of two; 3. Pick one (not a STACK question" in line and "<question" not in line
    file_id = line.split('from_file "')[1][:12]
    assert bring_in.one_of(file_id, 2).number == 2
    with pytest.raises(ValueError, match="from 1 to 3"):
        bring_in.one_of(file_id, None)
    for wrong in ("../../secret", "0" * 12, ""):
        with pytest.raises(ValueError, match="no attached file"):
            bring_in.kept(wrong)
    assert "can't be read as it is" in bring_in.keep("bad.xml", "<quiz><question type=\"stack\"></quiz>")


def test_questions_come_in_together_each_under_a_name_of_its_own(bank):
    write_question(bank, "algebra/sum_two/sum_two.xml", QUESTION_XML)
    info = BankInfo(name="Bank", path=bank, layout="native")
    found = bring_in.found_in(EXPORT)
    before = set(list_question_files(bank))
    paths = bring_in.add(found[:2], info, "algebra")
    assert set(list_question_files(bank)) - before == set(paths.values()) and len(set(paths.values())) == 2
    assert all(p.startswith("algebra/") and p.count("/") == 2 for p in paths.values())
    assert "Sum of two" in read_question_file(paths[1], bank_root=bank)
    own = bring_in.add(found[:1], info)
    assert own[1].startswith("Algebre/Unit 1 sums/")
    with pytest.raises(ValueError, match="not a STACK question"):
        bring_in.add(found, info, "algebra")


def test_a_download_is_compared_with_what_came_in_also_after_a_move(bank):
    """"What you didn't change goes back as it came" was a promise nobody could check (T28, 2026-12-30)."""
    from agents import question_bank, since_moodle
    write_question(bank, "algebra/ours/ours.xml", QUESTION_XML)
    paths = bring_in.add(bring_in.found_in(EXPORT)[:2], BankInfo(name="Bank", path=bank, layout="native"), "algebra")
    one, two = paths[1], paths[2]
    held = {p: read_question_file(p, bank_root=bank) for p in (one, two, "algebra/ours/ours.xml")}
    found = since_moodle.compared(bank, "native", held)
    assert (sorted(found["same"]), found["changed"], found["made_here"]) == (sorted([one, two]), [], 1)
    changed = {**held, two: held[two].replace("Sum of two", "Sum of two numbers", 1)}
    assert changed[two] != held[two]
    found = since_moodle.compared(bank, "native", changed)
    assert found["same"] == [one] and [q["path"] for q in found["changed"]] == [two]
    assert found["changed"][0]["parts"] or found["changed"][0]["others"]
    moved = "geometry/" + two.split("/", 1)[1]   # as the bank's own move does: nothing else in the commit
    root = question_bank._resolve_bank_root(bank)
    folder = question_bank._layout_for("native").root_folder
    _move(root, folder, two, moved)
    assert since_moodle.compared(bank, "native", {moved: held[two]})["same"] == [moved]


def _move(root: str, folder: str, old: str, new: str) -> None:
    import os
    import subprocess
    git = lambda *args: subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    git("fetch", "origin")
    git("checkout", "-B", "moving", "origin/main")
    os.makedirs(os.path.dirname(os.path.join(root, folder, new)), exist_ok=True)
    git("mv", f"{folder}/{old}", f"{folder}/{new}")
    git("commit", "-m", "Move it")
    git("push", "origin", "moving:main")
    git("fetch", "origin")


def test_the_guide_checks_an_attached_file_and_brings_it_in(bank, monkeypatch, standin_github):
    from types import SimpleNamespace
    from agents import guide_work
    from tests.test_guide_work import Stack
    said = []
    monkeypatch.setattr(guide_work, "_client", Stack)
    monkeypatch.setattr(guide_work, "emit", lambda agent, event, text, **details: said.append((event, text)))
    monkeypatch.setattr("agents.show_page_tool.execute_show_page", lambda target, agent: said.append(("page", target)))
    info = BankInfo(name="Bank", path=bank, layout="native")
    file_id = bring_in.keep("export.xml", EXPORT).split('from_file "')[1][:12]
    assert guide_work.execute("check_questions", {"from_file": file_id}, info).startswith("Checked 2 of 2 questions: 2 work")
    reply = guide_work.execute("bring_in", {"from_file": file_id, "category": "algebra"}, info)
    assert reply.startswith("Added 2 questions") and "3. Pick one: not a STACK question" in reply
    assert ("bank_changed", "2 questions from your file: in your bank.") in said
    # Put right: the Author starts from the file's question, told what STACK says of it.
    asked = []

    def author(request, bank_info, title, old_xml="", instruction="", only_that=False, calls=3):
        asked.append((request, title, old_xml))
        return SimpleNamespace(succeeded=True, final_xml=old_xml, warnings=[], observations=[], stopped_reason="", last_feedback="")
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    monkeypatch.setattr(guide_work, "_aside", lambda work: None)   # no practice students here
    reply = guide_work.execute("write_now", {"from_file": file_id, "number": 1, "category": "algebra", "request": "Moodle refuses it"}, info)
    assert reply.startswith("Done:") and "is written" in reply
    assert asked[0][1] == "Sum of two" and "<question" in asked[0][2] and "STACK says of it" in asked[0][0]


def test_stack_not_answering_is_never_a_problem_with_the_question(monkeypatch):
    """Offline, every question of a person's first file said "Has a problem" (2026-12-29): nothing is known of them."""
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from agents import guide_work
    from webapp.server.bring_in_routes import bring_in_routes

    app = FastAPI()
    app.include_router(bring_in_routes(lambda *_: lambda: None, lambda *_: None))

    def ask(**result):
        said = SimpleNamespace(**{"passed": False, "messages": [], "connection_error": None, "observations": [], "test_response": None, **result})
        monkeypatch.setattr(guide_work, "_client", lambda: SimpleNamespace(check_question=lambda xml: said))
        checked = TestClient(app).post("/api/banks/B/bring-in/check", json={"xml": EXPORT, "numbers": [1, 2]}).json()["checked"]
        assert len(checked) == 2
        return checked[0]["tried"], checked[0]["works"]

    assert ask(connection_error="Could not reach the STACK API") == (False, False)
    assert ask(messages=["ta1 is not defined"]) == (True, False)
    assert ask(passed=True) == (True, True)


def test_a_file_brought_in_again_makes_no_second_question(bank):
    """The same export brought in twice made a copy of every question; one corrected in Moodle is its next version (2026-12-30)."""
    from agents import since_moodle
    info = BankInfo(name="Bank", path=bank, layout="native")
    export = "<quiz>\n" + _named("Sum of two") + "\n" + _named("Sum of three") + "\n</quiz>"
    assert bring_in.already_here(bring_in.found_in(export), info) == {}
    paths = bring_in.add(bring_in.found_in(export), info, "algebra")
    # As Moodle writes it: the standard values in full, the parts of an input in another order.
    longhand = export.replace("</question>", "<decimals>.</decimals><isbroken>0</isbroken><prtcorrect format=\"html\"><text><![CDATA["
                              "[[commonstring key=\"symbolicprtcorrectfeedback\"/]] [[commonstring key=\"defaultprtcorrectfeedback\"/]]]]></text></prtcorrect></question>")
    here = bring_in.already_here(bring_in.found_in(longhand), info)
    assert {n: (q["path"], q["same"]) for n, q in here.items()} == {1: (paths[1], True), 2: (paths[2], True)}
    end = longhand.rindex("</question>")
    corrected = (longhand[:end] + '<questiondescription format="html"><text>Mended in Moodle</text></questiondescription>' + longhand[end:])
    found = bring_in.found_in(corrected)
    here = bring_in.already_here(found, info)
    assert here[1]["same"] and not here[2]["same"] and here[2]["what"]
    # What the bank's one would become, line by line, before anything is pressed (T28, 2026-12-31).
    assert any(sign == "+" and "Mended in Moodle" in line for part in here[2]["parts"] for sign, line in part["lines"]) or here[2]["others"]
    before = set(list_question_files(bank))
    again = bring_in.add([found[1]], info, None, {n: q["path"] for n, q in here.items()})
    assert again == {2: paths[2]} and set(list_question_files(bank)) == before
    now = read_question_file(paths[2], bank_root=bank)
    assert "Mended in Moodle" in now
    assert since_moodle.compared(bank, "native", {paths[2]: now})["same"] == [paths[2]]   # against the newest that came in
    # Two of one name, here or in the file: nobody can say which is which.
    twice = "<quiz>" + _named("Sum of two") + _named("Sum of two") + "</quiz>"
    assert bring_in.already_here(bring_in.found_in(twice), info) == {}
