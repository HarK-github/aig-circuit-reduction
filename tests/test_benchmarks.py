"""Integration tests for downloaded EPFL .aag benchmarks."""
import glob
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from scripts.fetch_benchmarks import decode_binary_aig  # noqa: E402
from src.core.equivalence import verify                  # noqa: E402
from src.core.parser_aag import parse_aag, read_aag      # noqa: E402
from src.passes.balance import balance                     # noqa: E402
from src.passes.rewrite import rewrite, rewrite_zero_gain  # noqa: E402
from src.passes.sweep import sweep                         # noqa: E402
from tests.test_passes import check_invariants                   # noqa: E402


def test_epfl_benchmarks_present_and_verified():
    paths = sorted(glob.glob(os.path.join(ROOT, "benchmarks", "*.aag")))
    assert len(paths) >= 20, "Expected all EPFL .aag benchmarks in benchmarks/"
    for path in paths:
        if os.path.getsize(path) > 100_000:
            continue
        g = read_aag(path)
        if g.num_ands() > 1500:
            continue
        b, _ = balance(g)
        check_invariants(b)
        assert verify(g, b), f"balance CEC failed on {path}"
        for fn in (rewrite, rewrite_zero_gain, sweep):
            r, _ = fn(b)
            check_invariants(r)
            assert verify(g, r), f"{fn.__name__} CEC failed on {path}"
            assert r.num_ands() <= b.num_ands(), f"{fn.__name__} grew on {path}"


def test_decode_binary_aig_roundtrip():
    # Minimal 1-AND binary AIGER: M=3, I=2, L=0, O=1, A=1; out=6; gate 6 = 4 & 2 (deltas: 2, 2)
    raw = b"aig 3 2 0 1 1\n6\n\x02\x02"
    aag = decode_binary_aig(raw)
    g = parse_aag(aag)
    assert len(g.inputs) == 2 and len(g.outputs) == 1 and g.num_ands() == 1


def test_abc_baseline_graceful_missing_and_runner_smoke(tmp_path):
    from abc_baseline import run_resyn2
    from plot_results import main as plot_results_main
    from run_benchmarks import main as run_benchmarks_main

    g = read_aag(os.path.join(ROOT, "benchmarks", "ctrl.aag"))
    res = run_resyn2(g, abc_bin="__nonexistent_abc_binary__")
    assert res.available is False
    assert res.ands is None
    assert "UNAVAILABLE" in res.status

    out_csv = tmp_path / "results.csv"
    out_dir = tmp_path / "results"
    plots_dir = tmp_path / "plots"
    rc = run_benchmarks_main([
        "--budget", "3",
        "--seeds", "0,1",
        "--workers", "1",
        "--train-circuits", "ctrl",
        "--holdout-circuits", "int2float",
        "--fast-holdout", "int2float",
        "--out-csv", str(out_csv),
        "--out-dir", str(out_dir),
    ])
    assert rc == 0
    assert out_csv.exists()
    for fname in ("per_seed.csv", "transfer.csv", "ablation_i1.csv", "ablation_i2.csv", "ablation_i3.csv", "ablation_i4.csv"):
        assert (out_dir / fname).exists(), fname

    prc = plot_results_main([
        "--results-csv", str(out_csv),
        "--results-dir", str(out_dir),
        "--out-dir", str(plots_dir),
        "--circuits", "ctrl", "int2float",
    ])
    assert prc == 0
    for pname in ("convergence.png", "reduction_by_method.png", "pareto_area_depth.png", "ablation_i2_sweep.png"):
        assert (plots_dir / pname).exists(), pname
