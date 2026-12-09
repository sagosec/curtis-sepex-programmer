# Protocol notes

What's known about the Curtis 1268 J3 programming protocol, worked out from
logic-analyzer captures of a handheld programmer and then confirmed by this
project's own client.

Each finding is marked **CONFIRMED**, **HYPOTHESIS** or **REFUTED**, with
its evidence. Capture files are in [`captures/`](../captures/); timestamps
are seconds from the start of the capture. Finding IDs (P1, W6, …) are
stable, and the code refers to them.

Notation: **HH** = handheld programmer, **CTL** = controller (1268-5411).
D0 = J3 top-right, D1 = J3 bottom-right (see [hardware.md](hardware.md)).

## Physical layer

| # | Claim | Status | Evidence |
|---|---|---|---|
| P1 | 9600 baud, 8N1 | CONFIRMED | `20261209-01-powerup.sr`: shortest pulses 102.75–103.25 µs on D0 (1 bit = 104.2 µs at 9600). Decoding at 9600 8N1 inverted gives 5 frame errors in ~2,200 bytes, and 129/129 frame checksums verify. |
| P2 | Inverted TTL (idle low) | CONFIRMED | Same capture: both lines idle low (D0 high 2.1% of the time, D1 6.6%). Inverted decode: 5 frame errors. Non-inverted: 2,174. |
| P3 | The port is quiet until a programmer talks to it | CONFIRMED | Same capture: D0 has no edges from 0 to 23.11 s. The CTL's first transmission is an echo of the HH. |
| P4 | Open-collector outputs, pull-up supplied by the programmer | REFUTED | The client works through a plain FT232R adapter with no pull-ups (`20261209-07-ping2.sr`). |
| P5 | Not RS-232 (no negative idle) | CONFIRMED | Multimeter peak-hold never below 0 V on either data line during HH boot, scrolling and monitor. RS-232 idles at −3 to −15 V. |
| P6 | Top-right = CTL RX, bottom-right = CTL TX (from Molex pin numbering) | **REFUTED** | `20261209-01-powerup.sr`: bottom-right (D1) carries the HH's wake-up from 12.96 s while D0 is silent. The model-number reply appears on top-right (D0) at 24.608 s. |
| P6′ | **Top-right = CTL TX (→ HH). Bottom-right = CTL RX (← HH).** | CONFIRMED | As above. |
| P7 | High level about 3.9–5 V | HYPOTHESIS | Meter peak-hold 3.888 V on bottom-right during HH boot; peak-hold under-reads 104 µs bits. Works with a 5 V FT232R. Needs a scope to pin down. |

## Link layer

| # | Claim | Status | Evidence |
|---|---|---|---|
| L1 | **Every byte is echoed** by the receiving side, about 1.1 ms (≈ one byte time) after it ends. Both sides do it. | CONFIRMED | `20261209-01-powerup.sr`, e.g. HH `P` at 24.5847 s on D1, CTL echo on D0 at 24.5857 s; CTL `;` at 24.6082 s, HH echo at 24.6093 s. |
| L2 | The CTL's echo of a frame-start `:` is slower, about 8–10 ms. | CONFIRMED | Same capture, e.g. HH `:` 24.9240 s → CTL `:` 24.9327 s. |
| L3 | Traffic is printable ASCII, with hex digits for numbers. | CONFIRMED | Same capture, all frames after 24.57 s. |
| L4 | At full throttle, about 1 reply in 150 arrives with a garbled byte (motor noise). Closing the transaction with `$` keeps the link in step. | CONFIRMED (1 event) | Drive log (not published), e.g. `;(0N7D`. |
| L5 | A client that stops mid-reply leaves the CTL waiting for an echo. Echoing whatever it sends until it goes quiet, then `$`, recovers the link. | CONFIRMED | Seen after a client crash. Handled in `Link.wake()`. |

## Wake-up (autobaud)

| # | Claim | Status | Evidence |
|---|---|---|---|
| A1 | The HH **autobauds**: it sends bursts at 57600, 38400, 19200 and 9600 in turn, about 2.4 s apart, until the CTL echoes. (Decoded at 9600, these show up as `FE`/`F4` bytes.) | CONFIRMED | `20261209-01-powerup.sr`, D1 bit widths: 15.79 s 17.4 µs (57600), 18.24 s 26 µs (38400), 20.68 s 52 µs (19200), 23.11 s 104 µs (9600). |
| A2 | The CTL only talks at **9600**. | CONFIRMED | Same capture: D0 pulses are always multiples of ~104 µs. First CTL echo at 23.1135 s. |
| A3 | Once the link is up, the HH tries 57600 once more. The CTL answers at 9600 and the HH carries on at 9600. | CONFIRMED | Same capture, 24.44 s. |
| A4 | A client can skip autobaud: open at 9600 and send `$` `00`. | CONFIRMED | `20261209-06-first-transmit.sr`, `20261209-07-ping2.sr`. |

