"""agents/analysis_run.py and its page's routes: an analysis runs by itself, fills in as it goes, and can be stopped and carried on."""

import json
import os
import threading
import time
from types import SimpleNamespace

import pytest

from agents import analysis_report as reports
from agents import analysis_run as runs
from agents import bank_analysis as a
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.question_fields_bridge import apply_fields_to_xml

XML = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "Worked example")
GROUPS = "GROUP | G1 | sequence | Unit 1 | Differentiate\n- U1/q1\n- U1/q2\n- U1/q3\n"


@pytest.fixture
def bank(tmp_path, monkeypatch):
    """Three questions in a folder, the engine and the AI stood in for."""
    monkeypatch.setenv(a.HOME_ENV, str(tmp_path / "runs"))
    for name in ("q1", "q2", "q3"):
        folder = tmp_path / "b" / "questions" / "U1" / name
        folder.mkdir(parents=True)
        (folder / f"{name}.xml").write_text(XML, encoding="utf-8")
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", lambda xml, client, root, say=None: SimpleNamespace(
        check_result=SimpleNamespace(passed=True, messages=[], connection_error=""), warnings=[],
        observation=SimpleNamespace(problems=[])))
    real = a.resolve_source
    monkeypatch.setattr(a, "resolve_source", lambda bank="", path="": {**real("", str(tmp_path / "b")), "name": bank, "kind": "configured"})
    # A configured bank's questions are read from its main with git: here, from the folder.
    choose, mark = a.select_questions, a.mark_descriptions
    monkeypatch.setattr(a, "select_questions", lambda source, *rest: choose({**source, "kind": "path"}, *rest))
    monkeypatch.setattr(a, "mark_descriptions", lambda source, questions: mark({**source, "kind": "path"}, questions))
    return tmp_path


def _ended(run):
    for _ in range(200):
        if not runs.alive(run):
            return runs.view(run)
        time.sleep(0.05)
    raise AssertionError("it never ended")


def test_the_free_check_runs_alone_unless_the_ai_is_asked_for(bank, monkeypatch):
    monkeypatch.setattr(a, "ask_agent", lambda *_: pytest.fail("nothing may be billed"))
    shown = _ended(runs.begin("Bank"))
    assert (shown["checked"], shown["total"], shown["ai"]) == (3, 3, False)
    assert [(p["id"], p["state"]) for p in shown["parts"]] == [("check", runs.DONE)]
    assert shown["headline"] == "Of 3: 3 with nothing to say."


def test_a_few_variants_and_all_of_them_only_when_asked(bank, monkeypatch):
    seeds = "".join(f"<deployedseed>{n}</deployedseed>" for n in range(1, 21))
    for name in ("q1", "q2"):
        path = bank / "b" / "questions" / "U1" / name / f"{name}.xml"
        path.write_text(XML.replace("</question>", seeds + f"<!-- {name} --></question>", 1), encoding="utf-8")
    tried = []

    def check(xml, client, root, say=None):
        tried.append((("q1" in xml) and "q1" or ("q2" in xml) and "q2" or "q3", xml.count("<deployedseed>")))
        bad = ["The model answers don't get full marks"] if "q1" in xml else []
        return SimpleNamespace(check_result=None if bad else SimpleNamespace(passed=True, messages=[], connection_error=""),
                               warnings=[], observation=SimpleNamespace(problems=bad))
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", check)
    shown = _ended(runs.begin("Bank"))
    assert sorted(n for q, n in tried if q != "q3") == [a.FIRST_LOOK] * 2 and [p["id"] for p in shown["parts"]] == ["check"], "it ends there"
    assert not runs.listing("Bank")[0]["unfinished"] and shown["more"]["tried"] == a.FIRST_LOOK
    runs.go(shown["run"], every=True)
    shown = _ended(shown["run"])
    counts = [(q, n) for q, n in tried if q != "q3"]
    assert sorted(counts[:2]) == [("q1", a.FIRST_LOOK), ("q2", a.FIRST_LOOK)], "all of them first, on a few variants"
    assert [q for q, n in counts[2:]] == ["q2"] and counts[2][1] >= 20, "the one that failed isn't tried again"
    assert [(p["id"], p["state"]) for p in shown["parts"]] == [("check", runs.DONE), ("variants", runs.DONE)]
    assert (shown["checked"], shown["many_variants"], shown["variants_left"], shown["now"]) == (3, 3, 0, [])


