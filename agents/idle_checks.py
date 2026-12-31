"""
STACK's checks on the person's banks while nobody uses the app, so that an analysis finds them done.

Michele, 2026-12-31: "when the app is idle, couldn't some of the deterministic checks run? So that little by little the
questions of the user's banks are already checked". No AI in them, so no cost; nothing in a bank changes; what they leave
is a mark (agents/checked_marks.py: the ticks in the list) and STACK's answers kept (agents/stack_answers.py), so a later
analysis has nothing to wait for.

WHEN. After AWAY seconds without a key or a click in the app's windows (5; Michele, 2026-12-31: "I'd make it much less" than
the 3 minutes it was: a bank gets its ticks while its owner reads), one question at a time; the person's first move
stops it, between two variants. Not on battery, and not while an assistant or an analysis works.

WHERE. Only on a STACK that is the person's: on this computer, or their university's. Never on the two servers everybody
shares: a hundred apps checking whole banks at night would leave no server for who is working.

WHICH. A bank's questions with no mark first, the most recently changed before the others, on the first look's two
variants; when every bank has been through, the ones tried on two only, on all their variants. A question STACK doesn't
answer on is left for the next time the app opens.
"""

import os
import tempfile
import threading
import time
from typing import Callable, Iterator, Optional

from agents import bank_analysis, checked_marks

SETTING = "IDLE_CHECKS"   # "off": the person's switch
AWAY = 5                  # more than twice what shell/here.ts waits between two signs of life
LOOK_EVERY = 1            # seconds between two looks at whether it may work
BATTERY_EVERY = 60        # and at the battery: on a Mac that starts a program


def wanted() -> bool:
    return (os.environ.get(SETTING) or "").strip().lower() != "off"


def on_battery() -> bool:
    """Whether this computer runs on its battery now; False when it can't be told (a desktop has none)."""
    import sys
    try:
        if sys.platform == "win32":
            import ctypes

            class Power(ctypes.Structure):
                _fields_ = [("line", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                            ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]
            power = Power()
            return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power))) and power.line == 0
        if sys.platform == "darwin":
            import subprocess
            return "Battery Power" in subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL).stdout
        root = "/sys/class/power_supply"
        for name in os.listdir(root):
            if name.startswith("BAT"):
                with open(os.path.join(root, name, "status"), encoding="ascii") as f:
                    return f.read().strip() == "Discharging"
    except Exception:  # noqa: BLE001 - not known: as if plugged in
        pass
    return False


class IdleChecks:
    """
    The worker: one thread, for the server's life. Of a bank as it is now: `keys(bank)`: {path: what its mark is kept
    under}, `read(bank)`: ({path: xml}, the bank's root), `changed(bank)`: {path: when it last changed}. `banks()`: their
    names; `client()`: the STACK in use, None when it may not be used for this; `busy()`: an assistant or an analysis is at work.
    """

    def __init__(self, banks: Callable, keys: Callable, read: Callable, changed: Callable, client: Callable, busy: Callable = lambda: False,
                 battery: Callable = on_battery, now: Callable = time.monotonic):
        self._banks, self._keys, self._read, self._changed, self._client, self._busy = banks, keys, read, changed, client, busy
        self._battery, self._now = battery, now
        self._seen = now()
        self._power: Optional[tuple] = None   # (when the battery was last looked at, whether it was in use)
        self._unanswered: set = set()   # marks' keys STACK gave no answer on
        self._wake = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.doing: Optional[tuple] = None   # (bank, path) being checked now

    def person_is_here(self) -> None:
        self._seen = self._now()

    def _unplugged(self) -> bool:
        if self._power is None or self._now() - self._power[0] >= BATTERY_EVERY:
            self._power = (self._now(), self._battery())
        return self._power[1]

    def may_work(self) -> bool:
        return (wanted() and self._now() - self._seen >= AWAY and not self._wake.is_set() and not self._unplugged()
                and self._client() is not None and not self._busy())

    def _back(self) -> bool:
        return self._now() - self._seen < AWAY or not wanted() or self._wake.is_set()

    def to_check(self) -> Iterator[tuple]:
        """
        (bank, path, xml, bank root, variants to try: 0 all) of each question to check, one after the other: a bank is
        read when its turn comes, and only if something in it is to do.
        """
        for state, variants in ((None, bank_analysis.FIRST_LOOK), (checked_marks.SOME, 0)):
            for bank in self._banks():
                keys = {path: key for path, key in self._keys(bank).items() if key and key not in self._unanswered}
                marks = checked_marks.of(keys.values())
                todo = [path for path, key in keys.items() if marks.get(key, {}).get("state") == state]
                if not todo:
                    continue
                when, (files, root) = self._changed(bank), self._read(bank)
                for path in sorted(todo, key=lambda p: str(when.get(p) or ""), reverse=True):
                    if path in files:
                        yield bank, path, files[path], root, variants

    def check(self, bank: str, path: str, xml: str, root: str, variants: int) -> bool:
        """One question checked and marked; False when it was cut short or STACK didn't answer."""
        from agents.stack_api_client import Following, following
        key = checked_marks.key(xml)
        watcher = Following(stopped=self._back)
        token = following.set(watcher)
        self.doing = (bank, path)
        handle, file = tempfile.mkstemp(suffix=".xml", prefix="stacker-idle-")
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="") as f:
                f.write(xml)
            record = bank_analysis.check_sorted(path, file, "", self._client(), root, variants)
        finally:
            following.reset(token)
            self.doing = None
            os.unlink(file)
        if watcher.cut:
            return False
        if watcher.lost or record["level"] < 0:
            self._unanswered.add(key)
            return False
        checked_marks.from_analysis(xml, record, variants)
        if key not in checked_marks.of([key]):
            self._unanswered.add(key)   # the mark couldn't be kept: not the same question for ever
        return True

    def work(self) -> int:
        """Question after question while nobody is here; how many were checked."""
        done = lost = 0
        for question in self.to_check():
            if lost >= bank_analysis.LOST_IN_A_ROW or not self.may_work():
                break
            if self.check(*question):
                done, lost = done + 1, 0
            else:
                lost += 1   # STACK isn't answering, or somebody is back
        return done

    def _go(self) -> None:
        rest = LOOK_EVERY
        while not self._wake.wait(rest):
            rest = LOOK_EVERY
            try:
                if self.may_work() and not self.work() and not self._back():
                    rest = 600   # nothing left, or STACK is away
            except Exception:  # noqa: BLE001 - a bank that can't be read now: later
                rest = 600

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._go, name="idle-checks", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._wake.set()
