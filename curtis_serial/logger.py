"""Monitor logging for drive sessions. READ-ONLY (uses Link.read only).

Each cycle reads every FAST address, plus ONE address from SLOW in rotation.
At ~57 ms per read (captures/20261209-08-write1.sr) that's ~0.4 s per row:
FAST values at ~2.5 Hz, each SLOW value every ~1.6 s.
"""

from __future__ import annotations

import time

from .link import Link
from .monitor import INPUT_FLAG_ADDRS, MONITOR

_BY_NAME = {m.name: m for m in MONITOR}

FAST = ["SPEED INPUT", "THROTTLE", "ARM CURRENT", "FIELD CURRENT", "ARM PWM", "FIELD PWM"]
SLOW = ["BATTERY VOLTS", "HEATSINK TEMP", "MODE"] + [f"IN_0x{a:04X}" for a in INPUT_FLAG_ADDRS]


def address_of(col: str) -> int:
    if col.startswith("IN_0x"):
        return int(col[5:], 16)
    return _BY_NAME[col].address


COLUMNS = ["time", "t_rel"] + FAST + SLOW


class Poller:
    def __init__(self, link: Link, clock=time.time):
        self.link = link
        self.clock = clock
        self.cycle = 0
        self.t0 = None

    def poll(self) -> dict:
        now = self.clock()
        if self.t0 is None:
            self.t0 = now
        row: dict = {"time": f"{now:.3f}", "t_rel": f"{now - self.t0:.3f}"}
        for name in FAST:
            row[name] = self.link.read(address_of(name))
        slow = SLOW[self.cycle % len(SLOW)]
        row[slow] = self.link.read(address_of(slow))
        for name in SLOW:
            row.setdefault(name, "")
        self.cycle += 1
        return row


def scan(link: Link, start: int, end: int) -> dict[int, int]:
    """Read every address in [start, end] once."""
    return {a: link.read(a) for a in range(start, end + 1)}
