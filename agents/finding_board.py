"""
The verdicts on the students' findings in the review open now (session 3
of docs/batch_work_plan.md, decision 8: the Planner gives each finding a
verdict, the person can overrule it).

One board per session (agents/session.py), so the pipeline's thread, where
the Planner records its verdicts (agents/planner.py's judge_findings), and
the server's, where the person overrules one from the review screen
(webapp/server/run_host.py), share it. A new review clears it.

A verdict is "defect" (the question is wrong) or "not_a_defect" (the
student's own error, or what the question means to do). The person's word,
when given, wins over the Planner's.
"""
import threading

VERDICTS = ("defect", "not_a_defect")


class FindingBoard:
    def __init__(self):
        self._lock = threading.Lock()
        self._review = None
        self._findings = {}      # number -> the finding, as a dict (agents/students.py's as_records)
        self._planner = {}       # number -> (verdict, reason)
        self._person = {}        # number -> verdict

    def open(self, review, findings: list) -> None:
        """A new review: its findings (dicts with a "number"), and no verdicts yet."""
        with self._lock:
            self._review = review
            self._findings = {f["number"]: dict(f) for f in findings}
            self._planner, self._person = {}, {}

    def numbers(self) -> list:
        with self._lock:
            return list(self._findings)

    def finding(self, number: str) -> dict:
        with self._lock:
            return dict(self._findings.get(number) or {})

    def judge(self, number: str, verdict: str, reason: str = "") -> str:
        """The Planner's verdict on one finding; an error for the model to read, "" when kept."""
        if verdict not in VERDICTS:
            return f"Error: a verdict is {' or '.join(VERDICTS)}."
        with self._lock:
            if number not in self._findings:
                listed = ", ".join(self._findings) or "none"
                return f"Error: there is no finding {number!r} in this review (listed: {listed})."
            self._planner[number] = (verdict, reason)
        return ""

    def overrule(self, number: str, verdict: str) -> None:
        """The person's verdict on one finding ("" takes it back). ValueError when it doesn't fit."""
        if verdict not in VERDICTS + ("",):
            raise ValueError("A finding is either a real problem or not one.")
        with self._lock:
            if number not in self._findings:
                raise ValueError("This review has no such finding.")
            if verdict:
                self._person[number] = verdict
            else:
                self._person.pop(number, None)

    def verdict(self, number: str) -> str:
        """The verdict that stands: the person's, else the Planner's, else ""."""
        with self._lock:
            return self._person.get(number) or (self._planner.get(number) or ("",))[0]

    def view(self) -> list:
        """Each finding with the Planner's verdict and reason, the person's, and the one that stands."""
        with self._lock:
            rows = []
            for number, finding in self._findings.items():
                planner, reason = self._planner.get(number, ("", ""))
                person = self._person.get(number, "")
                rows.append({**finding, "planner_verdict": planner, "planner_reason": reason,
                             "person_verdict": person, "verdict": person or planner})
            return rows

    def unjudged(self) -> list:
        return [row["number"] for row in self.view() if not row["verdict"]]

    def defects(self) -> list:
        """The findings whose standing verdict is "defect", as dicts."""
        return [row for row in self.view() if row["verdict"] == "defect"]

    def approve_problem(self) -> str:
        """Why the review can't approve because of the findings, in words for both the Planner and the person; "" when it can."""
        left = self.unjudged()
        if left:
            return (f"Finding{'s' if len(left) != 1 else ''} {', '.join(left)} still need{'' if len(left) != 1 else 's'} "
                    f"a verdict, so it can't go into the bank yet.")
        broken = [row["number"] for row in self.defects()]
        if broken:
            return (f"Finding{'s' if len(broken) != 1 else ''} {', '.join(broken)} "
                    f"{'are' if len(broken) != 1 else 'is'} a real problem, so it can't go into the bank as it is: "
                    f"send it to be fixed, or say it isn't one.")
        return ""
