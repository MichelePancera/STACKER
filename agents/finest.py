"""
The Finest pipeline's build: the best question we know how to make, cost and time second (Michele, 2026-12-29: "a
pipeline that maximises the quality of the final question").

A locked plan in, a BuildResult out, as every build block (agents/build_blocks.py):

1. The AI author writes the question as in Careful (agents/retrieved_authoring.py: the docs desk, STACK's checks, its
   rounds), on a stronger model and told what an excellent question is (EXCELLENT).
2. The exam (agents/exam.py): the examiner, who sees the question as a student does and never how it marks, writes
   what students will type and what each answer deserves. Code types it all. Where STACK disagrees, the marking judge
   says who is wrong; only what the judge upholds is a fault.
3. The author reads its own question as it came out: each answer of the exam with the mark and the feedback it met,
   the faults upheld, the worked solution of two variants, every variant's values, what the build's checks left for
   a review. It mends the faults and makes the teaching better, once.
4. A second exam, on other variants, and the first one again, by code. A fault upheld goes back once more, alone.
   The version with the fewest faults is the question; a later one wins a tie.

A change to a question already there is made, examined and mended (steps 1, 2, 4); nothing else is improved unasked.
Measured 2026-12-29 (the log): steps 2 to 4 made the question better on 5 of 5, read blind; the exam found no unfair
mark in any of them, so what it gives is the feedback read back, and the assurance.
The practice students don't try it afterwards: the exam did, and what it leaves goes to the review (BuildResult.exam).
"""

from typing import Optional

from agents import exam
from agents.authoring_loop import propose_and_validate_question
from agents.guide_work import _failing_tests, _loose_words
from agents.progress_log import emit
from agents.retrieved_authoring import _WRITE_INSTRUCTION, BuildResult, build_question, tell_warnings

# What the author is told an excellent question is, when it writes and when it reads its question again
# (agent-facing wording: DRAFT for Michele, 2026-12-29).
EXCELLENT = """\
This question must be excellent, not only correct. Where the plan is silent, decide as the best teacher you know would:
- The student knows at one reading what to do, in what form to answer and how to type it. No word or symbol the text doesn't explain or the course hasn't taught.
- It asks for understanding as well as a routine, as far as the plan allows: the data are chosen so that the usual misconception gives a different answer, and the feedback and the worked solution say why, not only how.
- Every right answer, in any form the text allows, gets full marks. The right value in another form is told kindly that it is right and which form is asked.
- Each mistake students really make on this question has a branch of its own. Its feedback names what this student did, in this variant's numbers, and gives the next step to take, never the answer. The last branch, for a mistake nobody foresaw, gives a check the student can do on their own answer.
- A later part that follows rightly from the student's own wrong earlier answer gets full marks and is told so, unless the plan says otherwise.
- The variants are equally hard and all worth asking: no 0, 1, equal numbers or coincidence that lets a wrong method through, unless that case is the point. A conclusion that can vary does.
- The worked solution takes this variant's numbers one step a line, says why each step is taken, writes no step the numbers make empty, and ends with a check a student could make.
- Feedback is two or three short sentences: one thing to see, one thing to do. A right answer needs one.
- A test case for each branch that tells students something of its own."""

_READ_AGAIN = """\
The question is written and passes STACK's checks. Below is how it came out: read it as its teacher, and as a student who got it wrong. Then change it:
1. Mend every fault listed, at its cause, and add a test case that would catch it again.
2. For each answer of the exam: does the feedback fit the mistake that was made? A mistake met with general words gets a branch of its own; words that don't fit are put right.
3. The list of variants: two that are nearly the same, one much harder than the others, or too few that need what the question is for: change the draw.
4. Whatever else falls short of the list above, in the text and the worked solution as they are displayed. Cut what a student would skip.
A mistake few students make needs no branch. Keep what is already good, word for word, and what is asked as it is."""

_MEND = """\
The question passes STACK's checks, but its exam found the faults below. Mend each at its cause, add a test case that would catch it again, and change nothing else."""


def _bill(responses: list):
    """(agent, message) -> its reply, through the app's backend, each call counted with the build's."""
    from agents.backend_router import build_backend
    from agents.definitions import agent_prompt

    def ask(agent: str, message: str) -> str:
        response = build_backend(agent_name=agent).generate(system_prompt=agent_prompt(agent), user_message=message,
                                                            agent_label=agent, strip_code_fence=False)
        responses.append(response)
        return getattr(response, "text", "") or ""
    return ask


