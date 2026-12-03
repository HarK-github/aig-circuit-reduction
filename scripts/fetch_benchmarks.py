"""
fetch_benchmarks.py -- Download small/medium EPFL combinational benchmarks
and convert binary AIGER (.aig) to ASCII AIGER (.aag) for parser_aag.py.

Keeps circuits under ~5,000 AND gates in benchmarks/ and larger ones in benchmarks/large/.
"""
import os
import urllib.error
import urllib.request

BASE_URL = "https://raw.githubusercontent.com/lsils/benchmarks/master"
CANDIDATES = [
    ("random_control", "int2float"),
    ("random_control", "ctrl"),
    ("random_control", "router"),
    ("random_control", "cavlc"),
    ("random_control", "priority"),
    ("random_control", "dec"),
    ("random_control", "i2c"),
    ("random_control", "arbiter"),
    ("random_control", "voter"),
    ("random_control", "mem_ctrl"),
    ("arithmetic", "adder"),
    ("arithmetic", "bar"),
    ("arithmetic", "sin"),
    ("arithmetic", "max"),
    ("arithmetic", "square"),
    ("arithmetic", "sqrt"),
    ("arithmetic", "multiplier"),
    ("arithmetic", "log2"),
    ("arithmetic", "div"),
    ("arithmetic", "hyp"),
]


def decode_binary_aig(data: bytes) -> str:
    """Convert binary AIGER (.aig) bytes to ASCII AIGER (.aag) string."""
    nl = data.index(b"\n")
    header = data[:nl].decode("ascii").split()
    if len(header) != 6 or header[0] != "aig":
        raise ValueError(f"Unexpected AIGER header: {header!r}")
    M, I, L, O, A = (int(x) for x in header[1:])
    if L != 0:
        raise ValueError(f"Expected combinational circuit (L=0), got L={L}")

    pos = nl + 1
    outputs = []
    for _ in range(O):
        end = data.index(b"\n", pos)
        outputs.append(int(data[pos:end].decode("ascii")))
        pos = end + 1

    def read_varint(buf: bytes, idx: int) -> tuple[int, int]:
        val = 0
        shift = 0
        while True:
            b = buf[idx]
            idx += 1
            val |= (b & 0x7F) << shift
            if not (b & 0x80):
                return val, idx
            shift += 7

    ands = []
    for k in range(A):
        lhs_var = I + L + 1 + k
        lhs = 2 * lhs_var
        d0, pos = read_varint(data, pos)
        d1, pos = read_varint(data, pos)
        rhs0 = lhs - d0
        rhs1 = rhs0 - d1
        ands.append((lhs, rhs0, rhs1))

    # Optional symbol table / comments
    tail_lines = []
    if pos < len(data):
        rest = data[pos:].decode("ascii", errors="replace").splitlines()
        for ln in rest:
            if ln.startswith(("i", "o", "c")):
                tail_lines.append(ln)
            if ln == "c" or ln.startswith("c "):
                break

    lines = [f"aag {M} {I} {L} {O} {A}"]
    lines.extend(str(2 * (i + 1)) for i in range(I))
    lines.extend(str(o) for o in outputs)
    lines.extend(f"{lhs} {r0} {r1}" for lhs, r0, r1 in ands)
    lines.extend(tail_lines)
    return "\n".join(lines) + "\n"


def main():
    """Download all 20 EPFL benchmarks into benchmarks/."""
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root_dir, "benchmarks")
    os.makedirs(out_dir, exist_ok=True)
    saved = 0

    for folder, name in CANDIDATES:
        url = f"{BASE_URL}/{folder}/{name}.aig"
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                raw = resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"WARN {name:12s} download failed: {exc}")
            continue
        aag_text = decode_binary_aig(raw)
        head = aag_text.splitlines()[0].split()
        M, I, L, O, A = (int(x) for x in head[1:])
        out_path = os.path.join(out_dir, f"{name}.aag")
        with open(out_path, "w") as fh:
            fh.write(aag_text)
        saved += 1
        print(f"SAVED {name:12s} I={I:4d} O={O:3d} ANDs={A:6d} -> {out_path}")

    if saved == 0:
        raise RuntimeError("Failed to download any EPFL benchmarks.")


if __name__ == "__main__":
    main()
