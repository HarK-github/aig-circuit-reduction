"""
run.py -- One-circuit search, hold-out transfer, and ablations 13 and 14.

    python -m src.search.run --circuit benchmarks/ctrl.aag --method sa --budget 50 --seed 0

Search sees passes only through Evaluator.apply_pass (the registry by default).
γ defaults to 0. Ablation 14 sweeps β while α stays 1.
"""

import argparse
import csv
import os
import random
import sys

from src.core.parser_aag import read_aag
from src.search.annealing import simulated_annealing
from src.search.baselines import fixed_search, random_search
from src.search.cost import CostWeights
from src.search.encoding import DEFAULT_ALPHABET
from src.search.evaluate import Evaluator, transfer
from src.search.hill_climb import hill_climb

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TRAIN_CIRCUITS = ("ctrl", "int2float", "priority", "dec", "router")
HOLDOUT_CIRCUITS = ("i2c", "bar", "cavlc", "adder")
PARETO_BETAS = (0.0, 0.25, 0.5, 1.0, 2.0)
ABLATION13_METHODS = ("fixed", "random", "hc", "sa")
ABLATION14_METHODS = ("hc", "sa")

SUMMARY_FIELDS = [
    "ablation",
    "method",
    "seed",
    "circuit",
    "alpha",
    "beta",
    "gamma",
    "best_cost",
    "ands",
    "depth",
    "evals_used",
    "sequence",
]

TRACE_FIELDS = [
    "method",
    "seed",
    "circuit",
    "eval_idx",
    "cost",
    "best_cost",
    "ands",
    "depth",
    "runtime",
    "sat_calls",
    "sequence",
]


def load_benchmark(bench_root, name):
    """Load a benchmark stem (`ctrl`) or an explicit .aag path."""
    if name.endswith(".aag"):
        path = name if os.path.isabs(name) else os.path.join(bench_root, name)
    else:
        path = os.path.join(bench_root, "benchmarks", name + ".aag")
    if not os.path.exists(path):
        raise FileNotFoundError("benchmark not found: %s" % path)
    return read_aag(path)


def run_search(
    circuit,
    method,
    budget,
    seed,
    weights=None,
    alphabet=DEFAULT_ALPHABET,
    apply_pass=None,
    verify_fn=None,
    patience=8,
    t0=1.0,
    cooling=0.95,
    t_min=1e-3,
    steps_per_temp=1,
    accept_equal=False,
):
    """Run one method under a fresh evaluator. `fixed` does not consume `seed`."""
    if weights is None:
        weights = CostWeights()
    evaluator = Evaluator(
        circuit,
        budget,
        weights=weights,
        apply_pass=apply_pass,
        verify_fn=verify_fn,
    )
    rng = random.Random(seed)
    alphabet = tuple(alphabet)
    if method == "fixed":
        fixed_search(evaluator, pattern=alphabet)
    elif method == "random":
        random_search(evaluator, rng, alphabet)
    elif method == "hc":
        hill_climb(
            evaluator,
            rng,
            alphabet,
            patience=patience,
            accept_equal=accept_equal,
        )
    elif method == "sa":
        simulated_annealing(
            evaluator,
            rng,
            alphabet,
            t0=t0,
            cooling=cooling,
            t_min=t_min,
            steps_per_temp=steps_per_temp,
        )
    else:
        raise ValueError("unknown method %r" % method)
    return evaluator


def _row(ablation, method, seed, circuit_name, weights, evaluator):
    best = evaluator.best
    return {
        "ablation": ablation,
        "method": method,
        "seed": seed,
        "circuit": circuit_name,
        "alpha": weights.alpha,
        "beta": weights.beta,
        "gamma": weights.gamma,
        "best_cost": None if best is None else best.cost,
        "ands": None if best is None else best.ands,
        "depth": None if best is None else best.depth,
        "evals_used": evaluator.n_evals,
        "sequence": "" if best is None else " ".join(best.sequence),
    }