def _left(result, client) -> list:
    """What the build's checks only tell a review: its own tests that end elsewhere, a clumsy display, a way round it."""
    from agents.qtest_observation import as_shown_with_full_marks
    return ([f"A test case of its own disagrees: {line}" for line in _failing_tests(result)]
            + [f"{_loose_words(one)} gets full marks on some variant: a fault, if the text asks to change its form."
               for one in as_shown_with_full_marks(result.final_xml, client)]
            + [str(line) for line in result.warnings or []])


def _sat(sittings: list) -> str:
    return "\n".join(f"- variant {s.variant}, {s.answers()} ({s.why}): {s.got()}. The student reads: "
                     f"{' '.join(s.feedback.split())[:700] or 'nothing'}" for s in sittings)


def _faults(version) -> list:
    return [f"{version.sittings[i].answers()}, on a variant whose question note is "
            f"\"{' '.join(version.room.note(version.sittings[i].seed).split())}\": {version.sittings[i].got()}. {why}"
            for i, why in version.upheld.items()]


class _Version:
    """One version of the question and its exam."""

    def __init__(self, result, client):
        self.result, self.room = result, exam.Room(result.final_xml, client)
        self.sittings, self.upheld, self.remarks = [], {}, []

    def take(self, sittings: list, ask) -> None:
        """More answers sat, their disagreements judged."""
        first = len(self.sittings)
        self.sittings += sittings
        self.upheld.update({first + i: why for i, why in exam.dispute(self.room, sittings, ask).items()})


def _examined(version, plan: str, variants: int, skip: int, ask, before: list = ()) -> None:
    """The version sits an exam of its own and, by code alone, the answers of the versions before it."""
    chosen = exam.spread(len(version.room.seeds), variants, skip)
    emit("examiner", "writing_exam", "Writing what students will type, right and wrong, without seeing how it marks…")
    written, version.remarks = exam.write_exam(version.room, plan, chosen, ask)
    met = {(s.seed, s.answers()) for s in before}
    written = [s for s in written if (s.seed, s.answers()) not in met]
    emit("pipeline", "sitting_exam", f"Typing {len(written)} answers into the question"
         + (f", and {len(before)} from before" if before else "") + "…")
    version.take(version.room.sit_again(list(before)) + version.room.sit_all(written), ask)
    emit("pipeline", "exam_sat", f"{len(version.sittings)} answers typed: "
         + (f"{len(version.upheld)} marked unfairly." if version.upheld else "each marked as it deserves."))


def _as_it_came_out(version, client) -> str:
    """The question read back to its author."""
    room = version.room
    faults = _faults(version) + _left(version.result, client)
    two = [room.seeds[v - 1] for v in exam.spread(len(room.seeds), 2)]
    parts = [("FAULTS", "\n".join(f"- {line}" for line in faults) or "None."),
             ("THE EXAM, ANSWER BY ANSWER", _sat(version.sittings)),
             ("WHAT AN EXAMINER SAYS OF THE TEXT (it may be mistaken)", "\n".join(f"- {r}" for r in version.remarks)),
             ("EVERY VARIANT: its note, its right answers", room.drawn()),
             ("AS A STUDENT READS IT", "\n\n".join(f"{room.show(room.seeds.index(seed) + 1)}\n\nWorked solution:\n{room.solution(seed)}"
                                                  for seed in two))]
    return "\n\n".join(f"{title}\n{text}" for title, text in parts if text)


def _again(version, plan: str, instruction: str, author_backend, client, options: dict, responses: list, rounds: int):
    """The author's next version of the question, through the build's own loop; None when it doesn't pass STACK."""
    result = propose_and_validate_question(
        author_backend, plan, version.result.final_fields, instruction, options["question_title"], client,
        max_rounds=rounds, existing_xml=version.result.final_xml, bank_root=options.get("bank_root"),
        code_tools=tuple(options.get("code_tools", ())), steps_off=tuple(options.get("steps_off", ())))
    responses.extend(response for response, _ in result.history)
    return result if result.succeeded else None


