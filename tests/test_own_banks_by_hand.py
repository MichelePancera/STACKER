"""
tools/own_banks_by_hand.py: the plan reader's words and a full description for the person's own banks' questions,
kept beside the private index (never in the bank), and read by the search. No model: the replies are written here.
"""

import json
import os
import re

from agents.plan_library import private_library, private_written_path, read_private_written
from tests.test_open_bank import _bank
from tools import own_banks_by_hand

DESCRIPTION = """GOAL: Find the slope of the tangent to a curve at a point.
DESCRIPTION: The student sees a curve and a point on it and types the slope of its tangent there.
STRUCTURE: Single part.
RANDOMIZATION: None.
ANSWER TESTS: The slope is compared with the right one by value.
FEEDBACK: Right or wrong.
IMPLEMENTATION NOTES: None.
QUALITY | 4 | works, plain
PROBLEMS | none"""


def _reply(block: str) -> str:
    """The words the block asks for, each a few words of our own; and a description when asked."""
    keys = re.search(r"^WRITE THESE ROWS: (.*)$", block, re.M).group(1).split(";")[0].split(", ")
    words = "\n".join(f"{key} | tangent slope at a point" for key in keys)
    return f"--- words\n{words}\n" + (f"--- description\n{DESCRIPTION}\n" if "DESCRIBE: yes" in block else "")


def test_own_questions_get_words_and_a_description_kept_beside_the_index_and_searched(tmp_path):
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
    assert entry.words and "tangent slope at a point" in entry.rows
    assert entry.plan.startswith("GOAL: Find the slope of the tangent"), "the description is its plan for start_from"
    kept = read_private_written()[keys["Q0001"]]
    assert kept["score"] == 4 and kept["problems"] == []
    assert os.path.dirname(private_written_path()) == os.path.dirname(os.environ["PRIVATE_PLAN_INDEX"])
    assert not [p for p in os.listdir(os.path.join(clone, "questions", "calculus", "tangent")) if p != "tangent.xml"], \
        "nothing written into the bank"

    # Kept across a rebuild of the index from scratch (the index file lost), and nothing asked again.
    os.remove(os.environ["PRIVATE_PLAN_INDEX"])
    assert private_library()[keys["Q0001"]].words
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
    assert "=== Q0001" in retry and "the description:" in retry and "the words:" not in retry
    key = json.loads((out / "keys.json").read_text(encoding="utf-8"))["Q0001"]
    assert private_library()[key].words and not private_library()[key].plan, "the words kept, the description not"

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
    assert list(again.values()) == ["bank:My bank/spaces/zero"], "only the one that isn't STACK's, both again"
    block = own_banks_by_hand.blocks((tmp_path / "redo" / "batch_01.md").read_text(encoding="utf-8"))["Q0001"]
    (tmp_path / "redo" / "reply_01.md").write_text(f"=== Q0001\n{_reply(block)}", encoding="utf-8")
    own_banks_by_hand.apply(str(tmp_path / "redo"))
    assert "redo" not in read_private_written()["bank:My bank/spaces/zero"]
