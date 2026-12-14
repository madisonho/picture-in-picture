#!/usr/bin/env bash
# Render a tiny recap from generated test images (no real photos) and check the result.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/sample"
i=1
for src in testsrc2 smptebars rgbtestsrc mandelbrot; do
  ffmpeg -hide_banner -loglevel error -f lavfi -i "$src=size=1200x800" -frames:v 1 "$TMP/sample/photo_$i.png"
  i=$((i + 1))
done
python3 "$ROOT/pip-photo-recap/scripts/pip_recap.py" --dir "$TMP/sample" --size 540x360 --seed 1
OUT="$TMP/sample/outputs/sample_recap.mp4"
test -s "$OUT"
test -s "$TMP/sample/outputs/sample_recap_work/contact_sheet.jpg"
DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")"
python3 -c "import sys; d=float(sys.argv[1]); assert 3.9 < d < 4.1, d; print('smoke test ok:', d, 's')" "$DUR"
