"""
balance.py -- AND-tree balancing pass.

For every "root" node, collect the leaves of its AND super-gate, sort by arrival
level, and repeatedly AND the two earliest literals into a balanced tree.
Collection STOPS at inverted edges and at shared nodes (fanout > 1), so shared
logic is never duplicated. Depth never increases; gate count never increases
(structural hashing / duplicate leaves can only remove gates).

pass_fn signature (shared contract):
    balance(aig, **kwargs) -> (new_aig, stats_dict)       stats includes 'sat_calls'
"""
import heapq

from src.core.aig import AIG


def balance(aig, **kwargs):
    """Balance AND super-gates into minimum-depth trees and return (new_aig, stats)."""
    old = aig.compact()
    refs = old.fanout_counts()
    size = len(old.fanins)
    before_ands, before_depth = old.num_ands(), old.depth()

    # A node is a ROOT (starts its own super-gate) if it is an output, is shared,
    # or is referenced through an inverted edge. Everything else is absorbed.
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
    rep = [0] * size                              # old node -> positive literal in `new`
    for i, n in enumerate(old.inputs):
        rep[n] = new.add_input(old.input_names[i])

    def collect(root):
        """Leaf EDGES (old literals) of the super-gate rooted at `root`."""
        leaves, stack = [], [root]
        while stack:
            n = stack.pop()
            for lit in old.fanins[n]:
                m = lit >> 1
                if (lit & 1) == 0 and old.fanins[m] is not None and not is_root[m]:
                    stack.append(m)               # absorb single-fanout positive AND
                else:
                    leaves.append(lit)
        return leaves

    for n in range(1, size):
        if not is_root[n]:
            continue
        lits = set()
        for lit in collect(n):
            lits.add(rep[lit >> 1] ^ (lit & 1))
        if any((x ^ 1) in lits for x in lits):    # x AND ~x  ->  constant FALSE
            rep[n] = 0
            continue
        heap = [(new.level[x >> 1], x) for x in lits]   # tie-break on literal: deterministic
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

    stats = {
        "sat_calls": 0,
        "ands_before": before_ands, "ands_after": new.num_ands(),
        "depth_before": before_depth, "depth_after": new.depth(),
    }
    return new, stats
