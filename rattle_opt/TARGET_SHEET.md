# Target Sheet: `simonw/beep-locator` (`beep_locator/dsp.py`)

## 1. Repository & Upstream Policy

- **Upstream URL:** `https://github.com/simonw/beep-locator`
- **Fork URL:** `https://github.com/offlineartisan/beep-locator`
- **Default / PR base branch:** `main` (verified HEAD `449a48870969b48cd195ea157a242640a0b393a9`)
- **Root license:** `Apache-2.0` (`LICENSE`, `pyproject.toml:6`, `README.md:3`).
- **Per-file license headers:**
  - `beep_locator/dsp.py`, `beep_locator/analysis.py`, `beep_locator/procedures.py`, `tests/test_dsp.py`: no individual SPDX headers; governed by repo-root `Apache-2.0`.
  - **Copyleft boundary:** Fully permissive `Apache-2.0` across root and all target files; zero GPL/LGPL/MPL dependencies (`starlette`, `uvicorn`, `numpy`, `segno`, `click` are all permissive BSD/MIT/Apache).
- **AI policy & contribution rules:**
  - No `CONTRIBUTING.md`, no `.github/workflows/`, no `.github/PULL_REQUEST_TEMPLATE.md`.
  - `CLAUDE.md` documents repo workflow (`uv run pytest`, never touch `beep_locator/static/runtime.js` unless necessary because devices must reload and tap Start again).
  - No AI ban, no DCO/CLA requirement, no issue-first gate.
  - Local CI config: `git config --local agent.ci = local` (local `uv run pytest` is the merge gate).
- **Coding conventions (read from `beep_locator/dsp.py` and `tests/test_dsp.py`):**
  - Pure Python `>= 3.10` (`from __future__ import annotations`, PEP 604 `int | None` union annotations, dataclasses, NumPy `float64` internally for DSP math, `float32` for audio signals).
  - Module-level private bounded caches already follow the `_SIDELOBE_CACHE` pattern (`dsp.py:221-246`), with explicit size caps.
  - Zero extra runtime dependencies beyond `pyproject.toml` (`numpy>=1.26`).
- **Work in flight:**
  - 0 open PRs on `simonw/beep-locator` at HEAD `449a48870969b48cd195ea157a242640a0b393a9`; last commits touched `LICENSE`, `README.md`, `mystery.py`, `procedures.py`, `analysis.py`.

## 2. Intended Execution Environments & Build Matrix

| Target / Preset | Hot-Path Backend | Runtime / Arch | Default FP Contraction | Memory / Stack Constraints | Verification Method |
|---|---|---|---|---|---|
| Linux x86-64 Python (default, host) | CPython 3.13.18 + NumPy 2.5.4 (pocketfft + scipy-openblas64) | Clang 23.1.3 Python / GCC 14.2.1 NumPy wheel (`X86_V2` baseline, `X86_V3`/`X86_V4`/`AVX512_ICL` runtime dispatch), AMD Ryzen 9 7900X3D | IEEE-754 binary64 in NumPy ufuncs & pocketfft | Server process; avoid unbounded cache growth & unnecessary complex128 buffers | Native run (`uv run pytest` + pinned CPU-0 benchmarks) |
| macOS Apple Silicon / x86-64 Python | CPython `>=3.10` + NumPy `>=1.26` (pocketfft + Accelerate/OpenBLAS) | Apple Clang / arm64 or x86-64 | Platform NumPy binary64 | Laptop coordinator host | Not run on macOS hardware (pure portable NumPy only) |
| Windows x86-64 Python | CPython `>=3.10` + NumPy `>=1.26` (pocketfft) | MSVC NumPy wheel | Platform NumPy binary64 | Laptop coordinator host | Not run on Windows hardware (pure portable NumPy only) |
| Browser listeners (`beep_locator/modules/*.js`, `static/runtime.js`) | WebAudio JS | Browser | N/A | Out of scope (`runtime.js` strictly untouched) | Untouched |

## 3. Configuration Options

