"""
rewrite.py -- DAG-aware 3-input cut rewriting (ablation I1).

Walks the AIG in topological order and rebuilds it into a fresh AIG. For every AND node n:
  1. enumerate the k-feasible cuts (k <= 3 leaves),
  2. compute the 8-bit truth table of n's cone over the cut leaves (by simulation),
  3. look the function up in the 3-input database (build_db.py),
  4. gain = gates_freed - gates_added, where
       gates_freed = size of n's maximum fanout-free cone w.r.t. the cut (nodes whose
                     only fanout path leads through n; uses fanout counts of the OLD graph),
       gates_added = AND gates the database implementation really costs in the new graph:
                     newly created ones, plus re-used images of gates this rewrite would
                     free (re-use keeps them alive); logic that already exists and stays
                     alive anyway is free (structural hashing),
  5. take the best cut if gain > 0  (or gain >= 0 when allow_zero_gain=True: ablation I1).
     Otherwise copy the node unchanged.
Finally dead nodes are dropped and, as a safety net, if the result has MORE ANDs than the
input the original is returned (stats['reverted'] = True).

Why the old graph is never edited in place: the new graph is built from scratch, so a shared
cone can never be corrupted by a wrong fanout count -- a wrong count only affects the gain
ESTIMATE, never functional correctness.

Known approximation: the estimate may count a node already present in the new graph as free
even though it ends up dead; the final AND count is always measured, never estimated.

pass_fn signature (shared contract):
    rewrite(aig, allow_zero_gain=False, **kwargs)  -> (new_aig, stats)    gain > 0
    rewrite_zero_gain(aig, **kwargs)               -> (new_aig, stats)    gain >= 0   (I1)
"""
import sys

from src.core.aig import AIG
from src.passes.build_db import FULL, VAR_TT, get_db


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def enumerate_cuts(g, k=3, max_cuts=12):
    """cuts[node] = list of leaf tuples (sorted node ids); the trivial cut (node,) is last."""
    cuts = [None] * len(g.fanins)
    cuts[0] = [()]
    for n in range(1, len(g.fanins)):
        f = g.fanins[n]
        if f is None:
            cuts[n] = [(n,)]
            continue
        a, b = f[0] >> 1, f[1] >> 1
        found = set()
        for c0 in cuts[a]:
            for c1 in cuts[b]:
                u = tuple(sorted(set(c0) | set(c1)))
                if len(u) <= k:
                    found.add(u)
        lst = sorted(found, key=lambda c: (len(c), c))[:max_cuts]
        lst.append((n,))
        cuts[n] = lst
    return cuts


def cone_tt(g, n, leaves):
    """8-bit truth table of node n as a function of the cut leaves (leaf i -> VAR_TT[i])."""
    memo = {0: 0}
    for i, leaf in enumerate(leaves):
        memo[leaf] = VAR_TT[i]

    stack = [n]
    while stack:
        node = stack[-1]
        if node in memo:
            stack.pop()
            continue
        f0, f1 = g.fanins[node]
        n0, n1 = f0 >> 1, f1 >> 1
        if n0 not in memo:
            stack.append(n0)
        elif n1 not in memo:
            stack.append(n1)
        else:
            v0 = memo[n0] ^ (FULL if f0 & 1 else 0)
            v1 = memo[n1] ^ (FULL if f1 & 1 else 0)
            memo[node] = v0 & v1
            stack.pop()
    return memo[n]


def mffc_nodes(g, refs, n, leaves):
    """Gates freed if n is replaced: n plus every cone node whose fanouts all lead into n."""
    leafset = set(leaves)
    dec = {}
    freed = [n]
    stack = [n]
    while stack:
        x = stack.pop()
        for lit in g.fanins[x]:
            m = lit >> 1
            if m == 0 or g.fanins[m] is None or m in leafset:
                continue
            r = dec.get(m, refs[m]) - 1
            dec[m] = r
            if r == 0:
                freed.append(m)
                stack.append(m)
    return freed


def mffc_size(g, refs, n, leaves):
    return len(mffc_nodes(g, refs, n, leaves))


