#!/usr/bin/env python3
"""Check the host setup. Touches no hardware except a USB scan for the analyzer."""

import grp
import os
import shutil
import subprocess
from pathlib import Path

ok = True


def check(label, cond, hint=""):
    global ok
    print(f"[{'ok' if cond else 'FAIL'}] {label}" + ("" if cond else f"  -> {hint}"))
    ok &= bool(cond)


for b in ("sigrok-cli", "pulseview", "ftdi_eeprom"):
    check(f"{b} on PATH", shutil.which(b), "sudo pacman -S pulseview sigrok-cli libftdi")

fw = list(Path("/usr/share/sigrok-firmware").glob("fx2lafw-*.fw"))
check("fx2lafw firmware", fw, "sudo pacman -S sigrok-firmware-fx2lafw")

rules = list(Path("/usr/lib/udev/rules.d").glob("*sigrok*"))
check("libsigrok udev rules", rules, "installed with libsigrok; replug analyzer after install")

try:
    import serial  # noqa: F401
    check(f"pyserial {serial.__version__}", True)
except ImportError:
    check("pyserial", False, "sudo pacman -S python-pyserial")

user = os.environ.get("USER", "")
uucp = grp.getgrnam("uucp")
listed = user in uucp.gr_mem
active = uucp.gr_gid in os.getgroups()
check("user listed in uucp group (/etc/group)", listed, "sudo usermod -aG uucp $USER")
check("uucp group active in this session", active,
      "log out of the desktop and back in (a new terminal isn't enough), "
      "or start the program from a shell after running: newgrp uucp")

# Optional until phase 3: report, don't fail.
print(f"[{'ok' if Path('/dev/ttyUSB0').exists() else 'info'}] /dev/ttyUSB0 (FTDI adapter, not needed until phase 3)")

if shutil.which("sigrok-cli"):
    out = subprocess.run(["sigrok-cli", "--scan"], capture_output=True, text=True).stdout
    check("logic analyzer detected (fx2lafw)", "fx2lafw" in out, "plug in analyzer; replug after udev rules install")

raise SystemExit(0 if ok else 1)
