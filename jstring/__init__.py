"""Source-only program facts for selected expressions and functions."""
from .engine import Evaluator
from .inspection import Inspector
from .model import Value

__version__ = "0.25.0"

__all__ = ["Evaluator", "Inspector", "Value", "__version__"]
