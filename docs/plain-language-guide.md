# How this project works

A plain-language guide to **Search-Based Circuit Reduction**. It walks through every part of the repository: what problem it solves, what each folder does, and what the experiments actually found.

The formal write-up, with formulas and citations, is [`docs/report.md`](report.md). This file is the version you can read first.

**Course:** L304 Artificial Intelligence

**Team:**

| Person | Focus |
|---|---|
| Vedant (ECE) | The circuit transforms: reading AIGER files, balancing, the rewrite database, cut rewriting, the 3-gate example, fetching benchmarks |
| Sujal (DSAI) | The circuit engine and the proofs: the AIG data structure, simulation, the SAT equivalence check, SAT sweeping |
| Tanmay (DSAI) | The search: how a sequence of passes is encoded, scored, and explored |
| Harshit (CSE) | The experiments: the ABC comparison wrapper, the benchmark runner, the plots, the live demo, the report |

---

## 1. The problem, in one picture

A digital circuit computes a Boolean function: given some input bits, it produces some output bits. Engineers want that same function with **fewer gates** (less area) and a **shorter critical path** (less delay).

This project works on one standard way of drawing such a circuit, called an **And-Inverter Graph (AIG)**:

- Every gate is a 2-input AND.
- Any wire may be inverted (a NOT is not a gate; it is a mark on the wire).
- OR, XOR, and the rest are built from AND and NOT. For example, `x OR y` is `NOT (NOT x AND NOT y)`.

Shrinking the graph is done by **passes**. A pass is one rewrite of the circuit. This project has four:

| Pass | What it tries to do |
|---|---|
| `balance` | Make the deepest path shorter, without adding gates |
| `rewrite` | Replace a small patch of gates with a cheaper patch that computes the same thing |
| `rewrite_zero_gain` | Same as rewrite, but also allow a patch that is the same size, because a reshape can unlock a later saving |
| `sweep` | Find two gates that always compute the same bit (or always the opposite bit) and keep only one |

Each pass is safe on its own. The catch is the **order**. Running balance and then rewrite can expose different opportunities than rewrite and then balance. A fixed recipe such as “balance, rewrite, sweep, repeat” can stop at a circuit that a different order would have made smaller. Trying every possible order is impossible: 4 choices, sequences up to length 15.

That ordering problem is the project. The circuit engine is the environment. The contribution is a **search** over orders, with a hard cap on how many orders it may try, and a **proof** after every try that the circuit still computes the same function.

Two words used everywhere:

- **Area** means the number of live AND gates, `num_ands()`.
- **Delay** means logic **depth**: the longest chain of AND gates from an input to an output, `depth()`.

There is no timing library and no power model. Combinational circuits only: no flip-flops.

---

## 2. How a run fits together

```text
benchmarks/*.aag          a circuit saved as text
        |
        v
src/core                  load it, simulate it, prove two versions match
        |
        v
src/passes                apply one named transform and return a new circuit
        |
        v
src/search                try many sequences of those names, under one budget
        |
        v
run_benchmarks.py         do that fairly on the EPFL circuits and write CSVs
plot_results.py           draw the figures in plots/
demo.py                   show one small example and one real circuit, live
```

A pass never edits the caller’s circuit in place and then hopes for the best. Rewriting and sweeping build a **new** graph. Search always starts from a **copy**. If a sequence changes the function, that try is rejected.

---

## 3. The circuit engine (`src/core`)

### 3.1 The graph itself — `src/core/aig.py`

An `AIG` object stores the circuit.

A **node** is either the constant FALSE, a primary input, or an AND gate. Nodes are numbered. Node `0` is the constant FALSE.

A **literal** is how the code names a wire:

```text
literal = 2 * node_id + inversion_bit
```

Even numbers are the node as-is. Odd numbers are the node inverted. So literal `0` is FALSE and literal `1` is TRUE.

`and_gate(a, b)` is the only way to add an AND. Before it stores anything, it applies the obvious simplifications:

- anything AND FALSE is FALSE
- anything AND TRUE is itself
- `x AND x` is `x`
- `x AND NOT x` is FALSE

If the two inputs are out of order, it sorts them. Then it looks the pair up in a table called the **structural hash** (`_strash`). The same pair of wires is never given two different AND nodes. Sharing falls out of that rule.

Every AND’s inputs have smaller node ids than the AND itself. The graph is stored in an order you can walk from inputs to outputs without getting stuck in a loop.