def test_with_only_the_variants_left_it_says_the_report_is_ready_and_how_far_it_is(bank, monkeypatch):
    """28 of 28 checked, and a quarter of an hour to go: it read as finished, then as stuck (Michele, 2026-12-31)."""
    seeds = "".join(f"<deployedseed>{n}</deployedseed>" for n in range(1, 11))
    for name in ("q1", "q2", "q3"):
        path = bank / "b" / "questions" / "U1" / name / f"{name}.xml"
        path.write_text(XML.replace("</question>", seeds + "</question>", 1), encoding="utf-8")
    half_way, tries = threading.Event(), []

    def post(self, route, body, timeout=None):
        tries.append(body)
        if len(tries) > 3 * a.FIRST_LOOK + 5:
            half_way.wait(5)
        return {"results": {}}, None

    def check(xml, client, root, say=None):
        client.test(xml)
        return SimpleNamespace(check_result=SimpleNamespace(passed=True, messages=[], connection_error=""), warnings=[],
                               observation=SimpleNamespace(problems=[]))
    monkeypatch.setattr("agents.stack_api_client.StackApiClient._post", post)
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", check)
    monkeypatch.setattr(a, "default_workers", lambda *_: 2)
    run = runs.begin("Bank")
    _ended(run)
    runs.go(run, every=True)
    for _ in range(400):
        shown = runs.view(run)
        if any(q["share"] > 0 for q in shown["now"]) and shown["variants_left"] == 3 and shown["checked"] == 3:
            break
        time.sleep(0.01)
    assert shown["step"] == "The report is ready. Trying every random variant: 0 of 3 questions done"
    assert runs.listing("Bank")[0]["step"] == shown["step"], "In progress says the same"
    runs.stop(run)
    half_way.set()
    ended = _ended(run)
    assert ended["variants_left"] == 3 and len(tries) < 3 * a.FIRST_LOOK + 20, "Stop doesn't wait for every variant, and a question cut short isn't a result"
    assert ended["step"] == "" and runs.listing("Bank")[0]["unfinished"]
    runs.go(run)
    ended = _ended(run)
    assert ended["variants_left"] == 0 and not runs.listing("Bank")[0]["unfinished"]


def test_a_part_that_fails_says_why_and_the_others_go_on(bank, monkeypatch):
    def ask(agent, *_):
        if agent == "bank_organizer":
            return GROUPS
        raise a.AnalyzeError("No key for this one.")
    monkeypatch.setattr(a, "ask_agent", ask)
    shown = _ended(runs.begin("Bank", ai=True))
    states = {p["id"]: (p["state"], p["said"]) for p in shown["parts"]}
    assert states["check"][0] == states["groups"][0] == runs.DONE and shown["groups"][0]["title"] == "Unit 1"
    assert states["reading"] == (runs.FAILED, "No key for this one.") == states["missing"]


def test_stopped_nothing_more_is_asked_and_go_on_does_only_what_is_left(bank, monkeypatch):
    asked, let_go = [], threading.Event()

    def ask(agent, *_):
        asked.append(agent)
        let_go.wait(5)
        return GROUPS if agent == "bank_organizer" else ""
    monkeypatch.setattr(a, "ask_agent", ask)
    run = runs.begin("Bank", ai=True)
    while not asked:
        time.sleep(0.01)
    runs.stop(run)
    assert runs.view(run)["stopping"]
    let_go.set()
    shown = _ended(run)
    assert asked == ["bank_organizer"], "the call already sent is kept, and no other is made"
    assert {p["id"]: p["state"] for p in shown["parts"]}["reading"] == runs.STOPPED
    runs.go(run)
    _ended(run)
    assert asked.count("bank_organizer") == 1 and len(asked) > 1


def test_what_is_missing_is_said_once(tmp_path):
    (tmp_path / "gaps.json").write_text(json.dumps({"covered": {}, "gaps": [
        {"what": "finding which term has a given value", "why": "w", "group": "G1"},
        {"what": "Finding which term has a given value of n", "why": "w", "group": ""},
        {"what": "Geometric sequence nth term", "why": "w", "group": "G1"}]}), encoding="utf-8")
    said = runs._missing(str(tmp_path), {("M3", ""): "batch"})
    assert [(m["id"], m["group"], m["decision"]) for m in said] == [("M2", "", ""), ("M3", "G1", "batch")]


