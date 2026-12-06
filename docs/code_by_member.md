# Code Reference by Team Member

## Vedant (ECE) — Logic Synthesis & AIGER I/O

### `src/core/parser_aag.py`
```python
def parse_aag(text):
    lines = [ln.strip() for ln in text.splitlines()]
    if not lines or not lines[0].startswith("aag"):
        raise ValueError("not an ASCII AIGER file (missing 'aag' header)")
    head = lines[0].split()
    if len(head) != 6 or head[0] != "aag":
        raise ValueError("bad header, expected: aag M I L O A")
    M, I, L, O, A = (int(x) for x in head[1:])
    if L != 0:
        raise ValueError("sequential circuits (latches) are not supported")
    if M < I + A:
        raise ValueError(f"header M ({M}) < I + A ({I + A})")
    need = 1 + I + L + O + A
    if len(lines) < need:
        raise ValueError("file truncated: expected %d body lines" % (need - 1))

    pos = 1
    in_lits = [_parse_single_lit(lines[pos + k], "input") for k in range(I)]
    pos += I
    out_lits = [_parse_single_lit(lines[pos + k], "output") for k in range(O)]
    pos += O

    in_vars = set()
    for lit in in_lits:
        if lit & 1 or lit == 0 or (lit >> 1) > M:
            raise ValueError("bad input literal %d" % lit)
        if (lit >> 1) in in_vars:
            raise ValueError("duplicate input variable %d" % (lit >> 1))
        in_vars.add(lit >> 1)

    ands = {}
    for k in range(A):
        parts = lines[pos + k].split()
        if len(parts) != 3:
            raise ValueError("bad AND line: %r" % lines[pos + k])
        lhs, r0, r1 = (int(x) for x in parts)
        if lhs == 0 or (lhs & 1) or (lhs >> 1) > M:
            raise ValueError("bad AND output literal: %d" % lhs)
        v = lhs >> 1
        if v in in_vars:
            raise ValueError("AND variable %d collides with input" % v)
        if v in ands:
            raise ValueError("duplicate AND definition for variable %d" % v)
        ands[v] = (r0, r1)
    pos += A

    aig = AIG()
    varlit = {0: 0}
    for k, lit in enumerate(in_lits):
        varlit[lit >> 1] = aig.add_input(None)

    def build(var):
        stack = [var]
        visiting = set()
        while stack:
            v = stack[-1]
            if v in varlit:
                stack.pop()
                visiting.discard(v)
                continue
            if v not in ands:
                raise ValueError("literal refers to undefined variable %d" % v)
            r0, r1 = ands[v]
            pending = [x >> 1 for x in (r0, r1) if (x >> 1) not in varlit]
            if pending:
                if any(p in visiting for p in pending):
                    raise ValueError("combinational cycle through variable %d" % v)
                visiting.add(v)
                stack.extend(pending)
            else:
                varlit[v] = aig.and_gate(varlit[r0 >> 1] ^ (r0 & 1),
                                         varlit[r1 >> 1] ^ (r1 & 1))
                stack.pop()
                visiting.discard(v)

    for k, lit in enumerate(out_lits):
        build(lit >> 1)
        aig.add_output(varlit[lit >> 1] ^ (lit & 1), None)
    return aig
```

