"""The app's evals (tools/evals.py, evals/): the objectives read well, the numbers are counted right. No tester runs."""
import json
import os

import tools.evals as evals


def _look(title):
    return {"tool": "look", "at": 0, "said": f'This is the screen now.\nWindow 0: "{title}". | - link'}


def test_every_objective_can_be_given_to_its_tester_and_tells_them_nothing_of_the_check():
    found = evals.tasks()
    assert len(found) >= 25
    for task in found.values():
        told = evals.persona(task)          # fails when the persona's file or its "Who you are" is missing
        assert evals.visits(task)[0] in told and task["check"] not in told and int(task["par"]) > 0
        assert task["file"].startswith(task["id"])


def test_an_objective_of_several_visits_gives_each_one_its_part_and_the_notes_so_far():
    task = evals.tasks()["T08"]
    parts = evals.visits(task)[1:]
    assert len(parts) == len(task["gaps"].split(",")) == 5
    second = evals.visit_message(task, 2, ["I asked for five"], ["Where?"])
    assert parts[1] in second and "- Visit 1: I asked for five" in second and '{"note"' in second
    assert parts[0] not in second and parts[2] not in second, "a visit doesn't know the others"
    last = evals.visit_message(task, 5, ["a"] * 4, ["Where?"])
    assert "the report, over ALL your visits" in last and "1. Where?" in last and task["check"] not in last


def test_a_set_being_written_is_waited_for_between_two_visits(monkeypatch):
    answers = {"/api/sittings": {"sittings": []}, "/api/banks": {"banks": [{"name": "Algebra 1"}]}, "/api/banks/Algebra%201/sets": {"sets": [{"running": True}]}}
    monkeypatch.syspath_prepend(evals.HERE)   # as main() does
    monkeypatch.setattr(evals, "_get", lambda url: answers[url.removeprefix("http://app")])
    assert evals.at_work("http://app")
    answers["/api/banks/Algebra%201/sets"] = {"sets": [{"running": False}]}
    assert not evals.at_work("http://app")


def test_clicks_looks_and_coming_back_to_a_page_are_counted():
    rows = [_look("Questions"), {"tool": "click", "said": 'Window 0: "Issues".'}, {"tool": "type", "said": 'Window 0: "Issues".'},
            {"tool": "press", "said": 'Window 0: "Questions".'}]
    assert evals.measure(rows) == {"actions": 4, "clicks": 2, "looks": 1, "detours": 1}


def test_a_persons_rounds_make_one_line_with_the_servers_errors(tmp_path):
    for number, start in ((1, 0), (2, 1000)):
        folder = tmp_path / f"round{number}"
        folder.mkdir()
        rows = [{"tool": "click", "at": start, "said": ""}, {"tool": "click", "at": start + 60, "said": ""}]
        (folder / "actions.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        (folder / "raw.json").write_text('{"total_cost_usd": 1.5}', encoding="utf-8")
    (tmp_path / "round2" / "report.json").write_text(json.dumps({"use_cases": [
        {"done": "yes", "wrong_turns": 2, "annoyed_by": ["asked twice"]}, {"done": "no", "wrong_turns": 1}],
        "scores": {"clear": 4, "why": "words"},
        "impressions": {"would_use": "Maybe", "would_use_why": "if it were in Italian", "liked": ["the preview"], "put_off": []}}), encoding="utf-8")
    log = tmp_path / "server.log"
    log.write_text('INFO: "GET /a HTTP/1.1" 502 Bad Gateway\nINFO: "GET /b HTTP/1.1" 200 OK\n', encoding="utf-8")
    line = evals.record(str(tmp_path), "T01", logs=[str(log)])
    assert (line["done"], line["minutes"], line["clicks"], line["wrong_turns"], line["app_errors"], line["tester_usd"]) == \
        ("partly", 2.0, 4, 3, 1, 3.0)
    assert line["scores"] == {"clear": 4} and line["said"]["annoyed_by"] == ["asked twice"]
    assert line["would_use"] == "maybe" and line["impressions"] == {"would_use_why": ["if it were in Italian"], "liked": ["the preview"]}


def test_the_page_shows_a_testers_words_as_text_never_as_code(tmp_path, monkeypatch):
    monkeypatch.setattr(evals, "results", lambda: [{
        "date": "2026-12-28 10:00", "task": "T01", "done": "yes", "minutes": 1, "clicks": 3, "looks": 1, "detours": 0,
        "wrong_turns": 0, "app_errors": None, "scores": {}, "said": {"annoyed_by": ["<script>x</script>"]},
        "impressions": {"to_a_colleague": ["try it"]}, "how_it_went": "", "run": "a/b"}])
    monkeypatch.setattr(evals, "tasks", lambda: {})
    monkeypatch.setattr(evals, "EVALS", str(tmp_path))
    with open(evals.write_page(), encoding="utf-8") as f:
        text = f.read()
    assert "&lt;script&gt;x" in text and "<script>x" not in text and "To a colleague" in text
    assert os.path.basename(evals.RESULTS) == "eval_runs.jsonl"


def test_a_report_with_its_one_answer_outside_the_list_is_read_too(tmp_path):
    """T26, 2026-12-29: done, and written down as "no report"."""
    (tmp_path / "actions.jsonl").write_text(json.dumps({**_look("A page"), "seconds": 1}) + "\n", encoding="utf-8")
    (tmp_path / "report.json").write_text(json.dumps({"id": "T26", "done": "yes", "wrong_turns": 2}), encoding="utf-8")
    row = evals.record(str(tmp_path), "T26")
    assert (row["done"], row["wrong_turns"]) == ("yes", 2)


def test_a_first_run_reaches_nobodys_accounts_or_keys(tmp_path, monkeypatch):
    """The desktop server reads Windows' store of keys and gh's sign-in: a tester's must see neither, nor write there."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a real one")
    monkeypatch.setenv("GH_TOKEN", "a real one")
    env = evals._first_run(str(tmp_path))
    assert "a real one" not in env.values()
    assert env["PYTHON_KEYRING_BACKEND"] == "keyring.backends.null.Keyring"
    assert all(str(tmp_path) in env[name] for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "GH_CONFIG_DIR"))


def test_an_objective_is_left_until_its_latest_run_finished_it(monkeypatch):
    monkeypatch.setattr(evals, "tasks", lambda: {t: {"id": t, "title": t} for t in ("T01", "T02", "T03")})
    monkeypatch.setattr(evals, "results", lambda: [{"task": "T01", "done": "partly"}, {"task": "T02", "done": "yes"},
                                                   {"task": "T01", "done": "yes"}, {"task": "T02", "done": "no"}])
    assert [(task["id"], line and line["done"]) for task, line in evals.not_finished()] == [("T02", "no"), ("T03", None)]


def test_a_tester_whose_login_ran_out_tested_nothing(tmp_path):
    (tmp_path / "round1").mkdir()
    report = tmp_path / "round1" / "report.json"
    report.write_text(json.dumps({"unparsed": "You've hit your 5-hour limit"}), encoding="utf-8")
    assert evals.out_of_testers(str(tmp_path))
    report.write_text(json.dumps({"unparsed": "I hit a limit in the app"}), encoding="utf-8")
    assert evals.out_of_testers(str(tmp_path)) == ""
