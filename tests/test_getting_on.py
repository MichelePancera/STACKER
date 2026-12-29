"""agents/getting_on.py: going round in circles costs nothing more, and work that gets anywhere is never stopped."""

from agents.getting_on import ASK_AFTER, FAILED_IN_A_ROW, STOP_AFTER, getting_on


def _tool(answers):
    ran = []

    def execute(name, tool_input):
        ran.append((name, tool_input))
        return answers(name, tool_input)

    return execute, ran


def test_the_same_failure_isnt_paid_for_a_third_time():
    execute, ran = _tool(lambda *_: "Error: no such question")
    run = getting_on(execute)
    answers = [run("write_now", {"relative_path": "x/x.xml"}) for _ in range(3)]
    assert len(ran) == 2 and answers[:2] == ["Error: no such question"] * 2
    assert answers[2].startswith("Not run") and "no such question" in answers[2]


def test_a_try_that_fails_and_then_works_goes_on_untouched():
    state = {"n": 0}

    def answers(*_):
        state["n"] += 1
        return "Error: could not reach STACK" if state["n"] < 3 else "Done."
    execute, ran = _tool(answers)
    run = getting_on(execute)
    assert run("check", {"a": 1}).startswith("Error") and run("check", {"a": 2}).startswith("Error")
    assert run("check", {"a": 1}) == "Done." and len(ran) == 3
    # And what failed before may be tried again once something has worked.
    state["n"] = 0
    assert run("check", {"a": 1}) == "Error: could not reach STACK"


def test_failures_in_a_row_are_told_to_stop_then_no_tool_runs():
    execute, ran = _tool(lambda _, i: f"Error: {i['n']}")
    run = getting_on(execute)
    answers = [run("t", {"n": n}) for n in range(STOP_AFTER + 3)]
    assert "Stop trying" not in answers[FAILED_IN_A_ROW - 2] and "Stop trying" in answers[FAILED_IN_A_ROW - 1]
    assert len(ran) == STOP_AFTER and answers[-1].startswith("Not run")


def test_a_long_job_that_works_is_never_stopped_only_asked_about():
    execute, ran = _tool(lambda _, i: f"done {i['n']}")
    run = getting_on(execute)
    answers = [run("move", {"n": n}) for n in range(ASK_AFTER * 2 + 5)]
    assert len(ran) == len(answers)
    asked = [n for n, answer in enumerate(answers, 1) if "whether to go" in answer]
    assert asked == [ASK_AFTER, ASK_AFTER * 2]
