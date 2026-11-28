"""tools/plan_words_by_hand.py: the plan reader's words written by a person's own Claude, checked as the app's are."""

import json

import tools.build_community_bank as builder
import tools.plan_words_by_hand as by_hand
from tests.test_build_community_bank import _bank


def test_the_messages_are_dumped_and_only_replies_that_pass_the_app_s_checks_go_into_the_index(tmp_path):
    bank = _bank(tmp_path)
    builder.build(str(bank), "a Moodle export of 2026-11-27")
    out = tmp_path / "words"
    by_hand.dump(str(bank), str(out), size=1)
    batches = sorted(p.name for p in out.glob("batch_*.md"))
    assert batches == ["batch_01.md", "batch_02.md"] and (out / "instructions.md").is_file()
    messages = by_hand.blocks((out / "batch_01.md").read_text(encoding="utf-8"))
    [(first, message)] = messages.items()
    assert first == "open:Bank/Stats/Week-1/Mean" and "WRITE THESE ROWS: GOAL" in message

    # One good reply, and one that writes a part the question doesn't have: refused, with why, for a retry.
    (out / "reply_01.md").write_text(
        f"=== {first}\nGOAL | finding the mean of a small data set\nKEYWORDS | mean, average\n\n"
        "=== open:Bank/Stats/Week-1/Mode\nGOAL | the mode\nPART 9 ASK | something\n", encoding="utf-8")
    by_hand.apply(str(bank), str(out))
    index = {e["id"]: e for e in json.loads((bank / "index" / "plan_library.json").read_text(encoding="utf-8"))}
    assert index[first]["words"] is True and "GOAL | finding the mean of a small data set" in index[first]["rows"]
    assert index["open:Bank/Stats/Week-1/Mode"]["words"] is False
    retry = (out / "retry.md").read_text(encoding="utf-8")
    assert "=== open:Bank/Stats/Week-1/Mode" in retry and "the question has no part 9" in retry

    # The next build carries the words, and the plan it writes says them.
    builder.build(str(bank), "a Moodle export of 2026-11-27")
    index = {e["id"]: e for e in json.loads((bank / "index" / "plan_library.json").read_text(encoding="utf-8"))}
    assert index[first]["words"] is True
    plan = (bank / "stacker" / "Stats" / "Week-1" / "Mean" / "Mean_description.md").read_text(encoding="utf-8")
    assert "finding the mean of a small data set" in plan
