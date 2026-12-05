"""
Tests for AIGER I/O, rewrite DB, balancing, and rewriting passes.  Run:  pytest tests/
Every optimisation result must pass CEC (verify) -- that is the hard gate.
"""
import itertools
import os
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tests.circuits as circuits                                # noqa: E402
from src.core.aig import AIG                               # noqa: E402
from src.passes.balance import balance                       # noqa: E402
from src.passes.build_db import FULL, VAR_TT, build          # noqa: E402
from src.core.equivalence import verify                    # noqa: E402
from src.core.parser_aag import parse_aag, read_aag, to_aag_string, write_aag   # noqa: E402
from src.passes.rewrite import (cone_tt, enumerate_cuts, instantiate, rewrite,   # noqa: E402
                                rewrite_zero_gain)
from src.passes.sweep import sweep, sweep_no_cex             # noqa: E402
from src.core.simulate import MASK64, output_words         # noqa: E402


# ---------------------------------------------------------------- invariants
def check_invariants(g):
    """Structural sanity: acyclic, hashed, no dead nodes, fanout recount agrees."""
    seen = set()
    for n, f in enumerate(g.fanins):
        if f is None:
            continue
        assert f[0] >> 1 < n and f[1] >> 1 < n, "fanin id not smaller -> cycle risk"
        assert f[0] < f[1], "fanins not canonically ordered"
        assert f not in seen, "duplicate structural-hash entry"
        seen.add(f)
        assert f[0] >> 1 != f[1] >> 1, "AND of a node with itself should have been folded"
    live = g.live()
    for n, f in enumerate(g.fanins):
        if f is not None:
            assert live[n], "dead AND node left in compacted graph"
    refs = g.fanout_counts()
    recount = [0] * len(g.fanins)
    for f in g.fanins:
        if f is not None:
            recount[f[0] >> 1] += 1
            recount[f[1] >> 1] += 1
    for o in g.outputs:
        recount[o >> 1] += 1
    assert refs == recount, "fanout counts disagree with a from-scratch recount"


def exhaustive_words(n_in):
    """For n_in <= 6: input words enumerating all 2**n_in assignments."""
    return [sum(((k >> i) & 1) << k for k in range(1 << n_in)) for i in range(n_in)]


# ------------------------------------------------------------------ parser
def test_demo_file():
    g = read_aag(os.path.join(ROOT, "benchmarks", "demo_3gate.aag"))
    assert len(g.inputs) == 3 and len(g.outputs) == 1 and g.num_ands() == 3
    w = exhaustive_words(3)
    a, b, c = w
    expect = ((a & b) | (a & c)) & 0xFF
    assert output_words(g, w)[0] & 0xFF == expect


def test_roundtrip():
    for name, g in circuits.suite().items():
        g2 = parse_aag(to_aag_string(g))
        assert verify(g, g2), name
        assert g2.num_ands() == g.num_ands(), name
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.aag")
            write_aag(g, p)
            g3 = read_aag(p)
            write_aag(g3, p + "2")
            g4 = read_aag(p + "2")
        assert verify(g, g3) and verify(g, g4), name


def test_parser_edge_cases():
    # AND lines out of order + inverted output + constant output
    text = "aag 4 2 0 2 2\n2\n4\n9\n1\n8 6 3\n6 4 2\n"
    g = parse_aag(text)                           # var4 = AND(var3, ~var1), var3 = AND(var2, var1)
    assert len(g.outputs) == 2 and g.outputs[1] == 1
    for bad in ("aag 1 0 1 0 0\n2 3\n",           # latch
                "aig 0 0 0 0 0\n",                # wrong magic
                "aag 2 1 0 1 1\n2\n4\n4 6 2\n",   # undefined variable
                "aag 1 1 0 1 1\n2\n4\n4 2 2\n",   # M < I + A
                "aag 2 1 0 1 1\n\n4\n4 2 2\n",    # blank input line
                "aag 2 2 0 1 0\n2\n2\n2\n",       # duplicate input variable
                "aag 2 1 0 1 1\n2\n0\n0 2 2\n",   # lhs == 0
                "aag 2 1 0 1 1\n2\n2\n2 2 2\n",   # AND lhs collides with input
                "aag 3 1 0 1 2\n2\n4\n4 2 2\n4 2 2\n"):  # duplicate AND lhs
        try:
            parse_aag(bad)
        except ValueError:
            continue
        raise AssertionError("expected ValueError for %r" % bad)


