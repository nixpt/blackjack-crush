#!/usr/bin/env bash
# blackjack-crush checks:
#   1. zero-capability audit of src/blackjack.crush
#   2. the test suite, with crush-test v0.1.1 resolved by crush-pkg
#   3. one round of the app under the default step quota
#   4. the committed parity table against tools/reference.py
#   5. crush-pkg check for the library, the app and the test package
#   6. the ui/ capsule through crush-gui's headless backend (ui/run-tests.sh)
# Tools come from PATH; override with CRUSH_RUN and CRUSH_PKG.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
CRUSH_RUN="${CRUSH_RUN:-crush-run}"
CRUSH_PKG="${CRUSH_PKG:-crush-pkg}"
MAX_STEPS="${MAX_STEPS:-50000000}"

for tool in "$CRUSH_RUN" "$CRUSH_PKG"; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "FAIL: $tool is not on PATH (override with CRUSH_RUN / CRUSH_PKG)" >&2
        exit 1
    fi
done

echo "=== 1. zero-capability audit: src/blackjack.crush ==="
CAPS="$("$CRUSH_RUN" caps "$ROOT/src/blackjack.crush")"
echo "$CAPS"
if ! echo "$CAPS" | grep -q "needs no grants"; then
    echo "FAIL: the engine must require zero capabilities" >&2
    exit 1
fi

echo ""
echo "=== 2. tests (crush-pkg run, crush-test v0.1.1) ==="
(cd "$ROOT/tests" && "$CRUSH_PKG" run --max-steps "$MAX_STEPS")

echo ""
echo "=== 3. one round of the app at the default step quota ==="
"$CRUSH_RUN" run -L "$ROOT/src" "$ROOT/app/main.crush" -- --auto 1 --seed 5

echo ""
echo "=== 3b. closed stdin leaves the table instead of dealing a bankroll ==="
# io.read_line() answers null at end of input; the app must print its closing
# summary and exit instead of auto-playing until the money runs out.
EOF_OUT="$("$CRUSH_RUN" run -L "$ROOT/src" "$ROOT/app/main.crush" -- --seed 5 < /dev/null)"
EOF_LINES="$(printf '%s\n' "$EOF_OUT" | wc -l)"
echo "$EOF_OUT" | tail -2
if [ "$EOF_LINES" -gt 12 ]; then
    echo "FAIL: the app printed $EOF_LINES lines on closed stdin; it should leave at once" >&2
    exit 1
fi
if ! printf '%s\n' "$EOF_OUT" | grep -q "left the table"; then
    echo "FAIL: the app did not print a closing summary on closed stdin" >&2
    exit 1
fi

echo ""
echo "=== 4. the committed parity table is current ==="
if command -v python3 >/dev/null 2>&1; then
    python3 "$ROOT/tools/reference.py" --check
else
    echo "SKIP: python3 is not on PATH"
fi

echo ""
echo "=== 5. crush-pkg check ==="
(cd "$ROOT" && "$CRUSH_PKG" check)
(cd "$ROOT/app" && "$CRUSH_PKG" check)
(cd "$ROOT/tests" && "$CRUSH_PKG" check)
(cd "$ROOT/ui" && "$CRUSH_PKG" check)

echo ""
echo "=== 6. the ui/ capsule, headless (needs cargo; SKIP_UI=1 skips) ==="
if [ "${SKIP_UI:-0}" = "1" ]; then
    echo "SKIP: SKIP_UI=1"
else
    "$ROOT/ui/run-tests.sh"
fi

echo ""
echo "BLACKJACK-CRUSH CHECKS PASSED."
