# Flow Ledger: `simonw/beep-locator` (`beep_locator/dsp.py`)

## Step 1: Upstream Rules, Frozen Oracle & Shipped Baseline

- **Upstream commit:** `449a48870969b48cd195ea157a242640a0b393a9` (`upstream/main`)
- **Clean topic branch commit (`opt/dsp-rfft-envelope-cache`):** `9851fab27a80a9210fe0c67be71efe3973121bce`
  - Touches ONLY `beep_locator/dsp.py` (+98/-17 lines) and `tests/test_dsp.py` (+168 lines). Zero `rattle_opt/` files, `beep_locator/static/runtime.js` untouched, `.github/workflows/` untouched.
- **License:** `Apache-2.0` (root `LICENSE` + `pyproject.toml`). Permissive; zero copyleft dependencies.
- **Host environment:** x86-64 Linux, AMD Ryzen 9 7900X3D 12-Core Processor (AVX2, AVX-512), CPython `3.13.18` (Clang 23.1.3), NumPy `2.5.4` (pocketfft + scipy-openblas64 0.3.34, `X86_V3`/`X86_V4`/`AVX512_ICL`), `pytest 9.2.0`, Bazel `8.4.2`.
- **Unmodified upstream test suite:** `uv run pytest tests` -> **26 passed, 0 failed** (`tests/test_dsp.py`: 20 passed; `tests/test_server.py`: 6 passed).
- **Jev proof-match check:**
  - Scouting identified `correlate_valid` (`cov = 1.75`, `dsp_core_exact`) and `analytic_envelope` (`cov = 1.68`, `dsp_core_exact`).
  - Direct run of `jev_proof_match.py match beep_locator/dsp.py` emitted a parser diagnostic on `$RATTLE_DSP/proofs/dsp_core/src/lib.rt` (`failed to locate body for pub fn load_f64x4`); inspected `$RATTLE_DSP/proofs/dsp_core/` directly per workflow rules and reused `add64`, `mul64`, `neg64`, `conj_cmul64`, `conj_cmul_f64x4`, `sqrt64_total`, `load_f64x4`, `store_f64x4`, `Lanes`, `Complex`, `Lemmas.Canon`, and `Lemmas.SimdLanes64`.
- **Frozen golden oracle (unmodified upstream at `449a4887`, deterministic `rng = default_rng(20261227)`):**
  - `analytic_envelope` SHA-256 digests (`float64` bytes):
    - `n=0`: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
    - `n=1`: `7fae54fbf007f86050796865aad3f51f03185395eeeab38c6101ce904c4047f7`
    - `n=2`: `11628f4670215eb225766ea5b6dae0fec414b372ef0d2e716840851abf292bc3`
    - `n=3`: `d05be05fe7a379855d13d8e6a5203a00ac9a2852cc09f2747b07d01eaf80769d`
    - `n=4`: `6f3a50fba67aadf396274f317cae159e9500484f1c2dd570de8b2f64c49104c1`
    - `n=17`: `8b86aef49eaef831280edbeb5e74ad98cee3eeb4220fddae9cb962f1c5ec490f`
    - `n=44100`: `7e0dbc1b798e4d5f4c3e269949e818f4b044620ddee96254118c3258dacbc374`
    - `n=48000`: `03bb78bd6001a40c011dbeaf6a9704c1497aaeee8a4e4f1973399b96d00a4ad0`
    - `n=92161`: `145b848c9b0771f7faab79bcc531619b352f5bb89ee724be3ccc99b5a1d4468c`
    - `n=96000`: `689312ee78fd252b643fbe15a7fe32013a4c64bd2e5f048af615f62d34e15303`
  - `correlate_valid` (2s @ 48 kHz + chirp): `d9e0d4103e3b5a743c89125e4f5d7deffb02ac718489b7cc9a858c74ab81d667`
  - Full 5-device calibration (`seed=3`):
    - Distances SHA-256: `40857f1c54d8d99133862fe3906b5209bba699c481f7df9d4e0e12460feef167`
    - Arrivals SHA-256: `c493254d2b2bed400675d0acdcc6b94ab8a12a11d1353a8785fced1d13eb1136`
    - Worst distance error vs ground truth: `0.017987 m`

