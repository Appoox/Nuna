"""
Models of the "website" app: the editable pages of the public site.

The models are split over modules, as in the other apps. Django only looks
in this package, so every model is imported here.
"""

from .pages import CorrectionsPage, HomePage, HomePin, TextPage

# The names other code may import from `website.models`.
__all__ = ["CorrectionsPage", "HomePage", "HomePin", "TextPage"]
