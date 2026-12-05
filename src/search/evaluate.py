"""
evaluate.py -- Verified, budgeted evaluation of one pass sequence.

Each evaluation copies the circuit, runs the sequence through an injected
callable (default: the pass registry), then checks combinational equivalence.
A failing check raises CecFailed and still consumes one unit of budget.
Search algorithms stop when `remaining` hits 0, so every method shares one cap.
"""

from dataclasses import dataclass
import time

from src.search.cost import CostWeights, sequence_cost


class BudgetExhausted(Exception):
    """Raised when a sequence is requested after the evaluation cap is spent."""


class CecFailed(Exception):
    """Raised when verify(orig, opt) reports that a sequence changed the function."""

    def __init__(self, sequence):
        self.sequence = tuple(sequence)
        super().__init__("CEC failed for sequence %s" % (self.sequence,))


@dataclass(frozen=True)
class EvalRecord:
    eval_idx: int
    cost: float
    best_cost: float
    ands: int
    depth: int
    runtime: float
    sat_calls: int
    sequence: tuple


def default_apply_pass(name, aig):
    """Run the pass registered under `name`. Signature: (name, aig) -> (aig, stats)."""
    from src.passes import get_pass
    return get_pass(name)(aig)


def default_verify(orig, opt):
    """Combinational equivalence check used after every sequence."""
    from src.core.equivalence import verify
    return verify(orig, opt)


class Evaluator:
    """Execute pass sequences on a private copy of one circuit under a hard eval cap."""

    def __init__(self, circuit, budget, weights=None, apply_pass=None, verify_fn=None):
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
            raise ValueError("budget must be a non-negative integer")
        self.circuit = circuit.copy()
        self.budget = budget
        self.weights = weights if weights is not None else CostWeights()
        self.apply_pass = apply_pass if apply_pass is not None else default_apply_pass
        self.verify_fn = verify_fn if verify_fn is not None else default_verify
        self.initial_ands = self.circuit.num_ands()
        self.initial_depth = self.circuit.depth()
        self.n_evals = 0
        self.trace = []
        self.best = None
        self.best_aig = None

    @property
    def remaining(self):
        return self.budget - self.n_evals

    def evaluate(self, sequence):
        """Run `sequence` once. Raises BudgetExhausted or CecFailed."""
        if self.n_evals >= self.budget:
            raise BudgetExhausted("evaluation budget %d exhausted" % self.budget)
        sequence = tuple(sequence)
        if not sequence:
            raise ValueError("sequence must contain at least one pass")

        work = self.circuit.copy()
        sat_calls = 0
        started = time.perf_counter()
        for name in sequence:
            work, stats = self.apply_pass(name, work)
            if stats:
                sat_calls += int(stats.get("sat_calls", 0))
        runtime = time.perf_counter() - started
        sat_calls += 1  # the CEC call below
        equivalent = self.verify_fn(self.circuit, work)
        self.n_evals += 1
        if not equivalent:
            raise CecFailed(sequence)

        ands = work.num_ands()
        depth = work.depth()
        cost = sequence_cost(
            self.initial_ands, self.initial_depth, ands, depth, runtime, self.weights
        )
        incumbent = cost if self.best is None else min(self.best.cost, cost)
        record = EvalRecord(
            eval_idx=self.n_evals,
            cost=cost,
            best_cost=incumbent,
            ands=ands,
            depth=depth,
            runtime=runtime,
            sat_calls=sat_calls,
            sequence=sequence,
        )
        self.trace.append(record)
        if self.best is None or cost < self.best.cost:
            self.best = record
            self.best_aig = work
        return record


def transfer(sequence, circuits, weights=None, apply_pass=None, verify_fn=None):
    """Apply one frozen sequence to each circuit. One evaluation per circuit, no search."""
    if weights is None:
        weights = CostWeights()
    sequence = tuple(sequence)
    records = []
    for circuit in circuits:
        evaluator = Evaluator(
            circuit,
            budget=1,
            weights=weights,
            apply_pass=apply_pass,
            verify_fn=verify_fn,
        )
        records.append(evaluator.evaluate(sequence))
    return records


__all__ = [
    "BudgetExhausted",
    "CecFailed",
    "EvalRecord",
    "Evaluator",
    "default_apply_pass",
    "default_verify",
    "transfer",
]
