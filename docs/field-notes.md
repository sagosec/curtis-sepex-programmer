# Field notes: top speed on the test cart

Results from drive logs on the test cart (1268-5411, Cushman Hauler 1000,
48 V lithium, 18" tires, 14.76:1 axle, AMD DV1-4001 motor). They're specific
to this vehicle, but the method carries over to others: log with
`tools/curtis.py monitor`, record a phone GPS track, and run
`tools/analyze.py LOG.csv --gpx TRACK.gpx`.

The drive logs and GPS tracks aren't published (they contain location data).
The numbers below come from them.

## Speed calibration

| # | Finding | Status |
|---|---|---|
| S1 | SPEED INPUT (monitor 0x005A) to real speed: **mph ≈ 0.22 × raw**, so one shown unit (0.2/count) is about 1.1 mph, with RPM TO SPEED 50 on 18" tires. | CONFIRMED, 2 drives, 528 GPS samples (slopes 0.228 and 0.216, GPS spikes median-filtered) |

## What limits top speed

| # | Finding | Status |
|---|---|---|
| W8 | Raising M1 FWD SPEED from 15 to 25 didn't change top speed (17–18 mph by GPS). At full throttle and top speed, ARM PWM was 255 (100%) and FIELD CURRENT sat exactly at M1 FWD FLD MIN. The motor was **out of voltage**: the speed limit wasn't what held it back. | CONFIRMED, 1 drive |
| W9 | Lowering M1 FWD FLD MIN from 11 to 10 (5.5 → 5.0 A, more field weakening) raised top speed about 5%: SPEED INPUT 77 → 81, about 17.0 → 18.2 mph. At top speed, field current sat at the new minimum, ARM PWM was still 100%, and armature current was unchanged on the flat. | CONFIRMED, 1 drive each |
| R1 | At 18.2 mph the motor turns about **5,000 rpm** (18" tires, 14.76:1). That's about 1.9× the motor's rated 2,685 rpm (2.4 kW rating, from a parts-retailer listing). | Calculation from GPS and tire size |

Reading a drive log for this: if ARM PWM is near 255 and FIELD CURRENT is at
the field minimum at full throttle, the motor is voltage-limited, and the
speed setting can't help. If ARM PWM is well below 255 at full throttle, the
controller is holding speed down.

## Trade-offs

- **Field weakening** (lower FLD MIN) buys speed with RPM: less torque, more
  heat, more brush and commutator wear, and weaker field braking. With no
  published maximum RPM for this motor, the test cart stopped at 10.
- **Taller tires** buy speed at the same motor RPM, at the cost of hill and
  launch torque. Recalibrate S1 afterwards.
- **M1 FWD SPEED** also limits downhill speed, where the controller brakes
  the motor. Setting it far above the real top speed gives up that
  protection for no gain on the flat.
