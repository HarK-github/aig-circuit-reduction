# Search-Based Circuit Reduction over Verified And-Inverter Graphs (L304 Deliverable D5)

**Course:** L304 Artificial Intelligence  
**Team Members:**
- **Vedant (ECE)** — Logic synthesis & hardware domain (`parser_aag.py`, `balance.py`, `build_db.py`, `rewrite.py`, `demo_3gate.aag`, I1 zero-gain toggle, EPFL benchmark ingestion)
- **Sujal (DSAI)** — Core verified AIG engine & SAT sweeping (`aig.py`, `simulate.py` / `SimulationPool`, `equivalence.py`, `sweep.py`, I2 counterexample reuse, core & pass tests)
- **Tanmay (DSAI)** — Search & optimization layer (`src/search/`: sequence encoding, multi-objective cost modeling I4, verified evaluator & budget guard, Fixed/Random/HC/SA & I3 ordering, `test_search.py`)
- **Harshit (CSE)** — Evaluation, ablations, plotting & report (`abc_baseline.py`, `run_benchmarks.py`, `results.csv`, `results/ablation_i1..i4.csv`, `plot_results.py`, `demo.py`, final report synthesis)

---

## L304 Course Syllabus Mapping

| L304 Unit | Syllabus Topics Used | Where It Appears in This Project | Weight |
|---|---|---|---|
| **Problem solving by search** | State space, graph search, constraint satisfaction | Cut rewriting as local search over circuits; Hill Climbing (with restarts) and Simulated Annealing over pass sequences (`src/search/`); SAT equivalence and sweeping as constraint satisfaction | **Main** |
| **Automated Reasoning** | Propositional logic, inference and deduction, resolution refutation | Circuits Tseitin-encoded into CNF; SAT miter (`equivalence.py`) and SAT sweeping (`sweep.py`) prove equivalence via `UNSAT` resolution refutation in PySAT `Glucose4` | **High** |
| **Planning** | State-space planning, planning algorithms | Pass sequencing formulated as planning: initial AIG state, goal of lower area/depth, operators drawn from `{balance, rewrite, rewrite_zero_gain, sweep}` | **Medium** |
| **Reasoning under uncertainty** | Probabilistic reasoning | Random 64-bit simulation signatures (`SimulationPool`) used to filter candidate equivalent node pairs before deterministic SAT checks | **Low** |

> **Scope note:** This project uses combinational AIG circuits only (`L = 0`). Area is measured by live AND-gate count (`num_ands()`) and delay by logic depth (`depth()`), without timing or power models. Methods outside L304 scope (standard-cell mapping, 4/5/6-input exact synthesis, proof certificates, GPU acceleration, and sequential circuits) appear only as Future Work in Section 7.

---

## 1. Problem and Motivation

Technology-independent combinational logic synthesis transforms a Boolean network—represented here as an And-Inverter Graph (AIG)—to reduce gate count (area) and critical-path logic depth (delay) while strictly preserving input-output Boolean equivalence. Even when individual optimization primitives (`balance`, `rewrite`, `sweep`) are sound, their effect depends strongly on **pass ordering**: applying `balance` before `rewrite` exposes different 3-input cuts than applying `rewrite` before `balance`, zero-gain rewriting restructures nodes to unlock later area savings, and SAT sweeping collapses functionally equivalent nodes created along different structural paths.

This creates the classical **phase-ordering problem**: fixed synthesis recipes can leave achievable reductions on the table or plateau in local minima, yet exhaustive enumeration over variable-length pass sequences grows exponentially ($|\Sigma|^L$). In this project:

- **The classical AIG engine is the environment**: we build a self-contained, SAT-verified Python AIG engine (`src/core/` and `src/passes/`) so every transformation is transparent and formally checked.
- **The search layer is the contribution**: we formulate pass sequencing as budgeted discrete optimization (`src/search/`) and evaluate Hill Climbing with random restarts and Simulated Annealing fairly against a Fixed Script and Random Search under identical evaluation caps and mandatory Combinational Equivalence Checking (CEC).

### Build vs. Reuse vs. Out-of-Scope Separation

