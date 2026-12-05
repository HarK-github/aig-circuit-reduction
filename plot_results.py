"""
plot_results.py -- Generate publication-quality D4 plots from benchmark & ablation CSVs.

Outputs (saved under `plots/` by default):
  1. convergence.png         -- Best-cost vs. evaluation index (mean +/- std across seeds)
  2. reduction_by_method.png -- % AND and % depth reduction grouped bar chart per circuit
  3. pareto_area_depth.png   -- Normalized area-vs-depth scatter & Pareto frontier (Ablation I4)
  4. ablation_i2_sweep.png   -- SAT calls with vs. without counterexample reuse (Ablation I2)

Usage:
    python plot_results.py
"""
import argparse
import csv
from collections import defaultdict
import os
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.abspath(__file__))

METHOD_LABELS = {
    "fixed": "Fixed Script",
    "random": "Random Search",
    "hc": "Hill Climbing",
    "sa": "Simulated Annealing",
}
METHOD_COLORS = {
    "fixed": "#4c566a",
    "random": "#d08770",
    "hc": "#2e86ab",
    "sa": "#a23b72",
}


def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _pareto_frontier(points):
    """Return non-dominated `(x, y, label)` points (minimizing both x and y)."""
    sorted_pts = sorted(points, key=lambda p: (p[0], p[1]))
    frontier = []
    best_y = float("inf")
    for pt in sorted_pts:
        if pt[1] < best_y - 1e-9:
            frontier.append(pt)
            best_y = pt[1]
    return frontier


def plot_convergence(trace_dir, circuits, out_path):
    """Plot 1: best-cost-vs-evaluations convergence curve with +/- 1 std bands."""
    if not os.path.isdir(trace_dir):
        raise FileNotFoundError(f"Trace directory not found: {trace_dir}")

    # Load traces: data[circuit][method][seed] = [(eval_idx, best_cost), ...]
    data = defaultdict(lambda: defaultdict(dict))
    for fname in sorted(os.listdir(trace_dir)):
        if not fname.endswith(".csv"):
            continue
        rows = _read_csv(os.path.join(trace_dir, fname))
        if not rows:
            continue
        c = rows[0]["circuit"]
        m = rows[0]["method"]
        s = rows[0]["seed"]
        data[c][m][s] = [(int(r["eval_idx"]), float(r["best_cost"])) for r in rows]

    selected = [c for c in circuits if c in data][:4]
    if not selected:
        selected = sorted(data.keys())[:4]

    n_panels = len(selected)
    ncols = 2 if n_panels > 1 else 1
    nrows = (n_panels + ncols - 1) // ncols
    fig, axes = plt.subplots(nrows, ncols, figsize=(6.2 * ncols, 4.2 * nrows), squeeze=False)

    for idx, cname in enumerate(selected):
        ax = axes[idx // ncols][idx % ncols]
        methods_map = data[cname]

        if "fixed" in methods_map and methods_map["fixed"]:
            first_seed = next(iter(methods_map["fixed"].values()))
            fixed_best = first_seed[-1][1]
            ax.axhline(
                fixed_best,
                color=METHOD_COLORS["fixed"],
                linestyle="--",
                linewidth=1.8,
                label=f"Fixed Script ({fixed_best:.3f})",
            )

        for method in ("random", "hc", "sa"):
            seed_traces = methods_map.get(method, {})
            if not seed_traces:
                continue
            max_len = max(len(tr) for tr in seed_traces.values())
            xs = list(range(1, max_len + 1))
            means, stds = [], []
            for k in range(max_len):
                vals = [tr[min(k, len(tr) - 1)][1] for tr in seed_traces.values()]
                means.append(statistics.mean(vals))
                stds.append(statistics.stdev(vals) if len(vals) > 1 else 0.0)
            low = [m - s for m, s in zip(means, stds)]
            high = [m + s for m, s in zip(means, stds)]
            ax.plot(xs, means, color=METHOD_COLORS[method], linewidth=2.0, label=METHOD_LABELS[method])
            ax.fill_between(xs, low, high, color=METHOD_COLORS[method], alpha=0.16)

        ax.set_title(f"Circuit: {cname}", fontsize=11, fontweight="bold")
        ax.set_xlabel("Evaluation #")
        ax.set_ylabel("Best Normalized Cost (lower = better)")
        ax.grid(True, linestyle=":", alpha=0.45)
        ax.legend(fontsize=8.5, loc="upper right")

    for idx in range(n_panels, nrows * ncols):
        axes[idx // ncols][idx % ncols].set_visible(False)

    fig.suptitle("Search Convergence: Best Cost vs. Evaluations (mean ± 1 SD)", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_reduction_bars(results_csv, out_path):
    """Plot 2: % AND reduction and % Depth reduction grouped bar chart by method."""
    rows = _read_csv(results_csv)
    circuits = list(dict.fromkeys(r["circuit"] for r in rows))
    lookup = {(r["circuit"], r["method"]): r for r in rows}

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(max(9, 1.15 * len(circuits)), 7.6), sharex=True)
    methods = ("fixed", "random", "hc", "sa")
    width = 0.19
    xs = list(range(len(circuits)))

    for m_idx, method in enumerate(methods):
        offsets = [x + (m_idx - 1.5) * width for x in xs]
        and_reds = [float(lookup[(c, method)]["and_red_pct_mean"]) if (c, method) in lookup else 0.0 for c in circuits]
        dep_reds = [float(lookup[(c, method)]["depth_red_pct_mean"]) if (c, method) in lookup else 0.0 for c in circuits]

        b1 = ax1.bar(offsets, and_reds, width=width, color=METHOD_COLORS[method], label=METHOD_LABELS[method])
        b2 = ax2.bar(offsets, dep_reds, width=width, color=METHOD_COLORS[method], label=METHOD_LABELS[method])
        for bar, val in zip(b1, and_reds):
            if val > 0.5:
                ax1.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    val + 0.5,
                    f"{val:.1f}",
                    ha="center",
                    va="bottom",
                    fontsize=6.8,
                    rotation=90,
                )
        for bar, val in zip(b2, dep_reds):
            if val > 0.5:
                ax2.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    val + 0.8,
                    f"{val:.1f}",
                    ha="center",
                    va="bottom",
                    fontsize=6.8,
                    rotation=90,
                )

    ax1.set_ylabel("Mean % AND Reduction")
    ax1.set_title("Circuit Area Reduction by Method (mean across seeds)", fontsize=11, fontweight="bold")
    ax1.grid(True, axis="y", linestyle=":", alpha=0.45)
    ax1.legend(ncol=4, fontsize=9, loc="upper right")
    ax1.margins(y=0.18)

    ax2.set_ylabel("Mean % Depth Reduction")
    ax2.set_title("Circuit Depth Reduction by Method (mean across seeds)", fontsize=11, fontweight="bold")
    ax2.set_xticks(xs)
    ax2.set_xticklabels(circuits, rotation=20, ha="right")
    ax2.grid(True, axis="y", linestyle=":", alpha=0.45)
    ax2.margins(y=0.15)

    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def _load_trace_points(trace_dir, circuit, orig_ands, orig_depth):
    """Collect unique normalized `(area, depth)` pairs visited during search on `circuit`."""
    if not trace_dir or not os.path.isdir(trace_dir):
        return []
    pts = set()
    prefix = f"{circuit}_"
    for fname in os.listdir(trace_dir):
        if fname.startswith(prefix) and fname.endswith(".csv"):
            for r in _read_csv(os.path.join(trace_dir, fname)):
                pts.add((int(r["ands"]) / max(1, orig_ands), int(r["depth"]) / max(1, orig_depth)))
    return sorted(pts)