def build_finest(author_backend, plan: str, *, question_title: str, settings: dict, existing_fields: str = "",
                 existing_xml: str = "", instruction: Optional[str] = None, stack_api_client=None,
                 **options) -> BuildResult:
    """See the module docstring. `options`: build_question's own, as every caller passes them."""
    from agents.stack_api_client import StackApiClient
    client = stack_api_client or StackApiClient()
    # A question found in a bank keeps build_question's own words for it; a change asked for is only that change.
    new = not existing_fields.strip() and not options.get("as_is") and options.get("start_from") is None
    built = build_question(author_backend, plan, question_title=question_title, existing_fields=existing_fields,
                           existing_xml=existing_xml, instruction=f"{_WRITE_INSTRUCTION}\n\n{EXCELLENT}" if new else instruction,
                           stack_api_client=client, **options)
    if not built.succeeded:
        return built
    responses = built.responses
    ask = _bill(responses)
    options = {**options, "question_title": question_title}
    versions = [_Version(built, client)]
    try:
        _examined(versions[0], plan, settings["exam_variants"], 0, ask)
        better = None
        if new or options.get("as_is") or options.get("start_from") is not None:  # a change asked for is only that change
            emit("pipeline", "reading_again", "The author reads how each answer was marked and what the student was told, and makes it better…")
            better = _again(versions[0], plan, f"{EXCELLENT}\n\n{_READ_AGAIN}\n\n{_as_it_came_out(versions[0], client)}",
                            author_backend, client, options, responses, settings["better_rounds"])
        if better is not None:
            versions.append(_Version(better, client))
            _examined(versions[1], plan, settings["exam_variants"], 1, ask, versions[0].sittings)
        for _ in range(settings["mend_rounds"]):
            last = versions[-1]
            faults = _faults(last) + _left(last.result, client)
            if not faults:
                break
            emit("pipeline", "mending", f"Putting right what the exam found ({len(faults)})…")
            mended = _again(last, plan, f"{_MEND}\n\nFAULTS\n" + "\n".join(f"- {line}" for line in faults),
                            author_backend, client, options, responses, settings["better_rounds"])
            if mended is None:
                break
            versions.append(_Version(mended, client))
            versions[-1].take(versions[-1].room.sit_again(last.sittings), ask)
        _level(versions, ask)
    except Exception as error:  # noqa: BLE001 - a question that passed is never lost to a step that improves it
        emit("pipeline", "finest_short", f"It could not be made better any further ({type(error).__name__}: {error}); the last good version is kept.")
    return best_version(built, versions)


def _level(versions: list, ask) -> None:
    """Every version sits the same exam, when the last one still has faults: an earlier one met fewer answers."""
    if not versions[-1].upheld:
        return
    for version in versions[:-1]:
        met = {(s.seed, s.answers()) for s in version.sittings}
        version.take(version.room.sit_again([s for s in versions[-1].sittings if (s.seed, s.answers()) not in met]), ask)


def best_version(built, versions: list) -> BuildResult:
    """The best version, as the build's result."""
    versions = [v for v in versions if v.sittings] or versions[:1]   # one no exam has seen proves nothing
    # A warning (a way no test case reaches) is worth mending, not worth going back to an earlier version for: B46's
    # better version lost to its first draft that way (2026-12-29).
    counts = [len(v.upheld) + len(_failing_tests(v.result)) for v in versions]
    best = versions[max(i for i, n in enumerate(counts) if n == min(counts))]
    if best.result is not built:
        for name in ("final_xml", "final_fields", "observations", "warnings"):
            setattr(built, name, getattr(best.result, name))
        built.deviations = "\n".join(dict.fromkeys(part for part in (built.deviations.strip(), best.result.deviations.strip()) if part))
        built.probes = getattr(best.result, "answers_tried", "")
        tell_warnings(best.result.warnings)
    built.exam = _for_the_review(best)
    return built


def _for_the_review(version) -> str:
    """The exam in the review's summary; "" when there was none, and the practice students try it as usual."""
    if not version.sittings:
        return ""
    fair = [s for i, s in enumerate(version.sittings) if i not in version.upheld]
    faults = _faults(version)
    return (f"ITS EXAM ({len(version.sittings)} answers written by an examiner who didn't see the marking, typed by code; "
            "it takes the place of the practice students).\n"
            + ("Still marked unfairly, tell the person:\n" + "\n".join(f"- {line}" for line in faults) if faults
               else "Every answer is marked as it deserves.")
            + (f"\nMarked fairly:\n{_sat(fair)}" if fair else ""))