| Option | Default | Effect on output | Effect on speed / memory | Upstream tests that build/run it |
|---|---|---|---|---|
| `sr` (sample rate) | `48000.0` / `44100.0` (mixed in room sim) | Determines FFT bin grid, chirp length (`3840` or `3528`), search window length | Even lengths (`44100`, `48000`, `96000`, `134400`, `240000`) hit pocketfft composite radix; odd prime `L = len(seg)-len(t)+1` (e.g. `92161`, `139201`, `26881`) triggers Bluestein fallback | `test_dsp.py` uses both `48000.0` and `44100.0` |
| `lo`, `hi` in `detect_chirp` | `None`, `None` (or window `before=0.35, after=0.65` in `analysis.py`) | Restricts search window `[lo, hi)` | Windowed `lo..hi` gives ~1s `seg`; full recording (`lo=hi=None`) often yields prime `L` | `test_chirp_detection_exact` (full), `run_calibration` (windowed) |
| `f_center`, `bandwidth`, `smooth`, `impulsive`, `above_floor_db` in `detect_onset` | `None`, `600.0`, `0.0005`, `False`, `None` | Selects narrowband vs broadband `bandpass` mask and onset threshold rule | Always computes `bandpass` + `analytic_envelope` over full recording `x` | `test_end_to_end_beep_location` (tonal `f_center ~ 3150`) |
| `_TEMPLATE_RFFT_CACHE` (new internal cache) | Enabled (max 32 entries, skip `len(t) > 262144`, keyed on `(n, t.shape, t.tobytes())`) | Zero effect (`0.0` diff, mutation-safe) | Eliminates redundant template `rfft` on repeated chirps; capped at <= ~64 MiB worst-case (~3 MiB typical) | Tested with cache hit, cache miss, large-template bypass, and in-place mutation tests |
| `NUMPY` / `OPENBLAS_NUM_THREADS` | Default NumPy threading | None | FFT in NumPy pocketfft is single-threaded; pinned CPU-0 benchmarks isolate single-core timing | Default `uv run pytest` |

## 4. Shipped-Build Impact Truth Table

- **Target file:** `beep_locator/dsp.py`
  - `analytic_envelope` (`dsp.py:100-114`) — public API and called by `_sidelobe_profile`, `detect_chirp`, `detect_onset`.
  - `correlate_valid` (`dsp.py:117-125`) — public API and called by `_sidelobe_profile`, `detect_chirp`.
  - `bandpass` (`dsp.py:128-143`) — public API and called by `detect_onset` and `mystery.py:49`.
  - `detect_chirp` (`dsp.py:249-295`) — called directly by `beep_locator/analysis.py:46,48` (`find_chirp`), which is called in nested `O(N^2)` device loops by `analysis.analyse_calibration` (`analysis.py:94,96`), `analysis.analyse_beep` (`analysis.py:221`), and `procedures.py:121,605` (`calibrate`, `selftest`).
  - `_sidelobe_profile` (`dsp.py:224-246`) — called by `detect_chirp` (cached once per template; kept on `analytic_envelope(correlate_valid(x, t))` to preserve exact finite-window sidelobe envelope).
  - `detect_onset` (`dsp.py:321-428`) — called by `analysis.analyse_beep` (`analysis.py:230`), invoked by `procedures.py:287,423,441`.
- **Bypass check:** Zero external C/Cython/SciPy libraries bypass `beep_locator/dsp.py`; every calibration, selftest, test-beep, and live beep localization executes these Python/NumPy routines directly.

## 5. Numerical & Cross-Backend API Contract

