"""Link layer: byte-by-byte echo, framing, transactions. READ-ONLY.

Protocol (docs/protocol.md):
- 9600 8N1, inverted (the FTDI adapter's EEPROM does the inversion).
- Every byte is echoed by the receiver. We wait for the CTL's echo of each
  byte we send, and we echo each byte the CTL sends us.
- Request  ':' <cmd> <args> 'G' <cc>    Reply ';' <hex> 'N' <cc>    then '$'.

Reads go through _send_frame, which only sends identify (P) and read (R).
The one exception is send_write(), which sends a single W frame and is
called only by curtis_serial.writer after its safety checks.
Any echo mismatch or timeout aborts the transaction (no retry loops).
"""

from __future__ import annotations

import time
from typing import Protocol

from .framing import FrameError, Request, build_read, build_request, parse_reply, parse_request

ALLOWED_CMDS = {"P", "R"}  # phase 3: read-only
ID_LEN = 44  # chars the HH takes from the P stream, ';' included

END = b"$"


class LinkError(RuntimeError):
    pass


class EchoError(LinkError):
    pass


class LinkTimeout(LinkError):
    pass


class FrameCorrupt(LinkError):
    """A reply arrived garbled (e.g. motor noise). The transaction was
    closed with '$', so the link is still in step; the value is lost."""


class SerialLike(Protocol):
    timeout: float | None

    def read(self, n: int = 1) -> bytes: ...
    def write(self, data: bytes) -> int | None: ...
    def reset_input_buffer(self) -> None: ...


class Link:
    def __init__(self, port: SerialLike, echo_timeout: float = 0.1,
                 reply_timeout: float = 0.3, log=None):
        self.port = port
        self.echo_timeout = echo_timeout    # CTL echoes ':' after ~9 ms, others ~1 ms
        self.reply_timeout = reply_timeout  # reply starts ~30 ms after the request
        self.log = log                      # optional callable(direction, bytes)

    # -- byte level --------------------------------------------------------
    def _read1(self, timeout: float) -> bytes:
        self.port.timeout = timeout
        b = self.port.read(1)
        if not b:
            raise LinkTimeout(f"no byte within {timeout * 1000:.0f} ms")
        return b

    def _send_byte(self, b: bytes) -> None:
        self.port.write(b)
        try:
            echo = self._read1(self.echo_timeout)
        except LinkTimeout as e:
            raise LinkTimeout(f"no echo for {b!r}: {e}") from None
        if echo != b:
            raise EchoError(f"sent {b!r}, controller echoed {echo!r}")
        if self.log:
            self.log("tx", b)

    def _send(self, data: bytes) -> None:
        for i in range(len(data)):
            self._send_byte(data[i:i + 1])

    def _recv_byte(self, timeout: float) -> bytes:
        b = self._read1(timeout)
        self.port.write(b)  # echo it back, as the handheld does
        if self.log:
            self.log("rx", b)
        return b

    # -- frames ------------------------------------------------------------
    def _send_frame(self, frame: bytes) -> None:
        req: Request = parse_request(frame)  # also verifies the checksum
        if req.cmd not in ALLOWED_CMDS:
            raise PermissionError(f"command {req.cmd!r} is not allowed (read-only link)")
        self._send(frame)

    def send_write(self, frame: bytes) -> None:
        """Send ONE W frame (no reply, no '$': protocol.md W2).

        The only way a W frame reaches the wire. It checks the frame is a
        well-formed W with a valid checksum, but it does NOT check the
        allowlist, bounds or speed: that's curtis_serial.writer's job, and
        writer.write_param is the only caller (enforced by a test).
        """
        req = parse_request(frame)  # verifies the checksum
        if req.cmd != "W" or len(req.args) != 6:
            raise PermissionError(f"send_write only sends W frames, got {frame!r}")
        self._send(frame)

    def _recv_reply(self) -> bytes:
        first = self._recv_byte(self.reply_timeout)
        if first != b";":
            raise LinkError(f"expected ';', got {first!r}")
        buf = first
        while True:
            b = self._recv_byte(self.echo_timeout)
            buf += b
            if b == b"N":
                buf += self._recv_byte(self.echo_timeout)
                buf += self._recv_byte(self.echo_timeout)
                return buf
            if len(buf) > 64:
                raise LinkError(f"reply too long: {buf[:20]!r}...")

    def _recv_until_quiet(self, quiet: float = 0.05, limit: int = 128) -> bytes:
        buf = self._recv_byte(self.reply_timeout)
        while len(buf) < limit:
            try:
                buf += self._recv_byte(quiet)
            except LinkTimeout:
                return buf
        raise LinkError("reply exceeded length limit")

    # -- public API ----------------------------------------------------------
    def _drain(self, quiet: float = 0.1, limit: int = 64) -> int:
        """Finish whatever the CTL was in the middle of (e.g. a reply cut off
        by a crash): echo its bytes until it goes quiet. Returns the count."""
        n = 0
        while n < limit:
            try:
                self._recv_byte(quiet)
            except LinkTimeout:
                break
            n += 1
        return n

    def wake(self, attempts: int = 5, gap: float = 0.5) -> None:
        """Start the session at 9600 (no autobaud, see protocol.md A4)."""
        self.port.reset_input_buffer()
        last: Exception | None = None
        for _ in range(attempts):
            try:
                self._drain()
                self.port.write(END)
                got = self._read1(self.echo_timeout)
                if got != END:
                    # The CTL was still mid-reply (seen 2026-12-09 after a
                    # crash: '$' answered with '1'). Treat it as CTL data:
                    # echo it, let it finish, then try '$' again.
                    self.port.write(got)
                    self._drain()
                    raise EchoError(f"stale reply byte {got!r}; drained")
                if self.log:
                    self.log("tx", END)
                self._send_byte(b"\x00")
                return
            except LinkError as e:
                last = e
                time.sleep(gap)
                self.port.reset_input_buffer()
        raise LinkTimeout(f"controller did not answer the wake-up: {last}")

    def identify(self) -> str:
        """Send P. The reply contains the SERIAL NUMBER: callers must not log
        or print more than the model number (first 8 chars after ';').

        The CTL streams the P reply for as long as each byte is echoed. The
        HH takes ID_LEN chars, does NOT echo the last one, and sends '$'
        (protocol.md I1-I2). We do the same.
        """
        self._send_frame(build_request("P"))
        first = self._recv_byte(self.reply_timeout)
        if first != b";":
            raise LinkError(f"expected ';', got {first!r}")
        buf = first
        while len(buf) < ID_LEN - 1:
            buf += self._recv_byte(self.echo_timeout)
        buf += self._read1(self.echo_timeout)  # last char: no echo
        if self.log:
            self.log("rx-noecho", buf[-1:])
        self._send_byte(END)
        return buf.decode("ascii", errors="replace")

    def read(self, address: int) -> int:
        self._send_frame(build_read(address))
        raw = self._recv_reply()
        self._send_byte(END)  # close the transaction even if the reply is garbled
        try:
            reply = parse_reply(raw)
        except FrameError as e:
            raise FrameCorrupt(f"garbled reply for 0x{address:04X}: {e}") from None
        if len(reply.data) != 1:
            raise LinkError(f"expected 1 data byte, got {reply.data!r}")
        return reply.data[0]


def model_from_identify(reply: str) -> str:
    """Return only the model number from a P reply (never the serial)."""
    body = reply.lstrip(";")
    return f"{body[:4]}-{body[4:8]}" if len(body) >= 8 else "?"


__all__ = ["Link", "LinkError", "EchoError", "LinkTimeout", "FrameCorrupt", "model_from_identify",
           "parse_request"]