Useful questions the object can answer:

- `num_ands()` — how many AND nodes are actually reachable from an output. Dead gates do not count.
- `depth()` — the level of the deepest output. A gate’s level is one more than the deeper of its two inputs.
- `copy()` — a separate circuit, so a trial cannot damage the original.
- `checkpoint()` / `rollback()` — remember how many nodes exist, try adding gates, then throw those new gates away. Rewrite uses this to ask “what would this replacement cost?” without committing.
- `compact()` — drop unreachable nodes and renumber.

### 3.2 Reading and writing circuits — `src/core/parser_aag.py`

Circuits live as ASCII **AIGER** files (`.aag`). The first line looks like:

```text
aag M I L O A
```

`M` is the maximum variable index, `I` the number of inputs, `L` the number of latches, `O` the number of outputs, `A` the number of AND lines. This parser **rejects latches** (`L > 0`). The rest of the file lists inputs, outputs, and AND lines, then optional names and a comment.

`read_aag(path)` builds an `AIG` by calling `and_gate`, so the simplifications and the structural hash run during the load. The gate count after reading can be **lower** than the `A` in the header. It is never higher. Only gates that reach an output are kept. AND lines may appear in any order in the file; the parser sorts them topologically. Writing uses an iterative walk so a deep circuit does not blow Python’s recursion limit.

The teaching file is `benchmarks/demo_3gate.aag`. It is the function `(a AND b) OR (a AND c)`, stored with 3 AND gates. Rewrite turns it into `a AND (b OR c)`, which needs 2.

### 3.3 Fast simulation — `src/core/simulate.py`

Simulating one input pattern at a time is slow. This simulator runs **64 patterns at once**, packed into one integer. Each bit is one scenario.

Inversion is “flip all 64 bits” with an XOR against a mask. The code does not use Python’s `~` operator for that, because `~` on an integer produces a negative number and would corrupt the bits.

`SimulationPool` keeps a growable set of these signatures. Sweeping uses it as a cheap fingerprint: two gates with different fingerprints cannot be equivalent, so the SAT solver is not asked about them. When the solver later finds a pattern that distinguishes two gates, that pattern can be added to the pool (see ablation I2).

### 3.4 The proof that nothing changed — `src/core/equivalence.py`

`verify(original, optimized)` returns true only when the two circuits compute the same outputs for every possible input.

It does this in two stages.

1. **A quick filter.** Four fixed random blocks of 64 patterns (256 patterns total, seed 12345). If any output already disagrees, the circuits differ and the function returns false immediately.
2. **A SAT miter.** Both circuits are translated into a Boolean formula the SAT solver Glucose4 (from PySAT) understands. The translation is the standard **Tseitin** encoding: each AND `g = a AND b` becomes three clauses, `(g → a)`, `(g → b)`, and `(a AND b → g)`. The two circuits share the same input variables. For each output, the formula asks “can these two bits differ?”. One extra clause says “at least one output differs.”

If the solver says **UNSAT** (no such input exists), the circuits match for every input, not just the random samples. If it says **SAT**, it has found a counterexample and `verify` returns false.

Search treats a failed check as an error (`CecFailed`). A broken sequence is never reported as an improvement.

---

## 4. The four passes (`src/passes`)

Passes are plugins. `src/passes/__init__.py` registers each one with a name and some tags. The search layer only sees the **name**. It does not import the pass’s internals. That split is deliberate: new passes can be added without rewriting the search.

Every pass has the same shape:

```text
pass(aig, **options) -> (new_aig, stats)
```

`stats` includes `sat_calls`, `ands_before`, `ands_after`, `depth_before`, and `depth_after`.

| Name | Tags | Registered function |
|---|---|---|
| `balance` | depth, structural | `balance` |
| `rewrite` | area, rewriting | `rewrite` (accept only a strictly smaller patch) |
| `rewrite_zero_gain` | area, rewriting, zero-gain | `rewrite` with zero-gain allowed |
| `sweep` | area, equivalence, sweeping | `sweep` (counterexample reuse on) |

`sweep_no_cex` exists as a function for the ablation that turns reuse off. It is not a fifth name in the search alphabet.

### 4.1 Balance — `src/passes/balance.py`

Long chains of ANDs are slow even when the function is simple. `x AND y AND z AND w` can be a chain of depth 3 or a balanced tree of depth 2. Balance rebuilds those trees.