- **Regimes:**
  - **Regime B (`0 ULP` / bit-exact):**
    - `correlate_valid`: bit-exact `0.0` diff vs unmodified upstream (exact same `rfft`/`conj`/`irfft` sequence, caching immutable `conj(rfft(t, n))`).
    - All proved Rattle spectrum kernels (`hilbert_rfft_mask_opt`, `corr_conj_mul_opt`, `corr_fused_hilbert_opt`, `bandpass_hilbert_mask_opt`): bit-exact IEEE-754 binary64 (`0 ULP`) equivalence to their `beep_locator_base` reference specs!
    - `analytic_envelope` on odd `n`: bit-exact `0.0` diff (retains unmodified `fft`/`ifft` path so prime odd lengths have zero regression).
  - **Regime C (algebraic equivalence + tight error bound):**
    - `analytic_envelope` on even `n`: algebraic identity `Im(IFFT(H * FFT(x))) = IRFFT((-i * X_interior))` with `X[0] = X[n/2] = 0`, `|z| = abs(x + 1j * hilb)` via NumPy's SIMD-vectorized overflow/underflow-safe `complex128` `abs` ufunc (`_complex_abs`, avoiding scalar `libm hypot` bottleneck); floating-point rounding difference vs full complex `fft`/`ifft` is `<= 3.6e-15` across `n = 2..240000` (and `0.0` on `n = 0, 1, 2, 4`).
    - `_bandpass_envelope` (used by `detect_onset`): exact mathematical identity reusing `Y = X * mask` for both `y = irfft(Y, n)` and `hilb = irfft(Y_h, n)`; difference vs `analytic_envelope(bandpass(x, ...))` is `<= 2e-15` for both even and odd `n`.
    - `_analytic_correlate_valid` (used by `detect_chirp`): computes `S = rfft(seg, n) * conj(rfft(t, n))` once at power-of-2 `n = _next_pow2(len(seg) + len(t))` and applies the one-sided Hilbert multiplier `-i` directly in the zero-padded power-of-2 spectrum before slicing `[:L]`. Eliminates circular wrap-around of the length-`L` Hilbert transform and avoids prime-`L` Bluestein cliffs; matches upstream `detect_chirp` arrivals within `< 1e-6` frames and pairwise distances within `< 1e-8` m across 20 simulated room calibration seeds while matching ground-truth room geometry identically (`<= 0.04537` m worst error across 20 seeds).
- **Two references:**
  1. **Compatibility reference (frozen oracle):** Unmodified upstream `beep_locator/dsp.py` at `449a48870969b48cd195ea157a242640a0b393a9` across `analytic_envelope`, `correlate_valid`, `detect_chirp`, `detect_onset`, and `analyse_calibration`.
  2. **Independent accuracy reference:** Direct time-domain `np.correlate(x, t, mode="valid")`, exact analytical envelope `|A * exp(i*(2*pi*f*t + phi))| = A` of pure cosines, exact chirp injection offset, and ground-truth simulated room distances (`true_distances(room)`) across 10+ seeds.

## 6. Memory & Stack Budget

- Python/NumPy host (no C stack-frame constraint); memory budget is dominated by temporary NumPy buffers and module caches:
  - `analytic_envelope` (even `n`): cuts peak temporary allocation by >50% (`~56n` B -> `~24n` B: replaces three live `complex128[n]` arrays `X`, `X*h`, `ifft(X*h)` plus `float64[n]` `h` with half-size `rfft` spectrum `complex128[n/2+1]` freed before `hilb` + `z`).
  - `_TEMPLATE_RFFT_CACHE`: bounded FIFO/LRU eviction at `<= 32` entries and skips caching whenever `len(t) > 262144` (worst-case spectrum size for `n = 524288` is `~4 MiB`; typical chirp `len(t) = 3840`, `n = 65536` or `131072` is `0.5–1.0 MiB` per entry, `<= 4` entries active in calibration).
  - Rattle `.so` kernels (`rattle_opt/`): zero heap allocation, flat-stack streaming loops over caller-supplied slices, `0` `ud2` traps.

## 7. Role of Rattle on Each Target

- **x86-64 Linux (`rattle_opt/`):** Proved `#![total]` (`proved = True`, 0 axioms, 0 `unsafe`) Rattle reference (`beep_locator_base`) and fused/AVX2-SIMD (`beep_locator_opt`) binary64 spectral kernels reusing `@rattle_dsp_proofs//dsp_core` (`conj_cmul64`, `conj_cmul_f64x4`, `add64`, `sub64`, `mul64`, `neg64`, `sqrt64_total`, `load_f64x4`, `store_f64x4`), compiled via `rattle_join(o3 = True, whole_program = True)` to `libbeep_locator_rattle.so` and verified via direct Python `ctypes` FFI parity.
- **All upstream Python/NumPy targets (Linux, macOS, Windows):** Clean, zero-dependency pure-NumPy backport on topic branch `opt/dsp-rfft-envelope-cache` (`beep_locator/dsp.py` + `tests/test_dsp.py` only). Rattle proofs cover the x86-64 Linux Rattle kernels in `rattle_opt/` only — never the Python backport.
