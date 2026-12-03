"""
equivalence.py -- SAT-miter combinational equivalence checker.   [Harshit Kandpal]

verify(orig, opt) -> bool
  Tseitin-encodes both AIGs (3 clauses per AND), ties primary inputs together,
  XORs corresponding outputs, asserts at least one XOR is 1, asks PySAT.
  UNSAT  <=>  equivalent.
"""
from pysat.solvers import Glucose4

from src.core.simulate import output_words, random_words


def _lit(var, lit):
    v = var[lit >> 1]
    return -v if lit & 1 else v


def _encode(aig, solver, input_vars, next_var):
    var = [0] * len(aig.fanins)
    var[0] = next_var
    next_var += 1
    solver.add_clause([-var[0]])                 # constant node is FALSE
    for k, node in enumerate(aig.inputs):
        var[node] = input_vars[k]
    for node, f in enumerate(aig.fanins):
        if f is None:
            continue
        g = next_var
        next_var += 1
        var[node] = g
        a, b = _lit(var, f[0]), _lit(var, f[1])
        solver.add_clause([-g, a])
        solver.add_clause([-g, b])
        solver.add_clause([g, -a, -b])
    return var, next_var


def verify(orig, opt):
    """Return True iff `orig` and `opt` are combinationally equivalent."""
    if len(orig.inputs) != len(opt.inputs) or len(orig.outputs) != len(opt.outputs):
        return False
    if not orig.outputs:
        return True

    # cheap filter: 4 random 64-bit pattern words
    import random
    rng = random.Random(12345)
    for _ in range(4):
        w = random_words(len(orig.inputs), rng)
        if output_words(orig, w) != output_words(opt, w):
            return False

    n_in = len(orig.inputs)
    input_vars = list(range(1, n_in + 1))
    next_var = n_in + 1
    with Glucose4() as s:
        var1, next_var = _encode(orig, s, input_vars, next_var)
        var2, next_var = _encode(opt, s, input_vars, next_var)
        diffs = []
        for o1, o2 in zip(orig.outputs, opt.outputs):
            x, y = _lit(var1, o1), _lit(var2, o2)
            d = next_var
            next_var += 1
            s.add_clause([-d, x, y])
            s.add_clause([-d, -x, -y])
            s.add_clause([d, -x, y])
            s.add_clause([d, x, -y])
            diffs.append(d)
        s.add_clause(diffs)
        return not s.solve()                     # UNSAT -> equivalent
