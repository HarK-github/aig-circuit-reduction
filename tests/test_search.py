"""
tests/test_search.py -- Pass-sequence search: moves, cost, budget, CEC, and algorithms.

Search must stay behind the pass callable. Every real optimization result
must pass verify. Budget is a hard cap shared in size, not in leftover evals.
"""
import os
import random
import sys

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from src.core.aig import AIG
from src.core.equivalence import verify
from src.core.parser_aag import read_aag
from src.search.annealing import simulated_annealing
from src.search.baselines import fixed_search, fixed_sequence, random_search
from src.search.cost import CostWeights, sequence_cost
from src.search.encoding import (
    DEFAULT_ALPHABET,
    change,
    delete,
    insert,
    iter_neighbors,
    legal_moves,
    random_neighbor,
    random_state,
    swap,
)
from src.search.evaluate import BudgetExhausted, CecFailed, Evaluator, transfer
from src.search.hill_climb import hill_climb
from src.search.run import format_best, run_search, write_trace

DEMO = os.path.join(ROOT, "benchmarks", "demo_3gate.aag")
PATTERN = ("balance", "rewrite", "rewrite_zero_gain")


def chain(n_ands):
    """A live AND-chain of exactly `n_ands` gates."""
    graph = AIG()
    lits = [graph.add_input("i%d" % i) for i in range(n_ands + 1)]
    acc = lits[0]
    for i in range(n_ands):
        acc = graph.and_gate(acc, lits[i + 1])
    graph.add_output(acc, "f")
    return graph


def identity_apply(name, aig):
    return aig.copy(), {"sat_calls": 0}


def always_equivalent(orig, opt):
    return True


def fast_evaluator(budget, weights=None, apply_pass=None):
    return Evaluator(
        chain(4),
        budget,
        weights=weights if weights is not None else CostWeights(beta=0.0),
        apply_pass=apply_pass if apply_pass is not None else identity_apply,
        verify_fn=always_equivalent,
    )


# ---------------------------------------------------------------- moves
def test_change_keeps_length_and_alphabet():
    state = ("balance",) * 10
    updated = change(state, 3, "rewrite")
    assert len(updated) == 10
    assert updated[3] == "rewrite"
    assert set(updated) <= set(DEFAULT_ALPHABET)


def test_swap_is_an_involution():
    state = ("balance", "rewrite", "rewrite_zero_gain", "balance")
    assert swap(swap(state, 0, 2), 0, 2) == state
    with pytest.raises(ValueError):
        swap(state, 1, 1)


def test_insert_grows_by_one_and_refuses_max_length():
    state = ("balance", "rewrite")
    updated = insert(state, 1, "rewrite_zero_gain")
    assert updated == ("balance", "rewrite_zero_gain", "rewrite")
    assert len(updated) == len(state) + 1
    full = ("balance",) * 15
    with pytest.raises(ValueError):
        insert(full, 0, "rewrite")


def test_delete_shrinks_by_one_and_refuses_min_length():
    state = ("balance", "rewrite_zero_gain", "rewrite")
    assert delete(state, 1) == ("balance", "rewrite")
    with pytest.raises(ValueError):
        delete(("balance",), 0)


def test_fixed_pattern_tiles():
    assert fixed_sequence(7, PATTERN) == PATTERN * 2 + ("balance",)


def test_random_state_respects_initial_length_window():
    rng = random.Random(0)
    lengths = [len(random_state(rng, DEFAULT_ALPHABET)) for _ in range(40)]
    assert min(lengths) >= 10
    assert max(lengths) <= 15
    only = random_state(rng, DEFAULT_ALPHABET, min_len=10, max_len=10)
    assert len(only) == 10
    assert set(only) <= set(DEFAULT_ALPHABET)


def test_legal_moves_follow_length_and_alphabet_size():
    assert legal_moves(("balance",) * 15, DEFAULT_ALPHABET) == ["change", "swap", "delete"]
    assert legal_moves(("balance",), DEFAULT_ALPHABET) == ["change", "insert"]
    assert legal_moves(("balance", "balance"), ("balance",)) == ["swap", "insert", "delete"]


def test_random_neighbor_stays_legal():
    rng = random.Random(1)
    full = ("balance", "rewrite", "rewrite_zero_gain") * 5
    for _ in range(200):
        nxt = random_neighbor(full, rng, DEFAULT_ALPHABET)
        assert len(nxt) in (14, 15)
        assert set(nxt) <= set(DEFAULT_ALPHABET)
    short = ("balance",)
    for _ in range(200):
        nxt = random_neighbor(short, rng, DEFAULT_ALPHABET)
        assert len(nxt) in (1, 2)
        assert set(nxt) <= set(DEFAULT_ALPHABET)


