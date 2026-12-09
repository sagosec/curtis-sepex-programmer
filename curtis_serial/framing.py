"""Frame encode/decode for the 1268 programming port (see docs/protocol.md).

Request (HH -> CTL):  ':' <cmd> <args> 'G' <cc>
Reply   (CTL -> HH):  ';' <hex data>   'N' <cc>
<cc> = XOR of every char from the start char through the separator,
as 2 uppercase hex digits (CONFIRMED, protocol.md F1).

This module only builds and parses byte strings. It never touches a port.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import reduce

REQ_START, REQ_SEP = ":", "G"
REPLY_START, REPLY_SEP = ";", "N"
END = "$"


class FrameError(ValueError):
    pass


def checksum(body: str) -> str:
    """XOR of all chars in body (start char through separator), as 2 hex digits."""
    return f"{reduce(lambda a, c: a ^ ord(c), body, 0):02X}"


def build_request(cmd: str, args: str = "") -> bytes:
    body = f"{REQ_START}{cmd}{args}{REQ_SEP}"
    return (body + checksum(body)).encode("ascii")


def build_read(address: int) -> bytes:
    if not 0 <= address <= 0xFFFF:
        raise ValueError(f"address out of range: {address:#x}")
    return build_request("R", f"{address:04X}")


def build_write(address: int, value: int) -> bytes:
    """Build a W frame. Only the safety layer may send one (safety.py).

    Format CONFIRMED from captures/20261209-04-write-revert.sr: the CTL
    echoes every byte and sends no ';' reply.
    """
    if not 0 <= address <= 0xFFFF:
        raise ValueError(f"address out of range: {address:#x}")
    if not 0 <= value <= 0xFF:
        raise ValueError(f"value out of range: {value}")
    return build_request("W", f"{address:04X}{value:02X}")


@dataclass(frozen=True)
class Request:
    cmd: str
    args: str


@dataclass(frozen=True)
class Reply:
    data: bytes


_REQ = re.compile(r":([A-Z])([0-9A-F]*)G([0-9A-F]{2})")
_REPLY = re.compile(r";([0-9A-F]*)N([0-9A-F]{2})")


def _check(frame: str, body: str, cc: str) -> None:
    if checksum(body) != cc:
        raise FrameError(f"bad checksum in {frame!r}: got {cc}, want {checksum(body)}")


def parse_request(frame: bytes | str) -> Request:
    s = frame.decode("ascii") if isinstance(frame, bytes) else frame
    m = _REQ.fullmatch(s)
    if not m:
        raise FrameError(f"not a request frame: {s!r}")
    _check(s, s[:-2], m.group(3))
    return Request(m.group(1), m.group(2))


def parse_reply(frame: bytes | str) -> Reply:
    s = frame.decode("ascii") if isinstance(frame, bytes) else frame
    m = _REPLY.fullmatch(s)
    if not m:
        raise FrameError(f"not a reply frame: {s!r}")
    _check(s, s[:-2], m.group(2))
    hexdata = m.group(1)
    if len(hexdata) % 2:
        raise FrameError(f"odd-length hex data in {s!r}")
    return Reply(bytes.fromhex(hexdata))
