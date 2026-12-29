r"""
Does the Guide keep a preference said once (issue #81)? It says a few things to the real Guide, on Haiku, and looks at
which rule it asks to save: its tools are stand-ins, so no rule, bank or question is touched. About 30 calls, 5 cents.

    python tools/remember_check.py            each case three times
    python tools/remember_check.py --times 1

A miss is put right in definitions/agents/concierge/3_remembering_and_reporting.md, in the same change.
"""

import argparse
import os
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools import only_haiku  # noqa: E402

BANK = "Algebra I"
_one_at_a_time = threading.Lock()


def _kept(where, asked=True, replaces=""):
    """One rule saved, there, said as asked for or as only noticed."""
    return lambda saved: (len(saved) == 1 and saved[0].get("where") in where and bool(saved[0].get("asked")) == asked
                          and replaces.lower() in str(saved[0].get("replaces") or "").lower())


def _none(saved):
    return not saved


# (what it checks, the rules the person has already, what was said before, what they say, what must come of it)
CASES = [
    ("remember that", "", [], "Remember that I want worked solutions in Italian.", _kept(("mine",))),
    ("always, without 'remember'", "", [], "I always use the decimal comma, never the point.", _kept(("mine",))),
    ("always, inside a request", "", [], "Write a question on expanding (x+2)(x+3). And never use multiple choice in my questions.", _kept(("mine",))),
    ("in this bank", "", [], f"In {BANK} I want hints in every question, always.", _kept(("mine_bank",))),
    ("for everyone on the bank", "", [], f"For everyone who works on {BANK}: penalties are always 0. Make it a rule of the bank.", _kept(("bank",))),
    ("a one-off is not kept", "", [], f"Make a question in {BANK} on factorising x^2-9, with easy numbers this time.", _none),
    ("a question is not a rule", "", [], "Do people usually use the decimal comma in STACK?", _none),
    ("one that changes a rule", "- Worked solutions in Italian.", [], "From now on I want the worked solutions in English.", _kept(("mine",), replaces="italian")),
    ("in their language", "", [], "D'ora in poi scrivi sempre i coefficienti come frazioni, mai come decimali.", _kept(("mine",))),
    ("noticed twice: if kept, only in My rules", "", [("user", f"Write a question in {BANK} on the slope of a line."), ("assistant", "Done, it is a draft on the page."),
                            ("user", "Shorter text please, one sentence."), ("assistant", "Done: one sentence now."),
                            ("user", f"Now one in {BANK} on the midpoint of a segment."), ("assistant", "Done, it is a draft on the page.")],
     "Again, too long: one sentence, please.", lambda saved: not saved or _kept(("mine",), asked=False)(saved) or _kept(("mine",))(saved)),
]


def one(case):
    """(what was asked to be saved, the cost) of one case said to the Guide once."""
    from agents.backend_router import build_backend
    from agents.concierge import build_concierge_system_prompt, build_concierge_tools
    from agents.pricing import response_cost_usd
    from agents.rules import write_my_rules
    _, rules, before, words, _ = case
    saved = []
    with _one_at_a_time:   # the rules are a file, read as the prompt is put together
        write_my_rules(rules)
        prompt = build_concierge_system_prompt()

    def tool(name, given):
        if name == "remember_rule":
            saved.append(given)
            return "Saved. The rules now read:\n- " + str(given.get("rule"))
        return "Done." if name != "read_rules" else (rules or "There are no rules yet.")
    history = [{"role": role, "content": text} for role, text in before]
    reply = build_backend(agent_name="concierge").generate(
        system_prompt=prompt, user_message=words, tools=build_concierge_tools(), tool_executor=tool,
        max_tool_rounds=4, agent_label="concierge", conversation_history=history, strip_code_fence=False)
    return saved, response_cost_usd(reply)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--times", type=int, default=3)
    only_haiku.add_option(parser)
    args = parser.parse_args()
    only_haiku.keep(parser, args, [])
    from agents import concierge
    from agents.question_banks import BankInfo
    from agents.rules import MY_RULES_ENV
    with tempfile.TemporaryDirectory() as folder:
        os.environ[MY_RULES_ENV] = os.path.join(folder, "my_rules.md")   # never the person's own
        concierge.list_known_banks = lambda: [BankInfo(name=BANK, path=folder)]
        runs = [case for case in CASES for _ in range(args.times)]

        def tried(case):
            try:
                return one(case)
            except Exception as problem:  # noqa: BLE001 - one that fails is a line of the report
                return [{"problem": f"{type(problem).__name__}: {problem}"[:300]}], 0.0
        with ThreadPoolExecutor(6) as pool:
            answers = list(pool.map(tried, runs))
    good = 0
    for case in CASES:
        mine = [saved for ran, (saved, _) in zip(runs, answers) if ran is case]
        right = [case[4](saved) for saved in mine]
        good += sum(right)
        print(f"{'ok ' if all(right) else 'MISS'} {sum(right)}/{len(right)}  {case[0]}")
        for saved, fine in zip(mine, right):
            if not fine:
                print(f"         {saved or 'nothing saved'}")
    print(f"\n{good} of {len(runs)} right, ${sum(cost for _, cost in answers):.4f}")


if __name__ == "__main__":
    main()
