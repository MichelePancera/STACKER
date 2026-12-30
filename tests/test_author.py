"""
agents/author.py — structural properties of the Author's system prompt.
Not prompt-quality testing (that stays live-test territory, same as always):
only that the rules each learned the hard way, and Michele's house rules,
are still in the prompt, and that the prompt stays short.
"""

import agents.author as author
from agents.author import build_author_system_prompt


def _prompt() -> str:
    """The prompt with line breaks folded, so a phrase can be found whatever the wrapping."""
    return " ".join(build_author_system_prompt().split())


def test_the_prompt_stays_short():
    """
    2026-10-02 (cleanup review C7, Michele: "only very dense, very essential
    information"): 9.4k tokens down to ~2.4k, by dropping stories, rules
    the code already enforces, and the inlined documentation menu, while
    keeping every instruction (an audit restored the ones a first, ~1.6k
    cut had lost). This fails if it creeps back past about 3k tokens.
    Raised from 11,000 to 11,100 on 2026-10-21 (Michele) for the line on
    forbidden names, then to 13,000 the same day when the rules on the two
    reply forms (~1,800 characters) moved here from the message template:
    the Author reads the same text, and the cap now measures all of it.
    Raised to 13,150 on 2026-10-23 (Michele) for the line on the person's
    materials, and to 13,250 on 2026-11-01 for the line on integer answers
    (the live test's +4 marked wrong; DRAFT for Michele, log of that night),
    and to 13,550 on 2026-11-24 for three lines from the comparison with
    Ben Davies's kit (a single number in a numerical box, "Give an example
    of...", no box after a bound; DRAFT for Michele, log of that day),
    and to 14,450 on 2026-12-28 for a point's answer, a hint's own numbers
    and the question-wide settings (issue #85); to 14,850 the same day for a choice input's
    option list and an interval, two kinds of question that failed whole for want of a line;
    to 15,000 on 2026-12-30 for a follow-through worked out by the general method (T08: a consistent area got 0).
    """
    assert len(build_author_system_prompt()) < 15000


def test_the_documentation_menu_is_a_lookup_not_inlined():
    """Same move as the Planner's (C2): the 2.2k-token menu sits behind read_reference_file's `menu` path."""
    prompt = _prompt()
    assert "the path `menu` lists every document" in prompt
    assert "stack-docs/" not in prompt


def test_the_author_owns_the_grading_and_the_qtests():
    """The load-bearing claim of the 2026-07-31 rewire: no Reviewer rebuilds the grading after the Author."""
    prompt = _prompt()
    assert "grading included" in prompt
    assert "PRT prt_<input>:" in prompt
    assert "Reviewer" not in prompt


def test_every_branch_ending_the_tree_states_its_score():
    """
    2026-10-20: "omit unless not 1/0" gave mistake branches full marks in 4 of 6
    live-test questions. Now the score is written on every ending branch, on
    every branch in +/- style, and the worked example (which models copy) does it.
    """
    prompt = " ".join(_prompt().split())
    assert "`TRUESCORE:`/`FALSESCORE:` on each branch ending the tree" in prompt
    assert "`TRUESCOREMODE:`/`FALSESCOREMODE:` is `+`/`-`" in prompt
    assert "omit unless not 1/0" not in prompt
    assert "TANS: ta1 TRUESCORE: 1 FALSESCORE: 0" in prompt   # the worked example's node


def test_the_grading_convention_and_the_qtest_guardrails():
    """
    Since 2026-10-19 (issue #24, Michele: "the test if it fits") a node uses
    the STACK answer test that does exactly the check, with its options, and
    a flag only for follow-through, properties and combined checks; the
    Grading_recipes sheet says which. The qtest guardrails were each
    learned live: a value the input must reject needs the restriction set
    first (the 2026-08-01 sitting skipped a required test by assuming a
    restriction that was never set), and a wrong answer that coincides with
    the right one on some draw proves nothing. Since 2026-10-14 the rejected
    value itself is testable (EXPECT NULL), so the rule no longer forbids it.
    """
    prompt = _prompt()
    assert "the STACK answer test that does exactly the check" in prompt
    assert "`TESTOPTIONS:` when it takes options" in prompt
    assert "follow-through, a property, or checks combined" in prompt
    assert "always AlgEquiv" not in prompt and "can't carry its" not in prompt
    assert "set the restriction on the input first; its test is then `EXPECT <prt>: NULL`" in prompt
    assert "an input you left unrestricted accepts the value, which then reaches a branch" in prompt
    assert "Never submit a value the input rejects" not in prompt
    assert "Every expected outcome must hold for every draw" in prompt


