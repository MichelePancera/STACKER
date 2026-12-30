"""
Starting from a question or a plan that already exists (Michele, 2026-11-26; the open bank, steps 6-7):
the Planner's plans read by the finder and readers, start_from, the draft locked as saved, where the plan came
from kept on the branch (agents/plan_origin.py), and the build after the lock: the question as it is when the
plan is unchanged, proposed whole with what changed otherwise. Also the regression of that day: ours was built
without the code tools its pipeline file turns on. No model, no engine, no git.
"""

from types import SimpleNamespace

from agents.docs_reader import PROPOSED_WHOLE, PlanShelfItem, WholeChoice, consult, plans_corpus
from agents.plan_library import PlanEntry
from agents.plan_origin import (ORIGIN_LABEL, Origin, as_new_question, latest_origin, origin_xml_path, read_origin,
                                unchanged)
from agents.plan_search import PlanIndex
from agents.planner import PLANNER_TOOLS, build_planning_signal_executor
from agents.similar_questions import START_FROM, SimilarQuestions
from tests.test_docs_reader import Docs

PLAN = ("GOAL (non-negotiable): differentiate a power of x\nSTRUCTURE (non-negotiable): Single part: the derivative\n"
        "RANDOMIZATION (negotiable): - k: integer 2..6\nREFERENCE POINTERS (optional): (none)\n"
        "ADDITIONAL LANGUAGES (optional): (none)")


def _entry(key: str, title: str, kind: str = "library", plan: str = "") -> PlanEntry:
    return PlanEntry(id=f"{kind}:{key}", title=title, kind=kind, topic="Calculus", licence="CC BY-SA 4.0",
                     source=f"{key}.xml", rows=f"GOAL | {title.lower()}\nKEYWORDS | derivative power rule\n"
                     "PART 1 ASK | the derivative\nPART 1 BOX | algebraic\nPART 1 ANSWER | k*x^(k-1)",
                     words=True, plan=plan, path=key)


LIBRARY = {e.id: e for e in [_entry("Calculus/power", "Diff of one power"),
                             _entry("Calculus/chain", "Chain rule derivative")]}


def _reading_similar(reader):
    docs = Docs(finder=["PAGES:\nlibrary:Calculus/power\nlibrary:Calculus/chain"], reader=reader)
    return SimilarQuestions(k=3, index=PlanIndex(LIBRARY), readers=lambda: (docs, docs)), docs


# --- The Planner's search, read like the documentation --------------------------------------------------

def test_with_the_readers_a_plan_proposed_whole_comes_first_with_where_from_why_and_what_differs():
    def reader(message):
        if "THE PART (library:Calculus/power)" in message:
            assert "THIS IS THE WHOLE QUESTION" in message, "a plan read in one piece may be proposed whole"
            return "WHOLE\nWHY: a power of x, differentiated\nDIFFERS: nothing"
        return "NOTHING"
    similar, docs = _reading_similar(reader)
    found = similar.search("derivative of a power")
    assert found.startswith("SIMILAR QUESTIONS:\n\nPROPOSED WHOLE")
    assert "Diff of one power — FROM: the open bank (Calculus/power.xml, CC BY-SA 4.0)" in found
    assert "ID: library:Calculus/power\nWHY: a power of x, differentiated\nDIFFERS: nothing" in found
    assert "ALSO CLOSE: Chain rule derivative (ID: library:Calculus/chain" in found
    assert len(similar.responses) == len(docs.calls), "every finder and reader call is kept for the costs"


def test_without_the_readers_the_list_is_code_s_as_before_with_ids():
    found = SimilarQuestions(k=3, index=PlanIndex(LIBRARY)).search("derivative of a power")
    assert "ID: library:Calculus/power" in found and "PROPOSED WHOLE" not in found


def test_one_search_proposes_at_most_two_plans_whole():
    items = {f"p{n}": PlanShelfItem(f"P{n}", "T", "asks", f"GOAL: plan {n}", f"src {n}") for n in range(3)}
    docs = Docs(finder=["PAGES:\np0\np1\np2"], reader=lambda m: "WHOLE\nWHY: fits\nDIFFERS: nothing")
    found = consult("a request", docs, docs, corpus=plans_corpus(items), rounds=1)
    assert [c.key for c in found.wholes] == ["p0", "p1"]


