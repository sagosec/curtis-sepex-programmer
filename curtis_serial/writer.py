"""Single, allowlisted parameter write with read-back. Phase 4.

The only code path that can put a W frame on the wire. Every check is here,
in code (docs/safety.md):

- allowlist + hard raw bounds (safety.ALLOWLIST, rule 7)
- cart stationary: SPEED INPUT raw <= 3 for the last 2 s (rule 9), sampled
  live, and re-checked between the two W frames
- a human confirmation callback for this exact write (rule 5)
- read-back verification (rule 6)
- no retries, no loops (rule 8). Any problem raises and stops.

The write sequence copies the handheld (protocol.md W1-W5,
captures/20261209-04-write-revert.sr): W, one read, the same W again, then
read the address back. A W frame gets no reply and no '$'.
"""

from __future__ import annotations

import time
from typing import Callable

from .framing import build_write, parse_request
from .link import Link, LinkError
from .monitor import SPEED_INPUT_ADDR
from .params import BY_NAME
from .safety import ALLOWLIST, SPEED_MAX_GAP_S, SPEED_WINDOW_S, WriteRefused, check_write

W_SETTLE_S = 0.05     # handheld waited 20-50 ms after a W before the next ':'
W_REPEAT_GAP_S = 0.18  # handheld sent the second W ~180 ms after the first


class ReadBackMismatch(LinkError):
    pass


def _check_bounds(name: str, raw: int) -> None:
    b = ALLOWLIST[name]
    if b.min is None or b.max is None:
        raise WriteRefused(f"{name!r} has no confirmed bounds yet.")
    if not (b.min <= raw <= b.max):
        raise WriteRefused(f"{name!r} raw {raw} outside [{b.min}, {b.max}].")


def sample_speed(link: Link, seconds: float = SPEED_WINDOW_S + 0.3,
                 interval: float = 0.1, clock=time.monotonic) -> list[tuple[float, int]]:
    samples = []
    end = clock() + seconds
    while clock() < end:
        samples.append((clock(), link.read(SPEED_INPUT_ADDR)))
        time.sleep(interval)
    return samples


def write_param(link: Link, name: str, new_raw: int,
                confirm: Callable[[str, int, int], bool],
                clock=time.monotonic) -> int:
    """Write one allowlisted parameter (raw value). Returns the read-back."""
    if name not in ALLOWLIST:
        raise WriteRefused(f"{name!r} is not on the write allowlist.")
    p = BY_NAME[name]
    old = link.read(p.address)
    if old == new_raw:
        raise WriteRefused(f"{name} is already raw {new_raw}; nothing to write.")

    # Bounds first, so a bad request is refused before asking anyone.
    _check_bounds(name, new_raw)
    if not confirm(name, old, new_raw):
        raise WriteRefused("Not confirmed by the operator.")
    # Speed window AFTER the human confirms, so it's fresh when W goes out.
    samples = sample_speed(link, clock=clock)
    check_write(name, new_raw, samples, clock())

    frame = build_write(p.address, new_raw)
    req = parse_request(frame)
    assert req.cmd == "W" and int(req.args[:4], 16) == p.address

    # 1st W
    link._send(frame)
    time.sleep(W_SETTLE_S)
    # one read in between, like the handheld; use it to re-check speed
    samples.append((clock(), link.read(SPEED_INPUT_ADDR)))
    try:
        check_write(name, new_raw, samples, clock())
    except WriteRefused as e:
        raise WriteRefused(f"Stopped after the first W frame: {e}") from None
    time.sleep(max(0.0, W_REPEAT_GAP_S - W_SETTLE_S))
    # 2nd W (identical)
    link._send(frame)
    time.sleep(W_SETTLE_S)

    back = link.read(p.address)
    if back != new_raw:
        raise ReadBackMismatch(
            f"{name}: wrote raw {new_raw}, read back {back} (was {old}). Stop and check.")
    return back


__all__ = ["write_param", "sample_speed", "ReadBackMismatch", "SPEED_MAX_GAP_S"]