It only regroups a chain when doing so cannot change sharing:

- It stops at an inverted wire.
- It stops at a gate that has more than one user.
- Outputs, shared gates, and gates reached through an inversion each start their own tree.

Inside one tree it gathers the leaves, orders them by how early they are ready, and repeatedly ANDs the two earliest. Depth does not go up. Gate count does not go up. Structural hashing can only remove duplicates.

Balance does not call the SAT solver. Its `sat_calls` stay 0. Equivalence of the whole sequence is still checked later by `verify`.

### 4.2 The recipe book — `src/passes/build_db.py` and `rewrite_db.json`

There are 256 Boolean functions of 3 inputs, because 3 inputs have 8 rows and each row can be 0 or 1 (`2^8 = 256`).

`build_db.py` builds a lookup table: for each of those 256 functions, a small AIG that computes it. It grows the table in layers. A new function is “some known function AND some known function,” and inversion is free. The cost of a recipe is the number of **distinct** AND nodes, so a sub-expression used twice is counted once. Up to `K = 4` alternative recipes are kept per function, which gives sharing a chance to show up.

This table is a **good heuristic, not a proof of the cheapest circuit**. Keeping only 4 alternatives can miss a better way to share. A full 4-input library is listed as future work. `rewrite.py` still recovers sharing with the rest of the circuit when it installs a recipe, because `and_gate` hashes identical pairs onto one node.

The table is stored in `rewrite_db.json` so the rewriter does not rebuild it on every run.

### 4.3 Rewrite — `src/passes/rewrite.py`

Rewrite walks the AND nodes in topological order and builds a fresh circuit. At each node it asks: “is there a small neighborhood I can replace with a cheaper recipe?”

A neighborhood is a **cut**: a handful of gates that cover everything flowing into this node. The cut has at most 3 leaves, and the enumerator keeps at most 12 cuts per node, plus the trivial cut that is the node itself.

For a cut it:

1. Simulates the cone on all 8 input combinations and gets an 8-bit truth table.
2. Looks that function up in the database.
3. Estimates **gain** = gates freed − gates the recipe would actually add.

“Gates freed” is the maximum fanout-free cone: gates whose only path to an output goes through the node being replaced. “Gates added” is measured with a dry run (`checkpoint` / `rollback`), so a gate that already exists in the new graph is free.

If the best cut has gain greater than 0, the recipe is used. Otherwise the node is copied unchanged. With `allow_zero_gain=True` (`rewrite_zero_gain`), a gain of 0 is also accepted. That does not shrink this step. It changes the shape so a later pass can shrink.

If the finished graph somehow has **more** ANDs than the input, rewrite throws the result away and returns the original (`stats['reverted'] = True`).

The old graph is never edited in place. A bad gain estimate can only pick a disappointing replacement. It cannot corrupt a shared cone. The real AND count is measured on the result, not taken from the estimate.

### 4.4 Sweep — `src/passes/sweep.py`

Different shapes can still compute the same bit. Sweep looks for those duplicates and merges them.

It compacts the circuit, then rebuilds it from inputs toward outputs.

1. A simulation pool gives every new gate a fingerprint (`n_words = 2`, so 128 random bits per input). A gate and its inverse share a bucket, because “always equal” and “always opposite” are both useful.
2. A new gate is compared only with earlier gates in the same bucket.
3. An incremental Glucose4 solver checks the pair. **UNSAT** means they match, so the new gate is discarded and later users point at the earlier one. **SAT** means they differ.

Merging a **later** node into an **earlier** one is the rule that prevents a loop. The result stays acyclic by construction.

**Counterexample reuse** (`reuse_cex=True`, the normal setting) takes a SAT model that proved two gates differ and adds that pattern to the simulation pool. Other false twins in the same bucket then split by a fingerprint compare, with no extra SAT call. Ablation I2 measures that saving. The merges themselves stay the same; only the number of solver calls changes.

---

## 5. The search (`src/search`)

Search does not look inside a pass. A candidate is a tuple of names, for example:

```text
("balance", "rewrite", "sweep", "rewrite_zero_gain", "balance")
```

### 5.1 Sequences — `src/search/encoding.py`

The alphabet is:

```text
balance, rewrite, rewrite_zero_gain, sweep
```