# --- start_from and the draft locked as saved ------------------------------------------------------------

def test_start_from_saves_the_plan_it_names_and_says_where_it_comes_from():
    similar = SimilarQuestions(k=3, index=PlanIndex(LIBRARY))
    similar.search("derivative of a power")
    started = []
    execute, _outcome = build_planning_signal_executor(similar=similar, start_from=lambda e, p: started.append((e.id, p)))
    said = execute(START_FROM, {"id": "library:Calculus/power"})
    assert started and started[0][0] == "library:Calculus/power" and "GOAL" in started[0][1]
    assert said.startswith("Saved as your first draft, exactly as found, from the open bank (Calculus/power.xml, CC BY-SA 4.0)")
    # The bench of 2026-11-26 (O6): a change agreed in words but never saved was built as the plan found.
    assert "Any change you agree is in the plan only once you save it with save_plan_draft." in said
    refused = execute(START_FROM, {"id": "library:Nowhere"})
    assert refused.startswith("Error: No plan 'library:Nowhere' was shown.") and "library:Calculus/power" in refused
    assert START_FROM in {tool["name"] for tool in PLANNER_TOOLS}


def test_a_bank_question_starts_from_the_plan_the_teacher_agreed():
    entry = _entry("Test bank/calculus/power", "Power", kind="bank", plan="GOAL: the teacher's agreed plan")
    similar = SimilarQuestions(k=3, index=PlanIndex({entry.id: entry}))
    similar.search("derivative of a power")
    assert similar.start(entry.id)[1] == "GOAL: the teacher's agreed plan"


def test_finalize_plan_as_saved_locks_the_draft_saved_last_without_retyping_it():
    execute, outcome = build_planning_signal_executor(saved_plan=lambda: "THE SAVED DRAFT")
    execute("finalize_plan", {"as_saved": True})
    assert outcome.finalized_plan == "THE SAVED DRAFT"
    execute2, outcome2 = build_planning_signal_executor(saved_plan=lambda: "")
    assert execute2("finalize_plan", {"as_saved": True}).startswith("Error: no draft is saved yet")
    assert outcome2.finalized_plan is None


# --- Where the plan came from ------------------------------------------------------------------------------

def _log(origin: Origin) -> str:
    """The question's log as the planning session writes it (agents/planning_session.py's _commit_outcome)."""
    from agents.question_metadata import MetadataEntry, append_entry, next_sequence
    return append_entry("", MetadataEntry(sequence=next_sequence(""), agent="planner", body=origin.body(),
                                          fetched_files=[], recommended_files=[], round_label=ORIGIN_LABEL))

def test_the_origin_is_written_in_the_log_and_read_back():
    origin = Origin(id="library:Calculus/power", kind="library", title="Diff of one power", source="Calculus/power.xml",
                    path="Calculus/power", where="the open bank (Calculus/power.xml, CC BY-SA 4.0)", plan=PLAN)
    assert read_origin(origin.body()) == origin
    assert latest_origin(_log(origin)) == origin


def test_unchanged_ignores_spaces_and_the_last_optional_sections_but_not_a_real_change():
    origin = Origin("i", "library", "t", "s", "p", "w", PLAN)
    retyped = PLAN.replace("differentiate a power", "differentiate  a\npower").split("REFERENCE POINTERS")[0]
    assert unchanged(origin, retyped)
    assert not unchanged(origin, PLAN.replace("2..6", "2..9"))
    assert not unchanged(Origin("i", "library", "t", "s", "p", "w", ""), PLAN)


def test_the_origin_s_question_becomes_the_new_one_s_name_and_loses_its_idnumber():
    xml = "<quiz><question type=\"stack\"><name>\n<text>Old</text>\n</name><idnumber>Q7</idnumber><x/></question></quiz>"
    made = as_new_question(xml, "Power rule")
    assert "<text>Power rule</text>" in made and "<idnumber>" not in made and "<x/>" in made


