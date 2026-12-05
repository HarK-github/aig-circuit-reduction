"""
simulate.py -- 64-bit bit-parallel AIG simulator.               [Harshit Kandpal]

Edge inversion is XOR with a 64-bit mask; never Python's `~`
(which yields negative two's-complement integers).
"""
import random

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


def lit_value(vals, lit):
    """Return the 64-bit simulation word for a literal (applying inversion bit)."""
    return vals[lit >> 1] ^ (MASK64 if lit & 1 else 0)


def output_words(aig, input_words):
    """Simulate `aig` and return the list of 64-bit output words."""
    vals = simulate(aig, input_words)
    return [lit_value(vals, o) for o in aig.outputs]


def random_words(k, rng=None):
    """Return `k` random 64-bit simulation words."""
    rng = rng or random.Random(0)
    return [rng.getrandbits(64) for _ in range(k)]


class SimulationPool:
    """Extensible 64-bit signature + SAT counterexample pool for SAT sweeping (I2)."""

    def __init__(self, n_inputs, n_words=2, seed=0):
        if n_words < 1:
            raise ValueError("n_words must be >= 1")
        rng = random.Random(seed)
        self.n_inputs = n_inputs
        self.n_words = n_words
        self.word_vecs = [random_words(n_inputs, rng) for _ in range(n_words)]
        self.sigs = [[0] * n_words]      # node 0 -> constant FALSE
        self.cex_sigs = [0]              # node 0 -> bitmask of SAT counterexamples
        self.cex_len = 0

    def _ensure_slot(self, node_id):
        while len(self.sigs) <= node_id:
            self.sigs.append(None)
            self.cex_sigs.append(0)

    def register_input(self, node_id, input_idx):
        """Register primary input `node_id` corresponding to input index `input_idx`."""
        self._ensure_slot(node_id)
        self.sigs[node_id] = [w[input_idx] for w in self.word_vecs]
        self.cex_sigs[node_id] = 0

    def register_and(self, node_id, lit0, lit1):
        """Compute and store signature + CEX bits for AND gate `node_id = lit0 & lit1`."""
        self._ensure_slot(node_id)
        v0 = self.sigs[lit0 >> 1]
        v1 = self.sigs[lit1 >> 1]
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

    def pop_last(self):
        """Drop the last registered node (used alongside `AIG.rollback`)."""
        self.sigs.pop()
        self.cex_sigs.pop()

    def canonical_key(self, node_id):
        """Return `(inv, canon_words, canon_cex)` invariant to global inversion."""
        sig = self.sigs[node_id]
        inv = bool(sig[0] & 1)
        if inv:
            words = tuple(w ^ MASK64 for w in sig)
            cex = self.cex_sigs[node_id] ^ ((1 << self.cex_len) - 1) if self.cex_len else 0
        else:
            words = tuple(sig)
            cex = self.cex_sigs[node_id]
        return inv, words, cex

    def record_cex(self, aig, sat_vars, model_set):
        """Simulate one SAT counterexample across `aig` and append bit `cex_len`."""
        bits = [0] * len(aig.fanins)
        for node in aig.inputs:
            bits[node] = 1 if sat_vars[node] in model_set else 0
        for node, f in enumerate(aig.fanins):
            if f is None:
                continue
            b0 = bits[f[0] >> 1] ^ (f[0] & 1)
            b1 = bits[f[1] >> 1] ^ (f[1] & 1)
            bits[node] = b0 & b1

        bit = 1 << self.cex_len
        for node in range(len(aig.fanins)):
            if node < len(self.cex_sigs) and bits[node]:
                self.cex_sigs[node] |= bit
        self.cex_len += 1