A fresh random sequence has length 10, 11, 12, 13, 14, or 15, chosen uniformly, then each slot is a uniform random pass.

A **neighbor** is one small edit, chosen uniformly among the edits that are legal:

| Move | Effect |
|---|---|
| `change` | Replace the pass in one position |
| `swap` | Exchange two positions that hold different passes |
| `insert` | Add one pass, unless the sequence is already length 15 |
| `delete` | Remove one pass, unless the sequence is already length 1 |

### 5.2 The score — `src/search/cost.py`

Lower is better.

```text
cost = α * (final ANDs / initial ANDs)
     + β * (final depth / initial depth)
     + γ * runtime in seconds
```

If the initial AND count or depth is 0, the denominator used is 1, so the ratio stays defined.

Published experiments use `α = 1`, `β = 1`, `γ = 0`. Runtime is still recorded. It does not decide which sequence wins, so two machines cannot disagree about the winner just because one is slower. Ablation I4 changes `β` to see whether caring more about depth picks a different circuit.

### 5.3 One evaluation — `src/search/evaluate.py`

`Evaluator` is the referee shared by every method.

- It holds one private copy of the circuit and a budget (30 in the published runs).
- `evaluate(sequence)` spends **one** unit of budget.
- It copies the circuit, runs each named pass, then calls `verify`.
- A failed proof raises `CecFailed`. The budget unit is still spent.
- Asking for another evaluation after the budget is gone raises `BudgetExhausted`.
- It remembers the best score, the best circuit, and a trace row per try: index, cost, best cost so far, ANDs, depth, runtime, SAT calls, and the sequence.

Because every method stops when `remaining` hits 0, “hill climbing used more tries than random” cannot happen. The cap is the fairness rule.

`transfer` in this module reapplies a sequence that was discovered on one circuit to a different circuit, with the same verify step.

### 5.4 The four methods

All four are started from `src/search/run.py` → `run_search(...)`.

**Fixed script** — `baselines.py`, `fixed_search`.

The pattern is `balance`, `rewrite`, `sweep`, repeated. It is evaluated at lengths 10 through 15. That is 6 deterministic tries. There is no randomness. This is the control: “what does a reasonable hand-written recipe already achieve?”

**Random search** — `baselines.py`, `random_search`.

Draw a brand-new sequence, score it, repeat until the budget is gone. No neighbor, no memory, except that the evaluator still keeps the best.

**Hill climbing** — `hill_climb.py`.

Start from a random sequence. Propose one random neighbor. Keep it only when its cost is **strictly** lower. After `patience` proposals in a row that do not improve, throw the current sequence away and start from a new random one. Restarts continue until the budget is gone.

The library default for `patience` is 8. The benchmark script that produced the published tables uses **6**.

**Simulated annealing** — `annealing.py`.

One random start. A better neighbor is always kept. A worse neighbor is kept with probability `exp(-delta / temperature)`, so a small step backward is easy to accept while the temperature is high, and hard to accept once it is low. After each proposal the temperature is multiplied by `cooling`.

The library defaults are `t0 = 1.0`, `cooling = 0.95`, `t_min = 0.001`. The published benchmark script uses a cooler schedule so the search actually settles inside 30 tries: **`t0 = 0.05`, `cooling = 0.85`, `t_min = 0.0001`**, one proposal per temperature. The report explains why: the warmer defaults still accepted more than 93% of uphill moves on the small cost gaps this problem produces, so the search never really cooled.

---

## 6. The experiments

### 6.1 Where the circuits come from — `scripts/fetch_benchmarks.py`