def test_the_origin_s_question_is_found_in_the_open_bank_or_in_the_person_s_bank(tmp_path, monkeypatch):
    open_bank = tmp_path / "open"
    (open_bank / "questions" / "Calculus" / "power").mkdir(parents=True)
    (open_bank / "questions" / "Calculus" / "power" / "power.xml").write_text("<quiz/>", encoding="utf-8")
    monkeypatch.setenv("OPEN_BANK_DIR", str(open_bank))
    library = Origin("library:Calculus/power", "library", "t", "Calculus/power.xml", "Calculus/power", "w", PLAN)
    assert origin_xml_path(library).endswith("power.xml")
    bank = tmp_path / "mine"
    (bank / "questions" / "calculus" / "power").mkdir(parents=True)
    (bank / "questions" / "calculus" / "power" / "power.xml").write_text("<quiz/>", encoding="utf-8")
    monkeypatch.setattr("agents.question_banks.list_known_banks",
                        lambda: [SimpleNamespace(name="Test bank", path=str(bank))])
    mine = Origin("bank:Test bank/calculus/power", "bank", "t", "Test bank/calculus/power", "", "w", PLAN)
    assert origin_xml_path(mine).endswith("power.xml")
    assert origin_xml_path(Origin("bank:Other/x", "bank", "t", "Other/x", "", "w", PLAN)) == ""


# --- The build after the lock ------------------------------------------------------------------------------

def test_start_from_origin_gives_the_question_as_it_is_for_an_unchanged_plan_else_whole_with_the_change(monkeypatch):
    import agents.planned_authoring as pa
    origin = Origin("library:Calculus/power", "library", "Diff of one power", "Calculus/power.xml", "Calculus/power",
                    "the open bank (Calculus/power.xml, CC BY-SA 4.0)", PLAN)
    log = _log(origin)
    monkeypatch.setattr("agents.question_bank.session_baseline_sequence", lambda session, path, bank_root=None: 0)
    monkeypatch.setattr("agents.plan_origin.origin_question", lambda o, title: "<quiz><question type=\"stack\"/></quiz>")
    monkeypatch.setattr("agents.question_fields_bridge.render_fields_view", lambda model: "FIELDS")
    monkeypatch.setattr("agents.question_model.parse_question_xml", lambda xml: object())
    as_is = pa._start_from_origin(object(), "calculus/power.xml", log, PLAN)
    assert as_is == {"existing_xml": "<quiz><question type=\"stack\"/></quiz>", "existing_fields": "FIELDS",
                     "as_is": origin.where}
    changed = pa._start_from_origin(object(), "calculus/power.xml", log, PLAN.replace("2..6", "2..9"))
    whole = changed["start_from"]
    assert isinstance(whole, WholeChoice) and whole.text == "FIELDS" and whole.source == origin.where
    assert "2..9" in whole.differences
    assert pa._start_from_origin(object(), "calculus/power.xml", "no origin here", PLAN) == {}


def _engine(monkeypatch, problems=(), passed=True):
    from agents.authoring_loop import EngineChecked
    from agents.qtest_observation import Observation
    check = SimpleNamespace(passed=passed, messages=["ok" if passed else "PRT prt1 fails"], connection_error="",
                            observations=[])
    monkeypatch.setattr("agents.authoring_loop.check_with_engine",
                        lambda xml, client, bank_root, steps_off=(), missed_before=None: EngineChecked(xml=xml + "<!--checked-->",
                                                                     observation=Observation(xml=xml, problems=list(problems)),
                                                                     check_result=None if problems else check))
    monkeypatch.setattr("agents.seed_choice.deploy_checked_seeds", lambda xml, client: xml)
    monkeypatch.setattr("agents.question_fields_bridge.render_fields_view", lambda model: "FIELDS")
    monkeypatch.setattr("agents.question_model.parse_question_xml", lambda xml: object())
    monkeypatch.setattr("agents.retrieved_authoring.log_check", lambda *a, **k: None)


