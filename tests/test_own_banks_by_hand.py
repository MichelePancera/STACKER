"""
tools/own_banks_by_hand.py: a full description, its KEYWORDS part of it, for the person's own banks' questions (only
KEYWORDS for one with an agreed plan), kept beside the private index (never in the bank), and read by the search.
tools/words_into_plans.py: the words written before 2026-11-29 moved into the plans. No model: replies written here.
"""

import json
import os

from agents.plan_library import private_library, private_written_path, read_private_written, save_private_written
from agents.plan_search import plan_keywords
from tests.test_open_bank import _bank
from tools import own_banks_by_hand, words_into_plans

DESCRIPTION = """GOAL: Find the slope of the tangent to a curve at a point.
DESCRIPTION: The student sees a curve and a point on it and types the slope of its tangent there.
STRUCTURE: Single part.
RANDOMIZATION: None.
ANSWER TESTS: The slope is compared with the right one by value.
FEEDBACK: Right or wrong.
IMPLEMENTATION NOTES: None.
KEYWORDS: tangent line, derivative, first-year calculus
QUALITY | 4 | works, plain
PROBLEMS | none"""


def _reply(block: str) -> str:
    """A description when the block asks for one, else its KEYWORDS line."""
    if "DESCRIBE: yes" in block:
        return f"--- description\n{DESCRIPTION}\n"
    return "--- keywords\ntangent line, derivative, first-year calculus\n"


def test_own_questions_get_a_description_with_its_keywords_kept_beside_the_index_and_searched(tmp_path):
    clone = _bank(tmp_path)
    out = tmp_path / "run"
    own_banks_by_hand.dump(str(out), size=15)
    keys = json.loads((out / "keys.json").read_text(encoding="utf-8"))
    assert list(keys) == ["Q0001"] and keys["Q0001"].startswith("bank:My bank/"), "numbered: the ids have spaces"
    block = own_banks_by_hand.blocks((out / "batch_01.md").read_text(encoding="utf-8"))["Q0001"]
    assert "DESCRIBE: yes" in block, "no plan agreed in its log: described"
    (out / "reply_01.md").write_text(f"=== Q0001\n{_reply(block)}", encoding="utf-8")
    own_banks_by_hand.apply(str(out))

    entry = private_library()[keys["Q0001"]]
    assert plan_keywords(entry.plan) == "tangent line, derivative, first-year calculus", "the words are in the plan"
    assert entry.plan.startswith("GOAL: Find the slope of the tangent"), "the description is its plan for start_from"
    kept = read_private_written()[keys["Q0001"]]
    assert kept["score"] == 4 and kept["problems"] == []
    assert os.path.dirname(private_written_path()) == os.path.dirname(os.environ["PRIVATE_PLAN_INDEX"])
    assert not [p for p in os.listdir(os.path.join(clone, "questions", "calculus", "tangent")) if p != "tangent.xml"], \
        "nothing written into the bank"

    # Kept across a rebuild of the index from scratch (the index file lost), and nothing asked again.
    os.remove(os.environ["PRIVATE_PLAN_INDEX"])
    assert plan_keywords(private_library()[keys["Q0001"]].plan)
    own_banks_by_hand.dump(str(tmp_path / "again"), size=15)
    assert json.loads((tmp_path / "again" / "keys.json").read_text(encoding="utf-8")) == {}


