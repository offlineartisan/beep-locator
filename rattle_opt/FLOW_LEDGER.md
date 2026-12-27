# Flow Ledger: `simonw/beep-locator` (`beep_locator/dsp.py`)

## Step 1: Upstream Rules, Frozen Oracle & Shipped Baseline

- **Upstream commit:** `449a48870969b48cd195ea157a242640a0b393a9` (`upstream/main`)
- **License:** `Apache-2.0` (root `LICENSE` + `pyproject.toml`). Permissive; zero copyleft dependencies.
- **Hard repo constraint:** `beep_locator/static/runtime.js` strictly untouched (per `CLAUDE.md`).
- **Host environment:** x86-64 Linux, AMD Ryzen 9 7900X3D 12-Core Processor (AVX2, AVX-512), CPython `3.13.18` (Clang 23.1.3), NumPy `2.5.4` (pocketfft + scipy-openblas64 0.3.34, `X86_V3`/`X86_V4`/`AVX512_ICL`), `pytest 9.2.0`.
- **Unmodified upstream test suite:** `uv run pytest` -> **26 passed, 0 failed** (`tests/test_dsp.py`: 20 passed; `tests/test_server.py`: 6 passed).
- **Jev proof-match check:**
  - Prior Jev scouting identified `correlate_valid` (`cov = 1.75`, `dsp_core_exact`) and `analytic_envelope` (`cov = 1.68`, `dsp_core_exact`).
  - Direct run of `jev_proof_match.py match beep_locator/dsp.py` returned a parser diagnostic on `$RATTLE_DSP/proofs/dsp_core/src/lib.rt` (`failed to locate body for pub fn load_f64x4`); per workflow rules, inspected `$RATTLE_DSP/proofs/dsp_core/` directly and confirmed reuse of `add64`, `sub64`, `mul64`, `neg64`, `cmul64`, `conj_cmul64`, `conj_cmul_f64x4`, `sqrt64_total`, `load_f64x4`, `store_f64x4`, and `Rattle.dsp_core.specs.Lanes` / `Complex` / `Lemmas.Canon` / `Lemmas.SimdLanes64`.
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
  - `correlate_valid` (2s recording @ 48 kHz + chirp): `d9e0d4103e3b5a743c89125e4f5d7deffb02ac718489b7cc9a858c74ab81d667`
    - Independent reference (`np.correlate(..., mode="valid")` on `4096` x `513`): `max_diff = 3.331e-16`.
  - `detect_chirp` (2s recording, chirp injected at `24000`):
    - Full recording: `index=23999.99949619712`, `peak=1409.618491338245`, `snr=3168.317667593964`
    - 1s window (`10000..58000`): `index=23999.999496776705`, `peak=1409.6184913465133`, `snr=3182.1344557661027`
  - `detect_onset` (2s recording @ 48 kHz, 3150 Hz beep injected at `36000`):
    - Tonal (`f_center=3150, bw=1500, above_floor_db=10`): `index=35977.77649227556`, `peak=0.401598455733822`, `snr_db=58.77423409062598`
    - Broadband (`f_center=None`): `index=36048.42925199281`, `peak=0.4017164865710439`, `snr_db=49.031595376066754`
  - Full 5-device calibration (`seed=3`):
    - Distances SHA-256: `40857f1c54d8d99133862fe3906b5209bba699c481f7df9d4e0e12460feef167`
    - Arrivals SHA-256: `c493254d2b2bed400675d0acdcc6b94ab8a12a11d1353a8785fced1d13eb1136`
    - Worst distance error vs ground truth: `0.017987 m`
- **Design probe findings (interleaved `time.thread_time()` on CPU 0):**
  - `analytic_envelope`: keeping `if n % 2 == 0:` on the `rfft`/`irfft` + `np.hypot(x, hilb)` fast path delivers `1.77x–1.99x` speedup on even lengths (`44100`, `48000`, `96000`, `240000`) with `max_diff <= 3.55e-15`, overflow safety on `1e200`, ~50% peak memory, and `1.00x` (zero regression) on odd prime lengths (`26881`, `44101`, `92161`, `96001`) where pocketfft `rfft` was `0.79x–0.96x`.
  - `_sidelobe_profile`: kept on `analytic_envelope(correlate_valid(x, t))` (cached once per template; `L=241` has non-zero boundary tails where zero-padded Hilbert shifts the normalized profile by `5.2e-3`). Keeping it unchanged guarantees `0.0` change to `_sidelobe_profile`.
  - `_analytic_correlate_valid` in `detect_chirp`: across 20 calibration seeds (`0..19`), `max_arr_diff = 3.178e-7` frames, `max_dist_diff = 1.078e-9` m, and identical worst true-distance error (`0.04537 m` vs `0.04537 m`), while completely eliminating the prime-`L` Bluestein cliff.

## Step 2 & Step 3: Portable Rattle Proofs (`//base`, `//opt`, `//:beep_locator_bridge`)

- Pending.

## Step 4: Native Python Backport & Multi-Target Verification (`opt/dsp-rfft-envelope-cache`)

- Pending.