### `src/passes/balance.py`
```python
def balance(aig, **kwargs):
    old = aig.compact()
    refs = old.fanout_counts()
    size = len(old.fanins)
    before_ands, before_depth = old.num_ands(), old.depth()

    inv_ref = [False] * size
    out_ref = [False] * size
    for n, f in enumerate(old.fanins):
        if f is not None:
            for lit in f:
                if lit & 1:
                    inv_ref[lit >> 1] = True
    for o in old.outputs:
        out_ref[o >> 1] = True
        if o & 1:
            inv_ref[o >> 1] = True
    is_root = [old.fanins[n] is not None and (refs[n] != 1 or inv_ref[n] or out_ref[n])
               for n in range(size)]

    new = AIG()
    rep = [0] * size
    for i, n in enumerate(old.inputs):
        rep[n] = new.add_input(old.input_names[i])

    def collect(root):
        leaves, stack = [], [root]
        while stack:
            n = stack.pop()
            for lit in old.fanins[n]:
                m = lit >> 1
                if (lit & 1) == 0 and old.fanins[m] is not None and not is_root[m]:
                    stack.append(m)
                else:
                    leaves.append(lit)
        return leaves

    for n in range(1, size):
        if not is_root[n]:
            continue
        lits = set()
        for lit in collect(n):
            lits.add(rep[lit >> 1] ^ (lit & 1))
        if any((x ^ 1) in lits for x in lits):
            rep[n] = 0
            continue
        heap = [(new.level[x >> 1], x) for x in lits]
        heapq.heapify(heap)
        while len(heap) > 1:
            _, a = heapq.heappop(heap)
            _, b = heapq.heappop(heap)
            c = new.and_gate(a, b)
            heapq.heappush(heap, (new.level[c >> 1], c))
        rep[n] = heap[0][1]

    for i, o in enumerate(old.outputs):
        new.add_output(rep[o >> 1] ^ (o & 1), old.output_names[i])
    new = new.compact()
    return new, {
        "sat_calls": 0,
        "ands_before": before_ands, "ands_after": new.num_ands(),
        "depth_before": before_depth, "depth_after": new.depth(),
    }
```

### `src/passes/build_db.py`
```python
def build(k_alternatives=K_ALTERNATIVES):
    impl = []
    alts = [[] for _ in range(256)]

    def canon(f):
        return min(f, f ^ FULL)

    def add(f, nodeset, entry):
        lst = alts[f]
        if any(ns == nodeset for _, ns, _ in lst):
            return None
        if len(lst) >= k_alternatives and len(nodeset) >= lst[-1][0]:
            return None
        impl.append(entry)
        lst.append((len(nodeset), nodeset, len(impl) - 1))
        lst.sort(key=lambda x: x[0])
        del lst[k_alternatives:]
        return len(impl) - 1

    empty = frozenset()
    add(0x00, empty, ["const", 0])
    add(FULL, empty, ["const", 1])
    for i, t in enumerate(VAR_TT):
        vid = add(t, empty, ["var", i])
        add(t ^ FULL, empty, ["not", vid])

    changed = True
    while changed:
        changed = False
        known = [f for f in range(256) if alts[f]]
        for a in known:
            for b in known:
                if b < a:
                    continue
                g = a & b
                ng = g ^ FULL
                cg = canon(g)
                for _, sa, ia in list(alts[a]):
                    for _, sb, ib in list(alts[b]):
                        s = sa | sb | {cg}
                        gid = add(g, s, ["and", ia, ib])
                        if gid is not None:
                            changed = True
                            add(ng, s, ["not", gid])

    top = [alts[f][0][2] for f in range(256)]
    cost = [alts[f][0][0] for f in range(256)]
    return {"cost": cost, "top": top, "impl": impl}
```

### `src/passes/rewrite.py`
```python
def rewrite(aig, allow_zero_gain=False, max_cuts=12, **kwargs):
    db = get_db()
    old = aig.compact()
    before_ands, before_depth = old.num_ands(), old.depth()
    refs = old.fanout_counts()
    cuts = enumerate_cuts(old, 3, max_cuts)

    new = AIG()
    rep = [0] * len(old.fanins)
    for i, n in enumerate(old.inputs):
        rep[n] = new.add_input(old.input_names[i])

    n_rewrites = n_zero = 0
    for n in range(1, len(old.fanins)):
        f = old.fanins[n]
        if f is None:
            continue

        best = None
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
            if best[0] > 0:
                n_rewrites += 1
            else:
                n_zero += 1
        else:
            rep[n] = new.and_gate(rep[f[0] >> 1] ^ (f[0] & 1), rep[f[1] >> 1] ^ (f[1] & 1))

    for i, o in enumerate(old.outputs):
        new.add_output(rep[o >> 1] ^ (o & 1), old.output_names[i])
    new = new.compact()

    reverted = new.num_ands() > before_ands
    result = old if reverted else new
    return result, {
        "sat_calls": 0,
        "ands_before": before_ands, "ands_after": result.num_ands(),
        "depth_before": before_depth, "depth_after": result.depth(),
        "rewrites": n_rewrites, "zero_gain_moves": n_zero, "reverted": reverted,
    }


def rewrite_zero_gain(aig, **kwargs):
    kwargs.pop("allow_zero_gain", None)
    return rewrite(aig, allow_zero_gain=True, **kwargs)
```

