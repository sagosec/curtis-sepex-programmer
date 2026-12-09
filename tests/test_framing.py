"""Frames taken from captures/20261209-01-powerup.sr (timestamps in comments)."""

import pytest

from curtis_serial.framing import (FrameError, build_read, build_request, build_write, checksum,
                                   parse_reply, parse_request)

# (request, reply) pairs from the capture
PAIRS = [
    (":R0110G2F", ";83N7E"),  # 24.93 s
    (":R0111G2E", ";A3N07"),  # 24.99 s
    (":R0112G2D", ";A8N0C"),  # 25.05 s
    (":R0113G2C", ";50N70"),  # 25.12 s
    (":R016BG5A", ";01N74"),  # 25.35 s
    (":R016EG5D", ";2AN06"),  # 25.52 s
    (":R0122G2E", ";5FN06"),  # 25.58 s
    (":R015BG59", ";13N77"),  # 25.63 s
    (":R013AG5C", ";3CN05"),  # 28.51 s
    (":R0140G2A", ";2EN02"),  # 28.63 s
]


def test_identify_request():
    assert build_request("P") == b":PG2D"  # 24.58 s


@pytest.mark.parametrize("req,reply", PAIRS)
def test_read_roundtrip(req, reply):
    r = parse_request(req)
    assert r.cmd == "R"
    assert build_read(int(r.args, 16)) == req.encode()
    assert len(parse_reply(reply).data) == 1


def test_reply_value():
    assert parse_reply(";83N7E").data == b"\x83"


def test_checksum_example():
    assert checksum(":R0110G") == "2F"
    assert checksum(";83N") == "7E"


@pytest.mark.parametrize("bad", [":R0110G2E", ";83N7F", "R0110G2F", ";8N7E"])
def test_bad_frames_rejected(bad):
    parse = parse_request if bad.lstrip(":").startswith("R") else parse_reply
    with pytest.raises(FrameError):
        parse(bad)


# Writes from captures/20261209-04-write-revert.sr (M1 ACCEL 2.0 -> 2.2 -> 2.0)
@pytest.mark.parametrize("frame,addr,val", [
    (":W011A10G5A", 0x011A, 0x10),  # 8.58 s and 8.76 s
    (":W011A0FG2D", 0x011A, 0x0F),  # 29.00 s and 29.13 s
])
def test_write_frames(frame, addr, val):
    r = parse_request(frame)
    assert (r.cmd, r.args) == ("W", f"{addr:04X}{val:02X}")
    assert build_write(addr, val) == frame.encode()


def test_write_value_range():
    with pytest.raises(ValueError):
        build_write(0x011A, 256)
