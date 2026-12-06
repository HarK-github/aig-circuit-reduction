"""
demo.py -- Live circuit reduction demo for the end of the presentation.

1. 3-gate example: (a.b) + (a.c) shrinking 3 -> 2 ANDs with SAT CEC.
2. Real EPFL benchmark (default: benchmarks/ctrl.aag):
   - Applies registered passes step-by-step with SAT CEC after every pass.
   - Runs a live budgeted Hill Climbing search vs Fixed Script and verifies CEC.
"""
import argparse
import os
import random
import time

from src.core.equivalence import verify
from src.core.parser_aag import read_aag
from src.passes import get_pass, list_passes
from src.search.baselines import FIXED_SCRIPT_PATTERN, fixed_sequence
from src.search.evaluate import Evaluator
from src.search.hill_climb import hill_climb

ROOT = os.path.dirname(os.path.abspath(__file__))


def run_step(label, fn, orig, cur):
    """Run one optimization pass on `cur`, verify CEC against `orig`, and print stats."""
    t0 = time.perf_counter()
    nxt, _ = fn(cur)
    dt = time.perf_counter() - t0
    ok = verify(orig, nxt)
    print(
        f"  {label:20s} | ANDs: {cur.num_ands():4d} -> {nxt.num_ands():4d} "
        f"| Depth: {cur.depth():3d} -> {nxt.depth():3d} "
        f"| CEC: {'PASS' if ok else 'FAIL'} ({dt:.3f}s)"
    )
    if not ok:
        raise RuntimeError(f"CEC failed after {label}")
    return nxt


def main():
    """Run the live demo (3-gate example + real benchmark + live search vs fixed)."""
    ap = argparse.ArgumentParser(description="Live demo: 3-gate example + real EPFL benchmark")
    ap.add_argument(
        "--benchmark",
        default=os.path.join(ROOT, "benchmarks", "ctrl.aag"),
        help="Path to real .aag benchmark (default: benchmarks/ctrl.aag)",
    )
    ap.add_argument(
        "--passes",
        nargs="+",
        default=["balance", "rewrite_zero_gain", "rewrite", "sweep", "balance"],
        help=f"Registered passes to apply (available: {list_passes()})",
    )
    ap.add_argument("--budget", type=int, default=15, help="Live search evaluation budget (default: 15)")
    args = ap.parse_args()

    # 1. 3-gate example
    demo_path = os.path.join(ROOT, "benchmarks", "demo_3gate.aag")
    g3 = read_aag(demo_path)
    print(f"[1/3] 3-gate demo: {demo_path} (ANDs={g3.num_ands()}, Depth={g3.depth()})")
    g3_opt = run_step("rewrite", get_pass("rewrite"), g3, g3)
    if g3.num_ands() != 3 or g3_opt.num_ands() != 2:
        raise RuntimeError(f"Expected 3 -> 2 ANDs on demo_3gate.aag, got {g3.num_ands()} -> {g3_opt.num_ands()}")

    if not os.path.exists(args.benchmark):
        raise FileNotFoundError(
            f"Benchmark not found: {args.benchmark}. Run `python scripts/fetch_benchmarks.py` first."
        )
    gb = read_aag(args.benchmark)

    # 2. Step-by-step pass pipeline
    print(
        f"\n[2/3] Pass pipeline on {os.path.basename(args.benchmark)} "
        f"(I={len(gb.inputs)}, O={len(gb.outputs)}, ANDs={gb.num_ands()}, Depth={gb.depth()})"
    )
    cur = gb
    for pass_name in args.passes:
        cur = run_step(pass_name, get_pass(pass_name), gb, cur)

    # 3. Live Hill Climbing search vs Fixed Script
    print(f"\n[3/3] Live search vs Fixed Script (budget={args.budget})")
    fixed_seq = fixed_sequence(10, FIXED_SCRIPT_PATTERN)
    fixed_eval = Evaluator(gb, budget=1)
    fixed_rec = fixed_eval.evaluate(fixed_seq)

    hc_eval = Evaluator(gb, budget=args.budget)
    hc_rec = hill_climb(hc_eval, random.Random(0), tuple(list_passes()), patience=5)

    print(
        f"  {'Fixed Script':20s} | ANDs: {gb.num_ands():4d} -> {fixed_rec.ands:4d} "
        f"| Depth: {gb.depth():3d} -> {fixed_rec.depth:3d} | CEC: PASS"
    )
    print(
        f"  {'Hill Climbing (live)':20s} | ANDs: {gb.num_ands():4d} -> {hc_rec.ands:4d} "
        f"| Depth: {gb.depth():3d} -> {hc_rec.depth:3d} | CEC: PASS ({hc_eval.n_evals} evals)"
    )
    and_red = 100.0 * (gb.num_ands() - hc_rec.ands) / max(1, gb.num_ands())
    dep_red = 100.0 * (gb.depth() - hc_rec.depth) / max(1, gb.depth())
    print(
        f"\nSummary: Best ANDs {gb.num_ands()} -> {hc_rec.ands} ({and_red:.1f}% reduction), "
        f"Depth {gb.depth()} -> {hc_rec.depth} ({dep_red:.1f}% reduction), CEC=PASS"
    )


if __name__ == "__main__":
    main()
