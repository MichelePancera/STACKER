"""tools/community_duplicates.py: what makes two community questions one, which copy stays, what removing writes."""

import json
import os

from tools import community_duplicates as cd


def _question(score="1", tans="ta1", comment="", qtest="", description="", text="<p>Find \\(x\\). [[input:ans1]]</p>"):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<quiz>
<question type="stack">
  <name><text>Q</text></name>
  <questiontext format="html"><text><![CDATA[{text}]]></text></questiontext>
  <questionvariables><text>ta1:2{comment};</text></questionvariables>
  <input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
  <prt>
    <name>prt1</name>
    <value>1.0000000</value>
    <feedbackvariables><text></text></feedbackvariables>
    <node>
      <name>0</name>
      <description>{description}</description>
      <answertest>AlgEquiv</answertest>
      <sans>ans1</sans>
      <tans>{tans}</tans>
      <testoptions></testoptions>
      <truescoremode>=</truescoremode>
      <truescore>{score}</truescore>
      <truepenalty></truepenalty>
      <truenextnode>-1</truenextnode>
      <falsescoremode>=</falsescoremode>
      <falsescore>0</falsescore>
      <falsepenalty></falsepenalty>
      <falsenextnode>-1</falsenextnode>
    </node>
  </prt>
  {qtest}
</question>
</quiz>
"""


def test_formatting_tests_and_comments_do_not_make_two_questions_different():
    plain = cd.same_question(_question())
    assert cd.same_question(_question(score="1.0000000")) == plain
    assert cd.same_question(_question(comment=" /* the answer */")) == plain
    assert cd.same_question(_question(description="checks the answer")) == plain
    assert cd.same_question(_question(qtest="<qtest><testcase>1</testcase></qtest>")) == plain
    # The text as an entity or as itself is one text.
    assert cd.same_question(_question(text="<p>Find \\(x\\).&nbsp;[[input:ans1]]</p>")) == \
        cd.same_question(_question(text="<p>Find \\(x\\). [[input:ans1]]</p>"))


def test_a_different_grading_or_text_is_a_different_question():
    plain = cd.same_question(_question())
    assert cd.same_question(_question(score="0.5")) != plain
    assert cd.same_question(_question(tans="ta1+1")) != plain
    assert cd.same_question(_question(text="<p>Find \\(y\\). [[input:ans1]]</p>")) != plain


def _bank(root, name, questions, indexed=(), levels=None, fixes=()):
    """A community bank on disk: top/<path>.xml, its log, its check records and its index."""
    bank = os.path.join(root, name)
    for path, xml in questions.items():
        top = os.path.join(bank, "top", *path.split("/")) + ".xml"
        os.makedirs(os.path.dirname(top), exist_ok=True)
        with open(top, "w", encoding="utf-8") as f:
            f.write(xml)
        with open(os.path.join(os.path.dirname(top), "gitsync_category.xml"), "w", encoding="utf-8") as f:
            f.write("<quiz/>")
        log = cd._log_path(bank, path)
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "w", encoding="utf-8") as f:
            f.write("# Metadata\n\n## Entry 1 — community bank seed\n" + ("\n## Entry 2 — a fix\n" if path in fixes else ""))
    os.makedirs(os.path.join(bank, "quality"), exist_ok=True)
    with open(os.path.join(bank, "quality", "results.jsonl"), "w", encoding="utf-8") as f:
        for path in questions:
            f.write(json.dumps({"path": path, "level": (levels or {}).get(path, 0)}) + "\n")
    os.makedirs(os.path.join(bank, "index"), exist_ok=True)
    with open(os.path.join(bank, "index", "plan_library.json"), "w", encoding="utf-8") as f:
        json.dump([{"path": path} for path in indexed], f)
    return bank


def test_the_copy_in_the_index_stays_then_stats_gold_s(tmp_path):
    xml = _question()
    calculus = _bank(tmp_path, "calculus", {"C/a": xml, "C/a-2": xml}, indexed=["C/a-2"])
    gold = _bank(tmp_path, cd.GOLD, {"G/a": xml}, indexed=["G/a"])
    stats = _bank(tmp_path, "stats-probability", {"S/a": xml}, indexed=["S/a"])
    questions = [q for bank in (calculus, gold, stats) for q in cd.bank_questions(bank)]
    removals, _left = cd.plan(questions, {})
    kept = {(r["kept"]["bank"], r["kept"]["path"]) for r in removals}
    assert kept == {(cd.GOLD, "G/a")}
    assert {(r["removed"]["bank"], r["removed"]["path"]) for r in removals} == \
        {("calculus", "C/a"), ("calculus", "C/a-2"), ("stats-probability", "S/a")}
    # Out of the index, a copy never stays over one in it, whatever its fixes.
    alone = _bank(tmp_path / "x", "calculus", {"C/a": xml, "C/b": xml}, indexed=["C/b"], fixes=["C/a"])
    removals, _left = cd.plan(cd.bank_questions(alone), {})
    assert [r["kept"]["path"] for r in removals] == ["C/b"]


def test_removing_deletes_the_copy_and_logs_it_in_the_kept_one(tmp_path):
    xml, other = _question(), _question(score="0.5")
    bank = _bank(tmp_path, "calculus", {"C/a": xml, "D/a-2": xml, "C/b": other}, indexed=["C/a", "D/a-2", "C/b"])
    removals, left = cd.plan(cd.bank_questions(bank), {})
    cd.remove(removals, left)
    assert not os.path.exists(os.path.join(bank, "top", "D"))           # its category, left empty, went too
    assert not os.path.exists(os.path.join(bank, "stacker", "D"))
    assert os.path.isfile(os.path.join(bank, "top", "C", "b.xml"))     # graded differently: kept
    log = open(cd._log_path(bank, "C/a"), encoding="utf-8").read()
    assert "## Entry 2 — its copies removed" in log and "`D/a-2`" in log
    records = [json.loads(line)["path"] for line in open(os.path.join(bank, "quality", "results.jsonl"), encoding="utf-8")]
    assert records == ["C/a", "C/b"]
    report = open(os.path.join(bank, "quality", "duplicates.md"), encoding="utf-8").read()
    assert "`D/a-2`: a copy of calculus: `C/a` (the same file)" in report
    assert "graded differently" in report and "`C/b`" in report


def test_a_question_the_open_bank_holds_goes_from_the_community_bank(tmp_path):
    xml = _question()
    bank = _bank(tmp_path, "calculus", {"C/a": xml}, indexed=["C/a"])
    removals, _left = cd.plan(cd.bank_questions(bank), {cd.same_question(xml): "Topics/x"})
    assert [(r["removed"]["path"], r["open"]) for r in removals] == [("C/a", "Topics/x")]