# ---------------------------------------------------------------------- DB
def test_database():
    db = build()
    cost = db["cost"]
    assert len(cost) == 256 and all(c < 10 ** 9 for c in cost)
    for t in (0x00, FULL, *VAR_TT):
        assert cost[t] == 0
    assert cost[VAR_TT[0] & VAR_TT[1]] == 1                                   # AND2
    assert cost[(VAR_TT[0] | VAR_TT[1])] == 1                                 # OR2 (free inversion)
    assert cost[VAR_TT[0] ^ VAR_TT[1]] == 3                                   # XOR2
    assert cost[(VAR_TT[2] & VAR_TT[0]) | (~VAR_TT[2] & FULL & VAR_TT[1])] == 3   # MUX
    x3 = VAR_TT[0] ^ VAR_TT[1] ^ VAR_TT[2]
    assert cost[x3] == 6          # shared inner XOR counted once (a tree-sum table gives 9)
    # every entry, once instantiated and simulated, reproduces its truth table
    for t in range(256):
        g = AIG()
        lits = [g.add_input() for _ in range(3)]
        out = instantiate(g, db, t, lits)
        g.add_output(out)
        assert output_words(g, list(VAR_TT))[0] & 0xFF == t, hex(t)
        assert g.num_ands() <= cost[t]                                        # sharing never hurts


# ------------------------------------------------------------------ cuts
def _tfi(g, n):
    seen, stack = set(), [n]
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x)
        if g.fanins[x] is not None:
            stack.extend(l >> 1 for l in g.fanins[x])
    return seen


def _is_cut(g, n, leaves):
    leaves = set(leaves)
    seen, stack = set(), [n]
    while stack:
        x = stack.pop()
        if x in seen or x in leaves or x == 0:
            continue
        seen.add(x)
        if g.fanins[x] is None:
            return False                          # reached an input outside the cut
        stack.extend(l >> 1 for l in g.fanins[x])
    return True


def test_cuts_vs_bruteforce():
    for seed in range(5):
        g = circuits.random_aig(5, 16, 3, seed).compact()
        cuts = enumerate_cuts(g, 3, max_cuts=10 ** 6)
        for n in range(1, len(g.fanins)):
            if g.fanins[n] is None:
                continue
            got = {c for c in cuts[n] if c != (n,)}
            for c in got:
                assert _is_cut(g, n, c), (seed, n, c)
            cand = sorted(_tfi(g, n) - {0, n})
            want = set()
            for k in (1, 2, 3):
                for S in itertools.combinations(cand, k):
                    if _is_cut(g, n, S) and all(not _is_cut(g, n, S[:i] + S[i + 1:])
                                                for i in range(len(S))):
                        want.add(S)
            assert want <= got, (seed, n, want - got)


def test_cone_truth_table_matches_simulation():
    g = circuits.random_aig(4, 20, 2, 7).compact()
    w = exhaustive_words(4)
    from src.core.simulate import simulate
    vals = simulate(g, w)
    cuts = enumerate_cuts(g, 3)
    for n in range(1, len(g.fanins)):
        if g.fanins[n] is None:
            continue
        for c in cuts[n]:
            if c == (n,):
                continue
            tt = cone_tt(g, n, c)
            # re-evaluate n from the leaf values with the truth table
            for k in range(16):
                idx = sum(((vals[leaf] >> k) & 1) << i for i, leaf in enumerate(c))
                assert ((tt >> idx) & 1) == ((vals[n] >> k) & 1), (n, c, k)


# ---------------------------------------------------------------- balance
def test_balance():
    g = circuits.and_chain(16)
    h, st = balance(g)
    assert g.depth() == 15 and h.depth() == 4 and h.num_ands() == 15
    assert verify(g, h)
    for name, g in circuits.suite().items():
        h, st = balance(g)
        check_invariants(h)
        assert verify(g, h), name
        assert h.depth() <= g.depth(), name
        assert h.num_ands() <= g.num_ands(), name


# ---------------------------------------------------------------- rewrite
def test_rewrite_demo():
    g = read_aag(os.path.join(ROOT, "benchmarks", "demo_3gate.aag"))
    h, st = rewrite(g)
    assert verify(g, h) and g.num_ands() == 3 and h.num_ands() == 2, st
    check_invariants(h)


def test_rewrite_suite():
    tot_before = tot_after = 0
    for name, g in circuits.suite().items():
        for fn in (rewrite, rewrite_zero_gain):
            h, st = fn(g)
            check_invariants(h)
            assert verify(g, h), "%s %s: CEC FAILED" % (name, fn.__name__)
            assert h.num_ands() <= g.num_ands(), "%s %s grew" % (name, fn.__name__)
        h, _ = rewrite(g)
        tot_before += g.num_ands()
        tot_after += h.num_ands()
    assert tot_after < tot_before, "rewrite found nothing on the whole suite"


def test_rewrite_fixed_point_loop_stays_correct():
    g = circuits.random_aig(10, 300, 6, 99)
    cur = g
    for _ in range(6):
        cur, _ = rewrite_zero_gain(cur)
        cur, _ = rewrite(cur)
        cur, _ = balance(cur)
        assert verify(g, cur)
        check_invariants(cur)


