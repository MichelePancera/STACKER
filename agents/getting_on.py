"""
Money isn't spent on going round in circles (Michele, 2026-12-29: "we should avoid api cost getting high when bugs
happen. i fear that checks could stop legitimate runs tho").

So nothing here looks at how much a turn costs: it looks at whether the turn gets anywhere. The Guide may call tools up
to 100 times in a turn (agents/concierge.py), each one a billed request with the whole conversation in it; the turn of
2026-12-29 that tried the same change on the same wrong path three times cost $0.34, and only the model's own judgement
ended it.

THE CONTRACT. getting_on(executor) -> executor. A call that works is never touched, and clears the count. Of failures:
- the very same call, failed the very same way TWICE, isn't run a third time: the model is told so;
- FAILED_IN_A_ROW failures, whatever they were: the model is told to stop trying and say to the person what failed;
- STOP_AFTER of them: no tool runs any more in this turn, so the only way on is to answer.
And after ASK_AFTER calls that do work, the model is told to say where it is and ask whether to go on: a pause in the
chat, never a cut. What is done stays done in every case.
"""

import json
from typing import Callable

FAILED_IN_A_ROW = 4
STOP_AFTER = 7
ASK_AFTER = 40

SAME_AGAIN = ("Not run: this same call has failed twice with the same error, so a third time would only cost the person "
              "money. The error was: {error}\nDo it another way, or tell the person what failed.")
STOP_TRYING = ("\n[From the app] {n} calls in a row have failed. Stop trying: tell the person in a line what failed and "
               "what you need from them.")
NO_MORE = "Not run: {n} calls in a row have failed, so no tool runs any more in this turn. Tell the person what failed."
ASK = ("\n[From the app] {n} calls in this turn. Say what is done and what is left, and ask the person whether to go "
       "on, before you do more.")


def failed(result) -> bool:
    """Whether a tool's answer says it failed (every tool of the Guide's starts one with "Error")."""
    return str(result).lstrip().lower().startswith("error")


def getting_on(executor: Callable[[str, dict], str]) -> Callable[[str, dict], str]:
    """`executor` for one turn, with the going round in circles taken out (the module docstring)."""
    seen: dict = {}      # (tool, input) -> (its last error, how many times running)
    count = {"in_a_row": 0, "calls": 0}

    def run(name: str, tool_input: dict) -> str:
        count["calls"] += 1
        if count["in_a_row"] >= STOP_AFTER:
            return NO_MORE.format(n=count["in_a_row"])
        key = (name, json.dumps(tool_input, sort_keys=True, default=str))
        error, times = seen.get(key, ("", 0))
        if times >= 2:
            count["in_a_row"] += 1
            return SAME_AGAIN.format(error=error)
        result = executor(name, tool_input)
        if failed(result):
            seen[key] = (str(result), times + 1 if str(result) == error else 1)
            count["in_a_row"] += 1
            return f"{result}{STOP_TRYING.format(n=count['in_a_row'])}" if count["in_a_row"] >= FAILED_IN_A_ROW else result
        seen.clear()  # something changed: what failed before may work now
        count["in_a_row"] = 0
        if count["calls"] % ASK_AFTER == 0:
            return f"{result}{ASK.format(n=count['calls'])}"
        return result

    return run
