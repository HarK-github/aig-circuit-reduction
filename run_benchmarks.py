"""
run_benchmarks.py -- End-to-end CLI benchmark runner, hold-out evaluator, and I1-I4 ablation suite.

Generates:
  * results.csv                 (D2: per-circuit method comparison, ABC baseline, CEC status)
  * results/per_seed.csv        (raw per-seed search results across all methods)
  * results/transfer.csv        (hold-out generalization of best training sequences)
  * results/ablation_i1.csv     (I1: zero-gain rewrite moves on/off)
  * results/ablation_i2.csv     (I2: counterexample reuse in SAT sweeping on/off)
  * results/ablation_i3.csv     (I3: searched pass order vs fixed script)
  * results/ablation_i4.csv     (I4: multi-objective area vs depth Pareto sweep)
  * results/traces/*.csv        (per-evaluation convergence traces for plotting)

Usage:
    python run_benchmarks.py
    python run_benchmarks.py --budget 30 --seeds 0,1,2,3,4 --workers 8
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from abc_baseline import run_resyn2
from src.core.equivalence import verify
from src.passes import get_pass
from src.passes.rewrite import rewrite
from src.passes.sweep import sweep
from src.search.baselines import FIXED_SCRIPT_PATTERN
from src.search.cost import CostWeights
from src.search.encoding import DEFAULT_ALPHABET
from src.search.evaluate import Evaluator
from src.search.run import (
    PARETO_BETAS,
    load_benchmark,
    run_search,
    write_csv,
    write_trace,
)

TRAIN_CIRCUITS = ("ctrl", "int2float", "priority", "dec", "router")
HOLDOUT_CIRCUITS = ("cavlc", "adder", "i2c", "max", "bar")
FAST_HOLDOUT_CIRCUITS = ("cavlc", "adder", "i2c", "max")
SEARCH_METHODS = ("fixed", "random", "hc", "sa")

RESULTS_FIELDS = [
    "split",
    "circuit",
    "orig_ands",
    "orig_depth",
    "abc_ands",
    "abc_depth",
    "abc_runtime",
    "abc_status",
    "method",
    "budget",
    "n_seeds",
    "ands_best",
    "ands_mean",
    "ands_std",
    "depth_best",
    "depth_mean",
    "depth_std",
    "cost_best",
    "cost_mean",
    "cost_std",
    "and_red_pct_best",
    "and_red_pct_mean",
    "depth_red_pct_best",
    "depth_red_pct_mean",
    "runtime_mean",
    "sat_calls_mean",
    "sat_calls_total",
    "cec_status",
    "best_sequence",
]

PER_SEED_FIELDS = [
    "split",
    "circuit",
    "method",
    "seed",
    "orig_ands",
    "orig_depth",
    "ands",
    "depth",
    "cost",
    "and_red_pct",
    "depth_red_pct",
    "runtime_total",
    "sat_calls_total",
    "evals_used",
    "cec_status",
    "best_sequence",
]

TRANSFER_FIELDS = [
    "circuit",
    "orig_ands",
    "orig_depth",
    "abc_ands",
    "abc_depth",
    "method",
    "source_circuit",
    "ands",
    "depth",
    "cost",
    "and_red_pct",
    "depth_red_pct",
    "runtime",
    "sat_calls",
    "cec_status",
    "sequence",
]

I1_FIELDS = [
    "circuit",
    "mode",
    "orig_ands",
    "orig_depth",
    "single_zero_gain_off_ands",
    "single_zero_gain_on_ands",
    "iter_zero_gain_off_ands",
    "iter_zero_gain_on_ands",
    "search_hc_no_zg_ands_mean",
    "search_hc_with_zg_ands_mean",
    "search_sa_no_zg_ands_mean",
    "search_sa_with_zg_ands_mean",
    "cec_status",
]

I2_FIELDS = [
    "circuit",
    "orig_ands",
    "orig_depth",
    "ands_reuse_off",
    "ands_reuse_on",
    "merges_off",
    "merges_on",
    "sat_calls_reuse_off",
    "sat_calls_reuse_on",
    "sat_call_reduction_x",
    "cex_hits",
    "runtime_reuse_off",
    "runtime_reuse_on",
    "cec_status",
]

I3_FIELDS = [
    "circuit",
    "orig_ands",
    "orig_depth",
    "method",
    "ands_best",
    "ands_mean",
    "depth_best",
    "depth_mean",
    "cost_best",
    "cost_mean",
    "and_red_pct_mean",
    "depth_red_pct_mean",
    "cec_status",
]

I4_FIELDS = [
    "circuit",
    "method",
    "alpha",
    "beta",
    "orig_ands",
    "orig_depth",
    "ands_best",
    "ands_mean",
    "depth_best",
    "depth_mean",
    "cost_mean",
    "and_red_pct_mean",
    "depth_red_pct_mean",
    "cec_status",
]


def _pct_red(before, after):
    return 100.0 * (before - after) / max(1, before)


def _mean(vals):
    return statistics.mean(vals)


def _std(vals):
    return statistics.stdev(vals) if len(vals) > 1 else 0.0


def _verify_best_aig(orig, evaluator):
    if evaluator.best is None or evaluator.best_aig is None:
        return False
    return bool(verify(orig, evaluator.best_aig))


def _map_tasks(fn, tasks, workers):
    if workers <= 1 or len(tasks) <= 1:
        return [fn(t) for t in tasks]
    with ProcessPoolExecutor(max_workers=min(workers, len(tasks))) as pool:
        return list(pool.map(fn, tasks))


def _worker_search_task(task):
    (
        bench_root,
        cname,
        method,
        seed,
        budget,
        alpha,
        beta,
        gamma,
        alphabet,
        trace_dir,
        patience,
        t0,
        cooling,
        t_min,
    ) = task
    orig = load_benchmark(bench_root, cname)
    weights = CostWeights(alpha=alpha, beta=beta, gamma=gamma)
    ev = run_search(
        orig,
        method,
        budget,
        seed,
        weights=weights,
        alphabet=alphabet,
        patience=patience,
        t0=t0,
        cooling=cooling,
        t_min=t_min,
    )
    cec_ok = _verify_best_aig(orig, ev)
    if not cec_ok:
        raise RuntimeError(f"CEC failed on {cname} method={method} seed={seed}")
    if trace_dir:
        write_trace(
            os.path.join(trace_dir, f"{cname}_{method}_seed{seed}.csv"),
            ev,
            method,
            seed,
            cname,
        )
    best = ev.best
    return {
        "circuit": cname,
        "method": method,
        "seed": seed,
        "orig_ands": orig.num_ands(),
        "orig_depth": orig.depth(),
        "ands": best.ands,
        "depth": best.depth,
        "cost": best.cost,
        "runtime_total": sum(r.runtime for r in ev.trace),
        "sat_calls_total": sum(r.sat_calls for r in ev.trace),
        "evals_used": ev.n_evals,
        "cec_ok": cec_ok,
        "sequence": best.sequence,
    }


def _worker_i1_task(task):
    bench_root, cname, budget, seeds, alpha, beta, gamma, patience, t0, cooling, t_min = task
    orig = load_benchmark(bench_root, cname)
    orig_ands, orig_depth = orig.num_ands(), orig.depth()
    weights = CostWeights(alpha=alpha, beta=beta, gamma=gamma)
    no_zg_alphabet = ("balance", "rewrite", "sweep")
    with_zg_alphabet = ("balance", "rewrite", "rewrite_zero_gain", "sweep")

    g_off, _ = rewrite(orig, allow_zero_gain=False)
    g_on, _ = rewrite(orig, allow_zero_gain=True)
    cec_ok = verify(orig, g_off) and verify(orig, g_on)

    def _iter_run(allow_zg):
        cur = orig
        for _ in range(3):
            cur, _ = get_pass("balance")(cur)
            cur, _ = rewrite(cur, allow_zero_gain=allow_zg)
            cur, _ = get_pass("sweep")(cur)
        return cur

    it_off = _iter_run(False)
    it_on = _iter_run(True)
    cec_ok = cec_ok and verify(orig, it_off) and verify(orig, it_on)

    hc_off, hc_on, sa_off, sa_on = [], [], [], []
    kw = dict(patience=patience, t0=t0, cooling=cooling, t_min=t_min)
    for seed in seeds:
        ev_hc_off = run_search(orig, "hc", budget, seed, weights, alphabet=no_zg_alphabet, **kw)
        ev_hc_on = run_search(orig, "hc", budget, seed, weights, alphabet=with_zg_alphabet, **kw)
        ev_sa_off = run_search(orig, "sa", budget, seed, weights, alphabet=no_zg_alphabet, **kw)
        ev_sa_on = run_search(orig, "sa", budget, seed, weights, alphabet=with_zg_alphabet, **kw)
        for ev in (ev_hc_off, ev_hc_on, ev_sa_off, ev_sa_on):
            if not _verify_best_aig(orig, ev):
                cec_ok = False
        hc_off.append(ev_hc_off.best.ands)
        hc_on.append(ev_hc_on.best.ands)
        sa_off.append(ev_sa_off.best.ands)
        sa_on.append(ev_sa_on.best.ands)

    if not cec_ok:
        raise RuntimeError(f"I1 CEC failed on {cname}")

    return {
        "circuit": cname,
        "mode": "all",
        "orig_ands": orig_ands,
        "orig_depth": orig_depth,
        "single_zero_gain_off_ands": g_off.num_ands(),
        "single_zero_gain_on_ands": g_on.num_ands(),
        "iter_zero_gain_off_ands": it_off.num_ands(),
        "iter_zero_gain_on_ands": it_on.num_ands(),
        "search_hc_no_zg_ands_mean": f"{_mean(hc_off):.2f}",
        "search_hc_with_zg_ands_mean": f"{_mean(hc_on):.2f}",
        "search_sa_no_zg_ands_mean": f"{_mean(sa_off):.2f}",
        "search_sa_with_zg_ands_mean": f"{_mean(sa_on):.2f}",
        "cec_status": "PASS",
    }


def _worker_i2_task(task):
    bench_root, cname = task
    orig = load_benchmark(bench_root, cname)
    t0 = time.perf_counter()
    g_off, st_off = sweep(orig, reuse_cex=False, n_words=2, seed=0)
    dt_off = time.perf_counter() - t0

    t0 = time.perf_counter()
    g_on, st_on = sweep(orig, reuse_cex=True, n_words=2, seed=0)
    dt_on = time.perf_counter() - t0

    if not (verify(orig, g_off) and verify(orig, g_on)):
        raise RuntimeError(f"I2 CEC failed on {cname}")

    sc_off = st_off["sat_calls"]
    sc_on = st_on["sat_calls"]
    ratio = (sc_off / sc_on) if sc_on > 0 else (1.0 if sc_off == 0 else float(sc_off))
    return {
        "circuit": cname,
        "orig_ands": orig.num_ands(),
        "orig_depth": orig.depth(),
        "ands_reuse_off": g_off.num_ands(),
        "ands_reuse_on": g_on.num_ands(),
        "merges_off": st_off["merges"],
        "merges_on": st_on["merges"],
        "sat_calls_reuse_off": sc_off,
        "sat_calls_reuse_on": sc_on,
        "sat_call_reduction_x": f"{ratio:.2f}",
        "cex_hits": st_on["cex_hits"],
        "runtime_reuse_off": f"{dt_off:.4f}",
        "runtime_reuse_on": f"{dt_on:.4f}",
        "cec_status": "PASS",
    }


def _worker_i4_task(task):
    bench_root, cname, method, beta, budget, seeds, patience, t0, cooling, t_min = task
    orig = load_benchmark(bench_root, cname)
    orig_ands, orig_depth = orig.num_ands(), orig.depth()
    weights = CostWeights(alpha=1.0, beta=beta, gamma=0.0)
    ands_vals, depth_vals, cost_vals = [], [], []
    for seed in seeds:
        ev = run_search(
            orig,
            method,
            budget,
            seed,
            weights,
            DEFAULT_ALPHABET,
            patience=patience,
            t0=t0,
            cooling=cooling,
            t_min=t_min,
        )
        if not _verify_best_aig(orig, ev):
            raise RuntimeError(f"I4 CEC failed on {cname} method={method} beta={beta}")
        ands_vals.append(ev.best.ands)
        depth_vals.append(ev.best.depth)
        cost_vals.append(ev.best.cost)
    return {
        "circuit": cname,
        "method": method,
        "alpha": weights.alpha,
        "beta": beta,
        "orig_ands": orig_ands,
        "orig_depth": orig_depth,
        "ands_best": min(ands_vals),
        "ands_mean": f"{_mean(ands_vals):.2f}",
        "depth_best": min(depth_vals),
        "depth_mean": f"{_mean(depth_vals):.2f}",
        "cost_mean": f"{_mean(cost_vals):.6f}",
        "and_red_pct_mean": f"{_pct_red(orig_ands, _mean(ands_vals)):.2f}",
        "depth_red_pct_mean": f"{_pct_red(orig_depth, _mean(depth_vals)):.2f}",
        "cec_status": "PASS",
    }


def run_search_suite(
    bench_root,
    circuits,
    split_name,
    budget,
    seeds,
    weights,
    trace_dir=None,
    abc_cache=None,
    abc_bin=None,
    patience=6,
    t0=0.05,
    cooling=0.85,
    t_min=1e-4,
    workers=1,
):
    """Run Fixed, Random, HC, and SA under the identical evaluation cap."""
    abc_cache = abc_cache if abc_cache is not None else {}
    orig_meta = {}
    for cname in circuits:
        orig = load_benchmark(bench_root, cname)
        orig_meta[cname] = (orig.num_ands(), orig.depth())
        if cname not in abc_cache:
            abc_cache[cname] = run_resyn2(orig, abc_bin=abc_bin)

    tasks = []
    for cname in circuits:
        for method in SEARCH_METHODS:
            method_seeds = (seeds[0],) if method == "fixed" else tuple(seeds)
            alphabet = FIXED_SCRIPT_PATTERN if method == "fixed" else DEFAULT_ALPHABET
            for seed in method_seeds:
                tasks.append((
                    bench_root,
                    cname,
                    method,
                    seed,
                    budget,
                    weights.alpha,
                    weights.beta,
                    weights.gamma,
                    alphabet,
                    trace_dir,
                    patience,
                    t0,
                    cooling,
                    t_min,
                ))

    results = _map_tasks(_worker_search_task, tasks, workers)
    grouped = {}
    per_seed_rows = []
    for res in results:
        cname = res["circuit"]
        method = res["method"]
        orig_ands, orig_depth = res["orig_ands"], res["orig_depth"]
        grouped.setdefault((cname, method), []).append(res)
        per_seed_rows.append({
            "split": split_name,
            "circuit": cname,
            "method": method,
            "seed": res["seed"],
            "orig_ands": orig_ands,
            "orig_depth": orig_depth,
            "ands": res["ands"],
            "depth": res["depth"],
            "cost": f"{res['cost']:.6f}",
            "and_red_pct": f"{_pct_red(orig_ands, res['ands']):.2f}",
            "depth_red_pct": f"{_pct_red(orig_depth, res['depth']):.2f}",
            "runtime_total": f"{res['runtime_total']:.4f}",
            "sat_calls_total": res["sat_calls_total"],
            "evals_used": res["evals_used"],
            "cec_status": "PASS" if res["cec_ok"] else "FAIL",
            "best_sequence": " ".join(res["sequence"]),
        })

    summary_rows = []
    best_by_method = {m: [] for m in SEARCH_METHODS}
    for cname in circuits:
        orig_ands, orig_depth = orig_meta[cname]
        abc_res = abc_cache[cname]
        for method in SEARCH_METHODS:
            entries = grouped[(cname, method)]
            ands_vals = [e["ands"] for e in entries]
            depth_vals = [e["depth"] for e in entries]
            cost_vals = [e["cost"] for e in entries]
            rt_vals = [e["runtime_total"] for e in entries]
            sat_vals = [e["sat_calls_total"] for e in entries]
            best_entry = min(entries, key=lambda e: (e["cost"], e["ands"]))
            all_cec = all(e["cec_ok"] for e in entries)

            best_by_method[method].append((cname, best_entry["cost"], best_entry["sequence"]))
            summary_rows.append({
                "split": split_name,
                "circuit": cname,
                "orig_ands": orig_ands,
                "orig_depth": orig_depth,
                "abc_ands": "" if abc_res.ands is None else abc_res.ands,
                "abc_depth": "" if abc_res.depth is None else abc_res.depth,
                "abc_runtime": "" if abc_res.runtime is None else f"{abc_res.runtime:.4f}",
                "abc_status": abc_res.status,
                "method": method,
                "budget": budget,
                "n_seeds": len(entries),
                "ands_best": min(ands_vals),
                "ands_mean": f"{_mean(ands_vals):.2f}",
                "ands_std": f"{_std(ands_vals):.2f}",
                "depth_best": min(depth_vals),
                "depth_mean": f"{_mean(depth_vals):.2f}",
                "depth_std": f"{_std(depth_vals):.2f}",
                "cost_best": f"{min(cost_vals):.6f}",
                "cost_mean": f"{_mean(cost_vals):.6f}",
                "cost_std": f"{_std(cost_vals):.6f}",
                "and_red_pct_best": f"{_pct_red(orig_ands, min(ands_vals)):.2f}",
                "and_red_pct_mean": f"{_pct_red(orig_ands, _mean(ands_vals)):.2f}",
                "depth_red_pct_best": f"{_pct_red(orig_depth, min(depth_vals)):.2f}",
                "depth_red_pct_mean": f"{_pct_red(orig_depth, _mean(depth_vals)):.2f}",
                "runtime_mean": f"{_mean(rt_vals):.4f}",
                "sat_calls_mean": f"{_mean(sat_vals):.1f}",
                "sat_calls_total": sum(sat_vals),
                "cec_status": "PASS" if all_cec else "FAIL",
                "best_sequence": " ".join(best_entry["sequence"]),
            })

    return summary_rows, per_seed_rows, best_by_method


def run_holdout_transfer(
    bench_root,
    holdout_circuits,
    best_by_method,
    weights,
    abc_cache=None,
    abc_bin=None,
):
    """Apply the best per-method sequence discovered on the search split unchanged to hold-out circuits."""
    rows = []
    abc_cache = abc_cache if abc_cache is not None else {}

    chosen = {}
    for method, items in best_by_method.items():
        if method == "fixed":
            chosen[method] = ("fixed_script", FIXED_SCRIPT_PATTERN * 4)
        else:
            best_cname, _, best_seq = min(items, key=lambda pair: pair[1])
            chosen[method] = (best_cname, best_seq)

    for hname in holdout_circuits:
        orig = load_benchmark(bench_root, hname)
        orig_ands, orig_depth = orig.num_ands(), orig.depth()
        if hname not in abc_cache:
            abc_cache[hname] = run_resyn2(orig, abc_bin=abc_bin)
        abc_res = abc_cache[hname]

        for method in SEARCH_METHODS:
            src_name, seq = chosen[method]
            ev = Evaluator(orig, budget=1, weights=weights)
            rec = ev.evaluate(seq)
            cec_ok = _verify_best_aig(orig, ev)
            if not cec_ok:
                raise RuntimeError(f"Hold-out CEC failed on {hname} method={method}")
            rows.append({
                "circuit": hname,
                "orig_ands": orig_ands,
                "orig_depth": orig_depth,
                "abc_ands": "" if abc_res.ands is None else abc_res.ands,
                "abc_depth": "" if abc_res.depth is None else abc_res.depth,
                "method": method,
                "source_circuit": src_name,
                "ands": rec.ands,
                "depth": rec.depth,
                "cost": f"{rec.cost:.6f}",
                "and_red_pct": f"{_pct_red(orig_ands, rec.ands):.2f}",
                "depth_red_pct": f"{_pct_red(orig_depth, rec.depth):.2f}",
                "runtime": f"{rec.runtime:.4f}",
                "sat_calls": rec.sat_calls,
                "cec_status": "PASS" if cec_ok else "FAIL",
                "sequence": " ".join(seq),
            })
    return rows


def run_ablation_i1(bench_root, circuits, budget, seeds, weights, patience=6, t0=0.05, cooling=0.85, t_min=1e-4, workers=1):
    """I1: Zero-gain rewrite moves on vs off (standalone, iterated, and inside HC/SA search)."""
    tasks = [
        (bench_root, cname, budget, tuple(seeds), weights.alpha, weights.beta, weights.gamma, patience, t0, cooling, t_min)
        for cname in circuits
    ]
    return _map_tasks(_worker_i1_task, tasks, workers)


def run_ablation_i2(bench_root, circuits, workers=1):
    """I2: Counterexample reuse in SAT sweeping on vs off (SAT calls & runtime)."""
    tasks = [(bench_root, cname) for cname in circuits]
    return _map_tasks(_worker_i2_task, tasks, workers)


def build_ablation_i3(summary_rows):
    """I3: Extract searched pass order vs fixed script comparison from summary rows."""
    return [
        {
            "circuit": r["circuit"],
            "orig_ands": r["orig_ands"],
            "orig_depth": r["orig_depth"],
            "method": r["method"],
            "ands_best": r["ands_best"],
            "ands_mean": r["ands_mean"],
            "depth_best": r["depth_best"],
            "depth_mean": r["depth_mean"],
            "cost_best": r["cost_best"],
            "cost_mean": r["cost_mean"],
            "and_red_pct_mean": r["and_red_pct_mean"],
            "depth_red_pct_mean": r["depth_red_pct_mean"],
            "cec_status": r["cec_status"],
        }
        for r in summary_rows
    ]


def run_ablation_i4(bench_root, circuits, budget, seeds, betas=PARETO_BETAS, patience=6, t0=0.05, cooling=0.85, t_min=1e-4, workers=1):
    """I4: Multi-objective cost sweep over beta (area-only beta=0 vs area+depth beta>0)."""
    tasks = []
    for cname in circuits:
        for beta in betas:
            for method in ("hc", "sa"):
                tasks.append((bench_root, cname, method, beta, budget, tuple(seeds), patience, t0, cooling, t_min))
    return _map_tasks(_worker_i4_task, tasks, workers)


def parse_seeds(text):
    seeds = [int(s.strip()) for s in text.split(",") if s.strip()]
    if not seeds:
        raise ValueError("at least one seed is required")
    return seeds


def main(argv=None):
    default_workers = min(8, max(1, (os.cpu_count() or 2) // 2))
    ap = argparse.ArgumentParser(description="Run full AIG circuit reduction benchmarks and I1-I4 ablations")
    ap.add_argument("--bench-root", default=ROOT)
    ap.add_argument("--budget", type=int, default=30)
    ap.add_argument("--seeds", default="0,1,2,3,4")
    ap.add_argument("--alpha", type=float, default=1.0)
    ap.add_argument("--beta", type=float, default=1.0)
    ap.add_argument("--gamma", type=float, default=0.0)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--t0", type=float, default=0.05)
    ap.add_argument("--cooling", type=float, default=0.85)
    ap.add_argument("--t-min", type=float, default=1e-4, dest="t_min")
    ap.add_argument("--workers", type=int, default=default_workers)
    ap.add_argument("--abc-bin", default=None)
    ap.add_argument("--out-csv", default=os.path.join(ROOT, "results.csv"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "results"))
    ap.add_argument("--train-circuits", nargs="+", default=list(TRAIN_CIRCUITS))
    ap.add_argument("--holdout-circuits", nargs="+", default=list(HOLDOUT_CIRCUITS))
    ap.add_argument("--fast-holdout", nargs="+", default=list(FAST_HOLDOUT_CIRCUITS))
    ap.add_argument("--skip-ablations", action="store_true")
    args = ap.parse_args(argv)

    seeds = parse_seeds(args.seeds)
    weights = CostWeights(alpha=args.alpha, beta=args.beta, gamma=args.gamma)
    trace_dir = os.path.join(args.out_dir, "traces")
    os.makedirs(trace_dir, exist_ok=True)
    abc_cache = {}
    search_kw = dict(patience=args.patience, t0=args.t0, cooling=args.cooling, t_min=args.t_min)

    t_start = time.perf_counter()
    print(f"[1/6] Running train search split ({args.train_circuits}), budget={args.budget}, seeds={seeds}, workers={args.workers}")
    train_summary, train_seeds, train_best = run_search_suite(
        args.bench_root,
        args.train_circuits,
        "train",
        args.budget,
        seeds,
        weights,
        trace_dir=trace_dir,
        abc_cache=abc_cache,
        abc_bin=args.abc_bin,
        workers=args.workers,
        **search_kw,
    )

    print(f"[2/6] Running direct search on fast hold-out circuits ({args.fast_holdout})")
    hold_summary, hold_seeds, _ = run_search_suite(
        args.bench_root,
        args.fast_holdout,
        "holdout_direct",
        args.budget,
        seeds,
        weights,
        trace_dir=trace_dir,
        abc_cache=abc_cache,
        abc_bin=args.abc_bin,
        workers=args.workers,
        **search_kw,
    )

    print(f"[3/6] Evaluating hold-out sequence transfer on ({args.holdout_circuits})")
    transfer_rows = run_holdout_transfer(
        args.bench_root,
        args.holdout_circuits,
        train_best,
        weights,
        abc_cache=abc_cache,
        abc_bin=args.abc_bin,
    )

    all_summary = train_summary + hold_summary
    all_seeds = train_seeds + hold_seeds
    write_csv(args.out_csv, RESULTS_FIELDS, all_summary)
    write_csv(os.path.join(args.out_dir, "per_seed.csv"), PER_SEED_FIELDS, all_seeds)
    write_csv(os.path.join(args.out_dir, "transfer.csv"), TRANSFER_FIELDS, transfer_rows)
    print(f"      Wrote {args.out_csv} ({len(all_summary)} rows) and {args.out_dir}/transfer.csv")

    if not args.skip_ablations:
        print("[4/6] Running Ablation I1 (zero-gain rewrite moves)...")
        i1_rows = run_ablation_i1(
            args.bench_root, args.train_circuits, args.budget, seeds, weights, workers=args.workers, **search_kw
        )
        write_csv(os.path.join(args.out_dir, "ablation_i1.csv"), I1_FIELDS, i1_rows)

        print("[5/6] Running Ablation I2 (counterexample reuse in SAT sweeping)...")
        sweep_list = list(dict.fromkeys(list(args.train_circuits) + list(args.holdout_circuits)))
        i2_rows = run_ablation_i2(args.bench_root, sweep_list, workers=args.workers)
        write_csv(os.path.join(args.out_dir, "ablation_i2.csv"), I2_FIELDS, i2_rows)

        print("[6/6] Running Ablations I3 (searched vs fixed) and I4 (Pareto beta sweep)...")
        i3_rows = build_ablation_i3(all_summary)
        write_csv(os.path.join(args.out_dir, "ablation_i3.csv"), I3_FIELDS, i3_rows)

        i4_rows = run_ablation_i4(
            args.bench_root, args.train_circuits, args.budget, seeds, workers=args.workers, **search_kw
        )
        write_csv(os.path.join(args.out_dir, "ablation_i4.csv"), I4_FIELDS, i4_rows)

    dt = time.perf_counter() - t_start
    print(f"Done in {dt:.1f}s. All rows verified CEC=PASS.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
