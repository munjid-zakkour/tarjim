#!/usr/bin/env bash
# Generate the full Tarjim icon set from the source SVGs.
# Requires: rsvg-convert (librsvg), magick (ImageMagick), iconutil (macOS, for .icns).
set -euo pipefail
cd "$(dirname "$0")/.."            # docs/design
LOGO=logo
OUT=icons
mkdir -p "$OUT/png" "$OUT/Tarjim.iconset"

echo "== PNG set (full mark >=48, simplified favicon <=32) =="
for s in 512 256 192 128 64 48; do rsvg-convert -w $s -h $s "$LOGO/tarjim-mark.svg"    -o "$OUT/png/icon-$s.png"; done
for s in 32 16;               do rsvg-convert -w $s -h $s "$LOGO/tarjim-favicon.svg" -o "$OUT/png/icon-$s.png"; done

echo "== PWA + maskable + social =="
rsvg-convert -w 192  -h 192 "$LOGO/tarjim-mark.svg"     -o "$OUT/pwa-192.png"
rsvg-convert -w 512  -h 512 "$LOGO/tarjim-mark.svg"     -o "$OUT/pwa-512.png"
rsvg-convert -w 512  -h 512 "$LOGO/tarjim-maskable.svg" -o "$OUT/pwa-maskable-512.png"
rsvg-convert -w 1280 -h 640 "$LOGO/tarjim-social.svg"   -o "$OUT/social-1280x640.png"
rsvg-convert -w 44   -h 44  "$LOGO/tarjim-mark-mono.svg" -o "$OUT/tray-mono-44.png"

echo "== Windows .ico =="
magick "$OUT/png/icon-16.png" "$OUT/png/icon-32.png" "$OUT/png/icon-48.png" "$OUT/png/icon-256.png" "$OUT/tarjim.ico"

echo "== macOS .icns =="
IS="$OUT/Tarjim.iconset"
rsvg-convert -w 16   -h 16   "$LOGO/tarjim-favicon.svg" -o "$IS/icon_16x16.png"
rsvg-convert -w 32   -h 32   "$LOGO/tarjim-favicon.svg" -o "$IS/icon_16x16@2x.png"
rsvg-convert -w 32   -h 32   "$LOGO/tarjim-favicon.svg" -o "$IS/icon_32x32.png"
rsvg-convert -w 64   -h 64   "$LOGO/tarjim-mark.svg"    -o "$IS/icon_32x32@2x.png"
rsvg-convert -w 128  -h 128  "$LOGO/tarjim-mark.svg"    -o "$IS/icon_128x128.png"
rsvg-convert -w 256  -h 256  "$LOGO/tarjim-mark.svg"    -o "$IS/icon_128x128@2x.png"
rsvg-convert -w 256  -h 256  "$LOGO/tarjim-mark.svg"    -o "$IS/icon_256x256.png"
rsvg-convert -w 512  -h 512  "$LOGO/tarjim-mark.svg"    -o "$IS/icon_256x256@2x.png"
rsvg-convert -w 512  -h 512  "$LOGO/tarjim-mark.svg"    -o "$IS/icon_512x512.png"
rsvg-convert -w 1024 -h 1024 "$LOGO/tarjim-mark.svg"    -o "$IS/icon_512x512@2x.png"
if command -v iconutil >/dev/null 2>&1; then iconutil -c icns "$IS" -o "$OUT/tarjim.icns"; else echo "(iconutil not found — skipping .icns)"; fi

echo "== DONE =="
ls -1 "$OUT"