def test_a_refused_reply_is_asked_again_and_a_changed_question_loses_its_description(tmp_path):
    clone = _bank(tmp_path)
    out = tmp_path / "run"
    own_banks_by_hand.dump(str(out), size=15)
    block = own_banks_by_hand.blocks((out / "batch_01.md").read_text(encoding="utf-8"))["Q0001"]
    (out / "reply_01.md").write_text("=== Q0001\n" + _reply(block).replace("QUALITY | 4", "QUALITY | 9"), encoding="utf-8")
    own_banks_by_hand.apply(str(out))
    retry = (out / "retry.md").read_text(encoding="utf-8")
    assert "=== Q0001" in retry and "the description:" in retry
    key = json.loads((out / "keys.json").read_text(encoding="utf-8"))["Q0001"]
    assert not private_library()[key].plan, "the description refused: nothing kept"

    (out / "reply_retry.md").write_text("=== Q0001\n" + _reply(block), encoding="utf-8")
    own_banks_by_hand.apply(str(out))
    assert private_library()[key].plan

    xml = os.path.join(clone, "questions", "calculus", "tangent", "tangent.xml")
    with open(xml, encoding="utf-8") as f:
        text = f.read()
    with open(xml, "w", encoding="utf-8") as f:
        f.write(text.replace("The tangent's intercept:", "The line's intercept:", 1))
    assert not private_library(rebuild=True)[key].plan, "the question changed: its description no longer fits it"


TRUE_FALSE = """<quiz><question type="truefalse"><name><text>Zero vector</text></name>
<questiontext format="html"><text><![CDATA[<p>Every subspace contains the zero vector.</p>]]></text></questiontext>
<answer fraction="100" format="moodle_auto_format"><text>true</text></answer>
<answer fraction="0" format="moodle_auto_format"><text>false</text></answer></question></quiz>"""


def test_a_question_that_isn_t_stack_s_is_shown_whole_and_can_be_written_again(tmp_path):
    """2026-11-29: 146 Moodle multiple choice and true/false questions were shown through the STACK fields view,
    which hid their options and key; the describer called them broken."""
    clone = _bank(tmp_path)
    folder = os.path.join(clone, "questions", "spaces", "zero")
    os.makedirs(folder)
    with open(os.path.join(folder, "zero.xml"), "w", encoding="utf-8") as f:
        f.write(TRUE_FALSE)
    found = {entry.id: fields for entry, fields in own_banks_by_hand.own_questions()}
    assert '<answer fraction="100"' in found["bank:My bank/spaces/zero"], "its key is shown"
    out = tmp_path / "run"
    own_banks_by_hand.dump(str(out), size=15)
    keys = json.loads((out / "keys.json").read_text(encoding="utf-8"))
    batch = own_banks_by_hand.blocks((out / "batch_01.md").read_text(encoding="utf-8"))
    (out / "reply_01.md").write_text("\n".join(f"=== {k}\n{_reply(batch[k])}" for k in keys), encoding="utf-8")
    own_banks_by_hand.apply(str(out))
    assert own_banks_by_hand.mark_not_stack_for_redo() == 1
    own_banks_by_hand.dump(str(tmp_path / "redo"), size=15)
    again = json.loads((tmp_path / "redo" / "keys.json").read_text(encoding="utf-8"))
    assert list(again.values()) == ["bank:My bank/spaces/zero"], "only the one that isn't STACK's, again"
    block = own_banks_by_hand.blocks((tmp_path / "redo" / "batch_01.md").read_text(encoding="utf-8"))["Q0001"]
    (tmp_path / "redo" / "reply_01.md").write_text(f"=== Q0001\n{_reply(block)}", encoding="utf-8")
    own_banks_by_hand.apply(str(tmp_path / "redo"))
    assert "redo" not in read_private_written()["bank:My bank/spaces/zero"]


def test_a_plan_agreed_in_its_log_gets_only_its_keywords_beside_it(tmp_path, monkeypatch):
    from agents import plan_library
    _bank(tmp_path)
    real = plan_library.bank_entries

    def agreed(banks=None):
        entries, unreadable = real(banks)
        for e in entries:
            e.plan = "GOAL: The tangent's slope.\nSTRUCTURE: Single part."
        return entries, unreadable
    monkeypatch.setattr(plan_library, "bank_entries", agreed)
    out = tmp_path / "run"
    own_banks_by_hand.dump(str(out), size=15)
    block = own_banks_by_hand.blocks((out / "batch_01.md").read_text(encoding="utf-8"))["Q0001"]
    assert "KEYWORDS ONLY" in block and "THE PLAN ITS TEACHER AGREED" in block
    (out / "reply_01.md").write_text(f"=== Q0001\n{_reply(block)}", encoding="utf-8")
    own_banks_by_hand.apply(str(out))
    entry = next(iter(private_library(rebuild=True).values()))
    assert entry.plan.startswith("GOAL: The tangent's slope.") and plan_keywords(entry.plan).startswith("tangent line")


