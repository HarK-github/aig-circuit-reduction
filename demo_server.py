"""
demo_server.py -- Local presentation + live PySAT/AIG demo server.

Serves static files (ppt.html, plots/) and live JSON API endpoints that run
the actual Python AIG engine, passes, Hill Climbing search, and PySAT CEC.

Usage:
    .venv/bin/python demo_server.py [--port 8765]
"""
import argparse
import ast
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import random
import time
import urllib.parse

from src.core.aig import AIG
from src.core.equivalence import verify
from src.core.parser_aag import parse_aag, read_aag, to_aag_string
from src.core.simulate import output_words
from src.passes import get_pass, list_passes
from src.search.baselines import FIXED_SCRIPT_PATTERN, fixed_sequence
from src.search.evaluate import Evaluator
from src.search.hill_climb import hill_climb

ROOT = os.path.dirname(os.path.abspath(__file__))


def aig_to_expr(aig):
    """Convert a small AIG into readable Boolean variable expressions (De Morgan ORs)."""
    g = aig.compact()
    if g.num_ands() > 40:
        return []
    names = {}
    for i, node in enumerate(g.inputs):
        names[node] = g.input_names[i] or f"x{i}"

    def _lit_expr(lit, flip=False):
        inv = bool(lit & 1) ^ flip
        node = lit >> 1
        if node == 0:
            return "1" if inv else "0"
        f = g.fanins[node]
        if f is None:
            base = names[node]
            return f"~{base}" if inv else base
        a, b = f
        # Recognize De Morgan OR: ~(~x & ~y) == (x | y)
        if inv and (a & 1) and (b & 1):
            return f"({_lit_expr(a ^ 1)} | {_lit_expr(b ^ 1)})"
        core = f"({_lit_expr(a)} & {_lit_expr(b)})"
        return f"~{core}" if inv else core

    return [
        f"{g.output_names[i] or f'out{i}'} = {_lit_expr(lit)}"
        for i, lit in enumerate(g.outputs)
    ]


def run_demo_3gate():
    """Run live rewrite + PySAT CEC + 8-vector simulation on demo_3gate.aag."""
    g = read_aag(os.path.join(ROOT, "benchmarks", "demo_3gate.aag"))
    t0 = time.perf_counter()
    h, st = get_pass("rewrite")(g)
    dt = time.perf_counter() - t0
    cec = verify(g, h)

    # Exhaustive 3-input simulation (8 assignments)
    w = [sum(((k >> i) & 1) << k for k in range(8)) for i in range(3)]
    out_orig = output_words(g, w)[0] & 0xFF
    out_opt = output_words(h, w)[0] & 0xFF
    vectors = [
        f"{(k >> 2) & 1}{(k >> 1) & 1}{k & 1}:{(out_orig >> k) & 1}->{(out_opt >> k) & 1}"
        for k in range(8)
    ]
    return {
        "ands_before": g.num_ands(),
        "ands_after": h.num_ands(),
        "depth_before": g.depth(),
        "depth_after": h.depth(),
        "cec": cec,
        "runtime_ms": round(dt * 1000, 2),
        "vectors": vectors,
        "expr": aig_to_expr(h),
    }