def trial_cost(new, db, tt, lits, freed_images):
    """
    Dry-run: how many AND gates does implementing `tt` on `lits` really cost in `new`?
    A gate counts if it is newly created OR if it is the image of a gate this rewrite
    would free (re-using it keeps it alive, so it is not a saving). Gates that already
    exist and stay alive anyway are free. The trial is rolled back before returning.
    """
    cp = new.checkpoint()
    out = instantiate(new, db, tt, lits)
    leaf_nodes = {l >> 1 for l in lits}
    added, seen, stack = 0, set(), [out >> 1]
    while stack:
        x = stack.pop()
        if x in seen or x in leaf_nodes or new.fanins[x] is None:
            continue
        seen.add(x)
        if x >= cp or x in freed_images:
            added += 1
            stack.extend(l >> 1 for l in new.fanins[x])
    new.rollback(cp)
    return added


def instantiate(g, db, tt, leaf_lits):
    """Build the database implementation of `tt` in AIG g on the given leaf literals."""
    impl = db["impl"]
    memo = {}
    root = db["top"][tt]
    stack = [root]
    while stack:
        i = stack[-1]
        if i in memo:
            stack.pop()
            continue
        r = impl[i]
        kind = r[0]
        if kind == "const":
            memo[i] = r[1]
            stack.pop()
        elif kind == "var":
            memo[i] = leaf_lits[r[1]]
            stack.pop()
        elif kind == "not":
            if r[1] not in memo:
                stack.append(r[1])
            else:
                memo[i] = memo[r[1]] ^ 1
                stack.pop()
        else:
            if r[1] not in memo:
                stack.append(r[1])
            elif r[2] not in memo:
                stack.append(r[2])
            else:
                memo[i] = g.and_gate(memo[r[1]], memo[r[2]])
                stack.pop()
    return memo[root]


# ---------------------------------------------------------------------------
# the pass
# ---------------------------------------------------------------------------
def rewrite(aig, allow_zero_gain=False, max_cuts=12, **kwargs):
    """Run DAG-aware 3-input cut rewriting on `aig` and return (new_aig, stats)."""
    db = get_db()
    old = aig.compact()
    before_ands, before_depth = old.num_ands(), old.depth()
    refs = old.fanout_counts()
    cuts = enumerate_cuts(old, 3, max_cuts)

    new = AIG()
    rep = [0] * len(old.fanins)                   # old node -> positive literal in `new`
    for i, n in enumerate(old.inputs):
        rep[n] = new.add_input(old.input_names[i])

    n_rewrites = n_zero = 0
    for n in range(1, len(old.fanins)):
        f = old.fanins[n]
        if f is None:
            continue

        best = None                               # (gain, added, tt, leaf_lits)
        for c in cuts[n]:
            if c == (n,):
                continue
            tt = cone_tt(old, n, c)
            lits = [rep[leaf] for leaf in c] + [0] * (3 - len(c))   # missing vars -> const 0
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

    reverted = new.num_ands() > before_ands       # safety net: never return a bigger circuit
    result = old if reverted else new
    stats = {
        "sat_calls": 0,
        "ands_before": before_ands, "ands_after": result.num_ands(),
        "depth_before": before_depth, "depth_after": result.depth(),
        "rewrites": n_rewrites, "zero_gain_moves": n_zero, "reverted": reverted,
    }
    return result, stats


def rewrite_zero_gain(aig, **kwargs):
    """Improvement I1: also accept gain == 0 replacements (can unlock later gains)."""
    kwargs.pop("allow_zero_gain", None)
    return rewrite(aig, allow_zero_gain=True, **kwargs)


if __name__ == "__main__":
    import argparse
    from src.core.equivalence import verify
    from src.core.parser_aag import read_aag, write_aag

    ap = argparse.ArgumentParser(description="Run one rewrite pass on an .aag file")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--zero-gain", action="store_true")
    args = ap.parse_args()
    g = read_aag(args.input)
    h, st = rewrite(g, allow_zero_gain=args.zero_gain)
    print(st)
    ok = verify(g, h)
    print("CEC:", "EQUIVALENT" if ok else "MISMATCH !!!")
    if not ok:
        sys.exit(1)
    write_aag(h, args.output)
