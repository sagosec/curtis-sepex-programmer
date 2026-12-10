import pathlib
import re

import pytest

from curtis_serial.framing import build_write
from curtis_serial.link import EchoError, FrameCorrupt, Link, LinkTimeout, model_from_identify
from curtis_serial.params import PARAMS
from tests.fake_controller import FakeController


def make(**kw):
    fake = FakeController(**kw)
    return fake, Link(fake, echo_timeout=0.01, reply_timeout=0.01)


def test_wake_identify_read():
    fake, link = make()
    link.wake()
    assert model_from_identify(link.identify()) == "1268-5411"
    assert link.read(0x011A) == 15
    assert fake.echo_errors == 0


def test_full_parameter_dump_matches_baseline():
    fake, link = make()
    link.wake()
    for p in PARAMS:
        assert link.read(p.address) == p.baseline_raw, p.name
    assert fake.echo_errors == 0


def test_only_read_commands_on_the_wire():
    fake, link = make()
    link.wake()
    link.identify()
    for p in PARAMS:
        link.read(p.address)
    cmds = set(re.findall(rb":([A-Z])", bytes(fake.sent)))
    assert cmds <= {b"P", b"R"}


def test_write_frames_refused():
    fake, link = make()
    with pytest.raises(PermissionError):
        link._send_frame(build_write(0x011A, 0x10))
    assert b"W" not in fake.sent


def test_send_write_is_the_only_write_method():
    assert [n for n in dir(Link) if "write" in n and not n.startswith("_")] == ["send_write"]


def test_send_write_refuses_anything_but_w():
    fake, link = make()
    link.wake()
    for frame in (b":R011AG5E", b":PG2D"):
        with pytest.raises(PermissionError):
            link.send_write(frame)
    assert b"R011A" not in fake.sent


def test_only_the_writer_calls_send_write():
    root = pathlib.Path(__file__).resolve().parent.parent
    callers = {f.relative_to(root).as_posix()
               for d in ("curtis_serial", "tools")
               for f in (root / d).rglob("*.py")
               if "send_write(" in f.read_text() and f.name != "link.py"}
    assert callers == {"curtis_serial/writer.py"}


def test_silent_controller_times_out_without_looping():
    fake, link = make(silent=True)
    with pytest.raises(LinkTimeout):
        link.wake(attempts=3, gap=0)
    assert fake.sent.count(b"$") == 3


def test_echo_mismatch_aborts():
    fake, link = make(bad_echo_at=5)
    link.wake()
    with pytest.raises(EchoError):
        link.read(0x011A)


def test_identify_model_only():
    assert model_from_identify(";12685411ABCDEF") == "1268-5411"


def test_identify_stops_stream_at_44_chars():
    fake, link = make()
    link.wake()
    reply = link.identify()
    assert len(reply) == 44 and reply.startswith(";12685411")
    assert fake.p_chars_sent == 44   # controller stopped after our '$'
    assert fake.echo_errors == 0
    assert link.read(0x011A) == 15   # link still in step afterwards


def test_garbled_reply_is_recoverable():
    # ';0FN03' for the 1st read: byte 2 garbled -> ';(FN03' (seen on the road)
    fake, link = make(corrupt_reply_byte=2)
    link.wake()
    with pytest.raises(FrameCorrupt):
        link.read(0x011A)
    assert link.read(0x011A) == 15   # still in step, no re-wake needed


def test_wake_finishes_a_half_done_reply():
    fake, link = make()
    link.wake()
    # A client sends a read, sees the ';' of the reply and dies without
    # echoing it. The CTL is left waiting for the echo of ';'.
    link._send_frame(b":R011AG5E")
    assert link.port.read(1) == b";"
    link2 = Link(fake, echo_timeout=0.01, reply_timeout=0.01)
    link2.wake()
    assert link2.read(0x011A) == 15
    assert link2.read(0x0113) == 80