def write_csv(path, fields, rows):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_trace(path, evaluator, method, seed, circuit_name):
    """Write the spec trace: eval_idx, best_cost, ands, depth, runtime, sat_calls."""
    rows = []
    for record in evaluator.trace:
        rows.append({
            "method": method,
            "seed": seed,
            "circuit": circuit_name,
            "eval_idx": record.eval_idx,
            "cost": record.cost,
            "best_cost": record.best_cost,
            "ands": record.ands,
            "depth": record.depth,
            "runtime": "%.6f" % record.runtime,
            "sat_calls": record.sat_calls,
            "sequence": " ".join(record.sequence),
        })
    write_csv(path, TRACE_FIELDS, rows)


def ablation13(bench_root, circuits, budget, seeds, weights, alphabet, trace_dir=None, **search):
    """Searched vs fixed ordering. Same budget and weights for every method."""
    rows = []
    for name in circuits:
        circuit = load_benchmark(bench_root, name)
        for method in ABLATION13_METHODS:
            for seed in seeds:
                evaluator = run_search(
                    circuit, method, budget, seed, weights, alphabet, **search
                )
                rows.append(_row("13", method, seed, name, weights, evaluator))
                if trace_dir:
                    write_trace(
                        os.path.join(trace_dir, "%s_%s_seed%s.csv" % (name, method, seed)),
                        evaluator, method, seed, name,
                    )
    return rows


def ablation14(bench_root, circuits, budget, seeds, betas, alphabet, gamma=0.0, trace_dir=None, **search):
    """Pareto sweep of β at α = 1 for hill climbing and simulated annealing."""
    rows = []
    for beta in betas:
        weights = CostWeights(alpha=1.0, beta=beta, gamma=gamma)
        for name in circuits:
            circuit = load_benchmark(bench_root, name)
            for method in ABLATION14_METHODS:
                for seed in seeds:
                    evaluator = run_search(
                        circuit, method, budget, seed, weights, alphabet, **search
                    )
                    rows.append(_row("14", method, seed, name, weights, evaluator))
                    if trace_dir:
                        tag = "b%s" % beta
                        write_trace(
                            os.path.join(
                                trace_dir, "%s_%s_%s_seed%s.csv" % (name, method, tag, seed)
                            ),
                            evaluator, method, seed, name,
                        )
    return rows


def run_transfer(bench_root, train, holdout, method, budget, seed, weights, alphabet, **search):
    """
    Search on each training circuit, then replay sequences on the hold-out set.

    Returns the per-circuit incumbents, the single best training sequence, and
    the hold-out records for that sequence and for each training circuit's sequence.
    """
    found = []
    for name in train:
        circuit = load_benchmark(bench_root, name)
        evaluator = run_search(
            circuit, method, budget, seed, weights, alphabet, **search
        )
        if evaluator.best is None:
            raise RuntimeError("no successful evaluation on %s" % name)
        found.append((name, evaluator))
    best_name, best_evaluator = min(found, key=lambda item: item[1].best.cost)
    hold_circuits = [load_benchmark(bench_root, name) for name in holdout]
    each = []
    for name, evaluator in found:
        each.append((name, transfer(evaluator.best.sequence, hold_circuits, weights)))
    return {
        "found": found,
        "best_train": best_name,
        "best_sequence": best_evaluator.best.sequence,
        "holdout_names": tuple(holdout),
        "transferred_best": transfer(best_evaluator.best.sequence, hold_circuits, weights),
        "transferred_each": each,
    }


def format_best(evaluator):
    best = evaluator.best
    if best is None:
        return "no successful evaluation (evals_used=%d)" % evaluator.n_evals
    return (
        "best_cost=%.6f ands=%d depth=%d evals_used=%d sequence=%s"
        % (best.cost, best.ands, best.depth, evaluator.n_evals, " ".join(best.sequence))
    )


def print_summary(rows):
    for row in rows:
        print(
            "ablation=%s method=%s seed=%s circuit=%s alpha=%s beta=%s "
            "best_cost=%s ands=%s depth=%s evals_used=%s sequence=%s"
            % (
                row["ablation"], row["method"], row["seed"], row["circuit"],
                row["alpha"], row["beta"], row["best_cost"], row["ands"],
                row["depth"], row["evals_used"], row["sequence"],
            )
        )


def _parse_seeds(text):
    seeds = []
    for part in text.split(","):
        part = part.strip()
        if part:
            seeds.append(int(part))
    if not seeds:
        raise ValueError("at least one seed is required")
    return seeds


