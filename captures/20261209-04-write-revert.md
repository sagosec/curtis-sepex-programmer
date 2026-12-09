# 20261209-04-write-revert.sr

Handheld writing M1 ACCEL 2.0 → 2.2, then back to 2.0.

- 120 s at 4 MHz. D0 = J3 top-right (CTL TX), D1 = J3 bottom-right (HH TX),
  GND = bottom-left.
- Cart on jack stands, neutral, key on. Handheld on Parameters with
  M1 ACCEL selected.
- No identify reply in this capture.

| Time | Event |
|---|---|
| 8.576 s | `:W011A10G5A` (M1 ACCEL = 0x10) |
| 8.758 s | Same write repeated |
| 8.851 s | Read-back 0x011A = 0x10, shown as 2.2 |
| 28.998 s | `:W011A0FG2D` (M1 ACCEL = 0x0F) |
| 29.134 s | Same write repeated |
| 29.207 s | Read-back 0x011A = 0x0F, shown as 2.0 |

- 1,200 requests (1,196 R, 4 W). No UART errors.
- W gets no `;` reply; the echo is the only acknowledgement.
- Every other polled address stayed unchanged.
- Raw 16 shows as 2.2 and 15 as 2.0, so the ramp scale isn't linear.
