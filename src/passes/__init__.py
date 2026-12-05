"""Optimization passes and plugin registry."""
from src.passes.balance import balance
from src.passes.rewrite import rewrite, rewrite_zero_gain
from src.passes.sweep import sweep, sweep_no_cex

PASS_REGISTRY = {}


def register_pass(name, fn=None, *, tags=()):
    """Register an optimization pass plugin with optional tags."""
    def _reg(func):
        PASS_REGISTRY[name] = {"fn": func, "tags": tuple(tags)}
        return func

    return _reg(fn) if fn is not None else _reg


def get_pass(name):
    """Return the pass callable registered under `name`."""
    if name not in PASS_REGISTRY:
        raise KeyError(f"Unknown pass {name!r}; available: {sorted(PASS_REGISTRY)}")
    return PASS_REGISTRY[name]["fn"]


def list_passes(tag=None):
    """Return sorted pass names, optionally filtered by `tag`."""
    if tag is None:
        return sorted(PASS_REGISTRY)
    return sorted(k for k, v in PASS_REGISTRY.items() if tag in v["tags"])


register_pass("balance", balance, tags=("depth", "structural"))
register_pass("rewrite", rewrite, tags=("area", "rewriting"))
register_pass("rewrite_zero_gain", rewrite_zero_gain, tags=("area", "rewriting", "zero-gain"))
register_pass("sweep", sweep, tags=("area", "equivalence", "sweeping"))

__all__ = [
    "PASS_REGISTRY",
    "balance",
    "get_pass",
    "list_passes",
    "register_pass",
    "rewrite",
    "rewrite_zero_gain",
    "sweep",
    "sweep_no_cex",
]