def test_choice_inputs_hide_validation_with_the_reason():
    """
    The 2026-10-02 compression kept the rule but dropped why (audit
    2026-10-19): on a radio, checkbox or dropdown input, validation echoes
    the option's internal value, which the student never typed.
    """
    assert "it would echo the option's internal value, not its label" in _prompt()


def test_the_three_clauses_the_first_compression_lost_are_back():
    """
    2026-10-02 live-test, the first run on the rewritten prompt: each of its
    three failed rounds traced to a clause the compression had dropped. The
    Author wrote STACK's "-1" for "end here", asserted an EXPECT on a node
    that routes onward, and (in the change instructions) echoed the format's
    name as a "DIFF:" label. A fourth lesson from the same run: a qtest whose
    path only held on orthogonal draws passed on seed 1 and was merged.
    """
    prompt = _prompt()
    assert "omit to end the tree)" in prompt
    assert "the branch where the tree ends for that answer" in prompt
    assert "if the branch a value reaches depends on the draw, choose another value" in prompt
    change = " ".join(_prompt().split())  # the Reply part, since 2026-10-21
    assert "no label before it" in change


def test_qtests_stay_cheap_probes_not_tree_coverage():
    """
    Michele's call, 2026-08-11: two-thirds of all failed build rounds were
    failed qtests, so the default is a few cases whose outcome is obvious,
    with more only on request. The old "test every branch" doctrine must not
    come back.
    """
    prompt = _prompt()
    # Since the split into parts (2026-10-15) the rule is in three: which cases (Teaching
    # choices), what the task asks (Job), only sure outcomes (STACK: Tests).
    assert "When the task asks for specific qtest cases, build exactly those" in prompt
    # Since 2026-10-21 the build tries answers itself and EXPECT is optional:
    # an outcome the Author isn't sure of is left for the build to record.
    assert "An EXPECT you write is an outcome you are sure of" in prompt
    assert "Leave EXPECT out unless the task asks for an outcome" in prompt
    assert "Never one case per end node" in prompt
    # Since 2026-12-30 with one exception, the routes that give part marks or follow-through: four of eight Careful
    # questions were sent back by their review for those tests alone, and a case without EXPECT can't fail a round.
    assert "one answer for each branch giving part marks or follow-through" in " ".join(prompt.split())


def test_the_house_rules_are_in_the_prompt():
    """
    AUTHORING_RULES.md, approved 2026-10-02 (cleanup review C8). Until then
    these rules lived only in that draft and in Michele's own reviews, so
    every pipeline question needed them fixed by hand afterwards.
    """
    prompt = _prompt()
    # 1.2 follow-through earns full marks
    assert "earlier wrong answer scores 1" in prompt
    # 1.3 a randomised question's conclusion varies, about equally often; since 2026-10-15
    # the aim is in Teaching choices and the STACK how in STACK: Question variables
    assert "classification answer takes every value, about equally often" in prompt
    assert "draw the case first (`caso: rand(n)`)" in prompt
    # 1.5 only what the course has taught (the Author's since 2026-10-15)
    assert "Use only notions the course has taught by this point" in prompt
    # 1.4 unusual correct answers are tested
    assert "other answers the question must accept, written unusually" in prompt
    # 1.1 penalty is a setting (2026-10-09): a field the Author sets only when asked
    assert "`PENALTY:`" in prompt and "keeps its own (0 when new)" in prompt
    # 1.6 numbers the student types go through the shared check (2026-10-06)
    assert "Genuine_numbers_and_zero" in prompt and "inf,minf,infinity,und,ind" in prompt
    # 1.7 the worked solution stands alone (2026-10-06)
    assert "never refer to a source statement" in prompt