`python scripts/fetch_benchmarks.py` downloads circuits from the [EPFL combinational benchmark suite](https://github.com/lsils/benchmarks) and converts binary `.aig` into ASCII `.aag`. Circuits under about 5,000 AND gates are kept in `benchmarks/`. Larger ones go to `benchmarks/large/` and are not part of the reported tables.

The ten circuits in the study:

| Split | Circuit | Role in the story | Original ANDs / depth |
|---|---|---|---|
| Train | `ctrl` | Control logic, the clearest area win | 174 / 10 |
| Train | `int2float` | Small datapath-style block | 260 / 16 |
| Train | `priority` | Wide logic, where sweeping’s SAT filter matters | 978 / 250 |
| Train | `dec` | A shallow decoder; nothing to remove | 304 / 3 |
| Train | `router` | Depth drops by half | 257 / 54 |
| Hold-out | `cavlc` | Unseen at search time | 693 / 16 |
| Hold-out | `adder` | A ripple-carry adder; local cuts cannot redesign it | 1020 / 255 |
| Hold-out | `i2c` | A transferred sequence beats the fixed script | 1342 / 20 |
| Hold-out | `max` | Area stays put; depth still drops | 2865 / 287 |
| Hold-out | `bar` | Too slow to search directly; evaluated by transfer | 3336 / 12 |

Train circuits are where search is allowed to look. Hold-out circuits test whether a sequence found elsewhere still works. `bar` is special: one equivalence check takes about 4 seconds, so it is not searched directly. The best sequence found on `router` is applied to it unchanged.

### 6.2 The runner — `run_benchmarks.py`

`python run_benchmarks.py` is the experiment. Defaults: budget 30, seeds 0 through 4, the cooler annealing schedule, patience 6.

It writes:

| File | What it is |
|---|---|
| `results.csv` | Main comparison. One row per circuit and method |
| `results/per_seed.csv` | The raw result of every seed |
| `results/transfer.csv` | Sequences learned on the training circuits, replayed on the hold-out circuits |
| `results/ablation_i1.csv` | Zero-gain rewrite on versus off |
| `results/ablation_i2.csv` | Counterexample reuse on versus off |
| `results/ablation_i3.csv` | Searched order versus the fixed script |
| `results/ablation_i4.csv` | The same search with different depth weights |
| `results/traces/*.csv` | Cost after every evaluation, for the convergence plot |

Every stored optimized circuit has `verify(...) == True`. The status column is `CEC = PASS`.

### 6.3 The ABC column — `abc_baseline.py`

[Berkeley ABC](https://github.com/berkeley-abc/abc) is the usual industrial-academic tool for this job. Its `resyn2` script is the external reference. `abc_baseline.py` looks for an `abc` binary, runs `strash; resyn2`, reads the result back, and checks equivalence with the same `verify`.

On the machine used for the reported run, `abc` was **not installed**. The wrapper returns `available=False` and empty numbers. The CSV says the baseline is unavailable. Those cells are not estimates.

### 6.4 The figures — `plot_results.py`

`python plot_results.py` reads the CSVs and writes:

| Figure | What to look at |
|---|---|
| `plots/convergence.png` | Best cost so far versus evaluation number, mean and spread across seeds |
| `plots/reduction_by_method.png` | Percent AND reduction and percent depth reduction, by method and circuit |
| `plots/pareto_area_depth.png` | Area versus depth as `β` changes |
| `plots/ablation_i2_sweep.png` | SAT calls with and without counterexample reuse |

### 6.5 What the numbers say

These are the honest headlines. The full grid is in the report.

**Search beats the fixed script on 4 of the 9 circuits that were searched directly:** `ctrl` (130 ANDs versus 133), `priority` (840 versus 841), `router` (249 versus 250), and `i2c` (1260 versus 1263). The extra gates saved beyond the fixed script are 1 to 3, except that `ctrl`’s overall reduction from the original 174 is large (down to 130, about 25%).

**Random search is competitive.** With only four passes and 30 tries, many sequences reach the same structural endpoint. On `ctrl`, `priority`, `router`, and `i2c`, random search matches or slightly beats the average of hill climbing and annealing. That is a real finding, not a failure of the tables.

**Some circuits do not shrink.** `dec` is already depth 3 and has no 3-input cut worth replacing. `adder` is a ripple-carry adder; a 3-input local rewrite cannot invent a carry-lookahead adder, so it stays at 1020 ANDs and depth 255. `max` loses no ANDs, but depth falls from 287 to 229 (about 20%) because balance can still shorten the path.

**A sequence can transfer.** The best sequence found on `router`, applied unchanged, keeps CEC on all five hold-out circuits and matches the reductions direct search found. On `i2c` the transferred sequence reaches 1260 ANDs, better than the fixed script’s 1263, without any search on `i2c`. On `bar`, every sequence that was tried this way goes from 3336 ANDs to 3141 (about 5.8%).

### 6.6 The four ablations

An ablation turns one knob and reruns, so you can see what that knob was worth.

**I1 — zero-gain rewrites.** One isolated rewrite does not get smaller by accepting a zero-gain move; the gate count is unchanged by definition. Inside a search, allowing those moves helps hill climbing escape a plateau: `ctrl` from 132.20 down to 130.00 ANDs on average, `priority` from 840.40 to 840.20, `router` from 249.60 to 249.20. Annealing on `ctrl` moves from 132.00 to 130.60.

**I2 — counterexample reuse.** The same merges, fewer SAT calls. On `priority`, calls drop from 18,171 to 121 (about 150×) and runtime from about 8.3 seconds to about 0.04 seconds. `dec` is about 79×, `i2c` about 69×, `router` about 48×. Circuits that were already cheap stay cheap.

**I3 — ordering.** This is the main comparison: fixed script versus random, hill climbing, and annealing, same budget, same cost, same seeds. Section 6.5 is the result.

**I4 — how much to care about depth.** `β` is tried at 0, 0.25, 0.5, 1, and 2, with `α` fixed at 1. On all five training circuits, hill climbing and annealing finish on the **same** area/depth corner for every `β`. Balance never adds gates to buy depth, and rewrite and sweep do not spend area to shorten the path. With this particular set of passes there is no tug-of-war at the optimum. The path the search walks still visits more than one area/depth point; the scatter plot shows those.

---

## 7. The live demo and the tests

### `demo.py`

`python demo.py` is the short demonstration.

1. Load `benchmarks/demo_3gate.aag`. Check that rewrite takes it from 3 ANDs to 2. If it does not, the script stops.
2. Load a real benchmark, `benchmarks/ctrl.aag` by default. Run `balance`, `rewrite_zero_gain`, `rewrite`, `sweep`, `balance`. After each pass, print AND count, depth, and whether `verify` passed.
3. Print the overall percent reduction.

`--benchmark` and `--passes` change the second half.

### Tests — `tests/`

`pytest -v` runs 48 tests. They cover the engine contract, each pass, the search moves and the budget, and a few real benchmark files.

| File | What it guards |
|---|---|
| `tests/test_stage_a.py` | The Day-1 promises: literals, constant folding, structural hashing, AIGER round-trip, simulation, and equivalence, including a deliberate inversion-bit fault |
| `tests/test_passes.py` | Balance, rewrite, the database, and sweeping |
| `tests/test_search.py` | Encoding, cost, the evaluator, and the four methods |
| `tests/test_benchmarks.py` | End-to-end behavior on circuits in `benchmarks/` |
| `tests/circuits.py` | Tiny circuits shared by the tests |

---

## 8. Limits, stated plainly

1. **The inversion bit is fragile.** Flipping the wrong least-significant bit changes the function and still looks like a legal graph. That is why every sequence is proved with `verify`, and why a test injects that fault on purpose.
2. **Sweeping could create a loop** if it merged an early gate into a later one. The implementation only merges later into earlier.
3. **Python is the wrong language for huge circuits.** The study stays under about 5,000 AND gates. One check of `bar` (3,336 ANDs) is already about 4 seconds. ABC in C++ does the same class of work in milliseconds.
4. **The rewrites are local.** Three-input cuts and rebalancing do not discover a different adder architecture.
5. **Scope stops at combinational logic.** No flip-flops, no cell library, no power, and no ABC numbers from this host.

Future work called out in the report, and not built here: a real 4-input exact library, technology mapping, SAT proof certificates (DRAT/LRAT), GPU simulation, and sequential circuits.

---

## 9. Commands

From the repository root, with the virtualenv installed from `requirements.txt`:

```bash
pytest -v
python demo.py
python run_benchmarks.py
python plot_results.py
python scripts/fetch_benchmarks.py
python -m src.passes.rewrite in.aag out.aag
python -m src.passes.sweep in.aag out.aag
```

`python -m src.search.run --circuit benchmarks/ctrl.aag --method sa --budget 50 --seed 0` runs one search from the library defaults (the warmer annealing schedule and patience 8), which is **not** the same setting as `run_benchmarks.py`. Use the benchmark script when you want numbers that match the report.

---

## 10. A thirty-second version

The project builds a small, checked Python engine for AND-inverter circuits. Four passes can shrink a circuit or shorten its depth. Because the order of those passes matters, hill climbing and simulated annealing search for a good order under a shared budget of 30 tries, next to a fixed recipe and a random search. After every try, a SAT solver proves the outputs cannot change. On these benchmarks the fixed recipe already captures most of the win, random search is surprisingly close to the smarter searches, a few circuits do not shrink at all, and every number in the tables passed the proof.
