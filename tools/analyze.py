#!/usr/bin/env python3
"""Analyze a drive log from `tools/curtis.py monitor`. Offline, no cart needed.

  tools/analyze.py logs/drive-YYYYMMDD-HHMMSS.csv [--gpx phone-track.gpx]

Writes <log>-report.txt and <log>-plots.png next to the log. With a GPX
track from a phone GPS app, it lines up GPS speed with SPEED INPUT by
timestamp, which calibrates the controller's speed units to real mph.

Raw values are plotted as-is where the scaling is unknown (marked "raw").
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from curtis_serial.logger import FAST, SLOW  # noqa: E402

KNOWN = {  # column -> (scale, unit); HYPOTHESIS scales from params.SCALES
    "SPEED INPUT": (0.2, "shown units"),
    "FIELD CURRENT": (0.5, "A"),
    "BATTERY VOLTS": (0.395, "V"),
}


def load_log(path: Path) -> list[dict]:
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f):
            if r.get("note"):
                continue
            out = {"time": float(r["time"])}
            for k in FAST + SLOW:
                out[k] = int(r[k]) if r.get(k, "") != "" else None
            rows.append(out)
    # forward-fill the slow columns
    last: dict = {}
    for r in rows:
        for k in SLOW:
            if r[k] is None:
                r[k] = last.get(k)
            else:
                last[k] = r[k]
    return rows


def load_gpx(path: Path) -> list[tuple[float, float]]:
    """Return [(unix_time, mph)] from consecutive trackpoints."""
    root = ET.parse(path).getroot()
    # Prefer the receiver's own Doppler speed (<speed>, m/s in GPX 1.0):
    # far less noisy than differencing positions.
    doppler = []
    for el in root.iter():
        if el.tag.endswith("trkpt"):
            t = next((c.text for c in el if c.tag.endswith("time")), None)
            v = next((c.text for c in el if c.tag.endswith("speed")), None)
            if t and v:
                ts = datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()
                doppler.append((ts, float(v) * 2.23694))
    if len(doppler) > 10:
        return median_filter(doppler)
    pts = []
    for el in root.iter():
        if el.tag.endswith("trkpt"):
            t = next((c.text for c in el if c.tag.endswith("time")), None)
            if t:
                ts = datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()
                pts.append((ts, float(el.get("lat")), float(el.get("lon"))))
    out = []
    for (t1, a1, o1), (t2, a2, o2) in zip(pts, pts[1:]):
        if t2 <= t1:
            continue
        p1, p2 = math.radians(a1), math.radians(a2)
        h = (math.sin((p2 - p1) / 2) ** 2
             + math.cos(p1) * math.cos(p2) * math.sin(math.radians(o2 - o1) / 2) ** 2)
        meters = 2 * 6371000 * math.asin(math.sqrt(h))
        out.append(((t1 + t2) / 2, meters / (t2 - t1) * 2.23694))
    return out


def median_filter(series: list[tuple[float, float]], k: int = 5) -> list[tuple[float, float]]:
    """Remove single-point GPS spikes (e.g. a 29 mph blip on an 18 mph cart)."""
    h = k // 2
    vals = [v for _, v in series]
    out = []
    for i, (t, _) in enumerate(series):
        win = sorted(vals[max(0, i - h):i + h + 1])
        out.append((t, win[len(win) // 2]))
    return out


def interp(series: list[tuple[float, float]], t: float) -> float | None:
    lo, hi = 0, len(series) - 1
    if not series or t < series[0][0] or t > series[-1][0]:
        return None
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if series[mid][0] <= t:
            lo = mid
        else:
            hi = mid
    (t1, v1), (t2, v2) = series[lo], series[hi]
    return v1 if t2 == t1 else v1 + (v2 - v1) * (t - t1) / (t2 - t1)


def report(rows: list[dict], gps, params: dict | None) -> str:
    L = []
    t0 = rows[0]["time"]
    dur = rows[-1]["time"] - t0
    L.append(f"{len(rows)} rows over {dur:.0f} s ({len(rows) / max(dur, 1):.1f} rows/s)")
    if params:
        ps = {p["name"]: p["raw"] for p in params["params"]}
        L.append("Settings: " + ", ".join(f"{k}={ps.get(k)}" for k in
                 ["M1 FWD SPEED", "RPM TO SPEED", "M1 FWD FLD MIN", "M1 MAIN C/L", "M1 ACCEL"]))
    L.append("\nColumn          min    max   (raw counts; scaled where known)")
    for k in FAST + SLOW:
        vals = [r[k] for r in rows if r[k] is not None]
        if not vals:
            continue
        s = ""
        if k in KNOWN:
            f, u = KNOWN[k]
            s = f"   = {min(vals) * f:.1f} .. {max(vals) * f:.1f} {u}"
        L.append(f"{k:14s} {min(vals):5d}  {max(vals):5d}{s}")

    # What limits top speed? Look at the top 5% of SPEED INPUT samples.
    sp = sorted(r["SPEED INPUT"] for r in rows)
    top = sp[int(len(sp) * 0.95)] if sp else 0
    fast = [r for r in rows if r["SPEED INPUT"] >= top and top > 5]
    if fast:
        def avg(k):
            v = [r[k] for r in fast if r[k] is not None]
            return sum(v) / len(v) if v else float("nan")
        L.append(f"\nAt top speed (SPEED INPUT >= {top}, {len(fast)} samples):")
        for k in ["THROTTLE", "ARM PWM", "FIELD PWM", "ARM CURRENT", "FIELD CURRENT",
                  "BATTERY VOLTS"]:
            L.append(f"  {k:14s} avg raw {avg(k):6.1f}")
        L.append("  Reading it: ARM PWM near its maximum and FIELD CURRENT at the field\n"
                 "  minimum means the motor is out of voltage (speed setting can't help).\n"
                 "  ARM PWM well below max at full THROTTLE means the controller is\n"
                 "  holding speed down (speed limit active).")

    if gps:
        pairs = []
        for r in rows:
            g = interp(gps, r["time"])
            if g is not None and g > 2:
                pairs.append((r["SPEED INPUT"], g))
        if len(pairs) >= 10:
            sx = sum(a for a, _ in pairs); sy = sum(b for _, b in pairs)
            sxx = sum(a * a for a, _ in pairs); sxy = sum(a * b for a, b in pairs)
            n = len(pairs)
            slope = (n * sxy - sx * sy) / (n * sxx - sx * sx) if n * sxx != sx * sx else float("nan")
            icpt = (sy - slope * sx) / n
            L.append(f"\nGPS calibration ({n} moving samples): mph ~= {slope:.4f} * "
                     f"SPEED INPUT raw + {icpt:.2f}")
            top = max(r["SPEED INPUT"] for r in rows)
            L.append(f"GPS top speed (spikes filtered): {max(g for _, g in gps):.1f} mph")
            L.append(f"Top SPEED INPUT {top} -> {slope * top + icpt:.1f} mph by the fit")
        else:
            L.append("\nGPS: too few overlapping samples. Check the phone and laptop clocks.")
    return "\n".join(L)


def plot(rows, gps, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t0 = rows[0]["time"]
    t = [r["time"] - t0 for r in rows]
    panels = [("SPEED INPUT", "THROTTLE"), ("ARM CURRENT",), ("FIELD CURRENT",),
              ("ARM PWM", "FIELD PWM"), ("BATTERY VOLTS", "HEATSINK TEMP")]
    fig, axes = plt.subplots(len(panels), 1, figsize=(12, 2.4 * len(panels)), sharex=True)
    for ax, cols in zip(axes, panels):
        for c in cols:
            ax.plot(t, [r[c] if r[c] is not None else float("nan") for r in rows],
                    label=f"{c} (raw)", lw=1)
        if cols[0] == "SPEED INPUT" and gps:
            gx = [g[0] - t0 for g in gps]
            ax2 = ax.twinx()
            ax2.plot(gx, [g[1] for g in gps], color="k", lw=0.8, alpha=0.6, label="GPS mph")
            ax2.set_ylabel("GPS mph")
            ax2.legend(loc="upper right", fontsize=8)
        ax.legend(loc="upper left", fontsize=8)
        ax.grid(alpha=0.3)
    axes[-1].set_xlabel("seconds")
    fig.tight_layout()
    fig.savefig(out, dpi=110)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--gpx")
    args = ap.parse_args()
    log = Path(args.log)
    rows = load_log(log)
    if not rows:
        sys.exit("No data rows in the log.")
    gps = load_gpx(Path(args.gpx)) if args.gpx else None
    pj = log.with_suffix(".params.json")
    params = json.loads(pj.read_text()) if pj.exists() else None
    text = report(rows, gps, params)
    rep = log.with_name(log.stem + "-report.txt")
    rep.write_text(text + "\n")
    png = log.with_name(log.stem + "-plots.png")
    plot(rows, gps, png)
    print(text)
    print(f"\nSaved {rep} and {png}")


if __name__ == "__main__":
    main()
