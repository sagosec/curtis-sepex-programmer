"""A fake 1268 on a fake serial port, built from the captured behaviour.

It echoes every byte it receives, answers ':PG..' and ':R....G..' like the
real controller did in captures/20261209-0[1-4]-*.sr, and expects the client
to echo each reply byte. It records every write so tests can check that
nothing outside the read-only command set was ever sent.
"""

from __future__ import annotations

from collections import deque

from curtis_serial.framing import checksum
from curtis_serial.params import BOOT_ONLY, PARAMS

# P reply: streams for as long as the client echoes. Serial replaced with X.
FAKE_ID = ";12685411" + "X" * 35 + "0123456789ABCDEF" * 8

BASELINE = {p.address: p.baseline_raw for p in PARAMS}
BASELINE.update(BOOT_ONLY)
BASELINE.update({0x005A: 3, 0x0034: 0x89, 0x0030: 0x30})


class FakeController:
    def __init__(self, memory=None, *, silent=False, bad_echo_at=None, drop_echo_check=False,
                 accept_writes=False, ignore_writes=False, speed=3,
                 corrupt_reply_byte=None):
        self.memory = dict(BASELINE if memory is None else memory)
        self.timeout = None
        self.rx = deque()          # bytes waiting for the client to read
        self.sent = bytearray()    # everything the client ever wrote
        self.req = bytearray()     # current request being assembled
        self.pending_reply = deque()
        self.awaiting_echo = None
        self.silent = silent
        self.bad_echo_at = bad_echo_at
        self.echo_errors = 0
        self.nbytes = 0
        self.streaming = False
        self.p_sent = 0
        self.p_chars_sent = None
        self.accept_writes = accept_writes
        self.ignore_writes = ignore_writes   # simulate a write that doesn't stick
        self.writes = []
        self.corrupt_reply_byte = corrupt_reply_byte  # global reply-byte index to garble
        self.reply_bytes = 0
        self.memory[0x005A] = speed

    # serial API
    def reset_input_buffer(self):
        self.rx.clear()

    def read(self, n=1):
        out = bytearray()
        while self.rx and len(out) < n:
            out.append(self.rx.popleft())
        return bytes(out)

    def write(self, data):
        for b in data:
            self._on_byte(bytes([b]))
        return len(data)

    # controller behaviour
    def _on_byte(self, b: bytes):
        self.sent += b
        if self.silent:
            return
        if self.awaiting_echo is not None:
            if b == b"$" and self.streaming:
                # client ended the P stream: stop and echo the '$'
                self.awaiting_echo = None
                self.pending_reply.clear()
                self.streaming = False
                self.p_chars_sent = self.p_sent
                self.rx.extend(b)
                return
            if b != self.awaiting_echo:
                self.echo_errors += 1
            self.awaiting_echo = None
            self._next_reply_byte()
            return
        self.nbytes += 1
        echo = b"?" if self.bad_echo_at == self.nbytes else b
        self.rx.extend(echo)
        if b == b":":
            self.req = bytearray(b)
        elif self.req:
            self.req += b
            s = self.req.decode("ascii", "replace")
            if len(s) >= 3 and s[-3] == "G":
                self.req = bytearray()
                self._answer(s)

    def _answer(self, s: str):
        assert checksum(s[:-2]) == s[-2:], f"client sent bad checksum: {s}"
        if s[1] == "P":
            reply = FAKE_ID
            self.streaming = True
            self.p_sent = 0
        elif s[1] == "R":
            val = self.memory.get(int(s[2:6], 16), 0)
            body = f";{val:02X}N"
            reply = body + checksum(body)
        elif s[1] == "W" and self.accept_writes:
            addr, val = int(s[2:6], 16), int(s[6:8], 16)
            self.writes.append((addr, val))
            if not self.ignore_writes:
                self.memory[addr] = val
            return  # no reply frame, no '$' (protocol.md W2)
        else:
            raise AssertionError(f"fake controller got an unexpected command: {s}")
        self.pending_reply = deque(reply.encode())
        self._next_reply_byte()

    def _next_reply_byte(self):
        if self.pending_reply:
            b = bytes([self.pending_reply.popleft()])
            self.reply_bytes += 1
            wire = b"(" if self.reply_bytes == self.corrupt_reply_byte else b
            self.rx.extend(wire)
            self.awaiting_echo = wire  # the CTL accepts the echo of what we saw
            if self.streaming:
                self.p_sent += 1