def test_random_neighbor_of_a_flat_max_length_sequence_only_deletes():
    rng = random.Random(2)
    state = ("balance",) * 15
    nxt = random_neighbor(state, rng, ("balance",))
    assert len(nxt) == 14
    assert set(nxt) == {"balance"}


def test_iter_neighbors_include_change_and_swap():
    state = ("balance", "rewrite")
    neighbors = list(iter_neighbors(state, DEFAULT_ALPHABET))
    assert ("rewrite", "rewrite") in neighbors
    assert ("rewrite", "balance") in neighbors
    for nxt in neighbors:
        assert 1 <= len(nxt) <= 15
        assert set(nxt) <= set(DEFAULT_ALPHABET)


# ---------------------------------------------------------------- cost
def test_cost_weights_and_zero_denominator():
    area_only = CostWeights(alpha=1.0, beta=0.0, gamma=0.0)
    assert sequence_cost(10, 4, 5, 100, 3.0, area_only) == 0.5

    depth_only = CostWeights(alpha=0.0, beta=2.0, gamma=0.0)
    assert sequence_cost(10, 4, 5, 2, 9.0, depth_only) == 1.0

    runtime_only = CostWeights(alpha=0.0, beta=0.0, gamma=4.0)
    assert sequence_cost(10, 4, 5, 2, 0.5, runtime_only) == 2.0

    both = CostWeights()
    assert sequence_cost(8, 0, 4, 3, 0.0, both) == 0.5 + 3.0


# ---------------------------------------------------------------- evaluator
def test_trace_tracks_running_best_and_sat_calls():
    sizes = [8, 4, 6]

    def apply_pass(name, aig):
        return chain(sizes.pop(0)), {"sat_calls": 3}

    evaluator = Evaluator(
        chain(8),
        budget=3,
        weights=CostWeights(alpha=1.0, beta=0.0, gamma=0.0),
        apply_pass=apply_pass,
        verify_fn=always_equivalent,
    )
    records = [evaluator.evaluate(("balance",)) for _ in range(3)]
    assert [record.eval_idx for record in records] == [1, 2, 3]
    assert [record.cost for record in records] == [1.0, 0.5, 0.75]
    assert [record.best_cost for record in records] == [1.0, 0.5, 0.5]
    assert [record.sat_calls for record in records] == [4, 4, 4]
    assert evaluator.best.cost == 0.5
    assert evaluator.best is records[1]


def test_budget_stops_before_the_pass_runs():
    calls = []

    def apply_pass(name, aig):
        calls.append(name)
        return aig.copy(), {"sat_calls": 0}

    evaluator = fast_evaluator(1, apply_pass=apply_pass)
    evaluator.evaluate(("balance",))
    with pytest.raises(BudgetExhausted):
        evaluator.evaluate(("rewrite",))
    assert calls == ["balance"]
    assert evaluator.remaining == 0


def test_apply_pass_is_called_in_sequence_order():
    calls = []

    def apply_pass(name, aig):
        calls.append(name)
        return aig.copy(), {"sat_calls": 0}

    evaluator = fast_evaluator(1, apply_pass=apply_pass)
    evaluator.evaluate(("balance", "rewrite", "balance"))
    assert calls == ["balance", "rewrite", "balance"]


def test_cec_failure_consumes_budget_and_is_not_incumbent():
    def smash(name, aig):
        broken = AIG()
        for input_name in aig.input_names:
            broken.add_input(input_name)
        for output_name in aig.output_names:
            broken.add_output(0, output_name)
        return broken, {"sat_calls": 0}

    evaluator = Evaluator(chain(2), budget=3, apply_pass=smash, verify_fn=verify)
    with pytest.raises(CecFailed) as caught:
        evaluator.evaluate(("rewrite",))
    assert caught.value.sequence == ("rewrite",)
    assert evaluator.n_evals == 1
    assert evaluator.best is None
    assert evaluator.trace == []
    assert evaluator.remaining == 2


def test_fixed_search_stops_at_the_budget_or_the_length_window():
    short = fast_evaluator(3)
    fixed_search(short, pattern=PATTERN)
    assert [len(record.sequence) for record in short.trace] == [10, 11, 12]
    assert short.n_evals == 3

    full = fast_evaluator(20)
    fixed_search(full, pattern=PATTERN)
    assert full.n_evals == 6
    assert [record.sequence[0] for record in full.trace] == ["balance"] * 6


