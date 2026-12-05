"""
abc_baseline.py -- Berkeley ABC `resyn2` baseline wrapper.

Runs Berkeley ABC via subprocess when an `abc` binary is available, converts/reads
the resulting ASCII AIGER circuit back into our AIG engine, checks CEC with
`verify(orig, opt)`, and reports AND count, logic depth, and runtime.

When `abc` is not installed on the host, returns `available=False` cleanly with
`None` metrics rather than raising or fabricating baseline numbers.
"""
from dataclasses import dataclass
import os
import re
import shutil
import subprocess
import tempfile
import time

from src.core.equivalence import verify
from src.core.parser_aag import read_aag, write_aag

STATS_RE = re.compile(r"and\s*=\s*(\d+).*?lev\s*=\s*(\d+)")


@dataclass(frozen=True)
class AbcResult:
    available: bool
    ands: int | None
    depth: int | None
    runtime: float | None
    cec_ok: bool | None
    status: str


def find_abc(abc_bin=None):
    """Return path to Berkeley `abc` executable, or None if unavailable."""
    if abc_bin:
        return shutil.which(abc_bin) or (abc_bin if os.path.exists(abc_bin) else None)
    env_bin = os.environ.get("ABC_BIN")
    if env_bin and os.path.exists(env_bin):
        return env_bin
    for name in ("abc", "berkeley-abc", "yosys-abc"):
        found = shutil.which(name)
        if found:
            return found
    return None


def run_resyn2(aig, abc_bin=None, timeout=60):
    """Run Berkeley ABC `resyn2` on `aig` via subprocess; gracefully skip if unavailable."""
    exe = find_abc(abc_bin)
    if exe is None:
        return AbcResult(
            available=False,
            ands=None,
            depth=None,
            runtime=None,
            cec_ok=None,
            status="UNAVAILABLE (abc binary not found)",
        )

    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = os.path.join(tmpdir, "in.aag")
        out_path = os.path.join(tmpdir, "out.aag")
        write_aag(aig, in_path)
        cmd_str = (
            f'read "{in_path}"; strash; resyn2; '
            f'write_aiger -a "{out_path}"; print_stats'
        )
        t0 = time.perf_counter()
        proc = subprocess.run(
            [exe, "-c", cmd_str],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        dt = time.perf_counter() - t0
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
            return AbcResult(
                available=True,
                ands=None,
                depth=None,
                runtime=dt,
                cec_ok=False,
                status=f"ERROR ({msg.splitlines()[-1]})",
            )

        if os.path.exists(out_path):
            opt = read_aag(out_path)
            cec_ok = verify(aig, opt)
            return AbcResult(
                available=True,
                ands=opt.num_ands(),
                depth=opt.depth(),
                runtime=dt,
                cec_ok=cec_ok,
                status="PASS" if cec_ok else "CEC_FAIL",
            )

        match = STATS_RE.search(proc.stdout or "")
        if match:
            return AbcResult(
                available=True,
                ands=int(match.group(1)),
                depth=int(match.group(2)),
                runtime=dt,
                cec_ok=None,
                status="NO_OUT_AAG",
            )

        return AbcResult(
            available=True,
            ands=None,
            depth=None,
            runtime=dt,
            cec_ok=None,
            status="PARSE_ERROR",
        )


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Run Berkeley ABC resyn2 baseline on an .aag file")
    ap.add_argument("aag_path", help="Path to input .aag circuit")
    ap.add_argument("--abc-bin", default=None, help="Optional path/name of ABC binary")
    args = ap.parse_args()

    circuit = read_aag(args.aag_path)
    res = run_resyn2(circuit, abc_bin=args.abc_bin)
    print(
        f"circuit={args.aag_path} orig_ands={circuit.num_ands()} orig_depth={circuit.depth()} "
        f"abc_available={res.available} abc_ands={res.ands} abc_depth={res.depth} "
        f"runtime={res.runtime} cec_ok={res.cec_ok} status={res.status}"
    )
