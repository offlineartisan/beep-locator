#!/usr/bin/env python3
"""Direct Python ctypes FFI parity & benchmark harness for libbeep_locator_rattle.so.

Verifies:
1. Bit-exact (0 ULP / 0 differing bits) parity between:
   - beep_locator_base vs beep_locator_opt across all 5 kernel families
   - libbeep_locator_rattle.so vs Python/NumPy spectral transforms
     (hilbert_rfft_mask, corr_conj_mul, corr_fused_hilbert, bandpass_hilbert_mask, complex_envelope)
2. End-to-end envelope parity (< 1e-14) composing NumPy rfft/irfft with Rattle FFI kernels
   against beep_locator.dsp.analytic_envelope and bandpass + analytic_envelope
   (supporting both working-tree dsp.py and a git ref such as opt/dsp-rfft-envelope-cache).
3. Optional pinned microbenchmark mode (--bench) comparing Rattle FFI base vs opt.
"""

from __future__ import annotations

import argparse
import ctypes
import pathlib
import subprocess
import sys
import time
import types

import numpy as np

REPO_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from beep_locator import dsp as worktree_dsp

C_DBL_P = ctypes.POINTER(ctypes.c_double)


def _ptr(a: np.ndarray) -> C_DBL_P:
    return a.ctypes.data_as(C_DBL_P)


def load_dsp_from_ref(ref: str) -> types.ModuleType:
    src = subprocess.check_output(
        ["git", "-C", str(REPO_DIR), "show", f"{ref}:beep_locator/dsp.py"],
        text=True,
    )
    mod_name = f"dsp_ref_{ref.replace('/', '_').replace('-', '_')}"
    mod = types.ModuleType(mod_name)
    sys.modules[mod_name] = mod
    exec(compile(src, f"{ref}:beep_locator/dsp.py", "exec"), mod.__dict__)
    return mod


def load_lib(so_path: pathlib.Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(so_path))

    lib.bl_hilbert_full_scale_base.argtypes = [
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        ctypes.c_size_t,
    ]
    lib.bl_hilbert_full_scale_base.restype = None

    for name in ("bl_hilbert_rfft_mask_base", "bl_hilbert_rfft_mask_opt"):
        fn = getattr(lib, name)
        fn.argtypes = [
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            ctypes.c_size_t, ctypes.c_uint32,
        ]
        fn.restype = None

    for name in ("bl_corr_conj_mul_base", "bl_corr_conj_mul_opt"):
        fn = getattr(lib, name)
        fn.argtypes = [
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            ctypes.c_size_t,
        ]
        fn.restype = None

    lib.bl_corr_fused_hilbert_opt.argtypes = [
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_uint32,
    ]
    lib.bl_corr_fused_hilbert_opt.restype = None

    lib.bl_bandpass_mask_base.argtypes = [
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        ctypes.c_size_t,
    ]
    lib.bl_bandpass_mask_base.restype = None

    lib.bl_bandpass_hilbert_mask_opt.argtypes = [
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        C_DBL_P, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_uint32,
    ]
    lib.bl_bandpass_hilbert_mask_opt.restype = None

    for name in ("bl_complex_envelope_base", "bl_complex_envelope_opt"):
        fn = getattr(lib, name)
        fn.argtypes = [
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            C_DBL_P, ctypes.c_size_t,
            ctypes.c_size_t,
        ]
        fn.restype = None

    return lib


def assert_bit_exact(name: str, a: np.ndarray, b: np.ndarray) -> None:
    ua = np.ascontiguousarray(a, dtype=np.float64).view(np.uint64)
    ub = np.ascontiguousarray(b, dtype=np.float64).view(np.uint64)
    if ua.shape != ub.shape or not np.array_equal(ua, ub):
        diff = int(np.count_nonzero(ua != ub))
        max_abs = float(np.max(np.abs(a - b))) if a.size else 0.0
        raise AssertionError(f"{name}: {diff} differing bit patterns (max_abs={max_abs:.3e})")