## Step 2 & Step 3: Portable Rattle Proofs & Direct Python FFI (`rattle_opt/`)

- **Trust tier:** Tier 2 on `//base:beep_locator_base`, `//opt:beep_locator_opt`, `//:beep_locator_bridge` (`#![targets("x86_64-linux")]`, `#![total]`, `proved = True`, **0 axioms**, **0 `unsafe`**), compiled via `rattle_join(o3 = True, whole_program = True)` to `libbeep_locator_rattle.so`.
- **Proved crates & verdicts:**
  - `//base:beep_locator_base_test`: **PASSED** (0 axioms, 0 `unsafe`): `hilbert_full_scale_base`, `hilbert_rfft_mask_base`, `corr_conj_mul_base` (calls `dsp_core::conj_cmul64`), `bandpass_mask_base`, `complex_envelope_base` (calls `dsp_core::sqrt64_total`).
  - `//opt:beep_locator_opt_test`: **PASSED** (0 axioms, 0 `unsafe`):
    - `bl_hilbert_neg_i_re_q`, `bl_hilbert_neg_i_im_q`: algebraic `-i` rotation identity over `ℚ` (`cmul_q(ar, ai, 0, -1) == (ai, -ar)`).
    - `hilbert_neg_i_bin` & `hilbert_rfft_mask_opt`: 4-lane AVX2 `f64x4` one-sided `-i` Hilbert mask, proved `0 ULP` equivalent to `hilbert_rfft_mask_base`.
    - `corr_conj_mul_opt`: 4-lane AVX2 `f64x4` via `dsp_core::conj_cmul_f64x4`, proved `0 ULP` equivalent to `corr_conj_mul_base`.
    - `corr_fused_hilbert_opt`: single-pass fused conjugate multiply + `-i` Hilbert mask, proved `0 ULP` equivalent to sequential `corr_conj_mul_base` + `hilbert_rfft_mask_base`.
    - `bandpass_hilbert_mask_opt`: single-pass fused real bandpass mask + `-i` Hilbert mask, proved `0 ULP` equivalent to sequential `bandpass_mask_base` + `hilbert_rfft_mask_base`.
    - `complex_envelope_opt`: 4-lane AVX2 `f64x4` `sqrt(re^2 + im^2)`, proved `0 ULP` equivalent to `complex_envelope_base`.
  - `//:beep_locator_bridge` & `//:libbeep_locator_rattle.so`: **BUILT** (10 exported `bl_*` C ABI symbols).
