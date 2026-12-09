# Hardware

## Tested setup

- **Controller:** Curtis 1268-5411 SepEx, 36–48 V, 400 A.
- **Vehicle:** Cushman Hauler 1000, 48 V lithium pack, E-Z-GO 74612G01 rear
  axle (14.76:1), 18" tires.
- **Motor:** Advanced Motors & Drives DV1-4001, 48 V SepEx.

Other 1268 variants probably use the same port and protocol, but only the
1268-5411 has been tested.

The controller has three low-current connectors on top: J1 (logic),
J2 (speed sensor) and J3 (programmer). Everything here uses J3.

## J3 programming port

Controller side: a 2×2 Molex Mini-Fit Jr shrouded male header. Positions
below are with the **latch ramp on the right**.

| Position | Role | Key on, nothing plugged in |
|---|---|---|
| Top-left | Programmer supply (~15 V). **Never connect anything to it.** | ~15 V |
| Bottom-left | Ground (continuity to B−) | 0 V |
| Top-right | Controller **TX** (to the programmer) | ~0.09 V |
| Bottom-right | Controller **RX** (from the programmer) | ~0.4 V |

The data directions were confirmed from captures (see
[protocol.md](protocol.md), P6′). They are the opposite of what standard
Molex numbering suggests, so don't rely on pin numbers.

The lines are **inverted TTL**: they idle low and pulse up to logic high.
With the handheld connected, a multimeter's peak-hold reads up to about
0.9 V while idling or scrolling, and about 3.9 V on bottom-right during the
handheld's power-up burst. Meter peak-hold under-reads 104 µs bits, so
treat those as lower bounds. Neither line went below 0 V or above 5.5 V.

**Before connecting a logic analyzer or adapter, measure both data lines
yourself** with the handheld connected and active ([safety.md](safety.md),
rule 2). Stop if either line leaves 0–5.5 V.

## Tapping the port

A pass-through cable between the handheld and J3 lets you probe the lines
while the handheld works normally. An ATX 4-pin (P4) CPU power extension
fits the Mini-Fit Jr header. Back-probe pins in its connector work well for
clipping on.

- **Ignore the extension's wire colours.** ATX colours mean nothing here:
  a black wire may carry data or the ~15 V supply. Identify each wire by its
  J3 position with a continuity check, and label both ends.
- Leave the supply wire unprobed and insulated.

## USB-serial adapter (to talk to the controller)

Any **FTDI FT232R** adapter with a 5 V I/O setting works. The one tested is a
DSD TECH SH-U09C5 (genuine FT232RL, USB ID 0403:6001), with its VCCIO
jumper set to 5 V.

### Invert TXD and RXD in the adapter's EEPROM

The port is inverted TTL. Inverting in software doesn't work, but the
FT232R can invert its own TXD and RXD pins, set in its EEPROM. This is a
one-time change that persists, and it can be undone from a backup.

```sh
# 1. Read the EEPROM twice and check the two copies match (needs libftdi's ftdi_eeprom).
cat > read.conf <<'EOF'
vendor_id=0x0403
product_id=0x6001
filename="ftdi-backup.bin"
flash_raw=true
EOF
ftdi_eeprom --read-eeprom read.conf
cp ftdi-backup.bin ftdi-backup-2.bin && ftdi_eeprom --read-eeprom read.conf
cmp ftdi-backup.bin ftdi-backup-2.bin && echo "backup OK"

# 2. Make a patched copy: sets the TXD/RXD invert bits and fixes the checksum.
python3 tools/ftdi_invert.py ftdi-backup.bin ftdi-inverted.bin

# 3. Flash the patched copy, then unplug and replug the adapter.
sed 's/ftdi-backup.bin/ftdi-inverted.bin/' read.conf > flash.conf
ftdi_eeprom --flash-eeprom flash.conf
```

Keep `ftdi-backup.bin` somewhere safe. It contains the adapter's own serial
number, so don't publish it. To undo, flash the backup the same way.

After replugging, TXD should read about 0 V to GND at idle, instead of the
usual ~5 V.

### Wiring

| Adapter pin | J3 position |
|---|---|
| GND | Bottom-left (ground). Connect it first. |
| RXD | Top-right (controller TX) |
| TXD | Bottom-right (controller RX) |
| VCC, RTS, CTS | **Not connected** |

Unplug the handheld first: only one programmer can talk on the line at a
time. Remove the adapter's TXD–RXD loopback jumper if it shipped with one.

The tested setup used no series resistors. A 1 kΩ resistor in each data line
is a cheap extra precaution.

On Linux the adapter appears as `/dev/ttyUSB0`. Your user needs serial port
access: the `uucp` group on Arch, `dialout` on Debian and Ubuntu. Log out and
back in after adding it. `python3 tools/check_env.py` checks this.

## Logic analyzer (to watch the line)

Any sigrok-supported analyzer works. The tested one is a 24 MHz, 8-channel
FX2-based unit (sigrok driver `fx2lafw`). Capture with
`tools/capture.sh <session> [seconds]`, which records D0 and D1 at 4 MHz.

| Analyzer | J3 position |
|---|---|
| D0 (CH0) | Top-right (controller TX) |
| D1 (CH1) | Bottom-right (controller RX) |
| GND | Bottom-left |

- Connect GND before any channel. Cheap FX2 analyzers have little input
  protection: keep everything under 5 V, and consider 1 kΩ series resistors.
- Plug it straight into the computer, not through a hub. It streams
  continuously and has no onboard memory.
- The analyzer and the USB adapter can share the same three leads.
- Decode in PulseView or sigrok-cli as UART, 9600 8N1, **both lines
  inverted**, with rx = D1 and tx = D0.

## Raspberry Pi (not started)

A Pi's UART is 3.3 V, and the port's inversion has to happen in hardware:
a BSS138-style level shifter plus an inverter such as a 74HC14.
