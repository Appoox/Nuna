"""
Models of the "entries" app.

The models are split over several modules to keep each file short. Django
only looks in this package, so every model is imported here.
"""

from .actions import Action
from .charts import CHART_MAX_SQUARES, ChartPart
from .corrections import ActionCorrection, Correction, FactSheetCorrection
from .covers import Cover
from .entries import Entry
from .fact_sheets import FactSheet
from .lookups import Speaker, Topic
from .public_ids import PublicIdSettings

# The names other code may import from `entries.models`. Cover, Entry and
# Correction are abstract bases with no tables of their own.
__all__ = [
    "Action",
    "ActionCorrection",
    "CHART_MAX_SQUARES",
    "ChartPart",
    "Correction",
    "Cover",
    "Entry",
    "FactSheet",
    "FactSheetCorrection",
    "PublicIdSettings",
    "Speaker",
    "Topic",
]
