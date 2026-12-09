#!/usr/bin/env python3
"""Patch an FT232R EEPROM image to invert TXD and RXD.

  tools/ftdi_invert.py BACKUP.bin OUT.bin

Reads a raw EEPROM image (from `ftdi_eeprom --read-eeprom` with
flash_raw=true), sets the invert bits for TXD (bit 0) and RXD (bit 1) in
byte 0x0B, recomputes the checksum in bytes 0x7E-0x7F, and writes a new
image. Nothing else changes. Flash OUT.bin with `ftdi_eeprom --flash-eeprom`
(see docs/hardware.md), then replug the adapter.

The input's checksum is verified first, so a bad read is caught before
anything gets flashed.
"""

from __future__ import annotations

import sys
from pathlib import Path

INVERT_BYTE = 0x0B
INVERT_TXD_RXD = 0x03
SIZE = 128  # FT232R internal EEPROM: 64 words


def checksum(img: bytes) -> int:
    """FTDI EEPROM checksum over words 0..62 (little-endian)."""
    c = 0xAAAA
    for i in range(0, SIZE - 2, 2):
        c ^= img[i] | (img[i + 1] << 8)
        c = ((c << 1) | (c >> 15)) & 0xFFFF
    return c


def stored(img: bytes) -> int:
    return img[SIZE - 2] | (img[SIZE - 1] << 8)


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    img = bytearray(src.read_bytes()[:SIZE])
    if len(img) != SIZE:
        sys.exit(f"{src}: expected at least {SIZE} bytes, got {len(img)}")
    if checksum(img) != stored(img):
        sys.exit(f"{src}: checksum doesn't match. Read the EEPROM again before patching.")
    before = img[INVERT_BYTE]
    img[INVERT_BYTE] |= INVERT_TXD_RXD
    c = checksum(img)
    img[SIZE - 2], img[SIZE - 1] = c & 0xFF, c >> 8
    dst.write_bytes(bytes(img))
    print(f"byte 0x{INVERT_BYTE:02X}: 0x{before:02X} -> 0x{img[INVERT_BYTE]:02X} "
          f"(TXD and RXD inverted); checksum updated. Wrote {dst}.")


if __name__ == "__main__":
    main()
