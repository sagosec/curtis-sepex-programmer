import pytest

from curtis_serial.safety import (ALLOWLIST, Bound, WriteRefused, check_stationary,
                                  check_write)

NOW = 100.0


def parked(raw=3, step=0.1, span=2.0):
    n = int(span / step) + 1
    return [(NOW - span + i * step, raw) for i in range(n)]


def test_unlisted_param_refused():
    with pytest.raises(WriteRefused):
        check_write("EMB SPD CHECK", 0, parked(), NOW)


def test_unbounded_param_refused():
    with pytest.raises(WriteRefused):
        check_write("M1 ACCEL", 2.0, parked(), NOW)


def test_old_allowlist_name_not_used():
    assert "M1 FWD FLD MIN" in ALLOWLIST and "M1 FWD FIELD MIN" not in ALLOWLIST


def test_parked_noise_allowed():
    check_stationary(parked(raw=3), NOW)


@pytest.mark.parametrize("samples", [
    [],                                   # no data
    parked(raw=4),                        # moving
    parked(raw=3)[:-1] + [(NOW, 10)],     # started moving at the end
    parked(span=1.0),                     # doesn't cover 2 s
    [(NOW - 2.0, 0), (NOW, 0)],           # gap too large
    [(NOW - 10 + i * 0.1, 0) for i in range(50)],  # stale samples only
])
def test_not_stationary_refused(samples):
    with pytest.raises(WriteRefused):
        check_stationary(samples, NOW)


def test_bounds_enforced(monkeypatch):
    monkeypatch.setitem(ALLOWLIST, "M1 ACCEL", Bound(1.0, 3.0))
    check_write("M1 ACCEL", 2.0, parked(), NOW)
    with pytest.raises(WriteRefused):
        check_write("M1 ACCEL", 3.5, parked(), NOW)
    with pytest.raises(WriteRefused):
        check_write("M1 ACCEL", 2.0, parked(raw=5), NOW)
