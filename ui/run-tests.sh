#!/usr/bin/env bash
# blackjack-ui checks: compile ui/src/main.crush, then drive it through
# crush-gui's headless backend with scripted clicks and keys (ui/headless).
#
# Needs a Rust toolchain and `crushc` (crush-ast main, 0.13: crush-gui with the
# `ui.*` API). crush-gui does not resolve `import`, so the program is compiled
# to a .cvm1 with the library on the search path first.
#
#   CRUSHC          compiler to use (default: crushc on PATH)
#   CRUSH_AST_DIR   a crush-ast checkout to build crush-gui from instead of
#                   the pinned git revision in ui/headless/Cargo.toml
#   CARGO_TARGET_DIR  where cargo builds (default: ui/headless/target)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CRUSHC="${CRUSHC:-crushc}"

for tool in "$CRUSHC" cargo; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "FAIL: $tool is not on PATH (override the compiler with CRUSHC)" >&2
        exit 1
    fi
done

OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

echo "=== ui 1. compile ui/src/main.crush ==="
(cd "$ROOT" && "$CRUSHC" ui/src/main.crush -L src -o "$OUT/blackjack-ui.cvm1")

echo ""
echo "=== ui 2. headless tests (scripted clicks and keys, fixed seeds) ==="
export BJ_UI_CVM1="$OUT/blackjack-ui.cvm1"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$ROOT/ui/headless/target}"
CARGO_ARGS=()
if [ -n "${CRUSH_AST_DIR:-}" ]; then
    CARGO_ARGS+=(--config "patch.'https://github.com/nixpt/crush-ast'.crush-gui.path='$CRUSH_AST_DIR/crates/crush-gui'")
fi
(cd "$ROOT/ui/headless" && cargo test "${CARGO_ARGS[@]}")

echo ""
echo "BLACKJACK-UI CHECKS PASSED."
