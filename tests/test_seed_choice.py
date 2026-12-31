"""
agents/seed_choice.py: code tries many draws and deploys only the good ones (2026-11-05). A fake STACK-API
stands in for the real one: no network, no model, nothing billed.
"""

import re

from agents.seed_choice import CANDIDATE_SEEDS, RIGHT_ANSWER_TOO_OFTEN, choose_seeds, is_randomised
from agents.stack_api_client import _DEPLOYED_SEED



def choose_seeds_40(xml, client, **kwargs):
    """These scenarios were written for 40 draws tried (the first default); since 2026-11-05 it is 20."""
    kwargs.setdefault("candidates", 40)
    return choose_seeds(xml, client, **kwargs)


def test_twenty_draws_are_tried_by_default():
    """Michele, 2026-11-05: "non vedo nulla di male a fare 20 seed" (the local Maxima was the bench's bottleneck)."""
    assert CANDIDATE_SEEDS == 20

QUESTION = """<?xml version="1.0" encoding="UTF-8"?>
<quiz>
<question type="stack">
<name><text>Seeds</text></name>
<questiontext format="html"><text><![CDATA[<p>Simplify {@a@}*x. [[input:ans1]] [[validation:ans1]]</p>]]></text></questiontext>
<questionvariables><text>a: rand_with_prohib(-5,5,[0]); ta1: a*x; m1_1: -a*x;</text></questionvariables>
<questionnote><text>\\(a = {@a@}\\)</text></questionnote>
<input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
<prt>
  <name>prt_ans1</name>
  <node>
    <name>0</name>
    <description>Is the answer right?</description>
    <answertest>AlgEquiv</answertest>
    <sans>ans1</sans>
    <tans>ta1</tans>
    <truescore>1</truescore>
    <trueanswernote>prt_ans1-1-T</trueanswernote>
    <falsenextnode>1</falsenextnode>
    <falsescore>0</falsescore>
    <falseanswernote>prt_ans1-1-F</falseanswernote>
  </node>
  <node>
    <name>1</name>
    <description>The mistake m1_1: sign slip?</description>
    <answertest>AlgEquiv</answertest>
    <sans>ans1</sans>
    <tans>m1_1</tans>
    <truescore>0</truescore>
    <trueanswernote>prt_ans1-2-T</trueanswernote>
    <falsenextnode>-1</falsenextnode>
    <falsescore>0</falsescore>
    <falseanswernote>prt_ans1-2-F</falseanswernote>
  </node>
</prt>
<qtest>
  <testcase>1</testcase>
  <description>The model answers</description>
  <testinput><name>ans1</name><value>ta1</value></testinput>
  <expected><name>prt_ans1</name><expectedscore>1</expectedscore><expectedpenalty>0</expectedpenalty>
  <expectedanswernote>prt_ans1-1-T</expectedanswernote></expected>
</qtest>
<qtest>
  <testcase>2</testcase>
  <description>The mistake m1_1: sign slip</description>
  <testinput><name>ans1</name><value>m1_1</value></testinput>
  <expected><name>prt_ans1</name><expectedscore>0</expectedscore><expectedpenalty>0</expectedpenalty>
  <expectedanswernote>prt_ans1-2-T</expectedanswernote></expected>
</qtest>
</question>
</quiz>
"""

# What each test case expects: (score, the PRT's last note).
EXPECTED = {"1": (1, "prt_ans1-1-T"), "2": (0, "prt_ans1-2-T")}


