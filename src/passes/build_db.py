"""
build_db.py -- 3-input rewrite database.

For all 256 Boolean functions of 3 variables (8-bit truth tables) find a cheap AIG
implementation. Implementations are built up layer by layer (Bellman-Ford style
relaxation over  f = A AND B  with A, B any known function or its complement; complements
are free). Every implementation remembers the SET of distinct AND nodes it uses
(a function and its complement count as one node), and

        cost(f) = min over  f = A & B  of  | nodes(A) U nodes(B) U {f} |

so a sub-expression used twice (e.g. the inner XOR of a 3-input XOR) is counted once.
To let sharing be discovered, up to K alternative implementations are kept per function.

IMPORTANT (state this in Report section 2): this is a good heuristic table, NOT a
proven optimum. Only K alternatives per function are explored, so the best way to share
logic between two sub-functions can still be missed; the full 4-input NPN library of 222
classes is future work. rewrite.py additionally recovers sharing with the rest of the
circuit at instantiation time through structural hashing.

Truth table convention: variable x0 = 0xAA, x1 = 0xCC, x2 = 0xF0; bit k of the table is
the function value for the input assignment k.

Serialised format (JSON):
    {"cost": [256 ints],            # AND count of the best implementation of each function
     "top":  [256 ints],            # id of the best implementation of each function
     "impl": [ ... ]}               # implementation table, indexed by id:
         ["const", 0|1]   ["var", i]   ["not", id]   ["and", id_a, id_b]
"""
import json
import os

VAR_TT = (0xAA, 0xCC, 0xF0)
FULL = 0xFF
K_ALTERNATIVES = 4
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rewrite_db.json")
_cache = None


def build(k_alternatives=K_ALTERNATIVES):
    """Build the 256-entry 3-input AIG rewrite database keeping up to `k_alternatives` each."""
    impl = []                                     # id -> entry
    alts = [[] for _ in range(256)]               # per function: [(size, nodeset, id)] sorted by size

    def canon(f):
        return min(f, f ^ FULL)

    def add(f, nodeset, entry):
        """Register an implementation; return its id, or None if it is not kept."""
        lst = alts[f]
        if any(ns == nodeset for _, ns, _ in lst):
            return None
        if len(lst) >= k_alternatives and len(nodeset) >= lst[-1][0]:
            return None
        impl.append(entry)
        lst.append((len(nodeset), nodeset, len(impl) - 1))
        lst.sort(key=lambda x: x[0])              # stable: ties keep insertion order
        del lst[k_alternatives:]
        return len(impl) - 1

    empty = frozenset()
    add(0x00, empty, ["const", 0])
    add(FULL, empty, ["const", 1])
    for i, t in enumerate(VAR_TT):
        vid = add(t, empty, ["var", i])
        add(t ^ FULL, empty, ["not", vid])

    changed = True
    while changed:
        changed = False
        known = [f for f in range(256) if alts[f]]
        for a in known:
            for b in known:
                if b < a:
                    continue
                g = a & b
                ng = g ^ FULL
                cg = canon(g)
                for _, sa, ia in list(alts[a]):
                    for _, sb, ib in list(alts[b]):
                        s = sa | sb | {cg}
                        gid = add(g, s, ["and", ia, ib])
                        if gid is not None:
                            changed = True
                            add(ng, s, ["not", gid])

    top = [alts[f][0][2] for f in range(256)]
    cost = [alts[f][0][0] for f in range(256)]
    return {"cost": cost, "top": top, "impl": impl}


def save(db, path=DB_PATH):
    """Serialize the rewrite database `db` to JSON at `path`."""
    with open(path, "w") as fh:
        json.dump(db, fh)


def load(path=DB_PATH):
    """Load the serialized rewrite database JSON from `path`."""
    with open(path) as fh:
        return json.load(fh)


def get_db():
    """Load the serialised database (building + saving it on first use)."""
    global _cache
    if _cache is None:
        if os.path.exists(DB_PATH):
            _cache = load()
        else:
            _cache = build()
            try:
                save(_cache)
            except OSError:
                pass
    return _cache


if __name__ == "__main__":
    db = build()
    save(db)
    costs = db["cost"]
    print("wrote %s: 256 functions, max cost %d, mean cost %.2f"
          % (DB_PATH, max(costs), sum(costs) / 256.0))