def parse_custom_circuit(text):
    """Parse either ASCII AIGER (.aag) text or Boolean expressions (`f = (a & b) | (a & c)`)."""
    raw = text.strip()
    if not raw:
        raise ValueError("circuit input is empty")
    if raw.startswith("aag ") or raw.startswith("aag\n"):
        return parse_aag(raw)

    aig = AIG()
    env = {}

    def _compile(node):
        if isinstance(node, ast.Expression):
            return _compile(node.body)
        if isinstance(node, ast.Constant) and node.value in (0, 1, False, True):
            return 1 if node.value else 0
        if isinstance(node, ast.Name):
            if node.id not in env:
                env[node.id] = aig.add_input(node.id)
            return env[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
            return _compile(node.operand) ^ 1
        if isinstance(node, ast.BinOp):
            left = _compile(node.left)
            right = _compile(node.right)
            if isinstance(node.op, ast.BitAnd):
                return aig.and_gate(left, right)
            if isinstance(node.op, ast.BitOr):
                return aig.and_gate(left ^ 1, right ^ 1) ^ 1
            if isinstance(node.op, ast.BitXor):
                x0 = aig.and_gate(left, right ^ 1) ^ 1
                x1 = aig.and_gate(left ^ 1, right) ^ 1
                return aig.and_gate(x0, x1) ^ 1
        raise ValueError("Use &, |, ^, ~, parentheses, 0/1, and variable names")

    lines = [ln.strip() for ln in raw.replace(";", "\n").splitlines() if ln.strip()]
    for idx, line in enumerate(lines):
        if "=" in line and not line.startswith("="):
            name, expr = line.split("=", 1)
            out_name, expr = name.strip(), expr.strip()
        else:
            out_name, expr = f"out{idx}", line
        lit = _compile(ast.parse(expr, mode="eval"))
        aig.add_output(lit, out_name)
    return aig


def _run_aig_live(orig, label, pass_names=None, budget=15):
    """Run live passes, Fixed Script, and Hill Climbing + PySAT CEC on `orig`."""
    pass_names = pass_names or ["balance", "rewrite_zero_gain", "rewrite", "sweep", "balance"]

    cur = orig
    steps = []
    for pname in pass_names:
        t0 = time.perf_counter()
        nxt, st = get_pass(pname)(cur)
        dt = time.perf_counter() - t0
        ok = verify(orig, nxt)
        steps.append({
            "pass": pname,
            "ands_before": cur.num_ands(),
            "ands_after": nxt.num_ands(),
            "depth_before": cur.depth(),
            "depth_after": nxt.depth(),
            "sat_calls": int(st.get("sat_calls", 0)),
            "cec": ok,
            "runtime_s": round(dt, 4),
        })
        cur = nxt

    fixed_eval = Evaluator(orig, budget=1)
    fixed_rec = fixed_eval.evaluate(fixed_sequence(10, FIXED_SCRIPT_PATTERN))

    hc_eval = Evaluator(orig, budget=max(1, min(30, int(budget))))
    hc_rec = hill_climb(hc_eval, random.Random(0), tuple(list_passes()), patience=5)

    return {
        "circuit": label,
        "inputs": len(orig.inputs),
        "outputs": len(orig.outputs),
        "orig_ands": orig.num_ands(),
        "orig_depth": orig.depth(),
        "steps": steps,
        "fixed": {
            "ands": fixed_rec.ands,
            "depth": fixed_rec.depth,
            "sat_calls": fixed_rec.sat_calls,
            "runtime_s": round(fixed_rec.runtime, 4),
        },
        "hc": {
            "ands": hc_rec.ands,
            "depth": hc_rec.depth,
            "evals": hc_eval.n_evals,
            "sat_calls": hc_rec.sat_calls,
            "runtime_s": round(hc_rec.runtime, 4),
            "sequence": list(hc_rec.sequence),
            "aag": to_aag_string(hc_eval.best_aig) if hc_eval.best_aig is not None else "",
            "expr": aig_to_expr(hc_eval.best_aig) if hc_eval.best_aig is not None else [],
        },
    }


def run_circuit_live(circuit="ctrl", pass_names=None, budget=15):
    """Load `benchmarks/<circuit>.aag` and run `_run_aig_live`."""
    safe_name = os.path.basename(circuit)
    path = os.path.join(ROOT, "benchmarks", f"{safe_name}.aag")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Benchmark not found: {safe_name}.aag")
    return _run_aig_live(read_aag(path), safe_name, pass_names=pass_names, budget=budget)


class DemoHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/demo_3gate":
            try:
                self._send_json(200, run_demo_3gate())
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return
        if parsed.path == "/api/run_circuit":
            qs = urllib.parse.parse_qs(parsed.query)
            circuit = qs.get("circuit", ["ctrl"])[0]
            budget = int(qs.get("budget", ["15"])[0])
            raw_passes = qs.get("passes", [""])[0]
            passes = [p for p in raw_passes.split(",") if p] if raw_passes else None
            try:
                self._send_json(200, run_circuit_live(circuit, passes, budget))
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})
            return
        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/run_custom":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                orig = parse_custom_circuit(data.get("text", ""))
                budget = int(data.get("budget", 15))
                self._send_json(200, _run_aig_live(orig, "custom", budget=budget))
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})
            return
        self._send_json(404, {"error": "Not found"})


def main():
    ap = argparse.ArgumentParser(description="Live PPT + Python/PySAT demo server")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), DemoHandler)
    print(f"Serving ppt.html + live PySAT API at http://localhost:{args.port}/ppt.html")
    srv.serve_forever()


if __name__ == "__main__":
    main()

