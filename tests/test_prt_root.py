"""agents/prt_root.py: a tree's root listed first, so the STACK-API starts where Moodle does."""

import re

from agents.prt_root import misplaced_roots, root_first, roots

# Stats Gold's Filtering-to-Clean, prt1 (2026-11-27): node 1 is the root (no node points to it), node 0 listed first.
PRT = """<question type="stack">
    <prt>
      <name>prt1</name>
      <node>
        <name>0</name>
        <truenextnode>-1</truenextnode>
        <falsenextnode>-1</falsenextnode>
      </node>
      <node>
        <name>1</name>
        <truenextnode>-1</truenextnode>
        <falsenextnode>2</falsenextnode>
      </node>
      <node>
        <name>2</name>
        <truenextnode>-1</truenextnode>
        <falsenextnode>0</falsenextnode>
      </node>
    </prt>
</question>"""


def _order(xml):
    return re.findall(r"<node>\s*<name>(.*?)</name>", xml)


def test_the_root_is_the_node_no_other_points_to():
    assert roots(PRT) == ["1"]
    assert misplaced_roots(PRT) == [("prt1", "1", "0")]


def test_listing_the_root_first_moves_only_it():
    fixed, changed = root_first(PRT)
    assert changed == ["prt1"] and _order(fixed) == ["1", "0", "2"]
    assert misplaced_roots(fixed) == []
    assert sorted(re.findall(r"<node>.*?</node>", fixed, re.S)) == sorted(re.findall(r"<node>.*?</node>", PRT, re.S)), \
        "every node as it was, links and names: Moodle reads the same tree"


def test_a_tree_already_right_or_without_a_single_root_is_left_alone():
    fixed, changed = root_first(PRT.replace("<falsenextnode>2</falsenextnode>", "<falsenextnode>-1</falsenextnode>"))
    assert changed == [], "two roots (1 and 2): not ours to pick"
    once, _ = root_first(PRT)
    assert root_first(once) == (once, [])