def plot_pareto_scatter(i4_csv, out_path, trace_dir=None):
    """Plot 3: Normalized Area vs. Depth scatter & Pareto frontier across beta sweep (I4)."""
    rows = _read_csv(i4_csv)
    available = list(dict.fromkeys(r["circuit"] for r in rows))
    preferred = ["ctrl", "int2float", "priority", "router"]
    circuits = [c for c in preferred if c in available]
    if len(circuits) < 4:
        for c in available:
            if c not in circuits:
                circuits.append(c)
    circuits = circuits[:4]
    if not circuits:
        return

    ncols = 2 if len(circuits) > 1 else 1
    nrows = (len(circuits) + ncols - 1) // ncols
    fig, axes = plt.subplots(nrows, ncols, figsize=(6.3 * ncols, 4.5 * nrows), squeeze=False)

    for idx, cname in enumerate(circuits):
        ax = axes[idx // ncols][idx % ncols]
        sub = [r for r in rows if r["circuit"] == cname]
        orig_ands = int(sub[0]["orig_ands"])
        orig_depth = int(sub[0]["orig_depth"])

        visited = _load_trace_points(trace_dir, cname, orig_ands, orig_depth)
        if visited:
            ax.scatter(
                [p[0] for p in visited],
                [p[1] for p in visited],
                marker=".",
                s=45,
                color="#88a0b9",
                alpha=0.55,
                label="Visited Search Points",
                zorder=1,
            )

        all_pts = list((x, y, "visited") for x, y in visited)
        # Group coincident points per method so beta annotations never stack
        coord_labels = defaultdict(list)
        for method, marker, offset_xy in (("hc", "o", (8, 8)), ("sa", "s", (8, -12))):
            m_rows = [r for r in sub if r["method"] == method]
            grouped = defaultdict(list)
            for r in m_rows:
                x = float(r["ands_mean"]) / max(1, orig_ands)
                y = float(r["depth_mean"]) / max(1, orig_depth)
                grouped[(round(x, 6), round(y, 6))].append(r["beta"])
            xs = [k[0] for k in grouped]
            ys = [k[1] for k in grouped]
            ax.scatter(
                xs,
                ys,
                marker=marker,
                s=75,
                color=METHOD_COLORS[method],
                alpha=0.92,
                label=METHOD_LABELS[method],
                zorder=4,
            )
            for (x, y), betas in grouped.items():
                all_pts.append((x, y, f"{method}"))
                b_txt = f"β∈{{{','.join(betas)}}}" if len(betas) > 1 else f"β={betas[0]}"
                if len(betas) == len(m_rows):
                    b_txt = f"{method.upper()}: all β"
                coord_labels[(x, y, method)] = (b_txt, offset_xy)

        for (x, y, _), (txt, offset_xy) in coord_labels.items():
            ax.annotate(
                txt,
                (x, y),
                textcoords="offset points",
                xytext=offset_xy,
                fontsize=7.8,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.75),
                zorder=5,
            )

        frontier = _pareto_frontier(all_pts)
        if frontier:
            fx = [p[0] for p in frontier]
            fy = [p[1] for p in frontier]
            ax.plot(fx, fy, color="#111111", linestyle="--", linewidth=1.6, label="Pareto Frontier", zorder=3)

        ax.scatter([1.0], [1.0], marker="x", s=75, color="#555555", label="Original (1.0, 1.0)", zorder=3)
        ax.set_title(f"Circuit: {cname}", fontsize=11, fontweight="bold")
        ax.set_xlabel("Normalized Area (final ANDs / orig ANDs)")
        ax.set_ylabel("Normalized Depth (final depth / orig depth)")
        ax.margins(x=0.14, y=0.14)
        ax.grid(True, linestyle=":", alpha=0.45)
        ax.legend(fontsize=8, loc="upper left" if cname != "dec" else "best")

    for idx in range(len(circuits), nrows * ncols):
        axes[idx // ncols][idx % ncols].set_visible(False)

    fig.suptitle("Ablation I4: Area vs. Depth Trade-off & Pareto Frontier (β ∈ {0, 0.25, 0.5, 1, 2})", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_i2_sat_calls(i2_csv, out_path):
    """Supporting Plot: SAT calls with vs. without counterexample reuse (Ablation I2)."""
    if not os.path.exists(i2_csv):
        return
    rows = _read_csv(i2_csv)
    rows = [r for r in rows if int(r["sat_calls_reuse_off"]) > 0 or int(r["sat_calls_reuse_on"]) > 0]
    if not rows:
        return

    circuits = [r["circuit"] for r in rows]
    off_calls = [max(1, int(r["sat_calls_reuse_off"])) for r in rows]
    on_calls = [max(1, int(r["sat_calls_reuse_on"])) for r in rows]

    xs = list(range(len(circuits)))
    w = 0.36
    fig, ax = plt.subplots(figsize=(max(8, 0.95 * len(circuits)), 4.6))
    b1 = ax.bar([x - w / 2 for x in xs], off_calls, width=w, color="#bf616a", label="reuse_cex=False")
    b2 = ax.bar([x + w / 2 for x in xs], on_calls, width=w, color="#5e81ac", label="reuse_cex=True (I2)")
    ax.set_yscale("log")
    ax.set_xticks(xs)
    ax.set_xticklabels(circuits, rotation=20, ha="right")
    ax.set_ylabel("SAT Solver Calls (log scale)")
    ax.set_title("Ablation I2: SAT Calls in Sweeping With vs. Without Counterexample Reuse", fontsize=11.5, fontweight="bold")
    ax.grid(True, axis="y", linestyle=":", alpha=0.45)
    ax.legend()

    for bar, val in zip(b1, [int(r["sat_calls_reuse_off"]) for r in rows]):
        ax.text(bar.get_x() + bar.get_width() / 2, val * 1.12, f"{val}", ha="center", va="bottom", fontsize=7.5)
    for bar, val in zip(b2, [int(r["sat_calls_reuse_on"]) for r in rows]):
        ax.text(bar.get_x() + bar.get_width() / 2, val * 1.12, f"{val}", ha="center", va="bottom", fontsize=7.5)

    ax.margins(y=0.22)
    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate D4 plots from benchmark & ablation CSVs")
    ap.add_argument("--results-csv", default=os.path.join(ROOT, "results.csv"))
    ap.add_argument("--results-dir", default=os.path.join(ROOT, "results"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "plots"))
    ap.add_argument("--circuits", nargs="*", default=["ctrl", "int2float", "priority", "i2c"])
    args = ap.parse_args(argv)

    os.makedirs(args.out_dir, exist_ok=True)
    plot_convergence(
        os.path.join(args.results_dir, "traces"),
        args.circuits,
        os.path.join(args.out_dir, "convergence.png"),
    )
    plot_reduction_bars(
        args.results_csv,
        os.path.join(args.out_dir, "reduction_by_method.png"),
    )
    plot_pareto_scatter(
        os.path.join(args.results_dir, "ablation_i4.csv"),
        os.path.join(args.out_dir, "pareto_area_depth.png"),
        trace_dir=os.path.join(args.results_dir, "traces"),
    )
    plot_i2_sat_calls(
        os.path.join(args.results_dir, "ablation_i2.csv"),
        os.path.join(args.out_dir, "ablation_i2_sweep.png"),
    )
    print(f"Saved plots to {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
