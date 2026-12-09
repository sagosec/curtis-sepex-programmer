#!/usr/bin/env bash
# Passive capture of J3 data lines with the fx2lafw logic analyzer.
# Usage: tools/capture.sh <session-name> [seconds] [samplerate]
# Writes captures/YYYYMMDD-NN-<session>.sr and a note stub next to it.
# Receive-only: the analyzer never drives the lines.
set -euo pipefail

session=${1:?usage: capture.sh <session> [seconds] [samplerate]}
secs=${2:-30}
rate=${3:-4000000}   # 4 MHz: >400x oversampling at 9600 baud

dir="$(cd "$(dirname "$0")/.." && pwd)/captures"
day=$(date +%Y%m%d)
n=1
while compgen -G "$dir/$day-$(printf %02d $n)-*.sr" >/dev/null; do n=$((n+1)); done
base="$dir/$day-$(printf %02d $n)-$session"

echo "Recording ${secs}s at ${rate} Hz on D0,D1 -> $base.sr"
sigrok-cli -d fx2lafw -c samplerate="$rate" -C D0,D1 --time "${secs}s" -o "$base.sr"

if [ -e "$base.md" ]; then
  echo "Wrote $base.sr ($base.md already exists, left as is)."
  exit 0
fi
cat > "$base.md" <<NOTE
# $(basename "$base").sr

- Date/time: $(date -Iseconds)
- Sample rate: $rate Hz, duration ${secs}s
- Channels: D0 = J3 top-right, D1 = J3 bottom-right, GND = bottom-left
- Key on? Handheld connected?
- What happened (with approximate timestamps):
- Observations:
NOTE
echo "Wrote $base.sr and $base.md (fill in the note)."
