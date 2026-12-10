##
## Curtis 1268 J3 protocol decoder for libsigrokdecode / PulseView.
## SPDX-License-Identifier: MIT
##

import sigrokdecode as srd

from .tables import ADDRS, RAMP_POINTS

HEX = set('0123456789ABCDEF')
RX, TX = 0, 1

# raw -> shown value, matching curtis_serial/params.py SCALES (HYPOTHESIS
# for most; see docs/parameters.md).
def _ramp(r):
    return '%.1f s' % RAMP_POINTS[r] if r in RAMP_POINTS else '~%.1f s' % (r * 2.0 / 15)

SCALES = {
    'amps5': lambda r: '%d A' % (r * 5),
    'amps0.5': lambda r: '%.1f A' % (r * 0.5),
    'pct': lambda r: '%.0f%%' % (r / 2.55),
    'speed': lambda r: '%.1f' % (r * 0.16),
    'speed_in': lambda r: '%.1f' % (r * 0.2),
    'ramp': _ramp,
    'batt_v': lambda r: '%.1f V' % (r * 0.395),
    'throt_v': lambda r: '%.2f V' % (r / 62.0),
    'thirtieths': lambda r: '%.2f s' % (r / 30.0),
    'int': lambda r: '%d' % r,
}


def xor(s):
    c = 0
    for ch in s:
        c ^= ord(ch)
    return '%02X' % c


def describe(addr, raw):
    name, scale = ADDRS.get(addr, ('0x%04X' % addr, 'unknown'))
    fn = SCALES.get(scale)
    shown = ' (%s)' % fn(raw) if fn and scale != 'int' else ''
    return name, '%d%s' % (raw, shown)