| Category | Components | Purpose |
|---|---|---|
| **Built Ourselves** | `AIG` with constant propagation & strash (`aig.py`), ASCII AIGER I/O (`parser_aag.py`), 64-bit simulator & `SimulationPool` (`simulate.py`), Tseitin SAT miter (`equivalence.py`), `balance.py`, 3-input DB generator (`build_db.py`), cut rewriter (`rewrite.py`), SAT sweeper (`sweep.py`), search layer (`src/search/`), benchmark & ablation runner (`run_benchmarks.py`), ABC wrapper (`abc_baseline.py`), plotting (`plot_results.py`), live demo (`demo.py`) | End-to-end verifiable codebase we can explain and defend |
| **Reused** | PySAT (`Glucose4`), EPFL Combinational Benchmark Suite (converted via `scripts/fetch_benchmarks.py`), `pytest`, `matplotlib`, Berkeley ABC (`resyn2` wrapper when `abc` is present on host) | SAT oracle, standard circuits, verification & visualization |
| **Out of Scope (Section 7)** | Standard-cell technology mapping, 4/5/6-input exact synthesis, DRAT/LRAT proof certificates, GPU acceleration, sequential circuits | Future engineering extensions |

---

## 2. Background: AIG Core, Synthesis Passes, and SAT Verification

### 2.1 AIG Representation and AIGER I/O (`aig.py`, `parser_aag.py`)
An AIG represents Boolean logic using 2-input AND gates and invertible directed edges. Each signal is encoded as an integer literal $\ell = 2 \cdot \text{node} + \text{inv}$ (`0 = FALSE`, `1 = TRUE` on constant node `0`), preserving the topological invariant that every AND gate's fanins have strictly lower node IDs. Before structural hashing (`_strash`), `AIG.and_gate(a, b)` enforces trivial constant propagation and local identities ($x \land 0 = 0$, $x \land 1 = x$, $x \land x = x$, $x \land \neg x = 0$) and canonicalizes operand order ($a \le b$). Checkpoint/rollback (`checkpoint()` / `rollback()`) supports non-destructive dry-run gain estimation during rewriting and rolling back merged gates during sweeping. `parser_aag.py` implements combinational ASCII AIGER (`.aag`) parsing and serialization via iterative DFS so deep circuits never exceed Python's recursion limit.

### 2.2 Structural Balancing (`balance.py`)
`balance(aig)` reduces critical-path logic depth without duplicating shared logic or increasing gate count. For each root node (primary outputs, shared nodes with fanout $> 1$, or nodes referenced through inverted edges), it absorbs single-fanout positive AND subtrees into a super-gate leaf set, folds complementary pairs ($x \land \neg x \to 0$), and rebuilds a minimum-depth binary AND tree using a min-heap ordered by leaf arrival level.

### 2.3 3-Input Rewrite Database and DAG-Aware Cut Rewriting (`build_db.py`, `rewrite.py`)
`rewrite(aig)` traverses AND nodes in topological order, enumerates $k$-feasible cuts ($k \le 3$, `max_cuts=12`), computes each cone's 8-bit truth table over the cut leaves (`cone_tt`), estimates freed gates in the Maximum Fanout-Free Cone (`mffc_nodes`), and dry-runs instantiation cost via `checkpoint()` / `rollback()` (`trial_cost`) so structural hashing with existing gates is accurately credited.

- **Important Database Caveat:** As documented in `build_db.py`, the 256-entry 3-input rewrite database is a **good heuristic table, not a proven global optimum**. The Bellman-Ford-style layered relaxation retains up to $K = 4$ alternative node-set implementations per truth table (`K_ALTERNATIVES = 4`), so sub-expression sharing across arbitrary larger contexts can still be missed; building a full 4-input NPN-equivalent library (222 classes) is deferred to Future Work.
- **Ablation I1 (Zero-Gain Moves):** `rewrite` requires strict positive gain ($\text{gain} > 0$), whereas `rewrite_zero_gain` (`allow_zero_gain=True`) also accepts $\text{gain} = 0$ moves to reshape local topology and expose downstream reductions.