def test_the_randomisation_is_never_narrowed_to_pass_a_qtest():
    """Candidate from the 2026-10-02 live-test, adopted with the rewrite."""
    assert "Never narrow the plan's randomisation to make a qtest pass" in _prompt()


def test_the_prompt_documents_the_fields_the_author_writes():
    """The format section has to describe every section the Author is asked for."""
    prompt = build_author_system_prompt()
    for label in ("QUESTIONTEXT:", "INPUT <name>:", "PRT prt_<input>:", "NODE <n>:", "QTEST <n>:", "EXPECT <prt>:", "DEVIATIONS:"):
        assert label in prompt, label


def test_execute_tool_passes_bank_root_through_to_read_issue(monkeypatch):
    """
    Regression, confirmed live 2026-07-20: _execute_tool used to call
    execute_read_issue_tool() with no bank_root at all, so an on-demand
    read_issue tool call (Planner/Author choosing to look something
    up mid-conversation) always fell back to whichever bank QUESTION_BANK_ROOT
    defaults to — in a multi-bank setup, that silently returned a completely
    different, unrelated issue under the same number instead of the one in
    the bank the session was actually working in.
    """
    captured = {}

    def fake_execute_read_issue_tool(tool_input, bank_root=None):
        captured["bank_root"] = bank_root
        return "ok"

    monkeypatch.setattr(author, "execute_read_issue_tool", fake_execute_read_issue_tool)
    author._execute_tool("read_issue", {"number": 2}, bank_root="/path/to/linear-algebra-bank")
    assert captured["bank_root"] == "/path/to/linear-algebra-bank"


def test_tool_executor_binds_bank_root_for_the_backend_to_call(monkeypatch):
    """
    _tool_executor(bank_root) is what actually gets wired in as every
    agent's tool_executor= — the backend calls it as executor(name, input),
    so the returned callable must already have bank_root bound in rather
    than needing a third argument the backend never supplies.
    """
    captured = {}

    def fake_execute_read_issue_tool(tool_input, bank_root=None):
        captured["bank_root"] = bank_root
        return "ok"

    monkeypatch.setattr(author, "execute_read_issue_tool", fake_execute_read_issue_tool)
    executor = author._tool_executor(bank_root="/path/to/linear-algebra-bank")
    executor("read_issue", {"number": 2})
    assert captured["bank_root"] == "/path/to/linear-algebra-bank"


def test_a_full_rewrite_must_not_regress_an_earlier_fix():
    """Found live PR #40, 2026-07-19: a full rewrite fixing one problem silently dropped an earlier round's unrelated fix."""
    assert "A full rewrite must keep everything the previous round got right" in _prompt()


def test_the_author_is_told_how_a_section_is_deleted_and_created():
    """
    2026-09-17: a colleague needed a PRT deleted and the pipeline could not
    do it. The bridge had removed PRTs since 2026-07-28; what was missing was
    the instruction — a section absent from the fields is a section deleted,
    and nothing ever said so. Both the format description and the change
    instructions now do, including that a PRT goes together with its input
    and tags, and that a tag Author cannot see is a DEVIATIONS matter.
    """
    assert "Leaving a section out of a full rewrite, or replacing it with \"\" in a diff, deletes it" in _prompt()
    change = " ".join(_prompt().split())  # the Reply part, since 2026-10-21
    assert "To DELETE a section" in change
    assert "To CREATE one" in change
    assert "deleting the inputs it grades as well" in change
    assert "report it in DEVIATIONS instead of retrying" in change


def test_an_empty_diff_is_refused_after_a_reported_failure():
    """Live, three times: an empty diff after a failing check spent a whole validation round doing nothing."""
    change = " ".join(_prompt().split())  # the Reply part, since 2026-10-21
    assert "Never send it after a reported failure" in change


