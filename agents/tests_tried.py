"""
What a check tried: every question test on every variant it ran, with the answer as STACK read it, the mark it got, the way it
took through the tree and what the student would read. For whoever wants to see the check and not only hear that it passed
(2026-12-30: a STACK expert asked three times what "passed" had checked, and the answer was already in STACK's reply).
"""
import re

from agents.stack_api_client import _as_dict, _as_float, _observed_notes, _prt_mismatched, qtest_descriptions

# STACK's own words about an answer test ("ATLogic_True."), beside the notes of the tree's branches.
_TEST_NOTE = re.compile(r"^AT\w+[._]")


def _number(value) -> str:
    """A mark as a person writes it: 1, 0.5, 0.67; "" when there is none (the tree didn't run)."""
    mark = _as_float(value)
    return "" if mark is None else f"{mark:.2f}".rstrip("0").rstrip(".")


def _words(html: str) -> str:
    """Feedback as a line of text, its maths left as \\(...\\) for the page to draw."""
    return " ".join(re.sub(r"<[^>]+>", " ", html or "").replace("&nbsp;", " ").split())[:600]


def _natural(name: str) -> list:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", str(name))]


def passing(tried: dict, xml: str = "<qtest>") -> list:
    """
    [how many of the question's own tests end as expected on every variant tried, how many there are], from tests_tried(). For a
    question (`xml`) with none STACK's check makes one up, and "its test passes" was said over "Question tests (0)" (T26, 2026-12-31).
    """
    if "<qtest" not in xml:
        return [0, 0]
    tests = (tried or {}).get("tests") or []
    return [sum(all(one["as_expected"] for one in test["on"]) for test in tests), len(tests)]


def tests_tried(xml: str, test_response) -> dict:
    """
    {"variants": [seed, ...], "tests": [{"number", "what", "on": [{"seed", "as_expected", "typed": [[input, answer]],
    "refused": [input], "marks": [{"tree", "mark", "expected", "route", "feedback"}]}]}]} from the /test reply of a check; both
    empty when it ran no test.
    """
    by_seed = _as_dict((test_response or {}).get("results"))
    what = qtest_descriptions(xml)
    tests: dict = {}
    for seed in sorted(by_seed, key=_natural):
        for number, case in _as_dict(_as_dict(by_seed[seed]).get("outcomes")).items():
            inputs, trees = _as_dict(case.get("inputs")), _as_dict(case.get("outcomes"))
            marks = [{"tree": tree, "mark": _number(outcome.get("score")), "expected": _number(outcome.get("expectedscore")),
                      "as_expected": bool(case.get("passed")) or not _prt_mismatched(outcome),
                      "route": [note for note in _observed_notes(outcome) if note and not _TEST_NOTE.match(note)],
                      "feedback": _words(outcome.get("feedback"))}
                     for tree, outcome in sorted(trees.items(), key=lambda one: _natural(one[0]))]
            tests.setdefault(str(number), []).append({
                "seed": int(seed) if str(seed).lstrip("-").isdigit() else seed, "as_expected": bool(case.get("passed")),
                "typed": [[name, str(given.get("inputentered") or "")] for name, given in inputs.items()],
                "refused": [name for name, given in inputs.items() if str(given.get("inputstatus") or "").lower() == "invalid"],
                "marks": marks})
    return {"variants": sorted({one["seed"] for ran in tests.values() for one in ran}, key=lambda seed: _natural(str(seed))),
            "tests": [{"number": number, "what": what.get(number, ""), "on": tests[number]} for number in sorted(tests, key=_natural)]}