### 2.4 Tseitin CNF, SAT Miter CEC, and SAT Sweeping (`equivalence.py`, `sweep.py`)
To guarantee 100% functional correctness after every optimization:
1. **SAT Miter (`verify(orig, opt)`)**: After a fast filter of 4 random 64-bit simulation patterns (`Random(12345)`), both AIGs are Tseitin-encoded into CNF (3 clauses per AND gate: $(\neg g \lor a) \land (\neg g \lor b) \land (g \lor \neg a \lor \neg b)$), primary inputs are tied, corresponding outputs are XORed, and PySAT `Glucose4` checks if any output pair can differ. `UNSAT` constitutes a formal proof of combinational equivalence.
2. **SAT Sweeping & Ablation I2 (`sweep.py`, `SimulationPool`)**: `sweep` initializes an extensible `SimulationPool` with `n_words = 2` (128 random bits per input), canonicalizes signatures invariant to global complementation (`sig` vs `~sig`), and buckets potentially equivalent nodes (including constant `0` and primary inputs). Walking topologically, each newly built gate is checked against earlier representatives in its signature bucket using an incremental `Glucose4` solver. Merging a **later topological node into an earlier representative** prevents combinational cycles by construction. When `reuse_cex=True` (**Ablation I2**), each `SAT` counterexample returned by `Glucose4` is evaluated across the AIG and appended into the `SimulationPool` bitmask (`cex_sigs`), splitting remaining false twins in $O(1)$ integer comparison before subsequent SAT queries.

---

## 3. Method: Search Formulation and Related Work

### 3.1 Pass-Sequence Search Formulation (`src/search/`)
We formulate pass ordering over the registered alphabet $\Sigma = \{\texttt{balance}, \texttt{rewrite}, \texttt{rewrite\_zero\_gain}, \texttt{sweep}\}$:

- **State (`encoding.py`)**: An ordered tuple $s = (p_1, \dots, p_L)$ of pass names with $1 \le L \le 15$ (initialized uniformly at length $10 \dots 15$).
- **Neighbor Moves (`encoding.py`)**: Uniformly samples among legal moves: `change` (replace one pass), `swap` (exchange two distinct positions with differing passes), `insert` (add a pass up to length 15), and `delete` (remove a pass down to length 1).
- **Multi-Objective Cost (`cost.py`, Ablation I4)**:
  $$\text{cost}(s) = \alpha \cdot \frac{\text{ANDs}_{\text{final}}}{\max(\text{ANDs}_{\text{initial}}, 1)} + \beta \cdot \frac{\text{Depth}_{\text{final}}}{\max(\text{Depth}_{\text{initial}}, 1)} + \gamma \cdot \text{runtime}$$
  Default weights use $\alpha = 1.0, \beta = 1.0, \gamma = 0.0$ (deterministic cost across runs; runtime is logged separately).
- **Verified Evaluator & Budget Guard (`evaluate.py`)**: Every candidate sequence runs on a fresh copy of the circuit, verifies `verify(orig, opt)` (raising `CecFailed` if broken), increments `n_evals` against the shared cap `budget`, and logs `(eval_idx, cost, best_cost, ands, depth, runtime, sat_calls, sequence)`.
- **Algorithms Compared (`baselines.py`, `hill_climb.py`, `annealing.py`)**:
  1. **Fixed Script (`fixed`)**: Repeated `balance -> rewrite -> sweep` tiled across lengths $10 \dots 15$ (6 deterministic evaluations).
  2. **Random Search (`random`)**: Evaluates independent random sequences until `budget` is exhausted.
  3. **Hill Climbing with Random Restarts (`hc`)**: Accepts strictly improving neighbors (`cost < current.cost`), restarting from a fresh random sequence after `patience = 6` non-improving proposals.
  4. **Simulated Annealing (`sa`)**: Single-start geometric cooling (`t0 = 0.05`, `cooling = 0.85`, `t_min = 1e-4`, `steps_per_temp = 1`). *(Tuning note: initial `t0 = 1.0, cooling = 0.95` kept acceptance above 93% for normalized cost deltas $\Delta \approx 0.01\text{--}0.02$ within 30 steps; scaling `t0 = 0.05, cooling = 0.85` anneals smoothly from exploratory uphill acceptance to greedy refinement over 30 evaluations.)*

### 3.2 Related Work in ML & Search for Logic Synthesis
Automated pass-ordering and synthesis flow selection have been studied using deep learning, reinforcement learning, and black-box optimization: **Yu, Xiao, and De Micheli (DAC 2018)** used convolutional neural networks to classify synthesis flow quality without prior human templates; **LSOracle (Neto et al., ICCAD 2019)** applied ML classification to partition circuits between AIG and Majority-Inverter Graph optimizers; **DRiLLS (Hosny et al., ASP-DAC 2020)** applied Advantage Actor-Critic reinforcement learning over ABC commands; **BOiLS (Grosnit et al., DATE 2022)** used Bayesian optimization over fixed-length synthesis sequences; and **ABC-RL (Chowdhury et al., ICLR 2024)** combined retrieval-guided RL and graph neural networks for Boolean minimization. Our work focuses specifically on L304's classical search and automated reasoning lens—comparing stochastic local search (HC and SA) against fixed scripts and random search directly over a self-contained, SAT-verified Python AIG engine.

