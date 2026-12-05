# Search-Based Circuit Reduction

A modular, SAT-verified AIG logic optimization framework with a plugin-based pass architecture and budgeted metaheuristic pass-ordering search.

## Index
1. [Directory Structure](#1-directory-structure)
2. [Plugin Architecture](#2-plugin-architecture)
3. [Quick Start](#3-quick-start)

---

## 1. Directory Structure
```text
aig-circuit-reduction/
├── benchmarks/          # EPFL .aag benchmark suite and 3-gate demo circuit
├── docs/                # Project plan and final deliverable report
├── plots/               # Generated D4 convergence, bar, and Pareto figures
├── results/             # Per-seed CSVs, hold-out transfer, I1-I4 ablations, traces
├── scripts/             # Dataset fetch and binary-to-ASCII AIGER utilities
├── src/
│   ├── core/            # AIG representation, AIGER I/O, simulation pool, SAT equivalence
│   ├── passes/          # Optimization pass plugins (balance, rewrite, sweep) & 3-input DB
│   └── search/          # Sequence encoding, cost, evaluator, HC, SA, and baselines
├── tests/               # Unit, Stage A contract, search, and benchmark integration tests
├── abc_baseline.py      # Subprocess wrapper for Berkeley ABC resyn2 (graceful fallback)
├── demo.py              # Live optimization and verification demo (D6)
├── plot_results.py      # Publication plot generator (D4)
├── pyproject.toml       # Pytest configuration
├── requirements.txt     # Python dependencies
├── results.csv          # Main D2 benchmark comparison table
└── run_benchmarks.py    # End-to-end CLI benchmark runner & I1-I4 ablation suite (D1-D3)
```

---

## 2. Plugin Architecture
Optimization passes are registered in `src/passes/__init__.py` using `register_pass(name, fn, tags=...)` and discovered via `list_passes(tag=...)` and `get_pass(name)`.

* **Pass contract**: `pass_fn(aig, **kwargs) -> (new_aig, stats_dict)` where `stats_dict` includes `sat_calls`, `ands_before`, `ands_after`, `depth_before`, and `depth_after`.
* **Built-in pass tags**:
  * `balance` — `("depth", "structural")`
  * `rewrite` — `("area", "rewriting")`
  * `rewrite_zero_gain` — `("area", "rewriting", "zero-gain")`
  * `sweep` — `("area", "equivalence", "sweeping")`

---

## 3. Quick Start
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # or .venv\Scripts\pip on Windows

pytest -v                                      # run unit, search, and integration tests
python demo.py                                 # run live 3-gate + ctrl.aag demo (D6)
python run_benchmarks.py                       # run full suite, hold-out transfer, and I1-I4 ablations
python plot_results.py                         # regenerate plots/*.png from CSV outputs
python -m src.passes.rewrite in.aag out.aag [--zero-gain]
python -m src.passes.sweep in.aag out.aag [--no-reuse-cex]
python scripts/fetch_benchmarks.py             # fetch EPFL benchmarks
```