def test_search_methods_spend_at_most_the_shared_budget():
    runners = (
        lambda ev, rng: random_search(ev, rng, DEFAULT_ALPHABET),
        lambda ev, rng: hill_climb(ev, rng, DEFAULT_ALPHABET, patience=3),
        lambda ev, rng: simulated_annealing(ev, rng, DEFAULT_ALPHABET, t_min=0.0),
    )
    for runner in runners:
        evaluator = fast_evaluator(20)
        runner(evaluator, random.Random(0))
        assert evaluator.n_evals == 20
        assert len(evaluator.trace) == 20
        assert evaluator.best is not None


def test_invalid_cooling_does_not_spend_an_evaluation():
    evaluator = fast_evaluator(5)
    with pytest.raises(ValueError):
        simulated_annealing(evaluator, random.Random(0), DEFAULT_ALPHABET, cooling=1.0)
    assert evaluator.n_evals == 0


def test_same_seed_replays_hill_climb_and_annealing():
    weights = CostWeights(alpha=1.0, beta=1.0, gamma=0.0)
    for method in ("hc", "sa"):
        first = run_search(
            chain(4), method, 12, 0, weights,
            apply_pass=identity_apply, verify_fn=always_equivalent, patience=4,
        )
        second = run_search(
            chain(4), method, 12, 0, weights,
            apply_pass=identity_apply, verify_fn=always_equivalent, patience=4,
        )
        assert [record.sequence for record in first.trace] == [
            record.sequence for record in second.trace
        ]
        assert [record.cost for record in first.trace] == [
            record.cost for record in second.trace
        ]


def test_transfer_uses_one_fresh_evaluation_per_circuit():
    records = transfer(
        ("balance", "rewrite"),
        [chain(4), chain(6)],
        weights=CostWeights(beta=0.0),
        apply_pass=identity_apply,
        verify_fn=always_equivalent,
    )
    assert [record.ands for record in records] == [4, 6]
    assert [record.eval_idx for record in records] == [1, 1]


def test_trace_csv_has_the_spec_columns(tmp_path):
    evaluator = fast_evaluator(1)
    evaluator.evaluate(("balance", "rewrite"))
    path = tmp_path / "trace.csv"
    write_trace(str(path), evaluator, "sa", 0, "tiny")
    header = path.read_text(encoding="utf-8").splitlines()[0]
    assert header == (
        "method,seed,circuit,eval_idx,cost,best_cost,ands,depth,runtime,sat_calls,sequence"
    )


# ---------------------------------------------------------------- real passes
def test_real_passes_keep_the_original_and_respect_the_budget():
    graph = read_aag(DEMO)
    snapshot = (list(graph.fanins), list(graph.outputs), graph.num_ands(), graph.depth())
    weights = CostWeights(alpha=1.0, beta=1.0, gamma=0.0)

    fixed = run_search(graph, "fixed", 20, 0, weights)
    assert fixed.n_evals == 6
    assert fixed.best is not None

    for method in ("random", "hc", "sa"):
        evaluator = run_search(graph, method, 20, 0, weights, patience=4)
        assert evaluator.n_evals == 20
        assert evaluator.best is not None
        assert evaluator.best.best_cost <= evaluator.trace[0].cost

    assert (list(graph.fanins), list(graph.outputs), graph.num_ands(), graph.depth()) == snapshot


def test_same_seed_replays_on_the_real_circuit():
    graph = read_aag(DEMO)
    weights = CostWeights(alpha=1.0, beta=1.0, gamma=0.0)
    for method in ("hc", "sa"):
        first = run_search(graph, method, 8, 0, weights, patience=3)
        second = run_search(graph, method, 8, 0, weights, patience=3)
        assert [record.sequence for record in first.trace] == [
            record.sequence for record in second.trace
        ]
        assert [record.cost for record in first.trace] == [
            record.cost for record in second.trace
        ]
        assert [record.ands for record in first.trace] == [
            record.ands for record in second.trace
        ]


def test_single_rewrite_on_the_demo_shrinks_and_passes_cec():
    graph = read_aag(DEMO)
    evaluator = Evaluator(graph, budget=1, weights=CostWeights(beta=0.0))
    record = evaluator.evaluate(("rewrite",))
    assert record.ands == 2
    assert record.sat_calls == 1
    assert "evals_used=1" in format_best(evaluator)
