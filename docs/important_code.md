# Key Code Reference — Search-Based Circuit Reduction

## Index
1. [Stage 1 — Verified AIG Core (`src/core/`)](#1-stage-1--verified-aig-core-srccore)
   - [`AIG.and_gate` & `checkpoint`/`rollback` (`aig.py`)](#11-aigand_gate--checkpointrollback-srccoreaigpy)
   - [64-Bit Bit-Parallel Simulator (`simulate.py`)](#12-64-bit-bit-parallel-simulator-srccoresimulatepy)
   - [SAT-Miter Equivalence Checker (`equivalence.py`)](#13-sat-miter-equivalence-checker-srccoreequivalencepy)
2. [Stage 2 — Optimization Passes (`src/passes/`)](#2-stage-2--optimization-passes-srcpasses)
   - [Plugin Pass Registry (`src/passes/__init__.py`)](#21-plugin-pass-registry-srcpasses__init__py)
   - [AND-Tree Balancing (`balance.py`)](#22-and-tree-balancing-srcpassesbalancepy)
   - [DAG-Aware 3-Input Cut Rewriting (`rewrite.py`)](#23-dag-aware-3-input-cut-rewriting-srcpassesrewritepy)
   - [SAT Sweeping & Counterexample Reuse (`sweep.py`)](#24-sat-sweeping--counterexample-reuse-srcpassessweeppy)
3. [Stage 3 — Search Layer (`src/search/`)](#3-stage-3--search-layer-srcsearch)
   - [State Encoding & Moves (`encoding.py`)](#31-state-encoding--moves-srcsearchencodingpy)
   - [Multi-Objective Cost (`cost.py`)](#32-multi-objective-cost-srcsearchcostpy)
   - [Verified Budgeted Evaluator (`evaluate.py`)](#33-verified-budgeted-evaluator-srcsearchevaluatepy)
   - [Hill Climbing & Simulated Annealing (`hill_climb.py`, `annealing.py`)](#34-hill-climbing--simulated-annealing-srcsearchhill_climbpy-srcsearchannealingpy)

---

## 1. Stage 1 — Verified AIG Core (`src/core/`)

### 1.1 `AIG.and_gate` & `checkpoint`/`rollback` (`src/core/aig.py`)
```python
    def and_gate(self, a, b):
        # trivial constant-propagation rules BEFORE canonicalising / strash
        if a == 0 or b == 0:
            return 0
        if a == 1:
            return b
        if b == 1:
            return a
        if a == b:
            return a
        if a == (b ^ 1):
            return 0
        if a > b:
            a, b = b, a
        key = (a, b)
        node = self._strash.get(key)
        if node is None:
            node = len(self.fanins)
            self.fanins.append(key)
            self.level.append(1 + max(self.level[a >> 1], self.level[b >> 1]))
            self._strash[key] = node
        return 2 * node

    def checkpoint(self):
        return len(self.fanins)

    def rollback(self, cp):
        """Remove every AND node created after checkpoint `cp` (ANDs only)."""
        if any(self.fanins[i] is None for i in range(cp, len(self.fanins))):
            raise ValueError("rollback cannot cross non-AND nodes")
        while len(self.fanins) > cp:
            key = self.fanins.pop()
            self.level.pop()
            del self._strash[key]
```

### 1.2 64-Bit Bit-Parallel Simulator (`src/core/simulate.py`)
```python
MASK64 = (1 << 64) - 1


def simulate(aig, input_words):
    """Return vals[node] (64-bit word) for every node, given one word per input."""
    if len(input_words) != len(aig.inputs):
        raise ValueError(
            f"expected {len(aig.inputs)} input words, got {len(input_words)}"
        )
    vals = [0] * len(aig.fanins)
    for node, w in zip(aig.inputs, input_words):
        vals[node] = w & MASK64
    for node, f in enumerate(aig.fanins):
        if f is None:
            continue
        a = vals[f[0] >> 1] ^ (MASK64 if f[0] & 1 else 0)
        b = vals[f[1] >> 1] ^ (MASK64 if f[1] & 1 else 0)
        vals[node] = a & b
    return vals
```

### 1.3 SAT-Miter Equivalence Checker (`src/core/equivalence.py`)
```python
def _encode(aig, solver, input_vars, next_var):
    var = [0] * len(aig.fanins)
    var[0] = next_var
    next_var += 1
    solver.add_clause([-var[0]])                 # constant node is FALSE
    for k, node in enumerate(aig.inputs):
        var[node] = input_vars[k]
    for node, f in enumerate(aig.fanins):
        if f is None:
            continue
        g = next_var
        next_var += 1
        var[node] = g
        a, b = _lit(var, f[0]), _lit(var, f[1])
        solver.add_clause([-g, a])
        solver.add_clause([-g, b])
        solver.add_clause([g, -a, -b])
    return var, next_var


def verify(orig, opt):
    """Return True iff `orig` and `opt` are combinationally equivalent."""
    ...
    with Glucose4() as s:
        var1, next_var = _encode(orig, s, input_vars, next_var)
        var2, next_var = _encode(opt, s, input_vars, next_var)
        diffs = []
        for o1, o2 in zip(orig.outputs, opt.outputs):
            x, y = _lit(var1, o1), _lit(var2, o2)
            d = next_var
            next_var += 1
            s.add_clause([-d, x, y])
            s.add_clause([-d, -x, -y])
            s.add_clause([d, -x, y])
            s.add_clause([d, x, -y])
            diffs.append(d)
        s.add_clause(diffs)
        return not s.solve()                     # UNSAT -> equivalent
```

---

## 2. Stage 2 — Optimization Passes (`src/passes/`)

### 2.1 Plugin Pass Registry (`src/passes/__init__.py`)
```python
PASS_REGISTRY = {}


def register_pass(name, fn=None, *, tags=()):
    """Register an optimization pass plugin with optional tags."""
    def _reg(func):
        PASS_REGISTRY[name] = {"fn": func, "tags": tuple(tags)}
        return func

    return _reg(fn) if fn is not None else _reg


def get_pass(name):
    """Return the pass callable registered under `name`."""
    if name not in PASS_REGISTRY:
        raise KeyError(f"Unknown pass {name!r}; available: {sorted(PASS_REGISTRY)}")
    return PASS_REGISTRY[name]["fn"]
```

### 2.2 AND-Tree Balancing (`src/passes/balance.py`)
```python
        heap = [(new.level[x >> 1], x) for x in lits]   # tie-break on literal: deterministic
        heapq.heapify(heap)
        while len(heap) > 1:
            _, a = heapq.heappop(heap)
            _, b = heapq.heappop(heap)
            c = new.and_gate(a, b)
            heapq.heappush(heap, (new.level[c >> 1], c))
        rep[n] = heap[0][1]
```

### 2.3 DAG-Aware 3-Input Cut Rewriting (`src/passes/rewrite.py`)
```python
        best = None                               # (gain, added, tt, leaf_lits)
        for c in cuts[n]:
            if c == (n,):
                continue
            tt = cone_tt(old, n, c)
            lits = [rep[leaf] for leaf in c] + [0] * (3 - len(c))
            freed = mffc_nodes(old, refs, n, c)
            images = {rep[m] >> 1 for m in freed if m != n}
            added = trial_cost(new, db, tt, lits, images)
            gain = len(freed) - added
            if best is None or gain > best[0] or (gain == best[0] and added < best[1]):
                best = (gain, added, tt, lits)

        if best is not None and (best[0] > 0 or (allow_zero_gain and best[0] == 0)):
            rep[n] = instantiate(new, db, best[2], best[3])
```

### 2.4 SAT Sweeping & Counterexample Reuse (`src/passes/sweep.py`)
```python
            pol_u, words_u, cex_u = pool.canonical_key(u)
            cands = buckets.get(words_u, ())
            merged_lit = None
            for r in cands:
                pol_r, _, cex_r = pool.canonical_key(r)
                if reuse_cex and cex_u != cex_r:
                    cex_hits += 1
                    continue
                want_inv = pol_u != pol_r
                if _prove_equal(u, r, want_inv):
                    merged_lit = (2 * r) ^ (1 if want_inv else 0) ^ (cand_lit & 1)
                    break
                pol_u, words_u, cex_u = pool.canonical_key(u)

            if merged_lit is not None:
                new.rollback(cp)
                pool.pop_last()
```

---

## 3. Stage 3 — Search Layer (`src/search/`)

### 3.1 State Encoding & Moves (`src/search/encoding.py`)
```python
DEFAULT_ALPHABET = ("balance", "rewrite", "rewrite_zero_gain", "sweep")


def random_state(rng, alphabet, min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    """Draw a pass sequence with length uniformly chosen in [min_len, max_len]."""
    names = _alphabet(alphabet)
    if min_len < MIN_LEN or max_len > MAX_LEN or min_len > max_len:
        raise ValueError(
            "length bounds must satisfy %d <= min_len <= max_len <= %d" % (MIN_LEN, MAX_LEN)
        )
    length = rng.randint(min_len, max_len)
    return tuple(names[rng.randrange(len(names))] for _ in range(length))
```

### 3.2 Multi-Objective Cost (`src/search/cost.py`)
```python
@dataclass(frozen=True)
class CostWeights:
    alpha: float = 1.0
    beta: float = 1.0
    gamma: float = 0.0


def sequence_cost(initial_ands, initial_depth, final_ands, final_depth, runtime, weights):
    """Return the weighted cost. A zero initial AND count or depth uses denominator 1."""
    and_ratio = final_ands / max(initial_ands, 1)
    depth_ratio = final_depth / max(initial_depth, 1)
    return weights.alpha * and_ratio + weights.beta * depth_ratio + weights.gamma * runtime
```

### 3.3 Verified Budgeted Evaluator (`src/search/evaluate.py`)
```python
        work = self.circuit.copy()
        sat_calls = 0
        started = time.perf_counter()
        for name in sequence:
            work, stats = self.apply_pass(name, work)
            if stats:
                sat_calls += int(stats.get("sat_calls", 0))
        runtime = time.perf_counter() - started
        sat_calls += 1  # the CEC call below
        equivalent = self.verify_fn(self.circuit, work)
        self.n_evals += 1
        if not equivalent:
            raise CecFailed(sequence)
```

### 3.4 Hill Climbing & Simulated Annealing (`src/search/hill_climb.py`, `src/search/annealing.py`)
```python
# Hill Climbing with random restarts
        while evaluator.remaining > 0 and stale < patience:
            proposal = evaluator.evaluate(
                random_neighbor(current.sequence, rng, alphabet, max_len=max_len)
            )
            improved = proposal.cost < current.cost
            tied = accept_equal and proposal.cost == current.cost
            if improved or tied:
                current = proposal
                stale = 0
            else:
                stale += 1
```

```python
# Simulated Annealing (geometric cooling)
        for _ in range(steps_per_temp):
            if evaluator.remaining <= 0:
                break
            proposal = evaluator.evaluate(
                random_neighbor(current.sequence, rng, alphabet, max_len=max_len)
            )
            delta = proposal.cost - current.cost
            if delta <= 0 or rng.random() < math.exp(-delta / temperature):
                current = proposal
        temperature *= cooling
```