---

## Sujal (DSAI) — Core Verified AIG Engine & SAT Sweeping

### `src/core/aig.py`
```python
class AIG:
    def __init__(self):
        self.fanins = [None]
        self.level = [0]
        self.inputs = []
        self.input_names = []
        self.outputs = []
        self.output_names = []
        self._strash = {}

    def add_input(self, name=None):
        node = len(self.fanins)
        self.fanins.append(None)
        self.level.append(0)
        self.inputs.append(node)
        self.input_names.append(name)
        return 2 * node

    def add_output(self, lit, name=None):
        self.outputs.append(lit)
        self.output_names.append(name)

    def and_gate(self, a, b):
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
        if any(self.fanins[i] is None for i in range(cp, len(self.fanins))):
            raise ValueError("rollback cannot cross non-AND nodes")
        while len(self.fanins) > cp:
            key = self.fanins.pop()
            self.level.pop()
            del self._strash[key]
```

### `src/core/simulate.py`
```python
MASK64 = (1 << 64) - 1


def simulate(aig, input_words):
    if len(input_words) != len(aig.inputs):
        raise ValueError(f"expected {len(aig.inputs)} input words, got {len(input_words)}")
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


class SimulationPool:
    def __init__(self, n_inputs, n_words=2, seed=0):
        rng = random.Random(seed)
        self.n_inputs = n_inputs
        self.n_words = n_words
        self.word_vecs = [random_words(n_inputs, rng) for _ in range(n_words)]
        self.sigs = [[0] * n_words]
        self.cex_sigs = [0]
        self.cex_len = 0

    def register_and(self, node_id, lit0, lit1):
        self._ensure_slot(node_id)
        v0, v1 = self.sigs[lit0 >> 1], self.sigs[lit1 >> 1]
        m0 = MASK64 if (lit0 & 1) else 0
        m1 = MASK64 if (lit1 & 1) else 0
        self.sigs[node_id] = [(v0[j] ^ m0) & (v1[j] ^ m1) for j in range(self.n_words)]
        if self.cex_len:
            cex_mask = (1 << self.cex_len) - 1
            c0 = self.cex_sigs[lit0 >> 1] ^ (cex_mask if (lit0 & 1) else 0)
            c1 = self.cex_sigs[lit1 >> 1] ^ (cex_mask if (lit1 & 1) else 0)
            self.cex_sigs[node_id] = c0 & c1
        else:
            self.cex_sigs[node_id] = 0

    def canonical_key(self, node_id):
        sig = self.sigs[node_id]
        inv = bool(sig[0] & 1)
        if inv:
            words = tuple(w ^ MASK64 for w in sig)
            cex = self.cex_sigs[node_id] ^ ((1 << self.cex_len) - 1) if self.cex_len else 0
        else:
            words = tuple(sig)
            cex = self.cex_sigs[node_id]
        return inv, words, cex
```

### `src/core/equivalence.py`
```python
def _encode(aig, solver, input_vars, next_var):
    var = [0] * len(aig.fanins)
    var[0] = next_var
    next_var += 1
    solver.add_clause([-var[0]])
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
    if len(orig.inputs) != len(opt.inputs) or len(orig.outputs) != len(opt.outputs):
        return False
    if not orig.outputs:
        return True
    n_in = len(orig.inputs)
    input_vars = list(range(1, n_in + 1))
    next_var = n_in + 1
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
        return not s.solve()
```