def test_words_written_before_move_into_the_plans(tmp_path):
    """tools/words_into_plans.py: the rows of 2026-11-29 morning become each description's KEYWORDS, then go."""
    from agents.plan_library import question_hash
    _bank(tmp_path)
    key = "bank:My bank/calculus/tangent"
    entry = private_library()[key]
    save_private_written({key: {"rows": "COURSE | first-year calculus\nKEYWORDS | tangent, slope",
                                "description": "GOAL: Tangent slope.\nIMPLEMENTATION NOTES: None.",
                                "question_hash": question_hash(entry)}})
    words_into_plans.own()
    kept = read_private_written()[key]
    assert "rows" not in kept and kept["description"].endswith("KEYWORDS: first-year calculus, tangent, slope")
    assert plan_keywords(private_library()[key].plan) == "first-year calculus, tangent, slope"
    marked = "GOAL: x\n\n<!-- written from the question by A, 2026-11-28; keep -->\n"
    assert words_into_plans.with_keywords(marked, "a, b") == (
        "GOAL: x\n\nKEYWORDS: a, b\n\n<!-- written from the question by A, 2026-11-28; keep -->\n")
    assert words_into_plans.with_keywords("GOAL: x\nKEYWORDS: c", "a, b") == "GOAL: x\nKEYWORDS: c", "kept as it is"


def test_the_open_bank_s_descriptions_get_their_keywords_from_its_index(tmp_path):
    import json as _json
    bank = tmp_path / "open-bank"
    folder = bank / "questions" / "Calc" / "power"
    folder.mkdir(parents=True)
    (folder / "power_description.md").write_text("GOAL: Differentiate a power.\n", encoding="utf-8")
    (bank / "index").mkdir()
    (bank / "index" / "plan_library.json").write_text(_json.dumps([
        {"id": "library:Calc/power", "title": "Power", "kind": "library", "path": "Calc/power",
         "rows": "GOAL | differentiate a power\nCOURSE | school calculus\nKEYWORDS | derivative, power rule"},
        {"id": "library:Calc/none", "title": "None", "kind": "library", "path": "Calc/none", "rows": "GOAL | x"}]),
        encoding="utf-8")
    assert words_into_plans.open_bank(str(bank)) == {"moved": 1, "without words": 1}
    assert (folder / "power_description.md").read_text(encoding="utf-8") == (
        "GOAL: Differentiate a power.\n\nKEYWORDS: school calculus, derivative, power rule\n")


def test_a_question_with_an_agreed_plan_gets_a_score_alone_and_the_index_reads_it(tmp_path, monkeypatch):
    """2026-11-30: 84 own questions with a plan agreed in their log had words but no score; they count for the search."""
    from agents import plan_library
    _bank(tmp_path)
    real = plan_library.bank_entries

    def agreed(banks=None):
        entries, unreadable = real(banks)
        for e in entries:
            e.plan = "GOAL: The tangent's slope.\nSTRUCTURE: Single part."
        return entries, unreadable
    monkeypatch.setattr(plan_library, "bank_entries", agreed)
    out = tmp_path / "scores"
    own_banks_by_hand.dump_scores(str(out), size=30)
    keys = json.loads((out / "keys.json").read_text(encoding="utf-8"))
    assert list(keys) == ["S0001"]
    (out / "reply_01.md").write_text("=== S0001\nQUALITY | 4 | works\nPROBLEMS | none\n", encoding="utf-8")
    own_banks_by_hand.apply_scores(str(out), "Claude Sonnet")
    assert next(iter(private_library(rebuild=True).values())).quality == 4
    own_banks_by_hand.dump_scores(str(tmp_path / "again"), size=30)
    assert json.loads((tmp_path / "again" / "keys.json").read_text(encoding="utf-8")) == {}, "nothing asked twice"
