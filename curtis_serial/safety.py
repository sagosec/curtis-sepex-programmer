"""Write allowlist and hard bounds. Enforced in code, not in prompts.

Deny by default: a parameter is writable only if it is listed here AND has
both bounds set. Bounds stay None until scaling is confirmed in phase 2, so
every write is refused for now. Exception: M1 ACCEL raw 15..16 for the first
client write test (2026-12-09).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Bound:
    min: float | None
    max: float | None


# Initial allowlist from CLAUDE.md, using the handheld's exact names
# (curtis_serial/params.py). Bounds are RAW counts (ramp scaling is
# nonlinear). Fill in bounds only for values CONFIRMED on the handheld.
ALLOWLIST: dict[str, Bound] = {
    # raw 15 = 2.0 s (baseline), 16 = 2.2 s: both seen on the handheld
    # (captures/20261209-04-write-revert.sr). Deliberately narrow for the
    # first client write; widen only deliberately, one step at a time.
    "M1 ACCEL": Bound(15, 16),
    # raw 94 = 15.0 shown = the handheld's maximum. The controller itself
    # accepts more (raw 156 was stored and read back, protocol.md W7), but
    # the published tool stays within the handheld's limit
    # (decided 2026-12-09). Lower limits down to raw 50 (8.0 shown, the M2 setting)
    # are allowed.
    "M1 FWD SPEED": Bound(50, 94),
    "M2 FWD SPEED": Bound(None, None),
    "RPM TO SPEED": Bound(None, None),
    # raw 11 = 5.5 A (baseline). raw 10 = 5.0 A: one step of field weakening
    # to raise the voltage-limited top speed (docs/field-notes.md W8), decided
    # 2026-12-09. Lower field = more speed, more arm current, more
    # heat and brush wear, less hill torque. Widen only one step at a time.
    "M1 FWD FLD MIN": Bound(10, 11),
    "M1 MAIN C/L": Bound(None, None),
}

# Rule 9 (decided 2026-12-09): SPEED INPUT (monitor 0x005A) reads
# raw 3 (0.6) with the cart parked, so "exactly 0" would block every write.
# A write is allowed only if every SPEED INPUT sample in the last
# SPEED_WINDOW_S seconds is <= SPEED_MAX_RAW, and the samples cover the
# whole window.
SPEED_MAX_RAW = 3
SPEED_WINDOW_S = 2.0
SPEED_MAX_GAP_S = 0.5  # samples further apart than this don't count as coverage


class WriteRefused(RuntimeError):
    pass


def check_stationary(samples: list[tuple[float, int]], now: float) -> None:
    """samples: (timestamp_s, raw SPEED INPUT). Raise unless parked per rule 9."""
    recent = sorted((t, r) for t, r in samples if now - SPEED_WINDOW_S <= t <= now)
    if not recent:
        raise WriteRefused("No SPEED INPUT samples in the last "
                           f"{SPEED_WINDOW_S} s.")
    times = [now - SPEED_WINDOW_S] + [t for t, _ in recent] + [now]
    if max(b - a for a, b in zip(times, times[1:])) > SPEED_MAX_GAP_S:
        raise WriteRefused("SPEED INPUT samples don't cover the last "
                           f"{SPEED_WINDOW_S} s.")
    worst = max(r for _, r in recent)
    if worst > SPEED_MAX_RAW:
        raise WriteRefused(f"Cart may be moving: SPEED INPUT raw {worst} > {SPEED_MAX_RAW}.")


def check_write(name: str, value: float, speed_samples: list[tuple[float, int]],
                now: float) -> None:
    """Raise WriteRefused unless this write is allowed. Returns None if OK."""
    check_stationary(speed_samples, now)
    bound = ALLOWLIST.get(name)
    if bound is None:
        raise WriteRefused(f"{name!r} is not on the write allowlist.")
    if bound.min is None or bound.max is None:
        raise WriteRefused(f"{name!r} has no confirmed bounds yet.")
    if not (bound.min <= value <= bound.max):
        raise WriteRefused(f"{name!r}={value} outside [{bound.min}, {bound.max}].")
