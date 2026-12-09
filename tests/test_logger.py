import re

from curtis_serial.link import Link
from curtis_serial.logger import FAST, SLOW, Poller, address_of, scan
from tests.fake_controller import FakeController


def make():
    fake = FakeController()
    link = Link(fake, echo_timeout=0.01, reply_timeout=0.01)
    link.wake()
    return fake, link


def test_rows_have_fast_every_cycle_and_slow_in_rotation():
    fake, link = make()
    fake.memory[0x0034] = 0x89
    t = iter(range(100))
    poller = Poller(link, clock=lambda: float(next(t)))
    rows = [poller.poll() for _ in range(len(SLOW) * 2)]
    for r in rows:
        assert all(isinstance(r[k], int) for k in FAST)
    for name in SLOW:
        assert sum(r[name] != "" for r in rows) == 2
    assert rows[0]["BATTERY VOLTS"] == 0x89 and rows[0]["SPEED INPUT"] == 3
    assert rows[3]["t_rel"] == "3.000"


def test_logger_and_scan_only_read():
    fake, link = make()
    Poller(link).poll()
    scan(link, 0x20, 0x2F)
    assert set(re.findall(rb":([A-Z])", bytes(fake.sent))) == {b"R"}


def test_addresses():
    assert address_of("SPEED INPUT") == 0x005A and address_of("IN_0x007E") == 0x007E