## Frames

Request (programmer → CTL), every byte echoed:

```
:  <cmd> <args...>  G  <cc>
```

Reply (CTL → programmer), every byte echoed:

```
;  <data hex...>  N  <cc>
```

Then the programmer sends `$` to end the transaction and starts the next `:`.

| # | Claim | Status | Evidence |
|---|---|---|---|
| F1 | `<cc>` is the XOR of every character from the start char (`:` or `;`) through the separator (`G` or `N`), as 2 uppercase hex digits. | CONFIRMED | 129/129 frames in `20261209-01-powerup.sr`. Example: `:R0110G` → `2F`, `;83N` → `7E`. |
| F2 | `$` ends each transaction. A bare `$` about once a second keeps an idle link alive. | CONFIRMED | `20261209-02-browse.sr` 0.37 s and 1.37 s. The client ends every transaction with `$` and the CTL echoes it (`20261209-07-ping2.sr`). |

### Commands

| Cmd | Request | Reply | Meaning |
|---|---|---|---|
| `P` | `:PG2D` | `;` + model number + more data, streamed (see I1–I4) | Identify |
| `R` | `:R0110G2F` | `;83N7E` | Read 1 byte at a 4-hex-digit address |
| `W` | `:W011A10G5A` | none: just the echo, and no `$` | Write 1 byte: 4 hex digits of address, then 2 of value |

## Identify (`P`)

| # | Claim | Status | Evidence |
|---|---|---|---|
| I1 | The CTL streams the `P` reply for as long as each byte is echoed. There's no `N` or checksum. | CONFIRMED | `20261209-06-first-transmit.sr`: every byte echoed, the CTL kept going (130 chars). |
| I2 | The HH takes 44 chars (`;` included), does **not** echo the 44th, and sends `$` about 8 ms later. The CTL stops. | CONFIRMED | `20261209-01-powerup.sr` 24.6082–24.7125 s. The client does the same (`20261209-07-ping2.sr`). |
| I3 | The reply starts with the model number (`12685411`) and then contains the **controller serial number**. | CONFIRMED | Matches the label. In this repo's captures, everything after the model is replaced with `X` (`tools/scrub_capture.py`). |
| I4 | The CTL sends 2 bytes before waiting for an echo, and tolerates echo delays of at least 15 ms. | CONFIRMED | `20261209-06-first-transmit.sr` 4.89–5.28 s. |

## Reading

| # | Claim | Status | Evidence |
|---|---|---|---|
| C1 | Parameters are at 0x01xx. All 63 handheld menu items are mapped: 59 addresses plus a flags byte at 0x0122. | CONFIRMED | `20261209-02-browse.sr`; map in [parameters.md](parameters.md). |
| C2 | While a menu is open, the HH re-reads the 8 visible rows in a loop, about one read every 100 ms. | CONFIRMED | `20261209-02-browse.sr`, 2.35–89.9 s. |
| C3 | At power-up the HH sends one `P`, then 65 `R` reads of 0x0110–0x0195, about 57 ms each. | CONFIRMED | `20261209-01-powerup.sr` 24.92–28.66 s. |
| C4 | 0x0110–0x0112 are read only at power-up. Their meaning is unknown. | CONFIRMED (read pattern) | Absent from the 90 s browse capture. |

## Writing

