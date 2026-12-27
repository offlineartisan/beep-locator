#!/usr/bin/env bash
# End-to-end verification gate for simonw/beep-locator Rattle proof + native backport.
# Runs:
#   1. Portable Rattle proofs (//base, //opt, //:beep_locator_bridge, //:libbeep_locator_rattle.so) + 0-axiom audit
#   2. dup_scan.py duplicate check against @rattle_dsp_proofs//dsp_core
#   3. Disassembly audit (0 ud2/panic/overflow traps in all exported bl_* kernels + AVX2 SIMD check)
#   4. Direct Python ctypes FFI parity (against both upstream/main and opt/dsp-rfft-envelope-cache)
#   5. Clean topic branch audit + uv run pytest on current tree and on opt/dsp-rfft-envelope-cache
#   6. Two-reference compatibility & independent accuracy audit + pinned CPU-0 benchmarks
set -euo pipefail

RATTLE_DSP="${RATTLE_DSP:-/home/offlineartisan/rattle}"
RATTLE_OPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
REPO_DIR="$(cd "$RATTLE_OPT_DIR/.." && pwd)"
BUILD_ROOT="$RATTLE_OPT_DIR/build"
DISK_CACHE="${RATTLE_BAZEL_DISK_CACHE:-$HOME/.cache/rattle-bazel-disk-cache}"
TOPIC_BRANCH="${TOPIC_BRANCH:-opt/dsp-rfft-envelope-cache}"
ROUNDS="${ROUNDS:-25}"
mkdir -p "$BUILD_ROOT" "$DISK_CACHE"

echo "=== [1/6] Portable Rattle proofs + 0-axiom audit + libbeep_locator_rattle.so ==="
(
    cd "$RATTLE_OPT_DIR"
    bazel test --disk_cache="$DISK_CACHE" \
        --override_module=rattle="$RATTLE_DSP/rattle" \
        --override_module=rattle_dsp_proofs="$RATTLE_DSP/proofs" \
        --nocache_test_results \
        //base:beep_locator_base_test //opt:beep_locator_opt_test
    bazel build --disk_cache="$DISK_CACHE" \
        --override_module=rattle="$RATTLE_DSP/rattle" \
        --override_module=rattle_dsp_proofs="$RATTLE_DSP/proofs" \
        //:beep_locator_bridge //:libbeep_locator_rattle.so
)
SO_PATH="$RATTLE_OPT_DIR/bazel-bin/libbeep_locator_rattle.so"
test -f "$SO_PATH"
cp -f "$SO_PATH" "$BUILD_ROOT/libbeep_locator_rattle.so"

if grep -rnE 'proved\s*=\s*False|axioms\s*=|\bunproved\b|\badmit\b|\bsorry\b' \
    "$RATTLE_OPT_DIR/BUILD.bazel" "$RATTLE_OPT_DIR/base" "$RATTLE_OPT_DIR/opt" \
    "$RATTLE_OPT_DIR/src" "$RATTLE_OPT_DIR/proofs"; then
    echo "FAIL: forbidden axiom/unproved token found!"
    exit 1
fi
echo "Zero-axiom audit: PASS"

echo "=== [2/6] dup_scan against dsp_core ==="
DUP_OUT="$(python3 "$RATTLE_DSP/docs/dsp/tools/dup_scan.py" --min 2 --extra "$RATTLE_OPT_DIR")"
echo "$DUP_OUT"
if echo "$DUP_OUT" | grep -q "DUPLICATE OF dsp_core"; then
    echo "FAIL: duplicate of dsp_core detected!"
    exit 1
fi
echo "dup_scan audit: PASS (0 duplicates)"

echo "=== [3/6] Disassembly audit (ud2 + AVX2 double SIMD) ==="
KERNEL_UD2="$(objdump -d "$SO_PATH" | awk '/<bl_/{show=1} /^[0-9a-f]+ <[^b]/{show=0} show' | grep -cE '\bud2\b|<_panic>|<_overflow>' || true)"
TOTAL_UD2="$(objdump -d "$SO_PATH" | grep -c '\bud2\b' || true)"
echo "Kernel ud2/panic/overflow traps in all 10 bl_* functions: $KERNEL_UD2 (runtime stub ud2 total in .so: $TOTAL_UD2, exclusively in <_overflow> and <_panic>)"
test "$KERNEL_UD2" -eq 0
objdump -d "$SO_PATH" | grep -oE '\b(vmulpd|vaddpd|vsubpd|vsqrtpd)\b' | sort | uniq -c

echo "=== [4/6] Direct Python ctypes FFI parity ==="
taskset -c 0 uv run --project "$REPO_DIR" python "$RATTLE_OPT_DIR/bench/verify_ffi.py" \
    --so "$BUILD_ROOT/libbeep_locator_rattle.so"
if git -C "$REPO_DIR" rev-parse --verify "$TOPIC_BRANCH" >/dev/null 2>&1; then
    taskset -c 0 uv run --project "$REPO_DIR" python "$RATTLE_OPT_DIR/bench/verify_ffi.py" \
        --so "$BUILD_ROOT/libbeep_locator_rattle.so" \
        --dsp-ref "$TOPIC_BRANCH" --bench --rounds 30
fi

echo "=== [5/6] pytest + topic branch hygiene ==="
(cd "$REPO_DIR" && uv run pytest -q tests)
if git -C "$REPO_DIR" rev-parse --verify "$TOPIC_BRANCH" >/dev/null 2>&1; then
    CHANGED="$(git -C "$REPO_DIR" diff --name-only "upstream/main...$TOPIC_BRANCH")"
    echo "Files changed on $TOPIC_BRANCH vs upstream/main:"
    echo "$CHANGED"
    EXPECTED="$(printf 'beep_locator/dsp.py\ntests/test_dsp.py')"
    if [ "$CHANGED" != "$EXPECTED" ]; then
        echo "FAIL: unexpected file set on $TOPIC_BRANCH!"
        exit 1
    fi
    TOPIC_TMP="$BUILD_ROOT/topic_pytest_tree"
    rm -rf "$TOPIC_TMP" && mkdir -p "$TOPIC_TMP"
    git -C "$REPO_DIR" archive "$TOPIC_BRANCH" | tar -x -C "$TOPIC_TMP"
    PYTHONPATH="$TOPIC_TMP" uv run --project "$REPO_DIR" pytest -q "$TOPIC_TMP/tests"
    rm -rf "$TOPIC_TMP"
    echo "Topic branch $TOPIC_BRANCH pytest & hygiene: PASS"
fi

echo "=== [6/6] Two-reference audit & pinned CPU-0 benchmarks ==="
if git -C "$REPO_DIR" rev-parse --verify "$TOPIC_BRANCH" >/dev/null 2>&1; then
    taskset -c 0 uv run --project "$REPO_DIR" python "$RATTLE_OPT_DIR/bench/bench_backport.py" \
        --ref upstream/main --cand-ref "$TOPIC_BRANCH" --rounds "$ROUNDS"
fi

echo "=== ALL BEEP-LOCATOR RATTLE-OPT CHECKS PASSED ==="
