import pytest

from curtis_serial import writer
from curtis_serial.link import Link
from curtis_serial.safety import WriteRefused
from curtis_serial.writer import ReadBackMismatch, write_param
from tests.fake_controller import FakeController

ACCEL = 0x011A


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(writer.time, "sleep", lambda s: None)


class Clock:
    """Fake clock: advances 0.1 s per call so speed sampling ends quickly."""
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        self.t += 0.1
        return self.t


def make(**kw):
    fake = FakeController(accept_writes=True, **kw)
    link = Link(fake, echo_timeout=0.01, reply_timeout=0.01)
    link.wake()
    return fake, link


def yes(*a):
    return True


def test_write_and_revert_like_the_handheld():
    fake, link = make()
    assert write_param(link, "M1 ACCEL", 16, yes, clock=Clock()) == 16
    assert fake.writes == [(ACCEL, 16), (ACCEL, 16)]   # W sent twice, like the HH
    assert write_param(link, "M1 ACCEL", 15, yes, clock=Clock()) == 15
    assert fake.memory[ACCEL] == 15
    assert fake.echo_errors == 0
    assert b":W011A10G5A" in fake.sent and b":W011A0FG2D" in fake.sent  # same frames as the HH


@pytest.mark.parametrize("name,raw", [("M1 ACCEL", 17), ("M1 ACCEL", 14),
                                      ("M1 FWD SPEED", 49), ("M1 FWD SPEED", 95), ("M1 FWD SPEED", 156), ("EMB SPD CHECK", 0),
                                      ("OVERVOLTAGE", 1), ("nope", 1)])
def test_refused_before_anything_is_written(name, raw):
    fake, link = make()
    with pytest.raises((WriteRefused, KeyError)):
        write_param(link, name, raw, yes, clock=Clock())
    assert fake.writes == []


def test_moving_cart_refused():
    fake, link = make(speed=4)
    with pytest.raises(WriteRefused, match="moving"):
        write_param(link, "M1 ACCEL", 16, yes, clock=Clock())
    assert fake.writes == []


def test_operator_says_no():
    fake, link = make()
    with pytest.raises(WriteRefused, match="Not confirmed"):
        write_param(link, "M1 ACCEL", 16, lambda *a: False, clock=Clock())
    assert fake.writes == []


def test_confirm_sees_old_and_new():
    fake, link = make()
    seen = []
    write_param(link, "M1 ACCEL", 16, lambda *a: seen.append(a) or True, clock=Clock())
    assert seen == [("M1 ACCEL", 15, 16)]


def test_same_value_is_not_written():
    fake, link = make()
    with pytest.raises(WriteRefused, match="already"):
        write_param(link, "M1 ACCEL", 15, yes, clock=Clock())
    assert fake.writes == []


def test_readback_mismatch_raises_and_does_not_retry():
    fake, link = make(ignore_writes=True)
    with pytest.raises(ReadBackMismatch):
        write_param(link, "M1 ACCEL", 16, yes, clock=Clock())
    assert len(fake.writes) == 2


def test_read_only_link_still_refuses_w():
    from curtis_serial.framing import build_write
    fake, link = make()
    with pytest.raises(PermissionError):
        link._send_frame(build_write(ACCEL, 16))


def test_m1_fwd_speed_back_to_15_from_above_cap():
    # the cart was left at raw 156; writing it back down to 94 must work
    fake, link = make()
    fake.memory[0x011E] = 156
    assert write_param(link, "M1 FWD SPEED", 94, yes, clock=Clock()) == 94
