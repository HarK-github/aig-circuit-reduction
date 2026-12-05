"""
encoding.py -- Search state and neighbor moves.

A state is a tuple of pass names. Fresh states have length 10..15.
Neighbors may shrink the sequence down to length 1 or grow it up to length 15.
The search layer treats names as opaque; it never imports a pass implementation.
"""

MIN_LEN = 1
MAX_LEN = 15
INIT_MIN_LEN = 10
INIT_MAX_LEN = 15

# Practical alphabet until a `sweep` pass is registered. Callers can pass
# ("balance", "rewrite", "sweep") without changing the move operators.
DEFAULT_ALPHABET = ("balance", "rewrite", "rewrite_zero_gain")


def _alphabet(alphabet):
    names = tuple(alphabet)
    if not names:
        raise ValueError("alphabet is empty")
    for name in names:
        if not isinstance(name, str) or not name:
            raise ValueError("alphabet entries must be non-empty strings")
    if len(set(names)) != len(names):
        raise ValueError("alphabet contains duplicate names")
    return names


def _pass_name(name):
    if not isinstance(name, str) or not name:
        raise ValueError("pass name must be a non-empty string")
    return name


def _index(state, index, allow_end=False):
    limit = len(state) + (1 if allow_end else 0)
    if not isinstance(index, int) or isinstance(index, bool) or index < 0 or index >= limit:
        raise IndexError("index %r out of range for a sequence of length %d" % (index, len(state)))
    return index


def random_state(rng, alphabet, min_len=INIT_MIN_LEN, max_len=INIT_MAX_LEN):
    """Draw a pass sequence with length uniformly chosen in [min_len, max_len]."""
    names = _alphabet(alphabet)
    if min_len < MIN_LEN or max_len > MAX_LEN or min_len > max_len:
        raise ValueError(
            "length bounds must satisfy %d <= min_len <= max_len <= %d" % (MIN_LEN, MAX_LEN)
        )
    length = rng.randint(min_len, max_len)
    return tuple(names[rng.randrange(len(names))] for _ in range(length))


def change(state, index, new_pass):
    """Replace the pass at `index`."""
    state = tuple(state)
    index = _index(state, index)
    new_pass = _pass_name(new_pass)
    updated = list(state)
    updated[index] = new_pass
    return tuple(updated)


def swap(state, i, j):
    """Exchange two distinct positions."""
    state = tuple(state)
    i = _index(state, i)
    j = _index(state, j)
    if i == j:
        raise ValueError("swap requires two distinct positions")
    updated = list(state)
    updated[i], updated[j] = updated[j], updated[i]
    return tuple(updated)


def insert(state, index, new_pass, max_len=MAX_LEN):
    """Insert `new_pass` at `index` (0..len) while the sequence is shorter than `max_len`."""
    state = tuple(state)
    if len(state) >= max_len:
        raise ValueError("insert would exceed max length %d" % max_len)
    index = _index(state, index, allow_end=True)
    new_pass = _pass_name(new_pass)
    updated = list(state)
    updated.insert(index, new_pass)
    return tuple(updated)


def delete(state, index, min_len=MIN_LEN):
    """Remove the pass at `index` while the sequence is longer than `min_len`."""
    state = tuple(state)
    if len(state) <= min_len:
        raise ValueError("delete would drop below min length %d" % min_len)
    index = _index(state, index)
    updated = list(state)
    del updated[index]
    return tuple(updated)


def legal_moves(state, alphabet, max_len=MAX_LEN, min_len=MIN_LEN):
    """Names of moves that can change `state`, in the order `random_neighbor` samples."""
    state = tuple(state)
    names = _alphabet(alphabet)
    moves = []
    if len(names) > 1 and len(state) > 0:
        moves.append("change")
    if len(state) >= 2:
        moves.append("swap")
    if len(state) < max_len:
        moves.append("insert")
    if len(state) > min_len:
        moves.append("delete")
    return moves


def _random_swap(state, rng):
    """Sample a swap of two positions whose labels differ."""
    n = len(state)
    for _ in range(n * n + 5):
        i = rng.randrange(n)
        j = rng.randrange(n - 1)
        if j >= i:
            j += 1
        if state[i] != state[j]:
            return swap(state, i, j)
    for i in range(n):
        for j in range(n):
            if i != j and state[i] != state[j]:
                return swap(state, i, j)
    raise ValueError("no swap changes the sequence")


def random_neighbor(state, rng, alphabet, max_len=MAX_LEN, min_len=MIN_LEN):
    """One uniformly chosen legal move. Swaps that would not change the sequence are redrawn."""
    state = tuple(state)
    names = _alphabet(alphabet)
    moves = list(legal_moves(state, names, max_len=max_len, min_len=min_len))
    if "swap" in moves and len(set(state)) < 2:
        moves.remove("swap")
    if not moves:
        raise ValueError("no legal neighbor")
    move = moves[rng.randrange(len(moves))]
    if move == "change":
        index = rng.randrange(len(state))
        options = [name for name in names if name != state[index]]
        return change(state, index, options[rng.randrange(len(options))])
    if move == "swap":
        return _random_swap(state, rng)
    if move == "insert":
        index = rng.randrange(len(state) + 1)
        return insert(state, index, names[rng.randrange(len(names))], max_len=max_len)
    return delete(state, rng.randrange(len(state)), min_len=min_len)


def iter_neighbors(state, alphabet, max_len=MAX_LEN, min_len=MIN_LEN):
    """Yield every neighbor from change, swap, insert, and delete."""
    state = tuple(state)
    names = _alphabet(alphabet)
    moves = legal_moves(state, names, max_len=max_len, min_len=min_len)
    if "change" in moves:
        for index, current in enumerate(state):
            for name in names:
                if name != current:
                    yield change(state, index, name)
    if "swap" in moves:
        for i in range(len(state)):
            for j in range(i + 1, len(state)):
                yield swap(state, i, j)
    if "insert" in moves:
        for index in range(len(state) + 1):
            for name in names:
                yield insert(state, index, name, max_len=max_len)
    if "delete" in moves:
        for index in range(len(state)):
            yield delete(state, index, min_len=min_len)


__all__ = [
    "DEFAULT_ALPHABET",
    "INIT_MAX_LEN",
    "INIT_MIN_LEN",
    "MAX_LEN",
    "MIN_LEN",
    "change",
    "delete",
    "insert",
    "iter_neighbors",
    "legal_moves",
    "random_neighbor",
    "random_state",
    "swap",
]
