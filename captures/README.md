# Captures

Logic-analyzer recordings of the J3 port, in sigrok format (`.sr`, open in
PulseView), each with a `.md` note of the same name.

- 4 MHz sample rate. **D0** = J3 top-right (controller TX),
  **D1** = J3 bottom-right (controller RX), GND = bottom-left.
- Decode as UART 9600 8N1 with **both lines inverted**: rx = D1, tx = D0.

| Capture | What's in it |
|---|---|
| `20261209-01-powerup` | Handheld power-up: autobaud, identify, parameter reads |
| `20261209-02-browse` | Handheld scrolling all 63 parameters |
| `20261209-03-monitor` | Handheld Monitor screen, cart parked |
| `20261209-04-write-revert` | Handheld writes M1 ACCEL 2.0 → 2.2 → 2.0 |
| `20261209-06-first-transmit` | Client's first identify (the streaming reply) |
| `20261209-07-ping2` | Client wake-up, identify, one read |
| `20261209-08-write1` | Client writes M1 ACCEL 2.2 |
| `20261209-09-revert1` | Client writes M1 ACCEL back to 2.0 |
| `20261209-10-speed25` | Client writes M1 FWD SPEED above the handheld's cap |

(Capture 05 was empty and isn't included.)

## Recording and publishing your own

Record with `tools/capture.sh <session> [seconds]`. It names files
`YYYYMMDD-NN-<session>.sr` and creates a note template.

The controller's identify (`P`) reply contains its **serial number**.
Before publishing a capture, run `tools/scrub_capture.py IN.sr OUT.sr`. It
replaces every char after the model number with `X`, with the same timing
on both lines, and checks the result by decoding it again. Keep originals
in `captures/private/`, which git ignores.