def test_the_items_the_audit_restored_stay():
    """
    2026-10-02: an independent old-vs-new audit of the first compression
    found instructions lost or changed in meaning. Each assertion is one of
    them; each was a rule the old prompt carried for a reason.
    """
    prompt = _prompt()
    # A plan section the teacher marked non-negotiable binds, not just GOAL/STRUCTURE.
    assert "GOAL and STRUCTURE always, others when marked" in prompt
    # Bare T/F means node 0: only valid on a one-node PRT.
    assert "`T`/`F` only for a one-node PRT" in prompt
    # A blank box is invalid, not wrong: it can't be a "trivially wrong" probe.
    assert "never a blank box" in prompt
    # Moodle rejects an input without its validation tag; nothing in code checks it.
    assert "Moodle rejects an input without its validation tag" in prompt
    # The tag stays next to its input (2026-11-24: the reason was wrong, both places follow the same review
    # option; a bank wanting feedback at the end gets it moved on saving, agents/bank_settings.py).
    assert "not in `<specificfeedback>`" in " ".join(prompt.split())
    # Which test or flag: from the recipes sheet, not derived.
    assert "the Grading_recipes sheet; don't derive" in prompt
    # A randomised question needs a real question note.
    assert "Required when the question is randomised" in prompt
    # Constructs no sheet covers still get the full docs.
    assert "Use it for a construct no sheet covers (GeoGebra, JSXGraph)" in prompt


def test_the_second_audit_items_stay():
    """
    2026-10-02, a second independent audit of the restored prompt: an absent
    section deletes only in a full rewrite (in a diff, absent means untouched);
    the logged /* */ trap includes [[jsxgraph]] JavaScript (2026-08-26); a
    doubtful unusual form means fixing the grading, not dropping the case
    (house rule 1.4); "DEVIATIONS:" must not read as a label to echo.
    """
    prompt = _prompt()
    assert "never in CASText or a `[[jsxgraph]]`'s JavaScript" in prompt
    assert "fix the grading, not the case" in prompt
    # "never blank or -1" went on 2026-10-13: the parser now reads both as
    # "the tree ends here" (agents/prt_qtest_format.py), so it is code's job.
    assert "omit to end the tree)" in prompt
    assert "`DEVIATIONS:` only if you deviated from a plan" in prompt


def test_the_prompt_names_every_input_key_the_parser_accepts_and_the_elif_block():
    """Round of 2026-10-12: the Author invented VALIDATOR:/ALLOWEMPTY: and wrote [[elseif]];
    the prompt named neither the keys nor [[elif]]."""
    from agents.author import build_author_system_prompt
    from agents.moodle_import_defaults import INPUT_DEFAULTS

    prompt = build_author_system_prompt()
    assert all(f"`{key.upper()}:`" in prompt for key, _ in INPUT_DEFAULTS)
    assert "go comma-separated in `OPTIONS:`" in prompt
    assert '[[elif test="d"]]' in prompt


def test_the_model_answer_is_a_question_variable():
    """
    Michele, 2026-10-19: the Author didn't always use a question variable as
    an input's model answer. The name doesn't matter ("we just have to refer
    to the QV"): TANS is a question variable, never an expression written in
    the input, and the qtests and the worked solution reuse it.
    """
    prompt = _prompt()
    assert "the model answer: always a question variable" in prompt
    assert "never an expression written here" in prompt
    assert "the qtests and the worked solution reuse it" in prompt
    assert "named after the input" not in prompt


def test_the_reply_rules_are_in_the_instructions_and_the_message_points_at_them():
    """
    2026-10-21 (Michele): the rules on the two reply forms moved word for word
    from the message template to the Author's Reply part, where a person sees
    and edits them and the cap counts them; one line of the message points there.
    """
    from agents.question_editor import UNIFIED_CHANGE_INSTRUCTIONS_TEMPLATE

    assert "## Reply Reply with exactly one of the two forms below" in _prompt()  # _prompt() folds whitespace
    assert "Reply with exactly one" not in UNIFIED_CHANGE_INSTRUCTIONS_TEMPLATE
    assert UNIFIED_CHANGE_INSTRUCTIONS_TEMPLATE.rstrip().endswith("your instructions' Reply part gives.")
