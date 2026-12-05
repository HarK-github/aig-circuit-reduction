"""
cost.py -- Multi-objective sequence cost (ablation 14).

    cost = α * (final_ANDs / initial_ANDs)
         + β * (final_depth / initial_depth)
         + γ * runtime_seconds

Lower is better. Area-only sweeps set β = 0. Area+depth sweeps set β > 0.
γ defaults to 0 so acceptance stays reproducible; runtime is still logged.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CostWeights:
    alpha: float = 1.0
    beta: float = 1.0
    gamma: float = 0.0


def sequence_cost(initial_ands, initial_depth, final_ands, final_depth, runtime, weights):
    """Return the weighted cost. A zero initial AND count or depth uses denominator 1."""
    and_ratio = final_ands / max(initial_ands, 1)
    depth_ratio = final_depth / max(initial_depth, 1)
    return weights.alpha * and_ratio + weights.beta * depth_ratio + weights.gamma * runtime


__all__ = ["CostWeights", "sequence_cost"]
