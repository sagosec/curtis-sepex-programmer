#!/usr/bin/env python3
"""Remove the controller serial number from a sigrok capture.

  tools/scrub_capture.py IN.sr OUT.sr

The identify (P) reply is ';' + model (8 chars) + serial and more data.
Every char after the model, up to the end of the stream, is redrawn as
'X' with the same bit timing, on D0 (controller TX) and on D1 (the echo).
Everything else in the capture is left byte-for-byte identical.

Lines are 9600 8N1 inverted (idle low), as documented in docs/protocol.md.
Needs sigrok-cli (to find the bytes); the result is decoded again and
checked before it's written.
"""

from __future__ import annotations

import re
import subprocess
import sys
import zipfile
from pathlib import Path

BAUD = 9600
MODEL = b";12685411"
FILL = ord("X")
HEXCHARS = set(b"0123456789ABCDEFX")


def decode(path: Path) -> dict[str, list[tuple[int, int]]]:
    """Return {'tx': [(start_bit_sample, byte)], 'rx': [...]} (tx = D0 = CTL)."""
    out = {}
    for line in ("tx", "rx"):
        r = subprocess.run(
            ["sigrok-cli", "-i", str(path), "-P",
             "uart:baudrate=9600:rx=D1:tx=D0:invert_rx=yes:invert_tx=yes:format=hex",
             "-A", f"uart={line}-start:{line}-data", "--protocol-decoder-samplenum"],
            capture_output=True, text=True, check=True)
        seq, start = [], None
        for ln in r.stdout.splitlines():
            m = re.match(r"(\d+)-(\d+) uart-1: (.+)", ln)
            if not m:
                continue
            if m.group(3) == "Start bit":
                start = int(m.group(1))
            elif start is not None and re.fullmatch(r"[0-9A-Fa-f]{2}", m.group(3)):
                seq.append((start, int(m.group(3), 16)))
                start = None
        out[line] = seq
    return out


def targets(dec) -> list[tuple[int, int]]:
    """(channel_bit, start_sample) for every byte to redraw."""
    tx, rx = dec["tx"], dec["rx"]
    tx_bytes = bytes(b for _, b in tx)
    found = []
    pos = 0
    while (i := tx_bytes.find(MODEL, pos)) >= 0:
        k = i + len(MODEL)
        while k < len(tx) and tx_bytes[k] in HEXCHARS:
            found.append(k)
            k += 1
        pos = k
    result = [(0, tx[k][0]) for k in found]
    # The echo of a scrubbed char is the very next D1 byte after it, if it
    # has the same value and starts within 30 ms. The last char of the
    # reply is deliberately not echoed (protocol.md I2), so no skipping ahead.
    rx_i = 0
    for k in found:
        s, v = tx[k]
        while rx_i < len(rx) and rx[rx_i][0] <= s:
            rx_i += 1
        if (rx_i < len(rx) and rx[rx_i][1] == v
                and rx[rx_i][0] - s < 0.03 * SAMPLERATE):
            result.append((1, rx[rx_i][0]))
            rx_i += 1
    return result


def redraw(buf: bytearray, bit: int, start: int, value: int) -> None:
    bw = SAMPLERATE / BAUD
    levels = [1] + [0 if (value >> i) & 1 else 1 for i in range(8)] + [0]  # inverted
    mask = 1 << bit
    for n, lvl in enumerate(levels):
        a, b = start + round(n * bw), start + round((n + 1) * bw)
        for i in range(a, min(b, len(buf))):
            buf[i] = (buf[i] | mask) if lvl else (buf[i] & ~mask)


def main():
    global SAMPLERATE
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        meta = z.read("metadata").decode()
        chunks = sorted((n for n in names if n.startswith("logic-1-")),
                        key=lambda n: int(n.rsplit("-", 1)[1]))
        data = bytearray(b"".join(z.read(n) for n in chunks))
        sizes = [z.getinfo(n).file_size for n in chunks]
        other = {n: z.read(n) for n in names if n not in chunks}
    rate = re.search(r"samplerate=(\d+) MHz", meta)
    SAMPLERATE = int(rate.group(1)) * 1_000_000
    assert "unitsize=1" in meta and "probe1=D0" in meta and "probe2=D1" in meta

    before = decode(src)
    tg = targets(before)
    if not tg:
        print(f"{src.name}: no identify reply, copied unchanged")
    for bit, start in tg:
        redraw(data, bit, start, FILL)

    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            if n in other:
                z.writestr(n, other[n])
        off = 0
        for n, sz in zip(chunks, sizes):
            z.writestr(n, bytes(data[off:off + sz]))
            off += sz

    after = decode(dst)
    for line in ("tx", "rx"):
        b, a = before[line], after[line]
        assert len(a) == len(b), f"{line}: byte count changed {len(b)} -> {len(a)}"
        changed = [i for i in range(len(b)) if a[i][1] != b[i][1]]
        assert all(a[i][1] == FILL for i in changed), f"{line}: unexpected change"
        print(f"{dst.name} {line}: {len(changed)} bytes replaced with 'X', "
              f"{len(b) - len(changed)} unchanged")


if __name__ == "__main__":
    SAMPLERATE = 4_000_000
    main()
