"""Parameter map for the 1268-5411 (see docs/parameters.md).

Addresses and menu order are CONFIRMED from captures/20261209-02-browse.sr:
the handheld polls the 8 visible menu rows, so each scroll step adds one
new address. Scaling rules are HYPOTHESIS, fitted to the handheld's
displayed values (handheld screen readings); every row's baseline display value
is checked against its rule in tests/test_params.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

# --- scaling rules (HYPOTHESIS) ------------------------------------------
# kind: (raw -> display, unit, note)
SCALES: dict[str, tuple[Callable[[int], float], str, str]] = {
    "amps5": (lambda r: r * 5.0, "A", "armature current, 5 A/count"),
    "amps0.5": (lambda r: r * 0.5, "A", "field current, 0.5 A/count"),
    "pct": (lambda r: r / 2.55, "%", "255 = 100%"),
    "speed": (lambda r: r * 0.16, "mph?", "0.16/count; may be raw*8/RPM_TO_SPEED"),
    "ramp": (lambda r: r * 2.0 / 15, "s",
             "NOT linear. Known points: 15=2.0, 16=2.2, 23=3.2, 27=3.6. Use RAMP_POINTS"),
    "batt_v": (lambda r: r * 0.395, "V", "about 0.395 V/count; rough"),
    "throt_v": (lambda r: r / 62.0, "V", "about 1/62 V/count"),
    "thirtieths": (lambda r: r / 30.0, "s", "1/30 s/count"),
    "int": (lambda r: float(r), "", "raw integer"),
    "unknown": (lambda r: float("nan"), "", "scaling not worked out"),
    "flag": (lambda r: float("nan"), "", "bit in flags byte 0x0122; bit not identified"),
}


@dataclass(frozen=True)
class Param:
    menu: int          # 1-based position in the handheld's Parameters menu
    name: str          # as shown on the handheld
    address: int       # R-command address
    scale: str         # key into SCALES
    baseline_raw: int  # value read 2026-12-09
    baseline_display: str  # value shown on the handheld 2026-12-09


FLAGS_ADDR = 0x0122

PARAMS: list[Param] = [
    Param(1, "M1 MAIN C/L", 0x0113, "amps5", 80, "400"),
    Param(2, "M2 MAIN C/L", 0x0123, "amps5", 80, "400"),
    Param(3, "REGEN C/L", 0x0114, "amps5", 80, "400"),
    Param(4, "PLUG C/L", 0x0115, "amps5", 80, "400"),
    Param(5, "AUX DRVR MODE", 0x016B, "int", 1, "1"),
    Param(6, "AUX PULL IN", 0x016C, "unknown", 1, "2"),
    Param(7, "AUX HOLDING", 0x016D, "unknown", 1, "2"),
    Param(8, "EMB DELAY", 0x016E, "thirtieths", 42, "1.4"),
    Param(9, "FLD BRAKE", FLAGS_ADDR, "flag", 0x5F, "Off"),
    Param(10, "FLD BRAKE SPD", 0x015B, "unknown", 19, "3.2"),  # raw 19 also = M2 BRAKE START 3.0
    Param(11, "FLD BRAKE MAX", 0x015C, "amps0.5", 20, "10.0"),
    Param(12, "FLD BRAKE RATE", 0x0155, "int", 2, "2"),
    Param(13, "EMB SPD CHECK", FLAGS_ADDR, "flag", 0x5F, "On"),
    Param(14, "EMB SPD VALUE", 0x0125, "unknown", 2, "0.4"),
    Param(15, "RPM TO SPEED", 0x0195, "int", 50, "50"),
    Param(16, "TACHO POLES", 0x0194, "int", 8, "8"),
    Param(17, "MODE AFTER KEY", FLAGS_ADDR, "flag", 0x5F, "On"),
    Param(18, "WARNING OPTION", 0x016F, "int", 2, "2"),
    Param(19, "M1 FWD SPEED", 0x011E, "speed", 94, "15.0"),
    Param(20, "M1 ACCEL", 0x011A, "ramp", 15, "2.0"),
    Param(21, "M1 DECEL", 0x011D, "ramp", 27, "3.6"),
    Param(22, "M1 BRAKE MIN", 0x0143, "pct", 51, "20"),
    Param(23, "M1 BRAKE MAX", 0x0147, "pct", 255, "100"),
    Param(24, "M1 BRAKE MAP", 0x0145, "pct", 51, "20.0"),
    Param(25, "M1 BRAKE START", 0x0144, "speed", 38, "6.2"),
    Param(26, "M1 BRAKE END", 0x0146, "speed", 85, "13.6"),
    Param(27, "REV SPEED", 0x011F, "speed", 38, "6.2"),
    Param(28, "REV ACCEL", 0x011B, "ramp", 23, "3.2"),
    Param(29, "REV DECEL", 0x0168, "ramp", 27, "3.6"),
    Param(30, "REV BRAKE MIN", 0x015E, "pct", 51, "20"),
    Param(31, "REV BRAKE MAX", 0x015F, "pct", 204, "80"),
    Param(32, "REV BRAKE MAP", 0x0162, "pct", 51, "20.0"),
    Param(33, "REV BRK START", 0x0161, "speed", 23, "3.8"),
    Param(34, "REV BRAKE END", 0x0164, "speed", 35, "5.6"),
    Param(35, "M2 FWD SPEED", 0x0148, "speed", 50, "8.0"),
    Param(36, "M2 ACCEL", 0x015D, "ramp", 15, "2.0"),
    Param(37, "M2 DECEL", 0x0166, "ramp", 15, "2.0"),
    Param(38, "M2 BRAKE MIN", 0x014E, "pct", 77, "30"),
    Param(39, "M2 BRAKE MAX", 0x0151, "pct", 153, "60"),
    Param(40, "M2 BRAKE MAP", 0x0157, "pct", 26, "10.2"),
    Param(41, "M2 BRAKE START", 0x0154, "speed", 19, "3.0"),
    Param(42, "M2 BRAKE END", 0x015A, "speed", 43, "7.0"),
    Param(43, "OVERVOLTAGE", 0x0133, "batt_v", 157, "62.0"),
    Param(44, "LOW VOLTAGE", 0x012C, "batt_v", 96, "37.5"),
    Param(45, "THROTTLE MAP", 0x0131, "pct", 102, "40.0"),
    Param(46, "THROTTLE 0%", 0x0190, "throt_v", 62, "1.0"),
    Param(47, "THROTTLE 100%", 0x0191, "throt_v", 168, "2.7"),
    Param(48, "THROT FAULT LO", 0x0192, "throt_v", 10, "0.2"),
    Param(49, "THROT FAULT HI", 0x0193, "throt_v", 205, "3.3"),
    Param(50, "M1 FWD FLD MIN", 0x0134, "amps0.5", 11, "5.5"),
    Param(51, "REV FIELD MIN", 0x0159, "amps0.5", 12, "6.0"),
    Param(52, "M2 FWD FLD MIN", 0x0167, "amps0.5", 10, "5.0"),
    Param(53, "FLD MAP START", 0x0135, "amps5", 10, "50"),
    Param(54, "FIELD RAMP", 0x0136, "pct", 84, "33.0"),
    Param(55, "FIELD MAX", 0x0137, "amps0.5", 100, "50.0"),
    Param(56, "FIELD MAP END", 0x0141, "amps5", 80, "400"),
    Param(57, "NEG FLD MAP START", 0x0138, "amps5", 4, "20"),
    Param(58, "NEG FLD RAMP", 0x0139, "pct", 102, "40.0"),
    Param(59, "NEG FIELD MAX", 0x013A, "amps0.5", 60, "30.0"),
    Param(60, "NEG FLD MAP END", 0x0142, "amps5", 80, "400"),
    Param(61, "WALKAWAY C/L", 0x0140, "amps0.5", 46, "23.0"),
    Param(62, "KSI SRO ENABLE", FLAGS_ADDR, "flag", 0x5F, "Off"),
    Param(63, "DRV OVRCUR DIS", FLAGS_ADDR, "flag", 0x5F, "On"),
]

# Read once at power-up, never during browsing. Purpose unknown (HYPOTHESIS:
# header / version / access info).
BOOT_ONLY = {0x0110: 0x83, 0x0111: 0xA3, 0x0112: 0xA8}

BY_NAME = {p.name: p for p in PARAMS}

# Observed raw -> displayed seconds for ACCEL/DECEL ramps. 16 = 2.2 comes from
# the M1 ACCEL write test (captures/20261209-04-write-revert.sr and the handheld screen).
RAMP_POINTS = {15: 2.0, 16: 2.2, 23: 3.2, 27: 3.6}


def to_display(p: Param, raw: int) -> float:
    return SCALES[p.scale][0](raw)