| # | Claim | Status | Evidence |
|---|---|---|---|
| W1 | The HH sends **each write twice**, about 180 ms apart, with 1–2 reads in between, then reads the address back. | CONFIRMED (2 of 2) | `20261209-04-write-revert.sr`: `:W011A10G5A` at 8.576 s and 8.758 s, read-back `;10` at 8.851 s. `:W011A0FG2D` at 28.998 s and 29.134 s, read-back `;0F` at 29.207 s. |
| W2 | There's no reply frame and no `$`. The only acknowledgement is the byte-by-byte echo. | CONFIRMED | Same capture. |
| W3 | No unlock or login comes before a write. | CONFIRMED for M1 ACCEL | Same capture: only ordinary reads before the W. |
| W4 | Whether one W would be enough (the second may be a retry or part of a commit) | HYPOTHESIS | Not tested. The client copies the HH and sends two. |
| W5 | A write takes effect immediately and reads back correctly. Other values are untouched. | CONFIRMED | 0x011A: 15 → 16 → 15. All other polled addresses unchanged. |
| W6 | A client copying the HH sequence (W, read, same W, read-back) writes successfully without the handheld. The value reaches EEPROM and survives a key cycle. | CONFIRMED (2 writes) | `20261209-08-write1.sr` 19.217 s / 19.501 s, read-back `;10`. The handheld then showed M1 ACCEL 2.2. Reverted in `20261209-09-revert1.sr`, read-back `;0F`. |
| W7 | The CTL stores M1 FWD SPEED **above the handheld's cap of 15**: raw 156 (25.0 shown) read back as written. | CONFIRMED (storage) | `20261209-10-speed25.sr` 18.572 s / 18.847 s, read-back `;9C`. Whether the CTL honours more than 15 is unknown: the test cart couldn't go faster anyway ([field-notes.md](field-notes.md)). This project's allowlist still caps M1 FWD SPEED at raw 94 (15.0). |

## Monitor values

Read with the same `R` command, at addresses **0x00xx**. The HH polls the 8
visible rows of its Monitor screen just as it does for parameters. Map:
`curtis_serial/monitor.py`. Source: `20261209-03-monitor.sr` (parked), plus
drive logs.

| # | Item | Addr | Raw parked | Shown | Scale | Status |
|---|---|---|---|---|---|---|
| 1 | SPEED INPUT | 0x005A | 3 | 0.6 | 0.2/count, same as EMB SPD VALUE | addr CONFIRMED, scale HYPOTHESIS |
| 2 | THROTTLE | 0x003E | 0 | 0 | 0–255 at full pedal in drive logs | addr CONFIRMED |
| 3 | BATTERY VOLTS | 0x0034 | 137 | 54 | ≈0.395 V/count, same as OVERVOLTAGE | addr CONFIRMED, scale HYPOTHESIS |
| 4 | HEATSINK TEMP | 0x0041 | 164 | 32 | Raw **falls** as the heatsink warms | addr CONFIRMED |
| 5 | MODE | 0x007A | 0 | 1 | raw + 1? | addr CONFIRMED |
| 6 | ARM CURRENT | 0x00A4 | 127–128 | 0 | Offset: ~128 = 0 A; scale unknown | addr CONFIRMED |
| 7 | FIELD CURRENT | 0x0030 | 48 | 24.0 | 0.5 A/count, same units as the FLD MIN parameters (M1) | CONFIRMED |
| 8 | ARM PWM | 0x0038 | 0 | 0 | 255 = 100% at full throttle | addr CONFIRMED |
| 9 | FIELD PWM | 0x0039 | 0 | 0 | ? | addr CONFIRMED |
| 10–16 | FOOT, KEY, FORWARD, REVERSE, MODE SWITCH, AUX CONTACTOR, MAIN DRIVER | 0x0025 / 0x006F / 0x007E | 0x04 / 0x00 / 0x4C | all Off | bits, layout unknown | HYPOTHESIS |

| # | Claim | Status | Evidence |
|---|---|---|---|
| M1 | FIELD CURRENT (0x0030) and M1 FWD FLD MIN (0x0134) use the same units: at top speed the monitor reads exactly the setting. | CONFIRMED (2 drives) | Raw 11 with FLD MIN 11, raw 10 with FLD MIN 10. |
| M2 | SPEED INPUT reads raw 3 (0.6) when parked, not 0. A "speed must be 0" check would refuse every write, so the client allows raw ≤ 3 for 2 s. | CONFIRMED | `20261209-03-monitor.sr`; every client write since. |

## Access levels

| # | Claim | Status | Evidence |
|---|---|---|---|
| H1 | The access level (User / OEM / Dealer) is negotiated in a handshake | HYPOTHESIS, no sign of it | No login or key exchange at power-up: only wake-up, `P`, then reads. Writes need no unlock (W3). The handheld's own limits, such as M1 FWD SPEED max 15, aren't enforced by the CTL (W7). |

## Open questions

- Scales for the ramps (raw 15 = 2.0 s, 16 = 2.2 s, 23 = 3.2 s, 27 = 3.6 s:
  not linear), ARM CURRENT, PWM and heatsink temperature.
- Bit layout of the flags byte 0x0122 and of the monitor input bytes.
- Whether one W frame is enough (W4).
- What 0x0110–0x0112 hold (C4).
- The rest of the `P` reply after the serial number.
