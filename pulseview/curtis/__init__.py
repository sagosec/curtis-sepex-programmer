'''
Curtis 1268 SepEx J3 programming-port protocol.

Stacks on the UART decoder (9600 8N1, both lines INVERTED, RX = D1,
TX = D0). It reads the controller's TX line, which carries the whole
conversation in order: the echo of each request, the reply, and the echo of
the closing '$'. It shows each frame, what it means (parameter name and
value), and flags bad checksums and garbled bytes.

Protocol notes: docs/protocol.md in the curtis-sepex-programmer project.
Unofficial; not affiliated with Curtis Instruments.
'''

from .pd import Decoder
