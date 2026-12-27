#!/usr/bin/env python3
"""Two-reference parity audit and pinned CPU-0 benchmark comparing unmodified
upstream/main beep_locator/dsp.py against a candidate git ref or working tree.

Run pinned:
  taskset -c 0 uv run python rattle_opt/bench/bench_backport.py --cand-ref opt/dsp-rfft-envelope-cache --rounds 25
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time
import types

import numpy as np

REPO_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from beep_locator import analysis, dsp as worktree_dsp
from beep_locator.sim import Room, SimDevice


def load_dsp_from_ref(ref: str, mod_name: str) -> types.ModuleType:
    src = subprocess.check_output(
        ["git", "-C", str(REPO_DIR), "show", f"{ref}:beep_locator/dsp.py"],
        text=True,
    )
    mod = types.ModuleType(mod_name)
    sys.modules[mod_name] = mod
    exec(compile(src, f"{ref}:beep_locator/dsp.py", "exec"), mod.__dict__)
    return mod


def make_room(seed: int = 1, n: int = 5, noise: float = 0.002, reflection_gain: float = 0.35):
    rng = np.random.default_rng(seed)
    pts = [(0.3, 0.4), (4.6, 0.6), (4.2, 3.7), (0.5, 3.3), (2.4, 2.0), (2.5, 0.2)][:n]
    devices = []
    for k, (x, y) in enumerate(pts):
        devices.append(
            SimDevice(
                x=x,
                y=y,
                sr=[48000.0, 44100.0][k % 2],
                ppm=float(rng.uniform(-40, 40)),
                t0=float(rng.uniform(-50, 50)),
                in_latency=float(rng.uniform(0.005, 0.08)),
                out_latency=float(rng.uniform(0.005, 0.12)),
                noise=noise,
            )
        )
    return Room(devices=devices, seed=seed, reflection_gain=reflection_gain)


def coarse(room, k, true_time, rng, err=0.08):
    d = room.devices[k]
    return float(d.frame_at(true_time + rng.uniform(-err, err)))


def build_calibration_inputs(cand_dsp, seed: int, start: float = 10.0, gap: float = 1.0):
    rng = np.random.default_rng(seed)
    room = make_room(seed=seed)
    ids = [f"d{i}" for i in range(len(room.devices))]
    emitters = []
    for j, dev in enumerate(room.devices):
        t_sched = start + j * gap
        play_frame = coarse(room, j, t_sched, rng, 0.0)
        room.play(j, play_frame, cand_dsp.chirp_for_slot(dev.sr, j))
        expected = {ids[i]: coarse(room, i, t_sched, rng) for i in range(len(ids))}
        expected[ids[j]] = play_frame
        emitters.append({"device_id": ids[j], "slot": j, "expected": expected})
    recs = []
    for i, dev in enumerate(room.devices):
        f0 = int(dev.frame_at(start - 0.5))
        n = int((len(room.devices) * gap + 1.5) * dev.sr)
        recs.append(analysis.Recording(ids[i], dev.sr, f0, room.record(i, f0, n)))
    P = np.array([[d.x, d.y] for d in room.devices])
    T = np.sqrt(((P[:, None] - P[None]) ** 2).sum(-1))
    return recs, emitters, T


def run_cal_with_dsp(dsp_mod, recs, emitters):
    prev = analysis.dsp
    analysis.dsp = dsp_mod
    try:
        return analysis.analyse_calibration(recs, emitters)
    finally:
        analysis.dsp = prev


def two_reference_audit(up_dsp, cand_dsp) -> None:
    print("=== Two-Reference Compatibility & Accuracy Audit ===")
    rng = np.random.default_rng(20261227)

    # 1. analytic_envelope: compatibility vs upstream + independent analytical cosine
    worst_env_even = 0.0
    worst_env_odd = 0.0
    for n in [0, 1, 2, 3, 4, 5, 16, 17, 44100, 48000, 92161, 96000, 240000]:
        x = rng.standard_normal(n)
        u = up_dsp.analytic_envelope(x)
        c = cand_dsp.analytic_envelope(x)
        d = 0.0 if n == 0 else float(np.max(np.abs(u - c)))
        if n % 2 == 0:
            worst_env_even = max(worst_env_even, d)
        else:
            worst_env_odd = max(worst_env_odd, d)
    assert worst_env_even < 1e-13 and worst_env_odd == 0.0

    N_cos = 48000
    t_cos = np.arange(N_cos, dtype=np.float64)
    A = 2.75
    x_cos = A * np.cos(2.0 * np.pi * 1000.0 * t_cos / N_cos + 0.37)
    err_cos_up = float(np.max(np.abs(up_dsp.analytic_envelope(x_cos) - A)))
    err_cos_cand = float(np.max(np.abs(cand_dsp.analytic_envelope(x_cos) - A)))
    print(f"  analytic_envelope compat: even max_diff={worst_env_even:.3e}, odd max_diff={worst_env_odd:.3e}")
    print(f"  analytic_envelope indep (A*cos): up_err={err_cos_up:.3e}, cand_err={err_cos_cand:.3e}")

    # 2. correlate_valid: bit-exact compat vs upstream + independent np.correlate
    x_s = rng.standard_normal(4096)
    t_s = rng.standard_normal(513)
    c_up = up_dsp.correlate_valid(x_s, t_s)
    c_ca = cand_dsp.correlate_valid(x_s, t_s)
    c_ind = np.correlate(x_s, t_s, mode="valid")
    diff_bits = int(np.count_nonzero(c_up.view(np.uint64) != c_ca.view(np.uint64)))
    assert diff_bits == 0
    print(f"  correlate_valid compat: diff_bits={diff_bits}, max_diff={np.max(np.abs(c_up - c_ca)):.3e}")
    print(f"  correlate_valid indep (np.correlate): up_err={np.max(np.abs(c_up - c_ind)):.3e}, cand_err={np.max(np.abs(c_ca - c_ind)):.3e}")

    # 3. detect_chirp: full 2s (prime L=92161) and 1s window
    sr = 48000.0
    ch = cand_dsp.make_chirp(sr)
    x2s = rng.normal(0.0, 0.005, int(2 * sr))
    offset = 24000
    x2s[offset : offset + len(ch)] += ch
    d_up_full = up_dsp.detect_chirp(x2s, ch, sr=sr)
    d_ca_full = cand_dsp.detect_chirp(x2s, ch, sr=sr)
    d_up_win = up_dsp.detect_chirp(x2s, ch, lo=10000, hi=58000, sr=sr)
    d_ca_win = cand_dsp.detect_chirp(x2s, ch, lo=10000, hi=58000, sr=sr)
    assert abs(d_up_full.index - d_ca_full.index) < 1e-4
    assert abs(d_up_win.index - d_ca_win.index) < 1e-4
    print(
        f"  detect_chirp full (L={len(x2s)-len(ch)+1}): compat_idx_diff={abs(d_up_full.index - d_ca_full.index):.3e} frames | "
        f"indep err vs {offset}: up={abs(d_up_full.index - offset):.3e}, cand={abs(d_ca_full.index - offset):.3e}"
    )
    print(
        f"  detect_chirp win  (L=48000): compat_idx_diff={abs(d_up_win.index - d_ca_win.index):.3e} frames | "
        f"indep err vs {offset}: up={abs(d_up_win.index - offset):.3e}, cand={abs(d_ca_win.index - offset):.3e}"
    )

    # 4. detect_onset: tonal + broadband
    beep = cand_dsp.make_beep(sr, 3150.0)
    xb = rng.normal(0.0, 0.002, int(2 * sr))
    xb[36000 : 36000 + len(beep)] += 0.5 * beep
    o_up_t = up_dsp.detect_onset(xb, sr, f_center=3150.0, bandwidth=1500.0, smooth=0.001, above_floor_db=10.0)
    o_ca_t = cand_dsp.detect_onset(xb, sr, f_center=3150.0, bandwidth=1500.0, smooth=0.001, above_floor_db=10.0)
    o_up_b = up_dsp.detect_onset(xb, sr, f_center=None)
    o_ca_b = cand_dsp.detect_onset(xb, sr, f_center=None)
    assert abs(o_up_t.index - o_ca_t.index) < 1e-10
    assert abs(o_up_b.index - o_ca_b.index) < 1e-10
    print(f"  detect_onset tonal compat: idx_diff={abs(o_up_t.index - o_ca_t.index):.3e} frames, peak_diff={abs(o_up_t.peak - o_ca_t.peak):.3e}")
    print(f"  detect_onset broad compat: idx_diff={abs(o_up_b.index - o_ca_b.index):.3e} frames, peak_diff={abs(o_up_b.peak - o_ca_b.peak):.3e}")

    # 5. End-to-end analyse_calibration across 10 seeds vs upstream AND ground truth
    max_arr_diff = 0.0
    max_dist_diff = 0.0
    worst_up_truth = 0.0
    worst_ca_truth = 0.0
    closer = 0
    farther = 0
    total_pairs = 0
    for seed in range(10):
        recs, emitters, T = build_calibration_inputs(cand_dsp, seed)
        ru = run_cal_with_dsp(up_dsp, recs, emitters)
        rc = run_cal_with_dsp(cand_dsp, recs, emitters)
        Au = np.array([[np.nan if v is None else v for v in row] for row in ru["arrivals"]])
        Ac = np.array([[np.nan if v is None else v for v in row] for row in rc["arrivals"]])
        Du = np.array([[np.nan if v is None else v for v in row] for row in ru["distances"]])
        Dc = np.array([[np.nan if v is None else v for v in row] for row in rc["distances"]])
        iu = np.triu_indices(len(recs), 1)
        max_arr_diff = max(max_arr_diff, float(np.nanmax(np.abs(Au - Ac))))
        max_dist_diff = max(max_dist_diff, float(np.nanmax(np.abs(Du - Dc))))
        eu = np.abs(Du[iu] - T[iu])
        ec = np.abs(Dc[iu] - T[iu])
        worst_up_truth = max(worst_up_truth, float(np.nanmax(eu)))
        worst_ca_truth = max(worst_ca_truth, float(np.nanmax(ec)))
        closer += int(np.sum(ec < eu))
        farther += int(np.sum(ec > eu))
        total_pairs += len(eu)
    assert max_arr_diff < 1e-4 and max_dist_diff < 1e-6
    print(
        f"  analyse_calibration (10 seeds, {total_pairs} pairs): compat max_arr_diff={max_arr_diff:.3e} frames, "
        f"max_dist_diff={max_dist_diff:.3e} m"
    )
    print(
        f"  analyse_calibration vs ground truth: up_max_err={worst_up_truth:.6f} m, "
        f"cand_max_err={worst_ca_truth:.6f} m (closer={closer}, farther={farther})"
    )


def bench_pair(name: str, fn_up, fn_ca, rounds: int, warmup: int = 3, before_each=None) -> None:
    for _ in range(warmup):
        if before_each:
            before_each()
        fn_up()
        if before_each:
            before_each()
        fn_ca()
    tu, tc = [], []
    for _ in range(rounds):
        if before_each:
            before_each()
        t0 = time.thread_time()
        fn_up()
        tu.append((time.thread_time() - t0) * 1e3)
        if before_each:
            before_each()
        t0 = time.thread_time()
        fn_ca()
        tc.append((time.thread_time() - t0) * 1e3)
    tu.sort()
    tc.sort()
    mu, mc = float(np.median(tu)), float(np.median(tc))
    qu1, qu3 = tu[len(tu) // 4], tu[(3 * len(tu)) // 4]
    qc1, qc3 = tc[len(tc) // 4], tc[(3 * len(tc)) // 4]
    print(
        f"  {name:36s} | up={mu:7.3f}ms [{qu1:6.3f},{qu3:6.3f}] | "
        f"opt={mc:7.3f}ms [{qc1:6.3f},{qc3:6.3f}] | speedup={mu / mc:5.2f}x"
    )


def run_benchmarks(up_dsp, cand_dsp, rounds: int) -> None:
    print(f"\n=== Pinned CPU-0 Benchmarks (interleaved thread_time, {rounds} rounds, median & IQR) ===")
    rng = np.random.default_rng(12345)

    for n in [44100, 48000, 96000, 240000, 92161]:
        x = rng.standard_normal(n)
        bench_pair(
            f"analytic_envelope(n={n})",
            lambda x=x: up_dsp.analytic_envelope(x),
            lambda x=x: cand_dsp.analytic_envelope(x),
            rounds,
        )

    sr = 48000.0
    ch = cand_dsp.make_chirp(sr)
    recs_5 = [rng.normal(0.0, 0.01, int(1.0 * sr)) for _ in range(5)]
    bench_pair(
        "correlate_valid (5x repeated 1s)",
        lambda: [up_dsp.correlate_valid(r, ch) for r in recs_5],
        lambda: [cand_dsp.correlate_valid(r, ch) for r in recs_5],
        rounds,
    )

    ts_unique = [rng.normal(0.0, 0.5, len(ch)) for _ in range(5)]
    bench_pair(
        "correlate_valid (5x cache-miss 1s)",
        lambda: [up_dsp.correlate_valid(recs_5[0], t) for t in ts_unique],
        lambda: [cand_dsp.correlate_valid(recs_5[0], t) for t in ts_unique],
        rounds,
        before_each=lambda: cand_dsp._TEMPLATE_RFFT_CACHE.clear(),
    )

    x2s = rng.normal(0.0, 0.01, int(2 * sr))
    x2s[24000 : 24000 + len(ch)] += ch
    bench_pair(
        "detect_chirp (1s win, 48k)",
        lambda: up_dsp.detect_chirp(x2s, ch, lo=10000, hi=58000, sr=sr),
        lambda: cand_dsp.detect_chirp(x2s, ch, lo=10000, hi=58000, sr=sr),
        rounds,
    )
    bench_pair(
        "detect_chirp (full 2s, L=92161)",
        lambda: up_dsp.detect_chirp(x2s, ch, sr=sr),
        lambda: cand_dsp.detect_chirp(x2s, ch, sr=sr),
        rounds,
    )

    beep = cand_dsp.make_beep(sr, 3150.0)
    xb = rng.normal(0.0, 0.002, int(2 * sr))
    xb[36000 : 36000 + len(beep)] += 0.5 * beep
    bench_pair(
        "detect_onset (2s tonal 48k)",
        lambda: up_dsp.detect_onset(xb, sr, f_center=3150.0, bandwidth=1500.0, smooth=0.001, above_floor_db=10.0),
        lambda: cand_dsp.detect_onset(xb, sr, f_center=3150.0, bandwidth=1500.0, smooth=0.001, above_floor_db=10.0),
        rounds,
    )

    xb_odd = rng.normal(0.0, 0.002, int(2 * sr) + 1)
    xb_odd[36000 : 36000 + len(beep)] += 0.5 * beep
    bench_pair(
        "detect_onset (2s+1 odd 96001)",
        lambda: up_dsp.detect_onset(xb_odd, sr, f_center=3150.0, bandwidth=1500.0, smooth=0.001, above_floor_db=10.0),
        lambda: cand_dsp.detect_onset(xb_odd, sr, f_center=3150.0, bandwidth=1500.0, smooth=0.001, above_floor_db=10.0),
        rounds,
    )

    recs_cal, emitters_cal, _ = build_calibration_inputs(cand_dsp, seed=3)
    bench_pair(
        "analyse_calibration (5-dev e2e)",
        lambda: run_cal_with_dsp(up_dsp, recs_cal, emitters_cal),
        lambda: run_cal_with_dsp(cand_dsp, recs_cal, emitters_cal),
        rounds,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=25)
    ap.add_argument("--ref", default="upstream/main")
    ap.add_argument("--cand-ref", default=None, help="Optional git ref for candidate dsp.py (default: worktree)")
    ap.add_argument("--audit-only", action="store_true")
    args = ap.parse_args()
    up_dsp = load_dsp_from_ref(args.ref, "upstream_dsp")
    cand_dsp = load_dsp_from_ref(args.cand_ref, "cand_dsp") if args.cand_ref else worktree_dsp
    two_reference_audit(up_dsp, cand_dsp)
    if not args.audit_only:
        run_benchmarks(up_dsp, cand_dsp, args.rounds)


if __name__ == "__main__":
    main()