def test_the_headline_never_says_all_is_well_over_an_answer_marked_wrongly():
    assert runs._words(0, 2, 0, 1, 3, 3) == ("Of 3: 2 where a right answer may lose marks, or a wrong one get them, "
                                             "1 with nothing to say.")
    assert runs._words(1, 0, 0, 0, 1, 3).startswith("So far, of 1 of 3: 1 to fix")


# --- the routes -------------------------------------------------------------------------------------------------


@pytest.fixture
def client(bank, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from webapp.server.analysis_routes import analysis_routes
    app = FastAPI()
    app.state.has_ai_key = lambda: False
    app.include_router(analysis_routes(lambda *_: (lambda: SimpleNamespace())))
    return TestClient(app)


def test_the_page_starts_one_chooses_and_reads_it_back(client):
    base = "/api/banks/Bank/analyses"
    made = client.post(base, json={"only": ["U1/q1"]})
    assert made.status_code == 201 and made.json()["total"] == 1
    run = made.json()["run"]
    _ended(run)
    assert [r["run"] for r in client.get(base).json()["analyses"]] == [run]
    assert client.get(f"{base}/{run}").json()["checked"] == 1
    assert "attachment" in client.get(f"{base}/{run}/report").headers["content-disposition"]
    assert client.post(f"{base}/{run}/choose", json={"finding": "F9", "path": "*"}).status_code == 422


def test_another_bank_s_analysis_and_the_ai_without_a_key_are_refused(client):
    run = client.post("/api/banks/Bank/analyses", json={}).json()["run"]
    _ended(run)
    assert client.get(f"/api/banks/Other/analyses/{run}").status_code == 404
    assert client.get("/api/banks/Bank/analyses/nope").status_code == 404
    refused = client.post("/api/banks/Bank/analyses", json={"ai": True})
    assert refused.status_code == 422 and "AI key" in refused.json()["detail"]


def test_a_file_of_the_run_is_never_read_half_written(tmp_path):
    """2026-12-29: the gaps' part read run.json while the reading's part was writing it, and the part failed with "Expecting value: line 1 column 1"."""
    from agents.whole_files import read_json, write_json
    folder = tmp_path / "a-run"
    folder.mkdir()
    path, stop, wrong = str(folder / "run.json"), threading.Event(), []
    write_json(path, {"n": 0, "questions": ["q"] * 3000})

    def write(who):
        n = 0
        while not stop.is_set():
            n += 1
            write_json(path, {"n": n, "who": who, "questions": ["q"] * 3000})

    writers = [threading.Thread(target=write, args=(who,)) for who in range(2)]
    for writer in writers:
        writer.start()
    began = time.monotonic()
    try:
        for _ in range(150):
            if len(read_json(path)["questions"]) != 3000:
                wrong.append("short")
    finally:
        stop.set()
        for writer in writers:
            writer.join()
    assert not wrong and os.listdir(folder) == ["run.json"], "no temporary left behind"
    assert time.monotonic() - began < 40, "they take turns: getting in each other's way it took over a minute, and failed (2026-12-31)"


def test_a_line_still_being_written_is_left_for_the_next_reading(tmp_path):
    path = tmp_path / "results.jsonl"
    path.write_text('{"path": "a"}\n{"path": "b', encoding="utf-8")
    assert a._jsonl(str(path)) == [{"path": "a"}]


def test_a_refusal_for_credit_is_said_in_plain_words_not_as_the_providers_error():
    """Blind tester, 2026-12-29: the page showed "Error code: 400 - {...request_id...}", three times over."""
    import anthropic
    import httpx
    from agents.run_status import reason_in_words
    refused = anthropic.BadRequestError("Error code: 400 - credit balance is too low, request_id req_1", body=None, response=httpx.Response(
        400, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")))
    said = reason_in_words(refused)
    assert "out of credit" in said and "400" not in said and "req_1" not in said
    assert reason_in_words(RuntimeError("Error: STACK did not answer.")) == "STACK did not answer."


def test_a_coefficient_printed_is_said_so_a_teacher_understands():
    said = a.plain_words("question text: a coefficient 0 or ±1 printed: `2x+1x`")
    assert said == "the question text prints a coefficient 1 or 0 that should not show: `2x+1x`"


def test_the_question_opens_on_the_variant_where_the_problem_was_seen():
    assert runs._seed_of("Variant 4021, question text: a sign written twice: `+-3`.") == 4021
    assert runs._seed_of("The model answers don't get full marks: variant 7: prt1 0") == 7 and runs._seed_of("no worked solution") is None


def test_the_saved_report_says_what_did_not_finish(bank, monkeypatch):
    def refuse(*_):
        raise a.AnalyzeError("No key for this one.")
    monkeypatch.setattr(a, "ask_agent", refuse)
    left = reports.page(_ended(runs.begin("Bank", ai=True))).split("Not in this report")[1]
    assert "what is missing" in left and "STACK's check" not in left
    whole = _ended(runs.begin("Bank"))
    assert "Not in this report" not in reports.page(whole) and "isn't complete" not in whole["conclusion"]


def _view(**given):
    """What the page shows of three questions: one an answer is marked unfairly in, one that could be better, one with nothing."""
    q = lambda path, **more: {"path": path, "name": path.title(), "where": "calculus", "decision": "", "detail": "", "tried": [], **more}
    return {"bank": "B", "only": [], "created": "2026-12-29T10:00", "total": 3, "checked": 3, "unchecked": 0, "running": False, "ai": True,
            "parts": [{"id": "check", "state": "done"}, {"id": "reading", "state": "done"}], "groups": [], "missing": [],
            "counts": {"fix": 0, "doubt": 1, "better": 1, "fixed": 0, "fine": 1}, "level_of": {"limit": "doubt", "sum": "better"},
            "questions": [{**q(p), "checked": True} for p in ("sum", "square", "limit")],
            "findings": [{"title": "A wrong answer gets full marks", "level": "doubt", "questions": [q("limit", tried=[
                {"typed": r"\(\frac{2x}{x}\)", "said": "wrong", "why": "<b>GENERALFEEDBACK</b> says 2, prt1 node 0 doesn't", "full": 3, "variants": 3, "invalid": False}])]},
                {"title": "A wrong answer gets no feedback", "level": "better", "questions": [q("sum"), q("limit")]}], **given}


def test_the_report_has_a_line_for_each_question_the_worst_first_in_plain_words():
    """T05, 2026-12-29: a head of department couldn't forward it: jargon, and no line saying how each question stands."""
    rows = reports.standing(_view())
    assert [(r["name"], r["level"]) for r in rows] == [("Limit", "doubt"), ("Sum", "better"), ("Square", "fine")]
    assert rows[0]["why"] == ["A wrong answer gets full marks. “(2x)/x” gets full marks, and the AI says it is wrong: worked solution says 2, check 1 of the marking doesn't"]
    page = reports.page(_view())
    assert "GENERALFEEDBACK" not in page and "frac" not in page and page.index("In short") < page.index("How each question stands") < page.index("<td>Limit")


def test_the_conclusion_can_be_pasted_as_it_is():
    said = reports.conclusion(_view())
    assert "3 questions of B were checked on 29 December 2026" in said and "None is broken." in said and "a teacher should look: Limit." in said
    assert "isn't complete" in reports.conclusion(_view(running=True)) and "\n" not in said
    assert reports.conclusion(_view(checked=0)) == ""


def test_a_name_with_markup_is_shown_not_run():
    view = _view(bank="<script>x</script>")
    assert "<script>" not in reports.page(view)


def test_a_broken_rule_is_said_as_a_fault_not_as_praise():
    assert runs._title({"kind": "teaching: worked solution follows the variant; feedback names the mistake"}) == \
        "No worked solution that follows the variant; the feedback doesn't name the mistake"


def test_a_detail_is_said_without_tags_or_the_readers_mark():
    assert reports.everyday('scored 2: "<p>Solve</p>" leaves 1 < x > 0 alone..') == '"Solve" leaves 1 < x > 0 alone.'


def test_the_same_gap_with_an_example_after_it_is_listed_once():
    assert runs._much_alike("Factorise a quadratic into two linear factors", "Factorise a quadratic. Write x^2+5x+6 as a product of two brackets.")
    assert not runs._much_alike("Find the slope of a tangent", "Integrate a polynomial. Find the slope too.")


def _many_variants(bank, names=("q1", "q2", "q3"), n=30):
    seeds = "".join(f"<deployedseed>{k}</deployedseed>" for k in range(1, n + 1))
    for name in names:
        path = bank / "b" / "questions" / "U1" / name / f"{name}.xml"
        path.write_text(XML.replace("</question>", seeds + "</question>", 1), encoding="utf-8")


def _passes(xml, client, root, say=None):
    client.test(xml)
    return SimpleNamespace(check_result=SimpleNamespace(passed=True, messages=[], connection_error=""), warnings=[], observation=SimpleNamespace(problems=[]))


def test_it_tries_two_variants_and_offers_the_others_with_their_time(bank, monkeypatch):
    """47 minutes for 28 questions on IDEMS's server, and ten variants were still a lot (Michele, 2026-12-31)."""
    _many_variants(bank)
    calls = []
    monkeypatch.setattr("agents.stack_api_client.StackApiClient._post", lambda self, *_, **__: (calls.append(1), ({"results": {}}, None))[1])
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _passes)
    monkeypatch.setattr(runs, "_client", lambda: __import__("agents.stack_api_client", fromlist=["x"]).StackApiClient(base_url="https://stack.example.org"))
    shown = _ended(runs.begin("Bank"))
    assert len(calls) == 3 * 2 and shown["more"] == {"questions": 3, "tried": 2, "minutes": shown["more"]["minutes"]}
    # What 28 questions took there: 23 s each on the first few variants, 41 minutes on all thirty.
    folder, info = a._load(shown["run"])
    slow = {q["path"]: {"path": q["path"], "level": 0, "first_look": True, "seconds": 23.0, "asked": 4} for q in info["questions"]}
    assert 3 <= runs._more(info, slow)["minutes"] <= 7
    # Answered from what was known, a question says nothing of how long STACK takes.
    quick = {path: {**r, "seconds": 0.1, "asked": 0} for path, r in slow.items()}
    assert runs._more(info, quick)["minutes"] >= 3
    runs.go(shown["run"], every=True)
    shown = _ended(shown["run"])
    assert len(calls) == 3 * (2 + 30) and shown["more"] is None and shown["parts"][-1]["id"] == "variants"
    # How it went is said where the offer was (T05): it only went away.
    assert shown["all_tried"]["questions"] == 3 and shown["all_tried"]["variants"] >= 3 * 30 and shown["all_tried"]["wrong"] == 0


def test_a_question_with_three_variants_is_tried_on_the_three(bank, monkeypatch):
    """Two were tried and the third was asked about: a click for one variant (T24, 2026-12-31)."""
    _many_variants(bank, n=3)
    monkeypatch.setattr("agents.stack_api_client.StackApiClient._post", lambda self, *_, **__: ({"results": {}}, None))
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _passes)
    monkeypatch.setattr(runs, "_client", lambda: __import__("agents.stack_api_client", fromlist=["x"]).StackApiClient(base_url="https://stack.example.org"))
    assert _ended(runs.begin("Bank"))["more"] is None


def test_a_random_question_with_no_variant_of_its_own_counts_the_ones_it_was_tried_on(tmp_path, monkeypatch):
    """"Every random variant was tried: 0" (T48, 2026-12-31): such a question is tried on seeds of our own."""
    path = tmp_path / "q.xml"
    path.write_text("<quiz><question type=\"stack\"><questionvariables><text>a: rand(9);</text></questionvariables></question></quiz>", encoding="utf-8")
    monkeypatch.setattr(runs.bank_analysis, "left_to_try", lambda info, results: [])
    info = {"questions": [{"path": "q", "xml": str(path)}]}
    said = runs._all_tried(info, {"every": True}, {"q": {"path": "q", "level": 0, "all_variants": True}})
    assert said["questions"] == 1 and said["variants"] > 1


def test_a_server_that_stops_answering_never_writes_over_what_was_found(bank, monkeypatch):
    _many_variants(bank)
    calls = []

    def post(self, *_, **__):
        calls.append(1)
        return ({"results": {}}, None) if len(calls) <= 3 * a.FIRST_LOOK else (None, "Could not reach the STACK API at x: Connection aborted.")
    monkeypatch.setattr("agents.stack_api_client.StackApiClient._post", post)
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _passes)   # says "fine" though nothing was tried
    monkeypatch.setattr(a, "default_workers", lambda *_: 2)
    run = _ended(runs.begin("Bank"))["run"]
    runs.go(run, every=True)
    shown = _ended(run)
    assert shown["parts"][-1]["state"] == runs.FAILED and "stopped answering" in shown["parts"][-1]["said"]
    assert shown["unchecked"] == 0 and shown["variants_left"] == 3, "the first look's results hold"


def test_an_old_run_where_no_answer_was_written_over_a_result_reads_well_again(tmp_path):
    rows = [{"path": "q", "level": 1.5, "first_look": True}, {"path": "q", "level": -1}, {"path": "p", "level": -1}]
    (tmp_path / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert {p: r["level"] for p, r in a._results(str(tmp_path)).items()} == {"q": 1.5, "p": -1}
