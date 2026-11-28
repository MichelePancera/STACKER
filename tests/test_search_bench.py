"""tools/search_bench.py: the similar-questions search's benchmark reads restated requests and plain words alike."""
import json

from agents.plan_library import PlanEntry
from tools import search_bench


def test_a_restated_request_is_searched_by_its_fields_and_plain_words_as_they_are():
    restated = "Topic: power rule\nStudent: calculate\nAnswer: an expression\nLevel: school\nMissing: none"
    assert search_bench.search_words(restated) == "power rule. calculate. an expression"
    assert search_bench.search_words("derivative of a\npower") == "derivative of a power"


def test_the_benchmark_counts_the_requests_that_find_their_question(tmp_path, monkeypatch, capsys):
    entry = PlanEntry(id="library:Calculus/power", title="Diff of one power", kind="library", topic="Calculus",
                      licence="CC BY-SA 4.0", source="Calculus/power.xml", words=True,
                      rows="GOAL | differentiate a power of x\nKEYWORDS | derivative power rule")
    monkeypatch.setattr("agents.plan_library.load_library", lambda: {entry.id: entry})
    (tmp_path / "targets.json").write_text(json.dumps([{"id": entry.id}]), encoding="utf-8")
    (tmp_path / "restated.md").write_text("=== Q01\nTopic: power rule, derivatives\n", encoding="utf-8")
    assert search_bench.main([str(tmp_path)]) == 0
    row = [line for line in capsys.readouterr().out.splitlines() if line.startswith("restated.md")][0]
    assert row.split()[1:3] == ["1/1", "1/1"], "found first: in the first 6 and the first 12"