class FakeStack:
    """
    A STACK-API that answers from tables. `wrong[(seed, case)]` is (score, note) where a test case goes
    otherwise than it expects; `mixed` holds the pairs that fail only next to other test cases (they pass
    when run alone, as on U07.10); `note(seed)` is the question note STACK would show.
    """

    def __init__(self, wrong=None, mixed=(), note=lambda seed: f"\\(a = {{{seed}}}\\)"):
        self.wrong = dict(wrong or {})
        self.mixed = set(mixed)
        self.note = note
        self.tests = []     # the seeds of each /test call
        self.renders = []   # the seed of each /render call

    def test(self, xml):
        seeds = _DEPLOYED_SEED.findall(xml)
        cases = re.findall(r"<testcase>\s*(\S+?)\s*</testcase>", xml)
        alone = len(cases) == 1
        self.tests.append(seeds)
        results = {}
        for seed in seeds:
            outcomes = {}
            for case in cases:
                score, note = EXPECTED[case]
                if (int(seed), case) in self.wrong and not (alone and (int(seed), case) in self.mixed):
                    score, note = self.wrong[(int(seed), case)]
                outcomes[case] = {
                    "passed": (score, note) == EXPECTED[case],
                    "inputs": {"ans1": {"inputentered": "x", "inputstatus": "Score", "errors": ""}},
                    "outcomes": {"prt_ans1": {
                        "score": score, "penalty": 0, "answernotes": [note], "prtanswernotes": [note],
                        "expectedscore": EXPECTED[case][0], "expectedpenalty": 0,
                        "expectedanswernote": EXPECTED[case][1], "reason": "",
                    }},
                }
            results[seed] = {"passed": all(o["passed"] for o in outcomes.values()),
                             "fails": sum(not o["passed"] for o in outcomes.values()), "outcomes": outcomes}
        return {"results": results, "isupgradeerror": False, "messages": ""}, None

    def render(self, xml):
        seed = int(_DEPLOYED_SEED.findall(xml)[0])
        self.renders.append(seed)
        return {"questionnote": self.note(seed), "questionrender": "<p>Simplify.</p>"}, None


# The mistake m1_1 equals the answer on this draw: it ends on node 0, with full marks.
EQUALS_THE_ANSWER = (1, "prt_ans1-1-T")


def test_enough_good_seeds_deploys_exactly_the_first_ten_and_says_why_one_was_dropped():
    stack = FakeStack(wrong={(3, "2"): EQUALS_THE_ANSWER})
    choice = choose_seeds_40(QUESTION, stack)
    assert choice.kept == [1, 2, 4, 5, 6, 7, 8, 9, 10, 11]
    assert [int(s) for s in _DEPLOYED_SEED.findall(choice.xml)] == choice.kept
    assert choice.problems == []
    assert choice.dropped[3] == "the mistake m1_1 ends on node 0 of prt_ans1: it equals the answer under AlgEquiv"
    assert choice.dropped[12].startswith("not needed")
    assert choice.dropped[40].startswith("not tried")
    assert set(choice.kept) | set(choice.dropped) == set(range(1, 41)), "the 40 asked for, each accounted for"
    # Only the question's seeds changed.
    assert _DEPLOYED_SEED.sub("", choice.xml).replace("\n</question>", "</question>").strip() == \
        QUESTION.replace("\n</question>", "</question>").strip()
    # A first round of 15 seeds was enough: seeds 16..40 were never tested.
    assert max(int(s) for seeds in stack.tests for s in seeds) == 15


def test_too_few_good_seeds_returns_no_question_and_the_counts_per_test_case():
    wrong = {(seed, "2"): EQUALS_THE_ANSWER for seed in range(4, 41)}
    wrong[(2, "1")] = (0, "prt_ans1-1-F")   # the right answer scores 0 on seed 2
    choice = choose_seeds_40(QUESTION, FakeStack(wrong=wrong))
    assert choice.xml is None
    assert choice.kept == [1, 3]
    assert choice.problems[0].startswith("Only 2 of the 40 variants tried can be shown to students")
    assert "at least 5 are needed" in choice.problems[0]
    assert choice.problems[1] == ("Test case 1 (The model answers) fails on 1 of 40 variants: the right answer "
                                  "scored 0 on prt_ans1: it ends on node 0, F branch (e.g. seed 2, a = 2).")
    assert choice.problems[2] == ("Test case 2 (The mistake m1_1: sign slip) fails on 37 of 40 variants: the "
                                  "mistake m1_1 ends on node 0 of prt_ans1: it equals the answer under AlgEquiv "
                                  "(e.g. seed 4, a = 4).")
    # All of it can be fixed by other draws: it is what the author of the question variables is told.
    assert choice.draw_problems == choice.problems and choice.grading_problems == []