- **Zero-axiom audit:** **PASS** (0 matches for `proved = False`, `axioms =`, `unproved`, `admit`, `sorry`).
- **Duplicate scan (`dup_scan.py --min 2 --extra rattle_opt`):** **PASS — 0 duplicates** of `dsp_core` or any sibling library.
- **Disassembly audit (`objdump -d bazel-bin/libbeep_locator_rattle.so`):**
  - Exported kernel functions (`bl_*`, all 10 symbols): **`0` `ud2`**, **`0` calls to `_panic`**, **`0` calls to `_overflow`**. (The shared object contains 2 `ud2` bytes total solely in Rattle's shared-library runtime stubs `<_overflow>` and `<_panic>`.)
  - Confirmed AVX2 binary64 SIMD codegen: `86 vmulpd`, `15 vaddpd`, `13 vsubpd`, `12 vsqrtpd`.
- **Rattle planted-bug checks:**
  | Target | Mutation | Outcome |
  |---|---|---|
  | `opt/src/lib.rt` (`corr_fused_hilbert_opt`) | Dropped `-` sign (`store_f64x4(hi, i, srv)`) | **CAUGHT** (`bazel test //opt:beep_locator_opt_test` exit 1, theorem check failed) |
  | `opt/src/lib.rt` (`hilbert_rfft_mask_opt`, `corr_fused_hilbert_opt`, `bandpass_hilbert_mask_opt`) | Omitted Nyquist zeroing `hr[m - 1] = 0.0_f64` | **CAUGHT** (`bazel test //opt:beep_locator_opt_test` exit 1, 3 Nyquist postcondition goals rejected) |
- **Direct Python `ctypes` FFI parity (`rattle_opt/bench/verify_ffi.py`):**
  - All 5 kernel families (`hilbert_rfft_mask`, `corr_conj_mul`, `corr_fused_hilbert`, `bandpass_hilbert_mask`, `complex_envelope`) across 14 even/odd/SIMD-tail lengths (`n = 1..96001`): **`0 ULP` (`0` differing bits)** across `base` vs `opt` vs NumPy.
  - End-to-end Rattle FFI vs `upstream/main` `dsp.py`: `analytic_envelope max_diff = 2.887e-15`, `bandpass_envelope max_diff = 7.772e-16`, `corr_fused_hilbert_opt max_diff = 2.274e-13`.
  - End-to-end Rattle FFI vs `opt/dsp-rfft-envelope-cache` `dsp.py`: `analytic_envelope max_diff = 8.882e-16`, `bandpass_envelope max_diff = 2.220e-16`, `corr_fused_hilbert_opt max_diff = 2.274e-13`, `fused_env max_diff = 2.274e-13`.
- **Rattle FFI microbenchmark (pinned CPU-0, `m = 65537` bins, 30 rounds, `thread_time` µs):**
  | Kernel | Median (µs) | IQR (µs) | Speedup vs Base |
  |---|---:|---:|---:|
  | `hilbert_rfft_mask_base` -> `_opt` | `27.2` -> `26.5` | `[26.9, 27.5]` -> `[26.2, 27.3]` | `1.03x` |
  | `corr_conj_mul_base` -> `_opt` | `42.1` -> `40.1` | `[42.0, 42.9]` -> `[40.1, 40.3]` | `1.05x` |
  | `corr_seq_base` -> `corr_fused_hilbert_opt` | `67.7` -> `60.4` | `[66.0, 69.7]` -> `[59.3, 61.6]` | `1.12x` |
  | `bp_seq_base` -> `bandpass_hilbert_mask_opt` | `57.8` -> `47.1` | `[56.9, 58.2]` -> `[46.9, 47.4]` | `1.23x` |
  | `complex_envelope_base` -> `_opt` | `126.1` -> `44.7` | `[125.2, 129.5]` -> `[44.6, 44.9]` | `2.82x` |

## Step 4: Native Python Backport & Multi-Target Verification (`opt/dsp-rfft-envelope-cache`)

> Note: Rattle proofs cover the x86-64 Linux kernels in `rattle_opt/` only — the Python/NumPy backport on `opt/dsp-rfft-envelope-cache` is verified by tests, planted-bug checks, FFI parity, and two-reference audits, never called formally verified.

### Optimization Triage
- **Bucket A (backported cleanly to pure NumPy in `beep_locator/dsp.py`):**
  1. `analytic_envelope(x)`: even-length one-sided `rfft`/`irfft` with `-1j` interior rotation (DC & Nyquist zeroed) + SIMD-vectorized overflow/underflow-safe `_complex_abs(x, hilb)` (uses NumPy's `complex128` `abs` ufunc instead of scalar `libm hypot`, fixing a `0.93x` regression at `n=44100` observed with `np.hypot` and lifting it to `1.38x–2.99x`!); retains unmodified `fft`/`ifft` for odd `n` so odd prime lengths have `1.00x` (zero regression).
  2. `correlate_valid(x, template)`: bounded `OrderedDict` LRU cache `_TEMPLATE_RFFT_CACHE` (max 32 entries, skips `len(t) > 262144`, read-only `write=False` entries, mutation-safe key `(n, t.shape, t.tobytes())`).
  3. `_analytic_correlate_valid(seg, template)` used by `detect_chirp`: single power-of-2 `rfft` + cached template conjugate multiply + in-place `-1j` Hilbert spectrum + two `irfft`s, eliminating both the second FFT and the prime-`L` Bluestein cliff (`6.41x` on full 2s recordings!). `_sidelobe_profile` kept on `analytic_envelope(correlate_valid(x, t))` (cached once per template; avoids `5.2e-3` finite-window endpoint shift).
  4. Shared `_bandpass_spectrum` + fused `_bandpass_envelope` used by `detect_onset`: reuses `Y = X * mask` directly for both `y = irfft(Y, n)` and `hilb = irfft(Y_h, n)` on both even and odd `n` (`1.48x` even, `1.35x` odd `96001`).
- **Bucket B (Rattle-only):** Zero-check AVX2 `f64x4` machine-code proofs (`x86-model` verdicts in `rattle_opt/`).

### Native Planted-Bug Checks (`tests/test_dsp.py`, 13/13 CAUGHT)
| # | Mutation in `beep_locator/dsp.py` | Result | Failing test |
|---|---|---|---|
| 1 | Drop `t.tobytes()` from `_template_rfft_conj` key | **CAUGHT** | `test_two_way_ranging_cancels_latency_and_offsets` (and `test_correlate_valid_matches_numpy_and_cache_is_mutation_safe`) |
| 2 | Remove `T.setflags(write=False)` | **CAUGHT** | `test_correlate_valid_matches_numpy_and_cache_is_mutation_safe` |
| 3 | Disable `len(t) > _TEMPLATE_RFFT_MAX_LEN` bypass | **CAUGHT** | `test_template_rfft_cache_bounds_and_large_bypass` |
| 4 | Disable `OrderedDict` LRU eviction (`> 32`) | **CAUGHT** | `test_template_rfft_cache_bounds_and_large_bypass` |
| 5 | Replace `_complex_abs` with naive `sqrt(re^2+im^2)` | **CAUGHT** | `test_analytic_envelope_does_not_overflow_or_underflow_extremes` |
| 6 | Omit DC zeroing `X[0] = 0.0` in `analytic_envelope` | **CAUGHT** | `test_analytic_envelope_matches_full_fft_reference[2]` |
| 7 | Omit Nyquist zeroing `X[-1] = 0.0` in `analytic_envelope` | **CAUGHT** | `test_analytic_envelope_matches_full_fft_reference[2]` |
| 8 | Off-by-one slice `X[1:-2] *= -1j` in `analytic_envelope` | **CAUGHT** | `test_analytic_envelope_matches_full_fft_reference[4]` |
| 9 | Omit DC zeroing `S[0] = 0.0` in `_analytic_correlate_valid` | **CAUGHT** | `test_detect_chirp_prime_and_windowed_lengths` |
| 10 | Omit Nyquist zeroing `S[-1] = 0.0` in `_analytic_correlate_valid` | **CAUGHT** | `test_detect_chirp_prime_and_windowed_lengths` |
| 11 | Omit DC zeroing `Y[0] = 0.0` in `_bandpass_envelope` | **CAUGHT** | `test_detect_onset_matches_bandpass_envelope_baseline[0]` |
| 12 | Omit Nyquist zeroing `Y[-1] = 0.0` in `_bandpass_envelope` | **CAUGHT** | `test_detect_onset_matches_bandpass_envelope_baseline[0]` |
| 13 | Off-by-one odd slice `Y[1:-1] *= -1j` in `_bandpass_envelope` | **CAUGHT** | `test_detect_onset_matches_bandpass_envelope_baseline[1]` |

### Two-Reference Compatibility & Independent Accuracy Audit
| Function / Workload | Compatibility vs `upstream/main` (`449a4887`) | Independent Accuracy Reference |
|---|---|---|
| `analytic_envelope` (`n=0..240000`) | Even `max_diff = 3.553e-15`; odd `max_diff = 0.000e+00` (0 bits) | Exact cosine `A=2.75` (`N=48000`): upstream `2.792e-12`, opt `2.794e-12` |
| `correlate_valid` (`4096 x 513`) | `0` differing bits (`max_diff = 0.000e+00`) | Direct `np.correlate(..., mode="valid")`: upstream `3.109e-14`, opt `3.109e-14` |
| `detect_chirp` full 2s (`L=92161`) | `idx_diff = 2.387e-08` frames | True offset `24000`: upstream `1.744e-03`, opt `1.744e-03` frames |
| `detect_chirp` 1s win (`L=48000`) | `idx_diff = 1.243e-07` frames | True offset `24000`: upstream `1.744e-03`, opt `1.744e-03` frames |
| `detect_onset` tonal & broadband | Tonal `idx_diff = 0.0`, `peak_diff = 5.551e-17`; broadband `idx_diff = 0.0`, `peak_diff = 0.0` | Matches synthetic burst onset identically |
| `analyse_calibration` (10 seeds, 100 pairs) | `max_arr_diff = 3.178e-07` frames, `max_dist_diff = 1.078e-09 m` | Ground-truth room distances: upstream worst `0.040747 m`, opt worst `0.040747 m` (`51` closer, `49` farther) |

### Pinned CPU-0 Multi-Arm Benchmarks
Machine: AMD Ryzen 9 7900X3D (x86-64 Linux), `taskset -c 0`, CPython `3.13.18`, NumPy `2.5.4` (default pocketfft), interleaved `time.thread_time()`, 25 rounds after 3 warmups (`./rattle_opt/scripts/check.sh`):

| Workload | `upstream/main` median [IQR] (ms) | `opt/dsp-rfft-envelope-cache` median [IQR] (ms) | Speedup |
|---|---:|---:|---:|
| `analytic_envelope(n=44100)` | `0.799` `[0.797, 0.803]` | `0.577` `[0.575, 0.583]` | **`1.38x`** |
| `analytic_envelope(n=48000)` | `0.856` `[0.846, 0.864]` | `0.506` `[0.498, 0.511]` | **`1.69x`** |
| `analytic_envelope(n=96000)` | `1.748` `[1.734, 1.765]` | `1.036` `[1.023, 1.041]` | **`1.69x`** |
| `analytic_envelope(n=240000)` | `8.723` `[8.697, 8.760]` | `2.919` `[2.903, 2.939]` | **`2.99x`** |
| `analytic_envelope(n=92161)` (odd prime) | `9.956` `[9.937, 9.969]` | `9.965` `[9.912, 9.979]` | **`1.00x`** |
| `correlate_valid` (5x repeated 1s) | `4.405` `[4.387, 4.419]` | `3.026` `[3.020, 3.043]` | **`1.46x`** |
| `correlate_valid` (5x cache-miss 1s) | `4.416` `[4.403, 4.430]` | `4.446` `[4.427, 4.454]` | **`0.99x`** |
| `detect_chirp` (1s window, 48 kHz) | `1.968` `[1.963, 1.974]` | `1.226` `[1.222, 1.234]` | **`1.61x`** |
| `detect_chirp` (full 2s, prime `L=92161`) | `17.101` `[17.066, 17.129]` | `2.670` `[2.665, 2.696]` | **`6.41x`** |
| `detect_onset` (2s tonal, 48 kHz) | `5.726` `[5.719, 5.756]` | `3.868` `[3.858, 3.882]` | **`1.48x`** |
| `detect_onset` (2s+1 odd `96001`) | `34.474` `[34.318, 34.589]` | `25.616` `[25.533, 25.727]` | **`1.35x`** |
| **`analyse_calibration` (5-dev e2e)** | **`50.545` `[50.431, 50.633]`** | **`33.864` `[33.799, 33.962]`** | **`1.49x`** |

### Complete Cost & Coverage
- **Code footprint:** `beep_locator/dsp.py` `+98/-17` lines (`+81` net lines), `tests/test_dsp.py` `+168` lines (21 new tests; 47 total tests passing in `1.78s`). Zero new runtime dependencies.
- **Memory cost:** `analytic_envelope` peak temporary memory cut >50% on even lengths; `_TEMPLATE_RFFT_CACHE` capped at `<= 32` entries and skips `len(t) > 262144` (`~2–4 MiB` active in calibration).
- **Platform coverage:** Linux x86-64 (CPython 3.13.18 / NumPy 2.5.4) **run**; macOS / Windows pure-NumPy targets **not tested** on hardware.
- **End-to-end check gate:** `./rattle_opt/scripts/check.sh` exited `0` (all 6 stages PASS).
