"""
hill_climb.py -- Stochastic hill climbing with random restarts.

Each step samples one legal neighbor (change, swap, insert, or delete).
A step that does not improve the cost counts toward `patience`; after that
many misses the search draws a new random sequence. Restarts continue until
the shared evaluation budget is spent.
"""

from src.search.encoding import INIT_MAX_LEN, INIT_MIN_LEN, random_neighbor, random_state


def hill_climb(
    evaluator,
    rng,
    alphabet,
    patience=8,
    accept_equal=False,
    min_len=INIT_MIN_LEN,
    max_len=INIT_MAX_LEN,
):
    """Minimize evaluator cost. Returns the incumbent EvalRecord, or None if nothing ran."""
    if patience < 0:
        raise ValueError("patience must be >= 0")
    while evaluator.remaining > 0:
        current = evaluator.evaluate(
            random_state(rng, alphabet, min_len=min_len, max_len=max_len)
        )
        stale = 0
        while evaluator.remaining > 0 and stale < patience:
            proposal = evaluator.evaluate(
                random_neighbor(current.sequence, rng, alphabet, max_len=max_len)
            )
            improved = proposal.cost < current.cost
            tied = accept_equal and proposal.cost == current.cost
            if improved or tied:
                current = proposal
                stale = 0
            else:
                stale += 1
    return evaluator.best


__all__ = ["hill_climb"]