def test_fewer_than_ten_but_at_least_the_minimum_are_deployed():
    wrong = {(seed, "2"): EQUALS_THE_ANSWER for seed in range(7, 41)}
    choice = choose_seeds_40(QUESTION, FakeStack(wrong=wrong))
    assert choice.kept == [1, 2, 3, 4, 5, 6]
    assert [int(s) for s in _DEPLOYED_SEED.findall(choice.xml)] == [1, 2, 3, 4, 5, 6]


def test_a_seed_with_an_earlier_kept_seeds_note_is_dropped():
    stack = FakeStack(note=lambda seed: "\\(a = {1}\\)" if seed in (5, 6) else f"\\(a = {{{seed}}}\\)")
    choice = choose_seeds_40(QUESTION, stack)
    assert choice.dropped[5] == "same question note as seed 1"
    assert choice.dropped[6] == "same question note as seed 1"
    assert choice.kept == [1, 2, 3, 4, 7, 8, 9, 10, 11, 12]


def test_too_many_repeated_notes_are_counted():
    # Repeats on top of failing draws: some different questions are lost to the failures.
    wrong = {(seed, "2"): EQUALS_THE_ANSWER for seed in range(1, 41) if seed % 4 == 0}
    choice = choose_seeds_40(QUESTION, FakeStack(wrong=wrong, note=lambda seed: f"\\(a = {{{seed % 3}}}\\)"))
    assert choice.xml is None
    assert choice.kept == [1, 2, 3]
    assert "27 of the 30 variants that pass every test repeat an earlier one's question note" in choice.problems[-1]
    assert "only 3 different questions" in choice.problems[-1]
    assert choice.draw_problems == choice.problems


def test_a_handful_of_different_questions_all_good_are_all_deployed():
    # `a: rand([2,3,4])` (the review of 2026-11-05): every draw passes, and three questions are all there are.
    # Deploying the three is right; sending the author back to widen the draws went against the plan.
    choice = choose_seeds_40(QUESTION, FakeStack(note=lambda seed: f"\\(a = {{{seed % 3}}}\\)"))
    assert choice.kept == [1, 2, 3]
    assert [int(s) for s in _DEPLOYED_SEED.findall(choice.xml)] == [1, 2, 3]
    assert choice.dropped[4] == "same question note as seed 1"
    assert choice.problems == []


def test_a_failure_that_passes_alone_does_not_count():
    stack = FakeStack(wrong={(2, "1"): (0, "prt_ans1-1-F")}, mixed={(2, "1")})
    choice = choose_seeds_40(QUESTION, stack)
    assert 2 in choice.kept
    assert ["2"] in stack.tests   # the re-run, on that seed alone


def test_a_question_with_nothing_random_is_returned_unchanged():
    fixed = QUESTION.replace("rand_with_prohib(-5,5,[0])", "3")

    class NoCalls:
        def test(self, xml):
            raise AssertionError("nothing to choose: STACK isn't asked")
        render = test

    choice = choose_seeds_40(fixed, NoCalls())
    assert choice.xml == fixed
    assert choice.kept == [] and choice.dropped == {} and choice.problems == []


def test_rand_in_a_comment_is_not_a_draw_and_stack_seed_is():
    # The review of 2026-11-05: B22's fixed question with `/* fixed values: nothing random */` was "too few";
    # B24 varied through stack_seed alone and was returned unchanged, its 45 degree draw on 8 of 40 seeds.
    commented = QUESTION.replace("rand_with_prohib(-5,5,[0])", "3 /* fixed values: nothing random */")
    assert not is_randomised(commented)
    assert choose_seeds_40(commented, FakeStack()).xml == commented
    seeded = QUESTION.replace("rand_with_prohib(-5,5,[0])", "[1,2,3,4,5][1+mod(stack_seed,5)]")
    assert is_randomised(seeded)
    assert [int(s) for s in _DEPLOYED_SEED.findall(choose_seeds_40(seeded, FakeStack()).xml)] == list(range(1, 11))
    assert is_randomised(QUESTION.replace("rand_with_prohib(-5,5,[0])", "random_permutation([1,2,3])[1]"))


