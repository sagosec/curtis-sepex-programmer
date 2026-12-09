# 20261209-06-first-transmit.sr

First transmit from the client (`tools/curtis.py ping`), handheld unplugged.

- 30 s at 4 MHz. D0 = J3 top-right (CTL TX), D1 = J3 bottom-right
  (client TX through an FT232R with inverted TXD/RXD), GND. No series resistor.
- Serial number scrubbed: every char after the model number in the `P` reply
  is replaced with `X` on both lines (`tools/scrub_capture.py`).

- The CTL echoed the 9600 wake-up (`$` `00`) and `:PG2D` straight away:
  no autobaud needed (protocol.md A4).
- The CTL streamed the identify reply. Its first 44 chars match the
  handheld's. This early client version echoed char 44 too, so the CTL kept
  streaming (130 chars) until the client's length limit stopped it. That's
  how I1/I2 were found; the client now stops after 44 chars like the handheld.
- Client echo latency was 10–15 ms (the FTDI latency timer). The CTL
  tolerated it.
