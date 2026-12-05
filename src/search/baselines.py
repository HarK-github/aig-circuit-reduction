"""
baselines.py -- Fixed script and random sequences (ablation 13 references).

The fixed script tiles one pattern (default balance, rewrite, rewrite_zero_gain)
to each length from 10 to 15. Random search draws fresh states until the
evaluator's budget is spent. Neither method looks at pass internals.
"""

from src.search.encoding import (
    DEFAULT_ALPHABET,
    INIT_MAX_LEN,
    INIT_MIN_LEN,
    random_state,
)

FIXED_SCRIPT_PATTERN = ("balance", "rewrite", "sweep")


def fixed_sequence(length, pattern=DEFAULT_ALPHABET):
    """Tile `pattern` to exactly `length` passes."""
    pattern = tuple(pattern)
    if not pattern:
        raise ValueError("fixed script pattern is empty")
    if not isinstance(length, int) or isinstance(length, bool) or length < 1:
        raise ValueError("length must be an integer >= 1")
    return tuple(pattern[i % len(pattern)] for i in range(length))


def fixed_search(evaluator, pattern=DEFAULT_ALPHABET, min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    """Evaluate the tiled script at every length in [min_len, max_len], stopping at the budget."""
    pattern = tuple(pattern)
    if not pattern:
        raise ValueError("fixed script pattern is empty")
    if min_len > max_len:
        raise ValueError("min_len exceeds max_len")
    for length in range(min_len, max_len + 1):
        if evaluator.remaining <= 0:
            break
        evaluator.evaluate(fixed_sequence(length, pattern))
    return evaluator.best


def random_search(evaluator, rng, alphabet, min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    """Evaluate independent random sequences until the budget is exhausted."""
    while evaluator.remaining > 0:
        evaluator.evaluate(random_state(rng, alphabet, min_len=min_len, max_len=max_len))
    return evaluator.best


__all__ = ["FIXED_SCRIPT_PATTERN", "fixed_search", "fixed_sequence", "random_search"]