def test_the_right_answer_wrong_on_a_few_draws_drops_them():
    wrong = {(seed, "1"): (0, "prt_ans1-1-F") for seed in (2, 5)}
    stack = FakeStack(wrong=wrong)
    choice = choose_seeds_40(QUESTION, stack)
    assert choice.kept == [1, 3, 4, 6, 7, 8, 9, 10, 11, 12]
    assert choice.dropped[2] == "the right answer scored 0 on prt_ans1: it ends on node 0, F branch"
    # Its share is counted on every candidate, not on the first 15 alone.
    assert max(int(s) for seeds in stack.tests for s in seeds) == 40, "all 40 asked for"


def test_the_right_answer_wrong_on_too_many_draws_deploys_nothing():
    # B5 (the review of 2026-11-05): full marks only when `case = 1`, 26 of 40 draws marked wrong; keeping the
    # 14 lucky ones stored a question that never asks its other cases.
    wrong = {(seed, "1"): (0, "prt_ans1-1-F") for seed in range(1, 41) if seed % 3}
    choice = choose_seeds_40(QUESTION, FakeStack(wrong=wrong))
    assert choice.xml is None
    assert len(choice.kept) == 10, "enough good draws: the right answer's share alone refuses them"
    line = ("Test case 1 (The model answers) fails on 27 of 40 variants: the right answer scored 0 on prt_ans1: "
            "it ends on node 0, F branch (e.g. seed 1, a = 1). " + RIGHT_ANSWER_TOO_OFTEN)
    assert choice.grading_problems == [line] and choice.problems == [line]
    assert choice.draw_problems == [], "not the draws' to fix"


def test_a_test_case_failing_on_every_draw_says_nothing_about_the_draws():
    # B69 (the review of 2026-11-05): a mistake failing on all 40 draws is the grading's or the test's.
    choice = choose_seeds_40(QUESTION, FakeStack(wrong={(seed, "2"): EQUALS_THE_ANSWER for seed in range(1, 41)}))
    assert choice.xml is None and choice.kept == []
    assert choice.problems[1].startswith("Test case 2 (The mistake m1_1: sign slip) fails on 40 of 40 variants")
    assert choice.draw_problems == [] and choice.grading_problems == []


def test_the_choice_is_the_same_every_time():
    wrong = {(seed, "2"): EQUALS_THE_ANSWER for seed in (2, 9, 13)}
    first, second = choose_seeds_40(QUESTION, FakeStack(wrong=wrong)), choose_seeds_40(QUESTION, FakeStack(wrong=wrong))
    assert (first.xml, first.kept, first.dropped, first.problems) == \
        (second.xml, second.kept, second.dropped, second.problems)


def test_seeds_the_question_already_had_are_replaced():
    seeded = QUESTION.replace("</question>", "<deployedseed>777</deployedseed></question>")
    choice = choose_seeds_40(seeded, FakeStack())
    assert "777" not in choice.xml
    assert [int(s) for s in _DEPLOYED_SEED.findall(choice.xml)] == list(range(1, 11))


def test_an_unreachable_api_comes_back_as_a_problem():
    class Down(FakeStack):
        def test(self, xml):
            return None, "Could not reach the STACK API at http://localhost:3080/test: refused"

    choice = choose_seeds_40(QUESTION, Down())
    assert choice.xml is None
    assert choice.problems == ["The variants could not be tested: Could not reach the STACK API at "
                               "http://localhost:3080/test: refused"]


def test_a_client_that_raises_is_handled_without_raising():
    class Broken(FakeStack):
        def render(self, xml):
            raise RuntimeError("socket closed")

    choice = choose_seeds_40(QUESTION, Broken())
    assert choice.xml is None
    assert choice.problems == ["The variants could not be chosen: socket closed"]


def test_tests_that_did_not_run_are_never_a_pass():
    class Skipped(FakeStack):
        def test(self, xml):
            return {"results": [], "isupgradeerror": True, "messages": "<p>Missing alt text</p>"}, None

    choice = choose_seeds_40(QUESTION, Skipped())
    assert choice.xml is None
    assert "did not run the test cases: Missing alt text" in choice.problems[0]