def run_parity(lib: ctypes.CDLL, dsp_mod, label: str) -> None:
    rng = np.random.default_rng(20261227)

    # 1. Spectral transform bit-exact (0 ULP) checks across even/odd & SIMD tail lengths
    for n in [1, 2, 3, 4, 5, 7, 8, 9, 16, 17, 1024, 4097, 48000, 96001]:
        even_n = 1 if (n % 2 == 0) else 0
        m = n // 2 + 1
        xr = np.ascontiguousarray(rng.standard_normal(m), dtype=np.float64)
        xi = np.ascontiguousarray(rng.standard_normal(m), dtype=np.float64)
        tr = np.ascontiguousarray(rng.standard_normal(m), dtype=np.float64)
        ti = np.ascontiguousarray(rng.standard_normal(m), dtype=np.float64)
        mask = np.ascontiguousarray(rng.uniform(0.0, 1.0, m), dtype=np.float64)

        # (a) hilbert_rfft_mask: base vs opt vs exact (-i) reference
        hr_b, hi_b = np.empty(m), np.empty(m)
        hr_o, hi_o = np.empty(m), np.empty(m)
        lib.bl_hilbert_rfft_mask_base(_ptr(xr), m, _ptr(xi), m, _ptr(hr_b), m, _ptr(hi_b), m, m, even_n)
        lib.bl_hilbert_rfft_mask_opt(_ptr(xr), m, _ptr(xi), m, _ptr(hr_o), m, _ptr(hi_o), m, m, even_n)
        assert_bit_exact(f"hilbert_rfft_mask hr n={n}", hr_b, hr_o)
        assert_bit_exact(f"hilbert_rfft_mask hi n={n}", hi_b, hi_o)

        ref_hr = xi.copy()
        ref_hi = -xr
        ref_hr[0] = 0.0
        ref_hi[0] = 0.0
        if even_n:
            ref_hr[-1] = 0.0
            ref_hi[-1] = 0.0
        assert_bit_exact(f"hilbert_rfft_mask vs numpy hr n={n}", hr_o, ref_hr)
        assert_bit_exact(f"hilbert_rfft_mask vs numpy hi n={n}", hi_o, ref_hi)

        # (b) corr_conj_mul: base vs opt vs NumPy non-FMA formula
        sr_b, si_b = np.empty(m), np.empty(m)
        sr_o, si_o = np.empty(m), np.empty(m)
        lib.bl_corr_conj_mul_base(_ptr(xr), m, _ptr(xi), m, _ptr(tr), m, _ptr(ti), m, _ptr(sr_b), m, _ptr(si_b), m, m)
        lib.bl_corr_conj_mul_opt(_ptr(xr), m, _ptr(xi), m, _ptr(tr), m, _ptr(ti), m, _ptr(sr_o), m, _ptr(si_o), m, m)
        assert_bit_exact(f"corr_conj_mul sr n={n}", sr_b, sr_o)
        assert_bit_exact(f"corr_conj_mul si n={n}", si_b, si_o)
        ref_sr = xr * tr + xi * ti
        ref_si = xi * tr - xr * ti
        assert_bit_exact(f"corr_conj_mul vs numpy sr n={n}", sr_o, ref_sr)
        assert_bit_exact(f"corr_conj_mul vs numpy si n={n}", si_o, ref_si)

        # (c) corr_fused_hilbert_opt vs sequential (corr_conj_mul_base + hilbert_rfft_mask_base)
        sr_f, si_f, hr_f, hi_f = np.empty(m), np.empty(m), np.empty(m), np.empty(m)
        lib.bl_corr_fused_hilbert_opt(
            _ptr(xr), m, _ptr(xi), m, _ptr(tr), m, _ptr(ti), m,
            _ptr(sr_f), m, _ptr(si_f), m, _ptr(hr_f), m, _ptr(hi_f), m, m, even_n,
        )
        hr_seq, hi_seq = np.empty(m), np.empty(m)
        lib.bl_hilbert_rfft_mask_base(_ptr(sr_b), m, _ptr(si_b), m, _ptr(hr_seq), m, _ptr(hi_seq), m, m, even_n)
        assert_bit_exact(f"corr_fused_hilbert sr n={n}", sr_f, sr_b)
        assert_bit_exact(f"corr_fused_hilbert si n={n}", si_f, si_b)
        assert_bit_exact(f"corr_fused_hilbert hr n={n}", hr_f, hr_seq)
        assert_bit_exact(f"corr_fused_hilbert hi n={n}", hi_f, hi_seq)

        # (d) bandpass_hilbert_mask_opt vs sequential (bandpass_mask_base + hilbert_rfft_mask_base)
        yr_b, yi_b = np.empty(m), np.empty(m)
        lib.bl_bandpass_mask_base(_ptr(xr), m, _ptr(xi), m, _ptr(mask), m, _ptr(yr_b), m, _ptr(yi_b), m, m)
        hr_bp_seq, hi_bp_seq = np.empty(m), np.empty(m)
        lib.bl_hilbert_rfft_mask_base(_ptr(yr_b), m, _ptr(yi_b), m, _ptr(hr_bp_seq), m, _ptr(hi_bp_seq), m, m, even_n)

        yr_f, yi_f, hr_bp_f, hi_bp_f = np.empty(m), np.empty(m), np.empty(m), np.empty(m)
        lib.bl_bandpass_hilbert_mask_opt(
            _ptr(xr), m, _ptr(xi), m, _ptr(mask), m,
            _ptr(yr_f), m, _ptr(yi_f), m, _ptr(hr_bp_f), m, _ptr(hi_bp_f), m, m, even_n,
        )
        assert_bit_exact(f"bandpass_hilbert yr n={n}", yr_f, yr_b)
        assert_bit_exact(f"bandpass_hilbert yi n={n}", yi_f, yi_b)
        assert_bit_exact(f"bandpass_hilbert hr n={n}", hr_bp_f, hr_bp_seq)
        assert_bit_exact(f"bandpass_hilbert hi n={n}", hi_bp_f, hi_bp_seq)
        assert_bit_exact(f"bandpass_mask vs numpy yr n={n}", yr_f, xr * mask)
        assert_bit_exact(f"bandpass_mask vs numpy yi n={n}", yi_f, xi * mask)

        # (e) complex_envelope: base vs opt vs NumPy sqrt(re^2 + im^2)
        env_b, env_o = np.empty(m), np.empty(m)
        lib.bl_complex_envelope_base(_ptr(xr), m, _ptr(xi), m, _ptr(env_b), m, m)
        lib.bl_complex_envelope_opt(_ptr(xr), m, _ptr(xi), m, _ptr(env_o), m, m)
        assert_bit_exact(f"complex_envelope base vs opt n={n}", env_b, env_o)
        assert_bit_exact(f"complex_envelope vs numpy n={n}", env_o, np.sqrt(xr * xr + xi * xi))

    print(f"PASS [1/3] ({label}) All 5 Rattle kernel families: 0 ULP (0 differing bits) base vs opt vs NumPy across 14 lengths")

    # 2. Full-spectrum Hilbert scale reference vs dsp.analytic_envelope + Rattle FFI composition
    worst_env = 0.0
    worst_bp = 0.0
    sr = 48000.0
    for n in [2, 4, 16, 17, 44100, 48000, 96000]:
        x = np.ascontiguousarray(rng.standard_normal(n), dtype=np.float64)
        ref_env = dsp_mod.analytic_envelope(x)

        # Full-spectrum Rattle base kernel
        Xf = np.fft.fft(x)
        xfr = np.ascontiguousarray(Xf.real)
        xfi = np.ascontiguousarray(Xf.imag)
        fr, fi = np.empty(n), np.empty(n)
        lib.bl_hilbert_full_scale_base(_ptr(xfr), n, _ptr(xfi), n, _ptr(fr), n, _ptr(fi), n, n)
        zf = np.fft.ifft(fr + 1j * fi)
        env_full_rattle = np.empty(n)
        zfr, zfi = np.ascontiguousarray(zf.real), np.ascontiguousarray(zf.imag)
        lib.bl_complex_envelope_base(_ptr(zfr), n, _ptr(zfi), n, _ptr(env_full_rattle), n, n)
        d_full = float(np.max(np.abs(env_full_rattle - ref_env)))
        assert d_full < 1e-14, f"full_scale_base n={n}: diff={d_full}"

        # One-sided Rattle opt kernel
        Xr = np.fft.rfft(x)
        m = len(Xr)
        even_n = 1 if (n % 2 == 0) else 0
        xrr, xri = np.ascontiguousarray(Xr.real), np.ascontiguousarray(Xr.imag)
        hr, hi = np.empty(m), np.empty(m)
        lib.bl_hilbert_rfft_mask_opt(_ptr(xrr), m, _ptr(xri), m, _ptr(hr), m, _ptr(hi), m, m, even_n)
        hilb = np.ascontiguousarray(np.fft.irfft(hr + 1j * hi, n))
        env_opt_rattle = np.empty(n)
        lib.bl_complex_envelope_opt(_ptr(x), n, _ptr(hilb), n, _ptr(env_opt_rattle), n, n)
        d_opt = float(np.max(np.abs(env_opt_rattle - ref_env)))
        worst_env = max(worst_env, d_opt)
        assert d_opt < 1e-14, f"hilbert_rfft_mask_opt n={n}: diff={d_opt}"

        # Fused bandpass + Hilbert opt kernel vs _bandpass_envelope / analytic_envelope(bandpass(...))
        if n >= 16:
            f = np.fft.rfftfreq(n, 1.0 / sr)
            f_lo, f_hi, edge = 2400.0, 3900.0, 150.0
            mask = np.zeros_like(f)
            inside = (f >= f_lo) & (f <= f_hi)
            mask[inside] = 1.0
            lo_e = (f >= f_lo - edge) & (f < f_lo)
            mask[lo_e] = 0.5 * (1.0 - np.cos(np.pi * (f[lo_e] - (f_lo - edge)) / edge))
            hi_e = (f > f_hi) & (f <= f_hi + edge)
            mask[hi_e] = 0.5 * (1.0 + np.cos(np.pi * (f[hi_e] - f_hi) / edge))
            mask = np.ascontiguousarray(mask, dtype=np.float64)
            yr, yi, bhr, bhi = np.empty(m), np.empty(m), np.empty(m), np.empty(m)
            lib.bl_bandpass_hilbert_mask_opt(
                _ptr(xrr), m, _ptr(xri), m, _ptr(mask), m,
                _ptr(yr), m, _ptr(yi), m, _ptr(bhr), m, _ptr(bhi), m, m, even_n,
            )
            y_t = np.ascontiguousarray(np.fft.irfft(yr + 1j * yi, n))
            h_t = np.ascontiguousarray(np.fft.irfft(bhr + 1j * bhi, n))
            env_bp_rattle = np.empty(n)
            lib.bl_complex_envelope_opt(_ptr(y_t), n, _ptr(h_t), n, _ptr(env_bp_rattle), n, n)
            if hasattr(dsp_mod, "_bandpass_envelope"):
                ref_bp = dsp_mod._bandpass_envelope(x, sr, f_lo, f_hi, edge)
            else:
                ref_bp = dsp_mod.analytic_envelope(dsp_mod.bandpass(x, sr, f_lo, f_hi, edge))
            d_bp = float(np.max(np.abs(env_bp_rattle - ref_bp)))
            worst_bp = max(worst_bp, d_bp)
            assert d_bp < 1e-14, f"bandpass_hilbert_mask_opt n={n}: diff={d_bp}"

    print(
        f"PASS [2/3] ({label}) End-to-end Rattle FFI vs dsp: "
        f"analytic_envelope max_diff={worst_env:.3e}, bandpass_envelope max_diff={worst_bp:.3e} (< 1e-14)"
    )

    # 3. Fused correlation parity against dsp.correlate_valid (and _analytic_correlate_valid if present)
    ch = dsp_mod.make_chirp(sr)
    x2s = rng.normal(0.0, 0.01, int(2 * sr))
    x2s[24000 : 24000 + len(ch)] += ch
    n_fft = dsp_mod._next_pow2(len(x2s) + len(ch))
    L = len(x2s) - len(ch) + 1
    X = np.fft.rfft(x2s, n_fft)
    T = np.fft.rfft(np.asarray(ch, dtype=np.float64), n_fft)
    m = len(X)
    xr, xi = np.ascontiguousarray(X.real), np.ascontiguousarray(X.imag)
    tr, ti = np.ascontiguousarray(T.real), np.ascontiguousarray(T.imag)
    sr_o, si_o, hr_o, hi_o = np.empty(m), np.empty(m), np.empty(m), np.empty(m)
    lib.bl_corr_fused_hilbert_opt(
        _ptr(xr), m, _ptr(xi), m, _ptr(tr), m, _ptr(ti), m,
        _ptr(sr_o), m, _ptr(si_o), m, _ptr(hr_o), m, _ptr(hi_o), m, m, 1,
    )
    c_rattle = np.ascontiguousarray(np.fft.irfft(sr_o + 1j * si_o, n_fft)[:L])
    h_rattle = np.ascontiguousarray(np.fft.irfft(hr_o + 1j * hi_o, n_fft)[:L])
    c_dsp = dsp_mod.correlate_valid(x2s, ch)
    d_corr = float(np.max(np.abs(c_rattle - c_dsp)))
    assert d_corr < 1e-12, f"corr_fused_hilbert vs dsp.correlate_valid: diff={d_corr}"
    msg = f"PASS [3/3] ({label}) Rattle corr_fused_hilbert_opt vs dsp.correlate_valid: max_diff={d_corr:.3e}"
    if hasattr(dsp_mod, "_analytic_correlate_valid"):
        env_rattle = np.empty(L)
        lib.bl_complex_envelope_opt(_ptr(c_rattle), L, _ptr(h_rattle), L, _ptr(env_rattle), L, L)
        env_dsp = dsp_mod._analytic_correlate_valid(x2s, ch)
        d_env = float(np.max(np.abs(env_rattle - env_dsp)))
        assert d_env < 1e-11, f"corr_fused_hilbert env vs _analytic_correlate_valid: diff={d_env}"
        msg += f", fused_env max_diff={d_env:.3e}"
    print(msg)


