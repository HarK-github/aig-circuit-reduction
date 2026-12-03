# Search-Based Circuit Reduction

A modular, SAT-verified AIG logic optimization framework with a plugin-based pass architecture.

## Index
1. [Directory Structure](#1-directory-structure)
2. [Plugin Architecture](#2-plugin-architecture)
3. [Quick Start](#3-quick-start)

---

## 1. Directory Structure
```text
circuit_reduction/
├── benchmarks/          # EPFL .aag benchmark suite and demo circuit
├── docs/                # Project plan and documentation
├── scripts/             # Dataset fetch and conversion utilities
├── src/
│   ├── core/            # AIG representation, AIGER I/O, simulation, SAT equivalence
│   └── passes/          # Optimization pass plugins and rewrite database
├── tests/               # Unit and benchmark integration test suites
├── demo.py              # Live optimization and verification demo
├── pyproject.toml       # Pytest configuration
└── requirements.txt     # Python dependencies
```

---

## 2. Plugin Architecture
Optimization passes are registered in `src/passes/__init__.py` using `register_pass(name, fn, tags=...)` and discovered via `list_passes(tag=...)` and `get_pass(name)`.

* **Pass contract**: `pass_fn(aig, **kwargs) -> (new_aig, stats_dict)` where `stats_dict` includes `sat_calls`, `ands_before`, `ands_after`, `depth_before`, and `depth_after`.
* **Built-in pass tags**:
  * `balance` — `("depth", "structural")`
  * `rewrite` — `("area", "rewriting")`
  * `rewrite_zero_gain` — `("area", "rewriting", "zero-gain")`

---

## 3. Quick Start
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/pytest -v                                                    # run test suite
.venv/bin/python demo.py                                               # run live demo
.venv/bin/python -m src.passes.rewrite in.aag out.aag [--zero-gain]    # single rewrite pass + CEC
.venv/bin/python scripts/fetch_benchmarks.py                           # fetch EPFL benchmarks
```
