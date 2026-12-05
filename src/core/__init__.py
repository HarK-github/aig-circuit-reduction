"""Stage A core modules: AIG, AIGER I/O, simulation, and SAT equivalence."""
from src.core.aig import AIG
from src.core.equivalence import verify
from src.core.parser_aag import parse_aag, read_aag, to_aag_string, write_aag
from src.core.simulate import MASK64, SimulationPool, lit_value, output_words, random_words, simulate

__all__ = [
    "AIG",
    "MASK64",
    "SimulationPool",
    "lit_value",
    "output_words",
    "parse_aag",
    "random_words",
    "read_aag",
    "simulate",
    "to_aag_string",
    "verify",
    "write_aag",
]