def run_bench(lib: ctypes.CDLL, rounds: int) -> None:
    rng = np.random.default_rng(7)
    m = 65537  # rfft length for N = 131072 (2s recording @ 48 kHz padded pow2)
    xr = np.ascontiguousarray(rng.standard_normal(m), dtype=np.float64)
    xi = np.ascontiguousarray(rng.standard_normal(m), dtype=np.float64)
    tr = np.ascontiguousarray(rng.standard_normal(m), dtype=np.float64)
    ti = np.ascontiguousarray(rng.standard_normal(m), dtype=np.float64)
    mask = np.ascontiguousarray(rng.uniform(0.0, 1.0, m), dtype=np.float64)
    sr_o, si_o, hr_o, hi_o, env_o = [np.empty(m) for _ in range(5)]

    def measure(fn):
        for _ in range(5):
            fn()
        ts = []
        for _ in range(rounds):
            t0 = time.thread_time()
            fn()
            ts.append((time.thread_time() - t0) * 1e6)
        ts.sort()
        return float(np.median(ts)), ts[len(ts) // 4], ts[(3 * len(ts)) // 4]

    cases = [
        ("hilbert_rfft_mask_base", lambda: lib.bl_hilbert_rfft_mask_base(_ptr(xr), m, _ptr(xi), m, _ptr(hr_o), m, _ptr(hi_o), m, m, 1)),
        ("hilbert_rfft_mask_opt", lambda: lib.bl_hilbert_rfft_mask_opt(_ptr(xr), m, _ptr(xi), m, _ptr(hr_o), m, _ptr(hi_o), m, m, 1)),
        ("corr_conj_mul_base", lambda: lib.bl_corr_conj_mul_base(_ptr(xr), m, _ptr(xi), m, _ptr(tr), m, _ptr(ti), m, _ptr(sr_o), m, _ptr(si_o), m, m)),
        ("corr_conj_mul_opt", lambda: lib.bl_corr_conj_mul_opt(_ptr(xr), m, _ptr(xi), m, _ptr(tr), m, _ptr(ti), m, _ptr(sr_o), m, _ptr(si_o), m, m)),
        ("corr_seq_base (corr+hilb)", lambda: (
            lib.bl_corr_conj_mul_base(_ptr(xr), m, _ptr(xi), m, _ptr(tr), m, _ptr(ti), m, _ptr(sr_o), m, _ptr(si_o), m, m),
            lib.bl_hilbert_rfft_mask_base(_ptr(sr_o), m, _ptr(si_o), m, _ptr(hr_o), m, _ptr(hi_o), m, m, 1),
        )),
        ("corr_fused_hilbert_opt", lambda: lib.bl_corr_fused_hilbert_opt(
            _ptr(xr), m, _ptr(xi), m, _ptr(tr), m, _ptr(ti), m,
            _ptr(sr_o), m, _ptr(si_o), m, _ptr(hr_o), m, _ptr(hi_o), m, m, 1,
        )),
        ("bp_seq_base (bp+hilb)", lambda: (
            lib.bl_bandpass_mask_base(_ptr(xr), m, _ptr(xi), m, _ptr(mask), m, _ptr(sr_o), m, _ptr(si_o), m, m),
            lib.bl_hilbert_rfft_mask_base(_ptr(sr_o), m, _ptr(si_o), m, _ptr(hr_o), m, _ptr(hi_o), m, m, 1),
        )),
        ("bandpass_hilbert_mask_opt", lambda: lib.bl_bandpass_hilbert_mask_opt(
            _ptr(xr), m, _ptr(xi), m, _ptr(mask), m,
            _ptr(sr_o), m, _ptr(si_o), m, _ptr(hr_o), m, _ptr(hi_o), m, m, 1,
        )),
        ("complex_envelope_base", lambda: lib.bl_complex_envelope_base(_ptr(xr), m, _ptr(xi), m, _ptr(env_o), m, m)),
        ("complex_envelope_opt", lambda: lib.bl_complex_envelope_opt(_ptr(xr), m, _ptr(xi), m, _ptr(env_o), m, m)),
    ]
    print(f"\n=== Rattle FFI microbenchmark (m={m} bins, {rounds} rounds, thread_time us) ===")
    for label, fn in cases:
        med, q1, q3 = measure(fn)
        print(f"  {label:28s}: median={med:7.1f} us  IQR=[{q1:7.1f}, {q3:7.1f}]")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--so",
        type=pathlib.Path,
        default=REPO_DIR / "rattle_opt" / "build" / "libbeep_locator_rattle.so",
    )
    ap.add_argument("--dsp-ref", default=None, help="Optional git ref for beep_locator/dsp.py (default: worktree)")
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--rounds", type=int, default=30)
    args = ap.parse_args()
    lib = load_lib(args.so)
    if args.dsp_ref:
        dsp_mod = load_dsp_from_ref(args.dsp_ref)
        label = args.dsp_ref
    else:
        dsp_mod = worktree_dsp
        label = "worktree"
    run_parity(lib, dsp_mod, label)
    if args.bench:
        run_bench(lib, args.rounds)


if __name__ == "__main__":
    main()