def test_the_todo_goes_at_the_end_of_the_question_text_in_the_xml_and_the_fields():
    """The last resort is marked where STACK's tools see it: a todo block, never shown to students."""
    from agents.seed_choice import TODO_TAG, fields_with_todo, with_todo
    xml = '<questiontext format="html"><text><![CDATA[<p>Find {@a@}.</p>]]></text></questiontext>'
    assert with_todo(xml, "Fix the draws.") == ('<questiontext format="html"><text><![CDATA[<p>Find {@a@}.</p>'
                                              f'<p>[[todo tags="{TODO_TAG}"]]Fix the draws.[[/todo]]</p>]]></text></questiontext>')
    fields = "QUESTIONTEXT:\n<p>Find {@a@}.</p>\n\nQUESTIONVARIABLES:\na: 2;\n"
    assert fields_with_todo(fields, "Fix the draws.") == (
        f'QUESTIONTEXT:\n<p>Find {{@a@}}.</p>\n<p>[[todo tags="{TODO_TAG}"]]Fix the draws.[[/todo]]</p>\n\n'
        "QUESTIONVARIABLES:\na: 2;\n")


def test_the_todo_text_holds_nothing_castext_would_read():
    from agents.seed_choice import SeedChoice, todo_text
    choice = SeedChoice(xml="x", kept=[2, 3], dropped={1: "the mistake m1_1 ends on node 0 of prt_ans1: {@x@} [[y]]",
                                                       4: "same question note as seed 3"})
    text = todo_text(choice)
    assert "Code deployed only seeds 2, 3: on 1 of 4 draws tried a test failed" in text
    assert not any(ch in text for ch in "[]{}@#<>")


# --- deploy_checked_seeds: a passed build of ours keeps the variants its check tested (issue #60) ----------

def test_a_passed_build_deploys_the_ten_checked_variants_without_repeated_notes():
    """2026-11-24, issue #60: built questions had no <deployedseed>, so students got untested draws."""
    from agents.seed_choice import deploy_checked_seeds
    stack = FakeStack(note=lambda seed: "\(a = 2\)" if seed in (3, 7) else f"\(a = {{{seed}}}\)")
    deployed = deploy_checked_seeds(QUESTION, stack)
    assert _DEPLOYED_SEED.findall(deployed) == ["1", "2", "3", "4", "5", "6", "8", "9", "10"], \
        "seed 7 repeats seed 3's note; none is dropped for anything else"
    assert sorted(stack.renders) == list(range(1, 11)) and stack.tests == [], "notes read, nothing re-tested"
    assert _DEPLOYED_SEED.sub("", deployed).replace("\n</question>", "</question>").strip() == \
        QUESTION.replace("\n</question>", "</question>").strip(), "only the seeds changed"


def test_deployed_seeds_a_fixed_question_or_an_unreachable_engine_leave_the_question_as_it_was():
    from agents.seed_choice import deploy_checked_seeds
    stack = FakeStack()
    already = QUESTION.replace("</question>", "<deployedseed>42</deployedseed></question>")
    assert deploy_checked_seeds(already, stack) == already, "a teacher's (or Moodle's) seeds stay"
    fixed = QUESTION.replace("rand_with_prohib(-5,5,[0])", "3")
    assert deploy_checked_seeds(fixed, stack) == fixed, "nothing drawn, nothing to deploy"
    assert stack.renders == []

    class Unreachable(FakeStack):
        def render(self, xml):
            return None, "Could not reach the STACK API at http://localhost:3080"
    assert deploy_checked_seeds(QUESTION, Unreachable()) == QUESTION


def test_a_question_with_no_note_keeps_every_variant_that_reads_differently():
    """2026-12-28: STACK answers an empty note with its own sentence asking for one, the same on every seed, so a
    change to a question without a note left it with one variant: every student got the same numbers."""
    import re
    from agents.seed_choice import deploy_checked_seeds
    no_note = re.sub(r"(<questionnote[^>]*>\s*<text>).*?(</text>)", r"\1\2", QUESTION, flags=re.S)
    assert no_note != QUESTION

    class Asking(FakeStack):
        def render(self, xml):
            data, error = super().render(xml)
            seed = int(_DEPLOYED_SEED.findall(xml)[0])
            return {**data, "questionnote": "The question note is empty. Please add one.",
                    "questionrender": f"<p>Solve x + {seed % 5} = 0</p>"}, error
    assert _DEPLOYED_SEED.findall(deploy_checked_seeds(no_note, Asking())) == ["1", "2", "3", "4", "5"]


