"""x12validator: structural validation of X12 837P / 835 interchanges.

The core (tokenizer and, later, validate) is standard-library only and does no I/O.
"""

__version__ = "0.1.0.dev0"

from .model import (Anchor, Delimiters, Element, Finding, Report, Segment, Severity,
                    TokenizeResult)
from .tokenizer import tokenize
from .core import validate

__all__ = ["Anchor", "Delimiters", "Element", "Finding", "Report", "Segment", "Severity",
           "TokenizeResult", "tokenize", "validate", "__version__"]