---

## 4. Experimental Setup

- **Benchmarks**: From the EPFL Combinational Benchmark Suite (Amarù et al., IWLS 2015), we use 10 combinational circuits under 5,000 AND gates converted to ASCII AIGER via `scripts/fetch_benchmarks.py`, plus the hand-written 3-gate demo circuit `demo_3gate.aag`:
  - **Search / Train Split (5 circuits):** `ctrl` (174 ANDs, depth 10), `int2float` (260, depth 16), `priority` (978, depth 250), `dec` (304, depth 3), `router` (257, depth 54).
  - **Unseen Hold-Out Split (5 circuits):** `cavlc` (693, depth 16), `adder` (1020, depth 255), `i2c` (1342, depth 20), `max` (2865, depth 287), `bar` (3336, depth 12).
- **Fairness Protocol**: All stochastic methods (`random`, `hc`, `sa`) share the exact evaluation budget (`budget = 30`), identical cost weights ($\alpha = 1.0, \beta = 1.0, \gamma = 0.0$), and the same 5 deterministic seeds (`0, 1, 2, 3, 4`). Direct search is run on all 5 train circuits and the 4 fast hold-out circuits (`cavlc`, `adder`, `i2c`, `max`), while `bar` (whose `Glucose4` CEC takes ~4s per call) is evaluated under the **hold-out transfer protocol** (`results/transfer.csv`), applying the best discovered training sequences unchanged to all 5 unseen hold-out circuits.
- **Berkeley ABC Baseline Disclosure**: `abc_baseline.py` invokes `abc -c "read ...; strash; resyn2; write_aiger -a ..."` via `subprocess`. No `abc` binary was installed on this Windows/WSL host, so ABC columns in `results.csv` are honestly reported as `UNAVAILABLE (abc binary not found)` rather than mocked or estimated.
- **Test Verification**: All 48 unit, contract, search, and EPFL integration tests pass (`pytest -v`), and every row in `results.csv`, `results/transfer.csv`, and `results/ablation_i1..i4.csv` passed `verify(orig, opt) == True` (`CEC = PASS`).

---

## 5. Results, Ablations, and Honest Findings

### 5.1 Main Comparison (Deliverable D2 — `results.csv` & Ablation I3)

| Split | Circuit | Orig (ANDs / D) | Fixed (ANDs / D) | Random Mean (Best) | HC Mean (Best) | SA Mean (Best) | Best % AND Red. | Best % Depth Red. | CEC |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Train | `ctrl` | 174 / 10 | 133 / 9 | **130.00** (130) / 9 | **130.00** (130) / 9 | 130.60 (130) / 9 | **25.29%** | 10.00% | PASS |
| Train | `int2float` | 260 / 16 | 236 / 15 | 236.00 (236) / 15 | 236.00 (236) / 15 | 236.00 (236) / 15 | 9.23% | 6.25% | PASS |
| Train | `priority` | 978 / 250 | 841 / 247 | **840.00** (840) / 247 | 840.20 (840) / 247 | 841.00 (841) / 247 | **14.11%** | 1.20% | PASS |
| Train | `dec` | 304 / 3 | 304 / 3 | 304.00 (304) / 3 | 304.00 (304) / 3 | 304.00 (304) / 3 | 0.00% | 0.00% | PASS |
| Train | `router` | 257 / 54 | 250 / 27 | **249.00** (249) / 27 | 249.20 (249) / 27 | 249.60 (249) / 27 | **3.11%** | **50.00%** | PASS |
| Holdout | `cavlc` | 693 / 16 | 686 / 16 | 686.00 (686) / 16 | 686.00 (686) / 16 | 686.00 (686) / 16 | 1.01% | 0.00% | PASS |
| Holdout | `adder` | 1020 / 255 | 1020 / 255 | 1020.00 (1020) / 255 | 1020.00 (1020) / 255 | 1020.00 (1020) / 255 | 0.00% | 0.00% | PASS |
| Holdout | `i2c` | 1342 / 20 | 1263 / 16 | **1260.00** (1260) / 16 | 1260.60 (1260) / 16 | 1260.60 (1260) / 16 | **6.11%** | **20.00%** | PASS |
| Holdout | `max` | 2865 / 287 | 2865 / 229 | 2865.00 (2865) / 229 | 2865.00 (2865) / 229 | 2865.00 (2865) / 229 | 0.00% | **20.21%** | PASS |

