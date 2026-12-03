"""
parser_aag.py -- ASCII AIGER (.aag) reader / writer.

Format:   aag M I L O A
          <I input literals>  <L latches>  <O output literals>
          <A lines:  lhs rhs0 rhs1>
          optional symbol table (i0 name / o0 name) and comment section (c ...)
Literals are 2*var + inverted; 0 = FALSE, 1 = TRUE.

Public API (Day-1 contract):
    read_aag(path)  -> AIG
    write_aag(aig, path) -> None
Extras: parse_aag(text) -> AIG,  to_aag_string(aig) -> str

Notes
  * Combinational only: files with latches (L > 0) are rejected.
  * Reading goes through AIG.and_gate, so trivial rules + structural hashing
    are applied; the AND count can therefore be LOWER than the file's A field
    (never higher). Only gates reachable from an output are kept.
  * AND lines may appear in any order in the file; they are topologically sorted.
"""
from src.core.aig import AIG


def _parse_single_lit(line, kind):
    parts = line.split()
    if len(parts) != 1:
        raise ValueError(f"bad {kind} line: {line!r}")
    return int(parts[0])


def parse_aag(text):
    """Parse an ASCII AIGER (.aag) string into an `AIG`."""
    lines = [ln.strip() for ln in text.splitlines()]
    if not lines or not lines[0].startswith("aag"):
        raise ValueError("not an ASCII AIGER file (missing 'aag' header)")
    head = lines[0].split()
    if len(head) != 6 or head[0] != "aag":
        raise ValueError("bad header, expected: aag M I L O A")
    M, I, L, O, A = (int(x) for x in head[1:])
    if L != 0:
        raise ValueError("sequential circuits (latches) are not supported")
    if M < I + A:
        raise ValueError(f"header M ({M}) < I + A ({I + A})")
    need = 1 + I + L + O + A
    if len(lines) < need:
        raise ValueError("file truncated: expected %d body lines" % (need - 1))

    pos = 1
    in_lits = [_parse_single_lit(lines[pos + k], "input") for k in range(I)]
    pos += I
    out_lits = [_parse_single_lit(lines[pos + k], "output") for k in range(O)]
    pos += O

    in_vars = set()
    for lit in in_lits:
        if lit & 1 or lit == 0 or (lit >> 1) > M:
            raise ValueError("bad input literal %d" % lit)
        if (lit >> 1) in in_vars:
            raise ValueError("duplicate input variable %d" % (lit >> 1))
        in_vars.add(lit >> 1)

    ands = {}
    for k in range(A):
        parts = lines[pos + k].split()
        if len(parts) != 3:
            raise ValueError("bad AND line: %r" % lines[pos + k])
        lhs, r0, r1 = (int(x) for x in parts)
        if lhs == 0 or (lhs & 1) or (lhs >> 1) > M:
            raise ValueError("bad AND output literal: %d" % lhs)
        v = lhs >> 1
        if v in in_vars:
            raise ValueError("AND variable %d collides with input" % v)
        if v in ands:
            raise ValueError("duplicate AND definition for variable %d" % v)
        ands[v] = (r0, r1)
    pos += A

    # optional symbol table
    in_names = [None] * I
    out_names = [None] * O
    for ln in lines[pos:]:
        if ln == "c" or ln.startswith("c "):
            break
        if len(ln) > 1 and ln[0] in "io" and ln[1].isdigit():
            tag, _, name = ln.partition(" ")
            if not tag[1:].isdigit():
                continue
            idx = int(tag[1:])
            if ln[0] == "i" and idx < I:
                in_names[idx] = name
            elif ln[0] == "o" and idx < O:
                out_names[idx] = name

    aig = AIG()
    varlit = {0: 0}                               # var -> positive literal in our AIG
    for k, lit in enumerate(in_lits):
        varlit[lit >> 1] = aig.add_input(in_names[k])

    def build(var):
        """Iterative DFS so deep circuits never hit Python's recursion limit."""
        stack = [var]
        visiting = set()
        while stack:
            v = stack[-1]
            if v in varlit:
                stack.pop()
                visiting.discard(v)
                continue
            if v not in ands:
                raise ValueError("literal refers to undefined variable %d" % v)
            r0, r1 = ands[v]
            pending = [x >> 1 for x in (r0, r1) if (x >> 1) not in varlit]
            if pending:
                if any(p in visiting for p in pending):
                    raise ValueError("combinational cycle through variable %d" % v)
                visiting.add(v)
                stack.extend(pending)
            else:
                varlit[v] = aig.and_gate(varlit[r0 >> 1] ^ (r0 & 1),
                                         varlit[r1 >> 1] ^ (r1 & 1))
                stack.pop()
                visiting.discard(v)

    for k, lit in enumerate(out_lits):
        build(lit >> 1)
        aig.add_output(varlit[lit >> 1] ^ (lit & 1), out_names[k])
    return aig


def read_aag(path):
    """Read an ASCII AIGER (.aag) file from `path` and return an `AIG`."""
    with open(path, "r") as fh:
        return parse_aag(fh.read())


def to_aag_string(aig):
    """Serialize `aig` to a canonical ASCII AIGER (.aag) string."""
    g = aig.compact()                             # live nodes only, topological ids
    n_in = len(g.inputs)
    and_nodes = [n for n in range(len(g.fanins)) if g.fanins[n] is not None]
    var = {0: 0}
    for i, n in enumerate(g.inputs):
        var[n] = i + 1
    for j, n in enumerate(and_nodes):
        var[n] = n_in + 1 + j

    def L(lit):
        return 2 * var[lit >> 1] + (lit & 1)

    out = ["aag %d %d 0 %d %d" % (n_in + len(and_nodes), n_in, len(g.outputs), len(and_nodes))]
    out += [str(2 * (i + 1)) for i in range(n_in)]
    out += [str(L(o)) for o in g.outputs]
    for n in and_nodes:
        a, b = g.fanins[n]
        r0, r1 = sorted((L(a), L(b)), reverse=True)   # AIGER convention: rhs0 >= rhs1
        out.append("%d %d %d" % (2 * var[n], r0, r1))
    for i, nm in enumerate(g.input_names):
        if nm:
            out.append("i%d %s" % (i, nm))
    for i, nm in enumerate(g.output_names):
        if nm:
            out.append("o%d %s" % (i, nm))
    return "\n".join(out) + "\n"


def write_aag(aig, path):
    """Write `aig` to `path` in ASCII AIGER (.aag) format."""
    with open(path, "w") as fh:
        fh.write(to_aag_string(aig))