### `src/passes/sweep.py`
```python
        def _prove_equal(u, cand_node, want_inv):
            nonlocal next_var, sat_calls, cex_added
            sat_calls += 1
            if cand_node == 0:
                assump = sat_vars[u] if not want_inv else -sat_vars[u]
                sat = solver.solve(assumptions=[assump])
            else:
                x = sat_vars[u]
                y = -sat_vars[cand_node] if want_inv else sat_vars[cand_node]
                d = next_var
                next_var += 1
                solver.add_clause([-d, x, y])
                solver.add_clause([-d, -x, -y])
                solver.add_clause([d, -x, y])
                solver.add_clause([d, x, -y])
                sat = solver.solve(assumptions=[d])
            if not sat:
                return True
            if reuse_cex:
                pool.record_cex(new, sat_vars, set(solver.get_model()))
                cex_added += 1
            return False

        for n in range(1, len(old.fanins)):
            f = old.fanins[n]
            if f is None:
                continue
            a = rep[f[0] >> 1] ^ (f[0] & 1)
            b = rep[f[1] >> 1] ^ (f[1] & 1)
            cp = new.checkpoint()
            cand_lit = new.and_gate(a, b)
            if new.size() == cp:
                rep[n] = cand_lit
                continue
            u = cand_lit >> 1
            pool.register_and(u, a, b)
            _encode_gate(u)
            pol_u, words_u, cex_u = pool.canonical_key(u)
            merged_lit = None
            for r in buckets.get(words_u, ()):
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

## Tanmay (DSAI) — Search & Optimization Layer (`src/search/`)

### `src/search/encoding.py`
```python
DEFAULT_ALPHABET = ("balance", "rewrite", "rewrite_zero_gain", "sweep")