def test_a_question_as_it_is_that_passes_is_built_with_no_author_call(monkeypatch):
    import agents.retrieved_authoring as ra
    _engine(monkeypatch)
    monkeypatch.setattr(ra, "propose_and_validate_question", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no Author")))
    result = ra.build_question(object(), PLAN, question_title="Power", existing_xml="<quiz/>", existing_fields="F",
                               stack_api_client=object(), as_is="the open bank (x)")
    assert result.succeeded and result.rounds_used == 0 and result.final_xml.endswith("<!--checked-->")
    assert result.deviations == "Built as it is, from the open bank (x): no Author call."


def test_a_question_as_it_is_that_fails_a_check_goes_to_the_author_with_only_that_to_fix(monkeypatch):
    import agents.retrieved_authoring as ra
    _engine(monkeypatch, passed=False)
    asked = {}

    def author(backend, plan, fields, instruction, *a, **k):
        asked.update(instruction=instruction, fields=fields, xml=k["existing_xml"])
        return SimpleNamespace(succeeded=True, final_xml="<quiz/>", final_fields="F", stopped_reason="passed",
                               rounds_used=1, history=[], deviations="", round_failures=[], observations=[],
                               answers_tried="")
    monkeypatch.setattr(ra, "propose_and_validate_question", author)
    monkeypatch.setattr(ra, "select_references",
                        lambda *a, **k: SimpleNamespace(selected=[], reference_text="", signalled=True, response=None))
    ra.build_question(object(), PLAN, question_title="Power", existing_xml="<quiz/>", existing_fields="F",
                      stack_api_client=object(), as_is="the open bank (x)")
    assert asked["instruction"].startswith("This question was taken as it is, from the open bank (x)")
    assert "PRT prt1 fails" in asked["instruction"] and asked["fields"] == "F"


def test_a_changed_plan_gives_the_author_its_origin_as_the_draft_to_change(monkeypatch):
    """Since 2026-11-28 the question a plan was started from is the Author's current draft, not reading beside a
    blank one: a small change can then be a diff of it from the first round (the reply's half rule)."""
    import agents.retrieved_authoring as ra
    seen = {}

    def author(backend, plan, fields, instruction, *a, **k):
        seen.update(reference=k["reference_text"], fields=fields, instruction=instruction, xml=k["existing_xml"])
        return SimpleNamespace(succeeded=False, final_xml=None, final_fields=None, stopped_reason="exhausted_rounds",
                               rounds_used=1, history=[], deviations="", round_failures=[], observations=[],
                               answers_tried="")
    monkeypatch.setattr(ra, "propose_and_validate_question", author)
    monkeypatch.setattr(ra, "select_references",
                        lambda *a, **k: SimpleNamespace(selected=[], reference_text="", signalled=True, response=None))
    choice = WholeChoice("Diff of one power", "the plan was started from this question", "k up to 9", "FIELDS", "the open bank")
    ra.build_question(object(), PLAN, question_title="Power", stack_api_client=object(), start_from=choice)
    assert seen["fields"] == "FIELDS", "the found question is the draft the Author changes"
    assert seen["instruction"].startswith("The draft is Diff of one power (the open bank), found for this plan.")         and seen["instruction"].endswith("k up to 9")
    assert PROPOSED_WHOLE not in seen["reference"], "not shown twice"
    assert seen["xml"] == "", "a new question: nothing of the bank is overwritten"

    # A question found with no fields to give (none on this machine) is still proposed as reading, as before.
    ra.build_question(object(), PLAN, question_title="Power", stack_api_client=object(),
                      start_from=WholeChoice("Diff of one power", "why", "k up to 9", "", "the open bank"))
    assert seen["fields"] == "" and seen["reference"].startswith(f"{PROPOSED_WHOLE}\n=== Diff of one power (whole) ===")


def test_ours_is_built_with_the_code_tools_its_pipeline_file_turns_on(monkeypatch):
    """Regression (2026-11-26): planned_authoring called ours' build without them, so in the app ours had no
    tidy tools, no docs desk and no examples, whatever its file said."""
    from agents.build_blocks import _author_tools
    from agents.concierge import ParsedConciergeDecision
    from agents.pipelines import get
    from agents.planned_authoring import _run_one_question_session
    from agents.planner import ParsedPlannerDecision
    from agents.retrieved_authoring import BuildResult
    from tests.test_session_loop import _qtest_session_harness
    monkeypatch.setenv("PIPELINE", "standard")
    builds = _qtest_session_harness(
        monkeypatch, [BuildResult(succeeded=True, final_xml="<quiz/>", final_fields="F", stopped_reason="passed")],
        [ParsedPlannerDecision(decision="APPROVE", plan_changed=False, keep_draft=True, revised_plan="",
                               feedback_to_author="")], [])
    _run_one_question_session(ParsedConciergeDecision(mode="EDIT", bank_name="Test bank", relative_path="algebra/roots.xml"),
                              object(), object(), object(), object())
    expected = _author_tools(get("standard").settings)
    assert builds[0]["code_tools"] == expected and "docs_reader" in expected and "whole_examples" in expected


# --- Golden questions on the shelves (agents/golden.py, 2026-11-26) -----------------------------------------

def test_a_golden_example_is_always_on_the_author_s_shelf_and_comes_with_why_it_is_golden():
    from agents.docs_reader import ReferenceDesk, examples_corpus
    from agents.examples_catalog import Example
    plain = Example("Topics/Algebra/plain", "Plain", "STACK library collection", fields="QUESTIONTEXT:\n<p>x</p>")
    golden = Example("open:Golden/one", "Golden one", "open bank question", fields="QUESTIONTEXT:\n<p>g</p>",
                     golden=True, golden_why="Every route has its own test.")
    desk = ReferenceDesk("matrix eigenvalues", None, None, sheets={}, docs=False,
                         examples={plain.id: plain, golden.id: golden})
    assert golden.id in desk._corpus("matrix eigenvalues", "").known, "on the shelf whatever the words"
    text, _source = examples_corpus({golden.id: golden}, wholes=True).whole(golden.id)
    assert text.startswith("WHY IT IS A GOLDEN QUESTION:\nEvery route has its own test.\n\nQUESTIONTEXT:")


def test_a_golden_plan_is_said_to_be_golden_and_read_with_why_but_saved_without_it():
    entry = _entry("Golden/one", "Golden one")
    entry.kind, entry.golden, entry.golden_why = "open", True, "Every route has its own test."
    seen = []
    docs = Docs(finder=[f"PAGES:\n{entry.id}"], reader=lambda m: seen.append(m) or "NOTHING")
    similar = SimilarQuestions(k=3, index=PlanIndex({entry.id: entry}), readers=lambda: (docs, docs))
    similar.search("derivative of a power")
    assert any("WHY IT IS A GOLDEN QUESTION:\nEvery route has its own test." in m for m in seen)
    assert similar.start(entry.id)[1].startswith("GOAL"), "the draft is the plan alone"
    from agents.similar_questions import where_from
    assert where_from(entry).endswith(", a golden question")


def test_the_planner_s_summary_lists_what_passed_with_imperfections():
    from agents.retrieved_authoring import WARNINGS_HEADING, BuildResult, summarize_build_result
    passed = BuildResult(succeeded=True, final_xml="<quiz/>", final_fields="F", stopped_reason="passed",
                         warnings=["Variant 3, question text: a coefficient 0 or ±1 printed: `1x`."])
    text = summarize_build_result(passed)
    assert f"{WARNINGS_HEADING}\n- Variant 3, question text: a coefficient 0 or ±1 printed: `1x`." in text
    assert WARNINGS_HEADING not in summarize_build_result(BuildResult(succeeded=True, final_xml="<quiz/>",
                                                                      final_fields="F", stopped_reason="passed"))


# --- The cards: the person chooses (2026-11-26) --------------------------------------------------------------

def test_the_cards_buttons_are_read_as_choices():
    from agents.similar_questions import parse_choice
    assert parse_choice("[[start_from:bank:Test bank/a/b]]") == ("start_from", "bank:Test bank/a/b")
    assert parse_choice("[[build_as_is:library:X]]") == ("build_as_is", "library:X")
    assert parse_choice("[[none_of_these]]") == ("none_of_these", "")
    assert parse_choice("start from the first one") is None


def test_show_similar_puts_the_plans_it_names_on_cards_with_why_and_what_differs():
    def reader(message):
        return "WHOLE\nWHY: a power of x\nDIFFERS: nothing" if "THE PART (library:Calculus/power)" in message else "NOTHING"
    similar, _docs = _reading_similar(reader)
    similar.search("derivative of a power")
    shown = []
    execute, _outcome = build_planning_signal_executor(similar=similar, show_similar=lambda ids: shown.append(
        similar.candidates(ids, question_xml=lambda e: "<quiz/>")) or "“Diff of one power”")
    said = execute("show_similar", {"ids": ["library:Calculus/power"]})
    (card,) = shown[0]
    assert card["title"] == "Diff of one power" and card["why"] == "a power of x" and card["differs"] == "nothing"
    assert card["xml"] == "<quiz/>" and card["plan"].startswith("GOAL") and card["where"].startswith("the open bank")
    assert said.startswith("Shown to the user as cards: “Diff of one power”.")


def test_a_plan_proposed_whole_is_shown_even_when_the_planner_leaves_it_out():
    """Issue #67: the Planner judged one unfit for a missing hint, and the person never saw it."""
    similar, _docs = _reading_similar(lambda m: "WHOLE\nWHY: fits\nDIFFERS: no hint")
    similar.search("derivative of a power")
    whole = [choice.key for choice in similar.wholes]
    assert len(whole) > 1, "two proposed whole, or this shows nothing"
    assert [card["id"] for card in similar.candidates(whole[1:2])][:2] == [whole[1], whole[0]], "the named one first"
    assert len(similar.candidates(whole)) == len(whole), "none twice"
    assert similar.candidates([]) == []


def test_a_draft_written_out_from_a_plan_proposed_whole_is_known_to_come_from_it():
    """The open bank test (O4 on Sonnet): "adapted from the library question Int_exp_1", saved by hand: code keeps
    where it came from, so the author starts from that question."""
    def reader(message):
        return "WHOLE\nWHY: fits\nDIFFERS: nothing" if "THE PART (library:Calculus/power)" in message else "NOTHING"
    similar, _docs = _reading_similar(reader)
    similar.search("derivative of a power")
    from agents.similar_questions import plan_text_of
    taken = plan_text_of(LIBRARY["library:Calculus/power"]) + "\nFEEDBACK: one more hint."
    assert similar.close_to(taken).id == "library:Calculus/power"
    assert similar.close_to("GOAL: integrate a rational function by partial fractions") is None


def _new_draft(bank):
    """A brand-new question's draft on a real branch of the test bank (tests/test_planning_session.py's way)."""
    from agents.question_bank import commit_progress, start_editing_session
    from agents.question_metadata import MetadataEntry, append_entry, new_metadata_file
    from agents.question_plan import new_plan_file
    relative_path = "calculus/power/power.xml"
    session, _ = start_editing_session(relative_path=None, bank_root=bank)
    session.pr_url = "https://github.com/example/repo/pull/1"
    metadata = append_entry(new_metadata_file(relative_path),
                            MetadataEntry(sequence=1, agent="concierge", body="Question reserved."))
    commit_progress(session, relative_path, "", "Start new question (empty stub)", metadata_content=metadata,
                    plan_content=new_plan_file(relative_path))
    return session, relative_path


def _planning_with_cards(monkeypatch):
    import agents.planning_session as ps
    monkeypatch.setattr(ps, "SimilarQuestions", lambda k=3, readers=None, question="":
                        SimilarQuestions(k=3, index=PlanIndex(LIBRARY), question=question))
    ps.named = []   # the found question is shown under the new one's own name, not its first owner's (T50, 2026-12-30)
    monkeypatch.setattr("agents.plan_origin.origin_question", lambda origin, title: ps.named.append(title) or "<quiz/>")
    return ps


def test_build_it_as_it_is_on_a_card_locks_the_found_plan_with_no_planner_turn(bank, monkeypatch):
    from tests.test_planning_session import _ToolCallingBackend
    ps = _planning_with_cards(monkeypatch)
    session, relative_path = _new_draft(bank)
    backend = _ToolCallingBackend([([("similar_questions", {"words": "derivative of a power"}),
                                     ("show_similar", {"ids": ["library:Calculus/power"]})], "Two cards: which?")])
    monkeypatch.setattr("builtins.input", lambda prompt="": "[[build_as_is:library:Calculus/power]]")
    plan, _responses, _languages, _settings = ps.run_planning_session(session, relative_path, backend)
    from agents.similar_questions import plan_text_of
    found = plan_text_of(LIBRARY["library:Calculus/power"])
    assert ps.named[-1] == "Power"
    # The plan locked is the found one (the build then makes its question as it is: plan_origin.unchanged).
    assert unchanged(Origin("i", "library", "t", "s", "p", "w", found), plan)
    assert len(backend.calls) == 1, "the button locks it: no Planner turn after the choice"
    # The choices log (agents/search_choices.py): searched, the card shown, taken as it is, once.
    from agents import search_choices
    kinds = [(line["kind"], line.get("how", "")) for line in search_choices.read()]
    assert kinds == [("searched", ""), ("shown", ""), ("chosen", "build_as_is")]
    assert {line["question"] for line in search_choices.read()} == {relative_path}


def test_start_from_on_a_card_tells_the_planner_and_puts_every_change_in_the_plan(bank, monkeypatch):
    from tests.test_planning_session import _ToolCallingBackend
    ps = _planning_with_cards(monkeypatch)
    session, relative_path = _new_draft(bank)
    backend = _ToolCallingBackend([
        ([("similar_questions", {"words": "derivative of a power"}),
          ("show_similar", {"ids": ["library:Calculus/power"]})], "One card: start from it?"),
        ([("abandon_session", {})], "Stopping."),
    ])
    monkeypatch.setattr("builtins.input", lambda prompt="": "[[start_from:library:Calculus/power]]")
    ps.run_planning_session(session, relative_path, backend)
    told = backend.calls[1]["user_message"]
    assert "The user chose to start from “Diff of one power”" in told
    assert "put every change, the question's too, in the plan with save_plan_draft" in told


def test_code_measures_how_much_of_the_found_question_changed_and_calls_it_variant_or_new():
    """Michele, 2026-11-28: less than half changed is a variant of the found question, more a new one; measured by
    code on the fields, not taken from the model's own guess."""
    from agents.plan_origin import changed_share, variant_or_new
    fields = "\n".join(f"LINE {n}: x^{n}" for n in range(10))
    assert changed_share(fields, fields) == 0.0
    one_changed = fields.replace("LINE 3: x^3", "LINE 3: x^5")
    assert 0 < changed_share(fields, one_changed) < 0.5 and variant_or_new(changed_share(fields, one_changed)) == "variant"
    rewritten = "\n".join(f"OTHER {n}: y^{n}" for n in range(10))
    assert changed_share(fields, rewritten) == 1.0 and variant_or_new(1.0) == "new"


def test_a_build_from_a_found_question_reports_its_share_changed(monkeypatch):
    import agents.retrieved_authoring as ra
    from agents.docs_reader import WholeChoice

    def author(backend, plan, fields, instruction, *a, **k):
        return SimpleNamespace(succeeded=True, final_xml="<quiz/>", final_fields=fields.replace("k up to 5", "k up to 9"),
                               stopped_reason="passed", rounds_used=1, history=[], deviations="", round_failures=[],
                               observations=[], answers_tried="", warnings=[])
    monkeypatch.setattr(ra, "propose_and_validate_question", author)
    monkeypatch.setattr(ra, "select_references",
                        lambda *a, **k: SimpleNamespace(selected=[], reference_text="", signalled=True, response=None))
    monkeypatch.setattr(ra, "_review_probes", lambda *a, **k: "", raising=False)
    found = "\n".join(["QUESTIONTEXT: differentiate x^k", "k up to 5", "PRT prt1", "NODE 0", "TANS: k*x^(k-1)"])
    result = ra.build_question(object(), PLAN, question_title="Power", stack_api_client=object(),
                               start_from=WholeChoice("Diff of one power", "why", "k up to 9", found, "the open bank"))
    assert result.variant_or_new == "variant" and 0 < result.changed_from_origin < 0.5