def test_the_variant_that_shows_every_term_comes_first():
    """T08, 2026-12-31: x^2 + bx + c was asked for, the first variant read x^2 - 2, and the teacher asked for b and c three times."""
    from agents.seed_choice import deploy_checked_seeds
    shown = {1: r"\(x^2-2\)", 2: r"\(x^2-8\cdot x+3\)", 3: r"\(x^2+3\)"}

    class Showing(FakeStack):
        def render(self, xml):
            data, error = super().render(xml)
            seed = int(_DEPLOYED_SEED.findall(xml)[0])
            return {**data, "questionrender": f"<p>Find the vertex of {shown.get(seed, shown[1])}</p>"}, error
    assert _DEPLOYED_SEED.findall(deploy_checked_seeds(QUESTION, Showing()))[:4] == ["2", "1", "3", "4"]


def test_values_given_for_the_first_variant_keep_it_first():
    """T36, 2026-12-31: "variant 1 is x^2+5x+6" was promised by the Planner, and the preview opened on another."""
    from agents.seed_choice import deploy_checked_seeds
    given = QUESTION.replace("rand_with_prohib(-5,5,[0])", "if stack_seed = 1 then 2 else rand_with_prohib(-5,5,[0])")
    assert given != QUESTION

    class Showing(FakeStack):
        def render(self, xml):
            data, error = super().render(xml)
            seed = int(_DEPLOYED_SEED.findall(xml)[0])
            return {**data, "questionrender": r"<p>\(x^2-8\cdot x+3\)</p>" if seed == 2 else r"<p>\(x^2\)</p>"}, error
    assert _DEPLOYED_SEED.findall(deploy_checked_seeds(given, Showing()))[:3] == ["1", "2", "3"]
    had = given.replace("</question>", "<deployedseed>4</deployedseed><deployedseed>7</deployedseed></question>")
    assert _DEPLOYED_SEED.findall(deploy_checked_seeds(had, Showing())) == ["1", "4", "7"], "a change that gives them brings seed 1 in"


def test_the_variants_a_question_deploys_and_the_ones_that_come_out_alike(monkeypatch):
    """Two seeds that draw the same values give two students one question; the person who typed the seeds is told (tester T27, 2026-12-29)."""
    from agents import seed_choice
    xml = "<question type='stack'><questionnote><text>{@a@}</text></questionnote>" + "".join(f"<deployedseed>{s}</deployedseed>" for s in (1, 2, 3)) + "</question>"
    monkeypatch.setattr(seed_choice, "_notes", lambda tested, seeds, client: {s: (n, n) for s, n in zip(seeds, ("a = {2}", "a = {3}", "a = {2}"))})
    assert seed_choice.variants_shown(xml, None) == {
        "variants": [{"seed": 1, "note": "a = 2"}, {"seed": 2, "note": "a = 3"}, {"seed": 3, "note": "a = 2"}], "alike": [[1, 3]]}
    assert seed_choice.variants_shown(xml.replace("<deployedseed>2</deployedseed><deployedseed>3</deployedseed>", ""), None)["variants"] == []

    def down(*_):
        raise seed_choice._CannotTest("STACK isn't there")
    monkeypatch.setattr(seed_choice, "_notes", down)
    assert seed_choice.variants_shown(xml, None) == {"variants": [], "alike": []}


def test_the_banks_list_says_which_questions_change_from_student_to_student():
    from agents.seed_choice import variants_of
    xml = "<question><questionvariables><text>a: {}; /* not rand(3) */</text></questionvariables>{}</question>"
    assert variants_of(xml.format("2", "")) is None
    assert variants_of(xml.format("rand(5)+1", "")) == 0
    assert variants_of(xml.format("rand(5)+1", "<deployedseed>1</deployedseed><deployedseed>4</deployedseed>")) == 2