class Decoder(srd.Decoder):
    api_version = 3
    id = 'curtis'
    name = 'Curtis'
    longname = 'Curtis 1268 J3 programmer protocol'
    desc = 'Curtis SepEx motor controller programming port (unofficial).'
    license = 'mit'
    inputs = ['uart']
    outputs = []
    tags = ['Automotive']
    options = (
        {'id': 'line', 'desc': 'Line to decode', 'default': 'TX (controller)',
         'values': ('TX (controller)', 'RX (programmer)')},
    )
    annotations = (
        ('request', 'Request'),     # 0
        ('reply', 'Reply'),         # 1
        ('end', 'End ($)'),         # 2
        ('read', 'Read'),           # 3
        ('write', 'Write'),         # 4
        ('ident', 'Identify'),      # 5
        ('warning', 'Warning'),     # 6
        ('noise', 'Noise / wake-up'),  # 7
    )
    annotation_rows = (
        ('frames', 'Frames', (0, 1, 2)),
        ('meaning', 'Meaning', (3, 4, 5)),
        ('warnings', 'Warnings', (6, 7)),
    )

    def __init__(self):
        self.reset()

    def reset(self):
        self.buf = ''        # chars of the frame being assembled
        self.ss = None       # its start sample
        self.kind = None     # 'req' or 'rep'
        self.after_sep = -1  # chars seen after 'G'/'N' (-1 = separator not seen yet)
        self.last_req = None # (cmd, args) of the last complete request
        self.req_ss = None
        self.noise_ss = self.noise_es = None
        self.es = None

    def start(self):
        self.out_ann = self.register(srd.OUTPUT_ANN)
        self.want = TX if self.options['line'].startswith('TX') else RX

    def put_(self, ss, es, cls, texts):
        self.put(ss, es, self.out_ann, [cls, texts])

    def flush_noise(self):
        if self.noise_ss is not None:
            self.put_(self.noise_ss, self.noise_es, 7, ['Wake-up / noise', 'Noise', 'N'])
            self.noise_ss = None

    def noise(self, ss, es):
        if self.noise_ss is None:
            self.noise_ss = ss
        self.noise_es = es

    def end_frame(self, es):
        text, ss = self.buf, self.ss
        self.buf, self.ss, self.kind, self.after_sep = '', None, None, -1
        return text, ss

    def request_done(self, es):
        text, ss = self.end_frame(es)
        body, cc = text[:-2], text[-2:]
        self.put_(ss, es, 0, [text, text[:2]])
        if xor(body) != cc:
            self.put_(ss, es, 6, ['Bad checksum: expected %s' % xor(body), 'Bad cc', '!'])
        cmd, args = body[1], body[2:-1]
        self.last_req = (cmd, args)
        self.req_ss = ss
        if cmd == 'R' and len(args) == 4:
            name = ADDRS.get(int(args, 16), ('0x%s' % args, ''))[0]
            self.put_(ss, es, 3, ['Read %s (0x%s)' % (name, args), 'Read %s' % name, 'R'])
        elif cmd == 'W' and len(args) == 6:
            addr, raw = int(args[:4], 16), int(args[4:], 16)
            name, val = describe(addr, raw)
            self.put_(ss, es, 4, ['WRITE %s (0x%04X) = %s' % (name, addr, val),
                                  'WRITE %s = %s' % (name, val), 'W'])
            self.last_req = None  # a write gets no reply
        elif cmd == 'P':
            self.put_(ss, es, 5, ['Identify', 'ID', 'P'])
        else:
            self.put_(ss, es, 0, ['Command %s %s' % (cmd, args), cmd])

    def reply_done(self, es):
        text, ss = self.end_frame(es)
        body, cc = text[:-2], text[-2:]
        self.put_(ss, es, 1, [text, text[:3]])
        if xor(body) != cc:
            self.put_(ss, es, 6, ['Bad checksum: expected %s' % xor(body), 'Bad cc', '!'])
        data = body[1:-1]
        if self.last_req and self.last_req[0] == 'R' and len(data) == 2:
            addr = int(self.last_req[1], 16)
            name, val = describe(addr, int(data, 16))
            self.put_(ss, es, 3, ['%s = %s' % (name, val), '= %s' % val, '='])

    def ident_done(self, es):
        text, ss = self.end_frame(es)
        model = text[1:9]
        label = '%s-%s' % (model[:4], model[4:]) if len(model) == 8 else model
        self.put_(ss, es, 1, [text, text[:9] + '…'])
        self.put_(ss, es, 5, ['Controller %s (+%d more chars, incl. serial number)'
                              % (label, len(text) - 9), label])
        self.last_req = None

    def decode(self, ss, es, data):
        ptype, rxtx, pdata = data
        if ptype != 'FRAME' or rxtx != self.want:
            return
        value, valid = pdata
        ch = chr(value) if 32 <= value < 127 else None

        # An identify reply is a stream with no N/cc: it ends at '$' or ':'.
        if self.kind == 'id' and ch not in ('$', ':'):
            if ch is None or not ch.isalnum():
                self.put_(ss, es, 6, ['Garbled byte 0x%02X' % value, 'Garbled', '!'])
            self.buf += ch or '?'
            self.es = es
            return
        if self.kind == 'id':
            self.ident_done(self.es)

        if not valid or ch is None:
            if self.kind:
                self.put_(ss, es, 6, ['Garbled byte 0x%02X in frame' % value, 'Garbled', '!'])
                self.buf += '?'
            else:
                self.noise(ss, es)
            return

        if ch == ':':
            self.flush_noise()
            if self.kind:
                self.put_(self.ss, ss, 6, ['Incomplete frame: %s' % self.buf, 'Incomplete', '!'])
            self.buf, self.ss, self.kind, self.after_sep = ':', ss, 'req', -1
            return
        if ch == ';' and not self.kind:
            self.flush_noise()
            self.buf, self.ss, self.after_sep = ';', ss, -1
            self.kind = 'id' if self.last_req and self.last_req[0] == 'P' else 'rep'
            self.es = es
            return
        if ch == '$' and not self.kind:
            self.flush_noise()
            if self.last_req is not None or self.req_ss is not None:
                self.put_(ss, es, 2, ['$ (end of transaction)', '$'])
            else:
                self.put_(ss, es, 2, ['$ (keep-alive / wake-up)', '$'])
            self.last_req, self.req_ss = None, None
            return
        if not self.kind:
            self.noise(ss, es)
            return

        self.buf += ch
        sep = 'G' if self.kind == 'req' else 'N'
        if self.after_sep < 0 and ch == sep:
            self.after_sep = 0
        elif self.after_sep >= 0:
            if ch not in HEX:
                self.put_(self.ss, es, 6, ['Garbled frame: %s' % self.buf, 'Garbled', '!'])
                self.end_frame(es)
                return
            self.after_sep += 1
            if self.after_sep == 2:
                (self.request_done if self.kind == 'req' else self.reply_done)(es)
        elif len(self.buf) > 48:
            self.put_(self.ss, es, 6, ['Frame too long', 'Long', '!'])
            self.end_frame(es)
