"""tools/describe_by_hand.py: a bank's questions described as an approved question is, by a person's own Claude."""

import json

import tools.build_community_bank as builder
import tools.describe_by_hand as describe
from tests.test_build_community_bank import _bank

GOOD = """GOAL: Differentiate a quadratic with random coefficients.
DESCRIPTION: The student sees f(x) = a x^2 + b x and types f'(x) in one algebraic box.
STRUCTURE: Single part.
RANDOMIZATION: `a` from -5 to 5 but not 0; `b` from 1 to 10.
ANSWER TESTS: Right answer `ta1`; any equivalent form counts.
FEEDBACK: No mistake is recognised; a worked solution is shown.
IMPLEMENTATION NOTES: Nothing notable beyond the above.
KEYWORDS: derivative, polynomial, first-year calculus
QUALITY | 5 | short and works
PROBLEMS | none"""


def test_a_description_that_passes_is_written_logged_reviewed_and_kept_by_the_next_build(tmp_path):
    bank = _bank(tmp_path)
    builder.build(str(bank), "a Moodle export of 2026-11-27")
    out = tmp_path / "describe"
    describe.dump(str(bank), str(out), size=5)
    batch = describe.blocks((out / "batch_01.md").read_text(encoding="utf-8"))
    assert sorted(batch) == ["open:Bank/Stats/Week-1/Mean", "open:Bank/Stats/Week-1/Mode"], "only what the index holds"
    assert "THE QUESTION (" in batch["open:Bank/Stats/Week-1/Mean"] and (out / "instructions.md").is_file()

    # One good reply; one naming a variable the question doesn't have: refused, with why, for a retry.
    (out / "reply_01.md").write_text(
        f"=== open:Bank/Stats/Week-1/Mean\n{GOOD}\n\n"
        f"=== open:Bank/Stats/Week-1/Mode\n{GOOD.replace('`ta1`', '`ta9`')}\n", encoding="utf-8")
    describe.apply(str(bank), str(out))
    folder = bank / "stacker" / "Stats" / "Week-1" / "Mean"
    text = (folder / "Mean_description.md").read_text(encoding="utf-8")
    assert text.startswith("GOAL: Differentiate a quadratic") and "QUALITY" not in text
    assert "## Entry 2 — description written from the question" in (folder / "Mean_logs.md").read_text(encoding="utf-8")
    review = [json.loads(l) for l in (bank / "quality" / "review.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(r["path"], r["score"], r["problems"]) for r in review] == [("Stats/Week-1/Mean", 5, [])]
    retry = (out / "retry.md").read_text(encoding="utf-8")
    assert "=== open:Bank/Stats/Week-1/Mode" in retry and "aren't in the question: ta9" in retry

    # The next build keeps it, and its index carries it as the plan.
    builder.build(str(bank), "a Moodle export of 2026-11-27")
    assert (folder / "Mean_description.md").read_text(encoding="utf-8") == text
    index = {e["id"]: e for e in json.loads((bank / "index" / "plan_library.json").read_text(encoding="utf-8"))}
    assert index["open:Bank/Stats/Week-1/Mean"]["plan"].startswith("GOAL: Differentiate a quadratic")


def test_a_reply_missing_a_section_or_its_score_is_refused():
    fields = "ta1: 2*a*x+b"
    for broken, why in ((GOOD.replace("STRUCTURE: Single part.\n", ""), "missing: STRUCTURE"),
                        (GOOD.replace("QUALITY | 5 |", "QUALITY | 7 |"), "isn't 1 to 5"),
                        (GOOD.replace("PROBLEMS | none", ""), "PROBLEMS")):
        try:
            describe.read_reply(broken, fields + " a b")
        except describe.ReplyProblem as problem:
            assert why in str(problem)
        else:
            raise AssertionError(f"not refused: {why}")
    description, score, _reason, faults = describe.read_reply(
        GOOD.replace("PROBLEMS | none", "PROBLEMS | `b` can be 0; the key is wrong"), fields + " a b")
    assert score == 5 and faults == ["`b` can be 0", "the key is wrong"] and description.endswith("first-year calculus")
