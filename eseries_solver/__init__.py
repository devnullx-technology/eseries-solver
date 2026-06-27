"""eseries-solver — deterministic component-value solver. The LLM never types a number."""
from .eseries import snap, all_values, SERIES
from .solver import solve

__version__ = "0.1.0"
__all__ = ["snap", "all_values", "SERIES", "solve"]
