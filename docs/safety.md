# Safety

These rules are non-negotiable. The client enforces the ones it can in code.

1. **Never connect the supply pin** (J3 top-left, ~15 V) to anything.
2. **Measure the data lines with the handheld connected and active** before
   connecting a logic analyzer or USB-serial adapter. Stop if either line
   goes above 5.5 V or below 0 V.
3. **Laptop on battery** (unplugged from the wall) and **cart off its
   charger** whenever the laptop is wired to the cart. This avoids ground
   loops through the charger and the laptop's power supply.
4. **Passive first.** On an untested controller, capture and decode the
   handheld's traffic before transmitting anything.
5. **Writes only with the drive wheels off the ground** (cart on jack
   stands), and only with explicit confirmation of each write.
6. **Back up the full parameter set** before the first write. Verify every
   write by reading it back.
7. **Allowlist only.** Never write EMB (parking brake), braking,
   throttle-fault, overvoltage, or low-voltage parameters. The allowlist and
   its hard raw bounds live in code (`curtis_serial/safety.py`). As
   published:

   | Parameter | Allowed raw values | Shown |
   |---|---|---|
   | M1 ACCEL | 15–16 | 2.0–2.2 s |
   | M1 FWD SPEED | 50–94 | 8.0–15.0 (handheld maximum) |
   | M1 FWD FLD MIN | 10–11 | 5.0–5.5 A |
   | M2 FWD SPEED, RPM TO SPEED, M1 MAIN C/L | none yet | writes refused |

   Widen a bound only deliberately, one step at a time, and test each step.
8. **No write loops.** Controller EEPROM has limited write endurance.
9. **No writes while the cart is moving.** The client refuses unless the
   SPEED INPUT monitor value has read raw 3 or less (0.6 shown) for the last
   2 seconds. On the test cart it reads 0.6 when parked, so "exactly 0"
   would block every write.
