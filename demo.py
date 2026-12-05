"""
demo.py -- Live circuit reduction demo using registered pass plugins.

1. Runs the 3-gate example (a.b) + (a.c) shrinking 3 -> 2 ANDs.
2. Runs one real EPFL benchmark through registered optimization passes with SAT CEC.
"""
import argparse
import os
import time

from src.core.equivalence import verify
from src.core.parser_aag import read_aag
from src.passes import get_pass, list_passes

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
    """Run the live demo (3-gate example + one real EPFL benchmark)."""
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
    args = ap.parse_args()

    demo_path = os.path.join(ROOT, "benchmarks", "demo_3gate.aag")
    g3 = read_aag(demo_path)
    print(f"[1/2] 3-gate demo: {demo_path} (ANDs={g3.num_ands()}, Depth={g3.depth()})")
    g3_opt = run_step("rewrite", get_pass("rewrite"), g3, g3)
    if g3.num_ands() != 3 or g3_opt.num_ands() != 2:
        raise RuntimeError(f"Expected 3 -> 2 ANDs on demo_3gate.aag, got {g3.num_ands()} -> {g3_opt.num_ands()}")

    if not os.path.exists(args.benchmark):
        raise FileNotFoundError(
            f"Benchmark not found: {args.benchmark}. Run `python scripts/fetch_benchmarks.py` first."
        )
    gb = read_aag(args.benchmark)
    print(
        f"\n[2/2] Real benchmark: {args.benchmark} "
        f"(I={len(gb.inputs)}, O={len(gb.outputs)}, ANDs={gb.num_ands()}, Depth={gb.depth()})"
    )
    cur = gb
    for pass_name in args.passes:
        cur = run_step(pass_name, get_pass(pass_name), gb, cur)

    and_red = 100.0 * (gb.num_ands() - cur.num_ands()) / max(1, gb.num_ands())
    dep_red = 100.0 * (gb.depth() - cur.depth()) / max(1, gb.depth())
    print(
        f"\nSummary: ANDs {gb.num_ands()} -> {cur.num_ands()} ({and_red:.1f}% reduction), "
        f"Depth {gb.depth()} -> {cur.depth()} ({dep_red:.1f}% reduction), CEC=PASS"
    )


if __name__ == "__main__":
    main()