def test_constant_and_degenerate():
    g = AIG()
    a = g.add_input("a")
    g.add_output(g.and_gate(a, a ^ 1))            # constant 0
    g.add_output(a)
    for fn in (rewrite, rewrite_zero_gain, balance):
        h, _ = fn(g)
        assert verify(g, h)


def test_pass_plugin_registry():
    from src.passes import PASS_REGISTRY, get_pass, list_passes, register_pass

    assert set(list_passes()) >= {"balance", "rewrite", "rewrite_zero_gain", "sweep"}
    assert "balance" in list_passes(tag="depth")
    assert set(list_passes(tag="rewriting")) == {"rewrite", "rewrite_zero_gain"}
    assert "sweep" in list_passes(tag="sweeping")
    assert get_pass("balance") is balance
    assert get_pass("sweep") is sweep

    @register_pass("_dummy_test_pass", tags=("custom",))
    def _dummy(aig, **kwargs):
        return aig, {"sat_calls": 0}

    try:
        assert "_dummy_test_pass" in list_passes(tag="custom")
        assert get_pass("_dummy_test_pass") is _dummy
    finally:
        PASS_REGISTRY.pop("_dummy_test_pass", None)


# ---------------------------------------------------------------- sweep
def test_sweep_merges_functionally_equivalent_and_inverted_nodes():
    g = AIG()
    a = g.add_input("a")
    b = g.add_input("b")
    # Build two functionally equivalent but structurally distinct subgraphs:
    # f1 = a & b
    f1 = g.and_gate(a, b)
    # f2 = ~(~(a & b)) -> wait: use absorption/distribution so strash cannot fold it:
    # f2 = a & ~(~a & ~b)  == a & (a | b) == a  (2 ANDs -> 0 ANDs!)
    not_a_or_b = g.and_gate(a ^ 1, b ^ 1)
    f2 = g.and_gate(a, not_a_or_b ^ 1)
    # f3 = (a & b) & ~(a & ~b) == a & b  (identical to f1 up to extra gate)
    a_and_nb = g.and_gate(a, b ^ 1)
    f3 = g.and_gate(f1, a_and_nb ^ 1)
    # f4 = ~(f1 ^ f3) == constant 1 (uses XOR of identical functions)
    xor_same = g.and_gate(g.and_gate(f1, f3 ^ 1) ^ 1, g.and_gate(f1 ^ 1, f3) ^ 1) ^ 1
    g.add_output(f2, "absorb")
    g.add_output(f3, "equiv")
    g.add_output(xor_same ^ 1, "const_zero")

    before = g.num_ands()
    h, st = sweep(g, reuse_cex=True)
    check_invariants(h)
    assert verify(g, h)
    assert h.num_ands() < before
    assert h.num_ands() <= 1, st
    assert st["merges"] >= 1 and st["sat_calls"] >= 1


def test_sweep_i2_counterexample_reuse_splits_false_twins():
    # Wide AND gates of 12 inputs almost always evaluate to 0 under 64-bit random patterns,
    # creating a large false-twin bucket with constant 0. Reusing SAT counterexamples
    # splits them early and avoids quadratic pairwise SAT checks.
    g = AIG()
    xs = [g.add_input(f"x{i}") for i in range(12)]
    ys = [g.add_input(f"y{i}") for i in range(12)]

    def wide_and(lits):
        acc = lits[0]
        for lit in lits[1:]:
            acc = g.and_gate(acc, lit)
        return acc

    # Multiple distinct 12-input products with different polarities -> all 0 on 1 random word
    prods = []
    for k in range(6):
        lits = [xs[i] ^ (1 if (k >> (i % 3)) & 1 else 0) for i in range(12)]
        prods.append(wide_and(lits))
    for k in range(4):
        lits = [ys[i] ^ (1 if k == i else 0) for i in range(12)]
        prods.append(wide_and(lits))

    # OR all products together so every product stays live
    acc = prods[0]
    for p in prods[1:]:
        acc = g.and_gate(acc ^ 1, p ^ 1) ^ 1
    g.add_output(acc, "out")

    h_on, st_on = sweep(g, reuse_cex=True, n_words=1, seed=0)
    h_off, st_off = sweep_no_cex(g, n_words=1, seed=0)
    check_invariants(h_on)
    check_invariants(h_off)
    assert verify(g, h_on) and verify(g, h_off)
    assert st_on["sat_calls"] < st_off["sat_calls"], (st_on, st_off)
    assert st_on["cex_hits"] > 0, st_on


def test_sweep_suite_is_acyclic_and_cec_verified():
    for name, g in circuits.suite().items():
        h, st = sweep(g, reuse_cex=True)
        check_invariants(h)
        assert verify(g, h), f"sweep CEC failed on {name}"
        assert h.num_ands() <= g.num_ands(), f"sweep grew on {name}"
        assert st["ands_after"] == h.num_ands()


# ------------------------------------------------------------------ runner
if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print("PASS", t.__name__)
    print("\nall %d tests passed" % len(tests))
