"""Check the parameter map against the baseline read from the test controller."""

import math

import pytest

from curtis_serial.params import BOOT_ONLY, FLAGS_ADDR, PARAMS, to_display

# Display rounding on the handheld is coarse; ramp and voltage rules are rough.
TOL = {"ramp": 0.25, "batt_v": 1.0, "throt_v": 0.05, "speed": 0.15}


def test_menu_is_complete_and_ordered():
    assert [p.menu for p in PARAMS] == list(range(1, 64))


def test_addresses_unique_except_flags():
    addrs = [p.address for p in PARAMS if p.address != FLAGS_ADDR]
    assert len(addrs) == len(set(addrs)) == 58
    assert not set(addrs) & set(BOOT_ONLY)


@pytest.mark.parametrize("p", [p for p in PARAMS if p.scale not in ("flag", "unknown")],
                         ids=lambda p: p.name)
def test_scaling_matches_baseline(p):
    shown = float(p.baseline_display)
    got = to_display(p, p.baseline_raw)
    tol = TOL.get(p.scale, 0.5 if shown >= 10 else 0.06)
    assert math.isclose(got, shown, abs_tol=tol), f"{p.name}: {got:.3f} vs {shown}"
