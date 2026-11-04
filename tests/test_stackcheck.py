"""
bank_tools/stackcheck.py, the hand checker.

strip_lang(): the local STACK-API runs no qtest on a question with [[lang]]
blocks, so the hand checker posts one language only. The old version knew only
blocks coded exactly 'en' or 'it' and left an 'en,other' block in place, so the
API still skipped every test (2026-10-02).

penalty_mismatches(): qtests that still expect penalty 0.1 after the question
moved to penalty 0 failed on every seed in all 28 MOOC questions
(2026-10-06), hiding any real regression.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bank_tools"))
from stackcheck import penalty_mismatches, strip_lang  # noqa: E402  (bank_tools/ is a folder of scripts, not a package)


def test_a_code_list_block_is_dropped_and_italian_kept():
    xml = "[[lang code='en,other']]<p>Hi</p>[[/lang]][[lang code='it']]<p>Ciao</p>[[/lang]] [[input:ans1]]"
    assert strip_lang(xml) == "<p>Ciao</p> [[input:ans1]]"


def test_without_italian_the_first_language_is_kept():
    assert strip_lang("[[lang code='en']]A[[/lang]][[lang code='es']]B[[/lang]]") == "A"


def test_a_monolingual_question_is_unchanged():
    assert strip_lang("<p>plain</p>") == "<p>plain</p>"


def _question(penalty, expected, node_penalty=""):
    return (f"<question><penalty>{penalty}</penalty>"
            f"<node><truepenalty>{node_penalty}</truepenalty><falsepenalty></falsepenalty></node>"
            f"<qtest><testcase>1</testcase><expected><expectedpenalty>0.0000000</expectedpenalty></expected></qtest>"
            f"<qtest><testcase>2</testcase><expected><expectedpenalty>{expected}</expectedpenalty></expected></qtest>"
            f"</question>")


def test_a_stale_expected_penalty_is_reported():
    assert penalty_mismatches(_question("0", "0.1000000")) == [("2", "0.1000000")]


def test_matching_expected_penalties_are_fine():
    assert penalty_mismatches(_question("0", "0.0000000")) == []
    # under penalty 0.1 a correct answer still expects 0, a wrong one 0.1
    assert penalty_mismatches(_question("0.1000000", "0.1")) == []
    assert penalty_mismatches(_question("0.1000000", "0.2")) == [("2", "0.2")]


def test_a_node_with_its_own_penalty_skips_the_check():
    assert penalty_mismatches(_question("0", "0.1000000", node_penalty="lpen")) == []
