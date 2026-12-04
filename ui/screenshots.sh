#!/usr/bin/env bash
# Regenerate docs/ui-*.png: play fixed seeds headless, dump the page markup,
# wrap it in arniko's stylesheet, render with noonoo (>= 0.21, --paint-svg)
# and convert the SVG to PNG with rsvg-convert.
#
#   NOONOO  noonoo binary (default: noonoo)   FONT  a TTF with the card glyphs
#   CRUSHC  compiler (default: crushc)        CARGO_TARGET_DIR  as run-tests.sh
#
# The alert icons are emoji, which most TTFs lack, so the screenshots swap them
# for the check and cross glyphs; the page itself is unchanged.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NOONOO="${NOONOO:-noonoo}"
CRUSHC="${CRUSHC:-crushc}"
FONT="${FONT:-/usr/share/fonts/TTF/DejaVuSans.ttf}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

(cd "$ROOT" && "$CRUSHC" ui/src/main.crush -L src -o "$WORK/ui.cvm1")
export BJ_UI_CVM1="$WORK/ui.cvm1"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$ROOT/ui/headless/target}"
cd "$ROOT/ui/headless"
cargo build -q --example explore
EXPLORE="$CARGO_TARGET_DIR/debug/examples/explore"

shot() { # name seed step-number steps...
    local name=$1 seed=$2 step=$3
    shift 3
    mkdir -p "$WORK/$name"
    BJ_DUMP_DIR="$WORK/$name" "$EXPLORE" "$seed" "$@" >/dev/null
    {
        printf '<html><head><style>'
        cat "$WORK/$name/arniko.css"
        printf 'body{margin:0;background:#09090b;font-family:sans-serif}</style></head><body><div style="padding:24px">'
        sed -e 's/✅/✓/g' -e 's/❌/✗/g' "$WORK/$name/step-$step.html"
        printf '</div></body></html>'
    } > "$WORK/$name.html"
    "$NOONOO" --paint-svg "$WORK/$name.html" --font "$FONT" > "$WORK/$name.svg"
    rsvg-convert "$WORK/$name.svg" -o "$ROOT/docs/$name.png"
}

shot ui-fresh 5 0
shot ui-mid-hand 42 2 click:deal click:hit
shot ui-win 5 2 click:deal click:stand
shot ui-bust 7 2 click:deal click:hit
