"""
Several questions written by the AI at the same time, each a line on a page: waiting, being written (with what is going
on, in plain words), done, or not, with why. What an analysis puts right (agents/analysis_fix.py) and what is made from
a document (agents/document_run.py) are the same list; what one line does is theirs.

CONTRACT. WrittenList(file, called) keeps its lines in `file`, in the run's own folder:
- start(run, folder, items, work): `items` are the lines ({key, title, ...}); `work(item) -> dict` does one, on a thread
  of its own, and answers what its line says when it is done; it raises ValueError in words when it can't. A line
  already there with the same key starts over. RuntimeError when the ones before are still being written.
- stop(run): the ones being written are finished, no other is started. alive(run).
- keep(folder, **said): beside the lines, such as the draft's branch. view(run, folder) -> {"running", "branch",
  "started", "items"}.
"""

import contextvars
import dataclasses
import datetime
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from agents.whole_files import read_whole, replace_whole

AT_ONCE = 4   # as several_now's: the wait is the AI's, not this computer's
WAITING, WRITING, DONE, FAILED = "waiting", "writing", "done", "failed"

# What a line says while its question is written: the build's own messages are for whoever works on STACKER ("proposing
# a change (diff or full rewrite, its own choice)", seen on the page 2026-12-29).
_SAYS = {
    ("author", "proposing"): "Writing the question", ("author", "invalid_fields"): "Correcting what it wrote",
    ("author", "invalid_response"): "Correcting what it wrote", ("pipeline", "assembling"): "Putting the question together",
    ("stack_api", "observing"): "STACK is trying the model answers and the usual mistakes",
    ("stack_api", "checking"): "STACK is running its tests", ("stack_api", "check_failed"): "STACK found something: correcting it",
    ("stack_api", "check_passed"): "STACK's checks pass",
}


def in_words(record: dict) -> str:
    if "read_reference_file" in str(record.get("message", "")):
        return "Reading STACK's documentation"
    if record.get("event") == "checking" and record.get("answers"):
        answers, variants = record["answers"], record.get("variants") or 1
        return f"STACK is trying {answers} answer{'s' * (answers > 1)} on {variants} variant{'s' * (variants > 1)}"
    return _SAYS.get((record.get("agent"), record.get("event")), "")


class WrittenList:
    def __init__(self, file: str, called: str):
        self.file, self.called = file, called   # `called`: what the cost journal says the calls were for
        self._lock = threading.Lock()
        self._threads: dict = {}
        self._stops: dict = {}
        self._doing: dict = {}   # (run, key) -> the last thing said about it; only while it is written

    def alive(self, run: str) -> bool:
        thread = self._threads.get(run)
        return bool(thread and thread.is_alive())

    def stop(self, run: str) -> None:
        if run in self._stops:
            self._stops[run].set()

    def read(self, folder: str) -> dict:
        try:
            return json.loads(read_whole(os.path.join(folder, self.file)))
        except (OSError, ValueError):
            return {"branch": "", "items": []}

    def _write(self, folder: str, kept: dict) -> None:
        path = os.path.join(folder, self.file)
        with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
            json.dump(kept, f, ensure_ascii=False, indent=1)
        replace_whole(path + ".new", path)

    def _change(self, folder: str, change: Callable[[dict], None]) -> None:
        with self._lock:
            kept = self.read(folder)
            change(kept)
            self._write(folder, kept)

    def keep(self, folder: str, **said) -> None:
        self._change(folder, lambda kept: kept.update(said))

    def view(self, run: str, folder: str) -> dict:
        going, kept, items = self.alive(run), self.read(folder), []   # alive first: see analysis_run.view
        for item in kept["items"]:
            state = item["state"]
            if state in (WAITING, WRITING) and not going:
                state, item = FAILED, {**item, "said": "It was stopped before it was done."}
            items.append({**item, "state": state, "said": self._doing.get((run, item["key"]), "") if state == WRITING else item["said"]})
        return {"running": going, "branch": kept["branch"], "started": kept.get("started", ""), "items": items}

    def start(self, run: str, folder: str, items: list, work: Callable[[dict], dict]) -> None:
        with self._lock:
            if self.alive(run):
                raise RuntimeError("The ones chosen before are still being written.")
            kept, keys = self.read(folder), {item["key"] for item in items}
            kept["started"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")   # the page counts from here
            kept["items"] = [one for one in kept["items"] if one["key"] not in keys] + [
                {"checked": [], **item, "state": WAITING, "said": ""} for item in items]
            self._write(folder, kept)
            stopping = self._stops[run] = threading.Event()
            context = contextvars.copy_context()
            thread = self._threads[run] = threading.Thread(target=context.run, args=(self._all, run, folder, items, work, stopping), daemon=True)
            thread.start()

    def _all(self, run: str, folder: str, items: list, work: Callable, stopping: threading.Event) -> None:
        from agents.run_context import use_run
        from agents.session import current_session
        here = current_session()
        with use_run(self.called, run_id=run), ThreadPoolExecutor(AT_ONCE, thread_name_prefix=self.called) as pool:
            for future in [pool.submit(contextvars.copy_context().run, self._one, run, folder, item, work, here, stopping) for item in items]:
                future.result()

    def _one(self, run: str, folder: str, item: dict, work: Callable, here, stopping: threading.Event) -> None:
        from agents.event_stream import EventStream
        from agents.session import use_session
        key, doing = item["key"], self._doing

        def put(**said) -> None:
            self._change(folder, lambda kept: next(i for i in kept["items"] if i["key"] == key).update(said))

        class Heard(EventStream):
            def add_record(self, record: dict):
                if in_words(record):
                    doing[(run, key)] = in_words(record)
                return super().add_record(record)
        if stopping.is_set():
            put(state=FAILED, said="Not started: you pressed Stop.")
            return
        put(state=WRITING, said="")
        try:
            with use_session(dataclasses.replace(here, events=Heard(), log_path=None)):
                done = work(item)
            put(**{"state": DONE, "said": "", **done})
        except Exception as problem:  # noqa: BLE001 - said on its line; the others go on
            from agents.run_status import reason_in_words
            put(state=FAILED, said=reason_in_words(problem))
        finally:
            doing.pop((run, key), None)
