"""Live monitor values (see docs/protocol.md, "Monitor values").

Read with the same R command as parameters, at addresses 0x00xx.
Items 1-9 addresses: CONFIRMED (captures/20261209-03-monitor.sr; the HH
polls the 8 visible rows, first window 0.78-1.47 s). Items 10-16 share 3
addresses whose bit layout is unknown. Scaling: HYPOTHESIS from one
stationary snapshot (handheld screen readings).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MonitorItem:
    menu: int
    name: str
    address: int | None
    scale: str            # same keys as params.SCALES where possible
    baseline_raw: int | None
    baseline_display: str


MONITOR: list[MonitorItem] = [
    MonitorItem(1, "SPEED INPUT", 0x005A, "speed_in", 0x03, "0.6"),
    MonitorItem(2, "THROTTLE", 0x003E, "unknown", 0x00, "0"),
    MonitorItem(3, "BATTERY VOLTS", 0x0034, "batt_v", 0x89, "54"),
    MonitorItem(4, "HEATSINK TEMP", 0x0041, "unknown", 0xA4, "32"),
    MonitorItem(5, "MODE", 0x007A, "unknown", 0x00, "1"),
    MonitorItem(6, "ARM CURRENT", 0x00A4, "unknown", 0x7F, "0"),
    MonitorItem(7, "FIELD CURRENT", 0x0030, "amps0.5", 0x30, "24.0"),
    MonitorItem(8, "ARM PWM", 0x0038, "unknown", 0x00, "0"),
    MonitorItem(9, "FIELD PWM", 0x0039, "unknown", 0x00, "0"),
    # 10-16 are On/Off inputs packed into 0x0025 (0x04), 0x006F (0x00),
    # 0x007E (0x4C). Which item lives where is not yet known.
    MonitorItem(10, "FOOT INPUT", None, "flag", None, "Off"),
    MonitorItem(11, "KEY INPUT", None, "flag", None, "Off"),
    MonitorItem(12, "FORWARD INPUT", None, "flag", None, "Off"),
    MonitorItem(13, "REVERSE INPUT", None, "flag", None, "Off"),
    MonitorItem(14, "MODE SWITCH", None, "flag", None, "Off"),
    MonitorItem(15, "AUX CONTACTOR", None, "flag", None, "Off"),
    MonitorItem(16, "MAIN DRIVER", None, "flag", None, "Off"),
]

INPUT_FLAG_ADDRS = {0x0025: 0x04, 0x006F: 0x00, 0x007E: 0x4C}

SPEED_INPUT_ADDR = 0x005A