def random_state(rng, alphabet, min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    names = _alphabet(alphabet)
    length = rng.randint(min_len, max_len)
    return tuple(names[rng.randrange(len(names))] for _ in range(length))


def change(state, index, new_pass):
    updated = list(state)
    updated[index] = new_pass
    return tuple(updated)


def swap(state, i, j):
    updated = list(state)
    updated[i], updated[j] = updated[j], updated[i]
    return tuple(updated)


def insert(state, index, new_pass, max_len=MAX_LEN):
    updated = list(state)
    updated.insert(index, new_pass)
    return tuple(updated)


def delete(state, index, min_len=MIN_LEN):
    updated = list(state)
    del updated[index]
    return tuple(updated)
```

### `src/search/cost.py`
```python
@dataclass(frozen=True)
class CostWeights:
    alpha: float = 1.0
    beta: float = 1.0
    gamma: float = 0.0


def sequence_cost(initial_ands, initial_depth, final_ands, final_depth, runtime, weights):
    and_ratio = final_ands / max(initial_ands, 1)
    depth_ratio = final_depth / max(initial_depth, 1)
    return weights.alpha * and_ratio + weights.beta * depth_ratio + weights.gamma * runtime
```

### `src/search/evaluate.py`
```python
class Evaluator:
    def evaluate(self, sequence):
        if self.n_evals >= self.budget:
            raise BudgetExhausted("evaluation budget %d exhausted" % self.budget)
        sequence = tuple(sequence)
        work = self.circuit.copy()
        sat_calls = 0
        started = time.perf_counter()
        for name in sequence:
            work, stats = self.apply_pass(name, work)
            if stats:
                sat_calls += int(stats.get("sat_calls", 0))
        runtime = time.perf_counter() - started
        sat_calls += 1
        equivalent = self.verify_fn(self.circuit, work)
        self.n_evals += 1
        if not equivalent:
            raise CecFailed(sequence)
        ands, depth = work.num_ands(), work.depth()
        cost = sequence_cost(self.initial_ands, self.initial_depth, ands, depth, runtime, self.weights)
        incumbent = cost if self.best is None else min(self.best.cost, cost)
        record = EvalRecord(self.n_evals, cost, incumbent, ands, depth, runtime, sat_calls, sequence)
        self.trace.append(record)
        if self.best is None or cost < self.best.cost:
            self.best = record
            self.best_aig = work
        return record
```

### `src/search/baselines.py`
```python
FIXED_SCRIPT_PATTERN = ("balance", "rewrite", "sweep")


def fixed_search(evaluator, pattern=DEFAULT_ALPHABET, min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    for length in range(min_len, max_len + 1):
        if evaluator.remaining <= 0:
            break
        evaluator.evaluate(fixed_sequence(length, pattern))
    return evaluator.best


def random_search(evaluator, rng, alphabet, min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    while evaluator.remaining > 0:
        evaluator.evaluate(random_state(rng, alphabet, min_len=min_len, max_len=max_len))
    return evaluator.best
```

### `src/search/hill_climb.py`
```python
def hill_climb(evaluator, rng, alphabet, patience=8, accept_equal=False,
               min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    while evaluator.remaining > 0:
        current = evaluator.evaluate(random_state(rng, alphabet, min_len=min_len, max_len=max_len))
        stale = 0
        while evaluator.remaining > 0 and stale < patience:
            proposal = evaluator.evaluate(random_neighbor(current.sequence, rng, alphabet, max_len=max_len))
            improved = proposal.cost < current.cost
            tied = accept_equal and proposal.cost == current.cost
            if improved or tied:
                current = proposal
                stale = 0
            else:
                stale += 1
    return evaluator.best
```

### `src/search/annealing.py`
```python
def simulated_annealing(evaluator, rng, alphabet, t0=1.0, cooling=0.95, t_min=1e-3,
                        steps_per_temp=1, min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    if evaluator.remaining <= 0:
        return evaluator.best
    current = evaluator.evaluate(random_state(rng, alphabet, min_len=min_len, max_len=max_len))
    temperature = t0
    while evaluator.remaining > 0 and temperature > t_min:
        for _ in range(steps_per_temp):
            if evaluator.remaining <= 0:
                break
            proposal = evaluator.evaluate(random_neighbor(current.sequence, rng, alphabet, max_len=max_len))
            delta = proposal.cost - current.cost
            if delta <= 0 or rng.random() < math.exp(-delta / temperature):
                current = proposal
        temperature *= cooling
    return evaluator.best
```

---

## Harshit (CSE) — Plugin Registry, ABC Baseline, Demo & Benchmark Evaluation

### `src/passes/__init__.py`
```python
PASS_REGISTRY = {}


def register_pass(name, fn=None, *, tags=()):
    def _reg(func):
        PASS_REGISTRY[name] = {"fn": func, "tags": tuple(tags)}
        return func
    return _reg(fn) if fn is not None else _reg


def get_pass(name):
    if name not in PASS_REGISTRY:
        raise KeyError(f"Unknown pass {name!r}; available: {sorted(PASS_REGISTRY)}")
    return PASS_REGISTRY[name]["fn"]


def list_passes(tag=None):
    if tag is None:
        return sorted(PASS_REGISTRY)
    return sorted(k for k, v in PASS_REGISTRY.items() if tag in v["tags"])


register_pass("balance", balance, tags=("depth", "structural"))
register_pass("rewrite", rewrite, tags=("area", "rewriting"))
register_pass("rewrite_zero_gain", rewrite_zero_gain, tags=("area", "rewriting", "zero-gain"))
register_pass("sweep", sweep, tags=("area", "sat"))
```

### `abc_baseline.py`
```python
def run_resyn2(aig, abc_bin=None, timeout=60):
    exe = find_abc(abc_bin)
    if exe is None:
        return AbcResult(available=False, ands=None, depth=None, runtime=None,
                         cec_ok=None, status="UNAVAILABLE (abc binary not found)")
    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = os.path.join(tmpdir, "in.aag")
        out_path = os.path.join(tmpdir, "out.aag")
        write_aag(aig, in_path)
        cmd_str = f'read "{in_path}"; strash; resyn2; write_aiger -a "{out_path}"; print_stats'
        t0 = time.perf_counter()
        proc = subprocess.run([exe, "-c", cmd_str], capture_output=True, text=True, timeout=timeout)
        dt = time.perf_counter() - t0
        if proc.returncode == 0 and os.path.exists(out_path):
            opt = read_aag(out_path)
            cec_ok = verify(aig, opt)
            return AbcResult(True, opt.num_ands(), opt.depth(), dt, cec_ok,
                             "PASS" if cec_ok else "CEC_FAIL")
```

### `demo.py`
```python
def run_step(label, fn, orig, cur):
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
    demo_path = os.path.join(ROOT, "benchmarks", "demo_3gate.aag")
    g3 = read_aag(demo_path)
    g3_opt = run_step("rewrite", get_pass("rewrite"), g3, g3)
    gb = read_aag(args.benchmark)
    cur = gb
    for pass_name in args.passes:
        cur = run_step(pass_name, get_pass(pass_name), gb, cur)
```
