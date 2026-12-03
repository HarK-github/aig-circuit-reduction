"""Synthetic test and benchmark circuit generators."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from src.core.aig import AIG  # noqa: E402


def _xor(g, a, b):
    return g.and_gate(g.and_gate(a, b ^ 1) ^ 1, g.and_gate(a ^ 1, b) ^ 1) ^ 1


def _or(g, a, b):
    return g.and_gate(a ^ 1, b ^ 1) ^ 1


def c17():
    g = AIG()
    n1, n2, n3, n6, n7 = (g.add_input(x) for x in ("1", "2", "3", "6", "7"))
    nand = lambda a, b: g.and_gate(a, b) ^ 1
    n10 = nand(n1, n3)
    n11 = nand(n3, n6)
    n16 = nand(n2, n11)
    n19 = nand(n11, n7)
    g.add_output(nand(n10, n16), "22")
    g.add_output(nand(n16, n19), "23")
    return g


def ripple_adder(n):
    g = AIG()
    a = [g.add_input("a%d" % i) for i in range(n)]
    b = [g.add_input("b%d" % i) for i in range(n)]
    carry = g.add_input("cin")
    for i in range(n):
        p = _xor(g, a[i], b[i])
        g.add_output(_xor(g, p, carry), "s%d" % i)
        carry = _or(g, g.and_gate(a[i], b[i]), g.and_gate(p, carry))
    g.add_output(carry, "cout")
    return g


def and_chain(n):
    g = AIG()
    xs = [g.add_input("x%d" % i) for i in range(n)]
    acc = xs[0]
    for x in xs[1:]:
        acc = g.and_gate(acc, x)
    g.add_output(acc, "y")
    return g


def parity_chain(n):
    g = AIG()
    xs = [g.add_input("x%d" % i) for i in range(n)]
    acc = xs[0]
    for x in xs[1:]:
        acc = _xor(g, acc, x)
    g.add_output(acc, "p")
    return g


def comparator(n):
    """a > b, written the long way."""
    g = AIG()
    a = [g.add_input("a%d" % i) for i in range(n)]
    b = [g.add_input("b%d" % i) for i in range(n)]
    gt = 0
    for i in range(n):                            # LSB -> MSB
        eq = _xor(g, a[i], b[i]) ^ 1
        gt = _or(g, g.and_gate(a[i], b[i] ^ 1), g.and_gate(eq, gt))
    g.add_output(gt, "gt")
    return g


def mux_tree(depth):
    g = AIG()
    sel = [g.add_input("s%d" % i) for i in range(depth)]
    data = [g.add_input("d%d" % i) for i in range(1 << depth)]
    level = data
    for s in sel:
        level = [_or(g, g.and_gate(s, level[2 * i + 1]), g.and_gate(s ^ 1, level[2 * i]))
                 for i in range(len(level) // 2)]
    g.add_output(level[0], "y")
    return g


def random_aig(n_in, n_gates, n_out, seed):
    rng = random.Random(seed)
    g = AIG()
    pool = [g.add_input("i%d" % i) for i in range(n_in)]
    for _ in range(n_gates):
        window = pool[-max(6, n_in):] if rng.random() < 0.8 else pool    # locality -> reconvergence
        a, b = rng.choice(window), rng.choice(window)
        pool.append(g.and_gate(a ^ rng.getrandbits(1), b ^ rng.getrandbits(1)))
    outs = pool[-n_out:] if n_out <= len(pool) else pool
    for k, o in enumerate(outs):
        g.add_output(o ^ rng.getrandbits(1), "o%d" % k)
    return g


def suite():
    """name -> AIG"""
    s = {
        "c17": c17(),
        "adder8": ripple_adder(8),
        "adder16": ripple_adder(16),
        "andchain16": and_chain(16),
        "parity12": parity_chain(12),
        "cmp8": comparator(8),
        "mux16": mux_tree(4),
    }
    for seed in range(1, 7):
        s["rand%d" % seed] = random_aig(10, 150 + 40 * seed, 6, seed)
    return s
