"""
tests/test_stage_a.py -- Stage A unit & contract tests (aig.py, simulate.py, equivalence.py).

Verifies the core AIG, simulation, and SAT equivalence checking contracts
and the extra AIG helpers required by the optimization pass modules.
"""
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tests.circuits as circuits               # noqa: E402
from src.core.aig import AIG                  # noqa: E402
from src.core.equivalence import verify       # noqa: E402
from src.core.simulate import (               # noqa: E402
    MASK64,
    SimulationPool,
    output_words,
    random_words,
    simulate,
)


def test_aig_trivial_rules_and_strash():
    g = AIG()
    a = g.add_input("a")
    b = g.add_input("b")

    # Trivial constant-propagation rules before strash
    assert g.and_gate(a, 0) == 0
    assert g.and_gate(0, a) == 0
    assert g.and_gate(a, 1) == a
    assert g.and_gate(1, a) == a
    assert g.and_gate(a, a) == a
    assert g.and_gate(a, a ^ 1) == 0
    assert len(g.fanins) == 3  # const + 2 inputs, no AND nodes created

    # Structural hashing: commutative canonicalization
    ab1 = g.and_gate(a, b)
    ab2 = g.and_gate(b, a)
    assert ab1 == ab2
    assert len(g.fanins) == 4  # exactly one AND node created


def test_aig_checkpoint_rollback_and_compact():
    g = AIG()
    a = g.add_input("a")
    b = g.add_input("b")
    c = g.add_input("c")
    kept = g.and_gate(a, b)
    g.add_output(kept, "y")

    cp = g.checkpoint()
    tmp = g.and_gate(kept, c)
    assert tmp != kept and len(g.fanins) == cp + 1
    g.rollback(cp)
    assert len(g.fanins) == cp
    assert g.num_ands() == 1

    # Rollback across an input node raises ValueError cleanly
    cp_in = g.checkpoint()
    g.add_input("d")
    try:
        g.rollback(cp_in)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError when rolling back past an input")

    # Dead node dropped by compact()
    _dead = g.and_gate(b, c)
    assert len(g.fanins) == cp + 2
    assert g.num_ands() == 1
    comp = g.compact()
    assert len(comp.fanins) == cp + 1
    assert comp.num_ands() == 1
    assert verify(g, comp)


def test_simulate_64bit_no_negative_and_exact():
    g = AIG()
    a = g.add_input("a")
    b = g.add_input("b")
    g.add_output(g.and_gate(a, b) ^ 1, "nand")

    w = random_words(2)
    vals = simulate(g, w)
    assert all(0 <= v <= MASK64 for v in vals)
    out = output_words(g, w)[0]
    assert 0 <= out <= MASK64
    assert out == ((~(w[0] & w[1])) & MASK64)

    for bad_words in ([w[0]], [w[0], w[1], 0]):
        try:
            simulate(g, bad_words)
        except ValueError:
            continue
        raise AssertionError("expected ValueError on input_words length mismatch")


def test_cec_acceptance_and_injected_bug():
    # Acceptance test from Plan Section 3:
    # verify(g, g) is True, and flipping one inversion bit in a copy makes it False.
    for name, g in circuits.suite().items():
        assert verify(g, g) is True, f"self-equivalence failed for {name}"
        bad = g.copy()
        bad.outputs[0] ^= 1
        assert verify(g, bad) is False, f"CEC missed output inversion bug for {name}"

    # Injected internal gate inversion bug (Day 2 gate)
    g = circuits.ripple_adder(4)
    buggy = g.copy()
    # Flip inversion bit on the first AND gate's first fanin
    first_and = next(n for n, f in enumerate(buggy.fanins) if f is not None)
    f0, f1 = buggy.fanins[first_and]
    buggy.fanins[first_and] = (f0 ^ 1, f1)
    assert verify(g, buggy) is False


def test_cec_constant_circuits():
    g0 = AIG()
    a0 = g0.add_input("a")
    g0.add_output(g0.and_gate(a0, a0 ^ 1))  # constant 0

    g1 = AIG()
    a1 = g1.add_input("a")
    g1.add_output(a1 ^ a1)  # literal 0 (constant 0)
    assert verify(g0, g1) is True

    g2 = AIG()
    g2.add_input("a")
    g2.add_output(1)  # constant 1
    assert verify(g0, g2) is False


def test_simulation_pool_canonical_polarity_and_cex_injection():
    g = AIG()
    a = g.add_input("a")
    b = g.add_input("b")
    ab = g.and_gate(a, b)

    pool = SimulationPool(2, n_words=2, seed=0)
    pool.register_input(a >> 1, 0)
    pool.register_input(b >> 1, 1)
    pool.register_and(ab >> 1, a, b)

    pol0, w0, _ = pool.canonical_key(0)
    pol_ab, w_ab, _ = pool.canonical_key(ab >> 1)
    assert pol0 is False
    assert w0 == (0, 0)
    assert len(w_ab) == 2

    # Inject a SAT model setting a=1, b=1 (SAT vars 2 and 3)
    sat_vars = [1, 2, 3, 4]
    pool.record_cex(g, sat_vars, {2, 3, 4})
    assert pool.cex_len == 1
    _, _, cex0 = pool.canonical_key(0)
    _, _, cex_ab = pool.canonical_key(ab >> 1)
    assert cex0 == 0
    assert (cex_ab & 1) == 1 or pol_ab