def build_parser():
    parser = argparse.ArgumentParser(
        description="Budgeted search over AIG pass sequences"
    )
    parser.add_argument(
        "--circuit",
        default=None,
        help="Benchmark stem or .aag path for a single run (default: benchmarks/ctrl.aag)",
    )
    parser.add_argument("--method", choices=["fixed", "random", "hc", "sa"], default="sa")
    parser.add_argument("--budget", type=int, default=50)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--alpha", type=float, default=1.0)
    parser.add_argument("--beta", type=float, default=1.0)
    parser.add_argument("--gamma", type=float, default=0.0)
    parser.add_argument("--trace-csv", default=None, help="Per-evaluation trace for a single run")
    parser.add_argument("--alphabet", nargs="+", default=list(DEFAULT_ALPHABET))
    parser.add_argument("--patience", type=int, default=8)
    parser.add_argument("--t0", type=float, default=1.0)
    parser.add_argument("--cooling", type=float, default=0.95)
    parser.add_argument("--t-min", type=float, default=1e-3, dest="t_min")
    parser.add_argument("--steps-per-temp", type=int, default=1)
    parser.add_argument("--ablation", choices=["13", "14"], default=None)
    parser.add_argument(
        "--transfer",
        action="store_true",
        help="Search on the training split and replay the best sequences on the hold-out split",
    )
    parser.add_argument("--seeds", default="0,1,2,3,4")
    parser.add_argument("--circuits", nargs="*", default=None, help="Stems for ablation 13/14")
    parser.add_argument("--summary-csv", default=None)
    parser.add_argument("--trace-dir", default=None, help="Directory of per-run traces for ablations")
    parser.add_argument("--bench-root", default=ROOT)
    return parser


def _search_kwargs(args):
    return {
        "patience": args.patience,
        "t0": args.t0,
        "cooling": args.cooling,
        "t_min": args.t_min,
        "steps_per_temp": args.steps_per_temp,
    }


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.ablation and args.transfer:
        raise SystemExit("pass only one of --ablation and --transfer")
    weights = CostWeights(alpha=args.alpha, beta=args.beta, gamma=args.gamma)
    alphabet = tuple(args.alphabet)
    search = _search_kwargs(args)

    if args.ablation == "13":
        circuits = tuple(args.circuits) if args.circuits else TRAIN_CIRCUITS
        rows = ablation13(
            args.bench_root, circuits, args.budget, _parse_seeds(args.seeds),
            weights, alphabet, trace_dir=args.trace_dir, **search
        )
        print_summary(rows)
        if args.summary_csv:
            write_csv(args.summary_csv, SUMMARY_FIELDS, rows)
        return 0

    if args.ablation == "14":
        circuits = tuple(args.circuits) if args.circuits else TRAIN_CIRCUITS
        rows = ablation14(
            args.bench_root, circuits, args.budget, _parse_seeds(args.seeds),
            PARETO_BETAS, alphabet, gamma=args.gamma, trace_dir=args.trace_dir, **search
        )
        print_summary(rows)
        if args.summary_csv:
            write_csv(args.summary_csv, SUMMARY_FIELDS, rows)
        return 0

    if args.transfer:
        report = run_transfer(
            args.bench_root, TRAIN_CIRCUITS, HOLDOUT_CIRCUITS,
            args.method, args.budget, args.seed, weights, alphabet, **search
        )
        print(
            "best_train=%s sequence=%s"
            % (report["best_train"], " ".join(report["best_sequence"]))
        )
        for name, record in zip(report["holdout_names"], report["transferred_best"]):
            print(
                "holdout=%s cost=%.6f ands=%d depth=%d"
                % (name, record.cost, record.ands, record.depth)
            )
        return 0

    circuit_name = args.circuit or os.path.join("benchmarks", "ctrl.aag")
    circuit = load_benchmark(args.bench_root, circuit_name)
    evaluator = run_search(
        circuit, args.method, args.budget, args.seed, weights, alphabet, **search
    )
    print("circuit=%s method=%s seed=%s" % (circuit_name, args.method, args.seed))
    print(format_best(evaluator))
    if args.trace_csv:
        label = os.path.splitext(os.path.basename(circuit_name))[0]
        write_trace(args.trace_csv, evaluator, args.method, args.seed, label)
    return 0


if __name__ == "__main__":
    sys.exit(main())