**Honest Findings on Main Claim & Search vs. Random:**
1. **Searched orderings beat the Fixed Script on 4 of 9 searched circuits**: `ctrl` (130 vs. 133 ANDs; 25.29% vs. 23.56%), `priority` (840 vs. 841), `router` (249 vs. 250), and `i2c` (1260 vs. 1263).
2. **Random search is highly competitive**: Under a 30-evaluation cap over length 10–15 sequences from only 4 passes, many random sequences hit the same structural fixed point early, so Random Search matches or slightly edges HC and SA means on `ctrl`, `priority`, `router`, and `i2c`. As anticipated in the project plan, gains over fixed scripts are modest (1–3 AND gates) and Random Search is competitive on a compact 4-pass alphabet.
3. **Structured arithmetic limits**: `adder` (ripple-carry) sees 0% reduction because local 3-input cuts and balancing cannot synthesize carry-lookahead structure, and `dec` (a shallow 3-level decoder) has no 3-cut or equivalence redundancies.

![Convergence curves](../plots/convergence.png)

![Area and depth reduction by method](../plots/reduction_by_method.png)

### 5.2 Hold-Out Generalization (`results/transfer.csv`)
Applying the single lowest-cost training sequence (found on `router`) unchanged to all 5 unseen hold-out circuits preserves 100% CEC and reproduces the full direct-search reductions:

| Hold-Out Circuit | Orig (ANDs / D) | Fixed Script (ANDs / D) | Transferred Random (`router`) | Transferred HC (`router`) | Transferred SA (`router`) | CEC |
|---|---:|---:|---:|---:|---:|---|
| `cavlc` | 693 / 16 | 686 / 16 | 686 / 16 | 686 / 16 | 686 / 16 | PASS |
| `adder` | 1020 / 255 | 1020 / 255 | 1020 / 255 | 1020 / 255 | 1020 / 255 | PASS |
| `i2c` | 1342 / 20 | 1263 / 16 | **1260 / 16** | 1263 / 16 | **1260 / 16** | PASS |
| `max` | 2865 / 287 | 2865 / 229 | 2865 / 229 | 2865 / 229 | 2865 / 229 | PASS |
| `bar` | 3336 / 12 | 3141 / 12 | 3141 / 12 | 3141 / 12 | 3141 / 12 | PASS |

Notably, on `i2c`, the transferred SA and Random sequences learned on `router` achieve **1260 ANDs (6.11% reduction)**—beating Fixed Script (`1263`, 5.89%) without searching on `i2c` at all. On `bar`, all sequences reduce AND count by **5.85%** (3336 → 3141).

### 5.3 Ablation Study I1–I4 (Deliverable D3)

#### I1: Zero-Gain Rewrite Moves (`results/ablation_i1.csv`)
| Circuit | Orig ANDs | Single Pass (Off / On) | Iterated Script (Off / On) | HC Mean (Off → On) | SA Mean (Off → On) |
|---|---:|---:|---:|---:|---:|
| `ctrl` | 174 | 137 / 137 | 133 / 133 | 132.20 → **130.00** | 132.00 → **130.60** |
| `int2float` | 260 | 257 / 257 | 236 / 236 | 236.00 → 236.00 | 236.00 → 236.00 |
| `priority` | 978 | 886 / 886 | 841 / 841 | 840.40 → **840.20** | 840.40 → 841.00 |
| `dec` | 304 | 304 / 304 | 304 / 304 | 304.00 → 304.00 | 304.00 → 304.00 |
| `router` | 257 | 252 / 252 | 250 / 250 | 249.60 → **249.20** | 249.60 → 249.60 |

Zero-gain moves never improve a single isolated rewrite pass by definition, but enabling `rewrite_zero_gain` inside search escapes local minima on `ctrl` (HC drops from 132.20 to 130.00 ANDs; SA from 132.00 to 130.60), `priority` (HC 840.40 → 840.20), and `router` (HC 249.60 → 249.20).

