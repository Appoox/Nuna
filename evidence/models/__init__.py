"""
Models of the "evidence" app.

The models are split over several modules to keep each file short. Django
only looks in this package, so every model is imported here.
"""

from .citations import ActionCitation, Citation, ContradictedCitation, StatementCitation, TruthCitation
from .sources import Capture, Source

# The names other code may import from `evidence.models`. Citation is an
# abstract base with no table of its own.
__all__ = [
    "ActionCitation",
    "Capture",
    "Citation",
    "ContradictedCitation",
    "Source",
    "StatementCitation",
    "TruthCitation",
]
