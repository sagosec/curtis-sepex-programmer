#!/usr/bin/env python3
"""Client for the Curtis 1268 programming port (phases 3-4).

  tools/curtis.py ping              wake, identify (model only), read M1 ACCEL
  tools/curtis.py dump [-o FILE]    read all 63 parameters, compare to baseline
  tools/curtis.py monitor [-o STEM] settings snapshot, then log monitor values
                                    to logs/drive-*.csv until Ctrl-C
  tools/curtis.py scan              read RAM 0x0020-0x00FF a few times and
                                    list the addresses that change
  tools/curtis.py write NAME RAW    back up, then write ONE allowlisted
                                    parameter with read-back (jack stands!)

Every command TRANSMITS to the controller and asks for confirmation first.
Handheld must be unplugged. Only `write` can change anything, through
curtis_serial/writer.py, which enforces the allowlist, bounds and speed check.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import serial  # noqa: E402

from curtis_serial.link import Link, LinkError, model_from_identify  # noqa: E402
from curtis_serial.params import BOOT_ONLY, BY_NAME, PARAMS, to_display  # noqa: E402
from curtis_serial.safety import ALLOWLIST, WriteRefused  # noqa: E402
from curtis_serial.writer import write_param  # noqa: E402
from curtis_serial.logger import COLUMNS, FAST, Poller, scan  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def confirm(args) -> None:
    if args.yes:
        return
    if args.cmd == "write":
        print("This will TRANSMIT to the controller on", args.port)
    else:
        print(f"This sends READ requests to the controller on {args.port}. "
              "It can't change any setting.")
    print("Check: handheld unplugged, laptop on battery, cart off the charger.")
    if input("Type 'yes' to continue: ").strip().lower() != "yes":
        sys.exit("Aborted.")


def open_link(args) -> tuple[serial.Serial, Link]:
    try:
        ser = serial.Serial(args.port, 9600, bytesize=8, parity="N", stopbits=1, timeout=0.1)
    except serial.SerialException as e:
        hint = ""
        if "Permission denied" in str(e):
            hint = ("\nThis shell doesn't have the uucp group active. Run `newgrp uucp` "
                    "in this terminal first, or log out of the desktop and back in.")
        elif "No such file" in str(e):
            hint = "\nIs the FTDI adapter plugged in?"
        sys.exit(f"Can't open {args.port}: {e}{hint}")
    try:
        ser.set_low_latency_mode(True)  # FTDI latency timer 16 ms -> 1 ms
    except (AttributeError, OSError, ValueError, serial.SerialException) as e:
        print(f"(low-latency mode unavailable: {e}; echoes will be slower)")
    logf = None
    if args.trace:
        logf = open(args.trace, "a", buffering=1)  # line-buffered: survives crashes
        print(f"Tracing bytes to {args.trace}")

    def log(direction, b):
        if logf:
            logf.write(f"{time.time():.4f} {direction} {b.hex()}\n")

    link = Link(ser, log=log if logf else None)
    link.wake()
    return ser, link


def cmd_ping(args):
    ser, link = open_link(args)
    with ser:
        print("Controller answered the wake-up.")
        print("Model:", model_from_identify(link.identify()))
        v = link.read(0x011A)
        print(f"M1 ACCEL (0x011A) raw = {v} (baseline 15 = 2.0 s)")


def dump_all(link: Link, out: Path | None) -> Path:
    """Read every parameter, print it, save JSON. Returns the file path."""
    rows, diffs = [], []
    model = model_from_identify(link.identify())
    cache: dict[int, int] = {}
    for a in BOOT_ONLY:
        cache[a] = link.read(a)
    for p in PARAMS:
        if p.address not in cache:
            cache[p.address] = link.read(p.address)
        raw = cache[p.address]
        shown = to_display(p, raw)
        rows.append({"menu": p.menu, "name": p.name, "address": f"0x{p.address:04X}",
                     "raw": raw, "baseline_raw": p.baseline_raw,
                     "display_estimate": None if math.isnan(shown) else round(shown, 2)})
        if raw != p.baseline_raw:
            diffs.append(p.name)
        print(f"{p.menu:2d} {p.name:18s} 0x{p.address:04X} raw {raw:3d}"
              f"{'' if raw == p.baseline_raw else f'   CHANGED (baseline {p.baseline_raw})'}")
    out = Path(out or ROOT / "dumps" / f"dump-{datetime.now():%Y%m%d-%H%M%S}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"model": model, "time": datetime.now().isoformat(),
                               "boot_only": {f"0x{a:04X}": v for a, v in cache.items()
                                             if a in BOOT_ONLY},
                               "params": rows}, indent=1))
    print(f"\n{len(rows)} parameters read, {len(diffs)} differ from baseline"
          f"{': ' + ', '.join(diffs) if diffs else ''}.")
    print("Saved", out)
    return out


def cmd_dump(args):
    ser, link = open_link(args)
    with ser:
        dump_all(link, args.output)


def cmd_write(args):
    p = BY_NAME.get(args.name)
    if p is None or args.name not in ALLOWLIST:
        sys.exit(f"{args.name!r} is not on the write allowlist: {', '.join(ALLOWLIST)}")
    print("WRITE to controller EEPROM. Rules (docs/safety.md):")
    print("  - drive wheels OFF THE GROUND (cart on jack stands)")
    print("  - cart not moving; handheld unplugged")
    if input("Type 'jack stands' to confirm the drive wheels are off the ground: "
             ).strip().lower() != "jack stands":
        sys.exit("Aborted.")
    ser, link = open_link(args)
    with ser:
        print("\nBacking up every parameter first (rule 6)...")
        dump_all(link, None)

        def confirm(name, old, new):
            print(f"\n  {name} @ 0x{p.address:04X}: raw {old} -> raw {new}"
                  f"   (display ~{to_display(p, old):g} -> ~{to_display(p, new):g})")
            ans = input(f"  Type the new raw value ({new}) to write it, anything else aborts: ")
            return ans.strip() == str(new)

        print("Checking the cart is stationary (SPEED INPUT, 2 s) after you confirm.")
        back = write_param(link, args.name, args.raw, confirm)
        print(f"\nWritten and verified: {args.name} reads back raw {back}.")
        print("Check it on the handheld (key off, swap the adapter for the handheld, key on).")


def cmd_monitor(args):
    stem = args.output or ROOT / "logs" / f"drive-{datetime.now():%Y%m%d-%H%M%S}"
    stem = Path(str(stem).removesuffix(".csv"))
    stem.parent.mkdir(parents=True, exist_ok=True)
    out = stem.with_suffix(".csv")
    ser, link = open_link(args)
    n = errors = 0
    with ser, open(out, "w", newline="") as f:
        print("Snapshot of all parameters first, so the log records the settings...")
        dump_all(link, stem.with_suffix(".params.json"))
        poller = Poller(link)
        w = csv.DictWriter(f, fieldnames=COLUMNS + ["note"])
        w.writeheader()
        print(f"\nLogging to {out}. Ctrl-C to stop.")
        try:
            while args.count is None or n < args.count:
                try:
                    row = poller.poll()
                    errors = 0
                except LinkError as e:
                    # Read-only, so recovering is safe: a loose wire on a bumpy
                    # ride shouldn't end the session. Give up after 5 in a row.
                    errors += 1
                    w.writerow({"time": f"{time.time():.3f}", "note": f"link error: {e}"})
                    print(f"  link error ({errors}/5): {e}")
                    if errors >= 5:
                        print("  Too many errors in a row, stopping.")
                        break
                    time.sleep(1.0)
                    try:
                        link.wake(attempts=2)
                    except LinkError:
                        pass
                    continue
                w.writerow(row)
                f.flush()
                n += 1
                if n % 5 == 1:
                    print("  ".join(f"{k}={row[k]}" for k in ["t_rel"] + FAST))
        except KeyboardInterrupt:
            pass
    print(f"{n} rows written to {out}")


def cmd_scan(args):
    lo, hi = int(args.start, 16), int(args.end, 16)
    out = Path(args.output or ROOT / "logs" / f"scan-{datetime.now():%Y%m%d-%H%M%S}.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    ser, link = open_link(args)
    passes = []
    with ser:
        for i in range(args.passes):
            print(f"Pass {i + 1}/{args.passes}: 0x{lo:04X}-0x{hi:04X} ...")
            passes.append(scan(link, lo, hi))
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["address"] + [f"pass{i + 1}" for i in range(len(passes))] + ["varies"])
        varying = []
        for a in range(lo, hi + 1):
            vals = [p[a] for p in passes]
            v = len(set(vals)) > 1
            varying += [a] if v else []
            w.writerow([f"0x{a:04X}"] + vals + [int(v)])
    print(f"Saved {out}. Addresses that changed between passes: "
          f"{', '.join(f'0x{a:04X}' for a in varying) or 'none'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="/dev/ttyUSB0")
    ap.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    ap.add_argument("--trace", help="append every byte sent/received to this file")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ping")
    d = sub.add_parser("dump"); d.add_argument("-o", "--output")
    m = sub.add_parser("monitor"); m.add_argument("-o", "--output")
    m.add_argument("-n", "--count", type=int, help="stop after N rows")
    sc = sub.add_parser("scan", help="read a RAM range N times, show what changes")
    sc.add_argument("--start", default="0020"); sc.add_argument("--end", default="00FF")
    sc.add_argument("--passes", type=int, default=3); sc.add_argument("-o", "--output")
    w = sub.add_parser("write", help="write ONE allowlisted parameter (raw value)")
    w.add_argument("name", help='parameter name, e.g. "M1 ACCEL"')
    w.add_argument("raw", type=int, help="new raw value")
    args = ap.parse_args()
    confirm(args)
    try:
        {"ping": cmd_ping, "dump": cmd_dump, "monitor": cmd_monitor,
         "scan": cmd_scan, "write": cmd_write}[args.cmd](args)
    except WriteRefused as e:
        sys.exit(f"Write refused, nothing written: {e}")
    except LinkError as e:
        sys.exit(f"Link error, stopped: {e}")


if __name__ == "__main__":
    main()