#### I2: Counterexample Reuse in SAT Sweeping (`results/ablation_i2.csv`)
| Circuit | Orig ANDs | Merges (Off / On) | SAT Calls (`reuse_cex=False`) | SAT Calls (`reuse_cex=True`) | SAT Reduction | CEX Hits | Runtime (Off → On) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ctrl` | 174 | 4 / 4 | 9 | **6** | 1.50× | 3 | 0.0015s → 0.0014s |
| `int2float` | 260 | 1 / 1 | 3 | 3 | 1.00× | 0 | 0.0021s → 0.0026s |
| `priority` | 978 | 0 / 0 | 18,171 | **121** | **150.17×** | 18,050 | 8.3179s → **0.0357s** |
| `dec` | 304 | 0 / 0 | 12,403 | **157** | **79.00×** | 12,246 | 3.4126s → **0.0200s** |
| `router` | 257 | 0 / 0 | 4,119 | **85** | **48.46×** | 4,034 | 0.3484s → **0.0170s** |
| `cavlc` | 693 | 2 / 2 | 9 | **6** | 1.50× | 3 | 0.0069s → 0.0073s |
| `adder` | 1020 | 0 / 0 | 0 | 0 | 1.00× | 0 | 0.0154s → 0.0103s |
| `i2c` | 1342 | 9 / 9 | 8,802 | **128** | **68.77×** | 8,674 | 3.1730s → **0.1302s** |
| `max` | 2865 | 0 / 0 | 5 | 5 | 1.00× | 0 | 0.0492s → 0.0439s |
| `bar` | 3336 | 0 / 0 | 0 | 0 | 1.00× | 0 | 0.0310s → 0.0319s |

Counterexample reuse (`I2`) delivers up to a **150× reduction in SAT solver calls** and **>230× runtime speedup** on wide-fanin / sparse-signature circuits (`priority`, `dec`, `i2c`, `router`), while finding the exact same structural merges (4 on `ctrl`, 1 on `int2float`, 2 on `cavlc`, 9 on `i2c`).

![Ablation I2 SAT calls reduction](../plots/ablation_i2_sweep.png)

#### I4: Multi-Objective Cost Sweep (`results/ablation_i4.csv`)
Sweeping $\beta \in \{0.0, 0.25, 0.5, 1.0, 2.0\}$ at $\alpha = 1.0$ across HC and SA reveals a notable property of our pass set: **for every $\beta$, HC and SA converge to the same `(ands, depth)` corner** on all 5 training circuits (e.g., `ctrl` = 130 / 9 for HC, 130.60 / 9 for SA; `router` = 249.20 / 27 for HC, 249.60 / 27 for SA). Because `balance` never increases AND count and `rewrite`/`sweep` do not intentionally expand gate count to trade for depth, there is no adversarial area-vs-depth conflict among converged optima here—unlike full technology mapping or depth-aggressive refactoring. Intermediate trace points still exhibit multiple area-depth steps along the search trajectory (visualized below).

![Pareto area vs depth scatter](../plots/pareto_area_depth.png)

---

## 6. Engineering Limitations

1. **Inversion-Bit Sensitivity (`^ 1`)**: Missing or misapplying a single least-significant inversion bit silently corrupts Boolean semantics without failing graph invariants. Mandatory `verify(orig, opt)` after every pass/sequence and explicit fault-injection tests in `tests/test_stage_a.py` mitigate this risk.
2. **Cycle Risk During Sweeping**: Merging an earlier node into a later topological descendant introduces combinational cycles. `sweep.py` strictly merges later topological nodes into earlier representatives and checks acyclicity in tests.
3. **Pure-Python Speed vs. C/C++ ABC**: Python loop overhead limits interactive search to small/medium circuits under ~5,000 AND gates; e.g., `Glucose4` CEC alone on `bar` (3,336 ANDs) takes ~4.06s per call, whereas C-based ABC executes in milliseconds.
4. **Local Restructuring Horizon**: 3-input cut rewriting and structural balancing cannot perform global arithmetic transformations such as converting a ripple-carry `adder` (1,020 ANDs, depth 255) into a carry-lookahead adder.
5. **Combinational & Host Tooling Scope**: Sequential elements (`L > 0`) are rejected, physical gate area/timing/power models are excluded, and Berkeley `abc` was not installed on the evaluation machine (`abc_status = UNAVAILABLE`).

---

## 7. Future Work

- **4/5/6-input NPN Exact Synthesis Library**: Replacing the heuristic 3-input database with a 222-class 4-input NPN table (or SAT-based exact synthesis) to unlock larger cut gains.
- **Standard-Cell & LUT Technology Mapping**: Integrating delay-aware $k$-LUT or standard-cell mapping where real area-depth Pareto trade-offs emerge.
- **Proof Certificates**: Exporting DRAT/LRAT unsatisfiability proofs from SAT miter checks for independently auditable equivalence verification.
- **GPU Acceleration & Parallel Cut Evaluation**: Accelerating 64-bit simulation and cut enumeration for larger (>10k-gate) benchmarks.
- **Sequential Circuits**: Extending AIG nodes with flip-flops/latches (`L > 0`) and Sequential Equivalence Checking (SEC).

---

## 8. Verified References

1. **Biere, A.** (2007). *The AIGER And-Inverter Graph (AIG) Format Version 20071012*. Institute for Formal Models and Verification, Johannes Kepler University Linz. (`fmv.jku.at/aiger`)
2. **Brayton, R., & Mishchenko, A.** (2010). *ABC: An Academic Industrial-Strength Verification Tool*. In *Computer Aided Verification (CAV 2010)*, LNCS, Springer.
3. **Mishchenko, A., Chatterjee, S., & Brayton, R. K.** (2006). *DAG-Aware AIG Rewriting: A Fresh Look at Combinational Logic Synthesis*. In *Proceedings of the 43rd ACM/IEEE Design Automation Conference (DAC 2006)*.
4. **Mishchenko, A., Chatterjee, S., Jiang, J.-H. R., & Brayton, R.** (2005). *FRAIGs: A Unifying Representation for Logic Synthesis and Verification*. ERL Technical Report, EECS Department, UC Berkeley.
5. **Mishchenko, A., Chatterjee, S., Brayton, R., & Een, N.** (2006). *Improvements to Combinational Equivalence Checking*. In *IEEE/ACM International Conference on Computer-Aided Design (ICCAD 2006)*. *(Verified venue: ICCAD 2006.)*
6. **Amarù, L., Gaillardon, P.-E., & De Micheli, G.** (2015). *The EPFL Combinational Benchmark Suite*. In *Proceedings of the 24th International Workshop on Logic & Synthesis (IWLS 2015)*. (`github.com/lsils/benchmarks`)
7. **Ignatiev, A., Morgado, A., & Marques-Silva, J.** (2018). *PySAT: A Python Toolkit for Prototyping with SAT Oracles*. In *Theory and Applications of Satisfiability Testing (SAT 2018)*, LNCS 10929, Springer.
8. **Tseitin, G. S.** (1968). *On the complexity of derivation in propositional calculus*. *Zapiski Nauchnykh Seminarov LOMI*, Vol. 8, pp. 234–259 (English translation: *Studies in Constructive Mathematics and Mathematical Logic, Part II*, 1970).
9. **Kirkpatrick, S., Gelatt, C. D., Jr., & Vecchi, M. P.** (1983). *Optimization by Simulated Annealing*. *Science*, Vol. 220, No. 4598, pp. 671–680.
10. **Yu, C., Xiao, H., & De Micheli, G.** (2018). *Developing Synthesis Flows Without Human Knowledge*. In *Proceedings of the 55th Annual Design Automation Conference (DAC 2018)*.
11. **Neto, W. L., Austin, M., Temple, S., Amarù, L., Tang, X., & Gaillardon, P.-E.** (2019). *LSOracle: A Logic Synthesis Framework Driven by Artificial Intelligence*. In *IEEE/ACM International Conference on Computer-Aided Design (ICCAD 2019)*.
12. **Hosny, A., Hashemi, S., Shalan, M., & Reda, S.** (2020). *DRiLLS: Deep Reinforcement Learning for Logic Synthesis*. In *25th Asia and South Pacific Design Automation Conference (ASP-DAC 2020)*, pp. 581–586.
13. **Grosnit, A., Malherbe, C., Tutunov, R., Wan, X., Wang, J., & Bou Ammar, H.** (2022). *BOiLS: Bayesian Optimisation for Logic Synthesis*. In *Design, Automation & Test in Europe Conference & Exhibition (DATE 2022)*.
14. **Chowdhury, A. B., Romanelli, M., Tan, B., Karri, R., & Garg, S.** (2024). *Retrieval-Guided Reinforcement Learning for Boolean Circuit Minimization* (ABC-RL). In *International Conference on Learning Representations (ICLR 2024)*.
