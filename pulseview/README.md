# PulseView decoder

`curtis/` is a sigrok protocol decoder for the Curtis 1268 J3 programming
port. It stacks on the UART decoder and labels each frame with its meaning:

```
:R011AG5E   Read M1 ACCEL (0x011A)
;0FN03      M1 ACCEL = 15 (2.0 s)
:W011A10G5A WRITE M1 ACCEL (0x011A) = 16 (2.2 s)
:PG2D       Identify -> Controller 1268-5411
```

It also flags bad checksums, garbled bytes and incomplete frames, and marks
autobaud bursts as wake-up noise.

## Install

Link (or copy) the `curtis` folder into your user decoder directory, then
restart PulseView:

```sh
mkdir -p ~/.local/share/libsigrokdecode/decoders
ln -s "$PWD/pulseview/curtis" ~/.local/share/libsigrokdecode/decoders/curtis
sigrok-cli -L | grep curtis    # should list it
```

Or point `SIGROKDECODE_DIR` at the `pulseview/` folder for one session.

## Use in PulseView

1. Open a capture (for example `captures/20261209-04-write-revert.sr`).
2. Add a **UART** decoder: RX = D1, TX = D0, 9600 baud, 8N1, **Invert RX
   and Invert TX = yes**, data format ASCII.
3. Click the UART row's label, then **Stack Decoder** → **Curtis**.
4. Zoom in. The Curtis rows show *Frames*, *Meaning* and *Warnings*.

By default it decodes the controller's line (TX = D0), which carries the
whole conversation in order: the echoed request, the reply and the echoed
`$`. Choose "RX (programmer)" in the decoder's options to follow the other
line instead.

## Command line

```sh
sigrok-cli -i captures/20261209-04-write-revert.sr \
  -P uart:baudrate=9600:rx=D1:tx=D0:invert_rx=yes:invert_tx=yes,curtis \
  -A curtis=read:write:ident
```

Parameter names and scales come from `tables.py`, generated from
`curtis_serial` by `tools/gen_pulseview_tables.py`. Scales marked
HYPOTHESIS in `docs/parameters.md` are shown as best guesses.
