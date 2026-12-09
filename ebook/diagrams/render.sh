#!/usr/bin/env bash
# Render diagram SVGs to PNGs at 2x with headless Chrome.
# Usage: ./render.sh [file.svg ...]   (no arguments: every *.svg in this folder)
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
OUT="$DIR/../en/assets/images"
mkdir -p "$OUT"

find_chrome() {
  if [ -n "${CHROME:-}" ]; then echo "$CHROME"; return; fi
  local mac="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
  if [ -x "$mac" ]; then echo "$mac"; return; fi
  for c in google-chrome google-chrome-stable chromium chromium-browser; do
    if command -v "$c" >/dev/null 2>&1; then command -v "$c"; return; fi
  done
  echo "Chrome not found. Set CHROME to the browser binary." >&2
  exit 1
}
CHROME_BIN="$(find_chrome)"

if [ "$#" -eq 0 ]; then
  set -- "$DIR"/*.svg
fi

TMP="$(mktemp -d)"
trap '/bin/rm -rf "$TMP"' EXIT

for svg in "$@"; do
  name="$(basename "$svg" .svg)"
  # Width and height come from the viewBox: "0 0 W H".
  read -r W H < <(grep -o 'viewBox="[^"]*"' "$svg" | head -n1 | sed -E 's/viewBox="[^ ]+ [^ ]+ ([0-9.]+) ([0-9.]+)"/\1 \2/')
  if [ -z "${W:-}" ] || [ -z "${H:-}" ]; then
    echo "No viewBox in $svg" >&2
    exit 1
  fi
  html="$TMP/$name.html"
  {
    echo '<!doctype html><html><head><meta charset="utf-8">'
    echo '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=block">'
    echo '<style>html,body{margin:0;background:transparent}svg{display:block}</style>'
    echo '</head><body>'
    cat "$svg"
    echo '</body></html>'
  } > "$html"
  png="$OUT/$name.png"
  "$CHROME_BIN" --headless=new --disable-gpu --hide-scrollbars \
    --default-background-color=00000000 \
    --force-device-scale-factor=2 --virtual-time-budget=8000 \
    --window-size="$W,$H" --screenshot="$png" "file://$html" >/dev/null 2>&1
  if command -v oxipng >/dev/null 2>&1; then
    oxipng -q -o 4 --strip safe "$png"
  elif command -v pngquant >/dev/null 2>&1; then
    pngquant --force --skip-if-larger --quality 80-100 --output "$png" "$png" || true
  fi
  echo "$png"
done
