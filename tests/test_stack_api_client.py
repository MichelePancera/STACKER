"""
agents/stack_api_client.py's check_question() message-building — in
particular _as_dict(), added 2026-07-20 after a real crash at the end of a
live Planner run: "The pipeline crashed: 'list' object has no attribute
'items'".

Root cause: STACK-API is a PHP service, and PHP's json_encode cannot tell
an empty associative array from an empty list — both serialize as `[]`.
Planner's placeholder "trivial" qtest (checked right before Reviewer writes
the real PRT/qtest logic — see PROJECT_LOG.md) is exactly the case where a
seed's test-case outcomes, or a PRT's own outcomes, are empty, so STACK-API
returns them as `[]` instead of `{}`. dict.get(key, {}) does not catch
this: the key IS present, just holding a list, so calling .items() on it
crashes. These tests replay that exact response shape.
"""

from agents.stack_api_client import StackApiClient


class _FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload


def _client_with_fake_post(monkeypatch, render_payload, test_payload):
    client = StackApiClient(base_url="http://fake-stack-api")

    def fake_post(url, json, timeout):
        route = url.rsplit("/", 1)[-1]
        payload = render_payload if route == "render" else test_payload
        return _FakeResponse(payload)

    monkeypatch.setattr("agents.stack_api_client.requests.post", fake_post)
    return client


