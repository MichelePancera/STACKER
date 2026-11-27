"""tools/build_community_bank.py: a community bank in gitsync's shape, made ready for STACKER."""

import json

import tools.build_community_bank as builder
from tests.test_qtest_observation import XML


def _bank(tmp_path):
    folder = tmp_path / "Bank" / "top" / "Stats" / "Week-1"
    folder.mkdir(parents=True)
    for name in ("Mean", "Median", "Mode"):
        (folder / f"{name}.xml").write_text(XML.replace("<quiz>", "<quiz>", 1), encoding="utf-8")
    quality = tmp_path / "Bank" / "quality"
    quality.mkdir()
    rows = [{"path": "Stats/Week-1/Mean", "level": 0, "failed": [], "warnings": []},
            {"path": "Stats/Week-1/Median", "level": 2, "failed": ["The model answers don't get full marks"], "warnings": []},
            {"path": "Stats/Week-1/Mode", "level": 2, "failed": ["ans1 accepts a letter in its cells and marks it"],
             "warnings": []}]
    (quality / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return tmp_path / "Bank"


def test_a_question_the_check_failed_stays_out_of_the_index_with_why_and_its_file_stays(tmp_path):
    bank = _bank(tmp_path)
    counts = builder.build(str(bank), "a Moodle export of 2026-11-27")
    index = json.loads((bank / "index" / "plan_library.json").read_text(encoding="utf-8"))
    assert [e["id"] for e in index] == ["open:Bank/Stats/Week-1/Mean", "open:Bank/Stats/Week-1/Mode"], \
        "a grading problem is out; our house rules alone keep it in"
    excluded = (bank / "quality" / "excluded.md").read_text(encoding="utf-8")
    assert "`Stats/Week-1/Median`: level 2: The model answers don't get full marks" in excluded
    assert (bank / "top" / "Stats" / "Week-1" / "Median.xml").is_file() and counts["left out"] == 1


def test_every_question_gets_a_plan_and_a_log_that_never_guesses_a_licence(tmp_path):
    bank = _bank(tmp_path)
    builder.build(str(bank), "a Moodle export of 2026-11-27")
    log = (bank / "stacker" / "Stats" / "Week-1" / "Median" / "Median_logs.md").read_text(encoding="utf-8")
    assert "- **Licence:** not stated." in log and "- **Source:** a Moodle export of 2026-11-27." in log
    assert (bank / "stacker" / "Stats" / "Week-1" / "Median" / "Median_description.md").read_text(encoding="utf-8").strip()


def test_a_question_changed_since_keeps_its_plan_and_log(tmp_path):
    bank = _bank(tmp_path)
    builder.build(str(bank), "a Moodle export of 2026-11-27")
    log_path = bank / "stacker" / "Stats" / "Week-1" / "Mean" / "Mean_logs.md"
    plan_path = log_path.with_name("Mean_description.md")
    log_path.write_text(log_path.read_text(encoding="utf-8") + "\n## Entry 2 — quality pass\n\n- fixed\n",
                        encoding="utf-8")
    plan_path.write_text("A plan a person wrote.\n", encoding="utf-8")
    builder.build(str(bank), "another source")
    assert "## Entry 2 — quality pass" in log_path.read_text(encoding="utf-8")
    assert plan_path.read_text(encoding="utf-8") == "A plan a person wrote.\n"


def test_a_tree_whose_root_isnt_listed_first_gets_it_first_and_a_log_entry(tmp_path):
    from tests.test_prt_root import PRT
    from agents.prt_root import misplaced_roots
    bank = _bank(tmp_path)
    xml_path = bank / "top" / "Stats" / "Week-1" / "Mean.xml"
    text = xml_path.read_text(encoding="utf-8")
    first, last = text.index("<prt>"), text.rindex("</prt>") + len("</prt>")
    xml_path.write_text(text[:first] + PRT.split("\n", 1)[1].rsplit("\n", 1)[0].strip() + text[last:], encoding="utf-8")
    builder.build(str(bank), "a Moodle export of 2026-11-27")
    assert misplaced_roots(xml_path.read_text(encoding="utf-8")) == []
    log = (bank / "stacker" / "Stats" / "Week-1" / "Mean" / "Mean_logs.md").read_text(encoding="utf-8")
    assert "## Entry 2 — tree roots listed first" in log and "in prt1, the root" in log


def test_the_authors_description_is_the_plans_goal_for_now_and_a_removed_link_is_logged(tmp_path):
    # Michele (2026-11-27): the authors' description as the goal, "maybe temporary, yes"; concept links removed.
    from tools.split_moodle_export import CONCEPT_HIDDEN
    bank = _bank(tmp_path)
    xml_path = bank / "top" / "Stats" / "Week-1" / "Mean.xml"
    description = (f'<questiondescription format="html"><text><![CDATA[<p id="author">A. Teacher</p>'
                   f'<p id="concept">{CONCEPT_HIDDEN}</p><p id="description">Find the <b>mean</b> of a sample.</p>]]>'
                   f'</text></questiondescription>')
    xml_path.write_text(xml_path.read_text(encoding="utf-8").replace("</question>", description + "</question>", 1),
                        encoding="utf-8")
    builder.build(str(bank), "a Moodle export of 2026-11-27")
    folder = bank / "stacker" / "Stats" / "Week-1" / "Mean"
    plan = (folder / "Mean_description.md").read_text(encoding="utf-8")
    assert "GOAL (non-negotiable): (the authors' description, for now) Find the mean of a sample." in plan
    assert builder.LINK_NOTE in (folder / "Mean_logs.md").read_text(encoding="utf-8")
    median_plan = (bank / "stacker" / "Stats" / "Week-1" / "Median" / "Median_description.md").read_text(encoding="utf-8")
    assert "the authors' description" not in median_plan, "no description, no borrowed goal"
