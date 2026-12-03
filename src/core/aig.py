"""
aig.py -- And-Inverter Graph (AIG) core.                       [Harshit Kandpal]

Contract (frozen on Day 1):
  * literal = 2*node + inverted ; 0 = FALSE, 1 = TRUE (node 0 is the constant)
  * AIG.and_gate(lit1, lit2) -> int   (trivial rules run BEFORE strash)
  * aig.num_ands(), aig.depth(), aig.copy()

Extra helpers used by optimization pass modules:
  add_input, add_output, fanins[node], level[node], inputs, outputs,
  fanout_counts(), compact(), checkpoint()/rollback()
Invariant: every AND node's fanins have a LOWER node id (ids are topological).
"""


class AIG:
    def __init__(self):
        self.fanins = [None]      # fanins[node] = (lit0, lit1) for ANDs, None for const/inputs
        self.level = [0]
        self.inputs = []          # node ids of primary inputs
        self.input_names = []
        self.outputs = []         # literals
        self.output_names = []
        self._strash = {}         # (lit0, lit1) -> node

    # ---- construction -------------------------------------------------
    def add_input(self, name=None):
        node = len(self.fanins)
        self.fanins.append(None)
        self.level.append(0)
        self.inputs.append(node)
        self.input_names.append(name)
        return 2 * node

    def add_output(self, lit, name=None):
        self.outputs.append(lit)
        self.output_names.append(name)

    def and_gate(self, a, b):
        # trivial constant-propagation rules BEFORE canonicalising / strash
        if a == 0 or b == 0:
            return 0
        if a == 1:
            return b
        if b == 1:
            return a
        if a == b:
            return a
        if a == (b ^ 1):
            return 0
        if a > b:
            a, b = b, a
        key = (a, b)
        node = self._strash.get(key)
        if node is None:
            node = len(self.fanins)
            self.fanins.append(key)
            self.level.append(1 + max(self.level[a >> 1], self.level[b >> 1]))
            self._strash[key] = node
        return 2 * node

    # ---- trial / rollback (used for dry-run cost estimation) -----------
    def size(self):
        return len(self.fanins)

    def checkpoint(self):
        return len(self.fanins)

    def rollback(self, cp):
        """Remove every AND node created after checkpoint `cp` (ANDs only)."""
        if any(self.fanins[i] is None for i in range(cp, len(self.fanins))):
            raise ValueError("rollback cannot cross non-AND nodes")
        while len(self.fanins) > cp:
            key = self.fanins.pop()
            self.level.pop()
            del self._strash[key]

    # ---- queries -------------------------------------------------------
    def is_and(self, node):
        return self.fanins[node] is not None

    def live(self):
        """Boolean list: node reachable from some output."""
        live = [False] * len(self.fanins)
        stack = [o >> 1 for o in self.outputs]
        while stack:
            n = stack.pop()
            if live[n]:
                continue
            live[n] = True
            f = self.fanins[n]
            if f is not None:
                stack.append(f[0] >> 1)
                stack.append(f[1] >> 1)
        return live

    def num_ands(self):
        live = self.live()
        return sum(1 for n, f in enumerate(self.fanins) if f is not None and live[n])

    def depth(self):
        return max((self.level[o >> 1] for o in self.outputs), default=0)

    def fanout_counts(self):
        """refs[node] = number of references from LIVE AND nodes and outputs."""
        live = self.live()
        refs = [0] * len(self.fanins)
        for n, f in enumerate(self.fanins):
            if f is not None and live[n]:
                refs[f[0] >> 1] += 1
                refs[f[1] >> 1] += 1
        for o in self.outputs:
            refs[o >> 1] += 1
        return refs

    # ---- copies --------------------------------------------------------
    def copy(self):
        g = AIG.__new__(AIG)
        g.fanins = list(self.fanins)
        g.level = list(self.level)
        g.inputs = list(self.inputs)
        g.input_names = list(self.input_names)
        g.outputs = list(self.outputs)
        g.output_names = list(self.output_names)
        g._strash = dict(self._strash)
        return g

    def compact(self):
        """Fresh AIG holding only live nodes (inputs always kept, in order)."""
        g = AIG()
        live = self.live()
        m = [0] * len(self.fanins)
        for i, n in enumerate(self.inputs):
            m[n] = g.add_input(self.input_names[i])
        for n in range(1, len(self.fanins)):
            f = self.fanins[n]
            if f is None or not live[n]:
                continue
            m[n] = g.and_gate(m[f[0] >> 1] ^ (f[0] & 1), m[f[1] >> 1] ^ (f[1] & 1))
        for i, o in enumerate(self.outputs):
            g.add_output(m[o >> 1] ^ (o & 1), self.output_names[i])
        return g