def test_check_question_survives_php_style_empty_list_outcomes(monkeypatch):
    """
    A failed seed whose per-testcase "outcomes" came back as `[]` (PHP's
    empty-array encoding) must not crash — it should just contribute no
    per-testcase detail messages.
    """
    render_payload = {"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""}
    test_payload = {
        "results": {
            "1": {"fails": 1, "messages": "1 failed", "outcomes": []},
        },
    }
    client = _client_with_fake_post(monkeypatch, render_payload, test_payload)

    result = client.check_question("<quiz><question type=\"stack\"></question></quiz>")

    assert result.passed is False
    assert result.messages == ["Seed 1: 1 test case(s) failed — 1 failed"]


def test_check_question_survives_php_style_empty_list_inputs_and_prt_outcomes(monkeypatch):
    """
    Same PHP quirk one level deeper: a failed, named testcase whose own
    "inputs" and "outcomes" both came back as `[]` (e.g. a PRT with no
    nodes yet, or no inputs recorded) must not crash either.
    """
    render_payload = {"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""}
    test_payload = {
        "results": {
            "1": {
                "fails": 1,
                "messages": "1 failed",
                "outcomes": {
                    "1": {"passed": False, "inputs": [], "outcomes": []},
                },
            },
        },
    }
    client = _client_with_fake_post(monkeypatch, render_payload, test_payload)

    result = client.check_question("<quiz><question type=\"stack\"></question></quiz>")

    assert result.passed is False
    # The severity split (2026-08-13) added the explicit fail-closed line: a
    # failed case with no attributable per-PRT mismatch must say so rather
    # than fail silently — but it must still FAIL.
    assert result.messages[0] == "Seed 1: 1 test case(s) failed — 1 failed"
    assert any("no per-PRT mismatch to attribute" in m for m in result.messages)


def test_check_question_fails_closed_on_isupgradeerror(monkeypatch):
    """
    Regression (2026-07-26): a question containing Moodle [[lang]] multilang
    blocks makes this STACK API return isupgradeerror + an EMPTY results
    array — the qtests never run. That must report passed=False, not the
    silent passed=True the old loop-finds-no-failures logic produced (which
    left the whole bilingual linear-algebra bank's qtests unverified). The
    trigger was found on 2026-10-02 (see the test below); the guard stays
    for every other STACK warning.
    """
    render_payload = {"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""}
    test_payload = {
        "results": [],
        "isupgradeerror": True,
        "messages": "<i></i>There are potential language problems in your question.",
    }
    client = _client_with_fake_post(monkeypatch, render_payload, test_payload)

    xml = "<quiz><question type=\"stack\"><qtest><testcase>1</testcase></qtest></question></quiz>"
    result = client.check_question(xml)

    assert result.passed is False
    assert any("upgrade/validation error" in m for m in result.messages)
    assert any("language problems" in m for m in result.messages)


def test_check_question_fails_when_qtests_declared_but_no_results(monkeypatch):
    """
    Regression (2026-07-26): even without isupgradeerror, a question that
    declares <qtest> cases but comes back with zero executed results means
    the tests did not run — it must not read as "All checks passed."
    """
    render_payload = {"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""}
    test_payload = {"results": {}}
    client = _client_with_fake_post(monkeypatch, render_payload, test_payload)

    xml = "<quiz><question type=\"stack\"><qtest><testcase>1</testcase></qtest></question></quiz>"
    result = client.check_question(xml)

    assert result.passed is False
    assert any("zero test results" in m for m in result.messages)


def test_check_question_passes_when_no_qtests_and_no_results(monkeypatch):
    """
    Complement to the two guards above: a question that declares NO qtests
    legitimately produces no results, and must still pass on a clean render
    (the guards must not turn every test-less question into a failure).
    """
    render_payload = {"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""}
    test_payload = {"results": {}}
    client = _client_with_fake_post(monkeypatch, render_payload, test_payload)

    xml = "<quiz><question type=\"stack\"><questiontext><text>ok</text></questiontext></question></quiz>"
    result = client.check_question(xml)

    assert result.passed is True
    assert result.messages == ["All checks passed."]


# --- a missing <specificfeedback> no longer blocks the tests (2026-10-02) ---

_BILINGUAL_XML = (
    "<quiz><question type=\"stack\"><questiontext><text><![CDATA["
    "[[lang code='it']]<p>Calcola.</p>[[/lang]]"
    "[[lang code='en,other']]<p>Calculate.</p>[[/lang]]"
    "<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>"
    "]]></text></questiontext>"
    "<prt><name>prt_ans1</name><node><name>0</name><sans>ans1</sans><tans>ta1</tans>"
    "<trueanswernote>T</trueanswernote><falseanswernote>F</falseanswernote></node></prt>"
    "<qtest><testcase>1</testcase></qtest></question></quiz>"
)


def test_a_bilingual_question_without_specificfeedback_is_tested(monkeypatch):
    """
    Regression (2026-10-02 UI run): with no <specificfeedback> the API
    inserts [[feedback:prt1]]; our PRT is prt_ans1, so that tag is
    untranslated text, and on a [[lang]] question the language warning made
    /test skip every test. The check now sends an explicit blank one, and
    the languages themselves go through untouched.
    """
    sent = {}
    passing = {"results": {"1": {"fails": 0, "outcomes": {"1": {"passed": True}}}}}
    skipped = {"results": [], "isupgradeerror": True,
               "messages": "There are potential language problems in your question."}

    def fake_post(url, json, timeout):
        # Mimics api/util/StackQuestionLoader.php + validate_warnings().
        route = url.rsplit("/", 1)[-1]
        xml = json["questionDefinition"]
        sent[route] = xml
        if route == "render":
            return _FakeResponse({"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""})
        return _FakeResponse(skipped if "<specificfeedback" not in xml else passing)

    monkeypatch.setattr("agents.stack_api_client.requests.post", fake_post)

    result = StackApiClient(base_url="http://fake-stack-api").check_question(_BILINGUAL_XML)

    assert result.passed is True, result.messages
    for route in ("render", "test"):
        assert '<specificfeedback format="html">' in sent[route]
        assert "[[feedback:prt1]]" not in sent[route]
        assert "[[lang code='en,other']]" in sent[route]


def test_check_question_still_reports_real_prt_mismatch_details(monkeypatch):
    """
    Guards against _as_dict() being so defensive it silently swallows real
    dict-shaped outcome data too — the normal (non-PHP-empty-array) case
    must still surface per-PRT mismatch detail.
    """
    render_payload = {"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""}
    test_payload = {
        "results": {
            "1": {
                "fails": 1,
                "messages": "1 failed",
                "outcomes": {
                    "1": {
                        "passed": False,
                        "inputs": {
                            "ans1": {"inputentered": "x+1", "inputstatus": "valid"},
                        },
                        "outcomes": {
                            "prt1": {
                                "score": 0, "expectedscore": 1,
                                "penalty": 0, "expectedpenalty": 0,
                                "answernote": "prt1-1-F", "expectedanswernote": "prt1-1-T",
                            },
                        },
                    },
                },
            },
        },
    }
    client = _client_with_fake_post(monkeypatch, render_payload, test_payload)

    result = client.check_question("<quiz><question type=\"stack\"></question></quiz>")

    assert result.passed is False
    assert any("input 'ans1'" in m and "x+1" in m for m in result.messages)
    assert any("PRT 'prt1'" in m and "expected 1" in m for m in result.messages)


# --- The qtest severity split (2026-08-13) ------------------------------------
# A failed test case only blocks the build if its failure indicts the question:
# a FULL-marks assertion that didn't earn full marks. Everything else becomes a
# QtestObservation for the Planner review. See PROJECT_LOG.md 2026-08-13 and
# the step-0 spike findings the rules below encode.


def _test_payload_one_case(prt_outcome, inputs=None, fails=1):
    """One seed, one failed case, one PRT outcome — the minimal shape."""
    return {
        "results": {
            "1": {
                "fails": fails,
                "messages": f"{fails} failed",
                "outcomes": {
                    "2": {
                        "passed": False,
                        "inputs": inputs if inputs is not None else {
                            "ans1": {"inputentered": "x+1", "inputstatus": "Score"},
                        },
                        "outcomes": {"prt1": prt_outcome},
                    },
                },
            },
        },
    }


_RENDER_OK = {"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""}


def test_sub_full_marks_mismatch_becomes_observation_not_failure(monkeypatch):
    """
    THE core rule: a wrong-answer case (expected score 0) whose penalty/note
    differed does NOT fail the check — it comes back as an observation, and
    the engine's own seed-level `fails` count is ignored (it counts this
    mismatch too). Disabling the classifier fails exactly this test.
    """
    payload = _test_payload_one_case({
        "score": 0, "expectedscore": 0,
        "penalty": 0.1, "expectedpenalty": 0,
        "answernote": "prt1-1-F | prt1-2-T", "expectedanswernote": "prt1-2-T",
        "reason": " (Penalty)",
    })
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)

    result = client.check_question("<quiz><question type=\"stack\"><qtest><testcase>2</testcase></qtest></question></quiz>")

    assert result.passed is True
    assert len(result.observations) == 1
    observation = result.observations[0]
    assert observation.testcase == "2"
    assert observation.prt_name == "prt1"
    assert observation.observed_penalty == "0.1"
    assert observation.invalid is False
    assert "x+1" in observation.entered
    assert any("observation(s) recorded" in m for m in result.messages)


def test_an_observation_carries_its_tests_own_description(monkeypatch):
    """
    The walk round (2026-10-30): the review card asked a teacher to judge
    "ev(expand(ta1), simp)"; the test's own description ("The expanded form
    ...") says it in words, so it travels with the observation (not into
    describe(), which the Planner and the Author read).
    """
    payload = _test_payload_one_case({
        "score": 1, "expectedscore": 0, "penalty": 0, "expectedpenalty": 0,
        "answernote": "prt1-1-T", "expectedanswernote": "prt1-1-F",
    })
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)
    xml = ('<quiz><question type="stack">'
           "<qtest><testcase>1</testcase><description>Right answer</description></qtest>"
           "<qtest><testcase>2</testcase><description><![CDATA[The expanded form\n (right value, <b>not</b> factorised)]]>"
           "</description></qtest></question></quiz>")

    observation = client.check_question(xml).observations[0]

    assert observation.description == "The expanded form (right value, not factorised)"
    assert "expanded form" not in observation.describe(), "the agents' line is unchanged"
    from agents.stack_api_client import qtest_descriptions
    assert qtest_descriptions(xml) == {"1": "Right answer", "2": "The expanded form (right value, not factorised)"}
    assert qtest_descriptions("<qtest><testcase>3</testcase></qtest>") == {"3": ""}


def test_full_marks_mismatch_still_blocks(monkeypatch):
    """
    The other half of the criterion: a case asserting FULL marks that didn't
    get them indicts the question and fails the check exactly as before.
    """
    payload = _test_payload_one_case({
        "score": 0, "expectedscore": 1,
        "penalty": 0.1, "expectedpenalty": 0,
        "answernote": "prt1-1-F", "expectedanswernote": "prt1-1-T",
    })
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)

    result = client.check_question("<quiz><question type=\"stack\"></question></quiz>")

    assert result.passed is False
    assert result.observations == []
    assert any("PRT 'prt1'" in m for m in result.messages)


def test_full_marks_case_invalid_input_blocks(monkeypatch):
    """
    The correct answer coming back INVALID (score None) is the question
    broken at the input layer — blocking, never an observation.
    """
    payload = _test_payload_one_case(
        {
            "score": None, "expectedscore": 1,
            "penalty": None, "expectedpenalty": 0,
            "answernote": "", "expectedanswernote": "prt1-1-T",
        },
        inputs={"ans1": {"inputentered": "2x", "inputstatus": "Invalid", "errors": "missing * characters"}},
    )
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)

    result = client.check_question("<quiz><question type=\"stack\"></question></quiz>")

    assert result.passed is False
    assert result.observations == []


def test_sub_full_invalid_input_is_an_invalid_observation(monkeypatch):
    """
    A wrong-answer probe whose value the input rejects: an observation
    flagged invalid — there is no outcome to adopt, and its describe() says
    so (the review executor refuses 'intended' on these).
    """
    payload = _test_payload_one_case(
        {
            "score": None, "expectedscore": 0,
            "penalty": None, "expectedpenalty": 0,
            "answernote": "", "expectedanswernote": "prt1-1-F",
        },
        inputs={"ans1": {"inputentered": "2x", "inputstatus": "Invalid", "errors": "missing * characters"}},
    )
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)

    result = client.check_question("<quiz><question type=\"stack\"><qtest><testcase>2</testcase></qtest></question></quiz>")

    assert result.passed is True
    assert len(result.observations) == 1
    assert result.observations[0].invalid is True
    assert result.observations[0].observed_score is None
    assert "INVALID" in result.observations[0].describe()


def test_full_marks_earned_but_different_note_is_an_observation(monkeypatch):
    """
    Expected full marks, GOT full marks, but via a different branch than
    asserted: the grading gives the right answer full credit, so the
    question is not indicted — observation, not failure.
    """
    payload = _test_payload_one_case({
        "score": 1, "expectedscore": 1,
        "penalty": 0, "expectedpenalty": 0,
        "answernote": "prt1-2-T", "expectedanswernote": "prt1-1-T",
        "reason": " (Answer note)",
    })
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)

    result = client.check_question("<quiz><question type=\"stack\"><qtest><testcase>2</testcase></qtest></question></quiz>")

    assert result.passed is True
    assert len(result.observations) == 1


def test_mixed_case_blocking_prt_fails_and_observation_prt_still_recorded(monkeypatch):
    """
    One failed case, two PRTs: a full-marks miss on one (blocking) and a
    sub-full mismatch on the other (observation). The check fails AND the
    observation is still carried — the review of the failure sees both.
    """
    payload = {
        "results": {
            "1": {
                "fails": 1,
                "messages": "1 failed",
                "outcomes": {
                    "1": {
                        "passed": False,
                        "inputs": {"ans1": {"inputentered": "v", "inputstatus": "Score"}},
                        "outcomes": {
                            "prt1": {
                                "score": 0, "expectedscore": 1,
                                "penalty": 0.1, "expectedpenalty": 0,
                                "answernote": "prt1-1-F", "expectedanswernote": "prt1-1-T",
                            },
                            "prt2": {
                                "score": 0, "expectedscore": 0,
                                "penalty": 0.1, "expectedpenalty": 0,
                                "answernote": "prt2-1-F", "expectedanswernote": "prt2-1-F",
                            },
                        },
                    },
                },
            },
        },
    }
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)

    result = client.check_question("<quiz><question type=\"stack\"></question></quiz>")

    assert result.passed is False
    assert any("PRT 'prt1'" in m for m in result.messages)
    assert len(result.observations) == 1
    assert result.observations[0].prt_name == "prt2"


def test_matched_prt_in_failed_case_is_not_reported(monkeypatch):
    """
    A two-PRT case that failed on one PRT only: the PRT whose outcome
    matched its expectation (note by CONTAINMENT — the engine reports the
    full traversed path) contributes neither a message nor an observation.
    """
    payload = {
        "results": {
            "1": {
                "fails": 1,
                "messages": "1 failed",
                "outcomes": {
                    "1": {
                        "passed": False,
                        "inputs": {"ans1": {"inputentered": "v", "inputstatus": "Score"}},
                        "outcomes": {
                            "prt_matched": {
                                "score": 0, "expectedscore": 0,
                                "penalty": 0.1, "expectedpenalty": 0.1,
                                "answernote": "prt_matched-1-F | prt_matched-2-T",
                                "expectedanswernote": "prt_matched-2-T",
                            },
                            "prt_wrong": {
                                "score": 0, "expectedscore": 1,
                                "penalty": 0.1, "expectedpenalty": 0,
                                "answernote": "prt_wrong-1-F", "expectedanswernote": "prt_wrong-1-T",
                            },
                        },
                    },
                },
            },
        },
    }
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)

    result = client.check_question("<quiz><question type=\"stack\"></question></quiz>")

    assert result.passed is False
    assert result.observations == []
    assert not any("prt_matched" in m for m in result.messages)


# --- Re-running a failed test case alone (2026-09-30) -------------------------
# STACK's test runner can leak one test case's result into another: on U07.10
# of the linear-algebra bank, test case 1 (the correct value) failed on 8 of
# 60 seeds while test case 4 was also in the question, and passed on every
# seed on its own — and a real /grade of the same answer scored 1 on all 60.
# Michele's rule: a failure that disappears when the test runs alone counts
# as passed and shows the user nothing negative.

_TWO_TESTS_XML = (
    "<quiz><question type=\"stack\">"
    "<qtest><testcase>1</testcase><description>right</description></qtest>"
    "<qtest><testcase>4</testcase><description>wrong</description></qtest>"
    "<deployedseed>11</deployedseed><deployedseed>22</deployedseed>"
    "</question></quiz>"
)

_FULL_MARKS_FAILED = {
    "score": 0, "expectedscore": 1,
    "penalty": 0.1, "expectedpenalty": 0,
    "answernote": "prt1-1-F", "expectedanswernote": "prt1-1-T",
}


def _seed_with_case_1(passed):
    """One seed's result where test case 1 either passed or failed at full marks."""
    return {
        "fails": 0 if passed else 1,
        "messages": "",
        "outcomes": {
            "1": {
                "passed": passed,
                "inputs": {"ans1": {"inputentered": "3", "inputstatus": "Score"}},
                "outcomes": {"prt1": {} if passed else _FULL_MARKS_FAILED},
            },
        },
    }


def _client_with_rerun(monkeypatch, alone_result):
    """
    A fake API whose full run fails test case 1 on seed 22 only, and whose
    re-run (recognised by having one <qtest> left) answers `alone_result` —
    a payload, or a string meaning "the API returned this error". Every
    /test request body is recorded, so a test can see what was re-run.
    """
    client = StackApiClient(base_url="http://fake-stack-api")
    sent = []
    full_run = {"results": {"11": _seed_with_case_1(True), "22": _seed_with_case_1(False)}}

    def fake_post(url, json, timeout):
        route = url.rsplit("/", 1)[-1]
        if route == "render":
            return _FakeResponse(_RENDER_OK)
        sent.append(json["questionDefinition"])
        if json["questionDefinition"].count("<qtest>") > 1:
            return _FakeResponse(full_run)
        if isinstance(alone_result, str):
            return _FakeResponse({"message": alone_result}, status_code=500)
        return _FakeResponse(alone_result)

    monkeypatch.setattr("agents.stack_api_client.requests.post", fake_post)
    return client, sent


def test_failure_that_passes_alone_counts_as_passed_silently(monkeypatch):
    """The U07.10 case: passed, and not one word about the failure."""
    client, sent = _client_with_rerun(monkeypatch, {"results": {"22": _seed_with_case_1(True)}})

    result = client.check_question(_TWO_TESTS_XML)

    assert result.passed is True
    assert result.messages == ["All checks passed."]
    # The re-run held only test case 1, on only the seed it failed on (the full run is one call per seed).
    reruns = [body for body in sent if body.count("<qtest>") == 1]
    assert len(reruns) == 1
    rerun = reruns[0]
    assert "<testcase>1</testcase>" in rerun
    assert "<deployedseed>22</deployedseed>" in rerun
    assert "<deployedseed>11</deployedseed>" not in rerun


def test_failure_that_also_fails_alone_still_blocks(monkeypatch):
    """A real failure fails alone too — reported exactly as before."""
    client, _ = _client_with_rerun(monkeypatch, {"results": {"22": _seed_with_case_1(False)}})

    result = client.check_question(_TWO_TESTS_XML)

    assert result.passed is False
    assert result.messages[0].startswith("Seed 22: 1 test case(s) failed")
    assert any("PRT 'prt1'" in m and "expected 1" in m for m in result.messages)


def test_failed_rerun_leaves_the_failure_standing(monkeypatch):
    """Fail closed: if the re-run itself errors, the original failure stays."""
    client, _ = _client_with_rerun(monkeypatch, "engine exploded")

    result = client.check_question(_TWO_TESTS_XML)

    assert result.passed is False
    assert any("PRT 'prt1'" in m for m in result.messages)


def test_rerun_missing_the_seed_leaves_the_failure_standing(monkeypatch):
    """Fail closed: a re-run that says nothing about the failed seed proves nothing."""
    client, _ = _client_with_rerun(monkeypatch, {"results": {}})

    result = client.check_question(_TWO_TESTS_XML)

    assert result.passed is False


def test_a_stack_api_that_is_not_running_is_told_apart_and_looked_at_once_in_a_while(monkeypatch):
    """Regression (Michele, 2026-10-07): with Docker off, the preview blamed the question
    ("STACK couldn't render this variant"), because in the browser no server and a rejected
    question fail alike. The server-side look tells them apart."""
    import requests

    from agents import stack_api_client
    from agents.stack_api_client import StackApiClient, stack_api_reachable

    looks = []

    def refused(url, **kwargs):
        looks.append(url)
        raise requests.exceptions.ConnectionError("refused")

    monkeypatch.setattr(stack_api_client, "_REACHABILITY", {})
    monkeypatch.setattr(stack_api_client.requests, "get", refused)
    client = StackApiClient(base_url="http://localhost:3999")
    assert stack_api_reachable(client) is False
    assert stack_api_reachable(client) is False and len(looks) == 1, "looked at once per few seconds"
    monkeypatch.setattr(stack_api_client.requests, "get", lambda url, **kwargs: object())
    assert client.is_reachable() is True, "any answer counts: the API redirects its root"
    assert stack_api_reachable(client, max_age_seconds=0) is True


# --- Long question tests, split (2026-10-08, desktop steps 1 and 3) ----------------------

import re  # noqa: E402
import threading  # noqa: E402

import pytest  # noqa: E402

from agents import stack_api_client  # noqa: E402


def _question(seeds, cases):
    """Just what /test's splitting reads: deployed seeds and test cases."""
    return ("<question>" + "".join(f"<deployedseed>{s}</deployedseed>" for s in seeds)
            + "".join(f"<qtest><testcase>{c}</testcase></qtest>" for c in range(1, cases + 1)) + "</question>")


def _recording_test_server(monkeypatch, reply_for=None):
    """A fake /test that answers each call with a passing result for every seed it was sent, and records the calls."""
    calls, lock = [], threading.Lock()

    def fake_post(url, json, timeout):
        xml = json["questionDefinition"]
        seeds = re.findall(r"<deployedseed>(\d+)</deployedseed>", xml)
        cases = re.findall(r"<testcase>(\d+)</testcase>", xml)
        with lock:
            calls.append({"seeds": seeds, "cases": cases, "timeout": timeout})
        if reply_for:
            return _FakeResponse(*reply_for(seeds))
        return _FakeResponse({"isupgradeerror": False, "messages": "",
                              "results": {s: {"fails": 0, "outcomes": {c: {"passed": True} for c in cases}} for s in seeds}})

    monkeypatch.setattr("agents.stack_api_client.requests.post", fake_post)
    return calls


def test_a_question_with_one_seed_is_tested_in_one_call(monkeypatch):
    calls = _recording_test_server(monkeypatch)
    data, error = StackApiClient(base_url="http://fake").test(_question(["1"], 5))
    assert error is None
    assert len(calls) == 1
    assert set(data["results"]) == {"1"}


def test_a_long_question_is_tested_one_seed_per_call_and_the_replies_merged(monkeypatch):
    """U4.10's shape: 240 checks took 55 s locally, past this client's 30 s and IDEMS's 60 s cut-off."""
    seeds = [str(s) for s in range(101, 125)]          # 24 seeds x 10 cases = 240 checks
    calls = _recording_test_server(monkeypatch)

    data, error = StackApiClient(base_url="http://fake").test(_question(seeds, 10))

    assert error is None
    assert len(calls) == 24                             # one seed per call
    assert sorted(s for call in calls for s in call["seeds"]) == seeds   # every seed once
    assert all(len(call["cases"]) == 10 for call in calls)               # every case on each seed
    assert all(call["timeout"] >= stack_api_client.TEST_TIMEOUT_SECONDS for call in calls)
    assert sorted(data["results"]) == seeds
    assert data["isupgradeerror"] is False


@pytest.mark.parametrize("input_type", ["matrix", "algebraic", "numerical"])
def test_several_seeds_are_never_sent_in_one_call(monkeypatch, input_type):
    """
    Regression, 2026-11-24: a /test request with several seeds tests only the first seed's variant (for
    every input type; on 2026-11-03 it had been seen, and fixed, for matrix inputs only).
    """
    calls = _recording_test_server(monkeypatch)
    question = _question(["1", "2", "3"], 2).replace(
        "<question>", f"<question><input><name>ans1</name><type>{input_type}</type></input>")

    data, error = StackApiClient(base_url="http://fake").test(question)

    assert error is None
    assert sorted(call["seeds"] for call in calls) == [["1"], ["2"], ["3"]]
    assert sorted(data["results"]) == ["1", "2", "3"]


def test_one_group_failing_fails_the_whole_test_run(monkeypatch):
    def reply_for(seeds):
        if "103" in seeds:
            return {"message": "An Error occured while processing the question"}, 500
        return {"results": {s: {"fails": 0, "outcomes": {}} for s in seeds}}, 200

    _recording_test_server(monkeypatch, reply_for)
    data, error = StackApiClient(base_url="http://fake").test(_question(["101", "102", "103", "104"], 10))
    assert data is None
    assert error == "An Error occured while processing the question"


def test_an_upgrade_error_in_any_group_is_kept(monkeypatch):
    """check_question fails closed on isupgradeerror (2026-07-26): a split must not hide it."""
    def reply_for(seeds):
        bad = "104" in seeds
        return {"isupgradeerror": bad, "messages": "Missing translation" if bad else "",
                "results": {} if bad else {s: {"fails": 0, "outcomes": {}} for s in seeds}}, 200

    _recording_test_server(monkeypatch, reply_for)
    data, error = StackApiClient(base_url="http://fake").test(_question(["101", "102", "103", "104"], 10))
    assert error is None
    assert data["isupgradeerror"] is True
    assert data["messages"] == "Missing translation"


# --- Several variants when none is deployed (Michele, 2026-10-13) ------------------------

_RANDOMISED_NO_SEEDS = (
    "<quiz><question type=\"stack\"><questionvariables><text>a: rand(5)+1;</text></questionvariables>"
    "<qtest><testcase>1</testcase></qtest><qtest><testcase>2</testcase></qtest>"
    "</question></quiz>"
)


def test_a_randomised_question_with_no_seeds_is_tested_on_ten_and_any_failing_variant_blocks(monkeypatch):
    """Regression: the 2026-10-12 round checked seed 1 only, so simple_pendulum_period's
    correct answer, scoring 0.5 on some variants, passed the build."""
    rendered, tested = [], []

    def fake_post(url, json, timeout):
        xml = json["questionDefinition"]
        seeds = re.findall(r"<deployedseed>(\d+)</deployedseed>", xml)
        if url.endswith("/render"):
            rendered.append(seeds)
            return _FakeResponse(_RENDER_OK)
        tested.append(seeds)
        # The correct answer fails on seeds 4 to 9, alone too.
        return _FakeResponse({"results": {s: _seed_with_case_1(s not in "456789") for s in seeds}})

    monkeypatch.setattr("agents.stack_api_client.requests.post", fake_post)
    result = StackApiClient(base_url="http://fake").check_question(_RANDOMISED_NO_SEEDS)

    assert rendered == [["1"]], "the render is of one variant"
    # Every check seed is tested in a call of its own (one seed per call: 2026-11-24).
    first_run = sorted(tested[:stack_api_client.CHECK_SEEDS], key=lambda seeds: int(seeds[0]))
    assert first_run == [[str(s)] for s in range(1, stack_api_client.CHECK_SEEDS + 1)]
    assert result.passed is False
    detailed = [m for m in result.messages if "test case(s) failed —" in m]
    brief = [m for m in result.messages if "failed too" in m]
    assert [m.split(":")[0] for m in detailed] == ["Seed 4", "Seed 5", "Seed 6"]
    assert [m.split(":")[0] for m in brief] == ["Seed 7", "Seed 8", "Seed 9"]


def test_check_seeds_leave_deployed_seeds_and_unrandomised_questions_alone():
    from agents.stack_api_client import with_check_seeds

    deployed = _RANDOMISED_NO_SEEDS.replace("</question>", "<deployedseed>7</deployedseed></question>")
    assert with_check_seeds(deployed) == deployed
    fixed = _RANDOMISED_NO_SEEDS.replace("rand(5)+1", "3")
    assert re.findall(r"<deployedseed>(\d+)</deployedseed>", with_check_seeds(fixed)) == ["1"]


# --- STACK's answer-note rule (issue #9, checked live 2026-10-14) ---------

# The route a two-node PRT took for a wrong answer, in the probe of
# 2026-10-14: node 1 false, then node 2 true.
_ROUTE = ["prt1-1-F", "prt1-2-T"]


def test_answer_notes_are_matched_as_stack_4_13_does():
    """
    Each row is a case of the live probe of 2026-10-14 against STACK 4.13
    (local Docker and Edinburgh), with the engine's verdict. Our re-check
    must agree with every one of them.
    """
    from agents.stack_api_client import answer_note_matches
    engine_verdicts = {
        "prt1-2-T": True,                 # the last note: what our qtests write
        "prt1-1-F | prt1-2-T": True,      # the whole route
        "[prt1-1-F | prt1-2-T]": True,    # anchored at both ends
        "prt1-1-F": False,                # not where the tree ended
        "(prt1-1-F)": True,               # open end: the route passes through it
        "()": True,                       # any route
        "prt1-1-T": False,                # a different route
        "NULL": False,                    # a PRT did run
    }
    for expected, verdict in engine_verdicts.items():
        assert answer_note_matches(expected, _ROUTE) is verdict, expected
    assert answer_note_matches("NULL", []) is True      # no PRT ran: the input was invalid
    assert answer_note_matches("prt1-1-F", []) is False
    assert answer_note_matches("", _ROUTE) is False     # STACK refuses an empty expectation


def test_a_note_merely_inside_the_route_is_a_mismatch():
    """
    Regression: the re-check used to accept an expected note found anywhere
    in the route ("prt1-1-F" in "prt1-1-F | prt1-2-T"). STACK compares the
    last note, on 4.12 and 4.13 alike, and fails that case.
    """
    from agents.stack_api_client import _prt_mismatched
    assert _prt_mismatched({
        "score": 0, "expectedscore": 0, "penalty": 0, "expectedpenalty": 0,
        "answernote": "prt1-1-F | prt1-2-T", "expectedanswernote": "prt1-1-F",
    })


def test_the_note_list_of_stack_4_13_1_is_read_when_present():
    from agents.stack_api_client import _prt_mismatched
    outcome = {
        "score": 0, "expectedscore": 0, "penalty": 0, "expectedpenalty": 0,
        "answernote": "garbled", "answernotes": list(_ROUTE), "expectedanswernote": "prt1-2-T",
    }
    assert not _prt_mismatched(outcome)


def test_an_expected_score_or_penalty_of_minus_one_is_not_checked():
    from agents.stack_api_client import _prt_mismatched
    assert not _prt_mismatched({
        "score": 0.5, "expectedscore": -1, "penalty": 0.1, "expectedpenalty": -1,
        "answernote": "prt1-2-T", "expectedanswernote": "prt1-2-T",
    })


def test_a_passing_null_expectation_is_not_a_mismatch():
    """An invalid input, expected as NULL with no score: STACK passes it, and so must the re-check."""
    from agents.stack_api_client import _prt_mismatched
    assert not _prt_mismatched({
        "score": None, "expectedscore": None, "penalty": None, "expectedpenalty": None,
        "answernote": "", "expectedanswernote": "NULL",
    })


def test_a_failed_null_expectation_is_an_observation_not_a_failure(monkeypatch):
    """
    The test expected the input to reject the value, but it was accepted and
    graded. That is for the user to judge (should the box refuse it?), not a
    broken question, so it does not block the build.
    """
    payload = _test_payload_one_case({
        "score": 1, "expectedscore": None,
        "penalty": 0, "expectedpenalty": None,
        "answernote": "prt1-1-T", "expectedanswernote": "NULL",
        "reason": " (Score, Answer note)",
    })
    client = _client_with_fake_post(monkeypatch, _RENDER_OK, payload)

    result = client.check_question("<quiz><question type=\"stack\"><qtest><testcase>2</testcase></qtest></question></quiz>")

    assert result.passed is True
    assert len(result.observations) == 1
    assert result.observations[0].expected_note == "NULL"


def test_a_worked_solution_stack_cannot_show_is_refused():
    """Every test passed and students would have read STACK's error in place of the solution (2026-12-29)."""
    said = stack_api_client._find_leftover_castext({"questionrender": "<p>Fine</p>", "questionsamplesolutiontext":
        '<p>First</p><span class="error">Rendering of text content failed. <b>apply</b>: found u evaluates to 1</span>'})
    assert said == ["STACK can't show the worked solution (general feedback): Rendering of text content failed. apply : found u evaluates to 1"]


def test_leftover_castext_inside_a_jsxgraph_frame_is_refused(monkeypatch):
    """
    /render sends a [[jsxgraph]] block's page apart, in `iframes`; a `{@a@}`
    left inside it was never scanned (log 2026-08-26, Venn; fixed 2026-10-22).
    """
    page = "<html><body><script>var board = JXG.JSXGraph.initBoard('b'); var a = {@a@};</script></body></html>"
    render_payload = {
        "questionrender": "<p>ok</p>", "questionsamplesolutiontext": "",
        "iframes": [["stack-iframe-1", page, "stack-iframe-holder-1", "STACK JSXGraph 1", False, False]],
    }
    client = _client_with_fake_post(monkeypatch, render_payload, {"results": {}})

    result = client.check_question("<quiz><question type=\"stack\"></question></quiz>")

    assert result.passed is False
    assert result.messages[0].startswith(
        "Leftover unevaluated CASText found in 'block 1 drawn in its own frame (e.g. [[jsxgraph]])'"
    )


def test_placeholder_text_a_student_would_read_fails_before_any_call():
    """2026-11-24, from Ben Davies's kit: "TODO" or "lorem ipsum" in what students see. A [[todo]] block in the
    question description (teacher-only), an HTML comment and the Spanish word "todo" are fine."""
    from agents.stack_api_client import _find_placeholder_text
    def question(text, description="", feedback=""):
        return (f'<question type="stack"><questiontext format="html"><text><![CDATA[{text}]]></text></questiontext>'
                f'<questiondescription format="html"><text><![CDATA[{description}]]></text></questiondescription>'
                f'<prt><node><falsefeedback format="html"><text><![CDATA[{feedback}]]></text></falsefeedback></node></prt>'
                f'</question>')
    assert _find_placeholder_text(question("<p>TODO: write the stem</p>"))[0].startswith("Placeholder text in questiontext")
    assert _find_placeholder_text(question("<p>Lorem ipsum dolor</p>"))
    assert _find_placeholder_text(question("<p>ok</p>", feedback="<p>TBC</p>"))[0].startswith("Placeholder text in falsefeedback")
    assert _find_placeholder_text(question("<p>[[todo]]check[[/todo]]</p>"))
    assert _find_placeholder_text(question("<p>Calcula todo</p><!-- TODO later -->",
                                           description="[[todo]]Is 0.1 the right penalty?[[/todo]]")) == []
    client = StackApiClient()
    result = client.check_question('<quiz>' + question("<p>FIXME</p>") + '</quiz>')
    assert not result.passed and "FIXME" in result.messages[0]


def test_stack_s_own_parsons_script_is_not_leftover_castext():
    """2026-11-24 night: STACK 4.13's Parsons script holds `{#stackjson_stringify(steps)#}` in its own error
    message, and the scan of the drawn frames failed every Parsons question on it. A real leftover still fails."""
    from agents.stack_api_client import _find_leftover_castext
    script = ('<script>if (id === false) {stack_js.display_error("The contents of a Parson\'s block must be a '
              'either a JSON of the form {#stackjson_stringify(steps)#}, where steps ...");}</script>')
    assert _find_leftover_castext({"block 1 drawn in its own frame": script}) == []
    assert _find_leftover_castext({"block 1 drawn in its own frame": script + "<p>{@a@}</p>"})


# A FAILED TEST RUN (2026-12-09, the complex-roots question of batch #31): a
# validator made STACK re-run a redraw loop with simplification off, /test hung,
# and the build stopped as "couldn't reach STACK".

_HUNG_QUESTION = ('<quiz><question type="stack"><questionvariables><text>A: 1+rand(4);</text></questionvariables>'
                  '<input><name>ans1</name><tans>ta1</tans><options>validator:validate_ci,checkvars:3</options></input>'
                  '<input><name>ans2</name><tans>ta2</tans><options>feedback:fb_ci</options></input>'
                  '<qtest><testcase>1</testcase></qtest></question></quiz>')


def _client_whose_test_fails(monkeypatch, fails_with, stripped_fails=False):
    """A client whose /render answers and whose /test fails as `fails_with` says ("timeout", "refused" or
    "engine"), unless the question has no validator left (then it passes, or not, by `stripped_fails`).
    Returns the client and the /test bodies it was sent."""
    import requests as real_requests
    client = StackApiClient(base_url="http://fake-stack-api")
    sent = []

    def fake_post(url, json, timeout):
        if url.endswith("/render"):
            return _FakeResponse({"questionrender": "<p>ok</p>", "questionsamplesolutiontext": ""})
        body = json["questionDefinition"]
        sent.append(body)
        if "validator:" not in body and "feedback:" not in body and not stripped_fails:
            return _FakeResponse({"results": {}})
        if fails_with == "timeout":
            raise real_requests.exceptions.ReadTimeout("Read timed out. (read timeout=60)")
        if fails_with == "refused":
            raise real_requests.exceptions.ConnectionError("Connection refused")
        return _FakeResponse({"message": "An Error occured while processing the question"}, status_code=500)

    monkeypatch.setattr("agents.stack_api_client.requests.post", fake_post)
    return client, sent


def test_a_test_run_hung_by_a_validator_goes_back_to_the_author(monkeypatch):
    client, sent = _client_whose_test_fails(monkeypatch, "timeout")
    result = client.check_question(_HUNG_QUESTION)
    assert result.passed is False
    assert result.connection_error is None, "a timeout after a render that answered is the question's"
    assert result.messages[1] == stack_api_client.VALIDATOR_HANG_HINT
    retry = sent[-1]
    assert "validator:" not in retry and "feedback:" not in retry and "checkvars:3" in retry
    assert len(re.findall("<deployedseed>", retry)) == 1, "the re-run is one seed, not all ten"


def test_stack_s_generic_error_on_a_validator_question_gets_the_same_hint(monkeypatch):
    client, _ = _client_whose_test_fails(monkeypatch, "engine")
    result = client.check_question(_HUNG_QUESTION)
    assert result.connection_error is None
    assert "An Error occured" in result.messages[0]
    assert result.messages[1] == stack_api_client.VALIDATOR_HANG_HINT


def test_a_timeout_with_no_validator_still_says_look_at_the_question(monkeypatch):
    client, sent = _client_whose_test_fails(monkeypatch, "timeout", stripped_fails=True)
    question = _HUNG_QUESTION.replace("validator:validate_ci,", "").replace("feedback:fb_ci", "")
    result = client.check_question(question)
    assert result.connection_error is None
    assert result.messages[1] == stack_api_client.TEST_TIMEOUT_HINT
    assert all("validator:" not in body for body in sent)


def test_a_test_run_that_fails_with_validators_out_too_names_no_cause(monkeypatch):
    client, _ = _client_whose_test_fails(monkeypatch, "engine", stripped_fails=True)
    result = client.check_question(_HUNG_QUESTION)
    assert result.connection_error is None
    assert len(result.messages) == 1


def test_a_refused_connection_is_still_unreachable(monkeypatch):
    client, sent = _client_whose_test_fails(monkeypatch, "refused")
    result = client.check_question(_HUNG_QUESTION)
    assert result.connection_error and "Could not reach" in result.connection_error
    assert all("validator:" in body for body in sent), "no diagnosis re-run when the server can't be reached"


def test_a_timeout_still_reads_could_not_reach_for_the_other_callers(monkeypatch):
    client, _ = _client_whose_test_fails(monkeypatch, "timeout")
    _, error = client._post("test", {"questionDefinition": _HUNG_QUESTION})
    assert error.startswith("Could not reach") and stack_api_client.NO_ANSWER_IN_TIME in error


def test_without_validators_keeps_the_other_options():
    stripped = stack_api_client.without_validators(_HUNG_QUESTION)
    assert "<options>checkvars:3</options>" in stripped and "<options></options>" in stripped
    assert "rand(4)" in stripped


def test_a_validators_own_arguments_go_with_it():
    """STACK 4.16 lets a validator take arguments: their commas don't end the option."""
    xml = "<input><options>validator:in_range([1,2]),checkvars:3,feedback:fb(a,b)</options></input>"
    assert stack_api_client.without_validators(xml) == "<input><options>checkvars:3</options></input>"


def test_a_question_with_no_stack_version_is_tested_with_one():
    """STACK 4.15.0 runs none of the tests of a question without a valid <stackversion>: 29 of 60 real ones had none."""
    bare = "<quiz><question type=\"stack\"><name><text>Q</text></name><questionvariables><text>a:1;</text></questionvariables></question></quiz>"
    stamped = stack_api_client.with_check_stamp(bare)
    assert re.search(r"<stackversion>\s*<text>" + stack_api_client.CHECK_STAMP, stamped)
    assert stack_api_client.with_check_stamp(stamped) == stamped
    empty = bare.replace("<questionvariables>", "<stackversion><text></text></stackversion><questionvariables>")
    assert stack_api_client.CHECK_STAMP in stack_api_client.with_check_stamp(empty)
    real = bare.replace("<questionvariables>", "<stackversion>\n<text>2026062900</text>\n</stackversion><questionvariables>")
    assert stack_api_client.with_check_stamp(real) == real


def test_the_stamp_is_on_the_copy_sent_to_the_tests(monkeypatch):
    client, sent = StackApiClient(), []
    monkeypatch.setattr(client, "_post", lambda route, body, **_: (sent.append((route, body["questionDefinition"])), ({"results": {}}, None))[1])
    client.test("<quiz><question type=\"stack\"><name><text>Q</text></name></question></quiz>")
    assert sent and all(route == "test" and stack_api_client.CHECK_STAMP in xml for route, xml in sent)


def test_a_tag_stack_would_swallow_fails_before_any_call(monkeypatch):
    client = StackApiClient()
    monkeypatch.setattr(client, "_post", lambda *a, **k: pytest.fail("the STACK-API was asked"))
    xml = "<question type=\"stack\"><questiontext format=\"html\"><text><![CDATA[<p>\\[[[input:ans1]]\\]</p>]]></text></questiontext></question>"
    result = client.check_question(xml)
    assert not result.passed and any("right after a `[`" in line for line in result.messages)
    assert stack_api_client._find_swallowed_tags(xml.replace("\\[[[", "[[").replace("]]\\]", "]]")) == []


def test_a_tag_stack_refuses_in_the_worked_solution_is_named():
    """STACK 4.15.0's import refuses it, and the API's tests pass all the same (2026-12-29)."""
    find = stack_api_client._find_refused_placeholders
    assert "[[feedback:prt1]] in generalfeedback" in find("<generalfeedback format=\"html\"><text>x [[feedback:prt1]]</text></generalfeedback>")[0]
    assert find("<specificfeedback><text>[[validation:ans1]]</text></specificfeedback>")
    assert find("<specificfeedback><text>[[feedback:prt1]]</text></specificfeedback><questiontext><text>[[validation:ans1]]</text></questiontext>") == []


def test_a_percentage_latex_would_hide_is_named():
    find = stack_api_client._find_hidden_percents
    assert "questiontext" in find(r"<questiontext><text>\({@p@}% of {@a@}\)</text></questiontext>")[0]
    assert find(r"<questiontext><text>\({@p@}\% of {@a@}\), 20% off</text></questiontext>") == []


def test_stack_s_own_markup_is_not_read_out():
    """"You have a missing right bracket <span class="stacksyntaxexample">)</span>" (tester T25, 2026-12-30)."""
    from agents.stack_api_client import stack_words
    said = 'You have a missing right bracket <span class="stacksyntaxexample">)</span> in the expression: <span class="stacksyntaxexample">(</span>.'
    assert stack_words(said) == "You have a missing right bracket “)” in the expression: “(”."
    assert stack_words("x<y is not a number") == "x<y is not a number" and stack_words("") == ""


def test_stacks_vague_error_names_the_box_with_no_model_answer(monkeypatch):
    """T44, 2026-12-31: the preview said only "An error occurred while processing the question"; the empty field was far down the page."""
    _recording_test_server(monkeypatch, lambda seeds: ({"message": "An Error occured while processing the question"}, 500))
    xml = "<input><name>ans1</name><tans>ta1</tans></input><input><name>ans2</name><tans><![CDATA[]]></tans></input>"
    _, error = StackApiClient(base_url="http://fake").render(f"<quiz><question>{xml}</question></quiz>")
    assert "ans2" in error and "ans1" not in error and "model answer" in error


def test_the_model_answer_its_own_box_refuses_fails_the_check():
    """
    A question with no test gets one of STACK's own, without a number. When the box refuses the model answer that test says
    NULL: taken for one that expects no mark, the question was "Checked, ready to add" with 0 of 10 right (T27, 2026-12-31).
    """
    from agents.stack_api_client import _is_blocking_mismatch
    refused = {"score": None, "expectedscore": 1, "penalty": None, "expectedpenalty": 0, "answernote": "", "expectedanswernote": "NULL"}
    assert _is_blocking_mismatch(refused, "")
    assert not _is_blocking_mismatch(refused, "2")
