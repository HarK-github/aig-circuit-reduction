"""
annealing.py -- Simulated annealing over pass sequences.

Temperature multiplies by `cooling` after every `steps_per_temp` proposals.
Downhill moves are always accepted. An uphill move of size delta is accepted
with probability exp(-delta / T). The shared evaluation budget stops the run
even if the temperature has not yet reached `t_min`.
"""

import math

from src.search.encoding import INIT_MAX_LEN, INIT_MIN_LEN, random_neighbor, random_state


def simulated_annealing(
    evaluator,
    rng,
    alphabet,
    t0=1.0,
    cooling=0.95,
    t_min=1e-3,
    steps_per_temp=1,
    min_len=INIT_MIN_LEN,
    max_len=INIT_MAX_LEN,
):
    """Minimize evaluator cost from one random start and a geometric cooling schedule."""
    if t0 <= 0 or t_min < 0:
        raise ValueError("t0 must be > 0 and t_min must be >= 0")
    if not 0 < cooling < 1:
        raise ValueError("cooling must be in (0, 1)")
    if not isinstance(steps_per_temp, int) or isinstance(steps_per_temp, bool) or steps_per_temp < 1:
        raise ValueError("steps_per_temp must be an integer >= 1")
    if evaluator.remaining <= 0:
        return evaluator.best

    current = evaluator.evaluate(random_state(rng, alphabet, min_len=min_len, max_len=max_len))
    temperature = t0
    while evaluator.remaining > 0 and temperature > t_min:
        for _ in range(steps_per_temp):
            if evaluator.remaining <= 0:
                break
            proposal = evaluator.evaluate(
                random_neighbor(current.sequence, rng, alphabet, max_len=max_len)
            )
            delta = proposal.cost - current.cost
            if delta <= 0 or rng.random() < math.exp(-delta / temperature):
                current = proposal
        temperature *= cooling
    return evaluator.best


__all__ = ["simulated_annealing"]
