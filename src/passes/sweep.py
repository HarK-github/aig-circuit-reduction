"""
sweep.py -- SAT sweeping pass with counterexample reuse (ablation I2).

Identifies functionally equivalent (up to complementation) internal AIG nodes
and merges later topological nodes into earlier representatives, guaranteeing an
acyclic result.

Algorithm:
  1. Compact the input AIG so all nodes are reachable and topologically ordered.
  2. Maintain an extensible 64-bit simulation pool (`SimulationPool`) initialized
     with `n_words` random 64-bit pattern words per primary input.
  3. Rebuild the AIG in topological order:
       * Look up candidate equivalent representatives in the same canonical
         signature bucket.
       * When `reuse_cex=True` (I2), filter candidates against accumulated SAT
         counterexample bits before invoking PySAT.
       * Query an incremental Glucose4 miter over the constructed AIG; on UNSAT
         merge into the earlier representative (rolling back the redundant gate),
         and on SAT (when `reuse_cex=True`) inject the counterexample into the
         simulation pool to split remaining false twins early.

pass_fn signature (shared contract):
    sweep(aig, reuse_cex=True, **kwargs) -> (new_aig, stats_dict)
"""
import sys

from pysat.solvers import Glucose4

from src.core.aig import AIG
from src.core.simulate import SimulationPool


def sweep(aig, reuse_cex=True, n_words=2, seed=0, conflict_limit=None, **kwargs):
    """Run SAT sweeping on `aig` and return `(new_aig, stats)`."""
    old = aig.compact()
    before_ands, before_depth = old.num_ands(), old.depth()

    pool = SimulationPool(len(old.inputs), n_words=n_words, seed=seed)
    new = AIG()
    rep = [0] * len(old.fanins)

    for i, node in enumerate(old.inputs):
        lit = new.add_input(old.input_names[i])
        rep[node] = lit
        pool.register_input(lit >> 1, i)

    buckets = {}

    def _add_to_bucket(new_node):
        _, words, _ = pool.canonical_key(new_node)
        buckets.setdefault(words, []).append(new_node)

    _add_to_bucket(0)
    for node in old.inputs:
        _add_to_bucket(rep[node] >> 1)

    sat_calls = 0
    merges = 0
    cex_hits = 0
    cex_added = 0

    with Glucose4() as solver:
        sat_vars = [1]                  # node 0 -> SAT var 1
        solver.add_clause([-1])         # node 0 is constant FALSE
        next_var = 2
        for node in old.inputs:
            u = rep[node] >> 1
            while len(sat_vars) <= u:
                sat_vars.append(0)
            sat_vars[u] = next_var
            next_var += 1

        def _sat_lit(lit):
            v = sat_vars[lit >> 1]
            return -v if (lit & 1) else v

        def _encode_gate(u):
            nonlocal next_var
            f0, f1 = new.fanins[u]
            v = next_var
            next_var += 1
            while len(sat_vars) <= u:
                sat_vars.append(0)
            sat_vars[u] = v
            a_sat, b_sat = _sat_lit(f0), _sat_lit(f1)
            solver.add_clause([-v, a_sat])
            solver.add_clause([-v, b_sat])
            solver.add_clause([v, -a_sat, -b_sat])

        def _prove_equal(u, cand_node, want_inv):
            """Return True iff `u == (cand_node ^ want_inv)`; False otherwise."""
            nonlocal next_var, sat_calls, cex_added
            sat_calls += 1
            if cand_node == 0:
                assump = sat_vars[u] if not want_inv else -sat_vars[u]
                if conflict_limit is not None:
                    solver.conf_budget(conflict_limit)
                    sat = solver.solve_limited(assumptions=[assump])
                else:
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
                if conflict_limit is not None:
                    solver.conf_budget(conflict_limit)
                    sat = solver.solve_limited(assumptions=[d])
                else:
                    sat = solver.solve(assumptions=[d])

            if sat is None:
                return False
            if not sat:
                return True

            if reuse_cex:
                model_set = set(solver.get_model())
                pool.record_cex(new, sat_vars, model_set)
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
                sat_vars.pop()
                rep[n] = merged_lit
                merges += 1
            else:
                _add_to_bucket(u)
                rep[n] = cand_lit

    for i, o in enumerate(old.outputs):
        new.add_output(rep[o >> 1] ^ (o & 1), old.output_names[i])
    new = new.compact()

    stats = {
        "sat_calls": sat_calls,
        "merges": merges,
        "cex_hits": cex_hits,
        "cex_added": cex_added,
        "reuse_cex": bool(reuse_cex),
        "ands_before": before_ands,
        "ands_after": new.num_ands(),
        "depth_before": before_depth,
        "depth_after": new.depth(),
    }
    return new, stats


def sweep_no_cex(aig, **kwargs):
    """Ablation I2 baseline: SAT sweeping without counterexample reuse."""
    kwargs.pop("reuse_cex", None)
    return sweep(aig, reuse_cex=False, **kwargs)


__all__ = ["sweep", "sweep_no_cex"]


if __name__ == "__main__":
    import argparse
    from src.core.equivalence import verify
    from src.core.parser_aag import read_aag, write_aag

    ap = argparse.ArgumentParser(description="Run SAT sweeping on an .aag file")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--no-reuse-cex", action="store_true", help="Disable I2 counterexample reuse")
    args = ap.parse_args()
    g = read_aag(args.input)
    h, st = sweep(g, reuse_cex=not args.no_reuse_cex)
    print(st)
    ok = verify(g, h)
    print("CEC:", "EQUIVALENT" if ok else "MISMATCH !!!")
    if not ok:
        sys.exit(1)
    write_aag(h, args.output)
