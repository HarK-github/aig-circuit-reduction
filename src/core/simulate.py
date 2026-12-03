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
